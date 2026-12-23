# [PLAN-112] 交付报告 · M3.5 S5b · Spark Linux 与 Aunix ARM64 首发应用集中复验

- **计划归档**：[112-m35-spark-arm64-joint-revalidation.md](../plans/archive/112-m35-spark-arm64-joint-revalidation.md)（`r1`）
- **独立终审**：[plan-112-review.md](../reviews/plan-112-review.md)（`review_scope: final`，结论：`pass`，0 阻断 / 5 非阻断备注；冻结 `reviewed_commit: a25948ac81698c1c8466d1b3499fdf8545861362`）
- **S5b-K 机读矩阵**：[plan-112-s5bk-matrix.json](plan-112-s5bk-matrix.json)（`reconcile_s5bk.py rc=0`，20 格 = 10 A2R `pass` + 10 AV `excluded`）
- **交付日期**：2026-12-24
- **交接对象**：Win 牵头 [PLAN-1420 T-04](../../../auto-lang/docs/plans/1420-m35-joint-milestone-signoff.md)

## 1. 交付摘要

本案在同一套冻结的 `PLAN-1445` 最终合入源码上，完成五款首发应用（`015-notes`、`027-file-manager`、`auto-term`、`028-launcher`、`os-config`）在 **Spark Linux/ARM64（S5b）** 与 **Spark → Aunix/ARM64 KVM/QEMU COSMIC 原生 Wayland（S5b-K）** 两端的集中复验，另单列 `counter` 探针、`V-05` 坏件拒绝/恢复与 `PLAN-1445` AAC 引用。

- **Spark Linux/ARM64（S5b，`linux-r2`）**：窗口矩阵 **20/20 PASS**；`auto-term` 3/3 × 13 项 `已验` + `verify_term_031` PASS + V-05 侧车 5/5 PASS；`027-file-manager` 首轮 21/23 PASS（`a2r-rq-open` 6/6 连续 PASS；2 项瞬态 AV 首败单次重放均 PASS）；`015-notes` 中文真窗保存/拒写/重试/重开 PASS；`028-launcher` A2R 2/2 + 负控 PASS，**披露既有 AV 回归（OS-105 第 72/75 行）**；`os-config` `backend-only` 与 AV 2/2 PASS，**披露新跨仓回归（OS-105 第 143/145 行，`PLAN-1445 SD-03`）及无环境变量覆盖的密封正例**。
- **Aunix/ARM64 来宾（S5b-K，COSMIC 原生 Wayland）**：20 格 = **10 A2R `pass` + 10 AV `excluded`**（依 B01 / `NO_RUSTC`）；**6/6 应用**（含 `counter` 与密封 `auto-term`、`os-config`）通过 `.sock` RQ 采纳、`first frame`、`HostLost rc=0` 与新 `rqhost` 重连；**闭环 OS-111 遗留缺口 #3（`os-config` 页面内 AutoTerm PTY）**；**V-05 坏件拒绝与恢复全 PASS**（`x86-64 ELF errno 8`、篡改 ELF、密封 `auto-term` 5 步侧车、`os-config` 2 步侧车、`orphans=[]`）；5 轮来宾 `result.json` 均 `ok=true, exit=0` 且只读基盘 `root.raw` SHA-256 不变。
- **对账与反控（V-06）**：`reconcile_s5bk.py rc=0`；7/7 负控 `rc=1` 拒绝；OS-105 台账只读保持 `146 = 48 已验 + 9 首发 [64, 66, 70, 75, 77, 79, 141, 143, 145] + 89 M8 后（82/6/1）`，零交叉。

## 2. 冻结源码、锁文件与工具基准

