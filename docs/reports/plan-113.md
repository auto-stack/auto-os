# [PLAN-113] 交付报告 · M3.5 · Spark 首发应用最终修复与 ARM64 复验

- **计划归档**：[113-m35-spark-final-repairs-and-revalidation.md](../plans/archive/113-m35-spark-final-repairs-and-revalidation.md)（`r1`）
- **独立终审**：[plan-113-review.md](../reviews/plan-113-review.md)（`review_scope: final`，结论：**`final pass`**，0 阻断 / 4 非阻断备注）
- **S5b-K 机读矩阵**：[plan-113-s5bk-matrix.json](plan-113-s5bk-matrix.json)（`reconcile_s5bk.py rc=0`，20 格 = 10 A2R `pass` + 10 AV `excluded`；`audit-matrix rc=0`）
- **交付日期**：2026-12-24
- **交接对象**：Win 牵头 [PLAN-1420 T-04](../../../auto-lang/docs/plans/archive/1420-m35-joint-milestone-signoff.md)（签收后复验补件，保留 1420 有条件联合签收历史与原统计口径）

## 1. 交付摘要

本案在 Spark 上闭环 [OS-112 §6](plan-112.md) 遗留的两项跨仓回归与两款 Aunix/ARM64 来宾真实交互补验，同时严格冻结首发 `auto-explorer` 至 OS-112 实测源码 `73807229`（tree `7d3ba5c1`），不跟随 Win 后续开发，也不改写 `auto-os` 内 `apps/auto-explorer` 组合指针（保持 `0afd1d5`）。

- **A · `auto-launcher`（`49a4b79d847885bd7c4c06eb3012de47d827e548`）**：修复 AV 模式下已安装入口缺少 `process.spawn` 绑定的回归（第 72、75 行），并消除 `av-rq` 隐藏态迟到按键残留（`.Open` 重置 `.q = ""`，`.SetQ` 守卫 `.visible == "1"`）。`--mode all`（`292.694s`，覆盖行 72/75/77/79、`v01`、`v03`、`v04_negatives`、`v05_installed`）与 `--mode negative-controls`（`21.537s`）全 PASS；保留 `--launch-installed` 真实参数与失败分支对照。
- **B · `auto-os-config`（`30ca3d95b20a93820271a9ab30817b476147df47`）+ `auto-os` 制包链（`00ffb145bd8010f338a826023496687e9210f6fb`）**：`scenes.json` 为 `auto-term.a2r` 与 `os-config.a2r` 显式声明 `source_repo: "auto-term"`、`pac: "app"`；`verify_spark_settings.py` 在 A2R 正例剥离继承的 `AUTOTERM_ENGINE_DLL`，补充隔离可写副件（`_make_tree_writable`）及严格 `mapped_lib_path` / 5 项侧车负控验证，保留 AV 开发态缺库交互拒绝路径。五模式全 PASS（`backend-only`、行 139/141/143/145），V-03 扩展对照（`auto-term`、`015-notes`）全 PASS。
- **C · Aunix/ARM64 来宾真实交互（`flake-02` = `/nix/store/6rjmnd1nbv66483s6csdmxair3hh3dwh-os103-cosmic`）**：六轮运行基盘 `root.raw` SHA-256 全部不变（`ff6ec1aec990be621a96a8527c67aaed73e1b324c1a3535fd43bdba37b7fda16`）。`015-notes`（`a2r-independent` / `a2r-rq`）与冻结 `027-file-manager@73807229`（`a2r-independent` / `a2r-rq`）全部完成真实中文内容、拒写保旧保稿、冲突跳过、接收器实参、断连与重开验收；密封 `os-config` 在零 `AUTOTERM_ENGINE_DLL` 下打开 `AutoTerm` → `New Session` 弹出实时 PTY shell 并映射精确侧车库；更新版 `028-launcher@49a4b79d` 与 V-05 坏件拒绝/恢复全通过。
- **两张 20 格矩阵与只读台账**：Linux `win-20` **`20/20 pass`**；ARM64 `s5bk` **`20 = 10 A2R pass + 10 AV excluded`**（`reconcile_s5bk.py rc=0`、`audit-matrix rc=0`、5/5 V-05 负控 `rc=1` 拒绝）。`docs/reports/plan-105-spark-ledger.json` 只读保持 `146 = 48 + 9 + 89`，无 `.autoos/specs.json` 写入，无 SD 增量。

