//! PLAN-127 (ACS-12): Unified session clipboard service & policy layer (`acs.clipboard/1`).
//!
//! Design 11 §8.1 invariants:
//! - Hosted in-session by `os-desktop` (no new always-on daemon required; works
//!   without APE plugins, management UI, or network).
//! - Typed error semantics distinguish `Empty`, `UnsupportedFormat`,
//!   `PermissionDenied`, `PlatformUnavailable`, `StaleRevision`, and
//!   `InvalidPayload`, while [`LegacyClipboardAdapter`] preserves existing
//!   `Option<String>` / `bool` / `Vec<PathBuf>` callers.
//! - A single copy entry can carry multiple representations (text, staged PNG
//!   image ref, and strictly scoped file references). Consumers negotiate their
//!   preferred representation and pin `revision` between preview and paste so
//!   concurrent clipboard changes never silently paste the wrong item.
//! - Copying file references grants access ONLY to the selected canonical file
//!   paths (`FileRefGrant`) — never to parent directories or unselected siblings.
//! - Images use short-lived session-owned staging files; consumers (e.g., Notes,
//!   Paint) take over ownership by copying into their own durable attachment
//!   directory so clearing the clipboard or ending the session deletes staged
//!   temp files without invalidating saved notes.
//! - History is OFF by default, separately authorized (`HistoryManage`),
//!   isolated per `(user_id, session_id)`, bounded by item count and total byte
//!   size, supports pause/delete-one/clear/session-exit cleanup, and excludes
//!   sensitive (`Sensitivity::Protected`) and known private sources.
//! - Panel observer faults never block ordinary copy/paste.
//! - Structured audit events follow a strict content-free allowlist (ACS-14 ready).

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::fmt;
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Instant, SystemTime, UNIX_EPOCH};

pub const ACS_CLIPBOARD_CONTRACT: &str = "acs.clipboard/1";
pub const MAX_IMAGE_PIXELS: u64 = 64_000_000;
pub const MAX_IMAGE_BYTES: usize = 32 * 1024 * 1024;
pub const DEFAULT_HISTORY_MAX_ITEMS: usize = 25;
pub const DEFAULT_HISTORY_MAX_BYTES: usize = 16 * 1024 * 1024;
pub const MAX_AUDIT_EVENTS: usize = 1024;

// ---------------------------------------------------------------------------
// Errors & Result Types
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum ClipboardError {
    Empty,
    UnsupportedFormat {
        requested: Vec<FormatKind>,
        available: Vec<FormatKind>,
    },
    PermissionDenied {
        caller: String,
        operation: String,
        reason: String,
    },
    PlatformUnavailable {
        detail: String,
    },
    StaleRevision {
        expected: u64,
        actual: u64,
    },
    InvalidPayload {
        detail: String,
    },
}

impl ClipboardError {
    pub fn result_code(&self) -> &'static str {
        match self {
            ClipboardError::Empty => "empty",
            ClipboardError::UnsupportedFormat { .. } => "unsupported_format",
            ClipboardError::PermissionDenied { .. } => "permission_denied",
            ClipboardError::PlatformUnavailable { .. } => "platform_unavailable",
            ClipboardError::StaleRevision { .. } => "stale_revision",
            ClipboardError::InvalidPayload { .. } => "invalid_payload",
        }
    }
}

impl fmt::Display for ClipboardError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ClipboardError::Empty => write!(f, "clipboard is empty"),
            ClipboardError::UnsupportedFormat {
                requested,
                available,
            } => write!(
                f,
                "unsupported clipboard format: requested={requested:?}, available={available:?}"
            ),
            ClipboardError::PermissionDenied {
                caller,
                operation,
                reason,
            } => write!(
                f,
                "permission denied for caller '{caller}' on '{operation}': {reason}"
            ),
            ClipboardError::PlatformUnavailable { detail } => {
                write!(f, "platform clipboard unavailable: {detail}")
            }
            ClipboardError::StaleRevision { expected, actual } => write!(
                f,
                "stale clipboard revision: expected={expected}, actual={actual}"
            ),
            ClipboardError::InvalidPayload { detail } => {
                write!(f, "invalid clipboard payload: {detail}")
            }
        }
    }
}

impl std::error::Error for ClipboardError {}

// ---------------------------------------------------------------------------
// Core Data Model
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum FormatKind {
    Text,
    ImagePng,
    FileRefs,
}

