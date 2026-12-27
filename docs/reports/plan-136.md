# Delivery Report: PLAN-136 (`ACS-10` AI 与授权搜索)

- **Plan**: [PLAN-136](../plans/archive/136-acs-ai-and-authorized-search.md)
- **Spec**: [Shell 规范：ACS-10 AI 与授权搜索](../specs/shell/acs-search-ai.md)
- **Review**: [Independent Review (Round-2 `pass`)](../reviews/plan-136.md)
- **Implementation Commits**: `f0af0ce` (initial delivery), `ce096c3` (Round-1 review hardening)

## 1. Delivered Capabilities

1. **Per-Source Authorized Local Search (`host/desktop/src/acs_search_ai.rs`, `acs.search-ai/1`)**:
   - Independent per-source providers (`notes`, `jade`, `launcher`, `downloads`, `settings`) with strict canonical provider write ACL (`is_authorized_source_provider`) and `SourceShared` / `PrincipalScoped` visibility enforcement.
   - Default queries are strictly local-only (`local_only == true`, `remote_upload_bytes == 0`); any upload attempt is audited and rejected fail-closed (`local_upload_forbidden`).
   - Caller-scoped query cache is immediately purged upon `revoke_source_access(admin, caller, source_id)` so revoked entries never leak from cache.
2. **Explicitly Enabled Cancellable AI Assist & Verifiable Quota Ledger**:
   - Disabled by default (`ai_enabled == false`, returning `ai_not_enabled` with 0 token usage).
   - Explicit admin enablement (`desktop-host`) allows CSPRNG-identified streams (`start_ai_stream` / `poll_ai_chunk`) bounded by `MAX_STREAMS = 128` and caller quota (`quota_exceeded`).
   - `cancel_ai_stream` (and global `ai_enable=false`) immediately cancels active streams, refunds ungenerated reserved tokens, rejects subsequent polls (`stream_cancelled`), and preserves strict `checked_add` quota conservation (`used_tokens + reserved_tokens + remaining_tokens == quota_limit_tokens`).
3. **Storage Security & CLI Verification**:
   - Private `0o700`/`0o600` directories/files, Unix `(dev, ino)` TOCTOU checks, kernel `File::try_lock()`, full ancestor-to-leaf symlink/`..` rejection, full persisted-state invariant validation with `.corrupt.bak` quarantine, strict `parse_cli_flags`, and content-free audit log.

## 2. Verification Results (Spark Linux ARM64)

| Suite | Result | Overruns | Notes |
|---|---|---|---|
| `cargo test --offline -p os-desktop -- acs` | **33/33 PASS** | 0 | Includes `acs10_per_source_acl_zero_upload_revoke_cache_purge_and_cancellable_ai_quota` & `acs10_review_hardening_provider_acl_corrupt_invariants_stream_caps_and_cancel_states` |
| `scripts/tests/verify_acs_search_ai.py --case all` | **6/6 PASS** | 0 | V-01..V-06 + provider ACL, `--sources` guards, audited upload block, cancel completed/double-cancel & panic-free verify |
| Existing ACS Regressions (`stickers` 6/6, `ape_sample` 6/6, `fileshare` 7/7, `settings` 7/7, `discovery_multidep` 6/6, `clipboard` 3/3, `screenshot` 3/3, `syslog` 2/2) | **40/40 PASS** | 0 | Verified against compiled `ui-desktop` |

## 3. Platform Signoff Boundary

- **Spark Linux ARM64**: Fully verified end-to-end against compiled `ui-desktop` (`acs.search-ai/1`) across per-source ACL, zero-upload local search, instant revoke cache purge, explicitly enabled cancellable AI streams, quota ledger conservation, and storage/CLI security hardening.
- **Windows AMD64 / Aunix Native Desktop**: Real Launcher/AutoAI streaming UI rendering and concrete local/remote model provider backends remain within target-host signoff scope.
