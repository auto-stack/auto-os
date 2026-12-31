# Spark ARM64 zCore WFI 空闲唤醒修复与 GICv3 适配（PLAN-161）

本目录交付 [PLAN-161](../../../../docs/plans/archive/161-spark-zcore-arm64-wfi-wakeup.md) 的增量内核补丁（`0029`–`0030`）、来宾重复空闲定时唤醒探针 `wfi_probe.c`、显式构建脚本、无隐式编译运行器、离线复算器与 12 项隔离变异反例。

## 根因定位结论

在 Spark Linux 6.11 KVM + QEMU 8.2.2 上通过三组独立对照确证：

1. **原 `0007` 轮询基线（`diag-spin01`）**：`spin_loop()` 下 20×50 ms 空闲睡眠窗口宿主机 QEMU CPU 占空比高达 **83.1%**（KVM）与 **101.8%**（TCG）。
2. **用户态 GICv2 路径（`gic-version=2,kernel-irqchip=off`）**：撤除 `0007` 恢复真 `wfi` 后，无论使用 `CNTP`（IRQ 30，`diag-wfi01`）还是切换为 `CNTV`（IRQ 27）+ `ISB` + 修正 spurious EOI（`diag-wfi02`），KVM vCPU 均在首次 `WFI` 处永久停滞；甚至独立的 Tianocore EDK2 固件（`QEMU_EFI.fd` `-boot menu=off,strict=on`）在该用户态 GICv2 模式下也卡在 101 字节 BDS 倒计时 `WFI`。根因归属 Linux KVM `!irqchip_in_kernel` 无内核态 VGIC，无法在 `kvm_vcpu_halt()` 中直接向 vCPU 注入定时器中断，只能靠外部退出（如 QMP `info registers`）间接同步 `device_irq_level`。
3. **Spark 原生内核态 KVM GICv3 路径（`gic-version=3`，默认 `kernel-irqchip=on`）**：`query-gic-capabilities` 实证 Spark 硬件支持内核态 GICv3（`version=3, kernel=true`）。补齐 `drivers/src/irq/gic_v3.rs`（基于 `GICD_PIDR2` 自动探测 GICv2/GICv3）并撤除 `0007` 恢复真实 `cortex_a::asm::wfi()` 后，同一份内核二进制在 3 轮 KVM GICv3 冷启中 20×50 ms 空闲唤醒全过，宿主机空闲 CPU 占空比骤降至 **2.9%–4.9%**，在 GICv3 TCG（**15.4%**）与自动回退 GICv2 TCG（**25.8%**）同样全部通过。

## 复现命令（严格零隐式编译）

```bash
export P161=/home/zpm/autostack/plan-artifacts/plan-161/auto-os

# 1. 显式构建：编译 wfi_probe，干净重放 0001-0030 补丁构建内核并反汇编核验真实 wfi 指令
python3 experiments/zcore/arm64/wfi/prepare.py --dest "$P161/formal02-kernel"

# 2. 正式全量套件（5 次 WFI 冷启 + 23 次 PLAN-160 Counter RQ 窗回归，共 28 次冷启）
python3 experiments/zcore/arm64/wfi/run.py \
  --manifest "$P161/formal02-kernel/manifest.json" \
  --out "$P161/formal03"

# 3. 离线复算（<= 10.000 s）
python3 experiments/zcore/arm64/wfi/check.py \
  --manifest "$P161/formal02-kernel/manifest.json" \
  --suite "$P161/formal03"

# 4. 12 项隔离变异反例（<= 10.000 s）
python3 experiments/zcore/arm64/wfi/controls.py \
  --manifest "$P161/formal02-kernel/manifest.json" \
  --suite "$P161/formal03"

# 5. 离线单测（<= 10.000 s）
python3 -m unittest -v tests/test_zcore_arm64_wfi.py
```

## 相关文档

- 补丁说明：[patches/README.md](patches/README.md)
- 执行报告：[docs/reports/plan-161.md](../../../../docs/reports/plan-161.md)
- 技术债台账：[docs/plans/DEBTS.md#zcore-arm64-153](../../../../docs/plans/DEBTS.md#zcore-arm64-153)
