---
plan_id: PLAN-062
status: executing
feature_name: Linux 平台准入：Counter、Notes 原生 Rust、RQHost 与 Nix 安装
author: [codex]
created_at: 2026-11-05
updated_at: 2026-12-13
plan_revision: 2
current_step: 6
total_steps: 13
depends_on: [auto-ui/PLAN-063, auto-ui/PLAN-073]
supersedes_spec_components:
  - auto-notes/docs/specs/notes/standalone-runtime.md
new_spec_components:
  - docs/specs/platforms/linux-app-admission.md
  - auto-ui/docs/specs/runtime/linux-rqhost-local-runtime.md
  - auto-ui/docs/specs/runtime/native-rust-app-validation.md
  - auto-man/docs/specs/cli/linux-native-delivery.md
  - auto-os-distro/docs/specs/app-packaging.md
touched_goals: []
affects: [linux-admission, rqhost-transport, shared-memory, native-input, rust-app-delivery, notes-persistence, nix-packaging]
---

# PLAN-062：Linux 平台准入门

## 0. 变更摘要

用真实 Counter 与 Notes，在指定 NixOS + COSMIC/Wayland 环境跑通 **Auto 源码 → Rust 工程 → Linux ELF → 独立原生窗 / RQHost → 真实输入与保存 → 关闭重开 → Nix 包安装**。四个必过单元为 Counter×independent/rq、Notes×independent/rq；源码开发态通过后，干净机器安装态重复四项。

**路线归属：Linux发行版（Autonix）M1→M2的应用平台准入支线**，不新增第五产品阶段；这里的发行版M1不同于拆分重构路线Windows M1。本Plan不属于Windows RQ-W完成的必需分母，不是语言989/Windows M1/tag-ready的硬前置；不因同一Host/同仓代码就让Windows收尾等待Linux环境。若将Linux支持加入该里程碑声明，须先明确扩大范围并修订对应合同，不能静默改变支持面。

本Plan不关闭发行版尚未取证的安装/更新/回退项目，不代表全部应用已可移植，也不替代M3自有桌面/合成器。**2026-12-07按用户“完成计划062”进入executing（0/13）**：r2合同（G1～G5、13任务、12 AC、SD-01～06）不变；发行源已定位、目标VM在运行但客体SSH无凭据、中文IME未见配置，T-01保持未完成，T-02仅有WSL开发线索；详见§9工作记录。

## 1. 目标

1. **G1 可重建**：在 Linux 从锁定源码生成并编译 Counter、Notes 为真实 ELF；固定 CLI、生成器、语言 SDK、主题/文档/数据库等依赖组合和全部 Cargo/Nix 锁。
2. **G2 四格真实运行**：同一应用的同一个已编译入口分别以 independent 和 rq 运行；模式、进程、宿主与窗口身份可证明，无静默回退 VM/Vue/独立窗冒充 RQHost。
3. **G3 真实任务**：Counter 交互值正确；Notes 的中文/ASCII/emoji 输入、保存、失败保稿、关闭重开和下一次保存正确，沿用稳定 ID/revision/SQLite 契约。
4. **G4 生命周期**：两个应用共用一个 RQHost 时互不串状态，正常关闭与宿主故障有界回收，旁观用户进程不被结束。
5. **G5 Nix 交付**：Counter、Notes 与所需 RQHost 运行闭包可在干净 NixOS 安装使用，无开发机源码目录、共享 target 或运行时 Cargo/npm 构建依赖。

非目标：完整 Linux 发行/设备矩阵；替换 COSMIC 会话；新编译器/ACE/自举全量完成；全应用迁移；重做 Notes 编辑器/存储模型；远程跨机 RQHost；Windows 行为改变；修改 apps.manifest 全局默认或批量升级无关产品 gitlink；全量图形/语言回归重跑。源码修复只能服务上述闭环，不能用删功能/降级绕过验收。

## 2. 架构方案

```text
UI Counter 源 / Notes 独立产品源
  → AutoMan CLI / tool 协议编排
  → AutoUI rust_ui + AutoLang A2R / SDK + Web 后端服务组合
  → Linux 编译工程、来源 receipt 与 ELF
       ├─ independent：应用自有原生窗口
       └─ rq：应用进程 → 同用户 UDS / OS 共享映射 → RQHost → COSMIC Wayland 窗口
  → Nix 固定源构建、runtime 闭包与启动器
  → 干净 NixOS 安装后重复两应用×两模式的真实任务
```

### 仓库与写入归属

| 仓 | 当前事实/缺口 | 本计划责任 | 执行位置（拟定，work 再核） |
|---|---|---|---|
| auto-os | 发行路线/产品准入 owner；Windows 054/063已归档且具名边界保留，不能把Windows通过当Linux验收 | 唯一主计划、跨仓组合身份、Linux 驱动/证据汇总和最终准入结论 | D:/autostack/.wt/os-062/auto-os，codex/plan-062-dev |
| auto-ui | transport 非 Windows listen/connect/claim 为错误占位；shm 为进程内 HashMap；win_ime 非 Windows no-op；生成器有 rq/independent 分支但 Notes 初始化/编辑面覆盖未证明 | Linux 本地 IPC/共享映射/仲裁与清理，Wayland 输入/IME与编辑面，Rust 生成和真实宿主；Counter 源属于本仓 | D:/autostack/.wt/os-062/auto-ui，codex/plan-062-ui-dev |
| auto-man | build/run/rqhost 编排已存在；Linux 命名/工具发现/子进程/资源发布完整链路未验 | 固定工具与 backend 选择、Linux 可执行文件发现、退出码、打包入口；不接管 UI/语言实现 | D:/autostack/.wt/os-062/auto-man，codex/plan-062-man-dev |
| auto-lang | 已有 A2R 和 SDK，Windows 生成成功不能推出 Linux 消费通过；本轮未证明语言缺陷 | 默认是固定 SDK 输入；仅对 T-04 复现并归属确认的转译/运行时缺陷做必要修复与对应固定组回归 | 需要修改才建 D:/autostack/.wt/os-062/auto-lang，codex/plan-062-lang-dev |
| auto-notes | 产品持久化/VM 原生门已有；现有 verify_standalone 默认 .exe/Windows process-group/taskkill，未提供 Linux 完整 Rust×RQHost 证据 | 在真实产品上补 Linux Rust 测试/启动适配，复用编辑与仓储，不复制产品或降级为 Counter 式替身 | D:/autostack/auto-notes 独立 clone main；一 app 一写入者，不在 apps/ 子模块或另一个 app worktree 开发 |
| auto-os-distro | 发行构建来源待重新定位；r1所述D:/autostack/auto-os-distro本轮不存在，旧M1提交/分支仅历史，当前flake/包输出未知 | 新增纯 Nix 源构建与安装闭包，干净 NixOS 四格验收；不顺带合并未验收 M1 | D:/autostack/.wt/os-062/auto-os-distro，codex/plan-062-distro-dev，仅作宿主分组名称示意；实际Linux路径/正式M1来源须T-01核验，不假定目录/flake已存在 |
| auto-web / auto-down | 当前 CLI/Notes 组合可能需要 Web 服务和文档资产 | 锁定、清点实际依赖与来源；默认只读消费，不复制实现到语言/UI；如出现需改 owner 的阻塞先具名判定 | 必要时同组真实 detached 依赖 worktree；不建链接 |

跨仓改动各自提交，未批准的新需求进入修订或子计划，不把所有问题笼统归为语言。两边 README/计划需互链本主计划；不再在语言仓分配另一份同范围主计划。

### r2：环境职责、来源门与权威工作位置

| 条件/阶段 | 允许工作与硬门 | 唯一关闭证据 |
|---|---|---|
| 当前Windows会话（仅规划） | 编排/改Plan/读取仓与历史来源；不能把Windows编译或窗口当Linux准入 | 本轮无环境/运行PASS，环境尚未尝试 |
| 后续环境准备（在另行授权的尝试中） | 首选复用VMware中已有NixOS+COSMIC安装；只读核盘/快照与会话，缺失时给具名环境缺口及安装方案，不擅自擦盘/重装 | E-01目标系统/根盘，E-02真实Wayland和图形后端，E-03发行源/锁，E-04连接/工作区/输入法条件；T-01消费，见V-15/16 |
| 可选WSL2 Ubuntu/WSLg | 只作Linux构建/真实双进程IPC/共享映射与窗口探针；可以完全不用，避免同时维护两套正式实现 | 明确WSL/Ubuntu结果只算开发证据，不能抵正式NixOS/COSMIC四格或安装态 |
| 正式Linux执行 | T-01先定位并冻结目标NixOS、COSMIC、Nix锁、内核/架构、GPU/driver/wgpu adapter/backend、locale/字体/IME、仓来源/独立提交与输出路径；T-02全链探针须目标可用 | 当前r1首验候选NixOS26.05/x86_64/COSMIC保留，具体版本/flake依实际来源核定；无依据不自动换最新/降成Ubuntu验收 |
| 生产实现与Windows回归 | 每仓一个权威Linux原生实施树/Notes独立clone，实施/自检/独立review同树；Windows只留只读消费或单独登记Windows回归树，不在两边并写同一代码 | T-01明确真实Linux绝对路径、分支、完整SHA与Windows摘要scope映射；commit/审定补丁按序传递，记录权限/可执行位和文件哈希，无junction/symlink桥接 |
| Nix构建及干净安装 | T-09/10消费确认的发行构建源与闭包；仅在目标NixOS+COSMIC普通用户Wayland会话签最终结论 | 干净测试用户/隔离安装态重复四格，不能借源码/开发PATH/WSLg/Live介质补件 |

E-01～04是T-01的环境输入，不是新增完成步骤；总任务仍13。环境准备完成不等本Plan启动或T-01全部完成。图形不就绪、发行源未定位/无可追溯锁、输入法未具备均具名pending；可独立的只读盘点允许先做，不运行受阻的正式门。

Linux生产源目录不直接依赖D盘共享检出、Windows target或旧exe。宿主D:/autostack/.wt/os-062表格是原分组命名/可选Windows回归布局示意，不是Linux绝对执行路径。Linux发行主源及Notes独立clone的实际位置均须冻结；不改未知已有VM/ISO及他方WIP。

Windows互不等待规则：OS062只对实际修改的共用protocol/resource/生成器入口做原Windows行为回归。发现共享回归回实际owner修复，不能把整个OS062/发行环境变为Windows M1前置。反之，OS063已归档的Todo/Video覆盖或测量holds也不由本Plan无界接管；仅命中Counter/Notes本四格的真实根因才在本scope关闭。承诺面有新架构需求则有界needs_replan，不减四格。

## 3. 技术栈与首验范围

- 平台：x86_64-linux；锁定 M1 NixOS 26.05 + COSMIC；真实普通用户 Wayland 会话；VMware 4 vCPU/8 GiB/3D、约60 GiB独立测试盘仅为r1资源参考，T-01按实测空间/构建需求登记；不是性能承诺或强制重分配。软件渲染可作诊断，不能冒充承诺的 GPU 路径。
- 首验只承诺这一组合；WSLg/Xvfb/Ubuntu/纯 X11 可作开发探针，不替代 NixOS COSMIC/Wayland 的最终结果。记录实际窗口 backend，不能只凭 WAYLAND_DISPLAY 环境变量判断。
- Counter：auto-ui/examples/ui/002-counter/{pac.at,src/front/app.at}，真实主题依赖 packages/themes；不新增持久化需求。
- Notes：auto-notes/{pac.at,src/front,src/back}；api:rust、NOTES_DATA_DIR、inbox.db、NoteDocument/revision 沿现有契约；输入保存测试只使用隔离合成数据。
- 编译入口：auto build -r rust；运行入口为发布 ELF 的 --render-mode independent / --render-mode rq。`auto run -r vm`、Rust API server 或窗口存活均不能替代完整 Rust 前端验收。
- RQHost 仍是运行服务依赖；“独立 Rust 应用”不承诺单文件/零运行库。Nix 必须把所需 auto rqhost 或私有稳定宿主启动器和资源一起闭包交付。
- 网络：构建/安装允许联网取固定输入，运行 Counter/Notes 本地任务不要求外网；本计划不承诺首次无网构建。

## 4. 需求分析与背景调查

### 4.1 当前授权与实施边界

2026-11-10用户明确：“先把OS062修订到r2，然后再去尝试Nix+COSMIC环境”，并确认其归Linux发行版支线。本轮允许现有Plan及路线/战略文档修订；不实施代码、不创建工作树/材料scope、不调用WSL/VM、不安装或格式化系统、不运行Cargo/GUI、不提交或改gitlink、不新开代理/聊天。原来两应用×两模式、开发态+安装态的义务全部保留，13任务/12 AC不减。

后续环境尝试先只读核已安装系统和可取回发行来源，复用已有盘/快照；VMDK大小/欢迎页/Live镜像不证明硬盘安装。新安装、分区、重装或改变用户VM配置按实际后续授权办理，本轮没有预先批准。用户未指定预算、模型或并行代理。

### 4.2 r2只读观察（不是执行冻结）

| 仓 | HEAD | 本Plan消费边界 |
|---|---|---|
| auto-os | b15dd7368783f9722b5b4d09caf734f7dfee9462 | T-01重新冻结真实兼容源/工具/产物，主检出WIP不作候选 |
| auto-ui | 0867e2011a79fc18320ab47f8bdec41002e65118 | T-01重新冻结真实兼容源/工具/产物，主检出WIP不作候选 |
| auto-man | 347c29f7ddc6650a94548f4523b3bc8f0e7cae17 | T-01重新冻结真实兼容源/工具/产物，主检出WIP不作候选 |
| auto-lang | 003fa8816f3d10d185247dc74cba216a1b3b9d77 | T-01重新冻结真实兼容源/工具/产物，主检出WIP不作候选 |
| auto-notes | 1aa2e7251c9c437d3bf53ca935d539bd4fc499be | T-01重新冻结真实兼容源/工具/产物，主检出WIP不作候选 |

UI061/062/063/073及074/075已归档，分别有wire/资源、公开remote入口/输入服务/调度、连续媒体与资源反例、desktop attach修复/预算合同可消费；OS054/063也已归档，但OS063记录6/8嵌入、Todo/Video覆盖缺口及物理上屏/GPU/高刷新等未测，不外推Linux。这里只核已交源码/Spec，未重跑其旧证据；archived不抹去审查来源/具名边界。独立standalone-rq首验不强制依赖OS桌面全部组合，不要求ACE/AGE先迁移。

**发行源码未知**：D:/autostack/auto-os-distro当前不存在；未调用WSL/扫描其他盘/VM，不能据此断言发行工程丢失。r1的5100ce1/79e1435和plan-001-dev记录只在§9作历史线索，必须定位真实仓/分支、可取回提交/flake.lock、M1已有资产及安装状态。未定位时E-03阻断T-09/10和最终准入，不虚构仓或新建空flake替代既有发行源。

### 4.3 已读当前规范与源码

已从AutoUI docs/specs/README.md进入，读RQ四份runtime合同、OS docs/specs/shell/rqhost-assembly-and-fidelity.md及desktop-app-launch.md，Notes standalone-runtime/durable-inbox.md、Man CLI structure-closure.md。发行Spec当前不可读（实际根未定位），保留待T-01补读，不冒称已读。

| 当前来源 | SHA256 | 结论与用途 |
|---|---|---|
| auto-ui/docs/specs/runtime/rq-fidelity-contract.md | f3aef37bf4294ceca2a09a401906f332d8af0b39586a1ca246efa39e94a69df4 | 共享wire/能力/原子帧合同，旧历史段与新增章节合读 |
| auto-ui/docs/specs/runtime/rq-execution-input-and-host-services.md | 38726d00ade75d5c25a991940856ce905b29f3eae90b352f10f1884c3a919e87 | 消费UI063/074/075的真实模式、服务及具名计时边界，不复制旧修复 |
| auto-ui/docs/specs/runtime/rq-continuous-media.md | 1e27842ac6da9ce8cd8cdefea51895991a5e1eee885098441685f2f6820ad408 | 媒体类独立计量、UI类8MiB/s、驻留与槽几何保持，Linux段边界另核 |
| auto-os/docs/specs/shell/rqhost-assembly-and-fidelity.md | ebdca1d08f46fe9425612740a7202d10227d7e209b49a2691ec40996f51380a6 | Windows实际6/8及测量holds，不当Linux支持 |
| auto-ui/crates/auto-ui-runtime/src/ui/desktop_protocol/transport.rs | 3b3b1dd3faf06e9d8f398d8d298ef7205cea0edde2f0252ca09f86cdba2a65db | non-Windows pipe_stub仍为明确错误 |
| auto-ui/crates/auto-ui-runtime/src/ui/desktop_protocol/shm.rs | 7d391d73d90a02d49fbbf230be8fc06c62fe51064520b3a49d16018ad663b453 | non-Windows inproc_map仍非真实跨进程共享 |
| auto-ui/crates/auto-ui-runtime/src/ui/desktop_protocol/win_ime.rs | bb3019fcb7bd0cd64fcbdc9b87bf9dcd497dd6a6c90d3d83bd259f55b27c1e81 | non-Windows分支存在，真实Wayland IME须整链验 |
| auto-ui/crates/auto-ui-tools/src/rust_ui.rs | 89fb028c88a917ce9d75029483fdb11ac1f1d74f17c5520796c147f999b0b052 | 当前生成/发布与工具发现入口，Linux整链未证 |

### 4.4 当前缺口与进入门

| ID | 当前观察或待证 | owner/关闭任务 |
|---|---|---|
| E-01/02 | 本轮未探测已安装NixOS根盘/COSMIC会话、wgpu adapter/backend或输入法；VMware勾3D不等GPU路径已证 | 环境准备→T-01/V-15；未就绪先给环境缺口，软件回退只算诊断 |
| E-03/04 | 发行根、锁、Linux源码/SSH或其他连接、唯一写入者/输出映射待定位 | T-01/V-16；不因Windows主仓有源码就假定客体可构建 |
| GAP-01/02 | Linux transport/共享映射仍为占位 | UI/T-02/03真实双进程与所有权/容量负控 |
| GAP-03/04 | 新输入服务/模式可复用，但中文IME、Notes完整Rust编辑/初始化/保存未在目标会话验证 | UI+Man+Notes/T-02/04/05/07；禁止VM/Vue/空首帧顶替 |
| GAP-05/06 | Linux ELF/工具/库/发布身份、Notes既有Windows进程驱动需适配 | Man/UI工具/Notes/T-04/07，真实ELF与任务/只读DB断言 |
| GAP-07/08 | 实际Nix app输出及干净安装态未知；新Linux+共用Windows回归未跑 | distro/T-09/10，UI/OS/Notes/T-08/11；未知不记失败或PASS |

## 5. 详细设计

### 5.0 r2环境与正式来源进入门

