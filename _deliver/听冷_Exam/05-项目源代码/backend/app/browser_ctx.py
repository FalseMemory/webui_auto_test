# -*- coding: utf-8 -*-
"""统一的浏览器上下文创建：视口 + 常见反爬相关请求头（UA/语言/时区）。

不带真实 UA 的 headless 容易被国内站点（百度等）判定为机器人直接返回验证页，
导致选择器找不到。三处（截图执行 / 录制器 / 脚本调试）共用本工厂保持行为一致。
"""

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def create_context(browser, page):
    """按页面配置创建 context（视口取自 Page，登录态注入在调用方完成）。"""
    return browser.new_context(
        viewport={
            "width": page.viewport_width,
            "height": page.viewport_height,
        },
        user_agent=DEFAULT_UA,
        locale="zh-CN",
        timezone_id="Asia/Shanghai",
        ignore_https_errors=True,
    )
