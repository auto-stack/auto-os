//! PLAN-140 (ACS-21B): Cross-app one-shot text selection handoff to AutoLens
//! and attachment-free Notes text save contract (`acs.lens-handoff/1`).
//!
//! Design 14 & ACS-21B invariants:
//! - Supports BOTH real source classes (`autoui_text` + `autoscape_web`),
//!   delivering ONLY the user-designated selection snapshot (never reads
//!   prior-window history).
//! - One-shot 128-bit CSPRNG handoff token bound to `(owner_principal,
//!   source_app, surface_id, surface_revision, receiver_app, ttl_ms)`.
//! - Full negative matrix: empty/whitespace selection, prior-window history
//!   request, TTL expiry, clock regression, cross-principal, wrong receiver,
//!   revocation, window switch / source destruction / revision change
//!   invalidating undelivered handoffs, InPrivate & protected password fields
//!   & sensitive URLs.
//! - Delivered snapshots are immutable across source refresh/destruction and
//!   reuse `acs.lens/1` (`extract_lens_context_pure`) offline with zero index
//!   writes (`live_ocr: false`).
//! - Attachment-free Notes text save contract (`attachments_count == 0`,
//!   honest `source_locator_available: false` with `source_locator: None`
//!   never fabricating jump-back links, `(owner_principal, request_id)`
//!   idempotency with payload-mismatch rejection, reopen verification).
//! - Hardened path/symlink/TOCTOU/FIFO/permission/lock/invariant/content-free
//!   audit enforcement throughout.

