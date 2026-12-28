# PLAN-147 结项报告：ACS-04 软件安装统一入口协调（`acs.install/1` / `auto.install/1`）

- **状态**：已归档（AutoOS 宿主安装入口协调完成并验收通过）
- **路线项**：`ACS-04`（`docs/roadmaps/autoos-capability-system.md#acs-07`）
- **实现提交**：`7b74669`（初版实现）+ `88bf74e`（Round-1 全部 9 项 P0/P1/P2 修复，Round-2 `pass`）
- **平台边界**：Spark Linux ARM64 已对编译后 `ui-desktop` 多进程与全量 20 套 ACS E2E 回归实测验收；Autonix NixOS 真机 Nix 用户 profile 实装、Windows x64 WinGet/AutoPacs 实机首装与独立 Auto Store 图形窗口交互保持 `auto-man`、`auto-store` 与目标主机签收边界。

## 交付清单

1. **宿主软件安装统一入口协调服务**：[host/desktop/src/acs_install.rs](../../host/desktop/src/acs_install.rs)
   - **三类入口共享同一计划与任务**：`cli`（`auto-cli`/`auto-man`）、`manager_window`（`auto-store`/`install-ui`）与 `embedded_entry`（`auto-os-config`/`auto-launcher`/`installfp`）共享按主体隔离的目录、预览计划、任务队列、幂等索引与清单；错接口版本（非 `auto.install/1`）或只读调用方（`readonly-viewer`）前置拒权且 `backend_call_count` 零增长。
   - **目标绑定用户确认与漂移防护**：SHA-256 `confirmation_digest` 绑定 `(principal, plan_id, op, provider, package_id, target_version, scope, catalog_revision, catalog_gen, state_token)`，严格拦截摘要失配、过期/时钟倒退、同修订号篡改/版本漂移、同应用并发活跃任务与幂等键冲突。
   - **关闭窗口可重查、权威执行器驱动与失败取消绝不标已安装**：关闭窗口不取消已提交任务（`can_exit` 仅在无开窗且无活跃任务时为真）；`drive` 严限 `auto-man`/`desktop-host` 且写入前复核实时目录策略与归属（绝不越权接管 `System`/`External`）；仅 `succeeded` 更新清单，`failed`/`cancelled`/`interrupted` 绝不显示为已安装；`retry` 仅对可重试失败/中断任务返回新 `Plan`。
   - **系统安装器与归属边界**：`Ownership::System`/`External` 只读（`not_managed`），不支持平台与未就绪 `Environment` 禁写，`ItemKind::SystemInstaller` 与 `autonix-installer` 全链路严格分离（`system_installer_separated`）。
2. **CLI 入口、规范与验真脚本**：[host/desktop/src/main.rs](../../host/desktop/src/main.rs)（`--acs-install-op` / `--acs-install-verify`）、[docs/specs/shell/acs-install.md](../specs/shell/acs-install.md)、[scripts/tests/verify_acs_install.py](../../scripts/tests/verify_acs_install.py)（V-01..V-06）、[docs/reviews/plan-147.md](../reviews/plan-147.md)。

## 实测验证结果

| 验证项 | 命令 | 结果 |
|---|---|---|
| Rust ACS 全量单测 | `cargo test -p os-desktop --offline -- acs` | `63 passed; 0 failed`（0 warning） |
| ACS-04 E2E 验真 | `python3 scripts/tests/verify_acs_install.py --binary <ui-desktop> --case all` | `6/6 PASS`（V-01..V-06，0 overrun） |
| 独立复审 Round-2 | 独立只读子代理审计 + 11 组（20+ 攻击向量）对抗探测 | **`pass`**（0 P0 / 0 P1 / 0 P2） |
| 全量 `ui-desktop` ACS 回归 | 全部 20 套 `ui-desktop` `scripts/tests/verify_acs_*.py` | **20/20 套件全过（121/121 用例 PASS，0 overrun）** |
