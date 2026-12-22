# PLAN-110 · M3.5 S5b · Spark 首发窗口层验证与 AutoTerm 重封

[计划](../plans/archive/110-m35-spark-window-validation.md) · [独立复审](../reviews/plan-110-review.md) · [机器可读汇总](plan-110-spark-windows.json) · [规范](../specs/release/spark-window-validation.md)

本案交付一个可从隔离目录复跑的 Spark 窗口层验证入口 [scripts/verify_spark_windows.py](../../scripts/verify_spark_windows.py)、五款首发的[场景登记](../../scripts/spark_windows/scenes.json)、真窗内的 [AutoTerm 探针](../../scripts/spark_window_probes.py)与[专测](../../scripts/tests/test_verify_spark_windows.py)，并用它在 Spark 开发机（ARM64、私有 Xvfb）上把五款 × 四模式共 20 格各跑出一回执。只记录 Spark 的结果；Aunix、Windows 与 KVM 来宾不由本案签收。原 [OS-105](plan-105.md)台账保持只读。

**结论。** 窗口层 16 格通过；Notes 与 Explorer 的 4 格 A2R 因发射后的代码无法编译而未启动，属跨仓缺口。AutoTerm 按含 `485e7fa` 的采用版重封，三格窗口层通过，自带验证器 `verify_term_031.py` 通过；真窗探针 13 项过 11 项，未过的两项指向同一处产品缺口：默认标签页忽略 `AUTOTERM_CWD`。五项真实材料负控全部被拒。

## 1. 来源、入口与依赖（V-01）

专树 `~/.codex/worktrees/os-110/auto-os`，分支 `codex/os-110`，基线 `auto-os/main` `66ba2430d4aedd3013ebf8e45fd2d4781c4ab413`。落地前变基到 `0ca87a5`：其间主线只多了 PLAN-013 的两个提交，把 `apps/auto-explorer` 的 gitlink 改为 `4ba66f4c827f`，与本案改动不重叠。本案的回执与清单绑定的是上表的 Explorer `c99c24677e0`，新 pin 下未验，由 Explorer-018 重验。材料登记在 `~/autostack/plan-artifacts/plan-110/auto-os/r1/`，原始日志不入库。

| 检查 | 结果 | 耗时 |
|---|---|---|
| `m35_linux_inventory.py build` → `verify`（专树 HEAD，子模块按 pin 检出） | 29 入口、28 产品、5 首发；已核入口 26、未检出 3；verify 退出 0 | build 0.27 秒，verify 0.25 秒 |
| 与 OS-105 冻结清单（`09a90ca`）`diff` | 入口与产品数不变；`027-file-manager` 的 pin 由 `47d26b49eb` 变为 `c99c24677e0`；共享输入 `ace_host.rs`、`linux_pkg.rs` 已变，C01 基线已变 | 不足 0.5 秒 |
| 负控 | 篡改重建结果被 `reconstruction mismatch` 拒绝；把 `apps/auto-notes` 检出到另一提交后该入口记为“错 pin”，恢复后如常 | 各不足 0.5 秒 |
| 历史 `plan-105-spark-ledger.json` | 对照其原清单校验通过（146 行）；对照本案候选被拒（`ledger OS revision differs`）；文件未改动 | — |

“未检出 3”是 `auto-musk`、`jade-garden`、`jade-edit` 三个外部入口在专树旁没有兄弟开发仓，不是回归。

**桌面适配的在途改动未采用。** 主检出停在 `spark-desktop-parity`，有四个未提交文件（`ace_host.rs`、`main.rs`、`private_rqhost.rs`、`scripts/desktop.sh`）。本案只读查看，未修改、未提交；验证入口的 RQ 宿主直接用 `auto-ui-tool rqhost --pipe`，不依赖在途的 `auto rqhost` 链。

**工具身份。** 三个二进制都从固定提交的 `git archive` 导出构建，不读任何在途工作树。

