---
roadmap_id: K-03
plan_id: PLAN-143
status: executing
feature_name: starryos-desktop-session
author: [Codex]
created_at: 2026-12-27
updated_at: 2026-12-27
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-125]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 3
total_steps: 9
---

# [PLAN-143] StarryOS x86_64 上的 AutoOS 桌面会话

## 0. 变更摘要

从单应用扩展到同一来宾中可操作、可退出的桌面。先用 K-01 的 Weston，按桌面、应用、服务和退出逐项取证。本轮已获授权在 auto-os 登记并执行。独立复审、合入、归档和推送另行交接。

## 1. 目标

让用户通过 Launcher 打开 Notes 和 Explorer，切换焦点，保存并重开笔记。关掉一个应用后继续操作另一个。在同一会话使用 AutoTerm 的真实 PTY，修改本地设置，服务重启后仍能读写。保留能够把输入动作、进程与画面对应起来的记录。

## 2. 架构方案

复用 StarryOS、Alpine 和 Weston，显式启动会话 RQHost。用 `ui-desktop --apps-dir …` 启动桌面宿主，验证经 broker 连接的真实 Shell。另用安装入口启动 Launcher。由 Launcher 读取发行菜单并派生应用。分开识别 Shell、会话 RQHost、各应用和窗口的所有者。只观察来宾内运行的程序。K-03 自有合成器直驱输出留作独立验收，zCore 需另取同一组业务实测。K-04 系统启动、登录、恢复及 K-05 跨架构不在本计划内。

## 3. 技术栈

x86_64 QEMU/KVM q35、OVMF、NVMe、virtio-gpu/tablet/keyboard、StarryOS、Weston DRM/pixman、GNU 用户态、D06 r05 冻结 ELF。WSL Ubuntu-22.04 做离线装配，Python、debugfs、来宾 sh、串口、QMP 取证。测试不构建依赖。

## 4. 需求分析与背景调查

