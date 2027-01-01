//! Direct Linux DRM/KMS Atomic Modesetting backend (zero libdrm.so C library dependency).
//! Phase 2 extensions:
//!   - Full multi-plane enumeration (PRIMARY / CURSOR / OVERLAY) & hardware cursor plane preflight
//!   - Real PRIME dma-buf zero-copy import (`DRM_IOCTL_PRIME_FD_TO_HANDLE` + `ADDFB2` + `ATOMIC_TEST_ONLY`)
//!   - Real Atomic DPMS sleep (`ACTIVE=0`, `CRTC_ID=0`, `MODE_ID=0`) & wake (`ACTIVE=1`)
//! Works identically on Linux 6.18 (Aunix ARM64 KVM) and StarryOS ARM64 KVM (0 patches).

use std::ffi::CStr;
use std::fs::{File, OpenOptions};
use std::io;
use std::os::unix::io::{AsRawFd, RawFd};
use std::ptr;

const DRM_IOCTL_BASE: u64 = b'd' as u64;
const IOC_NRBITS: u32 = 8;
const IOC_TYPEBITS: u32 = 8;
const IOC_SIZEBITS: u32 = 14;
const IOC_NRSHIFT: u32 = 0;
const IOC_TYPESHIFT: u32 = IOC_NRSHIFT + IOC_NRBITS;
const IOC_SIZESHIFT: u32 = IOC_TYPESHIFT + IOC_TYPEBITS;
const IOC_DIRSHIFT: u32 = IOC_SIZESHIFT + IOC_SIZEBITS;
const IOC_WRITE: u64 = 1;
const IOC_READ: u64 = 2;

const fn ioc(dir: u64, ty: u64, nr: u64, size: usize) -> libc::Ioctl {
    ((dir << IOC_DIRSHIFT)
        | (ty << IOC_TYPESHIFT)
        | (nr << IOC_NRSHIFT)
        | ((size as u64) << IOC_SIZESHIFT)) as libc::Ioctl
}

const fn iow<T>(nr: u64) -> libc::Ioctl {
    ioc(IOC_WRITE, DRM_IOCTL_BASE, nr, std::mem::size_of::<T>())
}

const fn iowr<T>(nr: u64) -> libc::Ioctl {
    ioc(IOC_READ | IOC_WRITE, DRM_IOCTL_BASE, nr, std::mem::size_of::<T>())
}

const DRM_CAP_DUMB_BUFFER: u64 = 1;
const DRM_CAP_PRIME: u64 = 5;
const DRM_CLIENT_CAP_UNIVERSAL_PLANES: u64 = 2;
const DRM_CLIENT_CAP_ATOMIC: u64 = 3;

const DRM_MODE_OBJECT_CRTC: u32 = 0xcccc_cccc;
const DRM_MODE_OBJECT_CONNECTOR: u32 = 0xc0c0_c0c0;
const DRM_MODE_OBJECT_PLANE: u32 = 0xeeee_eeee;

const DRM_MODE_ATOMIC_TEST_ONLY: u32 = 0x0100;
const DRM_MODE_ATOMIC_ALLOW_MODESET: u32 = 0x0400;
const DRM_MODE_FB_MODIFIERS: u32 = 1 << 1;

pub const DRM_FORMAT_XRGB8888: u32 = 0x3432_5258; // 'XR24'
pub const DRM_FORMAT_ARGB8888: u32 = 0x3432_5241; // 'AR24'
pub const DRM_FORMAT_MOD_LINEAR: u64 = 0;
pub const DRM_FORMAT_MOD_INVALID: u64 = 0x00ff_ffff_ffff_ffff;

#[repr(C)]
#[derive(Default)]
struct DrmGetCap {
    capability: u64,
    value: u64,
}

#[repr(C)]
#[derive(Default)]
struct DrmSetClientCap {
    capability: u64,
    value: u64,
}

#[repr(C)]
#[derive(Default)]
struct DrmGemClose {
    handle: u32,
    pad: u32,
}

#[repr(C)]
#[derive(Default)]
struct DrmPrimeHandle {
    handle: u32,
    flags: u32,
    fd: i32,
}

