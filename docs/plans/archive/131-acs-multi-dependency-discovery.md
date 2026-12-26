---
plan_id: PLAN-131
status: archived                # drafting → executing → execution_done → reviewed → archived
feature_name: acs-multi-dependency-discovery
author: [antigravity]
created_at: 2026-12-26
updated_at: 2026-12-26

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-multi-dependency-discovery]
touched_goals: [ACS-02]

affects:
  - apps.manifest
  - host/desktop/src/acs_discovery.rs
  - host/desktop/src/main.rs
  - docs/specs/shell/acs-multi-dependency-discovery.md
  - scripts/tests/verify_acs_discovery_multidep.py
current_step: 5
total_steps: 5
---

# [PLAN-131] ACS-02 发现与多依赖冷启动链（acs-multi-dependency-discovery）

## 变更摘要

落实 [ACS 路线 §4 ACS-02](../../roadmaps/autoos-capability-system.md#acs-01) 与现状启动链核查发现的缺口（`pac.at` / `app_registry` 此前仅支持单 `daemon:`，导致 `015-notes` 无法同时冷启 `013-todo`、`016-calendar` 未声明 `013-todo`、`018-book-reader` 无法同时声明 `015-notes` 与 `auto-lookup`，且 `verify_autotodo_assembly.py` 依赖手工预启 `work-items-service.exe` 与 Windows 硬编码路径）：

1. **多依赖声明扩展与单依赖向后兼容（`apps.manifest` + `host/desktop/src/acs_discovery.rs`，`acs.discovery/1`）**：
   - 在 `apps.manifest` 中为三个样本应用新增向后兼容的可选 `daemon_deps` 数组（`auto-ui` `OsManifestApp` 宽容忽略未知字段，零回归）：
     - `015-notes`：`[{ "daemon": "015-notes", "required": true }, { "daemon": "013-todo", "required": false }]`
     - `016-calendar`：`[{ "daemon": "013-todo", "required": false }]`
     - `018-book-reader`：`[{ "daemon": "015-notes", "required": false }, { "daemon": "auto-lookup", "required": false }]`
   - 保留原单依赖应用（`027-file-manager`、`auto-get` 等）不变，缺省无 `daemon_deps` 时自动回退单 `daemon` 声明。
2. **宿主多依赖冷启动协调器（`host/desktop/src/acs_discovery.rs`）**：
   - **每作用域单活跃实例**：按 `(user, instance_key, port, data_root)` 计算规范作用域哈希，通过端口独占锁文件（`port-<p>.lock`）+ 锁内二次健康探活 + 原子写入实例标记（`port-<p>.instance.json`），确保多应用并发冷启同一服务时**仅 spawn 一次**并复用已核验实例。
   - **可选项降级不拖垮主功能**：必填依赖（`required: true`）缺席/不可达/拒绝时具名拒绝启动（`Refused`）并剥离陈旧环境变量；可选依赖（`required: false`）不可用时记录 `optional_degraded`、剥离其陈旧环境变量键，主应用照常启动。
   - **严格拒绝四类异常**：
     - 错版本（`wrong_interface`）：`/api/health` 返回不同接口版本，绝不复用、绝不覆写启动、绝不投递凭据；
     - 错主体（`principal_denied` / `credential_unavailable`）：未在 `consumer_credentials` 登记或策略缺凭据，绝不泄露他方凭据；
     - 旧/异域实例（`instance_scope_mismatch` / `stale_or_unmanaged_instance`）：端口活监听与不同 `data_root`/`instance_key` 标记冲突，或 `strict_identity: true` 下存在无标记/PID 失配的未受管占用者时明确拒绝；若旧进程已死（`NoListener`），锁内清理陈旧标记并冷启新实例且递增 `generation`；
     - 环境变量键冲突（`env_key_collision`）与公开 manifest 疑似明文凭据（`secret_in_public_env`）直接具名拒绝，诊断与日志仅输出 `sha256:12` 脱敏指纹。
3. **真实子进程冷启动验真与装配审计**：
   - 在 `host/desktop/src/main.rs` 接入 `--acs-discovery-resolve --manifest <path> --scope-dir <dir> --app <id>` 与 `--acs-discovery-audit --manifest <path>`；
   - `scripts/tests/verify_acs_discovery_multidep.py` 启动**真实 OS HTTP 子进程**（不预先手工启动服务！）验证 V-01..V-06：Notes / Calendar / Reader 顺序与并发冷启、单实例复用、可选项降级、错版本/错主体/旧实例拒绝、原单依赖兼容以及真实 `apps.manifest` 静态与回归审计（含对 `verify_autotodo_assembly.py` 覆盖缺口的显式对账）。
4. **平台签收边界**：
   - Spark Linux ARM64 完成全量 Rust 单测与真实 OS 子进程冷启动端到端验证；Windows AMD64 原生桌面 `GetExtendedTcpTable` PID 表实机核验与真实桌面 GUI 窗口拉起保持在目标主机签收边界内。

## 执行任务

- [x] **T-01**: 实现 `host/desktop/src/acs_discovery.rs` 多依赖声明解析、作用域单实例锁/标记协调、健康探活、凭据解析与防冲突合并、`--acs-discovery-resolve` / `--acs-discovery-audit` CLI。
- [x] **T-02**: 在 `apps.manifest` 为 `015-notes`、`016-calendar`、`018-book-reader` 补充向后兼容的 `daemon_deps` 声明，并在 `host/desktop/src/main.rs` 接线。
- [x] **T-03**: 落盘规范 `docs/specs/shell/acs-multi-dependency-discovery.md` 与端到端验真脚本 `scripts/tests/verify_acs_discovery_multidep.py`（V-01..V-06）。
- [x] **T-04**: 构建 `os-desktop` 并运行全量 Rust `acs` 单测、`verify_acs_discovery_multidep.py` 及全部既有 ACS 回归门禁（`verify_acs_discovery.py`、`verify_acs_release.py`、`verify_acs_clipboard.py`、`verify_acs_screenshot.py`、`verify_acs_syslog.py`）。
- [x] **T-05**: 独立只读 Review（Round 2 `pass`，`af18286`）、修复全部发现、合并归档、更新 `docs/roadmaps/autoos-capability-system.md`、推送并清理工作树与临时产物。
