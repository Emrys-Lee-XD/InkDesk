"""Public data providers (Open-Meteo, European AQI, ECB EUR/CNY, Moon Phase, Local Calendar/Briefing)."""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import requests

from inkdesk.catalog import Catalog
from inkdesk.config import InkDeskPaths, get_timezone

USER_AGENT = "InkDesk/0.1 (Personal E-Ink Gallery; local LAN)"
REQUEST_TIMEOUT = 8

WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    80: "Rain showers",
    81: "Moderate showers",
    82: "Violent showers",
    95: "Thunderstorm",
}


def compute_moon_phase(now: datetime) -> dict[str, Any]:
    """Compute lunar phase fraction [0, 1), illumination %, and phase name via synodic epoch."""
    # Known New Moon epoch: 2000-01-06 18:14 UTC; synodic month = 29.530588853 days
    epoch_utc = datetime(2000, 1, 6, 18, 14, tzinfo=now.tzinfo)
    if now.tzinfo is not None:
        from datetime import timezone
        epoch_utc = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
        dt_utc = now.astimezone(timezone.utc)
    else:
        dt_utc = now

    synodic_days = 29.530588853
    days_since = (dt_utc - epoch_utc).total_seconds() / 86400.0
    phase = (days_since / synodic_days) % 1.0
    illumination = 0.5 * (1.0 - math.cos(2.0 * math.pi * phase)) * 100.0

    if phase < 0.03 or phase >= 0.97:
        name = "New Moon"
    elif phase < 0.22:
        name = "Waxing Crescent"
    elif phase < 0.28:
        name = "First Quarter"
    elif phase < 0.47:
        name = "Waxing Gibbous"
    elif phase < 0.53:
        name = "Full Moon"
    elif phase < 0.72:
        name = "Waning Gibbous"
    elif phase < 0.78:
        name = "Last Quarter"
    else:
        name = "Waning Crescent"

    return {
        "phase_fraction": round(phase, 4),
        "illumination_pct": round(illumination, 1),
        "phase_name": name,
        "status": "ok",
    }


def _aqi_band(aqi: float | None) -> str:
    if aqi is None:
        return "EU scale"
    if aqi <= 20:
        return "Good"
    if aqi <= 40:
        return "Fair"
    if aqi <= 60:
        return "Moderate"
    if aqi <= 80:
        return "Poor"
    if aqi <= 100:
        return "Very poor"
    return "Extremely poor"


def _cached_fetch(
    catalog: Catalog,
    cache_key: str,
    now: datetime,
    ttl_seconds: int,
    fetcher: Any,
) -> dict[str, Any]:
    cached = catalog.get_data_cache(cache_key)
    if cached:
        try:
            expires_dt = datetime.fromisoformat(cached["expires_at"])
            if now < expires_dt:
                payload = dict(cached["payload"])
                payload["status"] = "ok"
                return payload
        except ValueError:
            pass

    try:
        fresh = fetcher()
        fetched_at = now.isoformat(timespec="seconds")
        expires_at = (now + timedelta(seconds=ttl_seconds)).isoformat(timespec="seconds")
        fresh["fetched_at"] = fetched_at
        fresh["expires_at"] = expires_at
        fresh["status"] = "ok"
        catalog.set_data_cache(cache_key, fresh, fetched_at, expires_at)
        return fresh
    except Exception:
        if cached:
            payload = dict(cached["payload"])
            payload["status"] = "stale"
            return payload
        return {"status": "unavailable"}


def fetch_weather(catalog: Catalog, cfg: dict[str, Any], now: datetime) -> dict[str, Any]:
    city = cfg.get("city", {})
    city_name = city.get("name", "Bologna")
    lat = float(city.get("lat", 44.4949))
    lon = float(city.get("lon", 11.3426))
    tz = cfg.get("timezone", "Europe/Rome")

    def _get() -> dict[str, Any]:
        resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,weather_code",
                "daily": "sunrise,sunset",
                "timezone": tz,
                "forecast_days": 1,
            },
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        cur = data.get("current", {})
        daily = data.get("daily", {})
        code = cur.get("weather_code")
        sunrise_raw = (daily.get("sunrise") or [""])[0]
        sunset_raw = (daily.get("sunset") or [""])[0]
        obs_raw = cur.get("time", "")
        return {
            "city": city_name,
            "temp_c": cur.get("temperature_2m"),
            "weather_code": code,
            "condition": WMO_CODES.get(code, "Clear"),
            "observed_at": obs_raw[-5:] if len(obs_raw) >= 5 else obs_raw,
            "sunrise": sunrise_raw[-5:] if len(sunrise_raw) >= 5 else "",
            "sunset": sunset_raw[-5:] if len(sunset_raw) >= 5 else "",
            "source": "Open-Meteo",
        }

    res = _cached_fetch(catalog, f"weather:{city_name}", now, ttl_seconds=2700, fetcher=_get)
    if res.get("status") == "unavailable":
        res["city"] = city_name
    return res


