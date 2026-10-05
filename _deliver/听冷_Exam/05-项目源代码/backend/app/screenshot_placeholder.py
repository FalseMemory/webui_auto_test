# -*- coding: utf-8 -*-
"""截图缺失时的占位图（保证对比三栏永远有图可显示，不产生 404 与控制台报错）。

场景：演示种子数据只造了数据库记录未落盘文件、或用户手动清理了 storage 目录。
此时若直接 404，前端 <img> 会报错、三栏空白，用户无法判断是"没差异"还是"素材丢了"。
"""

import os

_PLACEHOLDER_CACHE: dict[str, bytes] = {}

_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhl.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
]


def _build(title: str, subtitle: str) -> bytes:
    from io import BytesIO

    from PIL import Image, ImageDraw

    img = Image.new("RGB", (1280, 720), (241, 245, 249))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, 1279, 719], outline=(203, 213, 225), width=2)
    draw.line([(0, 0), (1279, 719)], fill=(226, 232, 240), width=1)
    draw.line([(1279, 0), (0, 719)], fill=(226, 232, 240), width=1)

    big, small = None, None
    for path in _FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                big = ImageDraw.Draw(img).font  # 占位，实际用 truetype
                from PIL import ImageFont

                big = ImageFont.truetype(path, 34)
                small = ImageFont.truetype(path, 18)
                break
            except Exception:
                continue
    if big is None:
        from PIL import ImageFont

        big = ImageFont.load_default()
        small = ImageFont.load_default()
        title, subtitle = "Screenshot Missing", "no image file for this run"

    def center(text, font, y, fill):
        w = draw.textbbox((0, 0), text, font=font)[2]
        draw.text(((1280 - w) / 2, y), text, font=font, fill=fill)

    center(title, big, 320, (100, 116, 139))
    center(subtitle, small, 372, (148, 163, 184))

    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def missing_screenshot_png(kind: str) -> bytes:
    """返回（并缓存）缺失截图的占位 PNG 字节。"""
    if kind not in _PLACEHOLDER_CACHE:
        _PLACEHOLDER_CACHE[kind] = _build(
            "截图缺失",
            f"该任务没有 {kind} 截图文件（演示数据或文件已被清理）",
        )
    return _PLACEHOLDER_CACHE[kind]
