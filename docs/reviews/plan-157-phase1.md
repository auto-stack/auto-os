# PLAN-157 r1 · 阶段 1（T-01～T-03）独立复审

2026-12-31 · `review_scope: phase` · [计划](../plans/157-aace-desktop-wave1-real-app-gap-audit-and-mvp.md) · [设计 17](../design/17-aace-desktop-parity.md) · [路线图](../roadmaps/autoos-aace-desktop-parity.md)

**结论：`phase pass`（阶段 1：T-01、T-02、T-03 通过）。** `T-04`/`T-05` 仍阻塞于上游冻结 `auto-lang@v0.6-M8.5` SDK 缺口，因此 `PLAN-157` 整体保持 `status: executing`，不授予最终 `pass`；阶段落地须遵守既定阶段门禁。

---

## 1. 审查对象、独立性与冻结基线

- **独立复审身份与范围限制**：本复审由独立子代理上下文执行，未参与 `T-01`–`T-03` 实现，复审过程未修改任何代码文件。复审范围限定为阶段 1（`T-01` 真实样本缺口审计工具与首轮台账、`T-02` `auto-os` 正交 `--ace-impl` CLI 与候选清单 AACE 验签、`T-03` `auto-ui` `AUTO_UI_IMPL` 双轨派发、独立缓存命名空间与零 RACE 见证），不覆盖受上游阻塞的 `T-04`/`T-05` 真窗闭环及 `T-06`/`T-07` 全量收尾门禁。
- **冻结提交与工作树**：
  - `auto-os` 专树：`/home/zpm/autostack/.wt/os-157/auto-os`，分支 `plan-157-dev`，基线 `e140f88`，`reviewed_commit: 1d8c7d14924128ff121875e1130bad21489ffecf`（tree `71b45289ec14b450bf3e49b2c8e01c97ffa6cdd4`）。复审前工作树干净，零 symlink，零 `.autoos/specs.json` 改动。
  - `auto-ui` 伴随专树：`/home/zpm/autostack/.wt/os-157/auto-ui`，分支 `os-157-dev`，基线 `2e2a62c2`，`reviewed_commit: 5a84e46b5c795e4aa5b4414430b70c9e7c414ff7`（tree `711d284e74346becdf67865f99108cdfdb9a25b5`）。复审前工作树干净，零 symlink。
  - `/home/zpm/autostack/auto-lang`：未受本计划改动（工作区内既有未提交改动时间戳为 2026-12-29/12-30，早于 `PLAN-157` 立项）。
  - 制品目录：`/home/zpm/autostack/plan-artifacts/plan-157/`（零 symlink），含 `gap-audit.json` 与 `gap-audit.md`。
- **获准契约与只读依赖**：
  - `PLAN-157 r1` 基线 blob `631f9b9d41b616f4e02d398b5abcc836a8d32217`，复审前 blob `3397b58ccdc3d13cbf2c31e0c1d43ea4884db5bf`；核对 `git diff e140f88..1d8c7d14` 确认 §5、§6、§7 验收契约与负面控制矩阵逐字节未变（仅更新 frontmatter `status`/`current_step` 及 §8/§9 进度记录）。
  - 冻结只读 SDK：`/home/zpm/autostack/plan-artifacts/plan-1526/sdk-v1`（`schema: m8.aace-sdk/1`，`sdk_version: 0.6.0-m8.1`，`sdk_digest: d44380cd6153ec87fdf639c87167789d76123bfc841b428973fe3e376fe51df9`，`target_triple: aarch64-unknown-linux-gnu`，`race_crates_count: 0`，`handwritten_syntax_files: 0`）。

---

## 2. 代码差异与验收/负面控制核对矩阵

