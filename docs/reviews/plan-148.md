# PLAN-148 独立审查记录（ACS-05 · `acs.lookup/1`）

- **审查对象**：`auto-os` `PLAN-148`（`host/desktop/src/acs_lookup.rs`、`host/desktop/src/main.rs`、`docs/specs/shell/acs-lookup.md`、`scripts/tests/verify_acs_lookup.py`）
- **审查方式**：独立子代理源码审计 + 编译后 `ui-desktop` 隔离临时目录实测对抗探针

## Round 1（`9ffe33d`）

- **结论**：`needs_fix`（4 P0 / 6 P1 / 3 P2）
- **主要问题**：
  - **P0-1**：已完成查询重复 `complete_lookup` 未检查 `pending.is_none()`，误清空活动面板 `displayed_item_ids`。
  - **P0-2**：直接 `lookup` 未检查 `is_ime_composing` / `raw_keystroke_stream`。
  - **P0-3**：`begin_lookup`/`complete_lookup` 忽略 `allow_remote`；`register_source` 未拦截非空 `endpoint_url`（如 `grpc://`、`//`）与 `license_attribution` 远端 URL 及路径穿越 `resource_id`。
  - **P0-4**：`status`/`get_audit` 缺少管理员鉴权导致非管理主体读到全局元信息。
  - **P1-1..P1-6**：`reveal` 忽略来源健康与 `resource_version` 升级；`validate_state` 漏检 `entries` 及子字段；`seed_entries` 非事务部分落盘；未知 `op` 写入审计导致无内容审计泄露；多来源 JSON 数组未拒及在途 `peer_verified=false` 未关面板；`register_source` 误覆写 `autojade` 类型。
  - **P2-1..P2-3**：`dismiss_panel` 清理残留项、`set_policy` 数组类型严检、`0o600` 创建时权限与按主体限额 `issued_refs`、补齐 V-01..V-06 验真覆盖。

## Round 2（`b9ff4a7`）

- **结论**：**`pass`**（**0 P0 / 0 P1 / 0 P2**）
- **复测结果**：全部 13 项缺陷均通过实测对抗探针验证闭环；`verify_acs_lookup.py --case all` 6/6 PASS（0.10s–0.18s）；按主体 `MAX_REFS_PER_PRINCIPAL=128` 实测 140 次泛洪不驱逐另一主体活跃引用；`acs-lookup-state.json` 与 `.acs-lookup.lock` 均验证为 `0o600`。
