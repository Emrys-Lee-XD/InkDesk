"""Renderer for T07 Tempus Fugit (A1 Year in Dots, A2 Month in View, A3 On This Day)."""

from __future__ import annotations

import calendar
from datetime import datetime
from typing import Any

from inkdesk.imaging import CANVAS_WIDTH
from inkdesk.render import (
    BG_WHITE,
    RULE_DARK,
    SAFE_MARGIN,
    SANS_BOLD_FONTS,
    SANS_REGULAR_FONTS,
    SERIF_REGULAR_FONTS,
    TEXT_BLACK,
    TEXT_SECONDARY,
    draw_header,
    fit_single_line,
    load_font,
    new_canvas,
    wrap_lines,
)

# Verified historical arts, science & literature milestones (month, day) -> (year, title, detail)
MILESTONES: dict[tuple[int, int], tuple[str, str, str]] = {
    (1, 27): ("1756", "Wolfgang Amadeus Mozart", "Born in Salzburg; composer of Don Giovanni and The Magic Flute."),
    (2, 15): ("1564", "Galileo Galilei", "Born in Pisa; astronomer, physicist, and author of Sidereus Nuncius."),
    (3, 14): ("1879", "Albert Einstein", "Born in Ulm; physicist whose papers reshaped modern cosmology."),
    (4, 15): ("1452", "Leonardo da Vinci", "Born in Vinci; painter, draughtsman, and Renaissance polymath."),
    (4, 23): ("1616", "William Shakespeare", "Traditional date of both birth (1564) and death (1616) in Stratford."),
    (6, 16): ("1904", "Bloomsday · Ulysses", "Single day across Dublin chronicled in James Joyce's Ulysses."),
    (7, 20): ("1969", "Apollo 11 Lunar Landing", "First crewed landing on the Moon at Mare Tranquillitatis."),
    (9, 14): ("1321", "Dante Alighieri", "Died in Ravenna after completing the Divina Commedia."),
    (11, 24): ("1859", "On the Origin of Species", "Charles Darwin's foundational work published in London."),
    (12, 12): ("1821", "Gustave Flaubert", "Born in Rouen; French novelist and master of literary prose."),
}


