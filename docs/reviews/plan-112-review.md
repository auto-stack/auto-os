# [PLAN-112] 独立终审记录 · M3.5 S5b · Spark Linux 与 Aunix ARM64 首发应用集中复验

- **计划**：[112-m35-spark-arm64-joint-revalidation.md](../plans/archive/112-m35-spark-arm64-joint-revalidation.md)
- **计划修订**：`r1`
- **`review_scope`**：`final`
- **结论（Verdict）**：**`pass`**（0 阻断 / 5 非阻断备注；2 项既有跨仓回归与 2 项来宾交互边界如实随交付报告移交责任仓与 `PLAN-1420 T-04`）
- **复审者身份与边界**：独立只读复审子代理（`c3a1bd73-2e40-4051-8d9e-bf6aee68b8f0`），按 `/home/zpm/.agents/skills/auto-plan-review/SKILL.md` 执行。本记录与 Plan §9 复审回执作为文档提交独立落盘，实现 `reviewed_commit` 保持不变。

## 1. 冻结基线

| 项 | 值 |
|---|---|
| 专树 | `/home/zpm/autostack/.wt/os-112/auto-os`（干净，0 符号链接） |
| 分支 | `plan-112-dev` |
| 基线（`auto-os/main`） | `9a1f76e6ccdb19efe99e7941eec910f4a0838ae9` |
| 冻结 `reviewed_commit` | `a25948ac81698c1c8466d1b3499fdf8545861362` |
| 相对基线改动（5 文件） | `docs/plans/112-m35-spark-arm64-joint-revalidation.md`、`docs/reports/plan-112-s5bk-matrix.json`、`scripts/spark_window_probes.py`、`scripts/spark_windows/scenes.json`、`scripts/verify_spark_windows.py`（`+458 / -31`） |
| 历史与遗留卫生 | `docs/reports/plan-105*`、`plan-110*`、`plan-111*` 相对基线零差异；无 `.autoos/specs.json` 写入 |

## 2. 脚本差额核查

- `scripts/spark_window_probes.py`：仅按实际 shell（`fish`）读取 `$status` 替代 `$?`；`ctrl_c_interrupts` 判据（`INT_RC=130`）未弱化。
- `scripts/spark_windows/scenes.json`：为 `028-launcher.a2r` 显式补 `"emitter": "rust-ui"`，保留 `--emitter auto` 首败记录。
- `scripts/verify_spark_windows.py`：为含 `sidecar_lib` 应用构建并传入 `--native-lib` 后核验密封件（普通文件、非符号链接、AArch64、SHA-256 精确匹配）；Cargo JSON 流改为 `.split("\n")`；修复 `observe()` `proc_info` TOCTOU；交互式 `--probe` 激活时移除默认 `AUTO_UI_SCRIPT=10:close`。未削弱任何断言或伪造通过。

## 3. 验收标准映射（AC-01～AC-06）

