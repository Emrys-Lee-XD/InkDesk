"""Tests for offline HKO 2026-2028 calendar data, DST boundaries, and formatting."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from inkdesk.eastern_calendar import (
    format_chinese_day,
    format_chinese_month,
    format_chinese_year,
    get_calendar_day,
    to_locale_text,
)


def test_hko_2026_2028_full_invariants() -> None:
    data_file = Path(__file__).resolve().parents[1] / "src" / "inkdesk" / "data" / "hko_calendar_2026_2028.json"
    table = json.loads(data_file.read_text(encoding="utf-8"))
    days = table["days"]
    assert len(days) == 365 + 365 + 366

    cur = date(2026, 1, 1)
    end = date(2028, 12, 31)
    terms_per_year = {2026: 0, 2027: 0, 2028: 0}
    while cur <= end:
        info = get_calendar_day(cur)
        assert info.lunar_supported is True
        assert info.weekday == cur.weekday()
        assert 1 <= (info.lunar_month or 0) <= 12
        assert 1 <= (info.lunar_day or 0) <= 30
        if info.solar_term_today:
            terms_per_year[cur.year] += 1
        cur += timedelta(days=1)

    assert terms_per_year == {2026: 24, 2027: 24, 2028: 24}


def test_spring_festival_vs_lichun_and_special_dates() -> None:
    # 2026-02-04: Lichun is STILL Yi-Si (ganzhi switches at Chinese New Year, not Lichun)
    lichun = get_calendar_day(date(2026, 2, 4))
    assert lichun.solar_term_today == "立春"
    assert lichun.ganzhi_year == "乙巳"

    # 2026-02-16: Chuxi on a 29-day small month (臘月廿九)
    chuxi = get_calendar_day(date(2026, 2, 16))
    assert chuxi.lunar_month_name == "臘月"
    assert chuxi.lunar_day_name == "廿九"
    assert "除夕" in chuxi.festivals

    # 2026-02-17: Spring Festival switches to Bing-Wu
    cny = get_calendar_day(date(2026, 2, 17))
    assert cny.ganzhi_year == "丙午"
    assert cny.lunar_month_name == "正月"
    assert cny.lunar_day_name == "初一"
    assert "春節" in cny.festivals

    # Qingming, Summer Solstice, Winter Solstice, Year-end rollover
    qingming = get_calendar_day(date(2026, 4, 5))
    assert qingming.solar_term_today == "清明"
    assert "清明" in qingming.festivals

    solstice_s = get_calendar_day(date(2026, 6, 21))
    assert solstice_s.solar_term_today == "夏至"
    assert solstice_s.season_id == "summer"

    solstice_w = get_calendar_day(date(2026, 12, 22))
    assert solstice_w.solar_term_today == "冬至"
    assert solstice_w.season_id == "winter"

    dec31 = get_calendar_day(date(2026, 12, 31))
    jan01 = get_calendar_day(date(2027, 1, 1))
    assert dec31.lunar_supported and jan01.lunar_supported
    assert jan01.lunar_day == dec31.lunar_day + 1

    # 2028 leap day & 2028 leap fifth lunar month (閏五月)
    leap_feb = get_calendar_day(date(2028, 2, 29))
    assert leap_feb.lunar_supported is True
    assert leap_feb.ganzhi_year == "戊申"

    leap_lunar = get_calendar_day(date(2028, 6, 23))
    assert leap_lunar.is_leap_month is True
    assert leap_lunar.lunar_month_name == "閏五月"
    assert leap_lunar.lunar_day_name == "初一"


def test_out_of_range_and_europe_rome_dst_basis() -> None:
    future = get_calendar_day(date(2035, 1, 1))
    assert future.lunar_supported is False
    assert future.ganzhi_year == ""
    assert future.festivals == ()

    # Europe/Rome spring-forward & fall-back preserve display_date
    tz = ZoneInfo("Europe/Rome")
    dt_spring = datetime(2026, 3, 29, 23, 30, tzinfo=tz)
    dt_fall = datetime(2026, 10, 25, 2, 30, fold=1, tzinfo=tz)
    assert get_calendar_day(dt_spring.date()).display_date == date(2026, 3, 29)
    assert get_calendar_day(dt_fall.date()).display_date == date(2026, 10, 25)


def test_chinese_numeral_and_locale_helpers() -> None:
    assert format_chinese_year(2026) == "二〇二六年"
    assert format_chinese_month(12) == "十二月"
    assert format_chinese_day(16) == "十六"
    assert format_chinese_day(1) == "一"
    assert format_chinese_day(31) == "三十一"
    assert to_locale_text("歲時清賞 · 丙午年 閏五月", "zh-Hant") == "歲時清賞 · 丙午年 閏五月"
    assert to_locale_text("歲時清賞 · 丙午年 閏五月", "zh-Hans") == "岁时清赏 · 丙午年 闰五月"
