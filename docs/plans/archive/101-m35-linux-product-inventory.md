---
plan_id: PLAN-101
status: archived
feature_name: M3.5 S5a · Linux 应用入口、产品去重与逐仓迁移清单
author: [Codex]
created_at: 2026-12-19
updated_at: 2026-12-19
plan_revision: 4
supersedes_spec_components: []
new_spec_components: [docs/specs/release/m35-linux-product-inventory.md]
touched_goals: []
affects: [auto-os, apps, release]
current_step: 9
total_steps: 9
---

# [PLAN-101] M3.5 S5a · Linux 应用入口、产品去重与逐仓迁移清单

## 0. 变更摘要

**r4 · 平台证据独立。** 本案在 Spark 核清单，不逐案 SSH。x64 非图形及真实现场交 OS-102。按[模板](../../../../auto-lang/docs/guides/m35-spark-execution.md#w-handoff)交 [W3a](../../../../auto-ui/docs/plans/278-m35-windows-ui-desktop-acceptance.md) Windows 原生、[W3b](../102-m35-aunix-wayland-acceptance.md) 来宾实窗。可先归档清单，不等待现场签收。

**Spark 主办清单生成和逐仓核查，Windows 在 W3 独立对账。** S 从 T-01 开始，T-02 先从 Git 与 C01 做独立复算。无需等 UI-277 的最终验收、OS-100 发行采用或全部应用移植。交付一份能回答“所有产品在哪里、各平台验证到哪一步、下一步由谁做”的可重建清单。

## 1. 目标

1. 保持 [C01](../../specs/release/m3-release-app-scope.md) 已冻结的 M3 发行口径，另行盘点所有 Linux 产品、各入口和未登记候选。每项有来源、归属、阶段、阻塞证据和下一步。不得靠丢掉空检出、同产品第二入口或缺服务项来缩小分母。
2. 把每项的 Windows、Spark ARM64、Aunix x86-64 情况分开。编译、真窗口、业务、发行安装、恢复分别记录。给 S5b 发首发五款及后续批次，供 S5c、S5d 对账。
3. 首次交付时以冻结输入为准。后续从相同输入可重建同一结果，来源改变能定位所影响的行和待复验项。此处不批量改应用代码、不改发行范围、不安装软件、不自动为每款应用占用计划号。

## 2. 架构方案

建立两层清单。入口层按清单中的稳定 `id` 保留每一条，物理副本作为来源记录。产品层明确列出产品与入口的一对多关系，按产品计覆盖率。另设平台样本、发现但未登记、已批准范围外、历史别名和发行版保留软件的对照区。以[应用清单](../../../apps.manifest)为产品登记事实源，报告不能反向改登记。

| 角色 | 工作 | 交付与复核 |
|---|---|---|
| S · Spark | 维护唯一实施树，读 AutoOS main 的清单和 gitlink，核各应用实际入口，编写生成器、检查器和测试 | 登记 OS 提交、原始摘要、映射和差异，向各应用与 S5b 交逐行任务 |
| W3 · Windows 集中验收 | 用同一提交独立解析原始清单和 C01，复核兄弟 clone、Windows 可用入口、路径大小写、现有产品验收与平台例外 | 回传逐行差异和证据，区分本机较新提交与 OS 已采用 pin。不得用本机能启动推断 Linux 可用 |
| UI/OS/应用负责人 | 核对本仓包名、入口、服务和实际交付提交。Aunix 只复用已验 x86 目标证据 | 不能获得证据时登记未验、责任仓、待补输入及重验触发，不虚构计划号或签收人 |

## 3. 技术栈

Python 标准库、Git 只读树查询、JSON、Markdown、现有 OS 注册表与健康检查。主机专属绝对路径和临时目录不作为产品身份。生成可机器核对的清单和供人阅读的分组视图，两者由相同数据派生。禁止维护第二份产品注册表或修改遗留 specs.json。

## 4. 需求分析与背景调查

- [Design 83 §5](../../../../auto-lang/docs/design/83-spark-native-linux-and-arm64.md#ui)、[S5a 分派](../../../../auto-lang/docs/design/strategy/v06-m35-delivery-roadmap.md#s5a)、[OS-098](../archive/098-m3-release-scope-freeze.md)、[独立仓约定](../../specs/apps/independent-repositories.md)、[目录映射](../../design/strategy/app-directory-names.md)、[桌面启动声明](../../specs/shell/desktop-app-launch.md) 与 [AGENTS.md](../../../AGENTS.md) §§2～4。
- 立项核 AutoOS `0d30af3`，C01 冻结为 29 个入口、28 个产品。当前清单 27 条 repo/ace、1 条 repo/native、1 条 local/ace，`.gitmodules` 有 25 个子模块声明。数量仅用于核查，不能以子模块数量代替产品数。含 `../auto-musk/front/ace`、`../auto-down/jade-garden/front/ace`、`../jade-edit`、本地 `apps/auto-syslog` 及嵌套子目录。
- [verify-app-links.py](../../../scripts/verify-app-links.py) 使用 [既有导入记录](../../reports/v0.6-app-import.json)、清单、Git 索引与模块映射。`--metadata-only` 只验元数据。另核 [check-app-submodules.sh](../../../scripts/check-app-submodules.sh) 的组合检出健康。不要为了绿灯执行 reset、init、切分支、更新 gitlink 或清理他人目录。
- [UI 注册表](../../../../auto-ui/crates/auto-ui-compiler/src/app_registry.rs) 的 `scan_apps`、`scan_app_root`、`manifest_ids_for_container` 和[运行入口](../../../../auto-ui/crates/auto-ui-runtime/src/ui/session.rs) 是消费方。核实际容器优先、manifest 补充和 id 去重，不能简单列目录。`examples/ui/002-counter` 为平台样本。核 [UI-277](../../../../auto-ui/docs/plans/277-m35-spark-counter-four-modes.md) 的后端/窗口字段和 [OS-100](../100-m35-aunix-desktop-release-adoption.md) 的安装态记录。

## 5. 详细设计

### 5.1 入口与产品

S 在 `~/autostack/.wt/os-101/auto-os` 创建 `plan-101-dev`，W 只读核同一提交。正式应用代码只在独立 clone 开发，OS 组合检出只核 pin，不作修改。各平台原始调查结果、临时 JSON、对账和失败日志进各自已登记 plan-101 材料目录。仓库仅保留可维护的生成逻辑、必要规则、测试、规范和正式清单文档。不得递归扫描用户主目录。

1. 冻结 `git rev-parse HEAD`、`apps.manifest`、`.gitmodules`、C01、应用导入记录和已批准的来源根。区分父仓树中的 gitlink SHA、组合检出的实际 SHA、独立 clone HEAD 和登记子目录。按路径组件找最近的 gitlink，不能用简单前缀命中相似应用名。组件路径、pac 文件需存在于对应版本才能签源码可用。
2. 解析每条 id、repo、kind、status、launch、ports、daemon 和来源。拒绝重复 id。允许已登记的兄弟路径，校验归属和实际 repo 根。不得将任意 `../` 当作可信根，不能从未批准位置加载配置或运行脚本。对同一入口的容器与虚拟登记保留来源和实际优先级。来源同名但版本或 pac 不同标冲突，不能默选最新。
3. 使用声明式小表表达已知别名及其证据。`jade-garden`、`jade-edit` 计作一个 AutoJade 产品，保留两个入口及各自状态。产品不可仅因其中一个入口正常就显示全部通过。未知近似名称、同端口、同标题和路径改名不得自动合并。`015-notes` 是产品稳定 ID，项目以真实 `apps/auto-notes` 为准，旧 UI 示例单列。
4. 从获准的产品仓清单、OS 注册、app 目录和 C01 交叉找漏项。独立仓、本地宿主内置、嵌套、缺 checkout、无法构建、暂停、未登记和批准排除分类保留。首发之外也需逐产品说明。未登记候选单列，等产品负责人确认登记依据后才进入正式分母。发行版保留的 COSMIC 软件和平台样本分列。
5. 冻结 C01 与现行产品清单并排输出。对真实新增、移除、重命名、分拆和合并给出旧键、新键、来源、负责人和对两种分母的影响。未知变动阻断清单签收。不能以旧数字硬编码覆盖当前清单。

### 5.2 首发五款逐行核查

| C01 ID | 真实入口根 | 首轮必须明确的依赖和最小验收动作 |
|---|---|---|
| `015-notes` | `apps/auto-notes` | 核服务或本地存储的实际配置、中文输入、保存、失败保旧、重启回读。复用 X4 真包，不能从看到首帧推断写入成功 |
| `027-file-manager` | `apps/auto-explorer` | 核文件系统权限、目录、打开与失败恢复。将文件选择服务和应用浏览行为分开 |
| `auto-term` | `apps/auto-term/app` | 核子目录、启动声明、PTY/进程、输入输出与退出回收。禁止把仓根当项目 |
| `028-launcher` | `apps/auto-launcher` | 核桌面注册、发现、启动、焦点与失败提示，记录是否依赖真实 shell |
| `os-config` | `apps/auto-os-config/auto` | 核嵌套工程、配置服务、读写与可逆恢复。使用隔离数据，不操作真实系统配置 |

这些动作是 S5b 的验证入口，S5a 只要求核查真实能力、形成可执行记录，不能把拟议动作写成实测结果。

### 5.3 每项应交什么

- **身份**　product_id、入口 id 列表、repo、源码根、工程入口和版本、OS pin、构建方式、实际 launch、owner 仓与模块、C01 类别与批准依据。产品记录引用入口记录，不能复制后独立维护。
- **依赖**　受检 AV、A2R、独立/RQ、后端特有功能、daemon、网络与端口来源、文件/输入/GPU/字体/媒体、provider、安装和恢复、依赖的计划号或已交接口。公开记录不含凭据、个人绝对路径或私有配置。
- **三机证据**　每个平台分别记录主机架构与窗口协议、构建/启动/交互/安装/恢复、实际用例、版本、证据来源及缺口。区分未验、阻塞、失败、已验和经批准不适用。仅有 Windows 证据的 Linux 格保持未验。缺承诺模式须有依据，不能机械推广 Counter 四格。结果不混用旧 Windows 测试和新 ARM64 构建。
- **逐入口四列**　`spark_native`、`aunix_ssh`、`windows_native`、`aunix_wayland` 各存操作、状态、来源修订、证据摘要和重验条件。一个入口保留一个产品映射。Aunix SSH 仅覆盖装载前检查、CLI 与无头测试。GUI 需要 W3b 的应用、进程、操作及恢复记录。H3 只能证明候选就绪，实际发行采用需 H4。
- 在四列外为每条证据保存执行机、ISA、协议、实际进程和动作。spark_native 下的 X11 与 [UI-279](../../../../auto-ui/docs/plans/archive/279-m35-spark-nested-weston.md) 的嵌套 Weston 分行。[OS-103](../103-m35-aunix-arm64-kvm-feasibility.md) 单列实验来宾证据，不增加产品分母，不得填任一 x64 格。旧数据缺环境时保留来源与待验。aunix_ssh 沿用旧字段名，指来宾非图形实跑，单有 SSH 可达不能通过。
- **后续执行**　每个待迁项提供一条可定位的下一步、先决条件、责任仓、验证路径、分批建议和重验触发。已有计划引用文件和提交，未立项写明待立和范围。先发五款，再按编辑阅读、媒体、工具与其他分批。应用变更只重核受影响条目，公共工具或 ABI 变化按实际消费者扩展。
- **可重复性**　拟新增 `scripts/m35_linux_inventory.py`，纯标准库，支持显式 OS 根、输入快照、输出目录、对比上一份和校验模式。必要的版本化小表存放在同仓产品规范旁，字段写入 SD-01。按稳定键排序，机器路径、时间和日志放单独证据。两次同输入输出逐字节可比。正式发布采用 `docs/reports/m35-linux-product-inventory.md`，不入库每轮原始 JSON。

### 5.4 跨机交接

S 固定版本与输入 SHA，独立从 Git 和 C01 复算稳定 id、物理路径、别名和首发五行，不使用生成器结果作唯一预期。按 §9 登记给 W3，Windows 用独立命令重算同版公共投影并记录本机差异。S 接 UI-277、OS-100 已交的证据，未交写待验。T-07 交 S5b、S5c、S5d，不等待 Windows 回执。

### 规范增量

| delta_id | add/modify/retire | target | before/after | rationale | acceptance IDs |
|---|---|---|---|---|---|
| SD-01 | add | docs/specs/release/m35-linux-product-inventory.md | 补入口、产品、发现项、平台证据、去重与重验规则，保留 C01 原表 | 使扩面可复算且不改变发行分母 | AC-01～05 |

M3.5 路线只回填正式报告、覆盖量和责任交接。不得将 M3 选配自动升格，不能将清单完成写成应用迁移完成。

## 6. 测试设计

以下均为待执行。先在各自干净树核元数据。健康检查对真实组合检出运行，独立工作树未初始化的子模块单列，不得只凭该状态删除产品。

```bash
set -euo pipefail
git rev-parse HEAD
git ls-tree -r HEAD -- apps
git config -f .gitmodules --get-regexp '^submodule\..*\.path$'
python3 -B scripts/verify-app-links.py --root "$PWD" --metadata-only
```

W3 执行时，Windows 在同版只读对照检出使用 PowerShell 7。以下输出仅用于独立初核，随后逐行对照实际 repo 和 pin。

```powershell
$rows = (Get-Content -LiteralPath apps.manifest -Raw | ConvertFrom-Json).apps
$rows.Count
$rows | Group-Object id -CaseSensitive | Where-Object Count -ne 1
$rows | Select-Object id,kind,launch,repo,status
Get-FileHash -Algorithm SHA256 -LiteralPath apps.manifest,.gitmodules
git ls-tree -r HEAD -- apps
```

T-03～05 后执行以下拟新增入口。`P` 为已登记的新轮次绝对目录。真实组合仓上按需再运行 `bash scripts/check-app-submodules.sh` 或 `pwsh -File scripts/check-app-submodules.ps1`，核内部诊断和退出码。

```bash
set -euo pipefail
python3 -B -m unittest discover -s scripts/tests -p 'test_m35_linux_inventory.py'
python3 -B scripts/m35_linux_inventory.py build --root "$PWD" --out "$P/run1"
python3 -B scripts/m35_linux_inventory.py build --root "$PWD" --out "$P/run2"
python3 -B scripts/m35_linux_inventory.py verify --root "$PWD" --input "$P/run1"
python3 -B scripts/m35_linux_inventory.py diff --before "$P/run1" --after "$P/run2"
```

| ID | 输入 | 预期结果与反控 |
|---|---|---|
| V-01 | 冻结 C01 与当前 manifest、Spark 独立两种读法，W3 复核 | 现基线 29 个唯一入口、28 产品和 5 首发。删除一项再重复另一项，数量相同仍拒绝 |
| V-02 | 父仓 gitlink、兄弟、local、嵌套、未检出、错 pin、重名副本 | 来源清晰，错根与冲突不静默成功，空检出保留行，宿主内置不误作独立仓 |
| V-03 | AutoJade 两入口、Counter、真实 Notes、示例、选配、系统保留软件 | 产品和入口各自守恒。未批准别名、样本计入首发或旧示例替代真实产品均拒绝 |
| V-04 | 两次重建、变更一个 pin、修改共享工具、改变机器绝对路径 | 公共投影同输入可复算，单项变动定位到对应行，共享变更影响消费者，机器路径不造成产品变化 |
| V-05 | 删证据、以编译代交互、Windows 代 Linux、Weston 或 ARM 来宾填 x64、SSH 填真窗或 H3 填 H4、缺责任人或重验条件 | 校验器拒绝虚假通过，合法待验保留，逐产品可追至实际后续工作 |
| V-06 | Spark 独立对账、W3 交接、S5b 首批接手 | 首发、嵌套、别名、缺检出与非首发可复算。Windows 和来宾 GUI 差异分别给 W3a、W3b |

## 7. 验收标准

| ID | 阶段 | 关闭条件 |
|---|---|---|
| AC-01 | work | V-01、02 所有输入行、来源与产品反查完整，无静默遗漏 |
| AC-02 | work | V-03 分母、别名、首发与平台样本定义正确，C01 和 apps.manifest 不变 |
| AC-03 | work | V-04 结果可重建，真实增删与同数替换可检出 |
| AC-04 | work | V-05 每个产品及入口有四列独立状态、环境明细与错架构拒绝证据、依据、责任与下一步，待验不作通过 |
| AC-05 | work | V-06 已独立核对清单、登记 W3a、W3b，形成首发和后续分批清单 |
| AC-06 | review | 独立从原始输入复算分母，核误合并、漏仓、旧证据、SD 和遗漏 |
| AC-07 | merge | 冻结版本重复构建一致，正式报告与规范对应，归档及清理可核 |

## 8. 执行步骤

- [x] T-01 · work · S 冻结 §4 事实源、主检出和组合检出身份，准备 W3 交接。保留缺失仓及分母。V-01，AC-01。
- [x] T-02 · work · S 可与 T-01 并行准备。冻结后从原始 manifest、C01 和 gitlink 独立列入口、别名与五项来源，留 W3 可复算依据。V-01、02，AC-01。
- [x] T-03 · work · S 接 T-01，写生成器和 `scripts/tests/test_m35_linux_inventory.py`，核 gitlink、容器与兄弟来源、local 和未检出。V-01、02，AC-01。
- [x] T-04 · work · S 接 T-03，落实别名、排除、入口到产品映射及分母守恒，补发现项对账。V-03，AC-02。
- [x] T-05 · work · S 接 T-04，补验证和差异模式、重复构建及单变异测试。V-04、05，AC-03、04。
- [x] T-06 · work · S 接 T-02、05，逐行核独立投影与生成器输出，先五款再补所有产品的责任、证据和重验入口，构造 SSH、Weston 与 ARM64 来宾冒签反控，登记 W3a、W3b。V-05、06，AC-04、05。
- [x] T-07 · work · S 接 T-06，形成正式报告和 S5b 分派，S 用首发及非首发抽样演练接手。V-06，AC-05。
- [x] T-08 · review · 独立复核 T-01～07，从清单另算产品和首发，重放变异并检查未验项和 SD。V-01～06，AC-06。
- [x] T-09 · merge · 接 T-08，按冻结提交重建与对账，核仓库边界、文档及采用入口，归档并清理本案材料。AC-07。

## 9. 复审记录

2026-12-19 · stage: new · PLAN-101 r1 · outcome: pass · next: work（T-01 ∥ T-02）。用户批准 S5a。基线 OS `0d30af3`、C01、Design 83 §5。已静态核清单和现有工具，未执行生成器或产品验证。各步在此登记版本、输入摘要、真实数量、差异、失败重放和接收人。

2026-12-19 · stage: new · PLAN-101 r2 · outcome: pass · next: work（按 §8 首个未完成项继续）。用户批准集中验收。S 以独立于生成器的读法校准清单，Windows 清单差异和实际入口由 W3 集中对账。 此修订取代旧记录中等待普通 Windows 回执的条件，原有实测、首败和回执请求保留，不代勾任何步骤。合入前在此记录来源提交、影响面、检查名、目标、独立预期、回退及接收计划 [W3 · UI-278](../../../../auto-ui/docs/plans/278-m35-windows-ui-desktop-acceptance.md)。

2026-12-19 · stage: new · PLAN-101 r3 · 用户批准按操作环境拆分 W3。清单区分四类证据和两项 W3 交接。 此处只调整交付与验收范围，未新增实测结论。

2026-12-19 · stage: new · PLAN-101 r4 · outcome: pass · next: work / T-01。按用户批准的 M3.5 路线 r16 修订。保留既有四列，增加本机协议、ARM 来宾身份和 x64 非图形归属，防止跨架构冒签。 保留原状态、已验范围与历史记录。此处只评审计划，不计产品实测。

### 2026-12-19 · work · r4 · T-01、T-02

Spark Codex 依用户四案并行分工单写。主检出 `main`、专树 `~/.codex/worktrees/os-101/auto-os`（依 Codex 工作树布局，已关联，`plan-101-dev`）基面 `5b82222d965a369ebbf27f53a517cd2f1ded22dc`，r4 原文 SHA-256 `780483e3c4a06ed2b023b3f382066761eac2762c16e5c02efd9ca0e998246e9e`。材料范围 `~/autostack/plan-artifacts/plan-101/auto-os` 已登记，仅保留本案临时核验。组合仓只读用主检出，专树未初始化应用，禁止更新 gitlink。

- V-01、02 · 冻结 `apps.manifest`、`.gitmodules`、C01、导入报告 SHA-256 依次为 `9c4e0f8eb7805bc6c5863edca6b7ca0c786a873a06db06ef4b1c597ee07b8be8`、`5e8e1cb6ee754fb3dd56af07d3d8be5b3167d688dfcef19d85f7f7482e9a9a1a`、`d724133a4c97392eda27b3adac83b50ea629d2ea8dd38b7c8a7dfd93483f41ac`、`3aa08f0d164650a57b069d79103b8590ba63b4ca548f5b44625ad27782c27ac8`。C01 指向 `84604e5f` 的登记与当前同 blob `b5ee6907`。UI 注册表 `e5df9779214831673e3acb0bbc6b298e5e7b645f` 的 expand_apps_container 仅取直接子目录，manifest_repo_roots 取 active repo 的实际 pac 根，后补缺失 id。兄弟来源限登记路径及产品同名 clone。
- T-02 · 独立读取 `git show <基面>:apps.manifest` 和 C01 §3.1 W3/W4 行第二列首个代码键，按路径前两段精确查 `git ls-tree <基面> apps/` 的 25 个 pin。逐 id 输出 [repo, kind, launch, pin 或 null, 产品（仅 jade-edit/garden → AutoJade）, 首发布尔]，JSON sorted keys、UTF-8、indent 2、尾 LF。独立输出摘要 `9b674cbc42a2d80f451a9207657460aa0b189cd561b251eedc7405df3c1a50f2`，29/28/5，exit 0、0.028s。初次按段内全文查首发混入依赖，断言 exit 1、0.094s，已修正读法。C01 §3.3 含 C08 的 jade-garden，正文旧统计不作互斥分母，保留原表。
- `python3 -B scripts/verify-app-links.py --root "$PWD" --metadata-only` 在专树原样 exit 1、0.102s，旧校验不接受 auto-get 的 SSH URL，历史导入 pin 亦非当前身份。主检出 `APP_OS_ROOT=… bash scripts/check-app-submodules.sh` exit 1、0.391s。顶层仅 Notes、Todo 与 pin 相符，23 个未初始化，另 Notes/vendor/auto-down 未初始化。Bash 版缺 python 别名报告入口 0，直接 Python 3 复算 repo 28；缺件按行记，禁以 health 绿灯作为清单输出。全程不改应用、登记或组合。

### 2026-12-19 · stage: work · r4 · T-03～07 · outcome: pass

专树 `plan-101-dev`，生成器和测试 `b757a4e`、`d236d4ca37cee51c2c7a6b43eda2c08b8dfc4fcb`，正式报告、SD-01 和债务 `ed42e3a43691dea1ab37987e4c907473eb121a06`。以下为 Spark Linux ARM64、Python 3.12.3、Git 2.43.0，纯标准库，无编译或网络。材料见首轮登记。各次清理含在用例时长，未另计。

- T-03～05 · V-01～05、AC-01～04。按 §6 unittest discover 加 TestResult.startTest/stopTest 计时。初版 8/8 exit 0、2.660s。补识别开发仓清单及 OS-095 历史后 9/9、2.945s。最终版进程核空，等待 0，发现 0.012408s、执行 2.949019s、整命令 2.987s，9/9 无跳过，exit 0。用例身份均为 `test_m35_linux_inventory.Inventory.test_` 加下表名称。耗时含临时 Git 仓创建、子进程与清理。

| 用例 | 判据 | 初版 / 扩展 / 最终秒 |
|---|---|---|
| evidence_forgery_and_missing_fields | 10 种伪造及报告损坏全拒，恢复后通过 | 1.129357 / 1.127002 / 1.143645 |
| external_partial_alias_and_discovery | 仅 Garden 在场，双入口均保留，新增目录另列 | 0.136772 / 0.140986 / 0.159396 |
| frozen_sources_and_same_count_substitutions | 工作区改动、删一重一、同数替换均拒 | 0.161946 / 0.191090 / 0.156708 |
| missing_version_paused_and_untrusted_history | 非仓入口、暂停行、历史前缀冲突 | 未新增 / 0.219348 / 0.222726 |
| nested_and_conflicting_physical_sources | 错 pin、嵌套工程、冲突与错仓拒绝 | 0.313430 / 0.313292 / 0.330321 |
| rebuild_relocate_and_diff | 换根同字节，单 pin 影响 1，公共改动影响 29 | 0.463763 / 0.464690 / 0.493161 |
| scope_products_launch_and_history | 产品守恒、首发、历史、内置、候选与样本 | 0.115093 / 0.137028 / 0.135170 |
| unapproved_paths_and_unknown_alias | 未批准外部根、近似目录和改名拒绝 | 0.113767 / 0.137394 / 0.130042 |
| unreviewed_scope_and_missing_module | 示例替代产品或缺 gitlink 拒绝 | 0.172101 / 0.175092 / 0.177442 |

- T-06 · V-05、06。首版探针 build/verify 0.094/0.093s，补校验后的 build 0.081/0.117s 均 exit 0。正式 `scripts/m35_linux_inventory.py` 用 §6 命令将 root 指向实际组合主检出，以 `--revision 5b82222d965a369ebbf27f53a517cd2f1ded22dc` 冻结，第二轮用 `--snapshot <首轮>/snapshot.json`。build/重建/verify/diff 各 0.090/0.110/0.103/0.027s，`diff -qr` 0.001s，均 exit 0。snapshot、inventory、报告 SHA-256 依次为 `099cd7814ded539761de876d7d151f3b102d90c05946bd7829378b775be77688`、`fdb09620657a49d3f18bf9238be1b9edf5f0f5dacbcdd901724d06822daefbaf`、`115f57338769b4bf372800203435718b240c988c7391f6578eee59fede424eaa`。与 T-02 独立投影逐字段相等，29 行各 6 组状态、来源文件摘要、正式视图唯一性和脱敏核查 0.019s exit 0。真实核到 Notes、Todo、内置 Syslog、AutoDown 的 Garden 四个 pac 和入口，另 25 行未检出。旧体检缺口见 [OS101-SOURCES](../DEBTS.md)。
- T-07 · V-06、AC-05。[正式分批报告](../../reports/m35-linux-product-inventory.md)交首发五款、编辑阅读、媒体、工具和其他。演练按 id 回查 Notes 数据服务、保存与拒写恢复，Term 和设置先补嵌套源码，再验 PTY 及可逆配置。非首发抽取 Syslog 宿主注入、Jade 双入口、Reader 重开、Scape 原生进程。以上为接手检查，未运行应用。AutoEdit 与 AutoShell 交对应仓及 OS 负责人确认登记，当前不计入分母。S5c 按同批范围测量，S5d 复核未验和例外。无应用、pin 或发行范围改动。

#### 里程碑双端交接

共同来源为本案 r4、T-06 冻结输入与上述代码，重建方法见 [SD-01](../../specs/release/m35-linux-product-inventory.md)。按 §6 原始 Git 与清单先独立复算，核 29 个唯一 id、28 个产品、首发 5 个及实际版本差额。旧 Windows OS-095 及 Lang-1324、UI-276 的 X4 Notes 只保留对应旧版本与动作。UI-277 四格与 OS-100 H3 未交。无本期 x64 交付包。版本、入口、工具、协议、依赖变化时按影响复验，恢复原已核版本及旧登记。以下集中待验不阻塞清单归档。

| 检查 | 接收计划与目标 | 必验和反例 |
|---|---|---|
| OS101-win-r01 | UI-278 · Windows 原生 | 同版 Git 对照、目录大小写、登记与实际入口、独立仓和组合差额。拒绝把历史超集填成本期通过 |
| OS101-cli-r01 | OS-102 V-09 · Aunix x64 非图形 | 逐项核来源、包、ELF、CLI 和依赖拒绝。SSH 可达、ARM 或错件不计实跑 |
| OS101-gui-r01 | OS-102 V-07 · Aunix x64 Wayland | 接 S5b 真实应用交互、进程、安装与恢复，首发按报告业务预期。拒绝 Counter 代产品、Weston 代来宾、H3 代 H4 |

### 2026-12-19 · stage: review · r4 · T-08 · outcome: pass

[正式复审](../../reviews/plan-101-review.md) 文档提交 `17c648bee9b4c8bced1560344378aa6f7509c26f`，reviewed_commit `ed42e3a43691dea1ab37987e4c907473eb121a06`，复审时冻结实施写入。AC-01～06 通过。独立 git show、jq、awk、cmp 逐行核来源、别名、首发、25 个 pin 和六组环境 0.032s，单独重跑证据伪造 1 项 1.089s、整命令 1.145s，均 exit 0。SD-01 新增，原文档未替代，未新增目标 ID。复审与实施同会话，未另派复审者。交 T-09 核 AC-07。

### 2026-12-19 · stage: merge · r4 · T-09 · 已合入并归档，待清理

- `plan-101-dev` 复审后专树与主线干净，Linux 等价守卫通过。仅主检出计划簿记变化，rebase 至 `1dc2343` 后 `git range-diff` 四项均为等价映射 `b757a4e → 1cf14ab`、`d236d4c → 9ddd4a3`、`ed42e3a → e23a27e`、`17c648b → 8f5e1d6`。主检出 `git merge --ff-only plan-101-dev` 落地 `8f5e1d6fc43bd9f6af1a141ac149565301a7f39e`，复核报告、规范及测试源码哈希与复审相同。SD-01 SHA-256 `d661b1f6a4012f19413e662728d578b0ebd7ae282eb5078dddc3108dd7ade036`。本仓仅改清单、测试、规范、报告、复审、债务及簿记，跨仓路线由语言仓主办者更新。
- AC-07 冻结版 Python 3.12.3 `-B -Werror` 重跑上表 9/9，0 失败、跳过或条件排除。无编译，进程核空，等待 0。发现 0.012543s、执行 2.844710s、总计 2.896s，含准备及清理的逐例秒数按上表顺序为 1.141132、0.141506、0.153564、0.211084、0.284691、0.489837、0.124976、0.126692、0.170841。build 两次各 0.087s、verify 0.088s、diff 加 jq 断言 0.028s，回读两次产出与工作轮、正式清单和独立预期 0.040s，均 exit 0，版本和摘要同 T-06。旧 metadata 0.109s 和真实组合健康 0.320s 各 exit 1，前者仍拒 auto-get SSH，后者 24 个未初始化项与首次逐字节相同。按本案 §4、§6 只读保留现况，见 OS101-SOURCES。产品执行及 W3 尚待责任案验证。
- 合入范围限清单。应用仓、引脚、原 C01、主机配置及发布默认均无变化。W3b 的引用同步 OS-101、Lang-1397 归档位置。

### 2026-12-19 · stage: merge · r4 · T-09 · cleaned · outcome: pass

归档 `42d2fb22b87e5f2526abb9dbfd4759f8feab9843`。63 个相对链接与锚点通过，0.016s。按用户批准的 Spark Linux 等价守卫复核 `~/.codex/worktrees/os-101/auto-os` 与 `~/autostack/plan-artifacts/plan-101/auto-os` 的父路径、`scripts/check-junctions.sh`、全深 `find -type l`、挂载和活动进程，均无本案占用或链接。首次进程核查因用户级 systemd 的受限 cwd 停止，另一次枚举将 fd 目录误作链接，修正后辨认 systemd、sshd、sd-pam、ssh-agent、sd_espeak-ng-mb 受保护服务，无相关活动迹象，再从头复核守卫。权限范围外未读取描述符内容。

主线已含专树，树无改动或忽略残留，25 个 gitlink 均空。Git 移除专树、已合入分支和空组 0.057s（1,066 文件、203,139,223 B）。按登记核明材料 37 文件、1,218,082 B，逐件清除及移除空父目录 0.0012s。两路径与分支均不存在，登记已转 deleted。无外置安装、构建副本或第二证据目录。产品和外机未执行，未改动其他案。至此清单交付 9/9。

## 10. 待澄清事项

未登记新产品、疑似合并或 C01 范围变更由 OS 产品负责人核定。不同 clone 的提交冲突交应用仓确认，不能擅自改 pin。拿不到实机证据时保持未验并指明下次触发。清单可接收明确的未移植状态，不能接收失去归属或计数来源的记录。