| 项 / 契约 | 对应实现与核对路径 | 独立核对结果 |
|---|---|---|
| **AC-01（缺口台账冻结）** | `scripts/aace_desktop_gap_audit.py`、`plan-artifacts/plan-157/gap-audit.{json,md}` | **PASS**。独立核对 `gap-audit.json`：`schema_version == "aace.desktop-gap-audit/1"`、`race_invocations == 0`、`sdk.sdk_digest` 为 64 位非空摘要、覆盖 L0–L2 共 10 个真实样本（`auto-lang` 9 项、`auto-ui` 1 项），逐项具备 `stages.{check,aav,aa2r}`、`owner_repo`、`blocker_code`、`summary`；`--self-test` 与坏 SDK CLI 负例（`rc=2`, `aace.sdk/missing`）实测通过。 |
| **AC-02（正交 CLI 与验签）** | `auto-os/host/desktop/src/{ace_host.rs,main.rs}`、`auto-ui/crates/auto-ui-tools/src/run_vm.rs` | **PASS**。CLI `--ace-impl` > `AUTO_OS_ACE_IMPL` > 缺省 `rust`；`auto-ui-tool` 消费 `AUTO_UI_IMPL`（缺省 `rust`）；`ace-candidate.json` 可选 `aace` 段读写、双重验签与环境变量透传均与 `SD-157-01` 一致。 |
| **默认 `rust` 零回归 / 零探测** | `ace_host.rs:436-439,488-495`、`run_vm.rs:157-181` | **PASS**。`AceImpl::Rust` 分支直接返回 `aace_sdk: None`（零 SDK IO/探测），向子进程显式写 `AUTO_UI_IMPL=rust` 并 `env_remove` `AUTO_AACE_SDK_ROOT` / `AUTO_AACE_SDK_DIGEST`；`run_vm.rs` 在未设或 `rust` 时直接进入既有 RACE 车道。 |
| **NC-01（非法 / 裸 `--ace-impl`）** | `main.rs:394`、`ace_host.rs:87-103,739-756`、`run_vm.rs:157-178,419-431` | **PASS**。建窗前调用 `resolve_impl_from_args`，拒绝裸 `--ace-impl`、紧跟下一个 `--` 旗标、`--ace-impl=` 及未知值，返回 `aace.cli/invalid-impl`；`auto-ui-tool` 拒收非法 `AUTO_UI_IMPL` 并写 `ace_impl="invalid", race_invocations=0` 见证。 |
| **NC-02（缺 `aace` 段 / 缺 SDK）** | `ace_host.rs:285-319`、`run_vm.rs:489-538`、`aace_desktop_gap_audit.py:58-62` | **PASS**。缺 `aace` 段返 `aace.sdk/missing-candidate-section`；缺 `AUTO_AACE_SDK_ROOT` 返 `aace.sdk/missing-root`；SDK 损坏/缺失返 `aace.sdk/validation-failed`（或审计脚本 `aace.sdk/missing`），均无 RACE 回落。 |
| **NC-03（1B 篡改 + TOCTOU 指纹钉死）** | `ace_host.rs:320-364,480-482`、`run_vm.rs:540-565`、`aace_desktop_gap_audit.py:99-105,607-622` | **PASS**。宿主装载期经 `validate_sdk_manifest` + 逐工具 BLAKE3 校验，且每次 `AceHost::command` 派发前复检 `verify_tools_intact`；子进程 `execute_aace_desktop_entry` 在 `validate_sdk_manifest` 后强比对 `AUTO_AACE_SDK_DIGEST`，不符即返 `aace.sdk/digest-mismatch` 且 `race_invocations=0`。 |
| **NC-04（禁静默回落，`auto`×`ac` / 未支持样本）** | `run_vm.rs:588-671` | **PASS**。`auto`×`ac` 具名返 `aace.desktop/unsupported`（`stage="lane_unsupported"`）；`ace`/`a2r` 下以 `env_clear()` 真实调用冻结 `validated.aac_path` 检查后具名返 `aace.desktop/unsupported`（`stage="aace_unsupported"`），两种路径均记录 `race_invocations=0`，零 RACE 调用。 |
| **NC-05（缓存命名空间严格隔离）** | `run_vm.rs:447-478,571-581` | **PASS**。AACE 路径固定 `cache/aace/<target>/<sdk_digest[..16]>/<engine>`，RACE 参照路径 `cache/race/<target>/race-default/<engine>`，运行时校验双向前缀不重叠（否则 `aace.cache/overlap`）。 |
| **AC-03 / AC-04（L0 真窗闭环）** | 阶段 2（`T-04`/`T-05`，当前阻塞于上游 SDK） | **OUT OF PHASE SCOPE（保持未完成）**。阻塞根因已由 `T-01` 实证冻结。 |
| **AC-05（默认 RACE 回归）** | 阶段 1 已验 `ace_host` 全套与 `run_vm` 既有项；`shell-pack` 及 RACE 真窗留 `T-06` | **PARTIAL（阶段 1 范围 PASS）**。`ace_host` 16/16 PASS；`run_vm` 22/23 PASS，唯一失败项 `ace_entry_without_ace_lane_is_named_refusal` 经独立核实为 `auto-ui-runtime/src/lib.rs:57-71`（Plan 1316 提交 `24894344` 引入 `node ` 识别）的既有基线漂移，与本 diff（仅改动 `run_vm.rs`）无关。 |
| **AC-06（跨仓写域干净）** | 两专树与主仓/`auto-lang` 核查 | **PASS**。改动严格限于 `plan-157-dev`（`auto-os`）与 `os-157-dev`（`auto-ui`），零改动 `auto-lang`。 |

