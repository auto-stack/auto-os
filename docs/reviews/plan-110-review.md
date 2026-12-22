# PLAN-110 独立复审记录（T-05 / AC-04）

2026-12-23 · PLAN-110 r1 · stage: review · review_scope: final · outcome: **pass**（附 4 项 merge 前文本处置，见「合并前必须处置项」）

## 基线冻结

- 被审提交 `reviewed_commit: 132817f87b8279d197dcfa4641fa77a4bc57556f`（branch `codex/os-110`，基线 `auto-os/main` `66ba2430d4aedd3013ebf8e45fd2d4781c4ab413`；HEAD 即 132817f，工作树 clean，无未提交实现）。
- 计划基准：`docs/plans/110-m35-spark-window-validation.md` r1（`status: execution_done`，T-01～T-04 已勾选，§5～§8 为验收合同）。
- 审阅者身份与限制：独立 agent 上下文，未参与实施（verify, don't trust）；**只读**审查，未连接用户桌面、未启动任何应用窗口、未重建包、未重跑 20 格正式运行（按约束以回执、日志与产出它们的代码裁定）；本复审在仓内唯一写入为本文件，未提交、未改计划 §9、未动 evidence 目录与任何产品仓。
- 依赖身份：工具 `auto` `08637f9e46f3…`、`auto-ui-tool` `7ef6c120b95e…`、`emit-aunix-a2r-app` `c73cb40bdcbe…`（本复审 sha256sum 现场重算相符，均 aarch64）；产品采用提交 Notes `d58f3bcb68ef`、Explorer `c99c24677e06`、AutoTerm `c6aeaafaba5a`、Launcher `a75bb87ead8e`、Config `d5523a69ab92`；兄弟依赖 auto-todo `6333ada05566`、auto-get `0b49579e97f0`；原始材料 `~/autostack/plan-artifacts/plan-110/auto-os/r1/`（只读）。

## 方法

全部数值为本复审对原始证据**现场重读或重算**所得，非转抄实施记录：20 份回执逐份解析（load/host/cleanup/business/stages/exit 全字段）、`check` 与 `render` 以仓内脚本实跑、清单 verify 与两个负控实跑、台账工具对原清单与本案候选双跑、AutoTerm 包 `build.json`、`term-v03/term031-result.json`、三格探针观测（含 reopen）、`term-neg/sidecar-controls.json`、`run-final/negatives-*/negatives.json` 逐条读、`logs/final-run.log` 逐格 wall 求和、desktop-before/after diff、`leaked-before-cleanup.txt` 全读、四轮 `run-formal-attempt*` 与 `run-attempts/` 抽验、两套专测实跑并逐案计时、`verify_spark_windows.py`（1116 行）与 `spark_window_probes.py`、scenes.json、专测与 fake app 全文读码、SD-01 规范与实现 CLI/回执字段逐条比对、DEBTS 5 条逐条对证、进程/监听残留现场 `pgrep`/`readlink` 核查。

## 逐项核验（对照 §6 V-01～V-04 / §7 AC-01～03）

