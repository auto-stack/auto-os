//! PLAN-118 (UX-02): AutoOS desktop layout orchestration, Explorer Seam-B
//! read-only directory probe/proxy, legacy migration handoff (after
//! `entry_migration.rs`), and deterministic CLI runner (`--ux02-op`) for
//! `scripts/tests/test_desktop_ux_02.py`.

use auto_ui_runtime::ui::desktop_layout::{
    self, AdaptedPlacement, DesktopLayoutDoc, DesktopObject, EditError, EditKey, EditSession,
    EscapeResult, FolderGrantStatus, FolderProxyError, GridInsets, GridMetrics, LayoutKey,
    LayoutStore, LegacyInputs, LegacyWidgetCandidate, LoadOutcome, ObjectConfig, ObjectKind,
    PersistError, Placement, SpanBounds, WallpaperSlots, WriteFault,
};
use serde_json::json;
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Instant;

fn flag_value<'a>(args: &'a [String], flag: &str) -> Option<&'a str> {
    for i in 0..args.len() {
        if args[i] == flag {
            return args.get(i + 1).map(String::as_str);
        }
        if let Some(rest) = args[i].strip_prefix(&format!("{flag}=")) {
            return Some(rest);
        }
    }
    None
}

/// Probe the two Explorer seams specified in PLAN-118 §4 / §5.3:
/// - Seam A: `apps/auto-explorer/src/front/app.at` named `view box`
/// - Seam B: shared `apps/auto-explorer/src/front/components/{file_icon,fs_util}.at`
///   + host read-only folder authorization proxy (`desktop_layout::authorize_folder_grant`).
pub fn probe_explorer_seams(repo_root: &Path) -> serde_json::Value {
    let app_at = repo_root.join("apps/auto-explorer/src/front/app.at");
    let file_icon = repo_root.join("apps/auto-explorer/src/front/components/file_icon.at");
    let fs_util = repo_root.join("apps/auto-explorer/src/front/components/fs_util.at");
    let seam_a_has_view_box = fs::read_to_string(&app_at)
        .map(|s| s.contains("view box"))
        .unwrap_or(false);
    let seam_b_components_present = file_icon.is_file() && fs_util.is_file();
    json!({
        "seam_a_named_view_box": seam_a_has_view_box,
        "seam_b_shared_components_and_ro_proxy": seam_b_components_present,
        "selected_seam": if seam_a_has_view_box { "seam_a" } else if seam_b_components_present { "seam_b" } else { "blocked" },
        "app_at_exists": app_at.is_file(),
        "file_icon_exists": file_icon.is_file(),
        "fs_util_exists": fs_util.is_file(),
    })
}

/// CLI entrypoint `--ux02-op <op> [--work-dir <dir>] [--repo-root <dir>]`
/// exercising the real compiled `desktop_layout` + `entry_migration` code paths
/// with zero mocks.
pub fn run_ux02_cli(args: &[String]) -> Result<(), String> {
    let op = flag_value(args, "--ux02-op").unwrap_or("all");
    let work_dir = flag_value(args, "--work-dir")
        .map(PathBuf::from)
        .unwrap_or_else(|| std::env::temp_dir().join(format!("ux02-cli-{}", std::process::id())));
    let repo_root = flag_value(args, "--repo-root")
        .map(PathBuf::from)
        .unwrap_or_else(|| {
            PathBuf::from(env!("CARGO_MANIFEST_DIR"))
                .join("..")
                .join("..")
        });
    fs::create_dir_all(&work_dir).map_err(|e| format!("create work_dir: {e}"))?;

    let out = match op {
        "seam_probe" => probe_explorer_seams(&repo_root),
        "v01_geometry" => run_v01_geometry()?,
        "v02_edit_and_perf" => run_v02_edit_and_perf(&work_dir)?,
        "v03_folder_showcase" => run_v03_folder_showcase(&work_dir)?,
        "v04_migration" => run_v04_migration(&work_dir)?,
        "v05_persistence" => run_v05_persistence(&work_dir)?,
        "concurrent_worker" => run_concurrent_worker(args)?,
        other => return Err(format!("unknown --ux02-op: {other}")),
    };
    println!(
        "{}",
        serde_json::to_string(&out).map_err(|e| e.to_string())?
    );
    Ok(())
}

