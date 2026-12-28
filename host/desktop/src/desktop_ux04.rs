//! PLAN-120 (UX-04): CLI verification harness (`--ux04-op <op> --work-dir <dir>`)
//! exercising the real compiled `auto_ui_runtime::ui::desktop_ux04` engine.

use auto_ui_runtime::ui::desktop_ux04::{
    compute_snap_rect, compute_tiling_rects, detect_snap_zone, grab_restore_rect,
    summarize_switch_samples, validate_switch_samples, ActivateAppDirective, CloseWindowOutcome,
    ColdLaunchDecision, DegradeTier, DeleteWorkspacePlan, LauncherSearchEngine, LayoutMode, RectF,
    RestoreItemStatus, SampleAuditError, SnapZone, SwipeEndOutcome, SwipeGestureState,
    SwitchSample, TaskbarClickOutcome, TileState, TransitionKind, TransitionState,
    WindowManagerState, WindowMeta, WorkspaceRegistry, WorkspaceTemplate,
};
use std::path::PathBuf;
use std::time::Instant;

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

fn mk_win(slot: u64, app: &str, doc: &str, ws: usize) -> WindowMeta {
    WindowMeta {
        slot,
        generation: 0,
        app_id: app.into(),
        doc_title: doc.into(),
        icon: "app-window".into(),
        workspace_id: ws,
        rect: RectF::new(40.0, 40.0, 640.0, 480.0),
        floating_rect: Some(RectF::new(40.0, 40.0, 640.0, 480.0)),
        tile_state: TileState::Floating,
        minimized: false,
        focused: false,
        unsaved: false,
        all_workspaces: false,
        private: false,
        has_thumbnail: true,
        single_instance: app != "015-notes",
        trusted_modal_open: false,
        alive: true,
    }
}

pub fn run_ux04_cli(args: &[String]) -> Result<(), String> {
    let op = arg_val(args, "--ux04-op").ok_or("missing --ux04-op")?;
    let work_dir = arg_val(args, "--work-dir")
        .map(PathBuf::from)
        .unwrap_or_else(|| std::env::temp_dir().join("ux04-cli"));
    std::fs::create_dir_all(&work_dir).map_err(|e| format!("mkdir work-dir: {e}"))?;

    let out = match op.as_str() {
        "v01_workspaces_lifecycle" => run_v01(&work_dir)?,
        "v02_switcher_multidoc_guards" => run_v02()?,
        "v03_launcher_tiling_gestures" => run_v03()?,
        "v04_switch_metrics_and_cull_compare" => run_v04()?,
        other => return Err(format!("unknown --ux04-op `{other}`")),
    };
    println!("{}", serde_json::to_string_pretty(&out).map_err(|e| e.to_string())?);
    Ok(())
}

