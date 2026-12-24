# PLAN-113 r1 · Independent Final Review

- **plan_id**: `PLAN-113` (r1 — `M3.5 · Spark 首发应用最终修复与 ARM64 复验`)
- **review_scope**: `final`
- **verdict**: **`final pass`**
- **reviewer**: Independent read-only review subagent (`research`, conversation `9f4f8c91-2ec6-47ab-9c56-752f69cbdf53`; separate context from implementation; no files edited, committed, merged, or deleted)
- **date**: 2026-12-24
- **limits**: Read-only verification against frozen commits and existing on-disk receipts. Did not re-run live X11/Xvfb desktop sessions or KVM/QEMU guest boots; independently re-ran `reconcile_s5bk.py`, `verify_arm64_guest_business.py audit-matrix`, `verify_spark_windows.py check`, all 5 V-05 negative-control replays, ELF checks, git diffs/hygiene checks, and all 4 Python unit-test suites (with `-B` and per-case timing).

## Frozen Baselines & Worktree Hygiene

| Repo | Worktree | Branch | Base | `reviewed_commit` (exact HEAD) | Clean | Symlinks |
|---|---|---|---|---|---|---|
| `auto-os` | `/home/zpm/autostack/.wt/os-113/auto-os` | `plan-113-dev` | `12e64890354a167952f8eb06f4d33a5254d81ce2` | `1e2ac23335712f487fb2880caadf72288f7c71e9` | Yes | 0 |
| `auto-launcher` | `/home/zpm/autostack/.wt/os-113/auto-launcher` | `plan-113-dev` | `ca9de3b285b4` | `49a4b79d847885bd7c4c06eb3012de47d827e548` | Yes | 0 |
| `auto-os-config` | `/home/zpm/autostack/.wt/os-113/auto-os-config` | `plan-113-dev` | `ebdc161c348c` | `30ca3d95b20a93820271a9ab30817b476147df47` | Yes | 0 |

Guard checks:
- `auto-os`: `docs/reports/plan-105-spark-ledger.json` untouched (`146` rows intact); `apps/auto-explorer` gitlink untouched (`0afd1d5`); `.autoos/specs.json` untouched/absent.
- `auto-os-config`: `auto-os-config-back/Cargo.lock` untouched.
- All 3 worktrees clean with 0 symlinks after independent read-only unit-test runs.

## Code Diff vs Scope

- **`auto-launcher` (`ca9de3b285b4..49a4b79d8478`)** — 2 files (`+206/-8`):
  - `src/front/app.at`: Guards the single `process.spawn` call with `if Env.track() == "vm"`; preserves `--launch-installed`, `--render-mode`, `--packages-root`, and `--release-manifest`. Non-VM branch sets `.launch_error = "launch failed: installed launch requires vm/a2r runtime"` and returns without spawning or committing recent. Resets `.q = ""` in `.Open` and guards `.SetQ` with `if .visible != "1" { return }` to eliminate late-keystroke leaks.
  - `tests/verify_spark_launcher.py`: Adds `test_v05_installed_launch_contract`; tunes `av-rq` typing cadence (`char_delay=0.18, enter_delay=0.5`) and uses `wait_for_palette_open` in Phases 2/3.
- **`auto-os-config` (`ebdc161c348c..30ca3d95b20a`)** — 2 files (`+360/-81`):
  - `tests/verify_spark_settings.py`: `WindowSession` strips inherited `AUTOTERM_ENGINE_DLL` for `self.is_a2r` positive runs; adds `_make_tree_writable` so negative controls operate on isolated writable copies without modifying the sealed original (`orig_sidecar_sha` asserted unchanged); preserves the AV dev-mode interactive missing-lib refusal path; adds strict `validate_sidecar_controls` and `mapped_lib_path` checks across all 5 sidecar controls.
  - `tests/test_verify_spark_settings.py`: Adds `test_10_a2r_requires_sidecar_controls_and_rejects_path_or_override_gaps`.
