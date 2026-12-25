---
roadmap_id: ACS-17A
plan_id: null
status: drafting
feature_name: acs-studio-app
author: [Codex]
created_at: 2026-12-25
updated_at: 2026-12-25
plan_revision: 1
lead_repo: auto-acs-studio
depends_on: ["auto-os/PLAN-114"]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-acs-studio/gallery]
current_step: 0
total_steps: 3
---

# ACS-17A · 独立 AutoUI 应用与离线图鉴

## 0. 变更摘要

v0.6 实施草案 r1 · ACS Studio 产品仓。由 Spark 在[独立产品仓](https://github.com/auto-stack/auto-acs-studio)取号。本稿仅保留范围，不记录执行进度。[登记与交接](README.md) · [交付范围](../../roadmaps/autoos-capability-system.md#acs-17)

## 1. 目标

随版本提供可独立启动的 ACS Studio，用户断网也能浏览全部发行能力、切换平台、按动作或旧名搜索、查看详情并返回原位置。

## 2. 架构方案

AutoUI 的列表、详情与导航状态共用一份目录模型。独立启动读取随包资源。受管窗口再叠加当前宿主提供的状态。导航意图只选中条目，不能执行该条目的业务。

## 3. 技术栈

独立产品仓的 Auto 工程、AutoUI、`pac.at`、`src/front`、`src/back`，本地样本和真实窗口测试。复用现有主题与控件，不以 WebView 包装 HTML。

## 4. 需求分析与背景调查

AutoOS 基线未登记 Studio。[设计 12 §1](../../design/12-acs-capability-center.md) 确定独立应用身份。`auto-explorer/pac.at` 的 `scene`、`category`、`desktop` 和双语标题可借鉴，其 `daemon` 依赖不适用。`auto-explorer/tests/ace_acceptance.py` 有真实启动验证样例。`docs/design/prototypes/acs.html` 仅供交互走查。

依据 [设计 11 r7](../../design/11-autoos-capability-system.md#capability-directory) 和 [设计 12 r2](../../design/12-acs-capability-center.md)。AutoOS 调研基线为 `c08acdf`。用户已确认 ACS Studio 采用 AutoUI、独立交付和 ACS-16～18 的版本范围。当前只做计划，未实施。

前置为[ACS-16A · auto-os/PLAN-114](../114-acs-release-catalog.md)。产品仓的独立 clone 在 main 上单写者执行和复审。Windows 独立检出为 `D:/autostack/auto-acs-studio`。禁止在组合子模块内开发。

## 5. 详细设计

1. 产品名为 ACS Studio，仓名为 `auto-acs-studio`，建议注册 ID 为 `acs-studio`。核验 ID 和未占用的 17xxx 端口，在 `pac.at` 设 `scene: "ui"`、`category: "system"`、`desktop: "true"` 与一致的 `title`、`title_zh`。新应用不声明 AutoGet 等业务 daemon。
2. 首页显示版本、平台与目录来源。按用户动作、产品、接口、旧名和包名检索，涵盖无独立 App 的项目。切换平台时不将本机状态投射到另一平台。窄窗保留返回路径，宽窗并排，主题、键盘焦点和筛选随导航恢复。
3. 与 ACS-16B 共定目标键和视图的样本。无宿主时只呈现公开支持和本机未知，失效键回到搜索。目录损坏、空、缺失和版本不符各给出可恢复说明，不能回退到内置的十二个设计样本。

### 规范增量

- SD-01 · 拟在产品仓新增 `docs/specs/acs-studio/gallery.md`。记录独立 AutoUI 应用身份、离线图鉴、导航、只读状态和失败降级契约。桌面注册归 ACS-RC。对应 AC-01～03。

**文档回填。** 按实测范围更新[ACS 路线](../../roadmaps/autoos-capability-system.md#acs-center)中本案的状态、正式编号与证据。产品行为差异需同步设计，保留原始验收范围。

## 6. 测试设计

以下测试入口为拟新增的产品仓脚本。使用合成数据和可恢复目录，分别记录实际 AutoUI 执行路径、工具版本、输入事件和业务断言。**均未执行。**

- V-01 · 在产品仓执行 `python3 tests/studio_window.py --case boot`。从清洁检出制包并断网启动真实窗口，记录加载的包和入口，核对标题、图标、主题、重启和零业务进程唤醒。安装环境不带原型或设计目录，图鉴仍须正常显示。
- V-02 · `python3 tests/studio_window.py --case gallery`。分别使用两种长度的目录，逐一与快照键对照。搜索“复制粘贴”、`todo` 和旧接口，切换平台、缩窄、键盘返回，确认选中项、焦点与状态恢复。
- V-03 · `python3 tests/studio_window.py --case navigation`。无宿主与模拟受管激活各试一次，覆盖旧键、目标不在本版、首次与重复请求，损坏目录不能显示伪造成功。真实桌面回路归 RC。

## 7. 验收标准

- AC-01 · 应用窗口独立启动不依赖浏览器或服务进程，干净环境可重建。（V-01）
- AC-02 · 目录无漏项，筛选、旧名、窄窗和键盘路径可复现。（V-02）
- AC-03 · 合法导航打开对应条目且不提交业务。错误与离线未知有明确状态。（V-03）

## 8. 执行步骤

- [ ] T-01 · owner_stage: work · 依赖 §4 · 核对产品仓独立检出的 main 和计划登记结果，补 README 反链、`pac.at`、`src/front/app.at` 和测试入口。检查名、ID、端口、依赖及最小打包启动。V-01 / AC-01
- [ ] T-02 · owner_stage: work · 依赖 T-01 · 新增 `src/front/store.at`、`src/front/pages/gallery.at`、`src/front/pages/detail.at` 与受限的 `src/back/api.at` 资源读取，接入目录、搜索、筛选、布局和焦点。V-02 / AC-02
- [ ] T-03 · owner_stage: work · 依赖 T-02 · 新增 `src/front/navigation.at` 与 `tests/studio_window.py` 的异常目录和激活回放，交接可启动制品、稳定链接样本及目录版本。V-03 / AC-03

独立复审者按 §6 重放正反例并核对原始证据。合入负责人锁定输入、核查受影响消费者和回退路径，再回填 §9。跨仓变更分别保留各仓提交与互链。

## 9. 复审记录

- 2026-12-25 · `stage: new` · `roadmap_id: ACS-17A` · `plan_revision: 1` · `outcome: pass` 仅指完成草案。下一步由 Spark 在主办仓取号，核对 §4 前置后进入 work T-01。尚无执行、复审或发行结论。

## 10. 待澄清事项

产品仓及主分支已确认。T-01 由应用负责人核对 ID 和端口，将结果写入 README 与交接表。禁止在 AutoOS 的 apps/ 内代建产品。
