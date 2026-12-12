//! PLAN-064 B-HOST-I/V：真实桌面壳内的 ACE 派发端到端（V-HOST 真实腿）。
//!
//! ```text
//! AUTO_OS_ACE_DESKTOP_E2E=1 cargo test -p os-desktop --test ace_desktop -- --test-threads=1
//! ```
//! 环境门控（真实桌面窗口 + 两个真实 ACE 子进程窗口；与 980 r11 真窗档
//! 同口径）。前置：候选经 `scripts/desktop.ps1 -Track iced` 构建并写好
//! `ace-candidate.json`（工具带 `ace-vue`）。
//!
//! 桌面注册表取自**临时 OS 根**（`AUTO_OS_ROOT`=临时目录：`apps.manifest`
//! 两条 `launch:"ace"` + `apps/<id>/pac.at` + 入口源），不触碰生产清单；
//! 存储与桌面配置（主题/pin）隔离到同一临时目录。
#![cfg(windows)]

use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::{
    atomic::{AtomicBool, AtomicUsize, Ordering},
    Arc,
};

fn exe_dir() -> PathBuf {
    let exe = PathBuf::from(env!("CARGO_BIN_EXE_ui-desktop"));
    exe.parent().unwrap().to_path_buf()
}

fn repo_root() -> PathBuf {
    // 不用 canonicalize()：Windows 上 `\\?\` 扩展路径前缀会被 pwsh AuthorizationManager 拒绝执行脚本。
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../..")
}

/// 两个 980 见证源（与 `ace_min` 冻结的候选同源：字面量 Hello / Node Counter）。
fn witness(ui_root: &Path, rel: &str) -> String {
    std::fs::read_to_string(ui_root.join(rel))
        .unwrap_or_else(|e| panic!("{}: {e}", ui_root.join(rel).display()))
}

fn ui_root() -> PathBuf {
    if let Some(root) = std::env::var_os("AUTO_UI_ROOT") {
        return PathBuf::from(root);
    }
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../auto-ui")
}

/// 真实产品 App host fixture（`011-calculator`）：按跨仓解析序定位只读源码。
fn calc_root() -> PathBuf {
    if let Some(root) = std::env::var_os("AUTO_CALC_ROOT") {
        return PathBuf::from(root);
    }
    let sibling = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../auto-calc");
    if sibling.join("pac.at").is_file() {
        return sibling;
    }
    PathBuf::from("D:/autostack/auto-calc")
}

fn copy_dir_recursive(src: &Path, dst: &Path) {
    std::fs::create_dir_all(dst).unwrap();
    for entry in std::fs::read_dir(src).unwrap() {
        let entry = entry.unwrap();
        let from = entry.path();
        let to = dst.join(entry.file_name());
        if from.is_dir() {
            copy_dir_recursive(&from, &to);
        } else {
            std::fs::copy(&from, &to).unwrap();
        }
    }
}

