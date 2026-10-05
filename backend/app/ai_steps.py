# -*- coding: utf-8 -*-
"""AI 步骤生成（模式三）：把录制轨迹/文字描述转成结构化操作步骤。

调用 OpenAI 兼容接口（/chat/completions），base_url / api_key / model 存服务端 settings_kv。
无 key 或调用失败时返回明确错误，不影响录制/手写两种方式。
"""

import json
import re
import urllib.error
import urllib.request

from .db import SessionLocal
from .models import SettingKV

TIMEOUT = 90

PROMPT_TEMPLATE = """你是 UI 自动化测试专家。请把下面的页面操作轨迹，转换成「视觉回归测试平台」的操作步骤配置。

页面信息：
- 名称：{page_name}
- URL：{url}
- 视口：{viewport}
- 已有登录态配置：{auth}

用户实际操作轨迹（按时间顺序）：
{trace}

要求：
1. 只能使用以下动作：click, dblclick, hover, fill, press, select, check, scroll, wait_for, wait
2. selector 必须是稳定的 CSS 选择器（优先 id / name / data-testid / aria-label，避免 nth-child 深层路径）
3. 对易变元素（轮播、广告、时间戳相关）把 optional 设为 true
4. 在关键跳转后加一个 wait_for 或短 wait
5. note 用中文简述这一步在做什么

只输出 JSON 数组，不要任何解释文字。格式：
[{{"action":"click","selector":"#btn","value":null,"optional":false,"note":"点击登录"}}]
"""


def get_settings() -> dict:
    db = SessionLocal()
    try:
        rows = db.query(SettingKV).all()
        return {r.key: r.value for r in rows}
    finally:
        db.close()


def save_settings(patch: dict) -> dict:
    db = SessionLocal()
    try:
        for k, v in patch.items():
            row = db.query(SettingKV).filter(SettingKV.key == k).first()
            if row is None:
                db.add(SettingKV(key=k, value=v or ""))
            else:
                row.value = v or ""
        db.commit()
    finally:
        db.close()
    return get_settings()


def mask_settings(s: dict) -> dict:
    key = s.get("ai_api_key") or ""
    return {
        "ai_base_url": s.get("ai_base_url", ""),
        "ai_model": s.get("ai_model", ""),
        "ai_has_key": bool(key),
        "ai_key_hint": (key[:4] + "****" + key[-4:]) if len(key) > 10 else ("已配置" if key else ""),
    }


def _extract_json(text: str) -> list:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.+?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end == -1:
        raise ValueError("AI 未返回 JSON 数组")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, list):
        raise ValueError("AI 返回格式不是数组")
    return data


def generate_steps(page, trace_text: str) -> dict:
    s = get_settings()
    base_url = (s.get("ai_base_url") or "").strip().rstrip("/")
    api_key = (s.get("ai_api_key") or "").strip()
    model = (s.get("ai_model") or "").strip()
    if not base_url or not api_key or not model:
        return {
            "ok": False,
            "error": "尚未配置 AI：请在「AI 生成」页签填写 API 地址、API Key 与模型名",
            "steps": [],
        }

    auth = page.auth_config or {}
    auth_desc = "无" if not auth else f"type={auth.get('type')}"
    prompt = PROMPT_TEMPLATE.format(
        page_name=page.name,
        url=page.url,
        viewport=f"{page.viewport_width}x{page.viewport_height}",
        auth=auth_desc,
        trace=trace_text.strip() or "（用户未提供轨迹，请根据页面 URL 推测典型登录/搜索流程）",
    )

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "你输出严格 JSON，不要解释。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        steps = _extract_json(content)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:200]
        return {"ok": False, "error": f"AI 接口返回 {e.code}：{detail}", "steps": []}
    except Exception as exc:
        return {"ok": False, "error": f"AI 调用失败：{type(exc).__name__}: {exc}", "steps": []}

    from .routers.pages import STEP_ACTIONS

    valid, invalid = [], []
    for st in steps:
        if not isinstance(st, dict) or st.get("action") not in STEP_ACTIONS:
            invalid.append(st)
            continue
        valid.append(
            {
                "action": st["action"],
                "selector": (st.get("selector") or "").strip() or None,
                "value": (str(st.get("value")) if st.get("value") is not None else None),
                "optional": bool(st.get("optional")),
                "note": (st.get("note") or None),
            }
        )
    return {
        "ok": True,
        "error": None,
        "steps": valid,
        "dropped": len(invalid),
    }
