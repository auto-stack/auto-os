# PLAN-111 r1 · Spark 到 Aunix ARM64 交叉制备与首发来宾集中验收最终复审

2026-12-23 · `review_scope: final` · `outcome: pass`（定向复审关闭 F-1 / F-2；首轮 `36503fe` 为 `needs_fix`，见 §7）

- **复审人身份与独立性**：独立复审会话（Antigravity subagent，只读核查代码、单测、对账脚本、原始证据目录与关键截图），未参与 T-01～T-05 实施。复审限制：未重启 KVM/COSMIC 来宾虚拟机，来宾图形行为基于原始日志、状态快照、QMP 记录与逐帧截图独立交叉核验。
- **工作树与分支**：`/home/zpm/.codex/worktrees/os-111/auto-os`，分支 `codex/os-111`
- **基线（base）**：`cb5f2459338b2b7ee1bcb0700e14e160f531ed66`（`auto-os/main`）
- **首轮冻结待审提交（历史）**：`36503fe331851999c1c248fb02ce0c7d166c2a10`（`36503fe`，裁定 `needs_fix`，记录提交 `7233e77`）
- **最终通过提交（`reviewed_commit`）**：`14c5d2e0fbaf55cbefcdd75b05993bce9ba642a1`（`14c5d2e`，修复 F-1 / F-2）
- **私有证据目录**：`/home/zpm/autostack/plan-artifacts/plan-111/auto-os/r1`（只读核查）
- **计划基准**：`PLAN-111 r1`（`docs/plans/111-m35-aunix-arm64-first-apps.md` §5～§8），9 个变更文件（`+965 / -22`）。

## 1. 结论摘要

**最终裁定：`pass`（绑定 `reviewed_commit` `14c5d2e`，保留 **S-1** 非阻断范围与交接注记）。**

首轮（`36503fe`，记录于 `7233e77`）检出的 **F-1**（`auto-term` `source_sha256` 转录失配）与 **F-2**（`scripts/reconcile_s5bk.py` 校验缺口）已在 `14c5d2e` 中完整修复并独立复验通过。交叉制备链路、KVM/COSMIC Wayland 三轮实测、坏件拒绝、RQ 断连/重连、专测计时（21/21，最长 `0.3035s` ≤ 10s）、`--bundle-manifest` 全量摘要交叉校验及关键来宾截图均独立核实成立。以下 §2～§6 保留首轮核验记录与历史发现，§7 记录 `14c5d2e` 定向复审结果与最终通过结论。

## 2. 依赖与只读输入核对

| 输入 | 核验值 | 结果 |
|---|---|---|
| `auto-os-distro` HEAD / status | `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`，`status` 空 | 一致 |
| `flake.nix` SHA-256 | `f3f05634382076d9ab8735a59f75f3207c0604e444a839d99a16740b8a064317` | 一致 |
| `flake.lock` SHA-256 | `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba` | 一致 |
| `modules/desktop-cosmic.nix` SHA-256 | `72ffa04ee1f41c405c43a5f33814f69b41b0862e24b1ff1b7b7d1c1c5b353ef8` | 一致 |
| `expected-tools.json` vs 矩阵 `tool_sha256` | `nix` `65e2c7e9...`、`qemu-img` `a264dc2f...`、`qemu-system-aarch64` `819ec102...` | `tools_equal: True` |
| `nix-apps-01.json` | `source_sha256` `48d3efe59440bf9507bea1666f526b9b47fb24134d2a74d875aa3f9566bd323f`，48 文件 | 一致 |
| 专树护栏 | 0 符号链接（排除 `.git`）；`.autoos/specs.json` 未改动；`git diff` 无临时口令/秘密泄漏 | 通过 |

## 3. 验收标准与原始证据映射

