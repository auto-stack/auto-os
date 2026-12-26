//! PLAN-128 (ACS-13): Session screenshot & region capture service (`acs.screenshot/1`).
//!
//! Design 11 §8.2 invariants:
//! - Hosted in-session by `os-desktop` (no new always-on daemon; works without
//!   APE plugins, management UI, or network).
//! - Shortcut and app commands enter one unified selection flow supporting
//!   `Region`, `Window`, `SingleDisplay`, and `MultiDisplay` captures, while
//!   strictly separating `SystemScreen` capture from `AppCanvas` export.
//! - Handles mixed-DPI monitors, negative logical coordinates, and monitor
//!   topology changes (`topology_epoch`). Uncapturable or permission-denied
//!   targets return an explicit error, NEVER fall back to fullscreen, and NEVER
//!   write any file to disk.
//! - Preview supports crop, arrow, text badge, and opaque redaction. Confirming
//!   delivery flattens pixels irreversibly into a clean `IHDR/IDAT/IEND`-only
//!   PNG with zero recoverable layers or auxiliary metadata.
//! - Exits: `CopyToClipboard` (wired into ACS-12 `ClipboardService`), `SaveAs`,
//!   `SendToNotes` (propagating `correlation_id` without modifying clipboard),
//!   and `AddToChatDraft` (`sent=false`, without modifying clipboard).
//! - `cancel()` leaves ACS-12 clipboard untouched, deletes screenshot temp
//!   files, and restores focus to the prior window.
//! - Target delivery failure keeps the preview session alive so the user can
//!   pick another exit without auto-sending.
//! - One-shot pixel grant never escalates to continuous recording, window
//!   semantic tree reads, background OCR, or upload.

use crate::acs_clipboard::{
    encode_rgba_png, validate_png_bytes, CallerContext, ClipboardService, ClipboardWriteRequest,
    MAX_IMAGE_PIXELS,
};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::fmt;
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Instant, SystemTime, UNIX_EPOCH};

pub const ACS_SCREENSHOT_CONTRACT: &str = "acs.screenshot/1";
pub const MAX_SCREENSHOT_AUDIT_EVENTS: usize = 1024;

// ---------------------------------------------------------------------------
// Errors & Core Types
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum ScreenshotError {
    CaptureDenied { reason: String },
    Uncapturable { reason: String },
    TopologyChanged { expected_epoch: u64, actual_epoch: u64 },
    InvalidSelection { detail: String },
    SessionNotFound { session_id: String },
    DeliveryFailed { target: String, detail: String },
    PlatformUnavailable { detail: String },
}

impl ScreenshotError {
    pub fn result_code(&self) -> &'static str {
        match self {
            ScreenshotError::CaptureDenied { .. } => "capture_denied",
            ScreenshotError::Uncapturable { .. } => "uncapturable",
            ScreenshotError::TopologyChanged { .. } => "topology_changed",
            ScreenshotError::InvalidSelection { .. } => "invalid_selection",
            ScreenshotError::SessionNotFound { .. } => "session_not_found",
            ScreenshotError::DeliveryFailed { .. } => "delivery_failed",
            ScreenshotError::PlatformUnavailable { .. } => "platform_unavailable",
        }
    }
}

impl fmt::Display for ScreenshotError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ScreenshotError::CaptureDenied { reason } => write!(f, "capture denied: {reason}"),
            ScreenshotError::Uncapturable { reason } => write!(f, "surface uncapturable: {reason}"),
            ScreenshotError::TopologyChanged {
                expected_epoch,
                actual_epoch,
            } => write!(
                f,
                "display topology changed: expected_epoch={expected_epoch}, actual_epoch={actual_epoch}"
            ),
            ScreenshotError::InvalidSelection { detail } => {
                write!(f, "invalid selection: {detail}")
            }
            ScreenshotError::SessionNotFound { session_id } => {
                write!(f, "screenshot preview session not found: {session_id}")
            }
            ScreenshotError::DeliveryFailed { target, detail } => {
                write!(f, "delivery to '{target}' failed: {detail}")
            }
            ScreenshotError::PlatformUnavailable { detail } => {
                write!(f, "screenshot platform unavailable: {detail}")
            }
        }
    }
}

