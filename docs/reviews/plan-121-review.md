# PLAN-121 r2 · Linux 独立正式复审（第 1 次）

2026-12-28 · 第 1 次 · `review_scope: final` · `verdict: needs_fix` · [计划](../plans/121-desktop-ux-05-notifications-acs.md) · [实施报告](../reports/plan-121.md)

**结论：`needs_fix`（退回 `executing` 返修，不放行合并）。** 本轮独立复审在冻结基线与已签录 debug 制品上完整复跑了全部 Rust 单测（`test_shell_pack_lib_freshness` 1/1、`shell-pack` 16/16、`desktop_notifications` 5/5、`desktop_host` 38/38）、Python 套件（`test_desktop_ux_05.py` 5/5、`test_desktop_ux_04.py` 5/5、`test_desktop_ux_03.py` 6/6、`test_desktop_ux_02.py` 7/7、`test_desktop_ux_01.py` 11/11）、组合元数据校验（26/26）以及独立私有显示 `Xvfb :196` 真窗重放与截图审计：

- **已实证有效部分（AC-01 核心上行与 DEBT-025 修复）**：真实 `020-music-player` 空曲库通知已通过 `AceNodeDesktopWindow::drain_desktop_commands` → `ClientPump::drain_desktop_bus` → `rqhost::RqEvent::DesktopBus` → `DesktopHostState::reconcile_spawned` 上行并经宿主实名实例核验入库（`unread=1, badge="1"`）；打开通知面板保持未读数不变；`Escape`、外点 scrim、再次点击铃铛与点击通知行（`OpenSource` 发 `notes_open\t1` + 幂等 `notes_close`，后者命中 `close_idempotent_noop`）均同步复位 `visible=false, bell_highlighted=false` 并还焦 `slot=1`；键盘 `Delete` 可清除并原子持久化 `notifications.json`；`NotificationCenterHost` 纯状态机逻辑与 `--ux05-op` 夹具全部绿灯，新增用例单测耗时均远低于 10.000 s 门禁、零测试内隐式编译、全 debug profile，且报告诚实声明不以 Linux 结果签收 Windows（Windows 移交 `PLAN-124`）。
- **阻塞性缺口（`F-01`～`F-03` Blocker + `F-04` Medium）**：深度代码审查与 `Xvfb :196` 实机截图证实，大量核心契约能力仅停留在 `desktop_notifications.rs` 纯库与 `--ux05-op` 内存夹具中，**在真实宿主 `DesktopHostState`（`desktop_host.rs`）与编译面 `shell/notification_center.at` 处于零接线或半接线状态**：
  1. **`F-01`（Blocker · AC-03 / V-03 / AC-04 / V-04）**：`ingest_acs_task_event`、`request_acs_action`、`sync_tasks_to_island`、`consume_reminder_trigger` 在真宿主 `desktop_host.rs` 调用数为 **0**；通知中心与活动岛在运行态零对账；`NotesAction` 丢弃返回值且不路由 ACS 动作；`shell/notification_center.at` 与 `NotesSnapshot` 零动作按钮投影；`undo_clear` 未核验 `acs_grants` 过期/撤权/`grant_rev` 变更（可能复活失效动作）；`run_v03` 未触及任何真实 `auto-get`/`auto-man` 提供方任务。
  2. **`F-02`（Blocker · AC-05 / AC-02 / V-05 / V-02）**：`active_banner` 在 `view_desktop()` 零渲染、`tick_banner` 在 `Tick` 零调用、`PointerMoved` 零悬停暂停、`last_dnd_summary` 零界面展示、`MissingSource` 失效解释仅写 trace stderr（用户不可见）；`Tick` 未调用 `enforce_retention`；`PrivacyDndState::allows_banner` 对工作区 `Dnd` 与 `Priority` 逻辑等价。
  3. **`F-03`（Blocker · AC-02 / V-02）**：真宿主 `ArrowUp`/`ArrowDown` 未调用 `push_notes_surface()` 且 `NotesSnapshot` 无选中态投影（键盘浏览零视觉反馈），缺 `Tab` 进动作；`Xvfb :196` 实机截图证实通知卡片居中而非 §5.2 约定的右上角锚定；`t05_live_replay_receipt.json` 热态样本 `[2321.98, 30.82, 60.74] ms` 缺宿主侧精确 P95 ≤ 50 ms 证明；`ace_node_desktop.rs:218` 按字节水位切片未校验 `is_char_boundary` 存在 UTF-8 panic 风险；`desktop_host.rs` 零新增 UX-05 宿主集成单测。
  4. **`F-04`（Medium · SD-01 / SD-02 / 实施报告）**：`docs/reports/plan-121.md` 与规范增量 `SD-01`（`showdesk-ux-polish.md`）、`SD-02`（`notification-center.md`）超前将上述零接线能力写成已完整交付，暂不批准规范增量发布。

