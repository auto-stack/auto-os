//! PLAN-121 (UX-05): CLI verification harness (`--ux05-op <op> --work-dir <dir>`)
//! exercising the real compiled `auto_ui_runtime::ui::desktop_notifications` engine
//! alongside real `auto_ui_runtime::ui::desktop_widgets::WidgetHub` and `apps.manifest`.

use auto_ui_runtime::ui::desktop_notifications::{
    AcsActionGrant, AcsTaskEvent, AcsTaskKey, AcsTaskState, AppSenderIdentity, LiveWindowRef,
    NotificationCenterHost, NotificationGroup, NotificationKind, ReminderProviderStatus,
    ReminderTriggerReceipt, WorkspaceDndPref,
};
use auto_ui_runtime::ui::desktop_widgets::WidgetHub;
use std::collections::BTreeSet;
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

pub fn run_ux05_cli(args: &[String]) -> Result<(), String> {
    let op = arg_val(args, "--ux05-op").ok_or("missing --ux05-op")?;
    let work_dir = arg_val(args, "--work-dir")
        .map(PathBuf::from)
        .unwrap_or_else(|| std::env::temp_dir().join("ux05-cli"));
    std::fs::create_dir_all(&work_dir).map_err(|e| format!("mkdir work-dir: {e}"))?;

    let out = match op.as_str() {
        "v01_music_notify_and_close_paths" => run_v01(&work_dir)?,
        "v02_filtered_clear_undo_and_jump" => run_v02(&work_dir)?,
        "v03_acs_tasks_isolation_and_grants" => run_v03(&work_dir)?,
        "v04_reminders_timezone_sleep_delete" => run_v04(&work_dir)?,
        "v05_privacy_dnd_spoof_and_retention" => run_v05(&work_dir)?,
        other => return Err(format!("unknown --ux05-op: {other}")),
    };
    println!("{out}");
    Ok(())
}

/// V-01 / AC-01: Authentic music empty-library notify uplink, spoof rejection,
/// explicit dismiss, and idempotent close paths.
fn run_v01(work_dir: &PathBuf) -> Result<serde_json::Value, String> {
    let path = work_dir.join("v01_notifications.json");
    let mut host = NotificationCenterHost::load_or_init(path.clone());
    let now = 1_767_000_000u64;

    let sender = AppSenderIdentity {
        app_id: "020-music-player".into(),
        slot: 1,
        generation: 1,
        workspace_id: 1,
        trusted_surface: false,
    };
    let music_id = host
        .ingest_app_bus(
            &sender,
            "notify\tinfo\t本地曲库为空：E:\\Music\\（FLAC / MP3 / WAV）",
            1,
            now,
        )?
        .ok_or("music notify dropped")?;

    // Unregistered sender & disallowed verb must fail closed.
    let unreg_err = host
        .ingest_app_bus(
            &AppSenderIdentity {
                app_id: String::new(),
                slot: 0,
                generation: 0,
                workspace_id: 1,
                trusted_surface: false,
            },
            "notify\tinfo\tghost",
            1,
            now + 1,
        )
        .is_err();
    let verb_err = host
        .ingest_app_bus(&sender, "shutdown", 1, now + 2)
        .is_err();

    // Opening panel builds snapshot with real ID/source/msg and preserves unread=1.
    let snap = host.build_notes_snapshot(true, 400, now + 3);
    let unread_after_open = host.unread_count();
    let badge_after_open = host.badge_text();

    // Dismiss item -> 0 unread, empty badge, persisted watermark.
    let dismissed = host.dismiss_item(music_id, now + 4);
    let unread_after_dismiss = host.unread_count();
    let badge_after_dismiss = host.badge_text();

    Ok(serde_json::json!({
        "op": "v01_music_notify_and_close_paths",
        "music_id": music_id,
        "snap_ids": snap.note_ids,
        "snap_apps": snap.note_apps,
        "snap_msgs": snap.note_msgs,
        "unread_after_open": unread_after_open,
        "badge_after_open": badge_after_open,
        "dismissed": dismissed,
        "unread_after_dismiss": unread_after_dismiss,
        "badge_after_dismiss": badge_after_dismiss,
        "unreg_rejected": unreg_err,
        "disallowed_verb_rejected": verb_err,
        "security_audit_count": host.security_audit.len(),
        "expand_ms": host.panel_expand_ms(),
        "persisted_exists": path.exists(),
    }))
}

