---
roadmap_id: K-01
plan_id: PLAN-125
status: archived
delivered: true
feature_name: starryos-x86-64-native-counter
author: [Codex]
created_at: 2026-12-26
updated_at: 2026-12-26
plan_revision: 1
lead_repo: auto-os
depends_on: []
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [auto-os/release]
current_step: 7
total_steps: 7
---

# [PLAN-125] StarryOS 首期 · x86_64 QEMU 上的 Auto 原生程序与 AutoUI Counter

## 0. 变更摘要

在 QEMU 直接引导 StarryOS，让来宾执行一份由 Auto 源码编译的静态 ELF，再运行 Aunix 已交付的 AutoUI Counter。用同一组二进制在 Linux 上做对照，分别报告命令行、独立窗和 RQ 窗的结果。

## 1. 目标

- **原生程序**　直接 AC 生成的 `hello-ac.elf` 在两端输出相同的字节，正常退出。
- **AutoUI**　同一份 A2R Counter 在独立窗和 RQ 窗分别完成点击、重绘、复位、关闭与重开。两种模式均在来宾内运行。
- **复用**　交付可复跑的应用输入、来宾装配说明、检查脚本及证据，供下一阶段 zCore 对照。

范围限定 x86_64 QEMU、单应用和最小 Wayland 会话。完整桌面、NixOS 启动、系统盘安装、ARM64、zCore 和自研内核另行立项。现有 Linux 产品包、编译器、应用源码与公共协议保持不变。

## 2. 架构方案

| 用例 | 来宾内的实际路径 | 需要区分的失败 |
|---|---|---|
| Auto 原生 | 构建机编译 [linux_hello.at](../../../../auto-lang/crates/native/tests/cases/linux_hello.at) → 来宾直接执行静态 ELF → 标准输出、标准错误及退出状态 | 架构或入口错误、初始栈、系统调用、退出异常 |
| 独立窗 | `ui-desktop --launch-installed` 校验 → `autonix-counter` → Weston → VirtIO GPU | 装载器、共享库、字体、绘制、输入 |
| RQ 窗 | 同一启动器和应用 → Unix 域套接字与共享映射 → 来宾 RQHost → Weston | 对端身份、单实例锁、帧传递、断连与清退 |

宿主负责制备、QEMU、输入注入和观察画面。保留从固件引导到应用退出的串口日志、内核构建摘要和本次运行编号。禁用宿主显示套接字透传。用户态模拟、宿主窗口、预录画面与 shell 中手工打印的输出均不能证明来宾运行。

## 3. 技术栈

Linux 构建环境、x86_64 QEMU 全系统模拟、UEFI/OVMF、VirtIO GPU 与输入、StarryOS、Alpine 基础镜像、独立装配的 GNU 运行库和 Weston DRM/pixman。AutoOS 使用直接 AC、A2R、`ui-desktop` 和 `auto-ui-tool rqhost`。记录实际软件渲染路径及 QEMU 加速方式，首期不作性能承诺。

## 4. 需求分析与背景调查