| 工具 | SHA-256 | 来源提交 | 构建耗时 |
|---|---|---|---|
| `auto` | `08637f9e46f3e76f` | auto-man `e9602e06b975268f647965997a84804b7ee886df`，依赖 auto-lang `bb56a4142c25`、auto-web `41f490cdd042`、auto-ui `f68ca88e` | 58.3 秒 |
| `auto-ui-tool` | `7ef6c120b95e6ec6` | auto-ui `f68ca88e4bc42ed1c1d7827548397a1b6d16d25c`，带 `linux-x11` | 与下行合计 99.4 秒 |
| `emit-aunix-a2r-app` | `c73cb40bdcbeacb1` | 同上 | — |

**采用版本。** Notes、Launcher、Config 沿用 OS-105 的采用提交，便于复用同版证据；Explorer 取当前 OS pin（源码较 OS-105 的 `b88dcdd` 有实质变化）；AutoTerm 取 `c6aeaaf`，它是 `485e7fa`（Linux 默认 shell 回落）之后仅含文档提交的后继。

| 入口 | OS pin | 采用提交 | 开发 clone HEAD | 与采用提交的差额 |
|---|---|---|---|---|
| `015-notes` | `78d2b4a77a9a` | `d58f3bcb68ef` | `4e3d47e302b6` | 19 个提交，仅测试与文档 |
| `027-file-manager` | `c99c24677e06` | `c99c24677e06` | `33bdf1829631` | 3 个提交，仅文档 |
| `auto-term` | `a6a554bbc18b` | `c6aeaafaba5a` | `c6aeaafaba5a` | 无 |
| `028-launcher` | `7d20c1e88695` | `a75bb87ead8e` | `784b32058d1d` | 2 个提交，仅文档 |
| `os-config` | `1afc7198ae9d` | `d5523a69ab92` | `d18d4f8d506a` | 2 个提交，仅文档 |

兄弟依赖另按 pin 导出：Notes 需要 `auto-todo@6333ada05566`（`workitemsfp`），Explorer 需要 `auto-get@0b49579e97f0`（`downloadsfp`）。AV 轨的后端把 `auto-lang` 与 `auto-web` 解析到两棵不同的树时会在 `links = auto_web_contract` 上冲突，因此各格以 `AUTO_LANG_ROOT` 指向同一棵导出树。

## 2. 五款四模式窗口层（V-02）

正式运行 `r1/run-final/`，2026-12-22 23:36～23:43，工具即上表三枚。每格在私有 Xvfb 显示上运行，`check` 对 20 份回执重算身份与阶段事实后全部合规。

| 入口 | AV 独立窗 | AV RQ | A2R 独立窗 | A2R RQ |
|---|---|---|---|---|
| Notes | 通过，首帧 82125 毫秒 | 通过，首帧 82000 毫秒，采纳 | 封装失败，未启动 | 封装失败，未启动 |
| Explorer | 通过，首帧 15126 毫秒 | 通过，首帧 15303 毫秒，采纳 | 封装失败，未启动 | 封装失败，未启动 |
| AutoTerm | 通过，首帧 3473 毫秒 | 通过，首帧 3522 毫秒，采纳 | 通过，首帧 5290 毫秒 | 通过，首帧 5531 毫秒，采纳 |
| Launcher | 通过，首帧 4599 毫秒 | 通过，首帧 4566 毫秒，采纳 | 通过，首帧 5278 毫秒 | 通过，首帧 5237 毫秒，采纳 |
| Config | 通过，首帧 12381 毫秒 | 通过，首帧 12578 毫秒，采纳 | 通过，首帧 5490 毫秒 | 通过，首帧 5504 毫秒，采纳 |

- **装载**　AV 格的窗口归属进程与客户端镜像都是 `auto-ui-tool`，摘要 `7ef6c120…`；A2R 格的客户端镜像是包内 ELF 并等于凭据摘要，独立窗的窗口归属同一 ELF，RQ 窗的窗口归属宿主 `auto-ui-tool`。全部为 AArch64。
- **采纳**　六个启动了的 RQ 格的宿主日志都有 `[rqhost] adopt`，除 AutoTerm 的 A2R RQ 一格外也都报出 `[rqhost] first frame`；那一格的窗口、采纳与回收同样成立。Notes 与 Explorer 的两个 A2R RQ 格未启动，没有宿主可采纳。
- **退出与回收**　16 格都是首帧后由工具终止（`stopped`，rc -15），无强杀、无超时。AV 格与 AutoTerm 的 A2R RQ 格各回收 1～2 个已脱离进程树的 `auto-ui-tool`，其余 A2R 格没有需要回收的进程。运行结束后，可执行文件位于本案工具与包目录下的进程为 0，私有显示为 0。
- **无关监听**　20 格均保留。另有 4 格在运行期间有他人自行关闭的监听（各 2 个），回执按属主分列，不计在本格头上。
- **业务列**　除 AutoTerm 的三个探针格外全部为 `未验`：窗口层结果不填业务列。

