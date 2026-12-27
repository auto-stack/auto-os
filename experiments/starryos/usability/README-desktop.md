# K-03B 实验宿主

[PLAN-145](../../../docs/plans/145-starryos-desktop-usability.md) 的 T-03 使用一个额外的 Linux 开发程序。原 D06 应用、菜单、安装校验器和 RQHost 保持冻结。此产物用于验证安装入口，正式发行仍需覆盖宿主装配与复现。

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
export K03B_TEST_MENUS="$A/stage/payload/share/applications"
probe="$K/target/debug/deps/k03b_desktop-9b482bb441cac5cf"  # 取本次 --prepare-tests 的输出
"$probe" --list
for case in app_geometry frozen_dispatch keep_user_order_for_installed_icons reject_bad_ids_before_lookup reject_changed_menu
do
    time "$probe" --exact "tests::$case"
done
```

## 来宾中的入口

[注册表导出](registry.py) 从冻结版本提取真实 pac 和前端入口。使用 [制盘工具](image.py) 的 `--desktop` 和 `--desktop-sha256` 传入 `$K/target/debug/k03b-desktop` 及对应 SHA-256。[用户会话](user-session.sh) 在 RQHost 就绪后加载 `/opt/autoos-gnu/env.sh`，运行无参数的 `/opt/k03b/k03b-desktop`。Ubuntu 22.04 本机的 glibc 无法直接满足原始 D06 `ui-desktop` 的 GLIBC_2.39 依赖。

- [desktop.rs](desktop.rs) 通过 `AUTO_OS_ROOT/apps` 扫描安装条目。六个合法 ID 为 launcher、notes、explorer、term、config、counter，缺少 launcher 时拒绝启动。快捷方式沿用可用应用的既有顺序，过滤失效与重复项，再补齐其余已安装项。隐藏列表独立保存。默认存储为 `$XDG_CONFIG_HOME/k03b-desktop.json`。
- 桌面以自身作为工具，响应 `--internal-desktop-shell --autodesk-broker=…`。主题图标从 `AUTO_OS_ICON_ROOT` 加载。桌面视口使用 `AUTO_VM_WINDOW`，应用用 `K03B_APP_WINDOW`，后者默认 800×540。
- 注册时及每次点击都核对对应菜单全文。Shell 回调只构造固定参数，执行原程序 `/run/current-system/sw/bin/ui-desktop --launch-installed …`。Launcher 走 RQ，其他应用走独立窗。启动前清除桌面标题，将工具和 RQHost 启动器恢复为原 D06 路径。
- 应用宿主根据包、release 和 ELF 做二次校验。桌面只跟踪其直接启动的校验器 PID。Launcher 自己读取独立窗口菜单并派生应用，这条链仍可能继承 Launcher 在进程内设置的标题。核对画面、校验器日志中的两个 PID 和退出状态。须先逐窗关闭并确认没有残留进程，再关闭桌面。仅凭 Shell 台账无法认定 Weston 聚焦、最小化或关闭成功。

## 2026-12-28 定向制备记录

使用 Rust 1.97.1（8bab26f4f）、x86_64-unknown-linux-gnu、六路离线开发构建。在 `$K` 留存 `desktop-prep.log`、`desktop-build-{1,2}.log`、`desktop-test-prep.log` 和 `desktop-tests.log`。初次复制 14.138 秒，生成两份清单 1.342、3.002 秒。初次额外预编译 `cargo +stable build --locked --offline -j 6 -p shell-pack --bin k03-shell`，Bash 计时 169.559 秒，Cargo 显示 180 秒。首版宿主构建含等待该目录的构建锁，Python 单调钟为 71.194632 秒，Bash 显示 67.877 秒。应用高度上限对齐 4320 并加入测试后，增量构建 7.502456 秒，测试制备 3.486738 秒。两轮宿主构建和测试制备均成功，保留了上游原有警告。

| 对象 | SHA-256 |
|---|---|
| 原始源码清单，14241 个文件 | `cdb74928f0081b6f35fa06fe73afff0c7702575a49fdce6f6c01dfee1845cca0` |
| Cargo 缓存初始清单，含本地状态文件 | `e78944ea9a392d62091ff26f613828e83c211f5a9ea0aef67ce0d29de21a6e74` |
| 复用的 Shell 函数 | `1efbf435d7215e0f839d00a322157ab60e8974b1dfcf9d6cdf5260e2db890a99` |
| 最终合成的 Rust 源码 | `92155232af6ff46223a12400cf565802f1bb446cb34efa82eca84ba5e824b350` |
| 首版开发程序，仅作编译记录 | `31a36d297aa68c1dace584932f6675aead1dcd038afdf1a8c3f70e0e995062a8` |
| 实验宿主 | `4678553fdd97161160ae9188f0452ee359b96ef3c0104e2742d5582a66d614af` |
| 测试程序 | `ff07c9bc522123d5f5f902b55e98195918c7fb45a3e9448b19e3cff9d61fc936` |

[五个宿主测试](desktop_tests.rs) 逐个在新进程内运行，通过 Python 单调钟计入子进程启动、断言和回收。含枚举总计 0.037541 秒，均通过。各菜单的 SHA-256 和耗时保存在 `desktop-tests.log`。本表不代替来宾点击和窗口验收。

| 用例 | 秒 |
|---|---:|
| app_geometry | 0.004304 |
| frozen_dispatch | 0.003072 |
| keep_user_order_for_installed_icons | 0.004182 |
| reject_bad_ids_before_lookup | 0.002743 |
| reject_changed_menu | 0.004783 |