#[repr(C)]
#[derive(Default)]
struct DrmModeCardRes {
    fb_id_ptr: u64,
    crtc_id_ptr: u64,
    connector_id_ptr: u64,
    encoder_id_ptr: u64,
    count_fbs: u32,
    count_crtcs: u32,
    count_connectors: u32,
    count_encoders: u32,
    min_width: u32,
    max_width: u32,
    min_height: u32,
    max_height: u32,
}

#[repr(C)]
#[derive(Clone, Copy)]
struct DrmModeModeInfo {
    clock: u32,
    hdisplay: u16,
    hsync_start: u16,
    hsync_end: u16,
    htotal: u16,
    hskew: u16,
    vdisplay: u16,
    vsync_start: u16,
    vsync_end: u16,
    vtotal: u16,
    vscan: u16,
    vrefresh: u32,
    flags: u32,
    type_: u32,
    name: [u8; 32],
}

impl Default for DrmModeModeInfo {
    fn default() -> Self {
        unsafe { std::mem::zeroed() }
    }
}

#[repr(C)]
#[derive(Default)]
struct DrmModeGetConnector {
    encoders_ptr: u64,
    modes_ptr: u64,
    props_ptr: u64,
    prop_values_ptr: u64,
    count_modes: u32,
    count_props: u32,
    count_encoders: u32,
    encoder_id: u32,
    connector_id: u32,
    connector_type: u32,
    connector_type_id: u32,
    connection: u32,
    mm_width: u32,
    mm_height: u32,
    subpixel: u32,
    pad: u32,
}

#[repr(C)]
#[derive(Default)]
struct DrmModeGetPlaneRes {
    plane_id_ptr: u64,
    count_planes: u32,
}

#[repr(C)]
#[derive(Default)]
struct DrmModeObjGetProps {
    props_ptr: u64,
    prop_values_ptr: u64,
    count_props: u32,
    obj_id: u32,
    obj_type: u32,
}

#[repr(C)]
struct DrmModeGetProperty {
    values_ptr: u64,
    enum_blob_ptr: u64,
    prop_id: u32,
    flags: u32,
    name: [u8; 32],
    count_values: u32,
    count_enum_blobs: u32,
}

impl Default for DrmModeGetProperty {
    fn default() -> Self {
        unsafe { std::mem::zeroed() }
    }
}

#[repr(C)]
#[derive(Default)]
struct DrmModeCreateDumb {
    height: u32,
    width: u32,
    bpp: u32,
    flags: u32,
    handle: u32,
    pitch: u32,
    size: u64,
}

#[repr(C)]
#[derive(Default)]
struct DrmModeMapDumb {
    handle: u32,
    pad: u32,
    offset: u64,
}

#[repr(C)]
#[derive(Default)]
struct DrmModeDestroyDumb {
    handle: u32,
}

#[repr(C)]
#[derive(Default)]
struct DrmModeFbCmd2 {
    fb_id: u32,
    width: u32,
    height: u32,
    pixel_format: u32,
    flags: u32,
    handles: [u32; 4],
    pitches: [u32; 4],
    offsets: [u32; 4],
    modifier: [u64; 4],
}

#[repr(C)]
#[derive(Default)]
struct DrmModeCreateBlob {
    data: u64,
    length: u32,
    blob_id: u32,
}

#[repr(C)]
#[derive(Default)]
struct DrmModeDestroyBlob {
    blob_id: u32,
}

#[repr(C)]
#[derive(Default)]
struct DrmModeAtomic {
    flags: u32,
    count_objs: u32,
    objs_ptr: u64,
    count_props_ptr: u64,
    props_ptr: u64,
    prop_values_ptr: u64,
    reserved: u64,
    user_data: u64,
}

fn drm_ioctl<T>(fd: RawFd, req: libc::Ioctl, data: &mut T) -> io::Result<()> {
    loop {
        let rc = unsafe { libc::ioctl(fd, req, data as *mut T) };
        if rc == 0 {
            return Ok(());
        }
        let err = io::Error::last_os_error();
        if err.raw_os_error() == Some(libc::EINTR) {
            continue;
        }
        return Err(err);
    }
}

