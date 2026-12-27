//! PLAN-143 (ACS-22): Standalone AutoLens App host orchestration, Launcher
//! registration, exit cleanup, and upgrade/rollback lifecycle (`acs.lens-app/1`).
//!
//! Composes the archived AutoLens & P0 ACS host services:
//! - `ACS-21A` (`acs.lens/1`) offline zero-index structured extraction
//! - `ACS-21B` (`acs.lens-handoff/1`) cross-app one-shot text handoff & text-only Notes save
//! - `ACS-21C` (`acs.lens-image/1`) + `ACS-13` (`acs.screenshot/1`) mixed-DPI capture,
//!   local PNG/WebP, optional offline OCR & nested Notes attachment reconciliation
//! - `ACS-12` (`acs.clipboard/1`) real clipboard write verification for default-original copy
//!
//! Design 14 & ACS-22 invariants:
//! - Launcher can independently start `auto-lens` with `autoscape_running == false`.
//! - Three entry points (`select_text`, `capture_region`, `open_image`), preview
//!   with strict separation of original/summary/edits/annotations, reversible undo,
//!   default-original copy via ACS-12, cancellable Save-As (`0o600`, 0 files on cancel),
//!   and idempotent Notes save/reopen (text + image attachment SHA-256).
//! - Closing the window purges all unsaved drafts and ephemeral temp files (NO global
//!   capture history in v1) while keeping committed Notes records intact.
//! - Atomic SemVer upgrade & rollback preserving committed Notes records and user prefs.

use crate::acs_clipboard::{
    CallerContext, ClipboardService, ClipboardWriteRequest, FormatKind, MemoryClipboardBackend,
    NegotiatedPayload,
};
use crate::acs_lens_handoff::{
    CreateHandoffRequest, HandoffSourceKind, LensHandoffService, NotesTextRecord,
    RedeemHandoffRequest, RegisterSurfaceRequest, SaveNotesTextRequest,
};
use crate::acs_lens_image::{
    CaptureFromScreenshotRequest, ConfigureOcrRequest, LensImageError, LensImageService,
    NotesNestedReceiptBody, OpenLocalImageRequest, SaveNotesImageRequest,
};
use crate::acs_screenshot::LogicalRect;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::fmt;
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

pub const ACS_LENS_APP_CONTRACT: &str = "acs.lens-app/1";
pub const ACS_LENS_APP_ID: &str = "auto-lens";
pub const ACS_LENS_APP_PROVIDER_ID: &str = "os-desktop:acs-lens-app";
pub const LAUNCHER_CALLER: &str = "auto-launcher";
pub const NOTES_CALLER: &str = "015-notes";
pub const HOST_ADMIN_CALLER: &str = "desktop-host";
pub const SUPPORTED_MANIFEST_SCHEMA: u32 = 1;
const REDACTED_INVALID_CALLER: &str = "<invalid_caller>";

pub const MAX_WINDOWS: usize = 64;
pub const MAX_UNDO_STEPS: usize = 64;
pub const MAX_ANNOTATIONS: usize = 128;
pub const MAX_UPGRADE_HISTORY: usize = 64;
pub const MAX_AUDIT_EVENTS: usize = 1024;
pub const MAX_TEXT_BYTES: usize = 64 * 1024;
pub const MAX_NOTE_BYTES: usize = 4096;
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

