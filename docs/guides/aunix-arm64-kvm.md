# Spark 上的 Aunix ARM64 隔离验证

[OS-103](../plans/archive/103-m35-aunix-arm64-kvm-feasibility.md) 的复现入口。实测版本和逐轮记录见计划 §9。以下命令分段运行，任何一段失败都应保存首错并停止依赖它的步骤。

## AACE 使用时机

依据 [M8.5-B 路线](../design/strategy/aace-m85-delivery.md)，M4～M8 的 AACE 研发暂停来宾验收。M8.5-A 通过后才用本指南复建 ARM64 验证环境。OS-103 是当时的可行性结论，后续 [OS-112](../reports/plan-112.md) 已复测多应用。旧版锁、包与排除条件需对新候选逐项核实，不能直接充当 AACE 实测。

## 2026-12-20 实测结论

**可用于有限的 ARM64 应用验证。** Spark 可用 KVM 启动同锁 NixOS 和原版 Aunix 桌面模块。两次新写层均进入 COSMIC 原生 Wayland 会话。未经环境适配的 Counter 不能直接启动，给该进程补两个已有库目录后，首次、重开和第二次冷启均完成输入验证。没有改动 ELF 或系统加载器。实测为 llvmpipe 软件渲染，未验三维加速、长期稳定性或其他应用。建议 S5d 仅用于单应用排查，继续保留 x64 发行验收。

| S5c 成本 | 本机观测 |
|---|---|
| 系统制备 | 最小系统首次缺 bash-static，补齐后 105.39 s。桌面新增下载预估 2169.11 MiB，构建 343.54 s，复用最小系统缓存 |
| 启动与恢复 | 最小来宾三轮到用户态 6.23～7.17 s。桌面两轮到用户态 13.16 / 9.45 s，首次捕获登录界面距进程启动约 19.6 / 16.1 s |
| 资源 | 4 vCPU、8 GiB，桌面 QEMU 峰值 RSS 约 4.00 / 3.38 GiB。基盘逻辑大小 11,040,358,400 B，写层分别分配约 487 / 99 MiB |
| 应用 | 首次、重开、第二次冷启，从第一条 Wayland get_registry 到首个带缓冲区的 commit 分别为 92.402 / 57.806 / 77.059 ms。协议间隔不含进程启动，屏幕呈现另经观察 |

## 2026-12-23 多应用目标交叉制备与 S5b-K 实测补充（PLAN-111）

[PLAN-111](../plans/archive/111-m35-aunix-arm64-first-apps.md)（报告：[plan-111.md](../reports/plan-111.md)，复审：[plan-111-review.md](../reviews/plan-111-review.md)，矩阵：[plan-111-s5bk-matrix.json](../reports/plan-111-s5bk-matrix.json)）在相同锁定 `auto-os-distro@1097f41c` 与 `nixpkgs cd4ea8d57de1` 上扩展出 Spark → Aunix/ARM64 目标编译链路，无需修改全局加载器或来宾内编译：

- **工具链与三方对照**：在私有 Nix `bwrap` 中实现 `os111-target-sdk.json`（`gcc-wrapper-15.3.0`、`glibc-2.42-100`、`openssl-3.6.5`、`wayland-1.25.0`、`libxkbcommon-1.13.1` 等 10 库）。宿主原生 `spark-arm64-dev`（`PT_INTERP=/lib/ld-linux-aarch64.so.1`）仍需进程级 `NIX_LD_LIBRARY_PATH`；目标编译包（`PT_INTERP=/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib/ld-linux-aarch64.so.1`、`DT_RUNPATH` 绑齐 10 库）在两个新写层均直接原生启动，无包装、无手动路径注入；来宾内无 `rustc`/`cargo`（`NO_RUSTC`）。
- **多应用装配与对账**：`scripts/probe_arm64_guest.py`、`scripts/prepare_arm64_guest.py`、`scripts/arm64_private.sh` 支持 `ARM64_GUEST_SCOPE` 与 `--app-bundle-manifest`（严格校验 `PT_INTERP`/架构/摘要/硬链接/侧车/跨应用凭据）；`experiments/aunix-arm64/os111-session.sh` 核验来宾会话、ELF 与 RQ socket；`scripts/reconcile_s5bk.py` 支持 `--expected-tools` 与 `--bundle-manifest` 交叉校验。
- **边界保持不变**：全部验证在隔离 KVM/QEMU COSMIC Wayland 软件渲染（`llvmpipe`）下完成；`result.json` 的 `desktop_interaction: "unverified"` 为 `probe_arm64_guest.py` 自动化探针的静态默认值，真实交互结论以 `os111-session.sh`、`proof-t04-*` 日志与截图为准。本补充**不**宣称正式 Aunix/ARM64 发行，不改变 x86-64 ISO/VMware/安装验收及 OS-099 准入合同。