impl std::error::Error for ScreenshotError {}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CaptureTrigger {
    Shortcut,
    AppCommand,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CaptureDomain {
    SystemScreen,
    AppCanvas,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CaptureMode {
    Region,
    Window,
    SingleDisplay,
    MultiDisplay,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LogicalRect {
    pub x: i32,
    pub y: i32,
    pub width: u32,
    pub height: u32,
}

impl LogicalRect {
    pub fn right(self) -> i64 {
        (self.x as i64) + (self.width as i64)
    }

    pub fn bottom(self) -> i64 {
        (self.y as i64) + (self.height as i64)
    }

    pub fn intersects(self, other: LogicalRect) -> bool {
        self.width > 0
            && self.height > 0
            && other.width > 0
            && other.height > 0
            && (self.x as i64) < other.right()
            && (other.x as i64) < self.right()
            && (self.y as i64) < other.bottom()
            && (other.y as i64) < self.bottom()
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct DisplayDescriptor {
    pub id: String,
    pub logical_rect: LogicalRect,
    /// DPI scale percentage (e.g. 100 = 1.0x, 150 = 1.5x, 200 = 2.0x).
    pub scale_factor_pct: u32,
    pub capture_allowed: bool,
    pub denied_reason: Option<String>,
}

impl DisplayDescriptor {
    pub fn physical_size(&self) -> Result<(u32, u32), ScreenshotError> {
        if self.scale_factor_pct < 50 || self.scale_factor_pct > 400 {
            return Err(ScreenshotError::PlatformUnavailable {
                detail: "invalid display scale_factor_pct".to_string(),
            });
        }
        let pw = ((self.logical_rect.width as u64) * (self.scale_factor_pct as u64) + 50) / 100;
        let ph = ((self.logical_rect.height as u64) * (self.scale_factor_pct as u64) + 50) / 100;
        if pw == 0 || ph == 0 || pw > u32::MAX as u64 || ph > u32::MAX as u64 {
            return Err(ScreenshotError::PlatformUnavailable {
                detail: "invalid physical display size".to_string(),
            });
        }
        Ok((pw as u32, ph as u32))
    }
}

#[derive(Clone, Debug)]
pub struct DisplaySurface {
    pub descriptor: DisplayDescriptor,
    pub physical_width: u32,
    pub physical_height: u32,
    pub rgba: Vec<u8>,
}

impl DisplaySurface {
    pub fn new(descriptor: DisplayDescriptor, rgba: Vec<u8>) -> Result<Self, ScreenshotError> {
        let (pw, ph) = descriptor.physical_size()?;
        let expected = (pw as usize)
            .checked_mul(ph as usize)
            .and_then(|n| n.checked_mul(4))
            .ok_or_else(|| ScreenshotError::PlatformUnavailable {
                detail: "surface buffer overflow".to_string(),
            })?;
        if rgba.len() != expected {
            return Err(ScreenshotError::PlatformUnavailable {
                detail: format!(
                    "surface buffer size mismatch: got {}, expected {}",
                    rgba.len(),
                    expected
                ),
            });
        }
        Ok(Self {
            descriptor,
            physical_width: pw,
            physical_height: ph,
            rgba,
        })
    }

    pub fn validate_surface(&self) -> Result<(), ScreenshotError> {
        let (pw, ph) = self.descriptor.physical_size()?;
        if self.physical_width == 0
            || self.physical_height == 0
            || self.physical_width != pw
            || self.physical_height != ph
        {
            return Err(ScreenshotError::PlatformUnavailable {
                detail: "invalid display surface physical dimensions".to_string(),
            });
        }
        let expected = (pw as usize)
            .checked_mul(ph as usize)
            .and_then(|n| n.checked_mul(4))
            .ok_or_else(|| ScreenshotError::PlatformUnavailable {
                detail: "surface buffer overflow".to_string(),
            })?;
        if self.rgba.len() != expected {
            return Err(ScreenshotError::PlatformUnavailable {
                detail: "surface buffer size mismatch".to_string(),
            });
        }
        Ok(())
    }

    pub fn sample_pixel(&self, px: u32, py: u32) -> [u8; 4] {
        let x = px.min(self.physical_width - 1) as usize;
        let y = py.min(self.physical_height - 1) as usize;
        let idx = (y * (self.physical_width as usize) + x) * 4;
        [
            self.rgba[idx],
            self.rgba[idx + 1],
            self.rgba[idx + 2],
            self.rgba[idx + 3],
        ]
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct WindowTarget {
    pub window_id: String,
    pub logical_rect: LogicalRect,
    pub capture_allowed: bool,
    pub denied_reason: Option<String>,
}

/// Explicit non-escalation capability grant bound to one confirmed capture.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct CaptureGrant {
    pub one_shot_pixels_only: bool,
    pub continuous_recording: bool,
    pub window_tree_access: bool,
    pub background_ocr: bool,
    pub upload_allowed: bool,
}

impl CaptureGrant {
    pub fn one_shot() -> Self {
        Self {
            one_shot_pixels_only: true,
            continuous_recording: false,
            window_tree_access: false,
            background_ocr: false,
            upload_allowed: false,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum CaptureTarget {
    Region(LogicalRect),
    Window { window_id: String },
    SingleDisplay { display_id: String },
    MultiDisplay,
}

#[derive(Clone, Debug)]
pub struct CaptureRequest {
    pub trigger: CaptureTrigger,
    pub domain: CaptureDomain,
    pub target: CaptureTarget,
    pub expected_topology_epoch: u64,
    pub previous_focused_window: Option<String>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum EditOp {
    Crop {
        x: u32,
        y: u32,
        width: u32,
        height: u32,
    },
    Arrow {
        x0: u32,
        y0: u32,
        x1: u32,
        y1: u32,
        color: [u8; 4],
    },
    TextBadge {
        x: u32,
        y: u32,
        width: u32,
        height: u32,
        color: [u8; 4],
    },
    /// Irreversible opaque pixel overwrite (alpha forced to 255).
    Redact {
        x: u32,
        y: u32,
        width: u32,
        height: u32,
        fill_color: [u8; 4],
    },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct PreviewSnapshot {
    pub preview_id: String,
    pub correlation_id: String,
    pub domain: CaptureDomain,
    pub mode: CaptureMode,
    pub width: u32,
    pub height: u32,
    pub output_scale_pct: u32,
    pub edit_count: usize,
    pub redacted: bool,
    pub grant: CaptureGrant,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct CancelReceipt {
    pub preview_id: String,
    pub correlation_id: String,
    pub focus_restored_to: Option<String>,
    pub temp_files_removed: usize,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct DeliveryReceipt {
    pub preview_id: String,
    pub correlation_id: String,
    pub exit_kind: String,
    pub width: u32,
    pub height: u32,
    pub byte_len: usize,
    pub sha256: String,
    pub clipboard_revision: Option<u64>,
    pub output_path: Option<PathBuf>,
    pub sent: bool,
    pub grant: CaptureGrant,
}

/// Content-free structured diagnostic event (ACS-14 allowlist).
/// NEVER contains titles, file paths, pixel bytes, or test markers.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ScreenshotAuditEvent {
    pub timestamp_ms: u64,
    pub level: String,
    pub capability: String,
    pub op: String,
    pub result_code: String,
    pub duration_ms: u64,
    pub correlation_id: String,
    pub source_app: String,
    pub domain: String,
    pub mode: Option<String>,
}

// ---------------------------------------------------------------------------
// Capture Backend Seam
// ---------------------------------------------------------------------------

pub trait CaptureBackend: Send + Sync {
    fn topology_epoch(&self) -> u64;
    fn displays(&self) -> Result<Vec<DisplaySurface>, ScreenshotError>;
    fn window_target(&self, window_id: &str) -> Result<WindowTarget, ScreenshotError>;
    fn platform_capture_allowed(&self) -> Result<(), ScreenshotError>;
}

/// Deterministic multi-display capture backend (supports mixed DPI, negative
/// logical coordinates, permission denial, protected windows, and live topology
/// updates for Spark verification without touching live desktop compositors).
pub struct SyntheticCaptureBackend {
    epoch: u64,
    displays: Vec<DisplaySurface>,
    windows: BTreeMap<String, WindowTarget>,
    global_denied_reason: Option<String>,
}

impl SyntheticCaptureBackend {
    pub fn new(displays: Vec<DisplaySurface>) -> Self {
        Self {
            epoch: 1,
            displays,
            windows: BTreeMap::new(),
            global_denied_reason: None,
        }
    }

    pub fn add_window(&mut self, window: WindowTarget) {
        self.windows.insert(window.window_id.clone(), window);
    }

    pub fn bump_topology_epoch(&mut self) -> u64 {
        self.epoch += 1;
        self.epoch
    }

    pub fn set_global_denied(&mut self, reason: Option<String>) {
        self.global_denied_reason = reason;
    }
}

impl CaptureBackend for SyntheticCaptureBackend {
    fn topology_epoch(&self) -> u64 {
        self.epoch
    }

    fn displays(&self) -> Result<Vec<DisplaySurface>, ScreenshotError> {
        Ok(self.displays.clone())
    }

    fn window_target(&self, window_id: &str) -> Result<WindowTarget, ScreenshotError> {
        self.windows
            .get(window_id)
            .cloned()
            .ok_or_else(|| ScreenshotError::Uncapturable {
                reason: "window_not_found".to_string(),
            })
    }

    fn platform_capture_allowed(&self) -> Result<(), ScreenshotError> {
        if let Some(ref reason) = self.global_denied_reason {
            Err(ScreenshotError::CaptureDenied {
                reason: reason.clone(),
            })
        } else {
            Ok(())
        }
    }
}

// ---------------------------------------------------------------------------
// Pure-Rust PNG Verification Decoder (Uncompressed Stored-Block RGBA PNG)
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct DecodedPng {
    pub width: u32,
    pub height: u32,
    pub rgba: Vec<u8>,
    pub chunk_types: Vec<String>,
}

fn adler32(data: &[u8]) -> u32 {
    const MOD_ADLER: u32 = 65521;
    let mut a: u32 = 1;
    let mut b: u32 = 0;
    for &byte in data {
        a = (a + byte as u32) % MOD_ADLER;
        b = (b + a) % MOD_ADLER;
    }
    (b << 16) | a
}

/// Decodes a stored-block RGBA PNG produced by `encode_rgba_png` and returns
/// exact RGBA pixels plus every encountered chunk type so tests can verify
/// irreversible redaction flattening and zero ancillary/layer chunks.
pub fn decode_flattened_rgba_png(bytes: &[u8]) -> Result<DecodedPng, String> {
    let (width, height, _) = validate_png_bytes(bytes).map_err(|e| e.to_string())?;
    let mut offset = 8usize;
    let mut chunk_types = Vec::new();
    let mut idat = Vec::new();
    while offset < bytes.len() {
        let len = u32::from_be_bytes([
            bytes[offset],
            bytes[offset + 1],
            bytes[offset + 2],
            bytes[offset + 3],
        ]) as usize;
        let ctype = std::str::from_utf8(&bytes[offset + 4..offset + 8])
            .map_err(|_| "invalid chunk type".to_string())?
            .to_string();
        let data = &bytes[offset + 8..offset + 8 + len];
        if ctype == "IDAT" {
            idat.extend_from_slice(data);
        }
        chunk_types.push(ctype);
        offset += 12 + len;
    }
    if idat.len() < 6 || idat[0] != 0x78 || idat[1] != 0x01 {
        return Err("unsupported zlib header".to_string());
    }
    let mut pos = 2usize;
    let mut raw = Vec::new();
    loop {
        if pos + 5 > idat.len() - 4 {
            return Err("truncated stored zlib block".to_string());
        }
        let header = idat[pos];
        let bfinal = header & 0x01;
        let btype = (header >> 1) & 0x03;
        if btype != 0 {
            return Err("expected uncompressed stored zlib block".to_string());
        }
        let len = u16::from_le_bytes([idat[pos + 1], idat[pos + 2]]) as usize;
        let nlen = u16::from_le_bytes([idat[pos + 3], idat[pos + 4]]) as usize;
        if (len ^ 0xFFFF) != nlen {
            return Err("stored block nlen mismatch".to_string());
        }
        pos += 5;
        if pos + len > idat.len() - 4 {
            return Err("stored block exceeds IDAT bounds".to_string());
        }
        raw.extend_from_slice(&idat[pos..pos + len]);
        pos += len;
        if bfinal == 1 {
            break;
        }
    }
    let expected_adler = u32::from_be_bytes([
        idat[idat.len() - 4],
        idat[idat.len() - 3],
        idat[idat.len() - 2],
        idat[idat.len() - 1],
    ]);
    if adler32(&raw) != expected_adler {
        return Err("zlib Adler32 checksum mismatch".to_string());
    }
    let row_bytes = (width as usize) * 4;
    let expected_raw = (height as usize) * (row_bytes + 1);
    if raw.len() != expected_raw {
        return Err("raw scanline byte count mismatch".to_string());
    }
    let mut rgba = Vec::with_capacity((height as usize) * row_bytes);
    for y in 0..(height as usize) {
        let row_start = y * (row_bytes + 1);
        if raw[row_start] != 0 {
            return Err("expected PNG filter type 0".to_string());
        }
        rgba.extend_from_slice(&raw[row_start + 1..row_start + 1 + row_bytes]);
    }
    Ok(DecodedPng {
        width,
        height,
        rgba,
        chunk_types,
    })
}

fn sha256_hex(bytes: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(bytes);
    let digest = hasher.finalize();
    let mut out = String::with_capacity(64);
    for b in digest {
        out.push_str(&format!("{b:02x}"));
    }
    out
}

fn now_epoch_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

fn sanitize_stem(raw: &str, fallback: &str) -> String {
    let mut cleaned: String = raw
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() || c == '-' || c == '_' {
                c
            } else {
                '_'
            }
        })
        .collect();
    cleaned = cleaned.trim_matches(|c| c == '_' || c == '-').to_string();
    if cleaned.len() > 48 {
        cleaned.truncate(48);
    }
    if cleaned.is_empty() {
        fallback.to_string()
    } else {
        cleaned
    }
}

fn validate_single_normal_filename(name: &str) -> Result<PathBuf, ScreenshotError> {
    let rel = Path::new(name);
    let mut comps = rel.components();
    if !matches!(comps.next(), Some(Component::Normal(_))) || comps.next().is_some() {
        return Err(ScreenshotError::InvalidSelection {
            detail: "invalid output filename".to_string(),
        });
    }
    Ok(rel.to_path_buf())
}

// ---------------------------------------------------------------------------
// Internal Preview Session State
// ---------------------------------------------------------------------------

struct PreviewSession {
    preview_id: String,
    correlation_id: String,
    domain: CaptureDomain,
    mode: CaptureMode,
    width: u32,
    height: u32,
    output_scale_pct: u32,
    rgba: Vec<u8>,
    edit_count: usize,
    redacted: bool,
    previous_focused_window: Option<String>,
    temp_preview_path: PathBuf,
    grant: CaptureGrant,
}

impl PreviewSession {
    fn snapshot(&self) -> PreviewSnapshot {
        PreviewSnapshot {
            preview_id: self.preview_id.clone(),
            correlation_id: self.correlation_id.clone(),
            domain: self.domain,
            mode: self.mode,
            width: self.width,
            height: self.height,
            output_scale_pct: self.output_scale_pct,
            edit_count: self.edit_count,
            redacted: self.redacted,
            grant: self.grant.clone(),
        }
    }

    fn set_pixel(&mut self, x: u32, y: u32, color: [u8; 4]) {
        if x < self.width && y < self.height {
            let idx = ((y as usize) * (self.width as usize) + (x as usize)) * 4;
            self.rgba[idx..idx + 4].copy_from_slice(&color);
        }
    }

    fn apply_edit(&mut self, op: EditOp) -> Result<(), ScreenshotError> {
        match op {
            EditOp::Crop {
                x,
                y,
                width,
                height,
            } => {
                if width == 0
                    || height == 0
                    || x.saturating_add(width) > self.width
                    || y.saturating_add(height) > self.height
                {
                    return Err(ScreenshotError::InvalidSelection {
                        detail: "crop rectangle out of bounds".to_string(),
                    });
                }
                let mut cropped = Vec::with_capacity((width as usize) * (height as usize) * 4);
                let src_stride = (self.width as usize) * 4;
                for row in 0..(height as usize) {
                    let sy = (y as usize) + row;
                    let start = sy * src_stride + (x as usize) * 4;
                    let end = start + (width as usize) * 4;
                    cropped.extend_from_slice(&self.rgba[start..end]);
                }
                self.width = width;
                self.height = height;
                self.rgba = cropped;
                self.edit_count += 1;
                Ok(())
            }
            EditOp::Arrow {
                x0,
                y0,
                x1,
                y1,
                color,
            } => {
                if x0 >= self.width || y0 >= self.height || x1 >= self.width || y1 >= self.height {
                    return Err(ScreenshotError::InvalidSelection {
                        detail: "arrow endpoint out of bounds".to_string(),
                    });
                }
                let opaque = [color[0], color[1], color[2], 255];
                // Bresenham line rasterization + 3x3 tip marker
                let mut cx = x0 as i32;
                let mut cy = y0 as i32;
                let tx = x1 as i32;
                let ty = y1 as i32;
                let dx = (tx - cx).abs();
                let sx = if cx < tx { 1 } else { -1 };
                let dy = -(ty - cy).abs();
                let sy = if cy < ty { 1 } else { -1 };
                let mut err = dx + dy;
                loop {
                    self.set_pixel(cx as u32, cy as u32, opaque);
                    if cx == tx && cy == ty {
                        break;
                    }
                    let e2 = 2 * err;
                    if e2 >= dy {
                        err += dy;
                        cx += sx;
                    }
                    if e2 <= dx {
                        err += dx;
                        cy += sy;
                    }
                }
                for oy in -1..=1 {
                    for ox in -1..=1 {
                        let px = tx + ox;
                        let py = ty + oy;
                        if px >= 0 && py >= 0 {
                            self.set_pixel(px as u32, py as u32, opaque);
                        }
                    }
                }
                self.edit_count += 1;
                Ok(())
            }
            EditOp::TextBadge {
                x,
                y,
                width,
                height,
                color,
            } => {
                if width == 0
                    || height == 0
                    || x.saturating_add(width) > self.width
                    || y.saturating_add(height) > self.height
                {
                    return Err(ScreenshotError::InvalidSelection {
                        detail: "text badge out of bounds".to_string(),
                    });
                }
                let opaque = [color[0], color[1], color[2], 255];
                for py in y..(y + height) {
                    for px in x..(x + width) {
                        self.set_pixel(px, py, opaque);
                    }
                }
                self.edit_count += 1;
                Ok(())
            }
            EditOp::Redact {
                x,
                y,
                width,
                height,
                fill_color,
            } => {
                if width == 0
                    || height == 0
                    || x.saturating_add(width) > self.width
                    || y.saturating_add(height) > self.height
                {
                    return Err(ScreenshotError::InvalidSelection {
                        detail: "redaction rectangle out of bounds".to_string(),
                    });
                }
                // Force opaque alpha = 255 so ZERO original pixel bits survive
                let opaque_fill = [fill_color[0], fill_color[1], fill_color[2], 255];
                for py in y..(y + height) {
                    for px in x..(x + width) {
                        self.set_pixel(px, py, opaque_fill);
                    }
                }
                self.redacted = true;
                self.edit_count += 1;
                Ok(())
            }
        }
    }

    /// Flattens the working RGBA buffer into a clean `IHDR/IDAT/IEND`-only PNG
    /// with zero layers, zero undo stack, and zero original-pixel metadata.
    fn flatten_to_png(&self) -> Result<(Vec<u8>, String), ScreenshotError> {
        let bytes = encode_rgba_png(self.width, self.height, &self.rgba).map_err(|e| {
            ScreenshotError::PlatformUnavailable {
                detail: format!("failed to encode flattened PNG: {e}"),
            }
        })?;
        let (_, _, sha) = validate_png_bytes(&bytes).map_err(|e| {
            ScreenshotError::PlatformUnavailable {
                detail: format!("encoded PNG failed self-validation: {e}"),
            }
        })?;
        Ok((bytes, sha))
    }
}

// ---------------------------------------------------------------------------
// Screenshot Service (`acs.screenshot/1`)
// ---------------------------------------------------------------------------

pub struct ScreenshotService {
    owner_user_id: String,
    owner_session_id: String,
    temp_dir: PathBuf,
    denied_apps: BTreeSet<String>,
    next_preview_id: AtomicU64,
    next_corr_id: AtomicU64,
    active_previews: BTreeMap<String, PreviewSession>,
    audit_log: VecDeque<ScreenshotAuditEvent>,
    audit_dropped_count: u64,
}

impl Drop for ScreenshotService {
    fn drop(&mut self) {
        let sessions: Vec<_> = std::mem::take(&mut self.active_previews).into_values().collect();
        for session in sessions {
            let _ = std::fs::remove_file(&session.temp_preview_path);
        }
    }
}

impl ScreenshotService {
    pub fn new(
        owner_user_id: impl Into<String>,
        owner_session_id: impl Into<String>,
        temp_dir: PathBuf,
    ) -> Result<Self, ScreenshotError> {
        std::fs::create_dir_all(&temp_dir).map_err(|e| ScreenshotError::PlatformUnavailable {
            detail: format!("failed to create screenshot temp dir: {e}"),
        })?;
        Ok(Self {
            owner_user_id: owner_user_id.into(),
            owner_session_id: owner_session_id.into(),
            temp_dir,
            denied_apps: BTreeSet::new(),
            next_preview_id: AtomicU64::new(1),
            next_corr_id: AtomicU64::new(1),
            active_previews: BTreeMap::new(),
            audit_log: VecDeque::new(),
            audit_dropped_count: 0,
        })
    }

    pub fn deny_app(&mut self, app_id: &str) {
        self.denied_apps.insert(app_id.to_string());
    }

    pub fn active_preview_count(&self) -> usize {
        self.active_previews.len()
    }

    pub fn audit_events(&self) -> Vec<ScreenshotAuditEvent> {
        self.audit_log.iter().cloned().collect()
    }

    pub fn audit_dropped_count(&self) -> u64 {
        self.audit_dropped_count
    }

    /// Cleans up all active preview sessions and removes any remaining temp files.
    pub fn end_session(&mut self, caller: &CallerContext) -> Result<usize, ScreenshotError> {
        let started = Instant::now();
        let corr = self.next_correlation_id();
        if let Err(err) = self.authorize(caller) {
            self.record_audit(
                started,
                "end_session",
                caller,
                err.result_code(),
                corr,
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        }
        let sessions: Vec<_> = std::mem::take(&mut self.active_previews)
            .into_values()
            .collect();
        let mut removed = 0usize;
        for session in sessions {
            if session.temp_preview_path.exists()
                && std::fs::remove_file(&session.temp_preview_path).is_ok()
            {
                removed += 1;
            }
        }
        self.record_audit(
            started,
            "end_session",
            caller,
            "ok",
            corr,
            CaptureDomain::SystemScreen,
            None,
        );
        Ok(removed)
    }

    fn next_correlation_id(&self) -> String {
        let id = self.next_corr_id.fetch_add(1, Ordering::Relaxed);
        format!("shot-{id:06}")
    }

    fn authorize(&self, caller: &CallerContext) -> Result<(), ScreenshotError> {
        if caller.user_id != self.owner_user_id || caller.session_id != self.owner_session_id {
            return Err(ScreenshotError::CaptureDenied {
                reason: "cross_session_access_denied".to_string(),
            });
        }
        if self.denied_apps.contains(&caller.app_id) {
            return Err(ScreenshotError::CaptureDenied {
                reason: "app_capture_permission_denied".to_string(),
            });
        }
        Ok(())
    }

    #[allow(clippy::too_many_arguments)]
    fn record_audit(
        &mut self,
        started: Instant,
        op: &'static str,
        caller: &CallerContext,
        result_code: &'static str,
        correlation_id: String,
        domain: CaptureDomain,
        mode: Option<CaptureMode>,
    ) {
        let level = match result_code {
            "ok" | "cancelled" => "info",
            "capture_denied" | "uncapturable" | "topology_changed" | "invalid_selection" => "warn",
            _ => "error",
        };
        if self.audit_log.len() >= MAX_SCREENSHOT_AUDIT_EVENTS {
            self.audit_log.pop_front();
            self.audit_dropped_count += 1;
        }
        self.audit_log.push_back(ScreenshotAuditEvent {
            timestamp_ms: now_epoch_ms(),
            level: level.to_string(),
            capability: "screenshot".to_string(),
            op: op.to_string(),
            result_code: result_code.to_string(),
            duration_ms: started.elapsed().as_millis() as u64,
            correlation_id,
            source_app: caller.app_id.clone(),
            domain: match domain {
                CaptureDomain::SystemScreen => "system_screen".to_string(),
                CaptureDomain::AppCanvas => "app_canvas".to_string(),
            },
            mode: mode.map(|m| {
                match m {
                    CaptureMode::Region => "region",
                    CaptureMode::Window => "window",
                    CaptureMode::SingleDisplay => "single_display",
                    CaptureMode::MultiDisplay => "multi_display",
                }
                .to_string()
            }),
        });
    }

    /// Executes capture selection into an active preview session without
    /// modifying clipboard or writing any user-facing output file.
    pub fn capture_to_preview(
        &mut self,
        caller: &CallerContext,
        backend: &dyn CaptureBackend,
        req: CaptureRequest,
    ) -> Result<PreviewSnapshot, ScreenshotError> {
        let started = Instant::now();
        let corr = self.next_correlation_id();
        let mode = match &req.target {
            CaptureTarget::Region(_) => CaptureMode::Region,
            CaptureTarget::Window { .. } => CaptureMode::Window,
            CaptureTarget::SingleDisplay { .. } => CaptureMode::SingleDisplay,
            CaptureTarget::MultiDisplay => CaptureMode::MultiDisplay,
        };

        if let Err(err) = self.authorize(caller) {
            self.record_audit(
                started,
                "capture",
                caller,
                err.result_code(),
                corr,
                req.domain,
                Some(mode),
            );
            return Err(err);
        }
        if let Err(err) = backend.platform_capture_allowed() {
            self.record_audit(
                started,
                "capture",
                caller,
                err.result_code(),
                corr,
                req.domain,
                Some(mode),
            );
            return Err(err);
        }

        let actual_epoch = backend.topology_epoch();
        if actual_epoch != req.expected_topology_epoch {
            let err = ScreenshotError::TopologyChanged {
                expected_epoch: req.expected_topology_epoch,
                actual_epoch,
            };
            self.record_audit(
                started,
                "capture",
                caller,
                err.result_code(),
                corr,
                req.domain,
                Some(mode),
            );
            return Err(err);
        }

        let displays = match backend.displays() {
            Ok(d) if !d.is_empty() => d,
            Ok(_) => {
                let err = ScreenshotError::Uncapturable {
                    reason: "no_active_displays".to_string(),
                };
                self.record_audit(
                    started,
                    "capture",
                    caller,
                    err.result_code(),
                    corr,
                    req.domain,
                    Some(mode),
                );
                return Err(err);
            }
            Err(err) => {
                self.record_audit(
                    started,
                    "capture",
                    caller,
                    err.result_code(),
                    corr,
                    req.domain,
                    Some(mode),
                );
                return Err(err);
            }
        };

        // Resolve logical capture rect WITHOUT ever silently expanding to fullscreen
        let selection_rect = match &req.target {
            CaptureTarget::Region(rect) => {
                if rect.width == 0 || rect.height == 0 {
                    let err = ScreenshotError::InvalidSelection {
                        detail: "region width and height must be non-zero".to_string(),
                    };
                    self.record_audit(
                        started,
                        "capture",
                        caller,
                        err.result_code(),
                        corr,
                        req.domain,
                        Some(mode),
                    );
                    return Err(err);
                }
                *rect
            }
            CaptureTarget::Window { window_id } => match backend.window_target(window_id) {
                Ok(win) => {
                    if !win.capture_allowed {
                        let err = ScreenshotError::CaptureDenied {
                            reason: win
                                .denied_reason
                                .unwrap_or_else(|| "window_capture_protected".to_string()),
                        };
                        self.record_audit(
                            started,
                            "capture",
                            caller,
                            err.result_code(),
                            corr,
                            req.domain,
                            Some(mode),
                        );
                        return Err(err);
                    }
                    if win.logical_rect.width == 0 || win.logical_rect.height == 0 {
                        let err = ScreenshotError::InvalidSelection {
                            detail: "window logical dimensions must be non-zero".to_string(),
                        };
                        self.record_audit(
                            started,
                            "capture",
                            caller,
                            err.result_code(),
                            corr,
                            req.domain,
                            Some(mode),
                        );
                        return Err(err);
                    }
                    win.logical_rect
                }
                Err(err) => {
                    self.record_audit(
                        started,
                        "capture",
                        caller,
                        err.result_code(),
                        corr,
                        req.domain,
                        Some(mode),
                    );
                    return Err(err);
                }
            },
            CaptureTarget::SingleDisplay { display_id } => {
                match displays.iter().find(|d| d.descriptor.id == *display_id) {
                    Some(d) => d.descriptor.logical_rect,
                    None => {
                        let err = ScreenshotError::Uncapturable {
                            reason: "display_not_found".to_string(),
                        };
                        self.record_audit(
                            started,
                            "capture",
                            caller,
                            err.result_code(),
                            corr,
                            req.domain,
                            Some(mode),
                        );
                        return Err(err);
                    }
                }
            }
            CaptureTarget::MultiDisplay => {
                let min_x = displays
                    .iter()
                    .map(|d| d.descriptor.logical_rect.x as i64)
                    .min()
                    .unwrap();
                let min_y = displays
                    .iter()
                    .map(|d| d.descriptor.logical_rect.y as i64)
                    .min()
                    .unwrap();
                let max_r = displays
                    .iter()
                    .map(|d| d.descriptor.logical_rect.right())
                    .max()
                    .unwrap();
                let max_b = displays
                    .iter()
                    .map(|d| d.descriptor.logical_rect.bottom())
                    .max()
                    .unwrap();
                let (Ok(x), Ok(y), Ok(w), Ok(h)) = (
                    i32::try_from(min_x),
                    i32::try_from(min_y),
                    u32::try_from(max_r - min_x),
                    u32::try_from(max_b - min_y),
                ) else {
                    let err = ScreenshotError::InvalidSelection {
                        detail: "multi-display bounding box overflow".to_string(),
                    };
                    self.record_audit(
                        started,
                        "capture",
                        caller,
                        err.result_code(),
                        corr,
                        req.domain,
                        Some(mode),
                    );
                    return Err(err);
                };
                LogicalRect {
                    x,
                    y,
                    width: w,
                    height: h,
                }
            }
        };

        // Validate all backend display surfaces before sampling
        for d in &displays {
            if let Err(err) = d.validate_surface() {
                self.record_audit(
                    started,
                    "capture",
                    caller,
                    err.result_code(),
                    corr,
                    req.domain,
                    Some(mode),
                );
                return Err(err);
            }
        }

        // Find intersected displays & enforce capture permissions (zero fallback!)
        let intersected: Vec<&DisplaySurface> = displays
            .iter()
            .filter(|d| d.descriptor.logical_rect.intersects(selection_rect))
            .collect();
        if intersected.is_empty() {
            let err = ScreenshotError::Uncapturable {
                reason: "selection_outside_visible_displays".to_string(),
            };
            self.record_audit(
                started,
                "capture",
                caller,
                err.result_code(),
                corr,
                req.domain,
                Some(mode),
            );
            return Err(err);
        }
        for d in &intersected {
            if !d.descriptor.capture_allowed {
                let err = ScreenshotError::CaptureDenied {
                    reason: d
                        .descriptor
                        .denied_reason
                        .clone()
                        .unwrap_or_else(|| "display_capture_denied".to_string()),
                };
                self.record_audit(
                    started,
                    "capture",
                    caller,
                    err.result_code(),
                    corr,
                    req.domain,
                    Some(mode),
                );
                return Err(err);
            }
        }

        // Composite mixed-DPI / negative-coordinate selection at max intersected DPI scale
        let output_scale_pct = intersected
            .iter()
            .map(|d| d.descriptor.scale_factor_pct)
            .max()
            .unwrap_or(100);
        let out_w_u64 =
            ((selection_rect.width as u64) * (output_scale_pct as u64) + 50) / 100;
        let out_h_u64 =
            ((selection_rect.height as u64) * (output_scale_pct as u64) + 50) / 100;
        // Enforce consistent pixel & uncompressed PNG byte limit (ACS-12 MAX_IMAGE_BYTES)
        let est_png_bytes = out_w_u64
            .saturating_mul(out_h_u64)
            .saturating_mul(4)
            .saturating_add(out_h_u64)
            .saturating_add(256);
        if out_w_u64 == 0
            || out_h_u64 == 0
            || out_w_u64.saturating_mul(out_h_u64) > MAX_IMAGE_PIXELS
            || est_png_bytes > crate::acs_clipboard::MAX_IMAGE_BYTES as u64
        {
            let err = ScreenshotError::InvalidSelection {
                detail: "capture physical dimensions exceed PNG delivery limits".to_string(),
            };
            self.record_audit(
                started,
                "capture",
                caller,
                err.result_code(),
                corr,
                req.domain,
                Some(mode),
            );
            return Err(err);
        }
        let out_w = out_w_u64 as u32;
        let out_h = out_h_u64 as u32;
        let mut rgba = vec![0u8; (out_w as usize) * (out_h as usize) * 4];

        for oy in 0..out_h {
            // Map output physical pixel center back to logical space
            let logical_y = (selection_rect.y as f64)
                + ((oy as f64 + 0.5) * 100.0) / (output_scale_pct as f64);
            for ox in 0..out_w {
                let logical_x = (selection_rect.x as f64)
                    + ((ox as f64 + 0.5) * 100.0) / (output_scale_pct as f64);
                let mut pixel = [0u8, 0, 0, 255];
                for d in &intersected {
                    let dr = d.descriptor.logical_rect;
                    if logical_x >= dr.x as f64
                        && logical_x < dr.right() as f64
                        && logical_y >= dr.y as f64
                        && logical_y < dr.bottom() as f64
                    {
                        let local_lx = logical_x - dr.x as f64;
                        let local_ly = logical_y - dr.y as f64;
                        let px = ((local_lx * (d.descriptor.scale_factor_pct as f64)) / 100.0)
                            .floor()
                            .max(0.0) as u32;
                        let py = ((local_ly * (d.descriptor.scale_factor_pct as f64)) / 100.0)
                            .floor()
                            .max(0.0) as u32;
                        pixel = d.sample_pixel(px, py);
                        break;
                    }
                }
                let dst = ((oy as usize) * (out_w as usize) + (ox as usize)) * 4;
                rgba[dst..dst + 4].copy_from_slice(&pixel);
            }
        }

        let seq = self.next_preview_id.fetch_add(1, Ordering::SeqCst);
        let preview_id = format!("preview-{seq:06}");
        let temp_preview_path = self.temp_dir.join(format!("{preview_id}.png"));
        let preview_png = match encode_rgba_png(out_w, out_h, &rgba) {
            Ok(b) => b,
            Err(e) => {
                let err = ScreenshotError::PlatformUnavailable {
                    detail: format!("failed to encode preview PNG: {e}"),
                };
                self.record_audit(
                    started,
                    "capture",
                    caller,
                    err.result_code(),
                    corr,
                    req.domain,
                    Some(mode),
                );
                return Err(err);
            }
        };
        if let Err(e) = validate_png_bytes(&preview_png) {
            let err = ScreenshotError::InvalidSelection {
                detail: format!("captured PNG exceeds delivery limits: {e}"),
            };
            self.record_audit(
                started,
                "capture",
                caller,
                err.result_code(),
                corr,
                req.domain,
                Some(mode),
            );
            return Err(err);
        }
        if let Err(e) = std::fs::write(&temp_preview_path, &preview_png) {
            let _ = std::fs::remove_file(&temp_preview_path);
            let err = ScreenshotError::PlatformUnavailable {
                detail: format!("failed to write preview temp file: {e}"),
            };
            self.record_audit(
                started,
                "capture",
                caller,
                err.result_code(),
                corr,
                req.domain,
                Some(mode),
            );
            return Err(err);
        }

        let session = PreviewSession {
            preview_id: preview_id.clone(),
            correlation_id: corr.clone(),
            domain: req.domain,
            mode,
            width: out_w,
            height: out_h,
            output_scale_pct,
            rgba,
            edit_count: 0,
            redacted: false,
            previous_focused_window: req.previous_focused_window,
            temp_preview_path,
            grant: CaptureGrant::one_shot(),
        };
        let snap = session.snapshot();
        self.active_previews.insert(preview_id, session);

        self.record_audit(
            started,
            "capture",
            caller,
            "ok",
            corr,
            req.domain,
            Some(mode),
        );
        Ok(snap)
    }

    /// Applies an edit (crop, arrow, text badge, or opaque redaction) to an
    /// active preview session and refreshes the temporary preview image.
    pub fn apply_preview_edit(
        &mut self,
        caller: &CallerContext,
        preview_id: &str,
        op: EditOp,
    ) -> Result<PreviewSnapshot, ScreenshotError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller) {
            self.record_audit(
                started,
                "apply_edit",
                caller,
                err.result_code(),
                self.next_correlation_id(),
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        }
        let Some(session) = self.active_previews.get_mut(preview_id) else {
            let err = ScreenshotError::SessionNotFound {
                session_id: preview_id.to_string(),
            };
            self.record_audit(
                started,
                "apply_edit",
                caller,
                err.result_code(),
                self.next_correlation_id(),
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        };
        let corr = session.correlation_id.clone();
        let domain = session.domain;
        let mode = session.mode;
        if let Err(err) = session.apply_edit(op) {
            self.record_audit(
                started,
                "apply_edit",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        }
        let (png, _) = match session.flatten_to_png() {
            Ok(v) => v,
            Err(err) => {
                self.record_audit(
                    started,
                    "apply_edit",
                    caller,
                    err.result_code(),
                    corr,
                    domain,
                    Some(mode),
                );
                return Err(err);
            }
        };
        if let Err(e) = std::fs::write(&session.temp_preview_path, &png) {
            // Remove stale unredacted preview file so unredacted pixels never linger on disk
            let _ = std::fs::remove_file(&session.temp_preview_path);
            let err = ScreenshotError::PlatformUnavailable {
                detail: format!("failed to refresh preview temp file: {e}"),
            };
            self.record_audit(
                started,
                "apply_edit",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        }
        let snap = session.snapshot();
        self.record_audit(started, "apply_edit", caller, "ok", corr, domain, Some(mode));
        Ok(snap)
    }

    /// Cancels the preview session, deletes temporary screenshot files, restores
    /// prior window focus, and leaves ACS-12 clipboard 100% untouched.
    pub fn cancel(
        &mut self,
        caller: &CallerContext,
        preview_id: &str,
    ) -> Result<CancelReceipt, ScreenshotError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller) {
            self.record_audit(
                started,
                "cancel",
                caller,
                err.result_code(),
                self.next_correlation_id(),
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        }
        let Some(session) = self.active_previews.remove(preview_id) else {
            let err = ScreenshotError::SessionNotFound {
                session_id: preview_id.to_string(),
            };
            self.record_audit(
                started,
                "cancel",
                caller,
                err.result_code(),
                self.next_correlation_id(),
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        };
        let mut removed = 0usize;
        if session.temp_preview_path.exists()
            && std::fs::remove_file(&session.temp_preview_path).is_ok()
        {
            removed += 1;
        }
        let receipt = CancelReceipt {
            preview_id: session.preview_id,
            correlation_id: session.correlation_id.clone(),
            focus_restored_to: session.previous_focused_window,
            temp_files_removed: removed,
        };
        self.record_audit(
            started,
            "cancel",
            caller,
            "cancelled",
            session.correlation_id,
            session.domain,
            Some(session.mode),
        );
        Ok(receipt)
    }

    fn finish_preview_cleanup(&mut self, preview_id: &str) {
        if let Some(session) = self.active_previews.remove(preview_id) {
            let _ = std::fs::remove_file(&session.temp_preview_path);
        }
    }

    /// Exit 1: Copy flattened screenshot PNG into ACS-12 `ClipboardService`.
    /// On failure, the preview session remains active so the user can re-pick another exit.
    pub fn deliver_copy_to_clipboard(
        &mut self,
        caller: &CallerContext,
        preview_id: &str,
        clipboard: &mut ClipboardService,
    ) -> Result<DeliveryReceipt, ScreenshotError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller) {
            self.record_audit(
                started,
                "deliver_copy",
                caller,
                err.result_code(),
                self.next_correlation_id(),
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        }
        let (corr, domain, mode, width, height, grant, png_bytes, sha256) = {
            let Some(session) = self.active_previews.get(preview_id) else {
                let err = ScreenshotError::SessionNotFound {
                    session_id: preview_id.to_string(),
                };
                self.record_audit(
                    started,
                    "deliver_copy",
                    caller,
                    err.result_code(),
                    self.next_correlation_id(),
                    CaptureDomain::SystemScreen,
                    None,
                );
                return Err(err);
            };
            let (png, sha) = match session.flatten_to_png() {
                Ok(v) => v,
                Err(err) => {
                    let c = session.correlation_id.clone();
                    let d = session.domain;
                    let m = session.mode;
                    self.record_audit(
                        started,
                        "deliver_copy",
                        caller,
                        err.result_code(),
                        c,
                        d,
                        Some(m),
                    );
                    return Err(err);
                }
            };
            (
                session.correlation_id.clone(),
                session.domain,
                session.mode,
                session.width,
                session.height,
                session.grant.clone(),
                png,
                sha,
            )
        };

        let clip_preview = match clipboard.write_entry(
            caller,
            ClipboardWriteRequest {
                image_png_bytes: Some(png_bytes.clone()),
                ..Default::default()
            },
        ) {
            Ok(p) => p,
            Err(e) => {
                // Keep preview alive so user can choose SaveAs / Notes instead!
                let err = ScreenshotError::DeliveryFailed {
                    target: "clipboard".to_string(),
                    detail: e.result_code().to_string(),
                };
                self.record_audit(
                    started,
                    "deliver_copy",
                    caller,
                    err.result_code(),
                    corr,
                    domain,
                    Some(mode),
                );
                return Err(err);
            }
        };

        self.finish_preview_cleanup(preview_id);
        self.record_audit(
            started,
            "deliver_copy",
            caller,
            "ok",
            corr.clone(),
            domain,
            Some(mode),
        );
        Ok(DeliveryReceipt {
            preview_id: preview_id.to_string(),
            correlation_id: corr,
            exit_kind: "copy_to_clipboard".to_string(),
            width,
            height,
            byte_len: png_bytes.len(),
            sha256,
            clipboard_revision: Some(clip_preview.revision),
            output_path: None,
            sent: false,
            grant,
        })
    }

    /// Exit 2: Direct Save-As without modifying ACS-12 clipboard.
    /// On failure, the preview session remains active for user re-selection.
    pub fn deliver_save_as(
        &mut self,
        caller: &CallerContext,
        preview_id: &str,
        dest_path: &Path,
    ) -> Result<DeliveryReceipt, ScreenshotError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller) {
            self.record_audit(
                started,
                "deliver_save_as",
                caller,
                err.result_code(),
                self.next_correlation_id(),
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        }
        if dest_path
            .components()
            .any(|c| matches!(c, Component::ParentDir))
            || dest_path.file_name().is_none()
        {
            let err = ScreenshotError::InvalidSelection {
                detail: "save destination path is invalid".to_string(),
            };
            self.record_audit(
                started,
                "deliver_save_as",
                caller,
                err.result_code(),
                self.next_correlation_id(),
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        }

        let (corr, domain, mode, width, height, grant, png_bytes, sha256) = {
            let Some(session) = self.active_previews.get(preview_id) else {
                let err = ScreenshotError::SessionNotFound {
                    session_id: preview_id.to_string(),
                };
                self.record_audit(
                    started,
                    "deliver_save_as",
                    caller,
                    err.result_code(),
                    self.next_correlation_id(),
                    CaptureDomain::SystemScreen,
                    None,
                );
                return Err(err);
            };
            let (png, sha) = match session.flatten_to_png() {
                Ok(v) => v,
                Err(err) => {
                    let c = session.correlation_id.clone();
                    let d = session.domain;
                    let m = session.mode;
                    self.record_audit(
                        started,
                        "deliver_save_as",
                        caller,
                        err.result_code(),
                        c,
                        d,
                        Some(m),
                    );
                    return Err(err);
                }
            };
            (
                session.correlation_id.clone(),
                session.domain,
                session.mode,
                session.width,
                session.height,
                session.grant.clone(),
                png,
                sha,
            )
        };

        let Some(parent) = dest_path.parent() else {
            let err = ScreenshotError::DeliveryFailed {
                target: "save_as".to_string(),
                detail: "missing parent directory".to_string(),
            };
            self.record_audit(
                started,
                "deliver_save_as",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        };
        if !parent.is_dir() {
            let err = ScreenshotError::DeliveryFailed {
                target: "save_as".to_string(),
                detail: "destination parent directory does not exist".to_string(),
            };
            self.record_audit(
                started,
                "deliver_save_as",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        }
        if let Err(e) = std::fs::write(dest_path, &png_bytes) {
            let err = ScreenshotError::DeliveryFailed {
                target: "save_as".to_string(),
                detail: format!("disk write failed: {e}"),
            };
            self.record_audit(
                started,
                "deliver_save_as",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        }

        self.finish_preview_cleanup(preview_id);
        self.record_audit(
            started,
            "deliver_save_as",
            caller,
            "ok",
            corr.clone(),
            domain,
            Some(mode),
        );
        Ok(DeliveryReceipt {
            preview_id: preview_id.to_string(),
            correlation_id: corr,
            exit_kind: "save_as".to_string(),
            width,
            height,
            byte_len: png_bytes.len(),
            sha256,
            clipboard_revision: None,
            output_path: Some(dest_path.to_path_buf()),
            sent: false,
            grant,
        })
    }

    /// Exit 3: Direct Send-to-Notes without modifying ACS-12 clipboard.
    /// Propagates the capture's `correlation_id` into Notes' receipt (Design 11 §8.3).
    /// If `target_available == false` or disk write fails, keeps the preview alive
    /// so the user can pick another exit without auto-sending.
    #[allow(clippy::too_many_arguments)]
    pub fn deliver_send_to_notes(
        &mut self,
        caller: &CallerContext,
        preview_id: &str,
        notes_attachments_dir: &Path,
        notes_manifest_path: &Path,
        note_title: &str,
        target_available: bool,
    ) -> Result<DeliveryReceipt, ScreenshotError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller) {
            self.record_audit(
                started,
                "deliver_notes",
                caller,
                err.result_code(),
                self.next_correlation_id(),
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        }
        if notes_attachments_dir
            .components()
            .any(|c| matches!(c, Component::ParentDir))
            || notes_manifest_path
                .components()
                .any(|c| matches!(c, Component::ParentDir))
            || notes_manifest_path.file_name().is_none()
        {
            let err = ScreenshotError::InvalidSelection {
                detail: "notes destination path contains parent traversal or missing filename"
                    .to_string(),
            };
            self.record_audit(
                started,
                "deliver_notes",
                caller,
                err.result_code(),
                self.next_correlation_id(),
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        }
        let (corr, domain, mode, width, height, grant, png_bytes, sha256) = {
            let Some(session) = self.active_previews.get(preview_id) else {
                let err = ScreenshotError::SessionNotFound {
                    session_id: preview_id.to_string(),
                };
                self.record_audit(
                    started,
                    "deliver_notes",
                    caller,
                    err.result_code(),
                    self.next_correlation_id(),
                    CaptureDomain::SystemScreen,
                    None,
                );
                return Err(err);
            };
            let (png, sha) = match session.flatten_to_png() {
                Ok(v) => v,
                Err(err) => {
                    let c = session.correlation_id.clone();
                    let d = session.domain;
                    let m = session.mode;
                    self.record_audit(
                        started,
                        "deliver_notes",
                        caller,
                        err.result_code(),
                        c,
                        d,
                        Some(m),
                    );
                    return Err(err);
                }
            };
            (
                session.correlation_id.clone(),
                session.domain,
                session.mode,
                session.width,
                session.height,
                session.grant.clone(),
                png,
                sha,
            )
        };

        if !target_available {
            // Keep preview session alive so user can re-pick SaveAs / Copy!
            let err = ScreenshotError::DeliveryFailed {
                target: "auto-notes".to_string(),
                detail: "target_app_exited_or_unavailable".to_string(),
            };
            self.record_audit(
                started,
                "deliver_notes",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        }

        if let Err(e) = std::fs::create_dir_all(notes_attachments_dir) {
            let err = ScreenshotError::DeliveryFailed {
                target: "auto-notes".to_string(),
                detail: format!("failed to prepare notes attachment dir: {e}"),
            };
            self.record_audit(
                started,
                "deliver_notes",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        }

        let safe_corr = sanitize_stem(&corr, "shot");
        let filename = format!("notes-{safe_corr}-{}.png", &sha256[..12]);
        let rel = match validate_single_normal_filename(&filename) {
            Ok(r) => r,
            Err(err) => {
                self.record_audit(
                    started,
                    "deliver_notes",
                    caller,
                    err.result_code(),
                    corr,
                    domain,
                    Some(mode),
                );
                return Err(err);
            }
        };
        let att_path = notes_attachments_dir.join(rel);
        if let Err(e) = std::fs::write(&att_path, &png_bytes) {
            let err = ScreenshotError::DeliveryFailed {
                target: "auto-notes".to_string(),
                detail: format!("failed to write notes attachment: {e}"),
            };
            self.record_audit(
                started,
                "deliver_notes",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        }

        let receipt_json = serde_json::json!({
            "title": note_title,
            "correlation_id": corr,
            "attachment_path": att_path,
            "width": width,
            "height": height,
            "sha256": sha256,
        });
        if let Err(e) = std::fs::write(
            notes_manifest_path,
            serde_json::to_string_pretty(&receipt_json).unwrap(),
        ) {
            let _ = std::fs::remove_file(&att_path);
            let err = ScreenshotError::DeliveryFailed {
                target: "auto-notes".to_string(),
                detail: format!("failed to write notes manifest: {e}"),
            };
            self.record_audit(
                started,
                "deliver_notes",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        }

        self.finish_preview_cleanup(preview_id);
        self.record_audit(
            started,
            "deliver_notes",
            caller,
            "ok",
            corr.clone(),
            domain,
            Some(mode),
        );
        Ok(DeliveryReceipt {
            preview_id: preview_id.to_string(),
            correlation_id: corr,
            exit_kind: "send_to_notes".to_string(),
            width,
            height,
            byte_len: png_bytes.len(),
            sha256,
            clipboard_revision: None,
            output_path: Some(att_path),
            sent: false,
            grant,
        })
    }

    /// Exit 4: Add flattened screenshot into a chat draft (NEVER auto-sends;
    /// leaves ACS-12 clipboard untouched).
    pub fn deliver_add_to_chat_draft(
        &mut self,
        caller: &CallerContext,
        preview_id: &str,
        drafts_dir: &Path,
        draft_id: &str,
    ) -> Result<DeliveryReceipt, ScreenshotError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller) {
            self.record_audit(
                started,
                "deliver_chat_draft",
                caller,
                err.result_code(),
                self.next_correlation_id(),
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        }
        if drafts_dir
            .components()
            .any(|c| matches!(c, Component::ParentDir))
        {
            let err = ScreenshotError::InvalidSelection {
                detail: "drafts directory path contains parent traversal".to_string(),
            };
            self.record_audit(
                started,
                "deliver_chat_draft",
                caller,
                err.result_code(),
                self.next_correlation_id(),
                CaptureDomain::SystemScreen,
                None,
            );
            return Err(err);
        }
        let (corr, domain, mode, width, height, grant, png_bytes, sha256) = {
            let Some(session) = self.active_previews.get(preview_id) else {
                let err = ScreenshotError::SessionNotFound {
                    session_id: preview_id.to_string(),
                };
                self.record_audit(
                    started,
                    "deliver_chat_draft",
                    caller,
                    err.result_code(),
                    self.next_correlation_id(),
                    CaptureDomain::SystemScreen,
                    None,
                );
                return Err(err);
            };
            let (png, sha) = match session.flatten_to_png() {
                Ok(v) => v,
                Err(err) => {
                    let c = session.correlation_id.clone();
                    let d = session.domain;
                    let m = session.mode;
                    self.record_audit(
                        started,
                        "deliver_chat_draft",
                        caller,
                        err.result_code(),
                        c,
                        d,
                        Some(m),
                    );
                    return Err(err);
                }
            };
            (
                session.correlation_id.clone(),
                session.domain,
                session.mode,
                session.width,
                session.height,
                session.grant.clone(),
                png,
                sha,
            )
        };

        if let Err(e) = std::fs::create_dir_all(drafts_dir) {
            let err = ScreenshotError::DeliveryFailed {
                target: "chat-draft".to_string(),
                detail: format!("failed to prepare drafts dir: {e}"),
            };
            self.record_audit(
                started,
                "deliver_chat_draft",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        }

        let safe_draft = sanitize_stem(draft_id, "draft");
        let safe_corr = sanitize_stem(&corr, "shot");
        let img_rel = match validate_single_normal_filename(&format!(
            "draft-{safe_draft}-{safe_corr}-{}.png",
            &sha256[..12]
        )) {
            Ok(r) => r,
            Err(err) => {
                self.record_audit(
                    started,
                    "deliver_chat_draft",
                    caller,
                    err.result_code(),
                    corr,
                    domain,
                    Some(mode),
                );
                return Err(err);
            }
        };
        let img_path = drafts_dir.join(img_rel);
        let meta_rel = match validate_single_normal_filename(&format!("draft-{safe_draft}.json")) {
            Ok(r) => r,
            Err(err) => {
                self.record_audit(
                    started,
                    "deliver_chat_draft",
                    caller,
                    err.result_code(),
                    corr,
                    domain,
                    Some(mode),
                );
                return Err(err);
            }
        };
        let meta_path = drafts_dir.join(meta_rel);

        if let Err(e) = std::fs::write(&img_path, &png_bytes) {
            let err = ScreenshotError::DeliveryFailed {
                target: "chat-draft".to_string(),
                detail: format!("failed to stage chat draft image: {e}"),
            };
            self.record_audit(
                started,
                "deliver_chat_draft",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        }
        let draft_json = serde_json::json!({
            "draft_id": safe_draft,
            "correlation_id": corr,
            "status": "draft_pending_user_confirm",
            "sent": false,
            "attachment_path": img_path,
            "sha256": sha256,
        });
        if let Err(e) = std::fs::write(
            &meta_path,
            serde_json::to_string_pretty(&draft_json).unwrap(),
        ) {
            let _ = std::fs::remove_file(&img_path);
            let err = ScreenshotError::DeliveryFailed {
                target: "chat-draft".to_string(),
                detail: format!("failed to write chat draft metadata: {e}"),
            };
            self.record_audit(
                started,
                "deliver_chat_draft",
                caller,
                err.result_code(),
                corr,
                domain,
                Some(mode),
            );
            return Err(err);
        }

        self.finish_preview_cleanup(preview_id);
        self.record_audit(
            started,
            "deliver_chat_draft",
            caller,
            "ok",
            corr.clone(),
            domain,
            Some(mode),
        );
        Ok(DeliveryReceipt {
            preview_id: preview_id.to_string(),
            correlation_id: corr,
            exit_kind: "add_to_chat_draft".to_string(),
            width,
            height,
            byte_len: png_bytes.len(),
            sha256,
            clipboard_revision: None,
            output_path: Some(img_path),
            sent: false,
            grant,
        })
    }
}

// ---------------------------------------------------------------------------
// Headless CLI Verification Harness (`ui-desktop --acs-screenshot-verify`)
// ---------------------------------------------------------------------------

/// Builds a dual-monitor mixed-DPI fixture:
/// - Left display: `logical (-20, 0, 20x20)`, `100%` DPI -> physical `20x20`,
///   blue interior with bright green top-left marker & red outer border.
/// - Right (primary) display: `logical (0, 0, 20x20)`, `200%` DPI -> physical `40x40`,
///   amber interior with distinct magenta "secret marker" block at `(6..14, 6..14)`.
fn build_dual_dpi_fixture() -> SyntheticCaptureBackend {
    let left_desc = DisplayDescriptor {
        id: "disp-left-100".to_string(),
        logical_rect: LogicalRect {
            x: -20,
            y: 0,
            width: 20,
            height: 20,
        },
        scale_factor_pct: 100,
        capture_allowed: true,
        denied_reason: None,
    };
    let mut left_rgba = vec![0u8; 20 * 20 * 4];
    for y in 0..20usize {
        for x in 0..20usize {
            let idx = (y * 20 + x) * 4;
            let color = if x == 0 || y == 0 || x == 19 || y == 19 {
                [220, 30, 30, 255] // red border
            } else {
                [20, 90, 220, 255] // blue interior
            };
            left_rgba[idx..idx + 4].copy_from_slice(&color);
        }
    }

    let right_desc = DisplayDescriptor {
        id: "disp-right-200".to_string(),
        logical_rect: LogicalRect {
            x: 0,
            y: 0,
            width: 20,
            height: 20,
        },
        scale_factor_pct: 200,
        capture_allowed: true,
        denied_reason: None,
    };
    let mut right_rgba = vec![0u8; 40 * 40 * 4];
    for y in 0..40usize {
        for x in 0..40usize {
            let idx = (y * 40 + x) * 4;
            let color = if (6..14).contains(&x) && (6..14).contains(&y) {
                [255, 0, 255, 255] // bright magenta secret marker
            } else {
                [240, 180, 40, 255] // amber interior
            };
            right_rgba[idx..idx + 4].copy_from_slice(&color);
        }
    }

    let mut backend = SyntheticCaptureBackend::new(vec![
        DisplaySurface::new(left_desc, left_rgba).unwrap(),
        DisplaySurface::new(right_desc, right_rgba).unwrap(),
    ]);
    backend.add_window(WindowTarget {
        window_id: "win-protected".to_string(),
        logical_rect: LogicalRect {
            x: 2,
            y: 2,
            width: 10,
            height: 10,
        },
        capture_allowed: false,
        denied_reason: Some("drm_protected_window".to_string()),
    });
    backend
}

pub fn run_screenshot_verify_cli(args: &[String]) -> Result<(), String> {
    let mut work_dir: Option<PathBuf> = None;
    let mut i = 0;
    while i < args.len() {
        if args[i] == "--work-dir" && i + 1 < args.len() {
            work_dir = Some(PathBuf::from(&args[i + 1]));
            i += 2;
        } else {
            i += 1;
        }
    }
    let root = work_dir
        .ok_or_else(|| "--acs-screenshot-verify requires --work-dir <path>".to_string())?;
    let shot_tmp = root.join("shot-tmp");
    let clip_tmp = root.join("clip-staging");
    let save_dir = root.join("saved");
    let notes_att = root.join("notes-attachments");
    let paint_att = root.join("paint-attachments");
    let drafts_dir = root.join("chat-drafts");
    let denied_dir = root.join("denied-output");
    for d in [&save_dir, &notes_att, &paint_att, &drafts_dir, &denied_dir] {
        std::fs::create_dir_all(d).map_err(|e| format!("mkdir: {e}"))?;
    }

    let clip_backend = std::sync::Arc::new(crate::acs_clipboard::MemoryClipboardBackend::new());
    let mut clipboard = ClipboardService::new("user-a", "sess-1", clip_tmp, clip_backend)
        .map_err(|e| e.to_string())?;
    let mut svc = ScreenshotService::new("user-a", "sess-1", shot_tmp.clone())
        .map_err(|e| e.to_string())?;

    let caller = CallerContext::standard("user-a", "sess-1", "os-shell-shortcut");
    let notes = CallerContext::standard("user-a", "sess-1", "auto-notes");
    let paint = CallerContext::standard("user-a", "sess-1", "auto-paint");
    let panel = CallerContext::standard("user-a", "sess-1", "acs-clipboard-panel");
    let other_sess = CallerContext::standard("user-b", "sess-2", "os-shell-shortcut");

    // Seed initial clipboard content to verify cancel/direct exits don't clobber it
    let init_clip = clipboard
        .write_entry(
            &notes,
            ClipboardWriteRequest {
                text: Some("ORIGINAL_CLIPBOARD_MUST_SURVIVE".to_string()),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;

    let mut backend = build_dual_dpi_fixture();

    // V-01 & V-03: Mixed-DPI cross-monitor crop (-10..+10 logical -> 40x20 physical @ 200%)
    // plus irreversible redaction over the magenta secret block on right half
    let cross_rect = LogicalRect {
        x: -10,
        y: 0,
        width: 20,
        height: 10,
    };
    let prev1 = svc
        .capture_to_preview(
            &caller,
            &backend,
            CaptureRequest {
                trigger: CaptureTrigger::Shortcut,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::Region(cross_rect),
                expected_topology_epoch: backend.topology_epoch(),
                previous_focused_window: Some("win-notes-1".to_string()),
            },
        )
        .map_err(|e| e.to_string())?;
    // Redact right-side magenta block (at output x=26..34, y=6..14)
    let redact_fill = [15u8, 15, 15, 255];
    svc.apply_preview_edit(
        &caller,
        &prev1.preview_id,
        EditOp::Redact {
            x: 26,
            y: 6,
            width: 8,
            height: 8,
            fill_color: redact_fill,
        },
    )
    .map_err(|e| e.to_string())?;

    // V-05: Direct SaveAs does NOT modify clipboard
    let direct_save_path = save_dir.join("mixed-dpi-redacted.png");
    let save_receipt = svc
        .deliver_save_as(&caller, &prev1.preview_id, &direct_save_path)
        .map_err(|e| e.to_string())?;
    let clip_after_save = clipboard
        .inspect_preview(&notes)
        .map_err(|e| e.to_string())?;

    // Decode saved PNG and inspect exact pixels & chunks
    let saved_bytes = std::fs::read(&direct_save_path).map_err(|e| e.to_string())?;
    let decoded = decode_flattened_rgba_png(&saved_bytes)?;
    let left_sample = [decoded.rgba[0], decoded.rgba[1], decoded.rgba[2], decoded.rgba[3]];
    let right_idx = (2 * (decoded.width as usize) + 22) * 4;
    let right_sample = [
        decoded.rgba[right_idx],
        decoded.rgba[right_idx + 1],
        decoded.rgba[right_idx + 2],
        decoded.rgba[right_idx + 3],
    ];
    let mut redacted_all_opaque_fill = true;
    for py in 6..14usize {
        for px in 26..34usize {
            let idx = (py * (decoded.width as usize) + px) * 4;
            if decoded.rgba[idx..idx + 4] != redact_fill {
                redacted_all_opaque_fill = false;
            }
        }
    }

    // V-06: Cancel leaves clipboard untouched, removes temp files, restores focus
    let prev_cancel = svc
        .capture_to_preview(
            &caller,
            &backend,
            CaptureRequest {
                trigger: CaptureTrigger::Shortcut,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::Region(cross_rect),
                expected_topology_epoch: backend.topology_epoch(),
                previous_focused_window: Some("win-editor-7".to_string()),
            },
        )
        .map_err(|e| e.to_string())?;
    let cancel_rcpt = svc
        .cancel(&caller, &prev_cancel.preview_id)
        .map_err(|e| e.to_string())?;
    let clip_after_cancel = clipboard
        .inspect_preview(&notes)
        .map_err(|e| e.to_string())?;

    // V-07 + V-05: Direct SendToNotes fails when target exited -> preview stays alive ->
    // user re-picks SendToNotes (available) -> succeeds with shared correlation_id,
    // without touching clipboard!
    let prev_retry = svc
        .capture_to_preview(
            &caller,
            &backend,
            CaptureRequest {
                trigger: CaptureTrigger::AppCommand,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::SingleDisplay {
                    display_id: "disp-left-100".to_string(),
                },
                expected_topology_epoch: backend.topology_epoch(),
                previous_focused_window: Some("win-notes-1".to_string()),
            },
        )
        .map_err(|e| e.to_string())?;
    let notes_manifest = root.join("notes-direct-receipt.json");
    let retry_err = svc
        .deliver_send_to_notes(
            &caller,
            &prev_retry.preview_id,
            &notes_att,
            &notes_manifest,
            "CANARY_SECRET_NOTE_TITLE_NEVER_LOG",
            false,
        )
        .unwrap_err();
    let preview_alive_after_fail = svc.active_preview_count() == 1;
    let notes_receipt = svc
        .deliver_send_to_notes(
            &caller,
            &prev_retry.preview_id,
            &notes_att,
            &notes_manifest,
            "CANARY_SECRET_NOTE_TITLE_NEVER_LOG",
            true,
        )
        .map_err(|e| e.to_string())?;
    let clip_after_notes = clipboard
        .inspect_preview(&notes)
        .map_err(|e| e.to_string())?;

    // Chat draft exit (sent=false, clipboard untouched)
    let prev_draft = svc
        .capture_to_preview(
            &caller,
            &backend,
            CaptureRequest {
                trigger: CaptureTrigger::AppCommand,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::SingleDisplay {
                    display_id: "disp-left-100".to_string(),
                },
                expected_topology_epoch: backend.topology_epoch(),
                previous_focused_window: None,
            },
        )
        .map_err(|e| e.to_string())?;
    let draft_receipt = svc
        .deliver_add_to_chat_draft(&caller, &prev_draft.preview_id, &drafts_dir, "room-42")
        .map_err(|e| e.to_string())?;
    let clip_after_draft = clipboard
        .inspect_preview(&notes)
        .map_err(|e| e.to_string())?;

    // V-04: CopyToClipboard wired into ACS-12 -> Notes & Paint takeover -> clear -> reopen
    let prev_copy = svc
        .capture_to_preview(
            &caller,
            &backend,
            CaptureRequest {
                trigger: CaptureTrigger::Shortcut,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::Region(cross_rect),
                expected_topology_epoch: backend.topology_epoch(),
                previous_focused_window: None,
            },
        )
        .map_err(|e| e.to_string())?;
    let copy_receipt = svc
        .deliver_copy_to_clipboard(&caller, &prev_copy.preview_id, &mut clipboard)
        .map_err(|e| e.to_string())?;
    let taken_notes = clipboard
        .takeover_image_attachment(&notes, copy_receipt.clipboard_revision, &notes_att)
        .map_err(|e| e.to_string())?;
    let taken_paint = clipboard
        .takeover_image_attachment(&paint, copy_receipt.clipboard_revision, &paint_att)
        .map_err(|e| e.to_string())?;
    clipboard.clear(&panel).map_err(|e| e.to_string())?;
    let reopened_sha = sha256_hex(&std::fs::read(&taken_notes.attachment_path).unwrap());

    // V-02: Denied / protected / outside / topology changed -> 0 files written, no fullscreen fallback
    let err_protected = svc
        .capture_to_preview(
            &caller,
            &backend,
            CaptureRequest {
                trigger: CaptureTrigger::Shortcut,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::Window {
                    window_id: "win-protected".to_string(),
                },
                expected_topology_epoch: backend.topology_epoch(),
                previous_focused_window: None,
            },
        )
        .unwrap_err();
    let err_outside = svc
        .capture_to_preview(
            &caller,
            &backend,
            CaptureRequest {
                trigger: CaptureTrigger::Shortcut,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::Region(LogicalRect {
                    x: 500,
                    y: 500,
                    width: 10,
                    height: 10,
                }),
                expected_topology_epoch: backend.topology_epoch(),
                previous_focused_window: None,
            },
        )
        .unwrap_err();
    let stale_epoch = backend.topology_epoch();
    backend.bump_topology_epoch();
    let err_topology = svc
        .capture_to_preview(
            &caller,
            &backend,
            CaptureRequest {
                trigger: CaptureTrigger::Shortcut,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::Region(cross_rect),
                expected_topology_epoch: stale_epoch,
                previous_focused_window: None,
            },
        )
        .unwrap_err();
    backend.set_global_denied(Some("os_screen_capture_permission_denied".to_string()));
    let err_global_denied = svc
        .capture_to_preview(
            &caller,
            &backend,
            CaptureRequest {
                trigger: CaptureTrigger::Shortcut,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::Region(cross_rect),
                expected_topology_epoch: backend.topology_epoch(),
                previous_focused_window: None,
            },
        )
        .unwrap_err();
    let err_cross_session = svc
        .capture_to_preview(
            &other_sess,
            &backend,
            CaptureRequest {
                trigger: CaptureTrigger::Shortcut,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::Region(cross_rect),
                expected_topology_epoch: backend.topology_epoch(),
                previous_focused_window: None,
            },
        )
        .unwrap_err();

    let shot_tmp_leftover = std::fs::read_dir(&shot_tmp).map(|it| it.count()).unwrap_or(999);
    let denied_dir_files = std::fs::read_dir(&denied_dir).map(|it| it.count()).unwrap_or(999);
    let audit_json = serde_json::to_string(&svc.audit_events()).unwrap();
    let audit_leaks_sensitive = audit_json.contains("CANARY_SECRET_NOTE_TITLE_NEVER_LOG")
        || audit_json.contains("mixed-dpi-redacted.png")
        || audit_json.contains("ORIGINAL_CLIPBOARD_MUST_SURVIVE");

    let report = serde_json::json!({
        "contract": ACS_SCREENSHOT_CONTRACT,
        "v01_v03_mixed_dpi_and_redaction": {
            "output_dimensions": [decoded.width, decoded.height],
            "output_scale_pct": prev1.output_scale_pct,
            "left_top_border_rgba": left_sample,
            "right_interior_rgba": right_sample,
            "redacted_all_opaque_fill": redacted_all_opaque_fill,
            "chunk_types": decoded.chunk_types,
            "save_sha256": save_receipt.sha256,
        },
        "v02_denied_uncapturable_topology": {
            "protected_window": err_protected.result_code(),
            "outside_displays": err_outside.result_code(),
            "topology_changed": err_topology.result_code(),
            "global_denied": err_global_denied.result_code(),
            "cross_session": err_cross_session.result_code(),
            "denied_dir_files": denied_dir_files,
            "active_previews": svc.active_preview_count(),
        },
        "v04_acs12_clipboard_integration": {
            "copy_clip_revision": copy_receipt.clipboard_revision,
            "notes_paint_sha_match": taken_notes.sha256 == taken_paint.sha256 && taken_notes.sha256 == copy_receipt.sha256,
            "reopened_notes_after_clear_matches": reopened_sha == copy_receipt.sha256,
        },
        "v05_v06_v07_exits_cancel_and_retry": {
            "clipboard_untouched_after_save": clip_after_save.revision == init_clip.revision,
            "clipboard_untouched_after_cancel": clip_after_cancel.revision == init_clip.revision,
            "clipboard_untouched_after_notes": clip_after_notes.revision == init_clip.revision,
            "clipboard_untouched_after_draft": clip_after_draft.revision == init_clip.revision,
            "cancel_focus_restored": cancel_rcpt.focus_restored_to,
            "cancel_temp_removed": cancel_rcpt.temp_files_removed,
            "retry_err_code": retry_err.result_code(),
            "preview_alive_after_target_fail": preview_alive_after_fail,
            "notes_correlation_matches_preview": notes_receipt.correlation_id == prev_retry.correlation_id,
            "draft_sent_is_false": !draft_receipt.sent,
            "shot_tmp_leftover": shot_tmp_leftover,
        },
        "v08_grant_and_privacy": {
            "grant": save_receipt.grant,
            "audit_event_count": svc.audit_events().len(),
            "audit_leaks_sensitive": audit_leaks_sensitive,
        },
    });
    println!("{}", serde_json::to_string_pretty(&report).unwrap());
    Ok(())
}

// ---------------------------------------------------------------------------
// Unit Tests (V-01 .. V-08)
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;
    use crate::acs_clipboard::MemoryClipboardBackend;
    use std::sync::Arc;

    fn temp_dir(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!(
            "autoos-acs13-{name}-{}-{}",
            std::process::id(),
            now_epoch_ms()
        ));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn v01_mixed_dpi_negative_coords_and_crop_orientation() {
        let root = temp_dir("v01");
        let backend = build_dual_dpi_fixture();
        let mut svc = ScreenshotService::new("u1", "s1", root.join("tmp")).unwrap();
        let caller = CallerContext::standard("u1", "s1", "os-shell");

        let snap = svc
            .capture_to_preview(
                &caller,
                &backend,
                CaptureRequest {
                    trigger: CaptureTrigger::Shortcut,
                    domain: CaptureDomain::SystemScreen,
                    target: CaptureTarget::Region(LogicalRect {
                        x: -10,
                        y: 0,
                        width: 20,
                        height: 10,
                    }),
                    expected_topology_epoch: 1,
                    previous_focused_window: None,
                },
            )
            .unwrap();
        assert_eq!(snap.width, 40);
        assert_eq!(snap.height, 20);
        assert_eq!(snap.output_scale_pct, 200);

        let dest = root.join("out.png");
        svc.deliver_save_as(&caller, &snap.preview_id, &dest).unwrap();
        let decoded = decode_flattened_rgba_png(&std::fs::read(&dest).unwrap()).unwrap();
        assert_eq!((decoded.width, decoded.height), (40, 20));
        // Top row of left monitor is red border [220,30,30,255]
        assert_eq!(&decoded.rgba[0..4], &[220, 30, 30, 255]);
        // Interior of left monitor (x=4, y=4) is blue [20,90,220,255]
        let left_in = (4 * 40 + 4) * 4;
        assert_eq!(&decoded.rgba[left_in..left_in + 4], &[20, 90, 220, 255]);
        // Right monitor (x=22, y=2) is amber [240,180,40,255]
        let right_in = (2 * 40 + 22) * 4;
        assert_eq!(&decoded.rgba[right_in..right_in + 4], &[240, 180, 40, 255]);

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v02_denied_uncapturable_topology_write_zero_files() {
        let root = temp_dir("v02");
        let tmp = root.join("tmp");
        let mut backend = build_dual_dpi_fixture();
        let mut svc = ScreenshotService::new("u1", "s1", tmp.clone()).unwrap();
        let caller = CallerContext::standard("u1", "s1", "os-shell");

        assert!(matches!(
            svc.capture_to_preview(
                &caller,
                &backend,
                CaptureRequest {
                    trigger: CaptureTrigger::Shortcut,
                    domain: CaptureDomain::SystemScreen,
                    target: CaptureTarget::Window {
                        window_id: "win-protected".into(),
                    },
                    expected_topology_epoch: 1,
                    previous_focused_window: None,
                }
            ),
            Err(ScreenshotError::CaptureDenied { .. })
        ));
        assert!(matches!(
            svc.capture_to_preview(
                &caller,
                &backend,
                CaptureRequest {
                    trigger: CaptureTrigger::Shortcut,
                    domain: CaptureDomain::SystemScreen,
                    target: CaptureTarget::Region(LogicalRect {
                        x: 999,
                        y: 999,
                        width: 10,
                        height: 10,
                    }),
                    expected_topology_epoch: 1,
                    previous_focused_window: None,
                }
            ),
            Err(ScreenshotError::Uncapturable { .. })
        ));
        backend.bump_topology_epoch();
        assert!(matches!(
            svc.capture_to_preview(
                &caller,
                &backend,
                CaptureRequest {
                    trigger: CaptureTrigger::Shortcut,
                    domain: CaptureDomain::SystemScreen,
                    target: CaptureTarget::MultiDisplay,
                    expected_topology_epoch: 1,
                    previous_focused_window: None,
                }
            ),
            Err(ScreenshotError::TopologyChanged {
                expected_epoch: 1,
                actual_epoch: 2
            })
        ));
        assert_eq!(std::fs::read_dir(&tmp).unwrap().count(), 0);
        assert_eq!(svc.active_preview_count(), 0);

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v03_redaction_irreversibly_flattens_pixels_and_strips_layers() {
        let root = temp_dir("v03");
        let backend = build_dual_dpi_fixture();
        let mut svc = ScreenshotService::new("u1", "s1", root.join("tmp")).unwrap();
        let caller = CallerContext::standard("u1", "s1", "os-shell");

        let snap = svc
            .capture_to_preview(
                &caller,
                &backend,
                CaptureRequest {
                    trigger: CaptureTrigger::Shortcut,
                    domain: CaptureDomain::SystemScreen,
                    target: CaptureTarget::SingleDisplay {
                        display_id: "disp-right-200".into(),
                    },
                    expected_topology_epoch: 1,
                    previous_focused_window: None,
                },
            )
            .unwrap();
        // Apply arrow + text badge + opaque redaction over the magenta secret block (6..14, 6..14)
        svc.apply_preview_edit(
            &caller,
            &snap.preview_id,
            EditOp::Arrow {
                x0: 0,
                y0: 0,
                x1: 5,
                y1: 5,
                color: [0, 255, 0, 255],
            },
        )
        .unwrap();
        svc.apply_preview_edit(
            &caller,
            &snap.preview_id,
            EditOp::TextBadge {
                x: 20,
                y: 2,
                width: 6,
                height: 4,
                color: [255, 255, 255, 255],
            },
        )
        .unwrap();
        // Deliberately pass translucent alpha=10 to confirm service forces opaque alpha=255
        svc.apply_preview_edit(
            &caller,
            &snap.preview_id,
            EditOp::Redact {
                x: 6,
                y: 6,
                width: 8,
                height: 8,
                fill_color: [0, 0, 0, 10],
            },
        )
        .unwrap();

        let out = root.join("redacted.png");
        svc.deliver_save_as(&caller, &snap.preview_id, &out).unwrap();
        let decoded = decode_flattened_rgba_png(&std::fs::read(&out).unwrap()).unwrap();
        assert_eq!(decoded.chunk_types, vec!["IHDR", "IDAT", "IEND"]);
        for py in 6..14usize {
            for px in 6..14usize {
                let idx = (py * 40 + px) * 4;
                assert_eq!(&decoded.rgba[idx..idx + 4], &[0, 0, 0, 255]);
            }
        }

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v04_to_v08_exits_cancel_retry_clipboard_isolation_and_privacy() {
        let root = temp_dir("v04v08");
        let clip_backend = Arc::new(MemoryClipboardBackend::new());
        let mut clipboard =
            ClipboardService::new("u1", "s1", root.join("clip"), clip_backend).unwrap();
        let mut svc = ScreenshotService::new("u1", "s1", root.join("shot")).unwrap();
        let backend = build_dual_dpi_fixture();

        let caller = CallerContext::standard("u1", "s1", "os-shell");
        let notes = CallerContext::standard("u1", "s1", "auto-notes");
        let panel = CallerContext::standard("u1", "s1", "acs-clipboard-panel");

        let init = clipboard
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some("KEEP_ME".into()),
                    ..Default::default()
                },
            )
            .unwrap();

        // Cancel leaves clipboard untouched, cleans temp file, restores focus
        let p_cancel = svc
            .capture_to_preview(
                &caller,
                &backend,
                CaptureRequest {
                    trigger: CaptureTrigger::Shortcut,
                    domain: CaptureDomain::SystemScreen,
                    target: CaptureTarget::SingleDisplay {
                        display_id: "disp-left-100".into(),
                    },
                    expected_topology_epoch: 1,
                    previous_focused_window: Some("win-prev".into()),
                },
            )
            .unwrap();
        let cancel_rcpt = svc.cancel(&caller, &p_cancel.preview_id).unwrap();
        assert_eq!(cancel_rcpt.focus_restored_to.as_deref(), Some("win-prev"));
        assert_eq!(cancel_rcpt.temp_files_removed, 1);
        assert_eq!(clipboard.inspect_preview(&notes).unwrap().revision, init.revision);

        // Target failure keeps preview alive so user can re-pick CopyToClipboard
        let p_retry = svc
            .capture_to_preview(
                &caller,
                &backend,
                CaptureRequest {
                    trigger: CaptureTrigger::AppCommand,
                    domain: CaptureDomain::SystemScreen,
                    target: CaptureTarget::SingleDisplay {
                        display_id: "disp-left-100".into(),
                    },
                    expected_topology_epoch: 1,
                    previous_focused_window: None,
                },
            )
            .unwrap();
        assert!(matches!(
            svc.deliver_send_to_notes(
                &caller,
                &p_retry.preview_id,
                &root.join("notes-att"),
                &root.join("notes.json"),
                "SECRET_TITLE_XYZ",
                false
            ),
            Err(ScreenshotError::DeliveryFailed { .. })
        ));
        assert_eq!(svc.active_preview_count(), 1);
        let copy_rcpt = svc
            .deliver_copy_to_clipboard(&caller, &p_retry.preview_id, &mut clipboard)
            .unwrap();
        assert_eq!(svc.active_preview_count(), 0);
        assert!(copy_rcpt.clipboard_revision.unwrap() > init.revision);

        // Notes takeover survives clipboard clear
        let att = clipboard
            .takeover_image_attachment(&notes, copy_rcpt.clipboard_revision, &root.join("notes-att"))
            .unwrap();
        clipboard.clear(&panel).unwrap();
        assert_eq!(sha256_hex(&std::fs::read(&att.attachment_path).unwrap()), copy_rcpt.sha256);

        // Non-escalation grant & privacy check
        assert!(copy_rcpt.grant.one_shot_pixels_only);
        assert!(!copy_rcpt.grant.continuous_recording);
        assert!(!copy_rcpt.grant.window_tree_access);
        assert!(!copy_rcpt.grant.background_ocr);
        assert!(!copy_rcpt.grant.upload_allowed);
        let audit_dump = serde_json::to_string(&svc.audit_events()).unwrap();
        assert!(!audit_dump.contains("SECRET_TITLE_XYZ"));
        assert!(!audit_dump.contains("KEEP_ME"));

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v09_review_hardening_crop_modes_traversal_drop_and_bounds() {
        let root = temp_dir("v09");
        let mut backend = build_dual_dpi_fixture();
        backend.add_window(WindowTarget {
            window_id: "win-normal".into(),
            logical_rect: LogicalRect {
                x: 2,
                y: 2,
                width: 8,
                height: 6,
            },
            capture_allowed: true,
            denied_reason: None,
        });
        backend.add_window(WindowTarget {
            window_id: "win-zero".into(),
            logical_rect: LogicalRect {
                x: 2,
                y: 2,
                width: 0,
                height: 6,
            },
            capture_allowed: true,
            denied_reason: None,
        });

        // P2-1: zero-size LogicalRect never intersects
        let outer = LogicalRect {
            x: 0,
            y: 0,
            width: 20,
            height: 20,
        };
        assert!(!outer.intersects(LogicalRect {
            x: 5,
            y: 5,
            width: 0,
            height: 0
        }));

        let caller = CallerContext::standard("u1", "s1", "os-shell");
        let tmp_dir = root.join("shot-tmp");

        {
            let mut svc = ScreenshotService::new("u1", "s1", tmp_dir.clone()).unwrap();

            // Zero-sized window rejected
            assert!(matches!(
                svc.capture_to_preview(
                    &caller,
                    &backend,
                    CaptureRequest {
                        trigger: CaptureTrigger::AppCommand,
                        domain: CaptureDomain::SystemScreen,
                        target: CaptureTarget::Window {
                            window_id: "win-zero".into()
                        },
                        expected_topology_epoch: 1,
                        previous_focused_window: None,
                    }
                ),
                Err(ScreenshotError::InvalidSelection { .. })
            ));

            // P1-2: oversized capture exceeding PNG byte cap rejected with 0 temp files
            assert!(matches!(
                svc.capture_to_preview(
                    &caller,
                    &backend,
                    CaptureRequest {
                        trigger: CaptureTrigger::Shortcut,
                        domain: CaptureDomain::SystemScreen,
                        target: CaptureTarget::Region(LogicalRect {
                            x: -10,
                            y: 0,
                            width: 3000,
                            height: 3000,
                        }),
                        expected_topology_epoch: 1,
                        previous_focused_window: None,
                    }
                ),
                Err(ScreenshotError::InvalidSelection { .. })
            ));
            assert_eq!(std::fs::read_dir(&tmp_dir).unwrap().count(), 0);

            // MultiDisplay capture + EditOp::Crop + AppCanvas domain separation
            let multi = svc
                .capture_to_preview(
                    &caller,
                    &backend,
                    CaptureRequest {
                        trigger: CaptureTrigger::Shortcut,
                        domain: CaptureDomain::SystemScreen,
                        target: CaptureTarget::MultiDisplay,
                        expected_topology_epoch: 1,
                        previous_focused_window: None,
                    },
                )
                .unwrap();
            assert_eq!((multi.width, multi.height), (80, 40));
            let cropped = svc
                .apply_preview_edit(
                    &caller,
                    &multi.preview_id,
                    EditOp::Crop {
                        x: 10,
                        y: 5,
                        width: 16,
                        height: 12,
                    },
                )
                .unwrap();
            assert_eq!((cropped.width, cropped.height), (16, 12));

            // P1-3: ParentDir traversal rejected across SaveAs, SendToNotes, AddToChatDraft
            assert!(matches!(
                svc.deliver_save_as(&caller, &multi.preview_id, &root.join("..").join("esc.png")),
                Err(ScreenshotError::InvalidSelection { .. })
            ));
            assert!(matches!(
                svc.deliver_send_to_notes(
                    &caller,
                    &multi.preview_id,
                    &root.join("..").join("att"),
                    &root.join("notes.json"),
                    "t",
                    true
                ),
                Err(ScreenshotError::InvalidSelection { .. })
            ));
            assert!(matches!(
                svc.deliver_send_to_notes(
                    &caller,
                    &multi.preview_id,
                    &root.join("att"),
                    &root.join("..").join("notes.json"),
                    "t",
                    true
                ),
                Err(ScreenshotError::InvalidSelection { .. })
            ));
            assert!(matches!(
                svc.deliver_add_to_chat_draft(
                    &caller,
                    &multi.preview_id,
                    &root.join("..").join("drafts"),
                    "d1"
                ),
                Err(ScreenshotError::InvalidSelection { .. })
            ));

            // Window capture + AppCanvas domain
            let win_snap = svc
                .capture_to_preview(
                    &caller,
                    &backend,
                    CaptureRequest {
                        trigger: CaptureTrigger::AppCommand,
                        domain: CaptureDomain::AppCanvas,
                        target: CaptureTarget::Window {
                            window_id: "win-normal".into()
                        },
                        expected_topology_epoch: 1,
                        previous_focused_window: None,
                    },
                )
                .unwrap();
            assert_eq!(win_snap.domain, CaptureDomain::AppCanvas);
            assert_eq!((win_snap.width, win_snap.height), (16, 12));
            assert_eq!(svc.active_preview_count(), 2);
            // Leave both active previews on Drop -> P1-4 Drop must delete both temp files!
        }

        assert_eq!(std::fs::read_dir(&tmp_dir).unwrap().count(), 0);
        let _ = std::fs::remove_dir_all(&root);
    }
}
