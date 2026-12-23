---
plan_id: PLAN-112
status: archived
feature_name: "M3.5 S5b · Spark Linux 与 Aunix ARM64 首发应用集中复验"
author: [Codex]
created_at: 2026-12-23
updated_at: 2026-12-24
plan_revision: 1
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release, auto-os/shell]
current_step: 8
total_steps: 8
---

# PLAN-112 · M3.5 S5b · Spark Linux 与 Aunix ARM64 首发应用集中复验

## 0. 变更摘要

2026-12-23 用户指定将两项集中复验合为一案。本轮仅授权规划。按 S5b 与 S5b-K 分别记录 Linux/ARM64 与 Aunix/ARM64 的实际结论，交 Win 牵头的 [1420](../../../auto-lang/docs/plans/1420-m35-joint-milestone-signoff.md)。

## 1. 目标

按统一选定的产品和工具源码，核实五款应用在两种 ARM64 环境中的真实业务、错误拒绝、重开、退出与恢复。复验 [1445](../../../auto-lang/docs/plans/1445-m35-spark-explorer-aac-term-repairs.md) 的产品改动和历史缺口，识别可以复用的同版结果。AAC 固定组由 1445 交付，本案仅引用实际结果。

## 2. 架构方案

| 环境 | 执行方式 | 交接内容 |
|---|---|---|
| Spark Linux/ARM64 | 私有 Xvfb、AV 开发工具和 A2R 开发包，独立窗及 RQ 宿主 | 五款 × 四模式共 20 格，窗口与业务分列，关联 OS-105 原行 |
| Spark → Aunix/ARM64 | 宿主目标编译、隔离 KVM/QEMU、COSMIC 原生 Wayland、目标包和配套服务 | 另列 20 格适用性、来宾交互及恢复，Counter 单列 |

同版要求来源和行为预期可追溯。两种目标的解释器、库闭包、包与实际加载件各自登记。Win 负责 Windows/x86-64 和 Aunix/x86-64，含安装态与 H4。Spark 可以在本机完成本案和归档。本案不改 M3 冻结件，不制作正式 ARM64 发行镜像。

## 3. 技术栈

Python 3、Git、AV、A2R、X11/Xvfb、RQ、QMP、KVM/QEMU、Nix、COSMIC/Wayland、ELF、PTY。复用 [窗口入口](../../scripts/verify_spark_windows.py)、[业务探针](../../scripts/spark_window_probes.py)、[来宾指南](../guides/aunix-arm64-kvm.md)和 [S5b-K 校验器](../../scripts/reconcile_s5bk.py)。

## 4. 需求分析与背景调查