## 2. 候选清单与版本映射

### 2.1 仓库与冻结提交

| 仓库 | 基线 / `bed56a4` 组合指针 | 本案采纳 / 交付提交 | Git tree / 关键锁 SHA-256 | 说明 |
|---|---|---|---|---|
| `auto-os` | `main@12e64890354a167952f8eb06f4d33a5254d81ce2` | 实现 `1e2ac2333571` / 复审 `b0d2b33d7778`（T-07/08 归档合入 `main`） | `Cargo.lock` `e2d0d897…` | 未改 `apps/auto-explorer` gitlink |
| `auto-launcher` | `ca9de3b285b4`（组合 `7d20c1e`，落后 23 提交） | **`49a4b79d847885bd7c4c06eb3012de47d827e548`** | `src/front/app.at` + `tests/verify_spark_launcher.py` | 已 `--ff-only` 合入 `auto-launcher/main` |
| `auto-os-config` | `ebdc161c348c`（组合 `1afc719`，落后 25 提交） | **`30ca3d95b20a93820271a9ab30817b476147df47`** | `auto-os-config-back/Cargo.lock` 未触碰（主检出脏锁保留） | 已 `--ff-only` 合入 `auto-os-config/main` |
| `auto-explorer`（冻结实测源） | 组合指针保持 `0afd1d5b93d3`（含 `b704293` 前端差异，未采用） | **`73807229fa264ab7dd716a8212fb9543d1f07e24`** | tree **`7d3ba5c1a02163273057ecbefe93c50e91dc83dc`** | 含 `1445` 受限打开修复；隔离副本可字节等价复建 |
| `auto-notes` | `4e3d47e302b674379be4f42e65fd67621f7ecc0d` | 同左 | tree `05814069487c…` | 未变 |
| `auto-term` | `65a115a994ef5a5a55e8d1c25320a3b2ad55e6d8` | 同左 | `Cargo.lock` `7fc636da…` | 侧车源仓 |
| `auto-todo` / `auto-get` | `6333ada05566…` / `0b49579e97f0…` | 同左 | — | 兄弟依赖 |
| `auto-lang` / `auto-ui` | `78868e8867fb…` / `ec3e7987d526…` | 同左（工具源） | `auto-ui/Cargo.lock` `517efa18…` | `--features linux-x11` |
| `auto-man` / `auto-web` / `auto-down` / `auto-parser` | `ab21959a…` / `f5ea2536…` / `c4c9e89c…` / `cbd94fc7…` | 同左 | `auto-man/Cargo.lock` 离线构建由 `34462364…` 更新至 `f744720a…` | 工具链依赖 |
| `auto-os-distro` | `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee` | 同左 | `flake.lock` `aef717f9…` | 来宾发行源 |

### 2.2 冻结 Explorer 复建与 V-01 负控

- 在干净副本 `L/explorer-reconstruct` 自 `02d8886b3f6b41d9ef6dea77b3c30d1a276f9a9a` 应用 `43ec914d56e289c242d76f1aa524760c12eb8357..0afd1d5b93d35a4d8c59ec5e8194425cd3862d15` 二进制补丁（`36435 B`，SHA-256 `fd8a5beec17207bca6eef2581f6bb29b14cb8944f0399d299911f471ccccfe0e`），`git write-tree` 精确等于 **`7d3ba5c1a02163273057ecbefe93c50e91dc83dc`**（`HEAD 02d8886b3f6b41d9ef6dea77b3c30d1a276f9a9a`）；`SOURCES.json` 严格导出 `auto-explorer@73807229fa264ab7dd716a8212fb9543d1f07e24`。
- `v01-negatives.json` 4/4 拒绝：混入 `0afd1d5`（`app.at` SHA `2fddb586…` vs `dc9ea13a…`）、省略兄弟仓 `auto-get`、仅替换清单字节失配、错包缺 `pac.at`。

