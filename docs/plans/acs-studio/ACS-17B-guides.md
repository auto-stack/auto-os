---
roadmap_id: ACS-17B
plan_id: null
status: drafting
feature_name: acs-studio-guides
author: [Codex]
created_at: 2026-12-25
updated_at: 2026-12-25
plan_revision: 1
lead_repo: auto-acs-studio
depends_on: ["auto-acs-studio/ACS-17A"]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-acs-studio/guides]
current_step: 0
total_steps: 3
---

# ACS-17B · 五种接入指南与可验证示例

## 0. 变更摘要

v0.6 实施草案 r1 · ACS Studio 与各能力提供方。由 Spark 在[独立产品仓](https://github.com/auto-stack/auto-acs-studio)取号。本稿仅保留范围，不记录执行进度。[登记与交接](README.md) · [交付范围](../../roadmaps/autoos-capability-system.md#acs-17)

## 1. 目标

应用作者可按目标宿主和工具链判断怎样接入能力，获得带版本、来源、错误处理与适用限制的接入材料。

## 2. 架构方案

为目录中的操作关联提供方维护的示例、组件和证据。把“存在实现”“宿主专用”“可由当前应用接入”“未核实”区分开。展示可复制片段和既有工程的接入清单。

## 3. 技术栈

AutoUI 详情页、离线示例资源、各提供方已有构建与测试入口，按实际 ABI 和扩展点分组。Studio 只展示经过核对的材料。

## 4. 需求分析与背景调查

`auto-get/docs/specs/downloads-service.md`、`auto-man/crates/auto-man-install/Cargo.toml`、`auto-os-config/auto-os-config-back/Cargo.toml`、`auto-lang/docs/specs/ace-migration/ape-host.md` 与 `auto-os/docs/specs/communication/quick-lookup-featurepack.md` 已提供不同边界的证据。`cdylib`、`rlib` 声明不保证有可独立分发的 SDK。

依据 [设计 11 r7](../../design/11-autoos-capability-system.md#capability-directory) 和 [设计 12 r2](../../design/12-acs-capability-center.md)。AutoOS 调研基线为 `c08acdf`。用户已确认 ACS Studio 采用 AutoUI、独立交付和 ACS-16～18 的版本范围。当前只做计划，未实施。

前置为[ACS-17A](ACS-17A-app.md)。产品仓的独立 clone 在 main 上单写者执行和复审。Windows 独立检出为 `D:/autostack/auto-acs-studio`。禁止在组合子模块内开发。

## 5. 详细设计

1. 每项列出 Service、静态链接、动态链接、APE、UI Brick 五栏。按平台、宿主、版本、语言、目标架构与契约过滤。缺少入口则写明原因与现有替代路径，不生成虚构签名。
2. 下载或快查给出 Service 请求、身份、返回、错误和重试边界。AutoMan 标清源码依赖、Rust 库与独立静态制品的区别。设置给出经验证的宿主加载、ABI 和卸载限制。APE 以宿主已交付扩展点演示生命周期。下载与快查列出现有组件依赖、参数、事件及状态变体。
3. 只将通过同版正例和拒绝用例的示例标成已验证。其余标注宿主专用、未提供、未核实或设计示例。给出文件位置与复制内容，编译验证在隔离测试中完成。Studio 不加载示例二进制或执行复制内容。

### 规范增量

- SD-01 · 拟在产品仓新增 `docs/specs/acs-studio/guides.md`。能力详情增加接入矩阵、来源与可运行条件。对既有 `Fp*` 与 `.fpack/1` 契约保留精确引用。对应 AC-01～03。

**文档回填。** 按实测范围更新[ACS 路线](../../roadmaps/autoos-capability-system.md#acs-center)中本案的状态、正式编号与证据。产品行为差异需同步设计，保留原始验收范围。

## 6. 测试设计

以下测试入口为拟新增的产品仓脚本。使用合成数据和可恢复目录，分别记录实际 AutoUI 执行路径、工具版本、输入事件和业务断言。**均未执行。**

- V-01 · `python3 tests/studio_guides.py --case matrix`。逐项枚举五栏，核对下载、快查、设置、安装和一项已交付 APE 扩展。切换目标后禁用跨平台或宿主不匹配的入口。
- V-02 · `python3 tests/studio_guides.py --case examples`。在隔离环境按示例记录的命令从干净依赖构建、加载或调用，至少验证一次只读 Service 与一次真实 Brick。另验不兼容 ABI、拒绝权限、缺扩展点与旧版本，不能误标可运行。
- V-03 · `python3 tests/studio_guides.py --case offline`。断网从图鉴进入资料并复制，逐字段检查版本、出处、参数和错误。篡改样例摘要、混入本地路径与凭据占位测试值，必须撤下验证标识或拒绝打包。

## 7. 验收标准

- AC-01 · 所有条目五种接入方式均有可解释结果，四个首批领域和一个真实 APE 扩展有来源。（V-01）
- AC-02 · 已验证的样例可重放，缺证或错误目标不会显示可直接使用。（V-02）
- AC-03 · 断网可读可复制，示例无个人数据，复制本身不产生业务动作。（V-03）

## 8. 执行步骤

- [ ] T-01 · owner_stage: work · 依赖 §4 · 在产品仓新增 `resources/guides/` 的条目清单与 `tests/studio_guides.py` 矩阵检查，和提供方核对公开接口及目标身份。V-01 / AC-01
- [ ] T-02 · owner_stage: work · 依赖 T-01 · 制作 `tests/examples/` 的可复验工程和拒绝夹具，记录实际命令、宿主、版本和结果。验证失效时撤回可运行标识。V-02 / AC-02
- [ ] T-03 · owner_stage: work · 依赖 T-02 · 新增 `src/front/pages/guides.at`，从 `src/front/pages/detail.at` 接入目标选择、五栏、复制与限制说明，核验随包离线资源。V-03 / AC-03

独立复审者按 §6 重放正反例并核对原始证据。合入负责人锁定输入、核查受影响消费者和回退路径，再回填 §9。跨仓变更分别保留各仓提交与互链。

## 9. 复审记录

- 2026-12-25 · `stage: new` · `roadmap_id: ACS-17B` · `plan_revision: 1` · `outcome: pass` 仅指完成草案。下一步由 Spark 在主办仓取号，核对 §4 前置后进入 work T-01。尚无执行、复审或发行结论。

## 10. 待澄清事项

各提供方在 T-01 列出允许公开的入口和已验证制品，未发布的动态库 ABI 或 APE 扩展只展示边界。T-02 由产品仓记录每个已验证样例的精确复现指令。
