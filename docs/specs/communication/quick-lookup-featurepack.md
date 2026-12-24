# 系统级快查 FeaturePack 与选区桥接

状态为 active，由 AutoOS PLAN-087 交付。

上游词典服务、共享面板组件与离线发行包归 AutoLookup（PLAN-001，已归档交付）；系统代理、严格对端核验、独立安装、跨进程面板宿主与生命周期归 AutoOS；Windows TSF 入口桥归 AutoInput（PLAN-028 T-02/T-03 切片）；Reader 选区桥归 AutoReader（READER-022）。本规范记录跨仓已交付接口与接线合同。

## 1. 上游发布件与资源身份绑定

- 上游源码基线：AutoLookup `dd30e84`（`D:/autostack/auto-lookup` main，PLAN-001 delivered）。
- 发布目录：`build/release-bundle/`（总字节 `114,481,206`，约 109.18 MB），内含 `bundle-manifest.json` 逐文件 SHA-256 清单与 `licenses/` 下三份再分发署名：`ECDICT-LICENSE.txt`、`UNICODE-LICENSE-V3.txt`、`THIRD-PARTY-NOTICES.txt`（均存在且非空）。
- 关键文件与词典版本身份：

| 文件 | SHA-256 / 版本 |
|---|---|
| `auto-lookup-service.exe` | SHA-256 `2e96c9592f4e51e05fc642ac59ebae8d765d8043a1d8520e9418128311b64a3b` |
| `data/en-zh.sqlite` | SHA-256 `d329db538a15c34da50bec3aee6031e0458ef1d935eb197b186bf13f03b01a59`；版本 `2026.11.02-39cfb96` |
| `data/zh-reference.sqlite` | SHA-256 `598b1347a09a036f0bd8d686f6d3ef942817413f73a1a677458ff6d12a58d214`；版本 `18.0.0+2026.12.24+0.1.0+2026.12.24` |

- 安装器 `scripts/lookup_install.py` 将 `bundle` 原样复制进 `<install_root>/bundle` 后再次核对全量 SHA，并把 broker 二进制复制到 `<install_root>/bin/ql-broker.exe`。`ql-broker verify-install --install <install.json>` 重新核验全部哈希。安装不修改上游仓内容，不依赖网络。

## 2. 服务接口 `quick-lookup.fpack/1`

- 监听：仅 IPv4 回环 `127.0.0.1:<port>`。`GET /api/health` 返回 `{"status":"ok","interface":"quick-lookup.fpack/1"}`。
- 端点（均为 `POST`，JSON 请求体）：
  - `/api/fp/v1/capabilities`：`{cred, version}`。
  - `/api/fp/v1/lookup`：`{cred, version, request_id, source, text}`。`source` 为 `en-zh` 或 `zh-reference`（broker/面板未显式给 `source` 时按文本 `preferred_source` 选源：含汉字用 `zh-reference`，英文用 `en-zh`）。
- 响应 JSON 对象（可能以 JSON 字符串二次编码传输，broker 与测试均解包至对象）字段：`version`、`request_id`、`status`、`principal`、`items[]`。
- `items[]` 每项字段：`entry_id`、`category`、`headword`、`pos`、`gloss`、`codepoint`、`reading`、`variants`、`sentence`、`lemma_tag`、嵌套 `source: {source_id, resource_id, resource_version, locator}`。
- 服务 `status` 闭集：`ok`、`not_found`、`unauthorized`、`version_mismatch`、`invalid_input`、`source_unavailable`、`timeout`。
  - 未命中为 `status == "not_found"` 且 `items == []`；空白/超长（>512 UTF-8 字节）为 `invalid_input`；`zh-reference` 数据文件缺失时该源为 `source_unavailable` 而另一源 `en-zh` 仍 `ok`（故障隔离与恢复实测）。未命中、输入无效、数据不可用、超时四者互不混淆。
  - broker 对端核验失败时输出**自有**状态 `peer_unverified`（进程退出码 3、面板意图不启动或错误提示、`items: []`），该状态只由 broker 产生，不冒充上游服务响应状态。
