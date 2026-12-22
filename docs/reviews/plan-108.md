# OS-108 M3 D06 · 首发应用与两代发行候选冻结 独立复审

2026-12-22 · PLAN-108 r2 · stage: review · review_scope: T-05（AC-04） · outcome: pass with notes（T-05 初审 conditional / blocked；Phase 2 复审后解除，见文末「Phase 2 独立复审」；归档裁定见「归档前补记」）

复审对象：主检出 `docs/plans/108-m3-release-candidate-freeze.md`（r2，`status: executed`，T-01～T-04 已勾选）与三棵交付专树——auto-os `codex/os-108`（基面 `2170bb77`，交付提交 `d0096ac5c7c3a996ca8ea468441ed71c0811d373`）、auto-os-distro `codex/os-108-distro`（基面 `655f4163`，提交 `21aab26c0f20d0b51e171ae8326bfef6ef3af8a9`）、auto-launcher `codex/os-108-launcher`（基面 `a75bb87`，提交 `1e379d9d3a38ccf4fad87bf0ad92dfe40c0b56a3`）。

复审方式（verify, don't trust）：对计划 §9 的全部断言按原始证据重读/重算，不转抄实施记录。本复审现场执行：冻结门禁对原件全量重跑（stage、pack、iso、distro、rollback，rc=0）；冻结记录与打包摘要、索引、应用身份逐字段比对；发行仓 `scripts/test-m35-release.py` 在提交态实跑（14 项 OK，1 项 POSIX 执行位跳过）；r02 WSL 门禁日志逐项计数（`check-config` PASS、`test-config.py` 40/40、`build-iso` rc=0）；`scripts/test-config.py` 在 Windows 复跑触发临时目录清理 `WinError 32`（环境性，WSL 同文件 rc=0 为据）；grid 检查 `docs/plans/DEBTS.md`、计划 frontmatter 与 SD-01；逐行读 `check_d06_candidate.py`、auto-launcher 分支 diff（`pac.at`、`src/back/api.at`、`src/front/app.at`，`git diff a75bb87 --stat` 3 文件 +148/−1，无调试输出）；安装机探针收据与截图核对（`auto-os/r02/probe-*.json`、`vm/shots/r2-app-01..05.png`、`r2-cal-*`）。**未重跑 ISO 构建或安装机操作；未修改产品代码、计划文件或证据**（本复审仅新增本文件，债务登记在 DEBTS.md 由实施方合并前追加）。

## 逐项核验（对照 §6 V-01～V-04 / §7 AC-01～AC-05 / §8 T-01～T-04）

