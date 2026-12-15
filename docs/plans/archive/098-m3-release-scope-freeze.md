---
plan_id: PLAN-098
status: archived
feature_name: M3 W1 C01 冻结首发范围
author: [Antigravity]
created_at: 2026-12-16
updated_at: 2026-12-16
plan_revision: 1
supersedes_spec_components: []
new_spec_components: [docs/specs/release/m3-release-app-scope.md]
touched_goals: []
affects: [auto-os, apps.manifest]
current_step: 6
total_steps: 6
---

# [PLAN-098] M3 W1 C01 · 冻结首发范围

## 0. 变更摘要

依据 `auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md` §1、§2.2、§3 W1 C01 及刚落主的 B01 决策规范（`auto-ui/docs/specs/runtime/linux-entry-and-packaging-decision.md`），只读核查 `auto-os/apps.manifest` 全部 28 个注册入口（去重 27 个产品）、实际 `HEAD` 子模块引用提交、基础能力盘点、`pac.at` 默认运行模式与外仓入口，冻结联合 M3（Aunix 第一代发行）的应用分母、平台样本边界、每项应用的数据兼容、核心业务动作、失败恢复预期与责任仓分工。

本计划为范围冻结与规范沉淀计划，不修改子模块 pin 或应用代码（子模块健康门仅只读采样）。

## 1. 目标

1. 运行 `scripts/check-app-submodules.ps1` 只读采样并如实记录当前子模块与 `apps.manifest` 现状。
2. 逐项盘点 `apps.manifest` 全量 28 条目（去重后 27 个产品），明确哪些为 **M3 首发必做**、**M3 选配候选（C08～C10）**、**留用 COSMIC 原软件** 或 **M3 之外延后**，并将 **Counter** 显式单列为平台样本（不计入发行应用数）。
3. 对齐 B01（`auto-ui/PLAN-249`）的预编译整包 ELF64 与两类窗口模式（独立窗 + 独立 RQHost），特别是指出 `auto-notes` 默认 `pac.at`（Vue + Rust API）与 M3 受检 A2R 预编译发布路径的显式核对契约。
4. 交付 canonical 规范 `docs/specs/release/m3-release-app-scope.md`。

## 2. 架构方案

- 规范落点：`docs/specs/release/m3-release-app-scope.md`（若存在 `docs/specs/README.md` 则同步登记索引）。
- 实施树：`D:/autostack/.wt/os-098/auto-os`（分支 `plan-098-dev`）；`auto-os` `main` 仅维护本计划簿记、`.next-id` 与归档。

## 3. 技术栈

- `auto-os` `apps.manifest`、`scripts/check-app-submodules.ps1`、PowerShell、Git 只读检查（`ls-tree` / `pac.at` 读取）、各 app 独立 clone 或子模块只读核查。

## 4. 需求分析与背景调查

- 依据：`auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md` §1、§2.2、§3 W1 C01、§4；`auto-ui/docs/specs/runtime/linux-entry-and-packaging-decision.md`（B01 / PLAN-249）；`docs/research/apps/basic-capability-audit-20261029.md`；`docs/research/apps/linux-mvp-priorities.md`。
- 已知基线：
  - `auto-os` `main`：`84604e5f625b94b49e5b18ba9653579f2dae6070`。
  - `apps.manifest` 原盘点含 28 条目（去重 `jade-garden` / `auto-jade` 为 27 个独立产品）。
  - 发行仓 `PLAN-088`（D01）保留 COSMIC Files/Edit/Reader/Player/Screenshot/Terminal 与 Firefox/Loupe/File Roller 作为基础系统软件，不强制用未达标的 Auto 应用覆盖已有系统入口。

## 5. 详细设计

1. 执行 `pwsh -File D:/autostack/auto-os/scripts/check-app-submodules.ps1`（只读记录退出码与输出，不改动子模块）。
2. 通读 `apps.manifest` 全文（426 行）、`docs/research/apps/basic-capability-audit-20261029.md` 与 `git ls-tree HEAD apps/`，并检查候选应用（`auto-notes`、`auto-explorer`、`auto-term`、`auto-launcher`、`auto-os-config`、`auto-edit`/`jade-edit`、`auto-reader`、`auto-music`、`auto-photos`、`auto-monitor`、`auto-ui/examples/ui/002-counter`）的实际 `pac.at` 与独立 clone / 子模块状态。
3. 撰写 `docs/specs/release/m3-release-app-scope.md`，逐条冻结：分母、分类、窗口模式、B01 打包与服务依赖、数据持久化/XDG 兼容、核心动作、失败恢复预期与责任仓。

