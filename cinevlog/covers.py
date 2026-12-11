"""
Editorial Magazine & Triptych Collage Cover Generators for 16:9 Vlog Thumbnails.
"""

import os
import subprocess
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from .fonts import load_editorial_font
from .typography import draw_tracked_text, measure_tracked_text


def extract_hd_frame(video_path: str, sec: float, out_jpg: str) -> Image.Image:
    """Extract a 1920x1080 high-quality frame from `video_path` at `sec`."""
    os.makedirs(os.path.dirname(os.path.abspath(out_jpg)) or ".", exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "quiet",
        "-ss", str(sec), "-i", video_path,
        "-frames:v", "1", "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080",
        "-q:v", "2", out_jpg,
    ]
    subprocess.run(cmd, check=True)
    return Image.open(out_jpg).convert("RGB")


def build_magazine_cover(
    bg_img: Image.Image,
    out_path: str,
    header_str: str = "CINEVLOG TRAVELOGUE   //   4K CINEMATIC EDITION",
    badge_str: str = "EPISODE 01 · 4K",
    main_title: str = "山海漫游记",
    sub_hook: str = "电影级自动防抖与音画同步剪辑",
    en_hook: str = "AI-Driven Cinematic Travelogue & Editorial Typography",
) -> str:
    """
    Style A: Editorial Magazine Cover (1920x1080) with top decorative rules,
    amber badge, tracked bold serif headline, and bilingual hooks.
    """
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    w, h = 1920, 1080
    img = bg_img.resize((w, h))
    img = ImageEnhance.Color(img).enhance(1.18)
    img = ImageEnhance.Contrast(img).enhance(1.08)
    rgba = img.convert("RGBA")

    scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(scrim)
    for y in range(260):
        alpha = int(170 * (1.0 - y / 260.0) ** 1.6)
        sdraw.line([(0, y), (w, y)], fill=(10, 15, 28, alpha))
    for y in range(h - 460, h):
        p = (y - (h - 460)) / 460.0
        alpha = int(225 * (p ** 1.4))
        sdraw.line([(0, y), (w, y)], fill=(8, 12, 22, alpha))
    rgba = Image.alpha_composite(rgba, scrim)

    txt_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(txt_layer)
    shdraw = ImageDraw.Draw(sh_layer)

    font_top = load_editorial_font("meta", 26)
    font_big = load_editorial_font("serif", 124, variation="Black")
    font_sub_cn = load_editorial_font("sans", 44, variation="Bold")
    font_sub_en = load_editorial_font("italic", 34)
    font_badge = load_editorial_font("meta", 28)

    tw, _ = measure_tracked_text(tdraw, header_str, font_top, tracking=6)
    tx = max(80, (w - tw) // 2)
    if tx > 120:
        tdraw.line([(80, 66), (tx - 30, 66)], fill=(253, 230, 138, 210), width=2)
        tdraw.line([(tx + tw + 30, 66), (w - 80, 66)], fill=(253, 230, 138, 210), width=2)
    draw_tracked_text(tdraw, tx, 52, header_str, font_top, fill=(253, 230, 138, 245), tracking=6)

    _, mh = measure_tracked_text(tdraw, main_title, font_big, tracking=24)
    mx, my = 96, h - 380

    bw, _ = measure_tracked_text(tdraw, badge_str, font_badge, tracking=3)
    tdraw.rounded_rectangle([mx, my - 58, mx + bw + 44, my - 12], radius=8, fill=(245, 158, 11, 245))
    draw_tracked_text(tdraw, mx + 22, my - 50, badge_str, font_badge, fill=(15, 23, 42, 255), tracking=3)

    draw_tracked_text(shdraw, mx + 4, my + 6, main_title, font_big, fill=(0, 0, 0, 240), tracking=24, stroke_width=10, stroke_fill=(0, 0, 0, 220))
    draw_tracked_text(tdraw, mx, my, main_title, font_big, fill=(255, 255, 255, 255), tracking=24)

    draw_tracked_text(shdraw, mx + 4, my + mh + 34, sub_hook, font_sub_cn, fill=(0, 0, 0, 235), tracking=4, stroke_width=6, stroke_fill=(0, 0, 0, 220))
    draw_tracked_text(tdraw, mx, my + mh + 30, sub_hook, font_sub_cn, fill=(253, 230, 138, 255), tracking=4)

    draw_tracked_text(shdraw, mx + 2, my + mh + 94, en_hook, font_sub_en, fill=(0, 0, 0, 220), tracking=1)
    draw_tracked_text(tdraw, mx, my + mh + 92, en_hook, font_sub_en, fill=(226, 232, 240, 240), tracking=1)

    sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=10))
    rgba = Image.alpha_composite(rgba, sh_layer)
    rgba = Image.alpha_composite(rgba, txt_layer)
    rgba.convert("RGB").save(out_path, quality=95)
    return out_path


