//! PLAN-133 (ACS-06): Scoped File Picker, Save-As, Open-With, Least-Privilege
//! Object Reference Grants & Draft-First Share Service (`acs.fileshare/1`).
//!
//! Design invariants:
//! - Only user-selected regular object(s) receive opaque, CSPRNG-randomized,
//!   principal-bound, TTL-expiring `FileObjectGrant` references — parent
//!   directories and sibling files are NEVER granted (`parent_dir_granted == false`),
//!   and `grant_id` never hashes the hidden host filesystem path.
//! - Cancel outcomes (`pick_files`, `save_file`, `open_with`, `cancel_share_draft`)
//!   mint zero grants, leave existing files untouched, and clean staged data.
//! - Expired (`grant_expired`, including clock regression `now_ms < created_at_ms`)
//!   and revoked (`grant_revoked`) grants fail closed across read, write,
//!   open-with, Explorer reveal, and share draft creation.
//! - `open_with` mints a fresh target-scoped `ReadOnly` grant for the selected
//!   installed handler (source caller cannot use target's handoff grant).
//! - Share to `017-chat` or `015-notes` ALWAYS lands in `PendingUserConfirmation`
//!   first (zero auto-send / zero auto-save). Originating source apps are
//!   strictly blocked from self-confirming (`self_confirm_denied`, even when
//!   `source_app == target_app`); unrelated principals receive `principal_mismatch`;
//!   only target/host confirmation verifies staged SHA-256 integrity, commits an
//!   independent durable copy, saves state BEFORE cleaning staging (with full
//!   rollback on error), clears finalized captions, and rejects double-confirm.
//! - All operations enforce full ancestor-to-leaf symlink & `..` rejection,
//!   Unix inode/dev TOCTOU verification, `0o700`/`0o600` private state perms,
//!   kernel `File::try_lock()`, bounded eviction, `.corrupt.bak` forensic
//!   preservation, principal-scoped `inspect_status`, and content-free audit.

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fmt;
use std::fs::{File, OpenOptions, TryLockError};
use std::io::{ErrorKind, Read, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

pub const ACS_FILESHARE_CONTRACT: &str = "acs.fileshare/1";
const MAX_OBJECT_BYTES: u64 = 16 * 1024 * 1024; // 16 MiB per granted object
const MAX_STATE_FILE_BYTES: u64 = 2 * 1024 * 1024;
const MAX_AUDIT_ENTRIES: usize = 512;
const MAX_STORED_GRANTS: usize = 256;
const MAX_STORED_DRAFTS: usize = 256;
const MAX_COMMITTED_IDS: usize = 512;
const MIN_GRANT_TTL_MS: u64 = 1_000;
const MAX_GRANT_TTL_MS: u64 = 3_600_000;
const DEFAULT_GRANT_TTL_MS: u64 = 300_000;
const DEFAULT_DRAFT_TTL_MS: u64 = 600_000;
const MAX_CAPTION_LEN: usize = 2048;
const MAX_ATTACHMENTS_PER_DRAFT: usize = 16;
const DEFAULT_LOCK_TIMEOUT: Duration = Duration::from_secs(5);
static TMP_SEQ: AtomicU64 = AtomicU64::new(1);

// ---------------------------------------------------------------------------
// Core Types & Errors
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum GrantMode {
    ReadOnly,
    WriteSingleTarget,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PickMode {
    Single,
    Multiple,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum DraftState {
    PendingUserConfirmation,
    Confirmed,
    Cancelled,
    Expired,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum FileShareError {
    InvalidPrincipal { detail: String },
    InvalidRequest { detail: String },
    PlatformUnavailable { detail: String },
    PathViolation { detail: String },
    FilterMismatch { display_name: String, extension: String },
    GrantNotFound,
    PrincipalMismatch,
    WrongGrantMode { expected: String, actual: String },
    GrantExpired,
    GrantRevoked,
    ParentDirNotGranted,
    HandlerUnavailable { app_id: String },
    UnsupportedHandler { app_id: String, extension: String },
    DraftNotFound,
    SelfConfirmDenied { source_app: String, target_app: String },
    DraftExpired,
    DraftAlreadyFinalized { state: String },
    CorruptStore { detail: String },
    LockTimeout,
    IoError { detail: String },
}

impl FileShareError {
    pub fn error_code(&self) -> &'static str {
        match self {
            FileShareError::InvalidPrincipal { .. } => "invalid_principal",
            FileShareError::InvalidRequest { .. } => "invalid_request",
            FileShareError::PlatformUnavailable { .. } => "platform_unavailable",
            FileShareError::PathViolation { .. } => "path_violation",
            FileShareError::FilterMismatch { .. } => "filter_mismatch",
            FileShareError::GrantNotFound => "grant_not_found",
            FileShareError::PrincipalMismatch => "principal_mismatch",
            FileShareError::WrongGrantMode { .. } => "wrong_grant_mode",
            FileShareError::GrantExpired => "grant_expired",
            FileShareError::GrantRevoked => "grant_revoked",
            FileShareError::ParentDirNotGranted => "parent_dir_not_granted",
            FileShareError::HandlerUnavailable { .. } => "handler_unavailable",
            FileShareError::UnsupportedHandler { .. } => "unsupported_handler",
            FileShareError::DraftNotFound => "draft_not_found",
            FileShareError::SelfConfirmDenied { .. } => "self_confirm_denied",
            FileShareError::DraftExpired => "draft_expired",
            FileShareError::DraftAlreadyFinalized { .. } => "draft_already_finalized",
            FileShareError::CorruptStore { .. } => "corrupt_store",
            FileShareError::LockTimeout => "lock_timeout",
            FileShareError::IoError { .. } => "io_error",
        }
    }
}

impl fmt::Display for FileShareError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.error_code())
    }
}

impl std::error::Error for FileShareError {}

/// Internal host-owned grant record. `canonical_path` is strictly internal and
/// NEVER serialized into caller-facing `GrantView` or audit logs.
#[derive(Clone, Serialize, Deserialize)]
struct StoredGrant {
    grant_id: String,
    principal: String,
    mode: GrantMode,
    canonical_path: String,
    display_name: String,
    extension: String,
    mime_type: String,
    created_at_ms: u64,
    expires_at_ms: u64,
    revoked: bool,
    parent_dir_granted: bool,
}

impl fmt::Debug for StoredGrant {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("StoredGrant")
            .field("grant_id", &self.grant_id)
            .field("principal", &self.principal)
            .field("mode", &self.mode)
            .field("canonical_path", &"[REDACTED]")
            .field("display_name", &self.display_name)
            .field("expires_at_ms", &self.expires_at_ms)
            .field("revoked", &self.revoked)
            .field("parent_dir_granted", &self.parent_dir_granted)
            .finish()
    }
}

/// Caller-facing least-privilege object reference (opaque `grant_id` + safe
/// basename metadata; never exposes full host filesystem paths or parent dirs).
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct GrantView {
    pub grant_id: String,
    pub principal: String,
    pub mode: GrantMode,
    pub display_name: String,
    pub extension: String,
    pub mime_type: String,
    pub expires_at_ms: u64,
    pub parent_dir_granted: bool,
}

impl From<&StoredGrant> for GrantView {
    fn from(g: &StoredGrant) -> Self {
        Self {
            grant_id: g.grant_id.clone(),
            principal: g.principal.clone(),
            mode: g.mode,
            display_name: g.display_name.clone(),
            extension: g.extension.clone(),
            mime_type: g.mime_type.clone(),
            expires_at_ms: g.expires_at_ms,
            parent_dir_granted: false,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct OpenWithHandler {
    pub app_id: String,
    pub display_name: String,
    pub supported_extensions: Vec<String>,
    pub supported_mimes: Vec<String>,
    pub installed: bool,
    pub enabled: bool,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "outcome", rename_all = "snake_case")]
pub enum PickResult {
    Granted { grants: Vec<GrantView> },
    Cancelled { reason: String },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "outcome", rename_all = "snake_case")]
pub enum SaveResult {
    Granted { grant: GrantView },
    Cancelled { reason: String },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "outcome", rename_all = "snake_case")]
