# PLAN-162 独立只读终审记录

<a id="review-01"></a>

## 第一轮独立终审（`review-01` · PASS · 2026-12-31）

- **审查对象**：[PLAN-162](../plans/archive/162-spark-zcore-arm64-writable-session.md) · 冻结提交 `57efe990dff2af2a61d4df94990fa404c9905cd9`（分支 `plan-162-dev`，合入 `9b2506c`）
- **审查子代理**：`PLAN-162 Independent Reviewer`（只读审计，会话 `aa09f679-eef3-43bd-9eb2-a69b0dac0b13`）
- **独立复跑产物目录**：`/home/zpm/autostack/plan-artifacts/plan-162/auto-os/review162-01`（9/9 独立 QEMU PID 与 token）
- **结论**：**`VERDICT: PASS`**（零阻断、零高危、零中危缺陷；全部 AC-01～AC-06 满足）

### 1. 代码、补丁与只读边界审计

- 工作树 `/home/zpm/autostack/.wt/os-162/auto-os` 复审前后 `git status --short` 均为空、零符号链接；变更仅限 PLAN-162 所属 15 个文件，历史补丁 `0001`–`0030` 及 PLAN-153～161 套件零改动。
- `0031-arm64-writable-data-sfs.patch`：核实 `VIRTIO_BLK_F_FLUSH = 1 << 9` 协商、真实 `VIRTIO_BLK_T_FLUSH = 4` 双描述符链与原子 `BLK_WRITES`/`BLK_FLUSHES` 计数、`ReadOnlyFs`/`ReadOnlyINode` 保护只读根盘 `/` 干净拒写（`errno=5`）、`RwVirtioBlkDev` 512 B 扇区对齐写穿透与 `sync() -> blk.flush()`、自动挂载第 2 块 SFS 至 `/data` 及 `sys_sync`/`sys_fsync`/`sys_fdatasync` 同步刷新 `/data`。
- 静态反汇编 `formal06-kernel/wait_for_interrupt.disasm`（SHA-256 `f03a2054...`）确证 `executor::arch::wait_for_interrupt` 含真实 `0xffff0000402b5a14: d503207f wfi` 指令且 `yield` 数为 `0`。
- `run.py` 仅对 TCG 启用 `-icount shift=auto,sleep=on`，KVM 保持真实硬件时钟且 `check.py` 显式禁止 KVM 出现 `-icount` 与 `kernel-irqchip=off`；复核全部 9 份 `qmp_events.jsonl` 零外部刺激；零隐式编译。

### 2. 独立全量复跑（`review162-01`，共 9 次冷启）与离线复算

- **宿主机门控快照（20 核 Spark）**：开始 `2026-12-31T21:36:00+0800` `loadavg=[8.24, 8.55, 9.12]`；结束 `2026-12-31T21:37:44+0800` `loadavg=[9.86, 9.03, 9.23]`；全量 9 次冷启总耗时 **`104.006 s`**（9 个唯一 PID 与 token，全部 `rc=0`）：
  - `aunix`（Aunix KVM）：guest `16.314 s` / total **`30.445 s`**（≤ 180 s），自动 RQHost `180 ms`
  - `tcg-boot1` / `tcg-boot2`（zCore TCG `icount`）：**`35.059 s`**（RQHost `1359 ms`、`writes=43 flushes=8`、`wfi_calls=587`） / **`17.920 s`**（`writes=29 flushes=4`、`wfi_calls=10`），`data.sfs` 链 `c948391d71a7 → 6a768c10022f → b36498e5f9e5`
  - `round1-boot1` / `round1-boot2`（zCore KVM GICv3）：**`5.514 s`**（RQHost **`276 ms`**、`writes=43 flushes=8`、`wfi_calls=1064`） / **`2.997 s`**（`writes=29 flushes=4`、`wfi_calls=267`），`data.sfs` 链 `c948391d71a7 → b5ef7b5499d0 → 65af43a1fea9`
  - `round2-boot1` / `round2-boot2`（zCore KVM GICv3）：**`5.083 s`**（RQHost **`158 ms`**、`writes=43 flushes=8`、`wfi_calls=1120`） / **`2.937 s`**（`writes=29 flushes=4`、`wfi_calls=272`），`data.sfs` 链 `c948391d71a7 → 6fb3f8136ab8 → 3843c6cbe3f6`
  - `kvm-native`：**`1.611 s`**（`hello-ac.elf` 14 B `rc=0`）；`kvm-wfi`：**`2.374 s`**（空闲 CPU 占空比 **`2.94%`**，`0.0300 s / 1.0188 s` ≤ `35%`）
  - 跨平台全部 9 处双窗像素裁剪（Aunix == TCG == KVM R1 == KVM R2）及 Boot 1 → Boot 2 重启 `rev=3` 像素 100% 逐字节一致；只读 `rootfs.sfs` 字节零变更。
- **全部离线核验、变异反例、单测与历史回归（每条均 ≤ `10.000 s`）**：
  - `session/check.py`（`formal08`）：PASS（`1.124 s`）；`session/controls.py`（`formal08`）：12/12 拦截（`1.797 s`）
  - `session/check.py`（`review162-01`）：PASS（`1.163 s`）；`session/controls.py`（`review162-01`）：12/12 拦截（`1.932 s`）
  - `tests/test_zcore_arm64_session.py`：7/7 OK（`0.182 s`）；`test_zcore_arm64_wfi.py`：9/9 OK（`0.135 s`）；`test_zcore_arm64_rq.py`：7/7 OK（`0.001 s`）
  - 历史 `wfi/check.py`（`P161/formal03`）：PASS（`1.600 s`）；历史 `rq/check.py`（`P160/formal02/suite`）：OK `boots=23`（`0.993 s`）

### 3. 非阻断说明与收尾处理

- `N-01` / `N-02`（报告措辞微调：`MODE=debug` / `179.142 s` 与反例第 10、11 项准确名称 `rq_listen_over_5000ms`、`forbidden_irqchip_off`）已在 T-09 归档提交中同步修正；`N-03`（`check.py` 扩展校验 `qmp_events.jsonl` 命令白名单）留作后续可选加固。
