---
plan_id: PLAN-081
status: execution_done
feature_name: AutoGet 系统下载架构与 HTTP CLI 首版
author: [Codex]
created_at: 2026-11-27
updated_at: 2026-11-27
plan_revision: 2
current_step: 3
total_steps: 5
supersedes_spec_components: []
new_spec_components: [docs/specs/apps/auto-get-cli.md]
touched_goals: []
---

# PLAN-081 · AutoGet 系统下载架构与 HTTP CLI 首版

## 0. 变更摘要

AutoGet（`auto-get`）是 AutoOS 的下载能力，桌面入口名为「下载」。本计划交付产品设计和可运行的 wget 式 HTTP(S) CLI。后续里程碑按系统服务、独立界面和两 App 接入、浏览器候选发现、协议引擎逐步立项，各自拥有交付证据。

## 1. 目标

- 首版从命令行下载一个 HTTP(S) URL 到本地，流式写入，支持 `-O`，可用退出码判断成功，失败时保护原文件。
- 设计可复用的底层下载库、持久任务服务、独立下载界面和嵌入式 FeaturePack。定清任务与输出的所有权、协议识别、并行与续传、浏览器交接和跨 App 集成。
- 目标产品覆盖 HTTP(S) 文件、BitTorrent、HLS/DASH 点播，按来源选择引擎。首版把各种普通文件格式当作字节流。队列、断点续传、单文件分片、嗅探和其他协议进入后续实施里程碑。

## 2. 架构方案

| 层 | 所有者与依赖 | 边界 |
|---|---|---|
| 底层传输 | AutoLang `a2r_std::http` 处理 HTTP 请求、流与单次文件传输，AutoGet `download-core` 包装下载请求、目标发布和错误 | MVP 的库和 CLI 同一 Cargo 包，分别导出 `download_core` 和 `auto-get`。内核提供传输，产品库管理文件语义，未来按实际接入抽协议适配器 |
| 任务服务 | AutoGet `downloads-service`，单用户 loopback、单实例、SQLite | 拥有所有任务 ID、队列、状态、checkpoint、路径策略、恢复、授权与用户偏好。协议 worker 不直接暴露给 App |
| 独立应用 | AutoGet 产品仓，桌面显示「下载 / Downloads」 | 粘贴链接或选择文件、查看全局任务、暂停/继续/取消/重试、打开已完成文件或目录。列表和进度复用包组件，交互采用 AutoOS 自有样式 |
| FeaturePack | AutoGet `downloads-fpack`，接口 `downloads.fpack/1`，拟定 UI 包 `downloadsfp` | 构建时路径依赖。导出 `FpDownloadButton`、`FpDownloadProgress`、`FpDownloadList`，服务通过消费方 App 后端代理 |
| AutoOS 与 AutoUI | AutoOS 持有 manifest、policy 签发和组合验收。AutoUI 提供桌面 ensure、健康检查与凭据投递 | 对齐 Notes 的发现、启动和双应用验收。AutoGet 拥有下载数据和 policy 语义 |

本计划主改面为 AutoOS，实施树拟定 `D:/autostack/.wt/os-081/auto-os`，分支 `codex/os-081-dev`。无可用产品 clone 时，首版代码放 `tools/auto-get/`，App 进入独立仓阶段时迁入 `D:/autostack/auto-get`，由当期子计划交付和登记。CLI 暂无 `pac.at`、桌面注册和端口。

## 3. 技术栈

- 首版采用 Rust Cargo 独立 workspace，依赖 AutoLang `a2r-std` 的 `transfer_download` 与 `transfer_wait_typed`。`url` 解析 HTTP(S)，`tempfile` 用于同目录暂存与不覆盖发布。Cargo 使用真实兄弟检出，构建前按 `AUTO_LANG_ROOT`、组内兄弟和主检出顺序确认来源。当前靶标为 Windows，测试入口使用 Python 标准库回环服务器。
- 后续 UI/服务沿 AutoOS 适用的 Auto/AutoUI 双轨，产品后端用需求阶段已验的 Auto 语言前门。核心桥接必须通过所选 SDK 在实际后台运行验证。服务立项首个门检查实际传输、取消、进度、重启恢复，发现底层缺口交相应所有者。
- 先复用 HTTP 核心。BitTorrent 选 aria2 作为首个候选 worker，HLS/DASH 选 FFmpeg 作为首个点播处理候选。进入实施前验证协议覆盖、许可证与二进制来源、生命周期、续传/取消和 Windows 打包。平台站点解析器留作独立适配。

