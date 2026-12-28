# PLAN-149 Execution & Verification Report: ACS `v0.6.0-rc2` Release Catalog Refresh

- **Plan**: [docs/plans/archive/149-acs-release-catalog-v06-rc2.md](../plans/archive/149-acs-release-catalog-v06-rc2.md)
- **Date**: 2026-12-28
- **Verification Environment**: Spark Linux ARM64 (`ace-desktop`)
- **Cross-Repo Anchors**:
  - `auto-os`: base `1cdc07513d884a5ba53121322b489e536d8dab12` (`PLAN-127`..`PLAN-148` archived)
  - `auto-acs-studio`: `70aab53b5e7a46f9d6c3a0303a1a83b286444134` (`PLAN-001`..`PLAN-005` archived)
  - `auto-scape`: `a81ee7d1cb3e07b9ec1cfcb05e821ed5a36c0de9` (`ACS-01` & `ACS-21` debt fixes upstream; submodule pin stays `c53af8d` pending dual-repo pin bump & Windows signoff)

## 1. Delivered Snapshot Artifacts

All artifacts generated under `release/acs/v0.6.0-rc2/` with `data_class: "release"` and `allow_fixture=False`:

| Artifact | SHA-256 | Notes |
|---|---|---|
| `release/acs/v0.6.0-rc2/release-input.json` | `7e4b36674e482bb781bba1d0196698cd46371e1135e16952a1404583b6ab5d6f` | Grounded in `apps.pins.json` + real `docs/reports/plan-*.md` SHA-256 digests |
| `release/acs/v0.6.0-rc2/acs-catalog.public.json` | `ede1da01d361a6bad8d60a667ef827d3927a56b6677db7702261e7566dab5a26` | `content_sha256`: `071ebeb9252d025d2c94b7bb9965f5d997738453a349965976302f29850eb783` |
| `release/acs/v0.6.0-rc2/acs-catalog.internal.json` | `e924b285ad2c4b08ff9adf4f1ef0fbcaad12622b4d87cae676dca677ed0d9e14` | Full internal provenance & evidence manifest |
| `release/acs/v0.6.0-rc2/acs-catalog.public.sha256` | matches `acs-catalog.public.json` | Verified via `--verify-public --expected-sha256` |
| `release/acs/v0.6.0-rc2/rc-freeze.json` | — | Cross-repo freeze record pointing to `v0.6.0-rc1` as `previous_version` |

## 2. Capability & Record Inventory

- **Total capabilities**: **21** (11 baseline `v0.6.0-rc1` + 9 newly delivered AutoOS host capabilities + 1 `preview` `studio-codegen` capability)
- **Total records**: **47** across `linux/arm64/ace-desktop`, `linux/amd64/aunix-desktop`, and `windows/amd64/ace-desktop`:
  - `supported`: **22** (Spark Linux ARM64 general capabilities backed by archived plan reports)
  - `host_only`: **2**
  - `preview`: **1** (`studio-codegen` / `ACS-19` on Spark Linux ARM64, backed by `auto-acs-studio@70aab53b5e` `docs/reports/plan-005.md`)
  - `pending_verification`: **22** (Windows AMD64 & Aunix Linux AMD64 honestly unpromoted pending target-host signoff)

## 3. Verification Results

1. **Official build & determinism (`allow_fixture=False`)**: PASS — forward and reverse-ordered input collections produced byte-for-byte identical canonical `acs-catalog.public.json`.
2. **Public integrity check**: `python3 scripts/build_acs_catalog.py --verify-public release/acs/v0.6.0-rc2/acs-catalog.public.json --expected-version 0.6.0-rc2 --expected-sha256 ede1da01d361a6bad8d60a667ef827d3927a56b6677db7702261e7566dab5a26` -> `OK version=0.6.0-rc2 capabilities=21 records=47`.
3. **Consumer projections**:
   - `--project website`: `version=0.6.0-rc2`, `21` items
   - `--project settings --target-os linux --target-arch arm64 --host ace-desktop`: `version=0.6.0-rc2`, `21` entries
   - `--project studio`: `version=0.6.0-rc2`, `21` gallery items
4. **Catalog regression suite**: `python3 scripts/tests/test_acs_catalog.py --case all` -> **16/16 PASS** (`0.544s`, 0 overruns).
5. **Non-regression on frozen `v0.6.0-rc1`**: `git diff release/acs/v0.6.0-rc1/` -> empty (0 bytes modified).

## 4. Honest Platform & Integration Boundaries

- **Spark Linux ARM64** is the verified environment for all 22 `supported` and 1 `preview` records.
- **Windows AMD64**, **Aunix Linux AMD64**, and **KVM ARM64** remain `pending_verification` / `platform_pending` until native target-host signoff.
- Submodule pins (`apps/auto-acs-studio` at `709c3d6`, `apps/auto-scape` at `c53af8d`) were intentionally NOT modified in this catalog-refresh plan; upstream commits (`auto-acs-studio@70aab53b5e`, `auto-scape@a81ee7d1cb`) are tracked in `rc-freeze.json` and `DEBTS.md` for the next joint pin bump.
