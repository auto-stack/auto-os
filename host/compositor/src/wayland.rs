//! Pure-Rust Wayland server implementation (wayland-server 0.31 + wayland-protocols 0.32).
//! Phase 1 + Phase 2 protocols:
//!   - wl_compositor (v4) + wl_region (add/subtract) + wl_surface::set_opaque_region
//!   - wl_shm (v1) + zwp_linux_dmabuf_v1 (v3, PRIME zero-copy import)
//!   - wl_seat (v7: pointer + keyboard with XKB v1 keymap & modifiers)
//!   - wl_data_device_manager (v3: cross-client clipboard via wl_data_source / wl_data_offer pipe fd)
//!   - wl_output (v3), xdg_wm_base (v3), zxdg_decoration_manager_v1 (v1)
//!   - SO_PEERCRED client credentials and abrupt disconnect (SIGKILL) fault isolation

use std::collections::HashMap;
use std::os::unix::io::{AsFd, AsRawFd, OwnedFd, RawFd};
use std::ptr;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use wayland_protocols::wp::linux_dmabuf::zv1::server::{
    zwp_linux_buffer_params_v1::{self, ZwpLinuxBufferParamsV1},
    zwp_linux_dmabuf_v1::{self, ZwpLinuxDmabufV1},
};
use wayland_protocols::xdg::decoration::zv1::server::{
    zxdg_decoration_manager_v1::{self, ZxdgDecorationManagerV1},
    zxdg_toplevel_decoration_v1::{self, ZxdgToplevelDecorationV1},
};
use wayland_protocols::xdg::shell::server::{
    xdg_surface::{self, XdgSurface},
    xdg_toplevel::{self, XdgToplevel},
    xdg_wm_base::{self, XdgWmBase},
};
use wayland_server::backend::{ClientData, ClientId, DisconnectReason, ObjectId};
use wayland_server::protocol::{
    wl_buffer::{self, WlBuffer},
    wl_callback::{self, WlCallback},
    wl_compositor::{self, WlCompositor},
    wl_data_device::{self, WlDataDevice},
    wl_data_device_manager::{self, WlDataDeviceManager},
    wl_data_offer::{self, WlDataOffer},
    wl_data_source::{self, WlDataSource},
    wl_keyboard::{self, WlKeyboard},
    wl_output::{self, WlOutput},
    wl_pointer::{self, WlPointer},
    wl_region::{self, WlRegion},
    wl_seat::{self, WlSeat},
    wl_shm::{self, WlShm},
    wl_shm_pool::{self, WlShmPool},
    wl_surface::{self, WlSurface},
};
use wayland_server::{Client, DataInit, Dispatch, DisplayHandle, GlobalDispatch, New, Resource, WEnum};

use crate::drm::{
    DRM_FORMAT_ARGB8888, DRM_FORMAT_MOD_LINEAR, DRM_FORMAT_XRGB8888, ImportedDmabufFb,
};
use crate::planner::{
    HitTarget, PixelKind, ScenePlanner, WindowState, region_covers_rect,
};
use crate::xkb::{ModifierState, create_keymap_fd};

const BTN_LEFT_LINUX: u32 = 0x110;

pub struct ShmPoolData {
    ptr: *mut u8,
    len: usize,
    _fd: OwnedFd,
}

unsafe impl Send for ShmPoolData {}
unsafe impl Sync for ShmPoolData {}

impl ShmPoolData {
    fn new(fd: OwnedFd, size: usize) -> Option<Self> {
        if size == 0 {
            return None;
        }
        let ptr = unsafe {
            libc::mmap(
                ptr::null_mut(),
                size,
                libc::PROT_READ,
                libc::MAP_SHARED,
                fd.as_raw_fd(),
                0,
            )
        };
        if ptr == libc::MAP_FAILED {
            return None;
        }
        Some(Self {
            ptr: ptr as *mut u8,
            len: size,
            _fd: fd,
        })
    }

    fn remap(&mut self, new_size: usize) {
        if new_size <= self.len {
            return;
        }
        let ptr = unsafe {
            libc::mmap(
                ptr::null_mut(),
                new_size,
                libc::PROT_READ,
                libc::MAP_SHARED,
                self._fd.as_raw_fd(),
                0,
            )
        };
        if ptr != libc::MAP_FAILED {
            unsafe {
                libc::munmap(self.ptr as *mut libc::c_void, self.len);
            }
            self.ptr = ptr as *mut u8;
            self.len = new_size;
        }
    }

    fn copy_pixels(&self, offset: usize, width: usize, height: usize, stride: usize) -> Option<Vec<u32>> {
        if width == 0 || height == 0 || stride < width * 4 {
            return None;
        }
        let end = offset.checked_add(stride.checked_mul(height)?)?;
        if end > self.len {
            return None;
        }
        let mut out = vec![0u32; width * height];
        unsafe {
            for y in 0..height {
                let row = self.ptr.add(offset + y * stride);
                ptr::copy_nonoverlapping(row, out.as_mut_ptr().add(y * width) as *mut u8, width * 4);
            }
        }
        Some(out)
    }
}

impl Drop for ShmPoolData {
    fn drop(&mut self) {
        unsafe {
            libc::munmap(self.ptr as *mut libc::c_void, self.len);
        }
    }
}

pub struct ShmBufferData {
    pool: Arc<Mutex<ShmPoolData>>,
    offset: usize,
    width: i32,
    height: i32,
    stride: usize,
    pixel_kind: PixelKind,
}

pub struct DmabufBufferData {
    pub fb: ImportedDmabufFb,
    pub _fd: OwnedFd,
    pub width: i32,
    pub height: i32,
    pub stride: usize,
    pub offset: usize,
    pub pixel_kind: PixelKind,
}

unsafe impl Send for DmabufBufferData {}
unsafe impl Sync for DmabufBufferData {}

pub enum BufferData {
    Shm(ShmBufferData),
    Dmabuf(Arc<DmabufBufferData>),
}

#[derive(Default)]
pub struct DmabufParamsState {
    pub plane0: Option<(OwnedFd, u32, u32, u64)>,
}

pub struct CompClientData {
    pub pid: i32,
    pub uid: u32,
    pub disconnected: Arc<AtomicBool>,
    pub client_id_slot: Arc<Mutex<Option<ClientId>>>,
    pub disconnect_queue: Arc<Mutex<Vec<ClientId>>>,
}

impl ClientData for CompClientData {
    fn initialized(&self, client_id: ClientId) {
        *self.client_id_slot.lock().unwrap() = Some(client_id);
    }

    fn disconnected(&self, client_id: ClientId, _reason: DisconnectReason) {
        self.disconnected.store(true, Ordering::SeqCst);
        self.disconnect_queue.lock().unwrap().push(client_id);
    }
}

