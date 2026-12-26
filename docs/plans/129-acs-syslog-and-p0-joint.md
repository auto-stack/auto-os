---
plan_id: PLAN-129
status: execution_done          # drafting → executing → execution_done → reviewed → archived
feature_name: acs-syslog-and-p0-joint
author: [antigravity]
created_at: 2026-12-26
updated_at: 2026-12-26

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-syslog]
touched_goals: [ACS-14]

affects: [docs/specs/shell/acs-syslog.md, host/desktop/src/acs_syslog.rs, host/desktop/src/main.rs]
current_step: 4
total_steps: 5
---

# [PLAN-129] ACS-14 系统日志统一接入与首批 P0 联合验收（acs-syslog-and-p0-joint）

## 变更摘要

落实 [ACS 设计 11 §8.3](../design/11-autoos-capability-system.md#83-系统日志-syslog)、[§8.4 联合验收](../design/11-autoos-capability-system.md#84-联合验收) 与 [ACS 路线 §4 P0](../roadmaps/autoos-capability-system.md) 的 **ACS-14 系统日志统一接入** 及 **ACS-12 / ACS-13 / ACS-14 联合验收**：

1. **宿主结构化系统日志服务（`host/desktop/src/acs_syslog.rs`，`acs.syslog/1`）**：
   - 随 `os-desktop` 桌面会话提供，保留并镜像到既有 AutoUI 1000 条日志环（`auto_ui_runtime::ui::syslog::push`）与 `auto-syslog` 查看器，不新增常驻 daemon，关闭查看器与禁用 APE 插件不影响业务。
   - **最小允许字段清单与宿主真实归因**：每条新结构化事件仅记录 `seq`、`timestamp_ms`、`level`、`source`（由宿主基于 `CallerContext.app_id` 强归因，不可伪造）、`capability`、`op`、`result_code`、`duration_ms`、`correlation_id`（无内容单调关联 ID）与可选 `task_id`。字段经严格白名单标识符校验，严禁剪贴板正文、图片内容、文档正文、完整路径、带参数 URL 与凭据入环。
   - **非阻塞写入与刷屏限速**：写入永远不阻塞原业务操作；支持单来源时间窗限速与丢弃计数（`rate_dropped_total` / `rate_dropped_by_source`）；有界 FIFO 环写满后弹头淘汰并保持可继续读写。
   - **跨能力关联语义**：直接截图收存 Notes 传播同一 `correlation_id`，可从失败提示一步定位责任步骤与结果码；经外部剪贴板重新粘贴默认开启新 `correlation_id`，不靠内容哈希追踪用户。
   - **主体隔离与受控导出**：普通应用仅可查询自身获准记录，跨主体读取与跨应用导出需独立授权否则拒绝；旧自由文本日志默认标记 `requires_review` 且不纳入导出；导出前必须先执行 `preview_export` 取得范围预览与绑定令牌后再 `commit_export`。
   - **默认关闭的本地轮转**：会话内默认仅驻留内存环；按用户显式开启本地轮转后支持单段字节上限、总字节上限、过期期限（TTL）与显式清除，轮转磁盘失败不阻塞写入。
2. **首批 P0 联合验收（Design 11 §8.4）**：
   - 在 `host/desktop/src/main.rs` 接入 `--acs-syslog-verify` 与 `--acs-p0-joint-verify` 两个无 GUI/daemon 副作用的真实宿主验真入口。
   - 端到端串联真实 `ClipboardService`（ACS-12）+ `ScreenshotService`（ACS-13）+ `SyslogService`（ACS-14），在 `ape_plugins_enabled = false` 条件下全量跑通：
     - 双屏混合 DPI 带明显红边与敏感标记图片框选 → 不可逆遮盖 → 复制到剪贴板 → 粘贴接管至 Notes 与 Paint → 核对像素方向 → 清空剪贴板后重开 Notes 附件完好；
     - 取消截图、拒绝捕获、并发切换剪贴板（`stale_revision`）、目标应用退出、磁盘写入失败、日志写满与高频刷屏限速；
     - 失败按 `correlation_id` 精准定位责任步骤与原因，预览并导出日志后全文扫描确认 0 测试标记、0 正文、0 凭据、0 完整路径泄露。
3. **平台签收边界**：
   - Spark Linux ARM64 完成全量 Rust 单测、ACS-14 专项验收与 §8.4 联合验收；Windows AMD64 原生桌面实机组合与 Aunix Wayland 实机组合分别标注为目标主机待签收。

## 执行任务

- [x] **T-01**: 实现 `host/desktop/src/acs_syslog.rs` 结构化事件白名单、ACS-12/13 事件接入桥、非阻塞写入、限速丢弃计数、主体隔离过滤、导出预览与按用户可控本地轮转。
- [x] **T-02**: 实现 Design 11 §8.4 联合验收执行器（`run_p0_joint_verify_cli`）并在 `host/desktop/src/main.rs` 接入 `--acs-syslog-verify` 与 `--acs-p0-joint-verify`。
- [x] **T-03**: 落盘规范 `docs/specs/shell/acs-syslog.md` 与端到端验收脚本 `scripts/tests/verify_acs_syslog.py`（覆盖 V-01..V-08 与 §8.4 联合验收）。
- [x] **T-04**: 执行全量 `os-desktop -- acs` 单测、`verify_acs_syslog.py`、`verify_acs_screenshot.py`、`verify_acs_clipboard.py`、`verify_acs_discovery.py` 与 `verify_acs_release.py` 回归。
- [ ] **T-05**: 独立只读 Review、修复全部发现、合并归档、更新 `docs/roadmaps/autoos-capability-system.md`、推送并彻底清理工作树与临时产物。

## 验证矩阵

| 编号 | 场景 | 断言 |
|---|---|---|
| V-01 | 宿主归因、允许字段白名单与 AutoUI 日志环镜像 | 仅允许结构化白名单字段入环；含路径/URL 参数/凭据/正文的字段被拒绝或脱敏，绝不落盘；同步镜像至 AutoUI `syslog` 环 |
| V-02 | 非阻塞写入、高频限速丢弃与写满可用 | 超出单来源窗口配额触发限速并准确累加 `rate_dropped_count`；环满弹头累计 `ring_evicted_count` 且继续可用；轮转磁盘故障不阻塞写入 |
| V-03 | 跨主体隔离与按来源/级别/时间/关联 ID/任务 ID 筛选 | 普通应用仅看自身或获准关联记录，跨主体读取返回 `permission_denied`；系统查看器多维筛选精确命中 |
| V-04 | 导出前预览、独立授权与旧自由文本默认排除 | 未授权导出返回 `permission_denied`；无预览令牌或跨调用方令牌拒绝；旧自由文本默认排除并在预览计数；导出文件 0 敏感泄露 |
| V-05 | 按用户启用的有界本地轮转、TTL 清理与清除 | 默认关闭；启用后强制单段/总字节与期限淘汰，支持 `clear_persisted_logs()` 清零 |
| V-06 | §8.4 联合验收正向链路（无插件） | 双屏混合 DPI 框选 → 遮盖 → 复制（ACS-12）→ Notes/Paint 接管 → 清剪贴板重开 Notes 像素与 SHA-256 一致，插件关闭全程通过 |
| V-07 | §8.4 联合验收全负例与故障定位 | 取消、拒绝捕获、切换剪贴板、目标退出、磁盘写失败、日志写满全部命中，从失败提示按 `correlation_id` 精准定位步骤与原因 |
| V-08 | §8.4 导出日志隐私零泄露核验 | 全程注入的剪贴板正文、密码、笔记标题、测试标记与完整路径在导出日志文件中出现次数恒为 `0` |
