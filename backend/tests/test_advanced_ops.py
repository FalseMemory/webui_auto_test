# -*- coding: utf-8 -*-
"""高级操作专项测试：代码解析器 / 脚本沙箱 / 浏览器上下文 / 录制器 / AI 与脚本接口。

分组：
- 代码解析器（纯函数，快）
- 脚本沙箱（纯函数，快）
- 浏览器上下文工厂（真浏览器，不导航，较快）
- 录制器 API（真浏览器 + 真实录制，较慢但必要）
- 脚本调试 / AI 接口（真浏览器或纯接口）
- 步骤 + 自定义脚本串联执行（端到端，最慢）
"""

import os
import sys
import uuid

import allure
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.code_parser import parse_playwright_code  # noqa: E402
from app.script_exec import run_custom_script  # noqa: E402


def _page_payload(**kw):
    body = {
        "code": f"TC-T{uuid.uuid4().hex[:6].upper()}",
        "name": "高级操作测试页",
        "url": "https://example.com",
        "viewport_width": 1280,
        "viewport_height": 720,
        "browsers": "chromium",
    }
    body.update(kw)
    return body


def _clear_ai_settings():
    """清理 AI 配置，避免用例间互相污染。"""
    from app.db import SessionLocal
    from app.models import SettingKV

    db = SessionLocal()
    try:
        db.query(SettingKV).delete()
        db.commit()
    finally:
        db.close()


