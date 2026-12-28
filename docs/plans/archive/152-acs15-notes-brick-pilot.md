# PLAN-152: ACS-15 Pilot Group 1 — `notes-brick` Cross-Repo Migration (`auto-notes` → `auto-reader`)

- **Status**: archived (4/4)
- **Roadmap**: `ACS-15` ([ACS 系统能力建设路线 §4 ACS-15](../../roadmaps/autoos-capability-system.md#acs-15))
- **Host Repo**: `auto-os` (coordinating `auto-notes` & `auto-reader`)
- **Dependencies**: `auto-os/PLAN-138` (`acs.brick-migration/1`)
- **Report**: [docs/reports/plan-152.md](../../reports/plan-152.md)

## 1. Goal

Execute the first cross-repo Brick naming migration pilot per ACS-15 §2 ("先用 Reader 验证 pac 包名、依赖别名、组件导入、锁文件与生成代码，再推广到其他组合"):
1. Migrate provider `auto-notes` (`src/front/components/`) from `notesfp` to canonical `notes-brick` (`version: "0.3.0"`, `NoteEditor` + `note_host.at`), while preserving zero-breakage legacy aliases (`FpNoteEditor` thin wrapper delegating to `NoteEditor`, self-contained parity-guarded `fp_host.at`) and keeping wire/storage compatibility (`notes.fpack/1`, `/api/fp/`, `fp:`, `fpdraft|`) 100% intact with zero `.brick/1` leaks.
2. Prove pre-migration compatibility of unmodified `auto-reader@5a455d7` (still using `dep notesfp` + `FpNoteEditor` + `fp_host`) against the new `notes-brick` package, then migrate `auto-reader` to canonical `dep notes-brick` + `NoteEditor` + `note_host`.
3. Update AutoOS `apps.pins.json`, submodule gitlinks (`apps/auto-notes`, `apps/auto-reader`), `host/desktop/src/acs_brick_migration.rs` (`CrossRepoMigrationStatus::ProductRepoMigrated` for `notes-brick`, remaining 4 pending repos), `scripts/tests/verify_acs_brick_migration.py`, `docs/specs/shell/acs-brick-migration.md`, and roadmap tracking while keeping `ACS-15` open for the remaining 4 product groups (`download-brick`, `todo-brick`, `install-brick`, `lookup-brick`).

## 2. Tasks

- [x] **T-01**: Migrate `auto-notes` (`88289d9de60330100c18ed7eeae3c394b91caa71`) to `notes-brick` (`pac.at`, `package.at`, `note_editor.at`, `note_host.at`, `notes_widget.at`, `app.at`, `notes_store.at`), refactor `fp_editor.at` to a thin zero-duplication wrapper over `NoteEditor`, preserve `fp_host.at` with 12/12 function parity, and pass `tests/verify_notes_brick_migration.py` (`NB-01..NB-05`, including `gen-vue` + headless Weston ACE for both canonical `notes-brick` and legacy `notesfp` consumers).
- [x] **T-02**: Verify unmodified `auto-reader@5a455d7` builds cleanly (`gen-vue` rc=0, zero missing symbols) against `auto-notes@88289d9`, then migrate `auto-reader` (`1618841e5d9453bf0e8e10d3f7ddee65c3142224`) to `dep notes-brick` + `NoteEditor` + `note_state_next`/`note_draft_key` and pass `tests/verify_notes_brick_consumer.py` (`NR-01..NR-02`).
- [x] **T-03**: Update AutoOS `apps.pins.json` & gitlinks (`apps/auto-notes` → `88289d9`, `apps/auto-reader` → `1618841`), promote `notes-brick` to `ProductRepoMigrated` in `host/desktop/src/acs_brick_migration.rs`, update `scripts/tests/verify_acs_brick_migration.py`, and verify `cargo test acs15`, `verify_acs_brick_migration.py --case all` (6/6), and `verify-app-links.py --metadata-only` (26/26).
- [x] **T-04**: Complete independent cross-repo review, update `docs/specs/shell/acs-brick-migration.md`, `docs/roadmaps/autoos-capability-system.md`, `docs/reports/plan-152.md`, and `docs/plans/.next-id` (`152 -> 153`).