**封装失败的四格。** `rust-ui` 发射器为 Notes `d58f3bcb68` 与 Explorer `c99c24677e0` 生成的代码无法编译，回执如实记 `compile: fail`、`exit: none`。

| 入口 | 工具 `f68ca88e` | 工具 `a084f296`（OS-105 当时绑定） |
|---|---|---|
| Notes | 5 个错误：4 处 `&String == String`，1 处 `&str` 无 `unwrap_or_default` | 相同的 5 个错误 |
| Explorer | 3 个错误：2 处 `&String` 传入 `&Value`，1 处 `String` 传入 `i32` | 17 个错误，含 12 处 `__at_idx` 的 E0605 转换（现场所见；该轮的编译输出未留存，只留有退出码与生成的 crate 源码） |

`f68ca88e` 修掉了 Explorer 的 `__at_idx` 一类错误，但对新源码仍剩三个；Notes 的错误与工具版本无关。责任在 auto-ui，已记 [OS110-RUST-UI-CODEGEN](../plans/DEBTS.md)。

**正式运行之前的四轮。** 首轮结果全部保留在 `r1/run-formal-attempt*`，它们暴露并促成了三处工具修正和一处探针修正：

| 轮次 | 结果 | 发现与处置 |
|---|---|---|
| 1 | 16 过 4 败 | AV 格各留下一个被重挂到桌面会话下的 `auto-ui-tool`，回执却记 `cleanup: pass`。工具改为按运行中见过的进程回收并核对启动时刻，新增专测；本案此前累计的 36 个残留进程按 PID 清理（清单见 `r1/leaked-before-cleanup.txt`） |
| 2 | 15 过 5 败 | “运行前存在的监听不得消失”把他人自行关闭的监听算到了本格头上。改为按属主判定；探针的“可见输出”取帧过早，改为等待像素增加 |
| 3 | 16 过 4 败 | AV 轨键入偶发丢字符。键入间隔由 12 毫秒放慢到 30 毫秒，效果重试由 2 次提高到 4 次 |
| 4 | 17 份回执 | 三格在写回执时因属主列表含集合而失败，已修并加回归专测；另两格的 `auto run` 在 23:30 前后被外部 SIGTERM 结束（同时段另一会话在清理进程），保留原结果 |

## 3. AutoTerm 重封与两窗（V-03）

**封装。** `auto-term@c6aeaafaba5a`，`--emitter rust-ui`，生成 crate 按应用声明的 `app/rust-workspace/<member>` 布局以便解析 `../../../crates/autoterm-config`。开发配置构建，去调试信息，`finalize` 与 `verify` 通过；锁文件只新增 `autonix-auto-term` 与 `autoterm-config`。

| 产物 | SHA-256 |
|---|---|
| ELF `bin/autonix-auto-term` | `66df09772eb825fd…` |
| 源码清单 | `629ffe73cd1dd653…` |
| 包清单 | `15732789c82a1b34…` |
| 侧车 `lib/libautoterm_core.so`（同版源码单独构建，0555） | `d8a187a3d7d2f5f3…` |

发射到校验共 46.9 秒，其中编译 22.1 秒，侧车构建 4.3 秒。带侧车的包再过一次 `verify` 通过；运行前工具另核侧车摘要。与 OS-105 的 A2R 包（`6d964c2`）相比，核心库的差异是 `ffi.rs` 与 `pty.rs` 共 106 行新增、21 行删除。

