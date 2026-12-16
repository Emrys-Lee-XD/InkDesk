"""Typed domain models for InkDesk."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


VALID_APPROVED_RIGHTS = ("public_domain", "cc0", "cc_by", "user_private")


@dataclass
class Asset:
    """Visual artwork or plate stored in the SQLite catalog."""

    asset_id: str
    type: str
    theme_ids: list[str]
    title: str
    creator: str
    date_period: str = ""
    collection: str = ""
    work_chapter: str = ""
    language: str = "en"
    source_url: str = ""
    source_id: str = ""
    rights_status: str = "pending"
    license: str = ""
    license_url: str = ""
    credit_line: str = ""
    retrieved_at: str = ""
    sha256: str = ""
    path: str = ""
    width: int = 0
    height: int = 0
    review_status: str = "pending"
    gray_profile: str = "original_gray"
    layout_hint: str = ""
    passage_text: str = ""
    passage_locator: str = ""
    dynasty: str = ""
    tags: list[str] = field(default_factory=list)
    solar_terms: list[str] = field(default_factory=list)
    festivals: list[str] = field(default_factory=list)
    crop_note: str = ""


@dataclass
class Quote:
    """Verified literary or classical quotation."""

    asset_id: str
    theme_ids: list[str]
    exact_text: str
    creator: str
    work_chapter: str
    edition: str = ""
    locator: str = ""
    language: str = "en"
    translation_text: str = ""
    translation_credit: str = ""
    source_url: str = ""
    rights_status: str = "public_domain"
    license: str = "Public Domain"
    review_status: str = "approved"
    layout_hint: str = "Q1"
    retrieved_at: str = ""
    tags: list[str] = field(default_factory=list)
    solar_terms: list[str] = field(default_factory=list)
    festivals: list[str] = field(default_factory=list)


@dataclass
class DailyCalendarPage:
    """Persisted daily curation record for The Eastern Almanac (CR-003)."""

    theme_id: str
    display_date: str
    timezone: str
    calendar_basis: str
    lunar_supported: bool
    lunar_month: int | None
    lunar_day: int | None
    lunar_month_name: str
    lunar_day_name: str
    is_leap_month: bool
    ganzhi_year: str
    solar_term_today: str | None
    current_solar_term: str | None
    season_id: str
    festivals: list[str] = field(default_factory=list)
    art_asset_id: str | None = None
    quote_id: str | None = None
    layout_id: str = "E01"
    content_revision: int = 1
    calendar_data_version: str = "hko-2026-2028-v1"
    frame_id: str = ""
    sha256: str = ""
    degraded_mode: bool = False
    revision_note: str = ""
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DailyCalendarPage":
        return cls(
            theme_id=str(data["theme_id"]),
            display_date=str(data["display_date"]),
            timezone=str(data.get("timezone", "Europe/Rome")),
            calendar_basis=str(data.get("calendar_basis", "chinese_civil_date_utc8")),
            lunar_supported=bool(data.get("lunar_supported", False)),
            lunar_month=data.get("lunar_month"),
            lunar_day=data.get("lunar_day"),
            lunar_month_name=str(data.get("lunar_month_name", "")),
            lunar_day_name=str(data.get("lunar_day_name", "")),
            is_leap_month=bool(data.get("is_leap_month", False)),
            ganzhi_year=str(data.get("ganzhi_year", "")),
            solar_term_today=data.get("solar_term_today"),
            current_solar_term=data.get("current_solar_term"),
            season_id=str(data.get("season_id", "winter")),
            festivals=list(data.get("festivals", [])),
            art_asset_id=data.get("art_asset_id"),
            quote_id=data.get("quote_id"),
            layout_id=str(data.get("layout_id", "E01")),
            content_revision=int(data.get("content_revision", 1)),
            calendar_data_version=str(data.get("calendar_data_version", "hko-2026-2028-v1")),
            frame_id=str(data.get("frame_id", "")),
            sha256=str(data.get("sha256", "")),
            degraded_mode=bool(data.get("degraded_mode", False)),
            revision_note=str(data.get("revision_note", "")),
            created_at=str(data.get("created_at", "")),
        )


@dataclass
class DataSnapshot:
    """Typed external or calculated data snapshot with explicit freshness state."""

    value: Any
    unit: str = ""
    source: str = ""
    observed_at: str = ""
    fetched_at: str = ""
    expires_at: str = ""
    status: str = "unavailable"  # ok | stale | unavailable

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FrameManifest:
    """HTTP /v1/display/current.json contract payload."""

    schema_version: int
    frame_id: str
    theme_id: str
    image_url: str
    width: int
    height: int
    sha256: str
    generated_at: str
    next_poll_seconds: int
    night_paused: bool = False
    pinned: bool = False
    title: str = ""
    attribution: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RotationState:
    """Persistent curator state."""

    current_frame_id: str | None = None
    current_theme_id: str | None = None
    current_asset_id: str | None = None
    last_rotated_ts: float = 0.0
    pinned_frame_id: str | None = None
    daily_quote_date: str | None = None
    daily_quote_id: str | None = None
    shuffle_bag: list[str] = field(default_factory=list)
    sequential_index: int = 0
    frame_history: list[str] = field(default_factory=list)
