# Spec: 桌面常驻小组件层 / 面板 / 孵化会话（dashboard）

> Source of truth for the resident desktop widget layer introduced by
> PLAN-024 (dashboard-widgets，S10；用户裁定 R1–R21 走查收敛——召唤式
> v1 形态已升级为**常驻层**). 布局与图标网格键控归
> `docs/specs/shell/showdesk-icons.md` / `showdesk-wallpaper.md`；
> 语言扩展（`view mini` 多命名视图）与孵化/升格会话归 auto-lang
> `docs/specs/auto-lang/ui/architecture.md` ADR-21；协议词表归 auto-lang
> `schema/projection-protocol-v1.md` §v1.8。
> 实现：auto-os `shell/dashboard.at`（面板 chrome）+ `shell/shell.at`
> （dock ▦ 钮）；auto-lang `ui/iced/renderer.rs`（dashboard_layout /
> toggle_dashboard / refresh_dashboard_panel / dynamic_view_impl face 分支 /
> open 拦截臂）+ `ui/session.rs`（split_ref_dashboard/face / hatch_mini_app /
> open_window_for_session）+ `ui/dynamic.rs`（view_named）。
>
> PLAN-040（desktop-ux-fit-and-taskbar，2026-09-22）增量：SD-01 几何
> 8×3→8×2 + 右上 pill 分页退役（下缘 28px tab 条 hover 显隐）、face 卡
> 高口径 152、新增 SD-05 快照冻结集（末帧保留；lang 侧语义归
> architecture.md ADR-23）。

## SD-01 常驻小组件层（z 序与显隐）

- **z 序**：面板与 face 卡的层插在壁纸（+scrim）之上、桌面图标层与全部
  app 虚拟窗之下（"仅高于壁纸"的用户语义与 R12 可交互性折衷：图标层
  全屏 BlankPress mouse-area 会吞面板 click，故面板必须在其**上层**；
  视觉上面板右上与图标网格默认不重叠）。app 窗照常遮挡面板（R3）。
- **常驻语义（取代 v1 召唤式）**：boot 即挂载并显示（`toggle_dashboard`
  首调=挂载+显示，幂等）；**× = 隐藏**（visible="0"）、**dock ▦ = 切换**；
  无 scrim、无外点关闭、无 Esc 关闭。可见性单一事实 = 面板 .at
  `visible` state（switcher/通知先例），投影 `__wm_dashboard`（"1"/""）
  供 dock 钮两态高亮。
- **几何吸附（PLAN-040 SD-01 修订：8×2 定框 + 下缘 tab 条 + 网格算术
  卡位）**：面板外框 = 屏幕右上 **8 列 × 2 行** 图标网格块（720×176
  @ 12px；含四围 PAD 12——PLAN-035 T-14 表述并入；内网格 696×152，
  列距 88 = w-20 80+gap 8、行距 80 = h-[72px] 72+gap 8 节距不变）——
  用户 2026-09-22 裁定（PLAN-035 的 8×3 定框退役；更早的 10 列框 +
  内部三等分 sx/sy 缩放已随 035 退役）。**无头行**
  （PLAN-035 rev4 T-18：72px tab 头行占满一整行网格且空旷，退役——
  **分页 tab 条 = 面板正下缘 28px 预留带内 hover 显隐的双页签直显**
  （PLAN-040 用户裁定：pill 右上悬浮退役——hover 预览可点中性，
  IconClick 外层 mouse-area 承载恢复点击，popover 锚点捕获吞点击
  绕开），main↔system 互换，SelectTab 既有消息面；lazy 语义不变：
  非活动页 face 不渲染 + 孵化 Tick 停订）；
  face 卡 = 网格单元整数倍：宽 **2 格（168）缺省 / 3 格（256）声明或
  存储**，高 = **满框 2 行格（152）**，卡框线落 88/80 节距网格线；
  `dashboard_layout` 直出视口绝对矩形（外框 + 格位同一算式，chrome
  wrapper 与 face 卡永远同源）。8 列单卡行装不下者裁剪 + dev 日志
  （滚动/增高挂平板网格 v2，PLAN-024 §9.3）。
- **tab 化**：双固定页签「小组件」(main) /「系统」(system)（stella
  widget-tabs 语言：居中 pill，激活 `bg-primary/15 text-primary`）。
  face → tab 映射 = 注册表 category（`system` → 系统页，其余 → 小组件
  页）。**降耗**：非活动页/面板隐藏时孵化会话 `.Tick` 停订（订阅随消息
  周期重评估）——重轮询组件"平时不看不影响 CPU"。
- **× hover 显隐**：面板级 mouse-area enter/leave → show_close；× 条件
  渲染，槽位固定不跳版。

## SD-02 face（活渲染面）

- **face = app `view mini` 命名视图的宿主拆借渲染**（`view_named`，与
  主窗同 component/VM 桥——状态一致即视觉一致，非截图/缩放）；事件带
  face app 标签直达该会话（卡内交互零中转）。
