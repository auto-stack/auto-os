---
roadmap_id: K-05
plan_id: PLAN-162
status: archived
feature_name: spark-zcore-arm64-writable-session
author: [Antigravity]
plan_revision: 1
lead_repo: auto-os
depends_on: [PLAN-161]
created_at: 2026-12-31
updated_at: 2026-12-31
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/kernel-ports]
current_step: 9
total_steps: 9
---

# [PLAN-162] Spark ARM64 zCore 可写块盘持久化与多应用桌面会话（轨道 1a-2 · 对标 K-03）

## 0. 变更摘要

承接已归档的 [PLAN-161（WFI 空闲唤醒与 GICv3 适配）](161-spark-zcore-arm64-wfi-wakeup.md)与用户批准的「轨道 1（现有内核适配深化）」第二期目标。此前 Spark ARM64 zCore（[PLAN-159](159-spark-zcore-arm64-counter-window.md)～[PLAN-161](161-spark-zcore-arm64-wfi-wakeup.md)）仅支持**单只读根盘**（`RoPageCache` + `rootfs.sfs`）与**单窗口合成器**。本计划在保留只读系统盘与真 `WFI` + 内核态 KVM GICv3（`0001`–`0030` 零改动）的前提下，通过增量补丁 `0031+` 为 zCore ARM64 补齐**第二块可写持久化 VirtIO-Blk SFS 数据盘（`/data`）及真实 `VIRTIO_BLK_T_FLUSH` 落盘刷写**，并将来宾软件合成器升级为**多窗口 Wayland 合成器（`1024×600`，并发多窗、点击切焦与独立关窗）**，在 Aunix ARM64 KVM 对照、zCore TCG 与连续两轮 zCore KVM GICv3 **冷启动 1（多应用并发操作 + 持久化写盘）→ 关机 → 冷重启 2（新 QEMU 进程挂载同盘读回并渲染）** 中完成端到端验收，推进 zCore ARM64 至 K-03 级多应用持久化会话能力。

## 1. 目标

1. **可写 VirtIO-Blk SFS 持久化数据盘（`/data`）与真实刷盘**：
   - 在 `drivers/src/virtio/blk.rs` 实现真实 `VIRTIO_BLK_T_FLUSH`（type=4）命令与读写计数遥测（`OS162_BLK_IO writes=... flushes=...`）；
   - 在 `zCore/src/fs.rs` 与 `linux-object/src/fs/mod.rs` 保持第一块 SFS（VirtIO-Blk 0，`rootfs.sfs`）为只读 `RoPageCache` 挂载于 `/`，自动识别第二块可写 SFS（VirtIO-Blk 1，`data.sfs`），以扇区对齐写穿透设备包装并经 `MountFS` 挂载于 `/data`；
   - 确保 `sys_fsync` / `sys_fdatasync` / `sys_sync` 完整刷新 `/data` SFS 元数据与底层块设备（调用 `VirtIoBlk::flush()`），实现冷关机再冷重启后数据 100% 持久可读，且系统只读根盘 `rootfs.sfs` 字节零变更、向 `/` 写入被明确拒绝。
2. **多窗口 Wayland 合成器（`1024×600`）**：
   - 交付 `compositor_multi.c`（基于 pinned Nix `libwayland-server`），同时维护多张已映射 `xdg_toplevel` 窗口及各自像素缓冲、标题栏焦点高亮、独立 `[X]` 关闭按钮与 z-order 叠放；支持点击切换焦点与指针路由，以及独立关闭任一窗口而不影响其余存活窗口。
