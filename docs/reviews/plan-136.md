# Independent Review: PLAN-136 (`ACS-10` AI 与授权搜索)

- **Plan**: [PLAN-136](../plans/archive/136-acs-ai-and-authorized-search.md)
- **Reviewer**: Independent read-only subagent (`PLAN-136 Independent Reviewer`)
- **Review Rounds**: 2
- **Final Verdict**: `pass` (`0 P0`, `0 P1`, `0 P2`)
- **Reviewed Commits**:
  - Round 1: `f0af0ce0f7817b311277dadfc708398c9ec251a8` → `needs_fix` (`1 P0`, `4 P1`, `3 P2`)
  - Round 2: `ce096c3c799c027ffb467674005c803523f58908` → **`pass`** (`0 P0`, `0 P1`, `0 P2`)

## Round-1 Findings & Resolution Verification

| ID | Severity | Finding | Fix Verified in `ce096c3` |
|---|---|---|---|
| P0-1 | P0 | `index_source_item` lacked provider-to-source ACL and `PrincipalScoped` owner protection. | Added `is_authorized_source_provider` canonical source-provider mapping + `desktop-host`; non-host callers blocked from spoofing/overwriting `PrincipalScoped` items; audited & rejected (`permission_denied`). |
| P1-1 | P1 | Missing persisted-state invariants allowed empty-chunk panic, `!ai_enabled` poll bypass, `u64` quota overflow, and tampered cache surviving revoke. | Full `validate_loaded_state` checking `source_items`, `source_grants`, `query_cache` key/grant parity, non-empty `chunks` & `emitted_chunks` & exact `tokens_reserved`, `!ai_enabled` no-active-stream rule, and `checked_add` quota conservation (`.corrupt.bak` on any violation); `poll_ai_chunk` guards `!ai_enabled` & `.get(idx)`. |
| P1-2 | P1 | Active `Streaming` count bypassed `MAX_STREAMS`. | Enforced `active_streams < MAX_STREAMS` (129th stream rejected with `resource_limit_exceeded`) and `MAX_PRINCIPALS = 256` on `source_grants`/`quotas`. |
| P1-3 | P1 | `cancel_ai_stream` succeeded on `Completed` streams and logged misleading `"cancelled"` audit entries. | Returns `Err(StreamCompleted)` on `Completed` and `Err(StreamCancelled)` on already-`Cancelled` streams. |
| P1-4 | P1 | `--acs-search-ai-verify` panicked (`.unwrap_err()`) on non-fresh `state_dir`. | Replaced `.unwrap_err()` with explicit `match` returning clean non-panic `Err`. |
| P2-1 | P2 | `atomic_write_private` relied only on `OpenOptions::mode(0o600)`. | Added explicit `f.set_permissions(0o600)` prior to rename. |
| P2-2 | P2 | Empty `--sources` widened query scope; `--chunks` truncated; `LocalUploadForbidden` unaudited. | Rejected empty `--sources` / empty segments; `usize::try_from` for `--chunks`; locked & audited `local_upload_forbidden`. |
| P2-3 | P2 | Plan wording drift (`Public` vs `SourceShared`) and missing negative test coverage. | Aligned terminology, added hardening unit test and expanded `verify_acs_search_ai.py`. |

## Independent Verification Re-Run (Round 2)
- `verify_acs_search_ai.py --case all`: **6/6 PASS (0 overruns)**
- All 5 Round-2 adversarial probe groups (provider ACL, 6 tampered-state payloads, 129th stream cap, cancel completed/double-cancel, non-fresh verify & `--sources` / `--upload` audit): **5/5 PASS**.
