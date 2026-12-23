# PLAN-111 交付报告 · M3.5 S5b-K · Spark 到 Aunix ARM64 交叉制备与首发来宾集中验收

- **计划**：[PLAN-111](../plans/archive/111-m35-aunix-arm64-first-apps.md)（r1，`status: archived`）
- **独立复审**：[plan-111-review.md](../reviews/plan-111-review.md)（`review_scope: final`，终审 `pass`，`8ba420d`；首审 `7233e77` 检出 `F-1`/`F-2` 并于 `14c5d2e` 修复复审闭合）
- **结构化回执**：[plan-111-s5bk-matrix.json](plan-111-s5bk-matrix.json)（`auto-os/s5bk-matrix/1`，`total_cells=20`，`pass=10`，`excluded=10`，`fail/blocked/unverified=0`）
- **基线与交付**：基线 `auto-os/main` `cb5f2459338b2b7ee1bcb0700e14e160f531ed66`；`auto-os-distro` 只读固定 `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`；`nixpkgs` 锁 `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`；构建输出 `/nix/store/zp9mmw1g3a2f01zcbkl90g87f0a673sh-os103-cosmic`（`source_sha256` `48d3efe59440bf9507bea1666f526b9b47fb24134d2a74d875aa3f9566bd323f`，`root.raw` `c7f7be031a4d0f42270a053d4e68740fecf66e0d97acbeb0776941912157bde5`）。

## 1. 结论摘要

从 Spark Linux/ARM64 为 Aunix/ARM64 交叉制备的五款首发 A2R 目标包及配套服务/侧车，在真实 KVM/QEMU COSMIC Wayland 来宾（无网络、无宿主目录共享、无全局加载器改动、无来宾内 `rustc`/`cargo`）中全部通过装载、Wayland 会话核验、退出与恢复验证。**本报告不宣称正式 Aunix/ARM64 发行**，x86-64 安装验收与 OS-099 合同保持不变；S5b-K 结果按路线交接 `PLAN-1420` 单独核验。

## 2. 三方交叉制备来源对照

| 构建形态 | 构建机与工具链 | `PT_INTERP` | 绑定与装载实测 |
|---|---|---|---|
| 宿主原生开发包（`spark-arm64-dev`，T-02） | Spark Ubuntu `rustc 1.100.1` + 宿主 cc/glibc | `/lib/ld-linux-aarch64.so.1` | 直启退 `101`（`NoWaylandLib`），仅补 Wayland 退 `101`（`XKBNotFound`），需进程级 `NIX_LD_LIBRARY_PATH` |
| Spark → Aunix/ARM64 目标编译（T-03/04） | Spark `rustc 1.100.1` + 锁定 NixOS 26.05 `gcc-wrapper-15.3.0`/`glibc-2.42-100`/`openssl-3.6.5` 等 10 库 | `/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib/ld-linux-aarch64.so.1` | `DT_RUNPATH` 绑齐 10 库；双新写层无包装直接原生启动并完成交互与重开 |
| 来宾内编译 | 无（来宾不安装 `rustc`/`cargo`） | — | 禁止且不可达（`comp.txt: NO_RUSTC`） |

干净源码快照（`$P/src-t04/SOURCES.txt`，0 符号链接）：`auto-notes@4e3d47e302b6`、`auto-explorer@ab06af1e6d68`、`auto-term@80aabc183585`（含 `e9f63d0` 修复 `OS110-TERM-EXPLICIT-CWD`）、`auto-launcher@ca9de3b285b4`、`auto-os-config@ebdc161c348c`、`auto-ui@41c61091516c`（含 `PLAN-287` 修复 `OS110-RUST-UI-CODEGEN`）、`auto-lang@b41a10923e1d`、`auto-parser@62b8d20c26d4`、`auto-web@f5ea2536d59e`、`auto-down@c4c9e89cad5e`、`auto-man@fab61ef855f3`、`auto-get@0b49579e97f0`、`auto-todo@6333ada05566`。

## 3. Counter 探针（单列）