fn find_prop(fd: RawFd, obj_id: u32, obj_type: u32, want: &str) -> io::Result<Option<(u32, u64)>> {
    let mut gp = DrmModeObjGetProps {
        obj_id,
        obj_type,
        ..Default::default()
    };
    drm_ioctl(fd, iowr::<DrmModeObjGetProps>(0xB9), &mut gp)?;
    let n = gp.count_props as usize;
    if n == 0 {
        return Ok(None);
    }
    let mut ids = vec![0u32; n];
    let mut vals = vec![0u64; n];
    gp.props_ptr = ids.as_mut_ptr() as u64;
    gp.prop_values_ptr = vals.as_mut_ptr() as u64;
    drm_ioctl(fd, iowr::<DrmModeObjGetProps>(0xB9), &mut gp)?;
    for i in 0..n {
        let mut p = DrmModeGetProperty {
            prop_id: ids[i],
            ..Default::default()
        };
        if drm_ioctl(fd, iowr::<DrmModeGetProperty>(0xAA), &mut p).is_ok() {
            let cstr = CStr::from_bytes_until_nul(&p.name).ok().and_then(|c| c.to_str().ok());
            if cstr == Some(want) {
                return Ok(Some((ids[i], vals[i])));
            }
        }
    }
    Ok(None)
}

fn must_prop(fd: RawFd, obj_id: u32, obj_type: u32, want: &str) -> io::Result<u32> {
    find_prop(fd, obj_id, obj_type, want)?
        .map(|(id, _)| id)
        .ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, format!("missing DRM prop {want} on obj {obj_id}")))
}

#[derive(Clone, Copy)]
struct PlaneProps {
    plane_id: u32,
    fb: u32,
    crtc: u32,
    sx: u32,
    sy: u32,
    sw: u32,
    sh: u32,
    cx: u32,
    cy: u32,
    cw: u32,
    ch: u32,
}

impl PlaneProps {
    fn query(fd: RawFd, plane_id: u32) -> io::Result<Self> {
        Ok(Self {
            plane_id,
            fb: must_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "FB_ID")?,
            crtc: must_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "CRTC_ID")?,
            sx: must_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "SRC_X")?,
            sy: must_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "SRC_Y")?,
            sw: must_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "SRC_W")?,
            sh: must_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "SRC_H")?,
            cx: must_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "CRTC_X")?,
            cy: must_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "CRTC_Y")?,
            cw: must_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "CRTC_W")?,
            ch: must_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "CRTC_H")?,
        })
    }
}

pub struct DumbBuffer {
    fd: RawFd,
    pub width: u32,
    pub height: u32,
    pub pitch: u32,
    pub size: usize,
    pub handle: u32,
    pub fb_id: u32,
    ptr: *mut u32,
}

impl DumbBuffer {
    fn create(fd: RawFd, width: u32, height: u32, format: u32) -> io::Result<Self> {
        let mut cd = DrmModeCreateDumb {
            width,
            height,
            bpp: 32,
            ..Default::default()
        };
        drm_ioctl(fd, iowr::<DrmModeCreateDumb>(0xB2), &mut cd)?;

        let mut fb = DrmModeFbCmd2 {
            width,
            height,
            pixel_format: format,
            ..Default::default()
        };
        fb.handles[0] = cd.handle;
        fb.pitches[0] = cd.pitch;
        if let Err(e) = drm_ioctl(fd, iowr::<DrmModeFbCmd2>(0xB8), &mut fb) {
            let mut dd = DrmModeDestroyDumb { handle: cd.handle };
            let _ = drm_ioctl(fd, iowr::<DrmModeDestroyDumb>(0xB4), &mut dd);
            return Err(e);
        }

        let mut md = DrmModeMapDumb {
            handle: cd.handle,
            ..Default::default()
        };
        drm_ioctl(fd, iowr::<DrmModeMapDumb>(0xB3), &mut md)?;
        let map = unsafe {
            libc::mmap(
                ptr::null_mut(),
                cd.size as usize,
                libc::PROT_READ | libc::PROT_WRITE,
                libc::MAP_SHARED,
                fd,
                md.offset as libc::off_t,
            )
        };
        if map == libc::MAP_FAILED {
            let err = io::Error::last_os_error();
            let mut rm = fb.fb_id;
            let _ = drm_ioctl(fd, iowr::<u32>(0xAF), &mut rm);
            let mut dd = DrmModeDestroyDumb { handle: cd.handle };
            let _ = drm_ioctl(fd, iowr::<DrmModeDestroyDumb>(0xB4), &mut dd);
            return Err(err);
        }
        Ok(Self {
            fd,
            width,
            height,
            pitch: cd.pitch,
            size: cd.size as usize,
            handle: cd.handle,
            fb_id: fb.fb_id,
            ptr: map as *mut u32,
        })
    }

