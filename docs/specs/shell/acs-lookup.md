# `acs.lookup/1` · 快查双宿主协调、离线来源与故障隔离规范

- **状态**：active（由 AutoOS `PLAN-148` / `ACS-05` 交付）
- **上游协议对齐**：`quick-lookup.fpack/1`（[OS-087](../communication/quick-lookup-featurepack.md)）、`quick-lookup.knowledge/1`（`auto-lookup`）
- **宿主入口**：`ui-desktop --acs-lookup-op <op> ...` / `--acs-lookup-verify`

## 1. 角色与隔离边界

| 主体 | 允许操作 | 边界约束 |
|---|---|---|
| `desktop-host` / `auto-lookup` | `register_source`、`set_source_health`、`set_policy`、`set_peer_verified`、`seed_entries`、`status`、`get_audit` | 仅宿主与快查提供方具备管理与策略维护权；普通应用调用管理操作一律返 `unauthorized` 且零状态变更 |
| `018-book-reader`（兼容 `auto-reader`） | `capabilities`、`lookup`、`reveal`、`begin_lookup`、`complete_lookup`、`dismiss_panel`、`get_host_state` | 仅可读写本主体会话与获准来源；不可干预 `auto-input` 会话 |
| `auto-input` | 同上 | 仅接收已提交或显式选中的查询文本；严拒 IME 组合态（`is_ime_composing=true`）与原始按键流（`raw_keystroke_stream=true`）；面板恒不抢焦（`steals_focus=false`） |

## 2. 状态闭集与输入守卫

响应状态严格区分，互不混淆：

- `ok`：唯一允许携带非空 `items` 的状态；单次最多 10 项，`truncated` 仅基于获准集合计算。
- `not_found`：输入合法、来源健康且已授权，但无匹配词条；`items=[]`。
- `invalid_input`：`request_id` 为空/含 NUL/`>128B`，或 `text` 含 NUL / 去除 Unicode 空白（含 `\u{3000}`）后为空 / UTF-8 `>512B`，或单次指定未知/多来源；`items=[]`。
- `unauthorized`：未知主体、无对应操作/来源授权、跨宿主访问或伪造管理调用；`items=[]`。
- `version_mismatch`：契约版本不在 `acs.lookup/1`、`quick-lookup.fpack/1`、`quick-lookup.knowledge/1` 对应来源范围内；`items=[]`。
- `source_unavailable`：目标来源文件缺失、离线不可用或数据损坏；仅影响故障来源，其他健康来源不受影响；`items=[]`。
- `timeout`：目标来源查询超时；宿主保持完好；`items=[]`。
- `peer_unverified`：对端核验失败（对齐 `ql-broker`）；由宿主产生，不启动或污染面板；`items=[]`。
- `stale_reference`：`reveal` 或在途回调的 `grant_epoch` 过期或引用无效；`items=[]`。
- `cancelled`：选区切换或面板关闭导致旧查询作废。
- `remote_lookup_forbidden`：拒绝任何在线/远程 URL 来源或远程上传查询。
- `ime_composition_rejected`：拒绝 IME 未提交组合串或原始按键流。

## 3. 主体绑定、实时策略与 `grant_epoch`

- 每次调用均基于实时持久化策略重算权限；请求体若携带与真实 `caller` 不符的 `claimed_principal`，宿主严格忽略伪造主体并在响应中返回真实 `principal`。
- 修改某主体的 `operations`、`sources` 或删除/重授条目时，该主体的不透明 `grant_epoch` 单调递增；旧代次引用在重新授权后亦永久失效，必须重新查询获取新引用。
- 在途查询完成（`complete_lookup`）前再次复核当前策略与 `grant_epoch`；若在途撤权则丢弃结果并清空面板，不展示过期内容。

## 4. 双宿主选区切换、焦点与故障隔离

- 每次 `begin_lookup` 递增本宿主单调 `selection_seq`，使先前挂起请求进入作废状态。
- `complete_lookup` 严格校验 `(host_principal, request_id, selection_seq)` 与 `panel_open`；迟到旧回调返回 `dropped_stale_result=true` 且零状态覆写。
- 面板开启恒为 `steals_focus=false` 并记录 `focus_window_id`；`dismiss_panel` 关闭面板并显式归还 `restored_focus_window_id`。

## 5. 持久化、损坏隔离与无内容审计

- 状态文件 `<state_dir>/acs-lookup-state.json` 受排他文件锁（`.acs-lookup.lock`）保护，采用临时文件 + 原子替换写入（Unix `0o600`）。
- 加载时全量校验不变量（schema 版本、全离线约束、单调序号/代次、合法来源与会话边界、无控制字符、审计无正文泄露）；非法或损坏 JSON 自动隔离为 `.corrupt.bak` 并以干净基态恢复。
- 只读操作（`status`、`capabilities`、`get_host_state`、`get_audit`）在无状态文件时不创建目录或落盘（零触盘）。
- 审计条目仅记录 `seq`、`caller`、`action`、`source_id`、`status`、`items_count`、`text_bytes_len`，严禁记录查询文本、词条释义、知识摘录、凭据或宿主路径。