T-01首先消费环境准备的E-01～04；只读盘点能先做，但目标系统/发行源/图形路径未知时不得勾完T-01。T-02正式整链探针须目标NixOS+COSMIC可用；可选WSL双进程先验只能给设计线索。T-03～08须T-02的真实方案/库/IME与Notes覆盖结论，T-09可提前清点输出但正式source-build需E-03；T-10必须目标干净安装态。先完成环境尝试不自动给代码实施/全部Plan执行授权。

### 5.1 T-02 的有界可行性与设计冻结

在依赖实现前，最多比较两种本地方案：默认候选 **UDS + 同用户私有 runtime 目录中的 OS mmap 文件**，保留现有通道/BufferAlloc 名称语义；备选为 memfd + FD 传递，只有可在既有端点/能力协商内落地才选择。不得以 TCP/浏览器 remote、loopback、把两端塞同进程来绕过 Linux 本地通道要求。

产出UI仓拟新增docs/design/autoui/linux-rqhost-local-runtime.md（实施时注册其设计入口）：明确实际 producer/consumer、地址映射、claim 锁、peer 身份、段所有者、重连/退出策略和所有成功/失败清理点。先做真实 A/B 子进程 create/open/write/read/ack/exit 最小探针，再冻结一个方案；不同时建设两套后端。

同阶段完成整链调查：冻结消费UI073 generation/release/媒体类计量与上传/驻留、槽信用/GPU fence的当前合同，核控制帧8MiB、段64MiB能否容纳两应用合法输入及当前槽几何；不因媒体豁免而暗改段容量，不因Linux移植恢复已撤回词汇。Linux编译/动态库清单；Notes 完整 Rust 编辑/后端初始化的 rq 覆盖（不能只看空白首帧）；实际 IME/输入通路。若发现必须重写整个编辑器、建立新显示协议或引入新平台路线，具名 needs_replan，先修订受影响依赖，不能静默删除 Notes-rq 格。

### 5.2 IPC、共享资源与生命周期契约

- 同一登录 UID 会话的本地应用受支持；runtime 根归该用户、目录 0700，端点/共享文件 0600；拒绝非预期 owner、路径穿越、符号链接或不可证明安全的 runtime 根，不回落公共可写临时目录。
- 单实例 claim 必须原子并覆盖并发启动；不能先探测再孵化造成两个 daemon。只有确认非活动且属于本实例/本用户的残留才回收；旧 socket/段不得冒充新 generation。
- 控制消息沿现有分帧/codec；ULong/size/slot 计算必须 checked，先验容量再分配/映射。首验边界：控制帧最大 8 MiB、单共享段最大 64 MiB；0 slot、越界、乘积溢出、宣称长度超过真实段均具名拒绝。现有合法默认值保留；若 T-02 发现当前必需成功输入超出边界，先修订本计划，不能裁剪合法帧来过门。
- 发布、消费与 ACK 后复用的所有权可观察；关闭只释放相应 app/session 的句柄、槽位、端点，其他客户端保留。不能用进程私有 Arc/Vec 模拟跨进程共享。
- rq 档沿 ClientTarget::Rqhost 的 exit-on-EOF，不改成无界等待/静默 independent 回退；既有 Direct/Broker 的重连语义与 Windows 命名管道行为保持。
- 运行预算：沿用 ensure 的 15s daemon 就绪与现有适用IPC等待语义；UI075的desktop broker attach knob仅在实际使用该入口时适用，不用它掩盖Linux非Windows占位；已编译应用首启最多 120s；正常退出与故障收口各最多 30s。冷构建/下载独立记录，不塞入 UI 就绪预算；timeout 是失败，不算已回收。不得据此给所有 API/任务追加新全局超时。

- 继承当前UI073媒体类独立计量和UI内容类8MiB/s、256MiB/App驻留等适用合同，单位/类别与Linux段64MiB分别对账。Counter/Notes不因此变成视频吞吐认证，合法大资源触段边界时按T-02先作具体修订，不以截帧/降画质保PASS。

### 5.3 编译产物与运行模式

- 两应用从冻结 Auto 源生成 Linux Rust 工程，使用对应 Cargo.lock 和兼容 SDK/生成器；不能直接交付 Windows PE、开发机共享 target 的同名旧程序或改用解释器。
- 记录 ELF header/架构、动态依赖、发布 receipt、二进制哈希和源码关系；用 `file`/`readelf` 加真实执行佐证。生成/编译/发布失败不得替换旧有效产物，错误保留首次失败阶段。
- 同一应用同一 ELF 分别 --render-mode independent 与 --render-mode rq；观测宿主 adopt/connection/app/window 身份，证明 rq 真经宿主产帧及输入回传。已建 rq 代码分支、env、进程存活或无内容截图不能独立充当 PASS。
- rq 形态中 Notes 的初始化 API、编辑动作与保存读回走真实产品；缺少覆盖具名失败，不允许退回 Vue、VM 前端、独立窗或由宿主直接写 DB。

### 5.4 Counter 与 Notes 的任务语义

- Counter 两模式均从 0 开始；真实鼠标/键盘完成 `0 → 1 → 2 → 1 → 0` 并逐次核对显示/状态；退出重开重置为 0，符合原产品，不增添保存计数要求。
- Notes 两模式均通过真实 UI 创建笔记，输入带本轮唯一标记的 ASCII、中文、emoji 与换行；至少一次实际 Linux 输入法组合/提交，防止只测 API/MCP 赋值绕开 IME。鼠标定位、选择/删除、resize 后再输入必须作用于正确文档。
- 保存时以当前稳定 note_id、revision 和既有 NoteDocument 语义核对：UI 成功、API/收据与 SQLite 只读结果一致。不能通过 API 预写后拍窗当输入成功。
- 正常关闭重开保持已提交内容，再次编辑保存 revision 严格推进；先 independent 保存再 rq 重开、反向亦然，数据格式兼容且使用同一指定 NOTES_DATA_DIR。
- 保存失败必须通过既有产品故障入口或确实造成写入失败的隔离目录权限控制触发；原 DB/revision 保持、UI 显示失败且草稿不丢，恢复条件后重试成功。T-02 固定可恢复触发步骤，不把无错误发生的权限修改算失败测试。
- 另保留产品已有崩溃后已提交内容恢复与“下一次保存”用例，移植 Linux 自有进程组清理；不扩大成“所有未保存草稿均保证跨强杀恢复”的新承诺。
- 每次测试隔离 NOTES_DATA_DIR、HOME/XDG、端口、runtime session 名与进程组；默认包不启用 NOTES_TEST_MODE/NOTES_SEED。只回收本次 app 的 frontend/backend/辅助进程；共享 daemon 和旁观者有独立 owner。

完整 Rust 路径的观测入口由 T-02 冻结：若未暴露 MCP 树，采用该运行形态实际具备的原生输入/窗口观测、可见内容和产品持久层只读回证；不得另启 VM 会话提供状态冒充被测 ELF。Linux Wayland 不要求存在 Windows HWND；以真实进程、surface/window、连接和帧的对应关系定位窗口。自动化未覆盖的 IME/输入动作可人工执行并绑定同一 run 的结果，仍是必过项，不因工具缺席跳过。

### 5.5 Nix 构建与安装交付

拟新增输出（由 T-09 提供，当前不可直接调用）：
`packages.x86_64-linux.autonix-counter`、`autonix-notes`、`autonix-rqhost`。

- 固定各仓 commit、Cargo/vendor 输入、主题/文档资产、Nix 锁与源码 hash；多仓 path 依赖在构建组合中保持原名/归属。Nix derivation 不读取 D:/、/mnt/d、/mnt/e 或用户主检出，不夹带 token，也不在构建时绕过 sandbox 下载未锁输入。
- auto CLI/auto-ui-tool/生成器属于构建工具；rq 运行确实需要的 auto rqhost/共享库/字体/主题或文档资产进入运行闭包。清点真实 dependencies，不能因“Rust 编译过”漏 SQLite、显示或文档资源；不预先假定必须引入某个 WebView。
- installed launcher 指向具体 store ELF，并分别支持 --render-mode independent/rq；必要 AUTO_BIN/AUTO_CLI 固定到同闭包宿主。缺件清晰报错，不从开发机 PATH/源目录找回旧程序或临时 Cargo 构建。
- 提供菜单 `.desktop` 和命令行入口；用户可写数据落 XDG/Notes 数据根，Nix store 不可写。包移除不删除用户数据，重装后仍可继续编辑保存。
- 在真实 COSMIC/Wayland 的干净 NixOS 测试用户上，仅依赖包闭包启动四格；不要求整个源码树、Cargo/npm/node 工具或构建缓存。准备闭包可联网，安装完成后本地应用任务在断开外网条件下可运行。
- 若生成工程无法在纯 Nix 构建中重现（动态源码发现、隐式网络/路径、缺锁），T-09 判失败并回 owner 修复，不能仅复制任意开发机 ELF 包一层就称源码包可重建。

### 5.6 产物/证据与交付边界

执行开始登记 owner=auto-os/PLAN-062 的唯一暂存 scope `D:/autostack/plan-artifacts/plan-062/auto-os/`；跨仓按子目录区分，不能与 UI 等仓同号 scope 混写。证据、构建来源清单、探针、导出副本只放统一 scope，不进 Git；仓内受维护的正式 tests/ 与源代码不是一次性探针副本。

Linux/客体的 native 构建优先使用 Nix 受管理 sandbox/构建目录；如需计划专用工作/target/数据缓存，T-01 先登记具体客体路径、owner、其与统一 scope 的关系及关闭条件，禁止另建宿主散落 target/evidence。运行产品的私有 XDG socket 和测试 NOTES_DATA_DIR 按生命周期回收，不把用户正式数据当缓存。旧发行M1 ISO/VM可能仍在r1记载的E盘或其他位置，实际路径须先核；都不是本计划新建可删缓存，不能因目录缺失而擅自搜索后删除或重装。

每条证据绑定全部 source SHA/lock、生成器/CLI/ELF/包 store identity、内核/会话/GPU/backend、用户/运行 ID、输入动作、读回、退出码、PID/端点清理与恢复结果。Git 只保存 Plan 内摘要和已验规范；原始材料在 merge 时按现行政策折叠后回收，具名未解决问题另记 owner/关闭条件。

### 规范增量

均为待实现/复审后定稿的增量，本轮不创建 canonical Specs，不写 legacy specs.json。

| delta_id | add/modify/retire | target | before/after rule | rationale | AC |
|---|---|---|---|---|---|
| SD-01 | add | auto-ui/docs/specs/runtime/linux-rqhost-local-runtime.md | Linux 占位 → 真实本地传输/映射、容量、owner、claim、退出与输入合同 | 不把 Windows/loopback 当 Linux | AC-03、AC-04、AC-06 |
| SD-02 | add | auto-ui/docs/specs/runtime/native-rust-app-validation.md | 原 NVM 为 VM 前端 → 单列完整 Rust 双模式验收，不改旧 NVM 意义 | 防止“原生”形态混淆 | AC-02、AC-04、AC-05 |
| SD-03 | add | auto-man/docs/specs/cli/linux-native-delivery.md | 组合未实证 → 固定工具/产物/模式/失败退出与运行闭包发现 | CLI 编排 owner | AC-02、AC-07 |
| SD-04 | modify | auto-notes/docs/specs/notes/standalone-runtime.md | Windows VM/Vue 门 → 增列 Linux 完整 Rust independent/rq 与同库恢复，原产品语义不变 | Notes 用户任务 | AC-05、AC-06、AC-08 |
| SD-05 | add | docs/specs/platforms/linux-app-admission.md | 无两应用准入合同 → 指定平台、E-01～04来源/环境、四格、兼容身份及Linux发行支线/非Windows M1门边界 | OS 产品准入真值 | AC-01、AC-04、AC-08、AC-10 |
| SD-06 | add | auto-os-distro/docs/specs/app-packaging.md | 无 app 包 → 确认发行源/锁后固定源构建、闭包/入口/数据目录与目标NixOS安装验收 | 发行装配 | AC-07、AC-08 |

语言若无源码/语义改动不制造规范条目；若真实修复改变已承诺语义或源/ABI 支持范围，先修订 Plan 和实际受影响 Spec，不借本计划扩大语言重构。

## 6. 测试设计

### 6.1 必过矩阵与证据分层

| App | 源码构建后的 independent | 源码构建后的 rq | 干净 Nix 安装后的 independent | 干净 Nix 安装后的 rq |
|---|---|---|---|---|
| Counter | 计数/输入/关闭重开 | 真宿主、同任务 | 同任务 | 同任务，证明包内宿主来源 |
| Notes | 编辑/保存/失败/恢复 | 真宿主、同任务 | 同任务与数据根 | 同任务与同库跨模式重开 |

这是四个运行形态在两个交付阶段各验证一次；不合并分母。Unit/headless/WSLg/Ubuntu只证明相应底层或开发路径；实窗输入、数据、生命周期、纯包和干净安装分别闭合。任何格失败整体准入不通过，不能用 3/4 或 Windows 绿代替。

### 6.2 关键不变量、区分性用例与关闭条件

所有用例 owner_stage=work，真实输入与进程负控不能用源码字符串守卫替代；新增驱动由相应任务使之可执行。

| case_id | AC / invariant | 输入/设置与真实入口 | 可观察 oracle / 关闭条件 | 责任任务 / 覆盖边界 |
|---|---|---|---|---|
| V-01 | AC-01 来源/环境 | 固定源码锁、实际 VM/会话与 ELF backend；错误/缺工具路径合法对照 | 来源清单完整，错源具名失败不回落别的主检出；已有安装只读证明根盘 | T-01 / 单一声明组合 |
| V-02 | AC-02 编译发布 | Counter、Notes auto build -r rust；失败/损坏候选与有效旧 artifact 对照 | 真实 ELF/架构/依赖/执行成功；发布失败不覆盖旧有效哈希，不接受 PE/旧同名程序 | T-04 / 两真实消费者 |
| V-03 | AC-03 跨进程本地传输 | A/B 不同 PID 经 UDS 分帧；拆包/残帧/EOF；占用、错误 UID、旧 socket 反例 | 两端校验同一消息序列，失败有界；单实例未被抢占，非法 peer 拒绝 | T-02/03 / 不用 loopback 过门 |
| V-04 | AC-03 槽/段所有权 | A 写 B 读并 ACK、复用；非法 slot/长度/容量/乘积、进程死亡与重建 | 真实跨进程字节 hash 一致，先验证后映射；超限具名失败，无陈旧 generation/句柄泄漏 | T-03 / 控制帧8MiB、段64MiB边界 |
| V-05 | AC-04 Counter四格 | 真实 +/+/-/Reset、键盘激活、resize/重开 | 逐次0/1/2/1/0，重开0；rq 由 daemon 呈现，独立窗由自身呈现 | T-05/06/10 / Counter不要求存档 |
| V-06 | AC-04/05 Notes输入保存 | 两模式真实编辑/中文IME组合提交/emoji/换行；保存后 API/SQLite 只读 | 可见字符与合法文档内容匹配、note_id一致、revision推进；真实 rq 输入与后端装载可证 | T-05/07/10 / 不直接预写数据 |
| V-07 | AC-05 保存拒绝/恢复 | 先有已提交v1，UI编辑v2→受控写失败→恢复并重试 | DB仍v1/原revision、错误可见、UI草稿v2保留；恢复后恰当成功，不伪报保存 | T-02/07/10 / 现有 Notes 故障合同 |
| V-08 | AC-05/06 数据跨重开 | 正常关闭及产品原有强杀用例，independent↔rq 同库重开后再保存 | 已提交文本/ID保持，下一次revision推进；新数据根不串旧库 | T-07/10 / 不扩大未提交草稿承诺 |
| V-09 | AC-06 共享宿主隔离 | Counter+Notes 同时 rq；同时孵化/关闭其一/关闭末窗/待定采纳 | 只有一个 daemon，关一个不影响另一个；末窗且无pending后退出，端点/段回收 | T-03/08 / 用真实pending发布非手工塞队列 |
| V-10 | AC-06 故障 owner | 单 app 取消、宿主中止、后端不可用；健康对照/旁观进程 | rq HostLost 有界收口不静默回落，旁观者存活；旧数据有效、重启可恢复 | T-08/10 / 仅本测试进程树 |
| V-11 | AC-07 Nix源构建/闭包 | 固定源 sandbox nix build 三包；移除隐式开发路径/旧ELF对照 | 源重建成功，closure/资源齐，store中无用户可写数据；失败保旧包/receipt | T-09 / 不以拷贝任意ELF代替构建 |
| V-12 | AC-08 干净安装 | 干净NixOS用户安装三包，清除源码/开发工具PATH依赖，四格及移除/重装 | 全任务可用，无运行时构建/外网获取；菜单/CLI均可启动，Notes数据保留 | T-10 / 约定COSMIC/Wayland，不推全发行版 |
| V-13 | AC-09 Windows/旧门 | 改动前后同源Windows IPC/SHM/模式选择与Counter；Notes既有门按受影响路径 | 旧端/合法输入不变，新Linux不污染Windows；无语言改动不滥跑语言套件 | T-11 / 按真实改动选择完整职责族 |
| V-14 | AC-10 可核验结论 | 对照每格源码/ELF/package/window/session/data/进程终态及Spec delta | 证据无缺项，未执行不算通过，产品根/各仓文档互链 | T-11 / 自检不是最终review |
| V-15 | AC-01/04/08 真目标环境 | 目标根盘/发行id/锁、当前会话协议与实际窗口backend、wgpu adapter/driver、中文IME；仅WSLg/X11/WAYLAND_DISPLAY变量/软件GPU冒目标的反控 | 硬盘NixOS+COSMIC普通用户Wayland、实际渲染路径及IME有证据；环境未满足为pending，不用模拟窗口/标签放行；安装态另闭V-12 | T-01/02/05/10；环境准备本轮未执行 |
| V-16 | AC-01/02/07/10 跨系统来源 | Linux真实checkout/工具链/锁/ELF与包来源；缺发行根/旧Windows exe/从D盘开发root补件/双边并写反控 | 真实repo/commit/权限位/工具/hash/输出映射唯一可追，源可取回且构建无需Windows路径；发行根缺失不得假设已有flake或Nix app输出 | T-01/04/09/11；不扩成自动同步平台 |
| V-17 | AC-09/10 路线与回归边界 | Windows M1与Linux准入义务表；把OS062 drafting/环境缺失当Windows tag必需等待的错误对照，共用源码回归正常对照 | 默认Windows M1/989不依赖OS062全项，Linux未知不冒已支持；实际共用改动保Windows受影响原门，扩大Linux支持声明先修约 | T-01/11；独立路线不免实际共享回归 |

### 6.3 验证入口（当前/新增分列）

