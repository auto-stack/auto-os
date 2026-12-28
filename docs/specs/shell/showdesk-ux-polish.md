# Spec: 桌面 shell UX 打磨第二批（rev2 九项行为合同）

> Source of truth for the desktop selection/launch feedback, hidden-dedup
> + icon restore, clock/date injection, unread badge, notification source
> jump, and switcher preselect/hover semantics introduced by PLAN-014
> (rev2 保留九项中六项行为面；W-01/W-02 清理与总线语义归投影协议 v1.8
> 登记，不在本 spec 重复)。Protocol face: auto-lang
> `schema/projection-protocol-v1.md` v1.8 (§2 fields, §4 verbs)。
> Host implementation: auto-lang `ui/iced/renderer.rs`（注入/派生泵、
> notify 归因）+ `ui/session.rs`（WmState 簿记）。
> Shell consumption: auto-os `shell/desktop.at`（SD-01/02）、
> `shell/shell.at`（SD-03/04）、`shell/notification_center.at`（SD-05）、
> `shell/switcher.at`（SD-06）。

## SD-01 桌面图标选中态 + 启动中反馈

- **选中态**（`sel_id`，desktop.at 本地态）：图标格 mouse-area
  `onclick: .IconPress(e.id)` 置位（单击选中；与 022 拖拽阈值臂互洽——
  IconPress 既有拖拽拾起判定先行，选中只置本地字符串态，不动拖拽状态
  机，拖拽不误置选中、选中不误触拖拽）。空白点击 `BlankPress` 清空
  （连同菜单簿记）。视觉 = 选中格 `rounded-lg bg-white/10` 圆角高亮块
  （022 网格语境 rev2 形态：格 w-20 h-[72px]、图标 48px 满幅）。
- **启动中反馈**（`launching`，desktop.at 本地态）：双击
  `ActivateApp(app)` 置 `launching = app` 后发 activate 动词；视觉 =
  选中底 + `opacity-50` 半透明 + 右上角灰点（absolute
  `w-1.5 h-1.5 rounded-full bg-muted-foreground`，`top-0.5 right-1`）。
- **收敛两臂**（launching 无独立超时——以 running 集为 ack）：
  1. `RunningSync` 召唤臂：宿主 `__wm_running` 集合变化时
     call_handler 召唤（写状态不触发 handler 律），running 含 launching
     id（`,` + id + `,` 域串包含判据）即清——启动成功 ack；
  2. `Init` 臂求差自愈：装载/重注入时 running 不含 launching id 即清
     ——启动失败/过期残态不自愈则永驻灰点，此臂兜底。
- **注入面**（协议 v1.8 §2 登记）：`__wm_running`（v1 既有字段）注入
  面由 shell 层扩至 desktop 层——字段不新增，扩的是注入对象。

## SD-02 hidden 去重 + 恢复默认图标

- **去重**：`MenuRemove`（格右键「从桌面移除」）写
  `shell.desktop.hidden` 前做 `,` + id + `,` 域串包裹 contains 判重
  ——重复移除同 id 不产生重份（012 v1.6 handler 侧合法先例）。
- **恢复默认图标**：空白菜单（019 后形态）追加「恢复默认图标」
  ghost 项 = `ResetIconsBlank` → `storage.set("shell.desktop.hidden",
  "")` 单源清空 + 本地 `__desktop_hidden` 清空 +
  `refresh_desktop_icons` 即时重注入（协议 v1.6 既有动词；storage 已
  清故即时臂与重启全量回同效——验收两口径任一）。**不改 019 空白菜单
  簿记**（更换壁纸/显示设置项原样）。
- hidden 单源 = `shell.desktop.hidden` storage 键（012 定案不变）。

## SD-03 时钟两行 + 日期注入面

- **宿主注入**（`update_shell_clock` 泵）：分钟变化写 `__wm_clock`
  （"HH:MM"）；日期变化写 `__wm_date`（"M月D日 周X"，中文周几宿主
  chrono 格式化）。两字段**独立脏帧**——各自变化才写，另一字段不变
  时零写入零重建（稳态零重建口径维持）。