---

## 1. 冻结基线与独立性

- **复审者身份与边界**：独立审查会话（Antigravity subagent），无本案实施上下文，严格只读核查代码与产物，未修改任何产品源码、测试代码、子模块指针或 `.autoos/specs.json`，未触碰 `/home/zpm/autostack/{auto-os,auto-ui}` 主检出及 `/home/zpm/文档/ChatGPT/auto-os`，未执行任何远端推送，仅在 `.wt/os-121/auto-os` 新增本复审文档并作单独 doc-only 提交。
- **批准计划快照**：共享主检出 `auto-os` `main@ce4eae6b25d3c54a85dfab6b8585fbd0795890ed`（`docs/plans/121-desktop-ux-05-notifications-acs.md` blob `9f06f434a43a4f99abf6d6825ea2ad3b27554810`），`plan_revision: 2`，`status: execution_done`，`current_step: 5/7`。`# [PLAN-121]` 至 `## 9. 复审记录` 标题行（LF 规范化）UTF-8 语义指纹 SHA-256 为 `15af77ce18817528d2bd2e8c8e4adc4e93a4609f0f2d096fa480f4f009da18bb`。
- **实施专树与 `reviewed_commit`（冻结不变）**：

| 仓库（相对 `/home/zpm/autostack/.wt/os-121`） | 分支 | Base | `reviewed_commit` | 工作树状态 |
|---|---|---|---|---|
| `auto-os` | `plan-121-dev` | `e9f1325` | `f68bc70df07420b906f15053ab597eef34d4e028` | clean（本复审文档另作 doc-only 提交） |
| `auto-ui` | `os-121-dev` | `b14cfdcc` | `de3b41383d5d0148b5daf8506fc32908d9bcfe12` | clean |

- **只读兄弟仓（9 仓全 clean）**：`auto-lang@46dc107c17`、`auto-man@599270e`、`auto-down@ec81459`、`auto-parser@216385f`、`auto-web@f5ea253`、`auto-tools@339b0b4`、`auto-get@0b49579`、`auto-jade@3a63e03`、`auto-lookup@536787c`。
- **已签录候选目录复核（`/home/zpm/autostack/plan-artifacts/plan-121/target/debug`）**：