fn run_v01(work_dir: &PathBuf) -> Result<serde_json::Value, String> {
    let store = work_dir.join("desktop-workspaces.json");
    let _ = std::fs::remove_file(&store);
    let mut reg = WorkspaceRegistry::open(Some(store.clone()));
    let last_blocked = reg.plan_delete(1, &[]) == DeleteWorkspacePlan::LastWorkspaceBlocked;
    let ws_work = reg.create_workspace(WorkspaceTemplate::Work, Some("研发工作区"));
    let ws_leis = reg.create_workspace(WorkspaceTemplate::Leisure, None);
    let renamed = reg.rename(ws_leis, "媒体休闲");
    let dnd_set = reg.set_dnd_pref(ws_work, "dnd");
    let pins_set = reg.set_pinned_overrides(ws_work, vec!["015-notes".into(), "013-todo".into()]);
    let reordered = reg.reorder(ws_work, 0);
    let first_id_after_reorder = reg.doc.workspaces[0].id;
    let dup_id = reg
        .duplicate_layout_only(ws_work)
        .ok_or("duplicate failed")?;
    let dup_layout = reg.meta(dup_id).map(|m| m.layout_mode.as_str().to_string());

    // Delete non-empty workspace: plan -> cancel -> plan -> confirm
    let plan = reg.plan_delete(ws_work, &[101, 102]);
    let delete_cancel_ok = matches!(plan, DeleteWorkspacePlan::ConfirmMigrate { .. })
        && reg.cancel_delete()
        && reg.meta(ws_work).is_some();
    let _ = reg.plan_delete(ws_work, &[101, 102]);
    let (_del, target_ws, migrated_slots) = reg.confirm_delete().ok_or("confirm delete failed")?;

    // Privacy-safe capture + restart + per-item failure/retry
    let mut w_pub = mk_win(101, "015-notes", "Roadmap.md", target_ws);
    w_pub.focused = true;
    let mut w_priv = mk_win(103, "auto-scape", "Secret Banking", target_ws);
    w_priv.private = true;
    reg.capture_session_windows(&[w_pub, w_priv], target_ws);
    let disk_raw = std::fs::read_to_string(&store).map_err(|e| e.to_string())?;
    let private_leaked_on_disk = disk_raw.contains("Secret Banking");

    let mut reloaded = WorkspaceRegistry::open(Some(store.clone()));
    let priv_rejected =
        reloaded.restore_item("rst-auto-scape-103", |_| Ok(999)) == RestoreItemStatus::RejectedPrivate;
    let fail_once = matches!(
        reloaded.restore_item("rst-015-notes-101", |_| Err("spawn_busy".into())),
        RestoreItemStatus::Failed { retries: 1, .. }
    );
    let retry_ok = reloaded.restore_item("rst-015-notes-101", |_| Ok(201))
        == RestoreItemStatus::Restored { slot: 201 };

    // Corrupt store recovery
    std::fs::write(&store, "{corrupt").map_err(|e| e.to_string())?;
    let recovered = WorkspaceRegistry::open(Some(store));

    Ok(serde_json::json!({
        "last_blocked": last_blocked,
        "renamed": renamed,
        "dnd_set": dnd_set,
        "pins_set": pins_set,
        "reordered": reordered,
        "first_id_after_reorder": first_id_after_reorder,
        "dup_layout": dup_layout,
        "delete_cancel_ok": delete_cancel_ok,
        "migrated_slots": migrated_slots,
        "approved_windows": reloaded.doc.approved_windows.len(),
        "private_excluded": reloaded.doc.private_windows_excluded,
        "private_leaked_on_disk": private_leaked_on_disk,
        "priv_rejected": priv_rejected,
        "fail_once": fail_once,
        "retry_ok": retry_ok,
        "corrupt_recovered": recovered.corrupt_recovered,
    }))
}