- 限额与守卫：
  - `text` 非空且非全空白（含全角空格等 Unicode 空白），UTF-8 ≤512 字节；`lookup` 结果最多返回 10 项；单次单来源请求。
  - 缺少 `cred` 字段的请求体反序列化失败，返回 HTTP 400（无 `items`）；`cred: ""`、错误 `cred` 或无 `lookup` 操作权限返回 `status="unauthorized"`、`items=[]`；`version` 不符返回 `version_mismatch`。
  - `source` 与 `operations` 由 policy 条目授权：`lookup-en-only` 查 `zh-reference` 为 `unauthorized`；`lookup-cap-only` 查 `lookup` 为 `unauthorized`。

## 3. 授权策略、principal 绑定与凭据边界

- `policy_path` 文件格式（UTF-8 **无 BOM** JSON）：
  `{"entries":[{"cred":"<hex>","principal":"<name>","operations":["capabilities","lookup"],"sources":["en-zh","zh-reference"]}]}`。
- 服务每次请求**实时重读** policy 文件：修改 `sources` 或删除条目立即生效，无需重启服务（已验证零重启撤权与恢复）。
- `principal` 完全由 `cred` 在 policy 中命中的条目决定；请求体携带伪造 `principal` 字段会被忽略，响应仍返回真实绑定 principal（例如用 `auto-reader` 的 `cred` 伪造 `principal: "auto-input"`，响应 `principal == "auto-reader"`）。
- 默认策略主体：`auto-input`（对应 Windows AutoInput TSF 桥）、`auto-reader`（对应 Reader）。测试安装用 `--with-test-principals` 额外签发 `lookup-en-only`、`lookup-cap-only` 供负向测试；生产安装不带测试主体。
- `ql-broker` 按调用方 principal 名称实时查 policy 取 `cred`，仅在内存与发往已核验服务的请求体中使用，随后立即丢弃字符串句柄；凭据不进入面板 widget、不进入页面 JS、不写入日志。消费方 App 与页面只向 broker/后端提供查询选区文本。
- `apps.manifest` 的 `auto-lookup` 条目声明 `daemon.health_interface: "quick-lookup.fpack/1"`、`daemon.strict_identity: true`、`instance_key: "quick-lookup:default"` 与 `host.consumer_credentials`：注册 ID `auto-input` → principal `auto-input`（env `AUTO_LOOKUP_FP_CRED`），`018-book-reader` → principal `auto-reader`（env `AUTO_LOOKUP_FP_CRED`）。`lookup_install.py` 同时生成每安装专属 `apps-manifest-root/apps.manifest`，将 `repo`/`bin`/`env`/`consumer_credentials.path` 重写为该安装的实际路径与 policy。

## 4. `install.json`、发现顺序与双托管模式

`install.json`（UTF-8 无 BOM）关键字段：`schema`、`interface_version`、`port`、`service_exe`、`service_sha256`、`data_dir`、`policy_path`、`state_dir`、`bundle_root`、`data_sha256`、`resource_versions`、`resource_ids`、`lookupfp_dir`、`lookupfp_panel_sha256`、`window_title`（`AutoLookup 快查`）、`auto_exe`、`panel_mcp_port`、`panel_dir`、`broker_sha256`。

发现顺序：

1. **显式参数**：`ql-broker` 各子命令 `--install <path>`；桥接环境变量 `QL_LOOKUP_INSTALL` / `QL_BROKER_EXE`（Reader 后端 `ql_open` 与 AutoInput 桥 `ResolveLookupBridgeConfig` 均优先读这两个变量）。
2. **HKCU（AutoInput 独立发现）**：`HKCU\Software\AutoOS\QuickLookup` 下 `InstallJson`、`BrokerPath`（Notepad 宿主阶段已在清除 `QL_*` 环境变量下走此发现验证）。
3. **缺省**：`%APPDATA%\auto-lookup\install.json`，broker 缺省 `<install.json 所在目录>\bin\ql-broker.exe`。桥接不可读时返回具名错误（Reader `err_code`：`lookup_install_missing`、`broker_missing` 等）。

双托管身份规则（已实测）：

