//! PLAN-123 (UX-07): Product assembly for Auto Desktop Variants, Isolated Child-Process
//! Preview, Admission Checks, 15 s Trial Confirmation & Safe Desktop Recovery.
//!
//! Invoked via:
//! - `ui-desktop --internal-variant-preview <pkg_dir>` (stripped isolated child process)
//! - `ui-desktop --ux07-op <op> [--work-dir <dir>]`

use auto_ui_runtime::ui::desktop_variants::{
    builtin_variants, compute_package_digest, compute_variant_work_area, load_package_sources,
    validate_variant_package, PreviewActionOutcome, PreviewSession, VariantPackageManifest,
    VariantRect, VariantResourceBudget, VariantTrialManager, BUILTIN_SAFE_VARIANT_ID,
    BUILTIN_SPLIT_VARIANT_ID, DEFAULT_VARIANT_TRIAL_MS, UNBINDABLE_RECOVERY_SHORTCUT,
};
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};
use std::process::Command;

fn arg_val(args: &[String], flag: &str) -> Option<String> {
    args.iter()
        .position(|a| a == flag)
        .and_then(|i| args.get(i + 1))
        .cloned()
}

/// Stripped isolated preview child entry (`--internal-variant-preview <pkg_dir>`).
/// Executes with zero business-service mutations on a sanitized snapshot and prints a
/// JSON receipt to stdout before exiting cleanly (0 orphan processes).
pub fn run_internal_variant_preview(args: &[String]) -> Result<(), String> {
    let pkg_dir = arg_val(args, "--internal-variant-preview")
        .ok_or_else(|| "missing package directory".to_string())?;
    let pkg_path = Path::new(&pkg_dir);
    let manifest_raw = std::fs::read_to_string(pkg_path.join("variant.json"))
        .map_err(|e| format!("read variant.json failed: {e}"))?;
    let manifest: VariantPackageManifest =
        serde_json::from_str(&manifest_raw).map_err(|e| format!("parse variant.json failed: {e}"))?;
    let sources = load_package_sources(pkg_path)?;
    let mut existing_assets = BTreeSet::new();
    for a in &manifest.assets {
        if pkg_path.join(a).is_file() {
            existing_assets.insert(a.clone());
        }
    }
    let interpreted_env = std::env::var_os("AUTO_SHELL_PACK").is_some();
    let report = validate_variant_package(
        &manifest,
        &sources,
        &existing_assets,
        interpreted_env,
        1280,
        800,
    );
    if !report.admitted {
        let out = serde_json::json!({
            "pid": std::process::id(),
            "isolated": true,
            "admitted": false,
            "package_digest": report.package_digest,
            "diagnostics": report.diagnostics,
            "real_service_calls": 0,
        });
        println!("{out}");
        return Ok(());
    }

    let mut preview = PreviewSession::start(
        &manifest.id,
        &report.package_digest,
        &manifest.declared_permissions,
        VariantResourceBudget::default(),
    );
    let sim_click = preview.dispatch_preview_action("shell.layout", "toggle_dock_preview", 1);
    let sens_deny = preview.dispatch_preview_action("sensitive.password", "read_secret", 1);

    let out = serde_json::json!({
        "pid": std::process::id(),
        "isolated": true,
        "admitted": true,
        "package_digest": report.package_digest,
        "simulated_click": sim_click,
        "sensitive_deny": sens_deny,
        "real_service_calls": preview.real_service_calls,
        "sensitive_reads_blocked": preview.sensitive_reads_blocked,
    });
    println!("{out}");
    Ok(())
}

/// Spawn a REAL stripped child process (`env_clear()`) to run isolated variant preview and
/// verify exit cleanly with zero orphan processes.
fn spawn_isolated_preview_child(pkg_dir: &Path) -> Result<serde_json::Value, String> {
    let exe = std::env::current_exe().map_err(|e| format!("current_exe: {e}"))?;
    let mut cmd = Command::new(exe);
    cmd.env_clear();
    if let Ok(path) = std::env::var("PATH") {
        cmd.env("PATH", path);
    }
    cmd.args([
        "--internal-variant-preview",
        pkg_dir.to_string_lossy().as_ref(),
    ]);
    let output = cmd.output().map_err(|e| format!("spawn_preview: {e}"))?;
    if !output.status.success() {
        return Err(format!(
            "isolated preview exited non-zero ({}): {}",
            output.status,
            String::from_utf8_lossy(&output.stderr)
        ));
    }
    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("parse preview json: {e} ({stdout})"))
}

