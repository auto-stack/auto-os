# PLAN-127 · 重建 x86_64 根目录

在 Linux 上将 `OS` 指向实施检出，`Z` 指向新的 zCore 检出。目标目录必须尚未创建。脚本只装配文件，SFS 打包和引导单独执行。

```bash
mkdir -p "$Z/rootfs"
bash "$OS/experiments/zcore/stage.sh" "$HOME/plan-125/inputs" \
    "$HOME/plan-125/gnu-replay" "$HOME/os127" "$Z/rootfs/x86_64"
```

前三个参数分别提供下列输入。

1. K-01 的 `SHA256SUMS` 与 `payload/` 七件。检查清单本身和目录重算清单的 SHA-256，再复制到 `/opt/autoos`。按本轮 WSL 参照目录保留七件的 0755 模式，另复制同件 `hello-ac.elf` 到 `/bin`。
2. 冻结 GNU 树的 337 个文件，按原路径与权限安装至根目录。
3. 预编译目录中的 [native/repro](native/README.md) 十一件、[probes/probe](probes/README.md) 和 [launch/launch](launch/README.md)。`probe` 含调试路径，复验使用同一二进制。替换为其他构建会触发整树摘要不符。

脚本先在目标的同级临时目录检查 358 个文件的内容，以及全部路径、类型、权限和空目录。通过后才发布目标。临时目录、原件目录或 GNU 树发现软链接与特殊文件均拒绝。以下命令在输出目录执行，分别复算 `root_sha` 与 `layout_sha`。

```bash
export LC_ALL=C
find . -type f -printf '%P\0' | sort -z | xargs -0 sha256sum -- | sha256sum
find . -mindepth 1 -printf '%y %m %P\0' | sort -z | sha256sum
```

本轮在独立副本上用 `diff -qr --no-dereference` 和排序后的模式清单核对原树。篡改清单、将 Counter 偏移 64 的单字节改为 0、改写 GNU `env.sh`、以 `inspect` 替代 `launch` 均拒绝且未发布目录。重复指定已存在的目标也被拒绝。记录见 WSL `~/os127/stage.log`。
