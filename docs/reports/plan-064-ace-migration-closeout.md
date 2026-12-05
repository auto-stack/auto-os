# PLAN-064 Closeout Report — ACE Desktop Host & App Migration Batches

- **Plan**: [064-ace-desktop-and-app-migration-batches.md](../plans/archive/064-ace-desktop-and-app-migration-batches.md) (`PLAN-064`, `r32`, `status: archived`, `103/103`)
- **Date**: 2026-12-05
- **AutoOS Delivery Commits (`main`)**: `6f5782d` (`B-HOST` + `B-PROOF` + `V-MIX` + `SD-01`), `b6f303a` (`B-ASSEMBLY` + `T-05..T-07` + archive), `311e2fd` (`test_host_proof_mix.py` sibling root defaults), plus this closeout commit.
- **Upstream & External Repo Baselines**:
  - `auto-lang`: `master @ 95127a4132` (`PLAN-1216 Wave 5s`)
  - `auto-ui`: `master @ 26ae2453`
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
- **Shell & Ordinary AGE Node Root (`V-SHELL-AGE`)**:
  - `tests/fixtures/shell_age_node_root/` verified on both `AV` (`AUTO_UI_ENGINE=ace`) and `A2R` (`AUTO_UI_ENGINE=a2r`); all 5 `shell/*.at` modules verified in isolated ACE AV execution.

## 2. Independent Review Receipts

- **`B-HOST & B-PROOF Reviewer` (`d9a104a9`)**: **`PASS`** (0 P0, 0 P1; independent 2/2 `test_host_proof_mix.py` `63.919s` / `67.740s` `OK`).
- **`B-ASSEMBLY-R & T-05 Final Reviewer` (`7c2e13e7`)**: **`PASS`** (`B-ASSEMBLY-R: PASS`, `T-05: PASS`; 0 P0/P1/P2; independent `V-SHELL-AGE --strict-shell` 8/8, `V-NEG & B-A01` 5/5, `test_host_proof_mix.py` 4/4 `64.197s`).

## 3. Post-Archive & Post-Cleanup Verification on `main @ 311e2fd`

Executed on `D:/autostack/auto-os` (`main @ 311e2fd`) after `.wt/os-064` removal and after `plan-artifacts/plan-064` scratch cleanup (retaining only the 4-file stamped candidate bundle):

| Gate | Command | Result | Elapsed |
|---|---|---|---|
| Submodule Health | `pwsh -NoProfile -File scripts/check-app-submodules.ps1` | `manifest_repo_entries=28 missing_pac_at=0`, `[app-submodules] healthy` (`rc=0`) | `4.13s` |
| `V-SHELL-AGE` | `python scripts/tests/test_v_shell_age.py --strict-shell` | `8/8 PASS` (`hard_failures=0`, `rc=0`) | `30.17s` |
| `V-NEG` & `B-A01` | `python scripts/tests/test_v_neg_and_ba01.py` | `5/5 passed` (`rc=0`) | `5.86s` |
| `V-HOST` / `V-PROOF` / `V-MIX` | `python scripts/tests/test_host_proof_mix.py -v` | `4/4 OK` (`rc=0`) | `65.874s` |
| `os-desktop` Rust Suite | `cargo test -p os-desktop --offline` | `36/36` unit + `5/5` `ace_desktop` (`rc=0`, `Cargo.lock` unchanged) | `87.23s` |

## 4. Canonical Spec Updates (`SD-01`..`SD-03`)

| Delta | Target | SHA256 |
|---|---|---|
| `SD-01` / `SD-PHASE` / `SD-OS-WAVES` | [ace-desktop-and-app-compatibility.md](../specs/shell/ace-desktop-and-app-compatibility.md) | `89664d20f05e3dcbc1c1061061195996a8e5cadfb9d692754ede0463162c4bb9` |
| `SD-02` (`LD-10`) | [desktop-app-launch.md](../specs/shell/desktop-app-launch.md) | `15dd84148e9ee0e1e5309aeba37283d10cad336952fd6dfe70a506b52e900055` |
| `SD-03` | [independent-repositories.md](../specs/apps/independent-repositories.md) | `c954312d398d38c2c30cb78a976f5ab312eaeffad93ba5a30d222a692e3ae9b5` |

## 5. Guarded Cleanup & Retention Registry (`T-07`)

- **Worktree**: `D:/autostack/.wt/os-064` confirmed absent (`git worktree list` clean of `064`).
- **Merged Branches Deleted (`git branch -d`)**:
  - `auto-os`: `plan-064-dev` (`90e950f`) deleted.
  - `auto-ui`: `plan-064-dev` (`ede32fe4`) deleted (`fix/os064-shell-and-musk-upstream` already absent).
  - **Untouched Out-of-Scope Branch**: `auto-ui` `fix/os064-a2r-stem-and-pkg-perf` (`389cba53`, 1 commit ahead of `master`) was **not** deleted and remains for owner review.
- **Artifact Scope (`D:/autostack/plan-artifacts/plan-064/`)**:
  - Reclaimed: `73,173` files / `50,637,720,355` bytes (~50.64 GB Cargo intermediates, probes, logs).
  - Retained: `4` files / `559,453,519` bytes (`ace-candidate.json`, `auto-ui-tool.exe`, `ui-desktop.exe`, `auto.exe`) under an explicit named hold in `D:/autostack/plan-artifacts/.retention/policy.json` (`scopes["plan-064"]` + `merge_closeouts`), owned by `auto-os/PLAN-064 -> auto-lang/PLAN-984 & PLAN-985` until M2-B release packaging supersedes the debug candidate path.

## 6. Downstream Handoff Pointers

- `auto-lang/PLAN-984` (`B-CLOSURE`): consumes `PLAN-064` `29/29` active product matrix, `V-SHELL-AGE` 8/8, and `SD-01`..`SD-03`.
- `auto-lang/PLAN-985`: M2-B certification.
- `auto-os/PLAN-075`: ACE/AGE single-window desktop composition (`depends_on: [PLAN-064]`).
