# Delivery Report: auto-os/PLAN-130 (ACS-01 下载服务对账与托管契约统一)

- **Plan**: [130-acs-downloads-reconciliation.md](../plans/archive/130-acs-downloads-reconciliation.md) (`5/5`, `archived`)
- **Reconciled Spec**: [docs/specs/communication/downloads-featurepack-hosting.md](../specs/communication/downloads-featurepack-hosting.md)
- **Debt Ledger**: [docs/plans/DEBTS.md](../plans/DEBTS.md#acs-downloads-contract) (`ACS-DOWNLOADS-CONTRACT` closed; `ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP` filed)
- **Review**: [docs/reviews/plan-130.md](../reviews/plan-130.md) (`verdict: pass`, Round 2)
- **Implementation Commits**: `26fe82b` (core) + `db0aad9` (review hardening)

## Delivered Scope

1. **Cross-Platform Policy Provisioner & Upgrader (`scripts/fp_provision_downloads_policy.py`)**:
   - Schema parity with Windows `scripts/fp_provision_downloads_policy.ps1` (`auto-get-center`, `auto-explorer`, `auto-scape` default unified direct-submit permissions).
   - Preserves existing valid 64-hex credentials and valid non-managed entries; rejects malformed entries and credential collisions/shadowing (fail-closed); POSIX `fcntl.flock` + `0o600` atomic replace; `--check` audit and `--keep-legacy-handoff` migration support.
2. **Real `downloads-service` Reconciliation Suite (`scripts/tests/verify_acs_downloads.py`, V-01..V-07)**:
   - Built and executed against the real `downloads-service` binary from pinned `auto-get 0b49579` on Spark Linux ARM64 (`7/7 PASS`, `0.50s–0.72s` per case, `0` overruns):
     - Unified browser direct-submit + Download Center same-`task_id` control (`pause`/`resume`/`receipt`) + Explorer `403 permission_denied` cross-principal isolation;
     - Legacy handoff-only policy refusal (`403`), retained `/api/handoff/*` compatibility, and live credential-preserving policy upgrade;
     - Fault-injecting TCP proxy lost-reply replay (`request_id` idempotency -> 1 task, 1 file, exact SHA-256; mutated params -> `409 conflict`);
     - `submit_unknown` timeout fallback races: Race A empirically verifies `destination_exists` no-clobber (`1` file); Race B verifies real service publication of `race-b.bin` paired with static inspection of `auto-scape@c53af8d:src/downloads.rs:1682-1696`, filed as `ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP`;
     - Browser mid-flight exit continuation (`1` file), `dir_scopes` enforcement, stopped-service rejection, `DOWNLOADS_HOSTED=1` strict config checks (CLI/missing/corrupt policy), and provisioner edge-case validation.
3. **Reconciled Spec & Debt Closure**:
   - Reconciled `docs/specs/communication/downloads-featurepack-hosting.md` to clearly distinguish default unified direct-submit vs legacy `/api/handoff/*` compatibility and the existing-user upgrade path; closed `ACS-DOWNLOADS-CONTRACT`.

## Platform Signoff Boundary

- **Spark Linux ARM64 (Verified)**: Real `downloads-service` (`auto-get 0b49579`) V-01..V-07 + `verify_acs_release.py --case assembly` PASS; `release/acs/v0.6.0-rc1/` untouched.
- **Windows Target-Host Pending Signoff**: Real Windows WebView2 `DownloadStarting`/`deferral.Complete()` UI interaction & `GetExtendedTcpTable` PID verification (`autoscape_downloads_view`).
