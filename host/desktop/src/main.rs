//! AutoOS 桌面宿主入口（PLAN-876 T-02，自 auto-lang `examples/ui_desktop.rs` 迁入）。
//!
//! 形态：一个 OS 窗口承载多 App 虚拟窗口（拖拽/缩放/聚焦/× 关闭）+ 全屏桌面
//! shell（任务栏/热键/注册表启动）。渲染/会话/投影由 `auto-ui-runtime` 提供，
//! 本 crate 只做 **AutoOS 产品装配**：注册表目录、storage 政策、rqhost 装配、
//! boot 自检与足迹桩。
//!
//! 运行：
//! ```text
//! cd D:/autostack/auto-os            # apps 兄弟探测依赖 CWD
//! cargo run -p os-desktop -- --apps-dir apps
//! ```
//! 全屏：追加 `--fullscreen`。
//! Linux 默认原生窗，`--shared-windows` 或 `AUTO_DESKTOP_SHARED_WINDOWS=1`
//! 使用桌面内的 Broker 和 RQ 窗口。独立 rqhost 的开关不选择窗口模式。
//! 兼容 env：`AUTO_OS_ROOT`（apps 缺省根）、`AUTO_VM_STORAGE_FILE`（已设不覆盖）、
//! `AUTO_DESKTOP_RQHOST=1`（孵化合成器 daemon）、`AUTO_DESKTOP_HOLE=1`（真洞）。

use auto_ui_runtime::ui::iced::{
    run_desktop_fullscreen, run_desktop_with_options, DesktopOptions,
};
use std::path::PathBuf;

mod ace_host;
mod ace_min;
pub mod acs;
pub mod acs_ape_sample;
pub mod acs_brick_migration;
pub mod acs_clipboard;
pub mod acs_discovery;
pub mod acs_fileshare;
pub mod acs_install;
pub mod acs_lens;
pub mod acs_lens_app;
pub mod acs_lens_handoff;
pub mod acs_lens_image;
pub mod acs_lookup;
pub mod acs_media_print;
pub mod acs_notifications;
pub mod acs_screenshot;
pub mod acs_search_ai;
pub mod acs_settings;
pub mod acs_stickers;
pub mod acs_syslog;
pub mod acs_text_surface;
pub mod desktop_layout;
pub mod desktop_notifications;
pub mod desktop_ux04;
pub mod desktop_widgets;
pub mod session_policy;
pub mod shell_variant;
mod entry_migration;
mod health;
mod linux_pkg;
mod native_backends;
mod private_rqhost;

/// apps 目录缺省解析序：`AUTO_OS_ROOT/apps` → `CWD/apps` → 仓根（编译期锚）。
///
/// 与旧 example 的差别：旧缺省指向框架仓 `examples/ui`（教学 demo 集），
/// 迁入 auto-os 后缺省必须是**本仓 apps**（AutoOS 产品集）。
fn resolve_apps_dir() -> (PathBuf, &'static str) {
    if let Some(root) = std::env::var_os("AUTO_OS_ROOT") {
        return (PathBuf::from(root).join("apps"), "auto_os_root");
    }
    if let Ok(cwd) = std::env::current_dir() {
        let candidate = cwd.join("apps");
        if candidate.is_dir() {
            return (candidate, "cwd");
        }
    }
    // panel: <repo>/host/desktop → <repo>
    let repo = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("..")
        .join("..");
    (repo.join("apps"), "repo_root")
}