fn run_v01_geometry() -> Result<serde_json::Value, String> {
    let insets = GridInsets::default();
    let m = GridMetrics::compute(1600.0, 1000.0, insets);
    let r1 = m.cell_rect(0, 0, 1, 1);
    let r4x4 = m.cell_rect(0, 0, 4, 4);
    let r8x3 = m.cell_rect(4, 0, 8, 3);
    let r4x2 = m.cell_rect(0, 4, 4, 2);
    let r8x4 = m.cell_rect(4, 4, 8, 4);
    let r3x2 = m.cell_rect(12, 0, 3, 2);

    let placements = vec![
        AdaptedPlacement {
            object_id: "sc:1x1".into(),
            col: 0,
            row: 0,
            w: 1,
            h: 1,
            orig_col: 0,
            orig_row: 0,
            relocated: false,
        },
        AdaptedPlacement {
            object_id: "app:4x4".into(),
            col: 1,
            row: 0,
            w: 4,
            h: 4,
            orig_col: 1,
            orig_row: 0,
            relocated: false,
        },
        AdaptedPlacement {
            object_id: "app:8x3".into(),
            col: 5,
            row: 0,
            w: 8,
            h: 3,
            orig_col: 5,
            orig_row: 0,
            relocated: false,
        },
        AdaptedPlacement {
            object_id: "folder:4x2".into(),
            col: 0,
            row: 4,
            w: 4,
            h: 2,
            orig_col: 0,
            orig_row: 4,
            relocated: false,
        },
        AdaptedPlacement {
            object_id: "widget:3x2".into(),
            col: 5,
            row: 4,
            w: 3,
            h: 2,
            orig_col: 5,
            orig_row: 4,
            relocated: false,
        },
    ];

    let mut scale_checks = Vec::new();
    for scale in [1.25_f32, 1.5, 1.75, 2.0] {
        let p_sc = m.physical_rect(0, 0, 1, 1, scale);
        let p_4x4 = m.physical_rect(1, 0, 4, 4, scale);
        let p_8x3 = m.physical_rect(5, 0, 8, 3, scale);
        let corners_ok = m
            .hit_item_physical(p_4x4.left, p_4x4.top, scale, &placements)
            .is_some_and(|p| p.object_id == "app:4x4")
            && m.hit_item_physical(p_4x4.right - 1, p_4x4.top, scale, &placements)
                .is_some_and(|p| p.object_id == "app:4x4")
            && m.hit_item_physical(p_4x4.left, p_4x4.bottom - 1, scale, &placements)
                .is_some_and(|p| p.object_id == "app:4x4")
            && m.hit_item_physical(p_4x4.right - 1, p_4x4.bottom - 1, scale, &placements)
                .is_some_and(|p| p.object_id == "app:4x4");
        let gap_empty = m
            .hit_item_physical(p_sc.right, p_sc.top, scale, &placements)
            .is_none()
            && m.hit_item_physical(p_4x4.right, p_4x4.top, scale, &placements)
                .is_none();
        let no_overlap = p_sc.right < p_4x4.left && p_4x4.right < p_8x3.left;
        scale_checks.push(json!({
            "scale": scale,
            "corners_ok": corners_ok,
            "gap_empty": gap_empty,
            "no_overlap": no_overlap,
            "gap_px_sc_4x4": p_4x4.left - p_sc.right,
            "gap_px_4x4_8x3": p_8x3.left - p_4x4.right,
        }));
    }

    // Zero-cell collapse and full restoration.
    let zero = GridMetrics::compute(64.0, 64.0, insets);
    let mut doc = DesktopLayoutDoc::default();
    let k = LayoutKey::new("u", 1, "1600x1000@1.00", "");
    let sheet = doc.ensure_sheet(&k, None);
    for ap in &placements {
        sheet.placements.push(Placement {
            object_id: ap.object_id.clone(),
            col: ap.col,
            row: ap.row,
            w: ap.w,
            h: ap.h,
            locked: false,
            collapsed: false,
        });
    }
    let sheet_ro = doc.sheets[&k.encode()].clone();
    let collapsed = desktop_layout::adapt_sheet_for_grid(&sheet_ro, zero.cols, zero.rows);
    let narrow = desktop_layout::adapt_sheet_for_grid(&sheet_ro, 6, 6);
    let restored = desktop_layout::adapt_sheet_for_grid(&sheet_ro, m.cols, m.rows);

    Ok(json!({
        "cols": m.cols,
        "rows": m.rows,
        "spans": {
            "1x1": [r1.w, r1.h],
            "4x4": [r4x4.w, r4x4.h],
            "8x3": [r8x3.w, r8x3.h],
            "4x2": [r4x2.w, r4x2.h],
            "8x4": [r8x4.w, r8x4.h],
            "3x2": [r3x2.w, r3x2.h],
        },
        "scale_checks": scale_checks,
        "zero_cols": zero.cols,
        "zero_rows": zero.rows,
        "collapsed_visible": collapsed.visible.len(),
        "collapsed_staged": collapsed.staged.len(),
        "narrow_visible": narrow.visible.len(),
        "narrow_staged": narrow.staged.len(),
        "restored_exact": restored.staged.is_empty()
            && restored.visible.iter().all(|v| !v.relocated && v.col == v.orig_col && v.row == v.orig_row),
    }))
}

