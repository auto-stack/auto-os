use crate::http;
use crate::jsonmini::{self, J};
use crate::win32;
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

pub const INTERFACE_VERSION: &str = "quick-lookup.fpack/1";

#[derive(Clone, Debug)]
pub struct Install {
    pub raw: J,
    pub install_path: PathBuf,
    pub port: u16,
    pub service_exe: PathBuf,
    pub service_sha256: String,
    pub data_dir: PathBuf,
    pub policy_path: PathBuf,
    pub state_dir: PathBuf,
    pub data_sha256: Vec<(String, String)>,
    pub lookupfp_dir: PathBuf,
    pub lookupfp_panel_sha256: String,
    pub window_title: String,
    pub panel_mcp_port: u16,
    pub auto_exe: PathBuf,
}

impl Install {
    pub fn load(path: &Path) -> Result<Install, String> {
        let raw_s = std::fs::read_to_string(path).map_err(|e| format!("read install json: {e}"))?;
        let raw = jsonmini::parse(&raw_s).map_err(|e| format!("parse install json: {e}"))?;
        if raw.s("schema") != "quick-lookup-install/v1" {
            return Err("install schema mismatch".into());
        }
        let port = raw.i("port");
        if port <= 0 || port > 65535 {
            return Err("invalid port".into());
        }
        let mut data_sha = Vec::new();
        if let Some(J::Obj(m)) = raw.get("data_sha256") {
            for (k, v) in m {
                if let J::Str(sv) = v {
                    data_sha.push((k.clone(), sv.to_ascii_lowercase()));
                }
            }
        }
        Ok(Install {
            install_path: path.to_path_buf(),
            port: port as u16,
            service_exe: PathBuf::from(raw.s("service_exe")),
            service_sha256: raw.s("service_sha256").to_ascii_lowercase(),
            data_dir: PathBuf::from(raw.s("data_dir")),
            policy_path: PathBuf::from(raw.s("policy_path")),
            state_dir: PathBuf::from(raw.s("state_dir")),
            data_sha256: data_sha,
            lookupfp_dir: PathBuf::from(raw.s("lookupfp_dir")),
            lookupfp_panel_sha256: raw.s("lookupfp_panel_sha256").to_ascii_lowercase(),
            window_title: if raw.s("window_title").is_empty() { "AutoLookup 快查".to_string() } else { raw.s("window_title").to_string() },
            panel_mcp_port: raw.i("panel_mcp_port").max(0) as u16,
            auto_exe: PathBuf::from(raw.s("auto_exe")),
            raw,
        })
    }
}

#[derive(Clone, Debug)]
pub struct PeerIdentity {
    pub pid: u32,
    pub creation_time: u64,
    pub image_path: String,
}

fn exe_hash_cache() -> &'static Mutex<HashMap<(u32, u64), (u64, String)>> {
    static C: OnceLock<Mutex<HashMap<(u32, u64), (u64, String)>>> = OnceLock::new();
    C.get_or_init(|| Mutex::new(HashMap::new()))
}

pub fn verify_peer_identity(inst: &Install) -> Result<PeerIdentity, String> {
    let (loop_pids, wild_pids) = win32::listener_pids_on_port(inst.port);
    if !wild_pids.is_empty() {
        return Err(format!("wildcard_conflict:{:?}", wild_pids));
    }
    if loop_pids.is_empty() {
        return Err("no_listener".into());
    }
    if loop_pids.len() != 1 {
        return Err(format!("multiple_listeners:{}", loop_pids.len()));
    }
    let pid = loop_pids[0];
    let pi = win32::proc_info(pid).ok_or("proc_info_failed")?;
    let expected_exe = win32::norm_path(&inst.service_exe);
    if win32::norm_path_str(&pi.image_path) != expected_exe {
        return Err("image_path_mismatch".into());
    }
    let file_len = std::fs::metadata(&inst.service_exe).map(|m| m.len()).unwrap_or(0);
    let cached = exe_hash_cache().lock().ok().and_then(|m| m.get(&(pi.pid, pi.creation_time)).cloned());
    let exe_sha = match cached {
        Some((len, sha)) if len == file_len => sha,
        _ => {
            let sha = win32::sha256_file(&inst.service_exe)?;
            if let Ok(mut m) = exe_hash_cache().lock() {
                m.insert((pi.pid, pi.creation_time), (file_len, sha.clone()));
            }
            sha
        }
    };
    if exe_sha.to_ascii_lowercase() != inst.service_sha256 {
        return Err("exe_sha256_mismatch".into());
    }
    Ok(PeerIdentity { pid, creation_time: pi.creation_time, image_path: pi.image_path })
}