- 独立 broker 托管：跨进程排他锁 `state/service.lock`（`CreateFileW` share_mode=0）+ 锁内二次探测，保证并发冷启动只 spawn 一个服务进程（并发两实例 `spawned_count == 1`、PID 唯一）。
- AutoUI 桌面装配（`resolve_manifest_host_shared_for_app`）：AutoUI 先启动的受管实例带有 AutoUI 实例标记，消费方 `018-book-reader` 与 `auto-input` 分别解析出各自 `principal`（`verified=1`）且共享同一服务 PID，未知消费 App ID 返回 `INVALID|`。
- 若端口先由**不带 AutoUI 受管实例标记**的 broker `ensure` 占用，AutoUI `strict_identity` 会拒绝接管（报 `端口 <p> 缺少受管实例标记…占用者存活，未 spawn`）并保留占用者进程不杀；而 broker 侧对 AutoUI 已启动的受管实例核验映像与数据 SHA 后正常复用同一 PID。独立安装/桌面缺席路径使用 broker 发现链即可完整工作。

## 5. 对端身份核验与零文本递送

`ql-broker open` 在递送任何文本前执行：

1. 查询 `install.json` 端口：若端口**无监听**才调用 `ensure_service` 冷启动；若**已有监听**直接做 `verify_peer_identity`（不对已占用端点盲目 spawn 或先递送文本再检查）。
2. `verify_peer_identity` 序列：解析 TCP 扩展表确认恰一个非通配符回环监听 PID（排除 PID 0）→ 句柄内进程仍存活（`GetExitCodeProcess == STILL_ACTIVE`，不使用需要 `SYNCHRONIZE` 权限的 `WaitForSingleObject`）→ `QueryFullProcessImageNameW` 映像路径规范化后等于 `service_exe` → exe 文件 SHA-256（BCrypt CNG 硬件哈希，按 pid+创建时刻缓存）与 `service_sha256` 相等 → `/api/health` 的 `status=="ok"` 且 `interface=="quick-lookup.fpack/1"` → 健康检查后再查一次监听 PID 未变。`ensure_service` 冷启时另核对两个数据 SQLite 文件 SHA-256 与 `data_sha256`。
3. 任一步失败即返回 `peer_unverified`（exit 3，`items=[]`），正文从未发往该监听者；伪造同接口 `/api/health` 与伪造响应占端点时，伪服务收到 **0** 个 `/api/fp/v1/lookup` 请求，canary 文本零泄露，伪服务进程不被杀（V-02 / T-02 / T-06 实测）。
4. 正文传输通道：TSF 桥经匿名 stdin 管道写 UTF-8 并关管 EOF 给 `ql-broker open --caller auto-input --stdin`；Reader 后端经临时文件 `<state_dir>/ql-in/<req_id>.txt` 传 `--in`（broker 读取后立即删除临时文件）。正文**绝不上进程 argv、环境变量或日志**；stdout/stderr 不转发正文。

## 6. 快捷键、只读选区与消费入口

- 全局一致快捷键：**`Ctrl+Shift+L`**（`0x4C`，Ctrl+Shift 无 Alt/Win，非 repeat、非 IME 组合中）。与 F1 语音、F2 分词、F3 表情、F4 AI、F5 符号、`Ctrl+Shift+Insert` 等无冲突；不用 `Ctrl+Alt` 避免 AltGr 误伤。
- AutoInput TSF：
  - `kLookupKeyId = {b7c3e91a-6f2d-4a85-9e41-3d8c5a70f2b6}`，`AdviseKeyEventSink` 调 `PreserveKey`（`Unadvise` 对称 `UnpreserveKey`）。`OnPreservedKey`、`OnTestKeyDown`、`OnKeyDown` 三路一致走 `LookupKey`；组合态、`ES_PASSWORD`/`TS_ATTR_PASSWORD`、受限/禁用/只读目标、非激活视图拒绝。
  - TSF 只读 `TF_ES_READ` 锁内最多 4×512 码元块读取选区，无流回退 classic `EM_GETSEL`/`ReadClassicTextSlice`；UTF-16→UTF-8 严格转换（未配对代理项拒绝），≤512B 本地闸，200ms 突发去重。
  - 启动在 `_beginthreadex` 后台 worker 中 `CreateProcessW` broker（`CREATE_NO_WINDOW`，stdin 写管道，stdout/stderr 到 NUL），输入法主线程不阻塞。预编译与运行日志仅记录状态与字节数，不记录正文。
