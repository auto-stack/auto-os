---
roadmap_id: ACS-18A
plan_id: null
status: drafting
feature_name: acs-studio-bricks
author: [Codex]
created_at: 2026-12-25
updated_at: 2026-12-25
plan_revision: 1
lead_repo: auto-acs-studio
depends_on: ["auto-acs-studio/ACS-17B"]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-acs-studio/bricks]
current_step: 0
total_steps: 3
---

# ACS-18A · 真实 Brick 预览与页面拼装

## 0. 变更摘要

v0.6 实施草案 r1 · ACS Studio、AutoUI、AutoGet、AutoLookup。由 Spark 在[独立产品仓](https://github.com/auto-stack/auto-acs-studio)取号。本稿仅保留范围，不记录执行进度。[登记与交接](README.md) · [交付范围](../../roadmaps/autoos-capability-system.md#acs-18)

## 1. 目标

用户能在同一窗口切换一项能力的多种真实 UI 形态，把不同产品的 Brick 放入页面，调整布局并验证交互。

## 2. 架构方案

构建时引用已核实的组件。用 Studio 提供的样本模型及事件接收器替换真实业务回调，布局实例与能力操作分开保存。仅展示有明确来源的变体。

## 3. 技术栈

AutoUI 原生页面、产品 `package.at` 和 `pac.at` 依赖别名、前端实例状态与合成输入。测试覆盖真实窗口和用户事件。

## 4. 需求分析与背景调查

`auto-get/src/front/components/package.at` 与 `auto-lookup/src/front/components/package.at` 包名均为 `fpack`，命名空间分别是 `downloads` 与 `lookup`。`auto-get/src/front/components/fp_download_list.at` 还从 `back.api` 引用 `FpTaskView`，可比对 `auto-explorer/src/back/api.at` 的宿主声明。快查面板由属性和宿主回调驱动。`auto-ui/crates/auto-ui-compiler/src/ui_gen/rust.rs` 对 HTML5 拖放事件有明确编译限制，不能直接移植原型的事件处理器。

依据 [设计 11 r7](../../design/11-autoos-capability-system.md#capability-directory) 和 [设计 12 r2](../../design/12-acs-capability-center.md)。AutoOS 调研基线为 `c08acdf`。用户已确认 ACS Studio 采用 AutoUI、独立交付和 ACS-16～18 的版本范围。当前只做计划，未实施。

前置为[ACS-17B](ACS-17B-guides.md)。产品仓的独立 clone 在 main 上单写者执行和复审。Windows 独立检出为 `D:/autostack/auto-acs-studio`。禁止在组合子模块内开发。

## 5. 详细设计

1. 先验证多包解析、锁定版本、组件依赖和无业务后端的挂载能力。同窗加载 `FpDownloadButton`、`FpDownloadProgress`、`FpDownloadList` 与 `FpLookupPanel`，保留既有导出。若组件自行发起业务请求，先由提供方补可注入的样本接口。
2. 将真实导出、同一组件属性变体和纯示意分别标注。测试可支持的紧凑、完整、空、忙、失败和只读状态。用实例 ID 隔离属性、事件及订阅。切换、删除和关闭都要解绑，迟到事件不得更新新实例。
3. 从图鉴加入拼装台，在工具栏、主区、侧栏和浮层中选择兼容槽位。允许按钮与键盘添加、换区、重排、移除和撤销。重排不改变业务连线。不可容纳的尺寸给出具体原因。鼠标拖拽为可选增强。

### 规范增量

- SD-01 · 拟在产品仓新增 `docs/specs/acs-studio/bricks.md`。从静态形态说明扩展到真实多包挂载、样本交互、实例隔离和可序列化的页面布局。对应 AC-01～03。

**文档回填。** 按实测范围更新[ACS 路线](../../roadmaps/autoos-capability-system.md#acs-center)中本案的状态、正式编号与证据。产品行为差异需同步设计，保留原始验收范围。

## 6. 测试设计

以下测试入口为拟新增的产品仓脚本。使用合成数据和可恢复目录，分别记录实际 AutoUI 执行路径、工具版本、输入事件和业务断言。**均未执行。**

- V-01 · `python3 tests/studio_bricks.py --case packages`。用干净锁定的包构建真实窗口，核对实际符号与组件事件。同名包不可相互遮盖，故意缺少 `FpTaskView`、缺包或锁错版本必须明确失败，不能以效果图顶替。
- V-02 · `python3 tests/studio_bricks.py --case lifecycle`。放两份相同组件，切换下载按钮、进度、列表和快查状态，删除后回放迟到事件。比对实例计数、订阅和回调，关闭后恢复基线。网络和业务提交增量为零。
- V-03 · `python3 tests/studio_bricks.py --case layout`。键盘独立完成加入、换区、上移、撤销和删除，再以指针复现。窄窗和错误槽位保持可操作，重排前后实例标识和已有绑定相同。

## 7. 验收标准

- AC-01 · 同窗运行来自两个实际包的组件，下载至少三种形态可切换，来源能核对。（V-01）
- AC-02 · 真实组件独立响应样本，卸载回收，不能写入业务数据。（V-02）
- AC-03 · 单靠键盘也能构建可恢复布局，错误槽位不会吞掉原实例。（V-03）

## 8. 执行步骤

- [ ] T-01 · owner_stage: work · 依赖 §4 · 在 `pac.at` 固定两套实际依赖，在 `src/back/api.at` 核对并适配 `FpTaskView` 的字段及样本转换，新增 `src/front/bricks/registry.at` 及 `tests/studio_bricks.py`，先做同窗挂载实验。V-01 / AC-01
- [ ] T-02 · owner_stage: work · 依赖 T-01 · 新增 `src/front/bricks/preview.at`、`src/front/bricks/samples.at`，接入属性、样本回调、生命周期与拒绝访问的断言。V-02 / AC-02
- [ ] T-03 · owner_stage: work · 依赖 T-02 · 新增 `src/front/pages/composer.at` 和 `src/front/bricks/layout.at`，实现布局、焦点、撤销与可存储实例模型，交给 ACS-18B。V-03 / AC-03

独立复审者按 §6 重放正反例并核对原始证据。合入负责人锁定输入、核查受影响消费者和回退路径，再回填 §9。跨仓变更分别保留各仓提交与互链。

## 9. 复审记录

- 2026-12-25 · `stage: new` · `roadmap_id: ACS-18A` · `plan_revision: 1` · `outcome: pass` 仅指完成草案。下一步由 Spark 在主办仓取号，核对 §4 前置后进入 work T-01。尚无执行、复审或发行结论。

## 10. 待澄清事项

T-01 由 Studio、AutoUI 和提供方确认两个同名包的解析及样本注入。出现工具链或组件缺口时登记到责任仓，修复并重放后再宣称真实预览可用。
