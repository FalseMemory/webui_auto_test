"""一键演示：一个带缺陷的小系统 + 一条完整的测试流水线。

    python demo.py [--open]

流程：复制演示项目 -> 启动本地被测应用 -> 提交候选资产 -> 模拟评审签署 -> 并发执行 -> 生成 HTML 报告。
不需要模型 Key，只需要 requirements.txt 里的依赖与 Chromium。
"""
import argparse
import functools
import json
import os
import shutil
import threading
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import catalog
import webui
import workflow

HERE = Path(__file__).resolve().parent
DEMO_APP = HERE / 'demo' / 'app'
DEMO_PROJECT = HERE / 'demo' / 'project'
WORKDIR = HERE / '.runtime-demo'

GIT_ID = ('-c', 'user.name=Demo Reviewer', '-c', 'user.email=demo@example.invalid',
          '-c', 'commit.gpgsign=false')


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def git(root, *args):
    return catalog.git(root, *GIT_ID, *args).decode().strip()


def serve(directory):
    handler = functools.partial(QuietHandler, directory=str(directory))
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def width(text):
    return sum(2 if ord(ch) > 0x2E7F else 1 for ch in text)


def pad(text, size):
    return text + ' ' * max(0, size - width(text))


def run(open_report=False):
    if WORKDIR.exists():
        shutil.rmtree(WORKDIR)
    project = WORKDIR / 'project'
    shutil.copytree(DEMO_PROJECT, project)

    server = serve(DEMO_APP)
    url = f'http://127.0.0.1:{server.server_address[1]}/index.html'
    os.environ['DEMO_APP_URL'] = url
    print(f'被测应用  {url}')

    webui.init(project)
    (project / 'test_demo.py').unlink(missing_ok=True)
    git(project, 'init', '-q', '-b', 'main')
    git(project, 'add', '-A')
    git(project, 'commit', '-q', '-m', 'Add expense regression assets')

    entries = catalog.load(project, 'regression', 'HEAD')
    for spec, _ in entries:
        catalog.approve(project, entries, spec['key'], 'demo-reviewer', spec['digest'])
    git(project, 'add', 'reviews')
    git(project, 'commit', '-q', '-m', 'Review regression cases')
    revision = git(project, 'rev-parse', 'HEAD')
    settings = webui.settings(project)
    print(f'评审签署  {len(entries)} 个用例 -> {revision[:8]}')

    batch = webui.submit(project, 'regression', revision)
    print(f'并发执行  workers={settings["workers"]} accounts={len(settings["accounts"])} suite=regression')
    webui.drain(project, batch)

    print()
    rows = webui.status(project, batch)
    for row in rows:
        spec = json.loads(row['spec'])
        finding = workflow.diagnosis(project / 'runs' / batch / row['id'], row['state'])
        print(f'  {pad(row["state"].upper(), 8)}{pad(spec["key"], 14)}{pad(spec.get("title", ""), 32)}{finding}')
    print()

    result = workflow.report(project, batch)
    counts = result['counts']
    owned = [k for k in ('passed', 'failed', 'held') if counts.get(k)]
    summary = ' / '.join(f'{k} {counts[k]}' for k in owned) or '无结果'
    print(f'合计 {len(rows)} 个用例：{summary}')
    print(f'报告  {result["html"]}')
    server.shutdown()
    if open_report:
        webbrowser.open(Path(result['html']).as_uri())
    return dict(project=project, batch=batch, report=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--open', action='store_true', help='运行结束后用默认浏览器打开报告')
    args = parser.parse_args()
    run(args.open)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
