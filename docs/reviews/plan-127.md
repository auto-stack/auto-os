# Review: auto-os/PLAN-127 (ACS-12 剪贴板统一服务与会话策略)

- **Verdict**: `pass` (Round 2)
- **Reviewer**: Independent read-only subagent (`PLAN-127 Independent Reviewer`)
- **Reviewed Commits**:
  - Round 1 (`needs_fix`): `f424df720e3a7a6c7b11cd1ab8baa376ffe25cb3` (3 P1 + 5 P2 findings)
  - Round 2 (`pass`): `3772aa56bdc0856604a2ce6efb698c8a232fdee6` (all 3 P1 and 5 P2 resolved)
- **Release Freeze Check (`release/acs/v0.6.0-rc1/`)**: Untouched (empty diff against `main`).

## Findings Closure Summary

1. **[P1 #1] `end_session` authorization** — Enforced `self.authorize(caller, ClipboardPermission::HistoryManage, "end_session")`, audit logging on denial, `notify_panel_cleared()`, and negative tests (`v09`).
2. **[P1 #2] `takeover_image_attachment` path traversal** — Added `sanitize_filename_stem` (`[A-Za-z0-9_-]`, <=48 chars, fallback `"consumer"`) and single `Component::Normal` check, verified with `"../../evil/escape"` (`v09`).
3. **[P1 #3] External OS clipboard freshness & revision pinning** — Added `sync_external_backend` called in `inspect_preview`, `read_preferred`, and `takeover_image_attachment` so external text overwrites advance monotonic revision and trigger `StaleRevision` (`v09`).
4. **[P2 #4] Strict PNG chunk validation** — Full chunk walk validating bounds, per-chunk CRC32, first/unique `IHDR`, non-zero <=64MP dims, >=1 non-empty `IDAT`, length-0 `IEND` with CRC `0xAE426082`, and zero trailing bytes (`v09`).
5. **[P2 #5] Complete failure-path audit logging** — All error and success paths in `takeover_image_attachment` and `register_private_app` record content-free `ClipboardAuditEvent`.
6. **[P2 #6] Strict regular-file check & service-side verification** — `FileRefGrant::verify_access` enforces `canonical.is_file()`; added `ClipboardService::verify_file_ref_access`.
7. **[P2 #7] Truthful platform boundary** — Plan and spec explicitly document text-bridge integration on Spark Linux ARM64 vs Windows AMD64 `CF_HDROP`/`CF_DIBV5` media-bridge interop and Aunix pure Wayland cross-process paste as target-host pending.
8. **[P2 #8] Hardening & coverage** — Added `catch_unwind` + health recovery on observer callbacks, bounded `MAX_AUDIT_EVENTS = 1024` ring with `audit_dropped_count`, `select_history_revision` missing-revision & backend error handling, metadata pre-check in `LegacyClipboardAdapter::clipboard_image_set`, byte-cap eviction + `register_private_app` tests (`v09`), and removed hardcoded fallback binary path in `verify_acs_clipboard.py`.

## Independent Verification Results (Spark Linux ARM64)

- `cargo test --offline -j 4 -p os-desktop -- acs` — **PASS** (`9 passed; 0 failed` in `0.01s`, 0 warnings in modified files)
- `python3 scripts/tests/verify_acs_clipboard.py --case all` — **PASS** (`3 tests in 0.030s`, 0 overruns)
- `python3 scripts/tests/verify_acs_discovery.py --case states` — **PASS** (`1 test in 0.064s`, 0 overruns)
- `python3 scripts/tests/verify_acs_release.py --case assembly` — **PASS** (`2 tests in 0.514s`, 0 overruns)
