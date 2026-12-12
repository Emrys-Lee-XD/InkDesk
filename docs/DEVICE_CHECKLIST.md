# Kindle SY69JL (KT3) 实机检查清单

## 已通过 USB 挂载核实的信息（2026-12-12）
- [x] **机型代号**：`eanab_heisenberg`（Kindle 8 代 / KT3 / SY69JL），`600×800` 纵向墨水屏
- [x] **系统固件**：`Kindle 5.16.2.1.1 (409749 002)`（来自 `/Volumes/Kindle/system/version.txt`）
- [x] **越狱状态**：WinterBreak 1.7.0 + Hotfix 已安装（`/Volumes/Kindle/winterbreak.log`）
- [x] **KUAL 启动器**：已安装（`/Volumes/Kindle/documents/KUAL.kual`、`/Volumes/Kindle/extensions/KUAL.cfg`）
- [x] **FBInk 二进制**：已存在 `/mnt/us/libkh/bin/fbink`（备选 `/mnt/us/koreader/fbink`）
- [x] **磁盘空间**：`3.0 GiB` 分区剩余 `2.8 GiB` 可用
- [x] **InkDesk 客户端部署**：已写入 `/Volumes/Kindle/extensions/inkdesk/`，JSON 与 POSIX shell 语法校验通过，无 `._*` 残留文件

- [x] **KUAL 菜单与基础拉图**：KUAL 中已识别 `InkDesk`（`config.xml` + `menu.json`），Wi-Fi 可正常访问 Mac `<Mac-LAN-IP>:8787`

## 长期运行待观察项
- [ ] **屏幕显示与灰阶 A/B**：实机检查 T01 多雷版画排线、T02 素描浅线、T03 中文竖排宋体与英文衬线清晰度
- [ ] **Plugged-in 模式**：连续运行 2 小时观察刷新延迟、残影、机身温度及按电源键退出回原系统
- [ ] **Battery RTC 模式**：观察 `readyToSuspend` / `rtcWakeup` / `wakeupFromSuspend` 自动唤醒拉图与电池续航表现
- [ ] **电池健康**：确认长期运行无鼓包、异常发热或充电异常
