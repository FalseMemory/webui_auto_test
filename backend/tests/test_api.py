# -*- coding: utf-8 -*-
"""视觉回归测试平台 API 集成测试。

覆盖：健康检查 / 登录鉴权 / 用例与忽略区域 / 任务与截图 /
差异审核 / 缺陷状态机 / 统计报告导出 / 对比引擎单元用例。
"""

import os
import uuid

import allure
import pytest

# ---------------- 工具 ----------------


def _page_payload(code=None, **kw):
    body = {
        "code": code or f"TC-T{uuid.uuid4().hex[:6].upper()}",
        "name": kw.pop("name", "测试用例"),
        "url": kw.pop("url", "https://example.com/test"),
        "viewport_width": kw.pop("viewport_width", 1280),
        "viewport_height": kw.pop("viewport_height", 720),
        "browsers": kw.pop("browsers", "chromium"),
    }
    body.update(kw)
    return body


def _clear_ai_settings():
    """清理 AI 配置，保证「未配置」类用例的确定性。"""
    from app.db import SessionLocal
    from app.models import SettingKV

    db = SessionLocal()
    try:
        db.query(SettingKV).delete()
        db.commit()
    finally:
        db.close()


def _make_diff_row(
    page_id: int, status: str = "pending", rate: float = 0.02, with_current: bool = False
):
    """离线构造一条任务 + 对比结果（不触发 playwright）。

    with_current=True 时额外生成 current 截图文件与记录，
    供「接受为新基线」等依赖截图文件的审核动作使用。
    """
    from app.db import SessionLocal
    from app.models import DiffResult, TestRun
    from datetime import datetime

    db = SessionLocal()
    try:
        code = f"T-TEST-{uuid.uuid4().hex[:6].upper()}"
        run = TestRun(
            code=code,
            page_id=page_id,
            browser="chromium",
            viewport_width=1280,
            viewport_height=720,
            status="diff" if status == "pending" else status,
            diff_rate=rate,
            started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        db.add(run)
        db.flush()
        if with_current:
            from PIL import Image

            from app.config import settings
            from app.models import Screenshot

            shot_dir = os.path.join(settings.STORAGE_DIR, f"TC-TEST-{run.id}")
            os.makedirs(shot_dir, exist_ok=True)
            current_path = os.path.join(shot_dir, "current.png")
            Image.new("RGB", (320, 240), (200, 200, 200)).save(current_path)
            db.add(Screenshot(run_id=run.id, kind="current", file_path=current_path))
        diff = DiffResult(
            run_id=run.id,
            page_id=page_id,
            pixel_diff_rate=rate,
            layout_diff_count=0,
            content_diff_count=0,
            regions=[
                {"x": 0, "y": 0, "width": 100, "height": 50,
                 "level": "pixel", "severity": "minor", "description": "测试区域"}
            ]
            if status == "pending"
            else [],
            status=status,
        )
        db.add(diff)
        db.commit()
        return run.id, diff.id
    finally:
        db.close()


# ---------------- 健康检查 ----------------


@allure.feature("健康检查")
@allure.title("GET /health 返回 200 且含应用名")
def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "视觉回归" in body["app"]


# ---------------- 登录鉴权 ----------------


@allure.feature("登录鉴权")
@allure.title("正确账号登录返回 accessToken 与角色标签")
def test_login_ok(client):
    resp = client.post(
        "/api/auth/login", json={"username": "li_test", "password": "test123"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["accessToken"]
    assert body["user"]["username"] == "li_test"
    assert body["user"]["roleLabel"] == "测试工程师"


@allure.feature("登录鉴权")
@allure.title("错误密码返回 401")
def test_login_wrong_password(client):
    resp = client.post(
        "/api/auth/login", json={"username": "li_test", "password": "bad"}
    )
    assert resp.status_code == 401


@allure.feature("登录鉴权")
@allure.title("不存在的用户返回 401")
def test_login_unknown_user(client):
    resp = client.post(
        "/api/auth/login", json={"username": "ghost_user", "password": "x"}
    )
    assert resp.status_code == 401


@allure.feature("登录鉴权")
@allure.title("三个种子账号角色标签正确")
def test_seed_roles(client):
    for username, password, label in [
        ("li_test", "test123", "测试工程师"),
        ("zhang_dev", "dev123", "前端开发"),
        ("zhao_lead", "lead123", "测试 Lead"),
    ]:
        resp = client.post(
            "/api/auth/login", json={"username": username, "password": password}
        )
        assert resp.status_code == 200
        assert resp.json()["user"]["roleLabel"] == label


@allure.feature("登录鉴权")
@allure.title("GET /api/auth/me 返回当前用户")
def test_me(client, H):
    resp = client.get("/api/auth/me", headers=H)
    assert resp.status_code == 200
    assert resp.json()["username"] == "li_test"


@allure.feature("登录鉴权")
@allure.title("未携带 token 访问受保护接口返回 401")
def test_protected_without_token(client):
    resp = client.get("/api/pages")
    assert resp.status_code == 401


# ---------------- 用例管理 ----------------


@allure.feature("用例管理")
@allure.title("用例列表包含种子用例且为 camelCase 契约")
def test_pages_list(client, H):
    resp = client.get("/api/pages", headers=H)
    assert resp.status_code == 200
    items = resp.json()
    assert isinstance(items, list) and len(items) >= 3
    codes = {p["code"] for p in items}
    assert {"TC-001", "TC-002", "TC-003"} <= codes
    assert "viewportWidth" in items[0]
    assert "ignoreRegions" in items[0]


@allure.feature("用例管理")
@allure.title("关键字搜索用例")
def test_pages_keyword(client, H):
    resp = client.get("/api/pages", params={"keyword": "百度"}, headers=H)
    assert resp.status_code == 200
    assert any(p["name"] == "百度首页" for p in resp.json())


@allure.feature("用例管理")
@allure.title("测试工程师创建用例成功")
def test_page_create(client, H):
    resp = client.post("/api/pages", json=_page_payload(), headers=H)
    assert resp.status_code == 201
    assert resp.json()["enabled"] is True


@allure.feature("用例管理")
@allure.title("重复编号创建返回 409")
def test_page_create_dup_code(client, H):
    body = _page_payload()
    assert client.post("/api/pages", json=body, headers=H).status_code == 201
    resp = client.post("/api/pages", json=body, headers=H)
    assert resp.status_code == 409


@allure.feature("用例管理")
@allure.title("前端开发无权创建用例（403）")
def test_page_create_forbidden_dev(client, HD):
    resp = client.post("/api/pages", json=_page_payload(), headers=HD)
    assert resp.status_code == 403


@allure.feature("用例管理")
@allure.title("局部更新用例字段")
def test_page_update(client, H):
    created = client.post("/api/pages", json=_page_payload(), headers=H).json()
    resp = client.patch(
        f"/api/pages/{created['id']}", json={"name": "改名后的用例"}, headers=H
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "改名后的用例"


@allure.feature("用例管理")
@allure.title("Lead 删除无引用用例成功（204）")
def test_page_delete_by_lead(client, H, HL):
    created = client.post("/api/pages", json=_page_payload(), headers=H).json()
    resp = client.delete(f"/api/pages/{created['id']}", headers=HL)
    assert resp.status_code == 204


@allure.feature("用例管理")
@allure.title("工程师无权删除用例（403）")
def test_page_delete_by_engineer_403(client, H):
    created = client.post("/api/pages", json=_page_payload(), headers=H).json()
    resp = client.delete(f"/api/pages/{created['id']}", headers=H)
    assert resp.status_code == 403


@allure.feature("用例管理")
@allure.title("删除有测试记录的用例返回 409")
def test_page_delete_with_runs_409(client, HL):
    resp = client.get("/api/pages", params={"keyword": "TC-001"}, headers=HL)
    page_id = resp.json()[0]["id"]
    resp = client.delete(f"/api/pages/{page_id}", headers=HL)
    assert resp.status_code == 409


@allure.feature("忽略区域")
@allure.title("忽略区域增删查闭环")
def test_ignore_region_crud(client, H):
    created = client.post("/api/pages", json=_page_payload(), headers=H).json()
    pid = created["id"]
    resp = client.post(
        f"/api/pages/{pid}/ignore-regions",
        json={"name": "时间戳", "x": 100, "y": 200, "width": 300, "height": 40},
        headers=H,
    )
    assert resp.status_code == 201
    region_id = resp.json()["id"]
    assert region_id > 0
    resp = client.get(f"/api/pages/{pid}/ignore-regions", headers=H)
    assert len(resp.json()) == 1
    assert resp.json()[0]["name"] == "时间戳"
    resp = client.delete(f"/api/pages/{pid}/ignore-regions/{region_id}", headers=H)
    assert resp.status_code == 204


# ---------------- 测试任务 ----------------


@allure.feature("测试任务")
@allure.title("任务列表为分页结构且含任务编号")
def test_runs_list_paged(client, H):
    resp = client.get("/api/runs", headers=H)
    assert resp.status_code == 200
    body = resp.json()
    assert {"total", "page", "pageSize", "items"} <= set(body.keys())
    assert all("code" in r for r in body["items"])


@allure.feature("测试任务")
@allure.title("任务列表按浏览器筛选")
def test_runs_filter_browser(client, H):
    resp = client.get("/api/runs", params={"browser": "firefox"}, headers=H)
    assert resp.status_code == 200
    assert all(r["browser"] == "firefox" for r in resp.json()["items"])


@allure.feature("测试任务")
@allure.title("对不存在的用例创建任务返回 404")
def test_run_create_page_not_found(client, H):
    resp = client.post(
        "/api/runs", json={"page_id": 999999, "browser": "chromium"}, headers=H
    )
    assert resp.status_code == 404


@allure.feature("测试任务")
@allure.title("未启用的浏览器返回 400")
def test_run_create_browser_disabled(client, H):
    resp = client.get("/api/pages", params={"keyword": "TC-001"}, headers=H)
    page_id = resp.json()[0]["id"]
    resp = client.post(
        "/api/runs", json={"page_id": page_id, "browser": "webkit"}, headers=H
    )
    assert resp.status_code == 400


@allure.feature("测试任务")
@allure.title("前端开发无权执行测试（403）")
def test_run_create_forbidden_dev(client, HD):
    resp = client.post(
        "/api/runs", json={"page_id": 1, "browser": "chromium"}, headers=HD
    )
    assert resp.status_code == 403


# ---------------- 差异审核 ----------------


@allure.feature("差异审核")
@allure.title("差异列表分页 + camelCase 字段（含任务编号）")
def test_diffs_list(client, H):
    resp = client.get("/api/diffs", params={"pageSize": 5}, headers=H)
    assert resp.status_code == 200
    body = resp.json()
    assert body["pageSize"] == 5
    assert len(body["items"]) <= 5
    item = body["items"][0]
    assert "runCode" in item and "browser" in item
    assert "viewportWidth" in item and "viewportHeight" in item


@allure.feature("差异审核")
@allure.title("差异列表按用例筛选（pageId 别名生效）")
def test_diffs_filter_page(client, H):
    resp = client.get("/api/pages", params={"keyword": "百度"}, headers=H)
    page_id = resp.json()[0]["id"]
    _make_diff_row(page_id, status="pending")  # 种子库百度页无历史差异，先造一条
    resp = client.get("/api/diffs", params={"pageId": page_id}, headers=H)
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert items
    assert all(d["pageId"] == page_id for d in items)


@allure.feature("差异审核")
@allure.title("差异列表按状态筛选")
def test_diffs_filter_status(client, H):
    resp = client.get("/api/diffs", params={"status": "accepted"}, headers=H)
    assert resp.status_code == 200
    assert all(d["status"] == "accepted" for d in resp.json()["items"])


@allure.feature("差异审核")
@allure.title("非法审核动作返回 400")
def test_diff_review_invalid_action(client, H):
    _, diff_id = _make_diff_row(1, status="pending")
    resp = client.post(
        f"/api/diffs/{diff_id}/review",
        json={"action": "whatever"},
        headers=H,
    )
    assert resp.status_code == 400


@allure.feature("差异审核")
@allure.title("已审核差异不能重复审核（409）")
def test_diff_review_twice_409(client, H):
    _, diff_id = _make_diff_row(1, status="pending")
    first = client.post(
        f"/api/diffs/{diff_id}/review",
        json={"action": "ignored", "note": "测试忽略"},
        headers=H,
    )
    assert first.status_code == 200
    second = client.post(
        f"/api/diffs/{diff_id}/review", json={"action": "ignored"}, headers=H
    )
    assert second.status_code == 409


@allure.feature("差异审核")
@allure.title("标记为缺陷自动创建关联缺陷单")
def test_diff_review_mark_defect(client, H):
    _, diff_id = _make_diff_row(1, status="pending", rate=0.08)
    resp = client.post(
        f"/api/diffs/{diff_id}/review",
        json={"action": "defect", "severity": "severe", "note": "测试标记"},
        headers=H,
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "defect"
    defects = client.get("/api/defects", headers=H).json()
    linked = [d for d in defects if d.get("diffResultId") == diff_id]
    assert linked, "未自动创建缺陷"
    assert linked[0]["severity"] == "severe"
    assert linked[0]["source"] == "auto"


@allure.feature("差异审核")
@allure.title("接受为新基线后差异状态更新")
def test_diff_review_accepted(client, H):
    # accepted 会复制最近一次 current 截图，需先造带截图的任务
    _, diff_id = _make_diff_row(1, status="pending", with_current=True)
    resp = client.post(
        f"/api/diffs/{diff_id}/review",
        json={"action": "accepted", "note": "接受基线"},
        headers=H,
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "accepted"


# ---------------- 操作步骤（交互脚本） ----------------


@allure.feature("操作步骤")
@allure.title("批量保存操作步骤并按顺序返回")
def test_steps_save_and_list(client, H):
    created = client.post("/api/pages", json=_page_payload(), headers=H).json()
    pid = created["id"]
    resp = client.put(
        f"/api/pages/{pid}/steps",
        json=[
            {"action": "fill", "selector": "#kw", "value": "测试", "note": "输入"},
            {"action": "click", "selector": "#su", "optional": True},
            {"action": "wait", "value": "1000"},
        ],
        headers=H,
    )
    assert resp.status_code == 200
    items = resp.json()
    assert [s["seq"] for s in items] == [0, 1, 2]
    assert items[0]["action"] == "fill" and items[1]["optional"] == 1
    got = client.get(f"/api/pages/{pid}/steps", headers=H).json()
    assert len(got) == 3
    # 用例列表带步骤数
    pages = client.get("/api/pages", headers=H).json()
    target = [p for p in pages if p["id"] == pid][0]
    assert target["stepCount"] == 3


@allure.feature("操作步骤")
@allure.title("不支持的动作返回 400")
def test_steps_invalid_action(client, H):
    pid = client.post("/api/pages", json=_page_payload(), headers=H).json()["id"]
    resp = client.put(
        f"/api/pages/{pid}/steps", json=[{"action": "teleport"}], headers=H
    )
    assert resp.status_code == 400


@allure.feature("操作步骤")
@allure.title("click 未填选择器返回 400")
def test_steps_missing_selector(client, H):
    pid = client.post("/api/pages", json=_page_payload(), headers=H).json()["id"]
    resp = client.put(
        f"/api/pages/{pid}/steps", json=[{"action": "click"}], headers=H
    )
    assert resp.status_code == 400


@allure.feature("操作步骤")
@allure.title("wait 参数非毫秒数返回 400")
def test_steps_bad_wait_value(client, H):
    pid = client.post("/api/pages", json=_page_payload(), headers=H).json()["id"]
    resp = client.put(
        f"/api/pages/{pid}/steps",
        json=[{"action": "wait", "value": "abc"}],
        headers=H,
    )
    assert resp.status_code == 400


@allure.feature("操作步骤")
@allure.title("传入空数组可清空步骤（整体覆盖语义）")
def test_steps_clear(client, H):
    pid = client.post("/api/pages", json=_page_payload(), headers=H).json()["id"]
    client.put(
        f"/api/pages/{pid}/steps",
        json=[{"action": "click", "selector": "a"}],
        headers=H,
    )
    resp = client.put(f"/api/pages/{pid}/steps", json=[], headers=H)
    assert resp.status_code == 200
    assert resp.json() == []


@allure.feature("操作步骤")
@allure.title("前端开发无权修改步骤（403）")
def test_steps_forbidden_dev(client, H, HD):
    pid = client.post("/api/pages", json=_page_payload(), headers=H).json()["id"]
    resp = client.put(
        f"/api/pages/{pid}/steps", json=[{"action": "click", "selector": "a"}], headers=HD
    )
    assert resp.status_code == 403


# ---------------- 高级操作：脚本解析 / 手写 / AI ----------------


@allure.feature("高级操作")
@allure.title("Playwright 代码解析为操作步骤")
def test_parse_code(client, H):
    code = (
        'page.goto("https://example.com")\n'
        'page.fill("#kw", "视觉回归")\n'
        'page.click("#su")\n'
        'page.wait_for_timeout(1200)\n'
        'page.locator(".row").click()\n'
    )
    resp = client.post("/api/ops/parse-code", json={"code": code}, headers=H)
    assert resp.status_code == 200
    body = resp.json()
    assert body["goto"] == "https://example.com"
    actions = [s["action"] for s in body["steps"]]
    assert actions == ["fill", "click", "wait", "click"]
    assert body["steps"][0]["value"] == "视觉回归"
    assert body["steps"][2]["value"] == "1200"


@allure.feature("高级操作")
@allure.title("无法识别的代码行以告警返回而非静默丢弃")
def test_parse_code_warnings(client, H):
    resp = client.post(
        "/api/ops/parse-code",
        json={"code": 'page.click("#a")\nsome_unknown_call(1)'},
        headers=H,
    )
    assert resp.status_code == 200
    assert len(resp.json()["steps"]) == 1
    assert len(resp.json()["warnings"]) == 1


@allure.feature("高级操作")
@allure.title("未配置 AI 时生成接口优雅降级")
def test_ai_generate_without_key(client, H):
    _clear_ai_settings()
    pid = client.post("/api/pages", json=_page_payload(), headers=H).json()["id"]
    resp = client.post(
        "/api/ops/ai-generate", json={"page_id": pid, "trace": "点击登录"}, headers=H
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert "配置" in body["error"]


@allure.feature("高级操作")
@allure.title("AI 配置读取返回掩码，不泄露明文 key")
def test_ai_settings_masked(client, H, HL):
    _clear_ai_settings()
    client.put(
        "/api/ops/ai-settings",
        json={"ai_base_url": "https://api.example.com/v1", "ai_model": "gpt-x", "ai_api_key": "sk-1234567890abcdef"},
        headers=HL,
    )
    body = client.get("/api/ops/ai-settings", headers=H).json()
    assert body["ai_has_key"] is True
    assert "sk-1234567890abcdef" not in str(body)
    assert body["ai_model"] == "gpt-x"
    _clear_ai_settings()


@allure.feature("高级操作")
@allure.title("仅测试 Lead 可修改 AI 配置（工程师 403）")
def test_ai_settings_rbac(client, H):
    resp = client.put("/api/ops/ai-settings", json={"ai_model": "x"}, headers=H)
    assert resp.status_code == 403


@allure.feature("高级操作")
@allure.title("自定义脚本可保存并读回（手写模式）")
def test_script_save_and_read(client, H):
    pid = client.post("/api/pages", json=_page_payload(), headers=H).json()["id"]
    code = 'page.click("#login")\nprint("ok")'
    upd = client.patch(f"/api/pages/{pid}", json={"custom_code": code}, headers=H)
    assert upd.status_code == 200
    assert client.get(f"/api/ops/script/{pid}", headers=H).json()["code"] == code


@allure.feature("高级操作")
@allure.title("脚本内 import 被安全层拦截")
def test_script_blocks_import(client, H):
    from app.script_exec import run_custom_script

    class FakePage:
        pass

    res = run_custom_script("import os\nprint('x')", FakePage())
    assert res["ok"] is False
    assert "import" in res["error"]


@allure.feature("高级操作")
@allure.title("死循环脚本被行数守卫中断")
def test_script_blocks_infinite_loop(client, H):
    from app.script_exec import run_custom_script

    class FakePage:
        pass

    res = run_custom_script("while True:\n    pass", FakePage(), max_lines=5000)
    assert res["ok"] is False
    assert "死循环" in res["error"]


# ---------------- 用例语义（TC） ----------------


@allure.feature("用例管理")
@allure.title("不传编号时自动生成 TC-日期-序号")
def test_case_code_autogen(client, H):
    resp = client.post(
        "/api/cases",
        json={"name": "自动编号用例", "url": "https://example.com"},
        headers=H,
    )
    assert resp.status_code == 201
    code = resp.json()["code"]
    assert code.startswith("TC-")
    assert len(code.split("-")) == 3
    # 同日再创建，序号递增
    second = client.post(
        "/api/cases", json={"name": "第二个", "url": "https://example.com"}, headers=H
    ).json()["code"]
    assert int(second.split("-")[-1]) == int(code.split("-")[-1]) + 1


@allure.feature("用例管理")
@allure.title("创建用例可携带描述/前置条件/预期结果/优先级")
def test_case_create_with_case_fields(client, H):
    resp = client.post(
        "/api/cases",
        json={
            "name": "结算页视觉校验",
            "url": "https://example.com/pay",
            "description": "校验金额与支付方式区域",
            "preconditions": "购物车非空",
            "expected_result": "与基线一致",
            "priority": "P0",
        },
        headers=H,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["priority"] == "P0"
    assert body["description"] == "校验金额与支付方式区域"
    assert body["preconditions"] == "购物车非空"
    assert body["expectedResult"] == "与基线一致"
    # 默认 P1
    other = client.post(
        "/api/cases", json={"name": "普通用例", "url": "https://example.com"}, headers=H
    ).json()
    assert other["priority"] == "P1"


@allure.feature("用例管理")
@allure.title("非法优先级返回 400")
def test_case_bad_priority(client, H):
    resp = client.post(
        "/api/cases",
        json={"name": "错优先级", "url": "https://example.com", "priority": "P9"},
        headers=H,
    )
    assert resp.status_code == 400


@allure.feature("用例管理")
@allure.title("修改用例回写更新人与更新时间")
def test_case_update_tracks_user(client, H, HL):
    created = client.post(
        "/api/cases", json={"name": "待修改用例", "url": "https://example.com"}, headers=H
    ).json()
    assert created["createdByName"]
    assert created["updatedByName"]
    updated = client.patch(
        f"/api/cases/{created['id']}",
        json={"description": "补充了描述", "priority": "P2"},
        headers=H,
    ).json()
    assert updated["description"] == "补充了描述"
    assert updated["priority"] == "P2"
    assert updated["updatedAt"] >= created["updatedAt"]


@allure.feature("用例管理")
@allure.title("/api/cases 与 /api/pages 为同一资源（双路径兼容）")
def test_case_alias_paths(client, H):
    created = client.post(
        "/api/pages", json=_page_payload(), headers=H
    ).json()
    via_cases = client.get(f"/api/cases/{created['id']}", headers=H)
    assert via_cases.status_code == 200
    via_pages = client.get(f"/api/pages/{created['id']}", headers=H)
    assert via_pages.status_code == 200
    assert via_cases.json()["code"] == via_pages.json()["code"]


@allure.feature("用例管理")
@allure.title("删除有用例记录的用例返回 409")
def test_case_delete_conflict(client, HL):
    resp = client.get("/api/cases", params={"keyword": "TC-001"}, headers=HL)
    assert resp.json(), "缺少 TC-001 种子用例"
    case_id = resp.json()[0]["id"]
    assert client.delete(f"/api/cases/{case_id}", headers=HL).status_code == 409


@allure.feature("用例管理")
@allure.title("用例列表含创建人姓名与最近执行结果字段")
def test_case_list_fields(client, H):
    resp = client.get("/api/cases", headers=H)
    assert resp.status_code == 200
    first = resp.json()[0]
    for field in [
        "code", "name", "description", "preconditions", "expectedResult",
        "priority", "lastRunStatus", "lastRunAt", "createdByName",
        "updatedByName", "createdAt", "updatedAt", "stepCount",
    ]:
        assert field in first, f"缺少字段 {field}"


@allure.feature("用例管理")
@allure.title("对外契约使用 caseName（任务/差异/看板）")
def test_case_name_contract(client, H):
    run = client.get("/api/runs", headers=H).json()
    assert "caseName" in run["items"][0]
    diff = client.get("/api/diffs", headers=H).json()
    assert "caseName" in diff["items"][0]
    stats = client.get("/api/analytics/stats", headers=H).json()
    assert "caseName" in stats["rank"][0]


@allure.feature("用例管理")
@allure.title("存量数据 priority 为 NULL 时仍返回 P1（不 500）")
def test_case_null_priority_tolerated(client, H):
    """模拟 ALTER 补列后的历史数据：priority 为 NULL，接口须兜底而非 500。"""
    from sqlalchemy import text

    from app.db import SessionLocal

    created = client.post(
        "/api/cases", json={"name": "空优先级用例", "url": "https://example.com"}, headers=H
    ).json()
    db = SessionLocal()
    try:
        db.execute(
            text("UPDATE pages SET priority = NULL WHERE id = :i"), {"i": created["id"]}
        )
        db.commit()
    finally:
        db.close()

    resp = client.get("/api/cases", headers=H)
    assert resp.status_code == 200
    target = [c for c in resp.json() if c["id"] == created["id"]][0]
    assert target["priority"] == "P1"


@allure.feature("用例管理")
@allure.title("存量编号 PG-xxx 在迁移后变为 TC-xxx")
def test_case_code_migrated(client, H):
    codes = [c["code"] for c in client.get("/api/cases", headers=H).json()]
    assert not any(c.startswith("PG-") for c in codes), codes
    assert any(c.startswith("TC-") for c in codes)


@allure.feature("高级操作")
@allure.title("截图文件缺失时返回占位图而非 404（三栏不空白、控制台不报错）")
def test_screenshot_missing_returns_placeholder(client, H):
    """早期演示数据只有数据库记录、没有落盘文件，属预期场景。"""
    from app.db import SessionLocal
    from app.models import TestRun

    db = SessionLocal()
    try:
        run = TestRun(
            code="T-NOSHOT-01", page_id=1, browser="chromium",
            viewport_width=1280, viewport_height=720, status="diff", diff_rate=0.01,
        )
        db.add(run)
        db.commit()
        run_id = run.id
    finally:
        db.close()

    resp = client.get(f"/api/runs/{run_id}/screenshots/diff", headers=H)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert resp.headers.get("X-Screenshot-Missing") == "1"
    assert len(resp.content) > 1000, "占位图应是有内容的 PNG"


# ---------------- 缺陷管理（新状态机） ----------------


def _create_defect(client, H, title="测试缺陷", page_id=1, severity="minor"):
    resp = client.post(
        "/api/defects",
        json={"title": title, "page_id": page_id, "severity": severity},
        headers=H,
    )
    assert resp.status_code == 201
    return resp.json()


@allure.feature("缺陷管理")
@allure.title("手工新建缺陷默认待处理且编号自增")
def test_defect_create(client, H):
    d = _create_defect(client, H)
    assert d["status"] == "open"
    assert d["code"].startswith("DEF-")
    assert d["source"] == "manual"


@allure.feature("缺陷管理")
@allure.title("关联不存在的用例返回 404")
def test_defect_create_bad_page(client, H):
    resp = client.post(
        "/api/defects",
        json={"title": "坏用例缺陷", "page_id": 999999},
        headers=H,
    )
    assert resp.status_code == 404


@allure.feature("缺陷管理")
@allure.title("非法严重度返回 400")
def test_defect_update_bad_severity(client, H):
    d = _create_defect(client, H)
    resp = client.patch(
        f"/api/defects/{d['id']}", json={"severity": "fatal"}, headers=H
    )
    assert resp.status_code == 400


@allure.feature("缺陷管理")
@allure.title("非法流转动作返回 400")
def test_defect_transition_invalid_action(client, H):
    d = _create_defect(client, H)
    resp = client.post(
        f"/api/defects/{d['id']}/transition", json={"action": "fly"}, headers=H
    )
    assert resp.status_code == 400


@allure.feature("缺陷管理")
@allure.title("开发：开始修复 → 修复完成（进入待回归）")
def test_defect_flow_dev_side(client, H, HD):
    d = _create_defect(client, H)
    r = client.post(
        f"/api/defects/{d['id']}/transition", json={"action": "to_fixing"}, headers=HD
    )
    assert r.status_code == 200 and r.json()["status"] == "fixing"
    # 未填修复说明应被拒绝
    r = client.post(
        f"/api/defects/{d['id']}/transition", json={"action": "to_regression"}, headers=HD
    )
    assert r.status_code == 400
    r = client.post(
        f"/api/defects/{d['id']}/transition",
        json={"action": "to_regression", "note": "已修复"},
        headers=HD,
    )
    assert r.status_code == 200 and r.json()["status"] == "pending_regression"


@allure.feature("缺陷管理")
@allure.title("测试：验证通过直接关闭缺陷单")
def test_defect_flow_verify_close(client, H, HD):
    d = _create_defect(client, H)
    client.post(
        f"/api/defects/{d['id']}/transition", json={"action": "to_fixing"}, headers=HD
    )
    client.post(
        f"/api/defects/{d['id']}/transition",
        json={"action": "to_regression", "note": "已修复"},
        headers=HD,
    )
    r = client.post(
        f"/api/defects/{d['id']}/transition",
        json={"action": "to_closed", "note": "回归通过"},
        headers=H,
    )
    assert r.status_code == 200 and r.json()["status"] == "closed"
    assert r.json()["closedAt"]


@allure.feature("缺陷管理")
@allure.title("测试：回归不通过退回修复（必填原因）")
def test_defect_flow_back_to_fixing(client, H, HD):
    d = _create_defect(client, H)
    client.post(
        f"/api/defects/{d['id']}/transition", json={"action": "to_fixing"}, headers=HD
    )
    client.post(
        f"/api/defects/{d['id']}/transition",
        json={"action": "to_regression", "note": "已修复"},
        headers=HD,
    )
    r = client.post(
        f"/api/defects/{d['id']}/transition", json={"action": "back_to_fixing"}, headers=H
    )
    assert r.status_code == 400
    r = client.post(
        f"/api/defects/{d['id']}/transition",
        json={"action": "back_to_fixing", "note": "仍有像素差异"},
        headers=H,
    )
    assert r.status_code == 200 and r.json()["status"] == "fixing"


@allure.feature("缺陷管理")
@allure.title("工程师不能执行开发侧流转（403）")
def test_defect_engineer_cannot_fix(client, H):
    d = _create_defect(client, H)
    r = client.post(
        f"/api/defects/{d['id']}/transition", json={"action": "to_fixing"}, headers=H
    )
    assert r.status_code == 403


@allure.feature("缺陷管理")
@allure.title("开发不能执行测试侧流转（403）")
def test_defect_dev_cannot_verify(client, H, HD):
    d = _create_defect(client, H)
    client.post(
        f"/api/defects/{d['id']}/transition", json={"action": "to_fixing"}, headers=HD
    )
    client.post(
        f"/api/defects/{d['id']}/transition",
        json={"action": "to_regression", "note": "已修复"},
        headers=HD,
    )
    r = client.post(
        f"/api/defects/{d['id']}/transition", json={"action": "to_closed"}, headers=HD
    )
    assert r.status_code == 403


@allure.feature("缺陷管理")
@allure.title("错误状态下的流转返回 409")
def test_defect_transition_wrong_state_409(client, H, HD):
    d = _create_defect(client, H)
    # open 状态直接尝试关闭（需先经过修复中/待回归）
    r = client.post(
        f"/api/defects/{d['id']}/transition", json={"action": "to_closed"}, headers=H
    )
    assert r.status_code == 409


@allure.feature("缺陷管理")
@allure.title("删除缺陷仅 Lead（工程师 403 / Lead 204）")
def test_defect_delete_rbac(client, H, HL):
    d = _create_defect(client, H)
    r = client.delete(f"/api/defects/{d['id']}", headers=H)
    assert r.status_code == 403
    r = client.delete(f"/api/defects/{d['id']}", headers=HL)
    assert r.status_code == 204


@allure.feature("缺陷管理")
@allure.title("缺陷列表按状态筛选")
def test_defect_list_filter(client, H):
    d = _create_defect(client, H, title="筛选用缺陷")
    resp = client.get("/api/defects", params={"status": "open"}, headers=H)
    assert resp.status_code == 200
    items = resp.json()
    assert all(x["status"] == "open" for x in items)
    assert any(x["id"] == d["id"] for x in items)


# ---------------- 统计与导出 ----------------


@allure.feature("统计报告")
@allure.title("看板聚合字段完整（camelCase）")
def test_dashboard(client, H):
    resp = client.get("/api/analytics/dashboard", headers=H)
    assert resp.status_code == 200
    body = resp.json()
    assert {"totalPages", "totalBaselines", "pendingDiffs", "openDefects"} <= set(body)
    assert isinstance(body["recentRuns"], list)
    assert all("caseName" in r for r in body["recentRuns"])


@allure.feature("统计报告")
@allure.title("统计接口返回覆盖率与用例排行")
def test_stats(client, H):
    resp = client.get("/api/analytics/stats", headers=H)
    assert resp.status_code == 200
    body = resp.json()
    assert {"totalRuns", "pageCoverage", "avgDiffRate", "defectCloseRate", "rank"} <= set(body)
    assert all("caseName" in r and "diffRate" in r for r in body["rank"])


@allure.feature("统计报告")
@allure.title("测试报告结构完整")
def test_report(client, H):
    resp = client.get("/api/analytics/report", headers=H)
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"].startswith("RPT-")
    assert {"periodStart", "periodEnd", "generatedBy", "diffDetails"} <= set(body)


@allure.feature("统计报告")
@allure.title("Lead 导出 CSV 成功且带 BOM（Excel 兼容）")
def test_export_csv_lead(client, HL):
    resp = client.get("/api/analytics/report/export.csv", headers=HL)
    assert resp.status_code == 200
    raw = resp.content
    assert raw[:3] == b"\xef\xbb\xbf"
    assert "用例" in raw.decode("utf-8-sig")


@allure.feature("统计报告")
@allure.title("工程师导出被拒（403）")
def test_export_csv_engineer_403(client, H):
    resp = client.get("/api/analytics/report/export.csv", headers=H)
    assert resp.status_code == 403


@allure.feature("统计报告")
@allure.title("导出不带凭证返回 401")
def test_export_csv_no_token_401(client):
    resp = client.get("/api/analytics/report/export.csv")
    assert resp.status_code == 401


@allure.feature("统计报告")
@allure.title("Lead 导出报告 Excel 成功")
def test_export_xlsx_lead(client, HL):
    resp = client.get("/api/analytics/report/export.xlsx", headers=HL)
    assert resp.status_code == 200
    assert resp.content[:2] == b"PK"  # xlsx 是 zip 包


@allure.feature("统计报告")
@allure.title("Lead 导出统计 Excel（双 Sheet）成功")
def test_export_stats_xlsx_lead(client, HL):
    resp = client.get("/api/analytics/stats/export.xlsx", headers=HL)
    assert resp.status_code == 200
    assert resp.content[:2] == b"PK"


# ---------------- 对比引擎单元用例 ----------------


@allure.feature("对比引擎")
@allure.title("相同图片差异率为 0 且无差异区域")
def test_diff_images_identical(tmp_path):
    from PIL import Image

    from app.runner import _diff_images

    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    Image.new("RGB", (320, 240), (240, 240, 240)).save(a)
    Image.new("RGB", (320, 240), (240, 240, 240)).save(b)
    diff_out = tmp_path / "diff.png"
    rate, regions = _diff_images(str(a), str(b), str(diff_out), [])
    assert rate == 0.0
    assert regions == []


@allure.feature("对比引擎")
@allure.title("不同图片检出差异区域并生成标注图")
def test_diff_images_different(tmp_path):
    from PIL import Image, ImageDraw

    from app.runner import _diff_images

    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    img = Image.new("RGB", (400, 300), (255, 255, 255))
    ImageDraw.Draw(img).rectangle([40, 40, 160, 100], fill=(37, 99, 235))
    img.save(a)
    img2 = Image.new("RGB", (400, 300), (255, 255, 255))
    ImageDraw.Draw(img2).rectangle([40, 40, 160, 100], fill=(220, 38, 38))
    ImageDraw.Draw(img2).rectangle([220, 180, 340, 260], fill=(217, 119, 6))
    img2.save(b)
    diff_out = tmp_path / "diff.png"
    rate, regions = _diff_images(str(a), str(b), str(diff_out), [])
    assert rate > 0.01
    assert len(regions) == 2
    assert diff_out.exists() and diff_out.stat().st_size > 0
    assert all(r["level"] == "pixel" for r in regions)


@allure.feature("对比引擎")
@allure.title("忽略区域遮罩后差异被消除")
def test_diff_images_ignore_regions(tmp_path):
    from PIL import Image, ImageDraw

    from app.runner import _diff_images

    a = tmp_path / "a.png"
    b = tmp_path / "b.png"
    Image.new("RGB", (400, 300), (255, 255, 255)).save(a)
    img = Image.new("RGB", (400, 300), (255, 255, 255))
    ImageDraw.Draw(img).rectangle([50, 50, 150, 110], fill=(220, 38, 38))
    img.save(b)
    diff_out = tmp_path / "diff.png"
    rate, regions = _diff_images(
        str(a), str(b), str(diff_out),
        [{"x": 40, "y": 40, "width": 120, "height": 80}],
    )
    assert rate == 0.0
    assert regions == []

# ---------------- 用例创建校验 ----------------

def test_create_case_auto_code_and_full_response(client, H):
    resp = client.post("/api/cases", json={"name": "新增校验", "url": "https://example.com", "browsers": "chromium,chromium"}, headers=H)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["code"].startswith("TC-")
    assert body["name"] == "新增校验"
    assert body["browsers"] == "chromium"
    assert body["stepCount"] == 0


def test_create_case_rejects_invalid_config(client, H):
    cases = [
        ({"name": "x", "url": "ftp://example.com"}, "URL"),
        ({"name": "x", "url": "https://example.com", "viewportWidth": 100}, "viewport"),
        ({"name": "x", "url": "https://example.com", "browsers": "edge"}, "browser"),
        ({"name": "x", "url": "https://example.com", "waitCondition": "selector"}, "selector"),
    ]
    for payload, _ in cases:
        resp = client.post("/api/cases", json=payload, headers=H)
        assert resp.status_code in (400, 422), resp.text


def test_create_case_rejects_duplicate_code(client, H):
    payload = {"code": "TC-DUPLICATE-20261005-1", "name": "重复编号1", "url": "https://example.com"}
    assert client.post("/api/cases", json=payload, headers=H).status_code == 201
    resp = client.post("/api/cases", json={**payload, "name": "重复编号2"}, headers=H)
    assert resp.status_code == 409


def test_create_case_role_permissions(client, HD):
    resp = client.post("/api/cases", json={"name": "开发创建", "url": "https://example.com"}, headers=HD)
    assert resp.status_code in (401, 403)



def test_create_case_rejects_invalid_priority_with_legacy_status(client, H):
    resp = client.post("/api/cases", json={"name": "非法优先级", "url": "https://example.com", "priority": "P9"}, headers=H)
    assert resp.status_code == 400


def test_update_case_rejects_invalid_execution_config(client, H):
    created = client.post("/api/cases", json={"name": "更新校验", "url": "https://example.com"}, headers=H)
    assert created.status_code == 201
    case_id = created.json()["id"]
    for payload in ({"waitCondition": "unknown"}, {"waitTimeoutMs": 10}, {"browsers": "edge"}):
        assert client.patch(f"/api/cases/{case_id}", json=payload, headers=H).status_code in (400, 422)
