# PLAN-087 r2 · Independent Final Review

- **plan_id**: `PLAN-087`（r2 — `AutoOS 系统级快查服务与 Lookup Brick`）
- **review_scope**: `final`
- **verdict**: **`final pass`**
- **reviewer**: 独立只读复审子代理（Kimi Code 独立上下文 `agent_id=agent-0` / session `a7055fc9-f237-46dc-a2b9-5babf828b8df`，与实现会话分离；全程未编辑、未提交、未合并、未删除任何仓内文件，未运行任何 cargo/rustc/cl/csc/cmake 构建；复审完成后实施侧仅据其结论写入本文与 Plan §9 回执/表格同步）。
- **date**: 2026-12-24
- **reviewed_commit**: `c50865cfc8e3c12c04eca921b113d82d079bc3b5`（含全部实现与实测证据；产品 `code_commit` 为 `9fc2322a026d6fa11ee48c73e12a605906d23b09`；本轮复审第一轮在 `aa5fef24…` 给出 `final pass` 并独立复跑，随后据新完成的 T-05 新 broker 实测与回执标签修正增量复核，复审增量 `aa5fef2..c50865c` 仅含 1 个 Plan `.md`、1 个 Spec `.md` 与 4 个证据 `.json`，确认零产品代码/脚本改动后重申 `final pass` 并绑定到 `c50865c…`）
- **limits**: 复审独立复跑了 T-02 预构建宿主套件（8/8）、T-06 非 TSF 发布套件（8/8）、预编译 `autoime_fixture.exe`（8 组 `failures=0`）及自建 20 次立即关窗重开生命周期压测（21/21 open 成功）；T-03 面板套件（6/6）、T-04 四宿主阶段（4/4）、T-05 Reader（5/5，含修复后 broker 上第 7 次尝试通过 `COMPILE_OCCUPIED` 编译占用硬门的新实测）与 T-06 联合（5/5）为核对已提交证据 JSON、哈希绑定与代码计时边界（未由复审代理重跑 TSF/HKCU 交互阶段）。当前共享会话外部 `WH_KEYBOARD_LL` 过滤吞掉 `SendInput` 物理键注入，物理键 `Ctrl+Shift+L` 通道未在本环境直测（以官方 `ITfKeystrokeMgr` 模拟接口进入真实 TIP 代码链验证，环境债已登记 `OS-087-PHYSICAL-KEY-INJECTION-FILTER`）。

## Frozen Baselines & Worktree Hygiene

| Repo | Worktree / checkout | Branch | Base | `reviewed_commit` / 固定交付 HEAD | Clean | Reparse points |
|---|---|---|---|---|---|---|
| `auto-os` | `D:/autostack/.wt/os-087/auto-os` | `codex/plan-087-dev` | `c748e1d06635e6b4f5a32c5c86277da59d2955c1`（`main`） | `c50865cfc8e3c12c04eca921b113d82d079bc3b5`（产品代码提交 `9fc2322a026d6fa11ee48c73e12a605906d23b09`） | Yes | 0（`wt-guard.ps1` clean） |
| `auto-input` | `D:/autostack/auto-input`（独立 clone，`AGENTS §2.1`） | `main`（已 push `origin main`） | `PLAN-028` r2 基线 | `1ec46f6f62c66d80cab0539bd4e830939a590ee2`（提交链含 `928a32f`/`b2000c7`/`7e72094`/`148b475`/`7c4bfd2`/`1ec46f6`） | 仅用户既有 WIP ` M docs/plans/DEBTS.md`（未被本案任何提交触碰） | 无新增链接 |
| `auto-reader` | `D:/autostack/.wt/os-087/auto-reader` | `codex/plan-087-reader` | `242e97b13acb0db5facba591b8d9d54e43b98489` | `123a3fcb988212ee17816d612fc0afb5fc3614ba` | Yes（`wt-guard` 0 reparse） | 0 |
| `auto-lookup`（上游发布件源） | `D:/autostack/auto-lookup` | `main`（PLAN-001 已交付） | — | `dd30e841e50972f98b111edb2ed61340f6883f9a`（`dd30e84`） | Clean | — |

