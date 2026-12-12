# Architecture Decision Records (ADR)

## ADR-001: 主机渲染与终端显示分离
- **背景**：Kindle SY69JL (KT3) 内存与处理器有限，内置浏览器与 TLS/字体栈陈旧。
- **决策**：Mac 主机负责联网、SQLite 馆藏管理、轮播调度、Pillow 字体排版与灰阶处理；Kindle 仅运行 POSIX `sh` 薄客户端下载成品 `600×800` PNG 并调用 FBInk 渲染。
- **取舍**：依赖同一局域网主机在线才能轮播新画面，但保留本地最近有效图缓存，断网时仍可正常显示。
- **状态**：Accepted & Implemented。

## ADR-002: Manifest 与不可变 Frame HTTP 契约
- **背景**：直接覆写单一 `/dash.png` URL 无法区分内容是否变更，容易引起不必要全刷与局部损坏图片。
- **决策**：采用 `GET /v1/display/current.json` + `GET /v1/frames/<frame_id>.png`（带 `ETag`/`If-None-Match`、SHA-256、尺寸与建议轮询间隔）。服务端先写临时 PNG 并校验后再原子 rename；Kindle 端校验 PNG 签名、`frame_id` 幂等去重并保留缓存。
- **状态**：Accepted & Implemented。

## ADR-003: 素材权利审批与可追溯元数据
- **背景**：博物馆 API 与网络图库混杂公共领域、CC BY-NC 与现代版权作品。
- **决策**：所有素材使用独立 `asset_id` 与 SHA-256 去重，仅当来源明确标注 `public_domain`、`cc0`、`cc_by` 或用户私有导入 `user_private` 且 `review_status == "approved"` 时才允许进入轮播。引言核实原书与定位信息。
- **状态**：Accepted & Implemented。

## ADR-004: 刷新、灰阶与防残影策略
- **背景**：多雷密集排线版画与浅线条铅笔素描对灰阶曲线需求截然不同，且 600×800 屏需控制全刷频率。
- **决策**：提供 `original_gray`、`contrast`、`dither` 三套单次处理配置；T02 素描与 T04 博物图默认 `original_gray`，T01/T05/T06 默认 `contrast`；帧变化时由 Kindle 客户端触发刷新，未变化时保持静默。
- **状态**：Accepted（实机 A/B 观感待用户确认）。

## ADR-005: 睡眠、夜间暂停与供电策略
- **背景**：支持插电桌面常亮与电池 RTC 深度休眠两种使用方式；夜间 23:00–06:00（`Europe/Rome`）不应打扰或频繁刷新。
- **决策**：服务端在 23:00–06:00 冻结当前帧且不推进轮播；Kindle 端提供 KUAL 菜单切换 Plugged-in 模式（按 `next_poll_seconds` 轮询）与 Battery RTC 模式（基于 `com.lab126.powerd` `readyToSuspend` / `rtcWakeup` / `wakeupFromSuspend`）。
- **状态**：Accepted（实机续航与长时运行待观察）。
