"""Calculated astronomical data and local briefing snapshot provider (zero external APIs)."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from inkdesk.catalog import Catalog
from inkdesk.config import InkDeskPaths, get_timezone


def compute_moon_phase(now: datetime) -> dict[str, Any]:
    """Compute lunar phase fraction, age (days), illumination %, and name using Meeus reference epoch."""
    utc_dt = now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)
    # Reference New Moon: 2000-01-06 18:14:00 UTC (J2000 epoch)
    ref = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
    synodic_month = 29.53058867
    days_since = (utc_dt - ref).total_seconds() / 86400.0
    cycle = (days_since % synodic_month) / synodic_month
    age_days = cycle * synodic_month
    illumination = (1.0 - math.cos(2.0 * math.pi * cycle)) / 2.0 * 100.0

    if cycle < 0.03 or cycle >= 0.97:
        name = "New Moon"
    elif cycle < 0.22:
        name = "Waxing Crescent"
    elif cycle < 0.28:
        name = "First Quarter"
    elif cycle < 0.47:
        name = "Waxing Gibbous"
    elif cycle < 0.53:
        name = "Full Moon"
    elif cycle < 0.72:
        name = "Waning Gibbous"
    elif cycle < 0.78:
        name = "Last Quarter"
    else:
        name = "Waning Crescent"

    return {
        "phase_fraction": round(cycle, 4),
        "age_days": round(age_days, 1),
        "illumination_pct": round(illumination, 1),
        "phase_name": name,
    }


def load_local_briefing(paths: InkDeskPaths, cfg: dict[str, Any], now: datetime) -> dict[str, Any] | None:
    b_cfg = cfg.get("briefing", {})
    if not b_cfg.get("enabled", True):
        return None
    raw_path = Path(b_cfg.get("source_path", "config/briefing.json"))
    target = raw_path if raw_path.is_absolute() else (paths.root / raw_path)
    if not target.is_file():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        today_str = now.strftime("%Y-%m-%d")
        if data.get("date") != today_str:
            return None
        items = [it for it in data.get("items", []) if str(it.get("headline", "")).strip()]
        if not items:
            return None
        data["items"] = items[:3]
        return data
    except Exception:
        return None


def build_data_snapshot(
    paths: InkDeskPaths,
    catalog: Catalog,
    cfg: dict[str, Any],
    now: datetime | None = None,
    allow_network: bool = True,
) -> dict[str, Any]:
    """Build snapshot for Observatory and Briefing themes (no Almanac network providers)."""
    _ = catalog, allow_network
    tz = get_timezone(cfg)
    current_now = now or datetime.now(tz)
    moon = compute_moon_phase(current_now)
    briefing_data = load_local_briefing(paths, cfg, current_now)
    return {
        "moon": moon,
        "briefing": briefing_data,
    }
