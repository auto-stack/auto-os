# StarryOS x86_64 对照实验

[PLAN-125](../../docs/plans/archive/125-starryos-x86-64-native-counter.md) 的制品、上游对照和图形来宾分开运行。所有下述构建在隔离目录进行。命令使用 Bash，Python 需要 3.10 以上，截图工具依赖 Pillow。实验会启动全系统 QEMU，不透传宿主图形套接字或真实磁盘。图形来宾的实际命令行在 `-nic none` 之后还有上游追加的 `virtio-net-pci` 和 `-netdev user`，未验证网络隔离。用新的输出目录保留每轮结果。

## 固定输入

`E` 为本目录的绝对路径，`P` 为 [D06 r05](../../docs/reports/plan-109-freeze.json) 的 d06-pack，`O` 为制备目录。AutoLang 使用 `4e0745ae68`。在该仓运行以下命令，Linux 设置 `ACE_LINUX_ELF_LINKER` 为 GNU 风格 ld.lld 的绝对路径。本次用 Windows dev 构建，制品跨主机按字节复用。

```bash
cargo run --locked -p ace-native --example ace-linux-hello -- \
  crates/native/tests/cases/linux_hello.at "$O/native"
readelf -h -l -d "$O/native/hello-ac.elf"
python3 -B "$E/prepare_inputs.py" --pack-dir "$P" --native "$O/native/hello-ac.elf" \
  --native-sha256 11877c66cd142f0a19acb49972f08d88a4d2d585796fabbd8f09d9cce7348bd8 \
  --out "$O/inputs"
python3 -B "$E/prepare_gnu.py" "$O/gnu-full"
gcc -std=c11 -g -Wall -Wextra -Werror -static "$E/autoos-counter/ipc.c" -o "$O/ipc"
```

`prepare_inputs.py` 校验离线包、展开目录和静态 ELF 后生成七个文件、清单及其 SHA-256。冻结的应用、启动器、RQHost 与包描述不做重链接或重签。GNU 库从已有的 Nix store 按 [清单](prepare_gnu.sha256) 逐项验证并复制，可传 `--store` 指定离线副本。只在客户端进程树加载 GNU 环境。

## Aunix Live 对照

在 Linux 上制备单独的只读数据盘。原生程序不需要运行库，Counter 使用 Live 系统的 nix-ld 和盘内补充库。

```bash
mkdir "$O/media"
cp -R "$O/inputs/." "$O/media/"
cp -R "$O/gnu-full/opt/autoos-gnu/lib" "$O/media/lib"
cp "$O/ipc" "$E"/autoos-counter/{native,verify}.sh "$O/media/"
cp "$E/aunix.sh" "$O/media/a"
truncate -s 384M "$O/probes.img"
mkfs.ext4 -q -L OS125 -d "$O/media" "$O/probes.img"
```

用 r05 Live ISO、私有 OVMF 变量副本、2 vCPU、4 GiB、VirtIO VGA、USB tablet、串口日志和私有 QMP 启动 x86_64 QEMU。附加盘参数为 `-drive if=none,id=probe,format=raw,readonly=on,file=$O/probes.img -device usb-storage,drive=probe`，需 USB 控制器。进入 COSMIC 终端执行 `sudo mount -o ro -L OS125 /mnt`，再依次执行 `bash /mnt/a n`、两次 `bash /mnt/a i`、两次 `bash /mnt/a r`、`bash /mnt/a h`。每种模式首次执行时检查 0、点两次加号、点 Reset、关窗，再开检查初值。最后一条只中断本轮显式宿主。串口保留预检、连接、进程、库映射和退出记录。

## 上游基线

