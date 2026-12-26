# Delivery Report: auto-os/PLAN-129 (ACS-14 系统日志统一接入与首批 P0 联合验收)

- **Plan**: [129-acs-syslog-and-p0-joint.md](../plans/archive/129-acs-syslog-and-p0-joint.md) (`5/5`, `archived`)
- **Spec**: [docs/specs/shell/acs-syslog.md](../specs/shell/acs-syslog.md)
- **Review**: [docs/reviews/plan-129.md](../reviews/plan-129.md) (`verdict: pass`, Round 2)
- **Implementation Commits**: `a0d7437` (core) + `1c800e1` (review hardening)

## Delivered Scope

1. **Structured Session Syslog Service (`host/desktop/src/acs_syslog.rs`, `acs.syslog/1`)**:
   - Host-attested `source` from canonical `CallerContext.app_id`, dedicated `HostIngest` permission for cross-capability audit ingestion (`ACS-12` / `ACS-13`) and bounded host-linked participant correlations (`link_participant_correlation`).
   - Strict privacy allowlist rejecting paths, query URLs, credentials, colons, and free-form body text, mirroring allowlisted summaries into the existing AutoUI 1000-entry ring (`auto_ui_runtime::ui::syslog::push`).
   - Non-blocking writes under host-controlled clock sliding-window rate limiting (`rate_dropped_total` / `rate_dropped_by_source`), bounded ring FIFO eviction (`ring_evicted_count`), and opt-in user-scoped bounded local rotation (OFF by default, resuming numeric segment IDs across restarts, TTL + total byte pruning, `clear_persisted_logs()`).
   - Principal-isolated queries (`ReadOwn` vs `ReadCrossApp`), mandatory preview-before-export (`preview_export` -> bounded/expiring single-use `preview_token` -> `commit_export`), and default exclusion of unreviewed legacy free-text entries.
2. **Design 11 §8.4 P0 Joint Acceptance (`ui-desktop --acs-p0-joint-verify` & `scripts/tests/verify_acs_syslog.py`)**:
   - Exercises real `ClipboardService` (ACS-12) + `ScreenshotService` (ACS-13) + `SyslogService` (ACS-14) with `ape_plugins_enabled = false`: mixed-DPI dual-monitor crop + irreversible redaction + copy -> Notes/Paint takeover -> clear clipboard -> reopen Notes intact + cancel, capture denied, stale clipboard revision, target exit, disk write failure, syslog ring full & rate limit + correlation failure-step localization + exported NDJSON zero-leak verification (zero canaries, paths, or content hashes).

## Verification & Platform Signoff Boundary

- **Spark Linux ARM64 (Verified)**:
  - `cargo test --offline -j 4 -p os-desktop -- acs`: **19 passed; 0 failed**
  - `verify_acs_syslog.py --case all` (syslog + §8.4 joint): **2 passed; 0 failed** (`0.032s`)
  - Regression: `verify_acs_screenshot.py` (`0.048s`), `verify_acs_clipboard.py` (`0.023s`), `verify_acs_release.py --case assembly` (`0.481s`) **PASS**, `release/acs/v0.6.0-rc1/` untouched.
- **Target-Host Pending Signoff**:
  - Windows AMD64 native desktop live capture/clipboard/syslog end-to-end signoff.
  - Aunix Wayland live desktop capture/clipboard/syslog end-to-end signoff.