3. **真实多应用并发桌面会话 + 跨冷重启持久化验证**：
   - 在同一会话内并排并发运行两款真实图形 Wayland 应用：
     - **窗口 1（左槽）**：逐字节复用 PLAN-160 冻结纯 Wayland AArch64 **`autonix-counter`**（通过 `ui-desktop --launch-installed` + 自动 `auto-ui-tool rqhost` 拉起）；
     - **窗口 2（右槽）**：可持久化 Wayland 笔记面板 **`notes_pad`**（启动时从 `/data/session/note.dat` 读回持久化版本与记录，点击按钮递增并经临时文件 + `fsync` + `rename` + `sync` 原子落盘至 `/data/session/note.dat`）。
   - 验证完整闭环：**双窗同时可见 → 分别交互更新（Counter `0→1→2`、Notes 写 `rev=2`）→ 点击关闭左窗 Counter（自动 RQHost 回收、左区清净、右窗保持可见可点）→ 右窗继续操作写 `rev=3` 落盘 → 关闭右窗正常关机 → 核验宿主机 `data.sfs` 摘要变化 → 全新 QEMU 冷重启挂载同一 `data.sfs` → `notes_pad` 启动即加载并渲染 `rev=3` + 校验 Boot 1 随机 `nonce` 一致**。
4. **全量回归与零退化**：
   - 全程运行于 Spark 原生内核态 KVM GICv3（`gic-version=3,kernel-irqchip=on`）与真实 `WFI`（静态反汇编确证 `d503207f wfi`、每轮冷启 `wfi_calls > 0`、`timer_irqs > 0`、零外部刺激）；
   - 同份冻结内核二进制同步通过 PLAN-161 WFI 20×50 ms 空闲唤醒回归（空闲 CPU 占空比 ≤ `35%`）与 PLAN-153 静态 `hello-ac.elf` 回归；
   - 提供离线核验器 `check.py`、≥ 12 项隔离变异反例 `controls.py` 与离线单测 `tests/test_zcore_arm64_session.py`，每条离线命令严格 ≤ `10.000 s`，每次 KVM 冷启严格 ≤ `10.000 s`（自动 RQHost 监听 ≤ `5000 ms`）。

## 2. 架构方案

```text
zCore@8de51f4 + 0001..0030（历史零改动） + 0031-arm64-writable-data-sfs.patch
  ├─ VirtIO-Blk 0 (readonly=on,  rootfs.sfs) -> RoPageCache  -> MountFS "/"     （系统只读根盘，字节不可变）
  ├─ VirtIO-Blk 1 (writable,     data.sfs)   -> RwBlkDevice  -> MountFS "/data" （可写持久化 SFS + VIRTIO_BLK_T_FLUSH）
  ├─ DevFS -> "/dev" (fb0 1024x600, input/event0 tablet, input/event1 keyboard)
  └─ RamFS -> "/tmp" (Wayland/RQHost Unix sockets, wl_shm memfd)

多应用持久化桌面会话（Boot 1 -> 关机 -> Boot 2 冷重启，同一 data.sfs）：
  compositor_multi (1024x600, 多窗 z-order / 焦点切换 / 独立 [X] 关闭)
   ├─ 左槽窗口: ui-desktop --launch-installed -> auto-RQHost -> autonix-counter (0 -> 1 -> 2 -> 关闭回收)
   └─ 右槽窗口: notes_pad -> /data/session/note.dat (Boot1 写入 nonce+rev=3+fsync+rename+sync -> Boot2 冷启读回渲染 rev=3)
```

## 3. 技术栈与固定输入

- 私有产物根：`P162=/home/zpm/autostack/plan-artifacts/plan-162/auto-os`（`0700`，登记于 `policy.json`）。
- 只读复用基线：`P153`、`P156`、`P159`、`P160`（复用 `P160/payload10` 冻结 `autonix-counter`、`ui-desktop`、`auto-ui-tool`、`hello-ac.elf`、Nix glibc/Wayland 运行库、`P156/tools` QEMU 8.2.2、`P156/cargo` 离线依赖、`zCore@8de51f4e`）与 `P161`。
- 隔离工作树：`/home/zpm/autostack/.wt/os-162/auto-os`（分支 `plan-162-dev`），严禁触碰 `/home/zpm/autostack/auto-os` 及兄弟目录 WIP。

## 4. 需求分析与背景调查