pub enum OpenWithResult {
    Dispatched {
        target_app_id: String,
        handoff_grant: GrantView,
    },
    Cancelled {
        reason: String,
    },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ExplorerRevealAction {
    pub explorer_app_id: String,
    pub display_name: String,
    pub caller_parent_dir_granted: bool,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct DraftAttachment {
    pub attachment_id: String,
    pub display_name: String,
    pub mime_type: String,
    pub byte_len: u64,
    pub sha256: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub staged_rel_path: Option<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct StoredDraft {
    draft_id: String,
    source_app: String,
    target_app: String,
    destination: String,
    caption: String,
    state: DraftState,
    created_at_ms: u64,
    expires_at_ms: u64,
    attachments: Vec<DraftAttachment>,
    committed_rel_path: Option<String>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ShareDraftView {
    pub contract: String,
    pub draft_id: String,
    pub source_app: String,
    pub target_app: String,
    pub destination: String,
    pub state: DraftState,
    pub expires_at_ms: u64,
    pub attachment_count: usize,
    pub attachments: Vec<DraftAttachmentSummary>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct DraftAttachmentSummary {
    pub attachment_id: String,
    pub display_name: String,
    pub mime_type: String,
    pub byte_len: u64,
    pub sha256: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ShareCommitReceipt {
    pub contract: String,
    pub draft_id: String,
    pub source_app: String,
    pub target_app: String,
    pub confirmed_by: String,
    pub destination: String,
    pub attachment_count: usize,
    pub committed_at_ms: u64,
}

/// Content-free audit entry: NEVER contains raw file paths, file bytes, or captions.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct FileShareAuditEntry {
    pub seq: u64,
    pub ts_ms: u64,
    pub op: String,
    pub caller: String,
    pub target_app: Option<String>,
    pub outcome_code: String,
    pub ref_hash: Option<String>,
    pub object_count: usize,
}

#[derive(Clone, Serialize, Deserialize)]
struct PersistedState {
    next_grant_seq: u64,
    next_draft_seq: u64,
    next_audit_seq: u64,
    grants: BTreeMap<String, StoredGrant>,
    drafts: BTreeMap<String, StoredDraft>,
    committed_chat_ids: Vec<String>,
    committed_notes_ids: Vec<String>,
    audit: Vec<FileShareAuditEntry>,
}

impl Default for PersistedState {
    fn default() -> Self {
        Self {
            next_grant_seq: 1,
            next_draft_seq: 1,
            next_audit_seq: 1,
            grants: BTreeMap::new(),
            drafts: BTreeMap::new(),
            committed_chat_ids: Vec::new(),
            committed_notes_ids: Vec::new(),
            audit: Vec::new(),
        }
    }
}

pub enum PickerDialogOutcome {
    Selected(Vec<PathBuf>),
    Cancelled,
    PlatformUnavailable(String),
}

pub enum SaveDialogOutcome {
    Confirmed(PathBuf),
    Cancelled,
    PlatformUnavailable(String),
}

pub enum OpenWithChoice {
    Selected { target_app_id: String },
    Cancelled,
}

// ---------------------------------------------------------------------------
// Helpers: CSPRNG Entropy, Validation, Safe FS, Symlink Rejection & Locking
// ---------------------------------------------------------------------------

fn sha256_hex(bytes: &[u8]) -> String {
    let mut h = Sha256::new();
    h.update(bytes);
    let d = h.finalize();
    let mut out = String::with_capacity(64);
    for b in d {
        out.push_str(&format!("{b:02x}"));
    }
    out
}

fn ref_hash_12(id: &str) -> String {
    format!("sha256:{}", &sha256_hex(id.as_bytes())[..12])
}

/// Generates 128 bits (32 hex chars) of unpredictable entropy from OS CSPRNG
/// (`/dev/urandom` on Unix; mixed `RandomState` + process/time/seq fallback on
/// non-Unix) so `grant_id` and `draft_id` are never predictable or reversible.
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
        h1.write_u64(TMP_SEQ.fetch_add(1, Ordering::Relaxed));
        h1.write_u32(std::process::id());
        let a = h1.finish().to_le_bytes();
        let mut h2 = RandomState::new().build_hasher();
        h2.write_u64(
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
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

fn validate_principal(raw: &str) -> Result<String, FileShareError> {
    let trimmed = raw.trim();
    if trimmed.is_empty()
        || trimmed.len() > 64
        || !trimmed
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
    {
        return Err(FileShareError::InvalidPrincipal {
            detail: "principal must be 1..=64 ASCII [A-Za-z0-9._-]".to_string(),
        });
    }
    Ok(trimmed.to_string())
}

fn validate_id_token(id: &str) -> bool {
    !id.is_empty()
        && id.len() <= 96
        && id
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_'))
}

fn clamp_ttl(ttl_ms: Option<u64>, default_ms: u64) -> Result<u64, FileShareError> {
    let ttl = ttl_ms.unwrap_or(default_ms);
    if !(MIN_GRANT_TTL_MS..=MAX_GRANT_TTL_MS).contains(&ttl) {
        return Err(FileShareError::InvalidRequest {
            detail: format!("ttl_ms must be in {MIN_GRANT_TTL_MS}..={MAX_GRANT_TTL_MS}"),
        });
    }
    Ok(ttl)
}

fn compute_expiry(now_ms: u64, ttl_ms: u64) -> Result<u64, FileShareError> {
    now_ms
        .checked_add(ttl_ms)
        .ok_or_else(|| FileShareError::InvalidRequest {
            detail: "now_ms + ttl_ms overflow".to_string(),
        })
}

fn detect_extension_and_mime(path: &Path) -> (String, String) {
    let ext = path
        .extension()
        .and_then(|s| s.to_str())
        .map(|s| s.to_ascii_lowercase())
        .unwrap_or_default();
    let mime = match ext.as_str() {
        "epub" => "application/epub+zip",
        "pdf" => "application/pdf",
        "md" => "text/markdown",
        "txt" => "text/plain",
        "html" | "htm" => "text/html",
        "png" => "image/png",
        "gif" => "image/gif",
        "webp" => "image/webp",
        "jpg" | "jpeg" => "image/jpeg",
        "svg" => "image/svg+xml",
        "json" => "application/json",
        _ => "application/octet-stream",
    };
    (ext, mime.to_string())
}

/// Strictly validates the leaf file name without silently trimming whitespace
/// (preventing whitespace-trim symlink bypasses on Save-As targets).
fn safe_display_name(path: &Path) -> Result<String, FileShareError> {
    let name = path
        .file_name()
        .and_then(|s| s.to_str())
        .ok_or_else(|| FileShareError::PathViolation {
            detail: "missing safe basename".to_string(),
        })?;
    if name.is_empty()
        || name != name.trim()
        || name == "."
        || name == ".."
        || name.contains('/')
        || name.contains('\\')
        || name.chars().any(|c| c.is_control())
    {
        return Err(FileShareError::PathViolation {
            detail: "invalid basename".to_string(),
        });
    }
    Ok(name.to_string())
}

/// Validates an arbitrary host path is absolute, has a normal file leaf (not
/// bare `/`), has NO `..` (`Component::ParentDir`), and has NO symlink at ANY
/// component from root to leaf.
fn validate_absolute_path_no_symlinks(path: &Path, must_exist_file: bool) -> Result<PathBuf, FileShareError> {
    if !path.is_absolute() {
        return Err(FileShareError::PathViolation {
            detail: "path must be absolute".to_string(),
        });
    }
    if path.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(FileShareError::PathViolation {
            detail: "path must not contain '..'".to_string(),
        });
    }
    // Reject bare root `/` and validate exact basename upfront (no silent trimming!)
    let fname = safe_display_name(path)?;

    let comps: Vec<Component<'_>> = path.components().collect();
    let mut cur = PathBuf::new();
    let mut saw_normal = false;
    for (idx, comp) in comps.iter().enumerate() {
        let is_last = idx + 1 == comps.len();
        cur.push(comp);
        if matches!(comp, Component::RootDir | Component::Prefix(_)) {
            continue;
        }
        if matches!(comp, Component::Normal(_)) {
            saw_normal = true;
        }
        match std::fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() {
                    return Err(FileShareError::PathViolation {
                        detail: "symlink component rejected".to_string(),
                    });
                }
                if !is_last {
                    if !meta.file_type().is_dir() {
                        return Err(FileShareError::PathViolation {
                            detail: "non-directory intermediate component".to_string(),
                        });
                    }
                } else if !meta.file_type().is_file() {
                    return Err(FileShareError::PathViolation {
                        detail: "target must be a regular file".to_string(),
                    });
                }
            }
            Err(e) if e.kind() == ErrorKind::NotFound => {
                if is_last && !must_exist_file {
                    continue;
                }
                return Err(FileShareError::PathViolation {
                    detail: "target or parent does not exist".to_string(),
                });
            }
            Err(_) => {
                return Err(FileShareError::PathViolation {
                    detail: "unable to stat path component".to_string(),
                });
            }
        }
    }
    if !saw_normal {
        return Err(FileShareError::PathViolation {
            detail: "path must point to a file, not root".to_string(),
        });
    }
    if must_exist_file {
        std::fs::canonicalize(path).map_err(|_| FileShareError::PathViolation {
            detail: "failed to canonicalize file".to_string(),
        })
    } else {
        let parent = path.parent().ok_or_else(|| FileShareError::PathViolation {
            detail: "target missing parent directory".to_string(),
        })?;
        let canon_parent = std::fs::canonicalize(parent).map_err(|_| FileShareError::PathViolation {
            detail: "parent directory must exist".to_string(),
        })?;
        Ok(canon_parent.join(fname))
    }
}

/// Validates ALL existing ancestor components of `dir` (from root/prefix down
/// to `dir`), rejecting `..` and symlinks at every ancestor depth.
fn validate_dir_ancestors_no_symlinks(dir: &Path, label: &str) -> Result<(), FileShareError> {
    if dir.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(FileShareError::PathViolation {
            detail: format!("{label} must not contain '..'"),
        });
    }
    let mut cur = PathBuf::new();
    for comp in dir.components() {
        cur.push(comp);
        if matches!(comp, Component::RootDir | Component::Prefix(_)) {
            continue;
        }
        match std::fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                    return Err(FileShareError::PathViolation {
                        detail: format!("{label} contains symlink or non-directory ancestor"),
                    });
                }
            }
            Err(e) if e.kind() == ErrorKind::NotFound => break,
            Err(e) => {
                return Err(FileShareError::IoError {
                    detail: format!("stat {label}: {e}"),
                });
            }
        }
    }
    Ok(())
}

fn validate_path_under_root_no_symlinks(
    root: &Path,
    target: &Path,
    expect_dir_leaf: bool,
) -> Result<(), FileShareError> {
    validate_dir_ancestors_no_symlinks(root, "state_dir")?;
    if target.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(FileShareError::PathViolation {
            detail: "path must not contain '..'".to_string(),
        });
    }
    let rel = target.strip_prefix(root).map_err(|_| FileShareError::PathViolation {
        detail: "path escapes state_dir".to_string(),
    })?;
    let comps: Vec<Component<'_>> = rel.components().collect();
    let mut cur = root.to_path_buf();
    for (idx, comp) in comps.iter().enumerate() {
        let is_last = idx + 1 == comps.len();
        match comp {
            Component::Normal(seg) => cur.push(seg),
            Component::CurDir => continue,
            _ => {
                return Err(FileShareError::PathViolation {
                    detail: "invalid relative component".to_string(),
                });
            }
        }
        match std::fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() {
                    return Err(FileShareError::PathViolation {
                        detail: "symlink rejected inside state_dir".to_string(),
                    });
                }
                if !is_last || expect_dir_leaf {
                    if !meta.file_type().is_dir() {
                        return Err(FileShareError::PathViolation {
                            detail: "non-directory intermediate inside state_dir".to_string(),
                        });
                    }
                } else if !meta.file_type().is_file() {
                    return Err(FileShareError::PathViolation {
                        detail: "non-regular file inside state_dir".to_string(),
                    });
                }
            }
            Err(e) if e.kind() == ErrorKind::NotFound => {}
            Err(e) => {
                return Err(FileShareError::IoError {
                    detail: format!("stat state path: {e}"),
                });
            }
        }
    }
    Ok(())
}

fn ensure_private_dir_entry(cur: &Path) -> Result<(), FileShareError> {
    match std::fs::symlink_metadata(cur) {
        Ok(meta) => {
            if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                return Err(FileShareError::PathViolation {
                    detail: "symlink or non-dir inside state_dir".to_string(),
                });
            }
        }
        Err(e) if e.kind() == ErrorKind::NotFound => {
            #[cfg(unix)]
            {
                use std::os::unix::fs::DirBuilderExt;
                let mut b = std::fs::DirBuilder::new();
                b.mode(0o700);
                match b.create(cur) {
                    Ok(()) => {}
                    Err(err) if err.kind() == ErrorKind::AlreadyExists => {
                        // Re-stat to prove racing creator did not place a symlink
                        let meta = std::fs::symlink_metadata(cur).map_err(|e2| {
                            FileShareError::IoError {
                                detail: format!("re-stat dir: {e2}"),
                            }
                        })?;
                        if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                            return Err(FileShareError::PathViolation {
                                detail: "racing symlink detected on dir create".to_string(),
                            });
                        }
                    }
                    Err(err) => {
                        return Err(FileShareError::IoError {
                            detail: format!("create private dir: {err}"),
                        });
                    }
                }
            }
            #[cfg(not(unix))]
            match std::fs::create_dir(cur) {
                Ok(()) => {}
                Err(err) if err.kind() == ErrorKind::AlreadyExists => {
                    let meta = std::fs::symlink_metadata(cur).map_err(|e2| {
                        FileShareError::IoError {
                            detail: format!("re-stat dir: {e2}"),
                        }
                    })?;
                    if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                        return Err(FileShareError::PathViolation {
                            detail: "racing symlink detected on dir create".to_string(),
                        });
                    }
                }
                Err(err) => {
                    return Err(FileShareError::IoError {
                        detail: format!("create dir: {err}"),
                    });
                }
            }
        }
        Err(e) => {
            return Err(FileShareError::IoError {
                detail: format!("stat subdir: {e}"),
            });
        }
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(cur, std::fs::Permissions::from_mode(0o700)).map_err(|e| {
            FileShareError::IoError {
                detail: format!("chmod 0700 dir: {e}"),
            }
        })?;
    }
    Ok(())
}

fn create_private_dir_all(root: &Path, dir: &Path) -> Result<(), FileShareError> {
    validate_path_under_root_no_symlinks(root, dir, true)?;
    let rel = dir.strip_prefix(root).map_err(|_| FileShareError::PathViolation {
        detail: "dir escapes state_dir".to_string(),
    })?;
    let mut cur = root.to_path_buf();
    ensure_private_dir_entry(&cur)?;
    for comp in rel.components() {
        let Component::Normal(seg) = comp else {
            continue;
        };
        cur.push(seg);
        ensure_private_dir_entry(&cur)?;
    }
    Ok(())
}

fn safe_remove_dir_under_root(root: &Path, dir: &Path) {
    if validate_path_under_root_no_symlinks(root, dir, true).is_err() {
        return;
    }
    if let Ok(meta) = std::fs::symlink_metadata(dir) {
        if meta.file_type().is_dir() && !meta.file_type().is_symlink() {
            let _ = std::fs::remove_dir_all(dir);
        }
    }
}

/// Opens `path` and verifies via Unix inode/dev equality against `symlink_metadata`
/// that no symlink swap occurred between stat and open, enforcing `max_bytes`.
fn read_regular_bounded(path: &Path, max_bytes: u64) -> Result<Vec<u8>, FileShareError> {
    let sym_meta = std::fs::symlink_metadata(path).map_err(|e| FileShareError::IoError {
        detail: format!("stat file: {e}"),
    })?;
    if !sym_meta.file_type().is_file() {
        return Err(FileShareError::PathViolation {
            detail: "target is symlink or non-regular file".to_string(),
        });
    }
    if sym_meta.len() > max_bytes {
        return Err(FileShareError::InvalidRequest {
            detail: format!("file exceeds max size {max_bytes}"),
        });
    }
    let f = File::open(path).map_err(|e| FileShareError::IoError {
        detail: format!("open file: {e}"),
    })?;
    let fd_meta = f.metadata().map_err(|e| FileShareError::IoError {
        detail: format!("fstat file: {e}"),
    })?;
    if !fd_meta.file_type().is_file() {
        return Err(FileShareError::PathViolation {
            detail: "opened descriptor is not a regular file".to_string(),
        });
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if fd_meta.ino() != sym_meta.ino() || fd_meta.dev() != sym_meta.dev() {
            return Err(FileShareError::PathViolation {
                detail: "file identity changed between stat and open (TOCTOU)".to_string(),
            });
        }
    }
    let mut out = Vec::with_capacity(fd_meta.len().min(max_bytes) as usize);
    f.take(max_bytes + 1)
        .read_to_end(&mut out)
        .map_err(|e| FileShareError::IoError {
            detail: format!("read file: {e}"),
        })?;
    if out.len() as u64 > max_bytes {
        return Err(FileShareError::InvalidRequest {
            detail: format!("file exceeded max size {max_bytes}"),
        });
    }
    Ok(out)
}

