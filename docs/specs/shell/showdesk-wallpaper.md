# Spec: 显示桌面（负一屏）与壁纸选择 carousel

> Source of truth for the show-desktop workspace and wallpaper picker
> semantics introduced by PLAN-019. Protocol face: auto-lang
> `schema/projection-protocol-v1.md` v1.7 (§2 fields, §4 verbs).
> Host implementation: auto-lang `ui/session.rs` (`WmState` bookkeeping)
> + `ui/iced/renderer.rs` (execute arms, projection).
> Shell consumption: auto-os `shell/shell.at` (sliver) + `shell/desktop.at`
> (picker layer).

## SD-01 负一屏（显示桌面）

- 语义对齐 Win11「显示桌面」，实现 = **保留空工作区**（非最小化全部——
  用户裁定否定 win_min 同族，PLAN-014 W-05 语义由本 spec 接管）。
- `show_desktop` 动词：懒建保留分区（追加尾部），记录 `showdesk_origin`
  = 进入前 current，切入。**幂等**：已在负一屏不覆盖 origin。
- `showdesk_return` 动词：picker 若开着先关 → current = origin → origin
  清零；无簿记 = no-op。
- 排除规则（负一屏躲开常规分区导航）：
  1. `__wm_workspaces` 投影过滤保留分区（pager 切换条不可见）；
  2. `workspace_next`/`prev` 环切跳过；
  3. `workspace_close` 保留分区静默拒绝（先于非空/保底 toast 门），
     删除其他分区时簿记下标压实跟随（删 origin → 迁至并入前驱）；
  4. `send_to` 目标为保留分区拒绝；
  5. 负一屏上 `activate` = 先 return 再启动/聚焦（新窗落 origin，
     防穿帮）。
- 入口：任务栏最右缘 sliver（PLAN-035 SD-04：`w-2` 细条 + 左缘分隔线
  + hover 高亮满覆盖——视觉类落内容 col，hit 带 = 可视条带（8×40，
  PLAN-021 线 B 合同；原 mouse-area 样式臂被视觉包装撑满任务栏全高 =
  「高亮盖不满/条带越界」根因）+ hover popover 提示「显示桌面/恢复
  桌面」（随 `__wm_showdesk` 动态；DSL 无 tooltip 原语，锚定 popover
  自建——P548-D2 债不动）），toggle 判据 = `__wm_showdesk` 投影等式
  （`"1"` → return，`""` → show_desktop）。
- `__wm_showdesk`（协议 §2）："1"/""，随分区指纹段差分同步（进出必翻
  current 位），无独立指纹段。

## SD-02 壁纸选择 carousel

- 载体：desktop.at 底部居中 popover（720px 面板；锚点坐标 `__wp_x`/
  `__wp_y` 由宿主按可用区算好注入——贴任务栏上方留 8px，.at 零算术），
  `__wp_picker == "1"` 门控——仅负一屏有意义（组合臂保证）；关态桌面零
  渲染。外点/Esc（popover `ondismiss`）→ `wallpaper_close`，归属规则
  宿主收口。
- 双态渲染（判据 `__wp_preview`，载荷 = 预览图**路径**，"" = carousel
  态）：
  - carousel 态（FU7 重设计——用户走查裁定）：横向滑窗一次只显 5 枚
    （`__wp_visible` 宿主切片注入，滑动起点 `picker_win` 宿主簿记、端点
    clamp）。缩略图 120×68 cover；**单击缩略图 = `set_wallpaper` 立即
    应用**（真桌面即合成预览——图标在新壁纸上实时可见）。当前壁纸
    primary 描边（path 等式判据）；pick 打开时游标对齐当前壁纸。「预览」
    钮进大图。
  - 预览态：大图 contain + ‹›（`wallpaper_nav` 环绕）+ 返回钮（空参
    `wallpaper_preview`）。
- 导航语义（FU7 定案）：**导航不应用、点选才应用**——‹›/←→ 只移动
  滑窗/游标；构图对比经点选逐张应用（flip 所见即所得）。滚轮直切需
  DSL mouse-area 增 wheel 事件——框架债归 PLAN-631 MouseArea 族。
- 键盘（宿主订阅层 PICKER_KEYS_OPEN 原子门控——仅 picker 开时消费；
  负一屏无文本焦点窗，吞键无副作用）：
  - ←/→：carousel 态 = `picker_win` ±1 滑窗（`__wp_visible` 重注入）；
    预览态 = 大图游标环绕（`__wp_preview` 随写）。
  - Esc：预览态 → 回 carousel 态；carousel 态 → 关闭
    （execute_wallpaper_escape）。
