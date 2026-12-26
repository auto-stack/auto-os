# Delivery Report: PLAN-134 (`ACS-08` APE 只读下载状态项样板)

- **Plan**: [PLAN-134](../plans/archive/134-acs-ape-readonly-sample.md)
- **Spec**: [Shell 规范：ACS-08 APE 只读下载状态项样板](../specs/shell/acs-ape-readonly-sample.md)
- **Review**: [Independent Review (Round-2 `pass`)](../reviews/plan-134.md)
- **Implementation Commits**: `0c68893` (initial delivery), `8495e04` (Round-1 review hardening)

## 1. Delivered Capabilities

1. **5-Way Permission Intersection & Zero Sensitive Data Leakage (`host/desktop/src/acs_ape_sample.rs`, `acs.ape-readonly/1`)**:
   - Strict 5-way intersection: `host_cap ∩ plugin_requested ∩ user_granted ∩ service_policy_cap ∩ resource_scope`.
   - `readonly_host_cap()` permits only `ui.render` and `downloads.status.read` — even if a user approves a plugin requesting `downloads.write`, the host/service caps strip it.
   - `ui.render` alone never exposes download counts; unrecognized plugins and all write/submit/cancel proxy attempts fail closed (`unrecognized_plugin` / `permission_denied` / `write_proxy_denied`).
   - `PluginDownloadProjection` & `StatusItemView` expose only current-principal aggregate counts (`active_count`, `completed_count`, `failed_count`), `service_instance_id`, and allowlisted action `open_native_downloads_panel` — zero credentials, URLs, file paths, task IDs, or browser tab context.
2. **Built-In Panel & Optional Status Item Count Consistency**:
   - Both `BuiltInDownloadPanelView` and `PluginDownloadProjection` project from the exact same current-principal task slice (`queued + running`), isolating other principals and tracking live transitions identically.
   - Declarative status labels reject `<`, `>`, control characters, `javascript:`/`vbscript:`/`data:`, word-bounded inline `on<event>=` handlers, and overlong labels.
3. **Lifecycle, Fault Isolation & Stale Async Callback Fencing**:
   - Hot-update with ungranted permission escalation stages `pending_update` while keeping the active version serving (`pending_approval_required`).
   - Hot-update, rollback (refusing revoked versions and clearing dangling `pending_update`), revocation (blocking rollback/reinstall), panic/markup/action/budget fault isolation (`catch_unwind`), global disable, and service restart (`new_service_instance_id != current`) advance fences so all stale async callbacks drop as `dropped_stale`.
   - Disabling all plugins leaves native built-in downloads 100% functional.
4. **CLI & E2E Benchmark Verification**:
   - Wired `--acs-ape-sample-verify` and `--acs-ape-sample-bench` into `host/desktop/src/main.rs` with strict CLI flag parsing (`parse_cli_flags`).
   - `scripts/tests/verify_acs_ape_sample.py` runs V-01..V-06 against compiled `ui-desktop`, measuring plugins-OFF vs plugins-ON in two isolated OS processes.

## 2. Verification & Benchmark Results (Spark Linux ARM64)

| Suite | Result | Overruns | Notes |
|---|---|---|---|
| `cargo test --offline -p os-desktop -- acs` | **29/29 PASS** | 0 | Includes `acs08_permission_intersection_consistency_lifecycle_and_stale_callback_fences` and `acs08_review_hardening_whitespace_ids_markup_variants_bounds_and_disable_fences` |
| `scripts/tests/verify_acs_ape_sample.py --case all` | **6/6 PASS** | 0 | V-01..V-06 + 14 negative CLI/path/symlink checks |
| Existing ACS Regressions (`fileshare` 7/7, `settings` 7/7, `discovery_multidep` 6/6, `discovery` 5/5, `clipboard` 3/3, `screenshot` 3/3, `syslog` 2/2, `release` 14/14) | **47/47 PASS** | 0 | Verified against compiled `ui-desktop` |

### Spark Linux ARM64 Plugins-OFF vs Plugins-ON Isolated-Process Benchmark (`--iterations 500`)

| Mode | Isolated Process Wall Time | Host/Sample Cold Init (`cold_start_us`) | Per-Call Avg (`avg_call_ns`) | Per-Call P95 (`p95_call_ns`) | Linux `VmRSS` (`rss_kib`) |
|---|---:|---:|---:|---:|---:|
| **Plugins OFF** (`--mode off`, built-in panel only) | `3.0 ms` – `5.7 ms` | `95 us` – `126 us` | `156 ns` – `299 ns` | `144 ns` – `288 ns` | `14,400 KiB` |
| **Plugins ON** (`--mode on`, APE sandboxed status item) | `7.6 ms` – `13.7 ms` | `140 us` – `159 us` | `9,009 ns` – `18,050 ns` | `8,992 ns` – `18,191 ns` | `14,972 KiB` – `14,976 KiB` |
| **Delta (ON vs OFF)** | `+4.6 ms` – `+8.0 ms` | `+33 us` – `+45 us` | `+8.8 us` – `+17.8 us` | `+8.8 us` – `+17.9 us` | **`+572 KiB` – `+576 KiB`** |

## 3. Platform Signoff Boundary

- **Spark Linux ARM64**: Fully verified for compiled `ui-desktop` (`acs.ape-readonly/1`), 5-way permission intersection, zero secret leakage, count consistency, hot-update/approval/rollback/revoke/crash/restart/disable zero-stale-callback fencing, full built-in download continuity with plugins disabled, and real isolated-process OFF vs ON benchmarks.
- **Windows AMD64 / Aunix Native Desktop**: Real AutoScape status-bar GUI rendering and live `.apepkg` runtime host attachment remain within target-host signoff scope.
