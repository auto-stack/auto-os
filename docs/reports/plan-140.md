# PLAN-140 结项报告：ACS-21B 跨应用文字交接（`acs.lens-handoff/1`）

- **状态**：已归档（AutoOS 仓侧完成并验收通过）
- **路线项**：`ACS-21B`（`docs/roadmaps/autoos-capability-system.md#acs-21`）
- **实现提交**：`effbad1`（初版实现）+ `06802f8`（Round-1 独立复审全量修复，Round-2 `pass`）
- **平台边界**：Spark Linux ARM64 已对编译后 `ui-desktop` 多进程实测验收；AutoUI/AutoScape/AutoLens/Notes 实窗前端交互与 Windows/Aunix 原生跨窗签收保持目标主机与产品仓边界。

## 交付清单

1. **宿主交接服务实现**：[host/desktop/src/acs_lens_handoff.rs](../../host/desktop/src/acs_lens_handoff.rs)
   - 支持 `autoui_text`（`auto-os-config`、`018-book-reader`、`shell-notifications`、`015-notes`）与 `autoscape_web`（`auto-scape`）两类真实来源向 `auto-lens` 交付仅限指定选区的 128-bit CSPRNG 一次性令牌（`reads_prior_window_history=false`）。
   - 完整闭环负例：空/纯空白选区、读取上一窗口历史拒绝、TTL 过期与时钟倒退、跨主体、错误接收方、主动撤权、切窗/销毁/修订号刷新失效待消费令牌、跨应用表面劫持拒绝、InPrivate/密码受保护字段/敏感 URL 零签发。
   - 已交付快照（`DeliveredSnapshot`）与原表面解耦并保持字节级不可变，复用 `acs.lens/1` 离线无索引提取（无定位器时诚实传空串，绝不伪造 `autoui://`）。
   - 无附件 Notes 纯文字收存合同（`save_text_only_to_notes`）：`attachments_count == 0`、无定位器诚实返回 `source_locator_available=false` & `source_locator=null`、`(owner_principal, request_id)` 幂等防重与异载荷拒绝，重开精确核对。
2. **CLI 入口**：[host/desktop/src/main.rs](../../host/desktop/src/main.rs) 挂载 `--acs-lens-handoff-op` 与 `--acs-lens-handoff-verify`。
3. **规范与 E2E 验真**：[docs/specs/shell/acs-lens-handoff.md](../specs/shell/acs-lens-handoff.md)、[scripts/tests/verify_acs_lens_handoff.py](../../scripts/tests/verify_acs_lens_handoff.py)（V-01..V-06）、[docs/reviews/plan-140.md](../reviews/plan-140.md)。

## 实测验证结果

| 验证项 | 命令 | 结果 |
|---|---|---|
| Rust ACS 全量单测 | `cargo test -p os-desktop --offline -- acs` | `47 passed; 0 failed`（0 warning） |
| E2E 验真套件 | `python3 scripts/tests/verify_acs_lens_handoff.py --binary <ui-desktop> --case all` | `6/6 PASS`（V-01..V-06，0 overrun） |
| ACS-21A 回归 | `python3 scripts/tests/verify_acs_lens.py --binary <ui-desktop> --case all` | `6/6 PASS` |
| 独立复审 Round-2 | 独立只读子代理审计 + 对抗探测（含 8 进程并发一次性兑现与幂等保存、5 类篡改隔离、FIFO） | **`pass`**（0 P0 / 0 P1 / 0 P2） |
