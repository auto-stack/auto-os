# Delivery Report: PLAN-137 (`ACS-11` 媒体焦点与文档打印输出)

- **Plan**: [PLAN-137](../plans/archive/137-acs-media-focus-and-print-output.md)
- **Spec**: [Shell 规范：ACS-11 媒体焦点与文档打印输出](../specs/shell/acs-media-and-print.md)
- **Review**: [Independent Review (Round-2 `pass`)](../reviews/plan-137.md)
- **Implementation Commits**: `d07ac4f` (initial delivery), `4975ae8` (Round-1 review hardening)

## 1. Delivered Capabilities (Two Independent Acceptance Tracks)

1. **Track A — Media Focus & Session Control (`acs.media-focus/1`, Music & Video)**:
   - Single-focus arbitration (`acquire_focus` transitions previous playing session to `paused_by_focus_loss`; `release_focus` clears focus & pauses without destroying the session).
   - Host media keys (`play`/`pause`/`play_pause`/`next`/`prev`/`stop`, `desktop-host` only) control strictly the single currently focused session (zero mutation to background sessions; `no_active_focus` when unfocused).
   - Active output device change handling (`handle_device_change`): removing an unrelated device leaves playback running; unplugging/removing the active output device pauses safely (`paused_for_device_change`, detaching to `none-detached`) preserving exact `position_ms`, and `device_restored` / `output_switched` recovers seamlessly.
2. **Track B — Pure Library Preview & Platform Print Queue (`acs.print-output/1`, Reader & Editor)**:
   - Pure in-process library preview (`render_document_preview`) for `pdf`/`markdown`/`plain`/`png` with zero queue side effects.
   - Explicit `owner_principal` isolation (`principal_mismatch` across callers), strict payload-checked `(owner_principal, idempotency_key)` deduplication, explicit spooler state-transition table, and fail-closed `unknown_outcome_no_auto_reprint` preventing any automatic reprint on `outcome_unknown` (requiring explicit user confirmation with a fresh key & `replaces_job_id` link).

## 2. Verification Results (Spark Linux ARM64)

| Suite | Result | Overruns | Notes |
|---|---|---|---|
| `cargo test --offline -p os-desktop -- acs` | **36/36 PASS** | 0 | Includes Track A, Track B, and corrupt-state hardening unit tests |
| `scripts/tests/verify_acs_media_print.py --track media` | **4/4 PASS** | 0 | M-01..M-04 independent media focus acceptance |
| `scripts/tests/verify_acs_media_print.py --track print` | **4/4 PASS** | 0 | P-01..P-04 independent print output acceptance |
| Existing ACS Regressions (`search_ai` 6/6, `stickers` 6/6, `ape_sample` 6/6, `fileshare` 7/7, `settings` 7/7, `discovery_multidep` 6/6) | **38/38 PASS** | 0 | Verified against compiled `ui-desktop` |

## 3. Platform Signoff Boundary

- **Spark Linux ARM64**: Both independent tracks (`--track media` and `--track print`) verified end-to-end against compiled `ui-desktop`.
- **Windows AMD64 / Aunix Native Desktop**: Real Windows SMTC / Linux MPRIS hardware key integration and physical CUPS / Windows Spooler printer output remain within target-host signoff scope.