| 验证 | 观察（本复审实测） | verdict |
|---|---|---|
| AC-01 · V-01 清单与负控 | `m35_linux_inventory.py verify --root <专树> --input r1/inv-final` 重跑退出 0（0.273s）：29 入口 / 28 产品 / 5 首发、已核 26 未检出 3（jade-edit、jade-garden、auto-musk，无兄弟仓）；`inv-tamper` 被拒 `reconstruction mismatch: inventory.json`（exit 1）；`inv-wrongpin` 被拒 `snapshot identity mismatch`（exit 1，其 inventory 记 `错 pin: 1`）；与 OS-105 冻结清单 diff：仅 `apps/auto-explorer` pin `47d26b49eb…`→`c99c24677e06…`，入口/产品数不变；`git diff 66ba2430 -- docs/reports/plan-105-spark-ledger.json` 为空（历史台账未改动）；`m35_spark_ledger.py check` 对原清单 `plan-105/auto-os/inv-r5` 退出 0（146 行），对本案 `inv-final` 被拒 `ledger OS revision differs`。 | pass |
| AC-02 · V-02 · check | `verify_spark_windows.py check --root r1/run-final` 重跑：20 回执全部通过身份与事实重算（无 tamper/field/zero-execution 错误），16 pass / 4 fail，business 仅 auto-term `失败`；exit code 1（16≠20，符合语义）。 | pass |
| AC-02 · §2 数字逐格 | render 与回执逐一相符：Notes 82125/82000（采纳）、Explorer 15126/15303（采纳）、AutoTerm 3473/3522/5290/5531、Launcher 4599/4566/5278/5237、Config 12381/12578/5490/5504；16 过格全部 `stopped rc=-15`、`forced=false`、`timed_out=false`；4 败格（Notes/Explorer × a2r 两模式）`emit=pass compile=fail exit=none`、零窗口零进程；AV 格 client/owner 镜像均 `r1/tools/auto-ui-tool` sha `7ef6c120…`，A2R 独立窗 owner=包内 ELF=凭据摘要（launcher `b1785c79…`、term `66df0977…`、config `a9e64f19…`），A2R RQ owner=宿主 `7ef6c120…`；全部 machine=183（AArch64）；RQ 采纳 6/6 已启动格，`[rqhost] first frame` 除 AutoTerm A2R RQ 外全报（该格 served/adopted/窗口成立，回执如实）；reclaimed：AV 格 1～2、term a2r-rq 1、其余 A2R 0；`unrelated_kept` 20/20 true；`closed_by_their_owners` 恰 4 格各 2 条（gdm3 dbus，holders 空）；业务列除 AutoTerm 三探针格（`失败`）外全部 `未验`。 | pass |
| AC-02 · 负控 5/5 | `run-final/negatives-028-launcher-a75bb87ead8e/negatives.json`：wrong-release `package.release: manifest_sha256 mismatch` rc=1；wrong-arch `unsupported arch \`x86_64\` (expected \`aarch64\` for \`spark-arm64-dev\`)` rc=1；stale-elf `elf_sha256 mismatch` rc=1；wrong-rq-endpoint outcome=fail、adopted=false、decoy_alive=true、unrelated_kept=true；first-frame-only 被拒 `已验 business needs its own evidence`。与报告 §4 表逐字相符。 | pass |
| AC-02 · check 规则读码 | `check_receipt`（scripts/verify_spark_windows.py:825-891）逐条覆盖规范 §校验：字段集合恒等、identity_sha256 重算、阶段事实重算（load/launch/window/exit/cleanup）、RQ 需宿主记录且 served+adopted 才可过 launch、独立格禁宿主、AV 禁包、A2R 无包必须记败级且 exit none、`已验` 业务需 run=identity+probe+observations、失败业务→interact fail、outcome 与阶段一致、零执行不可过、跨格工具摘要漂移与 (entry,mode,commit) 重复、空根拒绝。 | pass |
| AC-03 · 包身份 | `packages/auto-term/build.json`：ELF `66df09772eb825fd…`、源码清单 `629ffe73cd1dd653…`、包清单 `15732789c82a1b34…`、侧车 `d8a187a3d7d2f5f3…`（0o555）、`verify` rc=0 与带侧车 `verify_with_lib` rc=0、lock_audit 仅增 `autonix-auto-term`/`autoterm-config`、total 46890ms / compile 22084ms / sidecar 4286ms——与报告 §3 表逐字相符；采用版核验：`485e7fa..c6aeaaf` 仅 1 条 docs 提交（含修复属实），`ffi.rs`+`pty.rs` diff = 106+/21-。 | pass |
| AC-03 · verify_term_031 | `term-v03/term031-result.json`：result=pass、66.936s、so=d8a187a3…；V-01 pass、V-02 stty `35 120`+proof、V-03 INT_RC=130/exit 37/orphan clean、V-04 independent pass、rq pass（第 2 次复现 `os error 111`）——与报告 §3 逐项相符。 | pass |
| AC-03 · 探针 11/13 | 三格观测逐一读：run-final AV 独立窗（shell `/usr/bin/bash`，cwd `…/sources/auto-term/app/src/front`，stty `26 82`→`34 99`）、term-probe A2R 独立窗（pid 2510605，pwd `…/r1/sources`，stty `25 82`→`33 99`）、run-final A2R RQ（pid 2648851，stty `26 82`→`34 99`）：均 13 项检查过 11 项，未过恰为 `explicit_cwd`、`pwd_in_cwd`；三格实际加载 `libautoterm_core.so` sha `d8a187a3d7d2…`；INT_RC=130、shell_exited、no_pty_child_left、exit_status_visible 全 true；业务结论 `失败`（非未验），evidence.run 与回执 identity 一致。 | pass |
| AC-03 · 重开与侧车负控 | reopen（term-probe-reopen）shell pid 2511943 ≠ 2510605、start_ticks 495825813 ≠ 495823843（新会话）；`term-neg/sidecar-controls.json`：replaced→runner 拒 `sidecar library changed after sealing`、打包器 verify rc=0、直启静默加载旧库 `6c52400c40d8…`；deleted→runner 拒同、直启 `[term-engine] cannot load …` loaded=null；restored→放行加载 `d8a187a3…`；`read_only_bit_stops_overwrite: true`——与报告 §3 表逐格相符。 | pass |
| V-04 · 专测实跑 | 本复审主机实跑 `python3 -B -m unittest scripts/tests/test_verify_spark_windows.py`：**13 passed / 0 failed，17.608s**（墙钟 17.676s）；逐案独立计时 0.069–3.147s，最长 `test_rq_cell_needs_a_serving_adopted_host` 3.147s，全部 ≤10s；与实施方 `logs/v04-new-timing.log`（worst 3.208s）一致。用替身客户端（patch 掉 Xvfb/期望镜像/client_command），`Prepare` 仅 `git` 操作——**无编译、无显示服务器、无网络**（读码+实跑双重证实）。 | pass |
| V-04 · 既有套件 | `python3 -B -m unittest discover -s scripts/tests -p 'test_m35_*py'`：**23 passed / 2 skipped / 0 failed，3.043s**；skip 为 `test_m35_release_candidate` 两条 H2 真实安装 prepare 项（存量，非本案新增）。 | pass |
| V-02/V-04 · 回收与残留 | 本复审现场核查：无任何 exe 或 cwd 位于 plan-110 工具/包目录的进程（pgrep 全表 + /proc exe/cwd readlink）；`/tmp` 无 `os110-*` 运行时目录、无 decoy 套接字、无 X110+ 显示（现存 X1/X64 属其他会话）；`run-final/desktop-after vs before` 差 4 行均为 jade-041 会话进程（plan-041 target 的 auto-ui-tool ×3 + bash），非本案；summary `desktop_processes_added_by_this_run: 0`、`tool_processes_left: 0` 与实测一致。 | pass |
| 四轮失败保留 | `run-formal-attempt1..4` 目录齐；attempt1 desktop diff 恰 +10 个 auto-ui-tool（「十个 AV 格各留一个」属实，其回执无 `reclaimed` 字段＝修正前格式）；attempt4 恰 17 份回执、两格 `exit=self/-15` 起于 23:30:00/23:30:24（外部 SIGTERM 叙述相符）；`leaked-before-cleanup.txt` 36 个 PID（见 F-2），抽查均已死。 | pass |
| §6 覆盖查漏 | V-01～V-04 各项均有原始证据：V-01 build/verify/篡改/错 pin/台账双跑；V-02 五款四模式 + 四类强制拒绝 + 首帧伪造；V-03 verify_term_031 + 重封双窗 + 显式目录（失败如实记 `失败` 并立债）+ 中断/退出码 37/重开新会话 + 换库/删库/恢复三变体；V-04 两套件 + 五类专测负控 + 本轮进程回收与桌面对照。无未执行的 §6 正反例。 | pass |