**产品自带验证器。** `verify_term_031.py` V-01～V-04 以重封的库运行，结果 `pass`，66.9 秒：V-01 错误目录拒绝；V-02 中文加空格目录、`stty size` 为 `35 120`、`proof.txt` 为 `ok`；V-03 中断后 `INT_RC=130`、`exit 37`、无孤儿进程；V-04 独立窗与 RQ 通过，RQ 第 2 次复现了 OS-105 已记录的 `os error 111`。

**真窗探针。** 探针通过 XTEST 在真实窗口里点击、键入、调整窗口大小，结果从文件系统与 `/proc` 读取，窗口帧另存为 PNG。

| 窗口 | 通过项 | shell 与实际目录 | `stty size` 调整前 → 后 | 中断与退出 | 实际加载的引擎库 | 未通过项 |
|---|---|---|---|---|---|---|
| AV 独立窗 | 11 / 13 | `/usr/bin/bash`，AV 工具的 `src/front` | `26 82` → `34 99` | `INT_RC=130`，`exit 37` 后 shell 退出、无残留 PTY 子进程，窗口显示 `[AutoTerm exit: 37]` | `d8a187a3d7d2` | `explicit_cwd`、`pwd_in_cwd` |
| A2R 独立窗 | 11 / 13 | `/usr/bin/bash`，`launch-dev` 的工作目录（本案为 `r1/sources`） | `25 82` → `33 99` | 同上 | `d8a187a3d7d2`（包内 `lib/`） | 同上 |
| A2R RQ | 11 / 13 | `/usr/bin/bash`，`launch-dev` 的工作目录（本案为 `r1/sources`） | `26 82` → `34 99` | 同上 | `d8a187a3d7d2`（包内 `lib/`） | 同上 |

三种窗口里默认 shell、键入执行、终端内可见输出、调整大小、Ctrl+C、非零退出与进程回收都成立。未通过的是显式目录：设置 `AUTOTERM_CWD` 指向已存在的“中文 目录”后，默认标签页的 shell 仍继承宿主目录，`pwd` 回报的不是指定目录；同一枚库经 V-02 直接以目录调用 `spawn_ex` 时目录正确。`app/term.rs` 已定义 `--cwd`、`AUTOTERM_CWD`、配置 `starting_directory` 的优先级，默认标签页的启动路径没有走它。责任在 auto-term，已记 [OS110-TERM-EXPLICIT-CWD](../plans/DEBTS.md)。按探针的规则，三格的业务结论是 `失败`，不是 `未验`。

**关闭重开。** 同一包连续两次独立窗运行（`r1/term-probe` 与 `r1/term-probe-reopen`）各得到新的 shell 进程（PID `2510605` 与 `2511943`，启动时刻不同），第二次是新会话。

**侧车负控**（`r1/term-neg/sidecar-controls.json`）。旧库取 `6d964c2dff` 源码另行构建（`6c52400c40d83b48…`）。

| 变体 | 只读位 | 验证入口启动前 | 打包器 `verify` | 直接 `launch-dev` |
|---|---|---|---|---|
| 换入旧库 | 挡住直接覆盖 | 拒绝：`sidecar library changed after sealing` | 退出 0 | 开窗并静默加载旧库 `6c52400c…` |
| 删除侧车 | — | 拒绝，同上 | 退出 0 | 开窗，日志 `[term-engine] cannot load …`，引擎未加载 |
| 恢复 | — | 放行 | 退出 0 | 加载 `d8a187a3…` |

打包器的 `verify` 不覆盖附加动态库，应用在加载前也不核库摘要，这与[包规范 §7](../../../auto-ui/docs/specs/runtime/linux-a2r-app-package.md)的声明一致；目前只有本案的验证入口做了绑定。已记 [OS110-TERM-SIDECAR-UNBOUND](../plans/DEBTS.md)。

## 4. 负控与测试（V-02、V-04）

`check` 重算客户端镜像摘要，但不复核可执行文件是否位于包目录之下；这一条只在运行时核对，不在回执的身份摘要里。

**真实材料上的拒绝对照**（Launcher 的封装包与 Config 的凭据，`r1/run-final/negatives-*`）。五项全部被拒。

