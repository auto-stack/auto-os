#[cfg(test)]
mod tests {
    use super::*;

    fn fixture(name: &str) -> String {
        let root = env::var_os("K03B_TEST_MENUS").expect("prepare D06 r05 menus first");
        fs::read_to_string(PathBuf::from(root).join(name)).expect("read frozen menu")
    }

    #[test]
    fn frozen_dispatch() {
        for (app, mode) in [
            ("launcher", "rq"),
            ("notes", "independent"),
            ("explorer", "independent"),
            ("term", "independent"),
            ("config", "independent"),
            ("counter", "independent"),
        ] {
            let menu = fixture(&format!("autonix-{app}-{mode}.desktop"));
            let cmd = installed_command(app, mode, &menu, "800x540").unwrap();
            assert_eq!(cmd.get_program(), "/run/current-system/sw/bin/ui-desktop");
            let mut words = vec![cmd.get_program()];
            words.extend(cmd.get_args());
            let line = words
                .into_iter()
                .map(|w| w.to_str().unwrap())
                .collect::<Vec<_>>()
                .join(" ");
            assert!(menu.lines().any(|row| row == format!("Exec={line}")));
            let vars: std::collections::HashMap<_, _> = cmd.get_envs().collect();
            for key in ["AUTO_UI_TOOL_BIN", "AUTO_OS_RQHOST_LAUNCHER"] {
                assert_eq!(
                    vars[std::ffi::OsStr::new(key)],
                    Some(std::ffi::OsStr::new(D06_TOOL))
                );
            }
            assert_eq!(vars[std::ffi::OsStr::new("AUTO_VM_TITLE")], None);
            assert_eq!(vars[std::ffi::OsStr::new("AUTO_VM_STORAGE_FILE")], None);
            assert_eq!(
                vars[std::ffi::OsStr::new("LAUNCHER_APP_DIR")],
                Some(std::ffi::OsStr::new(if app == "launcher" {
                    SESSION_MENUS
                } else {
                    D06_MENUS
                }))
            );
            assert_eq!(
                vars[std::ffi::OsStr::new("AUTO_VM_WINDOW")],
                Some(std::ffi::OsStr::new("800x540"))
            );
        }
    }

    #[test]
    fn reject_bad_ids_before_lookup() {
        for id in [
            "",
            "028-launcher",
            "../notes",
            "notes ",
            "unknown",
            "launcher\n",
        ] {
            assert!(dispatch(id, "800x540")
                .unwrap_err()
                .starts_with("not a D06"));
        }
    }

    #[test]
    fn reject_changed_menu() {
        let original = fixture("autonix-launcher-rq.desktop");
        for bad in [
            fixture("autonix-launcher-independent.desktop"),
            original.replace("ui-desktop", "another-tool"),
            original.replace("X-AutoOS-AppId=launcher", "X-AutoOS-AppId=notes"),
            original.replace("--packages-root", "--extra --packages-root"),
            format!("{original}Exec=duplicate\n"),
        ] {
            assert!(installed_command("launcher", "rq", &bad, "800x540")
                .unwrap_err()
                .contains("mismatch"));
        }
    }

    #[test]
    fn launcher_reexec() {
        let original = PathBuf::from(env::var_os("K03B_TEST_MENUS").unwrap());
        for app in APPS {
            let raw = fixture(&format!("autonix-{app}-independent.desktop"));
            let args: Vec<String> = raw
                .lines()
                .find(|s| s.starts_with("Exec="))
                .unwrap()
                .split(' ')
                .skip(1)
                .map(String::from)
                .collect();
            let cmd = launcher_child(&args, &original).unwrap();
            assert_eq!(cmd.get_program(), "/run/current-system/sw/bin/ui-desktop");
            assert!(cmd.get_args().eq(args.iter().map(std::ffi::OsStr::new)));
            for key in ["AUTO_VM_STORAGE_FILE", "AUTO_VM_TITLE"] {
                assert!(cmd
                    .get_envs()
                    .any(|(name, value)| name == key && value.is_none()));
            }
            for index in 0..args.len() {
                let mut changed = args.clone();
                changed[index].push('!');
                assert!(launcher_child(&changed, &original).is_err());
            }
            let mut extra = args.clone();
            extra.push("--verify-only".into());
            assert!(launcher_child(&extra, &original).is_err());
            assert!(launcher_child(&args[..7], &original).is_err());
        }
    }

