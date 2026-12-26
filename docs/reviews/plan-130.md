# Review: auto-os/PLAN-130 (ACS-01 下载服务对账与托管契约统一)

- **Verdict**: `pass` (Round 2, 0 P0 / 0 P1 / 0 P2)
- **Reviewer**: Independent read-only subagent (`PLAN-130 Independent Reviewer`)
- **Reviewed Commits**:
  - Round 1 (`needs_fix`): `26fe82b0336c53fcf0a2d7febf14517897810595` (2 P1 + 3 P2 findings)
  - Round 2 (`pass`): `db0aad920b3ac237116fff1db3a9ab71f698b187` (all 5 findings resolved)
- **Release Freeze Check (`release/acs/v0.6.0-rc1/`)**: Untouched (empty diff against `main`).

## Findings Closure Summary

1. **[P1 #1] Non-managed entry validation & credential collision/shadowing prevention** — Added `_validate_and_partition_existing()`, `_mint_unique_cred()`, global distinctness check, fail-closed post-write `classify_policy()` check, and non-zero CLI error exit in `scripts/fp_provision_downloads_policy.py` (verified in `V-07`).
2. **[P1 #2] Truthful Race-B verification boundary** — Tightened `docs/plans/DEBTS.md` (`ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP`, citing `auto-scape@c53af8d:src/downloads.rs:1682-1696`) and `scripts/tests/verify_acs_downloads.py` to distinguish Spark Linux real `downloads-service` publication + static inspection + modeled rename write vs Windows WebView2 real deferral release target-host signoff.
3. **[P2 #3] Strict `classify_policy()` typing & full managed principal checks** — Validated `operations`/`global_operations`/`dir_scopes` via `_as_str_list()` (zero `TypeError`), enforced required permissions & scopes on `auto-get-center` and `auto-explorer`, and documented POSIX `fcntl.flock` scope accurately.
4. **[P2 #4] Corrupt-JSON policy test & provisioner edge-case suite** — Added `hosted_policy_invalid` corrupt JSON check to `V-06` and full provisioner CLI/negative suite `V-07`.
5. **[P2 #5] Archival status & link hygiene** — All inbound & internal relative links updated upon archiving `docs/plans/archive/130-acs-downloads-reconciliation.md`.

## Independent Verification Results (Spark Linux ARM64, real `downloads-service` from `auto-get 0b49579`)

- `DOWNLOADS_SERVICE_BIN=... python3 scripts/tests/verify_acs_downloads.py --case all` — **PASS** (`7/7`, `0.50s–0.72s` per case, `0` overruns)
- `python3 scripts/tests/verify_acs_release.py --case assembly` — **PASS** (`2/2`, `0.473s`, `0` overruns)
