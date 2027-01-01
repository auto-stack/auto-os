//! Linux evdev pointer & multi-keyboard reader (/dev/input/event*).
//! Auto-discovers EV_ABS tablet devices and all non-ABS EV_KEY keyboard devices.

use std::fs::{File, OpenOptions};
use std::io;
use std::os::unix::fs::OpenOptionsExt;
use std::os::unix::io::{AsRawFd, RawFd};

const EV_KEY: u16 = 0x01;
const EV_REL: u16 = 0x02;
const EV_ABS: u16 = 0x03;
const REL_X: u16 = 0x00;
const REL_Y: u16 = 0x01;
const ABS_X: u16 = 0x00;
const ABS_Y: u16 = 0x01;
const BTN_LEFT: u16 = 0x110;

// EVIOCGBIT(0, 8) = _IOC(_IOC_READ, 'E', 0x20, 8)
const EVIOCGBIT_0_8: libc::Ioctl = ((2u64 << 30) | ((b'E' as u64) << 8) | 0x20 | (8u64 << 16)) as libc::Ioctl;

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct InputEvent {
    tv_sec: i64,
    tv_usec: i64,
    type_: u16,
    code: u16,
    value: i32,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InputAction {
    Motion { x: i32, y: i32 },
    ButtonLeft { down: bool },
    Key { code: u32, down: bool },
}

pub struct EvdevInput {
    _ptr_file: File,
    ptr_fd: RawFd,
    pub path: String,
    _kbd_files: Vec<File>,
    kbd_fds: Vec<RawFd>,
    pub kbd_paths: Vec<String>,
    screen_w: i32,
    screen_h: i32,
    px: i32,
    py: i32,
    down: bool,
}

impl EvdevInput {
    pub fn open_auto(explicit: Option<&str>, screen_w: i32, screen_h: i32) -> io::Result<Self> {
        let path = if let Some(p) = explicit {
            p.to_string()
        } else {
            discover_tablet_path().unwrap_or_else(|| "/dev/input/event0".to_string())
        };
        let ptr_file = OpenOptions::new()
            .read(true)
            .custom_flags(libc::O_NONBLOCK | libc::O_CLOEXEC)
            .open(&path)?;
        let ptr_fd = ptr_file.as_raw_fd();

        let (kbd_files, kbd_fds, kbd_paths) = discover_keyboards();

        Ok(Self {
            _ptr_file: ptr_file,
            ptr_fd,
            path,
            _kbd_files: kbd_files,
            kbd_fds,
            kbd_paths,
            screen_w,
            screen_h,
            px: screen_w - 20,
            py: screen_h - 20,
            down: false,
        })
    }

    pub fn raw_fd(&self) -> RawFd {
        self.ptr_fd
    }

    pub fn kbd_fds(&self) -> &[RawFd] {
        &self.kbd_fds
    }

    pub fn read_pointer_events(&mut self, out: &mut Vec<InputAction>) -> io::Result<()> {
        let mut buf = [InputEvent::default(); 32];
        let byte_len = std::mem::size_of_val(&buf);
        for _ in 0..8 {
            let n = unsafe { libc::read(self.ptr_fd, buf.as_mut_ptr() as *mut libc::c_void, byte_len) };
            if n < 0 {
                let err = io::Error::last_os_error();
                if err.raw_os_error() == Some(libc::EAGAIN) || err.raw_os_error() == Some(libc::EINTR) {
                    break;
                }
                return Err(err);
            }
            if n == 0 {
                break;
            }
            let count = (n as usize) / std::mem::size_of::<InputEvent>();
            for ev in &buf[..count] {
                let mut nx = self.px;
                let mut ny = self.py;
                match (ev.type_, ev.code) {
                    (EV_REL, REL_X) => nx += ev.value,
                    (EV_REL, REL_Y) => ny += ev.value,
                    (EV_ABS, ABS_X) => nx = (ev.value * self.screen_w) / 32768,
                    (EV_ABS, ABS_Y) => ny = (ev.value * self.screen_h) / 32768,
                    (EV_KEY, BTN_LEFT) => {
                        let new_down = ev.value != 0;
                        if new_down != self.down {
                            self.down = new_down;
                            out.push(InputAction::ButtonLeft { down: new_down });
                        }
                    }
                    _ => {}
                }
                nx = nx.clamp(0, self.screen_w - 1);
                ny = ny.clamp(0, self.screen_h - 1);
                if nx != self.px || ny != self.py {
                    self.px = nx;
                    self.py = ny;
                    out.push(InputAction::Motion { x: nx, y: ny });
                }
            }
        }
        Ok(())
    }

    pub fn read_keyboard_events(&mut self, fd: RawFd, out: &mut Vec<InputAction>) -> io::Result<()> {
        let mut buf = [InputEvent::default(); 32];
        let byte_len = std::mem::size_of_val(&buf);
        for _ in 0..8 {
            let n = unsafe { libc::read(fd, buf.as_mut_ptr() as *mut libc::c_void, byte_len) };
            if n < 0 {
                let err = io::Error::last_os_error();
                if err.raw_os_error() == Some(libc::EAGAIN) || err.raw_os_error() == Some(libc::EINTR) {
                    break;
                }
                return Err(err);
            }
            if n == 0 {
                break;
            }
            let count = (n as usize) / std::mem::size_of::<InputEvent>();
            for ev in &buf[..count] {
                if ev.type_ == EV_KEY && (ev.value == 0 || ev.value == 1) {
                    out.push(InputAction::Key {
                        code: ev.code as u32,
                        down: ev.value == 1,
                    });
                }
            }
        }
        Ok(())
    }
}

fn discover_tablet_path() -> Option<String> {
    for i in 0..16 {
        let p = format!("/dev/input/event{i}");
        let Ok(f) = OpenOptions::new()
            .read(true)
            .custom_flags(libc::O_NONBLOCK | libc::O_CLOEXEC)
            .open(&p)
        else {
            continue;
        };
        let mut bits: u64 = 0;
        let rc = unsafe { libc::ioctl(f.as_raw_fd(), EVIOCGBIT_0_8, &mut bits as *mut u64) };
        if rc >= 0 && (bits & (1u64 << EV_ABS)) != 0 {
            return Some(p);
        }
    }
    None
}

fn discover_keyboards() -> (Vec<File>, Vec<RawFd>, Vec<String>) {
    let mut files = Vec::new();
    let mut fds = Vec::new();
    let mut paths = Vec::new();
    for i in 0..16 {
        let p = format!("/dev/input/event{i}");
        let Ok(f) = OpenOptions::new()
            .read(true)
            .custom_flags(libc::O_NONBLOCK | libc::O_CLOEXEC)
            .open(&p)
        else {
            continue;
        };
        let mut bits: u64 = 0;
        let rc = unsafe { libc::ioctl(f.as_raw_fd(), EVIOCGBIT_0_8, &mut bits as *mut u64) };
        let has_abs = (bits & (1u64 << EV_ABS)) != 0;
        let has_key = (bits & (1u64 << EV_KEY)) != 0;
        if rc >= 0 && !has_abs && has_key {
            fds.push(f.as_raw_fd());
            files.push(f);
            paths.push(p);
        }
    }
    (files, fds, paths)
}
