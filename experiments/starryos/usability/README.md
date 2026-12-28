# StarryOS 普通用户桌面实验

[PLAN-151](../../../docs/plans/archive/151-starryos-desktop-usability.md) · [实测记录](../../../docs/reports/plan-151.md) · [前序会话](../session/README.md) · [内核路线](../../../docs/roadmaps/autoos-kernel-ports.md#k-03b)

本计划曾用编号 145 和 147，证据目录、程序注释及测试文本保留实测时的编号。

在 x86_64 的 QEMU/KVM 中，使用只读底盘和可写层。OpenRC 启动 Weston 后切换到用户 auto。根控制台仅供实验诊断与关机。使用无外部网卡的虚拟机，保留 root 控制台和自动登录，不适合作为正式登录环境。

## 独立装配

推荐使用 [发行仓的 StarryOS x86_64 目标](../../../../auto-os-distro/docs/plans/OS-151.md)。从空目录安装时只需归档、锁定文件、部署脚本和 K-01 主机工具。制包时另需下方导出的注册表、K-01 原始输入、冻结 D06 r05 和[对应宿主](README-desktop.md)。安装产物自带 EFI、固件和桌面，启动两次均使用同一个磁盘目录并指定 `--bundle`，通过 `--candidate-lock` 将启动证据与发行仓的清单关联。不要在两次启动之间重新安装或替换可写层。

## 资源导出

Windows 在本仓运行，将 `$out` 指向不存在的目标。仅按冻结索引读取各仓 Git 对象，环境变量优先于同组兄弟仓，再用主检出。导出的 pac 和前端文件供 Shell 扫描，应用通过安装校验器执行。Counter 的图标借用已有计算器资源。

```powershell
$out = 'D:/autostack/plan-artifacts/plan-145/registry'
python.exe -B -X utf8 experiments/starryos/usability/registry.py $out
```

## 旧实验盘对照

仅复现旧版时应使用与当时回执相符的代码和开发 ELF，例如 d3 对应 `99df6f1`。不要将 d3 的摘要用于新宿主。

WSL 在本仓执行。先按[宿主说明](README-desktop.md)独立制备桌面程序及测试。依赖 Ubuntu-22.04 的 Python 3、Pillow、BusyBox、debugfs、flock、KVM 及 K-01 私有 QEMU 工具链。已有的只读源盘由 [K-03A](../session/image.py) 加入对应 Shell 后生成，SHA-256 为 `2b797df9aeb354765bd9365b2f178e4c7d03885fe28aa5bf29f377f5c97f4ba4`。使用匹配的源盘及离线输入是此次实验的前提。这条路径保留给 r1～r5 对照。

```bash
set -euo pipefail
U=$PWD/experiments/starryos/usability
B=$HOME/os145
A=$HOME/os143
O=$HOME/plan-125
Z=/mnt/d/autostack/plan-artifacts/plan-145
mkdir -p "$B/check"
export TMPDIR=$B/check
python3 -B "$U/test_image.py"
python3 -B "$U/test_guest.py"
python3 -B "$U/test_input.py"
# PIN 取刚才核对过的开发构建收据。这里示例为本次 d3。
PIN=b9a4ee5fb8f031c591d4749b9674f922c97d7a4dd7ed9ac91c2a923f1acd9085
python3 -B "$U/image.py" "$A/d2/session.img" "$Z/registry" "$O" "$B/new-disk" \
  --stage "$A/stage" --desktop "$B/target/debug/k03b-desktop" --desktop-sha256 "$PIN"
bash "$U/boot.sh" "$O" "$B/new-disk" "$B/first"
```

启动命令在有 KVM 访问权的普通用户会话执行。另开终端沿用同一组变量，不要重复制盘。底盘只读，可写层由 QEMU 独占。每轮另起目录，保留 `argv`、启动文件摘要、QMP、`serial.log`、`qemu.log`、起止时间和退出码。任一准备失败需看原始错误，避免向失败盘追加文件。省略全部三个宿主参数可跑旧入口对照。

## 手动实测

r02 的安装与两次引导按[发行说明](../../../../auto-os-distro/docs/plans/OS-151.md)执行。下方 `R` 仅指本次运行目录，先指定工具目录为 `U=$AUTO_OS_ROOT/experiments/starryos/usability` 或直接指定绝对路径。两轮均用相同的 `--bundle` 选项，复核时加 `--candidate-lock "$D/software/starryos-session-x86_64.json"`。下方未带上述参数的命令仅供旧盘对照。

1. 等 `K03B_SESSION`，不在串口输入启动指令。它只证明进程已派生。用下列命令截屏，看到六个快捷方式再操作。坐标按当轮画面选取。帧名不可重用。
2. 双击 Launcher，检查 RQHost 的 adopt 和 first frame。搜索 notes 并回车，新建笔记、填标题和正文，点击 Save，核对列表和 Saved。Launcher 缩到“打开启动器”按钮时，先点按钮再输入下一个应用。再开 Explorer，切窗，调整尺寸，观察双方输入。切换与缩放由 Weston 处理。
3. 在 AutoTerm 执行 `id; tty; echo check145b > proof.txt`。回 Explorer 重新选主目录，筛选 proof，核对文件。关闭一个应用后操作另一个。独立窗和 RQ 窗分别验证标题栏拖动、最大化、还原、最小化、Super+Tab 恢复和 Super+右键缩放。
4. 在系统设置的 Dock 页先选底部再选顶部。分别读 /api/config/desktop 与配置文件。以设置服务返回和落盘为准，另记前端高亮和实际任务栏位置是否一致。关闭各窗并留存 Launcher、ELF、RQHost 和 Shell 的 PID、标题、首帧与退出状态。

```bash
R=$B/first
python3 -B "$U/input.py" "$R" desktop
python3 -B "$U/input.py" "$R" launcher --expect 1440x900 double:85,156
python3 -B "$U/input.py" "$R" notes click:790,230 type:notes keys:ret --settle 2
# 只读诊断，一轮一份。第二轮在重新打开应用之前执行。
timeout 2s sh -c 'cat > "$1/console"' sh "$R" <<'GUEST'
r=/run/user/1000
d=/home/auto/.local/share/autoos/notes/inbox.db
c=/home/auto/.config/autoos/apps/desktop/config.at
p=/home/auto/proof.txt
ls -ln "$d" "$c" "$p"
sha256sum "$d" "$c" "$p"
cat "$c" "$p"
wget -qO- http://127.0.0.1:17701/api/config/desktop; echo
ps -o pid,ppid,user,args
tail -20 "$r/rq.log"
grep -E 'spawned|launcher child|registry|HostLost' "$r/desktop.log"
GUEST
```

最后关闭桌面，记录 `K03B_WAIT` 和 `K03B_CLOSED`。活跃 RQ 窗应由末窗关闭触发宿主自然退出，完全空闲的 RQHost 单列处理。若监督脚本无法正常回收，保留失败，不能把 QEMU 成功退出单独计作会话成功。在实验来宾串口执行 `sync; poweroff -f`，等待首个 QEMU 进程返回，再执行以下命令。

```bash
bash "$U/boot.sh" "$O" "$B/new-disk" "$B/second"
```

第二次不输入旧笔记或设置值。先用 `R=$B/second` 重做上述只读诊断，再从桌面打开 Notes，核对原文。检查系统设置或 API 回读。关闭并同步关机后运行 `python3 -B "$U/verify_restart.py" "$B/first" "$B/second"`。此工具核对启动参数、摘要、私有文件、服务值和退出记录。画面文字、具体操作和有没有重放写入仍需逐项对照截图、动作、串口原文。