| 条件 | 独立核验内容与原始路径 | 判定 |
|---|---|---|
| AC-01 · V-01～03 | `tools-check/result.json`（`ok=true`, `kvm_access=true`, `gtk=true`, 4 项 virtio 设备 `true`）；`boot-probe-01/result.json`（`ok=true`, `base_eq=true`, `cold`/`reopen`/`fresh` 三启 `exit=0`、`prev` 为 `empty`/`069c7580...`/`empty`、三不同 `boot_id`）；`desktop-counter-01/result.json`（`ok=true`, `exit=0`, `guest-shutdown`, `boot_s=7.260`, `peak_rss_kib=3561892`, `base_after == hashes.root.raw` `9c287245...`）；`nix-apps-01/os111-manifest.json` 全部 10 件为 `spark-to-aunix-arm64-target`、`aarch64-unknown-linux-gnu`，可执行件 `PT_INTERP` 均指向 Nix `glibc-2.42-100/lib/ld-linux-aarch64.so.1`；`prepare_arm64_guest.py` 强化校验逻辑审查通过；`guest.nix` 仅在 `/etc/os111/bin/` 做每包闭包包装，不改全局加载器。 | 成立 |
| AC-02 · V-04 | 三轮多应用来宾 `desktop-apps-01`/`02`/`03` 的 `result.json` 均为 `ok=true`、`exit=0`、`guest-shutdown`、`base_after == hashes.root.raw`（`c7f7be03...`）：`apps-01` `boot_s=15.373`/`rss=5946100 KiB`，`apps-02` `boot_s=14.004`/`rss=5902328 KiB`，`apps-03` `boot_s=14.899`/`rss=5841148 KiB`。`comp.txt` 实证 `NO_RUSTC`；`raw103.err` 实证 `NoWaylandLib`；`term-i-s.txt`/`term-rq.s.txt` 实证 `AArch64`、Nix `glibc-2.42-100`、`libautoterm_core.so` 映射、双向 `wayland-1` `ESTAB` 与 `r3.sock`；`proof-t04-02/proof2/summary.json`、`notesro.out`（`second_writer`）、`mods.json`（9 模块）、`cfg1.snap`、`ctr1.s.rc`（`0`）、`ps-end.txt`（无残留）；`proof-t04-03/proof3/summary3.json`、`e1.st`/`e2.st`（`2 个项目`/`1 个项目`、`中文目录`）、`l1.st`（`1 / 1 apps`、`launch_seq: 1`）、`lau.rcpt`、`cfgrq.err`/`out`（`exit=HostLost revision=36`）；关键截图 `05b-autoterm-exit37.png`、`biz-05.png`、`biz-09.png`、`b3-05.png`、`biz-13.png` 均确认为真实 COSMIC Wayland 客体帧。10 个 AV 格依 B01 与 `NO_RUSTC` 标 `excluded`；`015-notes` 与 `027-file-manager` 的来宾内子项差额已如实记录于矩阵 `business_summary`（详见 **S-1**）。 | 成立（带 **S-1** 范围注记） |
| AC-03 · V-05 | `proof-t04-02/proof2/summary.json`：`bad.x64=8`（`ENOEXEC`）、`tamp_rc="errno:8"`、`tamp_diff=true`、`ns=true`、`rest=true`；`ns.err` 实证缺失侧车报错 `[term-engine] cannot load /home/observer/work2/bad/miss.so`；`biz-13.png` 界面可见失败提示；`proof-t04-02/proof2/cfg-rq.err` 实证 `r3` 自退出后拒回退（`Connection refused (os error 111)`）；`proof-t04-01/proof/cfg-rq.out`（`HostLost revision=24`）与 `proof-t04-03/proof3/cfgrq.out`（`HostLost revision=36`）实证断连退出与无孤儿。对账脚本 `reconcile_s5bk.py` 拒绝篡改工具摘要、缺格、x86-64 替换、`ssh` 来源。**但矩阵 JSON 内 `auto-term` 的 `source_sha256` 错误（见 F-1）**。 | **不通过（F-1）** |
| AC-04 | 独立复核代码 diff、单测计时、对账正反控、原始日志与截图；检出 F-1 阻塞项与 F-2 改进项。 | `needs_fix` |

