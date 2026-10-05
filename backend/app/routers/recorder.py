# -*- coding: utf-8 -*-
"""操作录制器（模式一）：用户直接在页面画面上点击/输入/按键，后端执行并记录步骤。

架构要点：Playwright 同步 API 要求同一实例的所有调用都在创建它的线程内，
因此每个录制会话独占一个工作线程 + 命令队列，所有页面操作都投递到该线程串行执行。
"""

import queue
import secrets
import threading
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Page, PageStep, User
from ..security import require_role_flexible

router = APIRouter(prefix="/api/recorder", tags=["recorder"])

PAGE_WRITERS = ("engineer", "lead")
MAX_SESSIONS = 3
SESSION_TTL = 30 * 60

# 所有录制端点统一使用「Header 优先、?token= 兜底」的角色门禁：
# <img src> 无法携带 Authorization 头，只能走查询参数，两种通道必须等价。
require_page_writer = require_role_flexible(*PAGE_WRITERS)

_SESSIONS: dict[str, dict[str, Any]] = {}
_LOCK = threading.Lock()


class _PageCfg:
    """把 dict 配置包装成带属性的对象，便于复用 browser_ctx.create_context。"""

    def __init__(self, cfg: dict):
        self.viewport_width = cfg["viewport_width"]
        self.viewport_height = cfg["viewport_height"]


class RecorderWorker(threading.Thread):
    """独占线程运行一个 Playwright 会话，外部通过 call() 投递命令。"""

    daemon = True

    def __init__(self, page_cfg: dict, browser_name: str):
        super().__init__(name="recorder-worker")
        self.page_cfg = page_cfg
        self.browser_name = browser_name
        self.q: queue.Queue = queue.Queue()
        self.ready = threading.Event()
        self.startup_error: str | None = None
        self.page = None
        self._box: dict | None = None
        self._ev: threading.Event | None = None

    # ---- 线程主体 ----
    def run(self) -> None:
        from playwright.sync_api import sync_playwright

        try:
            self._pw = sync_playwright().start()
            bt = getattr(self._pw, self.browser_name, None) or self._pw.chromium
            self.browser = bt.launch()
            from ..browser_ctx import create_context

            _cfg_stub = _PageCfg(self.page_cfg)
            self.context = create_context(self.browser, _cfg_stub)
            auth = self.page_cfg.get("auth_config") or {}
            if auth.get("type") == "cookie" and isinstance(auth.get("cookies"), list):
                self.context.add_cookies(auth["cookies"])
            self.page = self.context.new_page()
            if auth.get("type") == "localstorage" and isinstance(auth.get("storage"), dict):
                self.page.add_init_script(
                    "Object.entries(%s).forEach(([k,v]) => localStorage.setItem(k,v))"
                    % repr(auth["storage"])
                )
            self.page.goto(
                self.page_cfg["url"],
                wait_until="domcontentloaded",
                timeout=self.page_cfg["wait_timeout_ms"],
            )
        except Exception as exc:
            self.startup_error = f"{type(exc).__name__}: {exc}"
            self.ready.set()
            return

        self.ready.set()
        while True:
            item = self.q.get()
            if item is None:
                break
            fn, args, kwargs, box, ev = item
            try:
                box["result"] = fn(*args, **kwargs)
            except Exception as exc:  # 页面操作异常回传调用方
                box["error"] = exc
            finally:
                ev.set()
        try:
            self.context.close()
            self.browser.close()
            self._pw.stop()
        except Exception:
            pass

    # ---- 调用侧 ----
    def call(self, fn, *args, timeout: int = 30, **kwargs):
        box: dict = {}
        ev = threading.Event()
        self.q.put((fn, args, kwargs, box, ev))
        if not ev.wait(timeout):
            raise TimeoutError("录制会话响应超时")
        if "error" in box:
            raise box["error"]
        return box.get("result")

    def close(self) -> None:
        self.q.put(None)


def _close_session(sid: str) -> None:
    sess = _SESSIONS.pop(sid, None)
    if not sess:
        return
    try:
        sess["worker"].close()
    except Exception:
        pass


def _cleanup() -> None:
    now = time.time()
    for sid in [k for k, v in _SESSIONS.items() if now - v["touched"] > SESSION_TTL]:
        _close_session(sid)


