---
plan_id: PLAN-087
status: archived
completion_kind: delivered
feature_name: AutoOS 系统级快查服务与 Lookup Brick
author: [Codex]
created_at: 2026-12-01
updated_at: 2026-12-24
plan_revision: 2
depends_on: ["auto-lookup/PLAN-001"]
current_step: 8
total_steps: 8
supersedes_spec_components: []
new_spec_components: [docs/specs/communication/quick-lookup-featurepack.md]
touched_goals: []
affects: [docs/specs/communication/quick-lookup-featurepack.md]
---

# PLAN-087 AutoOS 系统级快查服务与 Lookup Brick

## 0. 变更摘要

为系统知识库增加跨应用的轻量查询出口。AutoLookup 提供独立应用、Lookup Brick、版本化查询服务和离线数据。AutoOS 负责装配、托管和授权，用同一发布件跑通 Windows AutoInput 和 Reader 的真实入口。 [AutoLookup PLAN-001](../../../../auto-lookup/docs/plans/archived/001-offline-english-chinese-and-classical-lookup.md)

## 1. 目标

用户在 Windows 文本宿主或 Reader 中选中英文词、生僻字或已收录古文，按快捷键即可看到同源的释义和出处。快查面板也可手动输入和复制结果。知识库应用可作为调用方打开同一面板，也可在后续以受授权的数据源提供条目。服务的调用契约独立于面板，应用可在自身流程中消费结构化结果。

本计划交付 Windows x64 单用户环境的系统装配、调用授权和双宿主体验。离线英汉、汉字古文及共用查询契约由 AutoLookup 首版交付。私有索引、在线来源与扩展资源按 AutoLookup 产品路线推进。 [AutoLookup 产品路线](../../../../auto-lookup/docs/roadmap.md)

## 2. 架构方案

```text
AutoInput TSF / Reader / 知识库 / 其他应用
    ├─ 查询 API ──────────────────────────┐
    └─ 打开快查 → 共用 Lookup Brick ───────┤
                                          ↓
                  AutoOS 发现、启动、调用授权
                                          ↓
                       快查服务 → 显式选择的查询来源
                                          ↓
         随包英汉词典｜授权知识库｜网页搜索｜AutoAI
```

| 归属 | 职责 |
|---|---|
| AutoOS 装配层 | 声明与发现能力、消费版本固定的安装产物、按需启动、按调用方授权。 |
| AutoLookup 服务 | 独立仓拥有服务和数据发布。服务校验请求和来源范围，路由到一个查询来源，返回结构化结果与出处。 |
| Lookup Brick | 提供可复用的快查面板并随主 App 发行。面板管理输入、来源选择、结果、空态和错误，服务契约也支持无 UI 调用。首版验证两个宿主打开同一面板。 |
| 调用应用 | 持有本应用选区和焦点。用户主动调用时复制当前选中文本，原应用控制触发键、可用上下文及返回焦点。AutoInput 的预编辑、候选和学习继续由输入链负责。 |
| 数据来源 | 词典资源由快查服务管理。知识库保有文档、索引和权限，网页搜索服务保有搜索配置，AutoAI 保有模型路由、凭据与用量。 |

## 3. 技术栈

沿用构建时固定版本的 AutoUI 组件与版本化服务契约。桌面托管优先复用已存在的健康探测、单实例门和按应用凭据。独立 TSF 与 Reader 到同一面板的传输和打包接线，由 T-01 在真实入口验证后冻结。 [AutoLookup 产品设计](../../../../auto-lookup/docs/design/auto-lookup.md)

## 4. 需求分析与背景调查

系统级托管计划归 AutoOS。用户已确认独立 App 名称为 AutoLookup，首版服务、UI 与离线英汉和汉字古文数据归 AutoLookup PLAN-001。AutoInput、Reader 实施时在各自独立 clone 登记并互链消费计划，交付后按 app 子模块工作流程更新适用的组合 pin。当前范围为设计与计划登记。

| 已核对基线 | 对本案的约束 |
|---|---|
| AutoOS `a8ff1ea`，AutoUI `158ed12e` | Notes 验证了构建时组件及受管托管。AutoGet 与 Explorer 验证了共享服务和按注册 App ID 区分凭据。现有托管通常在应用 launch 时 ensure。首次查询启动以及桌面之外的发现仍需证据。同版本对端身份是现有债项。 [Notes 契约](../../specs/communication/featurepack-v0.md) · [下载托管](../../specs/communication/downloads-featurepack-hosting.md) · [AutoUI 托管契约](../../../../auto-ui/docs/specs/runtime/featurepack-daemon-hosting.md) · [债务台账](../DEBTS.md) |
| AutoInput `623357f` | TSF 有编辑会话、选区和敏感输入上下文的读取面，实际快查键路径待验证。PLAN-014 的 SCOWL/Hunspell 资源服务于英文前缀补全，需另备中文释义数据。 [TSF 实现](../../../../auto-input/windows/ime/textservice.cpp) · [宿主设计](../../../../auto-input/docs/design/auto-input-native-integration.md) · [AutoInput PLAN-014](../../../../auto-input/docs/plans/archived/014-windows-english-candidates-and-phrase-initials.md) |
| Reader `d89d047` | 阅读引擎已有 DOM 选区桥，既有 `pac.at` 绑定 Notes daemon。快查接线需在保留 Notes 与标注的前提下证实独立启动路径，并覆盖 Vue 与 VM。 [选区桥](../../../../auto-reader/src/assets/engine-assets/engine-adapter.js) · [Reader 清单](../../../../auto-reader/pac.at) |
| AutoAI `2f60fb8` | `aaid` 已提供并发仲裁、模型路由和用量管理。独立 Windows 安装的联通性、调用授权和取消语义由 AI 接入阶段核验。 [AutoAI README](../../../../auto-ai/README.md) |