| 仓库 | 分支 | 采纳提交（`linux-r2` & `nix-apps-01`） | `Cargo.lock` SHA-256 | 说明 |
|---|---|---|---|---|
| `auto-os` | `main` | 基线 `9a1f76e6ccdb19efe99e7941eec910f4a0838ae9` | — | 本案专树 `plan-112-dev` 冻结 `a25948ac8169` |
| `auto-lang` | `master` | `78868e8867fb1dc9bdd90c4bb4f8c2351c3d24bb` | `5808a67e99459d7142c40ace3ca1022b62340841a8e63e108ccb2b872d611c40` | `PLAN-1445` 合入版；之后至 `e5ae770c9` 仅 4 条文档提交 |
| `auto-ui` | `master` | `ec3e7987d526f29f1348ca14fe99b1a96f8a294e` | `517efa18a6f5cd4a912ec4d60fb657d7ebe0ac74794099a6ed0407d2e44d5df2` | 含 `PLAN-288@2585acde` 与 `SD-03` |
| `auto-explorer` | `main` | `73807229fa264ab7dd716a8212fb9543d1f07e24` | — | `PLAN-1445` 交付版（含 `SD-01`） |
| `auto-term` | `main` | `65a115a994ef5a5a55e8d1c25320a3b2ad55e6d8` | `7fc636da91df3a0bcff49b56c0d2698bf6e719a86a358d04776daa6fcdeffb49` | `PLAN-1445` 交付版（含 `SD-02`） |
| `auto-notes` | `main` | `4e3d47e302b674379be4f42e65fd67621f7ecc0d` | — | 未变 |
| `auto-todo` | `main` | `6333ada05566ac695027a28d76051090da1025e6` | — | 兄弟依赖 |
| `auto-launcher` | `main` | `ca9de3b285b454e499910beb668d720cc1779390` | — | AV 第 72/75 行回归所在提交 |
| `auto-os-config` | `main` | `ebdc161c348c80859355389027661557b6699330` | — | A2R 第 143/145 行 `SD-03` 集成回归所在提交 |
| `auto-get` | `main` | `0b49579e97f08d701b21f1f3b40519bd17c5209c` | — | 兄弟依赖 |
| `auto-man` | `master` | `ab21959abd065eac597d798bf482007734f76ced` | `34462364496e39517b567c3dc711233df36900f9d33e9b1dd454aad3d6a414ec` | `auto` CLI |
| `auto-web` | `master` | `f5ea2536d59ec9147fb449eab28cabcbab81c5ae` | `60ecc7e0852c1e8f0fd8ae4c85bee73bca800a6b72d52c441a53e968cd55bd75` | 工具链依赖 |
| `auto-down` | `master` | `c4c9e89cad5e355e86bc1f167b612e75b0823872` | — | 工具链依赖 |
| `auto-parser` | `main` | `cbd94fc77c783c40fb03b61c97592140294377fe` | `e33f47a62a0d4be5f1cfaf0cabdb25ee9507015da83c0143189a8848b6eca640` | 本轮采纳基线（主仓后续升至 `a4b2af14ed12`） |
| `auto-os-distro` | detached | `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee` | `flake.lock` `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba` | 发行源（0 符号链接） |

- **AAC 引用（由 `PLAN-1445` 交付）**：`cargo t auto-test-cases case-pilot` → **44/44 PASS**（`auto-lang@78868e8867fb`，`run-_396emix/results.json`，Driver `8.524s`；详见 [plan-1445.md](../../../auto-lang/docs/reports/plan-1445.md)）。
- **私有来宾运行工具（`expected-tools.json`，与 OS-111 完全一致）**：
  - `nix` `2.18.1`: `65e2c7e929ed43db5398fd7eeb10075ab381c479aa63abee9410dbc62c30d981`
  - `qemu-img` `8.2.2`: `a264dc2fcce08f2ac88bc62756c91421619eb5980c02efe30a32cc3a239752ea`
  - `qemu-system-aarch64` `8.2.2`: `819ec1020c52a5a951f22d3c9ef5bdddef7c0dd61c589dc0fc8edb2ba311bbb2`