impl FormatKind {
    pub fn as_str(self) -> &'static str {
        match self {
            FormatKind::Text => "text",
            FormatKind::ImagePng => "image_png",
            FormatKind::FileRefs => "file_refs",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Sensitivity {
    Normal,
    Protected,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SourceKind {
    StandardApp,
    PasswordField,
    SecretPrompt,
    PrivateBrowsing,
}

impl SourceKind {
    pub fn is_known_private(self) -> bool {
        matches!(
            self,
            SourceKind::PasswordField | SourceKind::SecretPrompt | SourceKind::PrivateBrowsing
        )
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ClipboardPermission {
    Read,
    Write,
    Clear,
    HistoryManage,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct CallerContext {
    pub user_id: String,
    pub session_id: String,
    pub app_id: String,
    pub source_kind: SourceKind,
}

impl CallerContext {
    pub fn standard(user_id: &str, session_id: &str, app_id: &str) -> Self {
        Self {
            user_id: user_id.to_string(),
            session_id: session_id.to_string(),
            app_id: app_id.to_string(),
            source_kind: SourceKind::StandardApp,
        }
    }

    pub fn private_source(
        user_id: &str,
        session_id: &str,
        app_id: &str,
        source_kind: SourceKind,
    ) -> Self {
        Self {
            user_id: user_id.to_string(),
            session_id: session_id.to_string(),
            app_id: app_id.to_string(),
            source_kind,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ImageMeta {
    pub ref_id: String,
    pub staged_path: PathBuf,
    pub width: u32,
    pub height: u32,
    pub byte_len: usize,
    pub sha256: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct FileRefGrant {
    pub revision: u64,
    pub selected_paths: Vec<PathBuf>,
}

impl FileRefGrant {
    /// Strict least-privilege check: grants access ONLY to the exact canonical
    /// file paths explicitly copied into this entry. Parent directories,
    /// unselected sibling files, and `..` traversal paths are always rejected.
    pub fn verify_access(&self, caller_app: &str, requested: &Path) -> Result<PathBuf, ClipboardError> {
        if requested
            .components()
            .any(|c| matches!(c, Component::ParentDir))
        {
            return Err(ClipboardError::PermissionDenied {
                caller: caller_app.to_string(),
                operation: "file_ref_access".to_string(),
                reason: "parent_traversal_rejected".to_string(),
            });
        }
        let canonical = std::fs::canonicalize(requested).map_err(|_| {
            ClipboardError::PermissionDenied {
                caller: caller_app.to_string(),
                operation: "file_ref_access".to_string(),
                reason: "ungranted_or_missing_path".to_string(),
            }
        })?;
        if !canonical.is_file() {
            return Err(ClipboardError::PermissionDenied {
                caller: caller_app.to_string(),
                operation: "file_ref_access".to_string(),
                reason: "non_regular_file_access_not_granted".to_string(),
            });
        }
        if self.selected_paths.iter().any(|p| p == &canonical) {
            Ok(canonical)
        } else {
            Err(ClipboardError::PermissionDenied {
                caller: caller_app.to_string(),
                operation: "file_ref_access".to_string(),
                reason: "path_outside_selected_file_refs".to_string(),
            })
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ClipboardEntry {
    pub revision: u64,
    pub source_app: String,
    pub created_at_ms: u64,
    pub sensitivity: Sensitivity,
    pub text: Option<String>,
    pub image: Option<ImageMeta>,
    pub files: Option<FileRefGrant>,
}

impl ClipboardEntry {
    pub fn formats(&self) -> Vec<FormatKind> {
        let mut out = Vec::new();
        if self.text.is_some() {
            out.push(FormatKind::Text);
        }
        if self.image.is_some() {
            out.push(FormatKind::ImagePng);
        }
        if self
            .files
            .as_ref()
            .is_some_and(|g| !g.selected_paths.is_empty())
        {
            out.push(FormatKind::FileRefs);
        }
        out
    }

    pub fn estimated_bytes(&self) -> usize {
        let text_bytes = self.text.as_ref().map_or(0, |s| s.len());
        let img_bytes = self.image.as_ref().map_or(0, |i| i.byte_len);
        let file_bytes = self.files.as_ref().map_or(0, |g| {
            g.selected_paths
                .iter()
                .map(|p| p.as_os_str().len())
                .sum::<usize>()
        });
        text_bytes + img_bytes + file_bytes
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ClipboardPreview {
    pub revision: u64,
    pub source_app: String,
    pub created_at_ms: u64,
    pub sensitivity: Sensitivity,
    pub formats: Vec<FormatKind>,
    pub text_char_count: Option<usize>,
    pub image_dimensions: Option<(u32, u32)>,
    pub image_byte_len: Option<usize>,
    pub file_count: usize,
}

impl ClipboardPreview {
    fn from_entry(entry: &ClipboardEntry) -> Self {
        Self {
            revision: entry.revision,
            source_app: entry.source_app.clone(),
            created_at_ms: entry.created_at_ms,
            sensitivity: entry.sensitivity,
            formats: entry.formats(),
            text_char_count: entry.text.as_ref().map(|t| t.chars().count()),
            image_dimensions: entry.image.as_ref().map(|i| (i.width, i.height)),
            image_byte_len: entry.image.as_ref().map(|i| i.byte_len),
            file_count: entry
                .files
                .as_ref()
                .map_or(0, |g| g.selected_paths.len()),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum NegotiatedPayload {
    Text {
        revision: u64,
        text: String,
    },
    ImagePng {
        revision: u64,
        image: ImageMeta,
    },
    FileRefs {
        revision: u64,
        grant: FileRefGrant,
    },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct TakenAttachment {
    pub revision: u64,
    pub consumer_app: String,
    pub attachment_path: PathBuf,
    pub width: u32,
    pub height: u32,
    pub byte_len: usize,
    pub sha256: String,
}

#[derive(Clone, Debug, Default)]
pub struct ClipboardWriteRequest {
    pub text: Option<String>,
    pub image_png_bytes: Option<Vec<u8>>,
    pub files: Vec<PathBuf>,
    pub sensitivity: Option<Sensitivity>,
}

// ---------------------------------------------------------------------------
// History Policy, Authorization & Audit (Content-Free Allowlist)
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct HistoryPolicy {
    pub enabled: bool,
    pub paused: bool,
    pub max_items: usize,
    pub max_total_bytes: usize,
    pub private_apps: BTreeSet<String>,
}

impl Default for HistoryPolicy {
    fn default() -> Self {
        Self {
            enabled: false, // Design 11 §8.1: history defaults to OFF
            paused: false,
            max_items: DEFAULT_HISTORY_MAX_ITEMS,
            max_total_bytes: DEFAULT_HISTORY_MAX_BYTES,
            private_apps: BTreeSet::new(),
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct AuthorizationPolicy {
    pub grants: BTreeMap<String, BTreeSet<ClipboardPermission>>,
    pub default_app_grants: BTreeSet<ClipboardPermission>,
}

impl AuthorizationPolicy {
    pub fn desktop_default() -> Self {
        let mut default_app_grants = BTreeSet::new();
        default_app_grants.insert(ClipboardPermission::Read);
        default_app_grants.insert(ClipboardPermission::Write);
        default_app_grants.insert(ClipboardPermission::Clear);

        let mut grants = BTreeMap::new();
        let mut panel_perms = default_app_grants.clone();
        panel_perms.insert(ClipboardPermission::HistoryManage);
        grants.insert("acs-clipboard-panel".to_string(), panel_perms.clone());
        grants.insert("auto-os-config".to_string(), panel_perms);

        Self {
            grants,
            default_app_grants,
        }
    }

    pub fn set_app_permissions(
        &mut self,
        app_id: &str,
        perms: impl IntoIterator<Item = ClipboardPermission>,
    ) {
        self.grants
            .insert(app_id.to_string(), perms.into_iter().collect());
    }

    pub fn is_allowed(&self, app_id: &str, perm: ClipboardPermission) -> bool {
        if let Some(specific) = self.grants.get(app_id) {
            specific.contains(&perm)
        } else {
            self.default_app_grants.contains(&perm)
        }
    }
}

/// Content-free structured diagnostic event (ACS-14 allowlist).
/// NEVER contains clipboard text, image bytes, test markers, or full file paths.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ClipboardAuditEvent {
    pub timestamp_ms: u64,
    pub level: String,
    pub capability: String,
    pub op: String,
    pub result_code: String,
    pub duration_ms: u64,
    pub correlation_id: String,
    pub source_app: String,
    pub format_kinds: Vec<String>,
    pub revision: Option<u64>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct PanelHealth {
    pub healthy: bool,
    pub fault_count: u64,
    pub last_error: Option<String>,
}

// ---------------------------------------------------------------------------
// Platform Backend & Panel Observer Seams
// ---------------------------------------------------------------------------

pub trait ClipboardBackend: Send + Sync {
    fn backend_name(&self) -> &'static str;
    fn read_text(&self) -> Result<Option<String>, ClipboardError>;
    fn write_text(&self, text: &str) -> Result<(), ClipboardError>;
    fn clear(&self) -> Result<(), ClipboardError>;
}

/// Deterministic in-memory backend used in isolated verification & headless sessions
/// without touching a user's live desktop clipboard.
#[derive(Default)]
pub struct MemoryClipboardBackend {
    text: Mutex<Option<String>>,
    unavailable: AtomicBool,
}

impl MemoryClipboardBackend {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn set_unavailable(&self, unavailable: bool) {
        self.unavailable.store(unavailable, Ordering::SeqCst);
    }

    pub fn inject_external_text(&self, text: Option<String>) {
        if let Ok(mut g) = self.text.lock() {
            *g = text;
        }
    }
}

impl ClipboardBackend for MemoryClipboardBackend {
    fn backend_name(&self) -> &'static str {
        "memory"
    }

    fn read_text(&self) -> Result<Option<String>, ClipboardError> {
        if self.unavailable.load(Ordering::SeqCst) {
            return Err(ClipboardError::PlatformUnavailable {
                detail: "simulated_platform_unavailable".to_string(),
            });
        }
        Ok(self.text.lock().ok().and_then(|g| g.clone()))
    }

    fn write_text(&self, text: &str) -> Result<(), ClipboardError> {
        if self.unavailable.load(Ordering::SeqCst) {
            return Err(ClipboardError::PlatformUnavailable {
                detail: "simulated_platform_unavailable".to_string(),
            });
        }
        if let Ok(mut g) = self.text.lock() {
            *g = Some(text.to_string());
        }
        Ok(())
    }

    fn clear(&self) -> Result<(), ClipboardError> {
        if self.unavailable.load(Ordering::SeqCst) {
            return Err(ClipboardError::PlatformUnavailable {
                detail: "simulated_platform_unavailable".to_string(),
            });
        }
        if let Ok(mut g) = self.text.lock() {
            *g = None;
        }
        Ok(())
    }
}

/// Live OS clipboard backend delegating to `auto_ui_runtime::ui::clipboard`
/// (arboard / host clipboard proxy). Returns `PlatformUnavailable` cleanly when
/// no display server or clipboard bridge is accessible.
pub struct PlatformClipboardBackend;

impl ClipboardBackend for PlatformClipboardBackend {
    fn backend_name(&self) -> &'static str {
        "platform_autoui_bridge"
    }

    fn read_text(&self) -> Result<Option<String>, ClipboardError> {
        if !cfg!(windows)
            && std::env::var_os("DISPLAY").is_none()
            && std::env::var_os("WAYLAND_DISPLAY").is_none()
            && !auto_ui_runtime::ui::clipboard::is_host_clipboard_proxy_enabled()
        {
            return Err(ClipboardError::PlatformUnavailable {
                detail: "no_display_or_host_clipboard_proxy".to_string(),
            });
        }
        Ok(auto_ui_runtime::ui::clipboard::clipboard_get())
    }

    fn write_text(&self, text: &str) -> Result<(), ClipboardError> {
        if !cfg!(windows)
            && std::env::var_os("DISPLAY").is_none()
            && std::env::var_os("WAYLAND_DISPLAY").is_none()
            && !auto_ui_runtime::ui::clipboard::is_host_clipboard_proxy_enabled()
        {
            return Err(ClipboardError::PlatformUnavailable {
                detail: "no_display_or_host_clipboard_proxy".to_string(),
            });
        }
        if auto_ui_runtime::ui::clipboard::clipboard_set(text) {
            Ok(())
        } else {
            Err(ClipboardError::PlatformUnavailable {
                detail: "platform_clipboard_write_failed".to_string(),
            })
        }
    }

    fn clear(&self) -> Result<(), ClipboardError> {
        if !cfg!(windows)
            && std::env::var_os("DISPLAY").is_none()
            && std::env::var_os("WAYLAND_DISPLAY").is_none()
            && !auto_ui_runtime::ui::clipboard::is_host_clipboard_proxy_enabled()
        {
            return Err(ClipboardError::PlatformUnavailable {
                detail: "no_display_or_host_clipboard_proxy".to_string(),
            });
        }
        let _ = auto_ui_runtime::ui::clipboard::clipboard_set("");
        Ok(())
    }
}

pub trait ClipboardPanelObserver: Send + Sync {
    fn on_entry_updated(&self, preview: &ClipboardPreview) -> Result<(), String>;
    fn on_cleared(&self) -> Result<(), String>;
}

// ---------------------------------------------------------------------------
// Pure PNG Validation & Checksum Helpers (Zero Extra Crate Dependencies)
// ---------------------------------------------------------------------------

const PNG_SIGNATURE: [u8; 8] = [0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A];

fn crc32_ieee(data: &[u8]) -> u32 {
    let mut crc: u32 = 0xFFFF_FFFF;
    for &b in data {
        crc ^= b as u32;
        for _ in 0..8 {
            let mask = (crc & 1).wrapping_neg();
            crc = (crc >> 1) ^ (0xEDB8_8320 & mask);
        }
    }
    !crc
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

/// Validates PNG header signature, walks every chunk checking bounds & CRC32,
/// enforces IHDR first (13 bytes, non-zero dimensions, <=64MP), requires at
/// least one non-empty IDAT chunk, requires final IEND with length 0 and exact
/// CRC (`0xAE426082`) with zero trailing bytes, and enforces the 32MB cap.
/// Returns `(width, height, sha256_hex)`.
pub fn validate_png_bytes(bytes: &[u8]) -> Result<(u32, u32, String), ClipboardError> {
    if bytes.len() > MAX_IMAGE_BYTES {
        return Err(ClipboardError::InvalidPayload {
            detail: format!("png exceeds max byte size ({MAX_IMAGE_BYTES})"),
        });
    }
    if bytes.len() < 45 || bytes[..8] != PNG_SIGNATURE {
        return Err(ClipboardError::InvalidPayload {
            detail: "invalid PNG signature".to_string(),
        });
    }

    let mut offset = 8usize;
    let mut chunk_index = 0usize;
    let mut dims: Option<(u32, u32)> = None;
    let mut has_idat = false;
    let mut saw_iend = false;

    while offset < bytes.len() {
        if saw_iend {
            return Err(ClipboardError::InvalidPayload {
                detail: "trailing bytes after PNG IEND chunk".to_string(),
            });
        }
        if offset + 12 > bytes.len() {
            return Err(ClipboardError::InvalidPayload {
                detail: "truncated PNG chunk header".to_string(),
            });
        }
        let len = u32::from_be_bytes([
            bytes[offset],
            bytes[offset + 1],
            bytes[offset + 2],
            bytes[offset + 3],
        ]) as usize;
        let type_start = offset + 4;
        let data_start = offset + 8;
        let data_end = data_start
            .checked_add(len)
            .ok_or_else(|| ClipboardError::InvalidPayload {
                detail: "PNG chunk length overflow".to_string(),
            })?;
        let crc_end = data_end
            .checked_add(4)
            .ok_or_else(|| ClipboardError::InvalidPayload {
                detail: "PNG chunk CRC offset overflow".to_string(),
            })?;
        if crc_end > bytes.len() {
            return Err(ClipboardError::InvalidPayload {
                detail: "truncated PNG chunk payload".to_string(),
            });
        }

        let chunk_type = &bytes[type_start..data_start];
        let expected_crc = u32::from_be_bytes([
            bytes[data_end],
            bytes[data_end + 1],
            bytes[data_end + 2],
            bytes[data_end + 3],
        ]);
        let actual_crc = crc32_ieee(&bytes[type_start..data_end]);
        if expected_crc != actual_crc {
            return Err(ClipboardError::InvalidPayload {
                detail: "PNG chunk CRC mismatch".to_string(),
            });
        }

        if chunk_index == 0 {
            if chunk_type != b"IHDR" || len != 13 {
                return Err(ClipboardError::InvalidPayload {
                    detail: "missing or malformed PNG IHDR chunk".to_string(),
                });
            }
            let width = u32::from_be_bytes([
                bytes[data_start],
                bytes[data_start + 1],
                bytes[data_start + 2],
                bytes[data_start + 3],
            ]);
            let height = u32::from_be_bytes([
                bytes[data_start + 4],
                bytes[data_start + 5],
                bytes[data_start + 6],
                bytes[data_start + 7],
            ]);
            if width == 0 || height == 0 {
                return Err(ClipboardError::InvalidPayload {
                    detail: "PNG dimensions must be non-zero".to_string(),
                });
            }
            if (width as u64).saturating_mul(height as u64) > MAX_IMAGE_PIXELS {
                return Err(ClipboardError::InvalidPayload {
                    detail: format!("PNG exceeds {MAX_IMAGE_PIXELS} pixel limit"),
                });
            }
            dims = Some((width, height));
        } else if chunk_type == b"IHDR" {
            return Err(ClipboardError::InvalidPayload {
                detail: "duplicate PNG IHDR chunk".to_string(),
            });
        } else if chunk_type == b"IDAT" {
            if len > 0 {
                has_idat = true;
            }
        } else if chunk_type == b"IEND" {
            if len != 0 || expected_crc != 0xAE42_6082 {
                return Err(ClipboardError::InvalidPayload {
                    detail: "malformed PNG IEND chunk".to_string(),
                });
            }
            saw_iend = true;
        }

        offset = crc_end;
        chunk_index += 1;
    }

    let (width, height) = dims.ok_or_else(|| ClipboardError::InvalidPayload {
        detail: "missing PNG IHDR chunk".to_string(),
    })?;
    if !has_idat {
        return Err(ClipboardError::InvalidPayload {
            detail: "PNG missing non-empty IDAT image data".to_string(),
        });
    }
    if !saw_iend {
        return Err(ClipboardError::InvalidPayload {
            detail: "PNG missing IEND trailer".to_string(),
        });
    }
    let sha256 = sha256_hex(bytes);
    Ok((width, height, sha256))
}

/// Sanitizes an untrusted app identifier into a single safe filename stem
/// (ASCII alphanumeric, `-`, `_` only) so it can never introduce path
/// traversal or directory separators.
fn sanitize_filename_stem(raw: &str) -> String {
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
        "consumer".to_string()
    } else {
        cleaned
    }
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

/// Builds a valid uncompressed RGBA PNG byte stream (pure Rust, zero external
/// encoder crates) for deterministic cross-app verification tests.
pub fn encode_rgba_png(width: u32, height: u32, rgba: &[u8]) -> Result<Vec<u8>, String> {
    let expected = (width as usize)
        .checked_mul(height as usize)
        .and_then(|px| px.checked_mul(4))
        .ok_or_else(|| "image size overflow".to_string())?;
    if width == 0 || height == 0 || rgba.len() != expected {
        return Err("invalid RGBA dimensions or buffer length".to_string());
    }
    let mut raw = Vec::with_capacity((height as usize) * ((width as usize) * 4 + 1));
    let row_bytes = (width as usize) * 4;
    for y in 0..(height as usize) {
        raw.push(0u8); // filter type 0 (None)
        raw.extend_from_slice(&rgba[y * row_bytes..(y + 1) * row_bytes]);
    }
    // zlib stream using uncompressed stored blocks (RFC 1950 + RFC 1951)
    let mut zlib = Vec::with_capacity(raw.len() + 64);
    zlib.push(0x78); // CMF: deflate, 32K window
    zlib.push(0x01); // FLG: no dict, check bits valid (0x7801 % 31 == 0)
    let mut offset = 0usize;
    while offset < raw.len() {
        let chunk_len = (raw.len() - offset).min(65535);
        let is_final = offset + chunk_len >= raw.len();
        zlib.push(if is_final { 0x01 } else { 0x00 });
        let len16 = chunk_len as u16;
        let nlen16 = !len16;
        zlib.extend_from_slice(&len16.to_le_bytes());
        zlib.extend_from_slice(&nlen16.to_le_bytes());
        zlib.extend_from_slice(&raw[offset..offset + chunk_len]);
        offset += chunk_len;
    }
    zlib.extend_from_slice(&adler32(&raw).to_be_bytes());

    let mut out = Vec::with_capacity(zlib.len() + 64);
    out.extend_from_slice(&PNG_SIGNATURE);

    let write_chunk = |buf: &mut Vec<u8>, chunk_type: &[u8; 4], data: &[u8]| {
        buf.extend_from_slice(&(data.len() as u32).to_be_bytes());
        let crc_start = buf.len();
        buf.extend_from_slice(chunk_type);
        buf.extend_from_slice(data);
        let crc = crc32_ieee(&buf[crc_start..]);
        buf.extend_from_slice(&crc.to_be_bytes());
    };

    let mut ihdr = [0u8; 13];
    ihdr[0..4].copy_from_slice(&width.to_be_bytes());
    ihdr[4..8].copy_from_slice(&height.to_be_bytes());
    ihdr[8] = 8; // bit depth
    ihdr[9] = 6; // color type RGBA
    ihdr[10] = 0; // compression
    ihdr[11] = 0; // filter
    ihdr[12] = 0; // interlace
    write_chunk(&mut out, b"IHDR", &ihdr);
    write_chunk(&mut out, b"IDAT", &zlib);
    write_chunk(&mut out, b"IEND", &[]);
    Ok(out)
}

fn now_epoch_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

// ---------------------------------------------------------------------------
// Session Clipboard Service (`acs.clipboard/1`)
// ---------------------------------------------------------------------------

pub struct ClipboardService {
    owner_user_id: String,
    owner_session_id: String,
    staging_dir: PathBuf,
    backend: Arc<dyn ClipboardBackend>,
    auth: AuthorizationPolicy,
    history_policy: HistoryPolicy,
    next_revision: AtomicU64,
    next_corr: AtomicU64,
    current: Option<ClipboardEntry>,
    history: VecDeque<ClipboardEntry>,
    audit_log: VecDeque<ClipboardAuditEvent>,
    audit_dropped_count: u64,
    panel_observer: Option<Arc<dyn ClipboardPanelObserver>>,
    panel_health: PanelHealth,
}

impl ClipboardService {
    pub fn new(
        owner_user_id: impl Into<String>,
        owner_session_id: impl Into<String>,
        staging_dir: PathBuf,
        backend: Arc<dyn ClipboardBackend>,
    ) -> Result<Self, ClipboardError> {
        std::fs::create_dir_all(&staging_dir).map_err(|e| ClipboardError::PlatformUnavailable {
            detail: format!("failed to create staging dir: {e}"),
        })?;
        Ok(Self {
            owner_user_id: owner_user_id.into(),
            owner_session_id: owner_session_id.into(),
            staging_dir,
            backend,
            auth: AuthorizationPolicy::desktop_default(),
            history_policy: HistoryPolicy::default(),
            next_revision: AtomicU64::new(1),
            next_corr: AtomicU64::new(1),
            current: None,
            history: VecDeque::new(),
            audit_log: VecDeque::new(),
            audit_dropped_count: 0,
            panel_observer: None,
            panel_health: PanelHealth {
                healthy: true,
                fault_count: 0,
                last_error: None,
            },
        })
    }

    pub fn staging_dir(&self) -> &Path {
        &self.staging_dir
    }

    pub fn auth_mut(&mut self) -> &mut AuthorizationPolicy {
        &mut self.auth
    }

    pub fn history_policy(&self) -> &HistoryPolicy {
        &self.history_policy
    }

    pub fn panel_health(&self) -> &PanelHealth {
        &self.panel_health
    }

    pub fn set_panel_observer(&mut self, observer: Option<Arc<dyn ClipboardPanelObserver>>) {
        self.panel_observer = observer;
    }

    pub fn audit_events(&self) -> Vec<ClipboardAuditEvent> {
        self.audit_log.iter().cloned().collect()
    }

    pub fn audit_dropped_count(&self) -> u64 {
        self.audit_dropped_count
    }

    fn next_correlation_id(&self) -> String {
        let id = self.next_corr.fetch_add(1, Ordering::Relaxed);
        format!("clip-{id:06}")
    }

    fn record_audit(
        &mut self,
        started: Instant,
        op: &'static str,
        caller: &CallerContext,
        result_code: &'static str,
        formats: &[FormatKind],
        revision: Option<u64>,
    ) {
        let level = match result_code {
            "ok" | "empty" => "info",
            "unsupported_format" | "stale_revision" | "permission_denied" => "warn",
            _ => "error",
        };
        if self.audit_log.len() >= MAX_AUDIT_EVENTS {
            self.audit_log.pop_front();
            self.audit_dropped_count += 1;
        }
        self.audit_log.push_back(ClipboardAuditEvent {
            timestamp_ms: now_epoch_ms(),
            level: level.to_string(),
            capability: "clipboard".to_string(),
            op: op.to_string(),
            result_code: result_code.to_string(),
            duration_ms: started.elapsed().as_millis() as u64,
            correlation_id: self.next_correlation_id(),
            source_app: caller.app_id.clone(),
            format_kinds: formats.iter().map(|f| f.as_str().to_string()).collect(),
            revision,
        });
    }

    fn authorize(
        &self,
        caller: &CallerContext,
        perm: ClipboardPermission,
        op: &str,
    ) -> Result<(), ClipboardError> {
        if caller.user_id != self.owner_user_id || caller.session_id != self.owner_session_id {
            return Err(ClipboardError::PermissionDenied {
                caller: caller.app_id.clone(),
                operation: op.to_string(),
                reason: "cross_session_access_denied".to_string(),
            });
        }
        if !self.auth.is_allowed(&caller.app_id, perm) {
            return Err(ClipboardError::PermissionDenied {
                caller: caller.app_id.clone(),
                operation: op.to_string(),
                reason: format!("missing_permission:{perm:?}"),
            });
        }
        Ok(())
    }

    fn is_staged_path_referenced(&self, path: &Path) -> bool {
        let in_current = self
            .current
            .as_ref()
            .and_then(|e| e.image.as_ref())
            .is_some_and(|img| img.staged_path == path);
        if in_current {
            return true;
        }
        self.history
            .iter()
            .any(|e| e.image.as_ref().is_some_and(|img| img.staged_path == path))
    }

    fn gc_unreferenced_staged_file(&self, candidate: Option<&ImageMeta>) {
        if let Some(img) = candidate {
            if !self.is_staged_path_referenced(&img.staged_path) {
                let _ = std::fs::remove_file(&img.staged_path);
            }
        }
    }

    fn notify_panel_updated(&mut self, preview: &ClipboardPreview) {
        if let Some(observer) = self.panel_observer.clone() {
            let outcome = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                observer.on_entry_updated(preview)
            }));
            match outcome {
                Ok(Ok(())) => {
                    self.panel_health.healthy = true;
                    self.panel_health.last_error = None;
                }
                Ok(Err(err)) => {
                    self.panel_health.healthy = false;
                    self.panel_health.fault_count += 1;
                    self.panel_health.last_error = Some(err);
                }
                Err(_) => {
                    self.panel_health.healthy = false;
                    self.panel_health.fault_count += 1;
                    self.panel_health.last_error = Some("panel_observer_panicked".to_string());
                }
            }
        }
    }

    fn notify_panel_cleared(&mut self) {
        if let Some(observer) = self.panel_observer.clone() {
            let outcome = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                observer.on_cleared()
            }));
            match outcome {
                Ok(Ok(())) => {
                    self.panel_health.healthy = true;
                    self.panel_health.last_error = None;
                }
                Ok(Err(err)) => {
                    self.panel_health.healthy = false;
                    self.panel_health.fault_count += 1;
                    self.panel_health.last_error = Some(err);
                }
                Err(_) => {
                    self.panel_health.healthy = false;
                    self.panel_health.fault_count += 1;
                    self.panel_health.last_error = Some("panel_observer_panicked".to_string());
                }
            }
        }
    }

    /// Reconciles `self.current` against external OS clipboard text changes so
    /// writes from outside apps advance the monotonic revision and trigger
    /// `StaleRevision` on outdated pinned previews.
    fn sync_external_backend(&mut self) -> Result<(), ClipboardError> {
        match self.backend.read_text() {
            Ok(Some(ext_text)) if !ext_text.is_empty() => {
                let changed = self
                    .current
                    .as_ref()
                    .and_then(|e| e.text.as_deref())
                    != Some(ext_text.as_str());
                if changed {
                    let rev = self.next_revision.fetch_add(1, Ordering::SeqCst);
                    let entry = ClipboardEntry {
                        revision: rev,
                        source_app: "external-platform".to_string(),
                        created_at_ms: now_epoch_ms(),
                        sensitivity: Sensitivity::Normal,
                        text: Some(ext_text),
                        image: None,
                        files: None,
                    };
                    let preview = ClipboardPreview::from_entry(&entry);
                    let prev = self.current.replace(entry.clone());
                    self.gc_unreferenced_staged_file(prev.as_ref().and_then(|e| e.image.as_ref()));
                    self.maybe_record_history(entry);
                    self.notify_panel_updated(&preview);
                }
                Ok(())
            }
            Ok(_) => Ok(()),
            Err(err) => {
                if self.current.is_none() {
                    Err(err)
                } else {
                    Ok(())
                }
            }
        }
    }

    /// Write a multi-format clipboard entry.
    pub fn write_entry(
        &mut self,
        caller: &CallerContext,
        req: ClipboardWriteRequest,
    ) -> Result<ClipboardPreview, ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller, ClipboardPermission::Write, "write_entry") {
            self.record_audit(started, "write_entry", caller, err.result_code(), &[], None);
            return Err(err);
        }

        if req.text.is_none() && req.image_png_bytes.is_none() && req.files.is_empty() {
            let err = ClipboardError::InvalidPayload {
                detail: "write request must include at least one representation".to_string(),
            };
            self.record_audit(started, "write_entry", caller, err.result_code(), &[], None);
            return Err(err);
        }

        let rev = self.next_revision.fetch_add(1, Ordering::SeqCst);

        // 1. Validate & canonicalize selected file references (strict file-only scope)
        let files_grant = if !req.files.is_empty() {
            let mut canonical_paths = Vec::with_capacity(req.files.len());
            let mut seen = BTreeSet::new();
            for p in &req.files {
                let canon = match std::fs::canonicalize(p) {
                    Ok(c) => c,
                    Err(_) => {
                        let err = ClipboardError::InvalidPayload {
                            detail: "selected file reference does not exist".to_string(),
                        };
                        self.record_audit(started, "write_entry", caller, err.result_code(), &[], None);
                        return Err(err);
                    }
                };
                if !canon.is_file() {
                    let err = ClipboardError::InvalidPayload {
                        detail: "file reference must point to a regular file, not a directory"
                            .to_string(),
                    };
                    self.record_audit(started, "write_entry", caller, err.result_code(), &[], None);
                    return Err(err);
                }
                if seen.insert(canon.clone()) {
                    canonical_paths.push(canon);
                }
            }
            Some(FileRefGrant {
                revision: rev,
                selected_paths: canonical_paths,
            })
        } else {
            None
        };

        // 2. Validate & stage PNG image in session-owned short-lived staging directory
        let staged_image = if let Some(png_bytes) = req.image_png_bytes.as_deref() {
            let (width, height, sha256) = match validate_png_bytes(png_bytes) {
                Ok(v) => v,
                Err(err) => {
                    self.record_audit(started, "write_entry", caller, err.result_code(), &[], None);
                    return Err(err);
                }
            };
            let ref_id = format!("img-r{rev}-{}", &sha256[..12]);
            let staged_path = self.staging_dir.join(format!("clip-{ref_id}.png"));
            if let Err(e) = std::fs::write(&staged_path, png_bytes) {
                let err = ClipboardError::PlatformUnavailable {
                    detail: format!("failed to write staged image: {e}"),
                };
                self.record_audit(started, "write_entry", caller, err.result_code(), &[], None);
                return Err(err);
            }
            Some(ImageMeta {
                ref_id,
                staged_path,
                width,
                height,
                byte_len: png_bytes.len(),
                sha256,
            })
        } else {
            None
        };

        // 3. Sync text to platform backend when text is present; clear stale
        //    backend text when writing a non-text entry.
        if let Some(ref text) = req.text {
            if let Err(err) = self.backend.write_text(text) {
                if let Some(ref img) = staged_image {
                    let _ = std::fs::remove_file(&img.staged_path);
                }
                self.record_audit(started, "write_entry", caller, err.result_code(), &[], None);
                return Err(err);
            }
        } else {
            let _ = self.backend.clear();
        }

        let sensitivity = match req.sensitivity {
            Some(Sensitivity::Protected) => Sensitivity::Protected,
            _ if caller.source_kind.is_known_private()
                || self.history_policy.private_apps.contains(&caller.app_id) =>
            {
                Sensitivity::Protected
            }
            _ => Sensitivity::Normal,
        };

        let entry = ClipboardEntry {
            revision: rev,
            source_app: caller.app_id.clone(),
            created_at_ms: now_epoch_ms(),
            sensitivity,
            text: req.text,
            image: staged_image,
            files: files_grant,
        };

        let formats = entry.formats();
        let preview = ClipboardPreview::from_entry(&entry);

        let previous = self.current.replace(entry.clone());
        self.gc_unreferenced_staged_file(previous.as_ref().and_then(|e| e.image.as_ref()));

        // 4. Opt-in session history recording (sensitive/private entries NEVER enter history)
        self.maybe_record_history(entry);

        // 5. Notify panel observer (faults are isolated and NEVER fail the write!)
        self.notify_panel_updated(&preview);

        self.record_audit(started, "write_entry", caller, "ok", &formats, Some(rev));
        Ok(preview)
    }

    fn maybe_record_history(&mut self, entry: ClipboardEntry) {
        if !self.history_policy.enabled || self.history_policy.paused {
            return;
        }
        if entry.sensitivity == Sensitivity::Protected {
            return;
        }
        if self.history_policy.max_items == 0 {
            return;
        }
        let entry_bytes = entry.estimated_bytes();
        if entry_bytes > self.history_policy.max_total_bytes {
            // Single item exceeds entire history byte budget: skip history without failing live paste
            return;
        }
        self.history.push_back(entry);
        self.enforce_history_bounds();
    }

    fn enforce_history_bounds(&mut self) {
        while self.history.len() > self.history_policy.max_items {
            if let Some(evicted) = self.history.pop_front() {
                self.gc_unreferenced_staged_file(evicted.image.as_ref());
            }
        }
        let mut total: usize = self.history.iter().map(|e| e.estimated_bytes()).sum();
        while total > self.history_policy.max_total_bytes {
            if let Some(evicted) = self.history.pop_front() {
                total = total.saturating_sub(evicted.estimated_bytes());
                self.gc_unreferenced_staged_file(evicted.image.as_ref());
            } else {
                break;
            }
        }
    }

    /// Inspect current clipboard preview & pin its revision without mutating state.
    pub fn inspect_preview(
        &mut self,
        caller: &CallerContext,
    ) -> Result<ClipboardPreview, ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller, ClipboardPermission::Read, "inspect_preview") {
            self.record_audit(
                started,
                "inspect_preview",
                caller,
                err.result_code(),
                &[],
                None,
            );
            return Err(err);
        }

        if let Err(err) = self.sync_external_backend() {
            self.record_audit(
                started,
                "inspect_preview",
                caller,
                err.result_code(),
                &[],
                None,
            );
            return Err(err);
        }

        let Some(entry) = self.current.as_ref() else {
            self.record_audit(started, "inspect_preview", caller, "empty", &[], None);
            return Err(ClipboardError::Empty);
        };
        let preview = ClipboardPreview::from_entry(entry);
        let formats = preview.formats.clone();
        let rev = preview.revision;
        self.record_audit(
            started,
            "inspect_preview",
            caller,
            "ok",
            &formats,
            Some(rev),
        );
        Ok(preview)
    }

    fn resolve_current_for_read(
        &self,
        expected_revision: Option<u64>,
    ) -> Result<&ClipboardEntry, ClipboardError> {
        let Some(entry) = self.current.as_ref() else {
            return Err(ClipboardError::Empty);
        };
        if let Some(expected) = expected_revision {
            if entry.revision != expected {
                return Err(ClipboardError::StaleRevision {
                    expected,
                    actual: entry.revision,
                });
            }
        }
        Ok(entry)
    }

    /// Negotiate preferred format from current entry, optionally enforcing pinned revision.
    pub fn read_preferred(
        &mut self,
        caller: &CallerContext,
        preferred_formats: &[FormatKind],
        expected_revision: Option<u64>,
    ) -> Result<NegotiatedPayload, ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller, ClipboardPermission::Read, "read_preferred") {
            self.record_audit(
                started,
                "read_preferred",
                caller,
                err.result_code(),
                preferred_formats,
                expected_revision,
            );
            return Err(err);
        }

        if let Err(err) = self.sync_external_backend() {
            self.record_audit(
                started,
                "read_preferred",
                caller,
                err.result_code(),
                preferred_formats,
                expected_revision,
            );
            return Err(err);
        }

        let res = (|| -> Result<(NegotiatedPayload, FormatKind, u64), ClipboardError> {
            let entry = self.resolve_current_for_read(expected_revision)?;
            for &fmt in preferred_formats {
                match fmt {
                    FormatKind::Text => {
                        if let Some(ref text) = entry.text {
                            return Ok((
                                NegotiatedPayload::Text {
                                    revision: entry.revision,
                                    text: text.clone(),
                                },
                                FormatKind::Text,
                                entry.revision,
                            ));
                        }
                    }
                    FormatKind::ImagePng => {
                        if let Some(ref image) = entry.image {
                            if !image.staged_path.is_file() {
                                return Err(ClipboardError::PlatformUnavailable {
                                    detail: "staged_image_missing".to_string(),
                                });
                            }
                            return Ok((
                                NegotiatedPayload::ImagePng {
                                    revision: entry.revision,
                                    image: image.clone(),
                                },
                                FormatKind::ImagePng,
                                entry.revision,
                            ));
                        }
                    }
                    FormatKind::FileRefs => {
                        if let Some(ref grant) = entry.files {
                            return Ok((
                                NegotiatedPayload::FileRefs {
                                    revision: entry.revision,
                                    grant: grant.clone(),
                                },
                                FormatKind::FileRefs,
                                entry.revision,
                            ));
                        }
                    }
                }
            }
            Err(ClipboardError::UnsupportedFormat {
                requested: preferred_formats.to_vec(),
                available: entry.formats(),
            })
        })();

        match res {
            Ok((payload, matched, rev)) => {
                self.record_audit(
                    started,
                    "read_preferred",
                    caller,
                    "ok",
                    &[matched],
                    Some(rev),
                );
                Ok(payload)
            }
            Err(err) => {
                self.record_audit(
                    started,
                    "read_preferred",
                    caller,
                    err.result_code(),
                    preferred_formats,
                    expected_revision,
                );
                Err(err)
            }
        }
    }

    /// Explicit "paste as plain text" operation (Design 11 §8.1).
    pub fn paste_as_plain_text(
        &mut self,
        caller: &CallerContext,
        expected_revision: Option<u64>,
    ) -> Result<(u64, String), ClipboardError> {
        match self.read_preferred(caller, &[FormatKind::Text], expected_revision)? {
            NegotiatedPayload::Text { revision, text } => Ok((revision, text)),
            _ => unreachable!(),
        }
    }

    /// Consumer takeover for image attachments (e.g., Notes or Paint):
    /// copies the staged PNG into `consumer_attachments_dir`, verifies PNG
    /// integrity & SHA-256, and transfers durable ownership to the consumer so
    /// subsequent clipboard clears never invalidate saved consumer attachments.
    pub fn takeover_image_attachment(
        &mut self,
        caller: &CallerContext,
        expected_revision: Option<u64>,
        consumer_attachments_dir: &Path,
    ) -> Result<TakenAttachment, ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(
            caller,
            ClipboardPermission::Read,
            "takeover_image_attachment",
        ) {
            self.record_audit(
                started,
                "takeover_image_attachment",
                caller,
                err.result_code(),
                &[FormatKind::ImagePng],
                expected_revision,
            );
            return Err(err);
        }

        if let Err(err) = self.sync_external_backend() {
            self.record_audit(
                started,
                "takeover_image_attachment",
                caller,
                err.result_code(),
                &[FormatKind::ImagePng],
                expected_revision,
            );
            return Err(err);
        }

        let image = match self.resolve_current_for_read(expected_revision) {
            Ok(entry) => match entry.image.clone() {
                Some(img) => (entry.revision, img),
                None => {
                    let err = ClipboardError::UnsupportedFormat {
                        requested: vec![FormatKind::ImagePng],
                        available: entry.formats(),
                    };
                    self.record_audit(
                        started,
                        "takeover_image_attachment",
                        caller,
                        err.result_code(),
                        &[FormatKind::ImagePng],
                        Some(entry.revision),
                    );
                    return Err(err);
                }
            },
            Err(err) => {
                self.record_audit(
                    started,
                    "takeover_image_attachment",
                    caller,
                    err.result_code(),
                    &[FormatKind::ImagePng],
                    expected_revision,
                );
                return Err(err);
            }
        };

        let (rev, img_meta) = image;
        let bytes = match std::fs::read(&img_meta.staged_path) {
            Ok(b) => b,
            Err(e) => {
                let err = ClipboardError::PlatformUnavailable {
                    detail: format!("failed to read staged image: {e}"),
                };
                self.record_audit(
                    started,
                    "takeover_image_attachment",
                    caller,
                    err.result_code(),
                    &[FormatKind::ImagePng],
                    Some(rev),
                );
                return Err(err);
            }
        };
        let (width, height, sha256) = match validate_png_bytes(&bytes) {
            Ok(v) => v,
            Err(err) => {
                self.record_audit(
                    started,
                    "takeover_image_attachment",
                    caller,
                    err.result_code(),
                    &[FormatKind::ImagePng],
                    Some(rev),
                );
                return Err(err);
            }
        };
        if sha256 != img_meta.sha256 {
            let err = ClipboardError::InvalidPayload {
                detail: "staged image digest mismatch".to_string(),
            };
            self.record_audit(
                started,
                "takeover_image_attachment",
                caller,
                err.result_code(),
                &[FormatKind::ImagePng],
                Some(rev),
            );
            return Err(err);
        }

        if let Err(e) = std::fs::create_dir_all(consumer_attachments_dir) {
            let err = ClipboardError::PlatformUnavailable {
                detail: format!("failed to create consumer attachment dir: {e}"),
            };
            self.record_audit(
                started,
                "takeover_image_attachment",
                caller,
                err.result_code(),
                &[FormatKind::ImagePng],
                Some(rev),
            );
            return Err(err);
        }
        let safe_app = sanitize_filename_stem(&caller.app_id);
        let filename = format!("{safe_app}-att-r{rev}-{}.png", &sha256[..12]);
        let rel = Path::new(&filename);
        let mut comps = rel.components();
        if !matches!(comps.next(), Some(Component::Normal(_))) || comps.next().is_some() {
            let err = ClipboardError::InvalidPayload {
                detail: "invalid consumer attachment filename".to_string(),
            };
            self.record_audit(
                started,
                "takeover_image_attachment",
                caller,
                err.result_code(),
                &[FormatKind::ImagePng],
                Some(rev),
            );
            return Err(err);
        }
        let dest = consumer_attachments_dir.join(rel);
        if let Err(e) = std::fs::write(&dest, &bytes) {
            let err = ClipboardError::PlatformUnavailable {
                detail: format!("failed to persist consumer attachment: {e}"),
            };
            self.record_audit(
                started,
                "takeover_image_attachment",
                caller,
                err.result_code(),
                &[FormatKind::ImagePng],
                Some(rev),
            );
            return Err(err);
        }

        self.record_audit(
            started,
            "takeover_image_attachment",
            caller,
            "ok",
            &[FormatKind::ImagePng],
            Some(rev),
        );
        Ok(TakenAttachment {
            revision: rev,
            consumer_app: caller.app_id.clone(),
            attachment_path: dest,
            width,
            height,
            byte_len: bytes.len(),
            sha256,
        })
    }

    /// Authoritative service-side file-ref access verification bound to the live
    /// clipboard entry and pinned revision.
    pub fn verify_file_ref_access(
        &mut self,
        caller: &CallerContext,
        expected_revision: Option<u64>,
        requested: &Path,
    ) -> Result<PathBuf, ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller, ClipboardPermission::Read, "verify_file_ref_access") {
            self.record_audit(
                started,
                "verify_file_ref_access",
                caller,
                err.result_code(),
                &[FormatKind::FileRefs],
                expected_revision,
            );
            return Err(err);
        }
        let result = match self.resolve_current_for_read(expected_revision) {
            Ok(entry) => match entry.files.as_ref() {
                Some(grant) => grant
                    .verify_access(&caller.app_id, requested)
                    .map(|p| (entry.revision, p)),
                None => Err(ClipboardError::UnsupportedFormat {
                    requested: vec![FormatKind::FileRefs],
                    available: entry.formats(),
                }),
            },
            Err(err) => Err(err),
        };
        match result {
            Ok((rev, canon)) => {
                self.record_audit(
                    started,
                    "verify_file_ref_access",
                    caller,
                    "ok",
                    &[FormatKind::FileRefs],
                    Some(rev),
                );
                Ok(canon)
            }
            Err(err) => {
                self.record_audit(
                    started,
                    "verify_file_ref_access",
                    caller,
                    err.result_code(),
                    &[FormatKind::FileRefs],
                    expected_revision,
                );
                Err(err)
            }
        }
    }

    /// Clear the active clipboard entry and immediately release unreferenced
    /// clipboard-owned staged temp files.
    pub fn clear(&mut self, caller: &CallerContext) -> Result<(), ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller, ClipboardPermission::Clear, "clear") {
            self.record_audit(started, "clear", caller, err.result_code(), &[], None);
            return Err(err);
        }
        let prev = self.current.take();
        self.gc_unreferenced_staged_file(prev.as_ref().and_then(|e| e.image.as_ref()));
        let _ = self.backend.clear();
        self.notify_panel_cleared();
        self.record_audit(started, "clear", caller, "ok", &[], None);
        Ok(())
    }

    // -----------------------------------------------------------------------
    // History Management (Separately Authorized: `HistoryManage`)
    // -----------------------------------------------------------------------

    pub fn set_history_enabled(
        &mut self,
        caller: &CallerContext,
        enabled: bool,
    ) -> Result<(), ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(
            caller,
            ClipboardPermission::HistoryManage,
            "set_history_enabled",
        ) {
            self.record_audit(
                started,
                "set_history_enabled",
                caller,
                err.result_code(),
                &[],
                None,
            );
            return Err(err);
        }
        self.history_policy.enabled = enabled;
        if !enabled {
            let drained: Vec<_> = self.history.drain(..).collect();
            for entry in drained {
                self.gc_unreferenced_staged_file(entry.image.as_ref());
            }
        }
        self.record_audit(started, "set_history_enabled", caller, "ok", &[], None);
        Ok(())
    }

    pub fn configure_history_limits(
        &mut self,
        caller: &CallerContext,
        max_items: usize,
        max_total_bytes: usize,
    ) -> Result<(), ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(
            caller,
            ClipboardPermission::HistoryManage,
            "configure_history_limits",
        ) {
            self.record_audit(
                started,
                "configure_history_limits",
                caller,
                err.result_code(),
                &[],
                None,
            );
            return Err(err);
        }
        self.history_policy.max_items = max_items;
        self.history_policy.max_total_bytes = max_total_bytes;
        self.enforce_history_bounds();
        self.record_audit(started, "configure_history_limits", caller, "ok", &[], None);
        Ok(())
    }

    pub fn set_history_paused(
        &mut self,
        caller: &CallerContext,
        paused: bool,
    ) -> Result<(), ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(
            caller,
            ClipboardPermission::HistoryManage,
            "set_history_paused",
        ) {
            self.record_audit(
                started,
                "set_history_paused",
                caller,
                err.result_code(),
                &[],
                None,
            );
            return Err(err);
        }
        self.history_policy.paused = paused;
        self.record_audit(started, "set_history_paused", caller, "ok", &[], None);
        Ok(())
    }

    pub fn register_private_app(
        &mut self,
        caller: &CallerContext,
        private_app_id: &str,
    ) -> Result<(), ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(
            caller,
            ClipboardPermission::HistoryManage,
            "register_private_app",
        ) {
            self.record_audit(
                started,
                "register_private_app",
                caller,
                err.result_code(),
                &[],
                None,
            );
            return Err(err);
        }
        self.history_policy
            .private_apps
            .insert(private_app_id.to_string());
        self.record_audit(started, "register_private_app", caller, "ok", &[], None);
        Ok(())
    }

