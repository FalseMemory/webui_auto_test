"""截图与对比引擎。

Playwright / Pillow 均为可选重依赖：缺失时仅影响执行接口，
其余功能（页面管理、审核、缺陷、报告）不受影响。
"""

import os
from datetime import datetime
from urllib.parse import urlparse

from .config import settings


def _shot_dir(page_code: str, run_code: str) -> str:
    path = os.path.join(settings.STORAGE_DIR, page_code, run_code)
    os.makedirs(path, exist_ok=True)
    return path


def _mask_ignore_regions(image, regions: list[dict]):
    """在截图上遮罩忽略区域（灰色矩形），两侧同遮避免误报。"""
    try:
        from PIL import ImageDraw
    except ImportError:
        return
    draw = ImageDraw.Draw(image)
    for r in regions:
        draw.rectangle(
            [r.get("x", 0), r.get("y", 0), r["x"] + r["width"], r["y"] + r["height"]],
            fill=(128, 128, 128),
        )


def _diff_images(baseline_path: str, current_path: str, diff_out_path: str,
                 ignore_regions: list[dict]) -> tuple[float, list[dict]]:
    """像素级对比：返回 (差异率, 差异区域列表)。"""
    from PIL import Image, ImageChops, ImageDraw

    base = Image.open(baseline_path).convert("RGB")
    cur = Image.open(current_path).convert("RGB")
    if base.size != cur.size:
        cur = cur.resize(base.size)
    if ignore_regions:
        _mask_ignore_regions(base, ignore_regions)
        _mask_ignore_regions(cur, ignore_regions)

    diff = ImageChops.difference(base, cur).convert("L")
    threshold = 24  # 单像素容差，过滤抗锯齿噪声
    binary = diff.point(lambda p: 255 if p > threshold else 0)
    hist = binary.histogram()
    changed = hist[255]
    total = base.size[0] * base.size[1]
    rate = changed / total if total else 0.0

    # 网格聚类：32px 块，命中块合并为差异区域
    cell = 32
    w, h = base.size
    cols, rows = (w + cell - 1) // cell, (h + cell - 1) // cell
    pixels = binary.load()
    hot = [[False] * cols for _ in range(rows)]
    for gy in range(rows):
        for gx in range(cols):
            hits = 0
            for yy in range(gy * cell, min((gy + 1) * cell, h), 4):
                for xx in range(gx * cell, min((gx + 1) * cell, w), 4):
                    if pixels[xx, yy]:
                        hits += 1
                        if hits >= 6:
                            break
                if hits >= 6:
                    break
            hot[gy][gx] = hits >= 6

    regions: list[dict] = []
    visited = [[False] * cols for _ in range(rows)]
    for gy in range(rows):
        for gx in range(cols):
            if not hot[gy][gx] or visited[gy][gx]:
                continue
            # BFS 合并相邻命中块
            stack = [(gx, gy)]
            visited[gy][gx] = True
            min_x = max_x = gx
            min_y = max_y = gy
            while stack:
                cx, cy = stack.pop()
                min_x, max_x = min(min_x, cx), max(max_x, cx)
                min_y, max_y = min(min_y, cy), max(max_y, cy)
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < cols and 0 <= ny < rows and hot[ny][nx] and not visited[ny][nx]:
                        visited[ny][nx] = True
                        stack.append((nx, ny))
            regions.append(
                {
                    "x": min_x * cell,
                    "y": min_y * cell,
                    "width": (max_x - min_x + 1) * cell,
                    "height": (max_y - min_y + 1) * cell,
                    "level": "pixel",
                    "severity": "severe" if (max_x - min_x + 1) * (max_y - min_y + 1) > 24 else "minor",
                    "description": f"像素级差异区域（{changed} 像素变化）",
                }
            )
    regions.sort(key=lambda r: r["width"] * r["height"], reverse=True)
    regions = regions[:10]

    # 差异标注图：当前截图 + 红框
    annotated = cur.copy()
    draw = ImageDraw.Draw(annotated)
    for r in regions:
        color = (220, 38, 38) if r["severity"] == "severe" else (217, 119, 6)
        draw.rectangle(
            [r["x"], r["y"], r["x"] + r["width"], r["y"] + r["height"]],
            outline=color,
            width=3,
        )
    annotated.save(diff_out_path)
    return rate, regions


def _pick_baseline_dir(page_code: str, exclude_run_code: str = "") -> str | None:
    root = os.path.join(settings.STORAGE_DIR, page_code)
    if not os.path.isdir(root):
        return None
    candidates = sorted(
        (
            d
            for d in os.listdir(root)
            if d != "baseline" and d != exclude_run_code and os.path.isdir(os.path.join(root, d))
        ),
        reverse=True,
    )
    for d in candidates:
        p = os.path.join(root, d, "baseline.png")
        if os.path.exists(p):
            return os.path.join(root, d)
    return None