def fetch_aqi(catalog: Catalog, cfg: dict[str, Any], now: datetime) -> dict[str, Any]:
    city = cfg.get("city", {})
    city_name = city.get("name", "Bologna")
    lat = float(city.get("lat", 44.4949))
    lon = float(city.get("lon", 11.3426))
    tz = cfg.get("timezone", "Europe/Rome")

    def _get() -> dict[str, Any]:
        resp = requests.get(
            "https://air-quality-api.open-meteo.com/v1/air-quality",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "european_aqi",
                "timezone": tz,
            },
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        cur = data.get("current", {})
        val = cur.get("european_aqi")
        return {
            "european_aqi": val,
            "band": _aqi_band(val),
            "observed_at": cur.get("time", ""),
            "source": "Open-Meteo European AQI",
        }

    return _cached_fetch(catalog, f"aqi:{city_name}", now, ttl_seconds=3600, fetcher=_get)


def parse_ecb_xml(xml_bytes: bytes) -> dict[str, Any]:
    """Parse ECB eurofxref-daily.xml and extract EUR/CNY + official quote date."""
    root = ET.fromstring(xml_bytes)
    quote_date = ""
    eur_cny = None
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "Cube":
            if "time" in elem.attrib and not quote_date:
                quote_date = elem.attrib["time"]
            if elem.attrib.get("currency") == "CNY" and "rate" in elem.attrib:
                eur_cny = float(elem.attrib["rate"])
    if eur_cny is None or not quote_date:
        raise ValueError("CNY rate or quote date missing in ECB XML")
    return {"eur_cny": eur_cny, "quote_date": quote_date, "source": "ECB"}


def fetch_ecb_fx(catalog: Catalog, now: datetime) -> dict[str, Any]:
    def _get() -> dict[str, Any]:
        resp = requests.get(
            "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml",
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        return parse_ecb_xml(resp.content)

    return _cached_fetch(catalog, "fx:ecb_eur_cny", now, ttl_seconds=21600, fetcher=_get)


def load_local_calendar(paths: InkDeskPaths, cfg: dict[str, Any], now: datetime) -> dict[str, Any]:
    cal_cfg = cfg.get("calendar", {})
    if not cal_cfg.get("enabled", False):
        return {"enabled": False, "events": []}

    raw_path = Path(cal_cfg.get("source_path", "config/calendar_events.json"))
    target = raw_path if raw_path.is_absolute() else (paths.root / raw_path)
    if not target.is_file():
        return {"enabled": True, "events": []}

    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        today_str = now.strftime("%Y-%m-%d")
        horizon_str = (now + timedelta(days=7)).strftime("%Y-%m-%d")
        upcoming = []
        for ev in data.get("events", []):
            ev_date = str(ev.get("date", ""))
            if today_str <= ev_date <= horizon_str:
                try:
                    dt = datetime.strptime(ev_date, "%Y-%m-%d")
                    label = dt.strftime("%d %b").upper()
                except ValueError:
                    label = ev_date
                upcoming.append({"date": ev_date, "date_label": label, "title": str(ev.get("title", ""))})
        upcoming.sort(key=lambda item: item["date"])
        return {"enabled": True, "events": upcoming[:3]}
    except Exception:
        return {"enabled": True, "events": []}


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
    """Build full typed snapshot for Observatory, Almanac, and Briefing themes."""
    tz = get_timezone(cfg)
    current_now = now or datetime.now(tz)
    moon = compute_moon_phase(current_now)
    calendar_data = load_local_calendar(paths, cfg, current_now)
    briefing_data = load_local_briefing(paths, cfg, current_now)

    if allow_network:
        weather = fetch_weather(catalog, cfg, current_now)
        aqi = fetch_aqi(catalog, cfg, current_now)
        fx = fetch_ecb_fx(catalog, current_now)
    else:
        w_cached = catalog.get_data_cache(f"weather:{cfg.get('city', {}).get('name', 'Bologna')}")
        a_cached = catalog.get_data_cache(f"aqi:{cfg.get('city', {}).get('name', 'Bologna')}")
        f_cached = catalog.get_data_cache("fx:ecb_eur_cny")
        weather = dict(w_cached["payload"], status="stale") if w_cached else {"city": "Bologna", "status": "unavailable"}
        aqi = dict(a_cached["payload"], status="stale") if a_cached else {"status": "unavailable"}
        fx = dict(f_cached["payload"], status="stale") if f_cached else {"status": "unavailable"}

    return {
        "moon": moon,
        "weather": weather,
        "aqi": aqi,
        "fx": fx,
        "calendar": calendar_data,
        "briefing": briefing_data,
    }