/// 临时 OS 根（两个 980 见证 App；可选给 `ace-hello` 挂接隔离测试 daemon）。
fn fixture_os_root(tag: &str, daemon_port: Option<u16>) -> PathBuf {
    let root = std::env::temp_dir().join(format!("p064-ace-desktop-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&root);
    let ui = ui_root();
    let apps = [
        (
            "ace-hello",
            "Hello",
            "examples/ui/ace-hello-minimal/src/front/app.at",
        ),
        (
            "ace-counter",
            "Counter",
            "examples/ui/ace-node-counter/src/front/app.at",
        ),
    ];
    let mut manifest_apps = Vec::new();
    for (id, title, rel) in apps {
        let front = root.join("apps").join(id).join("src").join("front");
        std::fs::create_dir_all(&front).unwrap();
        std::fs::write(front.join("app.at"), witness(&ui, rel)).unwrap();
        let mut pac =
            format!("name: \"{id}\"\nscene: \"ui\"\ntitle: \"{title}\"\ndesktop: \"true\"\n");
        if id == "ace-hello" && daemon_port.is_some() {
            pac.push_str("daemon: \"ace-hello\"\n");
        }
        std::fs::write(root.join("apps").join(id).join("pac.at"), pac).unwrap();
        let mut entry = serde_json::json!({
            "id": id, "repo": format!("apps/{id}"), "kind": "repo",
            "ports": [], "status": "active", "added": "2026-12-02", "launch": "ace",
        });
        if id == "ace-hello" {
            if let Some(port) = daemon_port {
                entry["daemon"] = serde_json::json!({
                    "port": port,
                    "env_port": "ACE_HELLO_DAEMON_PORT"
                });
            }
        }
        manifest_apps.push(entry);
    }
    std::fs::write(
        root.join("apps.manifest"),
        serde_json::to_vec_pretty(&serde_json::json!({ "apps": manifest_apps })).unwrap(),
    )
    .unwrap();
    root
}

/// 临时 OS 根（真实产品 App `011-calculator` 作 host fixture + `ace-hello`）。
fn fixture_os_root_with_product_app(tag: &str) -> PathBuf {
    let root = std::env::temp_dir().join(format!("p064-ace-desktop-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&root);
    let calc_src = calc_root();
    assert!(
        calc_src.join("pac.at").is_file() && calc_src.join("src/front/app.at").is_file(),
        "host fixture 011-calculator 源缺失: {}",
        calc_src.display()
    );
    let calc_dst = root.join("apps").join("011-calculator");
    std::fs::create_dir_all(&calc_dst).unwrap();
    std::fs::copy(calc_src.join("pac.at"), calc_dst.join("pac.at")).unwrap();
    copy_dir_recursive(&calc_src.join("src/front"), &calc_dst.join("src/front"));
    if calc_src.join("vendor").is_dir() {
        copy_dir_recursive(&calc_src.join("vendor"), &calc_dst.join("vendor"));
    }

    let ui = ui_root();
    let hello_front = root.join("apps/ace-hello/src/front");
    std::fs::create_dir_all(&hello_front).unwrap();
    std::fs::write(
        hello_front.join("app.at"),
        witness(&ui, "examples/ui/ace-hello-minimal/src/front/app.at"),
    )
    .unwrap();
    std::fs::write(
        root.join("apps/ace-hello/pac.at"),
        "name: \"ace-hello\"\nscene: \"ui\"\ntitle: \"Hello\"\ndesktop: \"true\"\n",
    )
    .unwrap();

    let manifest = serde_json::json!({
        "apps": [
            {
                "id": "011-calculator", "repo": "apps/011-calculator", "kind": "repo",
                "ports": [17811], "status": "active", "added": "2026-12-02", "launch": "ace"
            },
            {
                "id": "ace-hello", "repo": "apps/ace-hello", "kind": "repo",
                "ports": [], "status": "active", "added": "2026-12-02", "launch": "ace"
            }
        ]
    });
    std::fs::write(
        root.join("apps.manifest"),
        serde_json::to_vec_pretty(&manifest).unwrap(),
    )
    .unwrap();
    root
}

/// 极简真实回环 HTTP 健康服务（`GET /api/health` → 200 OK），供 daemon 重连实测。
struct FakeHealthDaemon {
    port: u16,
    hits: Arc<AtomicUsize>,
    stop: Arc<AtomicBool>,
    handle: Option<std::thread::JoinHandle<()>>,
}

impl FakeHealthDaemon {
    fn start() -> Self {
        let listener = TcpListener::bind("127.0.0.1:0").expect("bind loopback health daemon");
        let port = listener.local_addr().unwrap().port();
        let hits = Arc::new(AtomicUsize::new(0));
        let stop = Arc::new(AtomicBool::new(false));
        let hits_c = hits.clone();
        let stop_c = stop.clone();
        let handle = std::thread::spawn(move || {
            for stream in listener.incoming() {
                if stop_c.load(Ordering::SeqCst) {
                    break;
                }
                if let Ok(mut stream) = stream {
                    let _ = stream.set_read_timeout(Some(std::time::Duration::from_millis(500)));
                    let mut buf = [0u8; 512];
                    let n = stream.read(&mut buf).unwrap_or(0);
                    let req = String::from_utf8_lossy(&buf[..n]);
                    if req.contains("/api/health") {
                        hits_c.fetch_add(1, Ordering::SeqCst);
                    }
                    let body = r#"{"status":"ok"}"#;
                    let resp = format!(
                        "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                        body.len(),
                        body
                    );
                    let _ = stream.write_all(resp.as_bytes());
                }
            }
        });
        Self {
            port,
            hits,
            stop,
            handle: Some(handle),
        }
    }

    fn hits(&self) -> usize {
        self.hits.load(Ordering::SeqCst)
    }
}

impl Drop for FakeHealthDaemon {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::SeqCst);
        let _ = TcpStream::connect(("127.0.0.1", self.port));
        if let Some(h) = self.handle.take() {
            let _ = h.join();
        }
    }
}

struct RunOptions<'a> {
    native_windows: bool,
    launch: &'a str,
    activate: Option<&'a str>,
    close: Option<&'a str>,
    reopen: bool,
    engine: Option<&'a str>,
    config_path: Option<&'a Path>,
    manifest_override: Option<&'a Path>,
    timeout_ms: u32,
}

fn run_desktop(root: &Path, evidence: &Path, opts: &RunOptions<'_>) -> std::process::Output {
    let group = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let default_cfg = root.join("desktop-config.at");
    let cfg = opts.config_path.unwrap_or(&default_cfg);
    let mut cmd = Command::new(exe_dir().join("ui-desktop.exe"));
    cmd.env("AUTO_OS_ROOT", root)
        .env("AUTO_VM_STORAGE_FILE", root.join("storage.json"))
        .env("AUTOOS_DESKTOP_CONFIG", cfg)
        .env("AUTO_UI_ROOT", group.join("auto-ui"))
        .env("AUTO_LANG_ROOT", group.join("auto-lang"))
        .env("AUTO_MAN_ROOT", group.join("auto-man"))
        .env("AUTO_BIN", exe_dir().join("auto.exe"))
        .env("AUTO_UI_TOOL_BIN", exe_dir().join("auto-ui-tool.exe"))
        .env("AUTO_OUTPROC_STDERR", "1")
        .env_remove("AUTO_DESKTOP_RQHOST")
        .env_remove("AUTO_DESKTOP_HOLE")
        .env_remove("AUTO_OS_ACE_ENGINE");
    match opts.manifest_override {
        Some(manifest) => {
            cmd.env("AUTO_OS_ACE_CANDIDATE_MANIFEST", manifest);
        }
        None => {
            cmd.env_remove("AUTO_OS_ACE_CANDIDATE_MANIFEST");
        }
    }
    if opts.native_windows {
        cmd.arg("--native-windows");
    }
    cmd.arg("--apps-dir")
        .arg(root.join("apps"))
        .arg("--ace-launch")
        .arg(opts.launch)
        .arg("--ace-evidence")
        .arg(evidence)
        .arg("--ace-probe-timeout-ms")
        .arg(opts.timeout_ms.to_string());
    if let Some(act) = opts.activate {
        cmd.arg("--ace-probe-activate").arg(act);
    }
    if let Some(close) = opts.close {
        cmd.arg("--ace-probe-close").arg(close);
    }
    if opts.reopen {
        cmd.arg("--ace-probe-reopen");
    }
    if let Some(engine) = opts.engine {
        cmd.arg("--ace-engine").arg(engine);
    }
    cmd.current_dir(root)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped());
    cmd.output().expect("spawn ui-desktop")
}

