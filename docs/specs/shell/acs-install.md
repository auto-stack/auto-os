# AutoOS 软件安装统一入口协调契约（`acs.install/1` / `auto.install/1`）

- **状态**：active（as-built @ PLAN-147 / ACS-04）
- **接口**：宿主协调 `acs.install/1`，透传并校验上游版本化接口 `auto.install/1`（`schema_version: 1`）
- **实现**：`host/desktop/src/acs_install.rs`、`host/desktop/src/main.rs`（`--acs-install-op` / `--acs-install-verify`）
- **对齐上游**：[auto-man/docs/specs/software/install-provider.md](../../../../auto-man/docs/specs/software/install-provider.md)、[install-ui.md](../../../../auto-man/docs/specs/software/install-ui.md)、[Design 08](../design/08-software-installation.md)
- **验真脚本**：`scripts/tests/verify_acs_install.py`（V-01..V-06）

## 1. 三类入口统一与前置鉴权

1. **三类入口同源**：`cli`（`auto-cli`/`auto-man`）、`manager_window`（`auto-store`/`install-ui`）与 `embedded_entry`（`auto-os-config`/`auto-launcher`/`installfp`）共享同一按主体隔离的目录、预览计划、任务队列、幂等键索引与实际已安装清单。
2. **前置接口与权限拦截**：任何 `interface_version != "auto.install/1"` 或只读调用方（`readonly-viewer`）请求写操作（`plan`/`submit`/`drive`/`retry`）在接触后端前即被拒绝，`backend_call_count` 恒为 `0`。
3. **系统安装器严格分离**：`ItemKind::SystemInstaller`（如 `autonix-live-installer`）或系统安装器调用方（`autonix-installer`）一律被用户软件安装入口拒绝（`system_installer_separated`），与系统安装器彻底分轨。

## 2. 目录、归属与目标绑定确认

1. 目录搜索为纯文本匹配，永不执行 shell；单调 `query_rev` 防止旧查询结果覆盖新查询。
2. `Ownership::System`（镜像预装）与 `Ownership::External`（他方安装）严格只读，写操作返回 `not_managed`；`Availability::Unsupported` 返回 `platform_unsupported`；未就绪的 `ItemKind::Environment` 返回 `unsupported_action`。
3. `plan` 生成 10 分钟有效的一次性预览，并计算绑定 `(principal, plan_id, op, provider, package_id, target_version, scope, catalog_revision, state_token)` 的 SHA-256 `confirmation_digest`；`plan` 不改动清单或任务队列。
4. `submit` 必须携带匹配的 `confirmation_digest`（不匹配返回 `confirmation_mismatch`），校验未过期/无时钟倒退（`plan_expired`）、目录修订与 `state_token` 未变化（`state_changed`）、未重复消费（`plan_unknown`）与幂等键语义（同键同目标返 `existing` 与同一 `task_id`，同键异目标返 `idempotency_conflict`）。

## 3. 窗口生命周期、对账终态与重试

1. 关闭窗口（`close-window`）绝不取消已提交任务；`can_exit` 仅在 `open_windows == 0 && !has_active_tasks` 时为 `true`。重开任意入口均读回同一权威任务与清单。
2. `drive` 仅限权威执行器（`auto-man`/`desktop-host`）调用，UI 与嵌入入口不得自驱或伪造成功；写入前重新核对实时目录与归属（拒绝越权接管 `System`/`External` 或已被重分类为系统安装器/不支持的条目）；仅 `succeeded` 更新 `inventory` 与 `state_token`，`failed`、`cancelled`、`interrupted` 绝不将软件标记为已安装（升级/卸载失败时既有已安装版本保持不变）；终态不可逆。
3. `retry` 仅允许用于 `failed`/`interrupted` 且 `retryable = true` 的任务，仅返回绑定当前状态的新 `Plan`，不自动提交或激活；成功、已取消或不可重试任务返回 `unsupported_action`。

## 4. 平台验证边界

- **Spark Linux ARM64**：已对编译后 `ui-desktop` 多进程通过 Rust `acs` 单测、`verify_acs_install.py`（V-01..V-06）及全量 20 套 `ui-desktop` ACS E2E 回归；同时在独立复核中对接 `auto-man` 既有归档规范 `auto.install/1`。
- **未签收边界**：Autonix NixOS 真机 Nix 用户 profile 实装、Windows x64 WinGet/AutoPacs 实机首装与独立 Auto Store 图形窗口交互保持 `auto-man`、`auto-store` 与目标主机签收边界。