- **shell.at 消费**：托盘时钟区两行 col——上行 HH:MM（原样式）、下行
  日期（弱化色）。**无点击臂**（注册表无日历 app，PLAN-014 §10-Q3
  挂账；日后立项日历 app 时另行补线）。
- 协议 v1.8 §2 新字段：`__wm_date`。

## SD-04 未读角标与显式已读（PLAN-014 + PLAN-121 SD-01）

- 计数合同：`__wm_notes_unread`（数值）由宿主 `NotificationCenterHost` 单源维护；显示串由宿主派生 `__wm_notes_badge`——unread > 9 → `"9+"`，0 → `""`，其余为十进制串。
- **显式已读**：打开通知面板**不**清空未读数；仅点击通知正文（`notes_open\t<id>`）或显式标记已读（`notes_mark_read` / `notes_mark_all_read`）推进已读水位并刷新 `__wm_notes_unread` 与 `__wm_notes_badge`。
- **宿主持有可见性与幂等关闭**：`__wm_notes_visible` 唯一真相归宿主；`shell/notification_center.at` 的 × 按钮、外点 scrim、`Esc`、来源跳转与铃铛切换统一经幂等 `notes_close` / `notes_toggle` 复位宿主可见性、清除铃铛高亮并恢复此前聚焦窗口，重复旧关闭请求恒为无副作用 no-op、绝不反开。
- 视觉 = notification 位图钮包 relative col，badge 为 absolute 16px 圆（`rounded-full bg-error text-primary-foreground`）压位图右上角（`-top-1 -right-1`）；数字 >9 显示 "9+"。双端（iced/Vue）同 class 同形态；浅色主题角标 #EF4444 不变。

## SD-05 通知来源核验与原区/原窗/原文档定位（PLAN-014 + PLAN-121 SD-01）

- **来源与上行核验**：普通 ACE 应用经 `ControlMsg::DesktopBus` 上行至 `rqhost -> DesktopHostState` 时，宿主核验注册存活 `(app_id, slot, generation, workspace_id)` 并限制普通应用动词（仅 `notify` / `log`），拒绝未注册发件方、越权动词及冒充 `system` / `urgent` 的上行并记安全审计。
- **注入面**（协议 v1.8 §2）：`__wm_notes` 与 `note_ids`/`note_kinds`/`note_msgs`/`note_ats`/`note_apps` 平行列表按同一修订投影（含进行中/需处理/最近分组前缀与未读标记）。
- **原区/原窗/原文档跳转**：点击通知行发 `notes_open\t<id>` 并调用幂等 `.Close()`（同次发 `notes_close`）。宿主标记该条已读后按存活 `(slot, generation)` → 存活 `app_id` → 已注册应用顺序定位回原工作区、原窗口与 `doc_ref` 文档光标；对旧无来源（`app == ""`）或已卸载来源返回明确解释与查找提示，不再静默失效。详见 [notification-center.md](notification-center.md)。

## SD-06 switcher 预选第 2 项、多窗快照与单次提交（PLAN-014 + PLAN-120 SD-01）

- **预选与文档标志**：`RebuildMru` 重建当前区冻结 MRU 快照（含全区可见窗），展示文档名与未保存标志（`●`）；缺失缩略图先画图标与标题，私密窗禁止缩略图预览。`nres > 1 → sel = 1`（预选最近其他窗）；单条目/空表保持 `sel = 0`。
- **预览期零提交与旧代次拒收**：悬停（`HoverSel`）、方向键、`Tab`/`Shift+Tab` 只移动预选，预览期间提交次数恒为 0；打开新窗不插队至已冻结列表；目标关闭时自动跳过，全部关闭或空表回桌面。`Enter`/点击确认由宿主单次核验 `(workspace, slot, generation)` 后恢复最小化并更新 MRU；注入已关闭窗同槽旧代次确认恒为无副作用拒绝。`Esc` 或外点取消，不改动 MRU；可信模态打开期间阻止换焦。
- **任务栏与单/多实例规则**：任务栏按启动顺序跨区稳定、聚焦不重排；点击当前前台聚焦窗即最小化，再点恢复。单实例应用默认跳回原窗所在区，可显式请求移至当前区；多实例应用允许在当前区新建窗口。