def build_triptych_cover(
    img_left: Image.Image,
    img_top_right: Image.Image,
    img_bot_right: Image.Image,
    out_path: str,
    badge_str: str = "TRAVEL VLOG // 4K",
    main_title: str = "城市漫游指南",
    sub_hook: str = "地标建筑 · 街头烟火 · 地道风味",
    en_hook: str = "Highlights, Landmarks & Local Flavors · 4K Travelogue",
) -> str:
    """
    Style B: Three-Panel Triptych Collage Cover (1920x1080).
    """
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    w, h = 1920, 1080
    canvas = Image.new("RGB", (w, h), (10, 15, 25))

    l_crop = ImageEnhance.Color(img_left.resize((1920, 1080)).crop((320, 0, 1440, 1080))).enhance(1.18)
    canvas.paste(l_crop, (0, 0))

    tr_crop = ImageEnhance.Color(img_top_right.resize((1200, 675)).crop((200, 60, 992, 596))).enhance(1.18)
    canvas.paste(tr_crop, (1128, 0))

    br_crop = ImageEnhance.Color(img_bot_right.resize((1200, 675)).crop((200, 70, 992, 606))).enhance(1.22)
    canvas.paste(br_crop, (1128, 544))

    rgba = canvas.convert("RGBA")
    draw_grid = ImageDraw.Draw(rgba)
    draw_grid.rectangle([1120, 0, 1128, h], fill=(255, 255, 255, 255))
    draw_grid.rectangle([1128, 536, w, 544], fill=(255, 255, 255, 255))

    scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(scrim)
    for y in range(h - 520, h):
        p = (y - (h - 520)) / 520.0
        alpha = int(235 * (p ** 1.3))
        sdraw.line([(0, y), (1120, y)], fill=(8, 12, 22, alpha))
    rgba = Image.alpha_composite(rgba, scrim)

    txt_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(txt_layer)
    shdraw = ImageDraw.Draw(sh_layer)

    font_tag = load_editorial_font("meta", 28)
    font_big = load_editorial_font("serif", 112, variation="Black")
    font_sub = load_editorial_font("sans", 38, variation="Bold")
    font_en = load_editorial_font("italic", 30)

    mx, my = 76, h - 355
    bw, _ = measure_tracked_text(tdraw, badge_str, font_tag, tracking=3)
    tdraw.rounded_rectangle([mx, my - 56, mx + bw + 40, my - 10], radius=8, fill=(245, 158, 11, 250))
    draw_tracked_text(tdraw, mx + 20, my - 48, badge_str, font_tag, fill=(10, 15, 28, 255), tracking=3)

    draw_tracked_text(shdraw, mx + 4, my + 6, main_title, font_big, fill=(0, 0, 0, 245), tracking=18, stroke_width=10, stroke_fill=(0, 0, 0, 225))
    draw_tracked_text(tdraw, mx, my, main_title, font_big, fill=(255, 255, 255, 255), tracking=18)

    draw_tracked_text(shdraw, mx + 3, my + 142, sub_hook, font_sub, fill=(0, 0, 0, 240), tracking=3, stroke_width=5, stroke_fill=(0, 0, 0, 220))
    draw_tracked_text(tdraw, mx, my + 138, sub_hook, font_sub, fill=(253, 230, 138, 255), tracking=3)

    draw_tracked_text(shdraw, mx + 2, my + 196, en_hook, font_en, fill=(0, 0, 0, 220), tracking=1)
    draw_tracked_text(tdraw, mx, my + 194, en_hook, font_en, fill=(226, 232, 240, 240), tracking=1)

    sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=9))
    rgba = Image.alpha_composite(rgba, sh_layer)
    rgba = Image.alpha_composite(rgba, txt_layer)
    rgba.convert("RGB").save(out_path, quality=95)
    return out_path
