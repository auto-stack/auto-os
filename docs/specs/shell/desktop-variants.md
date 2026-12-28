# Auto Desktop Variants, Isolated Preview & Safe Rollback (SD-02)

> Plan: `PLAN-123` (`UX-07`, `plan_revision: 2`)

## 1. Versioned Component Contract (`autoos-shell-contract/v1`)
- All built-in and user-authored Auto desktop variants consume the same versioned 5-face component contract (`shell.at`, `desktop.at`, `dashboard.at`, `switcher.at`, `notification_center.at`) with `contract_version = 1`.
- Built-in checked layouts:
  1. `bottom_dock_bar` (immutable default safe desktop): bottom bar (`h=62`, edge margin `12`), integrated dock.
  2. `split_top_bar_dock`: top status/workspace/tray bar (`h=64`, `top_inset=68`) + independent centered bottom dock (`h=64`, `bottom_inset=68`); dynamically syncs `DesktopGridState` (`bar_top=68`) and live widget rects so desktop icons, widgets, and app window titlebars never clip behind the top bar, and anchors Control Center / Clock popovers top-right directly beneath the top bar. Legacy `shell.dock.position=top` maps cleanly to `split_top_bar_dock`.
- Switching layout variants preserves all running app windows, workspace layouts, notification center state, music queue, theme family, font scale, density, motion preference, and wallpapers (Purple Thunder, Tea House, user dual slots, optional Basalt Tide).
- Narrow viewports (`< 960px`) collapse secondary controls while always keeping input source, active workspace, exit, settings, and recovery entry reachable.

## 2. User Package Admission & Restricted Capabilities
- Interpreted `AUTO_SHELL_PACK` execution remains unconditionally rejected (`ace.ui/vm-retired`).
- Admission (`validate_variant_package`) invokes the real AutoLang/AutoUI parser (`UiParser::parse_domain(&UiDialect)` + `lower_ui`) plus whitespace-normalized policy and scalar type checks (`int`/`float`/`str`/`bool`), verifying contract version, generated artifact freshness digest, declared permission whitelist (`shell.layout`, `shell.task_summary`, `shell.widget_span`, `shell.island_view`, `shell.tray_readonly`, `shell.quick_action`), asset presence, viewport bounds, trusted reserved zone non-occlusion (recovery + privacy areas), unbindable recovery shortcut protection (`Ctrl+Alt+Shift+R`), and forbidden primitives (`std.fs`, `std.net`, `std.process`, `sys.kill`, `unsafe`, `dlopen`, raw HTTP URLs, raw keystrokes/other-window drafts, raw system shutdown bus).
- Any failure reports exact `stage`, `code`, `file`, `line`, and `message` without affecting the running desktop.

## 3. Isolated Preview & Resource Budgets
- Frozen resource budgets (`VariantResourceBudget`): compile `<= 5000 ms`, CPU `<= 35%`, memory `<= 128 MB`, IPC `<= 120 msg/s`, max widgets `16`, consecutive crash limit `3`.
- Isolated preview executes in a stripped child process (`ui-desktop --internal-variant-preview`, `env_clear()`) under a real parent watchdog enforcing wall-clock timeout and Linux `/proc/<pid>/status` `VmRSS` memory limits (`kill()` + `wait()` on breach, zero orphan processes): clicks emit simulated actions only (`real_service_calls == 0`), sensitive reads are denied, permission revocation bumps generation and drops stale callbacks, and single extension faults isolate only that extension.
- **Settings & User Copy Workflow**: The trusted desktop host provides the live **桌面变体工坊 (Variant Studio)** sheet (launched from Control Center `变体工坊`), allowing users to copy built-in Auto templates to isolated `<XDG_CONFIG_HOME>/autoos/variants/user-copy/`, validate with the real AutoUI parser, run the isolated preview child process, start a 15-second host trial with digest lock, or enter safe recovery. (Because `apps/auto-os-config` is a pinned submodule under `apps.pins.json` cross-repo ownership, `desktop_page.at` consumes the same `--ux07-op` / `desktop-variant.json` contract in its own repo without dirtying the pinned gitlink here.)

## 4. Trial, Atomic Confirmation & Safe Desktop Recovery
- Preview, trial, and confirmation verify the exact same SHA-256 package digest; post-preview edits to source or permissions are rejected until re-validated.
- Trial state is persisted atomically BEFORE mounting the candidate (`desktop-variant.json` + `.bak.json` + `.corrupt.json` quarantine; never writes `.autoos/specs.json`).
- Host holds an independent 15-second auto-revert countdown (`DEFAULT_VARIANT_TRIAL_MS = 15_000`). Timeout, cancel, disk-full write failure, hang, or power-cut reverts cleanly to `last_good_variant_id` without terminating business apps or overwriting layouts/user source files.
- Reaching 3 consecutive failures, dual-corrupt candidates, or pressing the unbindable recovery shortcut (`Ctrl+Alt+Shift+R`) / greeter safe-mode enters immutable `bottom_dock_bar`, quarantines bad variants (zero retry loop), disables custom variants on next login (while still preserving explicitly confirmed checked built-in variants like `split_top_bar_dock` across restarts), and keeps lockscreen, privacy indicators, and recovery always reachable. Trusted Trial/Safe banners consume pointer presses inside their bounds so clicks never leak to underlying desktop widgets.
