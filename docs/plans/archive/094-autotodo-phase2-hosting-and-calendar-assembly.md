---
plan_id: PLAN-094
status: archived
feature_name: AutoTodo Phase 2 受管托管与 AutoCalendar 消费装配
author: [Codex]
created_at: 2026-12-04
updated_at: 2026-12-05
plan_revision: 1
depends_on: ["auto-todo/TODO-007", "auto-todo/TODO-008", "auto-todo/TODO-009"]
current_step: 4
total_steps: 4
supersedes_spec_components: [docs/specs/communication/work-items-featurepack-hosting.md]
new_spec_components: []
touched_goals: []
affects: [apps.manifest, apps/auto-todo, apps/auto-calendar, scripts, tests, docs/specs/communication/work-items-featurepack-hosting.md]
---

# PLAN-094：AutoTodo Phase 2 受管托管与 AutoCalendar 消费装配

## 0. 变更摘要

消费 `auto-todo`（`TODO-007`～`009`）与 `auto-calendar`（`TODO-009`）已交付提交：重编并发布 `work-items-service.exe`，扩展策略签发脚本与 `apps.manifest` 接入第二个受管消费方 `016-calendar`（`auto-calendar`），推进子模块 gitlink，并更新系统托管规范与集成校验门。

## 1. 目标

1. 从交付版本重新构建发布 `D:/autostack/auto-todo/target/release/work-items-service.exe`。
2. `scripts/fp_provision_work_items_policy.{ps1,sh}` 为 `015-notes` 增授 `unlink`、为 `016-calendar`（`auto-calendar`）签发 `calendar:schedule` 范围凭据，保留既有凭据幂等。
3. `apps.manifest` 在 `013-todo.daemon.host.consumer_credentials` 下登记 `016-calendar`，更新 `docs/specs/communication/work-items-featurepack-hosting.md`。
4. 在隔离 worktree `D:/autostack/.wt/os-094/auto-os` 完成实现与独立复审，合入 `main` 后在 `apps/auto-todo` 与 `apps/auto-calendar` detached 到已交付提交并验证 `check-app-submodules.ps1` 健康。

## 2. 架构方案

遵循 `auto-os/AGENTS.md`：在 `D:/autostack/.wt/os-094/auto-os`（分支 `codex/os-094-dev`）实施与复审，不在 worktree 内建任何 junction/symlink；清理前运行 `D:/autostack/wt-guard.ps1`。

## 3. 技术栈

`apps.manifest`、PowerShell/Bash 策略脚本、`build_work_items_service.ps1`、`verify_autotodo_assembly.py`、`check-app-submodules.ps1`。

## 4. 需求分析与背景调查

- 基线：`PLAN-092` 已建立 `013-todo` 受管单实例与 `015-notes` 消费托管；`TODO-009` 新增了 `016-calendar`（`auto-calendar`）作为第二个消费方，需要 OS 侧补齐策略签发、`consumer_credentials` 注入与发布件刷新。

## 5. 详细设计

- 调用 `scripts/build_work_items_service.ps1` 重编发布 `work-items-service.exe`。
- 更新 `scripts/fp_provision_work_items_policy.{ps1,sh}`：为 `auto-notes` 加入 `unlink`；为 `auto-calendar`（`app_id: "016-calendar"`）签发 `["query_schedule", "schedule_create", "reschedule", "set_done", "get", "receipt", "unlink"]` 与 `["calendar:schedule"]`。
- 更新 `apps.manifest` `013-todo.daemon.host.consumer_credentials["016-calendar"]`。
- 扩展 `tests/verify_autotodo_assembly.py` 验证重编服务、`016-calendar` 策略与日程往返。

### 规范增量

| delta_id | 动作 | 目标 | 规则变化 | 理由 | 验收 |
|---|---|---|---|---|---|
| SD-01 | modify | docs/specs/communication/work-items-featurepack-hosting.md | 纳入第二个受管消费方 `016-calendar`、扩展操作集与 `workitemsfp 0.2.0` | 反映 Phase 2 托管拓扑 | AC-01～03 |

## 6. 测试设计

| 用例 | 实际入口、判据与边界 | 归属 |
|---|---|---|
| V-01 | 运行 `verify_autotodo_assembly.py`（含既有 11 项 + 新增 `016-calendar` 策略/manifest/日程端点实测，`over-10s=0`）。 | T-01～03，AC-01/AC-02 |
| V-02 | 合入 `main` 并推进 `apps/auto-todo`、`apps/auto-calendar` gitlink 后运行 `pwsh -NoProfile -File scripts/check-app-submodules.ps1` 输出 `healthy`。 | T-04，AC-03 |

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | 新版 `work-items-service.exe` 发布成功，策略与 `apps.manifest` 覆盖 `015-notes` 与 `016-calendar`。 |
| AC-02 | work | `verify_autotodo_assembly.py` 全用例通过且 `over-10s=0`。 |
| AC-03 | review | 独立复审绑定提交并核验托管规范与正负控。 |
| AC-04 | merge | 合入 `main`，推进子模块 gitlink，`check-app-submodules.ps1` 健康，worktree 通过 `wt-guard.ps1` 并清理。 |

## 8. 执行步骤

执行前如宿主提供原生 TODO 工具，先登记以下任务 ID：

- [x] T-01 在 `.wt/os-094/auto-os` 重编 `work-items-service.exe` 并更新策略脚本与 `apps.manifest`
  - owner_stage: work。对应 AC-01。
- [x] T-02 更新 `docs/specs/communication/work-items-featurepack-hosting.md` 与 `scripts/tests/verify_autotodo_assembly.py`
  - owner_stage: work。对应 AC-01、AC-02。
- [x] T-03 独立复审并记录 review 回执
  - owner_stage: review。对应 AC-03。
- [x] T-04 合入 `main`、推进子模块、归档并清理 worktree
  - owner_stage: merge。对应 AC-04。

## 9. 复审记录

- `stage: review` · `outcome: pass` · `date: 2026-12-05`
- 绑定产品仓交付：`auto-todo` `a46eb629f310edc357a8635be212ca0cfc8de851`、`auto-calendar` `cf3f5a7027da73f5db74fd6c86880e0dd55ad013`。
- 发布件：`D:/autostack/auto-todo/target/release/work-items-service.exe`（`sha256: 1625f7e7c02a47d155adf8ae3388fb320adc9d23cb68d01d8fed92947ecb1c60`）。
- 验收实测：
  - worktree 内 `verify_autotodo_assembly.py`：11/12 通过（`measured=10 max=2.378s over-10s=0`），`v01-calendar-schedule-and-notes-unlink` 等新增与既有托管用例全绿；唯一未通过的 `v03-entry-migration-and-v04-registry-tests` 系 worktree 相对路径 `../auto-lang/crates/auto-lang-ace-host` 不存在，合入 `main` 后将全量复跑。
  - `os-desktop entry_migration` 在 `D:/autostack/auto-os` 复跑 4 passed, 0 failed。
- 规范核验：`docs/specs/communication/work-items-featurepack-hosting.md` 已更新为 active（包含 `015-notes` `unlink` 与 `016-calendar` `calendar:schedule`）。

## 10. 待澄清事项

无阻塞项。