## 4. 本轮实测命令与耗时（无编译、无 VM 启动）

| 命令 / 检查范围 | 结果与计数 | 准备/构建 | 发现 | 执行 | 清理 | 总墙钟 |
|---|---|---|---|---|---|---|
| `python3 -B` 计时包装运行 `unittest discover -s tests -p test_arm64_guest.py` | 21/21 通过，0 失败 / 0 错误 / 0 跳过 | 0s（纯 Python，无构建） | 未单列 | 0.8415s | 含于用例 | 0.8415s |
| `scripts/reconcile_s5bk.py` 正例 + 4 反例（临时目录） | 正例 `ok=true`（`total_cells=20`, `pass=10`, `excluded=10`）；4 反例全 `rc=1` | 0s | — | <0.2s | 自动删除临时目录 | <0.5s |
| `os111-manifest.json` / `t04-apps-manifest.json` / `package-manifest.json` vs `plan-111-s5bk-matrix.json` 摘要核对 | **18/20 字段一致，2 处失配（`auto-term` 两格 `source_sha256`）** | 0s | — | <0.2s | — | <0.2s |
| 关键 PNG 视觉核查（5 张） | 全部确认为真实 COSMIC Wayland 客体帧 | 0s | — | 只读查看 | — | — |

新增/修改单测逐条耗时（门禁 `<= 10.000s`，全部通过）：

| 用例 ID | 断言要点 | 配置 | 耗时 (s) | 门禁 |
|---|---|---|---:|---|
| `test_arm64_guest.MultiAppManifest.test_valid_and_negative_controls` | 多包清单正例 + 错架构 / 篡改摘要 / 缺库 / 缺侧车 / 跨应用凭据拒绝 | Python `3.12 -B` | 0.0121 | Pass |
| `test_arm64_guest.Paths.test_custom_scope_validation` | `ARM64_GUEST_SCOPE` 越界与符号链接拒绝 | Python `3.12 -B` | 0.0005 | Pass |
| `test_arm64_guest.ReconcileS5bK.test_valid_and_rejections` | S5b-K 对账正例 + 工具篡改 / 缺格 / x86-64 替换 / 无 Wayland / `ssh` 拒绝 | Python `3.12 -B` | 0.0006 | Pass |
| 其余 18 条既有回归用例 | 最慢 `Handshake.test_stalled_peer` | Python `3.12 -B` | 0.3030（max） | Pass |

独立复核对账脚本反例原始输出（均返回 `rc=1`）：
- `NEG1_TAMPER_TOOL`: `tool_sha256 mismatch`
- `NEG2_OMIT_CELL`: `missing cells: [('os-config', 'a2r-rq')]`
- `NEG3_X86_SUB`: `substituted platform receipt for ('015-notes', 'a2r-independent'): aunix-arm64-kvm/x86_64/cosmic-wayland`
- `NEG4_SSH_KIND`: `forbidden evidence source_kind for ('015-notes', 'a2r-independent'): ssh`

无隐式构建、无日常 `--release` 构建路径。

## 5. 发现项（Findings）

### F-1（Blocking · AC-03 / §6 / AC-04）：`plan-111-s5bk-matrix.json` 中 `auto-term` 的 `source_sha256` 与实际装配清单失配

- **违反条款**：§6「工具、源码、依赖锁、包、实际加载件均记录完整提交或摘要」、AC-03「S5b-K 回执可复核」。
- **相关路径**：
  - `docs/reports/plan-111-s5bk-matrix.json` L164（`auto-term` / `a2r-independent`）与 L182（`auto-term` / `a2r-rq`）
  - 权威来源：`$P/nix-apps-01/os111-manifest.json` L131、`$P/t04-apps-manifest.json` L136、`$P/candidates-t04/pkgs/auto-term/package-manifest.json`