pub fn verify_peer(inst: &Install, http_timeout_ms: u64) -> Result<PeerIdentity, String> {
    let id0 = verify_peer_identity(inst)?;
    let pid = id0.pid;
    let (code, body) = http::get_health(inst.port, http_timeout_ms).map_err(|e| format!("health_failed:{e}"))?;
    if code != 200 || body.s("status") != "ok" || body.s("interface") != INTERFACE_VERSION {
        return Err("health_interface_mismatch".into());
    }
    let (loop_after, wild_after) = win32::listener_pids_on_port(inst.port);
    if !wild_after.is_empty() || loop_after != vec![pid] {
        return Err("listener_changed_during_check".into());
    }
    if !win32::pid_alive(pid) {
        return Err("process_exited".into());
    }
    Ok(PeerIdentity {
        pid: id0.pid,
        creation_time: id0.creation_time,
        image_path: id0.image_path,
    })
}

pub struct EnsureOutcome {
    pub identity: PeerIdentity,
    pub spawned: bool,
    pub ensure_ms: u64,
    pub generation: u64,
}

fn next_generation(state_dir: &Path) -> u64 {
    let p = state_dir.join("instance-marker.json");
    if let Ok(s) = std::fs::read_to_string(p) {
        if let Ok(j) = jsonmini::parse(&s) {
            return j.i("generation").max(0) as u64 + 1;
        }
    }
    1
}

fn write_marker(inst: &Install, id: &PeerIdentity, generation: u64) -> Result<(), String> {
    let m = jsonmini::obj(vec![
        ("pid", J::Num(id.pid as f64)),
        ("creation_time", J::Str(id.creation_time.to_string())),
        ("image_path", jsonmini::js(&id.image_path)),
        ("port", J::Num(inst.port as f64)),
        ("generation", J::Num(generation as f64)),
        ("started_at_ms", J::Num(win32::now_ms() as f64)),
        ("service_sha256", jsonmini::js(&inst.service_sha256)),
    ]);
    win32::atomic_write(&inst.state_dir.join("instance-marker.json"), &jsonmini::encode(&m))
}