| 验证 | 观察（证据 → 关键读数） | verdict |
|---|---|---|
| V-01 · AC-01 · T-01 前置与依赖 | 计划 §9 T-01 记录与原件对读：发行仓主线 `655f416` 祖先关系与 18 文件差异、`flake.lock aef717f9…`、旧代 `plan-106/hold` 22 项 `SHA256SUMS` 复核、`apps.manifest` 29 条/28 产品与 `git ls-tree` 27 gitlink、十仓工具提交。复审现场 `git -C auto-os-distro rev-parse 21aab26c` 与工作树 HEAD 一致、`git -C auto-launcher log -1` 一致；旧代 hold 22 项经门禁 `check_rollback` 实测 22/22。 | pass |
| V-02 · AC-02 · T-02 两代构建与包装后身份 | r01 四款 x86-64 包 + 两个原生件、D06 离线包 r01 与 r02、发行仓提交 `3ad9074e`→`81f60064`→`21aab26c`、ISO r01（`93f4490c…`）与 r02（`b9b987f5…`，4,421,910,528 B，本地重算一致）。复审现场重跑门禁：`stage d06 index` `a7dc0b6d…`、31 文件、12 菜单、2 自启动、六款 source/ELF/manifest/release 与冻结记录全符；`ui-desktop 30b7ed1c…`、RQHost 工具 `d5a2dc02…`、`libautoterm_core.so 75aa2f18…`、`auto-os-config-back-server 770aeabb…`；`check-m35-release.py` 对隔离安装输出 rc=0。发行仓 `test-m35-release.py` 14/14（1 skip）实跑复证。 | pass |
| V-02 · AC-02 · T-02 安装态空盘安装与复验 | r01 空盘安装与两项首败（`OS108-HOST-RQHOST-NOT-RESTARTED`、`OS108-LAUNCHER-MOCK-REGISTRY`）如实记录并修复；r02 ISO 空盘重装（r01 仍占用 UEFI 优先项，擦除 `/dev/sda` 后由 r02 Live 安装）→ 安装代 `xv14x850fpmrwcnsj50qk7bc6yv014ap-autonix-m35-release`。复审核对探针：身份 32/32 摘要一致（探针首跑经 sudo 展开 `$(…)` 得 0/32 的失误已在记录中说明并复跑）；12 格 `--verify-only` 12/12 rc=0；六款独立窗出窗（截图 `r2-app-01..05`：计数器/备忘录/文件管理器/AutoTerm/启动器/配置）；启动器列出 6 项且点选 config 拉起 `autonix-config`；自启动 `rqhost` 与 `config-back` active，`/api/modules` 200；RQ 三款在自启宿主在位与停用后各自缺席拉起、关窗退出来回复跑；用户数据路径按约定生成。 | pass |
| T-02 集中验收交接项 | §9 T-02 记录按 D05-A、C04-A、C05-A、C06-A、C07-A、B08-A、B09-A 逐项列「已验/部分/未落地/同版复用」与归属；与 [分平台交接表](../../../auto-lang/docs/design/strategy/v06-m3-m35-execution.md#handoff) 对读一致：B08-A 复用 OS-102 r2 同版证据（`auto-term@485e7fa`），C05-A 的 Launcher→Explorer→AutoTerm 目录链在 `auto-explorer@b88dcdd` 无终端关联实现（T-01 已记上游缺口），未充通过；其余用户级业务留 OS-109。**范围注记**：交接项不构成本案 AC-02 的「已通过」，已如实列未执行与口径。 | pass（附范围注记） |
| V-03 · AC-02/03 · T-03 反控 | 收据 `auto-os/r02/t03-controls.json` 重读：7 项隔离反控全部 refused=true（换旧包原样/自洽、漏服务自启动/声明、错架构 AArch64、改 flake.lock、缺回退 `d04.json`），每项门禁 rc=1 且安装器 rc=1 文案具名；清洁隔离拷贝门禁/安装器/静态检查均 rc=0；全部反控后原件门禁 rc=0；3 例混用两代冻结记录（D04 ISO/宿主/提交）均被拒。门禁脚本逐行读：`check_shape` 两代分离（D06 与 D04 的索引/ISO/宿主/提交/包不得相同，Counter/Notes 沿代 ELF 须一致，新四款 ELF 不得为 D04 二进制）、`check_stage`（索引摘要、文件集、摘要、x86-64 头、身份、12 菜单、2 自启动、`services=[]`）、`check_distro`（14 文件摘要、lock 摘要与 nixpkgs pin、target 不混入 `m35-integrated`）、`check_rollback`（SHA256SUMS 摘要、22 非自指项、4 必需输入、D04 身份一致）。 | pass |
| V-04 · AC-03 · T-04 冻结与交接 | 冻结记录 `docs/reports/plan-108-freeze.json`（提交 `d0096ac`，blob 11,814 B，SHA-256 `053325ce…`）字段齐备：候选 `d06-r02`、发行仓及 14 文件摘要、十仓源提交、工具、ISO、包、索引、宿主、原生件、六款应用、安装代/数据路径/自启动、旧代 D04 身份与回退清单；同一份交 J01（PLAN-1418）与 J02（OS-109）记录在 §9 T-04，门禁 3 例混用拒绝佐证「故意混用两代报告必须拒绝」。 | pass |
| AC-05 前置（合并/报告/归档/清理） | 待 T-06 执行；本复审核对 `docs/reports/plan-108.md` 尚未生成、计划 `status: executed` 未归档，属预期状态。 | pending merge-owned |

## 发现

1. **F-1（中）· 交接项中用户级业务未执行，C05-A 目录链未落地**　D05-A（profile 安装/更新/卸载、热键、崩溃重登）、C04-A（文件关联、中文目录、205 项逐项比对、冲突取消、下载与缺服务、目录移交）、C06-A（增删刷新、二次聚焦、迟到回执、双用户重登、卸载失效）、C07-A（双根隔离、备份/主写故障、断服、系统生效与重启持久化）、B09-A（RQ 媒体窗、libmpv H3 闭包、Video 端到端）均未在 r02 安装机执行；C05-A 的 Launcher→Explorer→AutoTerm 中文/空格目录链因 Explorer 无"在终端打开/指定目录移交"实现（`auto-explorer@b88dcdd` 无 terminal 关联）无法实测。§9 T-02 已按「部分核/未落地/待核」如实列明，未充通过。**处置**：登记债务 `OS108-C05-EXPLORER-TERM-HANDOFF`（open）与 `OS108-HANDOFF-OS109-OPEN-ITEMS`（open，关闭条件 = OS-109 签收或范围裁定），报错交 OS-109 边界；本复审不据此否决 D06 冻结（冻结是候选身份与反控，安装业务验收在 OS-109 硬前置）。但 AC-04 要求「未解决的必验缺口保持开放」——C05-A 与上述待核项在归档报告与债务台账必须明列，不得在报告中写成已通过。
2. **F-2（低）· Launcher `src/back/api.at` 注释与实现不符**　首屏注释（第 5 行）写"每行 `id\ttitle\texec`"，实现与前端按 5 列 `id\tmode\tlauncher\tpackages_root\trelease` 解析，功能与实测正确；纯注释陈旧。因改动注释会改变包源摘要（须重建 Launcher 包、重打包、重冻），**合并前不改**；登记债务 `OS108-LAUNCHER-API-COMMENT`（open，低）随下次 Launcher 改动修正。
3. **F-3（低）· D04 `hold/SHA256SUMS` 自指行为陈旧摘要**　`plan-106/hold/SHA256SUMS` 第 23 行 `hold/SHA256SUMS` 的期望值 `5b998f58…` 与实际文件摘要 `c9a6a874…` 不符（历史文件无法自含摘要）。门禁 `check_rollback` 明确跳过自指行，冻结记录另以 `rollback.sha256sums_sha256`（`c9a6a874…`）钉住整表；22 个非自指输入全部核对通过。**处置**：不改旧代 hold（保留原样作恢复输入），在报告注记。
4. **F-4（低）· `test-config.py` 在 Windows 复跑因临时目录清理失败**　Windows Python `TemporaryDirectory` 清理报 `WinError 32`（文件占用），属测试夹具在 Windows 的已知限制；同文件在 WSL 门禁 40/40 PASS（`wsl-build.log`）为据。不影响本案结论，注记于报告。
5. **F-5（信息）· 安装探针口径**　r02 记录中「身份 32/32」含索引文件（31 载荷 + `d06.json`），与 T-02 首轮「31/31」口径不同但均准确；首跑经 sudo 包装展开 `$(…)` 致 0/32 的中间失败已写入记录，探针改普通用户后为最终证据。b08/b09 等交接项无本案新执行，沿用上一代/其他计划的同版证据时已注明。
6. **F-6（信息）· 环境决策待用户**　ISO 构建留在 WSL x86-64（尚未隔离构建环境）是用户待定事项；WSL 虚拟盘占 E: 空间与 ISO 构建盘位属既有环境注记，不影响冻结。

## 债务核对

本复审核对 DEBTS.md 末尾既有 `OS107-*`/`EXPLORER-*` 条与 OS-108 新增项：

| 条目 | 状态 | 核对 |
|---|---|---|
| OS108-C05-EXPLORER-TERM-HANDOFF | open（新增） | 与 T-01 上游差额 ①「真实文件关联与指定目录移交约定未落地」一致，不充通过 |
| OS108-HANDOFF-OS109-OPEN-ITEMS | open（新增） | 与 §9 T-02 交接现状表一一对应，关闭 = OS-109 签收或范围裁定 |
| OS108-LAUNCHER-API-COMMENT | open（新增，低） | 仅注释，功能与包身份不受影响 |
| OS108-ISO-BUILD-ENV-WSL | open（新增，观察） | 用户待定（是否在 Spark/独立 Linux 宿主构建 ISO），不阻断冻结 |

## 合并前必须处理项（T-06 前置）

1. DEBTS.md 追加上述 4 条 OS-108 债务（实施方已在合并前执行）。
2. `docs/reports/plan-108.md` 必须明列：未执行交接项（D05-A/C04-A/C05-A/C06-A/C07-A/B09-A 的用户级业务与 C05-A 目录链缺口）、B08-A 同版复用口径、F-1～F-6 注记；不得将 OS-109 待核项写成本案通过。
3. 三棵专树合并：auto-os `codex/os-108`（`d0096ac`）→ main；auto-os-distro `codex/os-108-distro`（`21aab26c`）→ main；auto-launcher `codex/os-108-launcher`（`1e379d9d`）→ main。合并后复核冻结门禁仍可控（distro 文件内容摘要与冻结记录一致；merge/cherry-pick 不改文件内容）。
4. 计划归档：`docs/plans/108-m3-release-candidate-freeze.md` 移入 `docs/plans/archive/` 并置 `status: archived`；`plan-artifacts/plan-108` 折叠摘要后删除；`wt-guard` 守卫清理五棵/组内 worktree（`D:/autostack/.wt/os-108/`）。
5. 路线排期引用更新（`auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md`、`v06-m3-m35-execution.md` 的 D06 引用指向归档与冻结提交）。

## 结论

**通过，附范围注记（pass with notes）——此结论已被文末「复审补充」修正为 conditional / blocked。** V-01～V-04 与 AC-01～AC-03 的实质验证成立：候选 r02 的两代身份（发行仓提交、锁、ISO、离线包、索引、宿主、原生件、六款应用、旧代 D04）逐项锁定且可复算；安装态 32/32 身份、12 格 verify-only、六款独立窗、启动器安装目录与启动、RQ 回位、配置后端均在 r02 机实测；冻结门禁对 7 项隔离反控与 3 项混用两代拒绝全部生效且原件仍有效；同一份冻结记录已交 J01 与 J02。初版结论认为 F-1 缺口「不属于 D06 冻结身份的必验项」——**该判断有误**，见补充。

## 复审补充（2026-12-22，T-06 归档前核对路线图退出判断）

三棵专树合并后、写报告与归档前，复核 [v06-m3-delivery-roadmap.md](../../../auto-lang/docs/design/strategy/v06-m3-delivery-roadmap.md#wave-4)（W4 退出判断）原文：

> **退出判断**　OS-108 在冻结前用普通用户完成两条跨应用流程，OS-109 在冻结介质上复验。该要求只约束发行验收。第一条从 Launcher 启动 Explorer，在所选目录打开 AutoTerm 并核对文件结果。第二条经软件管理安装、更新并卸载未预装的用户范围 Nix 软件，预装项保持只读。Notes 和设置的数据兼容在系统代际变更后另验。清单调整时先明确替代场景和审批依据。

以及同文 A08 段「OS-108 接 W3 安装机八格后在待冻候选实测整条链路。基础必要功能缺失时，先补应用能力再验 Linux。」和交接表 D05-A 行「V-04/05/07/08 …验 Nix 包、菜单与命令同入口、热键不变、真实用户 profile 安装更新卸载、预装只读、同一任务、崩溃重登、重试和旧代数据保护」。

**逐条核对 r02 候选：**

| 退出判断条目 | r02 现状 | 结论 |
|---|---|---|
| 流程 1：Launcher 启动 Explorer | 启动器安装目录列出 6 项，点选 explorer 可启动（r02 已验 Launcher→config；Explorer 独立窗亦可启动） | 前半可达 |
| 流程 1：在所选目录打开 AutoTerm 并核对文件结果 | `auto-explorer@b88dcdd` 无"在终端打开/指定目录移交"实现（T-01 已记上游差额：真实文件关联与指定目录移交未落地）；AutoTerm 包无起始目录参数；安装机无法从 Explorer 向 AutoTerm 传目录 | **未完成（缺产品能力）** |
| 流程 2：经软件管理安装、更新、卸载未预装的用户范围 Nix 软件 | 镜像内软件管理仅只读 `autonix-software`（seed `list`/`show`，`/etc/autonix/software-catalog.json` `writable_install_supported=false`）；`auto`/`auto-man-install-ui`/`auto-man` 均不在镜像（`command -v` ABSENT）；Man-007 交付的 `auto-man-install-ui` 仅 Spark ARM64 开发包，未制备 x86-64 包；D05-A 的 V-04/05/07/08 未执行 | **未完成（缺 x86-64 软件管理客户端与执行）** |
| 预装项保持只读 | 系统 `/nix/store` 只读、预装包 `0555` 已在 r02 核（T-02 身份/权限） | 可证但流程整体未走 |
| 替代场景与审批依据 | 无用户审批记录 | 不可自行豁免 |

**结论修正：** 初版复审把 F-1 的范围判断写作"不属于 D06 冻结身份的必验项"是**漏项**——这两条流程是路线图对 OS-108 发动冻结的明确退出判断，且 D05-A 行把 V-04/05/07/08 指派给 OS-108/OS-109。故 AC-02 尚未满足、AC-04「未解决必验缺口保持开放」不足以覆盖此缺口；本案 **T-06 不得归档**，冻结候选 r02 只能视作「已冻结但退出判断未满足」的候选。需要用户裁定：按路线图先补应用能力/软件管理客户端并重走冻结（新计划或本计划扩展），或给出「替代场景与审批依据」的范围调整（例如明确两条流程移交 OS-109、D06 仅冻结身份）。在裁定前不改计划状态、不写归档报告、不清理专树与材料。

**用户裁定（2026-12-22）：** 选「按路线图补齐后重走冻结」——保留 r02 冻结候选、已合并代码与材料；后续在 Spark 开新计划补齐 Explorer→AutoTerm 指定目录链与 x86-64 软件管理客户端（D05-A），重打包/重建 ISO/重装复验两条流程后重走冻结与复审；OS-108 保持 `status: executing`，T-06 暂停（合并已完成，报告/归档/排期引用/清理待重冻后执行）。

## Phase 2 独立复审（2026-12-22 · stage: review · scope: T-06～T-09 · AC-02 / AC-03 / AC-04 / AC-05）

复审对象：主检出计划 Phase 2 记录与四棵专树——auto-os-distro `70bc845ec7328b89aeee55a910b119200d80a37c`、auto-explorer `codex/os-108-explorer@dc4605ad…`、auto-term `e9f63d0e…`、auto-man `fab61ef…`（`b7e8b80` + rustfmt），以及 auto-os `4bc8ea2`（门禁 + 冻结记录 `d06-r03`）。

复审现场执行（verify, don't trust）：冻结门禁对 r03 原件全量重跑两次（冻结记录重生成为 `fab61ef` 前后各一次），均 rc=0，`payload_files 35`、`index 473ca797…`、`rollback: 22 D04 inputs match SHA256SUMS`；反控 `tools/t03_controls_r03.py` 实跑 10/10 拒绝、原件事后 rc=0；发行仓 `scripts/test-m35-release.py` 在主线 `70bc845e` 实跑 16 OK/1 skip；安装机身份收据 `auto-os/r03/probe-identity.json` 的 35 个载荷摘要与软件管理四件逐项对 r03 索引重比，全部一致，安装态 `d06.json` 与包内索引字节相等；冻结记录的包摘要与 `os108-d06-r03.tar.zst` 实测一致；auto-man 格式化提交后重建两枚 ELF，摘要与 r03 包内逐字节相同（`ec1af303…`、`9382ef83…`），故包与 ISO 不受该提交影响；流程 1/流程 2 收据与截图（`r3-f1-01..08`、`flow2.txt`、`flow2-ro.txt`）对读。

| 验证 | 观察 | verdict |
|---|---|---|
| AC-02 · 路线图 W4 流程 1 | Launcher → Explorer →「在终端打开」→ AutoTerm `--cwd /home/d06test/测试 目录`；`pwd`、`cat proof.txt`、`cp` 后 SSH 核对一致。Explorer 的 `ppid` 为 launcher、AutoTerm 的 `ppid` 为 Explorer，链路真实。 | pass |
| AC-02 · 路线图 W4 流程 2 | 普通用户经安装态入口 `autonix-install`：`hello` 安装（`job_0fb5857c…` succeeded，二进制输出 `Hello, world!`）→ 更新（`job_048c4bae…`）→ detach 后 `run` 卸载（`job_19eb866b…`）；预装 `neovim-vim` `not_managed`；宿主桥读到同一批任务；只读主体、错 schema、未知 cred 均拒绝。**注记**：由命令行 + 宿主桥完成，图形点选未实现（`OS108-INSTALL-UI-STATIC-GUI`）。 | pass（附范围注记） |
| AC-02 · V-01/V-02 安装态身份、12 格、六款、RQ | 空盘从 r03 ISO 重装；身份 36/36、12 格 rc=0、六款两模式存活、RQ 回位循环 rc=0。 | pass |
| AC-03 · V-03 反控 | 原 7 例在 r03 重放 + 软件管理 3 例（缺 CLI、宿主错架构、菜单 Exec 改写），10/10 拒绝。首跑误传系统闭包名被门禁拒绝（`unexpected installed output name`），属门禁按设计工作。 | pass |
| AC-04 · 交接 | 同一冻结记录交 J01/PLAN-1418 与 J02/OS-109；候选改 `d06-r03`。D05-A V-05、V-07 未执行，已具名。 | pass（附范围注记） |
| 健康检查 | auto-man `auto-man-install-ui` lib 存在既有 `unused imports` 警告（`Interface`、`SCHEMA_VERSION`，基面 `f990b4c` 即有，非本案引入）；`plan008_windows_winget` 3 例在基面同样失败（本机 winget 环境相关，line 28/484），非本案引入，未充通过；新增 CLI 已 rustfmt。 | pass（既有问题如实列出） |

**发现**

- **F-4（中）Explorer 提交未并入主线**：`auto-explorer` 主线同期并入 PLAN-013 双窗格改动，`dc4605a` rebase 时右键菜单段冲突，已中止、未改动任何一方。冻结候选自洽（源为 `dc4605a`），但主线尚无「在终端打开」→ 债务 `OS108-EXPLORER-HANDOFF-MERGE`（PLAN-013 复审落定后适配并入、重出包、复验流程 1）。auto-term、auto-man、auto-os-distro、auto-os 已并入主线。
- **F-5（中）软件管理图形界面静态** → `OS108-INSTALL-UI-STATIC-GUI`。
- **F-6（低）AutoTerm 标题** 经 Launcher→Explorer 拉起时显示「启动器」→ `OS108-TERM-TITLE-LAUNCHER`。
- 无未批准的延后；无 workaround 补丁；V-05/V-07 未执行项已具名归 OS-109。

**结论修正**：AC-02 两条退出流程已在候选 `d06-r03` 上由普通用户完成，T-05 的 conditional / blocked **解除**，Phase 2 复审**通过（附上述注记）**，T-06 可执行归档；`OS108-D06-EXIT-FLOWS-BLOCKED` 与 `OS108-C05-EXPLORER-TERM-HANDOFF` 关闭，新增三条债务。**未重跑 ISO 构建**（以 r03 WSL 门禁日志为据：`check-config` PASS、`test-config.py` 40/40、`build-iso` rc=0）。

### 归档前补记（2026-12-22 · 用户裁定）

用户告知 PLAN-013 已完成合并归档后，把 `dc4605a` rebase 到主线 `0b3152a`：右键菜单按窗格拆成三处，已各加一项「在终端打开」，处理逻辑不变（`9601bfe`）。随后从主线打 Aunix 包失败，逐类定位到 PLAN-013 使用了 rust-ui 发射器/A2R 运行时不支持的写法（探针应用留在 `src/front/`、`json.stringify`、动态字段数值用途、`col` 的 `onfocus`、输入框事件绑定），详见 `OS108-EXPLORER-A2R-EMITTER-GAPS`。源码内绕写（方案 A）进行到第四类时判定不再是"小改动"且已开始改产品行为，停止。

**用户裁定（2026-12-22）**：先归档 OS-108；Explorer 以 r03 的源提交 `dc4605ad…`（标签 `os-108-explorer-r03-source`）为准；发射器缺口登记债务，**在 auto-ui 立计划处理（不在 auto-lang）**。

**归档复审结论**：F-4 维持为具名未解决问题（owner auto-ui，关闭条件已写明），不再阻断归档；候选 `d06-r03` 自洽且两条退出流程已在安装机完成，AC-01～AC-04 通过，AC-05 随本次归档与守卫清理闭合。auto-explorer 分支 `codex/os-108-explorer`（`9601bfe`、`981ea23`、`886dabe`）保留不并入。
