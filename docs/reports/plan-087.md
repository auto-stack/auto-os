# [PLAN-087] 交付报告 · 系统级快查服务与 Lookup Brick

- **计划归档**：[087-system-quick-lookup-featurepack.md](../plans/archived/087-system-quick-lookup-featurepack.md)（`r2`，`status: archived`、`completion_kind: delivered`）
- **独立终审**：[plan-087-review.md](../reviews/plan-087-review.md)（`review_scope: final`，结论 **`final pass`**，0 阻断；复审代理独立复跑 T-02 8/8、非 TSF 8/8、原生 8 组 `failures=0` 与立即关窗重开压测 21/21）
- **正式规范（SD-01）**：[quick-lookup-featurepack.md](../specs/communication/quick-lookup-featurepack.md)（`new_spec_components` 已登记，未写 `.autoos/specs.json`）
- **跨仓联动**：AutoLookup `PLAN-001`（上游发布件 `dd30e84`）、AutoInput `PLAN-028`（T-03 本切片完成，T-04 F4/AI 保持未勾选）、Reader `READER-022`（已归档）
- **交付日期**：2026-12-24

## 1. 交付摘要

用户可在 Windows 文本宿主（WinForms 等真实 Edit 与 Notepad）或 Reader 书页选中英文词、汉字古文或生僻字，按 **`Ctrl+Shift+L`** 或在 Reader 选区浮条/单字气泡点「快查」，看到来自**同一份离线发布件**的版本化释义与出处；共享面板支持手动输入、来源切换与复制，Escape 关闭并按规则把焦点交还原窗口。知识库/未来应用可按 `quick-lookup.fpack/1` 接口与 `apps.manifest` 凭据契约接入无 UI 查询或受权调用共享面板。

- **离线数据与发行**：离线英汉（`2026.11.02-39cfb96`）与汉字古文（`18.0.0+2026.12.24+0.1.0+2026.12.24`）双源同包，数据/exe SHA-256 锁定，三份许可署名齐全，运行零外连；服务最多返回 10 项、单次正文 ≤512 UTF-8 字节。
- **系统托管与对端核验（AutoOS）**：`ql-broker`（纯 Rust `std`、零外部 crate）提供独立安装自包含托管、跨进程单实例、严格对端身份核验（回环唯一监听 PID/映像/exe SHA/health）后再递送正文、principal 凭据隔离与共享面板宿主（原样挂载 `FpLookupPanel`，无 junction）。
- **AutoInput 桥**：TSF `PreserveKey` + 三路按键一致 `LookupKey`、`TF_ES_READ` 最小选区与 classic `EM_GETSEL` 回退、密码/敏感/只读/空白/超限本地拒绝、200ms 去重、后台线程匿名 stdin 管道调 broker（正文零 argv/日志）。
- **Reader 桥**：后端 `POST /api/ql/open` 与 sidecar `ql_bridge`（临时文件传正文，`caller` 固定 `auto-reader`），前端浮条「快查」、单字气泡、`Ctrl+Shift+L` 与空白零网络守卫；Notes 选区批注/捕获链保持可用。
- **Reader 双轨口径**：工具链 `auto run -r vm` 已退役（rc=2 `ace.ui/vm-retired`），Windows 第二轨映射为官方后继 `-r av`（AV WebView2），T-01 冻结并实测。

## 2. 交付提交与版本映射