Guard checks（复审实测通过）：
- `python -B scripts/verify-app-links.py --metadata-only` → rc=0，`result: pass`（25 个子模块元数据核对通过）。
- `pwsh -NoProfile -File scripts/check-app-submodules.ps1 -OsRoot D:/autostack/auto-os` → `[app-submodules] healthy`、`missing_pac_at=0`、rc=0（worktree 内 gitlink 空目录是 AGENTS §2 规定的默认形态，主检出健康）。
- `git diff c748e1d..c50865c -- .autoos/specs.json docs/plans/.next-id` 为空；未写旧 JSON 台账；Plan frontmatter `new_spec_components: [docs/specs/communication/quick-lookup-featurepack.md]` 与磁盘文件一致。

## Code Diff vs Scope

- **`auto-os`（`c748e1d..c50865c` 主实现增量）**：
  - `apps.manifest` / `scripts/lookup_install.py` / `scripts/build_lookup_autoui_driver.py`：注册 `auto-lookup` daemon（`health_interface: quick-lookup.fpack/1`、`strict_identity: true`、`instance_key` 与 `auto-input`/`018-book-reader` 分 principal 凭据）；自包含安装（复制 bundle、重算并核对 SHA、签发无 BOM UTF-8 policy 与安装专属 `apps.manifest`，不改上游仓，默认不注册 HKCU）。
  - `host/quick-lookup/`（零外部 crate Rust `ql-broker`）：`ensure`/`lookup`/`capabilities`/`open`/`panel-host`/`panel-state`/`panel-close`/`verify-install`；严格对端身份核验（回环唯一监听 PID、进程存活、映像路径、exe SHA-256、health 接口与复核）后才递送正文；stdin 管道或 `--in` 临时文件传正文，不上 argv/env/日志；终身锁单实例与跨进程单服务；共享面板原样挂载 `FpLookupPanel`（校验 `lookupfp_panel_sha256`、AV 无 junction），代次/`source`/`panel_open` 防过期，关闭清会话并仅在原条件满足时返还焦点写 `last-focus.json`。
  - 本批两处真实产品缺陷修复：
    1. `panelhost.rs` 非阻塞监听 socket accept 出的连接未复位阻塞模式导致连接线程首 `read` 遇 `WouldBlock` 早断（提交 `20b7703` 补 `set_nonblocking(false)`）。
    2. **关窗→立即重开生命周期竞态**：旧 `panel-host` 在 `perform_close`/`cleanup_panel_process` 收尾期仍被 `/health` 报 `ok` 而遭 `ensure_panel_host` 复用（或旧实例未释放 `panel-host.lifetime.lock` 时新实例 `duplicate instance refused`），重开意图丢失。修复（`main.rs`/`panelhost.rs`，提交 `9fc2322`）：`/health` 返回 `accepting`（关闭中/`shutdown` 为 false），`panel_host_alive` 仅认 `accepting==true`；spawn 新宿主前在 `panel-spawn.lock` 下等待旧终身锁可获取（≤8s，OS 在旧进程退出时释放）；`/intent` 在 `closing`/`shutdown` 时返回 HTTP 409 `status="closing"`；`open` 遇到 `closing` 竞态/传输早断对全新宿主重试一次。复审确认循环严格有界（`attempt < 2`，锁等待 8s/25s 上限），无死锁/绕权。
  - `scripts/tests/`：`verify_quick_lookup_host.py`、`verify_quick_lookup_panel.py`、`verify_quick_lookup_release.py`、`verify_quick_lookup_joint_live.py`；证据 `docs/plans/evidence/087/*.json` 与 SD-01 Spec；`docs/plans/DEBTS.md` 两条新观察/环境债。