/// V-02 / AC-02: Two workspaces with duplicate titles, legacy no-source record,
/// ongoing & action_required items, unread filtered clear + concurrent arrival + undo + restart + jump.
fn run_v02(work_dir: &PathBuf) -> Result<serde_json::Value, String> {
    let path = work_dir.join("v02_notifications.json");
    let mut host = NotificationCenterHost::load_or_init(path.clone());
    let now = 1_767_010_000u64;

    // 10 unread items across ws 1 and ws 2 (some with identical text across workspaces)
    let mut recent_ws1_ids = Vec::new();
    let mut recent_ws2_ids = Vec::new();
    for i in 0..10u64 {
        let ws = if i < 6 { 1 } else { 2 };
        let id = host
            .push_notification(
                NotificationGroup::Recent,
                NotificationKind::Info,
                "Notes".into(),
                format!("文档同步完成 #{}", i % 3),
                "015-notes".into(),
                Some(if ws == 1 { 10 } else { 20 }),
                Some(1),
                ws,
                format!("doc-session-{ws}"),
                Some(format!("note:doc-{i}#cursor:14:8")),
                Some(format!("notes-sync-{i}")),
                vec![],
                false,
                false,
                1,
                now + i,
                None,
                None,
            )
            .ok_or("push recent failed")?;
        if ws == 1 {
            recent_ws1_ids.push(id);
        } else {
            recent_ws2_ids.push(id);
        }
    }
    // Legacy no-source record in ws 1
    let legacy_id = host
        .push_notification(
            NotificationGroup::Recent,
            NotificationKind::Info,
            "Legacy".into(),
            "旧版系统提示（无来源）".into(),
            String::new(),
            None,
            None,
            1,
            String::new(),
            None,
            Some("legacy-1".into()),
            vec![],
            true,
            false,
            1,
            now + 20,
            None,
            None,
        )
        .ok_or("push legacy failed")?;
    // Ongoing & ActionRequired MUST NOT be cleared by filtered clear
    let ongoing_id = host
        .push_notification(
            NotificationGroup::Ongoing,
            NotificationKind::Info,
            "Download".into(),
            "正在下载 archive.tar.zst".into(),
            "auto-get".into(),
            None,
            None,
            1,
            "auto-get:t1".into(),
            Some("Downloads/archive.tar.zst".into()),
            None,
            vec![],
            false,
            false,
            1,
            now + 21,
            None,
            None,
        )
        .ok_or("push ongoing failed")?;
    let action_req_id = host
        .push_notification(
            NotificationGroup::ActionRequired,
            NotificationKind::Error,
            "Install".into(),
            "需要处理：依赖冲突".into(),
            "auto-man".into(),
            None,
            None,
            1,
            "auto-man:t2".into(),
            None,
            None,
            vec![],
            false,
            false,
            1,
            now + 22,
            None,
            None,
        )
        .ok_or("push action_req failed")?;

    let badge_over_9 = host.badge_text();
    let unread_before_open = host.unread_count();
    let _snap_open = host.build_notes_snapshot(true, 400, now + 23);
    let unread_after_open = host.unread_count();

    // Mark one ws1 item read before unread-only filtered clear
    host.mark_read(recent_ws1_ids[0]);

    // Filter unread + ws=1 and clear
    let t0 = Instant::now();
    host.filter.unread_only = true;
    host.filter.workspace_id = Some(1);
    let cleared_ids = host.clear_filtered_snapshot(now + 30);
    let clear_latency_ms = t0.elapsed().as_secs_f64() * 1000.0;

    // Concurrent new arrival after clear MUST stay intact during undo!
    let new_arrival_id = host
        .push_notification(
            NotificationGroup::Recent,
            NotificationKind::Success,
            "Notes".into(),
            "清除期间新到达通知".into(),
            "015-notes".into(),
            Some(10),
            Some(1),
            1,
            "doc-session-1".into(),
            Some("note:new#cursor:2:0".into()),
            Some("new-arrival".into()),
            vec![],
            false,
            false,
            1,
            now + 31,
            None,
            None,
        )
        .ok_or("push new arrival failed")?;

    let read_ws1_survived_clear = host.doc.items.iter().any(|i| i.id == recent_ws1_ids[0]);
    let ws2_survived_clear = recent_ws2_ids
        .iter()
        .all(|id| host.doc.items.iter().any(|i| i.id == *id));
    let ongoing_survived = host.doc.items.iter().any(|i| i.id == ongoing_id);
    let action_req_survived = host.doc.items.iter().any(|i| i.id == action_req_id);

    // Undo restores exact cleared snapshot while keeping new arrival!
    let restored_count = host.undo_clear(now + 33);
    let new_arrival_survived_undo = host.doc.items.iter().any(|i| i.id == new_arrival_id);

    // Keyboard navigation selection & jump resolution to exact workspace/window/doc cursor + legacy explanation
    let first_sel = host.selected_item_id(now + 35);
    let next_sel = host.move_selection(1, now + 35);
    let live_wins = vec![
        LiveWindowRef {
            app_id: "015-notes".into(),
            slot: 10,
            generation: 1,
            workspace_id: 1,
            doc_ref: Some("note:doc-1#cursor:14:8".into()),
        },
        LiveWindowRef {
            app_id: "015-notes".into(),
            slot: 20,
            generation: 1,
            workspace_id: 2,
            doc_ref: Some("note:doc-6#cursor:14:8".into()),
        },
    ];
    let reg_apps: BTreeSet<String> = ["015-notes".into(), "020-music-player".into()]
        .into_iter()
        .collect();
    let jump_ws2 = host.open_item(recent_ws2_ids[0], &live_wins, &reg_apps);
    let jump_legacy = host.open_item(legacy_id, &live_wins, &reg_apps);

    // Clear read-filtered items again, then cold restart and confirm cleared dedupe key never replays!
    host.filter = Default::default();
    host.dismiss_item(legacy_id, now + 40);
    let mut restarted = NotificationCenterHost::load_or_init(path.clone());
    let legacy_replayed = restarted
        .push_notification(
            NotificationGroup::Recent,
            NotificationKind::Info,
            "Legacy".into(),
            "旧版系统提示（无来源）".into(),
            String::new(),
            None,
            None,
            1,
            String::new(),
            None,
            Some("legacy-1".into()),
            vec![],
            true,
            false,
            1,
            now + 20,
            None,
            None,
        )
        .is_some();

    let reduced_ms = {
        restarted.set_privacy_flag("reduced", true, 1);
        restarted.panel_expand_ms()
    };

    Ok(serde_json::json!({
        "op": "v02_filtered_clear_undo_and_jump",
        "badge_over_9": badge_over_9,
        "unread_before_open": unread_before_open,
        "unread_after_open": unread_after_open,
        "cleared_count": cleared_ids.len(),
        "clear_latency_ms": clear_latency_ms,
        "read_ws1_survived_clear": read_ws1_survived_clear,
        "ws2_survived_clear": ws2_survived_clear,
        "ongoing_survived": ongoing_survived,
        "action_req_survived": action_req_survived,
        "restored_count": restored_count,
        "new_arrival_survived_undo": new_arrival_survived_undo,
        "first_sel": first_sel,
        "next_sel": next_sel,
        "jump_ws2": jump_ws2,
        "jump_legacy": jump_legacy,
        "legacy_replayed_after_restart": legacy_replayed,
        "restarted_count": restarted.doc.items.len(),
        "expand_ms_normal": host.panel_expand_ms(),
        "expand_ms_reduced": reduced_ms,
        "thread_count": host.threaded_groups(now + 45).len(),
    }))
}