## 规范影响（SD-01）

`docs/specs/release/spark-window-validation.md` 为新增文件（diffstat 确认未改任何既有 spec）。逐条比对实现：四模式名与 CLI 子命令（prepare/package/run/check/render/negatives 及各自参数）与 argparse 一致；回执 19 字段与 `FIELDS` 恒等校验一致；身份摘要覆盖 entry/mode/scenario/version/platform 与「check 先重算再信任」一致；校验清单九条跨格/单格规则全部在 `check_receipt`/`check` 落地；采纳只认 `[rqhost] adopt`/`采纳 rqhost daemon`（AV 的 `accepted request … op=run_ui` 明确不作证据，正则注释在案）；显示号自 110 起、runtime 短路径、RUSTUP_HOME/CARGO_HOME 保留用户工具链——均与实现一致。`prepare` 仅 `git archive`（不构建不改检出）、`package` 为显式 pre-test 构建（离线重解析、`--locked --offline` dev 配置、strip、finalize、verify、锁审计、侧车只读安装后复 verify）符合测试纪律的构建车道划分。frontmatter `new_spec_components: [SD-01 spark-window-validation]`、`supersedes_spec_components: []`、`touched_goals: []` 与实际改动面相符；`.autoos/specs.json` 未被写（合规）。

## 发现

