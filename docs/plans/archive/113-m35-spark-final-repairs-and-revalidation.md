---
plan_id: PLAN-113
status: archived
feature_name: "M3.5 · Spark 首发应用最终修复与 ARM64 复验"
author: [Codex]
created_at: 2026-12-24
updated_at: 2026-12-24
plan_revision: 1
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release, auto-launcher/launcher, auto-os-config/settings]
current_step: 8
total_steps: 8
---

# PLAN-113 · M3.5 Spark 首发应用最终修复与 ARM64 复验

## 0. 变更摘要

r1 将 [OS-112 §6](../../reports/plan-112.md) 遗留的 Launcher AV、Config A2R 和来宾业务补验合为一案。首发 Explorer 固定使用 OS-112 实测源码，不跟随 Win 后续开发。已获授权完成实施、终审、交付与归档。归属 S5b，Win 由 [1420 T-04](../../../../auto-lang/docs/plans/archive/1420-m35-joint-milestone-signoff.md) 收件。

## 1. 目标

在 Spark 独立完成 Linux/ARM64 两项回归修复、KVM/QEMU Aunix/ARM64 下 Notes 与 Explorer 真实交互补验，以及采用版本和失败恢复对账。交付可复建的候选与分项证据。关窗、首帧、编译成功各自记录，不能替代业务通过。

## 2. 架构方案

| 工作线 | 负责人和边界 | 结果交给谁 |
|---|---|---|
| A · Launcher | auto-launcher 负责应用接线与验证，区分开发宿主和已安装入口 | T-05 核 Linux 第 72、75 行及 77、79 对照 |
| B · Config | auto-os-config 负责 A2R 验证入口，auto-os 负责随包构建和组合核对 | T-05 核 Linux 第 143、145 行及 139、141 对照 |
| C · Notes 与 Explorer | auto-os 负责来宾场景、输入、观察及版本锁定。两款应用按选定源只读 | T-05 分列两个应用的独立窗与 RQ、业务、恢复和限制 |

