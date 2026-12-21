# PLAN-105 · M3.5 S5b · Spark 首发验证与后续应用分批对账

[计划](../plans/archive/105-m35-spark-apps-acceptance.md) · [独立终审](../reviews/plan-105.md)（Round 2 **`pass`**） · **已归档（6/6，`archived`）**（2026-12-21；按用户 A1/A2 裁定在 Spark 已验范围内收口，不推送远端；台账绑定 `auto-os@09a90ca`）。

本案只记录 **Spark 开发机（ARM64、X11）** 的结果。x64 命令行、Windows 原生和 x64 Wayland 四列不由本案签收，分别由 [OS-102](../plans/archive/102-m35-aunix-wayland-acceptance.md) 和 [UI-278](../../../auto-ui/docs/plans/archive/278-m35-windows-ui-desktop-acceptance.md) 在各自采用版本上复验。机器可读台账为 [plan-105-spark-ledger.json](plan-105-spark-ledger.json)，由 `scripts/m35_spark_ledger.py check` 对照重建清单校验；台账绑定清单的登记、pin 与场景，不绑定本机来源状态。

## 1. 来源、入口与依赖（V-01）

r2 V-01 初次核对基于 AutoOS `050f4388f30a6c1f34707b20d107221c54195fc9`；r5/r6/r7 台账与 `inv-r5` 绑定 `09a90ca8188110ce11389f715ca0488a2a4f85bb`（`changed_entries: {}`）。专树 `~/.codex/worktrees/os-105/auto-os`，分支 `codex/os-105`。材料登记在 `~/autostack/plan-artifacts/plan-105/auto-os/`，原始日志不入库。

| 检查 | 结果 | 耗时 |
|---|---|---|
| `test_m35_linux_inventory.py` | 9/9 通过 | 3.587 秒 |
| HEAD 轮 build → 快照重放 → verify → diff | 四步退出 0；29 入口、28 产品、5 首发；来源 已核入口 21、未检出 2、来源冲突 6；重放三件逐字节一致，diff 无差别 | build 0.47 秒，其余各不足 0.5 秒 |
| 冻结 `5b82222d965a` 正式报告复算 | 在独立检出中 build、verify、快照重放、diff 全部退出 0；Markdown 与入库报告逐字节一致（SHA-256 `115f57338769b4bf372800203435718b240c988c7391f6578eee59fede424eaa`），十项输入摘要全部吻合 | build 0.13 秒 |
| 篡改负控 | 伪造通过、删行、双计、别名代签四个受控副本均被 verify 拒绝（`reconstruction mismatch`，退出 1）；未篡改副本退出 0 | — |

对当前主检出直接以 `--revision 5b82222d` 复算会被工具拒绝（`unfrozen input host/desktop/src/ace_host.rs`）：`ace_host.rs` 与 `linux_pkg.rs` 在该提交之后已变更。这是工具按设计工作，正式报告须在对应提交的检出中复算。

**来源冲突 6 项**均为开发 clone 的 HEAD 领先 OS pin，容器检出与 pin 一致。计划登记的五个采用提交都是当前 clone HEAD 的祖先。

| 入口 | OS pin | 采用提交 | clone HEAD | 归档计划与处置 |
|---|---|---|---|---|
| `015-notes` | `78d2b4a77a` | `d58f3bcb68e` | `380ee2567b` | [NOTES-010](../../../auto-notes/docs/plans/archived/010-m3-notes-installed-recovery.md)（已归档 6/6）；`d58f3bc..380ee25` 仅测试/文档 |
| `027-file-manager` | `47d26b49eb` | `b88dcdd1e4c` | `b88dcdd1e4` | [EXPLORER-009](../../../auto-explorer/docs/plans/archive/009-m3-explorer-a2r-file-flows.md)（已归档 6/6）；零差额 |
| `auto-term` | `a6a554bbc1` | `485e7fa364d`（AV）/ `6d964c2dff3`（A2R） | `485e7fa364` | [TERM-031](../../../auto-term/docs/plans/archived/031-m3-terminal-installed-shell.md)（已归档 6/6）；**r6 已在 Spark 复验 `485e7fa` core/PTY/`$SHELL` 回落与 `verify_term_031.py` V-01..04（`so 0a3a2334`）**，仅 A2R 包未重封；Aunix B08-A r2 已过 |
| `028-launcher` | `7d20c1e886` | `a75bb87ead8` | `a75bb87ead` | [LAUNCHER-005](../../../auto-launcher/docs/plans/archive/005-m3-launcher-activation-and-refresh.md)（已归档 6/6，基于已合入 `auto-ui@d613af87`）；零差额 |
| `os-config` | `1afc7198ae` | `d5523a69ab9` | `d5523a69ab` | [CONFIG-018](../../../auto-os-config/docs/plans/archive/018-m3-settings-persistence-and-pty.md)（已归档 6/6）；零差额 |
| `auto-get` | `d601ef964c` | `d601ef964c` | `0b49579e97f` | 仅测试（`0b49579`）；维持 pin |

