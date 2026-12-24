#![allow(non_snake_case, non_camel_case_types, dead_code)]

use std::ffi::OsStr;
use std::os::windows::ffi::OsStrExt;
use std::path::{Path, PathBuf};
use std::ptr;

type HANDLE = isize;
type HWND = isize;
type HGLOBAL = isize;

#[repr(C)]
struct FILETIME {
    dwLowDateTime: u32,
    dwHighDateTime: u32,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct MIB_TCPROW_OWNER_PID {
    dwState: u32,
    dwLocalAddr: u32,
    dwLocalPort: u32,
    dwRemoteAddr: u32,
    dwRemotePort: u32,
    dwOwningPid: u32,
}

#[link(name = "kernel32")]
extern "system" {
    fn CreateFileW(name: *const u16, access: u32, share: u32, sa: *mut core::ffi::c_void, disp: u32, flags: u32, tmpl: HANDLE) -> HANDLE;
    fn CloseHandle(h: HANDLE) -> i32;
    fn GetStdHandle(nStdHandle: i32) -> HANDLE;
    fn SetHandleInformation(hObject: HANDLE, dwMask: u32, dwFlags: u32) -> i32;
    fn CreateToolhelp32Snapshot(flags: u32, pid: u32) -> HANDLE;
    fn Process32FirstW(snap: HANDLE, entry: *mut ProcessEntry32W) -> i32;
    fn Process32NextW(snap: HANDLE, entry: *mut ProcessEntry32W) -> i32;
    fn GetLastError() -> u32;
    fn MoveFileExW(from: *const u16, to: *const u16, flags: u32) -> i32;
    fn OpenProcess(access: u32, inherit: i32, pid: u32) -> HANDLE;
    fn GetProcessTimes(h: HANDLE, c: *mut FILETIME, e: *mut FILETIME, k: *mut FILETIME, u: *mut FILETIME) -> i32;
    fn QueryFullProcessImageNameW(h: HANDLE, flags: u32, buf: *mut u16, size: *mut u32) -> i32;
    fn WaitForSingleObject(h: HANDLE, ms: u32) -> u32;
    fn GetExitCodeProcess(h: HANDLE, code: *mut u32) -> i32;
    fn GetCurrentThreadId() -> u32;
    fn GlobalAlloc(flags: u32, bytes: usize) -> HGLOBAL;
    fn GlobalLock(h: HGLOBAL) -> *mut u16;
    fn GlobalUnlock(h: HGLOBAL) -> i32;
}

#[link(name = "iphlpapi")]
extern "system" {
    fn GetExtendedTcpTable(table: *mut u8, size: *mut u32, order: i32, af: u32, class: u32, reserved: u32) -> u32;
}

#[link(name = "user32")]
extern "system" {
    fn GetForegroundWindow() -> HWND;
    fn IsWindow(hwnd: HWND) -> i32;
    fn IsWindowVisible(hwnd: HWND) -> i32;
    fn ShowWindow(hwnd: HWND, cmd: i32) -> i32;
    fn BringWindowToTop(hwnd: HWND) -> i32;
    fn SetForegroundWindow(hwnd: HWND) -> i32;
    fn AttachThreadInput(from: u32, to: u32, attach: i32) -> i32;
    fn GetWindowThreadProcessId(hwnd: HWND, pid: *mut u32) -> u32;
    fn PostMessageW(hwnd: HWND, msg: u32, wp: usize, lp: isize) -> i32;
    fn GetAncestor(hwnd: HWND, flags: u32) -> HWND;
    fn EnumWindows(cb: extern "system" fn(HWND, isize) -> i32, lp: isize) -> i32;
    fn GetWindowTextW(hwnd: HWND, buf: *mut u16, max: i32) -> i32;
    fn OpenClipboard(hwnd: HWND) -> i32;
    fn SendInput(cInputs: u32, pInputs: *const RawInput, cbSize: i32) -> u32;
    fn EmptyClipboard() -> i32;
    fn SetClipboardData(fmt: u32, mem: HGLOBAL) -> HGLOBAL;
    fn CloseClipboard() -> i32;
}

#[link(name = "bcrypt")]
extern "system" {
    fn BCryptOpenAlgorithmProvider(ph: *mut isize, alg: *const u16, impl_: *const u16, flags: u32) -> i32;
    fn BCryptGetProperty(h: isize, prop: *const u16, out: *mut u8, cb: u32, res: *mut u32, flags: u32) -> i32;
    fn BCryptCreateHash(h: isize, phash: *mut isize, obj: *mut u8, objlen: u32, secret: *const u8, seclen: u32, flags: u32) -> i32;
    fn BCryptHashData(hhash: isize, data: *const u8, len: u32, flags: u32) -> i32;
    fn BCryptFinishHash(hhash: isize, out: *mut u8, len: u32, flags: u32) -> i32;
    fn BCryptDestroyHash(hhash: isize) -> i32;
    fn BCryptCloseAlgorithmProvider(h: isize, flags: u32) -> i32;
    fn BCryptGenRandom(h: isize, buf: *mut u8, len: u32, flags: u32) -> i32;
}

pub fn disable_std_handle_inheritance() {
    unsafe {
        for code in [-10i32, -11i32, -12i32] {
            let h = GetStdHandle(code);
            if h != 0 && h != -1 {
                SetHandleInformation(h, 0x1, 0);
            }
        }
    }
}

pub fn random_hex(bytes: usize) -> String {
    let mut buf = vec![0u8; bytes];
    unsafe {
        let _ = BCryptGenRandom(0, buf.as_mut_ptr(), buf.len() as u32, 2);
    }
    buf.iter().map(|b| format!("{:02x}", b)).collect()
}

fn wide(s: &OsStr) -> Vec<u16> {
    s.encode_wide().chain(std::iter::once(0)).collect()
}

pub fn norm_path_str(s: &str) -> String {
    let t = s.replace('/', "\\");
    let t = t.strip_prefix(r"\\?\").unwrap_or(&t);
    t.trim_end_matches('\\').to_ascii_lowercase()
}

pub fn norm_path(p: &Path) -> String {
    let c = p.canonicalize().unwrap_or_else(|_| p.to_path_buf());
    norm_path_str(&c.to_string_lossy())
}

pub fn canonical_path(p: &Path) -> PathBuf {
    let c = p.canonicalize().unwrap_or_else(|_| p.to_path_buf());
    let s = c.to_string_lossy();
    if let Some(rest) = s.strip_prefix(r"\\?\") {
        PathBuf::from(rest)
    } else {
        c
    }
}

pub fn sha256_file(path: &Path) -> Result<String, String> {
    let data = std::fs::read(path).map_err(|e| format!("read {} failed: {e}", path.display()))?;
    sha256_bytes(&data)
}

pub fn sha256_bytes(data: &[u8]) -> Result<String, String> {
    unsafe {
        let alg = wide(OsStr::new("SHA256"));
        let mut hprov: isize = 0;
        if BCryptOpenAlgorithmProvider(&mut hprov, alg.as_ptr(), ptr::null(), 0) != 0 {
            return Err("BCryptOpenAlgorithmProvider failed".into());
        }
        let obj_prop = wide(OsStr::new("ObjectLength"));
        let hash_prop = wide(OsStr::new("HashDigestLength"));
        let mut obj_len = 0u32;
        let mut obj_res = 0u32;
        let mut dig_len = 0u32;
        let mut dig_res = 0u32;
        BCryptGetProperty(hprov, obj_prop.as_ptr(), &mut obj_len as *mut u32 as *mut u8, 4, &mut obj_res, 0);
        BCryptGetProperty(hprov, hash_prop.as_ptr(), &mut dig_len as *mut u32 as *mut u8, 4, &mut dig_res, 0);
        let mut obj_buf = vec![0u8; obj_len.max(64) as usize];
        let mut hhash: isize = 0;
        let r = BCryptCreateHash(hprov, &mut hhash, obj_buf.as_mut_ptr(), obj_buf.len() as u32, ptr::null(), 0, 0);
        if r != 0 || dig_len != 32 {
            BCryptCloseAlgorithmProvider(hprov, 0);
            return Err(format!("BCryptCreateHash failed {r}"));
        }
        let mut off = 0usize;
        while off < data.len() {
            let n = (data.len() - off).min(1 << 20);
            let hr = BCryptHashData(hhash, data.as_ptr().add(off), n as u32, 0);
            if hr != 0 {
                BCryptDestroyHash(hhash);
                BCryptCloseAlgorithmProvider(hprov, 0);
                return Err("BCryptHashData failed".into());
            }
            off += n;
        }
        let mut out = [0u8; 32];
        let ok = BCryptFinishHash(hhash, out.as_mut_ptr(), 32, 0) == 0;
        BCryptDestroyHash(hhash);
        BCryptCloseAlgorithmProvider(hprov, 0);
        if !ok {
            return Err("BCryptFinishHash failed".into());
        }
        Ok(out.iter().map(|b| format!("{:02x}", b)).collect())
    }
}

pub fn atomic_write(path: &Path, content: &str) -> Result<(), String> {
    let parent = path.parent().ok_or("no parent dir")?;
    std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    let tmp = parent.join(format!(
        ".{}.{}.tmp",
        path.file_name().unwrap_or_default().to_string_lossy(),
        std::process::id()
    ));
    std::fs::write(&tmp, content.as_bytes()).map_err(|e| format!("write tmp: {e}"))?;
    unsafe {
        let from = wide(tmp.as_os_str());
        let to = wide(path.as_os_str());
        if MoveFileExW(from.as_ptr(), to.as_ptr(), 1 | 8) == 0 {
            let err = GetLastError();
            let _ = std::fs::remove_file(&tmp);
            return Err(format!("MoveFileExW failed err={err}"));
        }
    }
    Ok(())
}

pub struct ExclusiveLock {
    h: HANDLE,
}

impl ExclusiveLock {
    pub fn try_acquire(path: &Path) -> Option<ExclusiveLock> {
        if let Some(p) = path.parent() {
            let _ = std::fs::create_dir_all(p);
        }
        unsafe {
            let w = wide(path.as_os_str());
            let h = CreateFileW(w.as_ptr(), 0xC0000000, 0, ptr::null_mut(), 4, 0x80, 0);
            if h == -1 || h == 0 {
                None
            } else {
                Some(ExclusiveLock { h })
            }
        }
    }
}

impl Drop for ExclusiveLock {
    fn drop(&mut self) {
        unsafe {
            CloseHandle(self.h);
        }
    }
}

#[derive(Clone, Debug)]
pub struct TcpListenerInfo {
    pub port: u16,
    pub loopback_pids: Vec<u32>,
    pub wildcard_pids: Vec<u32>,
}

pub fn tcp_listeners(port: u16) -> Vec<TcpListenerInfo> {
    unsafe {
        let mut size = 0u32;
        GetExtendedTcpTable(ptr::null_mut(), &mut size, 0, 2, 5, 0);
        if size == 0 {
            size = 65536;
        }
        for _ in 0..3 {
            let mut buf = vec![0u8; size as usize + 1024];
            let mut sz = buf.len() as u32;
            let rc = GetExtendedTcpTable(buf.as_mut_ptr(), &mut sz, 0, 2, 3, 0);
            if rc != 0 {
                if rc == 122 {
                    size = sz + 1024;
                    continue;
                }
                return Vec::new();
            }
            let base = buf.as_ptr() as usize;
            let count = ptr::read_unaligned(base as *const u32) as usize;
            let mut out: Vec<TcpListenerInfo> = Vec::new();
            for idx in 0..count {
                let row = (base + 4 + idx * 24) as *const MIB_TCPROW_OWNER_PID;
                let r = ptr::read_unaligned(row);
                let p = (r.dwLocalPort as u16).swap_bytes();
                if p != port || r.dwState != 2 || r.dwOwningPid == 0 {
                    continue;
                }
                if let Some(info) = out.iter_mut().find(|x| x.port == p) {
                    if r.dwLocalAddr == 0x0100007F {
                        if !info.loopback_pids.contains(&r.dwOwningPid) {
                            info.loopback_pids.push(r.dwOwningPid);
                        }
                    } else if r.dwLocalAddr == 0 {
                        if !info.wildcard_pids.contains(&r.dwOwningPid) {
                            info.wildcard_pids.push(r.dwOwningPid);
                        }
                    } else if !info.wildcard_pids.contains(&r.dwOwningPid) {
                        info.wildcard_pids.push(r.dwOwningPid);
                    }
                } else {
                    let mut info = TcpListenerInfo { port: p, loopback_pids: Vec::new(), wildcard_pids: Vec::new() };
                    if r.dwLocalAddr == 0x0100007F {
                        info.loopback_pids.push(r.dwOwningPid);
                    } else {
                        info.wildcard_pids.push(r.dwOwningPid);
                    }
                    out.push(info);
                }
            }
            return out;
        }
        Vec::new()
    }
}

pub fn listener_pids_on_port(port: u16) -> (Vec<u32>, Vec<u32>) {
    for info in tcp_listeners(port) {
        if info.port == port {
            return (info.loopback_pids, info.wildcard_pids);
        }
    }
    (Vec::new(), Vec::new())
}

pub struct ProcInfo {
    pub pid: u32,
    pub creation_time: u64,
    pub image_path: String,
}

pub fn proc_info(pid: u32) -> Option<ProcInfo> {
    unsafe {
        let h = OpenProcess(0x1000, 0, pid);
        if h == 0 || h == -1 {
            return None;
        }
        let mut c = FILETIME { dwLowDateTime: 0, dwHighDateTime: 0 };
        let mut e = FILETIME { dwLowDateTime: 0, dwHighDateTime: 0 };
        let mut k = FILETIME { dwLowDateTime: 0, dwHighDateTime: 0 };
        let mut u = FILETIME { dwLowDateTime: 0, dwHighDateTime: 0 };
        let ok_t = GetProcessTimes(h, &mut c, &mut e, &mut k, &mut u);
        let mut buf = [0u16; 1024];
        let mut sz = buf.len() as u32;
        let ok_p = QueryFullProcessImageNameW(h, 0, buf.as_mut_ptr(), &mut sz);
        CloseHandle(h);
        if ok_t == 0 || ok_p == 0 || sz == 0 || sz as usize > buf.len() {
            return None;
        }
        let path = String::from_utf16_lossy(&buf[..sz as usize]);
        Some(ProcInfo {
            pid,
            creation_time: ((c.dwHighDateTime as u64) << 32) | c.dwLowDateTime as u64,
            image_path: path,
        })
    }
}

pub fn pid_alive(pid: u32) -> bool {
    unsafe {
        let h = OpenProcess(0x1000, 0, pid);
        if h == 0 || h == -1 {
            return false;
        }
        let mut code = 0u32;
        let ok = GetExitCodeProcess(h, &mut code);
        CloseHandle(h);
        ok != 0 && code == 259
    }
}

pub fn foreground_hwnd() -> HWND {
    unsafe { GetForegroundWindow() }
}

pub fn is_window(hwnd: HWND) -> bool {
    hwnd != 0 && unsafe { IsWindow(hwnd) != 0 }
}

pub fn window_pid(hwnd: HWND) -> u32 {
    unsafe {
        let mut pid = 0u32;
        GetWindowThreadProcessId(hwnd, &mut pid);
        pid
    }
}

pub fn window_title(hwnd: HWND) -> String {
    unsafe {
        let mut buf = [0u16; 512];
        let n = GetWindowTextW(hwnd, buf.as_mut_ptr(), buf.len() as i32);
        if n <= 0 {
            String::new()
        } else {
            String::from_utf16_lossy(&buf[..n as usize])
        }
    }
}

pub fn root_owner(hwnd: HWND) -> HWND {
    if hwnd == 0 {
        return 0;
    }
    unsafe {
        let r = GetAncestor(hwnd, 2);
        if r == 0 { hwnd } else { r }
    }
}

#[repr(C)]
#[derive(Clone, Copy)]
struct RawKeyInput {
    wVk: u16,
    wScan: u16,
    dwFlags: u32,
    time: u32,
    dwExtraInfo: usize,
}

#[repr(C)]
#[derive(Clone, Copy)]
struct RawMouseInput {
    dx: i32,
    dy: i32,
    mouseData: u32,
    dwFlags: u32,
    time: u32,
    dwExtraInfo: usize,
}

#[repr(C)]
union RawInputUnion {
    mi: RawMouseInput,
    ki: RawKeyInput,
}

#[repr(C)]
struct RawInput {
    kind: u32,
    u: RawInputUnion,
}

fn send_foreground_unlock_key() {
    let down = RawInput { kind: 1, u: RawInputUnion { ki: RawKeyInput { wVk: 0x87, wScan: 0, dwFlags: 0, time: 0, dwExtraInfo: 0 } } };
    let up = RawInput { kind: 1, u: RawInputUnion { ki: RawKeyInput { wVk: 0x87, wScan: 0, dwFlags: 2, time: 0, dwExtraInfo: 0 } } };
    let pair = [down, up];
    unsafe {
        SendInput(2, pair.as_ptr(), std::mem::size_of::<RawInput>() as i32);
    }
}

pub fn focus_window(hwnd: HWND) -> bool {
    if !is_window(hwnd) {
        return false;
    }
    for _attempt in 0..6 {
        unsafe {
            let cur_tid = GetCurrentThreadId();
            let fg = GetForegroundWindow();
            let fg_tid = if fg != 0 { GetWindowThreadProcessId(fg, ptr::null_mut()) } else { 0 };
            let tgt_tid = GetWindowThreadProcessId(hwnd, ptr::null_mut());
            send_foreground_unlock_key();
            let mut attached_fg = false;
            let mut attached_tgt = false;
            if fg_tid != 0 && fg_tid != cur_tid {
                attached_fg = AttachThreadInput(cur_tid, fg_tid, 1) != 0;
            }
            if tgt_tid != 0 && tgt_tid != cur_tid {
                attached_tgt = AttachThreadInput(cur_tid, tgt_tid, 1) != 0;
            }
            ShowWindow(hwnd, 9);
            BringWindowToTop(hwnd);
            SetForegroundWindow(hwnd);
            if attached_tgt {
                AttachThreadInput(cur_tid, tgt_tid, 0);
            }
            if attached_fg {
                AttachThreadInput(cur_tid, fg_tid, 0);
            }
        }
        std::thread::sleep(std::time::Duration::from_millis(50));
        let now_fg = foreground_hwnd();
        if now_fg == hwnd || root_owner(now_fg) == hwnd {
            return true;
        }
    }
    false
}

pub fn close_window(hwnd: HWND) {
    if is_window(hwnd) {
        unsafe {
            PostMessageW(hwnd, 0x0010, 0, 0);
        }
    }
}

pub fn show_window(hwnd: HWND) {
    if is_window(hwnd) {
        unsafe {
            ShowWindow(hwnd, 5);
        }
    }
}

pub fn find_top_window_by_title(title: &str) -> HWND {
    struct Ctx {
        title: String,
        found: HWND,
    }
    extern "system" fn cb(hwnd: HWND, lp: isize) -> i32 {
        unsafe {
            let ctx = &mut *(lp as *mut Ctx);
            if IsWindowVisible(hwnd) != 0 {
                let t = window_title(hwnd);
                if t == ctx.title {
                    ctx.found = hwnd;
                    return 0;
                }
            }
        }
        1
    }
    let mut ctx = Ctx { title: title.to_string(), found: 0 };
    unsafe {
        EnumWindows(cb, &mut ctx as *mut Ctx as isize);
    }
    ctx.found
}

pub fn set_clipboard_text(text: &str, owner: HWND) -> Result<(), String> {
    let wide_text: Vec<u16> = text.encode_utf16().chain(std::iter::once(0)).collect();
    unsafe {
        let mut opened = false;
        let _ = owner;
        for _ in 0..15 {
            if OpenClipboard(0) != 0 {
                opened = true;
                break;
            }
            std::thread::sleep(std::time::Duration::from_millis(20));
        }
        if !opened {
            return Err("OpenClipboard failed".into());
        }
        EmptyClipboard();
        let bytes = wide_text.len() * 2;
        let mem = GlobalAlloc(0x0042, bytes);
        if mem == 0 {
            CloseClipboard();
            return Err("GlobalAlloc failed".into());
        }
        let ptr_u16 = GlobalLock(mem);
        if ptr_u16.is_null() {
            CloseClipboard();
            return Err("GlobalLock failed".into());
        }
        ptr::copy_nonoverlapping(wide_text.as_ptr(), ptr_u16, wide_text.len());
        GlobalUnlock(mem);
        let r = SetClipboardData(13, mem);
        CloseClipboard();
        if r == 0 {
            return Err("SetClipboardData failed".into());
        }
        Ok(())
    }
}

pub fn now_ms() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_millis() as u64)
        .unwrap_or(0)
}

