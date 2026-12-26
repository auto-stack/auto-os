# Independent Review: PLAN-134 (`ACS-08` APE 只读下载状态项样板)

- **Plan**: [PLAN-134](../plans/archive/134-acs-ape-readonly-sample.md)
- **Reviewer**: Independent read-only subagent (`PLAN-134 Independent Reviewer`)
- **Review Rounds**: 2
- **Final Verdict**: `pass` (`0 P0`, `0 P1`, `0 P2`)
- **Reviewed Commits**:
  - Round 1: `0c68893b45d460952427e73052b94e879d77fdac` → `needs_fix` (`0 P0`, `3 P1`, `3 P2`)
  - Round 2: `8495e04e2200a3e95271c56d4c17978d2b41acf4` → **`pass`** (`0 P0`, `0 P1`, `0 P2`)

## Round-1 Findings & Resolution Verification

| ID | Severity | Finding | Fix Verified in `8495e04` |
|---|---|---|---|
| P1-1 | P1 | `validate_id` silently trimmed whitespace/control chars and callers discarded normalized `version`, enabling revocation/same-version bypass. | `validate_id` rejects leading/trailing whitespace & control chars without `.trim()`, `install_plugin` / `hot_update` assign validated `id`/`version`, and `read_plugin_projection` validates `plugin_id` upfront. Covered by unit test. |
| P1-2 | P1 | Narrow markup denylist missed `<img ...>`, `<svg/onfocus=...>`, spaced `onerror =`, `vbscript:`, and `data:` payloads. | `contains_unsafe_markup` rejects `<`, `>`, control chars, `javascript:`, `vbscript:`, `data:`, and word-bounded `on<event>=` (including optional spaces before `=`), while allowing safe text like `"Connection: online"`. Covered by unit test. |
| P1-3 | P1 | Fail-open CLI parsing (unknown `--scenario`, dangling flags, flag-as-value, non-directory `--work-dir`, silent `--iterations 0` clamp). | Strict `parse_cli_flags` rejects unknown/duplicate/dangling/flag-as-value args; `--scenario` validated upfront; `--iterations` requires `10..=50000`; `validate_work_dir_safe` checks ancestor symlinks and `!meta.is_dir()`. 14/14 negative CLI probes rejected with `rc=1`. |
| P2-1 | P2 | Unbounded `tasks`, `plugins`, permission sets, and `label_prefix`. | Enforced `MAX_TASKS = 4096`, `MAX_PLUGINS = 64`, `MAX_PERMISSIONS_PER_SET = 32`, and `MAX_LABEL_BYTES` with typed errors. |
| P2-2 | P2 | `restart_download_service` allowed reusing identical `service_instance_id`; `rollback_plugin` left `pending_update` dangling. | `restart_download_service` rejects same-ID reuse; `rollback_plugin` clears `entry.pending_update = None`. |
| P2-3 | P2 | Missing explicit pre-crash & pre-disable stale-callback assertions; unused `PluginState` variants; minor doc drift. | Added pre-crash and pre-disable (disabled & post-re-enable) stale-callback checks in both CLI verifier and unit tests; pruned unused `PluginState` variants; aligned plan & spec docs. |

## Independent Verification Re-Run (Round 2)
- `AUTO_OS_DESKTOP_BIN=.../ui-desktop python3 scripts/tests/verify_acs_ape_sample.py --case all` → **PASS (6/6, 0 overruns)**
  - `OFF: proc_wall=3.0ms cold=95us avg=156ns p95=144ns rss=14400KiB`
  - `ON:  proc_wall=7.6ms cold=140us avg=9009ns p95=8992ns rss=14972KiB`
- `ui-desktop --acs-ape-sample-bench --mode both --iterations 100` → **PASS (`rc=0`)**
- 14/14 negative CLI edge probes → **PASS (all rejected with `rc=1`)**
