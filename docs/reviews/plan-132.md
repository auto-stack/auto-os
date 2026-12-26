# Review: auto-os/PLAN-132 (ACS-03 设置复用与作用域模块协调)

- **Verdict**: `pass` (Round 2, 0 P0 / 0 P1 / 0 P2)
- **Reviewer**: Independent read-only subagent (`PLAN-132 Independent Reviewer`)
- **Reviewed Commits**:
  - Round 1 (`needs_fix`): `27390c5` (5 P1 + 3 P2 findings)
  - Round 2 (`pass`): `7ca5c46` (all 8 findings verified fixed, 0 new findings)
- **Release Freeze Check (`release/acs/v0.6.0-rc1/`)**: Untouched (empty diff against `main`).

## Findings Closure Summary

1. **[P1 #1] Lock-free observer re-entrancy** — Released per-module `FileLockGuard` before `notify_observers`, switched observers to `Arc<dyn Fn(...)>`, and dropped `self.observers` `MutexGuard` before invoking callbacks; verified re-entrant `read_module` + `subscribe` inside callbacks with zero deadlock or `LockTimeout`.
2. **[P1 #2] Component-walked symlink checks & Unix `0o600`/`0o700` atomicity** — Added `validate_path_no_symlinks` & `create_dir_all_safe` (`0o700` private dirs) rejecting symlinks at `config_root`, every intermediate directory, and leaf files; created private temp/lock files directly with `OpenOptionsExt::mode(0o600)` (zero TOCTOU window) and explicit `ErrorKind::NotFound` matching.
3. **[P1 #3] Shared/private dual revision lanes & zero side-channel leakage** — Isolated `shared_revision` vs `private_revision` + `owner_revision`/`owner_rev_coords`: private-only writes do not touch `config.at`/`.at.bak`, do not bump `shared_revision`/`shared_updated_by`/`shared_updated_at_ms`, do not emit shared `events.jsonl` entries (zero sequence gaps), and do not cause phantom `StrictCas` conflicts for `os-config`; redacted restricted values in `FieldConflict` and `SettingsError::Display`.
4. **[P1 #4] Bounded multi-revision `field_history`** — Replaced flat `previous_values` with bounded `field_history` (`MAX_FIELD_HISTORY = 32`) + `lookup_history_value` so multi-revision stale conflicts report exact `base_value` and `base_revision == 0` / truncated history returns `None`.
5. **[P1 #5] Partial-write rollback & strict `events.jsonl` corruption backup** — Pre-validated downstream paths and rolled back `<module>.json` and `config.at` on `.at` or `events.jsonl` failure; switched `events.jsonl` to strict `parse_events_strict` (backs up malformed logs to `.corrupt.bak` and returns `CorruptStore`; `next_seq` via `.max() + 1`).
6. **[P2 #1–3] Load-time validation, SD-02 lock boundary & Unix symlink tests** — Validated persisted values & field revisions against schema on load (`.corrupt.bak` + `CorruptStore`), documented SD-02 `.at` lock boundary in `docs/specs/shell/acs-settings-reuse.md`, and added real Unix `0o600`/`0o700` & intermediate/leaf symlink tests.

## Verification Results (Spark Linux ARM64, commit `7ca5c46`)

- `cargo test --offline -j 4 -p os-desktop -- acs` — **PASS** (`25 passed, 0 failed`, `0.11s`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_settings.py --case all` — **PASS** (`7/7`, `0.027s–0.104s` per case, `0` overruns; independently re-run by Reviewer: `7/7 PASS`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_discovery_multidep.py --case all` — **PASS** (`6/6`, `0` overruns)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_discovery.py --case states` & `--case routes` — **PASS** (`2/2`, `0` overruns)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_clipboard.py --case all` — **PASS** (`3/3`, `0.020s`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_screenshot.py --case all` — **PASS** (`3/3`, `0.039s`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_syslog.py --case all` — **PASS** (`2/2`, `0.021s`)
- `python3 scripts/tests/verify_acs_release.py --case assembly` — **PASS** (`2/2`, `0.478s`, `0` overruns)
