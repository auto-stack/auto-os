# PLAN-143 结项报告：ACS-22 独立 AutoLens（`acs.lens-app/1`）

- **状态**：已归档（AutoOS 仓侧完成并验收通过）
- **路线项**：`ACS-22`（`docs/roadmaps/autoos-capability-system.md#acs-22`）
- **实现提交**：`26854cd`（初版实现）+ `c94a631`（Round-1 独立复审全量加固，Round-2 `pass`）
- **平台边界**：Spark Linux ARM64 已对编译后 `ui-desktop` 多进程与全量 17 套 ACS E2E 回归实测验收；独立 `auto-lens` 产品仓 GUI 窗口渲染、真实第三方离线 OCR 模型精度样与 Windows/Aunix 实机窗口交互保持产品仓与目标主机签收边界。

## 交付清单

1. **独立 AutoLens 宿主编排服务**：[host/desktop/src/acs_lens_app.rs](../../host/desktop/src/acs_lens_app.rs)
   - **Launcher 注册与独立启动**：提供 `acs.lens-app/1` 描述与 Launcher 登记契约（`app_id = "auto-lens"`、`requires_autoscape = false`、`global_capture_history = false`），在 `autoscape_running = false`（AutoScape 完全关闭）下独立启动工作区会话。
   - **三大入口完整复用下游能力**：
     - `select_text`：真实复用 `ACS-21B`（`LensHandoffService`）与 `ACS-21A`（`extract_lens_context_pure`），每笔交接独立 128-bit `surface_id`，支持同窗跨 `auto-os-config`/`shell-notifications`/`auto-scape` 连续选字；
     - `capture_region`：真实复用 `ACS-21C`（`LensImageService` → `ACS-13` `ScreenshotService`），支持双屏混合 DPI 裁剪、不可逆遮盖与可选离线 OCR（非 `OcrUnavailable` 错误严格透传）；
     - `open_local_image`：真实复用 `ACS-21C` 校验并打开本地 `PNG`/`WebP` 原图。
   - **预览、校对、标注、撤销、复制、另存与 Notes 收存**：
     - 原文/原始 OCR、结构摘要、用户校对稿与批注严格分离；图像校对与批注增删及撤销（`undo_workspace`，含撤销回 `None`）均与 `LensImageService` 原子同步，绝不改写原文或已提交 Notes；
     - 复制真实复用 `ACS-12`（`ClipboardService`），默认永远复制原文；
     - 另存强制校核 `valid_image_rel_path` 与非符号链接目标并原子落盘 `0o600`（取消零文件）；
     - Notes 收存分别委托 `ACS-21B`（纯文字 0 附件）与 `ACS-21C`（嵌套回执与磁盘附件 SHA-256），同 `request_id` 重试幂等零重复，重开核对完整。
   - **退出清理与升级回滚生命周期**：
     - 替换当前工作项与关闭会话统一回收临时图像与上游 `handoff-svc`/`image-svc` 未保存草稿（零全局采集历史），同时完整保留已提交 Notes 与 `notes-attachments/`；
     - 严格 SemVer（拒绝前导零）支持升级（`1.0.0 -> 1.1.0`）、不兼容清单/失败升级闭环拒绝与无损回滚（`1.1.0 -> 1.0.0`），全链路只读/失败零触盘零锁与全字段不变量 `.corrupt.bak` 隔离。
2. **上游清理与同步接口（向后兼容扩展）**：
   - [host/desktop/src/acs_lens_image.rs](../../host/desktop/src/acs_lens_image.rs)：新增 `set_ocr_edit(..., Option<String>)`、`remove_annotation`、`release_session` 与对应审计动作白名单；
   - [host/desktop/src/acs_lens_handoff.rs](../../host/desktop/src/acs_lens_handoff.rs)：新增 `release_ephemeral_snapshot` 与对应审计动作白名单。
3. **CLI 入口、规范与验真脚本**：
   - [host/desktop/src/main.rs](../../host/desktop/src/main.rs) 挂载 `--acs-lens-app-op` 与 `--acs-lens-app-verify`；
   - [docs/specs/shell/acs-lens-app.md](../specs/shell/acs-lens-app.md)、[scripts/tests/verify_acs_lens_app.py](../../scripts/tests/verify_acs_lens_app.py)（V-01..V-06）、[docs/reviews/plan-143.md](../reviews/plan-143.md)。

## 实测验证结果

| 验证项 | 命令 | 结果 |
|---|---|---|
| Rust ACS 全量单测 | `cargo test -p os-desktop --offline -- acs` | `54 passed; 0 failed`（`acs_lens*.rs` 0 warning） |
| ACS-22 E2E 验真 | `python3 scripts/tests/verify_acs_lens_app.py --binary <ui-desktop> --case all` | `6/6 PASS`（V-01..V-06，0 overrun） |
| 独立复审 Round-2 | 独立只读子代理审计 + 6 组对抗探测（路径穿越、撤销同步、上游清理、7 类篡改隔离、零触盘） | **`pass`**（0 P0 / 0 P1 / 0 P2） |
| 全量 `ui-desktop` ACS 回归 | 全部 17 套 `ui-desktop` `scripts/tests/verify_acs_*.py`（`ape_sample`/`brick_migration`/`clipboard`/`discovery_multidep`/`discovery`/`fileshare`/`lens_app`/`lens_handoff`/`lens_image`/`lens`/`media_print`/`release`/`screenshot`/`search_ai`/`settings`/`stickers`/`syslog`；注：`verify_acs_downloads.py` 依赖独立 `auto-get` 的 `downloads-service` 二进制未在此列） | **17/17 套件全过（103/103 用例 PASS，0 overrun）** |
