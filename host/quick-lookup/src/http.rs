use crate::jsonmini::{self, J};
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::time::Duration;

fn read_response(stream: &mut TcpStream, max_body: usize) -> Result<(u16, String), String> {
    let mut data = Vec::new();
    let mut tmp = [0u8; 8192];
    let header_end;
    loop {
        let n = stream.read(&mut tmp).map_err(|e| {
            if e.kind() == std::io::ErrorKind::WouldBlock || e.kind() == std::io::ErrorKind::TimedOut {
                "timeout".to_string()
            } else {
                format!("read err: {e}")
            }
        })?;
        if n == 0 {
            return Err("eof before headers".into());
        }
        data.extend_from_slice(&tmp[..n]);
        if data.len() > 65536 {
            return Err("headers too large".into());
        }
        if let Some(pos) = data.windows(4).position(|w| w == b"\r\n\r\n") {
            header_end = pos + 4;
            break;
        }
    }
    let head = String::from_utf8_lossy(&data[..header_end]).to_string();
    let mut lines = head.split("\r\n");
    let status_line = lines.next().unwrap_or("");
    let status: u16 = status_line.split_whitespace().nth(1).and_then(|s| s.parse().ok()).ok_or("bad status line")?;
    let mut content_length: Option<usize> = None;
    let mut chunked = false;
    for line in lines {
        if let Some((k, v)) = line.split_once(':') {
            let kl = k.trim().to_ascii_lowercase();
            let vv = v.trim().to_ascii_lowercase();
            if kl == "content-length" {
                content_length = vv.parse().ok();
            } else if kl == "transfer-encoding" && vv.contains("chunked") {
                chunked = true;
            }
        }
    }
    let mut body = data[header_end..].to_vec();
    if let Some(cl) = content_length {
        while body.len() < cl {
            if body.len() > max_body {
                return Err("body too large".into());
            }
            let n = stream.read(&mut tmp).map_err(|e| {
                if e.kind() == std::io::ErrorKind::WouldBlock || e.kind() == std::io::ErrorKind::TimedOut {
                    "timeout".to_string()
                } else {
                    format!("body read err: {e}")
                }
            })?;
            if n == 0 {
                break;
            }
            body.extend_from_slice(&tmp[..n]);
        }
        body.truncate(cl);
    } else if chunked {
        while !body.windows(5).any(|w| w == b"0\r\n\r\n") {
            if body.len() > max_body {
                return Err("chunk body too large".into());
            }
            let n = stream.read(&mut tmp).map_err(|_| "chunk read err".to_string())?;
            if n == 0 {
                break;
            }
            body.extend_from_slice(&tmp[..n]);
        }
        body = decode_chunks(&body)?;
    } else {
        loop {
            let n = stream.read(&mut tmp).map_err(|_| "eof body err".to_string())?;
            if n == 0 {
                break;
            }
            body.extend_from_slice(&tmp[..n]);
            if body.len() > max_body {
                return Err("body too large".into());
            }
        }
    }
    Ok((status, String::from_utf8(body).map_err(|_| "body utf8")?))
}

fn decode_chunks(raw: &[u8]) -> Result<Vec<u8>, String> {
    let mut out = Vec::new();
    let mut pos = 0usize;
    while pos < raw.len() {
        let line_end = raw[pos..].windows(2).position(|w| w == b"\r\n").ok_or("chunk size line")?;
        let hexs = String::from_utf8_lossy(&raw[pos..pos + line_end]);
        let hex_clean = hexs.split(';').next().unwrap_or("").trim();
        let size = usize::from_str_radix(hex_clean, 16).map_err(|_| "chunk hex")?;
        pos += line_end + 2;
        if size == 0 {
            break;
        }
        if pos + size > raw.len() {
            return Err("chunk data eof".into());
        }
        out.extend_from_slice(&raw[pos..pos + size]);
        pos += size + 2;
    }
    Ok(out)
}