其余 17 个容器入口的检出等于 pin，`jade-garden` 的兄弟仓等于 `48cd962fbd`，`039-syslog` 为 OS 内置树 `9030a88dee`。`auto-musk`、`jade-edit` 两处开发 clone 缺失，保持未验。未登记候选为零，生态候选为 auto-edit、auto-shell。

**工具身份。** `auto-ui-tool`（`ddc7d19fedd4`）与 `emit-aunix-a2r-app`（`e458dfb070c6`）构建于 09:15，早于 UI-283～285 在 18:09 合入主线，其二进制无法绑定到具体源码修订。Explorer-008 的证据用的是同一枚 `ddc7d19f`；Notes、LAUNCHER-004、OS-017 的证据绑定在 `6d54b3283a` 一代，UI-285 的离线构建用 `0f120813f237`。执行期间 `auto-lang` 与 `auto-ui` 的 HEAD 持续移动（观察到 `00145dec1b`→`c46cdb411f`、`8d42e2d4df`→`5b22f275c8`），各次探针记录当次 HEAD。

## 2. 首发五款 20 格（V-02）

每格对应清单登记的承诺场景。产品报告已验的格位按其版本计入；“窗口启动与退出”单列，不以它预填承诺场景通过。

| 入口 | AV 独立窗 | AV RQ | A2R 独立窗 | A2R RQ | 未闭事项与责任 |
|---|---|---|---|---|---|
| `015-notes` | 已验 | 已验 | 已验 | 已验 | [NOTES-010](../../../auto-notes/docs/reports/plan-010.md) 已归档 6/6（四格真窗 + 无头 10/10）；Aunix 安装态交 `C03-A`/`OS-107` |
| `auto-term` | 已验 | 已验 | 已验 | 已验 | [TERM-031](../../../auto-term/docs/reports/plan-031.md) 已归档 6/6；r6 已在 Spark 复验 `485e7fa` core/PTY/`$SHELL` 回落与 AV（`so 0a3a2334`），仅 A2R 包未重封 |
| `027-file-manager` | 生命周期已验；ACE “打开”未接线 | 生命周期已验；缺 `auto` CLI 未跑 RQ 业务 | **已验**（14 项 + 205 + 下载） | 生命周期已验；仅 `rq-probe` 新建文件夹 | [EXPLORER-009](../../../auto-explorer/docs/reports/plan-009.md) 已归档 6/6（ELF `d0bbd61b`）；Linux 开发包 `a2r-open` 仅提示，其余 RQ/安装态交 `C04-A` |
| `028-launcher` | **已验**（真实 `ui-desktop` `ok`→`focus` + XDG） | 生命周期已验；`host_receipt_wired=false` | 生命周期已验；`host_receipt_wired=false` | 生命周期已验；`host_receipt_wired=false` | [LAUNCHER-005](../../../auto-launcher/docs/reports/plan-005.md) 已归档 6/6（基于已合入 `auto-ui@d613af87`，ELF `8e8120a7`）；在线卸载刷新与目录传参交 `C06-A`/`OS-108` |
| `os-config` | **已验** | 生命周期已验；未在 RQ 窗内驱动 | 生命周期已验；未在 A2R 窗内驱动 | 生命周期已验；未在 A2R 窗内驱动 | [CONFIG-018](../../../auto-os-config/docs/reports/plan-018.md) 已归档 6/6（`Xvfb :23` 五模式 + V-04 PTY，ELF `9ce3b1a0`）；安装态交 `C07-A`/`OS-108` |

**身份核对。** Notes 与 AutoTerm 的八格分别由 NOTES-009（`d58f3bc`，测试 `46658d9`）和 TERM-029（`0c649c0`，物理 X11 的 E3 对应版本）在采用提交上交出，逐格含中文保存或真实 PTY 交互、故障与恢复、退出和清场。另三款的 AV 六格由各产品报告交出，证据只覆盖窗口生命周期：Launcher 独立窗内仅脚本 `Open` 与 `SetQ`，Config 两格只核窗口、daemon 启停与端口释放，Explorer 独立窗的 v01～v05 覆盖复制、冲突、拒写恢复与重开。三款的承诺场景经 host-integration、backend-only 或 ace_acceptance 验证，未在真窗内执行，台账如实记为未验。

**三款 A2R 六格真窗（用户授权本案代做）。** 以 `emit-aunix-a2r-app` 发射、`cargo build --offline --locked` 构建、`strip --strip-debug`、`finalize`、`verify` 封装出 `spark-arm64-dev` 开发包，再以 `launch-dev` 在解锁的 X11 上实跑独立窗与 RQ。六格都开了真窗、RQ 宿主报首帧并被采纳、监听回收、无残留进程。各格只覆盖构建、安装（开发包封装与校验）、启动与退出；承诺场景没有在 A2R 窗口内执行。脚本驱动通道 `AUTO_UI_SCRIPT` 只在 AV 轨的运行通道里，A2R 生成的二进制不支持，在 A2R 窗口内执行承诺场景需要产品侧或 UI 侧新增测试通道。