fn atomic_write_bytes(path: &Path, bytes: &[u8], private_mode: bool) -> Result<(), FileShareError> {
    let parent = path.parent().ok_or_else(|| FileShareError::PathViolation {
        detail: "missing parent directory".to_string(),
    })?;
    if let Ok(meta) = std::fs::symlink_metadata(path) {
        if meta.file_type().is_symlink() || !meta.file_type().is_file() {
            return Err(FileShareError::PathViolation {
                detail: "target is symlink or non-regular file".to_string(),
            });
        }
    }
    let fname = path
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("obj");
    let seq = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(".{fname}.tmp-{}-{seq}", std::process::id()));
    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    if private_mode {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    #[cfg(not(unix))]
    let _ = private_mode;
    let mut f = opts.open(&tmp).map_err(|e| FileShareError::IoError {
        detail: format!("create tmp: {e}"),
    })?;
    #[cfg(unix)]
    if private_mode {
        use std::os::unix::fs::PermissionsExt;
        if let Err(e) = f.set_permissions(std::fs::Permissions::from_mode(0o600)) {
            drop(f);
            let _ = std::fs::remove_file(&tmp);
            return Err(FileShareError::IoError {
                detail: format!("chmod 0600 tmp: {e}"),
            });
        }
    }
    if let Err(e) = f.write_all(bytes).and_then(|_| f.sync_all()) {
        drop(f);
        let _ = std::fs::remove_file(&tmp);
        return Err(FileShareError::IoError {
            detail: format!("write/sync tmp: {e}"),
        });
    }
    drop(f);
    if let Err(e) = std::fs::rename(&tmp, path) {
        let _ = std::fs::remove_file(&tmp);
        return Err(FileShareError::IoError {
            detail: format!("rename tmp: {e}"),
        });
    }
    Ok(())
}

struct StateLockGuard {
    _file: File,
}

impl StateLockGuard {
    fn acquire(state_dir: &Path, timeout: Duration) -> Result<Self, FileShareError> {
        create_private_dir_all(state_dir, state_dir)?;
        let lock_path = state_dir.join("state.lock");
        validate_path_under_root_no_symlinks(state_dir, &lock_path, false)?;
        let mut opts = OpenOptions::new();
        opts.read(true).write(true).create(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opts.mode(0o600);
        }
        let file = opts.open(&lock_path).map_err(|e| FileShareError::IoError {
            detail: format!("open state.lock: {e}"),
        })?;
        // Verify opened lock file matches non-symlink path via inode/dev and enforce 0o600
        let sym_meta = std::fs::symlink_metadata(&lock_path).map_err(|e| FileShareError::IoError {
            detail: format!("stat state.lock: {e}"),
        })?;
        let fd_meta = file.metadata().map_err(|e| FileShareError::IoError {
            detail: format!("fstat state.lock: {e}"),
        })?;
        if !sym_meta.file_type().is_file() || !fd_meta.file_type().is_file() {
            return Err(FileShareError::PathViolation {
                detail: "state.lock is symlink or non-regular file".to_string(),
            });
        }
        #[cfg(unix)]
        {
            use std::os::unix::fs::{MetadataExt, PermissionsExt};
            if fd_meta.ino() != sym_meta.ino() || fd_meta.dev() != sym_meta.dev() {
                return Err(FileShareError::PathViolation {
                    detail: "state.lock changed between open and stat".to_string(),
                });
            }
            file.set_permissions(std::fs::Permissions::from_mode(0o600))
                .map_err(|e| FileShareError::IoError {
                    detail: format!("chmod 0600 state.lock: {e}"),
                })?;
        }
        let deadline = Instant::now() + timeout;
        loop {
            match file.try_lock() {
                Ok(()) => return Ok(Self { _file: file }),
                Err(TryLockError::WouldBlock) => {
                    if Instant::now() >= deadline {
                        return Err(FileShareError::LockTimeout);
                    }
                    std::thread::sleep(Duration::from_millis(10));
                }
                Err(TryLockError::Error(e)) => {
                    return Err(FileShareError::IoError {
                        detail: format!("lock error: {e}"),
                    });
                }
            }
        }
    }
}

pub fn builtin_open_with_handlers() -> BTreeMap<String, OpenWithHandler> {
    BTreeMap::from([
        (
            "018-book-reader".to_string(),
            OpenWithHandler {
                app_id: "018-book-reader".to_string(),
                display_name: "Auto Reader".to_string(),
                supported_extensions: vec!["epub".into(), "pdf".into()],
                supported_mimes: vec!["application/epub+zip".into(), "application/pdf".into()],
                installed: true,
                enabled: true,
            },
        ),
        (
            "auto-scape".to_string(),
            OpenWithHandler {
                app_id: "auto-scape".to_string(),
                display_name: "AutoScape Browser".to_string(),
                supported_extensions: vec!["html".into(), "htm".into(), "pdf".into(), "svg".into()],
                supported_mimes: vec![
                    "text/html".into(),
                    "application/pdf".into(),
                    "image/svg+xml".into(),
                ],
                installed: true,
                enabled: true,
            },
        ),
        (
            "015-notes".to_string(),
            OpenWithHandler {
                app_id: "015-notes".to_string(),
                display_name: "Auto Notes".to_string(),
                supported_extensions: vec!["md".into(), "txt".into()],
                supported_mimes: vec!["text/markdown".into(), "text/plain".into()],
                installed: true,
                enabled: true,
            },
        ),
        (
            "017-chat".to_string(),
            OpenWithHandler {
                app_id: "017-chat".to_string(),
                display_name: "Auto Chat".to_string(),
                supported_extensions: vec![
                    "pdf".into(),
                    "png".into(),
                    "jpg".into(),
                    "txt".into(),
                    "md".into(),
                    "epub".into(),
                ],
                supported_mimes: vec![
                    "application/pdf".into(),
                    "image/png".into(),
                    "image/jpeg".into(),
                    "text/plain".into(),
                    "text/markdown".into(),
                    "application/epub+zip".into(),
                ],
                installed: true,
                enabled: true,
            },
        ),
    ])
}

// ---------------------------------------------------------------------------
// ACS-06 File & Share Service (`acs.fileshare/1`)
// ---------------------------------------------------------------------------

pub struct FileShareService {
    state_dir: PathBuf,
    handlers: BTreeMap<String, OpenWithHandler>,
}

impl FileShareService {
    pub fn new(state_dir: PathBuf) -> Result<Self, FileShareError> {
        validate_path_under_root_no_symlinks(&state_dir, &state_dir, true)?;
        create_private_dir_all(&state_dir, &state_dir)?;
        Ok(Self {
            state_dir,
            handlers: builtin_open_with_handlers(),
        })
    }

    fn state_path(&self) -> PathBuf {
        self.state_dir.join("fileshare-state.json")
    }

    fn staged_dir(&self) -> PathBuf {
        self.state_dir.join("staged")
    }

    fn committed_dir(&self, target_app: &str) -> PathBuf {
        self.state_dir.join("committed").join(target_app)
    }

    fn backup_corrupt_state(&self, path: &Path, bytes: &[u8], detail: String) -> FileShareError {
        let bak = PathBuf::from(format!("{}.corrupt.bak", path.display()));
        if validate_path_under_root_no_symlinks(&self.state_dir, &bak, false).is_ok() {
            let _ = atomic_write_bytes(&bak, bytes, true);
        }
        FileShareError::CorruptStore { detail }
    }

    fn validate_loaded_state(&self, state: &PersistedState) -> Result<(), String> {
        for (k, g) in &state.grants {
            if !validate_id_token(k) || k != &g.grant_id || g.parent_dir_granted {
                return Err("grant invariant violated".to_string());
            }
            if validate_principal(&g.principal).is_err() {
                return Err("grant principal invalid".to_string());
            }
        }
        for (k, d) in &state.drafts {
            if !validate_id_token(k) || k != &d.draft_id {
                return Err("draft id invariant violated".to_string());
            }
            if validate_principal(&d.source_app).is_err()
                || !matches!(d.target_app.as_str(), "017-chat" | "015-notes")
            {
                return Err("draft principal invariant violated".to_string());
            }
            for att in &d.attachments {
                if !validate_id_token(&att.attachment_id) {
                    return Err("attachment id invalid".to_string());
                }
                if let Some(ref rel) = att.staged_rel_path {
                    let p = Path::new(rel);
                    if p.is_absolute()
                        || p.components().any(|c| matches!(c, Component::ParentDir))
                        || !rel.starts_with("staged/")
                    {
                        return Err("invalid staged_rel_path".to_string());
                    }
                }
            }
        }
        Ok(())
    }

    fn load_state_locked(&self) -> Result<PersistedState, FileShareError> {
        let p = self.state_path();
        validate_path_under_root_no_symlinks(&self.state_dir, &p, false)?;
        match std::fs::symlink_metadata(&p) {
            Ok(_) => {}
            Err(e) if e.kind() == ErrorKind::NotFound => return Ok(PersistedState::default()),
            Err(e) => {
                return Err(FileShareError::IoError {
                    detail: format!("stat state: {e}"),
                });
            }
        }
        let bytes = read_regular_bounded(&p, MAX_STATE_FILE_BYTES)?;
        let state: PersistedState = match serde_json::from_slice(&bytes) {
            Ok(s) => s,
            Err(e) => {
                return Err(self.backup_corrupt_state(
                    &p,
                    &bytes,
                    format!("invalid state JSON (backed up to .corrupt.bak): {e}"),
                ));
            }
        };
        if let Err(detail) = self.validate_loaded_state(&state) {
            return Err(self.backup_corrupt_state(
                &p,
                &bytes,
                format!("state invariant failed (backed up to .corrupt.bak): {detail}"),
            ));
        }
        Ok(state)
    }

    /// Prunes oldest expired/revoked grants, finalized/expired drafts, and
    /// committed ID histories to guarantee persisted state stays strictly
    /// within `MAX_STATE_FILE_BYTES`.
    fn prune_state_locked(&self, state: &mut PersistedState, now_ms: u64) {
        // 1. Prune expired/revoked grants beyond MAX_STORED_GRANTS
        if state.grants.len() > MAX_STORED_GRANTS {
            let mut candidates: Vec<(u64, String)> = state
                .grants
                .iter()
                .filter(|(_, g)| g.revoked || now_ms >= g.expires_at_ms)
                .map(|(id, g)| (g.created_at_ms, id.clone()))
                .collect();
            candidates.sort_by_key(|(ts, _)| *ts);
            let excess = state.grants.len().saturating_sub(MAX_STORED_GRANTS);
            for (_, id) in candidates.into_iter().take(excess) {
                state.grants.remove(&id);
            }
        }
        // 2. Prune finalized or expired drafts beyond MAX_STORED_DRAFTS (cleaning any expired staging)
        if state.drafts.len() > MAX_STORED_DRAFTS {
            let mut candidates: Vec<(u64, String, bool)> = state
                .drafts
                .iter()
                .filter(|(_, d)| {
                    d.state != DraftState::PendingUserConfirmation || now_ms >= d.expires_at_ms
                })
                .map(|(id, d)| {
                    let is_pending_expired =
                        d.state == DraftState::PendingUserConfirmation && now_ms >= d.expires_at_ms;
                    (d.created_at_ms, id.clone(), is_pending_expired)
                })
                .collect();
            candidates.sort_by_key(|(ts, _, _)| *ts);
            let excess = state.drafts.len().saturating_sub(MAX_STORED_DRAFTS);
            for (_, id, needs_stage_cleanup) in candidates.into_iter().take(excess) {
                if needs_stage_cleanup {
                    safe_remove_dir_under_root(&self.state_dir, &self.staged_dir().join(&id));
                }
                state.drafts.remove(&id);
            }
        }
        // 3. Bound committed ID rings
        if state.committed_chat_ids.len() > MAX_COMMITTED_IDS {
            let drain = state.committed_chat_ids.len() - MAX_COMMITTED_IDS;
            state.committed_chat_ids.drain(0..drain);
        }
        if state.committed_notes_ids.len() > MAX_COMMITTED_IDS {
            let drain = state.committed_notes_ids.len() - MAX_COMMITTED_IDS;
            state.committed_notes_ids.drain(0..drain);
        }
    }

