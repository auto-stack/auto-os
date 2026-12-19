---
plan_id: PLAN-100
status: executing
feature_name: M3.5 S4e · Aunix 桌面候选的 Nix 包装、真实装载与版本回退
author: [Codex]
created_at: 2026-12-19
updated_at: 2026-12-20
plan_revision: 4
supersedes_spec_components: [docs/specs/release/linux-app-launch.md]
new_spec_components: [docs/specs/release/m35-desktop-adoption.md]
touched_goals: []
affects: [auto-os, release, shell]
current_step: 2
total_steps: 10
---

# [PLAN-100] M3.5 S4e · Aunix 桌面候选的 Nix 包装、真实装载与版本回退

## 0. 变更摘要

**r4 · 交付候选与实际采用分开。** 本案交 H1～H3、真实 Nix 包装与 Aunix 非图形检查。由 [W3b · OS-102](102-m35-aunix-wayland-acceptance.md) 在来宾交 H4。按[模板](../../../auto-lang/docs/guides/m35-spark-execution.md#w-handoff)登记后可独立复审归档。无 H4 不得宣称发行已采用。Windows 本机另交 [W3a](../../../auto-ui/docs/plans/278-m35-windows-ui-desktop-acceptance.md)。

**首次发行集成例外。** Spark 先完成制备和本地候选检查。H1/H2 通过后预约 x64 窗口，执行 H3、非图形负控与两代恢复，尽量衔接 OS-102 的 H4。验收窗口外不要求 Aunix 在线。Nix 包由已验证构建机生成。OS-103 只读相同来源、独立评估 ARM64 来宾，禁止用其产物签 H3/H4 或写回发行配置。

**Spark 主办制备与 OS 接入，Windows 负责发行仓输入与包装协作，Aunix 经 SSH 做 Nix 和非图形检查。** T-01 和 T-02 分端并行。目标是把 X4 已验证的交叉候选变成可装载、可审计、可退回的桌面包。与语言包 1397、ARM64 Counter UI-277、应用盘点 OS-101 独立。OS-100 不制作整张 ISO，不直接替换正在使用的默认系统或用户应用。

## 1. 目标

1. 从 X4 候选和独立发行记录，验证工具、桌面启动器、provider、Counter、真实 Notes 和必要服务的依赖闭包。记录制备前、Nix 处理后、供 H4 对照的运行时预期三份身份。
2. 实测 B05 在 spawn 前的校验与拒绝。冻结菜单、CLI 和两应用各两种模式的期望，OS-102 在真实安装视图验证启动、交互、失联及关闭恢复。
3. 在隔离副本验证 A → 坏 B → A → 有效 B → A 的文件、索引、清单与保旧规则。供 D04、D06、J02 预审，实际业务数据和入口恢复由 H4 证明。

## 2. 架构方案

| 执行人 | 写入范围 | 接手与交付 |
|---|---|---|
| S，Spark | OS-100 的唯一 AutoOS 实施树。主写候选预检、发行接入夹具、B05 消费侧最小必要修复 | 接 [X3/X4](../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#cross) 的同版工具和 SDK 复建，输出候选 A/B 与清单。在 Aunix 经 SSH 做非图形验证 |
| W，Windows | 负责发行仓 `auto-os-distro` 的配置和最小 Nix 接入，交旧制备入口的身份与 W3 重验条件。只读核 AutoOS 同版 | 核发行仓修订、flake.lock 和实际目标。向目标端交源码及独立输入摘要，核回执。Windows 不跑 Linux、WSL、NixOS 装载 |
| V，Aunix | x86-64 Linux 受控测试目录与独立会话，S/W 预约同一窗口 | 目标端按发行仓已获准构建方式生成 Nix 结果，核 store 闭包和文件身份，回收两代结果。缺构建机可由已核等价 x86-64 Nix 构建机制备，仍须在真实 Aunix 消费 |

OS 主交付只在本仓登记。发行仓代码由其负责人按本仓计划指针及该仓流程实施。若 UI 或 AutoMan 缺产品修复，提供最小复现交对应仓，禁止在 OS 临时复制一套包校验、RQHost 或 CLI。依赖仓未授权写入时保留输入边界，继续独立工作。

## 3. 技术栈

Rust `os-desktop/ui-desktop`、AutoUI 工具与 RQ、AutoMan、ui980、X1/X2 交叉工具和 SDK、x86-64 GNU ELF、Nix flake、COSMIC/Wayland、XDG、独立发行清单。主机、目标 ABI、真实构建机和消费机分别记录。X1 的候选目标标记为 `x86_64-unknown-linux-gnu.2.42`。不可用 ARM64 开发包或 1397 的 musl 测试包替换。

## 4. 需求分析与背景调查

- [联合路线 S4e](../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#s4e)、[Design 83 §5](../../../auto-lang/docs/design/83-spark-native-linux-and-arm64.md#cross)、[OS-099](archive/099-m3-linux-launch-and-package-consumption.md)、[B05 规范](../specs/release/linux-app-launch.md) 与 [C01 范围](../specs/release/m3-release-app-scope.md)。OS `0d30af3` 已交启动门禁，保留原 x86 约束和 Windows 入口。
- [linux_pkg.rs](../../host/desktop/src/linux_pkg.rs) 的 `load_release_identity`、`resolve_unique_package_dir`、`verify_package_for_launch`、`resolve_and_verify`，以及 [ace_host.rs](../../host/desktop/src/ace_host.rs) 与 [main.rs](../../host/desktop/src/main.rs) 是消费路径。核 `auto.app/1`、`auto.release/1`、A2R、独立清单、服务、可执行文件与菜单一致性，拒绝重复、越界、架构漂移和自递归。
- X4 的 UI-266 已交 `scripts/build_aunix_batch.py`、`prepare_autoui_linux.py`、ui980 和整批回退。真实产品补充案以 Spark auto-ui `89b8491e` 的 `docs/plans/archive/276-m35-spark-notes-a2r-package-and-os-launch.md` 为准，不能按编号误取 AGE 计划。核真实 `apps/auto-notes` 的 gitlink 和构建记录。旧 015-notes 示例与 service-counter 均不能替代真实 Notes。已验直跑不等于 Nix 包装后已验。
- 发行仓从 Windows `E:/AutoOS/src/auto-os-distro` 或实际映射读取 `flake.nix`、`flake.lock`、`modules/software-baseline.nix`、`software/catalog.nix` 及 `docs/specs/software-baseline.md`。现有 `nixosConfigurations.target-probe`、`cosmic-live`、`packages.x86_64-linux.target-payload` 等仅是定位入口。先核是否已有 D04 产物接入，不能假设存在桌面专用 derivation。保留 D01 软件基线、D02 系统代际和 [Man-006](../../../auto-man/docs/specs/software/nix-user-install.md) 的用户安装边界。

## 5. 详细设计

### 5.1 身份、分支与交接顺序

S 在 `~/autostack/.wt/os-100/auto-os` 建 `plan-100-dev`，W 只核同版 OS。W 在发行仓自己的隔离开发树主写该仓，分支和实际路径登记到 §9，不与 D04 同改同一 flake 属性。OS-101 只读本案候选和回执，不改发行输入。遵守 [AGENTS.md](../../AGENTS.md) 与[跨机指南](../../../auto-lang/docs/guides/m35-spark-execution.md)。只用已登记的 plan-100 分仓、分机、分轮材料目录。无 worktree 链接，不在安装目录试错。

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

Aunix 经 SSH 使用 H3 的实际 `STORE_OUT`、`APP_ELF`，对照外部清单、ELF、闭包与拒绝结果。实际启动命令只在 [OS-102 §6](102-m35-aunix-wayland-acceptance.md) 执行。本案交 `DESKTOP`、`PKGS`、`RELEASE`、`APP_ID`、`MODE` 的来源和期望。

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
- [ ] T-03 · work · S 接 T-01、02，登记正式 H2，接入 B05 预检、实际输入变异和兼容控制，W 复核。V-01、03，AC-01、03。S 已登记 [H2](#h2-spark)，待 W 独立复核。
- [ ] T-04 · work · W 接 H1、H2，按 §5.2 写或复用发行包入口，V 构建和复核最终依赖，交 H3。V-02，AC-02。
- [ ] T-05 · work · S/V 接 T-04，核 B05 安装态准入与非图形错误拒绝。V-02、03，AC-02、03。
- [ ] T-06 · work · S 接 T-05，W 独立复算八个入口与变异，交 OS-102 预期和测试数据重建方法。V-04，AC-03。
- [ ] T-07 · work · S/V 接 T-05，在隔离副本实测非图形切换，W 核保旧和恢复。V-05，AC-04。
- [ ] T-08 · work · S/W 接 T-06、07，完成发行及 Linux 测试，固定 H3，交 OS-102 V-09 非图形证据与现场原始预期，Windows 消费范围交 W3a，在 D04 标明待 H4。V-06，AC-05。
- [ ] T-09 · review · 独立复核 T-01～08、V-01～06、AC-01～05 和 SD，核 Nix 变换后身份、非图形恢复与 H4 交接。AC-06。
- [ ] T-10 · merge · 接 T-09 通过，核依赖仓已采用提交，再冻结候选预检范围与 H3 交接。按仓维护规范、归档与清理回执，未交项保留在责任仓。AC-07。

## 9. 复审记录

2026-12-19 · stage: new · PLAN-100 r1 · outcome: pass · next: work（T-01 ∥ T-02）。用户批准 S4e 立项。基线 OS-099、Spark X4、Design 83 和发行仓当前 flake 输出。仅完成文档与入口核查，未执行 Nix 构建、部署或应用实测。每项在此登记首败、修复、重放、版本和交接结果。

2026-12-19 · stage: new · PLAN-100 r2 · outcome: pass · next: work（按 §8 首个未完成项继续）。用户批准集中验收。Windows 负责人持有的发行仓配置、H1～H4、真实包装和 Aunix 回退仍是本案交付。普通 Windows 桌面与旧入口兼容性改由 W3 承接。 此修订取代旧记录中等待普通 Windows 回执的条件，原有实测、首败和回执请求保留，不代勾任何步骤。合入前在此记录来源提交、影响面、检查名、目标、独立预期、回退及接收计划 [W3 · UI-278](../../../auto-ui/docs/plans/278-m35-windows-ui-desktop-acceptance.md)。

2026-12-19 · stage: new · PLAN-100 r3 · 用户批准按操作环境拆分 W3。本案交 H1～H3 和可重建场景，H4 独立交 OS-102。 此处只调整交付与验收范围，未新增实测结论。

2026-12-19 · stage: new · PLAN-100 r4 · outcome: pass · next: work / T-01。按用户批准的 M3.5 路线 r16 修订。保留首次发行集成与真实非图形恢复，将冻结件集中交 OS-102 验现场。 保留原状态、已验范围与历史记录。此处只评审计划，不计产品实测。

### 2026-12-19 · stage: work · r4 · T-01 · Windows 发行输入 H1

W 已把 H1 记录在本节，供 S 接 T-02 离线复建。依 §10 记录尚缺的构建机和窗口。**H1 待 S 复核，H2、H3 未交，T-04 未放行。** 本轮只核 Windows 侧输入，没有联系来宾、改动 OS 或发行源码、执行 Nix 或签收安装。专树 `D:/autostack/.wt/os-100/auto-os-distro`，分支 `codex/plan-100-windows-h1`，与 `E:/AutoOS/src/auto-os-distro` 的 main 同为 `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`，两树干净。已登记 `D:/autostack/plan-artifacts/plan-100/auto-os-distro/r01/`，本轮无原始文件。AutoOS 只在主检出记 W 的进度，S 独占实施。

| H1 项 | 已核实的输入与边界 |
|---|---|
| 仓和锁 | 发行仓 tree `d4476ae0f4e170da45a0bb14ce4f9813a51b3911`。SHA-256 按 Git 原字节计算。`flake.nix` 为 `f3f05634382076d9ab8735a59f75f3207c0604e444a839d99a16740b8a064317`，`flake.lock` 为 `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`。锁 v7，nixpkgs `26.05.12297.cd4ea8d57de1`，`narHash=sha256-OtQ9jaQ9aXZDm61TqykPLZdXJa2NMykYG3d0tbT683U=`。 |
| D01、D02 | 发行仓 `docs/specs/software-baseline.md` 对应 D01 构建 `47481ad0`。从该版至本版 flake、modules、profiles、software 无差异。`software/catalog.nix` 和 `modules/software-baseline.nix` 的 SHA-256 分别为 `2af9f3a8bb177778d9e99d1149428e7a262aec2f6d7d17d471a2527129b0c082`、`8081c0356a773299f590ee8c4c89ef312bd876d66ed7aed223bad909b684b99c`。D02 以 `docs/plans/archive/002-m3-system-update-and-recovery.md`、复审 `docs/reviews/002-system-update-and-recovery.md` 和交付 `9e56e0468550de84e09c9e59f39e40b6d28a492d` 为准，ROADMAP 的“尚未执行”已过期。裸回退曾失败，显式指定 `--flake /etc/nixos#autoos` 才成功。运行代际、磁盘默认代际、配置源及应用数据须分别验证。本案不执行系统切换，不改 Man-006 的用户 profile。 |
| 目标与缺件 | `x86_64-linux`、NixOS 26.05、COSMIC + greeter，target 禁自动登录，启用 nix-ld。`nixosConfigurations.{cosmic-live,target-probe}` 分别是 Live 和配置探针。`packages.x86_64-linux` 静态仅列 `cosmic-iso`、`installer-extensions`、`target-payload`、`autonix-software`。payload 只复制配置和锁，未接 D04 桌面包。待 S 交双代清单后，W 在发行专树补独立测试包入口，V 提供已核 x64 Nix builder、系统代际及独占时段。Windows 未发现可直接使用的 nix、nix-store 或已确认的 VMware 窗口，不能由旧 SSH 记录推定在线。 |
| 桌面与候选 | OS `5b82222d965a369ebbf27f53a517cd2f1ded22dc` 较 099 归档 `0d30af3` 新增 `063396e`、`ec6e9eb` 的发行状态、包内菜单及重复字段拒绝，复建需带同版 UI。X4 取 [UI-276 §4](../../../auto-ui/docs/plans/archive/276-m35-spark-notes-a2r-package-and-os-launch.md) 的归档 `89b8491e`（本地合并 `dc165c73`，记录中的 `c1eb2d36` 本机不可达）。旧 `ui-276-notes-r01` 的 counter、notes、ui-desktop ELF 摘要前缀 `0fdeaaa04450`、`1ac42b8c9c9e`、`17c268671d4b` 仅作对照，首帧和 `inbox.db` 初始化不能证明编辑和安装态恢复。真实 Notes、Todo pin 及本轮各仓锁见 [OS-102 §9](102-m35-aunix-wayland-acceptance.md)。 |
| 身份、目录、菜单 | 以 `host/desktop/src/main.rs` → `linux_pkg::dispatch_cli` → `resolve_and_verify` 为准。只在隔离视图核 `share/autoos/packages/<app_id>/`、`bin/autonix-<app_id>`、`package-manifest.json` 及包内菜单。外部 `share/autoos/releases/<app_id>.release.json` 独立绑定 `auto.app/1`、`auto.release/1`、`a2r`、`x86_64`、`x86_64-unknown-linux-gnu.2.42` 和 `digest-only-unsigned-m3-w2`。实际菜单以 `--render-desktop-entry` 对照，Exec 走与 §6 相同的 `ui-desktop --launch-installed`，两模式均显式指定。逐项比对显式参数、`AUTO_OS_PACKAGES_ROOT`、`AUTO_OS_RELEASE_MANIFEST` 与系统默认解析，禁止回落旧件。`--verify-only` 只证明预检。 |
| 服务与会话 | Counter 无业务后端。OS 登记 `015-notes` 的 `notes-service`、端口 17819 与 `notes.fpack/1`，X4 包名 `notes`。S 必须在 H2 给出稳定 ID、实际包 ID、真实存储或服务及依赖的对应关系。B05 仅查询 `AUTO_SERVICE_ID`、`AUTO_SERVICE_URL` 的非空绑定，缺绑定在启动前拒绝，服务可用性另验。RQ 需要独立宿主，失联后关闭，不得切独立窗。每应用只写独立 XDG 测试目录，Notes 核 `autoos/notes` 与 `NOTES_DATA_DIR` 的真实落点。 |
| 旧件与恢复 | 无已核安装代际，先由 S 用原工具、ui980、真实两应用与服务重建隔离 A，再制备只改 Counter 加号的 B。W/V 先比独立 release、ELF、解释器、RPATH 和 store 闭包，再在隔离副本验 A → 坏 B → A → 有效 B → A。错架构、缺服务、换清单、重复字段或中断时保旧索引，原 API 重新读取 A、核文件和测试数据摘要。H3 每代交清单、恢复命令和失败记录，H4 的菜单及真窗回读归 OS-102。 |

**检查记录**　发行专树 `git rev-parse`、`git show HEAD:<path>` 与磁盘字节比较、锁和 flake 输出静态检查、`git diff --name-only 47481ad..HEAD -- flake.nix flake.lock modules profiles software`。首轮临时命令的正则转义丢失，输出名断言失败，修正命令后 exit 0，六份文件一致、四个输出，复核共 0.345s。OS 元数据校验首败见 [OS102-APP-LINKS](DEBTS.md#os102-app-links)，不能将输入核对登记为产品或 Nix 验证通过。待 S 核 H1 并复建 H2，W 与 V 再确认构建身份及错峰窗口。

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

## 10. 待澄清事项

发行仓路径、可用 Nix builder、候选属性与恢复窗口由 W 在 T-01 查明。若缺失，H1 说明具体阻断，S 继续离线预检。实际系统代际变更、未授权写入、用户资料迁移和 ISO 发布另由发行仓与用户确认。本案不以直接运行未包装候选代签安装态。
