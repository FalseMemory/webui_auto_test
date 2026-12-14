import json
import subprocess
import sys
from pathlib import Path

import pytest
import webui as w


@pytest.fixture
def project(tmp_path):
    w.init(tmp_path)
    return tmp_path


def test_parallel_browsers(project):
    cmd = [sys.executable, str(Path(w.__file__).resolve()), 'run', str(project)]
    processes = [subprocess.Popen(cmd, stdout=subprocess.PIPE) for _ in range(2)]
    for p in processes:
        out, _ = p.communicate(timeout=90)
        assert p.returncode == 0, out
    a, b = w.status(project)
    assert a['owner'] != b['owner'] and a['account'] != b['account']
    assert max(a['started'], b['started']) < min(a['ended'], b['ended'])
    for row in (a, b):
        folder = project / 'runs' / row['batch'] / row['id']
        assert (folder / 'result.png').stat().st_size > 0
        assert row['state'] == 'passed'


def test_work_only_reports_claimed_jobs(project, monkeypatch, capsys):
    cfg = w.settings(project)
    cfg['workers'] = 1
    (project / 'suite.json').write_text(json.dumps(cfg))
    first = w.submit(project)
    second = w.submit(project)

    def finish(root, job):
        assert job['batch'] == first
        other = subprocess.run([sys.executable, str(Path(w.__file__).resolve()), 'status', str(root)],
                               capture_output=True, check=True)
        assert len(json.loads(other.stdout)) == 2
        with w.db(root) as con:
            con.execute("UPDATE jobs SET state='failed',owner=999 WHERE batch=?", (second,))
        return 'passed'

    monkeypatch.setattr(w, 'execute', finish)
    monkeypatch.setattr(sys, 'argv', ['webui', 'work', str(project)])
    assert w.main() == 0
    assert [row['batch'] for row in json.loads(capsys.readouterr().out)] == [first]


def test_missing_snapshot_is_held(project):
    batch = w.submit(project)
    row, = w.status(project, batch)
    (project / 'runs' / batch / row['id'] / 'test_demo.py').unlink()
    w.drain(project, batch)
    result, = w.status(project, batch)
    assert result['state'] == 'held'
    assert json.loads(result['spec'])['hold_reason'] == 'snapshot_FileNotFoundError'


def test_lock(project):
    first = w.submit(project)
    cfg = w.settings(project)
    cfg['cases'][0].update(shared=[], exclusive=['form'])
    (project / 'suite.json').write_text(json.dumps(cfg))
    second = w.submit(project)
    assert w.claim(project, first)
    assert w.claim(project, second) is None
    with w.db(project) as con:
        con.execute("UPDATE jobs SET state='passed' WHERE batch=?", (first,))
    assert w.claim(project, second)
    assert w.claim(project, w.submit(project)) is None


def test_quota(project):
    cfg = w.settings(project)
    cfg['accounts'].append('third')
    (project / 'suite.json').write_text(json.dumps(cfg))
    for _ in range(3):
        w.submit(project)
    assert w.claim(project) and w.claim(project)
    assert w.claim(project) is None


def test_snapshot_and_hold(project):
    batch = w.submit(project)
    job = w.claim(project)
    folder = project / 'runs' / batch / job['id']
    (folder / 'test_demo.py').write_text('raise Exception')
    assert w.execute(project, job) == 'held'


def test_invalid_path(project):
    cfg = w.settings(project)
    cfg['cases'][0]['script'] = '../test_bad.py'
    (project / 'suite.json').write_text(json.dumps(cfg))
    with pytest.raises(ValueError):
        w.submit(project)


def test_cancel(project, monkeypatch):
    w.submit(project)
    job = w.status(project)[0]['id']
    monkeypatch.setattr(sys, 'argv', ['webui', 'cancel', str(project), '--job', job])
    assert w.main() == 0
    assert not w.claim(project)
    assert w.status(project)[0]['state'] == 'cancelled'


def test_held_job_requires_manual_release(project, monkeypatch):
    batch = w.submit(project)
    job = w.claim(project, batch)
    with w.db(project) as con:
        con.execute("UPDATE jobs SET state='held' WHERE id=?", (job['id'],))

    assert w.claim(project, batch) is None
    monkeypatch.setattr(sys, 'argv', ['webui', 'release', str(project), '--job', job['id']])
    with pytest.raises(SystemExit):
        w.main()
    assert w.status(project)[0]['state'] == 'held'

    monkeypatch.setattr(sys, 'argv', ['webui', 'release', str(project), '--job', job['id'],
                                      '--confirmed-stopped-and-clean'])
    assert w.main() == 0
    assert w.status(project)[0]['state'] == 'interrupted'
    assert w.claim(project, batch) is None


def test_work_exit_code_ignores_completed_history(project, monkeypatch):
    with w.db(project) as con:
        con.execute("INSERT INTO jobs(id,batch,spec,digest,state) VALUES('old','old-batch','{}','x','failed')")
    w.submit(project)

    monkeypatch.setattr(w, 'execute', lambda root, job: 'passed')
    monkeypatch.setattr(sys, 'argv', ['webui', 'work', str(project)])
    assert w.main() == 0
    assert w.status(project)[0]['state'] == 'failed'
    assert w.status(project)[1]['state'] == 'passed'
