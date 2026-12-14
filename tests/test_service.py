"""Regression tests for service lock safety (ID-02) and previous-frame consistency (ID-05)."""

from __future__ import annotations

import concurrent.futures
import json
from pathlib import Path

from PIL import Image

from inkdesk.catalog import Catalog
from inkdesk.config import InkDeskPaths
from inkdesk.ingest import import_local_image
from inkdesk.service import InkDeskService


def _run_with_timeout(fn, timeout_sec: float = 3.0):
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(fn)
        return fut.result(timeout=timeout_sec)


def test_unpin_without_current_frame_does_not_deadlock(tmp_path: Path) -> None:
    # 1. Empty workspace
    paths = InkDeskPaths.from_root(tmp_path / "empty")
    svc = InkDeskService(paths)
    res = _run_with_timeout(lambda: svc.control("unpin", allow_network=False))
    assert res["pinned"] is False
    assert (paths.frames_dir / f"{res['frame_id']}.png").is_file()

    # Subsequent calls on same instance must not block
    m = _run_with_timeout(lambda: svc.get_current_manifest(allow_network=False))
    assert m["frame_id"] == res["frame_id"]
    p = _run_with_timeout(lambda: svc.control("pin", allow_network=False))
    assert p["pinned"] is True
    u = _run_with_timeout(lambda: svc.control("unpin", allow_network=False))
    assert u["pinned"] is False

    # 2. Corrupt current.json
    paths.current_manifest_path.write_text("{corrupt-json", encoding="utf-8")
    res2 = _run_with_timeout(lambda: svc.control("unpin", allow_network=False))
    assert res2["pinned"] is False
    assert (paths.frames_dir / f"{res2['frame_id']}.png").is_file()

    # 3. Manifest pointing to missing PNG
    broken = json.loads(paths.current_manifest_path.read_text(encoding="utf-8"))
    (paths.frames_dir / f"{broken['frame_id']}.png").unlink()
    res3 = _run_with_timeout(lambda: svc.control("unpin", allow_network=False))
    assert res3["pinned"] is False
    assert (paths.frames_dir / f"{res3['frame_id']}.png").is_file()


def test_previous_restores_exact_theme_and_survives_refresh(tmp_path: Path) -> None:
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    cat = Catalog(paths.db_path, root_dir=paths.root)

    src_img = tmp_path / "rome.jpg"
    Image.new("RGB", (600, 800), (180, 180, 180)).save(src_img, format="JPEG")
    import_local_image(paths, cat, src_img, theme_id="grand_tour", title="Roma Piazza", creator="User")

    svc = InkDeskService(paths)
    gt = svc.control("select_theme", theme_id="grand_tour", allow_network=False)
    assert gt["theme_id"] == "grand_tour"

    tmp = svc.control("select_theme", theme_id="tempus", allow_network=False)
    assert tmp["theme_id"] == "tempus"

    prev = svc.control("previous", allow_network=False)
    assert prev["theme_id"] == "grand_tour"
    assert prev["title"] == gt["title"]
    assert prev["attribution"] == gt["attribution"]
    assert svc.catalog.get_state("current_theme_id") == "grand_tour"

    refreshed = svc.control("refresh", allow_network=False)
    assert refreshed["theme_id"] == "grand_tour"


def test_previous_skips_deleted_history_frame(tmp_path: Path) -> None:
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    svc = InkDeskService(paths)

    f1 = svc.control("select_theme", theme_id="observatory", allow_network=False)
    f2 = svc.control("select_theme", theme_id="tempus", allow_network=False)
    f3 = svc.control("select_theme", theme_id="almanac", allow_network=False)
    assert f3["theme_id"] == "almanac"

    # Delete middle frame f2
    (paths.frames_dir / f"{f2['frame_id']}.png").unlink()

    prev = svc.control("previous", allow_network=False)
    assert prev["frame_id"] == f1["frame_id"]
    assert prev["theme_id"] == "observatory"


