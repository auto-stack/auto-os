# Review: auto-os/PLAN-133 (ACS-06 文件与分享)

- **Verdict**: `pass` (Round 2, 0 P0 / 0 P1 / 0 P2)
- **Reviewer**: Independent read-only subagent (`PLAN-133 Independent Reviewer`)
- **Reviewed Commits**:
  - Round 1 (`needs_fix`): `e207fe6` (6 P1 + 6 P2 findings)
  - Round 2 (`pass`): `b8a599e` (all 12 findings verified resolved, 0 open findings)
- **Release Freeze Check (`release/acs/v0.6.0-rc1/`)**: Untouched (empty diff against `main`).

## Findings Closure Summary

1. **[P1 #1] `self_confirm_denied` on `source_app == target_app` & third-party non-disclosure** — Checked `confirmer == draft.source_app && confirmer != "desktop-host"` first so self-targeting drafts (`017-chat` -> `017-chat`) still require `desktop-host` confirmation; unrelated third parties receive `PrincipalMismatch` with zero draft metadata leakage.
2. **[P1 #2] Principal-scoped `inspect_status`** — Validated `caller` and restricted non-host principals to their own grants, non-expired pending drafts, target-specific committed IDs, and party-scoped audit entries.
3. **[P1 #3] Save-before-delete atomicity, rollback, staged SHA-256 verification & safe dir removal** — Verified staged attachment `byte_len` & `sha256` before commit, persisted state before removing `staged/<draft_id>/` across confirm/expire/cancel, rolled back `target_commit_dir` / `draft_stage_dir` on partial or save error, and routed all removals through `safe_remove_dir_under_root`.
4. **[P1 #4] 128-bit CSPRNG `grant_id` & `draft_id`** — Switched both IDs to `/dev/urandom`-backed `random_hex_128()` and removed `canon_path` from `grant_id` generation completely (eliminating offline host-path dictionary recovery).
5. **[P1 #5] Strict basename validation, full ancestor symlink walk, `0o700`/`0o600` & Unix inode/dev TOCTOU checks** — Rejected leading/trailing whitespace in `safe_display_name`, walked all ancestor components of `state_dir`, re-stated after `AlreadyExists` and enforced `0o700` at every directory level, and enforced `0o600` + Unix `ino/dev` verification on `state.lock` and `read_regular_bounded`.
6. **[P1 #6] Bounded state eviction & finalized caption scrubbing** — Cleared `caption` and `staged_rel_path` on finalized drafts, added `prune_state_locked` bounding grants/drafts/committed IDs while preserving active items, and enforced `<= MAX_STATE_FILE_BYTES` before writing.
7. **[P2 #1–6] Forensic `.corrupt.bak`, `--work-dir` guard, comma-safe `--path`, clock regression, complete security-denial audit & expanded tests** — Added `.corrupt.bak` + deserialized invariant checks, validated `--work-dir`, added repeatable `--path`, rejected `now_ms < created_at_ms` & `u64::MAX` overflow, audited all security denials, rejected bare `/`, allowed `reveal_in_explorer`/`attempt_sibling_access` on `WriteSingleTarget`, aligned plan/spec docs, and expanded unit & E2E tests.

## Verification Results (Spark Linux ARM64, commit `b8a599e`)

- `cargo test --offline -j 6 -p os-desktop -- acs` — **PASS** (`27 passed, 0 failed`, `0.15s`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_fileshare.py --case all` — **PASS** (`7/7`, `0.028s–0.163s` per case, `0` overruns; independently re-run by Reviewer: `7/7 PASS`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_settings.py --case all` — **PASS** (`7/7`, `0` overruns)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_discovery_multidep.py --case all` — **PASS** (`6/6`, `0` overruns)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_discovery.py --case states` & `--case routes` — **PASS** (`2/2`, `0` overruns)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_clipboard.py --case all` — **PASS** (`3/3`, `0.028s`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_screenshot.py --case all` — **PASS** (`3/3`, `0.051s`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_syslog.py --case all` — **PASS** (`2/2`, `0.024s`)
- `python3 scripts/tests/verify_acs_release.py --case assembly` — **PASS** (`2/2`, `0.451s`, `0` overruns)
