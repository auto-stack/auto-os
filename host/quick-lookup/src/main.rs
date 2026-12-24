mod http;
mod install;
mod jsonmini;
mod panelhost;
mod win32;

use install::{Install, INTERFACE_VERSION};
use jsonmini::{J};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[link(name = "advapi32")]
extern "system" {
    fn RegGetValueW(hkey: isize, subkey: *const u16, value: *const u16, flags: u32, type_out: *mut u32, data: *mut u8, size: *mut u32) -> i32;
}

fn reg_read_string(subkey: &str, value: &str) -> Option<String> {
    fn wide(s: &str) -> Vec<u16> {
        s.encode_utf16().chain(std::iter::once(0)).collect()
    }
    const HKCU: isize = -2147483647;
    unsafe {
        let sub = wide(subkey);
        let val = wide(value);
        let mut sz = 0u32;
        let rc = RegGetValueW(HKCU, sub.as_ptr(), val.as_ptr(), 2, std::ptr::null_mut(), std::ptr::null_mut(), &mut sz);
        if rc != 0 || sz == 0 || sz > 32768 {
            return None;
        }
        let mut buf = vec![0u8; sz as usize];
        let rc2 = RegGetValueW(HKCU, sub.as_ptr(), val.as_ptr(), 2, std::ptr::null_mut(), buf.as_mut_ptr(), &mut sz);
        if rc2 != 0 {
            return None;
        }
        let u16s: Vec<u16> = buf[..(sz as usize / 2) * 2]
            .chunks_exact(2)
            .map(|c| u16::from_le_bytes([c[0], c[1]]))
            .take_while(|c| *c != 0)
            .collect();
        String::from_utf16(&u16s).ok()
    }
}

fn resolve_install_path(opt: Option<String>) -> Result<PathBuf, String> {
    if let Some(p) = opt.filter(|s| !s.trim().is_empty()) {
        return Ok(PathBuf::from(p));
    }
    if let Ok(env_p) = std::env::var("QL_LOOKUP_INSTALL") {
        if !env_p.trim().is_empty() {
            return Ok(PathBuf::from(env_p));
        }
    }
    if let Some(hk) = reg_read_string("Software\\AutoOS\\QuickLookup", "InstallJson") {
        if !hk.trim().is_empty() {
            return Ok(PathBuf::from(hk));
        }
    }
    let appdata = std::env::var("APPDATA").map_err(|_| "APPDATA missing and no --install given")?;
    Ok(PathBuf::from(appdata).join("auto-lookup").join("install.json"))
}

struct Args {
    flags: std::collections::HashMap<String, String>,
}

impl Args {
    fn get(&self, k: &str) -> Option<&str> {
        self.flags.get(k).map(|s| s.as_str())
    }
}

fn parse_args(argv: &[String]) -> Args {
    let mut flags = std::collections::HashMap::new();
    let mut i = 0;
    while i < argv.len() {
        let a = &argv[i];
        if let Some(k) = a.strip_prefix("--") {
            if i + 1 < argv.len() && !argv[i + 1].starts_with("--") {
                flags.insert(k.to_string(), argv[i + 1].clone());
                i += 2;
            } else {
                flags.insert(k.to_string(), "1".to_string());
                i += 1;
            }
        } else {
            i += 1;
        }
    }
    Args { flags }
}

fn read_text_input(args: &Args) -> Result<String, String> {
    let bytes = if let Some(p) = args.get("in") {
        let b = std::fs::read(p).map_err(|e| format!("read --in failed: {e}"))?;
        let _ = std::fs::remove_file(p);
        b
    } else {
        let mut buf = Vec::new();
        std::io::stdin().read_to_end(&mut buf).map_err(|e| format!("read stdin: {e}"))?;
        buf
    };
    String::from_utf8(bytes).map_err(|_| "input is not valid UTF-8".to_string())
}

fn emit_and_exit(j: &J, code: i32) -> ! {
    println!("{}", jsonmini::encode(j));
    std::process::exit(code);
}

fn peer_fail_status(detail: &str) -> &'static str {
    if detail.starts_with("peer_refused")
        || detail.contains("mismatch")
        || detail.contains("wildcard")
        || detail.contains("multiple_listeners")
        || detail.contains("sha256")
        || detail.contains("data_")
    {
        "peer_unverified"
    } else {
        "source_unavailable"
    }
}

fn verify_control_channel(port: u16, expected_pid: u32) -> bool {
    let (loop_pids, wild_pids) = win32::listener_pids_on_port(port);
    if !wild_pids.is_empty() || loop_pids != vec![expected_pid] {
        return false;
    }
    win32::pid_alive(expected_pid)
}

