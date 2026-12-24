---
plan_id: PLAN-087
status: executing
feature_name: AutoOS 系统级快查服务与 Lookup Brick
author: [Codex]
created_at: 2026-12-01
updated_at: 2026-12-24
plan_revision: 2
depends_on: ["auto-lookup/PLAN-001"]
current_step: 3
total_steps: 8
supersedes_spec_components: []
new_spec_components: [docs/specs/communication/quick-lookup-featurepack.md]
touched_goals: []
affects: [docs/specs/communication/quick-lookup-featurepack.md]
---

# PLAN-087 AutoOS 系统级快查服务与 Lookup Brick

## 0. 变更摘要

为系统知识库增加跨应用的轻量查询出口。AutoLookup 提供独立应用、Lookup Brick、版本化查询服务和离线数据。AutoOS 负责装配、托管和授权，用同一发布件跑通 Windows AutoInput 和 Reader 的真实入口。 [AutoLookup PLAN-001](../../../auto-lookup/docs/plans/archived/001-offline-english-chinese-and-classical-lookup.md)

## 1. 目标

用户在 Windows 文本宿主或 Reader 中选中英文词、生僻字或已收录古文，按快捷键即可看到同源的释义和出处。快查面板也可手动输入和复制结果。知识库应用可作为调用方打开同一面板，也可在后续以受授权的数据源提供条目。服务的调用契约独立于面板，应用可在自身流程中消费结构化结果。

本计划交付 Windows x64 单用户环境的系统装配、调用授权和双宿主体验。离线英汉、汉字古文及共用查询契约由 AutoLookup 首版交付。私有索引、在线来源与扩展资源按 AutoLookup 产品路线推进。 [AutoLookup 产品路线](../../../auto-lookup/docs/roadmap.md)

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

沿用构建时固定版本的 AutoUI 组件与版本化服务契约。桌面托管优先复用已存在的健康探测、单实例门和按应用凭据。独立 TSF 与 Reader 到同一面板的传输和打包接线，由 T-01 在真实入口验证后冻结。 [AutoLookup 产品设计](../../../auto-lookup/docs/design/auto-lookup.md)

## 4. 需求分析与背景调查

系统级托管计划归 AutoOS。用户已确认独立 App 名称为 AutoLookup，首版服务、UI 与离线英汉和汉字古文数据归 AutoLookup PLAN-001。AutoInput、Reader 实施时在各自独立 clone 登记并互链消费计划，交付后按 app 子模块工作流程更新适用的组合 pin。当前范围为设计与计划登记。

| 已核对基线 | 对本案的约束 |
|---|---|
| AutoOS `a8ff1ea`，AutoUI `158ed12e` | Notes 验证了构建时组件及受管托管。AutoGet 与 Explorer 验证了共享服务和按注册 App ID 区分凭据。现有托管通常在应用 launch 时 ensure。首次查询启动以及桌面之外的发现仍需证据。同版本对端身份是现有债项。 [Notes 契约](../specs/communication/featurepack-v0.md) · [下载托管](../specs/communication/downloads-featurepack-hosting.md) · [AutoUI 托管契约](../../../auto-ui/docs/specs/runtime/featurepack-daemon-hosting.md) · [债务台账](DEBTS.md) |
| AutoInput `623357f` | TSF 有编辑会话、选区和敏感输入上下文的读取面，实际快查键路径待验证。PLAN-014 的 SCOWL/Hunspell 资源服务于英文前缀补全，需另备中文释义数据。 [TSF 实现](../../../auto-input/windows/ime/textservice.cpp) · [宿主设计](../../../auto-input/docs/design/auto-input-native-integration.md) · [AutoInput PLAN-014](../../../auto-input/docs/plans/archived/014-windows-english-candidates-and-phrase-initials.md) |
| Reader `d89d047` | 阅读引擎已有 DOM 选区桥，既有 `pac.at` 绑定 Notes daemon。快查接线需在保留 Notes 与标注的前提下证实独立启动路径，并覆盖 Vue 与 VM。 [选区桥](../../../auto-reader/src/assets/engine-assets/engine-adapter.js) · [Reader 清单](../../../auto-reader/pac.at) |
| AutoAI `2f60fb8` | `aaid` 已提供并发仲裁、模型路由和用量管理。独立 Windows 安装的联通性、调用授权和取消语义由 AI 接入阶段核验。 [AutoAI README](../../../auto-ai/README.md) |