## 准备与边界

从本案干净的独立复测树运行。P 必须已在本机登记，为当前用户持有的 0700 目录。每个输出名只用一次。发行方只读输入位于 `$P/auto-os-distro`，必须是官方 `auto-stack/auto-os-distro` 的干净检出，固定提交 `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`。只在 P 下导出白名单文件。不要向 Nix 传主检出、用户目录、凭据或临时日志。

```bash
set -euo pipefail
umask 077
P="$HOME/autostack/plan-artifacts/plan-103/auto-os"
export TMPDIR="$P"
D="$P/auto-os-distro"
test "$(git -C "$D" rev-parse HEAD)" = 1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee
test -z "$(git -C "$D" status --porcelain)"
sha256sum "$D"/{flake.nix,flake.lock,profiles/target.nix,installer/target-flake.nix,modules/*.nix}
python3 -B -m unittest discover -s tests -p test_arm64_guest.py -v
probe=(python3 -B scripts/probe_arm64_guest.py)
"${probe[@]}" check --out "$P/tools-01"
```

`check` 记录 QEMU、qemu-img、Nix 版本、程序哈希、虚拟设备和前端。系统工具缺失时上段 check 将非零退出，可转下面的私有流程。缺包先用 `apt-get -s install --no-install-recommends qemu-system-arm qemu-utils qemu-system-gui qemu-efi-aarch64 nix-bin`。补工具先确认授权，禁止改组、系统服务和 Nix 信任。直启不需要写 UEFI 变量。无 Nix 时也可以单独验证已获准的 QEMU。

### 在 Spark 使用本案私有工具

本机无系统级 Nix。下面是已获本案授权的 Ubuntu 24.04 ARM64 路径。依赖系统已有的 bwrap、可用用户命名空间和本机已签名的软件包索引。只在新的、已登记的 P 内制备一次，保留原始索引日期、包版本和独立校验和。实际取包时核 Ubuntu InRelease 的 gpgv 签名和 APT 索引给出的每包 SHA-512，不从不明镜像补件。无需 sudo 或守护进程。

```bash
mkdir -m 700 "$P"/{tools,home,tmp,debs,root-nix}
mkdir -p "$P/root-nix/var/nix"
(
  cd "$P/debs"
  packages=(bash-static nix-bin qemu-system-arm qemu-utils qemu-system-common qemu-system-data
    qemu-system-gui qemu-system-modules-opengl libboost-context1.83.0 libboost-iostreams1.83.0
    libboost-locale1.83.0 libboost-thread1.83.0 libcacard0 libdaxctl1 libjack-jackd2-0
    liblowdown1 libndctl6 libpmem1 libsdl2-2.0-0 libslirp0 liburing2 libusbredirparser1t64
    libvirglrenderer1 libfdt1)
  apt-get --print-uris download "${packages[@]}" > uris
  apt-get download "${packages[@]}"
  awk '$4 ~ /^SHA512:/ {print substr($4,8) "  " $2}' uris > SHA512SUMS
  test "$(wc -l < SHA512SUMS)" -eq "${#packages[@]}"
  sha512sum -c SHA512SUMS
  while read -r hash file; do dpkg-deb -x "$file" "$P/tools"; done < SHA512SUMS
)
probe=(bash scripts/arm64_private.sh)
"${probe[@]}" check --out "$P/private-tools-01"
```

