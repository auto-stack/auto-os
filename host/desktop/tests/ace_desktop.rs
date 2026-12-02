//! PLAN-064 B-HOST-I：真实桌面壳内的 ACE 派发端到端（V-HOST 真实腿）。
//!
//! ```text
//! AUTO_OS_ACE_DESKTOP_E2E=1 cargo test -p os-desktop --test ace_desktop -- --test-threads=1
//! ```
//! 环境门控（真实桌面窗口 + 两个真实 ACE 子进程窗口；与 980 r11 真窗档
//! 同口径）。前置：候选经 `scripts/desktop.ps1 -Track iced -AceMin` 构建
//! 并写好 `ace-candidate.json`（工具带 `ace-vue`）。
//!
//! 桌面注册表取自**临时 OS 根**（`AUTO_OS_ROOT`=临时目录：`apps.manifest`
//! 两条 `launch:"ace"` + `apps/<id>/pac.at` + 入口源），不触碰生产清单；
//! 存储隔离到同一临时目录。
#![cfg(windows)]

use std::path::{Path, PathBuf};
use std::process::Command;

fn exe_dir() -> PathBuf {
    let exe = PathBuf::from(env!("CARGO_BIN_EXE_ui-desktop"));
    exe.parent().unwrap().to_path_buf()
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

/// 临时 OS 根：注册表 + 隔离存储。
fn fixture_os_root(tag: &str) -> PathBuf {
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
        std::fs::write(
            root.join("apps").join(id).join("pac.at"),
            format!("name: \"{id}\"\nscene: \"ui\"\ntitle: \"{title}\"\ndesktop: \"true\"\n"),
        )
        .unwrap();
        manifest_apps.push(serde_json::json!({
            "id": id, "repo": format!("apps/{id}"), "kind": "repo",
            "ports": [], "status": "active", "added": "2026-12-02", "launch": "ace",
        }));
    }
    std::fs::write(
        root.join("apps.manifest"),
        serde_json::to_vec_pretty(&serde_json::json!({ "apps": manifest_apps })).unwrap(),
    )
    .unwrap();
    root
}

struct EnvGuard(Vec<(String, Option<std::ffi::OsString>)>);

impl EnvGuard {
    fn set(keys: &[(&str, String)]) -> Self {
        let saved = keys
            .iter()
            .map(|(key, value)| {
                let old = std::env::var_os(key);
                std::env::set_var(key, value);
                (key.to_string(), old)
            })
            .collect();
        Self(saved)
    }
}

impl Drop for EnvGuard {
    fn drop(&mut self) {
        for (key, old) in &self.0 {
            match old {
                Some(value) => std::env::set_var(key, value),
                None => std::env::remove_var(key),
            }
        }
    }
}

fn run_desktop(
    root: &Path,
    evidence: &Path,
    launch: &str,
    close: Option<&str>,
    timeout_ms: u32,
) -> std::process::Output {
    let group = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let mut keys: Vec<(&str, String)> = vec![
        ("AUTO_OS_ROOT", root.display().to_string()),
        (
            "AUTO_VM_STORAGE_FILE",
            root.join("storage.json").display().to_string(),
        ),
        ("AUTO_UI_ROOT", group.join("auto-ui").display().to_string()),
        (
            "AUTO_LANG_ROOT",
            group.join("auto-lang").display().to_string(),
        ),
        (
            "AUTO_MAN_ROOT",
            group.join("auto-man").display().to_string(),
        ),
        ("AUTO_BIN", exe_dir().join("auto.exe").display().to_string()),
        (
            "AUTO_UI_TOOL_BIN",
            exe_dir().join("auto-ui-tool.exe").display().to_string(),
        ),
        ("AUTO_OUTPROC_STDERR", "1".to_string()),
    ];
    let _guard = EnvGuard::set(&keys);
    std::env::remove_var("AUTO_DESKTOP_RQHOST");
    std::env::remove_var("AUTO_DESKTOP_HOLE");
    let mut cmd = Command::new(exe_dir().join("ui-desktop.exe"));
    cmd.arg("--apps-dir")
        .arg(root.join("apps"))
        .arg("--ace-launch")
        .arg(launch)
        .arg("--ace-evidence")
        .arg(evidence)
        .arg("--ace-probe-timeout-ms")
        .arg(timeout_ms.to_string());
    if let Some(close) = close {
        cmd.arg("--ace-probe-close").arg(close);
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

#[test]
fn p064_real_desktop_two_ace_apps_dock_isolate_close_reclaim() {
    if !gated() {
        return;
    }
    let started = std::time::Instant::now();
    let root = fixture_os_root("dual");
    let evidence_path = root.join("evidence.json");
    let out = run_desktop(
        &root,
        &evidence_path,
        "ace-hello,ace-counter",
        Some("ace-hello"),
        60_000,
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
    eprintln!("{ev}");
    eprintln!("elapsed {:?} | {health}", started.elapsed());
    // 桌面注册：真实注册表经候选宿主扫到两个 ACE App。
    assert!(health.contains("registry=2"), "registry line: {health}");
    assert_eq!(ev["all_docked"], true, "{ev}");
    assert_eq!(ev["isolated_processes_windows_slots"], true, "{ev}");
    let docked = ev["docked"].as_array().unwrap();
    assert_eq!(docked.len(), 2);
    let pids: Vec<u64> = docked.iter().map(|d| d["pid"].as_u64().unwrap()).collect();
    assert_ne!(pids[0], pids[1], "两个 App 是两个独立进程");
    assert_ne!(docked[0]["hwnd"], docked[1]["hwnd"], "两个独立真实窗口");
    // 关闭回收：WM_CLOSE → 该实例回收，另一个仍在跑（任务/窗口不串）。
    assert_eq!(ev["close_reclaim_ok"], true, "{ev}");
    assert_eq!(ev["close"]["reclaimed"], true, "{ev}");
    assert_eq!(ev["close"]["others_still_docked_after"], true, "{ev}");
    // ACE 派发走的是派发臂而非旧 VM 解释臂。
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

/// 错二进制：候选身份清单与工具不符 → 真实桌面内该 App 被具名拒、不起
/// 子进程、桌面自身照常运行到探针超时退出（非零），不落旧 VM。
#[test]
fn p064_real_desktop_tampered_candidate_is_refused() {
    if !gated() {
        return;
    }
    let root = fixture_os_root("tamper");
    // 另写一份身份不符的清单（不动共享候选目录）。
    let manifest = exe_dir().join("ace-candidate.json");
    let mut value: serde_json::Value =
        serde_json::from_slice(&std::fs::read(&manifest).expect("candidate manifest")).unwrap();
    value["artifacts"]["auto-ui-tool.exe"] = "0".repeat(64).into();
    let bad = root.join("bad-candidate.json");
    std::fs::write(&bad, value.to_string()).unwrap();
    let _guard = EnvGuard::set(&[("AUTO_OS_ACE_CANDIDATE_MANIFEST", bad.display().to_string())]);
    let evidence_path = root.join("evidence.json");
    let out = run_desktop(&root, &evidence_path, "ace-hello", None, 4_000);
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
    let _ = std::fs::remove_dir_all(&root);
}
