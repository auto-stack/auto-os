# Independent Review: PLAN-135 (`ACS-09` 贴图、离线动图联想与共享素材)

- **Plan**: [PLAN-135](../plans/archive/135-acs-stickers-and-shared-media.md)
- **Reviewer**: Independent read-only subagent (`PLAN-135 Independent Reviewer`)
- **Review Rounds**: 2
- **Final Verdict**: `pass` (`0 P0`, `0 P1`, `0 P2`)
- **Reviewed Commits**:
  - Round 1: `1ea348ba030a75601920cdc5b9baf4230ec3b758` → `needs_fix` (`0 P0`, `3 P1`, `3 P2`)
  - Round 2: `5bc808c1044ffbfaf2d8c8eee8a4277f5ab79c92` → **`pass`** (`0 P0`, `0 P1`, `0 P2`)

## Round-1 Findings & Resolution Verification

| ID | Severity | Finding | Fix Verified in `5bc808c` |
|---|---|---|---|
| P1-1 | P1 | `--media-file` checked only leaf `symlink_metadata`, missing ancestor-symlink and `..` rejection. | Added `validate_input_file_no_symlinks` walking every ancestor-to-leaf component and rejecting `..`, symlinks, and non-regular leaves before `read_regular_bounded`. Independently re-probed. |
| P1-2 | P1 | `StateLockGuard::acquire` lacked Unix `(dev, ino)` TOCTOU check & `0o600` chmod on pre-existing lock; `create_private_dir_all` ignored chmod errors / racing symlinks. | Added `(dev, ino)` TOCTOU verification & `file.set_permissions(0o600)` on `stickers.lock` (verified tightening `0o644` → `0o600`); step-by-step `0o700` dir creation with `AlreadyExists` symlink re-stat and error propagation (verified tightening `0o755` → `0o700`). |
| P1-3 | P1 | `validate_id` accepted `.`/`..`; `undo_chat_draft` and `confirm_chat_send_and_verify_recipient` lacked upfront `draft_id` validation and `target_app == "017-chat"` check. | `validate_id` rejects `.`, `..`, and embedded `..`; upfront `draft_id` validation added to both methods; `confirm_chat_send_and_verify_recipient` asserts `receipt.target_app == "017-chat"`. |
| P2-1 | P2 | `PersistedStickerState::session_revisions` was unbounded. | Added `MAX_SESSION_REVISIONS = 256` bounded pruning in `prune_state_locked` while protecting active session revisions. |
| P2-2 | P2 | `--acs-stickers-verify` failed on relative `--state-dir`; spec listed unused `[--scenario <...>]`. | `run_stickers_verify_cli` writes sample export under canonical `svc.state_dir` (relative `--state-dir` verified `rc=0`); aligned `docs/specs/shell/acs-stickers.md` CLI signature. |
| P2-3 | P2 | V-03 reused cancelled association across cancel reasons and skipped `consume_assoc`; grant-revocation playback survival was commented but not exercised. | V-03 mints a fresh active association per cancel reason (`cancelled == 1`) + verifies `consume_assoc` & replay rejection; V-04 & Rust unit test explicitly revoke the ACS-06 grant before confirming/verifying animated GIF playback. |

## Independent Verification Re-Run (Round 2)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_stickers.py --case all` → **PASS (6/6, 0 overruns)**
- Independently re-probed all 6 findings against the rebuilt `ui-desktop` binary in `/tmp` — all resolved with 0 regressions.