pub fn ensure_service(inst: &Install) -> Result<EnsureOutcome, String> {
    let t0 = Instant::now();
    match verify_peer(inst, 500) {
        Ok(id) => {
            return Ok(EnsureOutcome {
                identity: id,
                spawned: false,
                ensure_ms: t0.elapsed().as_millis() as u64,
                generation: current_generation(&inst.state_dir),
            });
        }
        Err(e) => {
            if e != "no_listener" {
                return Err(format!("peer_refused:{e}"));
            }
        }
    }
    let lock_path = inst.state_dir.join("service.lock");
    let deadline = Instant::now() + Duration::from_millis(8000);
    let lock = loop {
        if let Some(l) = win32::ExclusiveLock::try_acquire(&lock_path) {
            break l;
        }
        match verify_peer(inst, 300) {
            Ok(id) => {
                return Ok(EnsureOutcome {
                    identity: id,
                    spawned: false,
                    ensure_ms: t0.elapsed().as_millis() as u64,
                    generation: current_generation(&inst.state_dir),
                });
            }
            Err(e) if e != "no_listener" => return Err(format!("peer_refused:{e}")),
            Err(_) => {}
        }
        if Instant::now() > deadline {
            return Err("service_lock_timeout".into());
        }
        std::thread::sleep(Duration::from_millis(40));
    };

    match verify_peer(inst, 500) {
        Ok(id) => {
            drop(lock);
            return Ok(EnsureOutcome {
                identity: id,
                spawned: false,
                ensure_ms: t0.elapsed().as_millis() as u64,
                generation: current_generation(&inst.state_dir),
            });
        }
        Err(e) if e == "no_listener" => {}
        Err(e) => return Err(format!("peer_refused:{e}")),
    }

    if !inst.service_exe.is_file() {
        return Err("service_exe_missing".into());
    }
    let disk_sha = win32::sha256_file(&inst.service_exe)?;
    if disk_sha.to_ascii_lowercase() != inst.service_sha256 {
        return Err("service_exe_sha256_mismatch_on_disk".into());
    }
    for (name, sha) in &inst.data_sha256 {
        let f = inst.data_dir.join(format!("{name}.sqlite"));
        if !f.is_file() {
            return Err(format!("data_missing:{name}"));
        }
        let h = win32::sha256_file(&f)?;
        if h.to_ascii_lowercase() != sha.to_ascii_lowercase() {
            return Err(format!("data_sha256_mismatch:{name}"));
        }
    }

    std::fs::create_dir_all(&inst.state_dir).map_err(|e| e.to_string())?;
    let log_file = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(inst.state_dir.join("service.log"))
        .map_err(|e| format!("open service log: {e}"))?;
    let err_file = log_file.try_clone().map_err(|e| e.to_string())?;
    let mut cmd = Command::new(&inst.service_exe);
    cmd.current_dir(inst.service_exe.parent().unwrap_or(Path::new(".")))
        .env("AUTO_HTTP_PORT", inst.port.to_string())
        .env("AUTO_LOOKUP_DATA", &inst.data_dir)
        .env("AUTO_LOOKUP_FP_POLICY", &inst.policy_path)
        .env_remove("AUTO_HTTP_SERVICE_JSON")
        .stdin(Stdio::null())
        .stdout(Stdio::from(log_file))
        .stderr(Stdio::from(err_file));
    #[cfg(windows)]
    cmd.creation_flags(0x00000008 | 0x00000200 | 0x08000000);
    let child = cmd.spawn().map_err(|e| format!("spawn service: {e}"))?;
    let child_pid = child.id();
    drop(child);

    let ready_budget = inst.raw.i("ready_timeout_ms");
    let budget_ms = if ready_budget >= 200 { ready_budget as u64 } else { 5000 };
    let poll_deadline = Instant::now() + Duration::from_millis(budget_ms);
    let mut exited_ticks = 0;
    loop {
        match verify_peer(inst, 400) {
            Ok(id) => {
                if id.pid != child_pid {
                    return Err(format!("spawned_pid_mismatch:child={} listener={}", child_pid, id.pid));
                }
                let gen = next_generation(&inst.state_dir);
                let _ = write_marker(inst, &id, gen);
                drop(lock);
                return Ok(EnsureOutcome {
                    identity: id,
                    spawned: true,
                    ensure_ms: t0.elapsed().as_millis() as u64,
                    generation: gen,
                });
            }
            Err(e) if e != "no_listener" && !e.starts_with("health_failed:no_listener") => {
                if e.starts_with("peer_refused") || e.contains("mismatch") || e.starts_with("wildcard") || e.starts_with("multiple") {
                    return Err(format!("post_spawn_peer_refused:{e}"));
                }
            }
            Err(_) => {}
        }
        if !win32::pid_alive(child_pid) {
            exited_ticks += 1;
            if exited_ticks >= 4 {
                return Err("service_exited_early".into());
            }
        }
        if Instant::now() > poll_deadline {
            return Err("service_ready_timeout".into());
        }
        std::thread::sleep(Duration::from_millis(20));
    }
}

fn current_generation(state_dir: &Path) -> u64 {
    let p = state_dir.join("instance-marker.json");
    if let Ok(s) = std::fs::read_to_string(p) {
        if let Ok(j) = jsonmini::parse(&s) {
            return j.i("generation").max(0) as u64;
        }
    }
    0
}

pub fn policy_cred_for(inst: &Install, principal: &str, operation: &str) -> Option<String> {
    if principal.is_empty() {
        return None;
    }
    let raw = std::fs::read_to_string(&inst.policy_path).ok()?;
    let root = jsonmini::parse(&raw).ok()?;
    for e in root.arr("entries") {
        if e.s("principal") == principal {
            let ops = e.arr("operations");
            let has_op = ops.iter().any(|o| matches!(o, J::Str(s) if s == operation));
            let cred = e.s("cred");
            if has_op && !cred.is_empty() && !cred.contains(char::is_whitespace) {
                return Some(cred.to_string());
            }
            return None;
        }
    }
    None
}