def test_pinned_frame_clears_night_paused_in_morning(tmp_path: Path) -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Europe/Rome")
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    svc = InkDeskService(paths)

    t_evening = datetime(2026, 12, 12, 22, 0, tzinfo=tz)
    t_night = datetime(2026, 12, 12, 23, 30, tzinfo=tz)
    t_morning = datetime(2026, 12, 13, 7, 0, tzinfo=tz)

    f_initial = svc.get_current_manifest(allow_network=False, now=t_evening)
    pinned = svc.control("pin", allow_network=False, now=t_evening)
    assert pinned["pinned"] is True
    assert pinned["night_paused"] is False

    m_night = svc.get_current_manifest(allow_network=False, now=t_night)
    assert m_night["frame_id"] == f_initial["frame_id"]
    assert m_night["night_paused"] is True
    assert m_night["pinned"] is True

    m_morning = svc.get_current_manifest(allow_network=False, now=t_morning)
    assert m_morning["frame_id"] == f_initial["frame_id"]
    assert m_morning["pinned"] is True
    assert m_morning["night_paused"] is False
    assert m_morning["next_poll_seconds"] == svc._next_poll_seconds(f_initial["theme_id"], False)
def test_night_pause_next_poll_tracks_remaining_time(tmp_path: Path) -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Europe/Rome")
    paths = InkDeskPaths.from_root(tmp_path)
    paths.ensure_dirs()
    svc = InkDeskService(paths)

    t_day = datetime(2026, 12, 12, 22, 0, tzinfo=tz)
    t_night_start = datetime(2026, 12, 12, 23, 0, tzinfo=tz)
    t_mid_night = datetime(2026, 12, 13, 2, 30, tzinfo=tz)
    t_near_end = datetime(2026, 12, 13, 5, 59, 40, tzinfo=tz)
    t_morning = datetime(2026, 12, 13, 6, 0, tzinfo=tz)

    m_day = svc.get_current_manifest(allow_network=False, now=t_day)
    expected_day_poll = 60 if m_day["theme_id"] == "almanac" else 300
    assert m_day["night_paused"] is False
    assert m_day["next_poll_seconds"] == expected_day_poll

    m_night = svc.get_current_manifest(allow_network=False, now=t_night_start)
    assert m_night["frame_id"] == m_day["frame_id"]
    assert m_night["night_paused"] is True
    assert m_night["next_poll_seconds"] == 25200

    # Mid-night poll must recompute remaining seconds rather than keeping stale 25200
    m_mid = svc.get_current_manifest(allow_network=False, now=t_mid_night)
    assert m_mid["frame_id"] == m_day["frame_id"]
    assert m_mid["night_paused"] is True
    assert m_mid["next_poll_seconds"] == 12600

    # Clamp minimum to 60s near morning end
    m_end = svc.get_current_manifest(allow_network=False, now=t_near_end)
    assert m_end["night_paused"] is True
    assert m_end["next_poll_seconds"] == 60

    # Morning resumes daytime polling
    m_morning = svc.get_current_manifest(allow_network=False, now=t_morning)
    assert m_morning["night_paused"] is False
    assert m_morning["next_poll_seconds"] == svc._next_poll_seconds(m_morning["theme_id"], False, now=t_morning)

    # Optional schedule.night_poll_seconds acts as an upper cap
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "config.json").write_text(
        json.dumps({"schedule": {"night_poll_seconds": 3600}}),
        encoding="utf-8",
    )
    m_capped = svc.get_current_manifest(allow_network=False, now=t_night_start)
    assert m_capped["night_paused"] is True
    assert m_capped["next_poll_seconds"] == 3600

    t_0530 = datetime(2026, 12, 13, 5, 30, tzinfo=tz)
    m_tail = svc.get_current_manifest(allow_network=False, now=t_0530)
    assert m_tail["night_paused"] is True
    assert m_tail["next_poll_seconds"] == 1800
