//! AutoOS native Wayland + Linux DRM/KMS Atomic compositor (`auto-compositor`).
//! Track 2 Phase 1 (PLAN-164): Zero COSMIC / zero Weston / zero /dev/fb0 dependency.

mod drm;
mod input;
mod planner;
mod wayland;

use std::env;
use std::os::unix::io::{AsRawFd, RawFd};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};

use wayland_server::{Display, ListeningSocket};

use crate::drm::DrmOutput;
use crate::input::{EvdevInput, PointerEvent};
use crate::planner::{DEFAULT_HEIGHT, DEFAULT_WIDTH, PlanDecision, ScanoutMode};
use crate::wayland::{CompClientData, CompositorState};

pub fn write_log_line(line: &str) {
    let bytes = line.as_bytes();
    unsafe {
        let _ = libc::write(2, bytes.as_ptr() as *const libc::c_void, bytes.len());
    }
}

macro_rules! comp_log {
    ($($arg:tt)*) => {{
        let mut s = format!($($arg)*);
        s.push('\n');
        crate::write_log_line(&s);
    }};
}

static STOP: AtomicBool = AtomicBool::new(false);

extern "C" fn on_signal(_sig: libc::c_int) {
    STOP.store(true, Ordering::SeqCst);
}

struct Config {
    drm_dev: String,
    input_dev: Option<String>,
    socket_name: String,
    force_composite: bool,
    width: u32,
    height: u32,
}

fn parse_args() -> Config {
    let mut cfg = Config {
        drm_dev: "/dev/dri/card0".to_string(),
        input_dev: env::var("OS164_INPUT_DEV").ok().or_else(|| env::var("OS159_INPUT_DEV").ok()),
        socket_name: env::var("WAYLAND_DISPLAY").unwrap_or_else(|_| "wayland-0".to_string()),
        force_composite: false,
        width: DEFAULT_WIDTH as u32,
        height: DEFAULT_HEIGHT as u32,
    };
    let mut it = env::args().skip(1);
    while let Some(arg) = it.next() {
        match arg.as_str() {
            "--drm" => {
                if let Some(v) = it.next() {
                    cfg.drm_dev = v;
                }
            }
            "--input" => {
                cfg.input_dev = it.next();
            }
            "--socket" => {
                if let Some(v) = it.next() {
                    cfg.socket_name = v;
                }
            }
            "--force-composite" => cfg.force_composite = true,
            "--width" => {
                if let Some(v) = it.next().and_then(|s| s.parse().ok()) {
                    cfg.width = v;
                }
            }
            "--height" => {
                if let Some(v) = it.next().and_then(|s| s.parse().ok()) {
                    cfg.height = v;
                }
            }
            _ => {}
        }
    }
    cfg
}

fn get_peer_cred(fd: RawFd) -> (i32, u32) {
    let mut cred = libc::ucred {
        pid: 0,
        uid: 0,
        gid: 0,
    };
    let mut len = std::mem::size_of::<libc::ucred>() as libc::socklen_t;
    let rc = unsafe {
        libc::getsockopt(
            fd,
            libc::SOL_SOCKET,
            libc::SO_PEERCRED,
            (&mut cred as *mut libc::ucred) as *mut libc::c_void,
            &mut len,
        )
    };
    if rc == 0 {
        (cred.pid, cred.uid)
    } else {
        (0, 0)
    }
}

