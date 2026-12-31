# PLAN-162 执行报告：Spark ARM64 zCore 可写块盘持久化与多应用桌面会话

- **对应计划**：[PLAN-162](../plans/archive/162-spark-zcore-arm64-writable-session.md)（轨道 1a-2 · 对标 K-03） · [独立终审](../reviews/plan-162.md#review-01)
- **实施分支**：`plan-162-dev`（隔离工作树 `/home/zpm/autostack/.wt/os-162/auto-os`，基线 `6f649d9`）
- **私有产物根**：`P162=/home/zpm/autostack/plan-artifacts/plan-162/auto-os`（`0700`）
- **执行日期**：2026-12-31

---

## 1. 关键工程发现与诊断历程（T-02～T-06）

全部诊断与早期批次目录均保留于 `P162/diag-*`、`P162/formal01`～`formal07` 未删除：

1. **只读根盘防 panic 包装（`diag-persist01`）**：`rcore-fs-sfs/src/lib.rs:47` 在底层 `Device::write_at` 返回错误时会直接 panic。在 `0031` 中用 `ReadOnlyFs`/`ReadOnlyINode` 包装 VirtIO-Blk 0 只读 `SimpleFileSystem`，使得向 `/` 写入干净返回 `EIO`（`errno=5`，`OS162_RO_DENY ok=1 mode=zcore errno=5`）且不发生内核 panic。
2. **数据盘稀疏容量对齐**：`P156/pack` 生成的空 SFS 镜像头部声明 `262144` 块而文件体积仅 49 KiB，在 `prepare.py` 中显式执行 `qemu-img resize -f raw data-init.sfs 8M`（`8,388,608 B`）使 QEMU VirtIO-Blk 具备可分配扇区空间。
3. **`SimpleFileSystem::sync()` 完整刷盘**：`rcore-fs-sfs` 的 `INode::sync_all()` 仅写单 inode 而不刷超级块、空闲位图及 `device.sync()`。`0031` 在 `sys_sync`/`sys_fsync`/`sys_fdatasync` 中同步触发 `linux_object::fs::sync_data_fs()`，进而调用 `VirtIoBlk::flush()`（`VIRTIO_BLK_T_FLUSH = 4`）。
4. **单核 TCG 下冻结 `auto-ui-tool` 100 ms `recv_wait` 墙钟超时定位（`diag-tcg-*`、`diag-p161-tcg-ctrl4`、`diag-tcg-icount-*`）**：
   - 在当前高负载（`loadavg 7.5–10.1`）下，不仅 PLAN-162 `tcg-boot1`，连已归档未改动的 PLAN-161 `formal02-kernel` `tcg-rq` 也在 `1633 ms` 复现相同 `Error: "rqhost 采纳失败: Io(\"send: Broken pipe (os error 32)\")"`。
   - 根因为冻结的 PLAN-160 `auto-ui-tool`（`rqhost.rs:454`）在 `accept()` 后硬编码 100 ms 墙钟超时 `client.recv_wait(100)`，而单核 TCG 仿真速率约慢于 KVM 20 倍且默认 `CNTVCT_EL0` 走真实墙钟。
   - 仅对 TCG 模式启用 QEMU 官方指令耦合虚拟时钟 `-icount shift=auto,sleep=on`（连续 3 次 `diag-tcg-icount-1..3` 3/3 通过，`28.019`–`30.102 s`）；**KVM 模式保持 100% 硬件真实时钟**，且 `check.py` 显式禁止 KVM 参数包含 `-icount`。
5. **像素采样与退窗确定性**：`run.py` 在截屏前统一停靠光标至窗口外 `(WIDTH-20, HEIGHT-20)` 并按 `OS162_WM frame=` 帧号显式等待 `notes_pad` 每次 `ADD`/`SAVE` 重绘提交；`notes_pad.c` 退出前先销毁 `xdg_toplevel`/`xdg_surface`/`wl_surface` 并 `wl_display_roundtrip()` 确保 `compositor_multi` 完成末窗清屏后再退出。

---

## 2. 冻结制品与静态反汇编核验（`P162/formal06-kernel`）

- 显式构建命令：`python3 experiments/zcore/arm64/session/prepare.py --dest $P162/formal06-kernel`（内部耗时 **179.142 s** / 外部墙钟 `178.92 s`，内含全新 `zCore` 克隆、31 补丁干净重放、`MODE=debug` 内核构建、`compositor_multi`/`notes_pad`/`session162` 沙箱编译、`payload.ext4`、`rootfs.sfs` 与 `data-init.sfs` 制作）。
- 31 补丁干净重放（`git apply --cached --whitespace=error`）：
  - 历史 `0001`–`0030` 零改动；
  - 全部 31 份（`0001`–`0031`）合并 diff SHA-256：`2b3f481ade3bed44aa4f7e173bee117c8c9a8b61f3331345b66927cf9dce8309`（`283,727 B`）。
- 冻结内核 ELF（`os`）SHA-256：`64a21fbf1e84bd30492fb41d38a4d67ad14fac264676f253166e6abaec2e97b4`
- 只读根盘 `rootfs.sfs` SHA-256：`036c8a50cec6312cf4bac3eb30a0744d54276e71104bbcb697993b522970ab87`
- 初始数据盘 `data-init.sfs`（`8,388,608 B`）SHA-256：`c948391d71a721982a9bfd0b5010388dcdb73a6f440b17741c5dd239bc902f7b`
- 清单 `formal06-kernel/manifest.json` SHA-256：`e773ed17166a5c2e3168cc55ed94cddf50f60dc21812b089b55ee0a6560773b8`
- 静态反汇编核验（`wait_for_interrupt.disasm` SHA-256 `f03a2054093986419c2254037323fd027296ae3fb504dae9d35ece9f709e0579`）：
  - 符号 `executor::arch::wait_for_interrupt` 确含真实指令 `0xffff0000402b5a14: d503207f wfi`，`yield` 指令数为 `0`。

---

## 3. 正式全量验收结果（`P162/formal08`，共 9 次冷启动）

- 宿主机门控快照（20 核 Spark）：开始 `2026-12-31T21:30:34+0800` `loadavg=[9.80, 9.10, 9.49]`；结束 `2026-12-31T21:32:10+0800` `loadavg=[7.91, 8.66, 9.30]`。
- 全量 9 次冷启动总耗时：**95.996 s**（9 个唯一 QEMU PID 与 9 个唯一挑战 token，全部正常关机，零外部刺激，只读 `rootfs.sfs` 字节零变更）。

### 3.1 9 次冷启动逐项指标

| 冷启例 | 平台 / 加速器 | 模式 | 来宾耗时 | 端到端耗时（限额） | 自动 RQHost 监听（≤ 5000 ms） | `OS162_BLK_IO`（writes / flushes） | `OS161_IRQ_SUMMARY`（`timer_irqs` / `wfi_calls`） | `data.sfs` 摘要变化（前 12 位） |
|---|---|---|---:|---:|---:|---|---|---|
| `aunix` | Aunix ARM64 KVM | `linux` | 11.644 s | **25.220 s**（≤ 180 s） | 105 ms | — | — | —（对照基线） |
| `tcg-boot1` | zCore TCG（GICv3 + `icount`） | `boot1` | 30.524 s | **31.144 s**（≤ 60 s） | 784 ms | `43 / 8` | `8171 / 443` | `c948391d71a7` → `3d457394e283` |
| `tcg-boot2` | zCore TCG（GICv3 + `icount`） | `boot2` | 16.828 s | **17.642 s**（≤ 60 s） | — | `29 / 4` | `4500 / 11` | `3d457394e283` → `719728d4c8c9` |
| `round1-boot1` | zCore KVM GICv3（真时钟） | `boot1` | 4.435 s | **5.040 s**（≤ 10.0 s） | **123 ms** | `43 / 8` | `1894 / 1047` | `c948391d71a7` → `6a798dea70f9` |
| `round1-boot2` | zCore KVM GICv3（真时钟） | `boot2` | 2.846 s | **3.445 s**（≤ 10.0 s） | — | `29 / 4` | `968 / 397` | `6a798dea70f9` → `2480f99ac25a` |
| `round2-boot1` | zCore KVM GICv3（真时钟） | `boot1` | 4.434 s | **5.052 s**（≤ 10.0 s） | **196 ms** | `43 / 8` | `1989 / 1126` | `c948391d71a7` → `c021e767623a` |
| `round2-boot2` | zCore KVM GICv3（真时钟） | `boot2` | 3.165 s | **3.791 s**（≤ 10.0 s） | — | `29 / 4` | `930 / 331` | `c021e767623a` → `338d456c8edd` |
| `kvm-native` | zCore KVM GICv3（真时钟） | `native` | 1.173 s | **1.762 s**（≤ 10.0 s） | — | `0 / 0` | `12 / 2` | —（`hello-ac.elf` 14 B rc=0） |
| `kvm-wfi` | zCore KVM GICv3（真时钟） | `wfi` | 2.243 s | **2.839 s**（≤ 10.0 s） | — | `0 / 0` | `919 / 910` | —（空闲占空比 **3.92%**，0.040 s / 1.0212 s ≤ 35%） |

### 3.2 跨冷重启持久化链与跨平台双窗像素核验

- **三组跨冷重启持久化链完整衔接**：
  - TCG（`pnonce=0af7e101f129aad5c7509537`）：`c948391d71a72198` → Boot 1 落盘 `3d457394e2834fc3` → Boot 2 冷重启读回 `rev=3` + `ftruncate`/`unlink` 后 `719728d4c8c9519b`；
  - KVM Round 1（`pnonce=ac023b67394e81079ea443ae`）：`c948391d71a72198` → Boot 1 落盘 `6a798dea70f9d62b` → Boot 2 读回 `rev=3` 后 `2480f99ac25ac7e2`；
  - KVM Round 2（`pnonce=e384cadd2e825d544b9dc049`）：`c948391d71a72198` → Boot 1 落盘 `c021e767623aba96` → Boot 2 读回 `rev=3` 后 `338d456c8edd9ef8`。
- **跨平台逐像素一致**：Aunix KVM、zCore TCG、zCore KVM Round 1、zCore KVM Round 2 在 Boot 1（`c0, c1, c2, n0, n2, n3`）与 Boot 2（`c0, c1, n3`）的全部 9 个双窗裁剪区域 SHA-256 100% 逐字节一致；Boot 2 重启加载渲染的 `notes_pad rev=3` 像素与 Boot 1 关机前 `rev=3` 像素 100% 逐字节一致；关闭左窗 Counter 后左区清净且 `adopt` 回收全部后代（`bad_desc=0`），右窗 `notes_pad` 像素零扰动且继续可写盘。

### 3.3 离线复算、12 项隔离变异反例、单测与历史回归（全部严格 ≤ 10.000 s）

| 命令 | 结果 | 耗时 |
|---|---|---:|
| `experiments/zcore/arm64/session/check.py --manifest formal06-kernel/manifest.json --suite formal08` | **PASS**（9 次冷启、31 补丁、反汇编、持久化链、跨平台像素全过） | **1.359 s** |
| `experiments/zcore/arm64/session/controls.py --manifest formal06-kernel/manifest.json --suite formal08` | **12/12 变异反例全部拦截**（`disasm_no_wfi`、`data_sfs_unchanged`、`broken_data_chain`、`zero_blk_flushes`、`missing_ro_deny`、`missing_focus_switch`、`counter_close_not_cleared`、`reboot_pixel_mismatch`、`kvm_over_10s`、`rq_listen_over_5000ms`、`wfi_duty_over_35pct`、`forbidden_irqchip_off`） | **1.861 s** |
| `python3 -m unittest -v tests/test_zcore_arm64_session.py` | **7/7 OK** | **0.239 s** |
| `python3 -m unittest -v tests/test_zcore_arm64_wfi.py` | **9/9 OK** | **0.171 s** |
| `python3 -m unittest -v tests/test_zcore_arm64_rq.py` | **7/7 OK** | **0.002 s** |
| 历史回归 `experiments/zcore/arm64/wfi/check.py`（`P161/formal03`） | **PASS**（0001–0030 零受影响） | **2.278 s** |
| 历史回归 `experiments/zcore/arm64/rq/check.py`（`P160/formal02/suite`） | **OK suite boots=23** | **1.062 s** |

---

## 4. 归档收尾

[第一轮独立终审](../reviews/plan-162.md#review-01)（`review162-01`，9 次冷启 `104.006 s`、KVM `1.611～5.514 s`、WFI 占空比 `2.94%`、12/12 反例拦截）已出具 **`VERDICT: PASS`**。本计划已合入 `main`、登记 [DEBTS.md#zcore-arm64-162](../plans/DEBTS.md#zcore-arm64-162)、更新设计 06 与路线图、归档并清理 `.wt/os-162`。