pub fn fp_lookup(inst: &Install, cred: &str, version: &str, request_id: &str, source: &str, text: &str, timeout_ms: u64) -> Result<(String, u64), String> {
    let body = jsonmini::encode(&jsonmini::obj(vec![
        ("cred", jsonmini::js(cred)),
        ("version", jsonmini::js(version)),
        ("request_id", jsonmini::js(request_id)),
        ("source", jsonmini::js(source)),
        ("text", jsonmini::js(text)),
    ]));
    let t0 = Instant::now();
    let (code, resp) = http::request("POST", inst.port, "/api/fp/v1/lookup", Some(&body), timeout_ms, 8 * 1024 * 1024)?;
    let ms = t0.elapsed().as_millis() as u64;
    if code != 200 {
        return Err(format!("http_{code}"));
    }
    Ok((resp, ms))
}

pub fn fp_capabilities(inst: &Install, cred: &str, version: &str) -> Result<String, String> {
    let body = jsonmini::encode(&jsonmini::obj(vec![
        ("cred", jsonmini::js(cred)),
        ("version", jsonmini::js(version)),
    ]));
    let (code, resp) = http::request("POST", inst.port, "/api/fp/v1/capabilities", Some(&body), 2000, 1024 * 1024)?;
    if code != 200 {
        return Err(format!("http_{code}"));
    }
    Ok(resp)
}

pub fn status_message(st: &str) -> &'static str {
    match st {
        "idle" | "" => "输入英文词、生僻汉字或《论语》词句后按 Enter 查询",
        "loading" => "正在查询…",
        "ok" => "查询完成",
        "not_found" => "未找到词条（未命中）",
        "invalid_input" => "查询不能为空且不超过 512 UTF-8 字节",
        "unauthorized" => "当前调用方未获该来源授权",
        "source_unavailable" => "所选来源索引不可用或服务未就绪",
        "version_mismatch" => "接口版本不兼容",
        "timeout" => "查询超时，请重试",
        _ => "查询失败",
    }
}

pub fn preferred_source(text: &str) -> &'static str {
    for ch in text.chars() {
        let u = ch as u32;
        if (0x3400..=0x2FA1F).contains(&u) || (0x2A700..=0x3134F).contains(&u) || (0xF900..=0xFAFF).contains(&u) {
            return "zh-reference";
        }
    }
    "en-zh"
}

pub fn parse_service_items(resp_json: &str, source: &str) -> (String, Vec<J>, String, String) {
    let trimmed = resp_json.trim();
    let parsed = jsonmini::parse(trimmed);
    let root = match parsed {
        Ok(J::Str(inner)) => jsonmini::parse(&inner).unwrap_or(J::Null),
        Ok(v) => v,
        Err(_) => J::Null,
    };
    let st = root.s("status").to_string();
    let mut items = Vec::new();
    let mut res_ver = String::new();
    if st == "ok" {
        for it in root.arr("items") {
            if items.len() >= 10 {
                break;
            }
            let srcref = it.get("source").cloned().unwrap_or(J::Null);
            if res_ver.is_empty() {
                res_ver = srcref.s("resource_version").to_string();
            }
            let loc = srcref.s("locator");
            let cite = if loc.is_empty() {
                srcref.s("resource_version").to_string()
            } else if srcref.s("resource_version").is_empty() {
                loc.to_string()
            } else {
                format!("{} · {}", loc, srcref.s("resource_version"))
            };
            items.push(jsonmini::obj(vec![
                ("entry_id", jsonmini::js(it.s("entry_id"))),
                ("category", jsonmini::js(it.s("category"))),
                ("head", jsonmini::js(it.s("headword"))),
                ("pos", jsonmini::js(it.s("pos"))),
                ("gloss", jsonmini::js(it.s("gloss"))),
                ("codepoint", jsonmini::js(it.s("codepoint"))),
                ("reading", jsonmini::js(it.s("reading"))),
                ("variants", jsonmini::js(it.s("variants"))),
                ("sentence", jsonmini::js(it.s("sentence"))),
                ("cite", jsonmini::js(&cite)),
                ("lemma_tag", jsonmini::js(it.s("lemma_tag"))),
            ]));
        }
    }
    let _ = source;
    (st, items, res_ver, root.s("principal").to_string())
}