def _render_year_in_dots(now: datetime, header: str) -> tuple[Any, dict[str, Any]]:
    img, draw = new_canvas()
    draw_header(draw, header)

    year_font = load_font(SERIF_REGULAR_FONTS, 86)
    sub_font = load_font(SANS_REGULAR_FONTS, 18)
    draw.text((CANVAS_WIDTH // 2, 142), str(now.year), font=year_font, fill=TEXT_BLACK, anchor="mm")
    draw.text((CANVAS_WIDTH // 2, 202), "THE PASSING YEAR", font=sub_font, fill=TEXT_SECONDARY, anchor="mm")

    total_days = 366 if calendar.isleap(now.year) else 365
    day_of_year = now.timetuple().tm_yday
    remaining = total_days - day_of_year

    cols = 25
    cell = 14
    step = 20.5
    origin_x = 46.0
    origin_y = 240.0

    for idx in range(total_days):
        r = idx // cols
        c = idx % cols
        x0 = int(round(origin_x + c * step))
        y0 = int(round(origin_y + r * step))
        fill = 34 if idx < day_of_year else BG_WHITE
        draw.rectangle((x0, y0, x0 + cell, y0 + cell), fill=fill, outline=68, width=1)

    remain_text = (
        f"{remaining} day after today remains."
        if remaining == 1
        else f"{remaining} days after today remain."
    )
    remain_font = fit_single_line(draw, remain_text, CANVAS_WIDTH - 64, 30, 20, serif=True)
    meta_text = f"{now.strftime('%d %B').upper()} · DAY {day_of_year} OF {total_days}"
    meta_font = fit_single_line(draw, meta_text, CANVAS_WIDTH - 64, 18, 14, serif=False)

    draw.text((CANVAS_WIDTH // 2, 618), remain_text, font=remain_font, fill=TEXT_BLACK, anchor="mm")
    draw.text((CANVAS_WIDTH // 2, 664), meta_text, font=meta_font, fill=TEXT_SECONDARY, anchor="mm")

    draw.line((SAFE_MARGIN, 716, CANVAS_WIDTH - SAFE_MARGIN, 716), fill=RULE_DARK, width=1)
    foot_font = load_font(SANS_REGULAR_FONTS, 17)
    draw.text((CANVAS_WIDTH // 2, 752), "YEAR IN DOTS", font=foot_font, fill=TEXT_SECONDARY, anchor="mm")

    return img, {"layout": "A1", "day_of_year": day_of_year, "total_days": total_days}


def _render_month_in_view(now: datetime, header: str) -> tuple[Any, dict[str, Any]]:
    img, draw = new_canvas()
    draw_header(draw, header)

    month_title = now.strftime("%B %Y")
    title_font = fit_single_line(draw, month_title, CANVAS_WIDTH - 64, 48, 28, serif=True)
    draw.text((CANVAS_WIDTH // 2, 134), month_title, font=title_font, fill=TEXT_BLACK, anchor="mm")

    dow_font = load_font(SANS_BOLD_FONTS, 15, index=1)
    day_font = load_font(SERIF_REGULAR_FONTS, 28)
    headers = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
    col_w = (CANVAS_WIDTH - SAFE_MARGIN * 2) // 7

    for i, label in enumerate(headers):
        cx = SAFE_MARGIN + i * col_w + col_w // 2
        draw.text((cx, 204), label, font=dow_font, fill=TEXT_SECONDARY, anchor="mm")

    draw.line((SAFE_MARGIN, 228, CANVAS_WIDTH - SAFE_MARGIN, 228), fill=RULE_DARK, width=1)

    cal = calendar.Calendar(firstweekday=0)
    weeks = cal.monthdayscalendar(now.year, now.month)
    row_h = 68
    for r_idx, week in enumerate(weeks):
        cy = 276 + r_idx * row_h
        for c_idx, day_num in enumerate(week):
            if day_num == 0:
                continue
            cx = SAFE_MARGIN + c_idx * col_w + col_w // 2
            if day_num == now.day:
                draw.rectangle((cx - 24, cy - 22, cx + 24, cy + 22), fill=TEXT_BLACK)
                draw.text((cx, cy), str(day_num), font=day_font, fill=BG_WHITE, anchor="mm")
            else:
                draw.text((cx, cy), str(day_num), font=day_font, fill=TEXT_BLACK, anchor="mm")

    draw.line((SAFE_MARGIN, 716, CANVAS_WIDTH - SAFE_MARGIN, 716), fill=RULE_DARK, width=1)
    foot_font = load_font(SANS_REGULAR_FONTS, 17)
    draw.text((CANVAS_WIDTH // 2, 752), "MONTH IN VIEW", font=foot_font, fill=TEXT_SECONDARY, anchor="mm")
    return img, {"layout": "A2"}


def _render_on_this_day(now: datetime, header: str) -> tuple[Any, dict[str, Any]] | None:
    entry = MILESTONES.get((now.month, now.day))
    if not entry:
        return None
    year_str, title, detail = entry

    img, draw = new_canvas()
    draw_header(draw, header)

    date_font = load_font(SANS_REGULAR_FONTS, 19)
    year_font = load_font(SERIF_REGULAR_FONTS, 86)
    title_font = fit_single_line(draw, title, CANVAS_WIDTH - 80, 36, 22, serif=True)
    detail_font = load_font(SERIF_REGULAR_FONTS, 25)

    draw.text((CANVAS_WIDTH // 2, 134), now.strftime("%d %B").upper(), font=date_font, fill=TEXT_SECONDARY, anchor="mm")
    draw.text((CANVAS_WIDTH // 2, 240), year_str, font=year_font, fill=TEXT_BLACK, anchor="mm")
    draw.line((220, 326, 380, 326), fill=RULE_DARK, width=1)
    draw.text((CANVAS_WIDTH // 2, 386), title, font=title_font, fill=TEXT_BLACK, anchor="mm")

    lines = wrap_lines(draw, detail, detail_font, CANVAS_WIDTH - 108)
    y = 452
    for line in lines[:5]:
        draw.text((CANVAS_WIDTH // 2, y), line, font=detail_font, fill=TEXT_SECONDARY, anchor="mt")
        y += 38

    draw.line((SAFE_MARGIN, 716, CANVAS_WIDTH - SAFE_MARGIN, 716), fill=RULE_DARK, width=1)
    foot_font = load_font(SANS_REGULAR_FONTS, 17)
    draw.text((CANVAS_WIDTH // 2, 752), "ON THIS DAY", font=foot_font, fill=TEXT_SECONDARY, anchor="mm")
    return img, {"layout": "A3", "year": year_str}


def render_tempus(
    asset: Any,
    now: datetime,
    theme_config: dict[str, Any],
) -> tuple[Any, dict[str, Any]]:
    """Render T07 Tempus Fugit."""
    header = theme_config.get("title") or "TEMPUS FUGIT"
    layout = (theme_config.get("layout") or "A1").upper()

    if layout == "A2":
        img, extra = _render_month_in_view(now, header)
    elif layout == "A3":
        res = _render_on_this_day(now, header)
        if res is None:
            img, extra = _render_year_in_dots(now, header)
        else:
            img, extra = res
    else:
        img, extra = _render_year_in_dots(now, header)

    meta = {
        "theme_id": "tempus",
        "asset_id": f"tempus_{extra['layout']}_{now.strftime('%Y%m%d')}",
        "title": f"Tempus Fugit ({now.strftime('%Y-%m-%d')})",
        "attribution": "Local Gregorian Calendar",
        **extra,
    }
    return img, meta