---

## 3. 独立复测记录与测试纪律核查

### 3.1 整机占用与构建纪律
- **整机占用核查（2026-12-31T02:44:25Z–02:45:17Z）**：检测到本机（20 核）另有两项后台编译任务运行中：`PLAN-1535`（PID `1640894`，`taskset -c 5-9`，`prepare_m7_c1_three_gen`）与 `PLAN-1533`（PID `1641983`，`taskset -c 15-19`，`prepare_m7_c1_three_gen`）。
- **零重编复用与绑定核验**：复审全程**未启动任何 `cargo`/`rustc` 编译**。核验预构建 debug 测试二进制修改时间均晚于对应 `reviewed_commit` 源码（`ui_desktop-9cb2a22791451f8f` `10:42:14` > `ace_host.rs`/`main.rs` `10:41:40`；`auto_ui_tools-83d7630a51153676` `10:42:39` > `run_vm.rs` `10:41:49`），且以二进制字节串核验确认 `1d8c7d14` 新增报错（`` `--ace-impl` 缺少取值 ``）与 `5a84e46b` 新增报错（`aace.sdk/digest-mismatch: host expected`）均已编入两份预构建 debug 二进制，随后在空闲核 `taskset -c 0-3` 直接执行测试二进制。
- **隐式构建与 profile 审计**：通读全部 9 项新增测试及其可达调用路径（`ace_host.rs`、`run_vm.rs`、`aace_desktop_gap_audit.py`），无任何 `cargo`/`rustc`/C 编译器隐式调用，全部使用 debug/test profile 与预置只读冻结 SDK。

### 3.2 本次复审实测汇总（debug/test profile）

| Test module / actual scope | Result and executed/excluded counts | Preparation/build | Discovery | Tests | Cleanup | Total wall time |
|---|---|---|---|---|---|---|
| `scripts/aace_desktop_gap_audit.py --self-test`（`sdk-v1`） | 3/3 PASS（missing-sdk、1B-tamper、pure-fn） | 0.000s（复用冻结 SDK） | N/A | 0.102s | included | 0.139s |
| `scripts/aace_desktop_gap_audit.py`（坏 SDK CLI 负例 + `gap-audit.json` Schema 核验） | PASS（`rc=2`, `aace.sdk/missing`; 10 样本 schema 完整） | 0.000s | N/A | 0.029s | included | 0.029s |
| `os-desktop` 预构建测试二进制 `ui_desktop-9cb2a22791451f8f ace_host` | 16/16 PASS（104 filtered out） | 0.000s（复用预构建 debug） | included | 0.03s | included | 0.039s |
| `auto-ui-tools` 预构建测试二进制 `auto_ui_tools-83d7630a51153676 run_vm` | 22/23 PASS（272 filtered out；1 既有基线失败 `ace_entry_without_ace_lane_is_named_refusal`，与本 diff 无关） | 0.000s（复用预构建 debug） | included | 0.17s | included | 0.183s |

