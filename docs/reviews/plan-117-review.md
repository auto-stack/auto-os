# PLAN-117 r2 · Linux 共享桌面首次正式复审

2026-12-26（UTC+8） · [共享计划](../plans/117-desktop-ux-01-window-regression.md) · `review_scope: final` · 第 1 次 · `verdict: needs_fix`

两窗两区的主路径可用。**暂不签收**。旧配置可能被热加载覆盖，键盘释放和菜单输入会跨过焦点边界。独立复验还捕获到一次重开时的图形初始化 panic。历史两次 143 的发送方无法从现存记录还原，不能标为已解决。

## 冻结范围与分工

主检出维护计划和本报告。复验使用原专树，实施暂停。上轮实施会话中的 Codex 主审负责 Linux 操作、追踪、复核和记录。另行指派的独立上下文 `/root/final117` 负责最终裁决，直接读取冻结源码、测试、图像与轨迹，未操作 GUI。独立只读检查 `/root/config117` 和 `/root/signal117` 分别覆盖输入与配置、退出路径。依据 `auto-plan-review/SKILL.md`（SHA-256 `190740984be43036d887bb2523db015300aa80517506b59ea3aa1d992fcf3489`）及所引验证和计时规则。仅复审 PLAN-117，无产品修复、合入和发布。

r2 权威快照为主检出 `dfa6474735f19498e8a8105e6478a50f522f46be` 的 `docs/plans/117-desktop-ux-01-window-regression.md`，blob `08750045d855d66ebaf344f75c2f0c2997dec18e`，SHA-256 `a679a971055b878cedb0e48b417693ce2f8b525cff960693391bf74fb3dbb17c`。专树同名旧计划未参与判定。用 `git show 236d649:docs/reports/plan-117.md` 读 work 交接，以下行号均指冻结提交。

| 原树（相对 `/home/zpm/autostack/.wt/os-117`） | 分支 | base | reviewed_commit |
|---|---|---|---|
| auto-os | plan-117-dev | `117a1b11839b0a24a3636dac5c5a6a661235b075` | `236d6492bb2584ea70f4b0645e25fd6d8514297e` |
| auto-ui | os-117-dev | `054fe4b4638af8a74a3d0902b0bef375d4e460ca` | `49c1407ea5dcd410e8eac088a1b463120a5c4a1b` |

- OS 组合、启动、交互和间距依次为 `1fa8b0b`、`bef924c`、`e703b3d`、`682ce79`。UI 宿主 `eb176965` 与生成包 `49c1407e` 配对。两仓祖先、分支、HEAD、工作区及依赖均在开始与裁决前核验。无应用源码、gitlink、链接、旧 JSON 台账或其他计划写入。
- 同组只读依赖 AutoLang `9f5d791fd376`、AutoMan `599270eb59eb`、AutoParser `1f0973b43a43`、AutoWeb `f5ea2536d59e`、AutoGet `0b49579e97f0`。外部应用 auto-jade `acf9780bd427`、auto-down `ec81459e1beb`、auto-lookup `536787cb1b5a`、auto-musk `54e9b1689058`。应用版本取 OS 冻结树与 `apps.pins.json`，包括 Explorer `62ed98b4`、计算器 `98f1233f`、便笺 `4e3d47e3` 与内层 auto-down `c39ac7f`。
- 本机证据根 `P=/home/zpm/autostack/plan-artifacts/plan-117`，本轮新增证据 `Q=$P/review-01`。短 IPC 目录在 `$P/r`、`$P/rx`。全长提交与递归清单见 Q 的 `inputs`、`pins`。复用 work 的 `$P/target/debug`，`ace-candidate.json` SHA-256 为 `909e75dff0c2a3c5c2d77f8427c73724e3e8481a4937683b250f402ef51f2600`。重新逐件核对 SHA-256，宿主、工具、CLI 依次为 `095d24ace0c3596ead1ab5a65c9af0a7f32abdf4b586a3ba7282690c0e3f6d19`、`43da1bcc935e0f33808f366878c8f9eb49b6b7de47a09d823e5311550093ac74`、`5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea`。


## 两次退出码 143 的调查

