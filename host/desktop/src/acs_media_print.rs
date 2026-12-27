//! PLAN-137 (ACS-11): Media Focus & Session Control (`acs.media-focus/1`) AND
//! Library Document Preview & Platform Print Queue (`acs.print-output/1`).
//!
//! Designed and verified as TWO INDEPENDENT subsystems & acceptance tracks:
//! - Track A (`acs.media-focus/1`, `MediaFocusService` for Music & Video):
//!   - Single active audio-focus arbitration (`acquire_focus` yields prior
//!     focused session to `PausedByFocusLoss`).
//!   - Media keys (`Play`, `Pause`, `PlayPause`, `Next`, `Prev`, `Stop`) control
//!     ONLY the single currently focused session (zero mutation to background
//!     sessions; `no_active_focus` when none holds focus).
//!   - Output device changes (`HeadphonesUnplugged` / `DeviceRemoved`) safely
//!     pause active playback (`PausedForDeviceChange`) preserving `position_ms`,
//!     and `DeviceRestored` / `OutputSwitched` recovers cleanly with exact focus
//!     and playback position.
//! - Track B (`acs.print-output/1`, `PrintOutputService` for Reader & Editor):
//!   - Pure in-process library preview (`render_document_preview`) with zero
//!     queue side effects.
//!   - Explicit `owner_principal` isolation (`principal_mismatch` across callers),
//!     idempotent `(owner_principal, idempotency_key)` deduplication, and strict
//!     UNKNOWN-OUTCOME NO-AUTO-REPRINT protection (`unknown_outcome_no_auto_reprint`
//!     unless the user explicitly confirms `explicit_user_reprint == true` with a
//!     fresh replacement key).

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fmt;
use std::fs::{File, OpenOptions, TryLockError};
use std::io::{ErrorKind, Read, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

pub const ACS_MEDIA_FOCUS_CONTRACT: &str = "acs.media-focus/1";
pub const ACS_PRINT_OUTPUT_CONTRACT: &str = "acs.print-output/1";
const MAX_ID_LEN: usize = 64;
const MAX_SESSIONS: usize = 64;
const MAX_PRINT_JOBS: usize = 256;
const MAX_AUDIT_ENTRIES: usize = 512;
const MAX_STATE_FILE_BYTES: u64 = 2 * 1024 * 1024;
const MAX_COPIES: u32 = 99;
const MAX_PAGES: u32 = 10_000;
const DEFAULT_LOCK_TIMEOUT: Duration = Duration::from_secs(5);
static TMP_SEQ: AtomicU64 = AtomicU64::new(1);

// ---------------------------------------------------------------------------
// Shared Errors & Safe Storage Helpers
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum MediaPrintError {
    InvalidIdentifier { detail: String },
    InvalidRequest { detail: String },
    PermissionDenied { caller: String },
    PrincipalMismatch,
    SessionNotFound { session_id: String },
    NoActiveFocus,
    JobNotFound { job_id: String },
    JobAlreadyFinalized { status: String },
    UnknownOutcomeNoAutoReprint { job_id: String },
    ResourceLimitExceeded { resource: String, limit: usize },
    PathViolation { detail: String },
    CorruptStore { detail: String },
    LockTimeout,
    IoError { detail: String },
}

impl MediaPrintError {
    pub fn error_code(&self) -> &'static str {
        match self {
            MediaPrintError::InvalidIdentifier { .. } => "invalid_identifier",
            MediaPrintError::InvalidRequest { .. } => "invalid_request",
            MediaPrintError::PermissionDenied { .. } => "permission_denied",
            MediaPrintError::PrincipalMismatch => "principal_mismatch",
            MediaPrintError::SessionNotFound { .. } => "session_not_found",
            MediaPrintError::NoActiveFocus => "no_active_focus",
            MediaPrintError::JobNotFound { .. } => "job_not_found",
            MediaPrintError::JobAlreadyFinalized { .. } => "job_already_finalized",
            MediaPrintError::UnknownOutcomeNoAutoReprint { .. } => "unknown_outcome_no_auto_reprint",
            MediaPrintError::ResourceLimitExceeded { .. } => "resource_limit_exceeded",
            MediaPrintError::PathViolation { .. } => "path_violation",
            MediaPrintError::CorruptStore { .. } => "corrupt_store",
            MediaPrintError::LockTimeout => "lock_timeout",
            MediaPrintError::IoError { .. } => "io_error",
        }
    }
}

impl fmt::Display for MediaPrintError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.error_code())
    }
}

impl std::error::Error for MediaPrintError {}

/// Content-free audit entry (no media titles, no document titles, no host paths).
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct MediaPrintAuditEntry {
    pub seq: u64,
    pub ts_ms: u64,
    pub op: String,
    pub caller: String,
    pub outcome_code: String,
    pub ref_hash: Option<String>,
    pub count: usize,
}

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

fn validate_id(raw: &str, label: &str) -> Result<String, MediaPrintError> {
    if raw.is_empty()
        || raw.len() > MAX_ID_LEN
        || raw == "."
        || raw == ".."
        || raw.contains("..")
        || !raw
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
    {
        return Err(MediaPrintError::InvalidIdentifier {
            detail: format!("{label} must be 1..={MAX_ID_LEN} ASCII [A-Za-z0-9._-] without '.'/'..'"),
        });
    }
    Ok(raw.to_string())
}

fn validate_sha256_hex(raw: &str) -> Result<String, MediaPrintError> {
    if raw.len() != 64 || !raw.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')) {
        return Err(MediaPrintError::InvalidRequest {
            detail: "document_sha256 must be 64 lowercase hex characters".to_string(),
        });
    }
    Ok(raw.to_string())
}

fn validate_dir_ancestors_no_symlinks(dir: &Path, label: &str) -> Result<PathBuf, MediaPrintError> {
    if dir.as_os_str().is_empty() {
        return Err(MediaPrintError::PathViolation {
            detail: format!("{label} must not be empty"),
        });
    }
    if dir.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(MediaPrintError::PathViolation {
            detail: format!("{label} must not contain '..'"),
        });
    }
    let abs = if dir.is_absolute() {
        dir.to_path_buf()
    } else {
        std::env::current_dir()
            .map_err(|e| MediaPrintError::IoError {
                detail: format!("resolve current_dir: {e}"),
            })?
            .join(dir)
    };
    let mut cur = PathBuf::new();
    for comp in abs.components() {
        cur.push(comp);
        if matches!(comp, Component::RootDir | Component::Prefix(_)) {
            continue;
        }
        match std::fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                    return Err(MediaPrintError::PathViolation {
                        detail: format!("{label} contains symlink or non-directory ancestor"),
                    });
                }
            }
            Err(e) if e.kind() == ErrorKind::NotFound => break,
            Err(e) => {
                return Err(MediaPrintError::IoError {
                    detail: format!("stat {label}: {e}"),
                });
            }
        }
    }
    Ok(abs)
}

fn validate_path_under_root_no_symlinks(
    root: &Path,
    target: &Path,
    expect_dir_leaf: bool,
) -> Result<(), MediaPrintError> {
    validate_dir_ancestors_no_symlinks(root, "state_dir")?;
    if target.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(MediaPrintError::PathViolation {
            detail: "path must not contain '..'".to_string(),
        });
    }
    let rel = target.strip_prefix(root).map_err(|_| MediaPrintError::PathViolation {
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
                return Err(MediaPrintError::PathViolation {
                    detail: "invalid relative component".to_string(),
                });
            }
        }
        match std::fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() {
                    return Err(MediaPrintError::PathViolation {
                        detail: "symlink rejected inside state_dir".to_string(),
                    });
                }
                if (!is_last || expect_dir_leaf) && !meta.file_type().is_dir() {
                    return Err(MediaPrintError::PathViolation {
                        detail: "expected directory inside state_dir".to_string(),
                    });
                }
                if is_last && !expect_dir_leaf && !meta.file_type().is_file() {
                    return Err(MediaPrintError::PathViolation {
                        detail: "expected regular file inside state_dir".to_string(),
                    });
                }
            }
            Err(e) if e.kind() == ErrorKind::NotFound => break,
            Err(e) => {
                return Err(MediaPrintError::IoError {
                    detail: format!("stat state path: {e}"),
                });
            }
        }
    }
    Ok(())
}

fn create_private_dir_all(root: &Path, dir: &Path) -> Result<(), MediaPrintError> {
    validate_path_under_root_no_symlinks(root, dir, true)?;
    let mut targets = Vec::new();
    if dir == root {
        let mut cur = PathBuf::new();
        for comp in root.components() {
            cur.push(comp);
            if matches!(comp, Component::RootDir | Component::Prefix(_)) {
                continue;
            }
            if std::fs::symlink_metadata(&cur).is_err() {
                targets.push(cur.clone());
            }
        }
        if targets.is_empty() {
            targets.push(root.to_path_buf());
        }
    } else {
        let rel = dir.strip_prefix(root).map_err(|_| MediaPrintError::PathViolation {
            detail: "dir escapes state_dir".to_string(),
        })?;
        let mut cur = root.to_path_buf();
        targets.push(cur.clone());
        for comp in rel.components() {
            if let Component::Normal(seg) = comp {
                cur.push(seg);
                targets.push(cur.clone());
            }
        }
    }
    for step in targets {
        #[cfg(unix)]
        {
            use std::os::unix::fs::{DirBuilderExt, PermissionsExt};
            let mut builder = std::fs::DirBuilder::new();
            builder.mode(0o700);
            match builder.create(&step) {
                Ok(()) => {}
                Err(e) if e.kind() == ErrorKind::AlreadyExists => {}
                Err(e) => {
                    return Err(MediaPrintError::IoError {
                        detail: format!("create_dir: {e}"),
                    });
                }
            }
            let meta = std::fs::symlink_metadata(&step).map_err(|e| MediaPrintError::IoError {
                detail: format!("stat dir: {e}"),
            })?;
            if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                return Err(MediaPrintError::PathViolation {
                    detail: "directory replaced by symlink or non-directory".to_string(),
                });
            }
            std::fs::set_permissions(&step, std::fs::Permissions::from_mode(0o700)).map_err(|e| {
                MediaPrintError::IoError {
                    detail: format!("chmod 0700 dir: {e}"),
                }
            })?;
        }
        #[cfg(not(unix))]
        {
            match std::fs::create_dir(&step) {
                Ok(()) => {}
                Err(e) if e.kind() == ErrorKind::AlreadyExists => {}
                Err(e) => {
                    return Err(MediaPrintError::IoError {
                        detail: format!("create_dir: {e}"),
                    });
                }
            }
        }
    }
    Ok(())
}