    #[test]
    fn check_launcher_catalog() {
        let original = PathBuf::from(env::var_os("K03B_TEST_MENUS").unwrap());
        let session = env::temp_dir().join(format!("k03b-test-menus-{}", std::process::id()));
        fs::create_dir(&session).unwrap();
        for app in APPS {
            let name = format!("autonix-{app}-independent.desktop");
            let projected = fixture(&name).replace(
                "/run/current-system/sw/bin/ui-desktop",
                "/opt/k03b/k03b-desktop",
            );
            fs::write(session.join(name), projected).unwrap();
        }
        check_catalog(&original, &session).unwrap();
        let extra = session.join("unlisted.desktop");
        fs::write(&extra, "").unwrap();
        assert!(check_catalog(&original, &session).is_err());
        fs::remove_file(&extra).unwrap();
        fs::write(
            session.join("autonix-notes-independent.desktop"),
            fixture("autonix-notes-independent.desktop"),
        )
        .unwrap();
        assert!(check_catalog(&original, &session).is_err());
        for app in APPS {
            fs::remove_file(session.join(format!("autonix-{app}-independent.desktop"))).unwrap();
        }
        fs::remove_dir(session).unwrap();
    }

    #[test]
    fn default_icons_avoid_taskbar() {
        assert_eq!(
            initial_positions(None, false),
            Some("config=1:0,counter=1:1")
        );
        assert_eq!(
            initial_positions(None, true),
            Some("launcher=0:7,notes=0:8,explorer=0:9,term=0:10,config=1:7,counter=1:8")
        );
        assert_eq!(
            R01_TOP_LAYOUT,
            "launcher=0:1,notes=0:2,explorer=0:3,term=0:4,config=1:1,counter=1:2"
        );
        for (top, layout, previous) in [
            (true, TOP_LAYOUT, BOTTOM_LAYOUT),
            (false, BOTTOM_LAYOUT, TOP_LAYOUT),
        ] {
            assert_eq!(initial_positions(Some("  "), top), Some(layout));
            assert_eq!(initial_positions(Some(previous), top), Some(layout));
            assert_eq!(initial_positions(Some(R01_TOP_LAYOUT), top), Some(layout));
            assert_eq!(initial_positions(Some(layout), top), None);
            assert_eq!(initial_positions(Some("counter=2:3,config=1:2"), top), None);
            let custom = R01_TOP_LAYOUT.replace("counter=1:2", "counter=1:3");
            assert_eq!(initial_positions(Some(&custom), top), None);
        }
    }

    #[test]
    fn top_icons_clear_rendered_dock() {
        use auto_ui_runtime::ui::{
            desktop_protocol::message::DrawOp,
            shell_projection::{DesktopCellEntry, DesktopSurfaceSnapshot},
        };

        let mut bar = shell_pack::mount_face("shell", 1250.0, 760.0).unwrap();
        bar.write_scalar("__dock_position", "top");
        bar.write_scalar("__dock_border", "border-b");
        bar.write_scalar("__dock_enabled", "1");
        let frame = bar.render_frame().unwrap();
        let bottom = frame
            .ops
            .iter()
            .filter_map(|op| match op {
                DrawOp::Quad { rect, .. } | DrawOp::QuadR { rect, .. } => Some(rect.y + rect.h),
                _ => None,
            })
            .fold(0.0, f32::max);
        assert!((50.0..80.0).contains(&bottom), "top Dock ends at {bottom}");

        for (layout, expected_overlap) in [
            (R01_TOP_LAYOUT, &["launcher", "config"][..]),
            (TOP_LAYOUT, &[]),
        ] {
            // The pinned desktop host emits explicit cells in row-major order,
            // padded to each occupied slot with empty cells (eight columns).
            let mut snap = DesktopSurfaceSnapshot::default();
            for item in layout.split(',') {
                let (id, pos) = item.split_once('=').unwrap();
                let (col, row) = pos.split_once(':').unwrap();
                let (c, r) = (col.parse::<usize>().unwrap(), row.parse::<usize>().unwrap());
                let index = r * 8 + c;
                while snap.cells.len() <= index {
                    let n = snap.cells.len();
                    snap.cells.push(DesktopCellEntry {
                        spacer: true,
                        c: n % 8,
                        r: n / 8,
                        ..Default::default()
                    });
                }
                snap.cells[index] = DesktopCellEntry {
                    id: id.into(),
                    label: id.into(),
                    icon: format!("iconfile:{id}"),
                    full: true,
                    c,
                    r,
                    ..Default::default()
                };
            }
            let mut desktop = shell_pack::mount_face("desktop", 1250.0, 760.0).unwrap();
            desktop.apply_writes(snap.interpreted_writes());
            let frame = desktop.render_frame().unwrap();
            let hits = desktop.hit_rects();
            let mut overlap = Vec::new();
            for id in APPS {
                let icon = format!("iconfile:{id}");
                let image = frame
                    .ops
                    .iter()
                    .find_map(|op| match op {
                        DrawOp::Image { rect, src, .. } if src == &icon => Some(rect),
                        _ => None,
                    })
                    .unwrap_or_else(|| panic!("missing image for {id}"));
                // Each icon registers click and double-click on its own area.
                let areas: Vec<_> = hits
                    .iter()
                    .filter(|h| {
                        h.x == image.x && h.y == image.y && h.w >= image.w && h.h >= image.h
                    })
                    .collect();
                assert_eq!(areas.len(), 2, "{id} at {image:?}");
                assert!(
                    areas.iter().all(|h| h.y + h.h <= 760.0 - 56.0),
                    "clipped {id}: {areas:?}"
                );
                eprintln!(
                    "cells={} dock_bottom={bottom} {id}={image:?}",
                    snap.cells.len()
                );
                if image.y < bottom {
                    overlap.push(id);
                }
            }
            assert_eq!(overlap, expected_overlap, "{layout}");
        }
    }

