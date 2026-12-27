# PLAN-145 独立复审记录（ACS-20B 共享桌面复合表面与跨节点取字）

- **计划编号**：`PLAN-145`（`ACS-20B`；原审稿于 `PLAN-144` 编号完成，合入前因 `origin/main` 核门占号顺延至 `PLAN-145`，代码零逻辑变更并已于基线 `8def036` 重跑全量单测与 E2E）
- **合同**：`acs.text-surface/1`
- **复审轮次**：2 轮（Round-1 `89ff084` → `needs_fix`；Round-2 `d05d322` → **`pass`**）
- **复审方式**：独立只读子代理代码审计 + `verify_acs_text_surface.py` + 19 组 `/tmp` 实机对抗探测

## Round-1 发现与闭环（`89ff084` → `d05d322`）

| 级别 | 编号 | 问题摘要 | 修复验证 |
|---|---|---|---|
| P1 | P1-1 | `copy_selection` 仅校验 `pinned_revs` 成员存在性，未校 `ordered[lo..=hi]` 精确顺序与方向（`CrossBlock`）及 `VisibleAll` 阅读顺序，新插入/取消回收/重排节点可被静默复制 | 记录 `anchor_before_head` 并严格比对 `ordered[lo..=hi]` 及 `VisibleAll` 的有序 `(id, content_rev)` 序列，并在 `update_nodes` 自动清理失效字节偏移；4 类重排/插入探针全部返回 `selection_stale` 且零剪贴板写入 |
| P1 | P1-2 | `validate_state` 漏检 `pickup_mode=false` 下的 `PickupNode`、畸形 `pinned_revs`、越界/非法 UTF-8 偏移与任意伪造审计项 | 补全 `validate_pinned_revs`、端点 `(id, rev)` 与 UTF-8 字符边界校验、`PickupNode` 强依赖 `pickup_mode=true`（同步防御于 `copy_selection`）及全量审计 `caller`/`principal`/`window_id`/`ALLOWED_AUDIT_OUTCOMES` 白名单；11/11 篡改探针全量隔离为 `.corrupt.bak.*` |
| P1 | P1-3 | `UiRole::PasswordField` 配合 `protected: false` 未 fail-closed | `HostSurfaceNode::validate()` 拒绝 `PasswordField && !protected`，`is_protected()` 覆盖全读写路径 |
| P1 | P1-4 | `FocusState::Unfocused` 失焦与单活动窗口所有者不变量未收口 | `yields_display_selection()` 覆盖 `Unfocused`（`unfocused_blur`）；切窗/注册清理全部非目标窗口；`select_*`/`enter_pickup_mode`/`pickup_hit`/`copy_selection` 与 `validate_state` 强制单活动窗口所有者 |
| P1 | P1-5 | 规范与计划在 Spark Linux ARM64 误列依赖 `node` 的 `plan297_web_checked_parity` 已通过 | 如实记录 Spark 通过 `text_surface`（10/10）与 `plan297_cross_block_and_pickup`（5/5），`plan297_web_checked_parity` 归入缺失 Node.js 的未验边界（已在 Windows AMD64 `auto-ui/PLAN-297` 通过） |
| P2 | P2-1 | 规范提及 `matrix-report` CLI 操作未实现 | 实现只读零触盘 `matrix-report` CLI 操作 |
| P2 | P2-2 | `quarantine_corrupt` 跨 CLI 进程复写 `.corrupt.bak.1` | 采用 `now_ms()-pid-TEMP_SEQ` 与非存在校验，连续两次损坏保留 2 份独立备份 |
| P2 | P2-3 | `--auto-exit` 宽松解析且 `--request-json` 未限制文件大小 | 严格校验 `true|false` 并在 `fs::read` 前限制 `<= MAX_STATE_FILE_BYTES` |

## Round-2 结论

- **Verdict**：**`pass`**（`0 P0 / 0 P1 / 0 P2`）
- **验证摘要**：
  - `cargo test -p os-desktop --offline -- acs`：`57 passed; 0 failed`（`acs_text_surface.rs` 0 warning）。
  - `python3 scripts/tests/verify_acs_text_surface.py --binary <ui-desktop> --case all`：`6/6 PASS`（V-01..V-06）。
  - 独立对抗探测 19/19 全过。
