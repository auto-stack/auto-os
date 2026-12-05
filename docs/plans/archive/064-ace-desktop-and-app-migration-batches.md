---
plan_id: PLAN-064
status: archived
feature_name: ACE桌面宿主与全应用分批迁移
plan_revision: 32
author: [Codex]
created_at: 2026-11-07
updated_at: 2026-12-05
current_step: 103
total_steps: 103
depends_on: [auto-lang/PLAN-959, auto-lang/PLAN-969, auto-lang/PLAN-970, auto-lang/PLAN-971, auto-lang/PLAN-973, auto-lang/PLAN-974, auto-lang/PLAN-975, auto-lang/PLAN-978, auto-lang/PLAN-980, auto-lang/PLAN-981, auto-lang/PLAN-982, auto-lang/PLAN-983, auto-os/PLAN-054, auto-os/PLAN-063]
supersedes_spec_components: [docs/specs/shell/desktop-app-launch.md, docs/specs/apps/independent-repositories.md]
new_spec_components: [docs/specs/shell/ace-desktop-and-app-compatibility.md]
touched_goals: []
affects: [desktop-host, app-assembly, ace-migration]
---

# [PLAN-064] ACE桌面宿主与全应用分批迁移

## 0. 变更摘要

2026-12-03 r9：将 A04/A22/A23/A26/A27 共用的 ACE 桌面包分流修复交给 [AutoUI PLAN-146](../../../auto-ui/docs/plans/archived/146-os064-ace-desktop-package-entry.md)（已交付归档，`auto-ui master @ 5306915b`，五项原入口收据已回填见 §9）。本计划按逐项入口收据恢复五批 I/V/R，正式产品验收及组合交付仍在本计划。补 §5 的适用前置和 §10 的恢复顺序，进度仍为 10/103。

2026-12-02 r7：按 985 的正式签发与接收记录更正 B 入口核验。三波收据均已成立，1068 继续接收各波并负责 M2-B 多后端总验。保留每个 OS 产品及桌面公共宿主的实际适用格验收。按当前登记追加 A29（AutoScape）与 A30（AutoGet）各 I/V/R，任务 97→103，T-01 的 1 项完成沿用。下一项为 B-HOST-I 的来源重钉和真实入口核验。

2026-11-12 r5：按用户要求以963同等标准补本包具体输入/独立预期、类型与代码职责、旧AutoVM/A2R及真实消费者到ACE验证映射；原任务/AC/V/依赖/预算/阶段与进度保留。本轮只修订规划，不实施/建树/生成fixture/运行产品；旧历史记录不作当前完成证明。

历史修订：2026-11-10 r4当前执行版：跨M2-A/B。本轮把阶段安排落实到本Plan的开工前置、执行顺序和A/B交接；原任务/AC/范围保留，所有任务仍未执行。以§5的最小接口和§8的分阶段清单为准，不按后文历史轮次的旧总顺序施工。

历史修订：2026-11-09 r3当前：用户正式拆M2为A语言/新库完善、B全产品替换；本包归属**跨M2-A/B**，以§5阶段合同为当前启动/验收边界。旧日期范围/义务不删，所有任务仍未执行；仅规划，不授权施工。

由语言[PLAN-984](../../../auto-lang/docs/plans/archive/984-ace-m2-os-apps.md)拆出OS域实施正文。HOST、28个单App、ASSEMBLY及A期PROOF共31个可独立实施/验证/复核批次，97任务，全部未执行。语言984保通用嵌入/非桌面消费者/全分母交接；OS054/063原合同不变。
历史修订：2026-11-09 r2：用户明确AGE M2结果须可用ACE直接承接AGE游戏、传统App及AutoOS桌面本身。本包补桌面`.at`/普通Node根的AV与A2R真实组合验收，复用原HOST/ASSEMBLY，新增AC-SHELL-AGE/V-SHELL-AGE；不新增Plan或任务，仍drafting、0/94，仅规划。

2026-11-16 r6当前：HOST/PROOF A只交MIN-A-OS真实启动/激活/窗口链的Node Hello/Counter隔离见证；原shell/Notes/Clock全旅程、28项App、完整Node桌面与双Host/模式迁到三波后OS波。97任务/0完成保持，用户仅授权规划。

## 1. 目标

现有桌面/系统宿主及全部实际应用在ACE下保持原行为、数据与支持模式，生产调用无旧VM/A2X回退。T-01 冻结的 28 条已按 r7 当前清单增至 30 条。959 发现新增可达产品时追加具名批次、owner 与 AC，清单外的可达产品也须核实。Reader不因OS054局部排除而退出M2。

非目标：新增业务、新平台、重写compositor、替代UI/AGE底层实现、提前发布M2或批量升级非目标gitlink。本轮仅计划，不实施/测试/启动桌面/提交/推送。

## 2. 架构方案

宿主消费969/970公开执行session、UI980/AGE981领域接口；OS持启动策略/注册表/窗口/daemon组合，不自行实现共享语言语义。App先在原归属仓验证，再固定来源组装候选，最后验真实桌面。frontmatter为最终依赖并集，各批按下文最小前置推进。

OS064不依赖984整包或985–987；984/CLOSURE依赖OS064正式交付。HOST直接接969/970/978/980已交接口，避免984↔OS循环。981只约束使用AGE的产品与最终组合，不阻普通App批次。

## 3. 技术栈

现有host/desktop、Vue桌面、UI direct/适用RQ、AutoMan与各App原栈。OS唯一树拟为D:/autostack/.wt/os-064/auto-os，分支codex/plan-064-dev；其他引擎仓消费各自Plan唯一树/显式SDK，不建第二权威树或junction/symlink。

App按OS AGENTS的独立clone主分支规约在D:/autostack/<app>实施，先核当地AGENTS/在途计划/写窗；本计划登记迁移子任务，超出迁移的业务变更另立当地合同。复用clone、不覆盖WIP；apps子模块只作固定组合，local syslog在OS专属树。

## 4. 需求分析与背景调查

本次授权只含设计、路线与相关Plan修订，未含源码/测试实现、生成fixture/SDK、构建、产品运行或merge。阶段依据为用户本轮正式决定；取材当前959冻结分母、TestCase/固定组/ACE源码重放规范及现存owner入口，旧overview的物理路径/别名不覆盖当前Cargo。

2026-11-07用户授权细化977/980–984，必要时拆计划，先不施工。OS AGENTS明确桌面/应用组合计划归OS取号；scripts/new-plan.sh已原子领取064。读取apps/independent-repositories.md、shell/desktop-app-launch.md、apps.manifest、host/desktop/Cargo.toml、scripts/desktop.ps1及check-app-submodules.ps1。OS无docs/specs/overview.md；旧launch Spec的auto-lang物理路径落后于UI迁仓，交付时按真实owner更正Spec，不以旧路径伪造新实现。

调查OS HEAD b4ccc8dbf6cdfee8d12b5711d0c3b9a5b8266a56，manifest28条。OS054在途7/10，其八App冻结基线保留；OS063 r3负责RQ双Host原能力，本包只承ACE迁移后受影响重验。既有主题/游戏义务保留，主题烟测不充业务验收。
上段为11-07历史快照。11-09用户进一步明确传统AutoUI/完整AGE语法及桌面产品交付目标，本轮只修订本包与984/领域路线，未授权实现/启动桌面/构建/测试。实际补读`host/desktop/src/`、`shell/{shell,desktop,switcher,notification_center,dashboard}.at`及`shell/desktop-app-launch` Spec；桌面UI已是特权AutoUI pack，不可将28 App数量当桌面源码已迁证据。

### 2026-11-12 本轮规划取材与授权

用户要求细化其余ACE M2计划，复用已有研究/合同，仍只规划；本轮不创建实施树/集成分支、不执行T-01探针或产品/正式性能测试、不提交/合入/tag/发布、不改canonical Specs或legacy索引。945–948原M1-TAG及各A/B正式来源门均不因本次文档静态取材放行；既有实施证据/暂停/等待由原owner维护。

取材语言主线读取基面 `f9fb3854beb3886338156cfa61d16f7f84893cc9`（不是所有外仓同SHA；各源hash如下，开工重核正式来源）；本包焦点：真实桌面/28App与普通Node根迁移。已读当前规范入口：[auto-os/docs/specs/shell/desktop-app-launch.md](../specs/shell/desktop-app-launch.md)。下列是已核路径/结构的规划取材，不宣称逐符号全审或运行通过；旧函数同名/目录存在/历史组绿都不等于新ACE支持。

- [auto-os/host/desktop/src](../../host/desktop/src)：本仓独占桌面/窗口/启动/系统接线；目录职责已核，确切符号/闭包开工再核

- [auto-os/shell/desktop.at](../../shell/desktop.at)：真实桌面pack/通知/图标协议源；读取SHA256前16 `376b156d4f458699`

- [auto-os/apps.manifest](../../apps.manifest)：注册分母快照，新增consumer需补而非排除；读取SHA256前16 `e7409f924090700b`

本轮用户授权：仅修订现有980、981、1068、OS064、985–987及相关路线，不新立项、不启动实施。采用A最小真实交付→985/A M2A-08→B完整UI/Widgets的AV→AC→A2R三波→AutoOS全量迁移→候选/安装/退役。读取语言主线aa257fa1425c31fab48bd544cbd116b2fdce7dcd及现有Specs/已交HELLO、AXR0、SOURCE；UI示例真实源在auto-ui/examples/ui，Widgets源在auto-os/widgets-gallery/src/front/{pages,components}，ui-gallery副本需和规范源去重。新增接面/用例/收据仅是合同，不代表已运行。语言/标准库/非图形FFI的既定基础与测试守恒仍保留，不能借UI延期把普通语言必需能力全部后移。

OS域唯一主责仍为本Plan；App改动只在原独立clone，组合gitlink更新沿本仓AGENTS，不在UI波的测试副本里冒产品迁移。

