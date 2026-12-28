//! PLAN-145. The private offline build appends the pinned run_desktop_shell
//! implementation from the same UI revision as the compiled shell-pack.
use auto_host_runtime::host_runtime::storage::{
    storage_host_publish, storage_host_read, storage_raw_remove,
};
use auto_ui_runtime::ui::{
    app_registry::{scan_apps, ScanOptions},
    desktop_config::{desktop_config_path, parse_config},
    iced::{run_desktop_with_options, DesktopOptions},
};
use std::{
    env, fs,
    os::unix::process::CommandExt,
    path::{Path, PathBuf},
    process::Command,
    sync::Arc,
};

const SW: &str = "/run/current-system/sw";
const D06_TOOL: &str = "/run/current-system/sw/libexec/autoos/tools-checked-av/bin/auto-ui-tool";
const D06_MENUS: &str = "/run/current-system/sw/share/applications";
const SESSION_MENUS: &str = "/opt/k03b/launcher-menu";
const APPS: [&str; 6] = ["launcher", "notes", "explorer", "term", "config", "counter"];
const ICONS: &str = "shell.desktop.icons";
const POSITIONS: &str = "shell.desktop.positions";
const DOCK_POSITION: &str = "shell.dock.position";
const BOTTOM_LAYOUT: &str = "config=1:0,counter=1:1";
const R01_TOP_LAYOUT: &str = "launcher=0:1,notes=0:2,explorer=0:3,term=0:4,config=1:1,counter=1:2";
// auto-ui 9263a5d measures empty Column cells at zero height. Seven gaps
// of 8 px reserve the 56 px Dock. Recheck the rendered grid on any pin change.
const TOP_LAYOUT: &str = "launcher=0:7,notes=0:8,explorer=0:9,term=0:10,config=1:7,counter=1:8";

fn render_mode(app: &str) -> Result<&'static str, String> {
    match app {
        "launcher" => Ok("rq"),
        id if APPS.contains(&id) => Ok("independent"),
        _ => Err(format!("not a D06 application: {app:?}")),
    }
}

// Menu text is evidence, never input to a shell or an argument parser.
// Verify the exact frozen entry, then let the original installer check
// release, package and ELF identities again at launch time.
fn verified_command(app: &str, mode: &str, menu: &str) -> Result<Command, String> {
    if render_mode(app)? != mode && mode != "independent" {
        return Err(format!("unavailable render mode {app}/{mode}"));
    }
    let exe = format!("{SW}/bin/ui-desktop");
    let root = format!("{SW}/share/autoos/packages");
    let release = format!("{SW}/share/autoos/releases/{app}.release.json");
    let args = [
        "--launch-installed",
        app,
        "--render-mode",
        mode,
        "--packages-root",
        &root,
        "--release-manifest",
        &release,
    ];
    let expected = format!(
        "[Desktop Entry]\nType=Application\nVersion=1.0\nName={app}\nExec={exe} {}\n\
         Terminal=false\nX-AutoOS-AppId={app}\nX-AutoOS-Engine=a2r\nX-AutoOS-RenderMode={mode}\n",
        args.join(" ")
    );
    if menu != expected {
        return Err(format!("D06 menu mismatch for {app}/{mode}"));
    }
    let mut cmd = Command::new(exe);
    cmd.args(args);
    Ok(cmd)
}

fn installed_command(app: &str, mode: &str, menu: &str, size: &str) -> Result<Command, String> {
    let mut cmd = verified_command(app, mode, menu)?;
    cmd.env("AUTO_UI_TOOL_BIN", D06_TOOL)
        .env("AUTO_OS_RQHOST_LAUNCHER", D06_TOOL)
        .env(
            "LAUNCHER_APP_DIR",
            if app == "launcher" {
                SESSION_MENUS
            } else {
                D06_MENUS
            },
        )
        .env("AUTO_VM_WINDOW", size)
        // The ELF supplies its own pac title. Never pass the desktop's title.
        .env_remove("AUTO_VM_TITLE")
        .env_remove("AUTO_VM_STORAGE_FILE")
        .env_remove("AUTO_UI_IN_DESKTOP");
    Ok(cmd)
}

