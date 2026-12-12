"""Renderer for T09 Morning & Evening Editions (briefing.json)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from inkdesk.imaging import CANVAS_WIDTH, RenderError
from inkdesk.render import (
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
    pick_text_font,
    wrap_lines,
)


def render_briefing(
    now: datetime,
    theme_config: dict[str, Any],
    data_snapshot: dict[str, Any],
) -> tuple[Any, dict[str, Any]]:
    """Render T09 Morning & Evening Editions from structured briefing snapshot."""
    briefing = data_snapshot.get("briefing")
    if not briefing or not briefing.get("items"):
        raise RenderError("No valid briefing items available for T09 briefing")

    img, draw = new_canvas()
    draw_header(draw, theme_config.get("title") or "THE DAILY DESK")

    edition = str(briefing.get("edition") or ("morning" if now.hour < 15 else "evening")).lower()
    edition_title = "Morning Edition" if edition == "morning" else "Evening Edition"
    title_font = load_font(SERIF_REGULAR_FONTS, 48)
    date_font = load_font(SANS_REGULAR_FONTS, 18)

    draw.text((CANVAS_WIDTH // 2, 128), edition_title, font=title_font, fill=TEXT_BLACK, anchor="mm")
    sub = f"{now.strftime('%d %B %Y').upper()} · {str(briefing.get('source') or 'LOCAL BRIEFING').upper()}"
    sub_font = fit_single_line(draw, sub, CANVAS_WIDTH - 64, 17, 13, serif=False)
    draw.text((CANVAS_WIDTH // 2, 174), sub, font=sub_font, fill=TEXT_SECONDARY, anchor="mm")

    cat_font = load_font(SANS_BOLD_FONTS, 16, index=1)
    y = 228
    for item in briefing["items"][:3]:
        category = str(item.get("category") or "DISPATCH").upper()
        headline = str(item.get("headline") or "").strip()
        if not headline:
            continue

        draw.text((SAFE_MARGIN, y), category, font=cat_font, fill=TEXT_BLACK, anchor="lt")
        y += 30

        h_font = pick_text_font(headline, 26, serif=True)
        lines = wrap_lines(draw, headline, h_font, CANVAS_WIDTH - SAFE_MARGIN * 2)
        if len(lines) > 2:
            h_font = pick_text_font(headline, 22, serif=True)
            lines = wrap_lines(draw, headline, h_font, CANVAS_WIDTH - SAFE_MARGIN * 2)

        for line in lines[:2]:
            draw.text((SAFE_MARGIN, y), line, font=h_font, fill=TEXT_BLACK, anchor="lt")
            y += int(h_font.size * 1.32)

        y += 14
        draw.line((SAFE_MARGIN, y, CANVAS_WIDTH - SAFE_MARGIN, y), fill=RULE_DARK, width=1)
        y += 30

    foot = f"EDITION {briefing.get('date', now.strftime('%Y-%m-%d'))} · {briefing.get('source', 'LOCAL')}"
    foot_font = fit_single_line(draw, foot.upper(), CANVAS_WIDTH - 64, 16, 13, serif=False)
    draw.text((CANVAS_WIDTH // 2, 750), foot.upper(), font=foot_font, fill=TEXT_SECONDARY, anchor="mm")

    return img, {
        "theme_id": "briefing",
        "asset_id": f"briefing_{edition}_{briefing.get('date', now.strftime('%Y-%m-%d'))}",
        "title": f"{edition_title} ({briefing.get('date', now.strftime('%Y-%m-%d'))})",
        "attribution": str(briefing.get("source") or "Local Briefing"),
        "layout": edition,
    }