    pub fn list_history(
        &mut self,
        caller: &CallerContext,
    ) -> Result<Vec<ClipboardPreview>, ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller, ClipboardPermission::HistoryManage, "list_history")
        {
            self.record_audit(started, "list_history", caller, err.result_code(), &[], None);
            return Err(err);
        }
        let previews: Vec<ClipboardPreview> = self
            .history
            .iter()
            .rev()
            .map(ClipboardPreview::from_entry)
            .collect();
        self.record_audit(started, "list_history", caller, "ok", &[], None);
        Ok(previews)
    }

    /// Explicitly promote a pinned history revision back to active clipboard
    /// after user selection from the history panel.
    pub fn select_history_revision(
        &mut self,
        caller: &CallerContext,
        revision: u64,
    ) -> Result<ClipboardPreview, ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(
            caller,
            ClipboardPermission::HistoryManage,
            "select_history_revision",
        ) {
            self.record_audit(
                started,
                "select_history_revision",
                caller,
                err.result_code(),
                &[],
                Some(revision),
            );
            return Err(err);
        }
        let Some(mut promoted) = self
            .history
            .iter()
            .find(|e| e.revision == revision)
            .cloned()
        else {
            let err = if self.history.is_empty() {
                ClipboardError::Empty
            } else {
                ClipboardError::InvalidPayload {
                    detail: "history_revision_not_found".to_string(),
                }
            };
            self.record_audit(
                started,
                "select_history_revision",
                caller,
                err.result_code(),
                &[],
                Some(revision),
            );
            return Err(err);
        };
        let new_rev = self.next_revision.fetch_add(1, Ordering::SeqCst);
        promoted.revision = new_rev;
        if let Some(ref mut grant) = promoted.files {
            grant.revision = new_rev;
        }
        if let Some(ref text) = promoted.text {
            if let Err(err) = self.backend.write_text(text) {
                self.record_audit(
                    started,
                    "select_history_revision",
                    caller,
                    err.result_code(),
                    &[FormatKind::Text],
                    Some(revision),
                );
                return Err(err);
            }
        } else {
            let _ = self.backend.clear();
        }
        let preview = ClipboardPreview::from_entry(&promoted);
        let formats = preview.formats.clone();
        let prev = self.current.replace(promoted);
        self.gc_unreferenced_staged_file(prev.as_ref().and_then(|e| e.image.as_ref()));
        self.notify_panel_updated(&preview);
        self.record_audit(
            started,
            "select_history_revision",
            caller,
            "ok",
            &formats,
            Some(new_rev),
        );
        Ok(preview)
    }

    pub fn delete_history_entry(
        &mut self,
        caller: &CallerContext,
        revision: u64,
    ) -> Result<bool, ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(
            caller,
            ClipboardPermission::HistoryManage,
            "delete_history_entry",
        ) {
            self.record_audit(
                started,
                "delete_history_entry",
                caller,
                err.result_code(),
                &[],
                Some(revision),
            );
            return Err(err);
        }
        if let Some(pos) = self.history.iter().position(|e| e.revision == revision) {
            let removed = self.history.remove(pos).unwrap();
            self.gc_unreferenced_staged_file(removed.image.as_ref());
            self.record_audit(
                started,
                "delete_history_entry",
                caller,
                "ok",
                &[],
                Some(revision),
            );
            Ok(true)
        } else {
            self.record_audit(
                started,
                "delete_history_entry",
                caller,
                "ok",
                &[],
                Some(revision),
            );
            Ok(false)
        }
    }

    pub fn clear_history(&mut self, caller: &CallerContext) -> Result<usize, ClipboardError> {
        let started = Instant::now();
        if let Err(err) =
            self.authorize(caller, ClipboardPermission::HistoryManage, "clear_history")
        {
            self.record_audit(started, "clear_history", caller, err.result_code(), &[], None);
            return Err(err);
        }
        let drained: Vec<_> = self.history.drain(..).collect();
        let count = drained.len();
        for entry in drained {
            self.gc_unreferenced_staged_file(entry.image.as_ref());
        }
        self.record_audit(started, "clear_history", caller, "ok", &[], None);
        Ok(count)
    }

    /// Session exit cleanup: clears active entry, clears history, and deletes all
    /// clipboard-owned staged temp files in `staging_dir`.
    /// Requires `HistoryManage` permission within the owning session.
    pub fn end_session(&mut self, caller: &CallerContext) -> Result<usize, ClipboardError> {
        let started = Instant::now();
        if let Err(err) = self.authorize(caller, ClipboardPermission::HistoryManage, "end_session") {
            self.record_audit(started, "end_session", caller, err.result_code(), &[], None);
            return Err(err);
        }
        let mut removed_files = 0usize;
        let prev_current = self.current.take();
        let drained: Vec<_> = self.history.drain(..).collect();
        let mut candidate_paths = BTreeSet::new();
        if let Some(img) = prev_current.and_then(|e| e.image) {
            candidate_paths.insert(img.staged_path);
        }
        for e in drained {
            if let Some(img) = e.image {
                candidate_paths.insert(img.staged_path);
            }
        }
        for p in candidate_paths {
            if p.exists() && std::fs::remove_file(&p).is_ok() {
                removed_files += 1;
            }
        }
        let _ = self.backend.clear();
        self.notify_panel_cleared();
        self.record_audit(started, "end_session", caller, "ok", &[], None);
        Ok(removed_files)
    }
}