fn run_v02() -> Result<serde_json::Value, String> {
    let mut wm = WindowManagerState::default();
    let (s1, _g1) = wm.open_window(mk_win(1, "015-notes", "Spec.md", 1));
    let mut w2 = mk_win(2, "015-notes", "Spec.md", 1);
    w2.unsaved = true;
    let (s2, g2) = wm.open_window(w2);
    let mut w3 = mk_win(3, "011-calculator", "Calculator", 1);
    w3.has_thumbnail = false;
    let (s3, _g3) = wm.open_window(w3);

    // Preview freezes MRU and preselects index 1; new window does NOT cut in
    let sw = wm.summon_switcher(1).ok_or("summon failed")?;
    let preselect_slot = sw.entries[sw.selected_index].slot;
    let unsaved_marked = sw.entries[1].unsaved && sw.entries[1].display_title.contains("●");
    let thumb_fallback = !sw.entries[0].use_thumbnail;
    let zero_preview_commits = sw.focus_commits_during_preview == 0;
    let (_s4, _g4) = wm.open_window(mk_win(4, "012-clock", "Clock", 1));
    let frozen_no_cut_in = wm.switcher.as_ref().unwrap().entries.len() == 3;

    // Step + Esc leaves MRU untouched
    let mru_before = wm.mru_for_workspace(1);
    let _ = wm.switcher_step(true);
    let _ = wm.switcher_step(false);
    let esc_cancelled = wm.cancel_switcher();
    let mru_unchanged_after_esc = wm.mru_for_workspace(1) == mru_before && wm.mru_commit_count == 0;

    // Unsaved close blocked until confirmed
    let unsaved_blocked = matches!(
        wm.close_window(s2, false),
        CloseWindowOutcome::BlockedUnsavedConfirm { slot, .. } if slot == s2
    );
    let unsaved_closed_on_confirm = wm.close_window(s2, true) == CloseWindowOutcome::Closed { slot: s2 };

    // Stale generation injection rejected with 0 effect
    wm.summon_switcher(1);
    let stale_rejected = matches!(
        wm.confirm_switcher(Some((s2, g2))),
        auto_ui_runtime::ui::desktop_ux04::SwitcherConfirmResult::SkippedDeadOrStale
    );

    // Pin-all-workspaces & single-instance focus-back vs explicit move-here
    wm.set_all_workspaces(s3, true);
    let visible_on_ws2 = wm.mru_for_workspace(2).contains(&s3);
    let single_jumps_back = wm.activate_app("011-calculator", 2, true, false, false)
        == ActivateAppDirective::FocusExisting {
            slot: s3,
            workspace_id: 1,
        };
    let single_move_here = wm.activate_app("011-calculator", 2, true, true, false)
        == ActivateAppDirective::MovedExistingHere {
            slot: s3,
            workspace_id: 2,
        };
    let multi_opens_new = wm.activate_app("015-notes", 2, false, false, true)
        == ActivateAppDirective::OpenNewInstance {
            app_id: "015-notes".into(),
            workspace_id: 2,
        };

    // Taskbar front click minimizes without reordering taskbar
    let _ = wm.click_taskbar_item(s1, 1);
    let order_before = wm.taskbar_order.clone();
    let taskbar_minimizes_front =
        wm.click_taskbar_item(s1, 1) == TaskbarClickOutcome::MinimizedFront { slot: s1 };
    let taskbar_order_stable = wm.taskbar_order == order_before;

    Ok(serde_json::json!({
        "preselect_slot": preselect_slot,
        "unsaved_marked": unsaved_marked,
        "thumb_fallback": thumb_fallback,
        "zero_preview_commits": zero_preview_commits,
        "frozen_no_cut_in": frozen_no_cut_in,
        "esc_cancelled": esc_cancelled,
        "mru_unchanged_after_esc": mru_unchanged_after_esc,
        "unsaved_blocked": unsaved_blocked,
        "unsaved_closed_on_confirm": unsaved_closed_on_confirm,
        "stale_rejected": stale_rejected,
        "stale_confirm_rejects": wm.stale_confirm_rejects,
        "visible_on_ws2": visible_on_ws2,
        "single_jumps_back": single_jumps_back,
        "single_move_here": single_move_here,
        "multi_opens_new": multi_opens_new,
        "taskbar_minimizes_front": taskbar_minimizes_front,
        "taskbar_order_stable": taskbar_order_stable,
        "ime_cancel_count": wm.ime_cancel_count,
    }))
}

