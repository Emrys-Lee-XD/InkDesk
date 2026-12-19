"""Offline regression checks for the built-in quotation sources and upgrades."""

from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from inkdesk.catalog import Catalog
from inkdesk.eastern_quotes import EASTERN_QUOTES
from inkdesk.imaging import validate_rendered_frame
from inkdesk.ingest import VERIFIED_QUOTES, seed_quotes
from inkdesk.render.quotes import render_quote

DOCUMENTED_QUOTE_COUNT = 30


def test_builtin_sources_survive_seed_and_render(tmp_path: Path) -> None:
    sources = (Path(__file__).parents[1] / "docs" / "QUOTATIONS.md").read_text(encoding="utf-8")
    cat = Catalog(tmp_path / "catalog.sqlite", root_dir=tmp_path)
    expected_total = len(VERIFIED_QUOTES) + len(EASTERN_QUOTES)
    assert seed_quotes(cat) == expected_total
    rows = {q.asset_id: q for q in cat.get_approved_quotes()}
    assert len(rows) == len(VERIFIED_QUOTES)
    assert len(VERIFIED_QUOTES) >= DOCUMENTED_QUOTE_COUNT
    now = datetime(2026, 12, 12, 10, tzinfo=ZoneInfo("Europe/Rome"))
    for entry in VERIFIED_QUOTES[:DOCUMENTED_QUOTE_COUNT]:
        quote = rows[entry["asset_id"]]
        assert quote.source_url == entry["source_url"]
        url = urlsplit(quote.source_url)
        assert url.scheme == "https" and url.netloc and url.path.strip("/")
        assert f"(<{quote.source_url}>)" in sources
        assert quote.edition and quote.locator
        if quote.translation_text:
            assert quote.translation_credit and entry["translation_source_url"] in sources
        image, meta = render_quote(quote, now, {})
        validate_rendered_frame(image)
        assert meta["layout"].startswith(quote.layout_hint)


def test_reseed_updates_existing_quotation_in_place(tmp_path: Path) -> None:
    cat = Catalog(tmp_path / "catalog.sqlite", root_dir=tmp_path)
    seed_quotes(cat)
    old = cat.get_quote_by_id("quote_dante_purgatorio_07")
    assert old is not None
    old.source_url = "https://wikisource.org/"
    old.translation_credit = "Literal English gloss"
    old.translation_text = "Old text"
    cat.upsert_quote(old)
    seed_quotes(cat)
    updated = cat.get_quote_by_id(old.asset_id)
    assert updated is not None
    assert "Inferno" in updated.work_chapter and "XXXIV" in updated.locator
    assert updated.source_url != old.source_url
    assert "Longfellow" in updated.translation_credit
    assert updated.translation_text != old.translation_text
    assert len(cat.get_approved_quotes()) == len(VERIFIED_QUOTES)