| 入口 | 采用提交 | 工具（`auto-ui`） | 独立窗 | RQ | ELF SHA-256 |
|---|---|---|---|---|---|
| `028-launcher` | `326fd8b3b6a` | `a084f29692` | `0x6000004`，7049 毫秒 | `0x6000004`，6666 毫秒 | `549427711214f438…` |
| `os-config` | `ffb8f9ba9e1` | `a084f29692` | `0x6000004`，6694 毫秒 | `0x6200004`，6730 毫秒 | `de8c47cc19efcbca…` |
| `027-file-manager` | `9324b65a046` | `fc1a162248` | `0x6000004`，6726 毫秒 | `0x6000004`，6890 毫秒 | `e5139a89ac2b8c1d…` |

构建条件：三款都按采用提交 `git archive` 导出，依赖当刻的主检出 `auto-ui` `a084f29692`、`auto-lang` `0942221597`。发射出的 `Cargo.lock` 是 `auto-ui` 的整份工作区锁，独立 crate 的依赖图是它的子集，`--locked` 直接被拒；离线重解析只裁掉未用到的包（Explorer 1102 → 808，另加生成的 crate 自身），版本与来源不变，随后以 `--offline --locked` 构建。Explorer 的 `pac.at` 依赖兄弟仓 `../auto-get/src/front/components`，需按 `0b49579e97f` 导出；Launcher 与 Config 的源码摘要与 UI-285 记录一致（`4ecf2e7b…`、`c1f39e59…`）。

**绑定修订的工具重跑。** 从 `auto-ui a084f29692`（含 UI-285）带 `linux-x11` 特性构建 `auto-ui-tool`（`d3d7c5d51848`）与 `emit-aunix-a2r-app`（`8702d11ea6b1`），92 秒。用它重跑：Explorer v01～v05 5/5（17～46 秒各格）、Config `ace_acceptance` 4/4（15.986 秒，真窗 `0x2600004`）、Launcher `ace_acceptance` 7/7（42.968 秒，真窗 `0x2600004`）。三款的 AV 独立窗生命周期重跑被验证器的登录检查拒绝：`/usr/lib/xorg/Xorg (deleted)`，系统在会话运行期间升级了 Xorg，运行中进程的可执行文件已被替换；这两格的生命周期证据仍来自未绑定修订的 `ddc7d19fedd4`。

**新增跨仓回归（auto-ui）。** 同一份 Explorer 源码，用 `auto-ui` 主线 `a084f29692` 构建的工具发射后编译失败（11 个错误，全部是 `__at_idx` 参数 `(ix) as i64` 里 `ix` 被推成 `serde_json::Value`），用 `fc1a162248` 的工具则生成代码与 UI-285 记录逐字节一致（`6c265a88…`、`7ae08c78…`）并 0 错误通过。两者之间只有 TERM-030 的两个编译器提交 `bc918b21`、`2533efae`（改 `__at_num` 包装）。Explorer 的 A2R 包因此用 `fc1a162248` 的工具构建；责任方 auto-ui（TERM-030），复验条件是主线工具重新发射 Explorer 得到 0 错误。

**本案重验（工具 `ddc7d19fedd4`，X11 会话 `9776` 解锁）。** Config `backend-only` 在采用提交 `ffb8f9b` 上重跑通过（双根隔离、并发合并、4×HTTP 400、同 UID `0o555` 拒写、损坏恢复、`.bak` 失败与提交分离、端口释放）；后端按 `ffb8f9b` 导出并以语言仓 `0942221597` 镜像离线构建 22.32 秒。三款的 AV 独立窗随工具漂移重跑：Explorer 窗口 `0x8800004`、退出 0、`av_tick_status=ok`；Launcher 窗口 `0x6000004`；Config 窗口 `0x7200004`、daemon `-15`、端口释放。Explorer 的真窗业务脚本 v01～v05 也随工具漂移重跑：v02～v05 通过（冲突拒绝与恢复、`0o555` 拒写恢复与符号链接删除守卫、205 项复制对账与重开、缺下载服务降级）；v01（中文路径、大小写、搜索、增删改移与重开）三跑两过，首跑在重命名移动后的文件对账处失败，复跑通过，属脚本时序偶发，交 auto-explorer 复核。Config 的 `ace_acceptance` 4/4 在真窗（采样到 `0x3400004`）重跑通过，覆盖修改保存、重启回读、坏输入拒绝并保持原设置，其 AV 独立窗的承诺场景据此记为已验。Launcher 的 `ace_acceptance` 7/7 在真窗（`0x3400004`、`0x4400004`）重跑通过，覆盖搜索启动、坏入口拒绝与不重复启动；“回车聚焦”只经宿主通道验证，承诺仍未闭。两款 RQ 窗口仍只覆盖生命周期。AV-RQ 需要 `auto` CLI，本机主检出没有该二进制，未重跑。

## 3. 后续 23 款分批（V-03）

