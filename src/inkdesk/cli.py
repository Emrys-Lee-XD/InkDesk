"""Command-line interface for InkDesk."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from inkdesk.catalog import Catalog
from inkdesk.config import InkDeskPaths, THEME_IDS, migrate_config_file
from inkdesk.ingest import (
    import_local_image,
    ingest_default_collections,
    ingest_eastern_almanac_art,
    seed_quotes,
)
from inkdesk.serve import run_server
from inkdesk.service import InkDeskService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="inkdesk", description="InkDesk Private Gallery & Almanac")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Initialize directories, SQLite catalog, and verified quotes")

    ingest_p = sub.add_parser("ingest", help="Seed quotes and fetch public-domain museum collections")
    ingest_p.add_argument("--per-theme", type=int, default=6, help="Target artworks per theme")

    ingest_ea = sub.add_parser("ingest-eastern", help="Seed Eastern quotes and fetch verified PD/CC0 East Asian art")
    ingest_ea.add_argument("--count", type=int, default=48, help="Target approved eastern_almanac artworks")

    imp_p = sub.add_parser("import-local", help="Import a local image into the catalog")
    imp_p.add_argument("file", type=Path)
    imp_p.add_argument("--theme", choices=THEME_IDS, default="grand_tour")
    imp_p.add_argument("--title", required=True)
    imp_p.add_argument("--creator", default="Private Collection")
    imp_p.add_argument("--profile", choices=["original_gray", "contrast", "dither"], default="original_gray")

    samp_p = sub.add_parser("render-samples", help="Render 600x800 sample PNGs for all 9 themes")
    samp_p.add_argument("--offline", action="store_true", help="Skip live network API fetches")

    mig_p = sub.add_parser("migrate-config", help="Migrate legacy almanac config keys to eastern_almanac")
    mig_p.add_argument("--dry-run", action="store_true", help="Report changes without modifying config.json")

    pre_p = sub.add_parser("prerender-eastern", help="Pre-render upcoming Eastern Almanac daily pages")
    pre_p.add_argument("--days", type=int, default=30, help="Number of days ahead to pre-render")

    rev_p = sub.add_parser("revise-eastern", help="Create an audited new revision for a given Eastern Almanac date")
    rev_p.add_argument("--date", required=True, help="Display date YYYY-MM-DD")
    rev_p.add_argument("--art-id", default=None, help="Override approved artwork asset_id")
    rev_p.add_argument("--quote-id", default=None, help="Override approved quote asset_id")
    rev_p.add_argument("--note", default="", help="Audit note for the revision")

    sub.add_parser("status", help="Show catalog counts and current active frame manifest")
    sub.add_parser("next", help="Advance to the next curated frame")
    sub.add_parser("pin", help="Lock the current frame")
    sub.add_parser("unpin", help="Unlock the current frame")
    sub.add_parser("serve", help="Run the InkDesk Flask HTTP server")

    args = parser.parse_args(argv)
    paths = InkDeskPaths.from_root()
    paths.ensure_dirs()

    if args.command == "init":
        cat = Catalog(paths.db_path, root_dir=paths.root)
        q_count = seed_quotes(cat)
        print(f"Initialized SQLite catalog at {paths.db_path}; seeded {q_count} verified quotes.")
        return 0

    if args.command == "ingest":
        cat = Catalog(paths.db_path, root_dir=paths.root)
        res = ingest_default_collections(paths, cat, per_theme=args.per_theme)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.command == "ingest-eastern":
        cat = Catalog(paths.db_path, root_dir=paths.root)
        res = ingest_eastern_almanac_art(paths, cat, target=args.count)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.command == "import-local":
        cat = Catalog(paths.db_path, root_dir=paths.root)
        asset = import_local_image(
            paths, cat, args.file, args.theme, args.title, creator=args.creator, gray_profile=args.profile
        )
        print(f"Imported {asset.asset_id} -> {asset.path}")
        return 0

    if args.command == "render-samples":
        svc = InkDeskService(paths)
        written = svc.render_all_samples(allow_network=not args.offline)
        for p in written:
            print(f"Rendered {p}")
        return 0

    if args.command == "migrate-config":
        report = migrate_config_file(paths, dry_run=args.dry_run)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    if args.command == "prerender-eastern":
        svc = InkDeskService(paths)
        written = svc.pre_render_eastern_almanac(days=args.days)
        print(f"Pre-rendered {len(written)} Eastern Almanac frames.")
        return 0

    if args.command == "revise-eastern":
        svc = InkDeskService(paths)
        res = svc.revise_eastern_almanac(
            date.fromisoformat(args.date),
            art_override=args.art_id,
            quote_override=args.quote_id,
            revision_note=args.note,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.command == "status":
        svc = InkDeskService(paths)
        summary = svc.catalog.get_summary_counts()
        manifest = svc.get_current_manifest(allow_network=False)
        print(json.dumps({"catalog": summary, "current": manifest}, indent=2, ensure_ascii=False))
        return 0

    if args.command in ("next", "pin", "unpin"):
        svc = InkDeskService(paths)
        manifest = svc.control(args.command)
        print(json.dumps(manifest, indent=2, ensure_ascii=False))
        return 0

    if args.command == "serve":
        run_server()
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