1. **F-1（低）· §4 表「正式 20 格 约 5.4 分钟」与日志不符**　`logs/final-run.log` 20 格顺序执行，逐格 wall 求和 **448.6s ≈ 7.5 分钟**（23:36:23 → 23:43:51），与 §2 自述窗口「23:36～23:43」一致；「约 5.4 分钟」与回执 elapsed 总和（359.5s ≈ 6.0 分钟）也对不上，来源不明。属时长簿记错误，不影响任何判定。
2. **F-2（低）· 泄漏进程计数 36 与文载 34 不符**　`r1/leaked-before-cleanup.txt` 记 **36** 个 PID（21:49–23:01，全部 exe=本案 `tools/auto-ui-tool`、ppid=2960834，本复审抽查均已死）；报告 §2/§7 与债务 OS110-AV-TOOL-OUTLIVES-CLI 均写「34 个」。疑为 34 为清理决策时计数、其后又泄 2 个。数字应改为与登记文件一致或注明口径。
3. **F-3（低-中）· 债务 OS110-AV-WGPU-DEVICE-LOST 声称的首次失败证据不在登记材料中**　债务写「首轮结果保留在 OS-110 的 run-attempts/ 与 run-formal-attempt1-reparent-leak/」、报告 §6 写「后者的首次失败已保留」；本复审对 r1 全树 grep `RequestDeviceError`/`Device(Lost)`/`GraphicsAdapterNotFound`/`Invalid surface`/`panicked`：仅命中 iced_wgpu 补丁源码与历史 docs，**任何回执、client log、session log 均无命中**。run-attempts 下 av-probe-attempt-1..3 三格全 pass；attempts 1–3 的 8 个 rc=1 AV 格错误均为 rustup/兄弟仓/外部后端构建类。失败本身可信（描述具体、机制合理），但「已保留」的表述越出现有证据，须改口径或补收据（plan-107 F-1 同类）。
4. **F-4（低）· §1 Explorer「与采用提交的差额 34 个提交」基线用错**　实测采用提交 `c99c24677e06` → clone HEAD `33bdf1829631` 差 **3 个提交、纯 docs**（5 个文件 93 行）；34 = `b88dcdd`（OS-105 采用版）→ clone HEAD（其中 31 个含 src/front 实质改动，已由换 pin 覆盖并在 §5 另述）。同列 Notes/Launcher/Config 三行均以采用提交为基线且实测相符（19/2/2，docs 或测试），唯 Explorer 行错位，读来会误以为 clone 尚有未采用的 src/front 改动。
5. **F-5（信息）· 「每个 RQ 格的宿主日志都有 [rqhost] adopt」字面过宽**　8 个 RQ 格中 4 个（Notes/Explorer 的 a2r-rq）未启动、宿主记录 served=False/adopted=False；该句（§2 采纳条与 §9「RQ 格全部采纳宿主」）按上下文指已启动的 6 格，上方表格已明示「封装失败，未启动」，不构成误述事实，但归档文本宜限定「已启动的 RQ 格」。
6. **F-6（信息）· a084 工具对照的错误计数无原始输出留存**　§2 表「工具 a084f296」列（Notes 相同 5 错、Explorer 17 错含 12 处 `__at_idx` E0605）：`packages-a084/` 只有生成的 crate（`__at_idx` 在案），无 build.json；`logs/package-a084.log` 仅记 exit 1 与 wall。方向可证（现工具错误明细里无 E0605、3 错全数在 build.json 内），具体 17/12 数字依赖未留存的编译输出；债务引用的 material 仅为现工具两份 build.json。建议注明口径。
7. **F-7（信息）· check 不重推「客户端镜像位于封装目录内」**　运行时事实（`_execute`）强制 `exe.startswith(pkg)`，但 `check_receipt` 重算时只验 sha 等于凭据 ELF 摘要，exe 路径前缀（且 exe 不在 identity digest 覆盖内）不在 check 重算范围。规范句子前半句仅由运行时保证，伪造回执的 exe 路径不会被 check 识别。现回执全部合规，属防伪纵深的小缺口。
8. **F-8（信息）· §5「AV RQ 因缺 auto CLI 未跑」口径**　OS-105 台账中 Launcher/Config 的 av-rq 生命周期行为 `已验`（证据 LAUNCHER-005/CONFIG-018 产品案），业务场景行为 `未验`；OS-105 报告原文「AV-RQ 需要 auto CLI…未重跑」指共用入口复验腿。OS-110 表述与之相容且 render 差异表并陈了台账原行，无信息丢失，宜加「（生命周期证据来自各产品案）」以免误读。

