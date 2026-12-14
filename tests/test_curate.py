"""Tests for weighted shuffle-bag rotation, daily quote stability, night pause, and DST."""

from __future__ import annotations

import random
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image

from inkdesk.catalog import Catalog
from inkdesk.config import DEFAULT_CONFIG
from inkdesk.curate import (
    choose_next_theme,
    is_night_paused,
    seconds_until_night_pause_end,
    select_asset_for_theme,
)
from inkdesk.models import Asset, Quote


def _setup_populated_catalog(tmp_path: Path) -> Catalog:
    cat = Catalog(tmp_path / "data" / "catalog.sqlite", root_dir=tmp_path)
    for tid in ("dore", "sketchbook", "curiosities", "grand_tour"):
        for idx in range(3):
            rel = f"data/{tid}_{idx}.png"
            full = tmp_path / rel
            full.parent.mkdir(parents=True, exist_ok=True)
            Image.new("L", (400, 500), 120 + idx * 20).save(full, format="PNG")
            cat.upsert_asset(
                Asset(
                    asset_id=f"{tid}_{idx}",
                    type="artwork",
                    theme_ids=[tid],
                    title=f"{tid} {idx}",
                    creator="Artist",
                    rights_status="public_domain",
                    review_status="approved",
                    path=rel,
                    sha256=f"sha_{tid}_{idx}",
                )
            )
    for idx in range(5):
        cat.upsert_quote(
            Quote(
                asset_id=f"q_{idx}",
                theme_ids=["quotes"],
                exact_text=f"Quote line {idx}",
                creator="Author",
                work_chapter="Book",
                rights_status="public_domain",
                review_status="approved",
            )
        )
    return cat


def test_random_rotation_30_steps_no_consecutive_repeat(tmp_path: Path) -> None:
    cat = _setup_populated_catalog(tmp_path)
    tz = ZoneInfo("Europe/Rome")
    now = datetime(2026, 12, 12, 10, 0, tzinfo=tz)
    rng = random.Random(42)
    snapshot = {"briefing": None}

    themes_seen: list[str] = []
    for _ in range(30):
        tid = choose_next_theme(cat, DEFAULT_CONFIG, now, snapshot, rng=rng)
        if themes_seen:
            assert tid != themes_seen[-1], "Should not pick same theme twice consecutively"
        cat.set_state("current_theme_id", tid)
        themes_seen.append(tid)

    # Verify per-theme asset deduplication across full pool and clean reset
    seen_dore: list[str] = []
    for i in range(6):
        asset, reset = select_asset_for_theme(cat, "dore", now, rng=rng)
        assert asset is not None
        cat.record_history("dore", asset.asset_id, f"f_{i}", now.isoformat(), cycle_reset=reset)
        seen_dore.append(asset.asset_id)
    assert len(set(seen_dore[:3])) == 3


def test_daily_quote_locked_per_local_date(tmp_path: Path) -> None:
    cat = _setup_populated_catalog(tmp_path)
    tz = ZoneInfo("Europe/Rome")
    day1_morning = datetime(2026, 12, 12, 8, 0, tzinfo=tz)
    day1_evening = datetime(2026, 12, 12, 21, 0, tzinfo=tz)
    day2 = datetime(2026, 12, 13, 8, 0, tzinfo=tz)

    q1, _ = select_asset_for_theme(cat, "quotes", day1_morning, rng=random.Random(1))
    q1_again, _ = select_asset_for_theme(cat, "quotes", day1_evening, rng=random.Random(999))
    assert q1.asset_id == q1_again.asset_id

    q2, _ = select_asset_for_theme(cat, "quotes", day2, rng=random.Random(2))
    assert q2 is not None


def test_night_pause_and_dst_boundaries() -> None:
    tz = ZoneInfo("Europe/Rome")
    assert is_night_paused(datetime(2026, 12, 12, 23, 0, tzinfo=tz), DEFAULT_CONFIG)
    assert is_night_paused(datetime(2026, 12, 13, 2, 30, tzinfo=tz), DEFAULT_CONFIG)
    assert not is_night_paused(datetime(2026, 12, 13, 6, 0, tzinfo=tz), DEFAULT_CONFIG)
    assert not is_night_paused(datetime(2026, 12, 12, 22, 59, tzinfo=tz), DEFAULT_CONFIG)
    # Europe/Rome spring-forward & fall-back
    assert not is_night_paused(datetime(2026, 3, 29, 7, 0, tzinfo=tz), DEFAULT_CONFIG)
    assert is_night_paused(datetime(2026, 10, 25, 2, 30, fold=1, tzinfo=tz), DEFAULT_CONFIG)
def test_seconds_until_night_pause_end_and_dst() -> None:
    tz = ZoneInfo("Europe/Rome")
    assert seconds_until_night_pause_end(datetime(2026, 12, 12, 22, 59, tzinfo=tz), DEFAULT_CONFIG) is None
    assert seconds_until_night_pause_end(datetime(2026, 12, 13, 6, 0, tzinfo=tz), DEFAULT_CONFIG) is None
    assert seconds_until_night_pause_end(datetime(2026, 12, 12, 23, 0, tzinfo=tz), DEFAULT_CONFIG) == 25200
    assert seconds_until_night_pause_end(datetime(2026, 12, 13, 2, 30, tzinfo=tz), DEFAULT_CONFIG) == 12600
    assert seconds_until_night_pause_end(datetime(2026, 12, 13, 5, 59, 30, tzinfo=tz), DEFAULT_CONFIG) == 30
    # Europe/Rome spring-forward (clocks jump 02:00 -> 03:00 on 2026-03-29): 01:00 to 06:00 is 4 real hours
    assert seconds_until_night_pause_end(datetime(2026, 3, 29, 1, 0, tzinfo=tz), DEFAULT_CONFIG) == 14400
    # Europe/Rome fall-back (clocks repeat 02:00-03:00 on 2026-10-25): 23:00 to 06:00 is 8 real hours
    assert seconds_until_night_pause_end(datetime(2026, 10, 24, 23, 0, tzinfo=tz), DEFAULT_CONFIG) == 28800
