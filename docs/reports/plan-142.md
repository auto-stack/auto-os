# PLAN-127 · zCore 独立内核阶段实测

2026-12-26 · [K-02](../roadmaps/autoos-kernel-ports.md#k-02) · [计划](../plans/127-zcore-x86-64-native-counter.md) · [构建与复测](../../experiments/zcore/README.md) · [未关闭问题](../plans/DEBTS.md#zcore-qemu-127)

**三项中一项通过。** x86_64 QEMU 的本地适配版通过原生程序验收。两个模式均通过安装预检并执行到真实 Counter，均未得到窗口。K-02 仍在 T-04，未申请终审。

| 验收 | 结果 | 原始运行编号和判据 |
|---|---|---|
| AC-01 / V-01 | 通过 | 独立 UEFI 引导、SFS 与 ROOTPROC。原版 `upstream` 和适配版 `nat1`、`nat2` 用同一张全量盘。错内核、错盘均在启动 QEMU 前拒绝。 |
| AC-02 / V-02 | 适配版通过 | `direct10` 直启，`nat1`、`nat2` 两次全新 ESP 监督。Aunix 同件对照与来宾均为 14 字节、stderr 空、退出 0。五个反例全部拒绝。 |
| AC-03 / V-03 | 部分通过 | `vi10`、`vr10` 预检成功，`bad10`、`rb10` 拒绝单字节差异。独占锁可用，非零身份、通信、传 fd、共享映射未通过。 |
| AC-04 / V-04 | 失败 | `lc10` 实际创建 PID 1095，execve 目标为已安装的 autonix-counter。winit 返回 Wayland `Connection(NoCompositor)`，退出 101。 |
| AC-04 / V-05 | 失败 | `rc10` 自动执行 auto-ui-tool rqhost，PID 1099。5 秒内未监听，随后执行 Counter PID 1214，客户端连接 autodesk-rqhost 返回 errno 38，退出 1。 |
| AC-05 / V-06 | 未完成 | 两个原生冷启通过，另有两轮两模式启动失败记录。缺首帧、QMP 点击、数字变化、关闭、重开、末窗回收、显式 HostLost 和完整两轮证据。 |

## 实测边界和版本

实施检出 `D:/autostack/.wt/os-127/auto-os`，分支 `plan-127-dev`，合同 `8cbb75c`，补丁与来宾工具 `3c4cec2`，启动及证据工具 `d90d772`。WSL Ubuntu 22.04 的 `/home/visus/os127` 用于单独构建，不修改上游远端。锁定 [zCore 8de51f4](https://github.com/rcore-os/zCore/tree/8de51f4ee053bcaaf435897febf648bcb4d45479) 和 [rboot bf91bac](https://github.com/rcore-os/rboot/tree/bf91bac237c76ecb1fa766090f893dbaf15f73a3)。Rust nightly-2026-09-01，GCC 11.4，QEMU 6.2，q35/KVM 单核，OVMF、独立 zCore、Linux TEST=1、debug。原版默认图形配置，适配版 GRAPHIC=on。两者最终对照同用 3 GiB 和 virtio VGA、键盘、平板。未接入宿主显示或网络。未使用 LibOS。

| 输入 | SHA-256 |
|---|---|
| D06 r05 七件清单 | `5cd05abed2978d7981d55e54593fb75aaa3fa51f51ce7a3637673d7a9d85972e` |
| hello-ac.elf | `11877c66cd142f0a19acb49972f08d88a4d2d585796fabbd8f09d9cce7348bd8` |
| autonix-counter | `407860966ca727a5e95a791f1c5136cb7ec8d110486e49469a03121bde2d9f0f` |
| GNU 树 337 件清单 | `308114a79f4e02144c15d2b51acc1a3ff9a067ebe7d34621b24b0078a634df26` |
| 完整根目录 358 件清单 | `56430be1f912b990cd87f70b8dad72df89195e36ae45df9bf4908b2c4ba2fe33` |
| 原版内核 | `7f0edf4591865296616bc0ca157024e3761fe9aca94ea1eb4fbb525854d80e0f` |
| 适配版内核 | `eae983f48ce388736eaf2379a62af08333eeae8c160533edbfc939aabc6732e5` |
| 完整 SFS | `e0c26763d50a27b3beccf188886d25473572e379a58d605a62181274adc741cc` |
| 监督反例与接口探针小盘 | `6ad994a2af8af97ecb27b609faca4bba6bf1f3111dd049a11fdb2eabe67fe6e6` |
| 单字节反例 SFS | `c31710d1d5bad8e8a8ec3438d1d4dc7e1f511995a72bfd1e924b42e121223c24` |
| 适配版相对上游的合并差异 | `e270d5170be76c774817bc3e7cc17796703950c0011d6e34278184de5640bc9d` |

在临时索引从原版按序应用十个补丁，得到与实测源树相同的 Git tree `236be6f84a066e89122283e2fe1461b1c97ee1d2`。重制 13 个工具逐文件相等，重新装配的全部文件、路径和权限与实测盘打包前一致。复核 [PLAN-125](plan-125.md) 的 Aunix `evidence.sha256` 和串口原始结果，本轮复用该对照，未另启 Aunix。

## 从原版到适配版

1. `first`、`vanwait`、`upstream` 重现固定地址 ELF 取指失败。首个 PT_LOAD 恰在 VMAR 下界 0x200000，入口 0x201218，取指故障 0x201190。0001 用段虚拟地址相对映射区起点映射 ET_EXEC，另用静态 PIE 监督程序和动态入口回归 ET_DYN。原版监督曾读到 wait_status=0 且 stdout 为空，无法仅按进程退出验收。
2. 初次修复后 `exit7`、`fault` 曾错误通过。0002 补末线程退出、wait4 状态编码和未处理的非法指令、缺页终止原因。最终 `fx`、`fg` 返回 1792，解码为 7，`ff` 为信号 4，`fe` 多一个 NUL，`fs` 向 stderr 写入 0x48。五组串口均 matched=0。正例为 `48656c6c6f2c20776f726c64210a`，PID 1039，真实 fork、双流重定向、execve、wait4 与 EOF 均核对。
3. `gp` 中两个独立打开的文件都能获锁。0003 实现普通文件非阻塞 flock，关联打开的文件对象，`pk`、`pp` 确认竞争拒绝及重新获取。未覆盖阻塞锁及退出到 wait 之间的释放时点。
4. 首批 `iv/rv/il/rl` 卡在 GNU 解释器节解析。0004 让解释器自行重定位。0005 修正 `ld4v` 暴露的 640 字节零填充映射与页长度不匹配。0006 对 x86_64 裸机已识别但未分派的调用返回 ENOSYS，允许 glibc 在 RSEQ、STATX、CLONE3 上回退。0007 补 AT_RANDOM 和初始栈对齐。0008 处理 fstatat 的 AT_EMPTY_PATH，`stat8v`、`rv8` 首次预检成功。
5. `il8/rl8` 创建子进程后使用了错误的栈。0009 在上游 fork 回退中保留 clone 的新栈。0010 使主线程 gettid、set_tid_address 与 PID 一致，处理 glibc 线程参数及主线程 tgkill 查找。修复前 `il9` 停在 winit 主线程检查，`rl9` 内核拒绝 0x3d0f00。修复后 `il10/rl10` 与 `lc10/rc10` 都执行到客户端。仍未实现 Linux 全部 clone/vfork、信号、权限和内存保护语义。补丁只是针对本次版本的实验。
6. 正常预检仅执行 ui-desktop 并读取目标，无子进程。反例仅修改独立盘偏移 213007 处的 ELF 填充字节，原件不变。两模式均报 `linux_pkg.elf: elf_sha256 mismatch`，实际摘要以 `68b4ceda48` 开头，无启动，退出 1。启动前错盘拒绝与安装后错件拒绝分开验证。

## 接口和独立合成器

Linux 对照见 `host/linux-checked.log`，WSL 下非零用户的 12 个接口用例通过，包括 pair、rights、epoll、eventfd 和 socketpair。WSL 本身没有相应的 fb0、event0、card0，此项不作图形正例。窗口正例沿用 Aunix 与 StarryOS 既有证据。

| 运行 | zCore 观察 | 受影响的条件 |
|---|---|---|
| pb、pp、pr | setuid 返回 0，但 UID/EUID 都为 0。AF_UNIX/SOCK_STREAM 返回 -38，rights 在创建套接字时停止 | 对端身份、双向传输、SCM_RIGHTS 未执行 |
| pk、pp | 竞争返回 -11，解锁或回收后重取为 0 | 非阻塞独占锁通过 |
| pb、pp | 独立映射和双进程分别读到 0、1271，预期 1271、1272 | 共享图像更新不可用 |
| pe、pv、pu、ps | epoll_create1、eventfd、socketpair 各返回 -38。subreaper 设置、获取均返回 0，读回仍为 -1 | 事件循环与宿主回收未通过 |
| pd | fb0 800×600×32，行长 3200。event0 与 card0 返回 -2，/dev/shm 建文件返回 -38 | framebuffer 可查询，未证实能显示或接收输入 |
| west10、wg10 | 独立 Weston 9 fbdev/pixman 诊断。Ubuntu 运行库报告 kernel too old，退出 127。用 K-01 的 ld-linux、libc 和 libm 后，Weston 显示 Linux 0.1.0-zcore，epoll_create1 返回 ENOSYS，failed to create display，退出 1 | 未进入 fbdev 后端，未测虚拟终端、合成或提交首帧 |

客户端盘没有运行合成器，合成器盘没有运行客户端。独立窗口报告缺少合成器，内核也直接拒绝 Unix 流套接字。RQ 真实客户端的连接失败和 Weston 的单独失败有独立日志。不能从单个错误推断补齐一个系统调用即可出窗。待 T-04 最小探针通过，再复跑 [PLAN-125 完整 IPC](../../experiments/starryos/autoos-counter/ipc.c)，随后组合同一来宾的运行时、Wayland 套接字和窗口交互。

## 复验与耗时

原始证据 `D:/autostack/plan-artifacts/plan-127/`，本地保留，未提交大文件。清单 `SHA256SUMS` 自身 SHA-256 为 `921634a8b4c19e0325fa5ecf9a7f383669594db8fcd99061aebb4bc645a2c199`，1234 项全部校验。包含探索期的错误、重试和辅助诊断。以表中最终运行编号为准。早期启动没有 OS127_RUN，不能用作最终正例。完整 ESP 在 WSL 构建目录，每次使用独立副本，保留用于复核。

- `guest/<编号>/` 保存双串口、debugcon、QEMU 参数与返回码、运行起止、启动摘要、rboot 配置、内核差异和修订号。启动前被拒的目录没有 QEMU 记录。
- `media/` 保存原版、适配版、固件及四张盘。单字节反例由 negative_image.py 重新生成。`inputs/` 保存上游锁文件、输入清单与预编译工具。`host/` 包含监督反例、探针、参数检查和 Aunix 复核。
- `build/` 的 tools.txt、series.log、stage.log、replay-tools.log、stage-replay.log、checks.log、各运行的 .timing 和独立构建日志保留版本与各步骤耗时。原始 shell 计时为墙钟耗时，受其他编译负荷影响，不能当性能基准。

| 阶段 | 实测秒数 |
|---|---|
| 显式制备 | rboot 41.496，原版内核 69.517，xtask 75.383，最终内核增量 1.775。工具重制 5.472，重新装配 1.827，全盘打包 189.807。制备不计入单项离线检查。 |
| 装配对照 | 首次 1.936，逐件比对 0.089，五个拒绝反例共 3.366，清理 0.020。错盘和错内核分别 0.341、1.720。 |
| 原生引导含准备、关机 | upstream 3.445，direct10 3.047，nat1 3.474，nat2 3.199。fx、fg、ff、fe、fs 各 1.696、1.678、1.813、1.699、1.715。 |
| 独立接口探针 | pb、pp、pk、pe、pv、pu、pr、ps、pd 各 1.959、1.651、1.648、1.575、1.539、1.507、1.605、1.542、1.569。 |
| 安装预检及反例 | vi10 8.009，vr10 8.489，bad10 8.684，rb10 8.274。 |
| 图形集成诊断 | west10 2.446，wg10 4.240。il10 14.520，rl10 20.926，lc10 13.281，rc10 26.808。真实启动含装载、失败和关机，超过 10 秒的四次不列入日常测试，仍需解决就绪与交互计时。 |
| 离线验据 | 加入 EFI 摘要核对后复验 18 次 CLI，共 8.753，结果与预期一致。含两次原生通过、五个原生拒绝、四次预检判定及七个错配拒绝。检查器初版另有 47 个拒绝与两个正例，详见 nativecheck-test.log。 |

本轮为定向制备、手工集成诊断和逐项离线验证，没有运行统一回归、复审、合入或发布。未改语言仓、产品包和公共合同。运行下列命令可复验本机归档，另外可按 README 用新 ESP 重跑。

```bash
A=/mnt/d/autostack/plan-artifacts/plan-127
S="$OS/experiments/zcore"
(cd "$A" && sha256sum --quiet -c SHA256SUMS)
k=eae983f48ce388736eaf2379a62af08333eeae8c160533edbfc939aabc6732e5
i=e0c26763d50a27b3beccf188886d25473572e379a58d605a62181274adc741cc
b=c31710d1d5bad8e8a8ec3438d1d4dc7e1f511995a72bfd1e924b42e121223c24
for id in nat1 nat2; do
    python3 -B "$S/check_native.py" "$A/guest/$id" --kernel-sha256 "$k" --image-sha256 "$i"
done
for row in 'vi10 bad10 independent' 'vr10 rb10 rq'; do
    read -r good bad mode <<<"$row"
    python3 -B "$S/check_verify.py" "$A/guest/$good" --kernel-sha256 "$k" --image-sha256 "$i" --mode "$mode"
    python3 -B "$S/check_verify.py" "$A/guest/$bad" --kernel-sha256 "$k" --image-sha256 "$b" --mode "$mode" --negative
done
```