use crate::acs_lens::{
    extract_lens_context_pure, is_sensitive_url, LensContextSnapshot, LensSourceChannel,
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

pub const ACS_LENS_HANDOFF_CONTRACT: &str = "acs.lens-handoff/1";
pub const ACS_LENS_HANDOFF_PROVIDER_ID: &str = "os-desktop:acs-lens-handoff";
pub const LENS_RECEIVER_APP: &str = "auto-lens";
pub const NOTES_TARGET_APP: &str = "015-notes";
pub const HOST_ADMIN_CALLER: &str = "desktop-host";
const REDACTED_INVALID_CALLER: &str = "<invalid_caller>";

pub const ALLOWED_AUTOUI_SOURCES: &[&str] = &[
    "015-notes",
    "018-book-reader",
    "auto-os-config",
    "shell-notifications",
];
pub const ALLOWED_AUTOSCAPE_SOURCES: &[&str] = &["auto-scape"];

pub const MAX_SELECTION_BYTES: usize = 128 * 1024;
pub const MAX_TITLE_BYTES: usize = 1024;
pub const MAX_LOCATOR_BYTES: usize = 2048;
pub const MAX_USER_NOTE_BYTES: usize = 4096;
pub const MAX_TTL_MS: u64 = 300_000;
pub const MAX_SURFACES: usize = 256;
pub const MAX_HANDOFFS: usize = 512;
pub const MAX_SNAPSHOTS: usize = 512;
pub const MAX_NOTES_RECORDS: usize = 512;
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

pub fn validate_id(id: &str, label: &str) -> Result<(), HandoffError> {
    if id.is_empty() || id.len() > 64 {
        return Err(HandoffError::InvalidInput {
            detail: format!("{label} must be 1..=64 characters"),
        });
    }
    if id != id.trim() || id == "." || id == ".." || id.contains("..") {
        return Err(HandoffError::InvalidInput {
            detail: format!("{label} contains disallowed whitespace or traversal tokens"),
        });
    }
    if !id
        .chars()
        .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
    {
        return Err(HandoffError::InvalidInput {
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
// Error & Domain Types
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum HandoffError {
    UnauthorizedSource { detail: String },
    WrongReceiver { receiver: String },
    CrossPrincipalDenied { detail: String },
    EmptySelection,
    HistoryAccessForbidden,
    PrivacyRefused { reason: String },
    HandoffNotFound { handoff_id: String },
    SnapshotNotFound { snapshot_id: String },
    SurfaceNotFound { surface_id: String },
    AlreadyRedeemed { handoff_id: String },
    HandoffExpired { handoff_id: String },
    ClockRegressed { handoff_id: String },
    HandoffRevoked { handoff_id: String },
    SourceInvalidated { reason: String },
    IdempotencyPayloadMismatch { request_id: String },
    CapacityExceeded { detail: String },
    InvalidInput { detail: String },
    PathRejected { detail: String },
    IoFailed { detail: String },
}

impl HandoffError {
    pub fn result_code(&self) -> &'static str {
        match self {
            HandoffError::UnauthorizedSource { .. } => "unauthorized_source",
            HandoffError::WrongReceiver { .. } => "wrong_receiver",
            HandoffError::CrossPrincipalDenied { .. } => "cross_principal_denied",
            HandoffError::EmptySelection => "empty_selection",
            HandoffError::HistoryAccessForbidden => "history_access_forbidden",
            HandoffError::PrivacyRefused { .. } => "privacy_refused",
            HandoffError::HandoffNotFound { .. } => "handoff_not_found",
            HandoffError::SnapshotNotFound { .. } => "snapshot_not_found",
            HandoffError::SurfaceNotFound { .. } => "surface_not_found",
            HandoffError::AlreadyRedeemed { .. } => "already_redeemed",
            HandoffError::HandoffExpired { .. } => "handoff_expired",
            HandoffError::ClockRegressed { .. } => "clock_regressed",
            HandoffError::HandoffRevoked { .. } => "handoff_revoked",
            HandoffError::SourceInvalidated { .. } => "source_invalidated",
            HandoffError::IdempotencyPayloadMismatch { .. } => "idempotency_payload_mismatch",
            HandoffError::CapacityExceeded { .. } => "capacity_exceeded",
            HandoffError::InvalidInput { .. } => "invalid_input",
            HandoffError::PathRejected { .. } => "path_rejected",
            HandoffError::IoFailed { .. } => "io_failed",
        }
    }
}

impl fmt::Display for HandoffError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            HandoffError::UnauthorizedSource { detail } => write!(f, "unauthorized source: {detail}"),
            HandoffError::WrongReceiver { receiver } => {
                write!(f, "wrong handoff receiver '{receiver}' (expected '{LENS_RECEIVER_APP}')")
            }
            HandoffError::CrossPrincipalDenied { detail } => {
                write!(f, "cross-principal access denied: {detail}")
            }
            HandoffError::EmptySelection => write!(f, "empty or whitespace-only selection refused"),
            HandoffError::HistoryAccessForbidden => {
                write!(f, "prior-window history access is forbidden (designated selection only)")
            }
            HandoffError::PrivacyRefused { reason } => {
                write!(f, "handoff refused by privacy/protected-field guard: {reason}")
            }
            HandoffError::HandoffNotFound { handoff_id } => {
                write!(f, "handoff not found: {handoff_id}")
            }
            HandoffError::SnapshotNotFound { snapshot_id } => {
                write!(f, "delivered snapshot not found: {snapshot_id}")
            }
            HandoffError::SurfaceNotFound { surface_id } => {
                write!(f, "source surface not found: {surface_id}")
            }
            HandoffError::AlreadyRedeemed { handoff_id } => {
                write!(f, "one-shot handoff already redeemed: {handoff_id}")
            }
            HandoffError::HandoffExpired { handoff_id } => {
                write!(f, "handoff expired: {handoff_id}")
            }
            HandoffError::ClockRegressed { handoff_id } => {
                write!(f, "clock regression detected for handoff: {handoff_id}")
            }
            HandoffError::HandoffRevoked { handoff_id } => {
                write!(f, "handoff was revoked: {handoff_id}")
            }
            HandoffError::SourceInvalidated { reason } => {
                write!(f, "undelivered handoff invalidated by source change: {reason}")
            }
            HandoffError::IdempotencyPayloadMismatch { request_id } => {
                write!(f, "request_id '{request_id}' reused with different payload")
            }
            HandoffError::CapacityExceeded { detail } => write!(f, "capacity exceeded: {detail}"),
            HandoffError::InvalidInput { detail } => write!(f, "invalid input: {detail}"),
            HandoffError::PathRejected { detail } => write!(f, "unsafe path rejected: {detail}"),
            HandoffError::IoFailed { detail } => write!(f, "handoff I/O failure: {detail}"),
        }
    }
}

impl std::error::Error for HandoffError {}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum HandoffSourceKind {
    AutouiText,
    AutoscapeWeb,
}

impl HandoffSourceKind {
    pub fn as_str(self) -> &'static str {
        match self {
            HandoffSourceKind::AutouiText => "autoui_text",
            HandoffSourceKind::AutoscapeWeb => "autoscape_web",
        }
    }

    pub fn parse(s: &str) -> Result<Self, HandoffError> {
        match s {
            "autoui_text" => Ok(Self::AutouiText),
            "autoscape_web" => Ok(Self::AutoscapeWeb),
            _ => Err(HandoffError::InvalidInput {
                detail: format!("unknown source_kind '{s}' (expected autoui_text or autoscape_web)"),
            }),
        }
    }

    pub fn allows_source_app(self, app: &str) -> bool {
        match self {
            HandoffSourceKind::AutouiText => ALLOWED_AUTOUI_SOURCES.contains(&app),
            HandoffSourceKind::AutoscapeWeb => ALLOWED_AUTOSCAPE_SOURCES.contains(&app),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum HandoffStatus {
    Pending,
    Redeemed,
    Expired,
    Revoked,
    Invalidated,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SourceEventKind {
    SwitchWindow,
    DestroySource,
    BumpRevision,
}

impl SourceEventKind {
    pub fn parse(s: &str) -> Result<Self, HandoffError> {
        match s {
            "switch_window" => Ok(Self::SwitchWindow),
            "destroy_source" => Ok(Self::DestroySource),
            "bump_revision" => Ok(Self::BumpRevision),
            _ => Err(HandoffError::InvalidInput {
                detail: format!("unknown source event '{s}'"),
            }),
        }
    }

    pub fn reason_str(self) -> &'static str {
        match self {
            SourceEventKind::SwitchWindow => "window_switched",
            SourceEventKind::DestroySource => "source_destroyed",
            SourceEventKind::BumpRevision => "revision_changed",
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct HandoffCapabilityDescriptor {
    pub contract: String,
    pub provider_id: String,
    pub one_shot: bool,
    pub designated_selection_only: bool,
    pub reads_prior_window_history: bool,
    pub receiver_app: String,
    pub notes_target_app: String,
    pub allowed_autoui_sources: Vec<String>,
    pub allowed_autoscape_sources: Vec<String>,
    pub max_ttl_ms: u64,
    pub max_selection_bytes: usize,
}

impl Default for HandoffCapabilityDescriptor {
    fn default() -> Self {
        Self {
            contract: ACS_LENS_HANDOFF_CONTRACT.into(),
            provider_id: ACS_LENS_HANDOFF_PROVIDER_ID.into(),
            one_shot: true,
            designated_selection_only: true,
            reads_prior_window_history: false,
            receiver_app: LENS_RECEIVER_APP.into(),
            notes_target_app: NOTES_TARGET_APP.into(),
            allowed_autoui_sources: ALLOWED_AUTOUI_SOURCES.iter().map(|s| (*s).into()).collect(),
            allowed_autoscape_sources: ALLOWED_AUTOSCAPE_SOURCES
                .iter()
                .map(|s| (*s).into())
                .collect(),
            max_ttl_ms: MAX_TTL_MS,
            max_selection_bytes: MAX_SELECTION_BYTES,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SourceSurfaceState {
    pub surface_id: String,
    pub owner_principal: String,
    pub source_kind: HandoffSourceKind,
    pub source_app: String,
    pub revision: u64,
    pub active_focused: bool,
    pub destroyed: bool,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct HandoffRecord {
    pub handoff_id: String,
    pub owner_principal: String,
    pub source_kind: HandoffSourceKind,
    pub source_app: String,
    pub surface_id: String,
    pub surface_revision: u64,
    pub receiver_app: String,
    pub selected_text: String,
    pub selection_sha256: String,
    pub source_title: String,
    pub source_locator_available: bool,
    pub source_locator: Option<String>,
    pub reads_prior_window_history: bool,
    pub created_at_ms: u64,
    pub expires_at_ms: u64,
    pub status: HandoffStatus,
    pub invalidation_reason: Option<String>,
    pub delivered_snapshot_id: Option<String>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct DeliveredSnapshot {
    pub snapshot_id: String,
    pub handoff_id: String,
    pub owner_principal: String,
    pub receiver_app: String,
    pub source_kind: HandoffSourceKind,
    pub source_app: String,
    pub surface_id: String,
    pub captured_surface_revision: u64,
    pub selected_text: String,
    pub selection_sha256: String,
    pub source_title: String,
    pub source_locator_available: bool,
    pub source_locator: Option<String>,
    pub reads_prior_window_history: bool,
    pub immutable: bool,
    pub delivered_at_ms: u64,
    pub structured_preview: LensContextSnapshot,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct NotesTextRecord {
    pub record_id: String,
    pub request_id: String,
    pub owner_principal: String,
    pub producer: String,
    pub target_app: String,
    pub snapshot_id: String,
    pub source_kind: HandoffSourceKind,
    pub source_app: String,
    pub source_title: String,
    pub source_locator_available: bool,
    pub source_locator: Option<String>,
    pub selected_text: String,
    pub selection_sha256: String,
    pub user_note: String,
    pub attachments: Vec<String>,
    pub attachments_count: usize,
    pub saved_at_ms: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct NotesSaveReceipt {
    pub contract: String,
    pub deduplicated: bool,
    pub record: NotesTextRecord,
}

/// Content-free audit event: contains ZERO selection text, URLs, titles,
/// locators, notes, or host paths.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct HandoffAuditEvent {
    pub seq: u64,
    pub timestamp_ms: u64,
    pub caller: String,
    pub principal: String,
    pub operation: String,
    pub outcome: String,
    pub source_kind: Option<String>,
    pub reads_prior_window_history: bool,
    pub attachments_count: usize,
    pub selection_bytes: usize,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct PersistedHandoffState {
    version: u32,
    next_audit_seq: u64,
    active_window_by_principal: BTreeMap<String, String>,
    surfaces: BTreeMap<String, SourceSurfaceState>,
    handoffs: BTreeMap<String, HandoffRecord>,
    snapshots: BTreeMap<String, DeliveredSnapshot>,
    notes_records: BTreeMap<String, NotesTextRecord>,
    /// Keyed by `"{owner_principal}\u{001F}{request_id}"` -> `record_id`.
    idempotency_index: BTreeMap<String, String>,
    audit: VecDeque<HandoffAuditEvent>,
}

impl Default for PersistedHandoffState {
    fn default() -> Self {
        Self {
            version: 1,
            next_audit_seq: 1,
            active_window_by_principal: BTreeMap::new(),
            surfaces: BTreeMap::new(),
            handoffs: BTreeMap::new(),
            snapshots: BTreeMap::new(),
            notes_records: BTreeMap::new(),
            idempotency_index: BTreeMap::new(),
            audit: VecDeque::new(),
        }
    }
}

fn idempotency_key(principal: &str, request_id: &str) -> String {
    format!("{principal}\u{001F}{request_id}")
}

// ---------------------------------------------------------------------------
// Path / Lock / Bounded Read / Atomic Write Security Helpers
// ---------------------------------------------------------------------------

fn validate_path_no_symlinks_to_leaf(path: &Path, label: &str) -> Result<PathBuf, HandoffError> {
    if path.as_os_str().is_empty() {
        return Err(HandoffError::PathRejected {
            detail: format!("{label} cannot be empty"),
        });
    }
    let abs = if path.is_absolute() {
        path.to_path_buf()
    } else {
        std::env::current_dir()
            .map_err(|e| HandoffError::IoFailed {
                detail: format!("resolve cwd: {e}"),
            })?
            .join(path)
    };
    let mut cur = PathBuf::new();
    let mut has_normal = false;
    for comp in abs.components() {
        match comp {
            Component::ParentDir => {
                return Err(HandoffError::PathRejected {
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
                            return Err(HandoffError::PathRejected {
                                detail: format!("{label} traverses symlink component"),
                            });
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
                    Err(e) => {
                        return Err(HandoffError::PathRejected {
                            detail: format!("cannot stat {label}: {e}"),
                        });
                    }
                }
            }
        }
    }
    if !has_normal {
        return Err(HandoffError::PathRejected {
            detail: format!("{label} cannot target filesystem root"),
        });
    }
    Ok(cur)
}

fn ensure_private_dir_step_by_step(dir: &Path, label: &str) -> Result<PathBuf, HandoffError> {
    let checked = validate_path_no_symlinks_to_leaf(dir, label)?;
    let mut cur = PathBuf::new();
    for comp in checked.components() {
        cur.push(comp.as_os_str());
        match fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.is_dir() {
                    return Err(HandoffError::PathRejected {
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
                                |pe| HandoffError::IoFailed {
                                    detail: format!("chmod {label}: {pe}"),
                                },
                            )?;
                        }
                    }
                    Err(ce) if ce.kind() == std::io::ErrorKind::AlreadyExists => {
                        let meta =
                            fs::symlink_metadata(&cur).map_err(|se| HandoffError::IoFailed {
                                detail: format!("re-stat {label}: {se}"),
                            })?;
                        if meta.file_type().is_symlink() || !meta.is_dir() {
                            return Err(HandoffError::PathRejected {
                                detail: format!("{label} raced with symlink/non-dir"),
                            });
                        }
                    }
                    Err(ce) => {
                        return Err(HandoffError::IoFailed {
                            detail: format!("create {label}: {ce}"),
                        });
                    }
                }
            }
            Err(e) => {
                return Err(HandoffError::IoFailed {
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
) -> Result<Vec<u8>, HandoffError> {
    let safe = validate_path_no_symlinks_to_leaf(path, label)?;
    let path_meta = fs::symlink_metadata(&safe).map_err(|e| HandoffError::IoFailed {
        detail: format!("stat {label}: {e}"),
    })?;
    if path_meta.file_type().is_symlink() || !path_meta.file_type().is_file() {
        return Err(HandoffError::PathRejected {
            detail: format!("{label} must be a regular non-symlink file"),
        });
    }
    let file = File::open(&safe).map_err(|e| HandoffError::IoFailed {
        detail: format!("open {label}: {e}"),
    })?;
    let fd_meta = file.metadata().map_err(|e| HandoffError::IoFailed {
        detail: format!("fstat {label}: {e}"),
    })?;
    if !fd_meta.file_type().is_file() {
        return Err(HandoffError::PathRejected {
            detail: format!("{label} descriptor is not a regular file"),
        });
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if fd_meta.dev() != path_meta.dev() || fd_meta.ino() != path_meta.ino() {
            return Err(HandoffError::PathRejected {
                detail: format!("{label} changed identity during open (TOCTOU)"),
            });
        }
    }
    let mut buf = Vec::new();
    let cap = (max_bytes as u64).saturating_add(1);
    file.take(cap)
        .read_to_end(&mut buf)
        .map_err(|e| HandoffError::IoFailed {
            detail: format!("read {label}: {e}"),
        })?;
    if buf.len() > max_bytes {
        return Err(HandoffError::InvalidInput {
            detail: format!("{label} exceeds {max_bytes} bytes"),
        });
    }
    Ok(buf)
}

fn atomic_write_private_file(path: &Path, bytes: &[u8], label: &str) -> Result<(), HandoffError> {
    let parent = path.parent().ok_or_else(|| HandoffError::PathRejected {
        detail: format!("{label} missing parent directory"),
    })?;
    ensure_private_dir_step_by_step(parent, label)?;
    if let Ok(meta) = fs::symlink_metadata(path) {
        if meta.file_type().is_symlink() || !meta.file_type().is_file() {
            return Err(HandoffError::PathRejected {
                detail: format!("{label} target is symlink or non-regular file"),
            });
        }
    }
    let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(".acs-lens-handoff-tmp-{}-{seq}", std::process::id()));
    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut f = opts.open(&tmp).map_err(|e| HandoffError::IoFailed {
        detail: format!("create temp for {label}: {e}"),
    })?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Err(e) = f.set_permissions(fs::Permissions::from_mode(0o600)) {
            drop(f);
            let _ = fs::remove_file(&tmp);
            return Err(HandoffError::IoFailed {
                detail: format!("chmod temp for {label}: {e}"),
            });
        }
    }
    if let Err(e) = f.write_all(bytes).and_then(|()| f.sync_all()) {
        drop(f);
        let _ = fs::remove_file(&tmp);
        return Err(HandoffError::IoFailed {
            detail: format!("write temp for {label}: {e}"),
        });
    }
    drop(f);
    fs::rename(&tmp, path).map_err(|e| {
        let _ = fs::remove_file(&tmp);
        HandoffError::IoFailed {
            detail: format!("rename temp for {label}: {e}"),
        }
    })
}

struct StateLockGuard {
    _file: File,
}

impl StateLockGuard {
    fn acquire(state_dir: &Path) -> Result<Self, HandoffError> {
        let safe_dir = validate_path_no_symlinks_to_leaf(state_dir, "state-dir")?;
        let lock_path = safe_dir.join("acs-lens-handoff.lock");
        for _ in 0..200 {
            if let Ok(meta) = fs::symlink_metadata(&lock_path) {
                if meta.file_type().is_symlink() || !meta.file_type().is_file() {
                    return Err(HandoffError::PathRejected {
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
            let file = opts.open(&lock_path).map_err(|e| HandoffError::IoFailed {
                detail: format!("open state lock: {e}"),
            })?;
            match file.try_lock() {
                Ok(()) => {
                    let fd_meta = file.metadata().map_err(|e| HandoffError::IoFailed {
                        detail: format!("fstat state lock: {e}"),
                    })?;
                    let path_meta =
                        fs::symlink_metadata(&lock_path).map_err(|e| HandoffError::IoFailed {
                            detail: format!("lstat state lock: {e}"),
                        })?;
                    if !fd_meta.file_type().is_file()
                        || path_meta.file_type().is_symlink()
                        || !path_meta.file_type().is_file()
                    {
                        return Err(HandoffError::PathRejected {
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
                            .map_err(|e| HandoffError::IoFailed {
                                detail: format!("chmod state lock: {e}"),
                            })?;
                    }
                    return Ok(Self { _file: file });
                }
                Err(std::fs::TryLockError::WouldBlock) => {
                    std::thread::sleep(std::time::Duration::from_millis(5));
                }
                Err(e) => {
                    return Err(HandoffError::IoFailed {
                        detail: format!("lock state file: {e}"),
                    });
                }
            }
        }
        Err(HandoffError::IoFailed {
            detail: "timed out acquiring lens handoff state lock".into(),
        })
    }
}

// ---------------------------------------------------------------------------
// Request DTOs
// ---------------------------------------------------------------------------

#[derive(Clone, Debug)]
pub struct RegisterSurfaceRequest {
    pub caller: String,
    pub principal: String,
    pub surface_id: String,
    pub source_kind: HandoffSourceKind,
    pub source_app: String,
    pub focused: bool,
}

#[derive(Clone, Debug)]
pub struct CreateHandoffRequest {
    pub caller: String,
    pub principal: String,
    pub surface_id: String,
    pub receiver_app: String,
    pub selected_text: String,
    pub source_title: String,
    pub source_locator_available: bool,
    pub source_locator: Option<String>,
    pub in_private: bool,
    pub protected_field: bool,
    pub prior_window_history_requested: bool,
    pub ttl_ms: u64,
    pub now_ms_override: Option<u64>,
}

#[derive(Clone, Debug)]
pub struct RedeemHandoffRequest {
    pub caller: String,
    pub principal: String,
    pub handoff_id: String,
    pub now_ms_override: Option<u64>,
}

#[derive(Clone, Debug)]
pub struct RevokeHandoffRequest {
    pub caller: String,
    pub principal: String,
    pub handoff_id: String,
}

#[derive(Clone, Debug)]
pub struct SourceEventRequest {
    pub caller: String,
    pub principal: String,
    pub surface_id: String,
    pub event: SourceEventKind,
    pub next_active_surface_id: Option<String>,
}

#[derive(Clone, Debug)]
pub struct SaveNotesTextRequest {
    pub caller: String,
    pub principal: String,
    pub snapshot_id: String,
    pub request_id: String,
    pub user_note: String,
}

// ---------------------------------------------------------------------------
// Service Implementation
// ---------------------------------------------------------------------------

pub struct LensHandoffService {
    state_dir: PathBuf,
}

impl LensHandoffService {
    pub fn new(state_dir: PathBuf) -> Result<Self, HandoffError> {
        let safe = ensure_private_dir_step_by_step(&state_dir, "state-dir")?;
        Ok(Self { state_dir: safe })
    }

    pub fn discover_capability() -> HandoffCapabilityDescriptor {
        HandoffCapabilityDescriptor::default()
    }

    fn validate_state(st: &PersistedHandoffState) -> bool {
        if st.version != 1
            || st.next_audit_seq == 0
            || st.next_audit_seq == u64::MAX
            || st.surfaces.len() > MAX_SURFACES
            || st.handoffs.len() > MAX_HANDOFFS
            || st.snapshots.len() > MAX_SNAPSHOTS
            || st.notes_records.len() > MAX_NOTES_RECORDS
            || st.audit.len() > MAX_AUDIT_EVENTS
        {
            return false;
        }
        // Validate surfaces + exact active_window_by_principal bijection
        for (k, s) in &st.surfaces {
            if k != &s.surface_id
                || validate_id(&s.surface_id, "surface_id").is_err()
                || validate_id(&s.owner_principal, "owner_principal").is_err()
                || !s.source_kind.allows_source_app(&s.source_app)
                || s.revision == 0
                || (s.destroyed && s.active_focused)
            {
                return false;
            }
            let is_active = st
                .active_window_by_principal
                .get(&s.owner_principal)
                .map(String::as_str)
                == Some(s.surface_id.as_str());
            if s.active_focused != is_active {
                return false;
            }
        }
        for (principal, sid) in &st.active_window_by_principal {
            if validate_id(principal, "principal").is_err() {
                return false;
            }
            let Some(surf) = st.surfaces.get(sid) else {
                return false;
            };
            if &surf.owner_principal != principal || surf.destroyed || !surf.active_focused {
                return false;
            }
        }
        let valid_locator = |avail: bool, loc: &Option<String>| -> bool {
            if !avail {
                return loc.is_none();
            }
            let Some(s) = loc.as_deref() else {
                return false;
            };
            !s.trim().is_empty()
                && s.len() <= MAX_LOCATOR_BYTES
                && !s.bytes().any(|b| b == 0 || b == b'\r' || b == b'\n')
                && !is_sensitive_url(s)
        };
        // Validate handoffs
        for (k, h) in &st.handoffs {
            if k != &h.handoff_id
                || validate_id(&h.handoff_id, "handoff_id").is_err()
                || validate_id(&h.owner_principal, "owner_principal").is_err()
                || validate_id(&h.surface_id, "surface_id").is_err()
                || !h.source_kind.allows_source_app(&h.source_app)
                || h.surface_revision == 0
                || h.receiver_app != LENS_RECEIVER_APP
                || h.selected_text.trim().is_empty()
                || h.selected_text.len() > MAX_SELECTION_BYTES
                || h.source_title.len() > MAX_TITLE_BYTES
                || h.selection_sha256 != sha256_hex(h.selected_text.as_bytes())
                || h.reads_prior_window_history
                || h.expires_at_ms < h.created_at_ms
                || h.expires_at_ms.saturating_sub(h.created_at_ms) > MAX_TTL_MS
                || !valid_locator(h.source_locator_available, &h.source_locator)
            {
                return false;
            }
            if h.status == HandoffStatus::Redeemed {
                let Some(ref snap_id) = h.delivered_snapshot_id else {
                    return false;
                };
                let Some(snap) = st.snapshots.get(snap_id) else {
                    return false;
                };
                if snap.handoff_id != h.handoff_id || snap.owner_principal != h.owner_principal {
                    return false;
                }
            } else if h.delivered_snapshot_id.is_some() {
                return false;
            }
        }
        // Validate snapshots
        for (k, snap) in &st.snapshots {
            if k != &snap.snapshot_id
                || validate_id(&snap.snapshot_id, "snapshot_id").is_err()
                || validate_id(&snap.handoff_id, "handoff_id").is_err()
                || validate_id(&snap.owner_principal, "owner_principal").is_err()
                || validate_id(&snap.surface_id, "surface_id").is_err()
                || !snap.source_kind.allows_source_app(&snap.source_app)
                || snap.captured_surface_revision == 0
                || snap.receiver_app != LENS_RECEIVER_APP
                || snap.reads_prior_window_history
                || !snap.immutable
                || snap.selected_text.trim().is_empty()
                || snap.selected_text.len() > MAX_SELECTION_BYTES
                || snap.source_title.len() > MAX_TITLE_BYTES
                || snap.selection_sha256 != sha256_hex(snap.selected_text.as_bytes())
                || !valid_locator(snap.source_locator_available, &snap.source_locator)
                || snap.structured_preview.capabilities.live_ocr
                || snap.structured_preview.privacy.index_written
            {
                return false;
            }
        }
        // Validate notes records + bidirectional idempotency_index bijection
        if st.idempotency_index.len() != st.notes_records.len() {
            return false;
        }
        for (k, rec) in &st.notes_records {
            if k != &rec.record_id
                || validate_id(&rec.record_id, "record_id").is_err()
                || validate_id(&rec.request_id, "request_id").is_err()
                || validate_id(&rec.owner_principal, "owner_principal").is_err()
                || validate_id(&rec.snapshot_id, "snapshot_id").is_err()
                || !rec.source_kind.allows_source_app(&rec.source_app)
                || rec.producer != "lens"
                || rec.target_app != NOTES_TARGET_APP
                || !rec.attachments.is_empty()
                || rec.attachments_count != 0
                || rec.selected_text.trim().is_empty()
                || rec.selected_text.len() > MAX_SELECTION_BYTES
                || rec.source_title.len() > MAX_TITLE_BYTES
                || rec.user_note.len() > MAX_USER_NOTE_BYTES
                || rec.selection_sha256 != sha256_hex(rec.selected_text.as_bytes())
                || !valid_locator(rec.source_locator_available, &rec.source_locator)
            {
                return false;
            }
            let ik = idempotency_key(&rec.owner_principal, &rec.request_id);
            if st.idempotency_index.get(&ik).map(String::as_str) != Some(k.as_str()) {
                return false;
            }
        }
        // Validate audit events
        let mut prev_seq = 0u64;
        for ev in &st.audit {
            if ev.seq == 0
                || ev.seq <= prev_seq
                || ev.seq >= st.next_audit_seq
                || ev.reads_prior_window_history
                || ev.attachments_count != 0
                || ev.selection_bytes > MAX_SELECTION_BYTES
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
                "register_surface"
                    | "create_handoff"
                    | "redeem_handoff"
                    | "revoke_handoff"
                    | "source_event"
                    | "inspect_snapshot"
                    | "release_ephemeral_snapshot"
                    | "save_notes_text"
                    | "reopen_notes"
            ) {
                return false;
            }
            if !matches!(
                ev.outcome.as_str(),
                "ok" | "unauthorized_source"
                    | "wrong_receiver"
                    | "cross_principal_denied"
                    | "empty_selection"
                    | "history_access_forbidden"
                    | "privacy_refused"
                    | "handoff_not_found"
                    | "snapshot_not_found"
                    | "surface_not_found"
                    | "already_redeemed"
                    | "handoff_expired"
                    | "clock_regressed"
                    | "handoff_revoked"
                    | "source_invalidated"
                    | "idempotency_payload_mismatch"
                    | "capacity_exceeded"
                    | "invalid_input"
                    | "path_rejected"
                    | "io_failed"
            ) {
                return false;
            }
            if let Some(ref sk) = ev.source_kind {
                if HandoffSourceKind::parse(sk).is_err() {
                    return false;
                }
            }
            prev_seq = ev.seq;
        }
        st.audit.is_empty() || st.next_audit_seq > prev_seq
    }

    fn load_locked(&self) -> Result<(PersistedHandoffState, bool), HandoffError> {
        let safe_dir = validate_path_no_symlinks_to_leaf(&self.state_dir, "state-dir")?;
        let path = safe_dir.join("acs-lens-handoff-state.json");
        match fs::symlink_metadata(&path) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.file_type().is_file() {
                    return Err(HandoffError::PathRejected {
                        detail: "state file is symlink or non-regular file".into(),
                    });
                }
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                return Ok((PersistedHandoffState::default(), false));
            }
            Err(e) => {
                return Err(HandoffError::IoFailed {
                    detail: format!("stat state file: {e}"),
                });
            }
        }
        let parsed = match read_regular_file_bounded(&path, MAX_STATE_FILE_BYTES, "state-file") {
            Ok(raw) => serde_json::from_slice::<PersistedHandoffState>(&raw).ok(),
            Err(HandoffError::InvalidInput { .. }) => None,
            Err(e) => return Err(e),
        };
        match parsed {
            Some(st) if Self::validate_state(&st) => Ok((st, false)),
            _ => {
                let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
                let bak = safe_dir.join(format!(
                    "acs-lens-handoff-state.json.{}-{}-{seq}.corrupt.bak",
                    now_ms(),
                    std::process::id()
                ));
                if let Ok(meta) = fs::symlink_metadata(&bak) {
                    if meta.file_type().is_symlink() || meta.is_dir() {
                        return Err(HandoffError::PathRejected {
                            detail: "corrupt backup target is symlink or directory".into(),
                        });
                    }
                }
                fs::rename(&path, &bak).map_err(|e| HandoffError::IoFailed {
                    detail: format!("quarantine corrupt handoff state: {e}"),
                })?;
                Ok((PersistedHandoffState::default(), true))
            }
        }
    }

    fn save_locked(&self, st: &PersistedHandoffState) -> Result<(), HandoffError> {
        let bytes = serde_json::to_vec_pretty(st).map_err(|e| HandoffError::IoFailed {
            detail: format!("serialize handoff state: {e}"),
        })?;
        atomic_write_private_file(
            &self.state_dir.join("acs-lens-handoff-state.json"),
            &bytes,
            "handoff-state",
        )
    }

    fn push_audit(
        st: &mut PersistedHandoffState,
        caller: &str,
        principal: &str,
        operation: &str,
        outcome: &str,
        source_kind: Option<HandoffSourceKind>,
        selection_bytes: usize,
    ) -> Result<(), HandoffError> {
        let next = st
            .next_audit_seq
            .checked_add(1)
            .ok_or_else(|| HandoffError::IoFailed {
                detail: "audit sequence overflow".into(),
            })?;
        let seq = st.next_audit_seq;
        st.next_audit_seq = next;
        if st.audit.len() >= MAX_AUDIT_EVENTS {
            st.audit.pop_front();
        }
        st.audit.push_back(HandoffAuditEvent {
            seq,
            timestamp_ms: now_ms(),
            caller: sanitize_audit_id(caller),
            principal: sanitize_audit_id(principal),
            operation: operation.into(),
            outcome: outcome.into(),
            source_kind: source_kind.map(|k| k.as_str().into()),
            reads_prior_window_history: false,
            attachments_count: 0,
            selection_bytes,
        });
        Ok(())
    }

    pub fn register_surface(
        &self,
        req: RegisterSurfaceRequest,
    ) -> Result<SourceSurfaceState, HandoffError> {
        validate_id(&req.caller, "caller")?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.surface_id, "surface_id")?;
        validate_id(&req.source_app, "source_app")?;
        if !req.source_kind.allows_source_app(&req.source_app)
            || (req.caller != req.source_app && req.caller != HOST_ADMIN_CALLER)
        {
            return Err(HandoffError::UnauthorizedSource {
                detail: format!(
                    "caller '{}' cannot register {:?} surface for '{}'",
                    req.caller, req.source_kind, req.source_app
                ),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let next_revision = if let Some(existing) = st.surfaces.get(&req.surface_id).cloned() {
            if existing.owner_principal != req.principal {
                Self::push_audit(
                    &mut st,
                    &req.caller,
                    &req.principal,
                    "register_surface",
                    "cross_principal_denied",
                    Some(req.source_kind),
                    0,
                )?;
                self.save_locked(&st)?;
                return Err(HandoffError::CrossPrincipalDenied {
                    detail: "surface_id belongs to another principal".into(),
                });
            }
            if existing.source_app != req.source_app || existing.source_kind != req.source_kind {
                Self::push_audit(
                    &mut st,
                    &req.caller,
                    &req.principal,
                    "register_surface",
                    "unauthorized_source",
                    Some(req.source_kind),
                    0,
                )?;
                self.save_locked(&st)?;
                return Err(HandoffError::UnauthorizedSource {
                    detail: format!(
                        "surface '{}' is already bound to '{}' ({:?})",
                        req.surface_id, existing.source_app, existing.source_kind
                    ),
                });
            }
            // Same-app re-registration invalidates any undelivered pending handoffs and bumps revision.
            for h in st.handoffs.values_mut() {
                if h.surface_id == req.surface_id && h.status == HandoffStatus::Pending {
                    h.status = HandoffStatus::Invalidated;
                    h.invalidation_reason = Some("revision_changed".into());
                }
            }
            existing
                .revision
                .checked_add(1)
                .ok_or_else(|| HandoffError::InvalidInput {
                    detail: "surface revision overflow".into(),
                })?
        } else {
            if st.surfaces.len() >= MAX_SURFACES {
                return Err(HandoffError::CapacityExceeded {
                    detail: format!("surface cap ({MAX_SURFACES}) reached"),
                });
            }
            1
        };

        if req.focused {
            if let Some(prev_id) = st
                .active_window_by_principal
                .insert(req.principal.clone(), req.surface_id.clone())
            {
                if prev_id != req.surface_id {
                    if let Some(prev) = st.surfaces.get_mut(&prev_id) {
                        prev.active_focused = false;
                    }
                    for h in st.handoffs.values_mut() {
                        if h.surface_id == prev_id && h.status == HandoffStatus::Pending {
                            h.status = HandoffStatus::Invalidated;
                            h.invalidation_reason = Some("window_switched".into());
                        }
                    }
                }
            }
        } else if st
            .active_window_by_principal
            .get(&req.principal)
            .map(String::as_str)
            == Some(req.surface_id.as_str())
        {
            st.active_window_by_principal.remove(&req.principal);
            for h in st.handoffs.values_mut() {
                if h.surface_id == req.surface_id && h.status == HandoffStatus::Pending {
                    h.status = HandoffStatus::Invalidated;
                    h.invalidation_reason = Some("window_switched".into());
                }
            }
        }

        let surface = SourceSurfaceState {
            surface_id: req.surface_id.clone(),
            owner_principal: req.principal.clone(),
            source_kind: req.source_kind,
            source_app: req.source_app,
            revision: next_revision,
            active_focused: req.focused,
            destroyed: false,
        };
        st.surfaces.insert(req.surface_id, surface.clone());
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "register_surface",
            "ok",
            Some(req.source_kind),
            0,
        )?;
        self.save_locked(&st)?;
        Ok(surface)
    }

    pub fn create_handoff(&self, req: CreateHandoffRequest) -> Result<HandoffRecord, HandoffError> {
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;

        if validate_id(&req.caller, "caller").is_err()
            || validate_id(&req.principal, "principal").is_err()
            || validate_id(&req.surface_id, "surface_id").is_err()
        {
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "create_handoff",
                "invalid_input",
                None,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(HandoffError::InvalidInput {
                detail: "invalid caller, principal, or surface_id".into(),
            });
        }

        let Some(surf) = st.surfaces.get(&req.surface_id).cloned() else {
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "create_handoff",
                "surface_not_found",
                None,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(HandoffError::SurfaceNotFound {
                surface_id: req.surface_id,
            });
        };

        let deny = |st: &mut PersistedHandoffState, err: HandoffError| -> Result<HandoffRecord, HandoffError> {
            let _ = Self::push_audit(
                st,
                &req.caller,
                &req.principal,
                "create_handoff",
                err.result_code(),
                Some(surf.source_kind),
                0,
            );
            let _ = self.save_locked(st);
            Err(err)
        };

        if surf.owner_principal != req.principal {
            return deny(
                &mut st,
                HandoffError::CrossPrincipalDenied {
                    detail: "caller principal does not own surface".into(),
                },
            );
        }
        if req.caller != surf.source_app {
            return deny(
                &mut st,
                HandoffError::UnauthorizedSource {
                    detail: format!(
                        "caller '{}' does not match surface app '{}'",
                        req.caller, surf.source_app
                    ),
                },
            );
        }
        if req.receiver_app != LENS_RECEIVER_APP {
            return deny(
                &mut st,
                HandoffError::WrongReceiver {
                    receiver: req.receiver_app,
                },
            );
        }
        if req.prior_window_history_requested {
            return deny(&mut st, HandoffError::HistoryAccessForbidden);
        }
        if surf.destroyed || !surf.active_focused {
            return deny(
                &mut st,
                HandoffError::SourceInvalidated {
                    reason: if surf.destroyed {
                        "source_destroyed".into()
                    } else {
                        "surface_not_focused".into()
                    },
                },
            );
        }
        if req.in_private {
            return deny(
                &mut st,
                HandoffError::PrivacyRefused {
                    reason: "in_private_session".into(),
                },
            );
        }
        if req.protected_field {
            return deny(
                &mut st,
                HandoffError::PrivacyRefused {
                    reason: "protected_password_field".into(),
                },
            );
        }
        if let Some(ref loc) = req.source_locator {
            if loc.len() > MAX_LOCATOR_BYTES
                || loc.bytes().any(|b| b == 0 || b == b'\r' || b == b'\n')
            {
                return deny(
                    &mut st,
                    HandoffError::InvalidInput {
                        detail: "invalid source_locator".into(),
                    },
                );
            }
            if is_sensitive_url(loc) {
                return deny(
                    &mut st,
                    HandoffError::PrivacyRefused {
                        reason: "sensitive_url".into(),
                    },
                );
            }
        }
        if req.source_locator_available {
            if req
                .source_locator
                .as_deref()
                .map(|s| s.trim().is_empty())
                .unwrap_or(true)
            {
                return deny(
                    &mut st,
                    HandoffError::InvalidInput {
                        detail: "source_locator_available=true requires non-empty source_locator"
                            .into(),
                    },
                );
            }
        } else if req.source_locator.is_some() {
            return deny(
                &mut st,
                HandoffError::InvalidInput {
                    detail: "source_locator must be omitted when source_locator_available=false"
                        .into(),
                },
            );
        }
        if req.selected_text.trim().is_empty() {
            return deny(&mut st, HandoffError::EmptySelection);
        }
        if req.selected_text.len() > MAX_SELECTION_BYTES {
            return deny(
                &mut st,
                HandoffError::InvalidInput {
                    detail: format!("selected_text exceeds {MAX_SELECTION_BYTES} bytes"),
                },
            );
        }
        if req.source_title.len() > MAX_TITLE_BYTES {
            return deny(
                &mut st,
                HandoffError::InvalidInput {
                    detail: format!("source_title exceeds {MAX_TITLE_BYTES} bytes"),
                },
            );
        }
        if req.ttl_ms == 0 || req.ttl_ms > MAX_TTL_MS {
            return deny(
                &mut st,
                HandoffError::InvalidInput {
                    detail: format!("ttl_ms must be 1..={MAX_TTL_MS}"),
                },
            );
        }
        if st.handoffs.len() >= MAX_HANDOFFS {
            return deny(
                &mut st,
                HandoffError::CapacityExceeded {
                    detail: format!("handoff cap ({MAX_HANDOFFS}) reached"),
                },
            );
        }

        let created = req.now_ms_override.unwrap_or_else(now_ms);
        let expires = created.saturating_add(req.ttl_ms);
        let handoff_id = format!("hoff-{}", random_hex_128());
        let sha = sha256_hex(req.selected_text.as_bytes());
        let rec = HandoffRecord {
            handoff_id: handoff_id.clone(),
            owner_principal: req.principal.clone(),
            source_kind: surf.source_kind,
            source_app: surf.source_app,
            surface_id: surf.surface_id,
            surface_revision: surf.revision,
            receiver_app: LENS_RECEIVER_APP.into(),
            selected_text: req.selected_text,
            selection_sha256: sha,
            source_title: req.source_title,
            source_locator_available: req.source_locator_available,
            source_locator: if req.source_locator_available {
                req.source_locator
            } else {
                None
            },
            reads_prior_window_history: false,
            created_at_ms: created,
            expires_at_ms: expires,
            status: HandoffStatus::Pending,
            invalidation_reason: None,
            delivered_snapshot_id: None,
        };
        let sel_bytes = rec.selected_text.len();
        st.handoffs.insert(handoff_id, rec.clone());
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "create_handoff",
            "ok",
            Some(surf.source_kind),
            sel_bytes,
        )?;
        self.save_locked(&st)?;
        Ok(rec)
    }

    pub fn redeem_handoff(
        &self,
        req: RedeemHandoffRequest,
    ) -> Result<DeliveredSnapshot, HandoffError> {
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;

        if validate_id(&req.caller, "caller").is_err()
            || validate_id(&req.principal, "principal").is_err()
            || validate_id(&req.handoff_id, "handoff_id").is_err()
        {
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "redeem_handoff",
                "invalid_input",
                None,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(HandoffError::InvalidInput {
                detail: "invalid caller, principal, or handoff_id".into(),
            });
        }
        if req.caller != LENS_RECEIVER_APP {
            let err = HandoffError::WrongReceiver {
                receiver: req.caller.clone(),
            };
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "redeem_handoff",
                err.result_code(),
                None,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(err);
        }

        let Some(mut h) = st.handoffs.get(&req.handoff_id).cloned() else {
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "redeem_handoff",
                "handoff_not_found",
                None,
                0,
            )?;
            self.save_locked(&st)?;
            return Err(HandoffError::HandoffNotFound {
                handoff_id: req.handoff_id,
            });
        };

        let h_source_kind = h.source_kind;
        let deny = |st: &mut PersistedHandoffState,
                    updated: Option<HandoffRecord>,
                    err: HandoffError|
         -> Result<DeliveredSnapshot, HandoffError> {
            if let Some(uh) = updated {
                st.handoffs.insert(uh.handoff_id.clone(), uh);
            }
            let _ = Self::push_audit(
                st,
                &req.caller,
                &req.principal,
                "redeem_handoff",
                err.result_code(),
                Some(h_source_kind),
                0,
            );
            let _ = self.save_locked(st);
            Err(err)
        };

        if h.owner_principal != req.principal {
            return deny(
                &mut st,
                None,
                HandoffError::CrossPrincipalDenied {
                    detail: "principal cannot redeem another principal's handoff".into(),
                },
            );
        }
        match h.status {
            HandoffStatus::Redeemed => {
                return deny(
                    &mut st,
                    None,
                    HandoffError::AlreadyRedeemed {
                        handoff_id: h.handoff_id.clone(),
                    },
                );
            }
            HandoffStatus::Revoked => {
                return deny(
                    &mut st,
                    None,
                    HandoffError::HandoffRevoked {
                        handoff_id: h.handoff_id.clone(),
                    },
                );
            }
            HandoffStatus::Expired => {
                return deny(
                    &mut st,
                    None,
                    HandoffError::HandoffExpired {
                        handoff_id: h.handoff_id.clone(),
                    },
                );
            }
            HandoffStatus::Invalidated => {
                return deny(
                    &mut st,
                    None,
                    HandoffError::SourceInvalidated {
                        reason: h
                            .invalidation_reason
                            .clone()
                            .unwrap_or_else(|| "source_changed".into()),
                    },
                );
            }
            HandoffStatus::Pending => {}
        }

        let now = req.now_ms_override.unwrap_or_else(now_ms);
        if now < h.created_at_ms {
            return deny(
                &mut st,
                None,
                HandoffError::ClockRegressed {
                    handoff_id: h.handoff_id.clone(),
                },
            );
        }
        if now > h.expires_at_ms {
            h.status = HandoffStatus::Expired;
            return deny(
                &mut st,
                Some(h.clone()),
                HandoffError::HandoffExpired {
                    handoff_id: h.handoff_id.clone(),
                },
            );
        }

        // Verify live source surface hasn't switched, refreshed, changed owner/app, or been destroyed.
        let active_for_principal = st
            .active_window_by_principal
            .get(&h.owner_principal)
            .map(String::as_str);
        match st.surfaces.get(&h.surface_id) {
            None => {
                h.status = HandoffStatus::Invalidated;
                h.invalidation_reason = Some("source_destroyed".into());
                return deny(
                    &mut st,
                    Some(h),
                    HandoffError::SourceInvalidated {
                        reason: "source_destroyed".into(),
                    },
                );
            }
            Some(surf) if surf.destroyed => {
                h.status = HandoffStatus::Invalidated;
                h.invalidation_reason = Some("source_destroyed".into());
                return deny(
                    &mut st,
                    Some(h),
                    HandoffError::SourceInvalidated {
                        reason: "source_destroyed".into(),
                    },
                );
            }
            Some(surf)
                if surf.owner_principal != h.owner_principal
                    || surf.source_app != h.source_app
                    || surf.source_kind != h.source_kind =>
            {
                h.status = HandoffStatus::Invalidated;
                h.invalidation_reason = Some("source_changed".into());
                return deny(
                    &mut st,
                    Some(h),
                    HandoffError::SourceInvalidated {
                        reason: "source_changed".into(),
                    },
                );
            }
            Some(surf) if !surf.active_focused || active_for_principal != Some(h.surface_id.as_str()) => {
                h.status = HandoffStatus::Invalidated;
                h.invalidation_reason = Some("window_switched".into());
                return deny(
                    &mut st,
                    Some(h),
                    HandoffError::SourceInvalidated {
                        reason: "window_switched".into(),
                    },
                );
            }
            Some(surf) if surf.revision != h.surface_revision => {
                h.status = HandoffStatus::Invalidated;
                h.invalidation_reason = Some("revision_changed".into());
                return deny(
                    &mut st,
                    Some(h),
                    HandoffError::SourceInvalidated {
                        reason: "revision_changed".into(),
                    },
                );
            }
            Some(_) => {}
        }

        if st.snapshots.len() >= MAX_SNAPSHOTS {
            return deny(
                &mut st,
                None,
                HandoffError::CapacityExceeded {
                    detail: format!("snapshot cap ({MAX_SNAPSHOTS}) reached"),
                },
            );
        }

        // Honest locator: pass "" when source_locator_available=false (never fabricate autoui://).
        let preview_url = if h.source_locator_available {
            h.source_locator.as_deref().unwrap_or("")
        } else {
            ""
        };
        let preview = extract_lens_context_pure(
            LENS_RECEIVER_APP,
            LensSourceChannel::LensApp,
            preview_url,
            &h.source_title,
            &h.selected_text,
            false,
        );
        let snapshot_id = format!("snap-{}", random_hex_128());
        let snap = DeliveredSnapshot {
            snapshot_id: snapshot_id.clone(),
            handoff_id: h.handoff_id.clone(),
            owner_principal: h.owner_principal.clone(),
            receiver_app: LENS_RECEIVER_APP.into(),
            source_kind: h.source_kind,
            source_app: h.source_app.clone(),
            surface_id: h.surface_id.clone(),
            captured_surface_revision: h.surface_revision,
            selected_text: h.selected_text.clone(),
            selection_sha256: h.selection_sha256.clone(),
            source_title: h.source_title.clone(),
            source_locator_available: h.source_locator_available,
            source_locator: h.source_locator.clone(),
            reads_prior_window_history: false,
            immutable: true,
            delivered_at_ms: now,
            structured_preview: preview,
        };
        let sel_bytes = snap.selected_text.len();
        h.status = HandoffStatus::Redeemed;
        h.delivered_snapshot_id = Some(snapshot_id.clone());
        st.handoffs.insert(h.handoff_id.clone(), h);
        st.snapshots.insert(snapshot_id, snap.clone());
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "redeem_handoff",
            "ok",
            Some(snap.source_kind),
            sel_bytes,
        )?;
        self.save_locked(&st)?;
        Ok(snap)
    }

    /// Purges an ephemeral delivered snapshot, its one-shot handoff record, and
    /// its now-unreferenced surface from `handoff-svc` state (leaving all committed
    /// Notes records completely intact). Used by standalone AutoLens on exit / replace.
    pub fn release_ephemeral_snapshot(
        &self,
        caller: &str,
        principal: &str,
        snapshot_id: &str,
    ) -> Result<bool, HandoffError> {
        validate_id(caller, "caller")?;
        validate_id(principal, "principal")?;
        validate_id(snapshot_id, "snapshot_id")?;
        if caller != LENS_RECEIVER_APP && caller != HOST_ADMIN_CALLER {
            return Err(HandoffError::WrongReceiver {
                receiver: caller.into(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(snap) = st.snapshots.get(snapshot_id).cloned() else {
            return Ok(false);
        };
        if snap.owner_principal != principal {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "release_ephemeral_snapshot",
                "cross_principal_denied",
                Some(snap.source_kind),
                0,
            )?;
            self.save_locked(&st)?;
            return Err(HandoffError::CrossPrincipalDenied {
                detail: "principal cannot release another principal's snapshot".into(),
            });
        }
        st.snapshots.remove(snapshot_id);
        st.handoffs.remove(&snap.handoff_id);
        let surface_still_referenced = st
            .handoffs
            .values()
            .any(|h| h.surface_id == snap.surface_id)
            || st
                .snapshots
                .values()
                .any(|s| s.surface_id == snap.surface_id);
        if !surface_still_referenced {
            st.surfaces.remove(&snap.surface_id);
            if st
                .active_window_by_principal
                .get(principal)
                .map(String::as_str)
                == Some(snap.surface_id.as_str())
            {
                st.active_window_by_principal.remove(principal);
            }
        }
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "release_ephemeral_snapshot",
            "ok",
            Some(snap.source_kind),
            0,
        )?;
        self.save_locked(&st)?;
        Ok(true)
    }

    pub fn revoke_handoff(&self, req: RevokeHandoffRequest) -> Result<HandoffRecord, HandoffError> {
        validate_id(&req.caller, "caller")?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.handoff_id, "handoff_id")?;

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(mut h) = st.handoffs.get(&req.handoff_id).cloned() else {
            return Err(HandoffError::HandoffNotFound {
                handoff_id: req.handoff_id,
            });
        };
        if h.owner_principal != req.principal {
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "revoke_handoff",
                "cross_principal_denied",
                Some(h.source_kind),
                0,
            )?;
            self.save_locked(&st)?;
            return Err(HandoffError::CrossPrincipalDenied {
                detail: "principal cannot revoke another principal's handoff".into(),
            });
        }
        if req.caller != h.source_app && req.caller != HOST_ADMIN_CALLER {
            return Err(HandoffError::UnauthorizedSource {
                detail: format!("caller '{}' cannot revoke handoff", req.caller),
            });
        }
        if h.status == HandoffStatus::Redeemed {
            return Err(HandoffError::AlreadyRedeemed {
                handoff_id: h.handoff_id,
            });
        }
        h.status = HandoffStatus::Revoked;
        st.handoffs.insert(h.handoff_id.clone(), h.clone());
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "revoke_handoff",
            "ok",
            Some(h.source_kind),
            0,
        )?;
        self.save_locked(&st)?;
        Ok(h)
    }

    /// Processes a host/source lifecycle event (`switch_window`, `destroy_source`,
    /// `bump_revision`), invalidating any UNDELIVERED pending handoffs for the
    /// affected surface while leaving already-delivered snapshots immutable.
    pub fn notify_source_event(
        &self,
        req: SourceEventRequest,
    ) -> Result<(SourceSurfaceState, usize), HandoffError> {
        validate_id(&req.caller, "caller")?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.surface_id, "surface_id")?;
        if let Some(ref next_id) = req.next_active_surface_id {
            if req.event != SourceEventKind::SwitchWindow {
                return Err(HandoffError::InvalidInput {
                    detail: "--next-active-surface is only valid with --event switch_window".into(),
                });
            }
            validate_id(next_id, "next_active_surface_id")?;
            if next_id == &req.surface_id {
                return Err(HandoffError::InvalidInput {
                    detail: "next_active_surface_id cannot equal surface_id being switched away from".into(),
                });
            }
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(mut surf) = st.surfaces.get(&req.surface_id).cloned() else {
            return Err(HandoffError::SurfaceNotFound {
                surface_id: req.surface_id,
            });
        };
        if surf.owner_principal != req.principal {
            return Err(HandoffError::CrossPrincipalDenied {
                detail: "principal cannot emit source events for another principal".into(),
            });
        }
        if req.caller != surf.source_app && req.caller != HOST_ADMIN_CALLER {
            return Err(HandoffError::UnauthorizedSource {
                detail: format!("caller '{}' cannot emit event for '{}'", req.caller, surf.source_app),
            });
        }

        let mut invalidated_surfaces: BTreeSet<String> = BTreeSet::new();
        invalidated_surfaces.insert(surf.surface_id.clone());

        match req.event {
            SourceEventKind::SwitchWindow => {
                // Validate next_active_surface_id BEFORE mutating anything.
                if let Some(ref next_id) = req.next_active_surface_id {
                    let Some(next_surf) = st.surfaces.get(next_id) else {
                        return Err(HandoffError::SurfaceNotFound {
                            surface_id: next_id.clone(),
                        });
                    };
                    if next_surf.owner_principal != req.principal {
                        return Err(HandoffError::CrossPrincipalDenied {
                            detail: "next_active_surface_id belongs to another principal".into(),
                        });
                    }
                    if next_surf.destroyed {
                        return Err(HandoffError::InvalidInput {
                            detail: "next_active_surface_id is destroyed".into(),
                        });
                    }
                }
                surf.active_focused = false;
                st.surfaces.insert(surf.surface_id.clone(), surf.clone());
                if st.active_window_by_principal.get(&req.principal) == Some(&surf.surface_id) {
                    st.active_window_by_principal.remove(&req.principal);
                }
                if let Some(ref next_id) = req.next_active_surface_id {
                    // Unfocus any previously active surface for this principal too!
                    if let Some(prev_active) = st
                        .active_window_by_principal
                        .insert(req.principal.clone(), next_id.clone())
                    {
                        if &prev_active != next_id {
                            if let Some(prev_surf) = st.surfaces.get_mut(&prev_active) {
                                prev_surf.active_focused = false;
                            }
                            invalidated_surfaces.insert(prev_active);
                        }
                    }
                    if let Some(next_surf) = st.surfaces.get_mut(next_id) {
                        next_surf.active_focused = true;
                    }
                }
            }
            SourceEventKind::DestroySource => {
                surf.destroyed = true;
                surf.active_focused = false;
                st.surfaces.insert(surf.surface_id.clone(), surf.clone());
                if st.active_window_by_principal.get(&req.principal) == Some(&surf.surface_id) {
                    st.active_window_by_principal.remove(&req.principal);
                }
            }
            SourceEventKind::BumpRevision => {
                if surf.destroyed {
                    return Err(HandoffError::SourceInvalidated {
                        reason: "source_destroyed".into(),
                    });
                }
                surf.revision = surf.revision.checked_add(1).ok_or_else(|| {
                    HandoffError::InvalidInput {
                        detail: "surface revision overflow".into(),
                    }
                })?;
                st.surfaces.insert(surf.surface_id.clone(), surf.clone());
            }
        }

        let mut invalidated = 0usize;
        for h in st.handoffs.values_mut() {
            if invalidated_surfaces.contains(&h.surface_id) && h.status == HandoffStatus::Pending {
                h.status = HandoffStatus::Invalidated;
                h.invalidation_reason = Some(req.event.reason_str().into());
                invalidated += 1;
            }
        }
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "source_event",
            "ok",
            Some(surf.source_kind),
            0,
        )?;
        self.save_locked(&st)?;
        Ok((surf, invalidated))
    }

    pub fn inspect_snapshot(
        &self,
        caller: &str,
        principal: &str,
        snapshot_id: &str,
    ) -> Result<DeliveredSnapshot, HandoffError> {
        validate_id(caller, "caller")?;
        validate_id(principal, "principal")?;
        validate_id(snapshot_id, "snapshot_id")?;
        if caller != LENS_RECEIVER_APP && caller != HOST_ADMIN_CALLER {
            return Err(HandoffError::WrongReceiver {
                receiver: caller.into(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (st, _) = self.load_locked()?;
        let Some(snap) = st.snapshots.get(snapshot_id).cloned() else {
            return Err(HandoffError::SnapshotNotFound {
                snapshot_id: snapshot_id.into(),
            });
        };
        if snap.owner_principal != principal {
            return Err(HandoffError::CrossPrincipalDenied {
                detail: "principal cannot inspect another principal's snapshot".into(),
            });
        }
        Ok(snap)
    }

    /// Attachment-free Notes text save contract (`015-notes`, `attachments_count == 0`).
    pub fn save_text_only_to_notes(
        &self,
        req: SaveNotesTextRequest,
    ) -> Result<NotesSaveReceipt, HandoffError> {
        validate_id(&req.caller, "caller")?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.snapshot_id, "snapshot_id")?;
        validate_id(&req.request_id, "request_id")?;
        if req.user_note.len() > MAX_USER_NOTE_BYTES {
            return Err(HandoffError::InvalidInput {
                detail: format!("user_note exceeds {MAX_USER_NOTE_BYTES} bytes"),
            });
        }
        if req.caller != LENS_RECEIVER_APP {
            return Err(HandoffError::WrongReceiver {
                receiver: req.caller,
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(snap) = st.snapshots.get(&req.snapshot_id).cloned() else {
            return Err(HandoffError::SnapshotNotFound {
                snapshot_id: req.snapshot_id,
            });
        };
        if snap.owner_principal != req.principal {
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "save_notes_text",
                "cross_principal_denied",
                Some(snap.source_kind),
                0,
            )?;
            self.save_locked(&st)?;
            return Err(HandoffError::CrossPrincipalDenied {
                detail: "principal cannot save another principal's snapshot".into(),
            });
        }

        let ik = idempotency_key(&req.principal, &req.request_id);
        if let Some(existing_id) = st.idempotency_index.get(&ik).cloned() {
            let Some(existing) = st.notes_records.get(&existing_id).cloned() else {
                return Err(HandoffError::IoFailed {
                    detail: "corrupted idempotency index".into(),
                });
            };
            if existing.snapshot_id != req.snapshot_id || existing.user_note != req.user_note {
                Self::push_audit(
                    &mut st,
                    &req.caller,
                    &req.principal,
                    "save_notes_text",
                    "idempotency_payload_mismatch",
                    Some(snap.source_kind),
                    0,
                )?;
                self.save_locked(&st)?;
                return Err(HandoffError::IdempotencyPayloadMismatch {
                    request_id: req.request_id,
                });
            }
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "save_notes_text",
                "ok",
                Some(snap.source_kind),
                existing.selected_text.len(),
            )?;
            self.save_locked(&st)?;
            return Ok(NotesSaveReceipt {
                contract: ACS_LENS_HANDOFF_CONTRACT.into(),
                deduplicated: true,
                record: existing,
            });
        }

        if st.notes_records.len() >= MAX_NOTES_RECORDS {
            return Err(HandoffError::CapacityExceeded {
                detail: format!("notes records cap ({MAX_NOTES_RECORDS}) reached"),
            });
        }

        let record_id = format!("note-txt-{}", random_hex_128());
        let record = NotesTextRecord {
            record_id: record_id.clone(),
            request_id: req.request_id,
            owner_principal: req.principal.clone(),
            producer: "lens".into(),
            target_app: NOTES_TARGET_APP.into(),
            snapshot_id: snap.snapshot_id,
            source_kind: snap.source_kind,
            source_app: snap.source_app,
            source_title: snap.source_title,
            source_locator_available: snap.source_locator_available,
            source_locator: if snap.source_locator_available {
                snap.source_locator
            } else {
                None
            },
            selected_text: snap.selected_text,
            selection_sha256: snap.selection_sha256,
            user_note: req.user_note,
            attachments: Vec::new(),
            attachments_count: 0,
            saved_at_ms: now_ms(),
        };
        let sel_bytes = record.selected_text.len();
        st.notes_records.insert(record_id.clone(), record.clone());
        st.idempotency_index.insert(ik, record_id);
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "save_notes_text",
            "ok",
            Some(snap.source_kind),
            sel_bytes,
        )?;
        self.save_locked(&st)?;
        Ok(NotesSaveReceipt {
            contract: ACS_LENS_HANDOFF_CONTRACT.into(),
            deduplicated: false,
            record,
        })
    }

    pub fn reopen_notes_records(
        &self,
        caller: &str,
        principal: &str,
    ) -> Result<(Vec<NotesTextRecord>, bool), HandoffError> {
        validate_id(caller, "caller")?;
        validate_id(principal, "principal")?;
        if !matches!(caller, NOTES_TARGET_APP | LENS_RECEIVER_APP | HOST_ADMIN_CALLER) {
            return Err(HandoffError::UnauthorizedSource {
                detail: format!("caller '{caller}' cannot read Notes records"),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (st, quarantined) = self.load_locked()?;
        let mut records: Vec<NotesTextRecord> = st
            .notes_records
            .into_values()
            .filter(|r| r.owner_principal == principal)
            .collect();
        records.sort_by_key(|r| (r.saved_at_ms, r.record_id.clone()));
        Ok((records, quarantined))
    }

    pub fn audit_tail(&self, limit: usize) -> Result<(Vec<HandoffAuditEvent>, bool), HandoffError> {
        let cap = limit.clamp(1, MAX_AUDIT_EVENTS);
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (st, quarantined) = self.load_locked()?;
        let skip = st.audit.len().saturating_sub(cap);
        Ok((st.audit.into_iter().skip(skip).collect(), quarantined))
    }
}

// ---------------------------------------------------------------------------
// Strict CLI Parsing & Dispatch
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
                && !matches!(arg.as_str(), "--text" | "--title" | "--note")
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

fn parse_bool_strict(raw: &str, flag: &str) -> Result<bool, String> {
    match raw {
        "true" => Ok(true),
        "false" => Ok(false),
        _ => Err(format!("{flag} must be 'true' or 'false'")),
    }
}

fn parse_u64_strict(raw: &str, flag: &str) -> Result<u64, String> {
    if raw != raw.trim() || raw.is_empty() {
        return Err(format!("invalid {flag}"));
    }
    raw.parse::<u64>().map_err(|_| format!("invalid {flag}"))
}

fn required_flag<'a>(flags: &'a BTreeMap<String, String>, key: &str) -> Result<&'a str, String> {
    flags
        .get(key)
        .map(String::as_str)
        .ok_or_else(|| format!("missing required {key}"))
}

pub fn run_lens_handoff_op_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(
        args,
        &[
            "--acs-lens-handoff-op",
            "--state-dir",
            "--caller",
            "--principal",
            "--surface-id",
            "--source-kind",
            "--source-app",
            "--focused",
            "--receiver",
            "--text",
            "--title",
            "--locator-available",
            "--locator",
            "--in-private",
            "--protected-field",
            "--prior-history",
            "--ttl-ms",
            "--now-ms",
            "--handoff-id",
            "--snapshot-id",
            "--event",
            "--next-active-surface",
            "--request-id",
            "--note",
            "--limit",
        ],
        &[],
    )?;
    let op = required_flag(&flags, "--acs-lens-handoff-op")?;

    match op {
        "discover" => {
            reject_extra_flags(&flags, &["--acs-lens-handoff-op"])?;
            let cap = LensHandoffService::discover_capability();
            println!(
                "{}",
                serde_json::to_string_pretty(&cap).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "register-surface" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-handoff-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--surface-id",
                    "--source-kind",
                    "--source-app",
                    "--focused",
                ],
            )?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let caller = required_flag(&flags, "--caller")?.to_string();
            let principal = required_flag(&flags, "--principal")?.to_string();
            let surface_id = required_flag(&flags, "--surface-id")?.to_string();
            let source_kind = HandoffSourceKind::parse(required_flag(&flags, "--source-kind")?)
                .map_err(|e| e.to_string())?;
            let source_app = required_flag(&flags, "--source-app")?.to_string();
            let focused = flags
                .get("--focused")
                .map(|v| parse_bool_strict(v, "--focused"))
                .transpose()?
                .unwrap_or(true);
            // Validate caller/IDs/source allowlist BEFORE creating state_dir on disk.
            validate_id(&caller, "caller").map_err(|e| e.to_string())?;
            validate_id(&principal, "principal").map_err(|e| e.to_string())?;
            validate_id(&surface_id, "surface_id").map_err(|e| e.to_string())?;
            validate_id(&source_app, "source_app").map_err(|e| e.to_string())?;
            if !source_kind.allows_source_app(&source_app)
                || (caller != source_app && caller != HOST_ADMIN_CALLER)
            {
                return Err(HandoffError::UnauthorizedSource {
                    detail: format!(
                        "caller '{caller}' cannot register {source_kind:?} surface for '{source_app}'"
                    ),
                }
                .to_string());
            }
            let svc = LensHandoffService::new(state_dir).map_err(|e| e.to_string())?;
            let surf = svc
                .register_surface(RegisterSurfaceRequest {
                    caller,
                    principal,
                    surface_id,
                    source_kind,
                    source_app,
                    focused,
                })
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&surf).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "create-handoff" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-handoff-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--surface-id",
                    "--receiver",
                    "--text",
                    "--title",
                    "--locator-available",
                    "--locator",
                    "--in-private",
                    "--protected-field",
                    "--prior-history",
                    "--ttl-ms",
                    "--now-ms",
                ],
            )?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let caller = required_flag(&flags, "--caller")?.to_string();
            let principal = required_flag(&flags, "--principal")?.to_string();
            let surface_id = required_flag(&flags, "--surface-id")?.to_string();
            let receiver_app = flags
                .get("--receiver")
                .cloned()
                .unwrap_or_else(|| LENS_RECEIVER_APP.into());
            let selected_text = required_flag(&flags, "--text")?.to_string();
            let source_title = flags.get("--title").cloned().unwrap_or_default();
            let source_locator_available = flags
                .get("--locator-available")
                .map(|v| parse_bool_strict(v, "--locator-available"))
                .transpose()?
                .unwrap_or(false);
            let source_locator = flags.get("--locator").cloned();
            let in_private = flags
                .get("--in-private")
                .map(|v| parse_bool_strict(v, "--in-private"))
                .transpose()?
                .unwrap_or(false);
            let protected_field = flags
                .get("--protected-field")
                .map(|v| parse_bool_strict(v, "--protected-field"))
                .transpose()?
                .unwrap_or(false);
            let prior_window_history_requested = flags
                .get("--prior-history")
                .map(|v| parse_bool_strict(v, "--prior-history"))
                .transpose()?
                .unwrap_or(false);
            let ttl_ms = flags
                .get("--ttl-ms")
                .map(|v| parse_u64_strict(v, "--ttl-ms"))
                .transpose()?
                .unwrap_or(30_000);
            let now_ms_override = flags
                .get("--now-ms")
                .map(|v| parse_u64_strict(v, "--now-ms"))
                .transpose()?;
            let svc = LensHandoffService::new(state_dir).map_err(|e| e.to_string())?;
            let rec = svc
                .create_handoff(CreateHandoffRequest {
                    caller,
                    principal,
                    surface_id,
                    receiver_app,
                    selected_text,
                    source_title,
                    source_locator_available,
                    source_locator,
                    in_private,
                    protected_field,
                    prior_window_history_requested,
                    ttl_ms,
                    now_ms_override,
                })
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&rec).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "redeem-handoff" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-handoff-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--handoff-id",
                    "--now-ms",
                ],
            )?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let caller = required_flag(&flags, "--caller")?.to_string();
            let principal = required_flag(&flags, "--principal")?.to_string();
            let handoff_id = required_flag(&flags, "--handoff-id")?.to_string();
            let now_ms_override = flags
                .get("--now-ms")
                .map(|v| parse_u64_strict(v, "--now-ms"))
                .transpose()?;
            let svc = LensHandoffService::new(state_dir).map_err(|e| e.to_string())?;
            let snap = svc
                .redeem_handoff(RedeemHandoffRequest {
                    caller,
                    principal,
                    handoff_id,
                    now_ms_override,
                })
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&snap).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "revoke-handoff" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-handoff-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--handoff-id",
                ],
            )?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let caller = required_flag(&flags, "--caller")?.to_string();
            let principal = required_flag(&flags, "--principal")?.to_string();
            let handoff_id = required_flag(&flags, "--handoff-id")?.to_string();
            validate_id(&caller, "caller").map_err(|e| e.to_string())?;
            validate_id(&principal, "principal").map_err(|e| e.to_string())?;
            validate_id(&handoff_id, "handoff_id").map_err(|e| e.to_string())?;
            let svc = LensHandoffService::new(state_dir).map_err(|e| e.to_string())?;
            let rec = svc
                .revoke_handoff(RevokeHandoffRequest {
                    caller,
                    principal,
                    handoff_id,
                })
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&rec).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "source-event" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-handoff-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--surface-id",
                    "--event",
                    "--next-active-surface",
                ],
            )?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let caller = required_flag(&flags, "--caller")?.to_string();
            let principal = required_flag(&flags, "--principal")?.to_string();
            let surface_id = required_flag(&flags, "--surface-id")?.to_string();
            let event = SourceEventKind::parse(required_flag(&flags, "--event")?)
                .map_err(|e| e.to_string())?;
            let next_active_surface_id = flags.get("--next-active-surface").cloned();
            validate_id(&caller, "caller").map_err(|e| e.to_string())?;
            validate_id(&principal, "principal").map_err(|e| e.to_string())?;
            validate_id(&surface_id, "surface_id").map_err(|e| e.to_string())?;
            if let Some(ref next_id) = next_active_surface_id {
                if event != SourceEventKind::SwitchWindow {
                    return Err("--next-active-surface is only valid with --event switch_window".into());
                }
                validate_id(next_id, "next_active_surface_id").map_err(|e| e.to_string())?;
                if next_id == &surface_id {
                    return Err("next_active_surface_id cannot equal surface_id".into());
                }
            }
            let svc = LensHandoffService::new(state_dir).map_err(|e| e.to_string())?;
            let (surf, invalidated) = svc
                .notify_source_event(SourceEventRequest {
                    caller,
                    principal,
                    surface_id,
                    event,
                    next_active_surface_id,
                })
                .map_err(|e| e.to_string())?;
            let out = serde_json::json!({
                "surface": surf,
                "invalidated_pending_handoffs": invalidated,
            });
            println!(
                "{}",
                serde_json::to_string_pretty(&out).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "inspect-snapshot" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-handoff-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--snapshot-id",
                ],
            )?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let snapshot_id = required_flag(&flags, "--snapshot-id")?;
            validate_id(caller, "caller").map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(snapshot_id, "snapshot_id").map_err(|e| e.to_string())?;
            if caller != LENS_RECEIVER_APP && caller != HOST_ADMIN_CALLER {
                return Err(HandoffError::WrongReceiver {
                    receiver: caller.into(),
                }
                .to_string());
            }
            let svc = LensHandoffService::new(state_dir).map_err(|e| e.to_string())?;
            let snap = svc
                .inspect_snapshot(caller, principal, snapshot_id)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&snap).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "save-notes-text" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-handoff-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--snapshot-id",
                    "--request-id",
                    "--note",
                ],
            )?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let caller = required_flag(&flags, "--caller")?.to_string();
            let principal = required_flag(&flags, "--principal")?.to_string();
            let snapshot_id = required_flag(&flags, "--snapshot-id")?.to_string();
            let request_id = required_flag(&flags, "--request-id")?.to_string();
            let user_note = flags.get("--note").cloned().unwrap_or_default();
            validate_id(&caller, "caller").map_err(|e| e.to_string())?;
            validate_id(&principal, "principal").map_err(|e| e.to_string())?;
            validate_id(&snapshot_id, "snapshot_id").map_err(|e| e.to_string())?;
            validate_id(&request_id, "request_id").map_err(|e| e.to_string())?;
            if caller != LENS_RECEIVER_APP {
                return Err(HandoffError::WrongReceiver { receiver: caller }.to_string());
            }
            if user_note.len() > MAX_USER_NOTE_BYTES {
                return Err(format!("user_note exceeds {MAX_USER_NOTE_BYTES} bytes"));
            }
            let svc = LensHandoffService::new(state_dir).map_err(|e| e.to_string())?;
            let receipt = svc
                .save_text_only_to_notes(SaveNotesTextRequest {
                    caller,
                    principal,
                    snapshot_id,
                    request_id,
                    user_note,
                })
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&receipt).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "reopen-notes" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-handoff-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                ],
            )?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            validate_id(caller, "caller").map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            if !matches!(caller, NOTES_TARGET_APP | LENS_RECEIVER_APP | HOST_ADMIN_CALLER) {
                return Err(HandoffError::UnauthorizedSource {
                    detail: format!("caller '{caller}' cannot read Notes records"),
                }
                .to_string());
            }
            let svc = LensHandoffService::new(state_dir).map_err(|e| e.to_string())?;
            let (records, quarantined) = svc
                .reopen_notes_records(caller, principal)
                .map_err(|e| e.to_string())?;
            let out = serde_json::json!({
                "contract": ACS_LENS_HANDOFF_CONTRACT,
                "quarantined_corrupt_state": quarantined,
                "count": records.len(),
                "records": records,
            });
            println!(
                "{}",
                serde_json::to_string_pretty(&out).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "audit-tail" => {
            reject_extra_flags(
                &flags,
                &["--acs-lens-handoff-op", "--state-dir", "--limit"],
            )?;
            let state_dir = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let limit = match flags.get("--limit") {
                Some(raw) => {
                    let v = parse_u64_strict(raw, "--limit")? as usize;
                    if v == 0 || v > MAX_AUDIT_EVENTS {
                        return Err(format!("--limit must be 1..={MAX_AUDIT_EVENTS}"));
                    }
                    v
                }
                None => 50,
            };
            let svc = LensHandoffService::new(state_dir).map_err(|e| e.to_string())?;
            let (events, quarantined) = svc.audit_tail(limit).map_err(|e| e.to_string())?;
            let out = serde_json::json!({
                "contract": ACS_LENS_HANDOFF_CONTRACT,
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
        other => Err(format!("unknown --acs-lens-handoff-op '{other}'")),
    }
}

pub fn run_lens_handoff_verify_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(args, &["--work-dir"], &["--acs-lens-handoff-verify"])?;
    reject_extra_flags(&flags, &["--acs-lens-handoff-verify", "--work-dir"])?;
    let work_dir = PathBuf::from(required_flag(&flags, "--work-dir")?);
    let safe = ensure_private_dir_step_by_step(&work_dir, "work-dir").map_err(|e| e.to_string())?;
    let svc = LensHandoffService::new(safe.join("state")).map_err(|e| e.to_string())?;

    // 1. AutoUI source handoff + attachment-free Notes save (no fabricated locator).
    svc.register_surface(RegisterSurfaceRequest {
        caller: "auto-os-config".into(),
        principal: "alice".into(),
        surface_id: "surf-cfg".into(),
        source_kind: HandoffSourceKind::AutouiText,
        source_app: "auto-os-config".into(),
        focused: true,
    })
    .map_err(|e| e.to_string())?;
    let h1 = svc
        .create_handoff(CreateHandoffRequest {
            caller: "auto-os-config".into(),
            principal: "alice".into(),
            surface_id: "surf-cfg".into(),
            receiver_app: LENS_RECEIVER_APP.into(),
            selected_text: "主题包目录策略：默认只读".into(),
            source_title: "系统设置".into(),
            source_locator_available: false,
            source_locator: None,
            in_private: false,
            protected_field: false,
            prior_window_history_requested: false,
            ttl_ms: 10_000,
            now_ms_override: Some(1_000),
        })
        .map_err(|e| e.to_string())?;
    let snap1 = svc
        .redeem_handoff(RedeemHandoffRequest {
            caller: LENS_RECEIVER_APP.into(),
            principal: "alice".into(),
            handoff_id: h1.handoff_id.clone(),
            now_ms_override: Some(1_500),
        })
        .map_err(|e| e.to_string())?;

    // Refreshing source does not mutate snap1.
    svc.notify_source_event(SourceEventRequest {
        caller: "auto-os-config".into(),
        principal: "alice".into(),
        surface_id: "surf-cfg".into(),
        event: SourceEventKind::BumpRevision,
        next_active_surface_id: None,
    })
    .map_err(|e| e.to_string())?;
    let snap1_after = svc
        .inspect_snapshot(LENS_RECEIVER_APP, "alice", &snap1.snapshot_id)
        .map_err(|e| e.to_string())?;
    if snap1_after.selected_text != snap1.selected_text
        || snap1_after.selection_sha256 != snap1.selection_sha256
    {
        return Err("delivered snapshot mutated after source refresh".into());
    }

    let r1 = svc
        .save_text_only_to_notes(SaveNotesTextRequest {
            caller: LENS_RECEIVER_APP.into(),
            principal: "alice".into(),
            snapshot_id: snap1.snapshot_id.clone(),
            request_id: "req-v1".into(),
            user_note: "keep".into(),
        })
        .map_err(|e| e.to_string())?;
    let r2 = svc
        .save_text_only_to_notes(SaveNotesTextRequest {
            caller: LENS_RECEIVER_APP.into(),
            principal: "alice".into(),
            snapshot_id: snap1.snapshot_id,
            request_id: "req-v1".into(),
            user_note: "keep".into(),
        })
        .map_err(|e| e.to_string())?;
    if r1.deduplicated || !r2.deduplicated || r1.record.attachments_count != 0 {
        return Err("idempotency or attachment-free invariant failed".into());
    }
    if r1.record.source_locator_available || r1.record.source_locator.is_some() {
        return Err("locator availability must remain honestly false".into());
    }

    let report = serde_json::json!({
        "contract": ACS_LENS_HANDOFF_CONTRACT,
        "status": "pass",
        "snapshot_immutable_verified": true,
        "notes_attachments_count": r1.record.attachments_count,
        "notes_deduplicated_retry": r2.deduplicated,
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
            "acs-lens-handoff-test-{tag}-{}-{seq}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&dir);
        dir
    }

    #[test]
    fn acs_lens_handoff_dual_sources_one_shot_and_immutability() {
        let dir = temp_dir("dual");
        let svc = LensHandoffService::new(dir.clone()).unwrap();

        // Source 1: AutoUI text
        svc.register_surface(RegisterSurfaceRequest {
            caller: "auto-os-config".into(),
            principal: "alice".into(),
            surface_id: "cfg-1".into(),
            source_kind: HandoffSourceKind::AutouiText,
            source_app: "auto-os-config".into(),
            focused: true,
        })
        .unwrap();
        let h_ui = svc
            .create_handoff(CreateHandoffRequest {
                caller: "auto-os-config".into(),
                principal: "alice".into(),
                surface_id: "cfg-1".into(),
                receiver_app: LENS_RECEIVER_APP.into(),
                selected_text: "Only selected label".into(),
                source_title: "Settings".into(),
                source_locator_available: false,
                source_locator: None,
                in_private: false,
                protected_field: false,
                prior_window_history_requested: false,
                ttl_ms: 15_000,
                now_ms_override: Some(10_000),
            })
            .unwrap();
        let s_ui = svc
            .redeem_handoff(RedeemHandoffRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                handoff_id: h_ui.handoff_id.clone(),
                now_ms_override: Some(10_100),
            })
            .unwrap();
        assert_eq!(s_ui.source_kind, HandoffSourceKind::AutouiText);
        assert_eq!(s_ui.selected_text, "Only selected label");
        assert!(!s_ui.reads_prior_window_history);
        assert!(!s_ui.source_locator_available);
        assert!(s_ui.source_locator.is_none());

        // Second redeem -> already_redeemed
        assert!(matches!(
            svc.redeem_handoff(RedeemHandoffRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                handoff_id: h_ui.handoff_id.clone(),
                now_ms_override: Some(10_200),
            }),
            Err(HandoffError::AlreadyRedeemed { .. })
        ));

        // Source 2: AutoScape web
        svc.register_surface(RegisterSurfaceRequest {
            caller: "auto-scape".into(),
            principal: "alice".into(),
            surface_id: "tab-1".into(),
            source_kind: HandoffSourceKind::AutoscapeWeb,
            source_app: "auto-scape".into(),
            focused: true,
        })
        .unwrap();
        let h_web = svc
            .create_handoff(CreateHandoffRequest {
                caller: "auto-scape".into(),
                principal: "alice".into(),
                surface_id: "tab-1".into(),
                receiver_app: LENS_RECEIVER_APP.into(),
                selected_text: "# Doc\n[Guide](https://docs.local/g)".into(),
                source_title: "Web Page".into(),
                source_locator_available: true,
                source_locator: Some("https://docs.local/page#section".into()),
                in_private: false,
                protected_field: false,
                prior_window_history_requested: false,
                ttl_ms: 15_000,
                now_ms_override: Some(11_000),
            })
            .unwrap();
        let s_web = svc
            .redeem_handoff(RedeemHandoffRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                handoff_id: h_web.handoff_id,
                now_ms_override: Some(11_500),
            })
            .unwrap();
        assert_eq!(s_web.source_kind, HandoffSourceKind::AutoscapeWeb);
        assert!(!s_web.structured_preview.capabilities.live_ocr);
        assert_eq!(s_web.structured_preview.links.len(), 1);

        // Destroying & refreshing web surface leaves s_web immutable.
        svc.notify_source_event(SourceEventRequest {
            caller: "auto-scape".into(),
            principal: "alice".into(),
            surface_id: "tab-1".into(),
            event: SourceEventKind::DestroySource,
            next_active_surface_id: None,
        })
        .unwrap();
        let after = svc
            .inspect_snapshot(LENS_RECEIVER_APP, "alice", &s_web.snapshot_id)
            .unwrap();
        assert_eq!(after.selected_text, s_web.selected_text);
        assert_eq!(after.selection_sha256, s_web.selection_sha256);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_lens_handoff_negative_matrix_and_source_invalidation() {
        let dir = temp_dir("neg");
        let svc = LensHandoffService::new(dir.clone()).unwrap();
        svc.register_surface(RegisterSurfaceRequest {
            caller: "auto-scape".into(),
            principal: "alice".into(),
            surface_id: "tab-neg".into(),
            source_kind: HandoffSourceKind::AutoscapeWeb,
            source_app: "auto-scape".into(),
            focused: true,
        })
        .unwrap();

        // Empty selection, prior history, in_private, protected field, sensitive URL
        assert!(matches!(
            svc.create_handoff(CreateHandoffRequest {
                caller: "auto-scape".into(),
                principal: "alice".into(),
                surface_id: "tab-neg".into(),
                receiver_app: LENS_RECEIVER_APP.into(),
                selected_text: "   \t\n ".into(),
                source_title: "t".into(),
                source_locator_available: false,
                source_locator: None,
                in_private: false,
                protected_field: false,
                prior_window_history_requested: false,
                ttl_ms: 5_000,
                now_ms_override: Some(1_000),
            }),
            Err(HandoffError::EmptySelection)
        ));
        assert!(matches!(
            svc.create_handoff(CreateHandoffRequest {
                caller: "auto-scape".into(),
                principal: "alice".into(),
                surface_id: "tab-neg".into(),
                receiver_app: LENS_RECEIVER_APP.into(),
                selected_text: "ok".into(),
                source_title: "t".into(),
                source_locator_available: false,
                source_locator: None,
                in_private: false,
                protected_field: false,
                prior_window_history_requested: true,
                ttl_ms: 5_000,
                now_ms_override: Some(1_000),
            }),
            Err(HandoffError::HistoryAccessForbidden)
        ));
        assert!(matches!(
            svc.create_handoff(CreateHandoffRequest {
                caller: "auto-scape".into(),
                principal: "alice".into(),
                surface_id: "tab-neg".into(),
                receiver_app: LENS_RECEIVER_APP.into(),
                selected_text: "pw".into(),
                source_title: "t".into(),
                source_locator_available: false,
                source_locator: None,
                in_private: false,
                protected_field: true,
                prior_window_history_requested: false,
                ttl_ms: 5_000,
                now_ms_override: Some(1_000),
            }),
            Err(HandoffError::PrivacyRefused { ref reason }) if reason == "protected_password_field"
        ));
        assert!(matches!(
            svc.create_handoff(CreateHandoffRequest {
                caller: "auto-scape".into(),
                principal: "alice".into(),
                surface_id: "tab-neg".into(),
                receiver_app: LENS_RECEIVER_APP.into(),
                selected_text: "bank".into(),
                source_title: "t".into(),
                source_locator_available: true,
                source_locator: Some("https://mybank.local/login".into()),
                in_private: false,
                protected_field: false,
                prior_window_history_requested: false,
                ttl_ms: 5_000,
                now_ms_override: Some(1_000),
            }),
            Err(HandoffError::PrivacyRefused { ref reason }) if reason == "sensitive_url"
        ));

        // Clock regression, cross-principal, wrong receiver, expiry
        let h = svc
            .create_handoff(CreateHandoffRequest {
                caller: "auto-scape".into(),
                principal: "alice".into(),
                surface_id: "tab-neg".into(),
                receiver_app: LENS_RECEIVER_APP.into(),
                selected_text: "valid text".into(),
                source_title: "Doc".into(),
                source_locator_available: false,
                source_locator: None,
                in_private: false,
                protected_field: false,
                prior_window_history_requested: false,
                ttl_ms: 5_000,
                now_ms_override: Some(10_000),
            })
            .unwrap();
        assert!(matches!(
            svc.redeem_handoff(RedeemHandoffRequest {
                caller: "017-chat".into(),
                principal: "alice".into(),
                handoff_id: h.handoff_id.clone(),
                now_ms_override: Some(10_500),
            }),
            Err(HandoffError::WrongReceiver { .. })
        ));
        assert!(matches!(
            svc.redeem_handoff(RedeemHandoffRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "bob".into(),
                handoff_id: h.handoff_id.clone(),
                now_ms_override: Some(10_500),
            }),
            Err(HandoffError::CrossPrincipalDenied { .. })
        ));
        assert!(matches!(
            svc.redeem_handoff(RedeemHandoffRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                handoff_id: h.handoff_id.clone(),
                now_ms_override: Some(9_999),
            }),
            Err(HandoffError::ClockRegressed { .. })
        ));
        assert!(matches!(
            svc.redeem_handoff(RedeemHandoffRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                handoff_id: h.handoff_id.clone(),
                now_ms_override: Some(15_001),
            }),
            Err(HandoffError::HandoffExpired { .. })
        ));

        // Revision bump invalidates pending handoff
        let h_rev = svc
            .create_handoff(CreateHandoffRequest {
                caller: "auto-scape".into(),
                principal: "alice".into(),
                surface_id: "tab-neg".into(),
                receiver_app: LENS_RECEIVER_APP.into(),
                selected_text: "before refresh".into(),
                source_title: "Doc".into(),
                source_locator_available: false,
                source_locator: None,
                in_private: false,
                protected_field: false,
                prior_window_history_requested: false,
                ttl_ms: 5_000,
                now_ms_override: Some(20_000),
            })
            .unwrap();
        let (_, inv) = svc
            .notify_source_event(SourceEventRequest {
                caller: "auto-scape".into(),
                principal: "alice".into(),
                surface_id: "tab-neg".into(),
                event: SourceEventKind::BumpRevision,
                next_active_surface_id: None,
            })
            .unwrap();
        assert_eq!(inv, 1);
        assert!(matches!(
            svc.redeem_handoff(RedeemHandoffRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                handoff_id: h_rev.handoff_id,
                now_ms_override: Some(20_100),
            }),
            Err(HandoffError::SourceInvalidated { ref reason }) if reason == "revision_changed"
        ));

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_lens_handoff_notes_idempotency_and_corrupt_quarantine() {
        let dir = temp_dir("notes");
        let svc = LensHandoffService::new(dir.clone()).unwrap();
        svc.register_surface(RegisterSurfaceRequest {
            caller: "018-book-reader".into(),
            principal: "alice".into(),
            surface_id: "book-1".into(),
            source_kind: HandoffSourceKind::AutouiText,
            source_app: "018-book-reader".into(),
            focused: true,
        })
        .unwrap();
        let h = svc
            .create_handoff(CreateHandoffRequest {
                caller: "018-book-reader".into(),
                principal: "alice".into(),
                surface_id: "book-1".into(),
                receiver_app: LENS_RECEIVER_APP.into(),
                selected_text: "SECRET_EXCERPT_TEXT".into(),
                source_title: "SECRET_BOOK_TITLE".into(),
                source_locator_available: false,
                source_locator: None,
                in_private: false,
                protected_field: false,
                prior_window_history_requested: false,
                ttl_ms: 10_000,
                now_ms_override: Some(1_000),
            })
            .unwrap();
        let snap = svc
            .redeem_handoff(RedeemHandoffRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                handoff_id: h.handoff_id,
                now_ms_override: Some(1_100),
            })
            .unwrap();

        let r1 = svc
            .save_text_only_to_notes(SaveNotesTextRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                snapshot_id: snap.snapshot_id.clone(),
                request_id: "req-100".into(),
                user_note: "note A".into(),
            })
            .unwrap();
        assert!(!r1.deduplicated);
        assert_eq!(r1.record.attachments_count, 0);
        assert!(!r1.record.source_locator_available);
        assert!(r1.record.source_locator.is_none());

        // Same request_id + same payload -> deduplicated
        let r2 = svc
            .save_text_only_to_notes(SaveNotesTextRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                snapshot_id: snap.snapshot_id.clone(),
                request_id: "req-100".into(),
                user_note: "note A".into(),
            })
            .unwrap();
        assert!(r2.deduplicated);
        assert_eq!(r2.record.record_id, r1.record.record_id);

        // Same request_id + different payload -> mismatch
        assert!(matches!(
            svc.save_text_only_to_notes(SaveNotesTextRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                snapshot_id: snap.snapshot_id,
                request_id: "req-100".into(),
                user_note: "note B".into(),
            }),
            Err(HandoffError::IdempotencyPayloadMismatch { .. })
        ));

        // Reopen verifies 1 record, 0 attachments, principal isolation
        let (alice_recs, _) = svc.reopen_notes_records("015-notes", "alice").unwrap();
        assert_eq!(alice_recs.len(), 1);
        let (bob_recs, _) = svc.reopen_notes_records("015-notes", "bob").unwrap();
        assert!(bob_recs.is_empty());

        // Content-free audit check
        let (events, _) = svc.audit_tail(50).unwrap();
        let audit_json = serde_json::to_string(&events).unwrap();
        assert!(!audit_json.contains("SECRET_EXCERPT_TEXT"));
        assert!(!audit_json.contains("SECRET_BOOK_TITLE"));

        // Tamper idempotency bijection -> quarantined
        let state_path = dir.join("acs-lens-handoff-state.json");
        let mut raw: serde_json::Value =
            serde_json::from_slice(&fs::read(&state_path).unwrap()).unwrap();
        raw["idempotency_index"] = serde_json::json!({});
        fs::write(&state_path, serde_json::to_vec(&raw).unwrap()).unwrap();
        let (after_recs, quarantined) = svc.reopen_notes_records("015-notes", "alice").unwrap();
        assert!(quarantined);
        assert!(after_recs.is_empty());
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_lens_handoff_review_hardening_focus_bijection_hijack_locator_and_audit() {
        let dir = temp_dir("hardening");
        let svc = LensHandoffService::new(dir.clone()).unwrap();

        // P0-1: Re-registering focused surface with focused=false must NOT corrupt state.
        svc.register_surface(RegisterSurfaceRequest {
            caller: "auto-os-config".into(),
            principal: "alice".into(),
            surface_id: "token-panel".into(),
            source_kind: HandoffSourceKind::AutouiText,
            source_app: "auto-os-config".into(),
            focused: true,
        })
        .unwrap();
        let h1 = svc
            .create_handoff(CreateHandoffRequest {
                caller: "auto-os-config".into(),
                principal: "alice".into(),
                surface_id: "token-panel".into(),
                receiver_app: LENS_RECEIVER_APP.into(),
                selected_text: "Token panel label".into(),
                source_title: String::new(),
                source_locator_available: false,
                source_locator: None,
                in_private: false,
                protected_field: false,
                prior_window_history_requested: false,
                ttl_ms: 10_000,
                now_ms_override: Some(1_000),
            })
            .unwrap();
        let snap1 = svc
            .redeem_handoff(RedeemHandoffRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                handoff_id: h1.handoff_id,
                now_ms_override: Some(1_100),
            })
            .unwrap();
        // P1-3: No synthetic autoui:// URL and no false-positive sensitive_url from surface_id.
        assert_eq!(snap1.structured_preview.url, "");
        assert!(!snap1.structured_preview.privacy.sensitive_url);
        assert!(snap1.structured_preview.privacy.persistence_allowed);

        svc.save_text_only_to_notes(SaveNotesTextRequest {
            caller: LENS_RECEIVER_APP.into(),
            principal: "alice".into(),
            snapshot_id: snap1.snapshot_id,
            request_id: "keep-note-1".into(),
            user_note: "must survive".into(),
        })
        .unwrap();

        // Unfocus via register_surface(focused=false) -> saved note must survive unquarantined!
        svc.register_surface(RegisterSurfaceRequest {
            caller: "auto-os-config".into(),
            principal: "alice".into(),
            surface_id: "token-panel".into(),
            source_kind: HandoffSourceKind::AutouiText,
            source_app: "auto-os-config".into(),
            focused: false,
        })
        .unwrap();
        let (recs, q) = svc.reopen_notes_records("015-notes", "alice").unwrap();
        assert!(!q, "register_surface(focused=false) must not corrupt state");
        assert_eq!(recs.len(), 1);

        // P0-2: SwitchWindow with next_active_surface_id == surface_id rejected.
        svc.register_surface(RegisterSurfaceRequest {
            caller: "auto-os-config".into(),
            principal: "alice".into(),
            surface_id: "token-panel".into(),
            source_kind: HandoffSourceKind::AutouiText,
            source_app: "auto-os-config".into(),
            focused: true,
        })
        .unwrap();
        assert!(matches!(
            svc.notify_source_event(SourceEventRequest {
                caller: "desktop-host".into(),
                principal: "alice".into(),
                surface_id: "token-panel".into(),
                event: SourceEventKind::SwitchWindow,
                next_active_surface_id: Some("token-panel".into()),
            }),
            Err(HandoffError::InvalidInput { .. })
        ));

        // P1-2: Cross-app surface hijack rejected.
        assert!(matches!(
            svc.register_surface(RegisterSurfaceRequest {
                caller: "auto-scape".into(),
                principal: "alice".into(),
                surface_id: "token-panel".into(),
                source_kind: HandoffSourceKind::AutoscapeWeb,
                source_app: "auto-scape".into(),
                focused: true,
            }),
            Err(HandoffError::UnauthorizedSource { .. })
        ));

        // P1-1: SwitchWindow from unfocused s2 -> s3 MUST unfocus active token-panel and invalidate its pending handoff.
        svc.register_surface(RegisterSurfaceRequest {
            caller: "auto-scape".into(),
            principal: "alice".into(),
            surface_id: "s2".into(),
            source_kind: HandoffSourceKind::AutoscapeWeb,
            source_app: "auto-scape".into(),
            focused: false,
        })
        .unwrap();
        svc.register_surface(RegisterSurfaceRequest {
            caller: "auto-scape".into(),
            principal: "alice".into(),
            surface_id: "s3".into(),
            source_kind: HandoffSourceKind::AutoscapeWeb,
            source_app: "auto-scape".into(),
            focused: false,
        })
        .unwrap();
        let h_pend = svc
            .create_handoff(CreateHandoffRequest {
                caller: "auto-os-config".into(),
                principal: "alice".into(),
                surface_id: "token-panel".into(),
                receiver_app: LENS_RECEIVER_APP.into(),
                selected_text: "pending".into(),
                source_title: "t".into(),
                source_locator_available: false,
                source_locator: None,
                in_private: false,
                protected_field: false,
                prior_window_history_requested: false,
                ttl_ms: 10_000,
                now_ms_override: Some(2_000),
            })
            .unwrap();
        let (_, inv) = svc
            .notify_source_event(SourceEventRequest {
                caller: "desktop-host".into(),
                principal: "alice".into(),
                surface_id: "s2".into(),
                event: SourceEventKind::SwitchWindow,
                next_active_surface_id: Some("s3".into()),
            })
            .unwrap();
        assert_eq!(inv, 1);
        assert!(matches!(
            svc.redeem_handoff(RedeemHandoffRequest {
                caller: LENS_RECEIVER_APP.into(),
                principal: "alice".into(),
                handoff_id: h_pend.handoff_id,
                now_ms_override: Some(2_100),
            }),
            Err(HandoffError::SourceInvalidated { ref reason }) if reason == "window_switched"
        ));

        // P2-1: Tampered audit outcome must be quarantined.
        let state_path = dir.join("acs-lens-handoff-state.json");
        let mut raw: serde_json::Value =
            serde_json::from_slice(&fs::read(&state_path).unwrap()).unwrap();
        raw["audit"][0]["outcome"] = serde_json::json!("FORGED_SECRET_OUTCOME");
        fs::write(&state_path, serde_json::to_vec(&raw).unwrap()).unwrap();
        let (_, q_audit) = svc.audit_tail(10).unwrap();
        assert!(q_audit, "forged audit outcome must trigger quarantine");

        let _ = fs::remove_dir_all(&dir);
    }
}