- **格位（PLAN-035 SD-02 修订；PLAN-040 复核与 SD-01 满框 2 行格 152px
  口径对齐，T-18 残留清零；PLAN-041 SD-01 span 收缩）**：`dashboard_layout`
  行主序单卡行 next-fit（**span 2|3 缺省 2**，卡高恒 2 行格 = 152px；
  **溢出时 span-3 卡依序收缩到 2（收缩仅本布局生效，不回写声明/存储；
  双行 wrap 会把 2 格高卡折半高/溢框，弃）——全容纳仍不下才裁剪 + dev
  日志**）；
  span 三级消费序 = 存储覆写 `shell.dashboard.span.<app>` → **app 源
  声明标记**（源内唯一标记 `dashboard span: N`，N∈{2,3}；注释形态
  `// dashboard span: 3`，全文扫描、不锚定 `view mini` 位置——头注
  提前含该字样会误锚，012-clock 实测在案；parser view-tag 无 props
  通道，文本契约与 `view mini` grep 探测同族）→ 缺省 2；旧存储 "1"
  迁移读作 2。face 卡 px
  spacer 链定位（真实 Stack 子层 padding/align 不可依赖——notification
  O1 家法）。
- **卡体双击 → 三态打开**：已有窗 → activate 聚焦（跨分区）；孵化会话
  → **升格开窗**（`open_window_for_session`——为既有会话建虚拟窗，
  face/窗零分家）；无会话 → launch。合成消息 `__dashboard_open:<id>`
  + update 拦截臂；卡内交互控件优先命中（N6d 内外层机制）。
- **占位卡**：无会话且不可孵化（daemon/back_root/exe 门）→ 宿主合成面
  （标题 + "未运行 — 点击启动"），点击 = `__dashboard_launch:<id>`。
- **face 时钟活值（PLAN-041 SD-02）**：012-clock mini 的日期 = civil 算法
  活值（源内内联 Hinnant 整除式，随孵化会话 tick 每拍重算——禁止硬编码
  日期初始值：曾致 face/主视图日期恒停旧日）；时间 = 语义 token
  （`text-foreground`）活绑定。face 值的"陈旧/缺席"现象根因 = 宿主呈现
  停摆（纯订阅 tick 不触发 present，PLAN-041 T-14 修——见 showdesk-ux-polish
  present 契约），非 face 值通道缺陷。

## SD-03 faces 推导与孵化

- **两级推导**：①注册表全量扫 `view mini` 文本探测（grep 级，含未
  运行）；②会话化后 `named_views()` 精确确认（文本误报兜底）。
- **三态**：running（有窗）/ hatched（静默孵化 windowless 会话）/
  placeholder（不可孵化）。**孵化门**：非 outproc/exe 且
  `daemon`/`back_root` 均无（inproc 合并 VM 内 back_port 不构成外部
  依赖——025-sys-monitor 以孵化形态直显真数据）。孵化会话常驻不回收；
  `shell.dashboard.enabled`（csv，缺席=全纳入）过滤 + span 读回。
- **注入面**：`face_ids/titles/icons/statuses/spans/tabs` 平行字符串
  列表 + `__dashboard_faces` 合同面 Obj 数组 + `__panel_w/h/top` px
  几何（宿主单一事实，.at 镜像）。faces 读回必须走物化读
  （`read_state_as_vec`——write_state_vec 落 VM 堆为 VmRef）。
- **孵化会话上行（PLAN-035 SD-03）**：联合排空段扩容——windowless
  孵化会话不在 `wm.wins`，其 `__desktop_cmd`（notify 词面）自
  PLAN-035 起并入注册表窗分段排空（registry_id = 孵化映射键，归因
  沿用；词表白名单不变）。孵化发件方自持去重旗标（如 music 空曲库
  一次性通知），宿主 push_notification 另有尾条 kind+msg 去重。

## SD-04 配置与持久化

- `shell.dashboard.enabled`（csv 纳入清单；缺席 = 未配置 = 首次召唤
  自动纳入全部候选）、`span.<app>`（PLAN-035："2"|"3"，缺省 2；旧
  "1" 迁移读作 2）。宿主
  `storage_host_read`/`storage_host_publish` 直读写（非几何无动词，
  boot 生效——既定判定）；编辑 popover UI 入口延后（F-01，命令/存储链
  已通并有词表测试）。
- 协议 v1.8（auto-lang `schema/projection-protocol-v1.md` §6）：入向
  `__dashboard_faces`/`__wm_dashboard`/几何注入；出向
  `__dashboard_cmd`（toggle/close/pin/unpin/span/launch 六动词，面板
  上行）+ shell `__desktop_cmd` 的 `dashboard_toggle`（dock 钮）。

## SD-05 快照冻结集（任务栏/pager 缩略末帧保留）

- **冻结判据**：窗口快照对**最小化 / 隐藏 / 被更高 z 序可见窗矩形相交
  （部分遮挡即污染裁剪，计入）/ 不在当前分区**的窗进入**冻结集**——
  不重抓（截图裁剪跳过）、条目永不过期（TTL 清除跳过），预览画保留的
  **最后一帧**（Windows DWM redirection surface / macOS NSWindow
  backing store 同款 OS 惯例；Plan 497 待澄清③ 子树离线栅格化在本
  iced 版本不可行的替代语义）。恢复可见即解冻重抓。