pub struct SurfaceEntry {
    pub win_id: u32,
    pub client_id: ClientId,
    pub pid: i32,
    pub uid: u32,
    pub wl_surface: WlSurface,
    pub xdg_surface: Option<XdgSurface>,
    pub xdg_toplevel: Option<XdgToplevel>,
    pub decoration: Option<ZxdgToplevelDecorationV1>,
    pub pending_buffer: Option<WlBuffer>,
    pub attached_dmabuf: Option<Arc<DmabufBufferData>>,
    pub pending_opaque_rects: Vec<(i32, i32, i32, i32)>,
    pub pending_callbacks: Vec<WlCallback>,
    pub preferred_slot: Option<usize>,
    pub fullscreen: bool,
    pub configured: bool,
    pub mapped: bool,
    pub slot: usize,
    pub frames: u32,
    pub last_width: i32,
    pub last_height: i32,
}

pub struct DataSourceEntry {
    pub client_id: ClientId,
    pub source: WlDataSource,
    pub mimes: Vec<String>,
}

pub struct CompositorState {
    pub planner: ScenePlanner,
    pub drm_fd: RawFd,
    pub start_time: Instant,
    pub next_serial: u32,
    pub next_win_id: u32,
    pub surfaces: HashMap<ObjectId, SurfaceEntry>,
    pub regions: HashMap<ObjectId, Vec<(i32, i32, i32, i32)>>,
    pub xdg_to_wl: HashMap<ObjectId, ObjectId>,
    pub top_to_wl: HashMap<ObjectId, ObjectId>,
    pub pointers: Vec<(ClientId, WlPointer)>,
    pub keyboards: Vec<(ClientId, WlKeyboard)>,
    pub outputs: Vec<(ClientId, WlOutput)>,
    pub data_devices: Vec<(ClientId, WlDataDevice)>,
    pub data_sources: HashMap<ObjectId, DataSourceEntry>,
    pub current_selection: Option<ObjectId>,
    pub offer_to_source: HashMap<ObjectId, ObjectId>,
    pub mods: ModifierState,
    pub pointer_win: Option<u32>,
    pub kbd_focus_win: Option<u32>,
    pub close_target: Option<u32>,
    pub disconnect_queue: Arc<Mutex<Vec<ClientId>>>,
    pub pending_frame_logs: Vec<u32>,
}

impl CompositorState {
    pub fn new(screen_w: i32, screen_h: i32, force_composite: bool, drm_fd: RawFd) -> Self {
        Self {
            planner: ScenePlanner::new(screen_w, screen_h, force_composite),
            drm_fd,
            start_time: Instant::now(),
            next_serial: 1,
            next_win_id: 1,
            surfaces: HashMap::new(),
            regions: HashMap::new(),
            xdg_to_wl: HashMap::new(),
            top_to_wl: HashMap::new(),
            pointers: Vec::new(),
            keyboards: Vec::new(),
            outputs: Vec::new(),
            data_devices: Vec::new(),
            data_sources: HashMap::new(),
            current_selection: None,
            offer_to_source: HashMap::new(),
            mods: ModifierState::default(),
            pointer_win: None,
            kbd_focus_win: None,
            close_target: None,
            disconnect_queue: Arc::new(Mutex::new(Vec::new())),
            pending_frame_logs: Vec::new(),
        }
    }

    pub fn next_serial(&mut self) -> u32 {
        let s = self.next_serial;
        self.next_serial = self.next_serial.wrapping_add(1).max(1);
        s
    }

    pub fn now_ms(&self) -> u32 {
        self.start_time.elapsed().as_millis() as u32
    }

    pub fn register_globals(&self, dh: &DisplayHandle) {
        dh.create_global::<Self, WlCompositor, ()>(4, ());
        dh.create_global::<Self, WlShm, ()>(1, ());
        dh.create_global::<Self, WlSeat, ()>(7, ());
        dh.create_global::<Self, WlOutput, ()>(3, ());
        dh.create_global::<Self, WlDataDeviceManager, ()>(3, ());
        dh.create_global::<Self, XdgWmBase, ()>(3, ());
        dh.create_global::<Self, ZxdgDecorationManagerV1, ()>(1, ());
        dh.create_global::<Self, ZwpLinuxDmabufV1, ()>(3, ());
    }

    /// Populates CPU pixels on demand when Composite Fallback must render a dma-buf window.
    pub fn ensure_dmabuf_pixels_for_composite(&mut self) {
        for w in &mut self.planner.windows {
            if w.dmabuf_fb_id.is_some() && w.pixels.is_empty() {
                if let Some(entry) = self.surfaces.values().find(|s| s.win_id == w.win_id) {
                    if let Some(db) = entry.attached_dmabuf.as_ref() {
                        if let Some(px) = db.fb.read_pixels_fallback(
                            w.width as usize,
                            w.height as usize,
                            db.stride,
                            db.offset,
                        ) {
                            w.pixels = px;
                        }
                    }
                }
            }
        }
    }

    fn send_toplevel_configure(&mut self, wl_id: &ObjectId) {
        let serial = self.next_serial();
        let (sw, sh) = (self.planner.screen_w, self.planner.screen_h);
        let Some(entry) = self.surfaces.get_mut(wl_id) else {
            return;
        };
        let Some(top) = entry.xdg_toplevel.as_ref() else {
            return;
        };
        let Some(xdg) = entry.xdg_surface.as_ref() else {
            return;
        };
        if let Some(dec) = entry.decoration.as_ref() {
            dec.configure(zxdg_toplevel_decoration_v1::Mode::ServerSide);
        }
        let mut states: Vec<u8> = Vec::new();
        states.extend_from_slice(&(xdg_toplevel::State::Activated as u32).to_ne_bytes());
        if entry.fullscreen {
            states.extend_from_slice(&(xdg_toplevel::State::Fullscreen as u32).to_ne_bytes());
            top.configure(sw, sh, states);
        } else {
            top.configure(0, 0, states);
        }
        xdg.configure(serial);
        entry.configured = true;
    }

    pub fn sync_keyboard_focus(&mut self, dh: &DisplayHandle) {
        let want = self.planner.focused;
        if want == self.kbd_focus_win {
            return;
        }
        if let Some(old_wid) = self.kbd_focus_win {
            if let Some((cid, surf)) = self
                .find_surface_by_win(old_wid)
                .map(|e| (e.client_id.clone(), e.wl_surface.clone()))
            {
                let ser = self.next_serial();
                for (kcid, kbd) in &self.keyboards {
                    if *kcid == cid {
                        kbd.leave(ser, &surf);
                    }
                }
            }
        }
        self.kbd_focus_win = want;
        if let Some(new_wid) = want {
            if let Some((cid, surf)) = self
                .find_surface_by_win(new_wid)
                .map(|e| (e.client_id.clone(), e.wl_surface.clone()))
            {
                let ser = self.next_serial();
                let mod_ser = self.next_serial();
                for (kcid, kbd) in &self.keyboards {
                    if *kcid == cid {
                        kbd.enter(ser, &surf, Vec::new());
                        kbd.modifiers(
                            mod_ser,
                            self.mods.depressed,
                            self.mods.latched,
                            self.mods.locked,
                            self.mods.group,
                        );
                    }
                }
                self.send_selection_to_client(dh, &cid);
            }
        }
    }