/// V-03 / AC-03: AutoGet & AutoMan identical local task IDs, out-of-order progress,
/// read-only default vs authorized grant, lost-receipt requery, stale instance fence,
/// Activity Island reconciliation, and zero cancel calls on clear/close.
fn run_v03(work_dir: &PathBuf) -> Result<serde_json::Value, String> {
    let path = work_dir.join("v03_notifications.json");
    let mut host = NotificationCenterHost::load_or_init(path.clone());
    let now = 1_767_020_000u64;
    let mut hub = WidgetHub::new(None, now as i64, 0);

    // Both providers use the EXACT SAME local task_id = "task-001".
    let get_nid = host
        .ingest_acs_task_event(
            AcsTaskEvent {
                provider_id: "auto-get".into(),
                task_id: "task-001".into(),
                principal: "auto-get-center".into(),
                service_instance_id: "get-inst-1".into(),
                title: "model.gguf".into(),
                state: AcsTaskState::Running,
                progress_pct: 45,
                event_seq: 3,
                workspace_id: 1,
                doc_ref: Some("Downloads/AutoGet/model.gguf".into()),
                detail: "2.4 MB/s".into(),
                epoch_s: now,
            },
            1,
        )?
        .ok_or("auto-get task missing")?;
    let man_nid = host
        .ingest_acs_task_event(
            AcsTaskEvent {
                provider_id: "auto-man".into(),
                task_id: "task-001".into(),
                principal: "auto-man-ui".into(),
                service_instance_id: "man-inst-1".into(),
                title: "auto-notes@0.4.2".into(),
                state: AcsTaskState::Running,
                progress_pct: 60,
                event_seq: 3,
                workspace_id: 2,
                doc_ref: Some("bricks/auto-notes".into()),
                detail: "installing".into(),
                epoch_s: now,
            },
            1,
        )?
        .ok_or("auto-man task missing")?;

    // Sync ongoing tasks to PLAN-119 Activity Island using the SAME TaskActivityIdentity!
    host.sync_tasks_to_island(&mut hub.island);
    let island_task_count = hub.island.items.len();

    // Out-of-order progress seq=1 MUST NOT regress 45% -> 10%.
    host.ingest_acs_task_event(
        AcsTaskEvent {
            provider_id: "auto-get".into(),
            task_id: "task-001".into(),
            principal: "auto-get-center".into(),
            service_instance_id: "get-inst-1".into(),
            title: "model.gguf".into(),
            state: AcsTaskState::Running,
            progress_pct: 10,
            event_seq: 1,
            workspace_id: 1,
            doc_ref: None,
            detail: "stale".into(),
            epoch_s: now + 1,
        },
        1,
    )?;
    let get_progress_after_ooo = host
        .acs_tasks
        .get(&AcsTaskKey {
            provider_id: "auto-get".into(),
            task_id: "task-001".into(),
        })
        .unwrap()
        .progress_pct;

    // Stale service instance reconnect MUST be rejected.
    let stale_instance_rejected = host
        .ingest_acs_task_event(
            AcsTaskEvent {
                provider_id: "auto-get".into(),
                task_id: "task-001".into(),
                principal: "auto-get-center".into(),
                service_instance_id: "get-inst-OLD".into(),
                title: "model.gguf".into(),
                state: AcsTaskState::Running,
                progress_pct: 90,
                event_seq: 9,
                workspace_id: 1,
                doc_ref: None,
                detail: "old".into(),
                epoch_s: now + 2,
            },
            1,
        )
        .is_err();

    // Unauthorized cancel attempt (no grant -> read-only default) MUST be denied.
    let cancel_without_grant = host.request_acs_action(
        "auto-get-center",
        "auto-get",
        "task-001",
        "cancel",
        "req-c1",
        true,
        false,
        now + 3,
    );

    // Grant pause/resume/cancel; confirm required for cancel; lost receipt triggers requery.
    host.set_acs_grant(AcsActionGrant {
        principal: "auto-get-center".into(),
        provider_id: "auto-get".into(),
        service_instance_id: "get-inst-1".into(),
        allowed_actions: ["pause".into(), "resume".into(), "cancel".into()]
            .into_iter()
            .collect(),
        grant_rev: 1,
        expires_epoch_s: now + 3600,
        requires_confirmation: false,
    });
    let cancel_unconfirmed = host.request_acs_action(
        "auto-get-center",
        "auto-get",
        "task-001",
        "cancel",
        "req-c2",
        false,
        false,
        now + 4,
    );
    let pause_lost_receipt = host.request_acs_action(
        "auto-get-center",
        "auto-get",
        "task-001",
        "pause",
        "req-p1",
        true,
        true,
        now + 5,
    );

    // Clearing notifications MUST NOT cancel tasks (cancel_invocations == 0)!
    let _cleared_before_terminal = host.clear_filtered_snapshot(now + 6);
    let cancels_after_clear = host.acs_cancel_invocations;

    // Terminal completion notifies ONCE; duplicate terminal event produces 0 duplicates.
    host.ingest_acs_task_event(
        AcsTaskEvent {
            provider_id: "auto-get".into(),
            task_id: "task-001".into(),
            principal: "auto-get-center".into(),
            service_instance_id: "get-inst-1".into(),
            title: "model.gguf".into(),
            state: AcsTaskState::Completed,
            progress_pct: 100,
            event_seq: 10,
            workspace_id: 1,
            doc_ref: Some("Downloads/AutoGet/model.gguf".into()),
            detail: "completed".into(),
            epoch_s: now + 10,
        },
        1,
    )?;
    let _cleared_terminal = host.clear_filtered_snapshot(now + 11);
    host.ingest_acs_task_event(
        AcsTaskEvent {
            provider_id: "auto-get".into(),
            task_id: "task-001".into(),
            principal: "auto-get-center".into(),
            service_instance_id: "get-inst-1".into(),
            title: "model.gguf".into(),
            state: AcsTaskState::Completed,
            progress_pct: 100,
            event_seq: 11,
            workspace_id: 1,
            doc_ref: Some("Downloads/AutoGet/model.gguf".into()),
            detail: "completed duplicate".into(),
            epoch_s: now + 12,
        },
        1,
    )?;
    let get_notifs_after_dup_terminal = host
        .doc
        .items
        .iter()
        .filter(|i| i.source_app == "auto-get")
        .count();

    Ok(serde_json::json!({
        "op": "v03_acs_tasks_isolation_and_grants",
        "distinct_task_count": host.acs_tasks.len(),
        "get_nid": get_nid,
        "man_nid": man_nid,
        "island_task_count": island_task_count,
        "get_progress_after_ooo": get_progress_after_ooo,
        "stale_instance_rejected": stale_instance_rejected,
        "cancel_without_grant": cancel_without_grant,
        "cancel_unconfirmed": cancel_unconfirmed,
        "pause_lost_receipt": pause_lost_receipt,
        "requery_invocations": host.acs_requery_invocations,
        "cancels_after_clear": cancels_after_clear,
        "get_notifs_after_dup_terminal": get_notifs_after_dup_terminal,
    }))
}