fn panel_host_alive(inst: &Install) -> Option<(u16, String, u32)> {
    let raw = std::fs::read_to_string(inst.state_dir.join("panel-host.json")).ok()?;
    let j = jsonmini::parse(&raw).ok()?;
    let pid = j.i("pid") as u32;
    let port = j.i("port");
    let token = j.s("token").to_string();
    if pid == 0 || port <= 0 || port > 65535 || token.is_empty() {
        return None;
    }
    if !verify_control_channel(port as u16, pid) {
        return None;
    }
    let body = jsonmini::encode(&jsonmini::obj(vec![("token", jsonmini::js(&token))]));
    let (code, resp) = http::request("POST", port as u16, "/health", Some(&body), 1500, 8192).ok()?;
    if code != 200 {
        return None;
    }
    let rj = jsonmini::parse(resp.trim()).ok()?;
    if !rj.b("ok") || !rj.b("accepting") || rj.i("pid") as u32 != pid {
        return None;
    }
    Some((port as u16, token, pid))
}

fn ensure_panel_host(inst: &Install, mcp_port: u16) -> Result<(u16, String, u32, bool), String> {
    let lock_path = inst.state_dir.join("panel-spawn.lock");
    let t_start = Instant::now();
    let deadline = t_start + Duration::from_secs(25);
    let lock = loop {
        if let Some(l) = win32::ExclusiveLock::try_acquire(&lock_path) {
            break l;
        }
        if Instant::now() > deadline {
            return Err("panel_spawn_lock_timeout".into());
        }
        std::thread::sleep(Duration::from_millis(40));
    };
    if let Some((p, t, pid)) = panel_host_alive(inst) {
        drop(lock);
        return Ok((p, t, pid, true));
    }

    // Previous panel-host may be tearing down after close; wait until it releases its
    // lifetime lock before spawning a replacement so new spawn never hits duplicate refusal.
    let lt_path = inst.state_dir.join("panel-host.lifetime.lock");
    let lt_deadline = Instant::now() + Duration::from_secs(8);
    loop {
        if let Some(l) = win32::ExclusiveLock::try_acquire(&lt_path) {
            drop(l);
            break;
        }
        if Instant::now() > lt_deadline {
            drop(lock);
            return Err("panel_host_lifetime_wait_timeout".into());
        }
        std::thread::sleep(Duration::from_millis(50));
    }

    let current_exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let log = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(inst.state_dir.join("panel-host.log"))
        .map_err(|e| e.to_string())?;
    let err_log = log.try_clone().map_err(|e| e.to_string())?;
    let mut cmd = Command::new(&current_exe);
    cmd.arg("panel-host")
        .arg("--install")
        .arg(&inst.install_path)
        .env_remove("AUTOUI_MCP_PORT")
        .env_remove("QL_PANEL_MCP_PORT")
        .stdin(Stdio::null())
        .stdout(Stdio::from(log))
        .stderr(Stdio::from(err_log));
    if mcp_port != 0 {
        cmd.env("QL_PANEL_MCP_PORT", mcp_port.to_string());
    }
    #[cfg(windows)]
    cmd.creation_flags(0x00000008 | 0x00000200 | 0x08000000);
    let child = cmd.spawn().map_err(|e| format!("spawn panel-host: {e}"))?;
    let _spawned_pid = child.id();
    drop(child);

    let ready_deadline = Instant::now() + Duration::from_secs(25);
    while Instant::now() < ready_deadline {
        if let Some((p, t, pid)) = panel_host_alive(inst) {
            drop(lock);
            return Ok((p, t, pid, false));
        }

        std::thread::sleep(Duration::from_millis(40));
    }
    drop(lock);
    Err("panel_host_ready_timeout".into())
}

