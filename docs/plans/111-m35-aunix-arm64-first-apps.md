---
plan_id: PLAN-111
status: drafting
feature_name: "M3.5 S5b-K · Spark 到 Aunix ARM64 交叉制备与首发来宾集中验收"
author: [Codex]
created_at: 2026-12-22
updated_at: 2026-12-22
plan_revision: 1
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release, auto-os/shell]
current_step: 0
total_steps: 7
---

# PLAN-111 · M3.5 S5b-K · Spark 到 Aunix ARM64 交叉制备与首发来宾集中验收

## 0. 变更摘要

承接 OS-105 §4.1 延后的多应用来宾验证，独立于 98 行 Linux 记录和 Win 的 H4。只在 Spark 主办。 2026-12-22 用户仅授权规划，未授权开工。原 [OS-105](../plans/archive/105-m35-spark-apps-acceptance.md) 保持归档，历史状态原样保存。

## 1. 目标

证明从 Spark Linux/ARM64 为 Aunix/ARM64 制备的目标包在 KVM/QEMU 原生 Wayland 会话可装载、交互、退出和恢复。交付五款首发的逐模式结论和交叉构建来源，不宣称正式 ARM64 发行。

## 2. 架构方案

沿用 OS-103 的 KVM、Nix、桌面、产品四层。先重建只读来源与 Counter 对照，再扩展白名单导出和来宾装配。宿主产物只作来源，目标工具链、依赖及真实加载由来宾独立验证。

## 3. 技术栈

Spark Linux/aarch64，KVM、QEMU virt、QMP、Nix、Aunix/aarch64、COSMIC Wayland、软件渲染、AV/A2R、独立窗/RQ。保持官方 x86-64 目标与发行默认值。

## 4. 需求分析与背景调查