### 3.3 新增用例逐例实测（<=10.000s 门禁）

| New case ID | What behavior and oracle it tests | Profile | Actual elapsed seconds | Result / <=10s gate |
|---|---|---|---|---|
| `scripts/aace_desktop_gap_audit.py --self-test` | 缺 SDK 拒收、1B 篡改 `bin/aav` 拒收、纯 Auto `check+aav(i32:42)+aa2r` 正例 | python3 / frozen SDK | 0.139s (inner 0.102s) | PASS (<=10.000s) |
| `ace_host::tests::p157_resolve_impl_precedence_and_refuses_invalid` | CLI > env > `rust` 优先级及 NC-01 非法实现名返 `aace.cli/invalid-impl` | prebuilt debug test bin | 0.005s | PASS (<=10.000s) |
| `ace_host::tests::p157_flag_value_supports_equals_and_optional_path` | `--flag=val`、可选路径与裸 `--ace-impl` / 紧跟 `--` 旗标拒收（NC-01） | prebuilt debug test bin | 0.018s | PASS (<=10.000s) |
| `ace_host::tests::p157_auto_impl_requires_aace_section_while_rust_ignores_it` | NC-02 缺 `aace` 段在 `auto` 轨拒收、`rust` 轨零探测放行并写 `AUTO_UI_IMPL=rust` | prebuilt debug test bin | 0.006s | PASS (<=10.000s) |
| `ace_host::tests::p157_stamp_with_aace_sdk_verifies_and_rejects_1b_tamper` | `stamp_candidate_with_aace` 写段、加载透传、NC-03 1B 篡改 `bin/aav` 派发与重载双拒、默认 `rust` 仍过 | prebuilt debug test bin | 0.011s | PASS (<=10.000s) |
| `run_vm::plan146_package_entry_tests::plan157_resolve_desktop_ace_impl_and_cache_disjointness` | `AUTO_UI_IMPL` 解析、非法值拒收、NC-05 AACE/RACE 缓存三车道严格不重叠 | prebuilt debug test bin | 0.008s | PASS (<=10.000s) |
| `run_vm::plan146_package_entry_tests::plan157_auto_impl_fails_closed_without_sdk_and_records_zero_race_trace` | NC-02 缺 `AUTO_AACE_SDK_ROOT` 拒收并记录 `ace_impl="auto", race_invocations=0` | prebuilt debug test bin | 0.009s | PASS (<=10.000s) |
| `run_vm::plan146_package_entry_tests::plan157_invalid_impl_env_fails_closed_with_zero_race_trace` | NC-01 非法 `AUTO_UI_IMPL` 拒收并记录 `race_invocations=0, stage="impl_invalid"` | prebuilt debug test bin | 0.010s | PASS (<=10.000s) |
| `run_vm::plan146_package_entry_tests::plan157_auto_impl_ac_lane_refuses_with_isolated_cache_and_zero_race` | NC-04 `auto`×`ac` 返 `aace.desktop/unsupported` + 隔离缓存 + `race_invocations=0`，以及 NC-03 `AUTO_AACE_SDK_DIGEST` TOCTOU 不符拒收 | prebuilt debug test bin | 0.014s | PASS (<=10.000s) |

*复用证据说明*：10 个真实样本的全量扫描台账 `plan-artifacts/plan-157/gap-audit.{json,md}`（`42.501s`）为工作阶段实测原件，本轮复审独立校验了其完整 Schema、摘要字段、`race_invocations == 0` 及审计脚本自检/坏 SDK 反例，未重复 42.5s 全量扫描。