- **COSMIC 目标镜像（`nix-apps-01`，`--verify` 通过，46 文件）**：
  - `bundle_store_path`: `/nix/store/y35n64x97pfjpsk8j8kyd6776khqwqlq-os103-cosmic`（预热构建 `230.301s`）
  - `bundle_source_sha256`: `f4f83ee3fccb55d8e2254cf88c3f07b8d3609ea718ea6a37f6621d344fe0d7bd`
  - `root.raw` `SHA-256`: `28c14bbb4fbd6a6822d0e833e973015b478c844e2dded4e397f1e573d1b86c20`
  - Target SDK：`/nix/store/3rzr4d1wjiwhqr5smzbmh814y45dsjdx-os112-target-sdk.json`（`gcc-wrapper-15.3.0`、`glibc-2.42-100`、`openssl-3.6.5` 等 10 库闭包）
- **Linux `linux-r2` 工具（`--features linux-x11`，`85.886s`）**：`auto` `ab6ce7f2…`、`auto-ui-tool` `633560ed…`、`emit-aunix-a2r-app` `12439230…`。

### 目标产物完整摘要（`nix-apps-01/os111-manifest.json`，全部 `ELF64 AArch64`、零 X11 `NEEDED`、Nix `glibc-2.42-100`）

| 产物 | `entry` | `elf_sha256` | `source_sha256` | `release_sha256` |
|---|---|---|---|---|
| `015-notes` | `bin/autonix-015-notes` | `9ed52ce2f39f338283024406a5e8c1cd003473537110e51e62e98e9dcbd4e2fd` | `330c26a2c74ba0dfcaf7cb915911293ad7bd78e154cd35f95bc2887ca4c0fb1d` | `54c5ae26035cb10a18f1fc3d729515200d2aa1aac1c1151613cb187e5bb45d38` |
| `027-file-manager` | `bin/autonix-027-file-manager` | `6bf4967342a443c5dfa49824291bf42eacfa2c77735e5e4df65365e02af08e86` | `71c148c841cbc2fef8b78ff206b945691508bb0b79b0f11ce561bf1aefef3db5` | `a51842b9db1f0ba2bc21c9e85c106d5bed49ac0299835a2d47ebafe7dcd03bc7` |
| `028-launcher` | `bin/autonix-028-launcher` | `75c492348e2c7be6c1023bae617d81cb36ec9f88288a92aac2a55f3f5335a716` | `35aee787b8cd5fffa60fba9760575ec53366fe93ab30c3d5e1296ccc534199aa` | `569dd4a1943016342e02265a5f6d56195f734ae2433176d1d89cd8d93846dac9` |
| `auto-term` | `bin/autonix-auto-term` | `dc13a5caadcc06e23f20cf24b44572872d064b20a808b6ce8561f5a66fc22515` | `b2327e17e94ddc94bb1db065394fbf9a63dca1c9660f44e74871ad6b3229ed1a` | `072cb78d542c508f55453c31f7e2e35946e21b3c7c1111cdd0b2fde01655bd58` |
| `os-config` | `bin/autonix-os-config` | `91b0f7b620d627b6051c6750eeeafe5b4035683a4c9543c33eb8af080e4afda1` | `fd847522455bafad9284a0c731bd541497f05ad576ccdd642a88f24638c6cfa9` | `83853bde5a31e34e2733e56842a9bb2da36aa43615aee6777efb9bbc8bf20be7` |
| `counter` | `bin/autonix-counter` | `f9e377c3943ab7a2c122e98c477e1e108c36ea5d84c368cf019e9b341d6dd7f5` | `c1f155e256dc26a52322994d558421a71bf7d73378aaad137aeaf8d7b1780470` | `2277a35c6b32540cb06da6eb5ed29781060b0c71f182cde93964aa555af88592` |
| `auto-os-config-back-server` | `bin/auto-os-config-back-server` | `6f8e32977a83d59537df3cedd1dbb77f107587554bac4a2365d7b26e165725b7` | `2fb2aaa10fd7e72398061a061db523ab36ae6b204e6772658fb16147a3b45b93` | — |
| `auto-term-sidecar` | `lib/libautoterm_core.so` | `2918e4b7b0d59392a0e46bbd19d82079eb4439c89c55ea53e5658eac50011cb7` | `0028f02c003003d4db60290d81711689ee01954ee117c37ab9edb6a7c12ec3a1` | — |
| `rqhost` | `bin/auto-ui-tool` | `3c273c00cc3480d72da94eea927469630d8256ae403cd2634e8bcd0bf38f2e9b` | `da3fb664c609c3bbeaa91a4214400521a15ca43f84bb28bb70fd33532db4189b` | — |

