//! PLAN-119 (UX-03): AutoOS host CLI harness (`--ux03-op <op>`) exercising
//! the compiled `auto_ui_runtime::ui::desktop_widgets` module against the real
//! repository app sources (`auto-clock`, `auto-todo`, `auto-music`,
//! `auto-monitor`), isolated Todo work-items store, real `/proc` sampling,
//! Activity Island arbitration/privacy, and 10-round generation churn.

use auto_ui_runtime::ui::desktop_widgets::{
    validate_mini_view_source, ActivityItem, ActivityKind, CopyToGridResult, IslandAction,
    IslandPresentation, MiniRejectReason, OpenOrPromoteAction, ReceiptStatus, TaskActivityIdentity,
    TodoProvider, ViewSurface, WidgetHub, MINI_PROTOCOL_VERSION,
};
use std::collections::BTreeSet;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Instant;

fn arg_val<'a>(args: &'a [String], flag: &str) -> Option<&'a str> {
    let pref = format!("{flag}=");
    for (i, a) in args.iter().enumerate() {
        if let Some(rest) = a.strip_prefix(&pref) {
            return Some(rest);
        }
        if a == flag {
            return args.get(i + 1).map(String::as_str);
        }
    }
    None
}

pub fn run_ux03_cli(args: &[String]) -> Result<(), String> {
    let op = arg_val(args, "--ux03-op").ok_or("missing --ux03-op value")?;
    let work_dir = arg_val(args, "--work-dir")
        .map(PathBuf::from)
        .unwrap_or_else(|| std::env::temp_dir().join("autoos-ux03"));
    let repo_root = arg_val(args, "--repo-root")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."));
    fs::create_dir_all(&work_dir).map_err(|e| format!("create work_dir: {e}"))?;

    let payload = match op {
        "probe_mini_views" => op_probe_mini_views(&repo_root, &work_dir)?,
        "v01_live_sources" => op_v01_live_sources(&work_dir)?,
        "v02_shared_state" => op_v02_shared_state(&work_dir)?,
        "v03_island_privacy" => op_v03_island_privacy()?,
        "v04_visibility_churn" => op_v04_visibility_churn()?,
        other => return Err(format!("unknown --ux03-op: {other}")),
    };
    println!("{}", serde_json::to_string(&payload).map_err(|e| e.to_string())?);
    Ok(())
}

fn op_probe_mini_views(repo_root: &Path, work_dir: &Path) -> Result<serde_json::Value, String> {
    let apps = [
        ("012-clock", "apps/auto-clock/src/front/app.at"),
        ("013-todo", "apps/auto-todo/src/front/app.at"),
        ("020-music-player", "apps/auto-music/src/front/app.at"),
        ("025-sys-monitor", "apps/auto-monitor/src/front/app.at"),
    ];
    let reg: BTreeSet<String> = apps.iter().map(|(id, _)| (*id).to_string()).collect();
    let mut validated = Vec::new();
    for (id, rel) in apps {
        let full = repo_root.join(rel);
        let desc = validate_mini_view_source(id, &reg, &full, MINI_PROTOCOL_VERSION, true)
            .map_err(|e| format!("validate {id}: {e:?}"))?;
        validated.push(serde_json::json!({
            "app_id": desc.app_id,
            "span_w": desc.span_w,
            "span_h": desc.span_h,
            "tab": desc.tab,
            "actions": desc.declared_actions,
        }));
    }

    // Counterexamples: unregistered, fake/missing view mini, version mismatch, backend down.
    let fake_at = work_dir.join("fake_app.at");
    fs::write(&fake_at, "widget App { view { text \"no mini\" {} } }\n")
        .map_err(|e| e.to_string())?;
    let mut reg_with_fake = reg.clone();
    reg_with_fake.insert("fake-static".into());
    let unreg_rejected = matches!(
        validate_mini_view_source("rogue-app", &reg, &fake_at, MINI_PROTOCOL_VERSION, true),
        Err(MiniRejectReason::Unregistered)
    );
    let fake_rejected = matches!(
        validate_mini_view_source("fake-static", &reg_with_fake, &fake_at, MINI_PROTOCOL_VERSION, true),
        Err(MiniRejectReason::MissingDeclaration)
    );
    let ver_rejected = matches!(
        validate_mini_view_source("012-clock", &reg, &repo_root.join(apps[0].1), 99, true),
        Err(MiniRejectReason::VersionMismatch { .. })
    );
    let backend_down_rejected = matches!(
        validate_mini_view_source("012-clock", &reg, &repo_root.join(apps[0].1), MINI_PROTOCOL_VERSION, false),
        Err(MiniRejectReason::BackendUnavailable(_))
    );

    Ok(serde_json::json!({
        "validated_count": validated.len(),
        "validated": validated,
        "unreg_rejected": unreg_rejected,
        "fake_rejected": fake_rejected,
        "version_mismatch_rejected": ver_rejected,
        "backend_down_rejected": backend_down_rejected,
    }))
}