    fn send_selection_to_client(&mut self, dh: &DisplayHandle, target_cid: &ClientId) {
        let sel_info = self
            .current_selection
            .as_ref()
            .and_then(|sid| self.data_sources.get(sid).map(|ds| (sid.clone(), ds.mimes.clone())));

        let devs: Vec<WlDataDevice> = self
            .data_devices
            .iter()
            .filter_map(|(cid, dev)| (cid == target_cid).then_some(dev.clone()))
            .collect();

        for dev in devs {
            match &sel_info {
                Some((src_id, mimes)) => {
                    if let Some(client) = dev.client() {
                        if let Ok(offer) = client.create_resource::<WlDataOffer, (), Self>(dh, dev.version(), ()) {
                            self.offer_to_source.insert(offer.id(), src_id.clone());
                            dev.data_offer(&offer);
                            for mime in mimes {
                                offer.offer(mime.clone());
                            }
                            dev.selection(Some(&offer));
                        }
                    }
                }
                None => {
                    dev.selection(None);
                }
            }
        }
    }

    pub fn handle_key(&mut self, dh: &DisplayHandle, code: u32, down: bool) {
        self.sync_keyboard_focus(dh);
        let mods_changed = self.mods.update_key(code, down);
        let Some(foc_wid) = self.kbd_focus_win else {
            return;
        };
        let Some(cid) = self.find_surface_by_win(foc_wid).map(|e| e.client_id.clone()) else {
            return;
        };
        let time = self.now_ms();
        let ser = self.next_serial();
        let mod_ser = if mods_changed { Some(self.next_serial()) } else { None };
        let state = if down {
            wl_keyboard::KeyState::Pressed
        } else {
            wl_keyboard::KeyState::Released
        };
        for (kcid, kbd) in &self.keyboards {
            if *kcid == cid {
                kbd.key(ser, time, code, state);
                if let Some(ms) = mod_ser {
                    kbd.modifiers(
                        ms,
                        self.mods.depressed,
                        self.mods.latched,
                        self.mods.locked,
                        self.mods.group,
                    );
                }
            }
        }
    }

    pub fn process_disconnects(&mut self, dh: &DisplayHandle) {
        let ids: Vec<ClientId> = {
            let mut q = self.disconnect_queue.lock().unwrap();
            std::mem::take(&mut *q)
        };
        if ids.is_empty() {
            return;
        }
        for cid in ids {
            self.pointers.retain(|(c, _)| *c != cid);
            self.keyboards.retain(|(c, _)| *c != cid);
            self.outputs.retain(|(c, _)| *c != cid);
            self.data_devices.retain(|(c, _)| *c != cid);
            let dead_sources: Vec<ObjectId> = self
                .data_sources
                .iter()
                .filter_map(|(k, v)| (v.client_id == cid).then_some(k.clone()))
                .collect();
            for sid in dead_sources {
                self.data_sources.remove(&sid);
                if self.current_selection.as_ref() == Some(&sid) {
                    self.current_selection = None;
                }
                self.offer_to_source.retain(|_, v| *v != sid);
            }
            let dead_wl: Vec<ObjectId> = self
                .surfaces
                .iter()
                .filter_map(|(k, v)| (v.client_id == cid).then_some(k.clone()))
                .collect();
            for wl_id in dead_wl {
                self.unmap_and_remove_surface(&wl_id, true);
            }
        }
        self.sync_keyboard_focus(dh);
    }

    fn unmap_surface(&mut self, wl_id: &ObjectId, is_disconnect: bool) {
        let Some(entry) = self.surfaces.get_mut(wl_id) else {
            return;
        };
        if !entry.mapped {
            return;
        }
        entry.mapped = false;
        entry.attached_dmabuf = None;
        let win_id = entry.win_id;
        let slot = entry.slot;
        let pid = entry.pid;
        let frames = entry.frames;
        if self.pointer_win == Some(win_id) {
            self.pointer_win = None;
        }
        if self.kbd_focus_win == Some(win_id) {
            self.kbd_focus_win = None;
        }
        if self.close_target == Some(win_id) {
            self.close_target = None;
        }
        self.planner.remove_window(win_id, is_disconnect);
        let remaining = self.planner.windows.len();
        let reason = if is_disconnect { "disconnect" } else { "normal" };
        crate::write_log_line(&format!(
            "OS164_COMP unmapped win={win_id} slot={slot} pid={pid} reason={reason} frames={frames} remaining={remaining}\n"
        ));
    }

    fn unmap_and_remove_surface(&mut self, wl_id: &ObjectId, is_disconnect: bool) {
        self.unmap_surface(wl_id, is_disconnect);
        if let Some(entry) = self.surfaces.remove(wl_id) {
            if let Some(xdg) = entry.xdg_surface {
                self.xdg_to_wl.remove(&xdg.id());
            }
            if let Some(top) = entry.xdg_toplevel {
                self.top_to_wl.remove(&top.id());
            }
        }
    }

    fn find_surface_by_win(&self, win_id: u32) -> Option<&SurfaceEntry> {
        self.surfaces.values().find(|s| s.win_id == win_id)
    }

    pub fn handle_pointer_motion(&mut self, dh: &DisplayHandle, x: i32, y: i32) {
        if !self.planner.set_pointer(x, y) {
            return;
        }
        self.dispatch_pointer(dh, true, None);
    }

    pub fn handle_pointer_button(&mut self, dh: &DisplayHandle, down: bool) {
        let px = self.planner.pointer_x;
        let py = self.planner.pointer_y;
        crate::write_log_line(&format!("OS164_COMP button={} x={px} y={py}\n", if down { 1 } else { 0 }));
        self.dispatch_pointer(dh, false, Some(down));
    }

