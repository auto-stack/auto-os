# PLAN-142 · zCore x86_64 独立内核与 Counter · K-02 终审

[计划](../plans/archive/142-zcore-x86-64-native-counter.md) · [实测报告](../reports/plan-142.md) · 终审沿用原执行编号，合入时按下文约定换号。

**通过。** 2026-12-27，原登记 PLAN-127 r1，T-08，`stage: review`，`review_scope: final`，`outcome: pass`。AC-01～05 / V-01～06 均成立。可登记 `reviewed`，8/9，下一步 T-09。结论只覆盖本地适配的 x86_64 单核 QEMU 组合。上游原版在取指时失败。

## 冻结对象与责任

- 独立终审人 Codex `/root/final127`，单独上下文，未参与实现。依据共享主检出 `48a8d4e52bdc56618886068cf3ecbbcaa5d2c96e` 下 `docs/plans/127-zcore-x86-64-native-counter.md`，文件 blob `cefcc5d0d4710ee9df9c81235e44b8d41ba97e8c`。取号提交与共享基线的 §0～7 逐字节相等。从 `## 0.` 起至 `## 8.` 前，保留空行，UTF-8/LF，SHA-256 `51ce2a7c2f3a9c89e18c73074d66f9fa2ab6497bee2f3b5c34e650f89853742f`。
- 实施专树 `D:/autostack/.wt/os-127/auto-os`，`plan-127-dev`，基面和共同祖先 `8cbb75ccb2ad98804d5707adb1395fcef41a3f7b`。**`reviewed_commit: c6cc9de0d9d1ef06d7ad041f28fdd4d08f24a53c`**。开始与签署前均核实专树干净，HEAD、分支和共享计划未变。差异为 53 个文件，无产品仓、组合 pin、语言仓或旧 JSON 变更。主检出已有其他工作，未操作其内容。复审只交付本文，主控负责归位、单独提交与 §9 收据。
- 依赖 [PLAN-125](../plans/archive/125-starryos-x86-64-native-counter.md) 已交付归档，沿用其 [验收基线](../reviews/plan-125.md)、[D06 r05](../reports/plan-109-freeze.json) 和同件 Aunix 原始实机记录。七件清单 `5cd05abed2978d7981d55e54593fb75aaa3fa51f51ce7a3637673d7a9d85972e`，GNU 337 件清单 `308114a79f4e02144c15d2b51acc1a3ff9a067ebe7d34621b24b0078a634df26`。
- 核实 WSL Ubuntu-22.04 的 `/home/visus/os127/zcore` 为 `8de51f4ee053bcaaf435897febf648bcb4d45479`，rboot 为 `bf91bac237c76ecb1fa766090f893dbaf15f73a3`。14 个补丁的重放树据 `records/replay.log` 为 `ba980a52a1b1c6b27264237e7d1b71fcd625313a`。本次独立核对实际源树差异及 20 份 `kernel.patch`，SHA-256 均为 `5f32ee318b3a2bfd1670167141186c807407f988497fb7c2b261856e41987d1f`。未另建索引或重编。nightly-2026-09-01，GCC 11.4，内核 dev 未优化且含调试信息，linux、baremetal-test、graphic、loopback、qemu-debug-console，QEMU 6.2 KVM q35、3 GiB、1 vCPU、无网络，OVMF 和 ESP 只读。
- 本机原始记录根为 `D:/autostack/plan-artifacts/plan-127/`，下文最终记录相对 `t07/evidence/`。清单自身 SHA-256 `64ca33476335c964e8486738653571ea1732578c04ba022c0bbabff351a8e8f1`。制备原件 `prepared/k30.elf` 为 `6a499906608d056376719e685a7a762ef10b59ab08959a8ce28946dff88a23dd`，`full31.img` 为 `0f5c4ee4b49bfe57ec79c73003bfd65ed0e294bcd2152afb521dc1cf8fea0f5d`，`bad31.img` 为 `7512d377edc6e251200eef88aefd3ae865dfaf0914b35ed204ae9b86dcc938b6`。g1、g2 原运行复读了各自 ESP 后清理，离线检查显示 `esp=manifest-only`。本轮另行读取两张完整制备盘。

## 验收与复证