    fn save_state_locked(&self, state: &mut PersistedState, now_ms: u64) -> Result<(), FileShareError> {
        self.prune_state_locked(state, now_ms);
        let p = self.state_path();
        validate_path_under_root_no_symlinks(&self.state_dir, &p, false)?;
        let bytes = serde_json::to_vec_pretty(state).map_err(|e| FileShareError::IoError {
            detail: format!("serialize state: {e}"),
        })?;
        if bytes.len() as u64 > MAX_STATE_FILE_BYTES {
            return Err(FileShareError::InvalidRequest {
                detail: "persisted state size cap exceeded".to_string(),
            });
        }
        atomic_write_bytes(&p, &bytes, true)
    }

    fn push_audit(
        state: &mut PersistedState,
        ts_ms: u64,
        op: &str,
        caller: &str,
        target_app: Option<&str>,
        outcome_code: &str,
        ref_id: Option<&str>,
        object_count: usize,
    ) {
        let seq = state.next_audit_seq;
        state.next_audit_seq += 1;
        state.audit.push(FileShareAuditEntry {
            seq,
            ts_ms,
            op: op.to_string(),
            caller: caller.to_string(),
            target_app: target_app.map(str::to_string),
            outcome_code: outcome_code.to_string(),
            ref_hash: ref_id.map(ref_hash_12),
            object_count,
        });
        if state.audit.len() > MAX_AUDIT_ENTRIES {
            let drain = state.audit.len() - MAX_AUDIT_ENTRIES;
            state.audit.drain(0..drain);
        }
    }

    fn mint_grant_locked(
        state: &mut PersistedState,
        principal: &str,
        mode: GrantMode,
        canon_path: &Path,
        now_ms: u64,
        ttl_ms: u64,
    ) -> Result<StoredGrant, FileShareError> {
        let expires_at_ms = compute_expiry(now_ms, ttl_ms)?;
        let seq = state.next_grant_seq;
        state.next_grant_seq += 1;
        let display_name = safe_display_name(canon_path)?;
        let (extension, mime_type) = detect_extension_and_mime(canon_path);
        // 128 bits of CSPRNG entropy — zero path material hashed into grant_id
        let grant_id = format!("fg-{seq}-{}", random_hex_128());
        let g = StoredGrant {
            grant_id: grant_id.clone(),
            principal: principal.to_string(),
            mode,
            canonical_path: canon_path.to_string_lossy().to_string(),
            display_name,
            extension,
            mime_type,
            created_at_ms: now_ms,
            expires_at_ms,
            revoked: false,
            parent_dir_granted: false,
        };
        state.grants.insert(grant_id, g.clone());
        Ok(g)
    }