---

## 4. 规范增量与文档改面核对

- **SD-157-01（`docs/design/17-aace-desktop-parity.md` §3 D-04）**：核对通过。文档中缓存命名空间（`cache/aace/<target>/<sdk_digest[..16]>/<engine>` vs `cache/race/<target>/race-default/<engine>`）、`ace-candidate.json` 可选 `aace` 段字段、子进程注入环境变量（`AUTO_UI_IMPL`, `AUTO_AACE_SDK_ROOT`, `AUTO_AACE_SDK_DIGEST`）、`AUTO_UI_ACE_ENTRY_TRACE` 字段及四类 fail-closed 拒绝码与两仓实现逐项一致。
- **SD-157-02（`docs/design/17-aace-desktop-parity.md` §4）**：核对通过。文档中 `aace.desktop-gap-audit/1` 顶层与 `samples[]` 字段与 `scripts/aace_desktop_gap_audit.py` 及落盘 `gap-audit.json` 一致。
- **发布字段**：`supersedes_spec_components: []`、`new_spec_components: []`、`touched_goals: []`；零 legacy `.autoos/specs.json` 写入；正式文档发布与归档归最终 merge。

---

## 5. 非阻塞改进建议与剩余收尾门禁

### 非阻塞观察（建议纳入 Phase 2 / Wave 2 顺带加固）
1. **`run_vm.rs:613` 裸相对文件名边界**：`entry.parent().unwrap_or_else(|| Path::new("."))` 在入参为不含目录的裸文件名（如 `"app.at"`）时返回 `Some("")`，`Command::current_dir("")` 会先报 `aace.aac/spawn: ENOENT` 而未写 trace（仍为 fail-closed 且零 RACE 回落，桌面派发路径均带目录，故非阻塞）；建议后续改为 `.filter(|p| !p.as_os_str().is_empty()).unwrap_or_else(|| Path::new("."))`。
2. **`ace_host.rs:348` 候选 `rel_path` 交叉比对**：`VerifiedAaceCandidate::verify_from_manifest` 已做 `validate_sdk_manifest` 与逐工具 BLAKE3 校验，且派发时仅传 `AUTO_AACE_SDK_ROOT`/`AUTO_AACE_SDK_DIGEST` 由子进程复验；建议在 Phase 2 补充校验 `aace.tools.<key>.rel_path == validated.manifest.tools.<key>.rel_path` 以进一步收紧纵深防御。
3. **`main.rs:110` 裸 `--aace-sdk-root` 旗标**：`--ace-stamp-candidate --aace-sdk-root` 缺取值时当前静默忽略 `aace` 段，建议后续同样改为具名报错。
4. **平台门控扩展**：`p157_stamp_with_aace_sdk_verifies_and_rejects_1b_tamper` 与 `plan157_auto_impl_ac_lane_refuses_with_isolated_cache_and_zero_race` 当前仅在 `#[cfg(all(target_os = "linux", target_arch = "aarch64"))]` 启用，Wave 4 扩展至 Windows/x64 时应补齐对应目标夹具。
5. **既有基线失败项**：`auto-ui-tools` 的 `ace_entry_without_ace_lane_is_named_refusal` 属于 Plan 1316（`24894344`）遗留测试漂移，与本计划无关，建议另案同步清理。

### 剩余未闭环与后续门禁
- `T-04`（L0 `002-counter` AAV 真窗闭环）与 `T-05`（L0 `002-counter` AA2R 真窗闭环）待上游 `auto-lang` 修补 `gap-audit.json` 所冻结的语法/包解析/`widget` HIR 宿主 ABI 缺口并产新冻结 SDK 后继续推进。
- `T-06`（`ace_node_desktop`、`shell-pack` 及默认 RACE 真窗对照全量回归）与 `T-07`（最终独立复审与合入归档）保留至计划收尾阶段；若本阶段先做 scoped landing，须经阶段门禁并保留 `PLAN-157` 处于 `executing`。
