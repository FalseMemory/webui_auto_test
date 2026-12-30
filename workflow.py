"""Local agent adapter. No external model or network required."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
from html import escape
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET

import catalog
import webui


def dump(path, value):
    with path.open('x', encoding='utf8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def intake(root, folder):
    if not folder.is_dir():
        raise ValueError('Missing requirements folder')
    docs, skipped = [], []
    for file in sorted(folder.rglob('*')):
        rel = file.relative_to(folder)
        if any(p.startswith('.') for p in rel.parts) or not file.is_file():
            continue
        if (not file.resolve().is_relative_to(folder.resolve()) or file.is_symlink()
                or file.suffix.lower() not in ('.txt', '.md', '.json')
                or re.search('secret|password|credential|token|密码|密钥', str(rel), re.I)
                or file.stat().st_size > 2_000_000):
            skipped.append(str(rel))
            continue
        raw = file.read_bytes()
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeError:
            skipped.append(str(rel))
            continue
        docs.append(dict(path=rel.as_posix(), sha256=hashlib.sha256(raw).hexdigest(),
                         text_hash=hashlib.sha256(text.encode()).hexdigest(), text=text))
    if not docs:
        raise ValueError('No readable UTF-8 inputs')
    target = root / '.runtime' / 'inputs' / (uuid.uuid4().hex + '.json')
    target.parent.mkdir(parents=True, exist_ok=True)
    dump(target, dict(documents=docs, skipped=skipped))
    return dict(snapshot=str(target), count=len(docs), skipped=skipped)


def search(root, query):
    if not query.strip():
        raise ValueError('Empty query')
    rev = catalog.git(root, 'rev-parse', '--verify', 'HEAD').decode().strip()
    proc = subprocess.run(['git', 'grep', '-IilF', '-z', '-e', query, rev, '--', 'assets', 'knowledge'],
                          cwd=root, stdout=subprocess.PIPE, check=False)
    if proc.returncode not in (0, 1):
        raise ValueError('Cannot search project')
    return dict(revision=rev, matches=[s.split(':', 1)[1] for s in proc.stdout.decode().split('\0') if s])


def draft(root, snapshot, plan):
    docs = json.loads(snapshot.read_bytes())['documents']
    if any(hashlib.sha256(d['text'].encode()).hexdigest() != d['text_hash'] for d in docs):
        raise ValueError('Snapshot text changed')
    hashes = {d['path']: d['sha256'] for d in docs}
    data = json.loads(plan.read_bytes())
    suite = data['suite']
    if not re.fullmatch('[a-z][a-z0-9_]*', suite) or not data['cases']:
        raise ValueError('Expected a new suite with cases')
    output = root / '.runtime' / 'candidates' / uuid.uuid4().hex
    files = {}
    for item in data['cases']:
        key = item['key']
        if not re.fullmatch('[A-Z][A-Z0-9_-]*-v[1-9][0-9]*', key) or key in files:
            raise ValueError('Invalid or duplicate case')
        name, version = key.rsplit('-v', 1)
        case = dict(item)
        del case['key']
        case.update(case_id=name, version=int(version), source_hash=hashes[item['source']])
        catalog.check_list([case['title'], case['expected']])
        for field in ('steps', 'exclusive', 'shared'):
            catalog.check_list(case[field])
        if not case['steps']:
            raise ValueError('Missing steps')
        files[key] = case
    (output / 'assets/cases').mkdir(parents=True)
    (output / 'suites').mkdir()
    for key, case in files.items():
        dump(output / f'assets/cases/{key}.json', case)
    dump(output / f'suites/{suite}.json', list(files))
    return dict(candidate=str(output), suite=suite, cases=list(files))


def diagnosis(folder, state):
    if state != 'failed':
        return {'held': '人工核对进程与数据', 'passed': '通过'}.get(state, state)
    try:
        failure = ET.parse(folder / 'junit.xml').find('.//failure')
    except (OSError, ET.ParseError):
        return '证据缺失或损坏'
    text = '' if failure is None else failure.get('message', '')
    if 'TimeoutError' in text:
        return '疑似等待超时'
    if 'AssertionError' in text or 'assert ' in text:
        return '断言不符，核对业务预期'
    return '待分析'


STATE_LABELS = {'passed': '通过', 'failed': '失败', 'held': '阻塞', 'skipped': '跳过',
                'interrupted': '中断', 'cancelled': '取消'}

REPORT_CSS = '''
:root{--ink:#16273d;--muted:#64748b;--line:#e2e8f0;--bg:#f3f5f9;--ok:#0f766e;--bad:#b91c1c;--warn:#b45309}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:920px;margin:0 auto;padding:44px 20px 64px}
.eyebrow{font-size:12px;letter-spacing:.16em;color:var(--muted)}
h1{font-size:28px;margin:6px 0 8px}
.meta{color:var(--muted);font-size:13px;margin:0 0 22px;word-break:break-all}
code{font-family:ui-monospace,Consolas,monospace;font-size:.9em}
.stats{display:flex;gap:12px;flex-wrap:wrap;margin:0 0 26px}
.stat{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 18px;min-width:96px}
.stat b{display:block;font-size:24px;line-height:1.25}
.stat span{font-size:12px;color:var(--muted)}
.stat.passed b{color:var(--ok)}.stat.failed b{color:var(--bad)}.stat.held b{color:var(--warn)}
.case{background:#fff;border:1px solid var(--line);border-left:4px solid #94a3b8;border-radius:12px;padding:16px 20px;margin:12px 0}
.case.passed{border-left-color:var(--ok)}.case.failed{border-left-color:var(--bad)}.case.held{border-left-color:var(--warn)}
.head{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.badge{font-size:12px;font-weight:700;border-radius:999px;padding:2px 10px;background:#e2e8f0;color:#475569}
.badge.passed{background:#d9f2ee;color:var(--ok)}.badge.failed{background:#fee2e2;color:var(--bad)}.badge.held{background:#fef3c7;color:var(--warn)}
.head strong{font-size:15px}
.key{color:var(--muted);margin-left:auto}
.finding{margin:8px 0 4px;font-size:14px}
.facts{margin:0;color:var(--muted);font-size:12px}
.facts a{color:#1d4ed8;text-decoration:none}
.shot{display:block;width:100%;max-height:320px;object-fit:cover;object-position:top;border:1px solid var(--line);border-radius:8px;margin-top:12px}
details{margin-top:10px;font-size:13px}
summary{cursor:pointer;color:var(--muted)}
pre{background:#0f172a;color:#e2e8f0;padding:12px 14px;border-radius:8px;overflow:auto;font-size:12px;line-height:1.5}
'''


def report(root, batch):
    if not re.fullmatch('[a-f0-9]{32}', batch):
        raise ValueError('Invalid batch')
    rows = webui.status(root, batch)
    if not rows:
        raise ValueError('Unknown batch')
    jobs = []
    for row in rows:
        spec = json.loads(row['spec'])
        path = root / 'runs' / batch / row['id']
        shots = sorted(p.relative_to(path).as_posix() for p in path.rglob('*.png')) if path.is_dir() else []
        log = path / 'pytest.log'
        tail = ''
        if log.is_file():
            lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
            tail = '\n'.join(lines[-25:])
        seconds = '—'
        if row['started'] and row['ended']:
            seconds = f'{row["ended"] - row["started"]:.1f}s'
        jobs.append(dict(
            case=spec.get('key', spec['script']), title=spec.get('title') or spec['script'],
            revision=spec.get('revision'), state=row['state'], seconds=seconds,
            account=row['account'] or '—', evidence=row['id'], shots=shots, log=tail,
            finding=diagnosis(path, row['state']) +
            (' / ' + spec['hold_reason'] if spec.get('hold_reason') else '')))
    stats = Counter(j['state'] for j in jobs)
    revision = next((j['revision'] for j in jobs if j['revision']), None)
    cards = []
    for job in jobs:
        state, label = escape(job['state']), escape(STATE_LABELS.get(job['state'], job['state']))
        shots = ''.join(f'<img class="shot" alt="用例截图" src="{escape(job["evidence"] + "/" + shot)}">'
                        for shot in job['shots'])
        log = (f'<details><summary>pytest 日志</summary><pre>{escape(job["log"])}</pre></details>'
               if job['log'] else '')
        cards.append(
            f'<article class="case {state}"><div class="head"><span class="badge {state}">{label}</span>'
            f'<strong>{escape(job["title"])}</strong><code class="key">{escape(job["case"])}</code></div>'
            f'<p class="finding">{escape(job["finding"])}</p>'
            f'<p class="facts">耗时 {escape(job["seconds"])} · 账号 {escape(job["account"])} · '
            f'<a href="{escape(job["evidence"])}/">证据目录</a></p>{shots}{log}</article>')
    def stat(name, label):
        return f'<div class="stat {name}"><b>{stats.get(name, 0)}</b><span>{label}</span></div>'
    page = ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>批次回归报告 · {batch[:8]}</title><style>{REPORT_CSS}</style></head><body><div class="wrap">'
            '<div class="eyebrow">WEBUI / TEST RUN</div><h1>批次回归报告</h1>'
            f'<p class="meta">批次 <code>{batch}</code> · Git <span class="rev">{escape(revision or "未固定")}</span>'
            f' · 生成于 {datetime.now().strftime("%Y-%m-%d %H:%M")}</p>'
            f'<div class="stats"><div class="stat total"><b>{len(jobs)}</b><span>用例</span></div>'
            + stat('passed', '通过') + stat('failed', '失败') + stat('held', '阻塞') + '</div>'
            + ''.join(cards) + '</div></body></html>')
    folder = root / 'runs' / batch
    name = 'report-' + uuid.uuid4().hex
    dump(folder / (name + '.json'), dict(batch=batch, counts=stats, jobs=jobs))
    target = folder / (name + '.html')
    target.write_text(page, encoding='utf8')
    return dict(html=str(target), counts=stats)


def browser_version():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as driver:
        browser = driver.chromium.launch(timeout=15000)
        try:
            return browser.version
        finally:
            browser.close()


def dependency_check():
    from importlib.metadata import version
    subprocess.run([sys.executable, '-m', 'pip', 'check'], check=True, capture_output=True, timeout=30)
    packages = {}
    for line in Path(__file__).with_name('requirements.txt').read_text(encoding='utf8').splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        name, expected = line.strip().split('==')
        packages[name] = version(name)
        if packages[name] != expected:
            raise ValueError('Package version mismatch')
    return packages


def doctor():
    checks = {
        'git': (lambda: subprocess.check_output(['git', '--version'], stderr=subprocess.PIPE,
                                                timeout=10).decode().strip(), 'Check Git on PATH'),
        'dependencies': (dependency_check, 'Check the virtual environment and requirements.txt'),
        'chromium': (browser_version, 'Check PLAYWRIGHT_BROWSERS_PATH and browser launch permissions'),
    }
    result = dict(python=sys.version.split()[0], errors={})
    if sys.version_info < (3, 11):
        result['errors']['python'] = {'hint': 'Use Python 3.11 or newer'}
    for key, (probe, hint) in checks.items():
        try:
            result[key] = probe()
        except Exception as exc:
            # A failed probe must not hide other failures or expose local paths.
            result['errors'][key] = dict(kind=type(exc).__name__, hint=hint)
    result['ok'] = not result['errors']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True)
    for func, fields in [(intake, [('folder', Path)]), (search, [('query', str)]),
                         (draft, [('snapshot', Path), ('plan', Path)]), (report, [('batch', str)]), (doctor, [])]:
        command = sub.add_parser(func.__name__)
        command.set_defaults(func=func)
        if func != doctor:
            command.add_argument('root', type=Path)
        for field, kind in fields:
            command.add_argument(field, type=kind)
    args = vars(parser.parse_args())
    func = args.pop('func')
    result = func(**args)
    print(json.dumps(result))
    if func == doctor and not result['ok']:
        sys.exit(2)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(json.dumps({'error': str(error)}), file=sys.stderr)
        sys.exit(2)
