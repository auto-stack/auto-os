# ACE Desktop & App Compatibility (SD-01)

> Plan: `PLAN-064` (`docs/plans/archive/064-ace-desktop-and-app-migration-batches.md`, `archived`, `103/103`)

## 1. Host Architecture & Candidate Identity

- **Candidate Digest (`D:/autostack/auto-os/.auto/ace-candidate/ace-candidate.json`, gitignored local staging; `plan-artifacts/plan-064/` deleted-at-merge)**:
  - `auto-ui-tool.exe`: `9ec1bbf19e6f5379bb80134e25199f628022260b86294b33918c990a577c6b2f`
  - `ui-desktop.exe`: `35c4ffc74326f2be5244d68dcb0d75ae623ab87723c98b643e4148a2d51fba0c`
  - `auto.exe`: `2ae303d6992b9420b130458f3cf6de48aeac711d3640752b93d7372e8f3c6562`
- **Host dispatcher**: `host/desktop/src/ace_host.rs` (`ui-desktop.exe --ace-launch ...`, `--ace-stamp-candidate`, `--ace-engine <ace|a2r|ac>`).
  - The candidate stamp records BLAKE3 in `artifacts` and SHA-256 in `sha256`. The dispatcher verifies the tool's BLAKE3 before each ACE child spawn. V-NEG and the A2R audit verify SHA-256 for all three candidate binaries before use. Stamping exits before desktop configuration migration.
  - Refuses legacy `vm` / `legacy` engine values (`resolve_engine` -> named rejection, no fallback to legacy VM).
  - Spawns `auto-ui-tool.exe --internal-vm-exec-ace <app.at>` with `AUTO_UI_ENGINE=<ace|a2r|ac>`, adopting child windows by PID into native desktop slots.
- **MIN-A-OS Proof Chain**: `host/desktop/src/ace_min.rs` (`ui-desktop.exe --ace-min <id>`).
  - Binds frozen Node candidates (`ace.hello.min`, `ace.counter.min`) with blake3 source pins (`CANDIDATES`), verifies `p980_ui980_native` SDK identity, exercises zero-UI-effect refusal legs (`BAD_OP`, `UNKNOWN_HANDLE`, `SESSION_CLOSED`, provider revoke + readmit), and validates post-close `SESSION_CLOSED`.

## 2. Shell, AGE Node Root, Galleries & Vue Track Compatibility

Verified by `scripts/tests/test_v_shell_age.py --strict-shell` (**21/21 PASS**), `scripts/tests/test_galleries_ace.py -v` (**4/4 OK**), and `scripts/tests/test_vue_desktop_track.py -v` (**3/3 OK**):
- **Ordinary AGE Node Desktop Root** (`tests/fixtures/shell_age_node_root/`): verified across **all 3 lanes** — `AV` (`AUTO_UI_ENGINE=ace`), `AC` (`AUTO_UI_ENGINE=ac` with `ac_text_runtime.lib` + `ace_collections_runtime.lib`), and `A2R` (`AUTO_UI_ENGINE=a2r`) — with 5-click scripted protocol assertions (`__desktop_cmd`, `__wm_focused_app`, `active_ws`, `theme_mode`, `__wm_dashboard`, `status_line`), exact 3-lane state parity, and source-edit/syntax-error/recovery checks.
- **Desktop Shell Modules**:
  - `shell/shell.at` (`Desktop`): verified across **all 3 lanes** (`ace`, `ac`, `a2r`) with 3-click scripted protocol assertions (`workspace_add`, `layout_toggle`, `notes_toggle`).
  - `shell/desktop.at` (`DesktopSurface`): verified on `ace` with 2-click scripted protocol assertions (`dashboard_toggle`, `wallpaper_pick`); `a2r` hits upstream `a2x.unsupported-stmt` (`Eval` in `MenuRemove`, tracked as `OS064-A2R-DESKTOP-STORAGE` in `docs/plans/DEBTS.md`).
  - `shell/switcher.at` (`Switcher`), `shell/notification_center.at` (`NotificationCenter`), `shell/dashboard.at` (`DashboardPanel`): verified across **all 3 lanes** (`ace` package, `ac`, and `a2r`; Windows `app::app` colon-stem bug fixed in `auto-ui@5fb02719`, `OS064-AC-PKG-COLON` closed).
  - **Versioned Built-in Desktop Variants & Freshness Gate (`PLAN-123` / `UX-07` SD-01)**: `shell/shell.at` and `crates/shell-pack/src/lib.rs` extend the compiled 5-face contract (`autoos-shell-contract/v1`) to support two checked built-in Auto layouts (`bottom_dock_bar` and `split_top_bar_dock`, plus `shell/variants/*/variant.json`) projected via `__wm_variant_id` while retaining unconditional `ace.ui/vm-retired` refusal of interpreted `AUTO_SHELL_PACK` and strict `test_shell_pack_lib_freshness` artifact drift detection (see [desktop-variants.md](desktop-variants.md)).
- **Gallery Containers**:
  - `widgets-gallery/` (`render: "vm"`): verified on ACE AV (`engine=package`, `node=App`, `errors=[]`, catalog labels rendered) + `AUTO_UI_ENGINE=vm` refusal.
  - `ui-gallery/` (`render: "vue"`): verified on `registry.at`/`demos-registry.ts` + `vite build` (`dist/index.html`) + `AUTO_UI_ENGINE=vm` refusal.
- **Desktop Vue Track & `AUTO_UI_ACE_VUE=1`**:
  - `scripts/desktop.ps1 -Track vue -DryRun -CandidateDir ...` & live `scripts/desktop.ps1 -Track vue` (`DESKTOP_OS_ROOT` isolated host serving HTTP 200 HTML + `apps-registry.ts` + clean teardown) + `AUTO_UI_ACE_VUE=1` SFC generation & `vue-tsc`/`vite build` (`examples/desktop-host`, `apps/auto-minesweeper`, and fail-closed invalid `.at` control). Note: legacy Vue `generate_desktop_host` skips apps requiring `src/back/api.ts` glue.

