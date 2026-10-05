# -*- coding: utf-8 -*-
"""视觉回归测试平台 · 服务生命周期管理（供 verify.py 调用）

职责：
    1. 僵尸端口清理：Windows 下 uvicorn 允许多进程绑定同一端口，
       同一端口出现 >1 个 LISTENING 即视为僵尸，先打印 PID 再 taskkill /T 清掉，
       避免请求打到旧代码导致验证结果失真。
    2. 自动启动缺失服务：以「脱离控制台」方式拉起后端 uvicorn 与前端 vite，
       日志重定向到 logs/backend.log、logs/frontend.log，verify 窗口关闭后服务继续运行。
    3. 就绪等待：轮询 /health 与前端首页直到 200，超时打印对应日志最后 20 行便于排障。
    4. 进程台账：把本次启动的 PID 写入 logs/servers.json，供 `verify.bat --stop` 精确停止。

设计约束：
    - 仅使用 Python 标准库，不引入任何第三方依赖。
    - 所有外部命令使用「列表参数 + shell=False」，兼容路径中的中文字符。
    - 前端严禁走 `npm run dev`（本机会拉起被安全策略拦截的 wsl.exe），
      改为直接 `node node_modules/vite/bin/vite.js`。
"""

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime

# ============ 路径与常量 ============
BASE = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(BASE, "backend")
FRONTEND_DIR = os.path.join(BASE, "frontend")
LOGS_DIR = os.path.join(BASE, "logs")
STATE_FILE = os.path.join(LOGS_DIR, "servers.json")

VENV_PYTHON = os.path.join(BACKEND_DIR, ".venv", "Scripts", "python.exe")
VITE_JS = os.path.join(FRONTEND_DIR, "node_modules", "vite", "bin", "vite.js")

BACKEND_PORT = 8002
FRONTEND_PORT = 5173
BACKEND_HEALTH_URL = f"http://127.0.0.1:{BACKEND_PORT}/health"
FRONTEND_URL = f"http://localhost:{FRONTEND_PORT}/"

READY_TIMEOUT = 60.0      # 服务就绪轮询超时（秒）
PORT_FREE_TIMEOUT = 15.0  # 清理后等待端口释放的超时（秒）
POLL_INTERVAL = 0.5       # 轮询间隔（秒）
LOG_TAIL_LINES = 20       # 超时时打印的日志行数

# 保持子进程日志文件句柄存活，避免父进程退出前句柄被回收导致写入中断
_OPEN_HANDLES: list = []

# 本机常驻系统代理（HTTP_PROXY/HTTPS_PROXY），urllib 会自动走代理，
# 导致访问 127.0.0.1 反而被代理接管并返回 502。就绪探活必须直连，故显式清空代理。
_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# 代理类环境变量：拉起子服务时一并摘除，避免 vite 代理 / uvicorn 走系统代理
_PROXY_ENV_KEYS = (
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
    "http_proxy", "https_proxy", "all_proxy",
)


# ============ 基础工具 ============
def ensure_logs_dir() -> str:
    """确保 logs 目录存在，返回其路径。"""
    os.makedirs(LOGS_DIR, exist_ok=True)
    return LOGS_DIR


def detached_flags() -> int:
    """返回 Windows 脱离控制台的进程创建标志（非 Windows 返回 0）。"""
    return int(getattr(subprocess, "DETACHED_PROCESS", 0)) | int(
        getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    )


def node_executable() -> str:
    """定位 node 可执行文件，优先取 PATH，其次取默认安装路径。"""
    return shutil.which("node") or r"C:\Program Files\nodejs\node.exe"


