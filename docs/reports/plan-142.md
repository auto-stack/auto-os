# PLAN-127 · zCore 独立内核阶段实测

## 2026-12-27 · T-04 至 T-07 的实机复测

**三项工作负载均已在适配后的独立 zCore 内核运行。** 冻结的原生程序、Counter 独立窗、Counter RQ 窗都有正例。K-02 保持执行中。自动拉起 RQHost 仍会偶发超时，完整冷启存在耗时超限，详见[未关闭问题](../plans/DEBTS.md#zcore-qemu-127)。本轮没有独立终审、合入或发布。

### 实验边界和制备

- 实施分支 `plan-127-dev`，上轮检查点 `6866901`。本轮代码在 `12cd2a2`、`e388078`、`aae5530`，传 fd 的验证修正在 `72e88ae`。Ubuntu 22.04、x86_64 QEMU/KVM、q35、1 vCPU、3 GiB、禁用网络、OVMF + rboot、SFS 和只读 ESP。每次从空的运行目录开始。图形盘使用 virtio VGA 和 PS/2，来宾内一个进程提供 Wayland，QMP 只负责输入和截屏。
- 基线与下方 T-01 相同。从上游 `8de51f4` 逐个应用 13 个补丁，独立索引重放的树为 `e51925ab6a7673ae2d2cf6e2ceb0355d8c630615`。全量 diff 的 SHA-256 为 `59d596e81efded35047972e8b01f4435ac6645658bbe5e1e281a138994004cc9`，与 k27 构建时保存的源差异逐字节相等。构建参数见[复测入口](../../experiments/zcore/README.md)，dev 未优化、有调试信息，增量构建 2.531 秒。
- 七件清单、原生 ELF、D06 r05、GNU 运行库与 K-01 相同。新盘重建 358 件基础树，增加服务器库和七个辅助程序，366 件内容清单 `0a44da9dd5678c2d31415834836eb41476c984ac5aa235e014be7f86e31485d4`。制备 4.088 秒。首版 SFS 完整打包 145.647 秒，诊断迭代从私有副本更新。最终 `refresh26.log` 确认只有 session 和 compositor 改动，回读两件并比对其余 364 件共 2.838 秒。磁盘分配顺序可影响镜像摘要。现场原件和制备结果在 `D:/autostack/plan-artifacts/plan-127/t04/prepared/`。
- 内核 k27 为 `f6afee840570624e9381b7fbe871d67c9733fe939d55ce0f7ada437ce7755930`。full26 为 `2b3a4296ef91d702c9534c9c3c3f8130c4dcdc7c63de81a44fc4494b1438c261`。仅改 Counter 的 ELF 标识填充字节得到 bad26，摘要 `02d91f15d284fc7d2eb6be9140554bd663f443f519ae0850f848b38102a86ca5`。按 K-01 复用 Aunix 原始启动 `dfd1f7f5-db18-4008-811d-b9341913e20d`。重新核查 Aunix 清单、双流和串口，以及 COSMIC 客户区 (277,208) 对应的数字条。两种窗口的 0、1、2、0、重开 0 和显式首帧均与 K-01 摘要一致，见 `aunix-strips.log`。没有重新启动 Aunix。

### 改动与失败定位

1. 补丁 0011 处理单机非零身份和继承、打开描述符、Unix 流和 socketpair、SO_PEERCRED、SCM_RIGHTS、共享文件映射和 memfd。来宾会话降至 UID/GID 1000 并检查不能切回 0。epoll、eventfd、timerfd 与共享内存支撑 Wayland 事件循环。子进程托管和退出通知让自动 RQHost 由监督者真实 wait，定向 SIGTERM 唤醒阻塞调用。
2. 旧版把文件误报为目录，影响字体发现。Linux 裸机入口还绕过了扩展寄存器保存。修正目录项类型并在 x86_64 进入用户态时保存 x87 与 SSE 状态。早期出现过同盘预检摘要不符、一般保护异常和中文缺字，保留 `ex19`、`rq20` 和 `ex19b`。故障机理并未逐项做独立归因。后续窗口可见中文“切换明暗”。未改用户态签收摘要。
3. Weston 9 的后续诊断停在 signalfd4。改用计划允许的来宾内 [libwayland-server 单窗口合成器](../../experiments/zcore/display/README.md)。原应用或真实 RQHost 经 wl_shm 提交，合成器在 fb0 显示并转发 event0 鼠标。独立窗内容 480×680，800×600 屏幕上底部被裁切，全部测试控件可见。RQ 内容 480×320。未验证 DRM、多窗口、完整桌面或通用 Linux 兼容性。
4. `rq17` 的主控连接已经建立。新线程启动时 glibc 大块匿名内存映射阻塞单核，对端在首次发送前已关闭。改为按需提交大块匿名内存，会话设置 `MALLOC_ARENA_MAX=1`。0012 避免重复查找映射空隙及单核多余的跨核处理。0013 为小于等于 4 MiB 的普通 MAP_STACK 一次提交页面，减少新线程 TLS 缺页。未改冻结程序、协议、握手和监听超时。k24 另做过开启调试断言的 dev 优化诊断，`e1/e2` 仍失败。k26 的调度让出试验也未排除断连，已从最终补丁撤回。故障和超时不以 QEMU 的返回码代替判定。
5. 早期独立窗 `win25/win26` 在最后按下关闭按钮时已退出，未收到松开。最终合成器仅在同一关闭钮内按下并松开后才发送关闭请求，拖出则取消。串口不同进程的逐段输出可能穿插。验据仅重组已知、完整的启动消息，再校验路径、摘要、模式、PID 与顺序。保留原始记录。

### 核验明细

下表为最终版本，时间单位为秒。引导列含 ESP 副本、校验、运行和 QEMU 退出，图形操作与之重叠。离线列另计检查器进程、读取私有 ESP 以及断言。诊断、被拒记录、重跑和慢例均单列保存，未把数个短检查相加当作整轮通过。

| 验证 | 运行与引导耗时 | 离线检查 | 实际结果 |
|---|---|---|---|
| V-02 | n27 4.758，n28 6.776 | 0.339，0.303 | 两次子进程 1039，stdout 14 字节 `48656c6c6f2c20776f726c64210a`，stderr 空，wait 0，signal 0 |
| V-03 独立预检 | iv27 12.793，iv28 23.070 | 0.343，0.354 | 两次成功，没有子进程 |
| V-03 RQ 预检 | rv27 12.890，rv28 19.554 | 0.304，0.378 | 两次成功，没有子进程 |
| 单字节反例 | ib27 11.000，ib28 11.750，rb27 14.152，rb28 13.912 | 0.347，0.337，0.387，0.361 | 四次均因摘要不符退出 1，未启动 |
| V-03 IPC 与 fd | ip27 4.801，fd27 6.474，ip28 10.763，fd28 8.543 | 每对 0.813，0.925 | 非零身份、双向互认、锁竞争和重取、共享写入及传 fd 通过 |
| V-04 独立 | w27 27.434 | 0.326 | PID 1183 → 1444，两次关闭并 wait。六张截图、五次点击，未接入 RQ |
| V-05 自动 RQ | a27 52.033 | 0.371 | 宿主 1266 → 1770，监听 928 / 640 ms。客户端 1384 → 1888，控制、应用、Wayland 三条连接逐一对应。监督进程两次分别等到启动器和宿主退出 0 |
| V-05 显式 | e27 26.377，e28 30.213 | 0.329，0.394 | 每次启动单独的宿主 1106，客户端分别为 1332、1327。看到接管与首帧、截取 0 后发 F8，宿主 wait 143，客户端 HostLost，启动器 wait 0。e27 的两条启动日志共用一行，补充严格拆分后重验通过 |

**IPC 的调度差异**　完整 IPC 使用 K-01 的 ipc.c，以冻结 GNU 运行库动态执行。早期静态 glibc 辅助程序仍拒绝 zCore 的内核版本。真实静态 Auto 原生 ELF 沿用原件。传 fd 由另一个 `probe?rights` 进程对验证。父进程先 unlink 文件，再发送描述符，子进程读 88 并追加 89，父进程回读两个字节。服务端套接字和客户端收到的文件各为本进程的 fd 4，服务端可先阻塞读。fd28 因此触发过检查器误判，修正为核对两次单字节读、recvmsg 后且回写前的读以及服务端回读。保留两种顺序并各做五个反例，全部拒绝，共 0.670 秒。

**辅助探针**　mem27 8.541，tm27 10.878，pair27 14.291，sub27 6.720，ep27 6.993，evt27 6.898，sp27 8.488。均有 PASS 或 pass=1 以及来宾退出 0。覆盖文件映射偏移、共享与私有、seal、周期定时器、边沿事件、共享页、托管子进程、epoll、eventfd 与 socketpair。

**V-06 反例**　独立、自动 RQ、显式与 IPC 的检查分别为 1.067、0.930、0.649、3.778 秒。使用 `check_controls.py` 在临时副本中分别改写运行身份、伪装 StarryOS、仅留上游成功标记、删除截图或指针、PID、回收、连接路径、锁竞争和重取、F8 与断连记录。29 个负例均拒绝。原件保留在 `t04/`，离线摘录移除 ESP 时按 manifest-only 处理，完整私有盘在 `Ubuntu-22.04:/home/visus/os127/t04/<运行号>/esp/`。图形运行使用 warn，其余使用 info。启动时的校验和与补丁记录均保留。临时调度实验和旧内核诊断存放在 `diagnostics/`，总记录见 `runs`。

**冷启与重跑**　k27 的第二次自动启动 `a28` 用时 58.791 秒。宿主 1262 未在 5 秒内完成就绪检查，之后仍连接、绘制、响应输入和退出，第二个宿主 1742 在 337 ms 后就绪。检查器拒绝整轮，未改判。独立窗 `w28` 在串口还没写完第一帧的坐标时读取，输入前终止。原始记录保留两次 QMP 握手，人工接续看到了六个状态，共 51.518 秒，检查器同样拒绝。驱动已改为等待完整行。使用同内核、同镜像、新 ESP 追加以下两例。

| 重跑 | 引导耗时 | 离线检查 | 结果 |
|---|---|---|---|
| a29 | 88.608 | 1.757 | 自动宿主 1253、1758 在 3550、860 ms 后就绪。客户端 1389、1919，完整交互后两次回收均为 0 |
| w29 | 28.758 | 0.343 | 客户端 1183、1445，完整交互、关闭与重开通过 |

第二组 29 个证据反例也全部拒绝，w29、a29、e28、ip28 含进程耗时分别为 0.906、1.356、1.073、0.662 秒。原件与追加运行均保留。最终 29 个运行目录的源码差异与 k27 一致，`t04/SHA256SUMS` 的 1095 项全部复核通过，清单本身的 SHA-256 为 `f395f057ced9b940b23e2da8d454439c4c417f83de7ac23cfb4e75755b9fce0b`。可直接在证据根查看 `guests/{w29,a29}/two.png`、`guests/e28/active.png`，核对同目录的 serial.log、kernel.log、qmp.jsonl、captures.jsonl、boot.sha256 和 qemu.argv。每次冷启独立分配 PID，跨启动允许复用。会话期间同一轮的首次与重开进程必须不同。

**交付状态**　T-04～06 已有正例，同版内核各场景至少两次通过。T-07 仍未过关。两次合格的自动 RQ 记录之间存在就绪超时，另有安装、IPC 和图形启动超过新增用例 10.000 秒预算。现场观察到其他工作区在并行编译，未暂停这些任务，不能把超时全部归因于负载。调试记录 `trace24` 中运行库为工具映射了约 119 MB 的首段，接着重新映射可执行段，前一次 mmap 本身即用去约 2.06 秒。下一步重点核对大文件映射与线程启动，保持真实应用、两轮准备、交互断言与超时条件。未执行统一回归，不能据此关闭 K-02。

---

## 2026-12-26 · T-01 至 T-03 原始记录

以下为十个补丁时的快照，包含当时的阻断与下一步。当前状态见上文。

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
