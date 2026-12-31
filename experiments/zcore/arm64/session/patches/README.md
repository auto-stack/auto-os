# PLAN-162 zCore ARM64 增量补丁（`0031`）

本目录仅存放叠加在历史 30 份基线补丁（`0001`–`0030`，严禁篡改）之上的 1 份增量补丁，均以 `git apply --cached --whitespace=error` 从上游 `zCore@8de51f4e81fb38a40eb1146b7cc5bc857df4e49a` 干净重放：

- 30 份基线补丁（`0001`–`0030`）合并 diff SHA-256：`12d80ae1ed85ed7d2657857b4e1c2dade2b7d7799d7939350d382631a5731962`
- 31 份完整补丁（`0001`–`0031`）合并 diff SHA-256：`2b3f481ade3bed44aa4f7e173bee117c8c9a8b61f3331345b66927cf9dce8309`

## 补丁清单

| 补丁 | 涉及文件 | 变更说明 |
|---|---|---|
| `0031-arm64-writable-data-sfs.patch` | `drivers/src/virtio/{blk.rs, mod.rs}`、`kernel-hal/src/bare/arch/aarch64/cpu.rs`、`linux-object/src/fs/mod.rs`、`linux-syscall/src/file/file.rs`、`zCore/src/fs.rs` | 1. `VirtIoBlk` 协商 `VIRTIO_BLK_F_FLUSH`（`1 << 9`），实现真实 `VIRTIO_BLK_T_FLUSH = 4`（2 描述符链 `req -> status`）并导出原子写/刷计数 `blk_io_stats()`；<br>2. `cpu::reset()` 关机前输出 `OS162_BLK_IO writes=... flushes=...`；<br>3. `zCore/src/fs.rs` 用 `ReadOnlyFs`/`ReadOnlyINode` 包装只读 VirtIO-Blk 0 `SimpleFileSystem`，阻止对 `/` 的写入触发 `rcore-fs-sfs` panic 并向用户态干净返回 `EIO`（`errno=5`）；<br>4. `linux-object/src/fs/mod.rs` 实现 512 B 扇区对齐写穿透块设备 `RwVirtioBlkDev`（`sync()` 调用底层 `blk.flush()`），自动探测第二块 SFS 魔数块设备（`0x2f8d_be2b`）并以可写模式挂载至 `/data`（日志 `OS162_DATA_SFS source=virtio-blk index=1 writable=1 mount=/data`），同时提供 `sync_data_fs()`；<br>5. `linux-syscall/src/file/file.rs` 在 `sys_sync`、`sys_fsync`、`sys_fdatasync` 中显式调用 `linux_object::fs::sync_data_fs()`，确保 `/data` SFS 超级块、空闲位图、脏 inode 及块设备刷写全部落盘。 |
