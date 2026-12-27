# ACS-21C：图像与可选离线 OCR 服务规范（`acs.lens-image/1`）

- 状态：生效（Spark Linux ARM64 宿主侧已验证；真实第三方离线 OCR 模型精度评测、Windows/Aunix 原生抓屏与 AutoScape/AutoNotes 实仓组合 pin 保持目标主机与产品仓边界）
- 合同版本：`acs.lens-image/1`
- 提供方：`os-desktop:acs-lens-image`（`host/desktop/src/acs_lens_image.rs`）
- 依赖：`acs.screenshot/1`（`PLAN-128` / `ACS-13`）、`acs.lens/1`（`PLAN-139` / `ACS-21A`）
- 依据：[Design 14 AutoLens](../../design/14-autolens.md)、[ACS 路线图 ACS-21C](../../roadmaps/autoos-capability-system.md#acs-21)、[DEBTS#acs-lens-notes](../../plans/DEBTS.md#acs-lens-notes)

## 1. 两条图像来源

1. **确认截图授权（`acs_screenshot_grant`）**：
   - 直接调用 `crate::acs_screenshot::ScreenshotService` 完成单次授权（`CaptureGrant::one_shot()`）抓屏、双屏混合 DPI 裁剪（`100%`/`150%` 等）与可选不可逆遮盖（`EditOp::Redact`），输出纯净 `IHDR/IDAT/IEND` 扁平 PNG。
   - 拒绝抓屏（`capture_denied`）或用户取消（`user_confirmed = false`）立即中止：**0 文件落盘、0 授权签发、0 图像会话创建**。
2. **用户显式打开本地图像（`local_file`）**：
   - 经 `read_regular_file_bounded`（防符号链接/`..`/裸 `/`/FIFO/TOCTOU，上限 16 MiB）读入并严格校验文件魔数与头尺寸：仅允许真实 `PNG`（`validate_png_bytes`）与 `WebP`（`RIFF....WEBP` + `VP8`/`VP8L`/`VP8X`）。
   - 拒绝 SVG、HTML 或损坏字节（`unsupported_image_format`），杜绝派生卡片冒充真实像素截图。

## 2. 可选离线 OCR 与原文/校对/批注分离

| 能力状态 | 行为 |
|---|---|
| 缺省无 OCR（`live_ocr = false`） | `run_ocr` 返回结构化 `ocr_unavailable`；绝不把 `acs.lens/1` 摘要冒充 OCR 文本；原图仍可完整查看与收存至 Notes |
| 挂接远端/联网 OCR | 强制拒绝并返回 `remote_upload_forbidden`（写入无内容审计），绝不外传图像 |
| 挂接离线 OCR（`offline_only = true`） | 须显式声明 `model_id`、`languages` 与离线 `accuracy_sample_ref`；输出与图像 `(width, height, dpr_pct)` 对齐的识别框（`x + width <= img_w && y + height <= img_h`）且已遮盖像素区域无识别输出 |

**文本分离与默认复制（Design 14）**：
- `original_ocr_text`：OCR 原始输出，创建后不可被用户编辑覆盖。
- `edited_text`：用户校对修改，独立保存。
- `annotations`：用户标注条目，独立保存。
- `copy_text(mode)`：`default` 永远复制 `original_ocr_text`；仅显式请求 `edited` 时返回校对稿。

## 3. Notes 图像嵌套回执与幂等对账（对齐 `DEBTS#acs-lens-notes`）

- 采用 Notes `4e3d47e` 嵌套回执格式：`receipt.note`（元信息、空/非空批注、`producer = "lens"`、`target_app = "015-notes"`）+ `receipt.attachment`（`staged_then_committed = true`、`mime`、`width`、`height`、`dpr_pct`、`byte_len`、`sha256`、`stored_rel_path`）。
- 支持空批注（`user_note = ""`）。
- 暂存/提交阶段失败或超时自动清理临时文件，不留半成品记录；同 `(owner_principal, request_id)` 重试同载荷返回既有回执（`deduplicated = true`），异载荷返回 `idempotency_payload_mismatch`。
- `reopen_notes` 重读持久化状态并逐一校验磁盘附件真实字节 SHA-256。

## 4. 安全与验收

- 全链路防符号链接/`..`/裸 `/`、FIFO/TOCTOU、`0o700`/`0o600` 权限、内核 `File::try_lock()`、全量双向不变量校验与 PID 标记 `.corrupt.bak` 隔离、无内容审计。
- CLI：`ui-desktop --acs-lens-image-op <op>` 与 `ui-desktop --acs-lens-image-verify --work-dir <dir>`。
- 验真：`scripts/tests/verify_acs_lens_image.py`（V-01..V-06）。
