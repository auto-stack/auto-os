---
roadmap_id: K-02
plan_id: PLAN-142
status: archived
feature_name: zcore-x86-64-native-counter
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-27
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-125]
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 9
total_steps: 9
---

# [PLAN-142] zCore 独立内核 · x86_64 QEMU 上的 Auto 原生程序与 AutoUI Counter

本计划原以 PLAN-127 执行和终审。同步时远端已归档 [ACS 剪贴板 PLAN-127](127-acs-clipboard-service.md)，因此通过仓库取号器改为 PLAN-142。K-02、r1 验收和批准快照不变。分支、运行编号、临时路径及历史收据中的 127 沿用当时的标识。

## 0. 变更摘要

复用 [PLAN-125](125-starryos-x86-64-native-counter.md) 的制品和验收条件。用 OVMF 和 rboot 在 QEMU 内引导 zCore 的 Linux 兼容模式，按实际来宾行为分别报告原生 ELF、独立窗口、RQ 窗口的结果。对缺失能力先做最小复现，再用可回退的实验补丁验证。

## 1. 目标

- 从独立内核执行同一份直接 AC ELF，与 Aunix 的两条输出流和退出码逐字节核对。
- 以冻结安装入口启动同一个 A2R Counter，两种模式均点击、重绘、关闭、重开，并验证 RQHost 生命周期和断连。
- 分别保存上游原版和本地适配版结果。LibOS、Zircon 演示、换包、宿主代绘、关掉校验或仅看启动标记不能签收。

## 2. 架构方案

x86_64 QEMU → OVMF → rboot → zCore ELF（linux、baremetal-test）→ SFS initramfs → ROOTPROC。先用单程序盘直启，再用最小监督程序分离 stdout、stderr、退出码和进程。每轮记录运行编号、原版 SHA、补丁摘要、工具链、EFI、内核、磁盘、载荷、QEMU argv、串口和 debugcon。图形盘另带 GNU 动态库、合成器及其运行依赖。宿主只经 QMP 输入和读取来宾显示，不透传 Wayland 或 X11。

## 3. 技术栈

Rust nightly-2026-09-01、rust-src、x86_64-unknown-uefi、GNU Make、GCC、SFS、QEMU x86_64 q35、串口、QMP、Python/Pillow。优先使用上游 SMP=1 的独立测试配置。裸机镜像构建与来宾就绪、逐项自动验证分开计时。日常检查走开发配置，无隐式编译，每个新增测试连同准备和清理不超过 10 秒。

## 4. 需求分析与背景调查

