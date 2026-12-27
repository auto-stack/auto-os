# PLAN-140 独立复审记录（ACS-21B 跨应用文字交接）

- **计划编号**：`PLAN-140`（`ACS-21B`）
- **合同**：`acs.lens-handoff/1`
- **复审轮次**：2 轮（Round-1 `effbad1` → `needs_fix`；Round-2 `06802f8` → **`pass`**）
- **复审方式**：独立只读子代理代码审计 + `cargo test` + `verify_acs_lens_handoff.py` + `/tmp` 实机并发与对抗探测

## Round-1 发现与闭环（`effbad1` → `06802f8`）

| 级别 | 编号 | 问题摘要 | 修复提交与验证 |
|---|---|---|---|
| P0 | P0-1 | 对当前聚焦表面再次 `register_surface(focused=false)` 未清理 `active_window_by_principal` 导致下次加载自毁隔离 | `06802f8`：移除活跃焦点指针并失效待消费交接（`window_switched`），已存 Notes 完好无损 |
| P0 | P0-2 | `SwitchWindow` 指定 `next_active_surface_id == surface_id` 写回陈旧克隆触发状态自毁 | `06802f8`：前置拒绝自切换并先落盘原表面再更新目标表面 |
| P1 | P1-1 | 非聚焦表面发起 `SwitchWindow` 切换至第三表面时未取消原聚焦表面焦点，致其待消费交接仍可兑现 | `06802f8`：切换焦点同时失活旧活跃表面并失效其待消费交接；`redeem_handoff` 与 `validate_state` 均强制双向焦点双射 |
| P1 | P1-2 | 同主体跨应用 `register_surface` 覆盖既有 `surface_id` 且同应用重注册重置 `revision=1` | `06802f8`：跨应用覆盖返回 `unauthorized_source`（入审计）；同应用重注册递增 `revision` 并失效待消费交接；兑现校验主体/应用/类型 |
| P1 | P1-3 | 无定位器时向 `extract_lens_context_pure` 传入伪造 `autoui://...` URI，导致 `surface_id` 含敏感词时误标 `sensitive_url` | `06802f8`：无定位器时诚实传空串 `""`，零伪造 URI 且零误报 |
| P2 | P2-1 | `validate_state` 漏检 `audit[].outcome`、敏感/空白定位器、TTL 上界、双向引用与尺寸上限 | `06802f8`：补齐全部字段白名单与双向校验，5 类篡改向量全部隔离至带 PID 的 `.corrupt.bak` |
| P2 | P2-2 | CLI 鉴权前建目录、`--next-active-surface` 未限 `switch_window`、异主体目标返回码与 `.corrupt.bak` 缺 PID | `06802f8`：前置校验参数/白名单（拒绝调用 0 建目录）、限制 `--next-active-surface` 仅用于 `switch_window`、异主体返回 `cross_principal_denied`、备份含 PID 并扩充 E2E/单测 |

## Round-2 结论

- **Verdict**：**`pass`**（`0 P0 / 0 P1 / 0 P2`）
- **验证摘要**：
  - `cargo test -p os-desktop --offline -- acs`：`47 passed; 0 failed`（`acs_lens_handoff.rs` 0 warning）。
  - `python3 scripts/tests/verify_acs_lens_handoff.py --binary <ui-desktop> --case all`：`6/6 PASS`（V-01..V-06）。
  - 独立对抗探测全过（含 P0-1/P0-2/P1-1/P1-2/P1-3/P2-1 五类篡改/P2-2 零建目录/FIFO/8 进程并发一次性兑现与幂等保存）。
