"""Renderer for T06 The Observatory (O1 historical star charts & O2 calculated moon phase)."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from PIL import Image, ImageDraw

from inkdesk.imaging import CANVAS_HEIGHT, CANVAS_WIDTH
from inkdesk.models import Asset
from inkdesk.render import (
    BG_WHITE,
    RULE_DARK,
    SAFE_MARGIN,
    SANS_REGULAR_FONTS,
    SERIF_REGULAR_FONTS,
    TEXT_BLACK,
    TEXT_SECONDARY,
    draw_header,
    fit_single_line,
    load_font,
    new_canvas,
)
from inkdesk.render.art import render_art_theme


def _draw_moon_disc(img: Image.Image, cx: int, cy: int, radius: int, phase_fraction: float) -> None:
    """Draw geometrically accurate lunar illumination disc for phase_fraction in [0, 1).

    0.0 = New Moon, 0.25 = First Quarter (right lit), 0.5 = Full Moon, 0.75 = Last Quarter (left lit).
    """
    theta = 2.0 * math.pi * (phase_fraction % 1.0)
    # Cosine of phase angle determines semi-minor axis of terminator ellipse
    k = math.cos(theta)
    lit_on_right = (phase_fraction % 1.0) <= 0.5

    pixels = img.load()
    r2 = radius * radius
    lit_shade = 228
    dark_shade = 28

    for dy in range(-radius, radius + 1):
        y_px = cy + dy
        if y_px < 0 or y_px >= CANVAS_HEIGHT:
            continue
        max_dx = math.sqrt(max(0.0, r2 - dy * dy))
        term_x = k * max_dx
        for dx in range(-int(max_dx) - 1, int(max_dx) + 2):
            x_px = cx + dx
            if x_px < 0 or x_px >= CANVAS_WIDTH:
                continue
            dist2 = dx * dx + dy * dy
            if dist2 > r2:
                continue

            if lit_on_right:
                is_lit = dx >= term_x
            else:
                is_lit = dx <= -term_x
            pixels[x_px, y_px] = lit_shade if is_lit else dark_shade

    draw = ImageDraw.Draw(img)
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=TEXT_BLACK, width=2)


def render_observatory(
    asset: Asset | None,
    now: datetime,
    theme_config: dict[str, Any],
    data_snapshot: dict[str, Any],
) -> tuple[Any, dict[str, Any]]:
    """Render T06 Observatory: O1 historical star chart when asset given, else O2 Moon Phase."""
    layout = (theme_config.get("layout") or "O2").upper()
    if asset is not None and layout == "O1":
        return render_art_theme("observatory", asset, now, theme_config)

    # O2: Calculated Moon Phase (matches DESIGN_PREVIEW.html)
    img, draw = new_canvas()
    draw_header(draw, theme_config.get("title") or "THE OBSERVATORY")

    # Subtle starfield dots matching DESIGN_PREVIEW.html aesthetic
    star_coords = [
        (56, 98, 1.5), (138, 152, 1.0), (218, 114, 1.0), (412, 128, 1.0), (536, 104, 1.5),
        (78, 232, 1.0), (508, 214, 1.5), (62, 390, 1.5), (534, 412, 1.0), (112, 488, 1.0),
        (482, 496, 1.5), (186, 178, 1.0), (446, 182, 1.0), (96, 310, 1.0), (512, 326, 1.0),
    ]
    for sx, sy, sr in star_coords:
        draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=90)

    moon = data_snapshot.get("moon", {})
    phase_fraction = float(moon.get("phase_fraction", 0.12))
    illumination = int(round(float(moon.get("illumination_pct", 14.0))))
    phase_name = str(moon.get("phase_name", "Waxing Crescent"))

    cx, cy = CANVAS_WIDTH // 2, 330
    draw.ellipse((cx - 164, cy - 164, cx + 164, cy + 164), fill=BG_WHITE, outline=120, width=1)
    _draw_moon_disc(img, cx, cy, 136, phase_fraction)

    phase_font = fit_single_line(draw, phase_name, CANVAS_WIDTH - 80, 40, 26, serif=True)
    draw.text((CANVAS_WIDTH // 2, 584), phase_name, font=phase_font, fill=TEXT_BLACK, anchor="mm")

    weather = data_snapshot.get("weather", {})
    sunset = weather.get("sunset")
    detail = f"{illumination}% illuminated · {now.strftime('%d %B %Y').upper()}"
    if sunset:
        detail += f" · SUNSET {sunset}"
    detail_font = fit_single_line(draw, detail, CANVAS_WIDTH - 64, 18, 13, serif=False)
    draw.text((CANVAS_WIDTH // 2, 630), detail, font=detail_font, fill=TEXT_SECONDARY, anchor="mm")

    draw.line((SAFE_MARGIN, 696, CANVAS_WIDTH - SAFE_MARGIN, 696), fill=RULE_DARK, width=1)
    title_font = load_font(SERIF_REGULAR_FONTS, 28)
    sub_font = load_font(SANS_REGULAR_FONTS, 17)
    draw.text((CANVAS_WIDTH // 2, 732), "Lunar Ephemeris", font=title_font, fill=TEXT_BLACK, anchor="mm")
    draw.text((CANVAS_WIDTH // 2, 764), "Local astronomical calculation · Bologna", font=sub_font, fill=TEXT_SECONDARY, anchor="mm")

    meta = {
        "theme_id": "observatory",
        "asset_id": f"moon_{now.strftime('%Y%m%d')}",
        "title": f"{phase_name} ({illumination}%)",
        "attribution": "Local Meeus Lunar Ephemeris",
        "layout": "O2",
    }
    return img, meta
