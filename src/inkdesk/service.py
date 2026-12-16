"""Atomic frame publishing, rotation lifecycle, and sample rendering service."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from inkdesk.catalog import Catalog
from inkdesk.config import InkDeskPaths, LEGACY_ALMANAC_IDS, THEME_IDS, get_timezone, load_config
from inkdesk.curate import (
    choose_next_theme,
    is_night_paused,
    seconds_until_night_pause_end,
    select_asset_for_theme,
)
from inkdesk.eastern_curator import curate_eastern_almanac_page
from inkdesk.imaging import CANVAS_HEIGHT, CANVAS_WIDTH, encode_png
from inkdesk.models import FrameManifest
from inkdesk.providers import build_data_snapshot
from inkdesk.render import render_theme


class InkDeskService:
    """Thread-safe service coordinating curation, rendering, and atomic manifest updates."""

    def __init__(self, paths: InkDeskPaths | None = None) -> None:
        self.paths = paths or InkDeskPaths.from_root()
        self.paths.ensure_dirs()
        self.cfg = load_config(self.paths)
        self.catalog = Catalog(self.paths.db_path, root_dir=self.paths.root)
        self._lock = threading.Lock()

    def reload_config(self) -> None:
        self.cfg = load_config(self.paths)

    def _now(self) -> datetime:
        return datetime.now(get_timezone(self.cfg))

    def _normalize_theme_id(self, theme_id: str | None) -> str | None:
        if theme_id in LEGACY_ALMANAC_IDS:
            return "eastern_almanac"
        return theme_id

    def _next_poll_seconds(
        self,
        theme_id: str,
        night_paused: bool,
        now: datetime | None = None,
    ) -> int:
        sched = self.cfg.get("schedule", {})
        if night_paused:
            cur_now = now or self._now()
            remaining = seconds_until_night_pause_end(cur_now, self.cfg)
            if remaining is not None:
                night_cap = int(sched.get("night_poll_seconds", 0) or 0)
                if night_cap > 0:
                    remaining = min(remaining, night_cap)
                return max(60, min(43200, remaining))
            return max(int(sched.get("client_poll_seconds", 300)), 3600)
        return int(sched.get("client_poll_seconds", 300))

    def _atomic_write_bytes(self, target: Path, data: bytes) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f".{target.name}.tmp")
        tmp.write_bytes(data)
        os.replace(tmp, target)

    def _prune_old_frames(self, keep: int = 40) -> None:
        frames = sorted(
            self.paths.frames_dir.glob("*.png"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        pinned = self.catalog.get_state("pinned_frame_id")
        current = self.catalog.get_state("current_frame_id")
        protected = self.catalog.get_protected_daily_frame_ids()
        for old in frames[keep:]:
            fid = old.stem
            if fid in (pinned, current) or fid in protected:
                continue
            old.unlink(missing_ok=True)

    def _read_manifest_disk(self) -> dict[str, Any] | None:
        if not self.paths.current_manifest_path.is_file():
            return None
        try:
            data = json.loads(self.paths.current_manifest_path.read_text(encoding="utf-8"))
            frame_file = self.paths.frames_dir / f"{data['frame_id']}.png"
            if frame_file.is_file() and frame_file.stat().st_size > 0:
                return data
        except Exception:
            return None
        return None

    def _prepare_eastern_bundle(
        self,
        display_date: date,
        *,
        force_revision: bool = False,
        art_override: str | None = None,
        quote_override: str | None = None,
        revision_note: str = "",
    ) -> dict[str, Any]:
        tz_name = str(
            self.cfg.get("themes", {}).get("eastern_almanac", {}).get("timezone")
            or self.cfg.get("timezone", "Europe/Rome")
        )
        page, art_asset, quote = curate_eastern_almanac_page(
            self.catalog,
            self.cfg,
            display_date,
            tz_name,
            force_revision=force_revision,
            art_override=art_override,
            quote_override=quote_override,
            revision_note=revision_note,
        )
        art_path = (
            self.catalog.resolve_asset_path(art_asset.path)
            if art_asset is not None and art_asset.path
            else None
        )
        return {
            "page": page,
            "art_asset": art_asset,
            "quote": quote,
            "art_path": art_path,
        }

    def _publish_frame(
        self,
        theme_id: str,
        asset: Any,
        now: datetime,
        snapshot: dict[str, Any],
        update_rotation_ts: bool,
        cycle_reset: bool = False,
        record_hist: bool = True,
        layout_override: str | None = None,
    ) -> dict[str, Any]:
        theme_id = self._normalize_theme_id(theme_id) or "eastern_almanac"
        theme_cfg = dict(self.cfg.get("themes", {}).get(theme_id, {}))
        theme_cfg["root_dir"] = str(self.paths.root)
        if layout_override:
            theme_cfg["layout"] = layout_override

        eastern_page = None
        if theme_id == "eastern_almanac":
            if not (isinstance(asset, dict) and "page" in asset):
                asset = self._prepare_eastern_bundle(now.date())
            eastern_page = asset["page"]

        img, meta = render_theme(
            theme_id=theme_id,
            asset=asset,
            now=now,
            locale=self.cfg.get("locale", "en_GB"),
            canvas=(CANVAS_WIDTH, CANVAS_HEIGHT),
            theme_config=theme_cfg,
            data_snapshot=snapshot,
        )
        png_bytes = encode_png(img)
        sha256 = hashlib.sha256(png_bytes).hexdigest()

        if eastern_page is not None:
            compact_date = eastern_page.display_date.replace("-", "")
            frame_id = f"ea_{compact_date}_r{eastern_page.content_revision}_{sha256[:8]}"
            frame_path = self.paths.frames_dir / f"{frame_id}.png"
            if not frame_path.is_file() or hashlib.sha256(frame_path.read_bytes()).hexdigest() != sha256:
                self._atomic_write_bytes(frame_path, png_bytes)
            eastern_page.frame_id = frame_id
            eastern_page.sha256 = sha256
            eastern_page.layout_id = str(meta.get("layout", eastern_page.layout_id))
            self.catalog.save_daily_page(eastern_page)
        else:
            stamp = now.strftime("%Y%m%d_%H%M%S")
            frame_id = f"{stamp}_{theme_id}_{sha256[:8]}"
            frame_path = self.paths.frames_dir / f"{frame_id}.png"
            self._atomic_write_bytes(frame_path, png_bytes)

        night_paused = is_night_paused(now, self.cfg)
        pinned = self.catalog.get_state("pinned_frame_id") == frame_id
        manifest = FrameManifest(
            schema_version=1,
            frame_id=frame_id,
            theme_id=theme_id,
            image_url=f"/v1/frames/{frame_id}.png",
            width=CANVAS_WIDTH,
            height=CANVAS_HEIGHT,
            sha256=sha256,
            generated_at=now.isoformat(timespec="seconds"),
            next_poll_seconds=self._next_poll_seconds(theme_id, night_paused, now=now),
            night_paused=night_paused,
            pinned=pinned,
            title=str(meta.get("title") or theme_id),
            attribution=str(meta.get("attribution") or ""),
        ).to_dict()

        self._atomic_write_bytes(
            self.paths.current_manifest_path,
            json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        )

        self.catalog.set_state("current_frame_id", frame_id)
        self.catalog.set_state("current_theme_id", theme_id)
        self.catalog.set_state("current_minute_key", now.strftime("%Y%m%d_%H%M"))
        if eastern_page is not None:
            asset_id = f"eastern_almanac_{eastern_page.display_date}_r{eastern_page.content_revision}"
        else:
            asset_id = getattr(asset, "asset_id", meta.get("asset_id", theme_id))
        self.catalog.set_state("current_asset_id", asset_id)
        if update_rotation_ts:
            self.catalog.set_state("last_rotated_ts", now.timestamp())

        if record_hist:
            self.catalog.record_history(
                theme_id=theme_id,
                asset_id=str(asset_id),
                frame_id=frame_id,
                shown_at=now.isoformat(timespec="seconds"),
                cycle_reset=cycle_reset,
            )
            hist_entries: list[Any] = self.catalog.get_state("frame_history", [])
            hist_entries.append(
                {
                    "frame_id": frame_id,
                    "theme_id": theme_id,
                    "asset_id": str(asset_id),
                    "title": manifest["title"],
                    "attribution": manifest["attribution"],
                    "sha256": sha256,
                    "generated_at": manifest["generated_at"],
                }
            )
            self.catalog.set_state("frame_history", hist_entries[-30:])

        self._prune_old_frames()
        return manifest

    def _normalize_history_entry(self, entry: Any) -> dict[str, str]:
        if isinstance(entry, dict) and "frame_id" in entry:
            tid = self._normalize_theme_id(str(entry.get("theme_id") or "dore")) or "dore"
            return {
                "frame_id": str(entry["frame_id"]),
                "theme_id": tid,
                "asset_id": str(entry.get("asset_id") or entry["frame_id"]),
                "title": str(entry.get("title") or tid),
                "attribution": str(entry.get("attribution") or ""),
            }
        fid = str(entry)
        inferred_theme = "dore"
        for tid in sorted(THEME_IDS, key=len, reverse=True):
            if f"_{tid}_" in fid:
                inferred_theme = tid
                break
        return {
            "frame_id": fid,
            "theme_id": inferred_theme,
            "asset_id": inferred_theme,
            "title": inferred_theme,
            "attribution": "",
        }

    def get_current_manifest(self, allow_network: bool = True, now: datetime | None = None) -> dict[str, Any]:
        """Return active frame manifest, rotating when due."""
        with self._lock:
            return self._get_current_manifest_locked(allow_network=allow_network, now=now)

    def _get_current_manifest_locked(self, allow_network: bool = True, now: datetime | None = None) -> dict[str, Any]:
        """Internal manifest getter; caller MUST already hold self._lock."""
        self.reload_config()
        cur_now = now or self._now()
        manifest = self._read_manifest_disk()
        night_paused = is_night_paused(cur_now, self.cfg)
        pinned_id = self.catalog.get_state("pinned_frame_id")

        if night_paused and manifest is not None:
            night_poll = self._next_poll_seconds(manifest["theme_id"], True, now=cur_now)
            if not manifest.get("night_paused") or manifest.get("next_poll_seconds") != night_poll:
                manifest["night_paused"] = True
                manifest["next_poll_seconds"] = night_poll
                self._atomic_write_bytes(
                    self.paths.current_manifest_path,
                    json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
                )
            return manifest

        if pinned_id and manifest is not None and manifest.get("frame_id") == pinned_id:
            day_poll = self._next_poll_seconds(manifest["theme_id"], False)
            if manifest.get("night_paused") or not manifest.get("pinned") or manifest.get("next_poll_seconds") != day_poll:
                manifest["night_paused"] = False
                manifest["pinned"] = True
                manifest["next_poll_seconds"] = day_poll
                self._atomic_write_bytes(
                    self.paths.current_manifest_path,
                    json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
                )
            return manifest

        sched = self.cfg.get("schedule", {})
        rot_interval = int(sched.get("rotation_interval_seconds", 3600))
        last_ts = float(self.catalog.get_state("last_rotated_ts", 0.0) or 0.0)
        elapsed = cur_now.timestamp() - last_ts

        if manifest is None or elapsed >= rot_interval or elapsed < 0:
            snapshot = build_data_snapshot(self.paths, self.catalog, self.cfg, now=cur_now, allow_network=allow_network)
            theme_id = choose_next_theme(self.catalog, self.cfg, cur_now, snapshot)
            asset, cycle_reset = select_asset_for_theme(self.catalog, theme_id, cur_now)
            if theme_id == "observatory" and asset is not None:
                layout_override = "O1"
            elif theme_id == "observatory":
                layout_override = "O2"
            else:
                layout_override = None
            return self._publish_frame(
                theme_id=theme_id,
                asset=asset,
                now=cur_now,
                snapshot=snapshot,
                update_rotation_ts=True,
                cycle_reset=cycle_reset,
                record_hist=True,
                layout_override=layout_override,
            )

        if manifest.get("night_paused"):
            manifest["night_paused"] = False
            manifest["next_poll_seconds"] = self._next_poll_seconds(manifest["theme_id"], False)
            self._atomic_write_bytes(
                self.paths.current_manifest_path,
                json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
            )
        return manifest

    def pre_render_eastern_almanac(
        self,
        days: int = 30,
        start_date: date | None = None,
    ) -> list[Path]:
        """Pre-render upcoming Eastern Almanac pages (default 30 days) with retention cleanup."""
        with self._lock:
            self.reload_config()
            base_date = start_date or self._now().date()
            theme_cfg = dict(self.cfg.get("themes", {}).get("eastern_almanac", {}))
            theme_cfg["root_dir"] = str(self.paths.root)
            written: list[Path] = []
            for offset in range(max(1, days)):
                d = base_date + timedelta(days=offset)
                bundle = self._prepare_eastern_bundle(d)
                page = bundle["page"]
                img, meta = render_theme(
                    theme_id="eastern_almanac",
                    asset=bundle,
                    now=datetime(d.year, d.month, d.day, 8, 0, tzinfo=get_timezone(self.cfg)),
                    locale=self.cfg.get("locale", "en_GB"),
                    canvas=(CANVAS_WIDTH, CANVAS_HEIGHT),
                    theme_config=theme_cfg,
                    data_snapshot={},
                )
                png_bytes = encode_png(img)
                sha256 = hashlib.sha256(png_bytes).hexdigest()
                compact_date = page.display_date.replace("-", "")
                frame_id = f"ea_{compact_date}_r{page.content_revision}_{sha256[:8]}"
                frame_path = self.paths.frames_dir / f"{frame_id}.png"
                if not frame_path.is_file() or hashlib.sha256(frame_path.read_bytes()).hexdigest() != sha256:
                    self._atomic_write_bytes(frame_path, png_bytes)
                page.frame_id = frame_id
                page.sha256 = sha256
                page.layout_id = str(meta.get("layout", page.layout_id))
                self.catalog.save_daily_page(page)
                written.append(frame_path)

            cutoff = (base_date - timedelta(days=7)).strftime("%Y%m%d")
            pinned = self.catalog.get_state("pinned_frame_id")
            current = self.catalog.get_state("current_frame_id")
            for p in self.paths.frames_dir.glob("ea_*.png"):
                parts = p.stem.split("_")
                if len(parts) >= 3 and len(parts[1]) == 8 and parts[1].isdigit() and parts[1] < cutoff:
                    if p.stem not in (pinned, current):
                        p.unlink(missing_ok=True)
            return written

    def revise_eastern_almanac(
        self,
        display_date: date,
        *,
        art_override: str | None = None,
        quote_override: str | None = None,
        revision_note: str = "",
    ) -> dict[str, Any]:
        """Create an audited new content_revision for display_date."""
        with self._lock:
            self.reload_config()
            bundle = self._prepare_eastern_bundle(
                display_date,
                force_revision=True,
                art_override=art_override,
                quote_override=quote_override,
                revision_note=revision_note or "manual revision",
            )
            cur_now = self._now()
            snapshot = build_data_snapshot(self.paths, self.catalog, self.cfg, now=cur_now, allow_network=False)
            if display_date == cur_now.date():
                self._publish_frame(
                    theme_id="eastern_almanac",
                    asset=bundle,
                    now=cur_now,
                    snapshot=snapshot,
                    update_rotation_ts=False,
                    record_hist=False,
                )
            return bundle["page"].to_dict()

    def control(
        self,
        action: str,
        theme_id: str | None = None,
        allow_network: bool = True,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Execute a control action: next, previous, refresh, pin, unpin, select_theme."""
        with self._lock:
            self.reload_config()
            cur_now = now or self._now()
            action = action.strip().lower()
            theme_id = self._normalize_theme_id(theme_id)

            if action == "pin":
                manifest = self._read_manifest_disk()
                if manifest:
                    self.catalog.set_state("pinned_frame_id", manifest["frame_id"])
                    manifest["pinned"] = True
                    self._atomic_write_bytes(
                        self.paths.current_manifest_path,
                        json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
                    )
                    return manifest
                raise ValueError("No active frame to pin")

            if action == "unpin":
                self.catalog.set_state("pinned_frame_id", None)
                manifest = self._read_manifest_disk()
                if manifest:
                    manifest["pinned"] = False
                    self._atomic_write_bytes(
                        self.paths.current_manifest_path,
                        json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
                    )
                    return manifest
                return self._get_current_manifest_locked(allow_network=allow_network, now=cur_now)

            if action == "previous":
                hist: list[Any] = self.catalog.get_state("frame_history", [])
                cur_id = self.catalog.get_state("current_frame_id")
                while hist and self._normalize_history_entry(hist[-1])["frame_id"] == cur_id:
                    hist.pop()
                while hist:
                    raw_entry = hist.pop()
                    entry = self._normalize_history_entry(raw_entry)
                    prev_id = entry["frame_id"]
                    prev_file = self.paths.frames_dir / f"{prev_id}.png"
                    if prev_file.is_file() and prev_file.stat().st_size > 0:
                        prev_theme = entry["theme_id"]
                        prev_asset_id = entry["asset_id"]
                        self.catalog.set_state("pinned_frame_id", None)
                        self.catalog.set_state("frame_history", hist + [entry])
                        self.catalog.set_state("current_frame_id", prev_id)
                        self.catalog.set_state("current_theme_id", prev_theme)
                        self.catalog.set_state("current_asset_id", prev_asset_id)
                        self.catalog.set_state("current_minute_key", cur_now.strftime("%Y%m%d_%H%M"))
                        png_bytes = prev_file.read_bytes()
                        sha = hashlib.sha256(png_bytes).hexdigest()
                        manifest = FrameManifest(
                            schema_version=1,
                            frame_id=prev_id,
                            theme_id=prev_theme,
                            image_url=f"/v1/frames/{prev_id}.png",
                            width=CANVAS_WIDTH,
                            height=CANVAS_HEIGHT,
                            sha256=sha,
                            generated_at=cur_now.isoformat(timespec="seconds"),
                            next_poll_seconds=self._next_poll_seconds(
                                prev_theme,
                                is_night_paused(cur_now, self.cfg),
                                now=cur_now,
                            ),
                            night_paused=is_night_paused(cur_now, self.cfg),
                            pinned=False,
                            title=entry["title"],
                            attribution=entry["attribution"],
                        ).to_dict()
                        self._atomic_write_bytes(
                            self.paths.current_manifest_path,
                            json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
                        )
                        return manifest
                action = "next"

            if action == "refresh":
                self.catalog.set_state("pinned_frame_id", None)
                cur_theme = self._normalize_theme_id(self.catalog.get_state("current_theme_id")) or "eastern_almanac"
                theme_id = cur_theme
                action = "select_theme"

            if action in ("next", "select_theme"):
                self.catalog.set_state("pinned_frame_id", None)
                snapshot = build_data_snapshot(self.paths, self.catalog, self.cfg, now=cur_now, allow_network=allow_network)
                if action == "select_theme" and theme_id in THEME_IDS:
                    chosen_theme = theme_id
                else:
                    chosen_theme = choose_next_theme(self.catalog, self.cfg, cur_now, snapshot)

                if chosen_theme == "eastern_almanac":
                    asset = self._prepare_eastern_bundle(cur_now.date())
                    cycle_reset = False
                    layout_override = None
                else:
                    asset, cycle_reset = select_asset_for_theme(self.catalog, chosen_theme, cur_now)
                    if chosen_theme == "observatory" and asset is not None:
                        layout_override = "O1"
                    elif chosen_theme == "observatory":
                        layout_override = "O2"
                    else:
                        layout_override = None
                return self._publish_frame(
                    theme_id=chosen_theme,
                    asset=asset,
                    now=cur_now,
                    snapshot=snapshot,
                    update_rotation_ts=True,
                    cycle_reset=cycle_reset,
                    record_hist=True,
                    layout_override=layout_override,
                )

            raise ValueError(f"Unsupported control action: {action!r}")

    def render_theme_preview(
        self,
        theme_id: str,
        allow_network: bool = True,
        layout_override: str | None = None,
        asset_override: Any = None,
    ) -> bytes:
        """Render a standalone 600x800 PNG preview for any of the 9 themes without altering rotation state."""
        theme_id = self._normalize_theme_id(theme_id) or theme_id
        cur_now = self._now()
        snapshot = build_data_snapshot(self.paths, self.catalog, self.cfg, now=cur_now, allow_network=allow_network)

        asset = asset_override
        if asset is None:
            if theme_id == "eastern_almanac":
                asset = self._prepare_eastern_bundle(cur_now.date())
            elif theme_id == "quotes":
                quotes = self.catalog.get_approved_quotes()
                if layout_override == "Q2":
                    asset = next((q for q in quotes if q.language.startswith("zh")), quotes[0] if quotes else None)
                elif layout_override == "Q1":
                    asset = next((q for q in quotes if not q.language.startswith("zh")), quotes[0] if quotes else None)
                else:
                    asset = quotes[0] if quotes else None
            elif theme_id in ("dore", "sketchbook", "curiosities", "grand_tour"):
                assets = self.catalog.get_approved_assets(theme_id)
                asset = assets[0] if assets else None
            elif theme_id == "observatory" and layout_override == "O1":
                assets = self.catalog.get_approved_assets("observatory")
                asset = assets[0] if assets else None
            elif theme_id == "briefing" and not snapshot.get("briefing"):
                ex = self.paths.root / "config" / "briefing.example.json"
                if ex.is_file():
                    snapshot["briefing"] = json.loads(ex.read_text(encoding="utf-8"))

        theme_cfg = dict(self.cfg.get("themes", {}).get(theme_id, {}))
        theme_cfg["root_dir"] = str(self.paths.root)
        if layout_override:
            theme_cfg["layout"] = layout_override

        img, _ = render_theme(
            theme_id=theme_id,
            asset=asset,
            now=cur_now,
            locale=self.cfg.get("locale", "en_GB"),
            canvas=(CANVAS_WIDTH, CANVAS_HEIGHT),
            theme_config=theme_cfg,
            data_snapshot=snapshot,
        )
        return encode_png(img)

    def render_all_samples(self, allow_network: bool = True) -> list[Path]:
        """Generate sample PNGs for all 9 themes (plus Q2 Chinese vertical) in runtime/samples/."""
        written: list[Path] = []
        samples: list[tuple[str, str, str | None]] = [
            ("01_dore.png", "dore", None),
            ("02_sketchbook.png", "sketchbook", None),
            ("03_quotes_en.png", "quotes", "Q1"),
            ("03b_quotes_zh_vertical.png", "quotes", "Q2"),
            ("04_curiosities.png", "curiosities", None),
            ("05_grand_tour.png", "grand_tour", None),
            ("06_observatory_moon.png", "observatory", "O2"),
            ("07_tempus_dots.png", "tempus", "A1"),
            ("08_eastern_almanac.png", "eastern_almanac", "E01"),
            ("09_briefing.png", "briefing", None),
        ]
        for filename, tid, layout in samples:
            try:
                png_bytes = self.render_theme_preview(tid, allow_network=allow_network, layout_override=layout)
                out = self.paths.samples_dir / filename
                out.write_bytes(png_bytes)
                written.append(out)
            except Exception as exc:
                print(f"[warn] skipped sample {filename}: {exc}")
        return written
