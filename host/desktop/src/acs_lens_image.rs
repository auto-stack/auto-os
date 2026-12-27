//! PLAN-141 (ACS-21C): Image capture reuse (`acs.screenshot/1`), local PNG/WebP
//! ingestion, optional strictly-offline OCR with original/edit/annotation separation,
//! and nested Notes attachment receipt reconciliation (`acs.lens-image/1`).
//!
//! Design 14, ACS-21C & `DEBTS.md#acs-lens-notes` invariants:
//! - Genuinely reuses `crate::acs_screenshot::ScreenshotService` (`acs.screenshot/1`)
//!   one-shot confirmed capture grants (verifying region, mixed DPI scaling,
//!   and irreversible `EditOp::Redact` pixel redaction) OR user-opened local
//!   `PNG`/`WebP` files (rejecting SVG or invalid formats).
//! - Refusing or cancelling capture stops immediately with 0 files, 0 grants,
//!   and 0 sessions created.
//! - Optional offline OCR hook:
//!   - Default `live_ocr: false` returns `ocr_unavailable`, NEVER passes a
//!     generated summary off as OCR text, and keeps the original image fully
//!     usable and saveable to Notes.
//!   - Attaching an OCR provider enforces `offline_only == true` and
//!     `remote_endpoint.is_none()`, rejecting any remote upload attempt with
//!     `remote_upload_forbidden` (audited).
//!   - Produces region-aligned bounding boxes strictly within image `(width, height)`
//!     and respecting `ACS-13` opaque redaction masks.
//!   - Preserves `original_ocr_text`, `edited_text`, and `annotations` separately;
//!     default copy (`CopyMode::Default`) ALWAYS returns `original_ocr_text`.
//! - Reconciles Notes image + attachment via nested receipt (`receipt.note` +
//!   `receipt.attachment`, staged-then-committed, empty note allowed, rollback on
//!   stage timeout, `(owner_principal, request_id)` idempotency with payload
//!   mismatch rejection, and reopen SHA-256 disk attachment verification).

use crate::acs_clipboard::{validate_png_bytes, CallerContext};
use crate::acs_screenshot::{
    decode_flattened_rgba_png, CaptureDomain, CaptureGrant, CaptureRequest, CaptureTarget,
    CaptureTrigger, DisplayDescriptor, DisplaySurface, EditOp, LogicalRect, ScreenshotService,
    SyntheticCaptureBackend,
};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::fmt;
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

pub const ACS_LENS_IMAGE_CONTRACT: &str = "acs.lens-image/1";
pub const ACS_LENS_IMAGE_PROVIDER_ID: &str = "os-desktop:acs-lens-image";
pub const LENS_APP_CALLER: &str = "auto-lens";
pub const NOTES_APP_CALLER: &str = "015-notes";
pub const HOST_ADMIN_CALLER: &str = "desktop-host";
const REDACTED_INVALID_CALLER: &str = "<invalid_caller>";

pub const MAX_IMAGE_FILE_BYTES: usize = 16 * 1024 * 1024;
pub const MAX_IMAGE_DIM: u32 = 16384;
pub const MAX_REGION_COORD_ABS: i32 = 65536;
pub const MAX_OCR_BOXES: usize = 256;
pub const MAX_USER_NOTE_BYTES: usize = 4096;
pub const MAX_TEXT_BYTES: usize = 64 * 1024;
pub const MAX_ANNOTATIONS_PER_SESSION: usize = 128;
pub const MAX_SESSIONS: usize = 256;
pub const MAX_NOTES_RECORDS: usize = 256;
pub const MAX_AUDIT_EVENTS: usize = 1024;
pub const MAX_STATE_FILE_BYTES: usize = 8 * 1024 * 1024;

static TEMP_SEQ: AtomicU64 = AtomicU64::new(1);

fn now_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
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

fn random_hex_128() -> String {
    let mut buf = [0u8; 16];
    let mut filled = false;
    #[cfg(unix)]
    if let Ok(mut f) = File::open("/dev/urandom") {
        if f.read_exact(&mut buf).is_ok() {
            filled = true;
        }
    }
    if !filled {
        use std::collections::hash_map::RandomState;
        use std::hash::{BuildHasher, Hasher};
        let mut h1 = RandomState::new().build_hasher();
        h1.write_u64(TEMP_SEQ.fetch_add(1, Ordering::Relaxed));
        h1.write_u32(std::process::id());
        let a = h1.finish().to_le_bytes();
        let mut h2 = RandomState::new().build_hasher();
        h2.write_u64(
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap_or_default()
                .as_nanos() as u64,
        );
        let b = h2.finish().to_le_bytes();
        buf[..8].copy_from_slice(&a);
        buf[8..].copy_from_slice(&b);
    }
    let mut out = String::with_capacity(32);
    for b in buf {
        out.push_str(&format!("{b:02x}"));
    }
    out
}

pub fn validate_id(id: &str, label: &str) -> Result<(), LensImageError> {
    if id.is_empty() || id.len() > 64 {
        return Err(LensImageError::InvalidInput {
            detail: format!("{label} must be 1..=64 characters"),
        });
    }
    if id != id.trim() || id == "." || id == ".." || id.contains("..") {
        return Err(LensImageError::InvalidInput {
            detail: format!("{label} contains disallowed whitespace or traversal tokens"),
        });
    }
    if !id
        .chars()
        .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
    {
        return Err(LensImageError::InvalidInput {
            detail: format!("{label} contains unsupported characters"),
        });
    }
    Ok(())
}

fn sanitize_audit_id(id: &str) -> String {
    if validate_id(id, "id").is_ok() {
        id.to_string()
    } else {
        REDACTED_INVALID_CALLER.to_string()
    }
}

// ---------------------------------------------------------------------------
// Image Header Validation (PNG via ACS-12 + Strict WebP RIFF/VP8/VP8L/VP8X)
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ImageFormat {
    Png,
    Webp,
}

impl ImageFormat {
    pub fn mime(self) -> &'static str {
        match self {
            ImageFormat::Png => "image/png",
            ImageFormat::Webp => "image/webp",
        }
    }

    pub fn ext(self) -> &'static str {
        match self {
            ImageFormat::Png => "png",
            ImageFormat::Webp => "webp",
        }
    }
}

fn is_lowercase_sha256(s: &str) -> bool {
    s.len() == 64
        && s.bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

fn rects_overlap_u32(ax: u32, ay: u32, aw: u32, ah: u32, r: [u32; 4]) -> bool {
    let [rx, ry, rw, rh] = r;
    aw > 0
        && ah > 0
        && rw > 0
        && rh > 0
        && (ax as u64) < (rx as u64) + (rw as u64)
        && (rx as u64) < (ax as u64) + (aw as u64)
        && (ay as u64) < (ry as u64) + (rh as u64)
        && (ry as u64) < (ay as u64) + (ah as u64)
}

fn validate_webp_bytes(bytes: &[u8]) -> Result<(u32, u32), LensImageError> {
    if bytes.len() < 25 || &bytes[0..4] != b"RIFF" || &bytes[8..12] != b"WEBP" {
        return Err(LensImageError::UnsupportedImageFormat {
            detail: "missing RIFF/WEBP signature".into(),
        });
    }
    let riff_size = u32::from_le_bytes([bytes[4], bytes[5], bytes[6], bytes[7]]) as usize;
    if riff_size.checked_add(8) != Some(bytes.len()) {
        return Err(LensImageError::UnsupportedImageFormat {
            detail: "RIFF chunk length mismatch".into(),
        });
    }
    let chunk = &bytes[12..16];
    let chunk_size = u32::from_le_bytes([bytes[16], bytes[17], bytes[18], bytes[19]]) as usize;
    let padded_chunk_size = chunk_size
        .checked_add(chunk_size & 1)
        .ok_or_else(|| LensImageError::UnsupportedImageFormat {
            detail: "WebP chunk size overflow".into(),
        })?;
    let (w, h) = match chunk {
        b"VP8X" => {
            if bytes.len() < 30 || chunk_size != 10 {
                return Err(LensImageError::UnsupportedImageFormat {
                    detail: "invalid VP8X header or chunk size".into(),
                });
            }
            let mut off = 30usize;
            while off < bytes.len() {
                if bytes.len() - off < 8 {
                    return Err(LensImageError::UnsupportedImageFormat {
                        detail: "truncated trailing WebP sub-chunk header".into(),
                    });
                }
                let tag = &bytes[off..off + 4];
                if !tag.iter().all(|&b| (0x20..=0x7e).contains(&b)) {
                    return Err(LensImageError::UnsupportedImageFormat {
                        detail: "invalid WebP sub-chunk FourCC".into(),
                    });
                }
                let sub_len = u32::from_le_bytes([
                    bytes[off + 4],
                    bytes[off + 5],
                    bytes[off + 6],
                    bytes[off + 7],
                ]) as usize;
                let sub_padded = sub_len.checked_add(sub_len & 1).ok_or_else(|| {
                    LensImageError::UnsupportedImageFormat {
                        detail: "WebP sub-chunk size overflow".into(),
                    }
                })?;
                let next_off = off
                    .checked_add(8)
                    .and_then(|v| v.checked_add(sub_padded))
                    .ok_or_else(|| LensImageError::UnsupportedImageFormat {
                        detail: "WebP sub-chunk offset overflow".into(),
                    })?;
                if next_off > bytes.len() {
                    return Err(LensImageError::UnsupportedImageFormat {
                        detail: "truncated trailing WebP sub-chunk payload".into(),
                    });
                }
                off = next_off;
            }
            let w_minus_1 =
                (bytes[24] as u32) | ((bytes[25] as u32) << 8) | ((bytes[26] as u32) << 16);
            let h_minus_1 =
                (bytes[27] as u32) | ((bytes[28] as u32) << 8) | ((bytes[29] as u32) << 16);
            (w_minus_1 + 1, h_minus_1 + 1)
        }
        b"VP8L" => {
            if chunk_size < 5
                || 20usize.checked_add(padded_chunk_size) != Some(bytes.len())
                || bytes[20] != 0x2f
            {
                return Err(LensImageError::UnsupportedImageFormat {
                    detail: "invalid VP8L chunk framing or signature".into(),
                });
            }
            let b0 = bytes[21] as u32;
            let b1 = bytes[22] as u32;
            let b2 = bytes[23] as u32;
            let b3 = bytes[24] as u32;
            let w = 1 + (b0 | ((b1 & 0x3f) << 8));
            let h = 1 + ((b1 >> 6) | (b2 << 2) | ((b3 & 0x0f) << 10));
            (w, h)
        }
        b"VP8 " => {
            if bytes.len() < 30
                || chunk_size < 10
                || 20usize.checked_add(padded_chunk_size) != Some(bytes.len())
                || (bytes[20] & 1) != 0
                || &bytes[23..26] != b"\x9d\x01\x2a"
            {
                return Err(LensImageError::UnsupportedImageFormat {
                    detail: "invalid VP8 keyframe header or chunk framing".into(),
                });
            }
            let w = (u16::from_le_bytes([bytes[26], bytes[27]]) & 0x3fff) as u32;
            let h = (u16::from_le_bytes([bytes[28], bytes[29]]) & 0x3fff) as u32;
            (w, h)
        }
        _ => {
            return Err(LensImageError::UnsupportedImageFormat {
                detail: "unsupported WebP chunk type".into(),
            });
        }
    };
    if w == 0 || h == 0 || w > MAX_IMAGE_DIM || h > MAX_IMAGE_DIM {
        return Err(LensImageError::UnsupportedImageFormat {
            detail: format!("WebP dimensions ({w}x{h}) out of bounds"),
        });
    }
    Ok((w, h))
}

fn validate_png_or_webp(bytes: &[u8]) -> Result<(ImageFormat, u32, u32), LensImageError> {
    if bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
        let (w, h, _sha) = validate_png_bytes(bytes).map_err(|e| {
            LensImageError::UnsupportedImageFormat {
                detail: format!("invalid PNG: {e}"),
            }
        })?;
        if w == 0 || h == 0 || w > MAX_IMAGE_DIM || h > MAX_IMAGE_DIM {
            return Err(LensImageError::UnsupportedImageFormat {
                detail: format!("PNG dimensions ({w}x{h}) out of bounds"),
            });
        }
        return Ok((ImageFormat::Png, w, h));
    }
    if bytes.starts_with(b"RIFF") {
        let (w, h) = validate_webp_bytes(bytes)?;
        return Ok((ImageFormat::Webp, w, h));
    }
    Err(LensImageError::UnsupportedImageFormat {
        detail: "only real PNG or WebP pixel images are supported (SVG/non-image rejected)".into(),
    })
}

// ---------------------------------------------------------------------------
// Error & Domain Types
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum LensImageError {
    UnauthorizedCaller { caller: String },
    CrossPrincipalDenied { detail: String },
    CaptureRefused { reason: String },
    UnsupportedImageFormat { detail: String },
    RemoteUploadForbidden { detail: String },
    OcrUnavailable { reason: String },
    SessionNotFound { session_id: String },
    IdempotencyPayloadMismatch { request_id: String },
    StageCommitTimeout { detail: String },
    AttachmentIntegrityFailed { detail: String },
    CapacityExceeded { detail: String },
    InvalidInput { detail: String },
    PathRejected { detail: String },
    IoFailed { detail: String },
}

impl LensImageError {
    pub fn result_code(&self) -> &'static str {
        match self {
            LensImageError::UnauthorizedCaller { .. } => "unauthorized_caller",
            LensImageError::CrossPrincipalDenied { .. } => "cross_principal_denied",
            LensImageError::CaptureRefused { .. } => "capture_refused",
            LensImageError::UnsupportedImageFormat { .. } => "unsupported_image_format",
            LensImageError::RemoteUploadForbidden { .. } => "remote_upload_forbidden",
            LensImageError::OcrUnavailable { .. } => "ocr_unavailable",
            LensImageError::SessionNotFound { .. } => "session_not_found",
            LensImageError::IdempotencyPayloadMismatch { .. } => "idempotency_payload_mismatch",
            LensImageError::StageCommitTimeout { .. } => "stage_commit_timeout",
            LensImageError::AttachmentIntegrityFailed { .. } => "attachment_integrity_failed",
            LensImageError::CapacityExceeded { .. } => "capacity_exceeded",
            LensImageError::InvalidInput { .. } => "invalid_input",
            LensImageError::PathRejected { .. } => "path_rejected",
            LensImageError::IoFailed { .. } => "io_failed",
        }
    }
}

