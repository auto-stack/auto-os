---
plan_id: PLAN-102
status: archived
feature_name: M3.5 W3b · Aunix x64 命令、ABI、Wayland 真窗及安装恢复
author: [Codex]
created_at: 2026-12-19
updated_at: 2026-12-21
plan_revision: 3
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [release, shell]
current_step: 11
total_steps: 11
---

# [PLAN-102] M3.5 W3b · Aunix x64 命令、ABI、Wayland 真窗及安装恢复

## 0. 变更摘要

**r3 · M3.5-A。** Windows 侧 Agent 在 VMware 中的 x86-64 Aunix 主持本期目标验收。Spark 集中交叉制备，来宾按候选身份收件，先核 V-09 非图形项，再用真实 COSMIC 桌面验 V-01～08。默认合并为一个窗口，必要时分批补差。与 Windows 本机 W1/W2/W3a 并行准备，真窗错峰。无需等待 W4 最终签收，宿主不跑 Linux/WSL。

本案接收 UI-275 V-06 和 V-07 现场部分、UI-277 受影响的目标界面、OS-100 安装现场 H4、OS-101 与 S5b 逐项指定的来宾义务。W3a 只验 Windows 原生。两项分别向 W4 交结果，S5d 才做本期联合签收。

## 1. 目标

1. 确认屏幕显示、实际输入、进程、依赖和数据来自同一已批准候选。逐例识别错误架构、错包、回退到旧目录、XWayland 和虚假成功。
2. 独立复验安装后入口、宿主失联、失败保旧、更新及恢复，保留每个失败的最小重现。候选可制备和发行可采用分开判定。
3. 不要求用户常开桌面。锁屏时先核证据、分母、包、预期和已有结果。缺会话记受阻，不能勾选现场步骤。
4. 负责 x64 非图形与图形两个结果集，按来源保留所有目标责任。1397 和 OS-100 的同版有效记录优先复用。缺证据时只补失效或缺失项，保留失败、未运行和跳过。

## 2. 架构方案

| 交接 | 最少输入 | 本案产出与边界 |
|---|---|---|
| [UI-275](../../../../auto-ui/docs/plans/archive/275-m35-spark-first-ui-components.md) | A、B、恢复 A 的源码、x86-64 包、独立摘要、命令、动作和期望 | 主题、焦点、按键和恢复的来宾记录。不得复用 Windows 截图 |
| [UI-277](../../../../auto-ui/docs/plans/archive/277-m35-spark-counter-four-modes.md) | 共享协议、启动器、双实例和 RQ 影响清单 | 仅按实际交付的 x86 入口验证，保留 Spark 的十二项原始责任 |
| [OS-100](100-m35-aunix-desktop-release-adoption.md) | H1 发行约束、H2 双代制备、H3 实际 Nix 输出、清单及 SSH 预检 | 由本案签 H4。W3b 实测通过前禁止把 H3 写成发行通过 |
| [OS-101](101-m35-linux-product-inventory.md)、S2e、S5b | 产品、入口、服务、模式、输入和支持合同 | 逐行证据，记录不适用依据、未覆盖产品和接手人 |
| [UI-278](../../../../auto-ui/docs/plans/278-m35-windows-ui-desktop-acceptance.md) 与 [Lang-1401](../../../../auto-lang/docs/plans/1401-m35-windows-milestone-signoff.md) | 同一冻结清单、共用业务预期和差额表 | 目标分别为 Windows 原生与 Aunix Wayland。不得相互计入通过 |

## 3. 技术栈

Windows 交互会话及 VMware 控制台，Aunix AMD64、COSMIC/Wayland、Nix、XDG，B05 安装入口，受检的独立窗口与 RQHost。SSH 只作交件、非图形实测与取回脱敏结果。图形命令从来宾已解锁用户会话执行。

## 4. 需求分析与背景调查

