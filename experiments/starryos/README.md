# StarryOS x86_64 对照实验

[PLAN-125](../../docs/plans/125-starryos-x86-64-native-counter.md) 的制品、上游对照和图形来宾分开运行。所有下述构建在隔离目录进行。命令使用 Bash，Python 需要 3.10 以上，截图工具依赖 Pillow。实验会启动全系统 QEMU，不接宿主图形套接字、真实磁盘或网络服务。用新的输出目录保留每轮结果。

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
gcc -std=c11 -Wall -Wextra -Werror -static "$E/autoos-counter/ipc.c" -o "$O/ipc"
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
