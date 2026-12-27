---
plan_id: PLAN-138
status: archived                # drafting → executing → execution_done → reviewed → archived
feature_name: acs-brick-naming-migration
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-brick-migration]
touched_goals: [ACS-15]

affects:
  - host/desktop/src/acs_brick_migration.rs
  - host/desktop/src/main.rs
  - scripts/brick_provision_downloads_policy.py
  - docs/specs/shell/acs-brick-migration.md
  - scripts/tests/verify_acs_brick_migration.py
  - docs/reviews/plan-138.md
  - docs/reports/plan-138.md
  - docs/roadmaps/autoos-capability-system.md
current_step: 5
total_steps: 5
---

# [PLAN-138] ACS-15 Brick 命名迁移：AutoOS 仓盘点、兼容别名与残余门禁（acs-brick-naming-migration）

## 变更摘要

落实 [ACS 路线 §4 ACS-15](../../roadmaps/autoos-capability-system.md#acs-15) 与 [Design 11 Brick 命名决定](../../design/11-autoos-capability-system.md#brick) 的 **AutoOS 仓侧收口与跨仓迁移门禁**（严格遵守“现行协议继续兼容、不引入 `.brick/*`、旧脚本入口保留、历史归档原样留存、跨仓产品包按独立 clone 流程推进后最终关闭”原则）：

1. **统一 Brick 映射表与新旧别名解析（`host/desktop/src/acs_brick_migration.rs`，`acs.brick-migration/1`）**：
   - 固化全部 6 组 Brick 描述符（`notes-brick` ← `notesfp`、`download-brick` ← `downloadsfp`、`todo-brick` ← `workitemsfp`、`install-brick` ← `installfp`、`lookup-brick` ← `lookupfp`、`sticker-brick` 首版即统一无旧包），记录提供方、消费宿主（含 `016-calendar`）、必保行为与兼容协议（`notes.fpack/1`、`downloads.fpack/1`、`work-items.fpack/1`、`auto.install/1`、`quick-lookup.fpack/1`、`acs.stickers/1`）；
   - `resolve_brick_name` 同时接受新 Brick 名与旧包名，解析到同一规范描述符并标记 `resolved_via_legacy_alias`；显式校验零 `.brick/*` 协议。
2. **AutoOS 仓 `fp`/`fpack`/`FeaturePack` 全量残余与兼容门禁（`audit_autoos_repo`）**：
   - 安全遍历根 `apps.manifest` 以及 `scripts/`、`host/`、`shell/`、`apps/`（全祖先链防符号链接与 `..`），并核验 4 份既有通信兼容规格，自动检查：
     - 全部 6 份既有 `scripts/fp_provision_*.{ps1,py,sh}` 兼容脚本完好存在；
     - 新 Brick 转发入口 `scripts/brick_provision_downloads_policy.py` 存在且可跨平台转发至旧脚本；
     - 全部 4 份既有通信兼容规格（`featurepack-v0.md`、`downloads-featurepack-hosting.md`、`quick-lookup-featurepack.md`、`work-items-featurepack-hosting.md`）受纳为 `wire_protocol_compat`；
     - 严格多令牌扫描活跃代码、脚本与清单文件，一旦出现违禁 `.brick/*` 线缆协议定义立即闭环报错（`forbidden_brick_v1_violations > 0`）。
3. **Brick 命名脚本跨平台薄转发入口（`scripts/brick_provision_downloads_policy.py`）**：
   - 按 ACS-15 §3（“脚本更名先保留旧调用入口”）采用跨平台 `subprocess.call` 提供新名称转发入口，原样保留全部 `fp_provision_*` 旧入口；
4. **规范与端到端验真**：
   - 在 `host/desktop/src/main.rs` 接入 `--acs-brick-audit`；
   - 落盘 [acs-brick-migration.md](../../specs/shell/acs-brick-migration.md) 盘点 `*.fpack/1`、`/api/fp/`、`apps.manifest` 真实环境键、签发脚本与 5 个外部产品仓迁移交接表；
   - `scripts/tests/verify_acs_brick_migration.py`（V-01..V-06）运行编译后 `ui-desktop` 验证正负例（含人工注入 `.brick/1`/`.brick/2` 与删除旧脚本的负向阻断测试，以及新旧脚本真实签发与 `--check` 等价性验证）。

## 执行任务

- [x] **T-01**: 实现 `host/desktop/src/acs_brick_migration.rs`（6 组 Brick 注册表、新旧别名解析、`audit_autoos_repo` 残余与违禁 `.brick/*` 扫描、`--acs-brick-audit` CLI 与单测）。
- [x] **T-02**: 在 `host/desktop/src/main.rs` 接入 `pub mod acs_brick_migration;` 与 `--acs-brick-audit`，新增跨平台转发入口 `scripts/brick_provision_downloads_policy.py`。
- [x] **T-03**: 落盘规范 `docs/specs/shell/acs-brick-migration.md` 与端到端验真脚本 `scripts/tests/verify_acs_brick_migration.py`（V-01..V-06）。
- [x] **T-04**: 构建 `os-desktop` 并运行全量 Rust `acs` 单测、`verify_acs_brick_migration.py` 及全部既有 ACS 回归门禁。
- [x] **T-05**: 独立只读 Review（Round-2 `pass`）、修复全部发现、合并归档、如实更新 `docs/roadmaps/autoos-capability-system.md`（标注 AutoOS 仓侧已归档、跨产品仓待独立迁移后最终关闭）、推送并清理工作树与临时产物。