- 注入面（协议 §2）：`__wp_picker`/`__wp_preview`/`__wp_dir`/
  `__wp_current`/`__wp_items`(+`wp_paths` 平行列表)/`__wp_visible`（滑窗
  切片）/`__wp_x`/`__wp_y`（底部锚点）。候选供源 = `scan_wallpapers_dir`
  （jpg/jpeg/png 文件名升序）。直写 + view_dirty（不走 shell 指纹门控
  ——桌面面字段直写先例）。

- **在屏合同（PLAN-035 SD-04）**：锚点坐标由宿主注入臂对
  `usable_rect`（viewport - dock 预留边）钳制（720 面板右下界内收、
  底部居中贴任务栏留 8px）——任意开启时刻面板完整在屏、×/Esc/外点
  关闭可达。桌面层坐标锚 popover 内容一律以 open 态条件包守卫（内容
  不物化即无可泄漏绘制/命中面——关闭态合成层内容泄漏 = 任务栏幽灵块
  根因，PLAN-035 T-02；深层绘制路径债登记 DEBTS）。

## SD-03 更换壁纸组合与返回归属（用户裁定）

- **两个操作一个组合**：显示桌面（SD-01）与 carousel（SD-02）自足；
  「更换壁纸…」入口（desktop.at 图标/空白右键菜单）发 `wallpaper_pick`
  = show_desktop 幂等 + picker 开 + 归属裁决。
- **归属规则：谁切屏，谁负责切回**（宿主单点 `picker_return_on_close`）：
  - 组合调用（到达前不在负一屏）→ `return_on_close = true` → 关闭
    （选完/Esc/遮罩）自动 `showdesk_return` 回 origin；
  - 用户自入负一屏后开 picker → `return_on_close = false` → 关闭只关
    面板，不代管返回。
- 设置面入口（FU8）：os-config「切换壁纸」按钮经 config.at
  `wallpaper_request` 字段值变化通道触发**同一组合臂**（跨进程现成通道
  ——宿主 400ms mtime 轮询差分只认值变化、不清值，config 单写方仍为
  daemon/设置面；归属规则同点收口，.at 侧零分支）。
- 目录浏览：「浏览…」→ `wallpaper_browse_dir`（宿主 rfd pick_folder，
  无父窗绑定 v1）→ 选定走 `set_wallpapers_dir` 同一写臂（config 单源 +
  mtime 热轮询）+ 候选重扫 + 预览/游标簿记复位；取消 no-op。单目录语义
  不变（`wallpapers_dir` 解析链 config → env → 探测目录）。
- vue 端对拍：v1.7 协议文档承载（本版实现 = vm 端；vue 后续按文档实现，
  UI 形态自定）。

## SD-04 每壁纸图标布局记忆

- 键控：`shell.desktop.positions`（缺省底稿，兼容回退）+
  `shell.desktop.positions.wp/<fp>`。`fp` = 归一化壁纸路径 FNV-1a 64 位
  十六进制；归一化 = `\`→`/` + ASCII 小写折叠（非 ASCII 不折叠——NTFS
  大小写折叠仅 ASCII 等价）。`#hex`/`builtin:`/空壁纸无布局语境 → 缺省
  底稿。
- 读：壁纸键优先，缺席回退缺省底稿（首次切到该壁纸继承默认摆布）。
- 写：
  - 拖拽落格 → 当前壁纸键（键控壁纸）或缺省底稿（非键控壁纸）；
  - `set_wallpaper` 切换 → 切前把旧壁纸 effective 布局快照固化到旧键
    （幂等——缺席键固化当前继承值），切后按新键重注入格子表。
- 语义：壁纸 A/B 各自摆布互不覆盖、切换跟随、flip 对比所见即所得、
  重启保持（storage 持久）。

## SD-05 分主题壁纸双槽（PLAN-043 Phase 3）

- 契约：`DesktopConfig` 增 `wallpaper_path_dark` / `wallpaper_path_light`
  双槽（用户钦定记忆面）；`wallpaper_path` 仍是渲染层读的**活跃单源**
  （槽不直接驱动渲染，boot/切主题时把槽值灌入单源）。
- 写臂：`set_wallpaper` 动词写**当前主题**槽（另一槽不动）；
  `set_theme` 动词切主题后，目标槽非空且 ≠ 活跃值 → 应用槽值（复用
  旧布局快照/落盘/快照全撤/格子重注入同链）。槽空 = 维持当前壁纸。
- 迁移/启动（`load()` 尾 `apply_per_theme_wallpaper_slots`）：
  ①存量单值播种（当前主题槽空且单值非空 → 灌槽，幂等，不碰另一主题
  槽）；②boot 按生效主题取槽（槽非空 → 活跃单值跟随；内存生效不
  回写）。
