# PLAN-150: ACS `v0.6.0-rc2` Four-End Sync & Submodule Pin Reconciliation

- **Status**: archived (4/4)
- **Roadmap**: `ACS-16` / `ACS-RC` ([ACS 系统能力建设路线](../../roadmaps/autoos-capability-system.md#acs-16))
- **Host Repo**: `auto-os`
- **Dependencies**: `auto-os/PLAN-149`, `auto-acs-studio/PLAN-006`, `auto-lang` website `v0.6.0-rc2` sync (`adf2edb0db`), `auto-scape` ACS-01/21 fixes (`a81ee7d1cb`)
- **Report**: [docs/reports/plan-150.md](../../reports/plan-150.md)

## 1. Goal

Complete four-end synchronization of the official `v0.6.0-rc2` 21-capability / 47-record release catalog snapshot (`data_class: "release"`, SHA-256 `ede1da01d361a6bad8d60a667ef827d3927a56b6677db7702261e7566dab5a26`) across AutoOS, AutoLang EN/ZH Website, AutoOS Settings/Desktop (`ui-desktop --acs-eval-status`), and ACS Studio (`auto-acs-studio`), while upgrading AutoOS submodule pins (`apps/auto-acs-studio` -> `ec99361d69`, `apps/auto-scape` -> `a81ee7d1cb`) and verifying historical `v0.6.0-rc1` / `v0.5.0` non-regression.

## 2. Tasks

- [x] **T-01**: Sync `v0.6.0-rc2` snapshot and 21-capability offline guides into `auto-acs-studio` (`PLAN-006`, `ec99361d69`) and pass all four Studio verification suites (`studio_window` 11/11, `studio_guides` 8/8, `studio_flows` 10/10, `studio_project_gen` 5/5).
- [x] **T-02**: Sync `v0.6.0-rc2` snapshot into `auto-lang` EN/ZH website (`adf2edb0db`), promote default version to `0.6.0-rc2` while keeping `0.6.0-rc1` & `0.5.0` intact, and pass `node --test tests/acs-catalog-input.test.mjs` (6/6).
- [x] **T-03**: Upgrade `apps/auto-acs-studio` and `apps/auto-scape` gitlinks & `apps.pins.json`, update `release/acs/v0.6.0-rc2/rc-freeze.json`, add `scripts/tests/verify_acs_v06_rc2_parity.py`, and verify `verify-app-links.py --metadata-only` (26/26) + four-end parity with real compiled `ui-desktop`, real Node.js website loader, and real headless Weston native ACE Studio window.
- [x] **T-04**: Complete independent cross-repo review, update `docs/roadmaps/autoos-capability-system.md`, `docs/plans/DEBTS.md`, `docs/reports/plan-150.md`, and `docs/plans/.next-id` (`150 -> 151`).
