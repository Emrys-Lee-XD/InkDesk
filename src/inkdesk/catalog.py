"""SQLite catalog, rights filtering, deduplication history, and state persistence."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterator

from inkdesk.models import Asset, DailyCalendarPage, Quote, VALID_APPROVED_RIGHTS


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS assets (
    asset_id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    theme_ids TEXT NOT NULL,
    title TEXT NOT NULL,
    creator TEXT NOT NULL,
    date_period TEXT NOT NULL DEFAULT '',
    collection TEXT NOT NULL DEFAULT '',
    work_chapter TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT 'en',
    source_url TEXT NOT NULL DEFAULT '',
    source_id TEXT NOT NULL DEFAULT '',
    rights_status TEXT NOT NULL DEFAULT 'pending',
    license TEXT NOT NULL DEFAULT '',
    license_url TEXT NOT NULL DEFAULT '',
    credit_line TEXT NOT NULL DEFAULT '',
    retrieved_at TEXT NOT NULL DEFAULT '',
    sha256 TEXT NOT NULL DEFAULT '',
    path TEXT NOT NULL DEFAULT '',
    width INTEGER NOT NULL DEFAULT 0,
    height INTEGER NOT NULL DEFAULT 0,
    review_status TEXT NOT NULL DEFAULT 'pending',
    gray_profile TEXT NOT NULL DEFAULT 'original_gray',
    layout_hint TEXT NOT NULL DEFAULT '',
    passage_text TEXT NOT NULL DEFAULT '',
    passage_locator TEXT NOT NULL DEFAULT '',
    dynasty TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '[]',
    solar_terms TEXT NOT NULL DEFAULT '[]',
    festivals TEXT NOT NULL DEFAULT '[]',
    crop_note TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_assets_sha256 ON assets(sha256);
CREATE INDEX IF NOT EXISTS idx_assets_review ON assets(review_status, rights_status);

CREATE TABLE IF NOT EXISTS quotes (
    asset_id TEXT PRIMARY KEY,
    theme_ids TEXT NOT NULL,
    exact_text TEXT NOT NULL,
    creator TEXT NOT NULL,
    work_chapter TEXT NOT NULL,
    edition TEXT NOT NULL DEFAULT '',
    locator TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT 'en',
    translation_text TEXT NOT NULL DEFAULT '',
    translation_credit TEXT NOT NULL DEFAULT '',
    source_url TEXT NOT NULL DEFAULT '',
    rights_status TEXT NOT NULL DEFAULT 'public_domain',
    license TEXT NOT NULL DEFAULT 'Public Domain',
    review_status TEXT NOT NULL DEFAULT 'pending',
    layout_hint TEXT NOT NULL DEFAULT 'Q1',
    retrieved_at TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '[]',
    solar_terms TEXT NOT NULL DEFAULT '[]',
    festivals TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS daily_calendar_pages (
    theme_id TEXT NOT NULL,
    display_date TEXT NOT NULL,
    content_revision INTEGER NOT NULL DEFAULT 1,
    timezone TEXT NOT NULL DEFAULT 'Europe/Rome',
    calendar_basis TEXT NOT NULL DEFAULT 'chinese_civil_date_utc8',
    lunar_supported INTEGER NOT NULL DEFAULT 1,
    lunar_month INTEGER,
    lunar_day INTEGER,
    lunar_month_name TEXT NOT NULL DEFAULT '',
    lunar_day_name TEXT NOT NULL DEFAULT '',
    is_leap_month INTEGER NOT NULL DEFAULT 0,
    ganzhi_year TEXT NOT NULL DEFAULT '',
    solar_term_today TEXT,
    current_solar_term TEXT,
    season_id TEXT NOT NULL DEFAULT 'winter',
    festivals TEXT NOT NULL DEFAULT '[]',
    art_asset_id TEXT,
    quote_id TEXT,
    layout_id TEXT NOT NULL DEFAULT 'E01',
    calendar_data_version TEXT NOT NULL DEFAULT 'hko-2026-2028-v1',
    frame_id TEXT NOT NULL DEFAULT '',
    sha256 TEXT NOT NULL DEFAULT '',
    degraded_mode INTEGER NOT NULL DEFAULT 0,
    revision_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (theme_id, display_date, content_revision)
);

CREATE INDEX IF NOT EXISTS idx_daily_pages_lookup ON daily_calendar_pages(theme_id, display_date, content_revision DESC);

CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    theme_id TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    frame_id TEXT NOT NULL,
    shown_at TEXT NOT NULL,
    cycle_reset INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_history_theme ON history(theme_id, id DESC);

CREATE TABLE IF NOT EXISTS kv_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS data_cache (
    cache_key TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
"""