统一探针按 pin 用 `git archive` 导出源码，在隔离的 HOME、XDG、TMPDIR 与 `CARGO_TARGET_DIR` 下以 `auto-ui-tool --internal-vm-exec-ace` 启动，查找属于客户端进程树的 X11 窗口，再核进程树回收。`api: rust` 的应用由工具在启动时构建合并后端，探针为此保留本机的 rustup 与 cargo 目录。探针只覆盖构建、启动与退出，不触及业务。执行时 `auto-ui` 为 `a084f29692`、`auto-lang` 为 `0942221597`，各入口的入口文件 SHA-256 与清单一致。

| 入口 | 结果 | 首窗（毫秒） | 耗时（秒） | 批次 |
|---|---|---|---|---|
| `011-calculator` | 通过 | 2696 | 3.7 | 工具 |
| `012-clock` | 通过 | 2441 | 3.4 | 工具 |
| `013-todo` | 通过 | 106849 | 107.8 | 编辑阅读 |
| `014-weather` | 通过 | 10036 | 11.0 | 工具 |
| `016-calendar` | **失败** | 无窗口 | 63.8 | 编辑阅读 |
| `017-chat` | 通过 | 48674 | 49.7 | 其他 |
| `018-book-reader` | 通过 | 133866 | 134.9 | 编辑阅读 |
| `020-music-player` | 通过 | 6630 | 7.6 | 媒体 |
| `023-realworld` | 通过 | 61373 | 62.4 | 编辑阅读 |
| `024-charts` | 通过 | 9386 | 10.4 | 工具 |
| `025-sys-monitor` | 通过 | 6212 | 7.4 | 工具 |
| `026-database` | 通过 | 51193 | 52.2 | 工具 |
| `029-photo-gallery` | 通过 | 47547 | 48.5 | 媒体 |
| `030-video-player` | 通过 | 3508 | 4.5 | 媒体 |
| `031-paint` | 通过 | 2085 | 3.1 | 媒体 |
| `036-tetris` | 通过 | 47894 | 49.1 | 其他 |
| `037-klondike` | 通过 | 4186 | 5.2 | 其他 |
| `038-minesweeper` | 通过 | 1890 | 2.9 | 其他 |
| `039-syslog` | 通过 | 2162 | 3.2 | 工具 |
| `auto-get` | 通过 | 4049 | 5.2 | 工具 |
| `jade-garden` | 通过 | 1921 | 2.9 | 编辑阅读 |
| `auto-musk`、`jade-edit` | 未执行 | — | — | 其他、编辑阅读 |
| `auto-scape` | 未执行 | — | — | 其他 |

- **新增缺陷（r6 更正）**　`016-calendar`：r2/r5 旧探针因未同时导出兄弟依赖 `apps/auto-todo/src/front/components`（`workitemsfp 0.2.0`，`@6333ada0`）而误报 `source.module-missing: unknown module workitemsfp.fp_schedule_tasks_panel`。r6 补齐该兄弟目录后（私有 `Xvfb :27`，`AUTO_UI_ENGINE=ace`），模块解析与合并后端构建均成功（`auto-calendar-d7eb0148-back`，`42.36s`，59 warnings / 0 errors），随后暴露真实运行期失败：`VM_SESSION_FATAL: ace node desktop app lane: widget entry d___age_p_hidden_session_entry_58 did not succeed: Trap { kind: ListIndex, span: Some(SpanInfo { func: 2, start: 163, end: 196 }) }`（`rc=1`，`63.98s`，无窗口）。责任仓 `auto-calendar` / `auto-ui`（ACE）；复验条件是修复 `ListIndex` 陷阱后连同 `workitemsfp` 兄弟目录重跑探针，并执行“新增事件、切换月份、重开核事件”。
- **慢启动**　首窗超过 45 秒的 8 款都带 Rust 后端，时间主要是启动时的后端构建；首跑 90 秒超时内未见窗口的 `013-todo`、`018-book-reader`、`026-database` 在 200 秒超时下通过。启动耗时是否可接受由各产品仓裁定。
- **范围**　上述统一探针通过只表示进程、窗口与退出；r7 已在 §3.1 对全部 21 个已检出后续入口补跑永久 `tests/ace_acceptance.py` 行为套件（完整承诺通过 4、子集通过保持 `未验` 10、失败 6、离线阻塞 1），五个批次诚实保持 `partial`。RQ 与 A2R 窗口在后续 23 款中尚未执行。
- `039-syslog` 独立成窗只说明入口可启动；它依赖桌面宿主注入日志，业务需在桌面宿主内验证。

### 3.1 四批次 21 入口 `tests/ace_acceptance.py` 行为验证（r7）

按用户 2026-12-21 A1 裁定，在私有 `Xvfb :28`（`auto-ui-tool` `ddc7d19fedd4`，隔离 `HOME`/`XDG_*`/`XDG_RUNTIME_DIR`/`TMPDIR` 与共享 `CARGO_TARGET_DIR`）对全部 21 个已检出后续入口实跑永久 `tests/ace_acceptance.py`（未改任何产品代码，全部检出 `dirty_changed=False`）。