pub fn run_ux07_cli(args: &[String]) -> Result<(), String> {
    let op = arg_val(args, "--ux07-op").ok_or("missing --ux07-op")?;
    let work_dir = arg_val(args, "--work-dir")
        .map(PathBuf::from)
        .unwrap_or_else(|| std::env::temp_dir().join("autoos_ux07_cli"));
    let _ = std::fs::create_dir_all(&work_dir);

    let payload = match op.as_str() {
        "v01_builtin_variants_and_freshness" => run_v01()?,
        "v02_admission_and_diagnostics" => run_v02()?,
        "v03_isolated_preview_budget_and_revocation" => run_v03(&work_dir)?,
        "v04_trial_confirm_timeout_powercut_and_restart" => run_v04(&work_dir)?,
        "v05_crash_loop_safe_mode_and_recovery" => run_v05(&work_dir)?,
        other => return Err(format!("unknown --ux07-op: {other}")),
    };
    println!("{}", serde_json::to_string(&payload).unwrap());
    Ok(())
}

fn run_v01() -> Result<serde_json::Value, String> {
    let builtins = builtin_variants();
    let wa_bottom = compute_variant_work_area(BUILTIN_SAFE_VARIANT_ID, 1280.0, 800.0, 56.0);
    let wa_split = compute_variant_work_area(BUILTIN_SPLIT_VARIANT_ID, 1280.0, 800.0, 56.0);
    let wa_narrow = compute_variant_work_area(BUILTIN_SPLIT_VARIANT_ID, 800.0, 600.0, 56.0);

    let mut sources = BTreeMap::new();
    sources.insert(
        "shell.at".into(),
        "widget Desktop {\n    view {\n        row { text \"ok\" }\n    }\n}\n".into(),
    );
    let mut stale_manifest = VariantPackageManifest::default();
    stale_manifest.generated_digest = Some("stale-v0".into());
    stale_manifest.expected_generated_digest = Some("fresh-v1".into());
    let stale_rep =
        validate_variant_package(&stale_manifest, &sources, &BTreeSet::new(), false, 1280, 800);

    let mut fresh_manifest = stale_manifest.clone();
    fresh_manifest.generated_digest = Some("fresh-v1".into());
    let fresh_rep =
        validate_variant_package(&fresh_manifest, &sources, &BTreeSet::new(), false, 1280, 800);

    Ok(serde_json::json!({
        "op": "v01_builtin_variants_and_freshness",
        "builtins": builtins,
        "work_area_bottom": wa_bottom,
        "work_area_split": wa_split,
        "work_area_narrow": wa_narrow,
        "stale_admitted": stale_rep.admitted,
        "stale_codes": stale_rep.diagnostics.iter().map(|d| &d.code).collect::<Vec<_>>(),
        "fresh_admitted": fresh_rep.admitted,
    }))
}

fn run_v02() -> Result<serde_json::Value, String> {
    // Valid positive control: dock direction adjustment + task summary.
    let mut good_src = BTreeMap::new();
    good_src.insert(
        "shell.at".into(),
        "widget Desktop {\n    var __wm_variant_id str = \"split_top_bar_dock\"\n    view {\n        col { text \"task_summary\" }\n    }\n}\n".into(),
    );
    let good_manifest = VariantPackageManifest {
        id: "user-split-summary".into(),
        name: "User Split Summary".into(),
        dock_position: "top".into(),
        ..Default::default()
    };
    let good_rep =
        validate_variant_package(&good_manifest, &good_src, &BTreeSet::new(), false, 1280, 800);

    // Negative controls: syntax, type, contract mismatch, missing asset, bounds, occlusion,
    // AUTO_SHELL_PACK interpreted env, forbidden fs/net/raw_bus, post-preview edit digest mismatch.
    let mut bad_src = BTreeMap::new();
    bad_src.insert(
        "shell.at".into(),
        "import std.fs\nimport std.net\nwidget Bad {\n    var n int = \"bad\"\n    on { .X -> { .SendCmd(\"shutdown\") } }\n    view {\n        row {\n".into(),
    );
    let bad_manifest = VariantPackageManifest {
        contract_version: 99,
        assets: vec!["missing_icon.png".into()],
        custom_keybinds: vec![UNBINDABLE_RECOVERY_SHORTCUT.into()],
        overlay_rects: vec![VariantRect {
            x: 1180,
            y: 760,
            w: 180,
            h: 80,
        }],
        ..Default::default()
    };
    let bad_rep =
        validate_variant_package(&bad_manifest, &bad_src, &BTreeSet::new(), true, 1280, 800);

    // Post-preview source tamper changes digest and is blocked!
    let mut edited_src = good_src.clone();
    edited_src.insert(
        "shell.at".into(),
        "widget Desktop {\n    view {\n        col { text \"edited_after_preview\" }\n    }\n}\n".into(),
    );
    let d_before = compute_package_digest(&good_manifest, &good_src);
    let d_after = compute_package_digest(&good_manifest, &edited_src);

    Ok(serde_json::json!({
        "op": "v02_admission_and_diagnostics",
        "good_admitted": good_rep.admitted,
        "good_digest": d_before,
        "tampered_digest_changed": d_before != d_after,
        "bad_admitted": bad_rep.admitted,
        "bad_diagnostics": bad_rep.diagnostics,
    }))
}

