---
plan_id: PLAN-092
status: archived
feature_name: AutoTodo 系统装配与独立看板退役
author: [Codex]
created_at: 2026-12-02
updated_at: 2026-12-04
plan_revision: 1
depends_on: ["auto-todo/TODO-004", "auto-todo/TODO-005", "auto-todo/TODO-006"]
current_step: 7
total_steps: 7
supersedes_spec_components: [docs/specs/apps/kanban.md, docs/specs/apps/independent-repositories.md, docs/specs/shell/desktop-app-launch.md]
new_spec_components: [docs/specs/communication/work-items-featurepack-hosting.md]
touched_goals: []
affects: [apps.manifest, .gitmodules, apps/auto-todo, apps/auto-notes, apps/auto-kanban, shell, host/desktop, scripts]
---

# PLAN-092：AutoTodo 系统装配与独立看板退役

## 0. 变更摘要

消费 [AutoTodo 产品设计](../../../../auto-todo/docs/design/01-autotodo-work-items.md)、[产品路线图](../../../../auto-todo/docs/roadmap-v0.6.md)及首批产品交付。装配工作项服务和 AutoNotes 嵌入面板，在实际桌面切换前验证两种看板、旧入口连续与失败恢复，再撤下独立 Kanban 注册。

## 1. 目标

1. 固定 AutoTodo 和 AutoNotes 的已交付版本，在 Windows 桌面受管装配中启动，两个真实入口共享工作项实例。
2. 用两类旧板和既有桌面 pin 验证升级。迁移通过后，旧看板入口落到 AutoTodo 新看板视图。
3. 验证异常条件下能保留或恢复可用入口和数据。完成候选验收后撤下独立看板注册，确保容器臂与 manifest 臂都只呈现目标工作台。

## 2. 架构方案

AutoTodo 提供工作项服务及 UI 组件，AutoNotes 为首批宿主。AutoOS 负责固定交付版本、服务发现和就绪、按 App 授权、入口迁移及组合目录。保留 AutoTodo 的稳定注册 ID `013-todo`。旧 `kanban` 的已存入口由受支持的升级机制转入 AutoTodo 看板视图。T-01 先证明实际快捷方式、Dock pin、启动器和两臂解析路径，随后冻结迁移实现。

拟实施树 `D:/autostack/.wt/os-092/auto-os`，分支 `codex/os-092-dev`。OS 实施和复审使用同一树，app 发布来自独立 clone。正式变更前确认现有 gitlink、依赖源与无他方写入，跨仓解析执行环境、兄弟检出、主检出的规定顺序。

## 3. 技术栈

沿用 `apps.manifest`、`GET /api/health`、AutoUI 受管启动、现有 Windows 候选装配和桌面测试脚本。端口、服务版本和授权消费由 TODO-006 发布回执确定。Vue/VM 验收均从实际入口进入。

## 4. 需求分析与背景调查

用户于 2026-12-02 确认先完成设计和立项。组合取材基线为 AutoOS `f772a08`、AutoTodo `0510e05`、AutoKanban `1efe9aa`、AutoNotes `c6a5694`，work 重新锁定实际发布版本。

- `apps.manifest` 现有 `kanban` 与 `013-todo` 两个 active 记录，均有真实子模块目录。桌面启动规范 LD-04 的容器扫描可用目录名回退，变更需证明不存在幽灵或双注册。
- `shell/shell.at` 使用 `shell.dock.pinned` 相关状态。旧入口重定向能力有待实测。若宿主存储需要一次性迁移，先保留可恢复的状态和版本回执。
- [PLAN-064](../064-ace-desktop-and-app-migration-batches.md) 已分别登记 A01/Kanban、A13/Todo 运行时迁移及相关验收。切换前核其实际交付证据或经对应 Plan 正式修订的分工。PLAN-092 的立项本身不改变其验收职责。
- [FeaturePack 宿主契约](../../specs/communication/featurepack-v0.md)与[下载中心交付](../../specs/communication/downloads-featurepack-hosting.md)已有健康版本、App 身份、共享服务和发布件校验先例。同步重核独立进程、同版本对端归属及 [OS082-DAEMON-IDENTITY](../DEBTS.md) 所述缺口在新服务中的适用性。

## 5. 详细设计