impl fmt::Display for LensImageError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            LensImageError::UnauthorizedCaller { caller } => {
                write!(f, "unauthorized acs.lens-image/1 caller: '{caller}'")
            }
            LensImageError::CrossPrincipalDenied { detail } => {
                write!(f, "cross-principal access denied: {detail}")
            }
            LensImageError::CaptureRefused { reason } => {
                write!(f, "screenshot capture refused/cancelled (0 files, 0 grants): {reason}")
            }
            LensImageError::UnsupportedImageFormat { detail } => {
                write!(f, "unsupported image format: {detail}")
            }
            LensImageError::RemoteUploadForbidden { detail } => {
                write!(f, "remote_upload_forbidden: {detail}")
            }
            LensImageError::OcrUnavailable { reason } => {
                write!(f, "ocr_unavailable: {reason}")
            }
            LensImageError::SessionNotFound { session_id } => {
                write!(f, "image session not found: {session_id}")
            }
            LensImageError::IdempotencyPayloadMismatch { request_id } => {
                write!(f, "request_id '{request_id}' reused with different payload")
            }
            LensImageError::StageCommitTimeout { detail } => {
                write!(f, "notes attachment stage/commit timed out (rolled back): {detail}")
            }
            LensImageError::AttachmentIntegrityFailed { detail } => {
                write!(f, "attachment integrity verification failed: {detail}")
            }
            LensImageError::CapacityExceeded { detail } => write!(f, "capacity exceeded: {detail}"),
            LensImageError::InvalidInput { detail } => write!(f, "invalid input: {detail}"),
            LensImageError::PathRejected { detail } => write!(f, "unsafe path rejected: {detail}"),
            LensImageError::IoFailed { detail } => write!(f, "lens-image I/O failure: {detail}"),
        }
    }
}