仅在私有命名空间中把 root-nix 映射为 /nix，保持 Nix 构建沙箱，用解包的 bash-static 满足 Ubuntu 的 /bin/sh 映射。运行来宾时宿主侧只读挂载该 store。下面改用 `export F` 和 `nx=(bash scripts/arm64_private.sh nix)` 替代系统 nix 数组，F 必须是 P 的直接子目录。探针使用上述 private 的 probe 数组，桌面参数保持 `run --profile cosmic` 在前。桌面前端需要活动且已解锁的本机 X11 登录，GTK 连接仅供 QEMU 控制台。

## K · 无盘

```bash
"${probe[@]}" kvm --out "$P/k-01"
```

核对 `result.json` 内 argv、QEMU 程序、PID、QMP 全序列和退出码。仅 `virt`、`-accel kvm`、`-cpu host`，4 vCPU、8 GiB，禁止网络、宿主目录和设备透传。客户端通过 Unix 对端凭据绑定本轮子进程，核对随机名称、响应 ID、`present=true`、`enabled=true` 和暂停启动状态。握手 10 秒，退出等待 5 秒。无盘探针只证明创建了受 KVM 加速的实例。不能从设备权限、进程存活或合成测试推断真实加速。

## N · 同锁构建与三次启动

先查其他会话的构建和测试占用。仅在已授权的本机 Nix 环境运行。用 `prepare_arm64_guest.py` 的首次输出保存来源摘要，复核后才在 P 下调用 Nix。再次运行 `--verify` 时要求仍在同一干净提交。锁定 [nixpkgs 的 ext4 构建器](https://github.com/NixOS/nixpkgs/blob/cd4ea8d57de16f4810bc5f14207bac45fbf19f67/nixos/lib/make-ext4-fs.nix)，根盘闭包包含系统 toplevel，镜像内扩容 2 GiB 并执行只读 fsck。默认无宿主 store 映射。

```bash
F="$P/nix-01"
stage=(python3 -B scripts/prepare_arm64_guest.py --out "$F")
"${stage[@]}" >"$P/nix-01.json"
"${stage[@]}" --verify
source_sha=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["source_sha256"])' "$P/nix-01.json")
nx=(nix --extra-experimental-features 'nix-command flakes')
eval_raw() { "${nx[@]}" eval --no-write-lock-file --raw "path:$F#$1"; }
test "$(eval_raw originalTarget)" = x86_64-linux
test "$(eval_raw nixosConfigurations.sparkProbe.pkgs.stdenv.hostPlatform.system)" = aarch64-linux
build=(build --no-link --no-write-lock-file)
attr="path:$F#packages.aarch64-linux.probe"
"${nx[@]}" "${build[@]}" --dry-run "$attr" 2>&1 | tee "$P/probe-dry-01.log"
```

核下载量、构建量、store 和 P 的空间、时间窗口，再执行下一段。为让 N 层独立于桌面求值，完整 flake 展示放在桌面阶段。

```bash
bundle=$("${nx[@]}" "${build[@]}" --print-out-paths "$attr")
"${probe[@]}" run --profile probe --bundle "$bundle" --source-sha256 "$source_sha" --out "$P/boot-01"
"${stage[@]}" --verify
```

只接收单个受管 `/nix/store` 输出，核来源、文件集合和摘要、内核标记、ext4 标签、驱动及根设备。每轮先重复 K，再启动。串口在 180 秒内应给出同一轮随机数、aarch64、对应系统路径、上轮标记、内核与 boot ID。来宾先查 PID 1 ELF 架构和根文件系统，再写标记。检查 `cold`、`reopen`、`fresh` 三个目录的 `serial.log` 和 `qemu.log`。首次和新写层的上轮标记必须为空，第二次必须读到首次的随机数。NixOS 26.05 的 initrd 自带 /dev/vda 挂载项，使用 root=fstab 可避免重复生成 sysroot.mount。三次 boot ID 各异，均要求来宾正常关机、进程回收与原盘哈希不变。逐项核失败服务。

## D · 桌面分层

下列配置已分别通过系统 derivation 求值。sparkProbe、sparkCosmic 已构建并启动，其余三项未构建或运行。

| 配置 | 加入内容 | 核对点 |
|---|---|---|
| sparkProbe | 直启 NixOS，virtio 块设备，串口 | 不含桌面 |
| sparkCosmic | 原样 desktop-cosmic.nix，虚拟显卡、键鼠和临时账户 | COSMIC、greeter、图形、GStreamer、Firefox、nix-ld、PipeWire 的 alsa.support32Bit 保留原值。同锁 PipeWire 模块仅在 x86-64 引入 32 位插件 |
| sparkBranding | 再加 branding.nix、shared 素材和 UPSTREAM.md | greeter 与 settings 补丁、字体、欢迎页及图片 |
| sparkCatalog | 再加 software-baseline.nix、catalog.nix，imageRole 为 target | 依赖同版锁。目录默认平台为 linux-x86_64，VMware 和 SSH 检查不能移作 ARM 已支持的证据 |
| sparkInput | 再加 input-method.nix | Fcitx5 Wayland 前端、拼音、GTK 和 Orca 覆盖 |

只有 probe、cosmic 输出可启动包。后三项用于定位增量求值断点。ARM 不导入 target 整体、vmware-guest、Calamares、x86 引导和 SSH 策略，不复制完整软件清单作为 ARM 发布配置。实际技术断点需要同源正控、单变量复测和独立复核。

```bash
test "$(eval_raw nixosConfigurations.sparkCosmic.pkgs.stdenv.hostPlatform.system)" = aarch64-linux
for cfg in sparkCosmic sparkBranding sparkCatalog sparkInput; do
  eval_raw "nixosConfigurations.$cfg.config.system.build.toplevel.drvPath"
  printf '\n'
done
"${nx[@]}" flake show --no-write-lock-file "path:$F"
attr="path:$F#packages.aarch64-linux.cosmic"
"${nx[@]}" "${build[@]}" --dry-run "$attr" 2>&1 | tee "$P/cosmic-dry-01.log"
```

重新核预算和现场授权，与 UI-277 错峰。有后续可选模块失败时单独记录，只对已经通过自身求值与 dry-run 的配置构建。先在本地 GTK 前端使用基本 virtio 图形，不启用主机 3D 或共享剪贴板。

```bash
bundle=$("${nx[@]}" "${build[@]}" --print-out-paths "$attr")
"${probe[@]}" run --profile cosmic --bundle "$bundle" --source-sha256 "$source_sha" --out "$P/desktop-01"
```

在来宾的 VT8 交互设置 observer 临时口令，返回 VT1 的 greeter 登录。首次分辨率为 640×480 时可在来宾终端核对 `cosmic-randr list` 后运行 `cosmic-randr mode Virtual-1 1280 768`。禁止在宿主切换控制台，使用 QEMU 的发送按键功能。口令不写命令行、日志或截图。也可由本轮私有 console.sock 向已核对 PID、随机名称和 KVM 的同一进程发送 QMP 虚拟按键或截图，避免宿主全局输入。不得记录口令或把按键存入会话日志。用户空间见证出现后有 1200 秒进行操作，最后从来宾正常关机。仅串口就绪时 `desktop_interaction` 仍是 `unverified`。

1. 在来宾终端运行 `os103-session`。核对本轮 nonce、boot ID、系统路径、失败服务、loginctl、cosmic-comp 与 Wayland socket。运行 `lspci -k`、`ls -l /dev/dri` 和 `env -u DISPLAY eglinfo -B`，区分设备可见、实际渲染器和软件回退。
2. 输出本轮可识别的文本，打开第二个窗口。实际操作切焦点、输入、缩放、重绘、关闭、注销、重登。保存脱敏的轮次、窗口归属、登录和首帧时间。黑屏按串口、greeter、合成器、DRM 顺序调查。
3. 必须从真实窗口和操作复核交互。宿主 X11、Weston、仅有 socket 或 CLI 回显都不能签收。

## P · Counter

按 [Counter 制备](../../../auto-ui/docs/guides/counter-iteration.md) 在同组干净依赖上用 checked-a2r 和 spark-arm64-dev 构建。先以该版 maker 执行 `verify`。使用在交件时独立记录的 counter.release.json SHA-256。将原始只读候选保留在 `$P/candidate/{counter,counter.release.json}`。另开全新导出轮次，给上文的 stage 数组追加 `--counter-release-sha256 "$RELEASE_SHA"`，同步更换记录文件名、来源摘要和输出目录。仅复制核验后的原始 ELF。重做对应桌面求值、预算核对和构建。

在来宾终端先验 `sha256sum /etc/os103/counter`、`readelf -hW -lW -dW /etc/os103/counter` 和实际加载器、依赖。缺件先保留原始装载失败。允许仅在实验闭包内对副本做显式适配，记录两份哈希、调整和依赖。禁止改全局加载器。

```bash
env -u DISPLAY -u WAYLAND_SOCKET WAYLAND_DEBUG=client /etc/os103/counter --render-mode independent 2>"$XDG_RUNTIME_DIR/counter-01.log" &
app=$!
# 亲眼确认首帧后再执行
os103-session "$app"
```

### 本版原包失败与进程级适配

本机原始命令两次退出 101，均为 `NoWaylandLib`。只加 Wayland 后，创建键盘时出现 `XKBNotFound`，退出 101。两项均由运行时动态装载，普通 NEEDED 列表不足以判断。下列目录来自本次锁定桌面闭包。只在来宾终端执行。更换锁或版本时应从新闭包核实实际路径。

```bash
w=/nix/store/78mcrrlm8l6bazh1295722kf5hx9f220-wayland-1.25.0/lib
x=/nix/store/mghmimvv6b3g5n2xfcywjyrzgfpk1scp-libxkbcommon-1.13.1/lib
test -r "$w/libwayland-client.so.0" && test -r "$x/libxkbcommon.so.0"
log=$(mktemp "$XDG_RUNTIME_DIR/os103.XXXXXX")
env -u DISPLAY -u WAYLAND_SOCKET WAYLAND_DEBUG=client \
  NIX_LD_LIBRARY_PATH="${NIX_LD_LIBRARY_PATH:?}:$w:$x" \
  /etc/os103/counter --render-mode independent 2>"$log" &
app=$!
# 出现窗口后执行，保留应用与合成器 PID、两端 socket inode 和 ELF 摘要
os103-session "$app"
grep -m1 get_toplevel "$log"
grep -m1 -A2 'attach(wl_buffer' "$log"
# 完成交互并正常关窗后执行
wait "$app"
test ! -e "/proc/$app"
```

逐项确认 xdg_toplevel、应用 PID 与映射库，标签初值 0，点击加号得到 1，按 ↑ 得到 2，Reset 后为 0。关窗核退出，换新日志重开。只保留脱敏协议摘要。记录构建、冷启、登录、首帧、内存、磁盘、恢复和失败重试。保持 x64 的 ISO、VMware、安装与更新回退、OS-099 包准入、真实 ABI、合成器和应用验收。

## 停止与清理

来宾正常关机优先。异常时中断本轮前台脚本，限时请求关机并仅回收本轮子进程。按 `result.json` 复核 PID、挂载、写层、基盘摘要、发行仓 status 和输入哈希。不复用残留目录，不处理其他虚拟机、共享缓存或 Nix 全局垃圾。收尾证据折入计划后，按仓规核验登记和守卫，再清理本案。