| 仓库 | 交付分支 / 远端状态 | 关键提交 | 说明 |
|---|---|---|---|
| `auto-os` | `main`（本地已落地；`git push origin main` rc=0，已同步远端） | 落地合并前 HEAD `11d0e21f716784952ae4539464393a5419747f53`；组合 pin 提交 `dabb13401e3f39501c75bcd57212bebd3475b10e`；产品代码主提交 `cc4243c175285905d44630677b0a1823c884ab1c`（原 `9fc2322` rebase 后） | `apps/auto-reader` gitlink 与 `apps.pins.json` `auto-reader` commit 同步至 `7025a784e7cc379ad6ccc95713b1585af5055e77`；子模块检出 detached 且干净 |
| `auto-reader` | `main`（`--ff-only` 落地；`origin/main` push rc=`0`） | 合并代码提交 `81d737188905710d6445bc21952708c63518090e`；归档与报告后 `main` HEAD `7025a784e7cc379ad6ccc95713b1585af5055e77` | rebase 到当时 `main@8c6a351`（含 `READER-017`）后 `--ff-only`；组合 pin 指向含归档的 `main` HEAD `7025a784e7cc379ad6ccc95713b1585af5055e77` |
| `auto-input` | `main`（已 push `origin main`，`origin/main` == `1ec46f6`） | `1ec46f6f62c66d80cab0539bd4e830939a590ee2`（含 `928a32f`/`b2000c7`/`7e72094`/`148b475`/`7c4bfd2`） | 独立 clone 上开发；用户 `docs/plans/DEBTS.md` WIP 全程未触碰；`PLAN-028` T-03 已勾选、整体 `executing` |
| `auto-lookup` | `main` `dd30e84`（上游已交付 PLAN-001） | `dd30e841e50972f98b111edb2ed61340f6883f9a` | 仅消费其发布件与组件源码，未修改上游仓 |

### Rebase 与 `reviewed_commit` 映射（证据链说明）

独立终审在分支 `reviewed_commit` `c50865cfc8e3c12c04eca921b113d82d079bc3b5`（产品代码 `9fc2322`）上给出 `final pass`。merge 阶段为推送与本地默认分支一致，先将 `auto-os` 本地 `main` 快进到 `origin/main@8523362`（该上游提交仅改 `apps/auto-explorer` gitlink 与 `DEBTS.md`），再将分支 rebase 至 `8523362` 后 `--ff-only` 落地：`git diff` 验证产品/脚本/规范代码相对原 `f9495bd` **零差异**（`DEBTS.md` 仅纯新增 17 行上游条目，`apps/auto-explorer` 为上游 gitlink 差异）；旧→新映射：`9fc2322 → cc4243c175285905d44630677b0a1823c884ab1c`，`c50865c → 185bff6abd3b3391ccc23c24e750937c465b4431`，`f9495bd → 11d0e21f716784952ae4539464393a5419747f53`。落地后因 `READER-022` 分支同样 rebase 到 Reader `main@8c6a351` 合并了 `READER-017` 代码，已重新显式构建 `ql03` 并复验 Reader 5/5（见下）。

## 3. 落地后（rebase 合并 Reader 代码）复验

- 冲突双侧并集合并：`api.at` 同时含 `assist` 端点与 `ql_open`（双方 import 均在，函数闭合完整）、`pac.at` `modules` 同时含 `reader_assist` 与 `ql_bridge`（`deps` 保留 `main` 全集）、`engine-adapter.js` 浮条同时含「查词/翻译/朗读」与「快查」按钮且点击分流精确、清单用官方 `sync_manifest_hashes` 同步 278 项全部校验匹配。
- 显式预测试构建 `prepare_assisted_build.py --name ql03`（dev/debug）：分项耗时 `gen_vue=209.748s`、`cargo_dev=28.273s`、`vite_dev=14.309s`、`av-all-routes=215.244s`；测试体零编译，`inputs_sha_verified=true`。
- Reader 5 例结果：在合并代码上 **5/5 pass**（`all_passed_with_time_gate=true`），逐例 `0.3718s / 0.4158s / 2.3477s / 1.1103s / 0.5226s`；机读证据 [t05-reader-rebased-verification.json](../plans/evidence/087/t05-reader-rebased-verification.json)。

## 4. 实测验证汇总与逐例计时（证据绑定）

