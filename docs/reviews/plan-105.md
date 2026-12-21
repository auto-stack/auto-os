# PLAN-105 独立终审记录（`T-05` / `AC-04`）

## Round 1 · `needs_fix`（2026-12-21）

- **复审范围**：`review_scope: final`（独立只读上下文，代理 `ffb774e4-6226-4f5b-9252-d0b9749540f2`）
- **被审提交**：`reviewed_commit: f87a4d9212b54759df9cb8b41f5e9900cf0f2547`
- **专树 / 分支**：`/home/zpm/.codex/worktrees/os-105/auto-os`（`codex/os-105`），干净无脏改动；`auto-os` 子模块与 `auto-down` 干净。
- **裁定**：**`needs_fix`**

### 通过项
- `AC-01`（V-01）：`pass`。`test_m35_linux_inventory.py` 9/9 OK（`2.796s`），`inv-r5/snapshot.json` 绑定 `os_revision: 09a90ca8188110ce11389f715ca0488a2a4f85bb`。
- `SD-01`：`pass`。`b139171`/`ffed8bf`/`f87a4d9` 仅触及 `105-m35-spark-apps-acceptance.md`、`plan-105-spark-ledger.json`、`plan-105.md`；未改公共规范与遗留 `specs.json`。
- 台账结构与负控：`test_m35_spark_ledger.py` 7/7 OK（`0.118s`）；`m35_spark_ledger.py check` 退出 0（`29/28/146/113`）；5/5 篡改负控退出 1。
- 哈希与失败日志核对：`libautoterm_core.so`（`0a3a2334…`）、`auto-ui-tool`（`ddc7d19f…`）、`proof.txt`（`2689367b…`）、`r6-cal/probe-ace2.log`（`ListIndex` trap）、6 项 `失败`、1 项 `阻塞`、6 项子集 `未验` 全部与原始日志一致。

### 发现与整改要求
| ID | 级别 | 发现 | 整改要求 |
|---|---|---|---|
| `F-01` | **blocker** | `014-weather` `test_05_concurrent_search_keeps_newest_results` 实为 `skipped 'requires live geocoding'`（`OK (skipped=1)`），却误记为 `5/5 PASS` / `已验` 并声称并发搜索通过 | 改为 `未验`，如实记录 `4/5 PASS / 1 SKIP` 与未执行联网查询/断网恢复重试，更新台账、报告与计划计数 |
| `F-02` | medium | `037-klondike` 与 `036-tetris` 的 `ace_acceptance.py` 未覆盖登记场景全部子项（移牌/非法移动拒绝、暂停恢复/重开），却标为 `已验` | 与 6 款子集 `未验` 应用保持统一口径，降为 `未验` 并注明缺失子断言 |
| `F-03` | medium | `plan-artifacts/plan-105/auto-os/r6-term/` 缺失 `linux_pty`/`pty_lifecycle` 与 live `$SHELL` 回落探测原始日志文件 | 补跑并落盘 `linux-pty-lifecycle.log` 与 `shell-fallback-pty.log` |
| `F-04` | medium | `docs/reports/plan-105.md` 存在断链（`UI-278`）、过时 r2 陈述（§3、§4、§6）及与 r2 分工冲突的回执说明 | 修复链接并同步 §3/§4/§6 至 r6/r7 与 revision-2 规则 |
| `F-05` | low | `r6-term/linux-tests.log` 为 superseded 未配环境变量运行；`105-m35-spark-apps-acceptance.md` §§4 存在预归档链接；`031-paint` 未显式测 OS 只读写入失败；`plan-105.md` §1 需注明 r2 基线 | 标注 `linux-tests.log`、更新归档链接、注明 r2/r5 基线，`031-paint` 同步降为 `未验` 以保持口径一致 |

## Round 2 · `pass`（2026-12-21）

- **复审范围**：`review_scope: final`（聚焦复审，独立只读代理 `ffb774e4-6226-4f5b-9252-d0b9749540f2`）
- **被审提交**：`reviewed_commit: 134224b73a9dae564edfde037b8950de9c269b98`（`codex/os-105` / `main`，工作区与子模块/`auto-down` 干净）
- **裁定**：**`pass`**（`AC-01`..`AC-04`、`SD-01` 全过；`F-01`..`F-05` 全部闭环）
- **实测**：`test_m35_spark_ledger.py` 7/7（`0.076s`）、`test_m35_linux_inventory.py` 9/9（`2.830s`）、`m35_spark_ledger.py check` 退出 0（`0.03s`，`29/28/146/113`，`已验 48 / 失败 6 / 阻塞 1 / 未验 91`，`source_deltas: ['auto-term']`）；`r6-term/linux-pty-lifecycle.log`（7/7 `0.50s` + 1/1 `0.02s`）与 `shell-fallback-pty.log`（5 项全落盘）核验通过；三份文档 0 断链、0 陈旧计数。
- **下一步**：交 `T-06`（merge/closeout，`AC-05`）：记录终审结论、按用户 A1/A2 裁定（不推送远端）完成归档与专树清理。
