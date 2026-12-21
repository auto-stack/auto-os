---
plan_id: PLAN-105
status: archived
feature_name: "M3.5 S5b · Spark 首发验证与后续应用分批对账"
author: [Codex]
created_at: 2026-12-20
updated_at: 2026-12-21
plan_revision: 2
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 6
total_steps: 6
---

# PLAN-105 · M3.5 S5b · Spark 首发验证与后续应用分批对账

## 0. 变更摘要

**Spark 主办。** 接 OS-101 的清单，核五款首发的实际版本和窗口，再按四个批次对账其余 23 款产品。结果交 UI-278、OS-102、1401 和 1420。

## 1. 目标

29 个入口、28 个产品都有责任人、承诺、版本、真实结果和未完成原因。先交能独立采用的 Spark 结果，按范围保留其他机器实测要求。

## 2. 架构方案

AutoOS 负责分母、gitlink、版本差异和汇总。产品仓负责原样工程、真实业务与修复。UI-278 和 OS-102 分别核 Windows/x86-64 与 Aunix/x86-64，交 W4 去重。Spark 本地交接不等待 W4 终签。

## 3. 技术栈

Git、Python 3、AV、A2R、X11 与独立 RQHost。Spark 使用 Linux ARM64 原生工具。开发包按实际架构、宿主及进程身份取证。

## 4. 需求分析与背景调查

