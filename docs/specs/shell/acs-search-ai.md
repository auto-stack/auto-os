# Shell 规范：ACS-10 AI 与授权搜索（`acs.search-ai/1`）

- **状态**：已交付（`PLAN-136`，Spark Linux ARM64 验真通过；Windows/Aunix 实窗 Launcher/AutoAI 渲染与模型推理后端待目标主机签收）
- **责任仓**：`auto-os`（`host/desktop/src/acs_search_ai.rs`）
- **上游路线**：[ACS 系统能力建设路线 §4 ACS-10](../../roadmaps/autoos-capability-system.md#acs-07)
- **关联设计**：[Design 11 AutoOS 系统能力体系](../../design/11-autoos-capability-system.md)

---

## 1. 分来源授权查询与零上传默认

1. **分来源架构**：首版采用按数据提供方分来源查询（`notes`、`jade`、`launcher`、`downloads`、`settings`），不建立跨应用统一共享数据库索引。
2. **双层访问控制**：
   - 来源级 ACL：调用方必须持有目标 `source_id` 的有效授权（`grant_source_access`），显式请求未授权来源返回 `permission_denied`，多来源查询仅查询当前调用方获权来源。
   - 条目级作用域：`PrincipalScoped` 条目仅对所属主体或 `desktop-host` 可见，跨主体零泄露。
3. **默认纯本地零上传**：所有默认本地查询均满足 `local_only == true` 且 `remote_upload_bytes == 0`；任何尝试开启 `upload_content = true` 的本地查询直接以 `local_upload_forbidden` 拒绝。
4. **撤权即清缓存**：查询缓存按 `(caller, source_id, query)` 隔离保存；`revoke_source_access(caller, source_id)` 立即清空该调用方在该来源下的全部缓存项，避免撤权后仍从缓存读出旧结果。

---

## 2. 显式启用 AI 协助、可取消流与配额核对

1. **默认关闭、显式启用**：AI 能力默认处于禁用状态（`ai_enabled == false`）；未显式调用 `set_ai_enabled(true)` 前，任何流式生成请求返回 `ai_not_enabled`，消耗为 `0`。
2. **可取消流式输出**：`start_ai_stream` 校验主体配额后签发 128-bit CSPRNG `stream_id` 并预留上限 token；`poll_ai_chunk` 逐块推进并按实际产出扣减；`cancel_ai_stream` 立即将流置为 `cancelled`、释放未使用的预留配额，且后续所有对该流的 `poll_ai_chunk` 返回 `stream_cancelled`。
3. **可核对配额账本**：每个调用方维护独立配额（`quota_limit_tokens`、`used_tokens`、`reserved_tokens`、`remaining_tokens`、`completed_streams`、`cancelled_streams`），始终满足守恒恒等式 `used_tokens + reserved_tokens + remaining_tokens == quota_limit_tokens`。

---

## 3. 安全存储、CLI 与端到端验真

- 持久化安全：`state_dir` 逐步创建并强制 `0o700`/`0o600` 权限、Unix `(dev, ino)` TOCTOU 校验、内核 `File::try_lock()`、全祖先链符号链接与 `..` 拒绝、`.corrupt.bak` 损坏留证、资源上限与无内容审计日志（不记录查询词、条目标题/正文或提示词）。
- CLI 入口：`ui-desktop --acs-search-ai-op --state-dir <dir> --op <...>` 与 `ui-desktop --acs-search-ai-verify --state-dir <dir>`。
- 端到端脚本：`scripts/tests/verify_acs_search_ai.py`（V-01..V-06）。

---

## 4. 平台签收边界

| 平台 | 已验证范围 | 边界说明 |
|---|---|---|
| **Spark Linux ARM64** | `cargo test -p os-desktop -- acs` 全量单测；`verify_acs_search_ai.py`（V-01..V-06）多进程实测分来源 ACL 与主体隔离、默认纯本地零上传、撤权即清缓存、AI 默认禁用与显式启用、流式取消与配额守恒、损坏恢复与路径/CLI 防护。 | 无外部云端 LLM 推理或 Windows/Wayland Launcher 实窗渲染。 |
| **Windows AMD64 / Aunix 原生桌面** | 分来源授权查询、缓存撤权清除、流取消与配额账本契约已对齐 `acs.search-ai/1`。 | Launcher/AutoAI 实窗流式渲染与真实本地/远端模型推理提供方接入保持在目标主机签收边界内。 |