- Reader（`POST /api/ql/open` 与 `engine-adapter.js`）：
  - 后端 `caller` 硬编码字面量 `"auto-reader"`（不接受浏览器传 `caller`）。入参 `text, req_id, origin_hwnd, source, t0_ms`；`req_id` 限 1..=64 位 `[A-Za-z0-9_-]`，非数字或超长返回 `invalid_request_id`；外层空白 trim 后为空返回 `empty_selection`；>512B 返回 `text_too_long`。这些拒绝均**零写盘、零 spawn**。成功返回 `{ok:true, err_code:"", req_id}`（不回显查询正文，不含 cred）。`source` 仅透传 `en-zh`/`zh-reference`，`origin_hwnd`/`t0_ms` 仅纯数字透传。
  - 前端 `engine-adapter.js` 读取**实时 DOM 选区**（`doc.getSelection().toString()`，独立于 `q.length < 2` 时 skip 的 canonical locator 链）：
    1. 选区浮条新增 `data-sb-act="lookup"`「快查」按钮；
    2. 单字或 `mapped.skip` / 映射失败选区显示独立快查气泡 `[data-ql-bubble]`（不强行生成 canonical 标注）；
    3. `window` 与各 section `doc` 监听 `keydown` `Ctrl+Shift+L`（守卫 `keyTargetIsInput`、`isComposing`、`repeat`、`altKey`、`metaKey`）。
  - 外层空白选区在前端直接置 `window.__readerLookup.lastResult = {ok:false, err_code:'empty_selection', skipped_network:true}` 并返回，**零网络请求**；非空选区 `POST /api/ql/open`（携带 `t0_ms` epoch ms），不读取或存储任何 `cred`。`window.__readerLookup` 只暴露 `lastResult`/`inflight` 供测试观测。
  - `pac.at` 保持 `daemon: "015-notes"` 与既有 Notes 代理不变；后端通过 `rust_sidecar` 模块 `ql_bridge`（纯 `std`+`serde_json`，零新增外部 crate）完成临时文件写入与 `CREATE_NO_WINDOW` detached 启动，stdio 全重定向到 null。选区批注与 Notes 捕获链（`locator_select → /api/reader/locator → /api/fp/note/capture`）实测可用。
- Reader 双轨：Vue 轨（Vite 构建前端 `StaticUI` 阅读页）与 VM 后继原生轨 AV（WebView2 `native-host.html` doc-surface）。工具链 `auto run -r vm` 与 `auto.exe service --server vm` 已退役（退出码 2，`ace.ui/vm-retired: use -r av on Windows` / `ace.service/vm-retired`），正式第二轨为 `-r av` / AV WebView2。

## 7. 共享面板宿主与生命周期

