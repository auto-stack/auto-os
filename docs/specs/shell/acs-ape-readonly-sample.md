# Shell 规范：ACS-08 APE 只读下载状态项样板（`acs.ape-readonly/1`）

- **状态**：已交付（`PLAN-134`，Spark Linux ARM64 验真通过；Windows/Aunix 实窗 `.apepkg` 挂载待目标主机签收）
- **责任仓**：`auto-os`（`host/desktop/src/acs_ape_sample.rs`）
- **上游路线**：[ACS 系统能力建设路线 §4 ACS-08](../../roadmaps/autoos-capability-system.md#acs-07)
- **关联设计**：[Design 11 §5 库与 APE 的选择](../../design/11-autoos-capability-system.md#L106-L121)、[APE 宿主契约](../../../../auto-lang/docs/specs/ace-migration/ape-host.md)

---

## 1. 最小授权边界与五重交集

首个动态 APE 样板为 `ui.status/v1` 只读下载状态项，严格执行 `Design 11 §5` 规定的五重权限交集：

```text
effective = host_cap ∩ plugin_requested ∩ user_granted ∩ service_policy_cap ∩ resource_scope
```

1. **只读宿主上限（`readonly_host_cap`）**：仅包含 `ui.render` 与 `downloads.status.read`，永不包含任何写入、提交、取消或凭据权限。
2. **呈现与数据分离**：持有 `ui.render` 仅允许渲染状态项，缺失 `downloads.status.read` 无法获取计数；未识别插件或任意写入/取消代办请求均闭环拒绝（`unrecognized_plugin` / `permission_denied` / `write_proxy_denied`）。
3. **零敏感数据出境**：插件投影（`PluginDownloadProjection`）仅含当前主体的 `active_count` / `completed_count` / `failed_count` 与 `service_instance_id`，绝不传递服务凭据、浏览器上下文、任务明细、URL 或文件路径；状态项动作固定白名单为 `open_native_downloads_panel`，并拒绝 `<`/`>`、`javascript:`/`vbscript:`/`data:`、事件属性、控制字符与超长文本。

---

## 2. 计数一致性与生命周期代次栅栏

- **同源一致**：内置下载面板（`BuiltInDownloadPanelView`）与可选状态项（`StatusItemView`）读取同一主体作用域下的活动计数（`queued + running`）。
- **生命周期与防陈旧回调**：安装、热更（增权先滞留 `pending_approval` 待审批）、回滚（拒绝回滚已撤销版本）、撤权、崩溃隔离（`catch_unwind` + 故障清退）与全局禁用均单调递增 `generation`；下载服务重启变更 `service_instance_id`。所有异步回调必须同时匹配 `(plugin_id, generation, service_instance_id)` 且插件处于 `Active`，否则以 `dropped_stale` 丢弃。
- **全插件禁用兜底**：关闭全部插件后，内置下载提交、状态推进与原生面板继续完整运行。

---

## 3. CLI、验真与性能对照

- 契约验真 CLI：`ui-desktop --acs-ape-sample-verify [--work-dir <dir>] [--scenario <all|permissions|consistency|lifecycle|faults>]`
- 开关插件性能对照 CLI：`ui-desktop --acs-ape-sample-bench [--mode <off|on|both>] [--iterations <10..=50000>]`（输出 `plugins_off` 与 `plugins_on` 的 `cold_start_us`、`avg_call_ns`、`p95_call_ns` 及 Linux `VmRSS` `rss_kib`）
- 端到端脚本：`scripts/tests/verify_acs_ape_sample.py`（V-01..V-06）

---

## 4. 平台签收边界

| 平台 | 已验证范围 | 边界说明 |
|------|------------|----------|
| **Spark Linux ARM64** | `cargo test -p os-desktop -- acs` 全量单测；`verify_acs_ape_sample.py`（V-01..V-06）覆盖权限交集、零泄露、热更/回滚/撤权/崩溃/重启零陈旧回调、全禁用下载及开关插件实测冷启动/RSS/调用时延对照。 | 无 Windows/Wayland 浏览器实窗 UI 挂载。 |
| **Windows AMD64 / Aunix 原生桌面** | 权限交集、代次栅栏与状态项校验契约已对齐 `auto-ape` `ui.status/v1`。 | AutoScape 原生状态栏真窗渲染与真实 `.apepkg` 运行时加载保持在目标主机签收边界内。 |