1. **候选装配。** 收齐三项已交付 Plan 的回执及 AutoTodo/AutoNotes 固定源码版本。安装候选服务、组件和调用者凭据，真实启动时观察实例、数据根、版本和 App 授权。完成现有子模块健康检查。
2. **迁移演练。** 复制已支持的旧数据与配置，记录文件哈希、路径来源和旧入口状态。依 TODO-005 对账手动板与只读计划板，回访真实原文，证明失败后能继续使用原入口。候选在隔离数据根和桌面配置上验证。
3. **入口切换与退役。** 当部署准备切换时，收束对旧手动板的写入，确认最终快照和目标比对结果。持久迁移旧快捷入口及 Dock pin 到 AutoTodo 指定看板，保留其他入口和排序。验证下一次启动及重试后只有一个产品入口。随后成组处理 manifest、适用 gitlink / .gitmodules、README 及发现残留；保留独立 Git 仓库、旧数据与交付历史。
4. **恢复。** 未通过验收时保持旧应用可打开。已接受新增写入后的恢复保留新存储作为权威来源，先进行数据对账再开放旧写入口。禁止工作树链接，清理前运行 `D:/autostack/wt-guard.sh`。

### 规范增量

| delta_id | 动作 | 目标 | 规则变化 | 理由 | 验收 |
|---|---|---|---|---|---|
| SD-01 | add | docs/specs/communication/work-items-featurepack-hosting.md | 给出活动发现路径、发布版本、授权与共享实例 | 可核验的受管装配 | AC-01 |
| SD-02 | modify | docs/specs/shell/desktop-app-launch.md；docs/specs/apps/independent-repositories.md | 记录切换后的入口、注册与固定版本 | 桌面和组合目录对齐 | AC-03、AC-04 |
| SD-03 | retire | docs/specs/apps/kanban.md | 标记独立应用契约的退役状态，保留旧行为与迁移引用 | 历史可追溯 | AC-02～04 |

## 6. 测试设计

从声明的 Windows 候选桌面实际启动，使用 `pwsh -File scripts/check-app-submodules.ps1 -OsRoot <候选检出>`。工作阶段核实并复用 `scripts/verify-app-links.py` 和现有 FeaturePack 验证驱动的适用部分，记录旧入口和宿主真实启动结果，脚本断言与直接观测相互印证。以下用例均待实施。

| 用例 | 实际入口、判据与边界 | 归属 |
|---|---|---|
| V-01 | 从真实桌面并行启动 AutoTodo 和 AutoNotes，核同一个 listener、版本及数据根，写入和回读同一 ID。授权拒绝及错误对端/端口占用时，目标库无越权写入，现存进程保持可用。 | T-02/T-05，AC-01 |
| V-02 | 从候选组合的旧数据入口回读手动板字段、列内序和 Git 五态/原文，通过真实新入口打开两类板。失败前后核对快照、退出状态及可用的旧入口，重放无重复。 | T-03/T-05，AC-02 |
| V-03 | 带旧 Kanban pin 和未关联的相邻 pin 启动。触发旧入口到 AutoTodo 的目标看板，重复启动及尝试重迁移后验证无重复入口、相邻 pin 顺序持续、旧数据可恢复。 | T-04/T-05，AC-03 |
| V-04 | 用最后候选的实际注册表核对 active manifest 与带 pac.at 的容器发现路径，并验证兄弟旧 clone 在位时不会再注册旧产品；复核切换前的 064 职责记录。 | T-04/T-05，AC-04 |

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | V-01 经过真实候选桌面，记录固定版本、进程/实例、授权及共享数据的证据。 |
| AC-02 | work | 两种板已通过 TODO-005 及 V-02，对账和失败恢复可重放，原数据保全。 |
| AC-03 | work | V-03 通过，已存旧入口与 pin 落到 AutoTodo 看板，重复升级结果一致。 |
| AC-04 | work | V-04 及子模块健康门通过，组合注册只出现一个工作台；相关 064 职责已具名对账。 |
| AC-05 | review | 基于同一候选组合和依赖版本独立复审 V-01～04、回退语义与 SD-01～03。 |
| AC-06 | merge | 核实组合 pin 与交付源码对应、文档与实际注册一致，归档并记录最终回执。 |

## 8. 执行步骤

work 开始时，在宿主提供原生 TODO 工具的情况下登记以下任务 ID，通过实际验证后记录对应证据。