#[repr(C)]
#[derive(Clone, Copy)]
struct ProcessEntry32W {
    dwSize: u32,
    cntUsage: u32,
    th32ProcessID: u32,
    th32DefaultHeapID: usize,
    th32ModuleID: u32,
    cntThreads: u32,
    th32ParentProcessID: u32,
    pcPriClassBase: i32,
    dwFlags: u32,
    szExeFile: [u16; 260],
}

pub fn parent_pid_of(pid: u32) -> Option<u32> {
    unsafe {
        let snap = CreateToolhelp32Snapshot(0x2, 0);
        if snap == -1 || snap == 0 {
            return None;
        }
        let mut e = ProcessEntry32W {
            dwSize: std::mem::size_of::<ProcessEntry32W>() as u32,
            cntUsage: 0,
            th32ProcessID: 0,
            th32DefaultHeapID: 0,
            th32ModuleID: 0,
            cntThreads: 0,
            th32ParentProcessID: 0,
            pcPriClassBase: 0,
            dwFlags: 0,
            szExeFile: [0u16; 260],
        };
        let mut found = None;
        if Process32FirstW(snap, &mut e) != 0 {
            loop {
                if e.th32ProcessID == pid {
                    found = Some(e.th32ParentProcessID);
                    break;
                }
                if Process32NextW(snap, &mut e) == 0 {
                    break;
                }
            }
        }
        CloseHandle(snap);
        found
    }
}

