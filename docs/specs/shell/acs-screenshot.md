# Spec: ACS 截图与区域捕获服务（`acs.screenshot/1`）

状态：已交付（[PLAN-128](../../plans/archive/128-acs-screenshot-service.md) · ACS-13）
适用对象：AutoOS 桌面宿主（`host/desktop/src/acs_screenshot.rs`、`main.rs`）、ACS-12 剪贴板、Notes、Paint 与聊天草稿
设计依据：[ACS 设计 11 §8.2](../../design/11-autoos-capability-system.md#82-截图-screenshot)

## 1. 部署与授权边界

- 随 `os-desktop` 桌面会话提供，不新增常驻后台 daemon，无 APE 插件、管理窗或网络时仍可用。
- 快捷键（`Shortcut`）与应用命令（`AppCommand`）进入同一选择流程，支持 `Region`、`Window`、`SingleDisplay`、`MultiDisplay`。
- 严格区分系统级屏幕捕获（`SystemScreen`）与应用内画布导出（`AppCanvas`）。
- 单次捕获仅授予一次性像素权限（`CaptureGrant { one_shot_pixels_only: true, continuous_recording: false, window_tree_access: false, background_ocr: false, upload_allowed: false }`），绝不隐式提权。

## 2. 多屏混合 DPI、负坐标与拒绝守卫

- 支持不同缩放比显示器（如 100% + 200%）与负逻辑坐标（如左侧副屏 `x < 0`）的跨屏选区投影，输出按交集显示器的最高缩放比合成精确物理像素，保留原始方向与边界。
- 每次捕获核对 `topology_epoch`；显示器拓扑变更时返回 `topology_changed`，绝不按过期坐标静默裁剪。
- 权限拒绝（`capture_denied`）、受保护窗口、跨会话访问或越界选区（`uncapturable`）必须返回明确错误，**绝不自动回退到全屏，绝不落盘任何文件**。

## 3. 预览编辑与不可逆遮盖合成

- 捕获先进入临时预览会话，支持 `Crop`、`Arrow`、`TextBadge`、`Redact` 编辑。
- `Redact` 强制以不透明像素（`alpha = 255`）覆写目标矩形；交付编码（`flatten_to_png`）仅输出 `IHDR` / `IDAT` / `IEND` 三块纯合成 PNG，绝不附带可还原原图的图层、辅助块或撤销栈。

## 4. 四类出口、取消恢复与目标失败重选

| 出口/动作 | 剪贴板影响 | 核心语义 |
|---|---|---|
| `CopyToClipboard` | 写入 ACS-12 | 交付合成 PNG 至 `acs.clipboard/1`，由 Notes / Paint 接管后清空剪贴板不影响已保存附件 |
| `SaveAs` | 不改写 | 直接落盘至用户指定路径（拒绝 `..` 穿越） |
| `SendToNotes` | 不改写 | 直接落盘 Notes 附件并传播本次捕获的 `correlation_id`（衔接 ACS-14） |
| `AddToChatDraft` | 不改写 | 仅写入待用户确认草稿（`sent = false`），绝不自动发送 |
| `Cancel` | 不改写 | 删除截图临时预览文件，并将焦点恢复至 `previous_focused_window` |

- 当目标出口失败（如目标应用退出或磁盘写入失败）时，预览会话保持活跃，用户可重选其他去向，系统绝不自动转发。

## 5. 有界无内容诊断审计（衔接 ACS-14）

所有捕获、编辑、取消与交付分支均写入固定白名单、有界容量（`MAX_SCREENSHOT_AUDIT_EVENTS = 1024`）的 `ScreenshotAuditEvent`，严禁记录笔记标题、完整文件路径、像素内容或测试标记。

## 6. 验证入口与平台边界

- Rust 单元测试：`cargo test -p os-desktop -- acs_screenshot`
- 宿主 CLI：`ui-desktop --acs-screenshot-verify --work-dir <dir>`
- 端到端验收脚本：`python3 scripts/tests/verify_acs_screenshot.py --case all`
- **平台签收边界**：Spark Linux ARM64 已验证混合 DPI/负坐标合成、不可逆遮盖像素解码、ACS-12 联动、取消与失败重选；Windows AMD64 原生桌面快捷键/GDI+DXGI 抓屏与 Aunix Wayland `xdg-desktop-portal` 实机抓屏标注为目标主机待签收。
