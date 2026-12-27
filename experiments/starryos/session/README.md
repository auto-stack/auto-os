# K-03 会话实验

[PLAN-144](../../../docs/plans/144-starryos-desktop-session.md) · [阶段报告](../../../docs/reports/plan-144.md) · [K-01 依赖来源](../README.md)

本目录在 x86_64 StarryOS 的 Weston 会话中验证桌面。使用 D06 r05 的程序，所有实验均在独立磁盘写层完成。K-01 继续使用原来的 Counter 入口。

## 先核对程序身份

| 要观察的对象 | 入口与必要证据 |
|---|---|
| 桌面 | 启动 `bin/ui-desktop --apps-dir …`，查 `auto-ui-tool --internal-desktop-shell`、broker、投影记录和桌面截图 |
| 会话 RQHost | 同一 XDG 运行目录的 `auto-ui-tool rqhost`，查 Unix socket、应用接纳及首帧 |
| Launcher | `ui-desktop --launch-installed launcher --render-mode rq`，指明包根和 release，读发行菜单 |
| Notes、Explorer | Launcher 的菜单命令派生独立窗，核 PID、输入、保存内容、重开和关闭 |
| AutoTerm | 使用随包的 libautoterm_core.so。以 PTY 执行结果和子进程退出判定 |
| 设置 | 本地端口 17701，用配置读写、停服失败和新 PID 读回判定 |

冻结 Launcher 按 `LAUNCHER_APP_DIR` 查找 `autonix-*-independent.desktop`，缺菜单时可能显示开发清单。Explorer 的终端入口使用固定前缀 `/run/current-system/sw`。因此沿用这个真实目录和发行菜单字段。D06 的安装包与开发态 ACE 注册表分别取证。Launcher 由会话的安装入口启动，不据此声称已经从桌面图标启动应用。

## 依赖与制备

使用 Linux 文件系统中的新目录 `K`，只读 `P` 指向含 stage 和压缩包的 D06 r05 目录。`O` 指向 K-01 的 EFI、firmware、tools、gnu-replay 和 overlay，`T` 为当时制备的 TGOSKits 工作区。不要运行旧包装器或写回旧证据。
