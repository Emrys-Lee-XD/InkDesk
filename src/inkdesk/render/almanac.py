"""Renderer for T08 The Daily Almanac (Layout A newspaper & Layout B minimal)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from inkdesk.imaging import CANVAS_WIDTH
from inkdesk.render import (
    RULE_DARK,
    SAFE_MARGIN,
    SANS_REGULAR_FONTS,
    SERIF_BOLD_FONTS,
    SERIF_REGULAR_FONTS,
    TEXT_BLACK,
    TEXT_SECONDARY,
    draw_header,
    fit_single_line,
    load_font,
    new_canvas,
)


def _status_tag(status: str) -> str:
    if status == "stale":
        return " (STALE)"
    if status == "unavailable":
        return ""
    return ""


def render_almanac(
    now: datetime,
    theme_config: dict[str, Any],
    data_snapshot: dict[str, Any],
) -> tuple[Any, dict[str, Any]]:
    """Render T08 Daily Almanac using provided data_snapshot (no network I/O)."""
    img, draw = new_canvas()
    header = theme_config.get("title") or "THE DAILY ALMANAC"
    layout = (theme_config.get("layout") or "A").upper()
    draw_header(draw, header)

    weather = data_snapshot.get("weather", {})
    aqi = data_snapshot.get("aqi", {})
    fx = data_snapshot.get("fx", {})
    cal = data_snapshot.get("calendar", {})
    city_name = str(weather.get("city") or "BOLOGNA").upper()

    if layout == "B":
        # Minimal far-distance legible clock + weather
        clock_font = load_font(SERIF_REGULAR_FONTS, 152)
        date_font = load_font(SANS_REGULAR_FONTS, 24)
        draw.text((CANVAS_WIDTH // 2, 238), now.strftime("%H:%M"), font=clock_font, fill=TEXT_BLACK, anchor="mm")
        draw.text((CANVAS_WIDTH // 2, 336), now.strftime("%A · %d %B").upper(), font=date_font, fill=TEXT_SECONDARY, anchor="mm")
        draw.line((SAFE_MARGIN, 390, CANVAS_WIDTH - SAFE_MARGIN, 390), fill=RULE_DARK, width=1)

        temp_val = weather.get("temp_c")
        temp_str = f"{round(float(temp_val))}°C" if temp_val is not None else "--°C"
        cond_str = str(weather.get("condition") or "Unavailable")
        temp_font = load_font(SERIF_REGULAR_FONTS, 86)
        cond_font = fit_single_line(draw, f"{city_name} · {cond_str}", CANVAS_WIDTH - 64, 28, 18, serif=False)
        draw.text((CANVAS_WIDTH // 2, 504), temp_str, font=temp_font, fill=TEXT_BLACK, anchor="mm")
        draw.text((CANVAS_WIDTH // 2, 588), f"{city_name} · {cond_str}", font=cond_font, fill=TEXT_SECONDARY, anchor="mm")

        obs = weather.get("observed_at") or "--"
        st = str(weather.get("status", "unavailable")).upper()
        foot = f"{st} · OBS {obs}"
        foot_font = fit_single_line(draw, foot, CANVAS_WIDTH - 64, 17, 13, serif=False)
        draw.line((SAFE_MARGIN, 704, CANVAS_WIDTH - SAFE_MARGIN, 704), fill=RULE_DARK, width=1)
        draw.text((CANVAS_WIDTH // 2, 748), foot, font=foot_font, fill=TEXT_SECONDARY, anchor="mm")

        return img, {
            "theme_id": "almanac",
            "asset_id": f"almanac_B_{now.strftime('%Y%m%d_%H%M')}",
            "title": f"Daily Almanac {now.strftime('%H:%M')}",
            "attribution": "Open-Meteo",
            "layout": "B",
        }

    # Layout A: Newspaper Almanac (matches DESIGN_PREVIEW.html)
    clock_font = load_font(SERIF_REGULAR_FONTS, 124)
    date_font = load_font(SANS_REGULAR_FONTS, 22)
    draw.text((CANVAS_WIDTH // 2, 148), now.strftime("%H:%M"), font=clock_font, fill=TEXT_BLACK, anchor="mm")
    draw.text((CANVAS_WIDTH // 2, 232), now.strftime("%A · %d %B").upper(), font=date_font, fill=TEXT_SECONDARY, anchor="mm")
    draw.line((SAFE_MARGIN, 262, CANVAS_WIDTH - SAFE_MARGIN, 262), fill=RULE_DARK, width=1)

    # Weather row
    temp_val = weather.get("temp_c")
    temp_str = f"{round(float(temp_val))}°C" if temp_val is not None else "--"
    temp_font = load_font(SERIF_REGULAR_FONTS, 66)
    draw.text((SAFE_MARGIN + 8, 318), temp_str, font=temp_font, fill=TEXT_BLACK, anchor="lm")

    w_status = str(weather.get("status", "unavailable"))
    city_label = f"{city_name}{_status_tag(w_status)}"
    cond_label = str(weather.get("condition") or "Weather unavailable")
    obs_label = weather.get("observed_at")
    if obs_label:
        cond_sub = f"Obs {obs_label}"
    else:
        cond_sub = "Cached/offline"

    city_font = fit_single_line(draw, city_label, 310, 19, 14, serif=False)
    cond_font = fit_single_line(draw, cond_label, 330, 27, 18, serif=False)
    obs_font = fit_single_line(draw, cond_sub, 310, 14, 12, serif=False)
    draw.text((CANVAS_WIDTH - SAFE_MARGIN, 294), city_label, font=city_font, fill=TEXT_SECONDARY, anchor="rm")
    draw.text((CANVAS_WIDTH - SAFE_MARGIN, 326), cond_label, font=cond_font, fill=TEXT_BLACK, anchor="rm")
    draw.text((CANVAS_WIDTH - SAFE_MARGIN, 354), cond_sub, font=obs_font, fill=TEXT_SECONDARY, anchor="rm")

    draw.line((SAFE_MARGIN, 374, CANVAS_WIDTH - SAFE_MARGIN, 374), fill=RULE_DARK, width=1)

    # 3-Column Metrics: EUROPEAN AQI | EUR/CNY | SUNSET
    col_centers = (114, 300, 486)
    label_font = load_font(SANS_REGULAR_FONTS, 14)
    val_font = load_font(SERIF_REGULAR_FONTS, 35)
    sub_font = load_font(SANS_REGULAR_FONTS, 13)

    aqi_val = aqi.get("european_aqi")
    aqi_str = str(int(round(float(aqi_val)))) if aqi_val is not None else "--"
    aqi_sub = "STALE" if aqi.get("status") == "stale" else (str(aqi.get("band") or "EU scale"))

    fx_rate = fx.get("eur_cny")
    fx_str = f"{float(fx_rate):.3f}" if fx_rate is not None else "--"
    fx_date = str(fx.get("quote_date") or "")
    fx_sub = f"ECB {fx_date}" if fx_date else "Unavailable"
    if fx.get("status") == "stale" and fx_date:
        fx_sub = f"ECB {fx_date}*"

    sunset = str(weather.get("sunset") or "--:--")
    sunrise = str(weather.get("sunrise") or "")
    sun_sub = f"Rise {sunrise}" if sunrise else "Local solar"

    metrics = [
        ("EUROPEAN AQI", aqi_str, aqi_sub),
        ("EUR / CNY", fx_str, fx_sub),
        ("SUNSET", sunset, sun_sub),
    ]
    for cx, (lbl, val, sub) in zip(col_centers, metrics):
        draw.text((cx, 404), lbl, font=label_font, fill=TEXT_SECONDARY, anchor="mm")
        draw.text((cx, 444), val, font=val_font, fill=TEXT_BLACK, anchor="mm")
        draw.text((cx, 474), sub, font=sub_font, fill=TEXT_SECONDARY, anchor="mm")

    draw.line((SAFE_MARGIN, 496, CANVAS_WIDTH - SAFE_MARGIN, 496), fill=RULE_DARK, width=1)

    # Upcoming local calendar events (strictly off by default unless user enabled)
    sec_font = load_font(SERIF_BOLD_FONTS, 30)
    draw.text((SAFE_MARGIN, 534), "Upcoming", font=sec_font, fill=TEXT_BLACK, anchor="lm")

    cal_enabled = bool(cal.get("enabled", False))
    events = cal.get("events", []) if cal_enabled else []
    ev_date_font = load_font(SANS_REGULAR_FONTS, 20)
    ev_title_font = load_font(SANS_REGULAR_FONTS, 21)

    if not cal_enabled:
        draw.text((SAFE_MARGIN, 586), "Calendar disabled (privacy default)", font=ev_title_font, fill=TEXT_SECONDARY, anchor="lm")
    elif not events:
        draw.text((SAFE_MARGIN, 586), "No upcoming events in next 7 days", font=ev_title_font, fill=TEXT_SECONDARY, anchor="lm")
    else:
        row_y = 582
        for ev in events[:3]:
            date_lbl = str(ev.get("date_label") or ev.get("date") or "").upper()
            title_lbl = str(ev.get("title") or "")
            draw.text((SAFE_MARGIN, row_y), date_lbl, font=ev_date_font, fill=TEXT_SECONDARY, anchor="lm")
            fitted_title = fit_single_line(draw, title_lbl, 390, 22, 15, serif=False)
            draw.text((CANVAS_WIDTH - SAFE_MARGIN, row_y), title_lbl, font=fitted_title, fill=TEXT_BLACK, anchor="rm")
            draw.line((SAFE_MARGIN, row_y + 22, CANVAS_WIDTH - SAFE_MARGIN, row_y + 22), fill=180, width=1)
            row_y += 46

    draw.line((SAFE_MARGIN, 716, CANVAS_WIDTH - SAFE_MARGIN, 716), fill=RULE_DARK, width=1)
    overall_ok = weather.get("status") == "ok" and fx.get("status") in ("ok", "stale")
    if weather.get("status") == "unavailable" and fx.get("status") == "unavailable":
        footer_text = "OFFLINE · CACHED DATA UNAVAILABLE"
    elif overall_ok and weather.get("status") == "ok" and fx.get("status") == "ok":
        footer_text = f"LIVE · OPEN-METEO & ECB ({now.strftime('%H:%M')})"
    else:
        footer_text = f"PARTIAL / CACHED DATA ({now.strftime('%H:%M')})"

    foot_font = fit_single_line(draw, footer_text, CANVAS_WIDTH - 64, 17, 13, serif=False)
    draw.text((CANVAS_WIDTH // 2, 752), footer_text, font=foot_font, fill=TEXT_SECONDARY, anchor="mm")

    return img, {
        "theme_id": "almanac",
        "asset_id": f"almanac_A_{now.strftime('%Y%m%d_%H%M')}",
        "title": f"Daily Almanac {now.strftime('%H:%M')}",
        "attribution": "Open-Meteo & ECB",
        "layout": "A",
    }