- **`auto-input`（`main`）**：`textservice.cpp` `Ctrl+Shift+L` preserved key + `OnTestKeyDown`/`OnKeyDown` 三路一致 `LookupKey`（组合态/敏感/密码/只读拒绝、200ms 去重、`TF_ES_READ` 最小选区与 classic `EM_GETSEL` 回退、`origin_hwnd` GA_ROOT 记录），`windows/engine/lookup_bridge.*` 后台 `_beginthreadex` + `CreateProcessW` stdin 管道调 `ql-broker open --caller auto-input`（正文零 argv）；`PLAN-028` T-01/T-02/T-03 `[x]`、`current_step: 3`（T-04 F4/AI 来源超出本案范围保持 `[ ]`、整体 `executing`），规范 `docs/specs/autoime/quick-lookup.md` 与 `windows-daily-use.md` §7 落稿并更新实测结论。
- **`auto-reader`（`242e97b..123a3fc`）**：`pac.at` `rust_sidecar` `ql_bridge`（纯 `std` + 既有 `serde_json` 临时文件写正文与无窗 detached 启动），`POST /api/ql/open`（`caller` 固定 `"auto-reader"`，`req_id`/空白/512B 本地守卫零写盘零 spawn，响应不回正文或 `cred`）；`src/assets/engine-assets/engine-adapter.js` 浮条 `data-sb-act="lookup"`、单字独立气泡 `[data-ql-bubble]`、`Ctrl+Shift+L`（守卫输入框/composing/repeat/alt/meta）与空白零网络守卫；`manifest.json` 哈希同步；`daemon: "015-notes"` 与 Notes 选区链保持不变；`READER-022` 消费计划与 `.next-id=023`、README 互链。

## Acceptance & Evidence Map

