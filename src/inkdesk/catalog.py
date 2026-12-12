"""SQLite catalog, rights filtering, deduplication history, and state persistence."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from inkdesk.models import Asset, Quote, VALID_APPROVED_RIGHTS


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
    passage_locator TEXT NOT NULL DEFAULT ''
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
    retrieved_at TEXT NOT NULL DEFAULT ''
);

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

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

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
                    review_status, gray_profile, layout_hint, passage_text, passage_locator
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    passage_locator=excluded.passage_locator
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
                ),
            )

    def upsert_quote(self, quote: Quote) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO quotes (
                    asset_id, theme_ids, exact_text, creator, work_chapter, edition,
                    locator, language, translation_text, translation_credit, source_url,
                    rights_status, license, review_status, layout_hint, retrieved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    retrieved_at=excluded.retrieved_at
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
                ),
            )

    def has_asset_sha256(self, sha256: str) -> bool:
        if not sha256:
            return False
        with self._connect() as conn:
            row = conn.execute("SELECT 1 FROM assets WHERE sha256 = ? LIMIT 1", (sha256,)).fetchone()
            return row is not None

    def _row_to_asset(self, row: sqlite3.Row) -> Asset:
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
        )

    def _row_to_quote(self, row: sqlite3.Row) -> Quote:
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

    def get_approved_quotes(self) -> list[Quote]:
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
        return [self._row_to_quote(row) for row in rows]

    def get_quote_by_id(self, asset_id: str) -> Quote | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM quotes WHERE asset_id = ?", (asset_id,)).fetchone()
            return self._row_to_quote(row) if row else None

    def get_asset_by_id(self, asset_id: str) -> Asset | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
            return self._row_to_asset(row) if row else None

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
