"""Offline Gregorian-to-Chinese civil calendar lookup (HKO 2026-2028)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)

CHINESE_DIGITS = {
    "0": "〇",
    "1": "一",
    "2": "二",
    "3": "三",
    "4": "四",
    "5": "五",
    "6": "六",
    "7": "七",
    "8": "八",
    "9": "九",
}

CHINESE_NUMS_1_31 = {
    1: "一", 2: "二", 3: "三", 4: "四", 5: "五",
    6: "六", 7: "七", 8: "八", 9: "九", 10: "十",
    11: "十一", 12: "十二", 13: "十三", 14: "十四", 15: "十五",
    16: "十六", 17: "十七", 18: "十八", 19: "十九", 20: "二十",
    21: "二十一", 22: "二十二", 23: "二十三", 24: "二十四", 25: "二十五",
    26: "二十六", 27: "二十七", 28: "二十八", 29: "二十九", 30: "三十",
    31: "三十一",
}

WEEKDAY_ZH = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")

HANT_TO_HANS_MAP = {
    "歲": "岁",
    "時": "时",
    "賞": "赏",
    "農": "农",
    "曆": "历",
    "閏": "闰",
    "臘": "腊",
    "節": "节",
    "氣": "气",
    "驚": "惊",
    "蟄": "蛰",
    "穀": "谷",
    "滿": "满",
    "種": "种",
    "處": "处",
    "春節": "春节",
    "重陽": "重阳",
    "時節": "时节",
    "局": "局",
    "部": "部",
    "藏": "藏",
    "館": "馆",
    "博": "博",
    "物": "物",
    "院": "院",
    "畫": "画",
    "書": "书",
}

_DATA_FILE = Path(__file__).resolve().parent / "data" / "hko_calendar_2026_2028.json"


@dataclass(frozen=True)
class CalendarDayInfo:
    """Verified calendar metadata for one Gregorian display date."""

    display_date: date
    weekday: int
    weekday_zh: str
    lunar_supported: bool
    lunar_year: int | None
    ganzhi_year: str
    lunar_month: int | None
    lunar_day: int | None
    lunar_month_name: str
    lunar_day_name: str
    is_leap_month: bool
    solar_term_today: str | None
    current_solar_term: str | None
    season_id: str
    traditional_season: str
    festivals: tuple[str, ...]
    calendar_basis: str
    calendar_data_version: str


@lru_cache(maxsize=1)
def _load_calendar_table() -> dict[str, Any]:
    return json.loads(_DATA_FILE.read_text(encoding="utf-8"))


def get_calendar_day(display_date: date) -> CalendarDayInfo:
    """Return verified HKO lunar/solar-term metadata for display_date, degrading cleanly out of range."""
    table = _load_calendar_table()
    days = table.get("days", {})
    key = display_date.isoformat()
    wd = display_date.weekday()
    wd_zh = WEEKDAY_ZH[wd]
    basis = str(table.get("calendar_basis", "chinese_civil_date_utc8"))
    version = str(table.get("data_version", "hko-2026-2028-v1"))

    rec = days.get(key)
    if rec is None:
        LOGGER.warning("Date %s outside supported HKO calendar range %s; hiding lunar fields", key, table.get("supported_years"))
        m = display_date.month
        fallback_season = (
            "spring" if m in (3, 4, 5)
            else "summer" if m in (6, 7, 8)
            else "autumn" if m in (9, 10, 11)
            else "winter"
        )
        return CalendarDayInfo(
            display_date=display_date,
            weekday=wd,
            weekday_zh=wd_zh,
            lunar_supported=False,
            lunar_year=None,
            ganzhi_year="",
            lunar_month=None,
            lunar_day=None,
            lunar_month_name="",
            lunar_day_name="",
            is_leap_month=False,
            solar_term_today=None,
            current_solar_term=None,
            season_id=fallback_season,
            traditional_season="",
            festivals=(),
            calendar_basis=basis,
            calendar_data_version=version,
        )

    return CalendarDayInfo(
        display_date=display_date,
        weekday=int(rec["weekday"]),
        weekday_zh=str(rec["weekday_zh"]),
        lunar_supported=True,
        lunar_year=int(rec["lunar_year"]),
        ganzhi_year=str(rec["ganzhi_year"]),
        lunar_month=int(rec["lunar_month"]),
        lunar_day=int(rec["lunar_day"]),
        lunar_month_name=str(rec["lunar_month_name"]),
        lunar_day_name=str(rec["lunar_day_name"]),
        is_leap_month=bool(rec["is_leap_month"]),
        solar_term_today=rec.get("solar_term_today"),
        current_solar_term=rec.get("current_solar_term"),
        season_id=str(rec["season_id"]),
        traditional_season=str(rec.get("traditional_season", "")),
        festivals=tuple(rec.get("festivals", [])),
        calendar_basis=basis,
        calendar_data_version=version,
    )


def format_chinese_year(year: int) -> str:
    return "".join(CHINESE_DIGITS[ch] for ch in str(year)) + "年"


def format_chinese_month(month: int) -> str:
    return CHINESE_NUMS_1_31[month] + "月"


def format_chinese_day(day: int) -> str:
    return CHINESE_NUMS_1_31[day]


def format_weekday(d: date) -> str:
    return WEEKDAY_ZH[d.weekday()]


def to_locale_text(text: str, locale: str) -> str:
    """Convert UI/calendar chrome labels between zh-Hant (default) and zh-Hans."""
    loc = (locale or "zh-Hant").strip().lower()
    if loc in ("zh-hans", "zh_cn", "zh-cn", "sc"):
        out = text
        for hant, hans in sorted(HANT_TO_HANS_MAP.items(), key=lambda kv: len(kv[0]), reverse=True):
            out = out.replace(hant, hans)
        return out
    return text