fn read_menu(dir: &Path, app: &str, mode: &str) -> Result<String, String> {
    let path = dir.join(format!("autonix-{app}-{mode}.desktop"));
    fs::read_to_string(&path).map_err(|e| format!("{}: {e}", path.display()))
}

// A separate read-only catalog redirects only argv[0]. No package, release,
// original menu or application binary is modified.
fn check_catalog(original: &Path, session: &Path) -> Result<(), String> {
    let files = fs::read_dir(session).map_err(|e| format!("{}: {e}", session.display()))?;
    if files.count() != APPS.len() {
        return Err("expected exactly the six session menus".into());
    }
    for id in APPS {
        let menu = read_menu(original, id, "independent")?;
        verified_command(id, "independent", &menu)?;
        let expected = menu.replacen(
            "Exec=/run/current-system/sw/bin/ui-desktop ",
            "Exec=/opt/k03b/k03b-desktop ",
            1,
        );
        if read_menu(session, id, "independent")? != expected {
            return Err(format!("session menu mismatch for {id}"));
        }
    }
    Ok(())
}

fn dispatch(app: &str, size: &str) -> Result<Command, String> {
    let mode = render_mode(app)?;
    let original = Path::new(D06_MENUS);
    if app == "launcher" {
        check_catalog(original, Path::new(SESSION_MENUS))?;
    }
    let menu = read_menu(original, app, mode)?;
    installed_command(app, mode, &menu, size)
}

// Launcher sets its own AUTO_VM_TITLE before spawning. Remove it at that
// second boundary and exec the unmodified D06 verifier, retaining the PID.
fn launcher_child(args: &[String], original: &Path) -> Result<Command, String> {
    let app = args.get(1).ok_or("missing application id")?;
    render_mode(app)?;
    let menu = read_menu(original, app, "independent")?;
    let cmd = installed_command(app, "independent", &menu, &app_size()?)?;
    if !cmd.get_args().eq(args.iter().map(std::ffi::OsStr::new)) {
        return Err(format!("unexpected installed arguments for {app}"));
    }
    Ok(cmd)
}

fn window_size(size: &str) -> Result<&str, String> {
    let valid = |s: &str, max| s.parse::<u16>().is_ok_and(|n| (200..=max).contains(&n));
    if size
        .split_once('x')
        .is_some_and(|(w, h)| valid(w, 7680) && valid(h, 4320))
    {
        Ok(size)
    } else {
        Err(format!("invalid K03B_APP_WINDOW: {size:?}"))
    }
}

fn app_size() -> Result<String, String> {
    let size = env::var("K03B_APP_WINDOW").unwrap_or_else(|_| "800x540".into());
    window_size(&size)?;
    Ok(size)
}

fn initial_positions(prior: Option<&str>, top: bool) -> Option<&'static str> {
    let prior = prior.unwrap_or_default();
    let layout = if top { TOP_LAYOUT } else { BOTTOM_LAYOUT };
    // Only switch layouts we seeded. Unpositioned icons fill row zero first,
    // so the top variant must explicitly place all six shortcuts.
    let seeded = matches!(prior, BOTTOM_LAYOUT | R01_TOP_LAYOUT | TOP_LAYOUT);
    (prior != layout && (prior.trim().is_empty() || seeded)).then_some(layout)
}

fn project_dock() -> Result<&'static str, String> {
    let path = desktop_config_path().ok_or("missing desktop configuration path")?;
    let top = match fs::read_to_string(&path) {
        Ok(src) => parse_config(&src).dock_position == "top",
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => false,
        Err(e) => return Err(format!("{}: {e}", path.display())),
    };
    // The frozen Shell reads this key once, in a separate process. Absence
    // means bottom. Clear stale overrides so the host cannot migrate one back
    // into a deleted config.at when it boots.
    let prior = storage_host_read(DOCK_POSITION);
    if top && prior.as_deref() != Some("top") {
        storage_host_publish(DOCK_POSITION, "top".into());
    } else if !top && prior.is_some() {
        storage_raw_remove(DOCK_POSITION);
    }
    if let Some(layout) = initial_positions(storage_host_read(POSITIONS).as_deref(), top) {
        storage_host_publish(POSITIONS, layout.into());
    }
    Ok(if top { "top" } else { "bottom" })
}

