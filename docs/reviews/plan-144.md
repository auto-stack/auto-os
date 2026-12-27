# PLAN-144 · StarryOS 的 Weston 桌面会话终审

[计划](../plans/archive/144-starryos-desktop-session.md) · [实测报告](../reports/plan-144.md) · [复跑步骤](../../experiments/starryos/session/README.md) · [装配限制](../plans/DEBTS.md#starryos-session-143)

**通过。** 2026-12-28，原登记 PLAN-143 r1，T-08，`stage: review`，`review_scope: final`，`outcome: pass`。V-01～06 支持 AC-01～05，可登记 `reviewed`、8/9，移交 T-09。结论限于 StarryOS x86_64、QEMU/KVM q35、root、Weston、D06 r05 加同源 Shell 入口。只用原发行工具的首轮仍判失败。

## 基线与独立性

- Codex `/root/independent143` 在单独上下文终审，未参与实施。主检出共享计划为 `74d45c14896e07f12c92ce98fc2d5605d25e8182`，blob `c12a488e537b540131b44844ac34209de2f00a32`。批准快照 `42ec62d941fefb7742fa61ca3cc3ea3e5690eba1`，文件 SHA-256 `d1eab9ed08797798a92d0cdaeab9f145b5c07c89d442c9351c79fb0095b62393`。逐项比对 §0～8，判据、用例与职责不变，只登记进展和执行结果。
- 实施树 `D:/autostack/.wt/os-143/auto-os`，分支 `plan-143-dev`，共同祖先 `8cef80eec56f7b80ab8b77f68345deaa00a5445d`，**`reviewed_commit: 2f8f06a3c164592a2614d9027997b96556146477`**。开审和签署前核实实施树干净，分支、HEAD 和计划 blob 未变。共 14 个文件，只涉及本仓实验、报告、设计、路线和债务。复审单独提交本文，§9 由共享计划维护者登记。
- 依赖 [PLAN-125](../plans/archive/125-starryos-x86-64-native-counter.md) 和 [D06 r05](../reports/plan-109-freeze.json)。核对 auto-os `2170bb77e` 的安装分派、auto-launcher `1e379d9d3` 的目录读取和菜单派生、auto-ui `9263a5d1f` 的真实 Shell 入口。工具使用冻结导出和 dev 增量制备，另三仓为 auto-lang `6766cd8286`、auto-web `41f490c`、auto-down `48cd962`。原始证据在 `D:/autostack/plan-artifacts/plan-143/{prep,r1,r2}` 及 WSL Ubuntu-22.04 的 `/home/visus/os143`。r2 清单 SHA-256 `46af1fef55b725712013235797c1618068963fca87131a7f97e9dfe393056f77`。

## 判据及独立复核

| 判据 | 核查结果 |
|---|---|
| AC-01 · V-01 | [prepare.py](../../experiments/starryos/session/prepare.py) 先验档案，再在私有临时目录复验索引、文件集合和摘要，核对菜单后才发布。独立验原档案、35 件、12 项模板和 6 条可发现命令。两盘与记录相符，盘内 `/opt/k03` 文件逐件核对。两份 overlay 只有 `session.sh` 内容变化，新增入口及摘要。由冻结 `run_vm.rs` 抽取的函数拼接参数分派，所得源码与 `prep/binaries.sha256` 一致。Shell ELF 摘要为 `215a7a087410e3fe74bb1f38f9296254e22cf3bfb29e27f0bb0ff12ac28e17ea`。保留原 RQHost 和应用。 |
| AC-02 · V-02 | r1 的 `unknown arguments`、Shell 退出 2 和 `launch.png` 空底色构成反例。r2 串口显示 Starry OS、uid 0、Weston 182 和 RQHost 188。桌面 196 只向专用入口 201 传递 Shell 调用，broker 已接入，桌面和任务栏绘制分别为 44 和 23 项。核对 `taskbar.png`、`launcher.png`、`desktop.log`、`rq.log`。安装入口 219 → 222 的 RQ 窗有首帧和菜单。 |
| AC-03 · V-03 | 串口实际命令、PPID 和 `launcher.log` 的 ELF 摘要相合。222 派生 238 → 239、257 → 258。目视 `dual.png`，Notes 搜索 starry、Explorer 在专用目录筛选 run。239 消失后 `after.png` 显示 258 继续筛选 os。284 → 285 重开，`reopen.png` 显示 starry143 和 round2k03，三次 inbox.db 摘要相同。 |
| AC-04 · V-04、05 | 222 → 307 → 308 使用包内 PTY 库，309 的 fd 0 指向 /dev/pts/0，330 执行 sleep。核对 QMP 动作、`exit37.png` 和串口，25×82、Ctrl-C、文件读回 pty143、退出码 37，309 消失且关窗后仅余 ptmx。[配置探针](../../experiments/starryos/session/config_http.c) 对接真实回环服务。342 首次返回默认值，写 top 后非法 left 返回 400，落盘字节不变。回收后连接被拒，345 读回 top，再写 bottom 并核对备份，二次回收后再拒绝连接。 |
| AC-05 · V-06 | r1 中两次 wait=127、socket 残留。r2 的单次启动覆盖上述交互。[会话脚本](../../experiments/starryos/session/session.sh) 由非交互父进程立即 wait，提前收尾返回 1。应用逐窗关闭，RQHost 记录末窗关闭，客户端 EOF 后记 HostLost revision=43，Launcher 宿主、RQHost、桌面均 wait 0。目视 `allexited.png` 只余 Weston。Weston 退出 0 后进程表仅 init、控制台和 ps。私有 socket 与锁由监督脚本清除，运行目录消失，47 件再验通过，其后才关机。 |

## 本次实测与既有证据

复审只做定向离线核验。没有新增仓库用例、统一测试或资源等待，未构建、启动桌面、重启 QEMU、复跑 Aunix 或运行 auto-lang 测试。以下均为秒，外层含命令退出。未单列的发现及清理没有分段计时。

| 本次实际范围 | 结果 | 实测墙钟 |
|---|---|---:|
| Windows Python 3.14 `-B experiments/starryos/session/test_prepare.py D06_PACK_DIRECTORY` | 10/10，零跳过，unittest 0.375 | 0.959971500 |
| WSL Python 3 `-B`，现场 `extra.py` 的 4 个拒绝对照，仅将临时目录改至系统临时区 | 4/4，零跳过，子进程与清理计入，WSL 内 3.523 | 3.767429000 |
| 合同和 diff、105 件摘要与 68 帧尺寸时序及串口还原 4 份原日志、overlay 与入口、D06 原包和 5 组进程链 | 全通过，分段 0.147250800、0.061110400、0.201532800、1.099097300 | 1.913480000 |
| WSL 只读 `sha256sum`，K-01 来源 6 件和制备工具及源码 6 件 | 均相符，23.575、0.409。随后多层 shell 未传入磁盘子目录，查找清单失败 0.001，改用下行直接读取 | 24.493393300 |
| WSL 只读复算 d1、d2、459 件 K-01 依赖、47 件发行文件和菜单 | 全通过，分段 3.911127499、6.407295801、0.403397043、0.541743423 | 10.675658400 |
| 只读 `debugfs -R cat` 核对盘内实际载荷及辅助文件 | d1 51/51、d2 53/53，分段 1.192276962、1.154630513 | 2.403209000 |

以下用例均含自身准备与清理，全部通过 10.000 秒门。前十项为 `test_prepare.py` 的 `__main__.Admission.test_*`，后四项为上述 WSL 对照。制备镜像、复制和人工交互独立计时。

| 用例 | 实际判据 | 本次秒 | 工作阶段秒 |
|---|---|---:|---:|
| changed_template | 模板摘要不符被拒 | 0.009732700 | 0.001092986 |
| existing_output | 原目录标记未变 | 0.008294600 | 0.000533754 |
| incomplete_transfer | 复制不全被拒且没有半成品 | 0.128708600 | 0.015232339 |
| inside_pack | 拒绝向原包写入 | 0.002194700 | 0.000555029 |
| menu_matrix | 12 项菜单中 6 条独立命令参数正确 | 0.060450700 | 0.000755604 |
| rq_only | 缺少 Notes 独立菜单被拒 | 0.018383200 | 0.000729186 |
| truncated_archive | 截短档案被拒 | 0.003459500 | 0.137293686 |
| wrong_app_id | 错配应用被拒 | 0.026746900 | 0.001843019 |
| wrong_index | 索引改一个字节被拒 | 0.011400400 | 0.000651056 |
| wrong_release | 跨应用发行记录被拒 | 0.104383300 | 0.000911222 |
| bad-shell-hash | 错误工具摘要不发布 | 2.222658 | 1.580623 |
| missing-shell-pin | 缺少摘要不发布 | 0.756180 | 0.683991 |
| unexpected-source | 错误源码不生成入口 | 0.222004 | 0.336257 |
| working-checkout | 拒绝写入 Git 检出 | 0.234948 | 0.360590 |

**复用工作阶段。** 两个外层脚本 7.947 和 2.990 秒。来宾 V-05 `time sh /opt/k03/config.sh` 两轮 0.14 和 0.17 秒，含两次启停及读写。人工交互由 started、ended 复算为 519.651385880 和 227.135557499 秒，启动前校验未单独计时。两轮 34、33 次 QMP 工具操作逐项核对 `actions.jsonl`，工具内部最长 4.070316928、3.946677419 秒。人工操作没有封装为自动套件。GCC 静态探针和离线 Cargo dev 增量入口单独制备，保留完整工具 E0425、E0658 失败记录。审查测试、输入工具、服务子进程及缺件路径，未发现按需构建。

## 文档与收尾

[Linux 启动规范](../specs/release/linux-app-launch.md) 的既有安装入口和身份约束保持不变。无 SD，`supersedes_spec_components`、`new_spec_components`、`touched_goals` 均为 `[]`。[设计 06](../design/06-low-power-devices-and-kernel-roadmap.md#kernel-ports)、[路线 K-03](../roadmaps/autoos-kernel-ports.md#k-03) 和债务台账准确限定范围。发行入口缺口、默认图标、标题继承、普通用户和异常断连仍待处理。未验 Shell 图标到 ACE、直驱输出、zCore 桌面或整机恢复，K-03 保持开放。

无阻断发现。T-09 负责主检出子模块健康门、受影响回归、合入、归档和链接核查、清理前 wt-guard。若原编号已占用，可仅调整登记编号和归档引用，保留原批准快照、实验编号、路径、标记串、提交及摘要。合入须确认实验文件与验收条件不变，更新报告和路线的待复审状态。
