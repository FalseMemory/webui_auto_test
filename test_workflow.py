import json
from pathlib import Path
import shutil
import sys

import pytest

import catalog
import knowledge
from test_catalog import commit
import webui
import workflow


def test_knowledge_layout(tmp_path):
    paths = knowledge.initialize(tmp_path)
    assert set(paths) == {f'K{i:02}' for i in range(1, 22)}
    base = tmp_path / 'knowledge'
    original = base / paths['K01']
    note = original / 'note.md'
    note.write_text('sample')
    moved = base / '测试模型知识' / '内部分类'
    original.rename(moved)
    assert knowledge.initialize(tmp_path)['K01'] == '测试模型知识/内部分类'
    assert not original.exists() and (moved / note.name).read_text() == 'sample'
    shutil.copytree(moved, original)
    with pytest.raises(ValueError, match='duplicate'):
        knowledge.inspect_tree(base)


def test_preserve_legacy_knowledge(tmp_path):
    base = tmp_path / 'knowledge'
    base.mkdir()
    (base / 'old.md').touch()
    with pytest.raises(ValueError):
        knowledge.initialize(tmp_path)
    assert list(base.iterdir()) == [base / 'old.md']


def test_requirement_to_regression(tmp_path):
    root = tmp_path / 'project'
    catalog.seed(root)
    webui.init(root)
    catalog.git(root, 'init')
    commit(root)
    assert 'assets/aw/form.py' in workflow.search(root, 'fill_name')['matches']
    inputs = tmp_path / 'inputs'
    inputs.mkdir()
    (inputs / 'req.md').write_text('姓名支持中文', encoding='utf8')
    (inputs / 'extra.pdf').touch()
    snapshot = workflow.intake(root, inputs)
    assert snapshot['skipped'] == ['extra.pdf']
    case = dict(key='FORM-003-v1', title='保存中文', source='req.md', steps=['输入中文', '保存'],
                input='测试', expected='测试', pages=['form'], aw=['form'], flows=['save'],
                script='check', shared=['form'], exclusive=[])
    plan = tmp_path / 'plan.json'
    workflow.dump(plan, dict(suite='feature', cases=[case]))
    result = workflow.draft(root, Path(snapshot['snapshot']), plan)
    assert not (root / 'suites/feature.json').exists()
    shutil.copytree(result['candidate'], root, dirs_exist_ok=True)
    commit(root)
    with pytest.raises(ValueError, match='Unapproved'):
        webui.submit(root, 'feature')
    entries = catalog.load(root, 'feature', 'HEAD')
    catalog.approve(root, entries, case['key'], 'Synthetic', entries[0][0]['digest'])
    rev = commit(root)
    for _ in range(2):
        batch = webui.submit(root, 'feature', rev)
        webui.drain(root, batch)
        report = workflow.report(root, batch)
        assert report['counts'] == {'passed': 1}
        assert rev in Path(report['html']).read_text(encoding='utf8')


def test_diagnosis(tmp_path):
    assert '证据' in workflow.diagnosis(tmp_path, 'failed')
    (tmp_path / 'junit.xml').write_text('<tests><failure message="AssertionError"/></tests>')
    assert '断言' in workflow.diagnosis(tmp_path, 'failed')
    assert '核对' in workflow.diagnosis(tmp_path, 'held')


def test_doctor_multiple_errors(monkeypatch, capsys):
    def broken(*args, **kwargs):
        raise OSError('private-path')
    monkeypatch.setattr(workflow, 'browser_version', broken)
    monkeypatch.setattr(workflow, 'dependency_check', broken)
    monkeypatch.setattr(sys, 'argv', ['workflow', 'doctor'])
    with pytest.raises(SystemExit) as exc:
        workflow.main()
    assert exc.value.code == 2
    output = capsys.readouterr().out
    assert 'private-path' not in output
    assert set(json.loads(output)['errors']) == {'dependencies', 'chromium'}


def test_queued_failure_exit(tmp_path, monkeypatch):
    webui.init(tmp_path)
    webui.submit(tmp_path)
    monkeypatch.setattr(webui, 'execute', lambda *args: 'failed')
    monkeypatch.setattr(sys, 'argv', ['webui', 'work', str(tmp_path)])
    assert webui.main() == 1