**结论限定在外层返回值。** 现存 C、D 记录与 SIGTERM 相符，未记录子进程原始等待状态、信号接收者或发送者。脚本、宿主和驱动不能视为同一个进程。无证据可把历史退出归因于 90 秒探针、GPU、OOM、具体外部任务或固定超时。应保留[退出跟踪](../plans/DEBTS.md#ace-desktop-interactions)，新发现的 101 单列。

| work 证据（本机时间） | 可确定的事实 | 仍缺什么 |
|---|---|---|
| P 的 `runC.log`，SHA-256 `65c56e21cb0a3c60a811fac6aa9210e005b253b8b189168f3dddf3365353a54b` | 13:08:55 启动 2471598，便笺 2472098、计算器 2479903。13:12:55 心跳，13:13:10.338 最后写入，8842 行仍在处理槽 2 的第 955 帧 | 143 来自外层会话，日志没有 exit、panic 或最后信号。末次写入时间只是存活下界 |
| P 的 `runD.log`，SHA-256 `5f8cdfdb3298d2cdf828418ff240110866c30d384964e59ac1966668c99b77ae` | 13:13:38 启动 2488388，便笺 2488910 已出首帧，13:15:08.457 最后写入，2078 行为第 3 个 30 秒心跳。work 同时报告独立驱动也返回 143 | 宿主内部退出不足以解释另一驱动也中止。应优先核对外层会话清理或共同的终止请求，缺当时的进程组和发送记录，不能确定共同原因 |

1. C、D 第 4 行均只传 `--apps-dir`。OS `host/desktop/src/main.rs:223–249,304–310` 中 90 秒仅适用于同时设置启动应用和证据输出的探针，心跳线程无超时终止。两次最后写入分别在开机约 255 和 90 秒。异步队列完成消息可能跨心跳，最后一次 present 缺配对不足以判定死锁。工作轮 E 直启且未 wait，不能排除脚本因素。
2. `scripts/desktop.sh:26–29,129–135` 用子 shell 和函数执行宿主，未设置限时、TERM 或退出码翻译。以 `source scripts/desktop.sh` 载入后只替代 `desktop_program` 叶子，保留 `desktop_main iced --shared-windows --candidate-dir "$P/target/debug"`。令叶子用 Python `signal.raise_signal(signal.SIGTERM)` 仅终止自己，`leaf.trace` 记录 2967923 的 SI_TKILL、WIFSIGNALED/TERM，父层变为 WIFEXITED/143（0.065 s）。叶子改为 `bash -c 'exit 143'`，`explicit_code.trace` 从叶子开始即 WIFEXITED/143（0.038 s）。初次对照的变量 mode 被同名局部量覆盖，两臂都显式退出，0.048 s 的 `self_signal.trace` 不能作信号证据，已换独立叶子重测。
3. 查 13:08:49–13:15:40 的可读 journal，相关 PID、OOM、Xid 及段错误无匹配。系统日志权限不足，未见可读的历史信号审计或进程记账。旧记录无法补出 si_pid。若再次发生，应在发起会话侧和宿主侧同时保留 PID/PPID/PGID/SID、时间、原始 wait 状态、si_code/si_pid 及调度器终止事件，区分发信进程、被终止进程和传递退出码的包装层。不要用普通重启成功销账。
4. 本轮用 `strace -f --seccomp-bpf -tt -e trace=exit_group,wait4,kill,tgkill -e signal=SIGTERM,SIGHUP,SIGINT,SIGKILL,SIGABRT,SIGSEGV` 仅跟踪新起的启动脚本及其子树。A 的启动器 PGID/SID 2955590，驱动 2963795，二者独立。正常 WM_DELETE_WINDOW 后，`desktop_host.rs:561–585` 向自己的 Shell 和应用子进程发 SIGKILL 并逐个 wait。A 的 2965326 → 2965318 → 2965317 均退出 0，B 重试亦然。两次均见 rq-retire、rq-release、无残留可见窗。首次 B 的 3032936 → 3032928 → 3032927 均退出 101。三份信号轨迹均未见 SIGTERM。仅关闭本轮私有 Xvfb 时另行发送 TERM，服务器已返回 0。

| 本轮脚本实测 | 显示与设置 | 启动前健康 / 完整来源 s | 启动到退出 s | 结果和原始记录（Q） |
|---|---|---:|---:|---|
| A | scale 1，独立新 HOME，无桌面配置 | 0.454 / 0.204 | 373.771 | 0，`runA.log`、`signal-A.log`，驱动分步记录见 `driver-*.log` |
| 首次 B | scale 1.25，双槽、旧存储键 | 0.329 / 0.194 | 5.663 | 101，`first-runB.log`、`first-signal-B.log` |
| 同输入 B 重试 | scale 1.25，恢复相同初值后再启动 | 0.333 / 0.190 | 98.606 | 0，`runB.log`、`signal-B.log` |
| R1 | 1.25，同初值，无跟踪器 | 0.336 / 0.178 | 6.847 | 0，3079218 |
| R2 | 1.25，无旧存储键，无跟踪器 | 0.418 / 0.198 | 8.779 | 0，3080529，含坏配置对照 |
| R3 | 1，无旧存储键，无跟踪器 | 0.551 / 0.285 | 6.442 | 0，3082413 |

以上是人工集成轮次，均用同一已签录 debug 组合，R1～R3 见 `restarts.log` 和对应同名日志。耗时含交互、空闲和回收，后两项未逐轮拆时。成功 5 次，101 一次，未重现 143。

## AC 与实机重放

Spark Linux ARM64，GB10、Vulkan 580.82.09，隔离 Xvfb :118（1920×1200×24），私有 HOME、XDG、应用存储、生成目录、便笺库和剪贴板。运行 Rust ACE、编译 Shell、共享 wgpu 和内置 RQ。以下为真实 X11 宿主及真实应用，XTest 发事件。未测物理屏、真实拼音预编辑、Wayland、其他引擎或发行镜像。Windows x64 125% 和 175% 及严格 Windows 脚本按用户要求暂缓。

```bash
# 从原组 auto-os 工作目录，以专用的空 HOME 和私有 X11 显示运行。
export AUTO_OS_ROOT="$PWD" AUTO_UI_ROOT="$PWD/../auto-ui" AUTO_LANG_ROOT="$PWD/../auto-lang"
export AUTO_MAN_ROOT="$PWD/../auto-man" AUTO_WEB_ROOT="$PWD/../auto-web"
export AUTO_OS_ACE_ENGINE=ace AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0
export AUTO_OS_UX_TRACE=1 AUTO_OS_RQ_TRACE=1 AUTO_OS_RQ_METRICS=1 AUTO_OUTPROC_STDERR=1
bash scripts/check-app-submodules.sh
python3 -B scripts/verify-app-links.py --metadata-only
python3 -B scripts/verify-app-links.py
bash scripts/desktop.sh iced --shared-windows --candidate-dir "$P/target/debug"
```

便笺冷启动使用空的 `AUTO_RUST_WORKSPACE`、`AUTO_GENERATED_TARGET_ROOT`、`NOTES_DATA_DIR`、`AUTO_AV_CACHE_DIR`，`CARGO_NET_OFFLINE=true`、`AUTO_ALLOW_PARTIAL_DB=1`。重放另建隔离数据根。Q 的 `env.sh` 和 `xdriver.py` 仅供追溯，不能指向用户会话。下文坐标为 X11 物理像素。

| 判据 | 本轮结论与可核事实 |
|---|---|
| V-01 / AC-01 | **Linux 通过**。启动前清单 29/29，完整来源 25/25，递归 26 项均 detached、干净且匹配 gitlink。注册 32、缺 pac 0，已有原生 exe 缺项提示保留。直启 `ui-desktop --shared-windows` 时把 `AUTO_UI_TOOL_BIN` 指向同目录的 `auto`，在产生窗口前以 1 拒绝（1.183 s，`mismatch.log`）。正常时 X11 仅 0x200002 可见。宿主 2965326，便笺 2965788 槽 1 代 1 表面 6，计算器 3005421 槽 2 代 1 表面 7。重复激活未增实例 |
| V-02 / AC-02 | **部分通过**。真实切换器预选第二行，Enter 和 Esc、键盘移窗、应用项右键移窗、最小化与任务栏恢复、两个完整往返、露桌两次、关闭及重开均成功。重开计算器 3014863 槽 3 代 2 表面 8。F-04、F-05 未满足 |
| V-03 / AC-03 | **未通过**。按住标题栏从 (183,49) 拖至 (205,63) 再切区、移动并松开，便笺矩形变为 (74,50,870,608)，计算器仍为 (90,74,392,530)。切换器外点数字、通知面板外点关闭钮仅撤面板。空区按 7 路由为空，回到二区仍为 5，再按 7 才改变。F-02、F-03、F-05 为反例 |
| V-04 / AC-04 | **未通过**。scale 1 在 1280×800、1120×736 间往返。scale 1.25 的 B 重试从 1600×1000 调为 1280×800，键盘加区、移窗、切区后 3057662 在二区收到 7 并显示。正常双槽往返和原值恢复成功。F-01、F-06～08 及 101 首败仍待处理 |

### 业务状态与响应

- A 在 (57,545)、(34,55) 双击打开便笺和计算器，2、+、3、= 得 5。首次点新笔记后在 (429,169) 粘贴，切区前 `Text.png` 已是 Untitled，`Saved.png` 仍为空，SQLite 返回空串，首次断言失败。保留 `driver-interaction.log`。没有证据把此次空值归因于切区。另一次未带 immutable 的只读连接失败，正式回读用 `mode=ro&immutable=1`。
- 重试在 (478,170) 点标题、全选、粘贴“甲乙”，等 1420 ms，End、Left，`Caret.png` 确认文字。把计算器移回一区，再经 Ctrl+Tab、Enter、右击任务项 (321,750) 选 (313,636) 移入二区。1→2→1 两轮，第二轮点便笺任务项返回。两次二区截图和最小化恢复图逐字相同，均为 5。粘贴“中”后保存，`Saved2.png` 和独立只读 `inbox.db` 的 `SELECT title FROM notes` 均为“甲中乙”。见 `driver-text-retry.log`、`driver-replay.log`。旧槽代次拒绝有自动反控，未向真实 IPC 注入伪造回调。
- 真实冷启动从双击至首帧轮询，便笺 172.093 s、计算器 7.850 s。便笺后端生成 45.904 s，Cargo dev 从第 45.934 s 到 115.237 s，ready 为 164.972 s。产品首次启动构建单列，未纳入每日用例。两窗各驻一区，沿 work 的 (657,377) 像素变化方法，预热后 100 次往返 200 个样本，24.536 s，P50/P95/P99/最大为 28.503/35.972/38.164/40.001 ms，见 `perf.log`。跟踪开销和缓存不同，不能外推到物理显示延迟、目标可输入时间或全窗口矩阵。
- 复用 work 的旧版 `base2.log` 及 A～C 记录界定历史首败、启动器、设置、四张静态卡、空曲库通知、grid 和 master-stack 仅改名未改矩形。此次未独立重跑这些旁支，不将其列为本轮通过。沿用 [UX-01 路线](../roadmaps/autoos-desktop-experience.md#ux-01)和原组合债的后续归属。

## 返修清单

下列相对路径中，`R` 表示 AutoUI 的 `crates/auto-ui-runtime/src/ui/iced/renderer`，`UI` 表示该仓 `crates/auto-ui-runtime/src/ui`。宿主修复归 AutoUI 原树，Auto 源、产品入口、轨迹检查与集成回放归 AutoOS 原树。编译包必须由同组源重新生成并对拍。所有项都需要 T-04 在修复版上留下正反例，既有未恢复项应区分基线缺口和新回归。

### F-01 · 高 · AC-04 / T-03、04 · 热加载覆盖配置

在独立 `AUTO_VM_STORAGE_FILE` 写入 `{"shell.dock.pinned":"011-calculator"}`，配置通过 `AUTOOS_DESKTOP_CONFIG` 指向隔离文件。下面的 ROOT 为原树 auto-os 绝对路径。以有效文件启动，确保主题和双槽完整。

```text
desktop {
    theme_source : "manual"
    dark_theme : true
    wallpaper_path_dark : "ROOT/assets/icons_dark.png"
    wallpaper_path_light : "ROOT/assets/aunix/basalt-tide-wallpaper-v1.png"
    dock_pinned : "012-clock,014-weather"
    notes_enabled : false
}
```

运行中把原文末尾追加 `printf '\n// bad-utf8 \377\n'` 的副本原子替换到同一隔离路径，等待 1.8 s。预期热读失败时保留磁盘原字节、当前画面及上次有效配置。实际 344 B 被改为 360 B，两槽清空、固定项仅剩计算器，主题来源变 system，便笺设置变 true。Q 的 `upgrade/bad` 与 `upgrade/observed` SHA-256 由 `1b67b76e…` 变为 `c9af6ee8…`。R2 去掉旧键，相同坏字节等待 2 s 后保持 `1b67b76e…`。最后恢复的隔离配置与 `upgrade/initial` 逐字相同（`dea53c90…`）。

`R/desktop_host.rs:797–824` 新增轮询，调用有迁移副作用的启动加载器。`UI/desktop_config.rs:392–443,521–528,646–678` 把读取失败折为缺席，命中历史键即保存，读盘失败时整份重建。返修必须区分缺席与读取错误，核热读不写文件、不覆盖快照、恢复有效输入后能继续更新。保留无旧键、正常热改和首次真缺席的迁移对照。

### F-02 · 高 · AC-03 / T-03 · 图标菜单打开后应用仍收键和点击

A 重开计算器后在二区右击桌面图标 (60,58)。画面已显示菜单，宿主仍为 `panel=false, focus=3`。按 7，Esc，再点菜单外的计算器数字 2 (262,568)。应由菜单持有输入，Esc 退一层，独立重开菜单后首次外点只收菜单并吞匹配释放。实际菜单始终可见，计算器从 0 到 7，Esc 后仍为 7，点击后为 2。`Panel0/Panel7/PanelEsc/PanelClick.png` 中间两图完全一致，`runA.log:8025–8070` 仍选槽 3。切换器及通知外点为通过对照。

OS `shell/desktop.at:529–559` 只改本地菜单态。`R/desktop_workspaces.rs:97–102,232–308` 的面板集合不含背景菜单，`R/desktop_host.rs:903–931`、`R/desktop_rq.rs:484–609` 仍可把事件交给应用。复验图标菜单与空白菜单、Esc 和首次外点分别收一层、焦点恢复及后续点击一次生效。

### F-03 · 高 · AC-03 / T-03 · 按键抬起越过工作区边界

关闭私有显示的自动重复。一区便笺按住 F6，经 Ctrl+Alt+→ 到二区，等待 400 ms，仅松 F6。应无新区抬键。实际 `runA.log:7670,7681,7698` 的按下目标为 1，切区后单独释放目标为 3。空区 3 按住 BackSpace，Ctrl+Alt+← 到二区再松，7740、7745、7757 行目标从空变 3。单独切区没有这些投递。宿主路由和发消息路径可证，日志不能证明客户端最终处理了释放。

`R/desktop_workspaces.rs:104–127,254–308` 仅跟踪被消费的快捷键，`R/desktop_rq.rs:497–522` 为抬键重新取当前焦点，`UI/desktop_protocol/rqhost.rs:136–150,1500–1506` 生成释放消息。补按压所属窗口、空区、失焦和关闭时的反例及原焦点完整按放对照。现有 `cancelled_input_does_not_spill_into_the_next_workspace` 只测鼠标释放和 IME，work 对普通键的覆盖描述须纠正。

### F-04 · 中 · AC-02、03 / T-02、03 · 先松修饰键会吞下一次快捷键

同时按住 Ctrl、Alt、D，90 ms 后先松 Ctrl、Alt，最后松 D。正常再按一次 Ctrl+Alt+D 应返回，实际仍露桌，第三次才返回。D1 与 D2 同图（`a989e182…`），D3 恢复。N 同序时三个操作后区数 4、4、5，预期 4、5、6。见 `driver-edges.log` 与 `runA.log:7772–7852`。正常先松字母时两次露桌往返都成功。

`UI/desktop_protocol/rqhost.rs:136–150` 在无修饰键时丢弃字母释放，`R/desktop_workspaces.rs:259–269,307` 的 consumed 保留 D/N。复验两种释放顺序、失焦时松键、按住不重复触发和下一次重新按下有效。

### F-05 · 中 · AC-02、03 / T-03 · 露桌激活跨区已有窗提交两次

一区便笺在前，二区已有计算器，Ctrl+Alt+D 后双击计算器图标。预期直接提交目标区、可见集和焦点。实际 `runA.log:8169,8223–8224` 依次为无焦点、一区槽 1、二区槽 3。未增加进程。不能据此推断两个窗口同时获焦或中间状态必然上屏。`R/desktop_host.rs:1627–1643` 先选回当前区再 raise，两个同步点都调用 `reconcile_focus`。复验只给最终目标一次获焦，另测本区已有窗、任务栏直达和新启动。

### F-06 · 中 · AC-04 / T-03 · 壁纸空槽和返回归属

- 在 F-01 有效配置上将浅色槽置为空串，保持无 `wallpaper_path` 单值，先等深色图稳定，再仅把 dark_theme 改为 false。[双槽合同 SD-05](../specs/shell/showdesk-wallpaper.md#sd-05-分主题壁纸双槽plan-043-phase-3)要求空槽沿用当前图。实际 `OneDark.png` 与 `DarkAgain.png` 相同，切浅后 `OneLight.png` 与显式岩岸图 `Light.png` 相同，原图丢失。`R/desktop_host.rs:799–823,1913–1939` 重做启动解析，`UI/desktop_config.rs:491–513` 只看盘上的单值与槽，无法得知前一活跃图。复验两个方向的空槽、双槽、旧单值和冷启动，保持磁盘兼容。
- A 在普通区及主动露桌后分别右击计算器图标选“更换壁纸…” (77,202)。菜单消失，未见选择面，无法执行 §5.3 指定的两种返回。见 `WpNormal.png`、`WpTemp.png`。OS `shell/desktop.at:562–565,651–653` 发 `wallpaper_pick`，宿主 `desktop_host.rs:118–181,1335–1405` 归入 Other。属既有未接通入口。按[壁纸 SD-03](../specs/shell/showdesk-wallpaper.md)复验普通区进入后关闭返回、主动露桌进入后关闭仍露桌。无需扩展完整轮播。若要撤销已批归属要求，应先修订计划。

### F-07 · 中 · AC-04 / T-03 · 单击选中停在第一项

按 §5.2 和[图标 SD-01](../specs/shell/showdesk-ux-polish.md)，单击第二个图标应移动选中，空白应清除。A 依次点便笺、计算器、空白，`Icon1.png`、`Icon2.png`、`Blank.png` 同哈希 `759f0e26…`，白块在便笺。B 在 1.25 倍反序点 (78,74)、(74,673)、(822,515)，`CalcMark/NoteMark/ClearMark.png` 同哈希 `9b5ba311…`，白块在计算器。两次单击均未拉起应用，双击仍能打开。

OS `shell/desktop.at:185–205,537–556` 有 sel_id 与 BlankDrop，实际 `crates/shell-pack/src/lib.rs:706` 仅用 drag_id 画底，`UI/desktop_protocol/native_projector.rs:834–944` 未把指针释放接到落点。UI 基线也只用 drag_id，不能据此判为新退化。补同版选中、清除、单击不开窗与双击正常对照。

### F-08 · 高 · AC-04 / T-04 · 重开时首帧前退出 101

A 正常关闭后，在原显示按 F-01 初值以 `WINIT_X11_SCALE_FACTOR=1.25` 重开。`first-runB.log:16–33` 显示创建 1600×1000 输出，Surface::configure 报 Invalid surface，随后 Surface::get_current_texture_view 因未配置呈现而 panic。调用链经过 AutoUI `crates/patches/iced_wgpu/src/window/compositor.rs:401–414,288`，wgpu 27.0.1 `wgpu_core.rs:3841`。未出首帧。已有的合成器文件未在本案修改。相同输入重启成功，另有无跟踪的 R1～R3 通过，尚不能将触发条件归为缩放、配置或跟踪器。保留调用栈，需在两档重复启停，核首帧前错误处理与回收，明确归因或受影响组件的既有缺口及复验责任，不能把此轮当成通过。

### 检查器覆盖

OS `scripts/tests/test_desktop_ux_01.py:95–109` 只比较当前投影与当前路由。用该文件的 `check_trace`，参数为 `require_loops=2`、`require_inputs=["015-notes","011-calculator"]`、`require=["move","switcher","restore","desktop","empty_input","reopen"]`。正常段 252 状态、29 输入、105 轮，0.035 s。加 F-03、04 后 262 状态、33 输入、106 轮，0.038 s。含菜单与跨区激活的退出前轨迹 270 状态、38 输入、107 轮，0.062 s。三次都通过，说明现有断言漏检。空区计数还会接纳无应用的初始输入。T-02、03 需增加能识别按下与释放归属、菜单实际开启状态、空区时已有隐藏窗、单次激活焦点序列的检查，结合真实业务回读。不要记录用户输入正文。

## 本轮测试与计时

Linux aarch64，rustc 1.100.1，debug/test，`CARGO_INCREMENTAL=1`，共用已绑定的 `$P/target`。构建与测试分开，未在 auto-lang 运行 cargo test 或 docs_gen。原生成器测试二进制以 `--exact rust_ui::tests::test_shell_pack_lib_freshness` 实跑 1 项、过滤 288，1.544 s。仅对拍，未重新生成。两仓预备命令如下。

```bash
# AutoUI
cargo test --offline --locked --no-run -p auto-ui-runtime -p shell-pack --lib --features auto-ui-runtime/linux-x11,auto-ui-runtime/desktop-rq-present,auto-ui-runtime/mpv-widget,auto-ui-runtime/ace-bridge
# AutoOS
cargo test --locked --offline -p os-desktop --bin ui-desktop --features auto-ui-runtime/linux-x11 --no-run
```

检查整机进程再开跑。预备前等约 115 s，首轮联合前约 116 s，短路径复跑无等待。实机 A、首次 B、重试 B、重启组分别等约 45、18、77、73 s。排队与执行分列。制备后通过 `--list` 发现，去重后 `--exact <ID> --test-threads=1` 逐项运行。AutoUI 选 desktop_host、shell_projection、desktop_config 和 desktop_protocol 的 shell_client、native_projector、rqhost。OS 选 p064_、p113_、p117_。Python 从 scripts/tests 执行 `python3 -B -m unittest -v <ID>`。体检脚本执行 `bash scripts/check-app-submodules.sh --self-test`。入口夹具替代构建器，未发现日常用例可达的隐式编译。未运行 release。

| 模块 | 执行与排除 | 预备 s | 发现 s 首轮 / 复跑 | 执行含清理 s 首轮 / 复跑 | 总计 s 首轮 / 复跑 |
|---|---|---:|---:|---:|---:|
| AutoUI runtime | 1653 个登记项，选 108，去同名 1，余 1545 未选。100 过 7 败 → 107 过 | 与下行合计 0.585 | 0.033313 / 0.022088 | 27.419239 / 3.342436 | 27.452554 / 3.364525 |
| shell-pack | 10/10 两轮过 | 同上 | 0.010636 / 0.014449 | 0.085388 / 0.097074 | 0.096025 / 0.111524 |
| ui-desktop | 18 过，32 未选 | 0.377 | 0.004913 / 0.003595 | 0.079619 / 0.074464 | 0.084534 / 0.078060 |
| test_desktop_ux_01 | 4/4 过 | 无 | 0.006062 / 0.003904 | 0.348937 / 0.414345 | 0.355000 / 0.418250 |
| test_app_links | 12/12 过 | 无 | 0.001265 / 0.002299 | 1.435222 / 1.627912 | 1.436488 / 1.630213 |
| test_desktop_launcher | 16 个 Bash 路径过，15 个含 PS 子例跳过，缺 pwsh | 无 | 0.004053 / 0.003954 | 1.712080 / 1.831118 | 1.716133 / 1.835073 |
| 子模块自测 | 1/1 过 | 无 | <0.000001 / 0.000001 | 0.025831 / 0.029343 | 0.025833 / 0.029345 |

- 以 Q 的 `tests.json`、`tests2.json` 逐项状态计，首轮 161/168，31.169142 s（外层 31.198 s）。复跑 168/168，7.469699 s（外层 7.522 s）。清理包含在每例进程时长中，未独立计。合计不含预备、排队、独立对拍与实机。
- 首轮新增选入的 12 个既有 RQHost 测试中有 7 个失败。`XDG_RUNTIME_DIR=$Q/unit-rt` 加上套接字名可超过 `UI/desktop_protocol/linux_ipc.rs` 的 107 字节限制。large_frame_falls_back_to_pipe_payload、p034_bitmap_channel_inproc_roundtrip 明报过长，5.016176、5.014457 s。adopt_unknown_app_reaches_active_without_load、multi_client_concurrent_adoption、pump_frames_reclaim_and_eof、rendezvous_roundtrip_and_probe_swallow 报 EOF，0.021377、0.010739、0.014197、0.064793 s。ensure_ready_spawns_with_backoff 超时 15.199687 s。只把私有目录改为 `$P/r` 后原组全过，超时项为旧例，未变更样本或放宽上限。
- 初始健康、元数据、完整来源、递归干净和 SHA-256 检查分别 0.356、0.095、0.171、0.205、0.418 s。两仓 diff 检查 0.091、0.011 s。复核原树、依赖、递归 pin、制品、隔离配置恢复和计划共 1.303 s。检查无残留窗口 0.053 s，关闭专用 Xvfb 及校验 0.102 s。未独立计时的人工源码、画面判读和历史日志查询不折算为零。

首轮文档自检 0.057 s，核 r2 正文、步骤与裁决、30 个本地链接、8 项发现、两轮 168 项状态和 16 项逐例时间、6 份证据及 4 个文档 blob。主检出差异格式检查 0.081 s。

### PLAN-117 新增的 16 个用例

表中 Rust 为 test profile，末五项为 Python 3，全部断言通过，两轮各例均 ≤10.000 s。含进程、夹具、子步骤和清理。本轮没有新增产品测试。

| 完整 ID | 实际断言 | 首轮 s | 复跑 s |
|---|---|---:|---:|
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::cancelled_input_does_not_spill_into_the_next_workspace` | 鼠标匹配释放、过期 IME 取消 | 0.004894 | 0.006087 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::workspace_records_are_exact_and_slots_are_not_app_ids` | 槽位命令严格解析，拒旧记录 | 0.006532 | 0.008484 |
| `ui::iced::renderer::desktop_host::desktop_workspaces::tests::workspace_switch_keeps_ids_and_has_no_phantom_desktop` | 区界、恒定 ID 与露桌 | 0.006706 | 0.009344 |
| `tests::desktop_interactions::move_menu_uses_window_slot_for_both_pinned_and_running_icons` | 固定与运行图标按槽移窗 | 0.010805 | 0.017026 |
| `tests::desktop_interactions::notification_outside_press_releases_the_panel_only_once` | 通知外点只撤一次 | 0.004001 | 0.006058 |
| `tests::desktop_interactions::running_icons_stay_next_to_workspace_controls_without_overlap` | 两任务项无重叠且分别命中 | 0.007756 | 0.007914 |
| `tests::desktop_interactions::switcher_distinguishes_card_space_row_edge_and_outside_press` | 切换卡片内外、行边界 | 0.008057 | 0.009938 |
| `tests::desktop_interactions::switcher_highlight_tracks_pick_click_and_escape` | 预选、推进、取消与点击命令 | 0.006609 | 0.009544 |
| `tests::desktop_interactions::workspace_add_reprojects_without_following_and_escape_releases_chrome` | 加区不跟随、Esc 收栏菜单 | 0.012522 | 0.019246 |
| `ace_host::tests::p117_shared_candidate_checks_running_host_and_shell_tool_before_launch` | 工具与宿主被替换时拒启 | 0.004815 | 0.003982 |
| `tests::p117_window_modes_preserve_defaults_and_refuse_conflicts` | 默认、显式与冲突窗模式 | 0.003852 | 0.003448 |
| `test_desktop_ux_01.Assembly.test_nested_and_external_entries_cannot_be_masked_by_extra_folders` | 真实嵌套、外部缺项与坏清单 | 0.229344 | 0.266121 |
| `test_desktop_ux_01.HostTrace.test_empty_desk_and_reopen` | 空区、重开及退代拒绝 | 0.029289 | 0.048088 |
| `test_desktop_ux_01.HostTrace.test_panel_mru_and_single_focus` | 面板、MRU 和双焦点反控 | 0.046390 | 0.050709 |
| `test_desktop_ux_01.HostTrace.test_same_count_switch_and_round_trip` | 等窗数切区、旧投影和串键 | 0.043829 | 0.049321 |
| `test_desktop_launcher.DesktopLauncher.test_bash_shared_windows_candidate_and_vue_conflict` | 共享入口和 Vue 冲突 | 0.113324 | 0.135954 |

## 文档增量与下一责任人

以 AutoOS `236d649` 为拟议增量快照，只登记涉及的现有合同，不发布。无新规范文件和已登记目标 ID。计划头的 `supersedes_spec_components` 为以下两份真实路径，`new_spec_components: []`、`touched_goals: []`。设计 13 未更改。

| 项目 | 核对结论 |
|---|---|
| SD-01 · [共享合成 §4](../specs/shell/rqhost-assembly-and-fidelity.md) · blob `126c3eab877f` | 候选拒绝、槽位代次、移动保进程和可见集有实证。面板持有输入、同一提交与失焦后不收错键仍受 F-02、03、05 影响，暂不批准 |
| SD-02 · [P041](../specs/shell/showdesk-ux-polish.md) · blob `9918f0873ec3` | 分区命令、栏序、MRU、正常露桌和快捷键主路径成立。F-04、05、06、07 仍影响返回和界面行为。排除完整选择器不解除 §5.3 进入和关闭归属。不能以外写热切替代交互 |
| 路线与债务 | `docs/roadmaps/autoos-desktop-experience.md` 的 work 说明（`00a68dd6f547`）未变更依赖。拟议 `DEBTS.md`（`bcc57fda37f0`）保留两笔 open，符合未合入事实。返修时补 101、实际反例、重测结果及 143 未决边界，避免把轨迹通过写作全面验收 |

**移交 work。** T-01 保留。重开 T-02（快捷键、轨迹判据）、T-03（输入、投影与配置）、T-04（同版实机、首败与证据更正）。每项按发现号交代修复、永久反控、通过对照和残余缺口。保留 T-05 首轮失败记录，待返修后重新独立复审。T-06 的组合复核、规范和路线发布、归档及清理仍由 merge 负责。禁止用其他 UX 计划替代本案的已批验收。