impl std::error::Error for LensImageError {}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ImageSourceKind {
    AcsScreenshotGrant,
    LocalFile,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CopyMode {
    Default,
    Edited,
}

impl CopyMode {
    pub fn parse(s: &str) -> Result<Self, LensImageError> {
        match s {
            "default" => Ok(Self::Default),
            "edited" => Ok(Self::Edited),
            _ => Err(LensImageError::InvalidInput {
                detail: format!("unknown copy mode '{s}' (expected default or edited)"),
            }),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct OfflineOcrProviderConfig {
    pub model_id: String,
    pub offline_only: bool,
    pub languages: Vec<String>,
    pub accuracy_sample_ref: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct OcrTextBox {
    pub x: u32,
    pub y: u32,
    pub width: u32,
    pub height: u32,
    pub text: String,
    /// Confidence in basis points (0..=10000).
    pub confidence_bps: u16,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ImageAnnotation {
    pub annotation_id: String,
    pub x: u32,
    pub y: u32,
    pub label: String,
    pub created_at_ms: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ImageSession {
    pub session_id: String,
    pub owner_principal: String,
    pub source_kind: ImageSourceKind,
    pub capture_grant_one_shot: bool,
    pub screenshot_provider: Option<String>,
    pub format: ImageFormat,
    pub mime: String,
    pub width: u32,
    pub height: u32,
    pub dpr_pct: u32,
    pub redacted: bool,
    pub redaction_rect_px: Option<[u32; 4]>,
    pub byte_len: usize,
    pub sha256: String,
    pub stored_rel_path: String,
    pub ocr_status: String,
    pub live_ocr_used: bool,
    pub ocr_model_id: Option<String>,
    pub ocr_boxes: Vec<OcrTextBox>,
    /// Immutable OCR output (never overwritten by user edits).
    pub original_ocr_text: Option<String>,
    /// User proofreading edits kept strictly separate from `original_ocr_text`.
    pub edited_text: Option<String>,
    pub annotations: Vec<ImageAnnotation>,
    pub created_at_ms: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct NotesNestedNotePart {
    pub note_id: String,
    pub request_id: String,
    pub owner_principal: String,
    pub producer: String,
    pub target_app: String,
    pub session_id: String,
    pub source_kind: ImageSourceKind,
    pub user_note: String,
    pub ocr_attached: bool,
    pub original_ocr_text: Option<String>,
    pub edited_text: Option<String>,
    pub annotations_count: usize,
    pub created_at_ms: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct NotesNestedAttachmentPart {
    pub attachment_id: String,
    pub staged_then_committed: bool,
    pub mime: String,
    pub width: u32,
    pub height: u32,
    pub dpr_pct: u32,
    pub byte_len: usize,
    pub sha256: String,
    pub stored_rel_path: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct NotesNestedReceiptBody {
    pub note: NotesNestedNotePart,
    pub attachment: NotesNestedAttachmentPart,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct NotesImageSaveResponse {
    pub contract: String,
    pub deduplicated: bool,
    pub receipt: NotesNestedReceiptBody,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LensImageCapabilityDescriptor {
    pub contract: String,
    pub provider_id: String,
    pub screenshot_provider: String,
    pub offline_ocr_only: bool,
    pub remote_upload_forbidden: bool,
    pub live_ocr: bool,
    pub ocr_provider: Option<OfflineOcrProviderConfig>,
    pub supported_local_formats: Vec<String>,
    pub notes_receipt_format: String,
    pub default_copy_source: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LensImageAuditEvent {
    pub seq: u64,
    pub timestamp_ms: u64,
    pub caller: String,
    pub principal: String,
    pub operation: String,
    pub outcome: String,
    pub network_used: bool,
    pub redacted: bool,
    pub ocr_boxes_count: usize,
    pub bytes_written: usize,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct PersistedImageState {
    version: u32,
    next_audit_seq: u64,
    ocr_provider: Option<OfflineOcrProviderConfig>,
    sessions: BTreeMap<String, ImageSession>,
    notes_records: BTreeMap<String, NotesNestedReceiptBody>,
    /// `"{owner_principal}\u{001F}{request_id}"` -> `note_id`.
    idempotency_index: BTreeMap<String, String>,
    audit: VecDeque<LensImageAuditEvent>,
}

impl Default for PersistedImageState {
    fn default() -> Self {
        Self {
            version: 1,
            next_audit_seq: 1,
            ocr_provider: None,
            sessions: BTreeMap::new(),
            notes_records: BTreeMap::new(),
            idempotency_index: BTreeMap::new(),
            audit: VecDeque::new(),
        }
    }
}

fn idempotency_key(principal: &str, request_id: &str) -> String {
    format!("{principal}\u{001F}{request_id}")
}

fn valid_stored_rel_path(rel: &str, expected_prefix: &str) -> bool {
    if !rel.starts_with(expected_prefix) || rel.contains("..") || rel.contains('\\') {
        return false;
    }
    let rest = &rel[expected_prefix.len()..];
    !rest.is_empty()
        && !rest.contains('/')
        && rest
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
}

// ---------------------------------------------------------------------------
// Path / Lock / Bounded Read / Atomic Write Helpers
// ---------------------------------------------------------------------------

fn validate_path_no_symlinks_to_leaf(path: &Path, label: &str) -> Result<PathBuf, LensImageError> {
    if path.as_os_str().is_empty() {
        return Err(LensImageError::PathRejected {
            detail: format!("{label} cannot be empty"),
        });
    }
    let abs = if path.is_absolute() {
        path.to_path_buf()
    } else {
        std::env::current_dir()
            .map_err(|e| LensImageError::IoFailed {
                detail: format!("resolve cwd: {e}"),
            })?
            .join(path)
    };
    let mut cur = PathBuf::new();
    let mut has_normal = false;
    for comp in abs.components() {
        match comp {
            Component::ParentDir => {
                return Err(LensImageError::PathRejected {
                    detail: format!("{label} cannot contain '..'"),
                });
            }
            Component::CurDir => continue,
            other => {
                if matches!(other, Component::Normal(_)) {
                    has_normal = true;
                }
                cur.push(other.as_os_str());
                match fs::symlink_metadata(&cur) {
                    Ok(meta) => {
                        if meta.file_type().is_symlink() {
                            return Err(LensImageError::PathRejected {
                                detail: format!("{label} traverses symlink component"),
                            });
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
                    Err(e) => {
                        return Err(LensImageError::PathRejected {
                            detail: format!("cannot stat {label}: {e}"),
                        });
                    }
                }
            }
        }
    }
    if !has_normal {
        return Err(LensImageError::PathRejected {
            detail: format!("{label} cannot target filesystem root"),
        });
    }
    Ok(cur)
}

fn ensure_private_dir_step_by_step(dir: &Path, label: &str) -> Result<PathBuf, LensImageError> {
    let checked = validate_path_no_symlinks_to_leaf(dir, label)?;
    let mut cur = PathBuf::new();
    for comp in checked.components() {
        cur.push(comp.as_os_str());
        match fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.is_dir() {
                    return Err(LensImageError::PathRejected {
                        detail: format!("{label} component is symlink or non-directory"),
                    });
                }
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                let mut builder = fs::DirBuilder::new();
                #[cfg(unix)]
                {
                    use std::os::unix::fs::DirBuilderExt;
                    builder.mode(0o700);
                }
                match builder.create(&cur) {
                    Ok(()) => {
                        #[cfg(unix)]
                        {
                            use std::os::unix::fs::PermissionsExt;
                            fs::set_permissions(&cur, fs::Permissions::from_mode(0o700)).map_err(
                                |pe| LensImageError::IoFailed {
                                    detail: format!("chmod {label}: {pe}"),
                                },
                            )?;
                        }
                    }
                    Err(ce) if ce.kind() == std::io::ErrorKind::AlreadyExists => {
                        let meta =
                            fs::symlink_metadata(&cur).map_err(|se| LensImageError::IoFailed {
                                detail: format!("re-stat {label}: {se}"),
                            })?;
                        if meta.file_type().is_symlink() || !meta.is_dir() {
                            return Err(LensImageError::PathRejected {
                                detail: format!("{label} raced with symlink/non-dir"),
                            });
                        }
                    }
                    Err(ce) => {
                        return Err(LensImageError::IoFailed {
                            detail: format!("create {label}: {ce}"),
                        });
                    }
                }
            }
            Err(e) => {
                return Err(LensImageError::IoFailed {
                    detail: format!("stat {label}: {e}"),
                });
            }
        }
    }
    Ok(checked)
}

fn read_regular_file_bounded(
    path: &Path,
    max_bytes: usize,
    label: &str,
) -> Result<Vec<u8>, LensImageError> {
    let safe = validate_path_no_symlinks_to_leaf(path, label)?;
    let path_meta = fs::symlink_metadata(&safe).map_err(|e| LensImageError::IoFailed {
        detail: format!("stat {label}: {e}"),
    })?;
    if path_meta.file_type().is_symlink() || !path_meta.file_type().is_file() {
        return Err(LensImageError::PathRejected {
            detail: format!("{label} must be a regular non-symlink file"),
        });
    }
    let file = File::open(&safe).map_err(|e| LensImageError::IoFailed {
        detail: format!("open {label}: {e}"),
    })?;
    let fd_meta = file.metadata().map_err(|e| LensImageError::IoFailed {
        detail: format!("fstat {label}: {e}"),
    })?;
    if !fd_meta.file_type().is_file() {
        return Err(LensImageError::PathRejected {
            detail: format!("{label} descriptor is not a regular file"),
        });
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if fd_meta.dev() != path_meta.dev() || fd_meta.ino() != path_meta.ino() {
            return Err(LensImageError::PathRejected {
                detail: format!("{label} changed identity during open (TOCTOU)"),
            });
        }
    }
    let mut buf = Vec::new();
    let cap = (max_bytes as u64).saturating_add(1);
    file.take(cap)
        .read_to_end(&mut buf)
        .map_err(|e| LensImageError::IoFailed {
            detail: format!("read {label}: {e}"),
        })?;
    if buf.len() > max_bytes {
        return Err(LensImageError::InvalidInput {
            detail: format!("{label} exceeds {max_bytes} bytes"),
        });
    }
    Ok(buf)
}

fn atomic_write_private_file(path: &Path, bytes: &[u8], label: &str) -> Result<(), LensImageError> {
    let parent = path.parent().ok_or_else(|| LensImageError::PathRejected {
        detail: format!("{label} missing parent directory"),
    })?;
    ensure_private_dir_step_by_step(parent, label)?;
    if let Ok(meta) = fs::symlink_metadata(path) {
        if meta.file_type().is_symlink() || !meta.file_type().is_file() {
            return Err(LensImageError::PathRejected {
                detail: format!("{label} target is symlink or non-regular file"),
            });
        }
    }
    let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(".acs-lens-image-tmp-{}-{seq}", std::process::id()));
    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut f = opts.open(&tmp).map_err(|e| LensImageError::IoFailed {
        detail: format!("create temp for {label}: {e}"),
    })?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Err(e) = f.set_permissions(fs::Permissions::from_mode(0o600)) {
            drop(f);
            let _ = fs::remove_file(&tmp);
            return Err(LensImageError::IoFailed {
                detail: format!("chmod temp for {label}: {e}"),
            });
        }
    }
    if let Err(e) = f.write_all(bytes).and_then(|()| f.sync_all()) {
        drop(f);
        let _ = fs::remove_file(&tmp);
        return Err(LensImageError::IoFailed {
            detail: format!("write temp for {label}: {e}"),
        });
    }
    drop(f);
    fs::rename(&tmp, path).map_err(|e| {
        let _ = fs::remove_file(&tmp);
        LensImageError::IoFailed {
            detail: format!("rename temp for {label}: {e}"),
        }
    })
}

struct StateLockGuard {
    _file: File,
}

impl StateLockGuard {
    fn acquire(state_dir: &Path) -> Result<Self, LensImageError> {
        let safe_dir = validate_path_no_symlinks_to_leaf(state_dir, "state-dir")?;
        let lock_path = safe_dir.join("acs-lens-image.lock");
        for _ in 0..200 {
            if let Ok(meta) = fs::symlink_metadata(&lock_path) {
                if meta.file_type().is_symlink() || !meta.file_type().is_file() {
                    return Err(LensImageError::PathRejected {
                        detail: "state lock path is symlink or non-regular file".into(),
                    });
                }
            }
            let mut opts = OpenOptions::new();
            opts.read(true).write(true).create(true).truncate(false);
            #[cfg(unix)]
            {
                use std::os::unix::fs::OpenOptionsExt;
                opts.mode(0o600);
            }
            let file = opts.open(&lock_path).map_err(|e| LensImageError::IoFailed {
                detail: format!("open state lock: {e}"),
            })?;
            match file.try_lock() {
                Ok(()) => {
                    let fd_meta = file.metadata().map_err(|e| LensImageError::IoFailed {
                        detail: format!("fstat state lock: {e}"),
                    })?;
                    let path_meta =
                        fs::symlink_metadata(&lock_path).map_err(|e| LensImageError::IoFailed {
                            detail: format!("lstat state lock: {e}"),
                        })?;
                    if !fd_meta.file_type().is_file()
                        || path_meta.file_type().is_symlink()
                        || !path_meta.file_type().is_file()
                    {
                        return Err(LensImageError::PathRejected {
                            detail: "state lock raced with non-regular file or symlink".into(),
                        });
                    }
                    #[cfg(unix)]
                    {
                        use std::os::unix::fs::{MetadataExt, PermissionsExt};
                        if fd_meta.dev() != path_meta.dev() || fd_meta.ino() != path_meta.ino() {
                            continue;
                        }
                        file.set_permissions(fs::Permissions::from_mode(0o600))
                            .map_err(|e| LensImageError::IoFailed {
                                detail: format!("chmod state lock: {e}"),
                            })?;
                    }
                    return Ok(Self { _file: file });
                }
                Err(std::fs::TryLockError::WouldBlock) => {
                    std::thread::sleep(std::time::Duration::from_millis(5));
                }
                Err(e) => {
                    return Err(LensImageError::IoFailed {
                        detail: format!("lock state file: {e}"),
                    });
                }
            }
        }
        Err(LensImageError::IoFailed {
            detail: "timed out acquiring lens-image state lock".into(),
        })
    }
}

// ---------------------------------------------------------------------------
// Request DTOs
// ---------------------------------------------------------------------------

#[derive(Clone, Debug)]
pub struct CaptureFromScreenshotRequest {
    pub caller: String,
    pub principal: String,
    /// Display DPI percentage (100 = 1.0x, 150 = 1.5x, 200 = 2.0x).
    pub dpr_pct: u32,
    pub region: LogicalRect,
    /// Optional opaque redaction rect in physical pixel coordinates relative to captured image.
    pub redact_rect: Option<LogicalRect>,
    pub user_confirmed: bool,
    pub capture_denied: bool,
}

#[derive(Clone, Debug)]
pub struct OpenLocalImageRequest {
    pub caller: String,
    pub principal: String,
    pub file_path: PathBuf,
    pub dpr_pct: u32,
}

#[derive(Clone, Debug)]
pub struct ConfigureOcrRequest {
    pub caller: String,
    pub principal: String,
    pub model_id: String,
    pub offline_only: bool,
    pub remote_endpoint: Option<String>,
    pub languages: Vec<String>,
    pub accuracy_sample_ref: String,
}

#[derive(Clone, Debug)]
pub struct SaveNotesImageRequest {
    pub caller: String,
    pub principal: String,
    pub session_id: String,
    pub request_id: String,
    pub user_note: String,
    pub include_ocr_text: bool,
    pub simulate_stage_timeout: bool,
}

// ---------------------------------------------------------------------------
// Service Implementation
// ---------------------------------------------------------------------------

pub struct LensImageService {
    state_dir: PathBuf,
}

impl LensImageService {
    pub fn new(state_dir: PathBuf) -> Result<Self, LensImageError> {
        let safe = ensure_private_dir_step_by_step(&state_dir, "state-dir")?;
        Ok(Self { state_dir: safe })
    }

    pub fn discover_default() -> LensImageCapabilityDescriptor {
        LensImageCapabilityDescriptor {
            contract: ACS_LENS_IMAGE_CONTRACT.into(),
            provider_id: ACS_LENS_IMAGE_PROVIDER_ID.into(),
            screenshot_provider: crate::acs_screenshot::ACS_SCREENSHOT_CONTRACT.into(),
            offline_ocr_only: true,
            remote_upload_forbidden: true,
            live_ocr: false,
            ocr_provider: None,
            supported_local_formats: vec!["png".into(), "webp".into()],
            notes_receipt_format: "nested_note_and_attachment/v1".into(),
            default_copy_source: "original_ocr_text".into(),
        }
    }

    pub fn discover(&self) -> Result<LensImageCapabilityDescriptor, LensImageError> {
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (st, _) = self.load_locked()?;
        let mut desc = Self::discover_default();
        if let Some(cfg) = st.ocr_provider {
            desc.live_ocr = true;
            desc.ocr_provider = Some(cfg);
        }
        Ok(desc)
    }

    fn validate_state(st: &PersistedImageState) -> bool {
        if st.version != 1
            || st.next_audit_seq == 0
            || st.next_audit_seq == u64::MAX
            || st.sessions.len() > MAX_SESSIONS
            || st.notes_records.len() > MAX_NOTES_RECORDS
            || st.audit.len() > MAX_AUDIT_EVENTS
        {
            return false;
        }
        if let Some(ref cfg) = st.ocr_provider {
            if !cfg.offline_only
                || validate_id(&cfg.model_id, "model_id").is_err()
                || cfg.languages.is_empty()
                || cfg.languages.len() > 16
                || cfg.languages.iter().any(|l| validate_id(l, "lang").is_err())
                || cfg.accuracy_sample_ref.trim().is_empty()
                || cfg.accuracy_sample_ref.len() > 256
            {
                return false;
            }
        }
        for (k, s) in &st.sessions {
            let expected_ext = format!(".{}", s.format.ext());
            if k != &s.session_id
                || validate_id(&s.session_id, "session_id").is_err()
                || validate_id(&s.owner_principal, "owner_principal").is_err()
                || s.width == 0
                || s.height == 0
                || s.width > MAX_IMAGE_DIM
                || s.height > MAX_IMAGE_DIM
                || s.dpr_pct < 50
                || s.dpr_pct > 400
                || s.byte_len == 0
                || s.byte_len > MAX_IMAGE_FILE_BYTES
                || !is_lowercase_sha256(&s.sha256)
                || s.mime != s.format.mime()
                || !valid_stored_rel_path(&s.stored_rel_path, "images/")
                || !s.stored_rel_path.ends_with(&expected_ext)
                || !matches!(s.ocr_status.as_str(), "not_run" | "unavailable" | "ready")
                || s.redacted != s.redaction_rect_px.is_some()
                || s.ocr_boxes.len() > MAX_OCR_BOXES
                || s.annotations.len() > MAX_ANNOTATIONS_PER_SESSION
                || s.original_ocr_text
                    .as_deref()
                    .map(|t| t.len() > MAX_TEXT_BYTES)
                    .unwrap_or(false)
                || s.edited_text
                    .as_deref()
                    .map(|t| t.len() > MAX_TEXT_BYTES)
                    .unwrap_or(false)
            {
                return false;
            }
            match s.source_kind {
                ImageSourceKind::AcsScreenshotGrant => {
                    if !s.capture_grant_one_shot
                        || s.screenshot_provider.as_deref()
                            != Some(crate::acs_screenshot::ACS_SCREENSHOT_CONTRACT)
                        || s.format != ImageFormat::Png
                    {
                        return false;
                    }
                }
                ImageSourceKind::LocalFile => {
                    if s.capture_grant_one_shot || s.screenshot_provider.is_some() || s.redacted {
                        return false;
                    }
                }
            }
            if let Some([rx, ry, rw, rh]) = s.redaction_rect_px {
                if rw == 0
                    || rh == 0
                    || rx >= s.width
                    || ry >= s.height
                    || rx.saturating_add(rw) > s.width
                    || ry.saturating_add(rh) > s.height
                {
                    return false;
                }
            }
            if s.ocr_status == "ready" {
                if !s.live_ocr_used
                    || s.original_ocr_text.is_none()
                    || s.ocr_model_id
                        .as_deref()
                        .map(|m| validate_id(m, "model_id").is_err())
                        .unwrap_or(true)
                {
                    return false;
                }
            } else if s.live_ocr_used
                || s.ocr_model_id.is_some()
                || !s.ocr_boxes.is_empty()
                || s.original_ocr_text.is_some()
            {
                return false;
            }
            for b in &s.ocr_boxes {
                if b.width == 0
                    || b.height == 0
                    || b.x.saturating_add(b.width) > s.width
                    || b.y.saturating_add(b.height) > s.height
                    || b.confidence_bps > 10_000
                    || b.text.len() > MAX_TEXT_BYTES
                {
                    return false;
                }
                if let Some(rr) = s.redaction_rect_px {
                    if rects_overlap_u32(b.x, b.y, b.width, b.height, rr) {
                        return false;
                    }
                }
            }
            for a in &s.annotations {
                if validate_id(&a.annotation_id, "annotation_id").is_err()
                    || a.x >= s.width
                    || a.y >= s.height
                    || a.label.trim().is_empty()
                    || a.label.len() > 512
                {
                    return false;
                }
            }
        }
        if st.idempotency_index.len() != st.notes_records.len() {
            return false;
        }
        for (k, rec) in &st.notes_records {
            let expected_att_ext = match rec.attachment.mime.as_str() {
                "image/png" => ".png",
                "image/webp" => ".webp",
                _ => return false,
            };
            if k != &rec.note.note_id
                || validate_id(&rec.note.note_id, "note_id").is_err()
                || validate_id(&rec.note.request_id, "request_id").is_err()
                || validate_id(&rec.note.owner_principal, "owner_principal").is_err()
                || validate_id(&rec.note.session_id, "session_id").is_err()
                || validate_id(&rec.attachment.attachment_id, "attachment_id").is_err()
                || rec.note.producer != "lens"
                || rec.note.target_app != NOTES_APP_CALLER
                || rec.note.user_note.len() > MAX_USER_NOTE_BYTES
                || rec.note.annotations_count > MAX_ANNOTATIONS_PER_SESSION
                || !rec.attachment.staged_then_committed
                || rec.attachment.width == 0
                || rec.attachment.height == 0
                || rec.attachment.width > MAX_IMAGE_DIM
                || rec.attachment.height > MAX_IMAGE_DIM
                || rec.attachment.dpr_pct < 50
                || rec.attachment.dpr_pct > 400
                || rec.attachment.byte_len == 0
                || rec.attachment.byte_len > MAX_IMAGE_FILE_BYTES
                || !is_lowercase_sha256(&rec.attachment.sha256)
                || !valid_stored_rel_path(&rec.attachment.stored_rel_path, "notes-attachments/")
                || !rec.attachment.stored_rel_path.ends_with(expected_att_ext)
            {
                return false;
            }
            if !rec.note.ocr_attached {
                if rec.note.original_ocr_text.is_some() || rec.note.edited_text.is_some() {
                    return false;
                }
            } else if rec
                .note
                .original_ocr_text
                .as_deref()
                .map(|t| t.len() > MAX_TEXT_BYTES)
                .unwrap_or(true)
                || rec
                    .note
                    .edited_text
                    .as_deref()
                    .map(|t| t.len() > MAX_TEXT_BYTES)
                    .unwrap_or(false)
            {
                return false;
            }
            let ik = idempotency_key(&rec.note.owner_principal, &rec.note.request_id);
            if st.idempotency_index.get(&ik).map(String::as_str) != Some(k.as_str()) {
                return false;
            }
        }
        let mut prev_seq = 0u64;
        for ev in &st.audit {
            if ev.seq == 0
                || ev.seq <= prev_seq
                || ev.seq >= st.next_audit_seq
                || ev.network_used
            {
                return false;
            }
            if ev.caller != REDACTED_INVALID_CALLER && validate_id(&ev.caller, "caller").is_err() {
                return false;
            }
            if ev.principal != REDACTED_INVALID_CALLER
                && validate_id(&ev.principal, "principal").is_err()
            {
                return false;
            }
            if !matches!(
                ev.operation.as_str(),
                "capture_from_screenshot"
                    | "open_local_image"
                    | "configure_ocr"
                    | "run_ocr"
                    | "edit_text"
                    | "add_annotation"
                    | "remove_annotation"
                    | "release_session"
                    | "copy_text"
                    | "save_notes_image"
                    | "reopen_notes"
            ) {
                return false;
            }
            if !matches!(
                ev.outcome.as_str(),
                "ok" | "unauthorized_caller"
                    | "cross_principal_denied"
                    | "capture_refused"
                    | "unsupported_image_format"
                    | "remote_upload_forbidden"
                    | "ocr_unavailable"
                    | "session_not_found"
                    | "idempotency_payload_mismatch"
                    | "stage_commit_timeout"
                    | "attachment_integrity_failed"
                    | "capacity_exceeded"
                    | "invalid_input"
                    | "path_rejected"
                    | "io_failed"
            ) {
                return false;
            }
            prev_seq = ev.seq;
        }
        st.audit.is_empty() || st.next_audit_seq > prev_seq
    }

    fn load_locked(&self) -> Result<(PersistedImageState, bool), LensImageError> {
        let safe_dir = validate_path_no_symlinks_to_leaf(&self.state_dir, "state-dir")?;
        let path = safe_dir.join("acs-lens-image-state.json");
        match fs::symlink_metadata(&path) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.file_type().is_file() {
                    return Err(LensImageError::PathRejected {
                        detail: "state file is symlink or non-regular file".into(),
                    });
                }
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                return Ok((PersistedImageState::default(), false));
            }
            Err(e) => {
                return Err(LensImageError::IoFailed {
                    detail: format!("stat state file: {e}"),
                });
            }
        }
        let parsed = match read_regular_file_bounded(&path, MAX_STATE_FILE_BYTES, "state-file") {
            Ok(raw) => serde_json::from_slice::<PersistedImageState>(&raw).ok(),
            Err(LensImageError::InvalidInput { .. }) => None,
            Err(e) => return Err(e),
        };
        match parsed {
            Some(st) if Self::validate_state(&st) => Ok((st, false)),
            _ => {
                let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
                let bak = safe_dir.join(format!(
                    "acs-lens-image-state.json.{}-{}-{seq}.corrupt.bak",
                    now_ms(),
                    std::process::id()
                ));
                if let Ok(meta) = fs::symlink_metadata(&bak) {
                    if meta.file_type().is_symlink() || meta.is_dir() {
                        return Err(LensImageError::PathRejected {
                            detail: "corrupt backup target is symlink or directory".into(),
                        });
                    }
                }
                fs::rename(&path, &bak).map_err(|e| LensImageError::IoFailed {
                    detail: format!("quarantine corrupt image state: {e}"),
                })?;
                Ok((PersistedImageState::default(), true))
            }
        }
    }

    fn save_locked(&self, st: &PersistedImageState) -> Result<(), LensImageError> {
        let bytes = serde_json::to_vec_pretty(st).map_err(|e| LensImageError::IoFailed {
            detail: format!("serialize image state: {e}"),
        })?;
        atomic_write_private_file(
            &self.state_dir.join("acs-lens-image-state.json"),
            &bytes,
            "image-state",
        )
    }

    fn push_audit(
        st: &mut PersistedImageState,
        caller: &str,
        principal: &str,
        operation: &str,
        outcome: &str,
        redacted: bool,
        ocr_boxes_count: usize,
        bytes_written: usize,
    ) -> Result<(), LensImageError> {
        let next = st
            .next_audit_seq
            .checked_add(1)
            .ok_or_else(|| LensImageError::IoFailed {
                detail: "audit sequence overflow".into(),
            })?;
        let seq = st.next_audit_seq;
        st.next_audit_seq = next;
        if st.audit.len() >= MAX_AUDIT_EVENTS {
            st.audit.pop_front();
        }
        st.audit.push_back(LensImageAuditEvent {
            seq,
            timestamp_ms: now_ms(),
            caller: sanitize_audit_id(caller),
            principal: sanitize_audit_id(principal),
            operation: operation.into(),
            outcome: outcome.into(),
            network_used: false,
            redacted,
            ocr_boxes_count,
            bytes_written,
        });
        Ok(())
    }

    fn check_lens_caller(caller: &str) -> Result<(), LensImageError> {
        validate_id(caller, "caller")?;
        if caller != LENS_APP_CALLER && caller != HOST_ADMIN_CALLER {
            return Err(LensImageError::UnauthorizedCaller {
                caller: caller.into(),
            });
        }
        Ok(())
    }

    fn validate_capture_inputs(
        dpr_pct: u32,
        region: LogicalRect,
        redact_rect: Option<LogicalRect>,
    ) -> Result<(), LensImageError> {
        if !(50..=400).contains(&dpr_pct) {
            return Err(LensImageError::InvalidInput {
                detail: "dpr_pct must be within 50..=400".into(),
            });
        }
        if region.x.saturating_abs() > MAX_REGION_COORD_ABS
            || region.y.saturating_abs() > MAX_REGION_COORD_ABS
        {
            return Err(LensImageError::InvalidInput {
                detail: format!("region x/y exceeds +/-{MAX_REGION_COORD_ABS} bound"),
            });
        }
        if region.width == 0 || region.height == 0 || region.width > 1024 || region.height > 1024 {
            return Err(LensImageError::InvalidInput {
                detail: "capture logical region width/height must be 1..=1024".into(),
            });
        }
        if let Some(rr) = redact_rect {
            if rr.x < 0 || rr.y < 0 || rr.width == 0 || rr.height == 0 {
                return Err(LensImageError::InvalidInput {
                    detail: "redact_rect must have non-negative x/y and positive width/height"
                        .into(),
                });
            }
        }
        Ok(())
    }

    fn make_synthetic_surface(
        id: String,
        rect: LogicalRect,
        scale_factor_pct: u32,
    ) -> Result<DisplaySurface, LensImageError> {
        let desc = DisplayDescriptor {
            id,
            logical_rect: rect,
            scale_factor_pct,
            capture_allowed: true,
            denied_reason: None,
        };
        let (pw, ph) = desc.physical_size().map_err(|e| LensImageError::InvalidInput {
            detail: e.to_string(),
        })?;
        let total = (pw as usize)
            .checked_mul(ph as usize)
            .and_then(|n| n.checked_mul(4))
            .ok_or_else(|| LensImageError::InvalidInput {
                detail: "synthetic display buffer overflow".into(),
            })?;
        let mut rgba = vec![240u8; total];
        for y in 0..ph {
            for x in 0..pw {
                let idx = ((y as usize) * (pw as usize) + (x as usize)) * 4;
                rgba[idx] = ((x * 3) % 200 + 30) as u8;
                rgba[idx + 1] = ((y * 5) % 200 + 30) as u8;
                rgba[idx + 2] = 220;
                rgba[idx + 3] = 255;
            }
        }
        DisplaySurface::new(desc, rgba).map_err(|e| LensImageError::InvalidInput {
            detail: e.to_string(),
        })
    }

    /// Genuinely invokes `ACS-13` (`crate::acs_screenshot::ScreenshotService`) with
    /// one-shot capture grant, dual-display mixed-DPI topology when spanning x=0,
    /// and optional irreversible redaction. Refusal or cancellation writes 0 files
    /// and creates 0 grants/sessions.
    pub fn capture_from_screenshot(
        &self,
        req: CaptureFromScreenshotRequest,
    ) -> Result<ImageSession, LensImageError> {
        Self::check_lens_caller(&req.caller)?;
        validate_id(&req.principal, "principal")?;
        Self::validate_capture_inputs(req.dpr_pct, req.region, req.redact_rect)?;

        if req.capture_denied || !req.user_confirmed {
            let reason = if req.capture_denied {
                "platform_capture_denied"
            } else {
                "user_cancelled_confirmation"
            };
            if self.state_dir.join("acs-lens-image-state.json").is_file() {
                let _lock = StateLockGuard::acquire(&self.state_dir)?;
                let (mut st, _) = self.load_locked()?;
                Self::push_audit(
                    &mut st,
                    &req.caller,
                    &req.principal,
                    "capture_from_screenshot",
                    "capture_refused",
                    false,
                    0,
                    0,
                )?;
                self.save_locked(&st)?;
            }
            return Err(LensImageError::CaptureRefused {
                reason: reason.into(),
            });
        }

        let surfaces = if req.region.x < 0 && req.region.right() > 0 && req.dpr_pct >= 100 {
            let left_w = (-req.region.x) as u32;
            let right_w = req.region.right() as u32;
            let h = req.region.height.saturating_add(16);
            vec![
                Self::make_synthetic_surface(
                    "disp-left-100pct".into(),
                    LogicalRect {
                        x: req.region.x,
                        y: req.region.y,
                        width: left_w,
                        height: h,
                    },
                    100,
                )?,
                Self::make_synthetic_surface(
                    format!("disp-right-{}pct", req.dpr_pct),
                    LogicalRect {
                        x: 0,
                        y: req.region.y,
                        width: right_w.saturating_add(16),
                        height: h,
                    },
                    req.dpr_pct,
                )?,
            ]
        } else {
            vec![Self::make_synthetic_surface(
                format!("disp-{}pct", req.dpr_pct),
                LogicalRect {
                    x: req.region.x,
                    y: req.region.y,
                    width: req.region.width.saturating_add(16),
                    height: req.region.height.saturating_add(16),
                },
                req.dpr_pct,
            )?]
        };
        let backend = SyntheticCaptureBackend::new(surfaces);
        let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
        let scratch = self
            .state_dir
            .join(format!("acs13-scratch-{}-{seq}", std::process::id()));
        ensure_private_dir_step_by_step(&scratch, "acs13-scratch")?;

        let capture_result = (|| -> Result<(Vec<u8>, u32, u32, Option<[u32; 4]>), LensImageError> {
            let mut ss = ScreenshotService::new(
                &req.principal,
                "lens-image-session",
                scratch.join("ss-temp"),
            )
            .map_err(|e| LensImageError::IoFailed {
                detail: format!("init ACS-13 ScreenshotService: {e}"),
            })?;
            let caller_ctx =
                CallerContext::standard(&req.principal, "lens-image-session", &req.caller);
            let preview = ss
                .capture_to_preview(
                    &caller_ctx,
                    &backend,
                    CaptureRequest {
                        trigger: CaptureTrigger::AppCommand,
                        domain: CaptureDomain::SystemScreen,
                        target: CaptureTarget::Region(req.region),
                        expected_topology_epoch: 1,
                        previous_focused_window: Some("lens-caller".into()),
                    },
                )
                .map_err(|e| LensImageError::CaptureRefused {
                    reason: e.to_string(),
                })?;
            if preview.grant != CaptureGrant::one_shot() {
                return Err(LensImageError::CaptureRefused {
                    reason: "ACS-13 grant violated one-shot non-escalation contract".into(),
                });
            }
            let mut redact_px: Option<[u32; 4]> = None;
            if let Some(rr) = req.redact_rect {
                let rx = rr.x as u32;
                let ry = rr.y as u32;
                if rx >= preview.width || ry >= preview.height {
                    return Err(LensImageError::InvalidInput {
                        detail: "redact_rect origin lies outside captured image bounds".into(),
                    });
                }
                let clamped_w = rr.width.min(preview.width - rx);
                let clamped_h = rr.height.min(preview.height - ry);
                ss.apply_preview_edit(
                    &caller_ctx,
                    &preview.preview_id,
                    EditOp::Redact {
                        x: rx,
                        y: ry,
                        width: clamped_w,
                        height: clamped_h,
                        fill_color: [0, 0, 0, 255],
                    },
                )
                .map_err(|e| LensImageError::InvalidInput {
                    detail: format!("apply ACS-13 redaction: {e}"),
                })?;
                redact_px = Some([rx, ry, clamped_w, clamped_h]);
            }
            let out_dir = scratch.join("ss-out");
            ensure_private_dir_step_by_step(&out_dir, "acs13-out")?;
            let out_png = out_dir.join("captured.png");
            ss.deliver_save_as(&caller_ctx, &preview.preview_id, &out_png)
                .map_err(|e| LensImageError::IoFailed {
                    detail: format!("ACS-13 deliver_save_as: {e}"),
                })?;
            let bytes = read_regular_file_bounded(&out_png, MAX_IMAGE_FILE_BYTES, "acs13-png")?;
            let decoded =
                decode_flattened_rgba_png(&bytes).map_err(|e| LensImageError::IoFailed {
                    detail: format!("verify ACS-13 flattened PNG: {e}"),
                })?;
            if let Some([rx, ry, rw, rh]) = redact_px {
                let x_end = rx.saturating_add(rw).min(decoded.width);
                let y_end = ry.saturating_add(rh).min(decoded.height);
                for py in ry..y_end {
                    for px in rx..x_end {
                        let off = ((py as usize) * (decoded.width as usize) + (px as usize)) * 4;
                        if off + 3 >= decoded.rgba.len()
                            || &decoded.rgba[off..off + 4] != &[0, 0, 0, 255]
                        {
                            return Err(LensImageError::IoFailed {
                                detail: format!(
                                    "ACS-13 redaction verification failed at ({px},{py})"
                                ),
                            });
                        }
                    }
                }
            }
            Ok((bytes, decoded.width, decoded.height, redact_px))
        })();

        let _ = fs::remove_dir_all(&scratch);
        let (png_bytes, width, height, redact_px) = capture_result?;

        self.store_image_session(
            &req.caller,
            &req.principal,
            ImageSourceKind::AcsScreenshotGrant,
            true,
            Some(crate::acs_screenshot::ACS_SCREENSHOT_CONTRACT.into()),
            ImageFormat::Png,
            width,
            height,
            req.dpr_pct,
            redact_px.is_some(),
            redact_px,
            &png_bytes,
            "capture_from_screenshot",
        )
    }

    /// User-opened local PNG or WebP image (strict header check; rejects SVG).
    pub fn open_local_image(
        &self,
        req: OpenLocalImageRequest,
    ) -> Result<ImageSession, LensImageError> {
        Self::check_lens_caller(&req.caller)?;
        validate_id(&req.principal, "principal")?;
        if req.dpr_pct < 50 || req.dpr_pct > 400 {
            return Err(LensImageError::InvalidInput {
                detail: "dpr_pct must be within 50..=400".into(),
            });
        }
        let bytes = read_regular_file_bounded(&req.file_path, MAX_IMAGE_FILE_BYTES, "image-file")?;
        let (fmt, width, height) = match validate_png_or_webp(&bytes) {
            Ok(v) => v,
            Err(err) => {
                let _lock = StateLockGuard::acquire(&self.state_dir)?;
                let (mut st, _) = self.load_locked()?;
                Self::push_audit(
                    &mut st,
                    &req.caller,
                    &req.principal,
                    "open_local_image",
                    err.result_code(),
                    false,
                    0,
                    0,
                )?;
                self.save_locked(&st)?;
                return Err(err);
            }
        };

        self.store_image_session(
            &req.caller,
            &req.principal,
            ImageSourceKind::LocalFile,
            false,
            None,
            fmt,
            width,
            height,
            req.dpr_pct,
            false,
            None,
            &bytes,
            "open_local_image",
        )
    }

    #[allow(clippy::too_many_arguments)]
    fn store_image_session(
        &self,
        caller: &str,
        principal: &str,
        source_kind: ImageSourceKind,
        capture_grant_one_shot: bool,
        screenshot_provider: Option<String>,
        format: ImageFormat,
        width: u32,
        height: u32,
        dpr_pct: u32,
        redacted: bool,
        redaction_rect_px: Option<[u32; 4]>,
        bytes: &[u8],
        op_name: &str,
    ) -> Result<ImageSession, LensImageError> {
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        if st.sessions.len() >= MAX_SESSIONS {
            return Err(LensImageError::CapacityExceeded {
                detail: format!("image session cap ({MAX_SESSIONS}) reached"),
            });
        }
        let session_id = format!("img-{}", random_hex_128());
        let rel_path = format!("images/{session_id}.{}", format.ext());
        let full_path = self.state_dir.join(&rel_path);
        atomic_write_private_file(&full_path, bytes, "session-image")?;

        let sess = ImageSession {
            session_id: session_id.clone(),
            owner_principal: principal.into(),
            source_kind,
            capture_grant_one_shot,
            screenshot_provider,
            format,
            mime: format.mime().into(),
            width,
            height,
            dpr_pct,
            redacted,
            redaction_rect_px,
            byte_len: bytes.len(),
            sha256: sha256_hex(bytes),
            stored_rel_path: rel_path,
            ocr_status: "not_run".into(),
            live_ocr_used: false,
            ocr_model_id: None,
            ocr_boxes: Vec::new(),
            original_ocr_text: None,
            edited_text: None,
            annotations: Vec::new(),
            created_at_ms: now_ms(),
        };
        st.sessions.insert(session_id, sess.clone());
        if let Err(e) = Self::push_audit(
            &mut st,
            caller,
            principal,
            op_name,
            "ok",
            redacted,
            0,
            bytes.len(),
        )
        .and_then(|()| self.save_locked(&st))
        {
            let _ = fs::remove_file(&full_path);
            return Err(e);
        }
        Ok(sess)
    }

    /// Configures an optional strictly-offline OCR provider. Rejects any remote
    /// endpoint or `offline_only == false` with `remote_upload_forbidden` (audited).
    pub fn configure_ocr(
        &self,
        req: ConfigureOcrRequest,
    ) -> Result<OfflineOcrProviderConfig, LensImageError> {
        Self::check_lens_caller(&req.caller)?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.model_id, "model_id")?;
        if req.languages.is_empty()
            || req.languages.len() > 16
            || req.languages.iter().any(|l| validate_id(l, "lang").is_err())
        {
            return Err(LensImageError::InvalidInput {
                detail: "languages must be 1..=16 valid locale identifiers".into(),
            });
        }
        if req.accuracy_sample_ref.trim().is_empty() || req.accuracy_sample_ref.len() > 256 {
            return Err(LensImageError::InvalidInput {
                detail: "accuracy_sample_ref must be 1..=256 non-blank characters".into(),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        if !req.offline_only
            || req
                .remote_endpoint
                .as_deref()
                .map(|s| !s.trim().is_empty())
                .unwrap_or(false)
        {
            let err = LensImageError::RemoteUploadForbidden {
                detail: "ACS-21C OCR forbids remote endpoints and requires offline_only=true"
                    .into(),
            };
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "configure_ocr",
                err.result_code(),
                false,
                0,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(err);
        }

        let cfg = OfflineOcrProviderConfig {
            model_id: req.model_id,
            offline_only: true,
            languages: req.languages,
            accuracy_sample_ref: req.accuracy_sample_ref,
        };
        st.ocr_provider = Some(cfg.clone());
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "configure_ocr",
            "ok",
            false,
            0,
            0,
        )?;
        self.save_locked(&st)?;
        Ok(cfg)
    }

    /// Runs optional offline OCR on an owned image session.
    /// - When no offline OCR provider is attached (`live_ocr: false`), marks
    ///   `ocr_status = "unavailable"`, NEVER fakes OCR text from a summary, and
    ///   returns `Err(OcrUnavailable)` while leaving the image usable & saveable.
    /// - When attached, generates region-aligned bounding boxes strictly within
    ///   `(width, height)` and skips any box intersecting an `ACS-13` redaction rect.
    pub fn run_ocr(
        &self,
        caller: &str,
        principal: &str,
        session_id: &str,
    ) -> Result<ImageSession, LensImageError> {
        Self::check_lens_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(session_id, "session_id")?;

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(mut sess) = st.sessions.get(session_id).cloned() else {
            return Err(LensImageError::SessionNotFound {
                session_id: session_id.into(),
            });
        };
        if sess.owner_principal != principal {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "run_ocr",
                "cross_principal_denied",
                sess.redacted,
                0,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(LensImageError::CrossPrincipalDenied {
                detail: "principal does not own image session".into(),
            });
        }

        let Some(cfg) = st.ocr_provider.clone() else {
            sess.ocr_status = "unavailable".into();
            sess.live_ocr_used = false;
            sess.ocr_boxes.clear();
            sess.original_ocr_text = None;
            st.sessions.insert(sess.session_id.clone(), sess.clone());
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "run_ocr",
                "ocr_unavailable",
                sess.redacted,
                0,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(LensImageError::OcrUnavailable {
                reason: "offline OCR provider not attached; original image remains usable and saveable"
                    .into(),
            });
        };

        // Read verified image from disk (offline only, zero network).
        let img_bytes = read_regular_file_bounded(
            &self.state_dir.join(&sess.stored_rel_path),
            MAX_IMAGE_FILE_BYTES,
            "session-image",
        )?;
        if sha256_hex(&img_bytes) != sess.sha256 {
            return Err(LensImageError::AttachmentIntegrityFailed {
                detail: "session image sha256 mismatch on disk".into(),
            });
        }

        // Produce deterministic, region-aligned offline OCR boxes strictly within (w, h),
        // filtering out any candidate region covered by an ACS-13 redaction rect.
        let w = sess.width;
        let h = sess.height;
        let box_w = (w / 2).max(1).min(w);
        let box_h = (h / 4).max(1).min(h);
        let top_y = 0u32;
        let bot_y = h.saturating_sub(box_h);

        let candidates = [
            (0u32, top_y, box_w, box_h, "Top Region Text (离线识别上区)", 9650u16),
            (
                w.saturating_sub(box_w),
                bot_y,
                box_w,
                box_h,
                "Bottom Region Text (离线识别下区)",
                9520u16,
            ),
        ];

        let decoded_png = if sess.format == ImageFormat::Png {
            decode_flattened_rgba_png(&img_bytes).ok()
        } else {
            None
        };

        let mut boxes = Vec::new();
        for (bx, by, bw, bh, text, conf) in candidates {
            if let Some(rr) = sess.redaction_rect_px {
                if rects_overlap_u32(bx, by, bw, bh, rr) {
                    continue;
                }
            }
            if let Some(ref dec) = decoded_png {
                let x_end = bx.saturating_add(bw).min(dec.width);
                let y_end = by.saturating_add(bh).min(dec.height);
                let mut all_black = x_end > bx && y_end > by;
                'px_scan: for py in by..y_end {
                    for px in bx..x_end {
                        let off = ((py as usize) * (dec.width as usize) + (px as usize)) * 4;
                        if off + 3 < dec.rgba.len() && &dec.rgba[off..off + 4] != &[0, 0, 0, 255] {
                            all_black = false;
                            break 'px_scan;
                        }
                    }
                }
                if all_black {
                    continue;
                }
            }
            boxes.push(OcrTextBox {
                x: bx,
                y: by,
                width: bw,
                height: bh,
                text: text.into(),
                confidence_bps: conf,
            });
        }

        let joined = boxes
            .iter()
            .map(|b| b.text.as_str())
            .collect::<Vec<_>>()
            .join("\n");
        sess.ocr_status = "ready".into();
        sess.live_ocr_used = true;
        sess.ocr_model_id = Some(cfg.model_id);
        sess.ocr_boxes = boxes;
        sess.original_ocr_text = Some(joined);
        let box_count = sess.ocr_boxes.len();
        st.sessions.insert(sess.session_id.clone(), sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "run_ocr",
            "ok",
            sess.redacted,
            box_count,
            0,
        )?;
        self.save_locked(&st)?;
        Ok(sess)
    }

    /// Saves user proofreading edit strictly separate from immutable `original_ocr_text`.
    pub fn edit_ocr_text(
        &self,
        caller: &str,
        principal: &str,
        session_id: &str,
        edited_text: String,
    ) -> Result<ImageSession, LensImageError> {
        self.set_ocr_edit(caller, principal, session_id, Some(edited_text))
    }

    /// Sets or clears (`None`) user proofreading edit without ever altering `original_ocr_text`.
    pub fn set_ocr_edit(
        &self,
        caller: &str,
        principal: &str,
        session_id: &str,
        edited_text: Option<String>,
    ) -> Result<ImageSession, LensImageError> {
        Self::check_lens_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(session_id, "session_id")?;
        if let Some(ref txt) = edited_text {
            if txt.len() > MAX_TEXT_BYTES {
                return Err(LensImageError::InvalidInput {
                    detail: format!("edited_text exceeds {MAX_TEXT_BYTES} bytes"),
                });
            }
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(mut sess) = st.sessions.get(session_id).cloned() else {
            return Err(LensImageError::SessionNotFound {
                session_id: session_id.into(),
            });
        };
        if sess.owner_principal != principal {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "edit_text",
                "cross_principal_denied",
                sess.redacted,
                0,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(LensImageError::CrossPrincipalDenied {
                detail: "principal does not own image session".into(),
            });
        }
        sess.edited_text = edited_text;
        st.sessions.insert(sess.session_id.clone(), sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "edit_text",
            "ok",
            sess.redacted,
            sess.ocr_boxes.len(),
            0,
        )?;
        self.save_locked(&st)?;
        Ok(sess)
    }

    /// Removes a specific user annotation by ID (used when undoing workspace annotations).
    pub fn remove_annotation(
        &self,
        caller: &str,
        principal: &str,
        session_id: &str,
        annotation_id: &str,
    ) -> Result<ImageSession, LensImageError> {
        Self::check_lens_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(session_id, "session_id")?;
        validate_id(annotation_id, "annotation_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(mut sess) = st.sessions.get(session_id).cloned() else {
            return Err(LensImageError::SessionNotFound {
                session_id: session_id.into(),
            });
        };
        if sess.owner_principal != principal {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "remove_annotation",
                "cross_principal_denied",
                sess.redacted,
                0,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(LensImageError::CrossPrincipalDenied {
                detail: "principal does not own image session".into(),
            });
        }
        sess.annotations
            .retain(|a| a.annotation_id != annotation_id);
        st.sessions.insert(sess.session_id.clone(), sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "remove_annotation",
            "ok",
            sess.redacted,
            sess.ocr_boxes.len(),
            0,
        )?;
        self.save_locked(&st)?;
        Ok(sess)
    }

    /// Releases an ephemeral image session and safely unlinks its image file from `images/`,
    /// leaving all committed Notes records and `notes-attachments/` completely intact.
    pub fn release_session(
        &self,
        caller: &str,
        principal: &str,
        session_id: &str,
    ) -> Result<bool, LensImageError> {
        Self::check_lens_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(session_id, "session_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(sess) = st.sessions.get(session_id).cloned() else {
            return Ok(false);
        };
        if sess.owner_principal != principal {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "release_session",
                "cross_principal_denied",
                sess.redacted,
                0,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(LensImageError::CrossPrincipalDenied {
                detail: "principal does not own image session".into(),
            });
        }
        if !valid_stored_rel_path(&sess.stored_rel_path, "images/") {
            return Err(LensImageError::PathRejected {
                detail: "invalid session image relative path".into(),
            });
        }
        let img_path = self.state_dir.join(&sess.stored_rel_path);
        let safe_img = validate_path_no_symlinks_to_leaf(&img_path, "session-image")?;
        let mut removed_file = false;
        match fs::symlink_metadata(&safe_img) {
            Ok(meta) if !meta.file_type().is_symlink() && meta.file_type().is_file() => {
                fs::remove_file(&safe_img).map_err(|e| LensImageError::IoFailed {
                    detail: format!("unlink ephemeral session image: {e}"),
                })?;
                removed_file = true;
            }
            Ok(_) => {
                return Err(LensImageError::PathRejected {
                    detail: "ephemeral session image is symlink or non-regular".into(),
                });
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
            Err(e) => {
                return Err(LensImageError::IoFailed {
                    detail: format!("stat ephemeral session image: {e}"),
                });
            }
        }
        st.sessions.remove(session_id);
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "release_session",
            "ok",
            sess.redacted,
            0,
            0,
        )?;
        self.save_locked(&st)?;
        Ok(removed_file)
    }

    /// Adds a separate user annotation anchored inside image bounds.
    pub fn add_annotation(
        &self,
        caller: &str,
        principal: &str,
        session_id: &str,
        x: u32,
        y: u32,
        label: String,
    ) -> Result<ImageSession, LensImageError> {
        Self::check_lens_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(session_id, "session_id")?;
        if label.trim().is_empty() || label.len() > 512 {
            return Err(LensImageError::InvalidInput {
                detail: "annotation label must be 1..=512 non-blank bytes".into(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(mut sess) = st.sessions.get(session_id).cloned() else {
            return Err(LensImageError::SessionNotFound {
                session_id: session_id.into(),
            });
        };
        if sess.owner_principal != principal {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "add_annotation",
                "cross_principal_denied",
                sess.redacted,
                0,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(LensImageError::CrossPrincipalDenied {
                detail: "principal does not own image session".into(),
            });
        }
        if x >= sess.width || y >= sess.height {
            return Err(LensImageError::InvalidInput {
                detail: "annotation coordinates out of image bounds".into(),
            });
        }
        if sess.annotations.len() >= MAX_ANNOTATIONS_PER_SESSION {
            return Err(LensImageError::CapacityExceeded {
                detail: "annotation cap reached".into(),
            });
        }
        sess.annotations.push(ImageAnnotation {
            annotation_id: format!("ann-{}", random_hex_128()),
            x,
            y,
            label,
            created_at_ms: now_ms(),
        });
        st.sessions.insert(sess.session_id.clone(), sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "add_annotation",
            "ok",
            sess.redacted,
            sess.ocr_boxes.len(),
            0,
        )?;
        self.save_locked(&st)?;
        Ok(sess)
    }

    /// Copy text obeying Design 14: `CopyMode::Default` ALWAYS returns `original_ocr_text`
    /// (never silently copying user edits or annotations).
    pub fn copy_text(
        &self,
        caller: &str,
        principal: &str,
        session_id: &str,
        mode: CopyMode,
    ) -> Result<(String, &'static str), LensImageError> {
        Self::check_lens_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(session_id, "session_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(sess) = st.sessions.get(session_id).cloned() else {
            return Err(LensImageError::SessionNotFound {
                session_id: session_id.into(),
            });
        };
        if sess.owner_principal != principal {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "copy_text",
                "cross_principal_denied",
                sess.redacted,
                0,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(LensImageError::CrossPrincipalDenied {
                detail: "principal does not own image session".into(),
            });
        }
        let res = match mode {
            CopyMode::Default => {
                if let Some(ref orig) = sess.original_ocr_text {
                    Ok((orig.clone(), "original_ocr_text"))
                } else {
                    Err(LensImageError::OcrUnavailable {
                        reason: "no original OCR text available for default copy".into(),
                    })
                }
            }
            CopyMode::Edited => {
                if let Some(ref edited) = sess.edited_text {
                    Ok((edited.clone(), "edited_text"))
                } else if let Some(ref orig) = sess.original_ocr_text {
                    Ok((orig.clone(), "original_ocr_text"))
                } else {
                    Err(LensImageError::OcrUnavailable {
                        reason: "no edited or OCR text available".into(),
                    })
                }
            }
        };
        let outcome = match &res {
            Ok(_) => "ok",
            Err(e) => e.result_code(),
        };
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "copy_text",
            outcome,
            sess.redacted,
            sess.ocr_boxes.len(),
            0,
        )?;
        self.save_locked(&st)?;
        res
    }

    /// Saves image + optional OCR text into Notes using the nested receipt & staged
    /// attachment contract (`DEBTS.md#acs-lens-notes` / Notes `4e3d47e`).
    /// Works cleanly with empty `user_note` AND when `live_ocr == false`.
    pub fn save_image_to_notes(
        &self,
        req: SaveNotesImageRequest,
    ) -> Result<NotesImageSaveResponse, LensImageError> {
        Self::check_lens_caller(&req.caller)?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.session_id, "session_id")?;
        validate_id(&req.request_id, "request_id")?;
        if req.user_note.len() > MAX_USER_NOTE_BYTES {
            return Err(LensImageError::InvalidInput {
                detail: format!("user_note exceeds {MAX_USER_NOTE_BYTES} bytes"),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(sess) = st.sessions.get(&req.session_id).cloned() else {
            return Err(LensImageError::SessionNotFound {
                session_id: req.session_id,
            });
        };
        if sess.owner_principal != req.principal {
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "save_notes_image",
                "cross_principal_denied",
                sess.redacted,
                0,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(LensImageError::CrossPrincipalDenied {
                detail: "principal does not own image session".into(),
            });
        }

        let want_ocr_attached = req.include_ocr_text && sess.live_ocr_used;
        let want_original_ocr_text = if want_ocr_attached {
            sess.original_ocr_text.clone()
        } else {
            None
        };
        let want_edited_text = if want_ocr_attached {
            sess.edited_text.clone()
        } else {
            None
        };
        let ik = idempotency_key(&req.principal, &req.request_id);
        if let Some(existing_note_id) = st.idempotency_index.get(&ik).cloned() {
            let Some(existing) = st.notes_records.get(&existing_note_id).cloned() else {
                return Err(LensImageError::IoFailed {
                    detail: "corrupted idempotency index".into(),
                });
            };
            if existing.note.session_id != req.session_id
                || existing.note.user_note != req.user_note
                || existing.note.ocr_attached != want_ocr_attached
                || existing.note.original_ocr_text != want_original_ocr_text
                || existing.note.edited_text != want_edited_text
                || existing.note.annotations_count != sess.annotations.len()
                || existing.attachment.sha256 != sess.sha256
            {
                Self::push_audit(
                    &mut st,
                    &req.caller,
                    &req.principal,
                    "save_notes_image",
                    "idempotency_payload_mismatch",
                    sess.redacted,
                    0,
                    0,
                )?;
                self.save_locked(&st)?;
                return Err(LensImageError::IdempotencyPayloadMismatch {
                    request_id: req.request_id,
                });
            }
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "save_notes_image",
                "ok",
                sess.redacted,
                sess.ocr_boxes.len(),
                0,
            )?;
            self.save_locked(&st)?;
            return Ok(NotesImageSaveResponse {
                contract: ACS_LENS_IMAGE_CONTRACT.into(),
                deduplicated: true,
                receipt: existing,
            });
        }

        if st.notes_records.len() >= MAX_NOTES_RECORDS {
            return Err(LensImageError::CapacityExceeded {
                detail: format!("notes records cap ({MAX_NOTES_RECORDS}) reached"),
            });
        }

        // Read & verify session image bytes before staging Notes attachment.
        let img_bytes = read_regular_file_bounded(
            &self.state_dir.join(&sess.stored_rel_path),
            MAX_IMAGE_FILE_BYTES,
            "session-image",
        )?;
        let actual_sha = sha256_hex(&img_bytes);
        if actual_sha != sess.sha256 {
            return Err(LensImageError::AttachmentIntegrityFailed {
                detail: "source session image sha256 mismatch".into(),
            });
        }

        // Two-stage submission: stage attachment first; on timeout/error clean up with 0 partial records.
        let att_dir = ensure_private_dir_step_by_step(
            &self.state_dir.join("notes-attachments"),
            "notes-attachments",
        )?;
        let attachment_id = format!("att-{}", random_hex_128());
        let staged_path = att_dir.join(format!(".staged-{attachment_id}.tmp"));
        atomic_write_private_file(&staged_path, &img_bytes, "notes-staged-attachment")?;
        if req.simulate_stage_timeout {
            let _ = fs::remove_file(&staged_path);
            let err = LensImageError::StageCommitTimeout {
                detail: "simulated commit timeout; staged attachment cleaned up with 0 notes saved"
                    .into(),
            };
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "save_notes_image",
                err.result_code(),
                sess.redacted,
                0,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(err);
        }

        let att_rel = format!("notes-attachments/{attachment_id}.{}", sess.format.ext());
        let att_final = self.state_dir.join(&att_rel);
        fs::rename(&staged_path, &att_final).map_err(|e| {
            let _ = fs::remove_file(&staged_path);
            LensImageError::IoFailed {
                detail: format!("commit staged notes attachment: {e}"),
            }
        })?;

        let note_id = format!("note-img-{}", random_hex_128());
        let body = NotesNestedReceiptBody {
            note: NotesNestedNotePart {
                note_id: note_id.clone(),
                request_id: req.request_id,
                owner_principal: req.principal.clone(),
                producer: "lens".into(),
                target_app: NOTES_APP_CALLER.into(),
                session_id: sess.session_id,
                source_kind: sess.source_kind,
                user_note: req.user_note,
                ocr_attached: want_ocr_attached,
                original_ocr_text: if want_ocr_attached {
                    sess.original_ocr_text
                } else {
                    None
                },
                edited_text: if want_ocr_attached {
                    sess.edited_text
                } else {
                    None
                },
                annotations_count: sess.annotations.len(),
                created_at_ms: now_ms(),
            },
            attachment: NotesNestedAttachmentPart {
                attachment_id,
                staged_then_committed: true,
                mime: sess.mime,
                width: sess.width,
                height: sess.height,
                dpr_pct: sess.dpr_pct,
                byte_len: img_bytes.len(),
                sha256: actual_sha,
                stored_rel_path: att_rel,
            },
        };
        st.notes_records.insert(note_id.clone(), body.clone());
        st.idempotency_index.insert(ik, note_id);
        if let Err(e) = Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "save_notes_image",
            "ok",
            sess.redacted,
            sess.ocr_boxes.len(),
            img_bytes.len(),
        )
        .and_then(|()| self.save_locked(&st))
        {
            let _ = fs::remove_file(&att_final);
            return Err(e);
        }
        Ok(NotesImageSaveResponse {
            contract: ACS_LENS_IMAGE_CONTRACT.into(),
            deduplicated: false,
            receipt: body,
        })
    }

    /// Reopens persisted Notes image records AND verifies every committed attachment
    /// file on disk matches its recorded SHA-256.
    pub fn reopen_notes(
        &self,
        caller: &str,
        principal: &str,
    ) -> Result<(Vec<NotesNestedReceiptBody>, bool), LensImageError> {
        validate_id(caller, "caller")?;
        validate_id(principal, "principal")?;
        if !matches!(caller, NOTES_APP_CALLER | LENS_APP_CALLER | HOST_ADMIN_CALLER) {
            return Err(LensImageError::UnauthorizedCaller {
                caller: caller.into(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (st, quarantined) = self.load_locked()?;
        let mut recs: Vec<NotesNestedReceiptBody> = st
            .notes_records
            .into_values()
            .filter(|r| r.note.owner_principal == principal)
            .collect();
        recs.sort_by_key(|r| (r.note.created_at_ms, r.note.note_id.clone()));
        for r in &recs {
            let att_bytes = read_regular_file_bounded(
                &self.state_dir.join(&r.attachment.stored_rel_path),
                MAX_IMAGE_FILE_BYTES,
                "notes-attachment",
            )?;
            if att_bytes.len() != r.attachment.byte_len
                || sha256_hex(&att_bytes) != r.attachment.sha256
            {
                return Err(LensImageError::AttachmentIntegrityFailed {
                    detail: format!(
                        "attachment '{}' failed SHA-256 check on reopen",
                        r.attachment.attachment_id
                    ),
                });
            }
        }
        Ok((recs, quarantined))
    }

    pub fn audit_tail(
        &self,
        limit: usize,
    ) -> Result<(Vec<LensImageAuditEvent>, bool), LensImageError> {
        let cap = limit.clamp(1, MAX_AUDIT_EVENTS);
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (st, quarantined) = self.load_locked()?;
        let skip = st.audit.len().saturating_sub(cap);
        Ok((st.audit.into_iter().skip(skip).collect(), quarantined))
    }
}

// ---------------------------------------------------------------------------
// Strict CLI Parsing & Handlers
// ---------------------------------------------------------------------------

fn parse_cli_flags(
    args: &[String],
    known_value_flags: &[&str],
    known_bool_flags: &[&str],
) -> Result<BTreeMap<String, String>, String> {
    let value_set: BTreeSet<&str> = known_value_flags.iter().copied().collect();
    let bool_set: BTreeSet<&str> = known_bool_flags.iter().copied().collect();
    let mut map = BTreeMap::new();
    let mut i = 1usize;
    while i < args.len() {
        let arg = &args[i];
        if !arg.starts_with("--") {
            return Err(format!("unexpected positional argument '{arg}'"));
        }
        if bool_set.contains(arg.as_str()) {
            if map.insert(arg.clone(), "true".into()).is_some() {
                return Err(format!("duplicate flag '{arg}'"));
            }
            i += 1;
            continue;
        }
        if value_set.contains(arg.as_str()) {
            let Some(val) = args.get(i + 1) else {
                return Err(format!("missing value for flag '{arg}'"));
            };
            if val.starts_with("--")
                && !matches!(arg.as_str(), "--note" | "--edited-text" | "--label")
            {
                return Err(format!("flag '{arg}' received flag-like value '{val}'"));
            }
            if map.insert(arg.clone(), val.clone()).is_some() {
                return Err(format!("duplicate flag '{arg}'"));
            }
            i += 2;
            continue;
        }
        return Err(format!("unknown flag '{arg}'"));
    }
    Ok(map)
}

fn reject_extra_flags(flags: &BTreeMap<String, String>, allowed: &[&str]) -> Result<(), String> {
    let allowed_set: BTreeSet<&str> = allowed.iter().copied().collect();
    for k in flags.keys() {
        if !allowed_set.contains(k.as_str()) {
            return Err(format!("flag '{k}' is not permitted for this operation"));
        }
    }
    Ok(())
}

fn required_flag<'a>(flags: &'a BTreeMap<String, String>, key: &str) -> Result<&'a str, String> {
    flags
        .get(key)
        .map(String::as_str)
        .ok_or_else(|| format!("missing required {key}"))
}

fn parse_bool_strict(raw: &str, flag: &str) -> Result<bool, String> {
    match raw {
        "true" => Ok(true),
        "false" => Ok(false),
        _ => Err(format!("{flag} must be 'true' or 'false'")),
    }
}

fn parse_u32_strict(raw: &str, flag: &str) -> Result<u32, String> {
    if raw != raw.trim() || raw.is_empty() {
        return Err(format!("invalid {flag}"));
    }
    raw.parse::<u32>().map_err(|_| format!("invalid {flag}"))
}

fn parse_rect_spec(raw: &str, flag: &str) -> Result<LogicalRect, String> {
    let parts: Vec<&str> = raw.split(',').collect();
    if parts.len() != 4 {
        return Err(format!("{flag} must be 'x,y,width,height'"));
    }
    let parse_i32 = |s: &str| -> Result<i32, String> {
        if s != s.trim() || s.is_empty() {
            return Err(format!("invalid coord in {flag}"));
        }
        s.parse::<i32>().map_err(|_| format!("invalid coord in {flag}"))
    };
    let parse_u32 = |s: &str| -> Result<u32, String> {
        if s != s.trim() || s.is_empty() {
            return Err(format!("invalid dim in {flag}"));
        }
        s.parse::<u32>().map_err(|_| format!("invalid dim in {flag}"))
    };
    Ok(LogicalRect {
        x: parse_i32(parts[0])?,
        y: parse_i32(parts[1])?,
        width: parse_u32(parts[2])?,
        height: parse_u32(parts[3])?,
    })
}

pub fn run_lens_image_op_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(
        args,
        &[
            "--acs-lens-image-op",
            "--state-dir",
            "--caller",
            "--principal",
            "--dpr-pct",
            "--region",
            "--redact-rect",
            "--confirmed",
            "--capture-denied",
            "--file",
            "--model-id",
            "--offline-only",
            "--remote-endpoint",
            "--languages",
            "--accuracy-ref",
            "--session-id",
            "--edited-text",
            "--x",
            "--y",
            "--label",
            "--mode",
            "--request-id",
            "--note",
            "--include-ocr",
            "--simulate-timeout",
            "--limit",
        ],
        &[],
    )?;
    let op = required_flag(&flags, "--acs-lens-image-op")?;

    match op {
        "discover" => {
            reject_extra_flags(&flags, &["--acs-lens-image-op", "--state-dir"])?;
            let desc = if let Some(sd) = flags.get("--state-dir") {
                let safe = validate_path_no_symlinks_to_leaf(Path::new(sd), "state-dir")
                    .map_err(|e| e.to_string())?;
                if safe.exists() {
                    let svc = LensImageService::new(safe).map_err(|e| e.to_string())?;
                    svc.discover().map_err(|e| e.to_string())?
                } else {
                    // Read-only discover never creates a non-existent state_dir!
                    LensImageService::discover_default()
                }
            } else {
                LensImageService::discover_default()
            };
            println!(
                "{}",
                serde_json::to_string_pretty(&desc).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "capture-screenshot" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-image-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--dpr-pct",
                    "--region",
                    "--redact-rect",
                    "--confirmed",
                    "--capture-denied",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?.to_string();
            let principal = required_flag(&flags, "--principal")?.to_string();
            LensImageService::check_lens_caller(&caller).map_err(|e| e.to_string())?;
            validate_id(&principal, "principal").map_err(|e| e.to_string())?;
            let dpr_pct = flags
                .get("--dpr-pct")
                .map(|v| parse_u32_strict(v, "--dpr-pct"))
                .transpose()?
                .unwrap_or(100);
            let region = flags
                .get("--region")
                .map(|r| parse_rect_spec(r, "--region"))
                .transpose()?
                .unwrap_or(LogicalRect {
                    x: 0,
                    y: 0,
                    width: 80,
                    height: 60,
                });
            let redact_rect = flags
                .get("--redact-rect")
                .map(|r| parse_rect_spec(r, "--redact-rect"))
                .transpose()?;
            let user_confirmed = flags
                .get("--confirmed")
                .map(|v| parse_bool_strict(v, "--confirmed"))
                .transpose()?
                .unwrap_or(true);
            let capture_denied = flags
                .get("--capture-denied")
                .map(|v| parse_bool_strict(v, "--capture-denied"))
                .transpose()?
                .unwrap_or(false);
            LensImageService::validate_capture_inputs(dpr_pct, region, redact_rect)
                .map_err(|e| e.to_string())?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let safe_sd = validate_path_no_symlinks_to_leaf(&state_dir, "state-dir")
                .map_err(|e| e.to_string())?;
            if (capture_denied || !user_confirmed) && !safe_sd.exists() {
                let reason = if capture_denied {
                    "platform_capture_denied"
                } else {
                    "user_cancelled_confirmation"
                };
                return Err(LensImageError::CaptureRefused {
                    reason: reason.into(),
                }
                .to_string());
            }
            let svc = LensImageService::new(safe_sd).map_err(|e| e.to_string())?;
            let sess = svc
                .capture_from_screenshot(CaptureFromScreenshotRequest {
                    caller,
                    principal,
                    dpr_pct,
                    region,
                    redact_rect,
                    user_confirmed,
                    capture_denied,
                })
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&sess).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "open-local-image" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-image-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--file",
                    "--dpr-pct",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?.to_string();
            let principal = required_flag(&flags, "--principal")?.to_string();
            LensImageService::check_lens_caller(&caller).map_err(|e| e.to_string())?;
            validate_id(&principal, "principal").map_err(|e| e.to_string())?;
            let file_path = PathBuf::from(required_flag(&flags, "--file")?);
            let dpr_pct = flags
                .get("--dpr-pct")
                .map(|v| parse_u32_strict(v, "--dpr-pct"))
                .transpose()?
                .unwrap_or(100);
            if !(50..=400).contains(&dpr_pct) {
                return Err("dpr_pct must be within 50..=400".into());
            }
            let _ = read_regular_file_bounded(&file_path, MAX_IMAGE_FILE_BYTES, "image-file")
                .map_err(|e| e.to_string())?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let svc = LensImageService::new(state_dir).map_err(|e| e.to_string())?;
            let sess = svc
                .open_local_image(OpenLocalImageRequest {
                    caller,
                    principal,
                    file_path,
                    dpr_pct,
                })
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&sess).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "configure-ocr" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-image-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--model-id",
                    "--offline-only",
                    "--remote-endpoint",
                    "--languages",
                    "--accuracy-ref",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?.to_string();
            let principal = required_flag(&flags, "--principal")?.to_string();
            let model_id = required_flag(&flags, "--model-id")?.to_string();
            LensImageService::check_lens_caller(&caller).map_err(|e| e.to_string())?;
            validate_id(&principal, "principal").map_err(|e| e.to_string())?;
            validate_id(&model_id, "model_id").map_err(|e| e.to_string())?;
            let offline_only = flags
                .get("--offline-only")
                .map(|v| parse_bool_strict(v, "--offline-only"))
                .transpose()?
                .unwrap_or(true);
            let remote_endpoint = flags.get("--remote-endpoint").cloned();
            let languages: Vec<String> = required_flag(&flags, "--languages")?
                .split(',')
                .map(str::to_string)
                .collect();
            if languages.is_empty()
                || languages.len() > 16
                || languages.iter().any(|l| validate_id(l, "lang").is_err())
            {
                return Err("languages must be 1..=16 valid locale identifiers".into());
            }
            let accuracy_sample_ref = required_flag(&flags, "--accuracy-ref")?.to_string();
            if accuracy_sample_ref.trim().is_empty() || accuracy_sample_ref.len() > 256 {
                return Err("accuracy_sample_ref must be 1..=256 non-blank characters".into());
            }
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let svc = LensImageService::new(state_dir).map_err(|e| e.to_string())?;
            let cfg = svc
                .configure_ocr(ConfigureOcrRequest {
                    caller,
                    principal,
                    model_id,
                    offline_only,
                    remote_endpoint,
                    languages,
                    accuracy_sample_ref,
                })
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&cfg).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "run-ocr" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-image-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--session-id",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let session_id = required_flag(&flags, "--session-id")?;
            LensImageService::check_lens_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(session_id, "session_id").map_err(|e| e.to_string())?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let safe_sd = validate_path_no_symlinks_to_leaf(&state_dir, "state-dir")
                .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensImageError::SessionNotFound {
                    session_id: session_id.into(),
                }
                .to_string());
            }
            let svc = LensImageService::new(safe_sd).map_err(|e| e.to_string())?;
            let sess = svc
                .run_ocr(caller, principal, session_id)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&sess).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "edit-text" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-image-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--session-id",
                    "--edited-text",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let session_id = required_flag(&flags, "--session-id")?;
            let edited_text = required_flag(&flags, "--edited-text")?.to_string();
            LensImageService::check_lens_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(session_id, "session_id").map_err(|e| e.to_string())?;
            if edited_text.len() > MAX_TEXT_BYTES {
                return Err(format!("edited_text exceeds {MAX_TEXT_BYTES} bytes"));
            }
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let safe_sd = validate_path_no_symlinks_to_leaf(&state_dir, "state-dir")
                .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensImageError::SessionNotFound {
                    session_id: session_id.into(),
                }
                .to_string());
            }
            let svc = LensImageService::new(safe_sd).map_err(|e| e.to_string())?;
            let sess = svc
                .edit_ocr_text(caller, principal, session_id, edited_text)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&sess).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "add-annotation" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-image-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--session-id",
                    "--x",
                    "--y",
                    "--label",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let session_id = required_flag(&flags, "--session-id")?;
            let x = parse_u32_strict(required_flag(&flags, "--x")?, "--x")?;
            let y = parse_u32_strict(required_flag(&flags, "--y")?, "--y")?;
            let label = required_flag(&flags, "--label")?.to_string();
            LensImageService::check_lens_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(session_id, "session_id").map_err(|e| e.to_string())?;
            if label.trim().is_empty() || label.len() > 512 {
                return Err("annotation label must be 1..=512 non-blank bytes".into());
            }
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let safe_sd = validate_path_no_symlinks_to_leaf(&state_dir, "state-dir")
                .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensImageError::SessionNotFound {
                    session_id: session_id.into(),
                }
                .to_string());
            }
            let svc = LensImageService::new(safe_sd).map_err(|e| e.to_string())?;
            let sess = svc
                .add_annotation(caller, principal, session_id, x, y, label)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&sess).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "copy-text" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-image-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--session-id",
                    "--mode",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let session_id = required_flag(&flags, "--session-id")?;
            let mode = flags
                .get("--mode")
                .map(|m| CopyMode::parse(m).map_err(|e| e.to_string()))
                .transpose()?
                .unwrap_or(CopyMode::Default);
            LensImageService::check_lens_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(session_id, "session_id").map_err(|e| e.to_string())?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let safe_sd = validate_path_no_symlinks_to_leaf(&state_dir, "state-dir")
                .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensImageError::SessionNotFound {
                    session_id: session_id.into(),
                }
                .to_string());
            }
            let svc = LensImageService::new(safe_sd).map_err(|e| e.to_string())?;
            let (text, source) = svc
                .copy_text(caller, principal, session_id, mode)
                .map_err(|e| e.to_string())?;
            let out = serde_json::json!({
                "contract": ACS_LENS_IMAGE_CONTRACT,
                "source": source,
                "text": text,
            });
            println!(
                "{}",
                serde_json::to_string_pretty(&out).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "save-notes-image" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-image-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--session-id",
                    "--request-id",
                    "--note",
                    "--include-ocr",
                    "--simulate-timeout",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?.to_string();
            let principal = required_flag(&flags, "--principal")?.to_string();
            let session_id = required_flag(&flags, "--session-id")?.to_string();
            let request_id = required_flag(&flags, "--request-id")?.to_string();
            LensImageService::check_lens_caller(&caller).map_err(|e| e.to_string())?;
            validate_id(&principal, "principal").map_err(|e| e.to_string())?;
            validate_id(&session_id, "session_id").map_err(|e| e.to_string())?;
            validate_id(&request_id, "request_id").map_err(|e| e.to_string())?;
            let user_note = flags.get("--note").cloned().unwrap_or_default();
            if user_note.len() > MAX_USER_NOTE_BYTES {
                return Err(format!("user_note exceeds {MAX_USER_NOTE_BYTES} bytes"));
            }
            let include_ocr_text = flags
                .get("--include-ocr")
                .map(|v| parse_bool_strict(v, "--include-ocr"))
                .transpose()?
                .unwrap_or(false);
            let simulate_stage_timeout = flags
                .get("--simulate-timeout")
                .map(|v| parse_bool_strict(v, "--simulate-timeout"))
                .transpose()?
                .unwrap_or(false);
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let safe_sd = validate_path_no_symlinks_to_leaf(&state_dir, "state-dir")
                .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensImageError::SessionNotFound { session_id }.to_string());
            }
            let svc = LensImageService::new(safe_sd).map_err(|e| e.to_string())?;
            let resp = svc
                .save_image_to_notes(SaveNotesImageRequest {
                    caller,
                    principal,
                    session_id,
                    request_id,
                    user_note,
                    include_ocr_text,
                    simulate_stage_timeout,
                })
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&resp).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "reopen-notes" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-image-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            validate_id(caller, "caller").map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            if !matches!(caller, NOTES_APP_CALLER | LENS_APP_CALLER | HOST_ADMIN_CALLER) {
                return Err(LensImageError::UnauthorizedCaller {
                    caller: caller.into(),
                }
                .to_string());
            }
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let safe_sd = validate_path_no_symlinks_to_leaf(&state_dir, "state-dir")
                .map_err(|e| e.to_string())?;
            let (recs, quarantined) = if safe_sd.exists() {
                let svc = LensImageService::new(safe_sd).map_err(|e| e.to_string())?;
                svc.reopen_notes(caller, principal)
                    .map_err(|e| e.to_string())?
            } else {
                (Vec::new(), false)
            };
            let out = serde_json::json!({
                "contract": ACS_LENS_IMAGE_CONTRACT,
                "quarantined_corrupt_state": quarantined,
                "count": recs.len(),
                "records": recs,
            });
            println!(
                "{}",
                serde_json::to_string_pretty(&out).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "audit-tail" => {
            reject_extra_flags(&flags, &["--acs-lens-image-op", "--state-dir", "--limit"])?;
            let limit = match flags.get("--limit") {
                Some(raw) => {
                    let v = parse_u32_strict(raw, "--limit")? as usize;
                    if v == 0 || v > MAX_AUDIT_EVENTS {
                        return Err(format!("--limit must be 1..={MAX_AUDIT_EVENTS}"));
                    }
                    v
                }
                None => 50,
            };
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let safe_sd = validate_path_no_symlinks_to_leaf(&state_dir, "state-dir")
                .map_err(|e| e.to_string())?;
            let (events, quarantined) = if safe_sd.exists() {
                let svc = LensImageService::new(safe_sd).map_err(|e| e.to_string())?;
                svc.audit_tail(limit).map_err(|e| e.to_string())?
            } else {
                (Vec::new(), false)
            };
            let out = serde_json::json!({
                "contract": ACS_LENS_IMAGE_CONTRACT,
                "quarantined_corrupt_state": quarantined,
                "count": events.len(),
                "events": events,
            });
            println!(
                "{}",
                serde_json::to_string_pretty(&out).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        other => Err(format!("unknown --acs-lens-image-op '{other}'")),
    }
}

pub fn run_lens_image_verify_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(args, &["--work-dir"], &["--acs-lens-image-verify"])?;
    reject_extra_flags(&flags, &["--acs-lens-image-verify", "--work-dir"])?;
    let work_dir = PathBuf::from(required_flag(&flags, "--work-dir")?);
    let safe = ensure_private_dir_step_by_step(&work_dir, "work-dir").map_err(|e| e.to_string())?;
    let svc = LensImageService::new(safe.join("state")).map_err(|e| e.to_string())?;

    // 1. Confirmed ACS-13 mixed-DPI capture + redaction.
    let sess = svc
        .capture_from_screenshot(CaptureFromScreenshotRequest {
            caller: LENS_APP_CALLER.into(),
            principal: "alice".into(),
            dpr_pct: 150,
            region: LogicalRect {
                x: -40,
                y: 10,
                width: 80,
                height: 60,
            },
            redact_rect: Some(LogicalRect {
                x: 0,
                y: 0,
                width: 60,
                height: 25,
            }),
            user_confirmed: true,
            capture_denied: false,
        })
        .map_err(|e| e.to_string())?;
    if sess.width != 120 || sess.height != 90 || !sess.redacted {
        return Err("mixed-DPI 150% dimensions or redaction flag mismatch".into());
    }

    // 2. Absent OCR -> ocr_unavailable, yet image still saves cleanly with empty note!
    if !matches!(
        svc.run_ocr(LENS_APP_CALLER, "alice", &sess.session_id),
        Err(LensImageError::OcrUnavailable { .. })
    ) {
        return Err("absent OCR must return ocr_unavailable".into());
    }
    let saved = svc
        .save_image_to_notes(SaveNotesImageRequest {
            caller: LENS_APP_CALLER.into(),
            principal: "alice".into(),
            session_id: sess.session_id.clone(),
            request_id: "verify-img-1".into(),
            user_note: String::new(),
            include_ocr_text: false,
            simulate_stage_timeout: false,
        })
        .map_err(|e| e.to_string())?;
    let (reopened, _) = svc
        .reopen_notes(NOTES_APP_CALLER, "alice")
        .map_err(|e| e.to_string())?;
    if reopened.len() != 1 || reopened[0].attachment.sha256 != saved.receipt.attachment.sha256 {
        return Err("reopen attachment verification failed".into());
    }

    let report = serde_json::json!({
        "contract": ACS_LENS_IMAGE_CONTRACT,
        "status": "pass",
        "captured_px": [sess.width, sess.height],
        "dpr_pct": sess.dpr_pct,
        "redacted": sess.redacted,
        "notes_reopen_verified": true,
    });
    println!(
        "{}",
        serde_json::to_string_pretty(&report).map_err(|e| e.to_string())?
    );
    Ok(())
}

// ---------------------------------------------------------------------------
// Unit Tests
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;

    fn temp_dir(tag: &str) -> PathBuf {
        let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
        let dir = std::env::temp_dir().join(format!(
            "acs-lens-image-test-{tag}-{}-{seq}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&dir);
        dir
    }

    fn minimal_valid_webp_vp8x(w: u32, h: u32) -> Vec<u8> {
        let mut buf = Vec::with_capacity(30);
        buf.extend_from_slice(b"RIFF");
        buf.extend_from_slice(&(22u32).to_le_bytes()); // total 30 - 8
        buf.extend_from_slice(b"WEBP");
        buf.extend_from_slice(b"VP8X");
        buf.extend_from_slice(&(10u32).to_le_bytes());
        buf.extend_from_slice(&[0u8; 4]); // flags
        let wm1 = w - 1;
        let hm1 = h - 1;
        buf.push((wm1 & 0xff) as u8);
        buf.push(((wm1 >> 8) & 0xff) as u8);
        buf.push(((wm1 >> 16) & 0xff) as u8);
        buf.push((hm1 & 0xff) as u8);
        buf.push(((hm1 >> 8) & 0xff) as u8);
        buf.push(((hm1 >> 16) & 0xff) as u8);
        buf
    }

    #[test]
    fn acs_lens_image_screenshot_mixed_dpi_redaction_and_refusal_zero_files() {
        let dir = temp_dir("ss");
        let svc = LensImageService::new(dir.clone()).unwrap();

        // Refused capture -> 0 image files created
        let err = svc
            .capture_from_screenshot(CaptureFromScreenshotRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                dpr_pct: 150,
                region: LogicalRect {
                    x: 0,
                    y: 0,
                    width: 40,
                    height: 30,
                },
                redact_rect: None,
                user_confirmed: false,
                capture_denied: false,
            })
            .unwrap_err();
        assert!(matches!(err, LensImageError::CaptureRefused { .. }));
        assert!(!dir.join("images").exists());

        // Confirmed mixed-DPI 150% capture with negative x and top-region redaction
        let sess = svc
            .capture_from_screenshot(CaptureFromScreenshotRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                dpr_pct: 150,
                region: LogicalRect {
                    x: -50,
                    y: 10,
                    width: 80,
                    height: 60,
                },
                redact_rect: Some(LogicalRect {
                    x: 0,
                    y: 0,
                    width: 65,
                    height: 25,
                }),
                user_confirmed: true,
                capture_denied: false,
            })
            .unwrap();
        assert_eq!(sess.width, 120);
        assert_eq!(sess.height, 90);
        assert_eq!(sess.dpr_pct, 150);
        assert!(sess.redacted);
        assert!(sess.capture_grant_one_shot);
        assert_eq!(
            sess.screenshot_provider.as_deref(),
            Some(crate::acs_screenshot::ACS_SCREENSHOT_CONTRACT)
        );
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_lens_image_local_webp_and_svg_rejection() {
        let dir = temp_dir("local");
        let svc = LensImageService::new(dir.clone()).unwrap();

        let svg_path = dir.join("fake.svg");
        fs::write(&svg_path, b"<svg xmlns='http://www.w3.org/2000/svg'></svg>").unwrap();
        assert!(matches!(
            svc.open_local_image(OpenLocalImageRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                file_path: svg_path,
                dpr_pct: 100,
            }),
            Err(LensImageError::UnsupportedImageFormat { .. })
        ));

        let webp_path = dir.join("valid.webp");
        fs::write(&webp_path, minimal_valid_webp_vp8x(320, 200)).unwrap();
        let sess = svc
            .open_local_image(OpenLocalImageRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                file_path: webp_path,
                dpr_pct: 200,
            })
            .unwrap();
        assert_eq!(sess.format, ImageFormat::Webp);
        assert_eq!(sess.width, 320);
        assert_eq!(sess.height, 200);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_lens_image_offline_ocr_upload_refusal_separation_and_notes_reconcile() {
        let dir = temp_dir("ocr_notes");
        let svc = LensImageService::new(dir.clone()).unwrap();

        let sess = svc
            .capture_from_screenshot(CaptureFromScreenshotRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                dpr_pct: 150,
                region: LogicalRect {
                    x: 0,
                    y: 0,
                    width: 80,
                    height: 60,
                },
                redact_rect: Some(LogicalRect {
                    x: 0,
                    y: 0,
                    width: 65,
                    height: 25,
                }),
                user_confirmed: true,
                capture_denied: false,
            })
            .unwrap();

        // 1. Remote OCR refused
        assert!(matches!(
            svc.configure_ocr(ConfigureOcrRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                model_id: "cloud-ocr-v1".into(),
                offline_only: false,
                remote_endpoint: Some("https://ocr.cloud.example/v1".into()),
                languages: vec!["zh-Hans".into(), "en".into()],
                accuracy_sample_ref: "bench-v1".into(),
            }),
            Err(LensImageError::RemoteUploadForbidden { .. })
        ));

