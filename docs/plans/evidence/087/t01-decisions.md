# PLAN-087 T-01 真机入口与独立托管冻结记录

冻结日期：2026-12-24。上游消费基线：AutoLookup `D:/autostack/auto-lookup` main `dd30e84`（PLAN-001 archived delivered），发布包 `build/release-bundle/`（109.18 MB，`bundle-manifest.json` SHA-256 全量核对通过）。

## 1. 接口与字段 Schema（`quick-lookup.fpack/1`）

冻结事实源为 AutoLookup `docs/specs/quick-lookup-offline.md` §1（上游正式交付契约，不再是散文草案）：

- `GET /api/health` → HTTP 200 JSON `{ "status": "ok", "interface": "quick-lookup.fpack/1" }`（严格探活契约；允许至多一层字符串信封）。
- `POST /api/fp/v1/capabilities` 请求 `{ "cred": "<64hex>", "version": "quick-lookup.fpack/1" }`；响应 `{version, ok, status, principal, source_ids[], resource_ids[], resource_versions[], available[], diagnostics[]}`。
- `POST /api/fp/v1/lookup` 请求 `{ "cred", "version", "request_id", "source", "text" }`（注意上游正式字段名为 `text` 与 `version`，与 `quick-lookup-offline.md` 一致，而非 028 草案猜测的其它键）；响应：
  `{version, request_id, status, principal, items[]}`，每个 item 为 `{entry_id, category, headword, pos, gloss, codepoint, reading, variants, sentence, lemma_tag, source:{source_id, resource_id, resource_version, locator}}`。
- `category` 实测取值含 `"en-zh-entry"`、`"classical"`、`"hanzi"`（中文汉字条目的 category 由 AutoLookup 数据决定，调用方按字符串消费，不假定封闭英文 token）。
- `status` 闭集：`ok`（`items` 1..10 条）、`not_found`（`items: []`，与所有错误区分）、`unauthorized`（凭据缺失/错误、来源越权或操作未授权；错误项 `items: []`）、`version_mismatch`、`invalid_input`（空白/全 Unicode 空白/含 NUL/UTF-8 超 512 字节/未知 source/空 `request_id`）、`source_unavailable`（索引缺失或损坏，单源故障隔离）、`timeout`（由客户端 HTTP 截止或代理映射产生）。
- 策略文件格式（服务端与 AutoUI 受管凭据解析共用同一文件）：`{"entries":[{"cred":"<64hex>","principal":"<name>","operations":["capabilities","lookup"],"sources":["en-zh","zh-reference"]}]}`，UTF-8 无 BOM。主体 `principal` 只由 `cred` 命中的条目决定；请求中伪造的 `principal` 字段不被服务端采信。每次请求重读 policy 文件 → 撤权零重启即时生效。
- 限额：单次文本 UTF-8 ≤ 512 字节（空白边剔除判定），单来源查询，最多返回 10 条。`sources` 首版闭集 `{ "en-zh", "zh-reference" }`。

## 2. 快捷键冻结

**`Ctrl+Shift+L`**（`VK_L = 0x4C`，Ctrl + Shift，无 Alt、无 Win，非重复 `repeat=false`）——AutoInput TSF 与 Reader 选区快查共用同一显式快捷键：

- 与 AutoInput 现有 F1（语音/`Ctrl+Shift+F1` 候选）、F2（分词/`Ctrl+Shift+F2` 表情）、F3（表情/`Ctrl+Shift+F3`）、F4（AI/`Ctrl+Shift+F4`）、F5（符号）、F6 及 `Ctrl+Shift+Insert`、AI 面板内 `Ctrl+L` 均不冲突（028 T-01 已做键位核对）。
- 不用 `Ctrl+Alt+…`（避免 Windows AltGr 等价 `Ctrl+Alt` 误伤国际键盘排版）。
- TSF 侧走独立 `PreserveKey` + `OnPreservedKey` / `OnTestKeyDown` 显式分支，不进入 `router_.OnKeyDown` 输入法引擎路径：零正文写入、零候选变更、零学习副作用；`OnKeyUp` 不吃。
- 受限字段（`ES_PASSWORD`、InputScope 密码/PIN、IME 禁用、只读经典控件）与空/全空白选区：按 `EvaluateDirectSelection` 门返回 `kRestrictedTarget` / `kEmptySelection`，零 broker 调用、零网络请求。

