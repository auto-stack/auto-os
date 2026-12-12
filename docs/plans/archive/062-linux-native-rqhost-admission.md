---
plan_id: PLAN-062
status: archived
feature_name: M2 Windows 本地依赖与原生应用回归收尾
author: [codex]
created_at: 2026-11-05
updated_at: 2026-12-13
plan_revision: 3
current_step: 5
total_steps: 5
depends_on: [auto-ui/PLAN-063, auto-ui/PLAN-073]
supersedes_spec_components: []
new_spec_components: [auto-man/docs/specs/cli/ui-local-dependencies.md]
touched_goals: []
affects: [windows-admission, native-input, rust-app-delivery, notes-persistence]
---

# PLAN-062 · Windows 共享改动验收与 M3 分界

## 0. 变更摘要

2026-12-13 r3。用户明确 M2 只验 Windows ACE/AGE。Linux 发行版构建、平台全面支持与验证归 M3，届时重新立项。r2 的 Linux 准入、安装、更新、回滚、故障和相关规范要求退出本计划。未完成验证不计通过，不建立 Linux 支持声明。r2 原稿 03c6b41，文本 SHA256 627a7e3234cb343291668987b87c2c6195b543cf2cd6382b56471a2f65e7ae91。实施稿 2e22ffe，截止调整时 6/13。旧任务和逐项历史可从这两个提交读取，以下为唯一现行表。

## 1. 目标

合入 Windows 已验的本地 UI 依赖修复，核对共享运行时及 Notes 的实际采用版本。完成复审、合并、归档和安全清理。

## 2. 架构方案

AutoMan 从已求值声明保留本地根，避免误用筛选后的原生目标。Notes 沿用 AutoOS 已采用的 78d2b4a，写锁失败不复用旧请求序号。AutoUI 的 Windows 命名管道和公开模式不变。已有历史 Counter 收据读取脚本仅作离线工具，无默认注册。未签收的 Linux 补丁、发行包与平台规范仅本地保留。

## 3. 范围与身份

AutoOS e201e5a4 起，codex/plan-062-dev。AutoMan 5ea9783a 起，codex/os-062-cli-dep-closure，81f4537 实现，16ca3a0 规范。Notes 938760e → 78d2b4a77a9a604708bd6cd4eeda03ebf69538b2。Windows v12 由 [1324](../../../../auto-lang/docs/plans/archive/1324-m2-windows-app-acceptance.md) 签收。未换包或重复派发。

## 4. 历史与适用性

r2 的 V-13、V-14、V-17 中 Windows 与来源义务保留。原 Linux 专用自动化未加入 Windows 常规组。OS-062 与 1336 已有结果按相同输入和判据复用。未把本地实验生成的工具计作 v12 安装文件。

## 5. 规范增量

SD-01 见 [AutoMan 本地依赖](../../../../auto-man/docs/specs/cli/ui-local-dependencies.md)，仅涉及生成请求中依赖根的保存时机。旧 SD 草案由 M3 按实际实现重新核定。

## 6. 验证记录

- V-01。notes-followup/windows-automan-dep-projection.log，Windows 真实组件声明，清空原生目标后仍保留组件名和路径，1/1。相同 auto_man_runtime-499b2d50172cf879.exe，SHA256 df0d2f1b05a127e0267ec5aac858a7c6afdc2d111ae1af58b9d9fa4fd2a8131d，补跑 generation_request_adapter::tests:: 和 pac::tests:: 未验项，18/18，0.01 s，整命令 0.109 s。test_bpbe_architecture_parsing 原 VM 条件忽略，未计入。
- V-02。Windows transport、shm、client_entry、render_cli、rqhost、endpoint、codec、message、glyph_fonts 原组 73/73，7.25 s。实验共享算术差分另验 14/14，未随 Windows 实施发布。AutoUI 185 的 Windows Notes 3/3，830.035 s，Vue 13/13。Notes 78d2b4a 的原产品 tests/ace_acceptance.py 3/3，791.688 s，后续采用见 1324 §7。覆盖写失败、重试、搜索、重开、迁移和旧引擎拒绝，另核 1324 与 UI-180 的 v12 身份。不同源分轮记录不相加。
- V-03。三份早期原始改动在 refs/backup/os-062/previous-<仓名>-20261213，auto-lang 6e6d6f88、auto-ui 8e2e3d3f、auto-man 1d8ed13c，逐文件校验 3+13+5。refs/backup/m3/os-062-<仓名>-20261213 保存 auto-ui c166eb89、auto-notes 1f0e6e83、auto-os-distro cde1fd46、auto-man 10cfb8ca、auto-os fb0ae744，逐文件校验 9+3+7+2+2。未采用的 Notes 列表修正、首次创建提示、Linux 端点回收、容量检查与宿主打包均由这些提交保留。M3 需按新合同重新构建验证。
- 工作树 4 项及暂存区 7087 项链接均经用户批准只摘除链接本身，目标未穿透。两根 wt-guard 复扫 clean。旧构建中止记录见 2e22ffe。固定源保留，未发布新安装件。

## 7. 验收标准

AC-01 工作阶段核实 Windows 声明和生成请求、共享 ABI 与产品回归，V-01/02 适用项通过。AC-02 工作阶段核实 V-03 原始文件、平台范围与候选来源，未发布草稿。AC-03 复审阶段绑定已验提交和规范，核对旧失败与未测项。AC-04 合并阶段核实落主身份、归档、备份与清理。

## 8. 执行步骤

- [x] T-01 核实 r2、用户调整与冻结身份，AC-02。
- [x] T-02 核对 Windows 候选，补齐依赖生成用例，AC-01。
- [x] T-03 分离 M3 资料、确认备份和规范，AC-02。
- [x] T-04 独立复审 AC-01～03，核实采用范围。
- [x] T-05 合入、归档及清理，AC-04。

## 9. 复审记录

2026-12-13 r3 · [复审通过](../../reviews/plan-062-review.md)，95bed0a。仅限 Windows 验收与平台范围交接，AutoMan 4618785、Notes 70cc028、AutoOS bed43f9 已落主，核对提交差量与已测文件无差别。主检出原有子模块目录不动。10 个工作树各自经 wt-guard 后移除，旧分支已有备份引用。6 个构建缓存合计 27461 文件、3946407663 字节已删除。保留此前批准保护的链接目标、在用输出、源码归档与备份。

## 10. 后续范围

M3 独立立项时重新核定发行源、包、目标机与应用矩阵。无 Linux 门留在 M2。
