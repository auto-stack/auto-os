# PLAN-150 Execution & Verification Report: ACS `v0.6.0-rc2` Four-End Sync & Submodule Pin Reconciliation

- **Plan**: [docs/plans/archive/150-acs-v06-rc2-four-end-sync.md](../plans/archive/150-acs-v06-rc2-four-end-sync.md)
- **Date**: 2026-12-28
- **Environment**: Spark Linux ARM64 (`ace-desktop`)
- **Cross-Repo Commits**:
  - `auto-acs-studio`: `7a5b1b844f48eebdcdc605d1dbab64c176c07460` (`PLAN-005` + `PLAN-006`)
  - `auto-lang` (website): `b4a3453cb5d2a0890ee36affd683c7eb0b771fa5`
  - `auto-scape` (pinned submodule): `a81ee7d1cb3e07b9ec1cfcb05e821ed5a36c0de9`
  - Public `v0.6.0-rc2` Snapshot SHA-256 (byte-identical across AutoOS, AutoLang Website, ACS Studio): `ede1da01d361a6bad8d60a667ef827d3927a56b6677db7702261e7566dab5a26` (`content_sha256`: `071ebeb9252d025d2c94b7bb9965f5d997738453a349965976302f29850eb783`)

## 1. Delivered Changes

1. **`auto-acs-studio` (`PLAN-006`, `7a5b1b8`)**:
   - Bundled `resources/catalog/v0.6.0-rc2/{acs-catalog.public.json,acs-catalog.public.sha256}` verbatim from AutoOS while preserving `v0.6.0-rc1` & `v0.5.0`.
   - Expanded `resources/guides/guides-catalog.json` (`0.6.0-rc2`) to all 21 capabilities (`verify_guides.py`: 0 errors; `studio-codegen` honestly marked `unverified` preview).
   - Fixed VM step-budget regression in `src/back/api.at` (`impl_load_catalog` O(N) single-pass `json.parse` + 26 KB slim record projection) and `src/front/app.at` (`SetGuideMode` guarded to `guides` tab); added new category filter chips in `src/front/pages/gallery.at`.
2. **`auto-lang` Website (`b4a3453cb5`)**:
   - Bundled `website/content/acs-catalog/v0.6.0-rc2/acs-catalog.public.json`, promoted `manifest.json` default to `0.6.0-rc2` (`['0.6.0-rc2', '0.6.0-rc1', '0.5.0']`), preserved historical snapshots untouched, and updated `tests/acs-catalog-input.test.mjs` & `tests/acs-capabilities.spec.ts`.
3. **`auto-os` (`PLAN-150`)**:
   - Upgraded `apps/auto-acs-studio` gitlink & `apps.pins.json` to `7a5b1b844f48eebdcdc605d1dbab64c176c07460` and `apps/auto-scape` to `a81ee7d1cb3e07b9ec1cfcb05e821ed5a36c0de9`.
   - Updated `release/acs/v0.6.0-rc2/rc-freeze.json`, `docs/roadmaps/autoos-capability-system.md`, `docs/plans/DEBTS.md`, and added `scripts/tests/verify_acs_v06_rc2_parity.py`.

## 2. Verification Matrix (Spark Linux ARM64)

| Suite | Repo | Result | Notes |
|---|---|---|---|
| `python3 tests/studio_window.py --case all` | `auto-acs-studio` | **11/11 PASS** (62.8s, 0 overruns) | Clean boot 21 caps, Vue codegen, 3-version switch (`0.6.0-rc2`/`0.6.0-rc1`/`0.5.0`) |
| `python3 tests/studio_guides.py --case all` (+ 2nd `offline` pass) | `auto-acs-studio` | **8/8 PASS** (29.9s) + **5/5 PASS** (24.2s) | 21-cap 5-way matrix, real `downloadsfp` Brick ACE+Vue, tamper/privacy guards |
| `python3 tests/studio_flows.py --case exchange` | `auto-acs-studio` | **10/10 PASS** (61.6s, 0 overruns) | Mixed/layout/flow round-trip, 32768/depth-9/security/malformed-edge limits |
| `python3 tests/studio_project_gen.py --case all` | `auto-acs-studio` | **5/5 PASS** (16.5s) | Real `gen-vue` + Wayland ACE boot of generated project, merge diff/rollback, live Studio handlers |
| `node --test tests/acs-catalog-input.test.mjs` + `prepareAcsCatalog()` | `auto-lang` | **6/6 PASS** (137ms) | `default=0.6.0-rc2`, `['0.6.0-rc2:21', '0.6.0-rc1:11', '0.5.0:8']`, tamper/privacy/version-sub rejection |
| `python3 scripts/verify-app-links.py --metadata-only` | `auto-os` | **26/26 PASS** | `auto-acs-studio@7a5b1b8` & `auto-scape@a81ee7d` gitlink/pin exact match |
| `python3 scripts/tests/verify_acs_v06_rc2_parity.py` | `auto-os` | **4/4 PASS** (5.01s) | Real AutoOS + Node website + compiled `ui-desktop --acs-eval-status` (all 3 targets) + Weston ACE Studio window + historical `rc1`/`0.5.0` non-regression + pinned `auto-scape@a81ee7d` |
| `python3 scripts/tests/test_acs_catalog.py --case all` | `auto-os` | **16/16 PASS** (0.54s, 0 overruns) | Catalog builder/verifier full regression |
| `python3 scripts/tests/verify_acs_discovery.py --case all` | `auto-os` | **5/5 PASS** (11.26s, 0 overruns) | Settings & Launcher local discovery against compiled `ui-desktop` |

## 3. Honest Platform & Verification Boundaries

- **Website Playwright/VitePress E2E**: `website/node_modules` is not installed in the offline Spark workspace; `node --test tests/acs-catalog-input.test.mjs` and `prepareAcsCatalog()` were executed directly via Node v24.24.0, while full browser Playwright E2E (`tests/acs-capabilities.spec.ts`) remains pending on a host with `npm install`.
- **Target-host signoff**: Windows AMD64 (including `auto-scape` `#[cfg(windows)]` `advance()` compilation & real WebView2 `autoscape_downloads_view`) and Aunix Linux AMD64 / KVM ARM64 remain honestly marked `pending_verification` in `v0.6.0-rc2` and `open` in `DEBTS.md`.
- **Live dual-app GUI test**: `ACS-LENS-NOTES` stays `open` pending a live desktop GUI integration test between `auto-scape@a81ee7d` and `auto-notes@4e3d47e`.