| 对照 | 观察 |
|---|---|
| 他人的发行凭据配本包 | `package.release: manifest_sha256 mismatch`，退出 1 |
| 自洽的 x86_64 身份配 aarch64 ELF | `unsupported arch x86_64 (expected aarch64 for spark-arm64-dev)`，退出 1 |
| 封装后被改动的 ELF | `elf_sha256 mismatch`，退出 1 |
| 指向无人服务端点的 RQ 客户端 | 格判失败，`adopted` 为假，诱饵监听仍存活，无关监听保留 |
| 只有首帧却声称业务已验的回执副本 | `已验 business needs its own evidence` |

**新增专测**（替身客户端，不依赖显示服务器与网络，不触发编译）。13 条共 17.2 秒，单条最长 3.208 秒。

| 用例 | 断言 | 实测 |
|---|---|---|
| `test_pass_cell_keeps_business_unverified` | 通过格的装载、启动、窗口、退出、回收为 `pass`，业务为 `未验` | 1.661 秒 |
| `test_first_frame_only_receipt_cannot_claim_business` | 伪造 `已验` 业务或 `interact: pass` 均被拒 | 1.541 秒 |
| `test_tampered_version_is_rejected` | 改工具摘要或产品提交被拒，重算身份摘要后仍被拒 | 1.652 秒 |
| `test_duplicate_scene_is_rejected` | 复制格位后 `check` 拒绝重复格 | 1.675 秒 |
| `test_zero_execution_is_rejected` | 零耗时、无装载进程、空根均被拒 | 1.656 秒 |
| `test_exit_timeout_fails` | 超时格 `exit: fail`、结论为败 | 1.311 秒 |
| `test_leftover_private_listener_fails_cleanup` | 脱离进程树后绑定私有套接字的子进程使 `cleanup: fail` | 1.660 秒 |
| `test_reparented_child_is_reclaimed` | 被重挂的子进程被回收，无残留 | 1.662 秒 |
| `test_rq_cell_needs_a_serving_adopted_host` | 宿主未服务时 RQ 格判败；仅凭采纳日志、未服务或未采纳都不能通过 `launch` | 3.208 秒 |
| `test_listener_closed_by_its_owner_is_not_blamed_on_the_cell` | 他人关闭的监听不计本格，本格持有者关闭的监听计本格 | 0.001 秒 |
| `test_listener_holders_are_json_lists` | 属主列表可序列化 | 0.039 秒 |
| `test_render_lists_every_mode_and_the_ledger_difference` | 渲染列出 20 格与台账差异 | 1.662 秒 |
| `test_prepare_exports_the_named_commit` | `git archive` 导出指定提交并登记 | 0.027 秒 |

既有 `test_m35_*` 23 条共 3.3 秒通过（跳过 2 条）。V-01 的清单工具、台账工具与 V-03 的 `verify_term_031.py` 如上。其余产品仓的测试未在本案运行。

| 范围 | 结果与数量 | 准备构建 | 发现 | 测试 | 清理 | 总墙钟 |
|---|---|---|---|---|---|---|
| `test_verify_spark_windows.py` | 13 通过 / 0 失败 / 0 排除 | 无 | 含在内 | 17.174 秒 | 含在内 | 17.2 秒 |
| `test_m35_*py` | 23 通过 / 2 跳过 / 0 排除 | 无 | 含在内 | 3.276 秒 | 含在内 | 3.3 秒 |
| 清单 build、verify、diff、负控 | 通过 | 无 | — | 各不足 0.5 秒 | 无 | — |
| 工具与 `auto` CLI 构建 | 三个二进制 | 99.4 秒、58.3 秒 | — | — | — | — |
| A2R 封装三款 | 3 通过；两款编译失败 | 42.3、45.4、46.9 秒 | — | — | — | — |
| 正式 20 格 | 16 通过 / 4 封装失败 | 复用 | — | 见 `r1/logs/final-run.log` | 含在内 | 约 7.5 分钟（23:36:23～23:43:51） |
| 真实材料负控 | 5 / 5 拒绝 | 复用 | — | 约 27 秒 | 含在内 | — |
| `verify_term_031.py` | pass | 侧车 4.3 秒 | — | 66.9 秒 | 含在内 | 67.0 秒 |