| 探针 | 轮次 / `boot_id` | ELF SHA-256 | 结果 |
|---|---|---|---|
| `spark-arm64-dev` 基准 | `desktop-counter-01` | `a14a3f4b...` | `raw2`=`101 NoWaylandLib`、`wonly`=`101 XKBNotFound`；进程级闭包适配后 `c1` `0→1→2→0`、`c2` 重开、`c3` `os103-session rc=0`、`WAYLAND_DEBUG` 闭环 |
| 无包装目标包（新写层 1） | `desktop-apps-01` / `02c1a3bd...` / `ee27259a-...` | `e5a05336...` | PID `3590`，零包装/零 `NIX_LD_LIBRARY_PATH`，`os111-session rc=0`，双向 `wayland-1` ESTAB `20665 ↔ 17895`，`GONE` |
| 无包装目标包（新写层 2） | `desktop-apps-02` / `94c7ccea...` / `44968301-...` | `e5a05336...` | PID `23327` MCP `0→1→2→0`、`os111-session rc=0`，重开新 PID `23408` `Counter: 0` |
| RQ 重连（`r4`） | `desktop-apps-02` | `e5a05336...` | PID `24451`，`os111-session rc=0`（`r4.sock`） |

## 4. 首发五款 20 格矩阵汇总

| 应用 | AV 独立窗 | AV RQ | A2R 独立窗（`a2r-independent`） | A2R RQ（`a2r-rq`） |
|---|---|---|---|---|
| `015-notes`（`eec17534...`） | `excluded`（B01 开发轨 / `NO_RUSTC`） | `excluded`（B01 / `av -q` 拒） | `pass`（PID `23451→23574`，`schema_v=3`、`0555`/`0444` 报 `second_writer` 且库 SHA 不变） | `pass`（PID `24232`，`r1`/`r3` `rc=0`，`revision 备忘录 1`，4 bitmaps） |
| `027-file-manager`（`39b4c139...`） | `excluded`（B01 / `NO_RUSTC`） | `excluded`（B01 / `av -q` 拒） | `pass`（PID `18092→18174`，`booted=true`、`list_phase=ready`、`中文目录`/`示例文档.txt`、`0555` 只读可见） | `pass`（PID `24272`，`r1`/`r3` `rc=0`，`revision 文件管理器 1..4`，16 bitmaps） |
| `auto-term`（`9e439e7a...` + `1bafedf0...`） | `excluded`（B01 / `NO_RUSTC`） | `excluded`（B01 / `av -q` 拒） | `pass`（PID `23788→23871`，`libautoterm_core.so` 映射、`AUTOTERM_CWD`、`sleep 30→^C→exit 37`、缺侧车报错） | `pass`（PID `24312`，`r1`/`r3` `rc=0`，`libautoterm_core.so` 映射，`82x23` PTY `biz-08.png`） |
| `028-launcher`（`3ebf5321...`） | `excluded`（B01 / `NO_RUSTC`） | `excluded`（B01 / `av -q` 拒） | `pass`（PID `18219`，`1 / 1 apps` 拒坏项、`Enter` 触发 `launch_seq=1` 写 `lau.rcpt`，重开 `23925→24004`） | `pass`（PID `24356`，`r1`/`r3` `rc=0`，`p` `1 / 1` 拒坏项 `biz-09.png`，末窗退出自动回收宿主） |
| `os-config`（`265493fc...` + `:17901` `93c709e8...` + `939f2d90...`） | `excluded`（B01 / `NO_RUSTC`） | `excluded`（B01 / `av -q` 拒） | `pass`（PID `24057→24141`，9 模块、HTTP 400、PUT 200 读回 `top` + `.bak` + `cfg-b` 隔离、`0555` HTTP 400、`biz-05.png`） | `pass`（PID `18347`，活 `:17901` + `r5` `rc=0`，9 模块 `b3-05.png`，`HostLost revision=36` 干净退出） |

## 5. V-05 坏件拒绝、恢复、对账与耗时