## 3. 独立安装托管、发现与对端身份协议（桌面进程缺席可用）

安装与策略签发入口：`python -B scripts/lookup_install.py install --install-root <dir> --broker-bin <ql-broker.exe> --port <p>`。

- 自包含安装目录：`<install-root>/bundle/`（完整发行件：`auto-lookup-service.exe`、`data/{en-zh,zh-reference}.sqlite`、`data/manifest.json`、`licenses/*`、`bundle-manifest.json`）、`<install-root>/bin/ql-broker.exe`（零外部 Cargo 依赖的原生 Rust 代理/宿主）、`<install-root>/policy/fp-policy.json`、`<install-root>/install.json`、`<install-root>/state/`、`<install-root>/apps-manifest-root/apps.manifest`（桌面托管测试 manifest 根）。
- 发现序（broker 与 TSF 桥一致）：显式 `--install` / `QL_BROKER_EXE` 覆盖 → 环境变量 `QL_LOOKUP_INSTALL` / `QL_BROKER_EXE` → HKCU `Software\AutoOS\QuickLookup` `InstallJson` / `BrokerPath`（`install --register-hkcu` 写入；不依赖桌面进程）→ `%APPDATA%/auto-lookup/install.json`。
- 端口与数据/策略一致性：生产 `apps.manifest` 条目 `id: "auto-lookup"`（`repo: "../auto-lookup"`，`bin: "build/release-bundle/auto-lookup-service.exe"`，`port: 17857` 与 `pac.at` `back_port` 一致，`health_interface: "quick-lookup.fpack/1"`，`strict_identity: true`，`data_root`/`env.AUTO_LOOKUP_DATA` 同为 `%APPDATA%/auto-lookup/data`，`host.consumer_credentials` 为 `auto-input` 与 `018-book-reader` 分发 `AUTO_LOOKUP_FP_CRED`）。
- 对端身份核验（在递送任何查询文本之前执行，任何一步失败即零 TCP 文本递送）：
  1. `GetExtendedTcpTable`（`TCP_TABLE_OWNER_PID_LISTENER` + `dwState == LISTEN`）确认目标端口无 `0.0.0.0` 通配冲突、恰有一个精确回环监听 PID；
  2. 进程存活（`GetExitCodeProcess == STILL_ACTIVE`）、`GetProcessTimes` 创建时刻可读、`QueryFullProcessImageNameW` 映像路径与 `install.service_exe` 规范化相等；
  3. 服务 exe SHA-256 等于 `bundle-manifest.json` 绑定值（按 `(pid, creation_time, file_size)` 缓存，同一进程热查不重复哈希）；
  4. `GET /api/health` 200 且 `status=ok` 且 `interface == "quick-lookup.fpack/1"`；健康响应后再次核对监听 PID 列表未变化。
- 按需启动与单实例：`state/service.lock` 独占文件锁（`CreateFileW` `share_mode=0`，进程死亡由 OS 释放）；锁内二次探测仅 `no_listener` 才 spawn；spawn 前核对 exe 与两套 SQLite SHA-256（防错数据根/损坏包冷启）；spawn env 仅投递 `AUTO_HTTP_PORT`、`AUTO_LOOKUP_DATA`、`AUTO_LOOKUP_FP_POLICY` 并剔除 `AUTO_HTTP_SERVICE_JSON`，`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`；就绪后原子写 `state/instance-marker.json`（含 `pid/creation_time/generation`）。端口被错实例/错版本/未签名占用者占用时：**拒复用、不 spawn、不投递文本与凭据**（返回 `status: "peer_unverified"`、退出码 3、`items: []`）。
- 桌面托管复用：broker 严格核验针对**活进程映像路径 + exe SHA-256 + 监听 PID + health 接口**，不依赖谁拉起它，因此桌面 AutoUI 托管启动的服务实例与独立安装 broker 可安全复用同一实例（前提 `service_exe` 路径一致）；AutoUI 严格 marker 由 AutoUI 自身拉起时维护。`panel-host` 控制通道同样在发文本前核对 TCP 监听 PID == `panel-host` PID，且校验每次启动随机生成的 48-hex 控制 token。

