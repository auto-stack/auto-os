# PLAN-113: `ui-desktop` 接入 `auto-scape` 原生共享虚拟窗口启动

> 状态：completed · 工作树：`D:\autostack\.worktree-auto-os-plan-113` (`plan-113`)
> 设计文档：[Design 32](../../../auto-scape/docs/design/32-autoos-desktop-webview-composition.md)
> 上游依赖：`auto-ui` `PLAN-289`（`8bf3b3128`）、`auto-scape` `PLAN-062`（`d13d2c8`）

## 目标

打通 `ui-desktop` 对 `apps.manifest` 中 `launch: "native"` 应用 `auto-scape` 的直接启动派发，使其复用 `DesktopHostState::launch_or_activate` 的共享虚拟窗口协议（`AUTO_OS_RQ_ENDPOINT` / `AUTO_OS_RQ_ROUTE` / `AUTO_OS_RQ_APP` / `AUTO_VM_WINDOW`），同时保留 `--native-windows` 独立窗口回退与既有 `launch: "ace"` 候选指纹校验。

## 变更范围

1. `host/desktop/src/ace_host.rs`：
   - 新增 `resolve_native_autoscape_bin(entry: Option<&Path>) -> Result<PathBuf, String>`（优先级：`AUTO_SCAPE_BIN` 显式覆写 → `ui-desktop` 同目录 → `entry` 祖先仓 `target/release|debug` → 兄弟仓 `../../../auto-scape/target/release|debug` → 具名报错）。
   - 新增 `build_native_autoscape_command(launch)`（设置 `AUTO_UI_IN_DESKTOP=1`、无控制台窗口 `CREATE_NO_WINDOW`，不硬编码 `--render-mode=desktop`，交由 `VirtualWindow::prepare` 或 `--native-windows` 统一控制）。
   - `launcher_with_engine` 对 `launch.app == "auto-scape"` 直接走原生命令路径，无需 `ace-candidate.json` / `auto-ui-tool.exe`。
   - 新增两个单测覆盖显式覆写免清单启动与缺失覆写具名拒绝。

## 验收清单

- [x] `p113_native_autoscape_launcher_uses_env_override_without_ace_manifest` 通过。
- [x] `p113_native_autoscape_launcher_rejects_missing_explicit_override` 通过。
- [x] 既有 `ace_host::tests` 全部通过。
- [x] `os-desktop` 编译零错误且 `ace_host.rs` 零新增警告。

## 验证结果

- `git diff host/` 静态扫描：无 `dbg!` / `println!` / `eprintln!` / `TODO` / `FIXME` / `HACK` / `XXX`。
- `cargo test -p os-desktop -- ace_host::tests`：`11 passed; 0 failed`（0.31s，含 2 项 `p113_*` 新增单测与全部既有 `ace_host` 门禁测试），`ace_host.rs` 零新增警告。
