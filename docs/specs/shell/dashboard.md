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

## SD-01 常驻小组件层（z 序、显隐与可遮挡桌面层，PLAN-119 / UX-03 修订）

- **z 序与命中一致（PLAN-119 修订，关闭 DEBT-024 顶层覆层）**：独立活小组件在
  `view_desktop()` 中渲染于壁纸与桌面图标之上、全部应用虚拟窗之下（`window_layers`
  之前），退役旧顶层固定 8×2 覆层（`dashboard_cards`）。点击经单源宿主路由
  `hit_widget_button` 仲裁——任意可见应用窗或活动岛覆盖处严格阻断小组件点击，编辑态
  冻结业务交互同时允许 ≥6px 拾取拖拽，单次点击仅派发一次动作（零双触冒泡）。
- **常驻语义与显隐**：boot 挂载并默认在桌面层可见；任务栏 `▦` 钮与桌面空白右键
  「桌面小组件」（`dashboard_toggle`）切换 `widgets_host.visible_on_desktop`；
  `dashboard_close` 仅隐藏桌面小组件层，不影响已授权后台业务（如音乐播放）。
- **统一网格几何（替代旧 8×2 固定框裁切）**：独立小组件直接消费 PLAN-118 统一整数格
  （`GridMetrics::physical_rect`），`012-clock` 与 `013-todo` 按源内 `// dashboard span: 3`
  解析为宽 3 格（`256×152`），`020-music-player` 与 `025-sys-monitor` 为宽 2 格（`168×152`），
  屏幕空间不足时进入统一暂存队列而非静默裁切。
- **按工作区显隐与降耗（AC-04）**：小组件按挂载 `workspace_id` 决定可见性（`m.visible`），
  切离工作区或被窗口完全遮挡时立即停订 UI `Tick` 订阅（隐藏期间零多余重绘），重显或
  主题翻转时立即拉取最新 `revision` 首帧刷新。

## SD-02 编译活视图校验与交互动作（PLAN-119 / UX-03 修订）

- **编译声明校验门（AC-01）**：宿主经 `validate_mini_view_source` + `resolve_mini_source_path`
  调用真实 AutoUI 方言编译器（`auto_ui_dialect::UiParser` + `lower_ui`）校验 `widget`
  的 `named_views` 是否声明 `"mini"` 并提取消息表，仅放行已注册、协议版本匹配
  （`MINI_PROTOCOL_VERSION = 1`）且后端可用的四源活视图（`012-clock`、`013-todo`、
  `020-music-player`、`025-sys-monitor`）；注释、伪声明、未注册、版本失配或后端不可用
  一律具名拒绝（`MiniRejectReason`），禁止以静态启动卡冒充活视图。
- **卡内按钮优先与双击开窗（AC-02）**：卡片内部交互按钮（待办勾选、音乐上一曲/播放暂停/
  下一曲、时钟计时、监视器刷新）优先命中且固定行高与渲染像素对齐；点击卡片空白区单次
  吞并防穿透底层图标，450 ms 内双击空白区或点击右上 `↗` 触发打开/升格主窗。
- **时钟、监视器、待办与音乐真源**：
  - `012-clock`：消费系统真实本地时区偏移（`chrono::Local::now().offset()`）与 Hinnant
    民历算法，支持跨分/跨日刷新及计时器状态同步至活动岛。
  - `025-sys-monitor`：真实采样 Linux `/proc/stat` 与 `/proc/meminfo` 并维护 16 点趋势。
  - `013-todo`：单源原子工作项存储（`AUTO_TODO_WORK_ITEMS_FILE` 同步注入子进程），单次
    勾选严格一次写入，只读 `git:` 项拒绝写入。
  - `020-music-player`：严格单播放实例（`playback_instance_count == 1`），桌面小组件、
    活动岛与主窗共享同一曲目、秒数与队列。

## SD-03 受管无窗会话、升降格与代次释放（PLAN-119 / UX-03 修订）

- **单源会话与升降格（AC-02）**：`WidgetHub::open_or_promote` 统一裁决——主窗已在则切回
  其所在工作区并聚焦（`FocusExistingWindow`），无窗受管会话原地升格（`PromoteWindowless`），
  并发启动自动合并（`CoalescedPendingLaunch`），启动失败即时清理 `pending_launches` 防卡死；
  关闭主窗不中断已授权后台播放或传输任务。
- **幂等动作回执与代次隔离（AC-02 / AC-04）**：变更动作携带 `(request_id, mount_gen, expected_rev)`
  并返回可查询的 `ActionReceipt`；重复 `request_id` 返回 `DuplicateNoOp`、旧修订返回
  `StaleRevision`、旧代次或断线挂载返回 `StaleGeneration`（零副作用）。断线卡片显示上次
  更新时间与可点 `[重试]` 恢复入口；末视图卸载释放全部专属表面与 Tick 订阅
  （`exclusive_surfaces == 0`、`active_subs == 0`）。

## SD-04 持久化、总线动词与协议兼容（PLAN-119 / UX-03 修订）

- 布局与跨度配置由 PLAN-118 `desktop-layout.json` 承载（见 SD-06）；旧 `shell.dashboard.enabled`
  与 `span.<app>` 仅在首启迁移阶段只读消费，不再双写旧 `desktop-storage.json`。
- 协议 v1.8 保持向后兼容：`shell/dashboard.at` 与 `shell/desktop.at` 继续发射
  `dashboard_toggle` / `dashboard_close`，宿主统一映射至桌面层独立活小组件显隐；新增
  `island_toggle`、`island_action`、`island_privacy`、`widget_unmount`、`widget_disconnect`
  总线动词与 `[ux-widget]` / `[ux-island]` 轨迹面，由 `scripts/tests/test_desktop_ux_03.py` 守护。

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