| Criterion | Status | Verified Evidence & Assertions |
|---|---|---|
| **AC-01 / V-01 & V-05 Reader 双入口与 Notes** | **PASS** | T-04 `t04-host-verification.json` 4/4（`13/13`、`10/10`、`14/14`、`9/9` 断言全过，外层阶段墙钟 `3.4347`s / `7.4302`s / `4.6178`s / `4.953`s 均 ≤10s；宿主预编译 DLL SHA `366166c56040…` 与原生 fixture 同源 `366166c5…`）。`bank` 与 `学而时习之` 在 WinForms 与 Notepad 均得词头/释义/出处与版本（`2026.11.02-39cfb96`、`18.0.0+2026.12.24+0.1.0+2026.12.24`）。T-06 联合 `t06-joint-live-verification.json` 5/5：Notepad TSF 与 Reader 真实书页 `Ctrl+Shift+L` 对 `bank`、`学而时习之`、生僻字 `𠮷` 共享同一面板 `hwnd` 与同一服务 PID，items/head/gloss/cite/`resource_version` 与无 UI `lookup` 逐条一致。T-05 Reader Vue 浮条/单字气泡/`Ctrl+Shift+L`、AV WebView2 菜单/快捷键/空白零请求及 Notes 捕获回归在修复后 broker `63dff541…` 编译静默门控实测 5/5（逐例 ``0.3481s` / `0.389s` / `1.8349s` / `1.1534s` / `0.4794s``）。`auto run -r vm` 退役（rc=2 `ace.ui/vm-retired`）→ Windows 第二轨映射 `-r av`（AV WebView2）在 `t01-decisions.md` §5、SD-01 §6 与 `t01-measurements.json` `vm_track_retired_probe` 冻结并测试。 |
| **AC-02 / V-01/V-04 同源与状态区分** | **PASS** | T-02（8/8）与 T-06 非 TSF（8/8）复审独立复跑均通过。`not_found`（含提示语且 `items=[]`）与 `invalid_input`（全空白含 Unicode 空白、513B 超限 vs 512B 合法）、`source_unavailable`（`zh-reference.sqlite` 缺失时该源 `source_unavailable` 而 `en-zh` 仍 `ok`，恢复后还原，单源故障隔离）与 `timeout` 互不混淆；`source` 偏好（含汉字 `zh-reference`、英文 `en-zh`）与大小写/词形测试通过；`bundle-manifest.json` 数据版本与面板出处一致。 |
| **AC-03 / V-02 权限、版本与对端核验零递送** | **PASS** | 复审代码审计与独立复跑确认：缺 `cred` 字段 HTTP 400（无 `items`），空/错 `cred` 或越权操作/来源为 `unauthorized` 且 `items=[]`，版本不符 `version_mismatch`；请求体伪造 `principal` 被忽略（按 policy `cred` 绑定真实主体），policy 实时重读撤权零重启生效。`peer_unverified` 由 broker 自有产生（exit 3、`items=[]`），先核验监听 PID/映像/SHA 与 health 再递送文本；伪服务负控实测 `fake_lookup_posts=0`、`canary_leaked=False`、占用者不被杀、临时输入文件已删除。TSF stdin 管道与 Reader `--in` 临时文件均不上 argv/env，凭据不进 widget/JS/日志。 |
| **AC-04 / V-03/V-05 生命周期、敏感字段与迟到防过期** | **PASS** | T-04 宿主正文中英均不变、`StartComposition` 计数不变、Rime 词典/学习数据文件逐字节不变（排除已披露的 LevelDB `CURRENT`/`MANIFEST-*`/`LOG*` 会话操作元数据）；随机密码 canary 在 `ES_PASSWORD` 下 `eaten=0`、零 `launched` 增量、零 `view_seq` 增量且不出现在服务或 IME 日志。200ms 突发 4 次全部送达并 `debounced`、≤1 次 launch/intent；空选区本地 `local_reject`、零 launch/零 view 更新。MCP 真实 `Escape` 关闭面板并焦点返还（新写入 `last-focus.json` `focus_returned=true`）。T-03 在修复后 broker 复跑 6/6（含挂起服务迟到结果不覆盖新意图、关窗后结果不复活窗口）。 |
| **AC-05 / V-04 离线发布与署名/版本核对** | **PASS** | 复审独立计算上游 `release-bundle` SHA-256：`auto-lookup-service.exe` `2e96c959…`、`en-zh.sqlite` `d329db53…`、`zh-reference.sqlite` `598b1347…` 与 SD-01/`t01` 完全一致；`ECDICT-LICENSE.txt`（1063B）、`UNICODE-LICENSE-V3.txt`（1995B）、`THIRD-PARTY-NOTICES.txt`（2192B）齐全非空；7 个清单文件总字节 `114,481,206` 精确吻合。`verify-install` 与全清单哈希复核通过；`netstat` 服务 PID 非回环连接 `[]`（零外连）；离线无网络启动。 |
| **AC-06 / V-05 冷启单实例、恢复与冻结预算** | **PASS** | 冻结预算未放宽（`2000ms` 冷 `ensure`、`250ms` 热 `serve_ms` p95、`10000ms` 窗口冷开）。复审独立非 TSF 复跑：并发冷启 `spawned_count=1`、单 PID（`cold_concurrent_wall_ms` 在 0.3492s 用例内）；杀后纯 `ensure` `124.43ms` / `131.25ms` ≤2000ms，恢复查词 `134.06ms`；30 热查 `serve_ms` p50/p95/max = `31.0/39.65/44.0ms` ≤250ms。已提交证据：非 TSF 30 热查 p50/p95 `30.0/31.0ms`；联合可见窗 30 热查 p50/p95 `78.0/137.1ms`（max `199.0ms`）且 MCP 渲染树快照含末次词头与出处。硬件记录：13th Gen Intel Core i5-13600KF（14 物理/20 逻辑核，31.82 GB RAM），Windows 11 `10.0.26300`。 |
| **AC-07** | **PASS（本轮）** | 独立复审（隔离上下文、只读）核对 AC-01～AC-06、代码 diff、SD-01 与实测一致性、测试纪律与生命周期修复代码逻辑，并完成下述独立复跑，结论 `final pass`。 |

