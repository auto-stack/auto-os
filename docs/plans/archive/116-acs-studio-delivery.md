---
roadmap_id: ACS-RC
plan_id: PLAN-116
status: archived
feature_name: acs-studio-delivery
author: [Codex]
created_at: 2026-12-25
updated_at: 2026-12-26
plan_revision: 2
lead_repo: auto-os
depends_on: ["auto-os/PLAN-115", "auto-lang/PLAN-1465", "auto-acs-studio/PLAN-004"]
supersedes_spec_components: []
new_spec_components: ["docs/specs/release/acs-studio-delivery.md"]
touched_goals: []
affects: [auto-os/apps, auto-os/release]
current_step: 4
total_steps: 4
---

# [PLAN-116] ACS-RC · 系统预装与 v0.6 联合验收

## 0. 变更摘要

v0.6 实施计划 r2 · AutoOS 与发行仓。[登记与交接](../plans/acs-studio/README.md) · [交付范围](../roadmaps/autoos-capability-system.md#acs-center)

## 1. 目标

在 v0.6 正式安装组合内打开 ACS Studio，证明目录、接入示例与拼装台可用，更新或回退后应用及资料仍与本机版本一致。

## 2. 架构方案

锁定产品交付、目录输入、组件与运行时，再将 Studio 和同版离线资源装入系统。以真实安装结果核对桌面与官网。保存可恢复的上一版本，按平台单独签收。

## 3. 技术栈

AutoOS 应用注册与组合 gitlink、桌面启动宿主、发行包和恢复渠道、跨平台真实输入测试、现有子模块检查与新增逐项比对。

## 4. 需求分析与背景调查

`docs/specs/release/linux-app-launch.md` 规定安装包启动入口，`docs/specs/shell/ace-desktop-and-app-compatibility.md` 记录桌面宿主。`scripts/verify-app-links.py` 核对 manifest、pins、URL 与 Git 指针。既有 `docs/specs/release/m3-release-app-scope.md` 的名单和 `scripts/tests/audit_a2r_apps.py` 的冷启动结果均未覆盖 Studio。参照[平台交接](../design/strategy/aace-m85-delivery.md)和[联合验收](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance)。

依据 [设计 11 r7](../design/11-autoos-capability-system.md#capability-directory) 和 [设计 12 r4](../design/12-acs-capability-center.md)。AutoOS 调研基线为 `c08acdf`。用户已确认 ACS Studio 采用 AutoUI、独立交付和 ACS-16～18 的版本范围。按 [AutoOS 6954e49 · ACS-RC §0～10](https://github.com/auto-stack/auto-os/blob/6954e4909f99ecd58504c6b84e98fceae88d5820/docs/plans/acs-studio/ACS-RC-delivery.md) 登记。仅授权取号、文档回填及提交推送。功能、注册和装配均未启动。

三项直接前置均须交付，登记提交只标识计划，T-01 另核对实际产品和测试版本。

| 主办仓与正式计划 | RC 接收与核对 |
|---|---|
| [ACS-16B · auto-os/PLAN-115](115-acs-local-discovery.md) | 只读状态、设置与 Launcher 的首启、同窗激活、去重和未知键退回。用已安装的 Studio 替换测试接收端 |
| [ACS-16C · auto-lang/PLAN-1465](https://github.com/auto-stack/auto-lang/blob/master/docs/plans/1465-acs-website.md) | 中英文官网构建输入、版本与平台链接、公开字段及一致性检查。与同版快照逐项核对 |
| [ACS-18B · auto-acs-studio/PLAN-004](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/004-acs-studio-flows.md) | 由产品仓汇合 [ACS-17A · PLAN-001](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/001-acs-studio-app.md) 的图鉴、[ACS-17B · PLAN-002](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/002-acs-studio-guides.md) 的五种指南和 [ACS-18A · PLAN-003](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/003-acs-studio-bricks.md) 的真实组件及布局，交付同版应用、资源、依赖锁、三条模拟流程与草稿往返记录 |

三路以 [ACS-16A · auto-os/PLAN-114](archive/114-acs-release-catalog.md) 的目录契约和逐项预期为共同依据。产品计划的[登记提交](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965)不可作为安装物或组合 pin。

实施时从最新已核对的 main 建立 `~/autostack/.wt/os-116/auto-os`（`plan-116-dev`）。协作产品在各自独立 clone 的 main 上交付，组合检出只核对已交付版本。

适用平台与时点见 [M8.5 分站验证](https://github.com/auto-stack/auto-lang/blob/master/docs/design/strategy/v06-m4-m13-platforms.md#m85) 与 [M13 后联合验收](https://github.com/auto-stack/auto-lang/blob/master/docs/roadmap-v0.6.md#v06-joint-acceptance)。M4～M8 的 AACE 验收仅在 Spark Linux ARM64 进行，不改变生产替换顺序。

## 5. 详细设计

1. 按应用仓交付流程先核验独立 main、经验证且可从真实远端取得的交付提交。登记 `kind: repo`、受管 `launch: ace`、稳定 ID 及端口。展示名只取 pac。新增组合时用真实产品 URL 添加 submodule，核对 detached 到已交付提交。同步 `.gitmodules`、gitlink、`apps.manifest`、`apps.pins.json` 及 README 应用表，保留历史导入报告。
2. 随包交付 Studio、离线目录、示例、组件依赖及其锁定身份，禁止依赖开发机路径。用目标组合和逐项证据重建公开快照，核验官网构建输入、设置和 Studio 读取的版本和摘要。按能力键、操作、平台、提供方、方式和限制全量对照。授权与安装差异只出现在本机。
3. 以 Windows AMD64 和 Aunix Linux AMD64 安装后会话为产品目标。Spark 原生 Linux ARM64 分列同源构建和真实窗口证据，按冻结清单复验。KVM ARM64 结果单列。M4～M8 不增设 AACE 异机签收，M8.5 不追改既有首发集合，M13 后复验正式候选。
4. 记录旧版、升级、回滚三套应用和目录身份。覆盖缺资源、目录错版和不可兼容草稿。回退时保留用户文件并提示兼容限制。冻结后若更改组件、提供方、宿主或目录，按受影响目标重放并重新比对。

### 规范增量

- SD-01 · 拟在 AutoOS 新增 `docs/specs/release/acs-studio-delivery.md`。记录 v0.6 Studio 预装、跨入口定位、离线能力目录、产品回归与恢复条件。历史版本的签收范围不变。对应 AC-01～04。

**文档回填。** 按实测范围更新[ACS 路线](../roadmaps/autoos-capability-system.md#acs-center)中本案的状态、正式编号与证据。产品行为差异需同步设计，保留原始验收范围。

## 6. 测试设计

命令从 AutoOS 根目录运行。ACS 专项脚本和夹具待本案新增。涉及真实桌面启动或合入，先运行 `pwsh -File scripts/check-app-submodules.ps1`，Linux 用 `bash scripts/check-app-submodules.sh`。**均未执行。**

- V-01 · `python3 scripts/verify-app-links.py --metadata-only`，再在完整组合运行 `python3 scripts/verify-app-links.py` 和子模块健康检查。再执行 `python3 scripts/tests/verify_acs_release.py --case assembly`，在隔离夹具分别注入端口冲突、缺 pac、错 pin 和缺依赖，应阻止候选入列。
- V-02 · `python3 scripts/tests/verify_acs_release.py --case installed`。在每个安装目标用 Launcher 首启、设置再次定位并保留未保存草稿、重复序号与未知键退回、键盘重排、离线查指南、三条流程与草稿往返。Linux 按适用宿主执行 `ui-desktop --launch-installed acs-studio --render-mode independent` 和 `ui-desktop --launch-installed acs-studio --render-mode rq`。按实际的应用 ID 和渲染模式核对载入版本及组件身份，并验证关闭 Studio 不会中断独立发起的下载。缺任一业务断言不得以首帧代替。
- V-03 · `python3 scripts/tests/verify_acs_release.py --case parity`。从冻结组合独立列出目标集合，比较中英文网站、安装包、设置和 Studio 全量公开字段与摘要。只接受有本机证据的状态差异，替换某一端的旧快照必须检出。
- V-04 · `python3 scripts/tests/verify_acs_release.py --case recovery`。在可恢复环境从旧版升级、断网重开、注入不兼容资源、回滚再读。核对目录、旧链接、示例及用户草稿。旧版不含 Studio 时恢复原应用集合，草稿仍保留。

## 7. 验收标准

下列 AC 由 work 提交对应 V 项结果，review 独立复核，merge 核验冻结版本与实际采用范围。

- AC-01 · 注册和组合可从干净环境重建，错误来源或缺件在启动前可检出。（V-01）
- AC-02 · 在目标实机从系统入口完成图鉴、五种资料、真实组件和三条样本的完整交互，核对 PLAN-115 到产品仓 PLAN-004 的首次启动、同窗定位、草稿保留及往返。（V-02）
- AC-03 · 全部消费者读到同一批公共事实，旧版错配必被识别。（V-03）
- AC-04 · 升级与回滚可重演，版本成套恢复、用户草稿无损，联合报告逐平台可追溯。（V-04）

## 8. 执行步骤

- [x] T-01 · owner_stage: work · 依赖 §4 · 核对产品提交和真实 URL，在 AutoOS 同步注册、README、pins 与组合。冻结发布输入，用 PLAN-114 的生成器构建候选目录及摘要，补 `scripts/tests/verify_acs_release.py` 的装配夹具。V-01 / AC-01
- [x] T-02 · owner_stage: work · 依赖 T-01 · 在 `auto-os-distro` 的实际产品清单加入应用和同版依赖，复验 `host/desktop/src/ace_host.rs`、`host/desktop/src/linux_pkg.rs` 的真实入口、断网、首次启动与已有窗口激活。V-02 / AC-02
- [x] T-03 · owner_stage: work · 依赖 T-02 · 在独立目录按相同输入重建快照并比对 T-01 的摘要。若有差异，先查明原因，重新冻结、制包并重跑 T-01～02。收齐 auto-os/PLAN-115、auto-lang/PLAN-1465、auto-acs-studio/PLAN-004（含 PLAN-001～003）的目标产物与读回结果，按同一组合逐项比对中英文官网、安装包、设置和 Studio。V-03 / AC-03
- [x] T-04 · owner_stage: work · 依赖 T-03 · 复验更新、回退和错版恢复，将锁定清单、分平台证据及首个失败位置填入 `docs/reports/acs-studio-v06.md`，交 M13 后联合验收。V-04 / AC-04

独立复审者按 §6 重放正反例并核对原始证据。合入负责人锁定输入、核查受影响消费者和回退路径，再回填 §9。跨仓变更分别保留各仓提交与互链。

## 9. 复审记录

- 2026-12-25 · `stage: new` · `plan_id: PLAN-116` · `roadmap_id: ACS-RC` · `plan_revision: 1` · `outcome: pass` · `next: 先在独立产品仓取号并补齐 ACS-18B 正式依赖，待 §4 三路交付`。仅完成正式立项。T-01 尚未开始，无执行、复审或发行结论。

- 2026-12-26 · `stage: new` · `plan_id: PLAN-116` · `roadmap_id: ACS-RC` · `plan_revision: 2` · `outcome: pass` · `next: 待 §4 三路实际交付并获实施授权后进入 work T-01`。承接 [r1](https://github.com/auto-stack/auto-os/blob/ad338c4173d89a7edb5942519c5e51999c7d4a9e/docs/plans/116-acs-studio-delivery.md)，按产品仓 [5bbbb993ff](https://github.com/auto-stack/auto-acs-studio/commit/5bbbb993ff530edce21e0723adb90ab18d722965) 将第三项前置落实为 [auto-acs-studio/PLAN-004](https://github.com/auto-stack/auto-acs-studio/blob/main/docs/plans/004-acs-studio-flows.md)，同步验收交接与 T-01、T-03 的正式引用。原四项任务和平台范围保留，进度 0/4，无执行或复审证据需要作废。r1 的取号交接已完成。

- 2026-12-26 · `stage: work` · `plan_id: PLAN-116` · `roadmap_id: ACS-RC` · `plan_revision: 2` · `outcome: execution_done` · `worktree: /home/zpm/autostack/.wt/os-116/auto-os` (`plan-116-dev`) · 完成 T-01～T-04、SD-01（`docs/specs/release/acs-studio-delivery.md`）、冻结目录与清单（`release/acs/v0.6.0-rc1/`）、`auto-os-distro` v0.6 RC 清单（`399564aa89`）及联合报告（`docs/reports/acs-studio-v06.md`）。验证结果（Spark Linux ARM64，Python 3.12.3，headless Weston，`ui-desktop` debug）：`verify-app-links.py --metadata-only` 26/26 PASS；`check-app-submodules.sh --self-test` PASS；`verify_acs_release.py --case all` 14/14 PASS（`39.21s`，max `7.62s`，0 overruns）；`test_acs_catalog.py --case all` 16/16 PASS（`0.48s`）；`verify_acs_discovery.py --case all` 5/5 PASS（`8.74s`）；Windows AMD64 / Aunix Linux AMD64 / KVM ARM64 如实列为 `platform_pending`。`next: review`。

- 2026-12-26 · `stage: review` · `plan_id: PLAN-116` · `roadmap_id: ACS-RC` · `plan_revision: 2` · `outcome: needs_fix` · 独立复审（Round 1，commit `d80283f`）发现 2 项阻塞性测试有效度缺陷（`F-01`：`test_v02g` 下载在 Studio 退出前已结束；`F-02`：`test_v04a` 回滚未实际移除 `v0.6.0-rc1` 并缺旧链接 `ui-desktop --acs-route-replay` 实测）及 1 项加固建议（`F-03`）。`next: work repair`。

- 2026-12-26 · `stage: work` · `plan_id: PLAN-116` · `roadmap_id: ACS-RC` · `plan_revision: 2` · `outcome: execution_done` · 修复 `F-01`（`threading.Event` 屏障保证独立下载在 Studio 两次关闭期间持续在途并在退出后完成校验）、`F-02`（回滚实际删除 `v0.6.0-rc1` 生成目录并用 `ui-desktop --acs-route-replay` 实测 `receiver_missing_settings_fallback` 与旧 `launch/1` 链接）与 `F-03`（补 `test_v02c` 路由断言、`test_v02a` 非法渲染模式拒绝及报告 Vue 归属说明）。重跑 `verify_acs_release.py --case all` 14/14 PASS（`40.52s`，max `8.05s`，0 overruns）。`next: review (round 2)`。

- 2026-12-26 · `stage: review` · `plan_id: PLAN-116` · `roadmap_id: ACS-RC` · `plan_revision: 2` · `outcome: pass` · 独立复审（Round 2，commit `cb1c5c92e9`，见 `docs/reviews/plan-116.md`）：确认 `F-01`/`F-02`/`F-03` 全部闭环，独立重放 `verify_acs_release.py --case all` 14/14 PASS（`39.31s`，max `8.88s`，0 overruns），跨平台待签项如实标注。`next: merge`。

- 2026-12-26 · `stage: merge` · `plan_id: PLAN-116` · `roadmap_id: ACS-RC` · `plan_revision: 2` · `outcome: pass` · 快进合入 `auto-os/main`（`cb1c5c92e9`），发布 `docs/reviews/plan-116.md`、`docs/reports/plan-116.md`、`docs/reports/acs-studio-v06.md` 与 `docs/specs/release/acs-studio-delivery.md`（已交付），同步路线图与跨仓登记表（8/8 归档、25/25 交付），归档至 `docs/plans/archive/116-acs-studio-delivery.md`。`next: M13+ multi-platform joint acceptance`。

## 10. 待澄清事项

发行负责人在 T-01 固定真实产品提交、发行仓清单位置、目标架构、渲染模式及可恢复输入。跨平台缺证单列未验并保留验收项，不能用交叉构建或原型走查补齐。
