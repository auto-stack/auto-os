---
roadmap_id: ACS-16A
plan_id: PLAN-114
status: archived
feature_name: acs-release-catalog
author: [Codex]
created_at: 2026-12-25
updated_at: 2026-12-26
plan_revision: 1
lead_repo: auto-os
depends_on: []
supersedes_spec_components: []
new_spec_components: ["docs/specs/release/acs-catalog.md"]
touched_goals: ["ACS-16A"]
affects: [auto-os/release]
current_step: 3
total_steps: 3
---

# [PLAN-114] ACS-16A · 版本目录与发行快照

## 0. 变更摘要

v0.6 实施计划 r1 · AutoOS。[登记与交接](../acs-studio/README.md) · [交付范围](../../roadmaps/autoos-capability-system.md#acs-16)

## 1. 目标

对每个候选版本回答“哪些能力在哪个平台、哪个宿主、以什么形式可用”。官网、设置、Studio 使用同一份可重建的公开快照。

## 2. 架构方案

把提供方声明和验收记录按发行组合关联，生成公共目录与内部证据清单。公共文件可离线分发，内部清单保存构建来源。运行时状态由 ACS-16B 追加，没有新的服务注册表。

## 3. 技术栈

AutoOS 发行工具、Python 标准库、版本化 JSON 数据，沿用现有发布组合与锁定工具。

## 4. 需求分析与背景调查

`apps.manifest` 当前有 30 个 active 入口和 6 个显式 daemon。`apps.pins.json` 记录组合来源，[M3 首发范围](../../specs/release/m3-release-app-scope.md) 限定既往版本。平台截图、宿主日志、按需下载无法只靠应用列表推导。参照设计 11 §9.3 和[安装态身份校验](../../specs/release/linux-app-launch.md)，以发行证据为准。

依据 [设计 11 r7](../../design/11-autoos-capability-system.md#capability-directory) 和 [设计 12 r2](../../design/12-acs-capability-center.md)。AutoOS 调研基线为 `c08acdf`。用户已确认 ACS Studio 采用 AutoUI、独立交付和 ACS-16～18 的版本范围。按 [AutoOS 6954e49 · ACS-16A §0～10](https://github.com/auto-stack/auto-os/blob/6954e4909f99ecd58504c6b84e98fceae88d5820/docs/plans/acs-studio/ACS-16A-release-catalog.md) 登记。立项时仅授权取号、文档回填及提交推送。后续执行与归档记录见 §9。

无前置计划。T-03 交出基础契约、双版本样本和独立预期后，16B、16C 与 17A 可并行。

实施时从最新已核对的 main 建立 `~/autostack/.wt/os-114/auto-os`（`plan-114-dev`）。协作产品在各自独立 clone 的 main 上交付，组合检出只核对已交付版本。

适用平台与时点见 [M8.5 分站验证](https://github.com/auto-stack/auto-lang/blob/master/docs/design/strategy/v06-m4-m13-platforms.md#m85) 与 [M13 后联合验收](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance)。M4～M8 的 AACE 验收仅在 Spark Linux ARM64 进行，不改变生产替换顺序。

## 5. 详细设计

1. 按版本、目标 OS/架构、宿主、能力键、操作、契约版本、提供方和接入方式确认记录唯一。另带显示名、旧名、类别、入口、可选包、限制、示例、参数与事件的版本引用。没有独立应用的能力也可登记。外部键保持兼容，`todo` 可检索到既有工作项契约。
2. 逐个比对已冻结的提供方清单。平台代办、内置、可选安装分开描述。只把有同版通过记录的组合标为支持，缺证项列待核，未提供项列原因。构建失败不得覆盖上一版。样例和规划数据与正式输入隔离。
3. 对外只生成允许公开的字段，使用相对制品引用与摘要。固定排序与编码，排除生成时间等不稳定输入，随发行包交付离线副本。此案先提供测试快照和格式，RC 再从冻结输入生成实际目录。

### 规范增量

- SD-01 · 拟在 AutoOS 新增 `docs/specs/release/acs-catalog.md`。原先只有应用组合及分散证据。记录版本快照的身份、支持判定、隐私边界及重建规则。对应 AC-01～03。

**文档回填。** 按实测范围更新[ACS 路线](../../roadmaps/autoos-capability-system.md#acs-center)中本案的状态、正式编号与证据。产品行为差异需同步设计，保留原始验收范围。

## 6. 测试设计

命令从 AutoOS 根目录运行。ACS 专项脚本和夹具随本案交付。涉及真实桌面启动或合入，先运行 `pwsh -File scripts/check-app-submodules.ps1`，Linux 用 `bash scripts/check-app-submodules.sh`。本案实测范围见 §9。

- V-01 · 在 AutoOS 执行 `python3 scripts/tests/test_acs_catalog.py --case parity`。用两版、两平台输入和独立预期表，倒序再构建，输出字节相同。核对仅平台代办的截图、按需下载、无 App 提供方的操作及日志的能力层级。
- V-02 · `python3 scripts/tests/test_acs_catalog.py --case reject`。注入重复键、孤立入口、跨版本证据、伪造支持标记、私有路径。逐项拒绝且保留上一份可读文件。核对正常缺证只显示待核。
- V-03 · `python3 scripts/tests/test_acs_catalog.py --case consumers`。用同一快照分别投影官网、设置、Studio 所需字段，比对全部键和限制。增加一项后无需改消费者常量。实物端比对归联合验收。

## 7. 验收标准

下列 AC 由 work 提交对应 V 项结果，review 独立复核，merge 核验冻结版本与实际采用范围。

- AC-01 · 完整清单逐项对账，重建可复现，不能由注册数或原型条数决定内容。（V-01）
- AC-02 · 错误可定位，私有数据不进入公共输出，既有版本不被破坏。（V-02）
- AC-03 · 三个消费者可独立读取同版样本并解释支持边界。（V-03）

## 8. 执行步骤

- [x] T-01 · owner_stage: work · 依赖 §4 · 从 `apps.manifest`、`apps.pins.json` 和现有发行证据确认身份，新增 `scripts/tests/fixtures/acs/` 的双版本合成输入及独立期望表，冻结字段和版本拒绝规则。V-01 / AC-01
- [x] T-02 · owner_stage: work · 依赖 T-01 · 新增 `scripts/build_acs_catalog.py` 的声明收集、证据比对和确定性输出。实现 `scripts/tests/test_acs_catalog.py` 的 parity、reject。V-01～02 / AC-01～02
- [x] T-03 · owner_stage: work · 依赖 T-02 · 增加 consumers 用例，交付带摘要的可分发样本与读取示例，向设置、官网与应用维护者交接。V-03 / AC-03

独立复审者按 §6 重放正反例并核对原始证据。合入负责人锁定输入、核查受影响消费者和回退路径，再回填 §9。跨仓变更分别保留各仓提交与互链。

## 9. 复审记录

- 2026-12-25 · `stage: new` · `plan_id: PLAN-114` · `roadmap_id: ACS-16A` · `plan_revision: 1` · `outcome: pass` · `next: work`。仅完成正式立项。T-01 尚未开始，无执行、复审或发行结论。
- 2026-12-26 · `stage: work` · `plan_id: PLAN-114` · `roadmap_id: ACS-16A` · `plan_revision: 1` · `outcome: execution_done` · `worktree: /home/zpm/autostack/.wt/os-114/auto-os` (`plan-114-dev`, base `b6c54d8fc1`, commit `389f255f59`) · 完成 T-01～T-03 及 SD-01（`docs/specs/release/acs-catalog.md`）。验证结果（Python 3.12.3, Linux ARM64, 无编译准备）：`V-01 parity` 1/1 PASS (0.0172s)；`V-02 reject` 7/7 PASS (0.0826s, max 0.0332s)；`V-03 consumers` 1/1 PASS (0.0150s)；双版本可分发样本摘要 `v0.5.0 = 6a649b4cfcd7...`, `v0.6.0-rc1 = 8f6974d912d5...` (`content_sha256 = 5428ba50fa9d...`)。`next: review`。
- 2026-12-26 · `stage: review` · `review_scope: final` · `plan_id: PLAN-114` · `reviewed_commit: 389f255f59` · `outcome: needs_fix` · 独立复审发现 3 项可复现问题：F-01（`verdict: "pending"` 误留非空 `evidence_digest` 违背 SD-01 §3）、F-02（`PRIVATE_PATH_PATTERNS` 漏检 `=`/`(` 等分隔符前缀的本机路径）、F-03（`load_and_verify_public_catalog` 未包装 `JSONDecodeError`/`UnicodeDecodeError`）。`next: work repair`。
- 2026-12-26 · `stage: work` (repair round 1) · `plan_id: PLAN-114` · `commit: b13573de23` · `outcome: execution_done` · 修复 F-01/F-02/F-03 并补充 3 项回归断言（`--case all` 10/10 PASS，均 <= 0.12s，合法样本快照字节不变）。`next: focused re-review`。
- 2026-12-26 · `stage: review` · `review_scope: final` · `plan_id: PLAN-114` · `reviewed_commit: b13573de23727dc1b51dc5bd4c7584807a92a565` · `outcome: pass` · 复核 F-01/F-02/F-03 全部关闭，`--case all` 10/10 PASS（0.1699s, max 0.0841s），SD-01 冻结无误。正式复审记录见 [docs/reviews/plan-114.md](../../reviews/plan-114.md)。`next: merge`。
- 2026-12-26 · `stage: merge` · `plan_id: PLAN-114` · `outcome: pass` · 变基至 `main@ae1c0b9`（`range-diff` 3/3 精确等价：`389f255->9436521`, `b13573d->dc50980`, `5294eec->a344012`），复验 `--case all` 10/10 PASS (0.2653s)，`--ff-only` 落地 `main@a344012`。发布交付报告 [docs/reports/plan-114.md](../../reports/plan-114.md)，规范 [docs/specs/release/acs-catalog.md](../../specs/release/acs-catalog.md) 落地，移入归档并清理 `os-114` 工作树。
- 2026-12-26 · `stage: work` · 首次远端发布复核，沿用 `plan_revision: 1` 和既有归档，`fix-acs-114-publication` 在 `~/autostack/.wt/os-114/auto-os` 以 `47448fe`、`998488d` 汇合到 `5d46114`。见[复现和交接](../../reports/plan-114.md#handoff)。修正 AC-02 输出保护与读回、AC-03 操作级投影，SD-01 同步。Spark Python 3.12.3 定向测 `parity` 1/1、`reject` 12/12、`consumers` 2/2 通过，命令耗时依次 0.0937、0.8591、0.1772 秒。原 AC 和任务范围不变。下一步独立复审发布修复。
- 2026-12-26 · `stage: review` · `review_scope: final` · `reviewed_commit: 106cde5e576beb3c0f6a42bd2691dca932c6daa5` · `outcome: needs_fix`。独立复审确认 AC-01、03，AC-02 在中文全角分隔符和自定义根目录仍漏检本地路径。详见[正式复审](../../reviews/plan-114.md)。
- 2026-12-26 · `stage: work` · `plan_revision: 1` · 以路径起始边界取代根目录枚举，增加同摘要读回、构建和合法文本对照。定向 V-02 13/13 PASS，测试 0.8581 秒，整命令 0.9844 秒，最长 0.2772 秒。转交独立复验。
- 2026-12-26 · `stage: review` · `review_scope: final` · `reviewed_commit: ffc3fd907fc4f47060bd7651732bb3c580f2a161` · `outcome: pass`。独立复审 10 组本机路径均在写入和读回时拒绝，7 个正对照通过。AC-01～03 和 SD-01 通过。见 [c808e35 终审记录](../../reviews/plan-114.md)。
- 2026-12-26 · `stage: merge` · `checkpoint: prepared` · 在 `c808e35` 复核终审代码与输入，`python3 -B scripts/tests/test_acs_catalog.py --case all` 通过 16/16，测试 0.6009 秒，整命令 0.6697 秒，最长 0.1637 秒。双版 CLI 核对 0.3023 秒。既有[组合缺口](../DEBTS.md#ux-composition-inputs)保留在案，未生成真实发行快照。详见[本次验证与三路交接](../../reports/plan-114.md#handoff)。
- 2026-12-26 · `stage: merge` · `plan_revision: 1` · `outcome: pass` · GitHub `main` 从 `47448fe` 快进到 [4560a51](https://github.com/auto-stack/auto-os/commit/4560a517cea280a0898ffce3e1a83d138b2c3e1d)。远端回读确认归档 3/3、SD-01 与终审摘要一致。排除另六个本地下游提交。Spark POSIX 守卫确认无链接、挂载点、其他写入或已展开子模块后移除 `os-114` 工作树、发布分支及空暂存区，登记表已更新。见[交付回执](../../reports/plan-114.md#receipt)。

## 10. 待澄清事项

T-01 核对了组合身份，当前只交付明确标为 `fixture` 的样本。真实候选清单、平台能力和提供方声明由 [PLAN-116](../116-acs-studio-delivery.md) 在冻结组合后核验。