def _get(sid: str) -> dict:
    sess = _SESSIONS.get(sid)
    if not sess:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "录制会话不存在或已过期，请重新开始录制")
    sess["touched"] = time.time()
    return sess


def _same_step(a: dict, b: dict) -> bool:
    """判断两条录制步骤是否「动作完全相同」（忽略备注等易变字段）。"""
    return (
        a.get("action") == b.get("action")
        and a.get("selector") == b.get("selector")
        and a.get("value") == b.get("value")
    )


def _record_step(sess: dict, step: dict) -> bool:
    """记录一步；若与上一步完全相同则替换而非追加，避免重复点击刷屏。

    返回 True 表示发生了合并（调用方可据此提示用户）。
    """
    steps: list[dict] = sess["steps"]
    if steps and _same_step(steps[-1], step):
        steps[-1] = step
        return True
    steps.append(step)
    return False


# 反查选择器脚本：优先稳定属性，退化到 CSS 路径
_RESOLVE_JS = """
([x, y]) => {
  const el = document.elementFromPoint(x, y);
  if (!el) return null;
  const tag = el.tagName.toLowerCase();
  if (tag === 'body' || tag === 'html') return null;
  const mk = (sel) => { try { return document.querySelectorAll(sel).length === 1; } catch (e) { return false; } };
  const cands = [];
  if (el.id) cands.push('#' + CSS.escape(el.id));
  for (const attr of ['data-testid', 'data-test', 'name', 'aria-label']) {
    const v = el.getAttribute && el.getAttribute(attr);
    if (v) cands.push(`${tag}[${attr}="${v}"]`);
  }
  if (el.className && typeof el.className === 'string') {
    const cls = el.className.trim().split(/\\s+/).filter(Boolean).slice(0, 2).join('.');
    if (cls) cands.push(`${tag}.${cls}`);
  }
  for (const sel of cands) { if (sel && mk(sel)) return { selector: sel, tag, text: (el.innerText || el.value || '').slice(0, 40) }; }
  const parts = [];
  let cur = el;
  while (cur && cur.tagName && parts.length < 6) {
    let part = cur.tagName.toLowerCase();
    if (cur.id && mk('#' + CSS.escape(cur.id))) { parts.unshift('#' + CSS.escape(cur.id)); break; }
    const parent = cur.parentElement;
    if (parent) {
      const sibs = Array.from(parent.children).filter((c) => c.tagName === cur.tagName);
      if (sibs.length > 1) part += `:nth-of-type(${sibs.indexOf(cur) + 1})`;
    }
    parts.unshift(part);
    cur = cur.parentElement;
  }
  return { selector: parts.join(' > '), tag, text: (el.innerText || el.value || '').slice(0, 40) };
}
"""


class StartIn(BaseModel):
    page_id: int
    browser: str = "chromium"


class ClickIn(BaseModel):
    x: float
    y: float


class TypeIn(BaseModel):
    selector: str
    text: str
    note: str | None = None


class KeyIn(BaseModel):
    key_name: str
    selector: str | None = None
    note: str | None = None


class NavIn(BaseModel):
    url: str | None = None


@router.post("/start")
def start_recorder(
    body: StartIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_page_writer),
):
    _cleanup()
    with _LOCK:
        if len(_SESSIONS) >= MAX_SESSIONS:
            _close_session(next(iter(_SESSIONS)))
    page = db.get(Page, body.page_id)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "页面不存在")
    try:
        import playwright  # noqa: F401
    except ImportError:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "服务端未安装 playwright，无法录制")

    cfg = {
        "url": page.url,
        "viewport_width": page.viewport_width,
        "viewport_height": page.viewport_height,
        "wait_timeout_ms": page.wait_timeout_ms,
        "auth_config": page.auth_config,
    }
    worker = RecorderWorker(cfg, body.browser)
    worker.start()
    worker.ready.wait(40)
    if worker.startup_error:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"页面打开失败：{worker.startup_error}"
        )

    sid = secrets.token_urlsafe(12)
    _SESSIONS[sid] = {
        "worker": worker,
        "page_id": page.id,
        "browser_name": body.browser,
        "steps": [],
        "touched": time.time(),
    }
    return {
        "sessionId": sid,
        "url": worker.call(lambda: worker.page.url),
        "title": worker.call(lambda: worker.page.title()),
        "viewport": {"width": page.viewport_width, "height": page.viewport_height},
    }


