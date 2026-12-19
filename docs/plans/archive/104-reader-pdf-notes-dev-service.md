---
plan_id: PLAN-104
status: archived
completion_kind: delivered
feature_name: Reader PDF 按书授权与 Notes 开发服务交付
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-20
plan_revision: 1
supersedes_spec_components: [docs/specs/communication/featurepack-v0.md]
new_spec_components: []
touched_goals: []
affects: [auto-os, scripts]
current_step: 4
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

用户已授权为 Reader 012 修复必要的其他仓库并酌情提交。依据 [OS-067](../archived/067-notes-featurepack-product-closure.md)、[联合合同](../../specs/communication/featurepack-v0.md) §2、§5、§6 及 Reader 012 r2 §5～8。OS main d690d9e 的供给脚本只授五项，旧 007 服务缺导入和删除。NOTES-008 8a6b623 已交付同版本扩展，Reader 011 使用隔离开发服务。OS 的 Notes 78d2b4a 与 70cc028 后端源码树相同。沿用现有操作和版本，不改 Notes、Reader、AutoUI、桌面策略、gitlink 或用户数据。OS-100/102 不涉及此服务。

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

- [x] T-01 work 在 scripts/reader_notes_dev.py 实施包准备，补 scripts/tests/verify_reader_notes_dev.py 的 V-01，核 AC-01。
- [x] T-02 work 依赖 T-01，完成同入口按书授权、V-02 与 SD-01，核 AC-02。
- [x] T-03 review 依赖 T-02，冻结实施树后独立复验 V-01、V-02，核 AC-03。
- [x] T-04 merge 依赖 T-03 通过，精确交付、归档和保留可供 Reader 复验的隔离包，核 AC-04。

## 9. 复审记录

2026-12-20 · stage: new · PLAN-104 r1 · outcome: pass · next: work T-01。仅合同就绪。现有 70cc028 隔离开发构建已具备，包制备和新授权未验。

2026-12-20 · stage: work · PLAN-104 r1 · outcome: pass · next: review。实施树 D:/autostack/.wt/os-104/auto-os，codex/os-104，基线 8f367cd。实现 e751c78，含 SD-01 的冻结提交 c957aaa66c942a5d0b18a4deb01bd865852dcc64。T-01、T-02 与 AC-01、AC-02 完成。T-03、T-04 待独立复验和交付。未修改主应用、服务源码、用户策略、稳定发布件或 gitlink。

**准备与交付范围。** 脚本和复建步骤见 SD-01。隔离输入为 Notes 70cc02828ca74af1d766de7926e2365cb973ef29、Todo 35104d4、AutoDown c39ac7f9、AutoLang 6de0a9ac6、AutoWeb 10db13179、AutoUI 工具 67f80edea（SHA-256 443431c972e0cb292cf3d4873afe5a198c6a5aace77ba40e1414dc4852e56c5f）。此前通过 Reader 012 预备的开发服务复用一次，生成 215.214582 s、离线 dev 构建 21.073286 s，8 份后端源码与生成清单相符。生成阶段提示前端 types.at 不含组件或存储声明，后端编译 123 条警告。未在测试内生成或编译，未重测 Notes 编辑器或 Reader 界面。

开发包位于 C:/Users/zhaop/.codex/reader-artifacts/plan-012/notes-owner/package，附 receipt.json。服务摘要 2feb2c0be72cc8b044c8716cd21d7571a07de2a91888c03e010ddad9c547bbbd，消费者指纹 c0589e4407175f6e。目录上一级的 inputs.json、provenance.json 记录命令与依赖。以下两项在 Windows 单独执行，含全部子进程及清理。准备好的 OS-067 反例 SHA-256 f57d004d4e2653ae0dc5d1778fcb4cd805c6e04e4f34b036af70045bc19687ac。

```powershell
$h='C:/Users/zhaop/.codex/reader-artifacts/plan-012/notes-owner'
$p=Get-Content "$h/provenance.json" -Raw | ConvertFrom-Json
$i=Get-Content "$h/inputs.json" -Raw | ConvertFrom-Json
python -B scripts/tests/verify_reader_notes_dev.py V-01 --notes-root D:/autostack/auto-notes --commit $p.commit --generated $i.cmd[2] --generator $p.tool_path --generator-sha256 $p.tool_sha256 --service $p.binary --sha256 $p.binary_sha256
python -B scripts/tests/verify_reader_notes_dev.py V-02 --package "$h/package" --sha256 $p.binary_sha256
```

| 用例 | 实测及范围 | 准备和发现 / 执行含子进程 / 目录清理 / 总计（秒） |
|---|---|---|
| V-01 | 初测 1.695999 通过。补错误工具校验后，错误摘要、错误工具、旧服务及覆盖已存在目标均拒绝，合法包读回一致 | 0.022522 / 1.885315 / 0.006823 / 1.914682 通过 |
| V-02 | 初测 2.364578 失败，列表与捕获的响应字段集不同。按实际协议核 ID、正文、修订及来源后 2.821365 通过。补另一本书删除、替换已有行及最终正文不变对照后，七项操作、旧策略拒绝、额外操作拒绝、跨书隔离与重启回执均成立 | 0.021877 / 4.139631 / 0.001449 / 4.162977 通过 |

上述两项均单独执行，无跳过。Notes 接受不透明定位，V-02 的来源仅供服务协议校验。PDF 真实性与双端全链仍由 Reader 验证。

2026-12-20 · stage: review · review_scope: final · PLAN-104 r1 · outcome: pass。独立复审者 independent216 核 c957aaa66c942a5d0b18a4deb01bd865852dcc64，V-01 2.5062963 s、V-02 4.8512898 s，额外源码与清单陈旧拒绝 1.3272068 s，详见[独立复审](../../reviews/plan-104-review.md)。T-03 完成，AC-01 至 AC-03 通过。next: merge。

2026-12-20 · stage: merge · PLAN-104 r1 · outcome: pass（delivery）。主检出以 fc204cd 为落地基线。脚本与 SD-01 的 e751c78、c957aaa 变基后对应 1c03a7f、33336eb，range-diff 两项等价，ff-only 交付 33336eb2cfcdbaa1fc6a071453b557129203ee03。T-04、AC-04 完成。见[交付报告](../../reports/plan-104-delivery.md)。

合入前 pwsh -NoProfile -File scripts/check-app-submodules.ps1 退出 0，28 项、缺失 0，16.8299937 秒。复用已冻结的 2/2 环回结果，未触发其他应用回归。交付三文件与独立复审一致。SD-01 的 SHA-256 317fd5c6e61beafb8ea56078bd3234f8233e811ba10864c069ff935b9af37790，制备脚本 eab467ee120aa89b0840903339e3cf13b56dd1ae7426debbe6b6a8953ab199f4，验证脚本 69dc438fc05fade9d86a2705486038ba8b7749c826734185dbf10d87e12a7e84。归档后仅清理本计划受检工作树。Reader 012 负责持有输入、开发服务及日志，复验结束再判定清理。

2026-12-20 · stage: merge · cleaned。归档提交 396dd1b，4/4 与 11 个本地链接已核。实施树在 33336eb，无工作区变更，已核合入。Bash 与 PowerShell 两套 wt-guard 均为 clean。已移除受检树、已合入分支和空组目录。保留登记 os-104 仅覆盖 plan-104/reader-notes 的复验日志，Reader 012 复审和沉淀后释放。开发服务与生成输入由 Reader 012 继续持有。主检出无本计划外的提交内容。

## 10. 待澄清事项

无。替换用户桌面服务或扩展全局权限不在本次范围。