fn run_v02_edit_and_perf(work_dir: &Path) -> Result<serde_json::Value, String> {
    let store = LayoutStore::new(work_dir.join("v02-layout.json"));
    let mut doc = DesktopLayoutDoc::default();
    let key = LayoutKey::new("u", 1, "1600x1000@1.00", "");
    let kstr = key.encode();
    for (id, c, r, locked) in [
        ("shortcut:a", 0, 0, false),
        ("shortcut:b", 1, 0, false),
        ("shortcut:locked", 2, 0, true),
    ] {
        doc.objects.insert(
            id.into(),
            DesktopObject {
                id: id.into(),
                kind: ObjectKind::Shortcut,
                source_ref: id.into(),
                instance_id: id.into(),
                config: ObjectConfig {
                    title: id.into(),
                    bounds: SpanBounds::shortcut(),
                    ..Default::default()
                },
                grant_ref: None,
                all_workspaces: false,
            },
        );
        doc.ensure_sheet(&key, None).placements.push(Placement {
            object_id: id.into(),
            col: c,
            row: r,
            w: 1,
            h: 1,
            locked,
            collapsed: false,
        });
    }
    let saved0 = store
        .save_checked(&doc, &doc, WriteFault::None)
        .map_err(|e| format!("{e:?}"))?;

    // Threshold: 5px vs 6px.
    let move_5px_picked = desktop_layout::drag_exceeds_threshold(10.0, 10.0, 15.0, 10.0);
    let move_6px_picked = desktop_layout::drag_exceeds_threshold(10.0, 10.0, 16.0, 10.0);

    // Edit session 1: cancel via Esc -> zero persistence side effects.
    let mut s1 = EditSession::start(&saved0, kstr.clone(), 12, 8);
    let business_allowed = s1.attempt_business_activate("shortcut:a");
    let locked_rejected = matches!(
        s1.begin_drag(vec!["shortcut:locked".into()], 0.0, 0.0),
        Err(EditError::Locked(_))
    );
    let multi_conflict_rejected = matches!(
        s1.move_items(&["shortcut:a".into(), "shortcut:b".into()], 1, 0),
        Err(EditError::Conflict(_))
    );
    s1.begin_drag(vec!["shortcut:a".into()], 10.0, 10.0)
        .map_err(|e| format!("{e:?}"))?;
    let drag_5_active = s1.update_drag(15.0, 10.0, 0, 1);
    let drag_6_active = s1.update_drag(16.0, 10.0, 0, 1);
    let esc_gesture = s1.handle_key(EditKey::Escape).map_err(|e| format!("{e:?}"))?;
    s1.on_focus_loss();
    let esc_session = s1.handle_key(EditKey::Escape).map_err(|e| format!("{e:?}"))?;
    let cancel_finished_none = s1.finish().is_none();

    // Edit session 2: keyboard parity + undo/redo + showcase create + commit exactly one revision.
    let mut s2 = EditSession::start(&saved0, kstr.clone(), 12, 8);
    s2.select_single("shortcut:a");
    s2.handle_key(EditKey::Down).map_err(|e| format!("{e:?}"))?;
    s2.handle_key(EditKey::Undo).map_err(|e| format!("{e:?}"))?;
    let after_undo_row = s2.draft.sheets[&kstr].find("shortcut:a").unwrap().row;
    s2.handle_key(EditKey::Redo).map_err(|e| format!("{e:?}"))?;
    let after_redo_row = s2.draft.sheets[&kstr].find("shortcut:a").unwrap().row;
    s2.create_app_showcase(
        "showcase:work".into(),
        "Work".into(),
        4,
        0,
        4,
        4,
        vec!["015-notes".into(), "011-calculator".into()],
    )
    .map_err(|e| format!("{e:?}"))?;
    s2.select_single("showcase:work");
    s2.handle_key(EditKey::ShiftRight)
        .map_err(|e| format!("{e:?}"))?;
    let resized_w = s2.draft.sheets[&kstr].find("showcase:work").unwrap().w;
    let draft = s2.finish().ok_or("expected dirty draft")?;
    let saved1 = store
        .save_checked(&saved0, &draft, WriteFault::None)
        .map_err(|e| format!("{e:?}"))?;

    // Reopen from fresh store and verify exact persisted state.
    let reloaded = match LayoutStore::new(work_dir.join("v02-layout.json")).load_or_recover() {
        LoadOutcome::Loaded(d) => d,
        other => return Err(format!("unexpected reload: {other:?}")),
    };

    // Measure 100 drag-to-ghost latency samples (hot path, zero disk I/O).
    let mut s_perf = EditSession::start(&saved1, kstr.clone(), 12, 8);
    let mut latencies_ms = Vec::with_capacity(100);
    for i in 0..100usize {
        let t0 = Instant::now();
        s_perf
            .begin_drag(vec!["shortcut:a".into()], 10.0, 10.0)
            .map_err(|e| format!("{e:?}"))?;
        let active = s_perf.update_drag(20.0 + (i % 5) as f32, 10.0, 0, 1);
        let dt = t0.elapsed().as_secs_f64() * 1000.0;
        if !active {
            return Err("perf drag failed to activate ghost".into());
        }
        s_perf.cancel_gesture();
        latencies_ms.push(dt);
    }
    latencies_ms.sort_by(|a, b| a.total_cmp(b));
    let p50_ms = latencies_ms[49];
    let p95_ms = latencies_ms[94];
    let max_ms = *latencies_ms.last().unwrap();

    Ok(json!({
        "move_5px_picked": move_5px_picked,
        "move_6px_picked": move_6px_picked,
        "business_allowed_in_edit": business_allowed,
        "locked_rejected": locked_rejected,
        "multi_conflict_rejected": multi_conflict_rejected,
        "drag_5_active": drag_5_active,
        "drag_6_active": drag_6_active,
        "esc_cancelled_gesture": esc_gesture == Some(EscapeResult::CancelledGesture),
        "esc_discarded_session": esc_session == Some(EscapeResult::DiscardedSession),
        "cancel_finished_none": cancel_finished_none,
        "after_undo_row": after_undo_row,
        "after_redo_row": after_redo_row,
        "resized_w": resized_w,
        "saved_revision": saved1.revision,
        "reloaded_revision": reloaded.revision,
        "reloaded_shortcut_a_row": reloaded.sheets[&kstr].find("shortcut:a").unwrap().row,
        "drag_feedback_p50_ms": p50_ms,
        "drag_feedback_p95_ms": p95_ms,
        "drag_feedback_max_ms": max_ms,
    }))
}

