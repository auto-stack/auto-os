# Spec: Aunix 独立桌面会话进入条件、可信面与恢复合同（PLAN-122 SD-02）

> Source of truth for `host/desktop/src/session_policy.rs` staged session entry gate, onboarding vs existing-profile preservation, pre-shutdown/logout checks, and trusted recovery fallback.
> Does NOT modify signed M3 / M3.5 COSMIC adoption results (`docs/specs/release/m35-desktop-adoption.md`).

## 1. 分阶段进入门禁（Design 04 §4 / AC-04）

Aunix 独立会话严格按四站顺序门禁推进，任何前站未通过均阻断后站，且**嵌套验证通过永不替代独占 seat 签收**：

1. **Stage 1（嵌套 Wayland + RQ 共存）**：标准 Wayland 客户端与 RQ 客户端共存、`configure`/`ack`、帧提交与 buffer 释放。
2. **Stage 2（隔离 seat 双输出）**：独立 seat 下双输出热插拔、丢设备恢复、键鼠触控与 IME 焦点隔离。
3. **Stage 3（系统服务与可信锁屏）**：剪贴板、隐私层、NetworkManager/PipeWire/Fcitx5 系统服务装配，以及独立于用户 Shell 的可信锁屏与认证面。
4. **Stage 4（发行并列登录与回退）**：仅当 Stage 1～3 全部实测通过且保留 COSMIC 并列登录项与上一代系统回退时，`auto-os-distro` 方可开放独立会话入口。

## 2. 登录、锁屏、电源门禁与故障恢复（AC-05）

- **首次引导 vs 旧账户保护**：检测到已有主题/壁纸或输入配置时优先保留原配置并跳过首次引导；仅干净新账户执行语言、输入、缩放、网络与辅助功能引导。
- **可信锁屏边界**：锁屏同步通知中心（`PLAN-121`）与活动岛（`PLAN-119`）进入脱敏态并撤销活跃 IME 组合，仅暴露获准时间、输入源、辅助功能、硬件电池（无电池不展示）与可信解锁/电源项。
- **电源与注销门禁**：宿主内/COSMIC 模式仅退出 AutoOS；独立会话执行关机/重启/注销前必须核验未保存文档与活跃 `sleep_inhibitors`，存在阻断项时拒绝直接执行。
- **故障保护与回退**：锁屏或合成器崩溃时保持锁定保护（`desktop_remained_locked = true`），绝不暴露未锁桌面；候选会话启动失败退回可信登录器并保留 COSMIC 与上一系统代际及全部用户数据。

## 3. 硬件与发行前置边界

- 缺隔离 DRM/KMS 双屏硬件、实体 Wi-Fi 射频切换环境或已安装 Aunix x64 独立会话发行镜像时，Stage 2～4 与 AC-05 全天实机验收诚实保持 `PendingHardwareOrDistro`，不得以宿主内（A）或 COSMIC 客户端（B）结果代签。
