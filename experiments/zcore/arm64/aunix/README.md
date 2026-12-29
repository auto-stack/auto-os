# PLAN-153 · Aunix ARM64 对照盘

复用 [OS-103 的 NixOS 配置](../../../aunix-arm64/guest.nix)和 [固定发行输入](../../../../docs/guides/aunix-arm64-kvm.md)。从发行仓的干净提交导出白名单，保留桌面模块、内核与根盘生成方式。只在私有导出中将原 guest.nix 命名为 os103.nix，增加 [os153-native 服务](guest.nix)。载荷从独立只读盘加载。此次验证不操作图形会话。

## 制备

在实施树根执行。先按[上层说明](../README.md)制备私有工具和独立的发行仓检出，确保本计划目录为当前用户所有，权限为 0700。以下使用新的目录和日志名，不复用其他任务的 Nix store。

```bash
set -euo pipefail
umask 077
export ARM64_GUEST_SCOPE="$HOME/autostack/plan-artifacts/plan-153/auto-os"
P="$ARM64_GUEST_SCOPE"
B=experiments/zcore/arm64/aunix
test "$(git -C "$P/auto-os-distro" rev-parse HEAD)" = 1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee
test -z "$(git -C "$P/auto-os-distro" status --porcelain)"
F="$P/aunix-src01"
{ time python3 -B "$B/build.py" --export "$F" --dry-run; } >"$P/aunix-dry01.log" 2>&1
grep 'will be' "$P/aunix-dry01.log"
sha256sum "$F"/{flake.lock,source.json,guest.nix}
df -h "$P"
```

dry-run 会将固定的 nixpkgs 导入本计划的私有 store。核对锁、导出、下载量和磁盘空间后，可以单独下载已有的签名缓存。第一次运行预估下载 936 项。缓存已齐时跳过这段。

```bash
awk '/^these [0-9]+ paths will be fetched / {n=$2; next}
     n && /^  \/nix\/store\/[a-z0-9]+-[^/ ]+$/ && !/\.drv$/ {print $1; k++}
     END {exit(!n || n!=k)}' "$P/aunix-dry01.log" >"$P/aunix-fetch01.paths"
nx=(env -i PATH=/usr/bin:/bin HOME="$HOME" ARM64_GUEST_SCOPE="$P" F="$F" bash scripts/arm64_private.sh nix)
"${nx[@]}" show-config | grep -E '^(require-sigs|trusted-public-keys|substituters) ='
{ time "${nx[@]}" copy --option http2 false --option http-connections 10 --option stalled-download-timeout 30 --from https://cache.nixos.org --stdin <"$P/aunix-fetch01.paths"; } >"$P/aunix-fetch01.log" 2>&1
"${nx[@]}" path-info --offline --json --sigs --stdin <"$P/aunix-fetch01.paths" >"$P/aunix-cache.json"
"${nx[@]}" store verify --offline --no-contents --sigs-needed 1 --stdin <"$P/aunix-fetch01.paths" 2>"$P/aunix-sigs.log"
```

按计划复查整机空闲再构建。制备和验收分开执行。

```bash
{ time python3 -B "$B/build.py" --export "$F"; } >"$P/aunix-build01.log" 2>&1
cat "$P/aunix-base.json"
```

构建调用 [私有 Nix 入口](../../../../scripts/arm64_private.sh)，仅向 bwrap 暴露必要系统目录、白名单导出、私有工具、空家目录和独立 store、临时目录。构建前后验证源内容和清单，用 [OS-103 的 validate_bundle](../../../../scripts/probe_arm64_guest.py)复核架构、配置、启动文件和 ext4 标签。aunix-base.json 中的 bundle 是宿主路径，init 是来宾的绝对路径。上层的 `prepare.py payload --out "$P/stage"` 自动调用 payload.py，将 stage/payload 中的两件程序和 marker 写进 16 MiB 的 stage-payload.ext4，执行只读 fsck 和逐件回读。新盘的文件系统元数据可能改变整盘摘要，以本轮冻结原件为准。

## 来宾见证

在新 qcow2 写层上使用原始 root.raw，保留 `root=fstab` 和四核 8 GiB 的 virt 机型。只读第二盘接到 /dev/vdb。使用同一轮的 32 位十六进制随机数作为 `os103.round` 与 `os153`。原服务先写出 OS103 身份行。新增服务核对 PID 1 的架构、根设备、块设备只读状态和挂载选项，再将两件可执行文件的摘要和监督结果送入 PL011。无论监督是否通过，服务结束都请求关机。通过与否由上层离线检查器结合原始串口和 QMP 判断。