def _pick_fallback_current(page_code: str, exclude_run_code: str = "") -> str | None:
    """没有 baseline.png 时，找历史 run 的 current.png 作为补建基线的来源。"""
    root = os.path.join(settings.STORAGE_DIR, page_code)
    if not os.path.isdir(root):
        return None
    candidates = sorted(
        (
            d
            for d in os.listdir(root)
            if d != "baseline" and d != exclude_run_code and os.path.isdir(os.path.join(root, d))
        ),
        reverse=True,
    )
    for d in candidates:
        p = os.path.join(root, d, "current.png")
        if os.path.exists(p):
            return p
    return None


def _sync_case_result(db, page, run) -> None:
    """把本次执行结果回写到用例（列表页直接展示执行结果/时间/差异率）。"""
    page.last_run_status = run.status
    page.last_run_at = run.finished_at or run.started_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    page.last_diff_rate = run.diff_rate


def _run_step(pg, step: dict, default_timeout: int = 10000) -> str:
    """执行单个操作步骤，返回可读的执行描述。"""
    action = step.get("action")
    selector = (step.get("selector") or "").strip()
    value = (step.get("value") or "").strip()

    if action == "click":
        pg.click(selector, timeout=default_timeout)
    elif action == "dblclick":
        pg.dblclick(selector, timeout=default_timeout)
    elif action == "hover":
        pg.hover(selector, timeout=default_timeout)
    elif action == "fill":
        pg.fill(selector, value, timeout=default_timeout)
    elif action == "press":
        target = selector or "body"
        if selector:
            pg.press(selector, value, timeout=default_timeout)
        else:
            pg.keyboard.press(value)
        del target
    elif action == "select":
        pg.select_option(selector, value, timeout=default_timeout)
    elif action == "check":
        pg.check(selector, timeout=default_timeout)
    elif action == "scroll":
        pg.evaluate(f"window.scrollTo(0, {int(value or 0)})")
        pg.wait_for_timeout(300)
    elif action == "wait_for":
        pg.wait_for_selector(selector, timeout=default_timeout)
    elif action == "wait":
        pg.wait_for_timeout(min(int(value or 500), 30000))
    else:
        raise ValueError(f"不支持的动作：{action}")

    label = {
        "click": "点击",
        "dblclick": "双击",
        "hover": "悬停",
        "fill": "输入",
        "press": "按键",
        "select": "下拉选择",
        "check": "勾选",
        "scroll": "滚动",
        "wait_for": "等待元素",
        "wait": "等待",
    }.get(action, action)
    tail = f"「{value}」" if action in ("fill", "press", "select", "scroll", "wait") else ""
    return f"{label} {selector}{tail}"


