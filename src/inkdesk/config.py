"""Configuration loader, migration, and path resolution for InkDesk."""

from __future__ import annotations

import copy
import json
import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

LOGGER = logging.getLogger(__name__)

THEME_IDS = (
    "dore",
    "sketchbook",
    "quotes",
    "curiosities",
    "grand_tour",
    "observatory",
    "tempus",
    "eastern_almanac",
    "briefing",
)

ART_THEME_IDS = ("dore", "sketchbook", "curiosities", "grand_tour")

LEGACY_ALMANAC_IDS = ("almanac", "daily_almanac")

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
        "public_urls": [],
    },
    "schedule": {
        "mode": "random",
        "rotation_interval_seconds": 3600,
        "client_poll_seconds": 300,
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
        "eastern_almanac": {
            "enabled": True,
            "weight": 8,
            "gray_profile": "original_gray",
            "layout": "E01",
            "title": "歲時清賞",
            "locale": "zh-Hant",
            "timezone": "Europe/Rome",
            "calendar_basis": "chinese_civil_date_utc8",
            "show_lunar": True,
            "show_ganzhi_year": True,
            "show_solar_terms": True,
            "show_festivals": True,
            "update_policy": "daily",
            "pre_render_days": 30,
            "artwork_repeat_days": 30,
            "quote_repeat_days": 60,
        },
        "briefing": {"enabled": True, "weight": 4, "gray_profile": "original_gray", "layout": "default", "title": "THE DAILY DESK"},
    },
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


def migrate_config_dict(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Idempotently migrate legacy almanac/daily_almanac config keys to eastern_almanac."""
    migrated = copy.deepcopy(raw)
    changes: list[str] = []

    themes = migrated.get("themes")
    if isinstance(themes, dict):
        has_new = "eastern_almanac" in themes and isinstance(themes["eastern_almanac"], dict)
        legacy_entries = [(k, themes[k]) for k in LEGACY_ALMANAC_IDS if k in themes]

        if legacy_entries:
            new_theme = copy.deepcopy(DEFAULT_CONFIG["themes"]["eastern_almanac"])
            if has_new:
                new_theme.update(copy.deepcopy(themes["eastern_almanac"]))
                for leg_id, _ in legacy_entries:
                    LOGGER.warning(
                        "Config contains both %r and 'eastern_almanac'; keeping explicit 'eastern_almanac'",
                        leg_id,
                    )
                    changes.append(f"conflict:{leg_id}->eastern_almanac(explicit-wins)")
            else:
                # Inherit enabled & weight from legacy entry
                for leg_id, leg_cfg in legacy_entries:
                    if isinstance(leg_cfg, dict):
                        if "enabled" in leg_cfg:
                            new_theme["enabled"] = bool(leg_cfg["enabled"])
                        if "weight" in leg_cfg:
                            new_theme["weight"] = int(leg_cfg["weight"])
                    changes.append(f"migrated_theme:{leg_id}->eastern_almanac")
            themes["eastern_almanac"] = new_theme
            for leg_id, _ in legacy_entries:
                del themes[leg_id]

    sched = migrated.get("schedule")
    if isinstance(sched, dict) and "almanac_poll_seconds" in sched:
        del sched["almanac_poll_seconds"]
        changes.append("removed:schedule.almanac_poll_seconds")

    if "calendar" in migrated:
        del migrated["calendar"]
        changes.append("removed:calendar")

    return migrated, changes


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
    """Load merged configuration dictionary with automatic in-memory legacy migration."""
    resolved = paths or InkDeskPaths.from_root()
    if resolved.config_file.exists():
        raw = json.loads(resolved.config_file.read_text(encoding="utf-8"))
        migrated, _ = migrate_config_dict(raw)
        return _deep_merge(DEFAULT_CONFIG, migrated)
    return copy.deepcopy(DEFAULT_CONFIG)


def migrate_config_file(
    paths: InkDeskPaths | None = None,
    *,
    dry_run: bool = False,
    backup: bool = True,
) -> dict[str, Any]:
    """Migrate config/config.json on disk idempotently with backup and dry-run support."""
    resolved = paths or InkDeskPaths.from_root()
    target = resolved.root / "config" / "config.json"
    if not target.exists():
        return {"config_path": str(target), "exists": False, "changed": False, "changes": [], "backup_path": None}

    raw = json.loads(target.read_text(encoding="utf-8"))
    migrated, changes = migrate_config_dict(raw)
    changed = bool(changes) or (migrated != raw)
    backup_path: str | None = None

    if changed and not dry_run:
        if backup:
            bak = target.with_name("config.json.pre-cr003.bak")
            if not bak.exists():
                shutil.copy2(target, bak)
            backup_path = str(bak)
        tmp = target.with_name(".config.json.tmp")
        tmp.write_text(json.dumps(migrated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, target)

    return {
        "config_path": str(target),
        "exists": True,
        "changed": changed,
        "dry_run": dry_run,
        "changes": changes,
        "backup_path": backup_path,
    }


def get_timezone(cfg: dict[str, Any]) -> ZoneInfo:
    """Return configured ZoneInfo object (default Europe/Rome)."""
    return ZoneInfo(cfg.get("timezone", "Europe/Rome"))
