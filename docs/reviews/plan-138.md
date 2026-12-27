# Independent Review: PLAN-138 (`ACS-15` Brick 命名迁移：AutoOS 仓盘点、兼容别名与残余门禁)

- **Plan**: [PLAN-138](../plans/archive/138-acs-brick-naming-migration.md)
- **Reviewer**: Independent read-only subagent (`PLAN-138 Independent Reviewer`)
- **Review Rounds**: 2
- **Final Verdict**: `pass` (`0 P0`, `0 P1`, `0 P2`)
- **Reviewed Commits**:
  - Round 1: `d6c8148e90554628a8eecf9a89818a6f603e4a27` → `needs_fix` (`2 P0`, `3 P1`, `2 P2`)
  - Round 2: `b0e65f1b23f6b5c874daf10d2a9e059c38c0df20` → **`pass`** (`0 P0`, `0 P1`, `0 P2`)

## Round-1 Findings & Resolution Verification

| ID | Severity | Finding | Fix Verified in `b0e65f1` |
|---|---|---|---|
| P0-1 | P0 | V-05 wrapper parity test passed non-existent flags and compared `2 == 2`. | Updated V-05 to invoke both scripts with real flags (`--policy-path`, `--explorer-root`, `--center-root`, `--scape-root`), asserting `rc == 0`, identical `entries` schemas & 64-hex creds, and `--check` parity (`status == "unified_direct_submit"`). |
| P0-2 | P0 | `find_forbidden_brick_v1_token` stopped at first bare `.brick/1` on a line and missed `.brick/2`. | Replaced with `find_forbidden_brick_tokens` iterating all `match_indices(".brick/")` per line and capturing every `<ident>.brick/<ver>` token while preserving bare prose comments. |
| P1-3 | P1 | `audit_autoos_repo` missed root `apps.manifest`, `host/quick-lookup/`, `host/lookup-panel/`, and `shell/`. | Explicitly scans root `apps.manifest` plus `scripts/`, `host/`, `shell/`, and `apps/` (`wire_protocol_compat_refs == 227`, `forbidden_brick_v1_violations == []`); verified negative injections fail closed. |
| P1-4 | P1 | `scripts/brick_provision_downloads_policy.py` used `os.execv`, which breaks exit-code/stdout capture on Windows. | Replaced with portable `subprocess.call([sys.executable, str(legacy), *sys.argv[1:]])`. |
| P1-5 | P1 | `todo-brick` listed `"012-calendar"` instead of `"016-calendar"`. | Fixed to `"016-calendar"` matching `apps.manifest`. |
| P2-6 | P2 | Spec env keys (`AUTO_OS_FP_*`) didn't match `apps.manifest`; CLI synopsis omitted `check_protocol` / `--protocol`. | Updated spec to exact `apps.manifest` env keys (`NOTES_FP_CRED`, `WORK_ITEMS_FP_CRED`, `TODO_FP_POLICY`, `DOWNLOADS_FP_CRED`, `DOWNLOADS_POLICY`, `AUTOGET_HANDOFF_CRED`, `AUTO_LOOKUP_FP_POLICY`, `AUTO_LOOKUP_FP_CRED`) and full CLI synopsis. |
| P2-7 | P2 | Extra irrelevant flags accepted across `--op` modes; `check_protocol` accepted untrimmed whitespace. | Enforced `reject_extra_flags` per `--op` and rejected whitespace in `validate_wire_protocol_compat`. |

## Independent Verification Re-Run (Round 2)
- `verify_acs_brick_migration.py --case all`: **6/6 PASS (0 overruns)**
- Live repo audit on `auto-os`: `ok=true`, `wire_protocol_compat_refs=227`, `legacy_scripts_preserved=6/6`, `forbidden_brick_v1_violations=0`.