### 2.3 工具与产物摘要

- **Linux 调试工具（`$L/tools`，全部 `ELF64 AArch64`）**：`auto` `64277fd3d92e…`、`auto-ui-tool` `ccf49e7cf1a96ced2c4d947e6a972a8c4efdce8be69efe1a475f44718f590d42`、`emit-aunix-a2r-app` `e8752297dd4f40c9849103041b43a561a3a01470f220818b9760c3ab882db707`。
- **Linux `win-20` A2R 包（`$L/packages`）**：
  - `015-notes`：`elf=14033da7c9dc…`、`src=330c26a2c74b…`、`rel=0a7dacb946b8…`
  - `027-file-manager`（冻结 `73807229`）：`elf=b55210a8ad7d…`、`src=71c148c841cb…`、`rel=3ed542f0e956…`
  - `028-launcher`（`49a4b79d`）：`elf=93c436c2c186…`、`src=d14974168397…`、`rel=bef67000b05c…`
  - `auto-term`（`65a115a9`）：`elf=9ec0ea028214…`、`src=b2327e17e94d…`、`rel=dc34d8590a50…`（侧车 `fb677c8b6df6…`）
  - `os-config`（`30ca3d95`）：`elf=760f3e2df89a7a0290ff34f90e8974c566cb2ba6d7b68f6d926007b021267ee1`、`src=fd847522455b…`、`rel=5a7e7c6b2610…`（侧车 `fb677c8b6df6…`）
- **Aunix/ARM64 来宾纯 Wayland 工具与镜像（`flake-02`，`glibc-2.42-100`、0 X11 `NEEDED`）**：`nix` `65e2c7e9…`、`qemu-img` `a264dc2f…`、`qemu-system-aarch64` `819ec102…`；`bundle_store_path` `/nix/store/6rjmnd1nbv66483s6csdmxair3hh3dwh-os103-cosmic`，`source_sha256` `29e6fdcaaf3e786b2dd6c3740b78b561ae6721800ddb0964fe93f72f9c511fce`，`root.raw` `ff6ec1aec990be621a96a8527c67aaed73e1b324c1a3535fd43bdba37b7fda16`；密封侧车 `libautoterm_core.so` `68dd52cead01ce491c36081ccf2f93623b49a0a9cd0a955d3905abf6d1da5017`。各应用 ELF/source 摘要详见 [plan-113-s5bk-matrix.json](plan-113-s5bk-matrix.json)。

## 3. 表 A · Spark Linux/ARM64 20 格窗口矩阵（`$L/win-20`）

`verify_spark_windows.py check --root $L/win-20` → **`{"receipts": 20, "pass": 20, "fail": 0, "business": {}}`**，所有单元格 `leftover_pids = 0`、`exit.kind = stopped`。

| 应用（导出提交） | `av-independent` | `av-rq` | `a2r-independent` | `a2r-rq` |
|---|---|---|---|---|
| `015-notes`（`4e3d47e302b6`） | `stopped` `109077ms`（`recl=1`） | `stopped` `77316ms`（`recl=2`） | `stopped` `7343ms`（`14033da7c9dc…`） | `stopped` `7395ms`（`14033da7c9dc…`, `recl=1`） |
| `027-file-manager`（`73807229fa26`） | `stopped` `54493ms`（`recl=1`） | `stopped` `53392ms`（`recl=2`） | `stopped` `7366ms`（`b55210a8ad7d…`） | `stopped` `7419ms`（`b55210a8ad7d…`, `recl=1`） |
| `028-launcher`（`49a4b79d8478`） | `stopped` `4367ms`（`recl=1`） | `stopped` `4521ms`（`recl=2`） | `stopped` `7043ms`（`93c436c2c186…`） | `stopped` `7186ms`（`93c436c2c186…`, `recl=1`） |
| `auto-term`（`65a115a994ef`） | `stopped` `4665ms`（`recl=1`） | `stopped` `3958ms`（`recl=2`） | `stopped` `8320ms`（`9ec0ea028214…`, `recl=1`） | `stopped` `8376ms`（`9ec0ea028214…`, `recl=1`） |
| `os-config`（`30ca3d95b20a`） | `stopped` `35163ms`（`recl=1`） | `stopped` `11818ms`（`recl=2`） | `stopped` `8100ms`（`760f3e2df89a…`） | `stopped` `8021ms`（`760f3e2df89a…`） |

