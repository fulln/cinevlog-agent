"""
Cross-platform font discovery for CJK & Latin editorial typography.
Supports Windows, macOS, Linux, and custom font overrides via environment variables.
"""

import os
from typing import List, Optional
from PIL import ImageFont


SERIF_CJK_CANDIDATES = [
    # Environment override
    os.environ.get("CINEVLOG_FONT_SERIF", ""),
    # Windows
    r"C:\Windows\Fonts\NotoSerifSC-VF.ttf",
    r"C:\Windows\Fonts\SourceHanSerifSC-Bold.otf",
    r"C:\Windows\Fonts\simsun.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    # macOS
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/Library/Fonts/NotoSerifCJKsc-Bold.otf",
    "/System/Library/Fonts/PingFang.ttc",
    # Linux
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSerifCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
]

SANS_CJK_CANDIDATES = [
    os.environ.get("CINEVLOG_FONT_SANS", ""),
    # Windows
    r"C:\Windows\Fonts\NotoSansSC-VF.ttf",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    # macOS
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    # Linux
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
]

ITALIC_LATIN_CANDIDATES = [
    os.environ.get("CINEVLOG_FONT_ITALIC", ""),
    # Windows
    r"C:\Windows\Fonts\georgiai.ttf",
    r"C:\Windows\Fonts\timesi.ttf",
    # macOS
    "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman Italic.ttf",
    # Linux
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
]

META_LATIN_CANDIDATES = [
    os.environ.get("CINEVLOG_FONT_META", ""),
    # Windows
    r"C:\Windows\Fonts\bahnschrift.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    # macOS
    "/System/Library/Fonts/SFNS.ttf",
    "/System/Library/Fonts/HelveticaNeue.ttc",
    # Linux
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def resolve_font_path(candidates: List[str]) -> Optional[str]:
    """Return the first existing font file path from candidates."""
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def load_editorial_font(
    role: str = "sans",
    size: int = 32,
    variation: Optional[str] = None,
    custom_path: Optional[str] = None,
) -> ImageFont.FreeTypeFont:
    """
    Load an editorial font by semantic role:
      - 'serif': CJK/Editorial Serif (chapter titles, magazine headers, geo location)
      - 'sans': CJK Sans-Serif (subtitles, clean UI labels)
      - 'italic': Classic Serif Italic (English documentary translation & hooks)
      - 'meta': Condensed / Geometric Sans (GPS coordinates, timestamps, badges)
    """
    role_map = {
        "serif": SERIF_CJK_CANDIDATES,
        "sans": SANS_CJK_CANDIDATES,
        "italic": ITALIC_LATIN_CANDIDATES,
        "meta": META_LATIN_CANDIDATES,
    }
    candidates = ([custom_path] if custom_path else []) + role_map.get(role, SANS_CJK_CANDIDATES)
    # Fallback across CJK fonts if Latin font not found
    if role in ("italic", "meta"):
        candidates = candidates + SANS_CJK_CANDIDATES

    font_path = resolve_font_path(candidates)
    if font_path:
        try:
            font = ImageFont.truetype(font_path, size)
            if variation and hasattr(font, "set_variation_by_name"):
                try:
                    font.set_variation_by_name(variation)
                except Exception:
                    pass
            return font
        except Exception:
            pass
    return ImageFont.load_default()
