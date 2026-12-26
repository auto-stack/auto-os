# Delivery Report: auto-os/PLAN-133 (ACS-06 文件与分享)

- **Plan**: [133-acs-file-and-share.md](../plans/archive/133-acs-file-and-share.md) (`5/5`, `archived`)
- **Spec**: [docs/specs/shell/acs-file-and-share.md](../specs/shell/acs-file-and-share.md)
- **Review**: [docs/reviews/plan-133.md](../reviews/plan-133.md) (`verdict: pass`, Round 2)
- **Implementation Commits**: `e207fe6` (core) + `b8a599e` (review hardening)

## Delivered Scope

1. **Scoped File Picker, Save-As, Open-With & Draft-First Share Service (`host/desktop/src/acs_fileshare.rs`, `acs.fileshare/1`)**:
   - **Least-Privilege Object Grants**: `pick_files` (single & multiple) and `save_file` mint opaque 128-bit CSPRNG-randomized, principal-bound, TTL-expiring `FileObjectGrant` references exclusively for user-selected regular files (`parent_dir_granted == false`); sibling/parent traversal (`parent_dir_not_granted`), cross-principal misuse (`principal_mismatch`), grant expiration/clock regression (`grant_expired`), and revocation (`grant_revoked`) all fail closed; `reveal_in_explorer` delegates to `027-file-manager` without granting parent-directory access to callers.
   - **Explicit Cancel & Open-With Handoff**: Cancel outcomes mint zero grants and leave existing files untouched; `open_with` validates installed/enabled handlers (`018-book-reader`, `auto-scape`, `015-notes`, `017-chat`) and mints a fresh target-scoped `ReadOnly` grant unusable by the caller.
   - **Draft-First Share (`017-chat` & `015-notes`)**: Share requests always enter `pending_user_confirmation` first (`committed_count == 0`); originating source apps cannot self-confirm (`self_confirm_denied`, even when `source_app == target_app`); target/host confirmation verifies staged attachment length & SHA-256, commits an independent durable copy (surviving subsequent grant revocation/expiration), saves state before removing staging (with rollback on error), scrubs finalized captions, and blocks double-confirmation (`draft_already_finalized`); cancel/expiry cleans staging with zero sends/saves.
   - **Defense-in-Depth**: Ancestor-to-leaf symlink & `..` rejection, Unix `ino/dev` TOCTOU verification, `0o700`/`0o600` private permissions, kernel `File::try_lock()`, bounded state eviction, `.corrupt.bak` forensic preservation, principal-scoped `inspect_status`, and content-free audit logging.
   - Wired `--acs-fileshare-op` (with comma-safe repeatable `--path`) and `--acs-fileshare-verify` into `host/desktop/src/main.rs`.
2. **Multi-Process End-to-End Verification (`scripts/tests/verify_acs_fileshare.py`, V-01..V-07)**:
   - Verified with independent OS `ui-desktop` processes (`7/7 PASS`, `0.028s–0.163s` per case, `0` overruns): Reader & Browser picker least-privilege + Explorer reveal, Save-As atomic write/overwrite & cancel, Open-With discovery/handoff/cancel, grant expiry & revocation, Chat & Notes draft-first confirm/cancel/expiry + self-target self-confirm denial + cross-principal status isolation, symlink/traversal/0600/concurrent lock integrity, and content-free audit verification.

## Platform Signoff Boundary

- **Spark Linux ARM64 (Verified)**: `cargo test --offline -j 6 -p os-desktop -- acs` (`27/27 PASS`), `verify_acs_fileshare.py` (`7/7 PASS`), and all existing ACS regressions (`verify_acs_settings.py`, `verify_acs_discovery_multidep.py`, `verify_acs_discovery.py`, `verify_acs_clipboard.py`, `verify_acs_screenshot.py`, `verify_acs_syslog.py`, `verify_acs_release.py`) PASS with `0` overruns; `release/acs/v0.6.0-rc1/` untouched.
- **Windows AMD64 / Aunix Native Desktop (Target-Host Pending Signoff)**: Native Windows `IFileDialog` and Aunix Wayland `xdg-desktop-portal` FileChooser modal dialog interactions remain within the target-host signoff boundary.
