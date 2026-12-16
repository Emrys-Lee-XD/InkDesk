"""Tests for INKDESK-CR-003: config migration, curation stability, rights filtering, and E01/E03 rendering."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image

from inkdesk.catalog import Catalog
from inkdesk.config import DEFAULT_CONFIG, InkDeskPaths, THEME_IDS, migrate_config_dict, migrate_config_file
from inkdesk.eastern_quotes import seed_eastern_quotes
from inkdesk.imaging import validate_rendered_frame
from inkdesk.models import Asset, Quote
from inkdesk.service import InkDeskService


def _seed_sample_eastern_art(tmp_path: Path, cat: Catalog, asset_id: str = "ea_art_1", review_status: str = "approved", rights_status: str = "cc0") -> Path:
    img_path = tmp_path / "data" / "assets" / "original" / "eastern_almanac" / f"{asset_id}.png"
    img_path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("L", (800, 500), 235)
    for x in range(80, 720, 8):
        for y in range(60, 440):
            im.putpixel((x, y), 40 if (x + y) % 16 < 6 else 180)
    im.save(img_path, format="PNG")
    sha = hashlib.sha256(img_path.read_bytes()).hexdigest()
    cat.upsert_asset(
        Asset(
            asset_id=asset_id,
            type="artwork",
            theme_ids=["eastern_almanac"],
            title="Winter Mountains in Snow",
            creator="Guo Xi (attributed)",
            dynasty="Northern Song",
            collection="The Metropolitan Museum of Art",
            rights_status=rights_status,
            license="CC0 1.0 Public Domain",
            review_status=review_status,
            path=str(img_path.relative_to(tmp_path)),
            sha256=sha,
            width=800,
            height=500,
            tags=["winter", "landscape"],
            solar_terms=["大雪", "冬至"],
            festivals=[],
        )
    )
    return img_path


def test_config_migration_idempotent_and_explicit_wins(tmp_path: Path) -> None:
    assert "eastern_almanac" in THEME_IDS
    assert "almanac" not in THEME_IDS

    legacy = {
        "schedule": {"rotation_interval_seconds": 3600, "almanac_poll_seconds": 60},
        "themes": {"almanac": {"enabled": True, "weight": 14, "layout": "A"}},
        "calendar": {"enabled": True, "source_path": "config/calendar_events.json"},
    }
    mig1, changes1 = migrate_config_dict(legacy)
    assert "almanac" not in mig1["themes"]
    assert mig1["themes"]["eastern_almanac"]["weight"] == 14
    assert mig1["themes"]["eastern_almanac"]["enabled"] is True
    assert "almanac_poll_seconds" not in mig1["schedule"]
    assert "calendar" not in mig1
    assert changes1

    mig2, changes2 = migrate_config_dict(mig1)
    assert mig2 == mig1
    assert changes2 == []

    # Explicit eastern_almanac wins when both daily_almanac and eastern_almanac exist
    conflict = {
        "themes": {
            "daily_almanac": {"enabled": False, "weight": 3},
            "eastern_almanac": {"enabled": True, "weight": 20, "locale": "zh-Hans"},
        }
    }
    mig_c, changes_c = migrate_config_dict(conflict)
    assert "daily_almanac" not in mig_c["themes"]
    assert mig_c["themes"]["eastern_almanac"]["weight"] == 20
    assert mig_c["themes"]["eastern_almanac"]["locale"] == "zh-Hans"
    assert any("conflict" in c for c in changes_c)

    # Disk migration with backup + idempotency
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "config.json").write_text(json.dumps(legacy), encoding="utf-8")
    paths = InkDeskPaths.from_root(tmp_path)
    r1 = migrate_config_file(paths)
    assert r1["changed"] is True
    assert Path(r1["backup_path"]).is_file()
    r2 = migrate_config_file(paths)
    assert r2["changed"] is False


def test_same_day_immutability_restart_and_audit_revision(tmp_path: Path) -> None:
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    cat = Catalog(paths.db_path, root_dir=paths.root)
    seed_eastern_quotes(cat)
    _seed_sample_eastern_art(tmp_path, cat, asset_id="ea_art_1")

    tz = ZoneInfo("Europe/Rome")
    t1 = datetime(2026, 12, 16, 8, 15, tzinfo=tz)
    t2 = datetime(2026, 12, 16, 14, 30, tzinfo=tz)

    svc = InkDeskService(paths)
    m1 = svc.control("select_theme", theme_id="eastern_almanac", allow_network=False, now=t1)
    assert m1["theme_id"] == "eastern_almanac"
    assert m1["next_poll_seconds"] == 300  # no minute tick!
    png1 = (paths.frames_dir / f"{m1['frame_id']}.png").read_bytes()
    validate_rendered_frame(Image.open(paths.frames_dir / f"{m1['frame_id']}.png"))

    # Add a second artwork + switch away + restart service + return same day
    _seed_sample_eastern_art(tmp_path, cat, asset_id="ea_art_2")
    svc.control("select_theme", theme_id="tempus", allow_network=False, now=t1)
    svc2 = InkDeskService(paths)
    m2 = svc2.control("select_theme", theme_id="eastern_almanac", allow_network=False, now=t2)
    assert m2["frame_id"] == m1["frame_id"]
    assert m2["sha256"] == m1["sha256"]
    assert (paths.frames_dir / f"{m2['frame_id']}.png").read_bytes() == png1

    # Explicit revision increments content_revision and records audit note
    rev = svc2.revise_eastern_almanac(t2.date(), art_override="ea_art_2", revision_note="swap winter painting")
    assert rev["content_revision"] == 2
    assert rev["art_asset_id"] == "ea_art_2"
    assert rev["revision_note"] == "swap winter painting"


def test_rights_filter_and_e03_degraded_fallback(tmp_path: Path) -> None:
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    cat = Catalog(paths.db_path, root_dir=paths.root)

    # Pending artwork + unverified quote without citation must NOT be selected
    _seed_sample_eastern_art(tmp_path, cat, asset_id="ea_pending", review_status="pending", rights_status="public_domain")
    _seed_sample_eastern_art(tmp_path, cat, asset_id="ea_unknown", review_status="approved", rights_status="unknown")
    cat.upsert_quote(
        Quote(
            asset_id="ea_q_bad",
            theme_ids=["eastern_almanac"],
            exact_text="無出處測試句",
            creator="",
            work_chapter="",
            rights_status="public_domain",
            review_status="approved",
        )
    )

    tz = ZoneInfo("Europe/Rome")
    t = datetime(2026, 12, 16, 10, 0, tzinfo=tz)
    svc = InkDeskService(paths)
    # Degraded E03 with neither art nor valid quote does not crash or fabricate
    m_empty = svc.control("select_theme", theme_id="eastern_almanac", allow_network=False, now=t)
    page = cat.get_latest_daily_page("eastern_almanac", "2026-12-16")
    assert page is not None
    assert page.degraded_mode is True
    assert page.layout_id == "E03"
    assert page.art_asset_id is None
    assert page.quote_id is None
    validate_rendered_frame(Image.open(paths.frames_dir / f"{m_empty['frame_id']}.png"))

    # Add valid quote -> E03 still works with quote and no artwork
    seed_eastern_quotes(cat)
    rev = svc.revise_eastern_almanac(t.date(), revision_note="add verified quotes")
    assert rev["layout_id"] == "E03"
    assert rev["quote_id"] is not None
