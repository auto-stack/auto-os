# PLAN-125 · StarryOS x86_64 原生程序与 Counter 独立复审

## 第一轮 · 2026-12-26

**needs_fix**。两端实测支持原生程序、独立窗和 RQ 窗的运行结论。自动验收会漏掉整组断连画面，最小来宾自动用例也超过单例时限。K-01 保持待验收。

- `stage: review` · `review_scope: final` · `plan_revision: 1` · T-06 · `next: work`。由主检出负责人将 [Plan](../plans/archive/125-starryos-x86-64-native-counter.md) §9 补入收据，重开 T-02、T-05 及相应验证，保留其他证据。
- 复审人为 Codex 独立代理 `/root/review125`，未参与实施。只提交本评审。原始证据位于 `D:/autostack/plan-artifacts/plan-125/`。本轮重放主机检查与 WSL 探针，逐帧复核既有来宾材料。未重启 QEMU、重编译、重装镜像或重跑发行构建。
- 批准基准为主检出 `72be6d1a271eecf42ecdead2313598913eb49952` 的 r1 §§1–8，计划文件 Git blob `5cf42767b72402050f25a1eafb6233998d0464a0`。比对取号后原案，验收条件未变。实作专树 `D:/autostack/.wt/os-125/auto-os`，分支 `plan-125-dev`，祖先基面 `117a1b11839b0a24a3636dac5c5a6a661235b075`。开始及签署前 HEAD 一致，工作区干净。
- `reviewed_commit: c4a25a95ea2b1afa0cb15b5fe37cc769b18ede49`，其中实施代码至 `cdccbc8`。以下行号对应此提交。

### 必修项

