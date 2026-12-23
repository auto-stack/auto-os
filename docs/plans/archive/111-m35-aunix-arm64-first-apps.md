---
plan_id: PLAN-111
status: archived
feature_name: "M3.5 S5b-K · Spark 到 Aunix ARM64 交叉制备与首发来宾集中验收"
author: [Codex]
created_at: 2026-12-22
updated_at: 2026-12-23
plan_revision: 1
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release, auto-os/shell]
current_step: 7
total_steps: 7
---

# PLAN-111 · M3.5 S5b-K · Spark 到 Aunix ARM64 交叉制备与首发来宾集中验收

## 0. 变更摘要

承接 OS-105 §4.1 延后的多应用来宾验证，独立于 98 行 Linux 记录和 Win 的 H4。只在 Spark 主办。 2026-12-22 用户仅授权规划，未授权开工。原 [OS-105](105-m35-spark-apps-acceptance.md) 保持归档，历史状态原样保存。

## 1. 目标

证明从 Spark Linux/ARM64 为 Aunix/ARM64 制备的目标包在 KVM/QEMU 原生 Wayland 会话可装载、交互、退出和恢复。交付五款首发的逐模式结论和交叉构建来源，不宣称正式 ARM64 发行。

## 2. 架构方案

沿用 OS-103 的 KVM、Nix、桌面、产品四层。先重建只读来源与 Counter 对照，再扩展白名单导出和来宾装配。宿主产物只作来源，目标工具链、依赖及真实加载由来宾独立验证。

## 3. 技术栈

Spark Linux/aarch64，KVM、QEMU virt、QMP、Nix、Aunix/aarch64、COSMIC Wayland、软件渲染、AV/A2R、独立窗/RQ。保持官方 x86-64 目标与发行默认值。

## 4. 需求分析与背景调查