pub fn is_descendant_or_self(mut pid: u32, ancestor: u32) -> bool {
    if ancestor == 0 || pid == 0 {
        return false;
    }
    for _ in 0..12 {
        if pid == ancestor {
            return true;
        }
        match parent_pid_of(pid) {
            Some(pp) if pp != 0 && pp != pid => pid = pp,
            _ => return false,
        }
    }
    false
}

pub fn find_descendant_window_by_title(ancestor_pid: u32, title: &str) -> HWND {
    struct Ctx {
        ancestor: u32,
        title: String,
        found: HWND,
    }
    extern "system" fn cb(hwnd: HWND, lp: isize) -> i32 {
        unsafe {
            let ctx = &mut *(lp as *mut Ctx);
            if IsWindowVisible(hwnd) != 0 {
                let t = window_title(hwnd);
                if t == ctx.title {
                    let wp = window_pid(hwnd);
                    if is_descendant_or_self(wp, ctx.ancestor) {
                        ctx.found = hwnd;
                        return 0;
                    }
                }
            }
        }
        1
    }
    let mut ctx = Ctx { ancestor: ancestor_pid, title: title.to_string(), found: 0 };
    unsafe {
        EnumWindows(cb, &mut ctx as *mut Ctx as isize);
    }
    ctx.found
}
