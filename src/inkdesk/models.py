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
