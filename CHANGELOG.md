# Changelog

## [0.2.0] - 2026-12-16 (INKDESK-CR-003)

### Added
- **The Eastern Almanac (`eastern_almanac` · 歲時清賞)** replacing `almanac`.
- Offline Hong Kong Observatory Gregorian-Lunar calendar table (`2026–2028`, `src/inkdesk/data/hko_calendar_2026_2028.json`) and lookup module `src/inkdesk/eastern_calendar.py`.
- 62 verified public-domain classical Chinese quotes (`src/inkdesk/eastern_quotes.py`) and 48 verified PD/CC0 East Asian museum artworks (`docs/eastern_almanac_assets_manifest.json`).
- Daily stable curator (`src/inkdesk/eastern_curator.py`), pure 600×800 E01/E03 renderer (`src/inkdesk/render/eastern_almanac.py`), 30-day pre-renderer, and audited revision CLI (`migrate-config`, `ingest-eastern`, `prerender-eastern`, `revise-eastern`).

### Changed
- `config.py`: Idempotent migration from `almanac` / `daily_almanac` to `eastern_almanac` with automatic backup (`config.json.pre-cr003.bak`).
- `catalog.py` / `models.py`: Added `daily_calendar_pages` table and backward-compatible metadata columns (`dynasty`, `tags`, `solar_terms`, `festivals`, `crop_note`).
- `service.py`: Deterministic daily frame IDs (`ea_YYYYMMDD_rN_<hash>`) and standard polling interval (removed per-minute Almanac tick).

### Removed
- Legacy `almanac` renderer (`src/inkdesk/render/almanac.py`), `config/calendar_events.example.json`, `schedule.almanac_poll_seconds`, and external weather/AQI/ECB FX/local calendar providers from `providers.py`.
