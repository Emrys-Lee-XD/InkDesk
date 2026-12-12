# InkDesk

> **A Private Gallery & Almanac.** 将闲置的电子墨水屏 Kindle（如 Kindle Basic 8 / SY69JL）改造为一台安静、经过策展的 600×800 桌面私人美术馆与生活年鉴。

[![CI](https://github.com/<your-username>/InkDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/<your-username>/InkDesk/actions/workflows/ci.yml)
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
* **版权可追溯**：仅允许经过核实的 `public_domain`、`cc0`、`cc_by` 或用户私有导入 `user_private` 素材进入轮播，内置 SHA-256 去重与独立池管理。
* **省电与幂等**：Kindle 端先查询 `/v1/display/current.json`，`frame_id` 未变化时不下载也不刷屏；支持 **Plugged-in 插电轮询** 与 **Battery RTC 深度休眠** 两种模式，夜间（默认 `23:00–06:00`）自动暂停。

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

要求：Python `>= 3.11`（macOS 或 Linux）。

```bash
# 1. 克隆仓库并安装依赖
git clone https://github.com/<your-username>/InkDesk.git
cd InkDesk
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# 2. 复制并编辑配置文件（填入你的城市、时区与本机局域网 IP）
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

启动后在浏览器打开 `http://127.0.0.1:8787/preview` 即可实时预览、切图或锁定作品。

### macOS 开机自启（LaunchAgent）

```zsh
./scripts/install_launchd.sh    # 安装并启动 com.inkdesk.server
./scripts/uninstall_launchd.sh  # 停止并移除
```

---

## Kindle 端部署（已越狱 + KUAL + FBInk）

1. 确认 Kindle 已安装 **KUAL** 与 **FBInk**（位于 `/mnt/us/libkh/bin/fbink` 或 `/mnt/us/koreader/fbink`）。
2. 通过 USB 连接 Kindle 后一键部署（会自动读取 `config/config.json` 中的局域网 IP）：
   ```sh
   ./scripts/deploy_kindle.sh
   ```
   或者从 GitHub Releases 下载 `InkDesk-v0.1.0-kindle-kual.zip`，解压出 `inkdesk/` 放到 `/mnt/us/extensions/inkdesk/`，并编辑 `config.sh` 中的 `SERVER_BASES`。
3. 安全弹出 Kindle，打开 **KUAL → InkDesk**：
   * `Test Sync Once (Keep UI)`：不关闭原系统界面，单次测试网络与刷屏
   * `Start: Plugged-in (Manifest Poll)`：插电轮询模式，按一下电源键退出回主页
   * `Start: Battery RTC (Deep Sleep)`：RTC 深度休眠模式，唤醒设备退出回主页

---

## 常用 CLI 与打包发布

```bash
.venv/bin/inkdesk status          # 查看馆藏统计与当前画面 Manifest
.venv/bin/inkdesk next            # 手动切换下一幅作品
.venv/bin/inkdesk pin             # 锁定当前作品 / unpin 解除锁定
.venv/bin/inkdesk import-local photo.jpg --theme grand_tour --title "Roma"

# 生成 GitHub Release 安装包（dist/InkDesk-v0.1.0-kindle-kual.zip 与源码包）
./scripts/package_release.sh
```

---

## 开源协议与第三方声明

* InkDesk 源代码采用 [MIT License](LICENSE)。
* **FBInk** 采用 GPLv3+ 协议，本仓库**不包含也不再分发** FBInk 二进制文件，需由用户在设备端自行安装。
* 馆藏图像与经典引言均在运行期通过公开博物馆 API（The Met、Art Institute of Chicago、Wikimedia Commons）及公共领域文本按需获取，不随代码仓库打包分发。