// ---------------------------------------------------------------------------
// Backward-Compatible Legacy Adapter (preserves Option/bool/Vec semantics)
// ---------------------------------------------------------------------------

pub struct LegacyClipboardAdapter<'a> {
    service: &'a mut ClipboardService,
    caller: CallerContext,
}

impl<'a> LegacyClipboardAdapter<'a> {
    pub fn new(service: &'a mut ClipboardService, caller: CallerContext) -> Self {
        Self { service, caller }
    }

    pub fn clipboard_text(&mut self) -> Option<String> {
        match self
            .service
            .read_preferred(&self.caller, &[FormatKind::Text], None)
        {
            Ok(NegotiatedPayload::Text { text, .. }) => Some(text),
            _ => None,
        }
    }

    pub fn clipboard_set_text(&mut self, text: &str) -> bool {
        self.service
            .write_entry(
                &self.caller,
                ClipboardWriteRequest {
                    text: Some(text.to_string()),
                    ..Default::default()
                },
            )
            .is_ok()
    }

    pub fn clipboard_files_get(&mut self) -> Vec<PathBuf> {
        match self
            .service
            .read_preferred(&self.caller, &[FormatKind::FileRefs], None)
        {
            Ok(NegotiatedPayload::FileRefs { grant, .. }) => grant.selected_paths,
            _ => Vec::new(),
        }
    }