## 3. Product App Migration & Retirement Matrix

- **Migrated & Verified Active Apps (29/29)**:
  - All 29 active `apps.manifest` products (`011-calculator`, `012-clock`, `013-todo`, `014-weather`, `015-notes`, `016-calendar`, `017-chat`, `018-book-reader`, `020-music-player`, `023-realworld`, `024-charts`, `025-sys-monitor`, `026-database`, `027-file-manager`, `028-launcher`, `029-photo-gallery`, `030-video-player`, `031-paint`, `036-tetris`, `037-klondike`, `038-minesweeper`, `039-syslog`, `auto-term`, `auto-get`, `os-config`, `jade-edit`, `jade-garden`, `auto-musk`, plus native `auto-scape`) are verified: `28` declare `"launch": "ace"` and `1` (`auto-scape`) declares `"launch": "native"`, routing backend/system/OS calls through checked `#[api]` endpoints with `.await`, and passing isolated `tests/ace_acceptance.py` suites + independent reviews.
  - `jade-garden` (`D:/autostack/auto-down/jade-garden`, `master @ 5b2dd60`) and `auto-musk` (`D:/autostack/auto-musk`, `main @ df232ca`) use standalone `front/ace/` packages so their Vue SFC trees (`front/auto/` / root `src/front/`) remain untouched.
- **Retired / Reconciled (`B-A01`)**:
  - `auto-kanban` is retired from `apps.manifest` / `.gitmodules` and superseded by `013-todo` (`active`, `"launch": "ace"`) + `host/desktop/src/entry_migration.rs`; historical `D:/autostack/auto-kanban` remains intact (`scripts/tests/test_v_neg_and_ba01.py`).
- **Host, Proof & Mix Verification (`B-HOST` + `B-PROOF` + `V-MIX`)**:
  - `AUTO_OS_ACE_MIN_E2E=1 cargo test -p os-desktop --features ace-min -- --test-threads=1`: **46/46 PASS** (`37` unit + `5` `ace_desktop` + `4` `ace_min`).
  - `cargo test -p os-desktop --offline` (post-cleanup `main @ 311e2fd`): **36/36** unit + **5/5** `ace_desktop` (`87.23s`).
  - `python scripts/tests/test_host_proof_mix.py -v`: **2/2 consecutive 4/4 `OK`** (`63.023s` / `62.781s`), independent `B-HOST & B-PROOF Reviewer` (`d9a104a9`) **`PASS`** (`63.919s` / `67.740s`), plus post-cleanup `main @ 311e2fd` **4/4 `OK`** (`65.874s`). See [plan-064-ace-migration-closeout.md](../../reports/plan-064-ace-migration-closeout.md).

## 4. Phase & Wave Accounting (`SD-PHASE` / `SD-OS-WAVES`)

- **M2-A (`IF-OS064-A-MIN`)**: Delivered the minimal `os-desktop` `ace_min` proof chain (`ace.hello.min`, `ace.counter.min`), consumed by `PLAN-985/A`.
- **M2-B Three-Wave Consumption (`V-OS-WAVE-ENTRY`)**: Consumed formal receipts from `UI-W1-AV`, `UI-W2-AC`, and `UI-W3-A2R` before full product migration.
- **Common Desktop vs. Per-App Matrix**: The common desktop shell (`shell/*.at`) and ordinary AGE Node root are verified across both `AV` (`AUTO_UI_ENGINE=ace`) and `A2R` (`AUTO_UI_ENGINE=a2r`) lanes; individual product apps are verified against their declared launch/engine modes (`28` `"ace"` + `1` `"native"`).

## 5. Verification Gates

| Gate | Command | Scope |
|---|---|---|
| `V-SHELL-AGE` | `python scripts/tests/test_v_shell_age.py --strict-shell` | 21 checks: candidate/AC libs, 3-lane (`ace`/`ac`/`a2r`) Node root & `shell.at` scripted parity, edit/recovery, `desktop.at` (`ace`), `switcher`/`notification_center`/`dashboard` (`ace`/`ac`/`a2r`) |
| Galleries | `python scripts/tests/test_galleries_ace.py -v` | `widgets-gallery` ACE AV catalog + `vm` refusal; `ui-gallery` Vue production build + `vm` refusal |
| Vue Track | `python scripts/tests/test_vue_desktop_track.py -v` | `desktop.ps1 -Track vue -DryRun` & live HTTP 200 + `apps-registry.ts`; `AUTO_UI_ACE_VUE=1` SFC build & negative control |
| `V-NEG` & `B-A01` | `python scripts/tests/test_v_neg_and_ba01.py` | Candidate SHA-256 verification, submodule detector, missing `pac.at` rejection, `vm` engine refusal, `B-A01` retirement |
| A2R startup audit | `python scripts/tests/audit_a2r_apps.py` | Checks pinned active ACE applications in isolated cold-cache sessions and records frontend, Rust compiler, backend and first-frame results. See the [PLAN-095 audit report](../../reports/plan-095-a2r-audit.md) for exact replay inputs. |
| `V-HOST` / `V-PROOF` / `V-MIX` | `python scripts/tests/test_host_proof_mix.py -v` | `--ace-min` proof, dual-app `--ace-launch` activate/close/reopen, tampered digest & `vm` refusal, heterogeneous `V-MIX` |
| Submodule Health | `pwsh -File scripts/check-app-submodules.ps1` | Submodule initialization, `pac.at` presence, bulk-delete guard |
