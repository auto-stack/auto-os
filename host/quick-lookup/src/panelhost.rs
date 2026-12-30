use crate::http;
use crate::install::{self, Install};
use crate::jsonmini::{self, J};
use crate::win32;
use std::collections::BTreeMap;
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicIsize, AtomicU32, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

const APP_AT_SOURCE: &str = include_str!("../../lookup-panel/src/front/app.at");

struct PanelState {
    panel_open: bool,
    generation: u64,
    view_seq: i64,
    hint_seq: i64,
    query_text: String,
    shown_query: String,
    source: String,
    lookup_state: String,
    status_message: String,
    resource_version: String,
    items: Vec<J>,
    copied_hint: String,
    origin_hwnd: isize,
    caller: String,
    closing: bool,
    last_lookup_ms: u64,
    last_ensure_ms: u64,
    last_service_pid: u32,
    intent_t0: BTreeMap<i64, u64>,
    current_intent_seq: i64,
    intent_seq: i64,
    draw_ms: BTreeMap<i64, u64>,
    serve_ms: BTreeMap<i64, u64>,
    close_seq: u64,
    last_focus_returned: bool,
    last_poll_at_ms: u64,
    last_poll_gap_ms: u64,
    last_intent_at_ms: u64,
    last_intent_to_poll_ms: u64,
    last_fg_is_panel: bool,
    last_panel_fg_ms: u64,
    last_intent_srv_ms: u64,
}

impl PanelState {
    fn snapshot(&self, hwnd: isize) -> J {
        let items = J::Arr(self.items.clone());
        let mut draw_obj = BTreeMap::new();
        let mut serve_obj = BTreeMap::new();
        for (k, v) in &self.draw_ms {
            draw_obj.insert(k.to_string(), J::Num(*v as f64));
        }
        for (k, v) in &self.serve_ms {
            serve_obj.insert(k.to_string(), J::Num(*v as f64));
        }
        jsonmini::obj(vec![
            ("ok", J::Bool(true)),
            ("hwnd", J::Str(hwnd.to_string())),
            ("panel_open", J::Bool(self.panel_open)),
            ("panel_open_int", J::Num(if self.panel_open { 1.0 } else { 0.0 })),
            ("generation", J::Num(self.generation as f64)),
            ("view_seq", J::Num(self.view_seq as f64)),
            ("hint_seq", J::Num(self.hint_seq as f64)),
            ("query_text", jsonmini::js(&self.query_text)),
            ("shown_query", jsonmini::js(&self.shown_query)),
            ("source", jsonmini::js(&self.source)),
            ("lookup_state", jsonmini::js(&self.lookup_state)),
            ("status_message", jsonmini::js(&self.status_message)),
            ("resource_version", jsonmini::js(&self.resource_version)),
            ("items", items),
            ("item_count", J::Num(self.items.len() as f64)),
            ("copied_hint", jsonmini::js(&self.copied_hint)),
            ("last_lookup_ms", J::Num(self.last_lookup_ms as f64)),
            ("last_ensure_ms", J::Num(self.last_ensure_ms as f64)),
            ("last_service_pid", J::Num(self.last_service_pid as f64)),
            ("draw_ms", J::Obj(draw_obj)),
            ("serve_ms", J::Obj(serve_obj)),
            ("intent_seq", J::Num(self.intent_seq as f64)),
            ("close_seq", J::Num(self.close_seq as f64)),
            ("last_focus_returned", J::Bool(self.last_focus_returned)),
            ("origin_hwnd", J::Str(self.origin_hwnd.to_string())),
            ("poll_gap_ms", J::Num(self.last_poll_gap_ms as f64)),
            ("intent_to_poll_ms", J::Num(self.last_intent_to_poll_ms as f64)),
        ])
    }
}

pub struct Shared {
    pub inst: Install,
    pub token: String,
    state: Mutex<PanelState>,
    pub shutdown: AtomicBool,
    pub window_hwnd: AtomicIsize,
    pub window_pid: AtomicU32,
    pub child_pid: AtomicU32,
    pub window_spawn_ms: u64,
    pub window_ready_ms: Mutex<u64>,
}

fn is_blank(s: &str) -> bool {
    s.chars().all(|c| c.is_whitespace() || c == '\u{85}' || c == '\u{a0}' || c == '\u{3000}')
}

