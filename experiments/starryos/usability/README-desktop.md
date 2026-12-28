# K-03B 实验宿主

[PLAN-151](../../../docs/plans/archive/151-starryos-desktop-usability.md) 的 T-03 使用一个额外的 Linux 开发程序。原 D06 应用、菜单、安装校验器和 RQHost 保持冻结。T-06 将这个宿主纳入[发行仓的独立 StarryOS 目标](../../../../auto-os-distro/docs/plans/OS-151.md)。当前使用 r02 开发 ELF，整包重建、安装和同盘重启见[实测](../../../docs/reports/plan-151.md#r02-修复后的验收)。

## 在 Linux 私有工作目录制备

输入是 [K-03A](../session/README.md) 固定版本的四仓源码导出、当时生成的 `k03-shell.rs` 和对应的离线 Cargo 缓存。原始目录只读。在本次登记的 WSL Ubuntu-22.04 范围运行，重新制备时另取新目录。这里的 `K` 必须是私有目录。复制前检查源目录无链接。允许重复执行最后两条增量制备命令。

```sh
set -eu
S=$PWD/experiments/starryos/usability
A=$HOME/os143
K=$HOME/os145
test ! -e "$K/src" && test ! -e "$K/cargo-local" || exit 1
test -z "$(find "$A/src" "$A/cargo-local" -type l -print -quit)"
cp -R "$A/src" "$A/cargo-local" "$K/"
(cd "$K/src" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > ../src.sha256)
(cd "$K/cargo-local" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > ../cargo.sha256)
sha256sum "$K/src.sha256" "$K/cargo.sha256"
python3 -B "$S/build_desktop.py" "$K"
python3 -B "$S/build_desktop.py" --prepare-tests "$K"
```

[构建脚本](build_desktop.py) 核对完整源码清单及 `run_vm.rs` 中的 Shell 函数，只在新副本的 `crates/shell-pack/src/bin` 合成单个入口。开发版和测试版都使用 Rust stable、`--locked --offline`、增量编译、无调试符号。测试制备使用 `cargo test --no-run`。运行测试时指定上一步打印的可执行文件和 [K-03A 制备](../session/prepare.py) 生成的真实菜单目录。

```sh
export K03B_TEST_MENUS="$A/stage/payload/share/applications" TMPDIR="$K"
probe="$K/target/debug/deps/k03b_desktop-9b482bb441cac5cf"  # 取本次 --prepare-tests 的输出
"$probe" --list
for case in app_geometry check_launcher_catalog cold_boot_dock default_icons_avoid_taskbar frozen_dispatch keep_user_order_for_installed_icons launcher_reexec reject_bad_ids_before_lookup reject_changed_menu top_icons_clear_rendered_dock
do
    time "$probe" --exact "tests::$case" --nocapture
done
```

## 来宾中的入口

[注册表导出](registry.py) 从冻结版本提取真实 pac 和前端入口。使用 [制盘工具](image.py) 的 `--desktop` 和 `--desktop-sha256` 传入 `$K/target/debug/k03b-desktop` 及对应 SHA-256，同时传入 `--stage "$A/stage"` 生成独立的会话菜单。[用户会话](user-session.sh) 在 RQHost 就绪后加载 `/opt/autoos-gnu/env.sh`，运行无参数的 `/opt/k03b/k03b-desktop`。Ubuntu 22.04 本机的 glibc 无法直接满足原始 D06 `ui-desktop` 的 GLIBC_2.39 依赖。

- [desktop.rs](desktop.rs) 通过 `AUTO_OS_ROOT/apps` 扫描安装条目。六个合法 ID 为 launcher、notes、explorer、term、config、counter，缺少 launcher 时拒绝启动。快捷方式沿用可用应用的既有顺序，过滤失效与重复项，再补齐其余已安装项。隐藏列表独立保存。默认存储为 `$XDG_CONFIG_HOME/k03b-desktop.json`。
- 冷启动先用冻结 AutoUI 的 `desktop_config_path` 和 `parse_config` 读取 `AUTOOS_DESKTOP_CONFIG` 指定的文件，缺省为 `$HOME/.config/autoos/apps/desktop/config.at`。若 `dock_position` 为 `top`，向桌面存储发布 `shell.dock.position=top`，供下一步启动的编译 Shell 读取。底部、非法值或配置文件缺失时移除该键，恢复 Shell 缺省底部，并避免宿主用旧键重建已删除的配置文件。其他读取错误会报告路径并中止启动。启动日志中的 `dock=` 是期望位置，实际显示仍检查截图和点击。
- `shell.desktop.positions` 仅在缺失、空白或精确匹配另一套内置布局时调整，含 r01 的旧顶部布局。底部布局把 config 和 counter 放到第二列前两行。顶部布局留出七个空行的间距，第一列依次为 launcher、notes、explorer、term，第二列为 config、counter。保留自定义位置和壁纸专用布局。冻结的宿主仍固定排除底部 56 像素的桌面背景输入，自定义首行图标可能被顶部任务栏遮挡。本适配只处理冷启动，不处理运行中切换或设置应用自身的初始高亮。
- 桌面以自身作为工具，响应 `--internal-desktop-shell --autodesk-broker=…`。主题图标从 `AUTO_OS_ICON_ROOT` 加载。桌面视口使用 `AUTO_VM_WINDOW`，应用用 `K03B_APP_WINDOW`，后者默认 800×540。
- 注册时及每次点击都核对对应菜单全文。Shell 回调只构造固定参数，执行原程序 `/run/current-system/sw/bin/ui-desktop --launch-installed …`。Launcher 走 RQ，其他应用走独立窗。启动前清除桌面标题，将工具和 RQHost 启动器恢复为原 D06 路径。
- Launcher 会在进程内设置自身的 `AUTO_VM_TITLE`，再从 `LAUNCHER_APP_DIR` 读取菜单并调用固定的八个参数。为避免 Notes 等应用继承“启动器”，仅 Launcher 使用 `/opt/k03b/launcher-menu`，其中须恰有六份 `autonix-{id}-independent.desktop`。相对原始独立窗菜单，仅 Exec 第一个词由 `/run/current-system/sw/bin/ui-desktop` 换为 `/opt/k03b/k03b-desktop`。系统发行目录保留全部原件。
- 会话宿主先逐字比对这六份菜单。启动子应用时，适配入口核对八个参数与原菜单，清除标题和 `AUTO_VM_STORAGE_FILE`，用 `exec` 在同一 PID 交给原 D06 校验器。D06 按包、release 和 ELF 做二次校验。桌面只跟踪直接启动的校验器 PID。核对画面、`[k03b] launcher child`、校验器日志中的两个 PID 和退出状态。须先逐窗关闭并确认没有残留进程，再关闭桌面。仅凭 Shell 台账无法认定 Weston 聚焦、最小化或关闭成功。

## 2026-12-28 定向制备记录

使用 Rust 1.97.1（8bab26f4f）、x86_64-unknown-linux-gnu、六路离线开发构建。在 `$K` 留存 `desktop-prep.log`、`desktop-build-{1,2}.log`、`desktop-test-prep.log` 和 `desktop-tests.log`。初次复制 14.138 秒，生成两份清单 1.342、3.002 秒。初次额外预编译 `cargo +stable build --locked --offline -j 6 -p shell-pack --bin k03-shell`，Bash 计时 169.559 秒，Cargo 显示 180 秒。首版宿主构建含等待该目录的构建锁，Python 单调钟为 71.194632 秒，Bash 显示 67.877 秒。应用高度上限对齐 4320 并加入测试后，增量构建 7.502456 秒，测试制备 3.486738 秒。两轮宿主构建和测试制备均成功，保留了上游原有警告。

| 对象 | SHA-256 |
|---|---|
| 原始源码清单，14241 个文件 | `cdb74928f0081b6f35fa06fe73afff0c7702575a49fdce6f6c01dfee1845cca0` |
| Cargo 缓存初始清单，含本地状态文件 | `e78944ea9a392d62091ff26f613828e83c211f5a9ea0aef67ce0d29de21a6e74` |
| 复用的 Shell 函数 | `1efbf435d7215e0f839d00a322157ab60e8974b1dfcf9d6cdf5260e2db890a99` |
| 首轮上机合成的 Rust 源码 | `92155232af6ff46223a12400cf565802f1bb446cb34efa82eca84ba5e824b350` |
| 首版开发程序，仅作编译记录 | `31a36d297aa68c1dace584932f6675aead1dcd038afdf1a8c3f70e0e995062a8` |
| 首轮上机宿主 | `4678553fdd97161160ae9188f0452ee359b96ef3c0104e2742d5582a66d614af` |
| 首轮测试程序 | `ff07c9bc522123d5f5f902b55e98195918c7fb45a3e9448b19e3cff9d61fc936` |
| 标题与布局修复后合成的 Rust 源码 | `a3124d3ffa6956cf5d933d16f853610846bd9efb51f9570a0d02686feff1beda` |
| 修复后宿主 | `b9a4ee5fb8f031c591d4749b9674f922c97d7a4dd7ed9ac91c2a923f1acd9085` |
| 修复后测试程序 | `08c35d6ac6dc9e94fb53c01fc4304abbce03425ca7ed8bfa98b22c40eb5cbf88` |

[宿主测试](desktop_tests.rs) 逐个在新进程内运行，通过 Python 单调钟计入子进程启动、断言和回收。首轮五例含枚举 0.037541 秒，均通过。首轮上机仍出现子窗继承标题、末项文字被遮挡。增加独立的会话菜单校验与初始布局后，增量构建 25.641835 秒，测试制备 3.222234 秒。八例含枚举 0.034666 秒，均通过。记录见 `desktop-tests.log`、`desktop-build-3.log`、`desktop-test-prep-3.log` 和 `desktop-tests-3.log`。其中 launcher_reexec 核对交给 exec 的程序、参数和环境。实际换进程、标题显示和图标排布见[来宾实测](../../../docs/reports/plan-151.md)。

| 用例 | 首轮秒数 | 修复后秒数 |
|---|---:|---:|
| app_geometry | 0.004304 | 0.002310 |
| check_launcher_catalog | — | 0.003025 |
| default_icons_avoid_taskbar | — | 0.002331 |
| frozen_dispatch | 0.003072 | 0.016174 |
| keep_user_order_for_installed_icons | 0.004182 | 0.002386 |
| launcher_reexec | — | 0.002848 |
| reject_bad_ids_before_lookup | 0.002743 | 0.001760 |
| reject_changed_menu | 0.004783 | 0.002052 |

## PLAN-151 冷启动位置的定向验证

在 Ubuntu-22.04 的 `$K` 复用上表的源码清单、Shell 函数和工具链。先用 `cp -p --no-clobber` 将第二版宿主复制为 `$K/k03b-desktop-v2`，耗时 0.047 秒，确认 inode 不同，摘要同上表的 `b9a4ee5f…9085`。Windows 有其他仓的测试与编译，WSL 未见并行制备。此次仅运行定向开发验证，资源等待 0 秒，不计作统一回归。

按上面的两条增量制备命令分别构建 dev 和 test，Python 单调钟测得 8.215747 和 2.251291 秒，均含输入核验。首次外层命令因 WSL 参数展开丢失日志路径，在调用脚本前失败。改用标准输入传入命令后成功。日志为 `$K/desktop-build-4.log`、`desktop-test-prep-4.log` 和 `desktop-tests-4.log`。

| 对象 | SHA-256 |
|---|---|
| 合成的 Rust 源码 | `001d922375c7d185a74b3112d9fbc7e8e1139c0637f510a00b2d1c67dc47fb67` |
| 冷启动适配宿主 | `7c0876c8b8736d0d7e0878c8d93446e8d9085dedfb0e04b0a47786cabb39601e` |
| 宿主测试程序 | `e787d7033cc604341de428c4afbe488249bd71552676f0537f9532def1e9d0f5` |

测试程序枚举 0.002623 秒，逐例执行 0.090958 秒，含枚举和调度共 0.093610 秒。9 项全部通过，无排除或跳过。每项用 Python 单调钟计入进程启动、断言、子进程和清理。未另计清理时间。

| 宿主用例 | 秒数 | 观察项 |
|---|---:|---|
| tests::app_geometry | 0.001944 | 合法窗口尺寸及边界拒绝 |
| tests::check_launcher_catalog | 0.005546 | 六份菜单及额外、篡改条目 |
| tests::cold_boot_dock | 0.072154 | 配置缺席、顶部、底部、顶部、删除、非法值。每次均在两个新进程中分别执行宿主投影和编译 Shell 首帧渲染，检查位置、边线、1250×760 视口内的按钮命中区、默认布局及配置原文 |
| tests::default_icons_avoid_taskbar | 0.001511 | 两种默认布局的初值、来回切换、同值不写和自定义保留 |
| tests::frozen_dispatch | 0.001891 | 六应用原始安装命令与环境 |
| tests::keep_user_order_for_installed_icons | 0.001710 | 保留用户顺序并过滤失效和重复项 |
| tests::launcher_reexec | 0.002020 | 二次派发参数和环境 |
| tests::reject_bad_ids_before_lookup | 0.002126 | 查找前拒绝无效 ID |
| tests::reject_changed_menu | 0.001835 | 拒绝菜单变化 |

## PLAN-151 顶部 Dock 遮挡的定向修复

r01 来宾第二次冷启动 r7 的 `reboot.png` 中，任务栏已置顶，Launcher 和系统设置上缘仍被遮挡。当时 Shell 收到 6 个图标、33 个网格单元。上一轮已检查任务栏命中区和布局配置，漏查了桌面图标在同一视口中的渲染位置。

本适配针对 **auto-ui 9263a5d** 的编译 Shell 及 1250×760 桌面。`crates/shell-pack/src/lib.rs` 生成 8 列网格，每行间隔 8 像素，空白格是标称高 72 像素的空列。`crates/auto-ui-runtime/src/ui/desktop_protocol/native_projector.rs` 的 `layout_view_group` 仅返回列内容高度，`layout_grid_cells` 按行取最大高度。全空行高度为 0，只留下 8 像素间隔。七个间隔合计 56 像素。显式位置按 `desktop_host.rs` 的列、行坐标展开，此版不会把已指定行号截到自动排布的行数内。切换冻结版本、改变网格尺寸或修复空列测高后应重新核验，避免多留空白造成末行出界。

新用例按宿主的行优先顺序构造两份位置快照，分别交给真实编译桌面和任务栏渲染，比较背景下缘、图像和命中框。原快照中任务栏下缘为 62，Launcher 和系统设置的图像上缘均为 30，重叠 32 像素。修复后 81 个单元，首行上缘为 78，留出 16 像素。六个图标都能匹配单击和双击区域，底边未进入宿主屏蔽的最后 56 像素。此单元测试使用冻结的绘制指令。另在 r8、r9 的 QEMU 验收中核对了桌面截图、标题及双击启动。

Ubuntu-22.04 私有目录 `$K` 已确认 r01 备份 `k03b-desktop-r01` 和原目标 inode 不同，摘要均为上表的 `7c0876c8…601e`。本次仅做宿主定向开发验证，未启动统一验收或其制备。Windows 和 WSL 的定向制备前检查未见竞争构建，等待 0 秒。沿用上述工具链、命令和输入清单，先单独制备测试，再逐例运行。首轮用任务栏按钮命中区初验。第二轮增加真实绘制背景下缘、受遮挡 ID、单击和双击区域的断言，随后制备 dev 宿主。记录见 `$K/desktop-test-prep-{5,6}.log`、`desktop-tests-{5,6}.log` 和 `desktop-build-6.log`。

| 宿主定向验证 | 测试制备 | 枚举 | 执行 | 含枚举与调度 | dev 构建 |
|---|---:|---:|---:|---:|---:|
| 首轮 10/10 | 7.959388 | 0.001410 | 0.237797 | 0.239224 | 未执行 |
| 第二轮 10/10 | 2.172813 | 0.001618 | 0.079722 | 0.081370 | 2.279540 |

两轮均无失败、跳过或排除。单位为秒，单项包含子进程和清理，未另计清理时间。

| 用例 | 首轮 | 第二轮 |
|---|---:|---:|
| tests::app_geometry | 0.001522 | 0.001560 |
| tests::check_launcher_catalog | 0.151459 | 0.001897 |
| tests::cold_boot_dock | 0.071598 | 0.063143 |
| tests::default_icons_avoid_taskbar | 0.001635 | 0.001641 |
| tests::frozen_dispatch | 0.001788 | 0.001442 |
| tests::keep_user_order_for_installed_icons | 0.001573 | 0.001561 |
| tests::launcher_reexec | 0.001789 | 0.001750 |
| tests::reject_bad_ids_before_lookup | 0.001414 | 0.001276 |
| tests::reject_changed_menu | 0.001369 | 0.001449 |
| tests::top_icons_clear_rendered_dock | 0.003468 | 0.003812 |

| 第二轮产物 | SHA-256 |
|---|---|
| 合成的 Rust 源码 | `456dcdadaf91a11f109053bd145f9c6504e81f528eebeeefc028e573ff2d5b35` |
| 适配宿主 | `2325cca52e33299ec8dfc6bad757194a0e085cfa212e03ff84641636bab482ac` |
| 宿主测试程序 | `d24197794fac3dac677536a6af0a6ab1ddca359863a18e2d3c3c3f31a6f9e796` |
