# PLAN-158 r1（原实施编号 PLAN-156）· Spark ARM64 GNU 与进程通信独立复审

2026-12-30（2026-12-31 三审通过并合入协调编号 PLAN-158）· `review_scope: final` · [归档计划及验收标准](../plans/archive/158-spark-zcore-arm64-linux-abi.md#ac) · [实施记录](../reports/plan-158.md#full01) · [复跑说明](../../experiments/zcore/arm64/abi/README.md)

**终审结论为 `needs_fix`，退回 work，保留 4/9 项。** 十轮真实冷启动及既有正反例复跑完成。线程栈保护请求被空成功截断，进程退出时地址空间仍有强引用环。两批各有 13 项矛盾证据被误收，历史工具索引也存在链接准入缺口。重开 T-01、T-04、T-05、T-08、T-09，暂停合入、归档及推送。

## 审查对象和责任

- 指定独立终审为 Codex 新上下文 `independent156`。另由 `arm156` 核补丁和退出路径，`proof156` 核验据及反例。三个上下文均未参与实施，只读检查。曾参与实施的主会话负责调度机器、运行命令、保留新样本及整理文档。终审者对提交及新样本独立判断，未在旁另开一套虚拟机。
- Spark 独立主检出 `~/autostack/spark-k05/auto-os`，实际审查树 `~/autostack/.wt/os-156/auto-os`，分支 `plan-156-dev`。基线 `71997c5c9e83deaa71b4066aa193f3cb210374a8`，`reviewed_commit: 569b660a60d23ee10f27abe07e692ad02253aa08`，树 `6c12151f371de29f42b6f27ccf472e878339259b`，计划 blob `8c3532bee5c3e8e7279db05575ea3cf7c635f2bb`。实施取证代码 `fff676c50d64b03750e1fd6e30339c4c8f8dc122` 之后仅变更文档。复审文档和计划回执各自单独提交，不改变受审提交。
- 获批 r1 计划原文 SHA-256 为 `9a0a974014f0fa917f9c59f66931d578e3860d0a65e29ad3a66215906ec0849b`。对两版计划执行 `sed -n '/^### 6.1 /,/^### 6.2 /p;/^## 7\./,/^## 8\./p'` 后的 SHA-256 均为 `d5664aa1070d17e42d3932a543c6ec54b0be77f31c1c6cda9676275dda44f30d`。按用户批准的 §10 单独计时，QMP 10、Aunix 180、TCG 60、KVM 30、清理 5 秒，离线用例与每条离线测试命令均限 10 秒。
- `P=~/autostack/plan-artifacts/plan-156/auto-os`，`R=$P/review156-01`，`D=experiments/zcore/arm64/abi`。下文区分 `P/full01` 实施原件、`R/full` 复审新批次和 `R/baseline` 七补丁首错复现。输入沿用 `P/c01/manifest.json`，SHA-256 为 `2915e8f7427c411076dcdd0b18149025c7c0b31e141f186d3a172456ab66dbb9`。载荷 payload03 的主 PIE 为 `db7d12997a80104475b8340a5e323a61c46912f49fc1fea3fb0d5828f48d96c1`，静态 ELF 为 `83e2380fad6676a93eb2f49f0b9994f162931d9602787710e498b8c10367e36d`。
- 依赖按计划 §3 核对。Aunix 1097f41，auto-lang 823efda，zCore 8de51f4，私有 QEMU 8.2.2，GCC 15.3.0、binutils 2.46、glibc 2.42-100、nightly-2026-09-01。检查显式制备、缺件分支、ELF 和运行库闭包、Aunix 写层与只读 vdb、内嵌 SFS、EFI 回读。复审直接使用锁定的 debug 单核内核，运行及检查未触发编译。没有更改 ACL、主检出文件、桌面工作树或其他仓源码。

## 补丁和真实调用链

[原七份补丁](../../experiments/zcore/arm64/patches/README.md)和[五份增量](../../experiments/zcore/arm64/abi/patches/README.md)按序累积。下表中的开发期对照沿用原始首错和相邻成功记录，未把它们计入新批次，也未重新构建各中间内核。

| 补丁 | 代码审查与对照 |
|---|---|
| 0001 | 调度器跳入 Rust 前为指针补齐 SP，对应 up01 首次 write 的 u128 对齐断言 |
| 0002 | 字符串和向量之间补齐，保留 argc。r01 用户态 70 与 r02 进入 BSS 写可区分 |
| 0003 | ARM64 裸机 ET_EXEC 按链接地址映射，VMAR 偏移扣原点。r02 写 0x230460 与 r03 正例 |
| 0004 | 末线程退出、异常与 wait 编码，复用 trap 原因。exit7 和 UDF 分别核 1792 和 4 |
| 0005 | 核页数、内嵌盘拒写、IRQ 回调和真实睡眠，检查外盘身份反例 |
| 0006 | KVM 的 HLT 首错改经 PL011 高地址输出，按 02/03 帧重拆文本 |
| 0007 | 仅裸机测试调度器空闲轮询。仍要求睡眠阻塞和 IRQ30 唤醒，不采样寄存器 |
| 0008 | GNU 预检、主程序与解释器映射、栈和 auxv、直接 exec、文件与权限。before01 的节解析首错和 rg01～04 的 mmap、rseq、mprotect 对照。见 F-01、F-02 |
| 0009 | clone3 回退、x3 TLS、x4 child_tid、清零及 join，按队列锁处理比较、超时和掩码。rg05、rt01～05 与 t03more 定位误唤醒。线程栈见 F-01 |
| 0010 | WNOHANG、最近 subreaper、父引用、通知、释放文件和定时换算。p00、rp01 到 rp02 区分 GNU fork、wait 和托管。退出释放见 F-02 |
| 0011 | UID/GID 与两端凭据快照、路径流、打开对象和表项分离、SCM_RIGHTS 队列。i00、ri01～04 追踪降权、目录、建连和锁竞争 |
| 0012 | 文件系统和 inode 定位同时活跃的 VMO，按打开对象竞争锁。ri04 误成功、m00 第二页与联合超时、rm01 通过显式清理。见 F-02、F-03 |

## 按验收标准复核

下列真实场景均从监督器、双流、进程和内核事件复算。用例本身达到预期与检查器能否拒收相反证据分列。F-03 的反例均来自隔离变异，未指认两批原始串口发生过拼接。

| 验收 | 本次正反例和主要入口 | 复审判定 |
|---|---|---|
| AC-01 · V-01 | `replay153.py` 对四批各十轮核旧清单，路径单测含换字节、另一个缺项。新清单 `admission.py`、`kernel.py` 核 ELF、私库、解释器、libc、盘及代码差异，坏架构、漏依赖、同名替换、旧 SFS 被拒 | 输入吻合，旧路径准入仍有 F-04 |
| AC-02 · V-02 | `elf_check.py` 和 `events.py` 核直接 exec、入口、栈、auxv、文件映射、构造及零填充。nointerp / wrongarch 分别 ENOENT、ENOEXEC，旧映像仍可操作 CLOEXEC fd。nolib 由 ld.so 报错，退出 127、状态 32512 | 来宾对照成立。§5.2 实际回退及装载验据见 F-01、F-03 |
| AC-03 · V-03、V-04、V-05 | `guest/` 与 `elf_check.py` 核多线程 TLS、坏 DSO 串值、无效 clone、tryjoin、join、清零唤醒、普通与位掩码唤醒、错值、零掩码、相对与绝对到期 | 线程栈假成功，原始 TID 和超时入队误收，见 F-01、F-03 |
| AC-04 · V-06、V-07 | wait、adopt 结合 `events.py`，WNOHANG 两路、指定次序、exit 7、UDF 4、二次等待 ECHILD、托管前后父 PID 与孙进程状态 2304 | 真实回收符合，启用托管的原始参数可冲突，见 F-03 |
| AC-05 · V-08、V-12 | `ipc_check.py`、`ipc_events.py` 核 UID/GID 1000、提权 EPERM、重复 bind、双向凭据、异 UID 握手拒绝、同 UID 重连和联合接管 | 流及身份符合，联合 EOF 取证见 F-03 |
| AC-06 · V-09、V-10、V-11、V-12 | rights、map、lock、joint 检查坏 fd、队列截断和断开、偏移、CLOEXEC、两端独立建图、第二页、私有写、超长拒绝、重复持锁、最后关闭及第二轮重新交接 | 显式路径通过，退出释放及对象事件不足，见 F-02、F-03 |
| AC-07 · V-13、V-14 | 五个完整来宾各运行原 Auto ELF，stdout 为 `48656c6c6f2c20776f726c64210a`，14 字节，stderr 空、双 EOF、状态 0。另五次 KVM 依次核错外盘、stdout 末加 00、stderr 单字节 48、状态 1792、UDF 4 | 既有用例通过。跨批拼接、冲突事件与时限凭据仍可误收，见 F-03 |

## 需修复的发现

### F-01 · pthread 栈保护请求被空成功截断

**§5.2，T-04、T-05，AC-02、AC-03。** 在 `P/src/adapted/linux-syscall/src/lib.rs:153–156`，原有的 `Sys::MADVISE` 分支记录未实现后直接返回 `Ok(0)`。0008、0009 打通的新 GNU 线程路径实际使用了它。以 `P/full01/cold1/kernel.log:3174–3179` 为例，PID 1142、线程 1147 先映射可写栈，再对 0x51f000 开始的 0x10000 字节发出 nr=233、advice=0x66，内核未安装保护却报告成功。

锁定的开发头 `bits/mman-linux.h:116` 将 102 定义为 MADV_GUARD_INSTALL。对计划 §3 的 libc 运行 `objdump -d --start-address=0x937d8 --stop-address=0x93a2c`，pthread_create 在 0x937e0 传 0x66，0x937e4 调 __madvise，0x937e8 仅在非零时转 0x93a10，随后于 0x93a24 调 __mprotect(PROT_NONE)。其他 DSO 的 mprotect 成功不能证明线程栈完成此回退。

两批各四次完整 zCore 启动，每次 7 次 0x66、8 次 MADV_DONTNEED（4），合计每批 60 次未实现却返回成功。每批 28 次保护请求，未见一次同范围 nr=226、PROT_NONE 回退。新证据示例为 `R/full/cold1/kernel.log:3177–3179`，逐次参数和计数在 `R/observations.json`。

修复时按 advice 给出真实行为或合适错误，针对每一块栈核同线程、地址、长度、返回及随后的有效保护。保留 glibc 原件、坏 TLS、创建和 join 的实机对照。增加未实现却报成功、错误后未回退、回退范围不符的拒绝测试。此要求仅针对已触发路径。

### F-02 · 退出清理遗漏 GNU 地址空间

**§5.3，T-08，关联 T-06，AC-06。** 这是代码路径及用例覆盖结论，未动态量出泄漏页数。相对 `P/src/adapted`，`linux-object/src/loader/gnu.rs:149–159` 为 PIE 和解释器调用 allocate_at。检查 `zircon-object/src/vm/vmar.rs:53,65–66,160–170` 可见子区的 parent 和父区的 children 都持有 Arc，父区还持有 mappings。即使进程已被 wait，单纯放掉进程的根引用也不能解开该环。VMO 注册表的弱引用不改变这条路径。

同文件 379–413 的 destroy/clear 能拆环，但 `linux-syscall/src/task.rs:355` 只在下一次 exec 前清理。顺查 exit、exit_group 和致命异常进入的 `linux-object/src/process.rs:467` 及 `zircon-object/src/task/process.rs:207–246`，只见文件、子进程、线程、句柄和作业的处理。现有 `D/guest/ipc.c:402–438,531–572` 主动 munmap，`D/ipc_events.py:169–180` 要求显式清空，因此本次 map、joint 通过无法检验自动释放。

最小复验应让 GNU 子进程关 fd、去名并留着共享映射退出。用退出和 wait 前后的对象身份、活跃引用或可复算的销毁记录，确认退出方已释放、存活对端仍能访问、最后一方退出后对象消失。对照主动解除、正常退出和已有致命退出路径，确认不会提前清除仍在使用的映射。同名新文件全零只验证新 inode 的隔离。

### F-03 · 复算接受跨批片段和相互矛盾的原始记录

**§6.2、V-14、T-09、AC-07，涉及 V-02～V-13 对应取证。** 在 `P/full01`、`R/full` 各做一遍。两次均有 13 项误收。未变原件、未改副本、复原后的整批都接受，已知负控均命中 `exec syscall`。初验 `R/{work-extra,fresh-extra}` 对 write、tid、queue、prctl、splice 调用 suite，其他项走 one 加全部轮次的 distinct。主会话另对每个变异都调用整批 suite，见 `R/{work-whole,fresh-whole}`。下表为后一组。四组结果一致，各目录的 `observations.json` 留有实际偏移、改动、摘要及秒数。

复现时沿用 [controls.py](../../experiments/zcore/arm64/abi/controls.py) 的 Replay，先执行 positive，再在隔离副本一次只改下表一项。用 replace 或 regex 同步修改串口对应通道、serial.raw 和 process.json 的 logs，重拆 PL011，更新外层索引。只改进程记录时用 process。确认改动地址被读取、索引变化，复原后再跑下一项。默认轮次 cold1，数字为两批实测定位值。导出绝对路径 P、R、D，执行 `timeout 9.94s python3 -B "$R/whole.py" "$R/full" "$R/新目录"`，替换第一个参数为 `"$P/full01"` 即检验反向拼接。实现修复后宜按角色定位 PID 和 TID。

| 输入 | 单项变化，预期均应拒绝 | 实施样本秒 | 复审样本秒 | 实际 |
|---|---|---:|---:|---|
| write | hello 1054/1059 的 nr=64 返回 14→0，stdout 保留 14 字节 | 0.203788 | 0.203972 | 误收 |
| exec-fd | nointerp 1099/1104 的 nr=67 返回 33→EBADF，旧映像却报回读成功 | 0.202548 | 0.203161 | 误收 |
| map-fd | load 1069/1074 的 nr=222 私库映射 fd 从 3 改成 -1，路径及成功地址不变 | 0.208550 | 0.203484 | 误收 |
| tid | threads 1215/1247 的 nr=178 返回 1247→1250 | 0.202096 | 0.205704 | 误收 |
| queue | 删除 1257/1262 的绝对等待入队行，地址 0x220014、mask=1、value=29 | 0.204425 | 0.207335 | 误收 |
| prctl | adopt 的 nr=167 命令 0x24 参数 1→0，仍报 enabled=true | 0.204552 | 0.203119 | 误收 |
| offset | rights 发送者 1533/1538 的 nr=62 偏移 2→0 | 0.203347 | 0.207471 | 误收 |
| page | map 的 PID 1636，frame 长 0x1000 的 OS156_MAP 偏移 0x1000→0 | 0.207872 | 0.203341 | 误收 |
| dup | lock 1663/1668 的 nr=23 返回 5→EBADF，后续仍持有副本 | 0.203224 | 0.209590 | 误收 |
| eof | joint 1787/1802 的 nr=63 返回 0→1 | 0.204615 | 0.208822 | 误收 |
| splice | nointerp 整段内核记录换成另一批 cold2 的同角色记录 | 0.208819 | 0.202648 | 误收 |
| one-ns | 过程 stop 改为 start + 1 ns，保留各阶段秒数 | 0.199065 | 0.196289 | 误收 |
| service | linux 串口把 os153-native.service 的 Stopped 换成 Failed! | 0.196903 | 0.196603 | 误收 |
| known-negative | hello 的 nr=221 返回成功改为 ENOENT | 0.079868 | 0.079233 | 正确拒绝 |

- [events.py](../../experiments/zcore/arm64/abi/events.py) 的 check 在 41～87 行按 fork、wait 和路径切段，未核 execve 环境的本轮令牌。对 splice，把 1028→1099 的 fork 至 status=0 的 wait 整段换掉。复审 cold1 为 2314～2398 行，来源是实施 cold2 的 2314～2400 行。目标令牌 `7a1447d8d396aecabd6226beeeba3b33`，源令牌 `436e15a2977dea2164b1f0606cd32f56`。反向替换同样误收。需把实际 exec 参数、进程角色、挑战和后续事件逐案绑定。
- [verify156.py](../../experiments/zcore/arm64/abi/verify156.py) 的 static_calls 只在独立静态轮调用。完整轮在 events.check 提前跳过 hello 和拒绝 exec 的后续核验。另查 events.py 的装载、线程、futex、prctl 路径及 [ipc_events.py](../../experiments/zcore/arm64/abi/ipc_events.py) 的 rights、views、locks 和联合流路径。trace 配对成功仍可放过含义相反的返回值。修复时从实际参数、返回和事件重建关系，交叉核对两端及监督器记录，分别给出拒绝原因。联合 EOF 和锁的 dup 同时列入 T-08 回归。
- [旧检查器](../../experiments/zcore/arm64/check.py) 第 246～248、378 行和 verify156.timing 还需核成功的服务收尾，以及 start 至 stop 区间能否容纳实测握手、来宾、清理和摘要阶段。不要把设置时间戳以前的准备时间硬加进去。保留原有乱序、超时和不完整断电负例。

### F-04 · 历史工具索引存在时绕过路径约束

**§5.1、V-01、T-01、AC-01。** `experiments/zcore/arm64/check.py:90–98` 的 inventory_input 只在旧工具索引缺失时检查替代目标的 resolve。若旧路径存在且为同摘要链接，则走普通 sha 读取。冻结清单本身完全不必变化。

在 `R/links.py` 用 Path 模拟旧绝对路径的 exists 和 is_symlink 为真，令 resolve 与 open 指向当前仓的同摘要 `tools.sha512`。调用 `inventory_input(str(OLD_TOOLS), TOOLS_LOCK)` 应拒绝，实测接受（0.000073 秒）。同摘要合法重定位接受（0.000047 秒），错误摘要拒绝（0.000003 秒）。另把 `abi/../tools.sha512` 直接传给辅助函数也被接受（0.000026 秒），后者只说明函数层缺口，未证明能改变冻结清单。原历史工作树不存在，未创建任何链接。

修复时同时检查原路径和回退路径的类型、规范化、父组件及身份。保留唯一缺项重定位和其他缺项拒绝。旧工具包本身的 `tools/usr/bin/musl-gcc` 是已存在的包内别名，须核其固定目标 `aarch64-linux-musl-gcc`，不能泛化为允许任意链接。重跑上述模拟对照、路径单测和四批历史原件。

## 实机证据和时限

`R/replay.sh` 在独立的固定提交副本逐份执行 `git apply --check --index --whitespace=error` 和 `git apply --index --whitespace=error`。每次保存 `git diff HEAD --cached --binary` 到 `R/stage-N.diff`。12/12 重放通过，原补丁和各阶段 SHA-256 见 `R/logs/patches`。第七步 `e307324f08d29726bdd03994f676209a2a501f07ecce6456323df525aa460a56` 与 PLAN-153 k07 和本计划 ab01 相同。第十二步 `13df92c7d074f55a7d24f605eb74399358d8d62f6f0e2b3846ea4b7ea65bee55` 与 c01 和 adapted 实际差异逐字节一致。

### 等待与命令

启动前检查整机负载、内存和所有进程，未见可用的统一租约。21:13:51 首次盘点，21:16:19 开始自动采样。因 PLAN-1533 和 PLAN-1535 等的编译和测试占用，直至 21:45:31 空闲，首段等 1751.764 秒。21:45:36 复查后启动正式批次。随后 summary、prior-review153-02、prior-delivery153、patches 分别等 3.034、2730.915、15.176、51.558 秒。按各自首尾采样合计等待 4552.448 秒，不计入测试。每条命令启动前确认 569b660 和干净工作树，`R/logs/<标识>.load`、`.cmd`、无扩展名日志和 `.time` 保存采样、命令、输出、状态和纳秒墙钟。运行结束再核对 HEAD 和工作树。

从实施树运行以下入口，复现时 P 保持原路径，OUT 指向 P 内新的私有空目录。依次检查空闲，不覆盖既有文件。对原实施证据复算时将 full 输入改为 P/full01、controls 输出另取新名。

```bash
set -euo pipefail
umask 077
P="$HOME/autostack/plan-artifacts/plan-156/auto-os"
A="$HOME/autostack/plan-artifacts/plan-153/auto-os"
D="$PWD/experiments/zcore/arm64/abi"
M="$P/c01/manifest.json"
: "${OUT:?set OUT to a new private directory under P}"
for t in test_zcore_arm64.py test_zcore_arm64_abi.py; do
  timeout 9.94s python3 -B -m unittest discover -s tests -p "$t" -v
done
python3 -B "$D/run.py" --manifest "$M" --suite full --out "$OUT/full"
timeout 9.94s python3 -B "$D/check.py" --manifest "$M" --run "$OUT/full"
timeout 9.94s python3 -B "$D/controls.py" --manifest "$M" --run "$OUT/full" --out "$OUT/controls"
timeout 9.94s python3 -B "$D/summary.py" "$OUT/full" --out "$OUT/summary.json"
for b in native02 review153-01/native review153-02/native delivery153/native; do
  timeout 9.94s python3 -u -B "$D/replay153.py" --source "$A" --batch "$b"
done
python3 -B "$D/run.py" --suite baseline --manifest "$P/ab01/manifest.json" --out "$OUT/baseline"
timeout 9.94s python3 -B "$D/check.py" --suite baseline --case hello --manifest "$P/ab01/manifest.json" --run "$OUT/baseline"
```

正式批次采用 Aunix KVM 四核 8192 MiB，zCore TCG Cortex-A72、KVM host 各单核 1 GiB。zCore 统一 virt、GICv2，KVM 另用 kernel-irqchip=off。各轮全新 QEMU 进程、盘副本或写层、令牌与 QMP。核实际 argv、可执行文件摘要、PID、UID、cwd、QMP 对端和七组交易、GIC 能力及 prelaunch → cont → running。十轮 present 全真，只有 reference 的 enabled 为假。全十轮自然退出，无跳过、补轮、超时、监视器寄存器采样或强杀。

`R/raw.py` 分开读两批共 20 份过程记录，复核互异 PID 和令牌、时间、串口、所有摘要及 QMP 应答。Aunix 核服务停止、System Power Off、reboot: Power down、基盘前后同摘要。zCore 从 serial.raw 独立逐字节拆分两通道，核真实 exec 环境、内嵌盘和 shutdown。另由原检查核 IRQ30、IRQ33 及阻塞唤醒。上述原件交叉复核完成后，保护页断言失败，见 F-01。`R/summary.json` 对新批次过程和日志建索引，SHA-256 为 `6b4f35cb2fd6004a0bffea6ec6f6beb59de11a3b9257f7d8fe730d5672407af6`。

### 正式十轮

复审批号 `ef7547eb2a2fda3115c29d2fe50dcf2a`，`R/full/suite.json` 的 SHA-256 为 `a53bdf334ae0b359b1d4b8fe31b47ee2104bf8a493b07cf3cf108321c6e5bcdb`。运行器整条命令用 191.698661803 秒，含每轮复核。表内单位为秒，关机从监督器结束标记到 QEMU 退出，已计入来宾。

| 目录 | QEMU PID | 准备 | QMP | 来宾 | 其中关机 | 清理 | 摘要 | 整轮 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| linux | 3148856 | 13.027926 | 0.337080 | 98.430853 | 90.806728 | 0.000009 | 6.417033 | 118.212972 |
| reference | 3152577 | 0.082731 | 0.046806 | 19.347913 | 0.031506 | 0.000014 | 0.010549 | 19.488096 |
| cold1 | 3155039 | 0.075046 | 0.045801 | 12.139460 | 0.031625 | 0.000012 | 0.010494 | 12.270886 |
| cold2 | 3156076 | 0.077793 | 0.047354 | 11.578591 | 0.031756 | 0.000012 | 0.006219 | 11.710034 |
| cold3 | 3156355 | 0.069218 | 0.047226 | 11.454766 | 0.031665 | 0.000013 | 0.010254 | 11.581558 |
| wrong-disk | 3156476 | 0.073420 | 0.045799 | 3.294579 | 0.015319 | 0.000011 | 0.003322 | 3.417191 |
| extra | 3156534 | 0.073109 | 0.047275 | 3.379652 | 0.007276 | 0.000011 | 0.003204 | 3.503314 |
| stderr | 3156627 | 0.073472 | 0.046527 | 3.179795 | 0.003189 | 0.000011 | 0.003310 | 3.303175 |
| exit7 | 3156644 | 0.072641 | 0.046909 | 3.179449 | 0.003185 | 0.000010 | 0.003113 | 3.302172 |
| fault | 3156698 | 0.073909 | 0.046939 | 3.419248 | 0.003159 | 0.000007 | 0.001869 | 3.542011 |

五次完整引导各执行 16 个场景。下表为监督器实际回收的子进程 PID 和 zCore 内核时钟的 fork 至 wait 秒数，按 reference、cold1、cold2、cold3 排列。Aunix 无逐场景时钟。场景区间不含整机准备与收尾。

| 场景 | linux | reference | cold1 | cold2 | cold3 | 四轮 zCore 用时 |
|---|---:|---:|---:|---:|---:|---|
| hello | 783 | 1054 | 1054 | 1054 | 1054 | 0.064794 / 0.029800 / 0.030844 / 0.029567 |
| load | 784 | 1069 | 1069 | 1069 | 1069 | 0.379085 / 0.236923 / 0.182293 / 0.181538 |
| nointerp | 785 | 1099 | 1099 | 1099 | 1099 | 0.080064 / 0.071348 / 0.072361 / 0.071569 |
| wrongarch | 786 | 1112 | 1112 | 1112 | 1112 | 0.047710 / 0.074281 / 0.070007 / 0.072814 |
| nolib | 787 | 1125 | 1125 | 1125 | 1125 | 0.093305 / 0.090635 / 0.086841 / 0.086220 |
| tls | 788 | 1142 | 1142 | 1142 | 1142 | 0.627834 / 0.415106 / 0.449859 / 0.409832 |
| badtls | 791 | 1178 | 1178 | 1178 | 1178 | 0.692906 / 0.442796 / 0.433710 / 0.490082 |
| threads | 794 | 1215 | 1215 | 1215 | 1215 | 0.703780 / 0.553366 / 0.427113 / 0.385601 |
| futex | 797 | 1257 | 1257 | 1257 | 1257 | 0.560344 / 0.401223 / 0.382659 / 0.390934 |
| wait | 800 | 1292 | 1292 | 1292 | 1292 | 1.104387 / 0.439448 / 0.421625 / 0.556315 |
| adopt | 812 | 1383 | 1383 | 1383 | 1383 | 0.662633 / 0.351549 / 0.348027 / 0.331812 |
| uds | 815 | 1447 | 1447 | 1447 | 1447 | 1.218068 / 0.757612 / 0.691891 / 0.674973 |
| rights | 818 | 1533 | 1533 | 1533 | 1533 | 1.180270 / 0.870922 / 0.810150 / 0.803351 |
| map | 820 | 1607 | 1607 | 1607 | 1607 | 0.894141 / 0.509307 / 0.518109 / 0.488042 |
| lock | 822 | 1663 | 1663 | 1663 | 1663 | 1.331363 / 0.577750 / 0.568287 / 0.539081 |
| joint | 825 | 1732 | 1732 | 1732 | 1732 | 1.651407 / 0.893587 / 0.904728 / 0.848330 |

### 七补丁对照

用 `P/ab01/manifest.json` 在 `R/baseline` 重新启动四次，共 17.495105558 秒。

| 目录 | QEMU PID | 准备 | QMP | 来宾 | 其中关机 | 清理 | 摘要 | 整轮 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| tcg-hello | 3421170 | 0.069409 | 0.051622 | 4.809581 | 0.015526 | 0.000010 | 0.003094 | 4.933778 |
| tcg-load | 3421201 | 0.074505 | 0.047204 | 3.240161 | 未到达 | 0.000011 | 0.002619 | 3.364558 |
| kvm-hello | 3421290 | 0.082030 | 0.045968 | 4.808538 | 0.015431 | 0.000008 | 0.002677 | 4.939283 |
| kvm-load | 3421338 | 0.075059 | 0.046842 | 3.077207 | 未到达 | 0.000012 | 0.002653 | 3.201836 |

两种加速的 hello 均经 baseline-check 通过。两次 load 的 QEMU 都返回 0，但 `{tcg-load,kvm-load}/kernel.log` 分别在 2872、2875 行开始 panic，首次错误同为 `zircon-object/src/util/elf_loader.rs:200:81` 的 Invalid sh type。未到动态程序入口。这两轮满足 T-03 首错对照，不计入正式十轮。

### 离线命令

每条均以 `timeout 9.94s` 独立执行，记录含启动、准备、子进程、断言和清理的外层墙钟。各项单测时长见 `R/logs/unit156`，输入及证据变异的逐项耗时和命中原因见对应输出目录的 `inputs.json`、`results.json` 或 `observations.json`。

| R/logs 下的命令标识 | 状态码 | 墙钟秒 |
|---|---:|---:|
| unit153 | 0 | 0.072585193 |
| unit156 | 0 | 0.075424797 |
| work-check | 0 | 1.898787458 |
| work-controls | 0 | 2.658477472 |
| check | 0 | 1.203637720 |
| controls | 0 | 2.671575857 |
| summary | 0 | 0.054428360 |
| prior-native02 | 124 | 9.943890408 |
| prior-native02-b | 0 | 8.887575672 |
| prior-review153-01 | 0 | 7.378607497 |
| prior-review153-02 | 124 | 9.945892431 |
| prior-delivery153 | 0 | 6.689597878 |
| patches | 0 | 0.980464707 |
| work-extra | 1 | 3.604985496 |
| fresh-extra | 1 | 3.614144089 |
| links | 1 | 0.078211759 |
| baseline-check | 0 | 0.638936477 |
| raw | 1 | 1.013260329 |
| prior-review153-02-b | 0 | 7.042102108 |
| fresh-whole | 1 | 4.883915793 |
| work-whole | 1 | 4.912698763 |

- `R/work-controls` 原件及未变副本各十轮，输入 4 项，证据 51 项，最长变异断言 0.058192 秒。索引 `cb107336dbef15378c879edcd28acedd90665f371eb84a18d53a049a50c633ae`。
- `R/controls` 原件及未变副本各十轮，输入 4 项，证据 51 项，最长变异断言 0.056951 秒。索引 `daaee0e9953bc697b254c89a3b8967cec6ec36211de0655186f9e49c48b27117`。

- Python unittest 两组分别执行 51/51、8/8，未跳过。原生组测试体合计 0.019 秒，ABI 组 0.026 秒，发现及清理未单独计时。work-check 与 check 各十轮复算接受。补充脚本中状态码 1 表示发现实际缺陷，未作为通过项累计。
- 四批 PLAN-153 原件最终复算 40/40。native02、review153-01/native、review153-02/native、delivery153/native 成功轮输入检查分别用 7.809002、6.190298、5.925542、6.263849 秒，含旧工具和大基盘的摘要复核。native02 首次输出尚未刷出，review153-02 首次在工具索引重定位后、inputs 完成前中止。两次均为 **9.94 秒保护截止点触发**，未得到完整通过结果，不能据此推断无截止时的确切耗时。保留原命令和 124，重试用相同时限和输入，加 `-u` 观察过程。四次有效复算均低于 10 秒。返工时关注冷读输入开销，不削弱摘要核验。
- 历史诊断 aunix01 与 before01 在 observer_end、digest_time 采集加入前生成，不补写历史时间。新批次和新七补丁基线均记录阶段时长，动态首错未达到监督器结束标记。正式整机专项时限与普通离线限额分开核对。

### 离线分项

单测为 Python 默认配置。下列为各单测本体及各变异的实际断言时长，均受上表各自含共同准备和清理的包装总时长约束。51 项取本轮完整复算，旧批次另见 `R/work-controls`。发现、各项分摊的公共准备与清理没有单独时钟。

| 单测或变异 | 检查目标或预期拒绝位置 | 实测秒 | 结果 |
|---|---|---:|---|
| AbiOracle.test_interleaved_calls | 按线程配对，拒绝串 PID、丢失、重叠 | 0.000249683 | 通过 |
| Capture.test_runtime_fault | 分辨预期缺库、内核 panic 与 LibOS | 0.002723102 | 通过 |
| Capture.test_uart_binary | 保留非分隔字节 | 0.000035022 | 通过 |
| Capture.test_uart_fragments | 拆帧、拒绝非法嵌套 | 0.018103632 | 通过 |
| Historical.test_changed_byte | 拒绝旧索引目标单字节替换 | 0.000562103 | 通过 |
| Historical.test_digest | 拒绝旧路径错误摘要 | 0.000037453 | 通过 |
| Historical.test_no_basename_fallback | 拒绝不同目录的同名文件 | 0.000030433 | 通过 |
| Historical.test_pinned | 允许唯一同摘要重定位 | 0.000162527 | 通过 |
| architecture | `EM_AARCH64` | 0.010176 | 预期拒绝 |
| missing-dependency | `guest closure` | 0.056951 | 预期拒绝 |
| old-sfs | `embedded SFS files` | 0.008777 | 预期拒绝 |
| same-name-library | `dependency/TLS /run/os153/lib/libos156probe.so.1` | 0.016023 | 预期拒绝 |
| adopt-parent | `getppid` | 0.033330 | 预期拒绝 |
| ancillary-byte | `ancillary delivery` | 0.035111 | 预期拒绝 |
| backing-file | `wrong qcow2 backing` | 0.000758 | 预期拒绝 |
| base-change | `Aunix base` | 0.000843 | 预期拒绝 |
| conflicting-exit | `exit status` | 0.031979 | 预期拒绝 |
| cross-batch | `wrong batch` | 0.000308 | 预期拒绝 |
| digest-overrun | `digest timing` | 0.000297 | 预期拒绝 |
| duplicate-case | `load executable` | 0.005998 | 预期拒绝 |
| duplicate-end | `extra supervisor records` | 0.006309 | 预期拒绝 |
| duplicate-round | `wrong suite` | 0.000074 | 预期拒绝 |
| early-takeover | `lock timeline` | 0.037749 | 预期拒绝 |
| exec-errno | `nointerp exec errno` | 0.006000 | 预期拒绝 |
| foreign-challenge | `wrong batch challenge` | 0.000291 | 预期拒绝 |
| foreign-peer | `peer credentials` | 0.033859 | 预期拒绝 |
| foreign-view | `shared offsets or private isolation` | 0.035776 | 预期拒绝 |
| guest-replay | `supervisor start, nonce or marker` | 0.006009 | 预期拒绝 |
| hello-exit | `hello static result` | 0.005998 | 预期拒绝 |
| kernel-exit | `exit status` | 0.031719 | 预期拒绝 |
| kvm-disabled | `QMP KVM` | 0.000096 | 预期拒绝 |
| late-observer | `observer after shutdown` | 0.000242 | 预期拒绝 |
| late-ready | `challenge timing` | 0.001576 | 预期拒绝 |
| linux-maps | `mapping source /run/os153/lib/libos156xxxxx.so.1` | 0.001452 | 预期拒绝 |
| linux-power | `missing or unordered: reboot: Power down` | 0.001233 | 预期拒绝 |
| mapped-file | `mapped library source` | 0.031076 | 预期拒绝 |
| omit-round | `wrong suite` | 0.000103 | 预期拒绝 |
| omitted-case | `wrongarch executable` | 0.006041 | 预期拒绝 |
| over-cleanup | `cleanup timeout` | 0.000089 | 预期拒绝 |
| over-guest | `incomplete run` | 0.000091 | 预期拒绝 |
| over-handshake | `incomplete run` | 0.000096 | 预期拒绝 |
| pl011-replay | `PL011 replay` | 0.005646 | 预期拒绝 |
| qemu-exit | `incomplete run` | 0.000102 | 预期拒绝 |
| qmp-id | `QMP reply ID` | 0.000105 | 预期拒绝 |
| qmp-peer | `QMP peer` | 0.000093 | 预期拒绝 |
| qmp-presence | `QMP KVM` | 0.000099 | 预期拒绝 |
| qmp-round | `QMP round` | 0.000107 | 预期拒绝 |
| raw-exec | `exec syscall` | 0.032254 | 预期拒绝 |
| raw-exit | `exit syscall` | 0.031821 | 预期拒绝 |
| raw-mask | `wake counts and masks` | 0.032397 | 预期拒绝 |
| reuse-pid | `reused pid` | 0.038770 | 预期拒绝 |
| shutdown | `missing or unordered: shutdown...` | 0.031432 | 预期拒绝 |
| static-exit | `static exit syscall` | 0.008732 | 预期拒绝 |
| static-write | `static write syscall` | 0.008913 | 预期拒绝 |
| stderr-eof | `hello result, stream length or EOF` | 0.006032 | 预期拒绝 |
| stdout-eof | `hello result, stream length or EOF` | 0.006021 | 预期拒绝 |
| swapped-drive | `external.img` | 0.010116 | 预期拒绝 |
| tcg-enabled | `QMP KVM` | 0.000097 | 预期拒绝 |
| timeout | `failed boot` | 0.000086 | 预期拒绝 |
| tls-value | `shared-DSO TLS contamination` | 0.008207 | 预期拒绝 |
| wait-status | `WNOHANG, direct reap or duplicate wait` | 0.008313 | 预期拒绝 |
| wake-count | `futex wake count or wait return` | 0.008196 | 预期拒绝 |
| wrong-manifest | `wrong run` | 0.000084 | 预期拒绝 |

## 债务、文档及交付条件

- [OS153-INVENTORY-PATH](../plans/DEBTS.md#os153-inventory-path) 继续开放，既有四批复算成功，仍需 F-04 及落地主检出复算。[ARM64 GNU 边界](../plans/DEBTS.md#zcore-arm64-156) 保留固定大小 RamFS 同时视图、无写回、未覆盖先映射再 fork、错位仅在 glibc 拒绝、进程内 futex、简化信号、单 fd、非阻塞锁与受控凭据等限制。这些限制不能替代 F-01、F-02 的已约定行为。[WFI 债务](../plans/DEBTS.md#zcore-arm64-153) 仍需无外部刺激地验证空闲唤醒。本轮没有验证低功耗、实体板、SMP、完整权限或 D、E 图形环境。
- 本轮核对 [设计 06](../design/06-low-power-devices-and-kernel-roadmap.md#spark-linux-abi)、[K-05 C](../roadmaps/autoos-kernel-ports.md#k-05)、两份实验说明、执行报告与台账。实施期“待独立复审”记录截至 569b660，当前状态以本复审和计划 §9 为准。返工后更新这些实测记录。未改变 [Linux 安装态启动合同](../specs/release/linux-app-launch.md)。无 SD 增量，`supersedes_spec_components`、`new_spec_components`、`touched_goals` 均为 `[]`。不写旧 JSON 台账。
- 主检出只获取远端引用。检查时 `origin/main@c852d9b326350c4e5cb8ba6f8affaf5034c5441d` 已将 ACS-15 的另一份 PLAN-156 归档到 `docs/plans/archive/156-acs15-install-and-lookup-brick-closeout.md`，并写入同名 `docs/reports/plan-156.md`。双方下一编号均为 157。此冲突与本次技术判定独立。保留两方原件，进入合入前先协调唯一编号、报告和交叉引用，保留本批次索引、旧编号及提交映射，不覆盖已归档计划。
- 下一步回 work 修复 F-01～F-04，复跑对应拒绝输入和合法对照。涉及内核与探针变更需重新冻结制品，等空闲后按 §6.2、§10 从头取得完整连续批次，再交独立复审。主线等价性、子模块健康、组合回归、归档链接、实施树清理后复算和远端交付均留给通过后的 merge。本次未合入、归档或推送。

---

<a id="review-02"></a>

## 第二轮独立终审（r1 首轮返工）

2026-12-31 · `review_scope: final` · 独立复审者：`Antigravity (Gemini Neon High)`（与 Codex 实施及首轮复审完全分离的新会话上下文）

**终审结论为 `needs_fix`，退回 work（仅重开 T-09，保留 T-01～T-08，进度 8/9）。** 首轮发现 F-01～F-04 的代码与离线证据均已关闭；但在独立冷启动新十轮矩阵的第 1 轮（Aunix KVM）中，F-03 新增的 `verify156.service()` 出现修复回归（**F-05**）：systemd 在停服输出 `[  OK  ] Stopped os153-native.service.` 同一行前打印了标准终端复位与 OSC 3008 序列，导致检查器误拒了 17/17 全部通过且正常断电的合法 Aunix 轮次。内核补丁（0001～0014）、载荷与冻结清单 `c02` 无需变更。

### 审查基线与已验证项

- 审查树 `~/autostack/.wt/os-156/auto-os`，分支 `plan-156-dev`，基线 `71997c5c9e83deaa71b4066aa193f3cb210374a8`，`reviewed_commit: 30b1612c8b1bafae249a20f4051b66cd8661c2ed`（代码提交 `76772bb`、`e194623`、`2935606`）。工作树干净，计划 r1 语义摘要仍为 `d5664aa1070d17e42d3932a543c6ec54b0be77f31c1c6cda9676275dda44f30d`。
- 证据目录 `R2=$P/review156-02`，清单沿用 `P/repair01/c02/manifest.json`（SHA-256 `5fa2c95c1407d942fcc1056417b00df7ba04f316d14e0fc7e416eb8519f3b968`）。每条命令前经 `P/repair01/gate` 确认整机无竞争构建/测试任务（等待 0 秒），无隐式编译或 release 路径，未变更 ACL。

| `R2/logs` 标识 | 覆盖目标 | 退出码 | 墙钟秒 | 结论 |
|---|---|---:|---:|---|
| `patches14` | 上游 `8de51f4` 临时副本逐份 `--whitespace=error` 重放 0001～0014；第 7 步 `e307324f…460a56`、第 14 步 `f0d6fa33…fd8f34e0` 与 `c02/kernel.patch` 逐字节一致 | 0 | 1.022661 | 通过 |
| `unit153` | `tests/test_zcore_arm64.py`（51/51） | 0 | 0.084349 | 通过 |
| `unit156` | `tests/test_zcore_arm64_abi.py`（13/13，含 F-04 9 项路径测试） | 0 | 0.101485 | 通过 |
| `f04-links` | `P/review156-01/links.py` 模拟原址链接、父组件与合法重定位 | 0 | 0.074493 | F-04 关闭 |
| `f01-old-stack` | `P/repair01/old-stack.py` 对 `P/full01/cold1` 拒绝空成功 | 0 | 0.042126 | F-01 负控成立 |
| `f02-old-leak-b` | 对修复前 `P/repair01/obs01-lifetime` 复算，命中 `ValueError: post-wait references` | 1 | 0.214049 | F-02 负控成立 |
| `work-check` | 对 `P/repair01/full` 完整十轮离线复算（10/10） | 0 | 1.910171 | 通过 |
| `work-controls` | 对 `P/repair01/full`（`--foreign P/full01`）执行 4 输入 + 80 证据变异（索引 `6795142e…6da895d`） | 0 | 4.401159 | 通过 |
| `prior-native02` | PLAN-153 `native02` 首次冷读基盘触发 9.94 秒保护截止点（保留首错） | 124 | 9.944331 | 保护超时保留 |
| `prior-native02-b` | 同限重跑 `native02`（10/10） | 0 | 8.242416 | 通过 |
| `prior-review153-01-native` | PLAN-153 `review153-01/native`（10/10） | 0 | 6.655129 | 通过 |
| `prior-review153-02-native` | PLAN-153 `review153-02/native`（10/10） | 0 | 6.660573 | 通过 |
| `prior-delivery153-native` | PLAN-153 `delivery153/native`（10/10） | 0 | 6.687142 | 通过 |
| `full` | 独立新十轮矩阵（`R2/full`，`suite.json` SHA-256 `64e4457a…98a580`），第 1 轮 Aunix（QEMU PID `838564`，`elapsed=119.983s`）于 `verify156.service()` 中断 | 1 | 120.647655 | **触发 F-05** |

### F-05 · `verify156.service()` 误拒带 systemd 终端复位/OSC 3008 前缀的合法 Aunix 停服记录

- **类别与归属**：修复回归（引入于 `e194623` F-03），影响 §6.2、V-14、T-09、AC-07。
- **复现输入与证据**：`R2/full/linux/serial.log`（`R2/full/linux/process.json` SHA-256 `3e003272…ba8e8c`，QEMU PID `838564`，`setup=13.198s`、`handshake=0.420s`、`guest=99.848s`、`cleanup=0.000042s`、`digest_time=6.517s`、`returncode=0`）。离线核验确认该轮 `legacy.linux()` 与全部 17/17 Aunix 场景均通过。
- **期望与实际**：期望接受合法的 `Starting os153-native.service...` 与 `[  OK  ] Stopped os153-native.service.` 序列；实际 `verify156.py:61–68` 仅用 `re.sub(r"\x1b\[[0-9;]*m", "", m[0])` 剥离 SGR 颜色码，未剥离 systemd 在关闭 TTY 单元时随机落在首个 `Stopped` 行首的终端复位与 OSC 3008 前缀（`\x1b[!p\x1b]104\x1b\\\x1b[0m\x1b[?7h\x1b[1G\x1b[0J\x1b7\x1b[32766;32766H\x1b[6n\x1b8\x1b]3008;end=0c5dfd1fabbf4b81b0933244745596ff\x1b\\`），导致 `re.fullmatch` 抛出 `ValueError: Aunix service`。对照历史四次 Aunix 串口（`aunix01`、`full01`、`review156-01`、`repair01`），完全相同的 VT/OSC 3008 前缀此前恰好落在并行停服的邻近单元行上，因此首轮返工未触发。
- **修复与关闭判据**：参照 `experiments/zcore/arm64/check.py:232–236`（`linux_serial`）的严格口径，在 `verify156.service()` 中仅剥离行首完整的 VT/OSC 终端控制序列（CSI、OSC 104、OSC 3008、ESC 7/8）及行内 SGR 颜色码，不放宽任何文本前缀或状态匹配。在 `tests/test_zcore_arm64_abi.py` 增加永久单测（覆盖真实 VT+OSC 3008 前缀接受、以及 `Failed!`、非控制字符前缀、缺/重/乱序行拒绝）。确认修复后 `R2/full/linux` 通过复算、`controls.py` 的 `service` 负控仍以 `Aunix service` 拒绝，再由独立第三轮终审在全新目录完成连续十轮整机冷启动与全部反例。
- **保留与未变项**：不修改 `0001～0014` 内核补丁、来宾源码、冻结清单 `c02` 或历史证据；无 SD 增量；合入前仍须协调与 `origin/main@c852d9b`（ACS-15 同号 PLAN-156）的唯一编号与报告路径。

---

<a id="review-03"></a>

## 第三轮独立终审（最终通过）

2026-12-31 · `review_scope: final` · 独立终审者：`Independent Final Reviewer`（独立只读子代理会话 `b99191bf-ca04-441d-99a6-1e06885cae2b`，未参与实施与 F-05 修复）

**终审结论为 `pass`，计划状态转 `reviewed`，可进入 merge 阶段。** F-01～F-05 全部关闭，AC-01～AC-07 全部满足，无 SD 增量。全新独立连续十轮整机冷启动矩阵（Aunix KVM、zCore TCG、连续三次 zCore KVM、五次独立静态 KVM 反例）、14 份补丁干净重放、65 项单测、4+80 项跨批离线反例及独立原始日志审计均一次通过并满足 §10 分阶段与离线 ≤10.000 秒时限。

### 审查基线与等待记录

- 审查树 `~/autostack/.wt/os-156/auto-os`，分支 `plan-156-dev`，基线 `71997c5c9e83deaa71b4066aa193f3cb210374a8`，`reviewed_commit: 539d1c3c2172887fca629f770dcde98146df16a4`（含 F-05 修复提交 `b887472a35e025dc42c19f654f6834409e83f6f7`）。执行前后工作树均干净，只读审查未改仓内文件。
- 计划 r1 语义摘要（§6.1 + §7）核对为 `d5664aa1070d17e42d3932a543c6ec54b0be77f31c1c6cda9676275dda44f30d`。沿用冻结清单 `P/repair01/c02/manifest.json`（SHA-256 `5fa2c95c1407d942fcc1056417b00df7ba04f316d14e0fc7e416eb8519f3b968`），证据根 `R3=$P/review156-03`（`umask 077` 新目录）。
- 核对 `b887472`：`verify156.py::service()` 仅在行首剥离完整的 ECMA-48 CSI、ST 终止的 OSC 104、受限 OSC 3008 与 ESC 7/8，再剥离行内 SGR 颜色码，保持 `len(records)==2`、`Starting os153-native.service...`、`re.fullmatch(r"\[ *OK *\] Stopped os153-native\.service\.", ...)` 与严格因果顺序；新增单测 `AbiOracle.test_aunix_service_vt_prefix`（`0.000288 s`）覆盖 2 正例与 6 反例。检查运行、复算、反例与单测无隐式编译，`kernel.py::MAKE` 固定 `MODE=debug`。
- 整机空闲等待通过 `P/repair01/gate` 单独记录，不计入测试耗时：合计 **`6671.855601 s`**（`full` 等待 `40.167317 s`、`check` 等待 `5607.993493 s`、`raw-audit` 等待 `1023.694792 s`，其余命令等待 `0 s`）。

### 独立执行命令与摘要（`R3/logs`）

- `R3/full` 批次 ID：`3cfc12855280094ca9c2c8148222ffac`
- `R3/full/suite.json` SHA-256：`a1dab236408432e5bf71cff34fec232c4677cf504f20d5f479fc389a98afe5fb`
- `R3/summary.json` SHA-256：`345e19472b032e51ea8ff7eccd8ca9c7baa335eb43a0904bbcd89e6f4a344d67`
- `R3/controls/accepted.json` SHA-256：`6a4185e903788c8de1f9f9fbb88529d168e55c7f696268fdf41e8b79743d01a4`
- `R3/controls/results.json` SHA-256：`fcac6589b8835b0e92c5ace02079fc3e28ab5b739c421e9e721708a71025f49a`

| `R3/logs` 标识 | 退出码 | 墙钟秒 | 实测覆盖与说明 |
|---|---:|---:|---|
| `patches14` | 0 | 1.204525 | 上游 `8de51f4` 临时副本逐份 `--whitespace=error` 重放 14/14 补丁；第 7 步 `e307324f…460a56`，第 14 步 `f0d6fa33…fd8f34e0` 与 `c02/kernel.patch` 一致 |
| `unit153` | 0 | 0.089548 | `test_zcore_arm64.py` 51/51（测试体 0.028 s） |
| `unit156` | 0 | 0.081492 | `test_zcore_arm64_abi.py` 14/14（测试体 0.031 s；`test_aunix_service_vt_prefix` 0.000288 s） |
| `full` | 0 | 196.596610 | 全新连续十轮整机冷启动矩阵（10/10，无跳过、无中断） |
| `check` | 0 | 2.072901 | 对 `R3/full` 离线复算 10/10（≤10 s） |
| `controls` | 0 | 4.059651 | 原件与未改副本接受；4/4 输入反例（最长 0.057643 s）+ 80/80 证据反例（最长 0.082167 s；`--foreign P/repair01/full` 跨批拼接拒绝；`service` 0.001659 s 按 `Aunix service` 拒绝） |
| `summary` | 0 | 0.073441 | 生成 `R3/summary.json` |
| `raw-audit` | 1 | 0.217916 | 初版审计脚本对整份 `kernel.log` 计数 `OS156_REFS`（含 `map`/`joint` 4 条 `live=0`），保留审计痕迹 |
| `raw-audit-2` | 0 | 0.647981 | 独立原始审计全十轮 QMP、PL011 重拆、17/17 场景、F-01/F-02 核验，并确认二审原件 `R2/full/linux`（PID 838564）在 `539d1c3` 下通过 |

### 独立正式十轮实测（`R3/full`）

全部 10 轮 QEMU PID 互异且与 QMP 对端一致，单调时间区间互不重叠，均正常退出（`returncode=0`、无超时）。QMP `query-kvm.present` 均真，`enabled` 仅 `reference` 为假、其余 9 轮为真。全部 9 轮 zCore 的 `serial.raw` 逐字节重拆与 `(serial.log, kernel.log)` 一致；前 5 轮完整引导各通过 17/17 场景且静态 `hello` 精确输出 14 字节 `48656c6c6f2c20776f726c64210a`、stderr 空。关机列已含于来宾列。

| 目录 | 模式 | QEMU PID | 准备 | QMP | 来宾 | 其中关机 | 清理 | 摘要复核 | 整轮 | §10 判定 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| `linux` | `aunix` | 864156 | 6.163362 | 0.573003 | 99.319359 | 91.280133 | 0.000011 | 6.170257 | 112.226087 | 限内 |
| `reference` | `tcg` | 870499 | 0.073274 | 0.052354 | 28.657045 | 0.031369 | 0.000011 | 0.011277 | 28.794020 | 限内 |
| `cold1` | `kvm` | 871751 | 0.091020 | 0.051217 | 13.060694 | 0.015351 | 0.000010 | 0.011372 | 13.214375 | 限内 |
| `cold2` | `kvm` | 872354 | 0.088085 | 0.051865 | 11.986550 | 0.015299 | 0.000010 | 0.011061 | 12.137625 | 限内 |
| `cold3` | `kvm` | 873486 | 0.067764 | 0.046490 | 11.315241 | 0.015580 | 0.000012 | 0.011358 | 11.440932 | 限内 |
| `wrong-disk` | `kvm` | 873922 | 0.074305 | 0.047063 | 3.390489 | 0.007237 | 0.000011 | 0.003195 | 3.515117 | 限内 |
| `extra` | `kvm` | 874103 | 0.074979 | 0.046534 | 3.259950 | 0.015358 | 0.000010 | 0.003120 | 3.384669 | 限内 |
| `stderr` | `kvm` | 874176 | 0.070415 | 0.047121 | 3.363582 | 0.031736 | 0.000011 | 0.003230 | 3.484427 | 限内 |
| `exit7` | `kvm` | 874305 | 0.073833 | 0.046726 | 3.322212 | 0.015514 | 0.000008 | 0.001914 | 3.444746 | 限内 |
| `fault` | `kvm` | 874546 | 0.073304 | 0.046985 | 3.417356 | 0.015447 | 0.000011 | 0.003207 | 3.540923 | 限内 |

### zCore F-01 / F-02 内核实证（`R3/full`）

全部 4 轮完整 zCore 启动均未出现 `madvise unimplemented` 或 `mprotect: unimplemented`；`lifetime` 之前的 4 条 `OS156_REFS`（`map`/`joint`）均为 `live=0`。

| 轮次 | `0x66` 返回 `EINVAL` | `OS156_GUARD` | `OS156_DECOMMIT` | `lifetime` 正常 / 致命 / 父 PID | 两个 `(inode, vmo)` | `lifetime` `OS156_REFS` |
|---|---:|---:|---:|---|---|---|
| `reference` | 4 | 7 | 8 | 1844 / 1871 / 1815 | `(66, 1895)`、`(67, 1920)` | `1,1,1,0,0` |
| `cold1` | 4 | 7 | 8 | 1844 / 1872 / 1815 | `(66, 1902)`、`(67, 1920)` | `1,1,1,0,0` |
| `cold2` | 4 | 7 | 8 | 1844 / 1872 / 1815 | `(66, 1902)`、`(67, 1920)` | `1,1,1,0,0` |
| `cold3` | 4 | 7 | 8 | 1844 / 1872 / 1815 | `(66, 1902)`、`(67, 1920)` | `1,1,1,0,0` |

### 结论与待合入收口门禁

- **发现关闭**：F-01（`0013` + `stack_check`）、F-02（`0014` + `lifetime`）、F-03（80 项证据变异含跨批拼接）、F-04（路径与唯一别名准入 + R2 40/40 历史复算）、F-05（`b887472` + `test_aunix_service_vt_prefix` + `R2/full/linux` 与 `R3/full/linux` 双通）全部关闭。
- **验收映射**：AC-01～AC-07 全部通过。无 SD 增量（`supersedes_spec_components: []`、`new_spec_components: []`、`touched_goals: []`），不写旧 `specs.json`。
- **合入阶段收口门禁**：合入前须协调与 `origin/main@c852d9b`（ACS-15 同号归档 PLAN-156）的唯一编号与报告路径，校验主线变基代码等价性、子模块健康、归档与交叉链接，并在受控清理实施树后于主检出复算证据。既有技术债（`OS153-INVENTORY-PATH`、`zcore-arm64-153`、`zcore-arm64-156`）按台账口径跟踪。
