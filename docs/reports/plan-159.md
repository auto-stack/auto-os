# PLAN-159 执行报告：Spark ARM64 上的 zCore Counter 独立窗（K-05 D）

2026-12-31 · 计划：[PLAN-159 r1](../plans/archive/159-spark-zcore-arm64-counter-window.md) · 终审：[review-01](../reviews/plan-159.md#review-01) · 路线：[K-05 D](../roadmaps/autoos-kernel-ports.md#k-05) · 复跑入口：[experiments/zcore/arm64/window/README.md](../../experiments/zcore/arm64/window/README.md) · 补丁集：[patches/README.md](../../experiments/zcore/arm64/window/patches/README.md)

## 1. 交付摘要

在 Spark ARM64 宿主上，基于固定源提交与 `P153`/`P156` 只读基线，冻结了同一份 AArch64 纯 Wayland（无 X11 `NEEDED`）`autonix-counter` 安装包、`emit-aunix-a2r-app` 安装校验启动器、ARM64 单窗 Wayland 合成器 `compositor`、硬件/ABI 探针 `probe_dev`、统一来宾监督器 `supervise` 以及 22 份 Nix `.so` + `DejaVuSans.ttf` 闭包（逐字节核对 Aunix `root.raw`）。在 PLAN-153/158 的 14 份基线补丁之上，按真实首错增量补齐 10 份 ARM64 图形、输入、事件循环与按需分页补丁（`0015`～`0024`，共 24 份补丁从干净上游 `8de51f4` 完整重放一致）。

正式验收批次 `formal01` 在整机空闲门禁（`gate_rc=0`）下串行完成 **Aunix ARM64 KVM + zCore ARM64 TCG + 连续 3 次 zCore ARM64 KVM 冷启动**（共 5 轮），两端 Counter 客户区帧像素逐字节一致（`0 != 1 != 2`，`Reset == 0 == Reopen`，`frame_closed` 仅余空白背景与光标），全部阶段耗时严格满足 §10 预算；离线批量复算（`0.741 s`）、14 项隔离变异反例（`1.383 s`）与 5 项离线单测（`0.171 s`）全部通过且严格 ≤ 10.000 s。

## 2. 冻结输入与制品清单

- 私有产物根：`P=/home/zpm/autostack/plan-artifacts/plan-159/auto-os`（`0700`）
- 正式冻结清单：`P/formal01-kernel/manifest.json`（SHA-256 `8ff7b6cd211ad1ad19139c2036eb898100e6e219d60891b44af98da93181fbb1`）
- 24 份补丁完整二进制 diff SHA-256：`c6c7da94ea82f25859b8cb13b314430d2ed37510dafaea103d4bcbbf9bb7e3dd`
- UEFI 引导盘 `esp.img` SHA-256：`16f755108e50caf8161ba91d586ea9b4440d17971bb53decd977accc7821dbd2`
- 只读 VirtIO-Blk `rootfs.sfs` SHA-256：`5d6ff8435d1dbf12a952d356ea4e2b1424df9497d04f8a0e134191ba7ac402fb`
- Aunix 只读基盘 `root.raw` SHA-256：`99dcd4f76cb6e667a4fc6d71db20250cf0976cd964dadc0c24c3fc4635669236`（启动前后零改动）
- 静态回归原件 `hello-ac.elf` SHA-256：`83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d`

| 冻结 ELF（AArch64 PIE） | 大小（字节） | SHA-256 | 关键 `NEEDED`（零 X11） |
|---|---:|---|---|
| `autonix-counter` | 44,700,552 | `0c54dbdc95d107f94335a96656198980469d19ab9aef2cfbf2a70701ce23c1fb` | `liblzma.so.5`, `libssl.so.3`, `libcrypto.so.3`, `libgcc_s.so.1`, `libm.so.6`, `libc.so.6`, `ld-linux-aarch64.so.1` |
| `emit-aunix-a2r-app` | 31,723,120 | `f994d07f90b71231e8d08c8572c66692ceb1bbb50a6ad7cd6978117fed6b0db9` | `libc.so.6`, `ld-linux-aarch64.so.1`, `liblzma.so.5`, `libssl.so.3`, `libcrypto.so.3`, `libgcc_s.so.1`, `libm.so.6` |
| `compositor` | 120,040 | `ddb878b0de5f7ca1825a963b55256c7ce36bcb72f92566234bf2e98cc8afbd85` | `libwayland-server.so.0`, `libc.so.6` |
| `probe_dev` | 88,168 | `0032ffd45159452d088e107ecba9c5c9ba52e1798ba7bd3323fa4292ec4f021a` | `libc.so.6` |
| `supervise` | 95,216 | `026f82d83f30c8190de778794a6acbc823dfe9c4020714c34c9cfd329cf4a178` | `libc.so.6` |
| `counter-bad`（单字节篡改） | 44,700,552 | `740976b1d6c03e602315bfcf950f1160019f79b22915ae635480caf5128617c2` | 偏移 `44700551` 翻转 1 bit（`^= 0x01`） |

## 3. 正式验收计时与结果（`formal01`，Batch `5b63f2d92525f35e9e32c011af47b782`）

整机空闲门禁记录于 `P/formal01-gate.log`：12:03:08 与 12:04:16 检测到其他计划占用（`gate_rc=1`），13:07:31 确认整机空闲（`gate_rc=0`）后立即启动正式 5 轮串行验收；批次于 13:09:38 全部结束（批次后期其他计划重新启动编译，`post_gate_rc=1`，已留存快照）。

### 3.1 显式制备与正式验收分项耗时

| 模块 / 命令 | 范围 | 耗时（秒） | 上限 / 口径 | 结果 |
|---|---|---:|---|---|
| `prepare.py payload` (`payload06`) | 构建 release `emit-aunix-a2r-app`（455.095 s）+ `autonix-counter`（321.768 s）+ C 工具 + Nix 闭包 + `payload.ext4` | 780.096 | 显式制备，不计入运行器 | 通过 |
| `prepare.py kernel` (`formal01-kernel`) | 干净重放 24 补丁 + 打包 SFS 与回读 + 构建 `MODE=debug` zCore + ESP 回读 | 55.812 | 显式制备，不计入运行器 | 通过 |
| `formal01/batch/aunix` | Aunix ARM64 KVM（V-03/04/06） | setup `13.335` / QMP `0.378` / guest `12.643` / cleanup `0.000` / total `26.356` | QMP≤10, Guest≤180, Clean≤5 | 通过（QEMU PID `2406448`，两轮 PID `795`/`806`） |
| `formal01/batch/tcg` | zCore ARM64 TCG（V-02/03/05/06） | setup `0.382` / QMP `0.048` / guest `38.032` / cleanup `0.000` / total `38.462` | QMP≤10, Guest≤60, Clean≤5 | 通过（QEMU PID `2407155`，两轮 PID `1424`/`1647`） |
| `formal01/batch/kvm1` | zCore ARM64 KVM 冷启 1（V-02/03/05/06） | setup `0.236` / QMP `0.047` / guest `10.182` / cleanup `0.000` / total `10.466` | QMP≤10, Guest≤30, Clean≤5 | 通过（QEMU PID `2411736`，两轮 PID `1424`/`1642`） |
| `formal01/batch/kvm2` | zCore ARM64 KVM 冷启 2（V-02/03/05/06） | setup `0.235` / QMP `0.047` / guest `9.691` / cleanup `0.000` / total `9.973` | QMP≤10, Guest≤30, Clean≤5 | 通过（QEMU PID `2411990`，两轮 PID `1424`/`1644`） |
| `formal01/batch/kvm3` | zCore ARM64 KVM 冷启 3（V-02/03/05/06） | setup `0.233` / QMP `0.046` / guest `11.151` / cleanup `0.000` / total `11.429` | QMP≤10, Guest≤30, Clean≤5 | 通过（QEMU PID `2412170`，两轮 PID `1424`/`1642`） |
| `check.py --batch` | V-01～V-07 全量离线复算 + 跨平台像素比对 | **0.741** | 离线 ≤ 10.000 s | 通过（5/5） |
| `controls.py --batch` | 14 项隔离变异反例 | **1.383** | 离线 ≤ 10.000 s | 通过（14/14 全部按目标断言拒绝） |
| `unittest tests/test_zcore_arm64_window.py` | 5 项离线单测（含 800×600 `abs_coords` 穷举往返） | **0.171** | 离线 ≤ 10.000 s | 通过（5/5） |

### 3.2 验收对照（AC-01～AC-06）

- **AC-01（V-01）**：24 份补丁从 `8de51f4` 干净重放通过，AArch64 ELF 零 X11 `NEEDED`，22 份 Nix 运行库与字体逐字节匹配 Aunix `root.raw`，EFI 与 SFS 完整回读通过。
- **AC-02（V-02）**：`VirtIoGpu` `/dev/fb0` 写入刷新后经 QMP `screendump` 读回精确 4 象限 RGB（`probe_fb.png`），`VirtIoInput` 经 GIC-400 SPI IRQ 78 将 QMP `input-send-event` 准确送达 `/dev/input/event0`（`x=200 y=150 down=1 up=1`），`memfd`+seals、`epoll`、`eventfd2`、`timerfd`、`socketpair`、`getdents64` `d_type` 探针全部通过。
- **AC-03（V-03）**：两端 `good_verify` 退出 0，`good_dryrun` 退出 0（`spawned=0`），单字节篡改 `counter-bad` 在两端均于创建子进程前非零拒绝（`rc=1 spawns=0 rejected=1`）。
- **AC-04（V-04/V-05）**：Aunix KVM、zCore TCG 与 3 次 zCore KVM 冷启动均完成 `Counter: 0 → 1 → 2 → Reset 0 → 关窗（空白背景）→ 新 PID 重开 0 → 关窗` 与 `compositor` `SIGTERM` 回收（`status=15 rc=143`），Aunix `/proc/<pid>/maps` 实证 `wayland >= 1, x11 == 0`，zCore 与 Aunix 帧像素摘要跨平台完全一致，且全程无 RQHost 进程或 RQ 套接字。
- **AC-05（V-06）**：全部 5 轮均执行原 `hello-ac.elf`，stdout 精确 14 字节 `48656c6c6f2c20776f726c64210a`、stderr 空、退出 0。
- **AC-06（V-07/§10）**：14 项隔离变异反例全部按预期断言拒绝，所有离线命令 ≤ 1.383 s，零隐式编译。

## 4. 实施期发现与留存的失败诊断记录

所有开发与诊断失败目录均保留于 `P/` 未删除：

1. `payload01`～`payload03`：补齐 `NIX_XZ`/`NIX_OPENSSL` 路径与 Nix 绝对符号链接解析。
2. `aunix-inspect01`～`aunix-inspect04`：补齐 Aunix `-append` 的 `os103.round=<token>`、`console=tty1 console=ttyAMA0 vt.global_cursor_default=0`（激活 DRM fbdev CRTC 并隐藏 fbcon 光标）及屏蔽 `greetd`/`os103-password`/`serial-getty@ttyAMA0`，消除 90 s 关机等待与串口 `vhangup`。
3. `probe-kvm01`：定位预构 `aarch64_uefi.efi` 仅映射 1 GiB 线性区，调整 `ZCORE_RAM="1G"` 与 `PHYS_MEMORY_END = +768 MiB`（避开 `0x78560000` UEFI 表）。
4. `probe-kvm02`：定位 `virtio_drivers::VirtIOInput` 对 MMIO 配置区执行 128 字节 `read_volatile` 触发 ARM64 KVM `ESR_EL2.ISV=0` 数据中止，在 `0015` 改为单字节 `ldrb`/`strb` 读写。
5. `probe-kvm03`：定位 PID 1 动态 PIE 未经 `prepare_gnu` 且 `xmas-elf` 对 `SHT_RELR`/`PT_GNU_PROPERTY` panic，由 `0019` 修复。
6. `probe-kvm04`：定位 `memfd` 在 `mmap → write → munmap → pread` 后弱引用丢失 VMO，由 `0020` 在 `File::memfd` 打开周期内固定 VMO 并保持普通文件 F-02 弱引用释放语义。
7. `zcore-kvm01`～`zcore-kvm04`：定位 `STATX` 触发 `unknown_syscall` 杀进程、同步 PL011 逐页错误/逐系统调用日志阻塞、`UserPtr::as_c_str` 缺空指针检查及 `rcore-fs` `BlockCache` $O(N)$ 线性扫描瓶颈；分别以 `0021`（按需分页 `prepare_gnu_inode` + `LOG=warn` + `STATX`/`CLOSE_RANGE` `ENOSYS`）、`0022`（`as_c_str` 空指针校验 + `AT_EMPTY_PATH`）、`0023`（堆分配 $O(1)$ 4 KiB 只读页缓存 `RoPageCache`，其中 `zcore-kvm05` 暴露并修复了栈上 4 KiB 溢出覆写 `SHARED` 锁）及 `payload06`（`--release` 纯 Wayland 构建）逐一解决。
8. `zcore-kvm06`：首次完整渲染并交互第 1 轮 Counter 窗口后，定位 `exit_group`/`kill` 未唤醒阻塞在 `futex`/`epoll_pwait` 的兄弟线程导致 `wait4` 挂起，由 `0024` 修复后 `zcore-kvm07`（11.071 s）一次全通。
9. `zcore-tcg01`：离线 `check.py` 捕获 TCG 慢渲染下鼠标按下高亮帧提前触发截屏竞态，修正 `run.py` 等待顶部 `Counter:` 像素条变化后 `zcore-tcg02`（42.625 s）一次通过。