fn native_windows(
    args: &[String],
    shared_env: Option<&std::ffi::OsStr>,
) -> Result<bool, &'static str> {
    let native = args.iter().any(|a| a == "--native-windows");
    let shared = match shared_env {
        None => false,
        Some(v) if v == "0" => false,
        Some(v) if v == "1" => true,
        _ => return Err("AUTO_DESKTOP_SHARED_WINDOWS must be 0 or 1"),
    } || args.iter().any(|a| a == "--shared-windows");
    if shared && native {
        return Err(
            "--native-windows conflicts with --shared-windows or AUTO_DESKTOP_SHARED_WINDOWS=1",
        );
    }
    if shared && !cfg!(any(windows, target_os = "linux")) {
        return Err("--shared-windows requires Linux or Windows");
    }
    Ok(native || (!cfg!(windows) && !shared))
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = std::env::args().collect();

    // PLAN-064 B-HOST-I + PLAN-157：构建后写候选身份清单（不进桌面），支持可选 --aace-sdk-root。
    if args
        .iter()
        .any(|a| a == "--ace-stamp-candidate" || a.starts_with("--ace-stamp-candidate="))
    {
        let dir = ace_host::optional_flag_value(&args, "--ace-stamp-candidate").map(PathBuf::from);
        let aace_sdk = ace_host::resolve_optional_path_flag(&args, "--aace-sdk-root")
            .map_err(std::io::Error::other)?;
        ace_host::stamp_candidate_with_aace(dir.as_deref(), aace_sdk.as_deref())
            .map_err(std::io::Error::other)?;
        return Ok(());
    }

    // PLAN-115 (ACS-16B): Read-only local capability status evaluator &
    // validated `acs-route/1` replay CLI (zero GUI/daemon side effects).
    if args.iter().any(|a| a == "--acs-eval-status") {
        acs::run_eval_status_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-route-replay") {
        acs::run_route_replay_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-127 (ACS-12): Session clipboard policy & cross-app verification CLI
    // (zero GUI/daemon side effects; isolated to `--work-dir`).
    if args.iter().any(|a| a == "--acs-clipboard-verify") {
        acs_clipboard::run_clipboard_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-128 (ACS-13): Session screenshot, mixed-DPI crop, redaction & exits CLI
    // (zero GUI/daemon side effects; isolated to `--work-dir`).
    if args.iter().any(|a| a == "--acs-screenshot-verify") {
        acs_screenshot::run_screenshot_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-129 (ACS-14): Structured syslog verification & Design 11 §8.4 P0 joint acceptance CLI
    if args.iter().any(|a| a == "--acs-syslog-verify") {
        acs_syslog::run_syslog_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-p0-joint-verify") {
        acs_syslog::run_p0_joint_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-131 (ACS-02): Multi-dependency discovery audit & cold-start resolution CLI
    if args.iter().any(|a| a == "--acs-discovery-audit") {
        acs_discovery::run_discovery_audit_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-discovery-resolve") {
        acs_discovery::run_discovery_resolve_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-132 (ACS-03): Reusable scoped settings service CLI & verifier
    if args.iter().any(|a| a == "--acs-settings-op") {
        acs_settings::run_settings_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-settings-verify") {
        acs_settings::run_settings_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-133 (ACS-06): Scoped file picker/save/open-with & draft-first share CLI
    if args.iter().any(|a| a == "--acs-fileshare-op") {
        acs_fileshare::run_fileshare_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-fileshare-verify") {
        acs_fileshare::run_fileshare_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-134 (ACS-08): APE read-only download status sample verifier & benchmark CLI
    if args.iter().any(|a| a == "--acs-ape-sample-verify") {
        acs_ape_sample::run_ape_sample_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-ape-sample-bench") {
        acs_ape_sample::run_ape_sample_bench_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-135 (ACS-09): Stickers, offline emoji, phrase association & ACS-06 shared media CLI
    if args.iter().any(|a| a == "--acs-stickers-op") {
        acs_stickers::run_stickers_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-stickers-verify") {
        acs_stickers::run_stickers_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-136 (ACS-10): Per-source authorized local search & explicitly enabled cancellable AI CLI
    if args.iter().any(|a| a == "--acs-search-ai-op") {
        acs_search_ai::run_search_ai_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-search-ai-verify") {
        acs_search_ai::run_search_ai_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-137 (ACS-11): Media focus (`acs.media-focus/1`) & document print output (`acs.print-output/1`) CLI
    if args.iter().any(|a| a == "--acs-media-op") {
        acs_media_print::run_media_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-print-op") {
        acs_media_print::run_print_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-media-print-verify") {
        acs_media_print::run_media_print_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-138 (ACS-15): Brick naming migration registry, alias resolver & residual audit CLI
    if args.iter().any(|a| a == "--acs-brick-audit") {
        acs_brick_migration::run_brick_audit_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-139 (ACS-21A): Offline, zero-UI, zero-index-write Lens Cap (`acs.lens/1`) CLI
    if args.iter().any(|a| a == "--acs-lens-op") {
        acs_lens::run_lens_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-lens-verify") {
        acs_lens::run_lens_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-140 (ACS-21B): Cross-app one-shot text handoff & attachment-free Notes save CLI
    if args.iter().any(|a| a == "--acs-lens-handoff-op") {
        acs_lens_handoff::run_lens_handoff_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-lens-handoff-verify") {
        acs_lens_handoff::run_lens_handoff_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-141 (ACS-21C): Image capture reuse (ACS-13), local PNG/WebP, optional offline OCR & Notes nested receipt CLI
    if args.iter().any(|a| a == "--acs-lens-image-op") {
        acs_lens_image::run_lens_image_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-lens-image-verify") {
        acs_lens_image::run_lens_image_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-143 (ACS-22): Standalone AutoLens host orchestration, Launcher registration & lifecycle CLI
    if args.iter().any(|a| a == "--acs-lens-app-op") {
        acs_lens_app::run_lens_app_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-lens-app-verify") {
        acs_lens_app::run_lens_app_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-145 (ACS-20B): Shared desktop composite text surfaces, cross-block selection & pickup CLI
    if args.iter().any(|a| a == "--acs-text-surface-op") {
        acs_text_surface::run_text_surface_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-text-surface-verify") {
        acs_text_surface::run_text_surface_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-146 (ACS-07): Tasks, notifications & provider-owned reminders CLI (`acs.notifications/1`)
    if args.iter().any(|a| a == "--acs-notifications-op") {
        acs_notifications::run_notifications_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-notifications-verify") {
        acs_notifications::run_notifications_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-147 (ACS-04): Unified software install entry coordination CLI (`acs.install/1` / `auto.install/1`)
    if args.iter().any(|a| a == "--acs-install-op") {
        acs_install::run_install_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-install-verify") {
        acs_install::run_install_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-148 (ACS-05): Quick Lookup dual-host coordination CLI (`acs.lookup/1`)
    if args.iter().any(|a| a == "--acs-lookup-op") {
        acs_lookup::run_lookup_op_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--acs-lookup-verify") {
        acs_lookup::run_lookup_verify_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-118 (UX-02): Unified desktop grid, showcase, migration & atomic persistence CLI
    if args.iter().any(|a| a == "--ux02-op" || a.starts_with("--ux02-op=")) {
        desktop_layout::run_ux02_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-119 (UX-03): Live desktop widgets, Activity Island & shared business state CLI
    if args.iter().any(|a| a == "--ux03-op" || a.starts_with("--ux03-op=")) {
        desktop_widgets::run_ux03_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-120 (UX-04): Virtual desktops, window management, tiling & switch telemetry CLI
    if args.iter().any(|a| a == "--ux04-op" || a.starts_with("--ux04-op=")) {
        desktop_ux04::run_ux04_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-121 (UX-05): Notification center, ACS task summary & reminders CLI
    if args.iter().any(|a| a == "--ux05-op" || a.starts_with("--ux05-op=")) {
        desktop_notifications::run_ux05_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-122 (UX-06): System tray, device controls, IME & Aunix session policy CLI
    if args.iter().any(|a| a == "--ux06-op" || a.starts_with("--ux06-op=")) {
        session_policy::run_ux06_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    // PLAN-123 (UX-07): Isolated preview child process & desktop variant verification CLI
    if args.iter().any(|a| a == "--internal-variant-preview") {
        shell_variant::run_internal_variant_preview(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }
    if args.iter().any(|a| a == "--ux07-op" || a.starts_with("--ux07-op=")) {
        shell_variant::run_ux07_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }

    // PLAN-099 (B05): Linux installed A2R package verification & launch
    // before any desktop/UI/storage initialization so menu & CLI hit one path.
    if args
        .iter()
        .any(|a| a == "--launch-installed" || a.starts_with("--launch-installed="))
    {
        match linux_pkg::dispatch_cli(&args) {
            Ok(0) => return Ok(()),
            Ok(code) => std::process::exit(code),
            Err(e) => return Err(std::io::Error::other(e).into()),
        }
    }

    auto_host_runtime::set_ui_host_install_hook(auto_ui_runtime::install_ui_host_capabilities);
    auto_ui_runtime::install_ui_host_capabilities();
    // 桌面轨宿主 log crate trap：本入口无 logger，装环即全量收 error/warn/info。
    auto_ui_runtime::ui::syslog::install_host_logger();
    // 桌面在场标记：App 可用 Env.get 探测自身是否运行在虚拟桌面内。
    std::env::set_var("AUTO_UI_IN_DESKTOP", "1");
    // storage 缺省对齐既有桌面（确定性 per-user 文件）；已设 env（脚本/测试隔离）
    // 不覆盖——否则直接 exec exe 时会落到按 CWD 哈希的临时库，快捷方式/shell
    // 配置全部"消失"。
    if std::env::var_os("AUTO_VM_STORAGE_FILE").is_none() {
        if let Some(home) = std::env::var_os("USERPROFILE").or_else(|| std::env::var_os("HOME")) {
            let path = PathBuf::from(home)
                .join(".config")
                .join("autoos")
                .join("desktop-storage.json");
            if let Some(dir) = path.parent() {
                let _ = std::fs::create_dir_all(dir);
            }
            std::env::set_var("AUTO_VM_STORAGE_FILE", &path);
        }
    }

    entry_migration::migrate_legacy_kanban_entries();

    // PLAN-064 M2-A 最小（MIN-A-OS）：`--ace-min` 候选见证链早分流——
    // 保留宿主真启动迹/主题目录/存储策略（真实 boot 面），跳过生产注册表
    // 健康报告、native backends 与 rqhost（隔离候选：不触生产 daemon/端口），
    // 也不进 shell 桌面窗（完整桌面归 B 波）。错误 = 具名拒，码 1。
    if ace_min::requested(&args) {
        let boot = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs())
            .unwrap_or(0);
        eprintln!(
            "[ui-desktop] ace-min boot pid={} t={boot}",
            std::process::id()
        );
        std::panic::set_hook(Box::new(|info| {
            eprintln!(
                "[ui-desktop] panic {info}\nbacktrace:\n{}",
                std::backtrace::Backtrace::force_capture()
            );
        }));
        init_theme_policy_catalog();
        ace_min::run_cli(&args).map_err(std::io::Error::other)?;
        return Ok(());
    }

    // 共享窗在启动服务、编译 Shell 或 ACE 客户端之前绑定本次宿主与工具。
    let native_windows = native_windows(
        &args,
        std::env::var_os("AUTO_DESKTOP_SHARED_WINDOWS").as_deref(),
    )?;
    let ace_engine_arg = ace_host::flag_value(&args, "--ace-engine");
    // PLAN-157 (NC-01)：非法或缺失取值的 --ace-impl / AUTO_OS_ACE_IMPL 必须在建窗前 fail-closed 退出。
    let resolved_impl = ace_host::resolve_impl_from_args(&args).map_err(std::io::Error::other)?;
    let ace_impl_str = resolved_impl.as_str();
    let bundle = if args.iter().any(|s| s == "--rq-bundle") {
        let dir = ace_host::flag_value(&args, "--rq-bundle")
            .ok_or_else(|| std::io::Error::other("--rq-bundle requires a directory"))?;
        Some(PathBuf::from(dir).canonicalize()?)
    } else {
        None
    };
    let launcher = if native_windows {
        ace_host::launcher_with_impl_and_engine(
            Some(ace_impl_str),
            ace_engine_arg.as_deref(),
            bundle,
        )
    } else {
        let launcher = ace_host::shared_launcher_with_impl_and_engine(
            Some(ace_impl_str),
            ace_engine_arg.as_deref(),
            bundle,
        )
        .map_err(|reason| {
            let prefix = auto_ui_runtime::ui::session::ACE_DISPATCH_ERROR_PREFIX;
            std::io::Error::other(format!("{prefix} shared desktop: {reason}"))
        })?;
        // 拒绝缺失或权限错误的 UDS 目录，避免 Broker 重试时留下空桌面。
        #[cfg(target_os = "linux")]
        auto_ui_runtime::ui::desktop_protocol::linux_ipc::runtime_root()
            .map_err(std::io::Error::other)?;
        launcher
    };
    eprintln!("[ui-desktop] native_windows={native_windows}");
    let fullscreen = args.iter().any(|a| a == "--fullscreen");
    let explicit_apps_dir = args
        .iter()
        .position(|a| a == "--apps-dir")
        .and_then(|i| args.get(i + 1))
        .map(PathBuf::from);
    let (apps_dir, apps_dir_src) = match explicit_apps_dir {
        Some(dir) => (dir, "cli"),
        None => resolve_apps_dir(),
    };

    // 足迹桩（死亡判位面）：start/alive/exit 三行 + panic backtrace。
    install_traces(fullscreen, &apps_dir);

    // boot 自检（只读）：一次说清注册表/exe 产物/空壳 app/storage/rqhost 可达性。
    health::report(&apps_dir, apps_dir_src);
    let mut native_backends =
        native_backends::DesktopBackends::start(&apps_dir).map_err(std::io::Error::other)?;
    let mut private_rqhost = private_rqhost::DesktopRqhost::start(
        std::env::var("AUTO_DESKTOP_RQHOST").as_deref() == Ok("1"),
    )
    .map_err(std::io::Error::other)?;
    if let Some(endpoint) = private_rqhost.endpoint() {
        std::env::set_var("AUTO_DESKTOP_ENDPOINT", endpoint);
        // OS owns this helper; the shared renderer must not spawn a duplicate.
        std::env::set_var("AUTO_DESKTOP_RQHOST", "0");
    }

    // PLAN-053 T-02：官方主题包目录注入（宿主持有 catalog 真源；校验失败 =
    // family 链降级为具名拒绝，legacy 链不受影响）+ 落盘策略恢复。
    init_theme_policy_catalog();
    match auto_ui_runtime::ui::desktop_config::load() {
        cfg => {
            if let Err(reason) = auto_ui_runtime::ui::theme_policy::boot_from_config(&cfg) {
                eprintln!("[ui-desktop] theme policy boot: {reason}");
            }
        }
    }

    // boot 组件表恒空（PLAN-1316 退役旧 DynamicComponent 桌面会话）。
    let mut opts = DesktopOptions {
        fullscreen,
        apps_dir: Some(apps_dir),
        native_windows,
        ace_launcher: Some(launcher),
        hole_mode: std::env::var("AUTO_DESKTOP_HOLE").as_deref() == Ok("1"),
        ..Default::default()
    };
    // `--ace-launch <id[,id]>` = 真实桌面开机启动项（验收取证入口）。
    let ace_ids: Vec<String> = ace_host::flag_value(&args, "--ace-launch")
        .map(|v| {
            v.split(',')
                .filter(|s| !s.is_empty())
                .map(str::to_string)
                .collect()
        })
        .unwrap_or_default();
    opts.boot_launch = ace_ids.clone();
    let probe = (!ace_ids.is_empty() && args.iter().any(|a| a == "--ace-evidence")).then(|| {
        let engine_label =
            ace_host::resolve_engine(ace_engine_arg.as_deref()).unwrap_or_else(|_| {
                ace_engine_arg
                    .clone()
                    .unwrap_or_else(|| "invalid".to_string())
            });
        ace_host::Probe::start(ace_host::ProbeOptions {
            native_windows: opts.native_windows,
            expect: ace_ids,
            activate: ace_host::flag_value(&args, "--ace-probe-activate"),
            close: ace_host::flag_value(&args, "--ace-probe-close"),
            reopen: args.iter().any(|a| a == "--ace-probe-reopen"),
            engine: engine_label,
            timeout_ms: ace_host::flag_value(&args, "--ace-probe-timeout-ms")
                .and_then(|v| v.parse().ok())
                .unwrap_or(90_000),
        })
    });
    let result = if fullscreen {
        run_desktop_fullscreen(opts)
    } else {
        run_desktop_with_options(opts)
    };
    let rqhost_result = private_rqhost.close();
    if let Err(e) = &rqhost_result {
        eprintln!("[ui-desktop] private rqhost teardown failed: {e}");
    }
    let backend_result = native_backends.close();
    if let Err(e) = &backend_result {
        eprintln!("[ui-desktop] native backend teardown failed: {e}");
    }
    let teardown = match (rqhost_result, backend_result) {
        (Ok(()), Ok(())) => Ok(()),
        (Err(a), Err(b)) => Err(format!("{a}; {b}")),
        (Err(e), _) | (_, Err(e)) => Err(e),
    };
    let result = result.and_then(|_| teardown.map_err(|e| std::io::Error::other(e).into()));
    // PLAN-064 B-HOST-I：探针证据落盘；判据不成立 = 非零退出（真桌面腿红）。
    let result =
        result.and_then(|_| ace_host::finish_probe(probe.as_ref(), &args).map_err(Into::into));
    match &result {
        Ok(_) => eprintln!("[ui-desktop] exit ok (code 0)"),
        Err(e) => eprintln!("[ui-desktop] exit err (code 1): {e}"),
    }
    result.map(|_| ())
}

/// PLAN-053 T-02：宿主主题包目录装载——单一实现收敛到运行时
/// `theme_policy::init_catalog_from_discovery`（解析序/校验/digest/families
/// 与 standalone 跟随腿同源；宿主只打日志）。
fn init_theme_policy_catalog() {
    let diag = auto_ui_runtime::ui::theme_policy::init_catalog_from_discovery();
    eprintln!("[ui-desktop] {diag}");
}

fn install_traces(fullscreen: bool, apps_dir: &std::path::Path) {
    let boot = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    eprintln!(
        "[ui-desktop] start pid={} fullscreen={fullscreen} apps_dir={} t={boot}",
        std::process::id(),
        apps_dir.display()
    );
    std::panic::set_hook(Box::new(|info| {
        eprintln!(
            "[ui-desktop] panic {info}\nbacktrace:\n{}",
            std::backtrace::Backtrace::force_capture()
        );
    }));
    std::thread::spawn(move || loop {
        std::thread::sleep(std::time::Duration::from_secs(30));
        let now = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs())
            .unwrap_or(0);
        eprintln!("[ui-desktop] alive pid={} t={now}", std::process::id());
    });
}

#[cfg(test)]
mod tests {
    use super::native_windows;

    #[test]
    fn p117_window_modes_preserve_defaults_and_refuse_conflicts() {
        let native = "--native-windows".to_owned();
        let shared = "--shared-windows".to_owned();
        assert_eq!(native_windows(&[], None), Ok(!cfg!(windows)));
        assert_eq!(native_windows(&[], Some("0".as_ref())), Ok(!cfg!(windows)));
        assert_eq!(
            native_windows(std::slice::from_ref(&native), None),
            Ok(true)
        );
        if cfg!(any(windows, target_os = "linux")) {
            assert_eq!(native_windows(&[], Some("1".as_ref())), Ok(false));
            assert_eq!(
                native_windows(std::slice::from_ref(&shared), None),
                Ok(false)
            );
        }
        assert!(native_windows(&[], Some("yes".as_ref())).is_err());
        assert!(native_windows(std::slice::from_ref(&native), Some("1".as_ref())).is_err());
        assert!(native_windows(&[native, shared], None).is_err());
    }
}