/// V-04 / AC-04: Clock, Calendar, Todo reminder consumption across timezone & sleep wakeup,
/// snooze/reschedule forwarding, deletion/expiry 0 false triggers, and honest pending status.
fn run_v04(work_dir: &PathBuf) -> Result<serde_json::Value, String> {
    let path = work_dir.join("v04_notifications.json");
    let mut host = NotificationCenterHost::load_or_init(path.clone());
    let now = 1_767_030_000u64;

    // Before scheduler delivery, provider stays PendingProvider (never fabricated by Shell).
    let pending_clock_rejected = host
        .consume_reminder_trigger(
            ReminderTriggerReceipt {
                provider_id: "012-clock".into(),
                object_id: "alarm-1".into(),
                object_rev: 1,
                trigger_epoch_s: now,
                title: "Alarm".into(),
                body: "07:00".into(),
                workspace_id: 1,
                doc_ref: Some("clock:alarm-1".into()),
                timezone_offset_min: 480,
                wakeup_catchup: false,
                object_deleted: false,
                expired: false,
                received_epoch_s: now,
            },
            1,
        )
        .is_err();

    // Mark 012-clock, 016-calendar, 013-todo as delivered external schedulers.
    host.set_reminder_provider_status("012-clock", ReminderProviderStatus::Delivered);
    host.set_reminder_provider_status("016-calendar", ReminderProviderStatus::Delivered);
    host.set_reminder_provider_status("013-todo", ReminderProviderStatus::Delivered);

    let clock_r = ReminderTriggerReceipt {
        provider_id: "012-clock".into(),
        object_id: "alarm-1".into(),
        object_rev: 1,
        trigger_epoch_s: now,
        title: "早起闹钟".into(),
        body: "07:00".into(),
        workspace_id: 1,
        doc_ref: Some("clock:alarm-1".into()),
        timezone_offset_min: 480,
        wakeup_catchup: true,
        object_deleted: false,
        expired: false,
        received_epoch_s: now + 120,
    };
    let clock_first = host.consume_reminder_trigger(clock_r.clone(), 1)?;
    // Duplicate receipt after timezone shift / sleep wakeup MUST deduplicate to None.
    let clock_dup = host.consume_reminder_trigger(
        ReminderTriggerReceipt {
            timezone_offset_min: 540,
            received_epoch_s: now + 180,
            ..clock_r
        },
        1,
    )?;

    let cal_first = host.consume_reminder_trigger(
        ReminderTriggerReceipt {
            provider_id: "016-calendar".into(),
            object_id: "evt-9".into(),
            object_rev: 3,
            trigger_epoch_s: now + 60,
            title: "项目评审".into(),
            body: "10:00 会议室 A".into(),
            workspace_id: 2,
            doc_ref: Some("calendar:evt-9".into()),
            timezone_offset_min: 480,
            wakeup_catchup: false,
            object_deleted: false,
            expired: false,
            received_epoch_s: now + 60,
        },
        1,
    )?;

    let todo_first = host.consume_reminder_trigger(
        ReminderTriggerReceipt {
            provider_id: "013-todo".into(),
            object_id: "wi-42".into(),
            object_rev: 2,
            trigger_epoch_s: now + 90,
            title: "提交发版检查单".into(),
            body: "截止今日 18:00".into(),
            workspace_id: 1,
            doc_ref: Some("todo:wi-42".into()),
            timezone_offset_min: 480,
            wakeup_catchup: false,
            object_deleted: false,
            expired: false,
            received_epoch_s: now + 90,
        },
        1,
    )?;

    // Snooze & reschedule forwarded to owning provider.
    let snooze_fwd = host.forward_reminder_intent(
        clock_first.unwrap(),
        "snooze",
        Some(now + 600),
    )?;
    let reschedule_fwd = host.forward_reminder_intent(
        cal_first.unwrap(),
        "reschedule",
        Some(now + 3600),
    )?;

    // Delete todo object -> subsequent trigger MUST produce 0 notifications.
    host.mark_reminder_object_deleted("013-todo", "wi-42", 3);
    let todo_after_delete = host.consume_reminder_trigger(
        ReminderTriggerReceipt {
            provider_id: "013-todo".into(),
            object_id: "wi-42".into(),
            object_rev: 3,
            trigger_epoch_s: now + 1200,
            title: "提交发版检查单".into(),
            body: "已删".into(),
            workspace_id: 1,
            doc_ref: None,
            timezone_offset_min: 480,
            wakeup_catchup: false,
            object_deleted: false,
            expired: false,
            received_epoch_s: now + 1200,
        },
        1,
    )?;

    // Restart & replay clock_first receipt -> deduplicated to None via persisted delivered_reminders.
    let mut restarted = NotificationCenterHost::load_or_init(path.clone());
    restarted.set_reminder_provider_status("012-clock", ReminderProviderStatus::Delivered);
    let clock_after_restart = restarted.consume_reminder_trigger(
        ReminderTriggerReceipt {
            provider_id: "012-clock".into(),
            object_id: "alarm-1".into(),
            object_rev: 1,
            trigger_epoch_s: now,
            title: "早起闹钟".into(),
            body: "07:00".into(),
            workspace_id: 1,
            doc_ref: None,
            timezone_offset_min: 480,
            wakeup_catchup: false,
            object_deleted: false,
            expired: false,
            received_epoch_s: now + 500,
        },
        1,
    )?;

    Ok(serde_json::json!({
        "op": "v04_reminders_timezone_sleep_delete",
        "pending_clock_rejected": pending_clock_rejected,
        "clock_first": clock_first,
        "clock_dup": clock_dup,
        "cal_first": cal_first,
        "todo_first": todo_first,
        "snooze_fwd": snooze_fwd,
        "reschedule_fwd": reschedule_fwd,
        "todo_after_delete": todo_after_delete,
        "clock_after_restart": clock_after_restart,
    }))
}

