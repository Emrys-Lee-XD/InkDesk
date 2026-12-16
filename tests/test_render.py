"""Tests for all 9 theme renderers, 600x800 L output, leap years, and grayscale profiles."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image

from inkdesk.config import DEFAULT_CONFIG
from inkdesk.imaging import CANVAS_HEIGHT, CANVAS_WIDTH, prepare_artwork, validate_rendered_frame
from inkdesk.models import Asset, Quote
from inkdesk.providers import compute_moon_phase
from inkdesk.render import render_theme


def _make_sample_artwork(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (900, 1200), (240, 240, 240))
    for x in range(100, 800, 12):
        for y in range(120, 1080):
            im.putpixel((x, y), (30, 30, 30))
    im.save(path, format="JPEG")


def test_all_9_themes_render_valid_600x800_grayscale(tmp_path: Path) -> None:
    tz = ZoneInfo("Europe/Rome")
    now = datetime(2026, 12, 12, 10, 25, tzinfo=tz)
    art_path = tmp_path / "sample.jpg"
    _make_sample_artwork(art_path)

    asset = Asset(
        asset_id="sample_01",
        type="artwork",
        theme_ids=["dore", "sketchbook", "curiosities", "grand_tour", "observatory"],
        title="Sample Plate",
        creator="Gustave Doré",
        collection="Public Domain Archive",
        rights_status="public_domain",
        license="Public Domain",
        review_status="approved",
        path=str(art_path),
    )
    snapshot = {
        "moon": compute_moon_phase(now),
        "weather": {"city": "Bologna", "temp_c": 8.2, "condition": "Partly cloudy", "observed_at": "10:15", "sunrise": "07:40", "sunset": "16:35", "status": "ok"},
        "aqi": {"european_aqi": 72, "band": "Poor", "status": "ok"},
        "fx": {"eur_cny": 7.452, "quote_date": "2026-12-11", "status": "ok"},
        "calendar": {"enabled": False, "events": []},
        "briefing": {
            "date": "2026-12-12",
            "edition": "morning",
            "source": "Fixture",
            "items": [{"category": "ARTS", "headline": "Verified museum highlight."}],
        },
    }

    for tid in ("dore", "sketchbook", "curiosities", "grand_tour"):
        tcfg = dict(DEFAULT_CONFIG["themes"][tid])
        img, meta = render_theme(tid, asset, now, "en_GB", (CANVAS_WIDTH, CANVAS_HEIGHT), tcfg, snapshot)
        validate_rendered_frame(img)
        assert meta["theme_id"] == tid

    # Quotes: Q1 English & Q2 Classical Chinese vertical
    q_en = Quote(
        asset_id="q1",
        theme_ids=["quotes"],
        exact_text="We are such stuff as dreams are made on.",
        creator="William Shakespeare",
        work_chapter="The Tempest",
        locator="IV.i",
        language="en",
        layout_hint="Q1",
    )
    img_q1, _ = render_theme("quotes", q_en, now, "en_GB", (600, 800), DEFAULT_CONFIG["themes"]["quotes"], snapshot)
    validate_rendered_frame(img_q1)

    q_zh = Quote(
        asset_id="q2",
        theme_ids=["quotes"],
        exact_text="後之視今，亦猶今之視昔，悲夫！",
        creator="王羲之",
        work_chapter="蘭亭集序",
        language="zh",
        layout_hint="Q2",
    )
    img_q2, meta_q2 = render_theme("quotes", q_zh, now, "en_GB", (600, 800), DEFAULT_CONFIG["themes"]["quotes"], snapshot)
    validate_rendered_frame(img_q2)
    assert "Q2" in meta_q2["layout"]

    # Observatory O2, Tempus A1 (normal + leap year), Almanac A/B, Briefing
    img_obs, _ = render_theme("observatory", None, now, "en_GB", (600, 800), DEFAULT_CONFIG["themes"]["observatory"], snapshot)
    validate_rendered_frame(img_obs)

    leap_now = datetime(2024, 12, 31, 12, 0, tzinfo=tz)
    img_tmp, meta_tmp = render_theme("tempus", None, leap_now, "en_GB", (600, 800), DEFAULT_CONFIG["themes"]["tempus"], snapshot)
    validate_rendered_frame(img_tmp)
    assert meta_tmp["total_days"] == 366
    assert meta_tmp["day_of_year"] == 366

    from inkdesk.eastern_calendar import get_calendar_day
    from inkdesk.models import DailyCalendarPage

    day_info = get_calendar_day(now.date())
    ea_page = DailyCalendarPage(
        theme_id="eastern_almanac",
        display_date=now.date().isoformat(),
        timezone="Europe/Rome",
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
    )
    img_ea_e01, meta_e01 = render_theme(
        "eastern_almanac",
        {"page": ea_page, "art_asset": asset, "quote": q_zh, "art_path": art_path},
        now,
        "zh-Hant",
        (600, 800),
        DEFAULT_CONFIG["themes"]["eastern_almanac"],
        snapshot,
    )
    validate_rendered_frame(img_ea_e01)
    assert meta_e01["layout"] == "E01"

    img_ea_e03, meta_e03 = render_theme(
        "eastern_almanac",
        None,
        now,
        "zh-Hant",
        (600, 800),
        DEFAULT_CONFIG["themes"]["eastern_almanac"],
        snapshot,
    )
    validate_rendered_frame(img_ea_e03)
    assert meta_e03["layout"] == "E03"

    img_brf, _ = render_theme("briefing", None, now, "en_GB", (600, 800), DEFAULT_CONFIG["themes"]["briefing"], snapshot)
    validate_rendered_frame(img_brf)


def test_grayscale_profiles_preserve_aspect_ratio(tmp_path: Path) -> None:
    art_path = tmp_path / "wide.jpg"
    Image.new("RGB", (1000, 500), (160, 160, 160)).save(art_path, format="JPEG")
    for profile in ("original_gray", "contrast", "dither"):
        out = prepare_artwork(art_path, 536, 600, profile=profile)
        assert out.mode == "L"
        assert out.size == (536, 268)
