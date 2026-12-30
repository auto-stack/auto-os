# PLAN-155: ACS-15 Pilot Group 3 — `todo-brick` Cross-Repo Migration (`auto-todo` → `auto-notes`, `auto-calendar`)

- **Status**: archived (4/4)
- **Roadmap**: `ACS-15` ([ACS 系统能力建设路线 §4 ACS-15](../../roadmaps/autoos-capability-system.md#acs-15))
- **Host Repo**: `auto-os` (coordinating `auto-todo`, `auto-notes`, and `auto-calendar`)
- **Dependencies**: `auto-os/PLAN-138` (`acs.brick-migration/1`), `auto-os/PLAN-152` (`notes-brick`), `auto-os/PLAN-154` (`download-brick`)
- **Report**: [docs/reports/plan-155.md](../../reports/plan-155.md)

## 1. Goal

Execute ACS-15 Product Group 3 (`workitemsfp` → `todo-brick`):
1. Migrate provider `auto-todo` (`src/front/components/`) from `workitemsfp` (`0.2.0`) to canonical `todo-brick` (`0.3.0`, exporting `WorkItemsPanel`/`WorkItemRow` and `ScheduleTasksPanel`/`ScheduleTaskRow`), while preserving zero-duplication thin legacy wrappers (`FpWorkItemsPanel`/`FpWorkItemRow`, `FpScheduleTasksPanel`/`FpScheduleTaskRow`) and keeping wire compatibility (`work-items.fpack/1`, `/api/fp/`, `WORK_ITEMS_FP_CRED`, `TODO_FP_POLICY`, zero `.brick/*` leaks) 100% intact.
2. Prove pre-migration compatibility of unmodified `auto-notes@88289d9` and `auto-calendar@da2bd5e` (both still using `dep workitemsfp` + `FpWorkItemsPanel`/`FpScheduleTasksPanel`) against `auto-todo@962805e`, then migrate both consumers to `dep todo_brick` + canonical widgets/row types without regressing `notes-brick`.
3. Update AutoOS `apps.pins.json`, submodule gitlinks (`apps/auto-todo`, `apps/auto-notes`, `apps/auto-calendar`), `host/desktop/src/acs_brick_migration.rs` (`CrossRepoMigrationStatus::ProductRepoMigrated` for `todo-brick`, narrowing remaining pending repos to 2: `auto-man`, `auto-lookup`), `scripts/tests/verify_acs_brick_migration.py`, `docs/specs/shell/acs-brick-migration.md`, and roadmap tracking while keeping `ACS-15` open for the final 2 groups.

## 2. Tasks

- [x] **T-01**: Migrate `auto-todo` (`962805e414d80592f1d67572c0eef07c32cccab7`) to `todo-brick` v0.3.0 (`work_items_panel.at`, `schedule_tasks_panel.at`, `pac.at`, `package.at`), refactor `fp_work_items_panel.at` & `fp_schedule_tasks_panel.at` to thin zero-duplication wrappers with 1:1 row-type field parity, and pass `tests/verify_todo_brick_migration.py` (`TB-01..TB-04`, including `gen-vue` + headless Weston ACE for both `dep todo_brick` and legacy `dep workitemsfp`).
- [x] **T-02**: Prove unmodified `auto-notes@88289d9` and `auto-calendar@da2bd5e` build cleanly against `auto-todo@962805e` via `gen-vue`, then migrate `auto-notes` (`bba32d000887f326daa5faf39ba51111752f9e3f`) to `dep todo_brick` + `WorkItemsPanel`/`WorkItemRow` (passing `TN-01..TN-02` + `NB-01..NB-05` zero regression) and `auto-calendar` (`2baf180455a8cd8375666d8d29528df0e0c44fd6`) to `dep todo_brick` + `ScheduleTasksPanel`/`ScheduleTaskRow` (passing `TC-01..TC-02`).
- [x] **T-03**: Update AutoOS `apps.pins.json` & gitlinks (`auto-todo@962805e`, `auto-notes@bba32d0`, `auto-calendar@2baf180`), promote `todo-brick` to `ProductRepoMigrated` in `acs_brick_migration.rs`, update `verify_acs_brick_migration.py`, and verify `cargo test acs15`, `verify_acs_brick_migration.py --case all` (6/6), and `verify-app-links.py --metadata-only` (26/26).
- [x] **T-04**: Complete independent cross-repo review, update `docs/specs/shell/acs-brick-migration.md`, `docs/roadmaps/autoos-capability-system.md`, `docs/reports/plan-155.md`, and `docs/plans/.next-id` (`155 -> 156`).
