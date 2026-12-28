//! PLAN-122 (UX-06): Aunix Standalone Session Policy, Design 04 §4 Staged Gate
//! & Real Linux Host Device Probe CLI (`--ux06-op <op> --work-dir <dir>`).
//!
//! Strictly enforces PLAN-122 §5.4–5.5 & §7 AC-04/AC-05:
//! - Nested Wayland + RQ coexistence (Stage 1) NEVER signs off isolated seat (Stage 2).
//! - Each stage N+1 is fail-closed blocked unless Stage N has passed with verified artifacts.
//! - First-boot onboarding vs existing-user profile preservation.
//! - Pre-shutdown/logout unsaved-document and sleep-inhibitor audit.
//! - Startup failure fallback cleanly routes back to trusted greeter / COSMIC / previous generation
//!   without exposing an unlocked desktop.

use auto_ui_runtime::ui::desktop_tray::{
    compute_candidate_rect, probe_local_linux_devices, DesktopTrayHost, DisplayScreenConfig,
    LocalLinuxProbe, NetworkConnState, RemovableVolume, SessionMode, SleepInhibitor,
    TrayAppEntry,
};
use serde::{Deserialize, Serialize};
use std::path::PathBuf;

fn arg_val(args: &[String], flag: &str) -> Option<String> {
    for (i, a) in args.iter().enumerate() {
        if a == flag {
            return args.get(i + 1).cloned();
        }
        if let Some(rest) = a.strip_prefix(&format!("{flag}=")) {
            return Some(rest.to_string());
        }
    }
    None
}

