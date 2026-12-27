# PLAN-147 独立复审记录（ACS-04 软件安装统一入口协调）

- **计划编号**：`PLAN-147`（`ACS-04`）
- **合同**：`acs.install/1`（透传并校验 `auto.install/1`）
- **复审轮次**：2 轮（Round-1 `7b74669` → `needs_fix`；Round-2 `88bf74e` → **`pass`**）
- **复审方式**：独立只读子代理代码审计 + `verify_acs_install.py` + 11 组（20+ 攻击向量）`/tmp` 实机对抗探测

## Round-1 发现与闭环（`7b74669` → `88bf74e`）

| 级别 | 编号 | 问题摘要 | 修复提交与验证 |
|---|---|---|---|
| P0 | #1 | UI 与嵌入调用方（`installfp`/`auto-store` 等）可调用 `drive_task` 伪造 `Succeeded` 清单或取消/打败任务 | `88bf74e`：新增 `check_caller_runner` 严限 `drive_task` 仅允许 `auto-man`/`desktop-host` 且前置拦截（零 `backend_call_count` 增长），同步写入规范 §3.2（`RE-PROBE 1 PASS`） |
| P0 | #2 | `drive_task` 未在执行前复核实时目录策略与归属，`submit_plan` 允许对同应用并发提交冲突任务 | `88bf74e`：`submit_plan` 拒绝同 `(principal, app_id)` 并发活跃任务（`state_changed`）；`drive_task` 在 `Succeed` 前全量复核实时目录（非 `SystemInstaller`/`Unsupported`/`Environment` 未就绪、目标与动作匹配）与实时归属（拒接管 `System`/`External`），非成功终态写回真实观察 `after_version`（`RE-PROBES 2A/2B/3/4 PASS`） |
| P1 | #3 | `open_window`/`close_window` 允许 `readonly-viewer` 触盘、劫持他人窗口并建幽灵主体 | `88bf74e`：改用 `check_caller_write`，`close_window` 对未知主体或未开窗口只读返回零落盘（`RE-PROBE 5 PASS`） |
| P1 | #4 | 同修订号重设目录（或修订回退）绕过 `state_changed` 校验 | `88bf74e`：新增单调 `catalog_gen: u64` 编入 `PlanRecord` 与 `confirmation_digest`，并在 `submit_plan` 复核实时目录目标与策略（`RE-PROBE 6 PASS`） |
| P1 | #5 | `validate_state` 漏检 `next_plan_seq`/`next_task_seq` 下界、TTL 上限、`idempotency_index` 一致性、`inventory` 上限与任务字段边界 | `88bf74e`：补全全部不变量校验与插前防碰撞守卫；9/9 篡改向量全量触发 `corrupt_state` 与 `.corrupt.bak.*` 隔离（`RE-PROBE 9 PASS`） |
| P1 | #6 | `ItemKind::Environment` 未就绪守卫在 `build_plan_locked` 与 `derive_actions` 不一致 | `88bf74e`：在 `build_plan_locked`/`submit_plan`/`drive_task` 统一补齐 `Environment && !support_install` 拒绝（`RE-PROBE 8 PASS`） |
| P2 | #7 | 被拒绝的 `submit_plan` 持久化递增后的 `backend_call_count` | `88bf74e`：仅在受理（`created`）或幂等重放（`existing`）时递增 `backend_call_count`（`RE-PROBE 7 PASS`） |
| P2 | #8 | `autonix-installer` 调用 `set-catalog`/`seed-inventory` 返回 `permission_denied` 而非 `system_installer_separated` | `88bf74e`：前置 `check_caller_read` 统一返回 `system_installer_separated`（`RE-PROBE 10 PASS`） |
| P2 | #9 | `seed_inventory` 缺少条数上限与重复 ID 校验 | `88bf74e`：拒绝重复 `id`（`invalid_schema`）并限制 `<= MAX_CATALOG_ITEMS`（`RE-PROBE 11 PASS`） |

## Round-2 结论

- **Verdict**：**`pass`**（`0 P0 / 0 P1 / 0 P2`）
- **验证摘要**：
  - `cargo test -p os-desktop --offline -- acs`：`63 passed; 0 failed`（`acs_install.rs` 0 warning）。
  - `python3 scripts/tests/verify_acs_install.py --binary <ui-desktop> --case all`：`6/6 PASS`（V-01..V-06）。
  - 独立对抗探测 11/11 组（20+ 攻击向量）全过。