- 依据 [Design 83](../../../../auto-lang/docs/design/83-spark-native-linux-and-arm64.md#windows-acceptance)、[W3b 排期](../../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#w3b)、[交接模板](../../../../auto-lang/docs/guides/m35-spark-execution.md#w-handoff)、[仓规](../../../AGENTS.md) 和 [Linux 启动契约](../../specs/release/linux-app-launch.md)。Windows 主办，Spark 交件，用户已批准此次分工与立项。
- UI-275 归档 `3a1eeb0d`。核 [分端报告](../../../../auto-ui/docs/reports/plan-275.md) 和 §9。初次 greeter 阻塞后已在 COSMIC 150% 验独立窗 A/B/A 和重开，共 6 窗、24 次派发、30 帧。按钮经控件路径、方向键经 Wayland，未验物理鼠标与系统安装。Windows `52902e76` 仅覆盖本机。复用前核 `eda3559a`、`e080cbf4`、实际采用提交及依赖。
- [linux_pkg.rs](../../../host/desktop/src/linux_pkg.rs) 解析 `--launch-installed`、`--render-mode`、`--packages-root`、`--release-manifest`，用 `verify_package_for_launch` 等核候选。[桌面主入口](../../../host/desktop/src/main.rs) 与实际菜单均要跟到进程。核 [Wayland 套件](../../../../auto-ui/scripts/aunix_wayland_suite.py) 的 `admit_bundle` 和 `run_product`，先查输入格式。它处理的是特定套件，单应用包不强塞进去。
- OS-101 基线 29 入口、28 产品、首发五款。按实际提交复算，Counter 是平台样本，不能顶替真实 Notes 或任一首发产品。上期 X3、X4 的证据只证明当时版本。

## 5. 详细设计

### 5.0 M3.5-A 收件与 x64 专项

1. 先与 [1401](../../../../auto-lang/docs/plans/1401-m35-windows-milestone-signoff.md) T-03 核本批各仓 SHA、实际采用映射、依赖锁、工具链、目标 SDK、制备清单、每个工件与独立预期的摘要。清单按入口和目标一一对应。源码案已清理材料时从同版输入重建。严禁执行来自交接文本的任意命令。
2. Spark 先交完整适用集合及 seal 摘要。来宾开机后按[指南 §6.1](../../../../auto-lang/docs/guides/m35-spark-execution.md#transfer)核身份、系统代际和授权，B 主用、A 备用。指定独立测试目录。收据校验通过再开包，错摘要或错架构在执行前拒收。早验和 C 通道结果只按原证明范围复用。
3. 在来宾记录 uname -m、系统代际、readelf -hW/-lW/-dW 或等价工具观察。逐件核 x86-64、入口、段、解释器、静态与动态策略以及实际依赖来源。按类别分列语言静态包、GNU 桌面和动态 provider，不能互相替代。预期退出、诊断、业务值和回退由来源清单独立给出。缺工具先补受控检查入口，不修改默认系统。
4. 按下表消费，记录来源键、实际命令、用例数、预期、实值、首败、复验、排除和恢复版本。受影响目标未交付时登记差额，不以窗口已结束代签。冻结后改动传播到依赖者，复核等价或重跑相应项。

| 来源 | x86-64 验证与拒绝条件 |
|---|---|
| [1390](../../../../auto-lang/docs/plans/archive/1390-m35-ac-aarch64-object-emission.md)、[1391](../../../../auto-lang/docs/plans/archive/1391-m35-ac-aarch64-startup-and-elf.md) | 接 V-06 旧 ELF 和 1040 适用样本。核冷暖缓存隔离、真实旧入口、启动、输出双流、返回与恢复，换 ARM 对象或错 ABI 必须拒绝 |
| [1397](../../../../auto-lang/docs/plans/archive/1397-m35-spark-aunix-language-bundle.md) | 同源双包实跑与逐键比较由原案提供。核 pilot、全批、标准库、首差和回退，缺全批不能用 pilot 代签。1397-H4 与桌面 H4 分别编号 |
| [1398](../../../../auto-lang/docs/plans/archive/1398-m35-linux-ffi-scalar-provider.md) | 严格执行该案 §6 V-01～07 的 GNU SysV 部分。核 runner 和 .so 实际装载身份、非零发现和执行、C/Rust 双向、混合参数、GP 6/7 与 FP 8/9 边界、栈溢出参数、返回位、错误前零调用及释放重开。只做 readelf 不通过 |
| OS-100、OS-101 与其余入口 | 复核 H3、独立摘要、非图形失败保旧和两代恢复。逐产品核命令与缺依赖拒绝，再接真实桌面。UI-279、OS-103 分别是宿主和 ARM64 来宾试验，绝不填入 x64 格 |

### 5.1 开工与版本

在 auto-os 的 main 主检出维护本案和 §9。在 `D:/autostack/.wt/os-102/auto-os` 建唯一 `plan-102-dev` 专树。依赖按仓规解析，禁止链接，不占用 OS-100 的树。核各仓计划状态与分支，已归档时从 archive 读取。只读验证产品，不改系统默认包、用户配置、认证、隧道或全局服务。

每轮登记 Windows `D:/autostack/plan-artifacts/plan-102/auto-os/<round>/` 与来宾 `$HOME/plan-artifacts/plan-102/auto-os/<round>/`。首次交接必须能用已采用提交、依赖锁、SDK、构建参数和独立摘要重建，不依赖他案即将删除的目录。原件已清理时重建并复核等价性，身份不明则停在收件。原始截图和日志不入库。 Spark 若需重建，在其独立登记的 OS-102 仓外材料根分轮制备，用实际交付版本只读构建，不新开实施分支。

每行唯一键为 `M3.5/仓/来源文件/AC或V/产品/入口/模式/目标/动作`。目标为 `Aunix-x64-CLI`（含 ABI）或 `Aunix-x64-Wayland`。语言和 ABI 使用真实组件、测试入口与执行模式填产品、入口、模式三段。另列候选修订、来源提交、工具和配置、变体、预期、证据、责任人。先从各仓 Git 差异反查未登记项。来源变更或依赖、服务、宿主、菜单、输入、测试、期望变化时失效对应旧结果，按影响重验，保留原判定。未影响须给出等价依据。

### 5.2 交接与现场次序

1. 从 Git 核签收说明，另核批准的交付清单。输入包内自报摘要不能独自证明身份。对照外部摘要、候选与来宾实际收件，确认真实 x86-64、ELF 解释器、provider、包版本和服务。C 通道允许开发交付，本次正式收据必须另核，不能复用 1389 的临时授权。
2. 确认独占窗口及获准使用的来宾。核当前用户名、会话类型、Wayland socket、输入焦点和预期显示条件。锁屏、greeter、只有 SSH、控制台不可见时记原因并跳到其他准备工作。不得自行解锁、更改登录策略或模拟用户桌面。仅在来宾操作本案进程，使用空白测试数据与隔离测试配置。
3. 核实际窗口和控件状态，同时采集进程 PID、父子关系、实际执行文件和已加载库、应用身份、后端、版本、退出码。至少一项独立证据能证明真实 Wayland 连接，例如同一进程受限的协议日志与合成器记录。仅有 socket、环境变量、截图或退出码均不足。RQ 确认窗口归实际宿主，客户端和宿主分别追踪。
4. UI-275 的三轮按原件 A → 仅改加号的 B → 恢复 A。先通过控制台真实鼠标点击加号，核焦点和命中范围，不能用控件调用替代。点击后按 ArrowUp，核 A 与恢复版为 0→1→2、B 为 0→2→3。切 Solarized、明暗和 Auto，逐次核实际绘制及计数不变，再核减号、Reset、Home、失焦重获焦和退出重开。每个事件只分发一次，重开回到初始状态，恢复版与原件比较同位置控件。由接件者按移交说明独立复现，不直接依赖旧临时探针。
5. UI-277 先按发行目标列适用组合，按来源版变体和事件序列复验。两实例有独立计数与焦点，关一留一。仅对隔离宿主做获准的失联、错误返回与重连，核旧会话不接受新消息，禁止静默降级到另一模式。UI-167 若进入本期且涉及共享窗口，追加滚轮、公开程序定位、视口回报和重开，不能用滚轮绕行证明程序定位。
6. OS-100 的 Counter 与真实 Notes 各跑 independent、rq，两入口逐格核菜单与命令行，至少 2 × 2 × 2 个入口观察。核实际 `.desktop` 的 Exec、默认搜索路径、应用 ID、服务实例、运行时映射、包只读与应用数据可写。Notes 用唯一测试文本，编辑中文、保存、关窗重开并回读，记录内容摘要。缺入口或模式单列失败，不拿其他格填补。
7. 只在批准的隔离安装视图做 A → 坏 B → A → 有效 B → A。先记已知良品、数据摘要及恢复命令。在副本上各改一项，如错架构、清单不符、缺 provider、未完成切换。核拒绝阶段、实际未起错件、A 仍能打开。有效 B 重新验进程路径、业务和数据，再恢复 A 重验原数据、清单及旧入口，核无本案残留。不能确认回退边界时不启动切换。不能以虚拟机快照恢复替代产品回退验证。
8. 逐产品复核 OS-101、S5b 的采用提交与服务。按产品支持范围核真实业务动作及保存恢复。优先首发五款，独立记录其他批次和明确例外。OS-101 未交时先做 UI-275 等独立格，不能提前关总账。

### 5.3 结论和 H4

H4 关联 H1～H3、候选 A/B 的安装身份、两产品各入口观察、变异与恢复、退出状态、首败和复验。每条检查分别标待验、受阻、失败、通过或有据的不适用。OS-100 的 H3 就绪即可开测，无需等其归档。H4 经独立复核后交 D04 和 W4，未经验证的范围不得切换默认。已归档来源的缺陷交责任仓修复，本案记录修复提交和差额重验，不重开旧案。

### 规范增量

本案只复核已有交付承诺，SD 为空。结果以 §9、W4 接收清单及路线状态为准。若发现接口或发行合同需改动，交相应责任仓按其开发流程处理，并在此追踪到同版复验。

## 6. 测试设计

全部待执行。Windows 专树先核每个来源仓的实际 HEAD、未提交差异和冻结清单。以下为 **Aunix 来宾终端** 预检示例。变量来自已审批交付记录，逐一查明路径，不能执行包内提供的脚本。先核过错误分支，用新的终端会话执行正例。

```bash
set -euo pipefail
test "$(uname -sm)" = "Linux x86_64"
test "${XDG_SESSION_TYPE:-}" = wayland
test -n "${WAYLAND_DISPLAY:-}"
case "$WAYLAND_DISPLAY" in
  /*) socket="$WAYLAND_DISPLAY" ;;
  *) socket="${XDG_RUNTIME_DIR:?}/$WAYLAND_DISPLAY" ;;
esac
test -S "$socket"
sha256sum "${RELEASE:?}" "${APP_ELF:?}"
readelf -h -l -d "$APP_ELF"
nix-store -qR "${STORE_OUT:?}"
```

下例仅适用 OS-100 H3 安装态，先将上面输出与独立预期逐件比较。使用 H1 批准的隔离会话和测试数据，模式逐个选 `independent`、`rq`。UI-275 的独立包用来源操作表的实际入口。不得混用安装态与开发包。

```bash
test -x "${DESKTOP:?}" || exit 1
"$DESKTOP" --launch-installed "${APP_ID:?}" --render-mode "${MODE:?}" \
  --packages-root "${PKGS:?}" --release-manifest "${RELEASE:?}"
```

| ID | 操作 | 独立判据及负控 |
|---|---|---|
| V-01 | 对照来源、锁、变体、架构及外部摘要 | 错包、交换凭据和同数换键被发现，未经验证的输入不启动 |
| V-02 | VMware 控制台与真实会话 | 进程、协议与用户操作一致，锁屏或仅有 XWayland 不通过 |
| V-03 | UI-275 三轮真实交互 | B 仅加号改变，恢复 A 正确，独立核重开、焦点与主题 |
| V-04 | UI-277 及适用共享窗口 | 双开独立，宿主失联、旧代消息、恢复、关闭可区分 |
| V-05 | OS-100 两产品两模式两入口 | 实际菜单、CLI、包和加载来源相符，真实 Notes 数据重开可读 |
| V-06 | 错件与连续切换 | 每次失败保旧、成功升级再回退，同一测试数据可用，窗口与服务无残留 |
| V-07 | OS-101 首发与其余产品 | 逐入口按真实业务核，样本、别名和缺失产品不能补足分母 |
| V-08 | 向 W4 交差额表 | 删一行、换目标、旧版本、缺 H4 或以 SSH 结果填 GUI 格均阻止签收 |
| V-09 | §5.0 四类来源、实跑和旧证据 | 删来源、用 ARM64 结果、错 ELF 或只交制备、用 pilot 代替全批均必须拒绝。接收新候选要复算失效范围 |

### 集中验收交接

T-02 建独立版本行，T-05/06 在 OS-100 H3 最小预装环境核入口和恢复，T-07 接分批产品及 PTY、设备，T-08/09 复核候选与 H4。保留 V-09。只验本期最小包与适用应用，不等 M3 的 OS-106/107/108，亦不等 OS-105 归档。

在 Aunix/x86-64 普通账户按适用场景分别记录 AV 工程、A2R 只读包的独立窗与 RQ。用菜单及 `ui-desktop --launch-installed <id> --render-mode <independent 或 rq>` 核安装入口，查包摘要、事件、进程和端点。AV 仅在开发配置运行，禁止安装包静默回退。

| 移交键 | 来源 | 验证范围（按上文分工执行） |
|---|---|---|
| B07-A | [Man-009 · B07](../../../../auto-man/docs/plans/009-m3-public-av-a2r-rq.md) | P-02/P-03 的 x86-64 正路径。OS-102 先按 H3 最小包核 AV 工程与 A2R 安装包各两窗。OS-106 核包、菜单与发行记录，OS-107 在安装机复测 Counter 计数、双实例、断连和重开。 |
| B08-A | [Term-030 · B08](../../../../auto-term/docs/plans/archived/030-m3-shared-linux-pty.md) | 同版 x86-64 libautoterm_core.so 核加载路径、哈希与 22 个导出，跑 linux_pty、pty_lifecycle、autoterm-engine-ffi-tests，AutoTerm 与 Config 实开 PTY、交互、断连、缺库拒绝、回收，父进程核 exit 37。 |
| B09-A | [UI-286 · B09](../../../../auto-ui/docs/plans/archive/286-m3-graphics-media-devices.md) | UI-261 核 COSMIC 两档缩放下的真实指针命中与焦点，OS-102 核 Wayland 独立窗及 RQ 的设备与软件回退标识、缩放输入、视频和音频设备、libmpv 实际装载、暂停恢复与退出。缺设备须列明。 |
| S5b-A | [OS-105 · S5b](../105-m35-spark-apps-acceptance.md) | 按同一清单验证 Aunix x86-64 应用、包、菜单、服务、交互、失败与恢复。首发五款与后续 23 款分批，逐项说明平台适用性。 |

记录来源提交、工具和包、系统/架构、预期、实际、失败重放及负责人。移交时状态为待核，已有同版证据核实后可复用。原始分母、排除依据和未执行项单列。缺件、零执行、其他架构通过均不能抵扣。

## 7. 验收标准

| ID | 阶段 | 可复核条件 |
|---|---|---|
| AC-01 | work | V-01、02 的输入、可重建来源和真实会话身份齐全 |
| AC-02 | work | V-03、04 按交付范围实测，变体、独立操作、异常和恢复有记录 |
| AC-03 | work | V-05、06 全部必验入口及连续回退有据，H4 完整 |
| AC-04 | work | V-07～09 与 W4 候选一致，无未闭必验项，不适用有依据。核 §6 集中验收交接项及其适用范围。 |
| AC-05 | review | 独立复核来源、真实进程、负控、数据、差额、遗漏、规范影响及清理范围 |
| AC-06 | merge | 重验冻结后差额，交 W4 及 D04，折叠记录、归档和清理完成 |

**集中验收通过条件**　上述本案适用项逐项有可复算的同版通过证据或明确范围裁定。首败需具名修复和重验。独立复审确认无漏项后方可归档或签收。

## 8. 执行步骤

- [x] T-01 · work · 独立开始。从本期所有相关仓 Git 与来源 §9 建表，逐项定参考版本、负控与回退。V-01、09，AC-01、04。
- [x] T-02 · work（r04 解锁 COSMIC；r03/r05 r2 B08-A 闭合；r09 V-09 同源重建 8/8 与 `auto-man` `nix_adapter` 8/8；r14 `/4` + `/3` 语料全量 2174/2174 闭合；Spark→Aunix ARM64 交叉编译仍须在 `OS-105`/`S5b-K` 独立验证） · 接 T-01 按批核候选，按 §5.0 执行 V-09 已到项，登记缺件与责任人。预约来宾窗口并验证控制台、会话及测试目录。V-01、02、09，AC-01、04。同步核本案集中验收交接项。
- [x] T-03 · work（r04 现场 A/B/恢复A 三轮真实指针+OS 键全通过；r10 B09-A 150%/100% 两档缩放真实点击通过；r14 `027`/`028` 与汇总键闭合） · 接 T-02 的 UI-275 输入。核 V-06、V-07 历史结果，按 §5.2 第 4 项补原生指针交互及候选差额。V-03，AC-02。
- [x] T-04 · work（r04 现场 RQ 双实例独立计数、宿主失联 exit、新宿主重连均通过；r08 RQ 严格隔离零 Wayland/EGL/Vulkan/DRI/mpv 映射通过） · 接 T-02 和 UI-277 的影响判断，按适用范围做双实例、RQ 和共享窗口。V-04，AC-02。
- [x] T-05 · work（r08 正式收据 `h4-receipt.json` SHA-256 `d3c11c2e…`：r03 `check_m35_h3_matrix` 8/8 反控 + r04 现场 A/B 八格 menu/CLI 与 Notes 中文存盘/inbox.db/重开回读 + r08 RQ 隔离验证） · 接 T-02 及 OS-100 H3，独立比对包装后真实加载和八个入口观察。V-05，AC-03。
- [x] T-06 · work（r08 正式收据 `h4-receipt.json` SHA-256 `d3c11c2e…`：r04 现场 A→坏B(rc=1保A)→A→有效B(+2)→A(+1) 通过，`OS102-H3-MENU-WRAPPER` 已撤回；无残留） · 接 T-05，验证坏件、切换中断、成功与恢复，核旧数据，形成 H4 正式收据。V-06，AC-03。
- [x] T-07 · work（首发五款全部核验：Notes r04/r08 H4、AutoTerm/Config r05 r2、Explorer r13 真实 `/home/visus` 用户确认正常、Launcher r12/r13 真实拉起应用且 `auto-ui@9263a5d1f` 修复图标前缀；非首发 24 款依 2026-12-21 裁定 #2 延至 M8 后；B09-A 残余见 `OS102-B09A-MEDIA-RQ-RESIDUAL`） · 接 T-02 与分批产品输入，按 OS-101、S5b 清单复核，不必等 T-06。V-07，AC-04。
- [x] T-08 · work（r14 `corpus-audit.json` `308a7d6b…`：`/4` hello 4/4、discover 11/11、tests 11/11、repl 2/2、stdlib 17/17；`/3` pilot 6/6 + `lang-01..12` 全量 2174/2174：2059 PASS / 115 声明 SKIP / 0 FAIL，`lang-12` r1 首败冷导入墙钟已保留并 r2 122/122 重放；pilot/explorer/launcher 负控全部拒收） · 接 T-03～07 及 W4 冻结版本，补齐 V-09 各来源并重验变化项，列首次失败、修复、实际数与排除。V-08、09，AC-04。
- [x] T-09 · work（r14 `reconcile_w3b_r14.py` 7/7 反控拒绝：`w3b-keys-r14.csv` `4353a155…`，`reconcile.json` 汇总 **70 通过 / 50 已批准不适用 / 0 受阻 / 0 失败 / 0 待验**） · 接 T-08，复算 H4、x64 非图形清单、W4 对照表与回退，抽换键和冷启动检查。V-05～09，AC-03、04。
- [x] T-10 · review · 独立复审子代理 `520d19b8` 核验 `AC-01..AC-05`、`V-01..V-09`、15/15 H4 原件哈希、`2174/2174` 语料与 `120` 键对账：结论 **`PASS WITH NOTES`**（5 项非阻塞文档/债务/清理注记已逐项闭合）。AC-05。
- [x] T-11 · merge · 已先将紧凑收据迁入 `PLAN-1401` `delta18`（`actual.csv` `8b57c2f5…`，206/53/0/15/0），补齐注记与 `DEBTS.md` 链接；7 棵 `.wt/os-102/*` 专树（含 `auto-ui-fc1a` 10 行脏 `Cargo.lock`）经 `wt-guard` `clean` 移除并删 `plan-102-dev`/`fix/os102-atnum-outer-cast`；清理主机 `plan-artifacts/plan-102/auto-os`（`18,144` 文件 / `2.63 GB`）与来宾 `~/plan-artifacts/plan-102`（`765` 文件 / `2.72 GB`）；刷新 `policy.json` 并归档。AC-06。

## 9. 复审记录

### 修订前记录（以下旧排期按本节末尾的修订执行）

2026-12-19 · stage: new · PLAN-102 r1 · 用户批准 W3b，当前仅立项。T-01 起执行，未运行产品和桌面测试。

每个来源写入键、版本、动作、预期与实际值、窗口与进程、平台、通过/实跑/排除数、耗时、命令、摘要、首败、重放、恢复和下一个责任人。现场截图只留脱敏摘要，归档前折叠可复算记录，未决材料注明保留依据及释放条件。

2026-12-19 · stage: new · PLAN-102 r2 · outcome: pass · next: work / T-01。按用户批准的 M3.5 路线 r16 修订。M3.5-A 收全 x64 CLI、ABI 及图形，保留原 V-01～08 与安装 H4。 保留原状态、已验范围与历史记录。此处只评审计划，不计产品实测。

### 2026-12-19 · stage: work · r2 · T-01 · Windows 首批来源与差额

已核各仓 Git、来源计划及历史实测，T-01 完成。`D:/autostack/.wt/os-102/auto-os` 的 `plan-102-dev` 与本轮 OS 参考提交相同，专树干净。Windows 材料区 `D:/autostack/plan-artifacts/plan-102/auto-os/r01/` 已登记，本轮未写原始件。W4 T-03 尚未定版。以下是复核基点和拒收规则，**本轮来宾 CLI、ABI、Wayland、安装回退全部未运行，未签 H4**。

| 仓 | 参考提交 | Cargo.lock 的 Git 原字节 SHA-256 |
|---|---|---|
| auto-os | `5b82222d965a369ebbf27f53a517cd2f1ded22dc` | `ddd550a63681294704b8e9d7b469d6d389dc3afcd5c117a44105484ac73c7be6` |
| auto-ui | `e5df9779214831673e3acb0bbc6b298e5e7b645f` | `af65e4d8f71a549c0afe112db88eb345ac0b3ea06702ff13a69a6b58ccec5f14` |
| auto-lang | `9b8f5026f500e4327281b604b7217e746f0b25af` | `f5eecabe5c8764389f3123f00075d90bfb179ea9ad05818eb841aaf3ba2024c1` |
| auto-man | `664b9adc64e0fd4661a1d76222cf9c3a53658d07` | `4bc373caa1cb443e25037e56f5954d307a4cfa6b227c32ccd8e0656747d36d16` |
| auto-down | `48cd962fbd4ada8bdc9411ceaf1e5cdd125aace9` | 根无 Cargo.lock，按提交追踪 |
| auto-web | `10db13179af1f1cf35ba9f5ca7d05bd9e37082f0` | UI-275 的依赖，同版，仅核提交 |
| auto-os-distro | `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee` | [OS-100 H1](100-m35-aunix-desktop-release-adoption.md) 的 flake.lock |

**V-01 / V-09 来源表**　按 §5.1 从表中来源号解析对应仓的完整计划文件名。`CLI` 和 `Wayland` 分别指 `Aunix-x64-CLI`、`Aunix-x64-Wayland`，组合按产品、入口、模式和动作逐项展开，候选另列。在 W4 以 `产品.入口.模式.动作` 作为检查名。未到项按原责任人补交，不能用表中组合数充执行数。

| 来源、目标与动作 | 参考和当前判定 | 负控、恢复和下一交接 |
|---|---|---|
| Lang-1390 r3 V-06 · CLI · AC / 1040 / x86 ELF 对象与缓存 | 1385 已采用 `81f8488cfb`。1390 执行中，缺原 x86 适用逐例输入及对象清单 | 拒错机器、错 ABI 和串用缓存。S 交隔离 A 的冷暖查找、错件拒绝及恢复 A 的目标预期 |
| Lang-1391 r3 V-06 · CLI · AC / 1040 / 启动 | 未交启动与链接产物，需核实际入口、解释器、双流、早退和退出码 | ARM 件或缺依赖不得启动，旧 x86 入口重开并核输出。S 补原版基线和失败保旧样本 |
| Lang-1397 §9 V-05、07～09 · CLI · 语言双包 / pilot、全批、标准库 | 仅引用原案，详见下文。交接已记录，冻结后重算复用范围 | 不接受单端、同数换键、错 seal 或以 pilot 填全批。保留 S → W → S 恢复，W4 接采用映射 |
| Lang-1398 r3 V-01～07 · CLI · AV / C、Rust / SysV | 等 S 的 GNU runner、两种 provider、独立原型与逐位参考。核 GP 6/7、FP 8/9、16 字、七参位权 146.25、151.25、153.25 及返回位 | 错摘要、缺第二符号或第 17 字必须在调用前拒绝。核实际映射、释放再装与换代，退回同版 runner、库和配置 |
| OS-100 r4 V-01～06 · CLI · B05 / 发行预检 / 双代 | Windows H1 已登记。等 S 交 H2、W/V 交 H3 两代独立清单、Nix 输出和非图形恢复 | 改机型、换 release、重复 ID、缺 provider 或切换中断时不得起错件。复核旧索引和 A 的文件摘要，保留首败 |
| UI-275 r1 V-06、07 · Wayland · Counter / A2R / independent | 已有 wl04，未验真实指针。等同版三包、外部摘要与控制台 | 加号 A/B/恢复 A 各为 +1/+2/+1，上键始终 +1。核主题、焦点、减号、Reset、Home、退出重开 0。换目标、B 配 A 凭据拒收 |
| UI-277 r4 V-02～05 · Wayland · Counter / AV、A2R / independent、rq | 等 S 指明 x64 实际交付组合。Spark 原 12 项独立保留 | 双实例各有计数和焦点，关一留一。缺宿主或失联不可静默切换，新宿主重开拒旧消息，恢复原包 |
| UI-167 r5 V-02、04、05 · Wayland · 公开滚动入口 / 共享宿主 | 未交付，本期实际采用时接件 | 禁止滚轮代替程序定位，核可见行和回报，移除后复用 ID 不重放旧请求，恢复原宿主 |
| OS-100 r4 V-04、05 · Wayland · 安装 H4 | `counter`、真实 `015-notes` 各自 × 菜单、CLI × independent、rq，共八格全部待验。UI-276 的包 ID `notes` 须在 H2 映射到产品 | 缺一格、冒用 SSH、XWayland 或旧包均拒绝。核真实进程和协议、服务、包只读。Notes 中文测试文本存盘重开，坏 B 后与有效 B 再退 A 后分别核摘要 |
| OS-101 r4 V-01、03、06 及 S2e、S5b · CLI、Wayland 分列 · 逐应用 | 等 S 按入口交服务、支持模式及独立业务预期。首发五款见下。余 24 入口保留，Counter 单列 | 同数换键、AutoJade 漏一入口、示例替代或错服务均拒收。回退各产品最后有效包及配套服务，复验数据与重开 |

**历史证据和失效条件**

- 1397 的制备为 `619b02003a1c4a6ca47790bdbdf8ac9e92772d0f`，离线分析为 `b7d8700659eb821a22f305d0b926d65e4decc944`。原案每端 15 包，pilot 6 另计，12 批 821 例共 2174 声明，2059 PASS、115 既有 SKIP，标准库各 17/17。保留 S 的 umask 077 首败和 0022 重放、lang-12 Python 首次导入超时和同包重放。W 的 `final.json` SHA-256 为 `760bface91abb880228f4a60439bc48fc326f5d4d22d3fb76b87c69cda8a416e`。与本轮 Lang 的共同基面 `b724004c3c`，制备侧独有 AV provider、Native 和脚本修改，本轮主线另有传输脚本。未对换版作等价判定，未接管在途 1397，语言 H4 与桌面 H4 分开。
- [UI-275 报告](../../../../auto-ui/docs/reports/plan-275.md) 的制备 `eda3559a`、复审 `e080cbf4`、合入 `ea6b888b`、归档 `3a1eeb0d` 均可定位，归档至本轮 UI 仅变文档。历史 SDK SHA-256 为 `74e009a9c3706063eb2a8019dc790bff1d19ee3b550b00eff5aad092d81b832a`。x86 A 与恢复 A 的 ELF 为 `28c7de2bc25926610c65754221b30ab61dfacf16ba1a45324de5619c72633875`，B 为 `c1fd27a1cdf3aea23b1e2d3cde16b18efe16d6d3ea8f7b1cba2fab064fca225e`。wl04 的 COSMIC 150% 记录为 6 窗、24 次派发、30 帧，按钮经控件，方向键经 Wayland。Lang 从 `2a482ac0` 起变动 A2R、Native、AV，Man 从 `80527ac4` 起变动安装服务。锁相同仍需按 [重建步骤](../../../../auto-ui/docs/guides/counter-iteration.md) 复核工具、输出及独立 release。UI-278 只验 Windows。UI-279、OS-103 仅供 Spark 验证。
- OS 的 `apps.manifest` SHA-256 为 `9c4e0f8eb7805bc6c5863edca6b7ca0c786a873a06db06ef4b1c597ee07b8be8`。29 个唯一 active 入口，repo/ace 27、repo/native 1、local/ace 1。仅合并 jade-garden 和 jade-edit 为 AutoJade，计 28 产品。按 [C01](../../specs/release/m3-release-app-scope.md) 先验 `015-notes` 中文存读与写失败保旧、`027-file-manager` 文件权限与打开、`auto-term` 的 app 子目录和 PTY 回收、`028-launcher` 发现启动与焦点、`os-config` 的 auto 子目录和可逆配置，拒绝拿样本补位。
- `git ls-tree` 的真实 Notes 为 `78d2b4a77a9a604708bd6cd4eeda03ebf69538b2`，Todo 为 `6333ada05566ac695027a28d76051090da1025e6`。主检出 25 个子模块中 16 个偏离，Notes 实际 `938760ee` 且本地子模块缺目标对象。独立仓 HEAD `70cc0282`，从独立仓可按完整 pin 读取两份 `pac.at`。不得把任一 HEAD 当作候选，未改变子模块。OS 从 099 归档到当前的 B05 变更、Nix 目标和恢复条件见 OS-100 H1。

**Windows 检查**　首次读取组合仓 Notes 目标失败，Python 子项非零，外层未传播。改用 `git cat-file -e` 分仓列可达性及 `git show` 原字节后，五仓身份、清单和 pin 对账 exit 0，2.496s。专树 `python -B scripts/verify-app-links.py --root "$PWD" --metadata-only` 仍为 exit 1，0.72s，`apps/auto-get` 的 SSH 地址未通过第 25 行 HTTPS 规则。另算 25 个 URL 及导入历史 24 项，0.479s，见 [OS102-APP-LINKS](../DEBTS.md#os102-app-links)。该门仍未闭。所有用时均为命令墙钟，未做构建、用例运行、跨机收件或清理，无新增产品用例。

**下一步 T-02**　等 W4 确认冻结映射、S 交首批独立 seal 及可重建输入。先按 §5.0 核 V-09 再验会话。来宾窗口未确认，不能引用 1397 的历史通道授权。目标错版或缺件不启动，缺图形会话只保留非图形已验范围。

**2026-12-20 · 排期核对**　[顺序 1 · Windows 统筹，Aunix 现场](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#aunix)。W3b 先做 T-02 与 V-09。T-05/06 接 H3 核真实菜单、换代和恢复，T-07 分批收应用。T-08～11 完成后交 H4。 1401 增量 08 分派 120 键，OS-105 分批交来源，H4 交 OS-106 和 1401。 本次仅更新分工，未新增实测或签收。

### W4 待交清单 · 2026-12-20

W4 总账（auto-lang [PLAN-1401](../../../../auto-lang/docs/plans/1401-m35-windows-milestone-signoff.md) 增量 09）为本案保留 120 个键（Aunix-x64 CLI 65、Wayland 54、Spark 两项），当前全部待验。里程碑签收前请交回：

- 每键的 `key,status,evidence`，状态只用 `待验 / 受阻 / 失败 / 通过 / 已批准不适用`，通过须带可定位的原始结果与摘要。
- V-09 逐来源结果，含旧 ELF/1040 与 GNU SysV 的 GP6/7、FP8/9、零调用拒绝。
- 现场 H4：候选、八个入口观察、坏件/中断/恢复与旧数据核对。H3 只表示候选就绪，不能代替 H4。
- 本案冻结候选：auto-os 完整提交。T-01 记录的 `5b82222d` 之后主线已有 17 个非文档文件变更，含 `host/desktop/src/ace_host.rs`、`linux_pkg.rs` 与发布制备脚本。请给出采用的提交、锁与 25 个挂载版本。
- 回退入口与上一可用版本。L1、L2 只核适用性，不抵扣 x64。

W4 不代签外仓结果，也不以 Windows 语言侧结果抵扣本案。

### 2026-12-21 · stage: new · PLAN-102 · revision: 3 · outcome: pass（仅分工修订） · next: work（T-02）

用户确认两台主机、四种系统与架构组合。原计划 r2 文本 SHA-256 为 `2759dc1eba0f237a92ae9e3d61bf90866d095fbf967a6cbd911531293ab83889`。本次仅修订计划，未新增验证通过项。此前排期和等待条件保留作历史，当前按 §§4、6～8 及 [分平台交接表](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 执行。

接收 B07-A、B08-A、B09-A、S5b-A。保留原有验证和未决项，按本版分工完成目标环境的实测或签收核对。

采用版本、工具或场景变化时，原证据仅供对照，补验受影响项。本次修订不扩大执行、发布或环境操作授权。

### 2026-12-21 · work · r02 · T-02 Aunix/x86-64 实机与 OS-100 H3 核对及缺件登记

材料区 `D:/autostack/plan-artifacts/plan-102/auto-os/r02/`。

- **实机环境与缩放（`h3-and-env-audit.log` SHA-256 `f48058472c33087cbe1342401c3b85ca55be13091631f227f5d9d73415235ac3`）**：`visus@192.168.29.131`（`Linux x86_64`，`WAYLAND_DISPLAY=wayland-1`、`XDG_CURRENT_DESKTOP=COSMIC`、`Virtual-1 2560x1600@59.987Hz Scale 150%`、`VMware SVGA II [15ad:0405]`、`Ensoniq ES1371/ES1373`）。`/run/user/1000/cosmic-greeter-483.lock` 存在（锁屏状态，未绕过）。
- **OS-100 H3 双代产物与 ELF 核对（`h3-elf-hashes.log` SHA-256 `f706b520ab4e85d3720308497cf831bf81e2daf764f75ecabd4552bec56cbcd5`）**：`A.out`（`/nix/store/b487nqvr7j6yw93rq5iwxky8ahwlp3lx-aunix-m35-desktop-A`）与 `B.out`（`/nix/store/k5hl418nf8qcgm5nigfv7rykhvii48v1-aunix-m35-desktop-B`）各有 30 条 Nix 闭包路径；`ui-desktop`、`autonix-counter`（A/B）、`autonix-notes` 均为 `ELF64 x86_64 type=3`，与 `A.audit.json` / `B.audit.json` SHA-256 逐字节一致（`ui-desktop` `6aa42b62...`、A `counter` `40786096...`、B `counter` `e9002534...`、`notes` `d7c219d8...`、`h2.json` `174f022d...`）。
- **4 项非破坏性 `ui-desktop` 负控（隔离临时目录、`WAYLAND_DISPLAY=wayland-1`，`h3-elf-and-neg.log` SHA-256 `05ce2b385069e6738fd88678fd3b86a930780b7895254aab6691ef6c10191f47`）**：缺应用名、非法 `render_mode`、`notes` 错配 `counter.release.json`、B/A 跨代 `source_sha256` 错配 —— **`4/4` 拒绝（均 `rc=1`）**。
- **缺件与阻断单独登记**：
  - `V-09`（1390/1391/1397/1398 x86-64 CLI/ABI）：来宾无任何 `plan-139*/140*/030/286/102` 目录或产物（`v09-artifact-audit.log` SHA-256 `5b2696d12850528164de10d02c1fecf8fb075a73a82d8a93daedd963693780b2`）。
  - `B08-A`：来宾缺 `libautoterm_core.so`（x86-64）且无 `rustc`/`cargo`。
  - `B09-A`：来宾 `/nix/store` 与 `/run/current-system/sw` 均无 `libmpv`/`mpv` 软件包（0 匹配），阻断 libmpv 播放实测。
  - `B07-A` / `S5b-A`：H3 仅含 Counter/Notes 最小包；`Man-009`（3/6）、`OS-105`（仅 `origin/codex/os-105` 未合入）、`Explorer-009`/`Launcher-005`/`Term-031`/`Config-018` 均未齐备。
  - Windows 主机端缺 `D:/autostack/auto-os-distro` 检出，`auto-os` `Cargo.lock`（`W3a-278-F04` rc 101）与 `OS102-APP-LINKS`（`verify-app-links.py` rc 1）仍未闭。
- **进度**：`V-03`/`V-04` 与 H4（`T-05`/`T-06`）待解锁交互式 COSMIC 控制台与缺失交付件。**`T-02` 保持开放（`1/11`）。**

### 2026-12-21 · work · r03 · T-02 续：SSH 下 H3 独立复算、16 入口启动与行为抽验（会话仍为 greeter，非现场真窗）

材料区 Windows `D:/autostack/plan-artifacts/plan-102/auto-os/r03/` 与来宾 `$HOME/plan-artifacts/plan-102/auto-os/r03/`（`summary.md` SHA-256 `a450c190a04772e7181a8bd5fdd4855d0471c1868bff84ebbd550acbe55698a1`）。

- **会话状态**：`loginctl show-session 483` 报 `Type=wayland Active=yes State=active LockedHint=no`，但 2026-12-21 08:14 的 VMware 控制台截图（`console-on.png` SHA-256 `d0913b12...`）显示 **cosmic-greeter 登录界面仍在**，`cosmic-greeter-483.lock` 残存，`ps` 有 `cosmic-greeter`。故该会话不是可交互的已解锁桌面；r02 的“锁屏”判定仍成立，本轮 r03 全部检查只在 SSH 下执行，不能计作 V-02/V-03 的现场真窗。`/lib64/ld-linux-x86-64.so.2` → nix-ld。
- **H3 独立复算（主机侧）**：以 `scripts/check_m35_h3_matrix.py --h3 ../plan-artifacts/plan-100/auto-os-distro/r02/h3 --h3-sha256 f72ab585... --h2 .../h3/pair --h2-sha256 174f022d... --replay-log .../matrix.log --controls` 复核，`verified 16 B05 entries and replay`，8 个变异反控（A/B 各 omit/duplicate/replace-key/wrong-generation）全部拒绝，rc=0。
- **guest readelf/ELF/闭包（`readelf-wx-audit.log` SHA-256 `3727e8c5b056ce4c2c405b014672be2c866e01c296d8314a11ea1d51327a2dc4`）**：`ui-desktop`、`autonix-counter`（A/B）、`autonix-notes` 均 ELF64 x86-64 DYN，interp `/lib64/ld-linux-x86-64.so.2`，NEEDED `libssl.so.3 libcrypto.so.3 libm.so.6 libc.so.6 ld-linux-x86-64.so.2`，无 RPATH/RUNPATH，闭包各 30 路径，SHA-256 与 H3 一致。
- **B05 `--verify-only` 16/16**：A/B × counter/notes × independent/rq 全部 `verified` rc=0 且不 spawn。
- **安装态真实启动 16/16（`matrix-AB-launch.log` SHA-256 `b5463bcd...`，在 `m35-session` 下）**：A/B × counter/notes × independent/rq × menu（安装 `.desktop` Exec）/CLI 全部生出 `autonix-*` 子进程并存活；independent 映射 `libwayland-client.so.0.25.0` 且有 Wayland socket，rq 无 libwayland 而有 3 个 socket；每次清理后 leftover=0。rq 另以同代 `auto-ui-tool rqhost --pipe`（`rq-matrix.log` SHA-256 `f8a541d8...`、`rq-real-A-counter-rq.log` SHA-256 `af26de68...`）确认 `adopt`、`window opened`、`first frame`。
- **行为（应用内 MCP 控件路径，非物理指针）**：Counter A `0→1→2`、Reset→0、`-`→-1；B `0→2→4`、Reset→0；主题 Auto→Solarized→dark_mode true→Auto 且 count 不变。Notes 新建后输入中文标题/正文，按 Save 转 Saved，SQLite `notes` 行 `('n-1',2,'OS-102 中文笔记','这是 OS-102 的真实中文保存与重开测试。\n第二行。')`，关进程重开 UI 回读一致。
- **候选恢复（`m35_release_candidate.py` 隔离副本）**：A → B 清单截断（select 拒，current 仍 A）→ 有效 B（选 B）→ A → B ELF 末字节翻转（select 拒，current A）。
- **T-04 / V-04 部分（RQ 宿主与双实例，来宾 A 代安装态）**：同代 `auto-ui-tool rqhost --pipe` 两客户端分别 `adopt counter -> ...-app-1/-app-2` 并独立 `window opened` / `first frame`；关第一实例后 rqhost 记 `client 断连（EOF）——窗回收`、第二实例与窗口保留。缺宿主时 `rqhost 采纳失败 ... No such file or directory`，launcher rc=1（约 6s 超时），无残留。宿主被杀时客户端 `[rqhost-client] host lost → exit（exit-on-EOF 策略档）`（`rqhost2.log` SHA-256 `2242c7f6...`、`t04-nohost.err` SHA-256 `81871fd2...`）。双独立窗计数隔离通过（`t04-dual-independent-summary.txt` SHA-256 `b052c88b...`）：甲 +1、乙 -1 互不影响，甲 Reset 后乙仍 -1，关甲乙继续，重开甲归 0。A 代 8 入口均关闭重开成功（`reopen-A-8.log` SHA-256 `2bc1291b...`；Counter independent 重开=0，Notes independent 重开有数据，rq 入口无 MCP 计数读取）。物理指针/方向键与 rq 窗口内计数仍待现场。
- **Notes 写失败保旧（SSH，`notes-write-fail.log` SHA-256 `9e2d0eef...`）**：`inbox.db` 设只读后编辑标题并 Save，UI 显示 `Save failed. Retry or discard.`，SQLite 行仍为原值 `(保旧测试, 原始正文保留)`；恢复可写后未自动覆盖。
- **T-07 / S5b-A 清单复算（主机侧）**：`python -B scripts/m35_linux_inventory.py build --root "$PWD" --out r03/inventory/one` 及 `verify`、snapshot 重建 `two` 与 `diff` 均退出 0：29 入口、28 产品、首发 5，来源 已核入口 19 / 来源冲突 10（`inventory.json` SHA-256 `14c1c75a...`，`snapshot.json` `91fa7f81...`，Markdown `783aa2bb...`，两轮 inventory 逐字节一致）。`test_m35_linux_inventory.py` 9/9、`test_m35_spark_ledger.py` 7/7。冲突 10 项来自开发 clone 领先 OS gitlink（Notes 78d2b4a→56d8e67、Explorer 47d26b4→b88dcdd、Launcher 7d20c1e→644a21f、AutoTerm a6a554b→f35d43b、Config 1afc719→58340ce 等），OS pin 未变，按清单规则单列。
- **T-07 发现**：OS-105 ledger（`docs/reports/plan-105-spark-ledger.json`）绑定的 `os_revision` 为 `050f4388f30a6c1f34707b20d107221c54195fc9`，而该提交的 `.gitmodules` 含未修 auto-get SSH URL，`m35_linux_inventory.py build --revision 050f438...` 报 `unfrozen input .gitmodules`；当前 HEAD 重建的 inventory 与 ledger 的 OS revision 不同，`m35_spark_ledger.py check` 返回 `ledger OS revision differs from inventory`。这是 OS-105 ledger 需要以新修订重建并重新绑定，非本案 x86 应用运行结果。
- **B08-A 部分（2026-12-21，SSH 非图形）**：在 Windows 主机以 `auto-term` main `f35d43b` + Rust 1.98 `x86_64-unknown-linux-gnu` + Zig 0.15.1 `x86_64-linux-gnu.2.42` 交叉编译 `autoterm-core`（`b08-cross/b08-summary.md`）：`libautoterm_core.so` SHA-256 `27d971c9...`，ELF64 x86-64 DYN，仅 NEEDED libc/ld-linux，22 个 `autoterm_engine_*` 导出；三个测试二进制送入来宾，在私有 `unshare -r -m` 命名空间（只读 bind `/bin` 提供 `/bin/bash`、`/bin/sleep`，不改系统）内实跑：`linux_pty` 7/7、`pty_lifecycle` 1/1、`engine_ffi_integration` 5/5（`b08-run.log` SHA-256 `7c76e5b3...`）。**未闭**：AutoTerm/Config 消费者端到端开 PTY（需 Config-018 A2R 代码生成修复）、缺库拒收、父进程 exit 37 与消费者进程内 22 导出加载路径仍待；此项不计 B08-A 通过。
- **V-09 / 1398 主机侧交叉尝试（未成）**：Windows 主机以 Rust 1.98 + Zig 0.15.1 交叉构建 `ace-av --features test-toolchain --example prepare_1398 --target x86_64-unknown-linux-gnu` 时，C 侧依赖（sqlite3、ring）可经 `zig cc -target x86_64-linux-gnu.2.42` 编译，但 rustc 链接阶段把 `-lutil`/`-lrt`/`-ldl` 按 MSVC 原生库解析并在 `raw-dylibs` 找 `.dll` 失败（unable to find dynamic system library util）。未生成 1398 x86-64 runner/provider；仍等 Spark 交付件。`b08-cross` 的 cdylib 构建不受此影响（无 -lutil 等）。
- **包只读/数据可写（SSH，`ro-rw-r03.log` SHA-256 `d01aa5b7...`）**：H3 包目录与 store 为 `dr-xr-xr-x root:root`，尝试写入被 `Read-only file system` 拒绝；Notes 独立运行后数据写入隔离 `XDG_DATA_HOME/autoos/notes/inbox.db`（mode 644，含中文行），整个包树前后 SHA-256 相同 `18156a07...`；`autonix-notes` 进程 maps 命中包内 ELF 4 次。
- **材料清理**：交叉构建的 `v09-cross/target`、`b08-cross/target` 中间树已删除；`b08-libautoterm_core.so` 与三个二进制留在来宾 `r03/b08/` 及主机 `r03/` 供复核，计划合并时统一清理。
- **B09-A 设备与 libmpv 清点（SSH，`b09-devices.log` SHA-256 `7a371c1c...`）**：GPU `/dev/dri/card0`+`renderD128`（`vmwgfx`，PCI `15AD:0405` VMware SVGA II）；音频有 ES1371 (CT2518) sink/source（`wpctl`/`pactl` 可见 `/dev/snd`）；`~/.nix-profile/lib/libmpv.so.2.5.0` SHA-256 `6566e17e...`，`ctypes` dlopen 得 `mpv_client_api_version 0x20005`；`mpv --no-config --vo=null --ao=null --length=1 av://lavfi:testsrc` 出帧（320x240@25）；IPC `loadfile`/`get pause`/`set pause true`/`get true`/`set false`/`get false`/`quit` 全成功。**未做**：A2R/AV 产品窗口内 libmpv 播放与 UI 联动、平台缩放输入与真实指针命中（需解锁现场）；B09-A 不计通过。
- **B08-A 消费者引擎检查 V-01～V-03（SSH，`term031-v01-v03.log` SHA-256 `917a1b7e...`）**：来宾 `unshare -r -m` 内用 `auto-term@f35d43b` 的 `app/tests/verify_term_031.py` 对交叉编译的 x86-64 `libautoterm_core.so`（`27d971c9...`）跑 V-01 坏 cwd 拒绝、V-02 中文+空格目录/`stty 35 120`/`proof.txt` `2689367b...`、V-03 中断 rc 130、`exit 37` 与无孤儿壳；全部 pass。缺库拒收（ctypes 缺路径）由脚本转为子进程报非零，未单独记。**V-04 仍需 x86-64 `auto`/`auto-ui-tool` 与解锁桌面，未执行。**
- **B09-A 渲染器与媒体库（SSH，`b09-renderer.log` SHA-256 `dc9496b8...`）**：H3 `A` 闭包内 `find -name "*mpv*"` 无结果，即安装包不含 `libmpv`；`~/.nix-profile` 的 `mpv-0.41.0`/`libmpv.so.2.5.0` 是用户 profile，非 H3 交付闭包。independent Counter 进程 maps 可见 `libvulkan.so`、`libvulkan_lvp.so`（lavapipe 软件 Vulkan）、`libvulkan_dzn.so`、`libEGL_mesa`、`libgallium`、`libgbm`、`/dev/dri/renderD128`，环境无显式软件回退开关；GPU 为 `vmwgfx`（VMware SVGA II）。B09-A 的 libmpv 产品联动、缩放指针命中仍需解锁现场与含 libmpv 的安装包。
- **B 代 8 入口关闭重开（SSH，`reopen-B-8.log`）**：B 代 counter/notes × independent/rq × menu/CLI 各 run1+run2 均生出子进程；Counter independent 重开 `Counter: 0`，rq 入口无 MCP 计数。`c6a4ace3...`
- **V-09 / 1398 GNU SysV x86-64 实跑（SSH，`v09-1398-run.log` SHA-256 `3be20ff8...`）**：主机以 `auto-lang` main `34a8c0e496` 用 Rust 1.98 + Zig 0.15.1 交叉构建 `prepare_1398`（Windows 宿主）+ x86-64 GNU 夹具（C/Rust provider、from_c/from_rust、v2/partial/missing）与 `plan1398_dynamic_scalar` runner；夹具 DT_NEEDED 在 Windows 链接时写入反斜杠（`out\libscalar_r.so`、`.\libscalar_c.so`），已改回纯 SONAME 并刷新 fixture.json 哈希。来宾 `AV_SCALAR_FIXTURES` 实跑：7/7 测试通过（checked_source、load_rejections_and_reload、process_abi_matches_native、rust_stamp_and_image_lifetime、scalar_returns_and_limits、scalar_vectors、typed_consumers），`from_c` 输出 `C->Rust 146.25 151.25 153.25 285 1496 506 bits=7`、`from_rust` 输出 `Rust->C 146.25 151.25 153.25 285 1496 506 bits=7`，`RUN_RC=0`（0.36s）。**未做/待补**：交付件非 Spark 原封 seal（主机交叉重建的等价替代性需按 1398 §9 复核）、1397 全批与 stdlib、1391/1040 旧 ELF、1403/1405/1406/1407 未执行；`1398` x86-64 键可标预检通过但须保留来源/摘要差异说明。
- **V-09 / 1403 与 1405 GNU SysV x86-64 实跑（SSH，`v09-1403-1405-1398-run.log` SHA-256 `9bb3db9f...`）**：同法在主机以 `auto-lang` main `34a8c0e496` 交叉构建 `prepare_1403`/`prepare_1405` 与 `plan1403_aggregate`/`plan1405_callbacks` runner 及夹具（Windows 链接后 DT_NEEDED 反斜杠已改回纯名并更新 fixture.json 哈希）。来宾 `AV_AGG_FIXTURES` 实跑 `plan1403_aggregate` **4/4**，`AV_CALLBACK_FIXTURES` 实跑 `plan1405_callbacks` **6/6**；消费者 `agg/out/from_c`、`agg/from_rust` 输出 `C->Rust 6` / `Rust->C 6`，`cb/out/from_c`、`cb/from_rust` 输出 `C->Rust 3` / `Rust->C 3`。**注意：这是主机同源重建的等价夹具，不是 Spark 原封 seal 交付件**（1398/1403/1405 §9 要求 B/A 收件与外部摘要），正式 V-09 键仍需 Spark 正式交付与独立 seal 复核；此结果仅作预检通过记录。
- **V-09 / 1040+1041 x86-64 ELF 实跑（SSH，`v09-1040-1041-run.log` SHA-256 `3399e430...`）**：主机以 `auto-lang` main `34a8c0e496` 交叉构建 `ace-native` 的 `linux` 测试目标（11 项，含 `linux_elf_1040` elf00～06 与 `console_out_linux_1041` 3 项），并补 `ACE_LINUX_TEXT_OBJECT`（`rustc --emit obj linux_text_runtime.rs`，SHA-256 `bd9db95c...`）与 `ACE_LINUX_AV_RUNNER`（`mn-linux-av-runner`，SHA-256 `e67113ab...`）及来宾 binutils `ld` 作为 `ACE_LINUX_ELF_LINKER`。来宾实跑 **11/11 通过**（2.27s）：elf01 中文/NUL 双流退出，elf03 缓存身份/恢复，elf04 缺符号链接反控，elf05 AV 同源取消与授权，elf06 超时回收，vmem；1041 ac/av/sigpipe。**注**：这是主机同源交叉重建的等价产物（非 Spark 原封 seal）；1391/1040 键仅作预检。
- **V-09 / 1397 语言双包前置核查（未制备）**：`prepare_ace_linux.py` 的 `missing_preparation_inputs` 返回空（源码/组配置/套件/linux 用例均在），但主机 `auto-lang` 主检出有 18 项未提交文档改动，按 1397 规则须在干净冻结检出上制备（禁用 `--allow-dirty` 签收）；且全量 12 批制备耗时约 1300s+、需 Spark 正式 seal。**未执行 1397 全批/pilot/stdlib 制备**，仍待 Spark 正式交付。
- **外部依赖更新（2026-12-21，UI-278 r09）**：W3a 关闭 T-05（`verify-app-links.py --metadata-only` rc 0，`apps.manifest` 未变），T-06 依 r6 修订缩为“auto-os 桌面能启动”并通过：Windows `ui-desktop.exe` 三次启动窗口存活，但客户区 22s/62s 采样均为纯深色 `0b1120`、无外壳内容（登记 31 条桌面可见），未判定为失败交 auto-os/W4。该观察涉及同一 `ui-desktop` 宿主，Aunix 对应桌面启动/外壳呈现需解锁后列入 H4 现场核。
- **1406-A（host_files 长键值/argv）适用性核查**：`tests/aac-host/tests/host_files.rs` 的 `cfg` 仅允许 `windows x86_64` 与 `linux aarch64 gnu`，**不含 x86-64 Linux**，故该子项对本案 `Aunix-x64-CLI` 目标无适用义务（若 Spark 后续在 x86-64 上放开 cfg 则另核）。1406-A 的共享 sysplat/旧 x64 启动与 ELF 部分由本档案 1040/1041 11/11 预检覆盖（同源重建）。
- **W4 120 键状态草案（`w3b-keys-draft.csv` SHA-256 `f04e0737...`；r05 r2 后 30 通过 / 90 受阻；r04 记录时为 `ed8a442b...`）**：r04 现场更新：通过 26、受阻 94（H4 八格菜单/CLI 与 independent/rq 现场均通过；其余为 V-09 同源重建预检缺 seal、V-09 正式交付、1397、Config-018、产品 x86-64 包等）。键集合取自 1401 delta12 `actual.csv` W3b 行（Aunix-x64-CLI 65、Wayland 54、Spark 1）。r03 的 SSH 启动与 MCP 行为记录仅作排查和预检，不计 W4 的现场通过。
- **UI-275 键盘路径（SSH 下应用内 MCP `autoui_keyboard`，非现场）**：A/B 两代安装态 Counter，`ArrowUp` 均 +1（0→1→2），`Home` 归 0，`ArrowDown` -1，`Home` 后 press + 得 A=1、B=2；仅作预检，不计 V-03 通过，物理鼠标与 OS 级键仍待锁屏解除后的 VMware 控制台现场。
- **r03 独立负控 12/12（`neg-controls-r03.log` SHA-256 `c128fe4d...`）**：1 正例 verify-only rc=0；缺应用名、非法模式、错 release、跨代、ARM e_machine、ELF 末字节、重复 JSON 字段、入口越界、重复包目录、错 signature_status、自递归菜单全部 rc=1 拒绝。
- **入口/环境/映射（`entry-env-r03.log` SHA-256 `14a97ce4...`）**：`AUTO_OS_PACKAGES_ROOT`+`AUTO_OS_RELEASE_MANIFEST` 环境解析 `--verify-only` rc=0；4 个 `--render-desktop-entry` 输出与安装 `.desktop` 逐字节一致；independent 子进程 maps 含 `libwayland-client.so.0.25.0`、`libwayland-egl`、`libxkbcommon`、`libEGL`（libglvnd+mesa）、`libvulkan`（mesa dzn/lvp）与 `libssl/libcrypto`，另有 10 条 X11 传递依赖（GL 传递，非连接）；`ui-desktop` 仅 openssl 相关。
- **T-06 应用级恢复（`h4-app-recovery.log` SHA-256 `07ef32bddb80aa05f30ce26620a7241a6c9f946656a9be8e944a9d6de1e4c9ee`）**：在 OS-100 r02 guest pair 上依次选 A → B → A，每步用 `m35-session` 启动 counter（independent），分别验证 ELF `40786096...`/`e9002534...`/`40786096...` 且 `Counter: 0`；bad-B 截断与 ELF 末字节翻转拒绝见 selector 级 `recovery-A-B-A2`。
- **仍缺/受阻（r03 末状态）**：V-09 x86-64 产物（1390/1391/1397/1398/1403/1405）来宾仍无；B08-A 已交叉构建 x86-64 `libautoterm_core.so`（`27d971c9...`）并在来宾跑过 `linux_pty` 7/7、`pty_lifecycle` 1/1、`engine_ffi_integration` 5/5 与 `verify_term_031.py` V-01～V-03，**未闭**的消费者端到端（AutoTerm/Config 安装包、V-04、缺库拒收转译、22 导出加载路径）仍待；B09-A 已做设备/libmpv/渲染器清点，产品联动播放与缩放指针命中未做，且 H3 闭包不含 libmpv；B07-A/S5b-A 仅 Counter/Notes 最小包。**VMware 控制台仍为 cosmic-greeter 锁屏**（`cosmic-greeter-483.lock` 在，greeter 进程在），V-02/V-03 现场真窗与物理鼠标/方向键未执行；SSH 无 uinput/ydotool/evdev 权限（仅 `zwp_virtual_keyboard_manager_v1` 文本）。**T-02 保持开放。**

### 2026-12-21 · work · r04 · T-03/V-03 现场真窗（用户解锁 VMware 控制台后人工操作）

材料区 `D:/autostack/plan-artifacts/plan-102/auto-os/r04/`（`manual-summary.md` SHA-256 `c6e73eb5...`；控制台截图 `console-max.png`、`desktop-before.png`）。

- **会话**：用户于 09:43 解锁 visus 的 COSMIC 会话；`cosmic-greeter-483.lock` 消失，`loginctl` State=active LockedHint=no，VMware 控制台显示桌面与 cosmic-term，`/sys/class/drm/card0-Virtual-1/dpms`=On。
- **方式**：Agent 逐轮以 `m35-session` 在隔离 HOME/XDG 启动安装态窗口（A/B/A），用户经 VMware 控制台以**真实鼠标与键盘**操作并回报观察（不再由 Agent 自动点击/截图）。
- **A → B → 恢复 A（UI-275 三轮，Aunix-x64-Wayland 独立窗）**：
  - A 代（ELF `40786096...`）：点 `+` 0→1；`↑` 1→2；`↓` 2→1；`Home`→0；`+`×2→2、Reset→0；Solarized/切换明暗/Auto 配色切换且计数不变；× 关闭后进程退出。
  - B 代（ELF `e9002534...`）：`+` 0→2；`↑`→3；`↓`→2；`Home`→0；`+`×2→4、Reset→0；主题抽屉切换同 A；× 关闭正常。
  - 恢复 A（ELF `40786096...`）：与 A 相同步骤全通过；× 关闭后无残留。
  - 三轮后 `ps` 无 `autonix-counter`/`rqhost` 残留；V-03 现场通过（此前 r03 的 SSH 预检不计现场）。
- **边界**：本轮只做 independent 单实例 + 真实指针/键；RQ、双实例、宿主机失联与 Notes 现场另轮。- **RQ 双实例与宿主失联（r04 现场人工，接 V-04）**：同代 `rqhost --pipe os102-r04-manual-dual` 下两客户端 `adopt counter -> app-1/-app-2` 各开 480x320 窗，用户确认甲 `+` 1、乙 `-` -1、甲 Reset 0、乙保持 -1，关甲乙留、关乙消失；对 `rqhost` 发 SIGTERM 后两客户端均 `[rqhost-client] host lost → exit（exit-on-EOF 策略档）` 退出且无独立窗回退；同名新 rqhost（PID 33730）重连后新客户端 adopt `app-1` 开窗、计数 0、`+`→1，不继承旧会话。
- **Notes A 代独立窗中文存盘与重开（r04 现场人工，V-05）**：隔离 HOME 启动 `notes` independent，用户真实输入新建笔记（标题「中文笔记」、正文「这个笔记很中文」）保存并关窗，SQLite `inbox.db` 行 `('n-1','中文笔记','这个笔记很中文',2)`；重启同目录后用户确认左列显示并回读标题/正文正常；关窗后无残留。
- **Notes RQ 现场（r04，V-05）**：同代 `rqhost --pipe os102-r04-notes-rq`，Notes rq 客户端 `adopt notes -> app-1`，480x320 窗口 opened/first frame；用户确认已存「中文笔记」显示正常；关窗后 rqhost `末窗关闭——daemon 退出`，无残留。
- **H4 安装态 A→坏B→A→有效B→A（r04 现场人工）**：来宾 r04/h4/pair 副本（A/B 全量 payload）；基线 A `ui-desktop` `6aa42b62...`/counter `40786096...`；截断 B `counter/package-manifest.json` 后 `select B` 被拒 `digest mismatch`（rc=1）、current 仍 A 且 A 文件未变；恢复有效 B 后 `select B` rc=0 启动 B counter（ELF `e9002534...`，用户确认 `+`→2）；切回 A 后启动 A counter（ELF `40786096...`，用户确认 `+`→1）；全程无残留。
- **r04 现场误报撤回（OS102-H3-MENU-WRAPPER 不成立）**：此前把 H3 外层 4 个 `.desktop` 复制到 `~/.local/share/applications` 后从 COSMIC 菜单点击无窗口（`WaylandError(Connection(NoWaylandLib))`），曾登记为 H3 包装缺陷。核对 OS-100 §9/§10 契约：`现场菜单消费者和 CLI 均从 "$OUT/bin/m35-session" <命令> ... 进入单代隔离会话，不能直接把菜单注册到现有用户`，且 `B05 渲染 8 份菜单逐字节相同`（菜单 Exec 必须等于 `--render-desktop-entry` 输出）。故绕过 `m35-session` 注册菜单属测试方法错误，`NoWaylandLib` 为预期结果，**不是 H3 缺陷**；不应修改 `auto-os-distro` 的菜单（否则破坏 B05 逐字节校验）。正确做法是 `"$OUT/bin/m35-session" <菜单 Exec 的命令与参数>`，见 r03 matrix 与 r04 现场。
- **H3 菜单正确消费者的现场验证（r04 现场）**：按契约在 `"$OUT/bin/m35-session"` 内执行菜单的 Exec（counter independent），窗口正常打开，用户确认窗口出现（Counter 0）。结论：菜单 Exec 内容正确、无缺陷；临时复制到用户目录的菜单已删除，系统未改、无残留（`manual-summary.md` SHA-256 `74ffd537...`）。
- **B08-A 消费者端分工（2026-12-21，用户）**：AutoTerm 与 Config 的 x86-64 包构建/打包由另一会话负责；本案已完成的交叉编译 `libautoterm_core.so`（`27d971c9...`）与 `linux_pty` 7/7、`pty_lifecycle` 1/1、`engine_ffi_integration` 5/5、`verify_term_031` V-01～V-03 预检留在 §9 r03。待对方交付 x86-64 安装包后，再回来做 Aunix 来宾消费端验证（AutoTerm/Config 实开 PTY、交互、断连、缺库拒绝、回收、父进程 exit 37）。在此前 B08-A 不计通过。
- **其余三格菜单入口现场（r04 续）**：按契约 `m35-session <menu Exec>` 启动，rq 格先起同代 `rqhost --pipe`。Counter-rq-menu 用户确认窗口正常、关后 rqhost `末窗关闭——daemon 退出`；Notes-independent-menu 用户确认窗口出现、关后无残留（全新隔离 HOME 无旧笔记，属数据隔离预期）；Notes-rq-menu 用户确认 Notes RQ 窗口出现、关后 rqhost `末窗关闭——daemon 退出`。至此 H4 八格 menu/CLI 均有现场确认（`manual-summary.md` SHA-256 `74ffd537...`）。
- **B 代 RQ 双实例与四格 menu 现场（r04 续）**：B 同代 `rqhost --pipe os102-r04-B-dual` 两客户端 `adopt counter -> app-1/-app-2`，用户确认 B 加号 +2、乙 `-` -1、甲 Reset 0、乙保持 -1、关甲留乙、关乙后 rqhost `末窗关闭——daemon 退出`；B Counter-rq-menu（`m35-session <autonix-counter-rq.desktop Exec>`）用户确认窗口 `+`→2；B Notes-independent-menu 用户确认 Notes 窗口；B Notes-rq-menu 用户确认 Notes RQ 窗口、关后 `末窗关闭——daemon 退出`（`manual-summary.md` SHA-256 `74ffd537...`）。
- **independent 双开现场（r04 续）**：两个独立隔离 HOME 启动 A 代 `counter` independent（PID 35280/35299），用户确认两窗各自 `Counter: 0`、甲 `+` 1 乙仍 0、乙 `-` -1 甲仍 1、甲 Reset 0 乙仍 -1、关甲留乙、关乙全消失；无残留（`manual-summary.md` SHA-256 `74ffd537...`）。
### 2026-12-21 · work · r05 · B08-A 消费者包交付审计（SSH 非图形，不替代现场）

材料区 `D:/autostack/plan-artifacts/plan-102/auto-os/r05-b08a/`（来宾 `/home/visus/plan-artifacts/plan-102/auto-os/r05-b08a/`）；审计脚本与收据在 `audit/` 子目录。交付来源为另一会话（`auto-term f35d43b`、`auto-os-config d5523a6`、`auto-ui eae4d6a4e` 含 `0b39e5c39`、`auto-lang ab61758085`）；非 Spark 正式 seal，按消费者包收口审计。

- **交付件与哈希（主机与来宾 `sha256sum` 一致）**：`pkgs/auto-term/bin/autonix-auto-term` 50,647,264 B `f6c0e07d...`（`source_sha256 17b97b48...`、`a2r_lib_rs_sha256 df566417...`、`manifest 7c0efa36...`、`build-auto-term.json 22c695c0...`）；`pkgs/os-config/bin/autonix-os-config` 52,262,592 B `2c988e51...`（`source cb786c79...`、`a2r_lib_rs b831a256...`、`manifest 474765ea...`、`build-os-config.json d6e83fe7...`）；`bin/auto-os-config-back-server` 3,926,768 B `a4b116cc...`。`auto.app/1` / `auto.release/1`（`abi x86_64-unknown-linux-gnu.2.42`，`signature_status digest-only-unsigned-m3-w2`，非发行签名）。
- **交付会话收据复核**：
  - `verify_b08a_aunix.py 197b28d3...` → `b08a-verify-receipt.json 62ce3c86...`：`check_a_elf_audit` **pass**（3 ELF + `libautoterm_core.so 27d971c9...` 均 ELF64 x86-64，无 `libX11/libxcb/xkbcommon-x11` NEEDED，22/22 `autoterm_engine_*` 导出）。`check_c`（缺库）未映射、无 panic、无残留。`check_b`（AutoTerm 正例）`pty_children_count=0`，日志 `spawn "/bin/bash" 失败 ... ENOENT`（NixOS 无 `/bin/bash`）；`check_d1`（Config 正例）`mapped_libautoterm_core=false`、断服存活、端口释放、无残留，`daemon_modules_count=null`（脚本未传 `--port`，daemon 实听 17901）。`check_b/c/d1/d2` 均无 `status` 字段，不能按脚本自身口径判 pass。
  - `verify_b08a_live_pty.py f6253979...` → `b08a-live-pty-receipt.json 85fae2f6...`：`autoterm_live_pty` pass 依赖私有 `unshare -r -m` 把临时 fake bin 绑到 `/bin`（仅 bash/sh），得到 bash PID 35650 fd0 `/dev/pts/1`、cwd 中文目录、`leftovers=[]`；`config_daemon_and_mcp` pass 仅覆盖 9 模块、PUT 200、重启后 `dock_position=top`、断服存活、端口释放、`mapped_libautoterm_core=false`；两例均**无交互输入、Ctrl+C、`exit 37` 或 Config 终端页证据**。
- **本会话独立审计（`audit/`，SSH 非图形）**：
  - `audit_autoterm_profile.py 8f71fc03...` → `audit-autoterm-profile-receipt.json 8a17ab44...`：**不经 unshare、不改系统**，以 `AUTOTERM_CONFIG` profile 指定 `/run/current-system/sw/bin/bash` + `AUTOTERM_ENGINE_DLL` 启动 AutoTerm，**pass**：`mapped_libautoterm_core=true`、`mapped_libwayland_client=true`、子进程 bash PID 35923 fd0 `/dev/pts/1`、cwd 中文目录匹配、退出后无残留。NixOS 缺 `/bin/bash` 可由 profile 配置绕过（缺省回落仍是 `/bin/bash`，属产品缺省缺口）。
  - `audit_config_pty.py 54ef9bc3...` → `audit-config-pty-receipt.json 861cc226...`：**fail**。Config A2R + back-server 启动、MCP 就绪、快照含 AutoTerm 侧栏文本，但 `autoui_action press` 侧栏项 `delivery sent=1 delivered=0`、`sidebar.store.active_id` 仍 `desktop`（同样按 `浅色` 按钮也 `delivered=0` 且 `dark_mode` 未变），无法用 MCP 进入 AutoTerm 页，`mapped_libautoterm_core=false`，未产生 PTY。未判定为 Config 产品缺陷（MCP press 投递在本构建 A2R 运行时未生效，无法区分注入面还是页面），记未验证。
- **B08-A 结论（r05）**：交付件（x86-64 ELF/摘要/无 X11 NEEDED/22 导出）与 **AutoTerm 消费者端**在 stock Aunix 以 profile 配置实开 PTY 已通过；**仍未闭**：(1) 两端真实入口交互与 `exit 37`（`pwd`/`stty size`/`sleep 30`/Ctrl+C/`exit 37` 与父进程退出码）无现场证据；(2) **Config 终端页**未进入、未实开 PTY（`auto-os-config-back-server` 无 `/api/term*` 端点，Config A2R 是否走 `native_term` 待现场点击确认）；(3) 缺库拒绝仅脚本级（无 panic/无残留），缺现场级核验；(4) 包 ELF 对应的运行时来源提交需随来源固定。**B08-A 保持未通过，按 AC-04 不抵扣。**
- **W4 键草案**：4 条 `auto-term`/`os-config` 键（CLI `预检入口与缺件拒绝`、Wayland `核真实产品与服务适用性`）证据由“无 x86-64 包”改为 r05 包与缺项，状态仍 `受阻`（26 通过 / 94 受阻，`w3b-keys-draft.csv` SHA-256 `152398b8...`）。

### 2026-12-21 · work · r05 · B08-A r2 复验（修复默认 shell 与 Config A2R，SSH 非图形 + 现场手测）

另一会话回交 r2：`auto-term 485e7fa`（Linux 默认 shell 经 `$SHELL` → `/bin/bash` → `/run/current-system/sw/bin/bash` → `/bin/sh`），`auto-ui dacbe4d7d`（`json!` 动态值字段保持不按 `id` 启发式转 i32，修 Config 侧栏 `active_id` 变 0）。`r05-b08a/r2-latest/` 为主机留档；来宾同路径 `/r05-b08a/`。

- **r2 交付件（主机/来宾 `sha256sum` 一致）**：`pkgs/auto-term/bin/autonix-auto-term` 50,650,208 B `32c504ae...`（`a2r_lib_rs e1807ff9...`、`manifest 4d6212c0...`）；`pkgs/os-config/bin/autonix-os-config` 52,256,192 B `59c1845d...`（`a2r_lib_rs d6e9a63a...`、`manifest c96acd2c...`）；`lib/libautoterm_core.so` 1,365,744 B `75aa2f18...`（release；主机以 `485e7fa` 用同款 Rust 1.98 + Zig 0.15.1 复建 **byte-identical `75aa2f18...`**，`r2-build/target-rel`）；`auto-term.release.json 1b61a119...`、`os-config.release.json 05f1207f...`；`build-auto-term.json a27a2a35...`、`build-os-config.json 512bdaef...`（同 `host_tool 43c5cde3...`）。
- **r2 stock e2e（`verify_b08a_stock_e2e.py 22b464ff...` → `b08a-stock-e2e-receipt.json 2ca363ac...`，**overall pass**，无 unshare/fake-bin/`AUTOTERM_CONFIG`）**：
  - `check_1` ELF：4 件 `ELF64 x86-64`、无 `libX11/libxcb/xkbcommon-x11` NEEDED，`libautoterm_core.so` 22/22 `autoterm_engine_*` 导出，pass。
  - `check_2` AutoTerm `$SHELL` 继承：`pty_children_count=1`（bash PID 37374，`/run/current-system/sw/bin/bash`，fd0 `/dev/pts/0`，中文+空格 cwd），`mapped_libautoterm_core=true`、`leftovers=[]`，pass。
  - `check_3` AutoTerm `$SHELL` unset：回落 `/run/current-system/sw/bin/bash`（PID 37400），pass。
  - `check_4` AutoTerm 缺库：`pty_children_count=0`、`mapped_libautoterm_core=false`、无 panic、无残留，pass。
  - `check_5` Config A2R：9 模块含 autoterm；侧栏 `vnode_4646730659010561686` press → `active_id=autoterm`、`active_view_name=autoterm_page`；New Session → `term_handle=1`、`term_status=running`、进程 maps 含 `libautoterm_core.so`、PTY bash PID 37468 fd0 `/dev/pts/0`；**proof 文件** `calc.txt=B08A_CFG=42`、`sz1.txt=24 80`、Resize 后 `sz2.txt=30 100` 且视图 `cols=100 rows=30`；`sleep 30` 子进程出现后 Interrupt → `after_ctrlc.txt=AFTER_CTRLC`；`exit 37` → `term_exited=true`、`term_status=exited`、`session exited` 可见、PTY 子进程 0（`exit_37_marker_ok=true`）；Close→New Session→Close：`reopen_pty_count=1`、`term_handle_after_close=0`、`pty_children_after_close=0`；停 daemon 后 client 存活、端口释放；`leftovers=[]`、`no_panic=true`，pass。
  - `check_6` Config 缺库：`nav_ok=true`、`term_handle=0`、`term_status=idle`、`mapped_libautoterm_core=false`、日志 `libautoterm_core.so 未找到`、无 panic、无残留，pass。
- **r2 Rust 测试（x86-64，同一 `75aa2f18...` lib，私有 `unshare -r -m` 仅把 `/bin` 绑到 bash + coreutils sleep，系统未改）**：`linux_pty` **7/7**、`pty_lifecycle` **1/1**、`engine_ffi_integration` **5/5** 全 pass（`r2-latest/r2-run.log 59e72997...`）。注：首跑 2 败因 fakebin 的 `sleep` 是 symlink 到 multicall `coreutils`（`/proc/<pid>/exe` 后缀不是 `sleep`），改为实体副本后全过；非产品失败。
- **父进程核 `exit 37`**：以 ctypes 直调 `75aa2f18...`，`autoterm_engine_spawn(80,24,NULL)`（`SHELL=/run/current-system/sw/bin/bash`），写 `exit 37
`，`feed_ready` 后行内 `[AutoTerm exit: 37]`、`is_exited=1`、shell 退出、`free` 后无残留（`r2-latest/exit37-parent-result.json b8824270...`）。
- **Config 持久化复验**：r2 daemon 9 模块、`PUT /api/config/desktop {"dock_position":"top"}` 200，重启 daemon 后读回 `top`（`r2-tests/cfg-persist-result.json`）。
- **现场手测（r05 前一包，用户 VMware 控制台真实键盘）**：AutoTerm 窗口 `pwd` 显示中文目录、`stty size`、`sleep 30`+Ctrl+C、`exit 37` 出现 `[AutoTerm exit: 37]`；Config 侧栏 AutoTerm → New Session 开终端并交互，用户确认通过（`manual/manual-summary.md 65df64cb...`；该轮为 profile 配置的 r05 前包，与 r2 的 MCP/proof 自动证据分开记）。
- **B08-A 结论（r05 r2）**：同版 x86-64 `libautoterm_core.so`（`75aa2f18...`，主机同源复建 byte-identical）、22 导出、无 X11 NEEDED；`linux_pty` 7/7、`pty_lifecycle` 1/1、`engine_ffi_integration` 5/5；AutoTerm 与 Config 实开 PTY、交互（`B08A_CFG=42`、`24 80`）、Resize（`30 100`）、Ctrl+C、`exit 37`/父进程核、缺库拒绝、Close/重开/回收、Config 断服存活与端口释放、配置持久化全部 pass；**B08-A 通过**（证据为 stock Aunix 非图形 + r05 现场手测；独立复审 AC-05 仍待 T-10）。
- **W4 键草案**：4 条 `auto-term`/`os-config` 键（CLI `预检入口与缺件拒绝`、Wayland `核真实产品与服务适用性`）证据更新为 r05 r2 包与 e2e 收据，状态改 `通过`（30 通过 / 90 受阻，`w3b-keys-draft.csv` SHA-256 `38f25d4a...`）。

### 2026-12-21 · work · r06 · B07-A / S5b-A 首发 Launcher、Explorer x86-64 包（主机交叉构建 + 来宾 stock Aunix 非图形）

材料区 `D:/autostack/plan-artifacts/plan-102/auto-os/r06-b07/`（来宾 `/home/visus/plan-artifacts/plan-102/auto-os/r06-b07/`）。**非 Spark seal**，按 B07-A 消费者包收口审计。

- **来源与工具链**：`auto-launcher 644a21f`、`auto-explorer b88dcdd`、`auto-get 0b49579`（Explorer 的 `dep downloadsfp` 相对路径）；`auto-ui` 于干净 worktree `dacbe4d7d` + `auto-ui-fix`（修复见下）重建 `emit-aunix-a2r-app`（`6d906f51...`）；`auto-lang ab61758085`、`auto-web 41f490cd`、`auto-down 48cd962f` 兄弟树。Rust 1.98 + Zig 0.15.1 交叉 `x86_64-unknown-linux-gnu.2.42`，OpenSSL sysroot `plan-153/sysroot-openssl`。
- **发射器回归修复（auto-ui `f68ca88e4`，已合入 master 并推送 origin）**：Plan-030 后继加入的 `ends_with(" as i64)")` 守卫把 `__at_idx(&(self.d_size), (i) as i64)` 的参数内强转误判为表达式外层强转，导致 Explorer 编译报 11 错（3 处 `Value` 相加 E0277 + 8 处 `Value as i64` E0605）。改为 `is_outer_int_cast` 剥离外层括号后再判，新增回归测试 `dynamic_list_index_arith_wraps_in_at_num_despite_arg_cast`；`plan039_a2r_gap_codegen_tests` 28/28 通过（含原 Plan-030 用例）。
- **交付包（主机/来宾 `sha256sum` 一致）**：
  - `pkgs/launcher/bin/autonix-launcher` 50,366,944 B `deb560c6...`；`package-manifest.json` `484ae7c0...`；`launcher.release.json` `5ef0696a...`；`build-launcher.json` `44ceca66...`；
  - `pkgs/explorer/bin/autonix-explorer` 51,567,432 B `5138ecf4...`；`package-manifest.json` `953f756c...`；`explorer.release.json` `391030a7...`；`build-explorer.json` `1ff79327...`；
  - 两包 `auto.app/1` / `auto.release/1`，`abi x86_64-unknown-linux-gnu.2.42`，`render_modes [independent, rq]`，`services []`，`signature_status digest-only-unsigned-m3-w2`；锁审计仅新增 `autonix-launcher` / `autonix-explorer`。
- **来宾 stock Aunix 静态审计与首帧（`guest/verify_r06_stock.py b0c2d383...` → `r06-stock-audit.json de3beafa...`，**overall pass**）**：
  - static：两包均 ELF64 x86-64，仅 NEEDED `libssl.so.3/libcrypto.so.3/libm.so.6/libc.so.6/ld-linux-x86-64.so.2`，无 `libX11/libxcb/xkbcommon-x11`；manifest/ELF/release 摘要互一致。
  - Launcher：隔离 HOME 启动，`mapped_libwayland_client=true`，MCP 首帧 0.74s，快照含“Open launcher (Ctrl+Space · IME 机 Ctrl+Alt+Space)”“standalone mock registry”；无 panic，无残留。
  - Explorer：隔离 HOME 启动，`mapped_libwayland_client=true`，MCP 首帧 0.31s，快照含工具栏“搜索当前目录…”“下载任务/收藏/预览/新建文件夹/新建文件”与侧栏“快速访问/此电脑”；日志仅 HUD 降级提示（`sticky` 不支持，非错误）；无 panic，无残留。
- **B07-A / S5b-A 结论（r06）**：首发 **auto-term / os-config / launcher / explorer** 的 x86-64 A2R 设施包均产出并在 stock Aunix 实开首帧（term/config 见 r05）。**未闭 / 范围**：(1) 两款新包只做了 **首帧 + 首窗**，尚未在真窗执行 Launcher 搜索/键盘启动/焦点或 Explorer 文件读写、中文目录、权限拒绝、删除/恢复等业务动作；(2) 没有 H3 正式安装入口/菜单与 H4 覆盖（当前为消费者包级运行，未加入 `pair/` 选择器）；(3) Launcher 首帧落在 **standalone mock registry**（`auto run` 式独立入口），不是 H3 注册表/Host 注入形态，真实桌面注入路径未验；(4) Explorer 的 `back.api`/auto-get 托管服务未开，`render: vue + api: vm` 下文件列表为空/演示态，真业务依赖 auto-get 服务与 B06 对话框；(5) `030-video-player` 未构建（延后按 OS-101 C01 口径）。B07-A 与 S5b-A 保持未通过。
- **W4 键草案**：4 条 `027-file-manager`/`028-launcher` 键（CLI 预检入口与缺件拒绝、Wayland 核真实产品与服务适用性）证据更新为 r06 包 + 首帧，状态仍 `受阻`（业务动作与安装入口未验）。

### 2026-12-21 · work · r07 · B09-A 媒体/缩放/设备（主机交叉构建 + 来宾 stock Aunix Wayland 非图形）

材料区 `D:/autostack/plan-artifacts/plan-102/auto-os/r07-b09/`（来宾 `/home/visus/plan-artifacts/plan-102/auto-os/r07-b09/`）。Spark 反馈后接手：路线图 v4 注明 `libmpv` 已装、B09-A 待完成 Wayland 播放/缩放命中/设备标识终签。**非 Spark seal**。

- **来源与测试件**：`auto-ui f68ca88e4`（master，含 `d056b46a7` UI-286 Spark 收口：`mpv-native` 单特性门控/sample 兼容/设备缩放字形栅格化；`46ff3192` B09-W 修复）。Rust 1.98 + Zig 0.15.1 交叉 `x86_64-unknown-linux-gnu.2.42`（`build_tests.sh`）：
  - `mpv_engine` sha256 `4674cfb5...`（103,955,536 B）、`mpv_contract` `f82acfc9...`（104,256,744 B）、`plan286_scale_media_lifecycle` `2d05eee4...`（175,300,296 B）、`plan286_scale_window` `e4634955...`（192,808,416 B）。
  - 样本 `sample8.webm` 142,073 B `2065cdbf...`（来宾 `mpv 0.41.0` 以 `av://lavfi:testsrc=duration=8` + `sine` 生成，含视频与音频轨）。
  - 来宾 libmpv：`~/.nix-profile/lib/libmpv.so.2.5.0` `6566e17e...`（client API 2.5，`ctypes` 实测）；**H3 A/B 闭包与 `/run/current-system/sw` 仍无 `libmpv`**，属用户 profile 安装（与 Spark 反馈一致）。
- **来宾 stock Aunix libmpv 测试（`verify/r07-libmpv-tests.log` SHA-256 `0bbd9bec...`，非图形，隔离环境变量，未改系统）**：
  - `mpv_engine`（`AUTO_MPV_LIB` + `AUTO_SPIKE_VIDEO`）**11/11**（2.20s，0 SKIP）：含库解析序/缺库报错不 panic/LC_NUMERIC C/真实 render context 生命周期/SW 渲染缓冲写入/色彩协商探针。
  - `mpv_contract`（同 env）**15/15**（16.82s，0 SKIP）：真实播放推进 `TimeUpdate`、seek 落点 `3.20s → 3.20s`（时长 8.01s）、暂停保持、音量/静音/倍速设定、`LoadedMetadata` 仅一次、EOF `Ended`、坏源 `MediaError`（错误码 -13）、`audio_output_is_delegated_to_mpv`：`current-ao=pipewire`、`codec=opus`、`out-params 48000Hz mono floatp`（ES1371/CT2518 sink 可见）。
  - `plan286_scale_media_lifecycle`（`env -u AUTO_MPV_LIB`，验证无库降级）**5/5**（0.63s，0 SKIP）：5 例含两档缩放逻辑坐标/命中、媒体 12 拍/暂停/切源、坏源/重开、设备分辨率 6 中文字形 2× 栅格化、`NoLibrary` 缺失引擎可处理；**带 `AUTO_MPV_LIB` 时缺库负例按设计 panic（预期，不计失败）**。
- **Wayland 真窗探针（`verify/wl-*.json`，来宾 `wayland-1` 会话，隔离 HOME）**：
  - tiny-skia（`wl-tiny-skia*.json`，各 4.0～4.2s）：`scale_factor=1.5`、`adapter_name=tiny-skia`、`adapter_backend=software`、`adapter_device_type=Cpu`、`frames_published 98–101`、`redraws=1`（`window::frames()` 订阅在本 Iced 版本仅首帧触发，属探针口径；Spark 侧同样按订阅计数）、`clicks=0`（未注入指针）、`elapsed_ms 4021–4183`、无 panic。
  - wgpu（`wl-wgpu*.json`）：`adapter_name=llvmpipe (LLVM 21.1.8, 256 bits)`、`adapter_backend=Vulkan`、`adapter_device_type=Cpu`、`scale_factor=1.5`、`frames_published 98–102`、`redraws=1`、`clicks=0`；即软件 Vulkan（lavapipe）回退，GPU 为 `vmwgfx`/`15AD:0405`（PCI 无硬件 Vulkan）。
- **设备清单（`verify/r07-devices.log` SHA-256 `7c8c8b74...`）**：GPU `/dev/dri/card0`+`renderD128`，`DRIVER=vmwgfx`，`PCI_ID=15AD:0405`（VMware SVGA II，无硬件 Vulkan，回退 llvmpipe/tiny-skia）；音频 `ES1371/ES1373 CT2518` 设备/ sink / source（`wpctl status`，alsa），`/dev/snd/controlC0,pcmC0D0p,c`；会话 `State=active LockedHint=no`（`cosmic-greeter-483.lock` 仍存在，未据此断言控制台已解锁，现场计为未验）；无残留进程。
- **B09-A 结论（r07）**：**媒体引擎与图形设备链路已取得 x86-64 实测**——同版 libmpv 2.5 装载、播放/暂停/seek/音量/EOF/坏源/pipewire 音频输出全通过；缩放/媒体生命周期（含设备分辨率中文字形栅格化、无库降级）通过；Wayland 真窗两档后端实际回落到软件渲染（tiny-skia 与 wgpu llvmpipe/lavapipe），设备标识与软件回退已实证。**未闭 / 范围**：(1) **真实指针命中**与两档缩放现场交互（UI-261 B06 场次，控制台锁屏未签）；(2) B09-A 的「Wayland 独立窗及 RQ 的设备与软件回退标识、缩放输入」中 **RQ 窗内媒体/缩放现场核验**未执行（探针为独立窗，`clicks=0`，无 RQ 媒体窗）；(3) `libmpv` 位于用户 profile 而非 H3 闭包，安装态闭包仍缺（Spark 称已装，H3/系统路径未见）；(4) `mpv_engine`/`mpv_contract` 为测试入口实测，非 AutoTerm/Video 产品 A2R 窗口端到端解码；(5) `plan286_scale_window` 的 `redraws=1` 计数口径低于 Spark 报告的 14–466，仅作窗口/缩放/回退存在证据。**B09-A 保持未通过；对应 W4 键不升级。**

### 2026-12-21 · work · r08 · 清理冗余构建缓存、正式 H4 收据、auto-man/B09-A RQ 核验与 W3b 120 键对账

材料区 `D:/autostack/plan-artifacts/plan-102/auto-os/{r08,r08-man-nix,r08-b09-rq}/`（来宾同名目录）。

- **磁盘回收（主机 `D:`）**：删除 `r03/v09-cross/{target,win-target}`、`r06-b07/{emit-fc1a-target,emit-fix-target,fix-test-target,host-tool-target,target,target-fix}`、`r07-b09/target` 共 9 处冗余 Cargo 构建缓存，**回收 `46.25 GB`（`25.51 GB → 71.76 GB`）**；全部收据、`pkgs/`、`guest-receipts/` 与 `w3b-keys-draft.csv` 完好保留。
- **`auto-man-install` stock Aunix x86-64 实测（`r08-man-nix/r08-man-nix.log` SHA-256 `e3d091e7c890379ba8d4e3e138cb7255d210915cc4968f1818841757c75d10fc`）**：主机 Rust 1.98 + Zig 0.15.1 交叉构建（20s，`BUILD_RC=0`，临时 `target/` 跑完即删），主机/来宾 SHA-256 逐字节一致（`auto_man_install` `351a680e…`、`core` `94e6eafd…`、`fake-host` `d1841950…`，均 ELF64 x86-64 `e_machine=0x3e`）。来宾只读 `nix (Nix) 2.34.9` 返回 v3 element map；**`lib` 3/3 PASS（`0.00s`）**、**`core` 19/19 PASS（`0.31s`）**。诚实保留：`nix_adapter.rs` 编译期写入 `env!("CARGO_BIN_EXE_fake-host")` Windows 路径且无 env 覆盖，未改源码强行跨跑，相关 2 键仍留 `受阻`。
- **`elf03_twin` 溯源核实**：`spark_runtime_1404.rs:61`（`platform_twin`）为 `aarch64` 专属；x86-64 显式重放对应 `mn_target_plan1385_tests::plan1385_v04_real_linked_elf_audit_and_publish_explicit`（`#[ignore]`）；`r03/v09-1040-1041-run.log` 中 `elf03_cross_target_cache_identity_and_restore_admission` 已过（11/11，主机同源重建，非 Spark seal）。
- **`B09-A` RQ 模式隔离与软件渲染核验（`r08-b09-rq/r08-b09-rq.log` SHA-256 `cf52b451cdcc484a672d8a1ba0859be67ccf6be0a94f715b670af6ac8921e393`）**：以 `AUTO_RQHOST_WELLKNOWN=os102-r08-b09-rq` 实启 H3 A 代 `rqhost`（PID `41407`，`d5a2dc02…`）+ `autonix-counter --render-mode rq`（PID `41427`）：日志确认 `adopt counter -> os102-r08-b09-rq-app-1`、`window opened (480x320)`、`first frame`；`/proc/41407/maps` 映射 `libwayland-client.so.0.25.0`，`/proc/41427/maps` **零 Wayland/EGL/Vulkan/DRI/mpv 映射**（经 3 个 Unix socket 严格隔离）；EOF 断连后 `末窗关闭——daemon 退出`，`NO_LEFTOVER`。
- **正式 H4 最小双代收据（`r08/h4-receipt.json` SHA-256 `d3c11c2efb8fe5513d9b2aa67dce133cc761aeb2462df45f2c01d80446e4ba3b`）**：汇总并复核盘上 15 份原始证据摘要（r02/r03/r04/r08）：A/B 双代各 30 路径、八格 menu/CLI 现场全过、`A → 坏B(digest mismatch rc=1保A) → A → 有效B(+2) → A(+1)`、Notes 中文存盘/inbox.db/重开/写失败保旧、负控 `4/4 + 12/12 + 8/8`、`OS102-H3-MENU-WRAPPER` 已撤回、RQ 严格隔离与零残留。**`T-05`、`T-06` 关闭（进度 `3/11`）**，H4 现可交 `OS-106`（D04）与 `PLAN-1401`（W4）。（注：仅最小 Counter+Notes 双代；`libmpv` 仍在 `~/.nix-profile`；`T-10` 独立复审待执行。）
- **W3b 120 键对账（`r08/reconcile_w3b.py`，`0.0074s`，`7/7` 反控拒绝）**：`r08/w3b-keys-r08.csv` SHA-256 `ac28440cfe8b078d2455ce71dfeb6675d71b5e5f9f68d1e774fc508c2362a8f2`，`r08/reconcile.json` 汇总：**`37 通过 / 2 已批准不适用 / 81 受阻 / 0 失败`**（较 r05 `+7 通过` 自 r04 现场实证更新、`+2 已批准不适用` 为 `OS-103` ARM64 KVM 与 `1406-A-linux` `cfg` 排除）。剩余 `81` 项按 5 桶诚实保留 `受阻`：`v09_host_rebuilt_awaiting_seal_ruling` **8**、`v09_language_bundle_delta` **17**、`auto_man_nix_adapter_pending` **2**、`c01_debut_residual` **4**（Launcher/Explorer）、`c01_post_debut_24_apps` **50**。

### 2026-12-21 · work · r09 · 应用用户裁定（Win→Aunix x86-64 交叉编译 & 非首发 24 应用延至 M8 后）、nix_adapter 8/8 与 elf03_twin 复核

材料区 `D:/autostack/plan-artifacts/plan-102/auto-os/{r09,r09-man-nix,r09-elf03}/`（来宾同名目录）。

- **用户裁定落账（2026-12-21）**：
  - **裁定 #1（Win→Aunix x86-64 交叉编译）**：批准在 Windows 交叉编译 Win 与 Aunix x86-64 产物并用于 `OS-102` / `V-09` / `W3b` 验收。**边界红线：Spark→Aunix ARM64 的交叉编译仍须在 Spark 端（`OS-105` / `S5b-K`）独立验证，不被本裁定豁免。**
  - **裁定 #2（非首发 24 款应用）**：延后至 M8 实现完成后再发，无需等待 M3/M3.5；48 条单应用 C01 键（`011-calculator`…`jade-garden` × `CLI`/`Wayland`）由 `受阻` 转为 `已批准不适用`，保留原始键供 M8 后追踪；**2 条 C01 汇总键**（`V-09清单与缺件拒绝`、`受影响真实产品及服务`）诚实保留 `受阻`。
- **`auto-man` `nix_adapter` stock Aunix x86-64 实测（`r09-man-nix/r09-nix-adapter.log` SHA-256 `3ae143b8e468567d80081561e21d0ba8d4843a5753c904b4221dccc89c9591e6`）**：在 `auto-man` `f990b4c` 为 `crates/auto-man-install/tests/nix_adapter.rs` 增加仅测试用的 `AUTO_INSTALL_TEST_FAKE_HOST` 环境变量覆盖（默认仍 `env!("CARGO_BIN_EXE_fake-host")`），Windows 回归 **`8/8 PASS`（`1.64s`）**；Zig 0.15.1 交叉构建 `fake-host`（`5272f7fb…`）与 `nix_adapter`（`75da6975…`），主机/来宾 SHA-256 逐字节一致且均为 ELF64 x86-64（`e_machine=0x3e`），来宾实跑 **`8/8 PASS`（`1.14s`）**（含 `nix_interrupted_update_requires_more_than_an_installed_package` 与 `nix_queue_is_bound_to_the_original_empty_profile`）。临时 `r09-man-nix/target/` 已即刻删除；5 棵 `.wt/fix-nix-adapter-env/` 工作树经 `wt-guard.ps1` `clean` 后完整移除。
- **`1390-A-ELF/elf03_twin` 显式重放（`r09-elf03/r09-elf03.log` SHA-256 `1e56d1d680eb3757228bf3566a3bcfd543af6251b30e1c0dd517773c135156bf`）**：确认 `git diff --stat 34a8c0e496..5731dc4894 -- crates/ Cargo.toml Cargo.lock` 为空（零 Rust/测试差异）；交叉构建 `ace-native` lib test（`9c856083…`，ELF64 x86-64），在 stock Aunix x86-64 配 `ACE_LINUX_ELF_LINKER`（binutils-wrapper-2.46 `ld`）、`r03/v09/linux-text.o` 与 `mn-linux-av-runner` 实跑 `mn_target::plan1385_tests::plan1385_v04_real_linked_elf_audit_and_publish_explicit --ignored --exact` **`1/1 PASS`（`0.13s`）**。临时 `r09-elf03/target/` 已即刻删除。
- **W3b 120 键对账（`r09/reconcile_w3b_r09.py`，`0.0043s`，`7/7` 反控拒绝）**：`r09/w3b-keys-r09.csv` SHA-256 `fac4e4eccabd845f8884cb5e4ae71188a4c739c4c1876351863c49a074e2cba7`，`r09/reconcile.json` SHA-256 `cd596c3c3cd6f618160806d46514784bccd37b6e3fe8a6cf9a4a5df2877528f1`；汇总：**`47 通过 / 50 已批准不适用 / 23 受阻 / 0 失败 / 0 待验`**（`+8` V-09 同源重建、`+2` `auto-man`、`+48` 非首发 24 应用转 `已批准不适用`）。剩余 `23` 项诚实保留 `受阻`：`v09_language_bundle_delta` **17**、`c01_debut_residual` **4**（`027-file-manager`×2、`028-launcher`×2）、`c01_aggregate_debut_pending` **2**（`V-09清单与缺件拒绝`、`受影响真实产品及服务`）。
- **已解锁控制台待办**：VMware COSMIC 桌面现已解锁（`Virtual-1 2560x1600 Scale 150%`，无锁屏文件）；本次未自动注入点击或提前弹出限时探针窗口，待用户示意后依次执行 `plan286_scale_window` 两档缩放点击、`UI-261` 实时输入/剪贴板/拖放/文件对话框与 `Launcher`/`Explorer` 业务交互。

### 2026-12-21 · work · r10 · 已解锁 COSMIC 现场实测（B09-A 两档缩放真实点击、Launcher/Explorer 实测缺陷与 UI-261 联动）

材料区 `D:/autostack/plan-artifacts/plan-102/auto-os/r10-live/`（来宾同名目录）。

- **1A · `B09-A` 150% 缩放 `wgpu/llvmpipe` 真实点击（`scale-150-wgpu.json` SHA-256 `8fc77b2940f11f738bed2c1c27a9c36945face28337b37f1bbbbdf103009ff65`）**：经 H3 A 代 `m35-session` 启动 `plan286_scale_window`（`PLAN286_HOLD_MS=30000` 自动关闭写 JSON；首次 180s 窗点 × 触发 iced 0.14 默认退出未写 JSON，重跑 30s 自动关闭取证），`adapter_name="llvmpipe (LLVM 21.1.8, 256 bits)"`、`adapter_backend="Vulkan"`、`adapter_device_type="Cpu"`、`scale_factor=1.5`、`redraws=2034`、`frames_published=736`、**`clicks=3`**、`elapsed_ms=30188`。
- **1B · `B09-A` 100% 缩放 `tiny-skia` 真实点击（`scale-100-tiny.json` SHA-256 `0264c90eff80282dd7935f4cfa73d244b187c4b7ed8873f0ba1c9e42f993e132`）**：`cosmic-randr` 临时切 `Virtual-1` 至 `Scale: 100%`（测后已恢复 **`Scale: 150%`**），`adapter_name="tiny-skia"`、`adapter_backend="software"`、`adapter_device_type="Cpu"`、`scale_factor=1`、`redraws=731`、`frames_published=1467`、**`clicks=3`**、`elapsed_ms=60189`。**至此 `B09-A` 两档缩放真实指针命中与 `redraws` 口径差异闭合**（RQ 媒体窗、`libmpv` H3 闭包供应与 Video A2R 端到端仍开放）。
- **2A · `autonix-launcher` 现场观察（`launcher.log` SHA-256 `8285c9b376a1993c4f7bb1e6044c93f80c5da4760bc61f42d457cf1ff5b3a251`）**：独立大窗启动（非透明悬浮系统级 launcher），standalone mock 注册表打不开对应软件、无 OS 图标；无 panic、无残留。对应 2 条 `028-launcher` C01 键诚实保持 `受阻`。
- **2B · `autonix-explorer` 现场观察（`explorer.log` SHA-256 `3ef82b2f15de6703b52d9a0d8baa1b29744d913e9b37de0f3001e828c544d7e9`，截图 `explorer-2b.jpg` SHA-256 `d51d1f8eeffbe6346e47bf3e424e4b7559031586c3ff7bcbc976ab97ac01699d`）**：真实列出隔离 HOME 中的 **`中文测试目录`（4.0 KB）**，但存在明显现场 UI 缺陷：① **工具栏所有 icon 均空白未显示**；② **未见侧栏切换按钮/图标**；③ 地址栏缺前导 `/`；无 panic、无残留。对应 2 条 `027-file-manager` C01 键诚实保持 `受阻`。
- **联动 `UI-261`（B06）已归档（`7/7`，`auto-ui@19329408b`）**：同轮在已解锁 COSMIC 上通过 `fcitx5` 中文 IME、双输入焦点隔离、纯 Wayland 剪贴板读写、`rfd`/portal 打开/保存/取消对话框；W3b 120 键计数不变（**`47 通过 / 50 已批准不适用 / 23 受阻 / 0 失败`**）。

### 2026-12-21 · work · r11–r13 · Explorer/Launcher 实机修复、桌面托管验证与用户裁定

材料区 `D:/autostack/plan-artifacts/plan-102/auto-os/{r11-explorer-fix,r12-desktop-session,r13-ui-polish}/`。

- **代码修复提交（均已合入各仓主分支，专树 `wt-guard` `clean` 并移除）**：
  - `auto-ui@779264efb`（`min-h-0` 高度保留、button 子内容、`str.sub` 半开区间，31/31 + 57/57 通过）；`auto-ui@ac3c05360`（`str.sub` 块表达式括号包裹供 `serde_json::json!`，31/31 通过）。
  - `auto-ui@2543cb151`（`sidebar_menu_button` 改 `View::row()`、`ace_node_desktop` 支持动态 `iconfile`、hosted launcher 无标题栏透明/置顶，32/32 + 3/3 通过）。
  - `auto-ui@9263a5d1f`（`package_view.rs:268/683/847` 保留 `iconfile:`/`hicon:`/`lucide:` 前缀，单测 `resolve_icon_src_preserves_iconfile_hicon_lucide_prefixes` 1/1 PASS，`Cargo.lock` 零变更）。
  - `auto-explorer@e9c4f8f`（`parent_of` 保留 POSIX 根 `/` 与侧栏切换按钮）与 `auto-explorer@851199c`（Linux 下 `此电脑` 暴露 `根目录 (/)`）。
  - `auto-os@389104b`（`host/desktop/src/ace_host.rs` 在 Linux 使用原生二进制名；Windows `os-desktop` 41/41 通过，1 条无关项仅因裸工作树缺子模块）。
- **r13 `autonix-explorer` 实机验收（`build-r13.json` SHA-256 `8ac03899a077bb4093d167ce2f3da6aebf4920a643fa4f9e66de845021b080e8`）**：`51,650,888` B，ELF64 LSB `x86-64`，SHA-256 `191beb8fd68fa9e6928618edc6e827eb93d77b814dc39b4ffac2b7acbee2eca0`（锁 `f903262c…`）。于已解锁 COSMIC `wayland-1` 以真实 `HOME=/home/visus` 实开，MCP `autoui_snapshot` 核实 `/ › home › visus` 16 个真实条目、6 个横向 `row` 快速访问项与 `根目录 (/)`；**用户实机目视确认 `"1. explorer: 正常了。"`**。负控 `r14-v09-lang/explorer-r13-neg.log`（SHA-256 `ea88fd8aa15da92e3ba3951dd6e468a5f4321fe397d0e522786a134205d3dd55`）在无 Wayland/DISPLAY 环境下 `NEG_RC=101` 拒收且 `CLEAN` 无残留（注：该日志未捕获 stderr panic 文本，仅留 `Running with Iced backend` / `NEG_RC=101` / `CLEAN`，复审 Note 3 已登记为非阻塞可观测性注记）。
- **r12/r13 `028-launcher` 宿主实测与用户架构裁定（`build-r12.json` SHA-256 `37a4047b5ac0863c63311aeec0ef20e6efe7f907a3667b1f2ca180b60a223e44`）**：经 `ui-desktop`（`AUTO_OS_SURFACE=028-launcher`、`AUTO_UI_ENGINE=ace`、`AUTO_UI_IN_DESKTOP=1`）实测：去除标题栏（`decorations: false`），**用户实点成功拉起 `012-clock` 与 `027-file-manager`**；COSMIC 金色聚焦外框源于 `host/desktop/src/main.rs:165` 的 `native_windows: !cfg!(windows)`。图标空白根因 `package_view.rs:847` 已由 `auto-ui@9263a5d1f` 修复（单测 1/1 PASS）。负控 `r14-v09-lang/launcher-r06-neg.log`（SHA-256 `de50715d007cbcc4b5b99ed13ee9570b60ca8e1e8dabce128a099d6a48c8ce8c`）在无 Wayland/DISPLAY 环境下 `NEG_RC=101` 拒收且 `CLEAN` 无残留。所有临时 Aunix `ui-desktop`/`auto-ui-tool`/`autonix-explorer` 进程与临时目录已清理（`/` `5.5G` 可用）。
- **用户裁定 #3（2026-12-21）**：**`Desktop`（`ui-desktop`）未来用于替换 COSMIC 作为 Aunix 桌面会话，不应作为应用在 COSMIC 桌面内运行。** `auto-ui@9263a5d1f` 的实机图标视觉复检留待后续集成镜像（`OS-106`/`OS-108`）执行。

### 2026-12-21 · work · r14 · V-09 `/4` + `/3` 全量语言语料实跑（stock Aunix x86-64）与 W3b 120 键收口

材料区 `D:/autostack/plan-artifacts/plan-102/auto-os/r14-v09-lang/`。依据 2026-12-21 用户裁定 #1（批准 Win→Aunix x86-64 交叉编译；**Spark→Aunix ARM64 交叉编译仍须在 `OS-105`/`S5b-K` 独立验证，不被豁免**）。

- **同源输入与工具身份**：干净 detached `auto-lang@42967c626f918d86dcd0f61de705c309a241931d`（`32913f2c1b`、`58a625210a`、`6de0a9ac6a` 均 `merge-base rc=0` 为其祖先；`6a85db0f00` 已随 PLAN-017 落地提交 `7f417b06d8` 合入）；Rust 1.98 + Zig 0.15.1 + 来宾 `GNU ld (GNU Binutils) 2.46`；目标 Python `/nix/store/sz12db08vzcrgll5va9gh6v9kgzgp97w-python3-3.14.7-env/bin/python3`（`Python 3.14.7`、`numpy 2.4.4`、`torch 2.11.0`、`libpython3.14.so`）。
  - `inventory.json` SHA-256 `973164f5055e21eb2000a1d51bbf5fc7aa14c0dad22f4187f3e4aecedc803f36`
  - `inputs.json` 文件 SHA-256 `41aff7b689515d8116a7bd9e59eec94455b80da38e65419b8dacf4439312e6ce`，`input_sha256` `2d9ad5a8a86b6545ac23efe028f5592d977470a583e4b87d12737760b83b9e4b`，**`semantic_sha256` `2f559ee118efa3b0fa407606101f5768e8179d399598987e528564fe0c185335`（与 `PLAN-1397`/`1407` 逐字一致，2,174 行）**
  - `stdlib-spec.json` SHA-256 `e66358ac70f935c669dcf12abb9b85f4df9662b24054dad55628cd49b28d6d85`（与 `PLAN-1397` 逐字一致）
- **`/4` 公共阶段与标准库（`manifest` `36055f27944213a45a307f5e338d964c22ad5dbc85fb727ae40d0e5b8e735c8a`）**：
  - `hello` **4/4 PASS**（`av`/`ac`/`a2r`/`a2c`，`0.24s`，SHA-256 `0be7607058a5…`）
  - `discover` **11/11**（`0.23s`，`9ff094dfa1de…`）
  - `tests` **11/11 PASS**（`elf00..06`/`vmem`/`1041`，`3.91s`，`43ce71a84d68…`）
  - `repl` **2/2 PASS**（`state-and-recovery`/`eof`，`0.49s`，`8af78be0d0d7…`）
  - `stdlib` **17/17 PASS, 0 FAIL**（含回环 HTTP `200 OK` / `hello`，`5.80s`，`4b3b85ddfada…`）
- **`/3` `pilot` 与准入/回退负控**：`manifest` `9588b4f09ce08e4862172d8f7e88f3cb4864d0dbbd5e797a9d8e0b5cc8d34036`，`neg-controls.log`（SHA-256 `378beb080152541dd641c7f89888854f1751faa149cbb716d7038938bbd3f64c`）：错外部 manifest 摘要 **`NEG_A_RC=2`** 拒收；篡改副本 `pilot-bad/av-worker` **`NEG_B_RC=2`** 拒收后显式回退正本 `pilot` **`POS_RC=0`**，**`6/6 PASS`**（`88a01bc14868…`，`0.47s`）。
- **`/3` 全量 12 批 `lang-01..lang-12` 实跑与离线对账（`corpus-audit.json` SHA-256 `308a7d6b40720d1ed8a5310287fdbe702b1d86bd2c035845a3fcaa9c5095ddb6`）**：
  - `total_expected=2174`，`total_observed=2174`，**`PASS=2059` / `SKIP=115` / `FAIL=0` / `missing=0` / `extra=0` / `skip_mismatches=0`**；分后端 `av:PASS 753`、`a2r:PASS 670`、`ac-direct:PASS 636`、`ac-direct:SKIP 115`。
  - **诚实保留首败与重放**：`lang-12` `r1`（`manifest` `ff4febf7…`，`result` `389e52c1…`）为 `PLAN-1397` 已知的 `py.float-args.1129.torch-lr-computed` 冷 `torch` 导入墙钟预算超限（`av.resource.execution-wall`，`2216.06ms`，`121/122 PASS`）；原件保留于 `receipts/lang-12/out-language-r1/`，因 `r1` tarball 跑后即删，重放 `r2` 重建新包故 `manifest_sha256` 变为 `723bd165…`（复审结构比对证实 **53/54** `manifest.files` 哈希及全部 **191** 个 `(case, backend, source_sha256, oracle_sha256)` 元组完全一致，仅 `language-plan.json` 与制备计时字段不同），`result` `776eef52…` **`122/122 PASS, 69 SKIP, 0 FAIL`**。
  - 各批摘要：`lang-01` (`e871ec7e…`, `227/1/0`), `lang-02` (`01f8688b…`, `207/0/0`), `lang-03` (`585bfbbf…`, `189/0/0`), `lang-04` (`fd10a82e…`, `204/0/0`), `lang-05` (`108e3b21…`, `167/4/0`), `lang-06` (`e14dac35…`, `237/14/0`), `lang-07` (`fc83f47e…`, `176/2/0`), `lang-08` (`7904d1e7…`, `119/1/0`), `lang-09` (`4f212805…`, `172/23/0`), `lang-10` (`a26cb14d…`, `120/0/0`), `lang-11` (`c74001bc…`, `119/1/0`), `lang-12` (`723bd165…`, `122/69/0`)。
  - 临时 `D:/autostack/.wt/os102-v09-lang/auto-lang` 删除 `target/` 后经 `wt-guard.ps1` `clean` 移除（主机 `D:` 可用恢复至 **`207.62 GB`**，来宾 `/` 稳定 **`5.5 GB`**）。
- **W3b 120 键终态对账（`r14/reconcile_w3b_r14.py`，`0.0033s`，`7/7` 反控拒绝）**：`w3b-keys-r14.csv` SHA-256 `4353a155be5905e858edaef5cc7bce156c734622a0ea19dffd39a61059c72446`，汇总：**`70 通过 / 50 已批准不适用 / 0 受阻 / 0 失败 / 0 待验`**（`+17` 语言包增量、`+4` Explorer/Launcher、`+2` C01 汇总）。
- **诚实保留的残余与边界**：
  1. `OS102-B09A-MEDIA-RQ-RESIDUAL`（open）：`libmpv` 仍在用户 `~/.nix-profile`（非 H3 闭包），`030-video-player` A2R 端到端依裁定 #2 延至 M8 后。
  2. `028-launcher`：`auto-ui@9263a5d1f` 图标前缀修复已过单测 `1/1`，实机图标视觉复检留待 `OS-106`/`OS-108` 集成镜像（`ui-desktop` 按裁定 #3 替换 COSMIC）。
  3. **Spark→Aunix ARM64 交叉编译（`OS-105`/`S5b-K`）**：不被本案 Win→Aunix x86-64 批准豁免，须在 Spark 端独立完成。
- **下一步**：`status: execution_done`（`9/11`），进入 `T-10` 独立复审。

### 2026-12-21 · review · T-10 独立复审（`AC-05`）

- **复审子代理**：`520d19b8-eaaa-4e35-82a4-089a03897146`（只读独立复算），结论 **`PASS WITH NOTES`**（零阻塞缺陷，5 项非阻塞文档/债务/清理注记均已在归档前逐项闭合）：
  - 复算 `r08/h4-receipt.json` `d3c11c2efb8fe5513d9b2aa67dce133cc761aeb2462df45f2c01d80446e4ba3b`（15/15 内部文件哈希一致）；`corpus-audit.json` `308a7d6b40720d1ed8a5310287fdbe702b1d86bd2c035845a3fcaa9c5095ddb6`（12 批实算 2174/2059/115/0/0/0）；`w3b-keys-r14.csv` `4353a155be5905e858edaef5cc7bce156c734622a0ea19dffd39a61059c72446`（120 唯一键、`70 通过 / 50 已批准不适用 / 0 受阻 / 0 失败 / 0 待验`、7/7 反控拒绝）；确认 `git patch-id` 证明 `6a85db0f00` 与 `7f417b06d8` 同一补丁（`af4b2966fc4fb34a3a04c3dfba1a734d174b91a1`）；确认 `Spark→Aunix ARM64` 未被豁免。
  - **Note 1–5 闭合**：(1) 上节已补明 `lang-12` `r2` 重建导致 `manifest` 变化但 53/54 载荷与 191 元组完全一致；(2) `DEBTS.md` 中 `B07A-S5BA-LAUNCHER-EXPLORER` 已按 r11–r13 更新收窄至 `OS-106`/`OS-108` 图标视觉复检；(3) 上节已注记 `explorer-r13-neg.log` 未捕获 stderr 文本；(4) `D:/autostack/.wt/os-102/` 7 棵专树（核过 `auto-ui-fc1a` 仅 10 行脏 `Cargo.lock`）已在 `T-11` 全数 `wt-guard: clean` 移除；(5) 元数据随 `T-11` 置 `status: archived`、`current_step: 11`。

### 2026-12-21 · merge · T-11 交接、归档与清理（`AC-06`）

- **交接 `PLAN-1401` `delta18`（删除前已完成迁移校验）**：`h4-receipt.json`（`d3c11c2e…`）、`w3b-keys-r14.csv`（`4353a155…`）、`reconcile.json`（`bc580ae9…`）、`corpus-audit.json`（`308a7d6b…`）已迁入 `D:/autostack/plan-artifacts/plan-1401/auto-lang/r01/delta18/`，`ingest18.py`（7/7 反控拒绝）产出 `actual.csv` `8b57c2f5467ce88496e95322c997f2cbb2f4e9e86523d97846427c6842a9b936`（274 键：**`206 通过 / 53 已批准不适用 / 0 失败 / 15 待验 / 0 受阻`**）。
- **清理回执**：
  - 7 棵遗留工作树 `D:/autostack/.wt/os-102/{auto-down,auto-lang,auto-os,auto-ui,auto-ui-fc1a,auto-ui-fix,auto-web}` 全数通过 `wt-guard.ps1`（`clean`，`auto-ui-fc1a` 确认仅 `Cargo.lock` +10 行脏改动），已移除并删空组目录；已合入本地分支 `plan-102-dev`（`5b82222`）与 `fix/os102-atnum-outer-cast`（`f68ca88e4`）已删除。
  - Windows `D:/autostack/plan-artifacts/plan-102/auto-os`（**`18,144` 文件 / `2,627,402,326 B` ≈ `2.63 GB`**，父目录空后一并删除）与 Aunix 来宾 `~/plan-artifacts/plan-102`（**`765` 文件 / `2,722,537,563 B` ≈ `2.72 GB`**）已删除；`D:/autostack/plan-artifacts/.retention/policy.json` 仅更新 `auto-os/plan-102` 为 `deleted`（保留历史 `auto-ui/plan-102` 不动）。
  - 清理后磁盘：Windows `D:` 可用 **`211.16 GB`**，Aunix `/` 可用 **`8.0 GB`（86% 已用）**。
- **终态**：`status: archived`（`11/11`），移入 `docs/plans/archive/102-m35-aunix-wayland-acceptance.md`。无未批准延后；后续 `OS-105`/`S5b-K`（Spark→Aunix ARM64）、`OS102-B09A-MEDIA-RQ-RESIDUAL` 与 `auto-ui@9263a5d1f` 图标视觉复检分别在各自责任计划追踪。

## 10. 待澄清事项

来宾会话不可用交环境负责人安排，真实包或恢复条件缺失交来源负责人补齐。继续其他独立检查。阻塞项保留待验，不以超时、SSH 正常或其他平台通过替代。
