# PLAN-148 交付报告 · ACS-05 快查双宿主协调、离线来源与故障隔离（`acs.lookup/1`）

- **状态**：`archived`（独立审查 Round-2 `pass`）
- **路线项**：`ACS-05`
- **验证平台**：Spark Linux ARM64（NVIDIA DGX Spark）
- **关联提交**：实现 `9ffe33d` → 审查修复 `b9ff4a7`

## 1. 交付摘要

1. 在 `host/desktop/src/acs_lookup.rs` 交付 `acs.lookup/1` 宿主协调模块（0 编译警告），接入 `ui-desktop --acs-lookup-op` / `--acs-lookup-verify`：
   - 对齐 `OS-087`（`quick-lookup.fpack/1`）与 `auto-lookup`（`quick-lookup.knowledge/1`）状态闭集与元信息 provenance（`en-zh`、`zh-reference`、`autojade` 全离线约束、许可署名与 `remote_lookup_forbidden` 全路径拦阻）。
   - 实时策略重算、真实 `principal` 绑定（忽略伪造 `claimed_principal`）、单调 `grant_epoch`、跨主体与越权零泄露。
   - 双宿主（`018-book-reader` 与 `auto-input`）会话严格隔离、全路径拒绝 IME 组合态与原始按键流、非抢焦打开与关闭归还精确焦点窗口、单调 `selection_seq` 丢弃迟到与重复回调（零覆写零清空）及在途撤权/对端失验闭环处理。
   - 单源故障隔离（`unavailable`/`corrupt`/`timeout` 不拖垮其他健康来源与宿主）、`reveal` 健康/版本/代次严检、事务性 `seed_entries`、全量不变量校验与 `.corrupt.bak` 隔离、`0o600` 排他锁原子落盘、只读与未授权管理调用零触盘、按主体限额 `issued_refs` 及严格无内容审计。
2. 落盘规范 [docs/specs/shell/acs-lookup.md](../specs/shell/acs-lookup.md) 与可复跑端到端验真脚本 `scripts/tests/verify_acs_lookup.py`（V-01..V-06，含同机 `auto-lookup` 离线规范与三份许可文件核验）。

## 2. 验证结果（Spark Linux ARM64）

- `cargo test acs`：全量通过（0 失败，0 `acs_lookup.rs` 警告）。
- `verify_acs_lookup.py --case all`：**6/6 PASS**（单组 0.10s–0.18s）。
- 独立对抗审查（Round-2，`b9ff4a7`）：**`pass`**（0 P0 / 0 P1 / 0 P2，全部 13 项缺陷实测闭环）。
- 全量 AutoOS ACS 回归（21 套，覆盖 ACS-02/03/04/05/06/07/08/09/10/11/12/13/14/15/16A/16B/20B/21A/21B/21C/22）：**21/21 PASS（0 失败）**。

## 3. 诚实平台边界

- Spark Linux ARM64 已完成宿主协调状态机、离线来源/策略/故障隔离/双宿主切换与多进程并发验真；
- Windows TSF 实机输入法浮窗交互与 Aunix Wayland 原生弹窗渲染保持目标主机签收边界（承接 `OS-087` 原规格所列边界）。