依据 2026-12-26 用户裁定、[设计 06 §1.1](../../design/06-low-power-devices-and-kernel-roadmap.md#kernel-ports) 和 [K-01](../../roadmaps/autoos-kernel-ports.md#k-01)。用户已授权执行首期 QEMU 和两类程序验证。主改面在 AutoOS 的实验装配与验收。外仓只读复用，后续若需修改上游或公共运行时，由主改仓另立互链计划。

| 输入 | 已核实基线与用途 |
|---|---|
| 上游 | [TGOSKits `79fe5091`](https://github.com/rcore-os/tgoskits/tree/79fe50912188a2067acfe85d2a0b1c706cb39c96/os/StarryOS)。[glibc](https://github.com/rcore-os/tgoskits/tree/79fe50912188a2067acfe85d2a0b1c706cb39c96/apps/starry/glibc-dynamic-smoke) 与 [Wayland](https://github.com/rcore-os/tgoskits/blob/79fe50912188a2067acfe85d2a0b1c706cb39c96/apps/starry/wayland/README_CN.md) 各有自己的预装流程。上游结果仅供定位。 |
| AutoLang | 检视 `4e0745ae68` 的 [ELF 生成入口](../../../../auto-lang/crates/native/examples/ace-linux-hello.rs) 与 [静态 ELF 规范](../../../../auto-lang/docs/specs/auto-ac/linux-native-platform.md)。[PLAN-1378](../../../../auto-lang/docs/reports/plan-1378.md) 已提供 x86_64 Linux 对照。 |
| AutoOS 与发行仓 | 在 AutoOS `6954e49` 核对 [PLAN-109](../../reports/plan-109.md) 和 [D06 r05 冻结记录](../../reports/plan-109-freeze.json)。发行仓 `936e5b7` 的[运行库配置](../../../../auto-os-distro/modules/m35-release.nix)与[启动合同](../../specs/release/linux-app-launch.md)约束装配。Counter 无服务依赖，包 ABI 为 `x86_64-unknown-linux-gnu.2.42`。 |
| AutoUI | 检视 `6b3cde565` 的[本地传输](../../../../auto-ui/crates/auto-ui-runtime/src/ui/desktop_protocol/transport.rs)和[双进程测试](../../../../auto-ui/crates/auto-ui-runtime/src/ui/desktop_protocol/linux_ipc_tests.rs)。用其行为设计 IPC 用例。实际运行的应用及宿主身份按 D06 摘要核对。 |

## 5. 详细设计

1. **固定输入。** 将 §6 的 Auto 产物和 D06 冻结载荷分发给 Aunix 与 StarryOS。两端分别计算 SHA-256，核对应用、启动器、宿主、包和独立发行记录。基础镜像、APK、运行库、固件和工具版本写入运行清单。调整运行库时保留原 ELF，记录差异。
2. **先隔离基础 ABI。** 在最小 StarryOS 来宾上直接执行 `hello-ac.elf`，把两个输出流分别重定向至文件，立即保存子进程退出码。回收原始字节，排除串口换行转换。若图形案例使用不同内核配置，在最终图形来宾上重放同一 ELF。
3. **组合图形来宾。** 将本仓拟建的 `experiments/starryos/autoos-counter/` 复制到隔离 TGOSKits 检出的 `apps/starry/autoos-counter/`。沿用上游 Wayland 的 x86_64 构建与 QEMU 配置、APK 预取和离线安装方法。每次由 `prebuild.sh` 把载荷与依赖复制到 `$STARRY_OVERLAY_DIR`。[上游构建器](https://github.com/rcore-os/tgoskits/blob/79fe50912188a2067acfe85d2a0b1c706cb39c96/scripts/axbuild/src/app/starry/rootfs.rs#L104-L169) 会重建副本，不能依赖前一次启动写入的文件。
4. **隔离依赖。** 核对 `/lib64/ld-linux-x86-64.so.2`、glibc、OpenSSL 3、Wayland、XKB、字体及实际使用的图形库。保留需要的原路径，按进程设置库搜索路径，避免替换 Alpine 系统库。用同一用户和私有、权限 0700 的 `XDG_RUNTIME_DIR` 启动 Weston 与客户端。记录使用的 Wayland socket、进程和加载库。
5. **验证窗口。** 保留串口，将上游的无图形输出设置改为 QEMU 本地显示或仅绑定回环地址的 VNC，驱动来宾鼠标。复用上游测试时，待其清理合成器后再启动独立的 Weston 会话。保存每步画面、PID 和应用日志。上游 `WAYLAND_TEST_PASSED` 只结束上游检查，AutoOS 案例使用独立的结束标记并核对完整证据。
6. **区分两种宿主启动路径。** [启动器自动拉起 RQHost](../../../host/desktop/src/linux_pkg.rs#L1031) 时将其标准流置空。首次使用空闲的会话目录，记录启动器报告的宿主 PID、监听端点、连接双方和进程回收。断连用例另起一轮，在相同用户和图形会话中显式运行 `"$AUTO_OS_RQHOST_LAUNCHER" rqhost`，保存其双流，确认客户端连接此实例后再向它发 SIGTERM。对照 [OS-107 的 HostLost 记录](../../reports/plan-107.md)。

### 规范增量

本期只新增实验装配和已交付接口的跨内核验证，不修改应用包、Linux 启动或 RQ 协议，无规范增量。若缺少必要的内核能力，记录最小复现、责任与关闭条件到[债务台账](../DEBTS.md)，受阻项保持未通过。合入时按实测范围更新设计 §1.1 与 K-01 状态。

## 6. 测试设计

以下为实施期入口。实测命令、版本、退出码与证据见 §9 和[执行报告](../../reports/plan-125.md)。复审人在同一实施树重放。

**准备固定输入。** 从 AutoLang 根运行，`OUT` 是新建的绝对输出目录，Linux 构建机将 `ACE_LINUX_ELF_LINKER` 指向可执行的 GNU 风格 `ld.lld` 绝对路径。只取生成的 ELF 作为原生用例。

```bash
cargo run --locked -p ace-native --example ace-linux-hello -- crates/native/tests/cases/linux_hello.at "$OUT"
readelf -h -l -d "$OUT/hello-ac.elf"
sha256sum "$OUT/hello-ac.elf"
```

从 AutoOS 根运行，`P` 指向 D06 r05 的 `d06-pack` 目录，包含展开目录和离线包。当前主机可从 `D:/autostack/plan-artifacts/plan-109/auto-os-distro/r05/d06-pack` 取得。缺件时按冻结记录恢复。

```bash
python -B scripts/check_d06_candidate.py docs/reports/plan-109-freeze.json --stage "$P/stage" --pack "$P/os108-d06-r05.tar.zst"
```

**上游对照。** 在以下提交的 TGOSKits 根目录逐条执行，使用带依赖的隔离 Linux 环境。

```bash
test "$(git rev-parse HEAD)" = 79fe50912188a2067acfe85d2a0b1c706cb39c96
cargo xtask starry app qemu -t qemu/rust-hello --arch x86_64
cargo xtask starry app qemu -t glibc-dynamic-smoke --arch x86_64
cargo xtask starry app qemu -t wayland --arch x86_64
```

**应用入口。** T-03、T-04 新建并装入案例后，在 TGOSKits 根运行 `cargo xtask starry app qemu -t autoos-counter --arch x86_64`。下列来宾命令同样用于 Linux 对照。`R` 指向只读的 `stage/payload` 对应目录，`MODE` 依次为 `independent` 和 `rq`。先用末尾带 `--verify-only` 的命令做预检，再执行原命令开窗。

```bash
export AUTO_OS_RQHOST_LAUNCHER="$R/libexec/autoos/tools-checked-av/bin/auto-ui-tool"
"$R/bin/ui-desktop" --launch-installed counter --render-mode "$MODE" \
  --packages-root "$R/share/autoos/packages" \
  --release-manifest "$R/share/autoos/releases/counter.release.json"
```

| 用例 | 观测与反例 | 验收 |
|---|---|---|
| V-01 身份与上游 | 校验制品和来宾身份。分列上游 Rust、glibc 和 Wayland 的退出码及各自成功记录。用错架构或不同摘要的输入时，必须在执行前拒绝。 | AC-01 |
| V-02 原生 | 静态 x86_64 `ET_EXEC`，无 `PT_INTERP`、`PT_DYNAMIC`。双方 stdout 均为 14 字节 `Hello, world!\n`，stderr 空，退出 0。仅有启动日志、输出多一个字节或非零退出时检查失败。 | AC-02 |
| V-03 装载与通信 | 两模式预检成功且不启应用。另在副本中改动一个 ELF 字节，要求摘要失败、零启动。用非零 UID 的两个进程互发消息，核对双方 `SO_PEERCRED` 与对端实际 PID、UID，确认共享映射写入可见。独立打开同一锁文件，要求第二次非阻塞排他锁请求被拒，释放后可再取得。 | AC-03 |
| V-04 独立窗 | 记录初值 0，点击两次 `+` 依次看到 1、2，点 Reset 回到 0。关闭后应用正常退出，重开从 0 开始。全程无 RQHost 接管。 | AC-04 |
| V-05 RQ 窗 | 核对来宾内的宿主与客户端连接，在 RQ 窗重复 V-04 的点击、复位和重开序列。末窗关闭后应用与本次宿主退出。按 §5 第 6 项中断显式启动的宿主，客户端报告 `HostLost` 并退出，无独立窗回退或残留进程。 | AC-04 |
| V-06 复跑 | 从干净副本冷启，重放 V-02～V-05。用缺失 RQ 证据、错运行编号和仅有上游成功标记的记录测试检查脚本，均应失败。 | AC-05 |

## 7. 验收标准

- AC-01　可从锁定输入重建实验，能区分 Aunix 对照、上游用例和 AutoOS 所在的 StarryOS 来宾。启动前拒绝错件。
- AC-02　同一份直接 AC 原生 ELF 在 Linux 与 StarryOS 的输出、错误流和退出状态完全符合 V-02。
- AC-03　动态依赖可追溯，包校验与 IPC 正反例通过，未绕过身份或锁检查。
- AC-04　同一份 Counter 在两端的两种模式均完成可见交互和重开，真实进程、宿主路径与 V-04、V-05 一致。
- AC-05　独立冷启能够重复结果，缺证据时检查失败。报告列出通过、失败、受阻、未验与范围限制，任何必验用例受阻均不能签收 K-01。

## 8. 执行步骤

实施阶段在复核后的 AutoOS main 建 `D:/autostack/.wt/os-125/auto-os`，分支 `plan-125-dev`。主检出维护计划，实施和独立复审顺序使用同一专树。TGOSKits 使用独立检出。依赖按环境变量、兄弟检出、主检出解析，禁止链接。任务按下列编号记录依赖与证据。

- [x] T-01 work · 核对 §4、§6 输入及 [D06 校验脚本](../../../scripts/check_d06_candidate.py)，新增 `experiments/starryos/README.md`，记录 Aunix 对照与上游基线，验 V-01 / AC-01。
- [x] T-02 work · 接 T-01，在 `experiments/starryos/` 新增制品检查与来宾原生程序脚本，交付原始双流与退出码，验 V-02 / AC-02。
- [x] T-03 work · 接 T-02，新增 `experiments/starryos/autoos-counter/` 的构建、QEMU 配置、预装和来宾脚本。按 §5 装载同批制品、重放原生程序并加入最小 IPC 用例，验 V-02、V-03 / AC-02、AC-03。
- [x] T-04 work · 接 T-03，补齐案例中的 Weston、两模式启动与输入记录。按 [linux_pkg.rs](../../../host/desktop/src/linux_pkg.rs) 的 `resolve_and_verify`、`ensure_session_rqhost` 核对路径，验 V-04、V-05 / AC-04。
- [x] T-05 work · 接 T-04，新增 `experiments/starryos/check_results.py` 和 `docs/reports/plan-125.md`。冷启重放并记录证据目录与摘要，验 V-06 / AC-05，汇总全部 AC。
- [x] T-06 review · 接 T-05，独立复验同一提交的 V-01～V-06，核对原始日志、真实点击画面与进程回收，写入 `docs/reviews/plan-125.md`。
- [x] T-07 merge · 接复审通过的提交，执行本仓子模块健康检查，复核 AC-01～AC-05、规范增量与债务，按实际结果更新路线、归档和反链。

## 9. 复审记录

- 2026-12-26 · `stage: merge` · r1 · T-07 · `archived`、`cleaned` · `outcome: pass`（本次仅豁免 AutoTools 独立检出缺件）。归档提交 `7e44a9b2df9f1a7b48fa31a09d133e0cb87859e2` 已推送并核对远端，任务 7/7，核对本次涉及的 95 个链接和锚点。设计 06、内核路线的 Git blob 分别为 `2b758fd6`、`f7603d82`。保留 PLAN-126 进度并修复指向本计划的反链。
  - 专树无未提交或忽略文件，分支已合入本地及远端主线。Bash、PowerShell 两项 wt-guard 均通过后移除 `D:/autostack/.wt/os-125/auto-os`、已合入的 `plan-125-dev` 和空组。主仓 144 个未跟踪文件与 auto-scape 内 1 个文件的 SHA-256、子模块提交均与开始时相同。
  - 清理 6 个一次性磁盘和 Linux 生成的构建目录。按 `D:/autostack/plan-artifacts/.retention/policy.json` 中 `os-125` 登记留存原始日志、画面、冻结输入、内核与复现环境。AutoOS 装配和 AutoUI 负责，待机型边界、首帧和回收问题按台账关闭后释放。

- 2026-12-26 · `stage: merge` · r1 · T-07 · `prepared`、`landed`、`canonical_verified`。独立终审通过后同步远端 `bfedf5ca18f02ddd4bc23f4bac0fa2e540c1cd26`，保留 PLAN-114、PLAN-126 和 AutoTools 登记。主检出 `7d1e96e` 快进到 `b5ed4f10b3ca73e2a2730ca88e4c3c475402839b`。变基前后专树干净、双守卫通过。受审实验目录 Git 树 `3e8aa8e1ebfa0c0d28ee1fa2e72d87ea8c34b6e7` 不变。[终审](../../reviews/plan-125.md)及[报告](../../reports/plan-125.md)落地时 Git blob 分别为 `7a157164`、`f8c404f9`。无 Spec、产品包、内核、应用协议、清单和 gitlink 增量。
  - 两组 `git range-diff` 均逐项等价。计划 b075034→263feaa、72be6d1→0a53617、83c7b9f→b339dc0、8bda748→77966de、812c4fd→7d1e96e。专树 e2b510b→40a291d、c7c5bd4→b8ec2fe、cdccbc8→fab9228、c4a25a9→8795b73、9f16984→e1bf104、1cd936f→d114201、bcfa4c6→3ce86b7、41faffe→027d427。其后 `8d022cb`、`b5ed4f1` 只补集成记录与债务。
  - 13:48～14:07 观察到其他工作树编译，期间并行完成定向复现和来宾实验。14:07:07 复核 Windows 和 WSL 空闲，在 `027d427` 上统一回归。无准备构建，12/12 单测（发现 0.0617929 秒，执行 0.073 秒，含进程 0.3439825 秒，最长 0.0174822 秒）。a7、a8、review1 各验真并拒绝 12 项反例，含进程分别 0.5133129、0.4886780、0.5105884 秒。D06 r05 归档和展开目录 6 应用、35 个载荷，1.1061988 秒通过。未执行外仓全量回归。
  - 子模块体检 5.0910684 秒退出 1。对账 3.1317725 秒，26 个子模块指针一致、暂存删除 0，原 29 个入口齐全。用户于 2026-12-26 仅对本次合入豁免远端新增的 [auto-tools 缺件](../DEBTS.md#auto-tools-manifest-coverage)，原登记及缺口保留。
  - `archived` · [设计 06](../../design/06-low-power-devices-and-kernel-roadmap.md#kernel-ports) 和 [K-01](../../roadmaps/autoos-kernel-ports.md#k-01) 仅按 x86_64 q35 单应用实测更新，K-02 zCore 待立项。保留[来宾限制](../DEBTS.md#starryos-qemu-125)。

- 2026-12-26 · `stage: review` · r1 · `review_scope: final` · `outcome: pass` · `next: merge`。基线 `8bda748`，`reviewed_commit: bcfa4c61374139fd7988e3177a719b78da4b87e6`，[第二轮独立复审](../../reviews/plan-125.md#第二轮--2026-12-26) `41faffebb842caedf918ca3fcfa5fd127483fa6c` 仅增评审文档。F1、F2 均关闭，T-06、V-01～V-06、AC-01～AC-05 通过。复核 a7、a8、review1，36 项反例全部拒绝，另验断连帧与原生串口变异，含关机 0.986517516 秒。无规范增量，T-07 待集成回归、子模块体检、路线、归档和清理。

- 2026-12-26 · `stage: work` · r1 修复 1 · `outcome: pass` · `next: review`。原专树 `plan-125-dev`，基面、依赖和冻结输入不变。修复 `1cd936f`、[报告](../../reports/plan-125.md) `bcfa4c61374139fd7988e3177a719b78da4b87e6`。T-02、T-05 已重放。F1 在 a7 临时副本上作 2 阳性、6 反例，最长 0.3947620 秒。a7、a8、新冷启 review1 的原件逐项核对摘要并各拒绝 12 个反例，分别 0.959、0.871、0.943 秒。F2 错基础盘 0.415 秒拒绝，`minimal-review3` 从装盘到关机 14.548 秒，含已就绪来宾上的原生程序验证及退出清理 0.986517 秒。图形冷启 96.572 秒，逐窗工具最长 2.888 秒。V-02、V-05、V-06 / AC-02、AC-04、AC-05 及相关控制通过。原始错误、复验命令和画面见报告。待 T-06 再审及 T-07 合入门。

- 2026-12-26 · `stage: review` · r1 · `outcome: needs_fix` · `next: work`。独立终审 [第一轮](../../reviews/plan-125.md) `9f16984`，主检出基线 `72be6d1`，专树 `c4a25a95ea2b1afa0cb15b5fe37cc769b18ede49`。重开 T-02（V-02 / AC-02，完整原生检查与来宾准备计时）及 T-05（V-05、V-06 / AC-04、AC-05，中断前缺画面仍通过）。保留其余原始结果，待修复、重放和独立复核。

- 2026-12-26 · `stage: work` · r1 · `outcome: pass` · `next: review`。T-01～T-05、V-01～V-06、AC-01～AC-05 实施侧通过。专树 `D:/autostack/.wt/os-125/auto-os`，`plan-125-dev`，基面 `117a1b1`，输入和探针 `e2b510b`，装配 `c7c5bd4`，终版代码 `cdccbc8`，报告及台账 `c4a25a95ea2b1afa0cb15b5fe37cc769b18ede49`。主检出只更新 Plan。未合入或发布。专树中的 `docs/reports/plan-125.md`、`experiments/starryos/README.md` 和 `docs/plans/DEBTS.md#starryos-qemu-125` 供 T-06 复审。
  - TGOSKits `79fe50912188a2067acfe85d2a0b1c706cb39c96`，AutoLang `4e0745ae68`，发行仓 `936e5b7` 的 D06 r05，AutoUI `6b3cde565` 仅供接口核对。Windows dev 构建原生 ELF 348.4979496 秒。Aunix Live 和 StarryOS 来宾使用同七件输入。上游 Rust、glibc、Wayland 分别 1003.952、119.263、971.936 秒，全部退出 0。glibc 默认软件模拟超时，KVM 重试通过。
  - x86_64 QEMU/KVM、q35、Weston DRM/pixman。原生程序 14 字节、无 stderr、退出 0。独立和 RQ 两模式均完成 0→1→2→复位 0、关闭、重开 0。自动宿主通过子进程托管收取真实退出状态，显式宿主 SIGTERM 后客户端报告 HostLost，均无残留。保留旧机型缺表、首帧时序和无托管回收差异，未修改公共接口或内核。
  - 证据 `D:/autostack/plan-artifacts/plan-125/` 下 `aunix/`、`control/` 和 `starry/{a7,a8}/`。两次冷启集成总计分别 102.179、65.594 秒，逐窗工具最长 2.640 秒。最终 12 项单测 0.083 秒，含启动及发现 0.3818805 秒。两轮取证检查及 9 个反例分别 0.375、0.260 秒。早期失败与定位见报告。T-06 独立复验、T-07 合入统一回归、子模块健康、路线更新与归档仍待处理。

- 2026-12-26 · `stage: work` · r1 启动。专树 `D:/autostack/.wt/os-125/auto-os`，分支 `plan-125-dev`，基面 `117a1b1`。证据目录 `D:/autostack/plan-artifacts/plan-125/`，Linux 构建和来宾镜像在 WSL Ubuntu-22.04 的 `/home/visus/plan-125/`。主检出保留无关工作。

- 2026-12-26 · `stage: new` · `PLAN-125` · `plan_revision: 1` · `outcome: pass` · `next: work`（待启动）。依据设计 06 r4 §1.1、K-01 和本计划 §§1～8 登记。仅完成文档与输入核对，执行 0/7，无来宾实测或独立复审结论。

## 10. 待澄清事项

当前无产品决策待定。执行机、工具、运行库、图形后端和已知限制已记录在实施报告中。若后续需要变更公共接口或更换冻结载荷，按对应仓流程另行修订。