fn present_if_dirty(state: &mut CompositorState, drm: &mut DrmOutput, scratch: &mut Vec<u32>) {
    if !state.planner.dirty {
        return;
    }
    let decision = state.planner.plan_output();
    let (actual_mode, fb_id, atomic_test_ok) = match decision {
        PlanDecision::DirectScanout { win_id } => {
            state.planner.metrics.atomic_tests += 1;
            let pixels_opt = state
                .planner
                .windows
                .iter()
                .find(|w| w.win_id == win_id)
                .map(|w| w.pixels.as_slice());
            if let Some(px) = pixels_opt {
                match drm.try_direct_scanout(px) {
                    Ok((fb, true)) => {
                        state.planner.metrics.direct_commits += 1;
                        state.planner.metrics.page_flips += 1;
                        (ScanoutMode::Direct, fb, 1)
                    }
                    _ => {
                        state.planner.metrics.atomic_fallbacks += 1;
                        state.planner.compose_into(scratch);
                        let fb = drm.commit_composite(scratch).unwrap_or(0);
                        state.planner.metrics.composite_commits += 1;
                        state.planner.metrics.page_flips += 1;
                        (ScanoutMode::Composite, fb, 0)
                    }
                }
            } else {
                state.planner.compose_into(scratch);
                let fb = drm.commit_composite(scratch).unwrap_or(0);
                state.planner.metrics.composite_commits += 1;
                state.planner.metrics.page_flips += 1;
                (ScanoutMode::Composite, fb, 0)
            }
        }
        PlanDecision::Composite => {
            state.planner.compose_into(scratch);
            let fb = drm.commit_composite(scratch).unwrap_or(0);
            state.planner.metrics.composite_commits += 1;
            state.planner.metrics.page_flips += 1;
            (ScanoutMode::Composite, fb, 0)
        }
    };

    if state.planner.last_mode != Some(actual_mode) {
        let prev = state
            .planner
            .last_mode
            .map(ScanoutMode::as_str)
            .unwrap_or("none");
        comp_log!(
            "OS164_COMP scanout_change from={prev} to={} fb={fb_id} atomic_test={atomic_test_ok}",
            actual_mode.as_str()
        );
        state.planner.last_mode = Some(actual_mode);
    }

    let pending = std::mem::take(&mut state.pending_frame_logs);
    for wid in pending {
        if let Some(w) = state.planner.windows.iter().find(|w| w.win_id == wid) {
            let (cx, cy) = w.close_center();
            comp_log!(
                "OS164_COMP frame={} win={} slot={} fullscreen={} scanout={} pid={} uid={} x={} y={} width={} height={} close={cx},{cy}",
                w.frames,
                w.win_id,
                w.slot,
                if w.fullscreen { 1 } else { 0 },
                actual_mode.as_str(),
                w.pid,
                w.uid,
                w.x,
                w.y,
                w.width,
                w.height
            );
        }
    }

    state.planner.dirty = false;
    state.flush_frame_callbacks();
}