    pub fn clipboard_files_set(&mut self, paths: &[PathBuf]) -> bool {
        self.service
            .write_entry(
                &self.caller,
                ClipboardWriteRequest {
                    files: paths.to_vec(),
                    ..Default::default()
                },
            )
            .is_ok()
    }

    pub fn clipboard_image_get(&mut self) -> Option<ImageMeta> {
        match self
            .service
            .read_preferred(&self.caller, &[FormatKind::ImagePng], None)
        {
            Ok(NegotiatedPayload::ImagePng { image, .. }) => Some(image),
            _ => None,
        }
    }

    pub fn clipboard_image_set(&mut self, png_path: &Path) -> bool {
        let Ok(meta) = std::fs::metadata(png_path) else {
            return false;
        };
        if !meta.is_file() || meta.len() > MAX_IMAGE_BYTES as u64 {
            return false;
        }
        let Ok(bytes) = std::fs::read(png_path) else {
            return false;
        };
        self.service
            .write_entry(
                &self.caller,
                ClipboardWriteRequest {
                    image_png_bytes: Some(bytes),
                    ..Default::default()
                },
            )
            .is_ok()
    }
}

// ---------------------------------------------------------------------------
// Headless CLI Verification Harness (`ui-desktop --acs-clipboard-verify`)
// ---------------------------------------------------------------------------

