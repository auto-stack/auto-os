# PLAN-154 Execution & Verification Report: ACS-15 Pilot Group 2 (`download-brick`: `auto-get` → `auto-explorer`, `auto-acs-studio`)

- **Plan**: [docs/plans/archive/154-acs15-download-brick-pilot.md](../plans/archive/154-acs15-download-brick-pilot.md)
- **Date**: 2026-12-30
- **Environment**: Spark Linux ARM64 (`ace-desktop`)
- **Cross-Repo Commits**:
  - `auto-get`: `8159d543df6cdb2ec9a2fb6cae794bd3da084821` (`downloadsfp` → `download-brick` v0.2.0 + thin `FpDownload*` wrappers)
  - `auto-explorer`: `4980c462c657ebb54da08672154d0ed147534a57` (`dep download_brick` + `DownloadButton` + `DownloadList` + `tools/portable/build_portable.py`)
  - `auto-acs-studio`: `0b82521398ec1763ed9c399cce7befa5ac819960` (`dep download_brick`, `brick-locks.json`, `guides-catalog.json`, `brick_preview.at`, `registry.at`, `store.at` `canonical_brick_id` legacy `FpDownload*` live-callback compat)

## 1. Delivered Changes & Key Empirical Toolchain Findings

1. **Empirical ACE `app lane` Finding**:
   - Package manifests (`pac.at` & `package.at`) use canonical kebab-case `"download-brick"` (`version: "0.2.0"`, `namespace: "downloads"`).
   - Full-stack AutoUI apps with `src/back/api.at` (`auto-explorer`, `auto-acs-studio`) compile on ACE `app lane`, whose strict `use` identifier parser rejects hyphens (`-`) in `use` module paths. Declaring `dep download_brick` + `use download_brick.download_*` works seamlessly across **all three** lanes (`gen-vue`, ACE `desktop lane`, and ACE `app lane`), while `dep downloadsfp` + `use downloadsfp.fp_download_*` remains 100% compatible across all three lanes.
   - Pre-migration `use fpack.fp_download_*` (matching old `package.at` `name: "fpack"`) stays compatible in `gen-vue`, while ACE `app lane` validates `package.at` identity (`"download-brick"`), resolved cleanly by removing `auto-explorer`'s redundant `use { package: fpack ... }` in lockstep.
2. **`auto-get` (`8159d54`)**:
   - Upgraded `src/front/components/{pac.at,package.at}` to `name: "download-brick"`, `version: "0.2.0"`.
   - Added canonical `download_button.at` (`DownloadButton`), `download_progress.at` (`DownloadProgress`), and `download_list.at` (`DownloadList`, keeping `back.api:FpTaskView` host struct contract intact).
   - Refactored `fp_download_{button,progress,list}.at` into thin zero-duplication wrappers with no local `on` arms (preserving Vue emit forwarding and native ACE bubbling).
   - Migrated `src/front/app.at` to `DownloadList`/`DownloadProgress`; preserved `downloads.fpack/1`, `/api/fp/`, and `DOWNLOADS_FP_CRED` verbatim (zero `.brick/*` leaks); added `tests/verify_download_brick_migration.py`.
3. **`auto-explorer` (`4980c46`) & `auto-scape` Compat**:
   - Migrated `pac.at` (`dep download_brick`), `src/front/app.at` (`DownloadButton`, `DownloadList`), and `tools/portable/build_portable.py` (`deps/download_brick`), preserving `daemon: "auto-get"` and `src/back/downloads.at` (`downloads.fpack/1`); added `tests/verify_download_brick_consumer.py`.
   - Confirmed `auto-scape` (`a81ee7d`) has zero `downloadsfp`/`FpDownload` UI references and continues sharing tasks over `downloads.fpack/1`.
4. **`auto-acs-studio` (`0b82521`)**:
   - Migrated `pac.at`, `resources/bricks/brick-locks.json` (`download_brick` / `download-brick@0.2.0` / `auto-get@8159d54`), `src/front/components/brick_preview.at`, `src/front/bricks/registry.at`, `src/front/store.at`, `src/front/pages/composer.at`, `src/front/app.at`, `src/back/api.at`, `resources/guides/guides-catalog.json` (with recomputed `snippet_sha256`/`snippet_rt_hash`), `tests/examples/downloads_brick_sample/`, and all 4 Brick/Guide/Flow/Codegen test suites.
   - Retained `FpDownloadButton`/`FpDownloadProgress`/`FpDownloadList` render & live-callback alias support in `brick_preview.at`, `registry.at` (`canonical_brick_id`), and `store.at` (`HandleRealBrickCallback`), verified by `test_v03f_legacy_fp_download_aliases_receive_live_callbacks`.
