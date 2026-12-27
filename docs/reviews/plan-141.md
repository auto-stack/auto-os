# PLAN-141 独立复审记录（ACS-21C 图像与识别）

- **计划编号**：`PLAN-141`（`ACS-21C`）
- **合同**：`acs.lens-image/1`
- **复审轮次**：2 轮（Round-1 `6c92db7` → `needs_fix`；Round-2 `47cd97c` → **`pass`**）
- **复审方式**：独立只读子代理代码审计 + `cargo test` + `verify_acs_lens_image.py` + `/tmp` 实机对抗探测

## Round-1 发现与闭环（`6c92db7` → `47cd97c`）

| 级别 | 编号 | 问题摘要 | 修复提交与验证 |
|---|---|---|---|
| P0 | P0-1 | `capture_from_screenshot` 未约束 `region.x`/`y` 且以 `min(0)` 锚定合成屏，超大坐标触发 `capacity overflow` panic | `47cd97c`：`validate_capture_inputs` 前置限制 `±65536`（含 `i32::MIN` 安全处理），合成屏紧贴 `req.region` 并用 `checked_mul` 计算缓冲 |
| P1 | P1-1 | `validate_webp_bytes` 漏检 `chunk_size`、`VP8X` 尾随子块帧界与 `VP8 ` 关键帧位，且误拒合法 `<30` 字节 `VP8L` | `47cd97c`：重写 `validate_webp_bytes` 支持 25+ 字节、全量 `VP8X` 子块遍历、合法 26 字节 `VP8L` 与 `VP8 ` 关键帧位校验 |
| P1 | P1-2 | `validate_state` 漏检 OCR 状态/字段互洽、红框重叠、来源一致性、标注与 Notes 文本/尺寸不变量 | `47cd97c`：补全全部跨字段不变量校验，7 类单向量篡改全部独立触发 `.corrupt.bak` 隔离 |
| P1 | P1-3 | `save_image_to_notes` 幂等重放未比对变更后的 `edited_text`/`annotations_count`；写盘后落库失败残留孤儿文件 | `47cd97c`：比对全量有效载荷（含 `original_ocr_text`/`edited_text`/`annotations_count`/`attachment.sha256`）并在落库失败时清理已写入文件 |
| P1 | P1-4 | CLI 只读/无效参数操作与空目录拒权仍创建目录或锁/状态文件 | `47cd97c`：全量前置参数与常规文件校验、`reopen-notes`/`audit-tail` 与缺失会话不触盘、空目录拒权零文件零锁 |
| P2 | P2-1 | `capture_from_screenshot` 仅构单屏、未断言 `preview.grant == one_shot()`、遮盖仅检 1 像素 | `47cd97c`：跨 `x=0` 构造双屏混合 DPI（左 `100%` + 右 `dpr_pct`），显式断言 `one_shot` 并逐像素校验整个遮盖矩形 |
| P2 | P2-2 | `copy_text` 与 `edit_ocr_text`/`add_annotation` 跨主体拒绝缺审计；`run_ocr` 循环内重复解码 PNG | `47cd97c`：补齐全部审计事件并在循环前单次解码 PNG 全框像素核验 |
| P2 | P2-3 | 回归测试缺少上述边界向量 | `47cd97c`：补齐 Rust 单测与 `verify_acs_lens_image.py` 全部回归用例 |

## Round-2 结论

- **Verdict**：**`pass`**（`0 P0 / 0 P1 / 0 P2`）
- **验证摘要**：
  - `cargo test -p os-desktop --offline -- acs`：`51 passed; 0 failed`（`acs_lens_image.rs` 0 warning）。
  - `python3 scripts/tests/verify_acs_lens_image.py --binary <ui-desktop> --case all`：`6/6 PASS`（V-01..V-06）。
  - 独立对抗探测 6/6 全过（超大坐标/`i32::MIN` 拒绝、WebP 帧界/26 字节 `VP8L`/关键帧、编辑/标注后幂等冲突、7 类状态篡改隔离、9 类零落盘零建目录、审计全量落盘）。