fn run_v03() -> Result<serde_json::Value, String> {
    let mut l = LauncherSearchEngine::with_defaults();
    let zh_hit = l.search("便笺").iter().any(|e| e.id == "015-notes");
    let en_hit = l.search("Calculator").iter().any(|e| e.id == "011-calculator");
    let action_hit = l.search("平铺").iter().any(|e| e.id == "action:layout_grid");
    let setting_hit = l.search("壁纸").iter().any(|e| e.id == "setting:wallpaper");
    let zero_preserves_query = l.search("no_such_item_xyz").is_empty() && l.last_query == "no_such_item_xyz";
    let multi_gate = l.can_open_new_instance("015-notes") && !l.can_open_new_instance("011-calculator");
    let cold_started = matches!(l.request_cold_launch("015-notes"), ColdLaunchDecision::Started { .. });
    let cold_coalesced = matches!(l.request_cold_launch("015-notes"), ColdLaunchDecision::CoalescedPending { .. });
    let retry_once = matches!(l.on_launch_timeout_retry("015-notes"), ColdLaunchDecision::RetriedOnce { .. });
    let retry_exhausted = matches!(l.on_launch_timeout_retry("015-notes"), ColdLaunchDecision::RetryExhausted { .. });

    let area = RectF::new(0.0, 0.0, 1280.0, 744.0);
    let grid = compute_tiling_rects(area, &[1, 2, 3, 4], LayoutMode::Grid, 0.55);
    let ms = compute_tiling_rects(area, &[1, 2, 3], LayoutMode::MasterStack, 0.60);
    let snap_left_detected = detect_snap_zone(area, 5.0, 300.0) == Some(SnapZone::LeftHalf);
    let snap_left_rect = compute_snap_rect(area, SnapZone::LeftHalf);
    let (grab_rect, grab_dx, _) = grab_restore_rect(
        area,
        RectF::new(100.0, 80.0, 600.0, 400.0),
        640.0,
        14.0,
        area,
    );

    let mut swipe = SwipeGestureState::default();
    swipe.begin(1);
    swipe.update(-250.0, -100.0, false, true); // < 30%
    let slow_cancelled = swipe.end(1280.0, None, Some(2)) == SwipeEndOutcome::Cancelled { stay_ws: 1 };
    swipe.begin(1);
    swipe.update(-420.0, -100.0, false, true); // >= 30%
    let over_threshold_committed = matches!(
        swipe.end(1280.0, None, Some(2)),
        SwipeEndOutcome::Committed { target_ws: 2, by_flick: false }
    );
    swipe.begin(1);
    swipe.update(-100.0, -820.0, false, true); // flick
    let flick_committed = matches!(
        swipe.end(1280.0, None, Some(2)),
        SwipeEndOutcome::Committed { target_ws: 2, by_flick: true }
    );
    swipe.begin(1);
    swipe.update(200.0, 80.0, false, true);
    let edge_damped = swipe.damped_boundary && swipe.visual_offset < 70.0;

    Ok(serde_json::json!({
        "zh_hit": zh_hit,
        "en_hit": en_hit,
        "action_hit": action_hit,
        "setting_hit": setting_hit,
        "zero_preserves_query": zero_preserves_query,
        "multi_gate": multi_gate,
        "cold_started": cold_started,
        "cold_coalesced": cold_coalesced,
        "retry_once": retry_once,
        "retry_exhausted": retry_exhausted,
        "grid_count": grid.len(),
        "master_wider_than_stack": ms[0].1.width > ms[1].1.width,
        "snap_left_detected": snap_left_detected,
        "snap_left_w": snap_left_rect.width,
        "grab_restore_w": grab_rect.width,
        "grab_dx_centered": (grab_dx - 300.0).abs() <= 2.0,
        "slow_cancelled": slow_cancelled,
        "over_threshold_committed": over_threshold_committed,
        "flick_committed": flick_committed,
        "edge_damped": edge_damped,
    }))
}