- [设计 06 §1.1](../design/06-low-power-devices-and-kernel-roadmap.md#kernel-ports)、[路线 K-03](../roadmaps/autoos-kernel-ports.md#k-03)、[Linux 安装入口](../specs/release/linux-app-launch.md)。主仓基线 `79cc7f1`。仅新增实验与文档，不改 app、制品、运行时或发行仓。与桌面 UX 计划隔离。
- [K-01 实测](../reports/plan-125.md)使用 [TGOSKits 79fe5091](https://github.com/rcore-os/tgoskits/tree/79fe50912188a2067acfe85d2a0b1c706cb39c96/apps/starry/wayland)。保留 q35、字体和进程回收约束。[K-02](../reports/plan-142.md) 的单窗诊断合成器不能证明多窗口能力。上游 devpts 及 tty ioctl 代码仅说明可开始 PTY 实测。
- [Aunix 业务 C03-A～C07-A](../reports/plan-109.md) 是分项历史对照。[冻结清单](../reports/plan-109-freeze.json) 绑定 35 个载荷及工具。已知 Notes 独立窗曾空白、Launcher 目录选择和设置主题回读曾有问题。独立记录复现，避免把旧问题直接归因于内核。没有现成的完整会话通过结论。
- 冻结 auto-os `2170bb77e` 的 `host/desktop/src/main.rs` 在桌面初始化前分派 `--launch-installed`。该命令成功不能证明 Shell 启动。auto-ui `9263a5d` 的 `iced/renderer/desktop_host.rs` 通过工具子进程运行 Shell。auto-launcher `1e379d9` 的 `src/back/api.at` 读 `LAUNCHER_APP_DIR` 的独立窗菜单，`src/front/app.at` 按菜单 Exec 启动。目录缺失可能显示开发清单，必须证明实际子进程及参数。

## 5. 详细设计

新增 `experiments/starryos/session/`，沿用 [K-01](../../experiments/starryos/README.md) 的机型和离线依赖，保持原用例不变。

1. 用 [发行校验器](../../scripts/check_d06_candidate.py) 校验冻结索引、档案、各 ELF 和服务，按哈希发布私有副本。使用真实菜单或按已验发行模板重定位绝对路径，记录差异和渲染模式。禁止修改包内程序或绕过身份检查。镜像从只读基线复制，独立 ESP、vars、磁盘写层、HOME 和 XDG 目录，隔离网络，只允许来宾本地请求。
2. 先证实内核、Weston socket、输出及 RQHost，再判定 Shell 的 broker 握手和实际画面。Launcher 通过安装入口以 RQ 窗运行。禁止用 Weston 桌面、启动器单窗或独立手工启动的应用替代 Shell 或菜单派生关系。记录 UID 与权限边界。
3. 用 QMP 真实键鼠操作并保存前后帧、焦点观测及 PID。Notes 输入唯一标记并保存，Explorer 验证受控目录操作。两窗切换时另一窗不得误收输入。读回文件并重开应用验证。单独记录重复实例、丢首帧、HostLost。
4. AutoTerm 通过冻结库连接 PTY，检查交互命令回显之外的执行结果及宿主回收。设置后端在回环地址 17701 服务，用独立配置根写入、停服、重启新 PID、再读写。验证调用失败与错误值拒绝。关联服务日志及落盘内容。退出按拥有者逐个关窗并 wait，核对进程和端点，不用关机替代退出。
5. 无法继续时查明最早失败层，保留通过对照、失败命令和日志，登记到 [DEBTS](DEBTS.md)，后续不依赖项仍可单测。若需改跨仓代码、冻结版本或范围，先明确影响再决策。更新设计 06、路线 K-03 和阶段报告，各自记录实际验证边界。

### 规范增量

无。沿用 Linux 发行合同。只增实验记录与路线状态，未承诺 StarryOS 发行支持。

## 6. 测试设计

工作阶段从仓根运行，`P` 为 plan-109/auto-os-distro/r05/d06-pack，`K` 为仅本计划所有的新制备根。以下均为拟执行命令或交互步骤，实际运行、失败和时间记 §9。每个新增自动用例含准备、子进程、清理不超过 10 秒。制备和真实交互全程分开计时，保留完整会话墙钟。既有证据仅用于未变输入。

| 检查 | work 操作与判据 | 初态 |
|---|---|---|
| V-01 | `python3 -B experiments/starryos/session/prepare.py "$P" "$K/stage"`。核对冻结包、输出和目录。反例覆盖错误身份、内容变化、既有目标和未发布半成品 | 待执行 |
| V-02 | 按新增 README 私有制盘，启动 q35。串口核对内核、Wayland、宿主、Shell 子进程与可见桌面。仅有进程、空桌面或空菜单不通过 | 待执行 |
| V-03 | 经 Launcher 启动两应用，输入标记、切换、保存、重开、关闭一窗后继续操作。用截图、保存文件和进程链排除假成功 | 待执行 |
| V-04 | AutoTerm 实测 `tty`、`stty size`、标记写入、交互中断与退出，观察实际 PTY、子进程及写出文件。串口命令不能替代 | 待执行 |
| V-05 | `GET/PUT /api/config/desktop`。验证有效值、无效值拒绝且未写盘、停服请求失败、重启后新进程读回、再次写入 | 待执行 |
| V-06 | 同一启动贯通 V-02～05，正常退出，逐一核对 PID、socket 和窗口。留存完整命令、逐项耗时、截图、串口及输入摘要，缺任一关键证据保持未通过 | 待执行 |

## 7. 验收标准

- AC-01 · V-01，发行输入与 K-01 依赖可追溯，原包和旧证据不变，异常输入被拒。
- AC-02 · V-02，StarryOS 内真实 Weston、AutoOS Shell、RQHost 与 Launcher 同时可用。
- AC-03 · V-03，Notes 与 Explorer 由菜单启动，焦点隔离，数据可重开读回，关闭互不影响。
- AC-04 · V-04～05，PTY 可交互、可回收，设置服务掉线可观察，重启后保留数据并恢复操作。
- AC-05 · V-06，单次完整会话可复核地退出，无残留。分别标明 Weston、直驱和其他内核的覆盖范围。

## 8. 执行步骤

主检出维护本计划。实施树 `D:/autostack/.wt/os-143/auto-os`，分支 `plan-143-dev`。产物 `D:/autostack/plan-artifacts/plan-143/`，WSL 专属工作目录 `~/os143`。无原生任务面板时以此清单为准。

- [x] T-01 work · 核对冻结输入、发行菜单、K-01 引导和 Aunix 对照，写入 session/README.md 及阶段报告。V-01～06，AC-01。
- [x] T-02 work · 接 T-01，新增 session/prepare.py、反例并制备隔离来宾。V-01，AC-01。
- [ ] T-03 work · 接 T-02，新增会话启动与观察入口，实测桌面、Shell、RQHost 和 Launcher。V-02，AC-02。
- [ ] T-04 work · 接 T-03，验证菜单、并窗、焦点、保存重开及单窗关闭。V-03，AC-03。
- [ ] T-05 work · 接 T-02 可先核对 PTY，接 T-03 做 AutoTerm 实际输入与退出。V-04，AC-04。
- [x] T-06 work · 接 T-02 独立验证配置服务及恢复。V-05，AC-04。
- [ ] T-07 work · 接 T-03～06，在同一会话重放并退出，整理 docs/reports/plan-143.md、限制与路线。V-06，AC-01～05。
- [ ] T-08 review · 接 T-07，独立复核批准快照、实现及 V-01～06，提交 docs/reviews/plan-143.md，判定 AC-01～05。
- [ ] T-09 merge · 接 T-08 通过，健康闸门、受影响回归、快进、归档、链接核对及清理。AC-01～05。

## 9. 复审记录

- 2026-12-27 · `stage: work` · r1 · 3/9 · `outcome: needs_fix` · `next: T-03`。实施树 `D:/autostack/.wt/os-143/auto-os`，分支 `plan-143-dev`，基面 `8cef80e`。T-01 调研 `c395fe6`，T-02 制备与 T-06 服务 `c4d1295`。首轮 `~/os143/r1`，Windows 副本 `D:/autostack/plan-artifacts/plan-143/r1`，46 项摘要核对 1.038 秒（含复制及生成）。
  - V-01 从冻结 D06 r05 原件独立制备 123.844 秒，35 载荷、12 菜单、6 条可发现命令。私有镜像制备 16.219 秒，K-01 的 459 个依赖、D06 47 件及辅助文件共 512 件。使用 `python3 -B experiments/starryos/session/test_prepare.py "$P"`，10/10，运行 0.160 秒，含启动和发现共 7.947 秒。每例从 setup 至 cleanup 计时，单位秒。changed_template 0.001093，existing_output 0.000534，incomplete_transfer 0.015232，inside_pack 0.000555，menu_matrix 0.000756，rq_only 0.000729，truncated_archive 0.137294，wrong_app_id 0.001843，wrong_index 0.000651，wrong_release 0.000911。无跳过。V-05 GCC 静态开发制备 17.848 秒；来宾 `time sh /opt/k03/config.sh` 0.14 秒，含两次启停、合法及拒绝读写、文件和备份检查，PID 217 → 223。以上为定向检查，未启动统一测试。
  - V-02 首轮失败，D06 工具接受 rqhost，拒绝 `--internal-desktop-shell`，退出 2。V-03、04 在同一 Weston 中独立完成，待随完整 Shell 重放。V-06 首轮关窗后进程消失，但交互 shell 提前收尸，两个 wait 返回 127，残留 socket。整轮人工交互 519.651 秒，35 帧、34 次输入工具操作，最长 4.070317 秒。下一步单独制备冻结源码对应的 Shell 工具，原 35 件不变。

- 2026-12-27 · `stage: work` · r1 · 0/9 · 进入 T-01。批准快照 `42ec62d941fefb7742fa61ca3cc3ea3e5690eba1`，计划文件 SHA-256 `d1eab9ed08797798a92d0cdaeab9f145b5c07c89d442c9351c79fb0095b62393`。

- 2026-12-27 · `stage: new` · PLAN-143 r1 · `outcome: pass` · `next: work`。用户授权调研、登记和开始执行 K-03。主仓 `79cc7f1`，§0～8 为本次实施基线，未运行本计划用例。

## 10. 待澄清事项

暂无阻断首批实验的决策。自有合成器直驱输出与 zCore 分别保留独立验收，不据此关闭整个 K-03。