/// V-05 / AC-05: Lockscreen / screen-sharing / fullscreen / workspace DND, banner pause,
/// no_store & OTP redaction, spoofed system message rejection, retention cap (items & age),
/// and cold-restart watermark check.
fn run_v05(work_dir: &PathBuf) -> Result<serde_json::Value, String> {
    let path = work_dir.join("v05_notifications.json");
    let mut host = NotificationCenterHost::load_or_init(path.clone());
    let now = 1_767_040_000u64;

    // 1) notes_enabled=false drops ordinary notifications completely.
    host.set_notes_enabled(false);
    let dropped_when_disabled = host
        .push_notification(
            NotificationGroup::Recent,
            NotificationKind::Info,
            "App".into(),
            "disabled".into(),
            "015-notes".into(),
            None,
            None,
            1,
            "s".into(),
            None,
            None,
            vec![],
            false,
            false,
            1,
            now,
            None,
            None,
        )
        .is_none();
    host.set_notes_enabled(true);

    // 2) Banner hover pause & auto-dismiss keeps history.
    let b_id = host
        .push_notification(
            NotificationGroup::Recent,
            NotificationKind::Info,
            "Notes".into(),
            "普通横幅".into(),
            "015-notes".into(),
            None,
            None,
            1,
            "s".into(),
            None,
            Some("banner-1".into()),
            vec![],
            false,
            false,
            1,
            now + 1,
            None,
            None,
        )
        .unwrap();
    host.set_privacy_flag("banner_hovered", true, 1);
    let dismissed_while_hovered = host.tick_banner(6_000);
    host.set_privacy_flag("banner_hovered", false, 1);
    let dismissed_after_unhover = host.tick_banner(6_000);
    let history_kept_after_banner_dismiss = host.doc.items.iter().any(|i| i.id == b_id);

    // 3) Workspace DND suppresses ordinary banner, emits summary on exit.
    host.set_workspace_dnd(1, WorkspaceDndPref::Dnd);
    let _dnd_id = host.push_notification(
        NotificationGroup::Recent,
        NotificationKind::Info,
        "Mail".into(),
        "免打扰期间消息".into(),
        "017-chat".into(),
        None,
        None,
        1,
        "s".into(),
        None,
        Some("dnd-1".into()),
        vec![],
        false,
        false,
        1,
        now + 2,
        None,
        None,
    );
    let banner_during_dnd = host.active_banner.is_some();
    host.set_workspace_dnd(1, WorkspaceDndPref::Default);
    let dnd_exit_summary = host.privacy.last_dnd_summary.clone();

    // 4) OTP & no_store redaction: neither secret code nor no_store source appears on disk.
    host.set_no_store_source("auth-vault", true);
    let _otp_id = host.push_notification(
        NotificationGroup::Recent,
        NotificationKind::Info,
        "Auth".into(),
        "您的安全验证码 918273 请勿泄露".into(),
        "auth-vault".into(),
        None,
        None,
        1,
        "s".into(),
        None,
        None,
        vec![],
        false,
        false,
        1,
        now + 3,
        None,
        None,
    );
    let disk_after_otp = std::fs::read_to_string(&path).unwrap_or_default();
    let disk_doc: serde_json::Value =
        serde_json::from_str(&disk_after_otp).unwrap_or_else(|_| serde_json::json!({}));
    let otp_item_leaked = disk_doc
        .get("items")
        .and_then(|v| v.as_array())
        .is_some_and(|arr| {
            arr.iter()
                .any(|it| it.get("source_app").and_then(|s| s.as_str()) == Some("auth-vault"))
        });
    let otp_leaked_on_disk = disk_after_otp.contains("918273") || otp_item_leaked;

    // 5) Lockscreen & screen_sharing redact projected view BEFORE leaving host.
    host.set_privacy_flag("locked", true, 1);
    let locked_snap = host.build_notes_snapshot(true, 400, now + 4);
    let locked_all_redacted = locked_snap
        .note_msgs
        .iter()
        .all(|m| m.contains("通知内容已隐藏"));
    host.set_privacy_flag("locked", false, 1);

    host.set_privacy_flag("screen_sharing", true, 1);
    let share_snap = host.build_notes_snapshot(true, 400, now + 5);
    let share_all_redacted = share_snap
        .note_msgs
        .iter()
        .all(|m| m.contains("通知内容已隐藏"));
    host.set_privacy_flag("screen_sharing", false, 1);

    // 6) Spoofed system identity & urgent escalation rejected with audit record.
    let bad_sender = AppSenderIdentity {
        app_id: "020-music-player".into(),
        slot: 2,
        generation: 1,
        workspace_id: 1,
        trusted_surface: false,
    };
    let spoof_system_err = host
        .ingest_app_bus(&bad_sender, "notify\tinfo\t系统提权\tsystem", 1, now + 6)
        .is_err();
    let spoof_urgent_err = host
        .ingest_app_bus(&bad_sender, "notify\turgent\t伪造紧急通知", 1, now + 7)
        .is_err();

    // 7) Retention limit by count (max 5) & by age (max 120s), then cold restart watermark check.
    host.set_retention_limits(5, 120);
    for i in 0..8u64 {
        host.push_notification(
            NotificationGroup::Recent,
            NotificationKind::Info,
            "Batch".into(),
            format!("item-{i}"),
            "015-notes".into(),
            None,
            None,
            1,
            "s".into(),
            None,
            Some(format!("cap-{i}")),
            vec![],
            false,
            false,
            1,
            now + 10 + i,
            None,
            None,
        );
    }
    let count_after_item_cap = host.doc.items.len();
    let age_pruned = host.enforce_retention(now + 500);
    let count_after_age_cap = host.doc.items.len();
    let _ = host.persist();

    let mut restarted = NotificationCenterHost::load_or_init(path.clone());
    let pruned_replayed = restarted
        .push_notification(
            NotificationGroup::Recent,
            NotificationKind::Info,
            "Batch".into(),
            "item-0".into(),
            "015-notes".into(),
            None,
            None,
            1,
            "s".into(),
            None,
            Some("cap-0".into()),
            vec![],
            false,
            false,
            1,
            now + 10,
            None,
            None,
        )
        .is_some();

    Ok(serde_json::json!({
        "op": "v05_privacy_dnd_spoof_and_retention",
        "dropped_when_disabled": dropped_when_disabled,
        "dismissed_while_hovered": dismissed_while_hovered,
        "dismissed_after_unhover": dismissed_after_unhover,
        "history_kept_after_banner_dismiss": history_kept_after_banner_dismiss,
        "banner_during_dnd": banner_during_dnd,
        "dnd_exit_summary": dnd_exit_summary,
        "otp_leaked_on_disk": otp_leaked_on_disk,
        "locked_all_redacted": locked_all_redacted,
        "share_all_redacted": share_all_redacted,
        "spoof_system_rejected": spoof_system_err,
        "spoof_urgent_rejected": spoof_urgent_err,
        "security_audit_count": host.security_audit.len(),
        "count_after_item_cap": count_after_item_cap,
        "age_pruned": age_pruned,
        "count_after_age_cap": count_after_age_cap,
        "pruned_replayed_after_restart": pruned_replayed,
    }))
}
