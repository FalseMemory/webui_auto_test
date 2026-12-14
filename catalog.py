"""Reviewed regression suites, read only from a pinned project Git tree."""
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone


DEMO = {
    'pages/form.py': '''def open_form(page):
    page.set_content('<label>Name<input></label><button onclick="document.querySelector(`output`).textContent=document.querySelector(`input`).value.trim()">Save</button><output></output>')
    return page.get_by_label('Name'), page.get_by_role('button', name='Save'), page.locator('output')
''',
    'aw/form.py': '''def fill_name(field, value):
    field.fill(value)


def click_save(button):
    button.click()
''',
    'flows/save.py': '''def save_form(page, value):
    field, button, output = open_form(page)
    fill_name(field, value)
    click_save(button)
    return output
''',
    'scripts/check.py': '''from playwright.sync_api import expect


def test_case(page):
    result = save_form(page, CASE['input'])
    expect(result).to_have_js_property('textContent', CASE['expected'])
    page.screenshot(path='result.png')
'''}


def seed(root):
    files = {'assets/' + k: v for k, v in DEMO.items()}
    keys = ['FORM-001-v1', 'FORM-002-v1']
    for key, value in zip(keys, ['Ada', '  Ada  ']):
        case = dict(case_id=key[:-3], version=1, title='保存姓名' if value == 'Ada' else '去除首尾空格',
                    steps=['填写姓名', '点击保存'], input=value, expected='Ada',
                    pages=['form'], aw=['form'], flows=['save'], script='check',
                    shared=['form'], exclusive=[])
        files[f'assets/cases/{key}.json'] = json.dumps(case, ensure_ascii=False, indent=2) + '\n'
    files['suites/regression.json'] = json.dumps(keys) + '\n'
    files['suites/smoke.json'] = json.dumps(keys[:1]) + '\n'
    for name, body in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf8', newline='\n') as stream:
            stream.write(body)


def git(root, *args):
    return subprocess.check_output(['git', '--no-replace-objects', *args], cwd=root, stderr=subprocess.PIPE)


def check_list(items, pattern=None):
    if (not isinstance(items, list) or any(not isinstance(s, str) or not s.strip()
            or (pattern and not re.fullmatch(pattern, s)) for s in items)):
        raise ValueError(f'Invalid list: {items!r}')


def load(root, suite, ref):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', suite) or not re.fullmatch(r'HEAD|[a-f0-9]{40}|[a-f0-9]{64}', ref):
        raise ValueError('Use a suite name and HEAD or full commit ID')
    if git(root, 'rev-parse', '--show-prefix').strip():
        raise ValueError('Project must be its own Git root')
    rev = git(root, 'rev-parse', '--verify', ref + '^{commit}').decode().strip()
    tree = {}
    for line in git(root, 'ls-tree', '-r', rev, '--', 'assets', 'reviews', 'suites').splitlines():
        meta, path = line.split(b'\t', 1)
        mode, kind, oid = meta.split()
        if mode in (b'100644', b'100755'):
            tree[path.decode()] = oid.decode()

    def read(path):
        if path not in tree:
            raise ValueError(f'Missing regular file: {path}')
        return git(root, 'cat-file', 'blob', tree[path]).decode('utf8').replace('\r\n', '\n')

    keys = json.loads(read(f'suites/{suite}.json'))
    check_list(keys, r'[A-Z][A-Z0-9_-]*-v[1-9][0-9]*')
    if not keys or len(set(keys)) != len(keys):
        raise ValueError('Empty or duplicate suite entries')
    result = []
    for key in keys:
        case = json.loads(read(f'assets/cases/{key}.json'))
        if (not isinstance(case, dict) or type(case.get('version')) is not int
                or f"{case['case_id']}-v{case['version']}" != key):
            raise ValueError(f'Invalid identity: {key}')
        check_list([case['title'], case['expected']])
        check_list(case['steps'])
        if not case['steps']:
            raise ValueError('Missing steps')
        for field in ('shared', 'exclusive'):
            check_list(case[field])
        parts = ['import json', 'CASE = json.loads(' + repr(json.dumps(case, sort_keys=True, allow_nan=False)) + ')']
        for layer in ('pages', 'aw', 'flows', 'scripts'):
            modules = [case['script']] if layer == 'scripts' else case[layer]
            check_list(modules, r'[a-z][a-z0-9_]*')
            if not modules or len(set(modules)) != len(modules):
                raise ValueError(f'Invalid {layer}: {key}')
            for module in modules:
                path = f'assets/{layer}/{module}.py'
                parts.extend(['# ' + path, read(path)])
        source = '\n\n'.join(parts).encode()
        compile(source, key, 'exec')
        digest = hashlib.sha256(source).hexdigest()
        path = f'reviews/{key}.json'
        review = json.loads(read(path)) if path in tree else None
        state = 'draft'
        if review is not None:
            check_list([review['reviewer'], review['at']])
            state = 'approved' if (review['key'] == key and review['digest'] == digest
                                   and review['decision'] == 'approved') else 'stale'
        spec = dict(script='test_case.py', shared=case['shared'], exclusive=case['exclusive'],
                    key=key, suite=suite, revision=rev, review_status=state, digest=digest, review=review,
                    title=case['title'], source_hash=case.get('source_hash'), aw=case['aw'])
        result.append((spec, source))
    return result


def approve(root, entries, key, reviewer, digest):
    check_list([reviewer])
    for spec, _ in entries:
        if spec['key'] == key and spec['digest'] == digest and spec['review_status'] == 'draft':
            record = dict(key=key, digest=digest, reviewer=reviewer, decision='approved',
                          revision=spec['revision'], at=datetime.now(timezone.utc).isoformat())
            folder = root / 'reviews'
            if folder.resolve() != folder:
                raise ValueError('Invalid reviews path')
            folder.mkdir(exist_ok=True)
            with (folder / f'{key}.json').open('x', encoding='utf8') as stream:
                json.dump(record, stream, indent=2)
            return record
    raise ValueError('Expected a matching draft and reviewed digest; bump version for changed cases')
