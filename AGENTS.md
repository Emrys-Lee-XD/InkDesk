# InkDesk Agent Instructions

1. Follow `docs/PROJECT_PLAN.zh-CN.md` and `docs/INKDESK_CR003_EASTERN_ALMANAC_PROJECT.md` (which supersedes T08 Daily Almanac) as the specification.
2. Target device: Kindle Basic 8th Gen (`SY69JL` / `KT3` / `eanab_heisenberg`), `600×800` portrait 8-bit grayscale (`L`).
3. Keep strict separation between Mac server (curation, rendering, networking, SQLite, secrets) and Kindle thin client (POSIX `/bin/sh` + FBInk, manifest polling, SHA-256/PNG verification, local offline fallback cache).
4. Pure rendering rule: Theme renderers accept `(theme_id, asset, now, locale, canvas, theme_config, data_snapshot)` and must NEVER perform network I/O or read secrets. Art/literature pages (T01–T07) must NOT render clocks, weather bars, CPU/RAM stats, or device status.
5. Rights & provenance rule: Only `approved` assets with verified `public_domain`, `cc0`, `cc_by`, or `user_private` status may enter rotation. Never fabricate citations, dates, lunar/solar-term data, or museum provenance.
6. Verify changes with `pytest -v` and `inkdesk render-samples`. Never present simulator/macOS output as live Kindle hardware verification.