fn atomic_write_private(path: &Path, bytes: &[u8]) -> Result<(), MediaPrintError> {
    let parent = path.parent().ok_or_else(|| MediaPrintError::PathViolation {
        detail: "write target missing parent".to_string(),
    })?;
    let seq = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(
        ".tmp-mp-{}-{seq}-{}",
        std::process::id(),
        &random_hex_128()[..8]
    ));
    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut f = opts.open(&tmp).map_err(|e| MediaPrintError::IoError {
        detail: format!("open temp file: {e}"),
    })?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Err(e) = f.set_permissions(std::fs::Permissions::from_mode(0o600)) {
            let _ = std::fs::remove_file(&tmp);
            return Err(MediaPrintError::IoError {
                detail: format!("chmod 0600 temp file: {e}"),
            });
        }
    }
    if let Err(e) = f.write_all(bytes).and_then(|()| f.sync_all()) {
        let _ = std::fs::remove_file(&tmp);
        return Err(MediaPrintError::IoError {
            detail: format!("write temp file: {e}"),
        });
    }
    drop(f);
    if let Err(e) = std::fs::rename(&tmp, path) {
        let _ = std::fs::remove_file(&tmp);
        return Err(MediaPrintError::IoError {
            detail: format!("rename temp file: {e}"),
        });
    }
    Ok(())
}

fn read_regular_bounded(path: &Path, max_bytes: u64) -> Result<Vec<u8>, MediaPrintError> {
    let meta = std::fs::symlink_metadata(path).map_err(|e| MediaPrintError::IoError {
        detail: format!("stat file: {e}"),
    })?;
    if meta.file_type().is_symlink() || !meta.file_type().is_file() {
        return Err(MediaPrintError::PathViolation {
            detail: "target must be a regular non-symlink file".to_string(),
        });
    }
    let f = File::open(path).map_err(|e| MediaPrintError::IoError {
        detail: format!("open file: {e}"),
    })?;
    let fmeta = f.metadata().map_err(|e| MediaPrintError::IoError {
        detail: format!("fstat file: {e}"),
    })?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if meta.dev() != fmeta.dev() || meta.ino() != fmeta.ino() {
            return Err(MediaPrintError::PathViolation {
                detail: "file identity changed between stat and open (TOCTOU)".to_string(),
            });
        }
    }
    if fmeta.len() > max_bytes {
        return Err(MediaPrintError::InvalidRequest {
            detail: format!("file exceeds max size {max_bytes}"),
        });
    }
    let mut buf = Vec::with_capacity(fmeta.len() as usize);
    let mut handle = f.take(max_bytes + 1);
    handle.read_to_end(&mut buf).map_err(|e| MediaPrintError::IoError {
        detail: format!("read file: {e}"),
    })?;
    if buf.len() as u64 > max_bytes {
        return Err(MediaPrintError::InvalidRequest {
            detail: format!("file grew past max size {max_bytes}"),
        });
    }
    Ok(buf)
}

struct StateLockGuard {
    _file: File,
}

impl StateLockGuard {
    fn acquire(state_dir: &Path, lock_name: &str, timeout: Duration) -> Result<Self, MediaPrintError> {
        let lock_path = state_dir.join(lock_name);
        validate_path_under_root_no_symlinks(state_dir, &lock_path, false)?;
        let mut opts = OpenOptions::new();
        opts.read(true).write(true).create(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opts.mode(0o600);
        }
        let file = opts.open(&lock_path).map_err(|e| MediaPrintError::IoError {
            detail: format!("open lock file: {e}"),
        })?;
        let fmeta = file.metadata().map_err(|e| MediaPrintError::IoError {
            detail: format!("fstat lock file: {e}"),
        })?;
        let lmeta = std::fs::symlink_metadata(&lock_path).map_err(|e| MediaPrintError::IoError {
            detail: format!("lstat lock file: {e}"),
        })?;
        if lmeta.file_type().is_symlink() || !lmeta.file_type().is_file() || !fmeta.is_file() {
            return Err(MediaPrintError::PathViolation {
                detail: "lock file must be a regular non-symlink file".to_string(),
            });
        }
        #[cfg(unix)]
        {
            use std::os::unix::fs::{MetadataExt, PermissionsExt};
            if lmeta.dev() != fmeta.dev() || lmeta.ino() != fmeta.ino() {
                return Err(MediaPrintError::PathViolation {
                    detail: "lock file TOCTOU mismatch".to_string(),
                });
            }
            file.set_permissions(std::fs::Permissions::from_mode(0o600))
                .map_err(|e| MediaPrintError::IoError {
                    detail: format!("chmod 0600 lock file: {e}"),
                })?;
        }
        let deadline = Instant::now() + timeout;
        loop {
            match file.try_lock() {
                Ok(()) => return Ok(Self { _file: file }),
                Err(TryLockError::WouldBlock) => {
                    if Instant::now() >= deadline {
                        return Err(MediaPrintError::LockTimeout);
                    }
                    std::thread::sleep(Duration::from_millis(5));
                }
                Err(TryLockError::Error(e)) => {
                    return Err(MediaPrintError::IoError {
                        detail: format!("flock failed: {e}"),
                    });
                }
            }
        }
    }
}