- **内核盘点**（`P161/src/adapted`）：
  1. `drivers/src/virtio/blk.rs`：已具备 64 KiB DMA `write_block()` 实现，但 `flush()` 当前为空操作 `Ok(())`；需补齐真实 `VIRTIO_BLK_T_FLUSH = 4`（2 描述符链）与 `BLK_WRITES` / `BLK_FLUSHES` 原子计数。
  2. `zCore/src/fs.rs` 与 `linux-object/src/fs/mod.rs`：`rootfs()` 仅扫描首个 SFS 块设备以 `RoPageCache` 打开，`create_root_fs()` 已采用 `MountFS` 挂载 `/dev` 与 `/tmp`。需扩展自动发现第二块 SFS 块设备（`idx > root_idx`）并以写穿透 `RwBlkDevice` 打开，在 `create_root_fs()` 挂载至 `/data`，同时在 `sys_sync()` 中一并刷新已挂载的 `/data` `SimpleFileSystem`。
  3. `linux-syscall/src/file/file.rs`：已分发 `FSYNC`、`FDATASYNC`、`SYNC`、`FTRUNCATE`、`RENAMEAT`、`MKDIRAT`、`UNLINKAT`；需实测在 `rcore-fs-sfs` 可写盘上的完整路径及跨冷启一致性。
  4. `experiments/zcore/arm64/window/guest/compositor.c`（425 行）：单窗设计（单一 `active` 指针），适合抽离为 `experiments/zcore/arm64/session/guest/compositor_multi.c` 升级为多窗合成器（保留 `wl_shm` + `xdg-shell` + `xdg-decoration` 兼容 `autonix-counter` 与 `rqhost`）。

## 5. 详细设计

### 5.1 内核增量补丁（`experiments/zcore/arm64/session/patches/0031-arm64-writable-data-sfs.patch`）

1. **禁止篡改历史 `0001`–`0030`**：全部改动仅以 `0031+` 增量补丁叠加，确保 PLAN-153～161 离线复算 100% 不变。
2. **`drivers/src/virtio/blk.rs`**：实现 `InnerBlk::flush()`（`VIRTIO_BLK_T_FLUSH = 4`，`req -> status` 2 描述符链）与写/刷原子统计接口，确保每次 `write_block` 与 `flush` 真实提交给 QEMU VirtIO-Blk 后端。
3. **`zCore/src/fs.rs` & `linux-object/src/fs/mod.rs`**：
   - `RwBlkDevice` 实现 `rcore_fs::dev::Device`：`read_at` / `write_at` 按 512 B 扇区对齐执行读改写与直写穿透（避免停机丢脏页），`sync()` 调用 `blk.flush()`。
   - 扫描 `all_block()` 中第二个 SFS 魔数设备（`0x2f8d_be2b`）并以 `SimpleFileSystem::open(rw_dev)` 打开，经 `MountFS` 挂载到 `/data`（并在根盘创建 `/data` 空目录作为挂载点），启动打印 `OS162_DATA_SFS source=virtio-blk index=... writable=1 mount=/data`，关机打印 `OS162_BLK_IO writes=... flushes=...`。
   - `sys_sync()` 除同步根 FS 外，显式同步已注册的 `/data` FS。

### 5.2 来宾多窗口合成器、持久化应用与会话编排（`experiments/zcore/arm64/session/guest/`）

1. **`compositor_multi.c`**：`1024×600` 多窗 Wayland 合成器（最多 8 窗并发，双槽默认并排 `Slot 0` 左、`Slot 1` 右；独立像素缓冲、焦点高亮标题栏、点击切焦与抬升、`[X]` 独立关窗、事件日志 `OS162_WM`）。
2. **`notes_pad.c`**：独立纯 Wayland 图形应用（连接 `WAYLAND_DISPLAY` + `wl_shm` + `xdg_toplevel`），启动读取 `/data/session/note.dat` 并绘制版本号与色块条；内置可点击 `ADD`（版本 +1）与 `SAVE`（写 `/data/session/note.tmp` → `fsync` → `rename` → `sync`）按钮，实时输出 `OS162_NOTES` 遥测。
3. **`session162.c`**：统一驱动 Aunix KVM 与 zCore（TCG/KVM）的多阶段来宾入口：
   - `boot1`：并发启动 `ui-desktop --launch-installed`（自动 RQHost + `autonix-counter`）与 `notes_pad`，核验双窗并发、点击切焦与交互、关闭 Counter 后 `adopt` 回收后代且 `notes_pad` 继续运行并落盘 `rev=3`（含本次唯一 `nonce`）→ 全部关闭退出。
   - `boot2`：冷重启挂载同一 `data.sfs`，启动 `notes_pad`（读回并渲染 `rev=3`）+ 独立 `autonix-counter` 双窗并发，执行文件系统持久化/原子重命名/截断/删除与只读根盘拒绝写入核验 → 全部关闭退出。
   - `native` / `wfi`：复用 `hello-ac.elf` 与 `wfi_probe` 做静态与真 WFI 回归。