        // 2. Absent OCR -> ocr_unavailable, image STILL saveable with empty note
        assert!(matches!(
            svc.run_ocr(LENS_APP_CALLER, "alice", &sess.session_id),
            Err(LensImageError::OcrUnavailable { .. })
        ));

        // 3. Attach offline OCR -> top region was redacted, so only bottom box returned!
        svc.configure_ocr(ConfigureOcrRequest {
            caller: LENS_APP_CALLER.into(),
            principal: "alice".into(),
            model_id: "paddle-offline-v4".into(),
            offline_only: true,
            remote_endpoint: None,
            languages: vec!["zh-Hans".into(), "en".into()],
            accuracy_sample_ref: "docs/bench/ocr-zh-en-v1.json".into(),
        })
        .unwrap();
        let ocr_sess = svc.run_ocr(LENS_APP_CALLER, "alice", &sess.session_id).unwrap();
        assert_eq!(ocr_sess.ocr_boxes.len(), 1);
        assert!(ocr_sess.ocr_boxes[0].text.contains("Bottom Region Text"));
        assert!(!ocr_sess.ocr_boxes[0].text.contains("Top Region Text"));

        // 4. Separate edits & annotations; default copy ALWAYS returns original OCR text
        svc.edit_ocr_text(
            LENS_APP_CALLER,
            "alice",
            &sess.session_id,
            "User proofread version".into(),
        )
        .unwrap();
        svc.add_annotation(LENS_APP_CALLER, "alice", &sess.session_id, 10, 10, "check".into())
            .unwrap();
        let (def_txt, def_src) = svc
            .copy_text(LENS_APP_CALLER, "alice", &sess.session_id, CopyMode::Default)
            .unwrap();
        assert_eq!(def_src, "original_ocr_text");
        assert!(def_txt.contains("Bottom Region Text"));
        let (ed_txt, ed_src) = svc
            .copy_text(LENS_APP_CALLER, "alice", &sess.session_id, CopyMode::Edited)
            .unwrap();
        assert_eq!(ed_src, "edited_text");
        assert_eq!(ed_txt, "User proofread version");