fn valid_source(s: &str) -> bool {
    s == "en-zh" || s == "zh-reference"
}

fn alloc_free_port() -> u16 {
    for _ in 0..20 {
        if let Ok(l) = TcpListener::bind("127.0.0.1:0") {
            if let Ok(a) = l.local_addr() {
                let p = a.port();
                drop(l);
                if p > 0 {
                    return p;
                }
            }
        }
    }
    0
}

fn stage_app(inst: &Install, token: &str, ctl_port: u16) -> Result<(PathBuf, u16, u16), String> {
    let legacy_panel_at = inst.lookupfp_dir.join("fp_lookup_panel.at");
    if !legacy_panel_at.is_file() {
        return Err(format!("lookupfp panel missing: {}", legacy_panel_at.display()));
    }
    let canonical_panel_at = inst.lookupfp_dir.join("lookup_panel.at");
    if !canonical_panel_at.is_file() {
        return Err(format!("lookup-brick panel missing: {}", canonical_panel_at.display()));
    }
    if !inst.lookupfp_panel_sha256.is_empty() {
        let h = win32::sha256_file(&legacy_panel_at)?;
        if h.to_ascii_lowercase() != inst.lookupfp_panel_sha256 {
            return Err("lookupfp_panel_sha256_mismatch".into());
        }
    }
    let app_dir = inst.state_dir.join("panel-app");
    std::fs::create_dir_all(app_dir.join("src/front")).map_err(|e| e.to_string())?;
    let fp = inst.front_port_hint();
    let bp = inst.back_port_hint();
    let lpath = inst.lookupfp_dir.to_string_lossy().replace('\\', "/").replace('"', "");
    let pac = format!(
        "name: \"quick-lookup-panel\"\nversion: \"1.0.0\"\nscene: \"ui\"\nrender: \"av\"\ntitle: \"{}\"\nwindow: \"720x600\"\nfront_port: {}\nback_port: {}\n\ndep lookup_brick {{\n    path: \"{}\"\n}}\n",
        inst.window_title, fp, bp, lpath
    );
    std::fs::write(app_dir.join("pac.at"), pac).map_err(|e| e.to_string())?;
    std::fs::write(app_dir.join("src/front/app.at"), APP_AT_SOURCE.as_bytes()).map_err(|e| e.to_string())?;
    let cfg = format!(
        "pub fn ctl_url() str {{\n    return \"http://127.0.0.1:{}\"\n}}\n\npub fn ctl_token() str {{\n    return \"{}\"\n}}\n",
        ctl_port, token
    );
    std::fs::write(app_dir.join("src/front/panel_config.at"), cfg).map_err(|e| e.to_string())?;
    Ok((app_dir, fp, bp))
}

trait PortHints {
    fn front_port_hint(&self) -> u16;
    fn back_port_hint(&self) -> u16;
}

impl PortHints for Install {
    fn front_port_hint(&self) -> u16 {
        alloc_free_port()
    }
    fn back_port_hint(&self) -> u16 {
        alloc_free_port()
    }
}

fn write_host_marker(inst: &Install, hwnd: isize, wpid: u32) -> Result<(), String> {
    let raw = inst.raw.get("panel_marker_token");
    let _ = raw;
    let m = jsonmini::obj(vec![
        ("pid", J::Num(std::process::id() as f64)),
        ("hwnd", J::Str(hwnd.to_string())),
        ("window_pid", J::Num(wpid as f64)),
        ("written_at_ms", J::Num(win32::now_ms() as f64)),
    ]);
    win32::atomic_write(&inst.state_dir.join("panel-host-pid.json"), &jsonmini::encode(&m))
}

