---
plan_id: PLAN-130
status: archived                # drafting → executing → execution_done → reviewed → archived
feature_name: acs-downloads-reconciliation
author: [antigravity]
created_at: 2026-12-26
updated_at: 2026-12-26

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: []
touched_goals: [ACS-01]

affects:
  - docs/specs/communication/downloads-featurepack-hosting.md
  - docs/plans/DEBTS.md
  - docs/roadmaps/autoos-capability-system.md
  - scripts/fp_provision_downloads_policy.py
  - scripts/tests/verify_acs_downloads.py
current_step: 5
total_steps: 5
---

# [PLAN-130] ACS-01 下载服务对账与托管契约统一（acs-downloads-reconciliation）

## 变更摘要

依据 [ACS 路线 §4 ACS-01](../../roadmaps/autoos-capability-system.md#acs-01) 与 [DEBTS · ACS-DOWNLOADS-CONTRACT](../DEBTS.md#acs-downloads-contract)，以组合固定提交（`auto-get 0b49579`、`auto-scape c53af8d`、`auto-explorer 62ed98b`）和真实编译的 `downloads-service` 二进制完成下载服务全链路对账，消除托管规格、策略签发与产品行为之间的漂移：

1. **跨平台策略签发与存量升级工具（`scripts/fp_provision_downloads_policy.py`）**：
   - 与 Windows [fp_provision_downloads_policy.ps1](../../../scripts/fp_provision_downloads_policy.ps1) 保持逐字段一致的三主体（`auto-get-center`、`auto-explorer`、`auto-scape`）策略结构与默认直提权限（`submit/get/list/pause/resume/cancel/retry` + `receipt`）。
   - 升级存量机器旧策略（旧 `auto-scape` 仅含 `handoff_*`）时保留全部已有合法 64 位十六进制凭据、加文件锁并原子替换，支持 `--check` 审计现有策略形态（`unified_direct_submit` / `legacy_handoff_only` / `invalid`）以及显式 `--keep-legacy-handoff` 过渡选项。
2. **真实 `downloads-service` 六组端到端对账验证（`scripts/tests/verify_acs_downloads.py`）**：
   - **V-01 统一直提、下载中心同 ID 接续与 Explorer 跨主体拒绝**：浏览器（`auto-scape`）经 `/api/submit` 提交任务 → 下载中心（`auto-get-center`）以同一 `task_id` 查看、暂停、继续、查回执并完成落盘（1 任务、1 文件、精确 SHA-256）→ Explorer（`auto-explorer`）读/控浏览器任务全部 `403 permission_denied`，仅能提交与控制自有目录任务。
   - **V-02 旧策略拒绝、兼容协议实证与存量无损升级**：旧手递（handoff-only）策略下 `auto-scape` 直提 `/api/submit` 返回 `403 permission_denied`（0 任务）；同服务仍保留 `/api/handoff/prepare` + `/api/handoff/confirm` 兼容链路；运行升级脚本后三主体凭据零变化，同一旧凭据立即直提成功（`PolicyLoader` 逐请求热读）。
   - **V-03 提交回复丢失与同 `request_id` 幂等重试**：经真实故障注入 TCP 代理丢弃 `/api/submit` 响应包后重放同一 `request_id`，核验返回同一 `task_id`、总任务数 `1`、磁盘落盘数 `1`、SHA-256 精确一致；同 `request_id` 异参返回 `409 conflict` 且任务数仍为 `1`。
   - **V-04 提交结果未知超时回退竞态实测（回应 `DEBTS.md`）**：实测两种竞态：
     - 竞态 A（浏览器回退先写目标文件）：`downloads-service` 遵守不覆盖契约以 `destination_exists` 失败，磁盘仍仅 1 文件无静默覆盖；
     - 竞态 B（服务先完成 `foo.bin` 后浏览器超时回退）：目标已落盘，若浏览器回退端像 WebView2 默认改名 `foo (1).bin` 而不先核查既有目标，将产生 2 份落盘文件——按实测在 `DEBTS.md` 单列产品缺陷 `ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP`。
   - **V-05 浏览器中途退出、目录越界与服务不可达**：浏览器提交慢速流后立即断连退出，服务仍完成任务并仅落 1 文件；`auto-scape` 越界写 `Downloads/AutoGet` 或 `Downloads/` 根返回 `403 permission_denied`；服务不可达返回连接拒绝且 0 残留文件。
   - **V-06 托管模式严检（`DOWNLOADS_HOSTED=1`）**：拒绝命令行参数（退出码 2）、拒绝缺/坏策略（退出码 2），合法环境变量正常启动并返回 `downloads.fpack/1` 健康契约。
3. **修正托管规格与关闭债务**：
   - 更新 [downloads-featurepack-hosting.md](../../specs/communication/downloads-featurepack-hosting.md)，区分默认直提协议与旧 `/api/handoff/*` 兼容协议，明确存量机器策略升级路径与固定组合 pin；
   - 关闭 [DEBTS.md](../DEBTS.md#acs-downloads-contract) 中的 `ACS-DOWNLOADS-CONTRACT`，并按实测与源码核查单列 `ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP`；
   - 更新 [ACS 路线](../../roadmaps/autoos-capability-system.md#acs-01) 状态与证据（明确区分 Spark Linux ARM64 实测与 Windows WebView2/TCP 表实机边界）。

## 执行任务

- [x] **T-01**: 实现跨平台策略签发与存量升级工具 `scripts/fp_provision_downloads_policy.py`（含锁、原子写、凭据保留、`--check` 审计）。
- [x] **T-02**: 实现针对真实 `downloads-service` 二进制的六组对账验证脚本 `scripts/tests/verify_acs_downloads.py`（V-01..V-06）并全量实测通过（每例 `<= 10.000s`）。
- [x] **T-03**: 修正 `docs/specs/communication/downloads-featurepack-hosting.md`，明确默认直提、兼容手递与升级路径。
- [x] **T-04**: 更新 `docs/plans/DEBTS.md`（关闭 `ACS-DOWNLOADS-CONTRACT`，按实测单列 `ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP`）与 `docs/roadmaps/autoos-capability-system.md`。
- [x] **T-05**: 独立只读 Review、修复全部发现、合并归档、推送并清理工作树与临时产物。