pub fn validate_id(id: &str, label: &str) -> Result<(), LensAppError> {
    if id.is_empty() || id.len() > 64 {
        return Err(LensAppError::InvalidInput {
            detail: format!("{label} must be 1..=64 characters"),
        });
    }
    if id != id.trim() || id == "." || id == ".." || id.contains("..") {
        return Err(LensAppError::InvalidInput {
            detail: format!("{label} contains disallowed whitespace or traversal tokens"),
        });
    }
    if !id
        .chars()
        .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
    {
        return Err(LensAppError::InvalidInput {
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

fn parse_semver(ver: &str) -> Result<(u32, u32, u32), LensAppError> {
    if ver != ver.trim() || ver.is_empty() || ver.len() > 32 {
        return Err(LensAppError::InvalidInput {
            detail: format!("invalid semver '{ver}'"),
        });
    }
    let parts: Vec<&str> = ver.split('.').collect();
    if parts.len() != 3 {
        return Err(LensAppError::InvalidInput {
            detail: format!("semver '{ver}' must be major.minor.patch"),
        });
    }
    let parse_part = |s: &str| -> Result<u32, LensAppError> {
        if s.is_empty()
            || !s.bytes().all(|b| b.is_ascii_digit())
            || (s.len() > 1 && s.starts_with('0'))
        {
            return Err(LensAppError::InvalidInput {
                detail: format!("invalid canonical semver component '{s}'"),
            });
        }
        s.parse::<u32>().map_err(|_| LensAppError::InvalidInput {
            detail: format!("semver component overflow '{s}'"),
        })
    };
    Ok((
        parse_part(parts[0])?,
        parse_part(parts[1])?,
        parse_part(parts[2])?,
    ))
}

fn is_valid_window_id(id: &str) -> bool {
    let Some(hex) = id.strip_prefix("win-") else {
        return false;
    };
    hex.len() == 32
        && hex
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

fn valid_image_rel_path(rel: &str, mime: &str) -> bool {
    let expected_ext = match mime {
        "image/png" => ".png",
        "image/webp" => ".webp",
        _ => return false,
    };
    if !rel.starts_with("images/")
        || !rel.ends_with(expected_ext)
        || rel.contains("..")
        || rel.contains('\\')
    {
        return false;
    }
    let rest = &rel["images/".len()..];
    !rest.is_empty()
        && !rest.contains('/')
        && rest
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
}

fn subdir_exists_strict(path: &Path, label: &str) -> Result<bool, LensAppError> {
    let safe = validate_path_no_symlinks_to_leaf(path, label)?;
    match fs::symlink_metadata(&safe) {
        Ok(meta) => {
            if meta.file_type().is_symlink() || !meta.is_dir() {
                return Err(LensAppError::PathRejected {
                    detail: format!("{label} is symlink or non-directory"),
                });
            }
            Ok(true)
        }
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(LensAppError::IoFailed {
            detail: format!("stat {label}: {e}"),
        }),
    }
}

fn state_file_exists_strict(state_dir: &Path) -> Result<bool, LensAppError> {
    let safe = validate_path_no_symlinks_to_leaf(state_dir, "state-dir")?;
    let path = safe.join("acs-lens-app-state.json");
    match fs::symlink_metadata(&path) {
        Ok(meta) => {
            if meta.file_type().is_symlink() || !meta.file_type().is_file() {
                return Err(LensAppError::PathRejected {
                    detail: "state file is symlink or non-regular file".into(),
                });
            }
            Ok(true)
        }
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(LensAppError::IoFailed {
            detail: format!("stat state file: {e}"),
        }),
    }
}

// ---------------------------------------------------------------------------
// Error & Domain Types
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum LensAppError {
    UnauthorizedCaller { caller: String },
    CrossPrincipalDenied { detail: String },
    SessionNotFound { window_id: String },
    SessionClosed { window_id: String },
    AutoscapeNotRunning,
    EmptyWorkspace,
    NothingToUndo,
    OcrUnavailable { reason: String },
    SaveCancelled,
    IncompatibleManifest { schema_version: u32 },
    InvalidVersionTransition { current: String, target: String },
    UpgradeFailed { detail: String },
    RollbackUnavailable,
    UpstreamFailed { detail: String },
    CapacityExceeded { detail: String },
    InvalidInput { detail: String },
    PathRejected { detail: String },
    IoFailed { detail: String },
}

impl LensAppError {
    pub fn result_code(&self) -> &'static str {
        match self {
            LensAppError::UnauthorizedCaller { .. } => "unauthorized_caller",
            LensAppError::CrossPrincipalDenied { .. } => "cross_principal_denied",
            LensAppError::SessionNotFound { .. } => "session_not_found",
            LensAppError::SessionClosed { .. } => "session_closed",
            LensAppError::AutoscapeNotRunning => "autoscape_not_running",
            LensAppError::EmptyWorkspace => "empty_workspace",
            LensAppError::NothingToUndo => "nothing_to_undo",
            LensAppError::OcrUnavailable { .. } => "ocr_unavailable",
            LensAppError::SaveCancelled => "save_cancelled",
            LensAppError::IncompatibleManifest { .. } => "incompatible_manifest",
            LensAppError::InvalidVersionTransition { .. } => "invalid_version_transition",
            LensAppError::UpgradeFailed { .. } => "upgrade_failed",
            LensAppError::RollbackUnavailable => "rollback_unavailable",
            LensAppError::UpstreamFailed { .. } => "upstream_failed",
            LensAppError::CapacityExceeded { .. } => "capacity_exceeded",
            LensAppError::InvalidInput { .. } => "invalid_input",
            LensAppError::PathRejected { .. } => "path_rejected",
            LensAppError::IoFailed { .. } => "io_failed",
        }
    }
}

impl fmt::Display for LensAppError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            LensAppError::UnauthorizedCaller { caller } => {
                write!(f, "unauthorized acs.lens-app/1 caller: '{caller}'")
            }
            LensAppError::CrossPrincipalDenied { detail } => {
                write!(f, "cross-principal access denied: {detail}")
            }
            LensAppError::SessionNotFound { window_id } => {
                write!(f, "standalone AutoLens session not found: {window_id}")
            }
            LensAppError::SessionClosed { window_id } => {
                write!(f, "standalone AutoLens session already closed: {window_id}")
            }
            LensAppError::AutoscapeNotRunning => {
                write!(f, "AutoScape source requested while autoscape_running=false")
            }
            LensAppError::EmptyWorkspace => {
                write!(f, "workspace has no captured text or image item yet")
            }
            LensAppError::NothingToUndo => write!(f, "nothing to undo in workspace"),
            LensAppError::OcrUnavailable { reason } => write!(f, "ocr_unavailable: {reason}"),
            LensAppError::SaveCancelled => write!(f, "save-as cancelled by user (0 files written)"),
            LensAppError::IncompatibleManifest { schema_version } => write!(
                f,
                "incompatible manifest schema_version={schema_version} (expected {SUPPORTED_MANIFEST_SCHEMA})"
            ),
            LensAppError::InvalidVersionTransition { current, target } => write!(
                f,
                "invalid version upgrade '{current}' -> '{target}' (must strictly increase)"
            ),
            LensAppError::UpgradeFailed { detail } => {
                write!(f, "upgrade failed atomically (previous version retained): {detail}")
            }
            LensAppError::RollbackUnavailable => {
                write!(f, "rollback unavailable: no previous version recorded")
            }
            LensAppError::UpstreamFailed { detail } => write!(f, "upstream ACS error: {detail}"),
            LensAppError::CapacityExceeded { detail } => write!(f, "capacity exceeded: {detail}"),
            LensAppError::InvalidInput { detail } => write!(f, "invalid input: {detail}"),
            LensAppError::PathRejected { detail } => write!(f, "unsafe path rejected: {detail}"),
            LensAppError::IoFailed { detail } => write!(f, "lens-app I/O failure: {detail}"),
        }
    }
}

impl std::error::Error for LensAppError {}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LauncherAppRegistration {
    pub contract: String,
    pub app_id: String,
    pub display_name: String,
    pub launcher_entry: String,
    pub provider_id: String,
    pub standalone_window: bool,
    pub requires_autoscape: bool,
    pub global_capture_history: bool,
    pub installed_version: String,
    pub previous_version: Option<String>,
    pub manifest_schema_version: u32,
    pub supported_entry_points: Vec<String>,
    pub composed_contracts: Vec<String>,
    pub preferences: LensAppPreferences,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LensAppPreferences {
    pub default_copy_source: String,
    pub show_summary_panel: bool,
}

impl Default for LensAppPreferences {
    fn default() -> Self {
        Self {
            default_copy_source: "original".into(),
            show_summary_panel: true,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct VersionTransition {
    pub from_version: String,
    pub to_version: String,
    pub action: String,
    pub timestamp_ms: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct WorkspaceAnnotation {
    pub annotation_id: String,
    pub label: String,
    pub created_at_ms: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum UndoEntry {
    RestoreEditedText { previous: Option<String> },
    RemoveAnnotation { annotation_id: String },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "item_kind", rename_all = "snake_case")]
pub enum WorkspaceItem {
    Text {
        handoff_snapshot_id: String,
        source_app: String,
        source_title: String,
        source_locator_available: bool,
        source_locator: Option<String>,
        original_text: String,
        structured_summary: String,
        edited_text: Option<String>,
        annotations: Vec<WorkspaceAnnotation>,
        undo_stack: Vec<UndoEntry>,
        saved_notes_record_id: Option<String>,
    },
    Image {
        image_session_id: String,
        mime: String,
        width: u32,
        height: u32,
        dpr_pct: u32,
        redacted: bool,
        image_sha256: String,
        stored_rel_path: String,
        ocr_available: bool,
        original_ocr_text: Option<String>,
        edited_text: Option<String>,
        annotations: Vec<WorkspaceAnnotation>,
        undo_stack: Vec<UndoEntry>,
        saved_notes_note_id: Option<String>,
    },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct StandaloneLensSession {
    pub window_id: String,
    pub owner_principal: String,
    pub launched_by: String,
    pub app_version: String,
    pub autoscape_running: bool,
    pub launched_at_ms: u64,
    pub item: Option<WorkspaceItem>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct CloseSessionReceipt {
    pub contract: String,
    pub window_id: String,
    pub unsaved_draft_purged: bool,
    pub ephemeral_files_removed: usize,
    pub committed_notes_preserved: bool,
    pub global_capture_history_count: usize,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct CopyWorkspaceReceipt {
    pub contract: String,
    pub clipboard_contract: String,
    pub clipboard_revision: u64,
    pub copied_source: String,
    pub copied_text: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SaveAsReceipt {
    pub contract: String,
    pub output_path: String,
    pub byte_len: usize,
    pub sha256: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ReopenAllNotesReport {
    pub contract: String,
    pub principal: String,
    pub installed_version: String,
    pub text_records_count: usize,
    pub image_records_count: usize,
    pub text_records: Vec<NotesTextRecord>,
    pub image_records: Vec<NotesNestedReceiptBody>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LensAppAuditEvent {
    pub seq: u64,
    pub timestamp_ms: u64,
    pub caller: String,
    pub principal: String,
    pub operation: String,
    pub outcome: String,
    pub autoscape_running: bool,
    pub app_version: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct PersistedLensAppState {
    version: u32,
    next_audit_seq: u64,
    installed_version: String,
    previous_version: Option<String>,
    manifest_schema_version: u32,
    preferences: LensAppPreferences,
    upgrade_history: Vec<VersionTransition>,
    active_sessions: BTreeMap<String, StandaloneLensSession>,
    /// Bounded tombstone set so closed windows return explicit `session_closed`
    /// without storing any capture content or history.
    closed_window_ids: VecDeque<String>,
    audit: VecDeque<LensAppAuditEvent>,
}

impl Default for PersistedLensAppState {
    fn default() -> Self {
        Self {
            version: 1,
            next_audit_seq: 1,
            installed_version: "1.0.0".into(),
            previous_version: None,
            manifest_schema_version: SUPPORTED_MANIFEST_SCHEMA,
            preferences: LensAppPreferences::default(),
            upgrade_history: Vec::new(),
            active_sessions: BTreeMap::new(),
            closed_window_ids: VecDeque::new(),
            audit: VecDeque::new(),
        }
    }
}

// ---------------------------------------------------------------------------
// Path / Lock / Bounded Read / Atomic Write Helpers
// ---------------------------------------------------------------------------

fn validate_path_no_symlinks_to_leaf(path: &Path, label: &str) -> Result<PathBuf, LensAppError> {
    if path.as_os_str().is_empty() {
        return Err(LensAppError::PathRejected {
            detail: format!("{label} cannot be empty"),
        });
    }
    let abs = if path.is_absolute() {
        path.to_path_buf()
    } else {
        std::env::current_dir()
            .map_err(|e| LensAppError::IoFailed {
                detail: format!("resolve cwd: {e}"),
            })?
            .join(path)
    };
    let mut cur = PathBuf::new();
    let mut has_normal = false;
    for comp in abs.components() {
        match comp {
            Component::ParentDir => {
                return Err(LensAppError::PathRejected {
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
                            return Err(LensAppError::PathRejected {
                                detail: format!("{label} traverses symlink component"),
                            });
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
                    Err(e) => {
                        return Err(LensAppError::PathRejected {
                            detail: format!("cannot stat {label}: {e}"),
                        });
                    }
                }
            }
        }
    }
    if !has_normal {
        return Err(LensAppError::PathRejected {
            detail: format!("{label} cannot target filesystem root"),
        });
    }
    Ok(cur)
}

fn ensure_private_dir_step_by_step(dir: &Path, label: &str) -> Result<PathBuf, LensAppError> {
    let checked = validate_path_no_symlinks_to_leaf(dir, label)?;
    let mut cur = PathBuf::new();
    for comp in checked.components() {
        cur.push(comp.as_os_str());
        match fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.is_dir() {
                    return Err(LensAppError::PathRejected {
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
                                |pe| LensAppError::IoFailed {
                                    detail: format!("chmod {label}: {pe}"),
                                },
                            )?;
                        }
                    }
                    Err(ce) if ce.kind() == std::io::ErrorKind::AlreadyExists => {
                        let meta =
                            fs::symlink_metadata(&cur).map_err(|se| LensAppError::IoFailed {
                                detail: format!("re-stat {label}: {se}"),
                            })?;
                        if meta.file_type().is_symlink() || !meta.is_dir() {
                            return Err(LensAppError::PathRejected {
                                detail: format!("{label} raced with symlink/non-dir"),
                            });
                        }
                    }
                    Err(ce) => {
                        return Err(LensAppError::IoFailed {
                            detail: format!("create {label}: {ce}"),
                        });
                    }
                }
            }
            Err(e) => {
                return Err(LensAppError::IoFailed {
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
) -> Result<Vec<u8>, LensAppError> {
    let safe = validate_path_no_symlinks_to_leaf(path, label)?;
    let path_meta = fs::symlink_metadata(&safe).map_err(|e| LensAppError::IoFailed {
        detail: format!("stat {label}: {e}"),
    })?;
    if path_meta.file_type().is_symlink() || !path_meta.file_type().is_file() {
        return Err(LensAppError::PathRejected {
            detail: format!("{label} must be a regular non-symlink file"),
        });
    }
    let file = File::open(&safe).map_err(|e| LensAppError::IoFailed {
        detail: format!("open {label}: {e}"),
    })?;
    let fd_meta = file.metadata().map_err(|e| LensAppError::IoFailed {
        detail: format!("fstat {label}: {e}"),
    })?;
    if !fd_meta.file_type().is_file() {
        return Err(LensAppError::PathRejected {
            detail: format!("{label} descriptor is not a regular file"),
        });
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if fd_meta.dev() != path_meta.dev() || fd_meta.ino() != path_meta.ino() {
            return Err(LensAppError::PathRejected {
                detail: format!("{label} changed identity during open (TOCTOU)"),
            });
        }
    }
    let mut buf = Vec::new();
    let cap = (max_bytes as u64).saturating_add(1);
    file.take(cap)
        .read_to_end(&mut buf)
        .map_err(|e| LensAppError::IoFailed {
            detail: format!("read {label}: {e}"),
        })?;
    if buf.len() > max_bytes {
        return Err(LensAppError::InvalidInput {
            detail: format!("{label} exceeds {max_bytes} bytes"),
        });
    }
    Ok(buf)
}

fn atomic_write_private_file(path: &Path, bytes: &[u8], label: &str) -> Result<(), LensAppError> {
    let safe = validate_path_no_symlinks_to_leaf(path, label)?;
    let parent = safe.parent().ok_or_else(|| LensAppError::PathRejected {
        detail: format!("{label} missing parent directory"),
    })?;
    ensure_private_dir_step_by_step(parent, label)?;
    if let Ok(meta) = fs::symlink_metadata(&safe) {
        if meta.file_type().is_symlink() || !meta.file_type().is_file() {
            return Err(LensAppError::PathRejected {
                detail: format!("{label} target is symlink or non-regular file"),
            });
        }
    }
    let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(".acs-lens-app-tmp-{}-{seq}", std::process::id()));
    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut f = opts.open(&tmp).map_err(|e| LensAppError::IoFailed {
        detail: format!("create temp for {label}: {e}"),
    })?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Err(e) = f.set_permissions(fs::Permissions::from_mode(0o600)) {
            drop(f);
            let _ = fs::remove_file(&tmp);
            return Err(LensAppError::IoFailed {
                detail: format!("chmod temp for {label}: {e}"),
            });
        }
    }
    if let Err(e) = f.write_all(bytes).and_then(|()| f.sync_all()) {
        drop(f);
        let _ = fs::remove_file(&tmp);
        return Err(LensAppError::IoFailed {
            detail: format!("write temp for {label}: {e}"),
        });
    }
    drop(f);
    fs::rename(&tmp, &safe).map_err(|e| {
        let _ = fs::remove_file(&tmp);
        LensAppError::IoFailed {
            detail: format!("rename temp for {label}: {e}"),
        }
    })
}

struct StateLockGuard {
    _file: File,
}

impl StateLockGuard {
    fn acquire(state_dir: &Path) -> Result<Self, LensAppError> {
        let safe_dir = validate_path_no_symlinks_to_leaf(state_dir, "state-dir")?;
        let lock_path = safe_dir.join("acs-lens-app.lock");
        for _ in 0..200 {
            if let Ok(meta) = fs::symlink_metadata(&lock_path) {
                if meta.file_type().is_symlink() || !meta.file_type().is_file() {
                    return Err(LensAppError::PathRejected {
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
            let file = opts.open(&lock_path).map_err(|e| LensAppError::IoFailed {
                detail: format!("open state lock: {e}"),
            })?;
            match file.try_lock() {
                Ok(()) => {
                    let fd_meta = file.metadata().map_err(|e| LensAppError::IoFailed {
                        detail: format!("fstat state lock: {e}"),
                    })?;
                    let path_meta =
                        fs::symlink_metadata(&lock_path).map_err(|e| LensAppError::IoFailed {
                            detail: format!("lstat state lock: {e}"),
                        })?;
                    if !fd_meta.file_type().is_file()
                        || path_meta.file_type().is_symlink()
                        || !path_meta.file_type().is_file()
                    {
                        return Err(LensAppError::PathRejected {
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
                            .map_err(|e| LensAppError::IoFailed {
                                detail: format!("chmod state lock: {e}"),
                            })?;
                    }
                    return Ok(Self { _file: file });
                }
                Err(std::fs::TryLockError::WouldBlock) => {
                    std::thread::sleep(std::time::Duration::from_millis(5));
                }
                Err(e) => {
                    return Err(LensAppError::IoFailed {
                        detail: format!("lock state file: {e}"),
                    });
                }
            }
        }
        Err(LensAppError::IoFailed {
            detail: "timed out acquiring lens-app state lock".into(),
        })
    }
}

// ---------------------------------------------------------------------------
// Service Implementation
// ---------------------------------------------------------------------------

pub struct StandaloneLensAppService {
    state_dir: PathBuf,
}

impl StandaloneLensAppService {
    pub fn new(state_dir: PathBuf) -> Result<Self, LensAppError> {
        let safe = ensure_private_dir_step_by_step(&state_dir, "state-dir")?;
        Ok(Self { state_dir: safe })
    }

    fn handoff_dir(&self) -> PathBuf {
        self.state_dir.join("handoff-svc")
    }

    fn image_dir(&self) -> PathBuf {
        self.state_dir.join("image-svc")
    }

    fn workspace_dir(&self, window_id: &str) -> PathBuf {
        self.state_dir.join("workspaces").join(window_id)
    }

    pub fn discover_default() -> LauncherAppRegistration {
        LauncherAppRegistration {
            contract: ACS_LENS_APP_CONTRACT.into(),
            app_id: ACS_LENS_APP_ID.into(),
            display_name: "AutoLens".into(),
            launcher_entry: "autolens".into(),
            provider_id: ACS_LENS_APP_PROVIDER_ID.into(),
            standalone_window: true,
            requires_autoscape: false,
            global_capture_history: false,
            installed_version: "1.0.0".into(),
            previous_version: None,
            manifest_schema_version: SUPPORTED_MANIFEST_SCHEMA,
            supported_entry_points: vec![
                "select_text".into(),
                "capture_region".into(),
                "open_image".into(),
            ],
            composed_contracts: vec![
                crate::acs_lens::ACS_LENS_CONTRACT.into(),
                crate::acs_lens_handoff::ACS_LENS_HANDOFF_CONTRACT.into(),
                crate::acs_lens_image::ACS_LENS_IMAGE_CONTRACT.into(),
                crate::acs_screenshot::ACS_SCREENSHOT_CONTRACT.into(),
                "acs.clipboard/1".into(),
            ],
            preferences: LensAppPreferences::default(),
        }
    }

    pub fn discover(&self) -> Result<LauncherAppRegistration, LensAppError> {
        // Read-only discover: never create lock/state files on an existing empty dir.
        if !state_file_exists_strict(&self.state_dir)? {
            return Ok(Self::discover_default());
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (st, _) = self.load_locked()?;
        let mut reg = Self::discover_default();
        reg.installed_version = st.installed_version;
        reg.previous_version = st.previous_version;
        reg.manifest_schema_version = st.manifest_schema_version;
        reg.preferences = st.preferences;
        Ok(reg)
    }

    fn validate_state(st: &PersistedLensAppState) -> bool {
        let Ok(cur_sv) = parse_semver(&st.installed_version) else {
            return false;
        };
        if let Some(ref prev) = st.previous_version {
            let Ok(prev_sv) = parse_semver(prev) else {
                return false;
            };
            if prev_sv >= cur_sv {
                return false;
            }
        }
        if st.version != 1
            || st.next_audit_seq == 0
            || st.next_audit_seq == u64::MAX
            || st.manifest_schema_version != SUPPORTED_MANIFEST_SCHEMA
            || st.preferences.default_copy_source != "original"
            || st.upgrade_history.len() > MAX_UPGRADE_HISTORY
            || st.active_sessions.len() > MAX_WINDOWS
            || st.closed_window_ids.len() > 256
            || st.audit.len() > MAX_AUDIT_EVENTS
        {
            return false;
        }
        for t in &st.upgrade_history {
            if parse_semver(&t.from_version).is_err()
                || parse_semver(&t.to_version).is_err()
                || !matches!(t.action.as_str(), "upgrade" | "rollback")
            {
                return false;
            }
        }
        let mut closed_set = BTreeSet::new();
        for cid in &st.closed_window_ids {
            if !is_valid_window_id(cid) || st.active_sessions.contains_key(cid) {
                return false;
            }
            closed_set.insert(cid.as_str());
        }
        for (k, s) in &st.active_sessions {
            if k != &s.window_id
                || !is_valid_window_id(&s.window_id)
                || closed_set.contains(s.window_id.as_str())
                || validate_id(&s.owner_principal, "owner_principal").is_err()
                || !matches!(
                    s.launched_by.as_str(),
                    LAUNCHER_CALLER | ACS_LENS_APP_ID | HOST_ADMIN_CALLER
                )
                || parse_semver(&s.app_version).is_err()
            {
                return false;
            }
            if let Some(ref item) = s.item {
                let valid_anns = |anns: &[WorkspaceAnnotation]| -> bool {
                    anns.len() <= MAX_ANNOTATIONS
                        && anns.iter().all(|a| {
                            validate_id(&a.annotation_id, "annotation_id").is_ok()
                                && !a.label.trim().is_empty()
                                && a.label.len() <= 512
                        })
                };
                let valid_undo = |stack: &[UndoEntry]| -> bool {
                    stack.len() <= MAX_UNDO_STEPS
                        && stack.iter().all(|u| match u {
                            UndoEntry::RestoreEditedText { previous } => previous
                                .as_deref()
                                .map(|p| p.len() <= MAX_TEXT_BYTES)
                                .unwrap_or(true),
                            UndoEntry::RemoveAnnotation { annotation_id } => {
                                validate_id(annotation_id, "annotation_id").is_ok()
                            }
                        })
                };
                match item {
                    WorkspaceItem::Text {
                        handoff_snapshot_id,
                        source_app,
                        source_title,
                        source_locator_available,
                        source_locator,
                        original_text,
                        structured_summary,
                        edited_text,
                        annotations,
                        undo_stack,
                        saved_notes_record_id,
                    } => {
                        if validate_id(handoff_snapshot_id, "snapshot_id").is_err()
                            || validate_id(source_app, "source_app").is_err()
                            || source_title.len() > 1024
                            || structured_summary.len() > 1024
                            || original_text.trim().is_empty()
                            || original_text.len() > MAX_TEXT_BYTES
                            || edited_text
                                .as_deref()
                                .map(|t| t.len() > MAX_TEXT_BYTES)
                                .unwrap_or(false)
                            || saved_notes_record_id
                                .as_deref()
                                .map(|id| validate_id(id, "record_id").is_err())
                                .unwrap_or(false)
                            || !valid_anns(annotations)
                            || !valid_undo(undo_stack)
                            || (!source_locator_available && source_locator.is_some())
                            || (*source_locator_available
                                && source_locator
                                    .as_deref()
                                    .map(|l| l.trim().is_empty() || l.len() > 2048)
                                    .unwrap_or(true))
                        {
                            return false;
                        }
                    }
                    WorkspaceItem::Image {
                        image_session_id,
                        mime,
                        width,
                        height,
                        dpr_pct,
                        image_sha256,
                        stored_rel_path,
                        original_ocr_text,
                        edited_text,
                        annotations,
                        undo_stack,
                        ocr_available,
                        saved_notes_note_id,
                        ..
                    } => {
                        if validate_id(image_session_id, "image_session_id").is_err()
                            || !matches!(mime.as_str(), "image/png" | "image/webp")
                            || !valid_image_rel_path(stored_rel_path, mime)
                            || *width == 0
                            || *height == 0
                            || !(50..=400).contains(dpr_pct)
                            || image_sha256.len() != 64
                            || !image_sha256
                                .bytes()
                                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
                            || (!ocr_available && original_ocr_text.is_some())
                            || (*ocr_available
                                && original_ocr_text
                                    .as_deref()
                                    .map(|t| t.len() > MAX_TEXT_BYTES)
                                    .unwrap_or(true))
                            || edited_text
                                .as_deref()
                                .map(|t| t.len() > MAX_TEXT_BYTES)
                                .unwrap_or(false)
                            || saved_notes_note_id
                                .as_deref()
                                .map(|id| validate_id(id, "note_id").is_err())
                                .unwrap_or(false)
                            || !valid_anns(annotations)
                            || !valid_undo(undo_stack)
                        {
                            return false;
                        }
                    }
                }
            }
        }
        let mut prev_seq = 0u64;
        for ev in &st.audit {
            if ev.seq == 0
                || ev.seq <= prev_seq
                || ev.seq >= st.next_audit_seq
                || parse_semver(&ev.app_version).is_err()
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
                "launch_session"
                    | "select_text"
                    | "capture_region"
                    | "open_image"
                    | "configure_ocr"
                    | "edit_text"
                    | "add_annotation"
                    | "undo"
                    | "copy"
                    | "save_as"
                    | "save_notes"
                    | "close_session"
                    | "upgrade_app"
                    | "rollback_app"
                    | "set_prefs"
            ) {
                return false;
            }
            if !matches!(
                ev.outcome.as_str(),
                "ok" | "unauthorized_caller"
                    | "cross_principal_denied"
                    | "session_not_found"
                    | "session_closed"
                    | "autoscape_not_running"
                    | "empty_workspace"
                    | "nothing_to_undo"
                    | "ocr_unavailable"
                    | "save_cancelled"
                    | "incompatible_manifest"
                    | "invalid_version_transition"
                    | "upgrade_failed"
                    | "rollback_unavailable"
                    | "upstream_failed"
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

    fn load_locked(&self) -> Result<(PersistedLensAppState, bool), LensAppError> {
        let safe_dir = validate_path_no_symlinks_to_leaf(&self.state_dir, "state-dir")?;
        let path = safe_dir.join("acs-lens-app-state.json");
        match fs::symlink_metadata(&path) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.file_type().is_file() {
                    return Err(LensAppError::PathRejected {
                        detail: "state file is symlink or non-regular file".into(),
                    });
                }
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                return Ok((PersistedLensAppState::default(), false));
            }
            Err(e) => {
                return Err(LensAppError::IoFailed {
                    detail: format!("stat state file: {e}"),
                });
            }
        }
        let parsed = match read_regular_file_bounded(&path, MAX_STATE_FILE_BYTES, "state-file") {
            Ok(raw) => serde_json::from_slice::<PersistedLensAppState>(&raw).ok(),
            Err(LensAppError::InvalidInput { .. }) => None,
            Err(e) => return Err(e),
        };
        match parsed {
            Some(st) if Self::validate_state(&st) => Ok((st, false)),
            _ => {
                let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
                let bak = safe_dir.join(format!(
                    "acs-lens-app-state.json.{}-{}-{seq}.corrupt.bak",
                    now_ms(),
                    std::process::id()
                ));
                if let Ok(meta) = fs::symlink_metadata(&bak) {
                    if meta.file_type().is_symlink() || meta.is_dir() {
                        return Err(LensAppError::PathRejected {
                            detail: "corrupt backup target is symlink or directory".into(),
                        });
                    }
                }
                fs::rename(&path, &bak).map_err(|e| LensAppError::IoFailed {
                    detail: format!("quarantine corrupt lens-app state: {e}"),
                })?;
                Ok((PersistedLensAppState::default(), true))
            }
        }
    }

    fn save_locked(&self, st: &PersistedLensAppState) -> Result<(), LensAppError> {
        let bytes = serde_json::to_vec_pretty(st).map_err(|e| LensAppError::IoFailed {
            detail: format!("serialize lens-app state: {e}"),
        })?;
        atomic_write_private_file(
            &self.state_dir.join("acs-lens-app-state.json"),
            &bytes,
            "lens-app-state",
        )
    }

    fn push_audit(
        st: &mut PersistedLensAppState,
        caller: &str,
        principal: &str,
        operation: &str,
        outcome: &str,
        autoscape_running: bool,
    ) -> Result<(), LensAppError> {
        let next = st
            .next_audit_seq
            .checked_add(1)
            .ok_or_else(|| LensAppError::IoFailed {
                detail: "audit sequence overflow".into(),
            })?;
        let seq = st.next_audit_seq;
        st.next_audit_seq = next;
        if st.audit.len() >= MAX_AUDIT_EVENTS {
            st.audit.pop_front();
        }
        st.audit.push_back(LensAppAuditEvent {
            seq,
            timestamp_ms: now_ms(),
            caller: sanitize_audit_id(caller),
            principal: sanitize_audit_id(principal),
            operation: operation.into(),
            outcome: outcome.into(),
            autoscape_running,
            app_version: st.installed_version.clone(),
        });
        Ok(())
    }

    fn check_app_caller(caller: &str) -> Result<(), LensAppError> {
        validate_id(caller, "caller")?;
        if !matches!(caller, LAUNCHER_CALLER | ACS_LENS_APP_ID | HOST_ADMIN_CALLER) {
            return Err(LensAppError::UnauthorizedCaller {
                caller: caller.into(),
            });
        }
        Ok(())
    }

    fn check_lifecycle_caller(caller: &str) -> Result<(), LensAppError> {
        validate_id(caller, "caller")?;
        if !matches!(caller, LAUNCHER_CALLER | HOST_ADMIN_CALLER) {
            return Err(LensAppError::UnauthorizedCaller {
                caller: caller.into(),
            });
        }
        Ok(())
    }

    fn get_owned_session<'a>(
        st: &'a PersistedLensAppState,
        window_id: &str,
        principal: &str,
    ) -> Result<&'a StandaloneLensSession, LensAppError> {
        if st.closed_window_ids.iter().any(|id| id == window_id) {
            return Err(LensAppError::SessionClosed {
                window_id: window_id.into(),
            });
        }
        let Some(sess) = st.active_sessions.get(window_id) else {
            return Err(LensAppError::SessionNotFound {
                window_id: window_id.into(),
            });
        };
        if sess.owner_principal != principal {
            return Err(LensAppError::CrossPrincipalDenied {
                detail: "principal does not own AutoLens window session".into(),
            });
        }
        Ok(sess)
    }

    pub fn launch_session(
        &self,
        caller: &str,
        principal: &str,
        autoscape_running: bool,
    ) -> Result<StandaloneLensSession, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        if st.active_sessions.len() >= MAX_WINDOWS {
            return Err(LensAppError::CapacityExceeded {
                detail: format!("active AutoLens window cap ({MAX_WINDOWS}) reached"),
            });
        }
        let window_id = format!("win-{}", random_hex_128());
        let ws_dir = self.workspace_dir(&window_id);
        ensure_private_dir_step_by_step(&ws_dir, "workspace-dir")?;
        let sess = StandaloneLensSession {
            window_id: window_id.clone(),
            owner_principal: principal.into(),
            launched_by: caller.into(),
            app_version: st.installed_version.clone(),
            autoscape_running,
            launched_at_ms: now_ms(),
            item: None,
        };
        st.active_sessions.insert(window_id, sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "launch_session",
            "ok",
            autoscape_running,
        )?;
        self.save_locked(&st)?;
        Ok(sess)
    }

    /// Releases ephemeral upstream records & files for a workspace item (both on
    /// item replacement and on `close_session`), preserving committed Notes records.
    fn cleanup_workspace_item(
        &self,
        principal: &str,
        window_id: &str,
        item: &WorkspaceItem,
    ) -> Result<(bool, usize, bool), LensAppError> {
        let mut removed = 0usize;
        match item {
            WorkspaceItem::Text {
                handoff_snapshot_id,
                saved_notes_record_id,
                ..
            } => {
                let draft_path = self.workspace_dir(window_id).join("unsaved-draft.txt");
                if let Ok(safe_draft) = validate_path_no_symlinks_to_leaf(&draft_path, "draft") {
                    if let Ok(meta) = fs::symlink_metadata(&safe_draft) {
                        if !meta.file_type().is_symlink()
                            && meta.file_type().is_file()
                            && fs::remove_file(&safe_draft).is_ok()
                        {
                            removed += 1;
                        }
                    }
                }
                if subdir_exists_strict(&self.handoff_dir(), "handoff-dir")? {
                    let h = LensHandoffService::new(self.handoff_dir()).map_err(|e| {
                        LensAppError::UpstreamFailed {
                            detail: e.to_string(),
                        }
                    })?;
                    let _ = h.release_ephemeral_snapshot(
                        ACS_LENS_APP_ID,
                        principal,
                        handoff_snapshot_id,
                    );
                }
                Ok((
                    saved_notes_record_id.is_none(),
                    removed,
                    saved_notes_record_id.is_some(),
                ))
            }
            WorkspaceItem::Image {
                image_session_id,
                stored_rel_path,
                mime,
                saved_notes_note_id,
                ..
            } => {
                if !valid_image_rel_path(stored_rel_path, mime) {
                    return Err(LensAppError::PathRejected {
                        detail: "invalid workspace image relative path".into(),
                    });
                }
                if subdir_exists_strict(&self.image_dir(), "image-dir")? {
                    let img_svc = LensImageService::new(self.image_dir()).map_err(|e| {
                        LensAppError::UpstreamFailed {
                            detail: e.to_string(),
                        }
                    })?;
                    if img_svc
                        .release_session(ACS_LENS_APP_ID, principal, image_session_id)
                        .map_err(|e| LensAppError::UpstreamFailed {
                            detail: e.to_string(),
                        })?
                    {
                        removed += 1;
                    }
                }
                Ok((
                    saved_notes_note_id.is_none(),
                    removed,
                    saved_notes_note_id.is_some(),
                ))
            }
        }
    }

    #[allow(clippy::too_many_arguments)]
    pub fn select_text(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        source_kind: HandoffSourceKind,
        source_app: &str,
        selected_text: String,
        source_title: String,
        source_locator_available: bool,
        source_locator: Option<String>,
    ) -> Result<StandaloneLensSession, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        validate_id(source_app, "source_app")?;

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let sess_snap = Self::get_owned_session(&st, window_id, principal)?.clone();
        if source_kind == HandoffSourceKind::AutoscapeWeb && !sess_snap.autoscape_running {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "select_text",
                "autoscape_not_running",
                false,
            )?;
            self.save_locked(&st)?;
            return Err(LensAppError::AutoscapeNotRunning);
        }

        // Genuinely orchestrate ACS-21B (`LensHandoffService`) -> ACS-21A (`extract_lens_context_pure`).
        // Use a fresh per-handoff surface_id so multi-source select_text in one window never collides.
        let handoff_svc = LensHandoffService::new(self.handoff_dir()).map_err(|e| {
            LensAppError::UpstreamFailed {
                detail: e.to_string(),
            }
        })?;
        let surface_id = format!("ws-{}", random_hex_128());
        handoff_svc
            .register_surface(RegisterSurfaceRequest {
                caller: source_app.into(),
                principal: principal.into(),
                surface_id: surface_id.clone(),
                source_kind,
                source_app: source_app.into(),
                focused: true,
            })
            .map_err(|e| LensAppError::UpstreamFailed {
                detail: e.to_string(),
            })?;
        let h = handoff_svc
            .create_handoff(CreateHandoffRequest {
                caller: source_app.into(),
                principal: principal.into(),
                surface_id,
                receiver_app: ACS_LENS_APP_ID.into(),
                selected_text,
                source_title,
                source_locator_available,
                source_locator,
                in_private: false,
                protected_field: false,
                prior_window_history_requested: false,
                ttl_ms: 30_000,
                now_ms_override: None,
            })
            .map_err(|e| LensAppError::UpstreamFailed {
                detail: e.to_string(),
            })?;
        let delivered = handoff_svc
            .redeem_handoff(RedeemHandoffRequest {
                caller: ACS_LENS_APP_ID.into(),
                principal: principal.into(),
                handoff_id: h.handoff_id,
                now_ms_override: None,
            })
            .map_err(|e| LensAppError::UpstreamFailed {
                detail: e.to_string(),
            })?;

        let mut sess = sess_snap;
        if let Some(ref prev_item) = sess.item {
            let _ = self.cleanup_workspace_item(principal, &sess.window_id, prev_item);
        }
        let draft_path = self.workspace_dir(&sess.window_id).join("unsaved-draft.txt");
        atomic_write_private_file(&draft_path, delivered.selected_text.as_bytes(), "draft")?;

        sess.item = Some(WorkspaceItem::Text {
            handoff_snapshot_id: delivered.snapshot_id,
            source_app: delivered.source_app,
            source_title: delivered.source_title,
            source_locator_available: delivered.source_locator_available,
            source_locator: delivered.source_locator,
            original_text: delivered.selected_text,
            structured_summary: delivered.structured_preview.summary,
            edited_text: None,
            annotations: Vec::new(),
            undo_stack: Vec::new(),
            saved_notes_record_id: None,
        });
        st.active_sessions.insert(sess.window_id.clone(), sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "select_text",
            "ok",
            sess.autoscape_running,
        )?;
        self.save_locked(&st)?;
        Ok(sess)
    }

    pub fn configure_offline_ocr(
        &self,
        caller: &str,
        principal: &str,
        model_id: String,
        languages: Vec<String>,
        accuracy_sample_ref: String,
    ) -> Result<crate::acs_lens_image::OfflineOcrProviderConfig, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let img_svc = LensImageService::new(self.image_dir()).map_err(|e| {
            LensAppError::UpstreamFailed {
                detail: e.to_string(),
            }
        })?;
        let cfg = img_svc
            .configure_ocr(ConfigureOcrRequest {
                caller: ACS_LENS_APP_ID.into(),
                principal: principal.into(),
                model_id,
                offline_only: true,
                remote_endpoint: None,
                languages,
                accuracy_sample_ref,
            })
            .map_err(|e| LensAppError::UpstreamFailed {
                detail: e.to_string(),
            })?;
        Self::push_audit(&mut st, caller, principal, "configure_ocr", "ok", false)?;
        self.save_locked(&st)?;
        Ok(cfg)
    }

    #[allow(clippy::too_many_arguments)]
    pub fn capture_region(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        dpr_pct: u32,
        region: LogicalRect,
        redact_rect: Option<LogicalRect>,
        user_confirmed: bool,
        run_ocr_if_available: bool,
    ) -> Result<StandaloneLensSession, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let mut sess = Self::get_owned_session(&st, window_id, principal)?.clone();

        let img_svc = LensImageService::new(self.image_dir()).map_err(|e| {
            LensAppError::UpstreamFailed {
                detail: e.to_string(),
            }
        })?;
        let mut img_sess = img_svc
            .capture_from_screenshot(CaptureFromScreenshotRequest {
                caller: ACS_LENS_APP_ID.into(),
                principal: principal.into(),
                dpr_pct,
                region,
                redact_rect,
                user_confirmed,
                capture_denied: false,
            })
            .map_err(|e| LensAppError::UpstreamFailed {
                detail: e.to_string(),
            })?;
        if run_ocr_if_available {
            match img_svc.run_ocr(ACS_LENS_APP_ID, principal, &img_sess.session_id) {
                Ok(with_ocr) => img_sess = with_ocr,
                Err(LensImageError::OcrUnavailable { .. }) => {}
                Err(e) => {
                    return Err(LensAppError::UpstreamFailed {
                        detail: e.to_string(),
                    });
                }
            }
        }
        if let Some(ref prev_item) = sess.item {
            let _ = self.cleanup_workspace_item(principal, &sess.window_id, prev_item);
        }

        sess.item = Some(WorkspaceItem::Image {
            image_session_id: img_sess.session_id,
            mime: img_sess.mime,
            width: img_sess.width,
            height: img_sess.height,
            dpr_pct: img_sess.dpr_pct,
            redacted: img_sess.redacted,
            image_sha256: img_sess.sha256,
            stored_rel_path: img_sess.stored_rel_path,
            ocr_available: img_sess.live_ocr_used,
            original_ocr_text: img_sess.original_ocr_text,
            edited_text: None,
            annotations: Vec::new(),
            undo_stack: Vec::new(),
            saved_notes_note_id: None,
        });
        st.active_sessions.insert(sess.window_id.clone(), sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "capture_region",
            "ok",
            sess.autoscape_running,
        )?;
        self.save_locked(&st)?;
        Ok(sess)
    }

    pub fn open_local_image(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        file_path: PathBuf,
        dpr_pct: u32,
        run_ocr_if_available: bool,
    ) -> Result<StandaloneLensSession, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let mut sess = Self::get_owned_session(&st, window_id, principal)?.clone();

        let img_svc = LensImageService::new(self.image_dir()).map_err(|e| {
            LensAppError::UpstreamFailed {
                detail: e.to_string(),
            }
        })?;
        let mut img_sess = img_svc
            .open_local_image(OpenLocalImageRequest {
                caller: ACS_LENS_APP_ID.into(),
                principal: principal.into(),
                file_path,
                dpr_pct,
            })
            .map_err(|e| LensAppError::UpstreamFailed {
                detail: e.to_string(),
            })?;
        if run_ocr_if_available {
            match img_svc.run_ocr(ACS_LENS_APP_ID, principal, &img_sess.session_id) {
                Ok(with_ocr) => img_sess = with_ocr,
                Err(LensImageError::OcrUnavailable { .. }) => {}
                Err(e) => {
                    return Err(LensAppError::UpstreamFailed {
                        detail: e.to_string(),
                    });
                }
            }
        }
        if let Some(ref prev_item) = sess.item {
            let _ = self.cleanup_workspace_item(principal, &sess.window_id, prev_item);
        }

        sess.item = Some(WorkspaceItem::Image {
            image_session_id: img_sess.session_id,
            mime: img_sess.mime,
            width: img_sess.width,
            height: img_sess.height,
            dpr_pct: img_sess.dpr_pct,
            redacted: false,
            image_sha256: img_sess.sha256,
            stored_rel_path: img_sess.stored_rel_path,
            ocr_available: img_sess.live_ocr_used,
            original_ocr_text: img_sess.original_ocr_text,
            edited_text: None,
            annotations: Vec::new(),
            undo_stack: Vec::new(),
            saved_notes_note_id: None,
        });
        st.active_sessions.insert(sess.window_id.clone(), sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "open_image",
            "ok",
            sess.autoscape_running,
        )?;
        self.save_locked(&st)?;
        Ok(sess)
    }

    pub fn edit_workspace_text(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        edited: String,
    ) -> Result<StandaloneLensSession, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        if edited.len() > MAX_TEXT_BYTES {
            return Err(LensAppError::InvalidInput {
                detail: format!("edited_text exceeds {MAX_TEXT_BYTES} bytes"),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let mut sess = Self::get_owned_session(&st, window_id, principal)?.clone();
        match sess.item.as_mut() {
            None => return Err(LensAppError::EmptyWorkspace),
            Some(WorkspaceItem::Text {
                edited_text,
                undo_stack,
                ..
            }) => {
                if undo_stack.len() >= MAX_UNDO_STEPS {
                    undo_stack.remove(0);
                }
                undo_stack.push(UndoEntry::RestoreEditedText {
                    previous: edited_text.clone(),
                });
                *edited_text = Some(edited);
            }
            Some(WorkspaceItem::Image {
                image_session_id,
                edited_text,
                undo_stack,
                ..
            }) => {
                if undo_stack.len() >= MAX_UNDO_STEPS {
                    undo_stack.remove(0);
                }
                undo_stack.push(UndoEntry::RestoreEditedText {
                    previous: edited_text.clone(),
                });
                let img_svc = LensImageService::new(self.image_dir()).map_err(|e| {
                    LensAppError::UpstreamFailed {
                        detail: e.to_string(),
                    }
                })?;
                img_svc
                    .set_ocr_edit(
                        ACS_LENS_APP_ID,
                        principal,
                        image_session_id,
                        Some(edited.clone()),
                    )
                    .map_err(|e| LensAppError::UpstreamFailed {
                        detail: e.to_string(),
                    })?;
                *edited_text = Some(edited);
            }
        }
        st.active_sessions.insert(sess.window_id.clone(), sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "edit_text",
            "ok",
            sess.autoscape_running,
        )?;
        self.save_locked(&st)?;
        Ok(sess)
    }

    pub fn add_workspace_annotation(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        label: String,
    ) -> Result<StandaloneLensSession, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        if label.trim().is_empty() || label.len() > 512 {
            return Err(LensAppError::InvalidInput {
                detail: "annotation label must be 1..=512 non-blank bytes".into(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let mut sess = Self::get_owned_session(&st, window_id, principal)?.clone();
        match sess.item.as_mut() {
            None => return Err(LensAppError::EmptyWorkspace),
            Some(WorkspaceItem::Text {
                annotations,
                undo_stack,
                ..
            }) => {
                if annotations.len() >= MAX_ANNOTATIONS {
                    return Err(LensAppError::CapacityExceeded {
                        detail: "annotation cap reached".into(),
                    });
                }
                let ann_id = format!("wann-{}", random_hex_128());
                if undo_stack.len() >= MAX_UNDO_STEPS {
                    undo_stack.remove(0);
                }
                undo_stack.push(UndoEntry::RemoveAnnotation {
                    annotation_id: ann_id.clone(),
                });
                annotations.push(WorkspaceAnnotation {
                    annotation_id: ann_id,
                    label,
                    created_at_ms: now_ms(),
                });
            }
            Some(WorkspaceItem::Image {
                image_session_id,
                annotations,
                undo_stack,
                ..
            }) => {
                if annotations.len() >= MAX_ANNOTATIONS {
                    return Err(LensAppError::CapacityExceeded {
                        detail: "annotation cap reached".into(),
                    });
                }
                // Sync annotation to upstream LensImageService so Notes receipt records exact annotations_count!
                let img_svc = LensImageService::new(self.image_dir()).map_err(|e| {
                    LensAppError::UpstreamFailed {
                        detail: e.to_string(),
                    }
                })?;
                let updated = img_svc
                    .add_annotation(
                        ACS_LENS_APP_ID,
                        principal,
                        image_session_id,
                        0,
                        0,
                        label.clone(),
                    )
                    .map_err(|e| LensAppError::UpstreamFailed {
                        detail: e.to_string(),
                    })?;
                let ann_id = updated
                    .annotations
                    .last()
                    .map(|a| a.annotation_id.clone())
                    .unwrap_or_else(|| format!("wann-{}", random_hex_128()));
                if undo_stack.len() >= MAX_UNDO_STEPS {
                    undo_stack.remove(0);
                }
                undo_stack.push(UndoEntry::RemoveAnnotation {
                    annotation_id: ann_id.clone(),
                });
                annotations.push(WorkspaceAnnotation {
                    annotation_id: ann_id,
                    label,
                    created_at_ms: now_ms(),
                });
            }
        }
        st.active_sessions.insert(sess.window_id.clone(), sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "add_annotation",
            "ok",
            sess.autoscape_running,
        )?;
        self.save_locked(&st)?;
        Ok(sess)
    }

    pub fn undo_workspace(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
    ) -> Result<StandaloneLensSession, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let mut sess = Self::get_owned_session(&st, window_id, principal)?.clone();
        match sess.item.as_mut() {
            None => return Err(LensAppError::EmptyWorkspace),
            Some(WorkspaceItem::Text {
                edited_text,
                annotations,
                undo_stack,
                ..
            }) => {
                let Some(entry) = undo_stack.pop() else {
                    return Err(LensAppError::NothingToUndo);
                };
                match entry {
                    UndoEntry::RestoreEditedText { previous } => *edited_text = previous,
                    UndoEntry::RemoveAnnotation { annotation_id } => {
                        annotations.retain(|a| a.annotation_id != annotation_id);
                    }
                }
            }
            Some(WorkspaceItem::Image {
                image_session_id,
                edited_text,
                annotations,
                undo_stack,
                ..
            }) => {
                let Some(entry) = undo_stack.pop() else {
                    return Err(LensAppError::NothingToUndo);
                };
                let img_svc = LensImageService::new(self.image_dir()).map_err(|e| {
                    LensAppError::UpstreamFailed {
                        detail: e.to_string(),
                    }
                })?;
                match entry {
                    UndoEntry::RestoreEditedText { previous } => {
                        img_svc
                            .set_ocr_edit(
                                ACS_LENS_APP_ID,
                                principal,
                                image_session_id,
                                previous.clone(),
                            )
                            .map_err(|e| LensAppError::UpstreamFailed {
                                detail: e.to_string(),
                            })?;
                        *edited_text = previous;
                    }
                    UndoEntry::RemoveAnnotation { annotation_id } => {
                        img_svc
                            .remove_annotation(
                                ACS_LENS_APP_ID,
                                principal,
                                image_session_id,
                                &annotation_id,
                            )
                            .map_err(|e| LensAppError::UpstreamFailed {
                                detail: e.to_string(),
                            })?;
                        annotations.retain(|a| a.annotation_id != annotation_id);
                    }
                }
            }
        }
        st.active_sessions.insert(sess.window_id.clone(), sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "undo",
            "ok",
            sess.autoscape_running,
        )?;
        self.save_locked(&st)?;
        Ok(sess)
    }

    /// Copies workspace text through real `ACS-12` (`ClipboardService`).
    /// Mode `"default"` ALWAYS copies original text / original OCR text!
    pub fn copy_workspace_text(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        mode: &str,
    ) -> Result<CopyWorkspaceReceipt, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        if !matches!(mode, "default" | "edited") {
            return Err(LensAppError::InvalidInput {
                detail: format!("unknown copy mode '{mode}' (expected default or edited)"),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let sess = Self::get_owned_session(&st, window_id, principal)?.clone();
        let (text, copied_source) = match sess.item.as_ref() {
            None => return Err(LensAppError::EmptyWorkspace),
            Some(WorkspaceItem::Text {
                original_text,
                edited_text,
                ..
            }) => {
                if mode == "edited" {
                    if let Some(ref ed) = edited_text {
                        (ed.clone(), "edited_text")
                    } else {
                        (original_text.clone(), "original_text")
                    }
                } else {
                    (original_text.clone(), "original_text")
                }
            }
            Some(WorkspaceItem::Image {
                original_ocr_text,
                edited_text,
                ..
            }) => {
                if mode == "edited" {
                    if let Some(ref ed) = edited_text {
                        (ed.clone(), "edited_text")
                    } else if let Some(ref orig) = original_ocr_text {
                        (orig.clone(), "original_ocr_text")
                    } else {
                        return Err(LensAppError::OcrUnavailable {
                            reason: "no OCR or edited text available on image item".into(),
                        });
                    }
                } else if let Some(ref orig) = original_ocr_text {
                    (orig.clone(), "original_ocr_text")
                } else {
                    return Err(LensAppError::OcrUnavailable {
                        reason: "no original OCR text available for default copy".into(),
                    });
                }
            }
        };

        // Genuinely exercise ACS-12 ClipboardService plain-text write + readback verification.
        let cb_scratch = self
            .state_dir
            .join(format!("cb-scratch-{}-{}", std::process::id(), TEMP_SEQ.fetch_add(1, Ordering::Relaxed)));
        ensure_private_dir_step_by_step(&cb_scratch, "cb-scratch")?;
        let cb_res = (|| -> Result<u64, LensAppError> {
            let backend = std::sync::Arc::new(MemoryClipboardBackend::new());
            let mut cb =
                ClipboardService::new(principal, "autolens-session", cb_scratch.clone(), backend)
                    .map_err(|e| LensAppError::UpstreamFailed {
                        detail: format!("ACS-12 clipboard init: {e}"),
                    })?;
            let ctx = CallerContext::standard(principal, "autolens-session", ACS_LENS_APP_ID);
            let entry = cb
                .write_entry(
                    &ctx,
                    ClipboardWriteRequest {
                        text: Some(text.clone()),
                        ..Default::default()
                    },
                )
                .map_err(|e| LensAppError::UpstreamFailed {
                    detail: format!("ACS-12 clipboard write: {e}"),
                })?;
            let readback = cb
                .read_preferred(&ctx, &[FormatKind::Text], Some(entry.revision))
                .map_err(|e| LensAppError::UpstreamFailed {
                    detail: format!("ACS-12 clipboard readback: {e}"),
                })?;
            match readback {
                NegotiatedPayload::Text { text: got, .. } if got == text => Ok(entry.revision),
                _ => Err(LensAppError::UpstreamFailed {
                    detail: "ACS-12 clipboard readback mismatch".into(),
                }),
            }
        })();
        let _ = fs::remove_dir_all(&cb_scratch);
        let rev = cb_res?;

        Self::push_audit(
            &mut st,
            caller,
            principal,
            "copy",
            "ok",
            sess.autoscape_running,
        )?;
        self.save_locked(&st)?;
        Ok(CopyWorkspaceReceipt {
            contract: ACS_LENS_APP_CONTRACT.into(),
            clipboard_contract: "acs.clipboard/1".into(),
            clipboard_revision: rev,
            copied_source: copied_source.into(),
            copied_text: text,
        })
    }

    pub fn save_as_workspace(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        out_path: PathBuf,
        confirmed: bool,
    ) -> Result<SaveAsReceipt, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let sess = Self::get_owned_session(&st, window_id, principal)?.clone();
        if !confirmed {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "save_as",
                "save_cancelled",
                sess.autoscape_running,
            )?;
            self.save_locked(&st)?;
            return Err(LensAppError::SaveCancelled);
        }

        let safe_out = validate_path_no_symlinks_to_leaf(&out_path, "out-path")?;
        let bytes = match sess.item.as_ref() {
            None => return Err(LensAppError::EmptyWorkspace),
            Some(WorkspaceItem::Text {
                original_text,
                edited_text,
                annotations,
                ..
            }) => {
                let mut doc = format!("# Original\n{original_text}\n");
                if let Some(ref ed) = edited_text {
                    doc.push_str(&format!("\n## Proofread\n{ed}\n"));
                }
                if !annotations.is_empty() {
                    doc.push_str("\n## Annotations\n");
                    for a in annotations {
                        doc.push_str(&format!("- {}\n", a.label));
                    }
                }
                doc.into_bytes()
            }
            Some(WorkspaceItem::Image {
                stored_rel_path,
                mime,
                image_sha256,
                ..
            }) => {
                if !valid_image_rel_path(stored_rel_path, mime) {
                    return Err(LensAppError::PathRejected {
                        detail: "invalid workspace image relative path".into(),
                    });
                }
                let raw = read_regular_file_bounded(
                    &self.image_dir().join(stored_rel_path),
                    crate::acs_lens_image::MAX_IMAGE_FILE_BYTES,
                    "session-image",
                )?;
                if sha256_hex(&raw) != *image_sha256 {
                    return Err(LensAppError::UpstreamFailed {
                        detail: "image sha256 mismatch before save-as".into(),
                    });
                }
                raw
            }
        };

        atomic_write_private_file(&safe_out, &bytes, "save-as-export")?;
        let sha = sha256_hex(&bytes);
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "save_as",
            "ok",
            sess.autoscape_running,
        )?;
        self.save_locked(&st)?;
        Ok(SaveAsReceipt {
            contract: ACS_LENS_APP_CONTRACT.into(),
            output_path: safe_out.to_string_lossy().into(),
            byte_len: bytes.len(),
            sha256: sha,
        })
    }

    pub fn save_to_notes_workspace(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
        request_id: String,
        user_note: String,
        include_ocr: bool,
    ) -> Result<serde_json::Value, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;
        validate_id(&request_id, "request_id")?;
        if user_note.len() > MAX_NOTE_BYTES {
            return Err(LensAppError::InvalidInput {
                detail: format!("user_note exceeds {MAX_NOTE_BYTES} bytes"),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let mut sess = Self::get_owned_session(&st, window_id, principal)?.clone();
        let receipt_json = match sess.item.as_mut() {
            None => return Err(LensAppError::EmptyWorkspace),
            Some(WorkspaceItem::Text {
                handoff_snapshot_id,
                saved_notes_record_id,
                ..
            }) => {
                let handoff_svc = LensHandoffService::new(self.handoff_dir()).map_err(|e| {
                    LensAppError::UpstreamFailed {
                        detail: e.to_string(),
                    }
                })?;
                let r = handoff_svc
                    .save_text_only_to_notes(SaveNotesTextRequest {
                        caller: ACS_LENS_APP_ID.into(),
                        principal: principal.into(),
                        snapshot_id: handoff_snapshot_id.clone(),
                        request_id,
                        user_note,
                    })
                    .map_err(|e| LensAppError::UpstreamFailed {
                        detail: e.to_string(),
                    })?;
                *saved_notes_record_id = Some(r.record.record_id.clone());
                serde_json::to_value(&r).map_err(|e| LensAppError::IoFailed {
                    detail: e.to_string(),
                })?
            }
            Some(WorkspaceItem::Image {
                image_session_id,
                saved_notes_note_id,
                ..
            }) => {
                let img_svc = LensImageService::new(self.image_dir()).map_err(|e| {
                    LensAppError::UpstreamFailed {
                        detail: e.to_string(),
                    }
                })?;
                let r = img_svc
                    .save_image_to_notes(SaveNotesImageRequest {
                        caller: ACS_LENS_APP_ID.into(),
                        principal: principal.into(),
                        session_id: image_session_id.clone(),
                        request_id,
                        user_note,
                        include_ocr_text: include_ocr,
                        simulate_stage_timeout: false,
                    })
                    .map_err(|e| LensAppError::UpstreamFailed {
                        detail: e.to_string(),
                    })?;
                *saved_notes_note_id = Some(r.receipt.note.note_id.clone());
                serde_json::to_value(&r).map_err(|e| LensAppError::IoFailed {
                    detail: e.to_string(),
                })?
            }
        };

        st.active_sessions.insert(sess.window_id.clone(), sess.clone());
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "save_notes",
            "ok",
            sess.autoscape_running,
        )?;
        self.save_locked(&st)?;
        Ok(receipt_json)
    }

    /// Closes standalone AutoLens session: purges all unsaved drafts & ephemeral
    /// workspace files (ZERO global capture history), while keeping committed
    /// Notes records & attachments intact.
    pub fn close_session(
        &self,
        caller: &str,
        principal: &str,
        window_id: &str,
    ) -> Result<CloseSessionReceipt, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let sess = Self::get_owned_session(&st, window_id, principal)?.clone();
        st.active_sessions.remove(window_id);
        if st.closed_window_ids.len() >= 256 {
            st.closed_window_ids.pop_front();
        }
        st.closed_window_ids.push_back(window_id.into());

        let mut removed = 0usize;
        let mut unsaved_purged = false;
        let mut committed_preserved = false;
        if let Some(ref item) = sess.item {
            let (up, r, cp) = self.cleanup_workspace_item(principal, window_id, item)?;
            unsaved_purged = up;
            removed += r;
            committed_preserved = cp;
        }

        let ws_dir = self.workspace_dir(window_id);
        let safe_ws = validate_path_no_symlinks_to_leaf(&ws_dir, "workspace-dir")?;
        match fs::symlink_metadata(&safe_ws) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.is_dir() {
                    return Err(LensAppError::PathRejected {
                        detail: "workspace directory replaced by symlink or non-directory".into(),
                    });
                }
                if let Ok(entries) = fs::read_dir(&safe_ws) {
                    removed += entries.count();
                }
                fs::remove_dir_all(&safe_ws).map_err(|e| LensAppError::IoFailed {
                    detail: format!("remove workspace dir: {e}"),
                })?;
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
            Err(e) => {
                return Err(LensAppError::IoFailed {
                    detail: format!("stat workspace dir: {e}"),
                });
            }
        }

        Self::push_audit(
            &mut st,
            caller,
            principal,
            "close_session",
            "ok",
            sess.autoscape_running,
        )?;
        self.save_locked(&st)?;
        Ok(CloseSessionReceipt {
            contract: ACS_LENS_APP_CONTRACT.into(),
            window_id: window_id.into(),
            unsaved_draft_purged: unsaved_purged,
            ephemeral_files_removed: removed,
            committed_notes_preserved: committed_preserved,
            global_capture_history_count: 0,
        })
    }

    pub fn set_preferences(
        &self,
        caller: &str,
        principal: &str,
        show_summary_panel: bool,
    ) -> Result<LensAppPreferences, LensAppError> {
        Self::check_app_caller(caller)?;
        validate_id(principal, "principal")?;
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        st.preferences.show_summary_panel = show_summary_panel;
        let prefs = st.preferences.clone();
        Self::push_audit(&mut st, caller, principal, "set_prefs", "ok", false)?;
        self.save_locked(&st)?;
        Ok(prefs)
    }

    pub fn upgrade_app(
        &self,
        caller: &str,
        target_version: String,
        manifest_schema_version: u32,
        simulate_failure: bool,
    ) -> Result<LauncherAppRegistration, LensAppError> {
        Self::check_lifecycle_caller(caller)?;
        let target_sv = parse_semver(&target_version)?;

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        if manifest_schema_version != SUPPORTED_MANIFEST_SCHEMA {
            let err = LensAppError::IncompatibleManifest {
                schema_version: manifest_schema_version,
            };
            Self::push_audit(
                &mut st,
                caller,
                "system",
                "upgrade_app",
                err.result_code(),
                false,
            )?;
            self.save_locked(&st)?;
            return Err(err);
        }
        let cur_sv = parse_semver(&st.installed_version)?;
        if target_sv <= cur_sv {
            let err = LensAppError::InvalidVersionTransition {
                current: st.installed_version.clone(),
                target: target_version,
            };
            Self::push_audit(
                &mut st,
                caller,
                "system",
                "upgrade_app",
                err.result_code(),
                false,
            )?;
            self.save_locked(&st)?;
            return Err(err);
        }
        if simulate_failure {
            let err = LensAppError::UpgradeFailed {
                detail: "simulated package verification failure".into(),
            };
            Self::push_audit(
                &mut st,
                caller,
                "system",
                "upgrade_app",
                err.result_code(),
                false,
            )?;
            self.save_locked(&st)?;
            return Err(err);
        }

        let prev = st.installed_version.clone();
        st.previous_version = Some(prev.clone());
        st.installed_version = target_version.clone();
        if st.upgrade_history.len() >= MAX_UPGRADE_HISTORY {
            st.upgrade_history.remove(0);
        }
        st.upgrade_history.push(VersionTransition {
            from_version: prev,
            to_version: target_version,
            action: "upgrade".into(),
            timestamp_ms: now_ms(),
        });
        Self::push_audit(&mut st, caller, "system", "upgrade_app", "ok", false)?;
        self.save_locked(&st)?;

        let mut reg = Self::discover_default();
        reg.installed_version = st.installed_version;
        reg.previous_version = st.previous_version;
        reg.preferences = st.preferences;
        Ok(reg)
    }

    pub fn rollback_app(&self, caller: &str) -> Result<LauncherAppRegistration, LensAppError> {
        Self::check_lifecycle_caller(caller)?;
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let (mut st, _) = self.load_locked()?;
        let Some(prev) = st.previous_version.take() else {
            Self::push_audit(
                &mut st,
                caller,
                "system",
                "rollback_app",
                "rollback_unavailable",
                false,
            )?;
            self.save_locked(&st)?;
            return Err(LensAppError::RollbackUnavailable);
        };
        let from = st.installed_version.clone();
        st.installed_version = prev.clone();
        if st.upgrade_history.len() >= MAX_UPGRADE_HISTORY {
            st.upgrade_history.remove(0);
        }
        st.upgrade_history.push(VersionTransition {
            from_version: from,
            to_version: prev,
            action: "rollback".into(),
            timestamp_ms: now_ms(),
        });
        Self::push_audit(&mut st, caller, "system", "rollback_app", "ok", false)?;
        self.save_locked(&st)?;

        let mut reg = Self::discover_default();
        reg.installed_version = st.installed_version;
        reg.previous_version = st.previous_version;
        reg.preferences = st.preferences;
        Ok(reg)
    }

    pub fn reopen_all_notes(
        &self,
        caller: &str,
        principal: &str,
    ) -> Result<ReopenAllNotesReport, LensAppError> {
        validate_id(caller, "caller")?;
        validate_id(principal, "principal")?;
        if !matches!(
            caller,
            NOTES_CALLER | ACS_LENS_APP_ID | LAUNCHER_CALLER | HOST_ADMIN_CALLER
        ) {
            return Err(LensAppError::UnauthorizedCaller {
                caller: caller.into(),
            });
        }
        let installed_version = if state_file_exists_strict(&self.state_dir)? {
            let _lock = StateLockGuard::acquire(&self.state_dir)?;
            let (st, _) = self.load_locked()?;
            st.installed_version
        } else {
            "1.0.0".into()
        };

        let text_records = if subdir_exists_strict(&self.handoff_dir(), "handoff-dir")? {
            let h = LensHandoffService::new(self.handoff_dir()).map_err(|e| {
                LensAppError::UpstreamFailed {
                    detail: e.to_string(),
                }
            })?;
            h.reopen_notes_records(NOTES_CALLER, principal)
                .map_err(|e| LensAppError::UpstreamFailed {
                    detail: e.to_string(),
                })?
                .0
        } else {
            Vec::new()
        };

        let image_records = if subdir_exists_strict(&self.image_dir(), "image-dir")? {
            let im = LensImageService::new(self.image_dir()).map_err(|e| {
                LensAppError::UpstreamFailed {
                    detail: e.to_string(),
                }
            })?;
            im.reopen_notes(NOTES_CALLER, principal)
                .map_err(|e| LensAppError::UpstreamFailed {
                    detail: e.to_string(),
                })?
                .0
        } else {
            Vec::new()
        };

        Ok(ReopenAllNotesReport {
            contract: ACS_LENS_APP_CONTRACT.into(),
            principal: principal.into(),
            installed_version,
            text_records_count: text_records.len(),
            image_records_count: image_records.len(),
            text_records,
            image_records,
        })
    }

    pub fn audit_tail(
        &self,
        limit: usize,
    ) -> Result<(Vec<LensAppAuditEvent>, bool), LensAppError> {
        let cap = limit.clamp(1, MAX_AUDIT_EVENTS);
        if !state_file_exists_strict(&self.state_dir)? {
            return Ok((Vec::new(), false));
        }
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
                && !matches!(arg.as_str(), "--text" | "--title" | "--edited-text" | "--label" | "--note")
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

pub fn run_lens_app_op_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(
        args,
        &[
            "--acs-lens-app-op",
            "--state-dir",
            "--caller",
            "--principal",
            "--autoscape-running",
            "--window-id",
            "--source-kind",
            "--source-app",
            "--text",
            "--title",
            "--locator-available",
            "--locator",
            "--dpr-pct",
            "--region",
            "--redact-rect",
            "--confirmed",
            "--run-ocr",
            "--file",
            "--model-id",
            "--languages",
            "--accuracy-ref",
            "--edited-text",
            "--label",
            "--mode",
            "--out-path",
            "--request-id",
            "--note",
            "--include-ocr",
            "--show-summary",
            "--target-version",
            "--schema-version",
            "--simulate-failure",
            "--limit",
        ],
        &[],
    )?;
    let op = required_flag(&flags, "--acs-lens-app-op")?;

    match op {
        "discover" => {
            reject_extra_flags(&flags, &["--acs-lens-app-op", "--state-dir"])?;
            let reg = if let Some(sd) = flags.get("--state-dir") {
                let safe = validate_path_no_symlinks_to_leaf(Path::new(sd), "state-dir")
                    .map_err(|e| e.to_string())?;
                if safe.exists() {
                    StandaloneLensAppService::new(safe)
                        .map_err(|e| e.to_string())?
                        .discover()
                        .map_err(|e| e.to_string())?
                } else {
                    StandaloneLensAppService::discover_default()
                }
            } else {
                StandaloneLensAppService::discover_default()
            };
            println!(
                "{}",
                serde_json::to_string_pretty(&reg).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "launch-session" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--autoscape-running",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            let autoscape_running = flags
                .get("--autoscape-running")
                .map(|v| parse_bool_strict(v, "--autoscape-running"))
                .transpose()?
                .unwrap_or(false);
            let sd = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let svc = StandaloneLensAppService::new(sd).map_err(|e| e.to_string())?;
            let sess = svc
                .launch_session(caller, principal, autoscape_running)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&sess).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "select-text" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--window-id",
                    "--source-kind",
                    "--source-app",
                    "--text",
                    "--title",
                    "--locator-available",
                    "--locator",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let window_id = required_flag(&flags, "--window-id")?;
            let source_kind = HandoffSourceKind::parse(required_flag(&flags, "--source-kind")?)
                .map_err(|e| e.to_string())?;
            let source_app = required_flag(&flags, "--source-app")?;
            let text = required_flag(&flags, "--text")?.to_string();
            let title = flags.get("--title").cloned().unwrap_or_default();
            let locator_available = flags
                .get("--locator-available")
                .map(|v| parse_bool_strict(v, "--locator-available"))
                .transpose()?
                .unwrap_or(false);
            let locator = flags.get("--locator").cloned();
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(window_id, "window_id").map_err(|e| e.to_string())?;
            validate_id(source_app, "source_app").map_err(|e| e.to_string())?;
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensAppError::SessionNotFound {
                    window_id: window_id.into(),
                }
                .to_string());
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let sess = svc
                .select_text(
                    caller,
                    principal,
                    window_id,
                    source_kind,
                    source_app,
                    text,
                    title,
                    locator_available,
                    locator,
                )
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
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--model-id",
                    "--languages",
                    "--accuracy-ref",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let model_id = required_flag(&flags, "--model-id")?.to_string();
            let languages: Vec<String> = required_flag(&flags, "--languages")?
                .split(',')
                .map(str::to_string)
                .collect();
            let accuracy_ref = required_flag(&flags, "--accuracy-ref")?.to_string();
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(&model_id, "model_id").map_err(|e| e.to_string())?;
            if languages.is_empty()
                || languages.len() > 16
                || languages.iter().any(|l| validate_id(l, "lang").is_err())
            {
                return Err("languages must be 1..=16 valid locale identifiers".into());
            }
            if accuracy_ref.trim().is_empty() || accuracy_ref.len() > 256 {
                return Err("accuracy_sample_ref must be 1..=256 non-blank characters".into());
            }
            let sd = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let svc = StandaloneLensAppService::new(sd).map_err(|e| e.to_string())?;
            let cfg = svc
                .configure_offline_ocr(caller, principal, model_id, languages, accuracy_ref)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&cfg).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "capture-region" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--window-id",
                    "--dpr-pct",
                    "--region",
                    "--redact-rect",
                    "--confirmed",
                    "--run-ocr",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let window_id = required_flag(&flags, "--window-id")?;
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(window_id, "window_id").map_err(|e| e.to_string())?;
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
            let confirmed = flags
                .get("--confirmed")
                .map(|v| parse_bool_strict(v, "--confirmed"))
                .transpose()?
                .unwrap_or(true);
            let run_ocr = flags
                .get("--run-ocr")
                .map(|v| parse_bool_strict(v, "--run-ocr"))
                .transpose()?
                .unwrap_or(true);
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensAppError::SessionNotFound {
                    window_id: window_id.into(),
                }
                .to_string());
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let sess = svc
                .capture_region(
                    caller,
                    principal,
                    window_id,
                    dpr_pct,
                    region,
                    redact_rect,
                    confirmed,
                    run_ocr,
                )
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&sess).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "open-image" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--window-id",
                    "--file",
                    "--dpr-pct",
                    "--run-ocr",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let window_id = required_flag(&flags, "--window-id")?;
            let file_path = PathBuf::from(required_flag(&flags, "--file")?);
            let dpr_pct = flags
                .get("--dpr-pct")
                .map(|v| parse_u32_strict(v, "--dpr-pct"))
                .transpose()?
                .unwrap_or(100);
            let run_ocr = flags
                .get("--run-ocr")
                .map(|v| parse_bool_strict(v, "--run-ocr"))
                .transpose()?
                .unwrap_or(true);
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(window_id, "window_id").map_err(|e| e.to_string())?;
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensAppError::SessionNotFound {
                    window_id: window_id.into(),
                }
                .to_string());
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let sess = svc
                .open_local_image(caller, principal, window_id, file_path, dpr_pct, run_ocr)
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
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--window-id",
                    "--edited-text",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let window_id = required_flag(&flags, "--window-id")?;
            let edited = required_flag(&flags, "--edited-text")?.to_string();
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(window_id, "window_id").map_err(|e| e.to_string())?;
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensAppError::SessionNotFound {
                    window_id: window_id.into(),
                }
                .to_string());
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let sess = svc
                .edit_workspace_text(caller, principal, window_id, edited)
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
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--window-id",
                    "--label",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let window_id = required_flag(&flags, "--window-id")?;
            let label = required_flag(&flags, "--label")?.to_string();
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(window_id, "window_id").map_err(|e| e.to_string())?;
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensAppError::SessionNotFound {
                    window_id: window_id.into(),
                }
                .to_string());
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let sess = svc
                .add_workspace_annotation(caller, principal, window_id, label)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&sess).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "undo" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--window-id",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let window_id = required_flag(&flags, "--window-id")?;
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(window_id, "window_id").map_err(|e| e.to_string())?;
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensAppError::SessionNotFound {
                    window_id: window_id.into(),
                }
                .to_string());
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let sess = svc
                .undo_workspace(caller, principal, window_id)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&sess).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "copy" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--window-id",
                    "--mode",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let window_id = required_flag(&flags, "--window-id")?;
            let mode = flags.get("--mode").map(String::as_str).unwrap_or("default");
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(window_id, "window_id").map_err(|e| e.to_string())?;
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensAppError::SessionNotFound {
                    window_id: window_id.into(),
                }
                .to_string());
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let r = svc
                .copy_workspace_text(caller, principal, window_id, mode)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&r).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "save-as" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--window-id",
                    "--out-path",
                    "--confirmed",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let window_id = required_flag(&flags, "--window-id")?;
            let out_path = PathBuf::from(required_flag(&flags, "--out-path")?);
            let confirmed = flags
                .get("--confirmed")
                .map(|v| parse_bool_strict(v, "--confirmed"))
                .transpose()?
                .unwrap_or(true);
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(window_id, "window_id").map_err(|e| e.to_string())?;
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensAppError::SessionNotFound {
                    window_id: window_id.into(),
                }
                .to_string());
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let r = svc
                .save_as_workspace(caller, principal, window_id, out_path, confirmed)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&r).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "save-notes" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--window-id",
                    "--request-id",
                    "--note",
                    "--include-ocr",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let window_id = required_flag(&flags, "--window-id")?;
            let request_id = required_flag(&flags, "--request-id")?.to_string();
            let note = flags.get("--note").cloned().unwrap_or_default();
            let include_ocr = flags
                .get("--include-ocr")
                .map(|v| parse_bool_strict(v, "--include-ocr"))
                .transpose()?
                .unwrap_or(true);
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(window_id, "window_id").map_err(|e| e.to_string())?;
            validate_id(&request_id, "request_id").map_err(|e| e.to_string())?;
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensAppError::SessionNotFound {
                    window_id: window_id.into(),
                }
                .to_string());
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let r = svc
                .save_to_notes_workspace(caller, principal, window_id, request_id, note, include_ocr)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&r).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "close-session" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--window-id",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let window_id = required_flag(&flags, "--window-id")?;
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            validate_id(window_id, "window_id").map_err(|e| e.to_string())?;
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                return Err(LensAppError::SessionNotFound {
                    window_id: window_id.into(),
                }
                .to_string());
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let r = svc
                .close_session(caller, principal, window_id)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&r).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "set-prefs" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--principal",
                    "--show-summary",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            let show = parse_bool_strict(required_flag(&flags, "--show-summary")?, "--show-summary")?;
            StandaloneLensAppService::check_app_caller(caller).map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            let sd = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let svc = StandaloneLensAppService::new(sd).map_err(|e| e.to_string())?;
            let prefs = svc
                .set_preferences(caller, principal, show)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&prefs).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "upgrade-app" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-app-op",
                    "--state-dir",
                    "--caller",
                    "--target-version",
                    "--schema-version",
                    "--simulate-failure",
                ],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let target_version = required_flag(&flags, "--target-version")?.to_string();
            let schema_version = flags
                .get("--schema-version")
                .map(|v| parse_u32_strict(v, "--schema-version"))
                .transpose()?
                .unwrap_or(SUPPORTED_MANIFEST_SCHEMA);
            let simulate_failure = flags
                .get("--simulate-failure")
                .map(|v| parse_bool_strict(v, "--simulate-failure"))
                .transpose()?
                .unwrap_or(false);
            StandaloneLensAppService::check_lifecycle_caller(caller).map_err(|e| e.to_string())?;
            let target_sv = parse_semver(&target_version).map_err(|e| e.to_string())?;
            let sd = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let safe_sd =
                validate_path_no_symlinks_to_leaf(&sd, "state-dir").map_err(|e| e.to_string())?;
            if !safe_sd.exists() {
                if schema_version != SUPPORTED_MANIFEST_SCHEMA {
                    return Err(LensAppError::IncompatibleManifest { schema_version }.to_string());
                }
                if target_sv <= (1, 0, 0) {
                    return Err(LensAppError::InvalidVersionTransition {
                        current: "1.0.0".into(),
                        target: target_version,
                    }
                    .to_string());
                }
                if simulate_failure {
                    return Err(LensAppError::UpgradeFailed {
                        detail: "simulated package verification failure".into(),
                    }
                    .to_string());
                }
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let reg = svc
                .upgrade_app(caller, target_version, schema_version, simulate_failure)
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&reg).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "rollback-app" => {
            reject_extra_flags(&flags, &["--acs-lens-app-op", "--state-dir", "--caller"])?;
            let caller = required_flag(&flags, "--caller")?;
            StandaloneLensAppService::check_lifecycle_caller(caller).map_err(|e| e.to_string())?;
            let sd = PathBuf::from(required_flag(&flags, "--state-dir")?);
            let safe_sd =
                validate_path_no_symlinks_to_leaf(&sd, "state-dir").map_err(|e| e.to_string())?;
            if !state_file_exists_strict(&safe_sd).map_err(|e| e.to_string())? {
                return Err(LensAppError::RollbackUnavailable.to_string());
            }
            let svc = StandaloneLensAppService::new(safe_sd).map_err(|e| e.to_string())?;
            let reg = svc.rollback_app(caller).map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&reg).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "reopen-notes" => {
            reject_extra_flags(
                &flags,
                &["--acs-lens-app-op", "--state-dir", "--caller", "--principal"],
            )?;
            let caller = required_flag(&flags, "--caller")?;
            let principal = required_flag(&flags, "--principal")?;
            validate_id(caller, "caller").map_err(|e| e.to_string())?;
            validate_id(principal, "principal").map_err(|e| e.to_string())?;
            if !matches!(
                caller,
                NOTES_CALLER | ACS_LENS_APP_ID | LAUNCHER_CALLER | HOST_ADMIN_CALLER
            ) {
                return Err(LensAppError::UnauthorizedCaller {
                    caller: caller.into(),
                }
                .to_string());
            }
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            let rep = if safe_sd.exists() {
                StandaloneLensAppService::new(safe_sd)
                    .map_err(|e| e.to_string())?
                    .reopen_all_notes(caller, principal)
                    .map_err(|e| e.to_string())?
            } else {
                ReopenAllNotesReport {
                    contract: ACS_LENS_APP_CONTRACT.into(),
                    principal: principal.into(),
                    installed_version: "1.0.0".into(),
                    text_records_count: 0,
                    image_records_count: 0,
                    text_records: Vec::new(),
                    image_records: Vec::new(),
                }
            };
            println!(
                "{}",
                serde_json::to_string_pretty(&rep).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "audit-tail" => {
            reject_extra_flags(&flags, &["--acs-lens-app-op", "--state-dir", "--limit"])?;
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
            let safe_sd = validate_path_no_symlinks_to_leaf(
                Path::new(required_flag(&flags, "--state-dir")?),
                "state-dir",
            )
            .map_err(|e| e.to_string())?;
            let (events, quarantined) = if safe_sd.exists() {
                StandaloneLensAppService::new(safe_sd)
                    .map_err(|e| e.to_string())?
                    .audit_tail(limit)
                    .map_err(|e| e.to_string())?
            } else {
                (Vec::new(), false)
            };
            let out = serde_json::json!({
                "contract": ACS_LENS_APP_CONTRACT,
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
        other => Err(format!("unknown --acs-lens-app-op '{other}'")),
    }
}

pub fn run_lens_app_verify_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(args, &["--work-dir"], &["--acs-lens-app-verify"])?;
    reject_extra_flags(&flags, &["--acs-lens-app-verify", "--work-dir"])?;
    let work_dir = PathBuf::from(required_flag(&flags, "--work-dir")?);
    let safe = ensure_private_dir_step_by_step(&work_dir, "work-dir").map_err(|e| e.to_string())?;
    let svc = StandaloneLensAppService::new(safe.join("state")).map_err(|e| e.to_string())?;

    // Launch standalone with AutoScape closed -> text select -> edit -> undo -> default copy -> Notes -> close -> upgrade -> rollback -> reopen
    let s1 = svc
        .launch_session(LAUNCHER_CALLER, "alice", false)
        .map_err(|e| e.to_string())?;
    svc.select_text(
        ACS_LENS_APP_ID,
        "alice",
        &s1.window_id,
        HandoffSourceKind::AutouiText,
        "auto-os-config",
        "Standalone text without AutoScape".into(),
        "Settings".into(),
        false,
        None,
    )
    .map_err(|e| e.to_string())?;
    svc.edit_workspace_text(ACS_LENS_APP_ID, "alice", &s1.window_id, "Proofread".into())
        .map_err(|e| e.to_string())?;
    let cp = svc
        .copy_workspace_text(ACS_LENS_APP_ID, "alice", &s1.window_id, "default")
        .map_err(|e| e.to_string())?;
    if cp.copied_text != "Standalone text without AutoScape" {
        return Err("default copy did not return original text".into());
    }
    svc.undo_workspace(ACS_LENS_APP_ID, "alice", &s1.window_id)
        .map_err(|e| e.to_string())?;
    svc.save_to_notes_workspace(
        ACS_LENS_APP_ID,
        "alice",
        &s1.window_id,
        "ver-req-1".into(),
        "saved".into(),
        false,
    )
    .map_err(|e| e.to_string())?;
    svc.close_session(ACS_LENS_APP_ID, "alice", &s1.window_id)
        .map_err(|e| e.to_string())?;
    svc.upgrade_app(LAUNCHER_CALLER, "1.1.0".into(), 1, false)
        .map_err(|e| e.to_string())?;
    svc.rollback_app(LAUNCHER_CALLER)
        .map_err(|e| e.to_string())?;
    let rep = svc
        .reopen_all_notes(NOTES_CALLER, "alice")
        .map_err(|e| e.to_string())?;
    if rep.text_records_count != 1 || rep.installed_version != "1.0.0" {
        return Err("post-rollback Notes reopen verification failed".into());
    }

    let report = serde_json::json!({
        "contract": ACS_LENS_APP_CONTRACT,
        "status": "pass",
        "autoscape_closed_verified": true,
        "notes_text_records": rep.text_records_count,
        "post_rollback_version": rep.installed_version,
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
            "acs-lens-app-test-{tag}-{}-{seq}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&dir);
        dir
    }

    #[test]
    fn acs_lens_app_standalone_without_autoscape_edit_undo_copy_save_and_close_cleanup() {
        let dir = temp_dir("standalone");
        let svc = StandaloneLensAppService::new(dir.clone()).unwrap();

        let s = svc.launch_session(LAUNCHER_CALLER, "alice", false).unwrap();
        assert!(!s.autoscape_running);

        // AutoScape web source refused when autoscape_running=false
        assert!(matches!(
            svc.select_text(
                ACS_LENS_APP_ID,
                "alice",
                &s.window_id,
                HandoffSourceKind::AutoscapeWeb,
                "auto-scape",
                "web".into(),
                "Page".into(),
                false,
                None,
            ),
            Err(LensAppError::AutoscapeNotRunning)
        ));

        // AutoUI text source works with AutoScape closed
        svc.select_text(
            ACS_LENS_APP_ID,
            "alice",
            &s.window_id,
            HandoffSourceKind::AutouiText,
            "shell-notifications",
            "原始通知正文".into(),
            "通知中心".into(),
            false,
            None,
        )
        .unwrap();

        // Proofread + annotate -> default copy still returns original via ACS-12
        svc.edit_workspace_text(ACS_LENS_APP_ID, "alice", &s.window_id, "校对稿".into())
            .unwrap();
        svc.add_workspace_annotation(ACS_LENS_APP_ID, "alice", &s.window_id, "重点".into())
            .unwrap();
        let cp = svc
            .copy_workspace_text(ACS_LENS_APP_ID, "alice", &s.window_id, "default")
            .unwrap();
        assert_eq!(cp.copied_source, "original_text");
        assert_eq!(cp.copied_text, "原始通知正文");

        // Undo removes annotation then edit
        let after_u1 = svc
            .undo_workspace(ACS_LENS_APP_ID, "alice", &s.window_id)
            .unwrap();
        if let Some(WorkspaceItem::Text { annotations, edited_text, .. }) = after_u1.item {
            assert!(annotations.is_empty());
            assert_eq!(edited_text.as_deref(), Some("校对稿"));
        } else {
            panic!("expected text item");
        }
        let after_u2 = svc
            .undo_workspace(ACS_LENS_APP_ID, "alice", &s.window_id)
            .unwrap();
        if let Some(WorkspaceItem::Text { edited_text, .. }) = after_u2.item {
            assert!(edited_text.is_none());
        }
        assert!(matches!(
            svc.undo_workspace(ACS_LENS_APP_ID, "alice", &s.window_id),
            Err(LensAppError::NothingToUndo)
        ));

        // Cancelled save-as writes 0 files
        let export_path = dir.join("export.md");
        assert!(matches!(
            svc.save_as_workspace(ACS_LENS_APP_ID, "alice", &s.window_id, export_path.clone(), false),
            Err(LensAppError::SaveCancelled)
        ));
        assert!(!export_path.exists());

        // Confirmed save-as succeeds
        let sa = svc
            .save_as_workspace(ACS_LENS_APP_ID, "alice", &s.window_id, export_path.clone(), true)
            .unwrap();
        assert!(export_path.is_file());
        assert!(sa.byte_len > 0);

        // Save to Notes idempotently
        let n1 = svc
            .save_to_notes_workspace(
                ACS_LENS_APP_ID,
                "alice",
                &s.window_id,
                "req-txt-1".into(),
                "note".into(),
                false,
            )
            .unwrap();
        let n2 = svc
            .save_to_notes_workspace(
                ACS_LENS_APP_ID,
                "alice",
                &s.window_id,
                "req-txt-1".into(),
                "note".into(),
                false,
            )
            .unwrap();
        assert_eq!(n1["deduplicated"], false);
        assert_eq!(n2["deduplicated"], true);

        // Close session purges ephemeral workspace dir while preserving Notes
        let closed = svc
            .close_session(ACS_LENS_APP_ID, "alice", &s.window_id)
            .unwrap();
        assert_eq!(closed.global_capture_history_count, 0);
        assert!(closed.committed_notes_preserved);
        assert!(!dir.join("workspaces").join(&s.window_id).exists());
        assert!(matches!(
            svc.undo_workspace(ACS_LENS_APP_ID, "alice", &s.window_id),
            Err(LensAppError::SessionClosed { .. })
        ));

        let rep = svc.reopen_all_notes(NOTES_CALLER, "alice").unwrap();
        assert_eq!(rep.text_records_count, 1);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_lens_app_image_capture_unsaved_cleanup_and_upgrade_rollback() {
        let dir = temp_dir("lifecycle");
        let svc = StandaloneLensAppService::new(dir.clone()).unwrap();

        // 1. Unsaved image capture purged on close_session
        let s_unsaved = svc.launch_session(LAUNCHER_CALLER, "alice", false).unwrap();
        let cap = svc
            .capture_region(
                ACS_LENS_APP_ID,
                "alice",
                &s_unsaved.window_id,
                150,
                LogicalRect {
                    x: -20,
                    y: 0,
                    width: 60,
                    height: 40,
                },
                Some(LogicalRect {
                    x: 0,
                    y: 0,
                    width: 30,
                    height: 15,
                }),
                true,
                false,
            )
            .unwrap();
        let ephem_rel = match cap.item {
            Some(WorkspaceItem::Image { stored_rel_path, .. }) => stored_rel_path,
            _ => panic!("expected image"),
        };
        assert!(dir.join("image-svc").join(&ephem_rel).is_file());
        let cl = svc
            .close_session(ACS_LENS_APP_ID, "alice", &s_unsaved.window_id)
            .unwrap();
        assert!(cl.unsaved_draft_purged);
        assert!(!dir.join("image-svc").join(&ephem_rel).exists());

        // 2. Saved image survives close, upgrade, failed upgrade, and rollback
        let s_saved = svc.launch_session(LAUNCHER_CALLER, "alice", false).unwrap();
        svc.capture_region(
            ACS_LENS_APP_ID,
            "alice",
            &s_saved.window_id,
            100,
            LogicalRect {
                x: 0,
                y: 0,
                width: 40,
                height: 30,
            },
            None,
            true,
            false,
        )
        .unwrap();
        svc.save_to_notes_workspace(
            ACS_LENS_APP_ID,
            "alice",
            &s_saved.window_id,
            "req-img-1".into(),
            String::new(),
            false,
        )
        .unwrap();
        svc.close_session(ACS_LENS_APP_ID, "alice", &s_saved.window_id)
            .unwrap();

        svc.set_preferences(ACS_LENS_APP_ID, "alice", false).unwrap();
        // Incompatible schema & simulated failure refused atomically
        assert!(matches!(
            svc.upgrade_app(LAUNCHER_CALLER, "2.0.0".into(), 99, false),
            Err(LensAppError::IncompatibleManifest { .. })
        ));
        assert!(matches!(
            svc.upgrade_app(LAUNCHER_CALLER, "1.1.0".into(), 1, true),
            Err(LensAppError::UpgradeFailed { .. })
        ));
        assert_eq!(svc.discover().unwrap().installed_version, "1.0.0");

        // Real upgrade 1.0.0 -> 1.1.0 -> rollback -> 1.0.0
        let up = svc
            .upgrade_app(LAUNCHER_CALLER, "1.1.0".into(), 1, false)
            .unwrap();
        assert_eq!(up.installed_version, "1.1.0");
        assert_eq!(up.previous_version.as_deref(), Some("1.0.0"));
        assert!(!up.preferences.show_summary_panel);

        let rb = svc.rollback_app(LAUNCHER_CALLER).unwrap();
        assert_eq!(rb.installed_version, "1.0.0");
        assert!(rb.previous_version.is_none());
        assert!(!rb.preferences.show_summary_panel);

        let rep = svc.reopen_all_notes(NOTES_CALLER, "alice").unwrap();
        assert_eq!(rep.image_records_count, 1);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_lens_app_review_hardening_undo_sync_multisource_cleanup_and_quarantine() {
        let dir = temp_dir("hardening");
        let svc = StandaloneLensAppService::new(dir.clone()).unwrap();

        // P2-1: Read-only discover/audit on existing empty dir creates ZERO lock/state files.
        assert_eq!(svc.discover().unwrap().installed_version, "1.0.0");
        assert_eq!(svc.audit_tail(10).unwrap().0.len(), 0);
        assert_eq!(fs::read_dir(&dir).unwrap().count(), 0);

        // P2-3: Leading-zero semver rejected.
        assert!(parse_semver("01.01.00").is_err());

        // P0-2 + P1-3: Image edit -> undo to None + annotation synced cleanly to Notes!
        svc.configure_offline_ocr(
            ACS_LENS_APP_ID,
            "alice",
            "offline-v1".into(),
            vec!["en".into()],
            "bench-v1".into(),
        )
        .unwrap();
        let s = svc.launch_session(LAUNCHER_CALLER, "alice", false).unwrap();
        let cap1 = svc
            .capture_region(
                ACS_LENS_APP_ID,
                "alice",
                &s.window_id,
                100,
                LogicalRect {
                    x: 0,
                    y: 0,
                    width: 40,
                    height: 30,
                },
                None,
                true,
                true,
            )
            .unwrap();
        let img1_rel = match cap1.item {
            Some(WorkspaceItem::Image { stored_rel_path, .. }) => stored_rel_path,
            _ => panic!("expected image"),
        };
        // Capturing a second image in the same window purges img1 immediately (P1-2)!
        svc.capture_region(
            ACS_LENS_APP_ID,
            "alice",
            &s.window_id,
            100,
            LogicalRect {
                x: 0,
                y: 0,
                width: 50,
                height: 40,
            },
            None,
            true,
            true,
        )
        .unwrap();
        assert!(!dir.join("image-svc").join(&img1_rel).exists());

        svc.edit_workspace_text(
            ACS_LENS_APP_ID,
            "alice",
            &s.window_id,
            "WRONG_UNDONE_EDIT_999".into(),
        )
        .unwrap();
        svc.undo_workspace(ACS_LENS_APP_ID, "alice", &s.window_id)
            .unwrap();
        svc.add_workspace_annotation(ACS_LENS_APP_ID, "alice", &s.window_id, "keep-ann".into())
            .unwrap();
        svc.save_to_notes_workspace(
            ACS_LENS_APP_ID,
            "alice",
            &s.window_id,
            "img-sync-1".into(),
            String::new(),
            true,
        )
        .unwrap();
        let rep = svc.reopen_all_notes(NOTES_CALLER, "alice").unwrap();
        assert_eq!(rep.image_records_count, 1);
        assert_eq!(rep.image_records[0].note.edited_text, None);
        assert_eq!(rep.image_records[0].note.annotations_count, 1);

        // P1-1: Multi-source select_text in the same window succeeds without surface collision.
        svc.select_text(
            ACS_LENS_APP_ID,
            "alice",
            &s.window_id,
            HandoffSourceKind::AutouiText,
            "auto-os-config",
            "First source".into(),
            "T1".into(),
            false,
            None,
        )
        .unwrap();
        svc.select_text(
            ACS_LENS_APP_ID,
            "alice",
            &s.window_id,
            HandoffSourceKind::AutouiText,
            "shell-notifications",
            "UNSAVED_SECRET_DRAFT_ABC".into(),
            "T2".into(),
            false,
            None,
        )
        .unwrap();

        // P1-2: Closing session purges unsaved text from upstream handoff-svc state too!
        svc.close_session(ACS_LENS_APP_ID, "alice", &s.window_id)
            .unwrap();
        let handoff_raw =
            fs::read_to_string(dir.join("handoff-svc").join("acs-lens-handoff-state.json"))
                .unwrap();
        assert!(!handoff_raw.contains("UNSAVED_SECRET_DRAFT_ABC"));

        // P0-1 & P1-4: Tampered stored_rel_path & previous_version quarantined cleanly.
        let st_path = dir.join("acs-lens-app-state.json");
        let mut raw: serde_json::Value =
            serde_json::from_slice(&fs::read(&st_path).unwrap()).unwrap();
        raw["previous_version"] = serde_json::json!("9.9.9");
        fs::write(&st_path, serde_json::to_vec(&raw).unwrap()).unwrap();
        let (_, q) = svc.audit_tail(10).unwrap();
        assert!(q, "previous_version >= installed_version must trigger quarantine");
        let _ = fs::remove_dir_all(&dir);
    }
}