词典、汉字及古文底本的可发行性由 AutoLookup PLAN-001 验证。系统装配消费其产物及资源清单，联合验收核对实际安装的数据身份和署名。 [AutoLookup 数据设计](../../../../auto-lookup/docs/design/auto-lookup.md#数据构建与发布)

## 5. 详细设计

### 服务契约

拟用能力 ID `quick-lookup`、接口 `quick-lookup.fpack/1`。`capabilities` 返回调用方可见的来源、接受的输入和可用性，`lookup` 接受版本、请求 ID、来源 ID 与查询文本。首版暴露离线英汉和汉字古文来源。提交单一来源查询，未命中以空结果返回，授权不足、版本不兼容、非法输入、资源缺失及超时各有独立状态。面板调用是可选入口，查询 API 可在无面板情况下使用。凭据由受管代理或已安装客户端持有。

英汉、汉字和古文结果均携带出处及版本，领域结果字段和匹配规则由 AutoLookup 的提供者契约定义。托管和宿主接线保留查询原文、来源选择与结构化结果。 [AutoLookup 服务与组件契约](../../../../auto-lookup/docs/design/auto-lookup.md#服务与组件契约)

首版暂定单次查询 512 UTF-8 字节、结果最多 10 条。全空白返回空输入提示，超限显式提示并允许编辑。宿主只传当前选区文本，位置如有需要用于本地定位，服务无需书名、文件路径、章节或周边正文。每次开窗或修改输入生成新的关联 ID。关闭时撤销显示权并清理当前会话，晚到结果仅能更新仍存活的同一请求。默认无历史，日志只记状态、耗时与来源 ID。

### 面板和托管

普通快捷键动作仅把有权读取的选区交到快查宿主。TSF 在按键执行路径使用有界只读编辑会话取值，将启动与查询交给宿主进程，保持输入线程快速返回。密码或其他受限字段无查询。Reader 从书页选区显式触发，单字查询能独立于标注最小长度校验。打开时显示实际查询词，加载、命中、未命中和服务不可用各有状态，Esc 关闭并把焦点交还调用方。

发布将服务、UI 资产、数据版本与校验摘要绑定。独立 AutoInput 在桌面进程缺席时仍能发现经用户安装的快查能力。Reader 与 AutoInput 共用相同安装实例，不各自写入词典或启动长期并行副本。仅在第一次使用时启动，关闭窗口后两宿主均可再次发起同一服务查询。T-01 要用实际包装路径确认对端身份后才交付选区，且覆盖版本不匹配、假就绪、凭据缺失以及二者并发冷启。

### 后续来源

| 来源 | 接入的交付条件 |
|---|---|
| 知识库 | 先选一个真实文档库作为来源。在数据所有者处按用户、调用方和库范围授权，结果携可回访引用。须验证未授权文档的内容、标题、摘要与计数均不可见。知识库作为调用方时可直接使用共用面板。 |
| 网页 | 用户明确执行搜索时发送面板当前显示的查询文本，结果带原始链接。默认本地查询和未命中保持离线。 |
| AI | 用户按「问 AI」并看到实际发送的词及选用的上下文后，经 AutoAI 发起单次解释。默认仅用可见查询词，句子上下文由用户明确选入。API 与面板使用相同授权边界。凭据、路由及用量由 AutoAI 处理。 |
| 扩展词典 | 有资源版本管理需求时接入 AutoGet 获取字典分发包。校验、版本切换及启用由快查服务负责。 [下载托管](../../specs/communication/downloads-featurepack-hosting.md) |

### 规范增量

| delta_id | 操作 | 目标 | 规则增量 | 理由 | 验收 |
|---|---|---|---|---|---|
| SD-01 | add | `docs/specs/communication/quick-lookup-featurepack.md` | 新增快查 API、结果来源、调用授权、面板生命周期、双宿主托管与离线发布契约。 | 供知识库和未来应用按同一接口接入。 | AC-01 至 AC-06 |

## 6. 测试设计

以下是待执行用例。T-01 冻结可复现的启动、发行和真机命令。T-02 至 T-05 形成后续用例的生产入口，T-06 完成联合验收。

| 用例 | 实际入口与区分性断言 | 验收 |
|---|---|---|
| V-01 跨宿主同源 | 断网且 AutoOS 桌面未运行。记事本启用已安装的 TSF，Reader 在真实书页分别选中同一个多义英文词，再选一个有离线释义的生僻字或古文词。两个真实快捷键打开同一快查包，逐类核对词头、释义、出处和数据版本。额外从一个无 UI 测试客户端调用同一 API 核对结构化结果。 | AC-01、AC-02 |
| V-02 欠授权和错误实例 | 通过真实代理及底层调用分别送入有效、缺凭据、错版本及伪造调用方请求。另让错误实例占用预期端点。只有有效请求进入词典查询，选区在确认对端身份前保持在调用方。 | AC-03 |
| V-03 选区和生命周期 | 测密码字段、空选区、TSF 重复键、快速切焦、Reader 从真实选区查询单字母词、关窗迟到结果。以正文、预编辑、选区、焦点、请求计数和最后显示结果验收。 | AC-04 |
| V-04 词典和离线 | 验证实际安装包的词典文件及署名，测试精确词、大小写、词形、未命中、全空白、超长和数据缺失，观察进程外连数为零，包产物的数据摘要与面板出处一致。 | AC-02、AC-05 |
| V-05 冷启和重入 | 空闲无快查进程时两宿主并发触发，观察一份服务和相同数据身份。杀掉该服务后再次显式触发并成功。记录冷启及同机 30 次热查的快捷键至释义绘出耗时。重复 Reader 的 Vue、VM 入口和既有 Notes 选区回归。 | AC-01、AC-04、AC-06 |

## 7. 验收标准

| ID | owner_stage | 标准 |
|---|---|---|
| AC-01 | work | V-01 双入口显示完整结果，V-05 Reader 的 Vue、VM 入口都通过，Notes 选区功能可用。 |
| AC-02 | work | 有授权的无 UI 调用与面板读取同一份版本化词典，合法未命中与服务错误可区分。V-01、V-04 通过。 |
| AC-03 | work | 按调用方校验操作权限和版本。实际发行路径在对端校验前零文本递送，错误或未知调用方零数据结果。V-02 通过。 |
| AC-04 | work | 显式调用快捷键与面板关闭不改变正文、输入候选或学习，密码字段不提交，旧结果不会覆盖当前查询。V-03、V-05 通过。 |
| AC-05 | work | 从发布件离线启动，已核对的再分发资源、版本、校验值及应附署名同包可查。V-04 通过。 |
| AC-06 | work | V-05 确认并发冷启单实例及再次触发可恢复。记录硬件及 p50/p95，首验建议热查 p95 ≤250 ms，冷启 ≤2 s。性能目标由 T-01 依据发布件实测冻结，之后按冻结值验收。 |
| AC-07 | review | 独立依据已交付版本复验 AC-01 至 AC-06，并核对 SD-01 与实测一致。 |
| AC-08 | merge | 交付后更新正式 Spec、实际发布引用和归档，核对组合检出及 app 子模块健康。 |

## 8. 执行步骤

工作开始时在可用的任务工具登记任务 ID。AutoOS 实施检出预期为 `D:/autostack/.wt/os-087/auto-os`，分支 `codex/plan-087-dev`。AutoInput 与 Reader 消费端在 `D:/autostack/auto-input` 和 `D:/autostack/auto-reader` 独立 clone 顺序交付。

- [x] T-01 验证真实入口与独立托管
  - owner_stage: work。消费 AutoLookup PLAN-001 交付的稳定发布件。用 Windows TSF 与 Reader 选区桥接通最小真实查词样本，记录启动及对端核验、焦点、键冲突、Reader 双轨与现有 Notes 合用情况。冻结装配与复验命令、接口样例和端到端时间预算。证据存入 `docs/plans/evidence/087/`（新）。对应 AC-01、AC-03、AC-05、AC-06。
- [x] T-02 装配共享快查服务
  - owner_stage: work。依赖 T-01。注册固定发布件及数据摘要，接通发现、健康验证、按需启动和按应用授权，验证无 UI 调用入口。对应 AC-02、AC-03、AC-05、AC-06。
- [x] T-03 接线共享面板启动入口
  - owner_stage: work。依赖 T-01 与 T-02。接通 AutoLookup 共享面板的系统打开路径，验证跨进程意图、焦点返回、关闭及迟到结果。对应 AC-01、AC-04。
- [x] T-04 接通 Windows AutoInput
  - owner_stage: work。依赖 T-03。接入真实快捷键、只读选区和受限字段规则，从独立 Windows 发行包走查 TSF 输入、快查和焦点返还。扩展现有宿主验证。对应 AC-01、AC-03、AC-04。
- [x] T-05 接通 Reader
  - owner_stage: work。依赖 T-03。在真实阅读选区加入快捷键和菜单入口，把当前选区交给共用面板。用现有 Reader 选区 smoke 入口扩展 Vue、VM 和 Notes 回归。对应 AC-01、AC-03、AC-04。
- [x] T-06 验证发布组合
  - owner_stage: work。依赖 T-04、T-05。通过独立安装和桌面装配运行 V-01 至 V-05，记录包与词典身份和性能样本。对应 AC-01 至 AC-06。
- [x] T-07 复审双入口与规范增量
  - owner_stage: review。以同一实施检出及固定产物复验并绑定修订。对应 AC-07。
- [x] T-08 沉淀规范与归档
  - owner_stage: merge。按已交付事实写入 SD-01，校验组合 pin 与子模块健康，归档计划和回执。对应 AC-08。

## 9. 复审记录

- stage: new · PLAN-087 r1 · outcome: pass · next: work。T-01 可从第 4 节的基线和第 6 节的真实入口开始，AC-01 至 AC-08 均待产品验证。
- stage: new · PLAN-087 r2 · outcome: blocked · next: 消费 AutoLookup PLAN-001 的稳定发布件后进入 T-01。根据用户裁定，将 App、服务、UI 和词典资源归 AutoLookup，并为 AC-01、AC-02 加入汉字古文来源的跨宿主核验。T-01 至 T-03 调整为托管与接线，当前为计划依赖，待交付后验收。
- backlink (2026-12-24): 上游依赖 [AutoLookup PLAN-001](../../../../auto-lookup/docs/plans/archived/001-offline-english-chinese-and-classical-lookup.md) 已交付并归档（`D:/autostack/auto-lookup` `main` 代码提交 `e2d2afa9de4ece3b598dfef4f4004618fd5142c9`，复审 `70ebe04` pass，归档提交 `dd30e84`；协同 `D:/autostack/auto-ui` 提交 `f0efb6908`）。可消费产物：契约 [quick-lookup-offline.md](../../../../auto-lookup/docs/specs/quick-lookup-offline.md)（`quick-lookup.fpack/1`：`/api/health`、`/api/fp/v1/capabilities`、`/api/fp/v1/lookup`），共享 UI 包 `D:/autostack/auto-lookup/src/front/components/`（`lookupfp` / `FpLookupPanel`），离线发行构建入口 `tools/build_release_bundle.py`（`auto-lookup-service.exe` + `en-zh.sqlite` `2026.11.02-39cfb96` SHA-256 `d329db53...` + `zh-reference.sqlite` `18.0.0+2026.12.24+0.1.0+2026.12.24` SHA-256 `598b1347...` + `data/licenses/*`，整包 `109.18 MB`）。PLAN-087 仍保持 `drafting`，待另行立项/授权后从 T-01 开始系统装配与真机联合验收。

## 10. 待澄清事项

- T-01 冻结快捷键、独立安装启动通道和 Reader 双轨接线。若现有托管无法兑现独立调用或按需启动，记录失败路径及待修改的 owner，并在开始依赖实现前修订接线。
- 知识库首个来源、网页搜索服务、AutoAI 独立 Windows 授权和词典独立发行方式，在对应阶段根据真实集成证据确定。

- stage: work (T-01 phase progress) · PLAN-087 r2 · outcome: T-01 pass / Plan executing · next: T-02 装配共享快查服务 · worktree: `D:/autostack/.wt/os-087/auto-os` (`codex/plan-087-dev`) · upstream AutoLookup `dd30e84` 发布包 SHA-256 全核对。已冻结 `Ctrl+Shift+L`、正式 `quick-lookup.fpack/1` 字段/状态闭集、独立安装 `install.json` + HKCU `Software\AutoOS\QuickLookup` 发现序、`peer_unverified` 零文本递送对端核验协议、`lookupfp` 原生 AV 共享面板宿主与焦点/代次门禁。工具链 `auto.exe run -r vm` 实测 rc=2 `ace.ui/vm-retired`，Reader 第二轨映射为 `-r av`（官方替代轨）并保留退役证据。性能预算按实测冻结：冷服务 ensure ≤2000ms（实测 227ms）、热查 `serve_ms` p95 ≤250ms（30 样本实测 p95=93ms）、面板窗口冷开 ≤10s。详见 [T-01 冻结记录](../evidence/087/t01-decisions.md) 与 [实测摘要](../evidence/087/t01-measurements.json)。
- stage: work (T-02/T-03 phase progress) · PLAN-087 r2 · outcome: T-02 pass / T-03 pass / Plan executing · next: T-04 AutoInput TSF 接入 · worktree `D:/autostack/.wt/os-087/auto-os`（提交随本回执）。`apps.manifest` 新增 `auto-lookup` daemon（`quick-lookup.fpack/1`、`strict_identity: true`、`consumer_credentials` 按 `auto-input`/`018-book-reader` 分凭据）；`lookup_install.py` 自包含安装与策略签发；`ql-broker`（零外部 crate 原生 Rust）实现发现、严格对端身份（监听 PID/创建时刻/映像路径/exe+数据 SHA-256/health）核验后才递送文本、跨进程锁单实例、按调用方 principal 从 policy 实时取凭据、panel-host 终身锁单实例与线程级非阻塞控制服务；面板挂载原样 `FpLookupPanel`（验证无 junction），焦点返还与代次防过期实测通过。验证入口：`scripts/tests/verify_quick_lookup_host.py`（8/8，单例 0.178–1.247s）与 `scripts/tests/verify_quick_lookup_panel.py`（6/6，单例 0.618–3.313s），预构建驱动由 `scripts/build_lookup_autoui_driver.py` 显式预构建。汇总见 [t02-t03-verification.json](../evidence/087/t02-t03-verification.json)。
- stage: work (T-05 pass; T-06 non-TSF subset pass; T-04 native pass awaiting unlocked host window) · PLAN-087 r2 · status: executing · T-05 Reader 隔离分支 `codex/plan-087-reader`（基点 `242e97b`）提交 `8b6afb8`：`POST /api/ql/open` + `rust_sidecar` `ql_bridge`（临时文件传递正文、固定 `caller=auto-reader`、凭据不经后端/页面），`engine-adapter.js` 浮条「快查」、单字独立气泡、`Ctrl+Shift+L` 与空白零网络守卫，同步 `manifest.json`（含修复 `f1f3baa` 遗留的 `format-adapter-016.js`/`reader-focus.js` 漂移哈希）及 Reader `PLAN-READER-022`（`022` 消费计划与 README 互链，`.next-id=023`）。显式预测试构建 `prepare_reading_build.py --name ql02`：`gen-vue 202.212s`、`cargo-dev 22.099s`、`vite-dev 17.640s`、`av-all-routes 136.166s`（其余 fixtures/seed 分项见 delivery `timings_seconds`）；测试体零编译、启动前检查机器编译占用（遇外部 `rustc` 拒绝计时运行）。Reader 5 例全绿且均 ≤10s：守卫 0.350s、端点对照无 UI 0.433s、Vue 浮条/单字气泡/`Ctrl+Shift+L` 1.917s、AV WebView2 菜单/`Ctrl+Shift+L`/空白零请求与正文不变 1.090s、真实选区→locator→Notes capture/list 回归 0.549s（PREPARE 2.07s、AV PREPARE 2.008s、CLEANUP 0.342s，详见 [t05-reader-verification.json](../evidence/087/t05-reader-verification.json)）。AutoInput 侧 T-04 原生代码在 `auto-input` main `928a32f`/`b2000c7`（PLAN-028 T-02 勾选）：增量 C++ 构建 2.639s，`autoime_fixture` 8 组 `cases=77 checks=136 failures=0`（`lookup_bridge` 0.135ms），SD-01/SD-02 规范落稿。T-06 非 TSF 部分 `scripts/tests/verify_quick_lookup_release.py` 8/8 通过（单例 0.242–2.626s，`t06-non-tsf-verification.json`：V-02 代理+直连/伪造 principal/错版本/伪服务零文本递送、V-04 包与词典哈希/署名/词形大小写/未命中/空白/512-513/单源缺失隔离/零外连、V-05 AutoUI 严格实例标记双方向、并发冷启 1 PID（`spawned_count=1`，154.1ms）、杀后三次恢复 `ensure` 134.56/139.09ms 与恢复查词 147.24ms、30 次热查 `serve_ms` p50=31ms/p95=31ms ≤250ms；硬件 i5-13600KF/20 线程/31.82GB）。`panelhost` 修复了非阻塞监听 accept 继承 `WouldBlock` 导致连接早到关闭的真实缺陷（commit `20b7703`），随后在新 broker 二进制上重跑 T-02 8/8、T-03 6/6（含 MCP 真实控件、复制剪贴板、Escape 焦点返还、挂起防过期与关窗不复活）与 T-05 5/5 全绿。剩余：T-04 真实 WinForms/Notepad 硬件宿主四阶段与 T-06 解锁联合用例（跨宿主同一窗口逐条比对、可见窗 `draw_ms`、双宿主并发冷触发）需 Windows 非锁屏且无其他 Agent AV 测试抢前台的窗口；已布设单进程礼貌调度器等待机器编译/测试静默后自动执行。
- stage: work · PLAN-087 r2 · outcome: external-state blocked on locked Windows session (T-01/T-02/T-03/T-05 done; T-04 native green, host pending unlock; T-06 non-TSF 8/8 green, TSF/joint pending unlock) · 接续说明：当前 Windows 前台持续为 `LockApp.exe`（Windows 默认锁屏界面），真实 TSF 硬件 `Ctrl+Shift+L` 在锁屏无法进入宿主前台。AutoInput `main` 已提交至 `7e72094`（含 PLAN-028 T-02 勾选、`lookup_bridge`、A/B 各 ≤10s 宿主用例 `run-quick-lookup.ps1`/`host-acceptance.ps1`、自报键鼠计数供外来注入差值核验）；Reader 分支 `codex/plan-087-reader` HEAD `123a3fc`（5/5 两轮独立运行全绿）；AutoOS worktree 已含 broker accept `set_nonblocking(false)` 修复与 `verify_quick_lookup_release.py`（8/8）。已启动单实例后台清洁运行器 `python -u D:/autostack/plan-artifacts/plan-087/clean_input_runner.py`（被动 LL 钩子零外来键鼠混入差值校验、逐用例断点、保留全部尝试历史），在会话解锁且 10s 无外来注入时自动执行 T-04 四用例与 T-06 联合宿主/跨宿主用例并写 `docs/plans/evidence/087/t04-host-verification.json`、`t06-joint-host-verification.json`、`t06-joint-live-verification.json` 及完成标记。若恢复目标时后台运行器已退出，先确认无同名 Python 在跑再重跑该单实例脚本即可。
- stage: work · PLAN-087 r2 · outcome: external foreground blocked after user resumed（锁屏解除但 OS 前台被其他 agent 无响应窗口持续占用） · 用户解锁后实测：当前 OS 前台窗口为其他测试任务（`plan-036/zc/probe5.py` 派生的 `auto-ui-tool-baseline-865b8c97b.exe`）的无响应窗口（`IsHungAppWindow=True`、`WM_NULL` 超时、窗口进程单核满负荷忙转），并存在下游 LL 钩子吞注入键现象（三层插桩：LL 钩子可见事件而线程 `WH_KEYBOARD`/`WH_GETMESSAGE`/`WndProc` 均为 0，连无害 F24 也不入队列）；`SetForegroundWindow` 亦因前台切换目标/来源线程无响应而阻塞。按测试纪律未杀任何其他 agent 进程。临时 `tkd_entry`/`pk_lookup_entry` 调试日志已清除并重新显式预构建通过原生 8 例（`failures=0`，见 [t04-native-verification.json](../evidence/087/t04-native-verification.json) 与 [external-foreground-blocker.json](../evidence/087/external-foreground-blocker.json)）。AutoInput `main` HEAD `7e72094`（另见随后的日志清理提交）。恢复条件：该外部基线窗口退出或恢复响应、桌面可稳定获得前台且注入键能进入目标线程队列后，重跑 T-04 四个独立 ≤10s 宿主用例与 T-06 联合验收（脚本 `run-quick-lookup.ps1` / `verify_quick_lookup_joint_live.py` 已就绪）。

- stage: work · PLAN-087 r2 · outcome: work pass（T-04、T-06 已完成，全部 work 所属 AC-01 至 AC-06 在已提交代码与产物上有实测证据；交 review 复审 AC-07）· status: `execution_done`（工作所属步 6/8；T-07/T-08 未勾选归 review/merge） · worktree: `D:/autostack/.wt/os-087/auto-os` (`codex/plan-087-dev`) · base: `c748e1d06635e6b4f5a32c5c86277da59d2955c1` · code_commit: `9fc2322a026d6fa11ee48c73e12a605906d23b09` · dependency commits: AutoLookup `dd30e84`（PLAN-001 delivered）、AutoInput `main` `1ec46f6f62c66d80cab0539bd4e830939a590ee2`（`PLAN-028` T-03 同步完成提交见本仓/子仓证据互链，T-04 F4/AI 仍属后续未勾选）、Reader `codex/plan-087-reader` `123a3fcb988212ee17816d612fc0afb5fc3614ba`（`READER-022` 消费计划，5/5 两轮全绿）。
  - 任务与验收绑定：T-01 `[x]`、T-02 `[x]`、T-03 `[x]`、T-04 `[x]`（本轮补齐原生 8 组与 WinForms/Notepad 四宿主）、T-05 `[x]`、T-06 `[x]`（本轮补齐跨宿主/并发冷启/30 热查联合并在快速关窗重开修复后 broker 上回归 T-02 8/8、T-03 6/6、非 TSF 8/8 全绿）；AC-01～AC-06 对应证据索引如下，AC-07（独立复审）与 AC-08（正式 Spec 归档、组合 pin 与子模块健康复核）仍留待 review/merge 所有者。
  - 关键真实缺陷修复：T-04 快速 Escape 关窗后立即重开发现 `panel-host` 收尾期 `/health` 仍报 ok 且新旧实例争 `panel-host.lifetime.lock`，导致复用垂死宿主或新实例 `duplicate instance refused` 后重开意图丢失；已在 `host/quick-lookup/src/panelhost.rs`（`/health` `accepting`、`/intent` 关闭中 409）与 `main.rs`（`panel_host_alive` 要求 `accepting`、`ensure_panel_host` 等待终身锁释放后再 spawn、`open` 遇到 closing 竞态对全新宿主重试一次）根治。修复后 broker SHA-256 `63dff541c826d0099adbf324e01e9103eae5864428eb5c21c71170aceca1e5a1`，增量 Debug `cargo build --offline` 0.704s；T-02 8/8、T-03 6/6、T-06 非 TSF 8/8、T-04 4/4、T-06 联合 5/5 均在该二进制上实测通过。早先 `panel-host` accept 继承非阻塞 `WouldBlock` 修复（`20b7703`）仍包含在内。
  - 环境边界如实披露（详见 `docs/plans/DEBTS.md` `OS-087-PHYSICAL-KEY-INJECTION-FILTER`）：当前共享会话外部 `WH_KEYBOARD_LL` 过滤使 `SendInput`/`keybd_event` 后 `GetAsyncKeyState` 仍为 0（未改动基线 `host-acceptance.ps1` `ros -> ROS 2` 亦失败），故 T-04 宿主快捷键通过微软官方 `ITfKeystrokeMgr`（`SimulatePreservedKey` / `KeyDown`）在真实焦点 `ITfContext` 上进入真实 TIP `OnPreservedKey`/`OnKeyDown` 链（Notepad 经仅挂其 TIP 线程且立即卸载的预编译测试钩子调用），Escape 走面板真实 widget MCP `autoui_keyboard`（T-03 与宿主 B/joint 三重验证焦点返还 `focus_returned=true`）；未通过尝试、负载污染尝试与重试全部保留在 `t04-host-verification.json` `attempts`。T-05 亦在修复后 broker（SHA `63dff541c826d0099adbf324e01e9103eae5864428eb5c21c71170aceca1e5a1`）上由编译静默门控（第 7 次尝试等到外部 cargo/rustc 归零并通过脚本 `COMPILE_OCCUPIED` 硬门）实测 5/5 全绿（单例 0.3481, 0.389, 1.8349, 1.1534, 0.4794s）；修复前同 Reader 代码两轮独立 5/5 证据保留于 `t05-reader-pre-lifecycle-fix-verification.json` 与 `t06-reader-repeat-verification.json`。
  - 证据文件（均在 `docs/plans/evidence/087/`）：`t01-measurements.json`、`t01-decisions.md`、`t02-t03-verification.json`、`t04-native-verification.json`、`t04-host-verification.json`、`t05-reader-verification.json`、`t05-reader-pre-lifecycle-fix-verification.json`、`t06-reader-repeat-verification.json`、`review-t02-replay.json`、`review-non-tsf-replay.json`、`t06-non-tsf-verification.json`、`t06-joint-live-verification.json`、`load-storm-observation.json`；SD-01 `docs/specs/communication/quick-lookup-featurepack.md`（frontmatter `new_spec_components` 已列，未写 `.autoos/specs.json`）。`.next-id`/规格 JSON 未触碰；worktree 内无 junction/symlink。
  - 冻结预算复核：冷服务 `ensure` ≤2000ms（实测冷并发 142.83ms、杀后 `ensure` [131.62, 126.69]ms）、热查 `serve_ms` p95 ≤250ms（非 TSF 30 样本 p50/p95 30.0/31.0ms；联合可见窗+渲染快照样本 p50/p95 78.0/137.1ms）、面板窗口冷开 ≤10s（T-01 冻结实测窗口就绪范围 1782–7382ms 均在预算内）。所有新增用例均 ≤10.000s（最大新用例 `7.4302s`，且全部测试体零编译调用）。

本会话/本批实际执行的测试模块汇总（未观测子阶段显式标“未单列”，不同模块不混加并发时间）：

| Test module / actual scope | Result and executed/excluded counts | Preparation/build | Discovery | Tests | Cleanup | Total wall time |
|---|---|---|---|---|---|---|
| broker `host/quick-lookup` Debug 增量构建（预测试准备） | 构建成功 rc=0（不计用例数） | `0.704s`（`cargo build --offline`，`dev` profile；构建开始时机器外部 `rustc` 数=2 已记录） | 不适用 | 不适用 | 不适用 | `0.704s`（构建段） |
| AutoInput 原生 `autoime_fixture` 8 组（`t04-native-verification.json`） | `failures=0`（8/8 组执行，0 排除） | 增量 Ninja Debug 构建 `2.766s`（另有 fixture 内 profile 准备 `prepare_compiled_profile_base_ms` 单列） | 未单列（含在进程墙钟内） | 8 组内联合计 `290.464ms`（单组最大 `272.169ms`） | 未单列 | fixture 进程总墙钟 `7.2638s`（含内部准备） |
| `verify_quick_lookup_host.py` T-02（修复后 broker 重跑） | `8/8` pass，0 排除 | `prep_s=0.29s` | 未单列 | 8 例串行合计 `4.2764s` | 未单列 | 未单列整段墙钟（`prep_s` + 串行用例和 = `4.5664s` 可观测部分） |
| `verify_quick_lookup_panel.py` T-03（修复后 broker 重跑） | `6/6` pass，0 排除 | 冷面板准备 `1.8678s`（安装阶段另计时） | 未单列 | 6 例串行合计 `12.2307s` | 未单列 | 本脚本单独复跑墙钟 `14.326s` |
| `run-quick-lookup.ps1` T-04 四宿主用例（修复后 broker + 同源预编译 DLL） | `4/4` pass（保留全部 31 条含失败/重试的尝试记录） | `Prepare` 含 `cl` 钩子/`csc` 探针/profile 部署/面板预热共 `11.845s`（`prep_breakdown_ms` 分项已存） | 探针内含于用例 `probe_elapsed_ms` 与阶段墙钟 | `Σphase_wall_seconds`（阶段外墙钟，含启停与清理）= `20.4357s` | `Cleanup` 阶段实测 `2.131s` | 4 阶段外墙钟和 `20.4357s`（另加 `Prepare` 与 `Cleanup`） |
| Reader `verify_quick_lookup.py` T-05（本轮修复后 broker 编译静默门控实测 + 另保留两轮历史 5/5） | `5/5` pass，0 排除 | `PREPARE=2.601s`、`av_prep=5.022s`（复用 `ql02` 显式预构建） | 已含 PREPARE | 5 例串行合计 `4.2048s`（逐例见下表） | stdout 打印 `CLEANUP_SECONDS`，本轮 JSON 未含 cleanup 字段（如实标未单列） | 测试阶段可观测部分 `prep+Σcases` = `6.8058s` |
| `verify_quick_lookup_release.py` T-06 非 TSF（修复后 broker 重跑 8 例） | `8/8` pass，0 排除 | `PREPARE=0.525s`、`hot_prep=0.386s`（安装由 `lookup_install.py` 在测试准备内完成） | 未单列 | 8 例串行合计 `6.2967s` | `cleanup=0.623s` | `7.8307s`（`prep+hot_prep+Σcases+cleanup`） |
| `verify_quick_lookup_joint_live.py` T-06 联合（修复后 broker 重跑 5 例） | `5/5` pass，0 排除 | `PREPARE=12.67s`（含 TSF `Prepare` 与 Reader backend/浏览器准备），`c5_host_prep=0.006s` | 已含 PREPARE | 5 例外墙钟 `seconds` 串行合计 `12.4958s` | `CLEANUP=6.594s`（`hkcu_clsid_left=false`） | `31.7598s`（`prep+Σcases+cleanup`） |

新增/本轮验收用例逐例计时（含 setup、子进程工作与清理；括号内注明外层阶段墙钟或 fixture 内计时口径）：

| New case ID | What behavior and oracle it tests | Profile | Actual elapsed seconds | Result / <=10s gate |
|---|---|---|---|---|
| `t02_desktop_autoui_hosting`（T-02） | {'reader_ms': 1651.9, 'input_ms': 23.3, 'same_service_pid': True, 'unknown_rejected': True} | debug broker / release service | `1.6996s` | Pass / ≤10s |
| `t02_concurrent_cold_single`（T-02） | {'pids': [9576], 'listener_pid': 9576, 'spawned_count': 1, 'cold_ms': 186.0} | debug broker / release service | `0.3284s` | Pass / ≤10s |
| `t02_kill_recover`（T-02） | {'old_pid': 9576, 'new_pid': 25856, 'status': 'ok', 'recovery_ms': 146.6} | debug broker / release service | `0.4835s` | Pass / ≤10s |
| `t02_auth_forge_version`（T-02） | {'valid': 'ok', 'no_cred_key_http': 400, 'empty_cred': 'unauthorized', 'wrong_cred': 'unauthori… | debug broker / release service | `0.1441s` | Pass / ≤10s |
| `t02_scope_and_revoke`（T-02） | {'en_only_zh': 'unauthorized', 'cap_only_lookup': 'unauthorized', 'live_revoke': 'unauthorized'… | debug broker / release service | `0.3364s` | Pass / ≤10s |
| `t02_wrong_instance_zero_delivery`（T-02） | {'lookup_status': 'peer_unverified', 'open_status': 'peer_unverified', 'fake_lookup_posts': Fal… | debug broker / release service | `0.9011s` | Pass / ≤10s |
| `t02_bundle_and_offline`（T-02） | {'bundle_ok': True, 'cap_versions': ['2026.11.02-39cfb96', '18.0.0+2026.12.24+0.1.0+2026.12.24'… | debug broker / release service | `0.1667s` | Pass / ≤10s |
| `t02_semantics_and_isolation`（T-02） | {'case_upper': 'ok', 'lemma_sample': 'a-bombs', 'lemma_ok': True, 'miss': 'not_found', 'u_blank… | debug broker / release service | `0.2166s` | Pass / ≤10s |
| `t03_cross_host_same_window_and_same_data`（T-03） | {'comparisons': [{'q_type': 'en-zh', 'head_n': 1, 'same_items_and_version': True, 'hwnd_same': … | debug broker / AV 原生面板 | `0.9714s` | Pass / ≤10s |
| `t03_not_found_and_error_states_distinct`（T-03） | {'miss_state': 'not_found', 'miss_msg': '未找到词条（未命中）', 'blank_state': 'invalid_input', 'extra_se… | debug broker / AV 原生面板 | `0.6629s` | Pass / ≤10s |
| `t03_manual_ui_input_source_copy_and_escape_focus`（T-03） | {'desk_head': 'desk', 'desk_gloss_present': True, 'clipboard_matches_gloss': True, 'clip_previe… | debug broker / AV 原生面板 | `3.1818s` | Pass / ≤10s |
| `t03_reopen_after_close_and_focus_return`（T-03） | {'reopened_lookup': 'ok', 'running_after_close': False, 'last_focus': {'at_ms': 1798124883915, … | debug broker / AV 原生面板 | `2.6858s` | Pass / ≤10s |
| `t03_stale_inflight_result_never_overwrites_newer_intent`（T-03） | {'final_source': 'zh-reference', 'final_shown_query': '学而时习之', 'heads_after': ['学而时习之']} | debug broker / AV 原生面板 | `3.2289s` | Pass / ≤10s |
| `t03_close_with_late_result_no_resurrection`（T-03） | {'closed_before_response': True, 'running_after_late_response': False, 'items_after': None} | debug broker / AV 原生面板 | `1.4999s` | Pass / ≤10s |
| `t04_winforms_a_selection_bilingual_debounce_empty`（T-04 host） | probe 3391.0ms; 13/13 断言通过（选区/正文/密码或去重/焦点/学习） | staged Debug TSF（`run-quick-lookup.ps1` 预编译探针+钩子） | `3.4347s`（外层阶段墙钟；探针内 `3.391s`） | Pass / ≤10s |
| `t04_winforms_b_password_invariants_escape_focus_reopen`（T-04 host） | probe 7391.0ms; 10/10 断言通过（选区/正文/密码或去重/焦点/学习） | staged Debug TSF（`run-quick-lookup.ps1` 预编译探针+钩子） | `7.4302s`（外层阶段墙钟；探针内 `7.391s`） | Pass / ≤10s |
| `t04_notepad_a_selection_bilingual_debounce_empty`（T-04 host） | probe 4500.0ms; 14/14 断言通过（选区/正文/密码或去重/焦点/学习） | staged Debug TSF（`run-quick-lookup.ps1` 预编译探针+钩子） | `4.6178s`（外层阶段墙钟；探针内 `4.5s`） | Pass / ≤10s |
| `t04_notepad_b_invariants_escape_focus_reopen`（T-04 host） | probe 4906.0ms; 9/9 断言通过（选区/正文/密码或去重/焦点/学习） | staged Debug TSF（`run-quick-lookup.ps1` 预编译探针+钩子） | `4.953s`（外层阶段墙钟；探针内 `4.906s`） | Pass / ≤10s |
| `t05_endpoint_guards_zero_handoff`（T-05） | whitespace/req_id/oversize guards rejected with zero file or broker handoff | Reader ql02 dev/Vite/AV 预构建 | `0.3481s` | Pass / ≤10s |
| `t05_endpoint_open_matches_headless`（T-05） | ok view_seq advanced, items/version match headless /api/fp/v1/lookup (items=1) | Reader ql02 dev/Vite/AV 预构建 | `0.389s` | Pass / ≤10s |
| `t05_vue_menu_bubble_shortcut`（T-05） | Vue menu lookup bank, single-char bubble 'a', Ctrl+Shift+L 学而时习之 all match headless | Reader ql02 dev/Vite/AV 预构建 | `1.8349s` | Pass / ≤10s |
| `t05_av_webview2_menu_shortcut_empty`（T-05） | AV WebView2 menu bank + Ctrl+Shift+L 学而时习之 + whitespace zero-request all pass (av_prep=2.716s) | Reader ql02 dev/Vite/AV 预构建 | `1.1534s` | Pass / ≤10s |
| `t05_notes_selection_capture_regression`（T-05） | real selection -> locator_select -> locator -> fp_note_capture -> Notes list verified | Reader ql02 dev/Vite/AV 预构建 | `0.4794s` | Pass / ≤10s |
| `t06_v05_desktop_manifest_strict_identity`（T-06 non-TSF） | {'autoui_managed_pid': 27240, 'autoui_pids': ['27240'], 'broker_reused_autoui_pid': True, 'brok… | debug broker / 独立安装 | `2.3272s` | Pass / ≤10s |
| `t06_v04_bundle_offline_provenance`（T-06 non-TSF） | {'bundle_files_verified': 7, 'bm_ok': True, 'licenses': True, 'data_sha_ok': True, 'cap_version… | debug broker / 独立安装 | `0.4537s` | Pass / ≤10s |
| `t06_v04_query_matrix_and_fault_isolation`（T-06 non-TSF） | {'bank': 'ok', 'BANK': 'ok', 'classic': 'ok', 'rare': 'ok', 'miss': 'not_found', 'blank': 'inva… | debug broker / 独立安装 | `0.34s` | Pass / ≤10s |
| `t06_v02_broker_and_direct_auth_matrix`（T-06 non-TSF） | {'broker_good': 'ok', 'unknown_caller': 'unauthorized', 'cap_only_lookup': 'unauthorized', 'sco… | debug broker / 独立安装 | `0.2153s` | Pass / ≤10s |
| `t06_v02_fake_peer_zero_text_delivery`（T-06 non-TSF） | {'lookup_rc': 3, 'lookup_status': 'peer_unverified', 'open_rc': 3, 'open_status': 'peer_unverif… | debug broker / 独立安装 | `0.7135s` | Pass / ≤10s |
| `t06_v05_cold_concurrent_single_instance`（T-06 non-TSF） | {'pids': [29240], 'listener_pid': 29240, 'spawned_count': 1, 'cold_concurrent_wall_ms': 142.83,… | debug broker / 独立安装 | `0.3693s` | Pass / ≤10s |
| `t06_v05_kill_restart_cold_budget`（T-06 non-TSF） | {'pids_sequence': [29240, 6740, 29552, 27016], 'ensure_ms': [131.62, 126.69], 'recovery_lookup_… | debug broker / 独立安装 | `0.944s` | Pass / ≤10s |
| `t06_v05_30hot_panel_serve_percentiles`（T-06 non-TSF） | {'n': 30, 'serve_p50_ms': 30.0, 'serve_p95_ms': 31.0, 'serve_max_ms': 32.0, 'draw_recorded_coun… | debug broker / 独立安装 | `0.9337s` | Pass / ≤10s |
| `t06_v01_bank_cross_host_same_window_items`（T-06 joint） | {'same_hwnd': True, 'same_service_pid': True, 'same_items': True, 'resource_version': '2026.11.… | debug broker / staged TSF + Reader CDP + AV 面板 | `1.629s` | Pass / ≤10s |
| `t06_v01_classical_cross_host_same_window_items`（T-06 joint） | {'same_hwnd': True, 'same_service_pid': True, 'same_items': True, 'resource_version': '18.0.0+2… | debug broker / staged TSF + Reader CDP + AV 面板 | `1.6402s` | Pass / ≤10s |
| `t06_v01_rare_char_and_escape_focus_return`（T-06 joint） | {'notepad_escape_focus_returned': True, 'escape_panel_closed': True, 'same_items': True, 'same_… | debug broker / staged TSF + Reader CDP + AV 面板 | `2.4597s` | Pass / ≤10s |
| `t06_v05_dual_host_cold_concurrent_single_service`（T-06 joint） | {'service_processes': [7592], 'listener_pid': 7592, 'panel_service_pid': 7592, 'shown_head_coun… | debug broker / staged TSF + Reader CDP + AV 面板 | `1.4567s` | Pass / ≤10s |
| `t06_v05_30hot_visible_serve_ms_percentiles`（T-06 joint） | {'path': 'ql-broker open (t0 at caller open time) -> widget /state poll settled serve_ms (T-01 … | debug broker / staged TSF + Reader CDP + AV 面板 | `5.3102s` | Pass / ≤10s |
| `native:lookup_selection`（T-04 原生） | 原生 fixture 断言选区/契约/桥接/迟到边界（`failures=0`） | C++ Debug Ninja 增量构建 | `0.001733s`（`1.733ms`） | Pass / ≤10s |
| `native:lookup_contract`（T-04 原生） | 原生 fixture 断言选区/契约/桥接/迟到边界（`failures=0`） | C++ Debug Ninja 增量构建 | `0.01632s`（`16.32ms`） | Pass / ≤10s |
| `native:lookup_bridge`（T-04 原生） | 原生 fixture 断言选区/契约/桥接/迟到边界（`failures=0`） | C++ Debug Ninja 增量构建 | `0.000203s`（`0.203ms`） | Pass / ≤10s |
| `native:lookup_stale`（T-04 原生） | 原生 fixture 断言选区/契约/桥接/迟到边界（`failures=0`） | C++ Debug Ninja 增量构建 | `1.4e-05s`（`0.014ms`） | Pass / ≤10s |

- stage: work/review-closeout evidence-only addendum · outcome: 独立复审在 `aa5fef2` 给出 final pass 且 0 阻断（独立复跑 T-02 8/8、非 TSF 8/8、原生 8 组 `failures=0` 与 20 次立即关窗重开压测 21/21 open 成功）；同期后台 T-05 编译静默门控在第 7 次尝试对修复后 broker 完成 5/5 新实测，本提交仅更新 `t05-reader-verification.json` 为最新实测并保留历史两轮证据、新增复审独立复跑 JSON 存档，并修正 §9 表中由生成脚本漏填 `ok` 导致的四处 `FAIL` 标签（改为 `Pass / ≤10s` 并同时列外层/探针秒数）与 T-05 来源表述，产品代码（`9fc2322`）零改动。复审绑定提交见正式 Review。

- stage: review · PLAN-087 r2 · outcome: **`final pass`** · review_scope: `final` · reviewed_commit: `c50865cfc8e3c12c04eca921b113d82d079bc3b5` · code_commit: `9fc2322a026d6fa11ee48c73e12a605906d23b09` · base: `c748e1d06635e6b4f5a32c5c86277da59d2955c1` | status: `reviewed` · reviewer: 独立只读复审子代理（独立上下文 `agent-0`，未改文件/未构建/未提交；两轮核验绑定） | task_ids: T-07 done（T-08 未勾选归 merge）；AC-01～AC-07 pass，AC-08 待 merge | review: [plan-087-review.md](../../reviews/plan-087-review.md)（0 阻断 findings；5 条非阻断披露说明；复审独立复跑 T-02 8/8、非 TSF 8/8、原生 8 组 `failures=0`、立即关窗重开压测 21/21 open 成功） | 本提交为复审后的纯文档提交（`docs/reviews/plan-087-review.md` + 本 Plan 回执/status/勾选及将 5 个 T-05 逐例行秒数同步为已审 `t05` JSON 值 `0.3481s` / `0.389s` / `1.8349s` / `1.1534s` / `0.4794s`，产品代码与脚本零改动，`reviewed_commit` 保持固定） | next: merge（T-08：Reader/AutoOS 默认分支 `--ff-only` 落地、组合 gitlink 与 `apps.pins.json` 同步、子模块健康检查、报告与归档链接核验、Guarded cleanup）

- stage: merge (T-08 落地与归档) · PLAN-087 r2 · outcome: landed（`canonical_verified` 通过，`archived` 本提交，`cleaned` 待 guarded cleanup 后回执） · status: `archived` · `completion_kind: delivered` · `current_step: 8/8` · branch/landing: `main`（`git merge --ff-only` 于 `85233622ee9b731e85771e7ed40269fdc16493ae` → `11d0e21f716784952ae4539464393a5419747f53`，随后组合 pin 提交 `dabb13401e3f39501c75bcd57212bebd3475b10e`） · land_commits: Reader `main` 代码 `81d737188905710d6445bc21952708c63518090e` / Reader 归档与报告最终 `7025a784e7cc379ad6ccc95713b1585af5055e77`（已 push `origin main` rc=0）；AutoInput `main` `1ec46f6f62c66d80cab0539bd4e830939a590ee2`（已 push `origin main`）；AutoOS `main` 归档提交见本节 Git 祖先 | 复审绑定说明：独立终审 `reviewed_commit` 为 `c50865cfc8e3c12c04eca921b113d82d079bc3b5`（产品代码 `9fc2322`）；按 merge 规则快进本地 `main` 到 `origin/main@85233622` 后将分支 rebase 至新 `main`（`8523362`），`git diff` 验证产品与规范代码零差异，旧→新提交映射：`9fc2322→cc4243c175285905d44630677b0a1823c884ab1c`、`c50865c→185bff6abd3b3391ccc23c24e750937c465b4431`、复审文档提交 `f9495bd→11d0e21f716784952ae4539464393a5419747f53`，`git range-diff` 仅基线 `auto-explorer` pin 与 `DEBTS.md` 上游增量差异 | SD-01 已核对并随归档移动 Plan 全部相对链接经脚本零缺失校验 | next: guarded cleanup（`wt-guard.ps1`、worktree/已合并分支/自有 scratch 清理、retention 更新与 `cleaned` 回执）

- stage: merge (cleaned checkpoint) · PLAN-087 r2 · checkpoint: `cleaned` · status: `archived` · outcome: `pass` · cleaned on `main` · worktrees_removed: 3（`auto-os`、`auto-reader`、`auto-lookup` 三个 `.wt/os-087` worktree 均经 `wt-guard.ps1` clean 扫描后 `git worktree remove` 移除；组目录 `.wt/os-087` 空目录删除 `true`） · removed_branches: `codex/plan-087-dev`、`codex/plan-087-reader`（均经 `git branch -d` 已合并保护删除） · scratch: `D:/autostack/plan-artifacts/plan-087` 自有目录删除 `false`（删除前计算 `33063` 文件 / `4772032220` 字节，证据已全部折叠进 `docs/plans/evidence/087/` 与 Review/Report），无 holds · retention: `D:/autostack/plan-artifacts/.retention/policy.json` 新增唯一键 `auto-os/PLAN-087`/`os-087`（保留 `scopes['plan-087']` 的 `auto-down/PLAN-087` 历史键不动）

- stage: merge (cleaned 精确核验与具名残留 hold 修正) · checkpoint: `cleaned` · status: `archived` · outcome: `pass` · `cleaned_commit` 前次记录为 `dcbf2dc` 并已推送，本条为残留精确核验后的修正提交 · 追加清理我们早期 traceback 遗留的 2 个测试服务进程（映像严格位于 `plan-087` 下）与 3 个自有 `ql02` 后端进程后，累计删除 scratch 文件 `33061` 个、逻辑字节 `4767876828`（初始 `33063` 个 / `4772032220` 字节减去残余）；worktrees_removed `3`、removed_branches `codex/plan-087-dev`/`codex/plan-087-reader`、`.wt/os-087` 组目录删除 `true`。仅余 2 个被外部桌面 TIP 进程映射锁定（WinError 5）的 staged `autoime_ime.dll` 测试副本（共 `4155392` 字节）作为**具名 hold** 登记在 `.retention/policy.json`（owner/reason/release_condition 齐全；`active_scope_removed=false`），HKCU TIP CLSID 覆盖与 HKCU `QuickLookup` 测试键均已恢复干净，无任何 `plan-087` 残留进程。
