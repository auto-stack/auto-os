use std::io::{Read, Write};
use std::net::TcpStream;
use std::path::Path;
use std::time::Duration;
use auto_ui_runtime::ui::osconfig_daemon::{resolve_manifest_host_shared_for_app, ManifestHostResolution};

fn http_post(port: u16, path: &str, body: &str) -> String {
    let addr = format!("127.0.0.1:{}", port);
    if let Ok(mut s) = TcpStream::connect(addr) {
        let _ = s.set_read_timeout(Some(Duration::from_secs(3)));
        let _ = s.set_write_timeout(Some(Duration::from_secs(3)));
        let req = format!("POST {} HTTP/1.1\r\nHost: 127.0.0.1:{}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}", path, port, body.len(), body);
        let _ = s.write_all(req.as_bytes());
        let mut out = Vec::new();
        let _ = s.read_to_end(&mut out);
        let txt = String::from_utf8_lossy(&out).to_string();
        if let Some(p) = txt.find("\r\n\r\n") {
            return txt[p+4..].trim().to_string();
        }
    }
    String::new()
}

fn extract_str(json: &str, key: &str) -> String {
    let needle = format!("\"{}\"", key);
    if let Some(i) = json.find(&needle) {
        let rest = &json[i + needle.len()..];
        if let Some(c) = rest.find(':') {
            let v = rest[c+1..].trim_start();
            if let Some(endq) = v.strip_prefix('"') {
                if let Some(end2) = endq.find('"') {
                    return endq[..end2].to_string();
                }
            }
        }
    }
    String::new()
}

#[link(name = "kernel32")]
extern "system" {
    fn GetStdHandle(n: i32) -> isize;
    fn SetHandleInformation(h: isize, mask: u32, flags: u32) -> i32;
}
fn clear_inherit() {
    unsafe {
        for code in [-10i32, -11i32, -12i32] {
            let h = GetStdHandle(code);
            if h != 0 && h != -1 { SetHandleInformation(h, 1, 0); }
        }
    }
}
fn out_line(s: String) {
    let args: Vec<String> = std::env::args().collect();
    if args.len() > 4 {
        let _ = std::fs::write(&args[4], &s);
    }
}
fn main() {
    clear_inherit();
    let args: Vec<String> = std::env::args().collect();
    let manifest_root = &args[1];
    let name = &args[2];
    let consumer = &args[3];
    std::env::set_var("AUTO_OS_ROOT", manifest_root);
    let res = resolve_manifest_host_shared_for_app(Path::new(manifest_root), name, consumer, Duration::from_millis(10000));
    match res {
        ManifestHostResolution::Ready { url, env } => {
            let cred_env = env.credential_env.clone().unwrap_or_default();
            let mut cred = String::new();
            let mut safe_entries = Vec::new();
            for (k, v) in &env.entries {
                if k == &cred_env || k.contains("CRED") {
                    cred = v.clone();
                    safe_entries.push(format!("{}=<present:{}>", k, v.len()));
                } else {
                    safe_entries.push(format!("{}={}", k, v));
                }
            }
            let port: u16 = url.rsplit(':').next().and_then(|s| s.parse().ok()).unwrap_or(0);
            let body = format!("{{\"cred\":\"{}\",\"version\":\"quick-lookup.fpack/1\",\"request_id\":\"autoui-probe-1\",\"source\":\"en-zh\",\"text\":\"bank\"}}", cred);
            cred.clear();
            let resp = http_post(port, "/api/fp/v1/lookup", &body);
            let st = extract_str(&resp, "status");
            let princ = extract_str(&resp, "principal");
            out_line(format!("READY|{}|verified={}|{}|principal={}|status={}", url, if env.verified_instance.is_some() { 1 } else { 0 }, safe_entries.join(";"), princ, st));
        }
        ManifestHostResolution::Invalid(r) => out_line(format!("INVALID|{}", r.replace('|', "/"))),
        ManifestHostResolution::Offline(r) => out_line(format!("OFFLINE|{}", r.replace('|', "/"))),
        ManifestHostResolution::NotDeclared => out_line("NOT_DECLARED".to_string()),
    }
}