- 原生 Rust 代理 `ql-broker` 子命令：`ensure`、`lookup`、`capabilities`、`open`、`panel-host`、`panel-state`、`panel-close`、`verify-install`。`ql-broker` 用 Cargo `[workspace]` 独立构建且零外部 crate 依赖。
- `panel-host`：
  - 每安装终身独占锁 `panel-host.lifetime.lock`，重复实例立即退出；每 TCP 连接独立线程处理控制请求（慢请求不阻塞状态读取）。
  - 关窗即进入关闭态（`g.closing = true`，随后 `sh.shutdown` 置位）：`/health` 返回 `accepting`（关闭中/`shutdown` 时为 `false`），broker `panel_host_alive` 只复用 `accepting == true` 的宿主；`/intent` 在关闭中/`shutdown` 时返回 HTTP 409 `status="closing"` 拒绝；`ql-broker open` 在 `panel-spawn.lock` 保护下、spawn 新宿主前先等待旧宿主释放 `panel-host.lifetime.lock`（≤8s，OS 在旧进程退出时释放），并在遇到 `closing` 竞态/传输早断时对全新宿主自动重试一次（消除快速关窗后立即重开时复用垂死宿主或新旧宿主撞终身锁导致意图丢失的竞态）。
  - **被 accept 连接必须 `set_nonblocking(false)`**：监听 socket 为非阻塞轮询（15ms sleep），Windows 上非阻塞继承会使连接线程在客户端数据到达前 `read` 得到 `WouldBlock` 直接断连（本计划实测并修复，修复后外部 `urllib` 连续请求与 30 次热查实测稳定返回 200）。
  - 在 `<state_dir>/panel-app/` 生成 `pac.at`（`dep lookupfp` 绝对路径指向 `install.lookupfp_dir`，并校验 `fp_lookup_panel.at` 的 SHA-256 与 `install.lookupfp_panel_sha256` 一致；AV 下不创建 junction/symlink），原样挂载上游 `FpLookupPanel` 组件与内嵌 widget `app.at`，拉起 `auto.exe run -r av` 原生 Iced 窗口（窗口标题 `AutoLookup 快查`）。
  - 控制接口均校验随机 48hex token（存于 `<state_dir>/panel-host.json`，并写入本地 widget 配置的 `<state_dir>/panel-app/src/front/panel_config.at` 供控件回调鉴权）：`/intent`（接收 `caller,text,origin_hwnd,source,t0_ms` 并实时校验 policy 权限）、`/state`（供 widget 35ms 轮询同步，记录 `serve_ms` 并触发 `serve` 统计）、`/observe`（测试只读观测，不干扰 `serve_ms` 统计）、`/ui`（本地控件回调 `QueryEdit`/`SubmitLookup`/`SelectSource`/`CopyText`/`ClosePanel`/`drawn`）、`/health`。
  - 查询在原生 Rust 工作线程执行：`ensure_service` → 按当前 `caller` 实时取 policy `cred` → 调 `/api/fp/v1/lookup` → 仅当 `panel_open && generation == req_gen && source == req_source` 时应用结果；旧代次迟到结果直接丢弃，关窗后结果不复活窗口（T-03 挂起服务法实测）。跨多次调用复用**同一**面板窗口与同一服务实例。
  - 剪贴板用 Win32 `OpenClipboard(0)` + `CF_UNICODETEXT`（实测剪贴板文本与释义逐字一致）。
  - 关闭（`Escape` 或 `✕` 或 `panel-close`）清空会话（`query_text`/`items` 清空）、递增 `generation`/`close_seq`、关闭窗口并退出 `panel-host`；仅当原 `origin_hwnd` 仍有效且关闭前面板持有前台时把焦点交还 `origin_hwnd`（不抢用户已切换的新窗口），焦点证据写 `<state_dir>/last-focus.json`。
  - 显式空白文本 `/intent` 不启动服务查询（`lookup_state = invalid_input`，服务请求增量为 0），与未命中 `not_found` 分开。

## 8. 离线、网络与性能预算

- 离线契约：词典文件、索引与三份署名同包可查且哈希锁定；服务与面板无需外网；`netstat -p TCP` 下服务 PID 的非回环远程连接为 **0**。
- 性能目标硬件基线：13th Gen Intel(R) Core(TM) i5-13600KF（14 物理核 / 20 逻辑线程，31.82 GB RAM），Windows 11（10.0.26300）。
- T-01 依据发布件实测冻结的预算（预算不被后续测试放宽）：

| 指标 | 冻结预算 | 说明 |
|---|---|---|
| 冷服务 `ensure` | ≤2000 ms | broker 进程外墙钟含哈希/对端核验/spawn/健康就绪 |
| 热查 `serve_ms` p95（30 样本） | ≤250 ms | 从 `t0_ms`（快捷键/调用方触发时刻）到结果可供读取（widget `/state` 轮询取到已定版结果态的统计口径） |
| 面板窗口冷开 | ≤10 s | `open` 冷启动到原生窗口 hwnd 就绪 |

- 最终实测（全部在共享桌面会话上真实运行，逐例 ≤10s 门均通过；测试体零 cargo/rustc/cl/csc 编译）：