| 批次 | 入口 | `ace_acceptance.py` | 耗时 | 台账判定 | 实测摘要与未闭项 |
|---|---|---|---|---|---|
| 编辑阅读 | `013-todo` | **4/4 PASS**（热缓存重试） | 466.7s | **已验** | CRUD + 重启持久化、空值/`write_fail`、v1 迁移、vm 拒绝全过（冷编译首跑 420s 超时） |
| 编辑阅读 | `016-calendar` | **3/4 PASS / 1 FAIL** | 121.9s | **失败** | `test_leap_day_cross_month_and_event_crud_persistence`：`rev=2` 但标题 `'Leap Planning' != 'Leap Planning Updated'`；另 r6 独立探针无 `AUTO_CALENDAR_DATA` 报 `Trap { kind: ListIndex }` |
| 编辑阅读 | `018-book-reader` | **2/2 PASS** | 98.5s | 未验 | 仅覆盖种子书库冷启/缓存与 vm 拒绝；未覆盖导入、搜索、翻页、重开与坏文件 |
| 编辑阅读 | `023-realworld` | **3/3 PASS** | 44.7s | 未验 | 仅覆盖冷启导航、双实例隔离、vm 拒绝；未覆盖编辑草稿与提交失败恢复 |
| 编辑阅读 | `jade-garden` | 未跑（构建退出 101） | — | **阻塞** | `jade-garden-back` `--offline` 缺 Spark crates.io 缓存中的 `serde_yaml` |
| 媒体 | `020-music-player` | **1/4 PASS / 3 FAIL** | 24.3s | **失败** | 已传 `AUTO_MPV_LIB=/lib/aarch64-linux-gnu/libmpv.so.2` 与 `XDG_RUNTIME_DIR`；真实播放/切歌/坏文件均 0 `libmpv` 引擎创建，仅 vm 拒绝通过 |
| 媒体 | `029-photo-gallery` | **5/5 PASS** | 62.5s | **已验** | 坏 PNG 恢复、浏览切图、收藏/相册/子目录、空/缺目录、重开缩放、隔离、vm 拒绝全过 |
| 媒体 | `030-video-player` | **4/9 PASS / 5 FAIL** | 40.2s | **失败** | 空目录、双实例存储、关窗重开、vm 拒绝通过；5 项真实 `mpv` 解码/EOF/坏流/双进程隔离未建引擎或 `st_duration=0.0` |
| 媒体 | `031-paint` | **5/5 PASS** | 28.0s | 未验 | 画笔/撤销重做/清空、读写与坏快照恢复、空路径守卫与异步 SVG 导出、隔离、vm 拒绝通过；尚未显式测 OS 只读目录写入失败保留画布 |
| 工具 | `011-calculator` | **15/15 PASS** | 20.9s | **已验** | T1–T10（含除零错误与清空恢复）、科学/进制、双实例隔离、关窗重开、vm 拒绝全过 |
| 工具 | `012-clock` | **1/4 PASS / 3 FAIL** | 7.4s | **失败** | 陈旧断言 `expected engine=='av', got 'package'`；只读 `package` 探针仍 1/4（`empty states in session #0`，仍读旧 `states`） |
| 工具 | `014-weather` | **4/5 PASS / 1 SKIP** | 19.9s | 未验 | `test_01..04` 通过；`test_05_concurrent_search_keeps_newest_results` `skipped ('requires live geocoding')`（`OK (skipped=1)`）；联网查询与断网恢复重试未执行 |
| 工具 | `024-charts` | **3/4 PASS / 1 FAIL** | 46.4s | **失败** | `test_01_boot_sample_and_chart_type_switching` 报 2 条 `ace.desktop.widget-event-stale: child instance is no longer mounted`；CSV/隔离/vm 拒绝通过 |
| 工具 | `025-sys-monitor` | **4/4 PASS** | 23.0s | 未验 | 快照/启停、标签/速率持久化、隔离、vm 拒绝通过；缺显式拒绝态与关闭后停采断言 |
| 工具 | `026-database` | **4/4 PASS** | 44.7s | 未验 | SQLite 结构/只读查询、缺库与写 SQL 守卫、隔离、vm 拒绝通过；缺真实读写与事务回滚 |
| 工具 | `039-syslog` | **5/5 PASS** | 8.7s | 未验 | 初始化/演示行、筛选搜索启停、宿主快照恢复与尾部保留、隔离、vm 拒绝通过；宿主注入与关窗停采待宿主内验 |
| 工具 | `auto-get` | **3/4 PASS / 1 FAIL** | 93.5s | **失败** | 独立仓 `downloads-service`（与 pin 仅差 `tests/test_hosting.py`）+ `AUTO_BIN` + `python` 垫片；`test_01/02/04` 通过，`test_03` `c01..c03` 通过、`c04` 缺 `gen/front/vue/src/lib/api.ts`；子模块 `Cargo.toml` 引用 `../auto-lang` |
| 其他 | `017-chat` | **3/3 PASS** | 20.5s | 未验 | 启动/注册校验、进入聊天、vm 拒绝通过；缺消息收发、离线提示与重连去重 |
| 其他 | `036-tetris` | **4/4 PASS** | 26.1s | 未验 | 启动/移动/旋转/下落/失焦自动暂停、预置最高分读取、隔离、vm 拒绝通过；未覆盖 `TogglePause` 恢复与重新开局 |
| 其他 | `037-klondike` | **4/4 PASS** | 9.6s | 未验 | 冷启/换肤、抽牌/撤销/新局、隔离、vm 拒绝通过；未覆盖牌堆间移牌与非法移动拒绝 |
| 其他 | `038-minesweeper` | **9/9 PASS** | 10.2s | **已验** | 洪泛、标记与非法操作、触雷重开、确定性胜利、难度、双实例隔离、关窗重开、vm 拒绝全过 |