fn gated() -> bool {
    match std::env::var("AUTO_OS_ACE_DESKTOP_E2E") {
        Ok(v) if !v.is_empty() => true,
        _ => {
            eprintln!("skip: AUTO_OS_ACE_DESKTOP_E2E 未设（真实桌面档环境门控）");
            false
        }
    }
}

/// 真实桌面 HOST 全生命期：`ace-hello` ＋ `ace-counter` 双隔离收编 →
/// 稳定 ID 单实例聚焦（不重孵）→ `WM_CLOSE` 关闭回收 → 关后重开（新代际/新进程/新窗）
/// → 主题与 dock pin 配置保持不变。
#[test]
fn p064_real_desktop_two_ace_apps_dock_isolate_close_reclaim() {
    if !gated() {
        return;
    }
    let started = std::time::Instant::now();
    let root = fixture_os_root("dual", None);
    let config_path = root.join("desktop-config.at");
    // PLAN-615：显式 manual 来源使 dark_theme 不受宿主机 OS 浅色主题覆盖。
    let config_src = "desktop {\n    theme_source : \"manual\"\n    dark_theme : true\n    dock_pinned : \"ace-hello,ace-counter\"\n}\n";
    std::fs::write(&config_path, config_src).unwrap();
    let evidence_path = root.join("evidence.json");
    let out = run_desktop(
        &root,
        &evidence_path,
        &RunOptions {
            native_windows: true,
            launch: "ace-hello,ace-counter",
            activate: Some("ace-hello"),
            close: Some("ace-hello"),
            reopen: true,
            engine: None,
            config_path: Some(&config_path),
            manifest_override: None,
            timeout_ms: 45_000,
        },
    );
    let stderr = String::from_utf8_lossy(&out.stderr);
    let stdout = String::from_utf8_lossy(&out.stdout);
    let health = stdout
        .lines()
        .find(|l| l.starts_with("[desktop-health]"))
        .unwrap_or("")
        .to_string();
    assert!(
        out.status.success(),
        "desktop exit {:?}\n{stderr}\n{stdout}",
        out.status.code()
    );
    let ev: serde_json::Value =
        serde_json::from_slice(&std::fs::read(&evidence_path).expect("evidence written")).unwrap();
    eprintln!(
        "dual-lifecycle elapsed {:?} | {health}\n{ev}",
        started.elapsed()
    );
    assert!(health.contains("registry=2"), "registry line: {health}");
    assert_eq!(ev["engine"], "ace", "{ev}");
    assert_eq!(ev["all_docked"], true, "{ev}");
    assert_eq!(ev["isolated_processes_windows_slots"], true, "{ev}");
    let docked = ev["docked"].as_array().unwrap();
    assert_eq!(docked.len(), 2);
    let pids: Vec<u64> = docked.iter().map(|d| d["pid"].as_u64().unwrap()).collect();
    assert_ne!(pids[0], pids[1], "两个 App 是两个独立进程");
    assert_ne!(docked[0]["hwnd"], docked[1]["hwnd"], "两个独立真实窗口");
    // 稳定 ID 单实例激活：原 pid/slot/hwnd 不变，activations 递增，零第二进程。
    assert_eq!(ev["activate_ok"], true, "{ev}");
    assert_eq!(ev["activate"]["same_instance"], true, "{ev}");
    assert_eq!(ev["activate"]["docked_count"], 1, "{ev}");
    assert!(
        ev["activate"]["activations_after"].as_u64().unwrap_or(0) >= 2,
        "{ev}"
    );
    // 关闭回收：WM_CLOSE → 该实例回收，另一个仍在跑（任务/窗口不串）。
    assert_eq!(ev["close_reclaim_ok"], true, "{ev}");
    assert_eq!(ev["close"]["reclaimed"], true, "{ev}");
    assert_eq!(ev["close"]["others_still_docked_after"], true, "{ev}");
    // 关闭重开：同稳定 ID 重开 → generation=2、新 pid/新 hwnd，另一 App 原实例不动。
    assert_eq!(ev["reopen_ok"], true, "{ev}");
    assert_eq!(ev["reopen"]["new_generation"], 2, "{ev}");
    assert_ne!(ev["reopen"]["new_pid"], ev["reopen"]["old_pid"], "{ev}");
    assert_eq!(ev["reopen"]["others_still_docked_after"], true, "{ev}");
    // 主题/pin/launch ID 保持：预置深色主题与 dock_pinned 均未丢失或改写。
    assert_eq!(ev["config_dark_theme"], true, "{ev}");
    assert_eq!(
        ev["config_dock_pinned"],
        serde_json::json!(["ace-hello", "ace-counter"]),
        "{ev}"
    );
    assert_eq!(
        std::fs::read_to_string(&config_path).unwrap(),
        config_src,
        "桌面配置原样保持"
    );
    assert!(
        stderr.contains("launch_app(ace) ace-hello")
            && stderr.contains("launch_app(ace) ace-counter"),
        "stderr 缺 ACE 派发迹:\n{stderr}"
    );
    assert!(
        !stderr.contains("launch_app(inproc) ace-"),
        "ACE App 落入旧 VM 解释臂:\n{stderr}"
    );
    let _ = std::fs::remove_dir_all(&root);
}

