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
        assert_eq!(initial_positions(None), Some("config=1:0,counter=1:1"));
        assert_eq!(initial_positions(Some("  ")), initial_positions(None));
        assert_eq!(initial_positions(Some("counter=2:3,config=1:2")), None);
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