fn run_v03_folder_showcase(work_dir: &Path) -> Result<serde_json::Value, String> {
    let desktop = work_dir.join("Desktop");
    let docs = work_dir.join("Docs");
    let sub = docs.join("nested");
    let moved_away = work_dir.join("DocsUnmounted");
    fs::create_dir_all(&desktop).map_err(|e| e.to_string())?;
    fs::create_dir_all(&sub).map_err(|e| e.to_string())?;
    fs::write(docs.join("report.txt"), b"root-report-v1").map_err(|e| e.to_string())?;
    fs::write(sub.join("report.txt"), b"nested-report-v1").map_err(|e| e.to_string())?;
    fs::write(docs.join("thumb.png"), b"\x89PNG\r\n\x1a\nfake").map_err(|e| e.to_string())?;

    let desktop_rejected = matches!(
        desktop_layout::authorize_folder_grant("g-bad".into(), &desktop, &desktop),
        Err(FolderProxyError::DesktopDirForbidden)
    );
    let traversal_rejected = matches!(
        desktop_layout::authorize_folder_grant(
            "g-esc".into(),
            &docs.join("..").join("Desktop"),
            &desktop
        ),
        Err(FolderProxyError::PathEscapeForbidden)
    );

    let mut grant = desktop_layout::authorize_folder_grant("g-docs".into(), &docs, &desktop)
        .map_err(|e| format!("{e:?}"))?;
    let list_ok = desktop_layout::read_folder_showcase(&mut grant, 3);
    let entry_escape_rejected = matches!(
        desktop_layout::resolve_folder_entry_readonly(&grant, "../Desktop"),
        Err(FolderProxyError::PathEscapeForbidden)
    );

    // Simulate disk unmount by moving directory aside -> Disconnected, zero entries/thumbs.
    fs::rename(&docs, &moved_away).map_err(|e| e.to_string())?;
    let list_unmounted = desktop_layout::read_folder_showcase(&mut grant, 3);
    fs::rename(&moved_away, &docs).map_err(|e| e.to_string())?;
    let list_remounted = desktop_layout::read_folder_showcase(&mut grant, 3);

    // Revoke authorization -> zero entries, zero old thumbnails visible.
    desktop_layout::revoke_folder_grant(&mut grant);
    let list_revoked = desktop_layout::read_folder_showcase(&mut grant, 3);

    // Reselect restores read-only access.
    desktop_layout::reselect_folder_grant(&mut grant, &docs, &desktop)
        .map_err(|e| format!("{e:?}"))?;
    let list_restored = desktop_layout::read_folder_showcase(&mut grant, 3);

    // App showcase dissolve restores all members without loss.
    let mut doc = DesktopLayoutDoc::default();
    let key = LayoutKey::new("u", 1, "1600x1000@1.00", "");
    let kstr = key.encode();
    doc.ensure_sheet(&key, None);
    let mut sess = EditSession::start(&doc, kstr.clone(), 12, 8);
    sess.create_app_showcase(
        "showcase:apps".into(),
        "Apps".into(),
        0,
        0,
        4,
        4,
        vec![
            "015-notes".into(),
            "011-calculator".into(),
            "012-clock".into(),
            "013-todo".into(),
        ],
    )
    .map_err(|e| format!("{e:?}"))?;
    let dissolve_preview = sess
        .preview_dissolve("showcase:apps")
        .map_err(|e| format!("{e:?}"))?;
    let dissolve_committed = sess
        .commit_dissolve("showcase:apps")
        .map_err(|e| format!("{e:?}"))?;

    // Verify zero mutation to original files.
    let root_bytes = fs::read(docs.join("report.txt")).map_err(|e| e.to_string())?;
    let nested_bytes = fs::read(sub.join("report.txt")).map_err(|e| e.to_string())?;

    Ok(json!({
        "desktop_rejected": desktop_rejected,
        "traversal_rejected": traversal_rejected,
        "entry_escape_rejected": entry_escape_rejected,
        "active_entries": list_ok.entries.iter().map(|e| e.rel_path.clone()).collect::<Vec<_>>(),
        "active_thumbnails": list_ok.thumbnails_visible,
        "unmounted_status": list_unmounted.status,
        "unmounted_entries": list_unmounted.entries.len(),
        "unmounted_thumbnails": list_unmounted.thumbnails_visible,
        "remounted_status": list_remounted.status,
        "revoked_status": list_revoked.status,
        "revoked_entries": list_revoked.entries.len(),
        "revoked_thumbnails": list_revoked.thumbnails_visible,
        "restored_status": list_restored.status,
        "restored_entries": list_restored.entries.len(),
        "dissolve_preview_placed": dissolve_preview.placed.len(),
        "dissolve_committed_placed": dissolve_committed.placed.len(),
        "dissolve_committed_staged": dissolve_committed.staged.len(),
        "files_unchanged": root_bytes == b"root-report-v1" && nested_bytes == b"nested-report-v1",
    }))
}