## 5. 与 OS-105 台账的差异（V-04）

逐格并列见 `r1/run-final/RENDER.md` 与机器可读汇总。要点：

- **AV 两列**　五款全部复验通过。OS-105 里 Launcher 与 Config 的 AV 独立窗只有未绑定修订工具下的生命周期证据，AV RQ 两格的窗口层证据来自各产品案、用的是未绑定修订的工具，本案工具下未跑；本案用绑定提交的 CLI 与工具补齐，并首次在私有显示而非用户桌面上取证。
- **A2R**　Launcher、Config 由本案按同一入口重新封装并过两窗；AutoTerm 由 `6d964c2` 换为含修复的 `c6aeaaf` 重封。Notes 与 Explorer 的四格在本案工具下无法封装，与 OS-105 记录的“已验”不一致：当时的证据来自各自产品案与更早的工具，不能直接沿用，需在代码生成修复后重验。
- **Explorer 版本**　采用提交由 `b88dcdd1e4c` 变为 OS pin `c99c24677e06`，AV 两列在新版本上通过；AutoUI `f68ca88e` 对 `__at_idx` 的修复在 ARM64 上得到复验。
- **业务列**　OS-105 把 Notes 与 AutoTerm 的八格记为 `已验`。本案的窗口层不替代业务证据：Notes 沿用 NOTES-010 的同版证据，本案未重测；AutoTerm 的真窗探针给出 `失败`（显式目录），其余三款的业务由 Explorer-018、Launcher-006、Config-019 接手。

## 6. 交接

**Explorer-018、Launcher-006、Config-019。** 入口与参数如下，`T` 为 `r1/tools/`，`P` 为各案自己的独占目录：

```bash
python3 -B scripts/verify_spark_windows.py prepare --out "$P/sources" --repo auto-explorer="$CLONE" --at auto-explorer=<rev> --repo auto-get="$CLONE" --at auto-get=<rev>
python3 -B scripts/verify_spark_windows.py run --root "$P/run" --entry 027-file-manager --mode av-independent \
  --sources "$P/sources" --tools "$T" --env AUTO_LANG_ROOT="$LANG_EXPORT"
python3 -B scripts/verify_spark_windows.py run --root "$P/run" --entry 028-launcher --mode a2r-rq \
  --sources "$P/sources" --tools "$T" --package "$P/packages"
```

场景里登记了各款的工程目录与兄弟依赖。业务验收用各产品自己的驱动；要把它记进回执的业务列，需按 `spark_window_probes.py` 的形式提供探针并带观测值。各格的 `first_frame_ms`、退出方式与回收数可直接引用。接口或工具变化时，通知消费者重验受影响的格。

**OS-111 与 1420。** 接收本案的工具、上表的工具与采用身份、Notes 同版证据的引用，以及 AutoTerm 的重封结果与两项未闭缺口。

**债务。** [OS110-RUST-UI-CODEGEN](../plans/DEBTS.md)、[OS110-TERM-EXPLICIT-CWD](../plans/DEBTS.md)、[OS110-TERM-SIDECAR-UNBOUND](../plans/DEBTS.md)、[OS110-AV-TOOL-OUTLIVES-CLI](../plans/DEBTS.md)、[OS110-AV-WGPU-DEVICE-LOST](../plans/DEBTS.md)。后两项是观察：前者在另一会话的进程里同样可见；后者在试跑阶段见过一次，当时那几格的输出没有留存，登记材料里只有之后通过的记录。

## 7. 约束

未改动任何产品仓、子模块指针、发行选品或用户系统；产品 clone 只读取。主检出上 `spark-desktop-parity` 的未提交改动未触碰。真窗全部在私有 Xvfb 显示上取证，没有接入用户桌面，也没有重启 X 会话。本案产生的进程、私有显示与 `/tmp` 运行时目录在每格结束时回收；此前泄漏的 36 个 `auto-ui-tool` 已按可执行文件路径与 PID 清理。另一会话（jade-041）在用户桌面上留下的同类进程不属于本案，未处理。