fn icon_order(prior: &str, available: &[&str]) -> String {
    let mut order = Vec::new();
    for id in prior.split(',').chain(available.iter().copied()) {
        if available.contains(&id) && !order.contains(&id) {
            order.push(id);
        }
    }
    order.join(",")
}

fn desktop() -> Result<(), String> {
    let apps =
        PathBuf::from(env::var_os("AUTO_OS_ROOT").ok_or("missing AUTO_OS_ROOT")?).join("apps");
    let size = app_size()?;
    if env::var_os("AUTO_VM_STORAGE_FILE").is_none() {
        let config =
            PathBuf::from(env::var_os("XDG_CONFIG_HOME").ok_or("missing XDG_CONFIG_HOME")?);
        env::set_var("AUTO_VM_STORAGE_FILE", config.join("k03b-desktop.json"));
    }
    env::set_var(
        "AUTO_UI_TOOL_BIN",
        env::current_exe().map_err(|e| e.to_string())?,
    );
    env::set_var("AUTO_UI_IN_DESKTOP", "1");
    env::set_var("AUTO_DESKTOP_RQHOST", "0");
    auto_host_runtime::set_ui_host_install_hook(auto_ui_runtime::install_ui_host_capabilities);
    auto_ui_runtime::install_ui_host_capabilities();
    auto_ui_runtime::ui::syslog::install_host_logger();

    let registry = scan_apps(&apps, &ScanOptions::default());
    let mut installed = Vec::new();
    for id in APPS {
        if registry.iter().any(|e| e.id == id) {
            dispatch(id, &size)?;
            installed.push(id);
        }
    }
    if !installed.contains(&"launcher") {
        return Err(format!("missing registered launcher in {}", apps.display()));
    }
    let prior = storage_host_read(ICONS).unwrap_or_default();
    let icons = icon_order(&prior, &installed);
    if prior != icons {
        storage_host_publish(ICONS, icons.clone());
    }
    let dock = project_dock()?;
    eprintln!(
        "[k03b] desktop pid={} icons={icons} app_window={size} dock={dock}",
        std::process::id()
    );
    let opts = DesktopOptions {
        native_windows: true,
        apps_dir: Some(apps),
        ace_launcher: Some(Arc::new(move |req| {
            let app = req.app.as_str();
            if !installed.contains(&app) || req.entry.is_none() {
                return Err(format!("not registered in this session: {app:?}"));
            }
            let cmd = dispatch(app, &size)?;
            eprintln!("[k03b] dispatch app={app} mode={}", render_mode(app)?);
            Ok(cmd)
        })),
        ..Default::default()
    };
    run_desktop_with_options(opts)
        .map(|_| ())
        .map_err(|e| e.to_string())
}

fn main() -> Result<(), String> {
    let args: Vec<_> = env::args().skip(1).collect();
    match args.as_slice() {
        [] => desktop(),
        [flag, ..] if flag == "--launch-installed" => {
            let mut cmd = launcher_child(&args, Path::new(D06_MENUS))?;
            eprintln!(
                "[k03b] launcher child app={} exec_pid={}",
                args[1],
                std::process::id()
            );
            Err(format!("D06 exec failed: {}", cmd.exec()))
        }
        [flag, broker] if flag == "--internal-desktop-shell" => {
            let pipe = broker
                .strip_prefix("--autodesk-broker=")
                .filter(|s| !s.is_empty())
                .ok_or("missing Shell broker")?;
            run_desktop_shell(pipe)
        }
        _ => Err("expected desktop startup or compiled Shell invocation".into()),
    }
}