| 制品 | `ace-candidate.json` SHA-256 | 独立 `sha256sum` 实测 | 一致 |
|---|---|---|---|
| `ui-desktop` | `8b48efdc8852ed66904a96c2bd1c1c31c61b3af185d0bc12b7b14bc5649bd35d` | `8b48efdc8852ed66904a96c2bd1c1c31c61b3af185d0bc12b7b14bc5649bd35d` | PASS |
| `auto-ui-tool` | `1029c68ee8468515cff945e9470806b4b03c6bec5e98f4cb01f795e3fd7d284b` | `1029c68ee8468515cff945e9470806b4b03c6bec5e98f4cb01f795e3fd7d284b` | PASS |
| `auto` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` | `5bee231a7b8ad2f01a42b4406e94c7fa263e4efcec432fc9b348461b45e3c9ea` | PASS |

- **仓规禁令与健康检查**：
  - `.autoos/specs.json` 写检查：`auto-os`（`e9f1325..f68bc70`）与 `auto-ui`（`b14cfdcc..de3b4138`）差异中均为 0 处 `specs.json` 写入（PASS）。
  - `shell/notification_center.at` 与 `auto-ui/crates/auto-ui-runtime/assets/notification_center.at` 逐字节一致（`diff_rc=0`），`test_shell_pack_lib_freshness` PASS。
  - `python3 -B scripts/verify-app-links.py --metadata-only`：**26/26 PASS**（`apps.pins.json`，已退役 `auto-kanban`）。
- **平台范围与覆盖边界（r2）**：本轮按 `plan_revision: 2` 在 Spark Linux ARM64 共享桌面窗口（隔离 `CARGO_TARGET_DIR` + 私有 `Xvfb :196` 1280×800×24）独立复验 V-01～V-05 / AC-01～AC-05；Windows x64 共享窗验收按 r2 约定统一移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，本复审不以 Linux 结果签收 Windows；COSMIC/自有会话与真实锁屏收发移交 [PLAN-122](../plans/122-desktop-ux-06-tray-aunix-session.md)。

---

## 2. 验收映射（AC-01～AC-05 / V-01～V-05）

| AC / V | 纯库与 `--ux05-op` 夹具验证 | 真实共享桌面窗口与代码审查验证 | 当前结论 | 阻塞项 |
|---|---|---|---|---|
| **AC-01 / V-01** 真实空库消息上行核验、可收可清、任一关闭路径复位铃铛并还焦、不穿透、不重复开启（DEBT-025） | PASS（`desktop_notifications::ac01`、`--ux05-op v01`、`shell-pack` 16/16） | **基本 PASS，含 1 项安全隐患**：独立 `Xvfb :196` 实证真实 `020-music-player` 上行 `app_notify`（`unread=1, badge="1"`），`Escape`/外点/铃铛/行点击 `OpenSource` 全部复位铃铛并还焦 `focus=1`，重复 `notes_close` 命中 `close_idempotent_noop`，`Delete` 清除落盘；但 `ace_node_desktop.rs:218` 缺少 `is_char_boundary` 校验，且 `desktop_host.rs` 缺宿主级单测 | **PARTIAL / NEEDS FIX** | **F-03** |
| **AC-02 / V-02** 打开不清未读、筛选清除与有界撤销无误删、原区/原窗/原对象定位与失效解释、键盘访问、右上锚定、热态 P95 ≤ 50 ms | PASS（`desktop_notifications::ac02`、`--ux05-op v02`） | **FAIL**：`Xvfb :196` 证实打开不清未读、行点击标读并跳回 `slot=1`；但 `ArrowUp`/`ArrowDown` 未推面且无视觉选中高亮、缺 `Tab` 进动作、`MissingSource` 仅写 trace 无 UI 解释、`undo_clear` 未核验过期/撤销的 `acs_grants`、卡片水平居中而非右上锚定、无宿主侧热态 P95 ≤ 50 ms 实测证明（`t05_live_replay_receipt.json` 含 `2321.98 ms` / `60.74 ms`） | **FAIL** | **F-01, F-02, F-03, F-04** |
| **AC-03 / V-03** AutoGet/AutoMan 同局部 ID 隔离、终态仅一次、默认只读与授权控制、断连重查、与 UX-03 活动岛对账、清除不取消任务 | PASS（`desktop_notifications::ac03`、`--ux05-op v03`） | **FAIL**：`ingest_acs_task_event`、`request_acs_action`、`sync_tasks_to_island` 在真实宿主 `desktop_host.rs` 均为 **0 调用**；`NotesAction` 不分发 ACS 动作；`shell/notification_center.at` 无动作按钮渲染；`run_v03` 仅为纯内存结构体回放，未接入或诚实标注真实 `auto-get`/`auto-man` 提供方边界 | **FAIL** | **F-01, F-04** |
| **AC-04 / V-04** Clock/Calendar/Todo 外部调度触发消费、跨时区/休眠去重、稍后改期转发、删除零误报、未交付提供方诚实 `PendingProvider` | PASS（`desktop_notifications::ac04`、`--ux05-op v04`） | **FAIL**：`consume_reminder_trigger` 与 `mark_reminder_object_deleted` 在真宿主 `desktop_host.rs` 为 **0 调用**；`NotesAction` 调用 `forward_reminder_intent` 后仅压入内存 `Vec` 未转发且丢弃结果，面板无稍后/完成动作按钮 | **FAIL** | **F-01, F-04** |
| **AC-05 / V-05** `notes_enabled` 关闭静默、横幅 5 s 悬停暂停不删史、免打扰与退出摘要、OTP/`no_store`/锁屏投屏脱敏、冒充拒绝、保留上限与重启水位 | PASS（`desktop_notifications::ac05`、`--ux05-op v05`） | **FAIL**：`active_banner` 在 `view_desktop()` **0 渲染**，`tick_banner` 在 `Tick` **0 调用**，`PointerMoved` 无悬停暂停，`last_dnd_summary` 无界面展示，`Tick` 未定期调用 `enforce_retention`；`PrivacyDndState::allows_banner` 对 `Dnd` 与 `Priority` 行为等价 | **FAIL** | **F-02, F-04** |

---

## 3. 本轮独立实测记录与耗时（Test Discipline 审计）

- **机器占用检查**：运行前经 `nproc` / `uptime` / `ps` 实查（20 核，load 2.62 / 2.87 / 3.48），确认无竞争 `cargo`/`rustc`/`Xvfb`/`ui-desktop` 进程后，在隔离 `CARGO_TARGET_DIR=/home/zpm/autostack/plan-artifacts/plan-121/target` 下执行 `--offline --locked` 靶向复验，并选用空闲显示号 `:196` 执行独立真窗重放与截图审计（`finally` 干净终止，事后核查 0 残留进程）。
- **构建纪律审计**：
  - 日常测试内零隐式编译：`test_desktop_ux_05.py` 强制解析预构建 `UI_DESKTOP_BIN`，缺失直接抛 `FileNotFoundError`（PASS）。
  - Profile 纪律：全部复验均运行在 `dev`/`test` debug profile，无日常 `--release` 路径（PASS）。
  - 新增用例 ≤ 10.000 s 门禁：全部 12 个新增用例（5 `desktop_notifications` + 2 `shell-pack` + 5 `test_desktop_ux_05.py`）测试体耗时均 ≤ 0.044 s（PASS）。

### 3.1 本会话实际运行的测试套件汇总

| 测试模块 / 实际作用域 | 结果与计数（含排除/未跑） | 准备/编译 | 测试执行 | 清理 | 总计 / 备注 |
|---|---|---|---|---|---|
| `verify-app-links.py --metadata-only` | 26/26 PASS | 0.00 s | < 0.10 s | 0.00 s | `apps.pins.json` 校验通过 |
| `auto-ui-tools --lib test_shell_pack_lib_freshness` | 1 passed, 0 failed, 289 filtered | 25.54 s | 1.72 s | N/A | `shell-pack/src/lib.rs` 最新 |
| `shell-pack`（全部 lib/bin tests） | 16 passed, 0 failed | 0.26 s | 0.03 s | N/A | 含 2 项 PLAN-121 新增用例 |
| `auto-ui-runtime --features linux-x11 --lib desktop_notifications` | 5 passed, 0 failed, 1206 filtered | 34.58 s | 0.02 s | N/A | AC-01～AC-05 纯库单测 |
| `auto-ui-runtime --features linux-x11 --lib desktop_host` | 38 passed, 0 failed, 1173 filtered | 0.26 s | 0.51 s | N/A | 跨计划回归保护（本案 0 新增） |
| `scripts/tests/test_desktop_ux_05.py` | 5 passed, 0 failed | 0.00 s | 0.044 s | N/A | 复用签录 debug `ui-desktop` |
| `scripts/tests/test_desktop_ux_04.py` | 5 passed, 0 failed | 0.00 s | 0.024 s | N/A | 回归保护 |
| `scripts/tests/test_desktop_ux_03.py` | 6 passed, 0 failed | 0.00 s | 0.147 s | N/A | 回归保护 |
| `scripts/tests/test_desktop_ux_02.py` | 7 passed, 0 failed | 0.00 s | 0.141 s | N/A | 回归保护 |
| `scripts/tests/test_desktop_ux_01.py` | 11 passed, 0 failed | 0.00 s | 0.187 s | N/A | 回归保护 |
| 私有 `Xvfb :196` 独立真窗重放 + 截图审计 | **核心 AC-01 链路 PASS，同时实证 `F-03` 布局问题**：`020-music-player` 真实 `app_notify`（`unread=1, badge="1"`）→ 铃铛打开（`unread=1` 保留）→ `Escape` / 外点 `(120,300)` / 铃铛二次点击 / 行点击 `OpenSource`（`jump_focus ws=1,slot=1` + `close_idempotent_noop` + `unread=0`）均复位铃铛并还焦 `focus=1` → 键盘 `Delete` 清除落盘 `notifications.json`（`items=0, watermarks={"id:1": ...}`）；截图证实面板居中而非右上锚定且无横幅 | 0.80 s（Xvfb） | ~18.0 s | 0.20 s | 墙钟 19 s；事后 0 残留进程 |

### 3.2 新增测试用例逐项耗时与 ≤ 10.000 s 门禁审计

| 新增用例 ID | 验证行为与断言（Oracle） | Profile | 测试体耗时 | 门禁 |
|---|---|---|---|---|
| `ui::desktop_notifications::tests::ac01_authenticated_music_notify_and_spoof_rejection` | 实名 `020-music-player` 入库、冒充 `urgent`/`system`/特权动词拒收落审计、逐条清除复位 | dev/test | < 0.01 s | PASS |
| `ui::desktop_notifications::tests::ac02_explicit_read_filtered_clear_new_arrival_and_undo_merge` | `9+` 角标、打开不清未读、过滤清除保 `Ongoing`/`ActionRequired`、并发到达+撤销合并、无来源说明 | dev/test | < 0.01 s | PASS |
| `ui::desktop_notifications::tests::ac03_acs_task_namespace_isolation_and_read_only_guard` | `auto-get`/`auto-man` 同局部 ID 隔离、乱序防回退、默认只读拒取消、丢回执重查、终态仅一次 | dev/test | < 0.01 s | PASS |
| `ui::desktop_notifications::tests::ac04_reminders_dedupe_delete_and_pending_provider_honesty` | 未交付提供方 `PendingProvider` 拒收、唤醒/时区去重、稍后转发、删后零误报 | dev/test | < 0.01 s | PASS |
| `ui::desktop_notifications::tests::ac05_redaction_no_store_retention_and_restart_watermark` | OTP 脱敏、`no_store` 禁落盘、条数上限淘汰、锁屏脱敏、重启水位不重播 | dev/test | < 0.01 s | PASS |
| `shell_pack::tests::desktop_interactions::notification_row_click_emits_notes_open_and_idempotent_notes_close` | 筛选/撤销按钮发总线动词、行点击同发 `notes_open\t42` + 幂等 `notes_close`、关后外点零重发 | dev/test | < 0.02 s | PASS |
| `shell_pack::tests::desktop_interactions::shell_bell_button_toggles_notes_and_displays_badge` | 任务栏铃铛角标 `"1"` 渲染与点击发 `notes_toggle` | dev/test | < 0.02 s | PASS |
| `test_desktop_ux_05.py`（5 项：`test_v01`～`test_v05`） | `ui-desktop --ux05-op` 5 场景 JSON 断言 + `apps.manifest`/`notification_center.at` 静态检查 | debug bin | 0.044 s（全套） | PASS |

---

## 4. 阻塞与中危缺陷详情（Findings Package）

### `F-01`（Blocker · AC-03 / V-03 / AC-04 / V-04 / T-03, T-04）· ACS 任务摘要、活动岛对账与外部提醒消费在真宿主零接线，面板无动作按钮且撤销未核验授权过期

- **违反既有契约**：PLAN-121 §5.2（「最多两个动作……不复活已失效操作」）、§5.4（按提供方与任务 ID 归并，沿 UX-03 同一活动身份、默认只读、按授权提供暂停/继续/重试/取消、超时重查、提醒引用原对象并转发稍后/改期）、§6 V-03/V-04、§7 AC-03/AC-04。
- **基线与相关路径**：
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:2488-2492`（`DesktopBusCmd::NotesAction` 仅调用 `forward_reminder_intent` 且丢弃返回值）
  - `auto-ui/crates/auto-ui-runtime/src/ui/desktop_notifications.rs:1303-1323`（`undo_clear` 未检查 `acs_grants` 过期/撤权/`grant_rev`）、`1441-1491`（`build_notes_snapshot` 未投影 `actions`）
  - `auto-os/shell/notification_center.at` & `auto-ui/crates/auto-ui-runtime/assets/notification_center.at` & `auto-ui/crates/shell-pack/src/lib.rs`（行模板零动作按钮、零 `notes_action` 发送）
  - `auto-os/host/desktop/src/desktop_notifications.rs:361-566`（`run_v03` 仅使用内存结构体，未接入真实宿主或真实 `auto-get`/`auto-man` 任务）
