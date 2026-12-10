---
plan_id: PLAN-095
status: archived
plan_revision: 1
feature_name: ace-candidate-a2r-audit
author: []
created_at: 2026-12-10
updated_at: 2026-12-10
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: []
current_step: 3
total_steps: 3
---

# [PLAN-095] ACE 候选 SHA-256 与 28 应用 A2R 审计

## 0. 变更摘要

修复候选摘要验证，用当前提交构建 Windows 桌面候选，并对 AutoOS 清单中 28 个启用 ACE 的应用执行 A2R 首帧审计。

## 1. 目标

提供逐文件摘要可验证、按提交和 gitlink 可复跑的审计证据。用户于 2026-12-10 授权修改 AutoOS 校验、构建三个候选并全量执行审计。

## 2. 架构方案

沿用 PLAN-064 构建和启动入口。候选清单增加 SHA-256 映射，现有 BLAKE3 字段继续服务启动器。V-NEG 和批量审计调用同一校验函数。

## 3. 技术栈

Windows、Rust、Cargo dev、Python 标准库、Git。

## 4. 需求分析与背景调查

入口见 `scripts/desktop.ps1`、`host/desktop/src/ace_host.rs`、`scripts/tests/test_v_neg_and_ba01.py` 和 `apps.manifest`。原 V-NEG 只看摘要字段长度。现有清单的 `artifacts` 是 BLAKE3。候选源以本会话固定的 OS 与兄弟仓提交为准。应用组合以 OS 提交中的 gitlink 及 manifest 外部仓提交为准。App 开发与组合见 `docs/design/strategy/app-submodule-workflow.md`。

## 5. 详细设计

重建产物放在计划暂存目录并重新盖章。应用按清单顺序单独运行，缓存、日志、证据与运行配置位于独立目录。报告保存二进制身份、源码身份、命令、首帧证据和完整诊断。仅本地提交与取证。

### 规范增量

- SD-01 对应 `host/desktop/src/ace_host.rs` 的 PLAN-064 候选清单。增加三个可核算的 SHA-256 摘要，V-NEG 对当前磁盘字节比较。见 AC-01。
- SD-02 对应 `apps.manifest` 的 ACE 装配验证。可用相同候选和 pins 复跑所有 active ACE 应用的 A2R 启动与首帧。见 AC-02、AC-03。

## 6. 测试设计

执行 V-NEG 和篡改、缺文件反例。检查子模块组合。使用冻结提交的 dev 构建在 Windows 运行完整应用审计。编译失败和超时属于被审计结果。

## 7. 验收标准

- AC-01 真实文件 SHA-256 一致才通过。缺文件和篡改均拒绝。
- AC-02 三个候选从登记提交构建，最终摘要与盖章一致。
- AC-03 28 条记录均已尝试，逐项保存输入身份、返回码、耗时、引擎、帧和诊断，并提供复跑命令。

## 8. 执行步骤

- [x] T-01（work）修改 SHA-256 盖章及校验，覆盖 AC-01。
- [x] T-02（work，依赖 T-01）冻结兄弟仓和应用组合，构建、盖章、校验候选，覆盖 AC-02。
- [x] T-03（work，依赖 T-02）完成 28 应用审计及报告，覆盖 AC-03。

## 9. 复审记录

stage: new · revision: 1 · outcome: pass · next: work。实现 worktree 为 `C:/Users/zhaop/.codex/worktrees/os-095/auto-os`，分支 `codex/plan-095-dev`。

stage: work · revision: 1 · outcome: pass · next: review。候选源码提交为 `f7d226d92bbe1cfa6f999efb0b43e4a58bc7648c`，实现和报告在工作树 `codex/plan-095-dev@a1d9497f0905007dc6183a5089b0103346da848d`。报告路径为该工作树的 `docs/reports/plan-095-a2r-audit.md`。详细提交和 app pin 在报告表与机器可读清单中。

- T-01 / AC-01：V-NEG / V-COMBINE / B-A01 5/5，13.953 s。真实宿主盖章、篡改、缺文件探针 3/3，合计 0.183 s，单项分别为 0.076719、0.000471、0.000362 s。真实候选的三个 SHA-256 还通过独立 `Get-FileHash` 回读。
- T-02 / AC-02：Cargo dev 三次构建退出码均为 0，分别耗时 175.517、257.092、185.106 s，合计 617.716 s。子模块健康 12.308 s，零缺件。
- T-03 / AC-03：28/28 个应用已执行，6 个首帧通过，22 个有运行诊断。全量审计 670.131 s，输入预检 4.869 s，结束时提交、入口和候选摘要读回一致。Calculator 三次交互单会话为 7.001、6.852、5.647 s，包含快照读回的总墙钟为 15.109、14.569、13.401 s。四按钮显示 5，通过首帧后的 A2R 直接派发与视图发布差异已登记。
- 原始证据保存在 `D:/autostack/plan-artifacts/plan-095`，其中 `candidate/ace-candidate.json` 提供候选身份，`full-audit/report.json` 提供逐应用日志索引与输入读回状态。构建前等待另一编译任务释放资源。构建与审计耗时分别记录，初次等待未独立测时。

stage: review · scope: final · outcome: pass · reviewed_commit: a1d9497f0905007dc6183a5089b0103346da848d · next: merge。[复审记录](../../reviews/plan-095-a2r-audit-review.md)。

stage: merge · outcome: pass · landed: 0b36885217800f3c668fdb03d4406ce8ebb5f56e · canonical_verified: shell/ace-desktop-and-app-compatibility。原始审计、pins 与候选因共享显示错配跟进保留。关闭条件为后继计划完成对照复验。

stage: cleanup · outcome: pass。通过 reparse point 检查后删除已合入的 PLAN-095 工作树组、开发分支和构建 target。具名保留 OS095-A2R-STARTUP-COVERAGE 的候选、原始日志与冻结输入，供 PLAN-1326 对照。

## 10. 待澄清事项

无。
