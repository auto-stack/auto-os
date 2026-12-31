# PLAN-161 执行报告：Spark ARM64 zCore WFI 空闲唤醒修复与 GICv3 适配

- **对应计划**：[PLAN-161](../plans/archive/161-spark-zcore-arm64-wfi-wakeup.md)（轨道 1a-1 · 关闭 [DEBTS.md#zcore-arm64-153](../plans/DEBTS.md#zcore-arm64-153)） · [独立终审](../reviews/plan-161.md#review-01)
- **实施分支**：`plan-161-dev`（隔离工作树 `/home/zpm/autostack/.wt/os-161/auto-os`，基线 `5e91335`）
- **私有产物根**：`P161=/home/zpm/autostack/plan-artifacts/plan-161/auto-os`（`0700`）
- **执行日期**：2026-12-31

---

## 1. 根因实证诊断矩阵（T-01 / T-02）

全部诊断目录保留于 `P161/diag-*` 未删除：

| 诊断批次 | 内核状态 | QEMU 机型 / 加速器 | 20×50 ms 空闲唤醒结果 | 宿主机空闲 CPU 占空比 | 关键证据 |
|---|---|---|---|---:|---|
| `diag-spin01`（基线） | 28 补丁（保留 `0007` `spin_loop`） | `gic-version=2,kernel-irqchip=off` KVM | 通过（1044.590 ms） | **83.1%**（0.870 s / 1.047 s） | 证实 `spin_loop()` 空闲期持续满载烧 CPU |
| `diag-spin01`（基线） | 28 补丁（保留 `0007` `spin_loop`） | `gic-version=2` TCG | 通过（1032.524 ms） | **101.8%**（1.060 s / 1.041 s） | TCG 下同样满载空转 |
| `diag-wfi01`（改前复现） | 仅撤除 `0007` 恢复真 `wfi`，保留 `CNTP` IRQ 30 | `gic-version=2,kernel-irqchip=off` KVM | **超时卡死**（6.064 s，0 轮完成） | — | `-trace enable=gic_*` 止于 EOI `0x1e`，之后 QEMU 再未收到 timer 唤醒退出 |
| `diag-wfi01`（改前复现） | 同上 | `gic-version=2` TCG | 通过（1070.979 ms） | 35.3%（含 8868 行 trace 开销） | TCG 软件 GIC 下真 `wfi` 正常唤醒 |
| `diag-wfi02`（隔离 `CNTV`） | 真 `wfi` + `CNTV`（IRQ 27）+ `ISB` + 修正 spurious EOI | `gic-version=2,kernel-irqchip=off` KVM | **仍超时卡死**（6.032 s，0 轮完成） | — | `-trace` 止于 EOI `0x1b`；排除 `CNTP` vs `CNTV` 差异，确证根因在 `!irqchip_in_kernel` |
| `diag-wfi02`（隔离 `CNTV`） | 同上 | `gic-version=2` TCG | 通过（1095.342 ms） | 38.2%（含 8909 行 trace 开销） | TCG 下 `CNTV` IRQ 27 正常 |
| 独立固件对照（`diag-spin01` 无 `splash-time=0`） | 仅运行 Tianocore `QEMU_EFI.fd`（`-boot menu=off,strict=on`，零 zCore 代码） | `gic-version=2,kernel-irqchip=off` KVM vs `gic-version=3` KVM | GICv2 `kernel-irqchip=off` **卡死在 101 B**；GICv3 `kernel-irqchip=on` **正常唤醒进入内核** | — | 独立第三方固件复证：`kernel-irqchip=off` 自身无法从 KVM `kvm_vcpu_halt()` 唤醒定时器 `WFI` |
| `diag-wfi04`（首轮全通） | 30 补丁（`gic_v3.rs` 自动探测 + `CNTV` + 真 `wfi`） | 3× `gic3-kvm` + `gic3-tcg` + `gic2-tcg` | **5/5 全通** | **2.8%–3.9%**（KVM） | `objdump` 确证 `executor::arch::wait_for_interrupt` 含 `d503207f wfi` |

**根因结论**：Spark 宿主 Linux 6.11 KVM + QEMU 8.2.2 在 `-machine virt,gic-version=2,kernel-irqchip=off`（用户态 GICv2，`!irqchip_in_kernel`）下没有内核态 VGIC，来宾进入 `WFI` 后停在 `kvm_vcpu_halt()`，定时器到期不会自动向用户态 QEMU 触发退出与 `KVM_IRQ_LINE` 注入（因此 PLAN-153 的 `irq02` 需靠 QMP `info registers` 强制踢出 KVM 才继续）。Spark 硬件原生支持内核态 KVM GICv3（`query-gic-capabilities`: `version=3, kernel=true`）；补齐 GICv3 驱动（`0029`）并撤除 `0007` 轮询权宜恢复真实 `wfi`（`0030`）后，KVM VGICv3 直接在内核态投递 `CNTV` PPI 27 与所有设备 SPI（PL011 UART 33、VirtIO-MMIO 48..79），彻底消除空闲忙等。

---

## 2. 冻结制品与静态反汇编核验（`P161/formal02-kernel`）

- 显式构建命令：`python3 experiments/zcore/arm64/wfi/prepare.py --dest $P161/formal02-kernel`（耗时 **15.253 s**；首次 `formal01-kernel` 因 `aarch64_uefi.efi` 摘要字面量漏写一位 `3` 在输入门控即被拦截，原目录保留未删）。
- 30 补丁干净重放（`git apply --cached --whitespace=error`）：
  - 前 28 份历史基线（`0001`–`0028`，零改动）SHA-256：`7c56d7ba9943290e47d00904b6ede48852b84a201a704505e655cc4c3fccfd22`
  - 全部 30 份（`0001`–`0030`）SHA-256：`12d80ae1ed85ed7d2657857b4e1c2dade2b7d7799d7939350d382631a5731962`
- 冻结内核 ELF（`esp-wfi.img` 与 `esp-rq.img` 共享同一份 `os`）SHA-256：`ac0d075f834f70de2508d8f7ca8f10a4a8e66d1f36ee50c96cafecf850498d91`
- 清单 `formal02-kernel/manifest.json` SHA-256：`f5fecee11f4c7342e228f956e97b76c4c7fda9bccb8d8eb013a3dd9565bbfc0b`
- 静态反汇编核验（`wait_for_interrupt.disasm` SHA-256 `f3cc11ae5884997b4b1eab2c57d69a981dcda252af216f40f0aff804b8a34e84`）：
  - 符号 `executor::arch::wait_for_interrupt` 确含真实指令 `0xffff0000402b37fc: d503207f wfi`，`yield` / `spin_loop` 指令数为 `0`。

---

## 3. 正式全量验收结果（`P161/formal03`，共 28 次冷启动）

- 宿主机门控快照（20 核 Spark）：开始 `2026-12-31T18:19:56+0800` `loadavg=[8.38, 9.64, 9.94]`；结束 `2026-12-31T18:22:07+0800` `loadavg=[8.60, 9.37, 9.80]`（此前 `formal01`、`formal02` 因包装脚本 `run160.boot` 参数顺序及 `sys.modules["check"]` 同名模块冲突早退，原目录均保留未删）。
- 全量 28 次冷启动总耗时：**131.049 s**，全部正常关机，零 `info registers` 或外部刺激。

### 3.1 WFI 重复空闲定时唤醒矩阵（5 次冷启，同一份内核二进制）

| 冷启例 | 加速器 / GIC | 自动探测驱动 | 总耗时（限额） | 20×50 ms 空闲时长 | 宿主机 QEMU CPU | 空闲 CPU 占空比（≤ 35%） | `timer_irqs` | `wfi_calls` |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `gic3-kvm-1` | KVM / GICv3（`kernel-irqchip=on`） | `gicv3` | **1.831 s**（≤ 10.0 s） | 1.0198 s（来宾 1019.049 ms） | 0.040 s | **3.92%** | 954 | 948 |
| `gic3-kvm-2` | KVM / GICv3（`kernel-irqchip=on`） | `gicv3` | **1.878 s**（≤ 10.0 s） | 1.0199 s（来宾 1019.018 ms） | 0.050 s | **4.90%** | 961 | 957 |
| `gic3-kvm-3` | KVM / GICv3（`kernel-irqchip=on`） | `gicv3` | **1.929 s**（≤ 10.0 s） | 1.0226 s（来宾 1021.807 ms） | 0.030 s | **2.93%** | 978 | 972 |
| `gic3-tcg` | TCG / GICv3 | `gicv3` | **3.423 s**（≤ 60.0 s） | 1.0394 s（来宾 1037.231 ms） | 0.160 s | **15.39%** | 995 | 928 |
| `gic2-tcg` | TCG / GICv2 | `gicv2` | **3.418 s**（≤ 60.0 s） | 1.0452 s（来宾 1042.758 ms） | 0.270 s | **25.83%** | 895 | 828 |

对比 `diag-spin01` 轮询基线（KVM **83.1%** / TCG **101.8%**），真实 `WFI` + 内核态 KVM GICv3 将空闲 CPU 占空比降低了 **17～28 倍**。

### 3.2 PLAN-160 完整 23 冷启 Counter RQ 窗回归（同份真 WFI GICv3 内核）

| 阶段 / 用例 | 耗时 | 门禁 | 备注 |
|---|---:|---|---|
| Aunix ARM64 KVM 对照 | guest `18.778 s` / total `31.851 s` | ≤ 180 s | 自动 RQHost 监听 `225 ms`、`50 ms` |
| zCore TCG `rq` | total `30.571 s` | ≤ 60 s | 自动 RQHost 监听 `1510 ms`、`948 ms`，像素与 Aunix 一致 |
| zCore TCG `explicit` | total `16.896 s` | ≤ 60 s | `F8 -> SIGTERM -> HostLost`，像素与 Aunix 一致 |
| KVM Round 1（9 例 / 10 冷启） | `1.032`～`4.536 s`（`native 1.032`, `ipc 2.093`, `verify-ind 1.597`, `verify-rq 1.672`, `bad-ind 1.404`, `bad-rq 1.525`, `ind 3.937`, `rq 4.536`, `exp 2.465`） | 每例 ≤ 10.000 s | 自动 RQHost 监听 **`83 ms`、`67 ms`**（≤ 5000 ms）；含 PLAN-153 静态 `hello-ac.elf` 回归 |
| KVM Round 2（9 例 / 10 冷启） | `1.008`～`4.415 s`（`native 1.008`, `ipc 2.076`, `verify-ind 1.453`, `verify-rq 1.366`, `bad-ind 1.330`, `bad-rq 1.340`, `ind 3.627`, `rq 4.415`, `exp 2.367`） | 每例 ≤ 10.000 s | 自动 RQHost 监听 **`83 ms`、`69 ms`**（≤ 5000 ms）；跨平台像素逐像素一致；22/22 zCore 冷启均实证 `OS161_GIC driver=gicv3` 与 `wfi_calls > 0` |

### 3.3 离线复算、12 项隔离变异反例与单测（全部严格 ≤ 10.000 s）

| 命令 | 结果 | 耗时 |
|---|---|---:|
| `experiments/zcore/arm64/wfi/check.py --manifest formal02-kernel/manifest.json --suite formal03` | PASS（含 30 补丁、`wfi` 反汇编、5 次 WFI + 23 次 RQ 全量核验） | **1.673 s** |
| `experiments/zcore/arm64/wfi/controls.py --manifest formal02-kernel/manifest.json --suite formal03` | **12/12 变异反例全部拦截**（删 `wfi`、83% 占空比、注入 `info registers`、清零 `wfi_calls`/`timer_irqs`、缺第 20 轮、伪造短时长、错报 GIC 驱动、超 10 s、假 KVM、RQ 超 10 s、回退 `kernel-irqchip=off`） | **2.418 s** |
| `python3 -m unittest -v tests/test_zcore_arm64_wfi.py` | **9/9 OK** | **0.114 s** |
| `python3 -m unittest -v tests/test_zcore_arm64_rq.py` | **7/7 OK** | **0.001 s** |
| 历史回归 `experiments/zcore/arm64/rq/check.py`（`P160/formal02/suite`） | **OK suite boots=23**（0001–0028 零受影响） | **0.989 s** |

---

## 4. 下一步

全部 T-01～T-07 已实施并通过，提交至 `plan-161-dev` 进入 **T-08 独立只读终审**。终审 PASS 后合入 `main`、正式关闭 [DEBTS.md#zcore-arm64-153](../plans/DEBTS.md#zcore-arm64-153)、归档 `PLAN-161` 并清理 `.wt/os-161`。