## SD-01 & Frozen Document Delta

- `docs/specs/communication/quick-lookup-featurepack.md` 与已交付行为逐项核对一致：§1 bundle 文件 SHA/版本/署名、§2 端点与 `status` 闭集（含 broker 自有 `peer_unverified` 不冒充服务状态）、§3 policy 实时重读与 principal 绑定、§4 发现序与双托管身份（含 broker 无标记先行启动被 AutoUI `strict_identity` 拒绝但保留占用者的边界）、§5 对端核验与零文本递送通道、§6 TSF/Reader 入口守卫与 VM→AV 映射、§7 共享面板宿主 token/代次/剪贴板/生命周期（含新增 `accepting`、终身锁交接、409 `closing` 与重试契约）、§8 预算与实测表。
- `supersedes_spec_components: []`、`new_spec_components: [docs/specs/communication/quick-lookup-featurepack.md]` 与实际交付一致；无 `.autoos/specs.json` 写入。
- 非阻断精度说明（复审记录，不影响契约保证）：SD-01 §5 步骤 2 将 `/api/health` 与监听复核并入 `verify_peer_identity` 序列描述；代码中 `open` 先走 `install::verify_peer_identity`（PID/通配符/映像/SHA，`install.rs:83-116`），health 与监听复核在 `spawn_query → ensure_service → install::verify_peer`（`install.rs:118-137, 169-171`）内、任何查询请求发出前完成，零文本先于核验递送的安全保证不变且已测。AutoInput `quick-lookup.md` §4 写“运行前后核对”探针/钩子哈希；`run-quick-lookup.ps1` 在阶段运行前核对 SHA-256，跨阶段一致性由同一 `Prepare` 哈希与全部用例记录相同 `probe_sha256`/`hook_sha256` 共同保证。

## Test Discipline Audit

- **新用例 ≤10.000s（含 setup/子进程/断言/清理）**：所有已提交证据 JSON 逐例检查无缺失时间且最大新用例外层阶段墙钟为 **`7.4302s`**（T-04 `WinFormsB`；对应探针内 `7.391s`，另 `probeMs` 与 `wallMs` 双重 ≤10000 断言）。T-04 Notepad 的启动、UIA 选区设置、断言、关面板及 `NpClient.Dispose`（关闭/杀掉自身 `--multiInst` Notepad PID、删临时文件、`FreeLibrary`）均在 `MainInner` `t0` 之后、`elapsed` 计算之前完成；外层 PowerShell `phaseWatch` 从 `Start-Process` 到进程退出计时。
- **计时边界抽查**：
  - 联合 `c5` 内计时包含冷态拆除（关面板、杀服务并等进程退出与监听消失）、Notepad 预构建探针进程启动与屏障同步、双宿主并发触发、结果断言及 `finally` 杀 Notepad/等探针退出；`c5_host_prep_seconds`（0.006s）仅为已打开书页上的 Reader 选区预置（场景前置状态，显式单列在 `prep` 外字段），非隐藏清理/宿主启动。`c6` 初始面板预热也在 `c6` 用例计时内。
  - T-05 每例自身的页面/context/选区操作及断言内 `finally` 清理在 `run_case` 计时内；共享浏览器/AV 会话/EPUB 后端/安装准备显式计入 `PREPARE`/`av_prep`。