## 6. 测试设计

- 只读运行 `pwsh -File D:/autostack/auto-os/scripts/check-app-submodules.ps1` 并记录真实退出码与异常条目。
- 校验 `apps.manifest` 28 条目与规范表 100% 一一对应（无遗漏、去重明确）。
- `git diff --check`、本地 Markdown 链接与 JSON/TOML 引用核对。

## 7. 验收标准

- AC-01: 运行并如实记录 `check-app-submodules.ps1` 只读结果与当前 gitlink pins。
- AC-02: `apps.manifest` 全部 28 条目（27 产品）+ Counter（平台样本单列）+ COSMIC 留用软件均有明确分类与结论。
- AC-03: 每个入选/候选应用明确窗口模式（对齐 B01）、服务/后端依赖、数据兼容、核心验收动作、失败恢复预期与责任仓（含 `auto-notes` 默认 Vue/Rust API 与 M3 受检 A2R 路径区分）。
- AC-04: 冻结的 M3 应用分母清晰可复算（Counter 1 平台样本 + 首发必做 5 应用 [W3 Notes + W4 Explorer/AutoTerm/Launcher/Settings] + C08～C10 选配候选）。
- AC-05: 独立复审通过、`git diff --check` 无错、归档并清理工作树与临时材料。

## 8. 执行步骤

- [x] `T-01`: 在 `auto-os` 分配 `PLAN-098`、建专树 `D:/autostack/.wt/os-098/auto-os` 并登记材料目录。
- [x] `T-02`: 只读执行 `check-app-submodules.ps1`，通读 `apps.manifest`、基础能力盘点与 `git ls-tree HEAD apps/`。
- [x] `T-03`: 核查 Counter 及 M3 首发/候选应用实际 `pac.at`、仓库状态与 B01 打包/窗口模式对齐点。
- [x] `T-04`: 在工作树撰写 `docs/specs/release/m3-release-app-scope.md` 并更新索引，将摘要回填本计划 §9。
- [x] `T-05`: 独立复审全量 28 条目覆盖、链接与 `git diff --check`，翻转 `status: reviewed`。
- [x] `T-06`: 线性合入 `auto-os` `main`，归档 `PLAN-098`，执行 `wt-guard.ps1` 并清理工作树与材料。

## 9. 复审记录

- 2026-12-16 · stage: work · PLAN-098 · 完成 T-01～T-04：
  - `check-app-submodules.ps1` 只读采样：exit 1（`manifest_repo_entries=28 missing_pac_at=0`，16 个既有子模块检出与 `auto-os` `HEAD` gitlink 不一致，未改动任何子模块或 pin）。
  - 全量 `apps.manifest` 核查：实际共 29 条入口（含新增 `auto-get`；`jade-garden` 与 `jade-edit` 去重为 AutoJade 后共 28 个产品）。
  - 冻结分母（`docs/specs/release/m3-release-app-scope.md`）：
    - 平台样本（单列不计入发行数）：1 个（`Counter`）。
    - M3 首发必做发行应用：5 个（Wave 3 `015-notes`；Wave 4 `027-file-manager`、`auto-term`、`028-launcher`、`os-config`）。
    - M3 选配候选（C08～C10）：`jade-edit`（C08）、`018-book-reader`（C09）、`020-music-player` / `029-photo-gallery` / `025-sys-monitor`（C10）。
    - 留用 COSMIC 系统软件（由 D01 `PLAN-088` 交付）：COSMIC Files/Edit/Reader/Player/Screenshot/Terminal、Firefox、Loupe、File Roller、Fcitx5 中文拼音。
    - 明确区分 `015-notes` 默认 `render: "vue"` + `api: "rust"` 与 M3 受检 A2R 预编译整包 ELF64 发布路径（`independent` + `rq`），以及 `$XDG_*` 可写路径分离与 `013-todo` `workitemsfp` 解耦边界。
- 2026-12-16 · stage: review · PLAN-098 · outcome: pass · next: merge：
  - 脚本核验 `apps.manifest` 29/29 ID 全部落表（Missing=0），`git diff --check` clean，全部本地文件路径与 gitlink SHA 已核对，AC-01～AC-04 满足。

## 10. 待澄清事项

- 无。若发现未初始化或本地 WIP 漂移的子模块，如实记录并保持只读，不在 C01 擅自改写他人 WIP 或子模块 pin。