fn run_v04_migration(work_dir: &Path) -> Result<serde_json::Value, String> {
    // Also test explicit empty `shell.dashboard.enabled` vs missing key!
    let store = LayoutStore::new(work_dir.join("v04-layout.json"));
    let wp_a = "/wallpapers/A.png";
    let wp_b = "/wallpapers/B.png";
    let mut storage = BTreeMap::new();
    storage.insert(
        "shell.desktop.icons".into(),
        "015-notes,kanban,custom-tool,hidden-app,uninstalled-app".into(),
    );
    storage.insert("shell.desktop.hidden".into(), "hidden-app".into());
    storage.insert("shell.dock.pinned".into(), "015-notes,011-calculator".into());
    storage.insert(
        "shell.desktop.positions".into(),
        "015-notes=0:0,015-notes=3:1".into(),
    );
    storage.insert(
        desktop_layout::legacy_positions_storage_key(wp_a).unwrap(),
        "015-notes=4:2".into(),
    );
    storage.insert(
        desktop_layout::legacy_positions_storage_key(wp_b).unwrap(),
        "015-notes=1:3".into(),
    );
    storage.insert("shell.dashboard.enabled".into(), "012-clock,013-todo,025-sys-monitor,bad-span-app".into());
    storage.insert("shell.dashboard.span.012-clock".into(), "3".into());
    storage.insert("shell.dashboard.span.013-todo".into(), "1".into());
    storage.insert("shell.dashboard.span.025-sys-monitor".into(), "2".into());
    storage.insert("shell.dashboard.span.bad-span-app".into(), "invalid".into());

    let input = LegacyInputs {
        user: "zpm".into(),
        output_profile: "dual:1920x1200+1280x800".into(),
        cols: 12,
        rows: 8,
        wallpaper_slots: WallpaperSlots {
            dark: wp_a.into(),
            light: wp_b.into(),
            active: wp_a.into(),
            dark_theme: true,
        },
        storage: storage.clone(),
        installed_apps: BTreeSet::from([
            "015-notes".into(),
            "013-todo".into(),
            "012-clock".into(),
            "025-sys-monitor".into(),
            "custom-tool".into(),
        ]),
        widget_candidates: vec![
            LegacyWidgetCandidate {
                app_id: "012-clock".into(),
                title: "Clock".into(),
                tab: "main".into(),
                declared_span: Some(3),
                installed: true,
            },
            LegacyWidgetCandidate {
                app_id: "013-todo".into(),
                title: "Todo".into(),
                tab: "main".into(),
                declared_span: Some(2),
                installed: true,
            },
            LegacyWidgetCandidate {
                app_id: "025-sys-monitor".into(),
                title: "Monitor".into(),
                tab: "system".into(),
                declared_span: Some(2),
                installed: true,
            },
            LegacyWidgetCandidate {
                app_id: "bad-span-app".into(),
                title: "BadSpan".into(),
                tab: "main".into(),
                declared_span: None,
                installed: false,
            },
        ],
        keep_legacy_order: true,
    };

    let preview = desktop_layout::preview_legacy_migration(&input);
    let (doc1, first) = store
        .commit_legacy_migration_once(&input)
        .map_err(|e| format!("{e:?}"))?;
    let (doc2, second) = store
        .commit_legacy_migration_once(&input)
        .map_err(|e| format!("{e:?}"))?;

    // Check explicit empty `shell.dashboard.enabled = ""` vs missing key.
    let mut empty_storage = storage.clone();
    empty_storage.insert("shell.dashboard.enabled".into(), "".into());
    let empty_preview = desktop_layout::preview_legacy_migration(&LegacyInputs {
        storage: empty_storage,
        ..input.clone()
    });
    let empty_widget_count = empty_preview
        .candidate_doc
        .objects
        .values()
        .filter(|o| o.kind == ObjectKind::Widget)
        .count();

    let mut missing_storage = storage;
    missing_storage.remove("shell.dashboard.enabled");
    let missing_preview = desktop_layout::preview_legacy_migration(&LegacyInputs {
        storage: missing_storage,
        ..input.clone()
    });
    let missing_widget_count = missing_preview
        .candidate_doc
        .objects
        .values()
        .filter(|o| o.kind == ObjectKind::Widget)
        .count();

    // Edit wallpaper A sheet and verify wallpaper B sheet is completely untouched.
    let key_a = LayoutKey::new("zpm", 1, "dual:1920x1200+1280x800", wp_a).encode();
    let key_b = LayoutKey::new("zpm", 1, "dual:1920x1200+1280x800", wp_b).encode();
    let key_def = LayoutKey::new("zpm", 1, "dual:1920x1200+1280x800", "#151124").encode();
    let mut edited = doc2.clone();
    edited
        .sheets
        .get_mut(&key_a)
        .unwrap()
        .find_mut("shortcut:015-notes")
        .unwrap()
        .col = 7;
    let saved_edit = store
        .save_checked(&doc2, &edited, WriteFault::None)
        .map_err(|e| format!("{e:?}"))?;

    Ok(json!({
        "preview_items": preview.items.len(),
        "first_committed": first,
        "second_committed": second,
        "migration_count": doc2.migration_count,
        "dock_pinned": doc1.dock_pinned,
        "hidden_excluded": !doc1.objects.contains_key("shortcut:hidden-app"),
        "kanban_migrated": doc1.objects.contains_key("shortcut:013-todo"),
        "missing_app_placeholder": doc1.objects["shortcut:uninstalled-app"].config.missing_app,
        "span_clock": doc1.objects["widget:012-clock"].config.bounds.pref_w,
        "span_todo_from_1": doc1.objects["widget:013-todo"].config.bounds.pref_w,
        "span_monitor_from_2": doc1.objects["widget:025-sys-monitor"].config.bounds.pref_w,
        "span_invalid_fallback": doc1.objects["widget:bad-span-app"].config.bounds.pref_w,
        "empty_enabled_widget_count": empty_widget_count,
        "missing_enabled_widget_count": missing_widget_count,
        "default_notes_pos": [
            doc1.sheets[&key_def].find("shortcut:015-notes").unwrap().col,
            doc1.sheets[&key_def].find("shortcut:015-notes").unwrap().row
        ],
        "wp_a_notes_pos_after_edit": [
            saved_edit.sheets[&key_a].find("shortcut:015-notes").unwrap().col,
            saved_edit.sheets[&key_a].find("shortcut:015-notes").unwrap().row
        ],
        "wp_b_notes_pos_preserved": [
            saved_edit.sheets[&key_b].find("shortcut:015-notes").unwrap().col,
            saved_edit.sheets[&key_b].find("shortcut:015-notes").unwrap().row
        ],
    }))
}

