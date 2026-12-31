# Design 17 · AACE 桌面与 AutoUI 真实应用齐平架构（RACE 退役前置）

2026-12-31 · 状态：r1 定案（双轨并存推进中）· [交付路线](../roadmaps/autoos-aace-desktop-parity.md) · [M8.5 跨端交接](strategy/aace-m85-delivery.md) · [语言仓 M8.5 路线](../../../auto-lang/docs/design/strategy/v06-m85-delivery-roadmap.md) · [UI 仓接入设计](../../../auto-ui/docs/design/autoui/m3-linux-runtime-and-delivery.md#aace-desktop-parity)

---

## 1. 背景与目标

`v0.6-M8.5`（`auto-lang@8fa5460e5f`）已完成四站双轨签收（Spark ARM64 + Aunix ARM64 KVM + Windows x64 + VMware Aunix x64），并完成 `PLAN-1524` 沙箱退役预演；`auto-ui` 已交付 `UI-294`（LSP 长驻会话）、`UI-295`（AGE 进程内 ABC）、`UI-296`（单组件 `widget Calendar` 受检编译发布）与 `UI-298`（`age_renderqueue` 相机双轨样例）。

按 **2026-12-29 用户裁定**（见 [M8.5 路线图 r2](../../../auto-lang/docs/design/strategy/v06-m85-delivery-roadmap.md#station-e)），`M8.5` 保留 **RACE（Rust ACE）为产品默认与双轨并行**，原因是当时验证的 6 款代表应用仅为抽取的纯 Auto 状态机微模型，尚未覆盖真实 `auto-os` 桌面壳面、`auto-ui` 示例集、`auto-edit` 与首发应用全量源码。

本文档确立 **AACE 接管真实 AutoOS 桌面与 AutoUI 应用** 的长期架构、双轨接口契约、车道优先级与 RACE 物理退役门禁，确保后续各仓按同一口径推进并最终平稳退役 RACE。

---

## 2. 已交付基线 vs 提案边界

| 能力面 | 当前已交付（Delivered · `v0.6-M8.5`） | 本文提案（Proposed · Wave 1–4） |
|---|---|---|
| **桌面外壳 (`shell-pack`)** | 由 RACE 前端 + `RustGenerator` 预编译 `shell.at`/`desktop.at` 等 5 壳面至 `crates/shell-pack/src/lib.rs`；`ui-desktop` 加载。 | 保持 `shell-pack` 视觉与协议完全不变，引入 AACE（`AA2R`）编译通道生成同构 `shell-pack` 并通过逐项交互/几何对拍。 |
| **桌面应用车道 (`ui-desktop`)** | [ace_host.rs](../../host/desktop/src/ace_host.rs#L54) 仅接收 `--ace-engine <ace\|a2r\|ac>`，全部走 RACE（`auto-ui-tool --internal-vm-exec-ace`）。 | 引入正交实现开关 `--ace-impl <rust\|auto>`，在保留默认 `rust`（RACE）零改动的前提下，为 `ace`（AAV）、`a2r`（AA2R）、`ac`（AAC）开放显式 AACE 双轨。 |
| **UI 编译器与会话 (`auto-ui`)** | 仅支持 `M6_AACE_UI=1` 显式 opt-in 的无头 `widget Calendar`（`UI-296`）与 `age_renderqueue` 相机样例（`UI-298`）。 | 补齐真实 `widget` 全语法、多模块包、后端服务拓扑与真窗 `ui980`/RenderQueue 投影，支撑 `002-counter`、`auto-calc`、`auto-clock`、`auto-os-config`、`auto-notes`、`auto-edit` 与全量首发应用。 |
| **语言与标准库 (`auto-lang`)** | M8.5 核心语义、自举固定点与微模型已验；M9 泛型/借用（`PLAN-1533..1539`）与 `AA2C` 语言/预算齐平（`PLAN-1546`）正在推进。 | 通过 Wave 1 真实样本审计产出确定性缺口台账，由 `auto-lang` 逐项闭环真实桌面应用所需的语法、stdlib 与 `AAV`/`AA2R`/`AAC` 后端缺口。 |
| **默认实现与 RACE 退役** | `AceImplChoice::Rust` 为默认；5 份盘上手写语法源码与 RACE crate 原样保留。 | Wave 1–3 全期保持 RACE 默认与双轨隔离；仅在 Wave 4 齐平门禁全部实证通过后，复用 `PLAN-1524` 剧本切换默认并物理退役 RACE。 |

---

## 3. 核心架构决策（2026-12-31 确认）

### D-01 · 正交双参数 CLI 与环境契约（与语言仓一致）
- **实现选择（Implementation）**：新增显式参数 `--ace-impl <rust|auto>`（环境变量 `AUTO_OS_ACE_IMPL` / `AUTO_UI_IMPL`，CLI 优先于 env；缺省 `rust`，即 RACE）。
- **执行车道（Engine Lane）**：保留既有 `--ace-engine <ace|a2r|ac>`（环境变量 `AUTO_OS_ACE_ENGINE` / `AUTO_UI_ENGINE`，缺省 `ace`）。
- **正交矩阵**：
  - `--ace-impl=rust --ace-engine=ace` → RACE AV（当前默认）
  - `--ace-impl=rust --ace-engine=a2r` → RACE A2R
  - `--ace-impl=rust --ace-engine=ac` → RACE AC
  - `--ace-impl=auto --ace-engine=ace` → **AACE AAV**
  - `--ace-impl=auto --ace-engine=a2r` → **AACE AA2R**
  - `--ace-impl=auto --ace-engine=ac` → **AACE AAC**
- **演进收益**：与 `auto-lang` 既有 `--ace-impl=rust|auto` 口径完全统一；未来 RACE 退役后只需把默认切为 `auto` 并退役 `--ace-impl`，产品面自然回归纯粹的 `ace`/`a2r`/`ac` 命名，不留 `aav`/`aa2r`/`aac` 历史包袱。
- **拒绝语义（Fail-Closed）**：未知 `--ace-impl` 值、或 `--ace-impl=auto` 下缺失/篡改 AACE SDK（`AUTO_AACE_SDK_ROOT` / `ace-candidate.json` 身份清单）、或目标车道尚不支持当前应用特性时，**必须在建窗/派发前具名报错退出，严禁静默回落到 RACE**。

### D-02 · 车道推进优先级：`AAV + AA2R` 优先，`AAC` 紧随其后
1. **第一梯队：AAV（`--ace-impl=auto --ace-engine=ace`）+ AA2R（`--ace-impl=auto --ace-engine=a2r`）**
   - **AAV** 承接开发者日常热改 `.at` 并在 `ui-desktop` 内直接运行的体验，验证 AACE 前端 + 受检事件 + ABC 虚拟机 + `ui980` 实时渲染闭环。
   - **AA2R** 承接 `shell-pack`（5 个桌面壳面）和 Linux/Windows 产品级安装包的预编译交付，直接对齐现有 `linux_pkg`（`X-AutoOS-Engine=a2r`）发行路径。
2. **第二梯队：AAC（`--ace-impl=auto --ace-engine=ac`）**
   - 紧随 `auto-lang` 的 `AA2C` 路线（`PLAN-1546` 及后续）落地，通过与 AAV/AA2R 同一套 `ui980` / RenderQueue ABI 接入 `ui-desktop`，覆盖原生 C 编译态桌面应用与低功耗/嵌入式目标。

### D-03 · 统一视觉与渲染合成不变性
- 桌面外壳（四边 0px 贴边任务栏、2×5 无黑块托盘、Bento 小组件、控制中心）与应用客户区在 RACE 与 AACE 双轨下共用同一套 `ui-desktop` 宿主、同一套 `native_projector` / `ui980` RenderQueue 协议与同一主题包。
- 验收时，**同源应用在 `--ace-impl=rust` 与 `--ace-impl=auto` 下的布局、交互状态变化、通知/设置副作用与资源释放必须等价**。

### D-04 · 跨轨缓存、身份与工作区隔离
- AACE 产物、中间缓存与已发布 ABC/Rust/C 工件必须携带 `{impl: "auto", sdk_digest, frontend_digest, engine, target}` 身份键，写入独立目录（`cache/aace/<target>/<sdk_digest[..16]>/<engine>`），严禁复用或覆盖 RACE 缓存（`cache/race/<target>/race-default/<engine>`）。
- `ace-candidate.json` 扩展可选 `aace` 段（由 `ui-desktop --ace-stamp-candidate --aace-sdk-root <dir>` 写入，含 `schema`, `sdk_root`, `sdk_version`, `sdk_digest`, `frontend_digest`, `target_triple`, `tools.{aac,ace_aac_bridge,aav,aa2r,auto_parser_auto}.{rel_path,blake3,sha256}`）：`--ace-impl=rust` 忽略该段（零额外 IO/探测）；`--ace-impl=auto` 强制经 `auto_host_runtime::aace_cli::validate_sdk_manifest` 与逐工具 BLAKE3 校验，并在派发子进程时注入 `AUTO_UI_IMPL=auto`、`AUTO_AACE_SDK_ROOT` 与 `AUTO_AACE_SDK_DIGEST`。
- **执行见证字段（SD-157-01）**：`AUTO_UI_ACE_ENTRY_TRACE` 每条 JSONL 记录包含 `ace_impl`（`"rust"|"auto"|"invalid"`）、`sdk_digest`、`cache_namespace` 与 `race_invocations`（`auto` 轨恒为 `0`）。
- **四类 Fail-Closed 拒绝码（SD-157-01）**：`aace.cli/invalid-impl`、`aace.sdk/missing-candidate-section`（及 `aace.sdk/missing-root` / `validation-failed` / `digest-mismatch`）、`aace.cache/overlap`、`aace.desktop/unsupported`。

---

## 4. 真实样本分层与覆盖范围（含 SD-157-02 审计 Schema）

- **真实样本缺口审计 Schema（SD-157-02，`scripts/aace_desktop_gap_audit.py`）**：`schema_version = "aace.desktop-gap-audit/1"`，顶层包含 `generated_at_utc`、`elapsed_sec`、`race_invocations`（恒 `0`）、`sdk`（完整 `m8.aace-sdk/1` 校验指纹）、`summary_by_owner` 与 `samples[]`（每项含 `id`, `tier`, `path`, `package`, `inventory`, `source_sha256`, `stages.{check,aav,aa2r}`, `owner_repo`, `blocker_code`, `summary`）。

为彻底走出「抽取微模型」局限，全链路采用四级真实源码样本阶梯：

| 层级 | 真实样本路径（磁盘已核实） | 验证重点 |
|---|---|---|
| **L0 · 最小真实 UI 应用** | `auto-ui/examples/ui/002-counter/src/front/app.at` | 单文件 `widget`、状态变更、快捷键、主题切换、AAV/AA2R 真窗闭环 |
| **L1 · 多模块前端状态应用** | `auto-os/apps/auto-calc/src/front/app.at`（含 6 个 `*_util.at`）<br>`auto-os/apps/auto-clock/src/front/app.at` | 跨文件导入、复杂算术/时间 stdlib、多视图分支、共享窗交互 |
| **L2 · 桌面壳面与配置前后端应用** | `auto-os/shell/shell.at` + `auto-os/shell/desktop.at`（及 3 个 overlay 壳面）<br>`auto-os/apps/auto-os-config/auto/src/{front,back}/*.at` | 全量 `shell-pack` 的 AA2R 编译、四边贴边布局、前后端服务拓扑与配置落盘 |
| **L3 · 复杂首发应用与编辑器** | `auto-os/apps/auto-notes/`、`auto-os/apps/auto-todo/`、`auto-os/apps/auto-explorer/`、`auto-edit` 及 `auto-ui/examples/ui/` 示例集 | 数据库/文件/网络服务、富文本/列表/滚动、长时间运行与崩溃恢复 |

---

## 5. 跨仓职责划分

- **`auto-os`（主办仓）**：维护本设计与总路线图；负责 `host/desktop`（`ui-desktop`、`ace_host.rs`、`linux_pkg.rs`）的双轨接线、四边壳面 `shell/*.at` 与真实 `apps/*` 的双轨验证与发布切换。
- **`auto-ui`（联合实施仓）**：负责 `auto-ui-compiler`（AACE 前端驱动的完整 `widget` 编译与 `shell-pack` AA2R 生成）、`auto-ui-tools`（`run_vm.rs`、`--ace-impl=auto` 分发与审计工具）与 `auto-ui-runtime`（`ace_node_desktop.rs` 接入 AAV/AA2R/AAC 执行器与 `ui980` 桥接）。
- **`auto-lang`（上游语言与工具链仓）**：负责按 Wave 1 缺口审计清单补齐 AACE 前端语法、标准库与 `AAV`/`AA2R`/`AAC` 后端（与在途 M9 `PLAN-1533..1539`、`AA2C` `PLAN-1546` 协同，不重复立项）。
- **`auto-man`（CLI 入口仓）**：Wave 2/4 同步透传 `--ace-impl=rust|auto`，并在 Wave 4 配合切换默认。

---

## 6. RACE 物理退役门禁（Wave 4 退出条件）

满足以下全部条件并获用户批准后，方可执行 `PLAN-1524` 切换与清理剧本：
1. **壳面齐平**：AACE（AA2R）独立编译全部 5 个 `shell-pack` 壳面，`shell-pack` 单测（含四边 0px 贴边单测）与 `test_shell_pack_lib_freshness` 100% 通过。
2. **三车道齐平**：`ui-desktop --ace-impl=auto` 下 **AAV**、**AA2R**、**AAC** 三车道均跑通 L0–L3 真实样本矩阵，RACE vs AACE 差分 0 阻塞项、0 静默回落。
3. **跨平台复验**：Spark Linux ARM64（X11 + 嵌套/KVM Wayland）、Windows x64（原生桌面与 `SendInput`）与 Aunix x64（VMware COSMIC Wayland）同版复验通过。
4. **可恢复性**：冻结 RACE 源码标签、兼容种子与三路恢复演练实证通过后，再切默认并移除 RACE 主体与 5 份盘上手写语法源码。