_ASSET_MIGRATIONS = (
    ("dynasty", "TEXT NOT NULL DEFAULT ''"),
    ("tags", "TEXT NOT NULL DEFAULT '[]'"),
    ("solar_terms", "TEXT NOT NULL DEFAULT '[]'"),
    ("festivals", "TEXT NOT NULL DEFAULT '[]'"),
    ("crop_note", "TEXT NOT NULL DEFAULT ''"),
)

_QUOTE_MIGRATIONS = (
    ("tags", "TEXT NOT NULL DEFAULT '[]'"),
    ("solar_terms", "TEXT NOT NULL DEFAULT '[]'"),
    ("festivals", "TEXT NOT NULL DEFAULT '[]'"),
)


def _json_list(raw: Any) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(x) for x in raw]
    try:
        parsed = json.loads(str(raw))
        return [str(x) for x in parsed] if isinstance(parsed, list) else []
    except Exception:
        return []


class Catalog:
    """Thread-safe SQLite catalog wrapper."""

    def __init__(self, db_path: Path | str, root_dir: Path | None = None) -> None:
        self.db_path = Path(db_path)
        self.root_dir = root_dir or self.db_path.parent.parent
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _ensure_columns(self, conn: sqlite3.Connection, table: str, specs: tuple[tuple[str, str], ...]) -> None:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        for col, col_def in specs:
            if col not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            self._ensure_columns(conn, "assets", _ASSET_MIGRATIONS)
            self._ensure_columns(conn, "quotes", _QUOTE_MIGRATIONS)

    def resolve_asset_path(self, raw_path: str) -> Path:
        p = Path(raw_path)
        if p.is_absolute():
            return p
        return (self.root_dir / p).resolve()

    def upsert_asset(self, asset: Asset) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO assets (
                    asset_id, type, theme_ids, title, creator, date_period, collection,
                    work_chapter, language, source_url, source_id, rights_status, license,
                    license_url, credit_line, retrieved_at, sha256, path, width, height,
                    review_status, gray_profile, layout_hint, passage_text, passage_locator,
                    dynasty, tags, solar_terms, festivals, crop_note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(asset_id) DO UPDATE SET
                    type=excluded.type,
                    theme_ids=excluded.theme_ids,
                    title=excluded.title,
                    creator=excluded.creator,
                    date_period=excluded.date_period,
                    collection=excluded.collection,
                    work_chapter=excluded.work_chapter,
                    language=excluded.language,
                    source_url=excluded.source_url,
                    source_id=excluded.source_id,
                    rights_status=excluded.rights_status,
                    license=excluded.license,
                    license_url=excluded.license_url,
                    credit_line=excluded.credit_line,
                    retrieved_at=excluded.retrieved_at,
                    sha256=excluded.sha256,
                    path=excluded.path,
                    width=excluded.width,
                    height=excluded.height,
                    review_status=excluded.review_status,
                    gray_profile=excluded.gray_profile,
                    layout_hint=excluded.layout_hint,
                    passage_text=excluded.passage_text,
                    passage_locator=excluded.passage_locator,
                    dynasty=excluded.dynasty,
                    tags=excluded.tags,
                    solar_terms=excluded.solar_terms,
                    festivals=excluded.festivals,
                    crop_note=excluded.crop_note
                """,
                (
                    asset.asset_id,
                    asset.type,
                    json.dumps(asset.theme_ids, ensure_ascii=False),
                    asset.title,
                    asset.creator,
                    asset.date_period,
                    asset.collection,
                    asset.work_chapter,
                    asset.language,
                    asset.source_url,
                    asset.source_id,
                    asset.rights_status,
                    asset.license,
                    asset.license_url,
                    asset.credit_line,
                    asset.retrieved_at,
                    asset.sha256,
                    asset.path,
                    asset.width,
                    asset.height,
                    asset.review_status,
                    asset.gray_profile,
                    asset.layout_hint,
                    asset.passage_text,
                    asset.passage_locator,
                    asset.dynasty,
                    json.dumps(asset.tags, ensure_ascii=False),
                    json.dumps(asset.solar_terms, ensure_ascii=False),
                    json.dumps(asset.festivals, ensure_ascii=False),
                    asset.crop_note,
                ),
            )

    def upsert_quote(self, quote: Quote) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO quotes (
                    asset_id, theme_ids, exact_text, creator, work_chapter, edition,
                    locator, language, translation_text, translation_credit, source_url,
                    rights_status, license, review_status, layout_hint, retrieved_at,
                    tags, solar_terms, festivals
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(asset_id) DO UPDATE SET
                    theme_ids=excluded.theme_ids,
                    exact_text=excluded.exact_text,
                    creator=excluded.creator,
                    work_chapter=excluded.work_chapter,
                    edition=excluded.edition,
                    locator=excluded.locator,
                    language=excluded.language,
                    translation_text=excluded.translation_text,
                    translation_credit=excluded.translation_credit,
                    source_url=excluded.source_url,
                    rights_status=excluded.rights_status,
                    license=excluded.license,
                    review_status=excluded.review_status,
                    layout_hint=excluded.layout_hint,
                    retrieved_at=excluded.retrieved_at,
                    tags=excluded.tags,
                    solar_terms=excluded.solar_terms,
                    festivals=excluded.festivals
                """,
                (
                    quote.asset_id,
                    json.dumps(quote.theme_ids, ensure_ascii=False),
                    quote.exact_text,
                    quote.creator,
                    quote.work_chapter,
                    quote.edition,
                    quote.locator,
                    quote.language,
                    quote.translation_text,
                    quote.translation_credit,
                    quote.source_url,
                    quote.rights_status,
                    quote.license,
                    quote.review_status,
                    quote.layout_hint,
                    quote.retrieved_at,
                    json.dumps(quote.tags, ensure_ascii=False),
                    json.dumps(quote.solar_terms, ensure_ascii=False),
                    json.dumps(quote.festivals, ensure_ascii=False),
                ),
            )

    def has_asset_sha256(self, sha256: str) -> bool:
        if not sha256:
            return False
        with self._connect() as conn:
            row = conn.execute("SELECT 1 FROM assets WHERE sha256 = ? LIMIT 1", (sha256,)).fetchone()
            return row is not None

    def _row_to_asset(self, row: sqlite3.Row) -> Asset:
        keys = set(row.keys())
        return Asset(
            asset_id=row["asset_id"],
            type=row["type"],
            theme_ids=json.loads(row["theme_ids"]),
            title=row["title"],
            creator=row["creator"],
            date_period=row["date_period"],
            collection=row["collection"],
            work_chapter=row["work_chapter"],
            language=row["language"],
            source_url=row["source_url"],
            source_id=row["source_id"],
            rights_status=row["rights_status"],
            license=row["license"],
            license_url=row["license_url"],
            credit_line=row["credit_line"],
            retrieved_at=row["retrieved_at"],
            sha256=row["sha256"],
            path=row["path"],
            width=row["width"],
            height=row["height"],
            review_status=row["review_status"],
            gray_profile=row["gray_profile"],
            layout_hint=row["layout_hint"],
            passage_text=row["passage_text"],
            passage_locator=row["passage_locator"],
            dynasty=row["dynasty"] if "dynasty" in keys else "",
            tags=_json_list(row["tags"]) if "tags" in keys else [],
            solar_terms=_json_list(row["solar_terms"]) if "solar_terms" in keys else [],
            festivals=_json_list(row["festivals"]) if "festivals" in keys else [],
            crop_note=row["crop_note"] if "crop_note" in keys else "",
        )

    def _row_to_quote(self, row: sqlite3.Row) -> Quote:
        keys = set(row.keys())
        return Quote(
            asset_id=row["asset_id"],
            theme_ids=json.loads(row["theme_ids"]),
            exact_text=row["exact_text"],
            creator=row["creator"],
            work_chapter=row["work_chapter"],
            edition=row["edition"],
            locator=row["locator"],
            language=row["language"],
            translation_text=row["translation_text"],
            translation_credit=row["translation_credit"],
            source_url=row["source_url"],
            rights_status=row["rights_status"],
            license=row["license"],
            review_status=row["review_status"],
            layout_hint=row["layout_hint"],
            retrieved_at=row["retrieved_at"],
            tags=_json_list(row["tags"]) if "tags" in keys else [],
            solar_terms=_json_list(row["solar_terms"]) if "solar_terms" in keys else [],
            festivals=_json_list(row["festivals"]) if "festivals" in keys else [],
        )

    def get_approved_assets(self, theme_id: str) -> list[Asset]:
        """Return only approved, rights-verified assets whose files exist on disk."""
        placeholders = ",".join("?" for _ in VALID_APPROVED_RIGHTS)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM assets
                WHERE review_status = 'approved'
                  AND rights_status IN ({placeholders})
                ORDER BY asset_id ASC
                """,
                VALID_APPROVED_RIGHTS,
            ).fetchall()

        results: list[Asset] = []
        for row in rows:
            asset = self._row_to_asset(row)
            if theme_id not in asset.theme_ids:
                continue
            resolved = self.resolve_asset_path(asset.path)
            if resolved.is_file() and resolved.stat().st_size > 0:
                results.append(asset)
        return results

    def get_approved_quotes(self, theme_id: str | None = "quotes") -> list[Quote]:
        placeholders = ",".join("?" for _ in VALID_APPROVED_RIGHTS)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM quotes
                WHERE review_status = 'approved'
                  AND rights_status IN ({placeholders})
                ORDER BY asset_id ASC
                """,
                VALID_APPROVED_RIGHTS,
            ).fetchall()
        quotes = [self._row_to_quote(row) for row in rows]
        if theme_id is None:
            return quotes
        return [q for q in quotes if theme_id in q.theme_ids]

    def get_approved_quotes_for_theme(self, theme_id: str) -> list[Quote]:
        """Return approved, rights-verified quotes for theme_id with non-empty citation fields."""
        quotes = self.get_approved_quotes(theme_id=theme_id)
        return [
            q
            for q in quotes
            if q.exact_text.strip() and q.creator.strip() and q.work_chapter.strip()
        ]

    def get_quote_by_id(self, asset_id: str) -> Quote | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM quotes WHERE asset_id = ?", (asset_id,)).fetchone()
            return self._row_to_quote(row) if row else None

    def get_asset_by_id(self, asset_id: str) -> Asset | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
            return self._row_to_asset(row) if row else None

    def get_latest_daily_page(self, theme_id: str, display_date: str) -> DailyCalendarPage | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM daily_calendar_pages
                WHERE theme_id = ? AND display_date = ?
                ORDER BY content_revision DESC
                LIMIT 1
                """,
                (theme_id, display_date),
            ).fetchone()
            if not row:
                return None
            return DailyCalendarPage(
                theme_id=row["theme_id"],
                display_date=row["display_date"],
                timezone=row["timezone"],
                calendar_basis=row["calendar_basis"],
                lunar_supported=bool(row["lunar_supported"]),
                lunar_month=row["lunar_month"],
                lunar_day=row["lunar_day"],
                lunar_month_name=row["lunar_month_name"],
                lunar_day_name=row["lunar_day_name"],
                is_leap_month=bool(row["is_leap_month"]),
                ganzhi_year=row["ganzhi_year"],
                solar_term_today=row["solar_term_today"],
                current_solar_term=row["current_solar_term"],
                season_id=row["season_id"],
                festivals=_json_list(row["festivals"]),
                art_asset_id=row["art_asset_id"],
                quote_id=row["quote_id"],
                layout_id=row["layout_id"],
                content_revision=int(row["content_revision"]),
                calendar_data_version=row["calendar_data_version"],
                frame_id=row["frame_id"],
                sha256=row["sha256"],
                degraded_mode=bool(row["degraded_mode"]),
                revision_note=row["revision_note"],
                created_at=row["created_at"],
            )

    def save_daily_page(self, page: DailyCalendarPage) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO daily_calendar_pages (
                    theme_id, display_date, content_revision, timezone, calendar_basis,
                    lunar_supported, lunar_month, lunar_day, lunar_month_name, lunar_day_name,
                    is_leap_month, ganzhi_year, solar_term_today, current_solar_term,
                    season_id, festivals, art_asset_id, quote_id, layout_id,
                    calendar_data_version, frame_id, sha256, degraded_mode, revision_note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(theme_id, display_date, content_revision) DO UPDATE SET
                    timezone=excluded.timezone,
                    calendar_basis=excluded.calendar_basis,
                    lunar_supported=excluded.lunar_supported,
                    lunar_month=excluded.lunar_month,
                    lunar_day=excluded.lunar_day,
                    lunar_month_name=excluded.lunar_month_name,
                    lunar_day_name=excluded.lunar_day_name,
                    is_leap_month=excluded.is_leap_month,
                    ganzhi_year=excluded.ganzhi_year,
                    solar_term_today=excluded.solar_term_today,
                    current_solar_term=excluded.current_solar_term,
                    season_id=excluded.season_id,
                    festivals=excluded.festivals,
                    art_asset_id=excluded.art_asset_id,
                    quote_id=excluded.quote_id,
                    layout_id=excluded.layout_id,
                    calendar_data_version=excluded.calendar_data_version,
                    frame_id=excluded.frame_id,
                    sha256=excluded.sha256,
                    degraded_mode=excluded.degraded_mode,
                    revision_note=excluded.revision_note,
                    created_at=excluded.created_at
                """,
                (
                    page.theme_id,
                    page.display_date,
                    page.content_revision,
                    page.timezone,
                    page.calendar_basis,
                    1 if page.lunar_supported else 0,
                    page.lunar_month,
                    page.lunar_day,
                    page.lunar_month_name,
                    page.lunar_day_name,
                    1 if page.is_leap_month else 0,
                    page.ganzhi_year,
                    page.solar_term_today,
                    page.current_solar_term,
                    page.season_id,
                    json.dumps(page.festivals, ensure_ascii=False),
                    page.art_asset_id,
                    page.quote_id,
                    page.layout_id,
                    page.calendar_data_version,
                    page.frame_id,
                    page.sha256,
                    1 if page.degraded_mode else 0,
                    page.revision_note,
                    page.created_at,
                ),
            )

    def get_recent_daily_selections(
        self,
        theme_id: str,
        before_date: str,
        art_days: int = 30,
        quote_days: int = 60,
    ) -> tuple[set[str], set[str]]:
        ref = date.fromisoformat(before_date)
        art_cutoff = (ref - timedelta(days=max(1, art_days))).isoformat()
        quote_cutoff = (ref - timedelta(days=max(1, quote_days))).isoformat()
        earliest = min(art_cutoff, quote_cutoff)
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT display_date, art_asset_id, quote_id
                FROM daily_calendar_pages d1
                WHERE theme_id = ?
                  AND display_date < ?
                  AND display_date >= ?
                  AND content_revision = (
                      SELECT MAX(d2.content_revision)
                      FROM daily_calendar_pages d2
                      WHERE d2.theme_id = d1.theme_id AND d2.display_date = d1.display_date
                  )
                """,
                (theme_id, before_date, earliest),
            ).fetchall()
        recent_arts: set[str] = set()
        recent_quotes: set[str] = set()
        for row in rows:
            dd = row["display_date"]
            if row["art_asset_id"] and dd >= art_cutoff:
                recent_arts.add(row["art_asset_id"])
            if row["quote_id"] and dd >= quote_cutoff:
                recent_quotes.add(row["quote_id"])
        return recent_arts, recent_quotes

    def get_protected_daily_frame_ids(self) -> set[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT frame_id FROM daily_calendar_pages WHERE frame_id != ''"
            ).fetchall()
        return {row["frame_id"] for row in rows}

    def get_recent_asset_ids(self, theme_id: str, limit: int = 200) -> list[str]:
        """Return asset_ids shown since the most recent cycle reset for this theme."""
        with self._connect() as conn:
            reset_row = conn.execute(
                "SELECT id FROM history WHERE theme_id = ? AND cycle_reset = 1 ORDER BY id DESC LIMIT 1",
                (theme_id,),
            ).fetchone()
            min_id = reset_row["id"] if reset_row else 0
            rows = conn.execute(
                "SELECT asset_id FROM history WHERE theme_id = ? AND id >= ? ORDER BY id DESC LIMIT ?",
                (theme_id, min_id, limit),
            ).fetchall()
        return [r["asset_id"] for r in rows]

    def record_history(self, theme_id: str, asset_id: str, frame_id: str, shown_at: str, cycle_reset: bool = False) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO history (theme_id, asset_id, frame_id, shown_at, cycle_reset) VALUES (?, ?, ?, ?, ?)",
                (theme_id, asset_id, frame_id, shown_at, 1 if cycle_reset else 0),
            )

    def get_state(self, key: str, default: Any = None) -> Any:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM kv_state WHERE key = ?", (key,)).fetchone()
            if not row:
                return default
            try:
                return json.loads(row["value"])
            except json.JSONDecodeError:
                return row["value"]

    def set_state(self, key: str, value: Any) -> None:
        encoded = json.dumps(value, ensure_ascii=False)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO kv_state (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, encoded),
            )

    def get_data_cache(self, cache_key: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json, fetched_at, expires_at FROM data_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if not row:
                return None
            return {
                "payload": json.loads(row["payload_json"]),
                "fetched_at": row["fetched_at"],
                "expires_at": row["expires_at"],
            }

    def set_data_cache(self, cache_key: str, payload: dict[str, Any], fetched_at: str, expires_at: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO data_cache (cache_key, payload_json, fetched_at, expires_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload_json=excluded.payload_json,
                    fetched_at=excluded.fetched_at,
                    expires_at=excluded.expires_at
                """,
                (cache_key, json.dumps(payload, ensure_ascii=False), fetched_at, expires_at),
            )

    def get_summary_counts(self) -> dict[str, Any]:
        with self._connect() as conn:
            asset_rows = conn.execute(
                "SELECT review_status, COUNT(*) AS cnt FROM assets GROUP BY review_status"
            ).fetchall()
            quote_rows = conn.execute(
                "SELECT review_status, COUNT(*) AS cnt FROM quotes GROUP BY review_status"
            ).fetchall()
            history_count = conn.execute("SELECT COUNT(*) AS cnt FROM history").fetchone()["cnt"]
        return {
            "assets": {r["review_status"]: r["cnt"] for r in asset_rows},
            "quotes": {r["review_status"]: r["cnt"] for r in quote_rows},
            "history_total": history_count,
        }