    pub fn write_pixels(&mut self, src: &[u32]) {
        let stride = (self.pitch / 4) as usize;
        let w = self.width as usize;
        let h = self.height as usize;
        let dst = unsafe { std::slice::from_raw_parts_mut(self.ptr, self.size / 4) };
        if stride == w {
            let n = (w * h).min(src.len()).min(dst.len());
            dst[..n].copy_from_slice(&src[..n]);
        } else {
            for y in 0..h {
                let s0 = y * w;
                let d0 = y * stride;
                if s0 + w <= src.len() && d0 + w <= dst.len() {
                    dst[d0..d0 + w].copy_from_slice(&src[s0..s0 + w]);
                }
            }
        }
    }
}

impl Drop for DumbBuffer {
    fn drop(&mut self) {
        unsafe {
            libc::munmap(self.ptr as *mut libc::c_void, self.size);
        }
        let mut rm = self.fb_id;
        let _ = drm_ioctl(self.fd, iowr::<u32>(0xAF), &mut rm);
        let mut dd = DrmModeDestroyDumb { handle: self.handle };
        let _ = drm_ioctl(self.fd, iowr::<DrmModeDestroyDumb>(0xB4), &mut dd);
    }
}

/// Zero-copy imported PRIME dma-buf DRM framebuffer (owned handle + fb_id).
pub struct ImportedDmabufFb {
    drm_fd: RawFd,
    pub handle: u32,
    pub fb_id: u32,
}

impl ImportedDmabufFb {
    pub fn import(
        drm_fd: RawFd,
        dmabuf_fd: RawFd,
        width: u32,
        height: u32,
        format: u32,
        stride: u32,
        offset: u32,
        modifier: u64,
    ) -> io::Result<Self> {
        let mut ph = DrmPrimeHandle {
            handle: 0,
            flags: 0,
            fd: dmabuf_fd,
        };
        drm_ioctl(drm_fd, iowr::<DrmPrimeHandle>(0x2E), &mut ph)?;

        let mut fb = DrmModeFbCmd2 {
            width,
            height,
            pixel_format: format,
            flags: if modifier != DRM_FORMAT_MOD_LINEAR && modifier != DRM_FORMAT_MOD_INVALID {
                DRM_MODE_FB_MODIFIERS
            } else {
                0
            },
            ..Default::default()
        };
        fb.handles[0] = ph.handle;
        fb.pitches[0] = stride;
        fb.offsets[0] = offset;
        if fb.flags & DRM_MODE_FB_MODIFIERS != 0 {
            fb.modifier[0] = modifier;
        }
        if let Err(e) = drm_ioctl(drm_fd, iowr::<DrmModeFbCmd2>(0xB8), &mut fb) {
            let mut gc = DrmGemClose { handle: ph.handle, pad: 0 };
            let _ = drm_ioctl(drm_fd, iow::<DrmGemClose>(0x09), &mut gc);
            return Err(e);
        }
        Ok(Self {
            drm_fd,
            handle: ph.handle,
            fb_id: fb.fb_id,
        })
    }

