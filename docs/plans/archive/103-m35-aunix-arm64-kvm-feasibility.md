---
plan_id: PLAN-103
status: archived
feature_name: M3.5 L2 · Spark 上 Aunix ARM64 与 COSMIC 来宾可行性验证
author: [Codex]
created_at: 2026-12-19
updated_at: 2026-12-20
plan_revision: 1
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [release, shell]
current_step: 11
total_steps: 11
---

# [PLAN-103] M3.5 L2 · Spark 上 Aunix ARM64 与 COSMIC 来宾可行性验证

## 0. 变更摘要

**Spark 独立调查，优先级 P1。** 用户批准在 M3.5 做可行性验证，已交付[实测报告](../../reports/plan-103-delivery.md)和[复现入口](../../guides/aunix-arm64-kvm.md)。KVM、NixOS 和原生 COSMIC 可重复启动。原 Counter 需进程级补库，单应用可用，图形为软件渲染。保留 x64 发行与验收。§5～6 为原设计与示意命令，实际运行须用指南的来源摘要参数，最终证据见 §9。

## 1. 目标

- 依次证明 KVM 实际启用、NixOS ARM64 可构建与启动、Aunix 组件可组合、COSMIC 原生会话可交互、真实 ARM64 应用可启动与恢复。
- 分开判断能启动、能用桌面、能做应用验证和是否适合日常使用。用失败对照确认没有软件 CPU 仿真、宿主窗口或旧来宾冒签。
- 不移植 Calamares、正式安装 ISO、全量商店或发布链。不改 Windows VMware、现有 Aunix、X0 隧道、宿主登录或默认系统。无需等 L1、1397、OS-100 或 Windows 在线。

## 2. 架构方案

| 层 | 本机实施内容 | 层间条件 |
|---|---|---|
| K | Spark Linux aarch64 → QEMU virt、host CPU、仅 KVM，私有 QMP | 已创建虚拟机且 QMP 确认加速开启，才计入真实启动 |
| N | 同一锁下的最小 NixOS ARM64 串口来宾 | 记录内核、根系统、启动日志和可执行架构 |
| D | 独立来宾配置导入发行仓桌面模块，virtio GPU、键鼠、本地控制台 | 先验模块来源与实际桌面服务，再验来宾自己的 COSMIC/Wayland |
| P | 同源 ARM64 Counter，来宾闭包内执行 | 区分原始开发包、Nix 适配后的程序与真实依赖，分别核结果和恢复 |

宿主 Weston 与本方案独立。QEMU 显示窗口只承载来宾画面。来宾运行自己的合成器，不桥接宿主 Wayland/X11 socket、共享剪贴板、home、凭据或物理设备。KVM 只加速同架构 CPU，显卡与三维性能需要另测。

## 3. 技术栈