fn run_v05_persistence(work_dir: &Path) -> Result<serde_json::Value, String> {
    let layout_path = work_dir.join("v05-layout.json");
    let store = LayoutStore::new(layout_path.clone());
    let mut base = DesktopLayoutDoc::default();
    let k1 = LayoutKey::new("u", 1, "main", "");
    let k2 = LayoutKey::new("u", 2, "main", "");
    base.ensure_sheet(&k1, None).placements.push(Placement {
        object_id: "shortcut:a".into(),
        col: 0,
        row: 0,
        w: 1,
        h: 1,
        locked: false,
        collapsed: false,
    });
    base.ensure_sheet(&k2, None).placements.push(Placement {
        object_id: "shortcut:b".into(),
        col: 1,
        row: 0,
        w: 1,
        h: 1,
        locked: false,
        collapsed: false,
    });
    let r1 = store
        .save_checked(&base, &base, WriteFault::None)
        .map_err(|e| format!("{e:?}"))?;

    // Unrelated key concurrent write merges cleanly.
    let mut w1 = r1.clone();
    w1.sheets.get_mut(&k1.encode()).unwrap().placements[0].col = 3;
    let r2 = store
        .save_checked(&r1, &w1, WriteFault::None)
        .map_err(|e| format!("{e:?}"))?;

    let mut w2 = r1.clone();
    w2.sheets.get_mut(&k2.encode()).unwrap().placements[0].col = 4;
    let r3 = store
        .save_checked(&r1, &w2, WriteFault::None)
        .map_err(|e| format!("{e:?}"))?;

    // Same-revision conflict on same key rejected without overwriting.
    let mut w3 = r1.clone();
    w3.sheets.get_mut(&k1.encode()).unwrap().placements[0].col = 9;
    let conflict_err = store.save_checked(&r1, &w3, WriteFault::None);
    let conflict_rejected = matches!(
        conflict_err,
        Err(PersistError::RevisionConflict {
            expected: 1,
            actual: 3
        })
    );

    // Simulated power-cut before rename preserves exact file bytes.
    let before_cut = fs::read(&layout_path).map_err(|e| e.to_string())?;
    let mut w4 = r3.clone();
    w4.single_click_open = true;
    let power_cut_rejected = matches!(
        store.save_checked(&r3, &w4, WriteFault::FailBeforeRename),
        Err(PersistError::SimulatedPowerCutBeforeRename)
    );
    let after_cut = fs::read(&layout_path).map_err(|e| e.to_string())?;

    // Read-only directory write fails cleanly without mutating existing file.
    #[cfg(unix)]
    let readonly_rejected = {
        use std::os::unix::fs::PermissionsExt;
        let ro_dir = work_dir.join("ro-dir");
        fs::create_dir_all(&ro_dir).map_err(|e| e.to_string())?;
        let ro_file = ro_dir.join("layout.json");
        let ro_store = LayoutStore::new(ro_file.clone());
        let ro_r1 = ro_store
            .save_checked(&base, &base, WriteFault::None)
            .map_err(|e| format!("{e:?}"))?;
        let orig = fs::read(&ro_file).map_err(|e| e.to_string())?;
        fs::set_permissions(&ro_dir, fs::Permissions::from_mode(0o555))
            .map_err(|e| e.to_string())?;
        let mut ro_next = ro_r1.clone();
        ro_next.single_click_open = true;
        let res = ro_store.save_checked(&ro_r1, &ro_next, WriteFault::None);
        fs::set_permissions(&ro_dir, fs::Permissions::from_mode(0o755))
            .map_err(|e| e.to_string())?;
        let after = fs::read(&ro_file).map_err(|e| e.to_string())?;
        res.is_err() && orig == after
    };
    #[cfg(not(unix))]
    let readonly_rejected = true;

    // Corrupt primary file -> quarantines to .corrupt.bak and recovers .bak.
    fs::write(&layout_path, b"{\"schema_version\": 2, \"corrupt").map_err(|e| e.to_string())?;
    let (recovered_from_bak, recovered_rev, corrupt_bak_exists) = match store.load_or_recover() {
        LoadOutcome::RecoveredFromBackup {
            doc,
            corrupt_backup,
            ..
        } => (true, doc.revision, corrupt_backup.is_file()),
        _ => (false, 0, false),
    };

    // Corrupt both primary and backup -> falls back to legacy read path.
    fs::write(store.backup_path(), b"bad-bak").map_err(|e| e.to_string())?;
    let fallback_legacy = matches!(store.load_or_recover(), LoadOutcome::FallbackLegacy { .. });

    Ok(json!({
        "disjoint_merge_rev": r3.revision,
        "disjoint_k1_col": r3.sheets[&k1.encode()].placements[0].col,
        "disjoint_k2_col": r3.sheets[&k2.encode()].placements[0].col,
        "r2_rev": r2.revision,
        "conflict_rejected": conflict_rejected,
        "power_cut_rejected": power_cut_rejected,
        "power_cut_bytes_exact": before_cut == after_cut,
        "readonly_rejected": readonly_rejected,
        "recovered_from_bak": recovered_from_bak,
        "recovered_rev": recovered_rev,
        "corrupt_bak_exists": corrupt_bak_exists,
        "fallback_legacy": fallback_legacy,
    }))
}