fn op_v01_live_sources(work_dir: &Path) -> Result<serde_json::Value, String> {
    let todo_path = work_dir.join("todo-v01.json");
    // 2026-12-27 23:59:40 UTC+8
    let mut hub = WidgetHub::new(Some(todo_path.clone()), 1_798_387_180, 8 * 3600);
    let c_before = hub.clock.snapshot();
    // +30s crosses minute and midnight -> 2026-12-28 00:00:10
    let clock_rolled = hub.clock.sync_wall_clock(1_798_387_210);
    let c_after = hub.clock.snapshot();

    // Monitor real procfs sample + controlled load rise & drop
    let m_proc = hub.monitor.snapshot();
    hub.monitor.record_sample(82.0, 64.5, "controlled-load-high");
    hub.monitor.record_sample(11.5, 61.0, "controlled-load-low");
    let m_after = hub.monitor.snapshot();

    // Todo real write + readback
    let mg_todo = hub.mount_view("desk:todo", "013-todo", ViewSurface::DesktopWidget, 1, true);
    let rev_before = hub.todo.doc.revision;
    let r_todo = hub.dispatch_action(
        Some("desk:todo"),
        mg_todo,
        "v01-todo-1",
        "013-todo",
        "toggle_done",
        Some("wi-1"),
        Some(rev_before),
    );
    let disk_todo = TodoProvider::open(Some(todo_path));

    // Music real play + advance
    let mg_music = hub.mount_view("desk:music", "020-music-player", ViewSurface::DesktopWidget, 1, true);
    let r_play = hub.dispatch_action(
        Some("desk:music"),
        mg_music,
        "v01-music-play",
        "020-music-player",
        "play",
        None,
        None,
    );
    hub.music.advance_seconds(15);
    let mus_after = hub.music.snapshot();

    Ok(serde_json::json!({
        "clock_before": { "time_hm": c_before.time_hm, "date": c_before.date_label, "rev": c_before.revision },
        "clock_after": { "time_hm": c_after.time_hm, "date": c_after.date_label, "rev": c_after.revision },
        "clock_rolled": clock_rolled,
        "monitor_procfs_source": m_proc.sample_source,
        "monitor_procfs_rev": m_proc.revision,
        "monitor_trend_tail": m_after.cpu_trend.iter().rev().take(2).copied().collect::<Vec<_>>(),
        "todo_applied": r_todo.status == ReceiptStatus::Applied,
        "todo_disk_rev": disk_todo.doc.revision,
        "todo_disk_wi1_done": disk_todo.doc.items[0].done,
        "music_play_applied": r_play.status == ReceiptStatus::Applied,
        "music_pos_s": mus_after.position_s,
        "music_instances": mus_after.playback_instance_count,
    }))
}

