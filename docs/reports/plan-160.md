# PLAN-160 执行报告：Spark ARM64 上的 zCore Counter RQ 窗与 K-05 闭环（K-05 E）

- **实施计划**：[PLAN-160 r1（已归档）](../plans/archive/160-spark-zcore-arm64-counter-rq.md)
- **独立终审**：[PLAN-160 Review 01（PASS）](../reviews/plan-160.md#review-01)
- **前置归档**：[PLAN-153（K-05 A/B）](../plans/archive/153-spark-zcore-arm64-native.md)、[PLAN-158（K-05 C）](../plans/archive/158-spark-zcore-arm64-linux-abi.md)、[PLAN-159（K-05 D）](../plans/archive/159-spark-zcore-arm64-counter-window.md)
- **复现入口**：[experiments/zcore/arm64/rq/README.md](../../experiments/zcore/arm64/rq/README.md) · [补丁说明](../../experiments/zcore/arm64/rq/patches/README.md) · [受测边界](../plans/DEBTS.md#zcore-arm64-160)
- **私有产物根**：`P160=/home/zpm/autostack/plan-artifacts/plan-160/auto-os`（`0700`，已登记于 `policy.json`）

## 1. 冻结输入与产物身份

| 项 | 路径 / 标识 | SHA-256 / 规格 |
|---|---|---|
| 冻结清单 | `P160/formal01-kernel/manifest.json` | `5a92028c2d5542cf9a9e88c0940f0ececc908fc554e261068d16d6594c65408f` |
| 28 份补丁干净重放 diff | `P160/formal01-kernel/kernel.patch`（`0001`–`0028`） | `7c56d7ba9943290e47d00904b6ede48852b84a201a704505e655cc4c3fccfd22` |
| zCore UEFI `esp.img` | `P160/formal01-kernel/esp.img`（77,594,624 B） | `d924fcfac8fe3b98a49fc002fc6f97fffa506676ba918933f192d067850addab` |
| zCore 只读 `rootfs.sfs` | `P160/formal01-kernel/rootfs.sfs`（246,117,376 B） | `d33665d3fedc17b00ad14f05744d1260dbe9d498463adad4f43f26bf5c9eced4` |
| Aunix 只读 `payload.ext4` | `P160/payload10/payload.ext4`（288,358,400 B） | `6f08a5c1fa6d18011eeb09e58ce0da72c4bd34915d10fba3fe40c6c2ec6a9d8c` |
| 复用 `autonix-counter` | `P159` 逐字节复用（零 X11 `NEEDED`，7 项动态库） | `0c54dbdc95d107f94335a96656198980469d19ab9aef2cfbf2a70701ce23c1fb` |
| 复用 `counter-bad` | `P159` 单字节篡改坏包 | `740976b1d6c03e602315bfcf950f1160019f79b22915ae635480caf5128617c2` |
| 复用 `compositor` | `P159` 逐字节复用（2 项动态库） | `ddb878b0de5f7ca1825a963b55256c7ce36bcb72f92566234bf2e98cc8afbd85` |
| 复用 `hello-ac.elf` | `P153` 静态 AArch64 原件 | `83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d` |
| 新建 `auto-ui-tool` (`rqhost`) | `auto-ui@5c27078b` release 纯 Wayland（零 X11，7 项动态库） | `1d8668200dca9538c8b07d62036871aded3412472e5b636f58865f0f8603b702` |
| 新建 `ui-desktop` | `auto-os` `host/desktop` release 纯 Wayland（零 X11，7 项动态库） | `4d7999cec59dc0746289a5c486068875561308e30df818f9c56f10a869b18866` |
| 新建 `session` / `adopt` / `ipc_probe` | Nix `gcc-wrapper-15.3.0` PIE（仅 `libc.so.6`） | `72230654…` / `22e8b82f…` / `610bb7d9…` |

## 2. 真实首错定位与最小增量修复

1. **宿主桌面包校验器 AArch64 架构适配（`host/desktop/src/{linux_pkg.rs, ace_host.rs}`）**：
   - `aunix03` 实测 `ui-desktop --launch-installed counter --verify-only` 返回 `rc=1`：原 `linux_pkg.rs` 硬编码了 `x86_64`、`x86_64-unknown-linux-gnu.2.42` 与 `EM_X86_64 (0x003e)`。按 `#[cfg(target_arch = "aarch64")]` 补齐 `aarch64` / `aarch64-unknown-linux-gnu` / `EM_AARCH64 (0x00b7)`（x86_64 路径零改动），并在 `counter.release.json` 使用 `AUNIX_RELEASE_STATUS`（`digest-only-unsigned-m3-w2`）。`os-desktop` ARM64 单元测试 `linux_pkg::rqhost_ensure_tests`（4/4，`0.35 s`）与 `ace_host::tests`（16/16，`0.03 s`）全部通过。
2. **补丁 `0025-rq-hardening.patch`**：承接 PLAN-159 复审观察项，为 `gnu.rs` 增加 `checked_add`/`checked_mul`、为阻塞 `eventfd`/`timerfd` 增加 `ThreadState::Dying` 退出检查、为 `sendmsg`/`recvfrom` 增加控制/缓冲上限，并将 `RoPageCache::MAX_PAGES` 从 40,960（160 MiB）提升至 65,536（256 MiB）。
3. **补丁 `0026-unix-shutdown-and-wait4-log.patch`**：`smoke-kvm01/rq` 与 `smoke-exp01` 实测 `auto-ui-tool rqhost` 在 0.35 s 内监听就绪，但 `ui-desktop` 在 `transport::connect().is_ok()` 丢弃 `UdsEnd` 时永久卡死在 `reader.join()`——原因是 `sys_shutdown` 未对 `UnixStream` 分派，导致 `libc::shutdown(fd, SHUT_RDWR)` 失败且不唤醒阻塞读线程；同时 `wait4` 处 `warn!` 日志导致 `WNOHANG` 轮询刷屏 PL011。补丁实现 `UnixStream::shutdown(SHUT_RD/WR/RDWR)` 并在 `State::drop` 唤醒等待者，将 `wait4` 日志降级为 `info!`。
4. **补丁 `0027-unix-dying-wakeup.patch`**：`smoke-exp02` 成功经 `rqhost` 渲染 `Counter: 0` 并响应该 `F8` 发送 `SIGTERM`，但多线 `rqhost` 的 `accept`/`recv` 线程仍持有栈上 `Arc<UnixStream>` 阻塞，导致 `State::drop` 未触发、客户端收不到 EOF 且 `waitpid(host)` 超时。补丁在 `LinuxProcess::release()` 记录 `Weak<UnixStream>`，在 `proc.exit()` 将线程置为 `Dying` 后由 `wake_all_futexes()` 统一唤醒并令 `accept_until`/`recv_until` 返回 `EINTR`，使所有线程有序退出并仅在最后一个引用释放时触发 `State::drop` → 客户端精确收到 `HostLost`。
5. **补丁 `0028-virtio-blk-multiblock.patch`**：`smoke-rq03` 实测单扇区（512 B）`virtio_drivers::VirtIOBlk` 对 44.7 MiB `autonix-counter` 产生 91,520 次同步 KVM MMIO 陷入（首轮耗时 >10 s）。补丁在 `drivers/src/virtio/blk.rs` 实现 64 KiB 连续 DMA 多扇区 split-virtqueue `VirtIoBlk` 并在 `RoPageCache` 中按 16 页（64 KiB）批量预读，使单次冷启端到端时间由 >10 s 降至 **1.524～4.803 s**（全员低于 10.000 s 红线逾 2 倍）。
6. **历史失败留存**：`aunix01`–`04`、`smoke-kvm01`、`smoke-exp01`–`03`、`smoke-rq03`、`smoke-tcg-rq01` 及 `formal01`（`tcg/rq` 抓到 `rqhost` 初始占位帧 `[rqhost] 窗口未登记`，已在 `run.py` 增加 `screendump_ready` 后重跑 `formal02`）全部保留于 `P160/` 未覆盖。

## 3. 正式验收矩阵（`P160/formal02/suite`）

基于干净 28 补丁重放构建的 `P160/formal01-kernel/manifest.json`（构建耗时 `165.280 s`），在记录宿主机门控快照（`P160/formal02-gate.log`，前 load `3.75` / 61 GiB 可用，后 load `3.01` / 63 GiB 可用；后台存在其他计划 `plan-1533`/`plan-1535` 并行任务，在此负载下仍大幅优于时限）后，完整运行 23 次独立冷启动（`suite_id=2031efe4c4c1d6ec3f9fa6ffba3d297b`，总耗时 `1m 59s`）：

### 3.1 Aunix ARM64 KVM 与 zCore ARM64 TCG 基线

| 平台 / 用例 | QEMU PID | setup | QMP 握手 | guest | cleanup | total | auto-RQHost 监听 | 时限 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| Aunix ARM64 KVM（全量序列） | `2690855` | `6.491 s` | `0.155 s` | `16.769 s` | `0.000 s` | `29.605 s` | `165 ms`, `50 ms` | guest ≤ 180 s |
| zCore ARM64 TCG `rq`（2 轮） | `2694023` | `0.334 s` | `0.006 s` | `29.010 s` | `0.064 s` | `29.433 s` | `1020 ms`, `1064 ms` | guest ≤ 60 s |
| zCore ARM64 TCG `explicit` | `2700323` | `0.341 s` | `0.016 s` | `16.747 s` | `0.062 s` | `17.184 s` | —（显式宿主复用） | guest ≤ 60 s |

### 3.2 zCore ARM64 KVM 连续两轮 × 9 例 / 10 次冷启动（共 20 次冷启动）

| 用例 | Round 1 PID(s) | R1 guest(s) | R1 端到端 total | Round 2 PID(s) | R2 guest(s) | R2 端到端 total | 预算 |
|---|---|---|---:|---|---|---:|---:|
| `native` | `2703634` | `1.260 s` | `1.569 s` | `2706940` | `1.222 s` | `1.524 s` | ≤ 10.000 s |
| `ipc`（`ipc` + `rights` 2 冷启） | `2703880`, `2704057` | `0.796 s`, `0.744 s` | `2.117 s` | `2707151`, `2707328` | `0.977 s`, `1.021 s` | `2.595 s` | ≤ 10.000 s |
| `verify-independent` | `2704217` | `1.282 s` | `1.566 s` | `2707755` | `1.503 s` | `1.802 s` | ≤ 10.000 s |
| `verify-rq` | `2704540` | `1.275 s` | `1.545 s` | `2707998` | `1.309 s` | `1.604 s` | ≤ 10.000 s |
| `bad-independent` | `2704790` | `1.568 s` | `1.851 s` | `2708296` | `1.309 s` | `1.584 s` | ≤ 10.000 s |
| `bad-rq` | `2705010` | `1.329 s` | `1.617 s` | `2708555` | `1.456 s` | `1.746 s` | ≤ 10.000 s |
| `independent`（2 轮 GUI） | `2705215` | `3.173 s` | `3.481 s` | `2708823` | `3.227 s` | `3.536 s` | ≤ 10.000 s |
| `rq`（自动 RQHost ×2 + adopt） | `2705775` | `3.980 s` | `4.303 s` | `2709385` | `4.487 s` | `4.803 s` | ≤ 10.000 s |
| `explicit`（F8→SIGTERM→HostLost） | `2706538` | `2.619 s` | `2.919 s` | `2710075` | `2.567 s` | `2.857 s` | ≤ 10.000 s |

- **4 次 KVM 自动 RQHost 监听实测**：Round 1 **`95 ms` / `66 ms`**，Round 2 **`85 ms` / `68 ms`**（全部 ≤ `5000 ms`）。
- **跨平台像素一致性**：Aunix KVM、zCore TCG、zCore KVM Round 1 与 Round 2 的 `independent`（5 帧条带）、`rq`（5 帧条带）与 `explicit`（首帧条带）SHA-256 逐像素完全一致，`frame_closed` 均为空白桌面。

### 3.3 离线核验、隔离变异反例与单元测试（均 ≤ 10.000 s）

| 核验命令 | 结果 | 耗时 |
|---|---|---:|
| `check.py --manifest formal01-kernel/manifest.json --suite formal02/suite` | **OK**（23 次独立冷启、28 补丁干净重放、跨平台像素一致） | `0.946 s` |
| `controls.py --manifest formal01-kernel/manifest.json --suite formal02/suite` | **16/16 隔离变异反例全部按目标断言拒绝** | `2.723 s` |
| `python3 -m unittest tests/test_zcore_arm64_rq.py -v` | **7/7 通过** | `0.001 s` |
| `cargo test --offline --bin ui-desktop linux_pkg::` / `ace_host::tests::` | **20/20 通过**（4 + 16） | `0.38 s` |

## 4. 验收条款对照（AC-01～AC-06）

- **AC-01**：通过（零 X11 `NEEDED`，逐字节复用 `P159` Counter/坏包/compositor 与 `P153` `hello-ac.elf`，28 补丁从 `8de51f4` 干净重放一致）。
- **AC-02**：通过（Aunix KVM 16.769 s 完成全部预检、独立窗、自动 RQHost `[165 ms, 50 ms]`、显式 `HostLost` 与像素基线）。
- **AC-03**：通过（zCore KVM 连续两轮 2×9 例 / 20 次冷启 + TCG `rq`/`explicit` 全部通过，跨平台像素一致，4 次 KVM 自动监听 `66～95 ms`）。
- **AC-04**：通过（全部 18 次 KVM 用例端到端 `1.524～4.803 s` ≤ `10.000 s`，Aunix / TCG / QMP / 清理均在各自限额内）。
- **AC-05**：通过（`check.py` `0.946 s`、`controls.py` 16/16 `2.723 s`、`unittest` 7/7 `0.001 s`）。
- **AC-06**：通过（[独立只读终审 PASS](../reviews/plan-160.md#review-01)，独立复测 `review160-01/suite` 23 次冷启动全过、KVM 18 例 `1.045～4.493 s`、auto-RQHost `68～84 ms`、`check.py` `0.975 s`、`controls.py` 16/16 `2.768 s`；已合入归档、清理 `.wt/os-160` 并于主检出复算通过，K-05 A～E 正式闭环）。