    fn dispatch_pointer(&mut self, dh: &DisplayHandle, is_motion: bool, button: Option<bool>) {
        let px = self.planner.pointer_x;
        let py = self.planner.pointer_y;
        let hit = self.planner.hit_test(px, py);

        if let Some(down) = button {
            if down {
                match hit {
                    HitTarget::Close(wid) => {
                        self.close_target = Some(wid);
                        return;
                    }
                    HitTarget::Titlebar(wid) | HitTarget::Content { win_id: wid, .. } => {
                        if self.planner.focus_and_raise(wid) {
                            if let Some(w) = self.planner.windows.iter().find(|w| w.win_id == wid) {
                                crate::write_log_line(&format!("OS164_COMP focus win={} slot={} pid={}\n", w.win_id, w.slot, w.pid));
                            }
                            self.sync_keyboard_focus(dh);
                        }
                    }
                    HitTarget::None => {}
                }
            } else if let Some(ct) = self.close_target.take() {
                if hit == HitTarget::Close(ct) {
                    if let Some(entry) = self.find_surface_by_win(ct) {
                        crate::write_log_line(&format!("OS164_COMP close win={} slot={} pid={}\n", entry.win_id, entry.slot, entry.pid));
                        if let Some(top) = entry.xdg_toplevel.as_ref() {
                            top.close();
                        }
                    }
                }
                return;
            }
        }

        let new_hover = match hit {
            HitTarget::Content { win_id, local_x, local_y } => Some((win_id, local_x, local_y)),
            _ => None,
        };
        let new_wid = new_hover.map(|(w, _, _)| w);

        if let Some(old_wid) = self.pointer_win {
            if Some(old_wid) != new_wid {
                if let Some((cid, surf)) = self
                    .find_surface_by_win(old_wid)
                    .map(|e| (e.client_id.clone(), e.wl_surface.clone()))
                {
                    let ser = self.next_serial();
                    for (pcid, ptr) in &self.pointers {
                        if *pcid == cid {
                            ptr.leave(ser, &surf);
                            if ptr.version() >= 5 {
                                ptr.frame();
                            }
                        }
                    }
                }
                self.pointer_win = None;
            }
        }

        let Some((wid, lx, ly)) = new_hover else {
            return;
        };
        let Some((cid, surf)) = self
            .find_surface_by_win(wid)
            .map(|e| (e.client_id.clone(), e.wl_surface.clone()))
        else {
            return;
        };

        let time = self.now_ms();
        if self.pointer_win != Some(wid) {
            let ser = self.next_serial();
            for (pcid, ptr) in &self.pointers {
                if *pcid == cid {
                    ptr.enter(ser, &surf, lx as f64, ly as f64);
                    if ptr.version() >= 5 {
                        ptr.frame();
                    }
                }
            }
            self.pointer_win = Some(wid);
        } else if is_motion {
            for (pcid, ptr) in &self.pointers {
                if *pcid == cid {
                    ptr.motion(time, lx as f64, ly as f64);
                    if ptr.version() >= 5 {
                        ptr.frame();
                    }
                }
            }
        }

        if let Some(down) = button {
            let ser = self.next_serial();
            let state = if down {
                wl_pointer::ButtonState::Pressed
            } else {
                wl_pointer::ButtonState::Released
            };
            for (pcid, ptr) in &self.pointers {
                if *pcid == cid {
                    ptr.button(ser, time, BTN_LEFT_LINUX, state);
                    if ptr.version() >= 5 {
                        ptr.frame();
                    }
                }
            }
        }
    }

    pub fn flush_frame_callbacks(&mut self) {
        let now = self.now_ms();
        for entry in self.surfaces.values_mut() {
            for cb in entry.pending_callbacks.drain(..) {
                cb.done(now);
            }
        }
    }
}

impl GlobalDispatch<WlCompositor, ()> for CompositorState {
    fn bind(
        _state: &mut Self,
        _dh: &DisplayHandle,
        _client: &Client,
        resource: New<WlCompositor>,
        _global_data: &(),
        data_init: &mut DataInit<'_, Self>,
    ) {
        data_init.init(resource, ());
    }
}

impl Dispatch<WlCompositor, ()> for CompositorState {
    fn request(
        state: &mut Self,
        client: &Client,
        _resource: &WlCompositor,
        request: wl_compositor::Request,
        _data: &(),
        _dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        match request {
            wl_compositor::Request::CreateSurface { id } => {
                let surf = data_init.init(id, ());
                let (pid, uid) = client
                    .get_data::<CompClientData>()
                    .map(|c| (c.pid, c.uid))
                    .unwrap_or((0, 0));
                let win_id = state.next_win_id;
                state.next_win_id += 1;
                state.surfaces.insert(
                    surf.id(),
                    SurfaceEntry {
                        win_id,
                        client_id: client.id(),
                        pid,
                        uid,
                        wl_surface: surf,
                        xdg_surface: None,
                        xdg_toplevel: None,
                        decoration: None,
                        pending_buffer: None,
                        attached_dmabuf: None,
                        pending_opaque_rects: Vec::new(),
                        pending_callbacks: Vec::new(),
                        preferred_slot: None,
                        fullscreen: false,
                        configured: false,
                        mapped: false,
                        slot: 0,
                        frames: 0,
                        last_width: 0,
                        last_height: 0,
                    },
                );
            }
            wl_compositor::Request::CreateRegion { id } => {
                let reg = data_init.init(id, ());
                state.regions.insert(reg.id(), Vec::new());
            }
            _ => {}
        }
    }
}

impl Dispatch<WlRegion, ()> for CompositorState {
    fn request(
        state: &mut Self,
        _client: &Client,
        resource: &WlRegion,
        request: wl_region::Request,
        _data: &(),
        _dh: &DisplayHandle,
        _data_init: &mut DataInit<'_, Self>,
    ) {
        let rid = resource.id();
        match request {
            wl_region::Request::Add { x, y, width, height } => {
                if width > 0 && height > 0 {
                    state.regions.entry(rid).or_default().push((x, y, width, height));
                }
            }
            wl_region::Request::Subtract { x, y, width, height } => {
                if let Some(rects) = state.regions.get_mut(&rid) {
                    rects.retain(|&(rx, ry, rw, rh)| {
                        !(rx >= x && ry >= y && rx + rw <= x + width && ry + rh <= y + height)
                    });
                }
            }
            wl_region::Request::Destroy => {
                state.regions.remove(&rid);
            }
            _ => {}
        }
    }
}

impl Dispatch<WlCallback, ()> for CompositorState {
    fn request(
        _state: &mut Self,
        _client: &Client,
        _resource: &WlCallback,
        _request: wl_callback::Request,
        _data: &(),
        _dh: &DisplayHandle,
        _data_init: &mut DataInit<'_, Self>,
    ) {
    }
}

