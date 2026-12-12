"""Renderer for T03 Daily Quotations (Q1 Western, Q2 Chinese vertical, Q3 bilingual)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from inkdesk.imaging import CANVAS_HEIGHT, CANVAS_WIDTH, RenderError
from inkdesk.models import Quote
from inkdesk.render import (
    CJK_SERIF_BOLD_FONTS,
    CJK_SERIF_REGULAR_FONTS,
    RULE_DARK,
    SAFE_MARGIN,
    SERIF_REGULAR_FONTS,
    TEXT_BLACK,
    TEXT_SECONDARY,
    draw_header,
    fit_single_line,
    has_cjk,
    load_font,
    new_canvas,
    pick_text_font,
    wrap_lines,
)

# Vertical CJK punctuation rotation/offset hints for Songti vertical layout
CJK_TOP_RIGHT_PUNCT = set("，。、；：！？")


def _render_q1_western(quote: Quote, now: datetime, header: str) -> tuple[Any, dict[str, Any]]:
    img, draw = new_canvas()
    draw_header(draw, header)

    quote_mark_font = load_font(SERIF_REGULAR_FONTS, 112)
    draw.text((CANVAS_WIDTH // 2, 138), "“", font=quote_mark_font, fill=TEXT_BLACK, anchor="mm")

    max_w = CANVAS_WIDTH - 88  # 512
    chosen_font = None
    chosen_lines: list[str] = []
    chosen_step = 50
    for size in range(42, 25, -2):
        font = pick_text_font(quote.exact_text, size, serif=True)
        lines = wrap_lines(draw, quote.exact_text, font, max_w)
        step = int(size * 1.38)
        if len(lines) * step <= 320:
            chosen_font = font
            chosen_lines = lines
            chosen_step = step
            break

    if chosen_font is None:
        raise RenderError(f"Quote {quote.asset_id} exceeds Q1 vertical budget without truncation")

    total_h = len(chosen_lines) * chosen_step
    start_y = 205 + max(0, (300 - total_h) // 2)
    for idx, line in enumerate(chosen_lines):
        draw.text((CANVAS_WIDTH // 2, start_y + idx * chosen_step), line, font=chosen_font, fill=TEXT_BLACK, anchor="mt")

    draw.line((240, 540, 360, 540), fill=RULE_DARK, width=1)
    author_font = fit_single_line(draw, quote.creator, CANVAS_WIDTH - 80, 29, 18, serif=True)
    work_label = f"{quote.work_chapter}" + (f" · {quote.locator}" if quote.locator else "")
    work_font = fit_single_line(draw, work_label.upper(), CANVAS_WIDTH - 80, 18, 13, serif=False)

    draw.text((CANVAS_WIDTH // 2, 584), quote.creator, font=author_font, fill=TEXT_BLACK, anchor="mm")
    draw.text((CANVAS_WIDTH // 2, 622), work_label.upper(), font=work_font, fill=TEXT_SECONDARY, anchor="mm")

    date_label = now.strftime("%d %B %Y").upper()
    date_font = fit_single_line(draw, date_label, 400, 17, 14, serif=False)
    draw.text((CANVAS_WIDTH // 2, 750), date_label, font=date_font, fill=TEXT_SECONDARY, anchor="mm")

    return img, {"layout": "Q1", "lines": len(chosen_lines)}


def _render_q2_chinese(quote: Quote, now: datetime) -> tuple[Any, dict[str, Any]]:
    """Render Classical Chinese page: right-to-left vertical columns, fallback to horizontal Songti."""
    img, draw = new_canvas()
    draw_header(draw, "一 日 一 言")

    chars = [ch for ch in quote.exact_text if not ch.isspace()]
    # Try vertical right-to-left columns matching DESIGN_PREVIEW.html (03b)
    font_size = 48 if len(chars) <= 24 else 40 if len(chars) <= 36 else 34
    col_capacity = 6 if font_size >= 48 else 7 if font_size >= 40 else 8
    max_cols = 5 if font_size >= 48 else 6
    cell_h = int(font_size * 1.42)

    if len(chars) <= col_capacity * max_cols:
        font = load_font(CJK_SERIF_BOLD_FONTS, font_size)
        columns: list[list[str]] = [
            chars[i : i + col_capacity] for i in range(0, len(chars), col_capacity)
        ]
        num_cols = len(columns)
        col_gap = min(124, max(78, 440 // max(1, num_cols)))
        right_x = CANVAS_WIDTH // 2 + ((num_cols - 1) * col_gap) // 2
        top_y = 148

        for col_idx, col_chars in enumerate(columns):
            cx = right_x - col_idx * col_gap
            for row_idx, ch in enumerate(col_chars):
                cy = top_y + row_idx * cell_h
                if ch in CJK_TOP_RIGHT_PUNCT:
                    # Tuck CJK punctuation slightly up-right in vertical column
                    draw.text((cx + font_size // 3, cy - font_size // 5), ch, font=font, fill=TEXT_BLACK, anchor="mm")
                else:
                    draw.text((cx, cy), ch, font=font, fill=TEXT_BLACK, anchor="mm")
        mode_used = "Q2-vertical"
    else:
        # Clean horizontal Songti fallback for longer classical passages
        font = load_font(CJK_SERIF_REGULAR_FONTS, 30)
        lines = wrap_lines(draw, quote.exact_text, font, CANVAS_WIDTH - 104)
        if len(lines) * 44 > 440:
            font = load_font(CJK_SERIF_REGULAR_FONTS, 24)
            lines = wrap_lines(draw, quote.exact_text, font, CANVAS_WIDTH - 104)
        if len(lines) * 36 > 460:
            raise RenderError(f"Chinese quote {quote.asset_id} exceeds Q2 canvas budget")
        step = int(font.size * 1.48)
        start_y = 160 + max(0, (400 - len(lines) * step) // 2)
        for idx, line in enumerate(lines):
            draw.text((CANVAS_WIDTH // 2, start_y + idx * step), line, font=font, fill=TEXT_BLACK, anchor="mt")
        mode_used = "Q2-horizontal-fallback"

    attr_text = f"{quote.creator} · {quote.work_chapter}"
    attr_font = fit_single_line(draw, attr_text, CANVAS_WIDTH - 80, 27, 18, serif=True)
    sub_text = f"{quote.edition or quote.locator or '公共領域原文'} · {now.strftime('%Y-%m-%d')}"
    sub_font = fit_single_line(draw, sub_text, CANVAS_WIDTH - 80, 17, 13, serif=False)

    draw.text((CANVAS_WIDTH // 2, 690), attr_text, font=attr_font, fill=TEXT_BLACK, anchor="mm")
    draw.text((CANVAS_WIDTH // 2, 742), sub_text, font=sub_font, fill=TEXT_SECONDARY, anchor="mm")
    return img, {"layout": mode_used}


def _render_q3_bilingual(quote: Quote, now: datetime, header: str) -> tuple[Any, dict[str, Any]]:
    img, draw = new_canvas()
    draw_header(draw, header)

    orig_font = pick_text_font(quote.exact_text, 34, serif=True)
    orig_lines = wrap_lines(draw, quote.exact_text, orig_font, CANVAS_WIDTH - 96)
    if len(orig_lines) > 5:
        orig_font = pick_text_font(quote.exact_text, 28, serif=True)
        orig_lines = wrap_lines(draw, quote.exact_text, orig_font, CANVAS_WIDTH - 96)

    y = 140
    step = int(orig_font.size * 1.38)
    for line in orig_lines[:6]:
        draw.text((CANVAS_WIDTH // 2, y), line, font=orig_font, fill=TEXT_BLACK, anchor="mt")
        y += step

    draw.line((220, y + 20, 380, y + 20), fill=RULE_DARK, width=1)
    y += 48

    trans = quote.translation_text or ""
    if trans:
        tr_font = pick_text_font(trans, 22, serif=True)
        tr_lines = wrap_lines(draw, trans, tr_font, CANVAS_WIDTH - 108)
        for line in tr_lines[:5]:
            draw.text((CANVAS_WIDTH // 2, y), line, font=tr_font, fill=TEXT_SECONDARY, anchor="mt")
            y += 32

    attr = f"{quote.creator} · {quote.work_chapter}" + (f" · {quote.locator}" if quote.locator else "")
    attr_font = fit_single_line(draw, attr, CANVAS_WIDTH - 80, 22, 15, serif=True)
    draw.text((CANVAS_WIDTH // 2, 686), attr, font=attr_font, fill=TEXT_BLACK, anchor="mm")

    credit = quote.translation_credit or now.strftime("%d %B %Y").upper()
    credit_font = fit_single_line(draw, credit, CANVAS_WIDTH - 80, 16, 13, serif=False)
    draw.text((CANVAS_WIDTH // 2, 742), credit, font=credit_font, fill=TEXT_SECONDARY, anchor="mm")

    return img, {"layout": "Q3"}


def render_quote(
    asset: Quote | None,
    now: datetime,
    theme_config: dict[str, Any],
) -> tuple[Any, dict[str, Any]]:
    """Render T03 Daily Quotations."""
    if asset is None:
        raise RenderError("Theme 'quotes' requires an approved Quote")

    header = theme_config.get("title") or "A THOUGHT FOR TODAY"
    layout = (asset.layout_hint or theme_config.get("layout") or "Q1").upper()

    if layout == "Q3" and asset.translation_text:
        img, extra = _render_q3_bilingual(asset, now, header)
    elif layout == "Q2" or (asset.language.startswith("zh") and has_cjk(asset.exact_text)):
        img, extra = _render_q2_chinese(asset, now)
    else:
        img, extra = _render_q1_western(asset, now, header)

    meta = {
        "theme_id": "quotes",
        "asset_id": asset.asset_id,
        "title": f"{asset.creator} — {asset.work_chapter}",
        "attribution": f"{asset.edition or asset.locator or asset.license}",
        **extra,
    }
    return img, meta
