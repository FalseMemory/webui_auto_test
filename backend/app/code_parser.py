# -*- coding: utf-8 -*-
"""Playwright 代码 → 操作步骤 解析器（支持 codegen 粘贴导入）。

支持：page.goto / click / dblclick / hover / fill / type / press / keyboard.press /
select_option / check / uncheck / wait_for_selector / wait_for_timeout / set_viewport_size(忽略) 等。
无法识别的行会作为 warning 返回，不会静默丢弃。
"""

import re

SUPPORTED_ACTIONS = {
    "click", "dblclick", "hover", "fill", "press", "select",
    "check", "scroll", "wait_for", "wait",
}

# page.click("#btn") / page.locator("#btn").click() / page.keyboard.press("Enter")
_CALL = re.compile(
    r"""^\s*(?:page\.)?(?P<chain>(?:\w+\.)*)"""
    r"""(?P<method>[a-zA-Z_]+)\((?P<args>.*)\)\s*;?\s*$"""
)
_QUOTED = re.compile(r'''"([^"]*)"|'([^']*)' '''.replace(" ", ""))


def _unquote(m: "re.Match[str]") -> str:
    return m.group(1) if m.group(1) is not None else m.group(2)
# page.locator("#btn").click() / page.get_by_placeholder("x").fill("y")
_LOCATOR = re.compile(
    r"""(?:page\.)?(?P<loc>locator|get_by_role|get_by_text|get_by_label|get_by_placeholder|get_by_test_id|get_by_alt_text)"""
    r"""\s*\((?P<arg>[^)]*)\)\s*\.\s*(?P<method>[a-zA-Z_]+)\s*\((?P<rest>.*)\)"""
)

# Playwright 语义定位 → CSS 选择器映射
_LOCATOR_CSS = {
    "get_by_placeholder": 'input[placeholder="{v}"], textarea[placeholder="{v}"]',
    "get_by_alt_text": '[alt="{v}"]',
    "get_by_label": '[aria-label="{v}"]',
    "get_by_test_id": '[data-testid="{v}"]',
}
# 这些语义定位无法用 CSS 表达，解析时给出告警
_LOCATOR_UNSUPPORTED = {"get_by_role", "get_by_text"}


def _normalize(line: str) -> tuple[str, list[str]]:
    """把 locator(...).method(...) 归一化为 page.method(selector, ...)。"""
    m = _LOCATOR.search(line)
    if not m:
        return line, []
    loc, arg, method, rest = m.group("loc"), m.group("arg"), m.group("method"), m.group("rest")
    q = _QUOTED.search(arg)
    if not q:
        return line, []
    value = _unquote(q)
    notes: list[str] = []
    if loc in _LOCATOR_UNSUPPORTED:
        return line, [f"{loc}('{value}') 属语义定位，无法转为 CSS，已跳过该行"]
    if loc == "locator":
        selector = value
    else:
        selector = _LOCATOR_CSS[loc].format(v=value)
    rest = rest.strip()
    safe = selector.replace("'", "\'")
    return f"page.{method}('{safe}'" + (f", {rest}" if rest else "") + ")", notes


def _first_str(args: str) -> str | None:
    m = _QUOTED.search(args)
    return _unquote(m) if m else None


def _all_str(args: str) -> list[str]:
    return [_unquote(m) for m in _QUOTED.finditer(args)]


def _selector_from_chain(chain: str, args: str) -> str | None:
    if "locator(" in chain:
        return _first_str(chain)
    if chain.strip():  # page.keyboard. / page.mouse. 等无定位信息的链
        return None
    return _first_str(args)