- **`auto-os` (`12e64890354a..1e2ac2333571`)** — 8 files (`+1086/-21`):
  - `scripts/spark_windows/scenes.json`: Declares `source_repo: "auto-term"` and `pac: "app"` on both `auto-term.a2r` and `os-config.a2r`.
  - `scripts/verify_spark_windows.py`: Threads `sources` into `build_sidecar_lib`, resolves explicit `source_repo`/`pac`, rejects symlinks and non-AArch64 ELFs.
  - `experiments/aunix-arm64/guest.nix`: Adds `os111SealedPkg` bundling sidecar libs + `package-manifest.json`, removes `/etc/os111/raw/...` sidecar dirs from `LD_LIBRARY_PATH`/`NIX_LD_LIBRARY_PATH`, pins `pkgs.xdg-utils` and `pkgs.sqlite`.
  - `scripts/verify_arm64_guest_business.py` + `scripts/tests/test_verify_arm64_guest_business.py`: Adds `QmpClient` and strict business/recovery validators (`validate_notes_receipt`, `validate_explorer_receipt`, `audit_s5bk_business`).
  - `docs/reports/plan-113-s5bk-matrix.json` and `docs/plans/113-m35-spark-final-repairs-and-revalidation.md` §9 receipts.

## Acceptance & Evidence Map