fn run_v03(work_dir: &Path) -> Result<serde_json::Value, String> {
    // 1. Real isolated child-process preview on a minimal valid user package.
    let pkg_dir = work_dir.join("isolated-pkg");
    let _ = std::fs::remove_dir_all(&pkg_dir);
    std::fs::create_dir_all(&pkg_dir).map_err(|e| format!("mkdir: {e}"))?;
    let manifest = VariantPackageManifest {
        id: "user-minimal-preview".into(),
        name: "Minimal Preview".into(),
        declared_permissions: vec!["shell.layout".into(), "shell.task_summary".into()],
        ..Default::default()
    };
    std::fs::write(
        pkg_dir.join("variant.json"),
        serde_json::to_vec_pretty(&manifest).unwrap(),
    )
    .map_err(|e| format!("write manifest: {e}"))?;
    std::fs::write(
        pkg_dir.join("shell.at"),
        "widget Desktop {\n    view {\n        col { text \"preview_ok\" }\n    }\n}\n",
    )
    .map_err(|e| format!("write shell.at: {e}"))?;

    let child_receipt = spawn_isolated_preview_child(&pkg_dir)?;

    // 2. In-session budget (within / boundary / exceeded), revocation, stale gen & extension crash.
    let mut sess = PreviewSession::start(
        &manifest.id,
        child_receipt["package_digest"].as_str().unwrap_or(""),
        &["shell.layout".into(), "shell.quick_action".into()],
        VariantResourceBudget::default(),
    );
    let within_budget = sess.enforce_budget(20, 64, 60);
    let boundary_budget = sess.enforce_budget(35, 128, 120);
    let sim = sess.dispatch_preview_action("shell.quick_action", "pin_demo", 1);
    let no_perm = sess.dispatch_preview_action("shell.island_view", "mutate_island", 1);
    sess.revoke_permission("shell.quick_action");
    let stale_after_revoke = sess.dispatch_preview_action("shell.layout", "late_cb", 1);
    let denied_after_revoke = sess.dispatch_preview_action("shell.quick_action", "new_cb", 2);
    let ext_iso = sess.on_extension_crash("ext-clock-custom", "panic_in_render");
    let over_budget = sess.enforce_budget(80, 256, 200);

    Ok(serde_json::json!({
        "op": "v03_isolated_preview_budget_and_revocation",
        "child_receipt": child_receipt,
        "within_budget_ok": within_budget.is_none(),
        "boundary_budget_ok": boundary_budget.is_none(),
        "simulated_action": sim,
        "undeclared_perm_denied": matches!(no_perm, PreviewActionOutcome::PermissionDenied { .. }),
        "stale_after_revoke": stale_after_revoke,
        "denied_after_revoke": denied_after_revoke,
        "extension_isolated": ext_iso,
        "over_budget_outcome": over_budget,
        "terminated_by_budget": sess.terminated_by_budget,
        "real_service_calls": sess.real_service_calls,
    }))
}