| 范围 | 核查入口和判定 |
|---|---|
| AC-01 / V-01 | [装配](../../experiments/zcore/stage.sh)、[启动](../../experiments/zcore/boot.sh)、`check_native.check_boot` 对照入口参数、固件、私有副本、启动编号和日志。最初 `guest/upstream` 在 0x201190 取指失败，wait 虽为 0 而 stdout 空。适配版 `guest/direct10` 输出正常。复核 `d1-wrong-kernel`、`d1-wrong-image` 摘要不符时没有 QEMU argv 或启动时间。按 rcore-fs-sfs 盘面结构从 inode 1 读取两盘全部文件，依据文件长度和有效块数解析直接及两级间接块。正盘 366 件清单为 `479a340dae1f98e21fcb3ffbc0c9eb209a2b19f974060ba5e9af67bcbf4f4856`。反盘仅偏移 213007 从 0 变为 1。 |
| AC-02 / V-02 | [监督程序](../../experiments/zcore/native/supervise.c) 及 [验据](../../experiments/zcore/check_native.py) 核实 fork、dup2、execve、wait4、分流读至 EOF。原生件 `11877c66cd142f0a19acb49972f08d88a4d2d585796fabbd8f09d9cce7348bd8` 为静态 x86_64 ET_EXEC，首 PT_LOAD 在 VMAR 下界 0x200000，入口 0x201218。监督器为静态 PIE，动态入口为 ET_DYN。g1、g2 子进程 1039 与 Aunix 均输出 `48656c6c6f2c20776f726c64210a`，stderr 空，退出 0。另核对 d1 的 exit7、group7 原始状态 1792，fault 信号 4、extra 末尾 NUL、stderr 为 48，五次均 matched=0。 |
| AC-03 / V-03 | [预检](../../experiments/zcore/check_verify.py) 核对四个正常和四个损坏副本启动，启动器未派生子进程。原 Counter `407860966ca727a5e95a791f1c5136cb7ec8d110486e49469a03121bde2d9f0f`，坏件 `68b4ceda480b9db46df3136c67d3732930f413618ccaaf7ecd309b47eceede40` 被拒，退出 1。三件图形 ELF 均用 GNU 解释器。[IPC](../../experiments/zcore/check_ipc.py) 联验两个 ROOTPROC，UID 1000，1028 / 1050 互认、双向流、独立打开后锁竞争 EAGAIN、重取、共享映射。1028 / 1037 通过 SCM_RIGHTS 传已 unlink 文件，收方读 X 并写 Y，父进程回读 XY。 |
| AC-04 / V-04 | [合成器](../../experiments/zcore/display/compositor.c) 将来宾 wl_shm 内容写入 fb0，event0 接 PS/2。[驱动](../../experiments/zcore/drive_session.py) 仅用 QMP 输入和截屏。[会话验据](../../experiments/zcore/check_session.py) 绑定 PID、对端、按下与松开、坐标、截图时序和摘要。独立窗 g1 为 1177 → 1421，g2 为 1177 → 1420，均直接连接 Wayland，无 RQ 接管。每轮五次点击、六张截图，0 → 1 → 2 → Reset 0 → 空屏 → 新进程 0，再关闭并回收。 |
| AC-04 / V-05 | 自动 RQ 重复完整交互，启动器探测、控制和应用套接字及宿主与合成器对端匹配。g1 宿主 1258 / 1734 就绪 152 / 118 ms，g2 宿主 1251 / 1734 就绪 121 / 143 ms。末窗关闭后 K-01 subreaper 对启动器和宿主分别 wait 0。显式两轮 [来宾监督器](../../experiments/zcore/launch/session.c) 在 QMP 首帧为 0 后经 event1 接 F8，只向本轮宿主 1103 发 SIGTERM，wait 143。客户端 1319 / 1320 报 HostLost，启动器 wait 0，窗口解除映射，无独立窗回退。 |
| AC-05 / V-06 | g1、g2 连续两轮各十个新目录和独立 ESP。复核 `qemu.argv`、`rboot.conf`、双通道串口与内核记录、QMP、图像及原始时间。复播 V-06 的控制项，实际替换运行编号，遮掉显式首帧、点击、PID、锁、套接字、探测与回收记录，混入 StarryOS、只留 smoke、改为 5001 ms 或追加超时均拒绝。另删传 fd 关键字段。k27 的 a28 超时和 w28 重复握手仍拒绝，同版 a27、w29 原件仍通过。 |

Aunix 对照直接取 `D:/autostack/plan-artifacts/plan-125/aunix/` 的 33 件原记录，boot ID `dfd1f7f5-db18-4008-811d-b9341913e20d`。核对七件验签、双流、IPC、两模式进程与连接。独立窗 1907 → 1961，自动 RQ 客户端 2008 → 2081，显式宿主 2123 终止后客户端 2139 报 HostLost。依据 K-01 三个 RGB 摘要，在 Aunix (277,208)、zCore 独立窗 (160,26) 和 RQ (160,153) 的客户区相对位置 (85,22) 取 100×24 像素独立比对。另目视检查 Aunix `18-r-two` 和 zCore `g2-independent/two`、`g1-rq/one`、`g2-explicit/active`，数字、控件和裁切符合报告。

## 本次实测和复用边界

本次在 Windows Python 3.14、Pillow 12.3 上执行离线复播，WSL 只读核对源树。未新增仓库用例，未重启 Aunix 或 QEMU，未运行统一构建、产品全量或合入回归，无统一资源等待。下表为本次各项实测秒数。CLI 含子进程启动、退出和结果读取。原件变更仅在内存模拟，计时含还原。各项不需编译，发现与清理未单列计量。