全部机读证据位于 `docs/plans/evidence/087/`（各证据 JSON 绑定 broker SHA-256 `63dff541c826d0099adbf324e01e9103eae5864428eb5c21c71170aceca1e5a1` 或记录对应二进制哈希）。冻结预算未放宽：冷服务 `ensure` ≤2000ms、热查 `serve_ms` p95 ≤250ms、面板窗口冷开 ≤10s；实测冷并发 `ensure` 约 143ms 且单实例、杀后恢复 `ensure` 126–132ms、热查 `serve_ms` p95 为 31ms（无 UI/非 TSF）与约 77–137ms（含外部负载采样窗口，均 ≤250ms）。

### 模块汇总表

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

### 新增用例逐例表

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

> 注：上表直接取自 Plan §9 已审回执；其中 T-05 行对应固定 broker 上的编译静默门控实测（另外本节第 3 节给出 Reader rebase 合并后重新构建的 5/5 最新落地复验，同样 5/5 且最大单例 2.3477s ≤10s）。模块未单列的清理/发现子阶段均如实标注，不编造数值。

### 独立复审代理复跑摘要（详见 [plan-087-review.md](../reviews/plan-087-review.md)）

- T-02 预构建套件：8/8 pass（逐例 0.0901–1.6804s，最大 1.6804s；错实例伪服务零 canary 泄露且占用者存活）。
- T-06 非 TSF 套件：8/8 pass（逐例 0.2093–2.1462s；30 热查 `serve_ms` p50/p95 `31.0/39.65ms`）。
- 预编译 `autoime_fixture.exe`：8 组 `cases=77 checks=136 failures=0`（单组 ≤0.170s，进程总墙钟 5.5554s）。
- 自建 20 次立即关窗→零间隔重开压测：21/21 `open` 成功，全部生成干净新 `panel-host` PID，服务 PID 全程唯一。

## 5. 本批修复的两个真实产品缺陷

1. `panelhost.rs` 监听 socket 非阻塞继承导致 accept 连接首次 `read` 遇 `WouldBlock` 早断（`20b7703` 修复 `set_nonblocking(false)`）。
2. **快速 Escape 关窗后立即重开丢意图的生命周期竞态**：旧 `panel-host` 收尾期 `/health` 仍报可复用、`panel-host.lifetime.lock` 未释放即 spawn 新实例触发 `duplicate instance refused`；修复为 `/health` `accepting` 门、`ensure_panel_host` 等旧终身锁释放后再 spawn、`/intent` 关闭中 HTTP 409 拒绝与 `open` 一次性新宿主重试。修复后 T-02/T-03/非 TSF/宿主 B/联合与 20 次零间隔压测全部验证通过。

## 6. 测试纪律与环境边界

- **测试体零编译**：`cl`/`csc` 仅在 `run-quick-lookup.ps1` 的 `Prepare` 显式预测试阶段执行；宿主用例前后核对探针与钩子 SHA-256；其他测试脚本均无编译调用（`ql-broker` 拉起预构建服务与 `auto.exe run -r av` 属产品运行路径）。
- **机器编译占用纪律**：T-05 脚本自带 `COMPILE_OCCUPIED`（cargo/rustc）硬门；外部其他代理持续编译时门控拒绝运行并记录等待/未执行尝试（`occupancy_gate` 保留全部等待与拒绝记录，与用例秒数分开）。T-04 与联合脚本记录了每例外部 `rustc` 峰值采样，全部保留失败/负载污染尝试于 `t04-host-verification.json` `attempts` 与 [load-storm-observation.json](../plans/evidence/087/load-storm-observation.json)。
- **物理键注入环境债**：当前共享会话外部 `WH_KEYBOARD_LL` 过滤吞掉 `SendInput`（`GetAsyncKeyState` 不变，未改动基线亦失败），故宿主快捷键以官方 `ITfKeystrokeMgr` 在真实焦点 `ITfContext` 上模拟触发进入真实 TIP 链，Escape 用真实 widget MCP `autoui_keyboard`；物理 `SendInput` `Ctrl+Shift+L` 键路径在 DEBTS `OS-087-PHYSICAL-KEY-INJECTION-FILTER` 保持开放待干净会话复测，本报告不声称已测物理键硬件注入。