5. **`auto-os` (`PLAN-154`)**:
   - Updated `apps.pins.json` & gitlinks for `apps/auto-get` (`8159d54`), `apps/auto-explorer` (`4980c46`), and `apps/auto-acs-studio` (`0b82521`).
   - Promoted `download-brick` to `CrossRepoMigrationStatus::ProductRepoMigrated` in `host/desktop/src/acs_brick_migration.rs` (narrowing `pending_external_product_repos` to `["auto-todo", "auto-man", "auto-lookup"]`) and updated `scripts/tests/verify_acs_brick_migration.py`, spec, roadmap, and `.next-id` (`154 -> 155`).

## 2. Verification Matrix (Spark Linux ARM64)

| Suite | Repo | Result | Notes |
|---|---|---|---|
| `python3 tests/verify_download_brick_migration.py` | `auto-get` | **5/5 PASS** (14s) | `DB-01` manifests/thin wrappers/wire safety, `DB-02` self `gen-vue`, `DB-03` `dep download_brick` `gen-vue` + ACE, `DB-04` legacy `dep downloadsfp` `gen-vue` + ACE, `DB-05` legacy `use fpack.*` `gen-vue` |
| `python3 tests/verify_download_brick_consumer.py` | `auto-explorer` | **2/2 PASS** (<10s) | `DE-01` sources/wire compat, `DE-02` real 33.6k-line `auto-explorer` headless Weston ACE boot + `ToggleDownloads` (`downloads_open=True`) |
| `python3 tests/studio_bricks.py --case all` | `auto-acs-studio` | **16/16 PASS** (22.5s, 0 overruns) | Same-window `download_brick` + `lookupfp` mount, Vue codegen, real pointer clicks (canonical + legacy `FpDownload*` alias `v03f`), 6-state & lock negative guards |
| `python3 tests/studio_window.py --case all` | `auto-acs-studio` | **13/13 PASS** (23.0s, 0 overruns) | Offline boot, 21-cap gallery, navigation & schema guards |
| `python3 tests/studio_guides.py --case all` | `auto-acs-studio` | **8/8 PASS** (8.4s, 0 overruns) | 21-cap 5-mode guides, real `downloads_brick_sample` ACE + Vue, tamper & privacy guards |
| `python3 tests/studio_flows.py --case exchange` | `auto-acs-studio` | **10/10 PASS** (14.7s, 0 overruns) | Draft round-trip, 32768/depth-9/security/malformed-edge limits |
| `python3 tests/studio_project_gen.py --case all` | `auto-acs-studio` | **5/5 PASS** (7.8s) | Buildable scaffold `gen-vue` + ACE, merge diff/rollback, live Studio handlers |
| `cargo test --manifest-path host/desktop/Cargo.toml acs15` | `auto-os` | **2/2 PASS** | `notes-brick` + `download-brick` `ProductRepoMigrated`, 3 pending repos |
| `python3 scripts/tests/verify_acs_brick_migration.py --case all` | `auto-os` | **6/6 PASS** (0.5s, 0 overruns) | Real compiled `ui-desktop --acs-brick-audit`: `migrated_product_repos == ["auto-notes", "auto-get"]`, `pending == 3` |
| `python3 scripts/verify-app-links.py --metadata-only` | `auto-os` | **26/26 PASS** | `auto-get@8159d54`, `auto-explorer@4980c46`, `auto-acs-studio@0b82521` gitlink/pin exact match |

## 3. Honest Platform & Remaining Scope Boundaries

- **Live downloads-service + Windows E2E**: Spark Linux ARM64 verified `gen-vue`, real headless Weston ACE rendering (including Explorer's downloads drawer and all 52 ACS Studio tests), Rust unit tests, and `ui-desktop --acs-brick-audit`; live end-to-end download transfer with Windows WebView2 / `auto-scape` remains a target-host signoff boundary.
- **Remaining ACS-15 Product Groups (3/5 pending)**: `ACS-15` remains open until `todo-brick` (`auto-todo` → `auto-notes`, `auto-calendar`), `install-brick` (`auto-man` → embedded hosts), and `lookup-brick` (`auto-lookup` → `auto-reader`, `auto-input`, `auto-acs-studio`) complete independent migration and AutoOS pin updates.