## P041 分区窗口可见性（PLAN-041 SD-03）

### 编译 Shell 共享窗与工作区生命周期（PLAN-117 SD-02 + PLAN-120 SD-01）

- 工作区从 1 开始并持久化至 `desktop-workspaces.json`（`AUTO_DESKTOP_WORKSPACES_FILE` 可覆盖）。任务栏工作区总览提供工作（`work`）、休闲（`leisure`）、空白（`blank`）模板、改名、图标、调序、仅复制布局（不克隆窗口）、免打扰偏好键（`default`/`dnd`/`priority`，交付 UX-05）及删除。移除非空区先给出目标区与全部窗口清单，支持取消或整体迁移（末区不可删除）。坏会话文件隔离至 `.corrupt.json` 并安全回退至 UX-01 即时切换与上次完整布局。
- 获准窗口会话恢复按用户选择逐项执行，记录引用、尺寸、层序、平铺比例与最近焦点，失败逐项重试；私密窗严格禁止保存正文、缩略图与恢复项。
- `workspace_add`、`workspace_template`、`workspace_rename`、`workspace_duplicate`、`workspace_delete`、`workspace_dnd`、`workspace<TAB>区号`、`send_to<TAB>槽位<TAB>区号`、`win_pin_all`、`win_snap`、`layout<TAB>free|grid|master-stack` 均由宿主实时消费。移窗前取消捕获并终止组合输入（发送 `ImeCancelled`），全区可见仅增可见性、不克隆实例。
- 标题栏双击切换最大化/还原；拖拽最大化或吸附窗按光标抓取比例平滑还原至浮动尺寸；拖近左/右/上边缘 12 px 呈现吸附预览并松手提交半屏或最大化；网格与主从平铺均按共享像素取整实排窗口，切回浮动恢复原 `floating_rect`。
- 栏上切换按钮或 Ctrl+Tab 冻结当前区可见窗口顺序。两窗起预选上一窗，Tab、Shift+Tab 和方向键变更预选，Enter 或点行提交。宿主核验当前快照与存活目标。Esc 或外点取消，预选期间没有应用收键。
- 设置端更换壁纸请求到达时取消未提交的切换预览，不能提升预选窗。若菜单等仍在处理输入，待其收起再显示选择面。选择面期间 Enter 和迟到的切换确认不能改变下层焦点，Esc 或外点返回原区和原露桌态，存活窗口保持原顺序。
- Ctrl+Alt+D 临时露桌，再按返回。区号和顺序保持。从露桌激活已有窗时直接提交目标区、可见集和焦点，不允许中途将焦点交回原区的别窗。新窗成功创建后位于原区。
- 单击只移动选中底色，释放保留，空白清除。双击命中的图标只激活一次。图标与空白菜单均可打开壁纸选择面。遵守[返回归属与双槽约定](showdesk-wallpaper.md)，点选、关闭、Esc 或外点仅撤销本次打开所借用的露桌态。应用自己的主题、完整轮播和策略广播保持原分工。
- 配置热读只采纳完整可读的文件，不写盘、不推进持久化快照。损坏、暂时缺席或读取失败保留当前值，恢复后重读。冷启动确认文件缺席才迁移旧键。双槽非空取生效槽，切入空槽沿用上次图，仍兼容旧单值。显式点选重新读盘，只变更活跃值和生效主题槽，保存失败保留面板并提示。
- 按静态 Atom 语法读取整个 desktop 块，支持同行多项和转义引号。只改目标值并校验结果，保留邻项、未知字段、注释和换行。遇到残缺数组、无法确定的同名键位置或非标量壁纸值时拒写并保留原文。