    /// On-demand CPU fallback reader used ONLY when Composite Fallback or `--force-composite`
    /// must blend a dma-buf surface. Never called on the zero-copy DmabufDirectScanout path!
    pub fn read_pixels_fallback(&self, width: usize, height: usize, stride: usize, offset: usize) -> Option<Vec<u32>> {
        if width == 0 || height == 0 || stride < width * 4 {
            return None;
        }
        let mut md = DrmModeMapDumb {
            handle: self.handle,
            ..Default::default()
        };
        drm_ioctl(self.drm_fd, iowr::<DrmModeMapDumb>(0xB3), &mut md).ok()?;
        let map_len = offset.checked_add(stride.checked_mul(height)?)?;
        let map = unsafe {
            libc::mmap(
                ptr::null_mut(),
                map_len,
                libc::PROT_READ,
                libc::MAP_SHARED,
                self.drm_fd,
                md.offset as libc::off_t,
            )
        };
        if map == libc::MAP_FAILED {
            return None;
        }
        let mut out = vec![0u32; width * height];
        unsafe {
            let base = map as *const u8;
            for y in 0..height {
                let row = base.add(offset + y * stride);
                ptr::copy_nonoverlapping(row, out.as_mut_ptr().add(y * width) as *mut u8, width * 4);
            }
            libc::munmap(map, map_len);
        }
        Some(out)
    }
}

impl Drop for ImportedDmabufFb {
    fn drop(&mut self) {
        let mut rm = self.fb_id;
        let _ = drm_ioctl(self.drm_fd, iowr::<u32>(0xAF), &mut rm);
        let mut gc = DrmGemClose { handle: self.handle, pad: 0 };
        let _ = drm_ioctl(self.drm_fd, iow::<DrmGemClose>(0x09), &mut gc);
    }
}

pub struct DrmOutput {
    _file: File,
    fd: RawFd,
    pub dev_path: String,
    pub conn_id: u32,
    pub crtc_id: u32,
    pub primary_plane_id: u32,
    pub cursor_plane_id: Option<u32>,
    pub overlay_plane_ids: Vec<u32>,
    pub prime_cap: u64,
    pub width: u32,
    pub height: u32,
    mode_blob_id: u32,
    p_conn_crtc: u32,
    p_crtc_active: u32,
    p_crtc_mode: u32,
    primary: PlaneProps,
    cursor_props: Option<PlaneProps>,
    cursor_fb: Option<DumbBuffer>,
    comp_fbs: [DumbBuffer; 2],
    comp_idx: usize,
    direct_fb: DumbBuffer,
    modeset_done: bool,
    pub dpms_on: bool,
}

