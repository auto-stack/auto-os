---
plan_id: PLAN-127
status: archived                # drafting → executing → execution_done → reviewed → archived
feature_name: acs-clipboard-service
author: [antigravity]
created_at: 2026-12-26
updated_at: 2026-12-26

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-clipboard]
touched_goals: [ACS-12]

affects: [docs/specs/shell/acs-clipboard.md, host/desktop/src/acs_clipboard.rs, host/desktop/src/main.rs]
current_step: 5
total_steps: 5
---

# [PLAN-127] ACS-12 剪贴板统一服务与会话策略（acs-clipboard-service）

## 变更摘要

落实 [ACS 设计 11 §8.1](../design/11-autoos-capability-system.md#81-剪贴板-clipboard) 与 [ACS 路线 §4 P0](../roadmaps/autoos-capability-system.md) 的 **ACS-12 剪贴板统一服务**：

1. **宿主会话级剪贴板策略与契约（`host/desktop/src/acs_clipboard.rs`，`acs.clipboard/1`）**：
   - 不新增常驻 daemon，随 `os-desktop` 桌面会话提供，无 APE 插件、无管理窗、无网络时仍可工作。
   - **类型化错误语义**：明确区分 `Empty`、`UnsupportedFormat`、`PermissionDenied`、`PlatformUnavailable`、`StaleRevision`、`InvalidPayload`，并通过 `LegacyClipboardAdapter` 保留旧 `Option<String>` / `bool` / `Vec<PathBuf>` 调用兼容。
   - **单条目多格式与版本固定（Revision Pinning）**：单次复制可同时承载文本、图片（PNG 短期托管引用 + IHDR/像素上限/SHA-256 校验）与文件引用；目标应用按支持格式协商；读取/预览返回单调递增 `revision`，提交粘贴时校对 `expected_revision`，条目已变时返回 `StaleRevision` 绝不悄悄粘贴另一条。
   - **文件引用最小权限**：复制文件引用仅授予选中对象本身的规范路径访问（`FileRefGrant`），严禁派生父目录或同级文件访问权。
   - **图片短期引用与 Notes/Paint 接管生命周期**：图片入剪贴板后写入会话短期暂存目录；消费方（Notes / Paint）通过接管接口落盘为自身独立附件并校验 SHA-256；清空剪贴板、条目淘汰或会话退出时显式清理剪贴板暂存文件，而 Notes 已保存附件保持可读完好。
   - **默认关闭的会话隔离历史策略**：普通读写（`Read` / `Write` / `Clear`）与历史管理（`HistoryManage`）分开授权；历史默认关闭，关闭时普通复制粘贴完全不受影响；启用后按 `(user_id, session_id)` 严格隔离，限制最大条数与总字节数，支持暂停/恢复、单条删除、清空与退出清理；敏感标记（`Sensitivity::Protected`）和已知私密来源（密码框/凭据输入）不进历史（对不可识别来源不承诺自动识别敏感内容）。
   - **面板故障隔离**：历史面板观察者发生故障或不可用时，绝不拦截普通复制粘贴。
   - **无内容诊断事件（衔接 ACS-14）**：所有操作产出最小结构化审计事件（`timestamp_ms` / `level` / `capability` / `op` / `result_code` / `duration_ms` / `correlation_id` / `source_app`），严禁写入剪贴板正文、图片内容或完整文件路径。
2. **宿主 CLI 验真入口（`host/desktop/src/main.rs`）**：
   - 新增 `--acs-clipboard-verify` 无 GUI/daemon 副作用验真命令，驱动真实 `ui-desktop` 二进制在隔离临时目录执行跨应用文本/图片/文件引用往返、Notes 接管与清空后重开、版本过期拒绝、敏感来源过滤、历史生命周期与面板故障隔离，并输出结构化 JSON 证据。
3. **跨平台桥接与平台边界**：
   - `PlatformClipboardBackend` 当前对接 `auto-ui-runtime::ui::clipboard` 文本桥（无显示且未启用宿主代理时诚实返回 `PlatformUnavailable`；当存在环境显示变量时沿用 `clipboard_get`/`clipboard_set` 现有宿主代理降级语义），并在会话层维护多格式条目、外部文本同步与 PNG/文件引用策略。
   - Spark Linux ARM64 完成全量自动化验证（Rust 单测 + 真实 `ui-desktop` 二进制端到端验证）；Windows AMD64 原生桌面 `CF_HDROP`/`CF_DIBV5` 媒体桥互操作与 Aunix 纯 Wayland 跨进程系统剪贴板粘贴明确标注为目标主机待签收。
4. **不破坏既有 `v0.6.0-rc1` 冻结快照**：
   - 不改动 `release/acs/v0.6.0-rc1/` 下的冻结目录与哈希摘要。

## 执行任务

- [x] **T-01**: 实现 `host/desktop/src/acs_clipboard.rs` 核心数据模型、类型化错误、多格式协商、PNG 校验与短期暂存、文件引用最小权限、revision 固定与 `LegacyClipboardAdapter`。
- [x] **T-02**: 实现会话隔离历史策略（默认关、独立授权、条数与总字节上限淘汰、暂停/删除/清空/退出清理）、敏感/私密来源过滤、面板故障隔离、平台桥适配与无内容结构化诊断事件。
- [x] **T-03**: 在 `host/desktop/src/main.rs` 接入 `--acs-clipboard-verify` 验真入口，覆盖 Notes/Paint/Explorer 跨应用往返与真实磁盘 PNG 附件接管。
- [x] **T-04**: 落盘规范 `docs/specs/shell/acs-clipboard.md` 与端到端验收脚本 `scripts/tests/verify_acs_clipboard.py`（V-01..V-08），并运行完整测试矩阵（含既有 `verify_acs_discovery.py` / `verify_acs_release.py` 回归）。
- [x] **T-05**: 独立只读 Review、修复全部发现、合并归档、更新 `docs/roadmaps/autoos-capability-system.md` 与报告并推送。

## 验证矩阵

| 编号 | 场景 | 断言 |
|---|---|---|
| V-01 | 类型化错误与旧接口兼容 | 空剪贴板=`Empty`、缺格式=`UnsupportedFormat`、无权限=`PermissionDenied`、平台不可用=`PlatformUnavailable`、版本变动=`StaleRevision`；旧适配器返回 `None`/`false`/`[]` |
| V-02 | 多格式单条目与跨应用文本/图片往返 | 单次写入同时含 text+image，Notes 取 image+text、纯文本目标取 text；Paint 接收 PNG 核对宽高与 SHA-256 |
| V-03 | 图片接管与清空后已保存笔记可用 | Notes 接管 PNG 附件并写入笔记清单；剪贴板 `clear()` 立即删除暂存 PNG；重开 Notes 读取附件字节与 SHA-256 100% 一致 |
| V-04 | 文件引用最小权限 | 复制选中文件生成 `FileRefGrant`；读取选中文件成功；访问父目录、同级未选文件与 `..` 路径全部返回 `PermissionDenied` |
| V-05 | Revision 固定与并发切换防误粘 | 预览取得 `rev=1`，后台写入新条目推进至 `rev=2`；持 `expected_revision=1` 粘贴被 `StaleRevision` 拒绝，不悄悄粘贴 `rev=2` |
| V-06 | 默认关闭的历史与独立授权、会话隔离 | 默认历史关闭且普通复制粘贴正常；普通读写应用调用历史管理返回 `PermissionDenied`；开启后跨 `(user_id, session_id)` 不可互读 |
| V-07 | 历史上限、暂停、敏感过滤与退出清理 | 超过 `max_items` / `max_total_bytes` 淘汰旧条目并删其暂存文件；暂停期间不入历史；`Protected` 与密码框来源可正常粘贴但绝不入历史；单删/清空/退出清理删光暂存文件 |
| V-08 | 面板故障隔离与无内容诊断审计 | 面板观察者注入故障时普通复制粘贴与接管 100% 成功；所有审计事件仅含允许字段，绝不包含剪贴板正文、图片标记或完整文件路径 |