- [x] T-01 冻结发布依赖与切换路径
  - owner_stage: work。已核实三项已归档交付：TODO-004（`670c7f9`）、TODO-005（`029f12af`）、TODO-006（`auto-todo@cb99beb651491ad0b637c6e6ccbd8f579dd0fb61` / 交付 `35104d4eb2` / 复审 `85c0a98d4a` + `auto-notes@bda3279dfde91a260bb62cc14986f3c85adc49e8` / 交付 `41cb5330c8`、`workitemsfp 0.1.0`、`work-items.fpack/1`）；`auto-kanban` 历史基线 `1efe9aa8ed2596626bc4ca4c0c66ac948366231c` 原样保留。PLAN-064 对账：A01/kanban 与 A13/013-todo 当前均在上游 `auto-lang/PLAN-1216`（`ace-core` 包面/future）阻塞；PLAN-092 保留 PLAN-064 对 A13/013-todo 的既有归属，不单方面改写 PLAN-064 台账，仅记入 A01/kanban 退役说明。桌面入口存储确认：`desktop.conf`（`dock_pinned`）与 `desktop-storage.json`（`shell.desktop.icons`、`shell.dock.pinned`、`shell.desktop.hidden`）。对应 AC-01～04。

- [x] T-02 装配服务及首个消费方
  - owner_stage: work。已新增 `scripts/build_work_items_service.ps1` 并发布 `D:/autostack/auto-todo/target/release/work-items-service.exe`（`sha256: 9c2d66ea260e2e786cac0f3e962cd242aa7ca540316d2c78a20c37c8c5b7efab`）；新增 `scripts/fp_provision_work_items_policy.{ps1,sh}`；更新 `apps.manifest` `013-todo.daemon`（端口 17815、`work-items.fpack/1`、`strict_identity: true`、`015-notes` 凭据映射）。对应 AC-01。

- [x] T-03 演练两类板和恢复
  - owner_stage: work。已在 `scripts/tests/verify_autotodo_assembly.py` V-02 演练 `AUTO_TODO_FAULT=commit_fail` 回滚（原 `manual.json` SHA-256 不变、零部分写入）、干净导入、幂等重放（`replayed=true`）及 Git 计划板五态与原文回访。对应 AC-02。

- [x] T-04 落实旧入口迁移和候选退役
  - owner_stage: work。已新增 `host/desktop/src/entry_migration.rs` 并在 `main.rs` 接线，支持 `desktop.conf` 与 `desktop-storage.json` 中 `kanban` → `013-todo`（`todo.initial_view="board"`）幂等迁移、去重、相邻顺序保持及 `.pre-os092.bak` 回退；已原子移除 `apps.manifest` 中 `kanban`、`.gitmodules` `[submodule "apps/kanban"]` 与 `apps/auto-kanban` gitlink，并更新 `README.md`（保留 `D:/autostack/auto-kanban@1efe9aa8` 独立仓）。对应 AC-03/04。

- [x] T-05 验证候选新装与升级
  - owner_stage: work。`cargo test -p os-desktop entry_migration` **4/4 通过**（0.02s）；`python -u scripts/tests/verify_autotodo_assembly.py` **11/0 通过**（`measured=9, max=2.369s, over-10s=0`）；已起草 SD-01..SD-03。对应 AC-01～04。

- [x] T-06 独立复审切换与退役
  - owner_stage: review。已绑定交付基线 `19a26682fc406ca031e8524e7ff3569b205c40f2` 复跑 `cargo test --offline -q -p os-desktop entry_migration`（4/4，0.01s）与 `verify_autotodo_assembly.py`（11/0，`measured=9, max=2.300s, over-10s=0`），并核对 SD-01..SD-03、gitlink 与 `apps.manifest` 一致。对应 AC-05。

- [x] T-07 归档与固定组合交付
  - owner_stage: merge。已将 SD-01 升格 active，SD-02/SD-03 更新落地，归档本计划至 `docs/plans/archive/092-autotodo-assembly-and-kanban-retirement.md`，并更新 `README.md` 与 `apps/` 组合 gitlink。对应 AC-06。

## 9. 复审记录

2026-12-02 · stage: new · plan_id: PLAN-092 · plan_revision: 1 · outcome: pass · next: 依赖 TODO-004～006 交付后 work/T-01，实施待启动。T-01～07 和 AC-01～06 已登记。