- [Design 83](../../../auto-lang/docs/design/83-spark-native-linux-and-arm64.md)、[S5b](../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#s5b)、[联合排期](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#spark)、[首发范围](../specs/release/m3-release-app-scope.md)、[窗口回执](../specs/release/spark-window-validation.md)和[清单规范](../specs/release/m35-linux-product-inventory.md)限定范围。规划基面 `auto-os/main@a8b6597`。
- [OS-105 原台账](../reports/plan-105-spark-ledger.json) 146 行中 48 已验。其余 98 行保留原判，首发 9 行逐一核对，非首发 89 行（6 失败、1 阻塞、82 未验）在 M8 完成后处理。Term、Notes 与来宾验收另外核对。
- [OS-110](../reports/plan-110.md) 窗口层 16/20，Notes、Explorer 四个 A2R 格未启动，AutoTerm 三窗目录探针各缺两项。[UI-287](../../../auto-ui/docs/reports/plan-287.md) 已交离线发射和构建。按采用版补 Linux 实窗。对照 [Launcher-006](../../../auto-launcher/docs/reports/plan-006.md)、[Config-019](../../../auto-os-config/docs/reports/plan-019.md)、[Notes-010](../../../auto-notes/docs/reports/plan-010.md) 逐项判断复用。
- [Explorer-018](../../../auto-explorer/docs/reports/plan-018.md) 第 64、66 行未闭，第 70 行有间歇失败。其实施版及 OS-111 的 `ab06af1` 与 `02d8886` 有双窗格、大目录等源码差异。复核 015～017 的实际采用范围。AutoTerm 在 `e9f63d0` 后有来宾目录正例，Linux 三窗和侧车替换由 1445 先定向验证。
- [OS-111 §4～6](../reports/plan-111.md) 和[原矩阵](../reports/plan-111-s5bk-matrix.json)记载 10 个 A2R 格通过、10 个 AV 开发轨格排除。保留原结论。来宾 Notes 中文新增保存与重开、Explorer 双击打开与冲突、Config 页面内 PTY 证据不完整。窄窗换行和 `desktop_interaction: unverified` 需另核。原材料已清理，按指南重建。

## 5. 详细设计

### 5.1 选版与复用

T-01 按仓、提交、锁、工具特性、输入、目标、模式和业务动作建立候选表，记录预期、程序与服务摘要、实际进程、变更影响、原始来源、责任方和回退。核 gitlink 与应用独立仓、auto-todo、auto-get、auto-parser、UI、语言与制包工具。可接收 1420 T-01 的初步清单，未收到时由 Spark 先建立并回传，避免互等。

T-02、03 可先准备工具和基准。L、G 分别位于本轮独占目录的 linux、guest 子目录。收到 1445 T-05 候选后，两端分别执行 T-04、05。T-06 以 1445 T-07 交付版本复核。变基或换工具后须按消费路径证明等价，无依据则撤回对应格并重测。列原命令、输入、结果与复用理由。新增、旧失败、原未验与受影响业务必须实跑。共享键鼠、图形设备和高负载任务错峰，显示、端口、配置、写层与产物隔离。

### 5.2 业务判据

| 产品 | Linux 重点 | 每个适用环境分别验证 |
|---|---|---|
| Notes | 对照 NOTES-010，补 A2R 两窗 | 真实控件新建中文笔记、保存、退出重开读回，拒写保稿、恢复重试，核数据库与界面 |
| Explorer | 64、66、70 行和 68 对照，重点 AV 真输入与 RQ 稳定性 | 中文路径，双击和 Enter 的关联接收，复制、同名拒绝、不可写保护、恢复重开，核参数及文件内容 |
| AutoTerm | AV 独立与 A2R 两窗复验目录，另核 AV-RQ | 默认 shell、中文空格目录、输入回显、调整尺寸、中断、非零退出、库映射和 PTY 清退 |
| Launcher | 75、77、79 行和 72 对照 | 回车启动、真实回执归属、再激活聚焦和去重、坏入口拒绝、断连恢复，区分开发目录与安装菜单 |
| Config | 141、143、145 行和 139 对照 | 新用户保存读回、拒写、异常恢复和双根隔离，从设置页打开内嵌终端，核输入、回显、关闭与 PTY 回收，查窄窗可达性 |

逐格记录适用性、窗口、业务子项、退出和恢复。首帧、脚本通道、后端 HTTP、独立 Term 和 Counter 仅证明各自观测到的动作。来宾无 AV 工具链，按 [B01](../../../auto-ui/docs/specs/runtime/linux-entry-and-packaging-decision.md) 核原排除依据，保留 10 格和分母。不得将 40 个候选组合写成 40 格通过。

### 5.3 交付边界

拟在 `docs/reports/plan-112.md` 分平台列版本、命令和退出码、预期与实测、覆盖、首败、恢复、资源和两表摘要，所需复建输入折入报告或 §9。原 105、110、111 记录只读。验证器可按现行合同修正观测和反控。产品问题交责任仓，1445 在途时回对应步骤，若已归档则登记新缺口，保留原案终态。

### 规范增量

本案只复核既有业务、窗口与来宾合同，未计划改变产品接口或证据格式，无 SD 项。如需改变合同，列明差额和责任人，先核范围再推进。报告、债务和排期更新分别交 OS 和路线维护人。

## 6. 测试设计

均为待执行项。命令从相应责任仓运行，参数取 T-01 的真实候选和本轮绝对路径。分别记录准备、构建、发现、执行、回收和总耗时、用例数、子项结果、首次失败及重放。脚本中若仍写死历史计划路径，先在本案专树提供等价隔离入口并验证约束，禁止把结果写回历史目录。

### V-01 · 清单与版本

按 [OS-110 §1](../reports/plan-110.md) 从 `scripts/spark_windows/scenes.json` 取应用与依赖。逐仓 `git diff --name-status "$BASE" "$CANDIDATE"`，核锁、工具二进制来源、gitlink 及实际消费路径。`python3 -B scripts/verify_spark_windows.py prepare --out "$L/sources" --repo "$NAME=$CLONE" --at "$NAME=$SHA"` 的最后两个参数按仓重复。仅凭同名包或主线新旧判断的复用应被拒绝。重复格、漏格、另一个目标的收据和不明脚本来源均为负例。

### V-02 · Linux 制备与窗口

`L` 为 Linux 轮次目录，`T` 含绑定版本的 auto、auto-ui-tool、emit-aunix-a2r-app。按 OS-110 的制备约定为每款使用独立工作区和 target。命令示例取 A2R；AV 模式去掉 `--package` 并按场景提供工具与环境。检查各应用实际 emitter，保留 auto 首败与显式 rust-ui 的差异。

```bash
python3 -B -m unittest discover -s scripts/tests -p 'test_verify_spark_windows.py' -v
python3 -B scripts/verify_spark_windows.py package --sources "$L/sources" --tools "$T" --entry "$ID" --workspace "$WORK" --target-dir "$TARGET" --out "$L/packages"
python3 -B scripts/verify_spark_windows.py run --root "$L/run" --entry "$ID" --mode "$MODE" --sources "$L/sources" --tools "$T" --package "$L/packages"
python3 -B scripts/verify_spark_windows.py check --root "$L/run"
```

查真实 ELF、进程树、首帧、RQ 采纳、退出、私有监听和清退。错端点、错包、空执行、只留首帧或干扰无关监听必须被识别。程序实际退出与业务动作成功分栏。

### V-03 · Linux 业务

分别以 `python3 -B` 运行下列应用入口，专用磁盘根与显示按轮次隔离。核真实窗口动作和落盘证据，按 §5.2 逐项复算。

- Notes 使用 `tests/basic/verify_spark_notes.py --out "$OUT" --mode xdg` 及 override 作对照，再按 [NOTES-010](../../../auto-notes/docs/reports/plan-010.md) 做真窗保存与拒写。旧目录、空白窗和仅数据库初始化均不得作正例。
- Explorer 使用 `tests/verify_spark_files.py --root "$ROOT" --mode "$CASE" --track "$TRACK" --render-mode "$WINDOW"`，沿 1445 V-02 核四窗和错窗、断线、伪造接收记录。逐次保留原间歇用例结果。
- AutoTerm 按 1445 V-04、05 复核，给 V-02 的 run 加 `--probe term --probe-arg "$OUT" --env "AUTOTERM_CWD=$OUT/中文 目录"`，事先建目录，核 `pwd`、Ctrl+C、退出 37 和实载库。良包、替换、删除、恢复分别记录。
- Launcher 用 `tests/verify_spark_launcher.py --root "$ROOT" --catalog "$CATALOG" --mode all` 核回执、聚焦与拒绝。Config 用 `tests/verify_spark_settings.py --root "$ROOT" --mode "$MODE"` 核 backend-only 和四窗，错根写入、后端断连、恢复重开与页面内 PTY 分列。

### V-04 · KVM 与目标制备

按[指南](../guides/aunix-arm64-kvm.md)在独立的 0700 目录设置 `ARM64_GUEST_SCOPE="$G"` 并导出，准备 tools、home、root-nix、tmp、只读发行源和私有运行依赖。核 `scripts/probe_arm64_guest.py` 与 `scripts/reconcile_s5bk.py` 的发行提交 `1097f41c`、flake.lock 和 `experiments/aunix-arm64/`。基准变更需解释差异并重建相应证据。按 OS-111 §9 重建目标 SDK、服务、侧车及清单，核三元组、解释器、动态库闭包和 ELF 摘要。`F` 为 G 的直接子目录，`MANIFEST` 为本轮目标包清单。

```bash
export ARM64_GUEST_SCOPE="$G"
python3 -B -m unittest discover -s tests -p 'test_arm64_guest.py' -v
bash scripts/arm64_private.sh check --out "$G/check"
bash scripts/arm64_private.sh kvm --out "$G/kvm"
python3 -B scripts/prepare_arm64_guest.py --out "$F" --app-bundle-manifest "$MANIFEST"
python3 -B scripts/prepare_arm64_guest.py --out "$F" --app-bundle-manifest "$MANIFEST" --verify
```

按指南用已核私有 Nix 环境构建来宾并保留导出的 `SOURCE_SHA` 和 `BUNDLE`。核 QMP 加速状态、Counter、原盘摘要与独立写层。错误架构、摘要、宿主开发 ELF 误作目标件、错配侧车均不得获准。禁止修改宿主服务、Nix 信任或原盘。

### V-05 · Wayland 真实业务与恢复

在获准的图形场次运行 `bash scripts/arm64_private.sh run --profile cosmic --bundle "$BUNDLE" --source-sha256 "$SOURCE_SHA" --out "$G/desktop-01"`。来宾无网络、无宿主目录共享。核 `os111-session.sh`、Wayland 连接、进程、实际加载包与服务，执行 §5.2。首轮和恢复轮用独立写层，演练拒绝、断开 RQ、重连、坏件撤换、应用重开及关机。保留观察到的输入和持久化值，宿主 X11 截图、仅 SSH、仅自动探针默认字段不得证明来宾交互。核回收与原盘不变，不记录登录凭据。

### V-06 · 对账和反控

用 `python3 -B scripts/reconcile_s5bk.py --matrix "$MATRIX" --expected-tools "$TOOLS_JSON" --bundle-manifest "$MANIFEST"` 核本轮来宾 20 格。校验器允许记录 fail、blocked 和 unverified，退出 0 仅说明表结构和来源校验成立。另核两表各 20 个唯一组合及每格子项。对副本逐一删除格、重复格、换工具和库摘要、调换宿主和来宾证据、将缺业务项写为通过，结构检查或逐项审计必须定位并拒绝。核首发 9 行与延期 89 行无交叉，不改写历史分母。

## 7. 验收标准

- AC-01 · work · 采用版和历史差异可复算，复用有依据，工具、实际包、服务、库与恢复版本均可对应。
- AC-02 · work · Linux 20 格及首发 9 行逐项可追溯，Notes、Explorer、Term 的旧失败或未验项目已按选定版本核实，四窗业务与对照有独立依据。
- AC-03 · work · 来宾 20 格适用性明确，所有适用业务均有原生 Wayland 证据，三项原遗漏有结果，坏件拒绝、重连、重开与回收成立。
- AC-04 · work · 必验项具备同版通过证据或明确范围裁定。缺件、未执行、失败和排除分开。任何未决必验项保持待验并交责任方，禁止用计数抵扣。
- AC-05 · review · 独立核验 V-01～06 与反控，追查首败和重放、误用其他平台及清理风险，记录影响字段。
- AC-06 · merge · 冻结差额、复验并集、报告、交接和受控清理完成。无需等待 Win 的复验或 1420 签字。

## 8. 执行步骤

获授权后从 `auto-os/main` 建 `~/autostack/.wt/os-112/auto-os`、分支 `plan-112-dev`，主线留计划簿记。登记 `~/autostack/plan-artifacts/plan-112/auto-os/<round>/`，L 与 G 分目录。产品仓只读，尊重其他计划的专树和桌面适配现场。

- [x] T-01 · work · 对照 §4 和 `scripts/spark_windows/scenes.json` 建候选、适用性、授权和换版清单；可与 1445、1420 的准备并行。V-01，AC-01。
- [x] T-02 · work · 接 T-01，按 OS-110 准备 Linux 工具、负例和窗口环境，核产品驱动，先跑不受换版影响的基准。V-01～03，AC-01。
- [x] T-03 · work · 接 T-01，恢复私有工具与 KVM、Counter、发行源和装配链，与 T-02 并行。V-04，AC-01。
- [x] T-04 · work · 接 T-02 和 1445 T-05 候选，交 Linux 20 格与首发业务明细，补齐受影响的产品路径。V-01～03，AC-02。
- [x] T-05 · work · 接 T-03 和同一候选，制备目标包，在授权场次交来宾 20 格、三项补证和恢复结果；与 T-04 依资源错峰。V-04、05，AC-03。
- [x] T-06 · work · 接 T-04、05 和 1445 T-07 交付，核最终提交和差额，重验受影响项，逐格对账并试拒错误回执。V-01～06，AC-01～04。
- [x] T-07 · review · 接 T-06，独立追查两端证据、输入和反控，在 §9 写复审结论及适用限制。V-01～06，AC-05。
- [x] T-08 · merge · 接 T-07 通过，核冻结差额和必要并集，形成报告，交 1420 T-04 并归档至 `docs/plans/archive/`。核进程、挂载、写层、材料与保留登记，专树先过 wt-guard。V-06，AC-06。

## 9. 复审记录

2026-12-23 · stage: new · PLAN-112 r1 · outcome: pass · next: work（待实施授权）。取号提交 `b4cc90e`。以首次完整提交的 r1 §1～8 为规划基准。本次未制包、启动来宾、操作桌面或签收任何格。

### 2026-12-23 · stage: work · PLAN-112 r1 · T-01 完成 · outcome: pass · next: T-02 / T-03

- **专树与材料登记**：专树 `/home/zpm/autostack/.wt/os-112/auto-os`，分支 `plan-112-dev`，基线 `auto-os/main@9a1f76e6ccdb19efe99e7941eec910f4a0838ae9`（0 符号链接）；主检出 `/home/zpm/autostack/auto-os`（`spark-desktop-parity` 4 个在途改动）未触碰。材料登记于 `plan-artifacts/.retention/policy.json`，目录 `R=/home/zpm/autostack/plan-artifacts/plan-112/auto-os/r1`（`linux/` 与 `0700 guest/` 分离）。
- **清单与账本核验（V-01）**：
  - `m35_linux_inventory.py build/verify` 通过：29 入口 / 28 产品 / 5 首发（`已核入口: 1`, `未检出: 28`，无子模块检出的专树预期结果）。
  - `plan-105-spark-ledger.json`（只读）146 行 = 48 已验 + 98 未闭；首发 9 行 `[64, 66, 70, 75, 77, 79, 141, 143, 145]` 与 M8 后 89 行（82 未验 + 6 失败 + 1 阻塞）零交叉。
  - 硬编码检查：`arm64_private.sh` 与 `probe_arm64_guest.py` 默认指向 `plan-103/auto-os` 但可通过 `ARM64_GUEST_SCOPE` 覆盖；`verify_spark_windows.py` 全走显式路径参数。
- **候选快照与 `$R/candidate-manifest.json`**：
  - 7 个应用/兄弟源码已按精确提交由 `verify_spark_windows.py prepare` 导出至 `$R/linux/sources`（0 符号链接）：`auto-notes@4e3d47e302b6`、`auto-todo@6333ada05566`、`auto-explorer@02d8886b3f6b`、`auto-get@0b49579e97f0`、`auto-term@80aabc183585`、`auto-launcher@ca9de3b285b4`、`auto-os-config@ebdc161c348c`。
  - 工具基线：`auto-lang@e20293713ee9`（master）、`auto-ui@ff0320eb8a88`（master；注 `.wt/ui-288/auto-ui` 在途 `PLAN-288`）、`auto-man@ab21959abd06`（master）、`auto-web@f5ea2536d59e`（master）、`auto-down@c4c9e89cad5e`（master）、`auto-parser@cbd94fc77c78`（main）。
  - 跨案状态：`PLAN-1445` 仍为 `drafting 0/8`（`e20293713`）；`PLAN-1420` 仍为 `drafting 0/8`（r4）。
- **适用性与复用划分**：Linux 20 格全部适用（`015-notes`/`028-launcher`/`os-config` 在 T-02 跑基准；`027-file-manager`/`auto-term` 等 `1445 T-05/T-07`）；Aunix/ARM64 来宾 10 个 A2R 格适用、10 个 AV 开发轨格依 B01/`NO_RUSTC` 排除；Counter 单列并在 T-03 重建。
- **宿主与授权**：`aarch64` / `6.11.0-1014-nvidia`，`/dev/kvm` 可读写，`DISPLAY=:1`，`XAUTHORITY=/run/user/1001/gdm/Xauthority`；用户已通过 `/goal 完成计划OS-112` 授权，临时口令不落日志或截图。

### 2026-12-23 · stage: work · PLAN-112 r1 · T-02 完成 · outcome: pass（附 `028-launcher` AV 真回归发现）· next: T-03 收尾

- **工具制备（debug profile，干净 `git archive` 导出，0 符号链接）**：
  - `auto`（`auto-man@ab21959abd06`）：`ab6ce7f28c0bd3fc1becc51094a0a845af905bcd9cddf95e3d6a35dc6f6ed523`（`85.087s`；`quinn 0.11.12` 未缓存，去掉 `--offline` 构建）。
  - `auto-ui-tool`（`auto-ui@ff0320eb8a88`，`--features linux-x11`）：`bc7f021c0adbe42134cb94073222ad5c211643ad3116cd8a270cdca7c1d28f34`。
  - `emit-aunix-a2r-app`（同批构建）：`d8c824ec6e415704c36c15e8fcdfca3a58c7fa919fed0e6b588c908dd3160bea`（合计 `96.926s`）。
  - 均为 `ELF64 AArch64`。
- **A2R 封装与 `emitter` 核对（V-02）**：
  - `015-notes`（`auto` 选 `rust-ui`）：`rc=0`，`147.841s`，`elf_sha256=884d67d1ecc0d54fb2ce2b218d3709079d5f6df188d3e682d168a286fe37b64d`。
  - `os-config`（`auto` 选 `rust-ui`）：`rc=0`，`109.197s`，`elf_sha256=4102af12919c581228c70bb4929a1e3020f6a4f7a4d75ab893c52459041a3634`。
  - `028-launcher`：`--emitter auto` 首败留证于 `$L/pkg-ws-028-launcher.log`（`verify.ownership-required: let cannot implicitly transfer ownership of l1`）；在 `scripts/spark_windows/scenes.json` 显式补 `"emitter": "rust-ui"`（`605e43c`）后封装成功：`rc=0`，`51.316s`，`elf_sha256=6b4aeff0c2e2623996ed6d72204cce85f91b15540d555ca35063439cf4e7b1bc`。
- **Linux 窗口层基准 12/12 PASS（`$L/run-baseline-12`，`check rc=0`）**：
  - 首轮缺 `AUTO_LANG_ROOT`/`AUTO_WEB_ROOT` 导致的双树 `auto-web-contract` 冲突留证于 `$L/run-attempt1-dual-tree/`。
  - `015-notes`：`av-ind`（`ff=105154ms`）、`av-rq`（`ff=87187ms`, `adopted=True`）、`a2r-ind`（`ff=6207ms`）、`a2r-rq`（`ff=6491ms`, `adopted=True`）。
  - `os-config`：`av-ind`（`ff=13621ms`）、`av-rq`（`ff=13447ms`, `adopted=True`）、`a2r-ind`（`ff=5646ms`）、`a2r-rq`（`ff=5743ms`, `adopted=True`）。
  - `028-launcher`：`av-ind`（`ff=4781ms`）、`av-rq`（`ff=4911ms`, `adopted=True`）、`a2r-ind`（`ff=5371ms`）、`a2r-rq`（`ff=5490ms`, `adopted=True`）。
- **验证器单测、负控与 TOCTOU 修复**：
  - `scripts/verify_spark_windows.py:537` 修复短路子进程退出引发的 `NoneType` 竞态（改用 `if pid in table: state["processes"].setdefault(pid, table[pid])`），并清理两条竞态遗留的 `auto-ui-tool` 孤儿 PID（`1816110`, `1830345`）。
  - `test_verify_spark_windows.py`：**13/13 OK**（改前 `18.418s`、`19.103s`；改后 `18.443s`）。
  - 真实回执负控（`$L/negatives.json`）：`valid_control` `rc=0`；`tampered_elf`、`duplicate_cell`、`empty_run`、`wrong_isa`、`fake_business` **5/5 拒绝 `rc=1`**。
- **三款不受 1445 影响应用业务基准（V-03）**：
  - **`os-config`（全 5/5 PASS）**：预建 debug `auto-os-config-back`（`33.861s`，server `d5aca37b…`，cdylib `d8d8d64d…`）与 `libautoterm_core.so`（`5.372s`，`34b7e2c1…`）；`test_verify_spark_settings.py` **9/9 OK**（`0.073s`）；`backend-only` `rc=0`（`0.788s`）、`av-independent`（Row 139）`rc=0`（`220.831s`）、`av-rq`（Row 141）`rc=0`（`194.994s`）、`a2r-independent`（Row 143）`rc=0`（`35.703s`）、`a2r-rq`（Row 145）`rc=0`（`82.145s`）。
  - **`015-notes`（全 6/6 服务/根/冲突 + A2R 中文真窗 PASS）**：预建 debug `auto-notes-5b6f4a03-back`（`42.67s`，`ec1512e8…`）；`test_spark_notes.py` **6/6 OK**（`0.102s`）；`override`（`0.478s`）、`xdg`（`0.429s`）、`roots`（`0.593s`）、`revision`（`0.233s`）、`lock`（`5.237s`）、`attachment`（`0.338s`）均 `rc=0`。UI-287 `a2r-independent` 中文真窗（Xvfb `:127`，`19.12s`）：新建 `('n-1',1)` → 中文保存 `('n-1',2,'中文测试','第一段内容')` → `0555/0444` 拒写保稿（`Save failed. Retry or discard.`，`sha_same=True`）→ 恢复重试 `('n-1',3,'中文测试','第一段内容-拒写保护')` → 重开新 PID（`1945815→1946290`）界面与库读回一致；`a2r-rq` 采纳并渲染 `备忘录` 1..3、`HostLost revision=3` 干净退出。
  - **`028-launcher`（A2R 2/2 + 负控 PASS；发现 AV 真回归）**：`a2r-independent`（Row 77）`rc=0`（`62.793s`）、`a2r-rq`（Row 79）`rc=0`（`91.100s`）、`negative-controls` `rc=0`（`19.402s`）。**真实回归发现（open，待路由 `auto-launcher` / `PLAN-1445`）**：`v01`（`7.712s`）、`av-independent`（Row 72，`22.442s`）、`av-rq`（Row 75，`22.104s`）均败于同一处 `auto-launcher@447cab0`（`src/front/app.at:1861`）调用 `process.spawn(...)`：`no local named 'process' in scope; numeric receiver has no method 'spawn' in this profile`。本案未修改产品仓，Row 72/75 如实维持待修。

### 2026-12-24 · stage: work · PLAN-112 r1 · T-03 完成 · outcome: pass · next: T-04 / T-05（核对 `PLAN-1445` 候选）

- **私有工具与 KVM（V-04）**：
  - `test_arm64_guest.py`：**21/21 OK**（`0.924s`）。
  - Ubuntu Noble ARM64 三份 `InRelease` 通过 `gpgv`（`F6ECB3762474EDA9D21B7022871920D1991BC93C`），24 包通过 APT `SHA512SUMS` 并解包至 `$G/tools`。
  - `arm64_private.sh check`：`ok=true`（QEMU `8.2.2` `819ec102…`、`qemu-img` `a264dc2f…`、Nix `2.18.1` `65e2c7e9…`，与 OS-111 完全一致）；已写入 `$G/expected-tools.json`。
  - `arm64_private.sh kvm`：`ok=true`（`present=true, enabled=true`, `0.095s`）。
- **只读发行源**：`auto-os-distro` 通过 SSH 检出于 `$G/auto-os-distro`（detached `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`，0 符号链接，`16m21s`）；`flake.nix` `f3f05634…`、`flake.lock` `aef717f9…`、`modules/desktop-cosmic.nix` `72ffa04e…` 与锁定值完全一致。
- **`probe` 导出与三启基准**：`nix-probe-01`（36 文件，`source_sha256=09719f8c…`，`experiment=605e43c`）`--verify` 通过；`originalTarget=x86_64-linux`、`sparkProbe=aarch64-linux`；`/nix/store/0rg550rxzfsxjr1dxf4xnzvimv5n5syj-os103-probe`（`--option http2 false`，`2418s`）；`boot-probe-01` `ok=true`、`base_after=2fe21ec3…` 与基盘 `root.raw` 一致，三启均 `exit=0` / `0 loaded units listed.` / `aarch64` / `Linux 6.18.57`（`cold` `6.976s` `prev=empty`、`reopen` `6.225s` `prev=ac4647a6…`、`fresh` `6.410s` `prev=empty`，三枚不同 `boot_id`）。
- **目标 SDK 与 Counter 目标编译**：
  - 实现 `/nix/store/3rzr4d1wjiwhqr5smzbmh814y45dsjdx-os112-target-sdk.json`（`109s`，`gcc-wrapper-15.3.0`、`glibc-2.42-100`、`openssl-3.6.5`、`wayland-1.25.0`、`libxkbcommon-1.13.1`、`fontconfig-2.17.1`、`freetype-2.14.3`、`dbus-1.16.2`、`libglvnd-1.7.0`、`vulkan-loader-1.4.341.0`、`pkg-config-wrapper-0.29.2`）；编写 `$G/scripts/target_cargo.sh`，C+OpenSSL 探针输出 `os112-target OpenSSL 3.6.5 29 Sep 2026`。
  - 纯 Wayland `emit-aunix-a2r-app`（无 `linux-x11`，`87.999s`，`b7c68e58…`）预发射 `002-counter`（`checked-a2r`, `handlers=9`, `cells=3`, `texts=1`）；目标编译（debug，`72.369s`）并 `finalize`/`verify` 通过：`elf_sha256=3ca360501c59bc3172726fc0e29b7597db40eb7a1a4ee73607a8cbe0cd13373a`、`ELF64 AArch64`、`PT_INTERP=/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib/ld-linux-aarch64.so.1`、`DT_RUNPATH` 绑齐 10 库。
- **V-04 负控（`$G/v04-negatives.json`）**：`wrong_interp_host_elf`（`rc=1`, `leftover=False`）、`tampered_elf_sha`（`rc=1`, `leftover=False`）、`x86_64_target_verify`（`rc=1`, `unsupported arch aarch64`）**3/3 拒绝**。
- **`nix-counter-01` 与 COSMIC 预热构建**：导出并 `--verify` 通过（38 文件，`source_sha256=6a877264…`，`experiment=a72897c`）；`sparkCosmic`/`sparkBranding`/`sparkCatalog`/`sparkInput` 四套配置均求值通过；`packages.aarch64-linux.cosmic` 构建完成（`4527s`）：`/nix/store/jf1ar3xl5fd3lssylp82ihxwsl2girm4-os103-cosmic`（`root.raw` `ae3b900384e35cbd0fd295ddd5c6a35e6b806481f7b6e5b3c4ed072da74cfec1`）。

### 2026-12-24 · stage: work · PLAN-112 r1 · 独立 Counter COSMIC Wayland 来宾复验（`desktop-counter-02`）· outcome: pass · next: 等待 `PLAN-1445` T-05 候选以启动 T-04 / T-05

- **来宾与基盘**：`bundle=/nix/store/jf1ar3xl5fd3lssylp82ihxwsl2girm4-os103-cosmic`，`source_sha256=6a87726414a96fefd7a0c81a7408dd6b69f8cbf7526cac52057f25c5028972df`，`profile=cosmic`，KVM `present=true, enabled=true`，witness `OS103 5e897c9c98dbbafbb38e8131`（`aarch64`, `Linux 6.18.57`, `0 loaded units listed.`）；无网络、无宿主目录共享。
- **原生 Wayland 交互**：`cosmic-comp-1.2.0`、`wl_compositor v5`、`xdg_wm_base v7`、`wl_seat v9`；未封装目标件 `/etc/os111/raw/bin/autonix-counter`（`elf_sha256=3ca360501c59bc3172726fc0e29b7597db40eb7a1a4ee73607a8cbe0cd13373a`）经真实键盘交互核验 `Counter: 0`（`10-counter-live.png`）→ `Counter: 2`（`Up`×2，`11-counter-two.png`）→ `Counter: 0`（`Down`×2，`12-counter-zero.png`）→ `Super+Q` 关闭并重开 `Counter: 0`（`13-counter-reopen.png`），进程退出 `[1]+ Done`（`14-session-rc.png`）。
- **关机与回收**：首次 `send-key` 丢键留证（`15-poweroff.png`），改用显式 QMP `input-send-event` 发送 `sync && systemctl poweroff` 后 2.5s 正常关机；`result.json`：`ok=true`、`exit=0`、`reason=guest-shutdown`（`boot_seconds=8.760s`, `seconds=657.356s`）；`root.raw` 基盘 `base_after=ae3b900384e35cbd0fd295ddd5c6a35e6b806481f7b6e5b3c4ed072da74cfec1` 与运行前及独立 `sha256sum` 一致，零残留 QEMU 进程。已将显式 `input-send-event` 与 `Super+Alt+S` 关闭首启 Orca 逻辑固化至 `$G/scripts/qmp_guest_driver.py` 供 T-05 复用。

### 2026-12-24 · stage: work · PLAN-112 r1 · T-04 完成 · outcome: pass（附 2 项跨仓待修发现）· next: T-05（Aunix/ARM64 多应用目标制备与 COSMIC Wayland 复验）

- **采纳的 `PLAN-1445` 最终合入提交（`linux-r2`，零 symlink，工具按冻结提交重编，未复用脏树二进制）**：
  - 工具源：`auto-lang@78868e8867fb1dc9bdd90c4bb4f8c2351c3d24bb`（`Cargo.lock` `5808a67e99459d7142c40ace3ca1022b62340841a8e63e108ccb2b872d611c40`）、`auto-ui@ec3e7987d526f29f1348ca14fe99b1a96f8a294e`（含 `PLAN-288@2585acde` 与 `SD-03`；`Cargo.lock` `517efa18a6f5cd4a912ec4d60fb657d7ebe0ac74794099a6ed0407d2e44d5df2`）、`auto-man@ab21959abd06`、`auto-web@f5ea2536d59e`、`auto-down@c4c9e89cad5e`、`auto-parser@cbd94fc77c78`、`auto-get@0b49579e97f0`。
  - 应用源：`auto-explorer@73807229fa264ab7dd716a8212fb9543d1f07e24`、`auto-term@65a115a994ef5a5a55e8d1c25320a3b2ad55e6d8`（`Cargo.lock` `7fc636da91df3a0bcff49b56c0d2698bf6e719a86a358d04776daa6fcdeffb49`）、`auto-notes@4e3d47e302b6`、`auto-todo@6333ada05566ac695027a28d76051090da1025e6`、`auto-launcher@ca9de3b285b4`、`auto-os-config@ebdc161c348c`。
  - 引用 `PLAN-1445` AAC 结论：`cargo t auto-test-cases case-pilot` → **44/44 PASS**（`78868e886`，`run-_396emix/results.json`，Driver `8.524s`）。
  - 工具二进制（均 `ELF64 AArch64`，`--features linux-x11` 构建 `85.886s`）：`auto` `ab6ce7f2…`、`auto-ui-tool` `633560ed…`、`emit-aunix-a2r-app` `12439230…`。
- **验证器修正（`plan-112-dev`）**：`ecb3c97`（为含 `sidecar_lib` 应用在 `emit`/`finalize` 前构建并传 `--native-lib`）、`8b514e6`（Cargo JSON 流按 LF 切分）、`f285a5d`（`term` 中断探针识别 `fish` 使用 `$status`）、`cf00b26`（带交互 `--probe` 时去掉默认 `AUTO_UI_SCRIPT=10:close`）；`test_verify_spark_windows.py` **13/13 OK**（`17.999s`）。
- **5 款首发 A2R 封装（`$L2/packages`，全 `rust-ui`，`rc=0`）**：
  - `015-notes`（`117.251s`）：`elf=f833239b…`、`src=330c26a2…`、`manifest=fb189420…`
  - `027-file-manager`（`80.332s`）：`elf=c48b3347…`、`src=71c148c8…`、`manifest=778a05f3…`
  - `auto-term`（`95.278s`，`--native-lib` 密封）：`elf=a7c35711…`、`src=b2327e17…`、`manifest=62573063…`、`sidecar=e51535b6f83956afe29ab498385e96902fdee6cd44079517896f5760a26fe650`
  - `028-launcher`（`88.954s`）：`elf=1e5fce3d…`、`src=35aee787…`、`manifest=3383b479…`
  - `os-config`（`94.014s`）：`elf=46f731b7…`、`src=fd847522…`、`manifest=562f7ab0…`
- **Linux 20 格窗口矩阵（`$L2/run-20`）**：`verify_spark_windows.py check` → **`{"receipts": 20, "pass": 20, "fail": 0, "business": {"auto-term": "已验"}}`**。`auto-term` 三窗 `--probe term` 首败留存于 `run-20-attempt1-term/` 与 `run-20-attempt2-term-av/`；修复后 `av-independent`（`28.047s`）、`a2r-independent`（`37.520s`）、`a2r-rq`（`37.538s`）**3/3 × 13 项 `已验`**（含中文空格 `AUTOTERM_CWD`、`fish` 默认 shell、`resize`、`Ctrl+C INT_RC=130`、`exit 37`、零残留 PTY）。
- **V-03 首发应用业务复验**：
  - **`auto-term`**：`verify_term_031.py` **PASS**（`66.687s`，`v01`/`v02` `35 120`/`v03` `130`/`37`/clean/`v04` ind & rq）；`V-05` 侧车负控与恢复（`$L2/biz-term-sidecar/results.json`）**5/5 PASS**（`01_good` 映射 `e51535b6…`、`02_tampered_so` verify+direct `rc=1` 零映射/PTY、`03_missing_so` verify+direct `rc=1` 零映射/PTY、`04_env_override` direct `rc=1` 拒 `AUTOTERM_ENGINE_DLL`、`05_restore` `rc=0` 恢复）。
  - **`027-file-manager`（OS-105 第 64/66/70 行 + 68 对照，`$L2/biz-explorer`）**：首轮 **21/23 PASS**（`manifest-selftest`、`a2r-prepare`、A2R ind 3/3、**A2R rq 9/9 含 `a2r-rq-open` 6/6 连续 `29.03s–29.18s`**、AV rq `a2r-rq-open` 3/3 `32.08s–32.24s` + missing-opener + negatives、AV ind missing-opener + negatives）；两项 AV 首败（`logs/av-ind-open-receiver.json`、`logs/av-rq-files.json`）单次独立重放均 **PASS**（`41.328s` `double-click` 与 `124.661s`，`leftover=false`），同 `PLAN-1445` 复审备注 N-02 瞬态 AV 竞态。
  - **`015-notes`（`$L2/biz-notes`）**：`verify_spark_notes.py` `xdg`（`0.374s`）、`override`（`0.406s`）PASS；A2R `independent` 中文真窗（`submit` 保存）**PASS**（`n-1` rev 1→2 `'中文测试'/'第一段内容'` → `0444/0555` 拒写保稿 `sha_same=true, has_save_failed=true, has_retry=true` → 恢复重试 rev 3 `'拒写保护'` → 新 PID `3039272→3039459` 界面与 DB 读回一致）；`a2r-rq` 采纳首帧与 `HostLost rc=0` PASS。
  - **`028-launcher`（OS-105 第 72/75/77/79 行，`$L2/biz-launcher`）**：`a2r-independent`（第 77 行，`54.309s`）、`a2r-rq`（第 79 行，`55.295s`）、`negative-controls`（`18.613s`）**PASS**；**既知待修回归（open）**：`av-independent`（第 72 行，`19.861s`）与 `av-rq`（第 75 行，`19.583s`）仍败于 `auto-launcher@ca9de3b` `src/front/app.at:1861` `process.spawn(...)`（`no local named 'process' in scope; numeric receiver has no method 'spawn'`）。
  - **`os-config`（OS-105 第 139/141/143/145 行，`$L2/biz-config` 与短根 `$R/c2`）**：`backend-only`（`0.687s`）、`av-independent`（第 139 行，`128.944s`）、`av-rq`（第 141 行，`166.055s`）**PASS**；**新发现跨仓集成回归（open，源自 `PLAN-1445 SD-03`）**：未改动的 `auto-os-config@ebdc161` `verify_spark_settings.py` 在 `a2r-independent`（第 143 行，`44.094s`）与 `a2r-rq`（第 145 行，`67.359s`）均败于 `[term-engine] rejecting AUTOTERM_ENGINE_DLL override in packaged mode`（因 `engine.rs:906` 在 `<exe>/../package-manifest.json` 存在时无条件拒收 `AUTOTERM_ENGINE_DLL`，而 `os-config` 尚未随包密封 `libautoterm_core.so`）。**已做 `SD-03` 诊断正例（`$L2/biz-config-sd03-probe`）**：以 `--native-lib lib/libautoterm_core.so=...` 密封 `os-config`（`52.837s`, `elf=ac12938c…`）且**不设 `AUTOTERM_ENGINE_DLL`** 启动后，页面内 `New Session` 成功映射 `e51535b6…` 并拉起 PTY `[3046263, "/dev/pts/2"]`（`ok=true`），供 T-05 来宾制包采用。
- **清理**：已按 `/proc/<pid>/exe` 精确回收 11 个由验证器遗留的 `linux-r2` `auto-ui-tool` 孤儿进程，零残留。

### 2026-12-24 · stage: work · PLAN-112 r1 · T-05 完成 · outcome: pass（`os-config` 缺口已闭环；2 项来宾交互选择器边界如实单列）· next: T-06（对账与反控）

- **目标制备与 COSMIC 多应用镜像（Batch A）**：
  - 纯 Wayland `emit-aunix-a2r-app`（无 `linux-x11`）+ Nix `glibc-2.42-100` Target SDK（10 库 `DT_RUNPATH`，零 X11 `NEEDED`，`ELF64 AArch64`）制备全部 9 件目标产物，经 `$G/nix-apps-01` 导出并 `--verify` 通过（46 文件，`source_sha256=f4f83ee3fccb55d8e2254cf88c3f07b8d3609ea718ea6a37f6621d344fe0d7bd`，`experiment=c95d7ffd41f56cca6b2027ab5463e8ffe18db308`，`distro=1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`）。
  - 预热构建 COSMIC 镜像成功（`230.301s`）：`BUNDLE=/nix/store/y35n64x97pfjpsk8j8kyd6776khqwqlq-os103-cosmic`，`root.raw` `SHA-256=28c14bbb4fbd6a6822d0e833e973015b478c844e2dded4e397f1e573d1b86c20`。
  - 9 件目标 ELF 摘要：`015-notes` `9ed52ce2…`、`027-file-manager` `6bf49673…`、`auto-term` `dc13a5ca…`、`028-launcher` `75c49234…`、`os-config` `91b0f7b6…`、`counter` `f9e377c3…`、`auto-ui-tool` (`rqhost`) `3c273c00…`、`auto-os-config-back-server` `6f8e3297…`、`libautoterm_core.so` `2918e4b7b0d59392a0e46bbd19d82079eb4439c89c55ea53e5658eac50011cb7`（同时密封给 `auto-term` 与 `os-config`）。
- **4 轮隔离 COSMIC Wayland 来宾实跑（Batch B，均无网络、无宿主共享、独立写层、`base_after == 28c14bbb…`、零残留 QEMU）**：
  - `desktop-apps-01`（`ok=true`, `exit=0`, `boot=14.936s`, `862.007s`）：`NO_RUSTC`、`cosmic-comp-1.2.0`、`wl_compositor v5`、`xdg_wm_base v7`、`wl_seat v9`；首轮捕获 `counter`/`015-notes`/`027-file-manager`/`028-launcher` 实时原生 Wayland 截图；暴露两处测试脚本问题（未密封 `package-manifest.json` 致 `auto-term`/`os-config` 启动即退；`rq_sock` 缺 `.sock` 后缀）。
  - `desktop-apps-02`（`ok=true`, `exit=0`, `boot=13.595s`, `464.288s`，零丢键传 9532B `fb8ea8cfda4a`）：**全部 6 应用**（`counter`、`015-notes`、`027-file-manager`、`auto-term` 密封、`028-launcher`、`os-config` 密封）均通过 `.sock` RQ 采纳、`first frame`、杀 `rqhost` 触发 `exit=HostLost rc=0` 与新 `rqhost` 重连（raw 4 件 `os111-session rc=0`）；密封 `auto-term` `independent` 实载 `2918e4b7…` 并拉起 `/dev/pts/1` 后回收 `pty_after=null`；`015-notes` `ro_sha_same=true`、`reopen` `2711→2760`。
  - `desktop-apps-03`（`ok=true`, `exit=0`, `boot=12.228s`, `466.875s`，零丢键传 9936B `502fdb205564`）：修正 `verify_proc` 全量读取 `readelf -l`/`ss -xHnp` 后，`027-file-manager` (`pid=2218`)、`auto-term` (`pid=2271`, 密封)、`os-config` (`pid=2331`, 密封)、`028-launcher` (`pid=2393`) 全项 `ok=true`（`display_unset`/`wd_ok`/`sha_ok`/`aarch64`/`glibc242`/`conn_ok`）。**闭环 OS-111 遗留缺口 #3（`os-config` 页面内 AutoTerm PTY）**：密封 `pkg3-os-config`（**无 `AUTOTERM_ENGINE_DLL`、无 `LD_LIBRARY_PATH`**）联目标 `auto-os-config-back-server`，点开 `AutoTerm` → `New Session` 实载 `2918e4b7…`、拉起 PTY `[2385, "/dev/pts/1"]`，回显 `OS112_CFG_OK`，`stty1="24 80"` → `Resize` → `stty2="30 100"`，`Close` 后 `pty_after_close=null`，`root_b_untouched=true`。实时截图核验 `auto-term`（`06-progress.png`，中文空格目录 `~/proof/biz3/中 文 目录`、`82x20`）、`os-config` Desktop（`07-progress.png`，`低` 高亮）、`os-config` 内嵌 AutoTerm（`08-progress.png`）。
  - `desktop-apps-04`（`ok=true`, `exit=0`, `boot=11.456s`, `291.673s`，零丢键传 5368B `d6487222b44d`）：**V-05 坏件拒绝与恢复全 PASS（`v05=True`, `orphans=[]`）**：`x86-64 ELF`（`errno 8 Exec format error`）、篡改 `counter` ELF SHA 失配、密封 `auto-term` 5 步侧车闭环（`01_good` 映射 `2918e4b7…`+PTY → `02_tampered` `rc=1` 零映射/PTY → `03_missing` `rc=1` 零映射/PTY → `04_env` `rc=1` `rejecting AUTOTERM_ENGINE_DLL override in packaged mode` → `05_restore` 映射 `2918e4b7…`+PTY）、密封 `os-config` 侧车篡改与 `AUTOTERM_ENGINE_DLL` 拒收（2/2 `rc=1` 零映射/PTY）。
- **如实单列的来宾观察与边界（零伪造）**：
  - `015-notes` 来宾：启动/会话/SQLite `schema_v=3`/`ro_sha_same=true`/重开 `2230→2278`/RQ+`HostLost`+重连均 PASS；因首帧仅暴露搜索框 `input`（右侧 `+` 按钮在 480×320 窄窗被裁切），中文编辑保存/拒写重试/重开继续由 T-04 Spark Linux `$L2/biz-notes` 承接，来宾保持范围注记。
  - `027-file-manager` 来宾：启动/会话/`中文 目录` 与 `target`/`ro_dir` 列表渲染/RQ+`HostLost`（19 缓存位图 `rev 1..6`）+重连均 PASS；MCP 对行节点 `double_click`/`press` 未触发 `xdg-open`（`opened=""`），关联接收器与复制冲突继续由 T-04 Spark Linux `$L2/biz-explorer`（A2R RQ `a2r-rq-open` 6/6）承接。
  - `028-launcher` 来宾：启动/会话/点击 `Open launcher` 展开搜索与分类筛选/RQ+`HostLost`+重连均 PASS；`dev fixture · standalone mock registry` 模式下未展示临时 `.desktop` 条目。
  - 窄窗与视觉观察（原生 480×320 COSMIC 截图）：`015-notes` 右侧 `+` 裁切、`027-file-manager` 底栏 `10 个项目` 与 `类型` 轻微重叠、`028-launcher` 右侧 fixture 文案竖向折行、`os-config` 深色主题 `AutoTerm` 页 `New Session`/`Interrupt`/`Resize` 浅底浅字对比度偏低。

### 2026-12-24 · stage: work · PLAN-112 r1 · T-06 完成 · outcome: pass · next: T-07（独立终审）

- **`PLAN-1445` 最终交付核对**：已归档于 `auto-lang/docs/reports/plan-1445.md`（独立复审 `pass`，0 阻断 / 8 备注）；`auto-lang` `master` 在采纳的 `78868e8867fb` 之后仅新增 4 条文档提交（`31664b49b..e5ae770c9`）；`auto-ui` `master` `ec3e7987d526`、`auto-explorer` `main` `73807229fa26`、`auto-term` `main` `65a115a994ef` 与本轮 `$L2` / `nix-apps-01` 完全一致；`auto-os/main` 仍为 `9a1f76e6ccdb`；历史 `plan-105*`/`110*`/`111*` 零改动。
- **S5b-K 矩阵对账（`docs/reports/plan-112-s5bk-matrix.json`）**：`python3 -B scripts/reconcile_s5bk.py --matrix docs/reports/plan-112-s5bk-matrix.json --expected-tools "$G/expected-tools.json" --bundle-manifest "$G/nix-apps-01/os111-manifest.json"` → **`rc=0`**，`{"counts": {"blocked": 0, "excluded": 10, "fail": 0, "pass": 10, "unverified": 0}, "ok": true, "total_cells": 20}`；`counter_probe`、`v05_negative_controls`、`linux_s5b_cross_reference` 分列。
- **V-06 反控（`$G/v06-negatives.json`）**：**7/7 拒绝 `rc=1`**（`missing_cell`、`duplicate_cell`、`swapped_tool_sha`、`swapped_elf_sha`、`swapped_sidecar_sha`、`swapped_host_xvfb_evidence`、`missing_business_summary`）。
- **OS-105 台账核验（只读）**：`146 = 48 已验 + 9 首发 [64, 66, 70, 75, 77, 79, 141, 143, 145] + 89 M8 后（82 未验 + 6 失败 + 1 阻塞）`，**零交叉（`overlap=0`）**。

### 2026-12-24 · stage: review · PLAN-112 r1 · `final` 独立终审 · outcome: pass · next: T-08（报告、归档、合入与受控清理）

- **冻结 `reviewed_commit`**：`a25948ac81698c1c8466d1b3499fdf8545861362`（基线 `auto-os/main@9a1f76e6ccdb`）。
- **复审者**：独立只读复审子代理 `c3a1bd73-2e40-4051-8d9e-bf6aee68b8f0`。
- **结论**：**`pass`**（0 阻断 / 5 非阻断备注）；完整记录见 [plan-112-review.md](../../reviews/plan-112-review.md)。
- **影响项**：AC-01～05 通过，无 SD 项；2 项跨仓回归与 2 项来宾交互边界如实移交 `docs/reports/plan-112.md` 与 `PLAN-1420 T-04`。

### 2026-12-24 · stage: merge · PLAN-112 r1 · 报告与归档 · outcome: pass · next: 合入 `auto-os/main` 并执行受控清理

- 交付报告：[plan-112.md](../../reports/plan-112.md)（已折叠全部可复现版本、锁、工具/ELF/侧车/镜像摘要、两表 20 格、首败、5 条复审备注、2 项开放回归、2 项来宾边界与 `PLAN-1420 T-04` 交接清单）。
- 本计划已 `git mv` 归档至 `docs/plans/archive/112-m35-spark-arm64-joint-revalidation.md`（`status: archived`, `8/8` 完成）。

### 2026-12-24 · stage: merge · PLAN-112 r1 · `cleaned` 受控清理回执 · outcome: pass

- **已合入提交（`auto-os/main` FF-only）**：`636cc45fb3b95e2428513579b9a1431a25be7c72`（基线 `9a1f76e6ccdb`，冻结 `reviewed_commit` `a25948ac8169`）。
- **已核无残留进程/挂载/符号链接**：`plan-112` / `os-112` 零进程、零 `/proc/*/exe`、零挂载；专树与临时合入树均 `0` 符号链接。
- **已清理材料**：`/home/zpm/autostack/plan-artifacts/plan-112`（`599,473` 文件 / `263,175,493,425` 字节，无跟随外链删除）；`plan-artifacts/.retention/policy.json` 已移入 `deleted`（`plan: "OS-112"`, `deleted_at: "2026-12-24T06:56:14.793081+08:00"`, `holds: []`）。
- **已清理专树与分支**：`/home/zpm/autostack/.wt/os-112/auto-os`、`/home/zpm/autostack/.wt/os-112`、`plan-112-dev`、临时合入树 `/home/zpm/autostack/.wt/os-112-land`（脏主检出 `/home/zpm/autostack/auto-os` `spark-desktop-parity` 与 `/home/zpm/autostack/auto-ui` 未触碰）。
- **文档 SHA-256（清理前校验）**：`review=d6af1075eab079f0116e86842af99d7befc65232f9d852754805c19eeb02c6b4`、`report=17fe433985899d897af63fd0191edae0a503b9dcbee9391f6217a32c4fd1ba2d`。

## 10. 待澄清事项

T-01 由 OS 负责人核候选、工具可用性与先前证据范围。VT 切换、greeter 登录或临时设密按实际场次确认权限，缺授权时可继续独立工作。应用负责人提供适用性依据，扩大或缩减承诺由用户裁定。仍未确认的项目保持未验。
