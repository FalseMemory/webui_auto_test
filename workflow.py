"""Local agent adapter. No external model or network required."""
import argparse
from collections import Counter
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
        jobs.append(dict(case=spec.get('key', spec['script']), revision=spec.get('revision'),
                         state=row['state'], finding=diagnosis(path, row['state']) +
                         (' / ' + spec['hold_reason'] if spec.get('hold_reason') else ''), evidence=row['id']))
    stats = Counter(j['state'] for j in jobs)
    page = '''<!doctype html><html lang="zh"><meta charset="utf-8"><title>批次回归报告</title>
<style>body{max-width:980px;margin:6vh auto;padding:24px;font:16px/1.7 system-ui;background:#f4f7fc;color:#16273d}
article{background:white;border-radius:14px;padding:20px;margin:14px 0;overflow-wrap:anywhere}small{color:#54667d}b{color:#086c62}a{color:#145cb4}</style>
<small>WEBUI / TEST RUN</small><h1>批次回归报告</h1>'''
    page += f'<small>{batch}</small><h2>通过 {stats["passed"]} / {len(jobs)}</h2>'
    for job in jobs:
        page += ('<article><strong>' + escape(job['case']) + '</strong> · ' + escape(job['state'])
                 + '<br>' + escape(job['finding']) + '<br><small>Git ' + escape(job['revision'] or '未固定')
                 + '</small><br><a href="' + job['evidence'] + '/">查看本机证据</a></article>')
    folder = root / 'runs' / batch
    name = 'report-' + uuid.uuid4().hex
    dump(folder / (name + '.json'), dict(batch=batch, counts=stats, jobs=jobs))
    target = folder / (name + '.html')
    target.write_text(page + '</html>', encoding='utf8')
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
