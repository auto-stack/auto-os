# ACS-22：独立 AutoLens 宿主编排、Launcher 注册与生命周期规范（`acs.lens-app/1`）

- 状态：生效（Spark Linux ARM64 宿主侧已验证；独立 `auto-lens` 产品仓 AutoUI 窗口与 Windows/Aunix 实机窗口签收保持产品仓与目标主机边界）
- 合同版本：`acs.lens-app/1`
- 应用标识：`auto-lens`（Launcher 入口 `autolens`，`requires_autoscape = false`，`global_capture_history = false`）
- 提供方：`os-desktop:acs-lens-app`（`host/desktop/src/acs_lens_app.rs`）
- 组合依赖：`acs.lens/1`（`PLAN-139`）、`acs.lens-handoff/1`（`PLAN-140`）、`acs.lens-image/1`（`PLAN-141`）、`acs.screenshot/1`（`PLAN-128`）、`acs.clipboard/1`（`PLAN-127`）
- 依据：[Design 14 AutoLens](../../design/14-autolens.md)、[ACS 路线图 ACS-22](../../roadmaps/autoos-capability-system.md#acs-22)

## 1. Launcher 独立启动与无浏览器依赖

- `discover`（只读、零触盘）返回 `auto-lens` 的 Launcher 注册清单、当前安装版本（初始 `1.0.0`）、回滚槽位及所组合的 5 项 ACS 合同。
- `launch-session` 接受 `auto-launcher`、`auto-lens`、`desktop-host` 发起，可在 `autoscape_running = false`（AutoScape 已关闭）状态下独立创建会话 `win-<32hex>`。
- 若在 `autoscape_running = false` 下尝试从 `auto-scape` 网页来源取字，返回 `autoscape_not_running`；AutoUI 表面选字、ACS-13 框选截图与本地 PNG/WebP 开图均完全可用。

## 2. 三大入口与工作区操作

| 操作 | 底层组合能力 | 核心不变量 |
|---|---|---|
| `select-text` | `ACS-21B` + `ACS-21A` | 仅接收指定选区一次性快照，不读上一窗口历史；离线零索引预览 |
| `capture-region` | `ACS-21C` → `ACS-13` | 混合 DPI、不可逆遮盖、拒权/取消 0 文件；可选离线 OCR |
| `open-image` | `ACS-21C` | 仅接受严格校验的 PNG/WebP；拒 SVG/FIFO/符号链接 |
| `edit-text` / `add-annotation` / `undo` | 会话内存编辑栈（`MAX_UNDO_STEPS = 64`） | 校对/标注绝不覆盖 `original_text`/`original_ocr_text`；`undo` 可逐级回退 |
| `copy` | `ACS-12`（`ClipboardService`） | `default` 永远复制原文/原始 OCR；`edited` 显式复制校对稿 |
| `save-as` | 原子 `0o600` 文件写入 | 取消（`confirmed = false`）写 0 文件；路径防符号链接/`..`/裸 `/` |
| `save-notes` / `reopen-notes` | `ACS-21B`（文字） / `ACS-21C`（图像） | 同 `(owner_principal, request_id)` 幂等零重复；重开核对正文、来源与磁盘附件 SHA-256 |

## 3. 退出清理与零全局历史

- `close-session` 立即从活跃表移除 `window_id`，清理 `<state_dir>/workspaces/<window_id>/` 及未收存至 Notes 的临时图像文件；**首版不维护全局采集历史**。
- 已提交至 Notes 的文字与图像记录及磁盘附件不受关闭窗口影响，`reopen-notes` 仍可完整核对。
- 关闭后的 `window_id` 再次访问一律返回 `session_closed`。

## 4. 升级与回滚

- `upgrade-app` 仅允许 `auto-launcher` / `desktop-host` 调用；严格校验 SemVer 递增与 `manifest_schema_version == 1`，不兼容或模拟失败时原子中止不改写状态。
- `rollback-app` 将 `installed_version` 原子回退至 `previous_version`，保留全部已提交 Notes 记录与用户偏好，回滚后独立启动、采集与 Notes 重开均保持正常。

## 5. 安全与验收

- 全链路防符号链接/`..`/裸 `/`、FIFO/TOCTOU、`0o700`/`0o600` 权限、内核 `File::try_lock()`、持久化全量不变量校验与 PID 标记 `.corrupt.bak` 隔离、无内容审计。
- CLI：`ui-desktop --acs-lens-app-op <op>` 与 `ui-desktop --acs-lens-app-verify --work-dir <dir>`。
- 验真：`scripts/tests/verify_acs_lens_app.py`（V-01..V-06）。
