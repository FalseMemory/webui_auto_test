"""Single-host pytest runner. Only run trusted, reviewed Python scripts."""
import argparse
import catalog
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path

DEMO = '''import os
from playwright.sync_api import expect


def test_form(page):
    page.set_content('<label>Name<input></label><button onclick="document.querySelector(\\'output\\').textContent=document.querySelector(\\'input\\').value">Save</button><output></output>')
    name = os.environ['WEBUI_ACCOUNT']
    expect(page.get_by_label('Name')).to_have_value('')
    page.get_by_label('Name').fill(name)
    page.get_by_role('button', name='Save').click()
    expect(page.locator('output')).to_have_text(name)
    page.screenshot(path='result.png')
'''


def init(root):
    root.mkdir(parents=True, exist_ok=True)
    config = {'workers': 2, 'accounts': ['demo1', 'demo2'], 'timeout': 120,
              'cases': [{'script': 'test_demo.py', 'shared': ['form'], 'exclusive': []}]}
    for name, text in [('suite.json', json.dumps(config, indent=2)), ('test_demo.py', DEMO),
                       ('.gitignore', 'runs/\n.runtime/\n.env*\n')]:
        if not (root / name).exists():
            with (root / name).open('x', encoding='utf8') as f:
                f.write(text)
    (root / '.runtime').mkdir(exist_ok=True)
    with db(root) as con:
        con.execute('''CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, batch TEXT, spec TEXT, digest TEXT, state TEXT,
            account TEXT, owner INTEGER, started REAL, ended REAL, cancel INTEGER DEFAULT 0)''')


@contextmanager
def db(root):
    with closing(sqlite3.connect(root / '.runtime/state.db', timeout=15)) as con, con:
        con.row_factory = sqlite3.Row
        con.execute('BEGIN IMMEDIATE')
        yield con


def names(values):
    return isinstance(values, list) and all(isinstance(x, str) and x.strip() for x in values)


def settings(root):
    cfg = json.loads((root / 'suite.json').read_text(encoding='utf8'))
    if not names(cfg['accounts']) or not cfg['accounts']:
        raise ValueError('Empty or invalid accounts')
    # 资产项目（存在 suites/）的用例由套件文件声明，suite.json 只需给出并发与账号配置。
    if not cfg.get('cases') and not (root / 'suites').is_dir():
        raise ValueError('Empty or invalid cases')
    for key, upper in [('workers', 16), ('timeout', 86400)]:
        if type(cfg[key]) is not int or not 1 <= cfg[key] <= upper:
            raise ValueError(key)
    return cfg


def legacy_cases(root, cfg):
    for case in cfg['cases']:
        script = case['script']
        if not re.fullmatch(r'test_[a-zA-Z0-9_]+\.py', script) or (root / script).is_symlink():
            raise ValueError('Expected local test_NAME.py')
        if set(case) != {'script', 'shared', 'exclusive'} or not all(names(case[k]) for k in ('shared', 'exclusive')):
            raise ValueError('Declare shared and exclusive resource lists')
        yield case, (root / script).read_bytes()


def submit(root, suite=None, revision='HEAD'):
    cfg = settings(root)
    if suite is None and (root / 'suites').is_dir():
        raise ValueError('Asset projects require an explicit --suite')
    if suite is not None:
        entries = catalog.load(root, suite, revision)
        blocked = [s['key'] for s, _ in entries if s['review_status'] != 'approved']
        if blocked:
            raise ValueError('Unapproved cases: ' + ', '.join(blocked))
    else:
        entries = legacy_cases(root, cfg)
    batch = uuid.uuid4().hex
    rows = []
    for case, source in entries:
        script = case['script']
        job = uuid.uuid4().hex
        folder = root / 'runs' / batch / job
        folder.mkdir(parents=True)
        (folder / script).write_bytes(source)
        rows.append((job, batch, json.dumps(case), hashlib.sha256(source).hexdigest()))
    with db(root) as con:
        con.executemany("INSERT INTO jobs(id,batch,spec,digest,state) VALUES(?,?,?,?,'queued')", rows)
    return batch


def claim(root, batch=None):
    with db(root) as con:
        cfg = settings(root)
        active = con.execute("SELECT * FROM jobs WHERE state IN ('running','held')").fetchall()
        if len(active) >= cfg['workers']:
            return
        free = sorted(set(cfg['accounts']) - {r['account'] for r in active})
        if not free:
            return
        reads, writes = set(), set()
        for row in active:
            spec = json.loads(row['spec'])
            reads.update(spec['shared'])
            writes.update(spec['exclusive'])
        for row in con.execute("SELECT * FROM jobs WHERE state='queued' AND (? IS NULL OR batch=?) ORDER BY rowid", (batch, batch)):
            spec = json.loads(row['spec'])
            if writes.intersection(spec['shared']) or (reads | writes).intersection(spec['exclusive']):
                continue
            con.execute("UPDATE jobs SET state='running',account=?,owner=?,started=? WHERE id=?",
                        (free[0], os.getpid(), time.time(), row['id']))
            return dict(row, account=free[0], timeout=cfg['timeout'])


def outcome(folder, code):
    if code not in (0, 1):
        return 'held'
    tests = ET.parse(folder / 'junit.xml').findall('.//testcase')
    if not tests or any(t.find('error') is not None for t in tests):
        return 'held'
    if code or any(t.find('failure') is not None for t in tests):
        return 'failed'
    return 'skipped' if any(t.find('skipped') is not None for t in tests) else 'passed'