fn verify_install_bundle(inst: &Install) -> Result<J, String> {
    let bm_path = PathBuf::from(inst.raw.s("bundle_root")).join("bundle-manifest.json");
    let bm_raw = std::fs::read_to_string(&bm_path).map_err(|e| format!("bundle manifest missing: {e}"))?;
    let bm = jsonmini::parse(&bm_raw).map_err(|e| e.to_string())?;
    let bundle_root = bm_path.parent().unwrap_or(Path::new(".")).to_path_buf();
    let files = bm.get("files").cloned().unwrap_or(J::Obj(Default::default()));
    let mut checked = 0usize;
    let mut mismatches = Vec::new();
    if let jsonmini::J::Obj(map) = &files {
        let mut keys: Vec<&String> = map.keys().collect();
        keys.sort();
        for k in keys {
            let rel = k.replace('/', "\\");
            let p = bundle_root.join(&rel);
            if !p.is_file() {
                mismatches.push(format!("missing:{}", k));
                continue;
            }
            let expect = match map.get(k).and_then(|v| v.get("sha256")) {
                Some(J::Str(s)) => s.to_ascii_lowercase(),
                _ => String::new(),
            };
            let actual = win32::sha256_file(&p)?.to_ascii_lowercase();
            if actual != expect {
                mismatches.push(format!("sha256:{}", k));
            } else {
                checked += 1;
            }
        }
    }
    Ok(jsonmini::obj(vec![
        ("ok", J::Bool(mismatches.is_empty())),
        ("checked_files", J::Num(checked as f64)),
        ("mismatches", J::Arr(mismatches.into_iter().map(J::Str).collect())),
    ]))
}