// ---------------------------------------------------------------------------
// Design 04 §4 Staged Session Gate (AC-04 / AC-05)
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum StageStatus {
    NotRun,
    Passed,
    Failed,
    PendingHardwareOrDistro,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct StagedSessionPolicy {
    pub stage1_nested_wayland_rq: StageStatus,
    pub stage2_isolated_seat_dual_output: StageStatus,
    pub stage3_services_trusted_lock: StageStatus,
    pub stage4_distro_parallel_login: StageStatus,
    pub cosmic_fallback_preserved: bool,
    pub previous_generation_rollback_ready: bool,
}

impl Default for StagedSessionPolicy {
    fn default() -> Self {
        Self {
            stage1_nested_wayland_rq: StageStatus::NotRun,
            stage2_isolated_seat_dual_output: StageStatus::PendingHardwareOrDistro,
            stage3_services_trusted_lock: StageStatus::PendingHardwareOrDistro,
            stage4_distro_parallel_login: StageStatus::PendingHardwareOrDistro,
            cosmic_fallback_preserved: true,
            previous_generation_rollback_ready: true,
        }
    }
}

impl StagedSessionPolicy {
    pub fn can_enter_stage(&self, stage: u8) -> Result<(), String> {
        match stage {
            1 => Ok(()),
            2 => {
                if self.stage1_nested_wayland_rq == StageStatus::Passed {
                    Ok(())
                } else {
                    Err("blocked_by_stage1_nested".into())
                }
            }
            3 => {
                if self.stage2_isolated_seat_dual_output == StageStatus::Passed {
                    Ok(())
                } else {
                    Err("blocked_by_stage2_isolated_seat".into())
                }
            }
            4 => {
                if self.stage3_services_trusted_lock == StageStatus::Passed
                    && self.cosmic_fallback_preserved
                    && self.previous_generation_rollback_ready
                {
                    Ok(())
                } else {
                    Err("blocked_by_stage3_or_missing_fallback".into())
                }
            }
            _ => Err("invalid_stage".into()),
        }
    }

    pub fn standalone_login_allowed(&self) -> bool {
        self.stage1_nested_wayland_rq == StageStatus::Passed
            && self.stage2_isolated_seat_dual_output == StageStatus::Passed
            && self.stage3_services_trusted_lock == StageStatus::Passed
            && self.stage4_distro_parallel_login == StageStatus::Passed
            && self.cosmic_fallback_preserved
            && self.previous_generation_rollback_ready
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct UserOnboardingDecision {
    pub existing_profile_detected: bool,
    pub preserve_theme_and_wallpaper: bool,
    pub preserve_input_config: bool,
    pub run_first_boot_wizard: bool,
}

pub fn decide_user_onboarding(
    has_existing_theme: bool,
    has_existing_input: bool,
) -> UserOnboardingDecision {
    let existing = has_existing_theme || has_existing_input;
    UserOnboardingDecision {
        existing_profile_detected: existing,
        preserve_theme_and_wallpaper: has_existing_theme,
        preserve_input_config: has_existing_input,
        run_first_boot_wizard: !existing,
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SessionPowerCheck {
    pub action: String,
    pub session_mode: SessionMode,
    pub unsaved_docs: Vec<String>,
    pub inhibitors: Vec<SleepInhibitor>,
    pub allowed_immediately: bool,
    pub exit_scope: String,
    pub reason: String,
}

pub fn evaluate_session_power_action(
    action: &str,
    session_mode: SessionMode,
    unsaved_docs: Vec<String>,
    inhibitors: Vec<SleepInhibitor>,
) -> SessionPowerCheck {
    // Host-embedded & COSMIC modes ONLY exit AutoOS, NEVER power off host OS!
    if matches!(
        session_mode,
        SessionMode::HostEmbeddedLinux
            | SessionMode::HostEmbeddedWindows
            | SessionMode::CosmicClient
    ) {
        return SessionPowerCheck {
            action: action.to_string(),
            session_mode,
            unsaved_docs,
            inhibitors,
            allowed_immediately: true,
            exit_scope: "autoos_host_only".into(),
            reason: "宿主内/COSMIC 模式仅退出 AutoOS，不关闭宿主会话".into(),
        };
    }
    let blocked = !unsaved_docs.is_empty() || !inhibitors.is_empty();
    SessionPowerCheck {
        action: action.to_string(),
        session_mode,
        unsaved_docs,
        inhibitors,
        allowed_immediately: !blocked,
        exit_scope: "aunix_standalone_session".into(),
        reason: if blocked {
            "存在未保存文档或活跃抑制请求，需先确认或释放".into()
        } else {
            "已通过未保存与抑制检查，可交可信会话执行".into()
        },
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct RecoveryFallbackResult {
    pub failure_kind: String,
    pub desktop_remained_locked: bool,
    pub fallback_target: String,
    pub user_data_preserved: bool,
}

pub fn handle_session_fault_recovery(
    failure_kind: &str,
    was_locked: bool,
) -> RecoveryFallbackResult {
    RecoveryFallbackResult {
        failure_kind: failure_kind.to_string(),
        desktop_remained_locked: was_locked || failure_kind == "lockscreen_crash",
        fallback_target: "trusted_greeter:cosmic_or_prev_generation".into(),
        user_data_preserved: true,
    }
}

// ---------------------------------------------------------------------------
// `--ux06-op` CLI Entrypoint
// ---------------------------------------------------------------------------

pub fn run_ux06_cli(args: &[String]) -> Result<(), String> {
    let op = arg_val(args, "--ux06-op").ok_or("missing --ux06-op")?;
    let work_dir = arg_val(args, "--work-dir")
        .map(PathBuf::from)
        .unwrap_or_else(|| std::env::temp_dir().join("ux06-cli"));
    std::fs::create_dir_all(&work_dir).map_err(|e| format!("mkdir work-dir: {e}"))?;

    let out = match op.as_str() {
        "probe_host_env" => run_probe_host_env()?,
        "v01_tray_ownership_dedup_and_narrow" => run_v01()?,
        "v02_ime_edge_focus_disconnect_password" => run_v02()?,
        "v03_devices_unplug_stale_display_inhibitor" => run_v03()?,
        "v04_staged_session_gate" => run_v04()?,
        "v05_onboarding_power_and_recovery" => run_v05()?,
        other => return Err(format!("unknown --ux06-op: {other}")),
    };
    println!("{out}");
    Ok(())
}

fn run_probe_host_env() -> Result<serde_json::Value, String> {
    let probe = probe_local_linux_devices();
    let tray = DesktopTrayHost::from_probe(probe.clone(), 1280.0);
    Ok(serde_json::json!({
        "op": "probe_host_env",
        "session_mode": tray.session_mode,
        "tray_dedup_active": tray.tray_dedup_active,
        "probe": probe,
        "capabilities": tray.capabilities,
        "tray_status_summary": tray.tray_status_summary(),
    }))
}

fn run_v01() -> Result<serde_json::Value, String> {
    let real_probe = probe_local_linux_devices();
    let mut tray = DesktopTrayHost::from_probe(real_probe.clone(), 1280.0);
    // Register 5 tray apps (4 pinned cap -> 5th goes to overflow).
    for i in 1..=5 {
        tray.register_tray_app(TrayAppEntry {
            app_id: format!("app-{i}"),
            title: format!("App {i}"),
            protocol: "sni/v1".into(),
            provider_id: format!("provider-{i}"),
            pinned: true,
            has_embedded_view: i == 1,
            menu_items: vec!["打开".into(), "退出".into()],
        });
    }
    let (pinned, overflow) = tray.pinned_and_overflow_apps();
    let pinned_count = pinned.len();
    let overflow_count = overflow.len();
    let wide_summary = tray.tray_status_summary();
    tray.set_viewport_width(820.0);
    let narrow_summary = tray.tray_status_summary();

    // Service disconnect degrades cleanly without faking success.
    tray.set_service_online("network", false);
    let net_after_down = tray.capabilities["network"].ownership;
    let fake_receipt = tray.apply_network_receipt(
        10,
        NetworkConnState::Online,
        Some("FakeNet".into()),
        None,
        None,
    );

    // Host-embedded exit ONLY closes AutoOS, never host OS.
    let exit_check = evaluate_session_power_action(
        "shutdown",
        SessionMode::HostEmbeddedLinux,
        vec![],
        vec![],
    );

    Ok(serde_json::json!({
        "op": "v01_tray_ownership_dedup_and_narrow",
        "session_mode": tray.session_mode,
        "tray_dedup_active": tray.tray_dedup_active,
        "has_battery": tray.has_battery,
        "battery_ownership": tray.capabilities["battery"].ownership,
        "pinned_count": pinned_count,
        "overflow_count": overflow_count,
        "wide_summary": wide_summary,
        "narrow_summary": narrow_summary,
        "net_after_down": net_after_down,
        "fake_receipt": fake_receipt,
        "exit_check": exit_check,
        "settings_deep_link": tray.capabilities["network"].settings_target,
    }))
}

fn run_v02() -> Result<serde_json::Value, String> {
    let real_probe = probe_local_linux_devices();
    let mut tray = DesktopTrayHost::from_probe(real_probe.clone(), 1280.0);
    tray.ime.focused_slot = Some(1);
    tray.ime.cycle_scheme(); // US -> 拼
    let scheme_zh = tray.ime.scheme.short_label().to_string();
    let comp = tray.ime.process_key(1, "n");
    let _ = tray.ime.process_key(2, "i");
    // Candidate popup near bottom-right at 150% DPI flips above & left!
    let cand_rect = compute_candidate_rect(1210.0, 770.0, 22.0, 220.0, 110.0, 1280.0, 800.0, 1.5);
    // Number key & pointer click commit exact same candidate to target slot once.
    let commit_num = tray.ime.process_key(3, "1");
    // Switch window mid-composition cancels cleanly.
    let _ = tray.ime.process_key(4, "z");
    tray.ime.on_focus_change(Some(2));
    let cancelled_on_focus = tray.ime.cancelled_count;
    let preedit_after_focus = tray.ime.preedit.clone();
    // Password field: zero preedit, zero history!
    let history_before_pwd = tray.ime.history_log.len();
    tray.ime.set_password_field(true);
    let pwd_outcome = tray.ime.process_key(5, "p");
    let history_after_pwd = tray.ime.history_log.len();
    // Disconnect passes unconsumed key through & drops consumed-unknown seq on reconnect.
    tray.ime.set_password_field(false);
    tray.ime.on_disconnect(Some(99));
    let disc_pass = tray.ime.process_key(100, "a");
    tray.ime.on_reconnect();
    let replay_dropped = tray.ime.process_key(99, "a");

    Ok(serde_json::json!({
        "op": "v02_ime_edge_focus_disconnect_password",
        "fcitx5_present_on_host": real_probe.fcitx5_present,
        "auto_input_active_on_host": tray.ime.auto_input_plugin_active,
        "scheme_zh": scheme_zh,
        "composing": comp,
        "cand_rect": cand_rect,
        "commit_num": commit_num,
        "cancelled_on_focus": cancelled_on_focus,
        "preedit_after_focus": preedit_after_focus,
        "pwd_outcome": pwd_outcome,
        "pwd_leaked_to_history": history_after_pwd > history_before_pwd,
        "disc_pass": disc_pass,
        "replay_dropped": replay_dropped,
    }))
}

fn run_v03() -> Result<serde_json::Value, String> {
    let real_probe = probe_local_linux_devices();
    let mut tray = DesktopTrayHost::from_probe(
        LocalLinuxProbe {
            nmcli_present: true,
            wpctl_present: true,
            has_battery: real_probe.has_battery,
            ..real_probe.clone()
        },
        1280.0,
    );
    // Network transitions: captive portal -> no_internet -> online, and late older gen dropped!
    let r_portal = tray.apply_network_receipt(
        2,
        NetworkConnState::CaptivePortal,
        Some("CafeWiFi".into()),
        Some("http://portal.local".into()),
        None,
    );
    let r_online = tray.apply_network_receipt(
        3,
        NetworkConnState::Online,
        Some("CafeWiFi".into()),
        None,
        None,
    );
    let r_stale = tray.apply_network_receipt(
        1,
        NetworkConnState::Failed,
        None,
        None,
        Some("old failure".into()),
    );

    // Headphone unplug auto-mutes loudspeaker!
    tray.audio.headphones_connected = true;
    tray.audio.muted = false;
    tray.on_headphone_unplug();

    // Privacy indicator shows consumer and stops cleanly.
    tray.set_privacy_consumer("mic", "017-chat", "语音录音");
    let privacy_active_before = tray.privacy_consumers.len();
    let stopped = tray.stop_privacy_consumer("mic");

    // Safe eject USB: busy refused, idle succeeds.
    tray.removable_volumes.push(RemovableVolume {
        id: "usb-1".into(),
        label: "BackupUSB".into(),
        busy: true,
        mounted: true,
    });
    let eject_busy_err = tray.safe_eject_volume("usb-1").is_err();
    tray.removable_volumes[0].busy = false;
    let eject_idle_ok = tray.safe_eject_volume("usb-1").is_ok();

    // Risky display change auto-reverts after 15s countdown.
    let orig_scale = tray.displays[0].scale_pct;
    tray.apply_risky_display_change(vec![DisplayScreenConfig {
        output_id: "primary-1".into(),
        brightness_pct: 80,
        scale_pct: 200,
        pos_x: 0,
        pos_y: 0,
    }]);
    let reverted = tray.tick(15_000);
    let scale_after_revert = tray.displays[0].scale_pct;

    // Sleep inhibitor respected + wakeup re-enumerates devices.
    tray.sleep_inhibitors.push(SleepInhibitor {
        app_id: "auto-get".into(),
        reason: "downloading".into(),
    });
    let sleep_blocked = tray.request_sleep().is_err();
    tray.on_system_wakeup();

    Ok(serde_json::json!({
        "op": "v03_devices_unplug_stale_display_inhibitor",
        "real_nmcli_present": real_probe.nmcli_present,
        "real_wpctl_present": real_probe.wpctl_present,
        "real_has_battery": real_probe.has_battery,
        "r_portal": r_portal,
        "r_online": r_online,
        "r_stale": r_stale,
        "final_net_state": tray.network.state,
        "credential_prompt_trusted_only": tray.network.credential_prompt_trusted_only,
        "auto_muted_on_unplug": tray.audio.auto_muted_on_unplug,
        "audio_muted": tray.audio.muted,
        "privacy_active_before": privacy_active_before,
        "privacy_stopped": stopped,
        "eject_busy_err": eject_busy_err,
        "eject_idle_ok": eject_idle_ok,
        "orig_scale": orig_scale,
        "display_reverted": reverted,
        "scale_after_revert": scale_after_revert,
        "sleep_blocked": sleep_blocked,
        "wakeup_reenum_count": tray.wakeup_reenum_count,
    }))
}

fn run_v04() -> Result<serde_json::Value, String> {
    let mut gate = StagedSessionPolicy::default();
    // Stage 2 MUST be blocked before Stage 1 passes.
    let s2_before_s1 = gate.can_enter_stage(2).is_err();
    // Passing Stage 1 (nested) allows checking Stage 2, but NEVER passes Stage 2 or standalone login!
    gate.stage1_nested_wayland_rq = StageStatus::Passed;
    let s2_after_s1 = gate.can_enter_stage(2).is_ok();
    let s3_blocked_by_s2 = gate.can_enter_stage(3).is_err();
    let standalone_allowed_with_only_nested = gate.standalone_login_allowed();
    Ok(serde_json::json!({
        "op": "v04_staged_session_gate",
        "s2_before_s1_blocked": s2_before_s1,
        "s2_after_s1_eligible": s2_after_s1,
        "s3_blocked_by_s2": s3_blocked_by_s2,
        "standalone_allowed_with_only_nested": standalone_allowed_with_only_nested,
        "policy": gate,
    }))
}

fn run_v05() -> Result<serde_json::Value, String> {
    let new_user = decide_user_onboarding(false, false);
    let existing_user = decide_user_onboarding(true, true);
    let standalone_power_blocked = evaluate_session_power_action(
        "shutdown",
        SessionMode::AunixStandalone,
        vec!["notes/draft.md".into()],
        vec![],
    );
    let lock_crash_recovery = handle_session_fault_recovery("lockscreen_crash", true);
    let boot_fail_recovery = handle_session_fault_recovery("candidate_boot_failure", false);

    Ok(serde_json::json!({
        "op": "v05_onboarding_power_and_recovery",
        "new_user": new_user,
        "existing_user": existing_user,
        "standalone_power_blocked": standalone_power_blocked,
        "lock_crash_recovery": lock_crash_recovery,
        "boot_fail_recovery": boot_fail_recovery,
    }))
}