（`auto-term-sidecar` 同时密封给 `auto-term` 与 `os-config`。独立 Counter 首轮镜像 `/nix/store/jf1ar3xl5fd3lssylp82ihxwsl2girm4-os103-cosmic` `root.raw=ae3b9003…`，ELF `3ca36050…`。）

## 3. 表 A · Spark Linux/ARM64（S5b，`linux-r2`）20 格结果

窗口矩阵 `verify_spark_windows.py check --root $L2/run-20` → **`20/20 PASS`**（`test_verify_spark_windows.py` 13/13 OK `17.999s`；T-02 真实回执负控 5/5 `rc=1`）。业务列与窗口列分列如下：

| 应用 | `av-independent` | `av-rq` | `a2r-independent` | `a2r-rq` |
|---|---|---|---|---|
| `015-notes` | 窗口 PASS；`xdg`/`override` 对照 PASS | 窗口 PASS | 窗口 PASS；中文 `submit` 保存→`0444/0555` 拒写保稿→重试 rev 3→重开读回 PASS | 窗口 PASS；采纳首帧 + `HostLost rc=0` PASS |
| `027-file-manager` | 窗口 PASS；行 64：首败 `av-ind-open-receiver` 瞬态竞态，单次重放 `41.328s` PASS | 窗口 PASS；行 66：`a2r-rq-open` 3/3 PASS；首败 `av-rq-files` 单次重放 `124.661s` PASS | 窗口 PASS；行 68 对照 3/3 PASS | 窗口 PASS；行 70：9/9（含 **`a2r-rq-open` 6/6 连续 `29.03s–29.18s`**）PASS |
| `auto-term` | 窗口 PASS；13/13 `已验`（`28.047s`） | 窗口 PASS；`verify_term_031` PASS（`66.687s`） | 窗口 PASS；13/13 `已验`（`37.520s`）；V-05 侧车 5/5 PASS | 窗口 PASS；13/13 `已验`（`37.538s`） |
| `028-launcher` | 窗口 PASS；**行 72 开放回归**（`19.861s`，`app.at:1861 process.spawn`） | 窗口 PASS；**行 75 开放回归**（`19.583s`，同根因） | 窗口 PASS；行 77 PASS（`54.309s`） | 窗口 PASS；行 79 PASS（`55.295s`）；负控 `18.613s` PASS |
| `os-config` | 窗口 PASS；行 139 PASS（`128.944s`） | 窗口 PASS；行 141 PASS（`166.055s`） | 窗口 PASS；**行 143 开放跨仓回归**（`44.094s`，`SD-03` 拒收 `AUTOTERM_ENGINE_DLL`） | 窗口 PASS；**行 145 开放跨仓回归**（`67.359s`，同根因） |

- **`os-config` `SD-03` 诊断正例**：以 `--native-lib lib/libautoterm_core.so=...` 密封 `os-config`（`elf=ac12938c…`）且**不设 `AUTOTERM_ENGINE_DLL`** 启动，`New Session` 精确映射 `e51535b6…` 并拉起 PTY `[3046263, "/dev/pts/2"]`（`ok=true`）。
- **Linux `linux-r2` A2R 包摘要**：`015-notes` `f833239b…`、`027-file-manager` `c48b3347…`、`auto-term` `a7c35711…`（侧车 `e51535b6…`）、`028-launcher` `1e5fce3d…`、`os-config` `46f731b7…`。

## 4. 表 B · Aunix/ARM64 COSMIC 原生 Wayland（S5b-K）20 格结果