- **坏件反控与恢复**：合成 x86-64 ELF（`e_machine=62`）内核拒 `errno 8`；篡改 ARM64 Counter 摘要失配且拒 `errno 8`；缺失 `libautoterm_core.so` 明确报错（`ns.err` + `biz-13.png`）；恢复良包 `e5a05336...` 校验与 MCP 通过；`rq` 断连触发 `HostLost`（`EOF_GONE`）并在 `r2`/`r4` 成功重连；末窗关闭后 `rqhost` 退出且 `cfg-rq` 拒回退独立窗（`Connection refused`）；`orphans=[]`。
- **对账校验**：`python3 -B scripts/reconcile_s5bk.py --matrix docs/reports/plan-111-s5bk-matrix.json --expected-tools "$P/expected-tools.json" --bundle-manifest "$P/nix-apps-01/os111-manifest.json"` → `ok: true`、`total_cells: 20`、`pass: 10`、`excluded: 10`。全部反例（篡改工具摘要、缺格、x86-64 替换、`ssh` 来源、旧错 `auto-term` `source_sha256`、缺显式平台字段、错侧车/服务摘要、外来 `amd64`/`xvfb` 标记）均 `rc=1` 拒绝。
- **专测回归**：`test_arm64_guest.py` 21/21 通过，0 失败 / 0 错误 / 0 跳过，总墙钟 `0.9501s`，单条最长 `0.3035s`（≤10s）。
- **关键耗时**：`nix-probe-01` 续下构建 `1272.341s`，`boot-probe-01` 三启 `6.225～6.342s`；`nix-counter-01` `cosmic` `1534.066s`；目标 SDK 实现 `11s`；多应用 `cosmic` 构建 `212.114s`；三轮多应用来宾启动 `15.373s` / `14.004s` / `14.899s`，峰值 RSS `5.57～5.67 GiB`，基盘 `c7f7be03...` 全程未变。

## 6. 限制与范围注记（交接 `PLAN-1420`）

1. `015-notes` 来宾内自动化点击 `New note` 时脚本选择器返回 `null`（`ids=[null,null,textarea]`），未在来宾完成中文新增保存→重开读回（SQLite 初始化与只读保稿已实证，中文编辑由 Spark `OS-110` 覆盖）。
2. `027-file-manager` 来宾内单击行未触发双击 `xdg-open`（`xdg.log` 空，双击打开与复制冲突由 `Explorer-018` 覆盖）。
3. `os-config` 内嵌 AutoTerm PTY 未在设置页面内单测（独立 `auto-term` 进程已实证 `libautoterm_core.so` 与 `82x22`/`82x23` PTY）。
4. `b3-05.png` 显示 `os-config` 在 `rqhost` 默认窄窗 `480x320` 下存在标签竖排换行（与 `OS-109` 既有现象一致，非本案回归）。
5. `desktop-apps-*/result.json` 中的 `desktop_interaction: "unverified"` 为 `probe_arm64_guest.py` 自动化探针固定默认值；真实交互判定以 `os111-session.sh`、`proof-t04-*` 原始日志和截图为准。
6. `OS103-ARM64-LOADER` 更新见 [DEBTS.md](../plans/DEBTS.md)：目标编译闭包方案已双新写层实证，但尚未纳入正式 ARM64 发行配置，故暂保留待正式发行接入后关闭。

## 7. 清理回执

- **删除范围**：`/home/zpm/autostack/plan-artifacts/plan-111`（含 `r1` 私有 Ubuntu 工具、只读 `auto-os-distro@1097f41c`、`root-nix`、`target-*`、来宾写层与日志；不跟随符号链接）。
- **统计与时间**：`2026-12-23T17:38:23+08:00`，删除 `290,165` 个文件、`111,091,412,846` 逻辑字节、`39,310` 条 Nix store 符号链接，耗时 `17.812s`，零残留 `plan-111` 进程。
- **登记更新**：`/home/zpm/autostack/plan-artifacts/.retention/policy.json` 已更新为 `status: "deleted"`（`archived_commit: b629a2b1716cbbebd77ca61f5d5414f382090f3f`，`holds: []`）。
- **关键文档归档前摘要**：归档计划 `a8fc7d66667dbaae14ab0b06d45f601ef0fea8fb263023fae4b545191f0ea817`；复审 `18daf7c991bdd6bfdf6d50477ec3c045ec8d8484a0634bf9d8d295e888586c92`；报告（预清理）`31a494721d3d5d3caf4ce0c4b28afb962d22b9ff6aed00d697fad071eb45a622`；矩阵 `ad4378de85ad38bc2f5af3d96b49a0f9f10d426faf3dc64f0f717238eb489d32`。
- **专树与分支**：已通过零符号链接校验并随后移除 `/home/zpm/.codex/worktrees/os-111/auto-os`、删除已合入分支 `codex/os-111`、清理空父目录 `/home/zpm/.codex/worktrees/os-111`。主检出 `/home/zpm/autostack/auto-os`（`spark-desktop-parity`）未触碰。