依据 [设计 06 §1.1](../../design/06-low-power-devices-and-kernel-roadmap.md#kernel-ports)、[K-02](../../roadmaps/autoos-kernel-ports.md#k-02)、[Linux 应用启动合同](../../specs/release/linux-app-launch.md) 和 [K-01 实测](../../reports/plan-125.md)。用户 2026-12-26 确认登记后立即执行并尽可能跑通三项。本仓负责装配、探针、复现、独立内核实验补丁及结论。只在隔离副本验证上游差异，不改公共接口、产品包、第三方远端或组合 pin。仅本阶段验证，不含完整桌面、安装、移植其他 ISA 或发布。K-01 的单次合入豁免不沿用。

- 已核实 [zCore master 8de51f4](https://github.com/rcore-os/zCore/tree/8de51f4ee053bcaaf435897febf648bcb4d45479)、[rboot bf91bac](https://github.com/rcore-os/rboot/tree/bf91bac237c76ecb1fa766090f893dbaf15f73a3)。[裸机入口](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/zCore/Makefile#L374-L389)经 SFS 和 ROOTPROC 启动，[上游 CI](https://github.com/rcore-os/zCore/actions/runs/34034666655) 只能作平台参考。
- [Linux 装载器](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/linux-object/src/loader/mod.rs)和 VMAR 的地址计算需用固定地址 ET_EXEC 实测。原生程序含绝对调用，必须核实实际执行及输出，另测故障进程不能充当正常退出。
- [套接字](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/linux-syscall/src/net.rs#L39-L65)的 Unix 流路径缺失。[系统调用分派](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/linux-syscall/src/lib.rs)包含返回常量的身份与 sendmsg 调用。[锁](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/linux-syscall/src/file/fd.rs#L126-L143)及[文件映射](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/linux-object/src/fs/file.rs#L299-L317)须验证独立打开后的竞争和共享可见性。
- [设备节点](https://github.com/rcore-os/zCore/blob/8de51f4ee053bcaaf435897febf648bcb4d45479/linux-object/src/fs/mod.rs#L159-L192)按驱动注册 fb0 和 input。需实测分辨率、鼠标与按键事件、DRM 和共享内存。仅有 framebuffer 不足以声称已有 Weston 图形栈。

## 5. 详细设计

1. 复用 [K-01 输入检查](../../../experiments/starryos/prepare_inputs.py)、[GNU 库清单](../../../experiments/starryos/prepare_gnu.sha256)与 [D06 r05](../../reports/plan-109-freeze.json)。七件清单 SHA-256 为 `5cd05abed2978d7981d55e54593fb75aaa3fa51f51ce7a3637673d7a9d85972e`。原生 ELF 为 `11877c66cd142f0a19acb49972f08d88a4d2d585796fabbd8f09d9cce7348bd8`，Counter 为 `407860966ca727a5e95a791f1c5136cb7ec8d110486e49469a03121bde2d9f0f`。Aunix 使用同件的原始对照，若变更输入则重建双端对照。
2. 实测原版和必要的增量补丁。定位到具体程序头、系统调用或设备。先用最小失败例和正例隔离，再复跑原程序。不修改已签收 ELF。若触及装载地址，回归 ET_EXEC 和 ET_DYN、边界、错误路径与退出信号。
3. 将每个原始调用做成可单独运行的探针，避免第一个未实现调用终止所有后项。用非零 UID 双进程验证 PID、UID、双向消息、锁与文件映射，另验通过 SCM_RIGHTS 接收的描述符能读写同一对象。修复后再跑 [完整 IPC](../../../experiments/starryos/autoos-counter/ipc.c)。
4. 检查 PT_INTERP、TLS、动态库、线程、进程和信号。以 `ui-desktop` 做两模式预检、破坏副本反例和真实启动，指定冻结的 `AUTO_OS_RQHOST_LAUNCHER`。分别保留应用入口和合成器的失败，不把 IPC 故障推断成已实测的窗口结果。
5. 优先复用 Weston DRM/pixman。若目标只具备 fbdev，则在来宾内评估软件合成器接 framebuffer 和真实输入，仍须执行原 Wayland 客户端与 RQ 传输。核对启动器、客户端、套接字、自动与显式宿主、映射、回收和可见操作。任何桥接若改变公共语义须先修订计划。

### 规范增量

本期实验验证既有合同，无规范增量。按实测结果更新设计 06 与 K-02。受阻项在[台账](../DEBTS.md)记录版本、复现、责任与关闭条件，验收保持未通过。

## 6. 测试设计

下列用例登记时均未执行。基线为 AutoOS `308d5b9`、[PLAN-125 §6](125-starryos-x86-64-native-counter.md#6-测试设计)。WSL 在独立检出准备 rboot、内核和新的 rootfs，避免覆盖既有盘。参考入口如下，实际参数和补丁见 T-01 记录。

```bash
# zCore 根目录。R 指向核对过的 payload。
install -Dm755 "$R/hello-ac.elf" rootfs/x86_64/bin/hello-ac.elf
cargo image --arch x86_64
make -C zCore build ARCH=x86_64 LINUX=1 TEST=1 SMP=1
make -C zCore justrun ARCH=x86_64 LINUX=1 TEST=1 SMP=1 BOOT_DISK_READONLY=on CMDLINE='LOG=info:ROOTPROC=/bin/hello-ac.elf'
# 在图形来宾内。MODE 为 independent 或 rq。先加 --verify-only，再真实启动。
export AUTO_OS_RQHOST_LAUNCHER="$R/libexec/autoos/tools-checked-av/bin/auto-ui-tool"
"$R/bin/ui-desktop" --launch-installed counter --render-mode "$MODE" \
  --packages-root "$R/share/autoos/packages" \
  --release-manifest "$R/share/autoos/releases/counter.release.json"
```

| 检查 | 必需观察与反例 | 验收 |
|---|---|---|
| V-01 | 校验静态架构、摘要和 UEFI→zCore→SFS 证据，区分 Aunix、StarryOS、LibOS、上游 smoke 与本次。错件启动前拒绝。 | AC-01 |
| V-02 | 双端 stdout 为 14 字节 `48656c6c6f2c20776f726c64210a`，stderr 空，退出 0。单独收集双流，非零退出、异常、额外字节或仅有引导标记均失败。 | AC-02 |
| V-03 | 预检成功且不启动，改一字节遭拒。非零身份、真实对端、双向 UDS、传 fd、共享映射、竞争被拒与释放重取均通过。 | AC-03 |
| V-04 | 独立窗 0→1→2→Reset 0，正常关窗，重开为 0，无宿主接管。保存逐步截图、点击与新 PID。 | AC-04 |
| V-05 | 自动 RQHost 的连接、末窗关闭与真实 wait，重复 V-04。对本轮显式宿主确认首帧后 SIGTERM，客户端 HostLost 并退出，无回退或残留。 | AC-04 |
| V-06 | 从新副本至少两次冷启，复验 V-02～05；移除中断图、换运行编号、伪装 StarryOS、缺 PID/锁/套接字、只留上游成功标记均拒绝。 | AC-05 |

## 7. 验收标准

- AC-01　可从锁定输入重建并独立引导 x86_64 zCore，能拒绝错件。
- AC-02　同份原生程序在 Aunix 与 zCore 通过 V-02。
- AC-03　依赖可追溯，真实安装校验与通信通过 V-03。
- AC-04　同一 Counter 在两端两模式都通过 V-04、V-05，具有实际图像和回收证据。
- AC-05　V-06 通过，报告区分原版、适配版、失败、阻断和未验。任一必验缺失均不关闭 K-02。

## 8. 执行步骤

主检出维护计划。实施在 `D:/autostack/.wt/os-127/auto-os` 的 `plan-127-dev` 分支，Linux 构建独立副本。证据保存在 `D:/autostack/plan-artifacts/plan-127/`，大镜像和构建缓存使用 WSL 本地目录。

- [x] T-01 work · 核验输入及上游，新增 `experiments/zcore/README.md`、制备和启动入口，独立引导与对照，V-01 / AC-01。
- [x] T-02 work · 接 T-01，原生程序、双流监督与退出反例，必要时在 `experiments/zcore/patches/` 保存最小装载修复，V-02 / AC-02。
- [x] T-03 work · 接 T-01，新增 `experiments/zcore/probes/`，独立复现 IPC、进程和设备问题，逐项核对返回与实际效果，V-03 / AC-03。
- [x] T-04 work · 接 T-01、T-03，GNU 依赖、动态加载、两模式预检、真实通信及必要的内核适配，V-03 / AC-03。
- [x] T-05 work · 接 T-04，来宾合成与输入、安装态独立窗、真实 QMP 交互，V-04 / AC-04。
- [x] T-06 work · 接 T-05，验证自动和显式 RQHost、断连与回收，V-05 / AC-04。
- [x] T-07 work · 接 T-02～06，新增证据检查、两轮冷启、反例和 `docs/reports/plan-127.md`，V-06 / AC-05。阶段结果随时补记。
- [x] T-08 review · 接 T-07，独立复核同一提交、两端原始记录和反例，V-01～06 / AC-01～05。
- [x] T-09 merge · 接终审通过，执行子模块健康检查、合入回归、路线与归档核验。

## 9. 复审记录

- 2026-12-27 · `stage: merge` · r1 · **9/9** · `archived` → `cleaned` · `outcome: pass`。交付 `8dc76e2`，归档 `5a0edf65f541711da3912cc376965d343428935c`，已核对远端 main 同一提交。归档后检查 13 份文档的 90 个本地引用、14 个锚点及任务状态（1.324 秒），全部通过。
  - 两套 wt-guard 均通过，移除已合入的 `plan-127-dev`、工作树及空组。未提交清单和原件摘要与同步前一致，清理 145 份临时副本及两份进程日志。依据[未关闭的兼容性问题](../DEBTS.md#zcore-qemu-142)，在留存表 `os-142` 登记原编号的制备输入、失败与通过现场、Git 基线包和变基对照，由 AutoOS 装配 / AutoUI 维护。替换或复验相关内核路径并重跑正反例与计时后复核释放。

- 2026-12-27 · `stage: merge` · T-09 · r1 · **9/9** · `prepared` → `landed` → `canonical_verified`。见[交付报告](../../reports/plan-142.md)与[独立复审](../../reviews/plan-142.md)。
  - 从 `d5b144a` 同步。保留已归档的 ACS 计划、报告和复审，使用取号器为 K-02 登记 142。变基前后工作树干净，两种链接检查通过。逐提交比较两段变基，`c6cc9de` → `a1d54ff`，原实验树相同。换号与引用调整后从 `a89e181` 快进至 `8dc76e2`。145 份原有未提交文件的 SHA-256 一致。
  - 合入前体检 8.125 秒，26 个子模块、31 个清单仓均通过。落地主检出检查 1.991 秒，验收正文一致，42 个非文档文件及 K-01 对照、冻结清单未变，83 个本地引用和 13 个锚点有效。核对 Git 对象，设计 06 为 `3fd0fe6`，内核路线为 `b000632`，报告为 `d1620cc`，复审为 `62abe10`。无规范变更，沿用终审核验的两轮完整冷启动证据。

- 2026-12-27 · `stage: review` · `review_scope: final` · `outcome: pass` · r1 · T-08 · 8/9 · `next: T-09`。[独立复审](../../reviews/plan-142.md)由未参与实现的 `/root/final127` 完成。共享基线 `48a8d4e`，实施基面 `8cbb75c`，`reviewed_commit: c6cc9de0d9d1ef06d7ad041f28fdd4d08f24a53c`，原复审文档提交 `6fda881`。V-01～06 / AC-01～05 通过。核准在冲突处理中调整文档编号，保留实验标识、批准快照、验收和原始证据。无规范增量。

- 2026-12-27 · `stage: work` · PLAN-127 r1 · **7/9** · `outcome: pass` · `next: T-08`。T-07 完成，V-01～06 / AC-01～05 的工作阶段证据已就绪。独立复审、合入回归、归档和推送未执行。执行分支和待复审提交为 `D:/autostack/.wt/os-127/auto-os`、`plan-127-dev`、`c6cc9de0d9d1ef06d7ad041f28fdd4d08f24a53c`。接 `9795dc9`，内核和验据 `ce71e5e`、来宾串口 `a3ed00a`、计时内清理 ESP `4d376a7`。按计划更新设计 06、K-02、债务和实测报告，无规范增量。
  - 上游 `8de51f4ee053bcaaf435897febf648bcb4d45479`，rboot `bf91bac237c76ecb1fa766090f893dbaf15f73a3`。14 个补丁重放树 `ba980a52a1b1c6b27264237e7d1b71fcd625313a`。nightly-2026-09-01、QEMU 6.2 KVM、x86_64 单核 3 GiB。未改 D06 r05、Auto ELF、Counter、启动器、RQHost、握手或监听期限。Aunix 沿用 K-01 同件原始证据，校验原对照日志和制备记录 0.215 秒，未重启 Aunix。
  - k30 `6a499906608d056376719e685a7a762ef10b59ab08959a8ce28946dff88a23dd`，full31 `0f5c4ee4b49bfe57ec79c73003bfd65ed0e294bcd2152afb521dc1cf8fea0f5d`，bad31 `7512d377edc6e251200eef88aefd3ae865dfaf0914b35ed204ae9b86dcc938b6`。按实施分支 `experiments/zcore/README.md` 的 T-07 命令运行 `run_case.py CASE DIR --discard-esp` 和 `check_controls.py`，每次新建私有 ESP。内核按需读动态 ELF、单核驱动锁缓存 APIC ID、派生时等到 exec 或退出。两个辅助程序把记录和换行一起写出。WSL tmpfs 中验后清理副本，保留制备原件和原始记录。
  - 统一制备前等待约 961 秒。用户仅本次授权与其他仓并行，未豁免计时或功能。独立重放 0.654 秒，首组制备 33.699 秒含未优化 dev 增量内核 8.120 秒，刷新镜像制备 37.059 秒，最终脚本制备 0.240 秒。发现未单测。诊断 p1、a1、a2 和前三处失败均保留。r1 显式首帧与其他输出穿插，30.523 秒失败，原件无效导致其控制组停止，7 个反例未运行。r2 通过。f1 自动 RQ 13.954 秒、f2 双启动 IPC 10.618 秒超限。完整逐例墙钟和分项见实施分支 `docs/reports/plan-127.md`。
  - 最终 g1、g2 连续两轮共 87.922 秒，分别 39.279、48.642 秒。20 次冷启，18/18 完整用例和 8/8 控制组通过，64/64 反例拒绝，无跳过。原生 3.163 / 2.179 秒，预检与损坏副本 3.413～4.962 秒，IPC 联合传 fd 4.403 / 4.331 秒，独立 4.637 / 5.038 秒，自动 RQ 6.778 / 9.229 秒，显式断连 3.452 / 5.831 秒。四次自动监听 152、118、121、143 毫秒。最慢 9.228746416 秒计入子进程、操作、复读验据和清理，清理分项 0.012398～0.026664 秒。补充 d1 错件、原生失败及接口 14/14 通过，共 51.450 秒，最长 7.736583963 秒。
  - 现场 `D:/autostack/plan-artifacts/plan-127/t07/evidence/`。比较 20 个启动目录与 92 条调用记录 0.064 秒，复制并整理 129.906 秒，Windows 复核 SHA256SUMS 1227/1227 用时 0.953 秒。文档 16 个本地链接、92 项时间、10 条首帧记录及空白检查 0.525 秒。首次只看稀疏工作树漏掉 PLAN-126，改从 Git 树核验。保留通用 CLONE_VM、文件截断、信号、权限及完整桌面等差异，见实施分支 `docs/plans/DEBTS.md#zcore-qemu-127`。T-08 复核同一提交与两端原始证据，T-09 再做子模块健康检查及合入回归。

- 2026-12-27 · `stage: work` · PLAN-127 r1 · **6/9** · `outcome: needs_fix` · `next: T-07`。三项工作负载已在 x86_64 QEMU 实机跑通，自动宿主就绪有失败，完整冷启动耗时超限。保持 executing。未申请复审、合入或推送。
  - 实施分支 `plan-127-dev`，`D:/autostack/.wt/os-127/auto-os`。接上轮 `6866901`，T-04 `12cd2a2`、T-05 / T-06 `e388078`、热路径和验据 `aae5530`、传 fd 检查 `72e88ae`、报告及控制检查 `9795dc9929a538bb3403edcd36c8f316f77f2a44`。对应分支见 docs/reports/plan-127.md、experiments/zcore/README.md 和 docs/plans/DEBTS.md#zcore-qemu-127。沿用上轮 zCore、rboot、Rust、D06 r05 和 Aunix 基线，未改冻结程序或延长协议超时。13 个实验补丁从上游重放与 k27 实测源码一致。
  - T-04 / V-03 通过。GNU 安装预检两模式各两次通过，单字节反例四次拒绝。非零身份、SO_PEERCRED、双向 Unix 流、锁竞争和重取、共享映射、SCM_RIGHTS 通过。原生 n27 / n28 两次新 ESP 4.758 / 6.776 秒，stdout 为约定的 14 字节、stderr 空、退出 0。完整 IPC 两次 4.801 / 10.763 秒，传 fd 6.474 / 8.543 秒。探针独立核对 epoll、eventfd、timerfd、memfd、socketpair 与 subreaper。
  - T-05 / T-06 功能通过。来宾内单窗口 Wayland 合成器、fb0 与 PS/2，原始启动器和 Counter 以 UID 1000 运行。同一 k27 / full26 上独立 w27 / w29 为 27.434 / 28.758 秒，自动 RQ a27 / a29 为 52.033 / 88.608 秒，均完成 0 → 1 → 2 → Reset 0 → 关闭 → 新 PID 重开 0 → 关闭和 wait。显式 e27 / e28 为 26.377 / 30.213 秒，首帧后 F8 触发定向 SIGTERM，宿主 wait 143、客户端 HostLost、启动器退出 0。独立窗超出 800×600 的下缘有裁切，控件完整。无 DRM 或完整桌面验收。
  - T-07 / V-06 已收集两组通过记录和反例。a28 的宿主 1262 超过 5 秒才可用，随后完成交互但该轮仍拒绝。w28 读取不完整串口行，人工接续触发重复 QMP 握手，同样拒绝，修正后另起 w29。两组各 29 个反例均遭拒。29 个最终版启动目录的源码记录一致，`D:/autostack/plan-artifacts/plan-127/t04/SHA256SUMS` 共 1095 项复核通过。离线验据和完整启动分别计时。auto-plan-work 的单例 10.000 秒限制尚未满足，未豁免。下次先测大 ELF 重复映射和线程就绪开销，再复跑连续两轮并核对各例总耗时。T-08 / T-09 保留，未运行统一合入回归。

- 2026-12-26 · `stage: work` · PLAN-127 r1 · **3/9** · `outcome: blocked` · `next: T-04`。计划仍为 executing，三项工作负载中原生一项通过。用户授权登记后立即执行，未要求本次终审、合入或推送。无需改变验收条件。
  - 实施分支 `plan-127-dev` 位于 `D:/autostack/.wt/os-127/auto-os`。基线 `8cbb75c`，来宾与实验补丁 `3c4cec2`，制备和离线验据 `d90d772`，报告、K-02 状态和债务 `6866901ad2db5f110d18802002442d5e92e164c6`。该分支的 `experiments/zcore/README.md` 含重建命令，`docs/reports/plan-127.md` 列出每个运行编号、摘要和计时，`docs/plans/DEBTS.md#zcore-qemu-127` 记录分项复现及关闭条件。未改 auto-lang 或上游远端。
  - T-01、T-02 通过。锁定 zCore 8de51f4、rboot bf91bac、Rust nightly-2026-09-01、D06 r05 与 K-01 全部 GNU 输入。原版同盘在 0x201190 取指失败。十个本地实验补丁按序重放与实测源树相同，重新制备 13 件工具及 358 件根目录核对通过。错内核、错 SFS 在 QEMU 前均遭拒。适配版 `direct10` 直启，`nat1/nat2` 冷启耗时 3.474/3.199 秒，双流和退出码与已核验的 Aunix 原记录一致。非零退出、信号、额外字节、stderr 五次反例均拒绝。
  - T-03 探针与 Linux 对照完成。T-04 已完成 GNU 装载、两模式预检和单字节错件拒绝。竞争锁与释放重取通过。真实 UID 仍为 0，Unix 流、socketpair、epoll、eventfd 未实现，跨进程共享写入不可见，传 fd 和对端身份未到达，subreaper 未生效。fb0 可查询，缺 event0、card0，/dev/shm 建文件失败。AC-03 尚不成立。
  - T-05、T-06 仅做前置诊断。`lc10` 真正执行 Counter 后报 Wayland NoCompositor，`rc10` 自动拉起 RQHost 和客户端，连接失败 errno 38。两次集成诊断含关机各 13.281、26.808 秒，未列作日常测试。另盘 Weston 9 换用冻结 GNU 运行库后停在 epoll_create1。未观察到首帧，交互、关闭重开、宿主回收、断连及双轮全链均未验。无宿主代绘、降级或豁免。
  - 原件与证据在 `D:/autostack/plan-artifacts/plan-127/`，SHA256SUMS 共 1234 项复核通过。验据工具复测 18 次 CLI，8.753 秒，结果均符合预期。WSL Ubuntu-22.04 的 `/home/visus/os127` 保留独立构建和每轮 ESP。仅执行定向验证，未运行统一合入回归。
  - 恢复 T-04 时先以 `probe?pair`、`probe?rights` 和 `probe?socketpair` 推进真实身份、Unix 流、对端凭据、共享映射和描述符传递，再重放 K-01 完整 IPC。并行接口依赖是 epoll、eventfd、共享内存与输入。合成器可工作后在同一来宾复测两种模式。T-07～09 保持未完成。

- 2026-12-26 · `stage: work` · r1 · T-01～03 启动。合同 `8cbb75ccb2ad98804d5707adb1395fcef41a3f7b`，专树 `D:/autostack/.wt/os-127/auto-os`、`plan-127-dev`。D 盘空间受限，专树用稀疏检出。独立 Linux 构建目录 `Ubuntu-22.04:/home/visus/os127`，上游源码与产品仓隔离。

- 2026-12-26 · `stage: new` · PLAN-127 r1 · `outcome: pass` · `next: work`。按设计 06 §1.1 和 K-02 登记，沿用 PLAN-125 的验收。用户已授权登记后立即执行。0/9，未运行来宾。

## 10. 待澄清事项

当前无待定产品决策。平台缺口由 AutoOS 装配负责人逐项实测，超出独立内核实验范围的协议修改或外仓发布另行决策。
