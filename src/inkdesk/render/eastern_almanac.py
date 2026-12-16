"""Pure E01/E03 renderer for The Eastern Almanac (歲時清賞, CR-003)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from PIL import ImageDraw

from inkdesk.eastern_calendar import (
    format_chinese_day,
    format_chinese_month,
    format_chinese_year,
    format_weekday,
    to_locale_text,
)
from inkdesk.imaging import CANVAS_HEIGHT, CANVAS_WIDTH, prepare_artwork
from inkdesk.models import Asset, DailyCalendarPage, Quote
from inkdesk.render import (
    RULE_DARK,
    SAFE_MARGIN,
    TEXT_BLACK,
    TEXT_SECONDARY,
    fit_single_line,
    new_canvas,
    pick_text_font,
    wrap_lines,
)

LOGGER = logging.getLogger(__name__)
CONTENT_W = CANVAS_WIDTH - SAFE_MARGIN * 2


def _ellipsize_to_width(draw: ImageDraw.ImageDraw, text: str, font: Any, max_w: int) -> str:
    if draw.textbbox((0, 0), text, font=font)[2] <= max_w:
        return text
    cur = text
    while len(cur) > 1 and draw.textbbox((0, 0), cur + "…", font=font)[2] > max_w:
        cur = cur[:-1]
    return cur + "…"


def _format_artwork_caption(art: Asset, locale: str) -> tuple[str, str]:
    parts: list[str] = []
    dynasty = (art.dynasty or art.date_period or "").strip()
    creator = (art.creator or "").strip()
    title = (art.title or "").strip()
    if dynasty:
        parts.append(dynasty)
    if creator and creator.lower() not in ("unknown", "unknown artist"):
        parts.append(creator)
    if title:
        parts.append(title)
    main_line = " · ".join(parts) if parts else "Classical Painting"
    if art.crop_note:
        main_line = f"{main_line}（{art.crop_note}）"
    credit_parts = [p for p in (art.collection, art.license) if p]
    sub_line = " · ".join(credit_parts)
    return to_locale_text(main_line, locale) if any("一" <= c <= "鿿" for c in main_line) else main_line, sub_line


def _build_calendar_lines(page: DailyCalendarPage, theme_config: dict[str, Any], locale: str) -> tuple[str, str]:
    from datetime import date

    d = date.fromisoformat(page.display_date)
    weekday_str = format_weekday(d)
    show_lunar = bool(theme_config.get("show_lunar", True))
    show_ganzhi = bool(theme_config.get("show_ganzhi_year", True))
    show_solar = bool(theme_config.get("show_solar_terms", True))
    show_festivals = bool(theme_config.get("show_festivals", True))

    line1_parts = [weekday_str]
    if page.lunar_supported:
        lunar_bits: list[str] = []
        if show_ganzhi and page.ganzhi_year:
            lunar_bits.append(f"{page.ganzhi_year}年")
        if show_lunar and page.lunar_month_name and page.lunar_day_name:
            lunar_bits.append(f"{page.lunar_month_name}{page.lunar_day_name}")
        if lunar_bits:
            line1_parts.append(" ".join(lunar_bits))

    line1 = to_locale_text(" · ".join(line1_parts), locale)

    fests = list(page.festivals) if (page.lunar_supported and show_festivals) else []
    term_today = page.solar_term_today if (page.lunar_supported and show_solar) else None
    cur_term = page.current_solar_term if (page.lunar_supported and show_solar) else None

    line2_parts: list[str] = []
    if fests:
        line2_parts.append(" · ".join(fests))
    if term_today and term_today not in fests:
        line2_parts.append(f"節氣 · {term_today}")
    elif not fests and cur_term:
        line2_parts.append(f"{cur_term}時節")

    line2 = to_locale_text(" · ".join(line2_parts), locale)
    return line1, line2


def render_eastern_almanac(
    page: DailyCalendarPage,
    art_asset: Asset | None,
    quote: Quote | None,
    art_path: Path | None,
    theme_config: dict[str, Any],
) -> tuple[Any, dict[str, Any]]:
    """Pure E01/E03 renderer for The Eastern Almanac (600x800 grayscale 'L', zero network I/O)."""
    from datetime import date

    locale = str(theme_config.get("locale") or "zh-Hant")
    d = date.fromisoformat(page.display_date)
    img, draw = new_canvas()

    # 1. Top Title (y 22-66)
    header_text = to_locale_text("歲 時 清 賞", locale)
    header_font = pick_text_font(header_text, size=25, serif=True, bold=True)
    draw.text((CANVAS_WIDTH // 2, 42), header_text, font=header_font, fill=TEXT_BLACK, anchor="mm")

    # 2. Gregorian Year/Month + Big Day + Lunar/Solar Term (y 70-252)
    ym_text = to_locale_text(f"{format_chinese_year(d.year)} · {format_chinese_month(d.month)}", locale)
    ym_font = pick_text_font(ym_text, size=21, serif=True, bold=False)
    draw.text((CANVAS_WIDTH // 2, 82), ym_text, font=ym_font, fill=TEXT_SECONDARY, anchor="mm")

    day_text = to_locale_text(format_chinese_day(d.day), locale)
    day_font = fit_single_line(draw, day_text, max_width=CONTENT_W, start_size=92, min_size=64, serif=True, bold=True)
    draw.text((CANVAS_WIDTH // 2, 144), day_text, font=day_font, fill=TEXT_BLACK, anchor="mm")

    cal_line1, cal_line2 = _build_calendar_lines(page, theme_config, locale)
    l1_font = fit_single_line(draw, cal_line1, max_width=CONTENT_W, start_size=21, min_size=16, serif=True, bold=False)
    draw.text((CANVAS_WIDTH // 2, 206), cal_line1, font=l1_font, fill=TEXT_BLACK, anchor="mm")

    if cal_line2:
        l2_font = fit_single_line(draw, cal_line2, max_width=CONTENT_W, start_size=19, min_size=15, serif=True, bold=False)
        draw.text((CANVAS_WIDTH // 2, 234), cal_line2, font=l2_font, fill=TEXT_SECONDARY, anchor="mm")

    draw.line((SAFE_MARGIN, 258, CANVAS_WIDTH - SAFE_MARGIN, 258), fill=RULE_DARK, width=1)

    # 3. Prepare artwork (E01) or degrade cleanly (E03)
    prepared_art = None
    if art_asset is not None and art_path is not None and art_path.is_file():
        profile = str(theme_config.get("gray_profile") or art_asset.gray_profile or "original_gray")
        try:
            prepared_art = prepare_artwork(art_path, CONTENT_W, 308, profile=profile)
        except Exception as exc:
            LOGGER.warning("Failed preparing artwork %s; falling back to E03: %s", art_path, exc)
            prepared_art = None

    layout_used = "E01" if prepared_art is not None else "E03"

    if prepared_art is not None and art_asset is not None:
        # E01 Standard Layout
        box_top = 268
        box_h = 310
        aw, ah = prepared_art.size
        paste_x = (CANVAS_WIDTH - aw) // 2
        paste_y = box_top + (box_h - ah) // 2
        img.paste(prepared_art, (paste_x, paste_y))
        draw.rectangle((paste_x - 1, paste_y - 1, paste_x + aw, paste_y + ah), outline=204, width=1)

        # Artwork caption (y 586-632)
        cap_main, cap_sub = _format_artwork_caption(art_asset, locale)
        cap_font = fit_single_line(draw, cap_main, max_width=CONTENT_W, start_size=17, min_size=14, serif=True, bold=False)
        if draw.textbbox((0, 0), cap_main, font=cap_font)[2] <= CONTENT_W:
            draw.text((CANVAS_WIDTH // 2, 596 if cap_sub else 606), cap_main, font=cap_font, fill=TEXT_SECONDARY, anchor="mm")
            if cap_sub:
                sub_font = pick_text_font(cap_sub, size=14, serif=False, bold=False)
                sub_fitted = _ellipsize_to_width(draw, cap_sub, sub_font, CONTENT_W)
                draw.text((CANVAS_WIDTH // 2, 619), sub_fitted, font=sub_font, fill=105, anchor="mm")
        elif not cap_sub:
            cap_lines = wrap_lines(draw, cap_main, cap_font, CONTENT_W)
            if len(cap_lines) > 2:
                cap_lines = cap_lines[:2]
                cap_lines[-1] = _ellipsize_to_width(draw, cap_lines[-1], cap_font, CONTENT_W)
            draw.text((CANVAS_WIDTH // 2, 597), cap_lines[0], font=cap_font, fill=TEXT_SECONDARY, anchor="mm")
            if len(cap_lines) > 1:
                draw.text((CANVAS_WIDTH // 2, 620), cap_lines[1], font=cap_font, fill=TEXT_SECONDARY, anchor="mm")
        else:
            line1_fitted = _ellipsize_to_width(draw, cap_main, cap_font, CONTENT_W)
            draw.text((CANVAS_WIDTH // 2, 596), line1_fitted, font=cap_font, fill=TEXT_SECONDARY, anchor="mm")
            sub_font = pick_text_font(cap_sub, size=14, serif=False, bold=False)
            sub_fitted = _ellipsize_to_width(draw, cap_sub, sub_font, CONTENT_W)
            draw.text((CANVAS_WIDTH // 2, 619), sub_fitted, font=sub_font, fill=105, anchor="mm")

        draw.line((SAFE_MARGIN, 638, CANVAS_WIDTH - SAFE_MARGIN, 638), fill=RULE_DARK, width=1)

        # Quote Area (y 648-754)
        if quote is not None and quote.exact_text.strip():
            q_text = quote.exact_text.strip()
            chosen_font = pick_text_font(q_text, size=19, serif=True, bold=False)
            chosen_lines: list[str] = []
            for sz in (24, 22, 21, 20, 19):
                cand_font = pick_text_font(q_text, size=sz, serif=True, bold=False)
                cand_lines = [ln for ln in wrap_lines(draw, q_text, cand_font, CONTENT_W) if ln]
                has_orphan = len(cand_lines) > 1 and len(cand_lines[-1].rstrip("。！？，；：")) <= 2
                if (len(cand_lines) <= 3 and not has_orphan) or sz == 19:
                    chosen_font = cand_font
                    chosen_lines = cand_lines
                    break
                chosen_font = cand_font
                chosen_lines = cand_lines

            if len(chosen_lines) > 3:
                chosen_lines = chosen_lines[:3]
                chosen_lines[-1] = _ellipsize_to_width(draw, chosen_lines[-1], chosen_font, CONTENT_W)

            line_h = chosen_font.size + 7
            attr_text = f"—— {quote.creator}《{quote.work_chapter}》"
            attr_font = fit_single_line(draw, attr_text, max_width=CONTENT_W, start_size=17, min_size=14, serif=True)
            total_block_h = len(chosen_lines) * line_h + 24
            y_start = 646 + max(0, (104 - total_block_h) // 2)
            for idx, ln in enumerate(chosen_lines):
                draw.text(
                    (CANVAS_WIDTH // 2, y_start + idx * line_h + line_h // 2),
                    ln,
                    font=chosen_font,
                    fill=TEXT_BLACK,
                    anchor="mm",
                )
            draw.text(
                (CANVAS_WIDTH // 2, y_start + len(chosen_lines) * line_h + 14),
                attr_text,
                font=attr_font,
                fill=TEXT_SECONDARY,
                anchor="mm",
            )
    else:
        # E03 Text-Only Graceful Fallback
        if quote is not None and quote.exact_text.strip():
            q_text = quote.exact_text.strip()
            chosen_font = pick_text_font(q_text, size=22, serif=True, bold=False)
            chosen_lines = []
            for sz in (30, 28, 25, 22):
                cand_font = pick_text_font(q_text, size=sz, serif=True, bold=False)
                cand_lines = [ln for ln in wrap_lines(draw, q_text, cand_font, CONTENT_W - 36) if ln]
                chosen_font = cand_font
                chosen_lines = cand_lines
                if len(cand_lines) <= 6:
                    break
            if len(chosen_lines) > 6:
                chosen_lines = chosen_lines[:6]
                chosen_lines[-1] = _ellipsize_to_width(draw, chosen_lines[-1], chosen_font, CONTENT_W - 36)

            line_h = chosen_font.size + 14
            attr_text = f"—— {quote.creator}《{quote.work_chapter}》"
            attr_font = fit_single_line(draw, attr_text, max_width=CONTENT_W, start_size=20, min_size=16, serif=True)
            total_h = len(chosen_lines) * line_h + 44
            y_start = 286 + max(0, (420 - total_h) // 2)
            for idx, ln in enumerate(chosen_lines):
                draw.text(
                    (CANVAS_WIDTH // 2, y_start + idx * line_h + line_h // 2),
                    ln,
                    font=chosen_font,
                    fill=TEXT_BLACK,
                    anchor="mm",
                )
            draw.text(
                (CANVAS_WIDTH // 2, y_start + len(chosen_lines) * line_h + 26),
                attr_text,
                font=attr_font,
                fill=TEXT_SECONDARY,
                anchor="mm",
            )
        else:
            note = to_locale_text("歲時靜候 · 暫無館藏圖文", locale)
            note_font = pick_text_font(note, size=22, serif=True, bold=False)
            draw.text((CANVAS_WIDTH // 2, 495), note, font=note_font, fill=TEXT_SECONDARY, anchor="mm")

    # 4. Subtle Footer Brand (y 774)
    footer_font = pick_text_font("I N K D E S K", size=13, serif=True, bold=False)
    draw.text((CANVAS_WIDTH // 2, 774), "I N K D E S K", font=footer_font, fill=120, anchor="mm")

    # Manifest metadata
    title_str = to_locale_text(f"歲時清賞 · {format_chinese_month(d.month)}{day_text}", locale)
    if art_asset is not None and layout_used == "E01":
        attr_parts = [p for p in (art_asset.creator, art_asset.collection) if p]
        attribution = " · ".join(attr_parts) or "Public Domain"
    elif quote is not None:
        attribution = f"{quote.creator}《{quote.work_chapter}》"
    else:
        attribution = "Hong Kong Observatory Calendar"

    return img, {
        "title": title_str,
        "attribution": attribution,
        "theme_id": "eastern_almanac",
        "asset_id": f"eastern_almanac_{page.display_date}_r{page.content_revision}",
        "layout": layout_used,
    }