r7 延续 §9 已登记的 B 阶段执行授权。登记分母取 AutoOS `15e74dd` 的 `apps.manifest`，共 30 条，SHA256 `c2a634c803b32d983772713e2e86950c88c5dd07abc2d94f3afc8e4e640b4f7f`。当前 gitlink 为 AutoScape `6705b3035ae64e44ed35138abc94ccceb3d5a0ba`、AutoGet `43eb78f5d80d15222619d5e33b1f2a0b1df56c01`。沿 [桌面启动 LD-08](../specs/shell/desktop-app-launch.md#ld-08-autoscape-浏览器plan-077) 和 [Downloads 宿主规范](../specs/communication/downloads-featurepack-hosting.md) 定各自启动、数据和授权判据。

## 5. 详细设计

### M2阶段执行合同（本轮当前）

| 阶段 | 唯一任务归属/交付 |
|---|---|
| A准备 | T-01冻结实际登记App/host/源码/原oracle与A/B承接，不改生产manifest/gitlink |
| A最小 | HOST I/V/R与PROOF I/V/R各自MIN-A-OS部分；正式phase交IF-OS064-A-MIN给985/A，原任务全量部分不提前勾 |
| B-OS | UI-W1-AV→UI-W2-AC→UI-W3-A2R正式齐后，HOST/PROOF完整余量、A01..A30、ASSEMBLY与原T-05/06/07；实际登记增量有owner/源/期望不漏 |

A只需980 MIN-A-UI、969/970/978及真实所用库/宿主接口，不等980全包、981完整LANGUAGE/RUST/PARITY、28App或完整OS054业务。现有OS054/063所用平台/协议约束保留，不把完整产品迁移置为最小见证前置。完整OS原required义务全部留B，原独立oracle不缩；一Plan一仓唯一tree保留至整包完成，分期交接不是归档。

#### MIN-A-OS真实见证与精确迁交

真实OS启动/注册/activate/窗口会话服务通过隔离候选登记980最小Node Hello与Counter（拟测试App ID，由B-PROOF-I在既有候选注册表冻结；不新增生产App），经真正AV UI-FFI/Iced输入、双实例隔离、稳定ID激活与关闭回收；错SDK/ABI/协议/授权拒绝，不fallback旧VM。保持源码/producer/host来源可核，不以DryRun/空host/额外Rust小窗或进程存活通过。A不要求新桌面外观、完整shell Node根、Notes/Clock全业务/持久化/完整双Host/A2R。

旧A要求逐项迁交：Notes保存/搜索/重开/坏写保旧→原B-A15-I/V/R；Clock启动暂停恢复/timer释放→B-A12-I/V/R；原完整shell与桌面Node根/28App/双Host/配置/daemon/原模式→B-HOST完整余量＋B-ASSEMBLY-I/V/R；桌面AV/AC/A2R真实guest与数据/包身份→V-SHELL-AGE及最终ASSEMBLY。现有Widgets/ui-gallery的组件/示例由980 UI波以原源消费，两个完整gallery容器、桌面注册/导航/安装来源归本包ASSEMBLY，不重复一套组件实现或要求OS先迁完才能签W1。

OS波开始先消费三波正式来源、源/SDK/ABI与实际后端选择；按 A01..A30 各自最小业务依赖迁移，可成组安排但原每App I/V/R与数据/资源oracle保持。桌面公共Node组件/三端host先准备就绪，再逐组App，最后所有R与原额外登记项齐→ASSEMBLY；各App按本版公开支持模式实际验，不能用“本App只跑AV”隐藏公共三端能力缺失。OS产品迁移不另加“每App必须同时实现三端”的门，公共桌面根/能力三端与App声明模式分别核。

不等待985/B最终签或986/987安装；OS交产品候选结果给984 CLOSURE/985 B，986再验安装、987退役。不能形成OS→985最终→OS或UI波→OS全量→UI波环。

#### B-OS 正式收据与开工入口

| 波 | 正式来源 | 签发范围与 064 消费 |
|---|---|---|
| `UI-W1-AV` | [985 §0 r42](../../../auto-lang/docs/plans/985-ace-m2-certification.md) 与 [AutoUI §14 台账](../../../auto-lang/docs/specs/ace-migration/m2-autoui.md) | 35/35 示例、70/70 Widgets 页，025 按裁定移出，1162 补 index。U02–U06 取后续逐行收据。041 等源漂移按实际消耗版本复验对应行。 |
| `UI-W2-AC` | [1097 T-09](../../../auto-lang/docs/plans/archive/1097-ace-ac-autoui-w2-and-age-host.md)；[985 §0 r43](../../../auto-lang/docs/plans/985-ace-m2-certification.md) 接收 | 104 = 82 通 + 2 合同排除 + 20 转出。宿主接口取 `IF-1068-AC-DESKTOP` 正式版本。1068 的阶段消费及最终多后端验收依其自身合同。 |
| `UI-W3-A2R` | [1074 归档](../../../auto-lang/docs/plans/archive/1074-autoui-w3-a2r.md)；[985 W3 接收](../../../auto-lang/docs/plans/985-ace-m2-certification.md) | 82 = 80 通 + 2 转出。`012-clock` 的 storage 桥和 `013-todo` 的本地服务授权按 [1172 归档附录](../../../auto-lang/docs/plans/archive/1172-ac-host-stateful-services.md) 的后续宿主线跟踪。 |

M2A-08 已签，`V-OS-WAVE-ENTRY` 的三波正式收据核验已齐。B-HOST-I 在唯一组树 `D:/autostack/.wt/os-064/auto-os`（`plan-064-dev`）对齐当前 `main`，将还停在 980 fold#7 的兄弟树重钉到实际所用的已落主候选，核 SDK/stdlib/宿主/ABI、源指纹与公开调用。先用现有 `scripts/desktop.ps1` 确认实际来源，再按 V-HOST 走真实注册、激活、窗口和关闭。`012-clock`、`013-todo` 若声明依赖上表未交的 A2R 服务，A12/A13 的对应格在收到补证并实跑前保持待办。982 的 Iced CLI 多单元边界按 [D-982-01](../../../auto-lang/docs/plans/KNOWN-DEBT-AND-RISKS.md) 映射到实际走该入口的工程。某格遇阻时记录原入口、首错和责任方，其余满足各自前置的批次继续。全量 `V-OS-WAVE-FINAL` 仍验公共桌面三端、全部应用实际适用格与资源回收。

**r9 · 五个 App 的恢复前置。** A04、A22、A23、A26、A27 消费 [AutoUI PLAN-146](../../../auto-ui/docs/plans/archived/146-os064-ace-desktop-package-entry.md) 的落主版本（`auto-ui master @ 5306915b`）与逐 App 的生产入口收据（已回填见 §9）。146 复用已经交付的 B-HOST 切片，负责桌面子会话分流、包准备及相应回归。B-A04、B-A22、B-A23、B-A26、B-A27 仍逐项按应验模式完成真实产品 I/V/R。包入口已修但业务仍有新首错的，只等该项相应 owner 的修复。其他批次沿自身恢复条件推进。 五项的当前安排见[五个 App 实施跟踪](#五个-app-实施跟踪)。

### HOST：宿主与启动服务

最小前置：L969/L970/L973/L978、980/STATE及所验NATIVE或WEB模式；RQ另需UI061–063/OS063适用正式接口。改面：host/desktop/src/main.rs、host/desktop/Cargo.toml、scripts/desktop.ps1、apps.manifest，UI注册表/session实现仍归980。**r8 扩面（用户裁定 (b)，2026-12-02）**：桌面壳的 ACE 派发接缝由本计划在组内 auto-ui 树（`D:/autostack/.wt/os-064/auto-ui` @ `plan-064-dev`）直接实施，仓库集加入 auto-ui；改动限于该接缝——`apps.manifest` 新 `launch:"ace"` 的派发裁定臂、宿主注入的 ACE 启动器位、开机启动项、派发台账快照，停靠/聚焦/关闭复用既有原生槽位机制。注册表解析、既有 vm/native 两臂与 shell 业务不动。替旧core执行依赖、host install hook/storage调用、App factory和daemon生命周期；launch=vm可保兼容名字，但dispatch须ACE。冻结源/候选SDK/host/协议版本，错二进制拒绝，失败不回退旧VM。

独立oracle：真desktop打开两个隔离App，不串store/焦点/任务；关闭重开、daemon重连、错版本拒绝，主题/pin/launch ID保持。HOST 用一个已支持的原 App 作 host fixture，App 批次随后消费通过的对应宿主。

桌面作者层与原生宿主分工：上述shell/desktop等`.at` pack及其props/model/on/绑定/主题/通知/切换业务进入980/981共同前门；OS仍持窗口/系统服务/启动与授权边界，不能用Rust重写桌面业务来假称AGE执行。原widget源可走正式兼容投影，不强制全文件改Node；ASSEMBLY另用普通AGE Node桌面根复用这些真实组件/协议证明新作者入口，保持原功能，不做新桌面设计。HOST 基础接线可先于各 App 与完整 Node 桌面验收。

### 单App批次

每行Axx独立I实现→V验证→R复核；family仅排程分组。所有行做冷启动→表内操作→适用持久化重开→坏输入/失败更新恢复→关闭资源；旧数据不可删除。原支持矩阵继承959，加入已承诺RQ格；非适用须有原合同依据，缺环境为未执行。

| 批次/manifest ID | owner与开发来源 | OS组合路径 | 最小前置 | 独立操作oracle | 现有测试种子（相对开发来源） |
|---|---|---|---|---|---|
| A01 / kanban (DATA) | auto-kanban：`D:/autostack/auto-kanban` | `apps/auto-kanban` | HOST；980适用模式/978；L973/L975适用库 | 新建/移动卡片、列顺序、刷新与旧数据重开 | `tests/run.mjs` |
| A02 / auto-musk (SERVICE) | auto-musk：`D:/autostack/auto-musk` | `../auto-musk` | HOST；980适用模式/978；L974/L975及983/CONSUMERS服务腿 | 隔离daemon读取真实计划、修改隔离记录后重开，不改生产任务 | `tests/musk-ui-smoke.sh` |
| A03 / jade-garden (SERVICE) | auto-down：`D:/autostack/auto-down` | `../auto-down/jade-garden/front/auto` | HOST；980适用模式/978；L974/L975及983/CONSUMERS服务腿 | 文章/集合读写、真实后端错误与重连、关闭daemon回收 | `jade-garden` |
| A04 / auto-term (SYSTEM) | auto-term：`D:/autostack/auto-term` | `apps/auto-term/app` | HOST；980适用模式/978；L973/L975适用库 | PTY输入输出、中文/resize、双终端隔离与关闭子进程 | `拟补永久产品回归（本轮未创建）` |
| A05 / 037-klondike (GAME) | auto-solitaire：`D:/autostack/auto-solitaire` | `apps/auto-solitaire` | HOST；980适用模式/978；980/STATE/NATIVE及原生成腿980/RUST | 固定牌局发牌/合法非法移动、撤销重启，牌面/得分独立oracle | `tests/rules_golden.cjs` |
| A06 / 036-tetris (GAME) | auto-tetris：`D:/autostack/auto-tetris` | `apps/auto-tetris` | HOST；980适用模式/978；980/STATE/NATIVE及原生成腿980/RUST | 固定序列移动/旋转/消行、真实键盘焦点与停止tick | `tests/gallery_contract.py` |
| A07 / 038-minesweeper (GAME) | auto-minesweeper：`D:/autostack/auto-minesweeper` | `apps/auto-minesweeper` | HOST；980适用模式/978；980/STATE/NATIVE及原生成腿980/RUST | 固定雷盘揭开/标记/胜负/重开，坏动作不改变棋盘 | `tests/rust_smoke.py` |
| A08 / 028-launcher (SYSTEM) | auto-launcher：`D:/autostack/auto-launcher` | `apps/auto-launcher` | HOST；980适用模式/978；L973/L975适用库 | 搜索/点选真实App、稳定ID单实例与失败启动恢复 | `tests/click_input_smoke.mjs` |
| A09 / 039-syslog (SYSTEM) | auto-os(local)：`D:/autostack/auto-os/apps/auto-syslog` | `apps/auto-syslog` | HOST；980适用模式/978；L973/L975适用库 | 日志订阅/过滤/滚动、断流重连与窗口关闭取消 | `拟补永久产品回归（本轮未创建）` |
| A10 / jade-edit (EDIT) | jade-edit：`D:/autostack/jade-edit` | `../jade-edit` | HOST；980适用模式/978；L973/L975适用库 | 打开/编辑/保存/草稿恢复，坏保存保旧文件，多文档隔离 | `tests/draft_recovery_matrix.mjs` |
| A11 / 011-calculator (BASIC) | auto-calc：`D:/autostack/auto-calc` | `apps/auto-calc` | HOST；980适用模式/978；L973/L975适用库 | 输入/优先级/清除/错误恢复，数值精度按原oracle | `tests/acceptance.atd` |
| A12 / 012-clock (BASIC) | auto-clock：`D:/autostack/auto-clock` | `apps/auto-clock` | HOST；980适用模式/978；L973/L975适用库 | 时间/计时启动暂停恢复，关闭窗口释放timer | `tests/t3_smoke.py` |
| A13 / 013-todo (DATA) | auto-todo：`D:/autostack/auto-todo` | `apps/auto-todo` | HOST；980适用模式/978；L973/L975适用库；OS054该App冻结基线 | 增改完成/删除、筛选与旧任务持久化重开 | `tests/run_autotest.py` |
| A14 / 014-weather (SERVICE) | auto-weather：`D:/autostack/auto-weather` | `apps/auto-weather` | HOST；980适用模式/978；L974/L975及983/CONSUMERS服务腿 | 地点查询、真实HTTP失败重试与late响应隔离 | `tests/vm_smoke.py` |
| A15 / 015-notes (DATA) | auto-notes：`D:/autostack/auto-notes` | `apps/auto-notes` | HOST；980适用模式/978；L973/L975适用库；OS054该App冻结基线 | 编辑/搜索/保存/重开，旧便笺可读、坏写保旧 | `tests/acceptance.atd` |
| A16 / 016-calendar (DATA) | auto-calendar：`D:/autostack/auto-calendar` | `apps/auto-calendar` | HOST；980适用模式/978；L973/L975适用库；OS054该App冻结基线 | 跨月/闰日、事件增改删除与持久化恢复 | `tests/basic` |
| A17 / 017-chat (SERVICE) | auto-chat：`D:/autostack/auto-chat` | `apps/auto-chat` | HOST；980适用模式/978；L974/L975及983/CONSUMERS服务腿；OS054该App冻结基线 | 双会话消息/重连/旧历史，断线和关闭后late消息隔离 | `tests/acceptance.atd` |
| A18 / 018-book-reader (EDIT) | auto-reader：`D:/autostack/auto-reader` | `apps/auto-reader` | HOST；980适用模式/978；L973/L975适用库 | EPUB装载/翻页/目录/批注保存重开、坏书恢复 | `tests/epub` |
| A19 / 023-realworld (SERVICE) | auto-blog：`D:/autostack/auto-blog` | `apps/auto-blog` | HOST；980适用模式/978；L974/L975及983/CONSUMERS服务腿；OS054该App冻结基线 | 真实文章读写/转义/评论原支持格，会话与失败事务 | `tests/byte_text_roundtrip.py` |
| A20 / 030-video-player (MEDIA) | auto-video：`D:/autostack/auto-video` | `apps/auto-video` | HOST；980适用模式/978；L973/L975适用库 | 真实媒体播放/暂停/seek/结束、关闭释放解码和音频资源 | `tests/package.json` |
| A21 / 020-music-player (MEDIA) | auto-music：`D:/autostack/auto-music` | `apps/auto-music` | HOST；980适用模式/978；L973/L975适用库 | 播放/暂停/切曲/seek，列表恢复与关闭音频资源 | `tests/test_020_vm.py` |
| A22 / 029-photo-gallery (MEDIA) | auto-photos：`D:/autostack/auto-photos` | `apps/auto-photos` | HOST；980适用模式/978；L973/L975适用库 | 目录图片装载/切换/缩放、坏图恢复与旧主题数据 | `tests/test_058_theme.py` |
| A23 / 031-paint (EDIT) | auto-paint：`D:/autostack/auto-paint` | `apps/auto-paint` | HOST；980适用模式/978；L973/L975适用库；OS054该App冻结基线 | 绘制/撤销/保存重开，独立像素oracle与坏保存保旧 | `tests/basic` |
| A24 / 025-sys-monitor (SYSTEM) | auto-monitor：`D:/autostack/auto-monitor` | `apps/auto-monitor` | HOST；980适用模式/978；L973/L975适用库 | 真实采样刷新/图表，取消采样与两实例隔离 | `tests/package.json` |
| A25 / 026-database (DATA) | auto-database：`D:/autostack/auto-database` | `apps/auto-database` | HOST；980适用模式/978；L973/L975适用库；OS054该App冻结基线 | 隔离库schema/查询/事务、坏SQL回滚与旧连接配置 | `tests/basic` |
| A26 / 027-file-manager (SYSTEM) | auto-explorer：`D:/autostack/auto-explorer` | `apps/auto-explorer` | HOST；980适用模式/978；L973/L975适用库 | 隔离目录列举/复制移动/重命名、权限拒绝保源文件 | `tests/plan023_check.py` |
| A27 / 024-charts (DATA) | auto-charts：`D:/autostack/auto-charts` | `apps/auto-charts` | HOST；980适用模式/978；L973/L975适用库；OS054该App冻结基线 | 原数据装载/系列切换/绘图，导出与坏数据恢复 | `tests/golden` |
| A28 / os-config (SYSTEM) | auto-os-config：`D:/autostack/auto-os-config` | `apps/auto-os-config/auto` | HOST；980适用模式/978；L973/L975适用库 | 隔离配置/主题/策略读写，拒绝非法值且保留原设置 | `package.json` |
| A29 / auto-scape (SYSTEM) | auto-scape：`D:/autostack/auto-scape` | `apps/auto-scape` | HOST 原生/RQ 适用格；OS077 的 native 启动与实际 pin；下载交接另用 A30 的确证服务、OS083 消费权限 | RQ 中以稳定 ID `auto-scape` 采纳、显示 Gallery、关闭回收；独立窗仍可启动。下载交接使用原 App 身份，授权内操作成功，跨主体访问拒绝 | [OS077 T-02/T-04](077-autoscape-native-app.md#8-执行步骤)、[OS083 §3](archived/083-autoscape-autosget-handoff-consumer.md#3-证据) |
| A30 / auto-get (SERVICE) | auto-get：`D:/autostack/auto-get` | `apps/auto-get` | HOST 登记的适用模式；OS082 下载服务和 OS083 交接协议；冻结现有 manifest 与实际 pin | 真实桌面启动下载中心；两个消费者并发冷启仅有一个 `downloads.fpack/1` 服务；隔离任务、凭据错配拒绝；窗口与服务重开后读回同一任务、回执与输出 | [OS082 C-01..C-04](archive/082-auto-get-explorer-desktop-integration.md#6-测试设计)、[OS083 §3](archived/083-autoscape-autosget-handoff-consumer.md#3-证据) |

测试种子仅证明已有入口，不表示覆盖上述全部oracle。各I读取原runner/README/package.json固定完整命令、隔离端口/数据与expected；缺业务断言补永久case再V。主题截图/首帧/存在进程不能代业务。auto-down区分前后端，musk只用隔离数据，不能写生产计划。缺provider能力交语言owner修复后回本批，不删业务绕过。

### ASSEMBLY：组合、MIX与候选交接

前置：HOST、A01–A30 全部 R 通过；OS054/063和980–983适用正式来源。App先review/交付成可获取commit，OS才更新目标gitlink为detached同SHA；非目标pins固定，外部repo/local也逐行记身份。双Host沿OS063原合同；MIX-05用981融合场景，MIX-06用隔离安装SDK的文件/后台/动态配置真实App，验证同PID兼容更新、坏更新保旧、关闭资源归零。986/987负责最终安装发行，本包只交候选产品结果。

收据必须含repo/commit/Plan revision、原源hash、SDK/stdlib/host/模式、完整命令与子终态、旧数据fixture、独立expected、差额；来源变化使受影响收据失效。单批不单独归档，唯一树保留至全计划完成。

> **2026-12-03 阶段清理例外（用户正式裁定）**：因已就绪批次（HOST 公共底座、A11、A07、A20）已逐批复审落主，而其余批次受上游入口/编译投影/产品依赖阻塞，且 `D:/autostack/plan-artifacts/plan-064/auto-os/build` 占用约 31+ GiB 空间，用户裁定允许本计划在 **`status: executing` 暂停态**下执行一次受控阶段清理：① 先在 `auto-os main` 提交完整恢复收据（含已交付提交、兄弟仓版本、复验命令与剩余任务恢复条件）；② 保留持久复现证据与 `auto-man-main-checkout-lock-wip.txt` 于 `D:/autostack/plan-artifacts/plan-064/preserved/`；③ 核实 `.wt/os-064/` 各工作树全部干净且零未落主提交、逐棵通过 `wt-guard.ps1` 后移除 `.wt/os-064/` 工作树组并删除可重建构建目录 `auto-os/build` 与 `auto-video/candidate`。后续上游修复每到达一项，即从主线重建同组工作树 `.wt/os-064/*` 按批恢复，无需等待 `auto-ui/103` 整包归档。

ASSEMBLY补桌面本体实证：消费980传统UI、981完整Node/融合正式来源，对同一桌面作者源/资源在AV开发运行和新A2R生成/编译的候选分别验证。普通Node桌面根及装配fixture由B-ASSEMBLY-I在本仓既有测试owner下新增，接原桌面组件/投影协议；不只开一个附带AGE窗口。真实验证桌面图标/启动器、dock/pin、通知/工作区/窗口切换、App启动/聚焦/关闭/重开、主题/配置和daemon/资源寿命；按既有功能实际分母核，不增新UX或删原功能。AV合法body更新无Cargo/rustc，A2R实际执行生成桌面逻辑、不内嵌VM解释该逻辑；错误源/错SDK拒绝，坏更新保旧、修复后同入口真实运行。

A01–A30 各自原模式、数据、业务门及适用的双 Host/direct/RQ 条件全部保留；新Node桌面例不替它们，反之全部App绿不替桌面`.at`与Node入口。OS064收据由984总闭合核并交AGE M2的M2-OS-REAL联合门；980/981不反向依赖OS064终验，OS064也不等待AGE M2/ACE M2最终标签，防阶段环。


A期候选入口：PROOF优先消费978/980正式构建的显式CandidateDir与os-desktop真实host，I固定AV/A2R启动命令/源与SDK身份。实际需要最小CLI接线时只消费982/PROOF的A接口，不等982全目标命令或B安装；不得静默启动机器旧auto/旧VM以求桌面首帧。

### T-01 A最小冻结（执行口径，2026-11-17，goal"完成计划064/A"）

授权：用户 `/goal 完成计划064/A`（/auto-plan-goal 承接）= M2-A 组 work/独立复核/有界修复/A 期合入的授权；不含 B 波、不改验收阈值/范围。B 任务保持不勾（A独立R/fold不勾整任务），唯一树保留至整包完成。

- **唯一树**：`D:/autostack/.wt/os-064/auto-os` 分支 `plan-064-dev`（§3 的 `codex/` 前缀按本仓 worktree 规约收敛为 `plan-064-dev`，树路径不变；bounded 记录）；base=main@2383d72。依赖组兄弟（detached 消费，零修改；收敛为 **980 fold#7 交付时点状态**——desktop.ps1 `--locked` 组锁一致性裁定，非 master 追新）：auto-lang@7f431bd5f、auto-ui@403c936d、auto-web@0adebc0、auto-man@11fe79c、auto-down@5af11a3。裁定记录：ui/lang 后续 master（981/983 在途）使 man/ui 锁漂移，按"消费已交交付态"回 pin；后续批次如需追新由该批具名重钉。
- **A 前置核验（已核）**：969/970/973/974/975/978 已归档交；980 MIN-A-UI 已交（B-NATIVE-I/V/R ✅，phase fold #7 落主，spec §12）。981/982/983 非 A 前置。
- **源与协议身份冻结（blake3 hex，与 provider_digest 同族；sha256 参考：Hello `7f9f79a7…`、Counter `6016eb86…`）**：Hello 字面量 `auto-ui/examples/ui/ace-hello-minimal/src/front/app.at` = `a5fcb1d19fc72950…`；Counter `auto-ui/examples/ui/ace-node-counter/src/front/app.at` = `790d6fcc52634b5a…`；provider 头 `ui980_native/1 target=x86_64-pc-windows-msvc profile=ui-native.v1`（名 `p980_ui980_native`）；车道标签 `open/apply-int/apply-bool/poll/close`；打包位 `instance*1000+slot`（实例≤4、槽<1000）；引擎仅 `av`（`parse_ace_engine` 具名拒旧名）；ui980 状态码 OK=0/UNKNOWN_HANDLE=-1/SESSION_CLOSED=-2/BAD_SLOT=-3/BAD_OP=-5/HOOKS_MISSING=-100。源解析序：`AUTO_UI_ROOT` → 组兄弟 `../auto-ui` → 主检出 `D:/autostack/auto-ui`；失配/缺源具名拒。
- **改面（A）**：`host/desktop/src/main.rs`、新模块 `host/desktop/src/ace_min.rs`、`host/desktop/Cargo.toml`（feature `ace-min` = `auto-ui-runtime/ace-bridge` + `auto-lang-ace-host`，缺省关——关=CLI 具名拒，绝不落旧 VM）、`scripts/desktop.ps1`（`-ExtraArgs` 透传给 iced 轨）。`apps.manifest` 与生产 gitlink 不动（A）。
- **候选注册（B-PROOF-I 冻结）**：既有候选注册表=os-desktop 内冻结常量（非生产 manifest）：`ace.hello.min`→Hello 源、`ace.counter.min`→Counter 源；稳定 id 唯一、source+sha256+engine+provider+instances 逐项冻结；load 时逐项核对，错项具名拒（缺源/错 hash/错 engine/错 provider 不 launch）。
- **宿主会话链（B-HOST-I）**：读源→hash 核→`ensure_ui980_provider`（SDK 身份）→`NodeDesktopBridge::load`（Schema/verify）→`open`（真 FFI）→`install_bridge`→`run_app::<AceNodeDesktopWindow>`（真 Iced 窗/真输入/tick 受控）→关窗后回收观察（closed/stale_rejected/late_dropped/queue 排空）→证据 JSON。拒绝腿：错车道标签（BAD_OP）/错句柄（UNKNOWN_HANDLE）/过期 session（SESSION_CLOSED）/provider 撤权（revoke→拒→readmit→恢复），全部零 UI 效果后原入口恢复；全链无旧 VM 调用（no-fallback 结构性成立）。
- **命令与判据**：`cargo test -p os-desktop`（逻辑层：注册表冻结/错 engine/缺源/错 hash 拒，≤10s/例）；`cargo test -p os-desktop --features ace-min`（桥层：counter 0→1→0→0、两实例 2:1、close/reopen late/stale、错标签/错句柄/撤权零效果+恢复、hello 静面）；`AUTO_OS_ACE_MIN_E2E=1`+预备 provider→真窗 e2e（frames_rendered≥1）；V-OS-A-MIN 正式腿=真 ui-desktop 经 `desktop.ps1 -CandidateDir -ExtraArgs --ace-min … --ace-evidence <scope>/vos-a-min.json` 跑通激活/计数/两实例/关闭回收/错协议恢复并留证据。e2e 门档沿 980 r11 口径（交互档环境门控）。

### PROOF：A最小宿主见证、B完整业务旅程（新增未实施）

最小前置：HOST的MIN-A-OS接面、L969/L970/L978与980/NATIVE MIN-A-UI及实际使用的库；不要求980/RUST、完整LANGUAGE/PARITY或Notes/Clock全迁移。原完整PROOF旅程在B-OS按上述A12/A15/ASSEMBLY承接。实际改面：`D:/autostack/auto-os/shell/shell.at`；`D:/autostack/auto-os/host/desktop/src/main.rs`；`D:/autostack/auto-notes`；`D:/autostack/auto-clock`（均核存在）；永久ACE fixture由B-PROOF-I在原owner建立，临时材料仍归本Plan的plan-artifacts scope，不新增第二runner/语义实现。

I：A从980最小Node见证经真实OS启动/注册/activate/窗口链建立隔离AV候选；原shell与Notes/Clock源的完整输入/保存重开/计时/两App和AV/A2R旅程迁三波后HOST B、A12/A15与ASSEMBLY；不更新28App gitlink或机器默认，不冒单App全业务。
V：便笺文本原样保存重开，计时器按确定调度推进，窗口/store/任务不串，关闭资源归零；缺源/错协议拒绝；真实桌面不以空host通过。
R：独立核普通源→新producer→真实consumer、原expected/资源/退出及source/SDK身份；本批只关闭RG-A义务，不冒全部产品迁移。

### 具体输入、类型/代码设计与旧用例映射（2026-11-12，r5当前）

**具体输入与期望。** 原件[auto-os/shell/desktop.at](../../shell/desktop.at)（下列节选L28–L75；完整源/模块/资源闭包仍是验收输入，不把截断程序当可运行fixture）：

```auto
widget DesktopSurface {
    msg {
        Init,
        ActivateApp(str),
        IconMenu(str),
        // PLAN-012 W5：拖拽态机（press-press 两段式——onclick 即 iced
        // press；按下拾起 → 按到目标卡落下交换；按回原卡 = 取消）。
        IconPress(str),
        BlankPress, BlankDrop,
        MenuOpen,
        MenuRemove,
        MenuWallpaper,
        // PLAN-526 T10：空白处右键（mouse-area oncontextmenu——布局件
        // 右键臂缺位的替代挂点；菜单态本地门控，IconMenu 同型）。
        BlankMenu,
        // PLAN-019 v1.7：壁纸 picker（栅格点选即应用 / 预览二级态 /
        // 浏览换目录 / 关闭——语义全宿主收口，本面零分支）。
        PickerApply(str),
        // PLAN-035 T-11：桌面右键菜单「桌面小组件」开关（dashboard_toggle
        // v1.8 词面；可见性判据 = 宿主投影 __wm_dashboard）。
        ToggleDashboardBlank,
        PickerPreview(str),
        PickerBack,
        PickerNav(str),
        PickerBrowse,
        PickerDismiss,
        // PLAN-014 W-05'：空白菜单「恢复默认图标」（清 hidden 单源 +
        // refresh_desktop_icons 即时重注入）。
        ResetIconsBlank,
        // PLAN-014 W-02：总线写单点（同 shell.at SendCmd——追加语义，
        // 同排空周期多命令不互相覆盖）。
        SendCmd(str)
    }

    model {
        var __desktop_cmd str = ""
        var __desktop_bg str = ""
        var __desktop_icons = []
        var __desktop_hidden str = ""
        // PLAN-012 W5：格子化图标表（宿主注入——拖拽换位渲染面 + 平行
        // 字符串列表供 handler 下标读，B12 规避）。
        var __desktop_cells = []
        var __desktop_cell_ids = []
        var __desktop_cell_cs = []
        var __desktop_cell_rs = []
        var menu_id str = ""
        // PLAN-012 W5：拖拽态（按下拾起的图标 id；"" = 无拖拽）。
        var drag_id str = ""
```

本包所需独立结果：桌面activate同原应用id，Notes编辑保存重开数据一致、Clock倒计时不因多view倍速；真实桌面窗口/通知/workspace/配置/direct/RQ与AV/A2R均按原支持格核。 本轮未运行；这些断言是实施目标，不是已观察PASS。

**类型/代码设计。** 原shell/desktop与各App普通Auto源/旧数据→公共ACE/980/981→双host/实际桌面组件→独立真实业务/输入/数据→ASSEMBLY汇合。沿已有owner扩展，不因下面的名字另建平行模型/执行器。字段草图为拟设计，不是现存API或可编译声明；等价复用当前类型允许在原有界决定任务冻结，不能改变字段所表达的不变量：

```rust
// Proposed semantic fields; not existing/compiled API.
struct DesktopRuntimeBinding { shell_source: SourceIdentity, host: HostIdentity, app_registry: AppRegistry, engine: EngineIdentity }
struct AppMigrationReceipt { app: AppIdentity, mode: HostMode, original_data: FixtureIdentity, operations: ObservationSet, sources: SourceClosure }
```

| 实际代码owner | 本包具体职责与改面 |
|---|---|
| [auto-os/host/desktop/src](../../host/desktop/src) | 本仓独占桌面/窗口/启动/系统接线 |
| [auto-os/shell/desktop.at](../../shell/desktop.at) | 真实桌面pack/通知/图标协议源 |
| [auto-os/apps.manifest](../../apps.manifest) | 注册分母快照，新增consumer需补而非排除 |

**状态、错误与资源。** 缺app/新consumer、错gitlink/source/ABI、旧VM fallback、posted事件冒native、空桌面/进程存在冒业务均拒；未知原生格不填PASS。 HOST+PROOF属A，28App/ASSEMBLY按M2A-08后B；工作区/window/App/store/mount分别owner，双Host和普通Node根保完整；每App原数据/回滚/关闭资源不减。 沿原数值宽度/长度字符串/平台适用性/受管预算，不从Rust/C默认行为猜Auto语义，不以timeout/缺工具冒语言反例。

**旧输入到新检查的映射。**

| 原源码/测试/研究来源 | 保留的公开义务与新ACE验证 | 原期望/证据形态与读取身份 | 新ACE检查映射与原owner任务 |
|---|---|---|---|
| [auto-os/shell/desktop.at](../../shell/desktop.at) | 原桌面pack与普通Node桌面根新增consumer要同时验 | 无邻接expected；沿原loader/合同核，不补假绿；SHA256前16 `376b156d4f458699` | 拟ace.m2.p64.source01：desktop-av/desktop-a2r及原direct/RQ格；负控/资源见V-DETAIL-02/03；原任务 B-HOST-I/B-HOST-V/B-PROOF-I/B-PROOF-V/B-ASSEMBLY-I/B-ASSEMBLY-V |
| [auto-notes/src/front/app.at](../../../auto-notes/src/front/app.at) | 独立clone真实Notes源/持久数据，不把子模块目录当开发树 | 无邻接expected；沿原loader/合同核，不补假绿；SHA256前16 `19f2c7af0e39a66a` | 拟ace.m2.p64.source02：desktop-av/desktop-a2r及原direct/RQ格；负控/资源见V-DETAIL-02/03；原任务 B-HOST-I/B-HOST-V/B-PROOF-I/B-PROOF-V/B-ASSEMBLY-I/B-ASSEMBLY-V |
| [auto-clock/src/front/app.at](../../../auto-clock/src/front/app.at) | 真实clock/多view/计时 | 无邻接expected；沿原loader/合同核，不补假绿；SHA256前16 `84388e5a481552ca` | 拟ace.m2.p64.source03：desktop-av/desktop-a2r及原direct/RQ格；负控/资源见V-DETAIL-02/03；原任务 B-HOST-I/B-HOST-V/B-PROOF-I/B-PROOF-V/B-ASSEMBLY-I/B-ASSEMBLY-V |
| [auto-ui/crates/auto-ui-runtime/tests/desktop_behavior.rs](../../../auto-ui/crates/auto-ui-runtime/tests/desktop_behavior.rs) | 现桌面/宿主协议与行为 | Rust断言来源，具体test/check由原测试模块核；SHA256前16 `3eac91d0d5e221c4` | 原具名test/check或合同规则→V-DETAIL-01..04对应断言；T-01冻结完整ID，不当独立可运行源；原任务 B-HOST-I/B-HOST-V/B-PROOF-I/B-PROOF-V/B-ASSEMBLY-I/B-ASSEMBLY-V |

上表拟ID为可追踪规划键，尚未注册/执行；已有同义case/check优先复用并绑定，不重复累计；原支持域外的新语义先具名裁定。直接复用旧源码/公开行为断言与有效独立expected；旧VM opcode/对象布局、旧A2R生成全文金样保留给旧实现，不照搬为新后端唯一语义oracle。错误期望、空expected、仅parse/emit、句柄/内部显示编码分别登记；已知旧bug与规范冲突具名裁定，不能静默改expected或将全旧行为当新规范。表中hash为本轮读取快照（同轮修订的Plan按最终revision再核），不是永久固定接口；表为已核代表/已有研究入口，不是覆盖上限；沿原完整分母逐条映射，不以几份例子关闭本包全部原义务。

未来永久用例沿现TestCase/ACE worker或当地既有测试owner补充；语言侧可在`crates/auto-lang/test/cases/ace-m2/`以本Plan具名子目录承载，UI/Man/Web/OS真实消费者仍在对应仓既有tests/fixture，不能语言fixture代产品。准确新文件/命令由下列有界决定任务登记，当前不生成源码/测试资产、不另建runner/checker。

**原任务内的决定和交接。** T-01把每个B-A01..28映射实际独立clone/manifest id/source/原功能数据/命令/oracle/模式，新发现consumer交本owner；场景不是语言测试替身，不重复984生态实施。 必须补齐旧case/test/check ID＋source/hash＋原断言/期望种类→新case/后端/独立oracle→原任务/AC/组合owner；已定部分按本节执行，只有具名未决交原有界决定任务，不再把全部设计留空。不存在等价旧用例的目标/安装/可信来源/性能不变量明确标“无旧同形”，复用现机制并补区分性正反控，不伪造旧覆盖。

本节由原`T-01`冻结来源/未决，`B-HOST-I`、`B-HOST-V`、`B-PROOF-I`、`B-PROOF-V`、`B-ASSEMBLY-I`、`B-ASSEMBLY-V`按各自原owner_stage接实现/验证（纯分析包只审计），对应AC-BASE/AC-HOST/AC-ASSEMBLY/AC-SHELL-AGE/AC-PHASE；原review/merge任务分别核结论与正式落地，不能用规划检查提前勾选。范围外能力回原owner，真实新增依赖须改DAG，不补假的整包反向等待。

### 规范增量

| delta_id | add/modify/retire | docs/specs target | before/after rule | rationale | acceptance IDs |
|---|---|---|---|---|---|
| SD-01 | add | docs/specs/shell/ace-desktop-and-app-compatibility.md | 无ACE组合事实→已验host/桌面`.at`及Node根/App/数据/模式/AV与A2R来源 | OS唯一领域知识 | AC-HOST、AC-A01..A30、AC-ASSEMBLY、AC-SHELL-AGE |
| SD-02 | modify | docs/specs/shell/desktop-app-launch.md | 旧物理owner/VM执行→UI owner/ACE dispatch，保launch语义 | 名字不等实现 | AC-HOST |
| SD-03 | modify | docs/specs/apps/independent-repositories.md | 原组合→已review固定来源与结果 | 不自动升级 | AC-ASSEMBLY/AC-CLOSE |
| SD-PHASE | add | `docs/specs/shell/ace-desktop-and-app-compatibility.md`（沿原owner；仅实际交付后沉淀） | 单一M2口径→已验A/B能力/consumer及来源与旧新义务映射；未交B保持pending | 阶段不减原范围 | AC-PHASE/AC-A-PROOF |


| SD-DETAIL | add | `docs/specs/shell/ace-desktop-and-app-compatibility.md`（沿原owner，交付后沉淀） | 仅范围→实际已验输入/类型/状态/旧新check映射与限制 | 不以旧emit/规划代能力 | AC-BASE/AC-HOST/AC-ASSEMBLY/AC-SHELL-AGE/AC-PHASE |
| delta_id | add/modify/retire | target | before/after rule | rationale | acceptance IDs |
|---|---|---|---|---|---|
| SD-OS-WAVES | modify | docs/specs/shell/ace-desktop-and-app-compatibility.md及desktop-app-launch.md（交付后） | A全Notes/Clock AV-A2R→A最小真实Node OS宿主；完整桌面/App在三UI波后，三端公共能力与App模式分账 | 用户本轮三波与A最小出口裁定 | AC-OS-WAVES、AC-PHASE |

## 6. 测试设计

### 阶段适用验证（新增合同、未执行）

| Case | AC | 入口 | 独立判据 |
|---|---|---|---|
| V-PHASE | AC-PHASE | 各批V/I与原最终work验证及本包原固定组/真实owner入口，按§5阶段表选取 | 该阶段原required义务与新check逐行可追溯；普通源/独立expected、适用后端/平台/错误/资源真实执行；A仅RG指定产品，B全范围。删行/错producer/零选择/缺工具不能过；B-pending不改NA。 |


全部未执行。cwd=OS专属树，roots=冻结owner来源。scope=D:/autostack/plan-artifacts/plan-064/auto-os/，开工登记owner/用途/在途；外置target/安装/数据/截图按App放scope，普通构建留专属树，不散落。

| Case | AC | 入口与独立结果 |
|---|---|---|
| V-HOST | AC-HOST | `cargo test -p os-desktop`；`pwsh -File scripts/desktop.ps1 -Track iced -DryRun -LangRoot <lang> -UiRoot <ui> -ManRoot <man> -BuildRoot <scope>/build`，Vue换Track。DryRun仅验来源，正式去DryRun完成两App操作；候选腿用`-CandidateDir <scope>/candidate`。 |
| V-A01..A28 | AC-A01..A28 | 行内种子+I新增永久反例，V记录冻结命令与真实桌面操作；原源/旧数据对独立expected，Vue/原生/生成/RQ原支持格分别结果。 |
| V-A29 | AC-A29 | 以隔离 RQ 桌面按 OS077 T-04 经实际注册表调用 `DesktopSession::launch_app`。核 `auto-scape` 的 v2 Gallery 帧、Close 后子进程退出及独立窗对照。复用 OS083 交接入口，在同一实际 App 身份下按权限完成准备、确认、查询或放弃。凭据主体不符时拒绝且任务列表不变。 |
| V-A30 | AC-A30 | 重放 OS082 C-01..C-04 的桌面、Explorer 和下载中心原入口，并接 OS083 的 AutoScape 原生交接。以隔离 data root、实际 gitlink 和已核候选，验一个 listener、跨主体拒绝、任务 ID 与回执持久化、重启恢复和最终字节。用 `pwsh -File scripts/check-app-submodules.ps1 -OsRoot <candidate>` 核组合来源。 |
| V-COMBINE | AC-ASSEMBLY | `pwsh -File scripts/check-app-submodules.ps1 -OsRoot <candidate>`及`-SelfTest`；candidate全部子模块初始化，外部/local身份另核。健康门不能代业务。 |
| V-MIX | AC-ASSEMBLY | 执行981/MIX-05及Design55/MIX-06原场景，scope仓外候选manifest同源、旧新代隔离、坏更新保旧、资源归零。 |
| V-NEG | AC-ASSEMBLY | 缺一个App来源、错SDK/协议、旧dispatch残留、坏gitlink各负控红，邻近完整候选绿。 |
| V-SHELL-AGE | AC-SHELL-AGE | B-ASSEMBLY-I建普通Node桌面根/原pack同源fixture与命令，V消费980/981/978正式接口，经现有desktop候选入口真实AV和A2R编译运行；核图标/launcher/dock/pin/通知/工作区/窗口、双App/主题/旧配置/daemon/资源、改源新结果及失败修复；独立状态/事件/画面oracle，原数据不变。dispatch无旧VM fallback，A2R桌面业务本身实际执行生成代码；各App仍按原声明使用ACE AV/编译形态，不要求所有App强改同模式。DryRun/空桌面/附加小窗/进程存在不通过；窗口/GPU错峰，缺条件pending。 |

语言无改动不跑lang cargo；共享IR/执行改动由owner跑完整受影响固定组交收据。AGE只受影响文件/case，窗口/GPU单实例；不重跑全AG。发现/执行/排除、准备/运行/清理/总时与子终态分列，缺环境/首次红/timeout不能PASS。


### A期PROOF验证（本轮未运行）

| Case | AC | 实际/拟补入口 | 独立oracle |
|---|---|---|---|
| V-A-PROOF | AC-A-PROOF | A为V-OS-A-MIN：原os-desktop与真实desktop.ps1候选启动入口，隔离Node Hello/Counter经AV真实输入/激活/关闭；后端参数由I核实 | 原Notes保存重开/Clock计时/双Host/AV-A2R旅程原oracle保留并在B-OS A15/A12/HOST/ASSEMBLY关闭；DryRun/空host不能通过A本身 |

### 本轮细化的可区分验证（拟实施；纯分析包只核推理/来源）

| Case ID | AC/原任务 | 输入→入口→独立关闭oracle | 边界/错误近邻 |
|---|---|---|---|
| V-DETAIL-01 | AC-BASE/AC-HOST/AC-ASSEMBLY/AC-SHELL-AGE/AC-PHASE；B-HOST-I/B-HOST-V/B-PROOF-I/B-PROOF-V/B-ASSEMBLY-I/B-ASSEMBLY-V | 桌面activate同原应用id，Notes编辑保存重开数据一致、Clock倒计时不因多view倍速；真实桌面窗口/通知/workspace/配置/direct/RQ与AV/A2R均按原支持格核。 | 按上述原完整输入/真实consumer验证；原旧检查继续保留，未运行不PASS |
| V-DETAIL-02 | AC-BASE/AC-HOST/AC-ASSEMBLY/AC-SHELL-AGE/AC-PHASE；B-HOST-I/B-HOST-V/B-PROOF-I/B-PROOF-V/B-ASSEMBLY-I/B-ASSEMBLY-V | 缺app/新consumer、错gitlink/source/ABI、旧VM fallback、posted事件冒native、空桌面/进程存在冒业务均拒；未知原生格不填PASS。 | 配合法相邻输入；infra/timeout/缺工具不充语言负例 |
| V-DETAIL-03 | AC-BASE/AC-HOST/AC-ASSEMBLY/AC-SHELL-AGE/AC-PHASE；B-HOST-I/B-HOST-V/B-PROOF-I/B-PROOF-V/B-ASSEMBLY-I/B-ASSEMBLY-V | HOST+PROOF属A，28App/ASSEMBLY按M2A-08后B；工作区/window/App/store/mount分别owner，双Host和普通Node根保完整；每App原数据/回滚/关闭资源不减。 | 源/ABI/target/配置变化按实际读取失效；失败与修复/关闭各观察，不自报布尔 |
| V-DETAIL-04 | AC-BASE/AC-HOST/AC-ASSEMBLY/AC-SHELL-AGE/AC-PHASE；B-HOST-I/B-HOST-V/B-PROOF-I/B-PROOF-V/B-ASSEMBLY-I/B-ASSEMBLY-V | 按本节旧新表逐原case/check与完整分母对账；新后端/新不变量有独立oracle及原件/来源 | 删必需检查、错candidate/source或仅emit时必须被发现；该包非运行职责不得冒产品PASS |

真实入口沿本Plan原§6/当地owner命令，原固定组/平台/ignore/正式性能/AG定向规则不变；新增fixture只由原实施任务建立。发现/执行/原条件排除、准备/运行/清理、首次红/重放与缺证分列。新表不代原case/check、不新增任务号、不让原review/merge阶段提前通过。

### A最小/B-OS迁交验证（拟议，未运行）

| V / 原owner | 输入与关闭谓词 |
|---|---|
| V-OS-A-MIN / HOST、PROOF I/V/R A部分 | 从真实desktop候选入口加载正式980最小Node源/SDK，激活/点击计数/两实例/关闭与错协议恢复；独立值/实例/任务回收，AV真正dispatch且无旧fallback。仅DryRun/空host/硬编码Rust窗红；A2R/W2/W3/App全量pending不阻这个A最小。 |
| V-OS-WAVE-ENTRY / HOST B部分、各App I | 按 §5 接三波正式签发范围内的 UI/Widgets 源、后端与 ABI，逐行登记已通过、合同排除、转出与后续补证。错源、漏签发波或以 AXR0 冒 W3 必须拒绝。真实桌面 guest、各 App 声明模式与实际所需端口分别冻结，未通过的实际适用格继续待验。 |
| V-OS-WAVE-FINAL / ASSEMBLY I/V/R | 三波后的真实shell/Node桌面根三端、A01..A30 及后续登记增量各声明模式/旧数据/独立操作、双Host/daemon/错误/关闭；Notes/Clock原V-A-PROOF完整旅程迁此及A12/A15。删App/模式/AC域、旧VM回退或拿UI截图代OS业务须红。 |

V-A-PROOF/AC-A-PROOF旧文字保留其完整业务oracle，但当前A仅V-OS-A-MIN；其Notes/Clock/完整桌面部分由上表具名原任务在B关闭，不能遗漏，也不让其反卡A。未来原B-PROOF-I核scripts/desktop.ps1与candidate注册接口真实参数，拟见证App由该任务创建；已有cargo test -p os-desktop与desktop.ps1真实非DryRun入口复用。新source/后端case未实施；Windows不跑Linux/WSL，真实平台/窗口单实例与原条件保持。

## 7. 验收标准

| ID | owner_stage | 可观察标准 | 对应任务 |
|---|---|---|---|
| AC-BASE | work | 28项及959增量/原模式/旧数据/真实owner来源/原门完整 | T-01 |
| AC-HOST | work | §5 HOST与V-HOST全过，无旧执行回退/主检出误读 | B-HOST-I/V |
| AC-A01 | work | kanban共同生命周期及新建/移动卡片、列顺序、刷新与旧数据重开；原模式/数据保持，ACE身份可证 | B-A01-I/V |
| AC-A02 | work | auto-musk共同生命周期及隔离daemon读取真实计划、修改隔离记录后重开，不改生产任务；原模式/数据保持，ACE身份可证 | B-A02-I/V |
| AC-A03 | work | jade-garden共同生命周期及文章/集合读写、真实后端错误与重连、关闭daemon回收；原模式/数据保持，ACE身份可证 | B-A03-I/V |
| AC-A04 | work | auto-term共同生命周期及PTY输入输出、中文/resize、双终端隔离与关闭子进程；原模式/数据保持，ACE身份可证 | B-A04-I/V |
| AC-A05 | work | 037-klondike共同生命周期及固定牌局发牌/合法非法移动、撤销重启，牌面/得分独立oracle；原模式/数据保持，ACE身份可证 | B-A05-I/V |
| AC-A06 | work | 036-tetris共同生命周期及固定序列移动/旋转/消行、真实键盘焦点与停止tick；原模式/数据保持，ACE身份可证 | B-A06-I/V |
| AC-A07 | work | 038-minesweeper共同生命周期及固定雷盘揭开/标记/胜负/重开，坏动作不改变棋盘；原模式/数据保持，ACE身份可证 | B-A07-I/V |
| AC-A08 | work | 028-launcher共同生命周期及搜索/点选真实App、稳定ID单实例与失败启动恢复；原模式/数据保持，ACE身份可证 | B-A08-I/V |
| AC-A09 | work | 039-syslog共同生命周期及日志订阅/过滤/滚动、断流重连与窗口关闭取消；原模式/数据保持，ACE身份可证 | B-A09-I/V |
| AC-A10 | work | jade-edit共同生命周期及打开/编辑/保存/草稿恢复，坏保存保旧文件，多文档隔离；原模式/数据保持，ACE身份可证 | B-A10-I/V |
| AC-A11 | work | 011-calculator共同生命周期及输入/优先级/清除/错误恢复，数值精度按原oracle；原模式/数据保持，ACE身份可证 | B-A11-I/V |
| AC-A12 | work | 012-clock共同生命周期及时间/计时启动暂停恢复，关闭窗口释放timer；原模式/数据保持，ACE身份可证 | B-A12-I/V |
| AC-A13 | work | 013-todo共同生命周期及增改完成/删除、筛选与旧任务持久化重开；原模式/数据保持，ACE身份可证 | B-A13-I/V |
| AC-A14 | work | 014-weather共同生命周期及地点查询、真实HTTP失败重试与late响应隔离；原模式/数据保持，ACE身份可证 | B-A14-I/V |
| AC-A15 | work | 015-notes共同生命周期及编辑/搜索/保存/重开，旧便笺可读、坏写保旧；原模式/数据保持，ACE身份可证 | B-A15-I/V |
| AC-A16 | work | 016-calendar共同生命周期及跨月/闰日、事件增改删除与持久化恢复；原模式/数据保持，ACE身份可证 | B-A16-I/V |
| AC-A17 | work | 017-chat共同生命周期及双会话消息/重连/旧历史，断线和关闭后late消息隔离；原模式/数据保持，ACE身份可证 | B-A17-I/V |
| AC-A18 | work | 018-book-reader共同生命周期及EPUB装载/翻页/目录/批注保存重开、坏书恢复；原模式/数据保持，ACE身份可证 | B-A18-I/V |
| AC-A19 | work | 023-realworld共同生命周期及真实文章读写/转义/评论原支持格，会话与失败事务；原模式/数据保持，ACE身份可证 | B-A19-I/V |
| AC-A20 | work | 030-video-player共同生命周期及真实媒体播放/暂停/seek/结束、关闭释放解码和音频资源；原模式/数据保持，ACE身份可证 | B-A20-I/V |
| AC-A21 | work | 020-music-player共同生命周期及播放/暂停/切曲/seek，列表恢复与关闭音频资源；原模式/数据保持，ACE身份可证 | B-A21-I/V |
| AC-A22 | work | 029-photo-gallery共同生命周期及目录图片装载/切换/缩放、坏图恢复与旧主题数据；原模式/数据保持，ACE身份可证 | B-A22-I/V |
| AC-A23 | work | 031-paint共同生命周期及绘制/撤销/保存重开，独立像素oracle与坏保存保旧；原模式/数据保持，ACE身份可证 | B-A23-I/V |
| AC-A24 | work | 025-sys-monitor共同生命周期及真实采样刷新/图表，取消采样与两实例隔离；原模式/数据保持，ACE身份可证 | B-A24-I/V |
| AC-A25 | work | 026-database共同生命周期及隔离库schema/查询/事务、坏SQL回滚与旧连接配置；原模式/数据保持，ACE身份可证 | B-A25-I/V |
| AC-A26 | work | 027-file-manager共同生命周期及隔离目录列举/复制移动/重命名、权限拒绝保源文件；原模式/数据保持，ACE身份可证 | B-A26-I/V |
| AC-A27 | work | 024-charts共同生命周期及原数据装载/系列切换/绘图，导出与坏数据恢复；原模式/数据保持，ACE身份可证 | B-A27-I/V |
| AC-A28 | work | os-config共同生命周期及隔离配置/主题/策略读写，拒绝非法值且保留原设置；原模式/数据保持，ACE身份可证 | B-A28-I/V |
| AC-A29 | work | AutoScape 真实 RQ 注册、Gallery 帧、关闭回收与独立启动通过。原生下载交接保留主体与权限约束，错误凭据不提交任务。 | B-A29-I/V；V-A29 |
| AC-A30 | work | AutoGet 真实桌面冷启与双消费者共享单下载服务，任务与回执重开可读。错误主体被拒绝，旧数据与现有适用模式保持。 | B-A30-I/V；V-A30 |
| AC-ASSEMBLY | work | 全候选来源固定、隔离/双Host/MIX/负控齐，unknown零 | B-ASSEMBLY-I/V |
| AC-SHELL-AGE | work | 桌面本体`.at`及普通AGE Node根在ACE AV与A2R编译候选真实承载桌面业务/原功能；与 A01–A30 组合、启动/焦点/窗口/主题/旧数据/资源/恢复正确，来源/协议/运行模式可核，无旧引擎fallback；新Node入口不要求原App源码全部改写 | B-ASSEMBLY-I/V；V-SHELL-AGE及原HOST/App/ASSEMBLY结果 |
| AC-REVIEW | review | 每批及全包独立核AC/差额/反例/健康/Spec，无遗漏 | 各R/T-05 |
| AC-CLOSE | merge | owner正式交付、Spec/归档/清理与组合来源齐 | T-06/07 |
| AC-A-PROOF | work | A只MIN-A-OS真实启动/激活/窗口链的Node见证/双实例/关闭/错协议；原便笺保存重开、计时隔离及全部业务模式在B-OS具名原任务关闭 | B-PROOF-I/V/R的A部分＋V-OS-A-MIN；完整余量A12/A15/HOST B/ASSEMBLY |
| AC-PHASE | work | §5任务阶段/实际前置及原义务→新检查/独立oracle映射齐；对应阶段required闭合，B开工已核A正式收据，无scope缩减 | V-PHASE、各批V/I与原最终work验证；原独立review复核 |

| ID | owner_stage | 标准 | 核验 |
|---|---|---|---|
| AC-OS-WAVES | work | A的真实OS最小Node见证正式可交；三波后原Notes/Clock/完整桌面/登记App、双Host/数据/资源/模式原义务逐行在A12/A15/HOST/ASSEMBLY关闭；不以UI波通过冒OS已迁 | V-OS-A-MIN/WAVE-ENTRY/FINAL，原R与T-05独立final |

## 8. 执行步骤

当前共 103 任务，103 项完成。若当前 harness 有原生 TODO 工具，开工时登记下列任务 ID。下面是唯一当前执行清单；原ID/AC保留。任务按A/B分组，组内按§5实际前置选择就绪任务，不把行号当依赖。完整Plan只有原终态归档，A部分完成不清唯一树。

### M2-A：能力与必要真实验证

- [x] **T-01｜M2-A准备｜owner_stage: work｜AC-BASE**：先核§5的A最小前置、真实owner/源/接口/命令及本包实施授权，冻结A能力或具名PROOF；B部分只登记原输入/oracle与缺口，正式实现须M2A-08及其批次前置，不把整包最终depends_on当A开工前置。 [✅ 2026-11-17 A最小冻结落§5「T-01 A最小冻结」块：前置已交核验（969/970/973/974/975/978 归档、980 MIN-A-UI 落主）、源/协议身份 sha256 冻结、候选注册表/宿主链/命令判据齐；B 登记维持§5 原表+三波前置，无新增缺口]

- [x] **B-HOST-I｜M2-A最小/B-OS完整｜owner_stage: work｜AC-HOST**：在§5宿主文件接新公开接口、版本拒绝及双App永久反例。 本轮A仅MIN-A-OS/V-OS-A-MIN，原Notes/Clock全旅程与完整桌面/模式按具名迁交表在B-OS关闭；A独立R/fold不勾整任务，不等图形A2R。

- [x] **B-HOST-V｜M2-A最小/B-OS完整｜owner_stage: work｜AC-HOST**：执行V-HOST真实腿，记录dispatch/资源/来源。 本轮A仅MIN-A-OS/V-OS-A-MIN，原Notes/Clock全旅程与完整桌面/模式按具名迁交表在B-OS关闭；A独立R/fold不勾整任务，不等图形A2R。

- [x] **B-HOST-R｜M2-A最小/B-OS完整｜owner_stage: review｜AC-REVIEW**：停写独立核host边界/双App oracle，不冒全产品通过。 本轮A仅MIN-A-OS/V-OS-A-MIN，原Notes/Clock全旅程与完整桌面/模式按具名迁交表在B-OS关闭；A独立R/fold不勾整任务，不等图形A2R。

- [x] **B-PROOF-I｜M2-A最小/B-OS完整｜owner_stage: work｜AC-A-PROOF**：在真实OS候选启动/注册/激活/窗口服务接980 MIN-A Node Hello/Counter源，创建隔离测试App ID与永久V-OS-A-MIN/命令；不改生产manifest/gitlink。原Notes/Clock/完整shell/AV-A2R旅程由B-OS A15/A12/HOST/ASSEMBLY承接，原oracle保留。

- [x] **B-PROOF-V｜M2-A最小/B-OS完整｜owner_stage: work｜AC-A-PROOF**：A只实跑V-OS-A-MIN：真实AV输入/计数/激活/双实例/关闭/错协议恢复与source/SDK/host身份；不是空host/DryRun。完整原V-A-PROOF业务在三波后的B-OS具名任务核，不等待其结果才交A。

- [x] **B-PROOF-R｜M2-A最小/B-OS完整｜owner_stage: review｜AC-A-PROOF**：同树停写独立核A最小真实宿主/typed窗口与迁交账，正式fold交IF-OS064-A-MIN给985/A；不提前勾本任务完整B余量/整包，也不签Notes/Clock/全桌面迁移。

A交接：本组work/原正反例齐→独立复核相应A切片→按owner流程正式合入并绑定source/SDK/接口/实际结果→985/A消费。若本包还有B，不提前勾全包review/归档；同树保留/resync。

### M2-B：全产品接管与完整收口

本组HOST完整余量、各App和ASSEMBLY的产品实施按 §5 核对已签 M2A-08 和三波收据的正式来源，开工时验证实际选取的候选、源和 ABI，再核各 App 精确服务/库输入。先做 B-HOST-I，再按各批实际宿主与服务前置分组。B-HOST-I 的 auto-ui 侧改动按 §5 HOST 的 r8 扩面执行，与 OS 侧同一提交批、同批评审；auto-ui 组树须无他人写入。

所有本组实现任务先核M2A-08已合入收据，再核本批§5前置；只读准备不充B执行结果。A接口变化须回能力owner修复并定向更新A收据，不静默沿用旧证据。

- [x] **B-A01-I｜M2-B｜owner_stage: work｜AC-A01**：在`D:/autostack/auto-kanban`迁移kanban工具/执行/配置接线；从`tests/run.mjs`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A01-V｜M2-B｜owner_stage: work｜AC-A01**：执行V-A01原支持格：新建/移动卡片、列顺序、刷新与旧数据重开及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A01-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A02-I｜M2-B｜owner_stage: work｜AC-A02**：在`D:/autostack/auto-musk`迁移auto-musk工具/执行/配置接线；从`tests/musk-ui-smoke.sh`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A02-V｜M2-B｜owner_stage: work｜AC-A02**：执行V-A02原支持格：隔离daemon读取真实计划、修改隔离记录后重开，不改生产任务及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A02-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A03-I｜M2-B｜owner_stage: work｜AC-A03**：在`D:/autostack/auto-down`迁移jade-garden工具/执行/配置接线；从`jade-garden`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A03-V｜M2-B｜owner_stage: work｜AC-A03**：执行V-A03原支持格：文章/集合读写、真实后端错误与重连、关闭daemon回收及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A03-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A04-I｜M2-B｜owner_stage: work｜AC-A04**：在`D:/autostack/auto-term`迁移auto-term工具/执行/配置接线；从`拟补永久产品回归（本轮未创建）`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A04-V｜M2-B｜owner_stage: work｜AC-A04**：执行V-A04原支持格：PTY输入输出、中文/resize、双终端隔离与关闭子进程及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A04-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A05-I｜M2-B｜owner_stage: work｜AC-A05**：在`D:/autostack/auto-solitaire`迁移037-klondike工具/执行/配置接线；从`tests/rules_golden.cjs`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A05-V｜M2-B｜owner_stage: work｜AC-A05**：执行V-A05原支持格：固定牌局发牌/合法非法移动、撤销重启，牌面/得分独立oracle及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A05-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A06-I｜M2-B｜owner_stage: work｜AC-A06**：在`D:/autostack/auto-tetris`迁移036-tetris工具/执行/配置接线；从`tests/gallery_contract.py`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A06-V｜M2-B｜owner_stage: work｜AC-A06**：执行V-A06原支持格：固定序列移动/旋转/消行、真实键盘焦点与停止tick及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A06-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A07-I｜M2-B｜owner_stage: work｜AC-A07**：在`D:/autostack/auto-minesweeper`迁移038-minesweeper工具/执行/配置接线；从`tests/rust_smoke.py`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。 [✅ 2026-12-02 `auto-minesweeper@d73328b`（`src/front/**` 与 `pac.at` 零改动；新增永久 ACE 套件 `tests/ace_acceptance.py` 9 例与 `README.md` 固定命令）]

- [x] **B-A07-V｜M2-B｜owner_stage: work｜AC-A07**：执行V-A07原支持格：固定雷盘揭开/标记/胜负/重开，坏动作不改变棋盘及共同生命周期；核source/SDK/expected/资源/子终态。 [✅ 2026-12-02 9/9 全绿（0.069s–3.108s，总 22.48s，全 `<=10s`）：覆盖初始 9×9/10、首次安全格泛洪、插旗/撤旗与三类坏动作全状态零变化、确定性踩雷判负 `😵` 与复位、23 步独立算子扫清全盘判胜 `😎`、三档难度动态网格（9×9→16×16→16×30→9×9）、双实例 `'🚩'` 隔离、close/late/reopen 与 `AUTO_UI_ENGINE=vm` 具名拒；ACE Vue 生成受检 SFC 31 文件但上游 `auto-ui-compiler/src/style/base_defaults.rs:138-141` 存在 `,,` 缺陷已登记]

- [x] **B-A07-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。 [✅ 2026-12-02 独立只读复审首轮即通过（`pass` @ `auto-minesweeper d73328b`，零 P1）；已推送 `origin/main` 并合入 `auto-os` 组合 gitlink + `apps.manifest` `launch:"ace"`，子模块健康闸门全绿]

- [x] **B-A08-I｜M2-B｜owner_stage: work｜AC-A08**：在`D:/autostack/auto-launcher`迁移028-launcher工具/执行/配置接线；从`tests/click_input_smoke.mjs`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A08-V｜M2-B｜owner_stage: work｜AC-A08**：执行V-A08原支持格：搜索/点选真实App、稳定ID单实例与失败启动恢复及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A08-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A09-I｜M2-B｜owner_stage: work｜AC-A09**：在`D:/autostack/auto-os/apps/auto-syslog`迁移039-syslog工具/执行/配置接线；从`拟补永久产品回归（本轮未创建）`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A09-V｜M2-B｜owner_stage: work｜AC-A09**：执行V-A09原支持格：日志订阅/过滤/滚动、断流重连与窗口关闭取消及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A09-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A10-I｜M2-B｜owner_stage: work｜AC-A10**：在`D:/autostack/jade-edit`迁移jade-edit工具/执行/配置接线；从`tests/draft_recovery_matrix.mjs`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。 [✅ 2026-12-05 `jade-edit@a21b381`（消费 `auto-lang` `PLAN-1216 Wave 5q @ a378049623`；`src/front/editor_store.at`/`app.at` + `src/back/wsys.at` + `tests/ace_acceptance.py` + `README.md`）]

- [x] **B-A10-V｜M2-B｜owner_stage: work｜AC-A10**：执行V-A10原支持格：打开/编辑/保存/草稿恢复，坏保存保旧文件，多文档隔离及共同生命周期；核source/SDK/expected/资源/子终态。 [✅ 2026-12-05 `python tests/ace_acceptance.py -v` **2/2 连续通过**（395.636s / 396.910s，4/4 `OK`）]

- [x] **B-A10-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。 [✅ 2026-12-05 `B-A10-R Reviewer`（`46db267a`）独立审计 + 2/2 连续复跑通过（212.907s / 257.302s `OK`）→ `PASS`]

- [x] **B-A11-I｜M2-B｜owner_stage: work｜AC-A11**：在`D:/autostack/auto-calc`迁移011-calculator工具/执行/配置接线；从`tests/acceptance.atd`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。 [✅ 2026-12-02 `auto-calc@6858886`（`src/front/**` 与 `pac.at` 零改动；新增永久 ACE 套件 `tests/ace_acceptance.py` 15 例与 `README.md` 固定命令）]

- [x] **B-A11-V｜M2-B｜owner_stage: work｜AC-A11**：执行V-A11原支持格：输入/优先级/清除/错误恢复，数值精度按原oracle及共同生命周期；核source/SDK/expected/资源/子终态。 [✅ 2026-12-02 15/15 绿且空闲机均 `<=10s`（最高 9.617s）：覆盖 `acceptance.atd` T1–T10 含运算符优先级 `2+3*4=14`、括号覆盖 `(2+3)/100=0.05`、科学 `2^10=1024`/`sqrt(9)=9`、Programmer `HEX FF+1=100`、`2/0=` 除零报错与 `Clear` 直清、双实例隔离、close/late/reopen 与 `AUTO_UI_ENGINE=vm` 具名拒；Vue `AUTO_UI_ACE_VUE=1` 上游单文件车道具名返回 `ace.vue-lane-unsupported` 已如实登记]

- [x] **B-A11-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。 [✅ 2026-12-02 独立只读复审两轮通过（`pass` @ `auto-calc 6858886`）；已推送 `origin/main` 并合入 `auto-os` 组合 gitlink + `apps.manifest` `launch:"ace"`，子模块健康闸门全绿]

- [x] **B-A12-I｜M2-B｜owner_stage: work｜AC-A12**：在`D:/autostack/auto-clock`迁移012-clock工具/执行/配置接线；从`tests/t3_smoke.py`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A12-V｜M2-B｜owner_stage: work｜AC-A12**：执行V-A12原支持格：时间/计时启动暂停恢复，关闭窗口释放timer及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A12-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A13-I｜M2-B｜owner_stage: work｜AC-A13**：在`D:/autostack/auto-todo`迁移013-todo工具/执行/配置接线；从`tests/run_autotest.py`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A13-V｜M2-B｜owner_stage: work｜AC-A13**：执行V-A13原支持格：增改完成/删除、筛选与旧任务持久化重开及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A13-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A14-I｜M2-B｜owner_stage: work｜AC-A14**：在`D:/autostack/auto-weather`迁移014-weather工具/执行/配置接线；从`tests/vm_smoke.py`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A14-V｜M2-B｜owner_stage: work｜AC-A14**：执行V-A14原支持格：地点查询、真实HTTP失败重试与late响应隔离及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A14-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A15-I｜M2-B｜owner_stage: work｜AC-A15**：在`D:/autostack/auto-notes`迁移015-notes工具/执行/配置接线；从`tests/acceptance.atd`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A15-V｜M2-B｜owner_stage: work｜AC-A15**：执行V-A15原支持格：编辑/搜索/保存/重开，旧便笺可读、坏写保旧及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A15-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A16-I｜M2-B｜owner_stage: work｜AC-A16**：在`D:/autostack/auto-calendar`迁移016-calendar工具/执行/配置接线；从`tests/basic`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A16-V｜M2-B｜owner_stage: work｜AC-A16**：执行V-A16原支持格：跨月/闰日、事件增改删除与持久化恢复及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A16-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A17-I｜M2-B｜owner_stage: work｜AC-A17**：在`D:/autostack/auto-chat`迁移017-chat工具/执行/配置接线；从`tests/acceptance.atd`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A17-V｜M2-B｜owner_stage: work｜AC-A17**：执行V-A17原支持格：双会话消息/重连/旧历史，断线和关闭后late消息隔离及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A17-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A18-I｜M2-B｜owner_stage: work｜AC-A18**：在`D:/autostack/auto-reader`迁移018-book-reader工具/执行/配置接线；从`tests/epub`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A18-V｜M2-B｜owner_stage: work｜AC-A18**：执行V-A18原支持格：EPUB装载/翻页/目录/批注保存重开、坏书恢复及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A18-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A19-I｜M2-B｜owner_stage: work｜AC-A19**：在`D:/autostack/auto-blog`迁移023-realworld工具/执行/配置接线；从`tests/byte_text_roundtrip.py`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A19-V｜M2-B｜owner_stage: work｜AC-A19**：执行V-A19原支持格：真实文章读写/转义/评论原支持格，会话与失败事务及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A19-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A20-I｜M2-B｜owner_stage: work｜AC-A20**：在`D:/autostack/auto-video`迁移030-video-player工具/执行/配置接线；从`tests/package.json`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A20-V｜M2-B｜owner_stage: work｜AC-A20**：执行V-A20原支持格：真实媒体播放/暂停/seek/结束、关闭释放解码和音频资源及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A20-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A21-I｜M2-B｜owner_stage: work｜AC-A21**：在`D:/autostack/auto-music`迁移020-music-player工具/执行/配置接线；从`tests/test_020_vm.py`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A21-V｜M2-B｜owner_stage: work｜AC-A21**：执行V-A21原支持格：播放/暂停/切曲/seek，列表恢复与关闭音频资源及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A21-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A22-I｜M2-B｜owner_stage: work｜AC-A22**：在`D:/autostack/auto-photos`迁移029-photo-gallery工具/执行/配置接线；从`tests/test_058_theme.py`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A22-V｜M2-B｜owner_stage: work｜AC-A22**：执行V-A22原支持格：目录图片装载/切换/缩放、坏图恢复与旧主题数据及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A22-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A23-I｜M2-B｜owner_stage: work｜AC-A23**：在`D:/autostack/auto-paint`迁移031-paint工具/执行/配置接线；从`tests/basic`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A23-V｜M2-B｜owner_stage: work｜AC-A23**：执行V-A23原支持格：绘制/撤销/保存重开，独立像素oracle与坏保存保旧及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A23-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A24-I｜M2-B｜owner_stage: work｜AC-A24**：在`D:/autostack/auto-monitor`迁移025-sys-monitor工具/执行/配置接线；从`tests/package.json`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A24-V｜M2-B｜owner_stage: work｜AC-A24**：执行V-A24原支持格：真实采样刷新/图表，取消采样与两实例隔离及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A24-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A25-I｜M2-B｜owner_stage: work｜AC-A25**：在`D:/autostack/auto-database`迁移026-database工具/执行/配置接线；从`tests/basic`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A25-V｜M2-B｜owner_stage: work｜AC-A25**：执行V-A25原支持格：隔离库schema/查询/事务、坏SQL回滚与旧连接配置及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A25-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A26-I｜M2-B｜owner_stage: work｜AC-A26**：在`D:/autostack/auto-explorer`迁移027-file-manager工具/执行/配置接线；从`tests/plan023_check.py`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A26-V｜M2-B｜owner_stage: work｜AC-A26**：执行V-A26原支持格：隔离目录列举/复制移动/重命名、权限拒绝保源文件及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A26-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A27-I｜M2-B｜owner_stage: work｜AC-A27**：在`D:/autostack/auto-charts`迁移024-charts工具/执行/配置接线；从`tests/golden`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A27-V｜M2-B｜owner_stage: work｜AC-A27**：执行V-A27原支持格：原数据装载/系列切换/绘图，导出与坏数据恢复及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A27-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A28-I｜M2-B｜owner_stage: work｜AC-A28**：在`D:/autostack/auto-os-config`迁移os-config工具/执行/配置接线；从`package.json`补§5业务/失败/旧数据永久fixture并固定命令，不改非目标功能。

- [x] **B-A28-V｜M2-B｜owner_stage: work｜AC-A28**：执行V-A28原支持格：隔离配置/主题/策略读写，拒绝非法值且保留原设置及共同生命周期；核source/SDK/expected/资源/子终态。

- [x] **B-A28-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核该App全部AC/反例/实际dispatch，缺陷回本I；原义务保持，同版本收据交ASSEMBLY。

- [x] **B-A29-I｜M2-B｜owner_stage: work｜AC-A29**：在 AutoScape 独立 clone 对齐实际组合 pin，按 OS077 固定原生 RQ/独立窗入口，按 OS083 固定原生交接及失败反例。交接格以 A30 同版下载服务为前置。
- [x] **B-A29-V｜M2-B｜owner_stage: work｜AC-A29**：按 V-A29 实跑正常注册、Gallery、关窗和独立窗，验证同版下载服务的授权交接和失败零提交。
- [x] **B-A29-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核 App/宿主/服务来源、结果与反例，交同版收据给 ASSEMBLY。

- [x] **B-A30-I｜M2-B｜owner_stage: work｜AC-A30**：在 AutoGet 独立 clone 对齐实际组合 pin，冻结 OS082/083 的桌面、服务和消费者入口。先就绪服务与 Explorer 基线供 A29，随后两批共享同版 AutoScape 交接证据。
- [x] **B-A30-V｜M2-B｜owner_stage: work｜AC-A30**：按 V-A30 实跑桌面和两个消费者、任务隔离与回执重启恢复，核组合来源和声明的原模式。
- [x] **B-A30-R｜M2-B｜owner_stage: review｜AC-REVIEW**：独立核桌面/服务/消费者来源和正反例，交同版收据给 ASSEMBLY。

- [x] **B-ASSEMBLY-I｜M2-B-OS最终｜owner_stage: work｜AC-ASSEMBLY/AC-SHELL-AGE**：建立隔离候选、gitlink及外部repo身份，补缺项/错版本/MIX与V-SHELL-AGE；普通Node根复用真实桌面pack/协议，固定AV/A2R命令和业务/状态/画面独立预期，不重写宿主或通用语言。 三UI波正式后接V-OS-WAVE-FINAL：包括公共桌面Node根的真实AC及AV/A2R、gallery容器、全部原App与登记增量；不等待985/B或986/987。

- [x] **B-ASSEMBLY-V｜M2-B-OS最终｜owner_stage: work｜AC-ASSEMBLY/AC-SHELL-AGE**：执行V-COMBINE/MIX/NEG、V-SHELL-AGE与全候选真实桌面原模式，逐格结果/源和候选身份交984/985及AGE M2联合门；缺桌面或App结果不通过。 三UI波正式后接V-OS-WAVE-FINAL：包括公共桌面Node根的真实AC及AV/A2R、gallery容器、全部原App与登记增量；不等待985/B或986/987。

- [x] **B-ASSEMBLY-R｜M2-B-OS最终｜owner_stage: review｜AC-REVIEW**：独立核组合来源/旧数据/双Host/MIX与各App收据适用性，unknown阻通过。 三UI波正式后接V-OS-WAVE-FINAL：包括公共桌面Node根的真实AC及AV/A2R、gallery容器、全部原App与登记增量；不等待985/B或986/987。

- [x] **T-05｜M2-B｜owner_stage: review｜AC-REVIEW**：全包独立复核绑定revision/SHA，核遗漏/延期/workaround、warning/fmt/debug与Spec。

- [x] **T-06｜M2-B｜owner_stage: merge｜AC-CLOSE**：按当地流程先交App再固定OS组合；核正式来源/沉淀Spec，全齐归档交984。

- [x] **T-07｜M2-B｜owner_stage: merge｜AC-CLOSE**：摘要折计划、实际输出逐目录对账，清scope/刷新登记，wt-guard clean后清OS树；不删除App clone或其他计划树。

B收口：所有B work、原全产品/组合及A证据适用性齐→原全包独立review→正式合入/Spec/归档→输出对账/清理；各批R与全包final分别执行，不能只数批次替原AC。

### 工作位置与材料



沿§3/§5既定唯一树与原owner规约实施；材料仅归本Plan的plan-artifacts按仓/批次scope，未知归属不删除，清树前必须wt-guard clean。本轮未创建树或材料scope。


本轮细化交接：原任务ID/阶段/进度保持；T-01须在依赖实现前把本轮具体输入/类型/旧新check与未决来源冻结；B-HOST-I/B-HOST-V/B-PROOF-I/B-PROOF-V/B-ASSEMBLY-I/B-ASSEMBLY-V分别落实对应V-DETAIL-01..04与原所有验证。分析/格式/性能/发行包沿各自职责，不把例子复制成另一执行器或新框架。未决改变既有公共语义/预算/来源门则具名修订，不静默缩分母。

## 9. 复审记录

2026-11-12 stage:new / PLAN-064 r5：按963标准补本包具体输入/独立预期、类型与模块职责、旧源/check映射及V-DETAIL-01..04。保原97任务/全部AC与V/依赖/阶段/预算和drafting 0/97；只做文档与源码静态核对，不实施/建树/生成fixture/运行/派agent/合入或发布。已有研究/已归档成果复用，新增草图不冒已有API或产品支持。

2026-11-17 stage: work（M2-A goal round 1：用户 `/goal 完成计划064/A`，/auto-plan-goal 承接 = M2-A work/独立复核/有界修复/A期合入授权）| plan_id: PLAN-064 | plan_revision: r6 | outcome: pass（A 切片 work 可交付独立复核；B 相任务框按 A 交接规则留开）| worktree: D:/autostack/.wt/os-064/auto-os @ plan-064-dev | base_commit: 2383d72 | code_commit: fb1192c | dependency_revisions: 组兄弟 detached = 980 fold#7 交付时点（lang 7f431bd5f / ui 403c936d / web 0adebc0 / man 11fe79c＋锁 1 行随动 / down 5af11a3；man/ui 锁一致性裁定见 §5 T-01 块）| task_ids: T-01 ✅；B-HOST-I/V、B-PROOF-I/V 的 A 切片实现＋真跑 | evidence: §5「T-01 A最小冻结」；plan-artifacts/plan-064/auto-os/（vos-a-min-hello-headless / vos-a-min-counter-headless / vos-a-min-counter-window.json）。V-OS-A-MIN 实跑：desktop.ps1 -Track iced -AceMin 全源 --locked 构建 → 真 ui-desktop 真窗 **372 帧**，冻结轨迹 0→1→0→0＋两实例 2:1（headless 与真窗腿同证），拒绝腿 错标签-5/错句柄-1/撤权 denied→readmit 恢复全零帧，close/late_dropped=1/关后 poll=-2/reopen 世代递增状态存活，双 App 进程内+跨进程隔离；套件 plain 29（18 基线+11 纯逻辑）、feature 30+4、真窗 e2e（AUTO_OS_ACE_MIN_E2E）372/373 帧、feature-off `--ace-min` 具名拒 exit 1（无旧 VM 调用）| blockers: 无 | next_responsible_role: review（B-HOST-R/B-PROOF-R A 切片独立核）。

2026-11-17 stage: review（B-HOST-R+B-PROOF-R A 切片；独立 subagent 同树停写核 fb1192c）| outcome: needs_fix | findings: **P1**＝T-01 冻结的 缺源/错 hash 具名拒缺永久判别负例，且纯逻辑测试未达 T-01 冻结命令 `cargo test -p os-desktop`；**P2**（fold 时修/记 B）＝artifact 索引 pin 陈旧、resolve_ui_root 编译期锚、ace-av 别名与 4096 步界无案例（无合同条目要求）。核过绿面：注册表冻结/身份链/真 FFI/真窗 372 帧/2:1/世代/回收/零效果拒绝/结构性无旧 VM 回退（feature 双态实测）/改面恰 6 文件/apps.manifest 零触碰/基线 18 不动/每例 ≤10s/证据与主张逐项相符 | repair: **06d3a0b**——身份核抽离为 feature 无关纯函数 `load_verified_source`，逻辑测试迁至 feature 无关层（T-01 冻结命令直跑 11 例），补 p064_missing_source_named_refusal / p064_pin_mismatch_named_refusal（错 hash 负例直穿唯一身份门，门删必红）；P2 索引 pin 已修 | re-run: plain 29 绿、feature 30+4 绿、fmt --check 干净 | blockers: 无 | next_responsible_role: 复核人确认 → A 交接 fold。

2026-11-17 stage: review（A 切片修复复核 @06d3a0b，同独立复核人）| outcome: **pass** | 复核实据：修复仅 ace_min.rs（163+/116−）；`load_verified_source` 行为逐字节等价且 hash 门全文件唯一（行146）；两负例分别直穿读门与唯一 pin 门（门删必红）；逻辑层 11 例达 T-01 冻结命令直跑（取两方案中更强的"迁移"解）；plain 29 / feature 30+4 实跑绿；health.rs 漂移确认为 base 既有（计划区间零触碰）| 结论：**A 切片具备 IF-OS064-A-MIN 正式 fold 条件**——source=os-desktop@06d3a0b（plan-064-dev）、消费身份=auto-ui 403c936d / auto-lang 7f431bd5f（detached 组兄弟）、冻结注册表 pin、V-OS-A-MIN 证据在 plan-artifacts/plan-064/auto-os/；整包 review/归档明确不在本审范围（B 波留，任务框留开，唯一树保留）。

2026-11-17 stage: goal（/auto-plan-goal 完成计划064/A 收口）| plan_id: PLAN-064 | plan_revision: r6 | round: 1 | from: work→review→merge(A fold) | to: user（A 交接完成，B 波待指令）| status: executing 1/97（任务框按 A 交接规则：T-01 勾，双相任务留开）| outcome: pass | worktree: D:/autostack/.wt/os-064/auto-os（保留，同树续 B/resync）| commit: 落主 **06d3a0b**（ff-only，无 merge commit，2383d72→fb1192c→06d3a0b 直线史）+ 簿记 **484c432**（本计划文件入册）| **IF-OS064-A-MIN 交接账（交 985/A 消费）**：交付面=os-desktop `ace_min` 候选见证链（注册表 ace.hello.min/ace.counter.min，blake3 冻结；feature `ace-min` 缺省关=具名拒；真 FFI open→真 Iced 窗→宿主关闭回收→证据 JSON；拒绝腿 错标签/错句柄/撤权零效果+恢复；全链无旧 VM）；消费身份=auto-ui 403c936d（980 §12 MIN-A-UI）/ auto-lang 7f431bd5f（969 facade/ace-host）；V-OS-A-MIN 证据=真窗 372 帧 desktop.ps1 -AceMin 正式腿 + headless 双 App + e2e 372/373 帧，均在 D:/autostack/plan-artifacts/plan-064/auto-os/ | landing 观察：落主 SHA 与实跑验证树同源（ff-only 无重写）；主检组（masters 追新至 ui 2f42d661 等）与落主锁 pin 已漂移——主检出 `--locked` 构建被拒（--locked 只读探测未改动任何文件）；此为 fold#7 后上游 master 移动的既有组态（同样堵主组 desktop.ps1 --locked），非本批引入；续用 pin 组树或下批具名重钉 | 遗留（不阻 A 完成）：B 波全部原义务（B-HOST/B-PROOF 完整余量、A01–A28、ASSEMBLY、V-SHELL-AGE）；P2 记 B（resolve_ui_root 编译期锚、ace-av 别名、4096 步界）；plan-artifacts scope 清理归整包 merge。

2026-12-02 stage: goal（round 2：用户指令「982计划已经归档。可以继续完成计划064了」= B 阶段开工授权；本轮只做入口核验，零 B 实施）| plan_id: PLAN-064 | plan_revision: r6 | from: user | to: waiting | status: executing 1/97 | outcome: **waiting**（V-OS-WAVE-ENTRY 判拒：三波未齐）| worktree: D:/autostack/.wt/os-064/auto-os @ plan-064-dev 已 ff 至 main **7233348**（dirty=0；组兄弟仍钉 fold#7 时点，待 B 正式开工随三波来源重钉；各树 target 已按用户 11-19 指令清理，未重建）| commit: 无新代码。

**依赖面复核（盘上实核）。** depends_on 14 项**全部归档**：lang 959/969/970/971/973/974/975/978/980/981/982（archive/982，37/37，updated 2026-12-02）/983；OS 054/063。M2A-08 已签（985 T-A05 ✅，delivery 95c7fbad8）。

**B 入口闸门（§5/§8：M2A-08 + UI-W1-AV/UI-W2-AC/UI-W3-A2R 三波正式交付）逐波核验：**

| 波 | 现状 owner（980 于 11-19 拆分裁定移交，见 archive/980 §0 后继表） | 实核结论 |
|---|---|---|
| UI-W1-AV | archive/1071（5/5，2026-11-19） | **有界交付，非全分母**：U01 全子面＋W1 五组证据闭；其 T-04 收据自述「U02–U06 示例级 AV 完整逐例——**延后（原义务）**…不冒全包完成」，且写明余行「随 980 B-AV-I/V/R 继续跟踪」——而 980 同日已归档 ⇒ 该余量**无在途 owner 计划** |
| UI-W2-AC | 1068（executing 5/17，updated 11-30） | **未交**：T-01..T-10/T-17 未勾，前置含 1096/1144/1145/1168/1097/1102/1104/1105/1044/1045/1054 等多方正式结果；其子线 1174（executing 0/5）、1175/1176/1178（drafting）、1172、1102（executing 1/5）均在途 |
| UI-W3-A2R | archive/1074（5/5，2026-12-01） | **已交（含转出）**：W3 分母 82＝80 通＋2 转出 PLAN-1172 |

**V-OS-WAVE-ENTRY 判定：拒开始产品迁移**（W2-AC 缺；W1-AV 余量未闭且无 owner）。按 §8 B 组前置「不能只凭 M2A-08 跳过三波启动全量迁移」，本轮不启动 B-HOST 完整余量/A01..A28/ASSEMBLY 任何实施。

**r7 更正。** 此前核验漏读 985 对 W1、W2 的正式收据，并把 1068 的最终多后端验收当作 W2 签发任务。上表及判拒结论保留作 r6 历史，现行来源和开工范围以 §5「B-OS 正式收据与开工入口」为准。

**附带发现（登记增量）。** main@7233348 的 apps.manifest 为 **30** 条，较 T-01 冻结的 28 多 2：`auto-scape`（OS Plan 077，launch native）、`auto-get`（Plan 083 handoff）——按 §1/§10「新增产品先追加 owner/命令/oracle 批次再实施」，B 开工前须有界修订补 A29/A30（属既有规则内的登记增量，非范围变更）。

2026-12-02 stage: new | PLAN-064 r7 | outcome: pass（B 开工合同修订） | 范围：更正 §5/§6 三波来源及 §8 开工顺序，追加 AC-A29/A30、V-A29/A30 和各 I/V/R。已核 30 项登记、两个 gitlink、三波签发记录、独立工作树与组内旧 pin。当前修订只给出静态入口结果 | next: work/B-HOST-I（同步唯一树并重钉实际候选，随后验证宿主）。

r7 预检：103 个任务 ID 唯一，原 97 项及勾选状态保留，30 个清单 ID 与计划逐项相符，新增链接有效。组内旧 pin 下执行 scripts/desktop.ps1 -Track iced -DryRun（明确指定组内 lang/ui/man 与计划输出根），退出 0，解析到组内三个构建根及其 --locked 命令。新 pin 的锁定构建、实窗和实际 ABI 待 B-HOST-I/V。

2026-12-02 stage: work（B-HOST-I 首切片：组树重钉＋候选构建面修正；用户指令「OS-064 可以进入 B 阶段，先做 B-HOST-I」）| PLAN-064 r7 | outcome: pass（本切片）＋ **waiting**（两处裁定，见 §10）| worktree: D:/autostack/.wt/os-064/auto-os @ plan-064-dev，先 ff 至 main 15e74dd，本切片提交 **a7c0cb2**（未落主）。

**组树重钉（实际所用的已落主候选）。** auto-lang 061dd8795c / auto-ui 4977f40e / auto-web 5d97406 / auto-man c4f4842 / auto-down 456c86a（各仓 master HEAD，detached，六树 clean）。各工作区 `cargo metadata --locked` 通过（auto-down 非工作区根，按路径依赖消费）。`scripts/desktop.ps1 -Track iced -DryRun`（BuildRoot=计划 scope 单一 target）退出 0，三构建均为组内根＋`--locked`。

**首错与修正（a7c0cb2）。** 带 `ace-min` 的 `cargo check --locked` 在 auto-ui-runtime 报 5 个缺失方法（`Rich::on_selection`、`TextInput::on_arrow_navigation`、`TextEditor::with_value`、`MouseArea::with_left_press_time`）。根因：auto-ui 根的 `[patch.crates-io]`（iced_widget/iced_wgpu fork）只在它自己的工作区根生效，auto-os 根清单没有对应补丁，iced_widget 回落 crates.io 0.14.2。A 阶段可编译是因为当时 auto-ui 尚未使用这些 API。修正：auto-os 根 Cargo.toml 镜像该补丁（`../auto-ui/crates/patches/…`，与 desktop.ps1 的兄弟组约束一致；fork 版本与锁内上游版本相同）；Cargo.lock 随重钉刷新（+183/−1，仅新增 ACE 闭包包，既有包零改版）。修正后 `cargo check -p os-desktop --features ace-min` **通过**（34s）。**未验证**：完整构建、缺省（无特性）构建、测试与真窗各腿——D 盘空闲在核验期间由 61G 降至 16G（其他会话构建），未开全量构建。

**同版候选的静态核验。** 见证源指纹在新 pin 下未漂移（Hello sha256 `7f9f79a7714a3fb5`、Counter `6016eb863f94499e`，两个 blake3 pin 仍有效）；A 切片引用的公开面在新 pin 编译通过。

**接缝勘定（只读，file:line 见下）。** 真实桌面壳当前没有 ACE 派发路径：①派发裁定 `decide_native_launch`（auto-ui `ui/session.rs:4149`）只有 Outproc（原生 exe）/Inproc/StrictMissing，`launch:"vm"` 恒走 `build_dynamic_component`（`:4439`，旧 VM）；②`DesktopOptions`（`ui/iced/renderer/host.rs:181`）无 spawner/engine 注入位，`outproc_spawner` 仅 auto-ui 内部测试钩子；③接入握手对每个 App 都经旧 VM 构造器——非 adopt 走 `resolve_incubation_component`（`:5690`），adopt 也以 `build_dynamic_component` 造簿记占位（`:5954`）；④`AppSession.component: DynamicComponent`（`:732`）绑旧 VM 组件类型；⑤子进程入口的托管主线程钩子先于 ACE 分支（auto-ui-tools `run_vm.rs:68`）。上游已签的 `IF-1068-AC-DESKTOP`（1097 r13）与 W1/W3 交付的是 **App 在独立 Iced 窗口的车道**（`run_ace_node_desktop_app_entry_with_access`、`NodeDesktopBridge::load_app`、`ace_node_desktop_window`），未交付「ACE 子进程讲桌面 broker 协议、宿主零 VM 接入」的方言。此四处均在 auto-ui 仓，超出本计划声明的宿主改面（「UI 注册表/session 实现仍归 980」）。

2026-12-02 stage: work（B-HOST-I 首切片续：同版候选实跑；用户「现在有空间了。可以继续了」）| PLAN-064 r7 | outcome: pass（候选复验全绿；接缝裁定仍待 §10-1）| worktree 同上，代码提交仍为 a7c0cb2（未落主）。构建统一走单一 target `plan-artifacts/plan-064/auto-os/build/target`（`CARGO_INCREMENTAL=0`；全量三产物共 **12G**，对比 A 阶段两个 target 共 77G）。

**测试时间表（本会话，组树 pin 同上）。** 命令均为工作树内、`--locked`：

| 入口 | 结果 | 用时 |
|---|---|---|
| `cargo test -p os-desktop`（缺省） | **29 passed**（18 基线＋11 纯逻辑；无特性时集成二进制 0 例） | 构建 2m00s；测试 11.1s |
| `cargo test -p os-desktop --features ace-min` | bin **30 passed**＋集成 **4 passed** | 构建 1m55s；11.2s＋1.8s |
| `AUTO_OS_ACE_MIN_E2E=1 … --test ace_min p064_window_e2e` | **passed**，真窗 **330 帧**，4 会话全 closed | 9.6s |
| `scripts/desktop.ps1 -Track iced -AceMin`（全源模式，正式入口） | 三个 `--locked` 构建命中缓存 → 真实 ui-desktop → 真窗 **383 帧**，轨迹 0→1→0→0＋2:1，4 会话（含 close→reopen 世代 1..4）全 closed | 退出 0；证据 `vos-a-min-counter-window.json` |

本切片无新增用例；既有用例逐例均 ≤10s（最长为真窗 e2e 9.6s）。iced 补丁对缺省构建成立（29 passed 即证）。

**上游首错（责任方：auto-man / auto-ui 各自的锁，非本计划改面）。** 干净 master 组上 `desktop.ps1` 源模式的 `--locked` 两处失败：auto-man `Cargo.lock` 相对其源过期（`-p auto --features mpv-widget` 需 +138/−3：ACE 闭包包＋`iced_wgpu` 改指 fork），auto-ui `Cargo.lock` 同类（`auto-ui-tools --features auto-ui-runtime/mpv-widget` 需 +19/−1：`ace-session-host`、`auto-ace-session`）。处置：组内两棵 detached 兄弟树保留**本地**锁刷新（未提交；`plan-artifacts/plan-064/auto-os/index.md` 已登记，移除组树前还原）。此前「各工作区 `cargo metadata --locked` 通过」只覆盖无特性选择，未覆盖本情形——以本条为准。

**真实桌面冒烟（注册面）。** 以候选 `ui-desktop.exe --apps-dir <主检出 apps>` 启动（CWD=组树，存储隔离到计划 scope，约 14s 后结束）：`[desktop-health] apps_dir_src=cli registry=28 desktop_visible=27 skip=no_pac_at:0 apps_empty=0 declared_exe_missing=auto-scape shell_pack=<组树>/shell(=resolved) auto_cli=<候选 auto.exe>`——**真实注册表扫描经同版候选成立**。随后启动在原生后端孵化处**具名失败**：`017-chat: service stdout ended before READY`（后端 exit 101）——Cargo `links` 冲突：App rust-workspace（主检出）解析到的 `auto-web` 与 `auto-lang-core`（工作树组）各带一份 `auto-web-contract`。即**混源候选被封闭拒绝**；真实桌面完整启动（含原生后端）要求 App 与框架整组同源——V-HOST 真实腿须在组内检出 App 子模块后进行。另：`[app-registry]` 的 manifest 条目解析相对 CWD（工作树组内子模块未检出，逐条 `has no pac.at` 跳过），与 `--apps-dir` 的健康扫描是两条解析路径。完整桌面窗口启动、App 激活与关闭回收在真实桌面壳内**未验证**。

2026-12-02 stage: new | PLAN-064 r8 | outcome: pass（有界修订：改面与仓库集）| 授权：用户裁定「(b) 授权 064 直接改 auto-ui」| 范围：§5 HOST 改面加入 auto-ui 接缝（派发裁定臂/启动器注入位/开机启动/台账快照），§8 B 组同步，§10-1 关闭；目标、AC、阈值与依赖不变 | 设计取材（只读实读，pin ui 4977f40e）：真实桌面壳无 ACE 派发（`decide_native_launch` session.rs:4149；`launch_app` 的 vm 臂 :4439 走旧 VM）；原生槽位子系统可复用——`DesktopCommand::DockNative(ByPid)`（shell_state.rs:3481 `execute_dock_native`：按 pid 定位顶层窗→登记槽位→剥样式→几何→DockConfirmed）、槽位关闭发 `WM_CLOSE`（host.rs:5966）、聚焦 host.rs:6032、`request_host_exit`（renderer/subscriptions.rs:243）| next: work/B-HOST-I（auto-ui 组树建 `plan-064-dev` 后实施）。

2026-12-02 stage: work（B-HOST-I 首个成片：真实桌面壳的 ACE 派发；用户裁定 (b) 授权直改 auto-ui）| PLAN-064 r8 | outcome: pass（本成片可交付独立复核）| worktree: auto-os `D:/autostack/.wt/os-064/auto-os` @ plan-064-dev **e32e7d0**（含 a7c0cb2）；auto-ui `D:/autostack/.wt/os-064/auto-ui` @ plan-064-dev **43715519**、**6f164218**（基于 master 4977f40e）；两仓均未落主 | dependency_revisions: 组 pin 同上条（lang 061dd8795c / ui 4977f40e / web 5d97406 / man c4f4842 / down 456c86a）| task_ids: B-HOST-I 的首个成片（整任务不勾——余量见下）。

**接缝设计（as-built）。** `apps.manifest` 的 `launch:"ace"` → auto-ui `decide_native_launch` 新臂 `AceOutproc`；`DesktopOptions.ace_launcher`（宿主注入，返回待 spawn 的命令）与 `.boot_launch`（开机启动项）。`launch_app_ace`：注册表解析 → 稳定 ID 单实例（已有在跑实例则聚焦其槽位）→ 宿主后端环境由会话投递（启动器不接触受管凭据）→ spawn → 等子进程真实顶层窗 → 按 pid 经**既有原生槽位机制**收编（`DockNative` 同体）→ 进程级台账 `ace_dispatch_ledger()`。失败一律带 `ace-dispatch:` 前缀、终止本次子进程，且失败臂跳过经旧 VM 构造的「不可用」占位页。聚焦/关闭/几何复用槽位机制（关闭发 `WM_CLOSE`）。宿主侧（auto-os `ace_host.rs`）：候选身份清单（三个产物 blake3）、每次启动前核对工具指纹（失配具名拒、不 spawn）、引擎恒为 ACE 车道名（`vm` 等旧名在启动器即拒）、`CREATE_NO_WINDOW`；候选不可用时启动器逐次具名拒，桌面照常启动。

**首错与修正（按发生序）。** ①auto-ui-runtime 在 os 工作区缺 5 个 iced fork 方法 → auto-os 根补 `[patch.crates-io]`（a7c0cb2）。②auto-man/auto-ui master 锁过期 → 组内本地刷新（未提交）。③首个真实桌面腿：两个 App 均「子进程在开窗前退出」——手跑子进程命令得 `Expected term, got View`：`auto-ui-tools` 的 `run_entry_file` 以 `has_ui_keywords`（仅 `widget`/`app` 行）判 UI 入口，`node` 源在 ACE 车道下仍被送进通用解释器。修正：ACE 车道被显式选中时入口一律交 ACE 分支（非 UI 源仍由 ACE 面具名拒；6f164218）。修正后子进程开出真实窗口 `Auto Ui Runtime - Iced`。④拒绝原因只进通知不落 stderr → 失败臂补留痕。

**测试时间表（本会话，组树 pin 同上）。**

| 入口 | 结果 | 用时 |
|---|---|---|
| auto-ui `cargo test -p auto-ui-runtime --features ui-iced,ace-bridge --lib -- launch_ace ace_dispatch_tick decide_native_launch native_launch outproc_launch hatch native_slot` | **21 passed**（新增 5：裁定恒 AceOutproc／未注入启动器具名拒／启动器拒绝原样上报／子进程开窗前退出即时回收／服务拍交付一次＋回收；相邻既有 16） | 0.69s |
| os `cargo test -p os-desktop --locked`（缺省） | **31 passed**（29＋新增 2：候选盖章后被替换即拒／缺产物拒章） | 11.0s |
| os `cargo test -p os-desktop --features ace-min --locked` | **32＋2＋4 passed** | 11.3s／0.0s／1.5s |
| os 真实桌面 e2e（`AUTO_OS_ACE_DESKTOP_E2E=1 … --test ace_desktop`，环境门控） | **2 passed** | 合计 9.65s（正例 5.4s；负例 4.0s 含 4s 探针预算） |

真实桌面 e2e 正例实录：真实桌面壳以临时 OS 根启动（`registry=2 desktop_visible=2`）；`ace-hello`/`ace-counter` 均经 `launch_app(ace)` 收编——pid 41260/8588、槽位 1/2、hwnd 各异；对 `ace-hello` 发 `WM_CLOSE` → 台账转 `Exited`、槽位清空，`ace-counter` 仍 `Docked`；stderr 无 `launch_app(inproc)`。负例：身份不符的候选清单 → 真实桌面内该 App 具名拒、零子进程、不落旧 VM、宿主非零退出。构建经 `scripts/desktop.ps1 -Track iced -AceMin`（工具加 `ace-vue`，构建后盖候选身份章）。

**边界（诚实）。** ①本成片只交「`launch:"ace"` 的 App 以独立进程的真实窗口停靠进真实桌面」；生产 `apps.manifest` 尚无任何 `launch:"ace"` 条目（各 App 批次 A01–A30 通过后逐个改声明）。②桌面壳本身（shell pack）与未声明的 App 仍跑旧 VM；「替旧 core 执行依赖」的余量、daemon 重连、主题/pin/launch ID 保持、完整双 Host 未在本片——B-HOST-I 余量与 B-HOST-V 另片。③端到端由临时 OS 根直接拉起候选 `ui-desktop.exe`（环境与 desktop.ps1 同组），未经 desktop.ps1 的启动段（它固定以真实 OS 根为 CWD）；desktop.ps1 只验了构建段。④App 以进程隔离满足「不串 store/焦点/任务」；槽位是真实 HWND 的桌面内停靠，不是 broker 帧协议的虚拟窗。⑤auto-ui lib 测试目标带 `mpv-widget` 时在 master 即不编译（`mpv/widget.rs` 测试 E0509 ×5，既有），故接缝单测以 `ui-iced,ace-bridge` 跑。⑥auto-ui-tools 入口闸变更的影响面待复审逐调用点核。

2026-12-02 stage: review（B-HOST-I 首成片；独立子代理上下文，同树只读；第 1 轮核 auto-os e32e7d0 / auto-ui 43715519+6f164218）| PLAN-064 r8 | outcome: **needs_fix** | 核过：派发臂各失败路径均带 `ace-dispatch:` 前缀且无旧 VM 落点（含 mini 孵化两处按「非 Inproc」跳过、失败臂不出 `launch_fallback` 占位页）；错二进制在 spawn 前具名拒；缺省桌面零变化（其余裁定臂未动、`DesktopOptions` 构造点全带 `..Default::default()`、无开机项时服务拍为空操作）；桌面退出经 `Drop` 收割子进程；改面未触 `apps.manifest`/`shell/`/gitlink | findings：**P1**＝auto-ui-tools `run_entry_file` 的 UI 判据被我放宽为「选中 ACE 车道即全交 ACE」，而通用入口还被 `start_vm_server` 与受管 VM HTTP 后端用来跑非 UI 的 `api.at`（继承环境）——后端会被错误送进 ACE UI 车道；**P2**＝已退出的子进程句柄滞留到桌面退出；三处编译告警。

2026-12-02 stage: work（复审第 1 轮修复）| outcome: pass（修复提交，待复核）| auto-ui **aa42dffc**：通用入口恢复原判据，另立显式专用入口 `run_ace_entry_file`／`--internal-vm-exec-ace`（未选 ACE 车道即具名拒、不落旧 VM 动态 UI 车道），宿主启动器改用之；回收时移除已退出句柄；补回归（专用入口未选车道具名拒）。auto-os **24455ef**：启动器改用专用入口、告警清理。

2026-12-02 stage: review（第 2 轮，复核上述修复）| outcome: **needs_fix** | 已闭：原 P1（`run_entry_file` 与 master 逐字节一致，两处后端启动路径均走通用入口）、告警 P2 | 新 findings：**①（must-fix）专用入口漏装 `install_vm_sys_kill_gate_from_env`**——ACE 子进程内经 `POST /api/system/kill` 以外路由调用 `sys.kill` 不再被 VM 层拦截，非法 `AUTO_UI_VM_SYS_KILL_POLICY` 也不再在启动时封闭失败（PLAN-112 不变量），且与函数自身文档「差别只有一处」相悖；**②回收修正不完整**——只对 Docked 行轮询 `try_wait`，槽位先于进程消失时行转 `Exited` 后句柄不再被回收；无单测覆盖句柄回收。

**连续两轮未过的诊断（修复前写）。** 余量不变量：(a) 新建的并行路径必须与原路径**逐项对照前置步骤**；(b) 回收谓词不得依赖行的状态标签，须以进程事实为准。前两轮检查漏掉的原因：我的验证只覆盖「新路径能跑通」（真实桌面端到端与正例单测），没有做差异清单，也没有「槽位先消失」这一时序的用例——P1 恰是我为修第 1 轮而新建路径时引入的，说明问题在方法而非单点。调整：专用入口的文档改为与通用入口的**差异清单**并以此为核对基准（授权门列为「不省略」项）；回收对全部台账行轮询；两条新回归分别锁「非法策略两入口同样封闭失败」与「槽位先于进程消失后句柄仍被回收」。流程失误（如实）：第 2 轮修复中我一次 `git checkout -- .` 误把未提交修复整体还原，已按确定性补丁重打并全量重跑；此后不在组树使用整树还原。

2026-12-02 stage: work（复审第 2 轮修复）| outcome: pass（修复提交，待第 3 轮复核）| auto-ui **d3c9086d**：专用入口装授权门、文档改差异清单；回收对全部行轮询；回归 `ace_entry_fails_closed_on_invalid_sys_kill_policy_like_generic_entry`、`ace_dispatch_reap_prunes_handle_when_slot_gone_before_exit`。auto-os **f2514fe**：文档笔误。**测试时间表（修复后终态）**：auto-ui 会话接缝及相邻 **22 passed**（0.61s）、tools 入口 **2 passed**（0.0s）；os 缺省 **31 passed**（11.0s）、ace-min **32＋2＋4 passed**（11.1s／0.0s／1.3s）；真实桌面 e2e **2 passed**（合计 8.78s）。逐例均 ≤10s。

2026-12-02 stage: review（第 3 轮，复核第 2 轮修复 auto-ui d3c9086d / auto-os f2514fe）| outcome: **needs_fix**（生产代码缺陷全部确认关闭；余量为上一轮新增测试的隔离问题）| 已闭：①专用入口装 sys-kill 授权门（与通用入口同形；文档差异清单逐项属实；所省略的两步经代码核实不被 ACE 车道使用）；②回收对全部台账行轮询（槽位先于进程消失时句柄在其后服务拍被回收；pid 复用无风险——持有 `Child` 期间句柄不释放）；`run_entry_file` 与 master 逐字节一致；触面零新增告警；两条新回归经推演均可判别（删授权门→红；旧式仅 Docked 轮询→红）| 新 findings：**P1（测试）**入口两条用例并行时互改进程级 env（`AUTO_UI_ENGINE`、`AUTO_UI_VM_SYS_KILL_POLICY`），复审实跑三次红两次；**P2（测试）**会话三条用例对进程级派发台账有同类并行串扰，且 panic 时不清理。

2026-12-02 stage: work（第 3 轮修复，仅测试与格式）| outcome: pass（修复提交；**未再经独立复核——修复循环已达上限，见 §10**）| auto-ui **68ff7648**：入口用例共用一把互斥锁＋Drop 守卫（panic 也还原两个 env）并各自钉住所依赖的变量；会话三条用例加台账互斥锁＋Drop 清理守卫；本切片自有区域 rustfmt（`run_vm.rs` 余 17 处为 master 既有漂移，数量与基线相同，未动）。auto-os **908f359**：宿主测试的两个候选 env 键改 Drop 守卫。**稳定性实测**：入口用例并行 **60/60** 绿、会话派发用例并行 **60/60** 绿。**终态套件**：os 缺省 31、ace-min 32＋2＋4；auto-ui 会话 22、入口 2；真实桌面 e2e 2 passed（9.24s）。如实记录一次环境性偶发：某一轮 ace-min 套件里既有用例 `p054_private_owner_exit_without_drop_does_not_cascade`（PLAN-054，文件本切片未改）在机器高负载下超 4s 红一次，随后该组 12/12、全套复跑均绿——非本切片引入，未改该用例。

2026-12-02 stage: review（第 4 轮：用户选 (a)，只核 68ff7648 / 908f359 的测试隔离；不重开已闭生产缺陷）| outcome: **needs_fix**（仅测试隔离两处）| 已确认：各模块内守卫是真 RAII、锁覆盖整个用例体、生产代码未被两提交改动（`run_vm.rs` 生产区逐 token 相同；`session.rs` 仅 rustfmt 少一逗号）、格式计数 17→17 且 session.rs 为 0、60 次压测与计划记载相符 | 新 findings：**P1**＝env 锁是模块私有——同一测试二进制里 `plan1134_launcher_tests`（`ace-vue` 下编译，经 `prepare_checked_back_topology` 读同一策略键，且另改 `AUTO_UI_BACK_TOPOLOGY`/`AUTO_PHOTO_ROOT`）不参与加锁，复审人按 ~1.7% 复现；**P2**＝台账守卫先清空后取锁，可抹掉持锁者的行 | 基线说明（不可归因）：`auto-ui-runtime --lib` 全量 45 红、`auto-ui-tools --lib` 19 红均为既有（media/gallery/ports/`rust_ui::delivery_*` 等），本切片未触其文件。

2026-12-02 stage: work（第 4 轮修复，仅测试）| outcome: pass（修复提交；见下「落主」）| auto-ui **755a4994**：新增文件级 `process_env` 共享锁＋守卫，`plan1134` 的拓扑/照片两条用例与入口两条用例共用；读这些键的用例各自显式钉住取值；`plan1134` 原「只在正常路径还原」改为 Drop 还原；台账守卫改为**先取锁、再清空**。**压测**：混合筛选（`ace_entry topology photo_window`，正是复审人的复现组合）**600/600** 绿（修复前约 1.7% 红）；会话派发组 **200/200** 绿。**套件**：auto-ui 会话 22、tools 入口组 4；os 缺省 31、ace-min 32＋2＋4；真实桌面 e2e **2 passed**（9.11s，`pass:true`、`close_reclaim_ok:true`）。

2026-11-12 本轮规划静态核验：32份合同原505任务ID/顺序/进度、全部旧AC/V/Spec-delta及原依赖/阶段/预算保留；新增128条V-DETAIL待实施验证，未生成任何测试源码。505处本地引用/围栏/0–10章节/原任务映射核对通过，跨四仓可达222份Plan的显式依赖无缺失/环。只证明规划结构与取材来源，不是旧VM/新ACE运行或独立产品review PASS；959–962归档和963r5未改。

2026-11-10 stage=new / r4：直接整理§2与§8当前执行合同，A/B清单分组、最小前置与阶段交接明示，消除旧单阶段总顺序/旧批次数量的冲突。保全部97个原任务ID/原AC、drafting与0进度；未新增实现任务/用例/编号。仅文档核对，未施工/运行产品/独立实现review/阶段fold或归档。

2026-11-09 stage=new / r3：正式按跨M2-A/B拆任务归属、补AC-PHASE/V-PHASE/SD-PHASE与A期PROOF I/V/R，当前0/97；原AC/T及历史记录保留。只做文档静态预检，未施工/跑测试/独立实现review/合入或签阶段。

2026-11-09 r2 / stage:new：桌面产品目标补到原HOST/ASSEMBLY，新增AC-SHELL-AGE/V-SHELL-AGE，原94任务/30批/原AC/V和App分母全保留，drafting、0/94。984只核产品收据，不复制OS正文；OS消费980/981、上游不反等OS。仅规划，实施handoff仍blocked（未授权实施/真实接口条件未齐），无桌面运行或独立final PASS。

规划静态核验：94任务/34AC/6验证行，原ID全保留、无重复、状态/0进度不变；与984可达205份跨仓Plan，无缺失引用/依赖环，新链接可解析。ASSEMBLY由原HOST/各App接新桌面实证，联合门只收结果，不反置上游依赖；未运行桌面/构建/产品测试。

2026-11-07 stage=new，r1 drafting 0/94。静态核来源/manifest/路径与结构，无实施/产品测试/独立实现review/merge/push。984原T-02/03/04/08的桌面与应用、原AC-02/03/06→本计划HOST/A01–A28/ASSEMBLY；984保总闭合。OS054/063进度未改。

2026-11-07文档核验：28条manifest ID与A01–A28逐项一致、每项I/V/R齐，30批94任务与frontmatter相符；真实开发来源和所列已有测试种子均存在，本地链接/章节/命名唯一性通过；跨仓DAG无环。没有执行所列命令，此结论不代表产品验收。

2026-11-16 stage:new/revision | OS064 r6 | outcome:pass（规划可执行合同，非实现/认证PASS） | 97原任务ID/勾选/0完成保留；A精确最小HOST/PROOF，旧Notes/Clock/桌面业务分别迁A12/A15/HOST/ASSEMBLY；B-OS待三UI波正式，无新增App/生产配置变更 | next:由原owner依新阶段/真实来源接续；本轮只规划，不实施/建树/测试/合入/清理/恢复目标。

本轮规划静态预检：14份计划/设计/路线文档，8份Plan共230个当前任务；仅980新增B-AV-I/V/R三项并按完整W3范围重开原RUST三项，旧AXR0收据保留；981仅核正原SOURCE三项已交的滞后计数。全部原任务ID/其余勾选、各Plan状态与整包依赖列表保留；新增本地链接/锚点15处、章节/表格/元数据计数/验收任务映射及行尾检查通过，A最小→A出口→W1→W2独立交接→W3→OS→候选/安装/退役阶段图16节点18边无环。原GUI/Widgets/Notes-Clock/语言/库/产品义务有具名阶段与原owner，不以延期冒PASS。仅文档预检，未实施/建树/运行测试或窗口/签阶段/合入/清理/恢复目标，未写源码、测试资产、canonical Specs或取号计数器；他会话并发修改不由本轮回退。

## 10. 待澄清事项

原支持格、工具平台与外部服务由 T-01 及各 I 有界冻结。环境或适用能力不足时，在对应批次记录证据。后续新增登记按原规则追加 owner、命令和业务判据。

三波签发前置已明确，原三选一等待项关闭。下一项是 B-HOST-I 的组树重钉与候选验证。受转出能力影响的实际适用格及 041 等源漂移按 §5 逐项复验。A29/A30 已纳入最终登记分母。

**2026-12-02 B-HOST-I 待裁定两项（详见 §9 当日 work 收据）。**

1. **已裁定（用户 2026-12-02 选 (b)）**：接缝由本计划直接实施，改面与仓库集见 §5 HOST 的 r8 扩面；下列原选项留档。原问题：**桌面壳的 ACE 派发接缝落在 auto-ui 仓，需定归属。** 真实桌面壳目前只能经旧 VM 接入 App；上游三波交付的是独立窗口车道。可选：(a) 由 UI 线立计划交付「ACE 子进程的桌面 broker 客户端方言＋宿主零 VM 占位接入」，064 只在 main.rs/desktop.ps1/apps.manifest 接线并等其正式来源；(b) 授权 064 作为跨仓计划在组内 auto-ui 树直接实施该接缝（须修订本计划改面与仓库集，auto-ui 需有对应 worktree/分支且无他人写入）；(c) B-HOST 先只做「独立窗口车道＋OS 窗口会话服务」（注册→稳定 ID 激活→真窗→关闭回收→错版本拒绝，App 以进程隔离满足双 App 隔离），虚拟窗内承载另议——这会改变 AC-HOST「真 desktop 打开两个隔离 App」的承载形态，属验收口径变更。未裁定前不实施 (b)(c)。
2. **磁盘（已解除）。** D 盘回到 85G 以上后已完成同版候选复验（见 §9 续收据）；单一 target 三产物共 12G。
5. **【已解除】auto-ui 主线与 auto-lang 主线的接口漂移（2026-12-02，变基复验时发现；用户裁定 (a)，auto-ui PLAN-142 `936547f7` 已落主解除）。原记录：** auto-lang Plan 1102（`44f02bda9f`）给 `ComponentEventProgram` 增加必填字段 `scene_values`，auto-ui `crates/auto-ui-runtime/src/ui/ace_a2r_guest.rs:1080` 的初始化未跟上，导致 **auto-ui master 自身在当前 auto-lang 主线下编译失败**（本切片零改动该文件，纯 master 复现同错）。这不阻塞切片本身的质量结论，但阻塞「变基后复验 + 合入」这条路径。需裁定：(a) 由 auto-ui 线（A2R/1074 谱系 owner）补该字段并在其主线落主，064 等其落主后再复验合入；(b) 授权 064 在组内 auto-ui 树补这一行适配（同样需它的主线先具备，否则合入后主线仍编不过）；(c) 暂缓合入，064 切片停在计划分支上等上游修复。无论哪种，**auto-ui 主线编不过**这一事实都应知会 auto-ui / 1102 的维护方。

**裁定（用户 2026-12-02，选 (a)）**：由 auto-ui A2R 维护方先在 `master` 修复，064 保留首切片验收结论，等主线复验通过后再合入；**不再为同一切片开一轮独立复审**；`B-HOST-I` 整任务继续待办。auto-man 锁单独交其维护方；组内临时刷新只用于诊断，正式合入复验须用已落主的锁（`scripts/desktop.ps1:136` 对 auto-man 执行 `--locked` 构建）。

**交接给 auto-ui（A2R 维护方）——适配点（2026-12-02 实核）。**
- 位置：`auto-ui/crates/auto-ui-runtime/src/ui/ace_a2r_guest.rs` 的 `build_package_module`，`ComponentEventProgram { … }` 初始化（用户核对的主线 `87ffcdcb` 同点）。
- 缺项：必填字段 `scene_values`。定义见 auto-lang `experimental/ace/crates/core/src/source/age_component.rs`（`ComponentEventProgram`，由 Plan 1102 `44f02bda9f` 加入）。
- 取值：`checked` 是 `compile_age_package_event_program` 返回的 [`PackageEventChecked`](../../../auto-lang/experimental/ace/crates/core/src/source/age_package.rs#L873)，应直接透传 `scene_values: checked.scene_values`，与既有 `fields`、`handlers` 等字段同形。
- 上游修复验收：验证场景值经 A2R 包入口进入 DLL 并可按源读回，同时复跑无场景值的普通包。064 自己的真桌面派发与关窗回收仍按原条件复验。
- 知会 auto-lang Plan 1102 维护方：1102 已在 auto-lang 落主（归档），auto-ui 侧适配滞后使其主线编不过；若 1102 后续还要改该字段形状，需同步通知 auto-ui。
- 承接计划：[auto-ui/PLAN-142](../../../auto-ui/docs/plans/archived/142-a2r-package-scene-values.md) **已于 2026-12-02 独立落入 auto-ui `master` 并归档**（交付提交 `936547f75c88de9523d3a1cbd08a04fc465f91db`，`ace_a2r_guest.rs:1085` 透传 `scene_values: checked.scene_values`；V-01 `--locked` 及默认构建、V-02 普通包回归、V-03 静态 2D 层级场景 6 坐标真实 DLL 读回与空占位负控制均经独立复核通过；`auto-ui` 主线 `Cargo.lock` 在该提交下已自洽）。解锁条件 ① 及 `auto-ui` 侧锁已满足；`auto-man` 的 `Cargo.lock` 仍沿其维护线处理，待就绪后由 064 变基重验。

**交接给 auto-man（锁）与 auto-ui（锁）维护方。** 两仓 master 的 `Cargo.lock` 相对其源过期：auto-man `+152/−3`（新增 ACE 闭包包与 `auto-ape`，含 `ace-session-host`/`auto-ace-session`），auto-ui 在 `4977f40e` 时为 `+19/−1`（同类两项）。当前主线在组内按 `--locked` 构建须先由各自仓补提交锁。

**064 等待态与解锁条件（2026-12-02 结存）。**
- 切片：auto-os `plan-064-dev` @ `e69caf3`（5 提交）、auto-ui `plan-064-dev` @ `32f650a5`（6 提交），均**未落主**；组树六仓全部 clean，auto-man 的临时锁刷新已还原（只用于诊断，不留存）。
- 首切片验收结论**保留有效**（变基前变基等价性已核，变基后复验被上游漂移阻断）：os 缺省 31、ace-min 32＋2＋4、auto-ui 会话 22、tools 入口 4、真实桌面 e2e 2 passed（`pass:true`、`close_reclaim_ok:true`）；四轮独立复审，生产缺陷全部关闭，`755a4994` 未经独立复审（用户已确认接受）。
- **解锁条件（两项上游落主）**：①auto-ui A2R 维护方在 `master` 补齐 `scene_values` 并验证包入口场景值传递；②auto-man/auto-ui 各自的 `Cargo.lock` 由其维护方补提交（使 `--locked` 在主线成立）。
- **解锁后的动作（按原授权，无需再开独立复审）**：重新对齐同组主线（两仓切片变基到最新主线，兄弟重钉）→ 复跑入口与会话隔离、OS 缺省与 ACE 构建、真实桌面派发与关窗回收 → 全绿后**先合 auto-ui，再合 auto-os**（auto-os 带 iced 补丁与锁）→ 收据只签「真实桌面的 ACE 派发切片」，`B-HOST-I` 整任务保持待办，生产 `apps.manifest` 继续无 `launch:"ace"` 条目。
- 主线位置记录：切片基底 auto-ui `d12a0865`／auto-os `167fc1e`；结存时主线已前移至 auto-ui `87ffcdcb`／auto-os `5d77980`——解锁复验时**以当时最新主线为准重新变基**，上表数字需重取。

2026-12-02 stage: work（上游前置解除；用户授权 auto-man 锁维护）| outcome: pass | ①**auto-ui PLAN-142 已落主**：修复提交 `936547f7`「forward checked scene_values in build_package_module」，已核为 master 祖先（master 现 `b262c4b7`）。②**auto-man 锁**：核对归属——master 仍 `c4f4842`、无计划承接、主检出那份未提交 `Cargo.lock` 是**不完整**的旧解析（缺 `auto-ape` 等）。按授权在**独立干净工作树**（`.wt/lock-064`，同组兄弟 auto-lang `2f74b5c913`／auto-ui `b262c4b7`／auto-web `5d97406`／auto-down `ae969d0`）以现有锁为起点离线解析：**+152/−3**，仅新增 ACE 闭包包（ace-session-host、auto-ace-session、auto-ape、ambient-authority、cap-*、fs-set-times、io-extras、io-lifetimes、maybe-owned、rustix-linux-procfs、winx）与一处 base64 依赖边，既有包零改版；**仅 `Cargo.lock`**，未改 `Cargo.toml`/源码/依赖策略。验证：`cargo metadata --locked --offline --format-version 1` OK；`cargo build --locked -p auto --bin auto --features mpv-widget`（`desktop.ps1` 的 Iced 源构建）**exit 0，1m40s**。独立提交 **`7c3fd82`** 以 **ff-only** 落入 auto-man `master`（现 `7c3fd82`）。主检出那份他人 WIP 已双份留档（`plan-artifacts/plan-064/auto-os/auto-man-main-checkout-lock-wip.txt`）后清理 stash；核过两种锁在 `--locked` 下均可解析，落主版本为准。锁维护工作树经 `wt-guard` clean 后移除，五仓无残留引用。 | next：重新对齐同组主线 → 变基两仓切片 → 全量复验。

2026-12-02 stage: work（重对齐＋变基＋复验）| outcome: pass | 同组来源：auto-lang `c8ff003bf8` / auto-ui `b262c4b7`（含 142 修复）/ auto-web `5d97406` / auto-man `7c3fd82` / auto-down `ae969d0`。变基：auto-ui 6 提交 `d12a0865→b262c4b7`、auto-os 5 提交 `167fc1e→622c650`，均无冲突；切片逐文件行数与变基前一致（session.rs 500+0、host.rs 34+1、run_vm.rs 182+23、ace_host.rs 482+0 等）；auto-os 锁随新主线新增 `auto-ape`（+14/−0，切片内第 6 个提交 `5d661a8`）；五区 `--locked --offline` 元数据全 OK。**复验（变基后终态）**：auto-ui 入口 **2**、会话派发 **22**；os 缺省 **31**（＋`ace_desktop` 2 gated）；os ACE **32＋2＋4**；真实桌面 e2e **2 passed**（9.65s，`registry=2`、双 App 独立 pid/slot/hwnd、关闭回收 `pass:true`）。经 `desktop.ps1 -Track iced -AceMin` 三产物构建＋候选盖章全绿。

2026-12-02 stage: merge（首切片落主）| outcome: pass | **auto-ui `master` @ `b6fcea12`**（ff-only 6 提交：5c07f194 → bcc6e84b → 56d81933 → 46ddc568 → 20979f73 → b6fcea12）；**auto-os `main` @ `5d661a8`**（ff-only 6 提交：07304a2 → 4122f4c → a864f2a → 65d91f6 → ebc725c → 5d661a8）。落主后主检出复核：`--locked --offline` 元数据 OK、缺省 **31**、ACE **32＋2＋4** 全绿。两仓主检出的未提交文档改动（auto-ui 起草 137–141、auto-os 既有研究/设计稿）均未触及改面，原样保留。

**收据范围（仅此切片）。** 本收据只签「真实桌面壳的 ACE 派发」这一成片：`apps.manifest` 声明 `launch:"ace"` 的 App 经宿主启动器拉起为独立子进程、真实窗口按 pid 收编为桌面原生槽位、关闭回收、错二进制具名拒、全程无旧 VM 回退。**不签**：`B-HOST-I` 整任务（余量＝替旧 core 执行依赖、daemon 重连、主题/pin/launch ID 保持、完整双 Host、`desktop.ps1` 启动段、非 Windows、A2R/AC 车道选择）仍为待办；生产 `apps.manifest` 继续**无**任何 `launch:"ace"` 条目；桌面壳（shell pack）与未迁移 App 继续走旧 VM。`755a4994` 的第 3/4 轮测试隔离修复**未经独立复审**（用户已确认接受）。上游两仓的锁已由各自维护方落主（auto-man `7c3fd82` 为本计划按授权做的独立维护；auto-ui 侧随主线 `b262c4b7` 自洽）。

2026-12-02 stage: work + review + merge（B-HOST-I/V/R 第二切片：单实例激活／关闭重开／daemon 重连／主题与 pin 保持／A2R-AC 车道选择／常规 iced 轨默认带 `ace-vue` 与候选盖章／真实产品 App `011-calculator` host fixture／`desktop.ps1 -CandidateDir`＋私有 rqhost 双 Host 腿）| PLAN-064 r8 | outcome: **pass**（独立 `B-HOST-R` 两轮复核通过，ff-only 落主）| worktrees: `D:/autostack/.wt/os-064/auto-ui` @ `plan-064-dev`、`D:/autostack/.wt/os-064/auto-os` @ `plan-064-dev`（均保留续 B）| dependency_revisions: lang `c8ff003bf8` / web `5d97406` / man `7c3fd82` / down `ae969d0` | **交付提交**：**auto-ui `master` @ `bead68c4`**（ff-only 2 提交，基线 `c8d370d3`：接缝 `session.rs` 增 `AceAppRecord.generation/activations/daemon_url`、`request_ace_launch` 运行期启动队列、单实例聚焦递增 `activations` 并重发台账、3 条新单测）；**auto-os `main` @ `452022f`**（ff-only 2 提交，基线 `30a89c6`：`ace_host.rs` `resolve_engine` 接受 `ace|a2r|ac` 具名拒 `vm`/旧名、`Probe` 补 `activate`/`reopen`/精确 `closed_pid`/主题与 `dock_pinned` 快照、`desktop.ps1` 与 `desktop.sh` 常规 iced 轨默认 `ace-vue`＋`Invoke-DesktopStamp`/`desktop_stamp` 盖章与失败拦截、`ace_desktop.rs` 扩至 5 条真实桌面腿含真实产品 App `011-calculator` host fixture 与 `desktop.ps1 -CandidateDir`＋`AUTO_DESKTOP_RQHOST=1`＋回环 `/api/health` daemon）。

**独立复审（B-HOST-R，独立只读 subagent，同树停写）。** ①第 1 轮核 `auto-ui 6cf3aca9`／`auto-os a003c7c`：`needs_fix`——生产代码全部确认干净（r8 接缝范围、单实例/代际/`daemon_url` 无陈旧态、`resolve_engine` 具名拒、`desktop.ps1`/`desktop.sh` 同步与 14/14 绿），指 2 处测试隔离缺陷：**P1** `launch_ace_daemon_probe_reconnects_after_offline` 未取 `ENV_DAEMON_TEST_LOCK` 与同文件 `launch_app_daemon_*` 并行竞争 `AUTOOS_DAEMON`；**P2** `ace_desktop.rs` 仅部分用例隔离 `AUTOOS_DESKTOP_CONFIG` 且经无锁 `EnvGuard` 改父进程 env。②修复提交（仅测试）：`auto-ui 80696614` 先取 `ENV_DAEMON_TEST_LOCK` 再快照 `ENV_DAEMON`（混合并发压测 **50/50** 绿）；`auto-os 23b8e16` 删 `EnvGuard` 全部子进程 env 直挂 `Command`、恒隔离 `AUTOOS_DESKTOP_CONFIG`、非篡改腿显式 `env_remove("AUTO_OS_ACE_CANDIDATE_MANIFEST")`。③第 2 轮同复审人定向复核：`pass`（P1/P2 闭环、生产代码零触碰、`rustfmt --check` 零 diff）。变基对齐最新主线（`auto-ui c8d370d3` 含 PLAN-141、`auto-os 30a89c6` 含 OS-093 归档）零冲突后复跑全绿落主。

**本会话模块/范围耗时与新用例<=10s 门实测（变基落主终态，空闲机 occupancy=0，dev/debug 档，`CARGO_INCREMENTAL=0`）：**

| 模块/实际范围 | 结果（执行/排除） | 测试耗时 | 备注 |
|---|---|---|---|
| `auto-ui-runtime --features ui-iced,ace-bridge --lib`（ACE 会话＋daemon 筛选） | **27 passed / 0 failed**（3095 filtered） | 0.65s | 含新增 3 例；混合 `ENV_DAEMON` 并发压测 50/50 绿 |
| `os-desktop --locked`（缺省） | **32 bin + 5 gated(ace_desktop) passed** | 11.08s | 含新增 `p064_engine_selection_accepts_ace_a2r_ac_and_refuses_legacy` |
| `os-desktop --features ace-min --locked` | **33 bin + 5 gated + 4 ace_min passed** | 11.18s + 1.45s | 复验全绿（`a003c7c` 实跑，第二轮仅改 `ace_desktop.rs` 未影响） |
| `scripts/tests/test_desktop_launcher.py`（ps + bash） | **14 passed / 0 failed** | 17.94s | 含新增 `test_failed_stamp_blocks_launch` 及 `ace-vue`/盖章断言 |
| `scripts/desktop.ps1 -Track iced/vue -DryRun` | **2/2 exit 0** | <1s | 组内三根与 `--locked` 解析核验 |
| `AUTO_OS_ACE_DESKTOP_E2E=1 cargo test -p os-desktop --test ace_desktop -- --test-threads=1` | **5 passed / 0 failed** | 27.97s | 另记一次机器并行竞争（`plan-023`+`lang-984`）下同组耗时 44.92s（11.16–13.94s），空机复测全在门内 |

| 新增/扩展用例 ID | 行为与独立判据 | 档位 | 空闲机实测 | <=10s 门 |
|---|---|---|---|---|
| `session::tests::ace_dispatch_tick_drains_requested_launches_after_boot` | `boot_launch` 一次交付后 `request_ace_launch` 下一拍消费且不重复 | debug | <0.05s | pass |
| `session::tests::launch_ace_single_instance_focuses_without_respawn` | 已 Docked 实例再启聚焦原槽位、`activations` 1→2、启动器零调用 | debug | <0.05s | pass |
| `session::tests::launch_ace_daemon_probe_reconnects_after_offline` | 在线→离线→在线重连不缓存陈旧态（`ENV_DAEMON_TEST_LOCK` 串行） | debug | <0.05s | pass |
| `ace_host::tests::p064_engine_selection_accepts_ace_a2r_ac_and_refuses_legacy` | CLI>env 选 `ace|a2r|ac`，拒 `vm`/`legacy`/空/未知不回退旧 VM | debug | <0.05s | pass |
| `test_desktop_launcher::test_failed_stamp_blocks_launch` | 候选盖章非零退出阻断桌面启动（ps + bash 双轨） | python | ~1.3s | pass |
| `ace_desktop::p064_real_desktop_two_ace_apps_dock_isolate_close_reclaim` | 双隔离＋单实例聚焦＋关闭回收＋重开代际 2＋manual 深色主题与 `dock_pinned` 保持 | debug | 6.974s | pass |
| `ace_desktop::p064_real_desktop_product_app_calculator_fixture` | 真实产品 App `011-calculator`（含 `prog_util.at`+`vendor`）作 host fixture 收编/聚焦/关闭回收 | debug | 7.362s | pass |
| `ace_desktop::p064_real_desktop_candidate_script_rqhost_and_daemon` | `desktop.ps1 -Track iced -CandidateDir`＋`AUTO_DESKTOP_RQHOST=1` 私有 rqhost＋回环 `/api/health` daemon 首启/重开 `hits=2` | debug | 7.684s | pass |
| `ace_desktop::p064_real_desktop_tampered_candidate_is_refused` | 篡改候选清单具名拒、零子进程、零旧 VM 回退、非零退 | debug | 3.047s | pass |
| `ace_desktop::p064_real_desktop_invalid_engine_is_refused` | `--ace-engine vm` 具名拒、零子进程、零旧 VM 回退、非零退 | debug | 2.870s | pass |

**阶段收据边界（诚实）。** 本切片起，**HOST 已满足 App 批次 A01–A30 消费前置**（支持 `launch:"ace"` 真实产品 App 收编、单实例聚焦、关闭重开、daemon 重连、主题/pin/launch ID 保持、候选身份核验、常规 `desktop.ps1 -Track iced` 自动构建 `ace-vue` 并盖章、`-CandidateDir`＋私有 rqhost 双 Host 入口）。`B-HOST-I/V/R` 整任务框继续留开至 B-ASSEMBLY 阶段收口：余量＝①卸载 `os-desktop` 对 `auto_lang_core` 旧 VM 的依赖（须待 `shell/` 桌面包与全部 App 迁离旧 VM 后方可移除）；②Vue 桌面轨非 DryRun 实跑；③A2R/AC 实窗消费者腿（待 App/ASSEMBLY 产出对应 `.a2rmod`/`.acmod` 模块）。生产 `apps.manifest` 保持零改动，待 A01–A30 逐批验收通过后再按批更新。

`stage: goal | plan_id: PLAN-064 | plan_revision: r8 | round: 3 | from: work→review(B-HOST-R)→merge(phase fold) | to: work(A11/A12 BASIC batch) | status: executing 1/103 | outcome: pass | worktree: D:/autostack/.wt/os-064/auto-os | commit: auto-ui bead68c4 / auto-os 452022f | next: work(B-A11-I)`

2026-12-02 stage: work + review + merge（**B-A11 `011-calculator` 完整迁移、独立复审与组合交付**）| PLAN-064 r8 | outcome: **pass** | **交付来源**：`D:/autostack/auto-calc` `main` @ **`6858886`**（已推送 `origin/main`；基线 `3159a0f`，仅增 `tests/ace_acceptance.py` 15 例与 `README.md` 固定命令，`src/front/**` 与 `pac.at` 零侵入改动）；**AutoOS 组合**：`apps/auto-calc` gitlink 升级至 detached `6858886`、`apps.manifest` 中 `011-calculator` 切换为 `"launch": "ace"`、`scripts/check-app-submodules.ps1` 返回 `manifest_repo_entries=29 missing_pac_at=0 healthy`。**固定验证命令**：`AUTO_UI_TOOL_BIN=<candidate>/auto-ui-tool.exe python -m unittest discover -s tests -p ace_acceptance.py -v`（候选工具来自 `os-064` 组 `auto-ui bead68c4` + `auto-lang c8ff003bf8`，零测试内隐式编译）。**独立复审（B-A11-R，独立只读 subagent）**：①第 1 轮核 `9564ce5` → `needs_fix`（指出 3 处 P1 断言力度：括号忽略未区分、`Clear` 被后续 `Digit` 掩盖、`lifecycle` 未逐字段断言 `closed/applies/late_dropped/generation`，及 3 处 P2）；②修复提交 `6858886` 全部闭环（`t6a` 钉 `2+3*4=14`+`expr_line`、`t6b` 钉 `(2+3)/100=0.05` vs 去括号 `2.03`、`t10b` 直测 `[2,/,0,=,C]` 并经 `dispatch_log[3]` 证先报错后清空、`lifecycle` 逐字段断言、`run_ace_window` 统一断言 `engine=="package"`、`README` 精确区分单测与 OS 宿主）；③第 2 轮同复审人空闲机实跑 8 条修复用例全绿（5.36s–9.39s，全套 15/15 空闲机 0.076s–9.617s 均 `<=10.000s`），终判 **`pass`**。**支持格边界（诚实）**：ACE Iced/AV 包面全绿（含 B-HOST 真实桌面 `p064_real_desktop_product_app_calculator_fixture` 收编/单实例激活/关闭回收 7.362s）；ACE Vue（`AUTO_UI_ACE_VUE=1`）受上游单文件 widget 车道限制（`use prog_util:`+`computed`+`bind`）具名返回 `ace.vue-lane-unsupported`（`auto-ui/examples/ui/011-calculator` 同复现，无静默回落旧道），记待上游 Vue 包面车道补齐后复验。

`stage: goal | plan_id: PLAN-064 | plan_revision: r8 | round: 4 | from: work(B-A11-I/V)→review(B-A11-R)→merge(app+gitlink+manifest) | to: work(B-A12-I) | status: executing 4/103 | outcome: pass | worktree: D:/autostack/.wt/os-064/auto-os | commit: auto-calc 6858886 / auto-os(apps.manifest+gitlink) | next: work(B-A12-I)`

2026-12-02 stage: work + review + merge（**B-A07 `038-minesweeper` 完整迁移、独立复审与组合交付** + **A12/A06/A14/A27 上游阻塞实探记账**）| PLAN-064 r8 | outcome: **pass（B-A07）** | **交付来源**：`D:/autostack/auto-minesweeper` `main` @ **`d73328b`**（已推送 `origin/main`；基线 `6873674`，仅增 `tests/ace_acceptance.py` 9 例与 `README.md` 固定命令，`src/front/**` 与 `pac.at` 零改动）；**AutoOS 组合**：`apps/auto-minesweeper` gitlink 升级至 detached `d73328b`、`apps.manifest` 中 `038-minesweeper` 由 `launch:"vm"` 切换为 `"launch": "ace"`、`scripts/check-app-submodules.ps1` 返回 `manifest_repo_entries=29 missing_pac_at=0 healthy`。**独立复审（B-A07-R，独立只读 subagent）**：首轮 `pass`（零 P1；9/9 全绿 22.48s，单测 0.069s–3.108s 均 `<=10s`；核过确定性 LCG 布雷、23 步泛洪判胜 `won`/`😎`、踩雷判负 `lost`/`😵`、三类坏动作全状态零变化、三档难度、双实例 `'🚩'` 隔离、close/late/reopen 与 `AUTO_UI_ENGINE=vm` 具名拒、全部 `engine=="package"`）。**支持格边界（诚实）**：ACE Iced/AV 包面全绿；ACE Vue（`AUTO_UI_ACE_VUE=1`）`auto gen -r vue` 生成 31 文件受检 `<AcePackageView />`，但复审定位上游 `auto-ui/crates/auto-ui-compiler/src/style/base_defaults.rs:138-141` `render_defaults_js` 发射双逗号（`,,`），待上游修复后复验浏览器构建。

**实探阻塞台账（遇阻登记原入口、首错与责任方，不改业务绕过，继续后续已就绪 App）：**
- **B-A12 `012-clock`**（`D:/autostack/auto-clock/src/front/app.at`）：单文件 AV 组件车道（`engine:"av"`）秒表与计时器 `Tick` 可跑，但点击任何 `str` 参数消息（`SelectTab(str)` / `SetDialMode(str)`）均报 `Infra("entry argument #0 has kind str, param slot type 4 — admission violation")`（`auto-lang/experimental/ace/crates/av-core/src/av.rs:4642`）并回滚状态，无法切换 tab/表盘；责任方 `auto-lang`/`auto-ui` AV 组件车道（另 W3-A2R 格原已转出 PLAN-1172）。
- **B-A06 `036-tetris`**（`D:/autostack/auto-tetris/src/front/app.at`）：`auto-ui-tool --internal-vm-exec-ace` 首错 `source.age.store-import: cannot project Store declarations in app::tetris_store: source.syntax: expected fn, found store`；责任方 `auto-lang`/`auto-ui` Store 投影器。
- **B-A14 `014-weather`**（`D:/autostack/auto-weather/src/front/app.at`）：首错 `source.type-mismatch: app::app:954:19: field access requires a record-typed value, found future`；责任方 `auto-lang`/`auto-ui` ACE `future`/HTTP 投影。
- **B-A27 `024-charts`**（`D:/autostack/auto-charts/src/front/app.at`）：首错 `source.syntax: expected fn, found design @Span { start: 1738, end: 1744 }`；责任方 `auto-lang`/`auto-ui` `design` 块语法/预处理。

**2026-12-02 全分母 ACE 首探（30 个登记 App × `auto-ui-tool --internal-vm-exec-ace`，即 B-HOST 派发子进程的实际入口；候选 = `auto-ui bead68c4` + `auto-lang c8ff003bf8`）。** 结论：**仅 3 例直接就绪**——`011-calculator`（已交付）、`038-minesweeper`（已交付）、`auto-scape`（`engine:"package"`，但独立 clone 存在他人 WIP 且交接格前置 `A30` 受阻）；`030-video-player` 已通过编译并进入运行期，仅缺回环媒体代理基址（`http.client: unsupported url scheme: /api/media/scan`，正进一步核实 `A20` 媒体代理接缝）。其余 26 例在该入口被具名拒绝（无静默回退）。逐例首错（原入口、首错、责任面）：

| App | 首错（`VM_SESSION_FATAL:` 后） | 责任面 |
|---|---|---|
| A01 kanban | `source.age.component-event: on St_LoadCurrent assigns undeclared model field meta` | 包面 store→model 字段绑定 |
| A02 auto-musk | `widget compile thread panicked` | 编译器 panic（须上游定位） |
| A03 jade-garden | `source.age.back-api: missing back/api.at` | 外部 `../../back` 契约发现 |
| A04 auto-term | `source.unsupported: use is not part of this source profile` | 单文件组件车道不支持 `use` |
| A05 solitaire | `.store.waste_card is not a field of the store declaration (S1)` | store 字段投影 |
| A06 tetris | `cannot project Store declarations in app::tetris_store: expected fn, found store` | store 投影器 |
| A08 launcher / A09 syslog / A23 paint | `source.age.structure: expected spacer at the declared bare-tag slot` | 裸标签槽语法 |
| A10 jade-edit | `text.invalid-escape: escape \u expects {` | 文本转义 |
| A12 clock | `entry argument #0 has kind str, param slot type 4 — admission violation`（`av.rs:4642`） | 单文件 AV 组件车道 `str` 参 |
| A13 todo | `source.syntax: module app::types: expected field or method, found link` | 模块成员语法 |
| A14 weather（产品 clone）/ A24 monitor | `field access requires a record-typed value, found future` | `future` 字段读（示例 014 在本入口就绪，产品 clone 含 HTTP 调用） |
| A15 notes | `source.unsupported: view is not part of this source profile` | 单文件组件车道（示例 015 另报 `DynTypeMismatch`） |
| A16 calendar | `cannot project Store declarations ...: a widget handler cannot return a value` | store 投影 |
| A17 chat | `source.syntax: expected fn, found widget` | 多单元模块语法 |
| A18 reader | `on St_ImportBook assigns undeclared model field last_import` | store→model 字段绑定 |
| A19 blog | `source.age.handler-message: unknown widget message LoadPubs` | 跨单元消息可见性 |
| A20 video | 运行期 `http.client: unsupported url scheme: /api/media/scan` | 回环媒体代理基址（正核实） |
| A21 music / A27 charts | `no local named self in scope` / `expected fn, found design` | 闭包捕获 / `design` 块 |
| A22 photos / A26 explorer | `local l0 has text type str; text types exist only in the text-i32-draft profile` / `expected node at the declared node slot` | 文本类型档 / 槽语法 |
| A25 database | `source.view-escape: a whole owned element is a view, not a value` | 视图逃逸检查 |
| A28 os-config | `src/back/api.at: undeclared endpoint cfgField` | back 契约端点 |
| A29 auto-scape | ACE 包面 `rc=0 frames=12 err=[]`，但 `D:/autostack/auto-scape` 含他人 WIP 且下载交接前置 `A30` 受阻 | 待 WIP 清场与 A30 解阻 |
| A30 auto-get | `source.lex: unknown character \`` | 词法（反引号） |

**关键判定（交上游 `auto-ui-tools` / `ace_node_desktop` / `auto-lang`）**：同一候选工具对 `auto-ui/examples/ui` 示例源在 `--internal-vm-exec-ace` 入口下同样大面积拒绝（015 `DynTypeMismatch`、029/027 `search_filter_util: fn is not part of this source profile`、024 `no local named self`、016 `expected fn, found widget`；仅 014 就绪）。上游 W1-AV 签收走的是示例特设路径，不自动等价于桌面派发入口可用。此差异不缩减任何 App 原 AC；本计划按「就绪先行、阻塞记账」继续核 `A20`。

`stage: goal | plan_id: PLAN-064 | plan_revision: r8 | round: 5 | from: work(B-A07-I/V)→review(B-A07-R)→merge(app+gitlink+manifest) | to: work(next ready apps) | status: executing 7/103 | outcome: pass | worktree: D:/autostack/.wt/os-064/auto-os | commit: auto-minesweeper d73328b / auto-os(apps.manifest+gitlink) | next: work(screen A15/A22/A23/A25/A26/A01)`

2026-12-03 stage: work + review + merge（**A20 桌面媒体代理接缝 + B-A20 `030-video-player` 完整迁移、独立复审与组合交付**）| PLAN-064 r8 | outcome: **pass** |
- **桌面派发接缝（`auto-ui master @ efdbe6c7`，经用户裁定授权 064 补齐）**：在 `crates/auto-ui-runtime/src/ui/ace_node_desktop.rs` 为 `pac.at` 声明 `media_root:` 的项目补齐 `resolve_pac_media_decl` / `start_pac_media_proxy_with_env_root` / `PacMediaProxyGuard`（绑定 OS 临时端口替代默认 3358、`Drop` 调用 `remove_app` 摘除路由、`AUTO_MEDIA_ROOT > pac.at` 优先序、经 `prefix_api_url_literals` 仅重写 `Http.*` 相对 `/api/`、非媒体应用恒等零回归）及 `AUTO_UI_SCRIPT` `send` 步骤与 3 条单测（`p064_a20_media_proxy_tests` 3 passed / 0.01s）。经独立只读复审 3 轮关闭 1 P1 + 5 P2（终判 **`PASS` 0 P0/0 P1/0 P2**），基于 `auto-ui master @ 3882c065` ff-only 落主 `efdbe6c7`。
- **产品仓交付（`D:/autostack/auto-video main @ d42318b`，已推送 `origin/main`）**：基线 `0922b44`，仅增 `tests/ace_acceptance.py`（9 例）与 `README.md` 固定命令，`src/front/**` 与 `pac.at` 零改动。固定验证命令：`AUTO_UI_TOOL_BIN=<candidate>/auto-ui-tool.exe AUTO_MPV_LIB=D:/autostack/tools/mpv/libmpv-2.dll python -m unittest discover -s tests -p ace_acceptance.py -v`（零测试内隐式编译）。
- **独立复审（B-A20-R，独立只读 subagent，4 轮终判 `PASS` 0 P0/0 P1/0 P2）**：复审人连跑 2 轮全套 9/9 全绿（Run 1 `46.540s` 单测 `0.081s–7.997s`；Run 2 `49.392s` 单测 `0.084s–8.668s`，全部 `<= 10.000s`，`leftover temp: []`）；覆盖真实 `libmpv-2.dll` 播放、`pre-seek < 2.5s` → `SeekFraction(0.6)` 跳转 `>= 2.9s`、`libmpv` 确认 `OnPlayState(false)` 严格后于 `TogglePlay` 且暂停无漂移、`OnEnded` 自动下一首、损坏文件 `OnMediaError` + `Next` 恢复 6.0s 真实播放与出帧、音量/静音/倍速/主题/队列开关、空媒体库诚实态、同窗双实例状态隔离（`test_06a`）、双进程并发真实 `libmpv` 独立端口解码隔离（`test_06b`）、关闭迟到丢弃与重开代际 2（`test_07`）、全量 `mpv engine created >= 1 && created == dropped (terminate_destroy)` 资源回收，以及 `AUTO_UI_ENGINE=vm` 具名拒绝反例（`test_08`）。
- **真实 AutoOS 桌面派发复核**：使用 `ui-desktop.exe --ace-stamp-candidate` 盖章后的同版候选（含 `auto-ui efdbe6c7`），双产品 App（`030-video-player,011-calculator`）真实桌面派发全绿：`rc=0`、`pass=true`、`all_docked=true`、`isolated_processes_windows_slots=true`、`activate_ok=true`、`close_reclaim_ok=true`、`reopen_ok=true`；子进程日志证实两次拉起分别绑定独立临时回环端口并初始化真实 `libmpv-2.dll`。
- **AutoOS 组合落地（`auto-os main @ 0d2f33b`）**：`apps/auto-video` gitlink 升级至 detached `d42318b`、`apps.manifest` 中 `030-video-player` 切换为 `"launch": "ace"`、`scripts/check-app-submodules.ps1` 返回 `manifest_repo_entries=29 missing_pac_at=0 healthy`。

---

### 2026-12-03 核实收口：A29 只读核验、单文件源准备最小复现与 26 例首错三分账

**1. A29 (`auto-scape`) 只读核验（零修改脏目录）**
- 组合基线：`apps/auto-scape` gitlink = `6705b30`（`apps.manifest` 为 `"launch": "native"`，`pac.at` 声明 `desktop_render: "queue"`、`desktop_exe: "target/debug/auto-scape.exe"`、`daemon: "auto-get"`）；ACE 包面探针 `src/front/app.at` 曾得 `rc=0 frames=12 err=[]`。
- 独立 clone 现状：`D:/autostack/auto-scape` 位于 `7237233` 且存在他人 WIP（`M docs/design/strategy/ase-m0-delivery-roadmap.md` 及 3 个 `.obj`），本地与 `apps/auto-scape` 均无预编 `target/debug/auto-scape.exe`。
- 只读构建核验：`CARGO_TARGET_DIR=<scratch> cargo build --manifest-path D:/autostack/auto-scape/Cargo.toml --bin auto-scape --locked --offline` 具名返回 `cannot update the lock file D:\autostack\auto-scape\Cargo.lock because --locked was passed`（主检出 `auto-ui`/`auto-lang` 已前移，严禁改写他人脏目录锁文件）。既有 OS077 T-04 已在 `dbb5a96` 留存原生 RQ（51 v2 ops）与独立窗（14 帧）历史收据；本次未重测 RQ/独立窗，下载交接格另前置 `A30 (auto-get)`。
- **恢复条件**：① `D:/autostack/auto-scape` 清理他人 WIP、对齐 `apps/auto-scape` gitlink 并刷新 `Cargo.lock` 使 `--locked --offline` 可构建同版 `auto-scape.exe` 后重验 RQ/独立窗；② `A30` 解除 `source.lex: unknown character \`` 后同版合验下载交接与错凭据拒绝。

**2. 单文件 `prepare_component_source` 差异最小复现与归属判定**
- 差异点：`examples/ace_node_desktop_window.rs:246-248` 在 `prepare_component_source` 失败时静默回退原始源；生产单文件入口 `ace_node_desktop.rs:7729-7731` 具名返回 `ace.desktop/source-prep: <err>`。
- 实测结论（复现夹具持久留存 `D:/autostack/plan-artifacts/plan-064/preserved/single-file-repro/`）：5 个单文件示例（`001-helloworld`/`002-counter`/`005-login`/`010-contact-form`/`012-clock`）与全部 30 个产品 App 中 **0/30** 触发 `ace.desktop/source-prep:`；且 5 个示例在 `auto-ui-tool --internal-vm-exec-ace` 均 `rc=0`。
- **真正卡住 5 个单前端文件产品 App 的生产入口缺陷（归属 `auto-ui`）**：`crates/auto-ui-tools/src/run_vm.rs:117` 的 `has_sibling_units(entry)` 仅检查 `src/front/` 下是否有第二个 `.at` 文件，未识别 `src/back/api.at` / `photo_root:`，导致 **`A04 (auto-term)`、`A22 (029-photo-gallery)`、`A23 (031-paint)`、`A26 (027-file-manager)`、`A27 (024-charts)`** 被误派进单文件 AV 车道（`ace node desktop lane:`）而非包面 `load_app`（且绕过 `prepare_checked_back_topology` / `register_checked_photos`）。

**3. 剩余 27 项逐项三分账与恢复条件（明确不以 `auto-ui/103` 整包归档作 064 总前置）**

说明：30 个登记 App 中 **3 项已交付**（`A11` `auto-calc@6858886`、`A07` `auto-minesweeper@d73328b`、`A20` `auto-video@d42318b`，均已切 `launch:"ace"`）；其余 27 项按实际首错归为三账，**上游每修通一类即恢复对应批次，无需等待 `auto-ui/103` 归档**（`auto-ui/103` 仅与俯视 2D AC/A2R 触碰消费相关，只按需关联 `A06/A23` 的 2D 扩展格，不阻断其余任何批次）：

| 归属桶 | App 列表 | 实际首错 / 阻塞事实 | 责任方与恢复条件 |
|---|---|---|---|
| **① 生产入口（5 项，入口缺陷已修）** | `A04 auto-term`、`A22 029-photo-gallery`、`A23 031-paint`、`A26 027-file-manager`、`A27 024-charts` | **[AutoUI PLAN-146](../../../auto-ui/docs/plans/archived/146-os064-ace-desktop-package-entry.md) 已落主（`auto-ui master @ 5306915b`）**：五项均已证实离开单文件车道、进入包准备并到达 `NodeDesktopBridge::load_app`（A22 `photo_registered=true`、A26 `file_access_granted=true`）；五项现各自止于独立包面编译/词法首错（A04 `expected fn, found widget`、A22 `no local named Storage`、A23 `no local named self`、A26 `escape \u expects {`、A27 `expected fn, found design`） | 按下方 **PLAN-146 回填五项入口收据**逐项跟进对应语言/源准备/App owner 修复后，OS-064 以 `auto-ui >= 5306915b` 重钉候选恢复各批 I/V/R（A23 的 Topdown2D AC/A2R 触碰扩展仅在实际适用时消费已归档 `auto-ui/103` `a3114d22`）。 |
| **① 生产入口（续）** | `A03 jade-garden` | `source.age.back-api: missing back/api.at`（后端在外部 `../../back` 而非 `front/auto/src/back/api.at`） | **`auto-ui` / `auto-down`**：支持外部 `daemon` 契约解析或对齐 `jade-garden` 包布局后恢复 |
| **② 编译 / 投影 / AV-Core（20 项）— 单文件 AV 车道（3 项）** | `A12 012-clock`、`A08 028-launcher`、`A09 039-syslog` | `A12`：`av-core/src/av.rs:4642` `entry argument #0 has kind str, param slot type 4 — admission violation`；`A08/A09`：`source.age.structure: expected spacer at the declared bare-tag slot` | **`auto-lang` (`av-core` / `ace-core`)**：单文件 AV 车道支持 `str` 参消息与裸标签槽（或开放单文件包面路由）后恢复 |
| **② 编译 / 投影（续）— 包面 Store/模型/消息（6 项）** | `A01 kanban`、`A05 037-klondike`、`A06 036-tetris`、`A16 016-calendar`、`A18 018-book-reader`、`A19 023-realworld` | `A01/A18`：store→model 未声明字段绑定（`meta`/`last_import`）；`A05`：`.store.waste_card` 未入 store 声明；`A06`：`expected fn, found store`；`A16`：`a widget handler cannot return a value`；`A19`：`unknown widget message LoadPubs` | **`auto-lang` (`ace-core`) / `auto-ui-compiler`**：补齐包面 Store 字段/方法/跨单元消息投影后按批恢复（`A06` 2D 扩展格另可按需挂 `auto-ui/103`） |
| **② 编译 / 投影（续）— 包面语法/类型/`future`/词法/panic（11 项）** | `A02 auto-musk`、`A10 jade-edit`、`A13 013-todo`、`A14 014-weather`、`A15 015-notes`、`A17 017-chat`、`A21 020-music-player`、`A24 025-sys-monitor`、`A25 026-database`、`A28 os-config`、`A30 auto-get` | `A02`：`widget compile thread panicked`；`A10`：`text.invalid-escape: \u`；`A13`：`expected field or method, found link`；`A14/A15/A24`：`future` 类型不匹配（字段读/期望 list）；`A17`：`expected fn, found widget`；`A21`：`no local named self`（媒体代理 `efdbe6c7` 已就位，修 `self` 即通）；`A25`：`source.view-escape`；`A28`：`undeclared endpoint cfgField`；`A30`：`source.lex: unknown character \`` | **`auto-lang` / `auto-ui-compiler`**（`A28` 另核 `os-config` 后端端点声明；`A02/A15/A17/A30` 同步挂各自 daemon 服务前置）：每修通一类即恢复对应批次；其中 **`A30` 反引号词法修复同时解锁 `A29` 下载交接** |
| **③ 产品依赖 / 独立 clone WIP（1 项主阻塞）** | `A29 auto-scape` | 见上节只读核验（clone WIP + 锁过期缺 `auto-scape.exe` + 交接待 `A30`） | **`auto-scape` owner + `A30`**：清 WIP/刷锁/对齐 gitlink + `A30` 解除后恢复 |

---

### 2026-12-03 阶段暂停恢复收据（PLAN-064 保持 `status: executing`，`10/103`）

- **已交付且已落主提交**：
  - `auto-ui master`：`bead68c4`（B-HOST 会话/单实例/daemon 重连）→ `efdbe6c7`（A20 受检回环媒体代理与 `send` 剧本步）。
  - `auto-os main`：`452022f`（B-HOST 桌面宿主/引擎策略/盖章/`ace_desktop` 5 E2E + `test_desktop_launcher` 14 测）→ `414c616`/`98fb98f`/`ecb4257`（B-A11 `011-calculator`）→ `c8df26e`/`6a5fd4f`（B-A07 `038-minesweeper`）→ `bcb15f3`（30 App 首探台账）→ `0d2f33b`（B-A20 `030-video-player`）→ 本恢复收据提交。
  - 独立产品仓已推送 `origin/main`：`auto-calc @ 6858886`、`auto-minesweeper @ d73328b`、`auto-video @ d42318b`（对应 `apps.manifest` 均已切换 `"launch": "ace"`，`check-app-submodules.ps1` `manifest_repo_entries=29 missing_pac_at=0 healthy`）。
- **暂停时点兄弟仓基线（全部 6 棵 `.wt/os-064/*` 工作树已核 `clean`、`ahead=0`、`wt-guard.ps1` 6/6 clean）**：
  - `auto-os` (`0d2f33b`+本收据)、`auto-ui` (`efdbe6c7`)、`auto-lang` (`c8ff003bf8`，主检出已至 `31510c4e01`)、`auto-man` (`7c3fd82`)、`auto-web` (`5d97406`)、`auto-down` (`ae969d0`)。
- **持久证据与 WIP 备份（清理构建目录时永久保留）**：
  - `D:/autostack/plan-artifacts/plan-064/preserved/`（32 文件，~547 KB）：含 `auto-man-main-checkout-lock-wip.txt`（275 KB）、`single-file-repro/` 最小复现夹具与证据 JSON、`a20-{seek_real4,eof_auto_next,corrupt_error}.json`、`a07-minesweeper.json`、`a29-scape.json`、`vos-a-min-*.json`、`desktop-boot-smoke.log`。
- **计划清理对象**：移除 `D:/autostack/.wt/os-064/{auto-os,auto-ui,auto-lang,auto-man,auto-web,auto-down}` 6 棵工作树与空组目录，并删除可重建目录 `D:/autostack/plan-artifacts/plan-064/auto-os/build`（~31+ GiB）与 `D:/autostack/plan-artifacts/plan-064/auto-video/candidate`（~470 MB）。
- **恢复续做步骤（r9）**：
  1. 五项已接收 [AutoUI PLAN-146](../../../auto-ui/docs/plans/archived/146-os064-ace-desktop-package-entry.md) 的落主版本与原入口收据。按[五个 App 实施跟踪](#五个-app-实施跟踪)推进。A03 外置 daemon、编译/投影批次及 A29/A30 沿上表各自推进。
  2. 有就绪批次时，从各仓主线重建同组工作树 `D:/autostack/.wt/os-064/{auto-os,auto-ui,auto-lang,auto-man,auto-web,auto-down}`（`auto-os`/`auto-ui` 建或复用 `plan-064-dev`，其余 detached 对齐组锁）。五项对齐 146 已验的 `auto-ui >= 5306915b`、SDK、ABI 和受影响依赖，复用前先核原产品源与 gitlink。
  3. 预构建候选（`auto-ui-tool --features auto-ui-runtime/mpv-widget,ace-vue`、`ui-desktop`、`auto`），以 `ui-desktop.exe --ace-stamp-candidate <bin>` 盖章。按 `scripts/desktop.ps1 -Track iced -CandidateDir <bin>` 串行实跑正式桌面。优先验 A26，A22/A27 的适配和准备可并行，A23/A04 按各自上游核实情况接续。
  4. 每个已解阻 App 按各自 I/V/R 做完原业务和适用格：实施 → 独立复核 → 推送独立产品仓 → 更新 OS gitlink/manifest → 运行 `check-app-submodules.ps1`。入口收据随产品证据引用。
  5. 已就绪时推进 `B-HOST-I/V/R` 与 `B-PROOF-I/V/R` 余量。所有适用产品格齐全后关闭 `B-ASSEMBLY-I/V/R`，再按 §8 做整包复审、合入归档与清理。
- **剩余任务**：`93/103`（`B-HOST-I/V/R` 整框余量、27 个剩余 App 各 I/V/R、`B-ASSEMBLY-I/V/R`；已完成 `10/103`：`T-01`、`B-A11-I/V/R`、`B-A07-I/V/R`、`B-A20-I/V/R`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r8 | round: 6 | from: work(A20-seam+B-A20-I/V)→review(auto-ui 3r PASS + B-A20-R 4r PASS)→merge(auto-ui+auto-video+auto-os) | to: pause(executing 10/103, phase cleanup exception) | status: executing 10/103 | outcome: pass | commit: auto-ui efdbe6c7 / auto-video d42318b / auto-os 0d2f33b | next: resume on upstream bucket fixes (production entry run_vm.rs / compiler projection / A29+A30)`

### 2026-12-03 回填：AutoUI PLAN-146 交付与五项入口收据（AC-05 / T-07 交接）

- **落主与规范身份**：
  - 归档计划：[AutoUI PLAN-146](../../../auto-ui/docs/plans/archived/146-os064-ace-desktop-package-entry.md)（`r1`，7/7，`completion_kind: delivered`，Final Review R2 独立只读复核 **`PASS`**，0 P0 / 0 P1 / 0 P2）。
  - `auto-ui master` 交付提交：**`5306915b5c427fa1c3d92c0d02157832fb981f61`**（线性 `--ff-only` 于 `ed7f9201` 之上；由复审提交 `2d70b2d561264d4f3cde394395e03cd8726ad841` 变基得来，首提交 `4d1fad50 → ae885ac8`，`git range-diff` 100% 补丁等价）。
  - 规范增量：`auto-ui/docs/specs/runtime/ace-package-widgets.md`（sha256 `ec8335396dcded731a71ecd8daeb56a600bf36515414cd7287cc4c922446e9c1`，新增 `ACE desktop launcher package-lane routing (PLAN-146)`）。
- **验证依赖组与盖章候选身份**：
  - 同组只读依赖：`auto-lang @ 0d074d13ad28`、`auto-os @ 8cef8678f04b`、`auto-man @ fa216c277b89`、`auto-web @ 5d974063ba0d`、`auto-down @ ab065c6aa387`。
  - 验证盖章候选（`ui-desktop.exe --ace-stamp-candidate`，清单 sha256 `052a1f3252012ed9`）：`auto-ui-tool.exe` blake3 `e7f9dc5fbba4fdb2b592aed37e334aaf35e0ba3e28339cdcb6d846310f4b4a0a`、`ui-desktop.exe` blake3 `c3e357c19971f8c6619f8de091bc777ab9ed5ec8bc99fc5aba3bc7a24bfbb37b`、`auto.exe` blake3 `b0af384614e155191046a1f8acc78104d441e0ad5285da75a21b93cbaa877b9e`。（PLAN-146 临时证据目录已按 2026-10-31 规则于合入删除；OS-064 恢复时从 `auto-ui >= 5306915b` 重建并盖章同版候选。）
  - 正式桌面控制（V-04，`scripts/desktop.ps1 -Track iced -CandidateDir`）：两只覆盖本次分流变更的单前端受控包（`v01-back-only` + `v01-photo-only`）通过真子进程/真帧/停靠/激活/关闭回收/重开代际 2（`pass=true`、`AUTO_UI_ACE_ENTRY_TRACE` 1:1 关联 PID、0 孤儿）及 3 组负控（篡改候选清单、坏拓扑 `carrier-pigeon`、损坏 `pac.at`，零 `inproc` 回退、0 孤儿）；受影响门 `run_vm::` 13/13 (`ace-vue`) + 7/7 (default)、`package_images::plan146_package_images_tests` 1/1、`plan1135_photo_window` 2/2、`plan116_av_app_host` 5/5、`os-desktop --test ace_desktop` 5/5 全绿。
- **五项原产品入口收据与恢复条件（“误派单文件车道”缺陷均已闭合，全部到达 `NodeDesktopBridge::load_app`；真实产品窗与完整 I/V/R 业务验收仍归 OS-064）**：

| App | 冻结源/包身份（sha256 前16） | 旧单文件首错 → 修后已达阶段与宿主服务（`merged` / `split`） | 新独立首错与最小复现 | 责任方、恢复条件与重跑入口 |
|---|---|---|---|---|
| **A04 · `auto-term`** | clone `ed991dd1` / gitlink `6eb4613b`；`app.at` `f8ae8b9b047cb96c`、`pac.at` `60578399a299428b`、`api.at` `8023b8540697a7a1` | `source.unsupported: use` → `lane=package`、`reasons=["back_api"]`、拓扑准备通过进入 `load_app`（`photo_reg=false`） | `ace node desktop app lane: source.syntax: expected fn, found widget`；`auto-term/app/src/front/app.at:26-33` 裸 `use back.api` + `widget App` | `auto-lang` (`ace-core`) / `auto-ui-runtime` (`ace_source_prep`/`ace_back_api`)；修复后重跑 `AUTO_UI_ENGINE=ace auto-ui-tool.exe --internal-vm-exec-ace D:/autostack/auto-term/app/src/front/app.at`，再由 OS-064 恢复 `B-A04-I/V/R`（双终端 PTY 隔离/中文/resize/子进程退出） |
| **A22 · `029-photo-gallery`** | clone=gitlink `7ce8bd25`；`app.at` `f790245058323ec9`、`pac.at` `fa5975413e79ef25`（`photo_root: ""`）、`api.at` `b320055020c01826` | `verify.local-type: str` → `lane=package`、`reasons=["back_api","photo_root"]`、拓扑与受检照片服务已接线（`photo_reg=true`，`app_id=checked-desktop`）进入 `load_app` | `ace node desktop app lane: source.undefined: app::app:444:43: no local named Storage in scope`；`auto-photos/src/front/app.at:444` 大写 `Storage.get("photo-gallery.favs")` | `auto-lang` (`ace-core`) / `auto-ui-runtime` (`ace_source_prep`) 或 OS-064 `B-A22-I`；修复后重跑 `AUTO_UI_ENGINE=ace AUTO_PHOTO_ROOT=<dir> auto-ui-tool.exe --internal-vm-exec-ace D:/autostack/auto-photos/src/front/app.at`，再由 OS-064 恢复 `B-A22-I/V/R`（相册扫描/缩放/坏图恢复/旧主题与同身份字节） |
| **A23 · `031-paint`** | clone=gitlink `c49ef417`；`app.at` `b2b68debded1989f`、`pac.at` `d6e0f9fe746ba194`、`api.at` `d9a6f777c1958057` | `expected spacer at bare-tag slot` → `lane=package`、`reasons=["back_api"]`、拓扑准备通过进入 `load_app`（`photo_reg=false`） | `ace node desktop app lane: source.undefined: app::app:247:20: no local named self in scope`；`auto-paint/src/front/app.at:247` `while` 内 `if .palette[k] == .cur`（与 A21 同桶） | `auto-lang` (`ace-core` 包面 lowering/checker)；修复后重跑 `AUTO_UI_ENGINE=ace auto-ui-tool.exe --internal-vm-exec-ace D:/autostack/auto-paint/src/front/app.at`，再由 OS-064 恢复 `B-A23-I/V/R`（像素绘制/撤销/保存导出；2D AC/A2R 扩展按需消已归档 `auto-ui/103`） |
| **A26 · `027-file-manager`** | clone=gitlink `e58488df`；`app.at` `d27ce0dddad41243`、`pac.at` `522a5693c7caaf21`、`api.at` `45bfbbb4e924482a` | `expected node at node slot` → `lane=package`、`reasons=["back_api"]`、拓扑准备通过并授出 `file-manager` 文件访问门（`file_access_granted=true`）进入 `load_app` | `ace node desktop app lane: text.invalid-escape: escape \u expects {`；`auto-explorer/src/front/app.at:1250` `if ch == "\u001f" {`（与 A10 同桶） | `auto-lang` (`ace-core` 词法) 或 OS-064 `B-A26-I`（后续原生目录 provider 按需消 `auto-lang/1190`）；修复后重跑 `AUTO_UI_ENGINE=ace AUTO_FILE_MANAGER_ROOT=<dir> auto-ui-tool.exe --internal-vm-exec-ace D:/autostack/auto-explorer/src/front/app.at`，再由 OS-064 恢复 `B-A26-I/V/R`（隔离目录读写/越权拒绝） |
| **A27 · `024-charts`** | clone=gitlink `64c9db54`；`app.at` `f8ec84bc25d11707`、`pac.at` `e07054654b9883fd`、`api.at` `660bac7ccc97857b` | 单文件 `expected fn, found design` → `lane=package`、`reasons=["back_api"]`、拓扑准备通过进入 `load_app`（`photo_reg=false`） | `ace node desktop app lane: source.syntax: expected fn, found design`；`auto-charts/src/front/app.at:26-29` 模块顶层 `design { theme: "Auto" mode: "light" }` | `auto-lang` (`ace-core`) / `auto-ui-runtime` (`ace_source_prep` 顶层 `design`) 或 OS-064 `B-A27-I`；修复后重跑 `AUTO_UI_ENGINE=ace auto-ui-tool.exe --internal-vm-exec-ace D:/autostack/auto-charts/src/front/app.at`，再由 OS-064 恢复 `B-A27-I/V/R`（CSV 加载/系列切换/绘图与导出） |

- **未完业务与归属界线**：五个产品的真实窗业务验收、产品仓回归与推送、`apps.manifest` / gitlink 切换、`check-app-submodules.ps1`、以及 `B-HOST` / `B-PROOF` / `B-ASSEMBLY` 余量继续全部归属 OS-064（进度仍为 `10/103`）。

### 五个 App 实施跟踪

以 [AutoUI 146 正式交付](../../../auto-ui/docs/plans/archived/146-os064-ace-desktop-package-entry.md) 的 `5306915b` 为共同入口基线。五个原入口均已通过包分流，实际首错与候选身份见上方交接收据。

| 执行组 | 原批次 | 下一步 | 逐项验收与解阻归属 |
|---|---|---|---|
| 优先 | A26 AutoExplorer · `B-A26-I/V/R` | 将产品中两处 `\u001f` 改用表示同一标量的 `\u{1f}`，重钉后复验原入口。 | 用隔离目录验列举、复制、移动、重命名、越权拒绝及保留原文件。复现文件宿主缺口后再接 1190 对应切片。 |
| 与 A26 并行 | A22 AutoPhotos · `B-A22-I/V/R` | 照片服务已接线，先核能否用现有受检存储入口承接大写 `Storage.get/set`。 | 验收藏跨重启、相册扫描切换、缩放与坏图恢复。现有入口无法保持持久化时交存储 owner。 |
| 与 A26 并行 | A27 AutoCharts · `B-A27-I/V/R` | 模块顶层 `design` 被拒，先核现有主题声明能否保留独立启动浅色与桌面跟随宿主。 | 验主题、CSV、系列切换、绘图与导出。现有声明无法等价表达时交主题或包前门 owner。 |
| 核实上游 | A23 AutoPaint · `B-A23-I/V/R` | `while` 内字段访问报 `no local named self`，与 A21 并列取最小例。 | 共因成立再交 AutoLang 共用修复。恢复后验像素、撤销和保存重开。适用 2D 扩展格消费已归档的 AutoUI 103。 |
| 核实上游 | A04 AutoTerm · `B-A04-I/V/R` | `use back.api` 与 `widget App` 在包面触发 `expected fn, found widget`，先核 1190/T-05 对原入口的覆盖。 | 按剩余缺口交包导入或 PTY owner。恢复后验 PTY 输入输出、中文、resize、双终端隔离和退出。 |

按 App 分别更新候选版本、首错、承接方和 I/V/R 收据。每项独立验收与交付，A26/A22/A27 沿现有产品批次推进。上游缺陷经复现定责后，再登记相应修复计划。

**2026-12-03 UI-146 完工后 OS-064 独立复验实测（同组重建候选：`auto-ui @ 869f038c` 含 `5306915b` + `auto-lang @ ecbc878765` + `auto-os @ 8cef867`）：**
- **五项包分流全确认**：`A04/A26/A22/A23/A27` 在 `AUTO_UI_ACE_ENTRY_TRACE` 下 5/5 进入 `lane=package` → `loader_entered`（`A26 file_access=true`、`A22 photo_reg=true`），UI-146 入口分流修复全部实证成立。
- **沙盒副本穿透首错复验（零改动真实产品仓）**：证实 `A26/A22/A27/A04` 均非仅 App 侧表层语法问题，表层首错后方立即命中上游 `ace-core` 编译/类型/包面解析阻断，现阶段**五项均不可直接完成真实业务验收**：
  - **A04 (`auto-term`)**：`lane=package` (`back_api`) → `source.syntax: expected fn, found widget`（沙盒去掉裸 `use back.api` 后仍同错）。
  - **A26 (`027-file-manager`)**：`lane=package` (`back_api`, `file_access=true`) → 原首错 `text.invalid-escape: escape \u expects {`（`app.at:1250`）；沙盒将 `\uXXXX` 改为 `\u{XXXX}` 后立即命中 **`source.syntax: expected fn, found widget`**（与 A04/A17/A27 同桶）。
  - **A22 (`029-photo-gallery`)**：`lane=package` (`back_api, photo_root`, `photo_reg=true`) → 原首错 `no local named Storage in scope`（`app.at:444,768`）；沙盒改为小写 `storage.get/set` 后立即命中 **`source.undefined: app::app:580:44: no builtin method 'lower' on receiver type Dyn in this profile`**（`p.title.lower().contains(ql)`）。
  - **A23 (`031-paint`)**：`lane=package` (`back_api`) → **`source.undefined: app::app:247:20: no local named self in scope`**（`while` 内 `.palette[k] == .cur`，与 `A21` 同桶）。
  - **A27 (`024-charts`)**：`lane=package` (`back_api`) → 原首错 `source.syntax: expected fn, found design`（顶层 `design {}`）；沙盒移入 `widget App` 后立即命中 **`source.syntax: module official::bar_chart: expected fn, found widget`**（参数化子部件 `widget BarChart(...)`，与 A04/A17/A26 同桶）。
- **全分母 27 项同步复筛结论**：`auto-ui@869f038c + auto-lang@ecbc878765` 下尚无新增可直接交付的 App（`A12 012-clock` 启动 `rc=0` 但 `SelectTab("stopwatch")` 仍报 `av.rs:4642` `entry argument #0 has kind str, param slot type 4 — admission violation`；`A29 auto-scape` 独立 clone 已至 `a5be8bd` 但仍含他人 WIP；`A13 013-todo` 与 `A19 023-realworld` 已前移至 `future`/`.await` 新首错）。建议上游优先集中收口三条共用编译/投影阻塞：① 包面 `expected fn, found widget`（A04/A17/A26/A27 四应用共用）；② `while` 内 `self` 作用域丢失（A21/A23 共用）；③ `Dyn.lower()` 与 `Storage` 大小写兼容（A22）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r9 | round: 7 | from: verify(UI-146 post-merge re-screen A04/A26/A22/A23/A27 + 27-app census) | to: blocked_upstream(executing 10/103) | status: executing 10/103 | outcome: entry_verified_compiler_blocked | worktree: D:/autostack/.wt/os-064/auto-os | commit: auto-ui 869f038c / auto-lang ecbc878765 / auto-os(r9+verify) | next: upstream auto-lang/ace-core fixes for (1) expected-fn-found-widget (A04/A17/A26/A27), (2) while-self scope (A21/A23), (3) Dyn.lower()+Storage (A22)`

4. **B-HOST-I 首成片待用户决定如何落主（2026-12-02）。** 成片在计划分支上：auto-os `plan-064-dev` @ **908f359**（908f359 ← f2514fe ← 24455ef ← e32e7d0 ← a7c0cb2，基于 main 7233348）；auto-ui `plan-064-dev` @ **755a4994**（755a4994 ← 68ff7648 ← d3c9086d ← aa42dffc ← 6f164218 ← 43715519，基于 master 4977f40e）。**四轮**独立复审：第 3 轮确认两处生产缺陷关闭；用户选 (a) 追加的第 4 轮只核测试隔离，又指出两处仅测试的问题（env 锁模块私有、台账守卫先清后锁），已修复（`755a4994`）并以复审人的复现组合压测 **600/600** 绿、会话派发组 200/200 绿——但**这份修复同样未再经独立复核**。work↔review 自动修复循环以三轮为限，我不再自行发起第 5 轮。

2026-12-02 stage: work（用户裁定 (b)：验收首切片，变基复验后合入）| outcome: **blocked（上游主线漂移，非本切片缺陷）** | 已完成：①两仓切片分别变基到当前主线（auto-ui `4977f40e→d12a0865`，6 提交无冲突；auto-os `7233348→167fc1e`，5 提交无冲突），逐文件差异行数与变基前完全一致（`session.rs` 500/0、`host.rs` 34/1、`run_vm.rs` 182/23 等），auto-os 五个文件 sha256 与变基前相同；②同组兄弟重钉当前主线（lang `48315da4a7`、down `335c04e`；web/man 未动），五个工作区 `--locked` 元数据一致；③组树那份 auto-ui 临时锁刷新已按裁定剥离（改用主线锁，`--locked` OK）。 | **阻塞**：变基后 `cargo check -p auto-ui-runtime` 报 `ace_a2r_guest.rs:1080` 缺 `ComponentEventProgram.scene_values`。归属已核清：该必填字段由 auto-lang **Plan 1102**（`44f02bda9f`，12-02）引入，auto-ui 侧尚未适配；`git log master..HEAD -- ace_a2r_guest.rs` = **0**（本切片未碰该文件），且在**纯 auto-ui master `d12a0865`** 上同一组 pin 复跑**同样报此错**——即两仓主线之间的既有接口漂移，与本切片无关，但使「变基后复验」无法进行。 | 复验结论（阻塞前可得的）：变基等价性成立；锁一致性成立；构建/测试/真实桌面腿因上述漂移**未能在变基后执行**（变基前的等价证据仍有效：os 缺省 31、ace-min 32＋2＋4、auto-ui 会话 22、tools 入口 4、真实桌面 e2e 2 passed）。 | next：需裁定漂移修复归属（见 §10）。可选：(a) 再做一轮只核测试隔离的独立复核，通过后按 owner 流程合入（auto-ui 先、auto-os 后，auto-os 落主需同时带上 a7c0cb2 的 iced 补丁与锁刷新）；(b) 用户直接验收并指示合入；(c) 暂不落主，继续在计划分支上做 B-HOST-I 余量，成片随更大批次一起合。合入前还须处理：auto-ui 组树的本地 `Cargo.lock` 刷新属上游锁过期，不随本成片提交；auto-os 与 auto-ui 两个主检出在此期间若已前移，需先变基并按受影响面重验。
3. **上游锁过期（待转交 auto-man / auto-ui owner）。** 两仓 master 的 `Cargo.lock` 相对各自的源过期，干净 master 组上 `desktop.ps1` 源模式 `--locked` 失败。本计划以组内本地刷新继续；正式解除需各仓补提交锁。

### 2026-12-03 `auto-lang PLAN-1206` 落主、7 应用复筛、`B-A21 (020-music-player)` 交付与阶段清理收据（`13/103`）

- **上游编译器/绑定根因修复（`auto-lang PLAN-1206`，独立工作树 `lang-1206` 复审 `PASS` 后合入并归档）**：
  - `auto-lang master` 交付提交：**`c00a5200cb`** → merge **`0fd4b42b5d`** → 归档 **`85d33b45ce`**（`D-1153-03` 已验证闭合；`ace-av` `plan1206` 2/2、`ace-core` 全量 conformance `1100 passed / 2 failed` 零新增失败，仅剩 `master` 既有 2 红）。
  - `auto-ui master` 配套穷举匹配修复：**`ede32fe4`**（`ace_package_sfc.rs:601` 补 `ComponentStmt::Break/Continue` 臂）。
- **重钉同组候选（`.wt/os-064/auto-lang @ 85d33b45ce` + `auto-ui @ ede32fe4` + `auto-man @ 574c3bf` + `auto-os @ 90e950f`）与盖章身份（`ace-candidate.json`）**：
  - `auto-ui-tool.exe` blake3 `d4eef25900dc812b4669c2a8f9c9b333b21551c73a19b7a27169d67a14f6c442`
  - `ui-desktop.exe` blake3 `c9524d00b42852baf1cbc29178c775b5399e93b11eb31e51153bf5fc9466e490`
  - `auto.exe` blake3 `80ebd9f9fda8b3d8079035b87c53b042ad624c9665432ed8ea78b35c13e5507e`
- **已交付：`B-A21` · `020-music-player` (`auto-music @ 60aa1a244a3176c6e861378281238e8a9d4c1688`)**：
  - 根因定位：`auto-music/src/front/viewport.at` 残留 `w-0 h-0` 隐藏视口（缺失 `auto-lang @ 0fbe45984f` 的 `w-[1px] h-[1px]` 最小实体修复），被 `Container::draw` `bounds.intersection(viewport)` 裁掉导致 `mpv` 不启动；按原规范移植 `w-[1px] h-[1px]`（不加 `key: "media"` 以保持多实例隔离）后，`libmpv-2.dll` 音频解码/时长/进度/seek/暂停/切曲/销毁全通。
  - 验收实证：`AUTO_UI_TOOL_BIN=.../auto-ui-tool.exe AUTO_MPV_LIB=D:/autostack/tools/mpv/libmpv-2.dll python -m unittest discover -s D:/autostack/auto-music/tests -p ace_acceptance.py -v` -> **`Ran 4 tests in 77.955s` (`OK`)**（含真实 PCM WAV 解码、seek、暂停、切曲、循环模式、损坏音频非致命恢复、空目录恢复、双实例隔离、`created == dropped` mpv 零泄漏、`AUTO_UI_ENGINE=vm` 拒绝反例）。
  - 独立只读复审 `B-A21-R`（`research` subagent）：**`PASS`**（并独立复跑 `ace_acceptance.py` 4/4 in `113.063s` `OK`）。
  - 真实桌面入口覆核：`scripts/desktop.ps1 -Track iced -CandidateDir .../build/debug` 存活 `>8s`（`ALIVE_8S=True`，`[desktop-health] registry=32 desktop_visible=31 skip=no_pac_at:0 apps_empty=0 orphan_icons=0`，日志已存 `preserved/b-a21-desktop-smoke.log`）。
  - OS 组合落地：`apps.manifest` `020-music-player` 已切 `"launch": "ace"`，`apps/auto-music` gitlink 已同步至 `60aa1a24`，`check-app-submodules.ps1` `healthy`（`missing_pac_at=0`）。
- **7 应用复筛后剩余二次上游阻塞（均以未改动或零副作用实测定责，等待对应 `auto-lang` 修复）**：
  - **A22 (`029-photo-gallery`)**：`Dyn.lower()` 已解决；`Storage.get/set`（`app.at:444,768`）确认为产品侧旧大小写差异，但在本地验证改为小写 `storage.get/set` 后立即命中 **`verify widget runtime MIR in d_p3_appm3_app___age_p_hidden_runtime_handler_0_0: Invalid { code: "mir.use-after-move", message: "read of moved slot __age_s_0_photos (list source)" }`**（`auto-photos` 已回滚保持干净）。
  - **A23 (`031-paint`)**：`while` 内 `.palette[k]` `self` 丢失（`app.at:247`）已解决；前移命中 **`source.type-mismatch: app::app:600:24: both operands of == must have the same type (future vs Str)`**。
  - **A27 (`024-charts`)**：顶层 `design` 与 `bar_chart.at` `while ... break` 均已解决；前移命中 **`source.json-argument: app::app:133:29: json value primitive json.parse has no overload for (Dyn)`**。
  - **A17 (`auto-chat`)**：前门语法与 `store.field = expr` / `[]Contact` 均已解决；前移命中 **`source.age.component-unsupported: model has no field store. Declare the store in the same package unit.`**（跨模块 `use auth_store` 未与单文件 `inline_stores` 合并）。
  - **A26 (`027-file-manager`)**：测试替换 4 处 `\u001f`/`\u001e` → `\u{1f}`/`\u{1e}`（`app.at:1250,1262,2858,2860`）后仍命中 **`source.syntax: expected fn, found widget`**（`auto-explorer` 已回滚保持干净）。
  - **A04 (`auto-term`)**：仍命中 **`source.syntax: expected fn, found widget`**（`auto-term/app/src/front/app.at` 内尚有其余 `expected fn, found widget` 前门缺口）。
- **阶段清理收据（PLAN-064 §5 例外）**：
  - 进度更新为 **`13/103`**（已完成：`T-01`、`B-A11-I/V/R`、`B-A07-I/V/R`、`B-A20-I/V/R`、`B-A21-I/V/R`；剩余 `90/103`）。
  - 清理前已确认 `.wt/os-064/{auto-os,auto-ui,auto-lang,auto-man,auto-web,auto-down}` 6 棵工作树全部 `clean`、`ahead=0`、`wt-guard.ps1` 6/6 `clean`；移除 6 棵工作树与可重建构建目录 `D:/autostack/plan-artifacts/plan-064/auto-os/build`，关键桌面日志保留于 `D:/autostack/plan-artifacts/plan-064/preserved/b-a21-desktop-smoke.log`。

`stage: goal | plan_id: PLAN-064 | plan_revision: r10 | round: 8 | from: upstream(PLAN-1206 merge+archive)→verify(7-app rescreen)→deliver(B-A21 auto-music) | to: pause(executing 13/103, phase cleanup exception) | status: executing 13/103 | outcome: partial_delivery_remaining_upstream_blocked | commit: auto-lang 85d33b45ce / auto-ui ede32fe4 / auto-music 60aa1a24 / auto-os(B-A21+r10) | next: upstream auto-lang fixes for A22(mir.use-after-move), A23(future vs Str), A27(json.parse(Dyn)), A17(cross-unit store), A26/A04(expected fn, found widget)`

### 2026-12-03 `PLAN-1190` 落主后 26 App 全分母复筛与上游分账（`13/103`）

- **复筛同组基线**：`auto-lang master @ 73e9777fdb`（含 `PLAN-1190` 与 `PLAN-1206`）、`auto-ui master @ 929bf947`（含 `PLAN-1190`）、`auto-os @ 43decea`、`auto-man @ 574c3bf`、`auto-web @ 5d97406`、`auto-down @ 680255b`。
- **盖章候选身份（`ace-candidate.json`）**：`auto-ui-tool.exe` blake3 `18bbdc088e9777241e19d3c5c7ff44cc1d834e97dd835a932a640be96674b8c5`、`ui-desktop.exe` blake3 `be58af5cb3dcea0d830255682640eef97554acf7acccb22041e1151d4fc80559`、`auto.exe` blake3 `06727fbd6fbd2b8664cf8a75416c4097e0b900d9c76e02564c059d6b3b787f7b`。
- **全分母 26 App 实测结论（`auto-ui-tool.exe --internal-vm-exec-ace`，`0` 项新增可立即交付）**：
  - **前移 3 项**：`A14`（越过 `future` 字段读 → `map_view::map_view: expected fn, found widget`）、`A19`（越过未知消息 → `source.age.await: unawaited ~T`）、`A25`（越过 `view-escape` → `Store dependency filter_tree conflicts with an import in this widget`）。
  - **`A12 (012-clock)`**：冷启 `rc=0 (engine=av)`，但 `SelectTab("stopwatch")` 探针仍报 `av.rs:4642` `entry argument #0 has kind str, param slot type 4 — admission violation`。
  - **`A29 (auto-scape)`**：`rc=0 (engine=package)`，但 `D:/autostack/auto-scape` 仍含他人 WIP（`M docs/design/strategy/ase-m0-delivery-roadmap.md` + 3 个 `.obj`）且下载交接前置 `A30`。
  - **临时副本探针（不脏真实产品仓）**：`A22`（`Storage` → `storage`）仍命中 `mir.use-after-move`（`__age_s_0_photos`）；`A26`（`\u001f`/`\u001e` → `\u{1f}`/`\u{1e}`）与 `A10`（`\u{XXXX}`）均命中 `source.syntax: expected fn, found widget`。
  - **上游计划分账（已按仓立项 `drafting`）**：
    - [auto-lang PLAN-1215](../../../auto-lang/docs/plans/1215-ace-os064-singlefile-av-and-runtime-quickwins.md)（7 项快赢：`A12` `av.rs:4642`、`A08/A09` bare-tag slot、`A15` single-file `view`、`A22` `mir.use-after-move`、`A27` `json.parse(Dyn)`、`A30` 反引号词法兼解 `A29` 交接）。
    - [auto-lang PLAN-1216](../../../auto-lang/docs/plans/1216-ace-os064-package-store-frontdoor-and-future.md)（15 项包面：`A01/A05/A06/A16/A17/A18/A25` Store 投影、`A04/A10/A13/A14/A26` 剩余前门语法、`A19/A23/A24` `future`/`.await`）。
    - **`auto-ui`**：`A02 (auto-musk)` `ace_source_prep.rs:2031-2035` 非 UTF-8 字符边界切片 panic（`t[..open]`/`pos + 1`）；`A03 (jade-garden)` 外部 `../../back/api.at`；`A28 (os-config)` `src/back/api.at: undeclared endpoint cfgField`（待核 `os-config` 后端端点声明）。
  - **阶段清理**：复筛完成后按 §5 例外再次清理 `.wt/os-064/*`（6/6 `wt-guard.ps1 clean`）及 `plan-artifacts/plan-064/auto-os/build`。

### 2026-12-04 `auto-lang PLAN-1215` 归档、`auto-ui` (`4ec33ce6`) 伴随修复与 `B-A12 (012-clock)` 交付（`16/103`）

- **上游修复落主**：
  - [auto-lang PLAN-1215](../../../auto-lang/docs/plans/archive/1215-ace-os064-singlefile-av-and-runtime-quickwins.md) 已完成独立复审 `PASS`、合入并归档（`ce40ba0def`）：`A12` (`component_event_sessions.rs` 补 `TEXT_RUNTIME_CAPABILITY`)、`A08/A09` (`auto-source.at` 单文件 `for ... key:` + `age-view-entry-sep`)、`A22` (`resolve.rs` `is_age_state_slot`)、`A27` (`resolve.rs` `json.parse(Dyn)`)、`A30` (`fstr.rs` `desugar_backticks_age` + `frontdoor.rs`)。
  - `auto-ui master` 伴随修复合入（`4ec33ce6`）：`ace_source_prep.rs` 修复 `A02` UTF-8 字符边界切片与 `A15` `view_fn_decls` 基址偏移（`view_fn_tests` 7/7）。
- **已交付：`B-A12` · `012-clock` (`auto-clock @ bb8684d01ce415190ad6a050f385947478fb9aa5`)**：
  - 产品源码 `src/front/app.at` 零改动；新增 `D:/autostack/auto-clock/tests/ace_acceptance.py` 并更新 `README.md`。
  - 验收实证：`AUTO_UI_TOOL_BIN=.../auto-ui-tool.exe python -m unittest discover -s D:/autostack/auto-clock/tests -p ace_acceptance.py -v` -> **`Ran 4 tests in 22.639s` (`OK`)**（`engine == "av"`, `errors == []`，覆盖秒表 `SelectTab("stopwatch")`/走表/计圈/暂停冻结/重置、计时器、闹钟增删、世界时钟、表盘模式切换、独立会话隔离及 `AUTO_UI_ENGINE=vm` 拒绝反例）。
  - 独立只读复审 `B-A12-R`（`research` subagent）：**`PASS`**（并独立复跑 `ace_acceptance.py` 4/4 in `28.276s` `OK`）。
  - 真实桌面入口覆核：`scripts/desktop.ps1 -Track iced -CandidateDir .../build/debug` 存活 `>8s`（`ALIVE_8S=True`，`[desktop-health] registry=32 desktop_visible=31 skip=no_pac_at:0 apps_empty=0 orphan_icons=0`，日志存 `preserved/b-a12-desktop-smoke.log`）。
  - OS 组合落地：`apps.manifest` `012-clock` 已切 `"launch": "ace"`，`apps/auto-clock` gitlink 已同步至 `bb8684d`（进度 `13/103` → `16/103`）。
- **8 应用复筛与 `B-A22` 实测定责（转入 `PLAN-1216` 上游批处理）**：
  - **`A22 (029-photo-gallery)`**：`Storage.` → `storage.` + 冷启空串保护后，`test_01`（扫描/坏图恢复/搜索/排序/查看器上下张）、`test_03`（主题/空与缺席目录恢复）、`test_04`（双实例隔离 + VM 拒绝）全绿；但 `test_02` 实测 `ToggleFav` 命中运行期陷阱 **`Trap { kind: DynTypeMismatch }`**（`app.at:730-731` `.photos[i].fav = !.photos[i].fav` / `flipped = .photos[i].fav`，已将 `auto-photos` WIP 暂存 `stash` 保持仓库干净，归上游 `auto-lang` 修复）。
  - **其余前移次级阻塞**：`A08` (`expected expression, found ; @75239`)、`A09` (`verify.local-type: local l0 has text type str`)、`A15` (前移至 `NotesStore FpEditDraft` 无类型参数 — 并入 `PLAN-1216` Store 组)、`A27` (`donut_chart:86:36: the stdlib text method is not linked`)、`A30` (`downloads_store` `source.age.store-import: source.lex: unknown character \``)、`A02` (`source.use-rs.syntax: use.web`)。

`stage: goal | plan_id: PLAN-064 | plan_revision: r10 | round: 9 | from: upstream(PLAN-1215+auto-ui 4ec33ce6)→deliver(B-A12 auto-clock) | to: upstream(PLAN-1216+ToggleFav DynTypeMismatch+A08/A09/A27/A30) | status: executing 16/103 | outcome: b_a12_delivered_a22_togglefav_upstream | commit: auto-lang ce40ba0def / auto-ui 4ec33ce6 / auto-clock bb8684d / auto-os(B-A12) | next: execute auto-lang PLAN-1216 + ToggleFav DynTypeMismatch + A08/A09/A27/A30 fixes`

### 2026-12-04 `auto-lang PLAN-1221` 落主归档与 `B-A22 (029-photo-gallery)` 交付（`19/103`）

- **上游修复落主**：
  - [auto-lang PLAN-1221](../../../auto-lang/docs/plans/archive/1221-ace-os064-dyn-place-assign-and-quick-frontdoor.md) 独立只读复审 `PASS`，合入 `auto-lang master @ 41b0434f0f` 并归档于 **`f37bc12e00`**（修复 5 项根因：`A22 ToggleFav` `age-index-field-tail` 投影与 `Dyn` `PlaceAssign` 解包 coercion、`A30 downloads_store` 反引号脱糖、`A27 donut_chart` `.find()` 链接、`A09` 事件 profile、`A08` `;` 空值）。
  - 候选二进制基于 `auto-lang @ f37bc12e00`、`auto-ui @ 9b2c1d21`、`auto-os @ 547b75a3` 重建并重盖章（`ace-candidate.json`：`auto-ui-tool.exe` `66cfdfeff3fc132f29450ed3828dc7aeb2342a22a33e54b39b56f71fd85d82aa`、`ui-desktop.exe` `fa1b5695ad8a0701dae3a1292c1b6b605602adf15d14a06dc09e05f5dbecd4f9`、`auto.exe` `9679b77976b23af4a7ac760c014a28d6c8b351287cca92ccc3e53275a6a31639`）。
- **已交付：`B-A22` · `029-photo-gallery` (`auto-photos @ d9b0b96bb6161eda4783b175b2e552945157d3cf`)**：
  - `src/front/app.at` 最小适配 `storage.get`/`storage.set` 与空串保护；新增 `D:/autostack/auto-photos/tests/ace_acceptance.py` 并更新 `README.md`。
  - 验收实证：`AUTO_UI_TOOL_BIN=.../auto-ui-tool.exe python -m unittest discover -s D:/autostack/auto-photos/tests -p ace_acceptance.py -v` **连续 3 次 4/4 `OK`**（~39-41s/轮，覆盖目录扫描/坏图恢复/搜索排序/查看器上下张/收藏与相册切换/子目录 `NavigateDir` + `GoUp`/暗色主题开关/空与缺席目录恢复/双实例隔离与 `AUTO_UI_ENGINE=vm` 拒绝）。
  - 独立只读复审 `B-A22-R`（`research` subagent）：**`PASS`**（连续 2 轮 4/4 `OK`，39.049s / 43.357s）。
  - 真实桌面入口覆核：`scripts/desktop.ps1 -Track iced -CandidateDir .../build/debug` 存活 `>=10s`（`ALIVE_10S=True`，日志存 `preserved/b-a22-desktop-smoke.log`）。
  - OS 组合落地：`apps.manifest` `029-photo-gallery` 已切 `"launch": "ace"`，`apps/auto-photos` gitlink 已同步至 `d9b0b96`，`check-app-submodules.ps1` `healthy`（进度 `16/103` → `19/103`）。
- **PLAN-1221 后全量复筛摘要**：
  - `A01 auto-kanban` 已被外部 `PLAN-092 @ 547b75a` 退役并入 `AutoTodo` Work Items 服务。
  - `A29 auto-scape` 在新候选上已可启动（`engine=package, errs=0`），待外部 WIP 与 `A30` 下载交接。
  - `A27` 前移至 `donut_chart:163:27`（`no builtin method replace on receiver type Dyn`）；其余 `A02/A03/A04/A05/A06/A08/A09/A10/A13/A14/A15/A16/A17/A18/A19/A23/A24/A25/A26/A28/A30` 转入 `auto-lang PLAN-1216` 及对应后续批处理。

`stage: goal | plan_id: PLAN-064 | plan_revision: r10 | round: 10 | from: upstream(PLAN-1221)→deliver(B-A22 auto-photos) | to: upstream(PLAN-1216 diagnostics + fixes) | status: executing 19/103 | outcome: b_a22_delivered | commit: auto-lang f37bc12e00 / auto-photos d9b0b96 / auto-os(B-A22) | next: create .wt/lang-1216 and collect PLAN-1216 minimal diagnostics`

### 2026-12-04 `auto-lang PLAN-1216 Wave 1` 落主与 `B-A23 (031-paint)` 交付（`22/103`）

- **上游 `PLAN-1216 Wave 1` 合入 `auto-lang master @ caa3f540e8`**：
  - 5 项零语法哈希变更修复经独立只读复审 `PASS` 后合入：`A27` `Dyn.replace`、`A10/A26` `\uXXXX`、`A09` `node.messages` `str` profile、`A05/A18` 无类型 `null`/`{ ... }` store 字段、`A25` 共享导入等价；`auto-ui-tool.exe` (`0b7fd299...`) 与 `ui-desktop.exe` (`5119f250...`) 已重建盖章。
- **已交付：`B-A23` · `031-paint` (`auto-paint @ 71dbc2d4a7cc37c6517d529a64367b95b5e936e8`)**：
  - `src/front/app.at:599` 按 `PLAN-1173` `.await` 合同迁移 `export_svg(.export_path, svg).await`；新增 `D:/autostack/auto-paint/tests/ace_acceptance.py` 并更新 `README.md`。
  - 验收实证：`AUTO_UI_TOOL_BIN=.../auto-ui-tool.exe python -m unittest discover -s D:/autostack/auto-paint/tests -p ace_acceptance.py -v` **连续 2 次 4/4 `OK`**（覆盖绘制/撤销重做/填充/橡皮/清空、Save+Load 与坏快照拒绝、空路径拦截与真实异步 `.await` SVG 落盘、双实例隔离与 `AUTO_UI_ENGINE=vm` 拒绝）。
  - 独立只读复审 `B-A23-R`（`research` subagent）：**`PASS`**（连续 2 轮 4/4 `OK`，72.787s / 57.832s）。
  - 真实桌面入口覆核：`scripts/desktop.ps1 -Track iced -CandidateDir .../build/debug` 存活 `>=10s`（日志存 `preserved/b-a23-desktop-smoke.log`）。
  - OS 组合落地：`apps.manifest` `031-paint` 已切 `"launch": "ace"`，`apps/auto-paint` gitlink 已同步至 `71dbc2d`，`check-app-submodules.ps1` `healthy`（进度 `19/103` → `22/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r10 | round: 11 | from: upstream(PLAN-1216-W1)→deliver(B-A23 auto-paint) | to: fix A24 stdlib text method link + PLAN-1216-W2 | status: executing 22/103 | outcome: b_a23_delivered | commit: auto-lang caa3f540e8 / auto-paint 71dbc2d / auto-os(B-A23) | next: fix A24 stdlib text method link and continue PLAN-1216 Wave 2`

### 2026-12-04 `auto-lang PLAN-1216 Wave 2` 落主与 `B-A24 (025-sys-monitor)` 交付（`25/103`）

- **上游 `PLAN-1216 Wave 2` 合入 `auto-lang master @ cc2df85662`**：
  - 3 项零语法哈希变更修复经独立只读复审 `PASS` 后合入：`A24` `__std_text_compare` 包面按需接枝、`A09` `compile_component_scenario_with_initials` `str` profile、`A25` 目录包别名跨模块等价；`auto-ui-tool.exe` (`37a77714...`, `--features ace-vue`) 与 `ui-desktop.exe` (`b4a3ad03...`) 已重建盖章。
- **已交付：`B-A24` · `025-sys-monitor` (`auto-monitor @ fd10025026752e8f9ba418089fe1cc07e420aa7a`)**：
  - `src/front/sys_store.at:193,328` 按 `PLAN-1173` `.await` 合同迁移 `kill_process(.kill_target).await` 与 `system_snapshot().await`；新增 `D:/autostack/auto-monitor/tests/ace_acceptance.py` 并更新 `README.md`。
  - 验收实证：`python -m unittest tests/ace_acceptance.py -v` **连续 2 次 4/4 `OK`**（76.735s / 94.596s）。
  - 独立只读复审 `B-A24-R`（`research` subagent）：**`PASS`**（4/4 `OK` in 74.684s）。
  - OS 组合落地：`apps.manifest` `025-sys-monitor` 已切 `"launch": "ace"`，`apps/auto-monitor` gitlink 已同步至 `fd10025`，`check-app-submodules.ps1` `healthy`（进度 `22/103` → `25/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r11 | round: 12 | from: upstream(PLAN-1216-W2)→deliver(B-A24 auto-monitor) | to: deliver(B-A09 auto-syslog, B-A05, B-A18, B-A25) | status: executing 25/103 | outcome: b_a24_delivered | commit: auto-lang cc2df85662 / auto-monitor fd10025 / auto-os(B-A24) | next: deliver B-A09 039-syslog`

### 2026-12-04 `auto-lang PLAN-1216 Wave 3` 与 `auto-ui` 落主 + `B-A25 (026-database)` 交付（`28/103`）

- **上游 `PLAN-1216 Wave 3` 合入 `auto-lang master @ b2b4fd3e3d`** + **`auto-ui master @ 8e8e0ce565`**：
  - `auto-lang` 3 项零语法哈希变更修复经独立只读复审 `PASS` 后合入：`A09` 单文件组件 `HirDomain::Closures` AV lowering、`A18` `dynamic` 内建类型词、`A25` `age_package` Store 扁平记录元素克隆；`auto-ui` 修复无 `use { package: ... }` 根应用加载兄弟模块。`auto-ui-tool.exe` (`9c02553b...`, `--features ace-vue`) 与 `ui-desktop.exe` (`0b1ab54b...`) 已重建盖章。
- **已交付：`B-A25` · `026-database` (`auto-database @ 57c37f93befad5d37c7eea9f2b62fdf001edf302`)**：
  - `src/front/db_store.at` 8 处 `back.api` 调用按 `PLAN-1173` 迁移 `.await`；新增 `D:/autostack/auto-database/tests/ace_acceptance.py` 并更新 `README.md`。
  - 验收实证：`python -m unittest tests/ace_acceptance.py -v` **连续 2 次 4/4 `OK`**（55.398s / 32.773s），覆盖真实临时 SQLite 打开（`/api/db/open`/`objects`/`columns`/`table_data`/`schema`/`indexes`）、只读 SQL 查询、写 SQL 拒绝、缺失库报错、双实例隔离与 `AUTO_UI_ENGINE=vm` 拒绝。
  - 独立只读复审 `B-A25-R`（`research` subagent）：**`PASS`**（4/4 `OK` in 45.831s）。
  - OS 组合落地：`apps.manifest` `026-database` 已切 `"launch": "ace"`，`apps/auto-database` gitlink 已同步至 `57c37f9`，`check-app-submodules.ps1` `healthy`（进度 `25/103` → `28/103`）。
- **下轮 Wave 4 待收口阻塞（实测收窄）**：
  - `A09` (`039-syslog`)：冷启动与视图已过，`on` 中自调用 `.Rebuild()` 被单文件事件道记为 `body_foreign`（与 `A08` 同根因）。
  - `A05` (`037-klondike`)：入口已进 `components.card_face` 检查；`A18` (`018-book-reader`)：已跨过 `dynamic`，停在 `libview.at:22496` `unknown type Map`。

`stage: goal | plan_id: PLAN-064 | plan_revision: r12 | round: 13 | from: upstream(PLAN-1216-W3,auto-ui)→deliver(B-A25 auto-database) | to: plan(PLAN-1216-W4) | status: executing 28/103 | outcome: b_a25_delivered | commit: auto-lang b2b4fd3e3d / auto-ui 8e8e0ce565 / auto-database 57c37f9 / auto-os(B-A25) | next: plan PLAN-1216 Wave 4 for A08/A09 self-calls, A18 Map, A05 card_face, and remaining apps`

### 2026-12-04 `auto-lang PLAN-1216 Wave 4i` 落主 + `B-A18 (018-book-reader)` 交付（`40/103`）
- **上游修复 (`auto-lang master @ 7b9c23a24f`)**：`PLAN-1216 Wave 4i`（`7edeaae63e`）在 `experimental/ace/crates/core/src/source/resolve.rs` 修复三项根因：① `BinOp::Add` 文本与 `VT::Dyn` 拼接改为 `RExprKind::TextDisplay`（消除 `auto-reader` `"" + g.created_at` / `"" + b.chapter_count` 的 `DynTypeMismatch`）；② `FnResolver::scan_dynamic_field_locals_block` + `Stmt::Let` `plain_array` 对 `var x = []` 且同函数存在 `x.<field>` 访问的局部扩宽为 `VT::Dyn`（`auto-chat` `var m = []`）；③ `age_package` 下 `Http.post/put/patch` 对象/Dyn 体经 `auto.json.stringify.v1` 序列化。验证：`ace-core plan1216_w4i` PASS、`ace-av plan1216_w4i` PASS、`ace-core --test conformance` `1135 passed; 2 failed`（仅既有基线两项）；独立复审（`15f13e48`）`PASS`。
- **候选重钉 (`plan-artifacts/plan-064/auto-os/build/debug/ace-candidate.json`)**：`auto-ui-tool.exe` (`d4333722...`)、`ui-desktop.exe` (`42038a57...`)、`auto.exe` (`be87c2d0...`)。
- **`B-A18 (018-book-reader / auto-reader)` 交付**：
  - 独立仓 `D:/autostack/auto-reader` (`main @ e471329`)：新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目（`libview.at` 仅保留 `var has` -> `var has_entry` 局部更名）；`python tests/ace_acceptance.py -v` **2/2 连续通过**（99.9s / 50.4s），实机 `~/.autoreader`（33 书 + 3 组）探针 `EXIT=0`（`st_initialized=true`, `st_cache_ready=true`, `st_lib_total=33`, `st_visible_n=33`）；独立复审 `B-A18-R Reviewer`（`1f5193ce`）`PASS`。
  - OS 组合落地：`apps.manifest` `018-book-reader` 已切 `"launch": "ace"`，`apps/auto-reader` gitlink 已同步至 `e471329`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `37/103` → `40/103`）。
- **`A17 (auto-chat)` 探针记录**：Wave 4i 后已过前端编译期 `var m = []` 与 `Http.post` 对象体，暴露两项新阻塞：`back-proxy` `Undefined symbol: rand.secure_hex` 与 `source.age.store-runtime: shared Stores require a live widget session for events`，转交下一轮规划。

`stage: goal | plan_id: PLAN-064 | plan_revision: r13 | round: 14 | from: upstream(PLAN-1216-W4i)→deliver(B-A18 auto-reader) | to: plan(Wave5+A17) | status: executing 40/103 | outcome: b_a18_delivered | commit: auto-lang 7b9c23a24f / auto-reader e471329 / auto-os(B-A18) | next: plan Wave 5 grammar + A17 rand.secure_hex/shared-store`

### 2026-12-04 `B-A19 (023-realworld / auto-blog)` 交付回填（`34/103`）
- **`B-A19 (023-realworld / auto-blog @ cd6dd743)`**：
  - 独立仓 `D:/autostack/auto-blog`（`cd6dd7430eeaba73a2ac55951f8bb52998ba9b9a`）：补齐 ACE 兼容与 `tests/ace_acceptance.py`；OS 组合落地于 `auto-os @ 61d1e60`（`apps.manifest` `023-realworld` 切 `"launch": "ace"`，`apps/auto-blog` gitlink 同步至 `cd6dd743`）。

### 2026-12-05 `auto-lang PLAN-1216 Wave 4j` + `auto-ui back-proxy` (`rand.secure_hex` / `SqliteDb`) + `B-A17 (017-chat)` 交付（`43/103`）
- **上游 `auto-lang` (`PLAN-1216 Wave 4j`, `452fc9e78d` -> `master @ d00e077d74`)**：
  - `widget_runtime.rs` / `age_package.rs`: 新增 `passthrough_callback` 支持无模型子组件纯透传消息通道（如 `MessageThread.RetryTap(cid) -> on_retry(cid)`）与有状态子组件跳过冗余 handler 生成，并校验通道参数元数；`children.rs` 在 `literals` 为空时保留透传 `payload`。
  - 验证：`ace-core --test conformance p1216_w4j` `3 passed; 0 failed`，全量 `ace-core --test conformance` `1138 passed; 2 failed`（仅 2 条基线已知红），`ace-av --test conformance plan1216` `12 passed; 0 failed`；独立复审 `PLAN-1216 Wave 4j Code Reviewer`（`25efd5b5`）`PASS`。
- **上游 `auto-ui` (`master @ c89ea75e83` + `7f2a2bf4dc`)**：
  - `back_proxy.rs`: 合并拓扑进程内 `AutoVM` 后端新增 `rand.secure_hex(n)`（CSPRNG `getrandom::fill` + `FN_PROLOG 1, 0` 合成 `rand` 模块），并在 `Codegen` 前调用 `NativeInterface::production()` 预填 `BIGVM_NATIVES` + 防御性合成 `SqliteDb` 模块。
  - 验证：`back_proxy_rand_secure_hex_draws_csprng_hex_and_handles_edge_inputs` 与 `back_proxy_sqlite_open_exec_query_and_rand_roundtrip` 均通过；独立复审 `Auto-UI Back-Proxy Rand Reviewer`（`f5808f82`）与 `Auto-UI Back-Proxy SQLite Reviewer`（`382cc3bf`）均 `PASS`。
- **候选二进制重建签章（`.wt/os-064`）**：
  - `auto-ui-tool.exe`: `59b5c0b6e0439a09f946a04d5651f646b4924024af0f002a95b0cf8b097f4520`
  - `ui-desktop.exe`: `b685a86af535e4551f497f9ce8ab00afc223aab957112a63db26dfd227c60bfc`
  - `auto.exe`: `2ae303d6992b9420b130458f3cf6de48aeac711d3640752b93d7372e8f3c6562`
- **`B-A17 (017-chat / auto-chat)` 交付**：
  - 独立仓 `D:/autostack/auto-chat` (`main @ 3b433f5`)：零源码改动，新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目；`python tests/ace_acceptance.py -v` **2/2 连续通过**（12.980s / 15.835s，隔离 `CHAT_DATA_DIR` 下验证合并后端零链接错误、`1:click:0:3` `DoRegister` 交互与 `AUTO_UI_ENGINE=vm` 拒绝）；独立复审 `B-A17-R Reviewer`（`4d064380`）`PASS`。
  - OS 组合落地：`apps.manifest` `017-chat` 已切 `"launch": "ace"`，`apps/auto-chat` gitlink 已同步至 `3b433f5`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `40/103` → `43/103`）。

### 2026-12-05 `auto-lang PLAN-1216 Wave 5e/5f` + `auto-ui native_files` + `B-A27 (024-charts)` 交付（`46/103`）
- **上游 `auto-lang` (`PLAN-1216 Wave 5e/5f`, `8147934932` + `1fbc4135b1` -> `master @ 9c2de3de4d`)**：
  - Wave 5e (`av.rs`): `dyn_materialize_to` 支持 `(Value::Record, DynType::Object|Dyn)` 经 `record_as_object` 装箱；Wave 5f (`av.rs`): `MirInstr::ObjectGet` 支持 `Value::Dyn(Value::Record)` 动态字段/键访问（缺键/非文本键报 `ObjectMissing`，子类型实化后装箱）。
  - 验证：`ace-av --test conformance plan1216` `17 passed; 0 failed`，`ace-core --test conformance` `1155 passed; 2 failed`（仅 2 条基线已知红）；独立复审 `PLAN-1216 Wave 5e Code Reviewer` (`6804cb0f`) 与 `PLAN-1216 Wave 5f Code Reviewer` (`fb1e1c82`) 均 `PASS`。
- **上游 `auto-ui` (`master @ d53cc1c0`)**：
  - `native_files.rs`: 合并车道受检 HTTP 客户端同步放行全部 9 个 `auto.http.{get,get-json,post,post-json,put,put-json,patch,patch-json,delete}.v1` 动词；`cargo test -j 4 --offline -p auto-ui-runtime --features ace-bridge --lib native_files` `1 passed; 0 failed`；独立复审 `Auto-UI Native-Files HTTP Verbs Reviewer` (`47c5b47c`) `PASS`。
- **候选二进制重建签章（`.wt/os-064`）**：
  - `auto-ui-tool.exe`: `b6b6ce28b50cd93e2ee92ac4a77703a1864857cc848dca44418f6942534a1437`
  - `ui-desktop.exe`: `48a5cb16de7a4bcf92c8936095fe61a5d18659a7b94bec7037dce6457c82fafe`
  - `auto.exe`: `fad86f8934ee4efd964d466f9b4819d4c335581725786655f8f4fc766c5b7d52`（`auto_lang_rev = 9c2de3de4d`）。
- **`B-A27 (024-charts / auto-charts)` 交付**：
  - 独立仓 `D:/autostack/auto-charts` (`main @ e68bd20`): `src/front/app.at` 新增 `unwrap_resp` 统一解包后端 `str` 端点双重 JSON 编码并包裹全部 9 处 `Http.*` / `json.parse` 调用；`line_chart.at`、`area_chart.at`、`scatter_chart.at` 补齐 `float` / `.to(int)` 类型注解；新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目。
  - `python tests/ace_acceptance.py -v` **2/2 连续通过**（146.175s / 116.482s，4/4 用例：启动与图型切换、小数 CSV 导入/保存/SVG 落盘/坏 CSV 恢复、双实例隔离、`AUTO_UI_ENGINE=vm` 拒绝）；独立复审 `B-A27-R Reviewer` (`0bf09f5e`) `PASS`。
  - OS 组合落地：`apps.manifest` `024-charts` 已切 `"launch": "ace"`，`apps/auto-charts` gitlink 已同步至 `e68bd20`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `43/103` → `46/103`）。

### 2026-12-05 `auto-ui back_proxy` 裸函数返回类型修复 + `B-A14 (014-weather)` 交付（`49/103`）
- **上游 `auto-ui` (`master @ 056751f1`)**：
  - `back_proxy.rs` (`load_back_session`): 在 `import_scope` 首次登记 `bare -> qualified` 时同步登记 `codegen.fn_return_types.entry(bare)`，避免 `impl_report_ll` 内 `L(...) + fmt_i(...)` 因 `is_string_expr` 未命中 `bare` 返回类型而被编成数值 `ADD` 导致 `indices[4].note` 序列化为 JSON `null`。
  - 验证：`back_proxy_bare_fn_return_types_enable_str_concat` (`1 passed; 0 failed`) 与 `back_proxy_sqlite_open_exec_query_and_rand_roundtrip` (`1 passed; 0 failed`)；独立复审 `Auto-UI Back-Proxy Bare Return-Types Reviewer` (`dee18771`) `PASS`。
- **候选二进制重建签章（`.wt/os-064`）**：
  - `auto-ui-tool.exe`: `f8ba7d36da131f720d62a8d58b8c045619020f47dd52809cf62d8eecfdafa801`
  - `ui-desktop.exe`: `fa8ceecd88e61ee9eb7e144c6497e232b3fd65276593a8b88ce94632eb89da63`
  - `auto.exe`: `fad86f8934ee4efd964d466f9b4819d4c335581725786655f8f4fc766c5b7d52`（`auto_lang_rev = 9c2de3de4d`）。
- **`B-A14 (014-weather / auto-weather)` 交付**：
  - 独立仓 `D:/autostack/auto-weather` (`main @ 995fea8`): `src/front/app.at` 全部 21 处 `back.api` 调用迁为 `.await`；新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目。
  - 实网 Open-Meteo 启动探针 `RC=0`（`engine=package`, `frames=16`, `errors=[]`）；`python tests/ace_acceptance.py -v` **2/2 连续通过**（86.244s / 87.843s，4/4 用例：离线确定性加载与控制、持久化 `cities.json`/`settings.json` 读写与重启往返、双实例隔离、`AUTO_UI_ENGINE=vm` 拒绝）；独立复审 `B-A14-R Reviewer` (`d3a499cc`) `PASS`。
  - OS 组合落地：`apps.manifest` `014-weather` 已切 `"launch": "ace"`，`apps/auto-weather` gitlink 已同步至 `995fea8`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `46/103` → `49/103`）。

### 2026-12-05 `B-A06 (036-tetris)` 交付（`52/103`）
- **独立仓 `D:/autostack/auto-tetris` (`main @ 58fc509`)**：
  - `src/front/tetris_store.at`: 将 `shapes` 从 `[][]int` 展平为 1D `[]int`（224 ints）并改为 `(.piece * 4 + rot) * 8` 直接索引（消除局部 `[]int` 别名 `source.view-escape`），并将 `list_scores()` / `create_score(...)` 迁移为 `.await`；新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目。
  - `python tests/ace_acceptance.py -v` **2/2 连续通过**（28.423s / 28.273s，4/4 用例：启动与固定序列移动/旋转/硬降/Blur 暂停/帮助面板、v1 JSON 与旧整数 `records.json` 读取保留、双实例隔离、`AUTO_UI_ENGINE=vm` 拒绝）；独立复审 `B-A06-R Reviewer` (`3f1c8bef`) `PASS`。
  - OS 组合落地：`apps.manifest` `036-tetris` 已切 `"launch": "ace"`，`apps/auto-tetris` gitlink 已同步至 `58fc509`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `49/103` → `52/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r17 | round: 18 | from: deliver(B-A06 auto-tetris) | to: plan(B-A15+Wave5g) | status: executing 52/103 | outcome: b_a06_delivered | commit: auto-tetris 58fc509 / auto-os(B-A06) | next: plan B-A15 auto-notes and Wave 5g`

### 2026-12-05 `auto-lang PLAN-1216 Wave 5g` 落主 + `B-A08 (028-launcher)` 交付（`55/103`）
- **上游 `auto-lang` (`PLAN-1216 Wave 5g`, `e95812a8ca` -> `master @ 36ffc3579e`)**：
  - `experimental/ace/crates/core/src/source/age_component.rs`: 新增 `emit_send_as_call`（package 车道 `package_lists`）与 `check_send_graph` 静态环/深度>=64 检查，将 package 车道 `ComponentStmt::Send` 降格为 `STORE_CALL_MARKER` 避免嵌套自调用展开导致 `VerifyMemory` 超限（`auto-launcher` `handler_0_3` 原 `302MB > 256MB`）。
  - 验证：`p1216_w5g` `3/3 PASS`、`plan1216_wave4` + `ace-av --test conformance plan1216` `17/17 PASS`、全量 `ace-core --test conformance` `1158 passed; 2 failed`（仅 2 条既有基线）；独立复审 `PLAN-1216 Wave 5g Code Reviewer`（`91e5441a`）`PASS`。
- **候选二进制重建签章（`D:\autostack\plan-artifacts\plan-064\auto-os\build\debug\ace-candidate.json`）**：
  - `auto-ui-tool.exe`: `ec57ef80a06787f669c0f9fec5127bb561e530a0a2c9eefb809eede3b2f8bc78`
  - `ui-desktop.exe`: `fd27dc84206f20b1322f1b5e96e17ceb25e942e6a0b89345fafce6c418f74ce9`
  - `auto.exe`: `fad86f8934ee4efd964d466f9b4819d4c335581725786655f8f4fc766c5b7d52`（`auto_lang_rev = 36ffc3579e`）。
- **`B-A08 (028-launcher / auto-launcher @ 92ff75c)` 交付**：
  - Wave 5g 落主后独立仓 `D:/autostack/auto-launcher`（`main @ 92ff75c`）零源码改动，新增 `tests/ace_acceptance.py` 并更新 `README.md`。
  - `python tests/ace_acceptance.py -v` **2/2 连续通过**（82.798s / 71.845s，4/4 `OK`）；独立复审 `B-A08-R Reviewer`（`18e01e2c`）`PASS`。
  - OS 组合落地：`apps.manifest` `028-launcher` 已切 `"launch": "ace"`，`apps/auto-launcher` gitlink 已同步至 `92ff75c`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `52/103` → `55/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r18 | round: 19 | from: upstream(PLAN-1216-W5g)→deliver(B-A08 auto-launcher) | to: probe(A30,A02,A03,A29)+syntax(A10,A04,A26) | status: executing 55/103 | outcome: b_a08_delivered | commit: auto-lang 36ffc3579e / auto-launcher 92ff75c / auto-os(B-A08) | next: probe A30/A02/A03/A29 and isolate A10/A04/A26 syntax spans`

### 2026-12-05 `auto-lang PLAN-1216 Wave 5h–5j` + `auto-ui` 三项修复 + `B-A15 (015-notes)` 交付（`58/103`）
- **上游 `auto-lang` (`PLAN-1216 Wave 5h–5j`, `master @ 700e25011f`)**：
  - **Wave 5h**（`171354b798` -> `master @ 4046404019`）：`age_package.rs` `walk_widget_sites` 支持 3+ 段跨包组件导入（`use pkg.mod: Widget`，解锁 `FpWorkItemsPanel` / `FpDownloadButton`）；`p1216_w5h` `3/3`、全量 `ace-core` `1161 passed; 2 failed`（仅 2 条基线）；复审 `c6e37b9e` `PASS`。
  - **Wave 5i**（`2284b7b575` -> `master @ d906f47270`）：`age_component.rs` / `cst/frontdoor.rs` 新增 `text_leaf_is_int_param` 修复 `int` widget param `text` 降级（解锁 `fp_editor.at:96`）；`p1216_w5i` `2/2`、全量 `ace-core` `1163 passed; 2 failed`；复审 `94edc6e6` `PASS`。
  - **Wave 5j**（`6a92cf968d` -> `master @ 700e25011f`）：`widget_runtime.rs` `noop_handler` 允许无 `model {}` 的无状态子 widget 声明空操作处理器（解锁 `NotesWidget`）；`p1216_w5j` `2/2`、全量 `ace-core` `1165 passed; 2 failed`；复审 `e0a96220` `PASS`。
- **上游 `auto-ui` (`master @ 6f432a5ae3`)**：
  - `e674480a`：`ace_widget_packages.rs` `promote_module_fns_to_public` 同步提升顶层 `type` 为 `pub type`（复审 `3fb354e6` `PASS`）。
  - `bb2d061b`：`back_proxy.rs` 按模块前缀叠加/恢复 `import_scope` 与 `fn_return_types`，修复同模块私有 helper 被兄弟模块同名函数遮蔽（复审 `0c2e2d11` `PASS`）。
  - `6f432a5a`：`back_proxy.rs` 静态路由优先于 `:param` / `*` 通配路由排序（修复 `GET /api/notes/search` 被 `/api/notes/:id` 抢占）；`back_proxy_` `5/5 PASS`；复审 `02b4c89a` `PASS`。
- **候选二进制重建签章（`D:\autostack\plan-artifacts\plan-064\auto-os\build\debug\ace-candidate.json`）**：
  - `auto-ui-tool.exe`: `2423fcfd99f33d5baa17ccc84220c01c592e399494bd23767c9e382f1802b2fe`
  - `ui-desktop.exe`: `0099acc2ef60809e4524f6ba8938be5f26b87d81515c2e721ebf9c3784ac42fa`
  - `auto.exe`: `2ae303d6992b9420b130458f3cf6de48aeac711d3640752b93d7372e8f3c6562`（`auto_lang_rev = 700e25011f`）。
- **`B-A15 (015-notes / auto-notes @ 9984014)` 交付**：
  - 独立仓 `D:/autostack/auto-notes`（`main @ 9984014`）：前端 `app.at`/`types.at`/`notes_store.at` 对齐 `fpack`、`AssetView` 与 `.await`；后端 `repository.at`/`db.at`/`api.at`/`assets.at`/`entry_adapters.at` 归一 `fs_exists`/`fs_mkdir`/`fs_copy`、`json.as_bool(...)` 与 `PLAN-949` 内联 `json.encode(json.get(...))`；新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目。
  - `python tests/ace_acceptance.py -v` **2/2 连续通过**（456.048s / 443.744s，3/3 `OK`：隔离 `NOTES_DATA_DIR` 新建/编辑/保存/搜索/重开 + 双实例隔离、只读库坏写保旧、Phase-1 旧树升级可读、`AUTO_UI_ENGINE=vm` 拒绝）；独立复审 `B-A15-R Reviewer`（`2d147c48`）`PASS`。
  - OS 组合落地：`apps.manifest` `015-notes` 已切 `"launch": "ace"`，`apps/auto-notes` gitlink 已同步至 `9984014`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `55/103` → `58/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r19 | round: 20 | from: upstream(PLAN-1216-W5h..5j+auto-ui@6f432a5a)→deliver(B-A15 auto-notes) | to: plan(next_batch A29/A30/A28/A03/A04/A10/A26/A02) | status: executing 58/103 | outcome: b_a15_delivered | commit: auto-lang 700e25011f / auto-ui 6f432a5a / auto-notes 9984014 / auto-os(B-A15) | next: plan next batch of remaining 10 apps`

### 2026-12-05 `auto-lang PLAN-1216 Wave 5k` + `B-A16 (016-calendar)` 交付（`61/103`）
- **上游 `auto-lang` (`PLAN-1216 Wave 5k`, `5004a5c66c` -> `master @ 7b40264d24`)**：
  - `hir_adapter.rs` 新增 `MirType::Char` 的 `Eq`/`Ne` MIR 降级（`CharToCodepoint` -> `BinOp::EqI32`/`NeI32`），`text_semantics.rs` 新增 `char_eq_and_ne_compile_and_evaluate`；`ace-av` `text_semantics` 与 `ace-lowering` 9/9 全绿、`ace-core --test conformance` `1165 passed; 2 failed`（仅 2 条基线）；独立复审 `0af5782d` `PASS`。
  - 候选二进制重建并刷新 `ace-candidate.json`（`auto_lang_rev = 7b40264d24`、`auto-ui-tool.exe = 9ca0df67...`、`ui-desktop.exe = ad83d260...`）。
- **`B-A16 (016-calendar / auto-calendar @ bdc7bd1)` 交付**：
  - 独立仓 `D:/autostack/auto-calendar`（`main @ bdc7bd1`）：`src/front/calendar_store.at` 改为直接从 `back.api` 导入 `CalWorkItemView`；`src/back/repository.at` 归一 `fs_exists`/`fs_mkdir`；`src/back/db.at` 将 struct 字面量与嵌套参数中的跨模块 `repository.*` 调用提前绑定为局部变量并内联 `json.encode(json.get_at(...))`；新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目。
  - `python tests/ace_acceptance.py -v` **2/2 连续通过**（78.947s / 78.492s，4/4 `OK`：2024-02-29 闰日与跨月/跨年导航 + 事件增改删与重启持久化 + 双实例隔离、无效标题与 `recovery_unproven` 拒写保旧、v1 旧库迁移 `g-v1` 可读、`AUTO_UI_ENGINE=vm` 拒绝）；独立复审 `B-A16-R Reviewer`（`934ba1d7`）`PASS`。
  - OS 组合落地：`apps.manifest` `016-calendar` 已切 `"launch": "ace"`，`apps/auto-calendar` gitlink 已同步至 `bdc7bd1`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `58/103` → `61/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r20 | round: 21 | from: upstream(PLAN-1216-W5k)→deliver(B-A16 auto-calendar) | to: deliver(B-A13 auto-todo) | status: executing 61/103 | outcome: b_a16_delivered | commit: auto-lang 7b40264d24 / auto-calendar bdc7bd1 / auto-os(B-A16) | next: deliver B-A13 (auto-todo) and probe A30`

### 2026-12-05 `B-A13 (013-todo)` 交付（`64/103`）
- **`B-A13 (013-todo / auto-todo @ 6539eb1)` 交付**：
  - 独立仓 `D:/autostack/auto-todo`（`main @ 6539eb1`）：将 `TreeRow`/`BoardRow`/`ListRow` 移入 `src/front/types.at` 并清除重复后端镜像类型，解除 `workbench_store.at` ↔ `workbench_view.at` 模块环；`workbench_store.at` 补齐 `back.api` 契约类型与 `LinkDisplayRow`/`GitTreeRow` 导入及全部 `back.api` `.await`；`workbench_view.at` / `workbench_store.at` 以字段投影替换整元素列表绑定消除 `source.view-escape`；`src/back/{repository,db,work_items_fp,kanban_migrate,git_plans}.at` 归一 `fs_exists`、提前绑定 `sqlite.last_error()` / `fs_exists(...)`、内联 `json.encode(json.get_at(...))`；新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目。
  - `python tests/ace_acceptance.py -v` **2/2 连续通过**（497.828s / 498.928s，4/4 `OK`：创建/选择/搜索/切视图/编辑打开/删除与重启持久化 + 双实例隔离、空输入与 `AUTO_TODO_FAULT=write_fail` 保旧、v1 旧库升级 `todos.db.v1.bak` 可读、`AUTO_UI_ENGINE=vm` 拒绝）；独立复审 `B-A13-R Reviewer`（`913ad002`）`PASS`。
  - OS 组合落地：`apps.manifest` `013-todo` 已切 `"launch": "ace"`，`apps/auto-todo` gitlink 已同步至 `6539eb1`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `61/103` → `64/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r21 | round: 22 | from: deliver(B-A13 auto-todo) | to: plan(next_batch A30/A29/A28/A03/A26/A04/A10/A02) | status: executing 64/103 | outcome: b_a13_delivered | commit: auto-todo 6539eb1 / auto-os(B-A13) | next: plan next batch starting from A30`

### 2026-12-05 `B-A29 (auto-scape)` 交付（`67/103`）
- **`B-A29 (auto-scape @ 33fb87a)` 交付**：
  - 独立仓 `D:/autostack/auto-scape`（`main @ 33fb87a`）：构建 `target/debug/auto-scape.exe` 并执行 `--prep-only`；在 `tests/autoscape_downloads_view.rs` 补齐错误凭据反例 `p017_v08_wrong_credential_is_refused_and_submits_no_task`（断言 `permission_denied` 拒收、无任务提交、浏览器回退完成）；新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目。
  - `python tests/ace_acceptance.py -v` **2/2 连续通过**（96.949s / 93.672s，4/4 `OK`：ACE crate 接线与二进制、真实 RQ 桌面合成与关闭清理、Gallery 帧与清理、下载交接主体/权限与错误凭据零提交）；独立复审 `B-A29-R Reviewer`（`b88eb4a5`）`PASS`。
  - OS 组合落地：`apps/auto-scape` gitlink 已同步至 `33fb87a`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `64/103` → `67/103`）。

### 2026-12-05 `B-A30 (auto-get)` 交付（`70/103`）
- **`B-A30 (auto-get @ 94050b0)` 交付**：
  - 上游前置：`auto-lang master @ 18a9f1df84`（`PLAN-1216 Wave 5m`：`project.rs` 解包 `age-on-try-body` 使 `try { ... } catch { ... }` 在 `age-component`/`age-package` 正常执行；`auto-ui-tool.exe` + `ui-desktop.exe` 已重编并重钉 `ace-candidate.json`）。
  - 产品迁移：`src/front/downloads_store.at`、`src/front/components/fp_download_list.at`、`src/front/components/fp_download_progress.at`、`src/back/db.at`、`tests/ace_acceptance.py`、`README.md`。
  - 验收：`python tests/ace_acceptance.py -v` **2/2 连续通过**（61.067s / 61.407s，4/4 `OK`：ACE 冷启与双消费者共享单 `downloads.fpack/1` 服务、UI+服务重启持久化与回执可读、错主体/错凭据/越界 `dir_scopes` 拒绝且无凭据泄漏、`test_hosting.py` 6/6 保留、`AUTO_UI_ENGINE=vm` 负向拒绝）；独立复审 `B-A30-R Reviewer`（`222697fd`）`PASS`（含独立 2/2 复跑 62.386s / 59.766s `OK`）。
  - OS 组合落地：`apps/auto-get` gitlink 已同步至 `94050b0`，`apps.manifest` `auto-get` 已标 `"launch": "ace"`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `67/103` → `70/103`）。

### 2026-12-05 `B-A04 (auto-term)` 交付（`73/103`）
- **`B-A04 (auto-term @ af8a3c6)` 交付**：
  - 上游前置：`auto-ui master @ 26ae2453`（`back_proxy.rs` 按会话重绑 `auto.term.config_*` 四项原生，避开与 2990..2993 `future_all/race` 撞号）+ `auto-lang master @ df8af87340`（`PLAN-1216 Wave 5n`：`project.rs` 投影 handler `loop` 内 `break`/`continue` token 节点；`auto-ui-tool.exe` + `ui-desktop.exe` 已重编并重钉 `ace-candidate.json`）。
  - 产品迁移：`app/src/front/app.at`、`app/src/back/api.at`、`app/tests/ace_acceptance.py`、`app/README.md`。
  - 验收：`python tests/ace_acceptance.py -v` **2/2 连续通过**（17.824s / 17.509s，3/3 `OK`：merged ACE 冷启与布局/动作状态、split PTY ASCII + 中文 `中 文 终 端 测 试 _A04` I/O、`84x26` resize、双终端分屏隔离、close-pane 清理与末 Tab/未知 Pane 拒绝、`AUTO_UI_ENGINE=vm` 负向拒绝）；独立复审 `B-A04-R Reviewer`（`36d49d8d`）`PASS`（含独立 2/2 复跑 20.498s / 19.739s `OK`）。
  - OS 组合落地：`apps/auto-term` gitlink 已同步至 `af8a3c6`，`apps.manifest` `auto-term` 已标 `"launch": "ace"`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `70/103` → `73/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r24 | round: 25 | from: deliver(B-A04 auto-term) | to: plan(remaining_apps A26/A10/A28/A03/A02) | status: executing 73/103 | outcome: b_a04_delivered | commit: auto-term af8a3c6 / auto-os(B-A04) | next: tackle remaining 5 apps (A26/A10/A28/A03/A02)`

### 2026-12-05 `auto-lang PLAN-1216 Wave 5o/5p` + `B-A26 (027-file-manager)` 交付（`76/103`）
- **上游前置**：
  - `auto-lang master @ 9aba26ad64`（`PLAN-1216 Wave 5o`：在 `age-package` profile 准入软关键字 `ext`/`has`/`tag`、`catch (e)` 与对象字面量尾逗号；独立复审 `84935796` `PASS`）。
  - `auto-lang master @ e2e636c519`（`PLAN-1216 Wave 5p`：`experimental/ace/crates/av/src/age_package/live_session.rs` 将参数化/有状态子组件纳入 `requires_child_state` 使 `WidgetProgram::prepare` 启用 `ChildrenProgram`，避免 `auto-explorer` 回落到每拍全量重放；`age_package::live_session` `21 passed`；独立复审 `6f150ae5` `PASS`）。
  - 候选二进制重建并刷新 `ace-candidate.json`（`auto-ui-tool.exe = ff8be0f5...`、`ui-desktop.exe = fb37f3f2...`、`auto.exe = 2ae303d6...`）。
- **`B-A26 (027-file-manager / auto-explorer @ 1a7a5f9)` 交付**：
  - 独立仓 `D:/autostack/auto-explorer`（`main @ 1a7a5f9`）：`src/back/api.at` 新增 `AUTO_EXPLORER_ROOT` 隔离、6 项写端点 `fs_mkdir`/`fs_new_file`/`fs_rename`/`fs_copy`/`fs_move`/`fs_delete`（含 `try/catch` 权限错误返回 `FsOpResult`）与 `FpTaskView`；`src/front/app.at` 接入 `back.api` `.await`、横幅提示、`Env.track()` 门控、`fpack` 下载契约及 `cs`/`.crumbs` move 顺序修复，移除 `src/front/components/download_tasks.at`；`file_icon.at`/`fs_util.at` 避让软关键字 `ext` 并修复 `base_name("")` 与 `sort_indices` `Dyn` 字符串比较；新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目。
  - 验收：`python tests/ace_acceptance.py -v` **2/2 连续通过**（140.997s / 143.410s，4/4 `OK`：隔离 `AUTO_EXPLORER_ROOT` 冷启列举与面包屑坍缩/展开、mkdir/copy/rename/move 落盘与重启持久化、同名冲突与 OS ACL `icacls /deny *S-1-1-0:(WD,AD)` 权限拒绝保源文件、`AUTO_UI_ENGINE=vm` 负向拒绝）；独立复审 `B-A26-R Reviewer`（`14604d92`）`PASS`（含独立 2/2 复跑 154.994s / 158.795s `OK`）。
  - OS 组合落地：`apps/auto-explorer` gitlink 已同步至 `1a7a5f9`，`apps.manifest` `027-file-manager` 已标 `"launch": "ace"`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `73/103` → `76/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r25 | round: 26 | from: upstream(PLAN-1216-W5o..5p)→deliver(B-A26 auto-explorer) | to: plan(remaining_apps A10/A28/A03/A02) | status: executing 76/103 | outcome: b_a26_delivered | commit: auto-lang e2e636c519 / auto-explorer 1a7a5f9 / auto-os(B-A26) | next: plan remaining 4 apps (A10/A28/A03/A02)`

### 2026-12-05 `auto-lang PLAN-1216 Wave 5q` + `B-A10 (jade-edit)` 交付（`79/103`）
- **上游前置**：
  - `auto-lang master @ a378049623`（`PLAN-1216 Wave 5q`：`experimental/ace/crates/av-core/src/{contract.rs,mir.rs,mir_verify/mod.rs}` 为 `MirModule::decoded_module_budget()` 增加 AGE 组件/包面分档 `MAX_DECODED_MODULE_BYTES_AGE_COMPONENT = 128 MiB`，复用 `is_age_face()`，非 AGE profile 与单函数 ABC 线解码维持 16 MiB 冻结基线；`ace-av-core` `verify_budget_tier_tests` 2/2 + `foreign_resources` 11/11 + `ace-av` `live_session` 21/21；独立复审 `66712cd4` `PASS`）。
  - 候选二进制重建并刷新 `ace-candidate.json`（`auto-ui-tool.exe = ce8ea4384ad6e82db9de5afad6ba869e23f502e0cf7ac21bcd3559314ff7cb2f`、`ui-desktop.exe = 573da68c4a67722290f0d259df85163e40bb5685d74d45e8fc59ffcc0ca68bb7`、`auto.exe = 2ae303d6992b9420b130458f3cf6de48aeac711d3640752b93d7372e8f3c6562`）。
- **`B-A10 (jade-edit @ a21b381)` 交付**：
  - 独立仓 `D:/autostack/jade-edit`（`main @ a21b381`）：`src/front/editor_store.at` 替换 `Array<str>`/`map`/`.parse_int()`/未 `.await` 后端调用及 `!exists(...).await` 优先级；`src/front/app.at` 同步 `Open`/`NavCommit` 标量签名、`back.api` `.await`、`r.path` 投影与 `collect_ad_paths(.ft_nodes)` move 修复；`src/back/wsys.at` 为 `write_body` 的 `File.write_text` 补 `try/catch` 返回 `false`；新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目。
  - 验收：`python tests/ace_acceptance.py -v` **2/2 连续通过**（395.636s / 396.910s，4/4 `OK`：隔离 `AUTO_JADE_WORKSPACE` 冷启/打开编辑保存保留 YAML frontmatter 与重启持久化、草稿检查点与重启 `RecoverCopy` 恢复保原盘不变、OS ACL `icacls /deny *S-1-1-0:(WD,AD,WA,WEA)` 坏保存保旧文件、3 tab 多文档隔离与 `AUTO_UI_ENGINE=vm` 负向拒绝）；独立复审 `B-A10-R Reviewer`（`46db267a`）`PASS`（含独立 2/2 复跑 212.907s / 257.302s `OK`）。
  - OS 组合落地：`apps.manifest` `jade-edit`（`../jade-edit` 兄弟仓）已标 `"launch": "ace"`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `76/103` → `79/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r26 | round: 27 | from: upstream(PLAN-1216-W5q)→deliver(B-A10 jade-edit) | to: plan(remaining_apps A28/A03/A02) | status: executing 79/103 | outcome: b_a10_delivered | commit: auto-lang a378049623 / jade-edit a21b381 / auto-os(B-A10) | next: plan remaining 3 active apps (A28/A03/A02)`

### 2026-12-05 `auto-lang PLAN-1216 Wave 5r` + `B-A28 (os-config)` 交付（`82/103`）
- **上游前置**：
  - `auto-lang master @ 6ec0926674`（`PLAN-1216 Wave 5r`：`experimental/ace/crates/core/src/source/age_component.rs` `inline_store_decl_with_helpers` 补齐 `node.design` 四表达槽 `value`/`cond`/`then_value`/`else_value` 的 `rewrite_store_expr(..., &widget_fields)?` 重写，保留本地字段优先语义；`ace-core` `wave5r_design_entry` 2/2 + `ace-av` `age_package::live_session` 21/21；独立复审 `4f5e94a5` `PASS`）。
  - 候选二进制重建并刷新 `ace-candidate.json`（`auto-ui-tool.exe = 90839d6069bbbf999047565dc6c80d5ac8c28dc2447435eb71527e5407cdc896`、`ui-desktop.exe = 5216f9b89a48e202b403d2c4466cece08de75cd37aad1512273a6ae5a09a2a66`、`auto.exe = 2ae303d6992b9420b130458f3cf6de48aeac711d3640752b93d7372e8f3c6562`）。
- **`B-A28 (auto-os-config @ bf4b462)` 交付**：
  - 独立仓 `D:/autostack/auto-os-config`（`main @ bf4b46215787e9ff039493a873a35998807716c3`）：`auto-os-config-back` 补 `AUTOOS_CONFIG_ROOT` 隔离与 `put_config_json` 桌面合法值校验；`auto/src/back/api.at` 补齐 `#[api]` 契约、`SystemInfoRes`/`TermRowsRes`、`AUTOOS_UI_STATE_PATH` 隔离与 `Term.engine_*` 端点；`auto/src/front/*.at` 清理 `.await`/事件绑定/store 碰撞与跨 store 调用；新增 `tests/ace_acceptance.py` 与 `README.md` ACE 验收条目。
  - 验收：`cargo test --lib` 41/41 通过，`python tests/ace_acceptance.py -v` **2/2 连续通过**（270.838s / 270.735s，4/4 `OK`：隔离 `AUTOOS_CONFIG_ROOT`+`AUTOOS_UI_STATE_PATH` 冷启/读写与重启持久化、主题/宿主策略持久化、HTTP 400 + UI 非法值拒绝并字节级保留原设置、`AUTO_UI_ENGINE=vm` 拒绝与 daemon 干净退出）；独立复审 `B-A28-R Reviewer`（`ec4779c3`）`PASS`（含独立 `cargo test --lib` 41/41 + 2/2 复跑 270.850s / 271.815s `OK`）。
  - OS 组合落地：`apps/auto-os-config` 子模块指针更新至 `bf4b462`，`apps.manifest` `os-config` 已标 `"launch": "ace"`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `79/103` → `82/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r27 | round: 28 | from: upstream(PLAN-1216-W5r)→deliver(B-A28 os-config) | to: plan(remaining_apps A03/A02) | status: executing 82/103 | outcome: b_a28_delivered | commit: auto-lang 6ec0926674 / auto-os-config bf4b462 / auto-os(B-A28) | next: plan remaining 2 active apps (A03/A02)`

### 2026-12-05 `B-A03 (jade-garden)` 交付（`85/103`）
- **`B-A03 (auto-down/jade-garden @ 5b2dd60)` 交付**：
  - 独立仓 `D:/autostack/auto-down`（`master @ 5b2dd60`）：`jade-garden/back/server/src/state.rs` 新增 `JADE_GARDEN_CONFIG_PATH` 隔离；保留 `front/auto` Vue 构建树零改动，新建独立 ACE 桌面包 `jade-garden/front/ace/`（`pac.at`、`vendor/themes/`、`src/back/api.at`、`src/front/app.at`，全量 `#[api]` + `.await` + `JADE_GARDEN_DAEMON`）；新增 `jade-garden/tests/ace_acceptance.py` 与 `jade-garden/README.md` ACE 验收条目。
  - 验收：`cargo test` 48/48 通过，`cargo build --release` 产出 `jade-garden-back.exe`；`python jade-garden/tests/ace_acceptance.py -v` **2/2 连续通过**（52.766s / 53.718s，4/4 `OK`：冷启/集合与文章创建编辑保存重启持久化、真实 404/400/daemon 离线错误与重启 `Reconnect` 恢复、搜索与删文、`AUTO_UI_ENGINE=vm` 拒绝与 daemon 干净回收）；独立复审 `B-A03-R Reviewer`（`f92a8ab0`）`PASS`（含独立 `cargo test` 48/48 + 2/2 复跑 53.600s / 53.919s `OK`）。
  - OS 组合落地：`apps.manifest` `jade-garden`（`../auto-down/jade-garden/front/ace`）已标 `"launch": "ace"`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `82/103` → `85/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r28 | round: 29 | from: deliver(B-A03 jade-garden) | to: plan(remaining_app A02 + shell-age/B-A01/closeout) | status: executing 85/103 | outcome: b_a03_delivered | commit: auto-down 5b2dd60 / auto-os(B-A03) | next: cherry-pick plan-064-shell-age (3a5021f) and plan A02 (auto-musk)`

### 2026-12-05 `auto-lang PLAN-1216 Wave 5s` + `V-SHELL-AGE --strict-shell` 8/8 + `B-A01 (auto-kanban 退役核销)` 交付（`88/103`）
- **上游前置 (`PLAN-1216 Wave 5s`)**：
  - `auto-lang master @ 95127a4132`：`experimental/ace/crates/core/src/source/resolve.rs` 为 `TextRecord`/`AgeH0`/`Collections`/`is_age_family()` 放开 `Str.contains`（经 `__ace_text_find` / `MirInstr::StrFind`）；`experimental/ace/crates/lowering/src/hir_adapter.rs` 跳过已由 call site 直接 lower 的 `text_scan_signature` 内建；`experimental/ace/crates/av-core/src/mir_verify/mod.rs` 在 `is_owned` 与 `MirInstr::StrFind` 准入 `TEXT_SCAN_CAPABILITY`；`experimental/ace/crates/av/src/component_event_sessions.rs` 为组件事件车道授予 `av.text.scan/1` 并增单测 `wave5s_component_event_contains`。
  - 验收：`ace-av` `wave5s_component_event_contains` 1/1 + `age_package::live_session` 21/21 + `ace-av-core` `mir::verify_budget_tier_tests` 2/2；独立复审 `PLAN-1216 Wave 5s Code Reviewer`（`40967769`）`PASS`。
  - 候选重建并重钉 `ace-candidate.json`：`auto-ui-tool.exe = c2eb24c63b0e39793baf2d756739727502add5f4723ac1db5a1fde557f1be387`、`ui-desktop.exe = 35c4ffc74326f2be5244d68dcb0d75ae623ab87723c98b643e4148a2d51fba0c`、`auto.exe = 2ae303d6992b9420b130458f3cf6de48aeac711d3640752b93d7372e8f3c6562`。
  - `python scripts/tests/test_v_shell_age.py --strict-shell`：**8/8 PASS**（`hard_failures=0`，`shell_isolated_desktop.at` 解锁通过）。
- **`B-A01 (auto-kanban 退役核销)` 交付**：
  - `auto-kanban` 已自 `apps.manifest` / `.gitmodules` 退役并由 `013-todo`（`status: active`, `launch: ace`, `B-A13` 已交付）与 `host/desktop/src/entry_migration.rs` 承接，历史仓 `D:/autostack/auto-kanban` 原样保留。
  - 验收：`python scripts/tests/test_v_neg_and_ba01.py` **2/2 连续通过**（5/5 `passed`）；独立复审 `B-A01-R Reviewer`（`c417ad42`）`PASS`（含独立 2/2 复跑 5/5 `passed`）。（进度 `85/103` → `88/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r29 | round: 30 | from: upstream(Wave 5s)+deliver(B-A01) | to: deliver(B-HOST/B-PROOF/V-MIX/SD-01) | status: executing 88/103 | outcome: wave5s_ba01_delivered | commit: auto-lang 95127a4132 / auto-os(B-A01) | next: execute B-HOST + B-PROOF + V-MIX + SD-01 (awaiting Track A B-A02)`

### 2026-12-05 `B-A02 (auto-musk)` 交付（`91/103`）
- **`B-A02 (auto-musk @ df232ca)` 交付**：
  - 独立仓 `D:/autostack/auto-musk`（`main @ df232ca`，已推送 `origin/main`）：保持原 Vue `pac.at` 与 `src/front/` 零改动，新建独立 ACE 桌面包 `front/ace/`（`pac.at`、`vendor/themes/`、`src/back/api.at`、`src/front/app.at`，全量 `#[api]` + `.await` + `AUTO_MUSK_DAEMON`/`MUSK_SERVE_PORT`），构建 `backend/target/release/musk.exe`；新增 `tests/ace_acceptance.py`（隔离 `MUSK_SERVE_PORT` / `--workdir` / `MUSK_CONFIG_DIR` / `AUTOOS_HOME`，校验生产 `docs/plans/` 字节零变更）与 `README.md` 固定验收命令。
  - 验收：`python -m unittest discover -s tests -p ace_acceptance.py -v` **2/2 连续通过**（69.310s / 69.189s，4/4 `OK`）；独立复审 `B-A02-R Reviewer` `PASS`（独立 2/2 复跑 69.306s / 69.191s `OK`）。
  - OS 组合落地：`apps.manifest` `auto-musk`（`../auto-musk/front/ace`，`daemon.bin: ../../backend/target/release/musk`）已标 `"launch": "ace"`，`check-app-submodules.ps1` `healthy`，10s 桌面启动冒烟通过（进度 `88/103` → `91/103`；活跃产品 App 29/29 全清）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r30 | round: 31 | from: deliver(B-A02 auto-musk) | to: deliver(B-HOST/B-PROOF/V-MIX/SD-01) | status: executing 91/103 | outcome: b_a02_delivered | commit: auto-musk df232ca / auto-os(B-A02) | next: fix test_host_proof_mix.py and close B-HOST + B-PROOF + SD-01`

### 2026-12-05 `B-HOST` + `B-PROOF` + `V-MIX` + `SD-01` 交付（`97/103`）
- **宿主/证明与异构组合验收**：
  - `AUTO_OS_ACE_MIN_E2E=1 cargo test -p os-desktop --features ace-min -- --test-threads=1`：**46/46 PASS**（37 单元 + 5 `ace_desktop` + 4 `ace_min`）。
  - `python scripts/tests/test_host_proof_mix.py -v`：**2/2 连续通过**（`63.023s` / `62.781s`，4/4 `OK`：headless+真窗 `--ace-min`、`011-calculator,012-clock` 激活/关闭/重开、负向 `--ace-engine vm` 与篡改 `ace-candidate.json` 拒绝、`V-MIX` 三应用、`scripts/desktop.ps1 -Track iced -CandidateDir` + `AUTO_DESKTOP_RQHOST=1`）。
  - 独立复审 `B-HOST & B-PROOF Reviewer`（`d9a104a9`）：**`PASS`**（0 P0、0 P1；独立 2/2 复跑 `63.919s` / `67.740s` `OK`）。
  - 规范文档 [ace-desktop-and-app-compatibility.md](file:///d:/autostack/auto-os/docs/specs/shell/ace-desktop-and-app-compatibility.md)（`SD-01`）已补齐 29/29 活跃产品 App 矩阵与候选 blake3 digest（进度 `91/103` → `97/103`）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r31 | round: 32 | from: deliver(B-HOST/B-PROOF/SD-01) | to: deliver(B-ASSEMBLY/T-05..T-07) | status: executing 97/103 | outcome: b_host_proof_delivered | commit: auto-os(B-HOST+B-PROOF) | next: run B-ASSEMBLY full candidate verification and T-05..T-07 closeout`

### 2026-12-05 `B-ASSEMBLY` + `T-05` / `T-06` / `T-07` 终验收与归档收口（`103/103`）
- **候选身份（`D:/autostack/plan-artifacts/plan-064/auto-os/build/debug/ace-candidate.json`）**：
  - `auto-ui-tool.exe`: `c2eb24c63b0e39793baf2d756739727502add5f4723ac1db5a1fde557f1be387`
  - `ui-desktop.exe`: `35c4ffc74326f2be5244d68dcb0d75ae623ab87723c98b643e4148a2d51fba0c`
  - `auto.exe`: `2ae303d6992b9420b130458f3cf6de48aeac711d3640752b93d7372e8f3c6562`
- **全组合验收（同套候选 digest）**：
  - `apps.manifest`：`active=29`（`28` `"launch": "ace"` + `1` `"launch": "native"` `auto-scape`），`auto-kanban` 已退役；`pwsh -File scripts/check-app-submodules.ps1` `healthy`。
  - `python scripts/tests/test_v_shell_age.py --strict-shell`：**8/8 PASS**（`hard_failures=0`）。
  - `python scripts/tests/test_v_neg_and_ba01.py`：**5/5 passed**。
  - `python scripts/tests/test_host_proof_mix.py -v`：**4/4 `OK`**（`66.194s`）。
  - `auto-musk` `tests/ace_acceptance.py`：**4/4 `OK`**（`69.136s`）。
- **独立终审与归档**：
  - `B-ASSEMBLY-R & T-05 Final Reviewer`（`7c2e13e7`）：**`PASS`**（`B-ASSEMBLY-R: PASS`, `T-05: PASS`；0 P0/P1/P2；独立复跑 `V-SHELL-AGE --strict-shell` 8/8、`V-NEG & B-A01` 5/5、`test_host_proof_mix.py` 4/4 `64.197s`）。
  - 上游基线：`auto-lang master @ 95127a4132`、`auto-ui master @ 26ae2453`、`auto-musk main @ df232ca`、`auto-down master @ 5b2dd60`、`auto-os-config main @ bf4b462`。
  - `SD-01` [ace-desktop-and-app-compatibility.md](file:///d:/autostack/auto-os/docs/specs/shell/ace-desktop-and-app-compatibility.md) 已定稿；`PLAN-064` 归档至 `docs/plans/archive/064-ace-desktop-and-app-migration-batches.md`，`.wt/os-064` 经 `wt-guard.sh` 核验后清理（进度 **`103/103`**）。

`stage: goal | plan_id: PLAN-064 | plan_revision: r32 | round: 33 | from: deliver(B-ASSEMBLY+T-05..T-07) | to: archived | status: archived 103/103 | outcome: plan_064_archived | commit: auto-os(archive PLAN-064) | next: none`

### 2026-12-05 归档后补齐收尾（`T-06` Spec 同步 + 正式报告 + `T-07` 清理与保留登记）
- **正式交付报告**：[plan-064-ace-migration-closeout.md](../../reports/plan-064-ace-migration-closeout.md)。
- **规范同步 (`SD-01`..`SD-03`)**：
  - `SD-01` [ace-desktop-and-app-compatibility.md](../../specs/shell/ace-desktop-and-app-compatibility.md)（修正活跃应用列表、`SD-PHASE`/`SD-OS-WAVES`、关联报告；SHA256 `89664d20f05e3dcbc1c1061061195996a8e5cadfb9d692754ede0463162c4bb9`）。
  - `SD-02` [desktop-app-launch.md](../../specs/shell/desktop-app-launch.md)（新增 `LD-10`；SHA256 `15dd84148e9ee0e1e5309aeba37283d10cad336952fd6dfe70a506b52e900055`）。
  - `SD-03` [independent-repositories.md](../../specs/apps/independent-repositories.md)（新增 `PLAN-064` 25 子模块固定 SHA + 1 本地 + 3 外部兄弟仓 + `auto-kanban` 退役基线；SHA256 `c954312d398d38c2c30cb78a976f5ab312eaeffad93ba5a30d222a692e3ae9b5`）。
- **清理与保留登记 (`T-07`)**：
  - `.wt/os-064` 确认已移除；已合入分支 `auto-os/plan-064-dev` (`90e950f`) 与 `auto-ui/plan-064-dev` (`ede32fe4`) 已安全删除（`git branch -d`）；未合入 `auto-ui` 分支 `fix/os064-a2r-stem-and-pkg-perf` (`389cba53`) 原样保留待其 owner 处理。
  - `D:/autostack/plan-artifacts/plan-064/` 已回收 `73,173` 文件 / `50,637,720,355` 字节，仅保留 `4` 文件 / `559,453,519` 字节候选包（`ace-candidate.json`, `auto-ui-tool.exe`, `ui-desktop.exe`, `auto.exe`）并于 `D:/autostack/plan-artifacts/.retention/policy.json` 登记具名保留（`cleaned-with-named-hold`）。
- **清理后 `main @ 311e2fd` 全门复验通过**：`check-app-submodules.ps1` `healthy` (`4.13s`)、`test_v_shell_age.py --strict-shell` `8/8 PASS` (`30.17s`)、`test_v_neg_and_ba01.py` `5/5` (`5.86s`)、`test_host_proof_mix.py -v` `4/4 OK` (`65.874s`)、`cargo test -p os-desktop --offline` `36+5 PASS` (`87.23s`)。

### 2026-12-05 三项实质缺口补齐与终态复验（`V-SHELL-AGE` 3 端行为 + 双 Gallery + Vue 轨）
- **上游 `auto-ui` (`master @ 505f04f3`)**：落地 `170171fa`（U1 `a2r` stem 清洗、U2 包装载性能、U3 `use.web` 适配）、`d60bae66`（`focus_ring_js` 去重逗号修复 ACE-Vue SFC）、`da07514b`（`editorBridge.ts` TS 5.9 `ArrayBuffer` 修复）、`505f04f3`（`host.rs` 64 MiB worker 栈修复 Vue desktop host）。
- **候选重签（`ace-candidate.json`）**：`auto-ui-tool.exe` = `9b1f2f229c312cc97206f627bd562a8c4d7fd1508d34160d001285b35197b114`，`ui-desktop.exe` = `35c4ffc74326f2be5244d68dcb0d75ae623ab87723c98b643e4148a2d51fba0c`，`auto.exe` = `2ae303d6992b9420b130458f3cf6de48aeac711d3640752b93d7372e8f3c6562`；已建 `ac_text_runtime.lib` 与 `ace_collections_runtime.lib`。
- **7 门全量回归通过**：
  - `check-app-submodules.ps1`：`healthy` (`7.38s`)；
  - `test_v_shell_age.py --strict-shell`：**18/18 PASS** (`54.59s`，Node 根与 `shell.at` 三端 `ace`/`ac`/`a2r` 行为与等价性 + 改源重建/错源拒绝/恢复 + `desktop.at`/`switcher`/`notification_center`/`dashboard`)；
  - `test_galleries_ace.py -v`：**4/4 OK** (`53.18s`，`widgets-gallery` ACE AV 目录渲染 + `ui-gallery` Vue 生产构建 + `vm` 拒绝)；
  - `test_vue_desktop_track.py -v`：**3/3 OK** (`63.53s`，`-Track vue -DryRun` + 隔离 `DESKTOP_OS_ROOT` 实起 HTTP 200 & `apps-registry.ts` + `AUTO_UI_ACE_VUE=1` `desktop-host`/`auto-minesweeper` SFC 构建与负控)；
  - `test_v_neg_and_ba01.py`：**5/5 passed** (`7.60s`)；
  - `test_host_proof_mix.py -v`：**4/4 OK** (`74.38s`)；
  - `cargo test -p os-desktop --offline`：**36/36 unit + 5/5 `ace_desktop` PASS** (`37.59s`)。

### 2026-12-05 收尾三项后续处理（AC 冒号修复 + 候选迁入 `.auto` 清零 `plan-artifacts` + 债务登记与推远端）
- **上游 `auto-ui` (`master @ 5fb02719`)**：在隔离 worktree `.wt/os-064-acstem` 新增 `crates/auto-ui-runtime/src/ui/ace_ac_guest.rs::sanitize_module_stem` 与单测 `sanitize_module_stem_handles_package_entry_keys`（2/2 PASS），解锁 `switcher.at`/`notification_center.at`/`dashboard.at` 的 `AC` 包轨（`V-SHELL-AGE` 升至 **21/21 PASS**）。
- **候选迁出与 `plan-artifacts/plan-064/` 全删**：4 文件候选包迁至 gitignored `D:/autostack/auto-os/.auto/ace-candidate/`（`auto-ui-tool.exe` blake3 `9ec1bbf19e6f5379bb80134e25199f628022260b86294b33918c990a577c6b2f`，`ui-desktop.exe` `35c4ffc74326f2be5244d68dcb0d75ae623ab87723c98b643e4148a2d51fba0c`，`auto.exe` `2ae303d6992b9420b130458f3cf6de48aeac711d3640752b93d7372e8f3c6562`），5 个 `scripts/tests/*.py` 均改为默认读 `OS_ROOT/.auto/ace-candidate`；`D:/autostack/plan-artifacts/plan-064/` 已整目录删除（`deleted-at-merge`，`remaining_files=0`，`remaining_bytes=0`，`holds=[]`）；各独立应用 `tests/ace_acceptance.py` 可通过 `AUTO_UI_TOOL_BIN=D:/autostack/auto-os/.auto/ace-candidate/auto-ui-tool.exe` 指定；7 门全量回归通过（`V-SHELL-AGE` 21/21 `58.59s`，`test_galleries_ace.py` 4/4 `40.86s`，`test_vue_desktop_track.py` 3/3 `67.93s`，`test_v_neg_and_ba01.py` 5/5 `8.13s`，`test_host_proof_mix.py` 4/4 `77.80s`，`os-desktop` 36+5 `81.37s`，`check-app-submodules.ps1` `4.75s`）。
- **债务登记（`docs/plans/DEBTS.md`）**：`OS064-AC-PKG-COLON`（closed）、`OS064-A2R-DESKTOP-STORAGE`（open）、`OS064-UIGALLERY-VUE-ONLY`（open / by-design boundary）、`OS064-VUE-HOST-API-GLUE`（open）。