impl Dispatch<WlSurface, ()> for CompositorState {
    fn request(
        state: &mut Self,
        _client: &Client,
        resource: &WlSurface,
        request: wl_surface::Request,
        _data: &(),
        dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        let wl_id = resource.id();
        match request {
            wl_surface::Request::Attach { buffer, .. } => {
                if let Some(e) = state.surfaces.get_mut(&wl_id) {
                    e.pending_buffer = buffer;
                }
            }
            wl_surface::Request::SetOpaqueRegion { region } => {
                let rects = region
                    .and_then(|r| state.regions.get(&r.id()).cloned())
                    .unwrap_or_default();
                if let Some(e) = state.surfaces.get_mut(&wl_id) {
                    e.pending_opaque_rects = rects;
                }
            }
            wl_surface::Request::Frame { callback } => {
                let cb = data_init.init(callback, ());
                if let Some(e) = state.surfaces.get_mut(&wl_id) {
                    e.pending_callbacks.push(cb);
                }
            }
            wl_surface::Request::Commit => {
                let (has_top, need_init_cfg) = match state.surfaces.get(&wl_id) {
                    Some(e) => (e.xdg_toplevel.is_some(), e.xdg_toplevel.is_some() && !e.configured),
                    None => (false, false),
                };
                if need_init_cfg {
                    state.send_toplevel_configure(&wl_id);
                }

                let pending_buf = state
                    .surfaces
                    .get_mut(&wl_id)
                    .and_then(|e| e.pending_buffer.take());

                let Some(buf) = pending_buf else {
                    if has_top {
                        // Opaque region update without new buffer can still change scanout eligibility!
                        let upd = state.surfaces.get(&wl_id).and_then(|e| {
                            if !e.mapped {
                                return None;
                            }
                            let cov = region_covers_rect(&e.pending_opaque_rects, e.last_width, e.last_height);
                            Some((e.win_id, cov))
                        });
                        if let Some((wid, cov)) = upd {
                            if let Some(w) = state.planner.windows.iter_mut().find(|w| w.win_id == wid) {
                                if w.opaque_region_covers != cov {
                                    w.opaque_region_covers = cov;
                                    state.planner.dirty = true;
                                    state.pending_frame_logs.push(wid);
                                }
                            }
                        }
                    }
                    return;
                };

                if !has_top {
                    buf.release();
                    return;
                }

                let Some(bdata) = buf.data::<BufferData>() else {
                    buf.release();
                    return;
                };

                let (w, h, pkind, raw_pixels, dmabuf_arc) = match bdata {
                    BufferData::Shm(sd) => {
                        let copied = {
                            let pool = sd.pool.lock().unwrap();
                            pool.copy_pixels(sd.offset, sd.width as usize, sd.height as usize, sd.stride)
                        };
                        buf.release();
                        let Some(px) = copied else { return };
                        (sd.width, sd.height, sd.pixel_kind, px, None)
                    }
                    BufferData::Dmabuf(db) => {
                        let arc = Arc::clone(db);
                        buf.release();
                        // Zero-copy path: leave raw_pixels empty; only read on demand if Composite is required!
                        (arc.width, arc.height, arc.pixel_kind, Vec::new(), Some(arc))
                    }
                };

                let is_fullscreen = state.surfaces.get(&wl_id).map(|e| e.fullscreen).unwrap_or(false);
                let (cw, ch, pixels) = if !is_fullscreen && dmabuf_arc.is_none() {
                    let max_w = 480;
                    let max_h = state.planner.screen_h - crate::planner::TITLEBAR_H - 16;
                    let nw = w.min(max_w);
                    let nh = h.min(max_h);
                    if nw == w && nh == h {
                        (w, h, raw_pixels)
                    } else {
                        let mut cropped = vec![0u32; (nw as usize) * (nh as usize)];
                        for y in 0..(nh as usize) {
                            let s0 = y * (w as usize);
                            let d0 = y * (nw as usize);
                            cropped[d0..d0 + nw as usize].copy_from_slice(&raw_pixels[s0..s0 + nw as usize]);
                        }
                        (nw, nh, cropped)
                    }
                } else {
                    (w, h, raw_pixels)
                };

                let is_mapped = state.surfaces.get(&wl_id).map(|e| e.mapped).unwrap_or(false);
                let pref = state.surfaces.get(&wl_id).and_then(|e| e.preferred_slot);
                let slot = if is_mapped {
                    state.surfaces.get(&wl_id).unwrap().slot
                } else {
                    state.planner.alloc_slot(pref)
                };

                let (win_state, first_map_info) = {
                    let Some(e) = state.surfaces.get_mut(&wl_id) else {
                        return;
                    };
                    let first = !e.mapped;
                    if first {
                        e.slot = slot;
                        e.mapped = true;
                    }
                    e.frames += 1;
                    e.last_width = cw;
                    e.last_height = ch;
                    let dmabuf_fb_id = dmabuf_arc.as_ref().map(|d| d.fb.fb_id);
                    e.attached_dmabuf = dmabuf_arc;
                    let opaque_region_covers = region_covers_rect(&e.pending_opaque_rects, cw, ch);
                    let ws = WindowState {
                        win_id: e.win_id,
                        slot: e.slot,
                        pid: e.pid,
                        uid: e.uid,
                        fullscreen: e.fullscreen,
                        opaque_region_covers,
                        pixel_kind: pkind,
                        dmabuf_fb_id,
                        x: 0,
                        y: 0,
                        width: cw,
                        height: ch,
                        frames: e.frames,
                        pixels,
                    };
                    (ws, first.then(|| (e.client_id.clone(), e.wl_surface.clone())))
                };
                if let Some((cid, surf)) = first_map_info {
                    for (ocid, out) in &state.outputs {
                        if *ocid == cid {
                            surf.enter(out);
                        }
                    }
                }
                let wid = win_state.win_id;
                state.planner.upsert_window(win_state);
                state.sync_keyboard_focus(dh);
                state.pending_frame_logs.push(wid);
            }
            wl_surface::Request::Destroy => {
                state.unmap_and_remove_surface(&wl_id, false);
                state.sync_keyboard_focus(dh);
            }
            _ => {}
        }
    }
}

impl GlobalDispatch<WlShm, ()> for CompositorState {
    fn bind(
        _state: &mut Self,
        _dh: &DisplayHandle,
        _client: &Client,
        resource: New<WlShm>,
        _global_data: &(),
        data_init: &mut DataInit<'_, Self>,
    ) {
        let shm = data_init.init(resource, ());
        shm.format(wl_shm::Format::Argb8888);
        shm.format(wl_shm::Format::Xrgb8888);
    }
}

impl Dispatch<WlShm, ()> for CompositorState {
    fn request(
        _state: &mut Self,
        _client: &Client,
        _resource: &WlShm,
        request: wl_shm::Request,
        _data: &(),
        _dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        if let wl_shm::Request::CreatePool { id, fd, size } = request {
            if let Some(pool) = ShmPoolData::new(fd, size.max(0) as usize) {
                data_init.init(id, Arc::new(Mutex::new(pool)));
            }
        }
    }
}

impl Dispatch<WlShmPool, Arc<Mutex<ShmPoolData>>> for CompositorState {
    fn request(
        _state: &mut Self,
        _client: &Client,
        _resource: &WlShmPool,
        request: wl_shm_pool::Request,
        data: &Arc<Mutex<ShmPoolData>>,
        _dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        match request {
            wl_shm_pool::Request::CreateBuffer {
                id,
                offset,
                width,
                height,
                stride,
                format,
            } => {
                let pixel_kind = match format {
                    WEnum::Value(wl_shm::Format::Xrgb8888) => PixelKind::Xrgb8888,
                    _ => PixelKind::Argb8888,
                };
                data_init.init(
                    id,
                    BufferData::Shm(ShmBufferData {
                        pool: Arc::clone(data),
                        offset: offset.max(0) as usize,
                        width,
                        height,
                        stride: stride.max(0) as usize,
                        pixel_kind,
                    }),
                );
            }
            wl_shm_pool::Request::Resize { size } => {
                if size > 0 {
                    data.lock().unwrap().remap(size as usize);
                }
            }
            wl_shm_pool::Request::Destroy => {}
            _ => {}
        }
    }
}

