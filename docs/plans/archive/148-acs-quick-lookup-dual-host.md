# PLAN-148 · ACS-05 快查双宿主协调、离线来源与故障隔离（`acs.lookup/1`）

- **状态**：`in_progress`
- **路线项**：`ACS-05`（[ACS 路线图](../roadmaps/autoos-capability-system.md)）
- **关联基线**：[OS-087 规范](../specs/communication/quick-lookup-featurepack.md)、`auto-lookup@536787c`（`quick-lookup.fpack/1` / `quick-lookup.knowledge/1`）
- **主办仓**：`auto-os`

## 1. 目标与边界

围绕 `OS-087` 与 `auto-lookup` 已交付契约，在 AutoOS 桌面宿主侧交付版本化 `acs.lookup/1` 协调模块、规格文档与可复跑多进程验证套件，在 Spark Linux ARM64 上实证覆盖以下 6 项验收条款：

1. **V-01 离线词典来源与元信息 provenance**：支持 `en-zh` / `zh-reference` 离线词典与可选 `autojade` 知识库；自动按中文/英文选源；每条结果显式携带 `source_id`、`resource_id`、`resource_version`、`locator` 与许可署名；严拒任何远程在线查询或外传（`remote_lookup_forbidden`）；核验同机 `auto-lookup` 离线规范/许可材料完整性（若同级仓存在）。
2. **V-02 实时策略、主体绑定与输入闭集守卫**：调用方 `principal` 严格绑定真实身份（忽略请求体伪造 `claimed_principal`）；`lookup-en-only` / `lookup-cap-only` 越权返 `unauthorized` 且 `items=[]`；错版本返 `version_mismatch`；空白（含全角空格 `\u{3000}`）/ NUL / `>512B` 返 `invalid_input`；未命中返 `not_found`；零重启撤权与重授使旧 `grant_epoch` 立即失效。
3. **V-03 单源故障隔离与对端核验**：`zh-reference` 故障（`Unavailable` / `Timeout` / `Corrupt`）返明确状态与 `items=[]` 且不拖垮 `en-zh`（`en-zh` 持续 `ok`）与宿主；对端未验真（`peer_verified=false`）返自有状态 `peer_unverified` 且不污染宿主面板；恢复健康后立即可用。
4. **V-04 双宿主隔离、选区切换与迟到回调丢弃**：`018-book-reader` 与 `auto-input` 会话严格隔离（禁跨宿主读写/关闭）；`auto-input` 严拒 IME 组合态与原始按键流（`ime_composition_rejected`）；面板恒不抢焦（`steals_focus=false`）且关闭严格归还 `restored_focus_window_id`；快速切换选区递增 `selection_seq`，旧查询迟到回调与在途撤权回调均被丢弃，零错写零闪回。
5. **V-05 知识原文回访（`reveal`）与代次/范围守卫**：仅接受同一主体在当前 `grant_epoch` 下由 `ok` 查询签发的不透明 `(item_id, resource_id, resource_version, locator)`；拒伪造引用、路径穿越、跨主体复用与旧代次（`stale_reference`）；未授权文档绝不占 `10` 项上限名额或泄露存在性。
6. **V-06 持久化健壮性、只读零触盘与无内容审计**：文件锁并发安全与 `0o600` 原子落盘；损坏态自动隔离 `.corrupt.bak`；只读探活/状态查询在空目录零触盘；审计日志恒不含查询词、释义、正文摘录、凭据或宿主绝对路径。

**平台边界声明**：Spark Linux ARM64 实测验证 `acs.lookup/1` 宿主协调、双宿主状态机、实时策略/代次、故障隔离与多进程端到端套件；Windows TSF 实机输入法浮窗与 Aunix Wayland 原生弹窗渲染保持目标主机签收边界。

## 2. 交付清单

- `host/desktop/src/acs_lookup.rs`（`acs.lookup/1` 实现与 Rust 单测）
- `host/desktop/src/main.rs`（接入 `--acs-lookup-op` / `--acs-lookup-verify`）
- `docs/specs/shell/acs-lookup.md`（宿主契约规范）
- `scripts/tests/verify_acs_lookup.py`（V-01..V-06 多进程端到端验真脚本）
- `docs/reviews/plan-148.md`、`docs/reports/plan-148.md` 与 `docs/roadmaps/autoos-capability-system.md` 更新