Nix flakes、NixOS、aarch64-linux、QEMU system aarch64、KVM、QMP、virtio-blk、控制台与输入设备、COSMIC、原生 Wayland、A2R。参考 [QEMU Arm virt](https://www.qemu.org/docs/master/system/arm/virt.html)、[虚拟显卡](https://www.qemu.org/docs/master/system/devices/virtio/virtio-gpu.html)、[Nix build](https://nix.dev/manual/nix/latest/command-ref/new-cli/nix3-build)。执行时核对本机版本和支持参数，网络设备默认关闭。

## 4. 需求分析与背景调查

- 主依据为 [L2 路线](../../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#l2)、[设计 83](../../../../auto-lang/docs/design/83-spark-native-linux-and-arm64.md#local-linux)、[发行范围](../../specs/release/m3-release-app-scope.md)、[现有启动规则](../../specs/release/linux-app-launch.md)。保留 OS-099 的 x86 拒绝边界，禁止把 ARM 产物做成 x64 假包。
- 2026-12-19 主机只读快照为 aarch64、内核 6.11.0-1014-nvidia、当前账户可读写 /dev/kvm，PATH 未见 nix 或 qemu-system-aarch64，常用兄弟目录未见发行仓。此观察未证明任何来宾能启动。Windows 的发行仓参考位置为 `E:/AutoOS/src/auto-os-distro`，不得把该路径写死为 Spark 输入。
- 仓内 `flake.nix` 与 `installer/target-flake.nix` 固定 x86_64-linux。`profiles/target.nix` 引入 desktop-cosmic、branding、vmware-guest、software-baseline、input-method，含服务、用户与启动策略。`modules/desktop-cosmic.nix` 启用 cosmic-greeter、COSMIC、硬件图形及 PipeWire 32 位兼容。逐项验证 ARM 支持，禁止机械替换架构字符串或照搬 VMware、x86 软件清单与安装器。
- 在 Spark 的 auto-os main 核已取得 OS-103 r1。唯一实施树 `/home/zpm/.codex/worktrees/os-103/auto-os`、`plan-103-dev`。发行仓只读使用获准的同版检出，记录取得方式、完整提交、锁及模块摘要。无来源先交发行负责人，不从别处下载相似映像冒签。与 OS-100 分开，禁止同改发行 flake。按[执行指南](../../../../auto-lang/docs/guides/m35-spark-execution.md)登记仓外本案专用绝对目录 P、许可范围和清理人。禁止在树内放链接、磁盘、构建结果、截图或日志。

## 5. 详细设计

### 5.1 开工与隔离

在 Spark 本地 Bash 运行。P 为已登记的私有新目录，DISTRO 为本机干净的发行检出。优先复用现有工具，检查实际组权限、版本和可用磁盘。管理员授权之前只做环境调查、安装模拟及不依赖工具的工作。

```bash
uname -m
uname -r
stat -Lc '%F %a %G' /dev/kvm
test -r /dev/kvm && test -w /dev/kvm
df -h "$P"
free -h
command -v qemu-system-aarch64 qemu-img nix
apt-cache policy qemu-system-arm qemu-system-gui qemu-utils qemu-efi-aarch64
git -C "$DISTRO" status -sb
git -C "$DISTRO" rev-parse HEAD
sha256sum "$DISTRO/flake.nix" "$DISTRO/flake.lock" "$DISTRO/modules/desktop-cosmic.nix"
```

优先用已授权本地 Nix 环境。缺 QEMU 先用 apt-get -s 检查发行源包与依赖差额。缺 Nix 先查是否已有受管环境未进 PATH。需新装系统工具、守护进程、修改组或改变 Nix 信任设置时列明动作、回退、磁盘与负责人，按授权执行。禁止自行放宽 KVM 权限或执行未核验远程脚本。Nix 下载、构建量先 dry-run，记录实际预算和其他 Agent 的重负载时段。不得全局清理共享缓存。

### 5.2 先证实加速，再构建桌面

1. 拟增 `scripts/probe_arm64_guest.py`、`tests/test_arm64_guest.py` 和 `docs/guides/aunix-arm64-kvm.md`。支持独立检查、可审计的参数清单、启动、带截止的 QMP 取证、停止与汇总。只启动本案进程，限制私有路径，核同属主和随机轮次，遇既有 socket、磁盘或越界输入拒绝。任何清理只针对本轮登记对象。
2. 检查 `qemu-system-aarch64 -accel help`、`-machine help`、`-device help`、`-display help`。使用 `-machine virt -accel kvm -cpu host -S -display none -nodefaults -nic none -qmp unix:$P/qmp.sock,server=on,wait=off` 作无盘受控探针，启动前检查 Unix socket 路径长度。读取 greeting，按顺序发 qmp_capabilities、query-kvm、query-status，关联响应 ID，核 present 与 enabled 都为真，退出并核进程回收。实际来宾每轮重复查询。用 synthetic 禁用结果验证判据，禁止自动回退 TCG。
3. 拟增 `experiments/aunix-arm64/` 下的最小 NixOS 模块和参数化构建入口。只读复用被锁定的 nixpkgs，先查根输出和 import 关系。可将所需受控文件按 Git 提交导出到 P 下独立目录，加入本案实验入口，复制前后逐文件核摘要。由独立实验输出提供 `nixosConfigurations.sparkProbe`、`nixosConfigurations.sparkCosmic` 及各自可启动产物。禁止把工作树脏文件、外部链接和整个用户目录送进 Nix store。
4. 最小来宾先选直启 Linux 内核、匹配 initrd、独立根盘和串口，记录 root 设备、console=ttyAMA0、init 与内核命令行。若需 UEFI，核实 ARM 固件，代码只读，变量用每轮独立副本。不使用宿主物理磁盘、不写默认引导项。启动前检查 virtio 驱动、根文件系统、Nix 闭包和磁盘格式，屏蔽自动共享目录、宿主 store 及网络。拒绝依赖宿主共享才能成功却称独立启动的配置。
5. 初始可用 4 vCPU、8 GiB 内存，在资源预约内调整。显式设置启动和停止截止，记录实际值。只对只读基盘建立独立写层，核真实 backing 路径与格式。先确认来宾串口到达用户态，再启桌面。关机优先来宾正常关闭，超时保存首错后仅终止本案实例。重开后验证旧基盘摘要未变。

### 5.3 从 NixOS 到 Aunix

- 最小 NixOS 正控通过后，使用同一锁和 KVM 参数逐层组合。引用真实 `modules/desktop-cosmic.nix`，依次识别 branding、软件基线和输入法的依赖。逐模块记录原样、实验覆盖、缺包、禁用和理由。另列 vmware-guest、安装器、32 位依赖、x86 固件的排除影响。先保存真实错误，再做仅限实验配置的最小调整。若只跑通通用 NixOS，不能宣称 Aunix 已支持。
- 保持隔离测试账户，凭据仅在临时环境安全注入，不能写到仓库、参数或公共 Nix store。使用本地虚拟显卡 `virtio-gpu-pci`、虚拟键鼠与可用显示前端。先验证基本显示，再按能力单独测试加速。记录 DRM、Mesa、实际渲染器和软件回退。不能只凭能显示画面判定 GPU 加速。黑屏时区分串口服务、greeter、合成器、设备和驱动。
- 在来宾核 `uname -m`、`readlink -f /run/current-system`、`systemctl --failed`、`loginctl show-session "$XDG_SESSION_ID" -p Type -p Desktop -p Active`。核 cosmic-comp、真实 Wayland socket、窗口所属 PID 和渲染进程。使用来宾终端执行带已知字符串的命令，打开第二个窗口并切焦点，调整大小、关窗、注销再登录。只有控制台画面或 SSH 不足以证明互动。
- 使用 [UI-271](../../../../auto-ui/docs/plans/archive/271-m35-spark-a2r-native-package.md) 与 [Counter 生成法](../../../../auto-ui/docs/guides/counter-iteration.md) 的 `spark-arm64-dev`。先验外部摘要、ELF、PT_INTERP 与 NEEDED。Ubuntu 动态 ELF 在 NixOS 若缺加载器，保留原始失败，在实验闭包内重建或对副本显式适配，记录新旧哈希、依赖和工具。通过只读镜像或构建时输入交件，不改系统加载器。确认客户端清除 DISPLAY 后真实建窗，初值 0、点击 + 后 1、↑ 后 2、重置 0，重开再验。不能用 x64 工件、换标签或仅在宿主运行计数。

### 规范增量

本案只做隔离可行性调查，不改变启动协议、支持目标和发行规范，故无 SD 项。正式接入需另行批准。交付时更新 L2 路线、实验指南与 §9 的结论、实测成本、限制和责任人。

## 6. 测试设计

以下是待实现入口的验收命令。先登记工具版本和受控实验 flake 的绝对路径 F。按实际输出名在 §9 给出可复制命令，不能把示意属性当已存在。Nix 不创建 result 链接。只读成品留在受管 store，导出的磁盘副本、写层、QMP 和运行记录放 P。若使用 nix-command/flakes，按本机已批准的临时参数启用，禁止改全局配置。

```bash
python3 -B -m unittest discover -s tests -p 'test_arm64_guest.py' -v
python3 -B scripts/probe_arm64_guest.py check --out "$P/check"
nix flake show --no-write-lock-file "path:$F"
nix eval --raw --no-write-lock-file "path:$F#nixosConfigurations.sparkProbe.pkgs.stdenv.hostPlatform.system"
nix build --no-link --no-write-lock-file --dry-run "path:$F#packages.aarch64-linux.probe"
probe="$(nix build --no-link --no-write-lock-file --print-out-paths "path:$F#packages.aarch64-linux.probe")"
python3 -B scripts/probe_arm64_guest.py run --profile probe --bundle "$probe" --out "$P/boot-01"
nix build --no-link --no-write-lock-file --dry-run "path:$F#packages.aarch64-linux.cosmic"
cosmic="$(nix build --no-link --no-write-lock-file --print-out-paths "path:$F#packages.aarch64-linux.cosmic")"
python3 -B scripts/probe_arm64_guest.py run --profile cosmic --bundle "$cosmic" --out "$P/desktop-01"
```

每条命令成功后才继续。两个包各输出一个闭包入口，内含内核、initrd、根盘、命令行和来源清单或对应的固件启动资料。run 验证唯一输出、清单、机器类型和所有真实路径。只读输入允许来自该轮引用的受管闭包，所有写入限定本轮私有目录。重复开机按 §5.2 保留或更换写层，逐轮记录父盘。不要解析或执行包内任意脚本。

| 检查 | 实测与失败对照 |
|---|---|
| V-01 | 固定源、锁、主机、权限和容量。篡改副本摘要、错架构、越界路径和重复 socket 应在使用前拒绝 |
| V-02 | 核无盘和来宾的 QMP。缺 enabled、返回 false、假就绪、进程退出或超时不算 KVM。不能以 /dev/kvm 存在代签 |
| V-03 | 同锁最小系统与桌面分别 eval、build，核 aarch64-linux、闭包、模块清单及输出，重新核原发行仓 x64 输出和锁未变 |
| V-04 | 最小系统真实启动、进入用户空间、正常关机与重启。撤掉必要输入的隔离副本要能定位失败，原基盘仍可用 |
| V-05 | 实测 COSMIC 登录、两个可识别窗口、焦点、输入、重绘和重登。仅串口、X11 客户端或 Weston 记录必须拒绝为 COSMIC 证据 |
| V-06 | Counter 独立窗口与输入。错包和缺依赖样本先拒绝，核实际 PID、架构、库和协议。冷启与重开各留记录 |
| V-07 | 独立写层写入无敏感标记，正常重启应保留，换全新写层后应消失。核基盘哈希、残留进程、挂载和 PID。无有效 KVM 记录的成功样例不得签收 |
| V-08 | 汇总准备、构建、启动至登录、首帧、重开、内存、磁盘、设备与失败重试。逐项给出原始工作量和观察，不能将模拟或未执行记为真机通过 |

## 7. 验收标准

- AC-01 · work · V-01、02 核验输入、工具和真实 KVM。K 层出现可复现技术失败时也可按下述否定路径调查。环境未获授权、临时不可用、缺资料属于受阻，不能判定技术不可行。
- AC-02 · work · V-03～05 分层提供构建、引导、桌面证据。遇确定性技术断点，按下述否定路径独立复现后可交受限结论。
- AC-03 · work · V-06～08 独立核应用、恢复、成本和判定。完整可用必须通过 K、N、D、P 与重复启动。仅桌面通过则限定桌面，应用路径未通过不得推荐替代应用验证。
- AC-04 · review · 核第一处断点或完整成功链、真实目标、反控与原 x64 不变。对照模块和依赖，独立复算结论。
- AC-05 · merge · 冻结试验入口和版本，交限制与复现步骤、真实运行记录及回退说明，归档并核清理。

**否定路径**　有可重现的技术失败时，保留同源最小命令、首错、相邻正控、单变量复测和独立复核。按实际可达层给受限或不可行结论。受阻下游逐项标明“不可达”及原因，任务记录该判定，不能算测试通过。无授权、暂缺软件源、时间不足、无人开桌面均保留待验。真实失败仅限制本条路径，原发行计划照常推进。

## 8. 执行步骤

- [✅] T-01 · work · 核主检出、专树、P、发行输入、同版桌面模块及授权，登记实验范围与预算。V-01 / AC-01。
- [✅] T-02 · work · 接 T-01，盘点 Nix、KVM、QEMU 和固件。模拟安装差额，获准后补缺，保留环境记录。V-01 / AC-01。
- [✅] T-03 · work · 接 T-02 实现最小 QMP 探针、错误响应与超时测试，先无盘确认 K。V-02 / AC-01。
- [✅] T-04 · work · 接 T-01、02，独立实验入口导入同锁 nixpkgs，核 ARM/x64 输出与模块差异，评估开销。V-03 / AC-02。
- [✅] T-05 · work · 接 T-03、04，构建最小系统，串口实启动、正常关机再启动。V-04 / AC-02。
- [✅] T-06 · work · 接 T-05 导入真实 Aunix 模块，比较失败与最小适配，提交逐模块表和可复现参数。V-03、05 / AC-02。
- [✅] T-07 · work · 接 T-06 在已授权桌面验真实登录、两个窗口、重绘和输入，记录渲染器与恢复。V-05 / AC-02。
- [✅] T-08 · work · 接 T-07，核真实 Counter 输入、装载与坏包，重复开机、换写层并核旧环境。V-06、07 / AC-03。
- [✅] T-09 · work · 接 T-03～08，逐层填成功、受限或技术断点，补 §9 与指南，向 S5c/d 交成本、适用范围和 x64 必验集合。V-08 / AC-03。
- [✅] T-10 · review · 独立抽验成功链或最小反例，检查否定路径、假阳性、原发行不变及未验项。AC-04。
- [✅] T-11 · merge · 接通过复审，复核冻结后差额和指南，回填 L2，折叠证据，核守卫后清理本案磁盘、目录、进程与专树。AC-05。

## 9. 复审记录

2026-12-19 · stage: new · PLAN-103 r1 · outcome: pass · next: work / T-01。用户批准设计 83 §5、联合路线 r16 L2 的规划。当前 K/N/D/P 都未实跑。按每轮记录来源、命令、哈希、实际值、首败、复测、排除、资源和恢复。只保留脱敏摘要。

### 2026-12-19 · work · r1 · T-01/02 在途

用户已分派本会话负责 OS-103。主检出 auto-os/main，唯一实施树 `/home/zpm/.codex/worktrees/os-103/auto-os`，`plan-103-dev`，基线 `4f76447db205961a33b8bf424a4ef50d4ca39e4e`。主检出只改本计划。已在共享 .retention/policy.json 登记 `P=/home/zpm/autostack/plan-artifacts/plan-103/auto-os`（0700，OS-103 / Codex 持有并负责收尾）。只读发行输入，仅隔离 ARM64 试验。每轮拟 4 vCPU / 8 GiB，重构建与真窗先查占用并与 UI-277 错峰。禁改原虚拟机和发行目标，尚无系统安装、改组、服务或信任配置授权。无盘 QMP、来宾和应用尚未验证。

### T-01 · V-01 输入已核，T-02/03 · V-01/02 部分实施

- 发行仓只读来源为官方私有 `git@github.com:auto-stack/auto-os-distro.git` main，经 ls-remote、独立 clone、核无链接、detached 到 `1097f41c9e59e8c49e41d030a8c1f87c7cd2d1ee`（包含 OS-097 的 d9c4104），位置 `$P/auto-os-distro`，status 干净。flake.nix SHA-256 `f3f05634382076d9ab8735a59f75f3207c0604e444a839d99a16740b8a064317`，flake.lock `aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba`，modules/desktop-cosmic.nix `72ffa04ee1f41c405c43a5f33814f69b41b0862e24b1ff1b7b7d1c1c5b353ef8`。锁为 NixOS 26.05.12297.cd4ea8d57de1 tarball，HEAD 200 / 40,077,252 字节，未凭 HTTP 推定 NAR 校验。根及安装目标仍写 x86_64-linux。
- Spark DMI NVIDIA_DGX_Spark，Ubuntu 24.04.3 LTS，aarch64，6.11.0-1014-nvidia，页 4096，20 CPU，内存 121 GiB、可用 54 GiB，P 盘可用约 3.1 TiB。/dev/kvm 字符设备 10:232、0660 root:kvm，当前用户凭 ACL 读写，KVM_GET_API_VERSION=12。尚无实际 KVM 虚拟机证据。
- `apt-get -s install --no-install-recommends`，qemu-system-arm + qemu-utils 为 12 新增、1 升级，新增及升级包总下载 32,439,816 B。再含 qemu-system-gui、qemu-efi-aarch64、nix-bin 为 23 新增、4 升级，总下载 43,127,094 B、候选包 Installed-Size 合计 606,437 KiB（非净增量）。候选 QEMU 8.2.2+ds-0ubuntu1.20、EFI 2024.02-2ubuntu0.10、Nix 2.18.1+dfsg-1ubuntu5。无现有 /nix、受管 Nix、QEMU 或 AAVMF，直启不要求 EFI。不做系统升级。已请求仅 P 内校验解包和本案私有运行许可（工具预算 <1 GiB，收尾删除，不设守护进程）。实际 Nix 下载和构建预算待 dry-run。
- 实施提交 `98b91d41f72418c62ad30a5b1ecb54fef1fb30e9`。在专树运行 `python3 -B scripts/probe_arm64_guest.py check --out "$P/check-01"` 返回 1，首缺 qemu-system-aarch64、qemu-img、nix。Python 3.12.3 进程级合成 QMP 与隔离反控 9/9，发现 0.022178 s、运行含清理 0.665872 s，最长 0.302276 s。仅验证探针，不计 K 层通过。

### 2026-12-20 · work · r1 · T-03～08 独立准备

- 实施树 `2a0e43971054da187c63062cbce39a313301c37e` 已有受控导出和 Nix 实验入口，初始 34 份逐文件复核通过。第二套副本只向 desktop-cosmic.nix 加一行，`--verify` 以 `export differs from committed inputs` 退出 1，原副本复验 0。后续 `12a7decac79696a5c0fbde128fc5062dc33df599` 加入来宾会话工具，35 份复核一致，source.json SHA-256 `a2c5ae836791d468a2e6b47c27649e48c6aff6e7c11573618db93345e561129d`。变更 HEAD 后重新导出，每次仅在干净实施树运行。
- `87162c6579aa058aff38b65bd6c089aa1b60c5b1` 新增 `docs/guides/aunix-arm64-kvm.md`。7 段 Bash 语法和两条本地引用核对 0.007631 s。原样保留 desktop-cosmic 的 PipeWire 32 位设置，按 sparkCosmic → sparkBranding → sparkCatalog → sparkInput 定位，catalog 默认 linux-x86_64，ARM 不引入 vmware-guest、SSH、安装器或 x86 引导。原 x64 另经 originalTarget 复核。仅静态，未取得 Nix 求值、预算或成品。
- V-04/07 的 run 模式每次握手后才 cont，180 s 串口引导，核来宾当前系统、PID 1 架构、随机轮次及启动 ID。probe 在本进程内执行冷启、同写层重开和新写层复验。V-05/06 必须另验登录和交互。来宾 `os103-session` 在本机宿主运行被拒（退出 1）。同用户 Unix socket 实验见客户端两端名称均可能为星号，按反向 inode 对和两端 PID 核，1 正 3 反（错客户端、服务端、路径）符合预期，合计 0.065669 s。合成测试和宿主反控均不签真实来宾。
- V-06 独立准备。专树组 `/home/zpm/.codex/worktrees/os-103` 下四个只读 detached 依赖已关联，auto-ui `d6eb4009c7b59672497abebba3d838d911bd91bd`，auto-lang `b37be3aee700c3504cc6db56917f8edcf0eb100d`，auto-down `48cd962fbd4ada8bdc9411ceaf1e5cdd125aace9`，auto-web `10db13179af1f1cf35ba9f5ca7d05bd9e37082f0`。rustc 1.100.1，UI Cargo.lock `af65e4d8f71a549c0afe112db88eb345ac0b3ea06702ff13a69a6b58ccec5f14`。实包显式制备与单测分离，错开 Lang-1391、1398 和 UI-277 已占用的构建时段，00:04:59 起末轮等待约 19 s，00:05:18 开始离线 -j5 构建 dev maker，用时 106.16 s，含 emit、metadata 与锁检查总 106.70 s。按 UI 指南选原始 002-counter、checked-a2r、spark-arm64-dev。生成锁只新增 a2r_biz 和 autonix-counter。未启动任何真窗。

### 2026-12-20 · stage: work · PLAN-103 r1 · outcome: blocked · next: T-02

实施 `plan-103-dev` @ `87162c6579aa058aff38b65bd6c089aa1b60c5b1`，T-01 已核，T-02～09 有下列分项证据，尚未完成 AC-01～03。T-10/11 保留。实施树、四个依赖和只读发行检出复核干净。主检出仅改本计划。所有材料仍在登记的 P，约 8.3 GiB，其中可删除的 dev/native 构建缓存约 5.9/2.2 GiB，合并收尾由 OS-103 一并清理。

**V-06 真实样本的制备与反控**

- 在同组 auto-ui 根用 `cargo build --offline --locked -j5 -p auto-ui-tools --features linux-x11 --bin emit-aunix-a2r-app`，CARGO_TARGET_DIR 为 `$P/dev`。maker SHA-256 `0013dc8c1d975786e334ce00c15e3baaa7be994c093075b53f9d744a0bcb0357`。按 [Counter 指南](../../../../auto-ui/docs/guides/counter-iteration.md) §3，直接读干净原版 examples/ui/002-counter，额外指定 `--emitter checked-a2r`。source `c1f155e256dc26a52322994d558421a71bf7d73378aaad137aeaf8d7b1780470`、a2r_lib_rs `3d8dd2bca09dedd1e45eb642a33d738a945d25c989d2959a8dc4c6fe8e01b678`、gen/Cargo.lock `5e3f6c5bd587117d7fcab876cbd8e0923a91b504264a5053420b157cf1347ee1`。
- 00:07:09 查到 UI-277 建测，首轮等待约 54 s 后仍忙，00:08:13 复核空档启动。仅实包采用 `cargo build --offline --locked --release -j5 --manifest-path "$P/gen/Cargo.toml" --target aarch64-unknown-linux-gnu --target-dir "$P/native" --bin autonix-counter --message-format=json`，219.99 s，含核唯一 executable、readelf、finalize、verify 总 228.50 s，退出 0。构建启动后曾见其他案开始小组测试，未干预。maker 依赖 22 个 Cargo 汇总项共报 1120 条警告，release JSON 有 496 条 warning，含生成 a2r_biz 101（含 21 条 static_mut_refs）、autonix-counter 10（9 命名、1 function_casts_as_integer），其余为依赖。未修改或抑制生成器和依赖告警，归语言/UI 上游，未作运行安全结论。
- `$P/candidate` 为只读交件，counter.release.json SHA-256 `b350dcad0957e2fb2a08cd3cda77c5b81c2a0688dcaa2530e3a74095b0746d12`。ELF 63,447,880 B，`d5d22101e8285b92a9debf34d87a7cf8622986a59a45915df2445e70227ad9ea`，manifest `31755182baff4484ff2eec46c6d2bde06497b36485f769e8917fef5d2522a8bb`。AArch64，PT_INTERP=/lib/ld-linux-aarch64.so.1，NEEDED 为 libssl.so.3、libcrypto.so.3、libgcc_s.so.1、libm.so.6、libc.so.6、ld-linux-aarch64.so.1。指定 aunix-x86_64 的 maker verify 以 unsupported arch aarch64 退出 1。隔离副本对照共 0.802986 s，原件接收，外部错摘要拒绝，分别改 e_machine、解释器和 libc 名且重算内部摘要后三次拒绝，原件复验通过。仅静态验证，未验证 NixOS 库解析、装载或窗口。
- 运行 `python3 -B scripts/prepare_arm64_guest.py --out "$P/nix-01"` 再加 `--verify`。35 个文件，source.json SHA-256 `cd253684a8a8e267eb6261dd47d5251179abd297f0aa44c43e840e0c6ad108cd`。换 `--out "$P/nix-counter-01" --counter-release-sha256 "$RELEASE_SHA"`（上一条交件摘要），36 个文件，`b2f594131aeb0b193bb3f6a40a260e287a2bbbfa56a4c4415903baf24c84fda7`，导出/复验 0.29/0.28 s，ELF 摘要不变。

**V-01/02/04/06/07 定向反控**

占用复核无竞争任务，等待 0 s。Python 3.12.3，`python3 -B -m unittest discover -s tests -p 'test_arm64_guest.py' -v` 17/17，排除和跳过 0，测试 0.779 s，整命令 0.85 s。按同一 discover 计时重放，0 编译，发现 0.024385483 s、测试含 setup/子进程/回收 0.748136459 s，清理不单列，合计 0.772521942 s，进程墙钟 0.80 s。各项均通过且 ≤10 s。未启动 QEMU，模拟子进程不计 K/N/D/P 实测。

| 用例 | 断言 | 秒 |
|---|---|---:|
| `test_arm64_guest.Bundle.test_corrupt_or_removed` | 镜像篡改与缺 initrd | 0.001768892 |
| `test_arm64_guest.Bundle.test_foreign_overlay` | 错误父盘、格式或大小 | 0.000912261 |
| `test_arm64_guest.Bundle.test_old_serial_or_host` | 重复串口、旧轮、错架构或宿主 | 0.000392355 |
| `test_arm64_guest.Bundle.test_pinned_output` | 来源、配置、架构和驱动绑定 | 0.003223716 |
| `test_arm64_guest.Bundle.test_reopen_then_replace` | 仅第二轮复用、第三轮换层 | 0.000818102 |
| `test_arm64_guest.Export.test_changed_or_unexpected_inputs` | 导出内容篡改与多余文件 | 0.000904165 |
| `test_arm64_guest.Export.test_counter_binding` | 架构、摘要、解释器和 NEEDED | 0.000936326 |
| `test_arm64_guest.Handshake.test_guest_shutdown_and_kvm` | 来宾主动关机与禁用 KVM | 0.099821661 |
| `test_arm64_guest.Handshake.test_misleading_ready` | 伪握手、错 ID、错轮、退出 | 0.164748873 |
| `test_arm64_guest.Handshake.test_no_fallback` | present/enabled 严格布尔判断 | 0.135347902 |
| `test_arm64_guest.Handshake.test_order_and_quit` | QMP 顺序、事件与退出 | 0.033184915 |
| `test_arm64_guest.Handshake.test_other_process` | 拒绝别的 PID | 0.000249458 |
| `test_arm64_guest.Handshake.test_stalled_peer` | 截止与回收 | 0.304788372 |
| `test_arm64_guest.Paths.test_headless_isolation` | 仅 KVM、无盘断网 | 0.000216722 |
| `test_arm64_guest.Paths.test_open_scope` | 非私有目录 | 0.000162673 |
| `test_arm64_guest.Paths.test_reuse_and_escape` | 复用和越界路径 | 0.000201536 |
| `test_arm64_guest.Paths.test_stale_socket` | 既有 socket | 0.000184593 |

**下一步与 S5c/d 边界**

K 受环境阻断，§5.1 所需补工具授权待答复。无盘、Nix 求值和实际构建、串口重启、独立写层持久性、COSMIC 登录/焦点/重绘/注销、实际 DRM 和 Counter 0→1→2→0、应用重开、来宾成本均未测。尚无可复现技术失败，不走否定路径。未更改系统包、权限、守护进程、Nix 配置、网络、原虚拟机或发行仓。环境负责人确认私有工具方案后，先复核 APT 索引与 hash、重跑 check 和 kvm，核 K 再按实施树指南对已导出输入 dry-run。未批准扩面不做系统级安装。ARM 目前不承接 x64 发行、安装/更新/回退、VMware、包 ABI 和真实桌面应用验收，不据静态结果改变路线。

### 2026-12-20 · work 恢复 · T-02、03 已实测 · V-01/02 · AC-01

- 本轮用户已批准本案私有目录内校验、解包、使用 QEMU、Nix 和必要依赖。仍禁止 sudo、改系统配置。复核主检出 c2ef274，后续 53eeab6 仅涉及 OS-100，实施树 87162c6 与 P 登记未变。对照 OS-100 Windows H1（origin/main 6874d50），发行提交、tree d4476ae0f4e170da45a0bb14ce4f9813a51b3911、锁和 flake 一致。
- `gpgv --keyring /usr/share/keyrings/ubuntu-archive-keyring.gpg` 验证主源 noble、updates、security 的 InRelease 三份，`apt-get --print-uris download` 取签名索引长度和 SHA-512（初始按 SHA-256 预期拒绝，改用实际 SHA-512）。原模拟清单去掉 qemu-user-static、EFI、bash-static、libwww-curl-perl，23/23 从本机所配 Ubuntu 镜像下载核验后 `dpkg-deb -x` 到 P/tools，约 21 MiB 包、109 MiB 解包。不执行安装脚本。直启不使用 EFI。
- `. "$P/env"` 仅在本案 Bash 子进程导出 PATH、LD_LIBRARY_PATH、QEMU_MODULE_DIR 等。初次改 HOME 触发输出目录拒绝 2，保留探针原 HOME，Nix 单独用私有 HOME。check-02 退出 0，QEMU 8.2.2 的 virt、KVM、GTK、virtio 块/显卡/键盘/平板设备均可列出。QEMU SHA-256 `819ec1020c52a5a951f22d3c9ef5bdddef7c0dd61c589dc0fc8edb2ba311bbb2`、qemu-img `a264dc2fcce08f2ac88bc62756c91421619eb5980c02efe30a32cc3a239752ea`，Nix 2.18.1 `65e2c7e929ed43db5398fd7eeb10075ab381c479aa63abee9410dbc62c30d981`。
- `python3 -B scripts/probe_arm64_guest.py kvm --out "$P/k-01"` 退出 0，真实 QEMU PID 3481034，4 vCPU / 8 GiB，QMP 握手 0.033128 s，query-kvm present=true、enabled=true，prelaunch、running=false，名称与对端绑定。QMP quit，退出 0，整轮 0.063113 s，PID 已回收。无盘 K 通过。
- Nix 用本机 bwrap 在私有挂载命名空间内映射 P/root-nix 到 /nix，宿主无 /nix。直接只读绑定 / 时无法建挂载点，改为只读绑定所需系统目录。首次自动选择私有 chroot store，进程结束后在同一 P 内将该 store 移到 root-nix 再核。未改信任或启动服务。按指南对 35 文件导出求值，originalTarget=x86_64-linux、sparkProbe=aarch64-linux。V-03 最小系统 dry-run 8.38 s，257 derivations 待建、429 paths 待取，下载 514.88 MiB、展开 1577.86 MiB，P 所在盘可用约 3.1 TiB。01:15:16 确认无竞争构建后启动 2 jobs、每项 3 cores。

### 2026-12-20 · T-04/05 · V-03/04/07 通过，T-06 求值完成

- 首轮 `nix build --no-link --print-out-paths --no-write-lock-file path:$P/nix-01#packages.aarch64-linux.probe` 21.91 s 退出 1，Ubuntu 的 Nix 沙箱需要 /usr/bin/bash-static。按 T-02 的同源 SHA-512 校验补解第 24 包 bash-static，仅给进程传 `--option sandbox-paths "/bin/sh=$P/tools/usr/bin/bash-static"`，沙箱仍开启。重试 105.39 s 退出 0。唯一输出 `/nix/store/lsc8dfxid57b7wqr067nkcrbgijhhi6p-os103-probe`。ARM64 4K Image SHA-256 `d59c8ebfccdcf07d7465c4dcaad9d1949d09a83f3c8cf71d58c389a96f852843`、Zstd initrd `43f7b092ce9098ffe3d1d19e393ecea16d453477feada7d04f191bc3bddbcec5`，ext4 基盘 `b9aabd4d36005d42d4a0c89ab968fba58502c8953286779fca4fdcf1504337a4`。
- `$P/guest probe "$(cat "$P/logs/build-02.out")" cd253684a8a8e267eb6261dd47d5251179abd297f0aa44c43e840e0c6ad108cd boot-01` 在独立挂载命名空间内以只读 /nix 调用指南 run。三轮 28.59 s，虽均进入用户态并正常退出，但串口每轮有 sysroot.mount 重复、systemd-fstab-generator 退出 1。核 initrd fstab 已含 /dev/vda，生成的 kernel-params 为 root=fstab。实施 `be0a372` 按此去掉重复设备声明，同一包和原盘换 boot-02 重放 30.08 s。systemctl --failed 三轮 0，串口无 failed 或 duplicate，QMP 每次 present 和 enabled 真、guest-shutdown、exit 0，PID 均已回收。另起挂载命名空间只撤 initrd 并保留其余同源文件，0.04 s 退出 1 incomplete bundle，没有建写层或 VM。原件未动。
- 三轮均 aarch64、Linux 6.18.57、系统 `/nix/store/y2gx0cb00i1gnl9wxaji5hvalwc7mvqg-nixos-system-spark-probe-26.05.19800101.dirty`，镜像为受控 path flake，版本尾缀来自锁的时间与 path 输入，非读入脏检出。boot ID 分别以 8b861eae、9a91aa87、eff06034 开头。串口用户态 6.230398/6.856837/7.166985 s，含正常关机 7.718260/8.383108/8.603731 s，观测峰值 RSS 818664/821100/813740 KiB。qcow2 分配 7081984/8458240/7081984 B，上轮标记为空、首轮随机串 f60205f6ae48ab233f29d934、空。父盘路径、格式、容量已查，前后摘要相同。N 层通过。
- `$P/nix-counter-01` 的 sparkCosmic、sparkBranding、sparkCatalog、sparkInput 各 `config.system.build.toplevel.drvPath` 求值均为 0，用时 8.00/6.23/6.04/5.94 s。仅首项列为本轮桌面运行对象，后三项仅证求值。COSMIC、greeter、graphics、nix-ld、PipeWire support32Bit 真，SSH、autologin、VMware 假。同锁 pipewire.nix 第 48 行对实际 32 位插件另有 isx86_64 条件。无须修改。flake show 0.34 s、属性核验 0.94 s。cosmic dry-run 12.42 s，154 项待建、515 路径待取，2169.11 MiB 下载、5553.36 MiB 展开。与 OS-100 错峰。实施 `0104769` 为桌面另设本轮私有 console.sock，避免与生命周期客户端竞争。根挂载和 console 定向用例退出 0，0.001 s、整命令 0.15 s。

### 2026-12-20 · work · T-06 桌面成品已构建，待启动

- 等待 OS-100、语言仓任务约 139 s 后，01:22:09 在无并发构建的空档启动 `nix build --no-link --print-out-paths --no-write-lock-file path:$P/nix-counter-01#packages.aarch64-linux.cosmic`，343.54 s、退出 0，唯一输出 `/nix/store/1930j5szwzw2zsbza4z8iwa5pril1qhw-os103-cosmic`。NixOS 闭包较最小系统从 593 路径、1,549,441,768 NAR B 到 1191 路径、7,493,626,848 NAR B（nix path-info -r --json，0.100457/0.093264 s）。COSMIC comp/greeter/session 1.2.0、Mesa 26.1.8、nix-ld 2.0.6 和 Counter 均在闭包。Counter 与交件逐字节相同。Image 与最小包相同，initrd SHA-256 `4924d3f64fd474a2be52aba8578c67f18499d1c67ee4dea20b5995f887b74f6f`，root.raw 11,040,358,400 B，SHA-256 `d5dcadc12e3833b8a220b239644765df39ab2099707a2632dc1fe3bfedce2206`。
- `8165e4ae26165f8ba0323f51803f9fe186fb6953` 新增 `scripts/arm64_private.sh` 和指南。私有工具 check、无盘 kvm、originalTarget 求值 0.21/0.13/0.71 s，均退出 0，第二次实际 KVM 证实加速。越界 F 和复用 check 目录分别退出 1/2。24 个 APT 包复验 SHA-512 0.05 s，指南 8 段 Bash 语法 0.011603 s。已构建的两个 path flake 使用原始提交 87162c6。新提交只变更运行侧和文档，`git diff --exit-code 87162c6..HEAD -- experiments/aunix-arm64 scripts/prepare_arm64_guest.py` 通过，另从发行和实验提交逐项重算 35/36 个文件及实际 ELF，0.172459/0.414051 s，无差异。更换实施提交重新导出时 source.json 记录会变化，按新摘要重新绑定。

### 2026-12-20 · stage: work · PLAN-103 r1 · T-06～09 · outcome: pass · next: T-10

**采用基线**　唯一实施树与依赖沿上。冻结 `c678307c0f71bf4ee8bee08ae310de74615dfe5d`，最终实验 Nix 输入见 87162c6，宿主入口 8165e4a，之后仅补指南与 OS103-ARM64-LOADER。按 [复现指南](../../guides/aunix-arm64-kvm.md) 在本机解锁、UI-277 已冻结窗口记录且无竞争真窗后执行。01:28:12 起错开 OS-100 的构建峰值约 207 s，01:31:39 启第一轮。仅本案 GTK 本地前端，QMP 第二通道先核属主、PID、程序、随机名称、KVM 和运行态再送虚拟按键、鼠标及取屏。已清除各轮临时口令。两轮实际入口为 `bash scripts/arm64_private.sh run --profile cosmic --bundle /nix/store/1930j5szwzw2zsbza4z8iwa5pril1qhw-os103-cosmic --source-sha256 b2f594131aeb0b193bb3f6a40a260e287a2bbbfa56a4c4415903baf24c84fda7 --out "$P/desktop-01"`，第二轮换 desktop-02。退出均为 0。

**V-05 桌面**　原模块未改。两轮来宾系统 ybqwz7h8k32p2fxn4yv54k0lvlfnxhwc、aarch64 6.18.57，boot ID 分别 b27c34f5-8a2a-467f-b402-6034a03099d6、306dc749-b037-4694-88f9-34b93ca935f5。登录前在来宾 VT8 匿名输入临时口令，回 VT1 正常登录。首开 640×480 会裁切向导，在来宾用 `cosmic-randr mode Virtual-1 1280 768`。会话 3 的 cosmic-comp PID 978，终端 PID 1984、3049，分别打印 OS103-ONE、OS103-TWO，拖动后窗口约 856×494 → 709×409，回第一窗输入 OS103-RETURN，切回并关第二窗后只剩 1984。点击 Log Out、Confirm，回 greeter 重登会话 7，合成器 3989。第二次冷启的合成器 983。均为 Active=yes、Remote=no、Desktop=COSMIC、Type=wayland，wayland-1 监听 PID 与实际二进制一致，失败服务 0。串口 virtio_gpu、-virgl +edid，eglinfo Wayland 下 llvmpipe (LLVM 21.1.8, 128 bits)。仅软件图形。

**V-06 应用与反控**　同一 Counter SHA-256 d5d22101…27ad9ea，全程清除 DISPLAY、WAYLAND_SOCKET，独立窗。nix-ld 2.0.6 已可装载原始 ELF。两次无补库退出 101，NoWaylandLib。仅进程 NIX_LD_LIBRARY_PATH 追加闭包 Wayland 1.25.0，已获取 wl_keyboard，随后 XKBNotFound，退出 101。再追加闭包 libxkbcommon 1.13.1，三次均成功。未替换二进制或全局加载器。原包直接运行仍受限，见 [债务](../DEBTS.md#os103-arm64-loader--spark-开发包在-aunix-arm64-的动态库搜索适配后可验证)。

| 真实窗口 | 应用 PID ↔ 合成器 PID | 两端 inode | Wayland 首次 get_registry → 首次带缓冲区 commit（ms） | 标签与回收 |
|---|---|---|---|---|
| 第一轮首次 | 5968 ↔ 3989 | 30613 ↔ 30614 | 255206.327 → 255298.729，92.402 | 0 → 点 + 得 1 → ↑ 得 2 → Reset 得 0，退出 0 |
| 第一轮重开 | 6327 ↔ 3989 | 31362 ↔ 33059 | 296619.326 → 296677.132，57.806 | 同序，退出 0，无残留，旧 PID 被拒 |
| 第二轮新写层 | 2929 ↔ 983 | 23061 ↔ 15208 | 473432.958 → 473510.017，77.059 | 同序，退出 0，无残留 |

三次 os103-session 核对 ELF、两端 ESTAB、Wayland socket、进程映射与环境。协议见 get_toplevel、wl_buffer、damage_buffer 和 commit，逐帧读真实标签。libssl/libcrypto 3.6.5、glibc 2.42、libwayland-client、libxkbcommon 均在来宾映射。协议时间不包含进程启动或显示延迟。run 报告只负责引导，desktop_interaction 和 counter 保持 unverified，签收来自独立交互记录。

**V-07/08 资源与恢复**　两轮新层初始标记均为空，用户态 13.161172 / 9.454138 s，按进程日志与首次捕获画面时间差，greeter 最迟约 19.58 / 16.05 s、登录后桌面最迟约 43.25 / 38.71 s（含 VT8 和人工观察）。峰值 RSS 4,197,884 / 3,544,536 KiB，写层占用 510,271,488 / 103,948,288 B。含交互的进程时长 364.93 / 121.35 s，整命令 385.88 / 135.42 s。来宾关机，均有 QMP guest-shutdown，PID 3648784、3692188 和 QMP 路径均无残留，原盘 d5dcadc1…ce2206 不变。两轮 result.json SHA-256 为 `d9196d89fc8e57ff9632552ecb78d0271ae826fb41b4b00b12b52b3cc297939e`、`7008a8fe044bbc89b12c91403f30caa4d43efa469b293a81f7d355bd45401449`。首败图 bad2、way-only 摘要前 16 位 bee0042bf38be644、104fc0f021892ae3。三次进程和协议现场 proof、proof2、第二轮 proof 对应 19810533eb3ac5db、cd1177a17eaa6d8e、cb885e2ab9c37e5d。脱敏数据已折入上文，原件按收尾规则删除。

**AC-01～03 判定**　K、N、D 已验证。P 限于进程级适配的同源 Counter，原开发包直接运行不通过。可交 S5c/d 做独立诊断，首屏分辨率、软件渲染、单样本及运行库差异限制日常使用。仍由 x64 核 ISO、VMware、安装/更新/回退、OS-099、真实 ABI、H3/H4 和产品窗口。OS101-SOURCES 的组合健康门基线 exit 1，24 项未初始化，0.37 s，缺 python 时登记数报 0，Python3 独核 28，未改子模块。无正式协议或目标变更，不沉淀 SD。

**最终 work 检查**　无并发构建，等待 0。Python 3.12.3 -B -Werror 入口同上，18/18，无跳过、无编译，发现 0.029129270 s，运行含回收 0.831839440 s，计时器总 0.860968711 s，进程 0.89 s。沿前表用例顺序，插入 Paths.test_root_from_initrd（桌面与无盘参数、旧 console 拒绝）在 test_stale_socket 前，逐项秒数为 0.001623983、0.000724904、0.000389620、0.002230518、0.000875305、0.000773800、0.000976330、0.108017527、0.166530217、0.199677416、0.040847198、0.000775240、0.305412055、0.000368901、0.000381156、0.000569958、0.000672359、0.000521461。均 ≤10。两份脚本与指南 9 段 Bash 语法共 0.016438 s。

### 2026-12-20 · stage: review · review_scope: final · outcome: pass · next: T-11

独立复审 Codex / os103_review，r1，基线 4f76447，主计划 a2dbed6，reviewed_commit `c678307c0f71bf4ee8bee08ae310de74615dfe5d`。T-10、V-01～08 和 AC-01～04 通过。重算实际来源、双盘、五轮 KVM、串口、写层和应用实证，6/6 定向通过，命令 0.352557509 s，未重建或重开来宾。保留 OS103-ARM64-LOADER 与 OS101-SOURCES 的边界，无 SD。见[独立复审](../../reviews/plan-103-review.md)，文档提交 e34abad。AC-05 和归档清理尚待验。

### 2026-12-20 · stage: merge · r1 · T-11 已合入，待守卫清理

- Linux 守卫核对父链、全深度链接和挂载。变基前后实施树干净。基面到 da2cc51 仅 OS-100、103 计划簿记。range-diff 9/9 等价，98b91d4 → dfd5a3b，2a0e439 → ca20a30，12a7dec → f648b4c，87162c6 → 4d8501a，be0a372 → 42948b8，0104769 → b47060f，8165e4a → 96f4b43，c678307 → 432b44d，e34abad → 0256754。git merge --ff-only plan-103-dev 落到 `025675474f399bee63c40dba686ccb98a4313862`。实施、指南、债务与复审字节一致。无 SD。
- 等待 Lang-1404 的 spark_elf_1391 等占用约 33 s，01:47:20 核空。冻结并集 Python 3.12.3 -B -Werror，0 编译，18/18，无跳过。发现 0.033997882 s，含回收 0.793480946 s，总计 0.827478828 s，命令 0.85 s。按最终 work 顺序用时 0.010360555、0.001064122、0.000472804、0.002303668、0.000942984、0.000776119、0.001033945、0.102333328、0.166550626、0.167526347、0.034873330、0.000718758、0.303152270、0.000169570、0.000154928、0.000220274、0.000231938、0.000187715 s。
- 新提交重新导出/复核 36 份 0.38 / 0.28 s，仅 source.json 实验提交变化。无盘 KVM 重跑 0.14 s，启用为真。新导出重新求值 5.69 s，与实际运行的桌面系统 drv nzkh3vc15axdwgs47bnkliw2hqy3hls3 完全相同。无变更的实际来宾和窗口证据复用。详见[交付报告](../../reports/plan-103-delivery.md)。

### 2026-12-20 · stage: merge · outcome: pass · T-11 / AC-05 完成

- 计划和交付报告首次归档 `3bb8869943f1003e8b26080201b8ede7f03b0e8d`。随后并发的外部操作执行 pull --rebase，origin/main 的 reflog 显示 update by push，本会话未执行远端写入。重放区间 `da2cc51..3bb8869` 与 `5429abd..3896073` 经 git range-diff 10/10 等价，树差异只含 OS-102 与台账其他条目。本案指南、报告、复审、计划、脚本、测试和 Nix 输入未变。复核后的实施落点 `3e9b88dbe07126694fb9baf5ab16008add0e2b7c`，含复审 `01350dedda07a339faa6292444e6c10b31cea093`，归档 `389607384621b77ac6073f6b2ae1a8b4a15d528b`。清理前对齐已落地分支，首次重复重放触发 add/add 已安全撤销，复核无独有差额后只移动等价落点，祖先检查通过。
- [L2 路线](../../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#l2) 已更新为受限可用，AutoLang 121e9d7a3、45eb58a0e。AutoUI [证据边界](../../../../auto-ui/docs/design/autoui/m3-linux-runtime-and-delivery.md#local-wayland) c2234fef。两仓仅在完成输入冻结后用同组树更新本案文档，未改实现或其他案进度。OS-101 反链、指南、报告、复审和本案归档引用均已调整。
- 已按 Spark Linux 守卫逐树核 Git 注册、落点、真实父链、`scripts/check-junctions.sh`、全深度链接、挂载和活动进程。五树 clean，无链接和未合入提交。auto-ui、auto-web、auto-down、auto-lang、auto-os 依次用 git worktree remove 耗时 0.13 / 0.00 / 0.02 / 0.23 / 0.03 s。已删除两仓 codex/os-103-links、plan-103-dev 和空组目录。其他工作树保留。
- 对账 P 下的 debs、tools、home、tmp、root-nix、auto-os-distro、各次受控导出、dev、native、gen、candidate、counter-controls、各轮 QMP、磁盘、截图、日志和临时脚本。只读发行副本干净，未建宿主 /nix，未外置其他构建或安装目录。清理前确认无本案挂载、可见活动进程或其他计划依赖。受保护的 systemd、sshd、ssh-agent 和 sd-pam 进程项不可遍历。两次清点一致，172,597 个普通文件、45,235,620,894 逻辑字节（含硬链接及稀疏盘，du 约 36 GiB），67,281 个目录。Nix 及解包工具自带 29,056 个链接，按目录描述符不跟随目标，清理全部 P 和 plan-103 空父目录耗时 10.241800 s。清理已登记，无持有。保留 OS103-ARM64-LOADER 的复现及关闭条件，不依赖临时材料。

## 10. 待澄清事项

同版发行输入和私有工具授权已落实。正式移植、ISO、硬件透传、替换或删除原虚拟机均超出本次范围。x64 发行仍由 Mx-A 在 Windows VMware 内验收。
