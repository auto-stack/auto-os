# Delivery Report: auto-os/PLAN-127 (ACS-12 剪贴板统一服务与会话策略)

- **Plan**: [127-acs-clipboard-service.md](../plans/archive/127-acs-clipboard-service.md) (`5/5`, `archived`)
- **Spec**: [docs/specs/shell/acs-clipboard.md](../specs/shell/acs-clipboard.md)
- **Review**: [docs/reviews/plan-127.md](../reviews/plan-127.md) (`verdict: pass`, Round 2)
- **Implementation Commits**: `f424df7` (core) + `3772aa5` (review hardening)

## Delivered Scope

1. **In-session Clipboard Service (`host/desktop/src/acs_clipboard.rs`, `acs.clipboard/1`)**:
   - Typed `ClipboardError` (`Empty`, `UnsupportedFormat`, `PermissionDenied`, `PlatformUnavailable`, `StaleRevision`, `InvalidPayload`) plus backward-compatible `LegacyClipboardAdapter`.
   - Multi-format single entries (`text`, staged PNG `image_png` with full chunk/IHDR/IDAT/IEND/CRC32/64MP/32MB validation, and canonical regular-file `FileRefGrant` with strict least-privilege verification rejecting directories, siblings, and `..` traversal).
   - Strictly monotonic `revision` pinning across internal writes, external OS clipboard overwrites (`sync_external_backend`), and history promotion.
   - Short-lived session image staging with consumer attachment takeover (`takeover_image_attachment`, sanitized single-segment filename, SHA-256 verification) so clearing the clipboard or ending the session deletes staged temp files while saved Notes/Paint attachments remain readable on reopen.
   - Opt-in session-isolated history (`HistoryPolicy::default().enabled == false`), separately authorized (`HistoryManage`), bounded by `max_items` and `max_total_bytes`, supporting pause/delete-one/clear/exit cleanup, and excluding `Sensitivity::Protected` and known private sources.
   - Panel observer fault & panic (`catch_unwind`) isolation with automatic health recovery, and bounded (`MAX_AUDIT_EVENTS = 1024`) content-free structured diagnostic events ready for ACS-14.
2. **Host Verification CLI (`host/desktop/src/main.rs`)**:
   - `ui-desktop --acs-clipboard-verify --work-dir <dir>` exercising Notes/Paint/Explorer workflows on disk with zero GUI/daemon side effects.
3. **Verification Suite (`scripts/tests/verify_acs_clipboard.py`)**:
   - Covers V-01..V-08 end-to-end against the compiled `ui-desktop` binary in `0.03s–0.05s` (well under the `10.000s` per-case gate).

## Verification & Platform Signoff Boundary

- **Spark Linux ARM64 (Verified)**:
  - `cargo test --offline -j 4 -p os-desktop -- acs`: **9 passed; 0 failed** (`0.01s`)
  - `verify_acs_clipboard.py --case all`: **3 passed; 0 failed** (`0.030s`)
  - Regression: `verify_acs_discovery.py` (`states`/`routes`) & `verify_acs_release.py --case assembly` **PASS**, `release/acs/v0.6.0-rc1/` untouched.
- **Target-Host Pending Signoff**:
  - Windows AMD64 native desktop `CF_HDROP`/`CF_DIBV5` cross-process media-bridge interop.
  - Aunix pure Wayland cross-process system clipboard paste.
