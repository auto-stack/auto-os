---
plan_id: PLAN-096
status: archived
feature_name: os-apps-source-cleanup-and-config-backend
author: []
created_at: 2026-12-10
updated_at: 2026-12-11
plan_revision: 1
depends_on:
  - auto-ui/PLAN-172
  - auto-os/PLAN-095

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: []
touched_goals: []             # 引用 docs/specs/goals.md 的 GOAL-NNN

affects: [apps, os-config]
current_step: 4
total_steps: 4
---

# [PLAN-096] os-apps-source-cleanup-and-config-backend

## 0. 变更摘要

2026-12-10 r1。合并承接两路基线收敛出的产品侧与配置后端交集任务：① A2R 28 应用审计暴露的 5 个产品仓源码/注解缺陷（`auto-todo`、`auto-term`、`auto-notes`、`auto-reader`、`auto-solitaire`）；② [AutoUI PLAN-172](../../../../auto-ui/docs/plans/archived/172-av-backend-and-40-demos-closure.md) 明确转交的 `auto-os-config` 混合后端补齐，与 [AutoLang PLAN-1324](../../../../auto-lang/docs/plans/1324-m2-windows-app-acceptance.md) T-02 保持单一口径互链。

## 1. 目标

在独立产品仓（遵守 `AGENTS.md §2.1`，`D:/autostack/<产品仓名>`）完成上述 6 个 AutoOS 产品仓的源码修整与 `auto-os-config` 后端 `#[api]` 端点补全，再统一更新 `auto-os` 组合子模块 gitlink 与校验，为 [AutoUI PLAN-180](../../../../auto-ui/docs/plans/180-av-71-gallery-and-dual-lane-reverification.md)（71/71 AV 画廊，替代原占位号 `PLAN-173`）与 `PLAN-1324`（Windows M2 逐格验收）提供干净的 App 源码与后端基线。

## 2. 架构方案

- **开发树隔离纪律（`AGENTS.md §2.1`）**：每个 app 的编辑、构建与测试统一在独立 clone `D:/autostack/<产品仓名>` 的 `main` 分支完成并推送；禁止在 `auto-os/apps/<产品仓名>` 直接开发或使用 junction/symlink。
- **双轨一致**：修完 `src/back/api.at` 与 `src/front/*` 后，确保同时满足 `ACE/AV` 进程内后端绑定与 `ACE/A2R` 前端打包要求；`auto-os-config` 以 `auto/pac.at` + `auto/src/front/modules_store.at` + `auto/src/back/api.at` + `auto-os-config-back` 实际核对出的全量 API 分母为准。
- **组合收编**：独立仓 commit/push 后，再在干净子模块 fetch 并 detached 到交付提交，更新 `apps.manifest` / `auto-os` gitlink 并过 `scripts/check-app-submodules.ps1`。

## 3. 需求分析与背景调查

- **A2R 28 应用审计现状（[PLAN-095](095-ace-candidate-a2r-audit.md) 及后续复跑）**：
  - `013-todo`（`auto-todo`）与 `os-config`（`auto-os-config`）的 A2R 前端 DLL 已编译通过，当前均卡在各自 `src/back/api.at` 语法/导入顺序错误（`auto-todo`: `source.module-import-order`；`auto-os-config`: `expected parameter name, found spec`）。
  - `auto-term` 卡在 `back::db` `term_send` 返回类型无法推断（`source.inference`）。
  - `015-notes`（`auto-notes`）卡在 `NotesStore` handler `FpEditDraft` 参数 `v` 缺少类型注解且无 `msg` 声明。
  - `018-book-reader`（`auto-reader`）`book_store.at` 存在未使用的裸 `var real_books = []`；`037-klondike`（`auto-solitaire`）已通过 `st_stock_cards` 推断，现停在同类的 `st_col0_cards` 裸 `[]` 字段。