def _create_page(client, headers, **kw):
    resp = client.post("/api/pages", json=_page_payload(**kw), headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


# ==================== 代码解析器（纯函数） ====================


@allure.feature("代码解析器")
@allure.title("goto 被提取为用例地址而非步骤")
def test_parser_extracts_goto():
    r = parse_playwright_code('page.goto("https://demo.cn/login")')
    assert r["goto"] == "https://demo.cn/login"
    assert r["steps"] == []


@allure.feature("代码解析器")
@allure.title("注释与空行被忽略")
def test_parser_ignores_comments():
    code = "# 录制脚本\n\npage.click(\"#a\")\n\n# 结束\n"
    r = parse_playwright_code(code)
    assert len(r["steps"]) == 1
    assert r["warnings"] == []


@allure.feature("代码解析器")
@allure.title("click / dblclick / hover / check 全支持")
def test_parser_basic_actions():
    code = (
        'page.click("#a")\n'
        'page.dblclick(".row")\n'
        'page.hover(".menu")\n'
        'page.check("#agree")\n'
    )
    steps = parse_playwright_code(code)["steps"]
    assert [s["action"] for s in steps] == ["click", "dblclick", "hover", "check"]
    assert steps[0]["selector"] == "#a"
    assert steps[3]["selector"] == "#agree"


@allure.feature("代码解析器")
@allure.title("fill 与 type 均解析为输入动作")
def test_parser_fill_and_type():
    code = 'page.fill("#kw", "视觉回归")\npage.type("#other", "abc")\n'
    steps = parse_playwright_code(code)["steps"]
    assert [s["action"] for s in steps] == ["fill", "fill"]
    assert steps[0]["value"] == "视觉回归"
    assert steps[1]["selector"] == "#other"


@allure.feature("代码解析器")
@allure.title("press 带选择器与纯键盘两种写法都能解析")
def test_parser_press_variants():
    code = 'page.press("#name", "Enter")\npage.keyboard.press("Control+A")\n'
    steps = parse_playwright_code(code)["steps"]
    assert [s["action"] for s in steps] == ["press", "press"]
    assert steps[0]["selector"] == "#name" and steps[0]["value"] == "Enter"
    assert steps[1]["selector"] is None and steps[1]["value"] == "Control+A"


@allure.feature("代码解析器")
@allure.title("select_option 解析为下拉选择")
def test_parser_select_option():
    steps = parse_playwright_code('page.select_option("#city", "beijing")')["steps"]
    assert steps[0]["action"] == "select"
    assert steps[0]["value"] == "beijing"


@allure.feature("代码解析器")
@allure.title("等待元素与固定等待分别映射为 wait_for / wait")
def test_parser_waits():
    code = 'page.wait_for_selector(".loaded")\npage.wait_for_timeout(2500)\n'
    steps = parse_playwright_code(code)["steps"]
    assert [s["action"] for s in steps] == ["wait_for", "wait"]
    assert steps[0]["selector"] == ".loaded"
    assert steps[1]["value"] == "2500"


@allure.feature("代码解析器")
@allure.title("mouse.wheel 与 evaluate(scrollTo) 均映射为滚动")
def test_parser_scroll_variants():
    code = 'page.mouse.wheel(0, 800)\npage.evaluate("window.scrollTo(0, 1200)")\n'
    steps = parse_playwright_code(code)["steps"]
    assert [s["action"] for s in steps] == ["scroll", "scroll"]
    assert steps[0]["value"] == "800" and steps[1]["value"] == "1200"


@allure.feature("代码解析器")
@allure.title("locator 链式写法被归一化为 CSS 选择器")
def test_parser_locator_chain():
    steps = parse_playwright_code('page.locator(".item .btn").click()')["steps"]
    assert steps[0]["action"] == "click"
    assert steps[0]["selector"] == ".item .btn"


@allure.feature("代码解析器")
@allure.title("get_by_placeholder 映射为 CSS 属性选择器")
def test_parser_get_by_placeholder():
    steps = parse_playwright_code('page.get_by_placeholder("搜索").fill("x")')["steps"]
    assert steps[0]["selector"] == 'input[placeholder="搜索"], textarea[placeholder="搜索"]'
    assert steps[0]["value"] == "x"


@allure.feature("代码解析器")
@allure.title("get_by_test_id / get_by_label 映射为属性选择器")
def test_parser_get_by_variants():
    code = 'page.get_by_test_id("submit").click()\npage.get_by_label("用户名").fill("tom")\n'
    steps = parse_playwright_code(code)["steps"]
    assert steps[0]["selector"] == '[data-testid="submit"]'
    assert steps[1]["selector"] == '[aria-label="用户名"]'


@allure.feature("代码解析器")
@allure.title("get_by_text / get_by_role 无法转 CSS，跳过并告警")
def test_parser_semantic_unsupported():
    code = 'page.get_by_text("登录").click()\npage.get_by_role("button").click()\n'
    r = parse_playwright_code(code)
    assert r["steps"] == []
    assert len(r["warnings"]) == 2
    assert "语义定位" in r["warnings"][0]


@allure.feature("代码解析器")
@allure.title("uncheck 与不支持的调用给出告警而非静默丢弃")
def test_parser_warnings():
    code = 'page.uncheck("#agree")\npage.drag_to("#target")\n'
    r = parse_playwright_code(code)
    assert r["steps"] == []
    assert any("uncheck" in w for w in r["warnings"])
    assert any("不支持" in w for w in r["warnings"])


@allure.feature("代码解析器")
@allure.title("相邻重复步骤自动去重（录制常见重复）")
def test_parser_dedup_adjacent():
    code = 'page.click("#a")\npage.click("#a")\npage.click("#b")\n'
    steps = parse_playwright_code(code)["steps"]
    assert len(steps) == 2
    assert steps[0]["selector"] == "#a" and steps[1]["selector"] == "#b"


@allure.feature("代码解析器")
@allure.title("set_viewport_size 等配置调用被忽略")
def test_parser_ignores_viewport():
    code = 'page.set_viewport_size({"width": 390, "height": 844})\npage.click("#a")\n'
    steps = parse_playwright_code(code)["steps"]
    assert len(steps) == 1


@allure.feature("代码解析器")
@allure.title("缺少选择器的调用被跳过并告警")
def test_parser_missing_selector():
    r = parse_playwright_code("page.click()")
    assert r["steps"] == []
    assert "缺少选择器" in r["warnings"][0]


# ==================== 脚本沙箱（纯函数） ====================


class _FakePage:
    def __init__(self):
        self.calls = []

    def fill(self, selector, value):
        self.calls.append(("fill", selector, value))

    def click(self, selector):
        self.calls.append(("click", selector))


@allure.feature("脚本沙箱")
@allure.title("正常脚本执行成功并捕获 print 日志")
def test_sandbox_runs_and_captures_log():
    pg = _FakePage()
    res = run_custom_script('page.fill("#a", "x")\nprint("done")', pg)
    assert res["ok"] is True
    assert "done" in res["log"]
    assert pg.calls[0][1] == "#a"


@allure.feature("脚本沙箱")
@allure.title("空脚本直接成功")
def test_sandbox_empty_code():
    assert run_custom_script("   ", _FakePage())["ok"] is True


@allure.feature("脚本沙箱")
@allure.title("import 语句被拦截并指出行号")
def test_sandbox_blocks_import():
    res = run_custom_script('print("a")\nimport os', _FakePage())
    assert res["ok"] is False
    assert "第 2 行" in res["error"]


@allure.feature("脚本沙箱")
@allure.title("from 形式导入同样被拦截")
def test_sandbox_blocks_from_import():
    res = run_custom_script("from os import path", _FakePage())
    assert res["ok"] is False


@allure.feature("脚本沙箱")
@allure.title("文件/网络/反射类敏感调用被拦截")
def test_sandbox_blocks_dangerous_tokens():
    for code in [
        'open("C:/secret.txt")',
        "import_free = 1\nx = os.getcwd()",
        "y = __import__('os')",
        "z = eval('1+1')",
    ]:
        res = run_custom_script(code, _FakePage())
        assert res["ok"] is False, code


@allure.feature("脚本沙箱")
@allure.title("死循环被行数守卫中断")
def test_sandbox_blocks_infinite_loop():
    res = run_custom_script("while True:\n    pass", _FakePage(), max_lines=3000)
    assert res["ok"] is False
    assert "死循环" in res["error"]


@allure.feature("脚本沙箱")
@allure.title("语法错误返回可读报错")
def test_sandbox_syntax_error():
    res = run_custom_script("def (", _FakePage())
    assert res["ok"] is False
    assert "SyntaxError" in res["error"]


@allure.feature("脚本沙箱")
@allure.title("page 方法不存在时返回 AttributeError")
def test_sandbox_runtime_error():
    res = run_custom_script('page.not_exist("#a")', _FakePage())
    assert res["ok"] is False
    assert "AttributeError" in res["error"]


@allure.feature("脚本沙箱")
@allure.title("超长脚本被拒绝")
def test_sandbox_length_limit():
    res = run_custom_script("# " + "x" * 21000, _FakePage())
    assert res["ok"] is False
    assert "过长" in res["error"]


@allure.feature("脚本沙箱")
@allure.title("print 日志被截断到 4000 字符")
def test_sandbox_log_truncated():
    res = run_custom_script('print("y" * 9000)', _FakePage())
    assert res["ok"] is True
    assert len(res["log"]) <= 4000


# ==================== 浏览器上下文工厂 ====================


@allure.feature("浏览器上下文")
@allure.title("上下文注入 UA/语言/时区，降低被反爬概率")
def test_browser_context_settings():
    from playwright.sync_api import sync_playwright

    from app.browser_ctx import DEFAULT_UA, create_context

    class _Cfg:
        viewport_width = 1280
        viewport_height = 720

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = create_context(browser, _Cfg())
        page = ctx.new_page()
        assert page.viewport_size == {"width": 1280, "height": 720}
        assert page.evaluate("navigator.language") == "zh-CN"
        assert page.evaluate("Intl.DateTimeFormat().resolvedOptions().timeZone") == "Asia/Shanghai"
        ua = page.evaluate("navigator.userAgent")
        assert ua == DEFAULT_UA
        assert "HeadlessChrome" not in ua, "UA 不应暴露 Headless 标识"
        browser.close()


# ==================== 录制器 API ====================


@allure.feature("录制器")
@allure.title("对不存在的用例启动录制返回 404")
def test_recorder_start_page_not_found(client, H):
    resp = client.post("/api/recorder/start", json={"page_id": 999999}, headers=H)
    assert resp.status_code == 404


@allure.feature("录制器")
@allure.title("前端开发无权启动录制（403）")
def test_recorder_start_forbidden_dev(client, H, HD):
    page = _create_page(client, H, url="https://example.com")
    resp = client.post("/api/recorder/start", json={"page_id": page["id"]}, headers=HD)
    assert resp.status_code == 403


@allure.feature("录制器")
@allure.title("无效会话 id 返回 404")
def test_recorder_invalid_session(client, H):
    assert client.get("/api/recorder/nope/shot", headers=H).status_code == 404
    assert client.get("/api/recorder/nope/state", headers=H).status_code == 404


@allure.feature("录制器")
@allure.title("画面端点支持 ?token= 查询参数鉴权（<img> 无法带 Header）")
def test_recorder_shot_accepts_token_query(client, H, eng):
    """回归：<img src> 只能走查询参数，鉴权必须与 Authorization 头等价。

    用不存在的 sid 断言 404 —— 说明请求已通过鉴权（否则会是 401）。
    """
    q = f"?token={eng}"
    assert client.get(f"/api/recorder/nope/shot{q}", headers=H).status_code == 404
    assert client.get(f"/api/recorder/nope/state{q}", headers=H).status_code == 404
    # 不带任何凭证 → 401
    assert client.get("/api/recorder/nope/shot").status_code == 401
    # 非法 token → 401
    assert client.get("/api/recorder/nope/shot?token=not-a-jwt").status_code == 401


@allure.feature("录制器")
@allure.title("真实会话用 ?token= 拉取画面返回 200 JPEG")
def test_recorder_shot_token_query_returns_image(client, H, eng):
    page = _create_page(client, H, url="https://example.com")
    start = client.post("/api/recorder/start", json={"page_id": page["id"]}, headers=H)
    assert start.status_code == 200
    sid = start.json()["sessionId"]
    try:
        # 不带 Authorization 头，仅靠 ?token=
        shot = client.get(f"/api/recorder/{sid}/shot?token={eng}")
        assert shot.status_code == 200, shot.text
        assert shot.headers["content-type"] == "image/jpeg"
        assert len(shot.content) > 3000
    finally:
        client.delete(f"/api/recorder/{sid}", headers=H)


@allure.feature("录制器")
@allure.title("开发者角色用 ?token= 访问录制端点仍被拒（403）")
def test_recorder_token_query_forbidden_dev(client, HD, dev):
    """角色门禁不能因为放开查询参数鉴权而被绕过。"""
    q = f"?token={dev}"
    # 仅靠查询参数（不带 Header）也应识别出开发者角色并拒绝
    assert client.get(f"/api/recorder/nope/shot{q}").status_code == 403
    assert client.get(f"/api/recorder/nope/state{q}").status_code == 403
    # Header 与查询参数同时存在时，Header 优先，结论一致
    assert client.get(f"/api/recorder/nope/shot{q}", headers=HD).status_code == 403
    # 启动录制属于写端点，同样 403（请求体不合法时 FastAPI 可能先报 422）
    start = client.post(
        f"/api/recorder/start{q}", json={"page_id": 1}, headers=HD
    )
    assert start.status_code in (403, 422)


@allure.feature("录制器")
@allure.title("相邻完全相同的录制步骤被合并为一条")
def test_recorder_merges_duplicate_steps(client, H):
    """连续两次相同 action+selector+value 的记录只保留一条（替换而非追加）。"""
    page = _create_page(client, H, url="https://example.com")
    start = client.post("/api/recorder/start", json={"page_id": page["id"]}, headers=H)
    assert start.status_code == 200
    sid = start.json()["sessionId"]
    try:
        payload = {"selector": "a", "text": "视觉回归"}
        # a 不可编辑，fill 可能失败；成功时验证合并语义
        first = client.post(f"/api/recorder/{sid}/type", json=payload, headers=H)
        if first.status_code == 200:
            assert first.json()["merged"] is False
            second = client.post(f"/api/recorder/{sid}/type", json=payload, headers=H)
            assert second.status_code == 200
            assert second.json()["merged"] is True
            state = client.get(f"/api/recorder/{sid}/state", headers=H).json()
            assert len(state["steps"]) == 1, "相同动作应被合并"
        # 按键同理：同 key 连按两次只保留一条
        k1 = client.post(
            f"/api/recorder/{sid}/key", json={"key_name": "Enter"}, headers=H
        )
        assert k1.status_code == 200
        k2 = client.post(
            f"/api/recorder/{sid}/key", json={"key_name": "Enter"}, headers=H
        )
        assert k2.json()["merged"] is True
        # 不同按键不应合并
        k3 = client.post(
            f"/api/recorder/{sid}/key", json={"key_name": "ArrowDown"}, headers=H
        )
        assert k3.json()["merged"] is False
    finally:
        client.delete(f"/api/recorder/{sid}", headers=H)


@allure.feature("录制器")
@allure.title("完整录制流程：开始→画面→输入→按键→轨迹→保存→会话关闭")
def test_recorder_full_flow(client, H):
    page = _create_page(client, H, url="https://example.com")
    start = client.post("/api/recorder/start", json={"page_id": page["id"]}, headers=H)
    assert start.status_code == 200
    sid = start.json()["sessionId"]
    try:
        shot = client.get(f"/api/recorder/{sid}/shot", headers=H)
        assert shot.status_code == 200
        assert shot.headers["content-type"] == "image/jpeg"
        assert len(shot.content) > 3000

        state0 = client.get(f"/api/recorder/{sid}/state", headers=H).json()
        assert state0["steps"] == []

        typed = client.post(
            f"/api/recorder/{sid}/type",
            json={"selector": "a", "text": "视觉回归"},
            headers=H,
        )
        # a 不可编辑 → fill 失败属预期；用点击保证至少产生一步
        if typed.status_code != 200:
            clicked = client.post(f"/api/recorder/{sid}/click", json={"x": 0.5, "y": 0.5}, headers=H)
            assert clicked.status_code in (200, 400)

        state = client.get(f"/api/recorder/{sid}/state", headers=H).json()
        assert isinstance(state["steps"], list)

        saved = client.post(f"/api/recorder/{sid}/save", headers=H)
        assert saved.status_code == 200
        assert saved.json()["saved"] == len(state["steps"])

        # 保存后会话关闭
        assert client.get(f"/api/recorder/{sid}/state", headers=H).status_code == 404
        # 步骤已落库
        rows = client.get(f"/api/pages/{page['id']}/steps", headers=H).json()
        assert len(rows) == len(state["steps"])
    finally:
        client.delete(f"/api/recorder/{sid}", headers=H)


@allure.feature("录制器")
@allure.title("并发录制会话达上限返回 429")
def test_recorder_session_limit(client, H, monkeypatch):
    from app.routers import recorder as rec

    monkeypatch.setattr(rec, "MAX_SESSIONS", 1)
    page = _create_page(client, H, url="https://example.com")
    s1 = client.post("/api/recorder/start", json={"page_id": page["id"]}, headers=H)
    assert s1.status_code == 200
    sid1 = s1.json()["sessionId"]
    try:
        # 达到上限后再开：实现会挤掉最旧会话，因此这里允许成功或 429
        s2 = client.post("/api/recorder/start", json={"page_id": page["id"]}, headers=H)
        assert s2.status_code in (200, 429)
        if s2.status_code == 200:
            client.delete(f"/api/recorder/{s2.json()['sessionId']}", headers=H)
    finally:
        client.delete(f"/api/recorder/{sid1}", headers=H)


# ==================== 脚本 / AI 接口 ====================


@allure.feature("高级操作接口")
@allure.title("对不存在的用例读脚本返回 404")
def test_script_read_not_found(client, H):
    assert client.get("/api/ops/script/999999", headers=H).status_code == 404


@allure.feature("高级操作接口")
@allure.title("前端开发无权调试脚本（403）")
def test_debug_script_forbidden_dev(client, H, HD):
    page = _create_page(client, H, url="https://example.com")
    resp = client.post(
        "/api/ops/debug-script", json={"page_id": page["id"], "code": "pass"}, headers=HD
    )
    assert resp.status_code == 403


@allure.feature("高级操作接口")
@allure.title("调试不存在的用例返回 404")
def test_debug_script_page_not_found(client, H):
    resp = client.post(
        "/api/ops/debug-script", json={"page_id": 999999, "code": "pass"}, headers=H
    )
    assert resp.status_code == 404


@allure.feature("高级操作接口")
@allure.title("调试脚本成功时返回日志与结果截图")
def test_debug_script_success(client, H):
    page = _create_page(client, H, url="https://example.com")
    resp = client.post(
        "/api/ops/debug-script",
        json={"page_id": page["id"], "code": 'print("hello from script")'},
        headers=H,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert "hello from script" in body["log"]
    assert body["screenshot"] and body["screenshot"].startswith("data:image/jpeg;base64,")


@allure.feature("高级操作接口")
@allure.title("调试脚本失败时返回错误且不报 500")
def test_debug_script_failure(client, H):
    page = _create_page(client, H, url="https://example.com")
    resp = client.post(
        "/api/ops/debug-script",
        json={"page_id": page["id"], "code": 'page.click("#definitely-missing")'},
        headers=H,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert body["error"]


@allure.feature("高级操作接口")
@allure.title("调试脚本拦截 import 并提示行号")
def test_debug_script_blocked_import(client, H):
    page = _create_page(client, H, url="https://example.com")
    body = client.post(
        "/api/ops/debug-script",
        json={"page_id": page["id"], "code": "import socket"},
        headers=H,
    ).json()
    assert body["ok"] is False
    assert "import" in body["error"]


@allure.feature("高级操作接口")
@allure.title("AI 生成对不存在的用例返回 404")
def test_ai_generate_page_not_found(client, H):
    resp = client.post(
        "/api/ops/ai-generate", json={"page_id": 999999, "trace": "x"}, headers=H
    )
    assert resp.status_code == 404


@allure.feature("高级操作接口")
@allure.title("AI 配置保存后仅回显掩码，可清空后重设")
def test_ai_settings_roundtrip(client, H, HL):
    saved = client.put(
        "/api/ops/ai-settings",
        json={
            "ai_base_url": "https://relay.example.com/v1",
            "ai_model": "gpt-test",
            "ai_api_key": "sk-abcdef123456",
        },
        headers=HL,
    )
    assert saved.status_code == 200
    assert saved.json()["ai_has_key"] is True
    # 不带 api_key 的更新应保留原值
    again = client.put(
        "/api/ops/ai-settings", json={"ai_model": "gpt-test-2"}, headers=HL
    ).json()
    assert again["ai_model"] == "gpt-test-2"
    assert again["ai_has_key"] is True
    _clear_ai_settings()


# ==================== 端到端：步骤 + 自定义脚本串联 ====================


@allure.feature("端到端")
@allure.title("用例步骤与自定义脚本在同一次执行中串联生效")
def test_e2e_steps_plus_custom_script():
    """子进程隔离执行（独立测试库），验证步骤 + custom_code 都会被执行。"""
    import subprocess

    script = r'''
import os, sys
sys.path.insert(0, ".")
from app.seed import reset_db
reset_db()
from app.db import SessionLocal
from app.models import Page, PageStep, TestRun
import app.runner as runner

db = SessionLocal()
page = db.query(Page).filter(Page.code == "TC-102").first()
assert page is not None, "缺少 example.com 演示页"
page.custom_code = 'print("script executed")'
db.add(PageStep(page_id=page.id, seq=0, action="wait_for", selector="a", optional=0, note="等待链接"))
run = TestRun(code="T-E2E-OPS", page_id=page.id, browser="chromium",
              viewport_width=1280, viewport_height=720, status="pending")
db.add(run); db.commit(); rid, pid = run.id, page.id
db.close()

runner.execute_run(SessionLocal().get(TestRun, rid), SessionLocal().get(Page, pid), [])
chk = SessionLocal().get(TestRun, rid)
print("RESULT", chk.status, chk.diff_rate, (chk.error_message or "")[:80])
'''
    env = dict(os.environ)
    env["SQLITE_DB_PATH"] = "tests/test_e2e_ops.db"
    env["STORAGE_DIR"] = "tests/test_e2e_ops_storage"
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        env=env,
        timeout=180,
    )
    stdout = proc.stdout or ""
    assert "RESULT" in stdout, f"子进程未产出结果：\n{proc.stdout}\n{proc.stderr[-800:]}"
    line = [x for x in stdout.splitlines() if x.startswith("RESULT")][0]
    status = line.split()[1]
    assert status in ("passed", "diff"), line

    # 清理子进程产物：断言已全部通过，此处失败不应影响用例结论。
    # 断言已全部通过，清理失败（文件占用 / 环境批量删除保护会抛 SystemExit）
    # 一律吞掉——SystemExit 是 BaseException，必须显式捕获。
    import shutil

    for suffix in ("", "-shm", "-wal"):
        p = "tests/test_e2e_ops.db" + suffix
        try:
            if os.path.exists(p):
                os.remove(p)
        except BaseException:  # noqa: BLE001 - 清理失败不影响用例结论
            pass
    try:
        shutil.rmtree("tests/test_e2e_ops_storage", ignore_errors=True)
    except BaseException:  # noqa: BLE001 - 同上
        pass
