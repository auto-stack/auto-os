---
plan_id: PLAN-132
status: archived                # drafting → executing → execution_done → reviewed → archived
feature_name: acs-settings-reuse
author: [antigravity]
created_at: 2026-12-26
updated_at: 2026-12-26

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-settings-reuse]
touched_goals: [ACS-03]

affects:
  - host/desktop/src/acs_settings.rs
  - host/desktop/src/main.rs
  - docs/specs/shell/acs-settings-reuse.md
  - scripts/tests/verify_acs_settings.py
current_step: 5
total_steps: 5
---

# [PLAN-132] ACS-03 设置复用与作用域模块协调（acs-settings-reuse）

## 变更摘要

落实 [ACS 路线 §4 ACS-03](../../roadmaps/autoos-capability-system.md#acs-01) 与 §2.1/§2.2 的设置复用目标（承接 [state-files.md](../../specs/shell/state-files.md) 写安全契约与 `auto-os-config` 的 `~/.config/autoos/` 模块布局）：

1. **可共享字段 Schema 与字段级主体授权（`host/desktop/src/acs_settings.rs`，`acs.settings/1`）**：
   - 定义内置模块（`desktop`、`reader`、`autoterm`、`notes`）的字段类型/枚举/区间、本地默认值、共享标记与 `read_principals` / `write_principals` 字段级 ACL；
   - 设置中心（`os-config`）与各产品应用内设置页（`018-book-reader`、`auto-term`、`015-notes`）可读写各自获准的共享字段，所有未授权字段或跨模块越权读写均以 `unauthorized_field` 闭环拒绝，且零部分泄露、零磁盘落盘；
   - 私有/受限字段（如 `reader.library_private_token`、`autoterm.shell_priv_env_key`、`desktop.host_internal_salt`）仅对所属主体可见可写，且不写入明文 `.at` 投影、不向他方变更流泄露任何字段名或写事件。
2. **乐观并发、冲突提示与无损合并**：
   - 每模块持久化单调递增 `revision` 与字段级 `field_revisions` / `updated_by`；
   - 同字段并发修改或 `strict_cas` 陈旧修订写入返回结构化 `revision_conflict`（含逐字段 `base_value` / `current_value` / `proposed_value` / `current_writer` 供 UI 冲突提示），磁盘原值不受影响；
   - `merge_disjoint` 策略在内核锁内执行字段级不交合并（对齐 `state-files.md` SD-02），保住双边不冲突修改并在任意字段重叠时退回 `revision_conflict`。
3. **跨界面变更通知、双边刷新与显式覆盖**：
   - 每次提交写入在内核锁保护下追加结构化变更事件（`events.jsonl`，有界轮转）并通知进程内订阅者（`catch_unwind` 故障隔离）；
   - `poll_changes(caller, since_seq)` 按调用者字段读权限严格过滤事件，驱动设置中心与应用内设置页双向刷新；
   - `resolve_effective_view` 实现「模块默认 → 共享持久化 → 显式本地覆盖」分层求值，确保共享变更刷新未覆盖字段同时保留显式覆盖，独立/离线应用随时可用本地默认。
4. **目标产品离线维护与写安全**：
   - 维护允许的本地设置不以目标产品（`018-book-reader`、`auto-term`、`015-notes`）在线为前提；设置中心在目标产品完全离线时即可读写其获准字段并原子落盘（`File::try_lock` + `create_new` 临时文件 + `sync_all` + `rename` + `.bak` 单代备份 + `apps/<mod>/config.at` 同步投影），目标产品后续上线即读到最新值与修订号；
   - 拒绝 `..` 路径穿越、符号链接与超限读取，损坏 JSON 自动留存 `.corrupt.bak` 并返回 `corrupt_store` 闭环报错。
5. **跨进程验真与平台签收边界**：
   - 在 `host/desktop/src/main.rs` 接入 `--acs-settings-op`（真实多进程设置中心 × 嵌入页操作入口）与 `--acs-settings-verify`（进程内观察者隔离与损坏态自检）；
   - `scripts/tests/verify_acs_settings.py`（V-01..V-07）以多个独立 OS `ui-desktop` 进程验证双向刷新、冲突提示/合并、未授权拒绝、目标离线维护、6 进程并发锁完整、显式覆盖与观察者故障隔离；
   - Spark Linux ARM64 完成全量 Rust 单测与真实多进程端到端验真；Windows AMD64 / Aunix 原生桌面多窗口实机渲染刷新保持在目标主机签收边界内。

## 执行任务

- [x] **T-01**: 实现 `host/desktop/src/acs_settings.rs`（`acs.settings/1` 模块 Schema、字段级 ACL、内核锁与 `.bak`/`.at` 原子写、冲突提示与不交合并、权限过滤事件流、显式覆盖求值与 CLI 入口）。
- [x] **T-02**: 在 `host/desktop/src/main.rs` 接入 `pub mod acs_settings;` 与 `--acs-settings-op` / `--acs-settings-verify`。
- [x] **T-03**: 落盘规范 `docs/specs/shell/acs-settings-reuse.md` 与端到端验真脚本 `scripts/tests/verify_acs_settings.py`（V-01..V-07）。
- [x] **T-04**: 构建 `os-desktop` 并运行全量 Rust `acs` 单测、`verify_acs_settings.py` 及全部既有 ACS 回归门禁（`verify_acs_discovery_multidep.py`、`verify_acs_discovery.py`、`verify_acs_clipboard.py`、`verify_acs_screenshot.py`、`verify_acs_syslog.py`、`verify_acs_release.py`）。
- [x] **T-05**: 独立只读 Review（Round 2 `pass`，`7ca5c46`）、修复全部发现、合并归档、更新 `docs/roadmaps/autoos-capability-system.md`、推送并清理工作树与临时产物。