## 4. 共享面板与焦点/生命周期契约（T-03 入口冻结）

- 共享 UI 组件：AutoLookup `lookupfp` 的 `FpLookupPanel` 原样挂载（`host/lookup-panel/src/front/app.at`），构建时固定组件；`fp_lookup_panel.at` SHA-256 绑定在 `install.json` `lookupfp_panel_sha256` 并在窗口拉起前校验。验证确认 `pac.at` 的 `dep lookupfp { path: "<绝对路径>" }` **不创建任何 junction/symlink**（`dir /s /b /a:l` 为空）。
- 宿主窗口形态：`auto.exe run -r av` 原生 Iced 窗口（标题 `AutoLookup 快查`），由每安装唯一 `ql-broker panel-host` 进程监管（终身独占锁 `panel-host.lifetime.lock` 保证每安装同一时刻至多一个 panel-host；共享窗口跨 AutoInput 与 Reader 复用）。
- 职责分离：面板 widget 不持有、不读取 policy 凭据（model 字段里绝无 `cred`），只通过 `Http.post_json` 轮询本实例 loopback 控制端点 `/state` 并回调 `/ui`。`panel-host` 在原生 Rust 工作线程中做 `ensure` 对端核验、按**当前会话调用方 principal** 从 policy 实时取 `cred` 并调用 `/api/fp/v1/lookup`，再以 `lookup_should_apply` 同律条件（`panel_open && generation == req_gen && source == req_source`）决定是否写入结果态。widget 按单调 `view_seq` / `hint_seq` 同步视图，手动编辑 `query_text` 不回写覆盖光标。复制通过 Win32 `CF_UNICODETEXT` 写入真实剪贴板（双轨不依赖浏览器剪贴板权限）。
- 选区源选择：含汉字字符（含扩展区非 BMP 码位）首选 `zh-reference`，其余首选 `en-zh`（与 `lookup_preferred_source` 同律）。
- 焦点与关闭：打开时面板获真实前台（`SendInput` F24 无副作用解锁令牌 + `AttachThreadInput` + `SetForegroundWindow` 有界重试）；关闭（`Escape` 或 `✕`）立即 `generation++`、`panel_open=false`、清空 `query_text/shown_query/items/copied_hint`；仅当原 `origin_hwnd` 仍为有效窗口且关闭前前台仍属快查面板（或窗口自毁前 350ms 内仍由面板持有前台）时才 `SetForegroundWindow(origin_hwnd)` 交还焦点；用户已另行切窗则绝不抢焦点。关闭后下次任一宿主触发均可重开面板，且继续复用同一查询服务实例。
- 凭据/隐私卫生：broker 与 widget 启动均清除自身 std 句柄的 `HANDLE_FLAG_INHERIT`，子进程 stdio 显式重定向到各自日志文件或 null，杜绝服务/panel-host 继承 Python `subprocess` 管道句柄导致 EOF 挂死（T-01 实测发现并修复）。日志只记 `principal/source/status/count/ms/pid`，不记查询原文与凭据。

## 5. Reader 双轨入口与 VM 退役证据（T-05 接线基准）

实测当前工具链 `D:/autostack/auto-man/target/debug/auto.exe run -r vm` 退出码 **2**：
`error: invalid value 'vm' for '--render <RENDER>': ace.ui/vm-retired: use -r av on Windows`（`auto-man/crates/auto/src/cli_spec.rs:15` 拒绝 `-r vm`；AutoLookup `quick-lookup-offline.md` §3 同样记录 `vm` 轨已退役、AV 轨为 `-r av`）。

