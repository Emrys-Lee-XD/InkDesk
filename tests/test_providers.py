"""Tests for public data providers, ECB XML parsing, Moon Phase, and offline fallback."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from inkdesk.catalog import Catalog
from inkdesk.config import DEFAULT_CONFIG, InkDeskPaths
from inkdesk.providers import build_data_snapshot, compute_moon_phase, parse_ecb_xml

SAMPLE_ECB_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref">
  <Cube>
    <Cube time='2026-12-11'>
      <Cube currency='USD' rate='1.0520'/>
      <Cube currency='CNY' rate='7.6485'/>
    </Cube>
  </Cube>
</gesmes:Envelope>
"""


def test_parse_ecb_xml() -> None:
    parsed = parse_ecb_xml(SAMPLE_ECB_XML)
    assert parsed["eur_cny"] == 7.6485
    assert parsed["quote_date"] == "2026-12-11"


def test_moon_phase_bounds() -> None:
    tz = ZoneInfo("Europe/Rome")
    moon = compute_moon_phase(datetime(2026, 12, 12, 12, 0, tzinfo=tz))
    assert 0.0 <= moon["phase_fraction"] < 1.0
    assert 0.0 <= moon["illumination_pct"] <= 100.0
    assert moon["phase_name"]


def test_offline_snapshot_uses_cache_as_stale_without_crashing(tmp_path: Path) -> None:
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    cat = Catalog(paths.db_path, root_dir=paths.root)
    cat.set_data_cache(
        "fx:ecb_eur_cny",
        {"eur_cny": 7.65, "quote_date": "2026-12-11"},
        "2026-12-11T15:00:00+01:00",
        "2026-12-11T21:00:00+01:00",
    )
    snap = build_data_snapshot(
        paths,
        cat,
        DEFAULT_CONFIG,
        now=datetime(2026, 12, 12, 10, 0, tzinfo=ZoneInfo("Europe/Rome")),
        allow_network=False,
    )
    assert snap["fx"]["status"] == "stale"
    assert snap["fx"]["eur_cny"] == 7.65
    assert snap["weather"]["status"] == "unavailable"
    assert snap["calendar"]["enabled"] is False
