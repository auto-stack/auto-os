# Known debt and verification limits

## OS093-CALAMARES-ABOUT-CONTRAST · Aunix 安装器 About 标签对比度低（open）

- **归属** auto-os-distro 安装器品牌。 [PLAN-093](archive/093-aunix-branding.md)
- **复现** 在 VMware 以候选 ISO 进入 Live，打开 Install Aunix 并等待欢迎页渲染。1280×800 截图左下角的 About 标签在墨绿侧栏上约为 1.30:1，进度和完成页也可见。已检查其他安装导航文字和发布说明入口，安装全流程通过。
- **关闭条件** 在同一入口复验 About 的默认、悬停和键盘焦点可见状态，按普通大小文本核对至少 4.5:1，并实际打开 About 对话框。

## OS-LINUX-COSMIC-LOCK-INPUT · 锁屏及桌面部分按键被拦截（open，关闭Orca后桌面输入已恢复，待锁屏复验）

- **Owner / 验证归属**：auto-os-distro Linux平台，M1的V-05/AC-07锁屏/解锁及实际输入验收。本轮先做现场诊断；没有修改发行版源码、升级组件或重开已归档086，若需源码修复另立Plan。
- **复现**：2026-12-01晚用户截图，visus锁屏密码框光标仍动，部分字符`wznj.;/7890-`可输入、其他字符无效，无法输入完整密码。Windows切ENG、点击密码框、按松左右Ctrl/Alt/Shift/Win后用户反馈仍复现。SSH仍可正常登录，区别于此前整机s2idle失联。
- **现场证据**：22:13～22:18CST SSH确认sshd active、uptime约7h；visus的Wayland会话3仍active，cosmic-session1260/compositor1320/locker1438均存活。1438是用户会话内locker，不是首次登录greeter；实际二进制报告`cosmic-greeter 0.1.0 (git commit epoch-1.2.0)`，Nix包名为1.2.0。用户xkb_config及系统X11布局均us/pc104，无fcitx/ibus进程。一次只读EVIOCGKEY快照中左右Ctrl/Alt/Shift/Super均false；仅输出修饰键布尔值，未读取/记录密码或普通键事件。
- **红字边界**：22:10:22两条locker日志均为`SleepVerbNotSupported: Sleep verb 'suspend' is disabled by config`；最近相关日志未出现实际PM suspend进入。它证明挂起被拒绝，不能据此认定输入缺陷根因，禁挂起和保留锁屏策略继续保持。当前`loginctl LockedHint=no`也不能替代实际锁屏画面判断。
- **排查方向**：需区分宿主/VMware送键、来宾设备事件、compositor路由/状态、locker文本控件。上游[#589](https://github.com/pop-os/cosmic-greeter/issues/589)报告焦点/Enter/Backspace问题，[#2702](https://github.com/pop-os/cosmic-comp/issues/2702)报告输入法grab；本机只有部分字符失效且无输入法进程，均未证明是同一根因，不能直接套用修补或重启compositor。
- **恢复尝试**：22:17:22通过同一visus的SSH执行一次`loginctl unlock-session 3`，exit0；桌面/锁屏进程PID保持，无重启、杀进程或注销。随后/run/user/1000/cosmic-greeter-3.lock已消失，同秒PAM对话channel closed，符合locker收到Unlock后终止当前认证对话；这几条PAM错误不能反推为用户又输错密码。用户随后确认已回桌面但仍丢相同按键，因此不是密码框独有问题。本轮没有编译/产品回归或ISO/系统模块修改。
- **分层采样**：经用户配合，在/dev/input/event0以只读、非独占方式统计公开测试键，A/B/C/W/Z/7的keydown各3次全部到达内核；其他键事件丢弃、不保存，未采集真实密码。用户完成后Ctrl+C结束本诊断进程，finally输出6项计数并关闭fd，KeyboardInterrupt是主动结束观测，非产品故障。没有抓取独占键盘、注入按键或把人工观测伪装为自动回归pass。此样本证明测试键在内核之后被拦截/丢失，不支持将其直接归因于宿主未送键。
- **Orca干预与用户验证**：进一步发现用户会话Orca50.2 PID1506已自启动，org.a11y.Status.ScreenReaderEnabled=true。其[官方结构导航按键](https://help.gnome.org/orca/commands_structural_navigation.html)占用大量字母与1～6，和7890仍可输入的模式高度相符。22:23:10经用户会话D-Bus将ScreenReaderEnabled设false；cosmic-session日志Stopping screen reader，Orca进程退出，1260/1320/1438及用户应用保留，无需kill/restart compositor。用户随后明确反馈“现在全部都能正常输入了”；先前单独SSH解锁不能恢复输入，关闭Orca后则恢复，确认本次桌面丢键与Orca的按键拦截有关。谁在何时开启、其导航拦截为何扩展到密码框的细节仍未定位，不直接归因于某个上游代码缺陷。
- **持久性与范围**：at-spi2-core2.60.7进程实际DCONF_PROFILE=/nix/store/21fxlgwi4hnv4kcy85is3xy7jpv9kbhr-cosmic-session-1.2.0/etc/dconf/profile/cosmic，内容user-db:cosmic、user-db:user；按此profile读取/org/gnome/desktop/a11y/applications/screen-reader-enabled=false，运行D-Bus也false，证实本次关闭已写入visus的COSMIC用户配置。直接SSH的默认dconf profile为空不能代替此查询。实际gsettings-desktop-schemas50.1该键默认false，不能据已有账户运行true断言ISO默认启用；谁在何时开启尚未定位。用户确认恢复后新SSH只读回查（0.4494503s）仍为D-Bus false、实际COSMIC profile false、无Orca进程、sshd active且桌面PID不变；无构建或新增自动测试。AT-SPI总线IsEnabled未关闭，辅助功能软件未卸载，系统挂起禁用及锁屏保留策略不变。关闭状态已持久化，但尚未通过注销/重启验证；后续实际锁屏/密码解锁及重复验证仍pending，不标记本债已关闭。
- **关闭条件**：保留会话前提下定位丢键边界，证明桌面输入与锁屏完整密码输入/解锁均正常；使用公开非秘密测试串采样，不记录真实密码。修复需绑定实际COSMIC/VMware版本并完成重复锁屏/解锁验证，不能以一次SSH解锁、重启后暂时恢复或只保留SSH可达关闭缺陷。

## OS086-VMWARE-S2IDLE-RESUME · 来宾睡眠后无法唤醒（open，已规避）

- **Owner / Plan**：auto-os-distro Linux平台；[PLAN-086](archive/086-installed-login-defaults-iso.md)。2026-12-01现场，Windows上的VMware Workstation26.0.0 build25388281，NixOS26.05/Linux6.18.57、COSMIC Idle1.2.0、UEFI/e1000e/3D虚拟机。
- **已确认现象**：上一启动日志11:07:25依次为logind请求suspend、systemd冻结user.slice、systemd-sleep执行suspend、内核`PM: suspend entry (s2idle)`；此后无正常resume记录。SSH、Tools心跳及控制台输入恢复均失败。用户明确授权后一次hard reset恢复，用户数据/配置校验值保留。
- **触发源与根因边界**：CosmicIdle用户配置目录为空，虚拟机识别为接通电源；对应epoch-1.2.0源码默认接电空闲30min、熄屏15min，并监听Wayland seat idle。桌面空闲触发为高置信解释，SSH执行命令不会自动重置该桌面输入计时；日志没有唯一标识发起者，不能冒充已证明具体调用方。`source ~/.bashrc`仅设置PATH，不包含挂起命令。
- **未定位部分**：日志止于进入s2idle，不能区分睡眠进入阶段卡住与唤醒事件/恢复阶段失败，未证明具体内核、虚拟设备或VMware组件缺陷。已冻结user.slice及进入睡眠是正常流程的一部分，不以此单独证明死锁；没有内核dump/唤醒调用栈。
- **当前规避**：VMware模块四种AllowSleep*=false（实际键为AllowSuspend/AllowHibernation/AllowHybridSleep/AllowSuspendThenHibernate），当前VM及PLAN086最终ISO均包含；CanSuspend/CanHibernate现场返回no。锁屏保留。此举关闭触发路径，**不等于已修复或验收睡眠恢复能力**。
- **关闭条件**：在独立可恢复测试VM中确定触发者及失败阶段，绑定内核/VMware/虚拟硬件版本，完成挂起与唤醒后桌面、输入、网络、SSH、Tools恢复验证并保留诊断证据；不在用户工作VM上重复挂起取证。若产品长期不支持来宾睡眠，则在对应支持规范中明确排除，不能仅凭禁用选项把底层恢复缺陷标为已修复。


## PLAN-060 批回归记录（2026-11-05，batch regress due check）

- **VERIFY-APP-LINKS-STALE（open，owner=本仓 verifier 维护）**：
  `scripts/verify-app-links.py` 以 `docs/reports/v0.6-app-import.json` 的
  **固化 import SHA 表**为 gitlink 断言源——任何后续 pin 前进（053 calc 起、
  056–059 批、060 批三产品）都会在此失败（当前首断点
  `Incorrect gitlink apps/auto-calc`）；脚本自 `57b2910` 未随 pin 前进更新，
  属预存陈旧（060 落地 dd6c1d7 前即失败，与本批无关——本批断言面在
  auto-calc，非 060 三产品）。关闭条件：verifier 数据源改为
  "manifest+SOURCE-IMPORT 溯源 + pin 变更由各批收据登记"或每次 pin 落地
  同步刷新 import 表（owner 裁定其一）。过渡期组合完整性以
  `check-app-submodules.ps1`（exit 0）+ 各批健康门为准。
- **060-.batch 腿实录**：check-app-submodules（main）exit 0（唯一 MISMATCH
  =apps/auto-charts 他会话 WIP）；verify-app-links 失败如上（预存）；
  本批自身门（三产品原门+主题套件 5/5×3+组合腿）全绿见
  archive/060 收据与 docs/specs/apps/product-theme-batch-060.md。

## PLAN-876 桌面入口迁移（2026-10-28，本仓首次按新归属登记）

- **OS876-APP-EXE（closed，2026-10-28 phase）**：`028-launcher` / `036-tetris` /
  `037-klondike` / `038-minesweeper` 在 `pac.at` 声明 `desktop_exe:`，但 clone 不携带
  产物（各仓 README 明写 `auto build -r rust` 生成）。**裁定：四者在 `apps.manifest`
  显式 `"launch": "vm"`**（解释态定版，双击可开）；desktop-health 的
  `declared_exe_missing` 现排除 `launch:"vm"` 条目（单测
  `vm_launch_is_not_reported_as_missing_artifact`）。出产物后删掉该字段即回到原生，
  无需改代码。
  **验收（main `1cf6b9f`）**：boot `registry=30 desktop_visible=29 skip=no_pac_at:0
  declared_exe_missing=- apps_empty=0 orphan_icons=0`；MCP `launch 038-minesweeper`
  → `[session] launch_app(inproc)`，窗口正常（截图 `tmp/autoui-screenshot-1793181690813.png`）；
  `cargo test -p os-desktop` = 7 passed（含 vm 过滤单测）。
- **OS876-SUBMODULE（closed-with-cause + guard，2026-10-28 phase）**：24 个 app
  子模块工作树曾被清空（只剩 `.git` + 索引成批 `D `），致注册表 30→4、`faces=0`。
  已恢复（取证 `auto-lang/tmp/autoos-apps-state-20261028-152823.txt`、备份
  `D:\autostack\tmp\auto-os-apps-stale-20261028-152844`）。**根因（证据重建）**：
  2026-10-22 产品目录改名（`57b2910`，24 个 gitlink 改名）后，`.git/modules/apps/`
  仍留旧名模块（`011-calculator`…）且其 `config.worktree` 指向新路径；改名后的
  重新登记/半程 checkout 让索引保留条目而工作树未落盘——即"索引满、文件空"的
  批量 `D ` 签名（模块 reflog 仅 `clone` + 本次恢复的 `reset`，无正常检出记录）。
  5 个无 `.git` 的残留目录（10-13 时间戳）是同批迁移未清完的另一形态。
  **守门**：新增 `scripts/check-app-submodules.{ps1,sh}`（三面检测：未初始化/指针
  不匹配、批量暂存删除、manifest active repo 缺 pac.at；`-SelfTest` 自证），并在
  `AGENTS.md` §2 submodule 纪律登记；运行期面为 `[desktop-health] apps_empty= /
  skip=no_pac_at:`。残留观察：旧名模块目录仍在 `.git/modules/apps/`（不影响运行，
  未清理以保全 git 数据）。
- **OS876-TERM-TICK（open，跨计划）**：`auto-term` 重启后 `handler_App_Tick` 持续报
  `RuntimeError("future_all/race: empty or invalid future list")`（crash ip=0x22da）。
  auto-lang `docs/plans/KNOWN-DEBT-AND-RISKS.md` 的 P723-D1 是同一现象的旧记录；
  修复归终端 app + VM future 语义，本计划只登记指针。
- **OS876-USE-DIAG（open，转派）**：`widgets-gallery` 启动多条
  `[AUTO-USE-DIAG] P-15 use 模块 '{ package' 解析失败`（`use { package "official"
  ... }` 形态）。属语言侧 `use` 语法/plan 664 解析线，本计划不修；闭合需在 auto-lang
  侧定位后回填本行。
- **OS876-DOC-SWEEP（closed，2026-10-28）**：`apps/auto-syslog/README.md` 旧入口命令
  已改（该文件实为 auto-os 仓内跟踪文件，`kind: local`，非子模块）；`ui_desktop boot`
  叙述同步改为 desktop host。全仓当前面已不含旧 example 形态入口命令（引用 = 0）。

## Plan 051 合入后真实 VM 检查（2026-10-28）

- **OS051-RUN-VIDEO（open）**：迁后三仓构建并启动桌面成功，但 `030-video-player` 在 `apps/auto-video/src/front/playlist.at:124:8` 报 undefined variable，阻止该应用构建。尚未定位导入/样式解析原因，也未与旧组合对照；不可直接认定迁移回归。闭合需定位原因并验证实际视频入口与媒体交互。
- **OS051-RUN-MEDIA（open）**：Music `/api/media/scan`、Photos `/api/photos/scan` 的 back proxy 返回 404 no-route；空媒体视图不能充当扫描成功。闭合需核对后端路由/调用契约并完成真实有内容的扫描验证；尚未与旧组合对照。
- **OS051-RUN-STACK（closed）**：真实独立 `auto run -r vm` 暴露 UI 工具 Windows 主栈 1 MiB 导致 `0xc00000fd`；auto-ui `5a89bfd` 加入工具 owner 的 64 MiB 主栈链接策略，普通 Cargo 重建及 PE 检查通过，相同入口真实按钮运算 `2+3=5`。桌面内计算器也通过；不代表所有 app 通过。

输入提交、命令、产物/截图 hash、证据路径与范围见 [051 实测收据](attachments/051/runtime-check.md)。原始证据仅本地保留。


## v0.6 应用独立化（2026-10-04）

- **V06-APP-001（既有基线/范围外）**：当前开发组缺少旧 manifest 引用的 Musk 与 Jade Garden 外部应用根；注册表产生对应跳过警告。四大主力应用按用户决定暂不迁移；完整 v0.5 恢复后对齐实际仓与入口。新 21 项产品入口不受此项影响。
- **V06-APP-002（运行验证范围）**：未执行 21 项完整 GUI/后端/媒体交互；本机无可用 Auto CLI/桌面二进制。本轮验收为仓库组织与接线，不把路径探针称为双端运行验收。下一阶段逐 app 使用 autoui-verifier 验证。
- **V06-APP-003（知识/发布工程）**：Notes 暂以固定 AutoDown 子模块携带 engine 源码，StyleKit 为固定 vendor 快照。统一 package/install 成熟后可改为版本依赖；本轮不改包管理协议。终端历史证据日志很大， fresh-clone 验证以浅/过滤/稀疏模式获取同一 pin，正式配置不改。
- **V06-APP-004（恢复任务）**：五个 OS 目录转 gitlink，隐藏 v0.5 修改须先导入对应产品 source-sync，再合产品开发线并更新 OS pin；禁止用旧目录覆盖新产品，父仓文件/目录冲突按应用处理。临时计划编号待主机恢复后登记，避免占用不可见计划 ID。

## OS053-OUTPROC-CARRIER（2026-11-03，PLAN-053 review G-2）——✅ 已闭（PLAN-055，2026-11-05）

桌面组合式 outproc 应用的主题策略推送端到端（attach→推→applied 回读→
重连重推→stale 分列）协议两端点已实现并有单测（帧 17/18 roundtrip、
Hello `theme-policy/1` caps、零装载 adopt、`theme_pushed_rev` 判定），
但无 outproc app 二进制载体可端到端实证（calc 为 vue/vm 单产品；外部
自采纳客户端的 Hello 未达桌面 broker——Plan-500/694 代 spawn 机制）。
**闭环条件**：存在 outproc 载体 app 后按
`plan-artifacts/plan-053` probe-t05 四腿重测（该 scope 已按 delete-at-
merge 删除；重测脚本逻辑见 PLAN-053 归档页 §9 回合2 记录）。owner：
宿主主题域后继计划。

**闭环（PLAN-055 T-03/T-06）**：真实载体 = auto-clock a2r exe（嵌入包
digest 与宿主 catalog/Spec 三重同一 `9fa07742…`），隔离 probe 四腿全绿
（attach 推送/变更广播/重连取最新/受控 stale 分列）+ 具名拒绝保旧恢复腿
+ 真实 OS 事件窗口腿（G-1 同批闭合，备份/finally 精确恢复读回 1/1）。
协议修复随批：Hello 双尾段歧义（surfaces 段恒显式规则）。证据：
PLAN-055 归档页 §9 T-03/T-06/修复轮收据 + 宿主页 SD-05/G-2 节
（053 probe scope 不复活，本批 probe 为独立新证据）。

## 2026-11-03 主题后继认领（已关闭，2026-11-05）

[PLAN-055](055-clock-theme-and-host-evidence-closure.md) drafting r1、0/11认领053的G-1真实OS事件hold与OS053-OUTPROC-CARRIER（G-2）闭环；真实clock为第二产品/载体候选，T-01先有界核验现生成→adopt/broker可行性，036正式渠道随后消费。协议单测/standalone config轮询不代真实载体；系统设置仍须执行到该腿时获具体窗口许可。当前未实测/修复、两项不标closed，不释放原持有。054八产品装配不承担该主题工作。

**关闭（2026-11-05）**：PLAN-055 交付 r1（T-06 窗口获准执行+finally 精确
恢复；G-1/G-2 双闭，见上行与宿主页），正式 pin `3495671`，计划 archived。

## THEME-PRODUCT-ROLLOUT（2026-11-03，仅立约）

manifest 28实际入口的主题差额现全量登记在[Design03](../design/03-product-theme-rollout.md)：053/calc已有限交付、055/clock待做；余26分056生产力八、057工具六、058媒体三、059Reader一、060游戏三、061外部五。新计划均drafting0/9，未实施，不标closed。Musk/Jade等外部入口与syslog local保留分母；多产品clone领先OS pin且Reader/jade-edit有WIP，不能用旧pin/Demo覆盖。056最终pin等054交付再叠主题，Reader等007正式表面；其他批次无此全局前置。036仍在实施/复审修复，完整交付后再消费其新发行渠道；仅所需outproc腿接055，G-1/G-2仍归055，不释放原持有。


## RQ-W-066-REMAINDER（2026-11-10，OPEN/已立约未实施）

[OS068 r1](068-windows-rq-remaining-fixes-and-full-acceptance.md)认领066 canonical全部R-01..07余项：7Demo源红、041解析/编辑IME、chat links生成、N8的018/025/029、全产品业务六格、release终值/物理上屏/GPU/高刷及旧驱动路径。066归档保持，不重开，不据其AC-02 partial签完整Windows M1。关闭须068全部required逐ID/预算/设备证据、独立终审和正式交付；缺设备或仅owner记录不能关。068最终重建等语言1003正式C，989消费完整结果；不让989顺手修生产。

## AutoIME Windows 试用反馈（2026-11-25，已归入 078）

以下四项安装版反馈由 PLAN-078（归档于 `docs/plans/archived/078-autoime-windows-daily-use-closeout.md`）统一承接，均已按验收证据关闭（2026-11-25）：V-01 显式触发/排序（`s`→是、`SQ`→SQLite）、V-02/V-04 跨进程学习与失败撤销（689 检查）、V-05 个人术语 CLI 与事务（manager 34/34）、V-06 横排候选/边框/点击（fixture 29/369）。交付包 9CC83C36… 与已安装 DLL/引擎/部署工具逐字节一致，`run-t07` 27/27。

### AUTOIME-EN-TRIGGER · 中文模式的英文术语触发与排序（closed 2026-11-25）

用户输入 `s` 时第一候选是 `SQLite`，第二项是「是」。多次选择「是」后，它才升为首选。`experimental/autoime/shared/resources/autoime_en.dict.yaml` 中该条为 `SQLite<TAB>sqlite<TAB>700`，主方案挂载 `table_translator@autoime_en`，设置 `enable_completion: true`、`initial_quality: 0.1`。因此输入小写 `s` 即可按码前缀召回，合并后的实际排序仍能超过中文候选。现象限于已复现输入，不能据配置值推断所有英文词都优先。码表小写 `sqlite` 与提交文本 `SQLite` 是两个字段。

用本机已安装的 librime 1.13.1 和随包 `autoime_pinyin` 0.2.0 复现。方案 SHA-256 前缀 `F398176CE7E1`，英文码表 `0F4FD81D0ADF`。以安装包 `data` 为共享资源，将 `resources` 的 YAML/TXT 复制到全新临时用户目录，逐键调用 `process_key` 并枚举前五，每例先清空组合。大写字母以现有 KeyRouter 的大写 keysym 与 Shift mask 回放。全程未选词、未读取日常用户词库。13 例诊断进程退出 0，准备到引擎会话就绪 2.764 s，含清理总计 2.781 s。以下为主要证据：

| 输入 | 候选表现 |
|---|---|
| `s` | `SQLite`、是、说、上、时 |
| `sq` | `SQLite`、事情、申请、时期、社区 |
| `sql` / `sqlite` | `SQLite` 首选 |
| `SQ` / `Sq` / `SQLite` | 组合收到原样大小写，无候选 |
| `autoos` / `ros` | 分别为 `AutoOS` / `ROS 2` 首选 |
| `AutoOS` / `AutoScape` | 无候选 |
| `autoscape` | 前五为 啊、阿、吖、锕、嗄，无 `AutoScape` |
| `nihao` | 你好首选 |

归并时优先处理触发条件和默认排序。中文模式下 `s` 不触发英文术语，普通中文输入优先，无需个人学习才能改正主路径。英文术语至少匹配两个输入字符，并优先采用显式声明的区分大小写的触发码，例如 `SQ` 可匹配 `SQLite`，`s` 和大小写不符的前缀不可匹配这条触发码。现有小写码与新触发码如何兼容需一并决定。主方案 `speller/alphabet` 当前只列小写，现有 `ros → ROS 2`、`autoos → AutoOS` 已有首选回归用例。批次应明确保留哪些完整旧码及有意调整哪些排序断言。关闭时在空用户库验证中文优先、单字符无术语补全、正确/错误大小写成对输入，以及中文全拼、简拼、确切旧术语码和显式短语控制。

**用户补充的必修项：空用户词库下，中文模式新组合输入 `s` 时，「是」必须为第一候选，SQLite 不出现。** 不能靠用户先选几次，也不能为 `s` 写入个人显式短语。定向验证已用 1.13.1 安装版引擎在新临时词库中执行。复制默认方案，单独将 `autoime_en.enable_completion` 改为 `false`，用独立方案 ID 加载，`s` 前五为「是、说、上、时、谁」，`sq` 无 SQLite，`sqlite`、`ros`、`autoos`、`nihao` 原首选保持。这是先修当前困扰的可行改动。它让所有英文别名只接受完整码，后续 `SQ` 等显式前缀与大小写规则仍需单独验证。试验未部署到日常安装。

### AUTOIME-CANDIDATE-LAYOUT · 横排候选与边框（closed 2026-11-25）

用户希望候选从左到右排列，浅色背景上也能看清边界。当前 `experimental/autoime/windows/ime/candidate_window.cpp` 按候选数分行，鼠标仅用 Y 坐标换算行索引。背景为 `#FAFAFA`，蓝色 `#2B6CF0` 用于当前项高亮，`Paint` 没有绘制外框。

期望默认横排候选，预编辑可独占顶行。加可辨识的蓝色细边框与微蓝的白灰底，保留当前项与普通项的辨识度。显示区不足时按工作区换行或作等价布局处理，仍保留当前页标签、顺序及全部候选的可选性。绘制、点击命中及高亮共用候选矩形，保留快照版本检查、编辑器焦点和光标锚定。关闭时覆盖长术语、窄工作区、屏幕边缘、高 DPI、键盘与鼠标选同一项，最终在浅色和深色宿主背景验收。协调 [076](076-autoime-segment-selection-learning.md) 的“分词”按钮及点击区域，主题配置后续再规划。

### AUTOIME-TERM-MANAGEMENT · 术语来源、学习与编辑入口（closed 2026-11-25）

| 数据 | 现在的位置与行为 |
|---|---|
| 内置英文术语 | `experimental/autoime/shared/resources/autoime_en.dict.yaml`，安装包中的对应文件在 `resources/`。内含 `SQLite`、`AutoOS`，未收录 `AutoScape`。主方案里 `autoime_en.enable_user_dict: false`。 |
| 内置中文项目术语 | `experimental/autoime/shared/resources/autoime_terms.dict.yaml`，逐音节拼音码，独立 translator 同样关闭用户学习。 |
| 普通拼音学习 | 主 `script_translator` 使用 `autoime_user`。英文模式直输由宿主接收，重复输入 `AutoScape` 不会将它写入内置英文术语表。选择已有英文别名也不会通过该 translator 学习英文词频。 |
| 个人显式短语 | `%LOCALAPPDATA%\AutoIME\rime\custom_phrase.txt`。已有 `autoime-config phrases list/add/remove/import/export`，修改通过 072 的部署事务生效。码支持小写字母，提交文字保留大小写。 |

现在快速加入个人候选可用 `autoime-config phrases add --code autoscape --text AutoScape`，用 `autoscape` 查候选。该入口是精确短码匹配，不提供 `AutoScape` 大小写前缀触发，也不编辑共享术语表。维护内置默认条目应从仓库作者源修改并重新部署，安装目录资源和运行时编译产物由部署管理。见 [072 归档](archived/072-autoime-ace-phrase-manager.md) 与[短语管理规范](../specs/autoime/phrase-management.md)。

归并时决定是否为用户提供可查看、增删、导入导出的独立术语覆盖层，复用 072 的部署与校验，并评估 [074](074-autoime-av-phrase-ui.md) 是否承接界面。若加入英文学习，需另定义明确的学习动作、读音或触发码、去重及撤销规则，避免把无关的英文直输或宿主文本写入词库。验收候选的大小写、排序、重启持久性及升级后个人数据保留。该议题与 076 的中文分段整词学习分别验收。

### AUTOIME-LEARNING-SHARING · 跨进程学习不可见与补充词学习缺口（closed 2026-11-25）

用户在一个窗口多次选 `s → 是` 后，「是」升为首选，另一个窗口的 `s` 首选仍为 SQLite。Windows TSF 由宿主进程加载 AutoIME DLL 并调用本进程的 librime。默认进程指向同一用户目录 `%LOCALAPPDATA%\AutoIME\rime`，主拼音 translator 以 `autoime_user.userdb` 保存学习。`EnsureReady` 持有的跨进程部署锁覆盖资源准备、编译与发布，学习库的读取/写入没有共用引擎服务。073 的 `t12_learning_persist` 已验证主拼音词能在正常关闭重开后保留，尚不能证明并行宿主能即时共享。

同版本真实引擎与资源，两个独立进程共用新建的隔离用户目录。进程 A 先打开词库并持有两个 Rime session，进程 B 随后启动。在 A 的一个会话内确认 8 次 `s → 是`，第一次选第 2，后续均为第 1。重输 `s` 的结果如下。

| 观察位置 | 首选 | 证据 |
|---|---|---|
| A 的原会话及已打开的另一会话 | 是 | 清空组合后重新输入 `s`，两会话读取一致 |
| B，及 A 开着时新启动的 C | SQLite | 两进程仍能提供候选，同时 `level_db.cc:259` 报 `autoime_user.userdb/LOCK` 已被另一程序使用 |
| A 退出，B 留在原会话 | SQLite | 已打开的 B 会话没有自动读回本次学习 |
| A/B/C 正常结束后新进程重新打开 | 是 | 同一隔离词库的学习仍有效 |

该回放复现了相同的排序差异和词库锁失败。用户报告的两个实际窗口所属进程及方案版本未采集。关闭需覆盖两个真实宿主同时打开、双方交替选词、同码新组合同步可见、关闭其中一个后继续学习及全关重开，并保留既有词库。评估每用户单一词库所有者及各宿主独立组合会话的方案，避免多个写入者竞争同一 LevelDB 文件。不在本条预定必须采用哪种进程架构。

**简拼、全拼和混输共享普通词条的学习收益。** 相同词与读音通过不同音节匹配路径进入不同候选池，竞争词与名次可以不同。空用户库中，`lx` 选「李显」3 次后，`lx` 第 79 → 1、混输 `lix` 第 13 → 1、全拼 `lixian` 第 2 → 1。反向对照中，从 `lixian` 选 3 次也使 `lx` 与 `lix` 升至第 1，正常关闭重开后保留。

**「是的」当前有例外。** 默认候选来自启用额外公共词频的 `script_translator@autoime_words`。该 translator 配置 `enable_user_dict: false`，样例在全拼、简拼本来也已是第 1。用同一个隔离库做对照，仅在另一诊断方案中去掉该补充 translator，保留主拼音 translator 及其 `autoime_user`。默认方案选 `sd → 是的` 5 次后，诊断方案 `sd`/`shid`/`shide` 仍为第 199/31/7。通过诊断方案的主 translator 用 `sd` 选同一词 3 次，三种输入均升为第 1。说明默认补充词的选择在这次回放中没有传到主学习库，简拼本身支持对同一自然词的跨拼法学习。关闭时应保留空词库下的公共词频收益，并验证补充词的实际选择也更新共享个人词频，覆盖跨拼法、跨宿主与重启，和 [076](076-autoime-segment-selection-learning.md) 的整词学习使用一致的词条身份。

诊断使用仓库 `rime_api.h` 绑定本机安装的 librime 1.13.1 和资源 0.2.0。冷目录自动部署后逐键 `process_key`，以数字键选首页，页外用 `select_candidate`，逐例核对提交文本及无重复提交。双进程与重开 5.660 s，简拼学习和跨拼法对照 4.298 s，关英文补全与主/补充 translator 对照 6.680 s，均含准备和清理，退出码 0。顺序执行，未使用实际用户词库，未改代码、运行时配置或安装包。

### AUTOIME-OWNER-INTEGRITY · 共享所有者完整性边界（open）

PLAN-078 交付的管道 DACL 修复使普通权限（Medium/Low IL）的同用户进程可连接由提升权限宿主以 High IL 启动的共享所有者；kDeploy 会让该 High IL 进程解析调用方指定的 Rime YAML，形成 Medium→High 的同用户信任跨越（未证明可利用，需 librime 解析缺陷）。
**Owner**：用户/后续计划（AutoIME 引擎启动路径）。
**Closure**：所有者以 Medium 令牌启动，或启动时主动降低 IL 并给管道 Medium 完整性标签，使 Medium→High 路径消失；在此之前保持 open。

## OS-082 下载服务身份核验（closed，2026-12-02，AutoUI PLAN-141）

- **OS082-DAEMON-IDENTITY** · AutoGet GET-004 F-04。原缺口：受管宿主仅核对健康接口版本，缺乏对本机监听进程的身份绑定，同接口版本的非受管监听者可拿到凭据。
- **关闭实证（AutoUI PLAN-141 V-01–V-04）**：
  - AutoUI 在 `ManifestDaemon` 增加 `strict_identity: bool`（要求 `health_interface` 与非空 `bin`），于 `daemon_instance.rs` / `osconfig_daemon.rs` / `session.rs` / `desktop_backends.rs` 实现 Windows `GetExtendedTcpTable` 唯一 `127.0.0.1` 监听 PID + 进程存活 + `GetProcessTimes` 创建时刻（防 PID 复用）+ `QueryFullProcessImageNameW` 映像路径核验与 `MoveFileExW` 原子标记写入；核验通过后投递 `AUTO_GET_DAEMON_PID`，拒绝时受管 VM 代理具名拒启，原生子进程经 `host_strip_env` 强制剔除陈旧继承键。
  - AutoOS 在 `apps.manifest` 为 `auto-get` 启用 `"strict_identity": true`，同步 `[patch.crates-io]` 使 `os-desktop` 链接最新 `auto-ui-runtime`（`os-desktop` 29/29 通过，`ui-desktop.exe` 真实启动存活）。
  - 隔离验证全通过：V-01（多宿主并发唯一 spawn、真实 `downloads-service.exe` 监听 PID == `AUTO_GET_DAEMON_PID` != 宿主 PID）、V-02（无 marker / 陈旧 marker / PID 不匹配 / PID 复用 / 通配占用 / 查询失败全部具名拒绝、同接口伪服务凭据请求数 = 0）、V-03（退出换代重启 `generation` 递增、陈旧继承键在真实子进程剔除、未登记 App 拒绝、非严格 daemon 兼容回归）、V-04（下载中心 & Explorer 受管 VM 代理正控 4.070s、伪服务负控含真实 `auto-scape.exe` 浏览器接管且伪服务零请求 9.168s、真实 `auto-scape.exe` + `auto-get c3ff7e2` `downloads-service.exe` 交接确认并逐字节落盘 65,536 字节与主体隔离 8.046s）。
  - 下游 017 T-03 条件：消费本交付后的 AutoUI/AutoOS、三主体 `fp-policy.json` 及刷新至含 GET-007 `/api/handoff/*` 路由的 `downloads-service.exe` 发布件（`auto-get c3ff7e2` 及以上）。

## PLAN-064 ACE 迁移收尾上游边界（2026-12-05）

- **OS064-AC-PKG-COLON（closed，2026-12-05）**：`shell/{switcher,notification_center,dashboard}.at` 在 `AUTO_UI_ENGINE=ac` 包轨曾因 Windows 不允许文件名含 `:` 而报 `app::app.acmod.dll` `os error 123`。已在 `auto-ui@5fb02719`（`crates/auto-ui-runtime/src/ui/ace_ac_guest.rs` `sanitize_module_stem`）修复，由 `scripts/tests/test_v_shell_age.py --strict-shell` 21/21 复验通过（`switcher`/`notification_center`/`dashboard` 全三端 `ace`/`ac`/`a2r`）。
- **OS064-A2R-DESKTOP-STORAGE（open）**：**Owner**：`auto-lang` `ace-a2x-rust` / `PLAN-1172` 有状态服务线。**复现**：`shell/desktop.at:632,644` `MenuRemove` 调用 `storage.set("shell.desktop.hidden", ...)` 在 `AUTO_UI_ENGINE=a2r` 报 `a2x.unsupported-stmt`（`Eval` 超出 A2R 纯计算子集）；当前 `desktop.at` 已在 `ace`（AV）端完成 2-click 行为与状态验证。**关闭条件**：A2R 降级/桥接 widget `storage` 宿主调用后，`shell/desktop.at` 在 `AUTO_UI_ENGINE=a2r` 通过 `MenuRemove` dispatch 与状态回读验证。
- **OS064-UIGALLERY-VUE-ONLY（open / by-design boundary）**：**Owner**：`auto-os` / `apps/auto-ui-gallery`。**复现**：`ui-gallery/pac.at` 声明 `render: "vue"`，且 `src/front/app.at` 直接引入 Vue SFC `AppViewport.vue` 与动态 Vue demo 加载器。**关闭条件**：作为文档化的 Vue 模式容器保留（由 `scripts/tests/test_galleries_ace.py` 验证 `vite build` + `AUTO_UI_ENGINE=vm` 拒绝），或若未来规划全量 AGE 迁移时再立项重做 ACE 原生视口。
- **OS064-VUE-HOST-API-GLUE（open）**：**Owner**：`auto-ui` Vue desktop host（`crates/auto-ui-tools/src/vue.rs:7286-7296`）。**复现**：legacy Vue `generate_desktop_host` 对缺少 `src/back/api.ts` 的多文件后端应用（如 `013-todo`、`015-notes`）跳过集成。**关闭条件**：Vue desktop host 为多文件 `src/back/*.at` 后端生成/桥接 API 胶水，或退役 legacy `generate_desktop_host` 并由 `AUTO_UI_ACE_VUE=1` ACE-Vue 宿主全面接管。

## PLAN-095 Windows A2R 应用审计（2026-12-10）

- **OS095-A2R-STARTUP-COVERAGE（open）**：28 个启用 ACE 的应用在固定提交上实跑，6 个达到 A2R 首帧。其余 22 个的首个失败分别落在受检 ACE/AV 后端、前端绑定、A2R 降阶或生成 Rust 编译。Launcher 冷启动约 176 秒，在生成 Rust 中将 `A2xDyn` 传给 `a2x_str_display_i32`，Video Player、Photo Gallery 同样复现。**Owner**：源码诊断由对应 app 或 ACE 源码层承接，生成 Rust 由 auto-lang A2R 承接，后端宿主和组合由 auto-ui / AutoOS 承接。**关闭条件**：在带修复的固定候选和 app pin 上完成同口径审计，全部 28 个应用达到首帧。逐项复现入口见 [PLAN-095 审计报告](../reports/plan-095-a2r-audit.md)。
  - [AutoLang PLAN-1326](../../../auto-lang/docs/plans/archive/1326-a2r-desktop-dyn-display.md) 沿用 PLAN-095 的 app pin 修复动态显示类型。Video Player 和 Photo Gallery 在定向和全量都达到首帧。Launcher 的该调用已改用动态助手，两次冷编译仍到达 240 秒预算。全量原始值为 6/28，Syslog 和 Calculator 均在原参数补跑恢复，合计确认 8/28。
  - 2026-12-11 [AutoLang PLAN-1327](../../../auto-lang/docs/plans/archive/1327-a2r-codegen-record-pack-and-av-backend-builtins.md) 固定候选全量首帧 9/28，候选 SHA-256 与提交回读均通过。剩余 12 个 AV 后端诊断、3 个前端源码诊断、1 个应用在全量首帧窗口内无输出和 3 个冷启动超时。Minesweeper 全量零帧，同参数单独冷跑达到 19 帧。Launcher、Jade Edit、File Manager 分别生成约 63.5、53.9、79.8 MB Rust，均达到 240 秒上限。源码复现见 [PLAN-096](archive/096-os-apps-source-cleanup-and-config-backend.md) 和 PLAN-1327 审计逐项诊断，编译规模复现见 [AutoLang PLAN-1328](../../../auto-lang/docs/plans/archive/1328-a2r-module-size-and-compile-time.md)。全量报告与复跑入口位于 D:/autostack/plan-artifacts/plan-1327/audit-28-final.md。
  - 2026-12-11 PLAN-1327 r3 已交付。合并候选同 pin 审计全量 9/28，Sys Monitor 两次同配置冷跑均出首帧，累计确认 10/28。Launcher 全量 240.173 秒到冷启动预算，Jade Edit 与 File Manager 本轮分别进入后端源码与 Rust 诊断。三例各自生成 Rust 的 SHA-256 与历史快照相同。源码与后端继续归 PLAN-096，生成体量和冷编译归 PLAN-1328。[交付报告](../../../auto-lang/docs/plans/reports/1327-delivery.md) · [逐应用审计](../../../plan-artifacts/plan-1327/phase4-product-merge/report.md)
  - 2026-12-11 PLAN-096 已归档。用交付候选 `1327-f` 和原 28 个 pin 全量出首帧 12/28，切换七个交付 pin 后全量 15/28，AutoMusk 两次同配置冷跑恢复，累计确认 16/28。相对 PLAN-1327 新增 Terminal、Solitaire、Tetris、Chat、Reader、设置六项。其中 Chat 在原 pin 组已通过，另外五项在交付 pin 组通过。Todo 原 pin 出首帧，交付 pin 与 Notes、Launcher、File Manager 均耗尽 240 秒启动预算，冷启动证据已写入 PLAN-1328。其余八项保留各自的源码、检查或后端编译诊断。两组各 28 条记录的候选及输入回读均通过。[可复跑报告](../../../plan-artifacts/plan-096/audit-28-after-delivery/report.md) · [PLAN-1328](../../../auto-lang/docs/plans/archive/1328-a2r-module-size-and-compile-time.md)
  - 2026-12-12 PLAN-1328 已归档。按原 28 个交付 pin，单轮首帧 19/28，原 16 项全保持，新增 Launcher、Todo、Notes。File Manager 在 50.856 秒生成 DLL，旧 E0382 未复现，固定 pin 的 `src/back/downloads.at:185` 后端 `let task` 仍被 AGE 局部名规则拒绝。关闭该子项须让固定源码通过 AGE 装配并出首帧。其余 8 项及起停异常保留在逐项审计中。 [PLAN-1328 交付报告](../../../auto-lang/docs/plans/reports/1328-delivery.md) · [审计与复跑](../../../plan-artifacts/plan-1328/report.md)
- **OS095-A2R-CALC-FRAME-PUBLICATION（open）**：Calculator 在 A2R 会话的四次直接消息中，Rust 客体的 Equals 回执为 `5`，帧证据仍为 `0`。三次直接消息后点击等号复现 `Invalid expression`，四次按钮点击显示 `5`。**Owner**：auto-ui 桌面会话与 auto-lang A2R 投影。**关闭条件**：同一候选下三条重放路径的运算结果和发布帧均显示 `5`，保留客体派发计数与帧证据。命令和输入见 [Calculator 交互复验](../reports/plan-095-a2r-audit.md#calculator-交互复验)。
