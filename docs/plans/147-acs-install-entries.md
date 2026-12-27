---
plan_id: PLAN-147
status: executing              # drafting → executing → execution_done → reviewed → archived
feature_name: acs-install-entries
author: [antigravity]
created_at: 2026-12-28
updated_at: 2026-12-28

supersedes_spec_components: []
new_spec_components: [shell/acs-install]
touched_goals: []

affects: [docs/specs/shell/acs-install.md, docs/roadmaps/autoos-capability-system.md]
current_step: 2
total_steps: 6
---

# [PLAN-147] ACS-04 软件安装统一入口协调与 `auto.install/1` 跨入口对账（`acs.install/1`）

## 变更摘要

对齐 [AutoMan install-provider](../../../auto-man/docs/specs/software/install-provider.md) / [install-ui](../../../auto-man/docs/specs/software/install-ui.md)（`auto.install/1`）与 [Design 08](../design/08-software-installation.md)，在 AutoOS 桌面宿主（`host/desktop`）落地 **ACS-04 安装入口**宿主能力协调服务（合同 `acs.install/1`，透传并严检 `interface_version = "auto.install/1"`）：

1. **三类入口共享同一计划、任务与清单**：`cli`（`auto-cli`/`auto-man`）、`manager_window`（`auto-store`/`install-ui`）与 `embedded_entry`（`auto-os-config`/`auto-launcher`/`installfp`）读写同一按主体隔离的目录、预览计划、任务队列、幂等键索引与实际清单。
2. **用户确认严格绑定目标**：`plan` 生成绑定 `(principal, plan_id, op, provider, package_id, target_version, scope, catalog_revision, state_token)` 的 SHA-256 `confirmation_digest` 与 10 分钟有效期；`submit` 校验摘要、未过期（含时钟倒退）、目录与状态未漂移（`state_changed`）及幂等键（同键同目标返 `existing`，同键异目标返 `idempotency_conflict`）。
3. **关闭窗口可重查、失败取消绝不显示为已安装**：关闭管理窗/嵌入页绝不取消已提交任务，重开读回权威任务与清单；仅对账成功的 `succeeded` 才更新 `inventory` 与 `state_token`，`failed`/`cancelled`/`interrupted` 绝不标记为已安装；`retry` 仅对可重试失败/中断任务返回新 `Plan`，不自动提交或激活。
4. **归属保护与系统安装器严格分离**：`Ownership::System`（预装）与 `Ownership::External`（他方安装）严格只读（`not_managed`）；未支持平台条目禁写；系统安装器（`ItemKind::SystemInstaller` / `autonix-installer`）与用户软件安装入口严格隔离（`system_installer_separated`）；错接口版本或只读调用方在访问后端前即拒（`backend_call_count == 0`）。

## 验收标准

1. `cargo test -p os-desktop --offline -- acs` 全绿（`acs_install.rs` 0 warning）。
2. `python3 scripts/tests/verify_acs_install.py --binary <ui-desktop> --case all` 6/6 PASS，且全量 20 套 `ui-desktop` ACS E2E 回归 0 overrun 全过。
3. 独立只读复审通过（`verdict: pass`，0 未解 P0/P1/P2），规范、复审记录、报告与路线图 `ACS-04` 同步归档推送 `origin/main`。

## 执行步骤

- [x] Step 1：创建隔离 worktree `.wt/os-147` 并通过 `scripts/new-plan.sh` 分配 `PLAN-147`。
- [ ] Step 2：编写 `docs/specs/shell/acs-install.md`、`host/desktop/src/acs_install.rs`、`main.rs` CLI 与 `scripts/tests/verify_acs_install.py`。
- [ ] Step 3：构建并运行全量 Rust `acs` 单测与 `verify_acs_install.py`（V-01..V-06）。
- [ ] Step 4：提交并完成独立只读复审直至 `pass`（0 P0/P1/P2）。
- [ ] Step 5：运行全量 20 套 `ui-desktop` ACS E2E 回归验证无任何回归。
- [ ] Step 6：落盘复审记录/报告、更新路线图 `ACS-04`、归档、推送 `origin/main` 并清理 worktree。