fn run() -> Result<(), i32> {
    let raw_args: Vec<String> = std::env::args().skip(1).collect();
    if raw_args.is_empty() {
        eprintln!("usage: ql-broker <ensure|lookup|capabilities|open|panel-host|panel-state|panel-close|verify-install> [flags]");
        return Err(2);
    }
    let cmd = raw_args[0].as_str();
    let args = parse_args(&raw_args[1..]);

    if cmd == "panel-host" {
        let ip = resolve_install_path(args.get("install").map(|s| s.to_string())).map_err(|_| 2)?;
        if let Err(e) = panelhost::run_panel_host(&ip) {
            eprintln!("panel-host error: {}", e);
            return Err(1);
        }
        return Ok(());
    }

    let inst = Install::load(&resolve_install_path(args.get("install").map(|s| s.to_string())).map_err(|_| 2)?).map_err(|e| {
        eprintln!("install load error: {}", e);
        2
    })?;

    match cmd {
        "ensure" => match install::ensure_service(&inst) {
            Ok(out) => emit_and_exit(
                &jsonmini::obj(vec![
                    ("ok", J::Bool(true)),
                    ("status", jsonmini::js("ok")),
                    ("pid", J::Num(out.identity.pid as f64)),
                    ("generation", J::Num(out.generation as f64)),
                    ("port", J::Num(inst.port as f64)),
                    ("spawned", J::Bool(out.spawned)),
                    ("ensure_ms", J::Num(out.ensure_ms as f64)),
                    ("interface_version", jsonmini::js(INTERFACE_VERSION)),
                ]),
                0,
            ),
            Err(e) => {
                let st = peer_fail_status(&e);
                emit_and_exit(
                    &jsonmini::obj(vec![
                        ("ok", J::Bool(false)),
                        ("status", jsonmini::js(st)),
                        ("detail", jsonmini::js(&e)),
                    ]),
                    3,
                )
            }
        },
        "lookup" | "capabilities" => {
            let is_cap = cmd == "capabilities";
            let op = if is_cap { "capabilities" } else { "lookup" };
            let caller = args.get("caller").unwrap_or("").to_string();
            let version = args.get("version").unwrap_or(INTERFACE_VERSION).to_string();
            let req_id = args.get("request-id").map(|s| s.to_string()).unwrap_or_else(|| format!("r-{}", win32::random_hex(8)));
            let text = if is_cap {
                String::new()
            } else {
                match read_text_input(&args) {
                    Ok(t) => t,
                    Err(_) => emit_and_exit(
                        &jsonmini::obj(vec![
                            ("version", jsonmini::js(&version)),
                            ("request_id", jsonmini::js(&req_id)),
                            ("status", jsonmini::js("invalid_input")),
                            ("principal", jsonmini::js("")),
                            ("items", J::Arr(Vec::new())),
                        ]),
                        0,
                    ),
                }
            };
            let cred = install::policy_cred_for(&inst, &caller, op);
            let cred = match cred {
                Some(c) => c,
                None => emit_and_exit(
                    &jsonmini::obj(vec![
                        ("version", jsonmini::js(&version)),
                        ("request_id", jsonmini::js(&req_id)),
                        ("status", jsonmini::js("unauthorized")),
                        ("principal", jsonmini::js("")),
                        ("items", J::Arr(Vec::new())),
                        ("broker_gate", J::Bool(true)),
                    ]),
                    0,
                ),
            };
            if let Err(e) = install::ensure_service(&inst) {
                let st = peer_fail_status(&e);
                emit_and_exit(
                    &jsonmini::obj(vec![
                        ("status", jsonmini::js(st)),
                        ("request_id", jsonmini::js(&req_id)),
                        ("detail", jsonmini::js(&e)),
                        ("items", J::Arr(Vec::new())),
                    ]),
                    3,
                );
            }
            if is_cap {
                match install::fp_capabilities(&inst, &cred, &version) {
                    Ok(resp) => {
                        println!("{}", resp.trim());
                        Ok(())
                    }
                    Err(e) => {
                        let st = if e == "timeout" { "timeout" } else { "source_unavailable" };
                        emit_and_exit(&jsonmini::obj(vec![("status", jsonmini::js(st)), ("source_ids", J::Arr(Vec::new()))]), 3)
                    }
                }
            } else {
                let source = args.get("source").unwrap_or("");
                let timeout_ms = args.get("timeout-ms").and_then(|s| s.parse::<u64>().ok()).unwrap_or(2000);
                match install::fp_lookup(&inst, &cred, &version, &req_id, source, &text, timeout_ms) {
                    Ok((resp, _ms)) => {
                        println!("{}", resp.trim());
                        Ok(())
                    }
                    Err(e) => {
                        let st = if e == "timeout" { "timeout" } else { "source_unavailable" };
                        emit_and_exit(
                            &jsonmini::obj(vec![
                                ("version", jsonmini::js(INTERFACE_VERSION)),
                                ("request_id", jsonmini::js(&req_id)),
                                ("status", jsonmini::js(st)),
                                ("principal", jsonmini::js("")),
                                ("items", J::Arr(Vec::new())),
                            ]),
                            3,
                        )
                    }
                }
            }
        }
        "open" => {
            let caller = args.get("caller").unwrap_or("").to_string();
            let origin_hwnd = args.get("origin-hwnd").and_then(|s| s.parse::<isize>().ok()).unwrap_or(0);
            let origin_hwnd = if origin_hwnd != 0 { origin_hwnd } else { win32::foreground_hwnd() };
            let t0 = args.get("t0-ms").and_then(|s| s.parse::<u64>().ok()).filter(|v| *v > 0).unwrap_or_else(win32::now_ms);
            let text = match read_text_input(&args) {
                Ok(t) => t,
                Err(_) => emit_and_exit(&jsonmini::obj(vec![("ok", J::Bool(false)), ("status", jsonmini::js("invalid_input"))]), 3),
            };
            if install::policy_cred_for(&inst, &caller, "lookup").is_none() {
                emit_and_exit(&jsonmini::obj(vec![("ok", J::Bool(false)), ("status", jsonmini::js("unauthorized")), ("items", J::Arr(Vec::new()))]), 3);
            }
            let pre_ms = {
                let t_pre = Instant::now();
                match install::verify_peer_identity(&inst) {
                    Ok(_) => t_pre.elapsed().as_millis() as u64,
                    Err(e) if e == "no_listener" => match install::ensure_service(&inst) {
                        Ok(_) => t_pre.elapsed().as_millis() as u64,
                        Err(e2) => {
                            let st = peer_fail_status(&e2);
                            emit_and_exit(
                                &jsonmini::obj(vec![("ok", J::Bool(false)), ("status", jsonmini::js(st)), ("detail", jsonmini::js(&e2)), ("items", J::Arr(Vec::new()))]),
                                3,
                            );
                        }
                    },
                    Err(e) => {
                        let st = peer_fail_status(&e);
                        emit_and_exit(
                            &jsonmini::obj(vec![("ok", J::Bool(false)), ("status", jsonmini::js(st)), ("detail", jsonmini::js(&e)), ("items", J::Arr(Vec::new()))]),
                            3,
                        );
                    }
                }
            };
            let mcp_port = args.get("mcp-port").and_then(|s| s.parse::<u16>().ok()).unwrap_or(inst.panel_mcp_port);
            let mut attempt = 0;
            loop {
                attempt += 1;
                let (port, token, panel_pid, reused) = match ensure_panel_host(&inst, mcp_port) {
                    Ok(v) => v,
                    Err(e) => {
                        if attempt < 2 {
                            std::thread::sleep(Duration::from_millis(100));
                            continue;
                        }
                        emit_and_exit(&jsonmini::obj(vec![("ok", J::Bool(false)), ("status", jsonmini::js("source_unavailable")), ("detail", jsonmini::js(&e))]), 3)
                    }
                };
                if !verify_control_channel(port, panel_pid) {
                    if attempt < 2 {
                        continue;
                    }
                    emit_and_exit(&jsonmini::obj(vec![("ok", J::Bool(false)), ("status", jsonmini::js("peer_unverified")), ("detail", jsonmini::js("panel_host_pid_mismatch"))]), 3);
                }
                let intent_body = jsonmini::encode(&jsonmini::obj(vec![
                    ("token", jsonmini::js(&token)),
                    ("caller", jsonmini::js(&caller)),
                    ("text", jsonmini::js(&text)),
                    ("origin_hwnd", J::Str(origin_hwnd.to_string())),
                    ("source", jsonmini::js(args.get("source").unwrap_or(""))),
                    ("t0_ms", J::Num(t0 as f64)),
                ]));
                match http::request("POST", port, "/intent", Some(&intent_body), 8000, 256 * 1024) {
                    Ok((code, resp)) => {
                        let rj = jsonmini::parse(resp.trim()).unwrap_or(J::Null);
                        let closing_race = code == 409 || rj.s("status") == "closing";
                        if (code != 200 || !rj.b("ok")) && closing_race && attempt < 2 {
                            std::thread::sleep(Duration::from_millis(80));
                            continue;
                        }
                        if code != 200 || !rj.b("ok") {
                            let st = if rj.s("status").is_empty() { "source_unavailable" } else { rj.s("status") };
                            emit_and_exit(&jsonmini::obj(vec![("ok", J::Bool(false)), ("status", jsonmini::js(st))]), 3);
                        }
                        emit_and_exit(
                            &jsonmini::obj(vec![
                                ("ok", J::Bool(true)),
                                ("status", jsonmini::js("ok")),
                                ("view_seq", J::Num(rj.i("view_seq") as f64)),
                                ("intent_seq", J::Num(rj.i("intent_seq") as f64)),
                                ("panel_pid", J::Num(panel_pid as f64)),
                                ("reused_panel", J::Bool(reused)),
                                ("pre_peer_ms", J::Num(pre_ms as f64)),
                                ("origin_hwnd", J::Str(origin_hwnd.to_string())),
                            ]),
                            0,
                        )
                    }
                    Err(e) => {
                        if attempt < 2 {
                            std::thread::sleep(Duration::from_millis(80));
                            continue;
                        }
                        emit_and_exit(&jsonmini::obj(vec![("ok", J::Bool(false)), ("status", jsonmini::js("source_unavailable")), ("detail", jsonmini::js(&e))]), 3)
                    }
                }
            }
        }
        "panel-state" => match panel_host_alive(&inst) {
            None => emit_and_exit(&jsonmini::obj(vec![("ok", J::Bool(false)), ("running", J::Bool(false))]), 1),
            Some((port, token, _pid)) => {
                let body = jsonmini::encode(&jsonmini::obj(vec![("token", jsonmini::js(&token))]));
                match http::request("POST", port, "/observe", Some(&body), 3000, 4 * 1024 * 1024) {
                    Ok((code, resp)) if code == 200 => {
                        let mut j = jsonmini::parse(resp.trim()).unwrap_or(J::Null);
                        if let J::Obj(ref mut m) = j {
                            m.insert("running".to_string(), J::Bool(true));
                        }
                        emit_and_exit(&j, 0)
                    }
                    _ => emit_and_exit(&jsonmini::obj(vec![("ok", J::Bool(false)), ("running", J::Bool(false))]), 1),
                }
            }
        },
        "panel-close" => match panel_host_alive(&inst) {
            None => emit_and_exit(&jsonmini::obj(vec![("ok", J::Bool(true)), ("running", J::Bool(false))]), 0),
            Some((port, token, _pid)) => {
                let body = jsonmini::encode(&jsonmini::obj(vec![
                    ("token", jsonmini::js(&token)),
                    ("action", jsonmini::js("close")),
                    ("value", jsonmini::js("")),
                ]));
                let r = http::request("POST", port, "/ui", Some(&body), 5000, 65536);
                let ok = r.as_ref().map(|(c, _)| *c == 200).unwrap_or(false);
                emit_and_exit(&jsonmini::obj(vec![("ok", J::Bool(ok))]), if ok { 0 } else { 3 })
            }
        },
        "verify-install" => match verify_install_bundle(&inst) {
            Ok(j) => emit_and_exit(&j, if j.b("ok") { 0 } else { 3 }),
            Err(e) => emit_and_exit(&jsonmini::obj(vec![("ok", J::Bool(false)), ("error", jsonmini::js(&e))]), 3),
        },
        _ => Err(2),
    }
}

fn main() {
    win32::disable_std_handle_inheritance();
    if let Err(code) = run() {
        std::process::exit(code);
    }
}
