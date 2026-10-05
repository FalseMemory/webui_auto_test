# -*- coding: utf-8 -*-
"""高级操作接口：脚本导入解析（模式一附赠）、AI 生成（模式三）、手写调试（模式二）。"""

import base64
import io
import time

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..ai_steps import generate_steps, get_settings, mask_settings, save_settings
from ..code_parser import parse_playwright_code
from ..db import get_db
from ..models import Page, User
from ..script_exec import run_custom_script
from ..security import require_role

router = APIRouter(prefix="/api/ops", tags=["ops"])

PAGE_WRITERS = ("engineer", "lead")


class AiSettingsIn(BaseModel):
    ai_base_url: str | None = None
    ai_api_key: str | None = None
    ai_model: str | None = None


class ParseCodeIn(BaseModel):
    code: str


class AiGenerateIn(BaseModel):
    page_id: int
    trace: str = ""


class DebugIn(BaseModel):
    page_id: int
    code: str
    browser: str = "chromium"


# ---------------- AI 设置 ----------------


@router.get("/ai-settings")
def read_ai_settings(user: User = Depends(require_role())):
    return mask_settings(get_settings())


@router.put("/ai-settings")
def write_ai_settings(
    body: AiSettingsIn,
    user: User = Depends(require_role("lead")),
):
    """AI 配置仅测试 Lead 可修改；api_key 传 null 表示保留原值。"""
    patch = {}
    if body.ai_base_url is not None:
        patch["ai_base_url"] = body.ai_base_url.strip()
    if body.ai_model is not None:
        patch["ai_model"] = body.ai_model.strip()
    if body.ai_api_key:
        patch["ai_api_key"] = body.ai_api_key.strip()
    save_settings(patch)
    return mask_settings(get_settings())


# ---------------- 脚本导入解析 ----------------


@router.post("/parse-code")
def parse_code(
    body: ParseCodeIn,
    user: User = Depends(require_role()),
):
    """把 Playwright 代码（codegen 产物或手写片段）解析为操作步骤。"""
    return parse_playwright_code(body.code or "")


# ---------------- AI 生成 ----------------


@router.post("/ai-generate")
def ai_generate(
    body: AiGenerateIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    page = db.get(Page, body.page_id)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "页面不存在")
    return generate_steps(page, body.trace)


# ---------------- 手写脚本：读取 / 调试 ----------------


@router.get("/script/{page_id}")
def read_script(
    page_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role()),
):
    page = db.get(Page, page_id)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "页面不存在")
    return {"code": page.custom_code or ""}


@router.post("/debug-script")
def debug_script(
    body: DebugIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(*PAGE_WRITERS)),
):
    """在真实页面上试跑自定义脚本，返回日志/错误与结果截图（不落库）。"""
    page = db.get(Page, body.page_id)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "页面不存在")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "服务端未安装 playwright")

    with sync_playwright() as p:
        browser_type = getattr(p, body.browser, None) or p.chromium
        browser = browser_type.launch()
        from ..browser_ctx import create_context

        context = create_context(browser, page)
        pg = context.new_page()
        pg.set_default_timeout(8000)  # 让脚本里的选择器快速失败，避免整体卡住
        try:
            pg.goto(page.url, wait_until="domcontentloaded", timeout=page.wait_timeout_ms)
        except Exception as exc:
            browser.close()
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"页面打开失败：{exc}")
        result = run_custom_script(body.code, pg)
        shot = b""
        try:
            shot = pg.screenshot(type="jpeg", quality=60)
        except Exception:
            shot = b""
        browser.close()

    return {
        **result,
        "screenshot": "data:image/jpeg;base64," + base64.b64encode(shot).decode() if shot else None,
        "debugAt": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
