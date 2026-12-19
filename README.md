# InkDesk

> **A Private Gallery & Almanac.** 将闲置的电子墨水屏 Kindle（如 Kindle Basic 8 / SY69JL）改造为一台安静、经过策展的 600×800 桌面私人美术馆与生活年鉴。

![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)
[![CI](https://github.com/Emrys-Lee-XD/InkDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/Emrys-Lee-XD/InkDesk/actions/workflows/ci.yml)

---

## 核心理念与架构

InkDesk 将 **计算与策展** 留在局域网主机（Mac / Linux / Raspberry Pi），让老旧 Kindle 只做薄显示终端：

```text
[Museum APIs / Public-Domain Texts / Offline HKO Calendar]
                          │
   [Ingest & Rights Filter] ─▶ [SQLite Catalog & Curator] ─▶ [Pillow 600×800 Renderer]
                                                                       │
                                           Atomic Manifest + PNG (/v1/display/current.json)
                                                                       │
                                                                 [LAN HTTP :8787]
                                                                       │
                                                    [Kindle KUAL + POSIX sh + FBInk]
```

* **画廊优先**：艺术与文学页面保持纯白底、宽留白，不显示时钟、天气条或设备状态。
* **版权可追溯**：轮播只选择已批准且标有 `public_domain`、`cc0`、`cc_by` 或 `user_private` 的素材，内置 SHA-256 去重与独立池管理。参见[引言来源表](docs/QUOTATIONS.md)与下方第三方声明。
* **省电与幂等**：Kindle 端先查询 `/v1/display/current.json`，`frame_id` 未变化时不下载也不刷屏；下载后校验完整 PNG 头、600×800 灰阶 IHDR、IEND 尾块与 SHA-256，先从临时文件刷屏成功后再原子提交缓存。
* **安全默认**：默认仅绑定 `127.0.0.1`，支持对读取接口与控制接口分别配置鉴权令牌。

---

## 九大主题

| ID | 主题 | 说明 |
|---|---|---|
| `T01` | **Doré Collection** | 多雷版画馆藏（《神曲》《失乐园》《堂吉诃德》等） |
| `T02` | **The Sketchbook** | 达·芬奇、伦勃朗、梵高等素描手稿（保留柔和铅笔灰阶） |
| `T03` | **Daily Quotations** | 每日引言（按本地日期锁定；支持西文扉页与中文竖排宋韵） |
| `T04` | **Cabinet of Curiosities** | Haeckel 等自然史与科学图谱 |
| `T05` | **Grand Tour** | Piranesi 罗马建筑版画、Canaletto 威尼斯铜版画与私人旅行照 |
| `T06` | **The Observatory** | 历史星图与本地 Meeus 算法计算月相 |
| `T07` | **Tempus Fugit** | 年度点阵（Year in Dots）、月历、历史上的今天 |
| `T08` | **歲時清賞 (The Eastern Almanac)** | 一日一頁東方藝術日曆（公曆、農曆、干支年、節氣/節日、古典書畫與古文摘錄；`Europe/Rome` 公曆對應中國民用農曆 UTC+8 口徑） |
| `T09` | **Morning & Evening** | 结构化早晚简报（仅在存在当天有效 `config/briefing.json` 时进入轮播） |

---

## 快速开始（主机端）

要求：Python `>= 3.11`（macOS 或 Linux）。获取源码后在项目根目录执行：

```bash
# 0. 获取源码
git clone https://github.com/Emrys-Lee-XD/InkDesk.git && cd InkDesk

# 1. 创建虚拟环境并安装依赖
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# 2. 复制并编辑配置文件（填入城市、时区；若需 Kindle 局域网访问请按下方说明配置）
cp config/config.example.json config/config.json

# 3. 初始化 SQLite 馆藏与公共领域引言，并拉取博物馆公开馆藏
.venv/bin/inkdesk init
.venv/bin/inkdesk ingest --per-theme 6

# 4. （可选）生成 9 个主题的 600×800 样图到 runtime/samples/
.venv/bin/inkdesk render-samples

# 5. 运行单元测试与启动服务
.venv/bin/pytest -v
.venv/bin/inkdesk serve
```

> 从旧版升级时，运行 `.venv/bin/inkdesk init` 更新现有数据库中的内置引言。若自行修改过这些条目，请先备份 `data/catalog.sqlite`。

启动后在浏览器打开 `http://127.0.0.1:8787/preview` 即可实时预览、切图或锁定作品。

### 网络可见性与访问鉴权

* **默认仅本机可见**：`config/config.example.json` 默认 `server.host` 为 `127.0.0.1`，同一局域网下的其他设备无法访问。
* **开放局域网给 Kindle**：将 `config/config.json` 中的 `server.host` 改为 `0.0.0.0`（或主机局域网 IP），并在 `lan_ips` 中填入该 IP；建议配合防火墙仅放行 Kindle 所在内网网段。
* **HTTPS / 反向代理入口（可选）**：如需通过公网隧道或反向代理访问，可在 `server.public_urls` 中填写 HTTPS 地址；运行 `./scripts/deploy_kindle.sh` 部署时会自动将 macOS 系统 CA 证书（`/etc/ssl/cert.pem`）打包到 Kindle 端 `certs/cacert.pem`，兼容较老固件的 HTTPS 校验证书链。
* **受限读取与控制鉴权（强烈建议在导入私人照片或启用日程后开启）**：
  * 设置 `server.require_read_auth: true` 与 `server.read_token`，未携带 `X-InkDesk-Read-Token`（或 `Authorization: Bearer ...`）的客户端请求 `/v1/display/current.json`、`/v1/frames/*`、`/dash.png`、`/preview/theme/*` 均会返回 `401`。
  * 设置 `server.control_token`，未携带 `X-InkDesk-Token` 的 `POST /v1/control/*` 请求返回 `401`。
  * Web `/preview` 页面会自动显示会话输入框（令牌仅存于浏览器 `sessionStorage`，不写入 URL 或日志）；Kindle 端运行 `./scripts/deploy_kindle.sh` 时会自动将令牌同步到设备端 `config.sh`（该文件不入库）。

### macOS 开机自启（LaunchAgent）

```bash
./scripts/install_launchd.sh    # 安装并启动 com.inkdesk.server
./scripts/uninstall_launchd.sh  # 停止并移除
```

---

## Kindle 端部署（已越狱 + KUAL + FBInk）

1. 确认 Kindle 已安装 **KUAL** 与 **FBInk**（位于 `/mnt/us/libkh/bin/fbink` 或 `/mnt/us/koreader/fbink`）。
2. 通过 USB 连接 Kindle 后一键部署（参数为 Kindle 挂载根目录，默认 `/Volumes/Kindle`；会安全校验目标目录、保留已有缓存/日志及设备端自定义参数 `WIFI_TIMEOUT` / `BATTERY_DEFAULT_SLEEP` / `TOUCH_EXIT_TAPS` 等，仅由主机同步 `SERVER_BASES`、`READ_TOKEN`、`CONTROL_TOKEN`）：
   ```sh
   ./scripts/deploy_kindle.sh /Volumes/Kindle
   ```
   或者从 Release 包解压 `InkDesk-v0.1.0-kindle-kual.zip` 到 `/mnt/us/extensions/inkdesk/`，并编辑 `config.sh` 中的 `SERVER_BASES`（及可选令牌）。
3. 安全弹出 Kindle，打开 **KUAL → InkDesk**：
   * `Test Sync Once (Keep UI)`：不关闭原系统界面，单次测试网络与刷屏
   * `Next Artwork (Keep UI)`：触发服务端切换下一幅并单次刷新
   * `Start: Plugged-in (Manifest Poll)`：插电轮询模式，短按电源键或 5 秒内连续点击屏幕 3 次（`TOUCH_EXIT_TAPS`，设为 `0` 可禁用）可立即中断 Wi-Fi/HTTP 等待并退出回主页
   * `Start: Battery RTC (Deep Sleep)`：RTC 深度休眠模式，自动卸载原生锁屏遮罩（`com.lab126.blanket`）并在进入休眠（`goingToScreenSaver`）时补刷缓存画作，保持屏幕停留在 InkDesk 作品上（不开启触摸设备省电）；唤醒或按电源键退出时自动恢复原生锁屏与主页

---

## 常用 CLI 与打包发布

```bash
.venv/bin/inkdesk migrate-config   # 迁移旧 almanac 配置并备份
.venv/bin/inkdesk ingest-eastern   # 拉取东方书画并初始化古典引文
.venv/bin/inkdesk status          # 查看馆藏统计与当前画面 Manifest
.venv/bin/inkdesk next            # 手动切换下一幅作品
.venv/bin/inkdesk pin             # 锁定当前作品 / unpin 解除锁定
.venv/bin/inkdesk import-local photo.jpg --theme grand_tour --title "Roma"

# 生成 Release 安装包（dist/InkDesk-v0.1.0-kindle-kual.zip 与源码包）
./scripts/package_release.sh
```

---

## 开源协议与第三方声明

InkDesk 自有源代码采用 [MIT 许可证](LICENSE)。可以使用、修改、再分发和商用。分发软件副本或实质性部分时，请保留版权声明和许可声明。第三方内容与服务各有自己的使用条件。

| 内容 | 来源与使用说明 |
| --- | --- |
| 内置引言 | 源码内置 `VERIFIED_QUOTES`（90 条，其中 3 条附但丁作品英译）与 `eastern_quotes.py`（100 条歲時清賞古典摘錄），可离线使用。前 30 条核心引言的作品位置、译本与原文链接见[逐条来源表](docs/QUOTATIONS.md)（扩充条目尚未逐条建表）。转载前请按使用地区核对具体版本。 |
| 公農曆對照表 | 仓库离线内置 `src/inkdesk/data/hko_calendar_2026_2028.json`，整理自[香港天文台](https://www.weather.gov.hk/tc/gts/time/calendar/text/files/T2026c.txt) 2025–2028 年公农历对照文本（完整源链接见该 JSON 的 `source_urls`）。再分发或使用时请遵守其网站条款与署名要求。 |
| 馆藏图像 | 仓库不附带馆藏原图。运行 `inkdesk ingest` / `inkdesk ingest-eastern` 时按需获取。再分发前请核对 [The Met](https://www.metmuseum.org/about-the-met/policies-and-documents/open-access)、[Art Institute of Chicago](https://aggregator-data.artic.edu/docs/) 或 [Wikimedia Commons](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) 的单件记录及署名要求。 |
| Kindle 显示工具 | [FBInk](https://github.com/NiLuJe/FBInk) 由上游按 GPL-3.0-or-later 发布，需单独安装。仓库及 Kindle 安装包不含 FBInk 二进制文件。 |

本地导入的照片、简报和令牌应留在自己的设备上。分享截图或自行制作安装包前，请检查画面和设备端的 `config.sh` 是否含有个人内容或凭据。

---

## 歷法口徑說明（歲時清賞 `eastern_almanac`）

* `display_date` 以設定時區（預設 `Europe/Rome`）當地公曆日期為準。
* `calendar_basis` 採用 `chinese_civil_date_utc8`：以同一公曆年月日直接查閱香港天文台（HKO）2026–2028 年公農曆對照表，避免歐洲下午時段提前切換到次日農曆；干支年於春節（正月初一）更換。
* 離線可用：當日日曆頁在本地 SQLite 固定選品並快取，無需外網即可生成。