单独检出 [TGOSKits](https://github.com/rcore-os/tgoskits/tree/79fe50912188a2067acfe85d2a0b1c706cb39c96)，按其工具链文件配置 Rust、musl 工具、libclang、e2fsprogs、QEMU 与 OVMF。准备 x86_64 Alpine 镜像、APK 缓存和 UEFI 文件。以下在该检出根目录逐项运行并分别保存双流和退出码。上游入口自行构建内核及装配磁盘，属于集成验证。

```bash
test "$(git rev-parse HEAD)" = 79fe50912188a2067acfe85d2a0b1c706cb39c96
cargo xtask starry app qemu -t qemu/rust-hello --arch x86_64
cargo xtask starry app qemu -t glibc-dynamic-smoke --arch x86_64
cargo xtask starry app qemu -t wayland --arch x86_64
```

本机用脚本包装 qemu-system-x86_64。对未指定 CPU 的来宾追加 `-accel kvm -cpu host`，对 glibc-dynamic-smoke 保留 `-cpu max` 并追加 `-accel kvm`。这要求执行用户已能访问 /dev/kvm。默认软件模拟的引导时间可能超过上游限制。仓内 QEMU 配置不强制宿主具备 KVM。记录实际命令行和固件摘要，勿将上述三个上游结果代作 AutoOS 通过凭据。

## StarryOS 来宾

先复用 Wayland 构建出的 EFI 入口做一次最小来宾验证。`EFI` 指向该次引导的 BOOTX64.EFI，`OVMF` 是含 code.fd、vars.fd 的 x64 目录。`BASE` 指向上游完成 StarryOS 初始化的 Alpine 基础盘 `$TG/target/axbuild/rootfs/rootfs-x86_64-alpine.img`（`TG` 为 TGOSKits 根目录，先跑上游用例）。直接解包的镜像缺少 `/usr/libexec/starry/console`，在此处会被拒绝。下列入口复制基础盘，在副本内只增加原生 ELF 和双流检查脚本，见输出目录的 serial.log。保持 q35 机型，旧 pc 机型缺少 ACPI MCFG。无 KVM 时省略 `--kvm`。开机仅提供独立的串口与 QMP 会话，最长保留 300 秒。分开记录从复制基础盘到提示符就绪的耗时、应用验证及关机耗时，并保存两项退出码。

```bash
python3 -B "$E/boot_native.py" "$EFI" "$OVMF" "$BASE" \
  "$O/inputs/payload/hello-ac.elf" "$O/minimal" --kvm &
boot=$!
# 在另一终端观察 serial.log，出现 root@starry: 后在原终端执行以下两行
time python3 -B "$E/probe_native.py" "$O/minimal"
wait "$boot"
```

原生检查拒绝未就绪的会话。它通过私有管道写串口，核验本次输出中的 ELF 摘要、原始双流和两级退出码，最后通过 QMP 请求关闭该虚拟机。核对完整日志和上述两个命令的结果。

然后在 TGOSKits 根目录执行以下命令。保持检出私有，路径宜短，以满足 Unix socket 路径长度限制。每轮使用全新编号及证据目录。配置用 QMP 读取模拟显示器显存，不连接宿主 Wayland 或 X11。

```bash
set -o pipefail
export OS125_INPUTS="$O/inputs" OS125_GNU="$O/gnu-full" OS125_RUN=first
mkdir -m 700 "$O/$OS125_RUN"
cp -R "$E/autoos-counter" apps/starry/
cargo xtask starry app qemu -t autoos-counter --arch x86_64 2>&1 | tee "$O/$OS125_RUN/serial.log"
```

预装复用上游 Wayland 的 APK 预取。来宾中先检查七件制品、原生双流、双向 IPC 和两种安装入口，随后离线验证 APK 签名并启动 Weston DRM/pixman。标题栏专用的 fc-match 包装只在调用 Alpine 工具时移除 GNU 库路径，单独选择已验证的 Noto 中文字体。每次启动器执行完毕再进入下一次开窗。以 `OS125_OPEN`、`OS125_READY`、`OS125_CLOSED` 为阶段提示。另一个终端使用相同的目录与编号。

预装会核对两个输入树，包含隐藏文件。直接在宿主用 fc-match 扫描暂存字体可能写入 .uuid，若遇到摘要拒绝，在新目录重跑 prepare_gnu.py。请勿把不同轮次的文件混入同一目录。

自动 RQ 的启动器只等待应用。来宾用 supervise.c 的 `PR_SET_CHILD_SUBREAPER` 在启动器退出后接收它留下的子进程，核对 waitpid 返回的宿主 PID 和状态。程序不生成应用、不接管协议、也不向宿主发信号。显式断连用例直接在来宾脚本中启动和等待宿主。检查器对两条路径分别要求退出记录和 PID 消失。直接在无托管的最小 init 会话启动时存在[回收差异](../../docs/plans/DEBTS.md#starryos-qemu-125)。

优先使用逐窗口工具。`OS125_READY` 表示进程就绪。独立窗和自动 RQ 都要先在 QMP 画面看到 0 再执行对应行，首帧可晚于该标记，必要时用下方工具记录移入指针的前后帧。工具会再次检查画面才点击。第一次开窗点击两次加号、复位、正常关闭，重开后检查 0 和关闭。最后一轮由来宾脚本在报告就绪后 5 秒对显式 RQHost 发信号，工具在该轮就绪约 0.5 秒后取图。

```bash
Q="$PWD/target/os125/qmp"
D="$O/$OS125_RUN"
python3 -B "$E/interact.py" "$Q" "$D" independent first
python3 -B "$E/interact.py" "$Q" "$D" independent reopen
python3 -B "$E/interact.py" "$Q" "$D" rq first
python3 -B "$E/interact.py" "$Q" "$D" rq reopen
python3 -B "$E/interact.py" "$Q" "$D" rq interrupt
# 等待 OS125_GUEST_DONE 和 xtask 正常退出
cp "target/os125/$OS125_RUN.deps.sha256" "$D/"
python3 -B "$E/check_results.py" "$D" --run "$OS125_RUN" --negative-controls
```

检查器针对本次固定输入、默认浅色主题、1024×768 屏幕和 480 像素宽的内容区。它从真实首轮画面人工确认的数字条带 SHA-256 判读 0、1、2，并要求可见窗口消失后再重开。显式宿主中断前必须有本轮 `rq-interrupt.png`，晚于自动宿主的 `rq-end.png` 且可见 0。缺失、顺序错误或错误计数会在反例检查中分别重放。移入窗口才触发重绘时会额外保存 pending 和 hover 帧。不同主题、缩放或字体需重新人工比对。检查不能替代对完整串口、画面、进程和套接字的复审。重放时换用新编号和新目录，重新执行 xtask。原始材料在[执行报告](../../docs/reports/plan-125.md)登记。

### 手工定位

下列单步工具供查看画面和追查首败。在独立证据目录取图，以免和完整轮次重名。

```bash
Q="$PWD/target/os125/qmp"
D="$O/manual"
python3 "$E/observe.py" "$Q" "$D/independent-initial.png"
# 从当前帧读取按钮中心，坐标以模拟显示器左上角为原点
python3 "$E/observe.py" "$Q" "$D/independent-plus1.png" --click "$X" "$Y"
python3 "$E/observe.py" "$Q" "$D/independent-plus2.png" --click "$X" "$Y"
python3 "$E/observe.py" "$Q" "$D/independent-reset.png" --click "$RX" "$RY"
```

用窗口关闭按钮正常关闭，重开后按新位置操作。使用 `--move X Y` 可单独记录鼠标移入。任何一次截图或启动失败都保留原记录。