- **时序双保险（PLAN-040 F3a）**：`wm_minimize` 即时冻结（不等 sync
  周期）；截图回调裁决前现算冻结判据——入队到回调之间窗已最小化/
  被遮挡时按最新可见性拒绝入库，封死"在途截图污染"窗口。
- **实现锚**：auto-lang `ui/iced/snapshot.rs` frozen 集
  （`request_capture` 冻结 no-op / `cache_put` 拒收 /
  `snapshot_window_stale` 冻结恒 fresh）+ `renderer.rs`
  `sync_snapshot_frozen`（sync 每 tick 全量校正）+
  `service_snapshot_requests`/`SnapshotShot` 裁剪回调跳过；语义决策
  记录归 auto-lang `architecture.md` ADR-23。

## SD-06 独立小组件插槽与旧配置迁移（PLAN-118 / UX-02）

- **统一网格插槽（AC-01）**：桌面小组件以 `ObjectKind::Widget` 接入统一桌面网格，
  声明 `SpanBounds { min_w, min_h, pref_w, pref_h, max_w, max_h }`（例如 3×2 =
  256×152），不再被右上固定 8×2 外框静默裁切；屏幕空间不足时走统一暂存队列并
  在恢复原屏后还原原位。
- **旧配置精确映射（AC-04）**：
  - `shell.dashboard.enabled`：**缺键**时发现全部候选小组件；**显式空串 `""`**
    视为用户主动清空，迁入 0 个小组件（不触发默认播种）。
  - `shell.dashboard.span.<app>`：旧值 `"1"` 与 `"2"` 均映射为跨度 `2`，`"3"`
    映射为 `3`；非法或缺失值回退至应用源内 `dashboard span: N` 声明，再回退
    缺省 `2`。
  - 保留 `main`/`system` 分类筛选、原有顺序及一次性「保持旧排列」选项；已卸载
    或缺失应用的小组件与快捷方式生成可修复占位对象（`missing_app: true`），
    不静默丢弃用户槽位。
- **实现锚**：auto-ui `crates/auto-ui-runtime/src/ui/desktop_layout.rs`
  （`resolve_legacy_widget_span` / `preview_legacy_migration`）、auto-os
  `host/desktop/src/desktop_layout.rs`、`shell/dashboard.at`、
  `scripts/tests/test_desktop_ux_02.py`。

## SD-07 编译活视图、受管无窗会话与可遮挡桌面层（PLAN-119 / UX-03）

- **声明校验门（AC-01）**：宿主扫描注册表后经 `validate_mini_view_source` +
  `resolve_mini_source_path` 校验真实 `view mini { ... }` 块与协议版本
  （`MINI_PROTOCOL_VERSION = 1`），仅放行已注册且后端可用的四源活视图
  （`012-clock`、`013-todo`、`020-music-player`、`025-sys-monitor`）；未注册、
  缺 `view mini`、版本失配或后端不可用一律具名拒绝（`MiniRejectReason`），不得以
  静态启动卡冒充活视图。
- **单源共享业务与幂等回执（AC-02）**：每个应用提供方独立持有业务状态与单调递增
  `revision`（待办单写原子文件库、音乐严格 `playback_instance_count == 1`、时钟实时
  本地时刻与民历日期、监视器实采 `/proc/stat` 与 `/proc/meminfo`）。所有变更动作携
  `(request_id, mount_gen, expected_rev)` 返回可查询的 `ActionReceipt`；重复请求返回
  `DuplicateNoOp`、旧修订返回 `StaleRevision`、只读项（如 `git:`）返回 `Rejected`、
  旧代次回调返回 `StaleGeneration`，均保证零额外写入。关闭主窗保留已授权后台任务
  （如播放中音乐），再开/升格原地复用同一会话与播放实例。
- **图层与命中一致性（AC-01 / DEBT-024）**：独立活小组件在 `view_desktop()` 中位于
  壁纸与桌面图标之上、应用窗口之下（`window_layers` 之前），点击经 `hit_widget_button`
  按同一 z 序仲裁——任意可见应用窗遮挡处严格阻断小组件点击，编辑态冻结业务交互，单次
  点击仅派发一次动作（无双触冒泡）。
- **遮挡降耗与代次释放（AC-04）**：完全遮挡或切离工作区时立即停订 UI `Tick` 订阅
  （隐藏期间零重绘），同时保持已授权后台播放/传输继续；重显或主题翻转立即拉取最新
  `revision` 渲染首帧无陈旧；末视图卸载时释放全部专属表面与订阅（`exclusive_surfaces == 0`、
  `active_subs == 0`），断线显示上次更新时间与重试入口。
- **实现锚**：auto-ui `crates/auto-ui-runtime/src/ui/desktop_widgets.rs`、
  `desktop_widgets_host.rs`、`desktop_host.rs`、`desktop_rq.rs`；auto-os
  `host/desktop/src/desktop_widgets.rs`、`scripts/tests/test_desktop_ux_03.py`。