[未决项登记](../DEBTS.md#os113-final)由 OS 负责人跟踪。T-01 给出来源后，T-02、03、04 可并行。T-04 可先用冻结件建立基准，T-05 核 A/B 变化对目标包与共用工具的影响并补测。共享文件由 OS 负责人汇总。Win 可同时做 1420 的候选核查、x86-64 验证和 Config-020 收尾。OS-113 的本端验收、复审和归档不等待 Win 实跑或回签。

## 3. 技术栈

Git、Python 3、AV、A2R、私有 Xvfb/XTEST、RQHost、ELF、PTY、SQLite、Nix、KVM/QEMU、QMP、COSMIC 原生 Wayland。沿用 [窗口回执](../../specs/release/spark-window-validation.md)、[来宾指南](../../guides/aunix-arm64-kvm.md) 和 [ARM64 矩阵](../../reports/plan-112-s5bk-matrix.json)。

## 4. 需求分析与背景调查

- [Design 83 §1.1、§5.0、§5.3](../../../../auto-lang/docs/design/83-spark-native-linux-and-arm64.md)、[S5b](../../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#s5b)、[并行顺序](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#sequence) 规定两台主机、四个目标的分工。M3 的 `d06-r05`、D04 回退、1419 有条件签收及既有失败原样保留。
- [OS-105 逐行台账](../../reports/plan-105-spark-ledger.json) 共 146 行，48 已验、9 首发待验、89 非首发。其中 89 行（6 失败、1 阻塞、82 未验）在 [M8 完成后](../DEBTS.md#os105-after-m8) 处理。原台账只读。本案不重开 105、110～112 或 [1445](../../../../auto-lang/docs/reports/plan-1445.md)。
- [OS-112 §2～6](../../reports/plan-112.md) 的 Linux 窗口 20/20。首发 9 行中 64、66、70、77、79、141 有通过记录，75、143、145 仍失败。72 为原已验行的新回归，68、139 为另外的对照。来宾 10 格 A2R 通过、10 格 AV 按 B01 排除。Config 页面内 PTY 已补齐，不能据此推断 Linux 两个 A2R 模式通过。
- [Launcher-006](../../../../auto-launcher/docs/reports/plan-006.md) 和[宿主回执合同](../../../../auto-launcher/docs/specs/launcher/spark-desktop-activation.md) 有旧版通过记录。实测 `ca9de3b` 的 `src/front/app.at` 在已安装分支调用 `process.spawn`，AV 检查整个前端时缺少该绑定。运行时未进入此分支也会阻断开发窗。
- [Config-019](../../../../auto-os-config/docs/reports/plan-019.md) 与[设置合同](../../../../auto-os-config/docs/specs/spark-settings-persistence.md)要求保存、隔离和缺库拒绝可辨识。`ebdc161` 的 `tests/verify_spark_settings.py` 中 `prepare_a2r_package` 验已制备包，`WindowSession` 又写入 `AUTOTERM_ENGINE_DLL`。这与 [SD-03](../../../../auto-ui/docs/specs/runtime/linux-a2r-app-package.md) 和 `auto-lang/crates/auto-terminal-core/src/engine.rs` 的随包规则冲突。密封包无覆盖变量的单次正例只用于诊断。
- [Notes-010](../../../../auto-notes/docs/reports/plan-010.md)、[Explorer-018](../../../../auto-explorer/docs/reports/plan-018.md)、[OS-112 复审](../../reviews/plan-112-review.md) 界定业务判据。来宾 480×320 时 Notes 新增按钮被裁切，Explorer 行节点操作未触发 `xdg-open`。已有 Linux 成功记录只供对照。还需区分应用限制、输入路径和观测工具问题。

## 5. 详细设计

### 5.1 冻结 Explorer 与候选清单

沿用 [OS-112 §2](../../reports/plan-112.md) 的工具、源码、锁及已验证范围作为比较基准。OS-112 交付 `auto-os@bed56a4`，规划前 `main@7daa180`。逐仓记录完整提交、树、锁文件、构建特性、工具摘要、输入、包、实际进程与库、回退和差异。特别列出独立 Launcher、Config 与交接版组合指针 `7d20c1e`、`1afc719` 的差额。T-02/03 合入后以最终修复版重核。

**M3.5 的 Explorer 选版以源码树为准。** 两端使用下表第一行的源码。Win 可以照常推进主线。不得切换 Win 开发树、回退主分支、改写现有 Explorer gitlink，或把后续改进混入本轮。产品正式切换另行评估。

| 身份 | 版本与处理 |
|---|---|
| 实测源 | `73807229fa264ab7dd716a8212fb9543d1f07e24`，Git tree `7d3ba5c1a02163273057ecbefe93c50e91dc83dc`。含 1445 的受限打开修复 |
| 交接时组合 | `0afd1d5b93d35a4d8c59ec5e8194425cd3862d15`，tree `cfa863cad0f4cc6d63956429b1ed46a2ee8ec3f9`，另含 `b704293` 前端差异。仅作差异对照，后续 Win 提交也不自动采用 |
| 原对象不可取时 | 在专用干净副本从 `02d8886b3f6b41d9ef6dea77b3c30d1a276f9a9a` 复建，只应用 `43ec914d56e289c242d76f1aa524760c12eb8357..0afd1d5b93d35a4d8c59ec5e8194425cd3862d15` 的完整补丁。见 `git -C auto-os show -s bed56a4` |

先核原提交的 `^{tree}`，若对象不可用，按 V-01 得到等价树。在隔离副本中为该树创建仅供本轮 `prepare --at` 解析的本地提交，记录原名、映射提交、父提交、树和补丁摘要。实际导出文件、包和加载件另验，不能冒称原提交或复用原包摘要。无法复建、包实际取自其他版本或需修改冻结应用时，本项保持阻塞并交负责人裁定，其他线可继续。

### 5.2 修复和补验边界

- **A**　跟踪 `src/front/app.at` 从目录选择、`.Launch` 到 `__desktop_cmd`、`launch_seq`、`LaunchResult` 和 `CommitRecent`。优先在应用已有构建分界或宿主适配层隔离仅安装态使用的能力，使 AV 可检查且保持真实宿主回执。保留安装态的目录校验、清单参数、失败反馈和 A2R 能力。不得删安装路径、默认成功、用模拟进程代替回执，或给 AV 开放通用进程启动。若现有接线不足，先记录最小反例和所需合同变化。
- **B**　核 `scripts/verify_spark_windows.py` 的 `package` 与 `scripts/spark_windows/scenes.json`。当前只有 AutoTerm 的场景声明了 `sidecar_lib`，Config 场景只列项目。明确从采纳的 auto-term 构建并交给 Config 的库来源及摘要，禁止误从 Config 根找库或借用宿主安装件。沿用 emit/finalize 的 `--native-lib` 和包内 `lib/libautoterm_core.so`，检查清单、编译期摘要和实际映射。A2R 正例从密封包加载，隔离继承的覆盖变量。保留开发态 AV 既有路径。缺件、篡改、显式覆盖在各自隔离副本实施，验证拒绝点和原件恢复。不得放宽引擎校验或去掉缺库测试。
- **C**　沿用 `scripts/prepare_arm64_guest.py`、`scripts/probe_arm64_guest.py`、`scripts/arm64_private.sh` 与来宾 `os111-session.sh`。先复现原窄窗和行节点操作，再用可见控件、实际焦点、键鼠或可核对的应用动作补验。需要时在 OS 专树新增可复用的来宾场景驱动和测试。记录分辨率、缩放、输入和进程归属。更大窗口的成功不能消除窄窗暴露的问题，直接写数据库、调用接收器或由宿主代做文件操作不能充作通过。

### 5.3 交付与复核

在拟新增的 `docs/reports/plan-113.md` 分列两张 20 格表的沿用、换版重测、排除与子项。附 9 行加对照、两项来宾业务、版本映射、修复差额、复现命令、失败重放、清退和回退。按需新增同格式 `docs/reports/plan-113-s5bk-matrix.json`。Win 接收 Windows 与 Aunix/x86-64 影响范围及复建说明。更新 [DEBTS](../DEBTS.md) 与两端排期，保留旧报告和首次失败。

### 规范增量

本案恢复既有宿主、随包与应用业务合同，未计划改变接口、能力范围或证据格式，无 SD 项。若实施需要新增公开能力、改变拒绝行为或降低本期承诺，先由责任仓写明差额、复核范围并修订计划。交付实测和排期更新另记。

## 6. 测试设计

以下全部待执行。各命令从对应仓专树运行，变量由 T-01 记录的源与本轮独占目录给出。每次记录用例、预期、实际、子项数量、返回码、时间、首次失败、修复版本、重放及资源回收。不得静默重复直至成功。

### V-01 · 同源与负控

核 `git ls-tree -r "$OS_SHA" -- apps`、独立仓、`apps.pins.json`、工具和实际加载件。原 Explorer 提交不可取时才执行下列复建，`E` 为只用于重建的独立干净副本，`PATCH` 为副本外的计划材料。Win 端同样用 Git 原生文件输出，避免文本转码。

```bash
git -C "$E" switch --detach 02d8886b3f6b41d9ef6dea77b3c30d1a276f9a9a
git -C "$E" diff --binary --output="$PATCH" 43ec914d56e289c242d76f1aa524760c12eb8357 0afd1d5b93d35a4d8c59ec5e8194425cd3862d15
git -C "$E" apply --index --check "$PATCH"
git -C "$E" apply --index "$PATCH"
test "$(git -C "$E" write-tree)" = 7d3ba5c1a02163273057ecbefe93c50e91dc83dc
```

任一步失败即停用该副本。按 §5.1 记录映射后，在新目录用 `python3 -B scripts/verify_spark_windows.py prepare --out "$L/sources" --repo "$NAME=$CLONE" --at "$NAME=$SHA"`，每个依赖重复一对参数。核 `SOURCES.json`、实际前端和后端字节。混入当前主线、同名错包、只替换清单或省略一仓，均应阻止证据复用。两端的源码树相同，各自的 ABI、包、工具和加载摘要独立登记。

### V-02 · Launcher 四模式

在 auto-launcher 按 [006 的输入](../../../../auto-launcher/docs/reports/plan-006.md) 准备隔离目录、真实双目标包和目录清单。复现 AV 独立窗与 RQ 首败后，运行 `python3 -B tests/verify_spark_launcher.py --root "$ROOT" --catalog "$CATALOG" --mode all`，另在新目录跑 `--mode negative-controls`。逐项核 72、75、77、79 和 host-integration。Enter 实际启动，重复激活聚焦同一目标 PID，匹配 ID 与序号的成功回执才提交托管历史。旧序号、坏包、无宿主、仅日志聚焦和断连不得冒充成功。恢复后能再次启动，无遗留进程。保留 `--launch-installed` 真实参数和失败分支对照，x86-64 安装实测交 1420。

### V-03 · Config 制包、保存与终端

在 auto-os 运行 `python3 -B -m unittest discover -s scripts/tests -p 'test_verify_spark_windows.py' -v`，补包来源错误、错库与无侧车应用对照。按 T-03 的最终接口制备，现有入口如下。

```bash
python3 -B scripts/verify_spark_windows.py package --sources "$L/sources" --tools "$T" --entry os-config --workspace "$WORK" --target-dir "$TARGET" --out "$L/packages"
```

从实际产物取 `AUTO_OS_CONFIG_A2R_PKG`、`AUTO_OS_CONFIG_A2R_RELEASE`、`AUTO_EMIT_A2R_BIN`，按 [019](../../../../auto-os-config/docs/reports/plan-019.md) 准备后端与工具。在 auto-os-config 分别运行 `python3 -B tests/verify_spark_settings.py --root "$ROOT" --mode "$MODE"`，覆盖 `backend-only`、`av-independent`、`av-rq`、`a2r-independent`、`a2r-rq`。

- 139、141、143、145 和后端分别核新用户保存、重开读回、双根隔离、拒写、损坏与断连恢复。在设置页新建会话，核实际进程映射的库路径与摘要、PTY 输入回显、关闭及回收。
- 以合法原件为对照，在独立坏件副本检查缺库、替换库、错架构、连同清单篡改及显式覆盖。核清单校验、启动及实际加载各自拒绝点，错误可定位，未加载错误库、无新 PTY。保留原缺库交互的可达路径及 `error: engine unavailable`、无 shell 和 PTY 的断言，不能只清掉环境变量后继续沿用失效的缺库注入。恢复原件后再验。共用打包入口有变更时补 AutoTerm 密封包及无侧车应用的通过与拒绝对照。

### V-04 · 来宾两款应用

按 [OS-112 §6 V-04～05](112-m35-spark-arm64-joint-revalidation.md) 在 0700 私有目录准备固定发行源、工具、目标 SDK 与应用清单。使用独立写层，不改基盘、宿主服务或活动桌面。

```bash
export ARM64_GUEST_SCOPE="$G"
python3 -B -m unittest discover -s tests -p 'test_arm64_guest.py' -v
bash scripts/arm64_private.sh check --out "$G/check"
bash scripts/arm64_private.sh kvm --out "$G/kvm"
python3 -B scripts/prepare_arm64_guest.py --out "$F" --app-bundle-manifest "$MANIFEST"
python3 -B scripts/prepare_arm64_guest.py --out "$F" --app-bundle-manifest "$MANIFEST" --verify
```

按指南制备并导出 `BUNDLE`、`SOURCE_SHA` 后，在获准的图形场次运行 `bash scripts/arm64_private.sh run --profile cosmic --bundle "$BUNDLE" --source-sha256 "$SOURCE_SHA" --out "$G/desktop-01"`。核 KVM、ELF64 AArch64、原生 Wayland、无 X11 回退、应用与服务的 PID、会话及只读基盘前后摘要。

| 对象 | 独立窗与 RQ 分别核 | 不得误判 |
|---|---|---|
| Notes | 通过真实控件新增唯一中文内容，保存、退出、重开，核界面和 SQLite 同一记录。拒写保旧、保稿、恢复后重试，无重复记录 | 裁切导致控件不可达、仅数据库初始化、直接修改库或只取得首帧 |
| 冻结 Explorer | 选择中文空格路径，双击与 Enter 分别触发关联接收器，核实际参数、目标内容与次数。复制后同名拒绝或取消、不可写保护、恢复重开，核文件前后摘要 | 仅有 MCP 成功返回、错误窗口、无接收进程、伪造日志、静默覆盖或误用新版 |

记录 RQ 采纳、断连、回收与新宿主重连。两窗有失败时保留现场与首败，先排查输入、选择器、尺寸和接收器，再判断产品缺陷。不得以放大窗口、宿主 Linux 证据或 SSH 命令覆盖原失败。

### V-05 · 复验与交接

- 两表各 20 个唯一组合，沿用项逐格给出来源和等价依据。Linux 按 OS-112 V-02～03 复跑变化或缺证的场景，包括选版后有差额的 Explorer 64、66、70 及 68 对照。目标版 Launcher、Config 或共用制包路径有变时，补来宾受影响的加载、回执、设置页 PTY、拒绝与恢复。未变化的整组不重复计数。
- 按 `python3 -B scripts/reconcile_s5bk.py --matrix "$MATRIX" --expected-tools "$TOOLS_JSON" --bundle-manifest "$MANIFEST"` 复核来宾来源和结构。复核业务明细时从副本分别删格、重复格、互换平台或版本、删掉接收器证据、仅保首帧。结构检查或业务审计必须识别对应缺口，脚本退出 0 不代表业务通过。
- 保留来宾 AV 10 格排除依据。首发 9 行、另外的 72/68/139、来宾交互与恢复分开。逐一对比 OS-112 的失败、修复与重放。单列 Linux 回归与 1440 的语言批次，最终里程碑批次由 1420 T-07 核定。

## 7. 验收标准

| ID | 阶段 | 关闭条件 |
|---|---|---|
| AC-01 | work | V-01 的版本、树、工具、包与实际进程可追溯，拒绝混版，冻结源可在另一端复建 |
| AC-02 | work | V-02 四模式、真实回执、负控及恢复通过，已安装路径保留 |
| AC-03 | work | V-03 两个 A2R 失败场景修复，AV、后端、缺库拒绝、实际库身份和 PTY 清退均有证据 |
| AC-04 | work | V-04 两款各两窗业务可复核。V-05 各表分母、子项和负控齐全，变化项已重验 |
| AC-05 | review | 独立复核 AC-01～04、首次失败、变更范围与未验清单。无未处理的必验失败、缺证或无依据排除 |
| AC-06 | merge | 冻结后差额已核，各仓交付与恢复清单、报告、台账和清理记录齐全，交 1420 T-04 |

必验失败须具名修复并重验。需调整适用范围时先取得明确裁定并更新合同，不以记录失败本身判定完成。

## 8. 执行步骤

获准后才从 Spark `auto-os/main` 建 `~/autostack/.wt/os-113/auto-os`、`plan-113-dev`。跨仓依各仓纪律使用独立产品检出或专树，禁止占用桌面适配、Win Explorer、Config-020 在途工作区。材料按仓登记于 `~/autostack/plan-artifacts/plan-113/<repo>/<round>/`，Linux 用 L、来宾用 G。受控清理前核路径、链接、进程和挂载。各步记录在 §9。

- [x] T-01 · work · OS 负责人按 §5.1 和 `scripts/spark_windows/scenes.json` 核选版、锁、工具及原始失败，锁定 Explorer，向 1420 提供候选表。V-01，AC-01。
- [x] T-02 · work · 接 T-01。Launcher 负责人修 `src/front/app.at` 的 AV 检查与实际启动接线，补 `tests/verify_spark_launcher.py` 回归。V-02，AC-02。
- [x] T-03 · work · 接 T-01。Config 负责人修 `tests/verify_spark_settings.py`，OS 负责人补 `scripts/spark_windows/scenes.json`、`scripts/verify_spark_windows.py` 及对应测试。V-03，AC-03。
- [x] T-04 · work · 接 T-01。来宾负责人按 §5.2 和 V-04 补真实交互驱动，在隔离来宾重验 Notes 与冻结版 Explorer。V-04，AC-04。
- [x] T-05 · work · T-02～04 汇合。OS 负责人核两张表、原 9 行和所有换版差异，按需重放 A/B 最终件，提交候选与未决清单。V-01～05，AC-01～04。
- [x] T-06 · review · 接 T-05。独立复核源树、真实加载、子项、负控、恢复、排除及遗漏，记录受影响组选择与规范影响。V-01～05，AC-05。
- [x] T-07 · merge · 接 T-06 通过。按冻结版核必要验证并集，逐仓核交付提交及应更新的组合指针，保持 Explorer 现有主线指针，另列实测源。更新 `docs/reports/plan-113.md`、`docs/plans/DEBTS.md` 和路线，交 1420 T-04。V-05，AC-06。
- [x] T-08 · merge · 接 T-07。核交付身份及恢复记录，归档本案，按仓规完成材料对账、守卫检查和清理。V-05，AC-06。

## 9. 复审记录

2026-12-24 · stage: new · PLAN-113 r1 · outcome: pass（仅规划静态核对） · next: work（待用户授权 T-01）。

取号提交 `auto-os@adc344f`。以首次填完整的 r1 §1～8 为待实施基线。已核对来源、入口、版本映射和分工。尚未建实施树、改产品、制作候选或执行任何验收。所有历史结果属于来源计划。

### 2026-12-24 · stage: work · PLAN-113 r1 · T-01 完成 · outcome: pass · next: T-02 / T-03 / T-04 并行

- **隔离专树与登记（0 符号链接）**：`/home/zpm/autostack/.wt/os-113/{auto-os,auto-launcher,auto-os-config}`，分支 `plan-113-dev`，基线分别为 `auto-os/main@12e64890354a`、`auto-launcher/main@ca9de3b285b4`、`auto-os-config/main@ebdc161c348c`。脏主检出（`auto-os`/`auto-ui` `spark-desktop-parity`、`auto-os-config` `Cargo.lock` +47 行、`auto-lang` `Cargo.lock`）未触碰。材料登记于 `plan-artifacts/.retention/policy.json`，目录 `R=/home/zpm/autostack/plan-artifacts/plan-113`（`L` 与 `0700 G` 分离）。
- **冻结 Explorer 与 V-01 复建**：`73807229fa264ab7dd716a8212fb9543d1f07e24^{tree} == 7d3ba5c1a02163273057ecbefe93c50e91dc83dc`。隔离副本 `L/explorer-reconstruct` 自 `02d8886b3f6b` 应用 `43ec914d56e2..0afd1d5b93d3` 二进制补丁（`36435 B`, SHA-256 `fd8a5beec17207bca6eef2581f6bb29b14cb8944f0399d299911f471ccccfe0e`），`write-tree` 精确匹配 `7d3ba5c1a02163273057ecbefe93c50e91dc83dc`。
- **组合差额与候选表（`L/candidate-manifest.json`）**：`bed56a4` 中 `apps/auto-explorer` 为 `0afd1d5`（含 `b704293` 前端差异，本期不采用）；`apps/auto-launcher` 为 `7d20c1e`（落后独立仓 `ca9de3b` 23 提交）；`apps/auto-os-config` 为 `1afc719`（落后独立仓 `ebdc161` 25 提交）；`auto-notes@4e3d47e`、`auto-term@65a115a` 同版。已按 `verify_spark_windows.py prepare` 导出 7 仓至 `L/sources`（含 `auto-get@0b49579e97f08d701b21f1f3b40519bd17c5209c`）。
- **V-01 负控（`L/v01-negatives.json`）**：混入 `0afd1d5`（`app.at` SHA 失配）、省略兄弟仓 `auto-get`、仅替换清单（字节失配）、错包缺 `pac.at` 4/4 检出并拒绝。
- **干净 debug 工具（`L/tools`，`--features linux-x11`，`149.506s`，全部 `ELF64 AArch64`）**：`auto` `64277fd3d92e…`（注：`--offline` 下 `auto-man/Cargo.lock` 自 `34462364…` 更新至 `f744720a…`）、`auto-ui-tool` `ccf49e7cf1a9…`、`emit-aunix-a2r-app` `e8752297dd4f…`（`auto-ui/Cargo.lock` 未变 `517efa18…`）。

### 2026-12-24 · stage: work · PLAN-113 r1 · T-03 完成 · outcome: pass · next: T-02 收口 & T-04

- **提交**：`auto-os-config` `plan-113-dev@30ca3d95b20a93820271a9ab30817b476147df47`；`auto-os` 随本步提交 `scripts/spark_windows/scenes.json`、`scripts/verify_spark_windows.py`、`scripts/tests/test_verify_spark_windows.py`。
- **随包侧车与打包**：`scenes.json` 为 `auto-term.a2r` 与 `os-config.a2r` 显式声明 `source_repo: "auto-term"`、`pac: "app"`、`lib/libautoterm_core.so`；`os-config`（`elf=76baf89ff5c8…`, `src=fd847522455b…`）与 `auto-term`（`elf=9ec0ea028214…`, `src=b2327e17e94d…`）均密封同一 `auto-term@65a115a994ef` 的 `libautoterm_core.so`（`fb677c8b6df66c097c539902e9c698889fd7619b0ad2916dcc1ec06bdaea7be7`）。
- **单测（全 ≤ 10.000s）**：`test_verify_spark_windows.py` 17/17 OK（`18.928s`，新增 4 项侧车用例各 `0.0003s–0.0008s`）；`test_verify_spark_settings.py` 10/10 OK（总 `0.000s`，单用例 `0.000008s–0.000096s`）。
- **基线首败复现（`ebdc161`）**：原脚本与直接带 `AUTOTERM_ENGINE_DLL` 启动均 `rc=1` 报 `[package-verify] rejecting AUTOTERM_ENGINE_DLL override in packaged mode`。
- **Config 五模式全过（私有 Xvfb `:154`）**：`backend-only` `rc=0`（`0.737s`）；`av-independent`（行 139）`rc=0`（`139.200s`，保留缺库交互拒绝 `error: engine unavailable`/无子进程/恢复）；`av-rq`（行 141）`rc=0`（`172.927s`）；`a2r-independent`（行 143）`rc=0`（`59.845s`, `elapsed_ms=53436.5`）；`a2r-rq`（行 145）`rc=0`（`100.068s`, `elapsed_ms=93841.4`）。两个 A2R 正例剥离 `AUTOTERM_ENGINE_DLL`，实测映射精确密封路径与摘要 `fb677c8b6df6…`，5 项侧车负控（`missing`/`tampered`/`wrong_arch`/`forged_manifest`/`env_override`）均在隔离副件拒绝且 `spawned_child=false`。
- **首败修复留痕**：首跑 `run_a2r_sidecar_negative_controls` 写密封只读副件 `so2` 报 `PermissionError`；修复为复制副件后补用户写权限再篡改/清理，原件摘要未变。
- **V-03 扩展对照（`--package-target spark-arm64-dev`）**：`auto-term` 合法通过，`missing`/`tampered`/`env_override` 均 `rc=1` 拒绝；`015-notes` 无侧车合法通过，伪造 `native_libs` 副件 `rc=1` 拒绝。

### 2026-12-24 · stage: work · PLAN-113 r1 · T-02 完成 · outcome: pass · next: T-04 来宾制备与真实交互

- **提交**：`auto-launcher` `plan-113-dev@49a4b79d847885bd7c4c06eb30817b47d827e548`。
- **修复**：`src/front/app.at` 在 `process.spawn`（已安装入口）外包 `if Env.track() == "vm"`，保持 A2R 安装态路径与失败反馈、隔离 AV 前端检查；同时 `.Open` 清空 `.q = ""`、`.SetQ` 增加 `if .visible != "1" { return }`，修复 `av-rq` 隐藏态迟到按键残留（`p2_before.png` `"m"`）。`tests/verify_spark_launcher.py` 新增 `test_v05_installed_launch_contract` 并在 `av-rq` 使用 `char_delay=0.18, enter_delay=0.5` 及 Phase 2/3 `wait_for_palette_open`。
- **基线首败复现（`ca9de3b`）**：行 72（`av-independent`）与行 75（`av-rq`）均 `rc=1` 报 `source.undefined: app::app:1861:20: no local named 'process' in scope`。
- **修复后全量实测（`--mode all` `292.694s` + `--mode negative-controls` `21.537s`，全部 `rc=0`）**：`av-independent`（行 72）`39854.5ms`、`av-rq`（行 75）`49661.8ms`、`a2r-independent`（行 77）`56363.2ms`、`a2r-rq`（行 79）`57745.0ms`（ELF `18d38e3612e9a3061c35d7b078b6846119dfc11fe4faf40ece8e90bf11ee2914`，`source_sha256=d14974168397…`），以及 `v01`、`v03`、`v04_negatives`、`v05_installed` 与独立 `negative-controls` 全通过。
- **首败留痕**：首跑 `task-285` 并发下 `v01` case 6 瞬态失败、`task-301`/`task-386` 中 `av-rq` Phase 2 因残留 `"m"` 与 debug AV+RQ 往返丢字符（`"mcnfg"`）失败，均已按根因修复并通过；`test_v05_installed_launch_contract` 修正 `_X11Input` → `X11InputDriver` 拼写。

### 2026-12-24 · stage: work · PLAN-113 r1 · T-04 完成 · outcome: pass · next: T-05 汇合对账

- **目标构建与工具（`auto-os@236f52af681386c864c2b910df1c59d4bfe165ee`）**：9 件纯 Wayland AArch64 来宾件（`glibc-2.42-100` `PT_INTERP`、0 X11 `NEEDED`、`emit verify` OK、`guest.nix` 新增 `os111SealedPkg`）；`flake-02` = `/nix/store/6rjmnd1nbv66483s6csdmxair3hh3dwh-os103-cosmic`（`source_sha256=29e6fdcaaf3e…`, `root.raw=ff6ec1aec990be621a96a8527c67aaed73e1b324c1a3535fd43bdba37b7fda16`）。
- **单测耗时（全 ≤ 10.000s）**：`test_verify_arm64_guest_business.py` 6/6 OK（单用例均 `<= 0.000055s`）；`test_arm64_guest.py` 21/21 OK（总 `0.756s`）。
- **六轮来宾基盘 `root.raw` 全部不变（`ff6ec1aec990…`）**：
  - `desktop-notes-01`（`ok=true, exit=0, boot=16.90s, nonce=f16e3f825e5b0e849e43219e`）：`015-notes` `a2r-independent` 全流程通过（`中文笔记OS113独立_RO|真实来宾独立内容|3`, `COUNT=1`, `SHA=e8ac4eaba80a…`, RO 拒写保稿保 SHA、恢复重试 0 重复、新 PID 重开、`OS111_RC=0`）；`a2r-rq` 另验直接 ASCII 创建 `OS113_RQ_NOTE` 与 `HostLost rc=0`。
  - `desktop-explorer-01`（`ok=true, exit=0, boot=16.52s, nonce=4770b94b5d57d71ea76875e7`）：冻结 `027-file-manager@73807229`（tree `7d3ba5c1…`）`a2r-independent`（`EP=5131, EO1=0`）：双击与 `Enter` 均调真实 `~/r.sh` 写入 `/home/observer/中文 目录/目标 文件.txt`（2 条，`SHA=eb61cb928b2d…`）；同名冲突弹 `目标已存在同名项目` 并跳过（`已完成 0 项，跳过 1 项`，`CF_SHA=4976a0342013…` 未变）；`只读 目录` 为空（`RO_ITEMS=[]`），`ORPH=NONE`。
  - `desktop-biz-rq-01`（`nonce=1d01ba7a07dfb4ecdfdf7994, boot=12.06s`, 末后因 wakeup 间隙触发 20m 超时 `ok=false`，`base_after` 不变）：冻结 `027-file-manager@73807229` `a2r-rq`（`RP=4697, EP=5048, OEB1=0`）：双击与 `Enter` 写入 `~/recv-rq.log` 2 条（`SHA=40c283323380…`），冲突弹窗 `跳过此项`（`已完成 0 项，跳过 1 项`）、只读拒写（`已完成 0 项，失败 1 项`、`RO_ITEMS=[]`）、`CF_SHA=fb346377509c…` 未变、`HL1=0`、新 `RP2=7042/EP2=7409` 重连（`OEB2=0, HL2=0, ORPH=NONE`）。
  - `desktop-apps-01`（`ok=true, exit=0, boot=8.82s, nonce=43d216b576e96cf5b58e70d7`）：密封 `auto-term` 零 `AUTOTERM_ENGINE_DLL`（`T_IND=0` 映射 `/nix/store/gql2fcxlzh5fasnrpvprz4vzym3q6jl0-os111-pkg-auto-term/lib/libautoterm_core.so`, `T_RQ=0, T_HL=0`）；密封 `os-config`（`C_IND=0, C_RQ=0, C_HL=0`, 盘上侧车 `68dd52cead01…`）；`counter`（`K_IND=0, K_RQ=0, K_HL=0, ORPH=NONE`）。
  - `desktop-final-01`（`ok=true, exit=0, boot=9.64s, nonce=744ff636c4b1104655e57693`）：更新版 `028-launcher@49a4b79d`（`L_IND=0, L_RQ=0, L_HL=0, LP=7497/LP2=8617`）；V-05 `X86_RC=126`、缺侧车 `TM_REFUSED/TM_RC=1`、篡改侧车 `C_TAMP_RC=1`、`AUTOTERM_ENGINE_DLL` 覆盖 `T_ENV_RC=1`、原件恢复 `T_REC_RC=0`；`015-notes` `a2r-rq` ASCII RO 可见错误（`Save failed. Retry or discard.`）。
  - `desktop-c4-01`（`ok=true, exit=0, boot=8.26s, nonce=57c4013baac1a0ade5ec9358`）：密封 `os-config`（零 `AUTOTERM_ENGINE_DLL` + `AUTOOS_DAEMON=http://127.0.0.1:17901`）进入 AutoTerm 页点 `New Session` 弹出实时 PTY shell 并映射 `/nix/store/l7ln93lraqg52wcpq849pcryacmxhywx-os111-pkg-os-config/lib/libautoterm_core.so`（`68dd52cead01…`, `OC1_RC=0, OC_CLEAN=1`）；`015-notes` `a2r-rq` 中文笔记 `中文笔记OS113RQ_RO`（因 `cosmic-term` 划选复制得空 `CLIP=`，故经真实 `a2r-independent` UI MCP 建档而非直接写库）在 `a2r-rq` 下实测 RO 拒写保稿保 `S2==S0`（`0e49a51308b7…`）、恢复重试 `R3 N=1`（`56b3f8e26075…`）、`HL_N7=0`、新 PID `16240` 重开 UI 吻合 SQLite、`ON8=0, HL_N8=0, ORPH=NONE`。

### 2026-12-24 · stage: work · PLAN-113 r1 · T-05 完成 · outcome: pass · next: T-06 独立终审

- **Linux 20/20 窗口矩阵（`$L/win-20`）**：首跑缺 `AUTO_LANG_ROOT` 致 `auto-web-contract` 冲突、次跑 120s 冷编译超时，补 `--env AUTO_LANG_ROOT=$L/tool-src/auto-lang --env AUTO_UI_ROOT=$L/tool-src/auto-ui --env CARGO_NET_OFFLINE=true --timeout 360` 并按最终 `auto-os-config@30ca3d95b20a` 重打 `os-config` 包（`elf=760f3e2df89a…`, `68.39s`）后，`verify_spark_windows.py check` → **`{"receipts": 20, "pass": 20, "fail": 0, "business": {}}`**。
- **冻结版 Explorer `73807229` Linux 业务与接收器**：`a2r-prepare` PASS（`elf=7e75104681dc…`, `verify rc=0`）；行 66（`av-rq-open` `42.99s`）、行 68 对照（`a2r-ind` `3.21s` + `25.73s`）、行 70（`a2r-rq` `5.77s` + `29.84s`）全 PASS。行 64（`a2r-open-receiver --track av --render-mode independent`）4 次实测均如实留痕（冷启动 `87.76s` / 热缓存 `16.66s` 未入目录；去外层 `DISPLAY`/`XAUTHORITY` 后 `35.31s` 入目录且 3 条记录证实两文件均达接收器、末次 `40.16s` 双文件通过并删档后停于第 1930 行 `toast_kind` 瞬态；`a2r-copy --track av` `15.59s` 停于 `toast_msg` 断言）；未改冻结 `73807229`，对照 OS-112 同源 `73807229/78868e88/ec3e7987` 行 64 `pass`（`41.328s`）。
- **ARM64 矩阵与 V-05 反控（`docs/reports/plan-113-s5bk-matrix.json`）**：`reconcile_s5bk.py rc=0`（`20 = 10 pass + 10 excluded`）；`verify_arm64_guest_business.py audit-matrix rc=0`（`{"ok": true, "errors": []}`）；5/5 V-05 隔离副本负控全 `rc=1` 拒绝（删格 / 重复格 / 替换平台 / 删接收器证据 / `first_frame_only: true`）。
- **只读与洁净检查**：`docs/reports/plan-105-spark-ledger.json` 未改（`146 = 48 + 9 + 89`）；无 `.autoos/specs.json`；三专树（`auto-os`、`auto-launcher`、`auto-os-config`）均 0 符号链接。
- **本案新增单测单用例耗时表（全部 ≤ 10.000s）**：`auto-os-config/tests/test_verify_spark_settings.py` 10/10 OK（`0.000008s–0.000096s`）；`auto-os/scripts/tests/test_verify_spark_windows.py` 17/17 OK（新增 4 项 `0.0003s–0.0008s`）；`auto-os/scripts/tests/test_verify_arm64_guest_business.py` 6/6 OK（均 `<= 0.000055s`）；`auto-os/tests/test_arm64_guest.py` 21/21 OK（总 `0.756s`）。

### 2026-12-24 · stage: review · PLAN-113 r1 · review_scope: final · outcome: final pass · next: T-07 / T-08 交付、报告、归档与受控清理

- **正式复审**：[plan-113-review.md](../../reviews/plan-113-review.md)（独立只读子代理 `9f4f8c91-2ec6-47ab-9c56-752f69cbdf53`）。
- **冻结提交（`reviewed_commit`）**：`auto-os@1e2ac23335712f487fb2880caadf72288f7c71e9`、`auto-launcher@49a4b79d847885bd7c4c06eb3012de47d827e548`、`auto-os-config@30ca3d95b20a93820271a9ab30817b476147df47`；0 阻断项，4 条非阻断备注（行 64 AV 瞬态重放、`desktop-biz-rq-01` 超时退出及实名截图、`desktop-c4-01` 剪贴板种子路径、回执可追溯明细）转入 T-07 报告；无 SD 增量，无 `.autoos/specs.json` 写入。

### 2026-12-24 · stage: merge · PLAN-113 r1 · T-07 完成 · outcome: pass · next: T-08 受控清理与终账回执

- **跨仓合入（`--ff-only`）**：`auto-launcher/main` → `49a4b79d847885bd7c4c06eb3012de47d827e548`；`auto-os-config/main` → `30ca3d95b20a93820271a9ab30817b476147df47`（脏 `auto-os-config-back/Cargo.lock` 与差异不相交，SHA-256 `a1b279c6873e0759245c72cb866bc622dd8e2c508827d6f64bb99d3aeedd934d` 保持不变）；`auto-os` 经干净临时工作树 `.wt/os-113-land` fast-forward 合入 `main`（不触碰脏 `spark-desktop-parity` 主检出）。
- **冻结指针守卫**：`apps/auto-explorer` gitlink 保持 `0afd1d5b93d35a4d8c59ec5e8194425cd3862d15`，实测源 `73807229fa264ab7dd716a8212fb9543d1f07e24`（tree `7d3ba5c1a02163273057ecbefe93c50e91dc83dc`）单列记账；`docs/reports/plan-105-spark-ledger.json` 只读保持 `146 = 48 + 9 + 89`；无 `.autoos/specs.json` 写入。
- **报告、台账与归档**：新增 [plan-113.md](../../reports/plan-113.md)（完整纳入两张 20 格表、首发 9 行 + 3 对照、来宾业务与实名截图、候选摘要与 4 条终审非阻断备注）；`docs/plans/DEBTS.md` `#os113-final` 标记 `closed`；本案移入 `docs/plans/archive/113-m35-spark-final-repairs-and-revalidation.md`（`status: archived`）；交接 `1420 T-04` 并同步 `auto-lang` 路线与执行表。

### 2026-12-24 · stage: merge · PLAN-113 r1 · T-08 完成 · outcome: pass · 归档与受控清理完成

- **守卫核对**：回收 1 个残留 `auto-ui-tool` 进程（PID `354328`，路径 `/home/zpm/autostack/plan-artifacts/plan-113/auto-os/L/tools/auto-ui-tool`）；复核零相关进程（`ZERO_MATCHING_PROCS`）、零相关 Xvfb（`ZERO_PLAN_XVFB`）、零挂载（`ZERO_PLAN_MOUNTS`）、4 个工作树均为 0 符号链接。
- **材料受控删除（`plan-artifacts/plan-113`）**：`2026-12-24T15:49:27.401180+08:00` 先仅对非符号链接目录补写权限，再执行 `rm -rf` 删除 `365,889` 文件、`175,724,420,431` 字节、`32,310` 符号链接，耗时 `15.4031s`；已同步更新 `plan-artifacts/.retention/policy.json`（`status: "deleted"`, `holds: []`）。
- **交付文档摘要（清理前快照 SHA-256）**：
  - `docs/reports/plan-113.md`: `23fe5971c6692b2479b9b3d718e660c8a63c9b4eed98e499a16afbebf9f27569`
  - `docs/reports/plan-113-s5bk-matrix.json`: `978c1c8f2419a8e1360245fc8092cfe192dd389c350b7416861023434551c293`
  - `docs/reviews/plan-113-review.md`: `9a3c8e891ec450f24cb2df7d9da3e5ec088454be94804b1321183a15361de70f`
  - `docs/plans/archive/113-m35-spark-final-repairs-and-revalidation.md`（回执前）: `ab20652ba8afec18a44241af0fbf5192390124c1bcf4c505e300f8063802acc3`
- **最终合入与专树回收**：`auto-launcher/main@49a4b79d847885bd7c4c06eb3012de47d827e548`、`auto-os-config/main@30ca3d95b20a93820271a9ab30817b476147df47`、`auto-lang/master@da7fd50537968aacae2f88b3c36d9ede3a66d892`、`auto-os/main@ef588b3e348191d6db1c1affec6f8ec9c9e90559`（加本回执提交）；`apps/auto-explorer` gitlink 保持 `0afd1d5b93d35a4d8c59ec5e8194425cd3862d15`。`.wt/os-113/{auto-os,auto-launcher,auto-os-config}`、空目录 `.wt/os-113` 与三仓 `plan-113-dev` 分支已全部安全移除（`-d`），`.wt/os-113-land` 于本提交后随即移除。


## 10. 待澄清事项

无阻碍起草的未决项。若冻结源不可复建，由 OS 负责人核原始对象和映射。若确认为冻结版产品缺陷且必须换版，列明最小修复、受影响环境和重验范围，交用户裁定后再改候选。未经裁定不得引入 Win 改进或降低验收要求。跨平台签收由 Win 负责。