def execute_run(run, page, ignore_regions: list[dict]) -> None:
    """执行一次截图 + 对比。写回 run.status / diff_rate，并生成截图与 DiffResult。

    由调用方管理 db 会话与 commit。
    """
    from .db import SessionLocal
    from .models import DiffResult, Screenshot

    db = SessionLocal()
    try:
        # run/page 属于请求作用域会话，必须合并进本会话才能持久化修改
        run = db.merge(run)
        run.status = "running"
        run.started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _sync_case_result(db, page, run)
        db.commit()

        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            run.status = "error"
            run.error_message = "服务端未安装 playwright，无法截图（pip install playwright && playwright install chromium）"
            return

        from .models import PageStep

        page_steps = [
            {
                "action": s.action,
                "selector": s.selector,
                "value": s.value,
                "optional": bool(s.optional),
                "note": s.note,
            }
            for s in db.query(PageStep)
            .filter(PageStep.page_id == page.id)
            .order_by(PageStep.seq, PageStep.id)
            .all()
        ]

        shot_dir = _shot_dir(page.code, run.code)
        current_path = os.path.join(shot_dir, "current.png")
        auth = page.auth_config or {}

        # 演示占位域名预检：*.example.com 子域名不是可解析的真实地址（example.com 本身是真实站点，不拦截）
        host = urlparse(page.url).hostname or ""
        if host.endswith(".example.com"):
            run.status = "error"
            run.error_message = (
                f"页面地址 {page.url} 是演示占位域名（无法解析）。"
                "请在「页面管理」把该页面的 URL 改为真实可访问地址，"
                "或直接使用已配置好的在线演示页：百度首页 / Example 静态页 / 腾讯网。"
            )
            db.commit()
            return
        try:
            with sync_playwright() as p:
                browser_type = getattr(p, run.browser, None) or p.chromium
                browser = browser_type.launch()
                from .browser_ctx import create_context

                context = create_context(browser, page)
                # 登录态注入：cookie / localStorage
                if auth.get("type") == "cookie" and isinstance(auth.get("cookies"), list):
                    context.add_cookies(auth["cookies"])
                pg = context.new_page()
                if auth.get("type") == "localstorage" and isinstance(auth.get("storage"), dict):
                    pg.add_init_script(
                        "Object.entries(%s).forEach(([k,v]) => localStorage.setItem(k,v))"
                        % repr(auth["storage"])
                    )
                pg.goto(page.url, wait_until="load", timeout=page.wait_timeout_ms)
                if page.wait_condition == "networkidle":
                    try:
                        pg.wait_for_load_state("networkidle", timeout=page.wait_timeout_ms)
                    except Exception:
                        pass
                elif page.wait_condition == "selector" and page.wait_selector:
                    pg.wait_for_selector(page.wait_selector, timeout=page.wait_timeout_ms)

                # 操作步骤：截图前按顺序执行（可选步骤失败仅跳过）
                step_timeout = min(page.wait_timeout_ms, 10000)
                for idx, st in enumerate(page_steps, start=1):
                    desc = f"第{idx}步 {st.get('note') or ''}".strip()
                    try:
                        done_desc = _run_step(pg, st, step_timeout)
                        print(f"[run {run.code}] step {idx}/{len(page_steps)} ok: {done_desc}")
                    except Exception as exc:
                        text = f"操作步骤失败（{desc}）：{type(exc).__name__}"
                        if st.get("optional"):
                            print(f"[run {run.code}] step {idx} skipped(optional): {text}")
                            continue
                        raise RuntimeError(text) from exc

                # 手写模式：执行页面级自定义脚本（受限沙箱）
                if (page.custom_code or "").strip():
                    from .script_exec import run_custom_script

                    res = run_custom_script(page.custom_code, pg)
                    if not res["ok"]:
                        raise RuntimeError(f"自定义脚本执行失败：{res['error']}")
                    if res.get("log"):
                        print(f"[run {run.code}] custom script log: {res['log'][:200]}")

                pg.screenshot(path=current_path, full_page=False)
                browser.close()
        except Exception as exc:  # 截图失败（网络/浏览器缺失等）
            run.status = "error"
            run.error_message = f"截图失败：{exc}"
            _sync_case_result(db, page, run)
            db.commit()
            return

        db.add(Screenshot(run_id=run.id, kind="current", file_path=current_path))

        baseline_dir = _pick_baseline_dir(page.code, run.code)
        baseline_path = None
        if baseline_dir is not None:
            baseline_path = os.path.join(baseline_dir, "baseline.png")
            # 给当前 run 也登记 baseline 记录（指向既有基线文件），否则前端按 runId 查基线会 404
            db.add(Screenshot(run_id=run.id, kind="baseline", file_path=baseline_path))
        else:
            # 回退：没有 baseline.png 时，用历史 run 的 current.png 补建基线（修复早期数据）
            fallback_current = _pick_fallback_current(page.code, run.code)
            if fallback_current is not None:
                import shutil

                baseline_path = os.path.join(shot_dir, "baseline.png")
                shutil.copyfile(fallback_current, baseline_path)
                db.add(
                    Screenshot(run_id=run.id, kind="baseline", file_path=baseline_path)
                )

        if baseline_path is None:
            # 首次执行：当前截图即基线
            baseline_path = os.path.join(shot_dir, "baseline.png")
            from PIL import Image

            Image.open(current_path).save(baseline_path)
            db.add(Screenshot(run_id=run.id, kind="baseline", file_path=baseline_path))
            run.status = "passed"
            run.diff_rate = 0.0
            run.finished_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            db.add(
                DiffResult(
                    run_id=run.id,
                    page_id=page.id,
                    pixel_diff_rate=0.0,
                    regions=[],
                    status="pending",
                    review_note="首次截图，已存为基线",
                )
            )
            _sync_case_result(db, page, run)
            db.commit()
            return

        diff_path = os.path.join(shot_dir, "diff.png")
        rate, regions = _diff_images(baseline_path, current_path, diff_path, ignore_regions)
        db.add(Screenshot(run_id=run.id, kind="diff", file_path=diff_path))
        db.add(
            DiffResult(
                run_id=run.id,
                page_id=page.id,
                pixel_diff_rate=round(rate, 4),
                layout_diff_count=0,
                content_diff_count=0,
                regions=regions,
                status="pending" if regions else "ignored",
                review_note=None if regions else "无显著差异",
            )
        )
        run.status = "diff" if regions else "passed"
        run.diff_rate = round(rate, 4)
        run.finished_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _sync_case_result(db, page, run)
        db.commit()
    except Exception as exc:
        run.status = "error"
        run.error_message = str(exc)
        db.rollback()
        run = db.merge(run)
        page = db.merge(page)
        run.status = "error"
        run.error_message = str(exc)
        _sync_case_result(db, page, run)
        db.commit()
    finally:
        db.close()


def make_run_code(db, prefix: str = "T") -> str:
    """生成任务编号：T-YYYYMMDD-NN。"""
    from ..models import TestRun

    today = datetime.now().strftime("%Y%m%d")
    base = f"{prefix}-{today}"
    count = db.query(TestRun).filter(TestRun.code.like(f"{base}-%")).count()
    return f"{base}-{count + 1:02d}"
