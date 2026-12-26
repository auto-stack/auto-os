# Delivery Report: auto-os/PLAN-128 (ACS-13 截图与区域捕获服务)

- **Plan**: [128-acs-screenshot-service.md](../plans/archive/128-acs-screenshot-service.md) (`5/5`, `archived`)
- **Spec**: [docs/specs/shell/acs-screenshot.md](../specs/shell/acs-screenshot.md)
- **Review**: [docs/reviews/plan-128.md](../reviews/plan-128.md) (`verdict: pass`, Round 2)
- **Implementation Commits**: `2b91c08` (core) + `87b53e4` (review hardening)

## Delivered Scope

1. **In-session Screenshot Service (`host/desktop/src/acs_screenshot.rs`, `acs.screenshot/1`)**:
   - Unified selection entry (`Shortcut` / `AppCommand`) across `Region`, `Window`, `SingleDisplay`, and `MultiDisplay`, cleanly separating `SystemScreen` capture from `AppCanvas` export.
   - Mixed-DPI & negative-coordinate multi-display projection with `topology_epoch` staleness rejection, consistent pixel/PNG byte limits, and strict zero-fallback / zero-file-written guarantees on denied or uncapturable targets.
   - Preview editing (`Crop`, `Arrow`, `TextBadge`, opaque `Redact`) with irreversible pixel flattening into pure `IHDR`/`IDAT`/`IEND` PNG (verified by decoding pixels off disk with `decode_flattened_rgba_png`).
   - Four exits: `CopyToClipboard` (wired directly into ACS-12 `ClipboardService`), `SaveAs`, `SendToNotes` (propagating `correlation_id` without modifying clipboard), and `AddToChatDraft` (`sent = false`, without modifying clipboard).
   - `cancel()` leaves ACS-12 clipboard untouched, removes temp files, and restores focus to `previous_focused_window`; target delivery failure preserves the preview session for user re-selection without auto-sending; `Drop` and `end_session` guarantee zero temp-file leaks.
   - Explicit `CaptureGrant` proving one-shot pixels only (no continuous recording, window tree reads, background OCR, or upload) and bounded content-free `ScreenshotAuditEvent` ring ready for ACS-14.
2. **Host CLI & Verification Suite**:
   - `ui-desktop --acs-screenshot-verify --work-dir <dir>` and `scripts/tests/verify_acs_screenshot.py` covering V-01..V-08 end-to-end in `0.043s`.

## Verification & Platform Signoff Boundary

- **Spark Linux ARM64 (Verified)**:
  - `cargo test --offline -j 4 -p os-desktop -- acs`: **14 passed; 0 failed**
  - `verify_acs_screenshot.py --case all`: **3 passed; 0 failed** (`0.043s`)
  - Regression: `verify_acs_clipboard.py` (`0.026s`) & `verify_acs_release.py --case assembly` (`0.499s`) **PASS**, `release/acs/v0.6.0-rc1/` untouched.
- **Target-Host Pending Signoff**:
  - Windows AMD64 native desktop global shortcut + GDI/DXGI live screen capture.
  - Aunix Wayland `xdg-desktop-portal` live compositor screen capture.