- **期望 vs 实测**：
  - 期望：真实 `DesktopHostState` 可消费 ACS 任务摘要与外部提醒事件、实时同步至 `self.widgets_host.hub.island`（共享 `TaskActivityIdentity`）、在通知中心行内展示最多 2 个有效动作按钮并经 `NotesAction` 按权限/确认门控路由至 ACS 或提醒转发；撤销清除绝不复活因授权过期/撤权已失效的动作。
  - 实测：
    1. 在 `desktop_host.rs` 全局检索 `ingest_acs_task_event`、`request_acs_action`、`sync_tasks_to_island`、`set_acs_grant`、`consume_reminder_trigger`、`mark_reminder_object_deleted`，调用次数全部为 **0**；运行态活动岛与通知中心完全未对接。
    2. `shell/notification_center.at` 与 `NotesSnapshot` 未投影也未渲染任何动作按钮；用户无法在真实通知中心点击暂停/继续/重试/取消/稍后/完成。
    3. `DesktopBusCmd::NotesAction(id, act)` 只调 `let _ = self.notifications.forward_reminder_intent(id, &act, None);`，对 ACS 任务条目必然返回 `Err("not_a_reminder")` 并被静默吞掉。
    4. `undo_clear()` 仅校验 `rec.state.is_terminal()` 和 `deleted_reminder_objects`，当授权到期（`now_epoch_s > grant.expires_epoch_s`）或被撤权/`grant_rev` 升版时，仍保持 `act.valid == true` 复活失效动作。