def parse_playwright_code(code: str) -> dict:
    """返回 {"steps": [...], "warnings": [...], "goto": str | None}"""
    steps: list[dict] = []
    warnings: list[str] = []
    goto: str | None = None

    for lineno, raw in enumerate(code.splitlines(), start=1):
        line, loc_notes = _normalize(raw.strip())
        warnings.extend(f"第 {lineno} 行：{n}" for n in loc_notes)
        if loc_notes:
            continue
        if not line or line.startswith("#"):
            continue

        # page.goto("url")
        m = re.match(r"""^\s*page\.goto\(\s*["']([^"']+)["']""", line)
        if m:
            goto = m.group(1)
            continue

        m = _CALL.match(line)
        if not m:
            if line.startswith(("with ", "import ", "from ", "browser", "context", "playwright")):
                continue
            warnings.append(f"第 {lineno} 行无法识别：{line[:60]}")
            continue

        method = m.group("method")
        chain = m.group("chain") or ""
        args = m.group("args")
        selector = _selector_from_chain(chain, args)
        strs = _all_str(args)

        if method in ("click", "dblclick", "hover", "check", "uncheck", "set_checked"):
            if not selector:
                warnings.append(f"第 {lineno} 行缺少选择器，已跳过")
                continue
            if method == "uncheck":
                warnings.append(f"第 {lineno} 行 uncheck 暂不支持，已跳过")
                continue
            steps.append({
                "action": "check" if method == "set_checked" else method,
                "selector": selector,
                "value": None,
                "optional": False,
                "note": f"录制：{method} {selector}",
            })
        elif method in ("fill", "type"):
            if not selector or len(strs) < 2:
                warnings.append(f"第 {lineno} 行 {method} 参数不完整，已跳过")
                continue
            steps.append({
                "action": "fill",
                "selector": selector,
                "value": strs[1],
                "optional": False,
                "note": f"录制：输入 {strs[1][:20]}",
            })
        elif method == "press":
            # page.press("sel","Enter") / page.keyboard.press("Enter")
            if selector:
                key = strs[1] if len(strs) > 1 else strs[0]
                steps.append({
                    "action": "press", "selector": selector, "value": key,
                    "optional": False, "note": f"录制：按键 {key}",
                })
            else:
                key = strs[0] if strs else ""
                if not key:
                    warnings.append(f"第 {lineno} 行 press 缺少按键名，已跳过")
                    continue
                steps.append({
                    "action": "press", "selector": None, "value": key,
                    "optional": False, "note": f"录制：按键 {key}",
                })
        elif method == "select_option":
            if not selector or len(strs) < 2:
                warnings.append(f"第 {lineno} 行 select_option 参数不完整，已跳过")
                continue
            steps.append({
                "action": "select", "selector": selector, "value": strs[1],
                "optional": False, "note": f"录制：选择 {strs[1][:20]}",
            })
        elif method == "wait_for_selector":
            if not selector:
                warnings.append(f"第 {lineno} 行 wait_for_selector 缺少选择器，已跳过")
                continue
            steps.append({
                "action": "wait_for", "selector": selector, "value": None,
                "optional": False, "note": "录制：等待元素",
            })
        elif method == "wait_for_timeout":
            ms = re.search(r"(\d+)", args)
            steps.append({
                "action": "wait", "selector": None,
                "value": ms.group(1) if ms else "500",
                "optional": False, "note": "录制：固定等待",
            })
        elif method in ("set_viewport_size", "set_default_timeout", "goto"):
            continue
        elif method == "wheel":
            nums = re.findall(r"(\d+)", args)
            if len(nums) >= 2:
                steps.append({
                    "action": "scroll", "selector": None, "value": nums[1],
                    "optional": False, "note": "录制：滚动",
                })
            else:
                warnings.append(f"第 {lineno} 行 wheel 参数无法识别，已跳过")
        elif method == "evaluate":
            m2 = re.search(r"scrollTo\(\s*0\s*,\s*(\d+)", args)
            if m2:
                steps.append({
                    "action": "scroll", "selector": None, "value": m2.group(1),
                    "optional": False, "note": "录制：滚动",
                })
            else:
                warnings.append(f"第 {lineno} 行 evaluate 仅支持 window.scrollTo，已跳过")
        else:
            warnings.append(f"第 {lineno} 行不支持的调用：{method}()，已跳过")

    # 去重相邻重复步骤（录制常见：click 后又 wait）
    deduped: list[dict] = []
    for s in steps:
        if deduped and deduped[-1] == s:
            continue
        deduped.append(s)

    return {"steps": deduped, "warnings": warnings, "goto": goto}