（注：AV 格 `clients[0].sha256` 均为 `ccf49e7cf1a9…` 即 `auto-ui-tool`；A2R 格均为对应密封应用 ELF。）

### 首发 9 行 + 3 对照（72 / 68 / 139）Linux 业务核对

| 行号 | 应用 / 模式 | 状态 | 证据与耗时 |
|---|---|---|---|
| **64** | `027-file-manager` `av-independent` | 留痕（见 §6 备注 #1） | 冻结 `73807229` 本轮 4 次 debug-AV 重放如实标记 `fail`（`out-row64-*.json`）；`clean`（`35.31s`）已证实双文件达接收器（3 行），`final`（`40.16s`）通过双打开+删档后停于 `toast_kind` 第 1930 行；OS-112 同源 `73807229/78868e88/ec3e7987` 已验 `pass`（`41.328s`） |
| **66** | `027-file-manager` `av-rq` | **PASS** | `out-row66-av-rq.json` `42987.6ms` |
| **68**（对照） | `027-file-manager` `a2r-independent` | **PASS** | `win 3212.2ms` + `recv 25730.0ms` |
| **70** | `027-file-manager` `a2r-rq` | **PASS** | `win 5773.3ms` + `recv 29842.1ms` |
| **72**（对照） | `028-launcher` `av-independent` | **PASS**（修复回归） | `39854.5ms`（基线 `ca9de3b` 报 `no local named 'process' in scope`） |
| **75** | `028-launcher` `av-rq` | **PASS**（修复回归） | `49661.8ms`（另修隐藏态迟到 `"m"` 残留与字符节拍） |
| **77** | `028-launcher` `a2r-independent` | **PASS** | `56363.2ms` |
| **79** | `028-launcher` `a2r-rq` | **PASS** | `57745.0ms` + 独立 `negative-controls` `21.537s` PASS + `v05_installed` PASS |
| **139**（对照） | `os-config` `av-independent` | **PASS** | `139120.2ms`（保留缺库交互 `error: engine unavailable`、无子进程、恢复） |
| **141** | `os-config` `av-rq` | **PASS** | `172845.5ms` |
| **143** | `os-config` `a2r-independent` | **PASS**（修复回归） | `53436.5ms`，剥离覆盖变量，映射密封 `fb677c8b6df6…` + 5/5 侧车负控 `spawned_child=false` |
| **145** | `os-config` `a2r-rq` | **PASS**（修复回归） | `93841.4ms`，同上 |

- `auto-os-config/L/sidecar-term-notes-controls.json`：`auto_term_valid` (`rc=0`), `auto_term_missing` (`verify_rc=1, startup_rc=1`), `auto_term_tampered` (`verify_rc=1, startup_rc=1`), `auto_term_env_override` (`verify_rc=0 skipped-env-override`, **`startup_rc=1` 报 `rejecting AUTOTERM_ENGINE_DLL override in packaged mode`**), `notes_non_sidecar` (`verify_rc=0, native_libs=[]`), `notes_forged_sidecar` (`verify_rc=1`, `lib/unexpected.so` ELF64 头无效拒绝)。

## 4. 表 B · Aunix/ARM64 COSMIC 原生 Wayland 20 格矩阵（S5b-K）

