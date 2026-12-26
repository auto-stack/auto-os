# Delivery Report — AutoOS PLAN-114 (ACS-16A · 版本目录与发行快照)

- **Plan**: [PLAN-114](../plans/archive/114-acs-release-catalog.md) (`ACS-16A`, `plan_revision: 1`, `status: archived`, 3/3 tasks)
- **Formal Review**: [docs/reviews/plan-114.md](../reviews/plan-114.md) (Final verdict: `pass`)
- **Landed Commits on `main`**:
  - `9436521` (rebased from `389f255`): `feat(acs): implement release catalog builder, fixtures, tests, and spec (PLAN-114)`
  - `dc50980` (rebased from `b13573d`): `fix(acs): close PLAN-114 review findings F-01, F-02, F-03`
  - `a344012` (rebased from `5294eec`): `docs(review): record PLAN-114 final pass verdict`
- **Canonical Spec Delivered**: [docs/specs/release/acs-catalog.md](../specs/release/acs-catalog.md) (SD-01)

## 1. Delivered Scope

- `scripts/build_acs_catalog.py`: deterministic release catalog builder (`acs.release-input/1` -> `acs.catalog.public/1` + `acs.catalog.internal/1`), 9-tuple uniqueness enforcement, same-version evidence reconciliation, privacy allowlist + local-path scanner, atomic temp-file replacement, strict public verifier, and data-driven consumer projections (`project_for_website`, `project_for_settings`, `project_for_studio`).
- `scripts/tests/fixtures/acs/`: two-version (`0.5.0`, `0.6.0-rc1`), multi-platform (`linux/arm64`, `windows/amd64`, `linux/amd64`) synthetic inputs, independent expected tables, and digest-verified distributable sample snapshots under `snapshots/` (`v0.5.0` file SHA-256 `6a649b4cfcd7be38...`; `v0.6.0-rc1` file SHA-256 `8f6974d912d53be6...`, `content_sha256` `5428ba50fa9d9523...`).
- `scripts/tests/test_acs_catalog.py` & `scripts/examples/read_acs_catalog.py`: V-01 (`parity`), V-02 (`reject`), V-03 (`consumers`) test suite and consumer reader example.

## 2. Verification Summary (Refreshed on Rebased Tip `a344012`)

| Test Scope | Executed / Excluded | Prep | Tests | Total Wall Time | Gate |
|---|---|---:|---:|---:|---|
| `python3 scripts/tests/test_acs_catalog.py --case all` | 10 passed, 0 failed, 0 skipped | 0.000s | 0.2653s | 0.2653s | PASS (max case `0.1171s` <= 10s) |

## 3. Downstream Handoff

Unblocks parallel work on:
- `auto-os/PLAN-115` (`ACS-16B` · 本机可用性、设置与启动定位)
- `auto-lang/PLAN-1465` (`ACS-16C` · 中英文官网能力目录)
- `auto-acs-studio/PLAN-001` (`ACS-17A` · 独立 AutoUI 应用与离线图鉴)

Official candidate release catalog generation from frozen production inputs remains owned by `auto-os/PLAN-116` (`ACS-RC`).
