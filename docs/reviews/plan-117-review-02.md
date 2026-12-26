# PLAN-117 r2 · 首轮返修后的 Linux 正式复审

2026-12-26（UTC+8） · 第 2 次 · `review_scope: final` · `verdict: needs_fix` · [共享计划](../plans/117-desktop-ux-01-window-regression.md) · [首次复审](plan-117-review.md)

**退回 work。** 壁纸保存仍能删除用户的固定应用和便笺开关。原先捕获的非法 UTF-8 已被正确拒绝，但可读的损坏文件和合法的转义字符串揭示了新的判定错误。下列失败保留原始输入，不以其他场次成功抵消。Windows x64 125% 与 175% 按用户要求暂缓。

## 冻结对象和独立性

主检出 `ae5e181f7d0ed99490a3de93eb257a2cfe4849c3` 的计划 blob `df28dba6174d90e07a4fbd2de6752cadbca44fb8`。由标题到 §9 标题（含）取 UTF-8 原字节，SHA-256 `965ca9dd24ad2595ab76b40b2382ec66e1a36c9f43d8d11aa0f79b73b5dee98f`，与 `dfa6474` 批准的 r2 一致。验收以主检出计划为准。用 `git show acf9c43:docs/reports/plan-117-repair-01.md` 读交接。以下源码行号固定在对应 reviewed_commit。主检出后续 936076d 仅涉及其他计划，签核前再次核本案输入未变。主检出只登记本报告和 §9 回执。

同一会话的 Codex 主审曾参与实施，本次使用独立目录重新驱动真实候选、核查原始记录与归因。另行指派无实施上下文的 Codex `/root/verdict117r2` 独立审阅代码、反例、规范与原始证据并负责最终裁决。只读专项审查 `/root/configreview2`、`/root/outputreview2` 分别查配置、输出与信号。独立审查者未操作 GUI。平台为 Spark Linux ARM64 的 NVIDIA GB10 Vulkan，Xvfb :119、:7117、:171 1920×1200×24 禁 TCP，XTest 注入，仅本轮临时 HOME、存储、笔记数据与配置。未覆盖物理扫描输出、硬件键盘、原生 Wayland 和真实拼音预编辑。

| 原树相对 /home/zpm/autostack/.wt/os-117 | 分支 | base / 首审 | reviewed_commit |
|---|---|---|---|
| auto-os | plan-117-dev | 117a1b11839b0a24a3636dac5c5a6a661235b075 / 236d649 | acf9c43a7cc2416867db70394868971536f04485 |
| auto-ui | os-117-dev | 054fe4b4638af8a74a3d0902b0bef375d4e460ca / 49c1407e | fdd54c16e85ed65a782c21d6d50a574805138120 |

九个依赖在组内 detached，未写 app、组合子模块、AutoLang 或框架源码。完整版本如下。

- `auto-down` · `ec81459e1beb996235032d3f077124276cb858ab`
- `auto-get` · `0b49579e97f08d701b1271f3b40519bd17c5209c`
- `auto-jade` · `acf9780bd427dfb47a1fc849935574c0ce2ac2b7`
- `auto-lang` · `9f5d791fd376bc279acd7a9b56ce62fc7d9faf3c`
- `auto-lookup` · `536787cb1b5a82cd1d801b20361c61be415e33be`
- `auto-man` · `599270eb59ebb91496cabc829ef39daa451a41d1`
- `auto-musk` · `54e9b1689058a704fce691631739361c4067884f`
- `auto-parser` · `1f0973b43a43837f3229ef71b751ac5a1a14ff1c`
- `auto-web` · `f5ea2536d59ec9147fb449eab28cabcbab81c5ae`

`P=/home/zpm/autostack/plan-artifacts/plan-117`，`Q=$P/review-02`，`W=$P/repair-01`。前后核祖先、清洁度、递归 26 个 gitlink 及九仓，逐一比对 P/review-01。初核 0.472 s。签录等同 W/candidate.json，三件重算 SHA-256 0.578 s。复用原普通 dev/debug 增量制品及同版 Shell 生成对拍，不重跑生成器。BLAKE3 取签录，宿主启动按同版校验。