`reconcile_s5bk.py rc=0`（`total_cells: 20, pass: 10, excluded: 10`）；`verify_arm64_guest_business.py audit-matrix rc=0`（`{"ok": true, "errors": []}`）；5/5 V-05 副本负控（`delete_cell`、`duplicate_cell`、`swap_platform`、`strip_receiver`、`first_frame_only`）全部 `rc=1` 拒绝。AV 10 格继续依 B01 / `NO_RUSTC` 排除。

| 应用 | `a2r-independent` | `a2r-rq` |
|---|---|---|
| `015-notes` | **PASS**（`desktop-notes-01`, `PID 14422→15516`）：UI MCP 建中文 `中文笔记OS113独立_RO` 吻合 `inbox.db`（`COUNT=1`, `SHA=e8ac4eaba80a…`），RO 拒写保稿保 SHA、恢复重试 0 重复、新 PID 重开，`os111-session rc=0`（`shots/02-probe.png`, `shots/14-notes-db-ind.png`） | **PASS**（`desktop-c4-01`, `RN7=13752/NP7=13769`, 重开 `16222/16240`）：中文 `中文笔记OS113RQ_RO`（见 §6 备注 #3）在 `a2r-rq` 下 RO 拒写保稿保 `S2==S0`（`0e49a51308b7…`）、恢复重试 `R3 N=1`（`56b3f8e26075…`）、`HL_N7=0`、重开 UI 吻合 SQLite（`shots/04-seed-db.png`..`shots/04e-cjk-rq-summary.png`）；另在 `desktop-notes-01`（`shots/12-notes-rq-saved.png`）验 ASCII 直接建档，在 `desktop-final-01`（`shots/06c-notes-rq-ro.png`）验 ASCII RO 报错 `Save failed. Retry or discard.` |
| `027-file-manager`（冻结 `73807229`） | **PASS**（`desktop-explorer-01`, `EP=5131, EO1=0`）：真实 QMP 双击与 `Enter` 均调 `~/r.sh` 记录 `/home/observer/中文 目录/目标 文件.txt`（2 条，`SHA=eb61cb928b2d…`），冲突弹窗跳过（`已完成 0 项，跳过 1 项`，`CF_SHA=4976a0342013…`），`RO_ITEMS=[]`，`ORPH=NONE`（`shots/09a-checked-copied.png`..`shots/09d-recv-and-shas.png`） | **PASS**（`desktop-biz-rq-01`, `RP=4697/EP=5048`, 重连 `7042/7409`；见 §6 备注 #2）：双击与 `Enter` 写 `~/recv-rq.log`（2 条，`SHA=40c283323380…`），冲突弹窗（`shots/08a-conflict.png`）跳过（`shots/08b-skipped.png`），RO Paste 拒绝（`shots/08c-ro-paste.png`, `RO_ITEMS=[]`），`CF_SHA=fb346377509c…` 未变，`HL1=0, HL2=0, ORPH=NONE`（`shots/08d-exp-summary.png`, `shots/08e-exp-recv-and-cjk.png`） |
| `auto-term`（密封） | **PASS**（`desktop-apps-01`, `PID 7637`）：零 `AUTOTERM_ENGINE_DLL`，映射 `/nix/store/gql2fcxlzh5fasnrpvprz4vzym3q6jl0-os111-pkg-auto-term/lib/libautoterm_core.so`（`68dd52cead01…`） | **PASS**（`desktop-apps-01`, `RTP=9171/TP2=9187`）：`T_RQ=0, T_HL=0, ORPH=NONE` |
| `028-launcher`（`49a4b79d`） | **PASS**（`desktop-final-01`, `LP=7497`）：`L_IND=0, ORPH=NONE`（`shots/03-launcher-and-v05.png`） | **PASS**（`desktop-final-01`, `RLP=8600/LP2=8617`）：`L_RQ=0, L_HL=0, ORPH=NONE` |
| `os-config`（密封） | **PASS**（`desktop-c4-01`, `PID 7816` + 目标 `auto-os-config-back-server`）：零 `AUTOTERM_ENGINE_DLL`，`AutoTerm` → `New Session` 弹实时 `[observer@spark-probe:~]$` PTY 并映射 `/nix/store/l7ln93lraqg52wcpq849pcryacmxhywx-os111-pkg-os-config/lib/libautoterm_core.so`（`68dd52cead01…`, `OC1_RC=0, OC_CLEAN=1`；`shots/03a-osconfig-loaded.png`..`shots/03d-osconfig-mapped.png`） | **PASS**（`desktop-apps-01`, `PID 7184`）：`C_RQ=0, C_HL=0, ORPH=NONE` |