- **关闭判据与最小复验**：
  - 在 `DesktopHostState` 接入 ACS 任务摘要与外部提醒入口（通过受控宿主路径/总线），每次 ACS 任务状态变化实时调用 `self.notifications.sync_tasks_to_island(&mut self.widgets_host.hub.island)`；
  - 将 `NotesAction` 按条目 `task_key` / `reminder_key` 分别路由至 `request_acs_action`（含权限/确认/重查与结果反馈）与 `forward_reminder_intent`；
  - 在 `NotesSnapshot` / `shell/notification_center.at` / `shell-pack` 投影并渲染每条最多 2 个有效动作按钮（同步刷新 `shell-pack` 并过 freshness）；
  - 在 `undo_clear()` 增加对 `self.acs_grants` 存在性、有效期、`service_instance_id` 与 `grant_rev` 的失效校验并补负例单测；
  - 新增 `desktop_host` 宿主级单测覆盖任务入库→活动岛同步→无权限拒绝→破坏性确认→丢回执重查→清除中心 0 `cancel`；若真实 `auto-get`（`downloads-service`）/ `auto-man` 实时进程桥或外部提醒调度器尚待上游交件，在报告中按 §10 如实记录已验范围与待上游交件项（不以纯内存夹具替代真提供方验收）。