未纳入本轮：`auto-musk`、`jade-edit`（本机无开发仓检出），`auto-scape`（原生进程专项）。

## 4. 分平台差异与未闭项（V-04）

独立复算：入口 29、产品 28、首发 5、后续 23（24 入口，AutoJade 的 `jade-edit` 与 `jade-garden` 各留一行）。

| 平台 | 候选版本 | 与 Spark 的来源差额 | 状态 |
|---|---|---|---|
| Spark ARM64 X11 | 上表采用提交 | — | 首发已收编（§2）；21 入口四批次行为实跑见 §3.1（r7） |
| Aunix x64 命令行 / Wayland | [OS-102](../plans/archive/102-m35-aunix-wayland-acceptance.md) 执行中 1/11 | `B08-A` r2 已通（`auto-term@485e7fa` + `auto-ui@dacbe4d7d`），V-09 1040/1041/1398/1403/1405 通过，H4 A-badB-A-validB-A 演练通过；W3b 键草案 **30 通过 / 90 受阻** | 现场推进中 |
| Windows 原生 | [1401](../../../auto-lang/docs/plans/1401-m35-windows-milestone-signoff.md) / [UI-278](../../../auto-ui/docs/plans/archive/278-m35-windows-ui-desktop-acceptance.md) | `1399`（W1）、`1400`（W2）、`UI-278`（W3a，含 T-11 桌面外壳修复）**均已归档**；`1401`（W4）**12/12 外部阻断清零**（94 通过 / 1 已批准不适用 / 0 失败 / 179 待验） | 分线收口中 |
| Spark ARM64 来宾（`S5b-K`） | [OS-103](../plans/archive/103-m35-aunix-arm64-kvm-feasibility.md) 环境基准 | 见下 §4.1 | **未验 / blocked**（多应用打包与 VT8 登录未授） |

### 4.1 `S5b-K`（Spark KVM/QEMU Aunix/ARM64 来宾）基线与适用性

- **环境基准**：[OS-103 交付报告](plan-103-delivery.md)（`auto-os@3896073`、`auto-os-distro@1097f41c`）已验证 K/N/D/P 四层（Spark `/dev/kvm` 可读写，私有 Ubuntu 工具集 + `bwrap`，COSMIC 1.2.0 + `llvmpipe` 软件渲染，`Counter` 进程级补 `wayland`/`libxkbcommon` 搜索路径冷启通过；债务见 `OS103-ARM64-LOADER`）。
- **x86-64 专属 / 不适用条目与缺件**：`software/catalog.nix` 默认 `linux-x86_64`、`vmware-guest`、`Calamares` 属 x86-64 发行链路；`auto-scape` 为原生进程专项；`auto-musk`、`jade-edit` 缺开发仓检出；`016-calendar` 运行期 `Trap { kind: ListIndex }`（r6 补齐 `workitemsfp` 后复现）。
- **当前状态**：`S5b-K` 多应用来宾验证（除 `OS-103` Counter 环境基准外）保持 **`未验 / blocked`**，待 `experiments/aunix-arm64/guest.nix` 扩展多应用打包与交互式 VT8/greeter 登录授权后执行；不以 Spark 宿主 X11 或 `OS-103` Counter 替代。

**交 W4 与 S5d 的未闭项。** 按计划 r2 分工，未收到对端回执不阻断 Spark 本机复审与归档；以下各项保留作下游/责任仓跟踪。