现有入口（work 在对应权威 worktree/Notes clone 执行，**本轮未运行**）：

- CLI：Man 仓 `cargo build -p auto --locked`；UI 工具 `cargo build -p auto-ui-tools --bin auto-ui-tool --locked`；各自编译目录/来源按 T-01 固定，禁止从产品主检出顺手构建。
- app：在真实项目源根运行 `auto build -r rust`，通过发布 receipt 找 ELF；直接运行发现的 ELF `--render-mode independent|rq`，不硬编码 `.exe`、hash member 或开发机路径。
- UI：以UI仓实际package/target/namespace选受影响完整族，不以旧别名为唯一入口；IPC/SHM/模式族可走 `cargo test -p auto-ui-runtime --lib ui::desktop_protocol::<已存在/新增模块族> -- --test-threads=1`，T-03 明确新增Linux cases和完整族名；真实窗口另列，测试 skip 不充 PASS。
- Notes：`python tests/basic/verify_standalone.py --profile vue|vm --case ...` 是既有门，不能拿 vm 通过替代新 Rust profiles；保留其断言，Linux rust-independent/rust-rq 的准确参数由 T-07 增补并写入 Spec。
- 若且仅若语言 crates 有修改：按真实触面完整固定组 `cargo t a2r`、必要 `cargo t a2r-std`/`http`/`vm`；无语言修改不跑语言 cargo t/docs_gen，不编实验 ACE/全AG。

拟新增入口（当前不存在，由标明任务提供，不作为已执行证据）：

- OS `scripts/linux-admission/`：四格编排/来源记录/自有进程收口/结果汇总（T-06～T-11）；必须有自测负控，拿错ELF/绕开rq/未保存/进程未退均能判失败。
- UI Linux 双进程协议/共享映射/claim/IME 与必要 Notes 编辑面的测试（T-03/05）。
- Notes Linux Rust 真实输入保存恢复驱动（T-07），复用本产品数据断言，不创建平行假 Notes。
- distro 新增 `nix build .#autonix-counter .#autonix-notes .#autonix-rqhost --no-link` 与 profile安装命令（T-09/10）；不在现有 main 上假称这些输出已经存在。

### 角色

实施与自检为 work；用户未指定模型/人员。最终 review 在各仓同一冻结实施位置、独立上下文核验 AC/V 与 Spec delta；merge 在 pass 后做定向冻结门与落地。不自动开新聊天或子代理，不以实现者自检冒充最终独立审查。

## 7. 验收标准

| ID | owner_stage | 可观察行为与判据 |
|---|---|---|
| AC-01 | work | 锁定真实Linux支持组合、仓/SDK/CLI/包/数据身份及环境；所有权/WIP清楚；现有硬盘安装先核实，未证明不标通过 ；按r2 E-01～04及V-15/16/17中关联本AC的义务核验，未满足不PASS|
| AC-02 | work | 两应用真实Linux Auto→Rust→ELF可构建并执行，来源receipt正确；错误候选不覆盖有效旧产物，无解释前端替代 |
| AC-03 | work | 真UDS/OS共享映射双进程互通、单实例与身份/容量/ACK/generation/清理反例通过；不保Linux占位充通道 |
| AC-04 | work | Counter/Notes同ELF的independent与rq四格实窗、输入/resize与真实宿主身份均通过，不静默回落 |
| AC-05 | work | Notes中文/emoji/多行真实输入、保存及只读持久层核对、失败保稿与恢复、跨模式重开和后续revision通过 |
| AC-06 | work | 两app共宿主时隔离、关其一/末窗/pending/宿主故障/后端失败有界处理，自有PID/端点/段回收，旁观者不受损 |
| AC-07 | work | 三个Nix输出由固定源码sandbox构建，完整运行闭包和入口可追踪，无绝对开发路径/旧缓存/运行时编译依赖 |
| AC-08 | work | 干净NixOS安装态四格重复通过；包移除重装不删Notes数据，离线本地任务可用；不借开发环境或Live替代 ；按r2 E-01～04及V-15/16/17中关联本AC的义务核验，未满足不PASS|
| AC-09 | work | Windows与旧公开模式/产品范围按实际触面零回归；条件测试与未测分列，未降低原用例oracle ；按r2 E-01～04及V-15/16/17中关联本AC的义务核验，未满足不PASS|
| AC-10 | work | 全证据与真实版本绑定，SD-01～SD-06按实现核定为可审阅规范；各仓链接本计划，未关闭无关M1/054或宣称全应用支持 ；按r2 E-01～04及V-15/16/17中关联本AC的义务核验，未满足不PASS|
| AC-11 | review | 独立核验当前Plan revision、全部受影响仓commit、真实四格/安装态结果、负控与规范增量，给revision-bound结论 |
| AC-12 | merge | review pass后依赖提交按序落地主分支，canonical知识与来源匹配，准入状态回填路线图，恢复/清理记录完整 |

## 8. 执行步骤

只有本表为当前执行任务；未来测试/构建/安装全部未执行，current_step 是已完成任务数。

| 完成 | ID | owner_stage | 依赖 | owner / 文件与操作 | 关闭方式 | AC |
|---|---|---|---|---|---|---|
| [x] | T-01 | work | 无 | OS主导：消费后续环境准备E-01～04，只读先核NixOS根盘/COSMIC/实际wgpu与IME，定位发行源/锁，冻结Linux真实仓/工具/数据与Windows摘要scope映射及单写者；缺目标只列pending，不建空发行仓/擦盘；在执行授权与环境就绪后登记唯一Linux实施树 | 来源与环境清单、现有根盘只读证明或具名环境阻塞；不开始擦盘 ；V-15/16/17，未满足环境/来源不勾完| AC-01 |
| [x] | T-02 | work | T-01环境/来源正式就绪；原型与生产权限按后续授权 | UI主导，Notes/Man/distro配合：有界比较UDS+mmap与memfd两案，真实双进程探针；核Notes完整Rust-rq编辑/初始化、Linux IME、依赖与故障入口，新增设计决策文档 ；消费UI063/073正式合同，核帧/段/媒体类别边界及Notes实际覆盖，不复制Windows旧修复| V-03/04最小控制及完整可行性结论；一个选择冻结，超范围则needs_replan，不删失败格 ；V-15/16| AC-01、AC-03、AC-04 |
| [x] | T-03 | work | T-02 | UI：desktop_protocol/{transport,shm,endpoint,client_entry,rqhost}.rs及新增Linux模块/测试；真实通道、映射、claim、peer/容量/回收 | V-03/04/09协议部分，Windows同族合法对照；资源负控失败非零 | AC-03、AC-06、AC-09 |
| [x] | T-04 | work | T-02 | UI tools/Man：rust_ui.rs、cmd_build/run/tool_ui_ops等实际发现/发布/子进程接缝；修复两应用Linux构建；Lang仅对已归属缺陷必要修复 | V-02，Counter与Notes真实ELF/后端/资产、失败保旧产物与来源记录 | AC-02、AC-07、AC-09 |
| [x] | T-05 | work | T-03、T-04 | UI：rqhost/输入/窗口/renderer及必要通用Notes编辑面；正确Wayland焦点、键盘/IME/resize及rq初始化，不重做产品 | 两模式真实输入，覆盖诊断不降级；V-05/06输入边界对照 | AC-04、AC-05 |
| [x] | T-06 | work | T-05 | OS/UI Counter：新增Linux准入驱动，真实例的两模式计数、身份、关闭重开 | V-05逐值与进程证据；故意选错模式/旧ELF时驱动失败 | AC-04、AC-06 |
| [ ] | T-07 | work | T-05 | Notes独立clone：tests/basic/verify_standalone.py或同源新增Linux Rust驱动；数据根/端口/POSIX进程/后端路径；真实保存/失败/重开，无业务重写 | V-06/07/08两模式与同库跨模式；产品既有相关门保持，不能复用VM-only结论 | AC-05、AC-06、AC-09 |
| [ ] | T-08 | work | T-06、T-07 | OS/UI/Notes：两app同宿主、并发孵化、关其一/末窗/pending、host与backend故障恢复 | V-09/10与自有PID/端点/段终态，旁观实例对照存活 | AC-06 |
| [ ] | T-09 | work | T-04；交付依赖T-08 ；E-03真实发行源/锁已绑定| distro：基于已确认M1构建源新增packages/与flake输出、固定源码vendor/lock和launchers/desktop assets；原ISO输出不变 ；不得假定旧plan-001-dev或失效Windows目录为当前发行源| V-11，真实sandbox源构建三包及闭包检查，错误候选不替旧有效产物 ；V-16| AC-07 |
| [ ] | T-10 | work | T-08、T-09 ；目标NixOS/COSMIC真实硬盘会话已核| distro/OS/Notes：干净NixOS测试用户仅装包，重复四格、数据恢复、菜单/CLI、卸载重装及无开发源运行 | V-12加V-05～V-10安装态必需行为；无源码/Cargo/npm/外网运行依赖 ；V-15| AC-08 |
| [ ] | T-11 | work | T-10 | 全owner：定向Windows/旧门与必要Lang固定组；规范增量草稿、版本证据、各仓README反链与准入摘要 ；明确Linux发行支线与Windows M1互不整项等待，实际共享修改需Windows回归| V-13/14；work AC-01～AC-10完整，提交冻结后交review ；V-16/17| AC-09、AC-10 |
| [ ] | T-12 | review | T-11 | 独立上下文在相同冻结实施位置复核所有源/包/实窗/负控/Spec；缺口返回原树修复 | AC/V逐项判定、reviewed commits/dependency pins绑定；不得只读勾选 | AC-11 |
| [ ] | T-13 | merge | T-12 pass | 按实际依赖拓扑落地（必要Lang/Web→UI→Man/Notes→distro/OS）；按app工作流只更新本计划必要Notes已交付pin；回填准入范围；归档与guard后清理本计划临时材料 | frozen定向门、来源/恢复摘要、canonical核对；原M1资产和他人WIP不动 | AC-12 |

T-09 可以在T-04后准备打包，但源码开发态四格及生命周期未过时不能声称交付安装态就绪。
若本计划产生 Notes 文档/测试/代码交付，T-13 遵守 app 工作流：Notes main 验证提交并 push 后，仅在干净无人写入的 apps/auto-notes fetch、detached 到审定提交，验证/提交父仓 gitlink；与 054 等在途候选有交叉时先核源码包含关系与组合身份，不能倒退别案已交付功能。父仓落地前执行 scripts/check-app-submodules.ps1 或同名 .sh；不批量更新其他 app。
T-11完成后为execution_done；T-12/13保持真正待办，不在work阶段伪造完成。

## 9. 复审记录

### 2026-11-05 / new 契约预检

- stage: new；plan_id: PLAN-062；plan_revision: 1；outcome: pass；next: work/T-01（待进入执行阶段）。
- 范围已由用户明确为建立此计划；运行/修复的实施契约已列出，本轮未执行任何实现、编译、平台测试或包安装。
- 承接AutoOS已批准四阶段路线及归档PLAN-052，未复用其已完成状态冒充平台能力。
- 现有源码/Spec观察支持列出的缺口；设计不确定性由T-02有界探针和停止条件承接；M1已安装状态由T-01只读核实承接。
- 每项AC均有owner/task/case，SD-01～SD-06由T-11准备并由T-12核验；当前测试入口与拟新增入口明确区分。
- 未指定模型或自动继续预算；不新增其他主计划/代理/聊天，不改写旧证据和已发布标签。

### 2026-11-10 r2修订交接（仅规划）

- stage:new；plan_id:auto-os/PLAN-062；plan_revision:2；outcome:blocked（正式目标环境/发行来源尚未核实，后续环境尝试与实施均未启动）；status保持drafting、current_step=0、total_steps=13。next：先按另行授权尝试NixOS+COSMIC环境，核E-01～04；条件就绪再执行T-01/02，不运行当前缺失的环境门。
- 用户授权r2文档修订及Linux发行支线归属澄清；保G1～G5、13任务、12 AC和SD-01～06，新增V-15～17并增强T-01/02/09/10/11、AC-01/08/09/10。WSL可选开发与VMware目标验收分工、独立Linux权威树/输出映射、现RQ正式来源、发行源未知及Windows M1非前置均入合同。
- 原r1合同整文件SHA256（UTF-8/LF读取）：5d09aa301b185622b1eb504ec659d86fe87363604322b5d1f669bee1932a0997；原文件已跟踪，完整旧合同可由Git历史恢复；以下只保存旧基面/缺口调查供定位，不作为r2当前事实/执行指令。旧r1调查“已读发行源”并不证明本轮发行工程可用。
- 未建树/scope、运行Cargo/GUI/WSL/VM、安装/格式化、改产品gitlink/Specs、提交或联系其他会话。无独立设计/final review PASS。

<details>
<summary>r1调查基面与源码哈希（历史；当前以r2 §4为准）</summary>

### 4.2 观察基线（不是执行冻结锁）

| 仓/来源 | 本轮观察身份 | 使用边界 |
|---|---|---|
| auto-os | 35026a17aa6397df6a93792258f93aa61ab8d5eb | 产品计划与支持矩阵 |
| auto-ui | bd3536e7961dc2701e57576d653e880e46a4e12e | 现有 transport/shm/IME/生成器与 Counter |
| auto-man | 03bb65ef7fb6181caa6a08d9752ac7d57c75516c | CLI 编排 |
| auto-lang | 7327e7cc987e876c06cad56b475a60d31d5d854e | 仓在其他工作中推进，T-01 需冻结兼容提交 |
| auto-notes | 38c7c8703a2f9fd4558684d5b80ee2765fedc040 | 当前产品来源；不混入未提交测试片段 |
| auto-os-distro main | 5100ce1ac323f51d40ea26819376f17a04c40f3a | 已批准 Autonix 路线图；PLAN-052 已归档 |
| distro M1 源码 | 79e1435598b0367481919e1a7486d83e599ee358 | m1-nix-cosmic-preview / 现存构建 worktree；安装状态单独核 |

执行时读取并固定组合，不要求其他在途计划停止推进。自动更新到“最新”、SDK/CLI/生成器不匹配或依赖尚未落地主干，均不能默默沿用旧验收。

### 4.3 已读规范与代码证据

- AutoOS：docs/specs/shell/desktop-bootstrap.md、desktop-app-launch.md；发行仓 ROADMAP.md 与 docs/verification/M1-CHECKLIST.md。旧桌面 spec 中 auto-lang/ui 路径是历史归属，现源 owner 在 auto-ui；本计划不用旧路径修改代码。
- AutoUI：docs/specs/runtime/native-vm-app-validation.md、host-theme-transport.md、ui/structure-test-map.md；native-vm 规范的 `-r vm` 范围不自动改称 Rust 发布形态。
- 语言：docs/specs/auto-lang/trans/rust-semantic-admission.md、repository-boundaries/standalone-language-build.md；旧 A2R 仍是生产入口，不要求改走 ACE。
- CLI：auto-man/docs/specs/cli/structure-closure.md；crates/auto/src/{cmd_build,cmd_run,cmd_ui,tool_ui_ops}.rs。
- Notes：docs/specs/notes/{standalone-runtime,durable-inbox}.md、NOTES-004 归档与 tests/basic/verify_standalone.py。旧原生证据是 VM 前端 + Rust backend，不推导完整 Rust 或 Linux。
- 历史 auto-ui/PLAN-052 证明六 app Windows PE/exe 构建和 Notes 8s 冒烟；不评六 app 完整业务，本计划重新做指定 Linux 任务。AutoOS PLAN-054 是 Windows/Vue/iced 组合，明确排除 Linux；可消费其已交付工具修复，不等待其无关全量结案。

| 关键源文件（相对 auto-ui，另注者除外） | 本轮 SHA-256 |
|---|---|
| crates/auto-ui-runtime/src/ui/desktop_protocol/transport.rs | 3b3b1dd3faf06e9d8f398d8d298ef7205cea0edde2f0252ca09f86cdba2a65db |
| crates/auto-ui-runtime/src/ui/desktop_protocol/shm.rs | 294771ef9533c1739311f8ea6aa2e5ecb53ab93cfc5b6089003b458dafbbda9c |
| crates/auto-ui-runtime/src/ui/desktop_protocol/win_ime.rs | bb3019fcb7bd0cd64fcbdc9b87bf9dcd497dd6a6c90d3d83bd259f55b27c1e81 |
| crates/auto-ui-tools/src/rust_ui.rs | f464ff5179b41a6b60dec4092280120e7727d89c8ce2d79d9dad26362a3a6cf7 |
| examples/ui/002-counter/src/front/app.at | 04937c35325faa74ac790dee8ca97eef5cb34715badaeecc04eb1a3fe26d0d69 |
| auto-notes/pac.at | a59ab766400ec36a6172ef2cdfb9e572ed4d0ee401e5893a6f0c9ea7badcd3df |
| auto-notes/tests/basic/verify_standalone.py | 7bf3b68d7cd8d8c7d45dcf8834a4b73cf2c3f17f50132aa25a23104ec6fe6bdb |

### 4.4 确认缺口与待探问题

| ID | 证据/分类 | owner / 闭合任务 |
|---|---|---|
| GAP-01 | transport.rs:399 起 non-Windows pipe_stub 的 listen/connect/try_claim 均返回错误；确定缺实现 | UI / T-02、T-03 |
| GAP-02 | shm.rs:134 起 non-Windows inproc_map 只能同进程 create/open；真实双进程、容量/所有权/回收尚缺 | UI / T-02、T-03 |
| GAP-03 | win_ime 非 Windows 为 no-op；不能拿协议中存在 ImeReq 当中文输入已通 | UI / T-02、T-05 |
| GAP-04 | rust_ui 已有模式选择和 ensure_rqhost_ready；孵化/async-init 注释保留 default 态/覆盖降级边界。Notes 后端装载、编辑面、路由在真实 rq 模式尚未验 | UI 主、CLI 辅 / T-02、T-04、T-05、T-07 |
| GAP-05 | .exe/工具发现/工作目录、动态库与打包发布在 Linux 尚未完整验；verify_publishable_image 非 Windows 仅初字节 0x7f，不足以替代真实 ELF/架构/执行证明 | UI 工具、Man / T-04、T-09 |
| GAP-06 | Notes 原门默认 Windows 路径、CREATE_NEW_PROCESS_GROUP/taskkill，API/数据端口与故障恢复需 Linux 适配；不是已证明语言后端失效 | Notes / T-02、T-07 |
| GAP-07 | 当前 Nix flake 无 Counter/Notes/RQHost 包输出、runtime 闭包和干净环境安装证据 | distro / T-09、T-10 |
| GAP-08 | 真实 Wayland 窗口/焦点/DPI/中文、宿主死亡、多应用隔离以及 Windows 非回归未在新组合联验 | UI、OS、Notes / T-05～T-08、T-11 |


</details>