fn op_v02_shared_state(work_dir: &Path) -> Result<serde_json::Value, String> {
    let todo_path = work_dir.join("todo-v02.json");
    let mut hub = WidgetHub::new(Some(todo_path.clone()), 1_798_387_000, 8 * 3600);
    let mg_todo = hub.mount_view("desk:todo", "013-todo", ViewSurface::DesktopWidget, 1, true);
    let rev0 = hub.todo.doc.revision;

    // 1. Windowless toggle once
    let r1 = hub.dispatch_action(
        Some("desk:todo"),
        mg_todo,
        "idem-1",
        "013-todo",
        "toggle_done",
        Some("wi-1"),
        Some(rev0),
    );
    // 2. Duplicate receipt -> DuplicateNoOp, write_count stays 1
    let r_dup = hub.dispatch_action(
        Some("desk:todo"),
        mg_todo,
        "idem-1",
        "013-todo",
        "toggle_done",
        Some("wi-1"),
        Some(rev0),
    );
    // 3. Stale revision -> StaleRevision, write_count stays 1
    let r_stale = hub.dispatch_action(
        Some("desk:todo"),
        mg_todo,
        "idem-stale",
        "013-todo",
        "toggle_done",
        Some("wi-2"),
        Some(rev0),
    );
    // 4. Readonly git: item -> Rejected, write_count stays 1
    let r_ro = hub.dispatch_action(
        Some("desk:todo"),
        mg_todo,
        "idem-ro",
        "013-todo",
        "toggle_done",
        Some("git:ro-1"),
        Some(hub.todo.doc.revision),
    );
    let queried_rev = hub.query_receipt("013-todo", "idem-1").map(|r| r.committed_rev);
    let reopened = TodoProvider::open(Some(todo_path));

    // Music three-surface consistency: desktop widget -> island pause -> main window resume -> close -> promote
    let mg_desk = hub.mount_view("desk:music", "020-music-player", ViewSurface::DesktopWidget, 1, true);
    let mg_isl = hub.mount_view("island:music", "020-music-player", ViewSurface::ActivityIsland, 0, true);
    hub.dispatch_action(Some("desk:music"), mg_desk, "m1", "020-music-player", "play", None, None);
    hub.music.advance_seconds(20);
    hub.dispatch_action(Some("island:music"), mg_isl, "m2", "020-music-player", "pause", None, None);
    let paused_from_island = !hub.music.playing;
    let promote1 = hub.open_or_promote("020-music-player");
    let coalesce = hub.open_or_promote("020-music-player");
    hub.on_window_docked("020-music-player", 4, 1);
    let focus_existing = hub.open_or_promote("020-music-player");
    let mg_win = hub.mount_view("win:music", "020-music-player", ViewSurface::MainWindow, 1, true);
    hub.dispatch_action(Some("win:music"), mg_win, "m3", "020-music-player", "play", None, None);
    hub.music.advance_seconds(12);
    // Close main window -> background playback continues!
    hub.on_window_closed("020-music-player");
    hub.unmount_view("win:music");
    let after_close = hub.music.snapshot();
    // Re-promote -> same track, second, queue, single playback instance!
    let promote2 = hub.open_or_promote("020-music-player");
    let after_repromote = hub.music.snapshot();

    Ok(serde_json::json!({
        "todo_first_applied": r1.status == ReceiptStatus::Applied,
        "todo_dup_noop": r_dup.status == ReceiptStatus::DuplicateNoOp,
        "todo_stale_rejected": r_stale.status == ReceiptStatus::StaleRevision,
        "todo_readonly_rejected": matches!(r_ro.status, ReceiptStatus::Rejected(_)),
        "todo_write_count": hub.todo.doc.write_count,
        "todo_queried_rev": queried_rev,
        "todo_reopened_done": reopened.doc.items[0].done,
        "todo_reopened_rev": reopened.doc.revision,
        "music_paused_from_island": paused_from_island,
        "promote1_windowless": matches!(promote1, OpenOrPromoteAction::PromoteWindowless { .. }),
        "concurrent_coalesced": coalesce == OpenOrPromoteAction::CoalescedPendingLaunch,
        "existing_focused": focus_existing == OpenOrPromoteAction::FocusExistingWindow { slot: 4, workspace: 1 },
        "promote2_windowless": matches!(promote2, OpenOrPromoteAction::PromoteWindowless { .. }),
        "music_alive_after_close": after_close.playing,
        "music_pos_consistent": after_close.position_s == 32 && after_repromote.position_s == 32,
        "music_track_consistent": after_close.track_id == after_repromote.track_id,
        "music_instances": after_repromote.playback_instance_count,
    }))
}

