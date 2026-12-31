# PLAN-161 独立只读终审记录

<a id="review-01"></a>

## 第一轮独立终审（`review-01` · PASS · 2026-12-31）

- **审查对象**：[PLAN-161](../plans/archive/161-spark-zcore-arm64-wfi-wakeup.md) · 冻结提交 `1c5ca5901083f7f3069f2d6af70206518f34c55f`（分支 `plan-161-dev`）
- **审查子代理**：`PLAN-161 Independent Reviewer`（只读审计，会话 `ce0d7628-bd8e-4169-b7b6-67e83cefad2c`）
- **独立复跑产物目录**：`/home/zpm/autostack/plan-artifacts/plan-161/auto-os/review161-01`（28/28 独立 QEMU PID 与 token）
- **结论**：**`VERDICT: PASS`**（零阻断、零高危、零中危缺陷；全部 AC-01～AC-06 与 `DEBTS.md#zcore-arm64-153` 关闭条件满足）

### 1. 代码与静态二进制审计

- 历史补丁 `0001`–`0028` 零改动；工作树零符号链接、零脏文件。
- `0029-arm64-gicv3-and-cntv.patch`：实现 ARM64 GICv3（`GICD` 64 KiB + CPU0 `GICR` 128 KiB + `ICC_*_EL1`）、`GICD_PIDR2`（`0x0fe8` -> `0xffe8`）自动识别、GICv2 spurious EOI 修复、统一 EL1/EL0 `pending_irq()` 以及 EL1 Virtual Timer（`CNTV_*_EL0`，PPI 27）。
- `0030-arm64-real-wfi-and-telemetry.patch`：撤除 `0007` 的 `baremetal-test` `spin_loop()` 权宜分支，无条件执行 `cortex_a::asm::wfi()`，在 `intr_on()` 后补齐 `isb` 并记录 `OS161_IRQ_SUMMARY`。
- 独立对冻结 `formal02-kernel/readback-wfi/os` 执行 `objdump -d --demangle` 确证：`executor::arch::wait_for_interrupt` 含真实 `0xffff0000402b37fc: d503207f wfi` 指令且 `yield` 计数为 `0`；`executor::arch::intr_on` 确含 `msr daifclr, #0x2` + `isb`。
- 零隐式编译、零 QMP `info registers` / HMP 外部刺激（`run_wfi_boot` 在 `cont` 后立即关闭 QMP 套接字，`check.py` 显式拒绝 `human-monitor-command`、`stop`、`system_wakeup`、`inject-nmi`）。

### 2. 独立复跑与离线复算结果

- **冻结 `formal03` 及历史基线离线复算**（每条均 ≤ `10.000 s`）：
  - `experiments/zcore/arm64/wfi/check.py`（`formal03`）：PASS（`1.618 s`）
  - `experiments/zcore/arm64/wfi/controls.py`（`formal03`）：12/12 拦截（`2.435 s`）
  - `tests/test_zcore_arm64_wfi.py`：9/9 OK（`0.104 s`）
  - `tests/test_zcore_arm64_rq.py`：7/7 OK（`0.001 s`）
  - 历史 PLAN-160 `experiments/zcore/arm64/rq/check.py`（`P160/formal02/suite`）：OK `boots=23`（`0.900 s`）
- **全新独立 28 冷启全量复跑 `review161-01`**（总耗时 `128.254 s`，20 核 Spark loadavg `7.33 -> 8.42`）：
  - `check.py`（`review161-01`）：PASS（`1.621 s`）
  - `controls.py`（`review161-01`）：12/12 拦截（`2.519 s`）
  - **WFI 5 冷启矩阵（同份 ELF `ac0d075f...`）**：
    - `gic3-kvm-1`：`1.858 s`，空闲 CPU 占空比 **`1.96%`**（`timer_irqs=957`, `wfi_calls=952`）
    - `gic3-kvm-2`：`1.940 s`，空闲 CPU 占空比 **`4.90%`**（`timer_irqs=962`, `wfi_calls=957`）
    - `gic3-kvm-3`：`1.944 s`，空闲 CPU 占空比 **`2.93%`**（`timer_irqs=952`, `wfi_calls=945`）
    - `gic3-tcg`：`3.382 s`，空闲 CPU 占空比 **`17.14%`**（`timer_irqs=1001`, `wfi_calls=926`）
    - `gic2-tcg`：`3.398 s`，空闲 CPU 占空比 **`24.79%`**（`timer_irqs=925`, `wfi_calls=852`）
  - **PLAN-160 23 冷启 Counter RQ 回归（`review161-01/rq`，`115.726 s`）**：
    - Aunix KVM：guest `17.968 s` / total `30.510 s`，自动 RQHost 监听 `248 ms`、`50 ms`
    - zCore TCG：`rq` `26.421 s`（监听 `946 ms`、`925 ms`）、`explicit` `16.825 s`
    - KVM Round 1（9 例 / 10 冷启）：**`1.121～4.515 s`**（全部 ≤ 10.000 s），自动 RQHost 监听 **`83 ms`、`66 ms`**（≤ 5000 ms）
    - KVM Round 2（9 例 / 10 冷启）：**`1.047～4.854 s`**（全部 ≤ 10.000 s），自动 RQHost 监听 **`90 ms`、`102 ms`**（≤ 5000 ms）
    - 跨平台像素（Aunix == TCG == KVM R1 == KVM R2）逐像素一致，22/22 zCore RQ 冷启均实证 `OS161_GIC driver=gicv3` 且 `wfi_calls > 0`。

### 3. 非阻断观察

- `[Low]` `wfi/check.py` 当前已按单次冷启校验 `peer[0] == pid` 并在 `rq/` 校验 23 个唯一 PID/token，可按需在后续增强 5 次 WFI 冷启跨例 PID/token 唯一性与 `query-name` 核对（本轮已在 `formal03` 与 `review161-01` 人工复核全部 28/28 唯一）。