- **只绘制当前分区**：虚拟窗推层循环按 `workspace == current_workspace`
  过滤（Plan 472 T2 既有）；PLAN-041 补齐**呈现半边**——分区切换
  （SetWorkspace/NextWorkspace 臂）即时重发布 pager/切换预览数据 + 置
  shell 视图重建，不等 400ms 帧泵兜底（切分区 = 窗口随分区隐现，残影
  即缺陷）。

## P041 主题热切换 face 重建契约（PLAN-041 SD-04）

- **双路径等价**：`set_theme` bus 动词与 config 外写 poll（mtime 轮询）
  两条主题应用路径的生效面必须一致 = adapter 切换 + 全场快照
  `invalidate_all` + 全 App `view_dirty` + `dark_mode` 状态回写。缺快照
  撤则 face/缩略/pager 走快照缓存滞留旧主题（F-R1 实录）。
- **面板暗色位单点同步**：宿主帧泵值变才写面板 `__dash_dark`（面板
  玻璃底双分支消费；refresh 无条件回写兜底懒挂载）。
- **family 策略链同一契约（PLAN-053 SD-02）**：`set_theme_policy` 动词与
  config 外写携带策略组差异两条路径同样走 `invalidate_all` + 全 App
  `view_dirty`（策略效果臂与外写差异臂共用）；有主题 scope 的采纳者经
  031 宿主端口换肤（失败整帧保旧），legacy 组件沿 `dark_mode` 回写；
  采纳者 `dark_mode` 由已提交策略派生 mode 驱动，legacy 翻转不越权。
  详见 [host-theme-policy-and-delivery](host-theme-policy-and-delivery.md)。

## P041 通知面板时效（PLAN-041 SD-05）

- `notes_toggle` 状态翻转 → 面板上屏 ≤1 ServiceTick（走任务/呈现管线
  快路径；滞留即 present 停摆缺陷——见下条）。

## P041 窗口呈现保活（PLAN-041 T-14 行为合同）

- **纯订阅 tick 不触发 present**（iced 0.14 AboutToWait 只在 widget 请求
  NextFrame 时落帧）：桌面帧泵驱动的 update 不会自动落帧，OS 表面滞留
  旧帧（时钟停走/跨分区残影/通知滞后四象同根因）。修 = iced
  `unconditional-rendering` feature（每消息周期强制一帧；空闲无消息早退
  零成本）+ Win32 `InvalidateRect` 1s 异步兜底（仅异步——同步
  UpdateWindow 会在 update() 内重入 winit 事件环）。

## P041 动态臂 back 符号装载契约（PLAN-041 SD-06）

- 动态组件 use-import 束按基目录解析：基目录表 = entry 文件父目录 +
  **entry 父目录名为 `src` 时增补之**（`src/front/` 布局的
  `use back.api → src/back/api.at` 命中）——解析 miss 即静默跳过、符号
  悬空至链接期 `Undefined symbol` 死窗（025/kanban 家族实录）。examples/ui
  平铺布局不受影响（守卫 = parent 名判等）。
- **已知不可达面围栏**：017-chat（树/布局失配）与 auto-term（Init
  future_all/race）两个 VM front 在补链后可达即崩——精确 id 崩溃围栏
  （诚实不可用窗 + 通知），根修（债 P041-D1）后摘。

## 验收锚（对应 PLAN-014 §7）

- AC-02 ← SD-01/SD-02：选中/启动反馈双轨双主题对拍 rev2 mock；启动
  失败残态自愈；hidden 去重无重份；恢复默认图标即时回（= 重启全量
  回）；022 拖拽族回归零红。
- AC-03 ← SD-03/SD-04：两行时钟分钟/日期独立刷新（跨天用例）+ 脏帧
  独立；圆形角标压位图右上、9+ 截断。
- AC-04 ← SD-05/SD-06：通知行点击跳来源两臂；外点关面板回归；
  switcher 预选第 2 项、Enter 切最近其他窗、hover 与键盘互洽。