| 文件 | BLAKE3 | SHA-256 |
|---|---|---|
| `auto-ui-tool` | `344ba69c02840a5c6b694493e633e25f5d37cad55fb213ce2129a07df1e5c9dd` | `13f7dd86dd38709407cf877e28fd9456358a8ceeba8a7d1cad5df56953634f89` |
| `ui-desktop` | `5b4cc57c46153b4764263c286aebc6187714705bfc840d8d9e2466c68c8ec210` | `d03164411c0719036d347d30cd23c6ce51e9397b9c86ed8199b78aaabc77c6c0` |
| `auto` | `7101ee57193457d206a3db649325c303a0c753c619e52b38fc0c1c84284c0f3e` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` |

每次在原树执行 `bash scripts/check-app-submodules.sh`、`python3 -B scripts/verify-app-links.py`，29 个 active repo 无缺 pac.at，25 个顶层应用来源通过，桌面登记 32，skip=no_pac_at:0。五项声明的独立可执行文件缺席提示仍在，和本案两应用分列。根变量按组内检出指定。`AUTO_OS_ACE_ENGINE=ace AUTO_DESKTOP_SHARED_WINDOWS=1 AUTO_DESKTOP_RQHOST=0 AUTO_OS_UX_TRACE=1 AUTO_OS_RQ_TRACE=1 AUTO_OUTPROC_STDERR=1 bash scripts/desktop.sh iced --shared-windows --candidate-dir "$P/target/debug"`。每轮确认自建 Xvfb PID，保存顶层、截图和事件，正常结束发送 WM_DELETE_WINDOW。Q 下同前缀 .out 是有时间和行号的操作记录，.trace 是 strace -f 跟踪 wait4、exit_group、kill、tgkill 和信号，子目录有宿主日志、截图与合成数据。脱离这些临时文件也可用下文复现。

## 配置、选择与返回

### 原例复验 · F-01、06、07

B 使用 WINIT_X11_SCALE_FACTOR=1.25、独立 AUTO_VM_STORAGE_FILE 内旧键 `{"shell.dock.pinned":"011-calculator"}`。将 AUTOOS_DESKTOP_CONFIG 指向隔离副本。ROOT 为本次原树 auto-os 的绝对路径，换入后等 1.5 秒以上。以下为初值，两个相对段都拼在 ROOT 后。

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

- F-01 原例通过。用临时文件原子替换，追加 `printf '\n// bad-utf8 \377\n'`，1.85 s 后仍为 344 B，SHA-256 前缀 1b67b76eab190200，与注入原文 cmp 相同。缺末尾大括号和整个文件暂缺时保持原图、未覆写或补建。恢复有效浅色后立即生效，最终还原初值 dea53c90dc84f3e1。独立 NoKey/Empty 对照无旧固定项，坏文件同为 344 B、相同散列，显式选图后仍未改写，Rejected 时面板保持打开。恢复后 ux-appearance 依次 dark=false、true。
- F-06 双槽和两种空槽通过。以 RGB 原字节对 (900,145) 至 (1420,560) 区域取 SHA-256 前缀，深图 83f9950f83ea2d7f，浅图 4b19d11c0df63fac。EmptyLight 保留深图，EmptyDark 保留浅图，Single 仅给旧单值，按指定深图显示。B/ValidSaved.at 仅活跃值与深槽变动。Output/Cold.at 从缺席文件迁入 011-calculator，Old.at 旧单值重开与可见画面另见输出记录。
- F-07 单击通过。B 依次点计算器 (78,74)、便笺 (74,673)、空白 (822,515)，停在同一空白点读 (15,10) 至 (145,748)，初值及清空 7c6fecdfe5782256，两次选择 aece78224a233e12、081c4f0c9bb69532。没有拉起应用。双击后启动真实计算器，1600×1000 调为 1280×800，Ctrl+Alt+N、Ctrl+Alt+Shift+Right、Ctrl+Alt+Right，二区有焦点的槽 1 显示 7（B/Scale.png）。

### R2-01 · 高 · F-01、06 / AC-04 / T-03、04 · 显式保存丢失其他字段

在上述初值中，将最后两个字段替换为以下**同一行**。对照把三个字段按空格处分成三行，值相同。设置端 `apps/auto-os-config/auto-os-config-back/src/project.rs:31–35` 通过 AtomParser 读取。组内 `auto-lang/crates/auto-atom/src/parser.rs:286–325` 每个键值对后跳过空白，允许同行多项。

```text
    wallpaper_path : "ROOT/assets/icons_dark.png" dock_pinned : "012-clock,014-weather" notes_enabled : false