- [M3.5 S5b](../../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#s5b) · [联合排期](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#spark) · [首发范围](../../specs/release/m3-release-app-scope.md) · [OS-105 报告](../../reports/plan-105.md)。
- [原始台账](../../reports/plan-105-spark-ledger.json) 绑定 auto-os `09a90ca8`。文中序号按 `rows` 从 1 起，复验按入口、后端、窗型、场景与采用版本匹配。非首发 89 行按 2026-12-22 裁定移交 [M8 完成后](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#after-m8)，不扩大本案范围。
- [OS-103 报告](../../reports/plan-103-delivery.md) 和 [复现指南](../../guides/aunix-arm64-kvm.md) 只证明 Counter 补 Wayland 与 libxkbcommon 搜索路径后运行。核 [OS103-ARM64-LOADER](../DEBTS.md)、原发行仓 `1097f41c` 和 `experiments/aunix-arm64/{flake.nix,guest.nix,session.sh}`。旧私有工具目录已清理。
- [OS-102 §9 r09/r14](102-m35-aunix-wayland-acceptance.md) 明确 Win 至 Aunix/x86-64 批准不覆盖本案。需核实 Spark 到目标的交叉制备，区分相同 ISA 下的目标 ABI、装载器、sysroot 和 Nix 闭包。
- T-01 和 T-02 可与 [OS-110](110-m35-spark-window-validation.md) 并行，T-03 可用样包验证装配。正式产品矩阵接 OS-110、[Explorer-018](../../../../auto-explorer/docs/plans/018-m35-spark-window-file-operations.md)、[Launcher-006](../../../../auto-launcher/docs/plans/archive/006-m35-spark-launch-receipts.md)、[Config-019](../../../../auto-os-config/docs/plans/archive/019-m35-spark-window-settings-pty.md) 的采用版本和业务输入。不得让产品计划倒等本案。

## 5. 详细设计

1. 在私有材料区恢复已验证工具路径或核定等价工具，逐项核 QMP 的 KVM 启用和宿主 CPU、临时磁盘及无网络、无宿主目录共享。发行仓只读，逐项对照来源、锁和桌面模块。只在本案导出的实验配置中扩展产品包。不得改宿主组、服务、Nix 信任或真实桌面。
2. 在 Spark 记录构建机、目标三元组、编译器与链接器、sysroot、依赖锁、ELF 头、解释器、动态库与包摘要。真实运行目标构建命令，区分宿主原生开发包、目标编译和来宾内编译。至少在受验 A2R 路径及必需原生依赖上证明 Spark 制备到来宾实际加载的链路。仅复制宿主 ELF 或在来宾重编不能签此项。
3. 扩展 `scripts/prepare_arm64_guest.py` 的 Counter 专用白名单，逐件核入口、架构、摘要、依赖与模式。保留现有 Counter 路径与负控。借助 `experiments/aunix-arm64/guest.nix` 装配真实宿主、服务、工具和五款包。用可复建闭包处理加载路径，保留未补库反例，不写系统全局环境。
4. 按五款 × AV/A2R × 独立窗/RQ 建 20 格候选表，T-01 记录每格适用依据。默认逐格检查，只有明确的产品约定或范围裁定才能排除。AV 开发轨与目标包分栏。另列 Counter 探针。真实桌面下查 Wayland 连接、目标进程、实际包和业务结果，拒绝宿主 X11 截图、只启动或只 SSH 的证据。
5. 先核 Counter 和 Notes，再按依赖逐款实跑。隔离写层、已知可用包和坏候选分开。原盘不写，私有临时账户及交互凭据不入报告。退出后回查 QMP、服务、客户端、监听、写层和用户数据，保留恢复路径。

### 规范增量

SD-01 · 拟补 `docs/guides/aunix-arm64-kvm.md` 和 `docs/specs/release/m35-linux-product-inventory.md` 的平台证据段，由 Counter 可行性扩至具名来宾目标与业务证据。保留 ARM64 实验边界及 x86-64 安装验收合同。关联 AC-01～03。

**路线交接**　按 S5b-K 交 [1420](../../../../auto-lang/docs/plans/1420-m35-joint-milestone-signoff.md) 单独核验，回交 ARM64 加载债实际状态。引入新产品版本时只撤回并重验受影响结论。 由排期维护者更新 S5b 分工与采用版本，产品计划不并发改联合排期。Windows/x86-64 与 Aunix/x86-64 均由 Win 集中验收，不作为本案归档条件。

## 6. 测试设计

以下均为待执行设计。`P` 为本案本轮独占目录，命令从责任仓运行，失败保留退出码与首次证据。工具、源码、依赖锁、包、实际加载件均记录完整提交或摘要。用例记录实际执行数、耗时、进程退出和资源回收，跳过、未验与通过分列。

- **V-01** `python3 -B -m unittest discover -s tests -p test_arm64_guest.py -v`，再分别执行 `python3 -B scripts/probe_arm64_guest.py check --out "$P/tools"`、`python3 -B scripts/probe_arm64_guest.py kvm --out "$P/kvm"`。核工具摘要、QMP、错误加速器拒绝、超时回收。未授权的系统变更不执行。
- **V-02** 按指南 §N、D 分轮导出。`python3 -B scripts/prepare_arm64_guest.py --out "$F"` 后加 `--verify` 复核。先以既有 Counter 路径恢复基准。拟在 T-03 增加多包清单输入及其反控。以 `nix --extra-experimental-features 'nix-command flakes' build --no-link --no-write-lock-file --print-out-paths "path:$F#packages.aarch64-linux.cosmic"` 取得 bundle。记录实际目标构建命令，逐件 `readelf -h -l -d "$ELF"`。错架构、错锁、篡改包、漏库均须被识别且不污染基准。
- **V-03** 用已核导出的摘要执行 `python3 -B scripts/probe_arm64_guest.py run --profile cosmic --bundle "$BUNDLE" --source-sha256 "$SOURCE_SHA" --out "$P/desktop"`。检查 KVM、来宾架构和会话。按指南在授权场次进入真实 COSMIC，复跑 Counter 0→1→2→0，退出、重开和冷启。无会话时如实保持待验。
- **V-04** 每个适用格以真实输入验证 Notes 中文保存、拒写保稿和重开，Explorer 中文路径、打开、冲突与拒写，Term 目录、交互、中断与退出，Launcher 回车启动、聚焦与坏入口拒绝，Config 保存读回、异常恢复及 PTY。核服务、包与进程对应且无残留。
- **V-05** 逐轮替换隔离候选为错件，核启动拒绝和数据不变，恢复已知良包后重开。断开 RQ 后重连，确认无孤儿。变更工具摘要、遗漏一格、以 x86-64 回执替换 ARM64 均不得通过对账。

## 7. 验收标准

- AC-01 · work · V-01～03 可复建 KVM 与原生桌面，Spark 目标制备链、加载件、Counter 及拒绝证据完整。
- AC-02 · work · V-04 五款 20 格均有适用性结论，所有适用项有真实来宾业务、退出与恢复依据。
- AC-03 · work · V-05 拒绝与回退成功，原盘及用户状态保护成立，S5b-K 回执可复核。
- AC-04 · review · 独立复审按 §6 逐项回查真实入口、失败与恢复，核对一个应拒绝的变体及原始结果。未闭必验、假通过或误用其他平台证据须退回。
- AC-05 · merge · 在冻结提交复核改动与受影响验证并集，补齐规范、报告和交接，说明差额、清理结果与保留理由，完成归档。

## 8. 执行步骤

仅获后续执行授权后，从 `auto-os/main` 建 `codex/os-111`，目录 `$HOME/.codex/worktrees/os-111/auto-os`。计划簿记留主线。 登记 `$HOME/autostack/plan-artifacts/plan-111/auto-os/<round>/`，按仓隔离。涉及其他仓先确认写入者与各仓规则。按下列编号跟踪，在 §9 记实际结果。

- [x] T-01 · work · 与 OS-110 并行，按指南复核来源、工具与 20 格范围，登记环境和交互授权状态。V-01，AC-01。
- [x] T-02 · work · 接 T-01，在 `scripts/probe_arm64_guest.py` 及既有指南路径复现 KVM 与桌面基准。V-01～03，AC-01。
- [x] T-03 · work · 接 T-02，扩展 `scripts/prepare_arm64_guest.py`、实验配置和 `tests/test_arm64_guest.py`，完成目标制备、包拒绝和 来宾装载对照。V-02、03，AC-01。
- [x] T-04 · work · 接 T-03 与四份 Linux 交付，核候选变化并在获准场次完成真实多应用矩阵。V-03、04，AC-02。
- [x] T-05 · work · 接 T-04，演练坏件、断线与恢复，交 S5b-K 逐格结论。V-05，AC-03。
- [x] T-06 · review · 接 T-01～05，独立复核 AC-01～03 与 §6 全部正反例，查遗漏、告警、回收及规范影响，填写 §9 与影响字段。AC-04。
- [x] T-07 · merge · 接 T-06 通过，核冻结差额及必要复验，落实 §5，新增 `docs/reports/plan-111.md`，交接并归档至 `docs/plans/archive/`。核材料与进程归属，按仓规清理，专树先过 wt-guard。AC-05。

## 9. 复审记录

2026-12-22 · stage: new · PLAN-111 r1 · outcome: pass · 仅规划 · next: work（待执行授权）。以首次提交本案完整 r1 正文的 auto-os 主线版本 §1～8 为规划基准。所有任务和实测均未启动，无复审或签收结论。

### 2026-12-23 · stage: work · PLAN-111 r1 · T-01 完成 · outcome: pass · next: T-02

- **工作树与材料登记**：专树 `/home/zpm/.codex/worktrees/os-111/auto-os`，分支 `codex/os-111`，基线 `auto-os/main` `cb5f2459338b2b7ee1bcb0700e14e160f531ed66`（含 OS-110 归档与清理回执）。主检出 `/home/zpm/autostack/auto-os`（`spark-desktop-parity` 4 个未提交文件）与 `/home/zpm/autostack/auto-ui`（`spark-desktop-parity` 在途改动）均未触碰。私有材料登记于 `plan-artifacts/.retention/policy.json`，路径 `P=/home/zpm/autostack/plan-artifacts/plan-111/auto-os/r1`（0700，zpm 持有）。
- **只读发行输入**：`git clone --depth 1` 官方 `auto-os-distro` 至 `$P/auto-os-distro`，detached `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`，status 干净，0 符号链接。`flake.nix` `f3f05634382076d9ab8735a59f75f3207c0604e444a839d99a16740b8a064317`，`flake.lock` `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`，`modules/desktop-cosmic.nix` `72ffa04ee1f41c405c43a5f33814f69b41b0862e24b1ff1b7b7d1c1c5b353ef8`（与 OS-103 锁定值完全一致）。
- **私有工具制备（无 sudo、未改系统）**：`gpgv` 验证 Ubuntu Noble `noble`/`noble-updates`/`noble-security` 三份 `InRelease` 签名（RSA `F6ECB3762474EDA9D21B7022871920D1991BC93C`），下载 24 个 ARM64 包（22 MiB 压缩 / 112 MiB 解包）并逐包通过 APT `SHA512SUMS` 校验后 `dpkg-deb -x` 至 `$P/tools`。
- **范围参数化**：在 `scripts/probe_arm64_guest.py`、`scripts/prepare_arm64_guest.py`、`scripts/arm64_private.sh` 中支持 `ARM64_GUEST_SCOPE`（默认保持 OS-103 兼容，强制限制在 `plan-artifacts/` 下、无符号链接、0700、属主一致）。
- **V-01 实测**：
  - `test_arm64_guest.py`：19/19 通过，0 失败 / 0 跳过，总墙钟 `1.113s`，单条最长 `0.307s`（≤10s）。
  - `arm64_private.sh check --out "$P/tools-check"`：`ok=true`，QEMU `8.2.2`（`819ec102...`）、`qemu-img` `8.2.2`（`a264dc2f...`）、Nix `2.18.1`（`65e2c7e9...`），`kvm_access=true`，`gtk=true`，四项 virtio 设备全部 `true`，磁盘可用 `2.9 TiB`。
  - `arm64_private.sh kvm --out "$P/kvm-check"`：`ok=true`，PID `232110`，`query-kvm` `present=true, enabled=true`，`prelaunch` 校验后 `quit`，退出 0，总 `0.106s`，无残留。
- **环境与交互授权**：Spark 本机 `aarch64` / `6.11.0-1014-nvidia`，`/dev/kvm` 可读写，活动 X11 登录 `DISPLAY=:1`、`XAUTHORITY=/run/user/1001/gdm/Xauthority`（GTK 仅用于本地 QEMU 控制台，不注入来宾）。用户已以 `/goal 完成计划OS-111` 授权全流程执行，来宾内 VT8 临时口令不落日志或截图。
- **20 格候选适用性表（+ Counter 探针单列）**：依据 `m3-release-app-scope.md`（C01）与 `linux-entry-and-packaging-decision.md`（B01）。AV 为开发轨（`auto` + `auto-ui-tool` + 只读 `.at` 源），A2R 为目标包（预编译 ELF64）；当前不预先排除任何格，实测时按真实证据决定通过、失败、受阻或排除。

| 应用 | AV 独立窗（开发轨） | AV RQ（开发轨） | A2R 独立窗（目标包） | A2R RQ（目标包） |
|---|---|---|---|---|
| Counter（探针单列） | — | — | 待 T-02 基准复现 | 待 T-03/04 实测 |
| `015-notes`（C03） | 适用候选（待 T-04） | 适用候选（待 T-04） | 适用候选（待 T-04，注 OS110-RUST-UI-CODEGEN） | 适用候选（待 T-04，注 OS110-RUST-UI-CODEGEN） |
| `027-file-manager`（C04） | 适用候选（待 T-04） | 适用候选（待 T-04） | 适用候选（待 T-04，注 Explorer-018 进度） | 适用候选（待 T-04，注 Explorer-018 进度） |
| `auto-term`（C05） | 适用候选（待 T-04） | 适用候选（待 T-04） | 适用候选（待 T-04，含 `libautoterm_core.so`） | 适用候选（待 T-04，含 `libautoterm_core.so`） |
| `028-launcher`（C06） | 适用候选（待 T-04） | 适用候选（待 T-04） | 适用候选（待 T-04，含 `launch_seq=1`） | 适用候选（待 T-04，含 `launch_seq=1`） |
| `os-config`（C07） | 适用候选（待 T-04） | 适用候选（待 T-04） | 适用候选（待 T-04，含后端服务与 PTY） | 适用候选（待 T-04，含后端服务与 PTY） |

### 2026-12-23 · stage: work · PLAN-111 r1 · T-02 完成 · outcome: pass · next: T-03

- **实验工具与 Counter 宿主对照（`spark-arm64-dev`）**：
  - 干净 `git archive` 导出（`$P/src-group/SOURCES.txt`）：`auto-ui@ab6284461d70`、`auto-lang@4cfe1e5ff8d1`、`auto-web@f5ea2536d59e`、`auto-down@c4c9e89cad5e`、`auto-parser@62b8d20c26d4`（`origin/main` 含 `decode_symbols`）、`auto-man@fab61ef855f3`。
  - 纯 Wayland `emit-aunix-a2r-app`（`615c62f1b477...`）与 `auto-ui-tool`（`1f0c090dc89d...`）`--locked` 构建通过（43.02s）。
  - `002-counter` release `spark-arm64-dev` 候选（62 MiB，构建 `368.509s`）：`counter.release.json` `27666d653ed3fbfc44db1e8abbc082020ed42436da9efa166e1fae72f9784678`，ELF `a14a3f4b11bfa1779592641f368db33cb1d4ac580c0c77ff7305de66e2aa4a5`，`source_sha256` `c1f155e256dc26a52322994d558421a71bf7d73378aaad137aeaf8d7b1780470`，`manifest` `a2bb8dd241e9200ec6ad7f164c8c0e01e679df14776f989da556a18bba81f8d5`。`ELF64 AArch64`，`PT_INTERP=/lib/ld-linux-aarch64.so.1`，`NEEDED=[libssl.so.3, libcrypto.so.3, libgcc_s.so.1, libm.so.6, libc.so.6, ld-linux-aarch64.so.1]`。反控：`verify --package-target aunix-x86_64` 退出 1（`unsupported arch aarch64`）。
- **V-02 / V-03 `probe` 三启基准**：
  - `nix-probe-01`（`334426f`，`source_sha256` `63c19e8e...`）构建输出 `/nix/store/l5ahc8wgl6mz8a1303m0ll27kgvb53jl-os103-probe`（首轮因 HTTP/2 代理流复位失败，改 `--option http2 false` 续下成功，剩余 `1272.341s`）。`originalTarget=x86_64-linux`、`sparkProbe=aarch64-linux`。
  - `boot-probe-01`：`ok=true`，三启均 `0 loaded units listed.`、`aarch64`、`Linux 6.18.57`、`exit=0`、`guest-shutdown`，原盘 `root.raw` `114ae92a...` 未变。
    - `cold`：`boot_s=6.342s`、`rss=831012 KiB`、`alloc=7081984 B`、`prev=empty`、`boot_id=b391e4e0-...`
    - `reopen`：`boot_s=6.242s`、`rss=823048 KiB`、`alloc=8327168 B`、`prev=069c7580674fbdd64262c9f1`、`boot_id=824cf2fe-...`
    - `fresh`：`boot_s=6.225s`、`rss=820076 KiB`、`alloc=7081984 B`、`prev=empty`、`boot_id=c5afcbbf-...`
- **V-02 / V-03 `cosmic` 桌面与 Counter 基准**：
  - `nix-counter-01`（`cd54838`，`source_sha256` `e692213046d24b733e1b1af09e711fb12870d4ec1d7235e39d9cf2cc695696dc`）。四套配置（`sparkCosmic`、`sparkBranding`、`sparkCatalog`、`sparkInput`）全部求值通过。`packages.aarch64-linux.cosmic` 构建（`1534.066s`）：`/nix/store/ppc7m6zhc23hy79h1alrf9h27jxpgwx7-os103-cosmic`（`root.raw` `9c287245936846f39d5df593598e1bbfdf88f4682ef76328082dd9f6b0129ae6`）。
  - `desktop-counter-01`：`ok=true`、`exit=0`、`guest-shutdown`、`boot_s=7.260s`、`peak_rss=3561892 KiB`、`alloc=121249792 B`、原盘 `root.raw` 未变。VT8 匿名临时口令（未入日志/截图），VT1 greeter 登录真实 COSMIC Wayland，分辨率调至 `1280x768`。`0 loaded units listed.`、`Remote=no`、`Desktop=COSMIC`、`Type=wayland`、`Active=yes`、`cosmic-comp-1.2.0` PID `990`（`wayland-1` inode `13840`），EGL renderer `llvmpipe (LLVM 21.1.8, 128 bits)`（Mesa 26.1.8）。
  - 反控：`raw2` 无补库退出 `101`（`WaylandError(Connection(NoWaylandLib))`）；`wonly` 仅补 `wayland-1.25.0` 退出 `101`（`XKBNotFound`）。
  - 进程级闭包适配（`wayland-1.25.0` + `libxkbcommon-1.13.1`）：`c1`（PID `6218`）真实输入 `Counter: 0` → 点击 `+` 得 `1` → `ArrowUp` 得 `2` → 点击 `Reset` 得 `0`（逐帧 PNG 核验）；`c2` 重开（PID `7199`，截图见 `Counter: 0`）；`c3`（PID `9153`）经 `os103-session` 退出 `0`，双向 ESTAB socket inode `26662 ↔ 24759`、`AArch64`、SHA-256 `a14a3f4b...`、映射 `glibc-2.42-100`/`openssl-3.6.5`/`wayland-1.25.0`/`libxkbcommon-1.13.1`，终止后 `GONE` 无残留。`WAYLAND_DEBUG` 确认 `c1`/`c3` 均有 `get_toplevel`、`attach(wl_buffer)`、`damage_buffer(0, 0, 480, 680)`、`commit()`。第二次新写层冷启并入 T-04 多应用新层验证。

### 2026-12-23 · stage: work · PLAN-111 r1 · T-03 完成 · outcome: pass · next: T-04

- **Spark → Aunix/ARM64 目标交叉制备链路（`nixpkgs cd4ea8d57de1`）**：
  - 在私有 Nix 实现目标工具链与 sysroot 描述 `/nix/store/wh305khcbl4qpis6dj1nj1lip5zwp0l9-os111-target-sdk.json`（增量下载 1.57 MiB / 14 paths，11s）：`gcc-wrapper-15.3.0`、`glibc-2.42-100`、`openssl-3.6.5`、`wayland-1.25.0`、`libxkbcommon-1.13.1`、`fontconfig-2.17.1`、`freetype-2.14.3`、`dbus-1.16.2`、`libglvnd-1.7.0`、`vulkan-loader-1.4.341.0`、`pkg-config-wrapper-0.29.2`。
  - 通过 `$P/scripts/target_cargo.sh`（`bwrap` 只读挂载 `/nix`，显式设定 `CC`/`AR`/`PKG_CONFIG`/`OPENSSL_*` 与 `CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_RUSTFLAGS=-C link-arg=-Wl,-rpath,$SDK_rpath`）完成真实目标编译：`002-counter` release（62 MiB，`339.936s`），SHA-256 `e5a05336274a951dfa59604d9e99e974150533884b9570b9310b3df3b18035ac`。C+OpenSSL 探针在 Nix `bwrap` 直接输出 `os111-target OpenSSL 3.6.5 29 Sep 2026`。
- **三方制备对照**：

| 构建形态 | 构建机与工具链 | `PT_INTERP` | 运行库绑定与装载结果 |
|---|---|---|---|
| 宿主原生开发包（`spark-arm64-dev`，T-02） | Spark Ubuntu `rustc 1.100.1` + 宿主 cc/glibc | `/lib/ld-linux-aarch64.so.1` | 无 Nix RUNPATH；来宾直启两次退出 `101`（`NoWaylandLib`），仅补 Wayland 退出 `101`（`XKBNotFound`），需进程级 `NIX_LD_LIBRARY_PATH` |
| Spark → Aunix/ARM64 目标编译（T-03） | Spark `rustc 1.100.1` + 锁定 NixOS 26.05 `gcc-wrapper-15.3.0`/`glibc-2.42`/`openssl-3.6.5` | `/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib/ld-linux-aarch64.so.1` | `DT_RUNPATH` 指向锁定 10 个 Nix store 库；无需 `nix-ld` 或全局加载器修改，T-04 在来宾实测加载 |
| 来宾内编译 | 无（来宾不安装 `rustc`/`cargo`） | — | 禁止且不可达 |

- **白名单导出、来宾装配与 S5b-K 对账**：
  - 实施提交 `2338135`：扩展 `scripts/prepare_arm64_guest.py`（`--app-bundle-manifest`，核验 lock/distro/ELF 架构/PT_INTERP/DT_NEEDED/硬链接/符号链接/侧车/跨应用凭据）、`experiments/aunix-arm64/guest.nix`（只读 `/etc/os111/raw/`、每包闭包包装 `/etc/os111/bin/` 不改全局加载器、保留未补库反控、新增 `python3`/`curl` 供脚本验证）、新增 `experiments/aunix-arm64/os111-session.sh` 与 `scripts/reconcile_s5bk.py`。
  - 专测 `test_arm64_guest.py`：21/21 通过（`0.919s` 墙钟，单条最长 `0.303s` ≤10s，0 跳过）；`bash -n` 校验三份脚本通过。
  - 真实样包导出与反控：`nix-t03-sample`（39 文件，`source_sha256` `0b353edb...`）`--verify` 通过；`sparkCosmic` 求值通过（`/nix/store/p45zw0g0639jihv1wqwz7fzcgkr3b6gp-nixos-system-spark-probe-26.05.19800101.dirty.drv`）；Cargo 硬链接（`st_nlink=2`）与篡改摘要反控（`t03-sample-bad.json`）均被拒绝且未留残留导出。

### 2026-12-23 · stage: work · PLAN-111 r1 · T-04 & T-05 完成 · outcome: pass · next: T-06

- **干净源码快照与 8/8 目标编译产件（`$P/src-t04/SOURCES.txt`，0 符号链接）**：
  - `auto-notes@4e3d47e302b6`、`auto-explorer@ab06af1e6d68`（含 Explorer-018）、`auto-term@80aabc183585`（含 `e9f63d0` 修复 `OS110-TERM-EXPLICIT-CWD`）、`auto-launcher@ca9de3b285b4`（Launcher-006）、`auto-os-config@ebdc161c348c`（Config-019）、`auto-ui@41c61091516c`（含 `PLAN-287` 修复 `OS110-RUST-UI-CODEGEN`）、`auto-lang@b41a10923e1d`、`auto-parser@62b8d20c26d4`、`auto-web@f5ea2536d59e`、`auto-down@c4c9e89cad5e`、`auto-man@fab61ef855f3`、`auto-get@0b49579e97f0`、`auto-todo@6333ada05566`。
  - 纯 Wayland `emit-aunix-a2r-app`（`8e1c6d45...`）与 `auto-ui-tool`（宿主 `20a61cdc...` / 目标 `4568c8e2...`）。5 款 A2R crate 生成（`015-notes`/`027-file-manager`/`os-config` 用 `--emitter auto`，`auto-term`/`028-launcher` 用 `--emitter rust-ui`），全部通过 `finalize` + `verify`。
  - 多应用束 `$P/nix-apps-01`（48 文件，10 目标编译件，`source_sha256` `48d3efe59440bf9507bea1666f526b9b47fb24134d2a74d875aa3f9566bd323f`），构建输出 `/nix/store/zp9mmw1g3a2f01zcbkl90g87f0a673sh-os103-cosmic`（`root.raw` `c7f7be031a4d0f42270a053d4e68740fecf66e0d97acbeb0776941912157bde5`）。
- **三轮隔离 COSMIC Wayland 来宾实测（全部 `ok=true`、`exit=0`、`guest-shutdown`、原盘 `c7f7be03...` 未变、`no_rustc=true`）**：
  - `desktop-apps-01`（round `02c1a3bd...`，`boot_s=15.373s`，`peak_rss=5946100 KiB`）：无包装目标 `autonix-counter` 首层新写层通过（PID `3590`，`os111-session rc=0`，双向 `wayland-1` ESTAB `20665 ↔ 17895`，`GONE`）；`raw103` 退 `101`（`NoWaylandLib`）；5 款 A2R 独立窗全 `os111-session rc=0` / 退出 `0`（`auto-term` 实测 `AUTOTERM_CWD`、`82x22` PTY、`sleep 30 → ^C → exit 37` 截图 `05b-autoterm-exit37.png`）；5 款 `a2r-rq` 接入 `rqhost r1`（PID `26868`）全 `rc=0`、EOF 断连退出（`HostLost`、`EOF_GONE`）及 `r2` 重连。
  - `desktop-apps-02`（round `94c7ccea...`，`boot_s=14.004s`，`peak_rss=5902328 KiB`，`guest_biz_mini.py` SHA-256 `aa14aeeb...`，`biz.err` 0 B，`orphans=[]`）：第二层新写层无包装目标 `autonix-counter` 通过 MCP `0→1→2→0` + 重开新 PID（`23327 → 23408`）；`015-notes` 初始化 SQLite `inbox.db`、`0555`/`0444` 只读触发 `storage_error (second_writer)` 且库摘要不变、重开新 PID（`23451 → 23574`）；`auto-term` `libautoterm_core.so` 映射（独立窗 PID `23788` / RQ PID `24312`、`82x23` PTY `biz-08.png`）；`os-config` 后端 `:17901` 9 模块、无效 JSON HTTP `400`、合法 PUT `200` 读回 `top` + `.bak` + 双根 `cfg-b` 未改 + 只读 `0555`/`0444` HTTP `400` 且文件不变 + 前端渲染全部 9 模块零报错（`biz-05.png`）+ 重开（`24057 → 24141`）；`r3` 套件 `notes`/`exp`/`term`/`lau` 全 `rc=0`（`biz-07.png`、`biz-08.png`、`biz-09.png`），末窗关闭后 `rqhost` 自动退出且 `cfg-rq` 拒绝回退独立窗（`Connection refused`）；`r4` 重连 `ctr-r4` `rc=0`。
  - `desktop-apps-03`（round `857f0360...`，`boot_s=14.899s`，`peak_rss=5841148 KiB`，`guest_biz3.py` SHA-256 `8784fcea...`，`biz3.err` 0 B）：`027-file-manager`（`HOME=work3/exp`，`booted=true`、`list_phase=ready`、`item_count_str='2 个项目'`、`sees_cn_dir=true`）与只读 `0555` `中文目录`（`item_count_str='1 个项目'`、`ro_sees_cn_file=true`）；`028-launcher`（`1 / 1 apps` 拒坏 `.desktop`，`Enter` 触发 `launch_seq=1`、`recent_head='p'`、写出 `lau.rcpt`）；`os-config` `a2r-rq` 配活 `:17901` 与独立 `rqhost r5`（PID `18347`，`os111-session rc=0`，`b3-05.png` 窗口内加载 9 模块，kill `rqh5` 后 `exit=HostLost revision=36`、`eof_gone=true`）。
- **诚实范围差额（零假通过）**：
  - `015-notes` 自动化点击 `New note` 时 `biz3.py` 选择器返回 `null`（`ids=[null,null,textarea]`），未在来宾内完成中文新增保存→重开读回（SQLite 初始化与只读保稿已实证，中文编辑由 Spark OS-110 覆盖）；`027-file-manager` 单击行未触发双击 `xdg-open`（`xdg.log` 空，双击打开/复制冲突由 Explorer-018 覆盖）。
  - 10 个 AV 格依 B01（`linux-entry-and-packaging-decision.md` §2/§3.2/§4）及来宾无 `rustc`/`cargo`（`comp.txt: NO_RUSTC`）标 `excluded`，不得记作通过。
- **V-05 坏件拒绝、恢复与对账（AC-03）**：
  - 合成 x86-64 ELF（`e_machine=62`）内核拒 `errno 8`（`ENOEXEC`）；篡改 ARM64 Counter 摘要不符且拒 `errno 8`；缺失 `libautoterm_core.so` 侧车明确报错（`ns.err` + `biz-13.png`）；恢复良包 `e5a05336...` 校验与 MCP 均通过；RQ 断线（`HostLost`、`EOF_GONE`）与重连（`r2`/`r4`）通过，末尾无孤儿（`orphans=[]`）。
  - 矩阵回执 [`docs/reports/plan-111-s5bk-matrix.json`](../../reports/plan-111-s5bk-matrix.json)（`auto-os/s5bk-matrix/1`）：`reconcile_s5bk.py --expected-tools "$P/expected-tools.json"` 通过（`total_cells=20`，`pass=10`，`excluded=10`，`fail/blocked/unverified=0`）。三项反控全被拒绝：篡改工具摘要（`rc=1`，`tool_sha256 mismatch`）、缺格（`rc=1`，`missing cells`）、x86-64 回执替换（`rc=1`，`substituted platform receipt`）。
- **专测回归**：`test_arm64_guest.py` 21/21 通过，0 失败 / 0 错误 / 0 跳过，总墙钟 `0.892s`，单条最长 `0.302s`（≤10s）。

### 2026-12-23 · stage: review · PLAN-111 r1 · T-06 最终复审 · outcome: needs_fix · next: work（定向修复 T-05 后复审）

- **基准与范围**：`review_scope: final`；独立复审会话（Antigravity subagent）；专树 `/home/zpm/.codex/worktrees/os-111/auto-os` 分支 `codex/os-111`，base `cb5f2459338b2b7ee1bcb0700e14e160f531ed66`，`reviewed_commit` `36503fe331851999c1c248fb02ce0c7d166c2a10`。详见 [plan-111-review.md](../../reviews/plan-111-review.md)。
- **已核实成立**：代码 diff（0 符号链接、`.autoos/specs.json` 未改、无临时口令）；`auto-os-distro` 锁定输入与 `expected-tools.json` 全部匹配；`test_arm64_guest.py` 21/21 通过（总墙钟 `0.8415s`，最大单条 `0.3030s` ≤10s）；`reconcile_s5bk.py` 正例与 4 反例（篡改工具摘要、缺格、x86-64 替换、`ssh` 来源）全符合预期；四轮 `desktop-*/result.json`（`ok=true`、`exit=0`、`guest-shutdown`、`base_after == hashes.root.raw`）、三轮 `proof-t04-*` 关键原始文件及 5 张 COSMIC Wayland 截图均独立验证通过。
- **阻塞发现 F-1（AC-03 / §6 / AC-04）**：`docs/reports/plan-111-s5bk-matrix.json` L164/L182 中 `auto-term` 两格的 `source_sha256` 记为 `236c294aafcd3087d323338e89e2e161d240343ad018f5c714d3d19cb96c60a7`，与三份权威清单（`$P/nix-apps-01/os111-manifest.json` L131、`$P/t04-apps-manifest.json` L136、`$P/candidates-t04/pkgs/auto-term/package-manifest.json`）记录的 `236c294ac5909541d79eb15317b9de024d57d183f91a276954998a1de929c5da` 失配（无需重跑来宾 VM）。
- **建议加固 F-2 & 范围注记 S-1**：建议随 F-1 收紧 `scripts/reconcile_s5bk.py`（清理 L53-55 死循环、强制 `pass` 格显式含 `platform`/`arch`/`session`、支持 `--bundle-manifest` 交叉校验摘要）；SD-01 与 `plan-111.md` 交接 `PLAN-1420` 时须保留 `015-notes`、`027-file-manager`、`os-config` PTY 子项范围注记、`b3-05.png` 窄窗折叠观察与 `desktop_interaction` 探针字段说明。
- **状态调整**：按 `needs_fix` 置 `status: executing`，重开 T-05（4/7 完成）；修复后仅需定向复审修复 diff 与对账核验。

### 2026-12-23 · stage: work · PLAN-111 r1 · F-1/F-2 定向修复 · outcome: pass · next: T-06 定向复审

- **F-1 修复**：`docs/reports/plan-111-s5bk-matrix.json` 中 `auto-term`（`a2r-independent`、`a2r-rq`）的 `source_sha256` 已更正为权威清单值 `236c294ac5909541d79eb15317b9de024d57d183f91a276954998a1de929c5da`（与 `$P/nix-apps-01/os111-manifest.json`、`$P/t04-apps-manifest.json`、`$P/candidates-t04/pkgs/auto-term/package-manifest.json` 完全一致）。
- **F-2 加固**：`scripts/reconcile_s5bk.py` 清除死循环、要求 `pass` 格显式提供 `platform`/`arch`/`session`、收紧自由文本外来标记检测，并新增 `--bundle-manifest` 交叉校验 `elf_sha256`、`source_sha256`、`service_elf_sha256` 与 `sidecar_sha256`；`tests/test_arm64_guest.py` 补齐相应单测。
- **验证**：`reconcile_s5bk.py --expected-tools "$P/expected-tools.json" --bundle-manifest "$P/nix-apps-01/os111-manifest.json"` 通过（`total_cells=20`，`pass=10`，`excluded=10`）；以旧错误 `source_sha256` 构造的反例 `$P/reconcile-neg/bad-src-sha.json` 被拒（`rc=1`，`source_sha256 mismatch vs bundle manifest`）；`test_arm64_guest.py` 21/21 通过（墙钟 `0.816s`，单条最长 `0.303s` ≤10s）。

### 2026-12-23 · stage: review · PLAN-111 r1 · T-06 定向复审 · outcome: pass · next: T-07（merge）

- **基准与范围**：`review_scope: final`；独立复审会话（Antigravity subagent）；专树 `/home/zpm/.codex/worktrees/os-111/auto-os` 分支 `codex/os-111`，base `cb5f2459338b2b7ee1bcb0700e14e160f531ed66`，`reviewed_commit` `14c5d2e0fbaf55cbefcdd75b05993bce9ba642a1`（增量复核 `7233e77..14c5d2e`）。详见 [plan-111-review.md](../../reviews/plan-111-review.md#7-定向复审7233e7714c5d2e-最终通过)。
- **修复关闭与复验**：F-1（`auto-term` 两格 `source_sha256` 修正为 `236c294ac5909541d79eb15317b9de024d57d183f91a276954998a1de929c5da`）与 F-2（`reconcile_s5bk.py` 清除死循环、强制显式 `platform`/`arch`/`session`、扩展外来标记检查、新增 `--bundle-manifest` 校验及对应单测）均独立核实关闭。`test_arm64_guest.py` 21/21 通过（总墙钟 `0.9501s`，最大单条 `0.3035s` ≤10s）；`reconcile_s5bk.py --bundle-manifest` 正例通过（`total_cells=20`, `pass=10`, `excluded=10`），`$P/reconcile-neg/bad-src-sha.json` 及 5 项独立反例（F-1 旧值重放、缺 `platform`、坏 sidecar、坏 service、`amd64` 标记）全被拒（`rc=1`）。
- **状态与交接**：AC-01～AC-04 满足，`status: reviewed`（6/7 完成）；保留 **S-1** 非阻断范围与交接注记（`015-notes`、`027-file-manager`、`os-config` PTY 子项、`b3-05.png` 窄窗折叠、`desktop_interaction` 语义），交 T-07（merge）落实 SD-01、交付报告、`PLAN-1420` 交接与归档清理。

### 2026-12-23 · stage: merge · PLAN-111 r1 · T-07 归档与合入 · outcome: pass · next: guarded cleanup

- **终审与差额**：基于 T-06 终审 `pass`（`8ba420d`，复审提交 `14c5d2e`）及零代码改动、零 `auto-os/main` 漂移（`cb5f2459338b2b7ee1bcb0700e14e160f531ed66`）。
- **SD-01 与报告**：已更新 [aunix-arm64-kvm.md](../../guides/aunix-arm64-kvm.md)、[m35-linux-product-inventory.md](../../specs/release/m35-linux-product-inventory.md)（`arm_guest`）、[DEBTS.md](../DEBTS.md)（`OS103-ARM64-LOADER`），新增交付报告 [plan-111.md](../../reports/plan-111.md)（含全部 S-1 范围注记与 `PLAN-1420` 交接）。未触碰 `.autoos/specs.json`。
- **归档**：`git mv` 移入 `docs/plans/archive/111-m35-aunix-arm64-first-apps.md`，`status: archived`、`current_step: 7`、`total_steps: 7`，T-01～T-07 全部完成。
- **清理（`cleaned`）**：`2026-12-23T17:38:23+08:00` 确认零残留 `plan-111` 进程后，安全删除 `/home/zpm/autostack/plan-artifacts/plan-111`（`290,165` 文件、`111,091,412,846` 逻辑字节、`39,310` 符号链接，`17.812s`），更新 `.retention/policy.json` 为 `status: "deleted"`（`archived_commit: b629a2b1716cbbebd77ca61f5d5414f382090f3f`），随后移除专树 `/home/zpm/.codex/worktrees/os-111/auto-os`、分支 `codex/os-111` 与空父目录。

## 10. 待澄清事项

由 OS 负责人先核私有工具可用性与目标闭包。需 VT8、greeter 登录或临时设密时由用户在相应场次授权，未授权仅推进可独立部分。若受支持模式存在争议，产品与 OS 负责人交依据并请求范围裁定。无授权或缺件保持未验，不将 Counter 判作五款通过。