struct FaultingPanelObserver {
    fail_updates: AtomicBool,
}

impl ClipboardPanelObserver for FaultingPanelObserver {
    fn on_entry_updated(&self, _preview: &ClipboardPreview) -> Result<(), String> {
        if self.fail_updates.load(Ordering::SeqCst) {
            Err("simulated_panel_ipc_disconnect".to_string())
        } else {
            Ok(())
        }
    }

    fn on_cleared(&self) -> Result<(), String> {
        if self.fail_updates.load(Ordering::SeqCst) {
            Err("simulated_panel_ipc_disconnect".to_string())
        } else {
            Ok(())
        }
    }
}

/// Executes the end-to-end ACS-12 verification scenarios inside an isolated
/// `--work-dir <path>` directory and prints structured JSON evidence to stdout.
pub fn run_clipboard_verify_cli(args: &[String]) -> Result<(), String> {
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
    let root = work_dir.ok_or_else(|| "--acs-clipboard-verify requires --work-dir <path>".to_string())?;
    let staging = root.join("clipboard-staging");
    let notes_dir = root.join("notes-attachments");
    let paint_dir = root.join("paint-imports");
    let explorer_dir = root.join("explorer-files");
    std::fs::create_dir_all(&explorer_dir).map_err(|e| format!("mkdir explorer: {e}"))?;

    let selected_file = explorer_dir.join("selected-report.txt");
    let sibling_file = explorer_dir.join("secret-sibling.txt");
    std::fs::write(&selected_file, "SELECTED_CONTENT_ONLY")
        .map_err(|e| format!("write selected: {e}"))?;
    std::fs::write(&sibling_file, "SIBLING_MUST_NOT_BE_GRANTED")
        .map_err(|e| format!("write sibling: {e}"))?;

    // Build deterministic 16x12 high-contrast RGBA PNG with border marker
    let (w, h) = (16u32, 12u32);
    let mut rgba = vec![0u8; (w * h * 4) as usize];
    for y in 0..h {
        for x in 0..w {
            let idx = ((y * w + x) * 4) as usize;
            let border = x == 0 || y == 0 || x == w - 1 || y == h - 1;
            rgba[idx] = if border { 220 } else { 30 };
            rgba[idx + 1] = if border { 40 } else { 140 };
            rgba[idx + 2] = if border { 40 } else { 230 };
            rgba[idx + 3] = 255;
        }
    }
    let test_png = encode_rgba_png(w, h, &rgba)?;

    let backend = Arc::new(MemoryClipboardBackend::new());
    let mut svc = ClipboardService::new("user-a", "sess-1", staging.clone(), backend.clone())
        .map_err(|e| e.to_string())?;
    svc.auth_mut()
        .set_app_permissions("denied-app", std::iter::empty());

    let notes = CallerContext::standard("user-a", "sess-1", "auto-notes");
    let paint = CallerContext::standard("user-a", "sess-1", "auto-paint");
    let explorer = CallerContext::standard("user-a", "sess-1", "auto-explorer");
    let panel = CallerContext::standard("user-a", "sess-1", "acs-clipboard-panel");
    let denied = CallerContext::standard("user-a", "sess-1", "denied-app");
    let other_session = CallerContext::standard("user-b", "sess-2", "acs-clipboard-panel");
    let password_field =
        CallerContext::private_source("user-a", "sess-1", "auto-notes", SourceKind::PasswordField);

    // V-01: Typed errors + legacy adapter
    let err_empty = svc.inspect_preview(&notes).unwrap_err();
    let err_denied = svc.inspect_preview(&denied).unwrap_err();
    backend.set_unavailable(true);
    let err_platform = svc.inspect_preview(&notes).unwrap_err();
    backend.set_unavailable(false);
    let legacy_empty = LegacyClipboardAdapter::new(&mut svc, notes.clone()).clipboard_text();

    // V-02 + V-03: Multi-format text + PNG write -> Notes takeover + Paint takeover -> clear -> reopen Notes
    let secret_marker = "CANARY_CLIP_TEXT_DO_NOT_LOG_98765";
    let p_multi = svc
        .write_entry(
            &paint,
            ClipboardWriteRequest {
                text: Some(secret_marker.to_string()),
                image_png_bytes: Some(test_png.clone()),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    let (_, plain_text) = svc
        .paste_as_plain_text(&notes, Some(p_multi.revision))
        .map_err(|e| e.to_string())?;
    let notes_att = svc
        .takeover_image_attachment(&notes, Some(p_multi.revision), &notes_dir)
        .map_err(|e| e.to_string())?;
    let paint_att = svc
        .takeover_image_attachment(&paint, Some(p_multi.revision), &paint_dir)
        .map_err(|e| e.to_string())?;
    let staged_before_clear = match svc
        .read_preferred(&notes, &[FormatKind::ImagePng], Some(p_multi.revision))
        .map_err(|e| e.to_string())?
    {
        NegotiatedPayload::ImagePng { image, .. } => image.staged_path,
        _ => unreachable!(),
    };
    let staged_existed_before_clear = staged_before_clear.is_file();

    // Persist simulated Notes durable manifest referencing attachment
    let notes_manifest = root.join("notes-saved.json");
    let manifest_json = serde_json::json!({
        "note_id": "note-acs12-001",
        "title": "Captured Clip",
        "attachment": notes_att.attachment_path,
        "sha256": notes_att.sha256,
    });
    std::fs::write(
        &notes_manifest,
        serde_json::to_string_pretty(&manifest_json).unwrap(),
    )
    .map_err(|e| format!("write notes manifest: {e}"))?;

    // Clear clipboard -> staged temp file MUST disappear, Notes attachment MUST survive
    svc.clear(&panel).map_err(|e| e.to_string())?;
    let staged_exists_after_clear = staged_before_clear.exists();
    let reopened_bytes =
        std::fs::read(&notes_att.attachment_path).map_err(|e| format!("reopen notes att: {e}"))?;
    let reopened_sha256 = sha256_hex(&reopened_bytes);

    // V-04: File references least-privilege scoping
    let p_files = svc
        .write_entry(
            &explorer,
            ClipboardWriteRequest {
                files: vec![selected_file.clone()],
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    let err_unsupported_img = svc
        .read_preferred(&notes, &[FormatKind::ImagePng], Some(p_files.revision))
        .unwrap_err();
    let file_grant = match svc
        .read_preferred(&notes, &[FormatKind::FileRefs], Some(p_files.revision))
        .map_err(|e| e.to_string())?
    {
        NegotiatedPayload::FileRefs { grant, .. } => grant,
        _ => unreachable!(),
    };
    let file_selected_ok = file_grant
        .verify_access(&notes.app_id, &selected_file)
        .is_ok();
    let file_parent_denied = matches!(
        file_grant.verify_access(&notes.app_id, &explorer_dir),
        Err(ClipboardError::PermissionDenied { .. })
    );
    let file_sibling_denied = matches!(
        file_grant.verify_access(&notes.app_id, &sibling_file),
        Err(ClipboardError::PermissionDenied { .. })
    );
    let file_traversal_denied = matches!(
        file_grant.verify_access(&notes.app_id, &explorer_dir.join("..").join("explorer-files").join("selected-report.txt")),
        Err(ClipboardError::PermissionDenied { .. })
    );

    // V-05: Revision pinning detects concurrent switch
    let p_rev_a = svc
        .write_entry(
            &notes,
            ClipboardWriteRequest {
                text: Some("ENTRY_ALPHA".to_string()),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    let p_rev_b = svc
        .write_entry(
            &paint,
            ClipboardWriteRequest {
                text: Some("ENTRY_BETA".to_string()),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    let err_stale = svc
        .paste_as_plain_text(&notes, Some(p_rev_a.revision))
        .unwrap_err();

    // V-06 & V-07: History OFF by default, separate auth, cross-session denial,
    // limits, pause, sensitive exclusion, delete-one, clear, exit cleanup
    let default_history_enabled = svc.history_policy().enabled;
    let history_denied_normal_app = matches!(
        svc.list_history(&notes),
        Err(ClipboardError::PermissionDenied { .. })
    );
    let history_denied_other_session = matches!(
        svc.list_history(&other_session),
        Err(ClipboardError::PermissionDenied { .. })
    );
    svc.set_history_enabled(&panel, true)
        .map_err(|e| e.to_string())?;
    svc.configure_history_limits(&panel, 2, 4096)
        .map_err(|e| e.to_string())?;
    let h1 = svc
        .write_entry(
            &notes,
            ClipboardWriteRequest {
                text: Some("hist-1".to_string()),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    let _h2 = svc
        .write_entry(
            &notes,
            ClipboardWriteRequest {
                text: Some("hist-2".to_string()),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    // Protected & password field entries paste normally but NEVER enter history
    let p_secret = svc
        .write_entry(
            &password_field,
            ClipboardWriteRequest {
                text: Some("SUPER_SECRET_PASSWORD_42".to_string()),
                sensitivity: Some(Sensitivity::Protected),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    let (_, secret_pasted) = svc
        .paste_as_plain_text(&notes, Some(p_secret.revision))
        .map_err(|e| e.to_string())?;
    // Pause prevents recording
    svc.set_history_paused(&panel, true)
        .map_err(|e| e.to_string())?;
    let p_paused = svc
        .write_entry(
            &notes,
            ClipboardWriteRequest {
                text: Some("paused-item".to_string()),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    svc.set_history_paused(&panel, false)
        .map_err(|e| e.to_string())?;
    let h3 = svc
        .write_entry(
            &notes,
            ClipboardWriteRequest {
                text: Some("hist-3".to_string()),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    let hist_list = svc.list_history(&panel).map_err(|e| e.to_string())?;
    let hist_revs: Vec<u64> = hist_list.iter().map(|p| p.revision).collect();

    // V-08: Panel fault isolation + content-free audit check
    let observer = Arc::new(FaultingPanelObserver {
        fail_updates: AtomicBool::new(true),
    });
    svc.set_panel_observer(Some(observer));
    let p_under_fault = svc
        .write_entry(
            &notes,
            ClipboardWriteRequest {
                text: Some("works-despite-panel-fault".to_string()),
                image_png_bytes: Some(test_png),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    let (_, text_under_fault) = svc
        .paste_as_plain_text(&paint, Some(p_under_fault.revision))
        .map_err(|e| e.to_string())?;
    let panel_fault_count = svc.panel_health().fault_count;

    // End session cleans up all clipboard-owned staging files
    let _removed = svc.end_session(&panel).map_err(|e| e.to_string())?;
    let staging_leftover_count = std::fs::read_dir(&staging)
        .map(|it| it.count())
        .unwrap_or(999);

    let audit_json = serde_json::to_string(&svc.audit_events()).unwrap();
    let audit_leaks_secret_text = audit_json.contains(secret_marker)
        || audit_json.contains("SUPER_SECRET_PASSWORD_42")
        || audit_json.contains("selected-report.txt");

    let report = serde_json::json!({
        "contract": ACS_CLIPBOARD_CONTRACT,
        "v01_typed_errors": {
            "empty": err_empty.result_code(),
            "permission_denied": err_denied.result_code(),
            "platform_unavailable": err_platform.result_code(),
            "legacy_empty_is_none": legacy_empty.is_none(),
        },
        "v02_v03_multiformat_and_takeover": {
            "plain_text_matches": plain_text == secret_marker,
            "notes_dimensions": [notes_att.width, notes_att.height],
            "paint_dimensions": [paint_att.width, paint_att.height],
            "notes_paint_sha_match": notes_att.sha256 == paint_att.sha256,
            "staged_existed_before_clear": staged_existed_before_clear,
            "staged_exists_after_clear": staged_exists_after_clear,
            "reopened_notes_sha_matches": reopened_sha256 == notes_att.sha256,
        },
        "v04_file_refs_least_privilege": {
            "unsupported_image_error": err_unsupported_img.result_code(),
            "selected_ok": file_selected_ok,
            "parent_denied": file_parent_denied,
            "sibling_denied": file_sibling_denied,
            "traversal_denied": file_traversal_denied,
        },
        "v05_revision_pinning": {
            "rev_a": p_rev_a.revision,
            "rev_b": p_rev_b.revision,
            "stale_error": err_stale.result_code(),
        },
        "v06_v07_history_policy": {
            "default_history_enabled": default_history_enabled,
            "history_denied_normal_app": history_denied_normal_app,
            "history_denied_other_session": history_denied_other_session,
            "secret_immediate_paste_ok": secret_pasted == "SUPER_SECRET_PASSWORD_42",
            "secret_excluded_from_history": !hist_revs.contains(&p_secret.revision),
            "paused_excluded_from_history": !hist_revs.contains(&p_paused.revision),
            "oldest_evicted_by_max_items": !hist_revs.contains(&h1.revision),
            "newest_present": hist_revs.contains(&h3.revision),
            "history_len": hist_revs.len(),
            "staging_leftover_after_end_session": staging_leftover_count,
        },
        "v08_panel_fault_and_privacy": {
            "paste_succeeded_under_panel_fault": text_under_fault == "works-despite-panel-fault",
            "panel_fault_count": panel_fault_count,
            "audit_event_count": svc.audit_events().len(),
            "audit_leaks_secret_text": audit_leaks_secret_text,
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

    fn temp_dir(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!(
            "autoos-acs12-{name}-{}-{}",
            std::process::id(),
            now_epoch_ms()
        ));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    fn make_png(w: u32, h: u32, color: [u8; 4]) -> Vec<u8> {
        let mut rgba = Vec::with_capacity((w * h * 4) as usize);
        for _ in 0..(w * h) {
            rgba.extend_from_slice(&color);
        }
        encode_rgba_png(w, h, &rgba).unwrap()
    }

    #[test]
    fn v01_typed_errors_and_legacy_adapter() {
        let root = temp_dir("v01");
        let backend = Arc::new(MemoryClipboardBackend::new());
        let mut svc =
            ClipboardService::new("u1", "s1", root.join("staging"), backend.clone()).unwrap();
        svc.auth_mut()
            .set_app_permissions("blocked-app", std::iter::empty());

        let notes = CallerContext::standard("u1", "s1", "auto-notes");
        let blocked = CallerContext::standard("u1", "s1", "blocked-app");

        assert_eq!(svc.inspect_preview(&notes), Err(ClipboardError::Empty));
        assert!(matches!(
            svc.inspect_preview(&blocked),
            Err(ClipboardError::PermissionDenied { .. })
        ));

        backend.set_unavailable(true);
        assert!(matches!(
            svc.inspect_preview(&notes),
            Err(ClipboardError::PlatformUnavailable { .. })
        ));
        backend.set_unavailable(false);

        // Legacy adapter preserves Option / bool / Vec semantics
        {
            let mut legacy = LegacyClipboardAdapter::new(&mut svc, notes.clone());
            assert_eq!(legacy.clipboard_text(), None);
            assert!(legacy.clipboard_set_text("hello legacy"));
            assert_eq!(legacy.clipboard_text().as_deref(), Some("hello legacy"));
            assert!(legacy.clipboard_files_get().is_empty());
            assert!(legacy.clipboard_image_get().is_none());
        }

        // Requesting image on text-only entry returns UnsupportedFormat
        assert!(matches!(
            svc.read_preferred(&notes, &[FormatKind::ImagePng], None),
            Err(ClipboardError::UnsupportedFormat { .. })
        ));

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v02_v03_multiformat_takeover_and_clear_survival() {
        let root = temp_dir("v02v03");
        let backend = Arc::new(MemoryClipboardBackend::new());
        let mut svc = ClipboardService::new("u1", "s1", root.join("staging"), backend).unwrap();
        let paint = CallerContext::standard("u1", "s1", "auto-paint");
        let notes = CallerContext::standard("u1", "s1", "auto-notes");
        let panel = CallerContext::standard("u1", "s1", "acs-clipboard-panel");

        let png = make_png(8, 6, [255, 0, 0, 255]);
        let preview = svc
            .write_entry(
                &paint,
                ClipboardWriteRequest {
                    text: Some("Caption".to_string()),
                    image_png_bytes: Some(png.clone()),
                    ..Default::default()
                },
            )
            .unwrap();
        assert_eq!(preview.formats, vec![FormatKind::Text, FormatKind::ImagePng]);
        assert_eq!(preview.image_dimensions, Some((8, 6)));

        let staged_path = match svc
            .read_preferred(&notes, &[FormatKind::ImagePng], Some(preview.revision))
            .unwrap()
        {
            NegotiatedPayload::ImagePng { image, .. } => image.staged_path,
            _ => panic!("expected image"),
        };
        assert!(staged_path.is_file());

        // Notes takes over attachment into its own durable folder
        let att = svc
            .takeover_image_attachment(&notes, Some(preview.revision), &root.join("notes-att"))
            .unwrap();
        assert_eq!(att.width, 8);
        assert_eq!(att.height, 6);
        assert_eq!(std::fs::read(&att.attachment_path).unwrap(), png);

        // Clear clipboard -> staged temp file deleted immediately, Notes attachment intact!
        svc.clear(&panel).unwrap();
        assert!(!staged_path.exists());
        assert_eq!(std::fs::read(&att.attachment_path).unwrap(), png);
        assert_eq!(svc.inspect_preview(&notes), Err(ClipboardError::Empty));

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v04_file_refs_strict_least_privilege() {
        let root = temp_dir("v04");
        let folder = root.join("docs");
        std::fs::create_dir_all(&folder).unwrap();
        let selected = folder.join("picked.md");
        let sibling = folder.join("unpicked.md");
        std::fs::write(&selected, "ok").unwrap();
        std::fs::write(&sibling, "no").unwrap();

        let backend = Arc::new(MemoryClipboardBackend::new());
        let mut svc = ClipboardService::new("u1", "s1", root.join("staging"), backend).unwrap();
        let explorer = CallerContext::standard("u1", "s1", "auto-explorer");
        let notes = CallerContext::standard("u1", "s1", "auto-notes");

        // Copying a directory as a file ref must be rejected
        assert!(matches!(
            svc.write_entry(
                &explorer,
                ClipboardWriteRequest {
                    files: vec![folder.clone()],
                    ..Default::default()
                }
            ),
            Err(ClipboardError::InvalidPayload { .. })
        ));

        let p = svc
            .write_entry(
                &explorer,
                ClipboardWriteRequest {
                    files: vec![selected.clone()],
                    ..Default::default()
                },
            )
            .unwrap();
        let grant = match svc
            .read_preferred(&notes, &[FormatKind::FileRefs], Some(p.revision))
            .unwrap()
        {
            NegotiatedPayload::FileRefs { grant, .. } => grant,
            _ => panic!("expected file refs"),
        };

        assert!(grant.verify_access("auto-notes", &selected).is_ok());
        assert!(matches!(
            grant.verify_access("auto-notes", &folder),
            Err(ClipboardError::PermissionDenied { .. })
        ));
        assert!(matches!(
            grant.verify_access("auto-notes", &sibling),
            Err(ClipboardError::PermissionDenied { .. })
        ));
        assert!(matches!(
            grant.verify_access("auto-notes", &folder.join("..").join("docs").join("picked.md")),
            Err(ClipboardError::PermissionDenied { .. })
        ));

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v05_revision_pinning_blocks_stale_paste() {
        let root = temp_dir("v05");
        let backend = Arc::new(MemoryClipboardBackend::new());
        let mut svc = ClipboardService::new("u1", "s1", root.join("staging"), backend).unwrap();
        let notes = CallerContext::standard("u1", "s1", "auto-notes");

        let p1 = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some("first".into()),
                    ..Default::default()
                },
            )
            .unwrap();
        let p2 = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some("second".into()),
                    ..Default::default()
                },
            )
            .unwrap();

        assert_eq!(
            svc.paste_as_plain_text(&notes, Some(p1.revision)),
            Err(ClipboardError::StaleRevision {
                expected: p1.revision,
                actual: p2.revision,
            })
        );
        assert_eq!(
            svc.paste_as_plain_text(&notes, Some(p2.revision)).unwrap().1,
            "second"
        );

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v06_v07_history_default_off_isolation_bounds_pause_sensitive_and_cleanup() {
        let root = temp_dir("v06v07");
        let backend = Arc::new(MemoryClipboardBackend::new());
        let mut svc = ClipboardService::new("u1", "s1", root.join("staging"), backend).unwrap();
        let notes = CallerContext::standard("u1", "s1", "auto-notes");
        let panel = CallerContext::standard("u1", "s1", "acs-clipboard-panel");
        let other_user = CallerContext::standard("u2", "s1", "acs-clipboard-panel");
        let pwd = CallerContext::private_source("u1", "s1", "auto-notes", SourceKind::PasswordField);

        // History defaults to OFF, ordinary copy/paste works fine
        assert!(!svc.history_policy().enabled);
        let p0 = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some("plain-while-history-off".into()),
                    ..Default::default()
                },
            )
            .unwrap();
        assert_eq!(
            svc.paste_as_plain_text(&notes, Some(p0.revision)).unwrap().1,
            "plain-while-history-off"
        );

        // Separate auth & cross-session isolation
        assert!(matches!(
            svc.list_history(&notes),
            Err(ClipboardError::PermissionDenied { .. })
        ));
        assert!(matches!(
            svc.list_history(&other_user),
            Err(ClipboardError::PermissionDenied { .. })
        ));
        assert!(svc.list_history(&panel).unwrap().is_empty());

        // Enable history with bounded item count & byte cap
        svc.set_history_enabled(&panel, true).unwrap();
        let img1 = make_png(4, 4, [10, 20, 30, 255]);
        let img2 = make_png(4, 4, [40, 50, 60, 255]);
        let img3 = make_png(4, 4, [70, 80, 90, 255]);
        svc.configure_history_limits(&panel, 2, img1.len() * 2 + 128)
            .unwrap();

        let r1 = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    image_png_bytes: Some(img1),
                    ..Default::default()
                },
            )
            .unwrap();
        let r1_path = match svc
            .read_preferred(&notes, &[FormatKind::ImagePng], Some(r1.revision))
            .unwrap()
        {
            NegotiatedPayload::ImagePng { image, .. } => image.staged_path,
            _ => panic!(),
        };

        let r2 = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    image_png_bytes: Some(img2),
                    ..Default::default()
                },
            )
            .unwrap();
        // r1 still in history -> its staged file still exists
        assert!(r1_path.is_file());

        // Sensitive entry pastes normally, NEVER enters history
        let r_sec = svc
            .write_entry(
                &pwd,
                ClipboardWriteRequest {
                    text: Some("top-secret-pin".into()),
                    ..Default::default()
                },
            )
            .unwrap();
        assert_eq!(
            svc.paste_as_plain_text(&notes, Some(r_sec.revision)).unwrap().1,
            "top-secret-pin"
        );

        // Paused entry does not enter history
        svc.set_history_paused(&panel, true).unwrap();
        let r_paused = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some("during-pause".into()),
                    ..Default::default()
                },
            )
            .unwrap();
        svc.set_history_paused(&panel, false).unwrap();

        // Third recorded item evicts r1 AND removes r1's staged temp file!
        let r3 = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    image_png_bytes: Some(img3),
                    ..Default::default()
                },
            )
            .unwrap();
        assert!(!r1_path.exists());

        let hist: Vec<u64> = svc
            .list_history(&panel)
            .unwrap()
            .into_iter()
            .map(|p| p.revision)
            .collect();
        assert_eq!(hist, vec![r3.revision, r2.revision]);
        assert!(!hist.contains(&r_sec.revision));
        assert!(!hist.contains(&r_paused.revision));

        // Promote r2 from history back to active clipboard (strictly monotonic new revision)
        let promoted = svc.select_history_revision(&panel, r2.revision).unwrap();
        assert!(promoted.revision > r3.revision);

        // Single delete & session exit remove all remaining staging files
        assert!(svc.delete_history_entry(&panel, r3.revision).unwrap());
        svc.end_session(&panel).unwrap();
        assert_eq!(std::fs::read_dir(root.join("staging")).unwrap().count(), 0);

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v08_panel_fault_isolation_and_content_free_audit() {
        let root = temp_dir("v08");
        let backend = Arc::new(MemoryClipboardBackend::new());
        let mut svc = ClipboardService::new("u1", "s1", root.join("staging"), backend).unwrap();
        svc.set_panel_observer(Some(Arc::new(FaultingPanelObserver {
            fail_updates: AtomicBool::new(true),
        })));

        let notes = CallerContext::standard("u1", "s1", "auto-notes");
        let secret = "PRIVATE_TEXT_BODY_NEVER_IN_AUDIT_999";
        let p = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some(secret.into()),
                    ..Default::default()
                },
            )
            .unwrap();
        assert_eq!(
            svc.paste_as_plain_text(&notes, Some(p.revision)).unwrap().1,
            secret
        );
        assert!(!svc.panel_health().healthy);
        assert_eq!(svc.panel_health().fault_count, 1);

        let audit_dump = serde_json::to_string(&svc.audit_events()).unwrap();
        assert!(!audit_dump.contains(secret));
        assert!(!svc.audit_events().is_empty());

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v09_review_hardening_auth_traversal_external_sync_png_and_byte_cap() {
        let root = temp_dir("v09");
        let backend = Arc::new(MemoryClipboardBackend::new());
        let mut svc =
            ClipboardService::new("u1", "s1", root.join("staging"), backend.clone()).unwrap();
        svc.auth_mut()
            .set_app_permissions("denied-app", std::iter::empty());

        let notes = CallerContext::standard("u1", "s1", "auto-notes");
        let panel = CallerContext::standard("u1", "s1", "acs-clipboard-panel");
        let denied = CallerContext::standard("u1", "s1", "denied-app");

        // 1. P1 #1: end_session requires HistoryManage (ordinary & denied apps rejected)
        assert!(matches!(
            svc.end_session(&notes),
            Err(ClipboardError::PermissionDenied { .. })
        ));
        assert!(matches!(
            svc.end_session(&denied),
            Err(ClipboardError::PermissionDenied { .. })
        ));

        // 2. P1 #2: path traversal in caller.app_id cannot escape consumer_attachments_dir
        let png = make_png(4, 4, [1, 2, 3, 255]);
        let p_img = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    image_png_bytes: Some(png.clone()),
                    ..Default::default()
                },
            )
            .unwrap();
        let evil_caller = CallerContext::standard("u1", "s1", "../../evil/escape");
        let target_dir = root.join("safe-att-dir");
        let taken = svc
            .takeover_image_attachment(&evil_caller, Some(p_img.revision), &target_dir)
            .unwrap();
        assert_eq!(taken.attachment_path.parent(), Some(target_dir.as_path()));
        assert!(taken.attachment_path.is_file());

        // 3. P1 #3: external clipboard overwrite advances revision and blocks stale paste
        let p_in = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some("in-session-v1".into()),
                    ..Default::default()
                },
            )
            .unwrap();
        backend.inject_external_text(Some("external-app-v2".into()));
        let ext_preview = svc.inspect_preview(&notes).unwrap();
        assert!(ext_preview.revision > p_in.revision);
        assert_eq!(ext_preview.source_app, "external-platform");
        assert_eq!(
            svc.paste_as_plain_text(&notes, Some(p_in.revision)),
            Err(ClipboardError::StaleRevision {
                expected: p_in.revision,
                actual: ext_preview.revision,
            })
        );
        assert_eq!(
            svc.paste_as_plain_text(&notes, Some(ext_preview.revision))
                .unwrap()
                .1,
            "external-app-v2"
        );

        // 4. P2 #4: strict PNG chunk walk rejects malformed PNGs
        assert!(validate_png_bytes(b"not a png").is_err());
        let mut bad_crc = png.clone();
        bad_crc[30] ^= 0xFF;
        assert!(validate_png_bytes(&bad_crc).is_err());
        let mut trailing = png.clone();
        trailing.extend_from_slice(b"junk");
        assert!(validate_png_bytes(&trailing).is_err());
        // PNG with IHDR + IEND but missing IDAT
        let mut no_idat = Vec::new();
        no_idat.extend_from_slice(&PNG_SIGNATURE);
        no_idat.extend_from_slice(&png[8..33]); // valid IHDR
        no_idat.extend_from_slice(&png[png.len() - 12..]); // valid IEND
        assert!(validate_png_bytes(&no_idat).is_err());

        // 5. P2 #8: byte-cap eviction (high max_items, tight max_total_bytes) & register_private_app
        svc.set_history_enabled(&panel, true).unwrap();
        svc.clear_history(&panel).unwrap();
        svc.configure_history_limits(&panel, 100, 12).unwrap();
        svc.register_private_app(&panel, "vault-app").unwrap();
        let vault = CallerContext::standard("u1", "s1", "vault-app");
        let b1 = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some("aaaaaa".into()), // 6 bytes
                    ..Default::default()
                },
            )
            .unwrap();
        let b2 = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some("bbbbbb".into()), // 6 bytes (total 12)
                    ..Default::default()
                },
            )
            .unwrap();
        let _priv_entry = svc
            .write_entry(
                &vault,
                ClipboardWriteRequest {
                    text: Some("secret".into()),
                    ..Default::default()
                },
            )
            .unwrap();
        let b3 = svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some("cccccc".into()), // pushes total to 18 > 12 -> evicts b1
                    ..Default::default()
                },
            )
            .unwrap();
        let hist_revs: Vec<u64> = svc
            .list_history(&panel)
            .unwrap()
            .into_iter()
            .map(|p| p.revision)
            .collect();
        assert_eq!(hist_revs, vec![b3.revision, b2.revision]);
        assert!(!hist_revs.contains(&b1.revision));

        // 6. P2 #8: panicking observer isolated, and health recovers after Ok(())
        struct PanickingObserver;
        impl ClipboardPanelObserver for PanickingObserver {
            fn on_entry_updated(&self, _: &ClipboardPreview) -> Result<(), String> {
                panic!("simulated panel crash");
            }
            fn on_cleared(&self) -> Result<(), String> {
                panic!("simulated panel crash");
            }
        }
        svc.set_panel_observer(Some(Arc::new(PanickingObserver)));
        assert!(svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some("survives-panel-panic".into()),
                    ..Default::default()
                },
            )
            .is_ok());
        assert!(!svc.panel_health().healthy);
        assert_eq!(
            svc.panel_health().last_error.as_deref(),
            Some("panel_observer_panicked")
        );

        let recovering = Arc::new(FaultingPanelObserver {
            fail_updates: AtomicBool::new(false),
        });
        svc.set_panel_observer(Some(recovering));
        assert!(svc
            .write_entry(
                &notes,
                ClipboardWriteRequest {
                    text: Some("health-recovered".into()),
                    ..Default::default()
                },
            )
            .is_ok());
        assert!(svc.panel_health().healthy);
        assert!(svc.panel_health().last_error.is_none());

        // Authorized panel can end session cleanly
        assert!(svc.end_session(&panel).is_ok());
        let _ = std::fs::remove_dir_all(&root);
    }
}
