"""Tests for SQLite catalog rights filtering, deduplication, and state persistence."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from inkdesk.catalog import Catalog
from inkdesk.models import Asset, Quote


def _make_dummy_png(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("L", (400, 500), 180).save(path, format="PNG")


def test_only_approved_and_verified_rights_enter_rotation(tmp_path: Path) -> None:
    cat = Catalog(tmp_path / "data" / "catalog.sqlite", root_dir=tmp_path)
    p_ok = tmp_path / "data" / "ok.png"
    p_pending = tmp_path / "data" / "pending.png"
    p_nc = tmp_path / "data" / "nc.png"
    for p in (p_ok, p_pending, p_nc):
        _make_dummy_png(p)

    cat.upsert_asset(
        Asset(
            asset_id="a_ok",
            type="artwork",
            theme_ids=["dore"],
            title="Approved Engraving",
            creator="Gustave Doré",
            rights_status="public_domain",
            review_status="approved",
            path="data/ok.png",
            sha256="sha_ok",
        )
    )
    cat.upsert_asset(
        Asset(
            asset_id="a_pending",
            type="artwork",
            theme_ids=["dore"],
            title="Pending Work",
            creator="Unknown",
            rights_status="public_domain",
            review_status="pending",
            path="data/pending.png",
            sha256="sha_pending",
        )
    )
    cat.upsert_asset(
        Asset(
            asset_id="a_nc",
            type="artwork",
            theme_ids=["dore"],
            title="NonCommercial Work",
            creator="Modern",
            rights_status="cc_by_nc",
            review_status="approved",
            path="data/nc.png",
            sha256="sha_nc",
        )
    )
    cat.upsert_asset(
        Asset(
            asset_id="a_missing",
            type="artwork",
            theme_ids=["dore"],
            title="Missing File",
            creator="Doré",
            rights_status="cc0",
            review_status="approved",
            path="data/does_not_exist.png",
            sha256="sha_missing",
        )
    )

    approved = cat.get_approved_assets("dore")
    assert [a.asset_id for a in approved] == ["a_ok"]
    assert cat.has_asset_sha256("sha_ok")
    assert not cat.has_asset_sha256("nope")


def test_quote_rights_filter_and_history_reset(tmp_path: Path) -> None:
    cat = Catalog(tmp_path / "data" / "catalog.sqlite", root_dir=tmp_path)
    cat.upsert_quote(
        Quote(
            asset_id="q_ok",
            theme_ids=["quotes"],
            exact_text="What's past is prologue.",
            creator="William Shakespeare",
            work_chapter="The Tempest",
            rights_status="public_domain",
            review_status="approved",
        )
    )
    cat.upsert_quote(
        Quote(
            asset_id="q_rejected",
            theme_ids=["quotes"],
            exact_text="Unverified modern line.",
            creator="Modern Author",
            work_chapter="Unknown",
            rights_status="unknown",
            review_status="rejected",
        )
    )

    assert [q.asset_id for q in cat.get_approved_quotes()] == ["q_ok"]

    cat.record_history("dore", "a1", "f1", "2026-12-12T10:00:00", cycle_reset=False)
    cat.record_history("dore", "a2", "f2", "2026-12-12T11:00:00", cycle_reset=False)
    assert cat.get_recent_asset_ids("dore") == ["a2", "a1"]

    cat.record_history("dore", "a3", "f3", "2026-12-12T12:00:00", cycle_reset=True)
    assert cat.get_recent_asset_ids("dore") == ["a3"]
