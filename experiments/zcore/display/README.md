# 单窗口 Wayland 合成器

[PLAN-142](../../../docs/plans/archive/142-zcore-x86-64-native-counter.md) 的 x86_64 单窗口诊断入口。仅在来宾使用真实的 Linux 用户态套接字、共享内存、fbdev 和 evdev。合成器不读取应用包、计数值、测试坐标或宿主显示服务。启动器、Counter 和 RQHost 使用各自的原始 ELF。

## 制备

在 Linux x86_64 准备 GCC、pkg-config、libwayland-dev、wayland-protocols 和 wayland-scanner。生成的 xdg-shell、xdg-decoration 协议代码仅写入独立构建目录。这里的 `S` 指向本目录，`B` 是构建目录，`R` 是一份新建的来宾根目录副本。

```bash
set -euo pipefail
bash "$S/build.sh" "$B"
install -Dm755 "$B/compositor" "$R/bin/compositor"
install -Dm755 /usr/lib/x86_64-linux-gnu/libwayland-server.so.0 \
    "$R/opt/autoos-gnu/lib/libwayland-server.so.0"
sha256sum "$R/bin/compositor" "$R/opt/autoos-gnu/lib/libwayland-server.so.0"
```

实测构建使用 Ubuntu 22.04 的 Wayland 1.20。来宾沿用冻结的 GNU 动态链接器、libc.so.6 和 libffi.so.8。另行检查原始 GNU 清单，保留新增合成器与服务器库的独立摘要。

## 运行契约

启动者先建立用户独占的 `/tmp/os127-runtime`。合成器与客户端都使用 `XDG_RUNTIME_DIR=/tmp/os127-runtime`、`WAYLAND_DISPLAY=wayland-0` 和 `LD_LIBRARY_PATH=/opt/autoos-gnu/lib`。先执行 `/bin/compositor`，等到日志 `OS127_DISPLAY ready`，再经已安装入口启动应用。该标志只表示监听和输出设备就绪。实际进程、交互和回收仍按 PLAN-142 验证。

- 仅接收一个可见的 xdg_toplevel。客户端通过 wl_shm 提交普通变换、1 倍缩放的 XRGB8888 或 ARGB8888 图像。合成器复制内容，添加服务端标题条和指针，通过 pwrite 送到 800×600×32、行长 3200 的 `/dev/fb0`，再归还缓冲区。内容按原分辨率居中显示，超出 800×574 的部分裁切，按不透明图像处理。
- 从 `/dev/input/event0` 非阻塞轮询鼠标，初始位置 (400, 300)。支持 REL_X、REL_Y、范围 0～32767 的 ABS_X、ABS_Y 和 BTN_LEFT。应用内容区内的输入通过 wl_pointer 转发。在右上角关闭钮按下并松开发送 xdg_toplevel.close，由客户端自行退出。未提供多窗口管理、弹窗、键盘、触摸、任意区域剪裁或硬件加速。
- 串口 `configure` 标记首次协商，`frame` 记录前 11 次提交的对端 PID、UID、缓冲尺寸、内容区原点和关闭钮中心。`button` 记录真实按下与释放。`close` 仅表示已发送关闭请求。`unmapped` 表示撤下显示。窗口验收另需核对 QMP 截图、客户端状态、PID 和 wait 结果。