/// 真实产品 App host fixture（§5 HOST）：真实产品 App `011-calculator`（多单元
/// `prog_util.at` + `vendor/themes` + `vendor/stylekit`）经 `launch:"ace"`
/// 在共享桌面收编、单实例聚焦并经 RQ 关闭回收，邻近 `ace-hello` 不受影响。
#[test]
fn p064_real_desktop_product_app_calculator_fixture() {
    if !gated() {
        return;
    }
    let started = std::time::Instant::now();
    let root = fixture_os_root_with_product_app("calc-fixture");
    let evidence_path = root.join("evidence.json");
    let out = run_desktop(
        &root,
        &evidence_path,
        &RunOptions {
            native_windows: false,
            launch: "011-calculator,ace-hello",
            activate: Some("011-calculator"),
            close: Some("011-calculator"),
            reopen: false,
            engine: None,
            config_path: None,
            manifest_override: None,
            timeout_ms: 45_000,
        },
    );
    let stderr = String::from_utf8_lossy(&out.stderr);
    let stdout = String::from_utf8_lossy(&out.stdout);
    let health = stdout
        .lines()
        .find(|l| l.starts_with("[desktop-health]"))
        .unwrap_or("")
        .to_string();
    assert!(
        out.status.success(),
        "desktop exit {:?}\n{stderr}\n{stdout}",
        out.status.code()
    );
    let ev: serde_json::Value =
        serde_json::from_slice(&std::fs::read(&evidence_path).expect("evidence written")).unwrap();
    eprintln!(
        "product-calc-fixture elapsed {:?} | {health}\n{ev}",
        started.elapsed()
    );
    assert!(health.contains("registry=2"), "registry line: {health}");
    assert_eq!(ev["pass"], true, "{ev}");
    assert_eq!(ev["all_docked"], true, "{ev}");
    assert_eq!(ev["shared_desktop_rq"], true, "{ev}");
    assert_eq!(ev["desktop_titled_windows"], 1, "{ev}");
    assert_eq!(ev["apps_with_visible_windows"], 0, "{ev}");
    let apps = ev["docked"].as_array().unwrap();
    assert_eq!(apps.len(), 2);
    assert!(apps.iter().all(|r| r["hwnd"].is_null() && r["rq_surface"].is_u64()));
    for field in ["pid", "slot", "rq_surface"] {
        assert_ne!(apps[0][field], apps[1][field], "{ev}");
    }
    assert_eq!(ev["activate_ok"], true, "{ev}");
    assert_eq!(ev["activate"]["same_instance"], true, "{ev}");
    assert_eq!(ev["close_reclaim_ok"], true, "{ev}");
    assert_eq!(ev["close"]["reclaimed"], true, "{ev}");
    assert_eq!(ev["close"]["others_still_docked_after"], true, "{ev}");
    assert!(
        stderr.contains("launch_app(ace) 011-calculator")
            && stderr.contains("launch_app(ace) ace-hello"),
        "stderr 缺 ACE 派发迹:\n{stderr}"
    );
    assert!(
        !stderr.contains("launch_app(inproc) 011-calculator")
            && !stderr.contains("launch_app(inproc) ace-"),
        "ACE App 落入旧 VM 解释臂:\n{stderr}"
    );
    let _ = std::fs::remove_dir_all(&root);
}

