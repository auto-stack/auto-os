---
plan_id: PLAN-104
status: executing
feature_name: Reader PDF 按书授权与 Notes 开发服务交付
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-20
plan_revision: 1
supersedes_spec_components: [docs/specs/communication/featurepack-v0.md]
new_spec_components: []
touched_goals: []
affects: [auto-os, scripts]
current_step: 0
total_steps: 4
---

# [PLAN-104] Reader PDF 按书授权与 Notes 开发服务交付

## 0. 变更摘要

为 Reader 012 的独立服务入口提供可追溯的 Notes 开发包与最小权限，保持已有桌面策略、发布件和组合版本不变。

## 1. 目标

让 Reader 在明确指定的一本书上保存、编辑、回导和软删除共享笔记。其他书与额外操作仍拒绝，现有用户无隐式升级。

## 2. 架构方案

从已生成的 Notes 后端、精确源码、工具与开发二进制生成全新隔离包。按单本书产出独立服务侧策略。调用方只向进程传入各自所需参数。Notes 校验权限和原有七键来源，Reader 保有 PDF 内容核验权。

## 3. 技术栈

Python 标准库，Git，Windows x64，Notes 既有 Rust 开发服务，环回 HTTP。构建前置与验证分开。

## 4. 需求分析与背景调查

用户已授权为 Reader 012 修复必要的其他仓库并酌情提交。依据 [OS-067](archived/067-notes-featurepack-product-closure.md)、[联合合同](../specs/communication/featurepack-v0.md) §2、§5、§6 及 Reader 012 r2 §5～8。OS main d690d9e 的供给脚本只授五项，旧 007 服务缺导入和删除。NOTES-008 8a6b623 已交付同版本扩展，Reader 011 使用隔离开发服务。OS 的 Notes 78d2b4a 与 70cc028 后端源码树相同。沿用现有操作和版本，不改 Notes、Reader、AutoUI、桌面策略、gitlink 或用户数据。OS-100/102 不涉及此服务。

## 5. 详细设计

新增 scripts/reader_notes_dev.py。包准备核对显式二进制摘要、工具、生成回执、源码与服务接口。按书授权只写入全新目录，独立生成 256 位凭据，仅允许 capture、read、list_by_book、receipt、update、import、delete。凭据不进入日志、公开回执或命令行。缺失、陈旧、校验错误或目标已存在均拒绝。保留 OS-067 的生产服务与供给工具。

### 规范增量

SD-01 在 docs/specs/communication/featurepack-v0.md 增补独立开发包、复建、调用与按书最小授权边界。原 OS-067 生产合同与授权命令不变。对应 AC-01、AC-02。

## 6. 测试设计

Windows 上预备独立的 70cc028 开发服务与生成输入。用 python -B scripts/tests/verify_reader_notes_dev.py 指向预构建包源，在临时目录通过公开命令和环回 HTTP 验收，每项含启动与清理不超过 10 秒。V-01 正常包摘要、来源、旧服务或错摘要拒绝、已有目标不变。V-02 新建精确单书策略、真实七项操作、另一书及额外操作拒绝、原五项回导删除拒绝、重启核对、旧策略不变。新用例只验服务和授权。Reader 产品双端由 Reader 012 自验。

## 7. 验收标准

- AC-01（work）V-01 确认证据链和失败保护。
- AC-02（work）V-02 确认授权隔离、回执和持久状态，合同如实描述范围。
- AC-03（review）独立上下文按精确提交复验两项，记录结果和边界。
- AC-04（merge）主干只接收复审通过范围，记录交付、检查与清理结果。

## 8. 执行步骤

实施和顺序复审使用 D:/autostack/.wt/os-104/auto-os，分支 codex/os-104。计划记账在主检出。

- [ ] T-01 work 在 scripts/reader_notes_dev.py 实施包准备，补 scripts/tests/verify_reader_notes_dev.py 的 V-01，核 AC-01。
- [ ] T-02 work 依赖 T-01，完成同入口按书授权、V-02 与 SD-01，核 AC-02。
- [ ] T-03 review 依赖 T-02，冻结实施树后独立复验 V-01、V-02，核 AC-03。
- [ ] T-04 merge 依赖 T-03 通过，精确交付、归档和保留可供 Reader 复验的隔离包，核 AC-04。

## 9. 复审记录

2026-12-20 · stage: new · PLAN-104 r1 · outcome: pass · next: work T-01。仅合同就绪。现有 70cc028 隔离开发构建已具备，包制备和新授权未验。

## 10. 待澄清事项

无。替换用户桌面服务或扩展全局权限不在本次范围。
