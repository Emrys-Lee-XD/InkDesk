"""Renderers for T01 Doré, T02 Sketchbook, T04 Curiosities, and T05 Grand Tour."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from inkdesk.imaging import CANVAS_HEIGHT, CANVAS_WIDTH, RenderError, prepare_artwork
from inkdesk.models import Asset
from inkdesk.render import (
    RULE_DARK,
    SAFE_MARGIN,
    TEXT_BLACK,
    TEXT_SECONDARY,
    draw_header,
    fit_single_line,
    new_canvas,
    pick_text_font,
    wrap_lines,
)

DEFAULT_HEADERS = {
    "dore": "THE DORÉ COLLECTION",
    "sketchbook": "FROM THE SKETCHBOOK",
    "curiosities": "CABINET OF CURIOSITIES",
    "grand_tour": "THE GRAND TOUR",
}


def _resolve_image_path(asset: Asset, theme_config: dict[str, Any]) -> Path:
    root = theme_config.get("root_dir")
    p = Path(asset.path)
    if not p.is_absolute() and root:
        p = Path(root) / p
    if not p.is_file():
        raise RenderError(f"Asset image missing: {p}")
    return p


def _build_subtitle(asset: Asset) -> str:
    parts = [p for p in (asset.creator, asset.collection or asset.work_chapter or asset.date_period) if p]
    if not parts and asset.credit_line:
        parts.append(asset.credit_line)
    return " · ".join(parts) if parts else asset.license or "Public Domain"


def _draw_caption(
    draw: Any,
    title: str,
    subtitle: str,
    rule_y: int = 696,
) -> None:
    """Draw bottom rule, wrapped 1–2 line title without horizontal clipping, and subtitle."""
    max_w = CANVAS_WIDTH - SAFE_MARGIN * 2
    title_font = pick_text_font(title, 26, serif=True)
    lines = wrap_lines(draw, title, title_font, max_w)
    if len(lines) > 1:
        title_font = pick_text_font(title, 21, serif=True)
        lines = wrap_lines(draw, title, title_font, max_w)
    if len(lines) > 2:
        # Keep to 2 clean lines with ellipsis if exceptionally long museum catalog title
        lines = lines[:2]
        while draw.textbbox((0, 0), lines[1] + "…", font=title_font)[2] > max_w and len(lines[1]) > 4:
            lines[1] = lines[1][:-1].rstrip()
        lines[1] = lines[1] + "…"

    draw.line((SAFE_MARGIN, rule_y, CANVAS_WIDTH - SAFE_MARGIN, rule_y), fill=RULE_DARK, width=1)
    if len(lines) == 1:
        draw.text((CANVAS_WIDTH // 2, rule_y + 34), lines[0], font=title_font, fill=TEXT_BLACK, anchor="mm")
        sub_y = rule_y + 66
    else:
        draw.text((CANVAS_WIDTH // 2, rule_y + 24), lines[0], font=title_font, fill=TEXT_BLACK, anchor="mm")
        draw.text((CANVAS_WIDTH // 2, rule_y + 49), lines[1], font=title_font, fill=TEXT_BLACK, anchor="mm")
        sub_y = rule_y + 76

    sub_font = fit_single_line(draw, subtitle, max_w, 17, 13, serif=False)
    draw.text((CANVAS_WIDTH // 2, sub_y), subtitle, font=sub_font, fill=TEXT_SECONDARY, anchor="mm")


def render_art_theme(
    theme_id: str,
    asset: Asset | None,
    now: datetime,
    theme_config: dict[str, Any],
) -> tuple[Any, dict[str, Any]]:
    """Render T01, T02, T04, or T05 artwork page without clocks or device telemetry."""
    if asset is None:
        raise RenderError(f"Theme {theme_id!r} requires an approved Asset")

    img, draw = new_canvas()
    header_title = theme_config.get("title") or DEFAULT_HEADERS[theme_id]
    layout = (asset.layout_hint or theme_config.get("layout") or "D1").upper()
    profile = asset.gray_profile or theme_config.get("gray_profile") or "original_gray"
    image_path = _resolve_image_path(asset, theme_config)

    if layout == "D2":
        # D2 Full-page engraving: 20 px margin, caption only at bottom
        art_w, art_h = CANVAS_WIDTH - 40, CANVAS_HEIGHT - 120
        art = prepare_artwork(image_path, art_w, art_h, profile=profile)
        paste_x = (CANVAS_WIDTH - art.width) // 2
        paste_y = 20 + (art_h - art.height) // 2
        img.paste(art, (paste_x, paste_y))
        _draw_caption(draw, asset.title, _build_subtitle(asset), rule_y=696)

    elif layout == "D3" and asset.passage_text:
        # D3 Illustration + verified public-domain passage
        draw_header(draw, header_title)
        art_w, art_h = 536, 470
        art = prepare_artwork(image_path, art_w, art_h, profile=profile)
        paste_x = (CANVAS_WIDTH - art.width) // 2
        paste_y = 76 + (art_h - art.height) // 2
        img.paste(art, (paste_x, paste_y))

        draw.line((SAFE_MARGIN, 560, CANVAS_WIDTH - SAFE_MARGIN, 560), fill=RULE_DARK, width=1)
        passage_font = pick_text_font(asset.passage_text, 22, serif=True)
        lines = wrap_lines(draw, asset.passage_text, passage_font, CANVAS_WIDTH - 76)
        if len(lines) > 4:
            passage_font = pick_text_font(asset.passage_text, 18, serif=True)
            lines = wrap_lines(draw, asset.passage_text, passage_font, CANVAS_WIDTH - 76)
        y = 582
        for line in lines[:4]:
            draw.text((CANVAS_WIDTH // 2, y), line, font=passage_font, fill=TEXT_BLACK, anchor="mt")
            y += 28

        credit = asset.passage_locator or _build_subtitle(asset)
        credit_font = fit_single_line(draw, credit, CANVAS_WIDTH - 64, 16, 13, serif=False)
        draw.text((CANVAS_WIDTH // 2, 760), credit, font=credit_font, fill=TEXT_SECONDARY, anchor="mm")

    else:
        # Standard Gallery / Sketchbook / Specimen / Grand Tour layout (75%-85% artwork focus)
        draw_header(draw, header_title)
        top_y = 80
        bottom_rule_y = 690
        avail_w = CANVAS_WIDTH - SAFE_MARGIN * 2  # 536
        avail_h = bottom_rule_y - top_y - 14      # 596
        art = prepare_artwork(image_path, avail_w, avail_h, profile=profile)
        paste_x = (CANVAS_WIDTH - art.width) // 2
        paste_y = top_y + (avail_h - art.height) // 2
        img.paste(art, (paste_x, paste_y))
        _draw_caption(draw, asset.title, _build_subtitle(asset), rule_y=bottom_rule_y)

    meta = {
        "theme_id": theme_id,
        "asset_id": asset.asset_id,
        "title": asset.title,
        "attribution": f"{asset.creator} · {asset.license or asset.rights_status}",
        "layout": layout,
        "gray_profile": profile,
    }
    return img, meta