| 事项 | 责任 | 复验条件 |
|---|---|---|
| Launcher 回车聚焦，以及三款 RQ、A2R 窗口内的承诺场景 | LAUNCHER-005、EXPLORER-009、CONFIG-018 | 在真窗内执行清单登记的承诺场景 |
| 主线工具发射 Explorer 编译失败 | auto-ui（TERM-030） | `bc918b21`、`2533efae` 之后主线工具重新发射 Explorer 为 0 错误 |
| Explorer ACE 轨“打开” | auto-explorer | 决定是否在 ACE 轨接线；接线后复验 |
| Explorer `v01` 真窗脚本时序偶发 | auto-explorer | 旧工具下三跑两过、新工具下一跑通过；稳定复现后修正脚本或应用时序 |
| AutoTerm PTY 源码差额 | TERM-031 | r6 已复验 `485e7fa` core/PTY/`$SHELL`/AV；仅余 A2R 包重封（如需） |
| `016-calendar` 更新标题失败与运行期 `ListIndex` 陷阱 | auto-calendar / auto-ui（ACE） | 修复 `ace_acceptance.py` 标题更新失败（疑似 `type:0:48` 索引偏移）与无 `AUTO_CALENDAR_DATA` 下 `Trap { kind: ListIndex }` 后重跑 |
| `020-music-player` / `030-video-player` Linux ARM64 `libmpv` | auto-music / auto-video / auto-ui | 修复传入 `AUTO_MPV_LIB=/lib/aarch64-linux-gnu/libmpv.so.2` 后仍 0 引擎创建 / `st_duration=0.0` 问题后重跑 |
| `012-clock` 陈旧 ACE 测试断言 | auto-clock | 迁移 `ace_acceptance.py` 的 `engine=='av'` 与 `states` 至 `package` / `package_states` 后重跑 |
| `024-charts` 切换图表 `widget-event-stale` | auto-charts / auto-ui（ACE） | 修复 2 条 `child instance is no longer mounted` 后重跑 |
| `auto-get` `c04` 预生成与子模块相对路径 | auto-get | 补齐 `gen/front/vue/src/lib/api.ts` 前提与子模块 `Cargo.toml` `../auto-lang` 依赖处理后重跑 |
| `jade-garden` 离线构建缺 `serde_yaml` | auto-down / 离线缓存 | 补齐 `serde_yaml` 离线缓存或获准联网构建 `jade-garden-back` 后重跑 |
| 10 款子集/跳过项应用未覆盖断言（`014`/`018`/`023`/`025`/`026`/`031`/`036`/`037`/`039`/`017`）及 RQ/A2R 窗口 | 各产品仓 | 各仓补齐完整承诺场景用例（`014` 需联网 `AUTO_WEATHER_TEST_ONLINE=1`）与 RQ/A2R 回执 |
| `auto-scape` 原生进程 | auto-scape | 另立原生进程专项 |
| Launcher、Config 的 AV 独立窗生命周期未用绑定工具重跑 | auto-ui | Xorg 会话进程的可执行文件被系统升级替换，验证器登录检查报 `/usr/lib/xorg/Xorg (deleted)`；重启 X 会话后重跑 |
| AV-RQ 重跑 | auto-lang、auto-man | 提供绑定修订的 `auto` CLI；本机主检出无此二进制 |
| `auto-musk`、`jade-edit` 缺检出 | 各产品仓 | 建立 auto-stack 同名仓检出 |

## 5. 台账与负控（r7 复审整改）

台账（`os_revision: 09a90ca8188110ce11389f715ca0488a2a4f85bb`）146 行覆盖 113 个格位：**已验 48**（较 r6 +4：`013-todo`、`029-photo-gallery`、`011-calculator`、`038-minesweeper`）、**失败 6**（`016-calendar`、`020-music-player`、`030-video-player`、`012-clock`、`024-charts`、`auto-get`）、**阻塞 1**（`jade-garden`）、**未验 91**（含 r7 `ace_acceptance` 存在未覆盖子断言或 `skipped` 的 10 款：`014`/`017`/`018`/`023`/`025`/`026`/`031`/`036`/`037`/`039`）、`source_deltas: ['auto-term']`（r6 已复验 `485e7fa` core/PTY/`$SHELL`/AV，仅剩 A2R 开发包未重封）。五个批次均诚实保持 `partial`。校验器 `scripts/m35_spark_ledger.py` 专测 **7/7 OK**，`m35_spark_ledger.py check` 与 `render`（148 行）退出 0。它只拒绝不合规的台账，不证明任何结果。

## 6. 本次测试汇总

| 范围 | 结果与数量 | 构建 | 发现 | 执行 | 清理 | 总墙钟 |
|---|---|---|---|---|---|---|
| `test_m35_linux_inventory.py` | 9 通过 / 0 失败 / 0 排除 | 无 | 未单列 | 3.587 秒 | 含在内 | 3.650 秒 |
| `test_m35_spark_ledger.py` | 7 通过 / 0 失败 / 0 排除（三次运行均通过） | 无 | 含在内 | 0.107 秒 | 含在内 | 三次 0.251、0.305、0.279 秒 |
| 清单工具 HEAD 轮 build、重放、verify、diff | 4 步退出 0 | 无 | — | 各不足 0.5 秒 | 无 | — |
| 清单工具冻结轮 build、verify、重放、diff | 4 步退出 0 | 无 | — | 各不足 0.2 秒 | 无 | — |
| 清单篡改负控 | 4/4 拒绝，对照 1/1 通过 | 无 | — | 各不足 0.5 秒 | 无 | — |
| Config `backend-only` | 通过 | 22.32 秒 | — | 0.77 秒 | 含在内 | 23 秒 |

