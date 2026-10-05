# -*- coding: utf-8 -*-
"""视觉回归测试平台 · 交付前验证门禁（一条命令跑完所有必检项）

用法：
    backend\\.venv\\Scripts\\python.exe verify.py                # 完整验证（自动拉起缺失服务）
    backend\\.venv\\Scripts\\python.exe verify.py --quick        # 跳过 pytest（只跑环境+浏览器）
    backend\\.venv\\Scripts\\python.exe verify.py --no-start     # 只检查服务状态，不自动启动
    backend\\.venv\\Scripts\\python.exe verify.py --no-kill      # 不自动清理僵尸端口进程
    backend\\.venv\\Scripts\\python.exe verify.py --stop         # 停止本次由 verify 启动的服务
    双击 verify.bat                                           # 等价于完整验证
    双击 verify.bat --stop                                    # 停止服务

覆盖（任一失败即 exit 1）：
    -1. 测试环境自举：缺失的后端/前端自动启动（脱离控制台，日志见 logs/），
        端口多监听时先清理僵尸进程再启动，确保请求命中最新代码
    0. 环境自检：8002/5173 监听数（多监听=僵尸端口直接判失败）、health、登录、/api/cases
    1. 后端 pytest 全量
    2. 前端 tsc --noEmit 类型检查
    3. 浏览器级验证：真实访问 5173，走登录→看板→用例管理→对比审核→缺陷→报告→统计，
       捕获 console error / pageerror / 请求失败，任一出现即判失败；含主题切换断言与截图
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

import verify_services as svc

BASE = os.path.dirname(os.path.abspath(__file__))
BACKEND_PORT = svc.BACKEND_PORT
FRONTEND_PORT = svc.FRONTEND_PORT
BACKEND = f"http://127.0.0.1:{BACKEND_PORT}"
FRONTEND = f"http://localhost:{FRONTEND_PORT}"
SHOTS = os.path.join(BASE, "docs", "verify")
ACCOUNTS = {
    "engineer": ("li_test", "test123"),
    "developer": ("zhang_dev", "dev123"),
    "lead": ("zhao_lead", "lead123"),
}

results: list[tuple[str, bool, str]] = []
console_errors: list[str] = []
page_errors: list[str] = []
failed_requests: list[str] = []
not_found: list[str] = []


def record(name: str, ok: bool, detail: str = "") -> bool:
    results.append((name, ok, detail))
    mark = "PASS" if ok else "FAIL"
    print(f"  [{mark}] {name}" + (f" — {detail}" if detail else ""))
    return ok


def port_listeners(port: int) -> list[str]:
    """返回该端口处于 LISTENING 的 PID 列表（复用服务模块实现）。"""
    return svc.port_listeners(port)


def http_json(path: str, method: str = "GET", body=None, token: str | None = None):
    """请求后端 JSON 接口；绕过系统代理直连 127.0.0.1，避免被代理接管返回 502。"""
    req = urllib.request.Request(BACKEND + path, method=method)
    if token:
        req.add_header("Authorization", "Bearer " + token)
    data = None
    if body is not None:
        req.add_header("Content-Type", "application/json")
        data = json.dumps(body).encode()
    try:
        with svc.direct_opener().open(req, data, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {}
    except Exception as e:  # 连接失败等
        return 0, {"error": str(e)}


# ============ 0. 环境自检 ============
def check_env() -> str | None:
    print("\n[0/3] 环境自检")
    be = port_listeners(BACKEND_PORT)
    fe = port_listeners(FRONTEND_PORT)
    if len(be) == 0:
        record("后端端口 8002 监听", False,
               "未监听：请运行 verify.bat 自动拉起，或手动执行 start.bat")
        return None
    record("后端端口 8002 单实例", len(be) == 1,
           f"发现 {len(be)} 个监听 {be}（多实例=僵尸端口，请运行 verify.bat 或 stop.bat 后重启）")
    record("前端端口 5173 监听", len(fe) >= 1, f"{len(fe)} 个监听")

    code, body = http_json("/health")
    if not record("后端 /health 200", code == 200, str(body)[:60]):
        return None

    token = None
    for role, (u, p) in ACCOUNTS.items():
        st, js = http_json("/api/auth/login", "POST", {"username": u, "password": p})
        if st == 200 and js.get("accessToken"):
            token = token or js["accessToken"]
            record(f"登录可用（{role} {u}）", True)
        else:
            record(f"登录可用（{role} {u}）", False, f"HTTP {st}")
    if not token:
        return None

    st, js = http_json("/api/cases", token=token)
    ok = st == 200 and isinstance(js, list) and len(js) > 0
    record("用例接口 /api/cases 200", ok, f"HTTP {st}，{len(js) if isinstance(js, list) else 0} 条")
    if ok:
        codes = [c["code"] for c in js]
        if any(c.startswith("PG-") for c in codes):
            record("用例编号已迁移为 TC-", False, f"仍存在 PG- 编号：{codes[:3]}")
        else:
            record("用例编号已迁移为 TC-", True, f"{codes[:3]}")
    st, _ = http_json("/api/diffs", token=token)
    record("差异接口 /api/diffs 200", st == 200, f"HTTP {st}")
    st, _ = http_json("/api/defects", token=token)
    record("缺陷接口 /api/defects 200", st == 200, f"HTTP {st}")
    return token


# ============ 1. 后端 pytest ============
def run_pytest() -> None:
    print("\n[1/3] 后端测试（pytest）")
    py = os.path.join(BASE, "backend", ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        record("pytest", False, "未找到 backend/.venv，请先运行 start.bat")
        return
    proc = subprocess.run(
        [py, "-m", "pytest", "tests/", "-q"], cwd=os.path.join(BASE, "backend"),
        capture_output=True, text=True, encoding="utf-8", errors="ignore",
    )
    tail = [x for x in (proc.stdout or "").splitlines() if "passed" in x or "failed" in x]
    record("pytest 全量通过", proc.returncode == 0, tail[-1] if tail else f"exit {proc.returncode}")


# ============ 2. 前端类型检查 ============
def run_tsc() -> None:
    print("\n[2/3] 前端类型检查（tsc --noEmit）")
    fe = os.path.join(BASE, "frontend")
    # node_modules/.bin/tsc 在 Windows 下是 shell shim，不能直接 CreateProcess，
    # 因此优先用 node 直接跑 typescript 的入口脚本
    node = shutil.which("node") or r"C:\Program Files\nodejs\node.exe"
    tsc_js = os.path.join(fe, "node_modules", "typescript", "bin", "tsc")
    if not os.path.exists(tsc_js):
        record("tsc --noEmit", False, "未找到 frontend/node_modules/typescript，请先运行 start.bat 安装依赖")
        return
    proc = subprocess.run(
        [node, tsc_js, "--noEmit"], cwd=fe, capture_output=True, text=True,
        encoding="utf-8", errors="ignore",
    )
    errs = [x for x in (proc.stdout or "").splitlines() if "error TS" in x]
    record("tsc --noEmit 无类型错误", proc.returncode == 0, errs[0] if errs else "")


# ============ 3. 浏览器级验证 ============
def run_browser(token: str) -> None:
    """浏览器级验证入口；内部异常兜底为一条 FAIL，保证始终输出完整汇总。"""
    try:
        _run_browser_checks(token)
    except Exception as exc:
        record("浏览器 · 验证流程完整执行", False,
               f"中途异常（已完成的检查项仍有效）：{str(exc).splitlines()[0][:150]}")
    finally:
        report_browser_errors()


def _run_browser_checks(token: str) -> None:
    print("\n[3/3] 浏览器级验证（真实访问前端）")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        record("浏览器验证", False, "当前 python 无 playwright，请用 backend/.venv/Scripts/python.exe 运行")
        return

    os.makedirs(SHOTS, exist_ok=True)
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = ""):
        checks.append((name, ok, detail))
        record("浏览器 · " + name, ok, detail)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1500, "height": 950})
        page = ctx.new_page()

        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on(
            "requestfailed",
            lambda r: failed_requests.append(f"{r.method} {r.url} {r.failure}"),
        )
        page.on(
            "response",
            lambda r: failed_requests.append(f"HTTP {r.status} {r.url}") if r.status >= 500 else None,
        )
        page.on(
            "response",
            lambda r: not_found.append(f"HTTP {r.status} {r.url}")
            if 400 <= r.status < 500 and "favicon" not in r.url
            else None,
        )

        def goto(path: str, wait: int = 1500, retries: int = 3):
            """访问前端页面；连接被拒等瞬时故障自动重试，避免整轮验证崩掉。"""
            url = FRONTEND + path
            last_error = ""
            for attempt in range(1, retries + 1):
                try:
                    page.goto(url, wait_until="networkidle", timeout=45000)
                    page.wait_for_timeout(wait)
                    return
                except Exception as exc:
                    last_error = str(exc).splitlines()[0][:120]
                    if attempt < retries:
                        print(f"    [重试 {attempt}/{retries - 1}] {path} 访问异常：{last_error}")
                        time.sleep(1500)
            raise RuntimeError(f"访问 {url} 失败（重试 {retries} 次）：{last_error}")

        # 登录
        goto("/login")
        check("登录页渲染", page.locator("input").count() >= 2)
        page.fill('input[type="text"], input:not([type])', ACCOUNTS["engineer"][0])
        pw_inputs = page.locator('input[type="password"]')
        if pw_inputs.count() == 0:
            check("登录页含密码框", False)
        else:
            pw_inputs.first.fill(ACCOUNTS["engineer"][1])
        page.screenshot(path=os.path.join(SHOTS, "01_login.png"))
        page.keyboard.press("Enter")
        page.wait_for_timeout(2000)
        check("登录后进入应用", "/login" not in page.url, page.url)

        # 看板
        goto("/", 1800)
        body_text = page.inner_text("body")
        check("看板核心指标渲染", "用例" in body_text or "基线" in body_text or "差异" in body_text)
        page.screenshot(path=os.path.join(SHOTS, "02_dashboard.png"))

        # 用例管理（本次改动的重点）
        goto("/cases", 1800)
        text = page.inner_text("body")
        check("用例管理标题", "用例管理" in text)
        check("用例编号为 TC- 格式", bool(re.search(r"TC-[\w-]+", text)),
              (re.findall(r"TC-[\w-]+", text)[:3] or ["未找到"])[0])
        check("用例卡片渲染", page.locator("div.card").count() >= 3, f"{page.locator('div.card').count()} 张卡片")
        check("含优先级/执行结果/创建人信息", "P0" in text or "P1" in text or "P2" in text)
        check("含新建用例按钮", page.get_by_text("新建用例").count() > 0)
        edit_btn = page.get_by_text("编辑", exact=True)
        check("含编辑用例入口", edit_btn.count() > 0)
        if edit_btn.count() > 0:
            edit_btn.first.click()
            page.wait_for_timeout(900)
            check("编辑弹窗打开", page.get_by_text("保存修改").count() > 0)
            page.screenshot(path=os.path.join(SHOTS, "03_case_edit.png"))
            page.get_by_text("取消").first.click()
            page.wait_for_timeout(500)
        page.screenshot(path=os.path.join(SHOTS, "04_cases.png"))

        # 对比与审核
        goto("/diff", 2000)
        t2 = page.inner_text("body")
        check("对比审核页渲染", "差异审核" in t2 or "执行记录" in t2)
        page.screenshot(path=os.path.join(SHOTS, "05_diff_review.png"))

        # 缺陷管理
        goto("/defects", 1500)
        t3 = page.inner_text("body")
        check("缺陷管理页渲染", "缺陷" in t3)
        check("缺陷状态机提示存在", "待回归" in t3 or "修复中" in t3 or "待处理" in t3)
        page.screenshot(path=os.path.join(SHOTS, "06_defects.png"))

        # 测试报告 / 统计
        goto("/reports", 1500)
        check("测试报告页渲染", "报告" in page.inner_text("body"))
        goto("/stats", 1500)
        check("统计页渲染", page.inner_text("body").strip() != "")

        # 主题切换（暗色默认 + 可切明亮）
        goto("/", 1200)
        page.wait_for_timeout(800)
        default_theme = page.evaluate("document.documentElement.dataset.theme")
        check("默认暗色主题", default_theme == "dark", f"当前 {default_theme}")
        btn = page.get_by_text("明亮", exact=False)
        if btn.count() > 0:
            btn.first.click()
            page.wait_for_timeout(700)
            now_theme = page.evaluate("document.documentElement.dataset.theme")
            check("切换明亮主题", now_theme == "light", f"当前 {now_theme}")
            page.screenshot(path=os.path.join(SHOTS, "07_light_theme.png"))
            page.get_by_text("暗色", exact=False).first.click()
            page.wait_for_timeout(500)
            back = page.evaluate("document.documentElement.dataset.theme")
            check("切回暗色主题", back == "dark", f"当前 {back}")
        else:
            check("主题切换按钮存在", False)

        try:
            browser.close()
        except Exception:
            pass


# ============ 浏览器错误监听结论（无论流程是否中断都要给出） ============
def report_browser_errors() -> None:
    """汇总 console error / JS 异常 / 5xx / 4xx 监听结果。"""
    real_console = [e for e in console_errors if "favicon" not in e.lower()]
    record("浏览器 · 无浏览器 console error", not real_console,
           "; ".join(real_console[:2]))
    record("浏览器 · 无未捕获 JS 异常", not page_errors, "; ".join(page_errors[:2]))
    record("浏览器 · 无失败请求 / 5xx", not failed_requests,
           "; ".join(failed_requests[:2]))
    record("浏览器 · 无 4xx 资源缺失", not not_found, "; ".join(not_found[:3]))


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器。"""
    ap = argparse.ArgumentParser(
        description="视觉回归测试平台 · 交付前验证门禁（自动拉起缺失服务）")
    ap.add_argument("--quick", action="store_true",
                    help="跳过 pytest（只跑环境自检 + tsc + 浏览器验证）")
    ap.add_argument("--no-start", dest="autostart", action="store_false",
                    help="只检查服务状态，不自动启动缺失服务（用于 CI）")
    ap.add_argument("--no-kill", dest="kill_zombies", action="store_false",
                    help="不自动清理端口上的僵尸进程（默认会清理）")
    ap.add_argument("--stop", action="store_true",
                    help="停止由 verify.py 启动的服务（读取 logs/servers.json）")
    # --autostart 为默认行为，显式传入时保持开启，兼容自动化脚本的可读性
    ap.add_argument("--autostart", dest="autostart", action="store_true",
                    help="自动启动缺失服务（默认已开启）")
    return ap