impl DrmOutput {
    pub fn open(dev_path: &str, want_w: u32, want_h: u32) -> io::Result<Self> {
        let file = OpenOptions::new().read(true).write(true).open(dev_path)?;
        let fd = file.as_raw_fd();

        let mut cap = DrmGetCap {
            capability: DRM_CAP_DUMB_BUFFER,
            value: 0,
        };
        drm_ioctl(fd, iowr::<DrmGetCap>(0x0C), &mut cap)?;
        if cap.value == 0 {
            return Err(io::Error::new(io::ErrorKind::Unsupported, "DRM dumb buffers unsupported"));
        }

        let mut prime = DrmGetCap {
            capability: DRM_CAP_PRIME,
            value: 0,
        };
        let prime_cap = if drm_ioctl(fd, iowr::<DrmGetCap>(0x0C), &mut prime).is_ok() {
            prime.value
        } else {
            0
        };

        drm_ioctl(
            fd,
            iow::<DrmSetClientCap>(0x0D),
            &mut DrmSetClientCap {
                capability: DRM_CLIENT_CAP_UNIVERSAL_PLANES,
                value: 1,
            },
        )?;
        drm_ioctl(
            fd,
            iow::<DrmSetClientCap>(0x0D),
            &mut DrmSetClientCap {
                capability: DRM_CLIENT_CAP_ATOMIC,
                value: 1,
            },
        )?;

        let mut res = DrmModeCardRes::default();
        drm_ioctl(fd, iowr::<DrmModeCardRes>(0xA0), &mut res)?;
        let mut fbs = vec![0u32; res.count_fbs.max(1) as usize];
        let mut crtcs = vec![0u32; res.count_crtcs.max(1) as usize];
        let mut conns = vec![0u32; res.count_connectors.max(1) as usize];
        let mut encs = vec![0u32; res.count_encoders.max(1) as usize];
        res.fb_id_ptr = fbs.as_mut_ptr() as u64;
        res.crtc_id_ptr = crtcs.as_mut_ptr() as u64;
        res.connector_id_ptr = conns.as_mut_ptr() as u64;
        res.encoder_id_ptr = encs.as_mut_ptr() as u64;
        drm_ioctl(fd, iowr::<DrmModeCardRes>(0xA0), &mut res)?;

        if res.count_crtcs == 0 || res.count_connectors == 0 {
            return Err(io::Error::new(io::ErrorKind::NotFound, "no DRM CRTC or connector"));
        }
        let crtc_id = crtcs[0];

        let mut chosen_conn = 0u32;
        let mut chosen_mode = DrmModeModeInfo::default();
        for &cid in &conns[..res.count_connectors as usize] {
            let mut gc = DrmModeGetConnector {
                connector_id: cid,
                ..Default::default()
            };
            if drm_ioctl(fd, iowr::<DrmModeGetConnector>(0xA7), &mut gc).is_err() {
                continue;
            }
            let mut modes = vec![DrmModeModeInfo::default(); gc.count_modes.max(1) as usize];
            let mut c_encs = vec![0u32; gc.count_encoders.max(1) as usize];
            let mut c_props = vec![0u32; gc.count_props.max(1) as usize];
            let mut c_pvals = vec![0u64; gc.count_props.max(1) as usize];
            gc.modes_ptr = modes.as_mut_ptr() as u64;
            gc.encoders_ptr = c_encs.as_mut_ptr() as u64;
            gc.props_ptr = c_props.as_mut_ptr() as u64;
            gc.prop_values_ptr = c_pvals.as_mut_ptr() as u64;
            if drm_ioctl(fd, iowr::<DrmModeGetConnector>(0xA7), &mut gc).is_err() {
                continue;
            }
            if gc.connection == 1 && gc.count_modes > 0 {
                chosen_conn = cid;
                chosen_mode = modes[..gc.count_modes as usize]
                    .iter()
                    .copied()
                    .find(|m| m.hdisplay as u32 == want_w && m.vdisplay as u32 == want_h)
                    .unwrap_or(modes[0]);
                break;
            }
        }
        if chosen_conn == 0 {
            return Err(io::Error::new(io::ErrorKind::NotFound, "no connected DRM connector"));
        }

        let mut pres = DrmModeGetPlaneRes::default();
        drm_ioctl(fd, iowr::<DrmModeGetPlaneRes>(0xB5), &mut pres)?;
        let mut planes = vec![0u32; pres.count_planes.max(1) as usize];
        pres.plane_id_ptr = planes.as_mut_ptr() as u64;
        drm_ioctl(fd, iowr::<DrmModeGetPlaneRes>(0xB5), &mut pres)?;

        let mut primary_plane_id = 0u32;
        let mut cursor_plane_id = None;
        let mut overlay_plane_ids = Vec::new();
        for &pid in &planes[..pres.count_planes as usize] {
            if let Ok(Some((_, ptype))) = find_prop(fd, pid, DRM_MODE_OBJECT_PLANE, "type") {
                match ptype {
                    0 => overlay_plane_ids.push(pid),
                    1 if primary_plane_id == 0 => primary_plane_id = pid,
                    2 if cursor_plane_id.is_none() => cursor_plane_id = Some(pid),
                    _ => {}
                }
            }
        }
        if primary_plane_id == 0 {
            return Err(io::Error::new(io::ErrorKind::NotFound, "no DRM primary plane"));
        }

        let width = chosen_mode.hdisplay as u32;
        let height = chosen_mode.vdisplay as u32;
        let mut blob = DrmModeCreateBlob {
            data: (&chosen_mode as *const DrmModeModeInfo) as u64,
            length: std::mem::size_of::<DrmModeModeInfo>() as u32,
            blob_id: 0,
        };
        drm_ioctl(fd, iowr::<DrmModeCreateBlob>(0xBD), &mut blob)?;

        let p_conn_crtc = must_prop(fd, chosen_conn, DRM_MODE_OBJECT_CONNECTOR, "CRTC_ID")?;
        let p_crtc_active = must_prop(fd, crtc_id, DRM_MODE_OBJECT_CRTC, "ACTIVE")?;
        let p_crtc_mode = must_prop(fd, crtc_id, DRM_MODE_OBJECT_CRTC, "MODE_ID")?;
        let primary = PlaneProps::query(fd, primary_plane_id)?;

        let (cursor_props, cursor_fb) = if let Some(cid) = cursor_plane_id {
            match (PlaneProps::query(fd, cid), DumbBuffer::create(fd, 64, 64, DRM_FORMAT_ARGB8888)) {
                (Ok(cp), Ok(mut cfb)) => {
                    let mut px = vec![0u32; 64 * 64];
                    for y in 0..14usize {
                        let max_x = ((y / 2) + 2).min(7);
                        for x in 0..max_x {
                            px[y * 64 + x] = if x == 0 || y == 0 || x == max_x - 1 {
                                0xff00_0000
                            } else {
                                0xffff_ffff
                            };
                        }
                    }
                    cfb.write_pixels(&px);
                    (Some(cp), Some(cfb))
                }
                _ => {
                    cursor_plane_id = None;
                    (None, None)
                }
            }
        } else {
            (None, None)
        };

        let comp_fb0 = DumbBuffer::create(fd, width, height, DRM_FORMAT_XRGB8888)?;
        let comp_fb1 = DumbBuffer::create(fd, width, height, DRM_FORMAT_XRGB8888)?;
        let direct_fb = DumbBuffer::create(fd, width, height, DRM_FORMAT_XRGB8888)?;

        Ok(Self {
            _file: file,
            fd,
            dev_path: dev_path.to_string(),
            conn_id: chosen_conn,
            crtc_id,
            primary_plane_id,
            cursor_plane_id,
            overlay_plane_ids,
            prime_cap,
            width,
            height,
            mode_blob_id: blob.blob_id,
            p_conn_crtc,
            p_crtc_active,
            p_crtc_mode,
            primary,
            cursor_props,
            cursor_fb,
            comp_fbs: [comp_fb0, comp_fb1],
            comp_idx: 0,
            direct_fb,
            modeset_done: false,
            dpms_on: true,
        })
    }

