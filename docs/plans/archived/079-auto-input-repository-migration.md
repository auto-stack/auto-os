---
plan_id: PLAN-079
status: archived
feature_name: AutoInput 独立仓迁移
author: [Codex]
created_at: 2026-11-25
updated_at: 2026-12-07
plan_revision: 1
depends_on: [PLAN-078]
current_step: 4
total_steps: 4
---

# PLAN-079 AutoInput 独立仓迁移

## 0. 变更摘要

将 AutoOS 的 Windows 输入法迁入 [auto-stack/auto-input](https://github.com/auto-stack/auto-input)，产品显示名为 AutoInput。

## 1. 目标

迁移 078 交付的源码、验证、安装、设计、规范和路线。074、076 草案在新仓承接。AutoOS 保留历史归档和新仓入口。

## 2. 架构方案

独立仓根目录保留 `windows/`、`shared/`、`manager/`。公开安装包和显示名采用 AutoInput。保留安装器 AppId、TSF GUID、方案 ID、用户数据根与命令，支持原地升级与读取个人数据。

## 3. 技术栈

迁移基线为 AutoOS `f75a3edc92e7329f734ae742044f186ab70a772b` 的 `experimental/autoime/`。独立仓使用 main，远端为用户创建的 `https://github.com/auto-stack/auto-input.git`。AutoOS 实施树为 `D:/autostack/.wt/os-079/auto-os`。

## 4. 需求分析与背景调查

用户于 2026-11-25 授权迁移、改名、提交和推送。078 已归档。新仓由用户创建，GitHub 元数据报告默认分支 main、大小为零。源码基线与无工作区修改的产品目录一致。

## 5. 详细设计

先验收独立仓并核实远端树，再在 AutoOS 专属实施树退役旧实现与规范正本，留下 README、架构和计划入口指针。保留 069–078 归档，检查 AutoOS 改动范围后只交付迁移相关提交。归档评估与路线收入新仓。发布时保留第三方许可声明与锁定版本。

## 6. 测试设计

独立仓检查链接和运行标识，构建原生引擎与探针，运行定向 fixture，验证提交树与远端树一致。安装包实测和 AutoOS 清理证据各按实际环境记录。

## 7. 验收标准

| ID | owner_stage | 结果 |
|---|---|---|
| AC-01 | work | 078 源码、测试、设计、路线与规范迁移；新版名称与升级标识核对 |
| AC-02 | work | 独立构建结果及远端发布身份可复核 |
| AC-03 | work | AutoOS 历史可查，正本与活跃开发引用转到新仓 |
| AC-04 | review | 复核迁移差异、跨仓链接和提交范围 |

## 8. 执行步骤

- [x] T-01 准备独立仓与改名

  owner_stage=work。迁移交付树，修正新目录构建和文档入口，AC-01。

- [x] T-02 验证并发布

  owner_stage=work。绑定独立构建和内容验证结果，提交并推送目标仓，AC-02。

- [x] T-03 退役 AutoOS 开发正本

  owner_stage=work。依赖 T-02。在专属实施树更新入口、清理迁移内容并核对提交范围，AC-03。

- [x] T-04 复核迁移

  owner_stage=review。核对独立源与父仓迁移证据，AC-04。

## 9. 复审记录

Git Bash 取号启动退出 `-1073741502`。使用独占计数文件及 CreateNew 分配 079，下一号 080。

新仓 [main](https://github.com/auto-stack/auto-input/tree/main) 已发布并回读，提交 `0871ae9156cae59084cbdc1071f3b5208a3189d8`，102 个文件，根树 `0ada78ee43bba64f00658ede055b0c075e2e96ee`，与本地验证树一致。Windows 设计、共享引擎设计、跨平台设计、拆分评估、产品路线、三份规范与 074/076 草案均转到新仓。AutoOS 归档继续保留历史收据。

本地独立仓位于 `C:/Users/zhaop/AppData/Local/Temp/auto-input-migration-20261125/auto-input`，提交为 `a4e74a4afc6e6c1aa73ab00a87031f71ba1d5065`。47 个迁移前的输入法源码提交保留原作者和日期及 AutoOS 基线回链，用完整 Git bundle `C:/Users/zhaop/AppData/Local/Temp/auto-input-migration-20261125/auto-input-history.bundle` 保存，SHA-256 `9924876362AF4A5055AD0D8D674609A3AABED33CBD0B0CBDB2A0DF541EBAD7C0`，`git bundle verify` 通过。普通 HTTPS push 连接本机代理 `localhost:10809` 失败，GitHub 连接器初始化空仓后发布相同文件树，远端使用导入提交，而非本地 47 提交的沿袭。常规开发建议从远端 main 新检出，历史 bundle 单独保留。

| 验证 | 结果 |
|---|---|
| 独立目录原生 Debug 构建 | TSF DLL、共享引擎、部署工具、fixture 与两种 probe 构建通过。默认 MSVC PDB 在 CMake 编译探针报 C1902，改调试符号输出为 Embedded 后通过。已编 DLL 的 ProductName 为 AutoInput |
| `rime_probe --cases shared/tests/en-admission.json` | 20 条准入与拼音语料和 12 条内建用例全过，方案名为 AutoInput 拼音，ID 为 `autoime_pinyin`，首次部署 4.064 秒，单条学习持久化 7.663 秒 |
| `windows/ime/test.cmd` | 29 例、336 检查，Shift、渲染、点击等通过。共享引擎 case 连接超时失败，补充词共享 case 也未连上所有者。用时 118.255 秒。改用短隔离目录及显式资源路径重跑，121.615 秒，同样超时。未当作共享学习通过 |
| 新建隔离目录直接启动共享引擎 | 部署 3.984 秒，方案可用且命名管道进入监听，不能替代双进程连接验收 |
| 迁移一致性 | 37 个本地文档链接、原 AppId、TSF 标识声明、用户数据目录和 Rime 方案保持检查通过。安装包构建、重装与真实宿主验收未执行 |

T-03/T-04 未完成。AutoOS 侧 `git add` 无法建立 `.git/index.lock`，`git worktree add` 无法写入 `.git/refs/heads/plan-079-dev.lock`，均为 Permission denied。`D:/autostack/auto-input` 无法创建。原生产目录与旧规范未删除，待在可写 Git 环境下执行 AutoOS 入口切换和清理。不要把本地 AutoOS 主线中其他尚未推送的提交混入单次迁移发布。

stage: work | plan_id: PLAN-079 | plan_revision: 1 | outcome: blocked | completed: T-01,T-02 | remaining: T-03,T-04 | source: f75a3edc92e7329f734ae742044f186ab70a772b | target: 0871ae9156cae59084cbdc1071f3b5208a3189d8 | next: 恢复 AutoOS Git 工作树写入并完成退役和复核


### 2026-11-25 独立检出验收补记

AutoOS 主检出源为 `f75a3edc92e7329f734ae742044f186ab70a772b`，原目录无未提交源码更改。专属实施树 `D:/autostack/.wt/os-079/auto-os` 已创建，分支 `codex/plan-079-dev`，基线相同。主检出其他在途文档有未提交改动。

从 GitHub 新检出 `0871ae9156cae59084cbdc1071f3b5208a3189d8`，对照原目录 90 个受 Git 跟踪的文件。路径无遗漏、77 个 blob 原样一致。13 个差异文件涉及显示名、独立目录解析与文档。安装器 AppId、TSF GUID、用户目录、方案 ID 和引擎代码沿用原版。AutoLang ACE 源为 `5c0ac8a89fd61f04576f6b2fc795c8fdd4a2c611`。

补迁 072/073/078 的验收归档副本和 `AUTOIME-OWNER-INTEGRITY` 开放事项，修复独立构建、草案路径和文档链接。独立仓本地与远端 main 均为 `92924b6420db71bcb1fb5a58b7b5181233f870b2`，源代码及构建配置与首次检出一致。59 个相对链接通过，GitHub 跨仓链接目标文件核对通过。

| 本轮验证 | 结果 | 实际总时长 |
|---|---|---:|
| Debug 原生和探针构建 | TSF DLL、部署工具、共享引擎、夹具和两种探针通过 | 21.591 s + 7.385 s |
| Debug ACE 管理工具构建 | `prepare.ps1 -Configuration debug` 通过 | 93.874 s |
| `windows/ime/test.cmd` | 29 例、369 检查、零失败，隐私源码审查通过 | 15.903 s |
| `rime_shared_probe` | 17 场景、689 检查、零失败，P95 3.047 ms | 5.308 s |
| `rime_probe --cases shared/tests/en-admission.json` | 英文准入 20/20、内建 12/12 | 9.867 s |
| `manager/scripts/test.ps1` | 34/34 | 191.618 s |
| Release 原生包准备 | MSVC 静态 CRT，TSF、引擎和部署工具通过 | 27.358 s |
| Release ACE 管理工具构建 | 静态 CRT，发行启动器通过 | 482.008 s |
| Inno Setup 离线包 | AutoInput-Setup-x64.exe，9,153,216 字节 | 7.250 s |
| run-t07 安装前检查 | 23 项隔离检查通过，另有旧安装的 3 个二进制与新包不同、1 个引擎进程新鲜度检查通过 | 15.476 s |

本轮无新增测试用例。上述总时长含各命令的进程开销，发现与清理未单独计量。原始日志在 `D:/autostack/plan-artifacts/plan-079`。

离线安装包在 [AutoInput-Setup-x64.exe](D:/autostack/plan-artifacts/plan-079/AutoInput-Setup-x64.exe)，SHA-256 为 1B9BE6204DFA4DE98FDB5A6F5AAA79EFE9943EFF1894A1066DA12A71BC35A45E。安装前 TSF 注册校验通过，宿主为已装 AutoIME 0.3.2 的 Windows 11 x64 25H2。


本机原地升级已启动。监控等待 120.422 s 后，Windows UAC 仍在等待管理员确认，安装日志尚未生成，当前已安装 DLL 的产品名仍为 AutoIME。新包的真机注册、已安装文件对比和个人词条保留待实测。AutoOS 实验源码与规范迁出尚未执行。

stage: work | plan_id: PLAN-079 | plan_revision: 1 | outcome: blocked | completed: T-01,T-02 | remaining: T-03,T-04 | target: 92924b6420db71bcb1fb5a58b7b5181233f870b2 | blocker: Windows UAC 等待管理员确认 | next: 复核原地安装、TSF 注册、安装文件和个人词条保留，而后清理旧实验目录并复审

### 2026-12-07 T-03 退役与 T-04 复核归档收尾

stage: review | plan_id: PLAN-079 | plan_revision: 1 | outcome: pass | worktree: D:/autostack/.wt/os-079/auto-os | branch: codex/plan-079-dev | base: e201e5a | completed: T-03,T-04 | next: merge & cleanup

- **独立仓验证现状**：独立仓 `auto-input`（`D:/autostack/auto-input`）`main` 已稳定演进至 `7b343ab`，PLAN-001 ~ PLAN-018 已全部交付归档；原迁入的 PLAN-074 与 PLAN-076 草案已分别作为 `auto-input` PLAN-009（短语管理器）与 PLAN-010（分段选词与整词学习）交付归档。本机 `C:/Program Files/AutoIME` 已完成原地升级至 0.3.18 并正在运行 `autoime_engine.exe`。
- **AutoOS 退役范围（T-03）**：在 `D:/autostack/.wt/os-079/auto-os` 退役 `experimental/autoime/` 原 90 个源码与资源文件，保留 `experimental/autoime/README.md` 迁移指针；退役 `docs/specs/autoime/` 下 3 份重复规范正本（`phrase-management.md`、`pinyin-quality.md`、`windows-daily-use.md`），保留 `docs/specs/autoime/README.md`；将 `docs/design/05-autoime-windows.md`、`docs/design/07-autoime-shared-engine.md` 与 `docs/design/strategy/autoime-standalone-repo-assessment.md` 替换为轻量指针 stub。
- **复核结论（T-04）**：`docs/plans/archived/069..078` 历史归档完整保留未改动，其引用的设计指针路径全部有效；`git diff --check` 通过，改动范围严格收敛于上述退役与归档文件，未触及并发脏文件。

## 10. 待澄清事项

无。独立仓 `D:/autostack/auto-input` 已作为日常开发主仓；本计划完成归档与工作树清理。