`reconcile_s5bk.py` → `{"counts": {"blocked": 0, "excluded": 10, "fail": 0, "pass": 10, "unverified": 0}, "ok": true, "total_cells": 20}`；`NO_RUSTC`、`cosmic-comp-1.2.0`、`wl_compositor v5`、`xdg_wm_base v7`、`wl_seat v9`。独立 `counter` 单列通过（`desktop-counter-02`，`0→2→0→reopen 0`，`exit=0, boot=8.760s, 657.356s`）。

| 应用 | `av-independent` / `av-rq` | `a2r-independent` | `a2r-rq` |
|---|---|---|---|
| `015-notes` | `excluded`（B01 / `NO_RUSTC`） | `pass`（`pid=2431`, `os111-session rc=0`, `inbox.db schema_v=3`, `ro_sha_same=true`, 重开 `2431→2512`/`2230→2278`；范围注记：480×320 裁切 `+`） | `pass`（`rq1` 采纳+`first frame`+`HostLost rc=0`+`rq2` 重连） |
| `027-file-manager` | `excluded`（B01 / `NO_RUSTC`） | `pass`（`pid=2218`, 全量 `verify_proc ok=true`, 渲染 `中文 目录`/`target`/`ro_dir`, 重开 `2714→2790`；范围注记：MCP 行节点未触发 `xdg-open`） | `pass`（`rq1` 采纳+`first frame`+19 缓存位图+`HostLost rc=0`+`rq2` 重连） |
| `auto-term` | `excluded`（B01 / `NO_RUSTC`） | `pass`（密封包零 `AUTOTERM_ENGINE_DLL`/`LD_LIBRARY_PATH`，`pid=2271`, 全量 `verify_proc ok=true`, 中文空格 CWD `82×20`, 映射 `2918e4b7…`, `/dev/pts/1` 回收 `null`） | `pass`（密封包加载 `2918e4b7…`, `rq1` `rev=26` `HostLost rc=0`+`rq2` 重连） |
| `028-launcher` | `excluded`（B01 / `NO_RUSTC`） | `pass`（`pid=2393`, `os111-session rc=0`, 全量 `verify_proc ok=true`, 点击 `Open launcher` 展开搜索与分类筛选, 重开 `3142→3222`；注记：mock fixture 模式） | `pass`（`rq1` `rev=1` `HostLost rc=0`+`rq2` 重连） |
| `os-config` | `excluded`（B01 / `NO_RUSTC`） | `pass`（**闭环缺口 #3**：密封包零覆盖变量+目标 `auto-os-config-back-server`, `pid=2331`, `07-progress.png` 切 `"低"`, `root_b` 未改, 页面内 AutoTerm `New Session` 映射 `2918e4b7…`+`OS112_CFG_OK`+`stty 24 80→30 100`+`Close` 回收 `null`） | `pass`（密封包+目标服务, `rq1` `rev=2` `HostLost rc=0`+`rq2` 重连） |

- **V-05 来宾坏件拒绝与恢复（`desktop-apps-04`，`v05=true, orphans=[]`）**：`x86-64 ELF errno 8`、篡改 `counter` ELF SHA 失配、密封 `auto-term` 5 步侧车（good → tampered `rc=1` → missing `rc=1` → `AUTOTERM_ENGINE_DLL` `rc=1` → restore）、密封 `os-config` 2 步侧车（tampered `rc=1`、`AUTOTERM_ENGINE_DLL` `rc=1`）。
- **5 轮来宾基盘不变与耗时**：`desktop-counter-02`（`8.76s / 657.36s`, `ae3b9003…`）、`desktop-apps-01`（`14.94s / 862.01s`, `28c14bbb…`）、`desktop-apps-02`（`13.60s / 464.29s`, `28c14bbb…`）、`desktop-apps-03`（`12.23s / 466.88s`, `28c14bbb…`）、`desktop-apps-04`（`11.46s / 291.67s`, `28c14bbb…`），全部 `ok=true, exit=0`。
- **V-06 反控**：`missing_cell`、`duplicate_cell`、`swapped_tool_sha`、`swapped_elf_sha`、`swapped_sidecar_sha`、`swapped_host_xvfb_evidence`、`missing_business_summary` **7/7 拒绝 `rc=1`**。

