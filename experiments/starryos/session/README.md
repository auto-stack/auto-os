# K-03 会话实验

[PLAN-144](../../../docs/plans/archive/144-starryos-desktop-session.md) · [阶段报告](../../../docs/reports/plan-144.md) · [K-01 依赖来源](../README.md)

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

```sh
S=$PWD/experiments/starryos/session
mkdir -m 700 "$K"
python3 -B "$S/prepare.py" "$P" "$K/stage"
TMPDIR="$K" python3 -B "$S/test_prepare.py" "$P"
gcc -std=c11 -g -Wall -Wextra -Werror -static "$S/config_http.c" -o "$K/config_http"
```

冻结工具的 SHA-256 为 `d5a2dc0250438a44920fc59509088862b09661e4a9eebdf9684fba32d5036853`。它能运行 RQHost，但不识别 `--internal-desktop-shell`。在单独的工作目录把 [冻结清单](../../../docs/reports/plan-109-freeze.json) 中的 auto-ui、auto-lang、auto-web 和 auto-down 对应提交用 `git archive` 导出为同级源码目录，保留 Cargo.lock、crates、补丁、stdlib 和 experimental。只为桌面宿主制备额外的 Linux 工具。两种装配保留各自的 SHA-256。旧工具的失败对照用 `image.py` 省略两个 Shell 选项并另取输出目录。

```sh
export CARGO_TARGET_DIR="$K/shell-target" CARGO_PROFILE_DEV_DEBUG=0 CARGO_INCREMENTAL=1
python3 -B "$S/shell_entry.py" "$K/src/auto-ui"
(cd "$K/src/auto-ui" && cargo +stable build --offline --locked -j 6 -p shell-pack --bin k03-shell)
tool=$CARGO_TARGET_DIR/debug/k03-shell
sha=$(sha256sum "$tool" | cut -d' ' -f1)
python3 -B "$S/image.py" "$K/stage" "$O" "$T" "$K/disk" --shell-tool "$tool" --shell-sha256 "$sha"
bash "$S/boot.sh" "$O" "$K/disk" "$K/run"
```

`shell_entry.py` 只在独立导出的源码中增加一个两参数入口，逐字复用冻结的 `run_desktop_shell` 函数并链接 `shell-pack` 的五个真实界面。启动时仅 `ui-desktop --apps-dir` 分支接收 `AUTO_UI_TOOL_BIN=/opt/k03/bin/k03-shell`。RQHost 继续使用原工具。未覆盖开发态桌面图标的 ACE 启动链。

## 交互步骤

在有 KVM 权限的普通用户下启动 QEMU。另开控制端，等待 `serial.log` 中的 `root@starry:`。每次将下列一行用 `printf '%s\n' '命令' > "$K/run/console"` 发给来宾，确认前一条完成。发行包在启动挂载 /run 之后复制。Weston 使用离线 APK，GNU 环境只进入 Auto 进程。

```sh
. /opt/k03/session.sh
install_session && weston_start && desktop_start
session_status
launcher_start
time sh /opt/k03/config.sh; echo K03_CONFIG_RC=$?
ps -o pid,ppid,args
```

用独立控制端的 `python3 -B "$S/input.py" "$K/run" NAME [动作...]` 取新截图。每次使用未占用的 NAME，`events.jsonl` 记录截图摘要，`actions.jsonl` 记录指令和耗时。坐标从当前帧读取，示例为 `click:172,235 type:notes`、`keys:ret`、`switch:2`（Super 加两次 Tab）和 `drag:802,365,352,594`（按 Super 拖窗）。窗口位置可能改变。1024×768 下过大的窗口需先移动，避免误点其他窗口。

1. 先保留桌面任务栏和 Shell 的连接、绘制记录，再检查 Launcher 的 RQ 首帧和发行清单。搜索 notes 并按 Enter，在新建笔记中录入不同的标题和正文，点 Save。搜索 explorer，进入文件列表，输入筛选。核对两组父子 PID，切回 Notes 输入另一搜索串，确认两窗各自保留输入。
2. 关闭 Notes，改变 Explorer 筛选。再从 Launcher 重开 Notes，核对新 PID、原文以及 `$XDG_DATA_HOME/autoos/notes/inbox.db` 摘要。
3. 从 Launcher 搜索 term。键入 `tty`、`stty size`、`sleep 60`，在串口核对 PID 后按 Ctrl-C。键入 `echo pty143 >/tmp/k03pty`，在串口读文件并核对 PTY fd。键入 `exit 37` 后查退出提示及进程消失，关窗后查 /dev/pts。
4. 关闭应用、Launcher 和桌面窗口，等待三个 `K03_WAIT` 并核实 `rc=0`。在串口调用 `session_finish` 核对进程、Weston 与私有运行目录。留存日志后结束来宾。缺少退出证据时不计整轮成功。