- **复现输入与期望/实际**：
  - 实际（矩阵 JSON）：`"236c294aafcd3087d323338e89e2e161d240343ad018f5c714d3d19cb96c60a7"`
  - 期望（三份清单完全一致）：`"236c294ac5909541d79eb15317b9de024d57d183f91a276954998a1de929c5da"`
  - 说明：仅前 8 位十六进制（`236c294a`）相同，其余系转录错误；`auto-term` 的 `elf_sha256`（`9e439e7a...`）与 `sidecar_sha256`（`1bafedf0...`）均正确匹配。其余四款应用及 `os-config` 服务/侧车摘要全部核对无误。
- **最小修复与复验**：修正矩阵 JSON L164、L182 为 `236c294ac5909541d79eb15317b9de024d57d183f91a276954998a1de929c5da`，重跑 `reconcile_s5bk.py` 及与 `os111-manifest.json` 的逐字段一致性核对。**无需重跑来宾虚拟机。**

### F-2（Should-fix · 脚本健壮性，建议随 F-1 一并收口）：`scripts/reconcile_s5bk.py` 校验缺口

- **相关路径**：`scripts/reconcile_s5bk.py` L14、L53-55、L56-58、L72。
- **具体问题**：
  1. L53-55 `for bad in FORBIDDEN_TOKENS:` 循环未使用循环变量 `bad`，仅检查 `cell.get("platform_override")`；
  2. L56-58 对缺失的 `platform` / `arch` / `session` 给出合法默认值，而非在 `pass` 格上强制显式存在；
  3. L72 自由文本检查仅覆盖 `("x86_64", "x86-64", "windows-x64")`，未涵盖 `FORBIDDEN_TOKENS` 中其余词项；
  4. 未提供可选的 `--bundle-manifest`（`os111-manifest.json`）交叉核对，导致 F-1 未被自动拦截。
- **最小修复建议**：清理死循环、对 `pass` 格强制校验 `platform`/`arch`/`session` 字段存在且匹配、支持 `--bundle-manifest` 校验 `elf_sha256`/`source_sha256`/`sidecar_sha256`/`service_elf_sha256`，并补一条失配单测。

### S-1（非阻断 · 范围与交接注记，须保留于 SD-01 与 `plan-111.md`）

1. **V-04 诚实子项差额**：
   - `015-notes` `a2r-independent`：SQLite `inbox.db` 初始化、`0555`/`0444` 只读触发 `storage_error (second_writer)` 且库摘要不变、重开新 PID `23574` 已在来宾实证；但 `biz3.py` 选择器未命中 `New note`，**来宾内中文新增保存→重开读回未执行**（中文编辑保稿由 Spark `OS-110` 覆盖）。
   - `027-file-manager` `a2r-independent`：真实目录 `/home/observer/work3/exp`（`2 个项目`、`中文目录`）与只读 `0555` `中文目录`（`1 个项目`、`示例文档.txt`）、重开新 PID 已在来宾实证；但单击未触发双击 `xdg-open`（`xdg.log` 空），**双击打开与复制冲突未在来宾内执行**（由 `Explorer-018` 覆盖）。
   - `os-config` `a2r-independent`：后端 `:17901` 9 模块、无效 JSON 400、合法 PUT 200 读回 `top` + `.bak` + 双根隔离 + 只读 400 + 9 模块渲染与重开已实证；**设置页内嵌 AutoTerm PTY 未在来宾内单独触发**（PTY 本身已由 `auto-term` 独立窗与 RQ 实证）。
2. **`b3-05.png` 布局观察**：`os-config` 在 `r5` RQ 窄默认窗下「主题 / 主色调 / 窗口透明度」标签竖排折叠，与既有 `OS-109` 观察一致（功能与 9 模块加载正常），建议在交付报告如实注记。
3. **`result.json` `desktop_interaction` 字段语义**：`desktop-apps-01/02/03` 的 `result.json` 保留 `desktop_interaction: "unverified"`，系 `probe_arm64_guest.py` 串口探针自身不观测 GUI 交互所致；实际 Wayland 会话与交互证据位于 `proof-t04-*` 与 `shots-t04-*`，应在报告中明确映射，避免读者误解。

## 6. 规范增量（SD-01）与待关闭门

