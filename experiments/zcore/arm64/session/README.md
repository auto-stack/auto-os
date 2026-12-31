# Spark ARM64 zCore 可写块盘持久化与多应用桌面会话（PLAN-162）

本目录交付 [PLAN-162](../../../../docs/plans/archive/162-spark-zcore-arm64-writable-session.md)（轨道 1a-2 · 对标 K-03）的增量内核补丁（`0031`）、多窗口 Wayland 合成器（`compositor_multi.c`）、可持久化 Wayland 笔记面板（`notes_pad.c`）、多阶段会话编排器（`session162.c`）、显式构建脚本、无隐式编译运行器、离线复算器与 12 项隔离变异反例。

## 核心能力

1. **只读系统盘 + 可写持久化数据盘双块盘架构**：
   - `VirtIO-Blk 0`（`readonly=on`，`rootfs.sfs`）：继续以 `RoPageCache` + `ReadOnlyFs`/`ReadOnlyINode` 包装挂载于 `/`，字节零变更，来宾向 `/` 写入干净返回 `EIO`（`errno=5`）而非触发 `rcore-fs-sfs` panic。
   - `VirtIO-Blk 1`（可写，`data.sfs`）：由 `0031-arm64-writable-data-sfs.patch` 自动识别第二个 SFS 魔数块设备（`0x2f8d_be2b`），经 512 B 扇区对齐写穿透 `RwVirtioBlkDev` 挂载于 `/data`，配合真实 `VIRTIO_BLK_T_FLUSH`（type=4）与 `sys_sync`/`sys_fsync`/`sys_fdatasync` 落盘刷写，冷关机后由全新 QEMU 进程挂载同盘 100% 完整读回。
2. **多窗口 Wayland 合成器（`1024×600`）**：
   - `compositor_multi.c` 支持最多 8 个并发 `xdg_toplevel` 窗口，维护各自像素缓冲、标题栏焦点色区分、点击切焦与抬升、独立 `[X]` 关闭按钮；默认左槽 `(16, 36)` 分配给 Counter，右槽 `(528, 36)` 分配给 `NotesPad`。
3. **双应用并发桌面会话 + 跨冷重启持久化闭环**：
   - **Boot 1**：并发运行逐字节复用的 PLAN-160 纯 Wayland `autonix-counter`（经 `adopt` + `ui-desktop --launch-installed` + 自动 `auto-ui-tool rqhost`）与 `notes_pad` → 交互 Counter（`0→1→2`）→ 切焦至 `notes_pad` 写盘 `rev=2` → 独立关闭左窗 Counter（左区清净、后代全回收、右窗不受扰动）→ `notes_pad` 继续递增并经 `.tmp` + `fsync` + `rename` + `sync` 原子落盘 `rev=3`（含本轮唯一 `persist_nonce`）→ 关闭右窗正常关机。
   - **Boot 2（全新 QEMU 进程挂载同一 `data.sfs`）**：启动即校验 `/data/session/note.dat` 的 `rev=3` 与 `persist_nonce`、验证 `ftruncate` + `fsync` + `unlink` + `sync`，随即并发打开已加载并渲染 `rev=3` 的 `notes_pad` 与独立 `autonix-counter`，确认跨平台（Aunix KVM / zCore TCG / zCore KVM Round 1 & Round 2）全部窗口像素裁剪逐字节一致。

## 复现命令（严格零隐式编译）

```bash
export P162=/home/zpm/autostack/plan-artifacts/plan-162/auto-os

# 1. 显式构建：编译 3 份来宾 C 制品，干净重放 0001-0031 补丁构建内核并反汇编核验真实 wfi 指令
python3 experiments/zcore/arm64/session/prepare.py --dest "$P162/formal06-kernel"

# 2. 正式全量套件（9 次冷启：Aunix + TCG 双冷启 + KVM Round 1/2 双冷启 + native + WFI）
python3 experiments/zcore/arm64/session/run.py \
  --manifest "$P162/formal06-kernel/manifest.json" \
  --out "$P162/formal08"

# 3. 离线复算（<= 10.000 s）
python3 experiments/zcore/arm64/session/check.py \
  --manifest "$P162/formal06-kernel/manifest.json" \
  --suite "$P162/formal08"

# 4. 12 项隔离变异反例（<= 10.000 s）
python3 experiments/zcore/arm64/session/controls.py \
  --manifest "$P162/formal06-kernel/manifest.json" \
  --suite "$P162/formal08"

# 5. 离线单测（<= 10.000 s）
python3 -m unittest -v tests/test_zcore_arm64_session.py
```

## 相关文档

- 补丁说明：[patches/README.md](patches/README.md)
- 执行报告：[docs/reports/plan-162.md](../../../../docs/reports/plan-162.md)
- 技术债台账：[docs/plans/DEBTS.md](../../../../docs/plans/DEBTS.md)
