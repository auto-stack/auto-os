# Delivery Report: auto-os/PLAN-132 (ACS-03 设置复用与作用域模块协调)

- **Plan**: [132-acs-settings-reuse.md](../plans/archive/132-acs-settings-reuse.md) (`5/5`, `archived`)
- **Spec**: [docs/specs/shell/acs-settings-reuse.md](../specs/shell/acs-settings-reuse.md)
- **Review**: [docs/reviews/plan-132.md](../reviews/plan-132.md) (`verdict: pass`, Round 2)
- **Implementation Commits**: `27390c5` (core) + `7ca5c46` (review hardening)

## Delivered Scope

1. **Reusable Scoped Settings Service (`host/desktop/src/acs_settings.rs`, `acs.settings/1`)**:
   - Defined shared field schemas & field-level read/write principal ACLs across `desktop`, `reader` (`018-book-reader`), `autoterm` (`auto-term`), and `notes` (`015-notes`).
   - Enforced fail-closed unauthorized field denial (`unauthorized_field`) across read, write, override, and change-event streams; isolated shared vs restricted/private revision lanes so private-only writes never touch plaintext `apps/<mod>/config.at`/`.at.bak`, never leak revision/metadata/sequence gaps to `os-config`, and never trigger phantom `StrictCas` conflicts.
   - Implemented optimistic concurrency with bounded per-field revision history (`field_history`): conflicting writes return structured `RevisionConflict` (`base_value`/`current_value`/`proposed_value`/`current_writer`, redacted for restricted fields) with zero disk mutation; `MergeDisjoint` merges non-overlapping edits atomically under per-module `File::try_lock()`.
   - Implemented component-walked symlink rejection, Unix `0o600`/`0o700` atomic file/dir creation, single-generation `.bak` backup, rollback on partial persistence failure, strict `.corrupt.bak` preservation for corrupt module or event stores, lock-free `catch_unwind`-isolated observer callbacks, and `default -> shared -> local_override` effective view resolution.
   - Enabled offline maintenance of allowed local settings without requiring target products (`018-book-reader`, `auto-term`, `015-notes`) to be running/online.
   - Wired `--acs-settings-op` and `--acs-settings-verify` into `host/desktop/src/main.rs`.
2. **Multi-Process End-to-End Verification (`scripts/tests/verify_acs_settings.py`, V-01..V-07)**:
   - Verified with independent OS `ui-desktop` processes (`7/7 PASS`, `0.027s–0.104s` per case, `0` overruns): Settings Center + Embedded Page two-way refresh, conflict prompting & disjoint merge, unauthorized field & cross-module denial with zero private leakage, offline target maintenance + online readback, 6-process concurrent lock contention (4 commits + 2 expected conflicts, monotonic `event_seq`), effective local override preservation & validation rejection, and lock-free re-entrant observer / corrupt-store / traversal guards.

## Platform Signoff Boundary

- **Spark Linux ARM64 (Verified)**: `cargo test --offline -j 4 -p os-desktop -- acs` (`25/25 PASS`), `verify_acs_settings.py` (`7/7 PASS`), and all existing ACS regressions (`verify_acs_discovery_multidep.py`, `verify_acs_discovery.py`, `verify_acs_clipboard.py`, `verify_acs_screenshot.py`, `verify_acs_syslog.py`, `verify_acs_release.py`) PASS with `0` overruns; `release/acs/v0.6.0-rc1/` untouched.
- **Windows AMD64 / Aunix Native Desktop (Target-Host Pending Signoff)**: Live simultaneous GUI redraw between the `os-config` Settings Center window and embedded in-app settings pages remains within the target-host signoff boundary.