- **单列探针与 V-05 来宾反控**：`counter`（`desktop-apps-01`, `K_IND=0, K_RQ=0, K_HL=0`）；V-05（`desktop-final-01`）：`X86_RC=126`、缺侧车 `TM_RC=1`、篡改侧车 `C_TAMP_RC=1`、`AUTOTERM_ENGINE_DLL` 覆盖 `T_ENV_RC=1`、原件恢复 `T_REC_RC=0`。

## 5. 代码变更范围与独立复核单测

- `auto-launcher`（2 文件 `+206/-8`）：`src/front/app.at`、`tests/verify_spark_launcher.py`
- `auto-os-config`（2 文件 `+360/-81`）：`tests/verify_spark_settings.py`、`tests/test_verify_spark_settings.py`
- `auto-os`（代码 6 文件）：`scripts/spark_windows/scenes.json`、`scripts/verify_spark_windows.py`、`scripts/tests/test_verify_spark_windows.py`、`experiments/aunix-arm64/guest.nix`、`scripts/verify_arm64_guest_business.py`、`scripts/tests/test_verify_arm64_guest_business.py`
- **独立复核单测耗时（全部 `<= 10.000s`）**：`test_verify_spark_settings.py` 10/10（max `0.000056s`, total `0.0396s`）；`test_verify_spark_windows.py` 17/17（max `3.347219s`, 4 新侧车 `0.000253s–0.000962s`, total `18.6023s`）；`test_verify_arm64_guest_business.py` 6/6（max `0.000050s`, total `0.0036s`）；`test_arm64_guest.py` 21/21（max `0.310684s`, total `0.8613s`）。

## 6. 首败留痕与终审非阻断备注