// ===========================================================================
// TRACK A: Media Focus & Session Control (`acs.media-focus/1`)
// ===========================================================================

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum MediaKind {
    Music,
    Video,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PlaybackState {
    Idle,
    Playing,
    Paused,
    PausedByFocusLoss,
    PausedForDeviceChange,
    Stopped,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum MediaKey {
    Play,
    Pause,
    PlayPause,
    Next,
    Prev,
    Stop,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum DeviceChangeKind {
    HeadphonesUnplugged,
    DeviceRemoved,
    DeviceRestored,
    OutputSwitched,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct MediaSessionView {
    pub session_id: String,
    pub owner_principal: String,
    pub kind: MediaKind,
    pub state: PlaybackState,
    pub has_focus: bool,
    pub track_index: u32,
    pub position_ms: u64,
    pub output_device: String,
    pub media_key_events_received: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct StoredMediaSession {
    session_id: String,
    owner_principal: String,
    kind: MediaKind,
    state: PlaybackState,
    track_index: u32,
    position_ms: u64,
    output_device: String,
    was_playing_before_device_change: bool,
    media_key_events_received: u64,
    created_at_ms: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct PersistedMediaState {
    next_audit_seq: u64,
    active_output_device: String,
    focused_session_id: Option<String>,
    sessions: BTreeMap<String, StoredMediaSession>,
    audit: Vec<MediaPrintAuditEntry>,
}

impl Default for PersistedMediaState {
    fn default() -> Self {
        Self {
            next_audit_seq: 0,
            active_output_device: "speakers-default".to_string(),
            focused_session_id: None,
            sessions: BTreeMap::new(),
            audit: Vec::new(),
        }
    }
}

pub struct MediaFocusService {
    state_dir: PathBuf,
}

impl MediaFocusService {
    pub fn new(state_dir: PathBuf) -> Result<Self, MediaPrintError> {
        let abs = validate_dir_ancestors_no_symlinks(&state_dir, "state_dir")?;
        create_private_dir_all(&abs, &abs)?;
        Ok(Self { state_dir: abs })
    }

    fn state_path(&self) -> PathBuf {
        self.state_dir.join("media-focus-state.json")
    }

    fn backup_corrupt(&self, path: &Path, bytes: &[u8], detail: String) -> MediaPrintError {
        let bak = PathBuf::from(format!("{}.corrupt.bak", path.display()));
        if validate_path_under_root_no_symlinks(&self.state_dir, &bak, false).is_ok() {
            let _ = atomic_write_private(&bak, bytes);
        }
        MediaPrintError::CorruptStore { detail }
    }

    fn validate_state(state: &PersistedMediaState) -> Result<(), String> {
        if validate_id(&state.active_output_device, "active_output_device").is_err() {
            return Err("invalid active_output_device".to_string());
        }
        if state.sessions.len() > MAX_SESSIONS {
            return Err("sessions exceeds MAX_SESSIONS".to_string());
        }
        if state.audit.len() > MAX_AUDIT_ENTRIES {
            return Err("audit exceeds MAX_AUDIT_ENTRIES".to_string());
        }
        let mut prev_seq = 0u64;
        for a in &state.audit {
            if a.seq == 0 || a.seq <= prev_seq || a.seq > state.next_audit_seq {
                return Err("media audit sequence invariant violated".to_string());
            }
            prev_seq = a.seq;
        }
        if let Some(ref fid) = state.focused_session_id {
            if !state.sessions.contains_key(fid) {
                return Err("focused_session_id does not exist in sessions".to_string());
            }
        }
        let mut playing_count = 0usize;
        for (k, s) in &state.sessions {
            if validate_id(k, "session_id").is_err()
                || k != &s.session_id
                || validate_id(&s.owner_principal, "owner_principal").is_err()
                || validate_id(&s.output_device, "output_device").is_err()
                || s.track_index == 0
            {
                return Err("media session invariant violated".to_string());
            }
            let is_focused = state.focused_session_id.as_deref() == Some(k.as_str());
            if s.state == PlaybackState::Playing {
                playing_count += 1;
                if !is_focused {
                    return Err("unfocused session cannot be in Playing state".to_string());
                }
            }
            if s.was_playing_before_device_change
                && (!is_focused || s.state != PlaybackState::PausedForDeviceChange)
            {
                return Err("was_playing_before_device_change invariant violated".to_string());
            }
        }
        if playing_count > 1 {
            return Err("multiple sessions in Playing state".to_string());
        }
        Ok(())
    }

    fn load_locked(&self) -> Result<PersistedMediaState, MediaPrintError> {
        let p = self.state_path();
        validate_path_under_root_no_symlinks(&self.state_dir, &p, false)?;
        match std::fs::symlink_metadata(&p) {
            Ok(_) => {}
            Err(e) if e.kind() == ErrorKind::NotFound => return Ok(PersistedMediaState::default()),
            Err(e) => return Err(MediaPrintError::IoError { detail: format!("stat: {e}") }),
        }
        let bytes = read_regular_bounded(&p, MAX_STATE_FILE_BYTES)?;
        let st: PersistedMediaState = match serde_json::from_slice(&bytes) {
            Ok(s) => s,
            Err(e) => return Err(self.backup_corrupt(&p, &bytes, format!("invalid media JSON: {e}"))),
        };
        if let Err(d) = Self::validate_state(&st) {
            return Err(self.backup_corrupt(&p, &bytes, d));
        }
        Ok(st)
    }

    fn save_locked(&self, state: &mut PersistedMediaState) -> Result<(), MediaPrintError> {
        if state.audit.len() > MAX_AUDIT_ENTRIES {
            let drain = state.audit.len() - MAX_AUDIT_ENTRIES;
            state.audit.drain(0..drain);
        }
        let p = self.state_path();
        validate_path_under_root_no_symlinks(&self.state_dir, &p, false)?;
        let bytes = serde_json::to_vec_pretty(state).map_err(|e| MediaPrintError::IoError {
            detail: format!("serialize media state: {e}"),
        })?;
        atomic_write_private(&p, &bytes)
    }

    fn push_audit(
        state: &mut PersistedMediaState,
        ts_ms: u64,
        op: &str,
        caller: &str,
        outcome_code: &str,
        ref_id: Option<&str>,
        count: usize,
    ) {
        state.next_audit_seq += 1;
        state.audit.push(MediaPrintAuditEntry {
            seq: state.next_audit_seq,
            ts_ms,
            op: op.to_string(),
            caller: caller.to_string(),
            outcome_code: outcome_code.to_string(),
            ref_hash: ref_id.map(ref_hash_12),
            count,
        });
    }

    fn session_view(state: &PersistedMediaState, s: &StoredMediaSession) -> MediaSessionView {
        MediaSessionView {
            session_id: s.session_id.clone(),
            owner_principal: s.owner_principal.clone(),
            kind: s.kind,
            state: s.state,
            has_focus: state.focused_session_id.as_deref() == Some(s.session_id.as_str()),
            track_index: s.track_index,
            position_ms: s.position_ms,
            output_device: s.output_device.clone(),
            media_key_events_received: s.media_key_events_received,
        }
    }

    pub fn register_session(
        &self,
        caller: &str,
        kind: MediaKind,
        now_ms: u64,
    ) -> Result<MediaSessionView, MediaPrintError> {
        let caller = validate_id(caller, "caller")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, "media-focus.lock", DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_locked()?;
        if state.sessions.len() >= MAX_SESSIONS {
            return Err(MediaPrintError::ResourceLimitExceeded {
                resource: "media_sessions".to_string(),
                limit: MAX_SESSIONS,
            });
        }
        let sid = format!("ms-{}", random_hex_128());
        let sess = StoredMediaSession {
            session_id: sid.clone(),
            owner_principal: caller.clone(),
            kind,
            state: PlaybackState::Idle,
            track_index: 1,
            position_ms: 0,
            output_device: state.active_output_device.clone(),
            was_playing_before_device_change: false,
            media_key_events_received: 0,
            created_at_ms: now_ms,
        };
        let view = Self::session_view(&state, &sess);
        state.sessions.insert(sid.clone(), sess);
        Self::push_audit(&mut state, now_ms, "register_session", &caller, "ok", Some(&sid), 1);
        self.save_locked(&mut state)?;
        Ok(view)
    }

    /// Acquires exclusive audio/media focus for `session_id`, transitioning any
    /// previously focused playing session to `PausedByFocusLoss`.
    pub fn acquire_focus(
        &self,
        caller: &str,
        session_id: &str,
        start_playing: bool,
        position_ms: Option<u64>,
        now_ms: u64,
    ) -> Result<MediaSessionView, MediaPrintError> {
        let caller = validate_id(caller, "caller")?;
        let sid = validate_id(session_id, "session_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, "media-focus.lock", DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_locked()?;
        let Some(existing) = state.sessions.get(&sid) else {
            return Err(MediaPrintError::SessionNotFound { session_id: sid });
        };
        if existing.owner_principal != caller && caller != "desktop-host" {
            return Err(MediaPrintError::PrincipalMismatch);
        }
        if let Some(prev_id) = state.focused_session_id.clone() {
            if prev_id != sid {
                if let Some(prev) = state.sessions.get_mut(&prev_id) {
                    if prev.state == PlaybackState::Playing {
                        prev.state = PlaybackState::PausedByFocusLoss;
                    }
                    prev.was_playing_before_device_change = false;
                }
            }
        }
        let active_dev = state.active_output_device.clone();
        state.focused_session_id = Some(sid.clone());
        let sess = state.sessions.get_mut(&sid).unwrap();
        sess.output_device = active_dev;
        if let Some(pos) = position_ms {
            sess.position_ms = pos;
        }
        if start_playing {
            sess.state = PlaybackState::Playing;
            sess.was_playing_before_device_change = false;
        }
        let sess_clone = sess.clone();
        let view = Self::session_view(&state, &sess_clone);
        Self::push_audit(&mut state, now_ms, "acquire_focus", &caller, "focused", Some(&sid), 1);
        self.save_locked(&mut state)?;
        Ok(view)
    }

    /// Releases audio/media focus for `session_id` without closing/destroying
    /// the registered session (pauses playback if currently `Playing`).
    pub fn release_focus(
        &self,
        caller: &str,
        session_id: &str,
        now_ms: u64,
    ) -> Result<MediaSessionView, MediaPrintError> {
        let caller = validate_id(caller, "caller")?;
        let sid = validate_id(session_id, "session_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, "media-focus.lock", DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_locked()?;
        let Some(existing) = state.sessions.get(&sid) else {
            return Err(MediaPrintError::SessionNotFound { session_id: sid });
        };
        if existing.owner_principal != caller && caller != "desktop-host" {
            return Err(MediaPrintError::PrincipalMismatch);
        }
        if state.focused_session_id.as_deref() == Some(sid.as_str()) {
            state.focused_session_id = None;
        }
        let sess = state.sessions.get_mut(&sid).unwrap();
        if sess.state == PlaybackState::Playing {
            sess.state = PlaybackState::Paused;
        }
        sess.was_playing_before_device_change = false;
        let sess_clone = sess.clone();
        let view = Self::session_view(&state, &sess_clone);
        Self::push_audit(&mut state, now_ms, "release_focus", &caller, "released", Some(&sid), 1);
        self.save_locked(&mut state)?;
        Ok(view)
    }

    /// Dispatches a hardware/system media key (`desktop-host` only). Strictly
    /// mutates ONLY the single currently focused session — background sessions
    /// are untouched!
    pub fn dispatch_media_key(
        &self,
        dispatcher: &str,
        key: MediaKey,
        now_ms: u64,
    ) -> Result<MediaSessionView, MediaPrintError> {
        let dispatcher = validate_id(dispatcher, "dispatcher")?;
        if dispatcher != "desktop-host" {
            return Err(MediaPrintError::PermissionDenied { caller: dispatcher });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir, "media-focus.lock", DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_locked()?;
        let Some(fid) = state.focused_session_id.clone() else {
            Self::push_audit(&mut state, now_ms, "dispatch_media_key", &dispatcher, "no_active_focus", None, 0);
            self.save_locked(&mut state)?;
            return Err(MediaPrintError::NoActiveFocus);
        };
        let Some(sess) = state.sessions.get_mut(&fid) else {
            return Err(MediaPrintError::NoActiveFocus);
        };
        sess.media_key_events_received = sess.media_key_events_received.saturating_add(1);
        match key {
            MediaKey::Play => {
                sess.state = PlaybackState::Playing;
                sess.was_playing_before_device_change = false;
            }
            MediaKey::Pause => {
                sess.state = PlaybackState::Paused;
                sess.was_playing_before_device_change = false;
            }
            MediaKey::PlayPause => {
                if sess.state == PlaybackState::Playing {
                    sess.state = PlaybackState::Paused;
                } else {
                    sess.state = PlaybackState::Playing;
                }
                sess.was_playing_before_device_change = false;
            }
            MediaKey::Next => {
                sess.track_index = sess.track_index.saturating_add(1);
                sess.position_ms = 0;
            }
            MediaKey::Prev => {
                sess.track_index = sess.track_index.saturating_sub(1).max(1);
                sess.position_ms = 0;
            }
            MediaKey::Stop => {
                sess.state = PlaybackState::Stopped;
                sess.position_ms = 0;
                sess.was_playing_before_device_change = false;
            }
        }
        let sess_clone = sess.clone();
        let view = Self::session_view(&state, &sess_clone);
        Self::push_audit(&mut state, now_ms, "dispatch_media_key", &dispatcher, "delivered", Some(&fid), 1);
        self.save_locked(&mut state)?;
        Ok(view)
    }

    /// Handles audio output device changes (`desktop-host` only):
    /// - `HeadphonesUnplugged` / `DeviceRemoved`: safely pauses focused playing
    ///   session (`PausedForDeviceChange`) preserving `position_ms` & focus.
    /// - `DeviceRestored` / `OutputSwitched`: updates `active_output_device` and
    ///   recovers `PausedForDeviceChange` playback seamlessly on the new device!
    pub fn handle_device_change(
        &self,
        dispatcher: &str,
        kind: DeviceChangeKind,
        device_id: &str,
        now_ms: u64,
    ) -> Result<Option<MediaSessionView>, MediaPrintError> {
        let dispatcher = validate_id(dispatcher, "dispatcher")?;
        if dispatcher != "desktop-host" {
            return Err(MediaPrintError::PermissionDenied { caller: dispatcher });
        }
        let dev = validate_id(device_id, "device_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, "media-focus.lock", DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_locked()?;

        let updated_view = match kind {
            DeviceChangeKind::HeadphonesUnplugged | DeviceChangeKind::DeviceRemoved => {
                // Only pause active playback if the removed/unplugged device IS the active output device!
                if dev == state.active_output_device {
                    state.active_output_device = "none-detached".to_string();
                    if let Some(ref fid) = state.focused_session_id {
                        if let Some(sess) = state.sessions.get_mut(fid) {
                            sess.output_device = "none-detached".to_string();
                            if sess.state == PlaybackState::Playing {
                                sess.state = PlaybackState::PausedForDeviceChange;
                                sess.was_playing_before_device_change = true;
                            }
                        }
                    }
                }
                state
                    .focused_session_id
                    .as_ref()
                    .and_then(|fid| state.sessions.get(fid))
                    .map(|s| Self::session_view(&state, s))
            }
            DeviceChangeKind::DeviceRestored | DeviceChangeKind::OutputSwitched => {
                state.active_output_device = dev.clone();
                if let Some(ref fid) = state.focused_session_id {
                    if let Some(sess) = state.sessions.get_mut(fid) {
                        sess.output_device = dev.clone();
                        if sess.state == PlaybackState::PausedForDeviceChange
                            && sess.was_playing_before_device_change
                        {
                            sess.state = PlaybackState::Playing;
                            sess.was_playing_before_device_change = false;
                        }
                    }
                }
                state
                    .focused_session_id
                    .as_ref()
                    .and_then(|fid| state.sessions.get(fid))
                    .map(|s| Self::session_view(&state, s))
            }
        };
        let fid_ref = state.focused_session_id.clone();
        Self::push_audit(
            &mut state,
            now_ms,
            "handle_device_change",
            &dispatcher,
            "ok",
            fid_ref.as_deref(),
            if updated_view.is_some() { 1 } else { 0 },
        );
        self.save_locked(&mut state)?;
        Ok(updated_view)
    }

    pub fn inspect_session(
        &self,
        caller: &str,
        session_id: &str,
    ) -> Result<MediaSessionView, MediaPrintError> {
        let caller = validate_id(caller, "caller")?;
        let sid = validate_id(session_id, "session_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, "media-focus.lock", DEFAULT_LOCK_TIMEOUT)?;
        let state = self.load_locked()?;
        let Some(sess) = state.sessions.get(&sid) else {
            return Err(MediaPrintError::SessionNotFound { session_id: sid });
        };
        if sess.owner_principal != caller && caller != "desktop-host" {
            return Err(MediaPrintError::PrincipalMismatch);
        }
        Ok(Self::session_view(&state, sess))
    }

    pub fn close_session(
        &self,
        caller: &str,
        session_id: &str,
        now_ms: u64,
    ) -> Result<(), MediaPrintError> {
        let caller = validate_id(caller, "caller")?;
        let sid = validate_id(session_id, "session_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, "media-focus.lock", DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_locked()?;
        let Some(sess) = state.sessions.get(&sid) else {
            return Err(MediaPrintError::SessionNotFound { session_id: sid });
        };
        if sess.owner_principal != caller && caller != "desktop-host" {
            return Err(MediaPrintError::PrincipalMismatch);
        }
        state.sessions.remove(&sid);
        if state.focused_session_id.as_deref() == Some(sid.as_str()) {
            state.focused_session_id = None;
        }
        Self::push_audit(&mut state, now_ms, "close_session", &caller, "closed", Some(&sid), 1);
        self.save_locked(&mut state)?;
        Ok(())
    }
}

// ===========================================================================
// TRACK B: Library Document Preview & Print Output Queue (`acs.print-output/1`)
// ===========================================================================

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum DocFormat {
    Pdf,
    Markdown,
    Plain,
    Png,
}

impl DocFormat {
    pub fn from_str_strict(raw: &str) -> Result<Self, MediaPrintError> {
        match raw {
            "pdf" => Ok(DocFormat::Pdf),
            "markdown" => Ok(DocFormat::Markdown),
            "plain" => Ok(DocFormat::Plain),
            "png" => Ok(DocFormat::Png),
            _ => Err(MediaPrintError::InvalidRequest {
                detail: format!("unsupported doc format '{raw}' (expected pdf|markdown|plain|png)"),
            }),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PaperOrientation {
    Portrait,
    Landscape,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct DocumentPreview {
    pub contract: String,
    pub pure_library_preview: bool,
    pub queue_side_effects: u64,
    pub format: DocFormat,
    pub paper_size: String,
    pub orientation: PaperOrientation,
    pub total_pages: u32,
    pub selected_pages: u32,
    pub copies: u32,
    pub total_sheets: u32,
    pub document_sha256: String,
}

/// Pure in-process library preview (`Design / Roadmap ACS-11`: "图片与文档预览先走库").
/// Zero filesystem/spooler/queue side effects!
pub fn render_document_preview(
    format: DocFormat,
    document_sha256: &str,
    total_pages: u32,
    page_from: u32,
    page_to: u32,
    copies: u32,
    paper_size: &str,
    orientation: PaperOrientation,
) -> Result<DocumentPreview, MediaPrintError> {
    let sha = validate_sha256_hex(document_sha256)?;
    let paper = validate_id(paper_size, "paper_size")?;
    if !matches!(paper.as_str(), "A4" | "Letter" | "A5") {
        return Err(MediaPrintError::InvalidRequest {
            detail: "paper_size must be A4|Letter|A5".to_string(),
        });
    }
    if !(1..=MAX_PAGES).contains(&total_pages) {
        return Err(MediaPrintError::InvalidRequest {
            detail: format!("total_pages must be in 1..={MAX_PAGES}"),
        });
    }
    if page_from == 0 || page_to < page_from || page_to > total_pages {
        return Err(MediaPrintError::InvalidRequest {
            detail: "invalid page range".to_string(),
        });
    }
    if !(1..=MAX_COPIES).contains(&copies) {
        return Err(MediaPrintError::InvalidRequest {
            detail: format!("copies must be in 1..={MAX_COPIES}"),
        });
    }
    let selected = page_to - page_from + 1;
    let total_sheets = selected
        .checked_mul(copies)
        .ok_or_else(|| MediaPrintError::InvalidRequest {
            detail: "total_sheets overflow".to_string(),
        })?;
    Ok(DocumentPreview {
        contract: ACS_PRINT_OUTPUT_CONTRACT.to_string(),
        pure_library_preview: true,
        queue_side_effects: 0,
        format,
        paper_size: paper,
        orientation,
        total_pages,
        selected_pages: selected,
        copies,
        total_sheets,
        document_sha256: sha,
    })
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PrintJobStatus {
    Queued,
    Printing,
    Completed,
    Failed,
    OutcomeUnknown,
    Cancelled,
}

impl PrintJobStatus {
    pub fn as_str(self) -> &'static str {
        match self {
            PrintJobStatus::Queued => "queued",
            PrintJobStatus::Printing => "printing",
            PrintJobStatus::Completed => "completed",
            PrintJobStatus::Failed => "failed",
            PrintJobStatus::OutcomeUnknown => "outcome_unknown",
            PrintJobStatus::Cancelled => "cancelled",
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct PrintJobView {
    pub job_id: String,
    pub owner_principal: String,
    pub printer_id: String,
    pub idempotency_key: String,
    pub format: DocFormat,
    pub document_sha256: String,
    pub page_count: u32,
    pub copies: u32,
    pub status: PrintJobStatus,
    pub duplicate_prevented: bool,
    pub replaces_job_id: Option<String>,
    pub physical_dispatches: u32,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct StoredPrintJob {
    job_id: String,
    owner_principal: String,
    printer_id: String,
    idempotency_key: String,
    format: DocFormat,
    document_sha256: String,
    page_count: u32,
    copies: u32,
    status: PrintJobStatus,
    replaces_job_id: Option<String>,
    physical_dispatches: u32,
    created_at_ms: u64,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
struct PersistedPrintState {
    next_audit_seq: u64,
    jobs: BTreeMap<String, StoredPrintJob>,
    /// `(owner_principal, idempotency_key)` encoded as `<owner>:<key>` -> `job_id`
    idempotency_index: BTreeMap<String, String>,
    audit: Vec<MediaPrintAuditEntry>,
}

pub struct PrintOutputService {
    state_dir: PathBuf,
}

impl PrintOutputService {
    pub fn new(state_dir: PathBuf) -> Result<Self, MediaPrintError> {
        let abs = validate_dir_ancestors_no_symlinks(&state_dir, "state_dir")?;
        create_private_dir_all(&abs, &abs)?;
        Ok(Self { state_dir: abs })
    }

    fn state_path(&self) -> PathBuf {
        self.state_dir.join("print-output-state.json")
    }

    fn backup_corrupt(&self, path: &Path, bytes: &[u8], detail: String) -> MediaPrintError {
        let bak = PathBuf::from(format!("{}.corrupt.bak", path.display()));
        if validate_path_under_root_no_symlinks(&self.state_dir, &bak, false).is_ok() {
            let _ = atomic_write_private(&bak, bytes);
        }
        MediaPrintError::CorruptStore { detail }
    }

    fn validate_state(state: &PersistedPrintState) -> Result<(), String> {
        if state.jobs.len() > MAX_PRINT_JOBS {
            return Err("jobs exceeds MAX_PRINT_JOBS".to_string());
        }
        if state.audit.len() > MAX_AUDIT_ENTRIES {
            return Err("audit exceeds MAX_AUDIT_ENTRIES".to_string());
        }
        let mut prev_seq = 0u64;
        for a in &state.audit {
            if a.seq == 0 || a.seq <= prev_seq || a.seq > state.next_audit_seq {
                return Err("print audit sequence invariant violated".to_string());
            }
            prev_seq = a.seq;
        }
        if state.idempotency_index.len() != state.jobs.len() {
            return Err("idempotency_index cardinality mismatch with jobs".to_string());
        }
        for (k, j) in &state.jobs {
            if validate_id(k, "job_id").is_err()
                || k != &j.job_id
                || validate_id(&j.owner_principal, "owner_principal").is_err()
                || validate_id(&j.printer_id, "printer_id").is_err()
                || validate_id(&j.idempotency_key, "idempotency_key").is_err()
                || validate_sha256_hex(&j.document_sha256).is_err()
                || !(1..=MAX_PAGES).contains(&j.page_count)
                || !(1..=MAX_COPIES).contains(&j.copies)
                || j.physical_dispatches != 1
            {
                return Err("print job invariant violated".to_string());
            }
            let expected_ik = format!("{}:{}", j.owner_principal, j.idempotency_key);
            if state.idempotency_index.get(&expected_ik).map(String::as_str) != Some(k.as_str()) {
                return Err("job missing reverse idempotency_index entry".to_string());
            }
            if let Some(ref repl_id) = j.replaces_job_id {
                if validate_id(repl_id, "replaces_job_id").is_err() || repl_id == k {
                    return Err("invalid replaces_job_id".to_string());
                }
                let Some(orig) = state.jobs.get(repl_id) else {
                    return Err("replaces_job_id references missing job".to_string());
                };
                if orig.owner_principal != j.owner_principal {
                    return Err("replaces_job_id crosses principal boundary".to_string());
                }
            }
        }
        for (ik, jid) in &state.idempotency_index {
            let Some(j) = state.jobs.get(jid) else {
                return Err("idempotency_index points to missing job".to_string());
            };
            let expected = format!("{}:{}", j.owner_principal, j.idempotency_key);
            if ik != &expected {
                return Err("idempotency_index key mismatch".to_string());
            }
        }
        Ok(())
    }

    fn load_locked(&self) -> Result<PersistedPrintState, MediaPrintError> {
        let p = self.state_path();
        validate_path_under_root_no_symlinks(&self.state_dir, &p, false)?;
        match std::fs::symlink_metadata(&p) {
            Ok(_) => {}
            Err(e) if e.kind() == ErrorKind::NotFound => return Ok(PersistedPrintState::default()),
            Err(e) => return Err(MediaPrintError::IoError { detail: format!("stat: {e}") }),
        }
        let bytes = read_regular_bounded(&p, MAX_STATE_FILE_BYTES)?;
        let st: PersistedPrintState = match serde_json::from_slice(&bytes) {
            Ok(s) => s,
            Err(e) => return Err(self.backup_corrupt(&p, &bytes, format!("invalid print JSON: {e}"))),
        };
        if let Err(d) = Self::validate_state(&st) {
            return Err(self.backup_corrupt(&p, &bytes, d));
        }
        Ok(st)
    }

    fn save_locked(&self, state: &mut PersistedPrintState) -> Result<(), MediaPrintError> {
        if state.audit.len() > MAX_AUDIT_ENTRIES {
            let drain = state.audit.len() - MAX_AUDIT_ENTRIES;
            state.audit.drain(0..drain);
        }
        let p = self.state_path();
        validate_path_under_root_no_symlinks(&self.state_dir, &p, false)?;
        let bytes = serde_json::to_vec_pretty(state).map_err(|e| MediaPrintError::IoError {
            detail: format!("serialize print state: {e}"),
        })?;
        atomic_write_private(&p, &bytes)
    }

    fn push_audit(
        state: &mut PersistedPrintState,
        ts_ms: u64,
        op: &str,
        caller: &str,
        outcome_code: &str,
        ref_id: Option<&str>,
        count: usize,
    ) {
        state.next_audit_seq += 1;
        state.audit.push(MediaPrintAuditEntry {
            seq: state.next_audit_seq,
            ts_ms,
            op: op.to_string(),
            caller: caller.to_string(),
            outcome_code: outcome_code.to_string(),
            ref_hash: ref_id.map(ref_hash_12),
            count,
        });
    }

    fn job_view(j: &StoredPrintJob, duplicate_prevented: bool) -> PrintJobView {
        PrintJobView {
            job_id: j.job_id.clone(),
            owner_principal: j.owner_principal.clone(),
            printer_id: j.printer_id.clone(),
            idempotency_key: j.idempotency_key.clone(),
            format: j.format,
            document_sha256: j.document_sha256.clone(),
            page_count: j.page_count,
            copies: j.copies,
            status: j.status,
            duplicate_prevented,
            replaces_job_id: j.replaces_job_id.clone(),
            physical_dispatches: j.physical_dispatches,
        }
    }

    #[allow(clippy::too_many_arguments)]
    pub fn submit_print_job(
        &self,
        owner_principal: &str,
        printer_id: &str,
        idempotency_key: &str,
        format: DocFormat,
        document_sha256: &str,
        page_count: u32,
        copies: u32,
        now_ms: u64,
    ) -> Result<PrintJobView, MediaPrintError> {
        let owner = validate_id(owner_principal, "owner_principal")?;
        let printer = validate_id(printer_id, "printer_id")?;
        let ikey = validate_id(idempotency_key, "idempotency_key")?;
        let sha = validate_sha256_hex(document_sha256)?;
        if !(1..=MAX_PAGES).contains(&page_count) || !(1..=MAX_COPIES).contains(&copies) {
            return Err(MediaPrintError::InvalidRequest {
                detail: "invalid page_count or copies".to_string(),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir, "print-output.lock", DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_locked()?;
        let composite_key = format!("{owner}:{ikey}");
        if let Some(existing_id) = state.idempotency_index.get(&composite_key).cloned() {
            if let Some(existing) = state.jobs.get(&existing_id).cloned() {
                if existing.status == PrintJobStatus::OutcomeUnknown {
                    // NEVER auto-reprint on unknown outcome!
                    Self::push_audit(
                        &mut state,
                        now_ms,
                        "submit_print_job",
                        &owner,
                        "unknown_outcome_no_auto_reprint",
                        Some(&existing_id),
                        0,
                    );
                    self.save_locked(&mut state)?;
                    return Err(MediaPrintError::UnknownOutcomeNoAutoReprint {
                        job_id: existing_id,
                    });
                }
                if existing.printer_id != printer
                    || existing.format != format
                    || existing.document_sha256 != sha
                    || existing.page_count != page_count
                    || existing.copies != copies
                {
                    Self::push_audit(
                        &mut state,
                        now_ms,
                        "submit_print_job",
                        &owner,
                        "idempotency_key_conflict",
                        Some(&existing_id),
                        0,
                    );
                    self.save_locked(&mut state)?;
                    return Err(MediaPrintError::InvalidRequest {
                        detail: "idempotency_key reused with different print payload".to_string(),
                    });
                }
                Self::push_audit(
                    &mut state,
                    now_ms,
                    "submit_print_job",
                    &owner,
                    "idempotent_dedup",
                    Some(&existing_id),
                    0,
                );
                self.save_locked(&mut state)?;
                return Ok(Self::job_view(&existing, true));
            }
        }
        if state.jobs.len() >= MAX_PRINT_JOBS {
            return Err(MediaPrintError::ResourceLimitExceeded {
                resource: "print_jobs".to_string(),
                limit: MAX_PRINT_JOBS,
            });
        }

        let job_id = format!("pj-{}", random_hex_128());
        let job = StoredPrintJob {
            job_id: job_id.clone(),
            owner_principal: owner.clone(),
            printer_id: printer,
            idempotency_key: ikey,
            format,
            document_sha256: sha,
            page_count,
            copies,
            status: PrintJobStatus::Queued,
            replaces_job_id: None,
            physical_dispatches: 1,
            created_at_ms: now_ms,
        };
        let view = Self::job_view(&job, false);
        state.jobs.insert(job_id.clone(), job);
        state.idempotency_index.insert(composite_key, job_id.clone());
        Self::push_audit(&mut state, now_ms, "submit_print_job", &owner, "queued", Some(&job_id), 1);
        self.save_locked(&mut state)?;
        Ok(view)
    }

    pub fn report_spooler_status(
        &self,
        spooler_caller: &str,
        job_id: &str,
        new_status: PrintJobStatus,
        now_ms: u64,
    ) -> Result<PrintJobView, MediaPrintError> {
        let caller = validate_id(spooler_caller, "spooler_caller")?;
        if caller != "desktop-host" {
            return Err(MediaPrintError::PermissionDenied { caller });
        }
        let jid = validate_id(job_id, "job_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, "print-output.lock", DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_locked()?;
        let Some(job) = state.jobs.get_mut(&jid) else {
            return Err(MediaPrintError::JobNotFound { job_id: jid });
        };
        if matches!(
            job.status,
            PrintJobStatus::Completed | PrintJobStatus::Cancelled | PrintJobStatus::Failed
        ) {
            return Err(MediaPrintError::JobAlreadyFinalized {
                status: job.status.as_str().to_string(),
            });
        }
        let valid_transition = matches!(
            (job.status, new_status),
            (
                PrintJobStatus::Queued,
                PrintJobStatus::Printing
                    | PrintJobStatus::Completed
                    | PrintJobStatus::Failed
                    | PrintJobStatus::OutcomeUnknown
                    | PrintJobStatus::Cancelled
            ) | (
                PrintJobStatus::Printing,
                PrintJobStatus::Completed
                    | PrintJobStatus::Failed
                    | PrintJobStatus::OutcomeUnknown
                    | PrintJobStatus::Cancelled
            ) | (
                PrintJobStatus::OutcomeUnknown,
                PrintJobStatus::Completed | PrintJobStatus::Failed
            )
        );
        if !valid_transition {
            return Err(MediaPrintError::InvalidRequest {
                detail: format!(
                    "invalid spooler status transition: {} -> {}",
                    job.status.as_str(),
                    new_status.as_str()
                ),
            });
        }
        job.status = new_status;
        let view = Self::job_view(job, false);
        Self::push_audit(
            &mut state,
            now_ms,
            "report_spooler_status",
            &caller,
            new_status.as_str(),
            Some(&jid),
            1,
        );
        self.save_locked(&mut state)?;
        Ok(view)
    }

    /// Retries a print job ONLY when safe:
    /// - `OutcomeUnknown` with `explicit_user_reprint == false` is STRICTLY
    ///   REFUSED (`unknown_outcome_no_auto_reprint`, zero duplicate print!).
    /// - `OutcomeUnknown` with `explicit_user_reprint == true` (or `Failed`)
    ///   creates an explicitly linked replacement job with a fresh key.
    pub fn retry_print_job(
        &self,
        caller: &str,
        job_id: &str,
        explicit_user_reprint: bool,
        new_idempotency_key: &str,
        now_ms: u64,
    ) -> Result<PrintJobView, MediaPrintError> {
        let caller = validate_id(caller, "caller")?;
        let jid = validate_id(job_id, "job_id")?;
        let new_ikey = validate_id(new_idempotency_key, "new_idempotency_key")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, "print-output.lock", DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_locked()?;
        let Some(orig) = state.jobs.get(&jid).cloned() else {
            return Err(MediaPrintError::JobNotFound { job_id: jid });
        };
        if orig.owner_principal != caller && caller != "desktop-host" {
            return Err(MediaPrintError::PrincipalMismatch);
        }
        let audit_outcome = match orig.status {
            PrintJobStatus::OutcomeUnknown if !explicit_user_reprint => {
                Self::push_audit(
                    &mut state,
                    now_ms,
                    "retry_print_job",
                    &caller,
                    "unknown_outcome_no_auto_reprint",
                    Some(&jid),
                    0,
                );
                self.save_locked(&mut state)?;
                return Err(MediaPrintError::UnknownOutcomeNoAutoReprint { job_id: jid });
            }
            PrintJobStatus::OutcomeUnknown => "explicit_reprint_queued",
            PrintJobStatus::Failed => "failed_retry_queued",
            PrintJobStatus::Queued | PrintJobStatus::Printing => {
                return Err(MediaPrintError::InvalidRequest {
                    detail: format!("cannot retry active job in status '{}'", orig.status.as_str()),
                });
            }
            PrintJobStatus::Completed | PrintJobStatus::Cancelled => {
                return Err(MediaPrintError::JobAlreadyFinalized {
                    status: orig.status.as_str().to_string(),
                });
            }
        };
        let composite_key = format!("{}:{new_ikey}", orig.owner_principal);
        if state.idempotency_index.contains_key(&composite_key) {
            return Err(MediaPrintError::InvalidRequest {
                detail: "new_idempotency_key already used".to_string(),
            });
        }
        if state.jobs.len() >= MAX_PRINT_JOBS {
            return Err(MediaPrintError::ResourceLimitExceeded {
                resource: "print_jobs".to_string(),
                limit: MAX_PRINT_JOBS,
            });
        }
        let repl_id = format!("pj-{}", random_hex_128());
        let repl = StoredPrintJob {
            job_id: repl_id.clone(),
            owner_principal: orig.owner_principal.clone(),
            printer_id: orig.printer_id.clone(),
            idempotency_key: new_ikey,
            format: orig.format,
            document_sha256: orig.document_sha256.clone(),
            page_count: orig.page_count,
            copies: orig.copies,
            status: PrintJobStatus::Queued,
            replaces_job_id: Some(jid),
            physical_dispatches: 1,
            created_at_ms: now_ms,
        };
        let view = Self::job_view(&repl, false);
        state.jobs.insert(repl_id.clone(), repl);
        state.idempotency_index.insert(composite_key, repl_id.clone());
        Self::push_audit(&mut state, now_ms, "retry_print_job", &caller, audit_outcome, Some(&repl_id), 1);
        self.save_locked(&mut state)?;
        Ok(view)
    }

    pub fn cancel_print_job(
        &self,
        caller: &str,
        job_id: &str,
        now_ms: u64,
    ) -> Result<PrintJobView, MediaPrintError> {
        let caller = validate_id(caller, "caller")?;
        let jid = validate_id(job_id, "job_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, "print-output.lock", DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_locked()?;
        let Some(job) = state.jobs.get_mut(&jid) else {
            return Err(MediaPrintError::JobNotFound { job_id: jid });
        };
        if job.owner_principal != caller && caller != "desktop-host" {
            return Err(MediaPrintError::PrincipalMismatch);
        }
        if !matches!(job.status, PrintJobStatus::Queued | PrintJobStatus::Printing) {
            return Err(MediaPrintError::JobAlreadyFinalized {
                status: job.status.as_str().to_string(),
            });
        }
        job.status = PrintJobStatus::Cancelled;
        let view = Self::job_view(job, false);
        Self::push_audit(&mut state, now_ms, "cancel_print_job", &caller, "cancelled", Some(&jid), 1);
        self.save_locked(&mut state)?;
        Ok(view)
    }

    pub fn inspect_job(&self, caller: &str, job_id: &str) -> Result<PrintJobView, MediaPrintError> {
        let caller = validate_id(caller, "caller")?;
        let jid = validate_id(job_id, "job_id")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, "print-output.lock", DEFAULT_LOCK_TIMEOUT)?;
        let state = self.load_locked()?;
        let Some(job) = state.jobs.get(&jid) else {
            return Err(MediaPrintError::JobNotFound { job_id: jid });
        };
        if job.owner_principal != caller && caller != "desktop-host" {
            return Err(MediaPrintError::PrincipalMismatch);
        }
        Ok(Self::job_view(job, false))
    }

    pub fn total_physical_dispatches_for(&self, caller: &str) -> Result<u32, MediaPrintError> {
        let caller = validate_id(caller, "caller")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, "print-output.lock", DEFAULT_LOCK_TIMEOUT)?;
        let state = self.load_locked()?;
        Ok(state
            .jobs
            .values()
            .filter(|j| caller == "desktop-host" || j.owner_principal == caller)
            .fold(0u32, |acc, j| acc.saturating_add(j.physical_dispatches)))
    }
}

// ===========================================================================
// Strict CLI Harnesses (`--acs-media-op`, `--acs-print-op`, `--acs-media-print-verify`)
// ===========================================================================

fn parse_cli_flags(
    args: &[String],
    trigger_flag: &str,
    allowed_value_flags: &[&str],
) -> Result<BTreeMap<String, String>, String> {
    let mut parsed = BTreeMap::new();
    let start = if args.first().map(|s| s.starts_with("--")).unwrap_or(false) {
        0
    } else {
        1
    };
    let mut i = start;
    let mut saw_trigger = false;
    while i < args.len() {
        let flag = &args[i];
        if flag == trigger_flag {
            if saw_trigger {
                return Err(format!("duplicate flag '{flag}'"));
            }
            saw_trigger = true;
            i += 1;
            continue;
        }
        if !allowed_value_flags.contains(&flag.as_str()) {
            return Err(format!("unknown or unexpected argument '{flag}'"));
        }
        if i + 1 >= args.len() {
            return Err(format!("missing value for flag '{flag}'"));
        }
        let val = &args[i + 1];
        if val.starts_with("--") {
            return Err(format!("missing value for flag '{flag}' (got next flag '{val}')"));
        }
        if parsed.insert(flag.clone(), val.clone()).is_some() {
            return Err(format!("duplicate flag '{flag}'"));
        }
        i += 2;
    }
    Ok(parsed)
}

fn require_flag<'a>(flags: &'a BTreeMap<String, String>, key: &str) -> Result<&'a str, String> {
    flags
        .get(key)
        .map(String::as_str)
        .ok_or_else(|| format!("missing required flag '{key}'"))
}

fn parse_u64_flag(flags: &BTreeMap<String, String>, key: &str, default: u64) -> Result<u64, String> {
    match flags.get(key) {
        Some(v) => v.parse::<u64>().map_err(|_| format!("{key} must be u64")),
        None => Ok(default),
    }
}

fn parse_u32_flag(flags: &BTreeMap<String, String>, key: &str, default: u32) -> Result<u32, String> {
    match flags.get(key) {
        Some(v) => v.parse::<u32>().map_err(|_| format!("{key} must be u32")),
        None => Ok(default),
    }
}

fn parse_bool_flag(flags: &BTreeMap<String, String>, key: &str, default: bool) -> Result<bool, String> {
    match flags.get(key).map(String::as_str) {
        Some("true") | Some("1") => Ok(true),
        Some("false") | Some("0") => Ok(false),
        Some(other) => Err(format!("{key} must be true|false (got '{other}')")),
        None => Ok(default),
    }
}

pub fn run_media_op_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(
        args,
        "--acs-media-op",
        &[
            "--state-dir",
            "--op",
            "--caller",
            "--kind",
            "--session-id",
            "--play",
            "--position-ms",
            "--key",
            "--event",
            "--device-id",
            "--now-ms",
        ],
    )?;
    let state_dir = PathBuf::from(require_flag(&flags, "--state-dir")?);
    let op = require_flag(&flags, "--op")?;
    let caller = flags.get("--caller").map(String::as_str).unwrap_or("auto-music");
    let now_ms = parse_u64_flag(&flags, "--now-ms", 1_700_000_000_000)?;
    let svc = MediaFocusService::new(state_dir).map_err(|e| e.to_string())?;

    let out: serde_json::Value = match op {
        "register" => {
            let kind = match flags.get("--kind").map(String::as_str).unwrap_or("music") {
                "music" => MediaKind::Music,
                "video" => MediaKind::Video,
                other => return Err(format!("invalid --kind '{other}'")),
            };
            serde_json::to_value(svc.register_session(caller, kind, now_ms).map_err(|e| e.to_string())?).unwrap()
        }
        "focus" => {
            let sid = require_flag(&flags, "--session-id")?;
            let play = parse_bool_flag(&flags, "--play", true)?;
            let pos = match flags.get("--position-ms") {
                Some(v) => Some(v.parse::<u64>().map_err(|_| "--position-ms must be u64".to_string())?),
                None => None,
            };
            serde_json::to_value(
                svc.acquire_focus(caller, sid, play, pos, now_ms)
                    .map_err(|e| e.to_string())?,
            )
            .unwrap()
        }
        "release_focus" => {
            let sid = require_flag(&flags, "--session-id")?;
            serde_json::to_value(
                svc.release_focus(caller, sid, now_ms)
                    .map_err(|e| e.to_string())?,
            )
            .unwrap()
        }
        "media_key" => {
            let key = match require_flag(&flags, "--key")? {
                "play" => MediaKey::Play,
                "pause" => MediaKey::Pause,
                "play_pause" => MediaKey::PlayPause,
                "next" => MediaKey::Next,
                "prev" => MediaKey::Prev,
                "stop" => MediaKey::Stop,
                other => return Err(format!("invalid --key '{other}'")),
            };
            serde_json::to_value(svc.dispatch_media_key(caller, key, now_ms).map_err(|e| e.to_string())?).unwrap()
        }
        "device_change" => {
            let ev = match require_flag(&flags, "--event")? {
                "headphones_unplugged" => DeviceChangeKind::HeadphonesUnplugged,
                "device_removed" => DeviceChangeKind::DeviceRemoved,
                "device_restored" => DeviceChangeKind::DeviceRestored,
                "output_switched" => DeviceChangeKind::OutputSwitched,
                other => return Err(format!("invalid --event '{other}'")),
            };
            let dev = require_flag(&flags, "--device-id")?;
            serde_json::to_value(
                svc.handle_device_change(caller, ev, dev, now_ms)
                    .map_err(|e| e.to_string())?,
            )
            .unwrap()
        }
        "inspect" => {
            let sid = require_flag(&flags, "--session-id")?;
            serde_json::to_value(svc.inspect_session(caller, sid).map_err(|e| e.to_string())?).unwrap()
        }
        "close" => {
            let sid = require_flag(&flags, "--session-id")?;
            svc.close_session(caller, sid, now_ms).map_err(|e| e.to_string())?;
            serde_json::json!({ "ok": true, "closed": sid })
        }
        other => return Err(format!("unsupported --op '{other}'")),
    };
    println!("{}", serde_json::to_string_pretty(&out).unwrap());
    Ok(())
}

pub fn run_print_op_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(
        args,
        "--acs-print-op",
        &[
            "--state-dir",
            "--op",
            "--caller",
            "--printer-id",
            "--idempotency-key",
            "--format",
            "--sha256",
            "--pages",
            "--page-from",
            "--page-to",
            "--copies",
            "--paper",
            "--orientation",
            "--job-id",
            "--status",
            "--explicit-reprint",
            "--now-ms",
        ],
    )?;
    let op = require_flag(&flags, "--op")?;
    let caller = flags.get("--caller").map(String::as_str).unwrap_or("018-book-reader");
    let now_ms = parse_u64_flag(&flags, "--now-ms", 1_700_000_000_000)?;

    // Pure library preview works WITHOUT any --state-dir or PrintOutputService!
    if op == "preview" {
        let fmt = DocFormat::from_str_strict(flags.get("--format").map(String::as_str).unwrap_or("pdf"))
            .map_err(|e| e.to_string())?;
        let sha = require_flag(&flags, "--sha256")?;
        let pages = parse_u32_flag(&flags, "--pages", 10)?;
        let from = parse_u32_flag(&flags, "--page-from", 1)?;
        let to = parse_u32_flag(&flags, "--page-to", pages)?;
        let copies = parse_u32_flag(&flags, "--copies", 1)?;
        let paper = flags.get("--paper").map(String::as_str).unwrap_or("A4");
        let orient = match flags.get("--orientation").map(String::as_str).unwrap_or("portrait") {
            "portrait" => PaperOrientation::Portrait,
            "landscape" => PaperOrientation::Landscape,
            other => return Err(format!("invalid --orientation '{other}'")),
        };
        let preview = render_document_preview(fmt, sha, pages, from, to, copies, paper, orient)
            .map_err(|e| e.to_string())?;
        println!("{}", serde_json::to_string_pretty(&preview).unwrap());
        return Ok(());
    }

    let state_dir = PathBuf::from(require_flag(&flags, "--state-dir")?);
    let svc = PrintOutputService::new(state_dir).map_err(|e| e.to_string())?;
    let out: serde_json::Value = match op {
        "submit" => {
            let printer = require_flag(&flags, "--printer-id")?;
            let ikey = require_flag(&flags, "--idempotency-key")?;
            let fmt = DocFormat::from_str_strict(flags.get("--format").map(String::as_str).unwrap_or("pdf"))
                .map_err(|e| e.to_string())?;
            let sha = require_flag(&flags, "--sha256")?;
            let pages = parse_u32_flag(&flags, "--pages", 5)?;
            let copies = parse_u32_flag(&flags, "--copies", 1)?;
            serde_json::to_value(
                svc.submit_print_job(caller, printer, ikey, fmt, sha, pages, copies, now_ms)
                    .map_err(|e| e.to_string())?,
            )
            .unwrap()
        }
        "report_status" => {
            let jid = require_flag(&flags, "--job-id")?;
            let st = match require_flag(&flags, "--status")? {
                "queued" => PrintJobStatus::Queued,
                "printing" => PrintJobStatus::Printing,
                "completed" => PrintJobStatus::Completed,
                "failed" => PrintJobStatus::Failed,
                "outcome_unknown" => PrintJobStatus::OutcomeUnknown,
                "cancelled" => PrintJobStatus::Cancelled,
                other => return Err(format!("invalid --status '{other}'")),
            };
            serde_json::to_value(
                svc.report_spooler_status(caller, jid, st, now_ms)
                    .map_err(|e| e.to_string())?,
            )
            .unwrap()
        }
        "retry" => {
            let jid = require_flag(&flags, "--job-id")?;
            let explicit = parse_bool_flag(&flags, "--explicit-reprint", false)?;
            let new_key = require_flag(&flags, "--idempotency-key")?;
            serde_json::to_value(
                svc.retry_print_job(caller, jid, explicit, new_key, now_ms)
                    .map_err(|e| e.to_string())?,
            )
            .unwrap()
        }
        "cancel" => {
            let jid = require_flag(&flags, "--job-id")?;
            serde_json::to_value(svc.cancel_print_job(caller, jid, now_ms).map_err(|e| e.to_string())?).unwrap()
        }
        "inspect" => {
            let jid = require_flag(&flags, "--job-id")?;
            serde_json::to_value(svc.inspect_job(caller, jid).map_err(|e| e.to_string())?).unwrap()
        }
        "dispatches" => {
            let total = svc.total_physical_dispatches_for(caller).map_err(|e| e.to_string())?;
            serde_json::json!({ "caller": caller, "total_physical_dispatches": total })
        }
        other => return Err(format!("unsupported --op '{other}'")),
    };
    println!("{}", serde_json::to_string_pretty(&out).unwrap());
    Ok(())
}

pub fn run_media_print_verify_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(args, "--acs-media-print-verify", &["--state-dir", "--track"])?;
    let state_dir = PathBuf::from(require_flag(&flags, "--state-dir")?);
    let track = flags.get("--track").map(String::as_str).unwrap_or("all");
    if !matches!(track, "media" | "print" | "all") {
        return Err(format!("unsupported --track '{track}' (expected media|print|all)"));
    }
    let now = 1_700_000_000_000u64;

    let mut media_ok = false;
    let mut print_ok = false;

    if track == "media" || track == "all" {
        let msvc = MediaFocusService::new(state_dir.join("media")).map_err(|e| e.to_string())?;
        let s_music = msvc.register_session("auto-music", MediaKind::Music, now).map_err(|e| e.to_string())?;
        let s_video = msvc.register_session("auto-video", MediaKind::Video, now + 1).map_err(|e| e.to_string())?;
        msvc.acquire_focus("auto-music", &s_music.session_id, true, Some(12_000), now + 2).map_err(|e| e.to_string())?;
        msvc.acquire_focus("auto-video", &s_video.session_id, true, Some(45_000), now + 3).map_err(|e| e.to_string())?;
        // Music lost focus -> paused; media key Next affects ONLY video!
        let m_after = msvc.inspect_session("auto-music", &s_music.session_id).map_err(|e| e.to_string())?;
        if m_after.state != PlaybackState::PausedByFocusLoss {
            return Err("music session did not pause on focus loss".to_string());
        }
        let v_key = msvc.dispatch_media_key("desktop-host", MediaKey::Pause, now + 4).map_err(|e| e.to_string())?;
        let m_check = msvc.inspect_session("auto-music", &s_music.session_id).map_err(|e| e.to_string())?;
        if v_key.session_id != s_video.session_id || m_check.media_key_events_received != 0 {
            return Err("media key affected non-focused session".to_string());
        }
        // Switch to bt-earbuds, unplug active bt-earbuds -> pause preserving position -> switch to usb-dac -> resumes!
        msvc.dispatch_media_key("desktop-host", MediaKey::Play, now + 5).map_err(|e| e.to_string())?;
        msvc.handle_device_change("desktop-host", DeviceChangeKind::OutputSwitched, "bt-earbuds", now + 6)
            .map_err(|e| e.to_string())?;
        let unplugged = msvc
            .handle_device_change("desktop-host", DeviceChangeKind::HeadphonesUnplugged, "bt-earbuds", now + 7)
            .map_err(|e| e.to_string())?
            .ok_or_else(|| "missing session on unplug".to_string())?;
        if unplugged.state != PlaybackState::PausedForDeviceChange || unplugged.position_ms != 45_000 {
            return Err("device unplug did not safely pause preserving position".to_string());
        }
        let restored = msvc
            .handle_device_change("desktop-host", DeviceChangeKind::OutputSwitched, "usb-dac", now + 8)
            .map_err(|e| e.to_string())?
            .ok_or_else(|| "missing session on restore".to_string())?;
        if restored.state != PlaybackState::Playing || restored.output_device != "usb-dac" || restored.position_ms != 45_000 {
            return Err("device switch did not recover playback cleanly".to_string());
        }
        media_ok = true;
    }

    if track == "print" || track == "all" {
        let sha = sha256_hex(b"sample-ebook-chapter-1");
        let prev = render_document_preview(DocFormat::Pdf, &sha, 12, 2, 5, 2, "A4", PaperOrientation::Portrait)
            .map_err(|e| e.to_string())?;
        if !prev.pure_library_preview || prev.queue_side_effects != 0 || prev.total_sheets != 8 {
            return Err("pure library preview mismatch".to_string());
        }
        let psvc = PrintOutputService::new(state_dir.join("print")).map_err(|e| e.to_string())?;
        let job = psvc
            .submit_print_job("018-book-reader", "hp-laser-1", "req-book-1", DocFormat::Pdf, &sha, 4, 2, now + 10)
            .map_err(|e| e.to_string())?;
        psvc.report_spooler_status("desktop-host", &job.job_id, PrintJobStatus::OutcomeUnknown, now + 11)
            .map_err(|e| e.to_string())?;
        // Duplicate submit AND non-explicit retry MUST fail closed (no auto-reprint!)
        match psvc.submit_print_job("018-book-reader", "hp-laser-1", "req-book-1", DocFormat::Pdf, &sha, 4, 2, now + 12) {
            Err(MediaPrintError::UnknownOutcomeNoAutoReprint { .. }) => {}
            _ => return Err("unknown outcome allowed duplicate submit".to_string()),
        }
        match psvc.retry_print_job("018-book-reader", &job.job_id, false, "req-book-2", now + 13) {
            Err(MediaPrintError::UnknownOutcomeNoAutoReprint { .. }) => {}
            _ => return Err("unknown outcome allowed non-explicit retry".to_string()),
        }
        if psvc.total_physical_dispatches_for("018-book-reader").map_err(|e| e.to_string())? != 1 {
            return Err("unknown outcome caused duplicate physical dispatch".to_string());
        }
        print_ok = true;
    }

    println!(
        "{}",
        serde_json::to_string_pretty(&serde_json::json!({
            "track": track,
            "ok": true,
            "media_track_ok": media_ok,
            "print_track_ok": print_ok,
        }))
        .unwrap()
    );
    Ok(())
}

// ===========================================================================
// Unit Tests (Two Independent Test Suites: Media Focus & Print Output)
// ===========================================================================

#[cfg(test)]
mod tests {
    use super::*;

    fn temp_dir(prefix: &str) -> PathBuf {
        let p = std::env::temp_dir().join(format!(
            "autoos-acs11-{prefix}-{}-{}",
            std::process::id(),
            &random_hex_128()[..8]
        ));
        std::fs::create_dir_all(&p).unwrap();
        p
    }

    #[test]
    fn acs11_track_a_media_focus_key_isolation_and_device_recovery() {
        let root = temp_dir("media");
        let svc = MediaFocusService::new(root.join("media")).unwrap();
        let now = 1_700_000_000_000u64;

        // No active focus -> media key returns no_active_focus
        assert_eq!(
            svc.dispatch_media_key("desktop-host", MediaKey::PlayPause, now)
                .unwrap_err()
                .error_code(),
            "no_active_focus"
        );

        let music = svc.register_session("auto-music", MediaKind::Music, now + 1).unwrap();
        let video = svc.register_session("auto-video", MediaKind::Video, now + 2).unwrap();

        // Cross-principal focus hijack denied
        assert_eq!(
            svc.acquire_focus("auto-video", &music.session_id, true, None, now + 3)
                .unwrap_err()
                .error_code(),
            "principal_mismatch"
        );

        // Music plays -> Video takes focus -> Music paused by focus loss
        svc.acquire_focus("auto-music", &music.session_id, true, Some(30_000), now + 4).unwrap();
        svc.acquire_focus("auto-video", &video.session_id, true, Some(90_000), now + 5).unwrap();
        let m1 = svc.inspect_session("auto-music", &music.session_id).unwrap();
        assert_eq!(m1.state, PlaybackState::PausedByFocusLoss);
        assert!(!m1.has_focus);

        // Media key affects ONLY video
        let v_next = svc.dispatch_media_key("desktop-host", MediaKey::Next, now + 6).unwrap();
        assert_eq!(v_next.session_id, video.session_id);
        assert_eq!(v_next.track_index, 2);
        let m2 = svc.inspect_session("auto-music", &music.session_id).unwrap();
        assert_eq!(m2.track_index, 1);
        assert_eq!(m2.media_key_events_received, 0);

        // Switch to bt-1, verify unrelated device removal does NOT pause bt-1, then unplug bt-1 -> pauses safely; restore -> resumes!
        svc.acquire_focus("auto-video", &video.session_id, true, Some(15_500), now + 7).unwrap();
        svc.handle_device_change("desktop-host", DeviceChangeKind::OutputSwitched, "bt-1", now + 8).unwrap();
        let still_playing = svc
            .handle_device_change("desktop-host", DeviceChangeKind::DeviceRemoved, "usb-unrelated", now + 9)
            .unwrap()
            .unwrap();
        assert_eq!(still_playing.state, PlaybackState::Playing);
        assert_eq!(still_playing.output_device, "bt-1");

        let paused = svc
            .handle_device_change("desktop-host", DeviceChangeKind::HeadphonesUnplugged, "bt-1", now + 10)
            .unwrap()
            .unwrap();
        assert_eq!(paused.state, PlaybackState::PausedForDeviceChange);
        assert_eq!(paused.position_ms, 15_500);

        let rec = svc
            .handle_device_change("desktop-host", DeviceChangeKind::DeviceRestored, "bt-1", now + 11)
            .unwrap()
            .unwrap();
        assert_eq!(rec.state, PlaybackState::Playing);
        assert_eq!(rec.output_device, "bt-1");
        assert_eq!(rec.position_ms, 15_500);

        // release_focus clears focus without closing the session
        let rel = svc.release_focus("auto-video", &video.session_id, now + 12).unwrap();
        assert!(!rel.has_focus && rel.state == PlaybackState::Paused);
        assert_eq!(
            svc.dispatch_media_key("desktop-host", MediaKey::Play, now + 13)
                .unwrap_err()
                .error_code(),
            "no_active_focus"
        );

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn acs11_track_b_library_preview_ownership_and_no_auto_reprint_on_unknown() {
        let root = temp_dir("print");
        let sha = sha256_hex(b"editor-document-v1");

        // Pure in-process preview with 0 queue side effects
        let prev = render_document_preview(DocFormat::Markdown, &sha, 6, 1, 3, 2, "A4", PaperOrientation::Landscape).unwrap();
        assert!(prev.pure_library_preview && prev.queue_side_effects == 0 && prev.total_sheets == 6);

        let svc = PrintOutputService::new(root.join("print")).unwrap();
        let now = 1_700_000_000_000u64;

        let j1 = svc
            .submit_print_job("auto-editor", "office-printer", "ed-key-1", DocFormat::Markdown, &sha, 3, 2, now)
            .unwrap();
        // Same idempotency_key while Queued deduplicates cleanly
        let j1_dup = svc
            .submit_print_job("auto-editor", "office-printer", "ed-key-1", DocFormat::Markdown, &sha, 3, 2, now + 1)
            .unwrap();
        assert_eq!(j1_dup.job_id, j1.job_id);
        assert!(j1_dup.duplicate_prevented);

        // Cross-principal inspect & cancel denied
        assert_eq!(
            svc.inspect_job("018-book-reader", &j1.job_id).unwrap_err().error_code(),
            "principal_mismatch"
        );
        assert_eq!(
            svc.cancel_print_job("018-book-reader", &j1.job_id, now + 2).unwrap_err().error_code(),
            "principal_mismatch"
        );

        // Spooler enters OutcomeUnknown -> NEVER auto-reprint!
        svc.report_spooler_status("desktop-host", &j1.job_id, PrintJobStatus::OutcomeUnknown, now + 3).unwrap();
        assert_eq!(
            svc.submit_print_job("auto-editor", "office-printer", "ed-key-1", DocFormat::Markdown, &sha, 3, 2, now + 4)
                .unwrap_err()
                .error_code(),
            "unknown_outcome_no_auto_reprint"
        );
        assert_eq!(
            svc.retry_print_job("auto-editor", &j1.job_id, false, "ed-key-2", now + 5)
                .unwrap_err()
                .error_code(),
            "unknown_outcome_no_auto_reprint"
        );
        assert_eq!(svc.total_physical_dispatches_for("auto-editor").unwrap(), 1);

        // Explicit user-confirmed reprint creates linked replacement job
        let j2 = svc
            .retry_print_job("auto-editor", &j1.job_id, true, "ed-key-2", now + 6)
            .unwrap();
        assert_eq!(j2.replaces_job_id.as_deref(), Some(j1.job_id.as_str()));
        assert_eq!(svc.total_physical_dispatches_for("auto-editor").unwrap(), 2);

        // P1-1: Reusing idempotency_key with different payload rejected!
        let other_sha = sha256_hex(b"other-document");
        assert_eq!(
            svc.submit_print_job("auto-editor", "office-printer", "ed-key-2", DocFormat::Pdf, &other_sha, 9, 1, now + 7)
                .unwrap_err()
                .error_code(),
            "invalid_request"
        );
        // P1-2: Invalid spooler transitions rejected (Queued->Queued, OutcomeUnknown->Queued/Cancelled)
        assert_eq!(
            svc.report_spooler_status("desktop-host", &j2.job_id, PrintJobStatus::Queued, now + 8)
                .unwrap_err()
                .error_code(),
            "invalid_request"
        );
        assert_eq!(
            svc.report_spooler_status("desktop-host", &j1.job_id, PrintJobStatus::Queued, now + 9)
                .unwrap_err()
                .error_code(),
            "invalid_request"
        );
        assert_eq!(
            svc.report_spooler_status("desktop-host", &j1.job_id, PrintJobStatus::Cancelled, now + 10)
                .unwrap_err()
                .error_code(),
            "invalid_request"
        );
        // OutcomeUnknown CAN reconcile to terminal Completed/Failed
        let reconciled = svc
            .report_spooler_status("desktop-host", &j1.job_id, PrintJobStatus::Completed, now + 11)
            .unwrap();
        assert_eq!(reconciled.status, PrintJobStatus::Completed);

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn acs11_review_hardening_corrupt_invariants_for_media_and_print() {
        let root = temp_dir("corrupt");
        let pdir = root.join("print");
        let psvc = PrintOutputService::new(pdir.clone()).unwrap();
        let sha = sha256_hex(b"doc");
        // Tampered missing reverse idempotency_index rejected as corrupt_store
        let bad_print = serde_json::json!({
            "next_audit_seq": 0,
            "jobs": {
                "pj-1": {
                    "job_id": "pj-1",
                    "owner_principal": "auto-editor",
                    "printer_id": "p1",
                    "idempotency_key": "k1",
                    "format": "pdf",
                    "document_sha256": sha,
                    "page_count": 1,
                    "copies": 1,
                    "status": "outcome_unknown",
                    "replaces_job_id": null,
                    "physical_dispatches": 1,
                    "created_at_ms": 1
                }
            },
            "idempotency_index": {},
            "audit": []
        });
        std::fs::write(pdir.join("print-output-state.json"), serde_json::to_vec(&bad_print).unwrap()).unwrap();
        assert_eq!(
            psvc.total_physical_dispatches_for("auto-editor").unwrap_err().error_code(),
            "corrupt_store"
        );

        // Tampered two Playing sessions rejected as corrupt_store
        let mdir = root.join("media");
        let msvc = MediaFocusService::new(mdir.clone()).unwrap();
        let bad_media = serde_json::json!({
            "next_audit_seq": 0,
            "active_output_device": "speakers-default",
            "focused_session_id": "ms-1",
            "sessions": {
                "ms-1": {
                    "session_id": "ms-1",
                    "owner_principal": "auto-music",
                    "kind": "music",
                    "state": "playing",
                    "track_index": 1,
                    "position_ms": 0,
                    "output_device": "speakers-default",
                    "was_playing_before_device_change": false,
                    "media_key_events_received": 0,
                    "created_at_ms": 1
                },
                "ms-2": {
                    "session_id": "ms-2",
                    "owner_principal": "auto-video",
                    "kind": "video",
                    "state": "playing",
                    "track_index": 1,
                    "position_ms": 0,
                    "output_device": "speakers-default",
                    "was_playing_before_device_change": false,
                    "media_key_events_received": 0,
                    "created_at_ms": 2
                }
            },
            "audit": []
        });
        std::fs::write(mdir.join("media-focus-state.json"), serde_json::to_vec(&bad_media).unwrap()).unwrap();
        assert_eq!(
            msvc.inspect_session("auto-music", "ms-1").unwrap_err().error_code(),
            "corrupt_store"
        );

        let _ = std::fs::remove_dir_all(&root);
    }
}
