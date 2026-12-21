# OS-107 交付报告 · Counter 与 Notes 安装机八格

2026-12-22 · PLAN-107 r5 · 工作树 `codex/os-107`（基面 `4b118d8`，已合入 `main` `9129c5e`）

**状态：未完成。** AC-02 的附件读回未验，首败 3、4 未修复重验，计划未归档；本报告为阶段报告。

[计划](../plans/107-m3-counter-installed-matrix.md) · [独立复审](../reviews/plan-107.md) · 债务 `docs/plans/DEBTS.md` 中 `OS107-*`

在 OS-106 交付的安装机（`E:/AutoOS/vms/PLAN-106/Aunix-D04.vmx`，Aunix 26.05 x86-64，COSMIC/Wayland，1280×800）上，以真实菜单、安装入口 CLI 与 VNC 键鼠事件完成 Counter 与 Notes 各四格（A2R / AV × 独立窗 / RQ），并完成重启后菜单启动与 150% 缩放回读。本案无产品代码改动，交付为验证记录与债务登记。SD-01：无新增公共行为。

## 八格交接

| 格 | 启动 | 实测要点 | 结果 |
|---|---|---|---|
| Counter · A2R · 独立窗（C02-3） | 菜单 / `gio launch` | 0→1→↑2→↓1→Home 0→+1→Reset 0→−1→2；关窗重开回 0 | 通过 |
| Counter · A2R · RQ（C02-4） | 安装入口 CLI + 专属宿主 | 双实例隔离（乙 −2、甲 1 不串写）；关甲 `exit=Closed`；宿主 SIGTERM 两客户端 3 ms 内 `HostLost`、零残留；新宿主由 0 起；末窗关闭宿主 rc=0；缺宿主 rc=1 | 通过 |
| Counter · AV · 独立窗（C02-1） | 开发配置 `auto run -r av --av-window independent` | 0→1→2→1→3→0；改源后 `AV-107: 7` 与 A2R `Counter: 0` 可区分 | 通过 |
| Counter · AV · RQ（C02-2） | 专属宿主 | 甲 3 / 乙 0 隔离；宿主 SIGTERM `HostLost` 零残留；重启 c 0→1；末窗关闭 rc=0 | 通过 |
| Notes · A2R · 独立窗（C03-3） | `gio launch` | 拼音预编辑/提交/取消；保存修订 2；搜索命中与无命中；过期修订拒写草稿保留；写失败草稿保留 | 通过（写失败后 Retry 见 `OS107-NOTES-RETRY-AFTER-WRITE-FAILURE`） |
| Notes · A2R · RQ（C03-4） | 安装入口 CLI + 专属宿主 | 预编辑提交/取消；保存修订 8；宿主 SIGTERM `HostLost` 零残留；重启读回修订 8 | 通过 |
| Notes · AV · 独立窗（C03-1） | 开发配置 `auto run`，合并后端机上编译 1 分 12 秒 | 预编辑提交/取消；保存修订 2（开发默认数据根） | 通过 |
| Notes · AV · RQ（C03-2） | 专属宿主 | 候选窗；中文搜索定位；保存修订 4 | 通过 |

附件上传与哈希读回在安装态与 AV 格均无可达入口，**未验**，不计入通过（`OS107-NOTES-ATTACHMENT-UNVERIFIED`）。

## 验证结果（AC-01～03）

| 验证 | 结果 |
|---|---|
| AC-01 · V-01 | 安装代 `bcg1ijhz…` 两款 ELF、manifest、release、source、`ui-desktop`、`auto-ui-tool`、`d04.json` 与 D04 索引逐一相同；无编译器与开发缓存；隔离副本五例坏件 `--verify-only` 均 rc=1，原件 rc=0 |
| AC-02 · V-02/03 | 上表八格全部现场交互，读数来自截图读回与库转储 |
| AC-03 · V-04 | 重启（boot id 变更）后普通用户登录，autostart RQHost 回位，启动器点选 Counter 独立窗 0→2→3、Counter RQ 两实例 2 与 1，Notes 读回且库 SHA-256 `c6369a82…` 不变；150% 缩放下 RQ 两窗指针命中正确；首帧约 98 ms（Counter RQ）/ 211 ms（Notes RQ） |

## 首败与观察

1. RQHost 随末窗退出后同一会话内 RQ 菜单入口失效（`OS107-RQHOST-NOT-RESTARTED`）。
2. 宿主退出后 `autoos-rq/` 留有 socket 与 lock 文件（`OS107-RQ-SOCKET-RESIDUE`）。
3. Notes 默认窗（848×520、RQ 480×320）列表/编辑区/正文不可见，须最大化；150% 下最大化仍不全（`OS107-NOTES-DEFAULT-LAYOUT`）。
4. 未完成的输入法组合随焦点落入下一输入框（`OS107-IME-COMPOSITION-FOLLOWS-FOCUS`）。
5. Notes 写失败后权限恢复 Retry 仍失败（`OS107-NOTES-RETRY-AFTER-WRITE-FAILURE`）。
6. 改缩放后关闭 COSMIC Settings SIGABRT（上游环境，`OS107-COSMIC-SETTINGS-ABORT-ON-SCALE`）。
7. 开发配置不足以直接跑 AV：无含 ACE 执行器的 `auto`、无 `cc`/`ar`/OpenSSL 开发件、需包索引检出（`OS107-DEV-PROFILE-AV-TOOLCHAIN`）。
8. AV Notes 未保存草稿显示 `Saved`（`OS107-NOTES-AV-SAVED-LABEL`）。

## 变通（未改系统配置，收尾已清除）

AV 的 `auto` 用主机交叉构建（`auto-man@664b9adc` 默认特性，`c493429a…`）；`cc`/`ar` 用用户级 zig 垫片，OpenSSL 头与库、`grammars/`、`vendor/` 源手工交入；RQ 格在本案专属宿主上运行，另以 autostart 默认宿主复测菜单路径。

## 现场处置

安装机恢复用户配置（`profiles/target.nix`），本案在机上的工具、源、垫片、索引检出、`~/.cargo`、AV 开发数据根全部删除，安装态 Notes 库保留，无应用进程与监听后软关机。主机侧 `.wt/os-107` 组内五个工作树经守卫检查后移除，`D:/autostack/plan-artifacts/plan-107/` 折叠后删除；VM 仍留 `E:/AutoOS/vms/PLAN-106/`。