impl Dispatch<WlBuffer, BufferData> for CompositorState {
    fn request(
        _state: &mut Self,
        _client: &Client,
        _resource: &WlBuffer,
        _request: wl_buffer::Request,
        _data: &BufferData,
        _dh: &DisplayHandle,
        _data_init: &mut DataInit<'_, Self>,
    ) {
    }
}

impl GlobalDispatch<ZwpLinuxDmabufV1, ()> for CompositorState {
    fn bind(
        _state: &mut Self,
        _dh: &DisplayHandle,
        _client: &Client,
        resource: New<ZwpLinuxDmabufV1>,
        _global_data: &(),
        data_init: &mut DataInit<'_, Self>,
    ) {
        let dmabuf = data_init.init(resource, ());
        dmabuf.format(DRM_FORMAT_XRGB8888);
        dmabuf.format(DRM_FORMAT_ARGB8888);
        if dmabuf.version() >= 3 {
            dmabuf.modifier(DRM_FORMAT_XRGB8888, 0, DRM_FORMAT_MOD_LINEAR as u32);
            dmabuf.modifier(DRM_FORMAT_ARGB8888, 0, DRM_FORMAT_MOD_LINEAR as u32);
        }
    }
}

impl Dispatch<ZwpLinuxDmabufV1, ()> for CompositorState {
    fn request(
        _state: &mut Self,
        _client: &Client,
        _resource: &ZwpLinuxDmabufV1,
        request: zwp_linux_dmabuf_v1::Request,
        _data: &(),
        _dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        if let zwp_linux_dmabuf_v1::Request::CreateParams { params_id } = request {
            data_init.init(params_id, Mutex::new(DmabufParamsState::default()));
        }
    }
}

impl Dispatch<ZwpLinuxBufferParamsV1, Mutex<DmabufParamsState>> for CompositorState {
    fn request(
        state: &mut Self,
        client: &Client,
        resource: &ZwpLinuxBufferParamsV1,
        request: zwp_linux_buffer_params_v1::Request,
        data: &Mutex<DmabufParamsState>,
        dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        match request {
            zwp_linux_buffer_params_v1::Request::Add {
                fd,
                plane_idx,
                offset,
                stride,
                modifier_hi,
                modifier_lo,
            } => {
                if plane_idx == 0 {
                    let modifier = ((modifier_hi as u64) << 32) | (modifier_lo as u64);
                    data.lock().unwrap().plane0 = Some((fd, offset, stride, modifier));
                }
            }
            zwp_linux_buffer_params_v1::Request::CreateImmed {
                buffer_id,
                width,
                height,
                format,
                ..
            } => {
                let p0 = data.lock().unwrap().plane0.take();
                let Some((fd, offset, stride, modifier)) = p0 else {
                    resource.failed();
                    return;
                };
                match ImportedDmabufFb::import(
                    state.drm_fd,
                    fd.as_raw_fd(),
                    width as u32,
                    height as u32,
                    format,
                    stride,
                    offset,
                    modifier,
                ) {
                    Ok(fb) => {
                        let fb_id = fb.fb_id;
                        let pixel_kind = if format == DRM_FORMAT_XRGB8888 {
                            PixelKind::Xrgb8888
                        } else {
                            PixelKind::Argb8888
                        };
                        let db = Arc::new(DmabufBufferData {
                            fb,
                            _fd: fd,
                            width,
                            height,
                            stride: stride as usize,
                            offset: offset as usize,
                            pixel_kind,
                        });
                        data_init.init(buffer_id, BufferData::Dmabuf(db));
                        state.planner.metrics.dmabuf_imports += 1;
                        crate::write_log_line(&format!(
                            "OS165_COMP dmabuf_import fb={fb_id} w={width} h={height} fmt=0x{format:08x} stride={stride}\n"
                        ));
                    }
                    Err(e) => {
                        crate::write_log_line(&format!("OS165_COMP dmabuf_import_failed err={e}\n"));
                        resource.failed();
                    }
                }
            }
            zwp_linux_buffer_params_v1::Request::Create {
                width,
                height,
                format,
                ..
            } => {
                let p0 = data.lock().unwrap().plane0.take();
                let Some((fd, offset, stride, modifier)) = p0 else {
                    resource.failed();
                    return;
                };
                match ImportedDmabufFb::import(
                    state.drm_fd,
                    fd.as_raw_fd(),
                    width as u32,
                    height as u32,
                    format,
                    stride,
                    offset,
                    modifier,
                ) {
                    Ok(fb) => {
                        let fb_id = fb.fb_id;
                        let pixel_kind = if format == DRM_FORMAT_XRGB8888 {
                            PixelKind::Xrgb8888
                        } else {
                            PixelKind::Argb8888
                        };
                        let db = Arc::new(DmabufBufferData {
                            fb,
                            _fd: fd,
                            width,
                            height,
                            stride: stride as usize,
                            offset: offset as usize,
                            pixel_kind,
                        });
                        if let Ok(buf) = client.create_resource::<WlBuffer, BufferData, Self>(dh, 1, BufferData::Dmabuf(db)) {
                            state.planner.metrics.dmabuf_imports += 1;
                            crate::write_log_line(&format!(
                                "OS165_COMP dmabuf_import fb={fb_id} w={width} h={height} fmt=0x{format:08x} stride={stride}\n"
                            ));
                            resource.created(&buf);
                        } else {
                            resource.failed();
                        }
                    }
                    Err(e) => {
                        crate::write_log_line(&format!("OS165_COMP dmabuf_import_failed err={e}\n"));
                        resource.failed();
                    }
                }
            }
            zwp_linux_buffer_params_v1::Request::Destroy => {}
            _ => {}
        }
    }
}

impl GlobalDispatch<WlSeat, ()> for CompositorState {
    fn bind(
        _state: &mut Self,
        _dh: &DisplayHandle,
        _client: &Client,
        resource: New<WlSeat>,
        _global_data: &(),
        data_init: &mut DataInit<'_, Self>,
    ) {
        let seat = data_init.init(resource, ());
        seat.capabilities(wl_seat::Capability::Pointer | wl_seat::Capability::Keyboard);
        if seat.version() >= 2 {
            seat.name("seat0".to_string());
        }
    }
}

