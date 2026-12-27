# ACS-21B：跨应用文字交接与无附件 Notes 收存规范（`acs.lens-handoff/1`）

- 状态：生效（Spark Linux ARM64 宿主侧已验证；AutoUI/AutoScape/AutoLens/Notes 实窗前端与 Windows/Aunix 原生跨窗签收保持目标主机与产品仓边界）
- 合同版本：`acs.lens-handoff/1`
- 提供方：`os-desktop:acs-lens-handoff`（`host/desktop/src/acs_lens_handoff.rs`）
- 依赖：`acs.lens/1`（`PLAN-139` / `ACS-21A`）
- 依据：[Design 14 AutoLens](../../design/14-autolens.md)、[ACS 路线图 ACS-21B](../../roadmaps/autoos-capability-system.md#acs-21)

## 1. 来源类与最小授权

| 来源类（`source_kind`） | 允许来源应用（`source_app`） | 接收方（`receiver_app`） | Notes 落点 |
|---|---|---|---|
| `autoui_text` | `auto-os-config`、`018-book-reader`、`shell-notifications`、`015-notes` | `auto-lens` | `015-notes` |
| `autoscape_web` | `auto-scape` | `auto-lens` | `015-notes` |

- 每次交接仅交付用户指定的当前选区文本（`reads_prior_window_history = false`）；请求读取上一窗口历史立即返回 `history_access_forbidden`。
- 令牌为宿主生成的 128-bit CSPRNG 一次性句柄（`hoff-<32hex>`），严格绑定 `owner_principal`、`source_app`、`surface_id`、`surface_revision`、`receiver_app` 与有界 TTL（`1..=300_000 ms`）。

## 2. 交接生命周期与负例矩阵

| 场景 | 错误码 | 保证 |
|---|---|---|
| 空选区 / 纯空白选区 | `empty_selection` | 不签发令牌 |
| 请求上一窗口历史 | `history_access_forbidden` | 不签发令牌 |
| 无痕会话（`in_private`）/ 受保护密码字段（`protected_field`）/ 敏感 URL | `privacy_refused` | 不签发令牌、零持久化 |
| 未授权来源 / 来源不匹配 | `unauthorized_source` | fail-closed |
| 非 `auto-lens` 接收方 | `wrong_receiver` | 不消费令牌 |
| 跨主体消费或读写 | `cross_principal_denied` | 不消费令牌、零泄露 |
| 重复消费一次性令牌 | `already_redeemed` | 严格单次交付 |
| TTL 超时 | `handoff_expired` | 状态置 `expired`，不交付 |
| 时钟倒退（`now_ms < created_at_ms`） | `clock_regressed` | 不交付 |
| 主动撤权 | `handoff_revoked` | 撤权后不可消费 |
| 切窗 / 来源销毁 / 来源修订号变化 | `source_invalidated` | 未交付令牌立即失效；**已交付快照保持完全不可变** |

## 3. 已交付快照不可变性

- `redeem_handoff` 成功后生成只读 `DeliveredSnapshot`（`snap-<32hex>`），保存原始选区文本、`selection_sha256` 及复用 `acs.lens/1` 离线提取的 `structured_preview`（`live_ocr = false`、`index_written = false`）。
- 后续原窗口发生切窗、修订刷新或销毁，绝不影响已交付快照的文本与哈希。

## 4. 无附件 Notes 纯文字收存合同（`save_text_only_to_notes`）

- 仅 `auto-lens` 可按同主体 `snapshot_id` 发起收存至 `015-notes`（`producer = "lens"`）。
- **零附件**：`attachments_count == 0`、`attachments == []`。
- **诚实来源定位**：若来源无稳定定位器，`source_locator_available == false` 且 `source_locator == null`，绝不伪造可回跳 URL。
- **幂等防重**：按 `(owner_principal, request_id)` 去重：同载荷重试返回已有记录（`deduplicated = true`）；同 `request_id` 改载荷拒绝并返回 `idempotency_payload_mismatch`。
- `reopen_notes`（受同主体与调用方白名单保护）重读持久化存储核对正文、来源元数据、0 附件与 0 重复记录。

## 5. 安全与验收

- 全链路防符号链接/`..`/裸 `/`、TOCTOU `(dev, ino)` 与 FIFO 拒绝、`0o700`/`0o600` 权限、内核 `File::try_lock()`、持久化全量双向不变量校验与 `.corrupt.bak` 隔离、无内容审计（非法 caller 脱敏为 `<invalid_caller>`）。
- CLI：`ui-desktop --acs-lens-handoff-op <op>` 与 `ui-desktop --acs-lens-handoff-verify --work-dir <dir>`。
- 验真：`scripts/tests/verify_acs_lens_handoff.py`（V-01..V-06）。
