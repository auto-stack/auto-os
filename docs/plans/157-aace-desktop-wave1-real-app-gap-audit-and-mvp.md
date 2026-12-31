---
roadmap_id: AACE-D1
plan_id: PLAN-157
status: executing
feature_name: aace-desktop-wave1-real-app-gap-audit-and-mvp
author: [Antigravity]
created_at: 2026-12-31
updated_at: 2026-12-31
plan_revision: 1
lead_repo: auto-os
depends_on: []
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/host-desktop, auto-ui/tools, auto-ui/runtime]
current_step: 3
total_steps: 7
---

# PLAN-157 · AACE 桌面齐平 Wave 1：真实应用缺口审计、正交双轨契约与 L0（`002-counter`）AAV/AA2R 最小闭环

> 架构依据：[Design 17 · AACE 桌面与 AutoUI 真实应用齐平架构](../design/17-aace-desktop-parity.md) · [AACE 桌面齐平路线图](../roadmaps/autoos-aace-desktop-parity.md) · [M8.5 跨端交接](../design/strategy/aace-m85-delivery.md) · [AutoUI 接入设计](../../../auto-ui/docs/design/autoui/m3-linux-runtime-and-delivery.md#aace-desktop-parity)

---

## 0. 变更摘要

- **定位**：落地路线图 `AACE-D1（Wave 1）`，为后续彻底退役 RACE 扫清三项首期阻塞：
  1. 以冻结只读 `auto-lang@v0.6-M8.5`（`8fa5460e5f`）真实 AACE 工具链扫描 L0–L2 真实源码，产出**机器可读、按仓归属的确定性缺口台账**，走出“微模型”盲区；
  2. 在 `auto-os`（`ui-desktop` / `ace_host.rs`）与 `auto-ui`（`auto-ui-tool` / `run_vm.rs` / `ace_node_desktop.rs`）建立正交双轨契约 `--ace-impl=rust|auto` × `--ace-engine=ace|a2r|ac` 与独立缓存/身份校验，保持默认 `rust`（RACE）零回归、零额外开销；
  3. 在 Spark Linux ARM64 真实桌面宿主 `ui-desktop --shared-windows` 内打通首个真实应用 **L0（`002-counter`）** 的 **AAV**（`--ace-impl=auto --ace-engine=ace`）与 **AA2R**（`--ace-impl=auto --ace-engine=a2r`）端到端闭环（点击 → 状态变更 → 客户区像素更新，`race_invocations == 0`）。
- **版本基线**：`auto-os@0f39586`（`main`）、`auto-ui@d69dae11`（`master`）、`auto-lang@8fa5460e5f`（`origin/master`，只读 `v0.6-M8.5` SDK，不写 `auto-lang`）。
- **本轮不做什么**：不修改 `/home/zpm/autostack/auto-lang`（避免与 M9 `PLAN-1533..1540` 及 `AA2C` `PLAN-1546` 写域冲突）；不切换默认实现；不修改 `shell-pack` 生成器（归 Wave 2）；不接入 `AAC` 桌面车道（归 Wave 3）；不补做 Windows 验收（归 `PLAN-124` 与 Wave 4）。

---

## 1. 背景与问题陈述

1. `v0.6-M8.5` 已完成四站双轨签收与 `PLAN-1524` 沙箱退役预演，但当时验证的 6 款代表应用均为抽取的纯 Auto 状态机微模型；`auto-ui` 虽已交付 `UI-294/295/296/298`，但桌面运行入口仍只面向无头 `widget Calendar` 与相机样例。
2. 现状 `auto-os/host/desktop/src/ace_host.rs`（`ACE_ENGINES = ["ace", "a2r", "ac"]`）和 `auto-ui/crates/auto-ui-tools/src/run_vm.rs`（`AUTO_UI_ENGINE`）仅有引擎车道维度、缺少实现维度（`rust|auto`），无法从 `ui-desktop` 显式选中 AACE，也无法把 AACE 缓存与 RACE 缓存隔离。
3. 现状 `auto-ui/crates/auto-ui-runtime/src/ui/ace_node_desktop.rs` 中 `BridgeEngine` 的 `A2r` / `Ac` 臂仅在 `#[cfg(windows)]` 启用，Spark Linux ARM64 尚未在共享桌面窗口内打通 `002-counter` 的 AACE AAV 与 AA2R 实时链路。
4. 在未对 `002-counter`、`auto-calc`、`auto-clock`、`auto-os-config`、`shell.at`/`desktop.at` 等真实源码做零回落自动化审计前，无法精确拆分 Wave 2 在 `auto-lang` / `auto-ui` / `auto-os` 三仓的工作量与接口边界。

---

## 2. 边界与约束

- **工作树隔离**：执行阶段必须使用独立工作树与制品目录，禁止污染主检出或 `.wt/live-preview`：
  - `auto-os` 专树：`~/autostack/.wt/os-157/auto-os`（分支 `plan-157-dev`）
  - `auto-ui` 伴随专树：`~/autostack/.wt/os-157/auto-ui`（分支 `os-157-dev`）
  - `auto-lang` 只读 SDK 源：`auto-lang@origin/master`（`8fa5460e5f` / `v0.6-M8.5`）独立只读检出或独立制备目录，**严禁改动** `/home/zpm/autostack/auto-lang`
  - 制品与证据目录：`~/autostack/plan-artifacts/plan-157/`（禁止 symlink）
- **默认零回归红线**：未显式传入 `--ace-impl=auto` / `AUTO_OS_ACE_IMPL=auto` / `AUTO_UI_IMPL=auto` 时，`ui-desktop` 与 `auto-ui-tool` 必须 100% 保持既有 RACE（`rust`）路径、CLI 输出与单测行为，不引入额外磁盘 IO 或外部 SDK 探测。
- **Fail-Closed 红线**：`--ace-impl=auto` 路径下严禁任何形式静默回落至 RACE；缺失/篡改 `AUTO_AACE_SDK_ROOT`、缺失/篡改 `ace-candidate.json` 的 `aace` 段、非法 `--ace-impl` 值、或目标样本/车道暂未支持时，必须具名报错并以非零退出码终止。
- **无虚假过关**：审计脚本与 L0 闭环必须真实调用 AACE 工具链与真实 `ui-desktop --shared-windows` 窗口，并在执行见证中记录 `ace_impl = "auto"`、`sdk_digest`、`race_invocations = 0`。

---

## 3. 现状证据（已核实）

| 模块 | 已核实路径与符号 | 当前状态 |
|---|---|---|
| 桌面宿主 CLI & 候选验签 | `auto-os/host/desktop/src/ace_host.rs`（`ACE_ENGINES`, `resolve_engine`, `stamp_candidate`, `AceHost::load_candidate`, `AceHost::command`）<br>`auto-os/host/desktop/src/main.rs`（`--ace-engine`, `shared_launcher_with_engine`） | 仅支持 `--ace-engine <ace\|a2r\|ac>`；向子进程仅透传 `AUTO_UI_ENGINE`；`ace-candidate.json` 仅有 `artifacts` 与 `sha256` 段 |
| UI 工具入口 | `auto-ui/crates/auto-ui-tools/src/run_vm.rs`（`run_ace_entry_file`, `execute_vm_entry`, `ace_desktop_selected`, `record_ace_entry_trace`） | 仅读 `AUTO_UI_ENGINE`，无 `AUTO_UI_IMPL` 分流；全部进入 RACE `ace_node_desktop` |
| UI 运行时桥接 | `auto-ui/crates/auto-ui-runtime/src/ui/ace_node_desktop.rs`（`BridgeEngine`, `ui980`）<br>`auto-ui/crates/auto-ui-tools/src/a2r_linux_pkg.rs`、`iced_a2r.rs` | `BridgeEngine::A2r` 当前标注 `#[cfg(windows)]`；Linux 下已有 `a2r_linux_pkg` / `ace_a2r_guest` 模块可复用或扩展 |
| AACE UI 先行组件 | `auto-ui/crates/auto-ui-tools/src/m6_component_session.rs`（`M6_AACE_UI=1`） | 已具备 `M5PS/1` + `M4CE/1` 协议校验与受检发布骨架，可作为 Wave 1 身份门禁与会话接入参考 |
| 真实样本源码 | L0: `auto-ui/examples/ui/002-counter/src/front/app.at`<br>L1: `auto-os/apps/auto-calc/src/front/{app,*_util}.at`, `auto-os/apps/auto-clock/src/front/app.at`<br>L2: `auto-os/shell/{shell,desktop,switcher,notification_center,dashboard}.at`, `auto-os/apps/auto-os-config/auto/src/{front,back}/*.at` | 均已确认存在于磁盘 |

---

## 4. 方案设计

### 4.1 真实样本自动化缺口审计（`scripts/aace_desktop_gap_audit.py`）
- 以只读方式指向冻结的 AACE SDK（`--aace-sdk-root` 或 `AUTO_AACE_SDK_ROOT`，校验工具二进制 SHA-256 与 `auto-lang` commit 指纹）。
- 逐样本运行真实 AACE 前端检查、AAV（ABC 编译/装载）、AA2R（Rust 代码生成与 `rustc` 验编）三阶段，并在每阶段显式注入禁止回落环境变量与隔离临时缓存目录。
- 将每条真实诊断归一化归类到三仓责任桶：
  - `auto-lang`（词法/语法/类型/模块解析/stdlib 缺失/AAV 或 AA2R 后端缺口）
  - `auto-ui`（`widget` 语法糖/布局原语/`ui980` 投影/事件实参/包拓扑缺口）
  - `auto-os`（历史非规范 `.at` 写法或壳面/应用清单适配）
- 输出：
  - 机器可读台账：`~/autostack/plan-artifacts/plan-157/gap-audit.json`
  - 人类可读汇总：`~/autostack/plan-artifacts/plan-157/gap-audit.md`（并随交付摘要同步进 Wave 2 输入）

### 4.2 正交双轨 CLI 与候选身份契约
- **`auto-os/host/desktop/src/{ace_host.rs, main.rs}`**：
  - 新增 `ACE_IMPLS = ["rust", "auto"]`、`DEFAULT_IMPL = "rust"`、`IMPL_ENV = "AUTO_OS_ACE_IMPL"`、`resolve_impl(cli_override: Option<&str>) -> Result<AceImpl, String>`（CLI `--ace-impl` > `AUTO_OS_ACE_IMPL` > `rust`）。
  - `AceHost` 增加 `ace_impl: AceImpl` 与可选 `aace_sdk: Option<VerifiedAaceSdk>`。
  - `stamp_candidate` 支持可选 `--aace-sdk-root <dir>`（或 `AUTO_AACE_SDK_ROOT`）在 `ace-candidate.json` 写入可选 `aace` 段（含 `sdk_root`, `sdk_digest`, `tools` blake3/sha256）；未提供时保持 `ace-candidate.json` 与既有格式完全兼容。
  - 当 `ace_impl == Rust`：完全忽略 `aace` 段，不校验 AACE SDK，透传 `AUTO_UI_IMPL=rust`（或保持缺省兼容）。
  - 当 `ace_impl == Auto`：强制要求 `ace-candidate.json` 含有效 `aace` 段且磁盘文件 blake3 逐一匹配；向 `auto-ui-tool --internal-vm-exec-ace` 显式透传 `AUTO_UI_IMPL=auto`、`AUTO_UI_ENGINE=<ace|a2r|ac>`、`AUTO_AACE_SDK_ROOT=<verified>`；任何缺失或 1B 篡改即刻返回具名错误并拒启。
- **`auto-ui/crates/auto-ui-tools/src/run_vm.rs`**：
  - 新增 `resolve_ace_impl()` 解析 `AUTO_UI_IMPL`（缺省 `rust`；未知值具名报错，拒绝进入执行）。
  - 扩展 `record_ace_entry_trace` 输出 `ace_impl`（`"rust" | "auto"`）、`sdk_digest`、`cache_namespace` 与 `race_invocations` 计数，供自动化与复审直接断言。
  - 缓存路径必须隔离在独立命名空间（如 `<cache_root>/aace/<sdk_digest>/<engine>/<target>/...`），严禁读写 RACE 缓存目录。

### 4.3 L0（`002-counter`）AAV 与 AA2R 真窗最小闭环（Spark Linux ARM64）
- **AAV 闭环（`--ace-impl=auto --ace-engine=ace`）**：
  - `auto-ui-tool` 在 `AUTO_UI_IMPL=auto` + `AUTO_UI_ENGINE=ace` 下，调用已验签 AACE SDK 对 `002-counter/src/front/app.at` 完成前端检查与受检 ABC 发布，经 AACE VM 执行初始化与事件派发（不调用任何 RACE `ace_core`/`ace_av` 前端或状态引擎），通过既有 `ui980` 协议将文本/状态更新提交至 `ui-desktop --shared-windows` 渲染并在点击事件时回传 AACE VM 重算计数。
- **AA2R 闭环（`--ace-impl=auto --ace-engine=a2r`）**：
  - `auto-ui-tool` 在 `AUTO_UI_IMPL=auto` + `AUTO_UI_ENGINE=a2r` 下，调用已验签 AACE SDK 的 AA2R 代码生成链路将 `002-counter/src/front/app.at` 生成 Rust 客体模块，在隔离的 AACE 缓存目录原子编译为 Linux ARM64 共享客体/执行单元并挂接至 `ui-desktop --shared-windows` 的 `ui980` 桥接（同时解除 Linux 上对 `BridgeEngine` A2R 客体挂接的 Windows-only 限制或通过受检 Linux 客体桥接接入）。
- **不支持样本的 Fail-Closed 边界**：在 Wave 1 内，对于审计台账标注为暂不支持（如尚未打通的 L1/L2 复杂语法或 `--ace-engine=ac`）的入口，进入 `AUTO_UI_IMPL=auto` 时必须返回带阶段与缺失能力码的具名错误（`aace.desktop/unsupported:`），绝不回退 RACE。

---

## 5. 架构影响与规范增量

### 影响组件
- `auto-os/host/desktop`（`ace_host.rs`、`main.rs` 及单测）
- `auto-os/scripts/aace_desktop_gap_audit.py`（新增审计工具）
- `auto-ui/crates/auto-ui-tools`（`run_vm.rs`、`auto_ui_tool.rs`、AACE 派发辅助模块与测试）
- `auto-ui/crates/auto-ui-runtime`（`ace_node_desktop.rs` 与 AACE AAV/AA2R 桥接适配）

### 规范增量

| 编号 | 目标文档 | 变更类型 | 规范内容 |
|---|---|---|---|
| **SD-157-01** | [17-aace-desktop-parity.md](../design/17-aace-desktop-parity.md) §3 D-01/D-04 | 细化定稿 | 冻结 `ui-desktop` 与 `auto-ui-tool` 的正交 CLI/Env 契约（`--ace-impl=rust\|auto` / `AUTO_OS_ACE_IMPL` / `AUTO_UI_IMPL`）、`ace-candidate.json` 可选 `aace` 段字段格式、`ace_entry_trace` 见证字段（`ace_impl`, `sdk_digest`, `race_invocations`）以及四类 fail-closed 拒绝码。 |
| **SD-157-02** | [17-aace-desktop-parity.md](../design/17-aace-desktop-parity.md) §4 | 新增附录 | 冻结真实样本缺口审计 JSON Schema（`schema_version`, `sdk_commit`, `sdk_digest`, `samples[]` 含 `tier/path/stages/{check,aav,aa2r}/owner_repo/blocker_code`），作为 Wave 2 跨仓拆号的唯一输入源。 |

---

## 6. 验证策略与负面控制

### 6.1 必跑自动化测试与区分断言
1. **宿主机单测（`auto-os`）**：
   - `cargo test --manifest-path host/desktop/Cargo.toml ace_host`
   - 覆盖：`resolve_impl` 优先级（CLI > env > default `rust`）、未知值拒绝、`stamp_candidate` 无 `aace` 段兼容与含 `aace` 段校验、1B 篡改 AACE 工具拒绝、缺失 `aace` 段在 `--ace-impl=auto` 下拒绝、默认 `rust` 完全忽略 `aace` 段。
2. **工具与运行时单测（`auto-ui`）**：
   - `cargo test --manifest-path crates/auto-ui-tools/Cargo.toml run_vm`
   - `cargo test --manifest-path crates/auto-ui-runtime/Cargo.toml ace_node_desktop`
   - 覆盖：`AUTO_UI_IMPL=rust|auto` 分流、非法值拒绝、AACE 缓存目录与 RACE 缓存目录零重叠、`ace_entry_trace` 在 `auto` 轨记录 `ace_impl="auto"` & `race_invocations=0`。
3. **真实样本缺口审计（`scripts/aace_desktop_gap_audit.py`）**：
   - 对 L0（`002-counter`）、L1（`auto-calc`, `auto-clock`）、L2（`shell.at`, `desktop.at`, `auto-os-config`）全部执行真实 AACE 探测。
   - **区分断言**：输出 JSON 必须包含非空 `sdk_digest`、每个样本三个阶段的真实退出码与原始诊断摘要；在故意指向损坏/缺失 SDK 路径时脚本必须非零退出（反证未空跑或误调用 RACE）。
4. **Spark Linux ARM64 真窗端到端实测（`ui-desktop --shared-windows`）**：
   - **正例 A（AAV）**：`ui-desktop --shared-windows --ace-impl=auto --ace-engine=ace` 启动 `002-counter`，真窗呈现初始计数，向加号按钮投递真实点击事件后计数递增且客户区截图像素发生确定性变化，见证文件断言 `ace_impl == "auto"`, `engine == "ace"`, `race_invocations == 0`。
   - **正例 B（AA2R）**：`ui-desktop --shared-windows --ace-impl=auto --ace-engine=a2r` 启动 `002-counter`，完成隔离缓存编译与真窗装载，点击交互结果与 RACE A2R / AACE AAV 一致，见证文件断言 `ace_impl == "auto"`, `engine == "a2r"`, `race_invocations == 0`。
   - **对照组（RACE 默认零回归）**：默认不传 `--ace-impl` 运行 `ui-desktop --shared-windows` + `002-counter` 与 `shell-pack` 全量单测（含四边 0px 贴边单测），全部通过。

### 6.2 负面控制矩阵（Fail-Closed）

| 负面控制 | 触发方式 | 期望行为 |
|---|---|---|
| NC-01 非法实现名 | `--ace-impl=foo` 或 `AUTO_OS_ACE_IMPL=legacy` | 建窗前非零退出，报错指明仅支持 `rust\|auto` |
| NC-02 缺失 AACE SDK / `aace` 段 | `--ace-impl=auto` 但清单无 `aace` 段或 SDK 目录不存在 | 具名拒绝启动，退出码非 0，不触发 RACE |
| NC-03 1B 篡改 AACE 工具 | 修改已签 `aace` 段内任一工具二进制 1 字节后运行 `--ace-impl=auto` | blake3 验签失败具名拒绝，退出码非 0 |
| NC-04 禁止静默回落 | `--ace-impl=auto --ace-engine=ac`（Wave 1 未开放）或送入含未支持特性的样本 | 返回 `aace.desktop/unsupported:` 非零退出，见证 `race_invocations == 0` |
| NC-05 缓存隔离反证 | 先跑 RACE，再跑 `--ace-impl=auto`（及反向） | 两者缓存路径无交集，清空 RACE 缓存不影响 AACE 命中，反之亦然 |

---

## 7. 验收标准（AC）

- **AC-01（缺口台账冻结）**：`gap-audit.json` 与 `gap-audit.md` 覆盖 L0–L2 全部指定真实样本，每项阻塞清晰归属 `auto-lang` / `auto-ui` / `auto-os`，且反例（坏 SDK）失败可复现。
- **AC-02（正交 CLI 与验签落地）**：`ui-desktop` 与 `auto-ui-tool` 完整支持 `--ace-impl=rust|auto` × `--ace-engine=ace|a2r|ac` 及环境变量；NC-01～NC-05 全部自动化通过。
- **AC-03（L0 AAV 真窗闭环）**：Spark Linux ARM64 上 `ui-desktop --shared-windows --ace-impl=auto --ace-engine=ace` 跑通 `002-counter` 真实启动、点击与像素变化，附 `race_invocations == 0` 见证与前后截图。
- **AC-04（L0 AA2R 真窗闭环）**：Spark Linux ARM64 上 `ui-desktop --shared-windows --ace-impl=auto --ace-engine=a2r` 跑通 `002-counter` 真实编译、启动、点击与像素变化，附 `race_invocations == 0` 见证与前后截图。
- **AC-05（默认 RACE 零回归）**：未指定 `--ace-impl` 时，`ace_host`、`run_vm`、`shell-pack`（含四边 0px 贴边）及 `002-counter` RACE 默认路径全部通过。
- **AC-06（跨仓写域干净）**：全程零改动 `/home/zpm/autostack/auto-lang` 与主检出工作区；交付变更仅在专树 `plan-157-dev`（`auto-os`）与 `os-157-dev`（`auto-ui`）中。

---

## 8. 任务清单

- [x] **T-01（真实样本缺口审计工具与首轮台账）**：在 `auto-os` 专树（`plan-157-dev@50a9ac1`）新增 `scripts/aace_desktop_gap_audit.py`，挂载只读 `m8.aace-sdk/1`（`0.6.0-m8.1`, `d44380cd6153ec87...`）完成 `--self-test`（`0.108s` PASS）与 L0–L2 共 10 个真实样本零回落扫描（`42.501s`），产出 `plan-artifacts/plan-157/gap-audit.{json,md}`（`race_invocations=0`）。
- [x] **T-02（`auto-os` 正交双轨 CLI 与 `ace-candidate.json` AACE 验签）**：在 `plan-157-dev@e14d9c9` 改造 `host/desktop/src/{ace_host.rs, main.rs}`，实现 `--ace-impl=rust|auto`（`AUTO_OS_ACE_IMPL`）、可选 `aace` 段写入与 `validate_sdk_manifest`+BLAKE3 双重强校验、`AUTO_UI_IMPL`/`AUTO_AACE_SDK_ROOT` 透传；`ace_host` 16/16 PASS（`0.05s`），4 个新增 `p157_*` 用例 `0.34s`–`0.39s`。
- [x] **T-03（`auto-ui` 双轨派发、独立缓存命名空间与执行见证）**：在伴随专树 `os-157-dev@fce65358` 改造 `crates/auto-ui-tools/src/run_vm.rs`，支持 `AUTO_UI_IMPL=rust|auto`、独立缓存 `cache/aace/<target>/<sdk_digest[..16]>/<engine>`、fail-closed 拒绝码与 `ace_entry_trace`（`ace_impl`/`sdk_digest`/`cache_namespace`/`race_invocations=0`）；4 个新增 `plan157_*` 用例 4/4 PASS（`0.00s`–`0.01s`），`run_vm` 22/23 PASS（1 项既有无关基线失败 `ace_entry_without_ace_lane_is_named_refusal`）。
- [ ] **T-04（L0 `002-counter` AAV 真窗端到端闭环）**：**阻塞于上游 `auto-lang@v0.6-M8.5` 冻结 SDK 能力缺口**（见 §9 阻塞详情：`aace.frontend/fstring-and-ui-syntax` + `aace.ui/package-module-resolution` + `aace.aav/widget-host-abi-missing`）。
- [ ] **T-05（L0 `002-counter` AA2R 真窗端到端闭环）**：**阻塞于上游 `auto-lang@v0.6-M8.5` 冻结 SDK 能力缺口**（同 T-04，外加 `aace.aa2r/widget-global-intrinsics-unsupported`：`AA2R_HIR/1` 尚未下沉 `module.global.get/set` 与 `ui980` 宿主 ABI）。
- [ ] **T-06（受影响回归全量复验与 Wave 2 交接整理）**：重跑 `ace_host`、`run_vm`、`ace_node_desktop`、`shell-pack` 及 RACE 默认真窗对照，整理 `SD-157-01/02` 规范草案与 Wave 2 按仓任务拆分输入。
- [ ] **T-07（独立复审与合入归档）**：执行 `auto-plan:review` 独立复验全部 AC 与负面控制，审过后再执行 `auto-plan:merge` 合入 `auto-os/main` 与 `auto-ui/master`、写报告并归档 `PLAN-157`。

---

## 9. 阶段交接记录

| 日期 | 阶段 | 计划版本 | 结论 | 下一步 | 说明 |
|---|---|---|---|---|---|
| 2026-12-31 | `new` | `PLAN-157 r1` | `pass` | `work`（待用户确认启动） | 基于 `auto-os@0f39586`、`auto-ui@d69dae11`、`auto-lang@8fa5460e5f`（只读 `v0.6-M8.5`）及 Design 17 r1 完成 Wave 1 可执行计划立项；`.next-id` 已推进至 `158`。 |
| 2026-12-31 | `work`（阶段 1：`T-01`–`T-03`） | `PLAN-157 r1` | `blocked`（`T-04`/`T-05` 阻塞于冻结 SDK 上游缺口；`T-01`–`T-03` 已全部绿灯提交） | 拆立上游 `auto-lang` 修补计划，或先对 `T-01`–`T-03` 分阶段复审合入 | 专树 `~/autostack/.wt/os-157/auto-os`（`plan-157-dev`：`50a9ac1`、`e14d9c9`）与 `~/autostack/.wt/os-157/auto-ui`（`os-157-dev`：`fce65358`）；只读依赖 `auto-lang@8fa5460e5f`、冻结 SDK `plan-artifacts/plan-1526/sdk-v1`（`d44380cd6153ec87...`）。`T-01` 实证实测冻结 SDK 存在 6 类根因阻塞（其中 `002-counter` 直接受阻于：① `aac` 生成解析器拒收反引号 f-string `` `Counter: ${.count}` ``；② `use themes.themes` 包模块解析未接入；③ `widget` HIR 的 `module.global.get/set` + `ui980` 宿主 ABI 尚未接入 `bin/aav` 与 `bin/aa2r`）。按 §10 原则保持 `executing` 并诚实上报阻塞，零绕过、零回落 RACE。 |
| 2026-12-31 | `review (phase)`（阶段 1：`T-01`–`T-03`） | `PLAN-157 r1` | `phase pass` | 保持 `executing`；按阶段门禁决定阶段 1 落地，或待上游 `auto-lang` 补齐冻结 SDK 缺口后继续 `T-04`–`T-07` | 独立复审冻结提交 `auto-os@1d8c7d14`（基线 `e140f88`）与 `auto-ui@5a84e46b`（基线 `2e2a62c2`），核验 AC-01/AC-02/AC-06、NC-01～NC-05、SD-157-01/02 及全部 9 项新增用例（均 `<=0.139s`）通过，确认 `run_vm` 唯一失败项为 Plan 1316 既有基线漂移。详见 [plan-157-phase1.md](../reviews/plan-157-phase1.md)。 |
| 2026-12-31 | `merge (phase 1)` | `PLAN-157 r1` | `pass`（阶段 1 已合入主线；整体保持 `executing`） | 在 `auto-lang` 立项 `AACE-L1`、在 `auto-ui` 立项 `AACE-U1`，解阻后继续 `T-04`–`T-07` | `plan-157-dev` 无冲突变基至 `origin/main@a605df0`（`range-diff` 5/5 逐字节等价，`1d8c7d14 → 9d67a28`，复审提交 `0ebd907 → 34e3970`）；变基后复跑 `aace_desktop_gap_audit.py --self-test`（`0.102s`）与 `ace_host` 16/16（`0.03s`）全绿；同步更新路线图 `§4` 6 类根因与 `AACE-L1`/`AACE-U1` 交接拆分，双仓快进推送至 `auto-os/main` 与 `auto-ui/master`（`5a84e46b`）。专树 `.wt/os-157` 保留供阶段 2 续跑。 |

### 本阶段实测记录（2026-12-31，debug/test profile）

| Test module / actual scope | Result and executed/excluded counts | Preparation/build | Discovery | Tests | Cleanup | Total wall time |
|---|---|---|---|---|---|---|
| `scripts/aace_desktop_gap_audit.py --self-test` | 3/3 PASS（missing-sdk、1B-tamper、pure-fn） | 0.00s（复用冻结 SDK） | N/A | 0.108s | included | 0.108s |
| `scripts/aace_desktop_gap_audit.py`（10 真实样本 L0–L2） | 10/10 audited，0 崩溃，`race_invocations=0` | 0.00s | N/A | 42.501s | included | 42.501s |
| `os-desktop` (`--bin ui-desktop -- ace_host`) | 16/16 PASS（104 filtered out） | 84.16s 冷编 + 12.54s 增量 | included | 0.05s | included | 0.43s（套跑） |
| `auto-ui-tools` (`--lib -- run_vm`) | 22/23 PASS（1 既有基线失败 `ace_entry_without_ace_lane_is_named_refusal`；4/4 新增 `plan157_*` PASS） | 109.88s 冷编 + ~20s 增量 | included | 0.16s | included | 0.59s（套跑） |

| New case ID | What behavior and oracle it tests | Profile | Actual elapsed seconds | Result / <=10s gate |
|---|---|---|---|---|
| `aace_desktop_gap_audit.py --self-test` | 缺 SDK 拒收、1B 篡改 `bin/aav` 拒收、纯 Auto 正例 `check+aav(i32:42)+aa2r` | python3 / frozen SDK | 0.108s | PASS (<=10s) |
| `ace_host::tests::p157_resolve_impl_precedence_and_refuses_invalid` | CLI > env > default `rust` 优先级及 NC-01 非法实现名拒收 | cargo test (debug) | 0.34s (test 0.00s) | PASS (<=10s) |
| `ace_host::tests::p157_flag_value_supports_equals_and_optional_path` | `--ace-impl=auto`、`--aace-sdk-root=...` 与可选位置值解析 | cargo test (debug) | 0.39s (test 0.00s) | PASS (<=10s) |
| `ace_host::tests::p157_auto_impl_requires_aace_section_while_rust_ignores_it` | NC-02 缺 `aace` 段在 `auto` 轨拒收、`rust` 默认零回归忽略 | cargo test (debug) | 0.34s (test 0.00s) | PASS (<=10s) |
| `ace_host::tests::p157_stamp_with_aace_sdk_verifies_and_rejects_1b_tamper` | `stamp_candidate_with_aace` 写段、加载透传、NC-03 1B 篡改 `bin/aav` 拒收且 `rust` 仍绿 | cargo test (debug) | 0.38s (test 0.02s) | PASS (<=10s) |
| `run_vm::...::plan157_resolve_desktop_ace_impl_and_cache_disjointness` | `AUTO_UI_IMPL` 解析与 NC-05 AACE/RACE 缓存严格不重叠 | cargo test (debug) | 0.00s | PASS (<=10s) |
| `run_vm::...::plan157_auto_impl_fails_closed_without_sdk_and_records_zero_race_trace` | 缺 `AUTO_AACE_SDK_ROOT` 拒收且 trace 记录 `ace_impl="auto", race_invocations=0` | cargo test (debug) | 0.01s | PASS (<=10s) |
| `run_vm::...::plan157_invalid_impl_env_fails_closed_with_zero_race_trace` | 非法 `AUTO_UI_IMPL` 拒收且 `race_invocations=0` | cargo test (debug) | 0.00s | PASS (<=10s) |
| `run_vm::...::plan157_auto_impl_ac_lane_refuses_with_isolated_cache_and_zero_race` | NC-04 `auto`×`ac` 返回 `aace.desktop/unsupported`、隔离缓存且 `race_invocations=0` | cargo test (debug) | 0.01s | PASS (<=10s) |

---

## 10. 待澄清事项

- 无阻塞架构分歧（正交 `--ace-impl` × `--ace-engine`、AAV+AA2R 优先、先立设计+路线图+Wave 1 计划均已于 2026-12-31 获用户确认）。
- 若执行 `T-01` 时发现 `002-counter` 存在 `auto-lang@v0.6-M8.5` 本身未支持的前端/后端硬阻塞，将按 `auto-plan:work` 规则及时上报并转为 `needs_replan` 或拆分最小上游修补计划，绝不绕过或退回 RACE。
