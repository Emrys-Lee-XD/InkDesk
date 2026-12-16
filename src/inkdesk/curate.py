"""Weighted shuffle-bag curator, daily quote lock, and night-pause scheduler."""

from __future__ import annotations

import math
import random
from datetime import datetime, time as dt_time, timedelta, timezone
from typing import Any

from inkdesk.catalog import Catalog
from inkdesk.config import ART_THEME_IDS, InkDeskPaths, THEME_IDS


def _parse_hhmm(raw: str) -> dt_time:
    parts = raw.strip().split(":")
    return dt_time(hour=int(parts[0]), minute=int(parts[1]))


def is_night_paused(now: datetime, cfg: dict[str, Any]) -> bool:
    """Return True if local time falls inside [night_pause_start, night_pause_end)."""
    sched = cfg.get("schedule", {})
    start_s = sched.get("night_pause_start")
    end_s = sched.get("night_pause_end")
    if not start_s or not end_s:
        return False
    start_t = _parse_hhmm(start_s)
    end_t = _parse_hhmm(end_s)
    cur_t = now.time().replace(tzinfo=None)
    if start_t == end_t:
        return False
    if start_t < end_t:
        return start_t <= cur_t < end_t
    return cur_t >= start_t or cur_t < end_t


def seconds_until_night_pause_end(now: datetime, cfg: dict[str, Any]) -> int | None:
    """Return real elapsed seconds until night_pause_end when currently in night pause, else None."""
    if not is_night_paused(now, cfg):
        return None
    sched = cfg.get("schedule", {})
    end_s = sched.get("night_pause_end")
    if not end_s:
        return None
    end_t = _parse_hhmm(end_s)
    cur_t = now.time().replace(tzinfo=None)
    end_date = now.date() if cur_t < end_t else (now.date() + timedelta(days=1))
    end_dt = datetime(
        end_date.year,
        end_date.month,
        end_date.day,
        end_t.hour,
        end_t.minute,
        tzinfo=now.tzinfo,
    )
    if now.tzinfo is not None:
        delta = (end_dt.astimezone(timezone.utc) - now.astimezone(timezone.utc)).total_seconds()
    else:
        delta = (end_dt - now).total_seconds()
    return max(1, int(math.ceil(delta)))


def get_eligible_themes(
    catalog: Catalog,
    cfg: dict[str, Any],
    snapshot: dict[str, Any],
) -> list[str]:
    """Return list of theme_ids that are enabled and have valid content."""
    themes_cfg = cfg.get("themes", {})
    eligible: list[str] = []

    for tid in THEME_IDS:
        tcfg = themes_cfg.get(tid, {})
        if not tcfg.get("enabled", False):
            continue
        if tid in ART_THEME_IDS:
            if len(catalog.get_approved_assets(tid)) > 0:
                eligible.append(tid)
        elif tid == "quotes":
            if len(catalog.get_approved_quotes()) > 0:
                eligible.append(tid)
        elif tid == "briefing":
            briefing = snapshot.get("briefing")
            if briefing and briefing.get("items"):
                eligible.append(tid)
        else:
            # observatory (O2 moon phase), tempus, and eastern_almanac are always renderable
            eligible.append(tid)
    return eligible


def _scheduled_theme_for_hour(now: datetime, eligible: list[str]) -> str | None:
    """Optional time-of-day schedule per Section 06."""
    h = now.hour
    if h == 6 and "briefing" in eligible:
        return "briefing"
    if h == 7 and "eastern_almanac" in eligible:
        return "eastern_almanac"
    if h == 21 and "briefing" in eligible:
        return "briefing"
    if h == 22 and "quotes" in eligible:
        return "quotes"
    return None


def choose_next_theme(
    catalog: Catalog,
    cfg: dict[str, Any],
    now: datetime,
    snapshot: dict[str, Any],
    rng: random.Random | None = None,
) -> str:
    """Select the next eligible theme using random weighted shuffle bag, sequential, or scheduled mode."""
    eligible = get_eligible_themes(catalog, cfg, snapshot)
    if not eligible:
        return "eastern_almanac"

    sched = cfg.get("schedule", {})
    mode = str(sched.get("mode", "random")).lower()
    last_theme = catalog.get_state("current_theme_id")
    rand = rng or random.Random()

    if mode == "scheduled":
        preferred = _scheduled_theme_for_hour(now, eligible)
        if preferred:
            return preferred

    if mode == "sequential":
        idx = int(catalog.get_state("sequential_index", 0))
        chosen = eligible[idx % len(eligible)]
        catalog.set_state("sequential_index", (idx + 1) % len(eligible))
        return chosen

    # Default: weighted shuffle bag preventing consecutive duplicate theme
    themes_cfg = cfg.get("themes", {})
    bag: list[str] = [t for t in catalog.get_state("shuffle_bag", []) if t in eligible]
    if not bag:
        for tid in eligible:
            weight = max(1, int(themes_cfg.get(tid, {}).get("weight", 1)))
            # Compress into modest bag counts while preserving ratios
            copies = max(1, round(weight / 4))
            bag.extend([tid] * copies)
        rand.shuffle(bag)

    chosen = None
    if len(eligible) > 1 and last_theme in bag:
        for idx, candidate in enumerate(bag):
            if candidate != last_theme:
                chosen = bag.pop(idx)
                break
    if chosen is None:
        chosen = bag.pop(0) if bag else eligible[0]

    catalog.set_state("shuffle_bag", bag)
    return chosen


def select_asset_for_theme(
    catalog: Catalog,
    theme_id: str,
    now: datetime,
    rng: random.Random | None = None,
) -> tuple[Any, bool]:
    """Pick an approved asset/quote for theme_id with per-theme dedup.

    Returns (asset_or_quote_or_None, cycle_reset).
    """
    rand = rng or random.Random()

    if theme_id == "quotes":
        quotes = catalog.get_approved_quotes()
        if not quotes:
            return None, False
        today_str = now.strftime("%Y-%m-%d")
        locked_date = catalog.get_state("daily_quote_date")
        locked_id = catalog.get_state("daily_quote_id")
        if locked_date == today_str and locked_id:
            existing = catalog.get_quote_by_id(locked_id)
            if existing and existing.review_status == "approved":
                return existing, False

        recent = set(catalog.get_recent_asset_ids("quotes"))
        candidates = [q for q in quotes if q.asset_id not in recent]
        cycle_reset = False
        if not candidates:
            candidates = list(quotes)
            cycle_reset = True
        chosen = rand.choice(candidates)
        catalog.set_state("daily_quote_date", today_str)
        catalog.set_state("daily_quote_id", chosen.asset_id)
        return chosen, cycle_reset

    if theme_id in ART_THEME_IDS or theme_id == "observatory":
        assets = catalog.get_approved_assets(theme_id)
        if not assets:
            return None, False
        if theme_id == "observatory":
            # Alternate O1 star chart vs O2 Moon Phase
            last_obs = catalog.get_state("last_obs_variant", "O1")
            if last_obs == "O1":
                catalog.set_state("last_obs_variant", "O2")
                return None, False
            catalog.set_state("last_obs_variant", "O1")

        recent = catalog.get_recent_asset_ids(theme_id)
        last_shown = recent[0] if recent else None
        recent_set = set(recent)
        candidates = [a for a in assets if a.asset_id not in recent_set]
        cycle_reset = False
        if not candidates:
            candidates = [a for a in assets if a.asset_id != last_shown] or list(assets)
            cycle_reset = True
        chosen = rand.choice(candidates)
        return chosen, cycle_reset

    return None, False
