from pathlib import Path

import demo
import webui


def test_demo_end_to_end():
    result = demo.run()
    assert dict(result['report']['counts']) == {'passed': 3, 'failed': 1}
    html = Path(result['report']['html']).read_text(encoding='utf8')
    for key in ('EXP-001-v1', 'EXP-002-v1', 'EXP-003-v1', 'EXP-004-v1'):
        assert key in html
    assert 'test-failed-1.png' in html
    rows = webui.status(result['project'], result['batch'])
    assert {row['account'] for row in rows} <= {'林夏', '周远'}