```

右键 (75,72)，选 (96,253)，等到打开操作松手后仍见面板，再点 (610,840)，等待 1.25 s 并回读磁盘。期望仅改 wallpaper_path 与 wallpaper_path_dark。实际 B/Packed.at 的 dock_pinned 和 notes_enabled 在 PackedSaved.at **同时消失**，B/SeparatedSaved.at 两者都保留。AutoUI `crates/auto-ui-runtime/src/ui/desktop_config.rs:290–305,803–819` 以每行第一个冒号识别字段，命中壁纸键即舍弃整行。应按配置语法限定改动到目标字段的值，无法无损保存时保留原文件、提示失败。复验需含同一行首、中、末三种位置、未知字段和注释，保存、重开后逐项读值，同时断言文件未丢其他内容。

### R2-02 · 高 · F-01、06 / AC-04 / T-03、04 · 合法文件被拒、损坏文件被采纳

从深色有效状态切换至同一份浅色配置，在块尾分别插入以下两种内容，每轮先恢复深色。两项独立测试。

1. 合法 `custom_keep : "A\"B"`。B/Quoted.at 中有一个反斜杠。应保留未知键并采纳浅色，实际仍为深图。只把转义引号改为短横线即恢复浅图（Unescaped）。AtomParser:398–429 支持该转义，设置端 project.rs 字符串输出也使用转义。desktop_config.rs:271–288 扫描引号时未处理反斜杠。
2. 未闭合数组 `custom_keep : [`，外层仍有右大括号。应保留上一个有效画面，禁止保存至损坏文件。B/BrokenArray.at 热读后切到浅图。再按 R2-01 步骤点选，B/BrokenSaved.at **包含原本未闭合的数组和新写入的活跃值与浅槽**，选择面关闭。AtomParser:372–395 要求闭合，desktop_config.rs:531–554 只查外壳和冒号两边非空。该例是显式选择后写坏文件，热读本身没有改写字节。

最小回归应同时检查实际画面、选择面失败状态、损坏文件字节、恢复有效输入后重读与旧键迁移边界。不要仅通过允许全部文本或拒绝全部扩展字段来消除一侧失败。

## 共享窗口、业务回读和焦点

### 原反例及对照

- 错工具单列。令 AUTO_UI_TOOL_BIN 指向同组 debug/auto，直接调用实际 ui-desktop --apps-dir "$G/auto-os/apps" --shared-windows。候选预期 344ba69c02840a5c，实际 7101ee57193457d2，守卫在启动应用前拒绝，退出 1（Q/mismatch/replay.log）。健康检查 0.344/0.174 s，宿主 1.221 s。
- A 首次起桌 30 秒没有 WGPU 记录，顶层存在，保留 hostFallback.png，正常关闭，未注入业务。私有显示已换用 :7117 和 :171，先验空闲和归属。一次把输出目录仍传成已存在的 A，mkdir 保护拒绝（0.114 s），未启动 X 或宿主。A2 改用新目录。A2-run.out 为下述 A2 操作记录，Start.log 为宿主。所有以毫秒计的冷开值从双击命令返回后轮询到首帧日志，不是输入到扫描输出延迟。
- A2 唯一可见顶层 0x400002，宿主 3627239。1 倍 1280×800，在 (57,545)、(34,55) 双击，便笺 3631125 槽 1 代 1 表面 6、计算器 3659624 槽 2 代 1 表面 7。便笺生成 44.667 s，Cargo dev 44.698～110.916 s，后端就绪 134.911 s，首帧等待 141.1311 s。计算器 3.4951 s。先点新建，约 1.2 s 后在 (478,170) 点标题，全选、粘贴“甲乙”、End、Left。**首次文本前提失败**，Text.png 在切区前已显示 Untitled，保存时不可变只读 SQLite 仍为空。路由到槽 1 不足以判定真正编辑成功。保留该次不计成功。
- 计算器点 2、+、3、= 得 5。Ctrl+Tab 预选第二项，Enter 到便笺，再次打开 Esc 取消。切换器外点数字未改值。右键任务栏 (320,750)，选 (313,636) 移窗。一区与二区往返、最小化和恢复。按住标题栏 (183,49) 拖至 (205,63)，切区后移到 (311,338) 放开，便笺从 (52,36) 移至 (74,50)，计算器仍在 (90,74)。通知外点关闭按钮未关窗。两次露桌往返后空区 3 按 7，回二区仍为 5，再按才变。Two、Restore、Two2、Still、Return 的结果区域 (177,177,465,254) RGB 摘要前缀同为 168c9b8177。
- 关闭后从露桌双击计算器，3661625、槽 3 代 2 表面 8，首帧等待 3.4982 s。F-05 在 4418、4491 行本区和跨区各一个 ux-activation，紧接的状态直接到二区槽 3，无新进程或一区中间焦点。另验 1120×736 与 1280×800 往返。过期回调重放只用测试夹具，未向真实 IPC 注入伪造事件。
- F-02 在二区 (60,58) 图标及 (850,260) 空白分别右击，焦点为空。7、Esc、再开和外点 (262,568) 不改变计算结果，下次独立点按才改变。Menu、Bg 两组结果区 (212,213,498,275) 分别保持 7ac4115b9b 和 580bb308eb，再点变为 580bb308eb 和 bf9326a66c。F-06 普通区图标菜单 (77,202) 松手后仍见面板，Esc 还焦。主动露桌打开后外点仍露桌，空白菜单 (918,305) 打开、(960,608) 关闭也按来源返回。F-07 反向单击便笺、计算器、空白，对应左侧图标区摘要 44ec07db39、a96bfb90cd、af4b30388f，末次与初值相同。
- F-03 关闭自动重复。Start.log:3804、3827 的 F6 序号 28 在一区按、二区放，后者 drop。3879、3900 的 BackSpace 序号 31 空区按、二区放，均 drop。33 正常配对，34 在 X 根窗松开，回焦后 35 正常。持键关槽 3 的 65 取消，后续新区无可见窗不投递。F-04 先放修饰键再松 D、N（按下后等 90 ms），接正常顺序，D1～D4 交替，N1～N3 区数 4、5、6。开启自动重复、持续聚焦，D 按住 1300 ms 只切一次，下一次主动按键生效。
- Q/A2/standard.log 截止扩展操作前。以 `PYTHONPATH=scripts/tests python3 -B` 导入 test_desktop_ux_01.check_trace，require_loops=2，require_inputs 为 015-notes、011-calculator，require 为 move、switcher、restore、desktop、empty_input、reopen、key_pair、cross_release、empty_release、menu、menu_input、picker_return、picker_exposed、same_activation、cross_activation。88 状态、119 输入、3 轮，原反例断言通过。B 仅要求计算器及 move，41 状态、9 输入，0.089 s。B 文件差异与重开日志初核 0.037 s，A2 和 B 分区像素对照 0.376 s。扩展到完整操作则失败，见下文。

**A3 同区对照。** 新数据根，复用后端编译目录，生成 46.348 s，编译 46.378～46.596 s，后端就绪 68.668 s。打开便笺等待首帧 72.772 s，再等 2.6 秒后新建，等 3.8 秒后点标题。已确认 Text.png 为“甲乙”。本轮少了加区步骤，操作标签 Moved、Two 对应的实际 count=1，第一次保存仅为“甲乙”，不能计作双区验证。再次点标题、全选、粘贴“甲乙”，等 1.91 秒，End、Left 后通过任务项回到笔记，粘贴“中”并保存，数据库 TITLE-RETRY 为“甲中乙”。采用同区两窗核新增反例。末尾计算器下移后，旧坐标 (461,89) 点到了便笺，不能记作关窗。A2、A3 不可变数据库和完整轨迹复读 0.048 s。

**A4 双区正例。** 在 :171 新建独立数据根，唯一顶层 0x400002，宿主 3699934。便笺 3701438（槽 1 代 1、表面 6），计算器 3712885（槽 2 代 1、表面 7）。制备只复用本轮后端工作目录及编译缓存。生成 44.187 s，编译 44.217～44.418 s，后端就绪 65.875 s。双击后分别等首帧 70.1184、3.4952 s。按 A3 的准备顺序，(478,170) 全选粘贴“甲乙”确认后 End、Left。算出 5，验证切换器第二项、确认与取消，点栏上加号 (220,750) 后右键移窗，进入二区时对 count=2、ws=2、focus=2 断言。一区→二区→一区两轮，途中最小化、点栏恢复。Two、Restore、Two2 三图整文件 SHA-256 前缀 4346466b076710e6（核对 0.003 s）。返回后插入“中”，保存，A4/Saved.png 与独立只读 inbox.db 的 SELECT title FROM notes 都是“甲中乙”。A4/rounds.log 以双应用输入、move、switcher、restore 和两轮为必达条件，22 状态、36 输入、2 轮通过。扩展后将计算器移回一区，恢复到原高度再按住 F6 关闭，Check.log:3702、3820 旧按压松手 drop，3825、3830 新按放完整到便笺。A4 轨迹、数据库和区域摘要核对 0.176 s。

### R2-03 · 高 · F-03、04 / AC-02、03 / T-02、03 · 回焦把长按当作新按压

A2 将 X11 自动重复设为延迟 480 ms、18 Hz。在二区计算器前台按住 Ctrl+Alt+D，620 ms 后已露桌，仍按住，焦点移给 X 根窗 270 ms，再回宿主 1250 ms，最后才松。应维持露桌到下一次主动按压。Start.log:4709 首次按下序号 53，4792、4797 失焦与回焦，4802 又产生 shell down 54，4803 已离开露桌，4941 才释放。DHoldIn 与 DHoldBack 对照。与全程不失焦的正常长按不同。另一条数字 7 走菜单时实际进入空区 6，回焦生成 57 但无接收者，不能作为跨窗写入证据。

**实际数字串窗。** A3/Check.log:3303 在便笺按住 7，130 ms 后点栏 (320,750) 进入同区计算器，自动重复 480 ms、12 Hz。3354～3423 的重复为 drop，1250 ms 后 Stay.png 仍为 5。焦点给 X 根窗 330 ms，再回宿主，继续按住 1200 ms。3428、3449 是焦点变化，3456～3619 在没有物理松开或再次按下时新建序号 25，将 7 连续投给计算器。ReFocus.png 显示 77,777,777,777,777。截到设置请求前的 19 个状态和 88 条输入全部通过现有检查器。下层历史释放路径修好不等于满足“重复也不能转投”。

**A4 跨区重复验证。** 保存后仍在一区，按住 7，130 ms 后点 (320,750) 直达二区。Check.log:2889 序号 17 归便笺，2904 后切到二区，2934～3000 仍正确丢弃，Stay.png 显示 5。3005、3026 的失焦与回焦间隔约 330 ms，3033～3198 却已新建序号 18 发往计算器，松键前多次投递。ReFocus.png 显示 77,777,777,777,777。两图结果区 (165,172,468,258) 摘要从 39e54f88e55e 变为 19dff42af108。截到设置请求前 28 状态、74 输入仍被现有检查器接受。检查器第 254～255 行和宿主一起忘掉未结束的按压。

AutoUI `desktop_host.rs:662–669` 失焦清按压，`desktop_workspaces.rs:100–105,192–229` 依赖 repeat 或已有记录。winit 0.30.13 Linux X11 `event_processor.rs:919–943,1348–1350` 在跨焦点后首个真实重复可能没有重复标志，iced_winit 0.14.1 `conversion.rs:233` 又排除合成事件。原测试手工标记 repeat 无法覆盖这条链。要区分外部已松开和仍实际按住两种情况。验收应包括失焦期间松键后正常再按、始终按住跨区/回焦不得重新投递或触发、普通按放和修饰键先松不退化。检查器还需以一次真实按压为边界，不能仅用宿主自己分配的新序号证明没有错投。

### R2-04 · 高 · F-02、05、06 / AC-02～04 / T-02、03 · 壁纸面板下方的切换器仍可提交

按 Ctrl+Tab 保持切换器打开，模拟设置端在有效 desktop 块中更改 `wallpaper_request : "2"`，等待 1.5 s 后按 Enter、Esc。该设置入口见 [壁纸 SD-03](../specs/shell/showdesk-wallpaper.md) 和 auto-os-config 的 auto/src/front/desktop_store.at。预期只有最上层接收操作，不能更换被遮挡的窗或提前退出露桌。A2/Start.log:5393 同时 picker=true、switcher=true、desktop=true、mru=[]。Enter 后下层被提交，picker=true 但 desktop=false。完整轨迹按原命令在 `scripts/tests/test_desktop_ux_01.py:235` 报 `invalid switcher`。A2 此时当前区仅有槽 3。

A3 特意保持同区两窗，从计算器打开切换器，改请求值为 "5"。Check.log:3670 预选时 MRU=[2,1]，3682 两面叠加且 MRU 为空，检查器拒绝。3687 Enter，3690 仍有选择面但已经退出露桌，顺序改为 [1,2]。Esc 后 3702 焦点确已交给便笺。A3/DoublePanel.png、Enter.png、End.png 可见下层切换结果。此例证明下层错误响应，不主张两个应用同时获焦。 A4/Check.log:3239、3272、3277、3285、3292 同样复现，完整轨迹在 3272 行报 invalid switcher。

`desktop_host.rs:894–900` 热请求进入 `desktop_wallpaper.rs:13–24` 只取消捕获，未处理既存切换器。`desktop_workspaces.rs:114–121,399–421` 仍允许 Enter 提交下层，`desktop_rq.rs:450–459` 重新提升窗口并取消露桌。最小复验须有同区两窗的真值对照，既验 Enter、Esc 和外点只作用于顶层，也验面板前后焦点、MRU、临时露桌和窗口身份。应对合法的热请求顺序统一建模，不能通过放松检查器隐藏错误。

### R2-05 · 高 · F-02 同类命中问题 / AC-03、04 / T-03、04 · 任务栏上沿点击穿透

A3 1280×800、1 倍，两窗同区。先在计算器点 Paste 使粘贴输入条展开，再在标题栏从 (170,89) 拖到 (170,286)，实际矩形变为 (90,214,392,530)。点便笺栏项 (268,737)，此处为可见图标的上沿，应还焦便笺且不得改变下层数值。BarDrag.png 到 BarEdge.png 中，焦点仍在计算器，结果从 77,777,777,777,777 变成 777,777,777,777,770，等同按了被遮挡的 0。改点同一项 (268,750) 才在 3915 行还焦便笺（BarCenter.png）。A4 不展开 Paste 时同一上沿亦未激活便笺，数值没有改变。A2 的空区 6 右击 (320,737) 与 (320,750) 同样分别走背景菜单和栏菜单。属旧路径仍不满足零穿透验收，未据此认定是本次新增的退化。

AutoUI `desktop_host.rs:61,1013–1016` 预留 56 px，`desktop_rq.rs:27–31,126–140,484–496,550–598` 依该矩形限位并优先指向应用。该候选实际任务栏可见区上沿约 y=727，输入边界 y=744。按实际绘制和层次统一命中，在上下沿、中心及边外测左键、右键和匹配释放，带下层可变业务值、两档 Linux 缩放复验。

## 输出错误、重开与退出归因 · F-08 / AC-04 / T-04

### 101 和 InvalidSurface

首审 B 1600×1000 的 101 是配置首错后继续取未配置纹理的二次错误。核对 AutoUI `crates/patches/iced_wgpu/src/window/desktop_output.rs:39–102`、同目录 `compositor.rs:271–311,470–488,510–545` 和 `desktop_host.rs:579–615`。零尺寸等待、初建 InvalidSurface 释放后限重建一次、终态不能再取纹理，主循环读失败标志并回收。W/A3/R3.log:17–32 在 1280×800 限内同一首错重建失败，受控退出 1。这个历史失败仍然成立。

- 本轮 Output/Over.log 用 `AUTO_VM_WINDOW=6600x220 WINIT_X11_SCALE_FACTOR=1.25`，创建 8250×275，超过 GB10 限制 8192。LiveResize 在正常首帧和计算器收 7 后以 XResizeWindow 调至同样大小。两次都明确报配置失败、退出 1，无取帧 panic。Output.trace 中 3534944 对 Shell 3536814 和计算器 3539071 均执行 wait4，实际 WTERMSIG=SIGKILL，符合当前强制回收实现，不能当作应用主动保存后退出。超限走不同首错分支。
- 同显示顺序重开 1.25、1.25、1、1、1.25、1，六次都有首帧、单窗口和关闭 0。未再次出现 InvalidSurface。wgpu-core 27.0.3 `src/device/global.rs:2034–2048` 把 Lost、Outdated、Other 归于同一错误。若来自本机 Vulkan 的交换链创建，wgpu-hal 27.0.4 `src/vulkan/device.rs:552–574` 可把 SURFACE_LOST_KHR、INITIALIZATION_FAILED 或 NATIVE_WINDOW_IN_USE_KHR 映入这些分支。历史记录缺底层返回值，无法区分。不归因于单一缩放、超限顺序或跟踪器。
- Output/Old.log 在默认后端下无 device ready 和 WGPU 首帧标志，出现正常缩放事件，OldFallback.png 实际可见图标、旧单值指定的壁纸和任务栏，关闭 0。对照 `WGPU_BACKEND=dx12`（此 Linux 无该后端），默认 Iced 选择路径同样可见桌面且关闭 0。另加 `ICED_BACKEND=wgpu` 则明确 GraphicsAdapterNotFound、退出 1。AutoUI 同时启用 wgpu 和 tiny-skia，iced_renderer 0.14.0 `src/fallback.rs:276–329` 允许软件路径。缺少 WGPU 行不足以证明没有画面。历史 W/A3/R4 缺像素及具体后端标识，只能认定断显和缺少 WGPU 成功记录，不应将它合并进 R3。对照不证明这两轮实际使用的后端或最初失败的内因。
- F-08 按首审要求确认 101 的防护与诊断，不签收限内首错已消失。保留 AutoUI Linux iced_wgpu 首错及 AutoOS 显示环境的开放记录。后续按正常和错误尺寸分组，关联同一窗口、所选适配器、实际输出后端、原生交换链结果和显示存活点，继续验两档出帧及回收。

### 两次 143

重新摘要 P/runC.log、runD.log，与首次复审 SHA-256 逐字相符，末端没有信号或 wait 状态。原启动命令没有启用双参数约束的 90 秒探针。复核 P/review-01/leaf.trace、explicit_code.trace 和 W/termination.trace，同一个 143 可能来自 WTERMSIG=15 也可能来自显式 WEXITSTATUS=143。W 的观察端 exit_group(1) 与外层 143 不一致。W/A3/signal-A.log 最后是探活 3347432 和未完成 wait4，首轮回放无法补足发送方。

本轮在隔离的正常首帧之后，仅向本轮自建显示服务发送 TERM。Output.trace 中 16:16:02.214332 驱动 3522548 发信号，Xvfb 3522585 收 SI_USER、si_pid=3522548，16:16:02.230414 wait 返回 0。随后宿主 3566535、包装层 3566524、启动脚本 3566521 依次 exit_group(1)，观察连接抛 ConnectionClosedError。验证了断显足以让几条链同时断开，但未自然产生外层 143。历史 C/D 仍缺发送者。再次查相应 PID 的用户日志无终止证据（0.161 s），原始摘要及回收记录核对 0.009 s。仍需发生当时的外层执行会话终止记录，或同症状带 si_pid 和 wait 的完整跟踪。此项保留 open。

启动分项如下，单位秒。每次按顺序先跑两道健康闸门。启动墙时从发起到 wait，含观察、交互和关闭，不与驱动总墙时累加。

| 会话 | 子模块 | 来源 | 启动至退出 | 启动链返回 |
|---|---:|---:|---:|---:|
| 错工具 | 0.344 | 0.174 | 1.221 | 1 |
| B/B | 0.81188 | 0.47166 | 74.9349 | 0 |
| Output/Cold | 1.58983 | 1.0485 | 11.0464 | 0 |
| Output/Old | 1.76342 | 1.19654 | 14.7339 | 0 |
| Output/Over | 1.76785 | 1.109 | 7.113 | 1 |
| Output/LiveResize | 1.98233 | 1.22676 | 17.9067 | 1 |
| Output/Restart1 | 2.12118 | 1.19406 | 9.6459 | 0 |
| Output/Restart2 | 2.159 | 1.37456 | 13.6388 | 0 |
| Output/Restart3 | 1.78203 | 1.25068 | 10.9646 | 0 |
| Output/Restart4 | 2.20445 | 0.96353 | 9.8885 | 0 |
| Output/Restart5 | 2.25474 | 1.16121 | 11.4082 | 0 |
| Output/Restart6 | 1.31157 | 0.58709 | 6.2408 | 0 |
| Output/NoVulkan | 1.5979 | 1.43438 | 13.6342 | 0 |
| Output/WgpuOnly | 1.94256 | 1.0667 | 5.7158 | 1 |
| Output/Disconnect | 0.91686 | 0.47949 | 5.8613 | 1 |
| A/host | 0.70712 | 0.39247 | 31.9548 | 0 |
| A2-run/Start | 0.95181 | 0.46441 | 265.6989 | 0 |
| A3/Check | 0.84352 | 0.50641 | 154.2424 | 0 |
| A4/Check | 0.60356 | 0.28535 | 136.8168 | 0 |
| NoKey/Empty | 0.70287 | 0.36795 | 15.682 | 0 |

含私有显示启动、门检、操作、退出和清理的墙时分别为 B 77.653 s、Output 176.023 s、A 33.756 s、A2-run 267.851 s、A3 156.306 s、A4 138.404 s、NoKey 17.449 s。未对单次手势拆分计时。终核原树及依赖 0.463 s，三件签录 0.433 s，输入、差异与七次显示清理核对 0.155 s，均未发现变化或本轮残留。

## 回归、制备和计时

在原组对照 117a1b1、054fe4b4 基线、两轮用例表与实际发现的完整 ID。复用 W/test-ui-prep.log、test-os-prep.log 对应的 Rust test profile 和 W/output-test（rustc --test）。本次构建未运行。再核四份测试程序 SHA-256 0.487 s，见 Q/test.sha。检查 W/runner.py、Rust 用例、Python launcher 夹具及原入口。启动器测试模拟 cargo，原生命令失败对照使用临时返回 23 的桩。日常测试无真实编译、发布制品、按需补构建或新增超时用例。真实打开便笺触发的应用生成及后端编译是单列的业务集成走查，无 auto-lang cargo test 或 docs_gen。

初次检查全机任务与锁，从 16:06:07.476 到 16:08:11.950 记录的占用至放行间隔为 124.474 s，涉及 PLAN-126、ui-294、lang-1481、jade-075 等构建与诊断。遵照空闲时再发起统一测试。原组 UI 与 OS 仓依次 --list，按完整名称去重后 --exact、--test-threads=1，各自单进程测时。runtime 覆盖 desktop_host、shell_projection、desktop_config 及 desktop_protocol 的 shell_client、native_projector、rqhost。编译包全选，OS 选 p064/p113/p117。输出状态机全选，Python 在 scripts/tests 逐个 `python3 -B -m unittest -v <ID>`，另有 `bash scripts/check-app-submodules.sh --self-test`。无 DISPLAY、WAYLAND_DISPLAY、AUTO_OS_ROOT，私有 HOME。过滤计数取发现减实跑，清理包含在用例时间，无单独秒表。

| 模块 | 跑 / 发现 | 全过 | 失败 | 仅 Bash 过 | 发现 s | 执行含清理 s | 墙时 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| `auto_ui_runtime-5263b716e3f1147d` | 119 / 1665 | 114 | 5 | 0 | 0.035776 | 14.355708 | 14.391486 |
| `shell_pack-a0ea955c248dbeea` | 14 / 14 | 14 | 0 | 0 | 0.013280 | 0.167791 | 0.181072 |
| `ui_desktop-34a46ac1e5c80869` | 18 / 50 | 18 | 0 | 0 | 0.013672 | 0.114096 | 0.127769 |
| `output` | 4 / 4 | 4 | 0 | 0 | 0.003174 | 0.006380 | 0.009556 |
| `test_desktop_ux_01` | 9 / 9 | 9 | 0 | 0 | 0.010309 | 0.711080 | 0.721390 |
| `test_app_links` | 12 / 12 | 12 | 0 | 0 | 0.002245 | 1.797295 | 1.799540 |
| `test_desktop_launcher` | 16 / 16 | 1 | 0 | 15 | 0.004556 | 2.237980 | 2.242537 |
| `submodule-self` | 1 / 1 | 1 | 0 | 0 | 0.000001 | 0.036742 | 0.036745 |

**首轮 193 个 ID，173 完整通过，5 失败，15 个缺 pwsh 跳过 PowerShell 子例、Bash 通过。** Q/cases-review.json、union.log。联合 19.513236 s，含启停 19.566 s。长路径运行目录触发五个存量用例 EOF。本次复审未新增产品测试用例。Windows、筛选范围外的分组与合入专属联合验证未执行。

### Linux RQHost 五个 EOF 的独立复跑

首跑 `XDG_RUNTIME_DIR=$Q/xdg`，另开五次仅将此变量改为 `$P/v2`。原二进制、夹具、工作目录和其余测试条件相同。均为 `ui::desktop_protocol::rqhost::tests::` 下完整 ID 的末段。Q/rq-five.json，选择 0.000390 s，含启动、执行和清理共 0.306 s，五项均 1 passed / 1664 filtered。其余 188 个 ID 未在此次定向重试中重跑。原拟再验整组的五次资源轮询因其他构建未放行，各轮首末采样跨度 37.009、36.824、49.513、34.178、52.457 s（另有末次休眠及检查，无精确总墙时），与走查有重叠，不计入测试耗时。最终对受影响的 5 个用例逐个做相同反例的单模块验证。

| 用例 | 首次失败 s | 短路径通过 s |
|---|---:|---:|
| `adopt_unknown_app_reaches_active_without_load` | 0.019160 | 0.020360 |
| `large_frame_falls_back_to_pipe_payload` | 5.020796 | 0.053940 |
| `multi_client_concurrent_adoption` | 0.016207 | 0.040245 |
| `p034_bitmap_channel_inproc_roundtrip` | 5.014888 | 0.114562 |
| `pump_frames_reclaim_and_eof` | 0.019892 | 0.041697 |

`desktop_protocol/rqhost.rs:175,461–463,2505–2506` 为 7 位 PID 构造 `autoos-rq/autodesk-rqhost-t<tag>-<pid>-app-1.sock`。长路径下 auth、bigframe、multi、p034bm、pump 依次为 108、112、109、110、108 字节。主监听路径可建，派生的二级路径均在 `transport.rs:556–557` 调用 `linux_ipc.rs:108–114` 时超过 107 上限，发送 adopt 回复前中断。短路径为 97～101 字节。原目录可核主 socket 及更短 rv 的两个 app socket。该部分未随返修改动，属运行目录边界，非共享桌面路由复发。真实会话均用短目录。

### 计划新增的 41 项

全部使用上述实际 profile，逐项从启动到退出均通过且 ≤10.000 s。按初次报告 16 个原始 ID 做集合差，返修 25 项最长为 0.719603 s，和全案最长同属 picker_ignores_opening_release_and_requires_a_fresh_outside_click。更正 §9 上次计时归类，W/cases-B.json 中该项为 0.582482 s，0.105934 s 对应首轮已存在的 Bash 启动对照。首次报告中对鼠标释放的描述已修正，普通键由专门用例及新走查核验。

| 引入 | 完整用例 ID | 断言 | 复审 s |
|---|---|---|---:|
| 返修 | `ui::iced::renderer::desktop_host::desktop_wallpaper::tests::picker_ignores_opening_release_and_requires_a_fresh_outside_click` | 控件忽略触发菜单的松手，下一次完整外点关闭 | 0.719603 |
| 首轮 | `ui::iced::renderer::desktop_host::desktop_workspaces::tests::cancelled_input_does_not_spill_into_the_next_workspace` | 原用例仅测鼠标释放与迟到的组合输入 | 0.008576 |
| 首轮 | `ui::iced::renderer::desktop_host::desktop_workspaces::tests::workspace_records_are_exact_and_slots_are_not_app_ids` | 合法动词按槽位解析，拒绝多余参数、零值及旧记录 | 0.009567 |
| 首轮 | `ui::iced::renderer::desktop_host::desktop_workspaces::tests::workspace_switch_keeps_ids_and_has_no_phantom_desktop` | 相邻区边界与露桌不生成普通区 | 0.011369 |
| 首轮 | `tests::desktop_interactions::move_menu_uses_window_slot_for_both_pinned_and_running_icons` | 固定和运行图标共用真实槽位且菜单仅出现一次 | 0.017355 |
| 首轮 | `tests::desktop_interactions::notification_outside_press_releases_the_panel_only_once` | 外点关闭通知只发一次命令 | 0.007764 |
| 首轮 | `tests::desktop_interactions::running_icons_stay_next_to_workspace_controls_without_overlap` | 双图标间距 ≥44 px，逐一点击命中不同槽位 | 0.009104 |
| 首轮 | `tests::desktop_interactions::switcher_distinguishes_card_space_row_edge_and_outside_press` | 卡片内空白保留、行尾命中、边角取消 | 0.013248 |
| 首轮 | `tests::desktop_interactions::switcher_highlight_tracks_pick_click_and_escape` | 预选、前进、点击、确认与取消的强调色和命令 | 0.011141 |
| 首轮 | `tests::desktop_interactions::workspace_add_reprojects_without_following_and_escape_releases_chrome` | 加区不跟随，投影切区并由 Esc 释放菜单 | 0.021000 |
| 首轮 | `ace_host::tests::p117_shared_candidate_checks_running_host_and_shell_tool_before_launch` | 真实宿主和工具摘要检查，替换任一即拒绝 | 0.006501 |
| 首轮 | `tests::p117_window_modes_preserve_defaults_and_refuse_conflicts` | 验证默认模式、共享窗、独立窗与冲突 | 0.003958 |
| 首轮 | `test_desktop_ux_01.Assembly.test_nested_and_external_entries_cannot_be_masked_by_extra_folders` | 真实本地子模块、外部缺项、坏清单不误判 | 0.331001 |
| 首轮 | `test_desktop_ux_01.HostTrace.test_empty_desk_and_reopen` | 空区无接收者，拒绝已退代次 | 0.036305 |
| 首轮 | `test_desktop_ux_01.HostTrace.test_panel_mru_and_single_focus` | 拒绝焦点、MRU 或面板与可见性不一致 | 0.053078 |
| 首轮 | `test_desktop_ux_01.HostTrace.test_same_count_switch_and_round_trip` | 等窗数跨区往返，拒绝旧投影及串键 | 0.038246 |
| 首轮 | `test_desktop_launcher.DesktopLauncher.test_bash_shared_windows_candidate_and_vue_conflict` | Bash 候选直启、显式 RQHost 和 Vue 冲突退出 | 0.170518 |
| 返修 | `ui::desktop_config::tests::legacy_migration_requires_absent_file_and_cold_start` | 真缺席才迁移，读取失败不改旧值 | 0.033360 |
| 返修 | `ui::desktop_config::tests::reload_accepts_legacy_single_value_and_two_explicit_slots` | 外写单值、双槽均能生效 | 0.012088 |
| 返修 | `ui::desktop_config::tests::reload_and_save_reject_damaged_config_then_recover` | 非法字节、截断、空文件拒写并能恢复 | 0.017809 |
| 返修 | `ui::desktop_config::tests::reload_empty_slot_keeps_active_image_both_ways_without_seeding` | 双向切换空槽保持活跃图且不播种 | 0.015606 |
| 返修 | `ui::desktop_config::tests::wallpaper_pick_merges_only_active_slot_and_survives_restart` | 重读外写，只改生效槽和活跃值，重启保留 | 0.024012 |
| 返修 | `ui::desktop_protocol::shell_client::tests::shell_theme_preserves_last_color_until_config_recovers` | 坏配置保留壳颜色，恢复后重读 | 0.011246 |
| 返修 | `ui::iced::renderer::desktop_host::desktop_wallpaper::tests::picker_filters_unavailable_files_and_preserves_configured_order` | 候选去重、过滤无效值，保留当前图和默认图 | 0.008049 |
| 返修 | `ui::iced::renderer::desktop_host::desktop_workspaces::tests::desktop_shortcuts_rearm_in_either_release_order_without_repeating` | D/N 两种松序和失焦，按住不重复 | 0.012046 |
| 返修 | `ui::iced::renderer::desktop_host::desktop_workspaces::tests::key_ownership_does_not_revive_after_focus_or_panel_round_trip` | 焦点或面板往返不复活旧按压 | 0.010028 |
| 返修 | `ui::iced::renderer::desktop_host::desktop_workspaces::tests::key_press_owns_repeats_and_release_across_switch_empty_and_close` | F6、退格、空区、重开与正常按放的目标 | 0.012787 |
| 返修 | `ui::iced::renderer::desktop_host::desktop_workspaces::tests::plain_text_and_modified_keys_keep_their_original_wire_channel` | 字符与 Ctrl 组合保持原通道 | 0.011577 |
| 返修 | `tests::desktop_interactions::desktop_blank_menu_handles_escape_outside_click_and_wallpaper_pick` | 空白右键锚、Esc、外点吞掉、壁纸动词 | 0.011295 |
| 返修 | `tests::desktop_interactions::desktop_icon_menu_handles_escape_outside_click_and_wallpaper_pick` | 图标菜单、外点不凑成双击、壁纸动词 | 0.011572 |
| 返修 | `tests::desktop_interactions::desktop_double_click_activates_the_hit_icon_once` | 双击命中项只启动一次 | 0.007282 |
| 返修 | `tests::desktop_interactions::desktop_selection_survives_release_moves_and_clears_on_blank` | 编译面按下、释放、移动选中与空白清除 | 0.009264 |
| 返修 | `tests::creation_and_non_surface_failures_are_terminal_without_retry` | 创建错误与非 InvalidSurface 配置失败禁止重试 | 0.001467 |
| 返修 | `tests::invalid_surface_released_before_single_retry_and_only_replacement_presents` | 先释放旧面，仅重建一次，只呈现新面 | 0.001393 |
| 返修 | `tests::persistent_failure_rejects_frames_and_redraws_until_session_end` | 连续失败禁止取帧，退出后解除锁存 | 0.001814 |
| 返修 | `tests::resize_requires_new_configuration_and_zero_extent_waits` | 零尺寸等待，调整失败拒绝呈现 | 0.001651 |
| 返修 | `test_desktop_ux_01.HostTrace.test_existing_window_activation_commits_only_final_focus` | 拒绝跨区已有窗激活的中间获焦 | 0.043761 |
| 返修 | `test_desktop_ux_01.HostTrace.test_empty_press_requires_hidden_windows_and_matching_drop` | 仅有隐藏窗的空区按下成立，转区松键须丢弃 | 0.058404 |
| 返修 | `test_desktop_ux_01.HostTrace.test_key_pair_and_cross_workspace_release` | 同窗按放配对，拒绝跨窗松键 | 0.056589 |
| 返修 | `test_desktop_ux_01.HostTrace.test_menu_shortcut_and_focus_cancellation` | 菜单期间不投应用，焦点丢失后释放失效 | 0.043037 |
| 返修 | `test_desktop_ux_01.HostTrace.test_picker_restores_entry_mode` | 两种返回归属，拒绝错误恢复 | 0.050383 |

自检补记。首次组合读轨迹 0.057 s，包括 A2 正例和完整轨迹的反例。该次附带读取了仍在启动的 A3 片段，尚无两轮，不计为完成样本。A3 结束后重新读完整数据，双区验收以 A4 为准。初次报告表格、相对链接、九仓标识、逐例计时及计划历史完整性校验 0.028 s。

## 逐项结论与规范裁决

| 复审对象 | 二审结论 | 验收归属 |
|---|---|---|
| F-01 | 非法字节、截断、热删和恢复原例通过，合法转义、坏数组与无损保存不通过 | R2-01、02 |
| F-02 | 背景两个菜单的原例通过。叠层和任务栏上沿仍可穿透 | R2-04、05 |
| F-03 | 普通按放、关窗和跨区释放原例通过，持键失焦后重新投递失败 | R2-03 |
| F-04 | 先松修饰键和持续聚焦的长按通过，失焦回焦时同次按压再次触发 | R2-03 |
| F-05 | 露桌激活同区及跨区已有窗原例通过，未见新的进程或中间焦点。叠层另列 | R2-04 |
| F-06 | 旧单值、双槽、两向空槽、两种返回通过。保存及叠加请求失败 | R2-01、02、04 |
| F-07 | 两种顺序的单击选择、清空和正常双击通过 | 保留证据 |
| F-08 | 阻断未配置取帧及显式失败路径通过，限内偶发首错、历史 143 来源仍待查 | 继续跟踪，不销债 |

AC-01 的装配、单宿主和两项实际业务通过。AC-02 的正常往返见上文，但回焦重复及叠层改变焦点不通过。AC-03 出现真实错投与点击穿透。AC-04 存在配置丢失和界面行为错误。热态 200 样本仅引用同版返修 A3 的 29.212/39.246/45.660 ms（P50/P95/P99），本次没有重新测量该性能组。未受影响的启动器、设置、网格、主从平铺、四张卡与空曲库只保留 `236d649:docs/reports/plan-117.md` 的基线和分工，不当作本轮通过。组合债和原路线的其他计划均未变更。

| 冻结增量 | 复审裁决 |
|---|---|
| SD-01 · [共享合成 §4](../specs/shell/rqhost-assembly-and-fidelity.md) · blob `3d0a986d5c97add012719240c4c90df9be60270e` | 认可候选、代次、释放和失败路径证据。R2-03～05 与重复键不转投、顶层独占、可见和命中一致的要求冲突，不批准发布 |
| SD-02 · [P041](../specs/shell/showdesk-ux-polish.md) · blob `50b0cc26206d56f5e7bea74130ed23951214baea` | 选中、正常往返、空槽和单次激活成立。R2-01～05 违反配置保真、返回归属或栏上操作，不批准发布 |

两条 supersedes_spec_components 仍为上述现行源，new_spec_components 与 touched_goals 为空。路线状态与 DEBTS 的变更限于工作走查和开放项，尚未放行。无旧 specs.json 写入。合入时仍需按实际裁决更新路线、台账及版本，当前不发布或归档。

**交还 work。** 首次测试分别观察单个面板、一次正常释放及逐行标准配置，未覆盖合法同排字段、两面叠加、物理长按跨焦点和遮挡边缘。后续先保护配置，再修持键和层次命中。T-02 补能区分一次物理按压与多次事件编号的反例及叠层断言，T-03 修正解析保存、焦点、层级和栏的命中，T-04 同版回放全部新失败与已过对照。保留 T-01，重开 T-02～04，T-05 未通过，T-06 不得启动，进度 1/6。本轮仅复审，没有修改产品、合入或推送。
