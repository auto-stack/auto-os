# PLAN-151 · StarryOS 普通用户桌面与同盘重启终审

[计划](../plans/archive/151-starryos-desktop-usability.md) · [实测报告](../reports/plan-151.md) · [会话操作](../../experiments/starryos/usability/README.md) · [发行仓 OS-151](../../../auto-os-distro/docs/plans/OS-151.md) · [遗留问题](../plans/DEBTS.md#starryos-usability-151)

> K-03B 终审时编号为 PLAN-147。合入时先后遇到 ACS-04 和 ACS RC2 归档占号，改为 PLAN-151。以下保留原始裁决、提交和实测编号，变基映射见[交付记录](../reports/plan-151.md)。

**通过。** `outcome: pass`。V-01～06 支持 AC-01～05，PLAN-147 r2 可登记 `reviewed`、8/9，移交 T-09。结论限于冻结开发 ELF、StarryOS x86_64、QEMU/KVM、Weston 和 r02 空目标安装。设置页初始高亮与即时切换仍未解决。r01 留作失败对照。

## 基线与独立性

- 2026-12-28，PLAN-147 r2，T-08，`stage: review`，`review_scope: final`。独立复审人 Codex `/root/independent147`，独立上下文，未参与实现。本人核对两个提交、上游实现、原始证据并做定向反例，主会话负责整机准入、统一重放和§9登记。本文单独提交，不改实施提交。
- 主检出批准快照 `f049c0ce86548ed979ec052af96b8d6e5a888b9b`，计划文件 SHA-256 `9676b0972a060dc9d6e99e74024f9544b0b8159701dce42da2af09f1f638fb4a`。交接 `0e5a35ab853eac06414fc75f3af9dc3800c28ec1`，计划 blob `45005d7e136b4afdef15f2fd3b13eee02e030d7b`。§0～8、§10 与批准稿相同，只有状态、步数、T-06/07 勾选和§9回执变化。
- 同组实施树均在 `D:/autostack/.wt/os-147/`，分支 `plan-147-dev`。下表以各自与 main 的共同祖先为基线。开审时两树干净，签署前复核 HEAD、分支和未提交项（0.7269595 秒），仅新增本文。无子模块、原 D06、NixOS、ISO 或旧规范索引改动。

| 实施树 | 基线 | reviewed_commit | 变更文件 |
|---|---|---|---:|
| auto-os | `943a55785396c03a9830a9bc462d52ab3d1d8801` | `4d6d85bb3d58104312f7fd4eabf47c07f474cdb1` | 24 |
| auto-os-distro | `936e5b7b3d06ae8a3b53a287fc6b273a8e1b9a77` | `37dc93d28643cff37882d75851a325ef19a50265` | 5 |

承接 [PLAN-144](../plans/archive/144-starryos-desktop-session.md) 和 [D06 r05](../reports/plan-109-freeze.json)。核对 auto-os `2170bb77e` 的 `host/desktop/src/linux_pkg.rs` 发行校验、会话宿主探测与派生，auto-launcher `1e379d9d3` 的菜单读取和八个安装参数，auto-ui `9263a5d1f` 的编译 Shell。另三仓为 auto-lang `6766cd8286`、auto-web `41f490c`、auto-down `48cd962`。原始证据位于 Windows `D:/autostack/plan-artifacts/plan-145` 与 Ubuntu-22.04 `/home/visus/os145`，沿用原实验号。

## 判据与原始记录

| 判据 | 复核结果 |
|---|---|
| AC-01 · V-01、02、05 | [制备](../../scripts/starryos_sources.py)核对 K-01 依赖、冻结索引、D06 与注册表。[启动](../../experiments/starryos/usability/boot.sh)锁定 QCOW2，校验引导和底盘，QEMU q35、KVM、2 vCPU、3 GiB、无外网卡。两轮 `serial.log` 均只有一次自动入口和用户会话，首条诊断在会话启动后。r8 重入返回 1。Weston 195 管设备，auto 202 启动配置 209、RQHost 215 和桌面 224，Shell 229。HOME 和 XDG 目录 1000:1000、0700，Wayland 和 RQ socket 0600。r9 的 191 启动 198、204、212 和 Shell 217。复核两轮启动、退出 PID、受控 TERM、进程表、同步关机及 QEMU 返回 0。 |
| AC-02 · V-03 | [宿主](../../experiments/starryos/usability/desktop.rs)先核准 ID、安装菜单和会话菜单，再按固定参数执行 D06 校验器。子入口清掉继承标题和桌面存储变量，同 PID 执行原程序。r8 双击 Launcher 254→256，再由 256 派生 Notes 272→273、Explorer 318→319、AutoTerm 346→348。Counter 425→426、设置 454→455 由桌面启动。六个 ELF 摘要逐一匹配清单。目视 `initial`、`launcher`、`notes`、`files`、`terminal`、`counter`、`config`，标题和入口吻合，默认窗均在 1440×900 内。r7 顶部 Dock 盖住 Launcher 和设置，r9 `reboot` 六个默认图标完整，`readnote`、`settings` 双击可用。 |
| AC-03 · V-03～05 | 对照 QMP、画面和进程。Notes 从 `max` 还原，经 `dual`、`notefocus` 可筛选 starry，拖动和缩放后 `noteadjust` 位置、尺寸改变，`notemin` 消失，切换至 `noteback` 恢复。关闭后 Explorer 仍可刷新、筛选出 9 字节 proof.txt。Launcher 的 RQ adopt、首帧与 `focusmenu`、`show`、`rqmax`、`rqunmax`、`rqmove`、`rqmin`、`rqback`、`rqlast` 一致，内容区 850×550→1440×833→850×550→950×680。末窗关闭后宿主和客户端都消失，Counter 加到 1。r8 宿主自然退出 0，客户端仍报 HostLost。r9 仅监听，受控 TERM 143 和 idle 标志齐全。两轮末次进程表无业务残留。 |
| AC-04 · V-04、05 | `edit`、`save` 和串口读库印证写入 starry147r2、sessionr02。PTY 349 由终端 348 派生，`pty` 显示 UID 1000、/dev/pts/0，写出 checkr02，`exit` 显示退出 0。设置页点击顶部、底部、顶部，服务依次返回同值。两轮 `argv` 都用 `final2/user.qcow2`，无 snapshot，写层实占从 200704 到 296493056 字节。r9 先查三份文件和服务，随后双击 Notes 和设置，六个动作只有点击。两次读值均和关机前一致，inbox.db、config.at、proof.txt 的摘要分别为 `db1973a0…`、`58ff5c56…`、`d04e0eb1…`，1000:1000、0600。笔记正文可见，Dock 实际置顶，设置页却仍高亮底部。 |
| AC-05 · V-01、06 | [独立目标](../../../auto-os-distro/scripts/starryos-session.py)按[外部锁](../../../auto-os-distro/software/starryos-session-x86_64.json)验原包、清单、模式、文件集与内容。[制盘](../../scripts/starryos_disk.py)只向原盘的私有副本写入，安装后逐个回读。本人核对 A 包、Windows 留存包及原 final2 盘，另查主会话对 B 包的重放。原盘无 /home/auto、旧 k03-shell 或 shell.sha256，559 个不同 inode 都是 root:root 单链接普通文件，摘要、大小与模式吻合。盘内 47 项发行记录和 51 项覆盖记录与总清单一致。六份 Launcher 菜单只替换 Exec 首词，未换原始包、RQHost、原菜单或 ELF。 |

K-01 原盘 SHA-256 `fa10d5b080ab2ace86d63ecae5d1d42f09fae90ed0e3951f0282bb345a08d50e`，final2 基盘 `07592c434b32c66b0ab594386e8e8ccc8a52da1bcf3dcf5b7630ad1d7c3c0afe`。r02 的 4,418,846,720 字节归档为 `5b5d672d7f7d5dd01064cb0b711be6d665a2e983aefcdb5ebce96381e9360df3`，清单为 `f348cd38a0645de1d38ec96025a269a7b4a5ebf967d9258e4c568434276ca4ca`。r01→r02 只有 `k03b-desktop` 和 `overlay.sha256` 两项变化。按 [宿主制备](../../experiments/starryos/usability/README-desktop.md)的切片重组源码，摘要 `456dcdad…`，核对 dev ELF `2325cca5…` 与测试程序 `d2419779…`。

## 独立核验实测

以下为秒。未另计的准备、枚举、清理包含在相应外层内。本人未构建、重启 QEMU、运行统一验收或新增仓库用例。临时反例均在 WSL `~/os145/reviewer-147` 下使用独立目录，计入准备、子进程和清理。

| 本人实际范围 | 结果及计时 | 外层 |
|---|---|---:|
| 批准快照、状态、两仓差异和 `git diff --check` | 29 件，符合预期 | 0.4252163 |
| Windows Python `-B` 读 r02、r8、r9 的 SHA256SUMS、动作和 PNG | 10+54+22 件，46 帧时序、尺寸、6 个 ELF 及服务 PID 核对通过，另目视全部 46 帧及 r7 对照 | 0.1608896，目视未计时 |
| Windows 实包与 D06 | r05 包、索引、35 件 0.8362575，r02 归档摘要 2.3329486，564 个头及 12 份原菜单模板 0.0099675 | 3.3358085 |
| WSL 原件和依赖 | r8、r9 记录与引导 0.063100784，固件及 459 项依赖 0.277058979，源码合成、清单和二进制 0.272375596 | 0.7558831 |
| WSL 只读 SHA-256 | 分别重读 Alpine 3.055098145、final2/base.img 3.179742009、r02-a 4.300358219，均一致 | 10.6615874，三件原件核账 |
| WSL `debugfs -f - ~/os145/final2/base.img` | 对每个 rootfs 项执行 stat、dump，只读盘，559/559，核对清单和六个菜单后清理，内部 1.396161251 | 1.5653996 |
| `verify_restart.verify` 真实输入与单处变化 | 9/9，内部 0.135805877 | 0.3566462 |
| BusyBox ash 监督脚本 | 4/4，内部 4.526434956 | 4.6867117 |

临时反例的复跑方式为使用 r8 和 r9 副本，传入发行锁，每轮只改下列一个字段。监督对照复用 [test_guest.py](../../experiments/starryos/usability/test_guest.py) 的 `session`、`idle` 和 `stuck` 路径，只在替身写 socket 前改变标准输出，监督脚本、信号、等待码和清理断言照常执行。每项均符合预期，均在 10.000 秒内。

| 反例或正例 | 预期及实际 | 秒 |
|---|---|---:|
| r8、r9 原样 | 接受 | 0.042890575 |
| r9 的 candidate.json 版本改为 r01 | 拒绝混用锁 | 0.005132245 |
| 入口由 installed 改成 control | 拒绝旧入口 | 0.004745394 |
| argv 改用 final1 写层 | 拒绝换盘 | 0.012558227 |
| 只改 r9 首次读库摘要 | 拒绝同轮不一致 | 0.011994318 |
| 删掉 RQ idle 标记，保留 143 | 拒绝异常终止 | 0.011070503 |
| events 只改 readnote 帧名 | 拒绝帧与动作错配 | 0.010901727 |
| overlay 清单首次 k03b 改 k03c | 拒绝覆盖层变化 | 0.005566110 |
| CLOSED 改为 rc=1 | 拒绝关闭失败 | 0.011546725 |
| idle 只有完整 serving 行，含换行 | 143 可接受，清 socket | 0.826532041 |
| 仅删 serving 行末换行 | 143 判失败 | 1.224485945 |
| serving 后只有 adopt、无首帧 | 143 判失败 | 1.223406684 |
| serving 后多一行 warning | 143 判失败 | 1.221421440 |

## 本次统一重放

由主会话执行，我逐行查阅 Ubuntu-22.04 `~/os145/terminal-review-147/recheck.log`。Windows 证据根另存同名文件，SHA-256 `4c197aa3e236359e1fd893be4d320df698f57552c9e8bb98059a55290da72b06`。主会话通过 Windows CIM 和 WSL 进程核对整机占用，`.locks` 只有取号记录。15:54:48.206 至 16:26:13.919（UTC+8）等待 1885.713 秒，先后观察到图形原型和 window2d、studio2d（20276、15248）、age-2d-studio（11140→28176）、auto-jade（14400）和 auto-edit（25956→31104）。二次确认空闲后开始，未干扰其他作业。

在两仓实施树和 Ubuntu-22.04 原实验目录执行。先核对合成 Rust 源码、test 程序与 r02 ELF，0.617 秒。八个 Python 3.10 脚本依次用 `python3 -B` 运行，首项参数取 D06 r05 的 `d06-pack`。Rust 复用同一份 test 程序 `k03b_desktop-9b482bb441cac5cf` 和冻结菜单，按宿主说明先 `--list`、再逐项 `--exact`。无构建、跳过、排除或失败，联合实测 **7.412952271 秒**。单位为秒，未单列的准备、枚举、清理并入外层。

| 主会话范围 | 结果 | 枚举 | 执行 | 外层 |
|---|---:|---:|---:|---:|
| session/test_prepare.py | 10/10 | — | 0.030 | 0.405 |
| usability/test_image.py | 4/4 | — | 0.002 | 0.287 |
| usability/test_guest.py | 6/6 | — | 3.128627 | 3.287 |
| usability/test_input.py | 9/9 | — | 0.299 | 1.084 |
| usability/test_candidate.py | 6/6 | — | 0.008 | 0.357 |
| scripts/test_starryos_sources.py | 8/8 | — | 0.014 | 0.609 |
| scripts/test_starryos_disk.py | 6/6 | — | 0.026 | 0.502 |
| 发行仓 scripts/test-starryos-session.py | 9/9 | — | 0.052 | 0.558 |
| Rust 宿主测试 | 10/10 | 0.006120945 | 0.250600501 | 0.300 |

**联合测试之外的公开入口。** `verify_restart.py r8 r9 --candidate-lock "$LOCK"` 通过，内层 0.115014，外层 0.388。以 `B=$HOME/os145`、`R` 为 AutoOS 实施树、`D` 为发行实施树，`LOCK=$D/software/starryos-session-x86_64.json`。用 `python3 -B "$D/scripts/starryos-session.py" check "$B/r02-b/starryos-x86_64-r02.tar"` 校验实包，563/563，内层 12.059692，外层 12.399。相同入口执行 `install --os-root "$R" --k01 "$HOME/plan-125" "$B/r02-b/starryos-x86_64-r02.tar" "$B/terminal-review-147/standalone"`，内层 23.115959，外层 23.360，559/559 回读通过。复跑时为安装指定新的绝对目标路径。上述两项为实际离线包检查及制盘，按计划§6单列。主会话比对外部锁、清单和覆盖层均一致。我再核对这三份以及 EFI、两份固件，并确认新写层小于原使用后的写层，0.6712631 秒。

**本次其他核查。** 主会话开审快照 0.091804，r8、r9 的 76 件及 6 个 ELF 0.022314，收尾基线 0.425907，日志留存和比对 0.043。专项核查 `/root/session_audit147` 由 Windows 挂载盘读原件 20.413868，改读 WSL 同批记录 0.408197，目录确认、取色、窗口几何检查分别为 0.200110、0.919368、0.918280。此处复用专项人员读数。Notes 外框从 (204,218) 852×586 变为 (153,110) 962×696，RQ 外框从 (528,70) 852×586 变为 (307,113) 952×716，与移动缩放画面一致。专项人员还在内存中分别把 r9 的 RQ WAIT 改为 term=0、桌面 WAIT 的 PID 212 改为 999、成功关闭前插入一次失败关闭，脚本仍接受，分别为 0.014353、0.011282、0.013722，外层共 0.376100。此为辅助工具验证缺口，原始证据的人工核查见下文。

### 逐例用时

以下对照工作阶段和本次主会话原始日志，前十行为既有用例。每项计入自身准备、子进程及清理，全部通过，所有新增用例均在 10.000 秒内。Rust 秒数保留到纳秒。

| 用例 | 行为及判据 | 工作阶段秒 | 本次复审秒 |
|---|---|---:|---:|
| `test_prepare.py/Admission.test_changed_template` | 模板内容变化拒绝 | 0.001087762 | 0.001024504 |
| `test_prepare.py/Admission.test_existing_output` | 旧输出保留 | 0.000500110 | 0.000654901 |
| `test_prepare.py/Admission.test_incomplete_transfer` | 中途失败不发布 | 0.010683990 | 0.013647789 |
| `test_prepare.py/Admission.test_inside_pack` | 禁止在原包内输出 | 0.000483602 | 0.000716735 |
| `test_prepare.py/Admission.test_menu_matrix` | 12 份中六条独立命令 | 0.000728808 | 0.000924319 |
| `test_prepare.py/Admission.test_rq_only` | 缺独立菜单拒绝 | 0.000760796 | 0.000926600 |
| `test_prepare.py/Admission.test_truncated_archive` | 截短归档拒绝 | 0.006360176 | 0.009008479 |
| `test_prepare.py/Admission.test_wrong_app_id` | ID 错配拒绝 | 0.000844505 | 0.000988378 |
| `test_prepare.py/Admission.test_wrong_index` | 索引改动拒绝 | 0.000419537 | 0.000525799 |
| `test_prepare.py/Admission.test_wrong_release` | 发行记录错配拒绝 | 0.000742862 | 0.000960869 |
| `test_image.py/Preflight.test_changed_manifest` | 变更清单拒绝 | 0.000690 | 0.000981 |
| `test_image.py/Preflight.test_existing_output` | 保留原标记 | 0.000316 | 0.000462 |
| `test_image.py/Preflight.test_outside` | 越界和非法路径拒绝 | 0.000072 | 0.000090 |
| `test_image.py/Preflight.test_wrong_source` | 错误源盘拒绝 | 0.000203 | 0.000354 |
| `test_guest.py/duplicate` | 二次启动拒绝 | 0.008653 | 0.011092 |
| `test_guest.py/unsafe_runtime` | 0755 运行目录拒绝 | 0.007022 | 0.005708 |
| `test_guest.py/session` | 活跃宿主自然退出 | 0.616186 | 0.623547 |
| `test_guest.py/rq_exit` | 就绪前失败不启桌面 | 0.413810 | 0.424539 |
| `test_guest.py/idle` | 仅监听时受控回收 | 0.816351 | 0.829270 |
| `test_guest.py/stuck` | 已有连接时 143 拒绝 | 1.216695 | 1.234199 |
| `test_input.py/Input.test_capture_only_and_exclusive_output` | 截图不覆盖 | 0.033656998 | 0.081553029 |
| `test_input.py/Input.test_concurrent_writer` | 并发写拒绝 | 0.000927044 | 0.002267813 |
| `test_input.py/Input.test_double_scroll_and_keyboard` | 双击、滚轮与键盘 | 0.002551172 | 0.008345282 |
| `test_input.py/Input.test_drag_modes` | 拖动、移动与缩放 | 0.003131961 | 0.010175901 |
| `test_input.py/Input.test_failed_release_keeps_first_error_and_releases_super` | 保留首错并释放 Super | 0.018926015 | 0.042960039 |
| `test_input.py/Input.test_mode_change_stops_next_action` | 分辨率变化停发 | 0.001590357 | 0.003210049 |
| `test_input.py/Input.test_preflight_before_input` | 坏动作零输入 | 0.004748697 | 0.014055117 |
| `test_input.py/Input.test_release_on_failure` | 失败时释放按键 | 0.001199820 | 0.003633660 |
| `test_input.py/Input.test_scanout_and_timing` | 真实尺寸换算和记录 | 0.059591279 | 0.131546501 |
| `test_candidate.py/Candidate.test_capture` | 正确引导收据 | 0.000622 | 0.001445 |
| `test_candidate.py/Candidate.test_control` | 拒绝非包入口 | 0.000445 | 0.001375 |
| `test_candidate.py/Candidate.test_firmware` | 拒绝缺失引导摘要 | 0.000367 | 0.001131 |
| `test_candidate.py/Candidate.test_manifest` | 拒绝换清单 | 0.000313 | 0.001143 |
| `test_candidate.py/Candidate.test_overlay` | 拒绝换覆盖层 | 0.000308 | 0.001190 |
| `test_candidate.py/Candidate.test_self_report` | 拒绝本地自证 | 0.000356 | 0.001463 |
| `test_starryos_sources.py/Sources.test_changed_file` | 输入变化拒绝 | 0.000990 | 0.001818 |
| `test_starryos_sources.py/Sources.test_changed_runtime_manifest` | 依赖清单变化拒绝 | 0.000438 | 0.000790 |
| `test_starryos_sources.py/Sources.test_duplicate_guest_path` | 重复目标拒绝 | 0.000257 | 0.001555 |
| `test_starryos_sources.py/Sources.test_existing_linux_link` | 链接来源拒绝 | 0.000220 | 0.001875 |
| `test_starryos_sources.py/Sources.test_extra_source` | 额外来源拒绝 | 0.000328 | 0.002573 |
| `test_starryos_sources.py/Sources.test_installed_modes` | 可执行与只读分类 | 0.000442 | 0.001763 |
| `test_starryos_sources.py/Sources.test_reused_work` | 拒绝重用工作区 | 0.000830 | 0.001751 |
| `test_starryos_sources.py/Sources.test_traversal_and_aliases` | 拒绝歧义及越界 | 0.000255 | 0.000717 |
| `test_starryos_disk.py/Preflight.test_duplicates_and_conflicts` | 重复及文件目录冲突 | 0.001015 | 0.004433 |
| `test_starryos_disk.py/Preflight.test_existing_disk_untouched` | 旧盘不变 | 0.000863 | 0.002318 |
| `test_starryos_disk.py/Preflight.test_invalid_target` | 拒绝非法目标和权限 | 0.000558 | 0.004323 |
| `test_starryos_disk.py/Preflight.test_linked_input` | 拒绝链接输入 | 0.000404 | 0.008053 |
| `test_starryos_disk.py/Preflight.test_readback_checks_mode_length_and_bytes` | 模式、大小和字节回读 | 0.000804 | 0.003767 |
| `test_starryos_disk.py/Preflight.test_source_pins` | 拒绝变更底盘和工具 | 0.000463 | 0.001895 |
| `test-starryos-session.py/Archive.test_bad_manifest` | 错误清单锁拒绝 | 0.001740 | 0.002252 |
| `test-starryos-session.py/Archive.test_changed_bytes` | 外层摘要更新后仍拒绝坏成员 | 0.003279 | 0.011413 |
| `test-starryos-session.py/Archive.test_extra` | 附加旧 Shell 拒绝 | 0.001148 | 0.004470 |
| `test-starryos-session.py/Archive.test_link` | 归档链接拒绝 | 0.000942 | 0.003204 |
| `test-starryos-session.py/Archive.test_missing` | 缺少成员拒绝 | 0.000923 | 0.003800 |
| `test-starryos-session.py/Archive.test_outside_and_duplicates` | 越界和重复拒绝 | 0.000598 | 0.006871 |
| `test-starryos-session.py/Archive.test_repeat_and_install` | 顺序无关、解包模式一致 | 0.001949 | 0.005651 |
| `test-starryos-session.py/Archive.test_self_report_cannot_replace_pin` | 包尾变化拒绝 | 0.000878 | 0.002795 |
| `test-starryos-session.py/Archive.test_wrong_permissions` | 错误模式拒绝 | 0.000994 | 0.007128 |
| `tests::app_geometry` | 应用尺寸边界 | 0.001560 | 0.004254405 |
| `tests::check_launcher_catalog` | 六份菜单和多余、篡改条目 | 0.001897 | 0.010507731 |
| `tests::cold_boot_dock` | 两进程六状态首帧和命中区 | 0.063143 | 0.178691548 |
| `tests::default_icons_avoid_taskbar` | 迁移默认布局、保留自定义 | 0.001641 | 0.003774342 |
| `tests::frozen_dispatch` | 六个安装命令和环境 | 0.001442 | 0.004713195 |
| `tests::keep_user_order_for_installed_icons` | 保序去重 | 0.001561 | 0.003707318 |
| `tests::launcher_reexec` | 二次派发参数和环境 | 0.001750 | 0.020216450 |
| `tests::reject_bad_ids_before_lookup` | 读盘前拒绝无效 ID | 0.001276 | 0.005884406 |
| `tests::reject_changed_menu` | 变更菜单拒绝 | 0.001449 | 0.005118486 |
| `tests::top_icons_clear_rendered_dock` | 原两图标重叠，当前六图标可见 | 0.003812 | 0.013543800 |

## 复用实施证据与未决边界

- 本次未重新制包、重编宿主或重开来宾。引用 r02 的 `desktop-build-6.log`、`desktop-test-prep-6.log`、`desktop-tests-6.log`、`r02-tests.log`。Rust stable 1.97.1，x86_64-unknown-linux-gnu，增量 dev 制备 2.279540，test --no-run 2.172813，枚举 0.001618，执行 0.079722，含调度 0.081370。Python 八组 5.194153。新用例相对基线为 Python 48、Rust 10，另复用 K-03A 既有 10 项。检查子进程、包装脚本及缺件路径，测试不触发工具构建，缺菜单或制备件会失败。未跑 auto-lang 测试。
- `proposal-r02.log`、`r02-b.log` 记录 propose 21.521、pack 25.066、cmp 3.001、check 6.169、install 17.429。它们分别属于候选制备、比对与实盘部署。按 started、session-time、首帧和 ended 重算，r8 收到会话回执 19.356252891，首帧 25.955044037，全程 154.921306725，r9 依次为 12.892485092、17.622763439、58.478389068。39、7 份 QMP 操作中最长为 7.830373、4.379698。人工观察、操作与关机计入全程，约 57 分钟的重启准入等待另计。r8 安装 `gstreamer-ptp-helper` 时出现 xattrs 警告，APK 最终成功，此处未验证 PTP 功能。
- [复盘脚本](../../experiments/starryos/usability/verify_restart.py)用于辅助复核。它读取各角色首个 WAIT 的退出码，未关联启动 PID、term 或要求唯一的 CLOSED。手工核对 r8、r9 原始记录，四个角色均一一对应，每轮只有一次成功关闭。无各应用 ELF 的独立 wait 回执，应用退出据画面和进程表认定。后续补强时可对 r9 的桌面 WAIT 改 PID、RQ WAIT 改 term 或另插失败 CLOSED，要求全部拒绝。
- 冻结 auto-ui 的 `shell-pack` 在 `DesktopMsg::Init` 读取位置。冻结 auto-os-config `d5523a69` 的 `desktop_store.at` 初值为 bottom，`desktop_page.at` 的已选按钮绑定 Noop。r9 初始高亮偏差仍在，未验证直接切回底部。按批准稿§5.7，服务读值、应用高亮与实际位置分别记录。即时移动、任意布局与分辨率、异常断连分类、正式登录、其他内核及自有合成器直驱均未验收。固定 ELF 条件下的归档复现不涵盖跨目录重编、文件系统元数据复现或签名发行。

## 规范增量与收尾

SD-01 对应[发行仓 README 的独立目标](../../../auto-os-distro/README.md#starryos-x86_64-独立目标)、[部署说明](../../../auto-os-distro/docs/plans/OS-151.md)和发行脚本。新版本提案只写新目录，pack、check、install 受外部锁约束。[Linux 安装规范](../specs/release/linux-app-launch.md)和登录契约不变。沿用批准稿 `supersedes_spec_components: []`、`new_spec_components: []`、`touched_goals: []`。[设计 06](../design/06-low-power-devices-and-kernel-roadmap.md#kernel-ports)、[路线 K-03B](../roadmaps/autoos-kernel-ports.md#k-03b)及债务台账限定到本地 StarryOS 实验。

T-09 仍需交付授权、两仓基线及受影响回归核对、主检出子模块健康检查、合入与归档、跨仓链接和路线状态更新。清理任一工作树前分别运行 wt-guard。本次无合入、推送或发行授权。
