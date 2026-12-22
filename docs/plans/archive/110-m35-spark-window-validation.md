---
plan_id: PLAN-110
status: archived
feature_name: "M3.5 S5b · Spark 首发应用共用窗口验证与 AutoTerm 重封"
author: [Codex]
created_at: 2026-12-22
updated_at: 2026-12-23
plan_revision: 2
supersedes_spec_components: []
new_spec_components: [SD-01 spark-window-validation]
touched_goals: []
affects: [auto-os/release, auto-os/shell]
current_step: 6
total_steps: 6
---

# PLAN-110 · M3.5 S5b · Spark 首发应用共用窗口验证与 AutoTerm 重封

## 0. 变更摘要

为五款首发产品固定可复用的 Linux/ARM64 运行入口和回执，补齐 AutoTerm 采用版本的 A2R 双窗验证。 2026-12-22 用户仅授权规划，未授权开工。原 [OS-105](105-m35-spark-apps-acceptance.md) 保持归档，历史状态原样保存。

## 1. 目标

交付可从隔离目录复跑的工具、包、宿主与清理检查。先交可消费的运行约定，再独立完成本案复核。三款业务缺口和 KVM 来宾各走对应计划。

## 2. 架构方案

auto-os 维护一个验证入口和按场景收件的校验器。auto-man 提供 AV 客户端，auto-ui 提供 rqhost、发射与打包工具。调用产品现有驱动，不复制应用逻辑。分开记录发射、编译、装载、窗口、业务和退出，独立窗及 RQ 分开判定。

## 3. 技术栈

DGX Spark，Linux/aarch64，X11 或隔离 Xvfb，Python 3、Rust/Cargo、ELF、Unix socket、PTY。复用 `spark-arm64-dev`，不改安装包准入。

## 4. 需求分析与背景调查