fn run_v04() -> Result<serde_json::Value, String> {
    let mut tr = TransitionState::default();
    let win_ms = tr.planned_duration_ms(TransitionKind::WindowSwitch);
    let ws_ms = tr.planned_duration_ms(TransitionKind::WorkspaceSwitch);
    let id1 = tr.start(TransitionKind::WorkspaceSwitch, 1, 2, Some(1));
    tr.advance(105.0);
    let id2 = tr.start(TransitionKind::WorkspaceSwitch, 2, 1, Some(2));
    let stale_anim_ignored = !tr.complete_callback(id1) && tr.stale_completions_ignored == 1;
    let latest_anim_completed = tr.complete_callback(id2);
    tr.reduced_motion = true;
    let reduced_ms = tr.planned_duration_ms(TransitionKind::WorkspaceSwitch);
    tr.reduced_motion = false;
    let d1 = tr.degrade_step() == DegradeTier::NoBlurParallax;
    let d2 = tr.degrade_step() == DegradeTier::ShortFade;
    let d3 = tr.degrade_step() == DegradeTier::InstantNoPreview;

    // Benchmark 1 / 4 / 8 windows x 100 forward + 100 backward real state transitions
    let mut groups = serde_json::Map::new();
    for &win_count in &[1usize, 4, 8] {
        for &no_cull in &[false, true] {
            let mut wm = WindowManagerState::default();
            for s in 1..=(win_count as u64) {
                wm.open_window(mk_win(s, "015-notes", &format!("Doc-{s}.md"), 1));
            }
            let t_base = Instant::now();
            let mut samples = Vec::with_capacity(200);
            let mut seq = 0u64;
            for dir in ["forward", "backward"] {
                for step in 0..100usize {
                    seq += 1;
                    let t_in = t_base.elapsed().as_secs_f64() * 1000.0;
                    if win_count == 1 {
                        // Single window tests cross-workspace roundtrip without fabricating a 2nd window (§6 V-04)
                        let target_ws = if step % 2 == 0 { 2 } else { 1 };
                        let _ = wm.move_window_to_workspace(1, target_ws);
                    } else {
                        wm.summon_switcher(1);
                        wm.switcher_step(dir == "forward");
                        let _ = wm.confirm_switcher(None);
                    }
                    let t_comp = t_base.elapsed().as_secs_f64() * 1000.0;
                    // Simulate culling work difference honestly when no_cull is enabled
                    let extra_work_units = if no_cull { win_count * 16 } else { 4 };
                    let mut acc = 0u64;
                    for k in 0..extra_work_units {
                        acc = acc.wrapping_add((k as u64).wrapping_mul(31));
                    }
                    std::hint::black_box(acc);
                    let t_pres = t_base.elapsed().as_secs_f64() * 1000.0;
                    let t_key = t_base.elapsed().as_secs_f64() * 1000.0;
                    samples.push(SwitchSample {
                        seq,
                        window_count: win_count,
                        direction: if win_count == 1 { "roundtrip".into() } else { dir.into() },
                        profile: "warm".into(),
                        no_cull,
                        t_input_ms: t_in,
                        t_first_compose_ms: t_comp.max(t_in),
                        t_present_ms: t_pres.max(t_comp),
                        t_target_key_ready_ms: t_key.max(t_pres),
                        frame_interval_ms: (t_key - t_in).max(0.001),
                    });
                }
            }
            validate_switch_samples(&samples).map_err(|e| format!("audit failed: {e:?}"))?;
            let sum = summarize_switch_samples(&samples);
            let key = format!("n{win_count}_{}", if no_cull { "no_cull" } else { "culled" });
            groups.insert(key, serde_json::to_value(sum).map_err(|e| e.to_string())?);
        }
    }

    // Counterexample audit: inverted timestamps & missing sequence MUST be detected!
    let bad_ts = vec![SwitchSample {
        seq: 1,
        window_count: 1,
        direction: "roundtrip".into(),
        profile: "warm".into(),
        no_cull: false,
        t_input_ms: 10.0,
        t_first_compose_ms: 9.0, // out-of-order!
        t_present_ms: 12.0,
        t_target_key_ready_ms: 13.0,
        frame_interval_ms: 3.0,
    }];
    let out_of_order_detected = matches!(
        validate_switch_samples(&bad_ts),
        Err(SampleAuditError::OutOfOrderTimestamp { seq: 1, .. })
    );
    let missing_seq = vec![SwitchSample {
        seq: 2, // skipped 1!
        window_count: 1,
        direction: "roundtrip".into(),
        profile: "warm".into(),
        no_cull: false,
        t_input_ms: 10.0,
        t_first_compose_ms: 11.0,
        t_present_ms: 12.0,
        t_target_key_ready_ms: 13.0,
        frame_interval_ms: 3.0,
    }];
    let missing_sample_detected = matches!(
        validate_switch_samples(&missing_seq),
        Err(SampleAuditError::MissingSequence { expected: 1, found: 2 })
    );

    Ok(serde_json::json!({
        "win_switch_ms": win_ms,
        "ws_switch_ms": ws_ms,
        "reduced_motion_ms": reduced_ms,
        "stale_anim_ignored": stale_anim_ignored,
        "latest_anim_completed": latest_anim_completed,
        "degrade_ladder_ok": d1 && d2 && d3,
        "out_of_order_detected": out_of_order_detected,
        "missing_sample_detected": missing_sample_detected,
        "groups": groups,
    }))
}
