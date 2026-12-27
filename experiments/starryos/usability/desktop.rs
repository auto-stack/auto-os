//! PLAN-145. The private offline build appends the pinned run_desktop_shell
//! implementation from the same UI revision as the compiled shell-pack.
use auto_host_runtime::host_runtime::storage::{storage_host_publish, storage_host_read};
use auto_ui_runtime::ui::{
    app_registry::{scan_apps, ScanOptions},
    iced::{run_desktop_with_options, DesktopOptions},
};
use std::{env, fs, path::PathBuf, process::Command, sync::Arc};

const SW: &str = "/run/current-system/sw";
const D06_TOOL: &str = "/run/current-system/sw/libexec/autoos/tools-checked-av/bin/auto-ui-tool";
const APPS: [&str; 6] = ["launcher", "notes", "explorer", "term", "config", "counter"];
const ICONS: &str = "shell.desktop.icons";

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
fn installed_command(app: &str, menu: &str, size: &str) -> Result<Command, String> {
    let mode = render_mode(app)?;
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
    cmd.args(args)
        .env("AUTO_UI_TOOL_BIN", D06_TOOL)
        .env("AUTO_OS_RQHOST_LAUNCHER", D06_TOOL)
        .env("LAUNCHER_APP_DIR", format!("{SW}/share/applications"))
        .env("AUTO_VM_WINDOW", size)
        // The ELF supplies its own pac title. Never pass the desktop's title.
        .env_remove("AUTO_VM_TITLE")
        .env_remove("AUTO_UI_IN_DESKTOP");
    Ok(cmd)
}

fn dispatch(app: &str, size: &str) -> Result<Command, String> {
    let mode = render_mode(app)?;
    let path = format!("{SW}/share/applications/autonix-{app}-{mode}.desktop");
    let menu = fs::read_to_string(&path).map_err(|e| format!("{path}: {e}"))?;
    installed_command(app, &menu, size)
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
    let size = env::var("K03B_APP_WINDOW").unwrap_or_else(|_| "800x540".into());
    window_size(&size)?;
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
    eprintln!(
        "[k03b] desktop pid={} icons={icons} app_window={size}",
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
