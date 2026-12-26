# Delivery Report: PLAN-116 (ACS-RC · 系统预装与 v0.6 联合验收)

- **Plan**: [PLAN-116 (archived)](../plans/archive/116-acs-studio-delivery.md)
- **Spec (SD-01)**: [docs/specs/release/acs-studio-delivery.md](../specs/release/acs-studio-delivery.md)
- **Joint Release Report**: [docs/reports/acs-studio-v06.md](acs-studio-v06.md)
- **Independent Review**: [docs/reviews/plan-116.md](../reviews/plan-116.md) (`pass`, Round 2 at `cb1c5c92e9`)

## Delivered Artifacts Across Repositories

- **AutoOS (`main`, landed at `cb1c5c92e9` + archive commit)**:
  - Registered `acs-studio` (`id: "acs-studio"`, `repo: "apps/auto-acs-studio"`, `kind: "repo"`, `launch: "ace"`, `ports: [17858, 17859]`, `status: "active"`, zero `daemon`) across `apps.manifest`, `apps.pins.json`, `.gitmodules`, `apps/auto-acs-studio` gitlink (`adf35b22e8`), and `README.md` (preserving `docs/reports/v0.6-app-import.json` unchanged).
  - Synced ACS v0.6 companion pins (`auto-get@0b49579`, `auto-launcher@0d445a2`, `auto-os-config@b319f16`) and pre-existing `auto-calc`/`auto-explorer` pin drift (`verify-app-links.py --metadata-only` 26/26 PASS).
  - Froze `release/acs/v0.6.0-rc1/` (`rc-freeze.json`, `acs-catalog.public.json`, `acs-catalog.internal.json`, `acs-catalog.public.sha256`; public file SHA-256 `8f6974d912d53be608380566a7707df0ae1610b3a89c78a7c5ba5efab7d13b17`, `content_sha256` `5428ba50fa9d952370713622260c7318b24e0a8cbbb39361296499c3a8882373`).
  - Added `scripts/tests/verify_acs_release.py` (`--case assembly|installed|parity|recovery|all`, 14/14 PASS in `39.31s`, max `8.88s`, 0 overruns).
  - Delivered SD-01 `docs/specs/release/acs-studio-delivery.md` and joint release report `docs/reports/acs-studio-v06.md`.
- **auto-os-distro (`main` @ `399564aa89`)**:
  - Added `software/acs-studio-v06.json`, `acs-studio` optional entry in `software/catalog.nix`, and read-only validator `scripts/check-acs-studio-v06.py` while keeping sealed M3.5 D06 `software/m35-release.nix` untouched (`test-m35-release.py` 16/16 PASS).

## Platform Sign-off Summary

- **Spark Linux ARM64**: Verified (`ace-desktop` headless Weston, `os-desktop` CLI `--acs-eval-status` / `--acs-route-replay` / `--launch-installed --verify-only`, plus upstream Vue codegen on `auto-acs-studio@adf35b22e8`).
- **Windows AMD64 / Aunix Linux AMD64 / KVM ARM64**: Explicitly recorded as `platform_pending` for M13+ joint acceptance (zero fabricated sign-off).
- **Scope**: All 8/8 ACS v0.6 formal plans (25/25 tasks) are now archived; `ACS-19` remains out of v0.6 scope.
