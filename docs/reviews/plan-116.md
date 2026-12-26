# Independent Review Record: PLAN-116 (ACS-RC · 系统预装与 v0.6 联合验收)

- **Plan**: [PLAN-116 (archived)](../plans/archive/116-acs-studio-delivery.md) (`plan_revision: 2`)
- **Final Verdict**: **`pass`** (Round 2, 2026-12-26)
- **Reviewed Baseline**:
  - `auto-os` (`plan-116-dev` → `main`): Round 1 `d80283fa668bf308ec6067ed7f564c25c2a782e6` (`needs_fix`: `F-01`, `F-02`, `F-03`) → Round 2 `cb1c5c92e9617b0df3ab8905b8eb8732a3671d50` (`pass`), base `5927836d13e657d359837bff001ebc59ce920298`.
  - `auto-os-distro` (`main`): `399564aa8991faee58d6c8735eb364ad5fb96597` (`software/m35-release.nix` untouched).
  - Prebuilt desktop binary: `ui-desktop` debug (`os-desktop`, Spark Linux ARM64).

## Round-1 Findings & Round-2 Resolution

| ID | Severity | Finding | Resolution in `cb1c5c92e9` |
|---|---|---|---|
| **F-01** | Blocking | `test_v02g` simulated download completed in `0.54s` before Studio Session 1 closed | Replaced sleep loop with `threading.Event` barriers (`dl_started`, `allow_finish`); verified `dl_proc.poll() is None` before Studio opens and after both Studio closes before releasing transfer & verifying SHA-256 |
| **F-02** | Blocking | `test_v04a` rollback did not remove `v0.6.0-rc1` generation or test post-rollback legacy links | Actually removes `v06_root` (`shutil.rmtree`), verifies `user_draft` bytes & SHA-256 preserved, and runs `ui-desktop --acs-route-replay` on `v0.5.0` asserting `["receiver_missing_settings_fallback", "legacy_launch"]` |
| **F-03** | Non-blocking | `test_v02c` route assertions, `test_v02a` unsupported render mode negative check, and Vue codegen provenance wording | Added `st_selected_key == "notes"`, `st_last_req_seq == 3`, `st_nav_notice == "Duplicate request ignored (seq=2)"`, negative `--render-mode unknown` check, and explicit upstream Vue provenance in `rc-freeze.json` / `acs-studio-v06.md` |

## Independent Verification Matrix (Round 2)

| AC | Gate / Command | Result |
|---|---|---|
| **AC-01** | `verify-app-links.py --metadata-only` (26/26), `check-app-submodules.sh --self-test`, `verify_acs_release.py --case assembly` (2/2), `auto-os-distro/scripts/check-acs-studio-v06.py`, `test-m35-release.py` (16/16) | **PASS** |
| **AC-02** | `verify_acs_release.py --case installed` (7/7: `test_v02a`..`test_v02g`, max `8.88s`, 0 overruns) | **PASS** |
| **AC-03** | `verify_acs_release.py --case parity` (3/3: deterministic rebuild, 4-consumer parity via `node` website loader + `ui-desktop --acs-eval-status` + Studio, stale `v0.5.0` rejection across all consumers) | **PASS** |
| **AC-04** | `verify_acs_release.py --case recovery` (2/2: upgrade → offline reopen → actual `v0.6.0-rc1` removal & `v0.5.0` rollback with lossless draft + legacy route replay; fail-closed corrupted catalog, tampered guide digest, prototype draft) | **PASS** |
| **Regression** | `test_acs_catalog.py --case all` (16/16, `0.50s`), `verify_acs_discovery.py --case all` (5/5, `9.17s`) | **PASS** |

- **Total (`verify_acs_release.py --case all`)**: 14/14 PASS in `39.31s` (max case `8.88s`, 0 overruns).
- **Truthfulness & Scope**: Windows AMD64, Aunix Linux AMD64, and KVM ARM64 remain explicitly `platform_pending` for M13+ joint acceptance; `ACS-19` scope excluded; `0` symlinks.