def port_listeners(port: int) -> list[str]:
    """返回该端口处于 LISTENING 的 PID 列表（解析 netstat，跨平台够用）。"""
    try:
        out = subprocess.run(
            ["netstat", "-ano"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
        ).stdout
    except Exception:
        return []

    suffix = f":{port}"
    pids: list[str] = []
    for line in out.splitlines():
        if "LISTENING" not in line.upper():
            continue
        parts = line.split()
        # netstat -ano 行结构：Proto  LocalAddress  ForeignAddress  State  PID
        if len(parts) < 5 or not parts[1].upper().endswith(suffix):
            continue
        pid = parts[-1]
        if pid.isdigit() and pid not in pids:
            pids.append(pid)
    return pids


def http_status(url: str, timeout: float = 3.0) -> int | None:
    """发起一次 GET 并返回状态码；绕过系统代理直连，连接失败等异常返回 None。"""
    try:
        request = urllib.request.Request(url, method="GET")
        with _DIRECT_OPENER.open(request, timeout=timeout) as resp:
            return int(resp.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)
    except Exception:
        return None


def direct_opener() -> urllib.request.OpenerDirector:
    """返回绕过系统代理的 opener，供 verify.py 的接口校验复用。"""
    return _DIRECT_OPENER


def tail_log(path: str, lines: int = LOG_TAIL_LINES) -> list[str]:
    """读取日志文件末尾 N 行（文件不存在返回空列表）。"""
    if not os.path.exists(path):
        return []
    try:
        with open(path, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            block = 4096
            data = b""
            while size > 0 and data.count(b"\n") <= lines:
                step = min(block, size)
                size -= step
                handle.seek(size)
                data = handle.read(step) + data
    except OSError:
        return []
    return data.decode("utf-8", errors="ignore").splitlines()[-lines:]


# ============ 进程控制 ============
def kill_pid(pid: str | int, tree: bool = True) -> bool:
    """强制结束指定 PID；tree=True 时连同子进程一起结束。"""
    cmd = ["taskkill", "/F"]
    if tree:
        cmd.append("/T")
    cmd += ["/PID", str(pid)]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore"
        )
        return proc.returncode == 0
    except Exception:
        return False


def wait_port_free(port: int, timeout: float = PORT_FREE_TIMEOUT) -> bool:
    """等待端口不再被监听，超时返回 False。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not port_listeners(port):
            return True
        time.sleep(0.3)
    return not port_listeners(port)


def print_log_tail(log_path: str) -> None:
    """打印日志末尾若干行，辅助用户排障。"""
    lines = tail_log(log_path)
    print(f"  ---- {os.path.relpath(log_path, BASE)} 最后 {len(lines)} 行 ----")
    for line in lines:
        print("   |", line)
    print("  " + "-" * 50)


def wait_ready(url: str, label: str, log_path: str,
               proc: subprocess.Popen | None = None,
               timeout: float = READY_TIMEOUT) -> bool:
    """轮询 url 直到返回 200；进程提前退出或超时则打印日志尾部并返回 False。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc is not None and proc.poll() is not None:
            print(f"  [启动失败] {label} 进程已退出（exit={proc.returncode}）")
            print_log_tail(log_path)
            return False
        if http_status(url) == 200:
            return True
        time.sleep(POLL_INTERVAL)

    print(f"  [启动超时] {label} 在 {int(timeout)} 秒内未就绪：{url}")
    print_log_tail(log_path)
    return False


def wait_settled(url: str, label: str, log_path: str,
                 consecutive: int = 3, interval: float = 1.0,
                 timeout: float = 30.0) -> bool:
    """要求服务连续 N 次探活成功才算真正就绪。

    首次 200 时 vite 仍在编译模块图、uvicorn 仍在建连接池，此时立刻跑
    浏览器验证容易撞上 ERR_CONNECTION_REFUSED。连续成功可过滤掉这种抖动。
    """
    deadline = time.time() + timeout
    hits = 0
    while time.time() < deadline:
        if http_status(url) == 200:
            hits += 1
            if hits >= consecutive:
                return True
        else:
            hits = 0
        time.sleep(interval)

    print(f"  [未稳定] {label} 未能在 {int(timeout)} 秒内连续 {consecutive} 次探活成功")
    print_log_tail(log_path)
    return False


def spawn_process(argv: list[str], cwd: str, log_path: str,
                  env_extra: dict[str, str] | None = None) -> subprocess.Popen:
    """以脱离控制台的方式启动进程，stdout/stderr 追加写入日志文件。

    子进程环境中会摘除代理类变量：系统代理会让 vite 的 /api 代理转发请求时
    绕远路甚至失败，导致浏览器验证出现 4xx/5xx。
    """
    ensure_logs_dir()
    handle = open(log_path, "ab", buffering=0)
    _OPEN_HANDLES.append(handle)  # 保持句柄存活

    env = os.environ.copy()
    for key in _PROXY_ENV_KEYS:
        env.pop(key, None)
    if env_extra:
        env.update(env_extra)

    return subprocess.Popen(
        argv,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=handle,
        stderr=subprocess.STDOUT,
        env=env,
        shell=False,
        creationflags=detached_flags(),
    )


# ============ 服务定义 ============
class ServiceSpec:
    """一个可被自动拉起的服务描述。"""

    def __init__(self, key: str, label: str, port: int, cwd: str,
                 argv: list[str], ready_url: str, log_name: str,
                 env_extra: dict[str, str] | None = None,
                 required: tuple[tuple[str, str], ...] = ()) -> None:
        self.key = key
        self.label = label
        self.port = port
        self.cwd = cwd
        self.argv = argv
        self.ready_url = ready_url
        self.log_name = log_name
        self.env_extra = env_extra or {}
        # 启动前必须存在的文件：(路径, 缺失时给用户看的提示)
        self.required = required

    @property
    def log_path(self) -> str:
        """该服务的日志文件绝对路径。"""
        return os.path.join(LOGS_DIR, self.log_name)

    @property
    def rel_log(self) -> str:
        """日志文件的相对路径（用于友好提示）。"""
        return os.path.join("logs", self.log_name)

    def missing_dependency(self) -> str:
        """返回第一个缺失依赖的提示文案，全部齐备则返回空字符串。"""
        for path, hint in self.required:
            if not os.path.exists(path):
                return hint
        return ""


def service_specs(backend_port: int | None = None,
                  frontend_port: int | None = None) -> list[ServiceSpec]:
    """构造后端 / 前端服务描述列表（每次调用重新求值，便于依赖缺失时给出提示）。

    端口可覆盖（用于"在非默认端口上验证最新代码"，避免被旧进程占用导致假绿）。
    """
    backend_port = backend_port or BACKEND_PORT
    frontend_port = frontend_port or FRONTEND_PORT
    backend = ServiceSpec(
        key="backend",
        label="后端",
        port=backend_port,
        cwd=BACKEND_DIR,
        # 注意：门禁启动的后端**刻意不加 --reload**。
        # uvicorn --reload 会监视 backend/ 目录，而门禁的 pytest 正在该目录里写
        # .pytest_cache / __pycache__ / allure-results，触发热重载 →
        # 浏览器验证阶段正好撞上重启窗口，vite 代理报 ECONNREFUSED/500，
        # 造成整轮门禁假失败。验证运行不需要热重载，开发时用 start_backend.bat 即可。
        argv=[VENV_PYTHON, "-m", "uvicorn", "app.main:app",
              "--host", "0.0.0.0", "--port", str(backend_port)],
        ready_url=f"http://127.0.0.1:{backend_port}/health",
        log_name="backend.log",
        required=(
            (VENV_PYTHON,
             "未找到 backend\\.venv，请先运行 start.bat 完成首次初始化"),
        ),
    )
    frontend = ServiceSpec(
        key="frontend",
        label="前端",
        port=frontend_port,
        cwd=FRONTEND_DIR,
        argv=[node_executable(), VITE_JS, "--host", "0.0.0.0",
              "--port", str(frontend_port), "--strictPort"],
        ready_url=f"http://localhost:{frontend_port}/",
        log_name="frontend.log",
        # vite 代理目标端口，供 vite.config.ts 读取
        env_extra={"BACKEND_PORT": str(backend_port)},
        required=(
            (VITE_JS,
             "未找到 frontend\\node_modules，请先运行 start.bat 安装前端依赖"),
        ),
    )
    return [backend, frontend]


# ============ PID 台账 ============
def load_state() -> dict:
    """读取 logs/servers.json，文件缺失或损坏时返回空结构。"""
    if not os.path.exists(STATE_FILE):
        return {"servers": {}}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        data.setdefault("servers", {})
        return data
    except Exception:
        return {"servers": {}}


def save_state(servers: dict) -> None:
    """把服务台账写入 logs/servers.json（先写临时文件再原子替换）。"""
    ensure_logs_dir()
    payload = {
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "servers": servers,
    }
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_FILE)