## 5. 首败、复审备注与窄窗视觉观察

- **首败留痕**：(1) T-02 `028-launcher --emitter auto` 所有权失败后显式改 `rust-ui`；(2) T-04 `auto-term` 三窗首败（`fish` `$status` 与默认 `10:close`）已最小修复；(3) T-04 Explorer 2 项瞬态 AV 首败单次重放均 PASS；(4) 来宾 `desktop-apps-01` 未密封 `package-manifest.json` 及 `rq_sock` 缺 `.sock` 后缀，已于 `apps-02` 修正；(5) `apps-02` `verify_proc` 截断 `readelf -l`/`ss -xHnp`（非阻断备注 #1），已于 `apps-03` 全量修正复验；(6) `desktop-apps-03` `run_v05` 路径笔误已于 `apps-04` 修正并通过。
- **复审非阻断备注对齐**：`015-notes` 未在 `apps-03` 重跑全量 `verify_proc`（已有 `apps-01/02` `os111-session rc=0` 与多轮重开/拒写）；`os-config` 来宾 `saved_transparency` 在脚本解析为 `null`（仅宣称 UI 切至 `"低"` 截图证据，不声称落盘读回）；`015-notes`/`027-file-manager` 矩阵中的 `biz-notes`/`biz-explorer` 仅作范围注记；引导器 `result.json` 默认 `desktop_interaction: unverified`，交互以 `apps-02/03/04-summary.json` 与截图为准。
- **原生 480×320 窄窗与对比度观察**：`015-notes` 右侧 `+` 裁切、`027-file-manager` 底栏 `10 个项目` 与 `类型` 轻微重叠、`028-launcher` 右侧 fixture 文案竖向折行、`os-config` 深色主题 `AutoTerm` 页 `New Session`/`Interrupt`/`Resize` 浅底浅字对比度偏低。

## 6. 交接 `PLAN-1420 T-04` 的未决项与限制

| 类别 | 项 | 责任方 | 证据与复现入口 |
|---|---|---|---|
| **跨仓开放回归** | `028-launcher` AV（OS-105 第 72/75 行） | `auto-launcher` | `auto-launcher@ca9de3b` `src/front/app.at:1861` 调用 `process.spawn(...)`（AV 缺 `process` 绑定） |
| **跨仓开放回归** | `os-config` A2R（OS-105 第 143/145 行，`PLAN-1445 SD-03`） | `auto-os-config` / 制包链 | 未改动的 `auto-os-config@ebdc161` `verify_spark_settings.py` 传入 `AUTOTERM_ENGINE_DLL` 被 `engine.rs:906` 拒收；随包密封 `--native-lib` 且去环境变量可直通（已在 Linux 探针与来宾 `desktop-apps-03` 证实） |
| **来宾范围注记** | `015-notes` 中文编辑保存与 `027-file-manager` MCP 行 `xdg-open` | 后续来宾自动化 / UI 适配 | `015-notes` 首帧 `+` 在 480×320 裁切；`027-file-manager` 行节点 MCP 未发 `xdg-open`。业务语义已由同版 Spark Linux `$L2` 实证 |
| **视觉债务** | 480×320 窄窗裁切/重叠与深色模式按钮对比度 | `015-notes` / `027-file-manager` / `028-launcher` / `os-config` | 见 §5，截图位于归档前 `desktop-apps-01/03` |
| **范围外保留** | OS-105 非首发 89 行（82 未验 / 6 失败 / 1 阻塞） | M8 后排期 | 只读 `plan-105-spark-ledger.json`，零交叉 |

本案不改写 `plan-105`、`plan-110`、`plan-111` 任何历史结论，无 SD 项，无 `.autoos/specs.json` 写入，未触碰脏主检出 `/home/zpm/autostack/auto-os` 与 `/home/zpm/autostack/auto-ui`（`spark-desktop-parity`）。