- **SD-01 核对**：由 T-07（merge）同步更新 `docs/guides/aunix-arm64-kvm.md`、`docs/specs/release/m35-linux-product-inventory.md`（扩展平台证据段并保留 ARM64 实验边界与 x86-64 安装验收合同）及 `docs/plans/DEBTS.md` 中 `OS103-ARM64-LOADER` 实际状态。本轮未修改任何规范正文或 `.autoos/specs.json`。
- **首轮下一步（已完成）**：重开 T-05 修复 F-1 / F-2 → 已于 `14c5d2e` 完成，定向复审见 §7。

## 7. 定向复审（`7233e77..14c5d2e`）· 最终通过

- **复审范围与提交**：`git diff 7233e77..14c5d2e`（仅涉及 `docs/reports/plan-111-s5bk-matrix.json`、`scripts/reconcile_s5bk.py`、`tests/test_arm64_guest.py`、`docs/plans/111-m35-aunix-arm64-first-apps.md`）；0 符号链接，`.autoos/specs.json` 未改动，无临时口令泄漏。
- **F-1 关闭核验**：矩阵 JSON L164、L182 的 `auto-term` `source_sha256` 均已精确修正为 `236c294ac5909541d79eb15317b9de024d57d183f91a276954998a1de929c5da`，与 `$P/nix-apps-01/os111-manifest.json` 逐字段对齐；未改动其余格与证据正文。
- **F-2 关闭核验**：`scripts/reconcile_s5bk.py` 已清除死循环、对 `pass` 格强制显式校验 `platform`/`arch`/`session`、扩展 `FORBIDDEN_EVIDENCE_MARKERS`（含 `amd64`/`xvfb`/`weston`），并新增 `--bundle-manifest` 交叉校验 `elf_sha256`/`source_sha256`/`service_elf_sha256`/`sidecar_sha256`；`tests/test_arm64_guest.py` 新增相应断言。
- **独立复跑命令与结果**：

| 命令 / 检查范围 | 结果与计数 | 准备/构建 | 发现 | 执行 | 清理 | 总墙钟 |
|---|---|---|---|---|---|---|
| `python3 -B` 计时包装运行 `unittest discover -s tests -p test_arm64_guest.py` | 21/21 通过，0 失败 / 0 错误 / 0 跳过（`ReconcileS5bK.test_valid_and_rejections` `0.0025s`，最慢 `Handshake.test_stalled_peer` `0.3035s` ≤ 10s） | 0s | 未单列 | 0.9501s | 含于用例 | 0.9501s |
| `reconcile_s5bk.py --expected-tools "$P/expected-tools.json" --bundle-manifest "$P/nix-apps-01/os111-manifest.json"` | 正例 `ok: true`, `total_cells: 20`, `pass: 10`, `excluded: 10`, `fail/blocked/unverified: 0` | 0s | — | <0.2s | — | <0.2s |
| 负例 `$P/reconcile-neg/bad-src-sha.json` + 5 个独立临时反例 | 6/6 全被拒（`rc=1`）：`bad-src-sha.json` / `REPLAY_F1_OLD_SRC_SHA`（`source_sha256 mismatch vs bundle manifest`）、`OMIT_PLATFORM`（`substituted platform receipt`）、`BAD_SIDECAR_SHA`（`sidecar_sha256 mismatch vs bundle manifest`）、`BAD_SERVICE_SHA`（`service_elf_sha256 mismatch vs bundle manifest`）、`FOREIGN_AMD64_MARKER`（`foreign evidence marker amd64`） | 0s | — | <0.3s | 自动删除临时文件 | <0.5s |

- **最终映射与下一步**：AC-01～AC-04 全部满足（`outcome: pass`，绑定 `14c5d2e`），`status: reviewed`、`current_step: 6`，交 **T-07（merge）** 完成冻结差额复核、SD-01 落地、`docs/reports/plan-111.md`（含 **S-1** 注记）、`PLAN-1420` 交接、归档与 `wt-guard` 清理。
