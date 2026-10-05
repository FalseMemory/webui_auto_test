# -*- coding: utf-8 -*-
"""自定义 Playwright 脚本的安全执行器（模式二：手写 + 调试）。

为什么同线程执行：Playwright 同步 API 的 page 对象绑定创建它的线程，
放到子线程调用会直接 greenlet 报错。因此脚本在当前线程原地执行，安全靠：
- 静态防护：禁 import / __import__ / open / eval / exec，仅白名单内建
- 循环守卫：sys.settrace 统计执行行数，超阈值（默认 20 万行）强制中断
- 长度与输出上限
说明：这是内部测试工具的「防误操作」层，不是对抗恶意代码的强沙箱。
"""

import builtins
import sys

MAX_CODE_LEN = 20000
MAX_LINES = 200_000
MAX_LOG = 4000

SAFE_BUILTIN_NAMES = [
    "abs", "all", "any", "bool", "dict", "divmod", "enumerate", "filter",
    "float", "format", "int", "isinstance", "len", "list", "map", "max",
    "min", "pow", "print", "range", "repr", "reversed", "round", "set",
    "sorted", "str", "sum", "tuple", "zip", "True", "False", "None",
    "Exception", "ValueError", "TypeError", "KeyError", "IndexError",
    "RuntimeError", "TimeoutError", "AttributeError",
]

_BANNED_TOKENS = (
    "__import__",
    "eval(",
    "exec(",
    "compile(",
    "globals(",
    "locals(",
    "getattr(__",
    "open(",
    "subprocess",
    "socket",
    "os.",
    "sys.",
    "shutil",
    "pathlib",
    "ctypes",
    "pickle.",
    "__builtins__",
    "__subclasses__",
    "globals()",
)


class ScriptBlocked(Exception):
    pass


def _safe_builtins() -> dict:
    return {n: getattr(builtins, n) for n in SAFE_BUILTIN_NAMES if hasattr(builtins, n)}


def _audit(code: str) -> None:
    for lineno, raw in enumerate(code.splitlines(), start=1):
        line = raw.strip()
        if line.startswith(("import ", "from ")):
            raise ScriptBlocked(f"第 {lineno} 行：禁止 import 语句（所需能力请用 page.* API）")
        for token in _BANNED_TOKENS:
            if token in line:
                raise ScriptBlocked(f"第 {lineno} 行：禁止使用 '{token.strip('((')}'")


def run_custom_script(code: str, page, max_lines: int = MAX_LINES) -> dict:
    """在当前线程（page 所属线程）执行用户脚本。

    返回 {"ok": bool, "log": str, "error": str | None}
    """
    import io
    from contextlib import redirect_stdout

    if not code or not code.strip():
        return {"ok": True, "log": "", "error": None}
    if len(code) > MAX_CODE_LEN:
        return {"ok": False, "log": "", "error": f"脚本过长（上限 {MAX_CODE_LEN} 字符）"}

    try:
        _audit(code)
    except ScriptBlocked as exc:
        return {"ok": False, "log": "", "error": str(exc)}

    env = {"__builtins__": _safe_builtins(), "page": page}
    buf = io.StringIO()
    counter = {"n": 0}

    def tracer(frame, event, arg):
        if event == "line":
            counter["n"] += 1
            if counter["n"] > max_lines:
                raise ScriptBlocked(
                    f"脚本执行行数超过 {max_lines}，疑似死循环，已中断"
                )
        return tracer

    result = {"ok": True, "log": "", "error": None}
    try:
        with redirect_stdout(buf):
            sys.settrace(tracer)
            try:
                exec(compile(code, "<custom_script>", "exec"), env)  # noqa: S102
            finally:
                sys.settrace(None)
    except ScriptBlocked as exc:
        result["ok"] = False
        result["error"] = str(exc)
    except Exception as exc:
        result["ok"] = False
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        result["log"] = buf.getvalue()[:MAX_LOG]
    return result