### `F-02`（Blocker · AC-05 / AC-02 / V-05 / V-02 / T-02, T-05）· 横幅、悬停暂停、免打扰退出摘要与 `MissingSource` 解释在真宿主零呈现

- **违反既有契约**：PLAN-121 §5.1（「对旧无来源记录显示说明」）、§5.3（「本区普通横幅约 5 秒，聚焦、悬停或读屏时暂停，连续只展开一张，消失不删史。分区、时段、分享与全屏免打扰只放行显式例外，结束给摘要」）、§7 AC-02/AC-05。
- **基线与相关路径**：
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:1399-1527`（`Tick` 未调用 `tick_banner` 与 `enforce_retention`）、`1181-1199`（`PointerMoved` 未更新 `banner_hovered`）、`2018-2023`（`MissingSource` 仅写 trace）、`3680-3794`（`view_desktop` 未渲染 `active_banner` 与 `last_dnd_summary`）
  - `auto-ui/crates/auto-ui-runtime/src/ui/desktop_notifications.rs:320-329`（`PrivacyDndState::allows_banner` 对 `Dnd` 与 `Priority` 无区分）
- **期望 vs 实测**：
  - 期望：本区非免打扰普通通知到达时在桌面呈现最多 1 张非抢焦横幅（约 5 s 自动收起且保留历史，悬停/聚焦/读屏暂停，锁屏/投屏脱敏）；免打扰结束时呈现汇总摘要；点击旧无来源或已卸载来源通知时在界面给出明确说明与查找提示；过期条目随宿主时钟推进自动淘汰。
  - 实测：
    1. `active_banner` 与 `tick_banner` 在 `desktop_host.rs` 中调用数均为 **0**，`020-music-player` 实机发送通知后桌面无横幅呈现也无计时推进；
    2. `last_dnd_summary` 仅赋值于内存字段，从未投影到横幅或通知中心；
    3. `open_notification_item()` 命中 `MissingSource` 后仅执行 `emit_notify_trace`，默认关闭 trace 时界面静默关闭、无任何解释；
    4. `allows_banner()` 第 325-328 行无论工作区为 `Dnd` 还是 `Priority` 均返回 `self.dnd_exceptions.contains(source_app)`，两种偏好无语义区分。
- **关闭判据与最小复验**：
  - 在 `view_desktop()` 渲染单张非抢焦横幅层（支持锁屏/投屏脱敏），在 `Tick` 驱动 `tick_banner(dt_ms)` 与 `enforce_retention(now_s)`，在 `PointerMoved` 检测横幅命中以更新 `banner_hovered`；
  - 将免打扰退出摘要与 `MissingSource` 解释以可见非抢焦 UI 反馈呈现给用户；
  - 明确区分 `WorkspaceDndPref::Dnd`（全静默，仅可信面紧急通知放行）与 `WorkspaceDndPref::Priority`（放行 `dnd_exceptions`），并补齐单测与真宿主验证。

### `F-03`（Blocker · AC-02 / V-02 / AC-01 / T-01, T-02, T-05）· 键盘导航零视觉反馈与缺 `Tab`、卡片未右上锚定、缺热态 P95 ≤ 50 ms 宿主实证与 UTF-8 切片安全缺陷

- **违反既有契约**：PLAN-121 §5.2（「右上手动关闭面板……方向键浏览、Tab 进动作、Delete 清除、Esc 还焦」）、§7 AC-02（「热态反馈 P95 ≤ 50 ms」）。
- **基线与相关路径**：
  - `auto-ui/crates/auto-ui-runtime/src/ui/iced/renderer/desktop_host.rs:974-1005`（`ArrowUp`/`ArrowDown` 未调用 `push_notes_surface()`，无 `Tab` 分支）
  - `auto-ui/crates/auto-ui-runtime/src/ui/desktop_notifications.rs:1441-1491`（`build_notes_snapshot` 未标记 `selected_index`）
  - `auto-os/shell/notification_center.at:72-78`（`items-center` 致卡片顶部居中；`Xvfb :196` 截图实证）
  - `auto-ui/crates/auto-ui-runtime/src/ui/ace_node_desktop.rs:218-222`（`&payload[wm..]` 未检查 `is_char_boundary(wm)`）
  - `plan-artifacts/plan-121/t05_live_replay_receipt.json:95-99`（`hot_action_ms_samples: [2321.98, 30.82, 60.74]`）
- **期望 vs 实测**：
  - 期望：方向键移动选中项时面板即时重绘并高亮当前项，`Tab` 进入当前项动作；面板锚定右上角且布局不挤变形；宿主侧实测热态通知交互（开关/清除/过滤）P95 ≤ 50 ms；`drain_desktop_commands` 对任意 UTF-8 字符串永不 panic；有 `desktop_host` 宿主级单测覆盖。
  - 实测：按 `ArrowDown`/`ArrowUp` 不触发 `push_notes_surface()` 且无高亮；`Tab` 未处理；`Xvfb :196` 截图显示通知卡片停留在屏幕顶部中央而非右上角；交付收据 `hot_action_ms_samples` 为 `[2321.98, 30.82, 60.74] ms`（未证明 P95 ≤ 50 ms）；`&payload[wm..]` 在非追加多字节重置场景下可触发 UTF-8 切片 panic；`desktop_host.rs` 本案 0 新增单测。
- **关闭判据与最小复验**：
  - `ArrowUp`/`ArrowDown` 调用 `push_notes_surface()` 并在快照中体现选中行高亮，补充 `Tab` 键切换选中项动作；
  - 将 `shell/notification_center.at`（含 `auto-ui` 副本与 `shell-pack`）调整为右上角锚定与清晰标题/筛选栏布局，通过 `Xvfb` 截图复核；
  - 修复 `ace_node_desktop.rs:218` 为 `if payload.len() >= wm && payload.is_char_boundary(wm)` 并补多字节重置单测；
  - 在宿主侧记录热态交互 `input -> commit/surface` 真实耗时，并在独立 Xvfb 多轮采样证明 P95 ≤ 50 ms；新增 `desktop_host` 宿主级 UX-05 单测。

### `F-04`（Medium · SD-01 / SD-02 / 实施报告）· 规范增量与实施报告超前宣称未接线能力已交付

- **违反既有契约**：`/auto-plan:review` 规范增量复核规则（仅记录真实已落地行为，不得将未接线桩或纯内存夹具写作现行交付契约）。
- **相关路径**：
  - `auto-os/docs/reports/plan-121.md`（§1.2～§1.4、§2）
  - `auto-os/docs/specs/shell/notification-center.md`（SD-02 §2～§5）
  - `auto-os/docs/specs/shell/showdesk-ux-polish.md`（SD-01 SD-05）
- **期望 vs 实测**：报告正确声明了 Linux 范围与 Windows 移交 `PLAN-124`、真锁屏移交 `PLAN-122`，但将 `F-01`～`F-03` 中尚未接入真宿主的能力（ACS 摘要与活动岛对账、外部提醒消费、横幅悬停暂停/DND 退出摘要、`MissingSource` 界面说明、键盘高亮与热态 P95）写成已完整交付。
- **关闭判据**：随 `F-01`～`F-03` 真宿主接线与实测完成后同步刷新 `docs/reports/plan-121.md`、SD-01 与 SD-02，诚实列出实机验收数据与上游提供方未交件边界，复审再次对账通过后方可批准发布。

---

## 5. 文档增量复核与待办门禁

- **规范增量裁决（本轮暂不批准）**：
  - `SD-01`（`docs/specs/shell/showdesk-ux-polish.md`）：暂缓批准（受 `F-02`/`F-03`/`F-04` 阻塞）。
  - `SD-02`（`docs/specs/shell/notification-center.md`）：暂缓批准（受 `F-01`/`F-02`/`F-03`/`F-04` 阻塞）。
  - `supersedes_spec_components` / `new_spec_components` / `touched_goals`：保持 `[]`，待返修复审通过时按实际落地面冻结。
- **计划状态与下一步动作**：
  - 结论：`verdict: needs_fix`。
  - 共享计划（主检出 `auto-os` `docs/plans/121-desktop-ux-05-notifications-acs.md`）应由协调者退回 `status: executing`，重开受影响任务（T-02～T-05；保留 T-01 核心上行进展并随 `F-03` 补 UTF-8 边界防护）并重算 `current_step`，在 §9 登记本轮 `stage: review` `needs_fix` 回执并链接至本复审文档。
  - 在同一专用工作树 `/home/zpm/autostack/.wt/os-121/` 上完成 `F-01`～`F-04` 返修、重签 debug 候选三件套并更新实测证据后，再次提交第 2 次独立复审（`T-06 review`）。
- **合并阶段保留项（归 `T-07 merge`）**：复审通过后的跨仓串行合入、路线 `docs/roadmaps/autoos-desktop-experience.md#ux-05` 与台账更新、计划归档及工作树清理；Windows x64 共享窗验收移交 [PLAN-124](../plans/124-desktop-ux-08-joint-acceptance.md)，COSMIC/自有会话与真实锁屏收发移交 [PLAN-122](../plans/122-desktop-ux-06-tray-aunix-session.md)。