## 债务核对（5 条 OS110-* ↔ 证据）

| 条目 | 核对 |
|---|---|
| OS110-RUST-UI-CODEGEN（open） | ✓ `packages/015-notes/build.json`（`due to 5 previous errors`，E0599 `unwrap_or_default` 可见）、`packages/027-file-manager/build.json`（3 错全数在案：2×`&Value`期望、1×i32 期望）；a084 对照数字见 F-6 |
| OS110-TERM-EXPLICIT-CWD（open） | ✓ 三窗探针 `explicit_cwd`/`pwd_in_cwd` 均 false、`pwd` 回报宿主目录、同枚库经 `spawn_ex` 目录正确（term031-result V-02） |
| OS110-TERM-SIDECAR-UNBOUND（open） | ✓ sidecar-controls.json 三变体 + `read_only_bit_stops_overwrite` + 打包器 verify rc=0 |
| OS110-AV-TOOL-OUTLIVES-CLI（open，观察） | ✓ attempt1 十格各留一个（desktop diff +10）；「此前共 34 个」见 F-2（登记文件 36） |
| OS110-AV-WGPU-DEVICE-LOST（open，观察） | 失败描述具体，但声称的保留证据未在 r1 找到——见 F-3 |

无漏登事项需新增债务；F-1～F-4 均为记录准确性处置。

## 测试实跑（本复审主机）

- 占位检查：`uptime` load 3.41 / 20 核；另一会话（plan-1428 的 `prepare-m4-project`）在编译，与本案两套纯 Python 套件无争用，未等待。
- `python3 -B -m unittest scripts/tests/test_verify_spark_windows.py`：13/13 过，17.608s；逐案计时最长 3.147s（≤10s 门全过）。
- `python3 -B -m unittest discover -s scripts/tests -p 'test_m35_*py'`：23 过 / 2 存量跳过，3.043s。
- 其余为只读解析与脚本实跑（check 0.052s、render <0.1s、inventory verify 0.273s、ledger check 0.038s）；本复审未运行 negatives/正式格（约束禁止启动窗口）。

## 合并前必须处置项（T-06 前置，均为文本处置，不需重跑）

1. §4「正式 20 格 约 5.4 分钟」改为与 `final-run.log` 相符的口径（F-1）。
2. 「34 个泄漏进程」改为 36 或注明计数时点（F-2，§2/§7 与债务同步）。
3. OS110-AV-WGPU-DEVICE-LOST 的「首次失败已保留/首轮结果保留在…」改为有据口径或补收据（F-3）。
4. §1 Explorer 差额行改为「3 个提交，仅文档」（34 的口径如需保留另注基线）（F-4）。
5. 建议（不阻塞）：F-5/F-8 两处加限定语；F-6 a084 数字注「现场所见」；F-7 可作为后续防伪增强（非本案义务）。

以上处置完成前本复审按 **pass（附处置项）** 生效；被审提交保持 `132817f` 不变。本复审未修改任何产品代码、计划文件与证据；计划 §9 的 `stage: review` 回执按分工由后续阶段补记（本复审的写入权限仅限本文件）。

## 结论

**pass。** AC-01～AC-03 的实质验收全部经原始证据独立复算成立：清单与历史台账的身份、负控与只读约束属实；20 格窗口层的身份、装载、采纳、退出、回收与无关监听判定全部与回执和日志一致，4 格封装失败如实记败并立债；AutoTerm 重封的同版身份、双窗、探针 11/13（产品缺口如实记 `失败`）、侧车三变体与重开新会话全部有据；专测 13 条与既有 23 条实跑通过且逐案 ≤10s、无构建无显示依赖；进程、显示、监听与 /tmp 零残留，泄漏清理与桌面对照与叙述相符；SD-01 与实现逐条吻合，未改任何既有规范。不予无条件 pass 的原因仅为一组记录准确性问题（F-1～F-4，其中 F-3 为债务引用的证据不在登记材料中），全部可在 T-06 以文本处置收口，不影响任何验收判定。
