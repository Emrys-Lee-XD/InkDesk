"""Shared typography, layout tokens, and theme renderer dispatcher."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from PIL import Image, ImageDraw, ImageFont

from inkdesk.imaging import CANVAS_HEIGHT, CANVAS_WIDTH, RenderError

SAFE_MARGIN = 32
TEXT_BLACK = 0
TEXT_SECONDARY = 51  # #333333
RULE_DARK = 34       # #222222
BG_WHITE = 255

SERIF_REGULAR_FONTS = (
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/System/Library/Fonts/Supplemental/Baskerville.ttc",
    "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
)
SERIF_BOLD_FONTS = (
    "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
)
SERIF_ITALIC_FONTS = (
    "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman Italic.ttf",
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
)
SANS_REGULAR_FONTS = (
    "/System/Library/Fonts/HelveticaNeue.ttc",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)
SANS_BOLD_FONTS = (
    "/System/Library/Fonts/HelveticaNeue.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)
CJK_SERIF_REGULAR_FONTS = (
    ("/System/Library/Fonts/Supplemental/Songti.ttc", 4),  # STSong Regular (full SC+TC)
    ("/System/Library/Fonts/Supplemental/Songti.ttc", 5),  # Songti TC Light
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 0),
    ("/usr/share/fonts/truetype/noto/NotoSerifCJK-Regular.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
)
CJK_SERIF_BOLD_FONTS = (
    ("/System/Library/Fonts/Supplemental/Songti.ttc", 2),  # Songti TC Bold (full SC+TC)
    ("/System/Library/Fonts/Supplemental/Songti.ttc", 1),  # Songti SC Bold
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),
    ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
)
CJK_SANS_FONTS = (
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
    ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
    ("/System/Library/Fonts/Supplemental/Songti.ttc", 4),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 0),
)


def has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" for ch in text)


def load_font(candidates: Iterable[str | tuple[str, int]], size: int, index: int = 0) -> ImageFont.FreeTypeFont:
    for item in candidates:
        if isinstance(item, tuple):
            path_str, item_index = item
        else:
            path_str, item_index = item, index
        p = Path(path_str)
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size, index=item_index)
            except OSError:
                try:
                    return ImageFont.truetype(str(p), size=size, index=0)
                except OSError:
                    continue
    raise RenderError(f"No usable font found from candidates: {list(candidates)}")


def pick_text_font(text: str, size: int, serif: bool = True, bold: bool = False) -> ImageFont.FreeTypeFont:
    if has_cjk(text):
        if serif:
            return load_font(CJK_SERIF_BOLD_FONTS if bold else CJK_SERIF_REGULAR_FONTS, size=size)
        return load_font(CJK_SANS_FONTS, size=size)
    if serif:
        return load_font(SERIF_BOLD_FONTS if bold else SERIF_REGULAR_FONTS, size=size)
    return load_font(SANS_BOLD_FONTS if bold else SANS_REGULAR_FONTS, size=size, index=1 if bold else 0)


def new_canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("L", (CANVAS_WIDTH, CANVAS_HEIGHT), BG_WHITE)
    return img, ImageDraw.Draw(img)


def draw_header(draw: ImageDraw.ImageDraw, title: str) -> None:
    """Draw uniform top theme header matching DESIGN_PREVIEW.html."""
    font = pick_text_font(title, size=19, serif=False)
    draw.text((CANVAS_WIDTH // 2, 42), title, font=font, fill=TEXT_BLACK, anchor="mm")
    draw.line((SAFE_MARGIN, 62, CANVAS_WIDTH - SAFE_MARGIN, 62), fill=RULE_DARK, width=1)


def wrap_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> list[str]:
    """Word-wrap text (or character-wrap for CJK) to fit within max_width."""
    lines: list[str] = []
    for paragraph in text.splitlines():
        paragraph = paragraph.strip()
        if not paragraph:
            lines.append("")
            continue

        if has_cjk(paragraph) and " " not in paragraph:
            current = ""
            for ch in paragraph:
                candidate = current + ch
                w = draw.textbbox((0, 0), candidate, font=font)[2]
                if w <= max_width or not current:
                    current = candidate
                else:
                    lines.append(current)
                    current = ch
            if current:
                lines.append(current)
        else:
            words = paragraph.split()
            current = ""
            for word in words:
                candidate = f"{current} {word}".strip()
                w = draw.textbbox((0, 0), candidate, font=font)[2]
                if w <= max_width or not current:
                    current = candidate
                else:
                    lines.append(current)
                    current = word
            if current:
                lines.append(current)
    return lines


def fit_single_line(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    start_size: int,
    min_size: int = 14,
    serif: bool = True,
    bold: bool = False,
) -> ImageFont.FreeTypeFont:
    """Pick the largest font size >= min_size where text fits within max_width."""
    for sz in range(start_size, min_size - 1, -1):
        font = pick_text_font(text, sz, serif=serif, bold=bold)
        bbox = draw.textbbox((0, 0), text, font=font)
        if bbox[2] - bbox[0] <= max_width:
            return font
    return pick_text_font(text, min_size, serif=serif, bold=bold)


def render_theme(
    theme_id: str,
    asset: Any,
    now: datetime,
    locale: str,
    canvas: tuple[int, int],
    theme_config: dict[str, Any],
    data_snapshot: dict[str, Any],
) -> tuple[Image.Image, dict[str, Any]]:
    """Pure renderer contract: returns (600x800 grayscale Image, frame metadata)."""
    if canvas != (CANVAS_WIDTH, CANVAS_HEIGHT):
        raise RenderError(f"Unsupported canvas {canvas}, expected {(CANVAS_WIDTH, CANVAS_HEIGHT)}")

    from inkdesk.render.art import render_art_theme
    from inkdesk.render.briefing import render_briefing
    from inkdesk.render.eastern_almanac import render_eastern_almanac
    from inkdesk.render.observatory import render_observatory
    from inkdesk.render.quotes import render_quote
    from inkdesk.render.tempus import render_tempus

    if theme_id in ("dore", "sketchbook", "curiosities", "grand_tour"):
        return render_art_theme(theme_id, asset, now, theme_config)
    if theme_id == "quotes":
        return render_quote(asset, now, theme_config)
    if theme_id == "observatory":
        return render_observatory(asset, now, theme_config, data_snapshot)
    if theme_id == "tempus":
        return render_tempus(asset, now, theme_config)
    if theme_id == "eastern_almanac":
        if isinstance(asset, dict) and "page" in asset:
            return render_eastern_almanac(
                page=asset["page"],
                art_asset=asset.get("art_asset"),
                quote=asset.get("quote"),
                art_path=asset.get("art_path"),
                theme_config=theme_config,
            )
        from inkdesk.eastern_calendar import get_calendar_day
        from inkdesk.models import DailyCalendarPage

        day_info = get_calendar_day(now.date())
        fallback_page = DailyCalendarPage(
            theme_id="eastern_almanac",
            display_date=now.date().isoformat(),
            timezone=str(theme_config.get("timezone", "Europe/Rome")),
            calendar_basis=day_info.calendar_basis,
            lunar_supported=day_info.lunar_supported,
            lunar_month=day_info.lunar_month,
            lunar_day=day_info.lunar_day,
            lunar_month_name=day_info.lunar_month_name,
            lunar_day_name=day_info.lunar_day_name,
            is_leap_month=day_info.is_leap_month,
            ganzhi_year=day_info.ganzhi_year,
            solar_term_today=day_info.solar_term_today,
            current_solar_term=day_info.current_solar_term,
            season_id=day_info.season_id,
            festivals=list(day_info.festivals),
            layout_id="E03",
            degraded_mode=True,
        )
        return render_eastern_almanac(fallback_page, None, None, None, theme_config)
    if theme_id == "briefing":
        return render_briefing(now, theme_config, data_snapshot)
    raise RenderError(f"Unknown theme_id: {theme_id!r}")