    #[test]
    fn cold_boot_dock() {
        // Use fresh processes for the host and Shell: storage caches the
        // first read per key, and the compiled face reads only at mount.
        if let Ok(phase) = env::var("K03B_TEST_DOCK_PHASE") {
            let expected = env::var("K03B_TEST_DOCK_EXPECT").unwrap();
            if phase == "host" {
                assert_eq!(project_dock().unwrap(), expected);
                return;
            }
            assert_eq!(phase, "shell");
            let top = expected == "top";
            let layout = if top { TOP_LAYOUT } else { BOTTOM_LAYOUT };
            assert_eq!(storage_host_read(POSITIONS).as_deref(), Some(layout));
            let mut shell = shell_pack::mount_face("shell", 1250.0, 760.0).unwrap();
            assert_eq!(shell.read_state_str("__dock_position").unwrap(), expected);
            assert_eq!(
                shell.read_state_str("__dock_border").unwrap(),
                if top { "border-b" } else { "border-t" }
            );
            shell.render_frame().unwrap();
            let hits = shell.hit_rects();
            assert!(!hits.is_empty());
            for r in hits {
                let y = r.y + r.h * 0.5;
                assert!(
                    if top { y < 80.0 } else { y > 680.0 },
                    "{expected} hit y={y}"
                );
            }
            return;
        }

        let dir = env::temp_dir().join(format!("k03b-test-dock-{}", std::process::id()));
        fs::create_dir(&dir).unwrap();
        let path = dir.join("config.at");
        for (value, expected) in [
            (None, "bottom"),
            (Some("top"), "top"),
            (Some("bottom"), "bottom"),
            (Some("top"), "top"),
            (None, "bottom"),
            (Some("invalid"), "bottom"),
        ] {
            let config = value.map(|v| format!("desktop {{\n    dock_position : \"{v}\"\n}}\n"));
            if let Some(src) = &config {
                fs::write(&path, src).unwrap();
            } else if path.exists() {
                fs::remove_file(&path).unwrap();
            }
            for phase in ["host", "shell"] {
                let out = Command::new(env::current_exe().unwrap())
                    .args(["--exact", "tests::cold_boot_dock"])
                    .env("K03B_TEST_DOCK_PHASE", phase)
                    .env("K03B_TEST_DOCK_EXPECT", expected)
                    .env("AUTOOS_DESKTOP_CONFIG", &path)
                    .env("AUTO_VM_STORAGE_FILE", dir.join("desktop.json"))
                    .output()
                    .unwrap();
                assert!(
                    out.status.success()
                        && String::from_utf8_lossy(&out.stdout).contains("1 passed"),
                    "{phase} {value:?}: {out:?}"
                );
            }
            assert_eq!(fs::read_to_string(&path).ok(), config);
        }
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn keep_user_order_for_installed_icons() {
        let apps = ["launcher", "notes", "term"];
        assert_eq!(icon_order("", &apps), "launcher,notes,term");
        assert_eq!(
            icon_order("notes,stale,notes,launcher", &apps),
            "notes,launcher,term"
        );
    }

    #[test]
    fn app_geometry() {
        assert_eq!(window_size("800x540").unwrap(), "800x540");
        for value in ["", "x", "199x540", "7681x400", "800x4321", "800x600x2"] {
            assert!(window_size(value).is_err());
        }
    }
}