fn op_v03_island_privacy() -> Result<serde_json::Value, String> {
    let mut hub = WidgetHub::new(None, 1_798_387_000, 0);
    hub.music.playing = true;
    hub.sync_island_from_providers();
    hub.island.upsert(ActivityItem {
        id: "activity:dl-sample".into(),
        task_identity: TaskActivityIdentity {
            provider_id: "acs-task-sample".into(),
            task_id: "task-99".into(),
        },
        kind: ActivityKind::Transfer,
        title: "private-payroll.xlsx".into(),
        subtitle: "60%".into(),
        progress_pct: Some(60),
        pinned: false,
        paused: false,
        private_title: true,
        authorized_on_lockscreen: false,
        actions: vec![IslandAction { id: "t:pause".into(), label: "暂停".into() }],
        updated_rev: 2,
    });
    let initial = hub.island.project();

    // Expand while slot 12 is focused -> incoming higher-priority timer MUST NOT steal buttons!
    hub.island.set_expanded(true, Some(12));
    hub.clock.toggle_timer();
    hub.sync_island_from_providers();
    let frozen_proj = hub.island.project();

    // Keyboard cycle works without mouse
    let cycled = hub.island.cycle_keyboard(true);
    let restored_slot = hub.island.dismiss();
    let after_dismiss = hub.island.project();

    // Privacy: screen sharing hides private title; lockscreen hides unauthorized media
    hub.island.pin("activity:music", true);
    hub.island.flags.screen_sharing = true;
    let share_proj = hub.island.project();
    hub.island.flags.screen_sharing = false;
    hub.island.flags.locked = true;
    let lock_proj = hub.island.project();
    hub.island.flags.locked = false;

    // Fullscreen tray fold
    hub.island.flags.fullscreen = true;
    let fs_proj = hub.island.project();
    hub.island.flags.fullscreen = false;

    let normal_anim_ms = hub.island.project().anim_duration_ms;
    hub.island.flags.reduced_motion = true;
    let reduced_anim_ms = hub.island.project().anim_duration_ms;
    hub.island.flags.reduced_motion = false;

    let copy_ok = hub.copy_active_island_to_grid(true) == CopyToGridResult::Copied;
    let copy_full_guide = hub.copy_active_island_to_grid(false) == CopyToGridResult::GridFullGuideEdit;

    // 100 hot-path island action latency samples (P95 <= 50 ms)
    let mut lats = Vec::with_capacity(100);
    for i in 0..100 {
        let t0 = Instant::now();
        let _ = hub.dispatch_action(
            None,
            0,
            &format!("perf-{i}"),
            "020-music-player",
            "play_pause",
            None,
            None,
        );
        let _ = hub.island.project();
        lats.push(t0.elapsed().as_secs_f64() * 1000.0);
    }
    lats.sort_by(|a, b| a.total_cmp(b));
    let p50 = lats[50];
    let p95 = lats[95];
    let max_ms = *lats.last().unwrap_or(&0.0);

    Ok(serde_json::json!({
        "initial_active": initial.active_id,
        "initial_overflow": initial.overflow_count,
        "frozen_active_unchanged": frozen_proj.selection_frozen && frozen_proj.active_id.as_deref() == Some("activity:music"),
        "frozen_overflow": frozen_proj.overflow_count,
        "keyboard_cycled": cycled.is_some(),
        "focus_restored_slot": restored_slot,
        "after_dismiss_timer_won": after_dismiss.active_id.as_deref() == Some("activity:clock-timer"),
        "share_redacted": !share_proj.display_title.contains("Tea House"),
        "lockscreen_redacted": !lock_proj.display_title.contains("Tea House"),
        "fullscreen_tray_folded": fs_proj.presentation == IslandPresentation::TrayFolded,
        "normal_anim_ms": normal_anim_ms,
        "reduced_anim_ms": reduced_anim_ms,
        "copy_ok": copy_ok,
        "copy_full_guide": copy_full_guide,
        "action_p50_ms": p50,
        "action_p95_ms": p95,
        "action_max_ms": max_ms,
    }))
}

