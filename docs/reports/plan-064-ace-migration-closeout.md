# PLAN-064 Closeout Report — ACE Desktop Host & App Migration Batches

- **Plan**: [064-ace-desktop-and-app-migration-batches.md](../plans/archive/064-ace-desktop-and-app-migration-batches.md) (`PLAN-064`, `r32`, `status: archived`, `103/103`)
- **Date**: 2026-12-05
- **AutoOS Delivery Commits (`main`)**: `6f5782d` (`B-HOST` + `B-PROOF` + `V-MIX` + `SD-01`), `b6f303a` (`B-ASSEMBLY` + `T-05..T-07` + archive), `311e2fd` (`test_host_proof_mix.py` sibling root defaults), plus this closeout commit.
- **Upstream & External Repo Baselines**:
  - `auto-lang`: `master @ 95127a4132` (`PLAN-1216 Wave 5s`)
  - `auto-ui`: `master @ 5fb02719` (gap-closure & follow-up fixes on top of `26ae2453`: `170171fa` U1/U2/U3, `d60bae66` `focus_ring_js` double-comma fix, `da07514b` `editorBridge.ts` TS 5.9 `ArrayBuffer` fix, `505f04f3` `host.rs` 64 MiB worker stack, `5fb02719` `ace_ac_guest::sanitize_module_stem` Windows colon-stem fix)
  - `auto-musk`: `main @ df232ca`
  - `auto-down` (`jade-garden`): `master @ 5b2dd60`
  - `auto-os-config`: `main @ bf4b462`
  - `jade-edit`: `main @ a21b381`

## 1. Delivered Scope Summary

- **HOST & PROOF (`B-HOST` + `B-PROOF` + `MIN-A-OS`)**:
  - `host/desktop/src/ace_host.rs`: `--ace-launch`, `--ace-stamp-candidate`, `--ace-engine <ace|a2r|ac>`, blake3 verification against `ace-candidate.json`, fail-closed rejection of `vm`/`legacy` and tampered manifests.
  - `host/desktop/src/ace_min.rs`: `--ace-min` isolated minimal proof chain (`ace.hello.min`, `ace.counter.min`).
- **Product Apps (`A01`–`A30`, 29 Active + 1 Retired)**:
  - `apps.manifest`: **29 active** (`28` `"launch": "ace"` + `1` `"launch": "native"` `auto-scape`).
  - `auto-kanban` (`B-A01`) retired from `apps.manifest` / `.gitmodules` and superseded by `013-todo` + `host/desktop/src/entry_migration.rs`; historical `D:/autostack/auto-kanban` preserved.
- **Shell, AGE Node Root, Galleries & Vue Track (`V-SHELL-AGE` + `test_galleries_ace.py` + `test_vue_desktop_track.py`)**:
  - `tests/fixtures/shell_age_node_root/` verified across all 3 lanes (`AV`, `AC`, `A2R`) with scripted protocol parity and edit/recovery; `shell.at`, `switcher.at`, `notification_center.at`, and `dashboard.at` verified across all 3 lanes (`ace`, `ac`, `a2r`); `desktop.at` verified on `ace`.
  - Both gallery containers (`widgets-gallery` ACE AV catalog + `ui-gallery` Vue production build) and the desktop Vue track (`scripts/desktop.ps1 -Track vue` live HTTP 200 + `apps-registry.ts` + `AUTO_UI_ACE_VUE=1`) verified with fail-closed negative controls.

## 2. Independent Review Receipts

- **`B-HOST & B-PROOF Reviewer` (`d9a104a9`)**: **`PASS`** (0 P0, 0 P1; independent 2/2 `test_host_proof_mix.py` `63.919s` / `67.740s` `OK`).
- **`B-ASSEMBLY-R & T-05 Final Reviewer` (`7c2e13e7`)**: **`PASS`** (`B-ASSEMBLY-R: PASS`, `T-05: PASS`; 0 P0/P1/P2; independent `V-SHELL-AGE --strict-shell` 8/8, `V-NEG & B-A01` 5/5, `test_host_proof_mix.py` 4/4 `64.197s`).

## 3. Post-Archive & Gap-Closure Verification on `main`

Executed on `D:/autostack/auto-os` (`main`) against the final local candidate bundle in gitignored `D:/autostack/auto-os/.auto/ace-candidate/` (`auto-ui-tool.exe = 9ec1bbf19e6f5379bb80134e25199f628022260b86294b33918c990a577c6b2f`, `ui-desktop.exe = 35c4ffc74326f2be5244d68dcb0d75ae623ab87723c98b643e4148a2d51fba0c`, `auto.exe = 2ae303d6992b9420b130458f3cf6de48aeac711d3640752b93d7372e8f3c6562`):