def execute(root, job):
    folder = root / 'runs' / job['batch'] / job['id']
    script = json.loads(job['spec'])['script']
    job['stage'] = 'snapshot'
    if hashlib.sha256((folder / script).read_bytes()).hexdigest() != job['digest']:
        job['reason'] = 'snapshot_mismatch'
        return 'held'
    job['stage'] = 'launch'
    cmd = [sys.executable, '-m', 'pytest', '-q', '--confcutdir=.', '--junitxml=junit.xml',
           '--screenshot=only-on-failure', '--output=evidence', script]
    env = dict(os.environ, WEBUI_ACCOUNT=job['account'], WEBUI_JOB=job['id'], PYTEST_ADDOPTS='')
    with (folder / 'pytest.log').open('wb') as log:
        proc = subprocess.Popen(cmd, cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + job['timeout']
        try:
            while True:
                try:
                    code = proc.wait(timeout=0.5)
                    job['stage'] = 'junit'
                    state = outcome(folder, code)
                    if state == 'held':
                        job['reason'] = f'pytest_exit_{code}' if code not in (0, 1) else 'junit_error'
                    return state
                except subprocess.TimeoutExpired:
                    with db(root) as con:
                        cancel = con.execute('SELECT cancel FROM jobs WHERE id=?', (job['id'],)).fetchone()[0]
                    if cancel or time.monotonic() >= deadline:
                        job['reason'] = 'cancel_requested' if cancel else 'timeout'
                        return 'held'
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def drain(root, batch=None):
    owned = set()
    deadline = time.monotonic() + 120
    while True:
        job = claim(root, batch)
        if not job:
            with db(root) as con:
                pending = con.execute("SELECT 1 FROM jobs WHERE state='queued' AND (? IS NULL OR batch=?) LIMIT 1",
                                      (batch, batch)).fetchone()
            if not pending or time.monotonic() >= deadline:
                return owned, bool(pending)
            time.sleep(0.25)
            continue
        owned.add(job['id'])
        state = 'held'
        try:
            state = execute(root, job)
        except (OSError, ET.ParseError, subprocess.SubprocessError) as exc:
            job['reason'] = job.get('stage', 'execute') + '_' + type(exc).__name__
        finally:
            spec = json.loads(job['spec'])
            if state == 'held':
                spec['hold_reason'] = job.get('reason', 'execution_interrupted')
            with db(root) as con:
                con.execute("UPDATE jobs SET state=?,ended=?,spec=? WHERE id=? AND state='running'",
                            (state, time.time(), json.dumps(spec), job['id']))
        deadline = time.monotonic() + 120


def status(root, batch=None):
    with db(root) as con:
        return [dict(r) for r in con.execute('SELECT * FROM jobs WHERE ? IS NULL OR batch=?', (batch, batch))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['init', 'submit', 'work', 'run', 'status', 'cancel', 'release',
                                            'init-assets', 'validate-assets', 'approve-case'])
    parser.add_argument('--suite')
    parser.add_argument('--revision')
    parser.add_argument('--case')
    parser.add_argument('--reviewer')
    parser.add_argument('--digest')
    parser.add_argument('project', type=Path)
    parser.add_argument('--job', help='Job ID for cancel or release')
    parser.add_argument('--confirmed-stopped-and-clean', action='store_true')
    args = parser.parse_args()
    root = args.project.resolve()
    action = args.command
    if args.revision is not None and not args.suite:
        parser.error('--revision requires --suite')
    if args.suite is not None and action not in ('submit', 'run', 'validate-assets', 'approve-case'):
        parser.error('Unsupported --suite for this command')
    if action in ('init', 'init-assets'):
        if action == 'init-assets':
            if root.exists() and any(root.iterdir()):
                parser.error('Use an empty directory for the sample assets')
            catalog.seed(root)
        init(root)
        return 0
    if action in ('validate-assets', 'approve-case'):
        entries = catalog.load(root, args.suite or 'regression', args.revision or 'HEAD')
        if action == 'approve-case':
            print(json.dumps(catalog.approve(root, entries, args.case, args.reviewer, args.digest)))
        else:
            print(json.dumps([spec for spec, _ in entries], indent=2))
        return 0
    if action in ('cancel', 'release'):
        with db(root) as con:
            if action == 'cancel':
                changed = con.execute("UPDATE jobs SET cancel=1,state=CASE WHEN state='queued' THEN 'cancelled' ELSE state END WHERE id=? AND state IN ('queued','running')", (args.job,))
            elif args.confirmed_stopped_and_clean:
                changed = con.execute("UPDATE jobs SET state='interrupted',ended=? WHERE id=? AND state IN ('held','running')", (time.time(), args.job))
            else:
                parser.error('Verify owner and children stopped and data reconciled before manual release')
            if not changed.rowcount:
                parser.error('No matching job in eligible state')
    batch = submit(root, args.suite, args.revision or 'HEAD') if action in ('submit', 'run') else None
    if batch:
        print(json.dumps({'batch': batch}), flush=True)
    if action in ('work', 'run'):
        workers = settings(root)['workers']
        with ThreadPoolExecutor(workers) as pool:
            results = list(pool.map(lambda _: drain(root, batch), range(workers)))
    rows = status(root, batch)
    if action == 'work':
        owned = set().union(*(ids for ids, _ in results))
        if any(timeout for _, timeout in results) and any(r['state'] == 'queued' for r in rows):
            print(json.dumps([r for r in rows if r['id'] in owned], indent=2))
            print(json.dumps({'error': 'queue_wait_timeout'}), file=sys.stderr)
            return 1
        rows = [r for r in rows if r['id'] in owned]
    print(json.dumps(rows, indent=2))
    return int(action in ('work', 'run') and any(r['state'] != 'passed' for r in rows))


if __name__ == '__main__':
    sys.exit(main())
