# Review: auto-os/PLAN-131 (ACS-02 发现与多依赖冷启动链)

- **Verdict**: `pass` (Round 2, 0 P0 / 0 P1 / 0 P2)
- **Reviewer**: Independent read-only subagent (`PLAN-131 Independent Reviewer`)
- **Reviewed Commits**:
  - Round 1 (`needs_fix`): `3990627` (5 P1 + 4 P2 findings)
  - Round 2 (`pass`): `af18286` (all 9 findings resolved, 0 new findings)
- **Release Freeze Check (`release/acs/v0.6.0-rc1/`)**: Untouched (empty diff against `main`).

## Findings Closure Summary

1. **[P1 #1] `PortLockGuard` OS advisory lock** — Replaced create/unlink lockfile heuristics with kernel-managed `std::fs::File::try_lock()` (`flock` / `LockFileEx`) held in `PortLockGuard` with no unlink on drop and pre-/post-open symlink rejection, eliminating TOCTOU stale-lock races, ABA deletion, and the 30s/60s timeout mismatch.
2. **[P1 #2] `strict_identity` marker & Linux PID-reuse defense** — Added `process_start_time: Option<u64>` (Linux `/proc/<pid>/stat` field 22) to `InstanceMarker`; enforced `marker.port == def.port`, exact `process_start_time` match, and non-empty exact `executable_path` under `strict_identity: true`; fails closed on unsupported non-Linux platforms under `strict_identity: true`.
3. **[P1 #3] `probe_health` HTTP/1.1 hardening** — Enforced overall wall-clock deadline, `EINTR` retry, case-insensitive `Content-Length` early stop, bounded HTTP/1.1 `Transfer-Encoding: chunked` decoding, and strict `"status" == "ok"` check (rejecting missing/non-string status as `NotReady`).
4. **[P1 #4] Orphan child cleanup & symlink/traversal/bounded-read guards** — Kills and reaps `child` if `write_marker_atomic` fails; switched temp marker writes to `OpenOptions::create_new(true)` with atomic sequence counter & symlink target rejection; enforced `validate_safe_scope_dir` in `DiscoveryCoordinator::from_manifest_path`, `PortLockGuard::acquire`, and `write_marker_atomic`; rejected `..` in `cred_ref.path` and enforced regular-file + 64 KiB read cap (`read_regular_file_bounded`) on policy and marker files.
5. **[P1 #5] Reserved keys & up-front static collision/preflight** — Rejected `env_port` override in `def.env` and reserved `<DAEMON>_DAEMON` / `<DAEMON>_DAEMON_PID` keys in `host.env` / `cred_ref.env`; set `env_port` after `def.env` on spawn; added up-front static cross-dep `env_key_collision` and required-dep declaration/principal pre-flight in `resolve_app_launch` before spawning any daemon; removed `prev != dep.daemon` bypass in `audit_manifest`.
6. **[P2 #1–4] Cross-platform, redaction, audit & reaping hygiene** — Added `cfg!(windows)` `.exe` fallback in `resolve_daemon_bin`, manual redacted `fmt::Debug` on `AppLaunchPlan`, duplicate `apps[].id` detection in `audit_manifest`, adjacent `%UNSET%SET%` fix in `expand_env_vars`, and detached `acs-reap-<daemon>` reaper thread for long-lived host processes.

## Verification Results (Spark Linux ARM64, commit `af18286`)

- `cargo test --offline -j 4 -p os-desktop -- acs` — **PASS** (`22 passed, 0 failed`, `0.10s`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_discovery_multidep.py --case all` — **PASS** (`6/6`, `0.005s–0.304s` per case, `0` overruns; independently re-run by Reviewer: `6/6 PASS`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_discovery.py --case states` & `--case routes` — **PASS** (`2/2`, `0` overruns)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_clipboard.py --case all` — **PASS** (`3/3`, `0.018s`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_screenshot.py --case all` — **PASS** (`3/3`, `0.048s`)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_syslog.py --case all` — **PASS** (`2/2`, `0.023s`)
- `python3 scripts/tests/verify_acs_release.py --case assembly` — **PASS** (`2/2`, `0.467s`, `0` overruns)