impl Dispatch<WlSeat, ()> for CompositorState {
    fn request(
        state: &mut Self,
        client: &Client,
        _resource: &WlSeat,
        request: wl_seat::Request,
        _data: &(),
        _dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        match request {
            wl_seat::Request::GetPointer { id } => {
                let ptr = data_init.init(id, ());
                state.pointers.push((client.id(), ptr));
            }
            wl_seat::Request::GetKeyboard { id } => {
                let kbd = data_init.init(id, ());
                if let Ok((fd, size)) = create_keymap_fd() {
                    kbd.keymap(wl_keyboard::KeymapFormat::XkbV1, fd.as_fd(), size);
                }
                if kbd.version() >= 4 {
                    kbd.repeat_info(25, 400);
                }
                let cid = client.id();
                if let Some(foc_wid) = state.kbd_focus_win {
                    if let Some((fcid, surf)) = state
                        .find_surface_by_win(foc_wid)
                        .map(|e| (e.client_id.clone(), e.wl_surface.clone()))
                    {
                        if fcid == cid {
                            let ser = state.next_serial();
                            let mser = state.next_serial();
                            kbd.enter(ser, &surf, Vec::new());
                            kbd.modifiers(
                                mser,
                                state.mods.depressed,
                                state.mods.latched,
                                state.mods.locked,
                                state.mods.group,
                            );
                        }
                    }
                }
                state.keyboards.push((cid, kbd));
            }
            _ => {}
        }
    }
}

impl Dispatch<WlPointer, ()> for CompositorState {
    fn request(
        state: &mut Self,
        _client: &Client,
        resource: &WlPointer,
        request: wl_pointer::Request,
        _data: &(),
        _dh: &DisplayHandle,
        _data_init: &mut DataInit<'_, Self>,
    ) {
        if let wl_pointer::Request::Release = request {
            let rid = resource.id();
            state.pointers.retain(|(_, p)| p.id() != rid);
        }
    }
}

impl Dispatch<WlKeyboard, ()> for CompositorState {
    fn request(
        state: &mut Self,
        _client: &Client,
        resource: &WlKeyboard,
        request: wl_keyboard::Request,
        _data: &(),
        _dh: &DisplayHandle,
        _data_init: &mut DataInit<'_, Self>,
    ) {
        if let wl_keyboard::Request::Release = request {
            let rid = resource.id();
            state.keyboards.retain(|(_, k)| k.id() != rid);
        }
    }
}

impl GlobalDispatch<WlDataDeviceManager, ()> for CompositorState {
    fn bind(
        _state: &mut Self,
        _dh: &DisplayHandle,
        _client: &Client,
        resource: New<WlDataDeviceManager>,
        _global_data: &(),
        data_init: &mut DataInit<'_, Self>,
    ) {
        data_init.init(resource, ());
    }
}

impl Dispatch<WlDataDeviceManager, ()> for CompositorState {
    fn request(
        state: &mut Self,
        client: &Client,
        _resource: &WlDataDeviceManager,
        request: wl_data_device_manager::Request,
        _data: &(),
        dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        match request {
            wl_data_device_manager::Request::CreateDataSource { id } => {
                let src = data_init.init(id, ());
                state.data_sources.insert(
                    src.id(),
                    DataSourceEntry {
                        client_id: client.id(),
                        source: src,
                        mimes: Vec::new(),
                    },
                );
            }
            wl_data_device_manager::Request::GetDataDevice { id, .. } => {
                let dev = data_init.init(id, ());
                let cid = client.id();
                state.data_devices.push((cid.clone(), dev));
                if let Some(foc_wid) = state.kbd_focus_win {
                    if state.find_surface_by_win(foc_wid).map(|e| &e.client_id) == Some(&cid) {
                        state.send_selection_to_client(dh, &cid);
                    }
                }
            }
            _ => {}
        }
    }
}

impl Dispatch<WlDataSource, ()> for CompositorState {
    fn request(
        state: &mut Self,
        _client: &Client,
        resource: &WlDataSource,
        request: wl_data_source::Request,
        _data: &(),
        _dh: &DisplayHandle,
        _data_init: &mut DataInit<'_, Self>,
    ) {
        let sid = resource.id();
        match request {
            wl_data_source::Request::Offer { mime_type } => {
                if let Some(ds) = state.data_sources.get_mut(&sid) {
                    if !ds.mimes.contains(&mime_type) {
                        ds.mimes.push(mime_type);
                    }
                }
            }
            wl_data_source::Request::Destroy => {
                state.data_sources.remove(&sid);
                if state.current_selection.as_ref() == Some(&sid) {
                    state.current_selection = None;
                }
                state.offer_to_source.retain(|_, v| *v != sid);
            }
            _ => {}
        }
    }
}

impl Dispatch<WlDataDevice, ()> for CompositorState {
    fn request(
        state: &mut Self,
        _client: &Client,
        resource: &WlDataDevice,
        request: wl_data_device::Request,
        _data: &(),
        dh: &DisplayHandle,
        _data_init: &mut DataInit<'_, Self>,
    ) {
        match request {
            wl_data_device::Request::SetSelection { source, .. } => {
                let new_sel = source.map(|s| s.id());
                if let Some(old_id) = state.current_selection.take() {
                    if Some(&old_id) != new_sel.as_ref() {
                        if let Some(old_ds) = state.data_sources.get(&old_id) {
                            old_ds.source.cancelled();
                        }
                    }
                }
                state.current_selection = new_sel;
                if let Some(foc_wid) = state.kbd_focus_win {
                    if let Some(cid) = state.find_surface_by_win(foc_wid).map(|e| e.client_id.clone()) {
                        state.send_selection_to_client(dh, &cid);
                    }
                }
            }
            wl_data_device::Request::Release => {
                let rid = resource.id();
                state.data_devices.retain(|(_, d)| d.id() != rid);
            }
            _ => {}
        }
    }
}

impl Dispatch<WlDataOffer, ()> for CompositorState {
    fn request(
        state: &mut Self,
        client: &Client,
        resource: &WlDataOffer,
        request: wl_data_offer::Request,
        _data: &(),
        _dh: &DisplayHandle,
        _data_init: &mut DataInit<'_, Self>,
    ) {
        let oid = resource.id();
        match request {
            wl_data_offer::Request::Receive { mime_type, fd } => {
                if let Some(src_id) = state.offer_to_source.get(&oid).cloned() {
                    if let Some(ds) = state.data_sources.get(&src_id) {
                        ds.source.send(mime_type.clone(), fd.as_fd());
                        state.planner.metrics.clipboard_transfers += 1;
                        let to_pid = client.get_data::<CompClientData>().map(|c| c.pid).unwrap_or(0);
                        crate::write_log_line(&format!(
                            "OS165_COMP clipboard_transfer mime={mime_type} to_pid={to_pid}\n"
                        ));
                    }
                }
            }
            wl_data_offer::Request::Destroy => {
                state.offer_to_source.remove(&oid);
            }
            _ => {}
        }
    }
}