**F1 · AC-05 / V-05、V-06 / T-05 · 中断画面缺失仍通过。** [check_results.py 第 124–156 行](../../experiments/starryos/check_results.py#L124) 只要求独立和 RQ 两轮各七张图。显式宿主的 `rq-interrupt.png` 由 [interact.py](../../experiments/starryos/interact.py#L47) 在确认 0 后保存，却未进入必需列表。§5 第 5 项要求留存每步画面，AC-05 要求缺证据时失败。

在 `starry/a7` 原件上按 `python -B check_results.py "$D" --run a7` 的参数调用 main。测试时只在内存过滤 `events.jsonl`，删除所有 `frame.startswith("rq-interrupt")` 的记录（pending、hover、最终帧），保留串口和其余项。预期拒绝，实际 rc 0。检查器此时也不会读取相关 PNG。删除 `rq-plus2.png` 的记录则正确拒绝。修复应保留正常记录，要求最终断连前图属于本轮、在 RQ 重开关窗之后、可见初值 0，允许没有可选的 pending 和 hover。回归要覆盖缺失、错误画面、顺序错误及完整阳性对照，并重放 a7、a8 和新一轮冷启。

**F2 · V-02 / T-02 · 新增最小来宾自动用例超时。** [boot_native.py 第 13–70 行](../../experiments/starryos/boot_native.py#L13) 一次执行会复制盘、注入文件、起 QEMU、等提示符、自动运行 ELF、判定原生结果并回收。按 [README](../../experiments/starryos/README.md) 的 `python3 -B "$E/boot_native.py" "$EFI" "$OVMF" "$BASE" "$O/inputs/payload/hello-ac.elf" "$O/minimal" --kvm`，同版 q35、QEMU 6.2、KVM、3 GiB、2 vCPU，实施报告记录 33.053 秒，rc 0。该自动测试包装器连同准备、子进程、等待及清理超过 auto-plan-review 引用的 test-discipline 单例 10.000 秒门。上游已有用例耗时和有人操作的会话总时另列。

须保留首测成本及完整冷启动事实。可优化该入口，或将环境制备、通用来宾启动与已就绪来宾上的自动验证真正分离。复测需绑定本轮来宾身份和同一 ELF，涵盖命令、双流、退出、断言与清理，给出全程和自动用例各自的实测时长。不得截去仍在用例中的等待或降低判据。AC-02 的字节结论已成立，计时仍需关闭。

### 验收核对

| 范围 | 独立核对及观察 |
|---|---|
| AC-01 / V-01 | 重验 [D06 r05](../reports/plan-109-freeze.json) 归档与展开目录，6 应用、35 文件。Aunix 的只读 ISO 记录对应发行仓 `936e5b7`，七件清单 `5cd05abe…` 与冻结文件一致。TGOSKits 两检出指向 `79fe50912188a2067acfe85d2a0b1c706cb39c96`，实际 AutoOS 案例目录与专树逐文件一致。图形 EFI `139fa3c1…`，固件 code/vars `7040790a…`、`5d2ac383…`，Alpine 包 `9b5e6515…`。核对 `control/{rust2,glibc2,wayland4}.log` 的实际 xtask、启动和成功输出，Rust TEST PASSED、glibc 七项 RC=0、Wayland 11/11。Rust/glibc 另有 runs.status 各 0，Wayland 的 rc 0 引用实施报告和正常结束日志，未单独重取。错架构和摘要均被拒。 |
| AC-02 / V-02 | 对 AutoLang `4e0745ae68` 的源码和 Cargo.lock 重算摘要，对读 dev 构建日志及 readelf。2376 字节的 ELF `11877c66…` 是 x86_64 ET_EXEC，入口 0x201218，无动态段或解释器。Aunix、StarryOS 最小盘及 a7/a8 的串口均为 `48656c6c6f2c20776f726c64210a`、空 stderr、rc 0。WSL 同件重放结果一致。另见 F2。 |
| AC-03 / V-03 | 顺查 `linux_pkg.rs` 的 resolve_and_verify、verify_only、ensure_session_rqhost 和 child.wait。两端预检均无启动，私有副本偏移 64 改一字节后摘要 `80ccfd74…`、rc 1。对照 AutoUI `6b3cde565` 本地传输。ipc.c 在 fork 后独立打开锁和共享文件，Aunix 1873/1874、a7/a8 各 185/186，UID 1000 双向核对，写回互见，冲突拒绝、释放后重取。串口可见实际 libc、libssl、XKB、Wayland 和加载器映射。 |
| AC-04 / V-04 | 逐帧复核 Aunix 08–14、a7/a8 的 independent 系列并对照进程。均见 0→1→2→复位 0，关窗、重开 0、退出 0。Aunix 1907→1961，StarryOS 两轮均 229→256，无 RQHost 启动。 |
| AC-04 / V-05 | Aunix 16–23、两轮 rq 系列同样完成交互，自动宿主/客户端分别为 Aunix 2005/2008、2071/2081，a7 283/290、327/332，a8 282/288、326/330。核对 UDS、应用通道、进程、端点、正常退出后的消失，StarryOS 另有 subreaper 实取 waitpid 两个 rc 0。显式宿主/客户端 2123/2139、366/379、365/378 均先接管并绘制，再定向 SIGTERM，宿主 143，客户端 HostLost、退出 0，无独立回退。正常关闭也可能出现 HostLost，已按顺序区分。 |
| AC-05 / V-06 | 上游 rootfs.rs 为每轮复制基础盘，a7/a8 使用 `rootfs-YJLfjj` 和 `rootfs-0AoDiu`，独立引导和私有会话。两轮依赖清单 `d97eedf3…` 相同，含 337 件 GNU 树、119 个 APK。逐项重验两轮各 23 份文件、Aunix 33 份及报告双图。两轮现有反例均正确拒绝。新增反例 F1 阻止签收。 |

### 本轮实测及复用边界

定向重放，未启动统一回归或其准备构建，无资源等待。主机 Python 3.14.2、Pillow 12.3.0，`-B`，无隐式编译。总时含进程，未拆分的阶段记为未分测。

| 入口 | 结果 | 准备或发现 | 执行及清理 | 总秒 |
|---|---|---|---|---|
| experiments/starryos 下 unittest discover，计时 TestResult | 12/12，跳过 0 | 发现 0.0681383 | 测试 0.095，含各项清理 | 0.3170991 |
| check_d06_candidate.py --stage --pack | 通过 | 无构建 | 未分测 | 2.660818 |
| check_results.py --negative-controls，a7 / a8 | 各 1 阳性、9 拒绝 | 无构建 | 未分测 | 0.2917377 / 0.2662548 |
| 真实 a7 内存删项，main 入口 | 1 阳性、6 正确拒绝、1 漏检 | 无构建 | 见下 | 0.7201103 |
| 证据清单、源码与锁、七件、ELF 正反例、串口及依赖复核 | 通过 | 无构建 | 未分测 | 1.087155 |
| WSL native.sh 与预制 ipc | 2/2，无跳过 | 第一次仅路径展开错误，0.1904579，改用绝对路径 | 0.016 / 0.001 | 0.1928263 |

新增用例逐项秒数包含 setup 和 cleanup，均低于 10 秒。

| 模块 | 用例与断言 | 秒 |
|---|---|---|
| test_check_results.EvidenceTests | test_bad_native 空、错码、多字节、stderr、重复 / test_native 正常 / test_same_process 同 PID / test_upstream_only 仅上游 / test_wrong_run 旧轮次 | 0.00021260 / 0.00002980 / 0.00029770 / 0.00014160 / 0.00002020 |
| test_prepare_inputs.NativeAdmission | test_changed_byte 摘要 / test_dynamic 动态段 / test_interpreter 解释器 / test_non_executable_entry 执行权限 / test_preserves_existing_output 保留原件 / test_truncated_table 截表 / test_wrong_architecture 架构 | 0.02136220 / 0.01287240 / 0.01374320 / 0.01044620 / 0.01244130 / 0.01211410 / 0.01111890 |
| a7 定向复核，未新增仓内测试 | 完整 / 缺断连图组（漏检） / 缺第二次递增 / 缺宿主 wait / 缺来宾身份 / 缺首帧日志 / 缺宿主退出 / 缺信号 | 0.1232130 / 0.0986312 / 0.0705371 / 0.0043677 / 0.0031320 / 0.0078738 / 0.0082748 / 0.0054033 |

复用[实施报告](../reports/plan-125.md)中的冷启动及人工走查时间。a7/a8 集成 102.179 / 65.594 秒，逐窗工具最长 2.640 秒。另核实 WSL 旧 gnu-full 含 .uuid，干净 gnu-replay 摘要为 `308114a7…`，与两轮的 GNU 部分一致。上游 controls 当前部分链接以同内容普通文件存在，含两个 OpenRC 入口，历史实测有正常运行时就绪记录。图形来宾所用 tgoskits 无此差异。实际 QEMU argv 在 `-nic none` 后仍含上游追加的用户态网络设备，能确认 APK 离线安装和无宿主显示透传，不能据此声称来宾完全断网。

### 文档与合入条件

本次差异限于实验、报告和[平台限制台账](../plans/DEBTS.md#starryos-qemu-125)。未改包、Linux 启动、RQ 协议、内核或产品接口。无 SD，`supersedes_spec_components: []`、`new_spec_components: []`、`touched_goals: []`。未写旧账本。后续仅更新[设计 06 §1.1](../design/06-low-power-devices-and-kernel-roadmap.md#kernel-ports)、[K-01](../roadmaps/autoos-kernel-ports.md#k-01) 及相关进度和反链。限定 q35、x86_64、单应用、Weston DRM/pixman、图形 root 会话及单独的非零 UID 探针，保留机型、首帧及无托管回收限制。

T-07 未放行。须修复 F1、F2，提交修复及实测后再独立复审。通过后由合入负责人执行受影响范围回归、组合子模块健康检查、文档增量及债务核对，更新路线、归档和反链。不得从本轮推断完整桌面、安装盘、ARM64 或 zCore 已验证。

## 第二轮 · 2026-12-26

**pass**。F1、F2 关闭，V-01～V-06、AC-01～AC-05 通过。T-06 完成，下一步为 T-07 合入验收。结论仅覆盖本计划的 x86_64 q35、单应用和最小图形会话。

- `stage: review` · `review_scope: final` · `plan_revision: 1` · `outcome: pass` · `next: merge`。本轮仍由独立代理 `/root/review125` 执行，仅提交评审记录。主检出负责人维护 Plan §9 与状态。
- [Plan](../plans/archive/125-starryos-x86-64-native-counter.md) 基准 `8bda748d2301f7d013e92775e4f7a20c1038a3ba`，文件 Git blob `bc440037e78552e28a47e5c27b696ec60192a50c`，相对首轮仅增加 §9 收据。专树 `D:/autostack/.wt/os-125/auto-os`、分支 `plan-125-dev`、基面 `117a1b11839b0a24a3636dac5c5a6a661235b075`，已复核祖先关系。首轮评审提交 `9f16984`，修复 `1cd936f966c03ddc1efa08e6528f1d75cd52d38f`。
- `reviewed_commit: bcfa4c61374139fd7988e3177a719b78da4b87e6`，检查前与签署前一致，工作区干净。复审直接检查修复差异并重放反例。新冷启由实施负责人执行，我核验原始产物、计时、串口、屏幕和控制样本，未另开虚拟机。

### 修复验证与验收边界

**F1 已关闭。** [检查器](../../experiments/starryos/check_results.py#L125) 对同一份 PNG 字节校验摘要并读取像素。显式断连的最终图须在自动宿主关窗后、属于本轮且显示 0。在 a7 重放首轮的原始删项操作，现为 rc 1、`missing frame rq-interrupt.png`。去掉可选诊断图仍通过。对 review1 额外将中断图换成同轮的“窗口未登记”画面或数字 1，同时重算摘要，均在计数检查失败。与 rq-end 时间相同、轮次不符、缺失、摘要错误也分别拒绝。

**F2 已关闭。** [开机入口](../../experiments/starryos/boot_native.py) 单独制备来宾，检查控制台前置条件，提供独立串口和 QMP，不执行测试命令。[原生检查](../../experiments/starryos/probe_native.py) 从已就绪提示符开始，检查架构和系统身份，只读本次命令追加的输出，核实 ELF 摘要、完整双流和两级退出状态，最后请求 QMP 退出。实查 `starry/minimal-review3` 的 start、ready、probe、stop，准备 13.559915160 秒，完整自动用例含等待关机 0.986517516 秒，低于 10.000 秒，全程 14.547986951 秒。两进程均 rc 0。实查 WSL 暂存的 ELF 和 native.sh，EFI 与图形盘同为 `139fa3c1…`，会话结束无遗留控制管道及 QMP socket。首版超时、错误基础盘、ringbuf 未返回、错盘预检拒绝记录均由[报告](../reports/plan-125.md)保留。

| 验收 | 本轮结论及证据 |
|---|---|
| AC-01 / V-01 | 上游、AutoLang、D06、Aunix 冻结输入和检查逻辑未变，沿用第一轮的逐项对照。再核 TGOSKits `79fe50912188a2067acfe85d2a0b1c706cb39c96`、案例目录及 EFI。review1 的根盘副本 `rootfs-TtJ3Cx` 区别于 a7、a8，启动于 05:59:21.034880011 UTC。三轮依赖清单均为 `d97eedf3…`。 |
| AC-02 / V-02 | 最小来宾和图形冷启均为同一 ELF `11877c66…`，stdout 14 字节、stderr 空、rc 0，对照 Aunix 一致。F2 关闭。 |
| AC-03 / V-03 | review1 两模式预检成功，坏件摘要不符、rc 1，UID 1000 的 185/186 互验，双向通信、共享写回、锁冲突与重取均有记录。GNU 加载器和库映射可追溯。 |
| AC-04 / V-04、V-05 | 核对 review1 全部 18 张图、事件、实际启动路径和进程表。独立 229、256，自动 RQ 283/287、327/331。均显示 0→1→2→复位 0，关闭后重开 0，自动宿主等待状态 0。显式 365/378 见接管、首帧、断连前 0，SIGTERM 后宿主 143、客户端 HostLost 后退出 0，8 条 PID 消失记录齐全。初次 RQ 先显示占位页，移入指针后才显示数字，保留该项债务。 |
| AC-05 / V-06 | 三轮均通过完整检查且各拒绝 12 个反例。review1 实际命令行为 KVM、q35、快照盘、独立 QMP，无宿主图形透传。xtask 96.572 秒，其中 QEMU 67.14 秒，rc 0。五次逐窗工具分别 2.888、1.005、2.844、1.011、2.819 秒，首次 RQ 等画面另耗 4.925 秒。F1 关闭。 |

### 本轮实际执行的复核

主机 Python 3.14.2、Pillow 12.3.0，`-B`。均为定向复核，无准备构建、统一调度或等待。总时含进程。未单列的启动、发现和清理未分测。以下模拟仅用于测试判断条件，真实来宾结论依据上述原始冷启动记录。

| 范围 | 结果 | 总秒 |
|---|---|---|
| check_results.py --negative-controls，a7 / a8 / review1 | 3 个阳性通过，36 个反例拒绝，无跳过 | 1.1060767 / 0.9007810 / 0.9083875 |
| a7 入口删项重放 | 2 阳性、8 拒绝 | 1.2755561 |
| review1 入口替换事件及像素 | 1 阳性、7 拒绝 | 1.4326414 |
| SHA256SUMS 与原始时戳、依赖、串口 | 最小盘 9 件，a7/a8 各 23 件，review1 26 件，全部匹配 | 0.5347957 |
| probe_native.probe 串口记录重放，模拟 I/O | 1 阳性、8 拒绝，已连接路径检查 quit。首次测试环境缺 Windows AF_UNIX 常量，0.3961043 秒未进入探针，补齐模拟后重放 | 0.3486814 |
| WSL 文件、TGOSKits、EFI 及会话清理检查 | 通过 | 5.6813013 |

逐项墙钟如下，单位秒，已含各项测试准备和恢复。

- a7 完整、缺中断组、缺第二次递增、缺 wait、缺身份、缺首帧日志、缺宿主退出、缺信号、仅去诊断、仅去最终图依次为 0.2053888、0.1297407、0.0881932、0.0067789、0.0039710、0.0081417、0.0081834、0.0097078、0.1399902、0.1359255。
- review1 完整、同一时间戳、跨轮、缺组、占位图、非零计数、摘要不匹配、文件不存在依次为 0.2006241、0.1663216、0.0105860、0.1302313、0.1546710、0.1488113、0.0113587、0.0102137。
- 原生检查完整、未就绪、只有旧结果、错摘要、多一字节、非空 stderr、程序失败、脚本失败、重复结果依次为 0.0020563、0.0003061、0.0015718、0.0019216、0.0020869、0.0019483、0.0024403、0.0020529、0.0019737。

### 冻结文档增量与剩余门

无规范或产品合同增量，`supersedes_spec_components: []`、`new_spec_components: []`、`touched_goals: []`。T-07 只按实测进度更新[设计 06 §1.1](../design/06-low-power-devices-and-kernel-roadmap.md#kernel-ports)、[K-01](../roadmaps/autoos-kernel-ports.md#k-01) 及相关摘要、归档和反链。保留[平台限制](../plans/DEBTS.md#starryos-qemu-125)，包括旧机型、首帧及无托管回收差异。图形会话用 root，IPC 探针单独降权。上游仍追加用户网络，本次只证明离线装包。未验证完整桌面、安装、ARM64、实机或 zCore。

合入负责人仍须在集成基线上完成相应回归、应用子模块健康检查、适用债务及文档核对，随后归档。复审本身未执行合入、推送或发布。
