# PLAN-154: ACS-15 Pilot Group 2 — `download-brick` Cross-Repo Migration (`auto-get` → `auto-explorer`, `auto-acs-studio`)

- **Status**: archived (4/4)
- **Roadmap**: `ACS-15` ([ACS 系统能力建设路线 §4 ACS-15](../../roadmaps/autoos-capability-system.md#acs-15))
- **Host Repo**: `auto-os` (coordinating `auto-get`, `auto-explorer`, `auto-acs-studio`, and verifying `auto-scape` native compat)
- **Dependencies**: `auto-os/PLAN-138` (`acs.brick-migration/1`), `auto-os/PLAN-152` (Pilot Group 1 `notes-brick`)
- **Report**: [docs/reports/plan-154.md](../../reports/plan-154.md)

## 1. Goal

Execute ACS-15 Product Group 2 (`downloadsfp` → `download-brick`):
1. Migrate provider `auto-get` (`src/front/components/`) from `downloadsfp` (`0.1.0`) to canonical `download-brick` (`0.2.0`, `DownloadButton`, `DownloadProgress`, `DownloadList`), while preserving zero-duplication thin legacy wrappers (`FpDownloadButton`, `FpDownloadProgress`, `FpDownloadList`), host struct contract `back.api:FpTaskView`, and wire compatibility (`downloads.fpack/1`, `/api/fp/`, zero `.brick/*` leaks).
2. Migrate consumers `auto-explorer` and `auto-acs-studio` (including `brick-locks.json`, `brick_preview.at`, `registry.at`, `guides-catalog.json`, `downloads_brick_sample`, and all 5 Studio suites) to `dep download_brick` (ACE app-lane identifier convention matching package manifest `"download-brick"`), while preserving `FpDownload*` draft-ID alias compatibility in ACS Studio and confirming zero UI `downloadsfp` impact on native Rust `auto-scape`.
3. Update AutoOS `apps.pins.json`, submodule gitlinks (`apps/auto-get`, `apps/auto-explorer`, `apps/auto-acs-studio`), `host/desktop/src/acs_brick_migration.rs` (`CrossRepoMigrationStatus::ProductRepoMigrated` for `download-brick`, 3 remaining pending product repos), `scripts/tests/verify_acs_brick_migration.py`, `docs/specs/shell/acs-brick-migration.md`, and roadmap tracking while keeping `ACS-15` open for the remaining 3 product groups (`todo-brick`, `install-brick`, `lookup-brick`).

## 2. Tasks

- [x] **T-01**: Migrate `auto-get` (`8159d543df6cdb2ec9a2fb6cae794bd3da084821`) to `download-brick` v0.2.0 (`download_button.at`, `download_progress.at`, `download_list.at`, `pac.at`, `package.at`, `app.at`), refactor `fp_download_{button,progress,list}.at` into thin zero-duplication wrappers, and pass `tests/verify_download_brick_migration.py` (`DB-01..DB-05`).
- [x] **T-02**: Migrate `auto-explorer` (`4980c462c657ebb54da08672154d0ed147534a57`) to `dep download_brick` + `DownloadButton`/`DownloadList` (removing redundant `use { package: fpack ... }` and updating `tools/portable/build_portable.py`) and pass `tests/verify_download_brick_consumer.py` (`DE-01..DE-02`, real headless Weston ACE boot + `ToggleDownloads` drawer open); confirm `auto-scape` has zero `downloadsfp` UI references.
- [x] **T-03**: Migrate `auto-acs-studio` (`0b82521398ec1763ed9c399cce7befa5ac819960`) (`pac.at`, `brick-locks.json`, `brick_preview.at`, `registry.at`, `store.at`, `composer.at`, `app.at`, `guides-catalog.json`, `downloads_brick_sample`, and tests, retaining legacy `FpDownload*` render & live-callback alias compatibility via `canonical_brick_id`) and pass all 5 suites (`studio_bricks` 16/16, `studio_window` 13/13, `studio_guides` 8/8, `studio_flows` 10/10, `studio_project_gen` 5/5 — 52/52 PASS, 0 overruns).
- [x] **T-04**: Update AutoOS `apps.pins.json` & gitlinks, promote `download-brick` to `ProductRepoMigrated` in `acs_brick_migration.rs`, verify `cargo test acs15`, `verify_acs_brick_migration.py --case all` (6/6), and `verify-app-links.py --metadata-only` (26/26), complete independent cross-repo review, and update docs + `.next-id` (`154 -> 155`).