| 验收面 | 证据文件 | 用例通过 | 关键实测值 | 预算对照 |
|---|---|---|---|---|
| T-01 冻结基线 | `t01-measurements.json` | — | 冷 `ensure` 227ms；热查 `serve_ms` p50/p95 76/93ms；面板冷开窗口就绪范围 [1782, 7382] | 三项冻结预算由此产生 |
| T-02 托管与授权（8 例） | `t02-t03-verification.json` | 8/8 | 单例 `1.7, 0.328, 0.483, 0.144…`s；并发冷启 `spawned_count` 见 `t02_concurrent_cold_single` | 全部 ≤10s |
| T-03 共享面板（6 例） | `t02-t03-verification.json` | 6/6 | MCP 控件/复制/Escape 焦点返还/挂起防过期/关窗不复活；冷面板准备 1.8678s | 全部 ≤10s |
| T-04 TSF 原生契约（8 组） | `t04-native-verification.json` | 8/8 组 | `autoime_fixture` `failures=0`；单组最大 272.2ms；增量构建 2.766s；DLL SHA-256 与宿主同源 | 每组 ≤10s；用例体零编译 |
| T-04 真实宿主（4 例） | `t04-host-verification.json` | 4/4 | WinFormsA 3.391s、WinFormsB 7.391s、NotepadA 4.5s、NotepadB 4.906s（每例含宿主启停/选区/断言/清理；外部面板阶段墙钟 `phase_wall_seconds` 最大 7.4302s） | 每例 ≤10s |
| T-05 Reader（5 例，另含两轮历史独立实测） | `t05-reader-verification.json`、`t05-reader-pre-lifecycle-fix-verification.json`、`t06-reader-repeat-verification.json` | 5/5 与 5/5 | 首轮单例 `0.348, 0.389, 1.835, 1.153, 0.479`s；复跑最大 2.1845s。在修复后 broker `63dff541c826…` 上经编译静默门控（脚本 `COMPILE_OCCUPIED` 检查通过）实测 5/5；另保留修复前同 Reader 代码两轮独立 5/5 证据（`t05-reader-pre-lifecycle-fix-verification.json`、`t06-reader-repeat-verification.json`） | 每例 ≤10s；`test_body_compiles=false` |
| T-06 非 TSF 发布组合（8 例） | `t06-non-tsf-verification.json` | 8/8 | 并发冷启 142.83ms 单 PID（`spawned_count=1`）；杀后恢复 `ensure` [131.62, 126.69]ms、恢复查词 138.94ms；30 热查 `serve_ms` p50=30.0ms、p95=31.0ms（max 32.0ms） | 冷 ≤2000ms、热 p95 ≤250ms 均达标 |
| T-06 跨宿主与重入联合（5 例） | `t06-joint-live-verification.json` | 5/5 | `bank` 1.629s、古文 1.6402s、生僻字+Escape 2.4597s、并发冷启 1.4567s、30 热查 5.3102s（同例耗时均为用例外墙钟 `seconds`）；30 热查 `serve_ms` p50=78.0ms、p95=137.1ms（max 199.0ms）且渲染树快照含末次词头与出处 | 每例 ≤10s；`serve_ms` p95 ≤250ms 达标 |

- 指标口径与非阻断说明：T-01 冻结的热查指标是 `serve_ms`（widget 35ms 轮询 `/state` 取到已定版结果态）。共享面板 `app.at` 模板通过 `/state` 轮询同步视图，未发送 `/ui drawn` 字段，因此 `draw_ms` 记录数为 0（非预算项）；联合 `c6` 另以 MCP `autoui_snapshot` 核对渲染树（`AURA Snapshot v2 (rendered)`）确实包含末次词头与出处。
- 生命周期竞态修复说明：宿主 B 快速 Escape 关窗→立即重开暴露出旧 `panel-host` 关闭收尾窗口期被 `/health` 误报可复用、新旧宿主抢 `panel-host.lifetime.lock` 导致重开意图丢失的真实缺陷；已通过 `/health` `accepting` 门、spawn 前终身锁释放等待、`/intent` 关闭中 409 拒绝及 broker `open` 一次性重试根治，并在修复后 broker 上重跑 T-02/T-03/非 TSF/T-04/T-06 联合全部通过。期间外部会话 `WH_KEYBOARD_LL` 吞键与 `rustc` 负载风暴影响均记入 `docs/plans/DEBTS.md`（`OS-087-PHYSICAL-KEY-INJECTION-FILTER`）与 `t04-host-verification.json` `attempts`（含全部未通过/负载污染尝试记录，共 31 条保留尝试）。相关债务条目位于 `docs/plans/DEBTS.md`。