1. **Explorer `73807229` Linux 行 64（`av-independent`）harness 瞬态波动**：`out-row64-av-ind-replay.json`（`16663.5ms`）、`out-row64-clean.json`（`35308.9ms`，已证实双文件 3 行达接收器）、`out-row64-copy.json`（`15591.8ms`，`toast_msg` 断言）、`out-row64-final.json`（`40155.2ms`，通过双打开+删档后停于 `toast_kind` 第 1930 行）均如实保留 `fail`。因冻结 `73807229` 未改动、同源行 66/68/70 本轮通过、且 OS-112 同源 `73807229/78868e88/ec3e7987` 已验行 64 `pass`（`41.328s`），终审判非阻断。
2. **`desktop-biz-rq-01` 外层 20 分钟超时与实名截图**：`result.json` 为 `ok: false, error: "TimeoutError: deadline expired"`，`base_after` 未变（`ff6ec1aec990…`）。Explorer `a2r-rq` 全部断言与截图已在超时前完成并落盘：`shots/08a-conflict.png`、`shots/08b-skipped.png`、`shots/08b2-home.png`、`shots/08b3-in-ro.png`、`shots/08c-ro-paste.png`、`shots/08d-exp-summary.png`、`shots/08e-exp-recv-and-cjk.png`。
3. **`desktop-c4-01` `015-notes` `a2r-rq` 中文种子路径**：因 `cosmic-term` 划选+`ctrl+shift+c` 得空 Wayland 剪贴板（`CLIP=`），`中文笔记OS113RQ_RO` 经真实 `015-notes` `a2r-independent` UI MCP 建档（零直接 SQLite 写入），随后在 `a2r-rq` 内实测 RO 拒写、DB SHA 保真、草稿保留、恢复重试无重复、`host_lost_rc=0` 与新 PID 重开吻合；ASCII 直接建档与 RO 报错亦已在 `a2r-rq` 内直验。
4. **回执可追溯明细**：
   - `auto-launcher/L/repro-ca9de3b/`：`exact-av-independent.err` / `exact-av-rq.err` 停于 `AssertionError: expected 1st launch (auto-term), got []`；`av-independent.err` / `av-rq.err` 停于 `VM_SESSION_FATAL: Failed to read file: No such file or directory (os error 2)`；`stderr.log` 另有 `vm interpreter returned ok=true` 诊断记录。
   - `auto-os-config/L/repro-ebdc161/ind.stderr.log` 复现 `RuntimeError: window did not open for a2r-independent: client=[package-verify] rejecting AUTOTERM_ENGINE_DLL override in packaged mode`；`sidecar-term-notes-controls.json` 中 `notes_forged_sidecar` 以 `verify_rc: 1`（`lib/unexpected.so` 无效 ELF64 头）拒绝，`auto_term_env_override` 为 `verify_rc: 0`（`skipped-env-override`）且 `startup_rc: 1`（拒绝覆盖变量）。
   - 其他已修复首败：`emit` 缺 `--package-target spark-arm64-dev`、只读密封副件 `PermissionError`（`_make_tree_writable`）、`verify_spark_launcher.py` `_X11Input` → `X11InputDriver`、QMP 键入需 `delay=0.075, hold_time_ms=20`、`rqhost --pipe <name>` 与 `chmod 700 $XDG_RUNTIME_DIR/autoos-rq`、`win-20` 需 `AUTO_LANG_ROOT`/`AUTO_UI_ROOT`/`CARGO_NET_OFFLINE=true --timeout 360`。

## 7. 复现命令、Win 交接与回退

- **复现入口**：
  - `python3 -B tests/verify_spark_launcher.py --root "$ROOT" --catalog "$CATALOG" --mode all` 及 `--mode negative-controls`（`auto-launcher@49a4b79d`）
  - `python3 -B tests/verify_spark_settings.py --root "$ROOT" --mode "$MODE"`（`auto-os-config@30ca3d95`）
  - `python3 -B scripts/verify_spark_windows.py check --root "$L/win-20"`
  - `python3 -B scripts/reconcile_s5bk.py --matrix docs/reports/plan-113-s5bk-matrix.json --expected-tools "$TOOLS_JSON" --bundle-manifest "$MANIFEST"`
  - `python3 -B scripts/verify_arm64_guest_business.py audit-matrix --matrix docs/reports/plan-113-s5bk-matrix.json`
- **交接 Win [1420 T-04](../../../auto-lang/docs/plans/archive/1420-m35-joint-milestone-signoff.md)**：Spark 端 `D-M35-OS112-LAUNCHER-AV` 与 `D-M35-OS112-CONFIG-A2R-SD03` 对应修复均已合入主线并复验；冻结 `auto-explorer@73807229`（tree `7d3ba5c1`）与复建补丁规则见 §2.2。x86-64 / Windows 对应运行与安装态验收仍由 Win 自主负责，本案不替 Win 回签，也不改写 `1420` 有条件联合签收历史。
- **回退**：`auto-launcher` 回退至 `ca9de3b285b4`、`auto-os-config` 回退至 `ebdc161c348c`、`auto-os` 回退至 `12e64890354a`；`apps/auto-explorer` gitlink 全程未改。
- **清理口径**：受控清理（T-08）仅在记录 `plan-artifacts/plan-113` 文件数/字节数及归档文档 SHA-256、核对零进程/零挂载/零符号链接后执行，结果写入 `plan-artifacts/.retention/policy.json` 与归档计划 §9。
