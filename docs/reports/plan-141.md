# PLAN-141 结项报告：ACS-21C 图像与识别（`acs.lens-image/1`）

- **状态**：已归档（AutoOS 仓侧完成并验收通过）
- **路线项**：`ACS-21C`（`docs/roadmaps/autoos-capability-system.md#acs-21`）
- **实现提交**：`6c92db7`（初版实现）+ `47cd97c`（Round-1 独立复审全量加固，Round-2 `pass`）
- **平台边界**：Spark Linux ARM64 已对编译后 `ui-desktop` 多进程与全量 ACS 回归实测验收；真实第三方离线 OCR 模型精度评测、Windows/Aunix 原生抓屏与 AutoScape/AutoNotes 实仓组合 pin 保持目标主机与产品仓边界（见 `DEBTS.md#acs-lens-notes`）。

## 交付清单

1. **宿主图像与可选离线 OCR 服务**：[host/desktop/src/acs_lens_image.rs](../../host/desktop/src/acs_lens_image.rs)
   - 直接复用 `ACS-13`（`crate::acs_screenshot::ScreenshotService`）一次性授权（显式断言 `preview.grant == CaptureGrant::one_shot()`）、跨 `x=0` 双屏混合 DPI（`100%` + `dpr_pct`）合成与不可逆遮盖（逐像素核验 `[0,0,0,255]`）；拒权/取消零文件、零锁、零签发。
   - 用户本地打开 `PNG`（`ACS-12` `validate_png_bytes`）与 `WebP`（严格 RIFF/VP8X 子块遍历/26 字节 `VP8L`/`VP8 ` 关键帧校头），严拒 SVG 冒充真实像素图像与 FIFO/符号链接输入。
   - 可选离线 OCR：缺省 `live_ocr=false` 返回 `ocr_unavailable` 且绝不拿摘要充数，原图仍可完整查看与收存；挂接时强制 `offline_only=true` 且拒绝远端端点（`remote_upload_forbidden`），输出框与图像尺寸及遮盖区严格对齐；`original_ocr_text`、`edited_text`、`annotations` 三者分离，默认复制永远返回 `original_ocr_text`。
   - Notes 嵌套回执与分步附件提交对账（对齐 `DEBTS.md#acs-lens-notes` / Notes `4e3d47e`）：`receipt.note` + `receipt.attachment`、支持空批注、暂存超时自动清理零半成品、全量有效载荷 `(owner_principal, request_id)` 幂等防重与异载荷拒绝、重开核验磁盘附件真实 SHA-256。
2. **CLI 入口**：[host/desktop/src/main.rs](../../host/desktop/src/main.rs) 挂载 `--acs-lens-image-op` 与 `--acs-lens-image-verify`。
3. **规范、验真与债务注记**：[docs/specs/shell/acs-lens-image.md](../specs/shell/acs-lens-image.md)、[scripts/tests/verify_acs_lens_image.py](../../scripts/tests/verify_acs_lens_image.py)（V-01..V-06）、[docs/reviews/plan-141.md](../reviews/plan-141.md)、[docs/plans/DEBTS.md](../plans/DEBTS.md#acs-lens-notes)。

## 实测验证结果

| 验证项 | 命令 | 结果 |
|---|---|---|
| Rust ACS 全量单测 | `cargo test -p os-desktop --offline -- acs` | `51 passed; 0 failed`（0 warning） |
| ACS-21C E2E 验真 | `python3 scripts/tests/verify_acs_lens_image.py --binary <ui-desktop> --case all` | `6/6 PASS`（V-01..V-06，0 overrun） |
| 独立复审 Round-2 | 独立只读子代理审计 + 6 组对抗探测（含 7 类篡改隔离与 9 类零触盘） | **`pass`**（0 P0 / 0 P1 / 0 P2） |
| 全量 ACS 回归 | 16 套 `scripts/tests/verify_acs_*.py`（含 `discovery`/`release`/`screenshot`/`clipboard`/`syslog`/`brick_migration` 及 `lens`/`lens_handoff`/`lens_image`） | **16/16 套件全过（97/97 用例 PASS，0 overrun）** |
