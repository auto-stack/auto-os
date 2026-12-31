# PLAN-163 执行报告：Spark ARM64 StarryOS 复验（轨道 1b · K-01 → K-03 对标）

- **计划编号**：`PLAN-163`（路线图 `K-05`，设计 06 轨道 1b）
- **隔离工作树**：`/home/zpm/autostack/.wt/os-163/auto-os`（分支 `plan-163-dev`）
- **私有产物根**：`P163=/home/zpm/autostack/plan-artifacts/plan-163/auto-os`（权限 `0700`）
- **执行日期**：2026-12-31
- **结论**：**全部 10 次冷启动验收、离线复算、18 项隔离变异反例及 6 项离线单测一次性通过，零上游内核补丁。**

## 1. 冻结构建产物（`formal07-kernel`）

- 显式构建命令：`python3 experiments/starryos/arm64/prepare.py --out $P163/formal07-kernel`（耗时 `1.102 s`，热缓存增量构建；工具链隔离于 `$P163/rustup` 与 `$P163/cargo`）
- 上游基线：`rcore-os/tgoskits` 精确锁定提交 `79fe50912188a2067acfe85d2a0b1c706cb39c96`（与 x86_64 `PLAN-125` 同源，**0 份上游内核补丁**，`git status` 与 `git diff` 均为空）
- Rust 工具链：`nightly-2026-11-13`（`rustc 1.102.0-nightly (8eb778d04 2026-11-12)`，`aarch64-unknown-none-softfloat`）
- 启用特性：`ax-runtime/rtc,ax-runtime/display,ax-driver/serial,ax-driver/nvme,ax-driver/virtio-gpu,ax-driver/virtio-input`（`BareKernelLinkMode::Pie`）
- 清单摘要：`manifest.json` SHA-256 = `0547e5241fc3ebaffa81b18f2c79a3ad6e3ee3c7b53903ce10449ea97a8883a1`

| 冻结产物 | 字节数 | SHA-256 |
|---|---:|---|
| `starryos.elf` | `13,728,736` | `96889fd34e16bef185e2cdbc2433f4705a85d737ae5c06e53e87e4d034a96d91` |
| `starryos.bin`（含 ARM64 `ARMd` 魔数） | `10,645,504` | `61e4114a5dcbb9d816b170ee2b174ef3db88e467bd5dae36a74a63354092d8e9` |
| `rootfs-init.img`（512 MiB Alpine 3.23.8 + AutoOS ext4，`e2fsck -fn` 洁净） | `536,870,912` | `38ef1242b24ee066ee5fa27d53d05ce04b67092daf8368bf11d6c4f650cf2450` |
| `session163`（静态 AArch64 监管器） | `781,552` | `d171c272b31455317536d611dd5cff72c7a9f4d64937ec3e14e841475fd1292f` |
| 复用 `hello-ac.elf`（PLAN-153） | `2,464` | `83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d`（与 `HELLO_SHA` 逐字节一致） |
| 复用 `autonix-counter` / `counter-bad` / `ui-desktop` / `auto-ui-tool` / `adopt` / `wfi_probe` / `compositor_multi` / `notes_pad` | 冻结 | 全部逐字节核对匹配 `P162/formal06-kernel/manifest.json` |

## 2. 宿主机门控与正式 10 次冷启动验收（`formal06`）

- 批次 ID：`os163_05b7dea70749`，总耗时 **`87.197 s`**
- 宿主机启动前快照：`load average: 2.57, 2.78, 3.49`，可用内存 `60 GiB`；`/dev/kvm` 权限未改动（`crw-rw----+ 1 root kvm`）
- 加速器配置：
  - **StarryOS ARM64 KVM**：`-machine virt,gic-version=3,its=off -accel kvm -cpu host -smp 2`（严格禁止 `-icount`，QMP `query-kvm` 实证 `present=true, enabled=true`）；
  - **StarryOS ARM64 TCG**：`-machine virt,gic-version=3,its=off -accel tcg -cpu cortex-a72 -smp 1 -icount shift=auto,sleep=on`（QMP `query-kvm` 实证 `enabled=false`）；
  - **Aunix ARM64 KVM**：复用冻结 `P162/formal06-kernel` Aunix 载荷作为本批次现场像素基线。

