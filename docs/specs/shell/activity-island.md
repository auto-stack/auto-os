# Spec: 活动岛（Activity Island）与共享任务身份

> Source of truth for the Activity Island chrome, multi-activity arbitration,
> privacy/protected-surface projection, focus restoration, and UX-05/UX-06
> handoff contracts introduced by PLAN-119 (UX-03).
> 实现：auto-ui `crates/auto-ui-runtime/src/ui/desktop_widgets.rs`
> （`ActivityIslandState` / `TaskActivityIdentity` / `IslandProjection`）、
> `desktop_widgets_host.rs`、`desktop_host.rs`；auto-os `shell/shell.at`
> （`IslandToggle` 任务栏入口）、`host/desktop/src/desktop_widgets.rs`；
> 验证夹具 `scripts/tests/test_desktop_ux_03.py`。

## SD-01 共享业务身份与 UX-05 任务视图接口

- **无双份业务态**：活动岛是业务提供方的投影面，Shell 与岛**不持有**第二份播放队列、
  待办库或下载器；岛上主动作直接经 `WidgetHub::dispatch_action` 路由至同一提供方实例，
  与桌面小组件、主窗共享同一 `revision` 与单实例约束（如音乐 `playback_instance_count == 1`）。
- **任务身份交接（UX-05 / PLAN-121）**：每条活动携带 `TaskActivityIdentity { provider_id, task_id }`
  与可选 `progress_pct`，供 PLAN-121 通知中心与 ACS 下载/提醒同源订阅与去重；本规范在
  UX-03 阶段以任务样本验接口，ACS 真实下载联调归 PLAN-121。

## SD-02 尺寸、仲裁、冻结与键盘还焦

- **尺寸与动作上限**：空闲自动让位隐藏（除非显式 `idle_pinned`）；收起态宽 `200 lpx` ×
  高 `42 lpx`，展开态宽 `384 lpx`；最多暴露 `3` 枚常用动作（`ISLAND_MAX_ACTIONS = 3`）。
- **仲裁优先级**：`pinned` > 交互中计时/通话（`Timer`/`Call`）> 媒体（`Media`）>
  传输（`Transfer`）；低优先或后来活动累加 `overflow_count`（`+N`），不抢夺当前焦点。
- **交互冻结**：处于 `expanded`、`hovered`、`keyboard_active` 或 `dragging` 状态时，
  `selection_frozen == true`——新到达的高优先活动仅累加计数，**禁止**偷换当前按钮。
- **收起、键盘与还焦**：暂停保留条目不误删；关闭钮（`×`）、`Esc` 或外点仅收起展开态并
  恢复展开前焦点窗槽位（`restore_focus_slot`）。支持 `Alt+I` 与无鼠标键盘轮切
  （`cycle_keyboard`），支持复制视图至桌面网格（`copy_active_island_to_grid`，满格返回
  `GridFullGuideEdit` 引导整理）。

## SD-03 全屏、隐私与动效合同（UX-06 接缝）

- **全屏托盘折叠（交付 PLAN-122 / UX-06）**：宿主进入全屏（`flags.fullscreen == true`）时，
  岛切换为 `IslandPresentation::TrayFolded` 收进系统保留位，零遮挡前景全屏内容。
- **隐私最小投影**：
  - 投屏/录屏共享（`flags.screen_sharing == true`）：隐藏 `private_title == true` 的曲目名、
    艺人或任务标题，仅输出泛化占位文案（如「媒体播放中」「任务进行中」）。
  - 锁屏（`flags.locked == true`）：仅保留 `authorized_on_lockscreen == true` 且非私密摘要，
    未授权条目标题零泄露。
- **性能与动效门限**：热态操作反馈 P95 ≤ 50 ms；常规展开/收起动效 `170 ms`（满足 140～200 ms），
  开启减少动态（`flags.reduced_motion == true`）时收敛至 `60 ms`（≤ 80 ms 淡变）。

## SD-04 释放与故障隔离

- 任一挂载卸载后即时释放专属表面与 Tick 订阅，过期 `mount_gen` 回调由 `WidgetHub` 拒绝
  （`ReceiptStatus::StaleGeneration`），确保旧回调零污染重开视图；异常来源可按实例退回
  可诊断启动入口而不影响其余小组件、桌面布局与主窗。