- **模块与逐例表核对**：Plan §9 模块汇总表与逐例表已与证据 JSON 程序化核对（`c50865c` 修正了 4 处 `FAIL` 标签生成脚本漏 `ok` 的笔误并同步全部 T-05 秒数为修复后 broker 实测值；历史两轮 T-05 秒数仍完整保存在 `t05-reader-pre-lifecycle-fix-verification.json` 与 `t06-reader-repeat-verification.json`）。SD-01 §8 数值亦逐项与 JSON 匹配。
- **测试体零编译（含缓存未命中/错误恢复路径）**：所有测试脚本与 `QuickLookupHostProbe.cs`（`Process.Start` 仅启动测试 Notepad；`PanelState`/`RunBrokerClose` 为本地 HTTP）与 `run-quick-lookup.ps1` 四个宿主阶段（仅哈希核对并启动预编译 `QuickLookupHostProbe.exe`）均无 cargo/rustc/cl/csc/cmake/ninja/msbuild 调用；`cl`/`csc` 只出现在 `Prepare` 显式预测试构建阶段，并做 `STALE_PREBUILD` mtime 与源码新鲜度检查。`host-acceptance.ps1` 不被现行 T-04 调用链调用。`ql-broker` 内部 spawn 预构建 `auto-lookup-service.exe` 与 `panel-host` 拉起 `auto.exe run -r av` 属 T-01 冻结的**产品运行路径**（交付面板运行方式），非测试夹具/工具编译。复审期间 `read-only` 核查未触发任何构建。
- **机器占用与等待记录**：外部其他代理持续有 `cargo build`/`cargo test` 任务（如 `pacs-006` release `-j 2` 与 `reader-018` cargo run）；T-04 与联合证据如实记录每例外部 `rustc` 采样峰值（`t04` 各例 `peak_rustc` 2–4，曾遇到 14 `rustc` 90% CPU 风暴导致桥接到宿主 intent 延迟 >15s，该负载污染尝试已保留在 `attempts` 与 `load-storm-observation.json`）。T-05 脚本自带 `COMPILE_OCCUPIED`（cargo/rustc）拒绝硬门，本次 5/5 由门控等待器礼貌等待到第 7 次尝试外部 cargo/rustc 归零后执行（等待与 6 次未执行尝试记录于 `occupancy_gate`，总等待与尝试墙钟 588.23s 与用例用时分开报告）。复审自身的独立复跑执行前后外部 `rustc` 均为 0（仅 2 个外部 `cargo` 父进程）。

## Independent Reviewer Replays（复审代理独立执行）

所有复跑均以 `python -B`、输出重定向到文件，工作目录与产物全部位于 `D:/autostack/plan-artifacts/plan-087/review-replay/`，未触碰仓内文件；机读结果已归档入库：

1. **T-02 预构建宿主套件**（机读存档 `docs/plans/evidence/087/review-t02-replay.json`）
   - 命令：`python -B D:/autostack/.wt/os-087/auto-os/scripts/tests/verify_quick_lookup_host.py --broker-bin D:/autostack/plan-artifacts/plan-087/target-broker/debug/ql-broker.exe --work-root D:/autostack/plan-artifacts/plan-087/review-replay/t02 --port 7175 --autoui-driver D:/autostack/plan-artifacts/plan-087/t02-tools/autoui_daemon_driver.exe`
   - 结果：rc=0，**8/8 pass**（`prep_s=0.5352s`，broker SHA `63dff541…`）。逐例秒数：`t02_desktop_autoui_hosting 1.6804s, t02_concurrent_cold_single 0.3105s, t02_kill_recover 0.4566s, t02_auth_forge_version 0.0901s, t02_scope_and_revoke 0.2816s, t02_wrong_instance_zero_delivery 0.8328s, t02_bundle_and_offline 0.1563s, t02_semantics_and_isolation 0.1936s`（最大 ≤1.6804s）。错实例负控 `fake_lookup_posts=False`、`canary_leaked=False`、占用者存活。
