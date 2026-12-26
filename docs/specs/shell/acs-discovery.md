# Spec: ACS 本机可用性、设置与启动定位

状态：已交付（[PLAN-115](../../plans/archive/115-acs-local-discovery.md) · ACS-16B）
适用对象：AutoOS 桌面宿主（`host/desktop/src/acs.rs`、`ace_host.rs`、`main.rs`）、系统设置（`auto-os-config`）、启动器（`auto-launcher`）、ACS Studio（`auto-acs-studio`）
前置依赖：[ACS 版本目录与发行快照规范](../release/acs-catalog.md)（PLAN-114）

## 1. 宿主只读状态模型（AC-01）

桌面宿主（`host/desktop/src/acs.rs::evaluate_local_capabilities`）读取随包校验的 `acs.catalog.public/1` 快照，按 `(target_version, target_os, target_arch, host, principal_account, principal_app)` 与本机只读状态叠加，输出 `acs.local-status/1` 报告。

五条状态维度严格分离，互不替代：

| 维度 | 值域 | 约束 |
|---|---|---|
| `platform_support` | `supported` / `preview` / `host_only` / `unsupported` / `pending_verification` | 仅取自匹配版本与平台/宿主的公开目录记录；缺记录为 `pending_verification` |
| `install_state` | `installed` / `not_installed` / `builtin` / `platform_delegated` / `unknown` | 独立于进程存活；按需待机与未安装严格区分 |
| `policy_state` | `allowed` / `denied_for_app` / `pending_check` / `unknown` | 按 `(account_id, app_id, capability_key)` 隔离；进程存活不得推断具备授权 |
| `instance_state` | `ready` / `standby_on_demand` / `fault` / `unknown` / `not_applicable` | 按需待机不标为故障；故障保留获准查看的诊断日志 |
| `freshness` | `fresh` / `stale` / `unknown` | 过期快照标记 `stale` 并归入需处理，不冒充可用 |

**无副作用硬约束**：查询列表、筛选、查看说明与获准日志不得唤醒提供方、不得弹出授权窗、不得探测用户数据（`side_effects` 恒为 `{read_only: true, provider_wakeups: 0, auth_prompts: 0, user_data_probes: 0}`）。

## 2. 新旧启动协议共存与路由安全（AC-02）

经 T-01 核查，Spark 采用的 AutoUI 桌面表面通道为 `crates/auto-ui-runtime/src/ui/ace_node_desktop/surface_client.rs`（子进程侧）与 `crates/auto-ui-runtime/src/ui/iced/renderer/desktop_surface_io.rs`（宿主侧），既有 `autoos.launch\t<id>` 仅接受单个不含制表符或控制字符的应用 ID。

本规范明确分离新旧两条通道，**绝不向旧命令尾部盲拼路由字段，绝不把路由参数交给任何命令解释器或 Shell**：

- **旧协议 `launch/1`**：`autoos.launch\t<app_id>`，保持历史应用启动与单实例聚焦语义不变；若携带额外路由字段一律拒绝（`rejected_legacy_extra_fields`）。
- **新协议 `acs-route/1`**：`acs.route/1\t<req_seq>\t<target_app>\t<capability_key>\t<view_tab>\t<source>`，经宿主 `AcsRouter` 校验：
  - `target_app` 仅允许已登记接收方；`capability_key` 仅允许 `[a-z0-9-]{1,64}`；`view_tab` 仅允许 `gallery | detail | guides | composer`；`source` 仅允许 `launcher | settings | managed-desktop | legacy-launcher | test`；`req_seq >= 1`。非法或含注入字符的参数直接拒绝（`rejected_invalid_params`，`business_actions = 0`）。
  - 重复或过期 `req_seq <= last_seq` 幂等忽略（`dedup_ignored`），不重复聚焦或执行。
  - 首启通过环境变量（`AUTO_OS_ACS_ROUTE_PROTOCOL`、`AUTO_OS_ACS_ROUTE_PACKET`、`AUTO_OS_ACS_ROUTE_KEY`、`AUTO_OS_ACS_ROUTE_VIEW`）传递，同窗再次激活保持单进程单窗并仅更新导航包（`<seq>|<key>|<view>|<source>`）。
  - 未知能力键自动降级回目录（`fallback_catalog`，`effective_view = "gallery"`）并保留未保存草稿；接收方缺席时保留设置说明（`receiver_missing_settings_fallback`）。

## 3. 系统设置与 Launcher 入口（AC-03）

- **系统设置（`auto-os-config`）**：在侧栏 `System Overview` 旁新增 `System Capabilities`（系统能力），提供 `All`（全部）、`Available`（可用）、`Needs Attention`（需处理）筛选与关键词检索，展示分栏状态、限制、处理建议、获准日志与前往 ACS Studio 入口；打开列表零副作用，接收方缺席时原地保留说明。
- **Launcher（`auto-launcher`）**：新增只读能力别名与动作检索（覆盖 `下载`、`剪贴板`、`日志`、`快查`、`截图`、`笔记`、`待办`、`设置`、`安装`、`ACS Studio` 等中英文与旧名），命中能力项时经 `acs.route/1` 发出结构化路由意图，保留普通应用 `launch\t<id>` 历史启动行为。

## 4. 验证入口

- 宿主 CLI：`ui-desktop --acs-eval-status`、`ui-desktop --acs-route-replay`
- Rust 单元测试：`cargo test -p os-desktop -- acs`
- 专项验收脚本：`python3 scripts/tests/verify_acs_discovery.py --case states|routes|desktop|all`
- 与 ACS Studio 共享的导航样本：`scripts/tests/fixtures/acs/navigation-samples.json`（`acs.navigation-samples/1`）
