#!/usr/bin/env python3
"""Fetch and compile HKO 2025-2028 Gregorian-Lunar tables into offline 2026-2028 JSON."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import requests

HKO_URLS = {
    2025: "https://www.weather.gov.hk/tc/gts/time/calendar/text/files/T2025c.txt",
    2026: "https://www.weather.gov.hk/tc/gts/time/calendar/text/files/T2026c.txt",
    2027: "https://www.weather.gov.hk/tc/gts/time/calendar/text/files/T2027c.txt",
    2028: "https://www.weather.gov.hk/tc/gts/time/calendar/text/files/T2028c.txt",
}

LUNAR_MONTH_MAP = {
    "正月": 1,
    "二月": 2,
    "三月": 3,
    "四月": 4,
    "五月": 5,
    "六月": 6,
    "七月": 7,
    "八月": 8,
    "九月": 9,
    "十月": 10,
    "十一月": 11,
    "十二月": 12,
}

LUNAR_MONTH_NAMES = {
    1: "正月",
    2: "二月",
    3: "三月",
    4: "四月",
    5: "五月",
    6: "六月",
    7: "七月",
    8: "八月",
    9: "九月",
    10: "十月",
    11: "冬月",
    12: "臘月",
}

LUNAR_DAY_TOKENS = {
    "初一": 1, "初二": 2, "初三": 3, "初四": 4, "初五": 5,
    "初六": 6, "初七": 7, "初八": 8, "初九": 9, "初十": 10,
    "十一": 11, "十二": 12, "十三": 13, "十四": 14, "十五": 15,
    "十六": 16, "十七": 17, "十八": 18, "十九": 19, "二十": 20,
    "廿一": 21, "廿二": 22, "廿三": 23, "廿四": 24, "廿五": 25,
    "廿六": 26, "廿七": 27, "廿八": 28, "廿九": 29, "三十": 30,
}

DAY_TO_NAME = {v: k for k, v in LUNAR_DAY_TOKENS.items()}

WEEKDAY_ZH = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

SOLAR_TERM_TO_SEASON = {
    "立春": "spring", "雨水": "spring", "驚蟄": "spring", "春分": "spring", "清明": "spring", "穀雨": "spring",
    "立夏": "summer", "小滿": "summer", "芒種": "summer", "夏至": "summer", "小暑": "summer", "大暑": "summer",
    "立秋": "autumn", "處暑": "autumn", "白露": "autumn", "秋分": "autumn", "寒露": "autumn", "霜降": "autumn",
    "立冬": "winter", "小雪": "winter", "大雪": "winter", "冬至": "winter", "小寒": "winter", "大寒": "winter",
}

LUNAR_MONTH_TO_TRAD_SEASON = {
    1: "孟春", 2: "仲春", 3: "季春",
    4: "孟夏", 5: "仲夏", 6: "季夏",
    7: "孟秋", 8: "仲秋", 9: "季秋",
    10: "孟冬", 11: "仲冬", 12: "季冬",
}

DATE_LINE_RE = re.compile(
    r"^(\d{4})年(\d{1,2})月(\d{1,2})日\s+(\S+)\s+(星期[一二三四五六日])(?:\s+(\S+))?\s*$"
)


def ganzhi_for_lunar_year(lunar_year: int) -> str:
    # 1984 = 甲子
    offset = lunar_year - 1984
    return STEMS[offset % 10] + BRANCHES[offset % 12]


def build_hko_calendar() -> dict[str, Any]:
    raw_texts: dict[int, str] = {}
    source_sha256: dict[str, str] = {}
    for yr, url in sorted(HKO_URLS.items()):
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        content = resp.content
        source_sha256[str(yr)] = hashlib.sha256(content).hexdigest()
        raw_texts[yr] = content.decode("utf-8-sig")

    parsed_rows: list[dict[str, Any]] = []
    for yr in sorted(raw_texts):
        for line in raw_texts[yr].splitlines():
            line = line.strip()
            m = DATE_LINE_RE.match(line)
            if not m:
                continue
            y, mth, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            lunar_tok = m.group(4).strip()
            weekday_tok = m.group(5).strip()
            solar_term = (m.group(6) or "").strip() or None
            g_date = date(y, mth, d)
            expected_wd = WEEKDAY_ZH[g_date.weekday()]
            if weekday_tok != expected_wd:
                raise ValueError(f"Weekday mismatch on {g_date}: {weekday_tok} != {expected_wd}")
            parsed_rows.append(
                {
                    "date": g_date,
                    "lunar_tok": lunar_tok,
                    "weekday_tok": weekday_tok,
                    "solar_term": solar_term,
                }
            )

    parsed_rows.sort(key=lambda r: r["date"])
    # Verify contiguous dates from 2025-01-01 to 2028-12-31
    for i in range(1, len(parsed_rows)):
        if parsed_rows[i]["date"] != parsed_rows[i - 1]["date"] + timedelta(days=1):
            raise ValueError(f"Gap between {parsed_rows[i-1]['date']} and {parsed_rows[i]['date']}")

    # Track lunar state sequentially starting from 2025
    # On 2025-01-01 HKO starts at lunar month 12 of lunar_year 2024 (甲辰)
    cur_lunar_year = 2024
    cur_lunar_month = 12
    cur_is_leap = False
    cur_solar_term = "冬至"
    last_lunar_day = 1
    month_lengths: list[int] = []

    enriched: list[dict[str, Any]] = []
    for row in parsed_rows:
        tok = row["lunar_tok"]
        if tok in LUNAR_DAY_TOKENS:
            lunar_day = LUNAR_DAY_TOKENS[tok]
            if lunar_day != last_lunar_day + 1:
                raise ValueError(f"Unexpected lunar day sequence on {row['date']}: {tok} after {last_lunar_day}")
        else:
            # First day of a lunar month
            if row["date"] > date(2025, 1, 1):
                month_lengths.append(last_lunar_day)
            is_leap = tok.startswith("閏")
            base_tok = tok[1:] if is_leap else tok
            if base_tok not in LUNAR_MONTH_MAP:
                raise ValueError(f"Unknown lunar month token on {row['date']}: {tok!r}")
            new_month = LUNAR_MONTH_MAP[base_tok]
            if new_month == 1 and not is_leap and row["date"].year >= 2025:
                cur_lunar_year = row["date"].year
            cur_lunar_month = new_month
            cur_is_leap = is_leap
            lunar_day = 1

        last_lunar_day = lunar_day
        if row["solar_term"]:
            if row["solar_term"] not in SOLAR_TERM_TO_SEASON:
                raise ValueError(f"Unknown solar term {row['solar_term']!r} on {row['date']}")
            cur_solar_term = row["solar_term"]

        m_name = ("閏" if cur_is_leap else "") + LUNAR_MONTH_NAMES[cur_lunar_month]
        d_name = DAY_TO_NAME[lunar_day]
        enriched.append(
            {
                "date": row["date"],
                "weekday": row["date"].weekday(),
                "weekday_zh": row["weekday_tok"],
                "lunar_year": cur_lunar_year,
                "ganzhi_year": ganzhi_for_lunar_year(cur_lunar_year),
                "lunar_month": cur_lunar_month,
                "lunar_day": lunar_day,
                "lunar_month_name": m_name,
                "lunar_day_name": d_name,
                "is_leap_month": cur_is_leap,
                "solar_term_today": row["solar_term"],
                "current_solar_term": cur_solar_term,
                "season_id": SOLAR_TERM_TO_SEASON[cur_solar_term],
                "traditional_season": LUNAR_MONTH_TO_TRAD_SEASON[cur_lunar_month],
            }
        )

    for mlen in month_lengths:
        if mlen not in (29, 30):
            raise ValueError(f"Invalid lunar month length: {mlen}")

    # Compute festivals using next-day lookahead for Chuxi
    days_out: dict[str, dict[str, Any]] = {}
    solar_term_counts = {2026: 0, 2027: 0, 2028: 0}
    for idx, item in enumerate(enriched):
        d = item["date"]
        if d.year not in (2026, 2027, 2028):
            continue
        if item["solar_term_today"]:
            solar_term_counts[d.year] += 1

        festivals: list[str] = []
        if idx + 1 < len(enriched):
            nxt = enriched[idx + 1]
            if nxt["lunar_month"] == 1 and nxt["lunar_day"] == 1 and not nxt["is_leap_month"]:
                festivals.append("除夕")
        if not item["is_leap_month"]:
            lm, ld = item["lunar_month"], item["lunar_day"]
            if lm == 1 and ld == 1:
                festivals.append("春節")
            elif lm == 1 and ld == 15:
                festivals.append("元宵")
            elif lm == 5 and ld == 5:
                festivals.append("端午")
            elif lm == 7 and ld == 7:
                festivals.append("七夕")
            elif lm == 8 and ld == 15:
                festivals.append("中秋")
            elif lm == 9 and ld == 9:
                festivals.append("重陽")
        if item["solar_term_today"] == "清明":
            festivals.append("清明")

        days_out[d.isoformat()] = {
            "weekday": item["weekday"],
            "weekday_zh": item["weekday_zh"],
            "lunar_year": item["lunar_year"],
            "ganzhi_year": item["ganzhi_year"],
            "lunar_month": item["lunar_month"],
            "lunar_day": item["lunar_day"],
            "lunar_month_name": item["lunar_month_name"],
            "lunar_day_name": item["lunar_day_name"],
            "is_leap_month": item["is_leap_month"],
            "solar_term_today": item["solar_term_today"],
            "current_solar_term": item["current_solar_term"],
            "season_id": item["season_id"],
            "traditional_season": item["traditional_season"],
            "festivals": festivals,
        }

    assert len(days_out) == 365 + 365 + 366, f"Expected 1096 days, got {len(days_out)}"
    for yr, cnt in solar_term_counts.items():
        assert cnt == 24, f"Expected 24 solar terms in {yr}, got {cnt}"

    # Spot assertions against HKO official tables
    assert days_out["2026-02-04"]["solar_term_today"] == "立春"
    assert days_out["2026-02-04"]["ganzhi_year"] == "乙巳"
    assert "除夕" in days_out["2026-02-16"]["festivals"]
    assert days_out["2026-02-16"]["lunar_day_name"] == "廿九"
    assert "春節" in days_out["2026-02-17"]["festivals"]
    assert days_out["2026-02-17"]["ganzhi_year"] == "丙午"
    assert "2028-02-29" in days_out
    assert days_out["2028-06-23"]["is_leap_month"] is True
    assert days_out["2028-06-23"]["lunar_month_name"] == "閏五月"
    assert days_out["2028-06-23"]["lunar_day"] == 1

    return {
        "data_version": "hko-2026-2028-v1",
        "calendar_basis": "chinese_civil_date_utc8",
        "source": "Hong Kong Observatory Gregorian-Lunar Calendar Conversion Tables",
        "source_urls": {str(k): v for k, v in sorted(HKO_URLS.items())},
        "source_sha256": source_sha256,
        "supported_years": [2026, 2027, 2028],
        "days": days_out,
    }


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    out_path = root / "src" / "inkdesk" / "data" / "hko_calendar_2026_2028.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = build_hko_calendar()
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(payload['days'])} days to {out_path}")


if __name__ == "__main__":
    main()