    pub fn raw_fd(&self) -> RawFd {
        self.fd
    }

    fn atomic_commit_fb(&mut self, fb_id: u32, test_only: bool) -> io::Result<()> {
        let p = self.primary;
        let mut objs = [self.conn_id, self.crtc_id, p.plane_id];
        let mut counts = [1u32, 2u32, 10u32];
        let mut props = [
            self.p_conn_crtc,
            self.p_crtc_active,
            self.p_crtc_mode,
            p.fb,
            p.crtc,
            p.sx,
            p.sy,
            p.sw,
            p.sh,
            p.cx,
            p.cy,
            p.cw,
            p.ch,
        ];
        let mut vals = [
            self.crtc_id as u64,
            1u64,
            self.mode_blob_id as u64,
            fb_id as u64,
            self.crtc_id as u64,
            0u64,
            0u64,
            (self.width as u64) << 16,
            (self.height as u64) << 16,
            0u64,
            0u64,
            self.width as u64,
            self.height as u64,
        ];
        let mut flags = if !self.modeset_done || test_only {
            DRM_MODE_ATOMIC_ALLOW_MODESET
        } else {
            0
        };
        if test_only {
            flags |= DRM_MODE_ATOMIC_TEST_ONLY;
        }
        let mut req = DrmModeAtomic {
            flags,
            count_objs: 3,
            objs_ptr: objs.as_mut_ptr() as u64,
            count_props_ptr: counts.as_mut_ptr() as u64,
            props_ptr: props.as_mut_ptr() as u64,
            prop_values_ptr: vals.as_mut_ptr() as u64,
            reserved: 0,
            user_data: 0,
        };
        drm_ioctl(self.fd, iowr::<DrmModeAtomic>(0xBC), &mut req)?;
        if !test_only {
            self.modeset_done = true;
            self.dpms_on = true;
        }
        Ok(())
    }

