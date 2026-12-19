---
plan_id: PLAN-077
status: reviewed
feature_name: AutoScape 独立应用接入 AutoOS
author: [Codex]
created_at: 2026-11-25
updated_at: 2026-11-25
plan_revision: 1
current_step: 5
total_steps: 6
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [apps, shell/desktop-app-launch]
---

# [PLAN-077] AutoScape 独立应用接入 AutoOS

## 0. 变更摘要

将 PLAN-1138 的独立 ACE/AGE 浏览器按 AutoOS 原生应用契约加入组合仓。

## 1. 目标

AutoOS 固定 `apps/auto-scape` gitlink，启动器按稳定 ID 显示 AutoScape，选择后通过现有桌面协议将独立进程中的七区浏览器接入桌面。

## 2. 架构方案

AutoScape 自己持有编译产物、应用元数据和桌面客户端接线。AutoOS 按常规清单发现并孵化原生程序。现有独立开窗入口继续支持。源码依赖沿迁移的四仓固定闭包装配。

## 3. 技术栈

AutoScape Rust/AutoUI 组件，ACE/AGE，现有原生 Desktop DisplayList v2，PowerShell 7，Git submodule。

## 4. 需求分析与背景调查

用户要求将已推送到应用仓 main 的 AutoScape 与其他 OS 应用一样纳入。依据 [桌面启动规范](../specs/shell/desktop-app-launch.md)、[子模块工作流程](../design/strategy/app-submodule-workflow.md) 与 AutoLang PLAN-1138。注册表需要 `pac.at` 与 `src/front/app.at`，原生应用应消费宿主下发的端点与 app ID，现有浏览器只认独立窗启动。AutoLang、AutoUI、AutoWeb 的固定远端版本仍待各 owner 发布，开发验收可显式使用本机镜像。

## 5. 详细设计

- 应用仓声明稳定 `auto-scape`、本地化标题与原生 exe 路径，注册表入口仅提供构建提示。
- 新增桌面 CLI 分派复用现有 AutoUI 原生客户端，使用本进程的同一浏览器组件、焦点/输入生命周期和关窗清理。
- 应用构建支持 AutoOS 的嵌套子模块布局。完成后在 AutoOS 同一提交登记 manifest、gitlink 与 Apps 表，无额外 HTTP 服务。
- 发布可复取的应用版本后再固定 gitlink。AutoOS 本次变更在独立工作树审核。本地已经在途的 OS 提交与文档不随应用提交推送。

## 6. 测试设计

核对固定依赖、完整锁定构建、既有独立窗入口、真实桌面协议注册/出帧/关窗以及组合子模块完整性。真实桌面用隔离根和端点。发布能力与本机可验证证据分开记录。

## 7. 验收标准

- AC-01 work。GitHub 应用提交可复取，组合 gitlink 和原生清单指向同一产品。
- AC-02 work。桌面入口以 stable ID 接入真实 RQ 桌面，展示 Gallery 出帧并可关闭；独立应用仍可启动。
- AC-03 review。核对依赖来源、gitlink、既有应用无改动与真实证据。
- AC-04 merge。落地规范并登记未完成的远端依赖复现要求。

## 8. 执行步骤

- [x] T-01 核现有协议、依赖与 OS 检出（work）
  - 现有 AutoOS native launch 使用 `--render-mode=desktop` 与 broker 端点。确认已冻结的 AutoUI 接口可复用。AutoOS 实施树为 `D:/autostack/.wt/os-077/auto-os`，应用开发使用独立检出 `D:/autostack/auto-scape`。现有 OS 主分支包含本计划以外的未推送提交与文档改动，交付不整枝推送。
- [x] T-02 实现应用的桌面客户端及嵌套构建与验证（work）
  - 应用候选 `dbb5a964fe621392a7040f42a808bb134b812cc1`。Windows 从嵌套子模块执行 `build-auto-os.ps1 -MirrorRoot D:/autostack -Offline`，完整锁定构建通过，Cargo 8m01s。首次因两层嵌套的 AutoUI 文件名过长失败，缩短私有构建路径并为新检出设置 `core.longpaths` 后复跑成功。独立真窗过滤 Todo、渲染 14 帧、脚本收口通过。
- [x] T-03 固定远端应用版本并接入组合树（work）
  - GitHub `auto-stack/auto-scape` 的 `main` 已核为 `dbb5a964fe621392a7040f42a808bb134b812cc1`。组成提交 `641b113f47e8450bb3df787b6f95ea2329f692d1` 使用同一 SHA 的 `160000` gitlink、实际远端 HTTPS URL、active/native 清单和说明。
- [x] T-04 验证原生启动、关闭和现有入口（work）
  - Windows 自动化调用真实桌面注册表与 `DesktopSession::launch_app`；具名管道采纳 `auto-scape`、合成首个 v2 帧 51 个绘制操作，宿主 Close 后子进程退出 0。独立采纳回放收到 v2 的 51 ops、33 个文本 run；应用收口证据验证 Gallery 和三个应用身份。初次验证探针只识别 TextStyled，漏算已协商的 GlyphRun；修正探针后通过，产品源码未修改。常规独立窗复验 14 帧正常收口。
- [x] T-05 核对冻结证据与规范差量（review）
  - 同一会话的独立证据核验。`641b113` 单独改动 `.gitmodules`、单个 gitlink、`apps.manifest`、双语 README 和 LD-08；既有应用 gitlink 零改动。按冻结应用 SHA、真实 broker 终态与 GitHub pin 核对 AC-01～03。全仓子模块闸门在本计划落地前已有 24 个 `UNINITIALIZED`，27 个 active repo 条目缺 `pac.at` 为 0。收口对拍采用同样的清单与单独的 AutoScape gitlink 检查。
- [ ] T-06 本地落地及归档（merge）
  - AutoOS 本地 `main` 已接收组合提交 `2beec449a8802b2dec02e4091c44952f2998ecc3`，并从应用远端初始化 `apps/auto-scape` 于 `dbb5a964fe621392a7040f42a808bb134b812cc1`。主检出复查为 28 个 active repo 条目、0 缺 `pac.at`，24 个既有 `UNINITIALIZED` 保持基线，AutoScape 本身通过。AutoOS 远端推送、公开依赖重装与归档待后续收口，当前保留验证树及材料。

## 9. 复审记录

stage: new | r1 | 用户已授权接入 AutoOS，按现有原生协议实现。

stage: review | PLAN-077 r1 | app `dbb5a964fe621392a7040f42a808bb134b812cc1` | AutoOS `641b113f47e8450bb3df787b6f95ea2329f692d1` | outcome: pass（AC-01–03，独立证据核验与实施同一会话） | evidence: `probe-native-final.log` SHA-256 `381b2127627908a1b3b01a18a105a8a2b890ff499f530edd2fd7922a4e1568d0`；本地组合以相同内容进入 `2beec449`。 AC-04 远端收口见 T-06。

## 10. 待澄清事项

公开冷构建继承 1138 的上游固定版本可获取性约束。
