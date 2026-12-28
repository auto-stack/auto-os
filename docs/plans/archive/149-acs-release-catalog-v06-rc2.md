# PLAN-149: ACS-16 Release Catalog Refresh (`v0.6.0-rc2`) & Cross-Repo Rollup

- **Status**: archived (3/3)
- **Roadmap**: `ACS-16` ([ACS 系统能力建设路线](../../roadmaps/autoos-capability-system.md#acs-16))
- **Host Repo**: `auto-os`
- **Base Commit**: `1cdc07513d884a5ba53121322b489e536d8dab12` (`origin/main`)
- **Report**: [docs/reports/plan-149.md](../../reports/plan-149.md)

## 1. Goal

Refresh the ACS versioned release capability catalog snapshot from `v0.6.0-rc1` (11 capabilities, 17 records, `fixture`) to an official `v0.6.0-rc2` (`data_class: "release"`, `allow_fixture=False`) snapshot reflecting all delivered Spark Linux ARM64 host capabilities (`PLAN-127`..`PLAN-148`, 20 capabilities) plus the `preview` ACS-19 `studio-codegen` entry (`auto-acs-studio@70aab53b5e`), while preserving `v0.5.0` and `v0.6.0-rc1` frozen artifacts byte-for-byte untouched and honestly tracking Windows AMD64 / Aunix Linux AMD64 as `pending_verification`.

## 2. Tasks

- [x] **T-01**: Author official `release/acs/v0.6.0-rc2/release-input.json` grounded in real `apps.pins.json` commits and real `docs/reports/plan-*.md` SHA-256 digests (zero placeholder commits, zero fabricated non-Spark verdicts), and build deterministic `acs-catalog.public.json`, `acs-catalog.internal.json`, `acs-catalog.public.sha256`, and `rc-freeze.json` via `scripts/build_acs_catalog.py` with `allow_fixture=False`.
- [x] **T-02**: Verify `--verify-public` integrity & file SHA-256, reverse-order rebuild determinism, all three consumer projections (`website`, `settings`, `studio`), full `scripts/tests/test_acs_catalog.py --case all` (16/16), and zero diff on `release/acs/v0.6.0-rc1/`.
- [x] **T-03**: Update `docs/roadmaps/autoos-capability-system.md`, `docs/plans/DEBTS.md` (recording `auto-scape@a81ee7d1cb` progress on `ACS-LENS-NOTES` and `ACS-DOWNLOADS-UNKNOWN-FALLBACK-DUP` while keeping both `open` pending submodule pin bump and Windows signoff), `docs/plans/.next-id` (`149 -> 150`), and write `docs/reports/plan-149.md`.

## 3. Acceptance Contract

1. `release/acs/v0.6.0-rc2/acs-catalog.public.json` passes `build_acs_catalog.py --verify-public` with `--expected-version 0.6.0-rc2` and exact file SHA-256 from `acs-catalog.public.sha256`.
2. `data_class == "release"` builds cleanly with `allow_fixture=False`; reverse-order input yields byte-for-byte identical canonical output.
3. All 21 capabilities (47 records: 22 `supported`, 2 `host_only`, 1 `preview`, 22 `pending_verification`) project cleanly to `website` (21 items), `settings` (21 entries), and `studio` (21 gallery items).
4. `release/acs/v0.6.0-rc1/` and `scripts/tests/fixtures/acs/` remain unmodified; `scripts/tests/test_acs_catalog.py --case all` passes 16/16.