/// 错二进制：候选身份清单与工具不符 → 真实桌面内该 App 被具名拒、不起
/// 子进程、桌面自身照常运行到探针超时退出（非零），不落旧 VM。
#[test]
fn p064_real_desktop_tampered_candidate_is_refused() {
    if !gated() {
        return;
    }
    let started = std::time::Instant::now();
    let root = fixture_os_root("tamper", None);
    // 另写一份身份不符的清单（不动共享候选目录）。
    let manifest = exe_dir().join("ace-candidate.json");
    let mut value: serde_json::Value =
        serde_json::from_slice(&std::fs::read(&manifest).expect("candidate manifest")).unwrap();
    value["artifacts"]["auto-ui-tool.exe"] = "0".repeat(64).into();
    let bad = root.join("bad-candidate.json");
    std::fs::write(&bad, value.to_string()).unwrap();
    let evidence_path = root.join("evidence.json");
    let out = run_desktop(
        &root,
        &evidence_path,
        &RunOptions {
            native_windows: false,
            launch: "ace-hello",
            activate: None,
            close: None,
            reopen: false,
            engine: None,
            config_path: None,
            manifest_override: Some(&bad),
            timeout_ms: 2_500,
        },
    );
    let stderr = String::from_utf8_lossy(&out.stderr);
    assert!(
        stderr.contains("身份失配") && stderr.contains("ace-dispatch:"),
        "缺错二进制具名拒:\n{stderr}"
    );
    assert!(
        !stderr.contains("ace dispatched app="),
        "身份失配仍启动了子进程:\n{stderr}"
    );
    assert!(
        !stderr.contains("launch_app(inproc) ace-"),
        "拒绝后落入旧 VM:\n{stderr}"
    );
    assert!(
        out.status.code() != Some(0),
        "App 未能启动时探针腿须红（非零退出）"
    );
    eprintln!("tampered-candidate elapsed {:?}", started.elapsed());
    let _ = std::fs::remove_dir_all(&root);
}

