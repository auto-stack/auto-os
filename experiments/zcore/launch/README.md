# D06 安装入口的独立启动实验

`launch.c` 是 x86_64 Linux 无 libc 的 ROOTPROC。它把 zCore 传来的模式和阶段转成 D06 的参数，直接调用 `execve`，由内核读取原件的 `PT_INTERP`。每次冷启运行一例。将冻结的 GNU 树放在 SFS 根，七件原件放在 `/opt/autoos`，保留 `/root` 作为 HOME。

## 分开构建与检查

在独立 Linux 目录执行。将 `src` 指向本目录。仅安装 `launch` 至来宾 `/bin/launch`。

```bash
set -eu
flags='-std=c11 -Wall -Wextra -Werror -Os -ffreestanding -fno-stack-protector -fPIE -static-pie -nostdlib -mgeneral-regs-only -fno-asynchronous-unwind-tables -Wl,--build-id=none'
gcc $flags "$src/launch.c" -o launch
gcc $flags -DINSPECT_ONLY "$src/launch.c" -o inspect
readelf -lrW launch inspect
if readelf -lrW launch inspect | grep -E 'INTERP|R_X86_64'; then exit 1; fi
```

宿主只运行 `inspect`。此构建排除了 mkdir、execve，打印送入内核的两个向量后退出。

```bash
for mode in independent rq; do
    ./inspect "$mode" verify
    ./inspect "$mode" launch
done
```

## 来宾参数

将下列值分别作为 `boot.sh` 第二个参数，保留引号以免 shell 展开问号。

| ROOTPROC 值 | render-mode | 最后一个额外参数 |
| --- | --- | --- |
| `'/bin/launch?independent?verify'` | independent | `--verify-only` |
| `'/bin/launch?rq?verify'` | rq | `--verify-only` |
| `'/bin/launch?independent?launch'` | independent | 无 |
| `'/bin/launch?rq?launch'` | rq | 无 |

以独立模式预检为例，下面的每个字段各占一个 argv 元素。

```text
/opt/autoos/bin/ui-desktop --launch-installed counter --render-mode independent --packages-root /opt/autoos/share/autoos/packages --release-manifest /opt/autoos/share/autoos/releases/counter.release.json --verify-only
```

envp 明确设置 [GNU 清单中的八项变量](../../starryos/prepare_gnu.py)，包括 `LD_LIBRARY_PATH=/opt/autoos-gnu/lib`。另设 `AUTO_OS_RQHOST_LAUNCHER=/opt/autoos/libexec/autoos/tools-checked-av/bin/auto-ui-tool`、`PATH=/usr/sbin:/usr/bin:/sbin:/bin`、`HOME=/root`、`XDG_RUNTIME_DIR=/tmp/os127-runtime` 和 `WAYLAND_DISPLAY=wayland-0`。每次在来宾内创建权限 0700 的运行目录。未继承宿主环境，未启动合成器。

串口 `OS127_LAUNCH argv` 和 `OS127_LAUNCH env` 只记录调用意图。先从内核日志核对实际 execve、解释器路径和进程终止原因。参数错误退出 64，建目录或输出失败退出 125，execve 返回错误退出 127。预检还须看到原启动器的 verified 记录且没有派生应用进程。真实窗口和 RQ 交互需另有合成器、输入及回收证据。