- [M3.5 S5b](../../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#s5b) · [联合排期](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#spark) · [首发范围](../../specs/release/m3-release-app-scope.md) · [OS-105 报告](../../reports/plan-105.md)。
- [原始台账](../../reports/plan-105-spark-ledger.json) 绑定 auto-os `09a90ca8`。文中序号按 `rows` 从 1 起，复验按入口、后端、窗型、场景与采用版本匹配。非首发 89 行按 2026-12-22 裁定移交 [M8 完成后](../../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#after-m8)，不扩大本案范围。
- [清单合同](../../specs/release/m35-linux-product-inventory.md)、[Linux 启动](../../specs/release/linux-app-launch.md)、[Term-031](../../../../auto-term/docs/reports/plan-031.md)。基面 auto-os `3138c50` 相对旧清单更换 Explorer gitlink、Jade 路径及宿主代码。独立仓和组合 pin 分列。
- auto-man `e9602e0` 的 `crates/auto/src/main.rs` 拒绝 `auto rqhost`。`host/desktop/src/private_rqhost.rs` 旧链仍找 auto CLI。`spark-desktop-parity` 正在修改该入口及 `scripts/desktop.sh`。先核其落地版本，避免覆盖在途代码。AutoUI `f68ca88e` 修正 Explorer 的 `__at_idx` 类型转换，需在 ARM64 复验。
- Notes 已有四格业务证据。AutoTerm 第 126～129 行有记录，但 `6d964c2` 的 A2R 包未包含 `485e7fa` 的 Linux 默认 shell 回落。首发 9 条业务缺口由 [Explorer-018](../../../../auto-explorer/docs/plans/018-m35-spark-window-file-operations.md)、[Launcher-006](../../../../auto-launcher/docs/plans/006-m35-spark-launch-receipts.md)、[Config-019](../../../../auto-os-config/docs/plans/019-m35-spark-window-settings-pty.md) 各接 3 条。

## 5. 详细设计

1. 从 `apps.manifest` 及 `scripts/m35_linux_inventory.py` 重建 29 入口、28 产品的候选清单，标出五款首发与历史清单的差异。仅对这五款核可执行路径及实际加载来源。固定 CLI、`auto-ui-tool`、`emit-aunix-a2r-app`、桌面宿主、产品、锁、特性、包和目标架构。
2. 拟增 `scripts/verify_spark_windows.py` 和对应专测。T-02 先交模式名、参数、隔离目录、回执字段和可运行样例。每个应用支持 `av-independent`、`av-rq`、`a2r-independent`、`a2r-rq`。AV 使用 `auto run -r av`，RQ 客户端按驱动传 `--av-window rq`，宿主用 `auto-ui-tool rqhost --pipe`。A2R 走 emit、编译、finalize、verify、launch-dev。每次验证真实 ELF 或进程、采用会话、窗口和监听归属，避免接入现有桌面。
3. 每次运行保存入口、场景、版本、平台、模式、工具及包摘要、输入、业务观测、退出码和回收结果。窗口层结果不能填充业务列。旧台账只读，另交差异表。按版本和场景去重复用 Notes。用三款的真实项目验证共用入口及双窗可达，不等待三份业务验收完成。
4. 为 AutoTerm 选取包含 `485e7fa` 修复的采用版，确认与 `6d964c2` 的差异，重建并重封侧车与 A2R 包。两窗验默认 shell、显式目录、输入与调整大小、中断、非零退出、关闭重开，记录 PTY 进程及实际加载库。

### 规范增量

SD-01 · 拟新增 `docs/specs/release/spark-window-validation.md`。由各仓分散记录扩展为可核对身份、分层结论和回收的共用回执。保持 [既有清单](../../specs/release/m35-linux-product-inventory.md) 的入口和历史语义。关联 AC-01～03。

**路线交接**　T-02 样例交 [Explorer-018](../../../../auto-explorer/docs/plans/018-m35-spark-window-file-operations.md)、[Launcher-006](../../../../auto-launcher/docs/plans/006-m35-spark-launch-receipts.md)、[Config-019](../../../../auto-os-config/docs/plans/019-m35-spark-window-settings-pty.md)，最终工具与 Notes、Term 结果交 [OS-111](111-m35-aunix-arm64-first-apps.md)、1420。若接口或工具变化，通知消费者重核受影响项。 由排期维护者更新 S5b 分工与采用版本，产品计划不并发改联合排期。Windows/x86-64 与 Aunix/x86-64 均由 Win 集中验收，不作为本案归档条件。

## 6. 测试设计

以下均为待执行设计。`P` 为本案本轮独占目录，命令从责任仓运行，失败保留退出码与首次证据。工具、源码、依赖锁、包、实际加载件均记录完整提交或摘要。用例记录实际执行数、耗时、进程退出和资源回收，跳过、未验与通过分列。

- **V-01** 在干净候选上运行 `python3 -B scripts/m35_linux_inventory.py build --root "$ROOT" --revision "$SHA" --out "$P/inv"` 和 `python3 -B scripts/m35_linux_inventory.py verify --root "$ROOT" --input "$P/inv"`。ROOT 指向完整 AutoOS 候选，SHA 为完整提交。核五款身份，换错 gitlink 或摘要须被识别。历史台账仅对原同版 inventory 验证。
- **V-02** 拟增 `python3 -B scripts/verify_spark_windows.py --root "$P/run" --entry "$ID" --mode "$MODE"`。按 §5 五款四模式汇列实际结果，可复用可证明同版的记录。以 Notes 对照四模式，Explorer 重验发射编译及装载。强制错包、错架构、过期或错连的 RQ 端点，拒绝并保留无关监听。模拟只有首帧的回执，业务仍须未验。
- **V-03** 运行 `python3 -B "$TERM_ROOT/app/tests/verify_term_031.py" --root "$P/term" --so "$SO" --app "$APP" --auto-bin "$AUTO_BIN" --tool-bin "$AUTO_UI_TOOL_BIN" --display "$DISPLAY"`，TERM_ROOT 指向采用版独立仓，其他参数取实际路径。再通过 V-02 运行重封双窗，核实终端内可见输出、工作目录、Ctrl+C、退出码 37、重开后新会话。替换旧库或删除侧车须拒绝或明确报错，恢复后重试。
- **V-04** 运行 `python3 -B -m unittest discover -s scripts/tests -p 'test_m35_*py'` 及拟新增的 `test_verify_spark_windows.py` 专测（同一入口切换 `-p`）。篡改版本、重复场景、零执行、退出超时、遗留私有监听须判失败。只回收本轮子进程，核真实桌面和其他会话未变。

## 7. 验收标准

- AC-01 · work · V-01 清单和来源一致，工具可重建，独立产品与组合差异有解释。
- AC-02 · work · V-02、04 共用入口覆盖五款四模式的窗口层，真实会话和退出可查，负控均拒绝，业务列独立。
- AC-03 · work · V-03 AutoTerm 同版 A2R 两窗通过并可回退。Notes 同版证据或重测齐备。三款交接有可复用样例。
- AC-04 · review · 独立复审按 §6 逐项回查真实入口、失败与恢复，核对一个应拒绝的变体及原始结果。未闭必验、假通过或误用其他平台证据须退回。
- AC-05 · merge · 在冻结提交复核改动与受影响验证并集，补齐规范、报告和交接，说明差额、清理结果与保留理由，完成归档。

## 8. 执行步骤

仅获后续执行授权后，从 `auto-os/main` 建 `codex/os-110`，目录 `$HOME/.codex/worktrees/os-110/auto-os`。计划簿记留主线。 登记 `$HOME/autostack/plan-artifacts/plan-110/auto-os/<round>/`，按仓隔离。涉及其他仓先确认写入者与各仓规则。按下列编号跟踪，在 §9 记实际结果。

- [x] T-01 · work · 核 `apps.manifest`、历史台账及桌面适配分支已交付部分，冻结候选和变更清单。V-01，AC-01。
- [x] T-02 · work · 接 T-01，建立 §5 拟增脚本、专测和 Notes 示例，交接稳定参数与回执。V-02、04，AC-02。
- [x] T-03 · work · 接 T-02，接通产品驱动，重封 Term 并核 PTY 与两窗。V-02、03，AC-02、03。
- [x] T-04 · work · 接 T-03，复算五款窗口与回收结果，交工具和版本差异表。V-01～04，AC-01～03。
- [x] T-05 · review · 接 T-01～04，独立复核 AC-01～03 与 §6 全部正反例，查遗漏、告警、回收及规范影响，填写 §9 与影响字段。AC-04。
- [x] T-06 · merge · 接 T-05 通过，核冻结差额及必要复验，落实 §5，新增 `docs/reports/plan-110.md`，交接并归档至 `docs/plans/archive/`。核材料与进程归属，按仓规清理，专树先过 wt-guard。AC-05。

## 9. 复审记录

2026-12-22 · stage: new · PLAN-110 r1 · outcome: pass · 仅规划 · next: work（待执行授权）。以首次提交本案完整 r1 正文的 auto-os 主线版本 §1～8 为规划基准。所有任务和实测均未启动，无复审或签收结论。

2026-12-22 · stage: work · PLAN-110 r1 · outcome: T-01～04 完成 · next: review。执行授权为 `/goal 完成计划OS-110`。专树 `~/.codex/worktrees/os-110/auto-os`，分支 `codex/os-110`，基线 `auto-os/main` `66ba2430d4aedd3013ebf8e45fd2d4781c4ab413`；材料 `~/autostack/plan-artifacts/plan-110/auto-os/r1/`。交付 `scripts/verify_spark_windows.py`、`scripts/spark_windows/scenes.json`、`scripts/spark_window_probes.py`、专测 13 条、SD-01 `docs/specs/release/spark-window-validation.md`、[报告](../../reports/plan-110.md)与[机器可读汇总](../../reports/plan-110-spark-windows.json)。

- V-01 通过：清单 29 入口 / 28 产品 / 5 首发，verify 退出 0（build 0.27 秒、verify 0.25 秒）；相对 OS-105 仅 Explorer pin 与共享输入 `ace_host.rs`、`linux_pkg.rs` 变化；篡改与错 pin 均被拒；历史台账未改动。
- V-02 见报告 §2：20 格回执，16 通过；Notes、Explorer 的 4 格 A2R 因 `rust-ui` 发射代码无法编译而未启动（跨仓缺口，与工具版本无关或仅部分相关）。已启动的 6 个 RQ 格全部采纳宿主；运行后本案进程与私有显示均为 0。真实材料负控 5 / 5 拒绝。
- V-03 通过：`auto-term@c6aeaafaba5a` 重封，ELF `66df0977…`、侧车 `d8a187a3…`，带侧车 `verify` 退出 0；`verify_term_031.py` pass（66.9 秒）。真窗探针 13 项过 11 项，未过两项为默认标签页忽略 `AUTOTERM_CWD`（产品缺口）。
- V-04 通过：新增专测 13 条 17.174 秒（单条最长 3.208 秒）；`test_m35_*` 23 条 3.276 秒（跳过 2）。
- 正式运行前的四轮失败全部保留（`r1/run-formal-attempt*`），分别促成了脱离进程树回收、监听按属主判定、探针键入时序与回执序列化四处修正。
- 未改动产品仓、子模块指针与用户桌面；`spark-desktop-parity` 在途改动只读。
- 新增债务：OS110-RUST-UI-CODEGEN、OS110-TERM-EXPLICIT-CWD、OS110-TERM-SIDECAR-UNBOUND、OS110-AV-TOOL-OUTLIVES-CLI、OS110-AV-WGPU-DEVICE-LOST。

2026-12-23 · stage: review · PLAN-110 r1 · outcome: pass（附文本处置项，已处置）· next: merge。独立复审者未参与实施，被审提交 `132817f`，记录见 [docs/reviews/plan-110-review.md](../../reviews/plan-110-review.md)。AC-01～03 由原始证据独立复算成立：清单 verify 退出 0、负控被拒、历史台账未改动；`check` 对 20 份回执重算全部合规，16 过 4 败；AutoTerm 包身份、`verify_term_031` pass、探针 11 / 13、侧车三变体与重开新会话有据；专测 13 条 17.608 秒、`test_m35_*` 23 条 3.043 秒；本案进程、显示与 `/tmp` 零残留。复审未重跑 20 格正式运行与负控（按约束不启动窗口），以回执、日志与代码裁定。发现 F-1～F-8 均为记录准确性问题，已在报告与债务中处置：正式运行时长改为约 7.5 分钟；泄漏进程数改为 36；`OS110-AV-WGPU-DEVICE-LOST` 改为“试跑阶段见过、原始输出未留存”；Explorer 差额改为 3 个仅文档提交；采纳与 OS-105 对照的表述加限定；a084 错误数注为现场所见；`check` 不复核可执行文件位置一事写入报告。无实现改动。

2026-12-23 · stage: merge · PLAN-110 r2 · outcome: `cleaned`（6/6，未推送远端）· next: 无。

- **Checkpoints**：`prepared`（复审 `pass` 绑定 `132817f`，其后仅文档提交）→ `landed`（变基到 `origin/main` `0ca87a5`，实现与被审内容逐字节一致；两套专测在变基后 HEAD 重跑：13 条 17.083 秒、23 条 3.197 秒跳过 2；ff 到本地 `auto-os/main`，沿 OS-105 先例不推送）→ `canonical_verified`（SD-01 `docs/specs/release/spark-window-validation.md` 随实现新增，无既有规范改动；`.autoos/specs.json` 未动）→ `archived`（`git mv` 至 `docs/plans/archive/`，仓内引用已改）。
- **冻结差额**　基线 `66ba2430` 之后主线前移两个提交（PLAN-013：`apps/auto-explorer` 的 gitlink 由 `c99c24677e0` 改为 `4ba66f4c827f`，另加债务记录），与本案改动不重叠。本案回执与 V-01 清单仍绑定 `66ba2430` 与 Explorer `c99c24677e0`；新 pin 下的 Explorer 窗口层未验，归 Explorer-018 重验。
- **未在本仓更新的引用**　auto-lang 路线图与联合排期、Explorer-018、Launcher-006、Config-019 指向本计划的原路径 `docs/plans/110-m35-spark-window-validation.md`；这些仓不属于本案写入范围，由各消费者改为 `docs/plans/archive/` 路径并更新 S5b 状态。
- **Checkpoints（续）**　`archived` 提交 `eca4d0d`，本地 `auto-os/main` 指向它 → `cleaned`：专树 `~/.codex/worktrees/os-110/auto-os` 移除前扫描为零符号链接（`wt-guard` 是 Windows 侧脚本，本机不存在，以等价的链接扫描代替），子模块注销后 `git worktree remove`，分支 `codex/os-110` 在确认与 `main` 同为 `eca4d0d` 后删除，组目录已空并移除。材料 `plan-artifacts/plan-110/auto-os` 由 33 GB 减到不足 1 GB：编译缓存、源码导出、工具二进制与可重建的包已删，保留 `r1/` 下的回执、会话与工具日志、清单产物、探针帧、侧车对照记录、`leaked-before-cleanup.txt` 与 `kept/`（工具来源与摘要、各包的 `build.json`）。清理时按目录名批量删除，顺带删掉了 `r1/packages/auto-term` 下重封的 AutoTerm 包副本；该包可按报告 §3 的命令重建，身份以回执与 `build.json` 为准。本案无残留进程、私有显示或 `/tmp` 运行时目录。
- **最终报告**　[plan-110.md](../../reports/plan-110.md) · [复审记录](../../reviews/plan-110-review.md) · [机器可读汇总](../../reports/plan-110-spark-windows.json)。

## 10. 待澄清事项

桌面适配负责人确认可采用的宿主提交，OS-110 只负责验证入口。若需改在途宿主，先按写入归属协调。Term 采用更新后继时须证明修复仍在。原 Xorg 进程路径曾显示已删除，优先使用隔离会话，不重启用户桌面。