| Gate | Command | Result | Elapsed |
|---|---|---|---|
| Submodule Health | `pwsh -NoProfile -File scripts/check-app-submodules.ps1` | `manifest_repo_entries=28 missing_pac_at=0`, `[app-submodules] healthy` (`rc=0`) | `4.75s` |
| `V-SHELL-AGE` (3-lane + behavior) | `python scripts/tests/test_v_shell_age.py --strict-shell` | `21/21 PASS` (`hard_failures=0`, `rc=0`) | `58.59s` |
| Gallery Containers | `python scripts/tests/test_galleries_ace.py -v` | `4/4 OK` (`rc=0`, `40.735s`) | `40.86s` |
| Desktop Vue Track | `python scripts/tests/test_vue_desktop_track.py -v` | `3/3 OK` (`rc=0`, `67.780s`) | `67.93s` |
| `V-NEG` & `B-A01` | `python scripts/tests/test_v_neg_and_ba01.py` | `5/5 passed` (`rc=0`) | `8.13s` |
| `V-HOST` / `V-PROOF` / `V-MIX` | `python scripts/tests/test_host_proof_mix.py -v` | `4/4 OK` (`rc=0`, `77.627s`) | `77.80s` |
| `os-desktop` Rust Suite | `cargo test -p os-desktop --offline` | `36/36` unit + `5/5` `ace_desktop` (`rc=0`, `Cargo.lock` unchanged) | `81.37s` |

### Tracked Upstream Boundaries (`docs/plans/DEBTS.md`)
- `OS064-AC-PKG-COLON` (**closed**, `auto-ui@5fb02719`): `shell/{switcher,notification_center,dashboard}.at` on `AC` package lane now pass via `ace_ac_guest::sanitize_module_stem`.
- `OS064-A2R-DESKTOP-STORAGE` (**open**): `shell/desktop.at` `MenuRemove` hits `a2x.unsupported-stmt` (`Eval` outside A2R compute surface); verified behaviorally on `ace` (AV).
- `OS064-UIGALLERY-VUE-ONLY` (**open / by-design boundary**): `ui-gallery` `pac.at` declares `render: "vue"`, verified via Vue production `vite build` + `AUTO_UI_ENGINE=vm` refusal.
- `OS064-VUE-HOST-API-GLUE` (**open**): legacy Vue `generate_desktop_host` skips apps without `src/back/api.ts` glue (e.g., `013-todo`, `015-notes`).

## 4. Canonical Spec Updates (`SD-01`..`SD-03`)

| Delta | Target | SHA256 |
|---|---|---|
| `SD-01` / `SD-PHASE` / `SD-OS-WAVES` | [ace-desktop-and-app-compatibility.md](../specs/shell/ace-desktop-and-app-compatibility.md) | `84d9a5fbbbe218d7e21542c0c08cad55cebe6c8aad2943ea7974e1db07abcd31` |
| `SD-02` (`LD-10`) | [desktop-app-launch.md](../specs/shell/desktop-app-launch.md) | `15dd84148e9ee0e1e5309aeba37283d10cad336952fd6dfe70a506b52e900055` |
| `SD-03` | [independent-repositories.md](../specs/apps/independent-repositories.md) | `c954312d398d38c2c30cb78a976f5ab312eaeffad93ba5a30d222a692e3ae9b5` |

## 5. Guarded Cleanup & Retention Registry (`T-07`)

- **Worktree**: `D:/autostack/.wt/os-064` confirmed absent (`git worktree list` clean of `064`).
- **Merged Branches Deleted (`git branch -d`)**:
  - `auto-os`: `plan-064-dev` (`90e950f`) deleted.
  - `auto-ui`: `plan-064-dev` (`ede32fe4`) deleted (`fix/os064-shell-and-musk-upstream` already absent).
  - **Untouched Out-of-Scope Branch**: `auto-ui` `fix/os064-a2r-stem-and-pkg-perf` (`389cba53`, 1 commit ahead of `master`) was **not** deleted and remains for owner review.
- **Artifact Scope (`D:/autostack/plan-artifacts/plan-064/`)**:
  - **Fully deleted (`deleted-at-merge`)**: total reclaimed `73,177` files / `51,197,995,634` bytes; `remaining_files = 0`, `remaining_bytes = 0`, `holds = []` in `D:/autostack/plan-artifacts/.retention/policy.json`.
  - The 4-file candidate bundle (`ace-candidate.json`, `auto-ui-tool.exe`, `ui-desktop.exe`, `auto.exe`) was relocated to gitignored `D:/autostack/auto-os/.auto/ace-candidate/`, and all 5 `auto-os/scripts/tests/*.py` default to `OS_ROOT/.auto/ace-candidate`. Per-app `tests/ace_acceptance.py` suites should pass `AUTO_UI_TOOL_BIN=D:/autostack/auto-os/.auto/ace-candidate/auto-ui-tool.exe`.

## 6. Downstream Handoff Pointers

- `auto-lang/PLAN-984` (`B-CLOSURE`): consumes `PLAN-064` `29/29` active product matrix, `V-SHELL-AGE` 21/21, `test_galleries_ace.py` 4/4, `test_vue_desktop_track.py` 3/3, and `SD-01`..`SD-03`.
- `auto-lang/PLAN-985`: M2-B certification.
- `auto-os/PLAN-075`: ACE/AGE single-window desktop composition (`depends_on: [PLAN-064]`).
