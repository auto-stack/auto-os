# PLAN-155 Execution & Verification Report: ACS-15 Pilot Group 3 (`todo-brick`: `auto-todo` → `auto-notes`, `auto-calendar`)

- **Plan**: [docs/plans/archive/155-acs15-todo-brick-pilot.md](../plans/archive/155-acs15-todo-brick-pilot.md)
- **Date**: 2026-12-30
- **Environment**: Spark Linux ARM64 (`ace-desktop`)
- **Cross-Repo Commits**:
  - `auto-todo`: `962805e414d80592f1d67572c0eef07c32cccab7` (`workitemsfp` → `todo-brick` v0.3.0 + thin `Fp*` wrappers)
  - `auto-notes`: `bba32d000887f326daa5faf39ba51111752f9e3f` (`dep todo_brick` + `WorkItemsPanel` + `WorkItemRow`)
  - `auto-calendar`: `2baf180455a8cd8375666d8d29528df0e0c44fd6` (`dep todo_brick` + `ScheduleTasksPanel` + `ScheduleTaskRow`)

## 1. Delivered Changes

1. **`auto-todo` (`962805e`)**:
   - Upgraded `src/front/components/{pac.at,package.at}` from `workitemsfp`/`fpack` (`0.2.0`) to `todo-brick` (`0.3.0`, `namespace: "workitems"`, title `"Todo Brick"` / `"待办组件"`).
   - Added canonical `work_items_panel.at` (`WorkItemsPanel`, `WorkItemRow`) and `schedule_tasks_panel.at` (`ScheduleTasksPanel`, `ScheduleTaskRow`).
   - Refactored `fp_work_items_panel.at` (`FpWorkItemsPanel`, `FpWorkItemRow`) and `fp_schedule_tasks_panel.at` (`FpScheduleTasksPanel`, `FpScheduleTaskRow`) into thin zero-duplication wrappers with exact row-type field parity and no local `on` arms (preserving Vue emit forwarding and native ACE bubbling).
   - Preserved `work-items.fpack/1`, `/api/fp/`, `WORK_ITEMS_FP_CRED`, and `TODO_FP_POLICY` untouched (zero `.brick/*` leaks); added `tests/verify_todo_brick_migration.py`.
2. **`auto-notes` (`bba32d0`) & `auto-calendar` (`2baf180`)**:
   - **Pre-migration compatibility proven first**: unmodified `auto-notes@88289d9` and `auto-calendar@da2bd5e` (both declaring `dep workitemsfp` + `FpWorkItemsPanel` / `FpScheduleTasksPanel`) compiled cleanly (`gen-vue` rc=0) against `auto-todo@962805e`, with thin `Fp*` wrappers delegating to `WorkItemsPanel.vue` / `ScheduleTasksPanel.vue`.
   - Migrated `auto-notes` (`pac.at`, `src/front/app.at`, `src/front/notes_store.at`) to `dep todo_brick` + `WorkItemsPanel`/`WorkItemRow`, adding `tests/verify_todo_brick_consumer.py` (`TN-01..TN-02`) and re-running `tests/verify_notes_brick_migration.py` (`NB-01..NB-05`) with zero regression.
   - Migrated `auto-calendar` (`pac.at`, `src/front/app.at`, `src/front/calendar_store.at`) to `dep todo_brick` + `ScheduleTasksPanel`/`ScheduleTaskRow`, confirming `scripts/build-native.py` replaces by `../auto-todo/` path (no dep-name coupling), and added `tests/verify_todo_brick_consumer.py` (`TC-01..TC-02`).
3. **`auto-os` (`PLAN-155`)**:
   - Updated `apps.pins.json` & gitlinks for `apps/auto-todo` (`962805e`), `apps/auto-notes` (`bba32d0`), and `apps/auto-calendar` (`2baf180`).
   - Promoted `todo-brick` to `CrossRepoMigrationStatus::ProductRepoMigrated` in `host/desktop/src/acs_brick_migration.rs` (narrowing `pending_external_product_repos` to `["auto-man", "auto-lookup"]`) and updated `scripts/tests/verify_acs_brick_migration.py`, spec, roadmap, and `.next-id` (`155 -> 156`).

## 2. Verification Matrix (Spark Linux ARM64)

| Suite | Repo | Result | Notes |
|---|---|---|---|
| `python3 tests/verify_todo_brick_migration.py` | `auto-todo` | **4/4 PASS** (14s) | `TB-01` manifests/thin wrappers/row-type parity/wire safety, `TB-02` self `gen-vue`, `TB-03` `dep todo_brick` `gen-vue` + headless Weston ACE, `TB-04` legacy `dep workitemsfp` `gen-vue` + headless Weston ACE |
| Pre-migration `gen-vue` on unmodified `auto-notes@88289d9` & `auto-calendar@da2bd5e` vs `auto-todo@962805e` | `auto-notes`, `auto-calendar` | **PASS** (14s) | Both legacy consumers compiled with rc=0 and wrapped canonical `WorkItemsPanel.vue` / `ScheduleTasksPanel.vue` |
| `python3 tests/verify_todo_brick_consumer.py` + `verify_notes_brick_migration.py` | `auto-notes` | **2/2 + 5/5 PASS** | `TN-01..TN-02` (`WorkItemsPanel` wired) + `NB-01..NB-05` zero regression on `notes-brick` |
| `python3 tests/verify_todo_brick_consumer.py` | `auto-calendar` | **2/2 PASS** | `TC-01..TC-02` (`ScheduleTasksPanel` wired, `work-items.fpack/1` intact) |
| `cargo test --manifest-path host/desktop/Cargo.toml acs15` | `auto-os` | **2/2 PASS** | `notes-brick` + `download-brick` + `todo-brick` `ProductRepoMigrated`, 2 pending repos |
| `python3 scripts/tests/verify_acs_brick_migration.py --case all` | `auto-os` | **6/6 PASS** (0.5s, 0 overruns) | Real compiled `ui-desktop --acs-brick-audit`: `migrated_product_repos == ["auto-notes", "auto-get", "auto-todo"]`, `pending == 2` |
| `python3 scripts/verify-app-links.py --metadata-only` | `auto-os` | **26/26 PASS** | `auto-todo@962805e`, `auto-notes@bba32d0`, `auto-calendar@2baf180` gitlink/pin exact match |

## 3. Honest Platform & Remaining Scope Boundaries

- **Live work-items service + interactive desktop E2E**: Spark Linux ARM64 verified `gen-vue`, headless Weston ACE widget boot (`dep todo_brick` and legacy `dep workitemsfp`), Rust unit tests, and `ui-desktop --acs-brick-audit`; live multi-app service interaction between AutoTodo/AutoNotes/AutoCalendar on Windows/Aunix GUI remains a target-host signoff boundary.
- **Remaining ACS-15 Product Groups (2/5 pending)**: `ACS-15` remains open until `install-brick` (`auto-man` → embedded hosts) and `lookup-brick` (`auto-lookup` → `auto-reader`, `auto-input`, `auto-acs-studio`) complete independent migration and AutoOS pin updates.