/// Helper invoked in parallel processes by `test_desktop_ux_02.py` to test true
/// cross-process lock serialization & unrelated-key merge.
fn run_concurrent_worker(args: &[String]) -> Result<serde_json::Value, String> {
    let layout_file = PathBuf::from(
        flag_value(args, "--layout-file").ok_or("--layout-file required")?,
    );
    let ws_id: usize = flag_value(args, "--ws")
        .ok_or("--ws required")?
        .parse()
        .map_err(|_| "invalid --ws")?;
    let target_col: usize = flag_value(args, "--col")
        .ok_or("--col required")?
        .parse()
        .map_err(|_| "invalid --col")?;
    let store = LayoutStore::new(layout_file);
    let base = match store.load_or_recover() {
        LoadOutcome::Loaded(d) => d,
        other => return Err(format!("expected loaded doc, got {other:?}")),
    };
    let key = LayoutKey::new("u", ws_id, "main", "").encode();
    let mut cand = base.clone();
    if let Some(sheet) = cand.sheets.get_mut(&key) {
        if let Some(p) = sheet.placements.first_mut() {
            p.col = target_col;
        }
    }
    let saved = store
        .save_checked(&base, &cand, WriteFault::None)
        .map_err(|e| format!("{e:?}"))?;
    Ok(json!({
        "ws": ws_id,
        "col": target_col,
        "revision": saved.revision,
    }))
}