### 5.3 规范增量

- **SD-162-01（无应用合同破坏）**：不改变 `docs/specs/release/linux-app-launch.md` 既有合同；同步更新 `docs/plans/DEBTS.md`、`docs/design/06-low-power-devices-and-kernel-roadmap.md` 与 `docs/roadmaps/autoos-kernel-ports.md`。

## 6. 测试设计

| 编号 | 测试项 | 平台 / 模式 | 核心观测与判据 |
|---|---|---|---|
| V-01 | 31+ 补丁干净重放与 `wfi` 反汇编 | 离线构建校验 | `0001`–`0030` 零改动；31+ 补丁干净重放；反汇编确证 `d503207f wfi` |
| V-02 | Aunix ARM64 KVM 双窗持久化对照 | Aunix KVM（`boot1` + `boot2` 跨冷重启） | 同一份 `compositor_multi`、`notes_pad`、`autonix-counter`、`ui-desktop`、`auto-ui-tool`，建立双窗像素与持久化基线 |
| V-03 | zCore TCG 双窗持久化跨冷重启 | zCore TCG（GICv3 + 真 WFI，`boot1` + `boot2`） | 双窗并发渲染、焦点切换、独立关窗、`data.sfs` 跨冷重启读回 `nonce` + `rev=3`、只读 `/` 拒写 |
| V-04 | zCore KVM 连续两轮双窗持久化跨冷重启 | zCore KVM（GICv3 + 真 WFI，Round 1 & Round 2 各 `boot1` + `boot2`） | 每轮冷启 ≤ `10.000 s`、自动 RQHost 监听 ≤ `5000 ms`、`data.sfs` 摘要变化、`rootfs.sfs` 不变、`OS162_BLK_IO writes>0 flushes>0`、`wfi_calls>0`、跨平台双窗像素一致 |
| V-05 | WFI 20×50 ms 与静态原生回归 | zCore KVM GICv3（同份冻结内核） | 20×50 ms 空闲唤醒全过、宿主 CPU 占空比 ≤ `35%`、`hello-ac.elf` 14 B 退出 0 |
| V-06 | 离线复算、≥ 12 项变异反例与单测 | 离线（每条 ≤ `10.000 s`） | `check.py`、`controls.py`（≥ 12 项涵盖持久化伪造、`data.sfs` 未变、只读根盘被改、缺 `flushes`、单窗假冒双窗、关窗未清屏、超 10 s、缺 WFI 等）与 `tests/test_zcore_arm64_session.py` 全过 |

## 7. 验收标准

<a id="ac"></a>

| ID | 验收标准 | 覆盖 |
|---|---|---|
| AC-01 | 历史 `0001`–`0030` 零改动，增量补丁 `0031+` 从 `zCore@8de51f4` 干净重放通过，反汇编确证真实 `wfi` 指令；只读根盘 `rootfs.sfs` 字节零变更且拒绝写入 | V-01, V-03, V-04 |
| AC-02 | 第二块可写 VirtIO-Blk SFS（`/data`）真实落盘并通过 `VIRTIO_BLK_T_FLUSH` 刷盘：Boot 1 写入随机 `nonce` 与 `rev=3` 关机后 `data.sfs` 摘要变化，全新 QEMU Boot 2 挂载同盘完整读回并在窗口渲染 `rev=3`（`writes>0`、`flushes>0`） | V-02, V-03, V-04 |
| AC-03 | 多窗口合成器（`1024×600`）同时呈现并驱动 `autonix-counter`（RQ 窗）与 `notes_pad` 两款图形应用：实证双窗同时可见、焦点切换与独立更新、关闭左窗 Counter 后右窗保持活跃可写盘且左区恢复背景色、所有后代子进程完整回收 | V-02, V-03, V-04 |
| AC-04 | 连续两轮 zCore KVM GICv3（`boot1` + `boot2`）每次冷启 ≤ `10.000 s`、自动 RQHost 监听 ≤ `5000 ms`、`wfi_calls > 0`，同份内核通过 WFI 20×50 ms（占空比 ≤ `35%`）与静态 `hello-ac.elf` 回归 | V-04, V-05 |
| AC-05 | 离线核验器 `check.py`、≥ 12 项隔离变异反例 `controls.py` 与离线单测全部通过且每条严格 ≤ `10.000 s`；零隐式编译 | V-06 |
| AC-06 | 独立只读终审 PASS，合入归档、清理 `.wt/os-162`、主检出复算通过（含 PLAN-160/161 历史复算不退化）并推送 `origin/main` | 全部 |

