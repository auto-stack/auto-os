# Review: auto-os/PLAN-129 (ACS-14 系统日志统一接入与首批 P0 联合验收)

- **Verdict**: `pass` (Round 2, 0 P0 / 0 P1 / 0 P2)
- **Reviewer**: Independent read-only subagent (`PLAN-129 Independent Reviewer`)
- **Reviewed Commits**:
  - Round 1 (`needs_fix`): `a0d7437145fd9c66866193ee0bd5df6997410a05` (2 P0 + 4 P1 + 4 P2 findings)
  - Round 2 (`pass`): `1c800e1da7a0119c36d4d8c9517e6f9def57ce7e` (all 10 findings resolved)
- **Release Freeze Check (`release/acs/v0.6.0-rc1/`)**: Untouched (empty diff against `main`).

## Findings Closure Summary

1. **[P0-1] Host-only ingestion & correlation linking (`HostIngest`)** — Added `SyslogPermission::HostIngest` granted solely to host principals (`os-shell`, `acs-host`), enforced in `ingest_clipboard_audit`, `ingest_screenshot_audit`, and `link_participant_correlation` (`v06`).
2. **[P0-2] Cross-principal read isolation** — Removed self-enrollment of caller-supplied `correlation_id` in `write_event`; cross-app correlation visibility comes exclusively from host-authorized `linked_correlations` rejecting `"corr-redacted"` (`v06`).
3. **[P1-1] Canonical `caller.app_id` enforcement** — `authorize` rejects untrimmed/non-canonical `caller.app_id`, preventing whitespace revocation bypasses (`v06`).
4. **[P1-2] Host-controlled clock for rate limiting & rotation TTL** — `host_now_ms()` drives timestamps, rate windows, pending export TTL, and rotation TTL pruning; forged `input.timestamp_ms` cannot bypass rate limits (`v02`) or delete segments, and real TTL eviction is verified (`v05`).
5. **[P1-3] Rotation segment numbering across restarts** — `configure_rotation` scans existing `syslog-seg-*.ndjson` numerically to resume `active_segment_idx`, and `prune_rotated_segments` sorts by numeric `u64` index while protecting the active segment (`v05`).
6. **[P1-4] Bounded in-memory tables** — Bounded `linked_correlations` (`MAX_LINKED_CORRELATIONS_PER_APP = 256`) and `pending_exports` (`MAX_PENDING_EXPORTS = 16`, `PENDING_EXPORT_TTL_MS = 300_000`).
7. **[P2-1] Export commit robustness & legacy scoping** — Fixed relative single-component parent check, deferred `preview_token` consumption until after successful `std::fs::write`, and scoped `legacy_excluded_count` to caller visibility & filter (`v03_v04`).
8. **[P2-2] Tightened privacy allowlist** — Disallowed `:` in tokens and expanded `DENIED_PRIVACY_KEYWORDS` (`v01`).
9. **[P2-3] Legacy free-text rate limiting** — Shared `check_rate_limit` applied to `record_legacy_free_text` (`v06`).
10. **[P2-4] §8.4 joint acceptance completeness** — Verified `capture_denied_code`, `syslog_ring_evicted > 0`, `post_full_syslog_ok`, `clipboard_paste_starts_new_corr`, and `copy_rcpt.sha256` absence in exported NDJSON.

## Independent Verification Results (Spark Linux ARM64)

- `cargo test --offline -j 4 -p os-desktop -- acs` — **PASS** (`19 passed; 0 failed`)
- `python3 scripts/tests/verify_acs_syslog.py --case all` — **PASS** (`2 tests in 0.032s`, 0 overruns)
- `python3 scripts/tests/verify_acs_screenshot.py --case all` — **PASS** (`3 tests in 0.048s`, 0 overruns)
- `python3 scripts/tests/verify_acs_clipboard.py --case all` — **PASS** (`3 tests in 0.023s`, 0 overruns)
- `python3 scripts/tests/verify_acs_release.py --case assembly` — **PASS** (`2 tests in 0.481s`, 0 overruns)