2. **T-06 非 TSF 发布套件**（机读存档 `docs/plans/evidence/087/review-non-tsf-replay.json`）
   - 命令：`python -B .../verify_quick_lookup_release.py --broker-bin <固定 broker> --install-root .../review-replay/nt-install --work-root .../review-replay/nt-work --port 7744 --autoui-driver <预构建 driver> --out-json .../review-replay/nt.json`
   - 结果：rc=0，**8/8 pass**（`prep=0.598s`、`hot_prep=0.369s`、`cleanup=1.138s`）。逐例秒数：`t06_v05_desktop_manifest_strict_identity 2.1462s, t06_v04_bundle_offline_provenance 0.4297s, t06_v04_query_matrix_and_fault_isolation 0.3002s, t06_v02_broker_and_direct_auth_matrix 0.2093s, t06_v02_fake_peer_zero_text_delivery 0.6931s, t06_v05_cold_concurrent_single_instance 0.3492s, t06_v05_kill_restart_cold_budget 0.8422s, t06_v05_30hot_panel_serve_percentiles 0.9422s`（最大 2.1462s）。冷 `ensure` `[124.43, 131.25]ms`，恢复查词 `134.06ms`，30 热查 `serve_ms` p50/p95/max `31.0/39.65/44.0ms`。复审发现并妥善处理了 `release.py:612` 硬编码覆盖共享 `joint-install-meta.json` 的脚本副作用（字节快照并在 `finally` 恢复一致）。
3. **预编译 `autoime_fixture.exe` 原生重放**（零构建，直接调用 `input-build/autoime_fixture.exe`）
   - 参数：`lookup_bridge lookup_selection lookup_contract lookup_stale sensitive_unready stale_focus tsf_segment_commit shortcuts`，`TEMP`/`TMP`/`AUTOIME_RIME_USER_DATA_DIR` 重定向到复审 scratch。
   - 结果：rc=0，`cases=77 checks=136 failures=0`，进程总墙钟 `5.5554s`；各组 `ms`：`stale_focus 0.010`、`shortcuts 0.001`、`sensitive_unready 0.004`、`tsf_segment_commit 169.596`、`lookup_selection 1.290`、`lookup_contract 9.952`、`lookup_bridge 0.138`、`lookup_stale 0.010`（全部 ≤0.17s）。
4. **关窗→立即重开生命周期压测（验证本案修复）**
   - 在 `review-replay/stress-install` 自包含安装固定 broker（不传 `--register-hkcu`），20 轮循环：`open`（轮换 `bank`/`学而时习之`/`𠮷`）→ 偶数轮等 `lookup_state=ok`+`item_count>0`+`hwnd!=0`、奇数轮未落定即关 → `/ui` `close` → **零 sleep 立即下一次 `open`**，最后再做第 21 次 open。
   - 结果：**20/20 轮与 21/21 open 全成功**（0 open 错误、0 close 错误、0 落定失败），每次新开均得到新 `panel-host` PID（旧实例干净退出），偶数轮窗口+结果落定 `1.493s–1.574s`，第 21 次 open `ok:true` 且 `lookup_state=ok`、有结果、有效窗口（open 起 `1.726s`）；服务 PID 始终保持单一 `24788`。
5. **复审清理核验**：仅杀可执行路径或命令行匹配 `review-replay`/`stress-install` 的自建测试进程（复查 0 残留）；HKCU AutoInput TIP CLSID 覆盖注册表键不存在；本案所有宿主套件跑完后均无 HKCU CLSID 覆盖残留；后台 T-05 门控进程 PID 19824 已自然完成退出；worktree 在复审结束时保持 `git status` 干净。

## Non-Blocking Notes & Remaining Limits