@router.get("/{sid}/shot")
def shot(sid: str, _: User = Depends(require_page_writer)):
    sess = _get(sid)
    img = sess["worker"].call(lambda: sess["worker"].page.screenshot(type="jpeg", quality=60))
    return StreamingResponse(
        __import__("io").BytesIO(img),
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/{sid}/state")
def state(sid: str, _: User = Depends(require_page_writer)):
    sess = _get(sid)
    w = sess["worker"]
    return {
        "url": w.call(lambda: w.page.url),
        "title": w.call(lambda: w.page.title()),
        "steps": sess["steps"],
    }


@router.post("/{sid}/click")
def click(sid: str, body: ClickIn, _: User = Depends(require_page_writer)):
    """在画面指定位置点击（先反查选择器再点击，并记录步骤）。"""
    sess = _get(sid)

    def job():
        pg = sess["worker"].page
        vw, vh = pg.viewport_size["width"], pg.viewport_size["height"]
        x, y = body.x * vw, body.y * vh
        info = pg.evaluate(_RESOLVE_JS, [x, y])
        if not info:
            raise ValueError("该位置没有可交互元素（可能点在空白处或 iframe 上）")
        pg.mouse.click(x, y)
        pg.wait_for_timeout(400)
        return info

    try:
        info = sess["worker"].call(job)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    except Exception as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"点击失败：{exc}")

    step = {
        "action": "click",
        "selector": info["selector"],
        "value": None,
        "optional": False,
        "note": f"录制：点击 {info['tag']} {info.get('text') or ''}".strip()[:60],
    }
    merged = _record_step(sess, step)
    return {
        "step": step,
        "resolved": info,
        "needInput": info["tag"] in ("input", "textarea"),
        "merged": merged,
    }


@router.post("/{sid}/type")
def type_text(sid: str, body: TypeIn, _: User = Depends(require_page_writer)):
    sess = _get(sid)
    try:
        sess["worker"].call(
            lambda: sess["worker"].page.fill(body.selector, body.text, timeout=8000)
        )
    except Exception as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"输入失败：{exc}")
    step = {
        "action": "fill",
        "selector": body.selector,
        "value": body.text,
        "optional": False,
        "note": body.note or f"录制：输入 {body.text[:20]}",
    }
    merged = _record_step(sess, step)
    return {"step": step, "merged": merged}


@router.post("/{sid}/key")
def press_key(sid: str, body: KeyIn, _: User = Depends(require_page_writer)):
    sess = _get(sid)

    def job():
        pg = sess["worker"].page
        if body.selector:
            pg.press(body.selector, body.key_name, timeout=8000)
        else:
            pg.keyboard.press(body.key_name)
        pg.wait_for_timeout(300)

    try:
        sess["worker"].call(job)
    except Exception as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"按键失败：{exc}")
    step = {
        "action": "press",
        "selector": body.selector,
        "value": body.key_name,
        "optional": False,
        "note": body.note or f"录制：按键 {body.key_name}",
    }
    merged = _record_step(sess, step)
    return {"step": step, "merged": merged}


@router.post("/{sid}/navigate")
def navigate(sid: str, body: NavIn, _: User = Depends(require_page_writer)):
    sess = _get(sid)
    w = sess["worker"]
    cur = w.call(lambda: w.page.url)
    url = body.url or cur
    try:
        w.call(lambda: w.page.goto(url, wait_until="domcontentloaded", timeout=20000))
    except Exception as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"跳转失败：{exc}")
    return {"url": w.call(lambda: w.page.url), "title": w.call(lambda: w.page.title())}


@router.delete("/{sid}")
def close_recorder(sid: str, _: User = Depends(require_page_writer)):
    with _LOCK:
        _close_session(sid)
    return {"ok": True}


@router.post("/{sid}/save")
def save_steps(
    sid: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_page_writer),
):
    sess = _get(sid)
    page_id, steps = sess["page_id"], list(sess["steps"])
    db.query(PageStep).filter(PageStep.page_id == page_id).delete()
    for i, s in enumerate(steps):
        db.add(
            PageStep(
                page_id=page_id,
                seq=i,
                action=s["action"],
                selector=s.get("selector"),
                value=s.get("value"),
                optional=1 if s.get("optional") else 0,
                note=s.get("note"),
            )
        )
    db.commit()
    with _LOCK:
        _close_session(sid)
    return {"saved": len(steps)}
