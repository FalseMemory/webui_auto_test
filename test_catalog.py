import json
import subprocess
import sys
from pathlib import Path

import pytest

import catalog
import webui as w


def commit(root):
    catalog.git(root, 'add', 'assets', 'suites')
    if (root / 'reviews').is_dir():
        catalog.git(root, 'add', 'reviews')
    catalog.git(root, '-c', 'user.name=Demo', '-c', 'user.email=demo@example.invalid',
                '-c', 'commit.gpgsign=false', 'commit', '-m', 'Demo revision')
    return catalog.git(root, 'rev-parse', 'HEAD').decode().strip()


def cli(root, action, *args):
    return subprocess.check_output([sys.executable, str(Path(w.__file__).resolve()), action, str(root), *args])


@pytest.fixture
def assets(tmp_path):
    cli(tmp_path, 'init-assets')
    catalog.git(tmp_path, 'init')
    commit(tmp_path)
    return tmp_path


@pytest.fixture
def approved(assets):
    for item in json.loads(cli(assets, 'validate-assets')):
        assert item['review_status'] == 'draft'
        record = json.loads(cli(assets, 'approve-case', '--case', item['key'], '--reviewer', 'Demo',
                                '--digest', item['digest']))
        assert record['digest'] == item['digest']
    return commit(assets)


def test_review_gate(assets):
    with pytest.raises(ValueError, match='explicit'):
        w.submit(assets)
    entries = catalog.load(assets, 'regression', 'HEAD')
    spec = entries[0][0]
    with pytest.raises(ValueError):
        catalog.approve(assets, entries, spec['key'], 'Demo', 'wrong')
    catalog.approve(assets, entries, spec['key'], 'Demo', spec['digest'])
    commit(assets)
    with pytest.raises(ValueError, match='FORM-002'):
        w.submit(assets, 'regression')
    assert not w.status(assets)
    assert len(w.status(assets, w.submit(assets, 'smoke'))) == 1


def test_changed_expected(assets, approved):
    path = assets / 'assets/cases/FORM-001-v1.json'
    data = json.loads(path.read_bytes())
    data['expected'] = 'Changed'
    path.write_text(json.dumps(data))
    commit(assets)
    entries = catalog.load(assets, 'regression', 'HEAD')
    assert [s['review_status'] for s, _ in entries] == ['stale', 'approved']
    with pytest.raises(ValueError, match='FORM-001'):
        w.submit(assets, 'regression')


def test_shared_aw_and_replay(assets, approved):
    first = w.submit(assets, 'regression')
    (assets / 'assets/aw/form.py').write_text('raise RuntimeError()\n')
    commit(assets)
    with pytest.raises(ValueError, match='FORM-001-v1, FORM-002-v1'):
        w.submit(assets, 'regression')
    w.drain(assets, first)
    output = cli(assets, 'run', '--suite', 'regression', '--revision', approved)
    second = json.loads(output.splitlines()[0])['batch']
    assert first != second
    for batch in (first, second):
        rows = w.status(assets, batch)
        assert len(rows) == 2
        for row in rows:
            spec = json.loads(row['spec'])
            assert spec['revision'] == approved and spec['digest'] == row['digest']
            assert row['state'] == 'passed'
            folder = assets / 'runs' / batch / row['id']
            for name in ('result.png', 'junit.xml', 'pytest.log'):
                assert (folder / name).stat().st_size > 0


@pytest.mark.parametrize('keys', [['FORM-001-v1'] * 2, ['../bad'], ['MISSING-v1'], []])
def test_invalid_suite(assets, keys):
    (assets / 'suites/regression.json').write_text(json.dumps(keys))
    commit(assets)
    with pytest.raises(ValueError):
        w.submit(assets, 'regression')
    assert not w.status(assets)
