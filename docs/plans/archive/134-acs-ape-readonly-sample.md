---
plan_id: PLAN-134
status: archived                # drafting → executing → execution_done → reviewed → archived
feature_name: acs-ape-readonly-sample
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-ape-readonly-sample]
touched_goals: [ACS-08]

affects:
  - host/desktop/src/acs_ape_sample.rs
  - host/desktop/src/main.rs
  - docs/specs/shell/acs-ape-readonly-sample.md
  - scripts/tests/verify_acs_ape_sample.py
  - docs/reviews/plan-134.md
  - docs/reports/plan-134.md
  - docs/roadmaps/autoos-capability-system.md
current_step: 5
total_steps: 5
---

# [PLAN-134] ACS-08 APE 只读下载状态项样板（acs-ape-readonly-sample）

## 变更摘要

落实 [ACS 路线 §4 ACS-08](../../roadmaps/autoos-capability-system.md#acs-07) 与 [Design 11 §5](../../design/11-autoos-capability-system.md#L106-L121) 对首个动态 APE 只读样板的要求（依赖 ACS-01 下载托管契约与最小授权边界）：

1. **五重交集最小授权与零敏感泄露（`host/desktop/src/acs_ape_sample.rs`，`acs.ape-readonly/1`）**：
   - 有效权限严格按 `host_cap ∩ plugin_requested ∩ user_granted ∩ service_policy_cap ∩ resource_scope` 求交；
   - `ui.render` 仅允许呈现受检 `ui.status/v1` 状态项，不隐式授予下载数据读权限；`downloads.status.read` 仅提供当前主体的脱敏聚合计数（`active_count` / `completed_count` / `failed_count`）与打开原生面板的声明式动作（`open_native_downloads_panel`）；
   - 未授权/未识别插件拿不到任何数据（`permission_denied` / `unrecognized_plugin`），任何写入/提交/取消代办请求一律拒绝（`write_proxy_denied`）；凭据、浏览器上下文、任务明细、URL 与文件路径永不进入插件输入或状态项。
2. **内置面板与可选状态项计数一致**：
   - AutoScape 内置下载面板（`BuiltInDownloadPanelView`）与可选 APE 下载状态项（`PluginDownloadProjection` / `StatusItemView`）读取同一当前主体作用域与 `service_instance_id` 下的任务集合，活动任务计数（`queued + running`）实时一致；状态项输出经受检清洗（拒 `<`/`>`、`javascript:`/`vbscript:`/`data:`、事件属性、控制字符与超长标签）。
3. **热更、回滚、撤权、崩溃与重启零陈旧回调**：
   - 每次安装、热更、回滚、撤权、故障隔离与全局禁用均单调递增 `generation`；更新新增未授权限时先滞留 `pending_approval`（旧版继续服务，拒绝静默提权），撤销版本禁止回滚恢复；
   - 所有异步回调绑定 `(plugin_id, generation, service_instance_id)` 栅栏；热更、回滚、撤权、插件 panic 崩溃（`catch_unwind` 隔离，清退坏视图）或下载服务重启换代后抵达的旧回调一律丢弃（`dropped_stale`），绝不污染当前状态项或阻塞原生下载；
   - 禁用全部插件后，内置下载提交、状态流转与原生面板照常运行。
4. **开关插件冷启动、内存与调用时延实测对照**：
   - 在 `host/desktop/src/main.rs` 接入 `--acs-ape-sample-verify [--work-dir <dir>] [--scenario <all|permissions|consistency|lifecycle|faults>]` 与 `--acs-ape-sample-bench [--mode <off|on|both>] [--iterations <10..=50000>]`；
   - `scripts/tests/verify_acs_ape_sample.py`（V-01..V-06）运行编译后 `ui-desktop` 实测上述全部正向与负向契约，并对比 `plugins_disabled` 与 `plugins_enabled` 的冷启动微秒耗时、Linux `/proc/self/status` `VmRSS`（KiB）及平均/P95 调用时延。

## 执行任务

- [x] **T-01**: 实现 `host/desktop/src/acs_ape_sample.rs`（`acs.ape-readonly/1` 五重交集权限、内置面板/状态项同源投影、热更/增权审批/回滚/撤权/崩溃隔离、代次与服务实例异步回调栅栏、基准测量与 CLI）。
- [x] **T-02**: 在 `host/desktop/src/main.rs` 接入 `pub mod acs_ape_sample;` 与 `--acs-ape-sample-verify` / `--acs-ape-sample-bench`。
- [x] **T-03**: 落盘规范 `docs/specs/shell/acs-ape-readonly-sample.md` 与端到端验真脚本 `scripts/tests/verify_acs_ape_sample.py`（V-01..V-06）。
- [x] **T-04**: 构建 `os-desktop` 并运行全量 Rust `acs` 单测、`verify_acs_ape_sample.py` 及全部既有 ACS 回归门禁。
- [x] **T-05**: 独立只读 Review（Round-2 `pass`）、修复全部发现、合并归档、更新 `docs/roadmaps/autoos-capability-system.md`、推送并清理工作树与临时产物。
