# ACE Desktop & App Compatibility (SD-01)

> Plan: `PLAN-064` (`docs/plans/archive/064-ace-desktop-and-app-migration-batches.md`, `archived`, `103/103`)

## 1. Host Architecture & Candidate Identity

- **Candidate Digest (`D:/autostack/plan-artifacts/plan-064/auto-os/build/debug/ace-candidate.json`)**:
  - `auto-ui-tool.exe`: `c2eb24c63b0e39793baf2d756739727502add5f4723ac1db5a1fde557f1be387`
  - `ui-desktop.exe`: `35c4ffc74326f2be5244d68dcb0d75ae623ab87723c98b643e4148a2d51fba0c`
  - `auto.exe`: `2ae303d6992b9420b130458f3cf6de48aeac711d3640752b93d7372e8f3c6562`
- **Host dispatcher**: `host/desktop/src/ace_host.rs` (`ui-desktop.exe --ace-launch ...`, `--ace-stamp-candidate`, `--ace-engine <ace|a2r|ac>`).
  - Enforces blake3 candidate verification against `ace-candidate.json` (`auto-ui-tool.exe`, `ui-desktop.exe`, `auto.exe`) before spawning any ACE app process.
  - Refuses legacy `vm` / `legacy` engine values (`resolve_engine` -> named rejection, no fallback to legacy VM).
  - Spawns `auto-ui-tool.exe --internal-vm-exec-ace <app.at>` with `AUTO_UI_ENGINE=<ace|a2r|ac>`, adopting child windows by PID into native desktop slots.
- **MIN-A-OS Proof Chain**: `host/desktop/src/ace_min.rs` (`ui-desktop.exe --ace-min <id>`).
  - Binds frozen Node candidates (`ace.hello.min`, `ace.counter.min`) with blake3 source pins (`CANDIDATES`), verifies `p980_ui980_native` SDK identity, exercises zero-UI-effect refusal legs (`BAD_OP`, `UNKNOWN_HANDLE`, `SESSION_CLOSED`, provider revoke + readmit), and validates post-close `SESSION_CLOSED`.

## 2. Shell & Ordinary AGE Node Root Compatibility (`V-SHELL-AGE`)

Verified by `scripts/tests/test_v_shell_age.py --strict-shell`:
- **Ordinary AGE Node Desktop Root** (`tests/fixtures/shell_age_node_root/`): passes both `AUTO_UI_ENGINE=ace` (AV lane) and `AUTO_UI_ENGINE=a2r` (A2R lane).
- **Desktop Shell Modules** (`shell/shell.at`, `shell/desktop.at`, `shell/switcher.at`, `shell/notification_center.at`, `shell/dashboard.at`): all 5 pass isolated ACE AV execution (`PLAN-1216 Wave 5s` added `Str.contains` support via `__ace_text_find` / `MirInstr::StrFind` + `av.text.scan/1` on `TextRecord`/`AgeH0`/`Collections`/`is_age_family()`).

## 3. Product App Migration & Retirement Matrix

- **Migrated & Verified Active Apps (29/29)**:
  - Demo/core & product apps (`002-counter` .. `030-auto-get`, `013-todo`, `015-notes`, `auto-term`, `auto-explorer`, `jade-edit`, `os-config`, `jade-garden`, `auto-musk`) declare `"launch": "ace"` (`28` ACE UI apps + `1` native `auto-scape`), route backend/system/OS calls through checked `#[api]` endpoints with `.await`, and pass isolated `tests/ace_acceptance.py` suites + independent reviews.
  - `jade-garden` (`D:/autostack/auto-down/jade-garden`, `master @ 5b2dd60`) and `auto-musk` (`D:/autostack/auto-musk`, `main @ df232ca`) use standalone `front/ace/` packages so their Vue SFC trees (`front/auto/` / root `src/front/`) remain untouched.
- **Retired / Reconciled (`B-A01`)**:
  - `auto-kanban` is retired from `apps.manifest` / `.gitmodules` and superseded by `013-todo` (`active`, `"launch": "ace"`) + `host/desktop/src/entry_migration.rs`; historical `D:/autostack/auto-kanban` remains intact (`scripts/tests/test_v_neg_and_ba01.py`).
- **Host, Proof & Mix Verification (`B-HOST` + `B-PROOF` + `V-MIX`)**:
  - `AUTO_OS_ACE_MIN_E2E=1 cargo test -p os-desktop --features ace-min -- --test-threads=1`: **46/46 PASS** (`37` unit + `5` `ace_desktop` + `4` `ace_min`).
  - `python scripts/tests/test_host_proof_mix.py -v`: **2/2 consecutive 4/4 `OK`** (`63.023s` / `62.781s`), independent `B-HOST & B-PROOF Reviewer` (`d9a104a9`) **`PASS`** (`63.919s` / `67.740s`).

## 4. Verification Gates

| Gate | Command | Scope |
|---|---|---|
| `V-SHELL-AGE` | `python scripts/tests/test_v_shell_age.py --strict-shell` | Candidate manifest, AGE Node root (AV+A2R), all 5 `shell/*.at` modules |
| `V-NEG` & `B-A01` | `python scripts/tests/test_v_neg_and_ba01.py` | Submodule detector, missing `pac.at` rejection, `vm` engine refusal, `B-A01` retirement |
| `V-HOST` / `V-PROOF` / `V-MIX` | `python scripts/tests/test_host_proof_mix.py -v` | `--ace-min` proof, dual-app `--ace-launch` activate/close/reopen, tampered digest & `vm` refusal, heterogeneous `V-MIX` |
| Submodule Health | `pwsh -File scripts/check-app-submodules.ps1` | Submodule initialization, `pac.at` presence, bulk-delete guard |