## 8. 执行步骤

- [x] T-01 创建隔离工作树 `.wt/os-162/auto-os`（`plan-162-dev`）与私有产物根 `P162`，准备干净 `zCore` 克隆并应用 30 份基线补丁。
- [x] T-02 实现并导出 `0031-arm64-writable-data-sfs.patch`（`VIRTIO_BLK_T_FLUSH`、读写刷计数、`RwBlkDevice`、`/data` 自动挂载与 `sys_sync` 同步），实测跨冷重启落盘与只读根盘保护。
- [x] T-03 实现多窗口合成器 `compositor_multi.c`、持久化图形应用 `notes_pad.c` 及多阶段会话驱动 `session162.c`，在 Aunix KVM 与 zCore KVM/TCG 验证双窗并发与跨重启读回。
- [x] T-04 实现 `experiments/zcore/arm64/session/{profile162.py, kernel.py, prepare.py, run.py}`，跑通显式构建与全量套件（Aunix + TCG + 2 轮 KVM 双冷启 + WFI/静态回归）。
- [x] T-05 实现离线核验器 `check.py`、≥ 12 项隔离变异反例 `controls.py` 与离线单测 `tests/test_zcore_arm64_session.py`（每条 ≤ `10.000 s`）。
- [x] T-06 干净重放全部补丁构建冻结制品，记录宿主机门控快照并执行正式全量验收批次、离线复算、反例与单测。
- [x] T-07 编写 `experiments/zcore/arm64/session/README.md`、`patches/README.md` 与 `docs/reports/plan-162.md`，提交至 `plan-162-dev` 转 `execution_done`。
- [x] T-08 派发独立只读复审子代理审计冻结提交并在新目录独立复跑正式套件与反例。
- [x] T-09 终审 PASS 后合入 `main`、记录复审、更新设计 06 / 路线图 / `DEBTS.md`、归档清理 `.wt/os-162`、主检出复算并推送 `origin/main`。

## 9. 复审记录

| 日期 | stage | plan_id | plan_revision | outcome | next |
|---|---|---|---:|---|---|
| 2026-12-31 | new | PLAN-162 | 1 | pass | work（依据用户 2026-12-31「继续」推进轨道 1 既定序列，立即创建 `.wt/os-162` 启动 T-01 实施） |
| 2026-12-31 | final_review | PLAN-162 | 1 | pass | merge & archive（独立复审 `review-01` @ `57efe99`：`review162-01` 9/9 冷启 `104.006 s`、KVM `1.611～5.514 s`、RQHost `158～276 ms`、WFI 占空比 `2.94%`、`check.py` `1.163 s`、`controls.py` 12/12 `1.932 s`，见 [plan-162.md](../../reviews/plan-162.md#review-01)） |

## 10. 待澄清事项与计时口径

- **无阻塞待澄清项**：沿用用户 2026-12-31 已批准的统一计时预算——全部普通离线单测、复算器与变异反例 ≤ `10.000 s`；QMP ≤ `10 s`、Aunix KVM ≤ `180 s`、zCore TCG ≤ `60 s`、清理 ≤ `5 s`；每次 zCore KVM 冷启端到端 ≤ `10.000 s`、自动 RQHost 监听 ≤ `5.000 s`；WFI 空闲 CPU 占空比 ≤ `35%`。