def remember_server(spec: ServiceSpec, pid: str) -> None:
    """登记本次启动的服务 PID，供 --stop 使用。"""
    state = load_state()
    state["servers"][spec.key] = {
        "pid": str(pid),
        "port": spec.port,
        "label": spec.label,
        "log": spec.rel_log,
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    save_state(state["servers"])


# ============ 对外主流程 ============
def cleanup_zombie_port(spec: ServiceSpec, enable_kill: bool) -> bool:
    """清理端口上的僵尸监听进程，返回清理后端口是否空闲。

    同一端口出现多个 LISTENING 说明存在历史残留进程，会让请求命中旧代码。
    这里打印被清理的 PID 后统一 taskkill /F /T，再等待端口真正释放。
    """
    pids = port_listeners(spec.port)
    if not pids:
        return True
    if len(pids) == 1:
        return False  # 单实例运行中，属于复用场景

    print(f"  [僵尸端口] {spec.label} {spec.port} 端口存在 {len(pids)} 个监听进程："
          f"{', '.join(pids)}（会导致请求打到旧代码）")
    if not enable_kill:
        print("  [跳过] 已指定 --no-kill，不自动清理，请手动运行 stop.bat")
        return False

    for pid in pids:
        ok = kill_pid(pid, tree=True)
        print(f"  [清理] taskkill /F /T /PID {pid} → "
              f"{'成功' if ok else '失败（可能已退出）'}")

    if wait_port_free(spec.port):
        print(f"  [清理完成] {spec.port} 端口已释放")
        return True
    print(f"  [清理失败] {spec.port} 端口仍被占用，请手动执行 stop.bat")
    return False


def ensure_one_service(spec: ServiceSpec, start_enabled: bool,
                       kill_enabled: bool) -> tuple[str, str]:
    """确保单个服务可用，返回 (状态, 说明)。

    状态取值：
        ready    —— 已在运行且探活通过，直接复用
        started  —— 本次由 verify.py 启动并就绪
        skipped  —— 未启动（--no-start）或端口占用但无法处理
        failed   —— 依赖缺失、端口无法释放或启动后未就绪
    """
    # [1] 清僵尸：端口上有多个 LISTENING 进程时统一清理
    cleanup_zombie_port(spec, kill_enabled)

    # [2] 探活：端口空闲时探活必然失败，这里只关心「已有进程是否可用」
    pids = port_listeners(spec.port)
    if pids and http_status(spec.ready_url) == 200:
        print(f"  [复用] {spec.label} {spec.port} 已在运行（PID {', '.join(pids)}）")
        return "ready", f"复用 PID {', '.join(pids)}"

    # [3] 端口被占但探活失败：陈旧单实例也需清理，否则新进程绑不上端口
    if pids:
        print(f"  [异常] {spec.label} {spec.port} 被占用但探活失败"
              f"（PID {', '.join(pids)}）")
        if kill_enabled:
            for pid in pids:
                ok = kill_pid(pid, tree=True)
                print(f"  [清理] taskkill /F /T /PID {pid} → "
                      f"{'成功' if ok else '失败（可能已退出）'}")
            wait_port_free(spec.port)
            pids = port_listeners(spec.port)
        if pids:
            if not start_enabled:
                print(f"  [跳过] {spec.label} 端口仍被占用，--no-start 下不处理")
                return "skipped", f"端口被 PID {', '.join(pids)} 占用"
            print(f"  [无法启动] {spec.label} {spec.port} 端口无法释放，"
                  "请手动运行 stop.bat")
            return "failed", f"端口被 PID {', '.join(pids)} 占用"

    # [4] 服务确实没在跑 —— 按开关决定是否自动拉起
    if not start_enabled:
        print(f"  [跳过] {spec.label} {spec.port} 未运行（--no-start）")
        return "skipped", f"{spec.port} 未监听"

    missing = spec.missing_dependency()
    if missing:
        print(f"  [无法启动] {spec.label}：{missing}")
        return "failed", missing

    print(f"  [启动中] 正在自动启动{spec.label}…（日志：{spec.rel_log}）")
    try:
        proc = spawn_process(spec.argv, spec.cwd, spec.log_path, spec.env_extra)
    except Exception as exc:
        print(f"  [启动失败] {spec.label}：{exc}")
        return "failed", f"进程创建异常：{exc}"

    if wait_ready(spec.ready_url, spec.label, spec.log_path, proc):
        # 再等服务连续稳定，避免 vite 首次编译未完成就进入浏览器验证
        if not wait_settled(spec.ready_url, spec.label, spec.log_path):
            kill_pid(str(proc.pid), tree=True)
            return "failed", f"{spec.label} 启动后未能稳定响应"
        print(f"  [启动成功] {spec.label} 已就绪（PID {proc.pid}）· {spec.ready_url}")
        remember_server(spec, proc.pid)
        return "started", f"PID {proc.pid}"

    kill_pid(str(proc.pid), tree=True)
    return "failed", f"{spec.label} 启动失败，详见 {spec.rel_log}"


def ensure_services(start_enabled: bool = True,
                    kill_enabled: bool = True,
                    backend_port: int | None = None,
                    frontend_port: int | None = None) -> dict[str, dict[str, str]]:
    """确保后端与前端服务可用，返回 {key: {"state":..., "detail":...}}。"""
    print("\n[准备] 测试环境自举")
    if not start_enabled:
        print("  [--no-start] 仅检查服务状态，不自动启动")

    ensure_logs_dir()
    outcome: dict[str, dict[str, str]] = {}
    for spec in service_specs(backend_port, frontend_port):
        state, detail = ensure_one_service(spec, start_enabled, kill_enabled)
        outcome[spec.key] = {"state": state, "detail": detail}
    return outcome


def stop_services(backend_port: int | None = None,
                  frontend_port: int | None = None) -> int:
    """停止由 verify.py 启动的服务（读取 logs/servers.json 台账 + 端口兜底清理）。"""
    ensure_logs_dir()
    state = load_state()
    servers: dict = state.get("servers", {})

    if not servers:
        print("  未找到 logs/servers.json 台账"
              "（可能从未由 verify.py 启动过服务），将按端口兜底清理。")

    stopped = 0
    for key, info in servers.items():
        pid = info.get("pid")
        if not pid:
            continue
        label = info.get("label", key)
        port = info.get("port")
        ok = kill_pid(pid, tree=True)
        print(f"  [停止] {label} PID {pid} → "
              f"{'已结束' if ok else '未找到进程（可能已退出）'}")
        stopped += 1
        if port:
            wait_port_free(int(port), timeout=5.0)

    # 兜底：台账之外的残留监听进程（端口仍被占用说明存在孤儿进程）
    for spec in service_specs(backend_port, frontend_port):
        for pid in port_listeners(spec.port):
            ok = kill_pid(pid, tree=True)
            print(f"  [兜底] {spec.label} {spec.port} 残留 PID {pid} → "
                  f"{'已结束' if ok else '结束失败'}")
            stopped += 1

    save_state({})
    print(f"  [完成] 共处理 {stopped} 个进程；日志仍保留在 logs/ 目录。")
    return 0


def keep_alive_hint(outcome: dict[str, dict[str, str]]) -> None:
    """若本次自动启动过服务，提示用户服务已保持运行及停止方式。"""
    started = [info for info in outcome.values() if info.get("state") == "started"]
    if not started:
        return
    print("\n" + "-" * 62)
    print("  测试服务已保持运行（脱离本窗口，关闭窗口不会中断）：")
    print(f"    前端 http://localhost:{FRONTEND_PORT}"
          f"    后端 http://127.0.0.1:{BACKEND_PORT}")
    print("    日志 logs/backend.log、logs/frontend.log")
    print("    停止服务：双击 stop.bat，或运行 verify.bat --stop")
    print("-" * 62)