| # | 冷启动标签 | 模式 | 独立 PID | 握手 (s) | 来宾 (s) | 清理 (s) | 总耗时 (s) | 关键观测与磁盘摘要链 |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 1 | `aunix` | `aunix` (KVM) | `852285` | `0.171` | `15.072` | `0.066` | `21.396` | 现场像素基线；auto-RQHost `195 ms`；`root.raw` 零修改 |
| 2 | `tcg_boot1` | `tcg` | `854190` | `0.042` | `21.303` | `0.002` | `21.632` | auto-RQHost `704 ms`，`adopt` `bad_desc=0`；NVMe `38ef1242b24e → 38a9fe12a28b` |
| 3 | `tcg_boot2` | `tcg` | `856077` | `0.043` | `8.374` | `0.002` | `8.709` | 同盘冷重启 `38a9fe12a28b → 35c9ef095273`；`rev=3` 读回与 Aunix 像素逐位一致 |
| 4 | `kvm_k01` | `kvm` | `856829` | `0.053` | `2.033` | `0.003` | `2.388` | `hello-ac.elf` 14 B `rc=0`；`ipc`/`rights` 通过；4× 包预检正反例通过；`wfi_probe` `1008.659 ms`（单步 `50.132–50.731 ms`） |
| 5 | `kvm_ind` | `kvm` | `857115` | `0.045` | `2.073` | `0.003` | `2.421` | Counter 独立窗 2 轮：`0→1→2→Reset 0→关窗→重开 0`，像素与 Aunix 逐位一致 |
| 6 | `kvm_exp` | `kvm` | `857688` | `0.051` | `1.120` | `0.002` | `1.461` | 显式 `rqhost` + QMP `f8` → `SIGTERM` → `ClientExit::HostLost` + 清屏（零自动拉起、零回退） |
| 7 | `kvm_r1_boot1` | `kvm` | `858214` | `0.051` | `7.078` | `0.002` | `7.419` | Round 1 Boot 1：auto-RQHost `131 ms`，双窗并发+焦点切换+`adopt` `bad_desc=0`，NVMe `38ef1242b24e → 3b1a3892c17c` |
| 8 | `kvm_r1_boot2` | `kvm` | `859466` | `0.052` | `0.954` | `0.003` | `1.308` | Round 1 Boot 2：新 QEMU 挂同盘 `3b1a3892c17c → 3c34ec979576`，`ftruncate`/`unlink` + `rev=3` 像素逐位一致 |
| 9 | `kvm_r2_boot1` | `kvm` | `859747` | `0.041` | `7.081` | `0.002` | `7.429` | Round 2 Boot 1：全新盘+新 `persist_nonce`，auto-RQHost `106 ms`，NVMe `38ef1242b24e → d9b466f4a124` |
| 10 | `kvm_r2_boot2` | `kvm` | `861352` | `0.052` | `0.966` | `0.002` | `1.324` | Round 2 Boot 2：新 QEMU 挂同盘 `d9b466f4a124 → c5663eb4a709`，`rev=3` 与独立 Counter 像素均与 Aunix 逐位一致 |

## 3. 离线复算、18 项变异反例与单测（全部严格 ≤ 10.000 s）