fn spawn_query(sh: &Arc<Shared>, caller: String, text: String, src: String, gen: u64, t0_ms: u64) {
    let shared = Arc::clone(sh);
    std::thread::spawn(move || {
        let q_start = Instant::now();
        let (st_str, items, res_ver, http_ms, service_pid, ensure_ms, msg_override): (
            String, Vec<J>, String, u64, u32, u64, Option<String>,
        ) = match install::ensure_service(&shared.inst) {
            Err(_e) => {
                let st = "source_unavailable".to_string();
                let msg = "快查服务不可用或对端身份未通过核验".to_string();
                (st, Vec::new(), String::new(), 0, 0, q_start.elapsed().as_millis() as u64, Some(msg))
            }
            Ok(outcome) => {
                let spid = outcome.identity.pid;
                let e_ms = outcome.ensure_ms;
                match install::policy_cred_for(&shared.inst, &caller, "lookup") {
                    None => ("unauthorized".to_string(), Vec::new(), String::new(), 0, spid, e_ms, None),
                    Some(cred) => {
                        let req_id = format!("ql-{}-{}-{}", std::process::id(), gen, win32::now_ms());
                        let r = install::fp_lookup(&shared.inst, &cred, install::INTERFACE_VERSION, &req_id, &src, &text, 3000);
                        drop(cred);
                        match r {
                            Ok((resp_json, http_ms)) => {
                                let (st, items, res_ver, _p) = install::parse_service_items(&resp_json, &src);
                                (st, items, res_ver, http_ms, spid, e_ms, None)
                            }
                            Err(e) => {
                                let st = if e == "timeout" { "timeout" } else { "source_unavailable" };
                                (st.to_string(), Vec::new(), String::new(), q_start.elapsed().as_millis() as u64, spid, e_ms, None)
                            }
                        }
                    }
                }
            }
        };
        let count = items.len();
        let mut applied = false;
        {
            let mut guard = shared.state.lock().unwrap();
            if guard.panel_open && guard.generation == gen && guard.source == src {
                guard.lookup_state = st_str.clone();
                guard.status_message = msg_override.unwrap_or_else(|| install::status_message(&st_str).to_string());
                guard.shown_query = text;
                guard.items = items;
                if !res_ver.is_empty() {
                    guard.resource_version = res_ver;
                }
                guard.last_lookup_ms = http_ms;
                guard.last_ensure_ms = ensure_ms;
                guard.last_service_pid = service_pid;
                guard.view_seq += 1;
                let k_cur = guard.current_intent_seq;
                guard.intent_t0.insert(k_cur, t0_ms);
                if guard.intent_t0.len() > 256 {
                    if let Some(k) = guard.intent_t0.keys().next().copied() {
                        guard.intent_t0.remove(&k);
                    }
                }
                applied = true;
            }
        }

        println!(
            "lookup_panel_metric source={} status={} count={} http_ms={} ensure_ms={} service_pid={} applied={}",
            src, st_str, count, http_ms, ensure_ms, service_pid, applied
        );
    });
}

fn focus_return_decide(sh: &Arc<Shared>, hwnd: isize, origin_hwnd: isize, expected_window_pid: u32) -> (bool, bool, isize) {
    let fg_before = win32::foreground_hwnd();
    let mut lookup_owns = false;
    if hwnd != 0 && win32::is_window(hwnd) {
        lookup_owns = fg_before == hwnd || win32::root_owner(fg_before) == win32::root_owner(hwnd);
    }
    if !lookup_owns && expected_window_pid != 0 && fg_before != 0 {
        lookup_owns = win32::window_pid(fg_before) == expected_window_pid;
    }
    if !lookup_owns {
        let g = sh.state.lock().unwrap();
        if g.last_panel_fg_ms > 0 && win32::now_ms().saturating_sub(g.last_panel_fg_ms) < 350 {
            lookup_owns = true;
        }
    }
    (lookup_owns, origin_hwnd != 0 && win32::is_window(origin_hwnd), fg_before)
}

fn fg_after_now() -> isize {
    win32::foreground_hwnd()
}

