# PLAN-125 · StarryOS x86_64 原生程序与 Counter 独立复审

## 第一轮 · 2026-12-26

**needs_fix**。两端实测支持原生程序、独立窗和 RQ 窗的运行结论。自动验收会漏掉整组断连画面，最小来宾自动用例也超过单例时限。K-01 保持待验收。

- `stage: review` · `review_scope: final` · `plan_revision: 1` · T-06 · `next: work`。由主检出负责人将 [Plan](../plans/125-starryos-x86-64-native-counter.md) §9 补入收据，重开 T-02、T-05 及相应验证，保留其他证据。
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