def main() -> int:
    args = build_parser().parse_args()

    print("=" * 62)
    print(" 视觉回归测试平台 · 交付前验证门禁")
    print("=" * 62)

    # --stop：仅停止服务，不跑门禁
    if args.stop:
        print("\n[停止] 正在停止由 verify.py 启动的服务")
        return svc.stop_services()

    # [-1] 测试环境自举：缺失服务自动启动，僵尸端口自动清理
    outcome = svc.ensure_services(start_enabled=args.autostart,
                                 kill_enabled=args.kill_zombies)
    backend_state = outcome.get("backend", {}).get("state")
    if backend_state in ("started", "ready"):
        record("测试环境就绪（后端 8002 / 前端 5173）", True,
               f"后端={backend_state}，前端={outcome.get('frontend', {}).get('state')}")
    else:
        record("测试环境就绪（后端 8002 / 前端 5173）", False,
               f"后端={backend_state}：{outcome.get('backend', {}).get('detail')}")

    token = check_env()
    if token:
        if not args.quick:
            run_pytest()
        run_tsc()
        run_browser(token)

    print("\n" + "=" * 62)
    passed = sum(1 for _, ok, _ in results if ok)
    failed = [n for n, ok, _ in results if not ok]
    print(f" 合计 {len(results)} 项：通过 {passed}，失败 {len(failed)}")
    if failed:
        print(" 失败项：")
        for n in failed:
            print("   -", n)
    print(" 截图目录：", SHOTS)
    print("=" * 62)

    # 本次自动启动过服务时，提示用户服务已保持运行及停止方式
    svc.keep_alive_hint(outcome)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