    /// Real atomic DPMS sleep (ACTIVE=0) / wake (ACTIVE=1 on next commit).
    pub fn set_dpms(&mut self, on: bool) -> io::Result<()> {
        if !on {
            let p = self.primary;
            let mut objs = [self.conn_id, self.crtc_id, p.plane_id];
            let mut counts = [1u32, 2u32, 2u32];
            let mut props = [self.p_conn_crtc, self.p_crtc_active, self.p_crtc_mode, p.fb, p.crtc];
            let mut vals = [0u64, 0u64, 0u64, 0u64, 0u64];
            let mut req = DrmModeAtomic {
                flags: DRM_MODE_ATOMIC_ALLOW_MODESET,
                count_objs: 3,
                objs_ptr: objs.as_mut_ptr() as u64,
                count_props_ptr: counts.as_mut_ptr() as u64,
                props_ptr: props.as_mut_ptr() as u64,
                prop_values_ptr: vals.as_mut_ptr() as u64,
                reserved: 0,
                user_data: 0,
            };
            drm_ioctl(self.fd, iowr::<DrmModeAtomic>(0xBC), &mut req)?;
            self.dpms_on = false;
            self.modeset_done = false;
            Ok(())
        } else {
            self.dpms_on = true;
            self.modeset_done = false;
            Ok(())
        }
    }

    /// Attempts hardware cursor plane atomic update via DRM_MODE_ATOMIC_TEST_ONLY preflight.
    pub fn try_commit_hw_cursor(&mut self, x: i32, y: i32, visible: bool) -> bool {
        let (Some(cp), Some(cfb)) = (self.cursor_props, self.cursor_fb.as_ref()) else {
            return false;
        };
        if !self.dpms_on || !self.modeset_done {
            return false;
        }
        let mut objs = [cp.plane_id];
        let mut counts = [10u32];
        let mut props = [cp.fb, cp.crtc, cp.sx, cp.sy, cp.sw, cp.sh, cp.cx, cp.cy, cp.cw, cp.ch];
        let mut vals = if visible {
            [
                cfb.fb_id as u64,
                self.crtc_id as u64,
                0u64,
                0u64,
                64u64 << 16,
                64u64 << 16,
                x.max(0) as u64,
                y.max(0) as u64,
                64u64,
                64u64,
            ]
        } else {
            [0u64; 10]
        };
        let mut test_req = DrmModeAtomic {
            flags: DRM_MODE_ATOMIC_TEST_ONLY,
            count_objs: 1,
            objs_ptr: objs.as_mut_ptr() as u64,
            count_props_ptr: counts.as_mut_ptr() as u64,
            props_ptr: props.as_mut_ptr() as u64,
            prop_values_ptr: vals.as_mut_ptr() as u64,
            reserved: 0,
            user_data: 0,
        };
        if drm_ioctl(self.fd, iowr::<DrmModeAtomic>(0xBC), &mut test_req).is_err() {
            return false;
        }
        test_req.flags = 0;
        drm_ioctl(self.fd, iowr::<DrmModeAtomic>(0xBC), &mut test_req).is_ok()
    }

    /// Zero-copy direct scanout of an imported PRIME dma-buf FB (0 bytes CPU copy).
    pub fn try_direct_scanout_fb(&mut self, fb_id: u32) -> io::Result<bool> {
        if self.atomic_commit_fb(fb_id, true).is_err() {
            return Ok(false);
        }
        self.atomic_commit_fb(fb_id, false)?;
        Ok(true)
    }

    pub fn try_direct_scanout(&mut self, pixels: &[u32]) -> io::Result<(u32, bool)> {
        self.direct_fb.write_pixels(pixels);
        let fb_id = self.direct_fb.fb_id;
        if self.atomic_commit_fb(fb_id, true).is_err() {
            return Ok((fb_id, false));
        }
        self.atomic_commit_fb(fb_id, false)?;
        Ok((fb_id, true))
    }

    pub fn commit_composite(&mut self, pixels: &[u32]) -> io::Result<u32> {
        let idx = self.comp_idx;
        self.comp_fbs[idx].write_pixels(pixels);
        let fb_id = self.comp_fbs[idx].fb_id;
        self.atomic_commit_fb(fb_id, false)?;
        self.comp_idx ^= 1;
        Ok(fb_id)
    }
}

impl Drop for DrmOutput {
    fn drop(&mut self) {
        let mut db = DrmModeDestroyBlob {
            blob_id: self.mode_blob_id,
        };
        let _ = drm_ioctl(self.fd, iowr::<DrmModeDestroyBlob>(0xBE), &mut db);
    }
}
