"""Tests for Moon Phase, local briefing, and removal of Almanac network providers."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from inkdesk.catalog import Catalog
from inkdesk.config import DEFAULT_CONFIG, InkDeskPaths
from inkdesk.providers import build_data_snapshot, compute_moon_phase


def test_moon_phase_bounds() -> None:
    tz = ZoneInfo("Europe/Rome")
    moon = compute_moon_phase(datetime(2026, 12, 12, 12, 0, tzinfo=tz))
    assert 0.0 <= moon["phase_fraction"] < 1.0
    assert 0.0 <= moon["illumination_pct"] <= 100.0
    assert moon["phase_name"]


def test_build_data_snapshot_excludes_legacy_almanac_providers(tmp_path: Path) -> None:
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    cat = Catalog(paths.db_path, root_dir=paths.root)
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "briefing.json").write_text(
        json.dumps(
            {
                "date": "2026-12-16",
                "edition": "morning",
                "source": "Local",
                "items": [{"category": "NOTE", "headline": "Offline test"}],
            }
        ),
        encoding="utf-8",
    )

    snap = build_data_snapshot(
        paths,
        cat,
        DEFAULT_CONFIG,
        now=datetime(2026, 12, 16, 10, 0, tzinfo=ZoneInfo("Europe/Rome")),
        allow_network=False,
    )
    assert set(snap.keys()) == {"moon", "briefing"}
    assert snap["briefing"]["items"][0]["headline"] == "Offline test"