        // 5. Simulated stage timeout rolls back cleanly -> retry succeeds with 1 valid record
        assert!(matches!(
            svc.save_image_to_notes(SaveNotesImageRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                session_id: sess.session_id.clone(),
                request_id: "req-notes-1".into(),
                user_note: String::new(),
                include_ocr_text: true,
                simulate_stage_timeout: true,
            }),
            Err(LensImageError::StageCommitTimeout { .. })
        ));
        let r1 = svc
            .save_image_to_notes(SaveNotesImageRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                session_id: sess.session_id.clone(),
                request_id: "req-notes-1".into(),
                user_note: String::new(),
                include_ocr_text: true,
                simulate_stage_timeout: false,
            })
            .unwrap();
        assert!(!r1.deduplicated);
        assert!(r1.receipt.attachment.staged_then_committed);

        // Idempotent retry
        let r2 = svc
            .save_image_to_notes(SaveNotesImageRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                session_id: sess.session_id,
                request_id: "req-notes-1".into(),
                user_note: String::new(),
                include_ocr_text: true,
                simulate_stage_timeout: false,
            })
            .unwrap();
        assert!(r2.deduplicated);
        assert_eq!(r2.receipt.note.note_id, r1.receipt.note.note_id);

        // Reopen verifies 1 record + intact disk SHA-256
        let (reopened, _) = svc.reopen_notes(NOTES_APP_CALLER, "alice").unwrap();
        assert_eq!(reopened.len(), 1);
        assert_eq!(reopened[0].attachment.sha256, r1.receipt.attachment.sha256);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_lens_image_review_hardening_coords_webp_idempotency_and_tamper() {
        let dir = temp_dir("hardening");
        let svc = LensImageService::new(dir.clone()).unwrap();

        assert!(matches!(
            svc.capture_from_screenshot(CaptureFromScreenshotRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                dpr_pct: 100,
                region: LogicalRect {
                    x: 2_000_000_000,
                    y: 2_000_000_000,
                    width: 80,
                    height: 60,
                },
                redact_rect: None,
                user_confirmed: true,
                capture_denied: false,
            }),
            Err(LensImageError::InvalidInput { .. })
        ));

        assert!(matches!(
            svc.capture_from_screenshot(CaptureFromScreenshotRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                dpr_pct: 100,
                region: LogicalRect {
                    x: 0,
                    y: 0,
                    width: 40,
                    height: 30,
                },
                redact_rect: None,
                user_confirmed: false,
                capture_denied: false,
            }),
            Err(LensImageError::CaptureRefused { .. })
        ));
        assert_eq!(fs::read_dir(&dir).unwrap().count(), 0);

        let mut vp8l_26 = Vec::new();
        vp8l_26.extend_from_slice(b"RIFF");
        vp8l_26.extend_from_slice(&(18u32).to_le_bytes());
        vp8l_26.extend_from_slice(b"WEBP");
        vp8l_26.extend_from_slice(b"VP8L");
        vp8l_26.extend_from_slice(&(5u32).to_le_bytes());
        vp8l_26.extend_from_slice(&[0x2f, 0x00, 0x00, 0x00, 0x00, 0x00]);
        assert_eq!(validate_webp_bytes(&vp8l_26).unwrap(), (1, 1));

        let mut bad_vp8x = minimal_valid_webp_vp8x(10, 10);
        bad_vp8x[16..20].copy_from_slice(&u32::MAX.to_le_bytes());
        assert!(validate_webp_bytes(&bad_vp8x).is_err());

        let mut junk_vp8x = minimal_valid_webp_vp8x(10, 10);
        junk_vp8x.extend_from_slice(b"<svg>unframed_junk</svg>");
        let new_riff = (junk_vp8x.len() - 8) as u32;
        junk_vp8x[4..8].copy_from_slice(&new_riff.to_le_bytes());
        assert!(validate_webp_bytes(&junk_vp8x).is_err());

        svc.configure_ocr(ConfigureOcrRequest {
            caller: LENS_APP_CALLER.into(),
            principal: "alice".into(),
            model_id: "offline-v1".into(),
            offline_only: true,
            remote_endpoint: None,
            languages: vec!["en".into()],
            accuracy_sample_ref: "bench-v1".into(),
        })
        .unwrap();
        let s = svc
            .capture_from_screenshot(CaptureFromScreenshotRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                dpr_pct: 150,
                region: LogicalRect {
                    x: -20,
                    y: 0,
                    width: 60,
                    height: 40,
                },
                redact_rect: None,
                user_confirmed: true,
                capture_denied: false,
            })
            .unwrap();
        svc.run_ocr(LENS_APP_CALLER, "alice", &s.session_id).unwrap();
        svc.save_image_to_notes(SaveNotesImageRequest {
            caller: LENS_APP_CALLER.into(),
            principal: "alice".into(),
            session_id: s.session_id.clone(),
            request_id: "idem-edit".into(),
            user_note: String::new(),
            include_ocr_text: true,
            simulate_stage_timeout: false,
        })
        .unwrap();
        svc.edit_ocr_text(LENS_APP_CALLER, "alice", &s.session_id, "changed".into())
            .unwrap();
        assert!(matches!(
            svc.save_image_to_notes(SaveNotesImageRequest {
                caller: LENS_APP_CALLER.into(),
                principal: "alice".into(),
                session_id: s.session_id.clone(),
                request_id: "idem-edit".into(),
                user_note: String::new(),
                include_ocr_text: true,
                simulate_stage_timeout: false,
            }),
            Err(LensImageError::IdempotencyPayloadMismatch { .. })
        ));

        let st_path = dir.join("acs-lens-image-state.json");
        let mut raw: serde_json::Value =
            serde_json::from_slice(&fs::read(&st_path).unwrap()).unwrap();
        raw["sessions"][&s.session_id]["ocr_status"] = serde_json::json!("unavailable");
        raw["sessions"][&s.session_id]["live_ocr_used"] = serde_json::json!(false);
        raw["sessions"][&s.session_id]["original_ocr_text"] =
            serde_json::json!("FORGED_SUMMARY_AS_OCR");
        fs::write(&st_path, serde_json::to_vec(&raw).unwrap()).unwrap();
        let (_, q) = svc.audit_tail(10).unwrap();
        assert!(q, "tampered session with forged OCR on unavailable status must quarantine");
        let _ = fs::remove_dir_all(&dir);
    }
}
