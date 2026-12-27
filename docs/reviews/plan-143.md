# PLAN-143 独立复审记录（ACS-22 独立 AutoLens）

- **计划编号**：`PLAN-143`（`ACS-22`）
- **合同**：`acs.lens-app/1`
- **复审轮次**：2 轮（Round-1 `26854cd` → `needs_fix`；Round-2 `c94a631` → **`pass`**）
- **复审方式**：独立只读子代理代码审计 + `cargo test` + `verify_acs_lens_app.py`/`verify_acs_lens_image.py`/`verify_acs_lens_handoff.py` + `/tmp` 实机对抗探测

## Round-1 发现与闭环（`26854cd` → `c94a631`）

| 级别 | 编号 | 问题摘要 | 修复提交与验证 |
|---|---|---|---|
| P0 | P0-1 | `image_rel_path` 缺乏格式与越界约束，持久化态篡改可致另存越权读盘或关闭清理越界删文件 | `c94a631`：在 `validate_state`、`save_as_workspace` 与 `cleanup_workspace_item` 全量强制 `valid_image_rel_path(rel, mime)`，临时图像删除统一委托 `LensImageService::release_session`（加锁校验 `valid_stored_rel_path`、`validate_path_no_symlinks_to_leaf` 与 `symlink_metadata`），并保护 `ws_dir` 防符号链接穿越；实机探针确认绝对路径与 `../../` 篡改全部 `.corrupt.bak` 隔离且零读取/零删靶文件 |
| P0 | P0-2 | 图像校对与撤销仅更新 `acs_lens_app` 本地状态，未同步到 `LensImageService`，导致 `save_to_notes` 与 `reopen-notes` 落盘内容失步 | `c94a631`：新增 `LensImageService::set_ocr_edit(..., Option<String>)`（兼容原 `edit_ocr_text`），在 `edit_workspace_text` 与 `undo_workspace`（含 `Some(prev)` 与 `None`）前置同步上游并 `?` 透传错误；实机探针验证 `edit1 → edit2 → undo → undo(None) → save-notes → reopen-notes` 返回 `edited_text: None` |
| P0 | P0-3 | `validate_state` 未校验 `window_id` 格式，`select_text` 直接切片 `&window_id[4..16]` 遇短/非 ASCII ID 可触发 panic | `c94a631`：`validate_state` 对 `active_sessions` 与 `closed_window_ids` 强制 `is_valid_window_id`（`win-<32 lowercase hex>`），彻底移除 `&window_id[4..16]` 切片；实机探针验证持久化 `"w1"` 干净隔离无 panic |
| P1 | P1-1 | 同一窗口内连续从不同来源（如 `auto-os-config` → `auto-scape`）执行 `select_text` 复用同一 `surface_id`，触发 `SurfaceSourceMismatch` | `c94a631`：每次 `select_text` 分配独立 128-bit `surface_id = format!("ws-{}", random_hex_128())`；实机探针验证同窗跨 `auto-os-config`、`shell-notifications`、`auto-scape` 连续选字均成功 |
| P1 | P1-2 | 替换当前工作项或关闭会话时未清理上游 `handoff-svc` 未存快照与 `image-svc` 临时图像文件，违背零全局采集历史与退出清理要求 | `c94a631`：新增 `LensHandoffService::release_ephemeral_snapshot` 与 `LensImageService::release_session`（同步放行上游审计白名单），在替换项与 `close_session` 统一调用 `cleanup_workspace_item` 彻底回收上游临时草稿/图像并完整保留已提交 Notes 与 `notes-attachments/`；实机探针验证 `img1`/`img2`、未存草稿与未存 OCR 校对全部清除且已存 Notes 零损、零 `.corrupt.bak` |
| P1 | P1-3 | 图像批注新增与撤销未同步到 `LensImageService`，导致 `save-notes` 与 `reopen-notes` 的 `annotations_count` 不一致 | `c94a631`：新增 `LensImageService::remove_annotation` 并同步 `add_workspace_annotation` 与 `undo_workspace`；实机探针验证 `add1 → add2 → undo → save-notes → reopen-notes` 返回 `annotations_count: 1` |
| P1 | P1-4 | `validate_state` 漏检 `previous_version < installed_version`、`upgrade_history` 动作/版本、`closed_window_ids` 互斥、`default_copy_source == "original"`、`launched_by` 白名单与工作项字段边界 | `c94a631`：补全全部跨字段不变量校验；实机探针验证 7 类独立伪造篡改全部触发 `.corrupt.bak` 隔离 |
| P1 | P1-5 | `reopen-notes` 使用 `Path::exists()` 判子目录，悬空符号链接被静默跳过返回空而非 `PathRejected` | `c94a631`：新增 `subdir_exists_strict` 基于 `validate_path_no_symlinks_to_leaf` 与 `symlink_metadata` 严格拦截；实机探针验证悬空 `handoff-svc`/`image-svc` 符号链接均返回 `PathRejected` |
| P2 | P2-1 | 只读操作（`discover`/`audit-tail`/`reopen-notes`）在空目录写锁文件；失败的 `rollback-app`/`upgrade-app`/`configure-ocr` 创建不存在的 `state_dir` | `c94a631`：新增 `state_file_exists_strict` 使空目录只读零触盘零锁；参数与前置状态不合法时先拒绝再触盘；实机探针验证通过 |
| P2 | P2-2 | `capture_region` / `open_local_image` 在执行可选 OCR 时吞掉非 `OcrUnavailable` 错误 | `c94a631`：仅显式忽略 `LensImageError::OcrUnavailable`，其他上游 OCR 错误透传为 `LensAppError::UpstreamFailed` |
| P2 | P2-3 | `parse_semver` 接受前导零非规范版本号（如 `01.01.00`） | `c94a631`：拒绝多位数前导 `'0'`，实机探针验证 `01.01.00` 被拒且零建目录 |
| P2 | P2-4 | 回归测试缺少上述加固边界向量 | `c94a631`：新增 Rust 单测 `acs_lens_app_review_hardening_undo_sync_multisource_cleanup_and_quarantine` 并扩展 `scripts/tests/verify_acs_lens_app.py` V-02..V-06 |

## Round-2 结论

- **Verdict**：**`pass`**（`0 P0 / 0 P1 / 0 P2`）
- **验证摘要**：
  - `cargo test -p os-desktop --offline -- acs`：`54 passed; 0 failed`（`acs_lens_app.rs` / `acs_lens_image.rs` / `acs_lens_handoff.rs` 0 warning）。
  - `scripts/tests/verify_acs_lens_app.py`、`verify_acs_lens_image.py`、`verify_acs_lens_handoff.py` 均为 `6/6 PASS`。
  - 独立对抗探测 6/6 全过（含路径穿越隔离、OCR 校对/批注撤销同步、同窗多来源选字、替换与关闭上游清理、7 类状态篡改隔离、悬空符号链接与零触盘守卫、上游零 `.corrupt.bak` 完整性核验）。