## 4. 需求分析与背景调查

| 来源 | 查证结果和采用理由 |
|---|---|
| [XDM 项目说明](https://github.com/subhra74/xdm#features) | 官方列出多连接分片、队列、暂停/恢复、浏览器接管、torrent 与视频抓取。AutoGet 将单任务分片、多个任务并行、发现候选拆成三个可独立验收的能力 |
| [HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html#name-range-requests) / [Content-Disposition](https://www.rfc-editor.org/rfc/rfc6266.html) | 续传按 Range、强验证器、206/200/416 行为校验，服务器建议文件名只可作为候选。CLI 先采用原始 URL 路径名，避免重定向或头部任意决定目标 |
| [Chrome Downloads](https://developer.chrome.com/docs/extensions/reference/api/downloads) / [Web Request](https://developer.chrome.com/docs/extensions/reference/api/webRequest) / [Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging) | 下载事件与网络观察是两个权限面。本机桥只向服务提交候选，浏览器权限按站点授权 |
| [aria2 手册](https://aria2.github.io/manual/en/html/aria2c.html) / [BitTorrent BEP 3](https://www.bittorrent.org/beps/bep_0003.html) | aria2 暴露 torrent 添加与状态控制，适配层保存 AutoGet task ID 与 worker ID 对应关系，处理元数据、多文件输出和做种设置 |
| [HLS RFC 8216](https://www.rfc-editor.org/rfc/rfc8216.html) / [FFmpeg 格式](https://ffmpeg.org/ffmpeg-formats.html) | 点播 manifest、分片和音视频轨需要独立的阶段和结果。流媒体阶段先支持非 DRM 点播，轨道选择与合并单独验收 |
| [Notes 契约](../specs/communication/featurepack-v0.md) / [AutoUI daemon 宿主](../../../auto-ui/docs/specs/runtime/featurepack-daemon-hosting.md) | 已有构建时固定的 UI 包、健康版本门、受管凭据、独立宿主进程注入和跨进程 ensure。采用同一托管路径，具体对象范围由下载服务定义 |
| [AutoLang HTTP 传输](../../../auto-lang/docs/specs/stdlib/design/http-file-transfer.md) 与 `crates/a2r-std/src/http/transfer.rs` | 版本 `8a61741ae` 中已实现增量、提交、预算和严格续传原语。现有 `on_exists:fail` 只在请求前检查，且收据接受普通 2xx。首版在隔离暂存后检查 200，再以不覆盖操作发布，覆盖竞态与异常 206 |

背景基线 AutoOS `985e7c6`、Notes `2b47583`、Reader `ded1287`。截至起草，本地无 `D:/autostack/auto-get`，HTTPS 访问预期远端返回 Repository not found，SSH 代理失败，产品仓的实际可访问性留给后续立项。现有 AutoOS 主检出含其他文档 WIP，保留原状。用户已授权本计划调查、设计及 HTTP CLI 首版实现。服务、独立界面、浏览器扩展和各 App 改动的里程碑记录为设计路线。

## 5. 详细设计

### 5.1 首版 CLI 与库

- `auto-get URL [-O FILE]`，`-O FILE` 也可在 URL 前，`--help` 输出用法。URL 必须是有主机、无内嵌凭据的 HTTP(S)，去除 fragment。默认取原 URL 的最后一个路径段，根路径或目录形式用 `index.html`。仅从路径段解码一次，拒绝路径分隔符、控制字符、Windows 设备名与有歧义的结尾。遇到无效默认名时提示 `-O`。显式路径由本地调用者指定，父目录必须已存在。
- 对最终完整 `200` 响应，从 AutoLang 收据核实完成，并在同目标父目录完成不覆盖发布。HTTP 重定向沿共享客户端，目标名仍由输入 URL/`-O` 决定。成功输出路径及字节数，退出码 0。用法错误 2，下载、文件或响应错误 1，错误输出不含 URL 查询串。
- 私有暂存目录持有 payload。失败正常清理暂存，已有目标、目标竞争胜者和远端 206 产生的半体均保持正确，最终路径始终只出现完整文件。进程被强制终止时允许服务阶段再定义暂存回收；CLI 重跑可用新的暂存目录。
- 沿共享内核默认 1 GiB 单文件、10 分钟总时限、60 秒 idle 的支持面，实际默认以依赖版本为准。单独库函数支持输入已解析 URL 与输出路径，返回成功字节数或错误。CLI 无 daemon 依赖。

### 5.2 系统服务、队列和续传

- 任务记录包含 `task_id`、`owner_principal`、`request_id`、来源类型与引用、受管输出目标、状态、已写/总字节、版本、失败码和时间。提交按 `(principal, request_id)` 幂等，同键异参拒绝。对分页列表和操作回执保持稳定排序与可重读。
- 状态为 `queued → resolving → running → verifying → completed`，旁路 `paused`、`failed`、`canceled`，重启把未收口的活动任务转入恢复流程。服务使用任务版本拒绝过时进度或完成事件，提交点之后的迟到取消保留已完成结果。SQLite 记录与同卷暂存以任务 ID 关联。恢复对照 checkpoint、暂存与最终凭据，重放时确保一个可见结果。
- 调度区分全局活动任务数、每来源并发数、单任务的并行分片数。首个服务里程碑建议活动任务 4、每源 2、每任务 HTTP 连接 1。实测后调优。单文件分片后续启用，使用强 ETag、已知长度与可校验 206；各段先验证范围和表示身份，再进入文件合并。单连接流式作为正常能力档。
- 暂停等待写入收口，记录以任务为单位的临时文件、已持久字节、完整长度和强 ETag。续传以 `Range` + `If-Range` 请求。206 逐项对齐，200 或验证器变化转完整重下，416 仅在能证明当前文件完整时进入验证，否则重下或清晰失败。PLAN-727 的失败清理机制意味着跨重启保留有效前缀需先验证合适的 checkpoint API，不能只接入 legacy resume 并宣称支持。
- 任务入口拟定 `submit`、`get`、`list`、`pause`、`resume`、`cancel`、`retry`、`receipt`。v1 组件以分页和有界轮询读取状态，服务恢复后可凭任务 ID 重新连接。完成返回服务发布的文件引用。App 传建议名、受管目标能力与业务关联引用，服务生成真实目标路径。

### 5.3 UI、FeaturePack 与多 App

- 独立应用显示任务筛选、分组状态、进度/速度、来源和具名失败。默认列出用户的全局任务，任务级操作按管理主体授权。首次界面提供添加 URL、暂停/继续、取消/重试、查看完成文件。队列视图复用 `FpDownloadList`，组件接收任务快照和能力标记，发出用户操作事件，由宿主代理调用。
- AutoOS 将 App 与 daemon 登记，`GET /api/health` 校验 `downloads.fpack/1`。运行时沿 Notes 注入 URL 和受管 credential 到消费方后端子进程，UI 只调用该宿主的业务接口。端口待应用登记时按 17xxx 清单查重。授权由下载服务解释，按 `principal + operations + owner/app scope` 拒绝跨 App 查看、控制或选取任意本机路径。
- 首批宿主拟选 Reader（下载出版物资源，完成后显式导入）与 Explorer（提交 URL 和目标目录选择，完成后定位）。二者分别在独立产品仓实施。消费方自己拥有业务关联，例如 Reader 管书目，Explorer 管交互选项。联合验收覆盖两 App 同时提交、各自只见授权任务、桌面「下载」能管理同一任务、关闭消费窗口后任务继续、服务重启下状态可恢复。
- Reader 的 `pac.at` 已声明 `daemon: "015-notes"`。AutoUI `882df947` 的 `crates/auto-ui-runtime/src/ui/session.rs` 将该字段解析为单个 `Option<String>`，启动只消费一个声明。让 Reader 同时使用 Notes 和 Downloads 之前，先由 AutoUI 立项支持多个 daemon 依赖，验收各自 health 与凭据投递、原单依赖兼容、任一服务拒绝时的具名诊断。Explorer 可先走单依赖完成首个宿主场景。

### 5.4 嗅探与协议扩展

- 先做明确用户交接，包含粘贴链接、页面选中后提交、受许可的浏览器下载事件。浏览器收到服务接管回执后才取消原任务，并按浏览器许可、剪贴板来源和站点范围启用。默认保留原浏览器任务的处理路径，拒绝或无服务时原任务继续。
- 智能嗅探用小范围的 URL、MIME、`Content-Disposition`、manifest 结构分类和可选站点规则产出候选，携带来源和类型置信依据。候选去重，用户确认后才创建任务。禁止采集全局 cookie，已有会话的资源由显式的最小权限交接方案另案验证。后续检查路由及重定向的目标与授权，远端内容只可建议安全文件名。
- 协议适配以 `resolve/start/checkpoint/stop/recover` 为边界，返回统一进度/终态和类型专属 artifact。HTTP 与多任务并发先成熟，BitTorrent 支持 magnet/`.torrent`、选文件、hash 校验与做种策略，HLS/DASH 支持可公开访问的点播、音视频轨原语言/清晰度与合并。直播、跨站解析、认证上下文和 DRM 分别按可交付性立项。BitTorrent 与媒体可在并发服务稳定后独立验证，不共享临时文件格式。

| 后续里程碑 | 主责 | 产品验收 |
|---|---|---|
| HTTP 后台队列与续传 | AutoGet | 并行下载达到调度上限，暂停和重启恢复后字节匹配，验证器变化无混拼 |
| 下载中心与两个 App 接入 | AutoGet、Explorer、Reader、AutoOS，Reader 之前由 AutoUI 完成多 daemon | 真实桌面冷启动，独立窗口与嵌入视图管理同一任务，复验 Reader 的 Notes 功能 |
| HTTP 单文件并行分片 | AutoGet | 同版本合法范围重组正确，范围失配回退到单连接，结果逐字节一致 |
| 浏览器智能发现与交接 | AutoGet、浏览器扩展 | 同一资源只出现一个候选、用户能确认、拒绝交接时浏览器可继续下载 |
| BitTorrent 与点播视频 | AutoGet | 两个适配器分别立项。torrent 完成 piece 校验和多文件安全发布，HLS/DASH 完成轨道选择、分片验证和合并播放 |

### 规范增量

| delta_id | 动作 | 目标 | 前后规则与理由 | 验收 |
|---|---|---|---|---|
| SD-01 | add | `docs/specs/apps/auto-get-cli.md` | 记录已验证的 CLI 输入、输出、发布、退出和支持范围。未来路线留在计划，避免把提案当成现行功能 | AC-01–03 |

## 6. 测试设计

先显式 Cargo build，随后测试只用预构建 CLI 和本机回环夹具。每个新增用例包含自身初始化和清理的耗时，目标不超过 10 秒。Windows 下对真实文件做字节断言。

| 用例 | 入口与判定 |
|---|---|
| C-01 | 默认 URL 文件名、Unicode `-O`、重定向与 200 chunked/二进制字节；输出路径、文件内容和字节数一致 |
| C-02 | 404、未请求的 206、截断的 Content-Length；退出 1、最终目标不存在、正常清理暂存 |
| C-03 | 目标预存在、下载中途竞争创建目标；既有字节不变，出口非零，正常清理暂存 |
| C-04 | 无 URL、`file:`、URL 凭据、危险默认名、`--help`；可归类退出，拒绝输入不发请求 |
| C-05 | 本机证书校验严格。验证 HTTPS 无效证书被拒；正向以本机通过信任的 TLS 或公开 HTTPS 下载比对固定内容，人工证据单列 |

后续服务层另验两个宿主冷启仅一个服务、权限拒绝零任务、重启动前缀一致性、落盘中断不发布、来源限流、捕获交接失败不取消浏览器，以及各协议 fixture 的真实输出。首版无服务进程。

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | 阅读本计划能得出四层所有权、Notes 接线路径、真实 App 首批场景与协议阶段 |
| AC-02 | work | 以独立入口构建 CLI，C-01、C-04 验证下载、命名、退出及帮助，C-05 验证 HTTPS |
| AC-03 | work | C-02、C-03 区分完整文件、异常响应与目标竞争，验证失败清理及无覆盖 |
| AC-04 | review | 在同一实施树复验 work 提交和 SD-01；确认未把设计路线当成现行行为 |
| AC-05 | merge | 审核通过后沉淀 CLI Spec、按规约合入归档，产品 App 立项另编号 |

## 8. 执行步骤

有当前会话 TODO 工具时先登记任务 ID，工作证据按同一实施树记录。

- [x] T-01 冻结设计和内核基线
  - owner_stage: work。记录来源与版本，建立实施树和真实依赖检出。AC-01。
- [x] T-02 实现下载库与 CLI
  - owner_stage: work。新增 `tools/auto-get/Cargo.toml`、`src/lib.rs`、`src/main.rs`、紧邻 README 及 Cargo 锁文件。显式构建 `cargo build --locked --manifest-path tools/auto-get/Cargo.toml`。AC-02、AC-03。
- [x] T-03 跑真实下载验收
  - owner_stage: work。新增 `tools/auto-get/tests/test_cli.py`，只执行已构建二进制；捕获测试耗时和构建身份，提交实现。AC-02、AC-03。
- [ ] T-04 复审首版
  - owner_stage: review。独立复核依赖版本、AC-01–03、证据与 SD-01。AC-04。
- [ ] T-05 合入与归档
  - owner_stage: merge。按审结提交和 Spec 正文落地，依据 worktree guard 归档和清理。AC-05。

## 9. 复审记录

- 2026-11-27 · stage new · PLAN-081 r1 · pass · next work · T-01–03 已授权。T-04–05 保留标准交付阶段。
- 2026-11-27 · PLAN-081 r2 · 证实现行宿主为单 daemon，明确 Reader 前置和后续产品验收。首版任务与 AC 不变。
- 2026-11-27 · stage work · PLAN-081 r2 · pass · next review（T-04）。实施树 `D:/autostack/.wt/os-081/auto-os`，分支 `codex/os-081-dev`，base `29dbd27`，code `2ee507199a4f0e140f3529f1c1d783187822fdfc`。AutoLang `8a61741ae6bea798a92121b63bdbf790eaf76a64` 为同组 sparse detached 真实检出。Notes 契约 SHA256 `7ac3a83b868bef11a24d91861fc5a7752591aa35c2e649599f631310743dab4e`。

| 验证入口 | 结果与耗时 |
|---|---|
| T-01 / AC-01 | §2–5 基于 Notes 产品契约、宿主实现和官方协议完成。后续交付边界明确 |
| T-02 / AC-02 | `cargo build --offline --locked --manifest-path tools/auto-get/Cargo.toml` Windows MSVC dev，首次构建 51.244 秒，退出 0。Rust 1.98.0，exe SHA256 `4688b0ebe2cee90c10373a6dc24fdde93d400b456b42c726787741d3e396f8f7` |
| T-03 / AC-02–03 | `python tools/auto-get/tests/test_cli.py tools/auto-get/target/debug/auto-get.exe -v --durations 0`，Python 3.14.2，7/7，0.512 秒，测试复用预编译 CLI。第一次夹具长连接在 Windows 打印断开栈，第二次显式关闭连接后输出清洁，断言一致 |
| T-03 / AC-02 | C-05 本地自签 TLS 拒绝且无目标文件，0.078 秒。公开可信 HTTPS 取得 3,215 字节，与独立 PowerShell GET 的 SHA256 `a8660fa4f47bd5e3db1cd5d5baad983d8b6f3f1e8a1a04b8552f3c2ce8f33c18` 一致，1.825 秒。手工 TLS 夹具单列于 `D:/autostack/plan-artifacts/plan-081/auto-os-auto-get` |
| 其他 | `cargo fmt --check` 与暂存区 `git diff --cached --check` 通过。未触发 auto-lang 测试组，服务和桌面代码未进入本次实现 |

各新增 CLI 用例耗时（含用例内初始化和清理）。C-01 默认名与重定向 0.046 秒、Unicode 与 chunked 0.072 秒、编码名与目录 URL 0.142 秒。C-02 异常响应及截断 0.093 秒。C-03 既有文件 0.031 秒、竞争写入 0.064 秒。C-04 用法与拒绝 0.064 秒。C-05 手工用例见表。

## 10. 待澄清事项

- 首版无待确认产品决策。服务阶段核验现行 Auto 运行时传输 checkpoint 接口及端口登记。Reader 接入依赖 AutoUI 多 daemon 交付。App 立项时核验独立远端与实际消费者仓。