- **AV 交接现状（[AutoUI PLAN-172](../../../../auto-ui/docs/plans/archived/172-av-backend-and-40-demos-closure.md) & [AutoLang PLAN-1324 §5 os-config 专项](../../../../auto-lang/docs/plans/1324-m2-windows-app-acceptance.md#os-config-专项)）**：
  - `auto-os-config-back` 在 PLAN-172 时仅注册 17/54 端点，`modulesCount` 返回 `HTTP 404`，且 `auto/src/back/api.at` 含旧 VM 语法（另一会话估算约 42 处缺口；本计划 T-02 先建唯一端到端来源对账表以确认准确数字）。

## 4. 详细设计

### T-01：5 个独立产品仓源码快速清理
- `D:/autostack/auto-todo`：检查 `src/back/api.at` span `6091..6097` 附近声明后置 `use` 语句，按标准调整至文件顶部 import 区。
- `D:/autostack/auto-term`：`app/src/back/db.at` 的 `term_send` 补齐显式返回类型标注。
- `D:/autostack/auto-notes`：`src/front/notes_store.at` 为 `NotesStore` 补充 `msg` 块或为 `FpEditDraft(v <Type>)` 补齐参数类型。
- `D:/autostack/auto-reader`：`src/front/book_store.at` 定型或清理未使用的裸 `var real_books = []`。
- `D:/autostack/auto-solitaire`：`src/front/klondike_store.at` 为 `st_col0_cards` 等裸 `[]` 模型字段补齐显式元素类型或确保单义写点。

### T-02：`auto-os-config` 后端核账与迁移（对齐 `PLAN-1324 T-02`）
- 读取 `D:/autostack/auto-os-config` 内的 `auto/pac.at`、`auto/src/front/modules_store.at`、`auto/src/back/api.at` 与 `auto-os-config-back`，列出「已声明 / 前端调用 / `#[api]` 注册 / 旧 VM 语法依赖」逐项对账表，确认精确缺失数量。
- 在 `auto-os-config-back` 补齐缺失 `#[api]` 端点（含 `modulesCount`、模块分组、配置读写等），并清理 `auto/src/back/api.at` 中的 `spec` 参数命名、`any`/`json.get`/`Term.engine_*` 等旧 VM 语法，使其既能走外部 `cdylib` 也可通过受检 `.at` 绑定。

## 5. 测试设计

- 每个改动的产品仓在各自独立 clone 运行仓内既有单测 / E2E / `auto run -r av` 与 `auto-ui-tool --internal-vm-exec-ace`（`AUTO_UI_ENGINE=a2r`）。
- `auto-os-config` 使用含多模块、多分组的隔离配置核对 `modulesCount` 返回非空精确计数且前端侧栏匹配；额外验证非法配置与缺失后端时的受控错误。
- `auto-os` 侧更新 gitlink 后运行 `pwsh -File scripts/check-app-submodules.ps1` 与 `python scripts/tests/test_v_neg_and_ba01.py`。

## 6. 验收标准

- **AC-01**：5 个独立产品仓（`auto-todo`、`auto-term`、`auto-notes`、`auto-reader`、`auto-solitaire`）源码修复提交并推送，不再因上述语法/裸 `[]`/类型缺口在编译器或组件前端门报错。
- **AC-02**：`auto-os-config` 全量 API 对账完成，缺失 `#[api]` 端点补齐且 `auto/src/back/api.at` 通过受检绑定，`modulesCount` 在 AV 与 A2R 均返回真实数据，负控受控拒绝。
- **AC-03**：`auto-os` 子模块 gitlink 同步到已推送交付提交，`check-app-submodules.ps1` 退出 0，`test_v_neg_and_ba01.py` 5/5 通过。
- **AC-04**：向 [AutoUI PLAN-180](../../../../auto-ui/docs/plans/180-av-71-gallery-and-dual-lane-reverification.md) 与 [AutoLang PLAN-1324](../../../../auto-lang/docs/plans/1324-m2-windows-app-acceptance.md) 交付冻结 gitlink 与抽验收据。

## 7. 执行步骤

- [x] **T-01** 在独立产品仓完成 `auto-todo`、`auto-term`、`auto-notes`、`auto-reader`、`auto-solitaire` 源码清理与本地验证。
- [x] **T-02** 在独立仓 `D:/autostack/auto-os-config` 完成全量端点核账、`auto-os-config-back` 补齐与 `auto/src/back/api.at` 旧语法清理（对齐 `PLAN-1324 T-02`）。
- [x] **T-03** 推送 6 个产品仓交付提交；在干净子模块 fetch 并 detached 到交付提交，更新 `auto-os` gitlink 并运行 `scripts/check-app-submodules.ps1` 与 `test_v_neg_and_ba01.py`。
- [x] **T-04** 使用候选工具链对 6 个应用运行 AV 首屏与 A2R 首帧抽验，记录对比证据并交接 `auto-ui/PLAN-180` 与 `auto-lang/PLAN-1324` 后进入复审归档。

## 8. 复审记录

2026-12-10 · `stage: new | plan_id: auto-os/PLAN-096 | plan_revision: 1 | status: drafting`。与 `auto-lang/PLAN-1327`（编译器/后端原语轨）、`auto-lang/PLAN-1328`（生成体量优化）、`auto-ui/PLAN-180`（71/71 AV 对比画廊）及 `auto-lang/PLAN-1324`（M2 Windows 业务终验）协同排期，代码改面严格隔离在独立产品仓与 `auto-os` 子模块 pin。

2026-12-11 · `stage: work | owner: 验证 auto-edit 的 AV 模式兼容性 | status: executing`。按用户授权核对当前会话与工作树后接手 096。另一会话「排查 AutoOS Rust 适配问题」继续持有 1327 r3。「裁定 OS-062 Notes 阻断方向」正在独立推进 Notes 的构建与验证，先核对可消费的提交，避免并发修改同一源码。AutoOS 装配树 `C:/Users/zhaop/.codex/worktrees/os-096/auto-os`，`codex/os-096-dev`，基线 `739b2e5ac9e6ca3f83c441dc09e7f9331f143425`。设置后端树同组 `auto-os-config`，`codex/os-096-config`，承接 1324 已实测的 `19f508620f2eecccf8c8606c7c53eda194e5a43b`，沿用其原生桥并继续核对本地 `.at` 后端及剩余端点。验证材料在 `D:/autostack/plan-artifacts/plan-096`。

T-01 定向复验。AutoSolitaire `a43a351` 明确牌堆和撤销快照类型，移除战绩端点旧参数拼写，按整个记录更新模块存储。实际固定工具首窗通过（6.707 秒），随仓 ACE 套件 4/4（14.837 秒）。AutoTodo `ef6055c` 调整导入顺序，AutoTerm `48b871c` 明确两条写入返回 `void`。原样和修订版实跑的首个阻断仍分别为 `auto` 和 `auto.term` 模块绑定，保留成对收据。Notes 在隔离 `codex/os-096-notes@938760e` 补齐现有 FeaturePack 消息声明，补齐 A13 相对组件原料后，实跑 8.158 秒到达受检后端的 `Upload` 拒绝。Reader 的候选 `53d14ee` 已移除 `real_books` 并走强类型书架路径，归 Reader PLAN-012 供料。A06 已转交的 Tetris 字符串索引问题在 `a06b6b6` 改用受检字符串 API 保持记录扫描，固定候选首窗与随仓测试 4/4（18.584 秒）均过。逐项材料见 `checks/`。

T-02 受检 `.at` 暴露 54 条路由。承接的原生 DLL 已覆盖 29 条，余项包括 18 条设置读写和编辑器投影、7 条会话终端路由。`1201957`、`295b57f`、`e9b8ed8` 补齐前 18 条，`listImagesSafe.items` 改成原合同的 JSON 文本。用 1324 真实隔离安装的 AV split、实机 DLL 和非空模块组复验，10 项投影、8 项编辑器路由、10 个模块计数、主题非法值保留旧数据均通过，`settings-editor-routes/receipt.json` 记录启动总墙钟 34.299 秒及编辑器段 0.069 秒。会话终端和本地后端的验证仍开，待当前工具组合回读。

T-02 本地后端准备。专用 `os-096-compose` 入口把本会话的 1324 设置接线与 1327 r3 已提交实现放在隔离检出用于功能定位，1327 权威工作树保持由其会话实施。AutoLang `bd2ca1e9`，AutoUI `e686f7c2`，AutoWeb `60ff12fb`、AutoDown `6cdc263`。预检发现 `host.rs` 独一项合并冲突，保留 1327 的异步 HTTP worker、显式模块接收者与 1324 的会话终端管理，同时添加设置所需的 JSON 键、数据目录和 POST 文本能力。正式 1324 交付仍需使用通过上游回归的候选复验。

T-02 实窗编辑。`01c4de7` 修正原生桥的配置、系统概要与空 sidecar 回包字段类型。`1afc719` 用已缓存的模块分组完成选择，并把编辑器首次读取延后到子件挂载之后，避开原 `SelectModule` 一点就挂起的路径。同一已安装 Windows 工具和正式 DLL 下，AV merged/split 两格均从实际侧栏选模块、新增配置块、确认保存、确认未保存提示消失并正常退出；原 `count : 1` 保持且 `.bak` 含初始内容。墙钟为 24.615 / 20.586 秒，见 `settings-editor-deferred-merged-final/ui-editor-merged/receipt.json` 与 `settings-editor-deferred-verified/ui-editor-split/receipt.json`。后端原库 42/42 已在专用 `AUTOOS_CONFIG_ROOT` 夹具重跑，执行 0.070 秒。首次原库执行进入默认配置根并回写配置，后续收据只取隔离复验。

T-02 验证结束。设置应用 `1afc719` 的 A2R merged/split 实窗也通过同一编辑、保存和备份判据，59.445 / 20.342 秒；AV 两格复开后均读到原字段和新配置块，19.861 / 17.508 秒。Compose `8bb68fab` 保留 1327 的每请求 HTTP 工作隔离，将终端会话归属修正为整个受检后端。真实 Windows 本地 `.at` merged/split 启动通过，15.749 / 15.666 秒。split 现场数清 3 个模块并从实际 PTY 走完 7 个终端端点，包含回显、resize、中断、释放和失效句柄拒绝。原生 DLL 与受检回退组合同时启用的 split 现场数清 12 个模块、读回原生 JSON 文本配置，也通过 7 项终端端点，20.956 秒。47 条原生路由及 7 条受检回退合计对应 54 条合同路由。见 `settings-editor-a2r-verified`、`settings-editor-reopen-verified`、`settings-local-checked-lifetime-{merged,split}`、`settings-hybrid-checked-split/receipt.json`。最终装包、两计划的正式组合身份与固定回归仍由 T-03/T-04 核对。

T-01 当前组合对照确认 AutoTodo 和 AutoTerm 的余项分别是 `auto` 和 `auto.term` 模块绑定，Notes 是 `Upload /api/assets/v1/upload`。这些失败仍能由 Compose 诊断候选复现，见 `checks/composed`。OS-062 正在验证 Notes 的受检 Rust 后端入口，Reader PLAN-012 仍负责书架同源供料。Solitaire 和 Tetris 修复均已在独立产品仓本地提交，正式 gitlink 待组合候选齐备。

2026-12-11 T-01 后端选择复现。按 SHA 固定 PLAN-185 的 Windows 工具 eed7ce90，在 Todo ef6055c、AutoTerm 48b871c、Notes 938760e 上运行 split AV。三者分别在 2.420 / 1.526 / 2.747 秒失败，依次报告 unknown module auto、unknown module auto.term、unknown module auto。对声明 Rust API 的产品，merged 执行严格 Rust 生成，split 仍选择 AV。独立工具候选 AutoUI 8473ec0d 将已选 Rust API 的路由接入 checked split 代理。候选基于 AutoUI 29690aac、AutoWeb 2798b5c 和 AutoLang 5fa646694e，分别保留 PLAN-185 和 PLAN-1327 的实施树。Notes 938760e 已通过完整源码的严格 Rust 生成，148.213 秒。本轮明确停在 Cargo 前，尚缺该精确提交的上传及实际窗口回读。PLAN-185 自己的 Windows Notes 2cb1986 原套件 3/3 和专项上传证据独立保留。

Todo 严格生成首错落在合成记录 LinkResult 的 link 字段。只在临时副本替换该字段，原工具即生成整个 Rust 后端。发布必须保留已有 HTTP link 字段和消费者断言。AutoLang 5f0047ddf8 在普通 Auto 和包语法的记录声明、构造、成员读取准入此字段名。以原 grammar runner 验证基线拒绝、候选接受、AGE 对照维持通过，单轮 0.067–0.109 秒。正式产品编译与旧数据重开待验证。Reader 53d14eec 的同一 Rust 入口诊断为 library_import_shared 的 sh_import 未定义，继续按 PLAN-012 的源码交付复验。

AutoTerm 严格生成虽能发出 Rust 源码，生成文件的 auto.term 符号和现有 app/term.rs 对退役 VM 接口的引用仍挡住桌面走 Rust。候选 AutoUI 40b78cea 将显式导入绑定到 TerminalHostProvider，后端会话持有并释放自己创建的句柄。桌面 AV 后端需复用宿主队列以保留定向键入、resize 与视口。具名 profile 的回读仍须复验，现有 UI provider 的配置方法返回空值。

组合门预检使用原 AutoOS gitlink。check-app-submodules.ps1 核对 28 个 active repo 条目、0 个缺 pac.at，7.380 秒。已盖章的 1327 phase4 三件 Windows 候选用于原基线 test_v_neg_and_ba01.py，5/5，5.199 秒。HTTPS 能从正式远端读取，AutoTerm push dry-run 通过。交付候选的精确 pin 更新后，两门仍需重验。材料见 D:/autostack/plan-artifacts/plan-096 下的 rust-product-probe 和 delivery-preflight。

AutoTerm a6a554b 与 AutoUI c7827807 建成实测工具 4386220b。产品原套件 3/3，7.496 秒，含 merged 冷启、split 中文与 ASCII 实际 PTY 回显、84×26 resize、双 Pane 隔离和关闭、拒绝旧 VM。独立宿主分层复现场景在 0.139 秒完成两 PTY、拒绝跨会话句柄和两种清理；探针单独准备 2.084 秒。A2R merged/split 两种产品窗口均成功启动并关闭，6.297 / 3.875 秒。套件以隔离空 profile 目录运行，具名 profile 与安装成品仍待核验。第一版 Windows 原套件曾在 split resize 返回 0，修复为在未注册全局提供者的直接桌面入口创建 UI 终端提供者。同一工具起动探针、分层测试与产品套件分别留证。

在 AutoLang 已合主线的 Bearer 修复上直接构建当前工具，Todo 的 link 字段已越过，随后的 db.at 生成报 type str，Notes 则报 http.post_bearer 的同步与异步签名不符。两项均属于 PLAN-1329 的合法后端签名与生成器收口。独立组 os-096-rust 配对 AutoLang cc650c7a22，把已存在的 1329 同源供料 482013b152、1332 的生产代码、link 修复纳入同一诊断工具。任何未合入的上游快照只用于实测，正式装包仍须核验已审核并落地的生产者版本。

交叉供料复验。AutoLang cc650c7a22、AutoUI c7827807、AutoWeb 2798b5c、AutoDown 6cdc263 构成 Windows 工具 47dccb40，工具 debug 准备 150.813 秒。Todo ef6055c 保留原 HTTP link 字段，成功从实源生成 Rust、编译并打开 merged AV 应用，关闭退出 0，312.342 秒。Notes 938760e 依赖 Todo ef6055c，用同工具在 split AV 启动，真实 POST /api/assets/v1/upload 提交 Unicode 文件名附件，能列举、按原始 SHA 和字节读取、返回正确 Range 206，未知便笺拒收且无额外 SQLite 行。11 帧、退出 0，生成及启动 318.710 秒，请求 0.416 秒，总计 324.986 秒。随仓原行为套件另跑。Reader PLAN-012 当前实现 aefb589 在此候选仍因严格生成的裸 sh_import 不可用，临时限定导入名对照后推进到 API 内部辅助函数 fp_err，未改 Reader 分支。材料见 rust-product-probe。

Notes 同源随仓原套件 3/3，536.950 秒，覆盖编辑、保存、双实例检索、坏写保旧、旧数据重开和 VM 拒绝。A2R split 实窗以现有 PNG 夹具与 Unicode 文本附件通过各自哈希、下载或 Range 读回、未知便笺拒绝及 SQLite 行对账，5 帧正常关闭。A2R 首轮请求完成后等窗口的 90 秒上限触发，保留该轮对照。原项目路径、独立数据副本复跑，后端启动 126.432 秒，请求 0.523 秒，总长 257.379 秒。见 auto-notes-upload-a2r/retry/receipt.json。

Todo 原套件 2/4，478.987 秒，旧 SQLite 升级和拒绝 VM 已通过。两个交互用例的原脚本依赖固定 widget 索引与相邻帧时序，实际分别停在空的新增窗和未派发的确认删除。Todo 6333ada 保留原断言与时限，改为等待具名创建、输入、选择和确认控件，正在以同身份复验。Reader 的临时 AV 对照另外定位到 back::epub 的 for-in 语法诊断，保留 PLAN-012 工作树的归属。

Todo split AV 的独立实窗对照用具名控件新增实际工作项，随后从同一受检代理读取，创建关联并从公开 link 字段读回，拒绝自关联，更新为 done，关闭后从 SQLite 读回 done。15 帧、92.598 秒，见 todo-named-workbench-ace/receipt.json。Reader 的可复用生产者修复已定位为 AutoWeb 2db8094 与 AutoLang 02eac89bb3。其独立团队已用该组合通过完整 Reader 后端生成与实际 EPUB/文档表面，详见 Reader PLAN-012。与当前 PLAN-185 的 AutoWeb 候选合并会在 api_gen.rs 发生冲突，须在正式共享生产者组合中保留两边的严格装配与合并收据隔离。临时限定调用和提取辅助函数的对照进一步进入 epub.at 类型准入，没有改动 Reader 实施源码。

Todo 6333ada 的原套件通过 4/4，834.329 秒，保留原业务断言与样本。A2R split 的两个探索回放均能加载窗、打开创建区、写入可读的标题模型；CreateNew 出现在 dispatch log，未出现该消息终态，SQLite 无写入。25 秒和 75 秒两次窗口对照均保留，延长窗口没有改变该症状。继续核验 AutoUI 1362a8c7 和 fb5f6571 复用的 1324 受检 Store 归属修复，正式的 A2R 业务待通过。

Reader 生成器组合留在隔离组 codex/os-096-rust-scoped-lang（b52c2b1a76）和 codex/os-096-rust-scoped-web（d329117）。冲突解析覆盖限定导入、HTTP 整体作用域、严格类型证明、合并动态库和独立 HTTP 收据互斥。两份解析后的 Rust 文件通过 rustfmt 语法解析，正在执行 Windows 编译和实产品复验。原 PLAN-012、PLAN-1327 和 PLAN-185 的实施树未切换。

Todo 的 A2R split 已通过业务复验。复用 1324 的 Store 归属修复（AutoUI fb5f6571、AutoLang faf1164f06）后，工具 50fecfd4 实际新增、创建和读取公开 link 关联、拒绝自关联、勾选并在关闭后读回 SQLite done。13 帧，119.358 秒。先前两次空 SQLite 作为失败对照保留。见 `rust-product-probe/todo-named-workbench-a2r-checked-owner/receipt.json`。

Reader 的受检 Rust 后端补齐合并和独立 crate 的作用域注册（AutoWeb 9dee0d7）。工具 205ec330 用 PLAN-012 的 EPUB 源码及解析修复生成并编译真实产品，开启 merged AV 书架窗口。交付候选 `1a43f34` 只含 EPUB，保留 PLAN-012 的 PDF 提交在原实施树，启动并正常关闭 106.963 秒。现有 Reader 业务套件 1/2（91.030 秒），首个断言仍缺合并 Rust 路由日志 `GET /api/books`，该条尚未通过，保留待验。Solitaire 当前同组合工具 merged AV 首屏通过，A2R 拒绝 `st_waste_card` 的匿名对象。Tetris 补充对照同开始后端 Rust 编译丢失旧拼写的 `get` 与 `File` 绑定，原字符串索引修复继续有效。

使用书架原样本单独读回真实窗口，`initialized`、`preferences_loaded`、`cache_ready` 均为 true，单本实际样书的总数、可见数、标题、缓存和 list 偏好均通过。AutoUI `40edb40c` 仅在采集验收证据时记录已匹配后端路由和状态，Reader 原套件无需改动即 2/2（86.413 秒）。同一工具 `50f9bf1c` 编译并打开 Reader `1a43f34` 的 merged A2R 窗口（121.737 秒）。AutoUI `ab4d193f` 另整合 1324 `eca6226a` 的正式桌面外置后端装载，保留原 Rust 选择和生命周期，供 Windows 安装候选复验。

Solitaire `55ee475` 将废牌、基础牌槽及各展示列保持为同字段的显式模型记录，盖章诊断工具 `f964f1fa` 的 A2R 和 AV merged 首窗分别 3.538 和 3.373 秒，原 AV 操作套件 4/4（9.640 秒）。Tetris 配套提交 `7d6f837` 采用受检环境变量与文件模块，保留旧整数记录和版本化 JSON 逻辑。在其提交前相同源码上，工具 `205ec330` 的 AV 和 A2R merged 首窗 11.303 / 15.889 秒。Tetris 为 A06 配套补验，五个 T-01 产品的正式安装身份仍单列核验。

T-01 本地源码工作核销。选定 `auto-todo@6333ada`、`auto-term@a6a554b`、`auto-notes@938760e`、`auto-reader@1a43f34`、`auto-solitaire@55ee475`。设置沿用 `1afc719`，A06 补充源码为 `7d6f837`。仓内实际业务、双引擎启动和此前失败对照均保留。发布 gitlink 与同一安装候选的受检复验分别继续由 T-03 与 T-04 核销。

使用正式 Man 安装入口构建 Windows 候选。组内 `auto-lang@faf1164f06`、`auto-ui@ab4d193f`、`auto-web@9dee0d7`、`auto-down@6cdc263` 固定，候选 `auto-man@e294968`、`auto-os@faacde0` 的锁差异只接入 AutoWeb 本地依赖。工具和 CLI 同锁构建 53.589 / 202.319 秒。D 盘空间下降后转 C 盘重建桌面 199.550 秒，复用两个已校验二进制。盖章 6.750 秒，V-NEG/B-A01 5/5（7.051 秒），安装 21.214 秒，全量逐文件校验 5,704 个条目（3.038 秒）。产物 `C:/Users/zhaop/.codex/worktrees/os-096-rust/windows-096-install/install`，安装 manifest SHA-256 `49f5ce9b8b4059507fefea6c54c15ede0896f9279185692ce22789e80b4c5355`。完整源码、锁和产物证明见 `D:/autostack/plan-artifacts/plan-096/windows-candidate-096-locked`。此轮为本计划固定装配候选，上游交付身份与新的组合 gitlink 尚需核对。

安装桌面首轮单 App 到达停靠、单实例激活和关闭回收，因既有 B-HOST-I 探针要求两个不同进程，完整判据返回失败。保留原记录，改用原样计算器作固定控制后，终端与设置通过真正安装入口的 AV 复验（5.575 / 14.535 秒），设置关闭后成功以新进程重开。其余产品和 A2R 同批复验继续执行。

T-03 完成。Todo、Term、Solitaire 和配套 Tetris 的固定提交推送各产品 main 并逐条读回。Notes、Reader、os-config 的固定提交分别从已发布的 `codex/os-096-notes`、`codex/os-096-reader-epub`、`codex/os-096-config` 供料，保留对应产品的并行计划源树。AutoOS 组合 `61f24aa3476745c502f498bfd8a43c9448aded0c` 已推送并读回 `codex/os-096-package`。在隔离 AutoOS 检出从实际远端取得所有 pin，子模块健康原闸门通过，28/28 个 active repo 具备 pac.at，V-NEG/B-A01 对新 gitlink 重放 5/5（3.807 秒）。证据见 `windows-candidate-096-locked/{composition-pins.txt,composition-health-restored.log,composition-remote.txt,composition-v-neg-ba01.log}`。仅本次命令把 AutoGet 的 SSH 地址映射到同一官方 HTTPS 仓。先前中断初始化造成的缺文件，只在本计划新建的隔离子模块中按其固定 HEAD 恢复。

受检 Rust 装包复验曾在注册 Todo 时报告 `Web producer source missing`。对照验收程序错误把 `AUTO_WEB_ROOT` 指向 `sdk/auto-web`。安装闭包中的源文件在规范 `sdk/crates/auto-web`，发布工具从实际 exe 旁自动发现。修订复验去掉源码检出路径和错误的环境覆盖，用固定安装目录的公开桌面入口继续跑七个产品及控制组。

用默认入口读取正式 `ace-candidate` 安装时复现两个独立闭包缺口。AutoLang `fb0a4c5ec5` 在受检服务路径准入此合法 profile，保留来源、文件哈希、依赖归属及未登记文件拒绝。既有定向测试实际 1/1（0.030 秒）。AutoMan `500507b` 把桌面候选的已检印章原封随包，带印章和历史包仍经各自原有验证，事务套件 12/12（0.330 秒）。第二版安装校验 5,705 项，manifest SHA-256 `3eb59d95ba7107dc643e806c97ac15f39ffaaa1b50075936fc451cbcabbca150`，默认入口已从安装目录加载工具和印章。下一首错是生成工作区仍走开发兄弟布局。`d746dc1147` 为默认 Web owner 优先用同一已检 `sdk/crates/auto-web`，保留显式开发路径和同组约束。

PLAN-1327 正式交付核实。AutoLang `8a567333ed`（归档 `c3fb6429f8`）与 AutoUI `c00f6a61` 已落默认分支。将两处已落地提交合入本轮 Windows 组合，保留 per-request HTTP/资源与 session 终端生命周期，以及已在设置中验证的七项终端与 JSON 配置路径，候选分别 `a2de1be757` 与 `2b70057b`。AutoOS 宿主 `f021cb1` 包含正式组合 gitlink `61f24aa`，Notes 的子模块 `c39ac7f` 已从真实远端取出并纳入固定源回放。四仓锁预检全部成功，正式安装及产品回放仍执行中。上一轮组装编译暴露合并时删除 `tag` 词类字段的错误，已恢复映射后重建，保留 `windows-candidate-096-1327/tool.log` 原诊断。

采用 `cd46a78e9c` 保留 1327 的普通 `tag` / `copy` 标识词口径及 096 的 `link` 字段，三种语法配置分别解析普通声明、link 记录和 tag/copy 原有拼写，实测 9/9。该语法与 1327 正式主线组合，初装候选 `1327-d` 对 7 个产品执行 Windows 安装桌面注册、激活和关闭，AV 与 A2R 14/14。Todo 208.548 / 125.160 秒，Notes 122.004 / 166.170 秒，Reader 111.130 / 127.960 秒。实窗原收据见 `C:/Users/zhaop/.codex/worktrees/os-096-rust/windows-096-install-1327-d/desktop-probes-installed-sdk`。

AutoUI `02d29b48` 修复 `Term.engine_*` 在受检设置回退中生成带点的函数声明。AutoMan `182883d` 纳入 `auto-term@a6a554b` 正式构建的 `autoterm_core.dll` 与 `autoterm-ctrlc.exe`，允许安装器指定 Windows 终端产物并核实哈希，同类事务测试 12/12（0.344 秒）。候选 `1327-f` 安装后逐文件校验 5,728 项，manifest SHA-256 `d560ec7d1a8a56598b089f9d1d5dd4164cf27f279fe61347c7b8413627dfda35`。正式安装的 `ui-desktop.exe` 与 `auto-ui-tool.exe` 使用同目录印章、SDK 和终端产物。设置 split AV / A2R 均从真实窗口加载分组、返回准确 12 个模块并经 7 项受检终端端点走完回显、调尺寸、释放和失效拒绝，14.734 / 15.749 秒，不设置开发 DLL 路径。AutoTerm 对照用同源 DLL 验原套件 3/3（含中文、resize 和双 PTY 隔离），见 1324 `t04-installed-terminal-exact/A04/receipt.json`。最终同包的 Notes 上传及 Todo 编辑专项正在复验。

### PLAN-1327 固定候选交接

2026-12-11 用户指定本计划承接剩余源码诊断。以下是 PLAN-1327 全量 9/28 的实际首个诊断。先在独立产品仓核对是否已修，再复现导入与语法边界；编译器或标准库侧的诊断由对应 owner 协同处理。

| 应用 | 证据位置 | 首个诊断 |
|---|---|---|
| jade-garden | `6cdc26304a4c` | source.hof-elem-domain  /  back::api:176:19: the stdlib HOF family runs over List<int>; `Str` elements stay with the stdlib generics owner |
| auto-term | `241073d2ff1e` | source.module-missing  /  module `back::db`: unknown module `auto.term` |
| 037-klondike | `6d545f420f90` | source.age.component-unsupported: the component slice supports `int`/`i32`/`bool`/`str`/`f32`/`f64` and `[]T`/`[N]T`/`List` model fields; field `st_col0_cards` is `[]` |
| 036-tetris | `e1629d545731` | source.index-base  /  back::db:23:21: indexing requires a List receiver, found `str` |
| 013-todo | `239b3a6addb9` | source.module-missing  /  module `back::git_plans`: unknown module `auto` |
| 014-weather | `d8952aa7d51c` | source.syntax  /  expected `fn`, found `#` |
| 015-notes | `99840140def5` | source.age.component-unsupported: store `NotesStore` handler `FpEditDraft` parameter `v` has no type annotation and the store declares no `msg` block to take the payload from |
| 016-calendar | `27318d5e8206` | source.module-missing  /  module `back::db`: unknown module `auto` |
| 017-chat | `3b433f53ff95` | source.syntax  /  module `back::repository`: expected expression, found `}` |
| 018-book-reader | `e47132904cbf` | source.age.component-unsupported: the component slice supports `int`/`i32`/`bool`/`str`/`f32`/`f64` and `[]T`/`[N]T`/`List` model fields; field `st_real_books` is `[]` |
| 023-realworld | `bb0b5915f86a` | source.syntax  /  module `back::drafts`: unbracketed expression cannot continue across a newline |
| 026-database | `4074075c2d21` | source.module-missing  /  module `back::db`: unknown module `auto` |
| 024-charts | `e68bd2055ee0` | source.unsupported  /  module `back::chart_project`: `const` is not part of this source profile |
| auto-get | `ec841ef89c47` | source.syntax  /  expected `;`, newline or `}`, found `,` |
| os-config | `2e1b8cda10a6` | source.syntax  /  expected parameter name, found `spec` |

Minesweeper 是同候选首帧重放项。全量原窗口零帧，单独冷跑同窗口发布 19 帧。源码修改后按 240 秒启动上限、2 秒首帧窗口进行全量复验，单次全量与补跑各自记账。Launcher、Jade Edit、File Manager 的冷编译由 AutoLang PLAN-1328 跟进。

2026-12-11 · PLAN-1327 同步 PLAN-175 后的固定候选以相同 28 个 app pin 复跑。上表 15 项全部得到同一首个源码诊断。本轮 Minesweeper 在原 2 秒首帧窗口发布 14 帧，保留上轮全量零帧作为波动对照。全量首帧 10/28，输入回读 `verified`。证据见 `D:/autostack/plan-artifacts/plan-1327/audit-28-review.md` 和 `audit-28-review/report.json`。

## 9. 待澄清事项

- `auto-os-config` 在 `auto/src/back/api.at` 与 `auto-os-config-back` 之间的精确缺失端点数（`17/54` vs 约 42 旧 VM 端点）将在 T-02 首步通过实仓核账确定。

## Windows 候选与交接核销

2026-12-11 · 安装候选 `1327-f` 的未修改安装清单校验 5,728 文件。应用组合 `61f24aa` 和产品 pin 已远端读回。Notes `938760e`、Reader `1a43f34`、Config `1afc719` 通过发布引用供料。产品默认分支同步需保留平行计划和本地进行中的编辑。该候选输入、锁和私有发布工件身份纳入复审。候选由冻结生产者组合构建，生产者后续改动仍随各自归属计划交付。

相同 f 安装的 AV/A2R 业务收据均完成。Notes 上传下载分别 158.825、150.331 秒。Todo 实窗新增、API 写入和 SQLite 读回分别 114.220、120.995 秒。设置 AV/A2R split 分别 14.734、15.749 秒，实窗 12 个模块与 7 个 PTY API。原非法主题负控保留旧设置，所声明原生后端缺 DLL 的负控保留 `backend_load_failed`，现候选继续走相同装载分支。

向 [AutoUI PLAN-180](../../../../auto-ui/docs/plans/180-av-71-gallery-and-dual-lane-reverification.md) 和 [AutoLang PLAN-1324](../../../../auto-lang/docs/plans/1324-m2-windows-app-acceptance.md) 写入相同交接。见 [安装、固定输入和抽验收据](D:/autostack/plan-artifacts/plan-096/096-windows-release-handoff.md)。

2026-12-11 · 正式独立复审通过。review_scope 为 final，绑定 c4a11ae63177b10701809df5cd328504bfd504b4 和候选 1327-f。复审覆盖 AC-01 至 AC-04，当前合同增量为设置 README。见 [独立复审](../../reviews/plan-096-review.md)。

2026-12-11 · AutoOS main 快进至 64082cb61f333c66a3f689ca92405689ea2bfb9a，七个产品 pin 已逐项检出，组合健康检查 28/28。设置合同已在远端 main 读回 3ba9762e8543d2dec0aa0d8686abecdd1969b626。见 [交付报告](../../reports/plan-096-delivery.md)。

2026-12-11 · 已清理 AutoOS、Notes、Config 的交付 worktree 与本地开发分支，以及 AutoDown、AutoMusk、Jade Edit 的只读检出。Windows 安装和双轨证据具名保留为 OS096-WINDOWS-1324-180。Reader 的本地工作树和远端 EPUB 固定引用留给产品主线核对。Notes 本地 main 已快进至冻结提交，远端冻结引用继续供组合取用。
