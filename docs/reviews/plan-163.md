# PLAN-163 独立只读终审记录

<a id="review-01"></a>

## 第一轮独立终审（`review-01` · PASS · 2026-12-31）

- **审查对象**：[PLAN-163](../plans/archive/163-spark-starryos-arm64-replay.md) · 冻结提交 `3afefc5e995c602f8a90f3e41017ee6ac38c2182`（分支 `plan-163-dev`，合入 `e1546c6`）
- **审查子代理**：`PLAN-163 Independent Reviewer`（只读审计，会话 `655eb6e7-461f-4053-9d1e-318869427015`）
- **独立复跑产物目录**：`/home/zpm/autostack/plan-artifacts/plan-163/auto-os/review163-01`（10/10 独立 QEMU PID 与 token）
- **结论**：**`VERDICT: PASS`**（零阻断、零高危、零中危缺陷；全部 AC-01～AC-06 满足）

### 1. 代码、上游基线与只读边界审计

- 工作树 `/home/zpm/autostack/.wt/os-163/auto-os` 复审前后 `git status --porcelain --untracked-files=all` 均为空、零符号链接；变更仅限 PLAN-163 所属 10 个文件，历史计划与补丁 `0001`–`0031` 零改动；`/dev/kvm` 权限未修改。
- 上游 `$P163/tgoskits` 精确锁定提交 `79fe50912188a2067acfe85d2a0b1c706cb39c96`（`patch_count = 0`，`git status` 与 `git diff` 均为空）；全部 9 次 StarryOS 来宾均实证 `EARLY_UART_SELECTED phys=0x9000000 kind=Pl011`、`arch = aarch64`、`target = aarch64-unknown-none-softfloat` 与 `OS163_UNAME sysname=Linux nodename=starry release=10.0.0 machine=aarch64`。
- 只读 `debugfs` 直接从 `formal07-kernel/rootfs-init.img` 提取全部 11 份二进制核对：10 份冻结 ARM64 ELF（`hello-ac.elf`、`adopt`、`ipc_probe`、`wfi_probe`、`ui-desktop`、`auto-ui-tool`、`compositor_multi`、`notes_pad`、`autonix-counter`、`counter-bad`）与 `P162/formal06-kernel/sfs-root`、`P160/payload10/sfs-root` 及 `manifest.json` 逐字节一致。
- 全部编译与 ext4 打包严格隔离于 `prepare.py`；`run.py` / `check.py` / `controls.py` / 单测零隐式编译；`check_qmp` 与 `check_boot_base` 严格核验 `query-kvm`、禁用 `human-monitor-command`/`stop`/`system_wakeup`/`inject-nmi`、禁止 KVM 出现 `-icount` 或 `kernel-irqchip=off`。

### 2. 作者批次复算与独立全量复跑（`review163-01`，10 次冷启动）

- **作者 `formal06` 独立离线复算**：
  - `check.py`：PASS（内部 `0.603 s`，墙钟 `0.667033 s` ≤ `10.000 s`）
  - `controls.py`：18/18 精确拦截（内部 `2.309 s`，墙钟 `2.387645 s` ≤ `10.000 s`）
  - `tests/test_starryos_arm64.py`：6/6 OK（墙钟 `0.053558 s` ≤ `10.000 s`）
- **独立全新目录 `review163-01`（批次 `os163_d8abfbd72d56`，10 次冷启动总耗时 `81.545 s` / 墙钟 `81.628759 s`）**：
  - `aunix`（Aunix KVM）：`21.495 s`（auto-RQHost `189 ms`，`adopt bad_desc=0`，`root.raw` 零变更）
  - `tcg_boot1` / `tcg_boot2`（StarryOS TCG `icount`）：`18.730 s`（RQHost `757 ms`）/ `6.003 s`，NVMe 链 `38ef1242b24e → b724738a368b → be6c01c0e9ef`
  - `kvm_k01`（StarryOS KVM）：`2.172 s`（`hello-ac.elf` 14 B `rc=0`，`ipc`/`rights`，4× 包预检，`wfi_probe` `1012.101 ms`，单步 `50.101–53.480 ms`）
  - `kvm_ind`（StarryOS KVM）：`2.309 s`（独立窗 2 轮 `0→1→2→Reset 0→关窗→重开 0`，与 Aunix 像素逐位一致）
  - `kvm_exp`（StarryOS KVM）：`1.555 s`（显式 `rqhost` + QMP `f8` → `SIGTERM` → `HostLost` + 清屏，零自动拉起）
  - `kvm_r1_boot1` / `kvm_r1_boot2`（StarryOS KVM Round 1）：`7.336 s`（RQHost **`100 ms`**、`adopt bad_desc=0`）/ `1.300 s`，NVMe 链 `38ef1242b24e → 49cf73760e97 → e47ae7294e7c`
  - `kvm_r2_boot1` / `kvm_r2_boot2`（StarryOS KVM Round 2）：`7.457 s`（RQHost **`109 ms`**、`adopt bad_desc=0`）/ `1.324 s`，NVMe 链 `38ef1242b24e → 8b06aa048c68 → 267dc5dc0669`
  - 全部 TCG 与两轮 KVM 的 Boot 1/Boot 2 `notes_pad` `rev=3` 及独立 Counter `0` 截图均与现场 Aunix KVM 像素逐位一致。
- **`review163-01` 离线核验、反例、单测与历史非回归（每条均 ≤ `10.000 s`）**：
  - `check.py`（`review163-01`）：PASS（内部 `0.605 s`，墙钟 `0.685044 s`）
  - `controls.py`（`review163-01`）：18/18 精确拦截（内部 `2.317 s`，墙钟 `2.381633 s`）
  - `tests/test_starryos_arm64.py`：6/6 OK（墙钟 `0.054649 s`）
  - 历史非回归：PLAN-162 `session/check.py`（`1.463720 s` PASS）、PLAN-161 `wfi/check.py`（`2.576434 s` PASS）、PLAN-160 `rq/check.py`（`0.982819 s` PASS）。

### 3. 非阻断微调与收尾

- 复审指出的 1 处文档笔误（`docs/reports/plan-163.md` 与 `experiments/starryos/arm64/README.md` 中 `hello-ac.elf` 摘要简写误作 `85df...`，代码/清单/镜盘实际校验均为精确 `83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d`）已在 T-09 归档提交中修正；2 项可选校验加固留作后续增量优化。