1. **VM 轨退役 → AV 替代映射**：`auto run -r vm` 与 `service --server vm` 已退役（rc=2 `ace.ui/vm-retired`），第二轨映射为 `-r av`（AV WebView2），已在 T-01、SD-01 §6、Plan §9 与 Reader 计划明确披露并实测。非阻断。
2. **`draw_ms` 字段计数为 0**：T-01 冻结热查指标是 `serve_ms`（widget 35ms 轮询 `/state` 取到已定版结果态），`app.at` 未发送 `/ui drawn`，`draw_ms` 不作预算验收项且已如实披露；联合 `c6` 另以 MCP `autoui_snapshot` 核对渲染树（`AURA Snapshot v2 (rendered)`）含末次词头与出处。非阻断。
3. **已登记开放债务（披露充分、边界清楚，非阻断）**：
   - `OS-087-AUTOUI-INSTANCE-MARKER-COEXIST`：broker 无标记先行启动的服务会被 AutoUI `strict_identity` 拒接并保留占用者；反向顺序 broker 复用 AutoUI 受管实例。TSF 与 Reader 选区入口两条顺序均正常工作（走 broker 发现链而非 AutoUI session 凭据注入）；仅影响“其他 App 依赖 AutoUI session 凭据注入 + broker 先行占端口”组合。
   - `OS-087-PHYSICAL-KEY-INJECTION-FILTER`：外部会话键盘过滤吞掉 `SendInput` 注入键（`GetAsyncKeyState` 不变，未改动基线亦失败），故本案宿主键触发采用官方 `ITfKeystrokeMgr` 模拟进入真实 TIP 链；物理 `SendInput` `Ctrl+Shift+L` 键路径需在无外部键盘过滤的干净 Windows 会话复测（关闭条件已写入 DEBTS）。
4. **AutoInput `PLAN-028` 剩余范围**：T-04（F4 普通问答、知识库/网页/AI 来源）未在 PLAN-087 范围内交付，已在 `028` 保持 `[ ]`、计划 `executing`（`current_step: 3`），与 PLAN-087 §1/§5 离线英汉与汉字古文范围一致。
5. **脚本与协议微小整洁项（非功能影响）**：`verify_quick_lookup_release.py` 固定写 `joint-install-meta.json` 并从 cwd 读 `apps.manifest`（后续可改为完全相对 `--work-root`/`--out-json`）；`http.rs` 对非 200 统一写 reason `Bad Request`（故 409 状态行为 `HTTP/1.1 409 Bad Request`，状态行合法且 broker 按状态码与 JSON `status` 判断）；`/intent` 关闭检查与置 `closing=false` 分两次取锁在极端并发多 `/intent` 场景留有理论窄窗口（顺序关闭后重开已由 `accepting`/`closing` 与终身锁保护，20 次零间隔压测全过）。

## Pending Closeout Gates（merge 所有者，T-08）

- 将 Reader `codex/plan-087-reader` 以 `--ff-only` 合入 `auto-reader` `main` 并归档 `READER-022`（注意 `main` 主检出用户 WIP 文件不得触碰），push；按 AGENTS §2.1 更新 `auto-os` 组合子模块 `apps/auto-reader` gitlink 至交付 `main` 提交并同步 `apps.pins.json` `submodules[].commit`，运行全量 `verify-app-links.py` 与 `check-app-submodules.ps1`。
- AutoInput `main` 已提交 push（`1ec46f6`），落地提交祖先核验。
- 将 AutoOS 分支 rebase/校验后 `--ff-only` 合入 `main`；核对 SD-01 与交付提交一致；写 `docs/reports/plan-087.md`；`git mv` Plan 到仓库实际归档目录 `docs/plans/archived/087-system-quick-lookup-featurepack.md` 并设 `status: archived`、`completion_kind: delivered`，修正归档后 Plan/Review/Report/DEBTS 的相互链接并验证所有相对链接存在；单独在默认分支提交归档与报告。
- 折叠 scratch 证据后按 retention 政策（merge 即删、仅具名持有保留）清理 `D:/autostack/plan-artifacts/plan-087` 自有部分与 retention 注册项；经 `wt-guard.ps1` 检查 clean 后用 `git worktree remove` 移除本案三个 worktree（`auto-os`、`auto-reader`、`auto-lookup`），仅在组目录为空时删 `.wt/os-087`，删已合并分支；不触碰他人/未注册目录或进程。