| Explorer `v01`～`v05` 真窗业务脚本 | 5/5 通过；`v01` 三跑两过 | Rust 后端在启动时构建 | — | 17、12、15、16、6 秒；`v01` 复跑 92、44 秒 | 含在内 | — |
| Explorer `av-independent` | 通过 | 冷缓存预热含在内 | — | 3.9 秒 | 含在内 | 31.0 秒 |
| Launcher `av-independent` | 通过（窗口已开，由夹具回收） | 无 | — | 5.3 秒 | 含在内 | 5.7 秒 |
| Config `av-independent` | 通过 | 复用上文构建 | — | 14.8 秒 | 含在内 | 14.9 秒 |
| A2R 发射、构建、封装与真窗（三款 × 两窗） | 6/6 开窗并回收；构建 Explorer 在主线工具下失败 1 次、Launcher 与 Config 各 1 次通过 | 工具 92 秒、88 秒；应用 90、98、90 秒 | — | 各约 10.3 秒 | 含在内 | — |
| 绑定工具重跑：Explorer v01～v05 | 5 通过 / 0 失败 | 工具 92 秒 | — | 46、41、42、34、34 秒 | 含在内 | — |
| 绑定工具重跑：Config、Launcher `ace_acceptance` | 4/4、7/7 通过 | 复用 | — | 15.986、42.968 秒 | 含在内 | — |
| 绑定工具重跑：三款 AV 独立窗生命周期 | 未执行 | — | — | — | — | 验证器登录检查拒绝（`Xorg (deleted)`） |
| Config `ace_acceptance`（真窗） | 4 通过 / 0 失败 | 复用上文构建 | 含在内 | 15.509 秒 | 含在内 | 首跑 24.894 秒、25 秒；采样跑 16 秒 |
| Launcher `ace_acceptance`（真窗） | 7 通过 / 0 失败 | 无 | 含在内 | 59.883 秒 | 含在内 | — |
| 统一探针 21 入口 | 20 通过 / 1 失败 / 0 排除 | Rust 后端在启动时构建，计入耗时 | — | 见 §3 | 含在内 | 约 18 分钟，含首批 5 款因 rustup 无默认工具链的失败重跑 |

新增用例（纯 Python，不触发编译；耗时为三次运行的最大值）：

| 用例 | 断言 | 实测 | 结果 |
|---|---|---|---|
| `test_cli_check_and_render` | CLI 校验通过、渲染含行、删行后退出 1 | 0.109 秒 | 通过 |
| `test_clone_deltas_must_be_recorded_and_block_delivery` | 克隆差额须登记；源码差额阻断批次交付 | 0.004 秒 | 通过 |
| `test_counts_entries_products_launch_and_jade` | 入口、产品、首发、后续与 Jade 计数；缺承诺场景被拒 | 0.001 秒 | 通过 |
| `test_forged_pass_and_unfounded_not_applicable_are_rejected` | 无证据、含未验阶段、无依据的通过被拒 | 0.002 秒 | 通过 |
| `test_missing_grid_and_double_count_are_rejected` | 缺格、重复行、未知入口、外来主机被拒 | 0.002 秒 | 通过 |
| `test_pin_revision_and_binding` | pin、OS 修订、清单逻辑绑定与采用提交格式；换来源状态仍可校验 | 0.001 秒 | 通过 |
| `test_zero_execution_cannot_be_delivered` | 零执行批次不得声明交付或部分交付 | 0.002 秒 | 通过 |

| r6 `auto-term@485e7fa` | `autoterm-core` 单测 9/9 + `ash_integration` 8/8 + `linux_pty` 7/7 + `pty_lifecycle` 1/1 + `linux_engine.py` 6/6 + 5 项 live PTY `$SHELL` 回落 + `verify_term_031.py` V-01..04（`rq` attempt 2 复现已知 `os error 111`） | 1.98s | — | 0.50s / 0.02s / 0.333s / 67.036s | 含在内 | 日志落盘 `r6-term/`（注：`linux-tests.log` 为未设 env 的 superseded 运行） |
| r6 `016-calendar` 补齐 `workitemsfp` 探针 | 合并后端构建成功；运行期 `Trap { kind: ListIndex }` | 42.36s | — | 63.98s | 含在内 | `r6-cal/probe-ace2.log` |
| r7 四批次 21 入口 `tests/ace_acceptance.py` | 4 项完整 `已验` / 10 项子集或 `skipped` 保持 `未验` / 6 项 `失败` / 1 项 `阻塞` | 共享 `cargo-target`；`downloads-service` 11.78s | — | 逐项见 §3.1 | 含在内 | 21 检出零脏改动；日志落盘 `r7-batches/` |

r6 已在本案运行 `auto-term` 的 Rust `autoterm-core` 测试（见上表）；其余产品仓的 Rust/Vue 全量测试未在本案运行。

## 7. 约束

未改动任何子模块指针、发行选品或用户系统；产品 clone 只读使用，运行后工作区仍然干净。真窗实测按错峰要求等待其他 agent 释放显示，并以解锁的 X11 会话为前提。Config 窗口重跑时把两件后端产物临时放进 clone 被忽略的 `target/debug`，跑后删除；三个产品 clone 运行后工作区仍然干净。
