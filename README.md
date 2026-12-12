# InkDesk

> **A Private Gallery & Almanac.** 将闲置的电子墨水屏 Kindle（如 Kindle Basic 8 / SY69JL）改造为一台安静、经过策展的 600×800 桌面私人美术馆与生活年鉴。

[![CI](https://github.com/Emrys-Lee-XD/InkDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/Emrys-Lee-XD/InkDesk/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)

---

## 核心理念与架构

InkDesk 将 **计算与策展** 留在局域网主机（Mac / Linux / Raspberry Pi），让老旧 Kindle 只做薄显示终端：

```text
[Museum APIs / Public-Domain Texts / Open-Meteo / ECB]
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
* **版权可追溯**：轮播只选择已批准且标有 `public_domain`、`cc0`、`cc_by` 或 `user_private` 的素材。参见[引言来源表](docs/QUOTATIONS.md)与下方第三方声明。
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
| `T08` | **The Daily Almanac** | 报纸式日常信息（时钟、天气、European AQI、ECB EUR/CNY、日落、可选本地日程） |
| `T09` | **Morning & Evening** | 结构化早晚简报（仅在存在当天有效 `config/briefing.json` 时进入轮播） |

---

## 快速开始（主机端）

要求：Python `>= 3.11`（macOS 或 Linux）。在终端运行以下命令。

```bash
# 1. 获取源码并安装依赖
git clone https://github.com/Emrys-Lee-XD/InkDesk.git
cd InkDesk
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

> 从旧版升级时，运行 `.venv/bin/inkdesk init` 更新现有数据库中的 30 条内置引言。若自行修改过这些条目，请先备份 `data/catalog.sqlite`。

启动后在浏览器打开 `http://127.0.0.1:8787/preview` 即可实时预览、切图或锁定作品。

### 网络可见性与访问鉴权

* **默认仅本机可见**：`config/config.example.json` 默认 `server.host` 为 `127.0.0.1`，同一局域网下的其他设备无法访问。
* **开放局域网给 Kindle**：将 `config/config.json` 中的 `server.host` 改为 `0.0.0.0`（或主机局域网 IP），并在 `lan_ips` 中填入该 IP；建议配合防火墙仅放行 Kindle 所在内网网段。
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
2. 通过 USB 连接 Kindle 后一键部署（参数为 Kindle 挂载根目录，默认 `/Volumes/Kindle`；会安全校验目标目录、保留已有缓存/日志及设备端自定义参数 `WIFI_TIMEOUT` / `BATTERY_DEFAULT_SLEEP` 等，仅由主机同步 `SERVER_BASES`、`READ_TOKEN`、`CONTROL_TOKEN`）：
   ```sh
   ./scripts/deploy_kindle.sh /Volumes/Kindle
   ```
   或者从 Release 包解压 `InkDesk-v0.1.0-kindle-kual.zip` 到 `/mnt/us/extensions/inkdesk/`，并编辑 `config.sh` 中的 `SERVER_BASES`（及可选令牌）。
3. 安全弹出 Kindle，打开 **KUAL → InkDesk**：
   * `Test Sync Once (Keep UI)`：不关闭原系统界面，单次测试网络与刷屏
   * `Next Artwork (Keep UI)`：触发服务端切换下一幅并单次刷新
   * `Start: Plugged-in (Manifest Poll)`：插电轮询模式，按一下电源键退出回主页
   * `Start: Battery RTC (Deep Sleep)`：RTC 深度休眠模式，唤醒设备退出回主页

---

## 常用 CLI 与打包发布

```bash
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
| 内置引言 | 源码包含 30 条短引，其中 3 条附有但丁作品的英译。可离线使用。[逐条来源表](docs/QUOTATIONS.md)列出作品位置、所用译本及原文链接。转载前请按使用地区核对具体版本。 |
| 馆藏图像 | 仓库不附带馆藏原图。运行 `inkdesk ingest` 时按需获取。再分发前请核对 [The Met](https://www.metmuseum.org/about-the-met/policies-and-documents/open-access)、[Art Institute of Chicago](https://aggregator-data.artic.edu/docs/) 或 [Wikimedia Commons](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) 的单件记录及署名要求。 |
| 天气与空气质量 | 数据来自 [Open-Meteo](https://open-meteo.com/)。其[免费 API 条款](https://open-meteo.com/en/terms)限非商业用途，使用数据时请遵守署名要求。 |
| 欧元参考汇率 | 数据来自[欧洲中央银行](https://www.ecb.europa.eu/)。使用时请参阅[版权与免责声明](https://www.ecb.europa.eu/services/disclaimer/html/index.en.html)。 |
| Kindle 显示工具 | [FBInk](https://github.com/NiLuJe/FBInk) 由上游按 GPL-3.0-or-later 发布，需单独安装。仓库及 Kindle 安装包不含 FBInk 二进制文件。 |

本地导入的照片、简报、日程和令牌应留在自己的设备上。分享截图或自行制作安装包前，请检查画面和设备端的 `config.sh` 是否含有个人内容或凭据。