/// 错引擎名：`--ace-engine vm` → 真实桌面内具名拒绝、不起子进程、不落旧 VM、非零退。
#[test]
fn p064_real_desktop_invalid_engine_is_refused() {
    if !gated() {
        return;
    }
    let started = std::time::Instant::now();
    let root = fixture_os_root("bad-engine", None);
    let evidence_path = root.join("evidence.json");
    let out = run_desktop(
        &root,
        &evidence_path,
        &RunOptions {
            native_windows: false,
            launch: "ace-hello",
            activate: None,
            close: None,
            reopen: false,
            engine: Some("vm"),
            config_path: None,
            manifest_override: None,
            timeout_ms: 2_500,
        },
    );
    let stderr = String::from_utf8_lossy(&out.stderr);
    assert!(
        stderr.contains("非 ACE 车道") && stderr.contains("ace-dispatch:"),
        "缺非法引擎具名拒:\n{stderr}"
    );
    assert!(
        !stderr.contains("ace dispatched app="),
        "非法引擎仍启动了子进程:\n{stderr}"
    );
    assert!(
        !stderr.contains("launch_app(inproc) ace-"),
        "拒绝后落入旧 VM:\n{stderr}"
    );
    assert!(
        out.status.code() != Some(0),
        "非法引擎时探针腿须红（非零退出）"
    );
    eprintln!("invalid-engine elapsed {:?}", started.elapsed());
    let _ = std::fs::remove_dir_all(&root);
}