| Criterion | Status | Verified Evidence & Assertions |
|---|---|---|
| **AC-01 / V-01** | **PASS** | `$L/candidate-manifest.json` records full SHAs/trees/locks and `bed56a4` composite deltas (`auto-explorer@0afd1d5` excluded, `auto-launcher` +23, `auto-os-config` +25). `git -C $L/explorer-reconstruct write-tree` == `7d3ba5c1a02163273057ecbefe93c50e91dc83dc` (HEAD `02d8886b3f6b41d9ef6dea77b3c30d1a276f9a9a`). `$L/sources/SOURCES.json` exports 7 repos including frozen `auto-explorer@73807229fa264ab7dd716a8212fb9543d1f07e24`. `$L/v01-negatives.json` 4/4 rejected. `$L/tools/{auto,auto-ui-tool,emit-aunix-a2r-app}` verified `ELF64` `AArch64`. |
| **AC-02 / V-02** | **PASS** | `auto-launcher/L/run-all.stdout.json`: `av-independent` (row 72, `39854.5ms`), `av-rq` (row 75, `49661.8ms`), `a2r-independent` (row 77, `56363.2ms`), `a2r-rq` (row 79, `57745.0ms`), `v01`, `v03`, `v04_negatives`, `v05_installed` all `pass`. `run-negative-controls.stdout.json`: `v04_negatives` `pass`. |
| **AC-03 / V-03** | **PASS** | Baseline repro confirmed in `auto-os-config/L/repro-ebdc161/ind.stderr.log` (`[package-verify] rejecting AUTOTERM_ENGINE_DLL override in packaged mode`). All 5 modes PASS (`backend-only`, rows 139/141/143/145). Both A2R runs map exact sealed `$L/packages/os-config/pkg/lib/libautoterm_core.so` (`fb677c8b6df66c097c539902e9c698889fd7619b0ad2916dcc1ec06bdaea7be7`). 5/5 sidecar negatives rejected with `spawned_child=false`. `sidecar-term-notes-controls.json` confirms `auto-term` valid/missing/tampered/env_override and `015-notes` non-sidecar / forged-sidecar controls. |
| **AC-04 / V-04 & V-05** | **PASS** | All 6 `flake-02` guest runs have `base_after == ff6ec1aec990be621a96a8527c67aaed73e1b324c1a3535fd43bdba37b7fda16` (`desktop-repro-01` is on `flake-01` `52d627f59098...`). Independent re-runs: `verify_spark_windows.py check --root $L/win-20` → `20/20 pass`; `reconcile_s5bk.py` → `rc=0` (`total_cells: 20, pass: 10, excluded: 10`); `verify_arm64_guest_business.py audit-matrix` → `rc=0` (`{"ok": true, "errors": []}`); 5/5 V-05 negative-control replays rejected `rc=1`. Explorer `73807229` Linux rows 66/68/70 `pass`; row 64 honestly retained as 4 failed debug-AV harness replays (Non-Blocking Note #1). |
| **AC-05** | **PASS** | Independently verified across all 3 repos and artifact trees; zero unresolved blocking defects, zero silent exclusions, zero unapproved contract changes. |

## Independently Measured Unit Test Timings (all `<= 10.000s`)

| Suite | Tests | OK | Max Single Case | Total |
|---|---|---|---|---|
| `auto-os-config/tests/test_verify_spark_settings.py` | 10 | Yes | `0.000056s` | `0.0396s` |
| `auto-os/scripts/tests/test_verify_spark_windows.py` | 17 | Yes | `3.347219s` (4 new sidecar cases `0.000253s–0.000962s`) | `18.6023s` |
| `auto-os/scripts/tests/test_verify_arm64_guest_business.py` | 6 | Yes | `0.000050s` | `0.0036s` |
| `auto-os/tests/test_arm64_guest.py` | 21 | Yes | `0.310684s` | `0.8613s` |

## Findings

### Blocking Findings
None.

### Non-Blocking Notes (carried forward into `docs/reports/plan-113.md`)
1. **Explorer `73807229` Linux row 64 (`av-independent`) harness variance**: All 4 replays in `$L/exp-73807229/out-row64-*.json` remain honestly marked `fail`: `av-ind-replay` (`16500ms`, failed to enter dir), `clean` (`35135ms`, both files reached receiver with 3 lines), `copy` (`15488ms`, `toast_msg` assertion at `a2r_window_flow.py:1628`), `final` (`39980ms`, passed both opens + delete then stopped on `toast_kind == '"info"'` vs `'error'` at line 1930). Acceptable non-blocking because frozen `73807229` was untouched, rows 66/68/70 passed on `73807229`, and OS-112 already verified row 64 `pass` (`41.328s`) on byte-identical `73807229`/`78868e88`/`ec3e7987`.
2. **`desktop-biz-rq-01` outer 20m deadline & exact shot filenames**: `desktop-biz-rq-01/result.json` has `ok: false, error: "TimeoutError: deadline expired"` with `base_after` unchanged (`ff6ec1aec990...`). All Explorer `a2r-rq` business assertions and screenshots exist on disk under actual names `08a-conflict.png`, `08b-skipped.png`, `08b2-home.png`, `08b3-in-ro.png`, `08c-ro-paste.png`, `08d-exp-summary.png`, `08e-exp-recv-and-cjk.png`.
3. **`desktop-c4-01` `015-notes` `a2r-rq` Chinese seed note**: Due to `cosmic-term` drag-select returning empty clipboard (`CLIP=`), `中文笔记OS113RQ_RO` was seeded via real `015-notes` `a2r-independent` UI MCP (not direct DB write), while RO rejection, DB SHA preservation, draft preservation, retry without duplicates, `host_lost_rc=0`, and fresh-PID reopen match were executed in `a2r-rq`, and ASCII creation + RO visible error were also proved directly in `a2r-rq`.
4. **Minor receipt traceability notes**:
   - In `auto-launcher/L/repro-ca9de3b/`, `exact-av-*.err` stopped at `expected 1st launch (auto-term), got []` and `av-*.err` stopped at `VM_SESSION_FATAL: Failed to read file: No such file or directory`; `docs/reports/plan-113.md` cites the exact underlying log reference.
   - In `auto-os-config/L/sidecar-term-notes-controls.json`, `notes_forged_sidecar` was rejected with `verify_rc: 1` due to an invalid ELF header in `lib/unexpected.so`, and `auto_term_env_override` has `verify_rc: 0` (`skipped-env-override`) and `startup_rc: 1` (`rejecting AUTOTERM_ENGINE_DLL override in packaged mode`).

## Frozen Document Delta & Pending Closeout Gates

- **SD / Contract delta**: None (`supersedes_spec_components: []`, `new_spec_components: []`, `touched_goals: []`). Restores existing host, sealed-package, and guest business contracts without changing public interfaces or `.autoos/specs.json`.
- **Pending closeout gates (owned by merge)**:
  - **T-07**: Land `auto-launcher` and `auto-os-config` (`--ff-only`), write `docs/reports/plan-113.md`, update `docs/plans/DEBTS.md` (`#os113-final`) and `auto-lang` roadmap/execution docs, keep `apps/auto-explorer` gitlink at `0afd1d5`, hand off to `1420 T-04`.
  - **T-08**: Archive `PLAN-113`, land `auto-os` (`--ff-only`), verify delivery identity & guarded cleanup of worktrees, branches, and `plan-artifacts/plan-113`.
