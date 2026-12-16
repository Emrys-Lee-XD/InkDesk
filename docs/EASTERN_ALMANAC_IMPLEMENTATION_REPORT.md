# InkDesk · 歲時清賞（The Eastern Almanac）实施报告

- **需求编号**：`INKDESK-CR-003`
- **日期**：2026-12-16
- **状态**：代码、离线历法、素材入库、单元测试、600×800 模拟器预览已完成；**模拟器通过 / 实机未验证**（未重启 Mac 服务，未向 Kindle 部署）

---

## 1. EA-00 仓库只读审计摘要

1. **旧模块实际 ID**：旧日常信息模块在仓库中注册为 `almanac`（并非 `daily_almanac`），位于：
   - `src/inkdesk/config.py`（`THEME_IDS`、`schedule.almanac_poll_seconds`、`calendar`）
   - `src/inkdesk/render/almanac.py`（`render_almanac`）
   - `src/inkdesk/render/__init__.py`、`src/inkdesk/curate.py`、`src/inkdesk/service.py`（含每分钟刷新 `current_minute_key` 与 `almanac_poll_seconds = 60`）
   - `src/inkdesk/providers.py`（Open-Meteo 天气/AQI、ECB EUR/CNY、本地日程 `calendar_events.json`）
   - `config/calendar_events.example.json`
2. **共享依赖保留**：`observatory`（O2 月相计算 `compute_moon_phase`）与 `briefing`（`load_local_briefing`）仍依赖 `providers.py`，因此仅移除旧 Almanac 专属外部 API 与本地日程逻辑，保留 `compute_moon_phase` 与 `load_local_briefing`。
3. **字体核验**：macOS 系统字体 `/System/Library/Fonts/Supplemental/Songti.ttc`（index 4 `STSong Regular`、index 2 `Songti TC Bold`）已实测完整覆盖繁体中文、简体中文、干支、节气、数字「〇一二…三十」及古典标点，缺字数为 `0`。

---

## 2. 实际变更文件清单

### 新增文件
- `scripts/build_hko_calendar.py` — 下载并编译香港天文台 2025–2028 年公农历对照表
- `src/inkdesk/data/hko_calendar_2026_2028.json` — 离线历法数据表（2026–2028 共 1,096 天）
- `src/inkdesk/eastern_calendar.py` — 离线公农历查询、中文数字与繁简转换（仅用于 UI/历法字段，不改写引文原文）
- `src/inkdesk/eastern_quotes.py` — 62 条已核实出处与底本的公共领域古典中文引言
- `src/inkdesk/eastern_curator.py` — 每日稳定选品（节庆 > 当日节气 > 当前节气 > 季节 > 通用，30/60 天去重，同日不变）
- `src/inkdesk/render/eastern_almanac.py` — 600×800 E01 标准版式与 E03 无画作纯文字降级渲染器
- `tests/test_eastern_calendar.py` — 历法全量不变量、闰月/除夕小月/夏令时/超范围降级测试
- `tests/test_eastern_almanac.py` — 幂等迁移、同日不可变性、人工修订、版权过滤与 E03 降级测试
- `docs/eastern_almanac_assets_manifest.json` — 48 件书画与 62 条引文的完整授权与 SHA-256 清单
- `docs/previews/eastern_almanac/` — 8 张边界样图 PNG、`contact_sheet.png` 及说明
- `docs/INKDESK_CR003_EASTERN_ALMANAC_PROJECT.md` — 需求基线存档
- `docs/EASTERN_ALMANAC_IMPLEMENTATION_REPORT.md` — 本实施报告
- `CHANGELOG.md` — 变更日志

### 修改文件
- `pyproject.toml` — 打包包含 `inkdesk/data/*.json`
- `src/inkdesk/models.py` — `Asset`/`Quote` 新增向后兼容字段，新增 `DailyCalendarPage`
- `src/inkdesk/catalog.py` — SQLite 自动增量迁移列、新增 `daily_calendar_pages` 表与日历页查询/保护接口
- `src/inkdesk/ingest.py` — 修复 Met API `v1.1/search` 端点，新增 `ingest_eastern_almanac_art`
- `src/inkdesk/config.py` — 替换 `almanac` -> `eastern_almanac`，新增幂等 `migrate_config_dict` / `migrate_config_file`
- `src/inkdesk/providers.py` — 移除天气、AQI、ECB 汇率、本地日程，实现零外网依赖的 `build_data_snapshot`
- `src/inkdesk/curate.py` — 调度器主题 ID 更新为 `eastern_almanac`
- `src/inkdesk/render/__init__.py` — 替换为 `eastern_almanac` 渲染分发
- `src/inkdesk/service.py` — 移除每分钟刷屏逻辑，新增 `ea_YYYYMMDD_rN_<hash>` 确定性帧、30 天预渲染与人工修订接口
- `src/inkdesk/cli.py` — 新增 `ingest-eastern`、`migrate-config`、`prerender-eastern`、`revise-eastern` 命令
- `config/config.example.json`、`config/config.json`（已备份 `config/config.json.pre-cr003.bak`）
- `tests/test_providers.py`、`tests/test_render.py`、`tests/test_service.py`
- `README.md`、`AGENTS.md`

