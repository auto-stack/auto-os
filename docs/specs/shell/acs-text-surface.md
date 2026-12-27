# AutoOS 共享桌面复合表面与跨节点取字契约（`acs.text-surface/1`）

- **状态**：active（as-built @ PLAN-145 / ACS-20B）
- **接口**：`acs.text-surface/1`（`schema_version: 1`）
- **实现**：`host/desktop/src/acs_text_surface.rs`（直接复用 `auto_ui_runtime::ui::iced::text_surface` 与 `crate::acs_clipboard::ClipboardService`）、`host/desktop/src/main.rs`（`--acs-text-surface-op` / `--acs-text-surface-verify`）
- **上游框架规范**：[auto-ui/docs/specs/ui/text-selection.md](../../../../auto-ui/docs/specs/ui/text-selection.md) §1–§5（`PLAN-293` + `PLAN-297`）
- **验真脚本**：`scripts/tests/verify_acs_text_surface.py`（V-01..V-06）

## 1. 复合表面范围与阅读顺序规则

1. **复用纯表面引擎**：共享桌面宿主将窗口内各语义表面（普通文本、富文本、表格单元格/表头、按钮/菜单/排序表头/窗口标题/弹窗/临时提示/通知、Canvas/图表文字）映射为 `auto_ui_runtime::ui::iced::text_surface::TextSurfaceNode`，统一调用 `filter_accessible_surfaces`、`extract_cross_block_text`、`extract_visible_all_text` 与 `hit_surface_at`。
2. **模态、裁剪、去重与虚拟化剔除**：
   - 仅保留当前 `active_modal_layer`（严格隔离模态外背景）；
   - 剔除隐藏、空文本、非有限几何、被 `clip`/`viewport` 裁剪、以及标记为 `recycled_virtual = true`（已回收/未加载的虚拟化行）的条目；
   - 按 `y_tolerance = 6.0px` 行带分桶排阅读顺序，同行不同列 `TableCell` 以 `\t` 分隔，跨行或非表格块以 `\n` 分隔；重叠率 ≥ 80% 同文本表面去重。
3. **全选区修订号校验**：跨块选区不仅校验起止端点 `content_rev`，还校验选区范围内所有中间节点 `lo..=hi` 的 `content_rev` 与 UTF-8 字符边界；任一节点内容更新或失效即清空选区并返回 `SelectionStale`（零剪贴板写入）。

## 2. 交互控件零误触取字模式

1. 进入取字模式（`enter_pickup_mode`）前校验焦点：若当前窗口聚焦于 `EditableInput`、`Terminal` 或 `ImeComposing`，返回 `FocusYielded`，不抢占输入/IME/终端快捷键。
2. 取字模式激活期间，所有底层鼠标/触控点击（`dispatch_pointer_during_pickup`）均被拦截（`intercepted = true`、`underlying_activated = false`），按钮、菜单、排序表头、弹窗、通知、Canvas/图表控件零误触。
3. `pickup_hit(x, y)` 调用 `hit_surface_at(..., include_interactive = true)` 选取交互标签与自绘文字，但仍无条件排除 `protected = true` 与模态外背景。
4. 复制完成后按 `auto_exit_on_copy`（默认 `true`）自动退出取字模式，或由 `Escape`、失焦、窗口切换显式退出并恢复底层交互。

## 3. 专用引擎、焦点、IME 与受限内容边界

1. **受限字段绝对禁止**：`protected = true`（密码框、脱敏凭据字段）在任何模式（含显式 `selectable = true` 或取字模式）下均不可达、不可选中、不可复制。
2. **焦点与 IME 隔离**：聚焦 `EditableInput`、`Terminal` 或处于 `ImeComposing` 组合态时，立即清空共享桌面显示文字选区并退出取字模式；跨块/取字操作返回 `FocusYielded`，保留 `Ctrl+Shift+C` 等终端/编辑器原生命令。
3. **Reader / AutoDown 边界**：跨块复制 `Reader` 引擎内容时仅写出纯文本，`annotation_locator` 恒为 `null`、`annotation_callback_invoked = false`，绝不伪造批注定位。
4. **窗口切换单活动所有者**：切换活动窗口（`switch_window`）立即清空旧窗口的跨块选区并退出其取字模式，防止跨窗误拷。

## 4. ACS-12 单次复制与安全边界

1. 所有复制均真实写入同目录 `ACS-12`（`ClipboardService`），单次复制写计数严格增加 `1`；失败、空选区、过期或受限内容零写入。
2. 状态目录严格执行 `validate_path_no_symlinks_to_leaf` 与 `symlink_metadata`，只读操作（`status`/`matrix-report`/`audit-tail`）及失败写入不创建不存在目录或锁文件。
3. 持久化态经全字段 `validate_state` 校验，任何篡改立即隔离为 `.corrupt.bak` 并报错拒绝；审计日志严格零正文/零剪贴板内容泄露。

## 5. 平台验证边界

- **Spark Linux ARM64**：已通过 `auto-ui` `PLAN-297` 原生测试套件（`ui::iced::text_surface::tests::` `10/10`、`plan297_cross_block_and_pickup` `5/5`，`--features ace-bridge --test-threads=1`）、`os-desktop` Rust `acs` 单测及 `verify_acs_text_surface.py`（V-01..V-06）全部检查矩阵。
- **未签收边界**：`plan297_web_checked_parity` 依赖 Node.js（当前 Spark 主机未安装 `node`，已在 Windows AMD64 `auto-ui/PLAN-297` 通过）；Aunix 纯 Wayland 跨进程系统剪贴板粘贴与各独立产品仓（Reader/Terminal/Editor）原生图形窗口目视走查保持目标平台与产品仓签收边界。