## 7. 剩余非阻断说明与台账状态

- `OS-087-AUTOUI-INSTANCE-MARKER-COEXIST`（open，观察）：broker 无标记先占端口时 AutoUI `strict_identity` 拒接且保留占用者；TSF 与 Reader 选区路径均正常，仅影响依赖 AutoUI session 凭据注入的第三方 App 该特定先后顺序。
- `OS-087-PHYSICAL-KEY-INJECTION-FILTER`（open，环境/验证通道）：如上节所述。
- **上游 `apps/auto-explorer` pin 不一致（非本案引入、未改动）**：合并 `origin/main@8523362` 后，`main` 的 `apps/auto-explorer` gitlink 为 `faa2ad62…` 而 `apps.pins.json` 仍为 `0afd1d5b…`（上游提交 `8523362` 未同步 `apps.pins.json`），导致全量 `scripts/verify-app-links.py` 报 `AssertionError: Incorrect gitlink apps/auto-explorer`。本案未擅自改动他人 `auto-explorer` pin；机读核验见 [merge-link-health-checks.json](../plans/evidence/087/merge-link-health-checks.json)，其中 `auto-reader` 的 gitlink==`apps.pins.json`==子模块 HEAD 且子模块干净三元组严格验证通过，且除 `auto-explorer` 外其余全部 24 个子模块的 gitlink==pin==checkout HEAD 提交一致（部分非本案子模块如 `auto-scape` 内部原有未跟踪文件保持未动，已记录在机读 JSON 中）；`check-app-submodules.ps1` 报 `missing_pac_at=0` 且 `MISMATCH` 仅出现在上述 `apps/auto-explorer` 一项。
- `apps/auto-reader` 组合 pin 已更新至 Reader 交付 `main` HEAD `7025a784e7cc379ad6ccc95713b1585af5055e77`；未写 `.autoos/specs.json` 或旧规格索引。

## 8. 落地与推送回执补充

- `main` 归档/报告提交：`051e28b5fa66705aa735014490e06f8d2ed5376a`；`git push origin main` 返回码 `0`（stderr 摘要：`To github.com:auto-stack/auto-os.git    8523362..051e28b  main -> main`）。

### Guarded cleanup 回执（精确核验版）

- 三个自有 worktree（`.wt/os-087/auto-os`、`auto-reader`、`auto-lookup`）均经 `wt-guard.ps1` 扫描 0 reparse point 后用 `git worktree remove` 移除；已合并分支 `codex/plan-087-dev` 与 `codex/plan-087-reader` 经 `git branch -d` 删除；`.wt/os-087` 空组目录已删除。
- 自有暂存区 `D:/autostack/plan-artifacts/plan-087` 在追加清理我们遗留的 2 个测试服务进程与 3 个 `ql02` 测试后端进程后，累计删除 **`33061` 个文件、`4767876828` 逻辑字节**（初始 `33063` 文件 / `4772032220` 字节）。仅余 **2 个**被外部桌面 TIP 宿主进程映射锁定（WinError 5，无法删除映射中的 DLL 副本）的 staged `autoime_ime.dll` 测试文件（合计 `4155392` 字节）以**具名 hold** 保留在 `.retention/policy.json`（owner=外部桌面 TIP 宿主/本案 closeout，释放条件：宿主卸载或退出后删除这 2 个文件与空目录并更新 retention 为 `active_scope_removed=true`）。HKCU TIP CLSID 覆盖注册表与 HKCU `QuickLookup` 测试键均已清理为不存在，机器上无任何映像或命令行指向 `plan-087` 的残留进程。