fn perform_close(sh: &Arc<Shared>) -> (bool, u64, isize) {
    let (origin_hwnd, close_seq, hwnd, wpid) = {
        let mut g = sh.state.lock().unwrap();
        g.closing = true;
        g.panel_open = false;
        g.generation += 1;
        g.view_seq += 1;
        g.query_text.clear();
        g.shown_query.clear();
        g.items.clear();
        g.copied_hint.clear();
        g.lookup_state = "idle".to_string();
        g.status_message = install::status_message("idle").to_string();
        g.close_seq += 1;
        (g.origin_hwnd, g.close_seq, sh.window_hwnd.load(Ordering::Relaxed), sh.window_pid.load(Ordering::Relaxed))
    };
    let (owns_fg, origin_valid, fg_before) = focus_return_decide(sh, hwnd, origin_hwnd, wpid);
    let mut focus_returned = false;
    if owns_fg && origin_valid {
        focus_returned = win32::focus_window(origin_hwnd);
    }
    if hwnd != 0 {
        win32::close_window(hwnd);
    }
    std::thread::sleep(Duration::from_millis(120));
    if focus_returned && (fg_after_now() != origin_hwnd) {
        focus_returned = win32::focus_window(origin_hwnd);
    }
    let fg_after = win32::foreground_hwnd();
    {
        let mut g = sh.state.lock().unwrap();
        g.last_focus_returned = focus_returned;
    }
    let evidence = jsonmini::obj(vec![
        ("close_seq", J::Num(close_seq as f64)),
        ("origin_hwnd", J::Str(origin_hwnd.to_string())),
        ("panel_hwnd", J::Str(hwnd.to_string())),
        ("owns_foreground", J::Bool(owns_fg)),
        ("origin_valid", J::Bool(origin_valid)),
        ("focus_before", J::Str(fg_before.to_string())),
        ("focus_after", J::Str(fg_after.to_string())),
        ("focus_returned", J::Bool(focus_returned)),
        ("at_ms", J::Num(win32::now_ms() as f64)),
    ]);
    let _ = win32::atomic_write(&sh.inst.state_dir.join("last-focus.json"), &jsonmini::encode(&evidence));
    (focus_returned, close_seq, fg_after)
}

fn control_auth(sh: &Shared, body: &str) -> bool {
    if let Ok(j) = jsonmini::parse(body) {
        j.s("token") == sh.token
    } else {
        false
    }
}