- r2规划静态自检：11章节、13任务（11 work/1 review/1 merge）、12 AC、17 V、6 SD，任务全未勾选、drafting0/13；两项既有正式依赖可解析，当前文档表格/围栏与本轮路线链接有效。语义合同SHA256=`905922622f6976e37f22faf85a37aff7e7ba13fc82386a4f606a8f5fc6799b47`（UTF-8/LF，排除§9）。这些仅证明合同结构/引用，不是环境、运行、独立设计复审或Linux准入PASS。

## 10. 待澄清事项

| 项目 | owner/下一动作 | 准入门影响 |
|---|---|---|
| NixOS+COSMIC已有安装/可用图形/真实IME | 2026-12-08 客体只读已核：安装、Wayland 会话、AutoInput 到位；剩 wgpu 实际 adapter 探针 | 不再阻断 T-01；adapter 结果影响 T-09 驱动包裹 |
| 客体 sudo 与 Linux 构建环境 | 客体 `sudo` 需密码、无 Rust 工具链；需用户裁定：需 sudo 的命令由用户执行，构建沿 PLAN-021/022 的 WSL Nix | 阻断 T-09/T-10 安装态；T-02/T-04 可先在 WSL 做 |
| 运行系统配置的来源归属 | `/etc/nixos` 非 git 仓且含本地 AutoInput 接入；T-09 前须先合入 auto-os-distro 分支并裁定构建基线 | 阻断 T-09/T-10，不阻断 T-02～T-08 |
| 发行源码实际位置/M1正式构建提交与锁 | T-01定位E-03；D:/autostack/auto-os-distro缺失不等全机丢失，旧79e1435只线索 | 不虚构新仓/flake；未定位不能交T-09/10 |
| Linux侧执行/Notes独立clone/来源与输出映射 | T-01冻结E-04与唯一写者，环境内真实路径按实际选定 | 禁两边并写或旧Windows产物充Linux，不按旧D盘路径盲建树 |
| LinuxIPC方案/新资源段几何/Notes完整Rust-rq覆盖 | T-02最多两案真实探针，缺口回owner；共享64MiB段与媒体规则相容性先核 | 无可行结论先有限needs_replan，不删Notes格/降画质 |
| 路线边界 | Linux发行版应用准入独立推进；共享接口修改做Windows回归 | OS062不阻塞拆分重构Windows M1/989；Windows必需holds也不由Linux计划自动消除 |

本轮无需再询问即可完成r2修订；所有环境/运行验证仍未执行。

### 2026-12-07 work 进入执行（T-01 只读盘点 + T-02 WSL 开发线索）

- stage: work；plan_id: auto-os/PLAN-062；plan_revision: 2；outcome: **blocked**（E-02/E-04 未闭合）；status `executing`，current_step=0/13，T-01～T-13 全部未勾选。
- 权威实施树：`D:/autostack/.wt/os-062/auto-os`，分支 `codex/plan-062-dev`，基线 `e201e5a`（main 主检出 30 条他人 WIP 未动；r2 修订 `627a7e32…` 自主检出原样带入，主检出文件未改）。暂存 scope：`D:/autostack/plan-artifacts/plan-062/auto-os/`（owner=auto-os/PLAN-062）。未建 ui/man/lang/distro 实施树，未提交或改任何 gitlink。
- **E-03 发行源（已定位）**：`E:/AutoOS/src/auto-os-distro`（r2 只查了 D:/autostack 故误判“不存在”），main `48e7b77`、工作树干净、remote `auto-stack/auto-os-distro`；flake 仅锁 nixpkgs `26.05.12297`，输出 `cosmic-iso`/`installer-extensions`/`target-payload`，无 autonix-* 包；`plan-001-dev`=`79e1435` 不是 main 祖先（main 领先 29、分支领先 8）。装机 ISO 由 `79e1435` 构建，与当前 main 不同源，T-09 须先裁定构建基线。flake.nix `5bd3c2f8…`、flake.lock `aef717f9…`。
- **E-01 目标系统（部分）**：VM `E:/AutoOS/vms/PLAN-001/AutoOS-COSMIC.vmx` 正在运行（EFI/4 vCPU/8 GiB/3D/32G 单盘，无快照）；vmx 已无 ISO 项，提示硬盘启动，未进客体确认根盘/代际。客体 `192.168.29.131`，Tools 运行，TCP/22 开放。
- **E-04 连接（pending）**：known_hosts 已有该主机指纹，但本机 `~/.ssh/id_rsa` 对 zhaopuming/zhaop/autoos/aunix 均被拒（仅 publickey,password,keyboard-interactive）；连续尝试已触发 sshd 连接中止，已停止。需用户提供客体账户与登录方式（或授权为该机安装公钥）。
- **E-02/输入法（pending）**：发行 `profiles/modules/installer` 无 fcitx/ibus 配置，中文 IME 很可能未具备；实际 Wayland 会话、wgpu adapter/backend 均须进客体核验。
- **T-02 WSL 双进程最小探针（仅开发证据，不抵正式门）**：`t02/os062-t02-probe`（无 crate 依赖；main.rs `3db4c7c3…`），Ubuntu-22.04/WSL2 kernel 6.18.58、rustc 1.97.1、`cargo build --release --offline` 0.7s。`run-4.log`（`639e76e1…`）两方案各 6 例全部 PASS、单例 ≤0.4s、运行后 `$XDG_RUNTIME_DIR` 无残留：真实不同 PID 经 UDS 分帧（含恰 8 MiB 控制帧）+ 64 MiB 段 hash 一致、槽写入/ACK 后复用、SO_PEERCRED 核对 peer pid/uid、peer SIGKILL 后 0ms 见 EOF 且已提交槽保留、陈旧 socket（ECONNREFUSED 才回收，活动监听者不被摘除）、5 进程并发 claim 恰 1 胜、宣称长度超真实段先验后拒绝、12 项负控（符号链接根、0755 根、缺 XDG 不回落 /tmp、0 slot/越界/乘积溢出、超 8 MiB 帧、半截帧、超长 socket 路径）具名拒绝。**未执行**：错误 UID peer（需第二账户，探针显式 SKIP）。
- 探针调试中得到的设计线索：①会话目录不能只按 PID 命名，须含唯一实例 id；②memfd 需 SCM_RIGHTS，`cmsg_len`=CMSG_LEN、缓冲须 8 字节对齐，且**缓冲读取会吞掉附属消息字节**——行/帧与 FD 须走同一非缓冲读取路径；③失败路径也要回收会话根（宿主失败即关闭流，客户端有界退出）；④两端读写都要超时，否则死锁表现为挂起。初步倾向维持默认候选 UDS + mmap 文件（与现有 `Mapping::create/open(name,size)` 名称语义相合，避免 FD 穿越现有缓冲 codec）；**正式选择仍待目标 NixOS+COSMIC 上 V-03/04 与真实 codec 集成结论**。
- WSL cargo target 位于 scope 内 `t02/os062-t02-probe/target`（可随时删除，T-13 清理）；WSL 未安装任何软件，未启动/更改 VM 配置。
- **T-02 只读整链调查（主检出观察，非冻结；待目标机复核）**：①非 Windows 占位不止 §4.3 两处——`auto-ui-runtime` 19 个文件、`auto-ui-tools` 5 个文件含 `cfg(not(windows))`（含 `iced/renderer/host.rs`、`shell_state.rs` 13 处、`proc_host.rs` 10 处、`pkg.rs` 7 处、`file_dialog`、`native_dock`）；`win_ime.rs` 非 Windows `drain_uplinks` 恒空、`apply_cursor_area` 为空操作。②auto-ui 已有 Linux 宿主 crate：`auto-cosmic/host-smithay`（bin `auto-smithay-host`，winit/nested 开发形态）与 `auto-cosmic/host-libcosmic`；Linux 上 `auto rqhost` 实际落到哪个执行件、T-09 运行闭包含谁，尚未查明。③**槽几何更正**：`rqhost.rs:492` 段名为 `autodesk-shm-<pid>-<surface>`，按宿主表面成段；槽尺寸 = 表面 `w×h×4×4+4`（4× 表面字节余量，`rq_wire.rs:1783` 注释引 host.rs 旧位），1920×1080 表面槽 33.3 MiB、640×400 槽 4.1 MiB。`desktop_protocol`/`auto-ui-tools` 源码中**不存在**“控制帧 8 MiB / 段 64 MiB”常量——它们是本 Plan 自设的首验上限，不是现有合同；按现几何 2560×1440 表面约 59 MiB、4K 约 132 MiB 即超 64 MiB。Counter/Notes 默认窗口远低于此，暂不触发 §5.2 修订；T-02 须在目标机量出两应用真实表面/槽占用，并把“64 MiB 是上限而非现有段”写进 SD-01。④**Linux RQHost 执行件**：`ensure_rqhost_ready` → `spawn_rqhost_default` 以 current_exe 再执行 `auto rqhost --pipe <wellknown>` → `run_daemon`（iced 窗口宿主，`ICED_BACKEND`），即生产宿主是 **auto CLI 自身**，不是 `auto-smithay-host`/`host-libcosmic`（那两个 crate 是 Linux 备选宿主线，未被 ensure 链引用）。故 T-09 运行闭包必须含 `auto`（或私有稳定宿主启动器）+ iced Wayland 后端依赖；`resolve_auto_cli` 候选名已含无后缀 `auto`。⑤Notes：`tests/basic/verify_standalone.py` 硬编码 `D:/…auto.exe`、`.exe`、`CREATE_NEW_PROCESS_GROUP`、`taskkill /T /F`、Git bash 绝对路径，profiles 仅 `vue|vm`；pac 依赖 `vendor/{stylekit,themes,auto-down}`（已入库）与**兄弟仓 `../auto-todo/src/front/components`**——Linux 检出布局与 Nix 固定源构建（T-04/T-09）都必须带上 auto-todo，属 E-04/V-16 新增来源项。
- **T-02 设计文档草案**：auto-ui 实施树 `D:/autostack/.wt/os-062/auto-ui`（分支 `codex/plan-062-ui-dev`，基线 `90370d1`）新增 `docs/design/autoui/linux-rqhost-local-runtime.md`（r0，标明目标机未核）并在 `docs/design/README.md` 登记；两仓均未提交。T-02 仍不勾选（正式整链待目标机）。
- **T-02 只读调查补充（Notes Rust 生成轨来源闭包）**：`auto-notes/rust-workspace/Cargo.toml`（生成物，已 gitignore；`gen/` 同）以 `../../auto-lang/crates/{a2r-std,auto-lang,auto-lang-core,auto-media-core}`、`../../auto-ui/crates/auto-ui-runtime`、`../../auto-web/crates/auto-web` 相对路径依赖兄弟检出——即 Notes 仓必须与 auto-lang/auto-ui/auto-web 同级；前端包默认特性 `ui-iced`，另含 reqwest/tungstenite/tokio/iced 等 crates.io 依赖。T-04 Linux 检出布局与 T-09 Nix 固定源须包含 **auto-lang、auto-ui、auto-web、auto-notes、auto-todo（pac `workitemsfp`）、auto-man（CLI/生成器）** 六仓固定提交 + 完整 Cargo vendor/lock。前端 .at 共约 4.2k 行（`notes_store.at` 2755 行为主），当前检出只有 `gen/front/vue`、无 Rust 前端生成物——Notes 的完整 Rust 前端尚未在本仓生成过，GAP-04 须在 T-02/T-04 实际生成后才能判定覆盖。
- 下一步：拿到客体登录方式 → 进客体只读核 E-01/02/04 并冻结 Linux 实施路径 → T-01 勾完 → T-02 正式整链（Notes Rust-rq 覆盖、IME、帧/段边界、依赖清单）。T-03 及之后按 §5.0 门控，未开工。

### 2026-12-08 客体只读核验（E-01/02/04 到位，E-03 新增漂移）

