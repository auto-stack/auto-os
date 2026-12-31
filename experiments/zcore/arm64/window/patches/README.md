# zCore ARM64 K-05 D Patch Series (`0015`–`0024`)

Applied strictly on top of upstream zCore (`8de51f4ee053bcaaf435897febf648bcb4d45479`),
K-05 A/B (`0001`–`0007`), and K-05 C (`0008`–`0014`). Clean replay of all 24 patches
is cryptographically verified by [kernel.py](../kernel.py) and [check.py](../check.py).

| Patch | Purpose |
|---|---|
| `0015-virtio-display-input.patch` | Expand VirtIO MMIO map (`0x4000`), GIC-400 `IrqManager<96>`, 768 MiB RAM under rayboot's 1 GiB map, fix `InputCapability::from_bitmap` shift overflow (`1u8 << (i % 8)`), byte-granular MMIO config reads in `VirtIoInput` for ARM64 KVM ESR_EL2.ISV decoding, remove stuck hardware cursor, register VirtIO-Blk/GPU/Input (tablets before keyboards so `/dev/input/event0` is pointer), flush VirtIO-GPU in `FbDev::write_at`. |
| `0016-wayland-abi.patch` | Add Linux Wayland/event-loop syscalls: `epoll_create1/ctl/pwait`, `eventfd2`, `timerfd_create/settime/gettime`, `memfd_create` + seals + `fallocate`, `socketpair`, `accept4`, `UnixStream::poll/async_poll`, `MSG_DONTWAIT` + multi-fd `SCM_RIGHTS`, `getdents64` `d_type`, `fchmod`/`fchmodat`, `brk`, `sched_yield`, `kill(SIGTERM/SIGKILL)`. |
| `0017-ondemand-exec.patch` | Add `VmObject::new_readonly_paged`, unused-PTE guard, lazy private anon & read-only file `mmap`, paged `File::get_vmo`, and `clone(0x4111)` (`CLONE_VFORK\|CLONE_VM\|SIGCHLD`) `vfork_with_stack`. |
| `0018-virtio-blk-sfs.patch` | Mount read-only VirtIO-Blk SFS (`0x2f8dbe2b`) rootfs with fallback to embedded `USER_IMG`, rejecting writes on bare aarch64. |
| `0019-rootproc-gnu-elf.patch` | Route dynamic GNU PIE `ROOTPROC` through `prepare_gnu` and avoid `xmas-elf` panics on modern GNU sections/headers (`SHT_RELR`, `PT_GNU_PROPERTY`). |
| `0020-memfd-backing.patch` | Pin shared VMO on open `memfd` descriptions so `mmap -> write -> munmap -> pread/mmap` stays coherent until final close/unmap, while keeping regular file F-02 weak-ref reclamation intact. |
| `0021-fast-exec-statx.patch` | Demand-paged `prepare_gnu_inode` (`PT_LOAD` read-only segments paged on demand from SFS inode), `STATX`/`CLOSE_RANGE` `ENOSYS` fallback, demote hot-path user page-fault and per-syscall PL011 logs to `debug!`, emit `OS159_VIRTIO`/`OS159_SFS` at `warn!`. |
| `0022-userptr-fstatat-empty.patch` | Add missing `self.check()?` null-pointer guard in `UserPtr::as_c_str` and handle `AT_EMPTY_PATH` in `sys_fstatat`. |
| `0023-o1-sfs-cache.patch` | Replace `rcore-fs`'s $O(N)$ linear-scan `BlockCache` with a heap-allocated $O(1)$ read-only 4 KiB page cache (`RoPageCache`) over VirtIO-Blk. |
| `0024-exit-wake-threads.patch` | Wake blocked sibling threads (`wake_all_futexes` + `ThreadState::Dying` check in `sys_epoll_pwait`) on `exit_group`/`kill(SIGTERM/SIGKILL)` so multi-threaded processes and `compositor` terminate and report `PROCESS_TERMINATED` immediately. |
