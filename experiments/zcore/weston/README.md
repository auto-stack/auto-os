# Weston 9 独立合成器诊断

单独用 Ubuntu 22.04 的 Weston 9、fbdev 后端和 kiosk shell 测试合成器入口。此盘不含 D06 客户端、主机显示服务、Weston 会话守护进程或模拟设备。fbdev 模块直接调用 `pixman_renderer_init`，该版本的 fbdev 参数表仅列出 tty、device 和 seat。

在独立的 Linux 工作目录执行。将 `src` 指向本目录，`w` 指向已解开的 Ubuntu Weston 9 软件包根。脚本从软件包和本机 Ubuntu x86_64 库目录递归解析 ELF 的 DT_NEEDED，单独纳入 dlopen 的两个模块和 XKB 数据。源树中已有的别名会复制成普通文件。

```bash
set -euo pipefail
export LC_ALL=C
w=$HOME/plan-125/gnu-work/weston
mkdir rootfs
gcc -std=c11 -Wall -Wextra -Werror -Os -ffreestanding -fno-stack-protector \
    -fPIE -static-pie -nostdlib -mgeneral-regs-only -fno-asynchronous-unwind-tables \
    -Wl,--build-id=none "$src/init.c" -o weston-init
if readelf -lrW weston-init | grep -E 'INTERP|R_X86_64'; then exit 1; fi
python3 -B "$src/prepare.py" "$w" weston-init rootfs/x86_64 > inputs.log
cd rootfs/x86_64
find . -type f -printf '%P\0' | sort -z | xargs -0 sha256sum > ../../files.log
sha256sum ../../files.log
u=$PWD/usr/lib/x86_64-linux-gnu
for obj in usr/bin/weston "$u/libweston-9/fbdev-backend.so" "$u/weston/kiosk-shell.so"; do
    ./lib64/ld-linux-x86-64.so.2 --inhibit-cache --library-path "$u/weston:$u" --list "$obj"
done
```

本轮 330 件，含 33 个 ELF。`files.log` 摘要为 `60c9006474bb1a0075c9e5c74ee5bf3503e89160daf425d6cd97d58197b19f68`。运行库版本变化会改变摘要。用 `--list` 检查依赖都解析到本树，不能据此认定来宾已启动。

将目录独立打包为 SFS。上游 xtask 的工程根在编译期确定，切换 cwd 仍会改写原检出的镜像。来宾设 `ROOTPROC=/bin/weston-init`，启动器在 `/tmp` 下新建权限 0700 的运行目录，通过 execve 传入以下参数。

```text
/usr/bin/weston --backend=fbdev-backend.so --device=/dev/fb0 --tty=1 --shell=kiosk-shell.so --no-config --socket=wayland-0 --idle-time=0
```

建目录失败退出 125，execve 返回错误退出 127。串口 `OS127_WESTON` 只标记尝试。按内核日志和 Weston 的 stderr 区分动态装载、系统调用、虚拟终端、输入与 framebuffer 的实际到达位置。若尚未打开 fb0，不能据此判定该设备的绘制能力。