fn handle_control(sh: &Arc<Shared>, stream: &mut TcpStream) {
    let req = match http::read_control_request(stream) {
        Ok(r) => r,
        Err(_) => return,
    };
    let body = req.body.as_str();
    match req.path.as_str() {
        "/health" => {
            if !control_auth(sh, body) {
                let _ = http::write_control_response(stream, 403, "{\"ok\":false,\"error\":\"bad_token\"}");
                return;
            }
            let hwnd = sh.window_hwnd.load(Ordering::Relaxed);
            let accepting = !sh.shutdown.load(Ordering::Relaxed)
                && !sh.state.lock().map(|g| g.closing).unwrap_or(true);
            let resp = jsonmini::encode(&jsonmini::obj(vec![
                ("ok", J::Bool(true)),
                ("pid", J::Num(std::process::id() as f64)),
                ("accepting", J::Bool(accepting)),
                ("hwnd", J::Str(hwnd.to_string())),
                ("window_ready", J::Bool(hwnd != 0 && win32::is_window(hwnd))),
            ]));
            let _ = http::write_control_response(stream, 200, &resp);
        }
        "/observe" => {
            if !control_auth(sh, body) {
                let _ = http::write_control_response(stream, 403, "{\"ok\":false}");
                return;
            }
            let hwnd = sh.window_hwnd.load(Ordering::Relaxed);
            let snap = {
                let g = sh.state.lock().unwrap();
                g.snapshot(hwnd)
            };
            let resp = jsonmini::encode(&snap);
            let _ = http::write_control_response(stream, 200, &resp);
        }
        "/state" => {
            if !control_auth(sh, body) {
                let _ = http::write_control_response(stream, 403, "{\"ok\":false}");
                return;
            }
            let hwnd = sh.window_hwnd.load(Ordering::Relaxed);
            let snap = {
                let mut g = sh.state.lock().unwrap();
                let now = win32::now_ms();
                if g.last_poll_at_ms > 0 {
                    g.last_poll_gap_ms = now.saturating_sub(g.last_poll_at_ms);
                }
                g.last_poll_at_ms = now;
                if g.last_intent_at_ms > 0 {
                    g.last_intent_to_poll_ms = now.saturating_sub(g.last_intent_at_ms);
                }
                let iseq_now = g.current_intent_seq;
                if iseq_now > 0 && g.lookup_state != "loading" && !g.serve_ms.contains_key(&iseq_now) {
                    if let Some(t0) = g.intent_t0.get(&iseq_now).copied() {
                        let sms = now.saturating_sub(t0);
                        g.serve_ms.insert(iseq_now, sms);
                        println!("lookup_serve_metric intent_seq={} serve_ms={} state={} svc_pid={}", iseq_now, sms, g.lookup_state, g.last_service_pid);
                    }
                }
                g.snapshot(hwnd)
            };
            let resp = jsonmini::encode(&snap);
            let _ = http::write_control_response(stream, 200, &resp);
        }
        "/intent" => {
            if !control_auth(sh, body) {
                let _ = http::write_control_response(stream, 403, "{\"ok\":false,\"status\":\"bad_token\"}");
                return;
            }
            let j = jsonmini::parse(body).unwrap_or(J::Null);
            let caller = j.s("caller").to_string();
            if install::policy_cred_for(&sh.inst, &caller, "lookup").is_none() {
                let _ = http::write_control_response(stream, 200, "{\"ok\":false,\"status\":\"unauthorized\"}");
                return;
            }
            let closing_now = sh.shutdown.load(Ordering::Relaxed)
                || sh.state.lock().map(|g| g.closing).unwrap_or(true);
            if closing_now {
                let _ = http::write_control_response(stream, 409, "{\"ok\":false,\"status\":\"closing\"}");
                return;
            }
            let text = j.s("text").to_string();
            let source_in = j.s("source");
            let src = if valid_source(source_in) { source_in.to_string() } else { install::preferred_source(&text).to_string() };
            let origin_hwnd = j.s("origin_hwnd").parse::<isize>().unwrap_or(0);
            let t0 = if j.i("t0_ms") > 0 { j.i("t0_ms") as u64 } else { win32::now_ms() };
            println!("panel_intent_recv caller={} src={} t0_ms={} now_ms={}", caller, src, t0, win32::now_ms());
            let (gen, vs, intent_seq) = {
                let mut g = sh.state.lock().unwrap();
                g.panel_open = true;
                g.closing = false;
                g.caller = caller.clone();
                g.query_text = text.clone();
                g.source = src.clone();
                g.items.clear();
                g.shown_query.clear();
                g.copied_hint.clear();
                if origin_hwnd != 0 {
                    g.origin_hwnd = origin_hwnd;
                }
                g.generation += 1;
                g.view_seq += 1;
                g.intent_seq += 1;
                g.current_intent_seq = g.intent_seq;
                let k_cur = g.current_intent_seq;
                g.intent_t0.insert(k_cur, t0);
                g.last_intent_at_ms = win32::now_ms();
                g.last_intent_srv_ms = win32::now_ms();
                let gen = g.generation;
                let vs = g.view_seq;
                if text.trim().is_empty() || is_blank(&text) {
                    g.lookup_state = "invalid_input".to_string();
                    g.status_message = install::status_message("invalid_input").to_string();
                    if let Some(ms) = g.intent_t0.get(&g.current_intent_seq).copied() {
                        let k_cur = g.current_intent_seq;
                        g.draw_ms.insert(k_cur, win32::now_ms().saturating_sub(ms));
                    }
                } else {
                    g.lookup_state = "loading".to_string();
                    g.status_message = install::status_message("loading").to_string();
                }
                (gen, vs, g.intent_seq)
            };
            if is_blank(&text) || text.trim().is_empty() {
                // Zero query body for blank text; state already reflects explicit invalid_input hint.
            } else {
                spawn_query(sh, caller, text, src, gen, t0);
            }
            {
                let sh_focus = Arc::clone(sh);
                std::thread::spawn(move || {
                    focus_panel_window(&sh_focus);
                });
            }
            let resp = jsonmini::encode(&jsonmini::obj(vec![
                ("ok", J::Bool(true)),
                ("status", jsonmini::js("accepted")),
                ("view_seq", J::Num(vs as f64)),
                ("intent_seq", J::Num(intent_seq as f64)),
                ("generation", J::Num(gen as f64)),
            ]));
            let _ = http::write_control_response(stream, 200, &resp);
        }
        "/ui" => {
            if !control_auth(sh, body) {
                let _ = http::write_control_response(stream, 403, "{\"ok\":false}");
                return;
            }
            let j = jsonmini::parse(body).unwrap_or(J::Null);
            let action = j.s("action");
            match action {
                "edit" => {
                    let v = j.s("value").to_string();
                    {
                        let mut g = sh.state.lock().unwrap();
                        g.query_text = v;
                        g.generation += 1;
                    }
                    let _ = http::write_control_response(stream, 200, "{\"ok\":true}");
                }
                "submit" => {
                    let v = j.s("value").to_string();
                    let (gen, src, caller, t0) = {
                        let mut g = sh.state.lock().unwrap();
                        g.panel_open = true;
                        g.query_text = v.clone();
                        g.generation += 1;
                        g.intent_seq += 1;
                        g.current_intent_seq = g.intent_seq;
                        let t0_sub = j.i("t0_ms");
                        let k_cur = g.current_intent_seq;
                        g.intent_t0.insert(k_cur, if t0_sub > 0 { t0_sub as u64 } else { win32::now_ms() });
                        let gen = g.generation;
                        if v.trim().is_empty() || is_blank(&v) {
                            g.lookup_state = "invalid_input".to_string();
                            g.status_message = install::status_message("invalid_input").to_string();
                            g.items.clear();
                            g.shown_query.clear();
                            g.view_seq += 1;
                        } else {
                            g.lookup_state = "loading".to_string();
                            g.status_message = install::status_message("loading").to_string();
                            g.view_seq += 1;
                        }
                        (gen, g.source.clone(), g.caller.clone(), win32::now_ms())
                    };
                    if !v.trim().is_empty() && !is_blank(&v) {
                        let t0 = if j.i("t0_ms") > 0 { j.i("t0_ms") as u64 } else { t0 };
                        let _ = t0;
                        spawn_query(sh, caller, v, src, gen, t0);
                    }
                    let _ = http::write_control_response(stream, 200, "{\"ok\":true}");
                }
                "source" => {
                    let s = j.s("value");
                    if valid_source(s) {
                        let mut g = sh.state.lock().unwrap();
                        g.source = s.to_string();
                        g.generation += 1;
                        g.items.clear();
                        g.shown_query.clear();
                        g.lookup_state = "idle".to_string();
                        g.status_message = install::status_message("idle").to_string();
                        g.view_seq += 1;
                    }
                    let _ = http::write_control_response(stream, 200, "{\"ok\":true}");
                }
                "copy" => {
                    let v = j.s("value").to_string();
                    let hwnd = sh.window_hwnd.load(Ordering::Relaxed);
                    let r = win32::set_clipboard_text(&v, hwnd);
                    {
                        let mut g = sh.state.lock().unwrap();
                        if r.is_ok() {
                            g.copied_hint = format!("已复制：{}", v);
                            g.hint_seq += 1;
                        }
                    }
                    let ok_str = if r.is_ok() { "true" } else { "false" };
                    let resp = format!("{{\"ok\":{},\"error\":{}}}", ok_str, jsonmini::quote(&r.err().unwrap_or_default()));
                    let _ = http::write_control_response(stream, 200, &resp);
                }
                "drawn" => {
                    let vs = j.i("view_seq");
                    let mut recorded = false;
                    {
                        let mut g = sh.state.lock().unwrap();
                        if vs == g.view_seq && g.current_intent_seq > 0 && !g.draw_ms.contains_key(&g.current_intent_seq) && g.lookup_state != "loading" {
                            if let Some(t0) = g.intent_t0.get(&g.current_intent_seq).copied() {
                                let now = win32::now_ms();
                                let ms = now.saturating_sub(t0);
                                let k_cur = g.current_intent_seq;
                                g.draw_ms.insert(k_cur, ms);
                                recorded = true;
                            }
                        }
                    }
                    if recorded {
                        let (ms, state_name, iseq) = {
                            let g = sh.state.lock().unwrap();
                            (g.draw_ms.get(&g.current_intent_seq).copied().unwrap_or(0), g.lookup_state.clone(), g.current_intent_seq)
                        };
                        println!("lookup_draw_metric intent_seq={} ms={} state={} hwnd={} rel_srv={}", iseq, ms, state_name, sh.window_hwnd.load(Ordering::Relaxed), ms);
                    }
                    let _ = http::write_control_response(stream, 200, "{\"ok\":true}");
                }
                "close" => {
                    let (focus_returned, close_seq, _fg) = perform_close(sh);
                    let resp = jsonmini::encode(&jsonmini::obj(vec![
                        ("ok", J::Bool(true)),
                        ("focus_returned", J::Bool(focus_returned)),
                        ("close_seq", J::Num(close_seq as f64)),
                    ]));
                    let _ = http::write_control_response(stream, 200, &resp);
                    let _ = stream.flush_tcp();
                    sh.shutdown.store(true, Ordering::Relaxed);
                }
                _ => {
                    let _ = http::write_control_response(stream, 200, "{\"ok\":false,\"error\":\"unknown_action\"}");
                }
            }
        }
        _ => {
            let _ = http::write_control_response(stream, 404, "{\"ok\":false}");
        }
    }
}