- **AC-01（版本、差额、工具/包/服务/侧车可追溯）— PASS**：`$R` 关键回执齐全；`PLAN-1445` 已归档（`auto-lang/docs/reports/plan-1445.md`，`pass`，`auto-lang@78868e8867fb` 后仅 4 条文档提交）；AAC `44/44 PASS`（`run-_396emix/results.json`，Driver `8.524s`）引用准确。
- **AC-02（Linux 20 格、OS-105 9/89 与业务核验）— PASS（附 2 项如实披露的跨仓待修回归）**：独立复跑 `verify_spark_windows.py check --root .../linux-r2/run-20` → `{"receipts": 20, "pass": 20, "fail": 0, "business": {"auto-term": "已验"}}`；`plan-105-spark-ledger.json` 复算 `146 = 48 + 9 [64, 66, 70, 75, 77, 79, 141, 143, 145] + 89 (82/6/1)`，`overlap=0`；抽核 `biz-term-sidecar/results.json`、`biz-explorer/summary.json`（`21/23` 首轮 + `a2r-rq-open` 6/6 + 2 瞬态 AV 记载）、`biz-launcher/.../launcher-main.stderr.log`（`app::app:1861:20` `process.spawn`）与 `biz-config/.../client.log`（`[term-engine] rejecting AUTOTERM_ENGINE_DLL override in packaged mode`）。
- **AC-03（Aunix/ARM64 来宾 20 格、原生 Wayland、V-05 与基盘不变）— PASS**：独立复跑 `reconcile_s5bk.py` → `rc=0`、`{"counts": {"blocked": 0, "excluded": 10, "fail": 0, "pass": 10, "unverified": 0}, "ok": true, "total_cells": 20}`；`counter_probe`、`v05_negative_controls`、`linux_s5b_cross_reference` 分列于 20 格之外；全部 5 轮来宾 `result.json`（`desktop-counter-02` `base_after=ae3b9003…`，`desktop-apps-01..04` `base_after=28c14bbb…`）均 `ok=true, exit=0`；`apps-03-summary.json`（含 `os-config` 缺口 #3 闭环与 `orphans=[]`）、`apps-04-summary.json`（`v05.ok=true`, `orphans=[]`）及 `v06-negatives.json`（7/7 `rc=1`）核对一致。
- **AC-04（状态与边界如实分离）— PASS**：2 项跨仓回归与 2 项来宾交互选择器边界（`015-notes` 480×320 裁切 `+`、`027-file-manager` MCP 行节点未触发 `xdg-open`）均明确披露，零计数抵扣、零伪造通过。
- **AC-05（独立核验 V-01～06、反控与清理风险）— PASS**（本次复审）。
- **AC-06（报告、归档、合入与受控清理）— 待 T-08（`auto-plan-merge`）**。

## 4. 发现与非阻断备注

- **阻断发现**：无（0）。
- **非阻断备注**：
  1. `apps-02-summary.json` 中 `rq_matrix[app].ok` 为 `false` 仅因初版 `verify_proc` 对 `readelf -l`/`ss -xHnp` 做了 `[-1200:]` 截断；底层 `adopted=true`、`first_frame=true`、`rq1.exit_rc=0`、`eof_reclaimed=true`、`sha_match=true`、`display_unset=true`、`aarch64=true` 均为真，且 `desktop-apps-03` 已以全量 `verify_proc` 复验 `explorer`/`auto_term`/`os_config`/`launcher` `ok=true`。
  2. `015-notes` 未在 `desktop-apps-03` 重跑修正后的 `verify_proc`（已有 `apps-01/02` `os111-session rc=0`、`sha_match`/`display_unset`/`aarch64` 及多轮 `ro_sha_same=true`/重开 PID）。需在报告中注明。
  3. `apps-03-summary.json` 中 `os_config.saved_transparency` 为 `null`；矩阵准确表述为 UI 切至 `"低"`（`07-progress.png`），报告中须保持一致，不声称来宾落盘持久化读回。
  4. `015-notes`/`027-file-manager` 的 `a2r-independent` `evidence.business_summary` 内含指向 `$L2/biz-notes`/`$L2/biz-explorer` 的范围注记（非 `FORBIDDEN_EVIDENCE_MARKERS`，亦未充当来宾证据），报告中须保持明确区分。
  5. QEMU 引导器 `result.json` 默认保留 `"desktop_interaction": "unverified"`，真实原生 Wayland 交互由 `apps-02/03/04-summary.json` 与截图佐证。

## 5. 冻结文档差额

- **无**：`supersedes_spec_components: []`、`new_spec_components: []`、`touched_goals: []`，无 SD 项，无遗留 `specs.json` 写入。

## 6. 交 T-08（`auto-plan-merge`）关闭的收口项

1. 撰写 `docs/reports/plan-112.md`（纳入上述 2 项跨仓回归、2 项来宾边界、5 条非阻断备注、480×320 视觉观察与 `PLAN-1420 T-04` 交接清单）。
2. 将本计划 `git mv` 归档至 `docs/plans/archive/112-m35-spark-arm64-joint-revalidation.md` 并以干净临时工作树 `git merge --ff-only` 合入 `auto-os/main`（不触碰脏主检出）。
3. 核验零残留进程/挂载与 0 符号链接后安全清理 `plan-artifacts/plan-112`、更新 `.retention/policy.json` → `deleted`、移除专树与分支并落盘 `cleaned` 回执。