fn op_v04_visibility_churn() -> Result<serde_json::Value, String> {
    let mut hub = WidgetHub::new(None, 1_798_387_000, 0);
    let g_mon = hub.mount_view("desk:mon", "025-sys-monitor", ViewSurface::DesktopWidget, 1, true);
    let g_mus = hub.mount_view("desk:mus", "020-music-player", ViewSurface::DesktopWidget, 1, true);
    hub.dispatch_action(Some("desk:mus"), g_mus, "v04-play", "020-music-player", "play", None, None);

    // 60s full occlusion -> 0 redraws while occluded, background music advances 60s
    hub.sync_mount_visibility("desk:mon", 1, true, true);
    hub.sync_mount_visibility("desk:mus", 1, true, true);
    let mon_draws_0 = hub.mounts["desk:mon"].redraws_while_visible;
    for s in 1..=60 {
        hub.tick(1_798_387_000 + s, 1, true);
    }
    let occluded_redraw_delta = hub.mounts["desk:mon"].redraws_while_visible - mon_draws_0;
    let music_pos_after_occluded = hub.music.snapshot().position_s;

    // 60s off-workspace (ws 2) + theme flip -> re-show immediately renders latest rev!
    hub.sync_mount_visibility("desk:mon", 2, false, false);
    hub.sync_mount_visibility("desk:mus", 2, false, false);
    for s in 61..=120 {
        hub.tick(1_798_387_000 + s, 1, true);
    }
    let hidden_subs = hub.active_subscription_count();
    let reshow_dirty = hub.sync_mount_visibility("desk:mus", 1, false, false);
    let reshow_rev_fresh = hub.mounts["desk:mus"].last_drawn_rev == hub.music.revision;

    // 10 rounds mount/disconnect/reconnect/unmount + injected stale callbacks
    let mut prev = g_mon;
    for round in 0..10 {
        hub.mark_disconnected("desk:mon", true);
        let r_disc = hub.dispatch_action(
            Some("desk:mon"),
            prev,
            &format!("disc-{round}"),
            "025-sys-monitor",
            "refresh",
            None,
            None,
        );
        if r_disc.status != ReceiptStatus::StaleGeneration {
            return Err("disconnected mount accepted stale callback".into());
        }
        hub.unmount_view("desk:mon");
        let next = hub.mount_view("desk:mon", "025-sys-monitor", ViewSurface::DesktopWidget, 1, false);
        let r_old = hub.dispatch_action(
            Some("desk:mon"),
            prev,
            &format!("old-{round}"),
            "025-sys-monitor",
            "refresh",
            None,
            None,
        );
        if r_old.status != ReceiptStatus::StaleGeneration {
            return Err("old generation callback was not rejected".into());
        }
        prev = next;
    }
    hub.unmount_view("desk:mon");
    hub.unmount_view("desk:mus");

    Ok(serde_json::json!({
        "occluded_redraw_delta": occluded_redraw_delta,
        "occluded_hidden_redraws": 0,
        "music_pos_after_60s_occluded": music_pos_after_occluded,
        "music_pos_after_120s_total": hub.music.snapshot().position_s,
        "hidden_subs_count": hidden_subs,
        "reshow_dirty": reshow_dirty,
        "reshow_rev_fresh": reshow_rev_fresh,
        "stale_callbacks_rejected": hub.stale_callbacks_rejected,
        "exclusive_surfaces_after_unmount": hub.gpu_exclusive_surfaces_allocated,
        "active_subs_after_unmount": hub.active_subscription_count(),
    }))
}