| 实际范围 | 结果 | 本次墙钟秒 |
|---|---|---:|
| 最终、T-04、初期、Aunix 清单 | 1227 / 1095 / 1234 / 33 件均相符 | 0.913843 / 0.673506 / 0.814141 / 0.032730 |
| s3 清单、提交中脚本 blob、来宾 C 源摘要 | 10 / 10 / 7 件相符 | 0.000666 / 0.200342 / 0.153465 |
| SFS 正盘、反盘、全盘字节差异 | 各 366 件相符，仅一处字节不同 | 0.226444 / 0.231302 / 0.363184 |
| g1、g2 的 native、verify、ipc 联合 rights、session CLI | 18/18 符合预期，无跳过 | 1.698761 |
| 五个原生失败、错盘、损坏件按正例、错模式、r1 失败记录 | 9/9 拒绝 | 0.813939 |
| k27 历史对照 | 2 通过、2 拒绝，均符合预期 | 0.671863 |
| 内存逐项复验 independent / rq / explicit / ipc / rights | 每轮 5 原件有效，6 / 12 / 7 / 7 / 4 反例拒绝，两轮 72/72 | 0.398695 |
| Aunix、zCore 图像 | 14/14、26/26 | 0.108982 / 0.037110 |
| 上游、直启、d1 错件及接口抽验，计时和源码绑定 | 11 份原记录，92 条调用及 20 份补丁一致 | 0.002111 / 0.007869 |
| 合同快照，分支与干净状态及 diff --check | 均通过 | 0.042402 / 0.113974 |

独立读取器初次将两个缩短后的辅助程序超出 inode 有效块数的非零槽位计入，改按 `blocks` 与 `size` 限定后逐文件完全匹配。初次统计将含空格的控制项标签截断，改以行末纳秒值分隔后全部对上。两次为复核方法修正，未修改证据或产品，初次中止耗时未单测。

下表的冷启、控制组用时**复用工作阶段** `records/timings.jsonl` 和同名 `.out`。独立复算每条 `end_ns - start_ns`，核实子进程状态、时序、逐例启动、断言和清理。控制组内每个子项另有 `control_ns`。两轮外层共 87.922 秒，18 个用例与 8 个控制组逐例均在 10.000 秒内，无跳过。测试入口 [run_case.py](../../experiments/zcore/run_case.py) 和 [控制组](../../experiments/zcore/check_controls.py) 无按需构建路径。内核和辅助程序显式制备，缺少准备件或错摘要即失败。

| 工作阶段用例及检查 | g1 秒 | g2 秒 |
|---|---:|---:|
| native 双流与 wait | 3.163259171 | 2.179415693 |
| verify-independent 无派生 | 3.706692484 | 4.465006723 |
| verify-rq 无派生 | 3.825474901 | 4.928805618 |
| bad-independent 拒错件 | 3.485612019 | 4.962181999 |
| bad-rq 拒错件 | 3.412743344 | 4.058738186 |
| ipc 含 rights 两次引导 | 4.402725929 | 4.331463369 |
| independent 交互、关闭、重开 | 4.636546296 | 5.038181816 |
| rq 交互、重开与宿主回收 | 6.777586218 | 9.228746416 |
| explicit 首帧、SIGTERM、退出 | 3.452408329 | 5.831192522 |
| independent-ctrl | 0.502041605 | 1.134727602 |
| rq-ctrl | 0.836569641 | 1.171363990 |
| explicit-ctrl | 0.480398014 | 0.604495071 |
| ipc-ctrl | 0.262194013 | 0.352964566 |

d1 的 14 例逐项计时与实测报告一致，最长 epoll 7.736583963 秒。保留 r1 显式首帧失败 30.523118576 秒及其控制组中止 0.168548087 秒，七个反例当时未执行。f1-rq 13.953777587 和 f2-ipc 10.618299977 秒均为超限失败。后续来宾把短日志与换行合并写出，逐例用新私有 ESP 在 tmpfs 运行，复读验证和清理均计入。g2-rq 最慢，用例内清理 0.024637796 秒，外层离上限约 0.77 秒。不得把两轮通过推及其他负载或机器。

## 文档改面与收尾

- 无阻断项。核准设计 06 的实测范围、K-02 阶段状态、实测报告、[债务台账](../plans/DEBTS.md#zcore-qemu-142) 和实验复现说明。没有改变 [Linux 应用启动合同](../specs/release/linux-app-launch.md) 的参数、校验、宿主发现、5 秒期限或断连行为。无 SD 增量，`supersedes_spec_components: []`、`new_spec_components: []`、`touched_goals: []`。
- 保留单窗口 fb0 的限制，480×680 独立窗在 800×600 下底缘裁切。完整 Weston / DRM、通用 CLONE_VM、文件中途截断、信号、权限、多核、完整桌面和其他 ISA 均未签收。补丁只用于隔离实验。
- 复审时 `origin/main` 的 `6e6541431e58b1a76b29cdcd30cb7fa39d6d1ec1` 已将 127 用于已归档的 ACS 剪贴板，且其报告、复审均存在。**核准主控在同步后按仓库取号器为 zCore 无语义换号**，仅调整该计划、报告、复审的规范路径、对应文档引用和状态，保留 ACS 原文、原实验标识、历史提交、证据路径和本次批准基线。若实施、输入、验收语义有变，须复核受影响部分。
- T-09 由主控负责同步后核对子模块健康、合入候选差异及回归、状态与链接、归档、推送及远端核验。本次终审不代签这些收尾步骤。
