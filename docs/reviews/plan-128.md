# Review: auto-os/PLAN-128 (ACS-13 截图与区域捕获服务)

- **Verdict**: `pass` (Round 2, 0 P0 / 0 P1 / 0 P2)
- **Reviewer**: Independent read-only subagent (`PLAN-128 Independent Reviewer`)
- **Reviewed Commits**:
  - Round 1 (`needs_fix`): `2b91c084a7e6dc110cc767b7fe9593d2f7f78eeb` (4 P1 + 2 P2 findings)
  - Round 2 (`pass`): `87b53e4798955c9568d995b541844100eb7b661a` (all 4 P1 and 2 P2 resolved)
- **Release Freeze Check (`release/acs/v0.6.0-rc1/`)**: Untouched (empty diff against `main`).

## Findings Closure Summary

1. **[P1-1] Delivery audit completeness** — Replaced all bare `?` early returns in `deliver_save_as`, `deliver_send_to_notes`, and `deliver_add_to_chat_draft` with explicit `match` + `self.record_audit(...)`.
2. **[P1-2] Capture pixel/byte limit parity** — Enforced `MAX_IMAGE_BYTES` and `validate_png_bytes(&preview_png)` inside `capture_to_preview` before writing any temp file or storing the preview session (`v09` verified 0 leftover files).
3. **[P1-3] Path traversal validation across all file exits** — Added `Component::ParentDir` checks (and `file_name().is_some()`) with audit logging in `deliver_send_to_notes` and `deliver_add_to_chat_draft` (`v09`).
4. **[P1-4] Temp preview integrity & teardown cleanup** — `apply_preview_edit` propagates & audits disk-refresh failures (unlinking stale unredacted preview), `capture_to_preview` unlinks partial files on write failure, and `ScreenshotService` implements `Drop` and `end_session` (`v09`).
5. **[P2-1] Geometry & numeric bounds hardening** — Enforced non-zero rects in `LogicalRect::intersects`, non-zero window rects in `CaptureTarget::Window`, checked integer conversions in `MultiDisplay`, and `DisplaySurface::validate_surface()` before sampling.
6. **[P2-2] Chat draft filename collision & coverage** — Added `safe_corr` to chat draft image filenames, expanded `v09` (`EditOp::Crop`, `MultiDisplay`, `Window`, `AppCanvas`, traversal, oversized capture, `Drop`), and added on-disk `notes-direct-receipt.json` + `draft-room-42.json` verification in `verify_acs_screenshot.py`.

## Independent Verification Results (Spark Linux ARM64)

- `cargo test --offline -j 4 -p os-desktop -- acs` — **PASS** (`14 passed; 0 failed`, 0 warnings in modified files)
- `python3 scripts/tests/verify_acs_screenshot.py --case all` — **PASS** (`3 tests in 0.043s`, 0 overruns)
- `python3 scripts/tests/verify_acs_clipboard.py --case all` — **PASS** (`3 tests in 0.026s`, 0 overruns)
- `python3 scripts/tests/verify_acs_release.py --case assembly` — **PASS** (`2 tests in 0.499s`, 0 overruns)