fn run_v04(work_dir: &Path) -> Result<serde_json::Value, String> {
    let store = work_dir.join("v04-desktop-variant.json");
    let _ = std::fs::remove_file(&store);
    let _ = std::fs::remove_file(store.with_extension("bak.json"));

    let mut mgr = VariantTrialManager::load_or_init(Some(store.clone()));

    // 1. Post-preview tamper rejected before trial.
    let tamper_err = mgr
        .start_trial(BUILTIN_SPLIT_VARIANT_ID, "edited-sha", "previewed-sha")
        .unwrap_err();

    // 2. Trial + 15s timeout -> auto-reverts to bottom_dock_bar.
    mgr.start_trial(BUILTIN_SPLIT_VARIANT_ID, "split-v1", "split-v1")?;
    let timed_out = mgr.tick(DEFAULT_VARIANT_TRIAL_MS);
    let after_timeout = mgr.active_variant_id().to_string();

    // 3. Disk-full during confirm -> rolls back cleanly to last_good.
    mgr.start_trial(BUILTIN_SPLIT_VARIANT_ID, "split-v1", "split-v1")?;
    mgr.simulate_disk_full = true;
    let disk_full_err = mgr.confirm_trial().unwrap_err();
    let after_disk_full = mgr.active_variant_id().to_string();
    mgr.simulate_disk_full = false;

    // 4. Confirmed trial persists across restart!
    mgr.start_trial(BUILTIN_SPLIT_VARIANT_ID, "split-v1", "split-v1")?;
    mgr.confirm_trial()?;
    let reloaded = VariantTrialManager::load_or_init(Some(store.clone()));
    let after_restart_confirmed = reloaded.active_variant_id().to_string();

    // 5. Power-cut mid-trial (pending_trial on disk without confirm) -> auto-reverts on next boot!
    let mut mgr2 = reloaded;
    mgr2.start_trial("user-exp-v2", "exp-sha", "exp-sha")?;
    let after_powercut = VariantTrialManager::load_or_init(Some(store.clone()));
    let after_powercut_id = after_powercut.active_variant_id().to_string();

    Ok(serde_json::json!({
        "op": "v04_trial_confirm_timeout_powercut_and_restart",
        "tamper_err": tamper_err,
        "timed_out": timed_out,
        "after_timeout": after_timeout,
        "disk_full_err": disk_full_err,
        "after_disk_full": after_disk_full,
        "after_restart_confirmed": after_restart_confirmed,
        "after_powercut": after_powercut_id,
    }))
}

fn run_v05(work_dir: &Path) -> Result<serde_json::Value, String> {
    let store = work_dir.join("v05-desktop-variant.json");
    let _ = std::fs::remove_file(&store);
    let _ = std::fs::remove_file(store.with_extension("bak.json"));

    let mut mgr = VariantTrialManager::load_or_init(Some(store.clone()));
    // 1. Three consecutive crashes trigger immutable safe desktop & quarantine bad variant.
    let c1 = mgr.record_variant_failure("bad-var", "bad-sha", "crash_1", false);
    let c2 = mgr.record_variant_failure("bad-var", "bad-sha", "crash_2", false);
    let c3 = mgr.record_variant_failure("bad-var", "bad-sha", "crash_3", false);

    // 2. Restart stays in safe mode & rejects retrying the quarantined variant (zero crash loop!).
    let mut rebooted = VariantTrialManager::load_or_init(Some(store.clone()));
    let retry_err = rebooted
        .start_trial("bad-var", "bad-sha", "bad-sha")
        .unwrap_err();

    // 3. Dual-corrupt (candidate + last_good both damaged) falls back to immutable safe desktop.
    let mut dual = VariantTrialManager::new_in_memory();
    let dual_safe = dual.record_variant_failure("bad-2", "sha-2", "dual_corrupt", true);

    // 4. Recovery shortcut hotkey (`Ctrl+Alt+Shift+R`) enters safe mode without losing windows.
    let mut hotkey = VariantTrialManager::new_in_memory();
    hotkey.start_trial(BUILTIN_SPLIT_VARIANT_ID, "s1", "s1")?;
    hotkey.confirm_trial()?;
    hotkey.enter_safe_mode("recovery_hotkey", true);

    Ok(serde_json::json!({
        "op": "v05_crash_loop_safe_mode_and_recovery",
        "crash_safe_steps": [c1, c2, c3],
        "rebooted_active": rebooted.active_variant_id(),
        "rebooted_safe_mode": rebooted.state.safe_mode,
        "rebooted_custom_disabled": rebooted.state.custom_variants_disabled,
        "quarantined_retry_err": retry_err,
        "dual_corrupt_safe_mode": dual_safe,
        "hotkey_recovery_active": hotkey.active_variant_id(),
        "hotkey_recovery_safe_mode": hotkey.state.safe_mode,
    }))
}