[联合排期](../../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#s5b) · [状态与执行顺序](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md) · [当前合同](../../specs/release/m35-linux-product-inventory.md)。规划时 auto-os 为 `cddc39e38b`，语言仓为 `00145dec1b`，UI 为 `8d42e2d4df`，AutoOS 为 `cddc39e38b`。开工时重新核对实际采用提交、依赖锁与活动写入者。

[OS-101 历史清单](../../reports/m35-linux-product-inventory.md) 仅核过部分来源。[首发范围](../../specs/release/m3-release-app-scope.md) 的 C03～07 与 M3.5 后续应用分开。UI-285 已交离线链接，不能代替产品窗口。Notes、AutoTerm 有四格记录，Launcher、Explorer、Config 分别缺两格 A2R。

**前置和交接。** 无前置即可核源。分别接 [NOTES-010 · C03](../../../../auto-notes/docs/plans/archived/010-m3-notes-installed-recovery.md)、[EXPLORER-009 · C04](../../../../auto-explorer/docs/plans/archive/009-m3-explorer-a2r-file-flows.md)、[TERM-031 · C05](../../../../auto-term/docs/plans/archived/031-m3-terminal-installed-shell.md)、[LAUNCHER-005 · C06](../../../../auto-launcher/docs/plans/archive/005-m3-launcher-activation-and-refresh.md)、[Config-018 · C07](../../../../auto-os-config/docs/plans/archive/018-m3-settings-persistence-and-pty.md) 的 Spark 阶段结果，不等待这些计划归档或对端回执。与 OS-102 共享版本表，不在本案变更发行选品、子模块指针或用户系统。

**本案归档边界**　按用户 2026-12-21 的分工，Spark 在 Linux/ARM64 完成本案实现与实际验证。另由本案集中核 Aunix/ARM64 来宾的适用项。沿用 OS-103 的准入与安全边界，不要求发布 ARM64 正式镜像。Windows/x86-64 和 Aunix/x86-64 分别由 Win 端验收。四种结果按系统与架构分列。

本案在 §9 或正式报告中给出提交、工具与依赖锁、可复建输入、命令、逐项预期和实测、首败与剩余项。核 [分平台交接表](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 中的接收计划和键后，可独立复审、合入及归档，无需下游运行或回签。缺少本机必验证据、真实失败未处置或未通过复审仍阻断本案。下游失败阻断对应验收和签收，具名回交修复并按同版重测。

- **S5b-W** → [UI-278 · W3a](../../../../auto-ui/docs/plans/archive/278-m35-windows-ui-desktop-acceptance.md)。按 OS-105 的 29 入口、28 产品及采用差异，逐批核 Windows 适用入口、交互、错误与恢复。两条 Jade 分列。
- **S5b-A** → [OS-102 · W3b](../102-m35-aunix-wayland-acceptance.md)。按同一清单验证 Aunix x86-64 应用、包、菜单、服务、交互、失败与恢复。首发五款与后续 23 款分批，逐项说明平台适用性。
- **S5b-K** → 本案集中验收。Spark 统一在 KVM/QEMU 的 Aunix ARM64 来宾对照 OS-103，核镜像、内核、包架构、Wayland、真实窗口与服务、退出和恢复。按实际支持范围分批复用同版证据，列出 x86-64 专属入口及依据。

## 5. 详细设计

1. 比对 OS gitlink → 产品采用提交 → 本次候选。初始 Notes 78d2b4a→d58f3bc、Explorer 47d26b4→9324b65、AutoTerm a6a554b→0c649c0、Launcher 7d20c1e→326fd8b、Config 1afc719→ffb8f9b。按实际影响重验。记录服务、配置和依赖；仅比较 HEAD 名称不足以复用。
2. 五款首发逐项登记 AV 与 A2R 的独立窗和 RQ，共 20 个开发场景。先核 Notes、AutoTerm 已交八格和另三款 AV 六格的身份，再补三款 A2R 六格。窗口启动、交互、故障、恢复和退出单列，不据此预填通过数。
3. 按清单第 27、45、59、81 行分为编辑阅读 6 入口/5 产品、媒体 4、工具 8、其他 6。两条 Jade 入口分别留证，产品去重。首批可用独立样本做编辑保存和重开；媒体核帧、暂停和关闭；工具核真实数据与刷新；其余按清单逐项验进程、状态和退出，auto-scape 单列原生进程。每批由所属仓核完整承诺，新增缺陷列修复负责人、输入和重验条件。
4. 按入口、后端、窗口、主机、采用提交和场景建立唯一行。非适用须有范围依据。缺仓、设备、服务及未迁移保持未验，不能因首发通过而签其余产品。M3 选配资格由 C01 另定。

### 规范增量

SD-01 · 沿用 `docs/specs/release/m35-linux-product-inventory.md`，本案验证既有合同，无新增公共行为。AC-02、03 的结果记入报告。若需要改变接口或扩大支持范围，先交责任仓复核并修订计划。

路线状态跟随实际证据更新，开发机、安装机及未执行项分列。历史归档保持原验收范围。

## 6. 测试设计

沿用 2026-12-20 授权范围。三款 A2R 六格真窗已代测，后续 23 款行为执行和原分支推送仍待单独决定。优先复算实施分支 scripts/m35_spark_ledger.py 的原始分母，来宾结果以独立环境列登记，不能改写已有 20 格。OS-103 的 Counter 仅可作同版环境基准。

执行记录见 §9。按原配置记录主机、命令、退出码、实际分母、耗时、原始失败、重放、排除、产物摘要与回收。无样本、缺件或未触达业务保持待验。

在专树按[清单规范](../../specs/release/m35-linux-product-inventory.md)跑 `python3 -B -m unittest discover -s scripts/tests -p test_m35_linux_inventory.py`，再以 `python3 -B scripts/m35_linux_inventory.py build --root "$OS_ROOT" --out "$P/one"` 和 `verify --root "$OS_ROOT" --input "$P/one"` 核来源。按规范用 snapshot 重建第二份并执行 diff。OS_ROOT 必须指向真实组合检出。

- **V-01**　对照 `git ls-tree HEAD apps/`、apps.manifest 与实际源码。错 pin、缺入口和重复 ID 的受控副本须被识别。
- **V-02**　首发核中文保存、文件复制、真 shell、启动聚焦、配置重开及各自失败路径。每格关联调用方、程序和真实结果。
- **V-03**　后续 23 款逐项核原定能力、错误与恢复。输入、输出或包身份变化只重验影响范围。对缺行、双计和零执行做反控。
- **V-04**　按 29/28、5+23、两条 Jade 复算。在 Spark 上按 S5b-K 用 Aunix/ARM64 来宾复核适用项，记录镜像、加速方式、客体架构、包和原生窗口结果。按批发布四平台差异和复现方法。

## 7. 验收标准

- AC-01 · work · V-01 核清来源、实际入口、依赖与原失败，具备可复建输入。
- AC-02 · work · V-02 首发 20 格逐项可追溯，补测通过或有正式范围裁定。
- AC-03 · work · V-03、04 Spark 两个环境的适用项逐行可追溯，无漏计、重计和未决必验项。对端按 S5b-W/A 独立收验。
- AC-04 · review · 独立复核 Spark 实际生产与消费路径、差异、负控、SD-01 与移交的完整性。
- AC-05 · merge · 核本机冻结版本和影响集，合入后核报告、规范、交接清单、归档、材料与专树清理。

## 8. 执行步骤

获准后使用独立专树 `~/.codex/worktrees/os-105/auto-os`，分支 `codex/os-105`。主检出仅做计划簿记。材料登记到 `~/autostack/plan-artifacts/plan-105/auto-os/`，按机器和轮次隔离，原始日志不入库。禁止在树内建链接，清理前按仓规做归属与守卫检查。

- [x] T-01 · work · 核 §4 前置，重建清单和采用差异，分配产品责任。 V-01，AC-01。
- [x] T-02 · work（按用户 A1 裁定收口：五款首发产品计划均已归档；r6 已复验 `auto-term@485e7fa` core/PTY/`$SHELL`/AV，仅剩 A2R 包重封及另三款 RQ/A2R 窗内承诺场景记入下游/后续复验） · 接 T-01，核五款首发并收集三款 A2R 真窗。 V-02，AC-02。
- [x] T-03 · work（r7 复审整改后：21 入口四批次 `tests/ace_acceptance.py` 实跑——4 项完整通过、10 项子集/`skipped` 保持 `未验`、6 项真实失败具名回交责任仓、1 项离线构建阻塞；缺仓 `auto-musk`/`jade-edit` 与原生 `auto-scape` 按 A1 裁定保留范围外） · 接 T-02，逐批冻结剩余入口并验行为与负控。 V-02、03，AC-02、03。
- [x] T-04 · work（r7 复审整改后：台账已对照 `09a90ca` 复算并过校验：146 行/113 格，`已验 48 / 失败 6 / 阻塞 1 / 未验 91`；`S5b-K` 多应用来宾按 A1 裁定暂保留 `blocked` 并登记 `OS-103` 基准） · 接 T-03，以本机和 ARM64 来宾台账复算，提交分批差额给 W3a、W3b、W4、S5d。V-04，AC-03。
- [x] T-05 · review · 接全部 work，独立核 §7，记录于 `docs/reviews/plan-105.md`（Round 1 `needs_fix` → Round 2 **`pass`**，`134224b`）。AC-04。
- [x] T-06 · merge · 接 T-05，在冻结提交 `134224b` 验证并发布 `docs/reports/plan-105.md`，更新排期引用，归档并守卫清理（未推送远端）。AC-05。

## 9. 复审记录

### 修订前记录（以下旧排期按本节末尾的修订执行）

### 原执行勾稽（2026-12-20，阶段 r2，计划保持 `executing`）：

- T-01 ✅ V-01。专测 9/9（3.587 秒）；HEAD `050f4388f3` 轮 build、快照重放、verify、diff 均退出 0，29 入口、28 产品、5 首发，来源 已核入口 21、未检出 2、来源冲突 6；冻结 `5b82222d965a` 在独立检出中复算，Markdown 与入库正式报告逐字节一致；伪造通过、删行、双计、别名代签四个受控副本被拒。六个来源冲突为开发 clone 领先 OS pin，五个采用提交均为 clone HEAD 祖先，AutoTerm 另有 PTY 源码差额。新增台账校验器 `scripts/m35_spark_ledger.py` 与专测 7/7。
- T-02 部分（A2R 六格真窗已由本案补齐）。Notes、AutoTerm 八格按 NOTES-009、TERM-029 在采用提交计入。Config 的 AV 独立窗承诺场景经 `ace_acceptance` 4/4 真窗重跑记为已验；Launcher 7/7 真窗重跑覆盖搜索启动与坏入口拒绝，只差回车聚焦；Explorer 独立窗的 v01～v05 覆盖文件操作，只差 ACE 轨“打开”；两款 RQ 窗口仍只有生命周期证据；本案用工具 `ddc7d19f` 重跑了三款 AV 独立窗（均开窗并回收）、Explorer 真窗业务脚本 v01～v05（旧工具下通过、v01 三跑两过；绑定 `a084f29692` 的新工具下 5/5）与 Config `backend-only`（通过），AV-RQ 因缺 `auto` CLI 未重跑。三款 A2R 六格经用户授权由本案代做：各按采用提交构建 `spark-arm64-dev` 开发包并在解锁 X11 实跑独立窗与 RQ，六格均开窗、RQ 采纳、监听回收、无残留；承诺场景未在 A2R 窗口内执行。发现 auto-ui 回归：主线 `a084f29692` 的工具发射 Explorer 编译失败（11 错误），`fc1a162248` 的工具 0 错误，差额为 TERM-030 的 `bc918b21`、`2533efae`。绑定修订的新工具下 Config `ace_acceptance` 4/4、Launcher 7/7 通过；三款 AV 独立窗生命周期重跑因验证器登录检查报 `/usr/lib/xorg/Xorg (deleted)` 未执行。
- T-03 部分。统一探针覆盖 21 个入口：20 个启动与退出通过，`016-calendar` 失败（`source.module-missing: unknown module workitemsfp.fp_schedule_tasks_panel`，责任仓 auto-calendar）；`auto-musk`、`jade-edit` 缺源码，`auto-scape` 为原生进程专项，均未执行。各批次的承诺场景、故障与恢复无 Spark 结果。
- T-04 草稿。报告与台账 `docs/reports/plan-105-spark-ledger.json` 已落盘（146 行、113 格位：已验 42、失败 1、阻塞 0、未验 103）；对端回执未到，交接未完成。

裁定（2026-12-20，用户）：三款 A2R 六格真窗**授权本案代做**，不再等待产品分案；运行态缺陷记回产品仓，本案不改产品代码。后续 23 款行为与本地提交是否推送待用户另行决定。



- 2026-12-20 work 进度（/auto-plan:work）：`stage: work` | `plan_id: PLAN-105` | `plan_revision: 1` | `outcome: blocked（部分交付）` | 专树 `~/.codex/worktrees/os-105/auto-os`，分支 `codex/os-105`，基线 `050f4388f30` | 依赖：`auto-lang`、`auto-ui` HEAD 在执行期间持续移动，`auto-ui-tool ddc7d19fedd4` 与 `emit-aunix-a2r-app e458dfb070c6` 的源码修订未绑定 | 完成任务与验收：T-01（AC-01） | 待办门禁：T-02～T-04 的窗口实测、AC-04 复审、AC-05 合入 | `next: work`。

2026-12-20 · stage: new · r1 · outcome: pass · 仅完成规划。next: work，待执行授权。§1～8 以获准时本文件的 Git 版本为准。未开工，V-01～04 未执行。

### 2026-12-21 · stage: new · PLAN-105 · revision: 2 · outcome: pass（仅分工修订） · next: work（T-02）

用户确认两台主机、四种系统与架构组合。原实施分支计划 r1 文本 SHA-256 为 `6d7b35d5f15acb777bdad91bb145b5a32867150817c487248f3b7f5a9603e948`。本次仅修订计划，未新增验证通过项。此前排期和等待条件保留作历史，当前按 §§4、6～8 及 [分平台交接表](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 执行。

从 codex/os-105 的 9b120c0 同步计划进度，脚本与报告仍以实施分支为准。按 §8 含复审与归档共六步校正总数。T-01 已完成，T-02～04 部分完成。20 格真窗与窗口内业务分列。016-calendar 缺模块、auto-musk 与 jade-edit 缺源码、auto-scape 专项及后续 23 款行为均需按原授权边界处置。未收到对端回执不再阻断。

采用版本、工具或场景变化时，原证据仅供对照，补验受影响项。本次修订不扩大执行、发布或环境操作授权。

### 2026-12-21 · stage: work · PLAN-105 r5 · outcome: **executing（1/6，五款首发已归档入账，留 3 项显式待办）**

- **基线同步**：专树 `codex/os-105` 快进至 `auto-os@09a90ca8188110ce11389f715ca0488a2a4f85bb`；`test_m35_linux_inventory.py` **9/9 OK（`3.334s`）**、`test_m35_spark_ledger.py` **7/7 OK（`0.105s`）**；`inv-r5` build/verify/replay/diff 全退出 0（`c01_changed: false`、`changed_entries: {}`，29 入口 / 28 产品 / 5 首发）。
- **台账刷新（[plan-105-spark-ledger.json](../../reports/plan-105-spark-ledger.json) · [plan-105.md](../../reports/plan-105.md) r5）**：收编全部 5 份已归档 Spark 首发计划（`NOTES-010`、`EXPLORER-009`、`TERM-031`、`LAUNCHER-005`、`CONFIG-018`）；复算 146 行 / 113 格：**已验 44**（+2）、**失败 1**（`016-calendar`）、**未验 101**、`source_deltas: ['auto-term']`（`6d964c2..485e7fa`）；五批次均诚实保持 `partial`。`m35_spark_ledger.py check` 与 `render`（148 行）退出 0。
- **`S5b-K` 基线与适用性**：已于报告 §4.1 登记 `OS-103`（`3896073` / `auto-os-distro@1097f41c`、`KVM_RW=YES`、`llvmpipe`、`OS103-ARM64-LOADER`）与 x86-64 专属项；多应用 `S5b-K` 保持 `未验 / blocked`。
- **仅余 3 项显式阻断/授权边界**（计划诚实保持 `executing`）：① `016-calendar` 缺 `workitemsfp.fp_schedule_tasks_panel`（责任仓 `auto-calendar`）；② 后续 23 款行为执行待单独授权（含 `auto-musk`/`jade-edit` 缺检出与 `auto-scape` 专项）；③ `S5b-K` 多应用来宾打包（`experiments/aunix-arm64/guest.nix`）及交互式 VT8/greeter 登录授权。

### 2026-12-21 · stage: work · PLAN-105 r6 · outcome: **executing（1/6，r6 闭环 `auto-term@485e7fa` AV/PTY 并纠正 `016-calendar` 真实根因）**

- **`auto-term@485e7fa` Spark 复验（`libautoterm_core.so` SHA-256 `0a3a233402a1e2f1f81a8dc6ec507937b8b7e79e55a4facc1c0679a512dd4ad5`）**：
  - `cargo test --locked --offline -p autoterm-core`：`lib` 单测 **9/9 OK**（含 4 项 `shell_fallback_tests`）、`ash_integration` **8/8 OK**（注：`ctrl_event` 为 Windows 专测，Linux 上预期报错缺 `where.exe`/`cmd`）。
  - `cargo test --locked --offline -p autoterm-core --test linux_pty --test pty_lifecycle -- --test-threads=1`：**7/7（0.51s）+ 1/1（0.02s）OK**；`linux_engine.py`：**6/6 OK（0.333s）**。
  - 真实 PTY `$SHELL` 回落探测（`program=None`）：`unset`/`""`/`"   "`/`"/nonexistent/shell-485e7fa"` 全部落回 `/usr/bin/bash`（`__RES__:/bin/bash`）；显式 `SHELL=/bin/sh` 执行 `/usr/bin/dash`（`__DASH__:/bin/sh`）。
  - `app/tests/verify_term_031.py`（私有 `Xvfb :26`，`auto-man/target/debug/auto`，`auto-ui-tool ddc7d19fedd4`）：**EXIT 0（67.036s）**，`V-01/V-02/V-03` 全过（`proof.txt` `2689367b…`、`stty 35 120`、`INT_RC=130`、`exit 37`、`clean`）；`V-04` `independent` 2/2 实启、`rq` attempt 1 实启（attempt 2 复现 `plan-031.md` 已知复用已退 `rqhost` `os error 111`）。
  - 台账 `auto-term` 的 `av/independent` 与 `av/rq` 已升至 `adopted: 485e7fa364d16ece73bcb6e351853e1a90f89777`；`a2r/*` 保持 `6d964c2` 并在 `deltas` 中诚实注明仅剩 A2R 包未重封。
- **`016-calendar@51155843` 根因纠正（私有 `Xvfb :27`，`AUTO_UI_ENGINE=ace`）**：
  - 查明 `apps/auto-calendar/pac.at` 声明 `dep workitemsfp { path: "../auto-todo/src/front/components" }`。补齐 `auto-todo@6333ada05566ac695027a28d76051090da1025e6` 兄弟目录后，旧 `source.module-missing` **完全消除**，合并后端 `auto-calendar-d7eb0148-back` 构建成功（`42.36s`，59 warnings，0 errors）。
  - 暴露真实运行期失败：`VM_SESSION_FATAL: ace node desktop app lane: widget entry d___age_p_hidden_session_entry_58 did not succeed: Trap { kind: ListIndex, span: Some(SpanInfo { func: 2, start: 163, end: 196 }) }`（`rc=1`，`63.98s`，无窗口）。台账 `016-calendar` 维持 `失败`，`stages.build` 升为 `已验`，失败原因更新为真实陷阱。
- **台账一致性清理**：清除 `027-file-manager a2r/independent` 与 `028-launcher av/independent` 两条 `已验` 行上 r5 遗留的陈旧 `reason` 字符串。
- **仍余 3 项显式阻断/授权边界**（计划诚实保持 `executing`）：① `016-calendar` 运行期 `Trap { kind: ListIndex }`（责任仓 `auto-calendar` / `auto-ui` ACE）；② 后续 23 款行为执行待单独授权（含 `auto-musk`/`jade-edit` 本机缺检出、`auto-scape` 原生进程专项）；③ `S5b-K` 多应用来宾打包（`plan-artifacts/plan-103` 36 GiB 私有工具集已按归档策略清理、`auto-os-distro` 本机不在盘、`guest.nix` 要求交互式 VT8 设密）。

### 2026-12-21 · stage: work · PLAN-105 r7 · outcome: **execution_done（4/6，21 入口四批次行为实跑入账，按用户 A1 裁定移交 review）**

- **用户裁定（2026-12-21）**：① A1 授权对已检出全部后续应用（不含缺仓 `auto-musk`/`jade-edit` 与原生 `auto-scape`）逐批执行 Spark 行为验证，并将 `016-calendar` 等缺陷具名回交责任仓后按当前已验范围收口；② A2 暂不推送远端，保持本地 `main`/`codex/os-105` 干净提交。
- **工具与隔离**：私有 `Xvfb :28`，`AUTO_UI_TOOL_BIN`/`AUTO_UI_ACE_BIN=/home/zpm/autostack/auto-ui/target/debug/auto-ui-tool`（SHA-256 `ddc7d19fedd4…`），隔离 `HOME`/`XDG_*`/`XDG_RUNTIME_DIR`/`TMPDIR` 与共享 `CARGO_TARGET_DIR` 均置于 `plan-artifacts/plan-105/auto-os/r7-batches/`；**全部 21 个检出及 `auto-os`/`auto-down` 零脏改动**。
- **四批次 21 入口 `tests/ace_acceptance.py` 实跑结果（详见 [plan-105.md](../../reports/plan-105.md) §3.1）**：
  - **完整承诺通过 → `已验`（+4）**：`013-todo`（4/4，466.7s）、`029-photo-gallery`（5/5，62.5s）、`011-calculator`（15/15，20.9s）、`038-minesweeper`（9/9，10.2s）。
  - **子集通过或含 `skipped` → 诚实保持 `未验`（10）**：`014-weather`（4/5 + 1 skipped `requires live geocoding`）、`018-book-reader`（2/2，98.5s）、`023-realworld`（3/3，44.7s）、`025-sys-monitor`（4/4，23.0s）、`026-database`（4/4，44.7s）、`031-paint`（5/5，28.0s，未显式测 OS 只读写入失败）、`036-tetris`（4/4，26.1s，未测暂停恢复与重开）、`037-klondike`（4/4，9.6s，未测移牌与非法移动拒绝）、`039-syslog`（5/5，8.7s）、`017-chat`（3/3，20.5s）。
  - **真实失败 → `失败`（6，含 `016-calendar` 具名回交）**：`016-calendar`（3/4，更新标题 `'Leap Planning' != 'Leap Planning Updated'` + r6 `ListIndex` trap）、`020-music-player`（1/4，Linux `libmpv.so.2` 0 引擎创建）、`030-video-player`（4/9，Linux `libmpv.so.2` 0 引擎 / `st_duration=0.0`）、`012-clock`（1/4，旧断言 `engine=='av'` 与 `states` 口径）、`024-charts`（3/4，2 条 `ace.desktop.widget-event-stale`）、`auto-get`（3/4，`c04` 缺 `gen/front/vue/src/lib/api.ts` 且子模块 `Cargo.toml` 引用 `../auto-lang` 相对路径）。
  - **离线构建阻塞 → `阻塞`（1）**：`jade-garden`（`jade-garden-back` `--offline` 缺 crates 缓存 `serde_yaml`）。
- **台账校验（`os_revision: 09a90ca8188110ce11389f715ca0488a2a4f85bb`）**：146 行 / 113 格，**`已验 48 / 失败 6 / 阻塞 1 / 未验 91`**，`source_deltas: ['auto-term']`；`test_m35_spark_ledger.py` **7/7 OK**，`m35_spark_ledger.py check` 与 `render`（148 行）退出 0。
- **保留的外部/后续边界**：① 缺仓 `auto-musk`、`jade-edit` 与原生专项 `auto-scape`；② `S5b-K` 多应用 ARM64 KVM 来宾（待 `plan-103` 工具集重建、`auto-os-distro` 与 VT8 交互设密）；③ 上述 6 项失败与 1 项阻塞已具名回交责任仓；④ 不推送远端。
- `next: review`（T-05，AC-04）。

### 2026-12-21 · stage: review · PLAN-105 r7 Round 1 · outcome: **`needs_fix`**（`f87a4d9`）→ 已完成 `F-01`..`F-05` 整改

独立复审见 [plan-105.md](../../reviews/plan-105.md)。已全部闭环 `F-01`（`014-weather` `test_05` skipped 改 `未验`）、`F-02`（`036-tetris`/`037-klondike` 降为 `未验`）、`F-03`（补落 `r6-term/linux-pty-lifecycle.log` 与 `shell-fallback-pty.log`）、`F-04`（修复 `UI-278` 断链与 §3/§4/§6 过时陈述）及 `F-05`（更新归档链接、`031-paint` 口径统一为 `未验`、注明 r2/r5 基线与 `linux-tests.log` superseded）。待复审 Round 2。


### 2026-12-21 · stage: review · Round 2 · outcome: **`pass`** · `reviewed_commit: 134224b73a9dae564edfde037b8950de9c269b98`

独立只读代理 `ffb774e4-6226-4f5b-9252-d0b9749540f2` 确认 `F-01`..`F-05` 全部闭环、`AC-01`..`AC-04` 与 `SD-01` 全过，台账校验 `已验 48 / 失败 6 / 阻塞 1 / 未验 91`（0 断链、0 陈旧计数），详见 [plan-105.md](../../reviews/plan-105.md)。

### 2026-12-21 · stage: merge · outcome: **`archived`（6/6，未推送远端）**

- **Checkpoints**：`prepared` (`134224b`) → `landed` (ff-merge 至本地 `auto-os/main`，按用户 A2 裁定不推送) → `canonical_verified` (`SD-01` 无新增公共合同变更) → `archived` (`git mv` 至 `docs/plans/archive/105-m35-spark-apps-acceptance.md`) → `cleaned` (专树 `os-105` 零符号链接移除、分支 `codex/os-105` 清理、`plan-artifacts/plan-105/auto-os` 清理 7.0 GB 编译缓存并保留精简原始日志供 6 失败/1 阻塞责任仓复查)。
- **最终报告**：[plan-105.md](../../reports/plan-105.md) · 台账：[plan-105-spark-ledger.json](../../reports/plan-105-spark-ledger.json)。
- **遗留具名交接**：`016-calendar`、`020-music-player`、`030-video-player`、`012-clock`、`024-charts`、`auto-get`（6 失败）及 `jade-garden`（离线缺 `serde_yaml` 阻塞）、10 款子集/`skipped` 应用未覆盖子断言、缺仓 `auto-musk`/`jade-edit`、原生 `auto-scape` 及 `S5b-K` 多应用 ARM64 来宾。

## 10. 待澄清事项

未能确定支持范围的产品由产品负责人和 OS-101 清单负责人提出裁定。先交可用结果，不自动把未迁移项排除。