2026-12-04 · stage: work · plan_id: PLAN-092 · plan_revision: 1 · outcome: pass · worktree: `D:/autostack/.wt/os-092/auto-os` (`codex/os-092-dev`) · next: T-06 independent review
  - pinned_apps: `apps/auto-todo` @ `cb99beb651491ad0b637c6e6ccbd8f579dd0fb61`, `apps/auto-notes` @ `bda3279dfde91a260bb62cc14986f3c85adc49e8` (`apps/auto-kanban` retired; independent `D:/autostack/auto-kanban` @ `1efe9aa8ed2596626bc4ca4c0c66ac948366231c` preserved)
  - published_service: `D:/autostack/auto-todo/target/release/work-items-service.exe` (`sha256: 9c2d66ea260e2e786cac0f3e962cd242aa7ca540316d2c78a20c37c8c5b7efab`)
  - verification:
    1. `cargo test --offline -q -p os-desktop entry_migration`: **4 passed, 0 failed** (0.02s)
    2. `python -u scripts/tests/verify_autotodo_assembly.py`: **11 passed, 0 failed** (`measured=9, max=2.369s, over-10s=0`)
  - specs_drafted: SD-01 (`docs/specs/communication/work-items-featurepack-hosting.md`, `proposed`), SD-02 (`docs/specs/shell/desktop-app-launch.md` LD-09 + `docs/specs/apps/independent-repositories.md`), SD-03 (`docs/specs/apps/kanban.md` retired banner).

2026-12-04 · stage: review · review_scope: final · plan_id: PLAN-092 · plan_revision: 1 · outcome: pass · worktree: `D:/autostack/.wt/os-092/auto-os` (`codex/os-092-dev`) · next: T-07 canonical promotion, merge, and archive
  - limitation: single-session independent artifact replay (no separate reviewer session available).
  - baseline: `19a26682fc406ca031e8524e7ff3569b205c40f2` (clean committed tree)
  - verification: `os-desktop entry_migration` **4 passed, 0 failed** (0.01s); `verify_autotodo_assembly.py` **11 passed, 0 failed** (`measured=9, max=2.300s, over-10s=0`).
  - spec_and_ac_audit: SD-01..SD-03 与代码/`apps.manifest`/`.gitmodules` 一致，AC-01～05 全部满足。

2026-12-04 · stage: merge · plan_id: PLAN-092 · plan_revision: 1 · outcome: pass · checkpoints: prepared, landed, canonical_verified, archived, cleaned
  - delivery_sha: `19a26682fc406ca031e8524e7ff3569b205c40f2`
  - review_sha: `b05450c749567eab973a57189516c7e30c8e7972`
  - pinned_apps:
    - `apps/auto-todo` @ `cb99beb651491ad0b637c6e6ccbd8f579dd0fb61`
    - `apps/auto-notes` @ `bda3279dfde91a260bb62cc14986f3c85adc49e8`
    - `apps/auto-kanban`: retired from `apps.manifest` / `.gitmodules` / `apps/` (`D:/autostack/auto-kanban` @ `1efe9aa8ed2596626bc4ca4c0c66ac948366231c` preserved)
  - published_service: `D:/autostack/auto-todo/target/release/work-items-service.exe` (`sha256: 9c2d66ea260e2e786cac0f3e962cd242aa7ca540316d2c78a20c37c8c5b7efab`)
  - canonical_specs:
    - `docs/specs/communication/work-items-featurepack-hosting.md` (`sha256: b573974b9c0b6f12b2c8005b933f3b51f2dc765928f88b27491f42d1e0ec23f2`)
    - `docs/specs/shell/desktop-app-launch.md` (`sha256: 60951198ddc3c1d4edb1ddc31e547cdbd1d974e320c9f8b96caacc9268ca01bd`)
    - `docs/specs/apps/independent-repositories.md` (`sha256: 858d2b0ebcece91062848d57ade9943e73a9bdcc6009b09eb3f4a7300a063ef9`)
    - `docs/specs/apps/kanban.md` (`sha256: 7363e627260d320aa5d700ca2919d7b9264f59fb0ea2d7dd6c8f93ac09316fb2`)

## 10. 待澄清事项

T-01 在候选上确认两条桌面发现臂、旧 pin/快捷方式可迁移性及 PLAN-064 后续义务。依赖不满足时保留独立看板，按实际差异确定前置。