因此 AC-01「Reader 的 Vue、VM 入口」冻结解释为：
- **Vue 轨**：`auto run -r vue --server vm`（或 Reader 正式 Vue 入口）+ Playwright Chromium（`fp_t08_driver.mjs` `vue` 模式）真实 DOM 选区；
- **原生 VM 后继轨（AV 原生窗口轨）**：`auto run -r av`（`vm` 官方指定替代轨），通过 AutoUI MCP / CDP 驱动真实 `doc-surface` 选区；
- 同时保留 `-r vm` 退役原始输出作为证据，Spec SD-01 明确记录该映射而非声称已退役的 `-r vm` 运行通过。

Reader 选区取值：直接在 `src/assets/engine-assets/engine-adapter.js` 读取**实时 DOM 选区**（`doc.getSelection()`），不经过标注 canonical locator 提案链（该链 `q.length < 2` 跳过单字选区），保证单字母/单汉字查询独立于标注最小长度校验；浮条菜单入口「快查」+ 单字独立小气泡入口 + `Ctrl+Shift+L` 键盘入口 → `POST <apiRoot>/api/ql/open` → Reader 后端 `ql_open` 端点以 **broker stdin/私有输入文件（读后立即删除）** 交 `ql-broker open --caller auto-reader`（principal 在 Reader 后端硬编码 `auto-reader`，不接受浏览器自报）。Reader `pac.at` 既有 `daemon: "015-notes"` 与 Notes 代理/批注/标注完全保留。

## 6. 性能预算冻结（AC-06，依据发布件实测）

实测环境：Windows x64 本机（`rustc 1.98.0` debug broker、AutoLookup release 服务 exe），测试期间机器存在其他 agent 的并发构建/测试负载（未独占机器，已如实记录负载条件）。

| 指标 | T-01 实测基线 | 冻结预算（后续 V-05 按此验收） |
|---|---|---|
| 冷启动服务 ensure（无服务进程 → broker 完成 exe+双 SQLite SHA-256 核验、spawn、严格对端核验至可用） | **227 ms**（含 100MB 数据哈希） | **≤ 2000 ms**（即 AC-06 建议冷启 ≤2 s，T-01 冻结保留） |
| 同机热查 `serve_ms`（宿主触发 `t0` → 面板轮询取到已定版结果态，30 样本） | p50 **76 ms**，p95 **93 ms**，max **93 ms**（服务内 `http_ms` 3–13 ms） | **p95 ≤ 250 ms**（AC-06 建议值，实测确认可达成，予以冻结） |
| 共享面板原生窗口冷开（窗口进程未运行时跨进程打开至窗口就绪并显示结果） | 窗口就绪 1.8–7.0 s（随机器并发负载波动；服务本身保持存活热查） | **≤ 10 s**（单列指标，不与热查/服务冷启混算） |

原始样本与测量摘要见同目录 `t01-measurements.json`。

## 7. 冻结复现命令

构建 broker（Debug，离线、无外部 crate）：
`cd host/quick-lookup && cargo build --offline`（产物 `target/debug/ql-broker.exe`；测试用显式 `--target-dir D:/autostack/plan-artifacts/plan-087/target-broker`）。

安装与策略签发：
`python -B scripts/lookup_install.py install --install-root <隔离目录> --broker-bin <ql-broker.exe> --port <空闲端口> --with-test-principals`

严格托管与无 UI 查询：
`<ql-broker.exe> ensure --install <install.json>`
`<ql-broker.exe> lookup --install <install.json> --caller auto-input --source en-zh`（正文从 stdin 或 `--in <文件>` 读入，文件读后立即删除）
`<ql-broker.exe> open --install <install.json> --caller auto-input`（正文 stdin，打开/复用共享面板窗口）
`<ql-broker.exe> panel-state --install <install.json>`
`<ql-broker.exe> verify-install --install <install.json>`
