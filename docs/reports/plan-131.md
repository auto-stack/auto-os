# Delivery Report: auto-os/PLAN-131 (ACS-02 发现与多依赖冷启动链)

- **Plan**: [131-acs-multi-dependency-discovery.md](../plans/archive/131-acs-multi-dependency-discovery.md) (`5/5`, `archived`)
- **Spec**: [docs/specs/shell/acs-multi-dependency-discovery.md](../specs/shell/acs-multi-dependency-discovery.md)
- **Review**: [docs/reviews/plan-131.md](../reviews/plan-131.md) (`verdict: pass`, Round 2)
- **Implementation Commits**: `3990627` (core) + `af18286` (review hardening)

## Delivered Scope

1. **Multi-Dependency Manifest Extension & Backward Compatibility (`apps.manifest`)**:
   - Added backward-compatible optional `daemon_deps` arrays (ignored cleanly by `auto-ui`'s `OsManifestApp`) for the three ACS-02 sample apps:
     - `015-notes`: `[{ "daemon": "015-notes", "required": true }, { "daemon": "013-todo", "required": false }]`
     - `016-calendar`: `[{ "daemon": "013-todo", "required": false }]`
     - `018-book-reader`: `[{ "daemon": "015-notes", "required": false }, { "daemon": "auto-lookup", "required": false }]`
   - Preserved existing single-dependency apps (`027-file-manager`, `auto-get`, etc.) untouched with automatic `legacy_single_dep` fallback.
2. **Desktop Multi-Dependency Discovery & Cold-Start Coordinator (`host/desktop/src/acs_discovery.rs`, `acs.discovery/1`)**:
   - **At most one active instance per scope** `(user, instance_key, port, data_root)` coordinated by kernel advisory `std::fs::File::try_lock()` (`flock`/`LockFileEx`), in-lock bounded HTTP/1.1 `/api/health` probing (supporting `Content-Length` and `Transfer-Encoding: chunked`, strict `status == "ok"`), atomic `create_new` instance markers (`port-<p>.instance.json`), and Linux `/proc/<pid>/stat` `process_start_time` PID-reuse verification.
   - **Optional degradation vs required refusal**: missing/offline/unhealthy optional dependencies degrade cleanly (`optional_degraded`) with stale env keys stripped via `strip_env_keys` so primary app launch is never blocked; required failures and static/runtime cross-dependency env-key collisions (`env_key_collision`) fail closed before spawning.
   - **Strict guardrails**: explicit rejection of wrong version (`wrong_interface`), ungranted/missing principal (`principal_denied` / `credential_unavailable`), scope mismatch (`instance_scope_mismatch`), unmanaged/PID-reused/binary-mismatched strict instances (`stale_or_unmanaged_instance`), secret-like public env keys/values (`secret_in_public_env`), and path traversal/symlinks; zero raw credentials in JSON or `Debug` output; dead managed PID stale markers reclaimed with incremented `generation`.
   - Wired `--acs-discovery-audit` and `--acs-discovery-resolve` CLIs into `host/desktop/src/main.rs`.
3. **Real Child-Process Cold-Start Verification & Assembly Audit (`scripts/tests/verify_acs_discovery_multidep.py`)**:
   - Verified V-01..V-06 against the real compiled `ui-desktop` binary spawning real OS HTTP child daemons (zero pre-started services, `6/6 PASS`, `0.005s–0.304s` per case, `0` overruns): sequential & concurrent cold-start of `015-notes`, `016-calendar`, `018-book-reader` (`spawn_count == 1`), optional degradation & required refusal, negative guardrails + dead-PID generation-2 recovery, legacy `027-file-manager`/`auto-get` single-dep preservation, and real repository `apps.manifest` audit.
   - Accounted for the coverage boundary of `scripts/tests/verify_autotodo_assembly.py` (Windows-only `D:/autostack` paths + manual pre-spawn of `work-items-service.exe`).

## Platform Signoff Boundary

- **Spark Linux ARM64 (Verified)**: `cargo test --offline -j 4 -p os-desktop -- acs` (`22/22 PASS`), `verify_acs_discovery_multidep.py` (`6/6 PASS`), and all existing ACS regressions (`verify_acs_discovery.py`, `verify_acs_clipboard.py`, `verify_acs_screenshot.py`, `verify_acs_syslog.py`, `verify_acs_release.py`) PASS with `0` overruns; `release/acs/v0.6.0-rc1/` untouched.
- **Windows AMD64 Native Desktop (Target-Host Pending Signoff)**: Real Windows desktop GUI window cold-start, `GetExtendedTcpTable` port-PID inspection, and `%APPDATA%` live host verification remain within the Windows target-host signoff boundary.