- 路径规整：`execute_set_wallpaper` 入口统一 `\`→`/`——`__desktop_cmd`
  VM 字符串管道吃反斜杠（实机 `D:\Down\...` 落盘成 `D:Down...`、靠目录
  首图兜底假活的先例）。
- 已知状态面风险：`desktop-storage.json` 的图标/布局键仍是 load-once +
  整文件覆盖写（config.at 键级合并不覆盖此文件）——多实例并行下外部
  改写会被运行实例内存态整体写回（PLAN-043 复审 F-R1 实证）；根修 =
  单实例防御 + storage 合并写（移交候选，非本 spec 契约）。

## SD-06 多维布局键继承与版本化持久化恢复（PLAN-118 / UX-02）

- **布局键扩展（AC-04）**：独立版本化文件 `desktop-layout.json`（`schema_version: 2`）
  以四维 `LayoutKey = (user, workspace_id, output_profile, wallpaper_key)` 索引
  布局页，沿用 SD-04 路径斜线归一 + ASCII 小写折叠 + FNV-1a 64 位指纹算法
  （`#hex`/`builtin:`/空壁纸落 `default` 底稿）。新工作区或新壁纸仅在首次命中
  时继承一次底稿，之后互不覆盖；仅显式标记 `all_workspaces = true` 的对象跨区
  共享。`wallpaper_path_dark`/`wallpaper_path_light` 与活跃 `wallpaper_path`
  单值播种语义保持不变。
- **幂等旧布局迁移（AC-04）**：首启若无新版布局文件，先只读预演旧
  `desktop-storage.json`（读取 `entry_migration.rs` 已完成的 `kanban → 013-todo`
  结果），依次消费 `shell.desktop.positions.wp/<fp>` 与 `shell.desktop.positions`
  （同 ID 末值胜），排除 `shell.desktop.hidden` 并保留固定栏差异与自定义项；
  迁移标记（`migrated_from_legacy: true`、`migration_count: 1`）与迁入内容在
  同一原子提交落盘，后续重启不再重复导入，且**不双写**旧 `desktop-storage.json`。
- **写安全、并发合并与损坏恢复（AC-05）**：写路受 `auto_host_runtime::state_file::with_lock`
  进程间文件锁保护，锁内重读盘上最新版本——若修改键集无交集则自动合并并递增
  修订，若同修订修改同键则拒绝覆盖并返回 `RevisionConflict`；落盘先备份 `.bak`、
  写同目录临时文件并 `sync_all` 原子替换、最后回读校验通过才确认提交。若主文件
  损坏，隔离为 `.corrupt.bak` 后优先从 `.bak` 恢复，若备份亦缺失则安全降级回旧
  读路预演并给出显式提示。
- **实现锚**：auto-ui `crates/auto-ui-runtime/src/ui/desktop_layout.rs`（`LayoutStore` /
  `preview_legacy_migration`）、auto-os `host/desktop/src/desktop_layout.rs`、
  验证夹具 `scripts/tests/test_desktop_ux_02.py`（V-04/V-05 + 真双进程并发锁测）。
- 验证：desktop_config 作用域 19/19（槽往返/单值播种/boot 取槽/播种
  不碰邻槽 + `save_merges_external_field_changes` 合并回归带新字段）；
  实机深浅切换跟随（MCP acceptance，config 实录）。钦定值：深=
  `D:/Down/stella-os/wallpapers/purple.png`、浅=`.../songyu.png`。

## 验证

- 宿主单测（auto-lang，`cargo t <filter>`，Category A 允许——本 spec 由
  改 crates 的计划引入）：showdesk 状态机/排除规则/投影过滤、pick-close
  归属两分支、nav 滑窗（clamp/端点/游标）、Esc 链、布局键控迁移、
  `wallpaper_request` 差分触发、七动词 encode/parse roundtrip。
- 合同对拍：v1.7 §2/§4 字段行与 sync 实现一致；schema_drift 日常档绿。
- vue a2vue 金样：desktop.at 资产变更后 `AUTO_LANG_UPDATE_GOLDEN=1` 重
  生成（已执行）。
- 实机冒烟（人工清单，PLAN-012 先例；shell 宿主无 VM/MCP 通道——
  per-app harness 不适用）：
  1. sliver hover 高亮 → 点击切负一屏（空桌+图标+壁纸）→ 再点返回，
     窗口/焦点原样（AC-01）；
  2. 右键「更换壁纸…」→ 负一屏 + picker → 点缩略图立即换装（图标在新
     壁纸上）→ Esc/外点/选完自动回 origin（AC-03）；
  3. sliver 自入 → 右键更换壁纸 → 关闭留在负一屏（AC-04）；
  4. 预览态 ‹›/←/→/返回/Esc 逐级退回（AC-05/06）；
  5. 「浏览…」原生对话框换目录、列表重扫（AC-07）；
  6. 壁纸 A/B 各摆布局来回切换跟随、重启保持（AC-08）。
