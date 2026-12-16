"""Daily curation and deterministic same-day selection for The Eastern Almanac (CR-003)."""

from __future__ import annotations

import hashlib
import logging
import random
from datetime import date, datetime, timezone
from typing import Any

from inkdesk.catalog import Catalog
from inkdesk.eastern_calendar import CalendarDayInfo, get_calendar_day
from inkdesk.models import Asset, DailyCalendarPage, Quote

LOGGER = logging.getLogger(__name__)


def _score_candidate(
    tags: list[str],
    solar_terms: list[str],
    festivals: list[str],
    day_info: CalendarDayInfo,
) -> int:
    score = 5
    for f in day_info.festivals:
        if f in festivals:
            score += 100
    if day_info.solar_term_today and day_info.solar_term_today in solar_terms:
        score += 60
    if day_info.current_solar_term and day_info.current_solar_term in solar_terms:
        score += 35
    if day_info.season_id in tags:
        score += 20
    if "general" in tags:
        score += 5
    return score


def _pick_weighted_deterministic(
    candidates: list[Any],
    day_info: CalendarDayInfo,
    seed_key: str,
) -> Any | None:
    if not candidates:
        return None
    scored = [
        (
            _score_candidate(c.tags, c.solar_terms, c.festivals, day_info),
            c.asset_id,
            c,
        )
        for c in candidates
    ]
    max_score = max(item[0] for item in scored)
    # Keep top tier (within 15 points of best match) for seasonal relevance while retaining variety
    top_tier = [item[2] for item in scored if item[0] >= max_score - 15]
    top_tier.sort(key=lambda item: item.asset_id)
    digest = hashlib.sha256(seed_key.encode("utf-8")).hexdigest()
    rng = random.Random(int(digest[:16], 16))
    return rng.choice(top_tier)


def curate_eastern_almanac_page(
    catalog: Catalog,
    cfg: dict[str, Any],
    display_date: date,
    tz_name: str,
    *,
    force_revision: bool = False,
    art_override: str | None = None,
    quote_override: str | None = None,
    revision_note: str = "",
) -> tuple[DailyCalendarPage, Asset | None, Quote | None]:
    """Return stable DailyCalendarPage for display_date, creating or revising atomically."""
    theme_cfg = cfg.get("themes", {}).get("eastern_almanac", {})
    existing = catalog.get_latest_daily_page("eastern_almanac", display_date.isoformat())

    if existing is not None and not force_revision:
        art = catalog.get_asset_by_id(existing.art_asset_id) if existing.art_asset_id else None
        if art is not None and (art.review_status != "approved" or not catalog.resolve_asset_path(art.path).is_file()):
            art = None
        quote = catalog.get_quote_by_id(existing.quote_id) if existing.quote_id else None
        if quote is not None and quote.review_status != "approved":
            quote = None
        return existing, art, quote

    day_info = get_calendar_day(display_date)
    rev = (existing.content_revision + 1) if (existing is not None and force_revision) else 1
    art_days = int(theme_cfg.get("artwork_repeat_days", 30))
    quote_days = int(theme_cfg.get("quote_repeat_days", 60))
    recent_arts, recent_quotes = catalog.get_recent_daily_selections(
        "eastern_almanac",
        display_date.isoformat(),
        art_days=art_days,
        quote_days=quote_days,
    )

    approved_arts = catalog.get_approved_assets("eastern_almanac")
    approved_quotes = catalog.get_approved_quotes_for_theme("eastern_almanac")

    chosen_art: Asset | None = None
    if art_override:
        cand = catalog.get_asset_by_id(art_override)
        if cand and cand.review_status == "approved" and catalog.resolve_asset_path(cand.path).is_file():
            chosen_art = cand
        else:
            raise ValueError(f"Approved eastern_almanac artwork not found for override: {art_override}")
    else:
        art_pool = [a for a in approved_arts if a.asset_id not in recent_arts]
        if not art_pool and approved_arts:
            LOGGER.warning(
                "Eastern almanac artwork pool (%d) smaller than repeat window (%d days); relaxing dedup",
                len(approved_arts),
                art_days,
            )
            art_pool = approved_arts
        chosen_art = _pick_weighted_deterministic(
            art_pool,
            day_info,
            f"eastern_almanac:art:{display_date.isoformat()}:r{rev}",
        )

    chosen_quote: Quote | None = None
    if quote_override:
        cand_q = catalog.get_quote_by_id(quote_override)
        if cand_q and cand_q.review_status == "approved":
            chosen_quote = cand_q
        else:
            raise ValueError(f"Approved quote not found for override: {quote_override}")
    else:
        quote_pool = [q for q in approved_quotes if q.asset_id not in recent_quotes]
        if not quote_pool and approved_quotes:
            LOGGER.warning(
                "Eastern almanac quote pool (%d) smaller than repeat window (%d days); relaxing dedup",
                len(approved_quotes),
                quote_days,
            )
            quote_pool = approved_quotes
        chosen_quote = _pick_weighted_deterministic(
            quote_pool,
            day_info,
            f"eastern_almanac:quote:{display_date.isoformat()}:r{rev}",
        )

    degraded = chosen_art is None
    if degraded:
        LOGGER.warning("No approved artwork available for eastern_almanac on %s; using E03 degraded layout", display_date)
    if chosen_quote is None:
        LOGGER.warning("No approved quote available for eastern_almanac on %s", display_date)

    page = DailyCalendarPage(
        theme_id="eastern_almanac",
        display_date=display_date.isoformat(),
        timezone=tz_name,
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
        art_asset_id=chosen_art.asset_id if chosen_art else None,
        quote_id=chosen_quote.asset_id if chosen_quote else None,
        layout_id="E03" if degraded else "E01",
        content_revision=rev,
        calendar_data_version=day_info.calendar_data_version,
        degraded_mode=degraded,
        revision_note=revision_note,
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    catalog.save_daily_page(page)
    return page, chosen_art, chosen_quote