词典、汉字及古文底本的可发行性由 AutoLookup PLAN-001 验证。系统装配消费其产物及资源清单，联合验收核对实际安装的数据身份和署名。 [AutoLookup 数据设计](../../../auto-lookup/docs/design/auto-lookup.md#数据构建与发布)

## 5. 详细设计

### 服务契约

拟用能力 ID `quick-lookup`、接口 `quick-lookup.fpack/1`。`capabilities` 返回调用方可见的来源、接受的输入和可用性，`lookup` 接受版本、请求 ID、来源 ID 与查询文本。首版暴露离线英汉和汉字古文来源。提交单一来源查询，未命中以空结果返回，授权不足、版本不兼容、非法输入、资源缺失及超时各有独立状态。面板调用是可选入口，查询 API 可在无面板情况下使用。凭据由受管代理或已安装客户端持有。

英汉、汉字和古文结果均携带出处及版本，领域结果字段和匹配规则由 AutoLookup 的提供者契约定义。托管和宿主接线保留查询原文、来源选择与结构化结果。 [AutoLookup 服务与组件契约](../../../auto-lookup/docs/design/auto-lookup.md#服务与组件契约)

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
| 扩展词典 | 有资源版本管理需求时接入 AutoGet 获取字典分发包。校验、版本切换及启用由快查服务负责。 [下载托管](../specs/communication/downloads-featurepack-hosting.md) |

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
- [ ] T-04 接通 Windows AutoInput
  - owner_stage: work。依赖 T-03。接入真实快捷键、只读选区和受限字段规则，从独立 Windows 发行包走查 TSF 输入、快查和焦点返还。扩展现有宿主验证。对应 AC-01、AC-03、AC-04。
- [x] T-05 接通 Reader
  - owner_stage: work。依赖 T-03。在真实阅读选区加入快捷键和菜单入口，把当前选区交给共用面板。用现有 Reader 选区 smoke 入口扩展 Vue、VM 和 Notes 回归。对应 AC-01、AC-03、AC-04。
- [ ] T-06 验证发布组合
  - owner_stage: work。依赖 T-04、T-05。通过独立安装和桌面装配运行 V-01 至 V-05，记录包与词典身份和性能样本。对应 AC-01 至 AC-06。
- [ ] T-07 复审双入口与规范增量
  - owner_stage: review。以同一实施检出及固定产物复验并绑定修订。对应 AC-07。
- [ ] T-08 沉淀规范与归档
  - owner_stage: merge。按已交付事实写入 SD-01，校验组合 pin 与子模块健康，归档计划和回执。对应 AC-08。

## 9. 复审记录

- stage: new · PLAN-087 r1 · outcome: pass · next: work。T-01 可从第 4 节的基线和第 6 节的真实入口开始，AC-01 至 AC-08 均待产品验证。
- stage: new · PLAN-087 r2 · outcome: blocked · next: 消费 AutoLookup PLAN-001 的稳定发布件后进入 T-01。根据用户裁定，将 App、服务、UI 和词典资源归 AutoLookup，并为 AC-01、AC-02 加入汉字古文来源的跨宿主核验。T-01 至 T-03 调整为托管与接线，当前为计划依赖，待交付后验收。
- backlink (2026-12-24): 上游依赖 [AutoLookup PLAN-001](../../../auto-lookup/docs/plans/archived/001-offline-english-chinese-and-classical-lookup.md) 已交付并归档（`D:/autostack/auto-lookup` `main` 代码提交 `e2d2afa9de4ece3b598dfef4f4004618fd5142c9`，复审 `70ebe04` pass，归档提交 `dd30e84`；协同 `D:/autostack/auto-ui` 提交 `f0efb6908`）。可消费产物：契约 [quick-lookup-offline.md](../../../auto-lookup/docs/specs/quick-lookup-offline.md)（`quick-lookup.fpack/1`：`/api/health`、`/api/fp/v1/capabilities`、`/api/fp/v1/lookup`），共享 UI 包 `D:/autostack/auto-lookup/src/front/components/`（`lookupfp` / `FpLookupPanel`），离线发行构建入口 `tools/build_release_bundle.py`（`auto-lookup-service.exe` + `en-zh.sqlite` `2026.11.02-39cfb96` SHA-256 `d329db53...` + `zh-reference.sqlite` `18.0.0+2026.12.24+0.1.0+2026.12.24` SHA-256 `598b1347...` + `data/licenses/*`，整包 `109.18 MB`）。PLAN-087 仍保持 `drafting`，待另行立项/授权后从 T-01 开始系统装配与真机联合验收。

## 10. 待澄清事项

- T-01 冻结快捷键、独立安装启动通道和 Reader 双轨接线。若现有托管无法兑现独立调用或按需启动，记录失败路径及待修改的 owner，并在开始依赖实现前修订接线。
- 知识库首个来源、网页搜索服务、AutoAI 独立 Windows 授权和词典独立发行方式，在对应阶段根据真实集成证据确定。

- stage: work (T-01 phase progress) · PLAN-087 r2 · outcome: T-01 pass / Plan executing · next: T-02 装配共享快查服务 · worktree: `D:/autostack/.wt/os-087/auto-os` (`codex/plan-087-dev`) · upstream AutoLookup `dd30e84` 发布包 SHA-256 全核对。已冻结 `Ctrl+Shift+L`、正式 `quick-lookup.fpack/1` 字段/状态闭集、独立安装 `install.json` + HKCU `Software\AutoOS\QuickLookup` 发现序、`peer_unverified` 零文本递送对端核验协议、`lookupfp` 原生 AV 共享面板宿主与焦点/代次门禁。工具链 `auto.exe run -r vm` 实测 rc=2 `ace.ui/vm-retired`，Reader 第二轨映射为 `-r av`（官方替代轨）并保留退役证据。性能预算按实测冻结：冷服务 ensure ≤2000ms（实测 227ms）、热查 `serve_ms` p95 ≤250ms（30 样本实测 p95=93ms）、面板窗口冷开 ≤10s。详见 [T-01 冻结记录](evidence/087/t01-decisions.md) 与 [实测摘要](evidence/087/t01-measurements.json)。
- stage: work (T-02/T-03 phase progress) · PLAN-087 r2 · outcome: T-02 pass / T-03 pass / Plan executing · next: T-04 AutoInput TSF 接入 · worktree `D:/autostack/.wt/os-087/auto-os`（提交随本回执）。`apps.manifest` 新增 `auto-lookup` daemon（`quick-lookup.fpack/1`、`strict_identity: true`、`consumer_credentials` 按 `auto-input`/`018-book-reader` 分凭据）；`lookup_install.py` 自包含安装与策略签发；`ql-broker`（零外部 crate 原生 Rust）实现发现、严格对端身份（监听 PID/创建时刻/映像路径/exe+数据 SHA-256/health）核验后才递送文本、跨进程锁单实例、按调用方 principal 从 policy 实时取凭据、panel-host 终身锁单实例与线程级非阻塞控制服务；面板挂载原样 `FpLookupPanel`（验证无 junction），焦点返还与代次防过期实测通过。验证入口：`scripts/tests/verify_quick_lookup_host.py`（8/8，单例 0.178–1.247s）与 `scripts/tests/verify_quick_lookup_panel.py`（6/6，单例 0.618–3.313s），预构建驱动由 `scripts/build_lookup_autoui_driver.py` 显式预构建。汇总见 [t02-t03-verification.json](evidence/087/t02-t03-verification.json)。
- stage: work (T-05 pass; T-06 non-TSF subset pass; T-04 native pass awaiting unlocked host window) · PLAN-087 r2 · status: executing · T-05 Reader 隔离分支 `codex/plan-087-reader`（基点 `242e97b`）提交 `8b6afb8`：`POST /api/ql/open` + `rust_sidecar` `ql_bridge`（临时文件传递正文、固定 `caller=auto-reader`、凭据不经后端/页面），`engine-adapter.js` 浮条「快查」、单字独立气泡、`Ctrl+Shift+L` 与空白零网络守卫，同步 `manifest.json`（含修复 `f1f3baa` 遗留的 `format-adapter-016.js`/`reader-focus.js` 漂移哈希）及 Reader `PLAN-READER-022`（`022` 消费计划与 README 互链，`.next-id=023`）。显式预测试构建 `prepare_reading_build.py --name ql02`：`gen-vue 202.212s`、`cargo-dev 22.099s`、`vite-dev 17.640s`、`av-all-routes 136.166s`（其余 fixtures/seed 分项见 delivery `timings_seconds`）；测试体零编译、启动前检查机器编译占用（遇外部 `rustc` 拒绝计时运行）。Reader 5 例全绿且均 ≤10s：守卫 0.350s、端点对照无 UI 0.433s、Vue 浮条/单字气泡/`Ctrl+Shift+L` 1.917s、AV WebView2 菜单/`Ctrl+Shift+L`/空白零请求与正文不变 1.090s、真实选区→locator→Notes capture/list 回归 0.549s（PREPARE 2.07s、AV PREPARE 2.008s、CLEANUP 0.342s，详见 [t05-reader-verification.json](evidence/087/t05-reader-verification.json)）。AutoInput 侧 T-04 原生代码在 `auto-input` main `928a32f`/`b2000c7`（PLAN-028 T-02 勾选）：增量 C++ 构建 2.639s，`autoime_fixture` 8 组 `cases=77 checks=136 failures=0`（`lookup_bridge` 0.135ms），SD-01/SD-02 规范落稿。T-06 非 TSF 部分 `scripts/tests/verify_quick_lookup_release.py` 8/8 通过（单例 0.242–2.626s，`t06-non-tsf-verification.json`：V-02 代理+直连/伪造 principal/错版本/伪服务零文本递送、V-04 包与词典哈希/署名/词形大小写/未命中/空白/512-513/单源缺失隔离/零外连、V-05 AutoUI 严格实例标记双方向、并发冷启 1 PID（`spawned_count=1`，154.1ms）、杀后三次恢复 `ensure` 134.56/139.09ms 与恢复查词 147.24ms、30 次热查 `serve_ms` p50=31ms/p95=31ms ≤250ms；硬件 i5-13600KF/20 线程/31.82GB）。`panelhost` 修复了非阻塞监听 accept 继承 `WouldBlock` 导致连接早到关闭的真实缺陷（commit `20b7703`），随后在新 broker 二进制上重跑 T-02 8/8、T-03 6/6（含 MCP 真实控件、复制剪贴板、Escape 焦点返还、挂起防过期与关窗不复活）与 T-05 5/5 全绿。剩余：T-04 真实 WinForms/Notepad 硬件宿主四阶段与 T-06 解锁联合用例（跨宿主同一窗口逐条比对、可见窗 `draw_ms`、双宿主并发冷触发）需 Windows 非锁屏且无其他 Agent AV 测试抢前台的窗口；已布设单进程礼貌调度器等待机器编译/测试静默后自动执行。
- stage: work · PLAN-087 r2 · outcome: external-state blocked on locked Windows session (T-01/T-02/T-03/T-05 done; T-04 native green, host pending unlock; T-06 non-TSF 8/8 green, TSF/joint pending unlock) · 接续说明：当前 Windows 前台持续为 `LockApp.exe`（Windows 默认锁屏界面），真实 TSF 硬件 `Ctrl+Shift+L` 在锁屏无法进入宿主前台。AutoInput `main` 已提交至 `7e72094`（含 PLAN-028 T-02 勾选、`lookup_bridge`、A/B 各 ≤10s 宿主用例 `run-quick-lookup.ps1`/`host-acceptance.ps1`、自报键鼠计数供外来注入差值核验）；Reader 分支 `codex/plan-087-reader` HEAD `123a3fc`（5/5 两轮独立运行全绿）；AutoOS worktree 已含 broker accept `set_nonblocking(false)` 修复与 `verify_quick_lookup_release.py`（8/8）。已启动单实例后台清洁运行器 `python -u D:/autostack/plan-artifacts/plan-087/clean_input_runner.py`（被动 LL 钩子零外来键鼠混入差值校验、逐用例断点、保留全部尝试历史），在会话解锁且 10s 无外来注入时自动执行 T-04 四用例与 T-06 联合宿主/跨宿主用例并写 `docs/plans/evidence/087/t04-host-verification.json`、`t06-joint-host-verification.json`、`t06-joint-live-verification.json` 及完成标记。若恢复目标时后台运行器已退出，先确认无同名 Python 在跑再重跑该单实例脚本即可。
- stage: work · PLAN-087 r2 · outcome: external foreground blocked after user resumed（锁屏解除但 OS 前台被其他 agent 无响应窗口持续占用） · 用户解锁后实测：当前 OS 前台窗口为其他测试任务（`plan-036/zc/probe5.py` 派生的 `auto-ui-tool-baseline-865b8c97b.exe`）的无响应窗口（`IsHungAppWindow=True`、`WM_NULL` 超时、窗口进程单核满负荷忙转），并存在下游 LL 钩子吞注入键现象（三层插桩：LL 钩子可见事件而线程 `WH_KEYBOARD`/`WH_GETMESSAGE`/`WndProc` 均为 0，连无害 F24 也不入队列）；`SetForegroundWindow` 亦因前台切换目标/来源线程无响应而阻塞。按测试纪律未杀任何其他 agent 进程。临时 `tkd_entry`/`pk_lookup_entry` 调试日志已清除并重新显式预构建通过原生 8 例（`failures=0`，见 [t04-native-verification.json](evidence/087/t04-native-verification.json) 与 [external-foreground-blocker.json](evidence/087/external-foreground-blocker.json)）。AutoInput `main` HEAD `7e72094`（另见随后的日志清理提交）。恢复条件：该外部基线窗口退出或恢复响应、桌面可稳定获得前台且注入键能进入目标线程队列后，重跑 T-04 四个独立 ≤10s 宿主用例与 T-06 联合验收（脚本 `run-quick-lookup.ps1` / `verify_quick_lookup_joint_live.py` 已就绪）。
