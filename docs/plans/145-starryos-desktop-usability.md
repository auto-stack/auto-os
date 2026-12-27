---
roadmap_id: K-03B
plan_id: PLAN-145
status: executing
feature_name: starryos-desktop-usability
author: [Codex]
created_at: 2026-12-28
updated_at: 2026-12-28
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-144]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 1
total_steps: 9
---

# [PLAN-145] StarryOS 上的日常桌面操作与跨重启保存

## 0. 变更摘要

用户授权在原 PLAN-143（现 PLAN-144）归档推送后推进 K-03B。先在独立实验盘跑通自动启动、普通用户桌面和真实菜单，再核对窗口操作、落盘和装配。此计划独立登记、实施和复审。

## 1. 目标

从冷启动进入可操作的桌面。点开 Launcher，写一篇笔记，切到 Explorer，再用 AutoTerm 执行命令，改一项桌面设置。正常关闭后再次启动，原用户还能看到笔记和设置。

## 2. 架构方案

继续使用 K-01 StarryOS 与 Weston，复用上一轮冻结的应用和 RQHost，隔离系统启动与用户进程。以持久写层代替临时快照。Shell 通过已安装入口请求真实应用。分开核验宿主、启动器、实际 ELF 与可见窗口。先保留开发构建对照，再验证可重复装配的会话包。

## 3. 技术栈

Windows、WSL Ubuntu-22.04、QEMU/KVM q35、x86_64 UEFI、VirtIO GPU、Alpine OpenRC、Weston DRM/pixman、Wayland、AutoUI、D06 r05、Python 3、Rust stable 离线增量开发构建、debugfs 和 QMP。

## 4. 需求分析与背景调查

