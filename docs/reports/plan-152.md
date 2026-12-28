# PLAN-152 Execution & Verification Report: ACS-15 Pilot Group 1 (`notes-brick`: `auto-notes` → `auto-reader`)

- **Plan**: [docs/plans/archive/152-acs15-notes-brick-pilot.md](../plans/archive/152-acs15-notes-brick-pilot.md)
- **Date**: 2026-12-28
- **Environment**: Spark Linux ARM64 (`ace-desktop`)
- **Cross-Repo Commits**:
  - `auto-notes`: `88289d9de60330100c18ed7eeae3c394b91caa71` (`notesfp` → `notes-brick` v0.3.0 + zero-breakage aliases)
  - `auto-reader`: `1618841e5d9453bf0e8e10d3f7ddee65c3142224` (`dep notesfp` → `dep notes-brick` + `NoteEditor` + `note_host`)

## 1. Delivered Changes

1. **`auto-notes` (`88289d9`)**:
   - Renamed component package `src/front/components/{pac.at,package.at}` from `notesfp`/`fpack` (`0.2.1`) to `notes-brick` (`0.3.0`, title `"Notes Brick"` / `"笔记组件"`).
   - Introduced canonical `src/front/components/note_editor.at` (`widget NoteEditor`) and `src/front/components/note_host.at` (`note_state_next`, `note_op_key`, `note_draft_key`, `note_open_source_payload`, `note_*_payload`, `note_result_current`, `note_preview_text`, `note_preview_inline`, `note_preview_unlink`), preserving `"fp:"` dedup keys and `"fpdraft|"` persisted draft namespaces verbatim.
   - Refactored `src/front/components/fp_editor.at` (`widget FpNoteEditor`) into a thin zero-duplication wrapper delegating to `NoteEditor` with no local `on` arms so Vue emit forwarding (`@DraftEdit`/`@SubmitText`/`@Rebase`) and native ACE message bubbling both work identically.
   - Retained self-contained `src/front/components/fp_host.at` (`fp_*`) for unmigrated legacy hosts (empirically required because `auto-ui-tool gen-vue` performs single-hop `use-fn` inlining and existing `verify_featurepack_extensions.py` extracts preview helpers directly from `fp_host.at`), guarded by strict 12/12 function body parity in `tests/verify_notes_brick_migration.py`.
   - Migrated internal consumers (`src/front/components/notes_widget.at`, `src/front/app.at`, `src/front/notes_store.at`) to `NoteEditor` and `note_host`.
   - Preserved `notes.fpack/1`, `/api/fp/`, and `NOTES_FP_CRED` 100% unchanged; zero `.brick/1` strings introduced.
2. **`auto-reader` (`1618841`)**:
   - **Pre-migration compatibility verified first**: unmodified `auto-reader@5a455d7` (`dep notesfp`, `FpNoteEditor`, `fp_state_next`, `fp_draft_key`) compiled with `rc=0` against `auto-notes@88289d9` (`notes-brick`), generating `reading_page.vue` + `FpNoteEditor.vue` (wrapping `NoteEditor.vue`) with zero unresolved symbols.
   - Migrated `pac.at` (`dep notes-brick { path: "../auto-notes/src/front/components" }`) and `src/front/pages/reading_page.at` (`use notes-brick.note_editor: NoteEditor`, `use notes-brick.note_host: note_state_next, note_draft_key`, both create/edit `NoteEditor` mounts), keeping `daemon: "015-notes"`, `notes.fpack/1`, `/api/fp/*`, and `fpdraft|local|reader|...` untouched.
   - Added `tests/verify_notes_brick_consumer.py` (`NR-01..NR-02`).
3. **`auto-os` (`PLAN-152`)**:
   - Updated `apps.pins.json` and gitlinks (`apps/auto-notes` → `88289d9`, `apps/auto-reader` → `1618841`).
   - Added `CrossRepoMigrationStatus::ProductRepoMigrated` and `migrated_product_repos` to `host/desktop/src/acs_brick_migration.rs`, promoted `notes-brick` to `product_repo_migrated`, narrowing `pending_external_product_repos` to the 4 remaining repos (`auto-get`, `auto-todo`, `auto-man`, `auto-lookup`).
   - Updated `scripts/tests/verify_acs_brick_migration.py`, `docs/specs/shell/acs-brick-migration.md`, `docs/roadmaps/autoos-capability-system.md`, and `docs/plans/.next-id` (`152 -> 153`).

## 2. Verification Matrix (Spark Linux ARM64)

| Suite | Repo | Result | Notes |
|---|---|---|---|
| `python3 tests/verify_notes_brick_migration.py` | `auto-notes` | **5/5 PASS** (61s) | `NB-01` manifests/wire safety, `NB-02` 12/12 `note_host`↔`fp_host` parity, `NB-03` self `gen-vue`, `NB-04` canonical `dep notes-brick` `gen-vue` + headless Weston ACE boot, `NB-05` legacy `dep notesfp` `gen-vue` + headless Weston ACE boot |
| Pre-migration `auto-ui-tool gen-vue` on unmodified `auto-reader@5a455d7` against `auto-notes@88289d9` | `auto-reader` | **PASS** (rc=0, 6/6 checks) | Proved old `dep notesfp` + `FpNoteEditor` + `fp_host` compiles cleanly against new `notes-brick` with zero missing symbols |
| `python3 tests/verify_notes_brick_consumer.py` | `auto-reader` | **2/2 PASS** (220s) | `NR-01` migrated sources & wire compat (`notes.fpack/1`, `/api/fp/`, zero `.brick/1`), `NR-02` `gen-vue` wires `NoteEditor.vue` + `note_state_next` + `note_draft_key` |
| `cargo test --manifest-path host/desktop/Cargo.toml acs15` | `auto-os` | **2/2 PASS** | `acs15_catalog_alias_resolution_and_forbidden_protocol_guard`, `acs15_repo_audit_detects_missing_legacy_script_and_forbidden_brick_v1` |
| `python3 scripts/tests/verify_acs_brick_migration.py --case all` | `auto-os` | **6/6 PASS** (0.55s, 0 overruns) | Real compiled `ui-desktop --acs-brick-audit`: `notes-brick` = `product_repo_migrated`, `migrated_product_repos == ["auto-notes"]`, `pending_external_product_repos == 4` |
| `python3 scripts/verify-app-links.py --metadata-only` | `auto-os` | **26/26 PASS** | `apps/auto-notes@88289d9` and `apps/auto-reader@1618841` gitlink/pin exact match |

## 3. Honest Platform & Remaining Scope Boundaries

- **Live GUI / Playwright / Windows E2E**: On Spark Linux ARM64, verification covered `auto-ui-tool gen-vue` codegen, headless Weston native ACE widget rendering, Rust unit tests, and `ui-desktop --acs-brick-audit` E2E; full interactive Playwright + live `notes-service` + Reader browser/Windows desktop E2E remains a target-host signoff boundary.
- **Remaining ACS-15 Product Groups (4/5 still pending)**: `ACS-15` stays open until the remaining 4 provider→consumer groups complete independent migration and pin updates: `download-brick` (`auto-get` → `auto-explorer`, `auto-scape`, `auto-acs-studio`), `todo-brick` (`auto-todo` → `auto-notes`, `auto-calendar`), `install-brick` (`auto-man` → embedded hosts), and `lookup-brick` (`auto-lookup` → `auto-reader`, `auto-input`).