/// V-HOST 候选脚本腿 + 私有 rqhost + 真实 daemon 重连：经 `scripts/desktop.ps1
/// -Track iced -CandidateDir <bin>` 拉起真实桌面（`AUTO_DESKTOP_RQHOST=1`），
/// 核候选模式零重建、私有 rqhost 就绪与退出回收、以及带 `daemon` 声明的 App
/// 经首启与关后重开两次命中真实回环 `/api/health`。
#[test]
fn p064_real_desktop_candidate_script_rqhost_and_daemon() {
    if !gated() {
        return;
    }
    let started = std::time::Instant::now();
    let daemon = FakeHealthDaemon::start();
    let expected_url = format!("http://127.0.0.1:{}", daemon.port);
    let root = fixture_os_root("candidate-rqhost-daemon", Some(daemon.port));
    let evidence_path = root.join("evidence.json");
    let script = repo_root().join("scripts").join("desktop.ps1");
    let bin = exe_dir();
    let group = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");

    let ps_cmd = format!(
        "& '{}' -Track iced -CandidateDir '{}' -ExtraArgs @('--native-windows','--ace-launch','ace-hello,ace-counter','--ace-probe-close','ace-hello','--ace-probe-reopen','--ace-evidence','{}','--ace-probe-timeout-ms','45000')",
        script.display().to_string().replace('\'', "''"),
        bin.display().to_string().replace('\'', "''"),
        evidence_path.display().to_string().replace('\'', "''"),
    );
    let out = Command::new("pwsh")
        .args(["-NoProfile", "-Command", &ps_cmd])
        .env("DESKTOP_OS_ROOT", &root)
        .env("AUTO_VM_STORAGE_FILE", root.join("storage.json"))
        .env("AUTOOS_DESKTOP_CONFIG", root.join("desktop-config.at"))
        .env("AUTO_UI_ROOT", group.join("auto-ui"))
        .env("AUTO_LANG_ROOT", group.join("auto-lang"))
        .env("AUTO_MAN_ROOT", group.join("auto-man"))
        .env("AUTO_DESKTOP_RQHOST", "1")
        .env("AUTO_OUTPROC_STDERR", "1")
        .env_remove("AUTO_DESKTOP_HOLE")
        .env_remove("AUTO_OS_ACE_ENGINE")
        .env_remove("AUTO_OS_ACE_CANDIDATE_MANIFEST")
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .output()
        .expect("spawn pwsh scripts/desktop.ps1 -CandidateDir");

    let stdout = String::from_utf8_lossy(&out.stdout);
    let stderr = String::from_utf8_lossy(&out.stderr);
    assert!(
        out.status.success(),
        "desktop.ps1 -CandidateDir exit {:?}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}",
        out.status.code()
    );
    assert!(
        stdout.contains("[desktop] mode=candidate track=iced"),
        "非候选模式入口:\n{stdout}"
    );
    assert!(
        stderr.contains("[private-rqhost]") && stderr.contains("ready=true"),
        "私有 rqhost 未就绪:\n{stderr}"
    );
    assert!(
        !stderr.contains("private rqhost teardown failed"),
        "私有 rqhost 退出回收失败:\n{stderr}"
    );
    let ev: serde_json::Value =
        serde_json::from_slice(&std::fs::read(&evidence_path).expect("evidence written")).unwrap();
    eprintln!(
        "candidate+rqhost+daemon elapsed {:?} | hits={} | {ev}",
        started.elapsed(),
        daemon.hits()
    );
    assert_eq!(ev["pass"], true, "{ev}");
    assert_eq!(ev["all_docked"], true, "{ev}");
    assert_eq!(ev["close_reclaim_ok"], true, "{ev}");
    assert_eq!(ev["reopen_ok"], true, "{ev}");
    assert_eq!(ev["docked"][0]["daemon_url"], expected_url, "{ev}");
    assert_eq!(ev["reopen"]["new_daemon_url"], expected_url, "{ev}");
    assert!(
        daemon.hits() >= 2,
        "首启与关后重开须至少两次实探 daemon /api/health，实得 {}",
        daemon.hits()
    );
    let _ = std::fs::remove_dir_all(&root);
}