- stage: work；status `executing`，current_step=0/13；T-01 仍未勾（差 wgpu 实际 adapter 探针与 Linux 实施树登记）。用户已恢复本计划，并裁定输入法改用 **AutoInput Linux 版**（auto-input [PLAN-021](https://github.com/auto-stack/auto-input/blob/main/docs/plans/archived/021-linux-shared-engine-and-nix-flake.md)、[PLAN-022](https://github.com/auto-stack/auto-input/blob/main/docs/plans/archived/022-linux-fcitx5-addon-and-aunix-trial.md) 均已归档），不再走“发行层配置 fcitx5 拼音”过渡路线；§10 第 1 行相应作废。
- **E-04 连接（已闭合）**：用户为客体 `visus@192.168.29.131` 授权了宿主 `~/.ssh/id_rsa`（`id_rsa_big` 仍被拒）。本轮全部命令为只读；客体 `sudo` 需要密码，未获得，**未执行**任何 `nixos-rebuild switch`、安装或配置修改。客体无 `cargo`/`rustc`/`python3`（仅 git 2.54.0、nix 2.34.9，nix daemon socket 存在），即 T-02/T-04 的 Rust 构建不能在客体内完成，须沿 PLAN-021/022 的 WSL Nix 构建后传入的路径，或另议开发工具来源（§10 新行）。
- **E-01 目标系统（已闭合）**：主机名 `nixos`，NixOS `26.05.19800101.dirty`，内核 6.18.57，`/run/current-system`=`rig5byqh…-nixos-system-nixos-26.05.19800101.dirty`，无 specialisation。4 vCPU / 7.8 GiB；盘 `/dev/sda` 60G（`sda1` 1G vfat `/boot`，`sda2` 59G ext4，`/` 与 `/nix/store` 同盘，已用 16G、余 40G）；显卡 VMware SVGA II，`/dev/dri/card0`+`renderD128`（render 节点 0666）。桌面会话 session 3（seat0，Wayland，`XDG_CURRENT_DESKTOP=COSMIC`，socket `$XDG_RUNTIME_DIR/wayland-1`）：cosmic-comp 1.2.0、cosmic-session 1.2.0、Xwayland 24.1.14 在运行；`$XDG_RUNTIME_DIR`=`/run/user/1000` 属主 visus、0700。字体 Noto Sans CJK SC 等四地变体齐全。客体可访问 GitHub（`auto-stack/auto-os` HEAD `7ab9d080…`）。
- **E-02 输入法（已闭合到“已安装”，应用内输入未验）**：fcitx5 5.1.19 在运行（pid 1368），addon 目录含 `libautoinput.so` 与 wayland/xcb/xim 前端；用户 profile 默认组为 `keyboard-us` + `autoinput`，`XMODIFIERS=@im=fcitx`；系统闭包含 `autoinput-0.3.18`、`autoime-engine`、`nixosModules` 产物。`autoime-engine` 进程按需拉起，核验时未在运行。**未验**：Counter/Notes 这两个 winit/Wayland 窗口内的中文输入（PLAN-022 只验了 COSMIC Terminal/Edit 与 Firefox），归 T-05 实窗与 T-10 安装态。注意 SSH 会话环境里没有 `GTK_IM_MODULE`/`QT_IM_MODULE`，Rust 窗口不走 GTK/Qt immodule，靠 Wayland `text-input-v3`，T-05 须实测 winit 在 cosmic-comp 1.2.0 上的预编辑与提交。
- **图形栈（部分）**：系统配置 `/etc/nixos/autoos/modules/desktop-cosmic.nix` 有 `hardware.graphics.enable = true`；系统闭包含 mesa 26.1.8、graphics-drivers（含 `swrast`/`zink`/`vmwgfx` dri）、vulkan-loader 1.4.341.0、libglvnd 1.7.0；cosmic-comp 1.2.0 链接 `libvulkan`、`libEGL`、`libgbm`。但 `/run/current-system/sw` 下**不存在** `share/vulkan/icd.d`、`lib/dri`、`share/egl/egl_vendor.d`，**wgpu 实际选到的 adapter/backend 尚未实测**——T-02 第一件事就是在图形会话内跑一次真实 wgpu adapter 探针（经 `systemd-run --user` 或等价方式进入 session 3 环境），并记录 T-09 包需要的驱动包裹方式。
- **E-03 发行源（新增漂移，未闭合）**：客体实际生效的配置是 `/etc/nixos`（**不是 git 仓**），由 `~/autoinput-trial/apply.sh` 以 sudo 落地：备份于 `/etc/nixos.bak-pre-autoinput`，把 auto-input 源码复制到 `/etc/nixos/autoinput-src`，并写入 `modules/input-method.nix` 与改过的 `flake.nix`（`path:/etc/nixos/autoinput-src`）。即当前运行系统 **既不等于 distro main `48e7b77`，也不等于 `plan-001-dev` `79e1435`**，AutoInput 接入只存在于客体本地副本。T-09 之前须裁定：该接入先合入 auto-os-distro 某一分支（PLAN-022 的“独立工作树/分支”未见于 `E:/AutoOS/src` 与 `E:/AutoOS/worktrees/plan-001` 两处检出），否则 autonix-* 包没有可固定源码的发行基线。客体另有 `~/plan-artifacts/{plan-1061,plan-1068,plan-153}`，非本计划材料，未动。
- 下一步：图形会话内 wgpu adapter 探针 → 在 WSL（Nix）登记唯一 Linux 构建环境并跑 T-02 正式整链（UDS+mmap/memfd 探针在 Nix 下重跑、Notes Rust 生成与依赖闭包、真实 codec 集成边界）→ T-01 勾完。
- **T-01 wgpu adapter 实测（2026-12-10）**：探针 `t02/os062-wgpu-probe`（与 auto-ui 同版 `wgpu 27.0.1`、`pollster 0.4`；`flake.nix` 用发行同一 nixpkgs tarball `nixos-26.05.12297.cd4ea8d57de1`，`mesa.drivers` 包裹 `VK_DRIVER_FILES`/`LIBGL_DRIVERS_PATH`）。WSL Nix 与客体 `nix build` 均 rc=0（客体 65s）。客体结果：`[vulkan] adapters=1`，`llvmpipe (LLVM 21.1.8, 256 bits)`、`device_type=Cpu`、`Mesa 26.1.8`、`max_tex2d=8192`、`max_buffer=256 MiB`；`request_device` OK；`[gl] adapters=0`（`EGL_PLATFORM` 缺省与 `wayland` 都一样）。结论：**该 VM 无硬件 Vulkan/GL 加速可用，wgpu 走 llvmpipe 软件 Vulkan**；功能可行、性能不代表真机。§5.5/T-09 的三包必须自带 driver 包裹或依赖发行把 `hardware.graphics` 暴露到系统 profile（现 `/run/current-system/sw` 下无 `share/vulkan/icd.d`、`lib/dri`），此条列入 SD-06。
- **T-01 实施树与环境冻结**：构建在 WSL Ubuntu-22.04（`cargo 1.97.1`、`nix 2.35.3` 带 daemon、网络可达 crates.io/cache.nixos.org；宿主 `~/.cargo` 的阿里云镜像不可达，锁文件用临时 `CARGO_HOME` 生成）；客体只做构建/运行与只读核验，宿主复制用 `scp`+`tar`；客体 `sudo` 需密码，`nixos-rebuild switch`/安装类操作一律待用户执行。Linux 实施树：auto-ui `D:/autostack/.wt/os-062/auto-ui`（`codex/plan-062-ui-dev`）为 UI 侧唯一写入树，其余仓实施树在 T-03/T-04 按需新建；单写者＝本会话。数据根与 Windows 摘要 scope 映射按 §5.4/§5.5，无新增。
- **T-02 目标机最小探针（2026-12-10，NixOS 26.05 + COSMIC 客体）**：同一 `t02/os062-t02-probe/src/main.rs`（`3db4c7c3…`）新增 `flake.nix`（发行同 nixpkgs tarball），客体 `nix build` rc=0（39s），产物 `/nix/store/z97c143n…-os062-t02-probe-0.0.0`（bin sha256 `8846211f…`）。`mmap`/`memfd` 各 6 例全 PASS（roundtrip、peer-kill EOF 0/15ms、stale-socket、5 进程 claim 恰 1 胜、12 项负控、长度超真实段先验拒绝），运行后 `$XDG_RUNTIME_DIR` 无残留。**仍 SKIP**：错误 UID peer（需第二账户；创建用户属改 VM 配置，未获授权）。这是开发探针，不是最终合同；T-03 起以真实 `desktop_protocol` codec 为准。
- **UI 实施树基座前移（2026-12-10）**：原基 `90370d1` 的 `auto-ui-compiler` 依赖 `../../../auto-lang/experimental/ace/crates/core` —— 该树为 auto-lang 内**未跟踪**候选目录（29G，含 target），worktree 不可能带出，复制亦不可接受。auto-ui main `a5d32fbe` 已把依赖改为 `../../../auto-lang/crates/core`（ACE 已提入语言仓，539 个跟踪文件）。故 UI 实施树 `D:/autostack/.wt/os-062/auto-ui` 前移至 `a5d32fbe`（detached），设计草案 `docs/design/autoui/linux-rqhost-local-runtime.md` 与索引行随迁；未改主检出、未提交。
- **组内兄弟检出（2026-12-10）**：按 auto-ui 的 `../../../auto-{lang,down,web}` 布局，在组目录新建**真实 git worktree**（非链接）：`.wt/os-062/auto-lang`=`670b608`、`auto-down`=`6cdc263`、`auto-web`=`589326f`，均 detached；三仓主检出 WIP 未动。首次误建于各仓内部 `.wt/os-062/`，已按 wt-guard 扫描（无 reparse point）后 `git worktree remove` 并以绝对路径重建。
- **客体 sudo**：用户已提供本机口令，本会话按需使用；不写入仓、计划或证据文件。后续 T-09/T-10 的 `nixos-rebuild` 与干净机安装态可用它执行。
- **T-02 Notes Rust 生成态（2026-12-10）**：`D:/autostack/auto-notes/rust-workspace/` 已存在（`Cargo.toml` 成员 `auto-notes-30db9907` 与 `-back`，`Cargo.lock` 852 包；锁定 `iced 0.14.0`、`wgpu 27.0.1`、`auto-ui-runtime 0.2.0`，与 auto-ui 一致），相对路径依赖 `../../auto-lang`、`../../auto-ui`、`../../auto-web`。此前 §9 记录的“无 Rust 前端生成物”已被现检出推翻——GAP-04 的“未生成”前提不成立，剩余问题是 Linux 构建/运行与 verify_standalone 的 Windows 硬编码（T-04/T-07）。`gen/` 仍为生成物输出，未纳入版本。
- **auto-ui Linux 编译门槛（2026-12-10）**：UI 实施树前移后 `cargo check -p auto-ui-runtime --features ui-iced` 在 WSL 通过（`rc=0`，4m46s，221 warnings），说明 iced/wgpu Wayland 后端与 `desktop_protocol` 的 `cfg(not(windows))` 占位在 Linux 至少可编译；占位语义是否满足合同由下一项测试与 T-03 判定。UI 树现为 `a5d32fbe` + 设计草案与索引行（未提交）。
- **auto-ui 测试面（2026-12-10）**：`cargo test -p auto-ui-runtime --features ui-iced` 在 Linux **不能**编译集成测试目标——多个 `tests/plan*.rs` 需要 `ace-bridge` 的 `ace_state_bridge`/`ace_vue_script`/`ace_package_sfc`/`ace_node_desktop` 等（默认 feature 关闭，交付闭包刻意不含 experimental/ace）。故 Linux 的 `desktop_protocol` 证据走 `cargo test --lib`（单元测试）与后续 T-03 自建双进程集成测试；T-04 的 Nix 构建也须显式决定 ace-bridge 是否入包（默认不入，与交付闭包一致）。
- **auto-ui Linux 单元测试面（2026-12-10，WSL）**：`cargo test --lib -p auto-ui-runtime --features ui-iced desktop_protocol` → **154 passed / 31 failed**（848 filtered，37.98s）。失败族群：①`rq_wire`/`rqhost`/`client_entry` 等依赖命名管道与共享映射的用例（Linux `pipe_stub` + `inproc_map` 占位所致，属 T-03 实现范围）；②`glyph_fonts` 字体身份与 `rq_probe` 的 code_editor 墨洞断言（字体选择/渲染差，归 T-04/T-05 在目标机复核）；③`pixels_child_frame_increment`。通过项含 codec/上下文/帧结构等纯逻辑用例，说明 Linux 侧 codec 与大部分协议面可编译可测。
- **T-02 结论（可行性冻结，2026-12-10）**：方案 **A：UDS + runtime 目录 mmap 文件** 为 Linux 默认（memfd 备选，仅在 A 无法落地时启用）。控制帧 8 MiB、段 64 MiB 为**本计划新设上限**，不是现有常量；槽几何维持 `w×h×4×4+4`，Counter/Notes 默认窗口远低于 64 MiB，实际表面/槽占用留 T-05 实测。环境前提：目标机 Vulkan 仅 llvmpipe（功能可、性能不作数）、AutoInput 经 fcitx5 `text-input-v3` 提供中文输入、系统 profile 不含驱动目录故运行闭包须自带包裹。Linux rqhost 执行件＝`auto` CLI 自身（auto-man `crates/auto`），iced Wayland 后端依赖随其闭包。Notes 的完整 Rust 工作区已存在（iced 0.14/wgpu 27.0.1/auto-ui-runtime 0.2.0），`verify_standalone.py` 的 Windows 硬编码属 T-07 修复项。**未决转交**：错误 UID peer 反例（需第二账户）、真实窗口槽几何（T-05）、ace-bridge 是否入交付包（T-04 决定）。
- **T-03 Linux 本地传输/共享段实现（2026-12-10，UI 实施树）**：新增 `desktop_protocol/linux_ipc.rs`（runtime 根 `$XDG_RUNTIME_DIR/autoos-rq`、0700、拒绝符号链接/非本 UID/组其他位、名字安全化与短哈希、无 `/tmp` 回落）；`transport.rs` 增加 `#[cfg(unix)] mod uds`（UDS 监听/连接、`SO_PEERCRED` 双侧 uid 校验、陈旧 socket 以 `ECONNREFUSED` 探活后回收、活动监听者不可被摘除、flock `LOCK_EX|LOCK_NB` 单实例 claim、5s 写超时、读线程切帧、`shutdown` 唤醒）；`shm.rs` 以 runtime 目录 mmap 文件替换 `inproc_map`（create 覆盖并 Drop unlink、open 先验真实长度再映射、0600、`unsafe impl Send/Sync` 与 Windows 同注释边界）；`Cargo.toml` 增 Unix 专属 `libc = "0.2"`。Windows/其他平台分支保持不变。
- **T-03 证据（WSL，2026-12-10）**：`cargo test --lib ... linux_ipc_tests` **5/5 通过**——①双进程 UDS `Close`→`Focus` 往返（测试二进制自我再执行，真实不同 PID）；②跨进程段共享（父 create、子 open 写槽、父读回）；③claim 单实例（第二 claim 得 `CLAIM_DENIED_MARKER`，drop 后释放）；④陈旧 socket 回收且活动监听者不被抢占；⑤段长度越界在 mmap 前拒绝。测试置于 lib test profile（`tests/` 集成目标在 Linux 因 dev-deps 特性合并要求 `ace-bridge` 无法编译）。
- **T-03 回归面（2026-12-10，WSL）**：`desktop_protocol` 全套由 **154 过/31 失败 → 183 过/7 失败**。修掉的真缺陷：broker 反复 `listen()` 同一 well-known 名时，UDS 原实现把"已有监听者"一律判冲突，导致 `rq_wire_two_process_v2_v3_pairing` 只接纳 1 个子进程；改为**同进程按名共享监听器**（Weak 注册表，跨进程仍单监听、冲突拒绝），该用例已通过。另将两个 Windows-only oracle 改为 `#[cfg(windows)]`（进程内存采样 `rq_repair_fr2`、`auto.cmd` 探测 `p876_find_auto`）。除 T-03 自建 5 例外的残余 7 失败：①`p073_t01_media_class_capacity_1080p`、`p073_t02_media_class_exempt_continuous_1080p`、`p073_t02_seek_pause_no_backfill`（1080p 媒体/容量时序，llvmpipe 环境）；②`rq_cells_t05_six_cell_matrix`、`rq_probe_t05_capability_rows`（像素差/墨洞，字体与软件渲染）；③`p073_t04_resource_reorder_...`（位图持留负控）；④`native_projector::autocenter_centers_small_content`（取整）。②③④ 归 T-04/T-05 在目标机判定，①记为环境性能边界，不据此降 AC。
- **T-03 判定（2026-12-10）**：Linux 本地通道/共享映射/claim/peer/回收实现完成，专用 5 例稳定通过；broker 同名多实例缺陷已修。套件重跑三次为 183–185 过、5–7 失败，失败集合在 1080p 媒体时序、像素差、位图持留与 `rq_wire_two_process_v2_v3_pairing`（一次通过一次失败，属 20s 截止/CPU 负载下的时序抖动）之间浮动；不据此判 Linux 语义失败，T-04/T-05 在更安静环境复测。T-03 勾选以专项 5 例 + 两进程对拍通过为据，残余用例转 T-04/T-05 台账。
- **T-04 auto CLI（2026-12-10，auto-man 实施树 `D:/autostack/.wt/os-062/auto-man`，基 `${5ea9783}`）**：默认 profile 原在非 Windows 编不过——`ace_candidate`/`cmd_trans` 多处未加平台门就引用 Windows-only 的 `auto-lang-ace-host`。修复：①`main.rs` 的 `ace_candidate` 在非 Windows 改为同形 stub，所有入口返回具名拒绝 `ace.host/unsupported-platform`；②`cmd_trans` 的 A2R/A2C 分支门改为 `all(windows, feature="ace-candidate")` 并补齐反向 cfg；③启动装配的 `auto_lang_ace_host::install()` 加 `cfg(windows)`。结果：`cargo check/build -p auto` rc=0（build 2m29s），产物 `target/debug/auto` 为真实 ELF（`auto 0.1.0+unknown`）。
- **T-04 发现（待判定）**：`auto build -r rust` 走 `auto_man_runtime::rust_engine`，在无 ACE executor 时以 `ace.host/executor-unregistered` 具名失败（旧 legacy 生成器已退役）。即 Linux 的 Rust 生成要么启用 `auto-lang-ace-host`（该 crate 现存在 glibc Linux 上的编译门，正在核实），要么另建 A2R 直连。`auto build -h` 已确认存在 `-r rust` 目标。同组 auto-lang/auto-web worktree 已同步到 main（`1179d4a`/`ad00b68`）。
- **T-04 ACE 在 Linux 启用（2026-12-10）**：核实 `auto-lang-ace-host` 于 glibc Linux 编译通过（rc=0，81s，PLAN-1007 的 Linux 门已具备）。据此把 auto-man 的依赖/门从 Windows-only 扩到 `any(windows, linux-gnu)`：`Cargo.toml` target 依赖、`main.rs`（`ace_candidate` 模块与 `auto_lang_ace_host::install()`）、`cmd_trans` 三处 feature 门；并去掉 `ace_value_repr` 上遗留的 `#[cfg(windows)]`。`auto` 重新构建 rc=0。非 ACE 平台（含 musl）仍走 stub 与具名拒绝。
- **T-04 Counter 生成（2026-12-10）**：`auto build -r rust` 在 Counter（`examples/ui/002-counter`）上**成功生成** `rust-workspace/`（含 `002-counter-aec62825` crate 与根 `Cargo.toml`；`auto-ui-tool` 以 `--no-default-features` 构建，默认 `ace-vue` 在 Linux 因 `ace_node_desktop` 引用 Windows-only guest 而不可编）。随后 cargo 构建失败仅因 WSL 的 `~/.cargo/config.toml` 把 crates.io 替换到不可达的阿里云镜像；改用干净 `CARGO_HOME` 直连 crates.io 重跑（证据见下一条）。
- **T-04 WSL 网络根因（2026-12-10）**：cargo 报 `Could not connect … via localhost` 不是仓库配置问题——宿主会话的 `*_PROXY` 变量经 `wsl.exe` 传入；`unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY` + `NO_PROXY=*` 后 crates.io 正常，`cargo generate-lockfile` 锁定 835 包。构建/工具调用须在去代理环境执行；`~/.cargo/config.toml` 的阿里云镜像仍不可达，故用干净 `CARGO_HOME`（或绕开 auto 内部 cargo）。
- **T-04 Counter 构建缺口（2026-12-10）**：生成的 `rust-workspace/Cargo.toml` 缺 `[patch.crates-io]`，registry `iced_widget 0.14.2` 上没有 `Rich::on_selection`/`TextInput::on_arrow_navigation`/`TextEditor::with_value`（均在 auto-ui `crates/patches/*` 中）。手工补 `iced_widget`/`iced_wgpu` path patch 后重编；T-04 的生成器修复项：Linux 交付物须同源发射该 patch 段（否则任何生成应用都编不过）。
- **T-04 Counter ELF（2026-12-10，WSL 开发态）**：`cargo build --bin counter-aec62825` rc=0（3m54s），产物位于共享 target `auto-lang/target/generated-consumers/36809b0d/debug/counter-aec62825`（177MB，ELF x86-64，动态链 Ubuntu glibc/libssl3，`BuildID 6806e1da…`）。**限制**：Ubuntu glibc 产物不能直接在 NixOS 客体运行；目标机运行需 Nix 闭包构建。
- **T-04/T-05 Nix 构建（2026-12-10）**：为得到 NixOS 兼容闭包，在 `plan-artifacts/plan-062/auto-os/t05-nix/` 建 flake：`src` 为裁剪后的组内树（auto-lang/crates + auto-ui/（crates/.cargo/examples 002-counter）+ auto-web/crates，约 136MB，去掉 target），`cargoLock.lockFile` 用 Counter workspace 的 `Cargo.lock`（`cargoBuildType="debug"`）。纯 eval 会拒绝绝对路径，需 `--impure`（仅开发证据；T-09 的纯固定源构建另做）。
- **T-04 Counter NixOS 兼容构建（2026-12-10）**：裁剪源树（auto-lang/crates+stdlib+两个 Cargo.lock、auto-ui/crates+.cargo+examples 002-counter、auto-web/crates）在 WSL `nix build --impure` rc=0（905s，debug profile），产物 `result/bin/counter-aec62825`（26MB 级 debug ELF，Nix 闭包）。`nix copy --to ssh://` 被客体拒绝（未签名路径，`visus` 不在 trusted-users）；改为把 156MB 源树（28MB tar.gz）传客体，用客体 Nix 本地构建，产物天然可信。
- **T-04 收尾证据（2026-12-10）**：客体本地 `nix build` Counter 包 rc=0；首跑 `NoWaylandLib`（winit dlopen），补 `wayland`/`libxkbcommon`/`vulkan-loader`/`mesa` 运行时包裹后重编 rc=0（`/nix/store/pkmby4bz…-os062-counter-0.1.0`）。在客体真实会话（`XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-1`）启动：**保持运行至 10s 超时（124）**，日志 `Running with Iced backend` + `AutoUI MCP: listening on http://127.0.0.1:9247`——Counter 的 independent 形态在 NixOS+COSMIC Wayland 上实窗运行成立。Nix 包运行时包裹要求（wayland/xkb/驱动）与 §5.5/SD-06 一致。
- 待办：Counter 的 rq 格需要客体上的 `auto` CLI（rqhost）——auto-man Linux 构建已通但尚未打包进客体；Notes 的生成/构建与两格未开始；T-05 四格、T-06～T-13 仍未完成。
- **T-04/T-05 auto CLI Nix 包依赖清单（2026-12-10）**：`auto`（默认 profile）除 auto-lang/auto-ui/auto-web 外还依赖 ①`auto-down` 兄弟仓；②`auto-down/autodown/packages/engine/rust`（**未跟踪的生成 crate `autodown-core`**，352KB，Windows 主检出本地存在、git worktree 不带）。客体构建已按此补齐。T-09 的固定源构建必须显式生成或 vendor 该 crate，不能依赖开发机残留。
- **T-05 Counter 两格（2026-12-10，客体）**：`independent` 已实窗保持运行；`rq`（`-q`，PATH 指向客体构建的 `auto`）实跑：`[rqhost] first frame counter`、窗口 480×320、连续 perf 帧，`$XDG_RUNTIME_DIR/autoos-rq` 内出现 `autodesk-rqhost.sock`、`autodesk-rqhost-app-1.sock`、`autodesk-rqhost-lock.lock` 与段 `autodesk-shm-106525-1.seg`(32KB)/`-bm.seg`(4.9MB)——UDS + mmap + flock 在真实应用上生效。**缺陷**：app 被 SIGTERM/超时终止后，socket 与段文件残留（无 rqhost 进程），违反“失败路径也回收会话根”；段按次泄漏 ~5MB。修法：runtime 目录按名内嵌 PID 的段做存活清扫（下次启动回收死 PID 的段），并补 T-08 末窗/异常退出回收证据。
- **清理修复验证（2026-12-10）**：`linux_ipc::sweep_stale_segments`（按段名第一个数字段取 PID，只删本用户、非本进程、且 `kill(pid,0)`=ESRCH 的 `.seg`；每进程启动一次）落地，单测覆盖死/活 PID 与 `-bm` 后缀；客体重编 Counter 后重跑 rq：旧的 `106525`/`123969` 段被回收，目录只剩新进程 `141396` 的段，`[rqhost] first frame counter` 正常。socket/lock 留待 listen 的陈旧回收路径处理（既有语义）。
- **T-04 Notes 生成阻断（2026-12-10）**。Notes `99840140` 配 auto-lang `1179d4aac2` 执行 `auto build -r rust`，在 UI 模块校验阶段报告 20 条旧 `.await` 诊断。`src/front/notes_store.at` 的 `.await` 文本命中共 139 处，`src/back` 另有两处描述目标 Rust 的注释。旧拼写由 auto-lang PLAN-1299 退役，当前锁定的 PLAN-1319 后基线已包含该变更。主检出现有 `rust-workspace` 属旧生成物，V-02 需要当前锁定源的全新产物。
- **推进方向**。选方案 2，由 Notes owner 在 `D:/autostack/auto-notes` 独立 clone 按本仓 app 流程承接。在实际参与编译的 Auto 源中逐一确认 Future 等待点并迁为 `.wait`，保留调用、控制流、求值次序及错误处理。生成 Rust 的 `.await`、注释、历史资料和 vendor 不纳入本次替换。若合法迁移仍触发类型、调度或发射错误，以最小复现交实际语言或生成器 owner。Windows 用同一 Notes commit 和受测依赖组合清洁生成，按现有产品入口跑受影响的 Vue/VM 验证及实际 Rust 路径，复核初始化、编辑、保存、失败保稿及重开。Windows 结果待实测。
- **Linux 生成与验收**。`-r rust` 已经进入 `rust_ui` 并运行源码校验，`iced` 是另一个工具目标。保留当前可到达 Rust 校验的工具组合，等 Notes 迁移提交后重跑干净生成、前后端编译及 V-02/V-16 来源核验。默认 `ace-vue` 的 Linux 编译缺口独立记账。若迁移后首次失败明确表明 OS-062 必需路径依赖缺失的 feature，提取最小复现并将必需的平台适配交 AutoUI 另定范围。详见[债务台账](DEBTS.md#os062-notes-wait--notes-旧等待语法阻断-rust-生成open)。
- **当前证据与进度**。维持 3/13，T-04 保持未完成。保全专项 8 例、Counter 的生成/ELF/客体 Nix 开发包与两格实窗、broker 配对及残段回收的版本化证据。Counter 手工 iced patch、开发态 `--impure` 构建、完整输入和生命周期验证各自按原任务收尾。Notes 仍需在真实 COSMIC/Wayland 完成同一 ELF 的 independent/rq 两格与持久化验收，干净 Nix 安装态依原合同重验四格。

### 2026-12-10 方案 2 实施与 T-04 复测

- **迁移候选**。Notes 独立 clone `D:/autostack/auto-notes` 的 `main` 提交 `64794723184f9da19f16e25e0cbe620e44e5e11a`，基线 `99840140def5c44e7b3aeb2d05e05d1c1a7e517d`。逐处核对 139 个等待点均为前端导入的 22 个 API 调用，唯一差异为后缀拼写。原样反转 139 处后与迁移前文件逐字节一致，`git show --check` 通过。候选在本地，组合 gitlink 等复审/交付后更新。
- **来源**。Windows 和 WSL 分别从跟踪源导出到证据域 `notes-wait/{windows,linux}/auto-notes`，无旧 `gen/` 或 `rust-workspace/`，两份 `notes_store.at` SHA-256 均为 `a29022fc106d1ed5570ff66b35d7a16c6b99251b8e01ae7203de792bc54a2527`。共同消费 SDK `1179d4aac2`、AutoTodo 组件 `6539eb15`、Notes vendor AutoDown `c39ac7f9`。CLI 与 UI 工具的二进制哈希分别在 `windows-inputs.txt`、`linux-inputs.sha256`，各平台使用其对应工具。WSL 复测仅承担开发生成检查。
- **当前阻断**。两端 `auto build -r rust` 都越过旧等待语法诊断并新生成前端工程，随后在真实 Rust 后端生成中由 `asset_upload` 的严格标准库装配触发 `STDASSEMBLY.SIGNATURE_DRIFT`。`stdlib/auto/json.at` 和 `json.rs.at` 的 `JsonValue.as_bool` 约定为 `int`，A2R 宿主实现返回 `bool`。[语言标准库装配规范](../../../auto-lang/docs/specs/stdlib/design/backend-assembly.md#已证漂移面如实上报不擅改公开-abi)已登记该漂移及严格拒绝行为。最小复现在无 Notes 依赖的两端均失败，先由 auto-lang 标准库装配 owner 给出兼容修复，再重做双端干净构建。见 [OS-062 债务台账](DEBTS.md)。

| 实际检查 | 结果 | 墙钟 | 证据文件 |
|---|---|---:|---|
| Linux `auto build -r rust` | 前端新生成，后端装配失败，rc=1 | 64.625 s | `linux-rust-1.log` |
| Windows `auto build -r rust` | 前端新生成，同一后端装配失败，rc=1 | 14.314 s | `windows-rust-2.log` |
| Windows `auto build -r vue --gen-only` 前后对照 | 旧源触发 `.await`，迁移源进入增量生成后因 `App.vue has no complete factory` 失败 | 0.638 s / 66.389 s | `windows-vue-gen-{base,1}.log` |
| Windows `tests/ace_acceptance.py` 前后对照 | 每侧 3 例，1 过、2 失败。两侧均在 `FpEditDraft(v)` AGE payload 类型检查失败 | 2.339 s / 6.727 s | `windows-ace-{base,1}.log` |
| Windows `auto run -r vm` 和公开候选 `auto run -r av` | 现有 CLI 的 VM 路径已退役，AV 入口拒绝 Notes 清单的 `api: "rust"` | 0.117 s / 0.288 s | `windows-vm-1.log`、`windows-av-1.log` |
| Windows/Linux `probe/json` 同入口最小复现 | `probe` 端点调用 `json.as_bool(json.parse(...))` 时两侧均复现同一装配错误 | 3.295 s / 86.731 s | `windows-min-repro-json.log`、`min-repro-json.log` |
| Windows/Linux `probe/control` 常量布尔返回对照 | Windows 成功生成 Rust 后端并进入 Cargo 编译，达到限时后回收测试进程树。Linux 在前端生成等待时达到限时 | 110.312 s / 95.010 s | `windows-min-repro-control.log`、`min-repro-control.log` |

以上记录为各命令总墙钟，准备、发现、执行与清理未单独计时。本轮只有一次性复现和对照，未新增产品测试用例。Windows 首轮使用主检出 SDK 时报告 producer 依赖不完整（1.115 s），改为共用固定 SDK 后得到上述可比结果。产品编辑、保存、失败保稿和重开仍待实测。T-04 维持阻断，进度 3/13。因缺少当前源码的完整 Notes ELF，T-05/T-07 Notes 两格与 T-09/T-10 固定源包和干净安装待办。客体可通过已有授权 SSH 连接，仍有 COSMIC Wayland 会话。发行仓 `48e7b770` 的 flake 尚缺合同要求的三种应用包输出。

### 2026-12-10 AutoLang PLAN-1325 消费预检

- AutoLang 独立计划已登记在 `master` 的 `46defd9cb6`，修复候选为 `6615fcfe1334bc47a21502fd51dc8120e02b6612`。同一最小 API 经生产共享生成器在 Windows 与 Linux 严格装配、编译并执行，各 12/12。Auto 公开 `int` 和 Rust producer 的 `bool` 签名均保留，裸 `bool` 发射与非法包装仍被拒绝。 [AutoLang PLAN-1325](../../../auto-lang/docs/plans/1325-json-as-bool-assembly-abi.md)
- 将候选接到 Notes `6479472` 的真实 API/伴生模块预检，Windows/Linux 各 72 个源单元，64 项通过，6 份 `JsonValue.as_bool` 签名证明。两端共同剩余 8 项。`fp_todo_query/create/link/set_done/open_target` 的 `http.post_bearer` 调用发射和 async producer 不符。`assets.at`、`db.at` 的 `str` 被当前 profile 拒绝，`repository.at` 的 `tag` 参数未被当前语法接受。预检使用 OS-062 后端构建消费的同一共享生成函数，范围止于发射和严格装配。日志在 `plan-artifacts/plan-1325/{windows,linux}-notes-backend-preflight.log`，命令总墙钟分别 9.209 s、12.585 s。
- 原 OS-062 固定 SDK `1179d4aac2` 属旧生成路径，PLAN-1320 后候选更换了共享发射器。以旧基线的全源导出做 ABI 投影兼容试验，Linux 真实 Notes 后端预检 72/72，无失败，30 份 `JsonValue.as_bool` 签名证明（`legacy-json-compat/notes-backend.log`，总墙钟 60.744 s）。由此在原组内语言实施树以 `38ad29b55eb64752adb6658944f89c333740cc0e` 固定值接收者适配，保留旧基线的其他部分。
- Linux `auto-ui-tool` 已基于该兼容 SDK 重新构建，`cargo build -p auto-ui-tools --bin auto-ui-tool --no-default-features --locked` rc=0，169.187 s。两端干净 Notes 试验导出在 `legacy-json-compat/{windows,linux}/auto-notes`，30 个布尔消费点改成 `json.as_bool(...) != 0`，保留原先的真假分支。主 Notes 提交 `6479472` 仍为原候选。WSL 读 Windows 组内 gitdir 的格式不同，输入版本由宿主 Git 另存 `os062-legacy-sdk-revision.txt`，不会改变被编译的 Rust 源。
- Notes 独立 clone 后续提交 `565cb09e9a2ba4dc5a28ab2ca79491a31e6067aa` 将验证导出的 30 处谓词原样纳入源码。本地等待验证与发布。Linux 首次全入口 `auto build -r rust` 成功新生成前端及 Rust server，`asset_upload` 仍触发既有 partial DB 模板提示。Cargo 阶段发现生成 workspace 缺少 Iced patch，选择 registry `iced_widget 0.14.2`，该源码缺 UI 依赖的 `Rich::on_selection`。已中止本次自有 Cargo（SIGINT，整次 452.729 s），保留原始生成物和日志 `legacy-json-compat/linux-notes-full.log`。
- T-04 已将已知 Iced patch 缺口修到旧 SDK 的 `9e45b3eebc42d6b10ea619b634e12335054b8850`。生成 workspace 使用同一 UI runtime 源的 `iced_widget`、`iced_wgpu`，按实际解析的目录写入 `[patch.crates-io]`。
- Windows `auto-ui-tool --features ace-vue` 在同一 SDK `9e45b3ee` 上重建成功（244.015 s）。对 Notes `565cb09` 运行正式 ACE 测试 1 过 2 失败（6.541 s），仍报 `FpEditDraft` 无 payload 注解。诊断副本为 18 个已有 handler 补充原入参类型后，ACE 越过该处，随后因 `/api/assets/v1/upload` 的 `Upload` 在 ACE/AV backend 不受支持而失败（1 过 2 失败，12.923 s）。该副本的注解未写入产品源。显式选 `AUTO_UI_ACE_VUE=1` 的 Windows Vue 生成仍停在 `App.vue has no complete factory`（79.299 s）。
- Linux workspace 的原入口探针校对两个 patch 的目录均指向固定 UI 源（25.149 s，含编译）。Notes `565cb09` 配 SDK `9e45b3ee` 在 Windows 和 Linux 从干净源码运行 `auto build -r rust`，前端与后端均生成，装配越过原 `.await`、`as_bool` 阻断。两端 Cargo 均使用带补丁的 Iced 并在 Notes 产物上报 1621 条编译错误。Windows 总墙钟 587.438 s，Linux 811.801 s，两端入口均 rc=1。后端仍有既有 `asset_upload` partial DB 模板提示。完整日志 `legacy-json-compat/{windows-notes-full,linux-notes-full-2}.log`。
- AutoUI 提交 `9c46f0200a94a98d001a010a09e32be794064be9` 补上 Native Rust 开发 workspace 的合并后端所需直依赖 `auto-host-runtime`。在真实生成的 Linux manifest 副本施加同一行并重跑 Cargo，缺失 crate 的诊断消失，剩 184 条错误（21.578 s，rc=101，`legacy-json-compat/linux-notes-dependency-probe.log`）。发布包的闭包仍由 T-09 验证。
- 余下的已定位阻断包括 Native Rust UI 生成器将合法的 `.wait` 表达式发射为 `/* expr */`，以及将使用不同回调的两个 `FpNoteEditor` 实例按组件类型合并。Windows 和 Linux 的原始构建及 Linux 依赖探针均留有相同的等待表达式和回调错误。其余类型错误仍待这两处修复后重放。详见[债务台账](DEBTS.md#os062-notes-native-rust-emit--notes-原生-rust-发射阻断open)。
- Notes 的开发 Nix derivation 以既有锁求值成功（74.969 s，`legacy-json-compat/nix-eval.log`），诊断源已传至客体，软件包尚未构建。发行 flake 仍需提供 T-09 规定的固定源码三包输出。客体 COSMIC Wayland 会话当前属于 `visus`，SSH 身份无非交互管理员权限，干净安装态所需新普通用户及桌面会话待准备。
- OS-062 保持 3/13。T-04 缺可编译 Notes 产物，Windows 产品回归失败，T-05/T-07 的 Notes 两格以及 T-09/T-10 的固定源构建和干净安装验收待办。Notes 本地提交保留，组合仍固定原 gitlink。

### 2026-12-10 AutoUI PLAN-179 消费复测

- AutoUI PLAN-179 在 Windows MSVC 和 Ubuntu WSL 通过同一 Auto 源的最小 Native Rust 编译及运行。HTTP 顺序、成功和失败结果以及新建/编辑实例的消息与状态各平台 2/2，原生生成器组各 75 过、2 个既有重型用例忽略。已回移至固定 AutoUI 实施树 `2bd97d6dd6f4d3699f925246b1e3afd9bd41a006`，保留 AutoLang 固定 SDK `9e45b3ee`。 [AutoUI PLAN-179](../../../auto-ui/docs/plans/179-native-rust-waits-and-child-callbacks.md)
- Notes `565cb09` 与 `workitemsfp` 兄弟依赖 AutoTodo `6539eb15` 从 Git 源分别导出。Linux 固定配置工具重建 340.865 s，真实 Rust 工具入口干净生成 147.830 s。产物包含 139 次已生成的等待，覆盖源中的 22 个名称且都有完成调用绑定；新建和编辑消息路由分别发到对应 App handler。原回调绑定诊断和表达式占位均消失，随后的前端 Cargo 检查单独取证。
- 同一 Notes/AutoTodo 源试用 PLAN-179 主线工具，Linux Rust 入口生成 96.223 s。该组合仍报 `db.at` 的 `str` profile 问题，37 行等待调用缺少合并端点的真实完成绑定。固定组合的结果与主线试用分别绑定各自 SDK。
- Windows 用 PLAN-179 主线候选重跑同源产品门。ACE 1 过 2 败，`NotesStore.FpEditDraft` 的 payload 类型阻断仍可复现（23.328 s）；Vue 生成在 `App.vue has no complete factory` 失败（172.779 s）。日志及双仓导出身份在 `plan-artifacts/plan-062/auto-os/ui-plan-179/`。
- Windows 固定组合工具 60.325 s 构建成功，Rust 干净生成 84.390 s。与 Linux 固定组合的 `main.rs` 逐字一致（SHA256 `e012b40e7451a26585ce2b2ea9216ce0e11069a9c6ddf17dc8e89d922bec9730`）。双端前端 `cargo check --offline` 各报 132 条错误，Windows 116.861 s，Linux 99.992 s。代表性失败包括前端 JSON 和编辑器正文 prop 类型、后端 HTTP 异步上下文及资源类型。 [具名编译阻断](DEBTS.md#os062-notes-native-rust-product--notes-的-rust-产品编译阻断open)
- OS-062 仍为 3/13。待完整编译产物后继续 Notes 两格与固定源 NixOS 安装验收。再次核对 NixOS 客体，真实 COSMIC 会话仍属 `visus`，非交互管理员权限不可用，独立普通用户会话尚待准备。

### 2026-12-10 独立复审交付与编译诊断对账

- AutoUI PLAN-179 的最终独立复审绑定 `e217f320`。Windows/Linux 均通过嵌套编辑器、split HTTP 和 merged 标量三项实际生成结果。AutoUI `master` 已快进到 `2d806438`，归档提交 `f9025e98`；OS-062 固定 UI 终审修复回移为 `976c4efd`。 [归档计划](../../../auto-ui/docs/plans/archived/179-native-rust-waits-and-child-callbacks.md)
- 两端错误多重集合 132/132 完全一致，按发射位置归并。展开对照为 `plan-artifacts/plan-062/auto-os/ui-plan-179/diagnostics-root-groups.tsv`。

| 归属 | 根因诊断数 | 处理计划 |
| --- | --- | --- |
| 原生 UI 前端 | 字符串预览 23、声明记录 18、编辑器文本 14、JSON 11、附件记录 8、Store 参数 4、索引写位置 2 | [AutoUI PLAN-181](../../../auto-ui/docs/plans/181-notes-native-frontend-codegen.md) |
| 合并后端生产 | 限定伴生调用借用 40、同步 HTTP 异步发射 9 | [AutoLang PLAN-1329](../../../auto-lang/docs/plans/1329-notes-merged-backend-assembly.md) |
| 资源类型边界 | 缺少真实 UploadRequest/FileResponse 适配 3 | AutoLang 确认生产者与类型来源，AutoUI 验消费包装 |

- 两个计划的小复现要求真实发射、编译执行、保留原行为与严格装配。完成同源修复后按原验收步骤复跑 Windows、Notes 两格和干净 NixOS。OS-062 当前仍为 3/13。

### 2026-12-10 后续候选取证

- AutoUI PLAN-181 首批候选 `9ecc088c` 的原生生成器测试在 Windows 和 Linux 各 80 过、2 个既有忽略。由新生成的应用编译运行，验证了字符串输入、编辑和新建实例各自的回调、Unicode 预览、JSON 编码及下标写入。真实资源端点继续由 HTTP 契约分类，原生 JSON 客户端只为其支持的端点发包装。
- AutoLang PLAN-1329 首批候选 `2e7d57f858` 的共享生成测试在 Windows 和 Linux 各 7 过，发射物各 2 过。真实同步/异步 Bearer POST 保留响应体与状态码，改坏状态投影的负控仍被装配拒绝。修正普通 Auto 包记录构造器的尾逗号后，原 Notes `db.at` 在两端均完成生成并收集 18 份装配证明。
- Windows 同源 Vue 已通过原 `App.vue` 工厂拆分点并写出 226 字节入口与 `App.ace.js`，主题绑定保留在组件的 `setup`。`auto build -r vue --gen-only` 随后在 `assets.at` 的严格后端装配失败（193.669 s）。ACE 产品测试仍为 1 过、2 败，阻断为 `NotesStore.FpEditDraft` 的 payload 类型（19.043 s）。日志保存在 `plan-artifacts/plan-062/auto-os/notes-followup/`。完整原生 Notes 产物、COSMIC 两格与干净 NixOS 安装验收仍待验证。

### 2026-12-11 同源候选产品重放

- Notes 固定 `565cb09`、AutoTodo 固定 `6539eb15`。AutoLang `a55b6e1668` 在 Windows 和 Linux 使用严格生成器分别处理同一份 Notes 的 8 个后端模块，逐模块发射字节数和装配证明数一致，各收集 345 份证明。两端后端最小发射物运行用例均 3/3，包含真实响应体和状态码、跨模块借用、真实文件描述符和上传拒绝收据。AutoUI `2428470a` 的 record、新建和编辑回调复现在两端均已编译运行。原始日志在 `plan-artifacts/{plan-1329/auto-lang,plan-181/auto-ui}/`。
- 使用上述候选重建工具后，Windows 同源 Vue 生成走到后端混合状态检查，`asset_upload` 被误列为需要模板状态的端点（rc=1，182.331 s）。同一检查终止 Windows 原生构建（rc=1，111.971 s）。原生 UI 工具在 Linux 干净导出中写出前端工程（252.161 s），同时报告合并预处理将合法的 `~UploadReceipt` 改为非法的 `-> ~UploadReceipt`。这份诊断产物无法给出新的整包编译错误计数。
- Windows ACE 产品门在 `FpEditDraft(v)` 复现 1 过、2 败（rc=1，7.390 s）。路由发现先把冷处理器改为空体，随后推断阶段失去 `.draft_body = v` 的类型来源。AutoLang 候选 `d427d6e43c` 将原来的载荷保留条件移入共享处理器剪枝入口。Windows 的最小路由复现通过。真实 ACE 的上传能力仍须产品验证。
- AutoUI 合并端点恢复直接消费经共享严格生成器校验的原始 `api.at`，保留资源返回签名，并扫描只由 API 引用的伴生模块。AutoWeb 候选只修正使用专用上传适配器的端点被混合状态门误判的问题。普通 CRUD 的缺失委托仍触发检查，验收保持 `AUTO_ALLOW_PARTIAL_DB` 未设置。这里的候选取证与最终产品验收分别计入 T-04 和 T-08/T-11。
- 追加候选为 AutoUI `f9a20d6c`、AutoLang `d427d6e43c`、AutoWeb `25128c4`。Windows 原生吸收最小回归确认合法 async 签名和只由该端点引用的伴生模块同时保留，AutoWeb 正负对照确认专用上传处理器无模板状态、普通未覆盖 CRUD 仍触发检查。Windows 和 Linux 的 ACE 路由发现最小复现均通过。
- Windows 正式 ACE 同源复跑已越过 `FpEditDraft`，现在合并进程内后端明确拒绝 `/api/assets/v1/upload` 的 `Upload` 类型（1 过、2 败，18.219 s）。`native_proxy/av_backend.rs` 的 wrapper 只接受 JSON/Void 且通过命名 JSON 参数转发，原生 HTTP 专用上传适配器的修复不会改变此独立契约。保留 Notes 附件、严格装配和零 TCP 拓扑，等待独立的资源能力裁定。日志 `notes-followup/windows-strict-pair-ace.log`。
- Windows `auto build -r vue --gen-only` 在严格配置下生成 82 个文件，含 Rust 服务和 Vue store（180.911 s，rc=0）。Linux `auto build -r rust` 也写出新的原生工程和真实 Rust 服务，随后 Cargo 失败（353.106 s，rc=1）。Linux 绕开 CLI 的正式工具协议干净前端生成耗时 60.695 s，确认真实 `assets` 和 `api_impl::asset_upload` 均吸收，原生 JSON 包装委托实际端点。
- Linux 协议产物 Cargo 首轮暴露新 SDK 未消费旧组合已修的 Iced patch。仅在此诊断 workspace 补入两条同源路径后，Cargo 检查到 Notes 并报告 866 条错误（77.789 s，rc=101）。Windows Vue 生成后的 Rust 后端独立检查报 848 条（与 Linux 的完整原生 workspace 覆盖面不同）。已确认新的 Web 发射器欠缺 JSON 借用/序列化、布尔数值投影、SQLite 持有、字符串操作及少量其他发射；Linux 还发现 19 条原生前端构造借用记录的错误。原来的 132 条为旧固定组合的双端同产物基线，两批结果不能直接作为回归数差。见 `linux-strict-patches-preview-check.log`、`linux-modern-diagnostic-groups.tsv`、`windows-strict-vue-back-check.log`。
- AutoLang 新组合已消费旧 Iced patch 修复 `afd0b9a2b9` 与 PLAN-1325 保持公开 ABI 的 `d09e596c1c`，保留 HTTP 异步上下文。Windows Vue 生产构建还发现较大组件抽出的工厂声明漏了 `appearance`；AutoUI 候选 `051799e2` 补齐真实可空的 writable computed 契约。诊断副本通过 Vue 类型检查；完整动作、重新打开及失败保稿仍待产品运行。
- 发行仓 `E:/AutoOS/src/auto-os-distro` 仍固定在干净 `48e7b770`，再次从 flake 源确认缺 T-09 三包。NixOS 客体 COSMIC 会话仍属既有 `visus`，干净普通用户的真实会话待准备。T-04/T-05/T-07/T-09/T-10 均未满足，OS-062 仍为 3/13。
- 双端 JSON 严格装配组各 4/4，真实 Rust 发射物各 2/2。Windows/Linux 的原生 CLI 产物在同一候选上各 100 条 Rust 诊断，按位置和报错文本逐条一致，见 `notes-followup/strict-json-diagnostics-aligned.tsv`。随后按原始依赖声明给 Linux 工具协议传入固定 AutoTodo，生成物 Cargo 报 13 条（22.647 s），未发现原生前端编译错误。其余归并为隐式返回值、字符串查找和数值转换、同名伴生导入签名。AutoLang `cf671e6033` 对应后端专项在两端各 13/13，待整包验证。Windows 在 `strict-json` 组合上已用未改写的生成前端、固定 AutoDown 原生成产物做 `vue-tsc` 和 Vite 生产打包成功，ACE 行为回归仍由独立合并上传契约阻断。
- CLI 侧取证确认，Notes 的静态声明正常产出三个本地依赖。AutoMan 扫描后的 `build_ui` 请求项目依赖根为空，手工物化依赖目录也不能恢复丢失的请求数据。OS-062 AutoMan 候选 `81f4537` 保存已求值的本地依赖声明并送入请求，保留原有原生目标选择。Windows 和 Linux 同一回归用例通过，组合 CLI 重建、真实 Notes 全入口复验进行中。

- Notes `565cb09` 保持原源，固定 AutoTodo `6539eb15`、AutoUI `388c70e3`、AutoLang `cf671e6033`、AutoWeb `25128c4`、AutoMan `81f4537`。由两端新 CLI 从干净导出运行 `auto build -r rust`，均退出 0，Windows 196.198 s，Linux 664.483 s。Windows 生成 PE `notes-2092b926.exe`，SHA256 `a88eb11e011167ede9febb1065f70922414e201f70f12b925becdf197181ce1c`。Linux 生成 x86-64 ELF `notes-d8ee6df3`，SHA256 `58105ba5df3dff5b7e180a73b44ec4cff96d62af6920cd3180156cce121cd250`。两端仍有生成代码警告。见 `notes-followup/{windows-repaired-cli-rust,linux-strict-inferred-rust}.log`。T-04 的 Notes 正向编译已过，失败发布保持旧产物与目标运行尚待验证。
- Windows 的同源 Vue 生成、类型检查与 Vite 生产打包也已通过，使用固定 AutoDown `c39ac7f9` 的真实构建。AutoWeb `ca116d5` 按实际 DB 签名解决分离后端两处集合借用错误，专项测试及完整后端编译通过。Windows 原生候选再次构建成功（528.876 s），在同一导出中只将一个等待改回旧拼写时发布失败，旧产物哈希保持一致，随后还原源文件。正式 ACE 重放仍为 1 过、2 败，合并后端明确拒绝 `Upload`。用户已授权 [AutoUI PLAN-182](../../../auto-ui/docs/plans/182-ace-av-merged-upload.md) 独立修复，拓扑保持进程内和零 TCP。见 `notes-followup/windows-signature-final-{ace,rejected-publication}.log`。
- Windows Vue 浏览器冒烟为 5 过、8 败。后台返回 6 条有效种子笔记。使用单独诊断包只记录渲染输入，确认 App 收到 6 条笔记及 1 条置顶、5 条普通的筛选结果，NavTree 对同一 Store 的三个计数仍全部为 0。生产包未加入诊断。见 `notes-followup/windows-signature-final-vue-{smoke,store-bundle}.log`。
- 与已验证的 Linux UDS/映射传输配对的 AutoUI 固定提交为 `da26ef63`。开发布局下基于最新 Linux 生成 workspace 的私有 Nix derivation 已进入 sandbox。修正内嵌 Cargo 根后，WSL 的 ext4 底层转为只读并出现 I/O 错误，未产出开发包。宿主 E: 同时承载 WSL 虚拟磁盘和 COSMIC 客体虚拟盘，盘上只余约 8 MiB，暂停新增客体写入。已通过 WSL 系统容器把暂存 Nix 输入归档到 D: 并计算 SHA256。开发包不计入 T-09，发行 flake 的三包输出及干净用户会话仍待完成。
- 经用户授权，闲置历史 ISO `cd7bc1df` 与原清单和校验文件经哈希核对后迁至 `D:/AutoOS/artifacts/PLAN-001/cd7bc1df1516a730aef298bbc135e1beaadf9d5c`。E: 腾出约 3.5 GiB，客体挂载的 `79e14355` 镜像保持原位。已校验的 Notes 暂存包送入既有 NixOS 客体，SHA256 核验通过，开始直接构建开发闭包。WSL 原虚拟盘仍报 I/O 错误，复用已保全输入。

### 同源回归与 Notes 开发态重放

- Windows 使用 AutoUI `07f7ee46` 的正式生成器重放。生成 82 个文件（280.498 s），生成的 Rust 分离后端和 Vue 生产包均构建成功。原 Playwright `smoke.spec.ts` 13/13，重开用例前后各 1/1。同一隔离笔记 ID 9 的 revision 由 2 到 3，中文正文、引号和换行在强杀重开后保真。见 `notes-followup/windows-shared-store-final-behavior.log`。
- AutoUI PLAN-182 候选 `7572a47d` 的 Windows 最小复现在原进程内实际保存 raw 和 17 MiB multipart，验证 201、同名 409、错误内容类型 415 和异步清理。正式 Notes ACE 同源回归已越过 `Upload`，仍为 1 过、2 败，新的具名拒绝为 `FileResponse` 对 `/api/assets/v1/:aid/raw`。固定 Windows 和 Linux 的完整合并资源入口仍需验收。见 `notes-followup/windows-plan182-{upload-multipart,final-ace}.log`。
- NixOS 客体用固定暂存源构建出 Notes 开发闭包，Cargo 实际为 release，构建阶段 22m16s。闭包 `/nix/store/gd04vqp8yl8xzy7xb0pb94lpk1nkarxh-os062-notes-1.0.0`，ELF SHA256 `8595e6dc7ad213ecb590c0e2f7e83aae3b62c082081fef7b754c852fc20a53b3`。输入包含已核验的 Linux 生成工程和 RQHost 传输候选 `da26ef63`。见 `notes-followup/nixos-notes-rq-current-build.log`。
- 同一闭包在客体有效 COSMIC/Wayland 会话的 independent 模式发布实际渲染树。私有数据目录中，经 UI 测试接口新建并编辑中文、emoji 和两行正文，保存后从进程退出后的 SQLite 副本只读确认 `n-1` revision 2 及正文逐字保真。随后从同一数据目录进入 rq，日志确认所管 daemon 接纳 Notes、创建 480×320 窗口并收到首帧，独立的 UDS 和映射段已出现。MCP 注入记为产品动作证据，实体键鼠和 IME、rq 再保存及双向重开仍待验收。
- 既有普通用户的隔离 Nix profile 已成功安装本轮 Notes 和既有 Counter、RQHost 的三个开发闭包。临时 HOME 与 profile PATH 下确认 CLI 能启动。卸除再安装 Notes 后，私有数据库 SHA256 保持一致。发行 flake 的固定源码包输出、干净普通用户 COSMIC 会话、菜单和完整安装重验仍待完成。见 `notes-followup/nixos-notes-isolated-profile-{install,reinstall}.log`。

- 隔离安装 profile 启动 RQ 后，真实 COSMIC 返回 480×320 窗口配置，RQHost 收到 Notes 首帧。前一次死进程遗留的两个共享段均已回收，重放期间数据库 SHA256 不变。COSMIC 窗口管理探针在唯一《备忘录》测试窗上获得短暂键盘焦点，Wayland 日志证实收到 Shift 和 Tab 的按下与释放。尚未确认文字控件进入输入状态，也未采到中文 IME、真实编辑保存或重开后的正文。见 `notes-followup/nixos-notes-profile-rq-wayland.log`、`nixos-notes-rq-targeted-{key,tab}.log`。
- [AutoUI PLAN-183](../../../auto-ui/docs/plans/183-ace-av-merged-file-response.md) 接入已有 AutoWeb 文件服务。Windows 候选 `4b0c91c7` 的文件及上传最小复现 3/3，实际验证原进程内 GET、HEAD、单范围读取、显式 ETag 的 304、文件找不到的 404、不可满足范围的 416、中文下载名、断流后的重读和严格拒绝 POST 文件路由。Linux 和真实 Notes ACE 产品门仍须复跑。见 `notes-followup/windows-plan183-file-and-upload.log`。
- Windows 扩展拒绝回归的标签拒绝用例在 `fd60c5c104` 仍复现字符串重复释放，Store 原权限和异常门保持不动。同候选烟测首轮 12/13，其中列表初载超时的基本编辑用例单项复跑 1/1。正在验证调用边界独立持有文本快照的替代实现 `6a2334cb29`。见 `notes-followup/windows-store-move-final-{behavior,r9-tag,t5-repeat}.log`。
- 原 WSL 文件系统仍无法启动用户进程。在 C: 建立独立 Ubuntu 22.04.5 WSL2 复现环境，官方镜像 SHA256 `242cd8898b33ea806ef5f13b1076ed7c76f9f989d18384452f7166692438ff1a`，与 Windows 同 Rust `1.98.0 (88d9e12ae)`。该环境只用于 Linux 最小复现。E: 上既有发行与客体保持原位置。见 `notes-followup/linux-os062-toolchain.log`。

- 最新 Windows 同源 Vue 生产候选使用 AutoLang 6a2334cb29 的文本快照修复。原烟测 13/13，强杀重开两阶段 2/2，同一笔记 revision 2→3。原 R9-2 在负向信封、正文保存、报错栏和浏览器无异常等前置断言均通过后停在开发态 Store 动态导入。独立从生产 UI 与真实 API 验证同一标签拒绝分支可再次保存为 revision 3。原测试保留。见 notes-followup/windows-store-clone-final-{behavior,r9-tag,r9-observable}.log。
- [AutoUI PLAN-184](../../../auto-ui/docs/plans/184-linux-av-runtime-platform-boundary.md) 移除 Linux 对 Windows 专用 guest 类型的编译引用，默认 feature 的 Linux auto-ui-tool 已完整构建并输出帮助。代码固定在组合 680e8c1b 与 AutoLang 482013b152 时，Windows/Linux 合并 AV 最小复现均 6/6，覆盖上传、文件、空返回、List/contextual tag 与原始多行文本。Windows Notes 正式回归仍待完整通过。同源 Linux 真实后端在诊断导出等价保留多行字面量后进入绑定阶段，明确报告 unknown module auto。Notes 固定源未改。见 notes-followup/{windows,linux}-plan184-line-endings-runtime.log、linux-notes-newline-diagnostic.log。
- 发行候选 auto-os-distro a0647f9 提供固定闭包启动器和桌面菜单 RQ 动作。目标客体中用现有三个开发闭包生成安装入口，在隔离 HOME 与仅 profile/bin 的 PATH 下启动四格，两个菜单入口实际打开窗口。仅 loopback 网络命名空间再次启动四格。卸除再安装 Notes 后数据库 SHA256 一致。发行构建三输出及干净普通账户仍待实现和验收；RQ 文本输入、IME、保存及重开仍未通过。见 notes-followup/nixos-app-launcher-installed-{4cells,menu,offline,reinstall}.log。

### T-04 最新原生发布验证

- 独立 Linux WSL2 使用已校验的本地索引 1d34e1d7，AutoMan 81f4537 加既有实施树平台补丁，Counter da26ef63（含同提交 themes 包），Notes 565cb09 和 AutoTodo 6539eb15，从干净源码分别执行 auto build -r rust。两者生成并发布 x86-64 ELF，动态依赖检查全部解析。真实 WSLg Wayland 分别录得窗口配置及帧回调。旧 NixOS 开发闭包上的真实 COSMIC 双模式证据仍在前节。见 notes-followup/linux-os062-{publication-provenance,current-elf-launch}.log。
- 工具 d5c01953 收紧 Linux 发布镜像校验。Linux 检查真实 ELF 通过，拒绝损坏开头、截断、错误类型及 PE；Windows 原有后端发布及保旧测试通过。用该工具复跑两款产品正负门，Counter 在不完整语法时非零，Notes 在实际 Future 等待点恢复旧拼写时非零，两款的既有有效发布件分别保持 SHA256 75ecf112… 与 6160618e…。私有探针源码已还原。见 notes-followup/linux-os062-current-guard-product.log 与 {linux,windows}-os062-image-publish-guard*.log。
- Windows 最终 ACE 原剧本结果 1 过、2 败，两项均进入 Bind，根因是合并后端未接入 auto 标准库。与同源 Linux 真实后端诊断一致。见 notes-followup/windows-plan184-final-ace-ace.log。T-05 至 T-13 仍按各自合同验收。
- 发行启动器候选的离线 flake 检查通过，原 ISO/target 配置摘要逐字节一致。Notes、Counter 的安装入口闭包各 67 个 store 路径，闭包检查未发现 Cargo、rustc、Node 或 vendoring 和源归档。见 notes-followup/nixos-distro-os062-launcher-eval.log 与 nixos-app-launcher-runtime-closure.log。

### 2026-12-11 / 合并标准库与客体复测

- [AutoUI PLAN-185](../../../auto-ui/docs/plans/185-checked-merged-rust-backend.md) 候选让合并桌面消费 Notes 已声明的 Rust API。Linux 历史 Notes 源在严格装配下生成并编成共享库，ACE 桌面越过原标准库绑定阻断，随后明确报告 F0 前端提供者目标不匹配。Windows 同源第一轮 1 过、2 次超时，产品回归保持待办。
- 最小复现确认同步 Bearer HTTP 进入嵌套 Tokio 运行时的独立根因。由 [AutoLang PLAN-1332](../../../auto-lang/docs/plans/archive/1332-synchronous-bearer-runtime-boundary.md) 修复，公开签名和严格装配继续作为门禁。
- 既有 COSMIC 会话的旧开发闭包再次收到 Notes RQ 首帧。VMware 客体窗已前置，控制台捕获的客体区域仍为黑屏。实体控件输入和中文 IME 证据待补，正式固定源码三包和干净普通用户安装态仍待验收。OS-062 保持 4/13。
- AutoLang PLAN-1332 已独立复审并合入本地 `master`，归档提交 `4da79be94d`。Windows/Linux 最小复现均通过，Windows `a2r-std http auto-host-runtime` 固定组通过。Windows 原有 Notes 验收在预热后达到 2/3。保留证据记录 610 个渲染帧，以及新建端点写入的 `legacy_id=1, revision=1`。原脚本在编辑器呈现前投递文字，随后使用会重排的目标编号。现用按事件名等待就绪的脚本复跑，维持原业务断言。

- Windows 按实际绑定名投递的新建、编辑、保存、双实例重开搜索、坏写保旧、旧便笺迁移和 VM 拒绝套件通过 3/3，906.342 秒。独立复审发现提前关窗和动作被新帧撤销均可能在旧脚本判据下漏报。AutoUI `8e8b2c3e` 独立计入已被当前帧接收的命名动作，Notes `684623f` 要求坏写的 `SaveDraft` 实际到达终态且应用报告冲突或错误。加严重跑首项首次在 240 秒的进程启动预算超时，另两项通过。Notes `2cb1986` 将含严格生成及 Cargo 的外层进程预算增至 360 秒。窗口内交互预算沿用原值，最终候选复跑中。见 `notes-followup/windows-plan185-{ordered-ace,hardened-ace,final-named-actions}.log`。
- AutoWeb `3393b82` 用已解析的端点合同在合并 Rust 准备阶段拒绝流式端点，AutoUI `0add3f51` 扩展双端最小复现。Windows 与 Linux 都通过完整 HTTP、JSON、SQLite、时间、上传、文件、未绑定模块和具名流式拒绝。见 `notes-followup/{windows,linux}-plan185-stream-guard.log`。
- 从隔离的产品数据副本启动 NixOS 开发闭包，独立窗和 RQ 窗都收到 Wayland 对该测试窗投递的 Tab 按下、释放。两格的焦点均很快离开，未收到编辑器 text-input enable 和 IME 提交。见 `notes-followup/nixos-notes-ordered-keyboard.log`。
- T-09 的源码预检在全新源根用 `auto gen -r rust` 生成 Counter 与 Notes 前端清单。生成 workspace 成员的标识依赖规范化路径。Notes 的正式 `auto build -r rust` 另有后端成员，因此发行包须在固定源和锁下经过完整入口。已运行的开发闭包与源码发布锁分别保留。见 `notes-followup/linux-os062-source-gen-preflight.log`。

- Windows Notes 在 AutoUI `0add3f51`、AutoWeb `3393b82`、Notes `2cb1986` 的冻结组合通过 ACE 同源 3/3，共 830.035 秒。正式原生 Windows/Linux 编译和 Windows Vue 13/13 证据保留。新版坏写实际执行 `SaveDraft`、模型报告冲突或错误，SQLite 中的原记录保留。见 `notes-followup/windows-plan185-final-named-actions{.log,-inputs.txt}`。后续独立复审发现 HTTP 服务复用与合并库共用收据的问题，修复单列 PLAN-185。
- 用户选择在既有 `visus` COSMIC 会话继续取证。测试仍使用隔离 profile、HOME 和产品数据。正式干净普通用户的验收状态保持待办。Linux RQHost 的 IME 启用原先落到非 Windows 空平台实现。T-05 新候选在 RQ 窗口重绘时把应用已声明的 ImeReq 交给 Iced 的平台桥，借现有 IME 消息上行，正在做目标客体实窗验证。
- 用户实测 Linux 独立窗可用中文输入法提交并保存。截图中顶栏与 Notes widget 可见，便笺列表区域为空。对本轮启动的隔离数据库只读核验，存在 5 条 active 记录，其中 1 条正文非空，最高 revision 为 2。尚未确定活动记录在哪一层失去展示。独立窗的中文输入与保存有证据，列表和跨模式读回仍卡在 [OS062-NOTES-NATIVE-LIST](DEBTS.md#os062-notes-native-list--linux-notes-有存档时列表为空-open)。
- 用户实测 RQ 窗口收到首帧，宿主反复报告字形段对应的字体内容身份未装载，且一张位图降级为占位图。用同一 Notes 产物与旧 Nix 启动器在隔离空库复现。较新的 RQHost `0ee7fdae…` 在隔离有数据副本中仍报告 21 次缺字体，但一次位图缓存成功且无占位警告。AutoUI `8c70ead7` 在宿主开始合成前登记与生产端相同的内置 Inter 字重，仍按内容身份解析字形。复跑空库与有数据副本均收到首帧，字体缺失 0、位图占位 0、位图缓存 1。客体开发启动器为 `$HOME/plan-artifacts/plan-062/nixos-rqhost-ime/launch-notes-rq-fixed-host.sh`。见 `notes-followup/nixos-notes-rq-resource-{probe,control,fonts-fixed,seeded-fixed}.log`。正式 Nix 发布候选与列表、RQ 编辑保存及跨模式验收仍需各自取证。

### 2026-12-13 · r2 与 AutoLang PLAN-1336 联合核销，T-05 完成

按用户裁定先核销，再只补缺。下表取代上文的阶段进度，首红仍保留。证据根为宿主 plan-artifacts/plan-1336（dev-N.png / target-N.png）及两客体 ~/plan-artifacts/plan-1336。开发态为 .131 visus 的隔离 COSMIC 会话，安装态为全新硬盘 verify-1336 的 autotest，均为 NixOS Wayland。各自数据根独立。开发机没有改系统安装。

H 的发行源码为 auto-os-distro 3297080，.131 nix-h.log 的三个输出与 .139 target-569/572 的 profile 一致。Counter sf9zpbvpwv0cxzf8i7bcx9ag919dvw84、Notes zp3r2prakpcsp2wrz4wnhkjhw6r2vx37、RQHost 5107jamzw9lxrakz3ikqfa7z6bm763pm。实际 ELF SHA256 依次为 3b5b05ce79dae6a4e48122109095b30acd8d6d4ea0a849082274fddea243dfe0、794553ae155970880c0c0814a963a1f509cd356e87f0815f6921d4c04e433d82、a57f8b6a8a4363cacc57b806b42a1c0c1717bafe5020d4c2a3326ce4af600004。A/D/E/F/G 的真实行为按改动面引用，不能改记为 H 的新运行。G 改宿主回收，H 修空库首次创建失败后重试，保留两处单独复验。

| 对应任务 / 验收 | 已核销的实际观察 | 剩余 |
| --- | --- | --- |
| T-01～04，AC-01～03，V-01～04 | 沿用本计划前四步。1336 同源 Linux IPC 二进制 1d7726a5…，长路径首轮 7/8，短 XDG 重放 8/8 用时 0.11 s。未将同进程或 Windows 当双进程证据 | 最终核查各负控归属和版本 |
| T-05/06，AC-04，V-05 | .131 dev-518～535，H 同一 Counter 的 independent 567925→568107、rq 568161/165→568231/236。上、上、下、Home 每步 0/1/2/1/0，变窗后再加一，重开 0，四次退出 0，组内余留空。安装 F target-308～350 含实鼠与键盘，rq 26913/26963，独立 28060。G 再核互不干扰 | T-06 固化驱动，错模式和错 ELF 拒绝 |
| T-05/07，AC-04/05，V-06/07 | dev-538～548，H 独立 568299，鼠标建 n-1，fcitx5 AutoInput 组合中文，换行 Linux-🙂，只读库 rev2。0444 真拒写，保稿，恢复 0644 原进程重试 rev3 加 -retry。dev-549～561，RQ 568555/568559 采纳 notes，同库读回，再次中文组合换行 RQ-🙂。拒写后原 rev3 仍在，仅恢复 db 时 shm 仍只读，两次失败保留，恢复 shm 后原窗重试 rev4。RQ 首次 bitmap-1 占位，bitmap-2 slot 0 缓存，重绘后当前正文可见，未证明左侧列表可选。两窗日志变尺 480×320 至 1707×927，按 16wh+4 上界 25318228 字节，未超过 64 MiB。没有用独立窗替代 RQ | T-07 补选择删除、后续保存和收据驱动 |
| T-07/10，AC-05，V-06～08 | 安装 D target-221～242 独立 n-1/3→4、41 s 写锁拒绝后重试 5，RQ 重开。E target-270～307 RQ 中文、换行、Line-2-🙂 保存 6，同样拒绝重试 7，独立重开追加至 8。F/G 推进至 10。H target-454～481 两模式空目录 0500 创建失败，0700 原窗重试各得 n-1/1，旧库仍 10。开发态强杀 568555 后独立 568797 读回 rev4 三行 dev-562，正常退出 | 0.5 s 时仍有 568559，驱动介入，不能算自然回收 |
| T-08，AC-06，V-09/10 | F 僵尸 62 s 首红。G target-372～404 并发 31929+31930 单宿主 31994，4/40 s 无僵尸，关 Counter 后 Notes 保存 rev10，末窗退出。405～428 中止宿主 34071，Notes 34012 三秒内 HostLost，独立 33727 仍能加一，重启读回。429～434 强杀 35764，35369/35445 继续工作，末窗无余留 | 真 pending、后端不可用、端点和段终态逐项查漏 |
| T-09，AC-07，V-11/16 | .131 固定源 Nix 构建、H 总闭包 863 对象，仅导出变更的 4 个，增量 gzip SHA256 785fd164fd627fd838fb865b1fed5559ff2b6b8c48189c19e9d892bea598765a。devh-*/receipt.json 的四个 Desktop Exec 与实际标题一致，退出 0，无残留 | 闭包、发布失败保护及来源最终核查 |
| T-10，AC-08，V-12/15 | 硬盘安装后四格见上。授权仅一次硬复位后 target-568～574，原 ext4 rw、失败单元 0，原代 mahvj1w1…，Wayland、vmwgfx，PATH 无 cargo/npm。sqlite3 不在 PATH，改同批 store 工具只读 quick_check=ok，n-1/10 中文三行和表情未丢。T-01 实测 llvmpipe 只作软件路径功能证据 | 三包移除重装、菜单及离线再编辑、实际驱动核验 |
| T-11，AC-09/10，V-13/14/17 | 保留 Windows 已测范围和版本，Windows M1 独立，未声称全平台准入 | 受影响族与 SD-01～06、反链和交付身份 |
| T-12/13，AC-11/12 | 仍为 executing | 独立复审、合入、归档与守卫清理 |

### 2026-12-13 · T-06、T-10 分项核销

- V-05 由 scripts/tests/verify_linux_counter.py 在开发机复核，证据在 ~/plan-artifacts/plan-062/reconcile。python3 -B verify_linux_counter.py ../../plan-1336 counter.json 退出 0，5.002 s。逐帧人工读数和 PNG 哈希绑定 dev-518～522/525/527 以及 528～532/534/535，核实 desktop、实际 ELF、启动命令、PID、adopt/首帧、关闭和新进程，两组均为 0/1/2/1/0/1/0。模式错配、宿主哈希错配、第二次加一错误各退出 1，0.093/0.404/0.550 s。图像判读由人工完成。未重跑已验交互。
- V-12/15 安装态 target-575～577 核三个实际 ELF、闭包 863，import-h 4。断开 ens160 后用 nix profile remove --offline 移除指定三包，空 profile、入口消失，原路径离线重装。install 别名有弃用提示。前中后三次 inbox.db SHA256 55eff885be59911379f986dba4f05f5511831c91aa93404ab6c7dc752146dff0。两份菜单文件通过 gio launch 实际启动。
- V-06/08 target-579～603 独立 PID 5826 最大化读回 n-1/10，鼠标定位、输入 -os062x，Shift+左 选中 x，退格后点击 Save 成功。早期禁键盘的指针工具无按键事件，Ctrl+S 也未触发保存。最终 Wayland button 272 按放有记录，requests.update、notes 及 UI 均为 n-1/11，quick_check ok，断网状态另核。Mesa 26.1.8 libvulkan_lvp.so，llvmpipe LLVM 21.1.8，wl_surface.attach。Counter 菜单起窗 0。
- target-604～614 同库 CLI RQ PID 9364/9412，adopt 与 first frame，480×320→1280×732，Wayland wl_shm 双缓冲，未见该宿主加载 Vulkan。读回 /11 后实际选择删除，保存 -rq62，收据与原库 /12、quick_check ok。末窗退出 0，PID、两段消失，ss 无监听，两个 .sock 文件仍在，T-08 处理。flock 文件与活动锁分开判断。使用原连接恢复网络成功。本记录不承诺硬件加速。

### 2026-12-13 · T-07/08 的收据及待采纳验证

- H 的生成日志显示 merged=true、模块 62、11 个端点；后端在 Notes ELF 内运行，无旁路开发服务器。强杀后在 .131 隔离库重开，dev-617～620 独立 570584，变窗、实鼠定位、输入 after062x、Shift+左 与退格、点击保存。原 n-1 的中文、表情及三行保留，追加 after062，/4→5，正常关闭 66.823 s 无残留。独立 Notes 树从 9984014 的干净 detached 切到 codex/os-062-notes-gate，以已验 742d235 为基面。tests/basic/verify_linux_rust.py 只读核对两个模式、四次启动、全五条 requests.doc_json 与最新 SQLite 行，0.626 s 通过，错误第三版正文 0.491 s 退出 1。强杀后的辅助进程仍按前述单列。
- 更正首次对照：原窗口仅显示当前文档，不能由此推出可从左侧列表选择。旧 OS062-NOTES-NATIVE-LIST 明确要求选中旧记录再保存。H 生成 Rust 的 NavTree 外列 w-auto，内列 w-80；两个截图都缺少整列，T-07 暂不勾选，定向修正并验证。
- T-08 的 .131 受影响模块在 ~/plan-artifacts/plan-062/reconcile/sdk 上增量构建，原 H transport.rs 与 8c70ead7 及 1336 ui-ime-eg 同哈希 ec3534b7b117f20a53c85fbb64b7d455c79e11d4e649481712248b1e924d7531。新增最后引用释放路径时复查 socket 类型、UID 与设备/inode；不删除锁文件，flock 由文件描述符关闭释放。cargo test --locked --offline -p auto-ui-runtime --lib 过滤 linux_ipc_tests，准备 4m37s，5/5（0.03s），包含双进程、同名共享、旧 socket、替换 socket 及普通文件。新增 pending 用例后增量编译 95s，linux_ipc::tests 3 项、真实并发与探测 2 项、新待采纳用例 1 项，6/6（0.19s）。新测试用两次真实 adopt/Hello，等待生产线程发布，实调 rq_update 先关第一窗，确认未停，Tick 采纳第二窗，再关后确认停机。未手填队列。旧库 test 有 259 条历史告警，涉及改动行另审。

### 2026-12-13 · V-11、V-13、V-15～17 查漏

- 旧探针的上限不能替代实现。对照 8c70ead7 发现段乘积、位图槽算术和 UDS 控制帧上限缺口，补到 Linux 正式源及两个固定包的共同补丁。几何 1707×927 的单槽为 25,318,228 字节（以 16wh+4 公式为准），两槽总量另算，真实启动位图映射为 4,915,208 字节。未将变窗后的理论值写成实测分配。
- Windows 采用冻结 UI-180 组的运行库测试二进制 5980184AE0F2B8160E4C560AC870D3C3DF2D4C3ADD5318FFF5CFA35FD9B95A55，transport、shm、client_entry、render_cli、rqhost、endpoint、codec、message、glyph_fonts 73/73，7.25 s，命令 7.358 s。共享算术增量在相同 Windows 测试树临时应用对应两文件，cargo test --locked --offline -p auto-ui-runtime --features ace-bridge --lib 过滤 shm 与 rqhost，14/14，1.17 s，含编译共 114.528 s，已逆应用且索引无差。Windows 安装包、注册派发均未改动。
- E-03 采用发行主线 48e7b77 的 OS-062 组合与打包补丁，独立安装来源仍为 79e1435。开发机 /etc/nixos/flake.lock 9ee8fa51… 含开发配置，发行锁 aef717f9cd42bf03f57c9479f27b21108fce2a5e9e2ef4e62d718695c8fcd7ba。逐项核对 nixpkgs 均为 26.05.12297.cd4ea8d57de1、narHash sha256-OtQ9jaQ9aXZDm61TqykPLZdXJa2NMykYG3d0tbT683U=。未把开发配置充作发行输入。sandbox=true，sandbox-fallback=false。negative.sh 替换一位源哈希，实际 nix build --offline 退出 1，requireFile 明确拒绝，H 三 ELF 和原始收据哈希复核全部相同，5.700 s。
- 首轮宿主编译完成后旧 Nix 安装钩子复制整个依赖目录导致空间不足，退出 1。只清理 .131 本计划与 1336 指定构建缓存（3160 个 .rlib/.rmeta，共 7166511325 字节）和 6 份已与宿主逐条 SHA256 相符的导出副本。CLI、UI 工具与 ash-server.so 哈希前后一致。次轮宿主安装检查通过，因正式容量约束缺口主动停止未交付的旧应用构建。新安装阶段只取当前构建目录唯一 Linux 目标 auto 并保留原 installCheck。

### 2026-12-13 · 用户调整本轮 M2 范围，暂停 Linux 验收

实施进度保持 6/13。用户将 Linux 留到后续任务。保留以上全部实证、缺口、源和工作树，未签收 T-07～13。开发机 reconcile/nix-bounds-codec.log 首轮 553.707 s，宿主归档缺少应用已有的 CodecError::InvalidPayload，单独添加 rqhost-codec-error.patch 后的构建在 165.332 s 按范围调整中止。bounds.sh 增量编译 846.638 s 同步停止。二者均未取得通过收据，未安装新包。恢复时核定补丁身份后续跑，补旧记录选择、宿主及后端故障终态、三包闭包与更改部分安装核验。

经用户授权，wt-guard 发现的 4 个工作树链接与 7087 个暂存区链接全部仅摘除链接本身，保留目标。初次清单 54 项，追加清单 7037 项，两个根复扫 clean。三份旧实现的本地 Git 原始字节备份 refs/backup/os-062/previous-<仓名>-20261213 已逐文件比较，auto-lang 6e6d6f88（3）、auto-ui 8e2e3d3f（13）、auto-man 1d8ed13c（5）。保留旧改动和在途材料供后续接续，未清空工作树。
