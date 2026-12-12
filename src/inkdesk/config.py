"""Configuration loader and path resolution for InkDesk."""

from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

THEME_IDS = (
    "dore",
    "sketchbook",
    "quotes",
    "curiosities",
    "grand_tour",
    "observatory",
    "tempus",
    "almanac",
    "briefing",
)

ART_THEME_IDS = ("dore", "sketchbook", "curiosities", "grand_tour")

DEFAULT_CONFIG: dict[str, Any] = {
    "timezone": "Europe/Rome",
    "locale": "en_GB",
    "city": {"name": "Bologna", "lat": 44.4949, "lon": 11.3426},
    "server": {
        "host": "127.0.0.1",
        "port": 8787,
        "require_read_auth": False,
        "read_token": "",
        "control_token": "",
        "lan_ips": ["192.168.1.100"],
    },
    "schedule": {
        "mode": "random",
        "rotation_interval_seconds": 3600,
        "client_poll_seconds": 300,
        "almanac_poll_seconds": 60,
        "night_pause_start": "23:00",
        "night_pause_end": "06:00",
    },
    "themes": {
        "dore": {"enabled": True, "weight": 24, "gray_profile": "contrast", "layout": "D1", "title": "THE DORÉ COLLECTION"},
        "sketchbook": {"enabled": True, "weight": 18, "gray_profile": "original_gray", "layout": "S1", "title": "FROM THE SKETCHBOOK"},
        "quotes": {"enabled": True, "weight": 16, "gray_profile": "original_gray", "layout": "Q1", "title": "A THOUGHT FOR TODAY"},
        "curiosities": {"enabled": True, "weight": 12, "gray_profile": "original_gray", "layout": "C1", "title": "CABINET OF CURIOSITIES"},
        "grand_tour": {"enabled": True, "weight": 12, "gray_profile": "contrast", "layout": "G1", "title": "THE GRAND TOUR"},
        "observatory": {"enabled": True, "weight": 8, "gray_profile": "contrast", "layout": "O2", "title": "THE OBSERVATORY"},
        "tempus": {"enabled": True, "weight": 6, "gray_profile": "original_gray", "layout": "A1", "title": "TEMPUS FUGIT"},
        "almanac": {"enabled": True, "weight": 8, "gray_profile": "original_gray", "layout": "A", "title": "THE DAILY ALMANAC"},
        "briefing": {"enabled": True, "weight": 4, "gray_profile": "original_gray", "layout": "default", "title": "THE DAILY DESK"},
    },
    "calendar": {"enabled": False, "source_path": "config/calendar_events.json"},
    "briefing": {"enabled": True, "source_path": "config/briefing.json"},
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = copy.deepcopy(val)
    return merged


@dataclass(frozen=True)
class InkDeskPaths:
    """Resolved directories and files for an InkDesk workspace."""

    root: Path
    config_file: Path
    data_dir: Path
    original_assets_dir: Path
    processed_assets_dir: Path
    db_path: Path
    runtime_dir: Path
    frames_dir: Path
    manifests_dir: Path
    current_manifest_path: Path
    samples_dir: Path
    logs_dir: Path

    @classmethod
    def from_root(cls, root: Path | str | None = None) -> "InkDeskPaths":
        if root is None:
            env_root = os.environ.get("INKDESK_ROOT")
            resolved = Path(env_root) if env_root else Path(__file__).resolve().parents[2]
        else:
            resolved = Path(root)
        resolved = resolved.resolve()

        config_file = resolved / "config" / "config.json"
        if not config_file.exists():
            example = resolved / "config" / "config.example.json"
            if example.exists():
                config_file = example

        data_dir = resolved / "data"
        runtime_dir = resolved / "runtime"
        return cls(
            root=resolved,
            config_file=config_file,
            data_dir=data_dir,
            original_assets_dir=data_dir / "assets" / "original",
            processed_assets_dir=data_dir / "assets" / "processed",
            db_path=data_dir / "catalog.sqlite",
            runtime_dir=runtime_dir,
            frames_dir=runtime_dir / "frames",
            manifests_dir=runtime_dir / "manifests",
            current_manifest_path=runtime_dir / "manifests" / "current.json",
            samples_dir=runtime_dir / "samples",
            logs_dir=runtime_dir / "logs",
        )

    def ensure_dirs(self) -> None:
        for path in (
            self.original_assets_dir,
            self.processed_assets_dir,
            self.frames_dir,
            self.manifests_dir,
            self.samples_dir,
            self.logs_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


def load_config(paths: InkDeskPaths | None = None) -> dict[str, Any]:
    """Load merged configuration dictionary."""
    resolved = paths or InkDeskPaths.from_root()
    if resolved.config_file.exists():
        raw = json.loads(resolved.config_file.read_text(encoding="utf-8"))
        return _deep_merge(DEFAULT_CONFIG, raw)
    return copy.deepcopy(DEFAULT_CONFIG)


def get_timezone(cfg: dict[str, Any]) -> ZoneInfo:
    """Return configured ZoneInfo object (default Europe/Rome)."""
    return ZoneInfo(cfg.get("timezone", "Europe/Rome"))
