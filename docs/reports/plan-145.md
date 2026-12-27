# PLAN-145 结项报告：ACS-20B 共享桌面复合表面与跨节点取字（`acs.text-surface/1`）

- **状态**：已归档（AutoOS 仓侧完成并验收通过）
- **路线项**：`ACS-20B`（`docs/roadmaps/autoos-capability-system.md#acs-20`）
- **复审记录**：[docs/reviews/plan-145.md](../reviews/plan-145.md)（Round-2 **`pass`**，0 P0 / 0 P1 / 0 P2）
- **平台边界**：Spark Linux ARM64 已实测通过 `auto-ui` `PLAN-297` 原生测试套件（`ui::iced::text_surface::tests::` `10/10`、`plan297_cross_block_and_pickup` `5/5`，`--features ace-bridge --test-threads=1`）、`os-desktop` Rust `acs` 单测及全量 18 套 `ui-desktop` ACS E2E 回归；`plan297_web_checked_parity` 依赖 Node.js（当前 Spark 主机未安装 `node`，已在 Windows AMD64 `auto-ui/PLAN-297` 通过），Aunix 纯 Wayland 跨进程剪贴板与独立产品仓图形窗口目视走查保持目标平台与产品仓签收边界。

## 交付清单

1. **共享桌面复合表面宿主服务**：[host/desktop/src/acs_text_surface.rs](../../host/desktop/src/acs_text_surface.rs)
   - 直接复用 `auto_ui_runtime::ui::iced::text_surface`（`PLAN-297` 纯表面引擎）与 `crate::acs_clipboard::ClipboardService`（`ACS-12` 单次写入）。
   - 跨节点阅读顺序（`y_tolerance = 6.0`、同行 `TableCell` `\t` / 跨行 `\n`、80% 重叠去重）、模态隔离、裁剪/视口与虚拟化已回收条目剔除、全选区有序 `(id, content_rev)` 与方向复检。
   - 交互表面零误触取字模式（按钮、菜单、排序表头、窗口标题、弹窗、临时提示、通知、Canvas 与图表文字），取字期间拦截指针点击零误触，复制/`Escape`/失焦/切窗自动恢复。
   - 焦点/IME/终端/编辑器/Reader 隔离：`PasswordField` fail-closed 无条件排除；`EditableInput`/`Terminal`/`ImeComposing`/`Unfocused` 立即清选区并让位快捷键（终端保留 `Ctrl+Shift+C`）；单活动窗口所有者强制隔离；Reader 跨块复制绝不伪造批注定位或触发批注回调。
   - 严格只读零触盘、防符号链接、全字段 `validate_state` + 唯一 `.corrupt.bak.*` 隔离与无正文内容审计。
2. **CLI 入口、规范与验真脚本**：[host/desktop/src/main.rs](../../host/desktop/src/main.rs)（`--acs-text-surface-op` / `--acs-text-surface-verify`）、[docs/specs/shell/acs-text-surface.md](../specs/shell/acs-text-surface.md)、[scripts/tests/verify_acs_text_surface.py](../../scripts/tests/verify_acs_text_surface.py)（V-01..V-06）、[docs/reviews/plan-145.md](../reviews/plan-145.md)。

## 实测验证结果

| 验证项 | 命令 | 结果 |
|---|---|---|
| `auto-ui` `PLAN-297`（Spark ARM64） | `cargo test -p auto-ui-runtime --lib -- ui::iced::text_surface::tests::` & `--features ace-bridge --test plan297_cross_block_and_pickup -- --test-threads=1` | `10/10 PASS` + `5/5 PASS`（`plan297_web_checked_parity` 需 `node`，Spark 未装，Windows 已过） |
| Rust ACS 全量单测 | `cargo test -p os-desktop --offline -- acs` | `57 passed; 0 failed`（0 warning） |
| ACS-20B E2E 验真 | `python3 scripts/tests/verify_acs_text_surface.py --binary <ui-desktop> --case all` | `6/6 PASS`（V-01..V-06，0 overrun） |
| 独立复审 Round-2 | 独立只读子代理审计 + 19 组对抗探测 | **`pass`**（0 P0 / 0 P1 / 0 P2） |
| 全量 `ui-desktop` ACS 回归 | 全部 18 套 `ui-desktop` `scripts/tests/verify_acs_*.py` | **18/18 套件全过（109/109 用例 PASS，0 overrun）** |