pub fn request(method: &str, port: u16, path: &str, body: Option<&str>, timeout_ms: u64, max_body: usize) -> Result<(u16, String), String> {
    let addr: SocketAddr = ([127, 0, 0, 1], port).into();
    let dur = Duration::from_millis(timeout_ms.max(50));
    let mut stream = TcpStream::connect_timeout(&addr, dur).map_err(|e| {
        if e.kind() == std::io::ErrorKind::TimedOut {
            "timeout".to_string()
        } else {
            "no_listener".to_string()
        }
    })?;
    stream.set_read_timeout(Some(dur)).map_err(|e| e.to_string())?;
    stream.set_write_timeout(Some(dur)).map_err(|e| e.to_string())?;
    stream.set_nodelay(true).ok();
    let b = body.unwrap_or("");
    let req = format!(
        "{} {} HTTP/1.1\r\nHost: 127.0.0.1:{}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
        method,
        path,
        port,
        b.len(),
        b
    );
    stream.write_all(req.as_bytes()).map_err(|e| format!("write: {e}"))?;
    read_response(&mut stream, max_body)
}

pub fn get_health(port: u16, timeout_ms: u64) -> Result<(u16, J), String> {
    let (code, body) = request("GET", port, "/api/health", None, timeout_ms, 16384)?;
    if code != 200 {
        return Err(format!("health http {code}"));
    }
    let j = jsonmini::parse(body.trim()).map_err(|e| format!("health json: {e}"))?;
    if let J::Str(inner) = j {
        let j2 = jsonmini::parse(&inner).map_err(|e| format!("health inner json: {e}"))?;
        return Ok((code, j2));
    }
    Ok((code, j))
}

pub struct ControlRequest {
    pub path: String,
    pub body: String,
}

pub fn read_control_request(stream: &mut TcpStream) -> Result<ControlRequest, String> {
    stream.set_read_timeout(Some(Duration::from_millis(3000))).map_err(|e| e.to_string())?;
    stream.set_write_timeout(Some(Duration::from_millis(3000))).map_err(|e| e.to_string())?;
    let mut data = Vec::new();
    let mut tmp = [0u8; 4096];
    let header_end;
    loop {
        let n = stream.read(&mut tmp).map_err(|e| format!("ctl read: {e}"))?;
        if n == 0 {
            return Err("ctl eof".into());
        }
        data.extend_from_slice(&tmp[..n]);
        if data.len() > 65536 {
            return Err("ctl headers too large".into());
        }
        if let Some(pos) = data.windows(4).position(|w| w == b"\r\n\r\n") {
            header_end = pos + 4;
            break;
        }
    }
    let head = String::from_utf8_lossy(&data[..header_end]).to_string();
    let mut lines = head.split("\r\n");
    let first = lines.next().unwrap_or("");
    let path = first.split_whitespace().nth(1).unwrap_or("").to_string();
    let mut cl = 0usize;
    for line in lines {
        if let Some((k, v)) = line.split_once(':') {
            if k.trim().eq_ignore_ascii_case("content-length") {
                cl = v.trim().parse().unwrap_or(0);
            }
        }
    }
    if cl > 4 * 1024 * 1024 {
        return Err("ctl body too large".into());
    }
    let mut body = data[header_end..].to_vec();
    while body.len() < cl {
        let n = stream.read(&mut tmp).map_err(|e| format!("ctl body: {e}"))?;
        if n == 0 {
            break;
        }
        body.extend_from_slice(&tmp[..n]);
    }
    body.truncate(cl);
    Ok(ControlRequest { path, body: String::from_utf8_lossy(&body).to_string() })
}

pub fn write_control_response(stream: &mut TcpStream, status: u16, json: &str) -> Result<(), String> {
    let reason = if status == 200 { "OK" } else { "Bad Request" };
    let head = format!(
        "HTTP/1.1 {} {}\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
        status,
        reason,
        json.as_bytes().len()
    );
    stream.write_all(head.as_bytes()).map_err(|e| e.to_string())?;
    stream.write_all(json.as_bytes()).map_err(|e| e.to_string())
}
