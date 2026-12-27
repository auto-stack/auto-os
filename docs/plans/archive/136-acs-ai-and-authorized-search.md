---
plan_id: PLAN-136
status: archived                # drafting → executing → execution_done → reviewed → archived
feature_name: acs-ai-and-authorized-search
author: [antigravity]
created_at: 2026-12-27
updated_at: 2026-12-27

# /auto-plan:review 结束时填写：
supersedes_spec_components: []
new_spec_components: [shell/acs-search-ai]
touched_goals: [ACS-10]

affects:
  - host/desktop/src/acs_search_ai.rs
  - host/desktop/src/main.rs
  - docs/specs/shell/acs-search-ai.md
  - scripts/tests/verify_acs_search_ai.py
  - docs/reviews/plan-136.md
  - docs/reports/plan-136.md
  - docs/roadmaps/autoos-capability-system.md
current_step: 5
total_steps: 5
---

# [PLAN-136] ACS-10 AI 与授权搜索（acs-ai-and-authorized-search）

## 变更摘要

落实 [ACS 路线 §4 ACS-10](../../roadmaps/autoos-capability-system.md#acs-07)（AutoAI、Launcher、Notes、Jade 与各数据提供方；先做分来源查询，再评估共享索引）：

1. **分来源授权本地搜索（`host/desktop/src/acs_search_ai.rs`，`acs.search-ai/1`）**：
   - 支持分来源独立提供方（`notes`、`jade`、`launcher`、`downloads`、`settings`），不强建跨仓统一共享索引；
   - 严格按 `(caller, source_id)` 授权表、提供方写入白名单与条目级可见性（`SourceShared` / `PrincipalScoped`）过滤，各来源仅返回当前调用者有权访问的条目，未授权来源与越权写入闭环拒绝零泄露；
   - 默认纯本地查询（`upload_content == false`、`remote_upload_bytes == 0`），任何尝试上传本地查询内容的请求均审计并闭环拒绝（`local_upload_forbidden`）。
2. **调用方隔离缓存与撤权即时清缓存**：
   - 查询缓存严格按 `(caller, source_id, query)` 隔离；一旦对某调用方撤销某来源授权（`revoke_source_access`），立即同步清除该调用方来自该来源的全部缓存结果，后续命中或离线缓存回读均不再返回已撤权条目。
3. **显式启用 AI 协助、可取消流式输出与可核对配额**：
   - AI 默认关闭（`ai_enabled == false`），未显式启用时任何流式请求均以 `ai_not_enabled` 拒绝且零消耗、零上传；
   - 显式启用后经 `start_ai_stream` 签发 CSPRNG `stream_id` 并按预留配额流式产出（`poll_ai_chunk`）；随时可 `cancel_ai_stream` 立即终止，后续旧流拉取一律返回 `stream_cancelled` 并释放未消耗预留配额；
   - `inspect_quota` 严格按主体返回可核对账本（`used_tokens + reserved_tokens + remaining_tokens == quota_limit_tokens`），超额请求以 `quota_exceeded` 拒绝。
4. **安全存储、CLI 与端到端验真**：
   - 私有 `0o700`/`0o600` 目录与状态文件、Unix `(dev, ino)` TOCTOU 校验、内核 `File::try_lock()`、全祖先链符号链接/`..` 拒绝、全量持久化不变量校验与 `.corrupt.bak` 损坏留证、资源上限与无内容审计日志（不记录查询词、条目标题、正文或提示词）；
   - 在 `host/desktop/src/main.rs` 接入 `--acs-search-ai-op` 与 `--acs-search-ai-verify`，提供 `scripts/tests/verify_acs_search_ai.py`（V-01..V-06）。

## 执行任务

- [x] **T-01**: 实现 `host/desktop/src/acs_search_ai.rs`（分来源授权检索、本地零上传、撤权即清缓存、显式启用 AI 流式取消与配额核算、CLI 与单测）。
- [x] **T-02**: 在 `host/desktop/src/main.rs` 接入 `pub mod acs_search_ai;` 与 `--acs-search-ai-op` / `--acs-search-ai-verify`。
- [x] **T-03**: 落盘规范 `docs/specs/shell/acs-search-ai.md` 与端到端验真脚本 `scripts/tests/verify_acs_search_ai.py`（V-01..V-06）。
- [x] **T-04**: 构建 `os-desktop` 并运行全量 Rust `acs` 单测、`verify_acs_search_ai.py` 及全部既有 ACS 回归门禁。
- [x] **T-05**: 独立只读 Review（Round-2 `pass`）、修复全部发现、合并归档、更新 `docs/roadmaps/autoos-capability-system.md`、推送并清理工作树与临时产物。