trait FlushTcp {
    fn flush_tcp(&mut self) -> std::io::Result<()>;
}

impl FlushTcp for TcpStream {
    fn flush_tcp(&mut self) -> std::io::Result<()> {
        use std::io::Write;
        self.flush()
    }
}

fn focus_panel_window(sh: &Shared) {
    let hwnd = sh.window_hwnd.load(Ordering::Relaxed);
    if hwnd != 0 && win32::is_window(hwnd) {
        win32::focus_window(hwnd);
    }
}

pub fn run_panel_host(install_path: &Path) -> Result<(), String> {
    let inst = Install::load(install_path)?;
    std::fs::create_dir_all(&inst.state_dir).map_err(|e| e.to_string())?;
    let _lifetime_lock = match win32::ExclusiveLock::try_acquire(&inst.state_dir.join("panel-host.lifetime.lock")) {
        Some(l) => l,
        None => {
            println!("panel-host duplicate instance refused");
            return Ok(());
        }
    };
    let listener = TcpListener::bind("127.0.0.1:0").map_err(|e| format!("bind control port: {e}"))?;
    let ctl_port = listener.local_addr().map_err(|e| e.to_string())?.port();
    listener.set_nonblocking(true).map_err(|e| e.to_string())?;

    let token = win32::random_hex(24);
    let (app_dir, front_port, back_port) = stage_app(&inst, &token, ctl_port)?;

    let log_file = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(inst.state_dir.join("panel-window.log"))
        .map_err(|e| e.to_string())?;
    let err_file = log_file.try_clone().map_err(|e| e.to_string())?;
    let mut cmd = Command::new(&inst.auto_exe);
    cmd.args(["run", "-r", "av", "-B", &back_port.to_string(), "-F", &front_port.to_string()])
        .current_dir(&app_dir)
        .env_remove("AUTOUI_MCP_PORT")
        .env_remove("AUTO_LOOKUP_FP_CRED")
        .stdout(Stdio::from(log_file))
        .stderr(Stdio::from(err_file));
    if inst.panel_mcp_port != 0 {
        cmd.env("AUTOUI_MCP_PORT", inst.panel_mcp_port.to_string());
    } else if let Ok(mp) = std::env::var("QL_PANEL_MCP_PORT") {
        if !mp.trim().is_empty() && mp.trim() != "0" {
            cmd.env("AUTOUI_MCP_PORT", mp.trim());
        }
    }
    #[cfg(windows)]
    cmd.creation_flags(0x00000008 | 0x00000200 | 0x08000000);
    let child = cmd.spawn().map_err(|e| format!("spawn panel window: {e}"))?;
    let child_pid = child.id();
    drop(child);

    let shared = Arc::new(Shared {
        inst: inst.clone(),
        token: token.clone(),
        state: Mutex::new(PanelState {
            panel_open: false,
            generation: 0,
            view_seq: 0,
            hint_seq: 0,
            query_text: String::new(),
            shown_query: String::new(),
            source: "en-zh".to_string(),
            lookup_state: "idle".to_string(),
            status_message: install::status_message("idle").to_string(),
            resource_version: install::INTERFACE_VERSION.to_string(),
            items: Vec::new(),
            copied_hint: String::new(),
            origin_hwnd: win32::foreground_hwnd(),
            caller: String::new(),
            closing: false,
            last_lookup_ms: 0,
            last_ensure_ms: 0,
            last_service_pid: 0,
            intent_t0: BTreeMap::new(),
            current_intent_seq: 0,
            intent_seq: 0,
            draw_ms: BTreeMap::new(),
            serve_ms: BTreeMap::new(),
            close_seq: 0,
            last_focus_returned: false,
            last_poll_at_ms: 0,
            last_poll_gap_ms: 0,
            last_intent_at_ms: 0,
            last_intent_to_poll_ms: 0,
            last_fg_is_panel: false,
            last_panel_fg_ms: 0,
            last_intent_srv_ms: 0,
        }),
        shutdown: AtomicBool::new(false),
        window_hwnd: AtomicIsize::new(0),
        window_pid: AtomicU32::new(0),
        child_pid: AtomicU32::new(child_pid),
        window_spawn_ms: win32::now_ms(),
        window_ready_ms: Mutex::new(0),
    });

    let marker = jsonmini::encode(&jsonmini::obj(vec![
        ("pid", J::Num(std::process::id() as f64)),
        ("port", J::Num(ctl_port as f64)),
        ("token", jsonmini::js(&token)),
        ("child_pid", J::Num(child_pid as f64)),
        ("started_at_ms", J::Num(win32::now_ms() as f64)),
    ]));
    win32::atomic_write(&inst.state_dir.join("panel-host.json"), &marker)?;

    let sup = Arc::clone(&shared);
    std::thread::spawn(move || {
        let mut ever_seen = false;
        let start = Instant::now();
        while !sup.shutdown.load(Ordering::Relaxed) {
            let mut hwnd = sup.window_hwnd.load(Ordering::Relaxed);
            if hwnd == 0 {
                let found = win32::find_descendant_window_by_title(child_pid, &sup.inst.window_title);
                if found != 0 {
                    sup.window_hwnd.store(found, Ordering::Relaxed);
                    sup.window_pid.store(win32::window_pid(found), Ordering::Relaxed);
                    hwnd = found;
                    ever_seen = true;
                    let ready_ms = win32::now_ms().saturating_sub(sup.window_spawn_ms);
                    if let Ok(mut g) = sup.window_ready_ms.lock() {
                        *g = ready_ms;
                    }
                    println!("panel_window_ready hwnd={} window_ms={}", hwnd, ready_ms);
                    focus_panel_window(&sup);
                }
            }
            if hwnd != 0 {
                let fg_now = win32::foreground_hwnd();
                let fg_is_p = fg_now == hwnd || (fg_now != 0 && win32::window_pid(fg_now) == win32::window_pid(hwnd) && win32::window_pid(hwnd) != 0);
                let mut g = sup.state.lock().unwrap();
                g.last_fg_is_panel = fg_is_p;
                if fg_is_p { g.last_panel_fg_ms = win32::now_ms(); }
            }
            if hwnd != 0 && ever_seen && !win32::is_window(hwnd) {
                let g = sup.state.lock().unwrap();
                let closing = g.closing;
                drop(g);
                if !closing {
                    perform_close(&sup);
                }
                sup.shutdown.store(true, Ordering::Relaxed);
                break;
            }
            if !ever_seen && start.elapsed() > Duration::from_millis(60000) {
                sup.shutdown.store(true, Ordering::Relaxed);
                break;
            }
            std::thread::sleep(Duration::from_millis(60));
        }
    });

    let t0 = Instant::now();
    loop {
        if shared.shutdown.load(Ordering::Relaxed) {
            break;
        }
        if t0.elapsed() > Duration::from_secs(12 * 3600) {
            break;
        }
        match listener.accept() {
            Ok((mut stream, _)) => {
                let _ = stream.set_nonblocking(false);
                let sh_conn = Arc::clone(&shared);
                std::thread::spawn(move || {
                    handle_control(&sh_conn, &mut stream);
                    use std::io::Write;
                    let _ = stream.flush();
                });
            }
            Err(ref e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                std::thread::sleep(Duration::from_millis(15));
            }
            Err(_) => {
                std::thread::sleep(Duration::from_millis(25));
            }
        }
    }

    cleanup_panel_process(&shared);
    Ok(())
}

pub fn cleanup_panel_process(sh: &Shared) {
    let hwnd = sh.window_hwnd.load(Ordering::Relaxed);
    if win32::is_window(hwnd) {
        win32::close_window(hwnd);
        std::thread::sleep(Duration::from_millis(150));
    }
    if win32::is_window(hwnd) {
        let wpid = win32::window_pid(hwnd);
        if wpid != 0 {
            let _ = Command::new("taskkill").args(["/PID", &wpid.to_string(), "/T", "/F"]).output();
        }
    }
    let cpid = sh.child_pid.load(Ordering::Relaxed);
    if cpid != 0 && win32::pid_alive(cpid) {
        let _ = Command::new("taskkill").args(["/PID", &cpid.to_string(), "/T", "/F"]).output();
    }
    let marker_path = sh.inst.state_dir.join("panel-host.json");
    if let Ok(s) = std::fs::read_to_string(&marker_path) {
        if let Ok(j) = jsonmini::parse(&s) {
            if j.i("pid") as u32 == std::process::id() {
                let _ = std::fs::remove_file(&marker_path);
            }
        }
    }
    let _ = write_host_marker(&sh.inst, 0, 0);
}