| 验收命令 | 结果 | 实测耗时 | 预算上限 |
|---|---|---:|---:|
| `python3 experiments/starryos/arm64/check.py --manifest ... --run ...` | **PASS**（10 独立 PID/token，全部像素与磁盘链核验通过） | `0.603 s`（墙钟 `0.66 s`） | `≤ 10.000 s` |
| `python3 experiments/starryos/arm64/controls.py --manifest ... --run ...` | **18/18 精确拦截**（清单/原生/包校验/IPC/假内核/独立窗/显式断连/超时/后代泄漏/盘未变/链断裂/错 nonce/像素错/假 KVM/KVM `-icount`） | `2.307 s`（墙钟 `2.38 s`） | `≤ 10.000 s` |
| `python3 -m unittest -v tests/test_starryos_arm64.py` | **6/6 PASS**（零编译） | `0.05 s` | `≤ 10.000 s` |

## 4. 关键技术发现与诊断留痕

1. **Spark KVM GICv3 ITS 兼容边界**：Spark 宿主机 KVM 默认 `its=on` 时，NVMe MSI-X 初始化触发 `KVM_SET_DEVICE_ATTR failed: Group 4 attr 0x1: Bad address`；改为 `-machine virt,gic-version=3,its=off` 后，NVMe 走 GICv3 SPI INTx 路径在原生 ARM64 KVM 下稳定冷启动（裸启至正常关机仅 `0.215 s`，零内核补丁）。
2. **诊断与早期失败目录完整留存**（严禁删除）：
   - `diag-boot01` ~ `diag-boot07`：早期 QEMU 参数与 KVM GICv3 ITS 定位；
   - `diag-k01-probe` / `diag-k01-k03` / `diag-k03-interactive`：首轮 K-01/K-02/K-03 能力探索；
   - `formal01-kernel` ~ `formal06-kernel`：依次定位 `BareKernelLinkMode::Pie` `-Tlinker.x`、`--bin starryos`、`GCC -Werror=unused-result`、`P162` 清单键名、`umask 0022` 权限与合成器退场刷新窗口；
   - `formal01` ~ `formal05`：依次定位 Aunix `os153` 32 位十六进制 `token`、`cleanup` 计时排除 2.5 GiB 宿主机 `root.raw` 哈希、以及 `virtio-gpu` 异步刷屏的 `strip_bytes` 判变与 `screendump_blank` 稳定轮询。

## 5. 验收标准逐条对照

- **AC-01**：锁定 `tgoskits@79fe5091`（0 补丁）与 `formal07-kernel` 清单，零隐式编译；每次 StarryOS 启动均验证 `EARLY_UART_SELECTED`、`arch = aarch64` 与 `OS163_UNAME nodename=starry machine=aarch64`。**通过。**
- **AC-02**：`hello-ac.elf` 14 B `Hello, world!\n` 退出 `0`；4 项包预检正反例与 UID 1000 `ipc` / `rights` / `/` 拒写全部通过。**通过。**
- **AC-03**：逐字节复用冻结纯 Wayland AArch64 `autonix-counter`、`ui-desktop`、`auto-ui-tool`，实证独立窗 2 轮、自动 RQHost（KVM `106–131 ms`、TCG `704 ms`、`adopt bad_desc=0`）与显式 `SIGTERM` `HostLost` 无回退。**通过。**
- **AC-04**：连续两轮 KVM（`kvm_r1`、`kvm_r2`）+ 1 轮 TCG 完成双窗并发与跨全新 QEMU 冷重启 NVMe ext4 持久化闭环，磁盘摘要链闭合且重启像素与现场 Aunix ARM64 KVM 基线逐位一致。**通过。**
- **AC-05**：`check.py`（`0.66 s`）、18 项 `controls.py`（`2.38 s`）与 `test_starryos_arm64.py`（`0.05 s`）全部通过且远低于 `10.000 s`。**通过。**
- **AC-06**：已通过独立只读终审 [PLAN-163 复审](../reviews/plan-163.md#review-01)（`review163-01` 10/10 冷启 `81.545 s`、`check.py` `0.685 s`、18/18 反例 `2.382 s`、`VERDICT: PASS`），合入归档、更新设计 06 / 路线图 / `DEBTS.md`、清理 `.wt/os-163` 并推送 `origin/main`。**通过。**