- [设计 06](../design/06-low-power-devices-and-kernel-roadmap.md#kernel-ports)和[路线](../roadmaps/autoos-kernel-ports.md#k-03b)将 StarryOS 桌面和自有合成器输出拆开验收。zCore 桌面、完整 Aunix 启动登录与跨架构另行安排。
- [前序归档](archive/144-starryos-desktop-session.md)与[报告](../reports/plan-144.md)证明 root 会话内的操作和服务重启。[已知限制](DEBTS.md#starryos-session-143)包括缺少内置 Shell 入口、图标占位、默认窗口超出输出、标题继承和用户所有权未验证。
- [原始会话入口](../../experiments/starryos/session/README.md)使用一次性镜像。来宾 OpenRC 的 starry-autorun 可执行 /test_runner.sh。冻结桌面宿主提供 DesktopOptions.ace_launcher，安装态 Launcher 读取独立菜单并直接派生子程序。两条入口的父子关系不同。
- 只改 auto-os 适配、实验及文档。主检出存在其他开发者的未跟踪文件，实施使用 os-145 独立树。只读使用 K-01、[冻结索引](../reports/plan-109-freeze.json)、原实验目录 os143 和源码快照。不得覆盖上游、重签发行源或改写其他仓正在使用的产物。

## 5. 详细设计

1. 在 experiments/starryos/usability/ 增加制备、启动与取证入口。核对来源、磁盘及组件摘要，私有复制后装入会话。每个实验独立目录，保留启动失败。两次启动共用同一可写盘，新建 QEMU 进程和运行目录，不重复写入用户内容。
2. 系统负责设备、Weston 与权限初始化。用户 auto 拥有 HOME 和权限 0700 的运行时目录。以非零 UID 运行 Shell、RQHost、业务应用和设置服务。核实进程、socket、持久文件属主。串口仅诊断、取证与安全关机。保留隔离网络，实验自动登录不等于正式身份认证。
3. 使用已有发行菜单、工具和校验，禁止按外部字符串拼 shell 命令。显示已安装入口，补齐主题资源，按实际扫描输出检查标题和视口。保留独立窗与 RQ 窗差异，逐个记录启动、关闭与失败回收。
4. 以进程树、屏幕变化、可读数据、退出状态共同判断。真实关机前同步文件系统。首次捕获与重启回读之间不得用脚本重建笔记或设置。记录冷启动全程与各动作耗时，失败保留最早异常和对照。
5. 汇集可重复装配的入口、清单和依赖。若仍需额外实验工具，或正式发行变更依赖跨仓授权，保留缺口及证据，AC-05 不得判通过。

### 规范增量

仅限可复现的 QEMU 实验，现有发行协议、用户登录契约均不变，无 SD 增量。按实测更新设计 06、K-03B 状态和会话债务，不改旧规范索引。

## 6. 测试设计

下列检查登记时均未执行。work 负责制备、实测和记录，review 独立复核，merge 核对受影响回归、子模块体检与交付。

| 编号 | 操作和预期 |
|---|---|
| V-01 | 在新实验目录以 python3 -B 运行制备检查，分别拒绝错误摘要、重复目标、越界输入及不在安装清单的应用。核对原盘不变。 |
| V-02 | 用 boot.sh 冷启动；登录前不发串口命令。取桌面截图，核实用户、XDG 权限、服务、显示与监听；观察启动失败及重入时有无多套会话。 |
| V-03 | QMP 点击真实 Shell 入口，Launcher 再开 Notes 和 Explorer。验证启动链、标题、图标和初始视口，核对两种窗口的聚焦、切换、移动、调整大小、最小化、恢复、最大化与关闭。 |
| V-04 | 在 Notes 键入本轮唯一标题和正文并保存，切至 Explorer 筛选。通过 AutoTerm 运行真实 PTY 命令并核对输出。通过设置服务保存非默认值并验证回读。 |
| V-05 | 逐窗退出并核对残留，sync 后关机。以同盘新进程冷启动，确认用户、Notes 可见内容、设置值和文件属主，保留启动及退出日志。 |
| V-06 | 从清单在空目标重建可交付会话，核对 Shell 与 RQHost 自带入口并重复 V-02～05，拒绝未登记补件。 |

单个新增自动化用例含准备、子进程和清理至多 10 秒。构建和制盘单列，手动来宾会话按完整经过时间记录，不以拆分规避限时。复用 [K-03A 制备测试](../../experiments/starryos/session/test_prepare.py)，测试体不构建。统一验收与其制备前检查整机占用。

## 7. 验收标准

- AC-01 · 来源可追溯、原盘不变。系统自动拉起一套可交互的非 root 用户桌面，权限、失败及清理可核对。V-01、02、05。
- AC-02 · 桌面实际入口与安装清单一致，能点击启动 Launcher 及应用。图标可辨、标题正确、默认窗口不被输出裁切。V-03。
- AC-03 · 两种窗口的焦点与窗口管理均有画面、输入与进程证据。关闭一个窗口后另一窗口可继续，末窗无孤儿进程。V-03～05。
- AC-04 · 同一用户完成业务链，第二次冷启动可读回笔记与设置，未重放写入。V-04、05。
- AC-05 · 同一正式装配和校验覆盖 Shell、RQHost、菜单与应用，新盘复现实测无需手补。报告明确失败边界及未验证项。V-01、06。

## 8. 执行步骤

- [x] T-01 work · 固定来源、制盘和隔离启动路径，验证拒绝错误输入。AC-01。
- [ ] T-02 work · 接 T-01，验证 OpenRC 自启、非 root 会话、权限及失败回收。AC-01。
- [ ] T-03 work · 接 T-01，接通 Launcher 与安装应用入口、资源、标题、输出。AC-02。
- [ ] T-04 work · 接 T-02、03，实测独立与 RQ 窗口操作、应用退出、会话清理。AC-03。
- [ ] T-05 work · 接 T-02、03，完成业务链及同盘二次冷启动，回读笔记和设置。AC-04。
- [ ] T-06 work · 接 T-01～05，以正式装配重建并复验，核对清单及未登记补件。AC-05。
- [ ] T-07 work · 接 T-06，汇总复跑说明、实测报告、债务及路线影响。AC-01～05。
- [ ] T-08 review · 接 T-07，独立终审并逐项判定。AC-01～05。
- [ ] T-09 merge · 接 T-08 通过与交付授权，核对闸门、合入、归档及清理。AC-01～05。

## 9. 复审记录

- 2026-12-28 · `stage: work` · PLAN-145 r1 · **1/9** · T-01 通过。实施基面 `d3f273f`，提交 `825fcf3`、`b73703e`、`119eab8`。只读来源 PLAN-144 的 `~/os143/d2/session.img`，制盘后重算 23.032 秒，SHA-256 仍为 `2b797df9aeb354765bd9365b2f178e4c7d03885fe28aa5bf29f377f5c97f4ba4`。冻结 r05 的六份 pac、前端入口、主题及位图共 40 项，按 Git 对象导出 0.759 秒。隔离目录 Windows `D:/autostack/plan-artifacts/plan-145`、WSL Ubuntu-22.04 `~/os145`。V-01 `test_image.py` 4/4（摘要、输出重用、越界、清单 0.021732、0.005807、0.000204、0.005792 秒，外层 1.780 秒），宿主 5/5 含未知 id 和菜单篡改，合计 0.037541 秒。QMP 离线 `test_input.py` 9/9 共 0.211 秒，最大 0.140 秒，初版文件打开参数错误已修正。
- T-02～05 进行中。d1/d2 制盘单调钟 32.703/30.045 秒。首次对照 r1 手动会话 127.794 秒，自动启动 UID 1000，拒绝重入，旧入口 11 图标。未开 RQ 窗的空闲宿主受控终止 143 触发 `K03B_CLOSED rc=1`。不抹除失败。d2 使用中间版用户脚本 `def94717`，原菜单及新宿主 `4678553f`，r2 手动会话 293.576 秒。六图标，Shell 220 → RQ Launcher 258/261 → Notes 331/333、Explorer 419/420。经桌面直接打开 AutoTerm 461/462，PTY 463。记录 `~/os145/r2/{serial.log,events.jsonl,actions.jsonl}`。设置 PUT 在真实 PTY 交互执行，桌面、RQHost、Weston 收回均 0，配置服务由监督进程 TERM 收回 143。已发现 Launcher 派生标题继承和末项图标遮挡，另盘验证。

- 2026-12-28 · `stage: work` · PLAN-145 r1 · **0/9** · 开始 T-01。批准基线 §0～8、10 为 `fe9f07c58c7515260fa590ef81d858b563eba52a`，全文 SHA-256 `5919ef149da8132bd6f1a1bfbb4db6b208b211c2b5c939839bb013d105f90def`。共享计划在主检出，实施树 `D:/autostack/.wt/os-145/auto-os`，分支 `plan-145-dev`。

- 2026-12-28 · `stage: new` · PLAN-145 r1 · **0/9** · `outcome: pass` · `next: work`。用户授权推进 K-03B。前序归档清理回执 8def036。工作范围为本仓，未授权本计划合入推送。

## 10. 待澄清事项

当前无阻塞。若正式交付需要修改来源仓或另立发行基线，在对应步骤列明最小改面和已有证据。