    fn verify_grant_locked<'a>(
        state: &'a PersistedState,
        caller: &str,
        grant_id: &str,
        expected_mode: Option<GrantMode>,
        now_ms: u64,
    ) -> Result<&'a StoredGrant, FileShareError> {
        let Some(g) = state.grants.get(grant_id) else {
            return Err(FileShareError::GrantNotFound);
        };
        if g.principal != caller {
            return Err(FileShareError::PrincipalMismatch);
        }
        if g.revoked {
            return Err(FileShareError::GrantRevoked);
        }
        // Fail closed on both expiry and backwards clock regression
        if now_ms < g.created_at_ms || now_ms >= g.expires_at_ms {
            return Err(FileShareError::GrantExpired);
        }
        if let Some(want) = expected_mode {
            if g.mode != want {
                return Err(FileShareError::WrongGrantMode {
                    expected: format!("{want:?}").to_ascii_lowercase(),
                    actual: format!("{:?}", g.mode).to_ascii_lowercase(),
                });
            }
        }
        Ok(g)
    }

    // -----------------------------------------------------------------------
    // 1. File Picker & Save-As
    // -----------------------------------------------------------------------

    pub fn pick_files(
        &self,
        caller: &str,
        mode: PickMode,
        allowed_extensions: &[String],
        ttl_ms: Option<u64>,
        now_ms: u64,
        dialog: PickerDialogOutcome,
    ) -> Result<PickResult, FileShareError> {
        let caller = validate_principal(caller)?;
        let ttl = clamp_ttl(ttl_ms, DEFAULT_GRANT_TTL_MS)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        match dialog {
            PickerDialogOutcome::Cancelled => {
                Self::push_audit(&mut state, now_ms, "pick_files", &caller, None, "cancelled", None, 0);
                self.save_state_locked(&mut state, now_ms)?;
                Ok(PickResult::Cancelled {
                    reason: "user_cancelled".to_string(),
                })
            }
            PickerDialogOutcome::PlatformUnavailable(detail) => {
                Self::push_audit(
                    &mut state,
                    now_ms,
                    "pick_files",
                    &caller,
                    None,
                    "platform_unavailable",
                    None,
                    0,
                );
                self.save_state_locked(&mut state, now_ms)?;
                Err(FileShareError::PlatformUnavailable { detail })
            }
            PickerDialogOutcome::Selected(paths) => {
                if paths.is_empty() {
                    return Err(FileShareError::InvalidRequest {
                        detail: "selected paths must be non-empty".to_string(),
                    });
                }
                if mode == PickMode::Single && paths.len() > 1 {
                    return Err(FileShareError::InvalidRequest {
                        detail: "single pick mode received multiple paths".to_string(),
                    });
                }
                let allowed_norm: BTreeSet<String> = allowed_extensions
                    .iter()
                    .map(|e| e.trim().trim_start_matches('.').to_ascii_lowercase())
                    .filter(|e| !e.is_empty())
                    .collect();

                let mut canonicals = Vec::with_capacity(paths.len());
                for p in &paths {
                    let canon = match validate_absolute_path_no_symlinks(p, true) {
                        Ok(c) => c,
                        Err(e) => {
                            Self::push_audit(&mut state, now_ms, "pick_files", &caller, None, e.error_code(), None, 0);
                            let _ = self.save_state_locked(&mut state, now_ms);
                            return Err(e);
                        }
                    };
                    let (ext, _) = detect_extension_and_mime(&canon);
                    if !allowed_norm.is_empty() && !allowed_norm.contains(&ext) {
                        let dname = safe_display_name(&canon)?;
                        Self::push_audit(
                            &mut state,
                            now_ms,
                            "pick_files",
                            &caller,
                            None,
                            "filter_mismatch",
                            None,
                            0,
                        );
                        self.save_state_locked(&mut state, now_ms)?;
                        return Err(FileShareError::FilterMismatch {
                            display_name: dname,
                            extension: ext,
                        });
                    }
                    canonicals.push(canon);
                }

                let mut views = Vec::with_capacity(canonicals.len());
                for canon in canonicals {
                    let g = Self::mint_grant_locked(
                        &mut state,
                        &caller,
                        GrantMode::ReadOnly,
                        &canon,
                        now_ms,
                        ttl,
                    )?;
                    views.push(GrantView::from(&g));
                }
                let first_id = views.first().map(|g| g.grant_id.as_str());
                Self::push_audit(
                    &mut state,
                    now_ms,
                    "pick_files",
                    &caller,
                    None,
                    "granted",
                    first_id,
                    views.len(),
                );
                self.save_state_locked(&mut state, now_ms)?;
                Ok(PickResult::Granted { grants: views })
            }
        }
    }

    pub fn save_file(
        &self,
        caller: &str,
        ttl_ms: Option<u64>,
        now_ms: u64,
        dialog: SaveDialogOutcome,
    ) -> Result<SaveResult, FileShareError> {
        let caller = validate_principal(caller)?;
        let ttl = clamp_ttl(ttl_ms, DEFAULT_GRANT_TTL_MS)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        match dialog {
            SaveDialogOutcome::Cancelled => {
                Self::push_audit(&mut state, now_ms, "save_file", &caller, None, "cancelled", None, 0);
                self.save_state_locked(&mut state, now_ms)?;
                Ok(SaveResult::Cancelled {
                    reason: "user_cancelled".to_string(),
                })
            }
            SaveDialogOutcome::PlatformUnavailable(detail) => {
                Self::push_audit(
                    &mut state,
                    now_ms,
                    "save_file",
                    &caller,
                    None,
                    "platform_unavailable",
                    None,
                    0,
                );
                self.save_state_locked(&mut state, now_ms)?;
                Err(FileShareError::PlatformUnavailable { detail })
            }
            SaveDialogOutcome::Confirmed(target) => {
                let canon = match validate_absolute_path_no_symlinks(&target, false) {
                    Ok(c) => c,
                    Err(e) => {
                        Self::push_audit(&mut state, now_ms, "save_file", &caller, None, e.error_code(), None, 0);
                        let _ = self.save_state_locked(&mut state, now_ms);
                        return Err(e);
                    }
                };
                let g = Self::mint_grant_locked(
                    &mut state,
                    &caller,
                    GrantMode::WriteSingleTarget,
                    &canon,
                    now_ms,
                    ttl,
                )?;
                let view = GrantView::from(&g);
                Self::push_audit(
                    &mut state,
                    now_ms,
                    "save_file",
                    &caller,
                    None,
                    "granted",
                    Some(&view.grant_id),
                    1,
                );
                self.save_state_locked(&mut state, now_ms)?;
                Ok(SaveResult::Granted { grant: view })
            }
        }
    }

    // -----------------------------------------------------------------------
    // 2. Scoped Object Read / Write / Sibling Refusal / Revoke / Reveal
    // -----------------------------------------------------------------------

    pub fn read_granted_object(
        &self,
        caller: &str,
        grant_id: &str,
        now_ms: u64,
    ) -> Result<(GrantView, Vec<u8>), FileShareError> {
        let caller = validate_principal(caller)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        let g = match Self::verify_grant_locked(
            &state,
            &caller,
            grant_id,
            Some(GrantMode::ReadOnly),
            now_ms,
        ) {
            Ok(g) => g.clone(),
            Err(e) => {
                Self::push_audit(&mut state, now_ms, "read_object", &caller, None, e.error_code(), Some(grant_id), 0);
                let _ = self.save_state_locked(&mut state, now_ms);
                return Err(e);
            }
        };
        let target = PathBuf::from(&g.canonical_path);
        let live_canon = match validate_absolute_path_no_symlinks(&target, true) {
            Ok(c) => c,
            Err(e) => {
                Self::push_audit(&mut state, now_ms, "read_object", &caller, None, e.error_code(), Some(grant_id), 0);
                let _ = self.save_state_locked(&mut state, now_ms);
                return Err(e);
            }
        };
        if live_canon.to_string_lossy() != g.canonical_path {
            Self::push_audit(&mut state, now_ms, "read_object", &caller, None, "path_violation", Some(grant_id), 0);
            let _ = self.save_state_locked(&mut state, now_ms);
            return Err(FileShareError::PathViolation {
                detail: "granted object path changed since mint".to_string(),
            });
        }
        let bytes = read_regular_bounded(&live_canon, MAX_OBJECT_BYTES)?;
        Self::push_audit(&mut state, now_ms, "read_object", &caller, None, "ok", Some(grant_id), 1);
        self.save_state_locked(&mut state, now_ms)?;
        Ok((GrantView::from(&g), bytes))
    }

    /// Explicitly refuses any attempt to traverse out of a single-object grant
    /// (ReadOnly or WriteSingleTarget) to a sibling file or parent directory.
    pub fn attempt_sibling_access(
        &self,
        caller: &str,
        grant_id: &str,
        _relative_sibling: &str,
        now_ms: u64,
    ) -> Result<(), FileShareError> {
        let caller = validate_principal(caller)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        if let Err(e) = Self::verify_grant_locked(&state, &caller, grant_id, None, now_ms) {
            Self::push_audit(&mut state, now_ms, "sibling_access", &caller, None, e.error_code(), Some(grant_id), 0);
            let _ = self.save_state_locked(&mut state, now_ms);
            return Err(e);
        }
        Self::push_audit(
            &mut state,
            now_ms,
            "sibling_access",
            &caller,
            None,
            "parent_dir_not_granted",
            Some(grant_id),
            0,
        );
        self.save_state_locked(&mut state, now_ms)?;
        Err(FileShareError::ParentDirNotGranted)
    }

    pub fn write_granted_target(
        &self,
        caller: &str,
        grant_id: &str,
        bytes: &[u8],
        now_ms: u64,
    ) -> Result<GrantView, FileShareError> {
        let caller = validate_principal(caller)?;
        if bytes.len() as u64 > MAX_OBJECT_BYTES {
            return Err(FileShareError::InvalidRequest {
                detail: format!("payload exceeds max size {MAX_OBJECT_BYTES}"),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        let g = match Self::verify_grant_locked(
            &state,
            &caller,
            grant_id,
            Some(GrantMode::WriteSingleTarget),
            now_ms,
        ) {
            Ok(g) => g.clone(),
            Err(e) => {
                Self::push_audit(&mut state, now_ms, "write_target", &caller, None, e.error_code(), Some(grant_id), 0);
                let _ = self.save_state_locked(&mut state, now_ms);
                return Err(e);
            }
        };
        let target = PathBuf::from(&g.canonical_path);
        let live_canon = match validate_absolute_path_no_symlinks(&target, false) {
            Ok(c) => c,
            Err(e) => {
                Self::push_audit(&mut state, now_ms, "write_target", &caller, None, e.error_code(), Some(grant_id), 0);
                let _ = self.save_state_locked(&mut state, now_ms);
                return Err(e);
            }
        };
        if live_canon.to_string_lossy() != g.canonical_path {
            Self::push_audit(&mut state, now_ms, "write_target", &caller, None, "path_violation", Some(grant_id), 0);
            let _ = self.save_state_locked(&mut state, now_ms);
            return Err(FileShareError::PathViolation {
                detail: "save target path changed since mint".to_string(),
            });
        }
        atomic_write_bytes(&live_canon, bytes, false)?;
        Self::push_audit(&mut state, now_ms, "write_target", &caller, None, "ok", Some(grant_id), 1);
        self.save_state_locked(&mut state, now_ms)?;
        Ok(GrantView::from(&g))
    }

    pub fn revoke_grant(
        &self,
        caller: &str,
        grant_id: &str,
        now_ms: u64,
    ) -> Result<(), FileShareError> {
        let caller = validate_principal(caller)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        let Some(g) = state.grants.get_mut(grant_id) else {
            Self::push_audit(&mut state, now_ms, "revoke_grant", &caller, None, "grant_not_found", Some(grant_id), 0);
            let _ = self.save_state_locked(&mut state, now_ms);
            return Err(FileShareError::GrantNotFound);
        };
        if caller != "desktop-host" && g.principal != caller {
            Self::push_audit(&mut state, now_ms, "revoke_grant", &caller, None, "principal_mismatch", Some(grant_id), 0);
            let _ = self.save_state_locked(&mut state, now_ms);
            return Err(FileShareError::PrincipalMismatch);
        }
        g.revoked = true;
        Self::push_audit(&mut state, now_ms, "revoke_grant", &caller, None, "revoked", Some(grant_id), 1);
        self.save_state_locked(&mut state, now_ms)
    }

    pub fn reveal_in_explorer(
        &self,
        caller: &str,
        grant_id: &str,
        now_ms: u64,
    ) -> Result<ExplorerRevealAction, FileShareError> {
        let caller = validate_principal(caller)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        let g = match Self::verify_grant_locked(&state, &caller, grant_id, None, now_ms) {
            Ok(g) => g.clone(),
            Err(e) => {
                Self::push_audit(&mut state, now_ms, "reveal_in_explorer", &caller, Some("027-file-manager"), e.error_code(), Some(grant_id), 0);
                let _ = self.save_state_locked(&mut state, now_ms);
                return Err(e);
            }
        };
        Self::push_audit(
            &mut state,
            now_ms,
            "reveal_in_explorer",
            &caller,
            Some("027-file-manager"),
            "dispatched",
            Some(grant_id),
            1,
        );
        self.save_state_locked(&mut state, now_ms)?;
        Ok(ExplorerRevealAction {
            explorer_app_id: "027-file-manager".to_string(),
            display_name: g.display_name,
            caller_parent_dir_granted: false,
        })
    }

    // -----------------------------------------------------------------------
    // 3. Open-With Handler Discovery & Scoped Handoff
    // -----------------------------------------------------------------------

    pub fn list_open_with_handlers(
        &self,
        caller: &str,
        grant_id: &str,
        now_ms: u64,
    ) -> Result<Vec<OpenWithHandler>, FileShareError> {
        let caller = validate_principal(caller)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let state = self.load_state_locked()?;
        let g = Self::verify_grant_locked(&state, &caller, grant_id, Some(GrantMode::ReadOnly), now_ms)?;
        let matching: Vec<OpenWithHandler> = self
            .handlers
            .values()
            .filter(|h| {
                h.installed
                    && h.enabled
                    && (h.supported_extensions.iter().any(|e| e == &g.extension)
                        || h.supported_mimes.iter().any(|m| m == &g.mime_type))
            })
            .cloned()
            .collect();
        Ok(matching)
    }

    pub fn open_with(
        &self,
        caller: &str,
        source_grant_id: &str,
        choice: OpenWithChoice,
        handoff_ttl_ms: Option<u64>,
        now_ms: u64,
    ) -> Result<OpenWithResult, FileShareError> {
        let caller = validate_principal(caller)?;
        let ttl = clamp_ttl(handoff_ttl_ms, DEFAULT_GRANT_TTL_MS)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        let src = match Self::verify_grant_locked(
            &state,
            &caller,
            source_grant_id,
            Some(GrantMode::ReadOnly),
            now_ms,
        ) {
            Ok(g) => g.clone(),
            Err(e) => {
                Self::push_audit(&mut state, now_ms, "open_with", &caller, None, e.error_code(), Some(source_grant_id), 0);
                let _ = self.save_state_locked(&mut state, now_ms);
                return Err(e);
            }
        };
        match choice {
            OpenWithChoice::Cancelled => {
                Self::push_audit(
                    &mut state,
                    now_ms,
                    "open_with",
                    &caller,
                    None,
                    "cancelled",
                    Some(source_grant_id),
                    0,
                );
                self.save_state_locked(&mut state, now_ms)?;
                Ok(OpenWithResult::Cancelled {
                    reason: "user_cancelled".to_string(),
                })
            }
            OpenWithChoice::Selected { target_app_id } => {
                let target_app = validate_principal(&target_app_id)?;
                let Some(handler) = self.handlers.get(&target_app) else {
                    Self::push_audit(&mut state, now_ms, "open_with", &caller, Some(&target_app), "handler_unavailable", Some(source_grant_id), 0);
                    let _ = self.save_state_locked(&mut state, now_ms);
                    return Err(FileShareError::HandlerUnavailable { app_id: target_app });
                };
                if !handler.installed || !handler.enabled {
                    Self::push_audit(&mut state, now_ms, "open_with", &caller, Some(&target_app), "handler_unavailable", Some(source_grant_id), 0);
                    let _ = self.save_state_locked(&mut state, now_ms);
                    return Err(FileShareError::HandlerUnavailable { app_id: target_app });
                }
                let supports = handler.supported_extensions.iter().any(|e| e == &src.extension)
                    || handler.supported_mimes.iter().any(|m| m == &src.mime_type);
                if !supports {
                    Self::push_audit(&mut state, now_ms, "open_with", &caller, Some(&target_app), "unsupported_handler", Some(source_grant_id), 0);
                    let _ = self.save_state_locked(&mut state, now_ms);
                    return Err(FileShareError::UnsupportedHandler {
                        app_id: target_app,
                        extension: src.extension,
                    });
                }
                let canon = match validate_absolute_path_no_symlinks(Path::new(&src.canonical_path), true) {
                    Ok(c) => c,
                    Err(e) => {
                        Self::push_audit(&mut state, now_ms, "open_with", &caller, Some(&target_app), e.error_code(), Some(source_grant_id), 0);
                        let _ = self.save_state_locked(&mut state, now_ms);
                        return Err(e);
                    }
                };
                let handoff = Self::mint_grant_locked(
                    &mut state,
                    &target_app,
                    GrantMode::ReadOnly,
                    &canon,
                    now_ms,
                    ttl,
                )?;
                let view = GrantView::from(&handoff);
                Self::push_audit(
                    &mut state,
                    now_ms,
                    "open_with",
                    &caller,
                    Some(&target_app),
                    "dispatched",
                    Some(&view.grant_id),
                    1,
                );
                self.save_state_locked(&mut state, now_ms)?;
                Ok(OpenWithResult::Dispatched {
                    target_app_id: target_app,
                    handoff_grant: view,
                })
            }
        }
    }

    // -----------------------------------------------------------------------
    // 4. Draft-First Share (Chat & Notes) — User Confirmation Mandatory!
    // -----------------------------------------------------------------------

    pub fn create_share_draft(
        &self,
        source_app: &str,
        target_app: &str,
        destination: &str,
        caption: &str,
        grant_ids: &[String],
        ttl_ms: Option<u64>,
        now_ms: u64,
    ) -> Result<ShareDraftView, FileShareError> {
        let source_app = validate_principal(source_app)?;
        let target_app = validate_principal(target_app)?;
        if !matches!(target_app.as_str(), "017-chat" | "015-notes") {
            return Err(FileShareError::HandlerUnavailable { app_id: target_app });
        }
        let dest = destination.trim();
        if dest.is_empty() || dest.len() > 128 || dest.chars().any(|c| c.is_control()) {
            return Err(FileShareError::InvalidRequest {
                detail: "invalid share destination".to_string(),
            });
        }
        if caption.len() > MAX_CAPTION_LEN {
            return Err(FileShareError::InvalidRequest {
                detail: format!("caption exceeds {MAX_CAPTION_LEN} bytes"),
            });
        }
        if grant_ids.is_empty() && caption.trim().is_empty() {
            return Err(FileShareError::InvalidRequest {
                detail: "share draft requires at least one attachment grant or non-empty caption"
                    .to_string(),
            });
        }
        if grant_ids.len() > MAX_ATTACHMENTS_PER_DRAFT {
            return Err(FileShareError::InvalidRequest {
                detail: format!("too many attachments (max {MAX_ATTACHMENTS_PER_DRAFT})"),
            });
        }
        let ttl = clamp_ttl(ttl_ms, DEFAULT_DRAFT_TTL_MS)?;
        let expires_at_ms = compute_expiry(now_ms, ttl)?;

        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        // Verify ALL source grants before creating any staged files
        let mut verified_sources = Vec::with_capacity(grant_ids.len());
        for gid in grant_ids {
            let g = match Self::verify_grant_locked(
                &state,
                &source_app,
                gid,
                Some(GrantMode::ReadOnly),
                now_ms,
            ) {
                Ok(g) => g.clone(),
                Err(e) => {
                    Self::push_audit(&mut state, now_ms, "create_share_draft", &source_app, Some(&target_app), e.error_code(), Some(gid), 0);
                    let _ = self.save_state_locked(&mut state, now_ms);
                    return Err(e);
                }
            };
            let canon = match validate_absolute_path_no_symlinks(Path::new(&g.canonical_path), true) {
                Ok(c) => c,
                Err(e) => {
                    Self::push_audit(&mut state, now_ms, "create_share_draft", &source_app, Some(&target_app), e.error_code(), Some(gid), 0);
                    let _ = self.save_state_locked(&mut state, now_ms);
                    return Err(e);
                }
            };
            if canon.to_string_lossy() != g.canonical_path {
                Self::push_audit(&mut state, now_ms, "create_share_draft", &source_app, Some(&target_app), "path_violation", Some(gid), 0);
                let _ = self.save_state_locked(&mut state, now_ms);
                return Err(FileShareError::PathViolation {
                    detail: "granted source changed since mint".to_string(),
                });
            }
            let bytes = read_regular_bounded(&canon, MAX_OBJECT_BYTES)?;
            verified_sources.push((g, bytes));
        }

        let seq = state.next_draft_seq;
        state.next_draft_seq += 1;
        // 128 bits of CSPRNG entropy so draft_ids are never predictable/enumerable
        let draft_id = format!("sd-{seq}-{}", random_hex_128());

        // Stage immutable attachment snapshots in private `staged/<draft_id>/`
        let draft_stage_dir = self.staged_dir().join(&draft_id);
        create_private_dir_all(&self.state_dir, &draft_stage_dir)?;
        let mut attachments = Vec::with_capacity(verified_sources.len());
        for (idx, (g, bytes)) in verified_sources.into_iter().enumerate() {
            let att_id = format!("att-{}", idx + 1);
            let rel_path = format!("staged/{draft_id}/{att_id}.bin");
            let full_path = self.state_dir.join(&rel_path);
            if let Err(e) = validate_path_under_root_no_symlinks(&self.state_dir, &full_path, false)
                .and_then(|()| atomic_write_bytes(&full_path, &bytes, true))
            {
                safe_remove_dir_under_root(&self.state_dir, &draft_stage_dir);
                return Err(e);
            }
            attachments.push(DraftAttachment {
                attachment_id: att_id,
                display_name: g.display_name,
                mime_type: g.mime_type,
                byte_len: bytes.len() as u64,
                sha256: sha256_hex(&bytes),
                staged_rel_path: Some(rel_path),
            });
        }

        let draft = StoredDraft {
            draft_id: draft_id.clone(),
            source_app: source_app.clone(),
            target_app: target_app.clone(),
            destination: dest.to_string(),
            caption: caption.to_string(),
            state: DraftState::PendingUserConfirmation,
            created_at_ms: now_ms,
            expires_at_ms,
            attachments,
            committed_rel_path: None,
        };
        let view = Self::draft_view(&draft);
        state.drafts.insert(draft_id.clone(), draft);
        Self::push_audit(
            &mut state,
            now_ms,
            "create_share_draft",
            &source_app,
            Some(&target_app),
            "pending_user_confirmation",
            Some(&draft_id),
            view.attachment_count,
        );
        if let Err(e) = self.save_state_locked(&mut state, now_ms) {
            safe_remove_dir_under_root(&self.state_dir, &draft_stage_dir);
            return Err(e);
        }
        Ok(view)
    }

    /// Commits a pending share draft ONLY when confirmed by the target app (if
    /// distinct from `source_app`) or `desktop-host` with `user_confirmed == true`.
    /// Originating source apps are strictly blocked from self-confirming even
    /// when `source_app == target_app` (`self_confirm_denied`).
    pub fn confirm_share_draft(
        &self,
        confirmer: &str,
        draft_id: &str,
        user_confirmed: bool,
        now_ms: u64,
    ) -> Result<ShareCommitReceipt, FileShareError> {
        let confirmer = validate_principal(confirmer)?;
        if !user_confirmed {
            return Err(FileShareError::InvalidRequest {
                detail: "user_confirmed must be true to commit a share draft".to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        let Some(draft_snapshot) = state.drafts.get(draft_id).cloned() else {
            return Err(FileShareError::DraftNotFound);
        };

        // 1. Check self-confirm FIRST so `source_app == target_app` cannot bypass user confirmation!
        if confirmer == draft_snapshot.source_app && confirmer != "desktop-host" {
            Self::push_audit(
                &mut state,
                now_ms,
                "confirm_share_draft",
                &confirmer,
                Some(&draft_snapshot.target_app),
                "self_confirm_denied",
                Some(draft_id),
                0,
            );
            self.save_state_locked(&mut state, now_ms)?;
            return Err(FileShareError::SelfConfirmDenied {
                source_app: draft_snapshot.source_app,
                target_app: draft_snapshot.target_app,
            });
        }
        // 2. Unrelated third party receives PrincipalMismatch without leaking source/target apps
        if confirmer != draft_snapshot.target_app && confirmer != "desktop-host" {
            Self::push_audit(
                &mut state,
                now_ms,
                "confirm_share_draft",
                &confirmer,
                None,
                "principal_mismatch",
                Some(draft_id),
                0,
            );
            self.save_state_locked(&mut state, now_ms)?;
            return Err(FileShareError::PrincipalMismatch);
        }

        if draft_snapshot.state != DraftState::PendingUserConfirmation {
            return Err(FileShareError::DraftAlreadyFinalized {
                state: format!("{:?}", draft_snapshot.state).to_ascii_lowercase(),
            });
        }

        let stage_dir = self.staged_dir().join(draft_id);

        if now_ms < draft_snapshot.created_at_ms || now_ms >= draft_snapshot.expires_at_ms {
            if let Some(d) = state.drafts.get_mut(draft_id) {
                d.state = DraftState::Expired;
                d.caption.clear();
                for att in &mut d.attachments {
                    att.staged_rel_path = None;
                }
            }
            Self::push_audit(
                &mut state,
                now_ms,
                "confirm_share_draft",
                &confirmer,
                Some(&draft_snapshot.target_app),
                "draft_expired",
                Some(draft_id),
                0,
            );
            // Save state BEFORE removing staging dir!
            self.save_state_locked(&mut state, now_ms)?;
            safe_remove_dir_under_root(&self.state_dir, &stage_dir);
            return Err(FileShareError::DraftExpired);
        }

        // Persist durable target copy with full SHA-256 & byte-length verification + rollback
        let target_commit_dir = self.committed_dir(&draft_snapshot.target_app).join(draft_id);
        create_private_dir_all(&self.state_dir, &target_commit_dir)?;
        let mut committed_attachments = Vec::with_capacity(draft_snapshot.attachments.len());
        for att in &draft_snapshot.attachments {
            let Some(ref staged_rel) = att.staged_rel_path else {
                safe_remove_dir_under_root(&self.state_dir, &target_commit_dir);
                return Err(FileShareError::CorruptStore {
                    detail: "missing staged attachment".to_string(),
                });
            };
            let src_path = self.state_dir.join(staged_rel);
            let bytes = match validate_path_under_root_no_symlinks(&self.state_dir, &src_path, false)
                .and_then(|()| read_regular_bounded(&src_path, MAX_OBJECT_BYTES))
            {
                Ok(b) => b,
                Err(e) => {
                    safe_remove_dir_under_root(&self.state_dir, &target_commit_dir);
                    return Err(e);
                }
            };
            // Verify staged bytes match exact length & SHA-256 recorded at draft creation!
            if bytes.len() as u64 != att.byte_len || sha256_hex(&bytes) != att.sha256 {
                safe_remove_dir_under_root(&self.state_dir, &target_commit_dir);
                return Err(FileShareError::CorruptStore {
                    detail: "staged attachment integrity mismatch".to_string(),
                });
            }
            let dst_path = target_commit_dir.join(format!("{}.bin", att.attachment_id));
            if let Err(e) = validate_path_under_root_no_symlinks(&self.state_dir, &dst_path, false)
                .and_then(|()| atomic_write_bytes(&dst_path, &bytes, true))
            {
                safe_remove_dir_under_root(&self.state_dir, &target_commit_dir);
                return Err(e);
            }
            committed_attachments.push(serde_json::json!({
                "attachment_id": att.attachment_id,
                "display_name": att.display_name,
                "mime_type": att.mime_type,
                "byte_len": att.byte_len,
                "sha256": att.sha256,
            }));
        }

        let record_path = target_commit_dir.join("record.json");
        let record_doc = serde_json::json!({
            "contract": ACS_FILESHARE_CONTRACT,
            "draft_id": draft_id,
            "source_app": draft_snapshot.source_app,
            "target_app": draft_snapshot.target_app,
            "confirmed_by": confirmer,
            "destination": draft_snapshot.destination,
            "caption": draft_snapshot.caption,
            "committed_at_ms": now_ms,
            "attachments": committed_attachments,
        });
        if let Err(e) = validate_path_under_root_no_symlinks(&self.state_dir, &record_path, false)
            .and_then(|()| {
                atomic_write_bytes(
                    &record_path,
                    serde_json::to_string_pretty(&record_doc).unwrap().as_bytes(),
                    true,
                )
            })
        {
            safe_remove_dir_under_root(&self.state_dir, &target_commit_dir);
            return Err(e);
        }

        if let Some(d) = state.drafts.get_mut(draft_id) {
            d.state = DraftState::Confirmed;
            d.caption.clear();
            for att in &mut d.attachments {
                att.staged_rel_path = None;
            }
            d.committed_rel_path = Some(format!("committed/{}/{draft_id}/record.json", d.target_app));
        }
        if draft_snapshot.target_app == "017-chat" {
            state.committed_chat_ids.push(draft_id.to_string());
        } else if draft_snapshot.target_app == "015-notes" {
            state.committed_notes_ids.push(draft_id.to_string());
        }
        Self::push_audit(
            &mut state,
            now_ms,
            "confirm_share_draft",
            &confirmer,
            Some(&draft_snapshot.target_app),
            "confirmed",
            Some(draft_id),
            draft_snapshot.attachments.len(),
        );
        // Save state BEFORE removing staging dir; rollback committed dir if save fails!
        if let Err(e) = self.save_state_locked(&mut state, now_ms) {
            safe_remove_dir_under_root(&self.state_dir, &target_commit_dir);
            return Err(e);
        }
        safe_remove_dir_under_root(&self.state_dir, &stage_dir);

        Ok(ShareCommitReceipt {
            contract: ACS_FILESHARE_CONTRACT.to_string(),
            draft_id: draft_id.to_string(),
            source_app: draft_snapshot.source_app,
            target_app: draft_snapshot.target_app,
            confirmed_by: confirmer,
            destination: draft_snapshot.destination,
            attachment_count: draft_snapshot.attachments.len(),
            committed_at_ms: now_ms,
        })
    }

    pub fn cancel_share_draft(
        &self,
        caller: &str,
        draft_id: &str,
        now_ms: u64,
    ) -> Result<ShareDraftView, FileShareError> {
        let caller = validate_principal(caller)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;

        let Some(draft) = state.drafts.get(draft_id).cloned() else {
            return Err(FileShareError::DraftNotFound);
        };
        if caller != draft.source_app && caller != draft.target_app && caller != "desktop-host" {
            Self::push_audit(&mut state, now_ms, "cancel_share_draft", &caller, None, "principal_mismatch", Some(draft_id), 0);
            let _ = self.save_state_locked(&mut state, now_ms);
            return Err(FileShareError::PrincipalMismatch);
        }
        if draft.state != DraftState::PendingUserConfirmation {
            return Err(FileShareError::DraftAlreadyFinalized {
                state: format!("{:?}", draft.state).to_ascii_lowercase(),
            });
        }
        let d_mut = state.drafts.get_mut(draft_id).unwrap();
        d_mut.state = DraftState::Cancelled;
        d_mut.caption.clear();
        for att in &mut d_mut.attachments {
            att.staged_rel_path = None;
        }
        let view = Self::draft_view(d_mut);
        Self::push_audit(
            &mut state,
            now_ms,
            "cancel_share_draft",
            &caller,
            Some(&view.target_app),
            "cancelled",
            Some(draft_id),
            0,
        );
        // Save state BEFORE removing staging dir!
        self.save_state_locked(&mut state, now_ms)?;
        safe_remove_dir_under_root(&self.state_dir, &self.staged_dir().join(draft_id));
        Ok(view)
    }

    /// Principal-scoped status inspection: `desktop-host` sees global state;
    /// non-host callers see ONLY their own grants, drafts, committed target
    /// items, and audit entries (zero cross-principal metadata leakage).
    pub fn inspect_status(
        &self,
        caller: &str,
        now_ms: u64,
    ) -> Result<serde_json::Value, FileShareError> {
        let caller = validate_principal(caller)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let state = self.load_state_locked()?;
        let is_host = caller == "desktop-host";

        let grant_count = state
            .grants
            .values()
            .filter(|g| is_host || g.principal == caller)
            .count();
        let pending_drafts = state
            .drafts
            .values()
            .filter(|d| {
                d.state == DraftState::PendingUserConfirmation
                    && now_ms >= d.created_at_ms
                    && now_ms < d.expires_at_ms
                    && (is_host || d.source_app == caller || d.target_app == caller)
            })
            .count();
        let committed_chat_ids: Vec<&String> = if is_host || caller == "017-chat" {
            state.committed_chat_ids.iter().collect()
        } else {
            Vec::new()
        };
        let committed_notes_ids: Vec<&String> = if is_host || caller == "015-notes" {
            state.committed_notes_ids.iter().collect()
        } else {
            Vec::new()
        };
        let audit: Vec<&FileShareAuditEntry> = state
            .audit
            .iter()
            .filter(|e| is_host || e.caller == caller || e.target_app.as_deref() == Some(caller.as_str()))
            .collect();

        Ok(serde_json::json!({
            "contract": ACS_FILESHARE_CONTRACT,
            "principal": caller,
            "scope": if is_host { "global" } else { "principal" },
            "grant_count": grant_count,
            "pending_drafts": pending_drafts,
            "committed_chat_count": committed_chat_ids.len(),
            "committed_notes_count": committed_notes_ids.len(),
            "committed_chat_ids": committed_chat_ids,
            "committed_notes_ids": committed_notes_ids,
            "audit_count": audit.len(),
            "audit": audit,
        }))
    }

    fn draft_view(d: &StoredDraft) -> ShareDraftView {
        ShareDraftView {
            contract: ACS_FILESHARE_CONTRACT.to_string(),
            draft_id: d.draft_id.clone(),
            source_app: d.source_app.clone(),
            target_app: d.target_app.clone(),
            destination: d.destination.clone(),
            state: d.state.clone(),
            expires_at_ms: d.expires_at_ms,
            attachment_count: d.attachments.len(),
            attachments: d
                .attachments
                .iter()
                .map(|a| DraftAttachmentSummary {
                    attachment_id: a.attachment_id.clone(),
                    display_name: a.display_name.clone(),
                    mime_type: a.mime_type.clone(),
                    byte_len: a.byte_len,
                    sha256: a.sha256.clone(),
                })
                .collect(),
        }
    }
}

// ---------------------------------------------------------------------------
// CLI Harnesses: `--acs-fileshare-op` & `--acs-fileshare-verify`
// ---------------------------------------------------------------------------

fn flag_val(args: &[String], flag: &str) -> Option<String> {
    let mut i = 0;
    while i < args.len() {
        if args[i] == flag && i + 1 < args.len() {
            return Some(args[i + 1].clone());
        }
        i += 1;
    }
    None
}

fn flag_vals(args: &[String], flag: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < args.len() {
        if args[i] == flag && i + 1 < args.len() {
            out.push(args[i + 1].clone());
            i += 2;
        } else {
            i += 1;
        }
    }
    out
}

pub fn run_fileshare_op_cli(args: &[String]) -> Result<(), String> {
    let state_dir = flag_val(args, "--state-dir")
        .map(PathBuf::from)
        .ok_or_else(|| "--acs-fileshare-op requires --state-dir <dir>".to_string())?;
    let principal = flag_val(args, "--principal")
        .ok_or_else(|| "--acs-fileshare-op requires --principal <id>".to_string())?;
    let op = flag_val(args, "--op")
        .ok_or_else(|| "--acs-fileshare-op requires --op <...>".to_string())?;
    let now_ms: u64 = flag_val(args, "--now-ms")
        .unwrap_or_else(|| "100000".to_string())
        .parse()
        .map_err(|_| "--now-ms must be u64".to_string())?;
    let ttl_ms: Option<u64> = match flag_val(args, "--ttl-ms") {
        Some(raw) => Some(raw.parse().map_err(|_| "--ttl-ms must be u64".to_string())?),
        None => None,
    };

    let svc = match FileShareService::new(state_dir) {
        Ok(s) => s,
        Err(e) => {
            println!("{}", serde_json::to_string_pretty(&serde_json::json!({ "ok": false, "error": e })).unwrap());
            return Ok(());
        }
    };

    let out = match op.as_str() {
        "pick" => {
            let mode = match flag_val(args, "--mode").as_deref() {
                Some("multiple") => PickMode::Multiple,
                _ => PickMode::Single,
            };
            let allowed: Vec<String> = flag_val(args, "--allow-ext")
                .map(|s| s.split(',').map(|x| x.to_string()).collect())
                .unwrap_or_default();
            let dialog = if flag_val(args, "--cancel").as_deref() == Some("1") {
                PickerDialogOutcome::Cancelled
            } else {
                // Support repeatable `--path` (comma-safe) and legacy comma-separated `--paths`
                let repeated = flag_vals(args, "--path");
                if !repeated.is_empty() {
                    PickerDialogOutcome::Selected(repeated.into_iter().map(PathBuf::from).collect())
                } else {
                    let paths_raw = flag_val(args, "--paths").ok_or_else(|| {
                        "--op pick requires --path <p> (repeatable), --paths <p1,p2>, or --cancel 1"
                            .to_string()
                    })?;
                    PickerDialogOutcome::Selected(paths_raw.split(',').map(PathBuf::from).collect())
                }
            };
            match svc.pick_files(&principal, mode, &allowed, ttl_ms, now_ms, dialog) {
                Ok(res) => serde_json::json!({ "ok": true, "result": res }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "save" => {
            let dialog = if flag_val(args, "--cancel").as_deref() == Some("1") {
                SaveDialogOutcome::Cancelled
            } else {
                let target = flag_val(args, "--target")
                    .ok_or_else(|| "--op save requires --target <path> or --cancel 1".to_string())?;
                SaveDialogOutcome::Confirmed(PathBuf::from(target))
            };
            match svc.save_file(&principal, ttl_ms, now_ms, dialog) {
                Ok(res) => serde_json::json!({ "ok": true, "result": res }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "read" => {
            let grant_id = flag_val(args, "--grant-id").ok_or("--op read requires --grant-id")?;
            match svc.read_granted_object(&principal, &grant_id, now_ms) {
                Ok((grant, bytes)) => serde_json::json!({
                    "ok": true,
                    "grant": grant,
                    "byte_len": bytes.len(),
                    "sha256": sha256_hex(&bytes),
                    "utf8_preview": String::from_utf8_lossy(&bytes),
                }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "write" => {
            let grant_id = flag_val(args, "--grant-id").ok_or("--op write requires --grant-id")?;
            let content = flag_val(args, "--content").ok_or("--op write requires --content")?;
            match svc.write_granted_target(&principal, &grant_id, content.as_bytes(), now_ms) {
                Ok(grant) => serde_json::json!({ "ok": true, "grant": grant }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "sibling" => {
            let grant_id = flag_val(args, "--grant-id").ok_or("--op sibling requires --grant-id")?;
            let name = flag_val(args, "--sibling").unwrap_or_else(|| "secret.txt".to_string());
            match svc.attempt_sibling_access(&principal, &grant_id, &name, now_ms) {
                Ok(()) => serde_json::json!({ "ok": true }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "revoke" => {
            let grant_id = flag_val(args, "--grant-id").ok_or("--op revoke requires --grant-id")?;
            match svc.revoke_grant(&principal, &grant_id, now_ms) {
                Ok(()) => serde_json::json!({ "ok": true }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "reveal" => {
            let grant_id = flag_val(args, "--grant-id").ok_or("--op reveal requires --grant-id")?;
            match svc.reveal_in_explorer(&principal, &grant_id, now_ms) {
                Ok(act) => serde_json::json!({ "ok": true, "action": act }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "list-handlers" => {
            let grant_id = flag_val(args, "--grant-id").ok_or("--op list-handlers requires --grant-id")?;
            match svc.list_open_with_handlers(&principal, &grant_id, now_ms) {
                Ok(h) => serde_json::json!({ "ok": true, "handlers": h }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "open-with" => {
            let grant_id = flag_val(args, "--grant-id").ok_or("--op open-with requires --grant-id")?;
            let choice = if flag_val(args, "--cancel").as_deref() == Some("1") {
                OpenWithChoice::Cancelled
            } else {
                let target_app = flag_val(args, "--target-app")
                    .ok_or("--op open-with requires --target-app or --cancel 1")?;
                OpenWithChoice::Selected { target_app_id: target_app }
            };
            match svc.open_with(&principal, &grant_id, choice, ttl_ms, now_ms) {
                Ok(res) => serde_json::json!({ "ok": true, "result": res }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "share-draft" => {
            let target_app = flag_val(args, "--target-app").ok_or("--op share-draft requires --target-app")?;
            let destination = flag_val(args, "--destination").ok_or("--op share-draft requires --destination")?;
            let caption = flag_val(args, "--caption").unwrap_or_default();
            let gids: Vec<String> = flag_val(args, "--grant-ids")
                .map(|s| s.split(',').filter(|x| !x.is_empty()).map(|x| x.to_string()).collect())
                .unwrap_or_default();
            match svc.create_share_draft(&principal, &target_app, &destination, &caption, &gids, ttl_ms, now_ms) {
                Ok(d) => serde_json::json!({ "ok": true, "draft": d }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "share-confirm" => {
            let draft_id = flag_val(args, "--draft-id").ok_or("--op share-confirm requires --draft-id")?;
            let confirmed = flag_val(args, "--user-confirmed").as_deref() == Some("1");
            match svc.confirm_share_draft(&principal, &draft_id, confirmed, now_ms) {
                Ok(r) => serde_json::json!({ "ok": true, "receipt": r }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "share-cancel" => {
            let draft_id = flag_val(args, "--draft-id").ok_or("--op share-cancel requires --draft-id")?;
            match svc.cancel_share_draft(&principal, &draft_id, now_ms) {
                Ok(d) => serde_json::json!({ "ok": true, "draft": d }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "status" => match svc.inspect_status(&principal, now_ms) {
            Ok(s) => serde_json::json!({ "ok": true, "status": s }),
            Err(e) => serde_json::json!({ "ok": false, "error": e }),
        },
        other => return Err(format!("unknown --op '{other}'")),
    };
    println!("{}", serde_json::to_string_pretty(&out).unwrap());
    Ok(())
}

/// Content-free audit & full contract in-process verification harness.
pub fn run_fileshare_verify_cli(args: &[String]) -> Result<(), String> {
    let work_dir = flag_val(args, "--work-dir")
        .map(PathBuf::from)
        .ok_or_else(|| "--acs-fileshare-verify requires --work-dir <dir>".to_string())?;
    if !work_dir.is_absolute() {
        return Err("--work-dir must be an absolute path".to_string());
    }
    validate_dir_ancestors_no_symlinks(&work_dir, "--work-dir").map_err(|e| e.to_string())?;

    let state_dir = work_dir.join("state");
    let files_dir = work_dir.join("docs");
    std::fs::create_dir_all(&files_dir).map_err(|e| format!("mkdir docs: {e}"))?;

    let secret_body = "CONFIDENTIAL-FILE-PAYLOAD-MARKER-998877";
    let secret_caption = "PRIVATE-CHAT-CAPTION-MARKER-445566";
    let book_path = files_dir.join("secret-book.epub");
    std::fs::write(&book_path, secret_body).map_err(|e| format!("write book: {e}"))?;

    let svc = FileShareService::new(state_dir).map_err(|e| e.to_string())?;
    let PickResult::Granted { grants } = svc
        .pick_files(
            "018-book-reader",
            PickMode::Single,
            &["epub".into()],
            Some(5_000),
            1_000,
            PickerDialogOutcome::Selected(vec![book_path.clone()]),
        )
        .map_err(|e| e.to_string())?
    else {
        return Err("expected pick granted".to_string());
    };
    let gid = grants[0].grant_id.clone();

    let draft = svc
        .create_share_draft(
            "018-book-reader",
            "017-chat",
            "room:general",
            secret_caption,
            std::slice::from_ref(&gid),
            Some(10_000),
            1_500,
        )
        .map_err(|e| e.to_string())?;
    let _receipt = svc
        .confirm_share_draft("017-chat", &draft.draft_id, true, 2_000)
        .map_err(|e| e.to_string())?;

    let status = svc
        .inspect_status("desktop-host", 2_100)
        .map_err(|e| e.to_string())?;
    let audit_json = serde_json::to_string(&status["audit"]).unwrap();
    if audit_json.contains(secret_body)
        || audit_json.contains(secret_caption)
        || audit_json.contains(&book_path.to_string_lossy().to_string())
        || audit_json.contains("secret-book.epub")
    {
        return Err("audit log leaked sensitive content or path".to_string());
    }
    println!(
        "{}",
        serde_json::to_string_pretty(&serde_json::json!({
            "contract": ACS_FILESHARE_CONTRACT,
            "ok": true,
            "content_free_audit": true,
            "audit_count": status["audit_count"],
            "committed_chat_count": status["committed_chat_count"],
        }))
        .unwrap()
    );
    Ok(())
}

// ---------------------------------------------------------------------------
// Unit Tests
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;

    fn temp_dir(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!(
            "autoos-acs06-{name}-{}-{}",
            std::process::id(),
            TMP_SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn acs06_pick_save_cancel_open_with_expiry_and_draft_share() {
        let root = temp_dir("core");
        let state_dir = root.join("state");
        let docs = root.join("docs");
        std::fs::create_dir_all(&docs).unwrap();
        let epub = docs.join("book.epub");
        let sibling = docs.join("sibling-secret.txt");
        let save_target = docs.join("exported.txt");
        std::fs::write(&epub, b"EPUB-BYTES-123").unwrap();
        std::fs::write(&sibling, b"DO-NOT-READ").unwrap();

        let svc = FileShareService::new(state_dir.clone()).unwrap();

        // 1. Reader picks book.epub -> least-privilege grant, sibling denied, cross-principal denied
        let PickResult::Granted { grants } = svc
            .pick_files(
                "018-book-reader",
                PickMode::Single,
                &["epub".into()],
                Some(5_000),
                10_000,
                PickerDialogOutcome::Selected(vec![epub.clone()]),
            )
            .unwrap()
        else {
            panic!("expected grant");
        };
        assert_eq!(grants.len(), 1);
        assert!(!grants[0].parent_dir_granted);
        let gid = grants[0].grant_id.clone();

        let (_, bytes) = svc.read_granted_object("018-book-reader", &gid, 10_500).unwrap();
        assert_eq!(bytes, b"EPUB-BYTES-123");
        assert_eq!(
            svc.read_granted_object("auto-scape", &gid, 10_500).unwrap_err(),
            FileShareError::PrincipalMismatch
        );
        assert_eq!(
            svc.attempt_sibling_access("018-book-reader", &gid, "sibling-secret.txt", 10_500)
                .unwrap_err(),
            FileShareError::ParentDirNotGranted
        );

        // 2. Open-With dispatches fresh target-scoped grant; cancel mints zero grants
        let handlers = svc.list_open_with_handlers("018-book-reader", &gid, 10_600).unwrap();
        assert!(handlers.iter().any(|h| h.app_id == "018-book-reader"));
        let OpenWithResult::Dispatched { handoff_grant, .. } = svc
            .open_with(
                "018-book-reader",
                &gid,
                OpenWithChoice::Selected {
                    target_app_id: "017-chat".into(),
                },
                Some(5_000),
                10_700,
            )
            .unwrap()
        else {
            panic!("expected dispatched");
        };
        assert_eq!(handoff_grant.principal, "017-chat");
        assert_eq!(
            svc.read_granted_object("018-book-reader", &handoff_grant.grant_id, 10_800)
                .unwrap_err(),
            FileShareError::PrincipalMismatch
        );
        assert!(matches!(
            svc.open_with("018-book-reader", &gid, OpenWithChoice::Cancelled, None, 10_800).unwrap(),
            OpenWithResult::Cancelled { .. }
        ));

        // 3. Save-As cancel leaves disk untouched; confirmed save writes & overwrites atomically
        assert!(matches!(
            svc.save_file("auto-scape", Some(5_000), 11_000, SaveDialogOutcome::Cancelled).unwrap(),
            SaveResult::Cancelled { .. }
        ));
        assert!(!save_target.exists());
        let SaveResult::Granted { grant: save_g } = svc
            .save_file(
                "auto-scape",
                Some(5_000),
                11_100,
                SaveDialogOutcome::Confirmed(save_target.clone()),
            )
            .unwrap()
        else {
            panic!("expected save grant");
        };
        svc.write_granted_target("auto-scape", &save_g.grant_id, b"SAVED-V1", 11_200)
            .unwrap();
        assert_eq!(std::fs::read(&save_target).unwrap(), b"SAVED-V1");
        // Overwrite existing target + verify Explorer reveal & sibling refusal work on WriteSingleTarget
        svc.write_granted_target("auto-scape", &save_g.grant_id, b"SAVED-V2", 11_300)
            .unwrap();
        assert_eq!(std::fs::read(&save_target).unwrap(), b"SAVED-V2");
        assert_eq!(
            svc.reveal_in_explorer("auto-scape", &save_g.grant_id, 11_350)
                .unwrap()
                .display_name,
            "exported.txt"
        );
        assert_eq!(
            svc.attempt_sibling_access("auto-scape", &save_g.grant_id, "other.txt", 11_350)
                .unwrap_err(),
            FileShareError::ParentDirNotGranted
        );

        // 4. Draft-first share to Chat: pending first, source cannot self-confirm, target confirms once
        let draft = svc
            .create_share_draft(
                "018-book-reader",
                "017-chat",
                "room:books",
                "Check this out",
                std::slice::from_ref(&gid),
                Some(10_000),
                12_000,
            )
            .unwrap();
        assert_eq!(draft.state, DraftState::PendingUserConfirmation);
        assert_eq!(svc.inspect_status("017-chat", 12_050).unwrap()["committed_chat_count"], 0);
        assert!(matches!(
            svc.confirm_share_draft("018-book-reader", &draft.draft_id, true, 12_100),
            Err(FileShareError::SelfConfirmDenied { .. })
        ));
        // Unrelated third party receives PrincipalMismatch (no metadata leak!)
        assert_eq!(
            svc.confirm_share_draft("auto-scape", &draft.draft_id, true, 12_150)
                .unwrap_err(),
            FileShareError::PrincipalMismatch
        );
        // user_confirmed == false rejected
        assert!(matches!(
            svc.confirm_share_draft("017-chat", &draft.draft_id, false, 12_160),
            Err(FileShareError::InvalidRequest { .. })
        ));

        let receipt = svc
            .confirm_share_draft("017-chat", &draft.draft_id, true, 12_200)
            .unwrap();
        assert_eq!(receipt.attachment_count, 1);
        assert_eq!(svc.inspect_status("017-chat", 12_250).unwrap()["committed_chat_count"], 1);
        assert!(matches!(
            svc.confirm_share_draft("017-chat", &draft.draft_id, true, 12_300),
            Err(FileShareError::DraftAlreadyFinalized { .. })
        ));

        // 5. Grant expiration fails closed!
        assert_eq!(
            svc.read_granted_object("018-book-reader", &gid, 20_000).unwrap_err(),
            FileShareError::GrantExpired
        );
        let committed_bin = state_dir
            .join("committed")
            .join("017-chat")
            .join(&draft.draft_id)
            .join("att-1.bin");
        assert_eq!(std::fs::read(&committed_bin).unwrap(), b"EPUB-BYTES-123");

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn acs06_review_hardening_self_target_scope_integrity_clock_corrupt_and_symlinks() {
        let root = temp_dir("hardening");
        let state_dir = root.join("state");
        let docs = root.join("docs");
        std::fs::create_dir_all(&docs).unwrap();
        let f1 = docs.join("a,comma.md");
        let f2 = docs.join("b.txt");
        std::fs::write(&f1, b"ALPHA").unwrap();
        std::fs::write(&f2, b"BETA").unwrap();

        let svc = FileShareService::new(state_dir.clone()).unwrap();

        // P1-1: PickMode::Multiple + 017-chat -> 017-chat self-confirm MUST be denied (only desktop-host can confirm!)
        let PickResult::Granted { grants } = svc
            .pick_files(
                "017-chat",
                PickMode::Multiple,
                &[],
                Some(10_000),
                10_000,
                PickerDialogOutcome::Selected(vec![f1.clone(), f2.clone()]),
            )
            .unwrap()
        else {
            panic!("expected multi grants");
        };
        assert_eq!(grants.len(), 2);
        let gids = vec![grants[0].grant_id.clone(), grants[1].grant_id.clone()];
        let self_draft = svc
            .create_share_draft("017-chat", "017-chat", "saved-messages", "PRIVATE-CAP", &gids, Some(5_000), 10_100)
            .unwrap();
        assert_eq!(self_draft.attachment_count, 2);
        assert!(matches!(
            svc.confirm_share_draft("017-chat", &self_draft.draft_id, true, 10_200),
            Err(FileShareError::SelfConfirmDenied { .. })
        ));
        // desktop-host CAN confirm after user gesture
        assert_eq!(
            svc.confirm_share_draft("desktop-host", &self_draft.draft_id, true, 10_300)
                .unwrap()
                .attachment_count,
            2
        );
        // Caption must be cleared from fileshare-state.json after finalization (P1-6)
        let raw_state = std::fs::read_to_string(state_dir.join("fileshare-state.json")).unwrap();
        assert!(!raw_state.contains("PRIVATE-CAP"));

        // P1-2: Principal-scoped inspect_status isolates rogue-app from 017-chat's grants/drafts/commits/audit
        let rogue_st = svc.inspect_status("rogue-app", 10_400).unwrap();
        assert_eq!(rogue_st["grant_count"], 0);
        assert_eq!(rogue_st["committed_chat_count"], 0);
        assert_eq!(rogue_st["audit_count"], 0);

        // P2-4: Backwards clock regression (`now_ms < created_at_ms`) fails closed with GrantExpired
        assert_eq!(
            svc.read_granted_object("017-chat", &gids[0], 9_999).unwrap_err(),
            FileShareError::GrantExpired
        );
        // u64::MAX overflow rejected
        assert!(matches!(
            svc.pick_files("017-chat", PickMode::Single, &[], Some(5_000), u64::MAX, PickerDialogOutcome::Selected(vec![f1.clone()])),
            Err(FileShareError::InvalidRequest { .. })
        ));

        // P1-3: Staged attachment tampering detected by SHA-256 check on confirm (rolls back committed dir!)
        let d_tamper = svc
            .create_share_draft("017-chat", "015-notes", "Inbox", "cap", &gids[..1], Some(5_000), 10_500)
            .unwrap();
        let staged_bin = state_dir.join("staged").join(&d_tamper.draft_id).join("att-1.bin");
        std::fs::write(&staged_bin, b"TAMPERED!").unwrap();
        assert!(matches!(
            svc.confirm_share_draft("015-notes", &d_tamper.draft_id, true, 10_600),
            Err(FileShareError::CorruptStore { .. })
        ));
        assert!(!state_dir.join("committed/015-notes").join(&d_tamper.draft_id).exists());

        // P1-5: Trailing whitespace basename rejected (no silent trim bypass!) + bare `/` rejected
        assert!(matches!(
            svc.save_file("auto-scape", None, 10_700, SaveDialogOutcome::Confirmed(docs.join(" padded.txt "))),
            Err(FileShareError::PathViolation { .. })
        ));
        assert!(matches!(
            svc.pick_files("auto-scape", PickMode::Single, &[], None, 10_700, PickerDialogOutcome::Selected(vec![PathBuf::from("/")])),
            Err(FileShareError::PathViolation { .. })
        ));

        // P2-1: Corrupt fileshare-state.json backed up to `.corrupt.bak`
        let corrupt_dir = root.join("corrupt-state");
        let corrupt_svc = FileShareService::new(corrupt_dir.clone()).unwrap();
        let corrupt_json = corrupt_dir.join("fileshare-state.json");
        std::fs::write(&corrupt_json, b"{broken json").unwrap();
        assert!(matches!(
            corrupt_svc.inspect_status("desktop-host", 10_000),
            Err(FileShareError::CorruptStore { .. })
        ));
        assert!(PathBuf::from(format!("{}.corrupt.bak", corrupt_json.display())).is_file());

        // P1-5 & P2-6: Unix TOCTOU symlink swap after grant mint + symlinked state_dir ancestor rejected
        #[cfg(unix)]
        {
            use std::os::unix::fs::symlink;
            let swap_file = docs.join("swap.txt");
            let secret = docs.join("secret.txt");
            std::fs::write(&swap_file, b"CLEAN").unwrap();
            std::fs::write(&secret, b"SECRET").unwrap();
            let PickResult::Granted { grants: sg } = svc
                .pick_files("018-book-reader", PickMode::Single, &[], Some(10_000), 10_800, PickerDialogOutcome::Selected(vec![swap_file.clone()]))
                .unwrap()
            else {
                panic!("expected grant");
            };
            // Swap regular file with symlink AFTER grant was minted!
            std::fs::remove_file(&swap_file).unwrap();
            symlink(&secret, &swap_file).unwrap();
            assert!(matches!(
                svc.read_granted_object("018-book-reader", &sg[0].grant_id, 10_900),
                Err(FileShareError::PathViolation { .. })
            ));

            // Symlinked ancestor of state_dir rejected
            let outside = temp_dir("outside");
            let sym_anc = root.join("sym-anc");
            symlink(&outside, &sym_anc).unwrap();
            assert!(matches!(
                FileShareService::new(sym_anc.join("nested-state")),
                Err(FileShareError::PathViolation { .. })
            ));
            let _ = std::fs::remove_dir_all(&outside);
        }

        let _ = std::fs::remove_dir_all(&root);
    }
}
