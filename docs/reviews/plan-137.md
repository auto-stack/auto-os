# Independent Review: PLAN-137 (`ACS-11` 媒体焦点与文档打印输出)

- **Plan**: [PLAN-137](../plans/archive/137-acs-media-focus-and-print-output.md)
- **Reviewer**: Independent read-only subagent (`PLAN-137 Independent Reviewer`)
- **Review Rounds**: 2
- **Final Verdict**: `pass` (`0 P0`, `0 P1`, `0 blocking P2`)
- **Reviewed Commits**:
  - Round 1: `d07ac4f0a1389849131d7efe6e61b7525e2b9eda` → `needs_fix` (`0 P0`, `5 P1`, `3 P2`)
  - Round 2: `4975ae87f7eb59b8f7e28d1ea65b8943d0e4cf50` → **`pass`** (`0 P0`, `0 P1`)

## Round-1 Findings & Resolution Verification

| ID | Severity | Finding | Fix Verified in `4975ae8` |
|---|---|---|---|
| P1-1 | P1 | `submit_print_job` ignored payload mismatch on `idempotency_key` reuse. | Compares `(printer_id, format, document_sha256, page_count, copies)` on idempotency hit; rejects mismatch with `invalid_request` + `"idempotency_key_conflict"` audit. |
| P1-2 | P1 | `report_spooler_status` allowed regressions, self-transitions, and escaping `OutcomeUnknown`. | Enforced explicit transition FSM (`OutcomeUnknown -> Completed|Failed` only); rejected all invalid/regressive transitions with `invalid_request`. |
| P1-3 | P1 | `PrintOutputService::validate_state` lacked reverse `idempotency_index` & job invariants; `total_physical_dispatches_for` panicked on `u32` overflow. | Enforced full bidirectional `jobs <-> idempotency_index` bijection, `replaces_job_id` existence/same-owner/non-self, `page_count`/`copies`/`physical_dispatches == 1`, capacity & audit `seq` invariants, and `saturating_add` dispatch sum. |
| P1-4 | P1 | `MediaFocusService::validate_state` lacked single-`Playing`, focus, and capacity invariants. | Enforced single `Playing` session matching `focused_session_id`, `was_playing_before_device_change` validity, `track_index >= 1`, `MAX_SESSIONS`, and audit `seq` invariants. |
| P1-5 | P1 | `handle_device_change` ignored `device_id` on `DeviceRemoved` / `HeadphonesUnplugged`. | Only pauses & detaches (`none-detached`) when `device_id == active_output_device`; unrelated device removal leaves playback uninterrupted. |
| P2-1 / P2-3 | P2 | `Debug` formatting emitted `"outcomeunknown"`; missing `release_focus` without destroying session. | Added canonical `PrintJobStatus::as_str()`, distinct `"failed_retry_queued"` vs `"explicit_reprint_queued"` audit codes, and `release_focus` method + `--op release_focus` CLI. |

## Independent Verification Re-Run (Round 2)
- `verify_acs_media_print.py --track media`: **4/4 PASS (0 overruns)**
- `verify_acs_media_print.py --track print`: **4/4 PASS (0 overruns)**
- `--acs-media-print-verify --track all`: **PASS** + all adversarial re-probes verified green.