### 删除文件
- `src/inkdesk/render/almanac.py`
- `config/calendar_events.example.json`

---

## 3. 历法口径与交叉验证记录

- **公历日界**：`display_date` 取自 `ZoneInfo("Europe/Rome")` 当前日期。
- **农历口径**：`calendar_basis = "chinese_civil_date_utc8"`，直接以同一公历年月日查询中国传统民用历法对照表，避免意大利下午提前跨入北京时间次日。
- **数据来源**：香港天文台官方 UTF-8 公农历对照表（`T2025c.txt`、`T2026c.txt`、`T2027c.txt`、`T2028c.txt`），编译至 `src/inkdesk/data/hko_calendar_2026_2028.json`（`hko-2026-2028-v1`）。
- **验证结论**：
  - 2026–2028 共 1,096 天逐日校验无间断，星期与 Python `date.weekday()` 100% 一致，每年 24 节气齐全，农历月长仅含 29/30。
  - 干支年严格于正月初一更换（如 2026-02-04 立春仍为 `乙巳`，2026-02-17 春节切换为 `丙午`）。
  - 除夕按次日为正月初一判定（如 2026-02-16 腊月廿九小月除夕）。
  - 2028-02-29 闰日及 2028-06-23 閏五月初一验证通过；超出 2026–2028 范围自动隐藏未核验农历字段并记录告警。

---

## 4. 素材批准数量与审核记录

- **已批准东方书画**：`48` 件（来自 The Metropolitan Museum of Art Department of Asian Art `isPublicDomain=true` 与 Art Institute of Chicago `is_public_domain=true`，均经本地下载校验与 SHA-256 去重，详见 `docs/eastern_almanac_assets_manifest.json`）。
- **已核实古典引文**：`62` 条（覆盖四季、核心节气与 8 大传统节日，均注明作者与篇章出处，Public Domain）。
- **拦截/跳过未授权素材**：`15` 条来自 Met/AIC 的候选条目因 `isPublicDomain != true` 或缺失 `image_id` 被拒绝入库（记录于抓取日志 `pending_skipped`）。

---

## 5. 测试与视觉预览结果

- **自动化测试**：`.venv/bin/pytest -v` -> **35 passed in 4.99s**（覆盖原有全部基线测试 + 新增历法/配置迁移/同日不变性/版权过滤/E03 降级测试）。
- **9 主题离线样图**：`.venv/bin/inkdesk render-samples --offline` -> 全部 10 张 PNG（含 `08_eastern_almanac.png`）渲染成功，其他主题行为不受影响。
- **8 张边界样图与拼版**：已生成于 `docs/previews/eastern_almanac/` 并人工核验 `contact_sheet.png` 与 `01_winter_ordinary_2026-12-16.png`：
  - `01_winter_ordinary_2026-12-16.png`（普通冬日）
  - `02_spring_landscape_qingming_2026-04-05.png`（春日清明）
  - `03_summer_flower_bird_solstice_2026-06-21.png`（夏日夏至）
  - `04_autumn_long_title_midautumn_2026-09-25.png`（秋日中秋 + 长题名截断保护）
  - `05_leap_month_2028-06-23.png`（2028 閏五月初一）
  - `06_chuxi_small_month_2026-02-16.png`（小月腊月廿九除夕）
  - `07_degraded_no_artwork_2026-11-07.png`（E03 无画作纯文字降级）
  - `08_calligraphy_light_ink_2026-01-20.png`（书法大寒）

---

## 6. 迁移与回滚方法

- **配置迁移**（已执行，幂等）：
  - `inkdesk migrate-config --dry-run` / `inkdesk migrate-config`
  - 原 `config/config.json` 已自动备份为 `config/config.json.pre-cr003.bak`。
- **回滚步骤**（若需退回旧版代码）：
  1. `cp config/config.json.pre-cr003.bak config/config.json`
  2. `git checkout <old-commit>` 恢复旧代码并重启服务。

---

## 7. 未验证项与下一步

- **未验证项**：按 CR-003 约束，本次**未重启 Mac 运行中服务**，也**未在 Kindle 实机刷新验证**（仅完成 600×800 模拟器与自动化测试）。
- **下一步（待用户确认后执行）**：
  1. 在 Mac 上运行 `.venv/bin/inkdesk prerender-eastern --days 30`（可选预渲染未来 30 天）
  2. 重启服务：`launchctl kickstart -k gui/$(id -u)/com.inkdesk.server`
  3. 通过浏览器 `http://127.0.0.1:8787/preview` 切换 `eastern_almanac` 并实拍 Kindle 确认 167 PPI 实际观感。