impl GlobalDispatch<WlOutput, ()> for CompositorState {
    fn bind(
        state: &mut Self,
        _dh: &DisplayHandle,
        client: &Client,
        resource: New<WlOutput>,
        _global_data: &(),
        data_init: &mut DataInit<'_, Self>,
    ) {
        let out = data_init.init(resource, ());
        out.geometry(
            0,
            0,
            271,
            159,
            wl_output::Subpixel::Unknown,
            "AutoOS".to_string(),
            "DRM-KMS".to_string(),
            wl_output::Transform::Normal,
        );
        out.mode(
            wl_output::Mode::Current | wl_output::Mode::Preferred,
            state.planner.screen_w,
            state.planner.screen_h,
            60000,
        );
        if out.version() >= 2 {
            out.scale(1);
            out.done();
        }
        state.outputs.push((client.id(), out));
    }
}

impl Dispatch<WlOutput, ()> for CompositorState {
    fn request(
        _state: &mut Self,
        _client: &Client,
        _resource: &WlOutput,
        _request: wl_output::Request,
        _data: &(),
        _dh: &DisplayHandle,
        _data_init: &mut DataInit<'_, Self>,
    ) {
    }
}

impl GlobalDispatch<XdgWmBase, ()> for CompositorState {
    fn bind(
        _state: &mut Self,
        _dh: &DisplayHandle,
        _client: &Client,
        resource: New<XdgWmBase>,
        _global_data: &(),
        data_init: &mut DataInit<'_, Self>,
    ) {
        data_init.init(resource, ());
    }
}

impl Dispatch<XdgWmBase, ()> for CompositorState {
    fn request(
        state: &mut Self,
        _client: &Client,
        _resource: &XdgWmBase,
        request: xdg_wm_base::Request,
        _data: &(),
        _dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        match request {
            xdg_wm_base::Request::GetXdgSurface { id, surface } => {
                let xdg = data_init.init(id, surface.id());
                state.xdg_to_wl.insert(xdg.id(), surface.id());
                if let Some(e) = state.surfaces.get_mut(&surface.id()) {
                    e.xdg_surface = Some(xdg);
                }
            }
            xdg_wm_base::Request::Pong { .. } | xdg_wm_base::Request::Destroy => {}
            _ => {}
        }
    }
}

impl Dispatch<XdgSurface, ObjectId> for CompositorState {
    fn request(
        state: &mut Self,
        _client: &Client,
        resource: &XdgSurface,
        request: xdg_surface::Request,
        wl_id: &ObjectId,
        _dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        match request {
            xdg_surface::Request::GetToplevel { id } => {
                let top = data_init.init(id, wl_id.clone());
                state.top_to_wl.insert(top.id(), wl_id.clone());
                if let Some(e) = state.surfaces.get_mut(wl_id) {
                    e.xdg_toplevel = Some(top);
                }
            }
            xdg_surface::Request::AckConfigure { .. } => {}
            xdg_surface::Request::Destroy => {
                state.unmap_surface(wl_id, false);
                state.xdg_to_wl.remove(&resource.id());
                if let Some(e) = state.surfaces.get_mut(wl_id) {
                    e.xdg_surface = None;
                }
            }
            _ => {}
        }
    }
}

impl Dispatch<XdgToplevel, ObjectId> for CompositorState {
    fn request(
        state: &mut Self,
        _client: &Client,
        resource: &XdgToplevel,
        request: xdg_toplevel::Request,
        wl_id: &ObjectId,
        _dh: &DisplayHandle,
        _data_init: &mut DataInit<'_, Self>,
    ) {
        match request {
            xdg_toplevel::Request::SetAppId { app_id } => {
                if let Some(e) = state.surfaces.get_mut(wl_id) {
                    if app_id.contains("notes") || app_id == "clip_b" {
                        e.preferred_slot = Some(1);
                    } else if app_id == "crash" || app_id == "popup" {
                        e.preferred_slot = Some(2);
                    }
                }
            }
            xdg_toplevel::Request::SetTitle { title } => {
                if let Some(e) = state.surfaces.get_mut(wl_id) {
                    if title.contains("Notes") || title == "clip_b" {
                        e.preferred_slot = Some(1);
                    } else if title == "crash" || title == "popup" {
                        e.preferred_slot = Some(2);
                    }
                }
            }
            xdg_toplevel::Request::SetFullscreen { .. } => {
                let already = state
                    .surfaces
                    .get_mut(wl_id)
                    .map(|e| {
                        e.fullscreen = true;
                        e.configured
                    })
                    .unwrap_or(false);
                if already {
                    state.send_toplevel_configure(wl_id);
                }
            }
            xdg_toplevel::Request::UnsetFullscreen => {
                let already = state
                    .surfaces
                    .get_mut(wl_id)
                    .map(|e| {
                        e.fullscreen = false;
                        e.configured
                    })
                    .unwrap_or(false);
                if already {
                    state.send_toplevel_configure(wl_id);
                }
            }
            xdg_toplevel::Request::Destroy => {
                state.unmap_surface(wl_id, false);
                state.top_to_wl.remove(&resource.id());
                if let Some(e) = state.surfaces.get_mut(wl_id) {
                    e.xdg_toplevel = None;
                }
            }
            _ => {}
        }
    }
}

impl GlobalDispatch<ZxdgDecorationManagerV1, ()> for CompositorState {
    fn bind(
        _state: &mut Self,
        _dh: &DisplayHandle,
        _client: &Client,
        resource: New<ZxdgDecorationManagerV1>,
        _global_data: &(),
        data_init: &mut DataInit<'_, Self>,
    ) {
        data_init.init(resource, ());
    }
}

impl Dispatch<ZxdgDecorationManagerV1, ()> for CompositorState {
    fn request(
        state: &mut Self,
        _client: &Client,
        _resource: &ZxdgDecorationManagerV1,
        request: zxdg_decoration_manager_v1::Request,
        _data: &(),
        _dh: &DisplayHandle,
        data_init: &mut DataInit<'_, Self>,
    ) {
        if let zxdg_decoration_manager_v1::Request::GetToplevelDecoration { id, toplevel } = request {
            let dec = data_init.init(id, ());
            if let Some(wl_id) = state.top_to_wl.get(&toplevel.id()).cloned() {
                if let Some(e) = state.surfaces.get_mut(&wl_id) {
                    e.decoration = Some(dec.clone());
                }
            }
            dec.configure(zxdg_toplevel_decoration_v1::Mode::ServerSide);
        }
    }
}

impl Dispatch<ZxdgToplevelDecorationV1, ()> for CompositorState {
    fn request(
        _state: &mut Self,
        _client: &Client,
        resource: &ZxdgToplevelDecorationV1,
        request: zxdg_toplevel_decoration_v1::Request,
        _data: &(),
        _dh: &DisplayHandle,
        _data_init: &mut DataInit<'_, Self>,
    ) {
        if let zxdg_toplevel_decoration_v1::Request::SetMode { .. } = request {
            resource.configure(zxdg_toplevel_decoration_v1::Mode::ServerSide);
        }
    }
}
