# AutoOS · AACE 桌面与真实应用齐平路线图（RACE 退役路径）

2026-12-31 · [架构设计 17](../design/17-aace-desktop-parity.md) · [M8.5 跨端交接](../design/strategy/aace-m85-delivery.md) · [语言仓 M8.5 路线](../../../auto-lang/docs/design/strategy/v06-m85-delivery-roadmap.md) · [UI 仓接入设计](../../../auto-ui/docs/design/autoui/m3-linux-runtime-and-delivery.md#aace-desktop-parity)

> **总体目标**：在 `v0.6-M8.5`（`auto-lang@8fa5460e5f`）四站双轨签收基线上，按四波有序补齐 **AACE 在真实 AutoOS 桌面、AutoUI 编译器与真实首发应用源码上的全能力齐平**，以正交双参数 `--ace-impl=rust|auto` × `--ace-engine=ace|a2r|ac` 并行演进，优先打通 **AAV + AA2R**，紧随补齐 **AAC**，最终达成 RACE 平稳退役条件。

---

## 1. 总览与执行顺序

| 波次编号 | 交付主题 | 主办仓 / 参与仓 | 正式计划 | 前置依赖 | 并行资格 | 当前状态 |
|---|---|---|---|---|---|---|
| **AACE-D1（Wave 1）** | 真实桌面样本缺口审计 + 正交双轨 CLI 契约 + L0（`002-counter`）AAV/AA2R 最小闭环 | `auto-os` 主办<br>`auto-ui` 联合<br>`auto-lang` 只读 SDK | [PLAN-157](../plans/157-aace-desktop-wave1-real-app-gap-audit-and-mvp.md)（阶段 1 复审 [plan-157-phase1.md](../reviews/plan-157-phase1.md)） | `auto-lang@v0.6-M8.5`、`UI-296`、`UI-298` | 阶段 1（`T-01`–`T-03`）已落地；阶段 2（`T-04`/`T-05`）待 `AACE-L1`/`AACE-U1` 解阻 | `executing`（阶段 1 已合入主线） |
| **AACE-D2（Wave 2）** | 语言/UI 缺口清零 + AACE（AA2R）编译全量 `shell-pack` + L1/L2（`auto-calc`、`auto-clock`、`auto-os-config`）AAV & AA2R 真窗双轨对齐 | `auto-ui` + `auto-os`<br>`auto-lang` 承接审计出的语言/stdlib 缺口 | 候选（待 `PLAN-157` 审计台账冻结后按仓拆号） | `PLAN-157` | `auto-lang` 缺口修复与 `auto-ui` 编译器适配按接口冻结后可并行 | `candidate` |
| **AACE-D3（Wave 3）** | L3 复杂首发应用（`auto-notes`、`auto-todo`、`auto-explorer`、`auto-edit`）+ `auto-ui` 示例集全覆盖 + **AAC 桌面车道**接入对齐 | `auto-os` + `auto-ui` + `auto-lang` | 候选（待 AACE-D2 与 `auto-lang` `AA2C` 路线推进后立项） | AACE-D2、`auto-lang/PLAN-1546` | AAC 桌面接线与 L3 应用迁移可按应用域并行 | `candidate` |
| **AACE-D4（Wave 4）** | 跨平台同版复验（Spark ARM64 + Windows x64 + Aunix x64）+ 切默认（`rust → auto`）+ RACE 与 5 份手写语法物理退役 | 全栈联合（`auto-lang` / `auto-man` / `auto-ui` / `auto-os`） | 候选（归 v0.6 终局里程碑，复用 `PLAN-1524` 剧本） | AACE-D3、M9+ 稳定 | 串行签收（不可跳过跨端验证） | `candidate` |

---

## 2. 各波次里程碑退出条件

### AACE-D1（Wave 1 · `PLAN-157`）
- **真实缺口台账冻结**：自动化审计脚本在隔离环境以真实 `v0.6-M8.5` AACE 工具链（零 RACE 回落）扫描 L0–L2 四组真实源码（`002-counter`、`auto-calc`、`auto-clock`、`auto-os-config`、`shell.at`/`desktop.at`），输出机器可读的结构化缺口台账（按 `auto-lang` 前端/stdlib、`auto-ui` 编译器/运行时、`auto-os` 源码规范归属分类）。
- **正交双轨契约落地**：`ui-desktop`（`ace_host.rs`）与 `auto-ui-tool`（`run_vm.rs`）支持 `--ace-impl=rust|auto` × `--ace-engine=ace|a2r|ac`（及对应环境变量），默认 `rust` 逐字节无回归，`auto` 缺 SDK 或篡改身份 100% fail-closed 拒绝。
- **首个真实桌面应用闭环**：在 Spark Linux ARM64 实测 `ui-desktop --shared-windows --ace-impl=auto --ace-engine=ace`（AAV）与 `--ace-engine=a2r`（AA2R）成功启动真实 `002-counter` 共享窗口，完成真实鼠标点击 → 状态变更 → 客户区像素更新，并附 `race_invocations = 0` 执行见证。

### AACE-D2（Wave 2 · 候选）
- 清零 `PLAN-157` 台账中阻塞 `shell.at`、`desktop.at`、`auto-calc`、`auto-clock`、`auto-os-config` 的全部语法、stdlib 与 `widget` 代码生成缺口。
- `regen_shell_pack` 支持 `--ace-impl=auto`（AA2R），生成全部 5 个壳面且通过 `shell-pack` 全套 20+ 单测（含四边 0px 贴边验证）。
- `ui-desktop --ace-impl=auto` 下以 **AAV** 和 **AA2R** 跑通 `auto-calc`、`auto-clock`、`auto-os-config`（含设置落盘与四边任务栏热重载），与 RACE 同源对照 0 阻塞差异。

### AACE-D3（Wave 3 · 候选）
- 补齐 `ui-desktop --ace-impl=auto --ace-engine=ac`（**AAC** 桌面车道），对齐 `auto-lang` `AA2C` 路线（`PLAN-1546` 及其后续）。
- L3 复杂应用（`auto-notes`、`auto-todo`、`auto-explorer`、`auto-edit`）及 `auto-ui/examples/ui/` 核心示例集在 AACE 下全量通过双轨对比测试。

### AACE-D4（Wave 4 · 候选 / RACE 退役）
- Spark Linux ARM64 + Windows x64 + VMware Aunix x64 三平台同版双轨全绿，且完成冻结 RACE 标签/种子与三路恢复演练。
- 切换 `AceImplChoice::default()` 与 `ui-desktop` / `auto-man` 默认实现为 `auto`，物理删除 RACE 主体、旧桥接与 5 份盘上手写语法源码，恢复 `ACE`/`AC`/`AV`/`A2R` 统一命名。

---

## 3. 与并发路线的协同边界
- **不阻塞 `auto-lang` M9 与 `AA2C` 专项**：`PLAN-1533..1540`（M9 泛型/借用/MIR）与 `PLAN-1546`（`AA2C-06`）照常推进；Wave 1 只消费冻结只读 AACE SDK，绝不修改 `/home/zpm/autostack/auto-lang` 在途工作区。
- **不改写现有桌面体验验收计划**：[PLAN-124（UX-08）](../plans/124-desktop-ux-08-joint-acceptance.md) 的 Windows 补验仍基于当前 RACE 默认基线执行，与 AACE 桌面齐平路线相互独立、互不阻断。

---

## 4. `PLAN-157 T-01` 实测 6 类根因与上游补齐拆分（Wave 1.5 交接台账）

基于冻结离线 SDK（`m8.aace-sdk/1` `0.6.0-m8.1`, `sdk_digest=d44380cd6153ec87...`, `race_invocations=0`）对 L0–L2 共 10 个真实源码的零回落审计（`scripts/aace_desktop_gap_audit.py`），全部阻塞收敛为 6 类根因，拆分为两项上游候补计划（按各仓各自取号，避免与在途 `auto-lang` 计划号冲突）：

| 候补项 | 负责仓 | 承接根因与覆盖样本 | 退出条件（解阻对象） | 状态 |
|---|---|---|---|---|
| **AACE-L1（语言与工具链补齐）** | `auto-lang` | **根因 A**：`aac` 生成解析器支持反引号 f-string `` `...${...}...` ``（`002-counter`、`auto-calc`、`shell/desktop.at`）<br>**根因 B**：`view` 层 `for x in ...` 循环变量作用域绑定（`shell.at`、`switcher.at`、`notification_center.at`）<br>**根因 C**：无标注空列表 `var x = []` 类型推导（`dashboard.at`）<br>**根因 D**：多单元前端 `bind.duplicate` 与后端 `std.json`（`json.type_of`）注册（`auto-os-config`）<br>**根因 F**：`widget` HIR 的 `module.global.get/set` 与 `ui980` 宿主 ABI 在 `bin/aav` / `bin/aa2r`（`AA2R_HIR/1`）下沉 | 重制 `m8.aace-sdk/1`（或 `m9.aace-sdk/1`）后，`aace_desktop_gap_audit.py` 中 L0 `002-counter` 与 L2 五壳面通过 `check`，且 `widget` `ui980` AAV/AA2R 最小接口就绪（解阻 `PLAN-157` 阶段 2 `T-04`/`T-05` 与 Wave 2） | `candidate`（待在 `auto-lang` 取号立项） |
| **AACE-U1（UI 纯 Auto AAV 引擎与主题包解析）** | `auto-ui` | **已交付 [UI-299](../../../auto-ui/docs/plans/archive/299-aace-u1-pure-auto-aav-engine-and-theme-resolution.md)（[报告](../../../auto-ui/docs/reports/plan-299.md) · [复审](../../../auto-ui/docs/reviews/plan-299.md)）**：实现零 RACE 依赖的纯 Auto `AaceAavEngine`（直接驱动冻结 `m8.aace-sdk/1` 的 `aac1053-compile.exe` + `bin/aav age-dispatch`，实测 6 事件 Counter `LIVE_ALLOCS=0`, `race_invocations=0`），接入跨平台 `BridgeEngine::AaceAav`，补齐 `packages/themes/themes.at` 自动发现（根因 E）与空父目录修复 | `UI-299` 已独立终审通过并归档合入 `auto-ui/master` | ✅ 已归档（[UI-299](../../../auto-ui/docs/plans/archive/299-aace-u1-pure-auto-aav-engine-and-theme-resolution.md)） |
| **AACE-U2（零 RACE `ui980` 实时桌面投影与 Phase 1 加固）** | `auto-ui` + `auto-os` | **已交付 [UI-300](../../../auto-ui/docs/plans/archive/300-aace-u2-live-aav-desktop-projection.md)（[报告](../../../auto-ui/docs/reports/plan-300.md) · [复审](../../../auto-ui/docs/reviews/plan-300.md)） + `auto-os@693a74c`**：① `AaceAavEngine` 视图文本插值、`mount()` 原子回滚、`module.global.get` 序对齐；② `ace_node_desktop.rs` 全部 6 处 `av_call` 在 `AaceAav` 轨直连进程内 `ui980` 钩子（零 `install_ui980_lane()`、零 RACE），落地 `NodeDesktopBridge::load_aace_aav` 与 `run_vm.rs` 实时桌面窗接线，冻结 SDK 下实测开窗 → 5 次真实点击 → 实时文本刷新 → 关闭全程 `race_invocations=0`、`LIVE_ALLOCS=0`；③ `auto-os` 补齐 `rel_path` 交叉校验与裸 `--aace-sdk-root` 拒收 | `UI-300` 已独立终审归档；至此 UI/OS 侧 AAV 零 RACE 实窗通路全部就绪，原始 `002-counter/src/front/app.at` 与五壳面仅余上游 **`AACE-L1`** 解阻 | ✅ 已归档（[UI-300](../../../auto-ui/docs/plans/archive/300-aace-u2-live-aav-desktop-projection.md)） |