- [M3.5 S5b](../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#s5b) · [联合排期](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#spark) · [首发范围](../specs/release/m3-release-app-scope.md) · [OS-105 报告](../reports/plan-105.md)。
- [原始台账](../reports/plan-105-spark-ledger.json) 绑定 auto-os `09a90ca8`。文中序号按 `rows` 从 1 起，复验按入口、后端、窗型、场景与采用版本匹配。非首发 89 行按 2026-12-22 裁定移交 [M8 完成后](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#after-m8)，不扩大本案范围。
- [OS-103 报告](../reports/plan-103-delivery.md) 和 [复现指南](../guides/aunix-arm64-kvm.md) 只证明 Counter 补 Wayland 与 libxkbcommon 搜索路径后运行。核 [OS103-ARM64-LOADER](DEBTS.md)、原发行仓 `1097f41c` 和 `experiments/aunix-arm64/{flake.nix,guest.nix,session.sh}`。旧私有工具目录已清理。
- [OS-102 §9 r09/r14](archive/102-m35-aunix-wayland-acceptance.md) 明确 Win 至 Aunix/x86-64 批准不覆盖本案。需核实 Spark 到目标的交叉制备，区分相同 ISA 下的目标 ABI、装载器、sysroot 和 Nix 闭包。
- T-01 和 T-02 可与 [OS-110](archive/110-m35-spark-window-validation.md) 并行，T-03 可用样包验证装配。正式产品矩阵接 OS-110、[Explorer-018](../../../auto-explorer/docs/plans/018-m35-spark-window-file-operations.md)、[Launcher-006](../../../auto-launcher/docs/plans/006-m35-spark-launch-receipts.md)、[Config-019](../../../auto-os-config/docs/plans/019-m35-spark-window-settings-pty.md) 的采用版本和业务输入。不得让产品计划倒等本案。

## 5. 详细设计

1. 在私有材料区恢复已验证工具路径或核定等价工具，逐项核 QMP 的 KVM 启用和宿主 CPU、临时磁盘及无网络、无宿主目录共享。发行仓只读，逐项对照来源、锁和桌面模块。只在本案导出的实验配置中扩展产品包。不得改宿主组、服务、Nix 信任或真实桌面。
2. 在 Spark 记录构建机、目标三元组、编译器与链接器、sysroot、依赖锁、ELF 头、解释器、动态库与包摘要。真实运行目标构建命令，区分宿主原生开发包、目标编译和来宾内编译。至少在受验 A2R 路径及必需原生依赖上证明 Spark 制备到来宾实际加载的链路。仅复制宿主 ELF 或在来宾重编不能签此项。
3. 扩展 `scripts/prepare_arm64_guest.py` 的 Counter 专用白名单，逐件核入口、架构、摘要、依赖与模式。保留现有 Counter 路径与负控。借助 `experiments/aunix-arm64/guest.nix` 装配真实宿主、服务、工具和五款包。用可复建闭包处理加载路径，保留未补库反例，不写系统全局环境。
4. 按五款 × AV/A2R × 独立窗/RQ 建 20 格候选表，T-01 记录每格适用依据。默认逐格检查，只有明确的产品约定或范围裁定才能排除。AV 开发轨与目标包分栏。另列 Counter 探针。真实桌面下查 Wayland 连接、目标进程、实际包和业务结果，拒绝宿主 X11 截图、只启动或只 SSH 的证据。
5. 先核 Counter 和 Notes，再按依赖逐款实跑。隔离写层、已知可用包和坏候选分开。原盘不写，私有临时账户及交互凭据不入报告。退出后回查 QMP、服务、客户端、监听、写层和用户数据，保留恢复路径。

### 规范增量

SD-01 · 拟补 `docs/guides/aunix-arm64-kvm.md` 和 `docs/specs/release/m35-linux-product-inventory.md` 的平台证据段，由 Counter 可行性扩至具名来宾目标与业务证据。保留 ARM64 实验边界及 x86-64 安装验收合同。关联 AC-01～03。

**路线交接**　按 S5b-K 交 [1420](../../../auto-lang/docs/plans/1420-m35-joint-milestone-signoff.md) 单独核验，回交 ARM64 加载债实际状态。引入新产品版本时只撤回并重验受影响结论。 由排期维护者更新 S5b 分工与采用版本，产品计划不并发改联合排期。Windows/x86-64 与 Aunix/x86-64 均由 Win 集中验收，不作为本案归档条件。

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

- [ ] T-01 · work · 与 OS-110 并行，按指南复核来源、工具与 20 格范围，登记环境和交互授权状态。V-01，AC-01。
- [ ] T-02 · work · 接 T-01，在 `scripts/probe_arm64_guest.py` 及既有指南路径复现 KVM 与桌面基准。V-01～03，AC-01。
- [ ] T-03 · work · 接 T-02，扩展 `scripts/prepare_arm64_guest.py`、实验配置和 `tests/test_arm64_guest.py`，完成目标制备、包拒绝和 来宾装载对照。V-02、03，AC-01。
- [ ] T-04 · work · 接 T-03 与四份 Linux 交付，核候选变化并在获准场次完成真实多应用矩阵。V-03、04，AC-02。
- [ ] T-05 · work · 接 T-04，演练坏件、断线与恢复，交 S5b-K 逐格结论。V-05，AC-03。
- [ ] T-06 · review · 接 T-01～05，独立复核 AC-01～03 与 §6 全部正反例，查遗漏、告警、回收及规范影响，填写 §9 与影响字段。AC-04。
- [ ] T-07 · merge · 接 T-06 通过，核冻结差额及必要复验，落实 §5，新增 `docs/reports/plan-111.md`，交接并归档至 `docs/plans/archive/`。核材料与进程归属，按仓规清理，专树先过 wt-guard。AC-05。

## 9. 复审记录

2026-12-22 · stage: new · PLAN-111 r1 · outcome: pass · 仅规划 · next: work（待执行授权）。以首次提交本案完整 r1 正文的 auto-os 主线版本 §1～8 为规划基准。所有任务和实测均未启动，无复审或签收结论。

## 10. 待澄清事项

由 OS 负责人先核私有工具可用性与目标闭包。需 VT8、greeter 登录或临时设密时由用户在相应场次授权，未授权仅推进可独立部分。若受支持模式存在争议，产品与 OS 负责人交依据并请求范围裁定。无授权或缺件保持未验，不将 Counter 判作五款通过。