fn main() {
    unsafe {
        libc::signal(libc::SIGTERM, on_signal as *const () as libc::sighandler_t);
        libc::signal(libc::SIGINT, on_signal as *const () as libc::sighandler_t);
        libc::signal(libc::SIGPIPE, libc::SIG_IGN);
    }

    let cfg = parse_args();
    let mut drm = match DrmOutput::open(&cfg.drm_dev, cfg.width, cfg.height) {
        Ok(d) => d,
        Err(e) => {
            comp_log!("OS164_COMP failed=drm_open dev={} err={e}", cfg.drm_dev);
            std::process::exit(1);
        }
    };
    comp_log!(
        "OS164_COMP drm_ready dev={} conn={} crtc={} plane={} mode={}x{} atomic=1",
        drm.dev_path, drm.conn_id, drm.crtc_id, drm.primary_plane_id, drm.width, drm.height
    );

    let sw = drm.width as i32;
    let sh = drm.height as i32;
    let mut input = match EvdevInput::open_auto(cfg.input_dev.as_deref(), sw, sh) {
        Ok(i) => i,
        Err(e) => {
            comp_log!("OS164_COMP failed=input_open err={e}");
            std::process::exit(1);
        }
    };

    let mut display: Display<CompositorState> = Display::new().expect("wayland Display::new");
    let dh = display.handle();
    let mut state = CompositorState::new(sw, sh, cfg.force_composite);
    state.register_globals(&dh);

    let listener = match ListeningSocket::bind(&cfg.socket_name) {
        Ok(l) => l,
        Err(e) => {
            comp_log!("OS164_COMP failed=wayland_bind socket={} err={e}", cfg.socket_name);
            std::process::exit(1);
        }
    };

    let mut scratch = vec![0u32; (sw as usize) * (sh as usize)];
    // Initial modeset + background present
    present_if_dirty(&mut state, &mut drm, &mut scratch);

    comp_log!(
        "OS164_COMP ready socket={} pid={} uid={} w={} h={} input={} force_composite={}",
        cfg.socket_name,
        unsafe { libc::getpid() },
        unsafe { libc::getuid() },
        sw,
        sh,
        input.path,
        if cfg.force_composite { 1 } else { 0 }
    );

    let epfd = unsafe { libc::epoll_create1(libc::EPOLL_CLOEXEC) };
    if epfd < 0 {
        comp_log!("OS164_COMP failed=epoll_create1");
        std::process::exit(1);
    }

    let add_fd = |fd: RawFd, tag: u64| {
        let mut ev = libc::epoll_event {
            events: libc::EPOLLIN as u32,
            u64: tag,
        };
        unsafe { libc::epoll_ctl(epfd, libc::EPOLL_CTL_ADD, fd, &mut ev) };
    };
    add_fd(listener.as_raw_fd(), 1);
    add_fd(display.backend().poll_fd().as_raw_fd(), 2);
    add_fd(input.raw_fd(), 3);

    let mut evs = [libc::epoll_event { events: 0, u64: 0 }; 16];
    let mut ptr_events = Vec::with_capacity(32);

    while !STOP.load(Ordering::SeqCst) {
        let _ = display.flush_clients();
        let n = unsafe { libc::epoll_wait(epfd, evs.as_mut_ptr(), evs.len() as i32, 100) };
        if n < 0 {
            let err = std::io::Error::last_os_error();
            if err.raw_os_error() == Some(libc::EINTR) {
                continue;
            }
            break;
        }
        if n == 0 {
            // Event-driven idle wake: verify zero spurious DRM commits when nothing is dirty!
            state.planner.metrics.idle_wakes += 1;
            if state.planner.dirty {
                state.planner.metrics.idle_commits += 1;
                present_if_dirty(&mut state, &mut drm, &mut scratch);
            }
            continue;
        }

        for ev in &evs[..n as usize] {
            match ev.u64 {
                1 => {
                    while let Ok(Some(stream)) = listener.accept() {
                        let (pid, uid) = get_peer_cred(stream.as_raw_fd());
                        let data = Arc::new(CompClientData {
                            pid,
                            uid,
                            disconnected: Arc::new(AtomicBool::new(false)),
                            client_id_slot: Arc::new(Mutex::new(None)),
                            disconnect_queue: Arc::clone(&state.disconnect_queue),
                        });
                        let _ = display.handle().insert_client(stream, data);
                    }
                }
                2 => {
                    let _ = display.dispatch_clients(&mut state);
                }
                3 => {
                    ptr_events.clear();
                    if input.read_events(&mut ptr_events).is_ok() {
                        for pe in ptr_events.drain(..) {
                            match pe {
                                PointerEvent::Motion { x, y } => state.handle_pointer_motion(x, y),
                                PointerEvent::ButtonLeft { down } => state.handle_pointer_button(down),
                            }
                        }
                    }
                }
                _ => {}
            }
        }

        state.process_disconnects();
        let _ = display.dispatch_clients(&mut state);
        state.process_disconnects();
        present_if_dirty(&mut state, &mut drm, &mut scratch);
        state.flush_frame_callbacks();
        let _ = display.flush_clients();
    }

    unsafe { libc::close(epfd) };
    let m = &state.planner.metrics;
    comp_log!(
        "OS164_COMP summary direct_commits={} composite_commits={} atomic_tests={} atomic_fallbacks={} page_flips={} idle_wakes={} idle_commits={} client_disconnects={}",
        m.direct_commits,
        m.composite_commits,
        m.atomic_tests,
        m.atomic_fallbacks,
        m.page_flips,
        m.idle_wakes,
        m.idle_commits,
        m.client_disconnects
    );
}
