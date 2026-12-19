---
plan_id: PLAN-100
status: archived
feature_name: M3.5 S4e · Aunix 桌面候选的 Nix 包装、真实装载与版本回退
author: [Codex]
created_at: 2026-12-19
updated_at: 2026-12-20
plan_revision: 4
supersedes_spec_components: [docs/specs/release/linux-app-launch.md]
new_spec_components: [docs/specs/release/m35-desktop-adoption.md]
touched_goals: []
affects: [auto-os, release, shell]
current_step: 10
total_steps: 10
---

# [PLAN-100] M3.5 S4e · Aunix 桌面候选的 Nix 包装、真实装载与版本回退

## 0. 变更摘要

**r4 · 交付候选与实际采用分开。** 本案交 H1～H3、真实 Nix 包装与 Aunix 非图形检查。由 [W3b · OS-102](../102-m35-aunix-wayland-acceptance.md) 在来宾交 H4。按[模板](../../../../auto-lang/docs/guides/m35-spark-execution.md#w-handoff)登记后可独立复审归档。无 H4 不得宣称发行已采用。Windows 本机另交 [W3a](../../../../auto-ui/docs/plans/278-m35-windows-ui-desktop-acceptance.md)。

**首次发行集成例外。** Spark 先完成制备和本地候选检查。H1/H2 通过后预约 x64 窗口，执行 H3、非图形负控与两代恢复，尽量衔接 OS-102 的 H4。验收窗口外不要求 Aunix 在线。Nix 包由已验证构建机生成。OS-103 只读相同来源、独立评估 ARM64 来宾，禁止用其产物签 H3/H4 或写回发行配置。

**Spark 主办制备与 OS 接入，Windows 负责发行仓输入与包装协作，Aunix 经 SSH 做 Nix 和非图形检查。** T-01 和 T-02 分端并行。目标是把 X4 已验证的交叉候选变成可装载、可审计、可退回的桌面包。与语言包 1397、ARM64 Counter UI-277、应用盘点 OS-101 独立。OS-100 不制作整张 ISO，不直接替换正在使用的默认系统或用户应用。

## 1. 目标

1. 从 X4 候选和独立发行记录，验证工具、桌面启动器、provider、Counter、真实 Notes 和必要服务的依赖闭包。记录制备前、Nix 处理后、供 H4 对照的运行时预期三份身份。
2. 实测 B05 在 spawn 前的校验与拒绝。冻结菜单、CLI 和两应用各两种模式的期望，OS-102 在真实安装视图验证启动、交互、失联及关闭恢复。
3. 在隔离副本验证 A → 坏 B → A → 有效 B → A 的文件、索引、清单与保旧规则。供 D04、D06、J02 预审，实际业务数据和入口恢复由 H4 证明。

## 2. 架构方案

| 执行人 | 写入范围 | 接手与交付 |
|---|---|---|
| S，Spark | OS-100 的唯一 AutoOS 实施树。主写候选预检、发行接入夹具、B05 消费侧最小必要修复 | 接 [X3/X4](../../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#cross) 的同版工具和 SDK 复建，输出候选 A/B 与清单。在 Aunix 经 SSH 做非图形验证 |
| W，Windows | 负责发行仓 `auto-os-distro` 的配置和最小 Nix 接入，交旧制备入口的身份与 W3 重验条件。只读核 AutoOS 同版 | 核发行仓修订、flake.lock 和实际目标。向目标端交源码及独立输入摘要，核回执。Windows 不跑 Linux、WSL、NixOS 装载 |
| V，Aunix | x86-64 Linux 受控测试目录与独立会话，S/W 预约同一窗口 | 目标端按发行仓已获准构建方式生成 Nix 结果，核 store 闭包和文件身份，回收两代结果。缺构建机可由已核等价 x86-64 Nix 构建机制备，仍须在真实 Aunix 消费 |

OS 主交付只在本仓登记。发行仓代码由其负责人按本仓计划指针及该仓流程实施。若 UI 或 AutoMan 缺产品修复，提供最小复现交对应仓，禁止在 OS 临时复制一套包校验、RQHost 或 CLI。依赖仓未授权写入时保留输入边界，继续独立工作。

## 3. 技术栈

Rust `os-desktop/ui-desktop`、AutoUI 工具与 RQ、AutoMan、ui980、X1/X2 交叉工具和 SDK、x86-64 GNU ELF、Nix flake、COSMIC/Wayland、XDG、独立发行清单。主机、目标 ABI、真实构建机和消费机分别记录。X1 的候选目标标记为 `x86_64-unknown-linux-gnu.2.42`。不可用 ARM64 开发包或 1397 的 musl 测试包替换。

## 4. 需求分析与背景调查

- [联合路线 S4e](../../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#s4e)、[Design 83 §5](../../../../auto-lang/docs/design/83-spark-native-linux-and-arm64.md#cross)、[OS-099](099-m3-linux-launch-and-package-consumption.md)、[B05 规范](../../specs/release/linux-app-launch.md) 与 [C01 范围](../../specs/release/m3-release-app-scope.md)。OS `0d30af3` 已交启动门禁，保留原 x86 约束和 Windows 入口。
- [linux_pkg.rs](../../../host/desktop/src/linux_pkg.rs) 的 `load_release_identity`、`resolve_unique_package_dir`、`verify_package_for_launch`、`resolve_and_verify`，以及 [ace_host.rs](../../../host/desktop/src/ace_host.rs) 与 [main.rs](../../../host/desktop/src/main.rs) 是消费路径。核 `auto.app/1`、`auto.release/1`、A2R、独立清单、服务、可执行文件与菜单一致性，拒绝重复、越界、架构漂移和自递归。
- X4 的 UI-266 已交 `scripts/build_aunix_batch.py`、`prepare_autoui_linux.py`、ui980 和整批回退。真实产品补充案以 Spark auto-ui `89b8491e` 的 `docs/plans/archive/276-m35-spark-notes-a2r-package-and-os-launch.md` 为准，不能按编号误取 AGE 计划。核真实 `apps/auto-notes` 的 gitlink 和构建记录。旧 015-notes 示例与 service-counter 均不能替代真实 Notes。已验直跑不等于 Nix 包装后已验。
- 发行仓从 Windows `E:/AutoOS/src/auto-os-distro` 或实际映射读取 `flake.nix`、`flake.lock`、`modules/software-baseline.nix`、`software/catalog.nix` 及 `docs/specs/software-baseline.md`。现有 `nixosConfigurations.target-probe`、`cosmic-live`、`packages.x86_64-linux.target-payload` 等仅是定位入口。先核是否已有 D04 产物接入，不能假设存在桌面专用 derivation。保留 D01 软件基线、D02 系统代际和 [Man-006](../../../../auto-man/docs/specs/software/nix-user-install.md) 的用户安装边界。

## 5. 详细设计

### 5.1 身份、分支与交接顺序

S 在 `~/autostack/.wt/os-100/auto-os` 建 `plan-100-dev`，W 只核同版 OS。W 在发行仓自己的隔离开发树主写该仓，分支和实际路径登记到 §9，不与 D04 同改同一 flake 属性。OS-101 只读本案候选和回执，不改发行输入。遵守 [AGENTS.md](../../../AGENTS.md) 与[跨机指南](../../../../auto-lang/docs/guides/m35-spark-execution.md)。只用已登记的 plan-100 分仓、分机、分轮材料目录。无 worktree 链接，不在安装目录试错。

| 次序 | 发送 → 接收 | 必交字段和核验 | 异常处理 |
|---|---|---|---|
| H1 | W → S | 发行仓提交、目标系统、锁摘要、允许目录/菜单、旧候选、回退方式、实际服务和会话约束 | 若尚无可用基准，先约定隔离 A，不把当前系统当试验品 |
| H2 | S → W/V | OS、UI、Man、应用 gitlink、SDK 和工具指纹。A/B 每项 app_id、arch、ABI、入口、渲染模式、服务、source/ELF/外部 release 摘要、候选索引 | 任何必需项未给出、校验失败或来自另一个批次均拒绝整批。不得用诊断模式的部分结果签收 |
| H3 | W/V → S | Nix 修订、锁、输入摘要、derivation、输出 store 路径与闭包、包装后清单和菜单、实际装载差异、可独立重建的两代清单、接收方复核方法及失败恢复记录 | 原字节变化必须解释生产者与变换，重走独立发布检查。未经批准的变化阻止采用 |
| H4 | OS-102 → W4、D04 | 真实菜单与 CLI、进程树、库映射、服务、数据隔离、两模式和失败恢复 | H3 交齐即可独立开测。H4 阻塞现场采用与 W4，本案不等回签。已证实的交付缺陷先处理 |

### 5.2 包装和版本选择

1. S 先复建一份已知可用的 A，再为 B 建立真实可区分的独立版本。可用已验 Counter 的单点增量变体，或两份真实发行候选。A 点击加号后按上键预期 `0→1→2`，增量 B 为 `0→2→3`。Notes 保持真实产品，使用独立测试数据。两版工具、应用和服务各自绑定，不以重命名 A 伪造 B。
2. W 从现有 flake 复用已交包接口。若无，拟在发行仓添加独立的包 derivation 和只用于测试的输出，接不可变输入，缺件即失败。不得把私有路径、密钥、用户数据或未跟踪二进制写入源码。保持 `x86_64-linux`，不要求 Spark 原生执行 x86 Nix 构建，禁止在开发机直接执行系统 switch。
3. 核 Nix fixup、strip、补丁、解释器与 RPATH 对文件的影响。优先保留已验应用字节，将必要环境设置隔离在受信启动器。若实际 ELF 被修改，必须从受信构建输入重新生成并独立绑定最终身份，保留前后对应、原因及重验。严禁启动时从待验目录反算可信摘要，严禁简单修改 manifest 放行。本案核解释器、依赖闭包、ui980 与批准来源。把进程和映射预期交 W3b 现场验证。
4. 隔离输入中核默认路径、显式参数、`.desktop` 的 Exec、CLI 与 app_id、release、模式的一致性。检查服务声明和 RQHost 契约。真实菜单点击、程序和服务实例、加载映射及纯 Wayland 连接留给 OS-102。
5. 隔离安装副本先核 A。对坏摘要、未完成写入和索引切换失败逐项验证原 A 的入口与数据摘要未变。合法切 B 再恢复 A，核每步只有完整一代可被解析。另交缺服务、真实启动和 Notes 数据读写的现场剧本。不得修改真实系统或用户文件。

### 规范增量

| delta_id | add/modify/retire | target | before/after | rationale | acceptance IDs |
|---|---|---|---|---|---|
| SD-01 | modify | docs/specs/release/linux-app-launch.md | 从未包装候选扩展到经独立验证的安装态消费，保留旧拒绝边界 | 防止包装绕开 B05 | AC-02、03、04 |
| SD-02 | add | docs/specs/release/m35-desktop-adoption.md | 记录 H1～H3 的构建、门禁、回退与 H4 所需的实际身份核对，标明现场待验 | 交发行仓复用 | AC-01～05 |

发行仓由 W 按实改维护对应契约。OS 只记已采用的版本与接口。另回填 M3.5 路线和 D04 接收状态，不代签 D04、D06 或 J02。

## 6. 测试设计

以下检查待执行。先在仓库根运行只读核对，再在对应专树或目标环境执行。主检出与隔离树的 gitlink 分开核查，空子模块不能算包已齐。

```bash
set -euo pipefail
git rev-parse HEAD
git ls-tree HEAD apps/auto-notes
python3 -B scripts/verify-app-links.py --root "$PWD" --metadata-only
cargo test --locked -p os-desktop --bin ui-desktop linux_pkg -- --test-threads=1
cargo test --locked -p os-desktop --bin ui-desktop ace_host -- --test-threads=1
```

在获准 x86-64 Nix 构建环境的发行仓根核已有输出。`ATTR` 为 T-04 确认的候选包属性，严禁默认构建 ISO 或直接切换系统。实际 Nix 功能、缓存、锁与输入须符合发行仓约定。

```bash
set -euo pipefail
nix eval --offline --no-write-lock-file --json .#lib.configSummary
: "${ATTR:?set verified package attribute}"
nix build --no-write-lock-file --no-link --print-out-paths ".#$ATTR"
```

Aunix 经 SSH 使用 H3 的实际 `STORE_OUT`、`APP_ELF`，对照外部清单、ELF、闭包与拒绝结果。实际启动命令只在 [OS-102 §6](../102-m35-aunix-wayland-acceptance.md) 执行。本案交 `DESKTOP`、`PKGS`、`RELEASE`、`APP_ID`、`MODE` 的来源和期望。

```bash
set -euo pipefail
test "$(uname -sm)" = "Linux x86_64"
nix-store -qR "$STORE_OUT"
readelf -h -l -d "$APP_ELF"
```

| ID | 验证与责任 | 要观察的正反结果 |
|---|---|---|
| V-01 | S/W 独立核来源、A/B 与清单 | 候选必需项包含工具、ui980、Counter、真实 Notes、服务和桌面。删项、互换 release、用旧示例或 ARM 包替代，必须拒绝 |
| V-02 | W/V 核 Nix 前后身份 | 核解释器、依赖、ELF、摘要、包装变换。改一个字节或丢 provider 时拒绝，列出 H4 实际进程的独立预期 |
| V-03 | S/V 验 B05 预检及入口解析 | 错架构、越界、重复 ID、错清单、菜单自递归须在启动前拒绝。正例核解析结果，缺运行服务交 H4 验首败阶段 |
| V-04 | S/W 独立复算 H3 对应关系 | Counter、真实 Notes 各两模式两入口。互换清单或遗漏一格须检出。每格列操作、期望和恢复办法，窗口实测交 OS-102 |
| V-05 | SSH 隔离切换 A→坏 B→A→有效 B→A | 按 §5.2 核每代摘要、索引、文件与旧数据副本。真窗打开、失联、升级和数据回读另交 H4 |
| V-06 | W 复核发行输入，S 核验影响面 | 对应责任组实测，Nix 与 SSH 必验缺失不得归档。W3a 和 W3b 各有交接和独立预期 |

T-03 拟加 `scripts/tests/test_m35_release_candidate.py` 核候选索引及变异，执行 `python3 -B -m unittest discover -s scripts/tests -p 'test_m35_release_candidate.py'`。若已有同职责测试就扩展原入口。原测试依赖外部包或被条件跳过时记录原因，在 Aunix 补实包。不要将只读检查、零发现或 dry-run 当作业务成功。

## 7. 验收标准

| ID | 阶段 | 必须满足 |
|---|---|---|
| AC-01 | work | V-01 同一候选逐件可追，输入和目标身份唯一，必需项不缺失 |
| AC-02 | work | V-02 真实 Nix 包装、闭包与装载前身份对应，负控命中 |
| AC-03 | work | V-03、04 通过 B05 门禁，八个现场入口、服务与数据用例可重建 |
| AC-04 | work | V-05 非图形切换及保旧通过，现场恢复明确交给 H4 |
| AC-05 | work | V-06、H1～H3 已交，W3a/b 各有接手记录。D04 只可预审 |
| AC-06 | review | 独立复核包装前后、拒绝、隔离回退、SD 和未签边界 |
| AC-07 | merge | 冻结并集通过，依赖仓版本和采用顺序可复算，规范、归档及三机清理完成 |

## 8. 执行步骤

- [x] T-01 · work · W 独立开始，核发行仓、D01/D02、B05、Nix 目标和 Aunix 可用窗口，交 H1。V-01、06，AC-01、05。
- [x] T-02 · work · S 与 T-01 并行，按 X4 的两份原计划复建 A/B、列工具和产品身份、实际服务及准备成本，交 H2 草案。V-01，AC-01。
- [x] T-03 · work · S 接 T-01、02，登记正式 H2，接入 B05 预检、实际输入变异和兼容控制，W 复核。V-01、03，AC-01、03。S 已登记 [H2](#h2-spark)，[W 独立复核通过](#h2-windows)。
- [x] T-04 · work · W 接 H1、H2，按 §5.2 写或复用发行包入口，V 构建和复核最终依赖，交 [W/V H3](#h3-windows)。V-02，AC-02。
- [x] T-05 · work · S/V 接 T-04，核 B05 安装态准入与非图形错误拒绝。V-02、03，AC-02、03。
- [x] T-06 · work · S 接 T-05，W 独立复算八个入口与变异，交 OS-102 预期和测试数据重建方法。V-04，AC-03。
- [x] T-07 · work · S/V 接 T-05，在隔离副本实测非图形切换，W 核保旧和恢复。V-05，AC-04。
- [x] T-08 · work · S/W 接 T-06、07，完成发行及 Linux 测试，固定 H3，交 OS-102 V-09 非图形证据与现场原始预期，Windows 消费范围交 W3a，在 D04 标明待 H4。V-06，AC-05。[S/V 冻结及交接](#h3-spark)。
- [x] T-09 · review · 独立复核 T-01～08、V-01～06、AC-01～05 和 SD，核 Nix 变换后身份、非图形恢复与 H4 交接。AC-06。
- [x] T-10 · merge · 接 T-09 通过，核依赖仓已采用提交，再冻结候选预检范围与 H3 交接。按仓维护规范、归档与清理回执，未交项保留在责任仓。AC-07。

## 9. 复审记录

2026-12-19 · stage: new · PLAN-100 r1 · outcome: pass · next: work（T-01 ∥ T-02）。用户批准 S4e 立项。基线 OS-099、Spark X4、Design 83 和发行仓当前 flake 输出。仅完成文档与入口核查，未执行 Nix 构建、部署或应用实测。每项在此登记首败、修复、重放、版本和交接结果。

2026-12-19 · stage: new · PLAN-100 r2 · outcome: pass · next: work（按 §8 首个未完成项继续）。用户批准集中验收。Windows 负责人持有的发行仓配置、H1～H4、真实包装和 Aunix 回退仍是本案交付。普通 Windows 桌面与旧入口兼容性改由 W3 承接。 此修订取代旧记录中等待普通 Windows 回执的条件，原有实测、首败和回执请求保留，不代勾任何步骤。合入前在此记录来源提交、影响面、检查名、目标、独立预期、回退及接收计划 [W3 · UI-278](../../../../auto-ui/docs/plans/278-m35-windows-ui-desktop-acceptance.md)。

2026-12-19 · stage: new · PLAN-100 r3 · 用户批准按操作环境拆分 W3。本案交 H1～H3 和可重建场景，H4 独立交 OS-102。 此处只调整交付与验收范围，未新增实测结论。

2026-12-19 · stage: new · PLAN-100 r4 · outcome: pass · next: work / T-01。按用户批准的 M3.5 路线 r16 修订。保留首次发行集成与真实非图形恢复，将冻结件集中交 OS-102 验现场。 保留原状态、已验范围与历史记录。此处只评审计划，不计产品实测。

### 2026-12-19 · stage: work · r4 · T-01 · Windows 发行输入 H1

W 已把 H1 记录在本节，供 S 接 T-02 离线复建。依 §10 记录尚缺的构建机和窗口。**H1 待 S 复核，H2、H3 未交，T-04 未放行。** 本轮只核 Windows 侧输入，没有联系来宾、改动 OS 或发行源码、执行 Nix 或签收安装。专树 `D:/autostack/.wt/os-100/auto-os-distro`，分支 `codex/plan-100-windows-h1`，与 `E:/AutoOS/src/auto-os-distro` 的 main 同为 `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`，两树干净。已登记 `D:/autostack/plan-artifacts/plan-100/auto-os-distro/r01/`，本轮无原始文件。AutoOS 只在主检出记 W 的进度，S 独占实施。

| H1 项 | 已核实的输入与边界 |
|---|---|
| 仓和锁 | 发行仓 tree `d4476ae0f4e170da45a0bb14ce4f9813a51b3911`。SHA-256 按 Git 原字节计算。`flake.nix` 为 `f3f05634382076d9ab8735a59f75f3207c0604e444a839d99a16740b8a064317`，`flake.lock` 为 `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`。锁 v7，nixpkgs `26.05.12297.cd4ea8d57de1`，`narHash=sha256-OtQ9jaQ9aXZDm61TqykPLZdXJa2NMykYG3d0tbT683U=`。 |
| D01、D02 | 发行仓 `docs/specs/software-baseline.md` 对应 D01 构建 `47481ad0`。从该版至本版 flake、modules、profiles、software 无差异。`software/catalog.nix` 和 `modules/software-baseline.nix` 的 SHA-256 分别为 `2af9f3a8bb177778d9e99d1149428e7a262aec2f6d7d17d471a2527129b0c082`、`8081c0356a773299f590ee8c4c89ef312bd876d66ed7aed223bad909b684b99c`。D02 以 `docs/plans/archive/002-m3-system-update-and-recovery.md`、复审 `docs/reviews/002-system-update-and-recovery.md` 和交付 `9e56e0468550de84e09c9e59f39e40b6d28a492d` 为准，ROADMAP 的“尚未执行”已过期。裸回退曾失败，显式指定 `--flake /etc/nixos#autoos` 才成功。运行代际、磁盘默认代际、配置源及应用数据须分别验证。本案不执行系统切换，不改 Man-006 的用户 profile。 |
| 目标与缺件 | `x86_64-linux`、NixOS 26.05、COSMIC + greeter，target 禁自动登录，启用 nix-ld。`nixosConfigurations.{cosmic-live,target-probe}` 分别是 Live 和配置探针。`packages.x86_64-linux` 静态仅列 `cosmic-iso`、`installer-extensions`、`target-payload`、`autonix-software`。payload 只复制配置和锁，未接 D04 桌面包。待 S 交双代清单后，W 在发行专树补独立测试包入口，V 提供已核 x64 Nix builder、系统代际及独占时段。Windows 未发现可直接使用的 nix、nix-store 或已确认的 VMware 窗口，不能由旧 SSH 记录推定在线。 |
| 桌面与候选 | OS `5b82222d965a369ebbf27f53a517cd2f1ded22dc` 较 099 归档 `0d30af3` 新增 `063396e`、`ec6e9eb` 的发行状态、包内菜单及重复字段拒绝，复建需带同版 UI。X4 取 [UI-276 §4](../../../../auto-ui/docs/plans/archive/276-m35-spark-notes-a2r-package-and-os-launch.md) 的归档 `89b8491e`（本地合并 `dc165c73`，记录中的 `c1eb2d36` 本机不可达）。旧 `ui-276-notes-r01` 的 counter、notes、ui-desktop ELF 摘要前缀 `0fdeaaa04450`、`1ac42b8c9c9e`、`17c268671d4b` 仅作对照，首帧和 `inbox.db` 初始化不能证明编辑和安装态恢复。真实 Notes、Todo pin 及本轮各仓锁见 [OS-102 §9](../102-m35-aunix-wayland-acceptance.md)。 |
| 身份、目录、菜单 | 以 `host/desktop/src/main.rs` → `linux_pkg::dispatch_cli` → `resolve_and_verify` 为准。只在隔离视图核 `share/autoos/packages/<app_id>/`、`bin/autonix-<app_id>`、`package-manifest.json` 及包内菜单。外部 `share/autoos/releases/<app_id>.release.json` 独立绑定 `auto.app/1`、`auto.release/1`、`a2r`、`x86_64`、`x86_64-unknown-linux-gnu.2.42` 和 `digest-only-unsigned-m3-w2`。实际菜单以 `--render-desktop-entry` 对照，Exec 走与 §6 相同的 `ui-desktop --launch-installed`，两模式均显式指定。逐项比对显式参数、`AUTO_OS_PACKAGES_ROOT`、`AUTO_OS_RELEASE_MANIFEST` 与系统默认解析，禁止回落旧件。`--verify-only` 只证明预检。 |
| 服务与会话 | Counter 无业务后端。OS 登记 `015-notes` 的 `notes-service`、端口 17819 与 `notes.fpack/1`，X4 包名 `notes`。S 必须在 H2 给出稳定 ID、实际包 ID、真实存储或服务及依赖的对应关系。B05 仅查询 `AUTO_SERVICE_ID`、`AUTO_SERVICE_URL` 的非空绑定，缺绑定在启动前拒绝，服务可用性另验。RQ 需要独立宿主，失联后关闭，不得切独立窗。每应用只写独立 XDG 测试目录，Notes 核 `autoos/notes` 与 `NOTES_DATA_DIR` 的真实落点。 |
| 旧件与恢复 | 无已核安装代际，先由 S 用原工具、ui980、真实两应用与服务重建隔离 A，再制备只改 Counter 加号的 B。W/V 先比独立 release、ELF、解释器、RPATH 和 store 闭包，再在隔离副本验 A → 坏 B → A → 有效 B → A。错架构、缺服务、换清单、重复字段或中断时保旧索引，原 API 重新读取 A、核文件和测试数据摘要。H3 每代交清单、恢复命令和失败记录，H4 的菜单及真窗回读归 OS-102。 |

**检查记录**　发行专树 `git rev-parse`、`git show HEAD:<path>` 与磁盘字节比较、锁和 flake 输出静态检查、`git diff --name-only 47481ad..HEAD -- flake.nix flake.lock modules profiles software`。首轮临时命令的正则转义丢失，输出名断言失败，修正命令后 exit 0，六份文件一致、四个输出，复核共 0.345s。OS 元数据校验首败见 [OS102-APP-LINKS](../DEBTS.md#os102-app-links)，不能将输入核对登记为产品或 Nix 验证通过。待 S 核 H1 并复建 H2，W 与 V 再确认构建身份及错峰窗口。

### 2026-12-20 · stage: work · r4 · S 复核 H1，接 T-02、03

- 用户指定 S 独占 AutoOS，W 仅持发行仓。主检出从 `c2ef274` 核 `6874d50` 及该版 OS-102 §9。本地四个提交只涉及 OS-103，按路径取 H1 单文件差异，`53eeab63578b18e55b3dcecff27c060543517034` 的本计划 blob 与 W 相同，未合并其他案。S 的 `/home/zpm/.codex/worktrees/os-100/auto-os`（`plan-100-dev`，已关联会话）以此为基。材料 `P=/home/zpm/autostack/plan-artifacts/plan-100/auto-os/spark/r01`，已登记在途，cache 可删。S 本轮不出机、不执行系统变更。
- H1 可作为制备依据。按 W 回执接受发行基面 `1097f41c`、锁 `aef717f9…`、四项既有输出、隔离部署与恢复约束。S 无发行检出和 Nix，未独立重读发行字节。与 OS-102 的 OS `5b82222` 比，至专树基面的 host、apps.manifest、两 app pin 与 Cargo 输入无差异。同组 detached UI `e5df9779`（含真实 UI-276 归档 `89b8491e`）、Lang `9b8f5026`、Man `664b9adc`、Down `48cd962f`、Web `10db1317` 和 OS/UI/Lang/Man 锁逐一命中 W 表。主检出 Notes、Todo 命中完整 pin，专树子模块默认空。按 pin 从本机组合仓 git archive 真实 Notes 与同级 Todo，逐文件与 git show 比对。UI-275 的 stage_counter_iteration.py 仅改加号，保留 ArrowUp 对 .Inc。按 UI 的源清单规则独立复算 Counter 5 项、Notes 28 项（含 workitemsfp），见 P/pins.json。metadata-only 在 auto-get SSH 地址重现 OS102-APP-LINKS，exit 1，0.107s。主检出全子模块健康检查亦报未初始化，不改组合和 URL。
- NVIDIA DGX Spark、Ubuntu 24.04.3、aarch64、rustc 1.100.1、Zig 0.17.1。X1 configure / verify 0.274 / 0.263s，语义指纹 `a605934d470ff7bd857a610c0b740f395f6de2e5f99a6e43b0cab7587f53c6c8`。UI-264 §9 的已批准 dev/lib 由 cache.nixos.org 同 store path 重取，核两份 FileHash/NarHash 和共同 Deriver `hd73dkpv6dx8qyq3yl4jv8iyi9955vr8-openssl-3.6.5.drv`。仅抽取 142 头、2 动态库，aunix_sdk.py import / verify 0.133 / 0.095s。X2 146 件、代际 rig5byqh… 与 UI-264、275 的独立清单 `74e009a9c3706063eb2a8019dc790bff1d19ee3b550b00eff5aad092d81b832a` 命中。此为 SDK 历史代际，锁 9ee8fa51… 与 H1 发行锁分列，H3 仍须核实际装载。
- C01 的 Notes 使用合并 Rust 后端。注册 ID `015-notes` 的独立 FeaturePack `notes-service`（17819、notes.fpack/1）与应用内数据路径分开。真实 repository.at 不读取 AUTO_OS_APP_DATA_DIR，缺 NOTES_DATA_DIR 时走 APPDATA 或 XDG 下 auto-notes/data。新增 `ace_host::tests::p100_linux_pkg_notes_uses_xdg_unless_overridden` 先报 None，exit 101，修复 `3e1abea2a8530c692b5dedc7ce297251476d23a6` 后两 ID 默认注入 autoos/notes，非空覆盖保留，Counter 不注入。test profile 冷准备 67.457s，首败和重放命令 8.314/8.147s 含再链接，各 1 实跑、41 过滤，体内各 0.01s。等待 UI-277 和 Lang-1403 约 55s。未签业务数据、Nix 或窗口。

#### T-02、03 · 首批实包与首败

- X4 以 `3e1abea` 为 OS 输入，核对 A.json / B.json 的 SHA-256 分别为 `56899864179782b63bed201c5600931efa06485d1906e0d8f8891ec55af84244`、`1011b657a90c2e93a9558e39732c30bceba81f94eeb74c7cce6265c9e04d4d52`。预制 pins.json（尚未加入批次和目标输出）为 `79e22f7b1bec9111f49649bbd9b1cc0266d607ee42bf9c8a0304582eedbade0d`。emit-aunix-a2r-app 主机工具 `34993cdd7f51141a5220749de2336b98db73070614618734ae596433e1ab602c`。A 的 Counter、Notes 用 checked-a2r、rust-ui 发射，独立逐字节 cmp 两份 source-manifest.txt 均一致。生成的 Notes main.rs 内有 repository::repo_list_active 和 SQLite 路径，Linux RQ 跳过 ensure_rqhost_ready，不自孵。两包 services 均为空，workitemsfp 面板依赖随源锁定，未签外部 Todo 业务。X3 verify 各 1/1，3.176、3.202s。用原 UI emit_v04_mutations 和真实 A 生成 B03 输入，`AUTO_OS_PLAN099_B03_ROOT=$P/b03 AUTO_OS_PLAN099_REQUIRE_B03=1` 强制旧测试命中。单测 p099_linux_pkg_matches_real_b03_counter_and_all_10_mutations 1/1，41 过滤，体内 3.97、墙钟 4.001s。候选脚本初测 5 通过、2 待双代跳过，0.308s。
- 追加用户态模拟核验，不计 Aunix。无系统安装。cache.nixos.org 两个 OpenSSL 输出和 lib_output 引用的 glibc `fsd4vbp9zjd9iaicq2fb9lpc1h5j973y-glibc-2.42-100` 均核官方缓存签名、压缩和解压后哈希。仅在 P/glibc 抽出 x64 装载器和必要库。机上 qemu-x86_64-static 8.2.2 首败 139（3.551s，-strace 重放 0.230s，QEMU internal SIGSEGV，停在 /proc/self/maps）。系统自动生成的同 PID 命令崩溃件 `/var/crash/_usr_bin_qemu-x86_64-static.1001.crash` 核属本案后移至 P/logs，同盘 1516578 B，SHA-256 `a122a0a6cb27aac8357cb9ede47b7b4be72ea32bc871c06c612274c3e5bbed8b`，其余探针关闭 core。用本机 Ubuntu 签名钥核 resolute InRelease → universe Packages → qemu-user 10.2.1 arm64 deb `92161a53740f6e18ad3aaee754ba06c80cc3c95ac09ccdcf2078ac547c8a61df`。仅解出 P/qemu/qemu-x86_64（`66a3c42b9275c8468c7b12305be1ded0264e332758bfb6c86e9a1cd476732a22`）。隔离 HOME/XDG，`-L "$P/glibc" -E LD_LIBRARY_PATH="$P/glibc/lib:$P/sdk/lib"`。A Counter `--trace-script button:+,key:ArrowUp` 重放 0.089s，值和文本 0→1→2，分派 a2r.call.10.v1、a2r.call.2.v1。普通 auto、auto-ui-tool 的 loader --list 各 0.047、0.040s。
- A Notes 缺宿主首轮 rc 1，1.707s，先碰 socket path too long，不计通过。直跑无覆盖如实落到隔离 data/auto-notes/data。改短为 P/r 下独占 socket，并像 B05 一样指定隔离 NOTES_DATA_DIR。两款 x64 原件 `--render-mode rq` 各回 rc 1，Notes 6.636s、Counter 5.139s，均在 connect 缺 socket 处失败，无独立窗回落。Notes 落到隔离 data/autoos/notes/inbox.db，schema_v=3、40960 B、四表，SQLite integrity_check=ok。无用户数据、未验窗口编辑或 H3。

<a id="h2-spark"></a>

### 2026-12-20 · stage: work · r4 · S 正式 H2 · T-02 完成，T-03 待 W

**outcome: blocked（W 复核及 H3）**。本地交接件已冻结，未推送或发送。生产提交 `41f4479bcbb3da1a16b09d648cbee2cce324d512`（含上文的 B05 修复，后续 `6b9ae7ec7f75c3effb0be213a524608b303a678d` 仅调整测试）。责任树不变。X4 冷建成功后为对齐同一修订重制 A 和 B，以下取 final 两批。上文初批只保留制备、问题追踪和已核同字节项。

| H2 接收依据 | 值 |
|---|---|
| S 保管 | P 下 `os100-h2-r01.tar.zst`，319694224 B，SHA-256 `1af730990aa1ceeeabdd3047d78d3e2a2d7ae470eefa95b989fd57fda151ee5b`。先从本节核包，再解到空目录 |
| 独立索引 | `handoff/h2.json` SHA-256 `174f022d6b224b26cd7eab46c62dff90346c3a1a39aff19a11abe48ecdd84701`。含每仓完整提交、锁、工具指纹、每件 SHA-256、两代 ELF 装载表和 2 × 8 个入口预期。无工作区绝对路径，不接受收件目录自报的预期 |
| A | `os-100-r01-final-A`，X4 清单 `a490b0b304f79ba6f943f6012fa6f11b5fd9d87fee30938d539ea89587824617`。handoff/A 16 文件 483907967 B |
| B | `os-100-r01-final-B`，X4 清单 `117b7c3b45601cba6373df72e5564138bcdba4b614244484704342cbaa7bda05`。handoff/B 16 文件 483908863 B。两代仅 Counter 的 ELF、package-manifest 和 release 三件不同 |
| 依赖 | OS 如上，UI `e5df9779214831673e3acb0bbc6b298e5e7b645f`，Lang `9b8f5026f500e4327281b604b7217e746f0b25af`，Man `664b9adc64e0fd4661a1d76222cf9c3a53658d07`，Down `48cd962fbd4ada8bdc9411ceaf1e5cdd125aace9`，Web `10db13179af1f1cf35ba9f5ca7d05bd9e37082f0`。Notes `78d2b4a77a9a604708bd6cd4eeda03ebf69538b2`、Todo `6333ada05566ac695027a28d76051090da1025e6` |
| 公共 ELF | ui-desktop `6aa42b62046e9811f51ef1c997d39e9075f998b6e63e6fe01dcf04bb7bfad7b5`。AutoMan core `19c40bf0b999c384ddcbc403f159b63c030f45dd379c2277614736c96020c5de`，UI normal `4aa3c5e31efb763e2aeef58ee8f0d6a5c44dd420856501880cc275b7051f3deb`，checked-av `d5a2dc0250438a44920fc59509088862b09661e4a9eebdf9684fba32d5036853`。ui980 的 .so、.a（337 x64 成员）与 stamp 摘要完整匹配 UI-266 §9 |
| ABI | Linux x86_64 GNU 2.42，7 个可执行文件用 `/lib64/ld-linux-x86-64.so.2`，glibc 最高 2.39。ui980 .so 最高 2.34。均无 RPATH / RUNPATH、X11 NEEDED。桌面、两款 UI 工具和应用直接依赖 libssl.so.3、libcrypto.so.3、libm.so.6、libc.so.6、ld-linux-x86-64.so.2，AutoMan 无前两项，provider 仅末两项。会话动态库与实际 maps 仍须目标端另核 |

| 应用 | source SHA-256 | ELF SHA-256 | 包外 auto.release/1 SHA-256 |
|---|---|---|---|
| Counter A | `c1f155e256dc26a52322994d558421a71bf7d73378aaad137aeaf8d7b1780470` | `407860966ca727a5e95a791f1c5136cb7ec8d110486e49469a03121bde2d9f0f` | `8feb40e226c770caa8751d8eee86f79928c483d7eeee4bd6afa29c3e99029ff7` |
| Counter B | `d61bd849f4b9e3b4cdd640e4b0141e6664c47185b1d277b78fcacfd93cd0b425` | `e90025341f88b206eb2062e9ed59d5cf13b78b374dcf47776a945fda1407f9f1` | `54f8110d8aef6aa52e0207eb6054d938ef4258b603c9a7f4c67fa2fee8cefa2e` |
| 015-notes → notes A/B | `4bbb821cc41c679f0c08d3d74c3555beb7e7e6084e30817f376b05844b17dead` | `d7c219d8f40a8b24ae2ba55b242eebb4f0c798599b6036a5c88c1319f95972bf` | `c89206be4f00aa7d3f78e92da270bfcda2243ce91cc2991987bd3cf09df2674b` |

**制备重放。** 使用同组冻结仓，P 取新轮次。按上文 X1、X2 与 UI-275 的 stage_counter_iteration.py 制备 samples，真实两仓按 pin 同级展开到 sources/apps。每代从六仓 Git 和锁构造 `auto.aunix-batch-inputs/1`，四个 required 项依次为 counter、notes（kind 为 a2r-app，项目分别指 samples/代/examples/ui/002-counter 和 sources/apps/auto-notes，emitter=auto，services=[]），tools-normal、tools-checked-av（同名 kind）。UI 根执行 `python3 -B scripts/build_aunix_batch.py --inputs "$P/$g.json" --out "$P/$g-final" --work "$P/cache/x4" --zig "$ZIG" --toolchain "$TC" --sysroot "$P/sdk" --sdk-sha256 "$SDK_SHA256"`。两轮复用 target，X4 独立锁审计只新增 Counter 的 a2r_biz、autonix-counter 和 Notes 的 autonix-notes。按 UI prepare_autoui_linux.resolve_cross_env 的同一 X1/X2 环境，对 OS 运行 `cargo build --locked --release --target x86_64-unknown-linux-gnu -p os-desktop --bin ui-desktop --message-format=json`，显式使用同组 P/cache/x4/target-a2r-apps，按唯一 executable 收件。另以 dev 在 P/cache/dev 制备 Spark B05，摘要 `efdd208417d8833ba13707423fec9dbff13371fcbe750e9fc64ffeef4f248944`。

按 `h2.json.pins` 的字段从独立来源记录、两份构建输出、桌面和 host 工具形成生产者 h2-pins.json（本轮 SHA-256 `6924bc859be4e853364acd6fb18000faf1b0d6a840a77fbfbd36c08207f57a1f`）。源身份按 UI collect_canonical_source_manifest 的排序、路径和 LF 规则从固定源重算。批清单含时长与本机路径，重建需另开批号、重新出具凭据。OS 专树执行：

```bash
python3 -B scripts/prepare_m35_release.py --pins "$P/h2-pins.json" \
  --desktop "$P/ui-desktop" --launcher "$P/cache/dev/debug/ui-desktop" \
  --a "$P/A-final" --b "$P/B-final" --out "$P/handoff"
```

**接收与恢复。** W 在 Windows 只离线验 SHA、文件和源码。V 在获准 x64 构建机与隔离副本核执行位、B05 和 Nix。下例 PAIR 指独立解包的 handoff，g 依次 A、B。check 无编译或执行候选。preflight 仅供 Linux 在身份已核后执行，实际菜单另加 `--menus "$MENUS"`，名称按索引四项 menu。原字节变化或新增包装层须交独立 H3 变换清单与重验，禁止改写 H2。select / current 只用于独占可写的隔离双代副本，不写 Nix store。

```bash
seal=174f022d6b224b26cd7eab46c62dff90346c3a1a39aff19a11abe48ecdd84701
gate=(python3 -B scripts/m35_release_candidate.py --pair "$PAIR" --sha256 "$seal")
"${gate[@]}" check --generation "$g"
"${gate[@]}" preflight --generation "$g" --launcher "$PAIR/$g/bin/ui-desktop"
"${gate[@]}" select --generation "$g"
"${gate[@]}" current
```

#### S 的验证记录 · V-01、03 及后续离线准备

专树工作、输入与脚本见上，均在 P 记录 argv、退出和时间。每日 Rust 为 test/dev，正式交叉发行物单独制备。下表单位秒。未单列的发现、清理与子项准备在命令内，未独立计时，未跨平台折算。空闲检查覆盖全机 Cargo、nextest、rustc、Zig、链接器、GUI 与 Python 作业。前述等待约 55s，后续因 Lang-1403 的 prepare_1403/1398、aggregate、四包准备、fixed-tests 与 ace-native 再等约 75、10、32、6s。无占用时开批，执行期间其他会话有新作业，未干预。专树、P 和 W 发行树保留在途。

| 实际范围 | 结果和排除 | 制备、发现、执行与墙钟 |
|---|---|---|
| UI build_aunix_batch.py，四件全部 required，无 --only | 初 A、final A/B 各 4/4，无失败。冷批清单 `47e980bf53e1f3380f552094cebef7e168c917e7c2106418d0abc6b1c556b076`。冷/温 A 应用全同，工具文件全同，工具清单差时间和 provider 路径 | 冷制备 814.048，温 A 75.980、B 64.199。final A 分项 Counter/Notes/normal/checked 为 14.726/55.198/2.661/2.223，B 为 12.271/48.147/1.203/1.933 |
| 两份工具全表、UI 原 verify_batch_candidate / atomic_switch_current | 两代各 117+56 文件全核。注入 promote、index 各自保旧，切 B 再退 A 索引原样。X3 verify B Counter 1/1 | 1.326（注入 0.000849/0.001219），B 验包 1.824 |
| SDK probe、五组 cargo tree --locked --offline --target x86_64-unknown-linux-gnu -e normal,features | 链接成功，模拟执行 compile_ver=runtime_ver=0x30600050、ctx=1。桌面、UI 普通/受检、两应用 5/5 无 x11-dl 或 linux-x11 | 链接 8.493，执行 0.130，树检查共 1.643 |
| OS 构建、prepare_m35_release.py | x64 实包、主机 dev 均成功。制备时逐包经原 B05，签出 H2，解包复核两代 32 文件 | 交叉 116.301，dev 14.249，双代制备 11.797，打包回读 3.513 |
| `cargo test --locked -p os-desktop --bin ui-desktop` 加 linux_pkg、ace_host，分别 --test-threads=1 | 4/4、9/9，过滤 38、33，重叠 4 项。真实 B03 强制启用。p064/075、p099 发行单条/数组/apps、重复包、服务缺失及有效绑定、自递归和两模式保留 | --no-run 8.593，Cargo 准备 0.61/0.28，测试 4.00/3.56，命令 4.669/3.902 |
| Python unittest discover，test_m35_release_candidate.py、UI test_aunix_batch.py | 7/7、7/7，均零跳过。原 Notes 9.671266，拆为独立副本并发检查菜单和 ELF，保留全部断言 | 初次实包 13.725。最终 OS 发现 0.028、7 例 11.543、总 11.629。§6 原命令复验 11.543，UI 执行 0.008、总 0.080 |
| `m35_release_candidate.py preflight` 原生 B05，传已核 --launcher | 两代各四组，显式参数覆盖错误环境、环境独立解析、菜单 Exec 复算。再加 --menus 对照 x64 实际生成件各 4/4 | A/B 4.785/4.814，菜单重验 4.777/4.783 |
| 用户态 x64 实包，非 Nix | loader --list 16/16，B05 --render-desktop-entry 和 --verify-only 各 8/8，默认无 release 两次拒绝。解包副本逐项拒绝重复包、错产品、B 配 A、错模式、真 ARM64 ELF、越界、自递归菜单、重复字段、开发发行状态。真实示例 pac.at 替入独立来源表后拒绝；恢复副本递归比对一致 | 4.430（单次 B05 最高 0.423），9 项拒绝与旧例 1.786，恢复 diff 0.448 |
| 隔离双代副本 select/current | B 换 A release、丢 provider、桌面空写、Notes 翻 1 字节、os.replace 注入失败，各次重读索引、复核 A 全件、实跑 A 轨迹。有效 B 再退 A 同验 | 共 5.638，五种控制 0.390/0.451/0.594/0.421/0.872。另用公开 CLI 重放 A/B/A 3.854 |

新测按完整用例含 setup 和清理计。Rust `ace_host::tests::p100_linux_pkg_notes_uses_xdg_unless_overridden` 的 test profile 首次独立重放见上。Python 实包设 `AUTO_OS_H2_PAIR=$P/handoff`、`AUTO_OS_H2_SHA256=$seal`、`AUTO_OS_H2_LAUNCHER=$P/cache/dev/debug/ui-desktop` 和独立 TMPDIR/XDG。Python 3.12 的 `test_m35_release_candidate` 下 Candidate.test_external_digest_and_duplicate_fields（包外摘要/重复键）0.003503，test_matrix_and_distinct_versions（同数换格/同 ELF）0.005234，test_reject_partial_or_mixed_generations（逐件删项/外部凭据互换）0.019470，test_switch_preserves_a_on_damage_or_failed_replace（失败保旧）0.032295，Producer.test_required_components_and_independent_source（必需项/源/路径/工具）0.000743，InstalledInputs.test_real_counter_cross_generation_release_and_installed_menu（跨代/菜单）3.890305，test_real_notes_menu_release_and_elf（真包与变异、恢复）7.591304，均 ≤10s。

B trace-script 0.079s。B 只有加号对应 a2r.call.10 增量改为 2，ArrowUp 仍经 a2r.call.2 加 1。X4 与隔离视图各自切换。隔离视图 A 的 current.json 恢复为 `5341fd3114d302c5c6baa5ffac9a17266d4d3ac43bc3e4e0f07453a7130381d0`，Notes 的空初始化库副本始终 `3a77a5944cbccdfd8884b08fd8009259177a8fe990c742056688e8e0c4878547` 且 integrity_check=ok。保留 V-05 安装态和真实数据读写待验。rustfmt --check 首轮 0.052s 报两文件既有差异和新增测试两处；已格式化新增块，以 53eeab6 为基逐行核 rustfmt 增删集无新增（0.217s），整文件旧差异仍在。OS test 的 ace_min.rs:297 unused parsed、dev 同文件等 5 条及依赖旧警告保留，未改其余模块。

#### 里程碑双端交接 · M3.5 / auto-os / PLAN-100 r4

以下均以本节 H2 为唯一版本依据。尚未合入。未收到或未验证安装代际时保持现有系统不变。任何新包装字节、服务或菜单变化均按影响重跑。

| item / owner / target | 动作、独立预期与回退 | 时机和阻断 |
|---|---|---|
| OS100.H2 / W 发行专树 / Windows-native 只读 | 按本节核包和 commit，复算 A/B 16 件及 8 格键、核 015-notes → notes 与合并后端。验错误输入、同代工具和外部 release。保留上一件 | 待 W 复核回填 T-03。S 未跨机发送 |
| OS100.H3 / W+V / Aunix-x64-CLI | 以 H1 的 1097f41c 为起点，W 给实际修订、flake.lock、测试包属性和允许变换，V 给真实 x64 builder、系统代际、独占时段。按 §6 交两代 drv、store、闭包、ELF 前后、服务、菜单、可重建清单和拒绝记录。真实隔离副本验证 A→各坏 B→A→有效 B→A，核旧索引及文件、数据库副本 | T-04～08、AC-02～05 待 H3 与目标非图形检查。无现成桌面属性，未联机、未构建 Nix、未执行系统 switch |
| OS100.W3a / UI-278 / Windows-native | 旧引擎、候选、服务绑定、CLI 和 Windows 包入口不降级，旧 p064/p075 保留，回退上一版 Windows 候选。Linux 入口只在 launch-installed 下改 Notes 子进程环境 | 集中待验，Windows 不执行 Linux |
| OS100.H4 / OS-102 V-05、06、09 / Aunix-x64-Wayland | 按 entries 中 product × entry × mode 的八格逐代复算。ROOT 取当代已核不可变安装视图，DESKTOP=ROOT/bin/ui-desktop，PKGS=ROOT/share/autoos/packages，RELEASE=ROOT/share/autoos/releases/APP_ID.release.json。rq 先用本代 checked-av/bin/auto-ui-tool rqhost --pipe 与 AUTO_RQHOST_WELLKNOWN 对应的独占短名称，缺宿主或 EOF 要关闭。按真实菜单和 CLI 比对 PID、ELF、动态库、Wayland、服务和包只读。加号再 ↑ 依次 A 0/1/2、B 0/2/3、恢复 A 0/1/2。Notes 隔离 XDG，清空外部 APPDATA、NOTES_DATA_DIR 后新建“OS-100 备忘录回读”加本轮唯一键，保存重开、写失败重试、坏 B 与升级恢复后核原文和摘要，独立覆盖另验 | H3 后现场接手。D04/D06/J02 仅可预审，无 H4 不签采用 |

S 保留 `plan-100-dev` 及五个同组只读依赖、P 与未决交接。恢复条件为 W 独立复核和 W/V 实包输入及获准窗口。T-09、10、SD-01/02、独立复审、合入、归档和清理未执行。

<a id="h2-windows"></a>

### 2026-12-20 · stage: work · r4 · W 独立接收 H2 · T-03 完成

**V-01 通过，V-03 的候选接收范围通过，放行 T-04。** 主检出核 AGENTS、OS-100 全文和 OS-102 §9。首次 Git 代理 shell 报 exec 不可用，改用本进程的 Git Bash SHELL 和严格 SSH。fetch 后 pull --rebase --autostash --no-recurse-submodules 快进 23 项至 `389607384621b77ac6073f6b2ae1a8b4a15d528b`。未提交差异（去 index 行）和未跟踪文件摘要前后一致，未改子模块。只从 origin/plan-100-dev 的 `6b9ae7ec7f75c3effb0be213a524608b303a678d` 读取脚本，和 H2 生产提交 `41f4479bcbb3da1a16b09d648cbee2cce324d512` 仅测试文件不同。三份 Git 原字节 SHA-256 按 m35_release_candidate.py、prepare_m35_release.py、tests/test_m35_release_candidate.py 顺序为 `33130cafaf8b18bdb58946fa269cddb81137373c19b55a78a798f13b91b699a9`、`c2bd90015be367ea8d8e8ed7b57dab86b9dc4c66c176188603fd6e127ccfd077`、`2d183655f2d55be58311567f107c6ec84d2599ce42ac3f141964ea7c378f737d`。实施树仍归 S。

已登记 W 的 `R=D:/autostack/plan-artifacts/plan-100/auto-os-distro/r02`。按 Lang-1389 §9 ED25519 严格校验，实际 SSH Host 为本机已登记 IPv4 项，zpm、spark-805f、Linux aarch64 一致。只读 SCP 取 S 的 P/os100-h2-r01.tar.zst，33.732s。长度 319694224，Get-FileHash SHA256 命中 [S 的两个包外值](#h2-spark)，先核包再向全新 R/extract 以 tar data 过滤器解出 78 项，合计 37.019s。Pair=R/extract/handoff。保留原件，未用开发隧道。

| Windows 原生 Python 3.14.2，只读收件及副本 | 结果与计时（秒） |
|---|---|
| R/os 内 `python -B scripts/m35_release_candidate.py check --pair "$Pair" --sha256 "$Seal" --generation $g`，Seal 取上文 H2 包外索引摘要 | A/B 退出 0，0.407401/0.350380，各 16 件。未执行 ELF 或 Linux 测试 |
| R 内 `python -B receipt.py`，独立标准库解析 ELF 头、动态段、版本需求和 ar，重构产品、参数、菜单名、RQHost 及业务预期 | 退出 0，墙钟 1.101049。A 483907967 B、B 483908863 B。32/32 文件，16/16 ELF，16/16 格，SHA 和 ABI 全同 S 表。两代仅 Counter ELF、包清单、外部 release 有别。独立表 independent.json SHA-256 `3891d9e03d9639b4767874048fcfb65cca9ee1bd1555e24c8e0f59fb705259e8` |
| `python -B source_verify.py`，按冻结 Git 对象的相对路径排序，逐行 path、空格、文件 SHA、LF，含 deps | 退出 0，1.083920。六仓提交、五根锁（含 Web，Down 无）、两 gitlink、Counter 5 件、真实 Notes 28 件含 Todo 4 件与 S 表一致。只改加号增量一字节，上键仍 .Inc，源预期 A 0/1/2、B 0/2/3。旧示例 17 件摘要 `4d9021aab5743bcf2b5e829410089fa4313b3406ff745423d3eed7c393de39d7`，仅换 pac.at 得 `e0f38fb4deb7d805eff21d8da07b401201fe99d1f92d18fae77a9e9ecf4104dd`，均拒绝 |
| `python -B faults.py`，独立 B 副本，逐次复原 | 退出 0，准备 0.187157，总 2.987982。前后阳性 rc0 0.388332/0.356039。删 provider、换 A release、Notes ELF machine=183、旧示例源摘要、重复 app_id、包内菜单指向桌面均由 check 在文件集或摘要处拒绝 rc1，0.079123/0.363722/0.385565/0.343144/0.380202/0.346635。B05 细分语义另在 V 验 |

独立核 `015-notes` 对应包 `notes`，两应用 services=[]。Notes 源和 ELF 有 Rust 合并后端、SQLite、inbox.db，未依赖注册的 notes-service:17819 / notes.fpack/1。B05 保留非空 NOTES_DATA_DIR，缺或空则两种 ID 均注入 XDG_DATA_HOME/autoos/notes，避免直接运行时的 APPDATA 或 auto-notes/data 回落。normal/checked-av、AutoMan core、ui-desktop 对照 S 表。ui980 的 so、a、stamp 各代与 UI-266 同，a 各 337 个 x64 ET_REL。X1、X2 按 UI-264/275 核历史来源与摘要，主机工具、SDK 和生成锁本体未随 H2，未重新构建。以上静态操作无合批等待，发现和清理未单计，无新增产品测试。保留 OS102-APP-LINKS、H3 安装态及 H4 待验。

<a id="h3-windows"></a>

### 2026-12-20 · stage: work · r4 · W/V H3 · T-04 完成

**V-02 通过，W/V 已交非图形候选，下一步 S 接 T-05～08。** S 仍独占 AutoOS 实施。V-03～05 的来宾实测可按下文复核，T-08 冻结和 OS-102 的 H4 未签。OS-100 保持 executing 4/10。无安装态采用、真实菜单交互或业务数据通过声明。W3a、D04、D06、J02、SD-01/02 和最终 review/merge 不在本次签收内。

#### 源、来宾与取件

- 发行专树及主检出见 H1。fetch 后 main 仍为 `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`。实际交付 [codex/plan-100-windows-h1 · 6151fbd](https://github.com/auto-stack/auto-os-distro/blob/6151fbd72a5c5162f44d02f5760a7b2a1819c9f6/docs/plans/OS-100.md)，完整提交 `6151fbd72a5c5162f44d02f5760a7b2a1819c9f6`，tree `a5eccb463a86ec76e45889395e1550a8f1ee7c50`。Windows `git archive --format=tar` 此提交得 SHA-256 `823e79c8db251c841314041a55431e26b0ff0d5c871c41a39fe521ca69951990`，向来宾独立轮次送件复核。flake.nix `98952ba3c5336ccaa7716865a8486a890130dae3509c918713381483febe5e5a`，flake.lock `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`。原四属性保留，modules、profiles、catalog、安装器、系统及用户 profile 零改动。两仓仅推指定分支，未合入发行或 OS 实施树。
- 直达原生 Windows SSH/SCP，核 Lang-1389 §9 登记的 Aunix ED25519。B 临时访问已撤，W 已按独立 H2 接收后经 Windows 直送本案输入，未借用 C、未装新密钥、未声称重跑 1389 工具。来宾 `visus@nixos`，VMware20,1，Linux x86_64、NixOS 26.05，Nix 2.34.9 daemon，sandbox=true，builders 为空，同机本地离线构建和消费。受控非图形时段 01:57:11–02:15:02 +08，独立轮次和 flock，分批前查 ps，无其他构建/桌面测试，等待 0。开始和结束均为 `system-8-link`，磁盘与运行代际 `/nix/store/rig5byqhf47sgywip89qxqxb13adjyc5-nixos-system-nixos-26.05.19800101.dirty`。来宾 /etc/nixos/flake.lock `9ee8fa51e5e8ccbee56177339e9c2934f9383dd2cb848e108f3d930d1b3af675` 含额外 autoinput，nixpkgs URL、narHash 与 H1 相同且缓存命中。全程未运行 WSL、未制 ISO、未 switch、未碰用户应用。
- S 取件根为来宾 `/home/visus/plan-artifacts/plan-100/auto-os-distro/r02/`，W 根为 `D:/autostack/plan-artifacts/plan-100/auto-os-distro/r02/`。两端在途保留至本案合入。H2 为 [S 表](#h2-spark)的 319694224 B 原包和索引，Windows 转送 9.191s，V SHA 核 0.317s，`nix-store --add-fixed sha256 os100-h2-r01.tar.zst` 2.044s → `/nix/store/ig416j8ibadvf0ycrw5kpy0pr20qvs98-os100-h2-r01.tar.zst`。只取固定输入，不从待验目录补签。

| 两端取件（均在根下，索引在 W 的 h3/ 内） | 字节 | SHA-256 |
|---|---:|---|
| `os100-h3-r02.tar.zst`，解至新空目录得 h3/，内含重放 README、逐件表、闭包、菜单参数、原始拒绝及恢复回执和探针 | 32286 | `5d4aabb55d5613387fce5885cc7b6dfafe2d7a5bd2cc1ffcc634d53ddb7d44d6` |
| `h3/h3.json`，V 另有根下同字节 h3.json，先核本表再核 receipt_files 26 项 | 6772 | `f72ab585354ab61681f19af8dfe85e9fc4a9ae2942359769db8c728ffe153eac` |
| `os100-h3-store-r02.export.zst`，两代完整闭包导出，内容核验用，未导入或变更信任策略 | 339701651 | `7cae3806630da83bbeae83d598812e90527a2198792ee41d508bc68ce36b2642` |

#### 最终构建与字节对照

| 代、实际 packages.x86_64-linux 属性 | drv 与 OUT（均前缀 /nix/store/） | OUT NAR、完整闭包、逐件表 |
|---|---|---|
| A · `m35-desktop-a` | `jbcb0n82cahxvgwrcv47b3zka64806lr-aunix-m35-desktop-A.drv` → `b487nqvr7j6yw93rq5iwxky8ahwlp3lx-aunix-m35-desktop-A` | `sha256-C4wEfI0a0hq6BSRioJQiMxHh0zuqtVw78oxl54UUlAE=`，30 路径 560973360 NAR B，A.closure SHA `cf6f5cfba02d551064bc681700353927fdff048790a6308ab47237e89477f38d`，A.audit.json `26f1209ec1fc7b2ac02251ab4e25a0bc25cdba2d8aa50f7d80ab4deed7534ce7` |
| B · `m35-desktop-b` | `kb0r1bambq69zad6315srsyjwdmrp80m-aunix-m35-desktop-B.drv` → `k5hl418nf8qcgm5nigfv7rykhvii48v1-aunix-m35-desktop-B` | `sha256-J9iRfY+d931LSzkU5ZSHN0LK/KGNI/qYIFCtmy/x/Gc=`，30 路径 560974256 NAR B，B.closure SHA `fe5db09680c8e3568168dae75be43edff5b83847692275064b4459ec806c414e`，B.audit.json `631dafa5075edd76661a727eee1ac1bdbb7b89f597d59910df19b92b394e17f9` |

每代 ROOT=`$OUT/payload` 原 16 件全等 H2。固定原包加包外索引双校验，A 或 B 任一输入不符均失败。runCommand 无 fixup、strip、RPATH 注入或 patchelf。Nix 只规范时间和权限。另加原 h2.json、bin/m35-session 和四份 share/applications 菜单。每代 22 件 SHA、权限、大小及八件 ELF 的前后对照见 *.audit.json，*.nar.json 给全闭包的 NAR、大小和引用。PT_INTERP、直接 NEEDED、GLIBC 上限与 H2 表相同，RPATH/RUNPATH 均空，ui980 .so 无解释器。

`m35-session` 先确认 /lib64/ld-linux-x86-64.so.2 与 `hdbkdfbfblpp8xsgmy05mzfmanvry8cw-nix-ld-2.0.6` 同文件，再对子进程设 NIX_LD、NIX_LD_LIBRARY_PATH 和 XDG_DATA_DIRS，去 DISPLAY 和旧加载覆盖。GNU readelf 2.46 `-WhldV` 与固定 loader `--library-path "$NIX_LD_LIBRARY_PATH" --list` 实测 16/16。解析到 `fsd4vbp9zjd9iaicq2fb9lpc1h5j973y-glibc-2.42-100`、`kysvfcf8d8v26rr32xfqji8ri2lczlqk-openssl-3.6.5`。同代闭包含 Wayland、XKB、EGL、Vulkan 和字体库。GL 传递引用含 X11 库，H2 无直接 X11 依赖，loader 列表无 X11/xcb。实际 dlopen、进程 maps 及纯 Wayland 连接须由 H4 实测。

#### V-03～05 交 S 的非图形实测

- 每代两应用 × cli/menu × independent/rq 的 argv、真实菜单名、服务和 RQHost 预期见 *.audit.json 的 entries。以 W 独立表复算，实际 Exec 与 CLI 同指 `$ROOT/bin/ui-desktop --launch-installed $app --render-mode $mode --packages-root $ROOT/share/autoos/packages --release-manifest $ROOT/share/autoos/releases/$app.release.json`。B05 渲染 8 份菜单逐字节相同。显式参数覆盖错误环境和纯环境解析各 8 个阳性。另逐格取菜单实际 Exec 或独立 CLI 参数再加 --verify-only，核实 16 个 target 与 ELF 摘要、无 spawned。无默认 release 时两代 Notes 都拒绝。单独的 os100-fixture 仅验证服务缺绑定拒绝、提供非空绑定可预检，未联网、未改 H2。实际包仍 services=[]。
- 现场菜单消费者和 CLI 均从 `"$OUT/bin/m35-session" <命令> ...` 进入单代隔离会话，不能直接把菜单注册到现有用户。rq 预期 `$ROOT/libexec/autoos/tools-checked-av/bin/auto-ui-tool rqhost --pipe "$AUTO_RQHOST_WELLKNOWN"`，客户端同一短名称。依 S 的 H4 行核 A/B/退 A 轨迹、Notes 中文唯一键存读、失败重试、XDG 与独立覆盖，宿主缺失、失联和恢复。真实图形、服务可用性、业务数据及旧 Windows 兼容均未在此代签。
- 隔离 pair 由两个真实 store 的 payload 各复制一份。每步重新解析 current、重算选中 16 件、执行 Counter independent 与 Notes rq 的 B05 预检、核 SQLite 哨兵行及 integrity_check。A → 坏 B release 翻位 → A → B 的 Notes manifest 半写 → A → B 索引写完但 os.replace 注入 EIO → A → 有效 B → A。三次失败均无错代或残余索引。A/B 的排序文件表摘要分别为 `ba1cb1c55885d0f780a7c516fae16cc3a15b25a894b23c58dff2062a2cc9278a` / `9a9a8854dd0a5c75cfccfd5ff0702f60d9f2e5b3d6315edabf79b1d926a47de8`。索引分别为 `5341fd3114d302c5c6baa5ffac9a17266d4d3ac43bc3e4e0f07453a7130381d0` / `8f822efa910794bee6675b9796c915e44478454e65fbad22505f53b6255b5d11`。最终 A，合成测试库始终 `04c94f8ae528eb41305cfc7854ea41d8dbc8a1dfa59e012ec8cc8dd13b4cb019`，未启动 Notes。故障时保留原副本，重新从已核 OUT 复制两代到新目录，用 H2 外部 seal 执行 select A 和 current，重比上述值。不得修改 store。

#### 命令、首败及重放

完整命令见发行提交的 docs/plans/OS-100.md 和 H3 README。来宾 PY=`/nix/store/5kch0g07ii0z2f51153pz793f3bk6acd-python3-3.14.7/bin/python3`，RE=`/nix/store/g2i5zxslx9msaqjy14hdp2af064i9pbv-binutils-2.46/bin/readelf`。以下均为秒，成功退出 0，预期负控和首败另列。未单计的发现、清理在各命令内，在途材料未做归档清理。Windows 只收件和静态复算，构建与 Linux 测试都在 V。

| 范围 | 观察、时间与恢复 |
|---|---|
| 源、锁与输出 | 34a34bf 首次 `nix eval --offline --no-write-lock-file --json .#lib.configSummary` 90.912，check-config 0.124，6 属性 0.153。无固定输入 build A 3.494，rc1，requireFile 明确要求 H2。补件后初构 12.968/11.094。会话探针 rc1，readlink -f 实值 bin/nix-ld 而期望写成 libexec/nix-ld，后者本身又是链接。两份初产物作废。2a2c5e9 改用 -ef 比同一文件，增加会话实测。6151fbd 固定直接加载已验脚本字节，附发行说明。 |
| 正式制备与闭包 | `nix build --offline --no-write-lock-file --no-link --print-out-paths .#$attr` 修复后 9.216/9.165，--rebuild 13.292/11.399。最终提交再次 --rebuild 32.384/7.929，均同 drv/OUT。每代 `nix-store -qR` 0.027/0.047、`nix path-info --offline --json --json-format 1 -r` 0.030/0.047，最终 `nix store verify --offline -r --no-trust` 内容核验 30/30 各 2.227/0.483。audit.py 0.619/0.523。未导入不受信路径。 |
| 发行门 | 最终 configSummary 83.449，与前两次逐字节相同，SHA `a6ea89c9f3de4c31b33b98828fd4c1b4770d450c7a8cf0cc4413d56f341715ab`。test-config.py 首轮 1.164，外层 rc1，子 shell 找不到 python3 rc127。仅为本命令把 PY 所在目录加入 PATH，重放 23/23 1.012，最终 23/23 0.796（体内 0.743171）。`nix flake check --offline --no-build --no-write-lock-file` 59.958，通过。Live 评估提示 boot.zfs.forceImportRoot 仍为默认 true，未改系统设置。说明中 Bash 语法检查 0.026。 |
| 新增测试 | `python3 -B scripts/test-m35.py` 2/2，无跳过，总 0.333。Packaging.test_file_set_and_bytes 文件集与翻位 0.011558，test_untrusted_index 拒自报索引 0.004008。`scripts/check-m35.py G OUT CHECKER` 以真实 B05 核会话、菜单及显式/环境解析，A 1.898、B 1.773，均 ≤10。 |
| OS 实包 | 从 6b9ae7e 三份脚本，AUTO_OS_H2_PAIR=隔离 pair、AUTO_OS_H2_SHA256=H2 seal、AUTO_OS_H2_LAUNCHER=A 的 ROOT/bin/ui-desktop，经 m35-session 执行 `"$PY" -B -m unittest discover -s . -p test_m35_release_candidate.py -v` 7/7、0 跳过，执行 4.860、墙钟 5.218。current A 0.433、check B 0.449。matrix.py 16 格 + 两默认拒绝 + 两服务夹具 0.904。 |
| 负控 | reject.py 1.081，外层 rc1，ARM 变异首次 B05 rc0。独立句柄证实仍为 3e00，探针缓冲未刷出。reject2.py 加 flush 和跨句柄重读，1.324，12/12 rc1，含默认缺件、错模式、重复包、换代、错应用、重复键和身份、错发行状态、自递归、越界、ARM64 machine=0x00b7 和 ELF 单字节。另错代安装菜单拒绝，复原前后阳性通过。详见 reject2.log，旧失败保留。 |
| 回退和交付 | 制备隔离副本 1.670，recover.py 6.647（准备 0.547980，六步 2.048398/0.626497/0.505995/0.848845/0.858419/0.973883）。`nix-store --export $(nix-store -qR "$A" "$B") \| zstd -T2 -3` 4.363，zstd -t 3.668，W 收件与 SHA 25.878。Windows Python 3.14 `python -B h3/check_export.py h3 os100-h3-store-r02.export.zst` 7.144520，无解包执行，独立解析 31 份 NAR、1855 文件和 168 链接记录，核引用、大小、摘要及两输出 44 件。W 封装与回读 0.029538，V 回核索引及 26 件成功。 |

W 不推进 S 的 T-05～08。先由 S 核 H3 独立摘要、复算路径与拒绝记录，再按 §8 交叉检查、冻结、交 OS-102 V-09 和 UI-278。保留 W/V、S 的专树及各自轮次，禁止把首次失败产物作为回退基准。

<a id="h3-spark"></a>

### 2026-12-20 · stage: work · r4 · S/V 复核 H3，T-05～08 完成

**outcome: pass · execution_done 8/10 · next: T-09 独立复审**。本次冻结仅覆盖 OS-100 的 H1～H3 和非图形恢复。W 在 `348f8cf`、`62c02979a98cf318ef37ad71386ec53b8feda02b` 交付的独立结果与本轮相符。未签 H4、W4 和正式发行采用。

- S 主检出 fetch 后 `git pull --rebase --no-recurse-submodules origin main`，接 `d690d9ec23515532a37d76a6888c9f59b96eee1f`，保留并重放原 OS-103 文档提交。计划只在 main 回填。`/home/zpm/.codex/worktrees/os-100/auto-os` 的 `plan-100-dev` 由 `6b9ae7e` 前进至 `a3c84ad7dd4c4780a45221eec927865929e52f95`，仅新增 `scripts/check_m35_h3_matrix.py`，SHA-256 `179474fd446886a410f53d17e03e4df5bbcb1f012e0041e37a795b3e15bd322f`。相对 [H2](#h2-spark) 生产提交 `41f4479bcbb3da1a16b09d648cbee2cce324d512` 仅测试和核对脚本不同。沿用该表六仓、五锁、工具、SDK 与两代输入。未改候选和发行仓。
- V 按本轮授权重新检查非图形窗口。03:07:24 +08 核原 SSH 别名和登记 ED25519，`visus@nixos`、VMware20,1、Linux x86_64、Aunix 26.05、Nix 2.34.9、sandbox=true、本机 builder。03:09:33～03:14:13 分批查占用、flock 互斥，均无需等待。首尾 `system-8-link`，运行与磁盘均指 [H3](#h3-windows) 的 `rig5byqh…`，系统锁未变。SSH 只用于本轮取件和重验，信任依据为 Git 回签与独立封印。未恢复 B 授权，未导入闭包、制 ISO、switch、修改用户应用数据或注册菜单。
- S 新轮次 R=`/home/zpm/autostack/plan-artifacts/plan-100/auto-os/spark/r03/`，V=`/home/visus/plan-artifacts/plan-100/auto-os/r03/`。两端 `os100-spark-r03.tar.zst` 31682 B，SHA-256 `3ca954c3668792c4bfbc78ae87a7c9fb9b4d9c0441a3c9542686f9a4e0f34650`，含 V 的 logs、checked、owner 和冻结检查器。S 核回执中 82 个文件的清单、33 条计时记录，`logs/matrix.log` SHA-256 `3d74492ec42063308154a78946704cdc8bb131be48656331aa0a1119be5a65f8`。原 H2 r01 与 W/V H3 r02 只读，分仓保留各在途轮次，原始件不入 Git。

#### T-05～08 · 核验与时序

下列时间为墙钟秒，除另列拒绝及旧债外退出 0。V 使用 H3 同版 CPython 3.14.7（启用断言）、readelf 与同代会话，隔离 HOME、XDG、TMP，不接图形。发现和临时夹具清理计入各命令，未做归档清理。复现从发行提交 `docs/plans/OS-100.md` 及已核 `h3/README.md` 开始，每次改用全新工作目录。

| 门与归属 | 本轮实跑、独立复算和证据复用 |
|---|---|
| V-01 / AC-01 | S 只读核对 `codex/plan-100-windows-h1@6151fbd72a5c5162f44d02f5760a7b2a1819c9f6`，与 H1 的 `1097f41c` 比仅 7 文件。Git tree、tar、flake.nix、flake.lock 与 H3 表全等。重算 H2 原包及外部索引，取 H3 回执 1.036、完整导出 28.861，先核表内长度和 SHA-256，再向空目录解回执，拒绝越界、重名和特殊文件。S/V 重核独立 h3.json 及 26/26，H2 索引同一枚。来源负控、全部源文件和 X4 制备沿用同字节 T-02～04。 |
| V-02 / AC-02 | V `check_export.py` 4.324 核 31 NAR、1855 文件、168 链接记录。真实 store 两代各跑 `nix-store -qR`、`--deriver`、`--dump`、`nix derivation show`、`nix path-info --offline --json --json-format 1 -r`（A/B 0.169/0.148，drv 0.042/0.052）和 `nix store verify --offline -r --no-trust`（1.414/1.170）。复算 drv、OUT、NAR、引用和大小，30/30 各一，去重 31，与 H3 表全同。`audit.py` 0.451/0.409，两份审计逐字节重现。S 另按 H2 和实测输出复算 0.028。每代 16 件原样，加 h2.json、会话和四菜单共 22。八 ELF 含两工具、ui980、AutoMan core 及应用，解释器、NEEDED、空 RPATH/RUNPATH、实际 loader --list 相符，每代七项动态加载候选均在闭包。无直接或 loader 解析的 X11，GL 传递引用及现场 maps 交 H4。 |
| T-05 · V-03 / AC-03 | V `scripts/check-m35.py G OUT CHECKER` 0.719/0.670，每代 4 份菜单逐字节、显式参数覆盖错误环境 4 项和纯环境 4 项。`matrix.py` 0.910，同代真实 CLI 和菜单 Exec 加 `--verify-only` 共 16/16，默认缺独立 release 两次 rc1。独立 os100-fixture 缺 provider rc1、带绑定 rc0，无网络。`reject2.py` 1.048，核 flush 后异句柄重读的机型 0x00b7。前述 W 的缓冲首败保留。缺默认、错模式、重复包、串代、错应用、重复键和身份、错状态、菜单自递归、越界、ARM64、单字节破坏 12/12 命中预期阶段 rc1，另错代安装菜单拒绝。均无 spawned，复原菜单与前后阳性通过。 |
| T-06 · V-04 / AC-03 | 从 H2 契约重建每代八个键，按键比 W 的 audit 和两次实际 matrix，逐格核产品、argv、release、目标 ELF、services、RQHost 预期，顺序独立。V 新门 0.101，冻结后 0.080，漏格、重复、同数换键、错代 release 各拒两次。冻结 A 四例依次 0.000095/0.000073/0.000054/0.000057，B 0.000051/0.000069/0.000054/0.000055。S 同命令 0.038，另在副本篡改实测 target，0.037 rc1 准确指向 A/notes/menu/rq。 |
| T-07 · V-05 / AC-04 | V 复制两 OUT/payload 与已核 h2.json 到全新可写 pair 用时 1.000。`recover.py` 4.568，准备 0.615，基准 A、坏 B release 翻位、Notes 清单半写、索引 replace 注入 EIO、有效 B、恢复 A 各 0.627/0.539/0.489/0.841/0.836/0.828。新读取结果依次 A/A/A/A/B/A，六次重算 16 件完整集、摘要与 current，12 次 Counter independent、Notes rq 入口全符，哨兵与 integrity_check=ok 不变。`current` 与 `check B` 各 0.311。S 独立回比六步全部命中 W 表，最终 A 索引 `5341fd3114d302c5c6baa5ffac9a17266d4d3ac43bc3e4e0f07453a7130381d0`。 |
| T-08 · V-06 / AC-05 · V 发行 | 两属性 `nix eval` 2.706/1.811，`nix build --offline --no-write-lock-file --no-link --print-out-paths` 1.292/0.528 命中已验输出，强制重建及缺固定输入首败复用 W/V 同提交结果。本轮 `lib.configSummary` 12.936 同 SHA，`check-config.py` 0.025，`test-config.py` 23/23 无跳过，0.659（体内 0.617）。`nix flake check --offline --no-build --no-write-lock-file` 49.558，原 Live 的 `boot.zfs.forceImportRoot` 默认 true 警告仍在。 |
| T-08 · V-06 / AC-05 · 冻结 | V 从实施 Git 原字节和独立发行提交复测。`scripts/test-m35.py` 2/2，首轮 0.142，冻结 0.094（文件集与翻位 0.001754，伪索引 0.000658）。`check-m35.py` 冻结 0.630/0.611。与 W 同三项 AUTO_OS_H2_* 实包变量指向新 pair、外部 seal 和 A 的真实 launcher，经 A 会话 `"$PY" -B -m unittest discover -s os/scripts/tests -p test_m35_release_candidate.py -v`，首轮 4.843，冻结 2.142（体内 1.987），均 7/7 含两项 InstalledInputs，零跳过。 |
| T-08 · V-06 / AC-05 · Spark ARM64 | 查占用，避开 UI-280 编译，错峰约三分钟，未重编 Rust。复用 T-03 相同源码和锁的 dev 测试程序（SHA-256） `fd689fe5255584ddffc28f0428903c44abb4c285f83632f9135769efa96e75f6` 与严格 B03 夹具，`ace_host --test-threads=1` 重跑 3.602，9/9、0 忽略、33 过滤，含 linux_pkg 四项、p064/075 兼容和 Notes 覆盖规则。新检查器只读，未触发全仓构建或图形套件。 |
| 已有未闭检查 | `python3 -B scripts/verify-app-links.py --root "$PWD" --metadata-only` 0.124 rc1，仍在 `auto-get` SSH URL 停止，后续断言未执行，保留 [OS102-APP-LINKS](../DEBTS.md#os102-app-links)。此仓级历史导入检查不计通过。独立从 main、实施 HEAD 和生产提交核本案两个 manifest ID、路径、仓地址、gitlink 与实仓 HEAD，再核 H2 六仓、五锁、回执和恢复序列，含上述错 target 用时 0.162。两项实际来源均相符，候选不含 auto-get。 |

复核时从上表独立摘要取值，`PAIR` 是原 handoff 或 V 新 pair，`H3` 是已验回执目录，`REPLAY` 是本轮 `logs/matrix.log`，在冻结实施树执行下列命令。此命令核对入口与记录。接收时还须另验实际 store，不得从待验文件生成封印。

```bash
python3 -B scripts/check_m35_h3_matrix.py \
  --h2 "$PAIR" --h2-sha256 174f022d6b224b26cd7eab46c62dff90346c3a1a39aff19a11abe48ecdd84701 \
  --h3 "$H3" --h3-sha256 f72ab585354ab61681f19af8dfe85e9fc4a9ae2942359769db8c728ffe153eac \
  --replay-log "$REPLAY" --controls
```

#### 里程碑双端交接 · M3.5 / auto-os / PLAN-100 r4 · AC-01～05

版本映射以本节生产提交、冻结实施提交和发行提交为准，均未替代 W4 的最终采用映射。来源和摘要变化须按影响重制、重验及交接。检查名按 `产品.入口.模式.动作` 展开，A/B 与恢复 A 分列。

- **OS100.H3 · [OS-102](../102-m35-aunix-wayland-acceptance.md) V-09 · Aunix-x64-CLI**。交付 H2 r01、W/V H3 r02、S/V r03 表及上述独立预期。先核三组封印，再按对应 README 和发行说明离线重建。对错代、错机型、漏件、错 release 或错服务拒收。中断时保留故障副本，另从已验两个 OUT 复制到新 pair，带同一 h2.json，用 `python3 -B scripts/m35_release_candidate.py select --pair "$PAIR" --sha256 "$SEAL" --generation A`，再用 `current --pair "$PAIR" --sha256 "$SEAL"` 复读。`SEAL` 取上方外部 H2 摘要。核 A 索引、16 件及隔离旧数据后再放行。接收方独立填 V-09。
- **OS100.H4 · OS-102 V-05、06 · Aunix-x64-Wayland**。由接收方在获准 COSMIC 控制台从 H3 表逐代取 OUT，`ROOT=$OUT/payload`。CLI 和菜单消费者均在 `"$OUT/bin/m35-session"` 隔离环境内。展开 `counter`、`015-notes → notes` × cli/menu × independent/rq，每代八格。逐份比 `$OUT/share/applications/autonix-$app-$mode.desktop` 的 Exec 和 `"$ROOT/bin/ui-desktop" --launch-installed "$app" --render-mode "$mode" --packages-root "$ROOT/share/autoos/packages" --release-manifest "$ROOT/share/autoos/releases/$app.release.json"`。真点菜单并实启 CLI，核进程树、目标 SHA、库映射、纯 Wayland、实例退出与包只读。rq 用 `"$ROOT/libexec/autoos/tools-checked-av/bin/auto-ui-tool" rqhost --pipe "$AUTO_RQHOST_WELLKNOWN"`，客户端同一独占短名。验缺失、断连、重启宿主后重连和清理，禁止静默改模式。
- **现场数据与恢复**。每格 Counter 点击加号再 ↑，A 为 0→1→2，B 为 0→2→3，恢复 A 为 0→1→2。两包 `services=[]`。Notes 的合并 Rust 后端用 SQLite，独立 `notes-service`、17819、`notes.fpack/1` 不参与。隔离 XDG，清 APPDATA，缺或空 `NOTES_DATA_DIR` 默认 `$XDG_DATA_HOME/autoos/notes/inbox.db`，另验非空覆盖目录。每格用“OS-100 备忘录回读”加唯一键，中文保存重开，写失败还原权限重试。保留同一测试库，在三类坏 B 后、升级 B 及退 A 后分别回读原文和摘要。预检与合成 SQLite 只覆盖非图形门。
- **OS100.W3a · [UI-278](../../../../auto-ui/docs/plans/278-m35-windows-ui-desktop-acceptance.md) · Windows-native**。集中复核原生 p064/p075 引擎与旧包、工具、菜单/CLI、服务拒绝及隔离环境。Linux `--launch-installed` 下 Notes 子进程环境是本案产品改面。Windows 不跑 Linux/WSL，异常回退原 Windows 候选。本轮未签 Windows 产品、X11、Weston 或 COSMIC 真窗。
- **待独立复审与落地**。SD-01 对应 `docs/specs/release/linux-app-launch.md` 的安装入口、独立 release、数据覆盖及拒绝，SD-02 对应 `docs/specs/release/m35-desktop-adoption.md` 的 H1～H3、双代恢复与 H4 待验。与 §5 增量相符，留 T-09 核、T-10 发布。D04、D06、J02 仅供预审，H4 阻塞现场采用与 W4。未代签 AC-06/07，未合并、归档或清理在途树。

### 2026-12-20 · stage: review · r4 · T-09 · review_scope: final · outcome: pass

独立复审人 Codex / os100_review 核主计划 `17e4d3d` 与专树 `53eeab6..a3c84ad7dd4c4780a45221eec927865929e52f95`，批准基线 §0 至 §8 标题未变。T-01～08、V-01～06、AC-01～06 和 SD-01/02 通过。独立复算 31 个 NAR、两份入口记录与两轮恢复，8 项负控及错 target 均拒绝。见[最终复审及分项时间](../../reviews/plan-100-review.md)。AC-07 留 T-10 核冻结并集、依赖、落点和清理。无 H4 不签现场采用。

### 2026-12-20 · stage: merge · r4 · T-10 / AC-07

- **prepared / landed**。独立复审主线 `0abd49a`，合入前拉取变基无新增。按 `git rebase --onto main 53eeab6` 只重放四个实施提交，跳过已在主线登记的 OS-103 与 H1 历史。守卫前后干净，`git range-diff` 4/4 等价，3e1abea → f5391ce，41f4479 → 563415b，6b9ae7e → 9f1cf3e，a3c84ad → dd24d8b。核实施六文件、host、锁、gitlink 零差额，`git merge --ff-only plan-100-dev` 至 `1c17c41ffb26922396eef1da989f5e2288746166`。保留已发布的原生产分支身份，不强推。五个依赖仓的 H2 固定提交分别是各自本机 master 的祖先或同版。顺序为既有 X1/X2/X4 → H2 生产 → W/V 发行包 → S/V 同版复算 → 本仓合入。已核实际采用的是发行候选 `6151fbd`，发行 main 仍为 `1097f41c`，分支合入由 W 负责。未动其他系统或发行仓。
- **canonical_verified**。SD-01 [Linux 启动](../../specs/release/linux-app-launch.md) SHA-256 `a742242a4fad56c2d99e4cb7b075d10d5016ec7f66e3cd87c15411f6cd9d036a`，SD-02 [桌面候选](../../specs/release/m35-desktop-adoption.md) `dbf17d28e6d2c3429c961a76df078e2904f029fcb455af4dd7fbe2b526acf6a5`。12 处本地链接和两个命令块 0.021s。两 Rust 文件相对基线无新增格式差异 0.161s。`git diff --check` 通过。
- **冻结并集**。见[交付报告](../../reports/plan-100-delivery.md)的模块、时间和排除。S 03:24:17～03:29:19 +08 错峰约 302s，期间执行独立工作，V 无等待。无新增测试或编译。S 校验 test/dev 和 H2 索引 0.103s，`ace_host --test-threads=1` 9/9 3.550s（linux_pkg 4 项重叠，33 过滤），另测 p100 0.007s，X4 7/7 0.063s，A/B `preflight --menus` 4.736/4.774s。V `-B -Werror` 实包 7/7 无跳过 2.629s，发现 0.115312s，执行 2.343s。按外部摘要、矩阵、缺件、替换失败、Counter、Notes、生产来源顺序各 0.029791/0.030033/0.075819/0.090738/0.578895/1.535164/0.001361s。check-m35 A/B 为 0.769/0.818s，发行包装 2/2 0.107s（0.002975/0.000977s）。H3 两机各 16 格和 8 项拒绝，S 0.031s、V 0.130s。按 T-06 顺序 A、B 各四项，S 分别 69/60/56/58、57/55/53/58 微秒，V 132/90/85/105、111/85/76/95 微秒。未单列阶段含在命令内，所有预期阳性 rc0。Nix、配置、负控、恢复复用本节 T-04～08 的同输入实测。
- **健康检查**。主检出 `bash scripts/check-app-submodules.sh` 首次 rc1 0.428s，仅 Notes 与 Todo 已初始化。按原 gitlink 初始化缺少的 23 项及 Notes/vendor/auto-down（21.493/7.271s），26 项无偏移。为脚本显式提供 python3 后，浅层计数 24 对 28，rc1 0.570s。独立复核首轮误取 ls-tree 的对象类型列，改用对象哈希列后按 manifest 的嵌套路径核 25/25、嵌套依赖及干净性 0.120s。兄弟入口 jade-garden 在，auto-musk 和 jade-edit 缺。`verify-app-links.py --metadata-only` 仍因 auto-get URL rc1 0.151s。保留 OS101-SOURCES、OS102-APP-LINKS，未改任何 gitlink 或放宽检查。此两项全仓旧债不构成 H2 来源或 B05 对照通过依据。
- **归档与具名持有 OS100-H4**。本次仅交 H3。OS-102 仍需独立验收同批次 H4，重制会改变自带时间和路径的批次及 Nix 固定输入。S 保留原 P 下 H2 压缩包、R 下 H3 小回执和 S/V r03 回执。W 持 Windows 发行专树与 W/V 的 auto-os-distro/r02 原件，负责其材料登记、发行侧合入及守卫清理。各端在 OS-102 取得同版完整取件并回签 H4，或正式替代件核准且无未决复现后，核对持有再释放。未声称 W 的文件已删除。下游采用以 H4 为准。

#### 归档与清理回执 · 2026-12-20 · outcome: pass（OS100-H4 具名持有）

- 归档与报告 `91adb16639cb434ab92812f5ce6065551cb517c1`，远端 main 核准。归档时核 60 处链接、命令语法、10/10 状态，0.046s。auto-lang 本机 master `41fa1c80650571496bc0659e3c04bc1863921007` 已回填 S4e 与 D04 待 H4，路径与计数检查 0.025s。语言仓当时另有 118 个本地和 17 个远端提交、1410 在途工作，该仓只单独提交路线簿记，未变基或推送。
- Spark Linux 逐树核父链、`check-junctions.sh`、全深度链接、挂载、干净性、Git 注册及主线包含关系。可见进程未占用本案路径，受系统权限保护的登录、会话和语音进程未能读取全部句柄。按 auto-ui、man、down、web、lang、os 顺序 `git worktree remove` 各 0.123407/0.018552/0.032578/0.009058/0.240255/0.032902s。删除本地已合入分支和空组目录，远端 `plan-100-dev@a3c84ad` 保留生产凭据的历史可达性。
- 按 102 个命令路径匹配核查同组和登记根，外部 Zig 为既有工具。核两轮源码、SDK、X4、dev、Zig 缓存、样本、模拟器、菜单、切换副本、日志、裸发行镜像与回执，无另设输出根。Spark 删除 69332 文件、31031006982 逻辑字节，用时 2.311962s（含余件复核）。`plan-artifacts/.retention/policy.json` 登记 OS100-H4。仅存 P 的 `os100-h2-r01.tar.zst` 和 R 的 `os100-h3-r02.tar.zst`、`os100-spark-r03.tar.zst`，合计 319758192 B，清理前后摘要与上表相同。后续务必从封存件解到全新登记目录，旧解包路径已释放。
- Aunix 重验主机、代际、r03 属主及 W/V 回执，互斥核查无可见占用。仅清理 S/V 的 `auto-os/r03`，框架缓存、实包副本和测试日志等 245 文件、1096011903 逻辑字节，0.079726s。留下 31682 B 的 `os100-spark-r03.tar.zst` 和更新后的 owner，合计 32101 B。未处置 Windows 主机与其持有的 Aunix `auto-os-distro/r02`。核实 H4 关闭条件后各机负责人再核原件并释放。

## 10. 待澄清事项

发行仓路径、可用 Nix builder、候选属性与恢复窗口由 W 在 T-01 查明。若缺失，H1 说明具体阻断，S 继续离线预检。实际系统代际变更、未授权写入、用户资料迁移和 ISO 发布另由发行仓与用户确认。本案不以直接运行未包装候选代签安装态。
