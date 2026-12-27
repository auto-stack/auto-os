//! PLAN-136 (ACS-10): Per-Source Authorized Local Search & Explicitly Enabled
//! Cancellable AI Assist with Verifiable Quota Accounting (`acs.search-ai/1`).
//!
//! Design invariants (Roadmap ACS-10):
//! - Per-source local query (`notes`, `jade`, `launcher`, `downloads`, `settings`)
//!   without forcing a monolithic cross-app shared index.
//! - Each source returns ONLY entries accessible to the current caller (source ACL
//!   AND item visibility scope); unauthorized explicit source requests fail closed
//!   with `permission_denied`.
//! - Default local search NEVER uploads content (`local_only == true`,
//!   `remote_upload_bytes == 0`); requesting content upload fails closed with
//!   `local_upload_forbidden`.
//! - Caller-scoped query caches are purged IMMEDIATELY upon `revoke_source_access`
//!   so revoked entries never leak from cache.
//! - AI assist is disabled by default (`ai_enabled == false`) and requires explicit
//!   opt-in; streams are cancellable (`cancel_ai_stream`) with strict token quota
//!   conservation (`used_tokens + reserved_tokens + remaining_tokens == quota_limit_tokens`).
//! - Storage enforces private `0o700`/`0o600` perms, Unix `(dev, ino)` TOCTOU
//!   checks, kernel `File::try_lock()`, full ancestor-to-leaf symlink/`..`
//!   rejection, `.corrupt.bak` recovery, bounded collections, and content-free audit.

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fmt;
use std::fs::{File, OpenOptions, TryLockError};
use std::io::{ErrorKind, Read, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

pub const ACS_SEARCH_AI_CONTRACT: &str = "acs.search-ai/1";
const MAX_ID_LEN: usize = 64;
const MAX_QUERY_LEN: usize = 256;
const MAX_TITLE_LEN: usize = 128;
const MAX_SNIPPET_LEN: usize = 512;
const MAX_PROMPT_LEN: usize = 1024;
const MAX_ITEMS: usize = 1_024;
const MAX_CACHE_ENTRIES: usize = 256;
const MAX_STREAMS: usize = 128;
const MAX_PRINCIPALS: usize = 256;
const MAX_AUDIT_ENTRIES: usize = 512;
const MAX_STATE_FILE_BYTES: u64 = 2 * 1024 * 1024;
const DEFAULT_QUOTA_TOKENS: u64 = 1_000;
const TOKENS_PER_CHUNK: u64 = 25;
const DEFAULT_LOCK_TIMEOUT: Duration = Duration::from_secs(5);
static TMP_SEQ: AtomicU64 = AtomicU64::new(1);

// ---------------------------------------------------------------------------
// Types & Errors
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ItemVisibility {
    /// Visible to any caller granted read access to the owning source.
    SourceShared,
    /// Visible ONLY to the exact `owner_principal` (or `desktop-host`) AND
    /// still requires source read authorization.
    PrincipalScoped,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SearchItem {
    pub item_id: String,
    pub source_id: String,
    pub owner_principal: String,
    pub visibility: ItemVisibility,
    pub title: String,
    pub snippet: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SearchHit {
    pub item_id: String,
    pub source_id: String,
    pub title: String,
    pub snippet: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SearchResponse {
    pub contract: String,
    pub caller: String,
    pub queried_sources: Vec<String>,
    pub from_cache: bool,
    pub local_only: bool,
    pub remote_upload_bytes: u64,
    pub hits: Vec<SearchHit>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum StreamStatus {
    Streaming,
    Completed,
    Cancelled,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct AiStreamView {
    pub stream_id: String,
    pub caller: String,
    pub status: StreamStatus,
    pub emitted_chunks: usize,
    pub total_chunks: usize,
    pub tokens_consumed: u64,
    pub tokens_reserved: u64,
    pub local_only: bool,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct AiChunkOutcome {
    pub stream_id: String,
    pub status: StreamStatus,
    pub chunk_index: usize,
    pub chunk_text: String,
    pub chunk_tokens: u64,
    pub total_tokens_consumed: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct QuotaLedgerView {
    pub caller: String,
    pub ai_enabled: bool,
    pub quota_limit_tokens: u64,
    pub used_tokens: u64,
    pub reserved_tokens: u64,
    pub remaining_tokens: u64,
    pub completed_streams: u64,
    pub cancelled_streams: u64,
}

/// Content-free audit entry: zero queries, zero titles/snippets, zero prompts, zero paths.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SearchAiAuditEntry {
    pub seq: u64,
    pub ts_ms: u64,
    pub op: String,
    pub caller: String,
    pub outcome_code: String,
    pub ref_hash: Option<String>,
    pub count: usize,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum SearchAiError {
    InvalidIdentifier { detail: String },
    InvalidRequest { detail: String },
    UnknownSource { source_id: String },
    PermissionDenied { caller: String, source_id: String },
    LocalUploadForbidden,
    AiNotEnabled,
    QuotaExceeded { requested: u64, remaining: u64 },
    StreamNotFound { stream_id: String },
    StreamCancelled { stream_id: String },
    StreamCompleted { stream_id: String },
    ResourceLimitExceeded { resource: String, limit: usize },
    PathViolation { detail: String },
    CorruptStore { detail: String },
    LockTimeout,
    IoError { detail: String },
}

impl SearchAiError {
    pub fn error_code(&self) -> &'static str {
        match self {
            SearchAiError::InvalidIdentifier { .. } => "invalid_identifier",
            SearchAiError::InvalidRequest { .. } => "invalid_request",
            SearchAiError::UnknownSource { .. } => "unknown_source",
            SearchAiError::PermissionDenied { .. } => "permission_denied",
            SearchAiError::LocalUploadForbidden => "local_upload_forbidden",
            SearchAiError::AiNotEnabled => "ai_not_enabled",
            SearchAiError::QuotaExceeded { .. } => "quota_exceeded",
            SearchAiError::StreamNotFound { .. } => "stream_not_found",
            SearchAiError::StreamCancelled { .. } => "stream_cancelled",
            SearchAiError::StreamCompleted { .. } => "stream_completed",
            SearchAiError::ResourceLimitExceeded { .. } => "resource_limit_exceeded",
            SearchAiError::PathViolation { .. } => "path_violation",
            SearchAiError::CorruptStore { .. } => "corrupt_store",
            SearchAiError::LockTimeout => "lock_timeout",
            SearchAiError::IoError { .. } => "io_error",
        }
    }
}

impl fmt::Display for SearchAiError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.error_code())
    }
}

impl std::error::Error for SearchAiError {}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct CachedQueryEntry {
    caller: String,
    source_id: String,
    query_norm: String,
    hits: Vec<SearchHit>,
    cached_at_ms: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct StoredStream {
    stream_id: String,
    caller: String,
    status: StreamStatus,
    chunks: Vec<String>,
    emitted_chunks: usize,
    tokens_consumed: u64,
    tokens_reserved: u64,
    local_only: bool,
    created_at_ms: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct CallerQuota {
    quota_limit_tokens: u64,
    used_tokens: u64,
    reserved_tokens: u64,
    completed_streams: u64,
    cancelled_streams: u64,
}

impl Default for CallerQuota {
    fn default() -> Self {
        Self {
            quota_limit_tokens: DEFAULT_QUOTA_TOKENS,
            used_tokens: 0,
            reserved_tokens: 0,
            completed_streams: 0,
            cancelled_streams: 0,
        }
    }
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
struct PersistedSearchAiState {
    next_audit_seq: u64,
    /// AI is explicitly OFF by default (`Design / Roadmap ACS-10`).
    ai_enabled: bool,
    /// `caller` -> set of authorized `source_id`s
    source_grants: BTreeMap<String, BTreeSet<String>>,
    /// Per-source local items: `source_id` -> (`item_id` -> `SearchItem`)
    source_items: BTreeMap<String, BTreeMap<String, SearchItem>>,
    /// Caller-scoped query cache keyed by `<caller>\0<source_id>\0<query_norm>`
    query_cache: BTreeMap<String, CachedQueryEntry>,
    /// Per-caller AI quota ledger
    quotas: BTreeMap<String, CallerQuota>,
    /// Active / completed / cancelled AI streams
    streams: BTreeMap<String, StoredStream>,
    audit: Vec<SearchAiAuditEntry>,
}

// ---------------------------------------------------------------------------
// Validation, Safe FS, Locking & CSPRNG Helpers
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

fn validate_id(raw: &str, label: &str) -> Result<String, SearchAiError> {
    if raw.is_empty()
        || raw.len() > MAX_ID_LEN
        || raw == "."
        || raw == ".."
        || raw.contains("..")
        || !raw
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
    {
        return Err(SearchAiError::InvalidIdentifier {
            detail: format!("{label} must be 1..={MAX_ID_LEN} ASCII [A-Za-z0-9._-] without '.'/'..'"),
        });
    }
    Ok(raw.to_string())
}

fn is_known_source(source_id: &str) -> bool {
    matches!(source_id, "notes" | "jade" | "launcher" | "downloads" | "settings")
}

fn is_authorized_source_provider(provider_caller: &str, source_id: &str) -> bool {
    if provider_caller == "desktop-host" {
        return is_known_source(source_id);
    }
    match source_id {
        "notes" => matches!(provider_caller, "015-notes" | "auto-notes"),
        "jade" => matches!(provider_caller, "auto-jade" | "jade-garden" | "jade-edit"),
        "launcher" => matches!(provider_caller, "028-launcher" | "auto-launcher"),
        "downloads" => provider_caller == "auto-get",
        "settings" => matches!(provider_caller, "os-config" | "auto-os-config"),
        _ => false,
    }
}

fn validate_source_id(raw: &str) -> Result<String, SearchAiError> {
    let sid = validate_id(raw, "source_id")?;
    if !is_known_source(&sid) {
        return Err(SearchAiError::UnknownSource { source_id: sid });
    }
    Ok(sid)
}

fn validate_printable(raw: &str, max_len: usize, label: &str) -> Result<String, SearchAiError> {
    let trimmed = raw.trim();
    if trimmed.is_empty() || trimmed.len() > max_len || trimmed.chars().any(|c| c.is_control()) {
        return Err(SearchAiError::InvalidRequest {
            detail: format!("{label} must be 1..={max_len} printable bytes"),
        });
    }
    Ok(trimmed.to_string())
}

fn validate_dir_ancestors_no_symlinks(dir: &Path, label: &str) -> Result<PathBuf, SearchAiError> {
    if dir.as_os_str().is_empty() {
        return Err(SearchAiError::PathViolation {
            detail: format!("{label} must not be empty"),
        });
    }
    if dir.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(SearchAiError::PathViolation {
            detail: format!("{label} must not contain '..'"),
        });
    }
    let abs = if dir.is_absolute() {
        dir.to_path_buf()
    } else {
        std::env::current_dir()
            .map_err(|e| SearchAiError::IoError {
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
                    return Err(SearchAiError::PathViolation {
                        detail: format!("{label} contains symlink or non-directory ancestor"),
                    });
                }
            }
            Err(e) if e.kind() == ErrorKind::NotFound => break,
            Err(e) => {
                return Err(SearchAiError::IoError {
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
) -> Result<(), SearchAiError> {
    validate_dir_ancestors_no_symlinks(root, "state_dir")?;
    if target.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(SearchAiError::PathViolation {
            detail: "path must not contain '..'".to_string(),
        });
    }
    let rel = target.strip_prefix(root).map_err(|_| SearchAiError::PathViolation {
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
                return Err(SearchAiError::PathViolation {
                    detail: "invalid relative component".to_string(),
                });
            }
        }
        match std::fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() {
                    return Err(SearchAiError::PathViolation {
                        detail: "symlink rejected inside state_dir".to_string(),
                    });
                }
                if (!is_last || expect_dir_leaf) && !meta.file_type().is_dir() {
                    return Err(SearchAiError::PathViolation {
                        detail: "expected directory inside state_dir".to_string(),
                    });
                }
                if is_last && !expect_dir_leaf && !meta.file_type().is_file() {
                    return Err(SearchAiError::PathViolation {
                        detail: "expected regular file inside state_dir".to_string(),
                    });
                }
            }
            Err(e) if e.kind() == ErrorKind::NotFound => break,
            Err(e) => {
                return Err(SearchAiError::IoError {
                    detail: format!("stat state path: {e}"),
                });
            }
        }
    }
    Ok(())
}

fn create_private_dir_all(root: &Path, dir: &Path) -> Result<(), SearchAiError> {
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
        let rel = dir.strip_prefix(root).map_err(|_| SearchAiError::PathViolation {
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
                    return Err(SearchAiError::IoError {
                        detail: format!("create_dir: {e}"),
                    });
                }
            }
            let meta = std::fs::symlink_metadata(&step).map_err(|e| SearchAiError::IoError {
                detail: format!("stat dir: {e}"),
            })?;
            if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                return Err(SearchAiError::PathViolation {
                    detail: "directory replaced by symlink or non-directory".to_string(),
                });
            }
            std::fs::set_permissions(&step, std::fs::Permissions::from_mode(0o700)).map_err(|e| {
                SearchAiError::IoError {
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
                    return Err(SearchAiError::IoError {
                        detail: format!("create_dir: {e}"),
                    });
                }
            }
        }
    }
    Ok(())
}

fn atomic_write_private(path: &Path, bytes: &[u8]) -> Result<(), SearchAiError> {
    let parent = path.parent().ok_or_else(|| SearchAiError::PathViolation {
        detail: "write target missing parent".to_string(),
    })?;
    let seq = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(
        ".tmp-sai-{}-{seq}-{}",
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
    let mut f = opts.open(&tmp).map_err(|e| SearchAiError::IoError {
        detail: format!("open temp file: {e}"),
    })?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Err(e) = f.set_permissions(std::fs::Permissions::from_mode(0o600)) {
            let _ = std::fs::remove_file(&tmp);
            return Err(SearchAiError::IoError {
                detail: format!("chmod 0600 temp file: {e}"),
            });
        }
    }
    if let Err(e) = f.write_all(bytes).and_then(|()| f.sync_all()) {
        let _ = std::fs::remove_file(&tmp);
        return Err(SearchAiError::IoError {
            detail: format!("write temp file: {e}"),
        });
    }
    drop(f);
    if let Err(e) = std::fs::rename(&tmp, path) {
        let _ = std::fs::remove_file(&tmp);
        return Err(SearchAiError::IoError {
            detail: format!("rename temp file: {e}"),
        });
    }
    Ok(())
}

fn read_regular_bounded(path: &Path, max_bytes: u64) -> Result<Vec<u8>, SearchAiError> {
    let meta = std::fs::symlink_metadata(path).map_err(|e| SearchAiError::IoError {
        detail: format!("stat file: {e}"),
    })?;
    if meta.file_type().is_symlink() || !meta.file_type().is_file() {
        return Err(SearchAiError::PathViolation {
            detail: "target must be a regular non-symlink file".to_string(),
        });
    }
    let f = File::open(path).map_err(|e| SearchAiError::IoError {
        detail: format!("open file: {e}"),
    })?;
    let fmeta = f.metadata().map_err(|e| SearchAiError::IoError {
        detail: format!("fstat file: {e}"),
    })?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if meta.dev() != fmeta.dev() || meta.ino() != fmeta.ino() {
            return Err(SearchAiError::PathViolation {
                detail: "file identity changed between stat and open (TOCTOU)".to_string(),
            });
        }
    }
    if fmeta.len() > max_bytes {
        return Err(SearchAiError::InvalidRequest {
            detail: format!("file exceeds max size {max_bytes}"),
        });
    }
    let mut buf = Vec::with_capacity(fmeta.len() as usize);
    let mut handle = f.take(max_bytes + 1);
    handle.read_to_end(&mut buf).map_err(|e| SearchAiError::IoError {
        detail: format!("read file: {e}"),
    })?;
    if buf.len() as u64 > max_bytes {
        return Err(SearchAiError::InvalidRequest {
            detail: format!("file grew past max size {max_bytes}"),
        });
    }
    Ok(buf)
}

struct StateLockGuard {
    _file: File,
}

impl StateLockGuard {
    fn acquire(state_dir: &Path, timeout: Duration) -> Result<Self, SearchAiError> {
        let lock_path = state_dir.join("search-ai.lock");
        validate_path_under_root_no_symlinks(state_dir, &lock_path, false)?;
        let mut opts = OpenOptions::new();
        opts.read(true).write(true).create(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opts.mode(0o600);
        }
        let file = opts.open(&lock_path).map_err(|e| SearchAiError::IoError {
            detail: format!("open lock file: {e}"),
        })?;
        let fmeta = file.metadata().map_err(|e| SearchAiError::IoError {
            detail: format!("fstat lock file: {e}"),
        })?;
        let lmeta = std::fs::symlink_metadata(&lock_path).map_err(|e| SearchAiError::IoError {
            detail: format!("lstat lock file: {e}"),
        })?;
        if lmeta.file_type().is_symlink() || !lmeta.file_type().is_file() || !fmeta.is_file() {
            return Err(SearchAiError::PathViolation {
                detail: "lock file must be a regular non-symlink file".to_string(),
            });
        }
        #[cfg(unix)]
        {
            use std::os::unix::fs::{MetadataExt, PermissionsExt};
            if lmeta.dev() != fmeta.dev() || lmeta.ino() != fmeta.ino() {
                return Err(SearchAiError::PathViolation {
                    detail: "lock file TOCTOU mismatch".to_string(),
                });
            }
            file.set_permissions(std::fs::Permissions::from_mode(0o600))
                .map_err(|e| SearchAiError::IoError {
                    detail: format!("chmod 0600 lock file: {e}"),
                })?;
        }
        let deadline = Instant::now() + timeout;
        loop {
            match file.try_lock() {
                Ok(()) => return Ok(Self { _file: file }),
                Err(TryLockError::WouldBlock) => {
                    if Instant::now() >= deadline {
                        return Err(SearchAiError::LockTimeout);
                    }
                    std::thread::sleep(Duration::from_millis(5));
                }
                Err(TryLockError::Error(e)) => {
                    return Err(SearchAiError::IoError {
                        detail: format!("flock failed: {e}"),
                    });
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Authorized Search & Cancellable AI Service (`acs.search-ai/1`)
// ---------------------------------------------------------------------------

pub struct SearchAiService {
    state_dir: PathBuf,
}

impl SearchAiService {
    pub fn new(state_dir: PathBuf) -> Result<Self, SearchAiError> {
        let abs = validate_dir_ancestors_no_symlinks(&state_dir, "state_dir")?;
        create_private_dir_all(&abs, &abs)?;
        Ok(Self { state_dir: abs })
    }

    fn state_path(&self) -> PathBuf {
        self.state_dir.join("search-ai-state.json")
    }

    fn backup_corrupt_state(&self, path: &Path, bytes: &[u8], detail: String) -> SearchAiError {
        let bak = PathBuf::from(format!("{}.corrupt.bak", path.display()));
        if validate_path_under_root_no_symlinks(&self.state_dir, &bak, false).is_ok() {
            let _ = atomic_write_private(&bak, bytes);
        }
        SearchAiError::CorruptStore { detail }
    }

    fn validate_loaded_state(&self, state: &PersistedSearchAiState) -> Result<(), String> {
        for (sid, items) in &state.source_items {
            if !is_known_source(sid) {
                return Err(format!("unknown source_id '{sid}' in source_items"));
            }
            for (iid, item) in items {
                if validate_id(iid, "item_id").is_err()
                    || &item.item_id != iid
                    || &item.source_id != sid
                    || validate_id(&item.owner_principal, "owner_principal").is_err()
                {
                    return Err("source_items key/field invariant violated".to_string());
                }
            }
        }
        for (caller, grants) in &state.source_grants {
            if validate_id(caller, "caller").is_err() {
                return Err("invalid caller in source_grants".to_string());
            }
            for sid in grants {
                if !is_known_source(sid) {
                    return Err("unknown source in source_grants".to_string());
                }
            }
        }
        for (k, entry) in &state.query_cache {
            if validate_id(&entry.caller, "caller").is_err() || !is_known_source(&entry.source_id) {
                return Err("invalid caller/source in query_cache".to_string());
            }
            let expected_key = format!("{}\0{}\0{}", entry.caller, entry.source_id, entry.query_norm);
            if k != &expected_key {
                return Err("query_cache key/entry mismatch".to_string());
            }
            let granted = state
                .source_grants
                .get(&entry.caller)
                .map(|s| s.contains(&entry.source_id))
                .unwrap_or(false);
            if !granted {
                return Err("query_cache contains entry for ungranted source".to_string());
            }
        }
        let mut active_reserved_by_caller: BTreeMap<String, u64> = BTreeMap::new();
        for (k, s) in &state.streams {
            if validate_id(k, "stream_id").is_err()
                || k != &s.stream_id
                || validate_id(&s.caller, "caller").is_err()
                || s.chunks.is_empty()
            {
                return Err("stream metadata/chunks invariant violated".to_string());
            }
            match s.status {
                StreamStatus::Streaming => {
                    if !state.ai_enabled {
                        return Err("active streaming entry present while ai_enabled is false".to_string());
                    }
                    if s.emitted_chunks >= s.chunks.len() {
                        return Err("streaming emitted_chunks out of bounds".to_string());
                    }
                    let expected_res = ((s.chunks.len() - s.emitted_chunks) as u64)
                        .checked_mul(TOKENS_PER_CHUNK)
                        .ok_or_else(|| "reserved tokens overflow".to_string())?;
                    if s.tokens_reserved != expected_res {
                        return Err("streaming tokens_reserved invariant mismatch".to_string());
                    }
                    let acc = active_reserved_by_caller.entry(s.caller.clone()).or_insert(0);
                    *acc = acc
                        .checked_add(s.tokens_reserved)
                        .ok_or_else(|| "caller active reserved overflow".to_string())?;
                }
                StreamStatus::Completed | StreamStatus::Cancelled => {
                    if s.tokens_reserved != 0 {
                        return Err("finalized stream has non-zero tokens_reserved".to_string());
                    }
                }
            }
        }
        for (caller, q) in &state.quotas {
            if validate_id(caller, "caller").is_err() {
                return Err("invalid caller in quotas".to_string());
            }
            let committed = q
                .used_tokens
                .checked_add(q.reserved_tokens)
                .ok_or_else(|| "quota used+reserved u64 overflow".to_string())?;
            if committed > q.quota_limit_tokens {
                return Err("quota used+reserved exceeds quota_limit_tokens".to_string());
            }
            let expected_res = active_reserved_by_caller.get(caller).copied().unwrap_or(0);
            if q.reserved_tokens != expected_res {
                return Err("quota reserved_tokens does not match active streams".to_string());
            }
        }
        for (caller, active_res) in &active_reserved_by_caller {
            if *active_res > 0 && !state.quotas.contains_key(caller) {
                return Err("active stream caller missing quota ledger".to_string());
            }
        }
        Ok(())
    }

    fn load_state_locked(&self) -> Result<PersistedSearchAiState, SearchAiError> {
        let p = self.state_path();
        validate_path_under_root_no_symlinks(&self.state_dir, &p, false)?;
        match std::fs::symlink_metadata(&p) {
            Ok(_) => {}
            Err(e) if e.kind() == ErrorKind::NotFound => {
                return Ok(PersistedSearchAiState::default());
            }
            Err(e) => {
                return Err(SearchAiError::IoError {
                    detail: format!("stat state: {e}"),
                });
            }
        }
        let bytes = read_regular_bounded(&p, MAX_STATE_FILE_BYTES)?;
        let state: PersistedSearchAiState = match serde_json::from_slice(&bytes) {
            Ok(s) => s,
            Err(e) => {
                return Err(self.backup_corrupt_state(
                    &p,
                    &bytes,
                    format!("invalid search-ai JSON (backed up to .corrupt.bak): {e}"),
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

    fn prune_state_locked(state: &mut PersistedSearchAiState) {
        if state.query_cache.len() > MAX_CACHE_ENTRIES {
            let mut order: Vec<(u64, String)> = state
                .query_cache
                .iter()
                .map(|(k, v)| (v.cached_at_ms, k.clone()))
                .collect();
            order.sort_by_key(|(ts, _)| *ts);
            let excess = state.query_cache.len().saturating_sub(MAX_CACHE_ENTRIES);
            for (_, k) in order.into_iter().take(excess) {
                state.query_cache.remove(&k);
            }
        }
        if state.streams.len() > MAX_STREAMS {
            let mut order: Vec<(u64, String)> = state
                .streams
                .iter()
                .filter(|(_, s)| s.status != StreamStatus::Streaming)
                .map(|(k, s)| (s.created_at_ms, k.clone()))
                .collect();
            order.sort_by_key(|(ts, _)| *ts);
            let excess = state.streams.len().saturating_sub(MAX_STREAMS);
            for (_, k) in order.into_iter().take(excess) {
                state.streams.remove(&k);
            }
        }
        if state.audit.len() > MAX_AUDIT_ENTRIES {
            let drain = state.audit.len() - MAX_AUDIT_ENTRIES;
            state.audit.drain(0..drain);
        }
    }

    fn save_state_locked(&self, state: &mut PersistedSearchAiState) -> Result<(), SearchAiError> {
        Self::prune_state_locked(state);
        let p = self.state_path();
        validate_path_under_root_no_symlinks(&self.state_dir, &p, false)?;
        let bytes = serde_json::to_vec_pretty(state).map_err(|e| SearchAiError::IoError {
            detail: format!("serialize state: {e}"),
        })?;
        if bytes.len() as u64 > MAX_STATE_FILE_BYTES {
            return Err(SearchAiError::ResourceLimitExceeded {
                resource: "state_file_bytes".to_string(),
                limit: MAX_STATE_FILE_BYTES as usize,
            });
        }
        atomic_write_private(&p, &bytes)
    }

    fn push_audit(
        state: &mut PersistedSearchAiState,
        ts_ms: u64,
        op: &str,
        caller: &str,
        outcome_code: &str,
        ref_id: Option<&str>,
        count: usize,
    ) {
        state.next_audit_seq += 1;
        state.audit.push(SearchAiAuditEntry {
            seq: state.next_audit_seq,
            ts_ms,
            op: op.to_string(),
            caller: caller.to_string(),
            outcome_code: outcome_code.to_string(),
            ref_hash: ref_id.map(ref_hash_12),
            count,
        });
    }

    // -----------------------------------------------------------------------
    // 1. Per-Source Registration, ACL Grant/Revoke (with Instant Cache Purge)
    // -----------------------------------------------------------------------

    #[allow(clippy::too_many_arguments)]
    pub fn index_source_item(
        &self,
        provider_caller: &str,
        source_id: &str,
        item_id: &str,
        owner_principal: &str,
        visibility: ItemVisibility,
        title: &str,
        snippet: &str,
        now_ms: u64,
    ) -> Result<SearchItem, SearchAiError> {
        let caller = validate_id(provider_caller, "provider_caller")?;
        let sid = validate_source_id(source_id)?;
        let iid = validate_id(item_id, "item_id")?;
        let owner = validate_id(owner_principal, "owner_principal")?;
        let title = validate_printable(title, MAX_TITLE_LEN, "title")?;
        let snippet = validate_printable(snippet, MAX_SNIPPET_LEN, "snippet")?;

        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        if !is_authorized_source_provider(&caller, &sid) {
            Self::push_audit(&mut state, now_ms, "index_source_item", &caller, "permission_denied", Some(&sid), 0);
            let _ = self.save_state_locked(&mut state);
            return Err(SearchAiError::PermissionDenied {
                caller,
                source_id: sid,
            });
        }
        if caller != "desktop-host" {
            if visibility == ItemVisibility::PrincipalScoped && owner != caller {
                Self::push_audit(&mut state, now_ms, "index_source_item", &caller, "permission_denied", Some(&iid), 0);
                let _ = self.save_state_locked(&mut state);
                return Err(SearchAiError::PermissionDenied {
                    caller,
                    source_id: sid,
                });
            }
            if let Some(existing) = state.source_items.get(&sid).and_then(|m| m.get(&iid)) {
                if existing.visibility == ItemVisibility::PrincipalScoped && existing.owner_principal != caller {
                    Self::push_audit(&mut state, now_ms, "index_source_item", &caller, "permission_denied", Some(&iid), 0);
                    let _ = self.save_state_locked(&mut state);
                    return Err(SearchAiError::PermissionDenied {
                        caller,
                        source_id: sid,
                    });
                }
            }
        }
        let total_items: usize = state.source_items.values().map(|m| m.len()).sum();
        let already_exists = state
            .source_items
            .get(&sid)
            .map(|m| m.contains_key(&iid))
            .unwrap_or(false);
        if !already_exists && total_items >= MAX_ITEMS {
            return Err(SearchAiError::ResourceLimitExceeded {
                resource: "items".to_string(),
                limit: MAX_ITEMS,
            });
        }

        let item = SearchItem {
            item_id: iid.clone(),
            source_id: sid.clone(),
            owner_principal: owner,
            visibility,
            title,
            snippet,
        };
        state
            .source_items
            .entry(sid.clone())
            .or_default()
            .insert(iid.clone(), item.clone());
        // Invalidate cached entries for this source so updates are fresh
        state.query_cache.retain(|_, v| v.source_id != sid);
        Self::push_audit(&mut state, now_ms, "index_source_item", &caller, "ok", Some(&iid), 1);
        self.save_state_locked(&mut state)?;
        Ok(item)
    }

    pub fn grant_source_access(
        &self,
        admin: &str,
        caller: &str,
        source_id: &str,
        now_ms: u64,
    ) -> Result<(), SearchAiError> {
        let admin = validate_id(admin, "admin")?;
        if admin != "desktop-host" {
            return Err(SearchAiError::PermissionDenied {
                caller: admin,
                source_id: source_id.to_string(),
            });
        }
        let caller = validate_id(caller, "caller")?;
        let sid = validate_source_id(source_id)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        if !state.source_grants.contains_key(&caller) && state.source_grants.len() >= MAX_PRINCIPALS {
            return Err(SearchAiError::ResourceLimitExceeded {
                resource: "principals".to_string(),
                limit: MAX_PRINCIPALS,
            });
        }
        state.source_grants.entry(caller).or_default().insert(sid.clone());
        Self::push_audit(&mut state, now_ms, "grant_source_access", &admin, "granted", Some(&sid), 1);
        self.save_state_locked(&mut state)?;
        Ok(())
    }

    /// Revokes `caller`'s access to `source_id` AND immediately purges ALL cached
    /// query results from `source_id` for `caller` (zero stale cached data!).
    pub fn revoke_source_access(
        &self,
        admin: &str,
        caller: &str,
        source_id: &str,
        now_ms: u64,
    ) -> Result<usize, SearchAiError> {
        let admin = validate_id(admin, "admin")?;
        if admin != "desktop-host" {
            return Err(SearchAiError::PermissionDenied {
                caller: admin,
                source_id: source_id.to_string(),
            });
        }
        let caller = validate_id(caller, "caller")?;
        let sid = validate_source_id(source_id)?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        if let Some(set) = state.source_grants.get_mut(&caller) {
            set.remove(&sid);
        }
        let before = state.query_cache.len();
        state
            .query_cache
            .retain(|_, entry| !(entry.caller == caller && entry.source_id == sid));
        let purged = before.saturating_sub(state.query_cache.len());
        Self::push_audit(
            &mut state,
            now_ms,
            "revoke_source_access",
            &admin,
            "revoked_and_purged",
            Some(&sid),
            purged,
        );
        self.save_state_locked(&mut state)?;
        Ok(purged)
    }

    /// Queries requested sources (or all caller-authorized sources when empty)
    /// strictly locally offline, returning only accessible items and caching
    /// per `(caller, source_id, query)`.
    pub fn query_sources(
        &self,
        caller: &str,
        requested_sources: &[String],
        query: &str,
        upload_content: bool,
        now_ms: u64,
    ) -> Result<SearchResponse, SearchAiError> {
        let caller = validate_id(caller, "caller")?;
        if upload_content {
            let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
            let mut state = self.load_state_locked()?;
            Self::push_audit(&mut state, now_ms, "query_sources", &caller, "local_upload_forbidden", None, 0);
            let _ = self.save_state_locked(&mut state);
            return Err(SearchAiError::LocalUploadForbidden);
        }
        let q_clean = validate_printable(query, MAX_QUERY_LEN, "query")?;
        let q_norm = q_clean.to_lowercase();

        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        let allowed = state.source_grants.get(&caller).cloned().unwrap_or_default();

        let target_sources: Vec<String> = if requested_sources.is_empty() {
            allowed.iter().cloned().collect()
        } else {
            let mut out = Vec::new();
            let mut seen = BTreeSet::new();
            for raw_src in requested_sources {
                let sid = validate_source_id(raw_src)?;
                if !allowed.contains(&sid) {
                    Self::push_audit(&mut state, now_ms, "query_sources", &caller, "permission_denied", Some(&sid), 0);
                    let _ = self.save_state_locked(&mut state);
                    return Err(SearchAiError::PermissionDenied {
                        caller,
                        source_id: sid,
                    });
                }
                if seen.insert(sid.clone()) {
                    out.push(sid);
                }
            }
            out
        };

        let mut all_hits = Vec::new();
        let mut all_from_cache = !target_sources.is_empty();
        for sid in &target_sources {
            let cache_key = format!("{caller}\0{sid}\0{q_norm}");
            if let Some(cached) = state.query_cache.get(&cache_key) {
                all_hits.extend(cached.hits.clone());
                continue;
            }
            all_from_cache = false;
            let mut source_hits = Vec::new();
            if let Some(items) = state.source_items.get(sid) {
                for item in items.values() {
                    let visible = match item.visibility {
                        ItemVisibility::SourceShared => true,
                        ItemVisibility::PrincipalScoped => {
                            item.owner_principal == caller || caller == "desktop-host"
                        }
                    };
                    if !visible {
                        continue;
                    }
                    if item.title.to_lowercase().contains(&q_norm)
                        || item.snippet.to_lowercase().contains(&q_norm)
                    {
                        source_hits.push(SearchHit {
                            item_id: item.item_id.clone(),
                            source_id: item.source_id.clone(),
                            title: item.title.clone(),
                            snippet: item.snippet.clone(),
                        });
                    }
                }
            }
            state.query_cache.insert(
                cache_key,
                CachedQueryEntry {
                    caller: caller.clone(),
                    source_id: sid.clone(),
                    query_norm: q_norm.clone(),
                    hits: source_hits.clone(),
                    cached_at_ms: now_ms,
                },
            );
            all_hits.extend(source_hits);
        }

        Self::push_audit(
            &mut state,
            now_ms,
            "query_sources",
            &caller,
            if all_from_cache { "ok_cached_local" } else { "ok_local" },
            None,
            all_hits.len(),
        );
        self.save_state_locked(&mut state)?;
        Ok(SearchResponse {
            contract: ACS_SEARCH_AI_CONTRACT.to_string(),
            caller,
            queried_sources: target_sources,
            from_cache: all_from_cache,
            local_only: true,
            remote_upload_bytes: 0,
            hits: all_hits,
        })
    }

    pub fn cached_entry_count_for(&self, caller: &str, source_id: Option<&str>) -> Result<usize, SearchAiError> {
        let caller = validate_id(caller, "caller")?;
        let sid_filter = match source_id {
            Some(s) => Some(validate_source_id(s)?),
            None => None,
        };
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let state = self.load_state_locked()?;
        Ok(state
            .query_cache
            .values()
            .filter(|e| {
                e.caller == caller
                    && sid_filter
                        .as_ref()
                        .map(|s| s == &e.source_id)
                        .unwrap_or(true)
            })
            .count())
    }

    // -----------------------------------------------------------------------
    // 2. Explicitly Enabled AI Assist, Cancellable Streams & Verifiable Quota
    // -----------------------------------------------------------------------

    pub fn set_ai_enabled(&self, admin: &str, enabled: bool, now_ms: u64) -> Result<bool, SearchAiError> {
        let admin = validate_id(admin, "admin")?;
        if admin != "desktop-host" {
            return Err(SearchAiError::PermissionDenied {
                caller: admin,
                source_id: "ai_policy".to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        state.ai_enabled = enabled;
        if !enabled {
            // Cancel any in-flight streams and refund their unused reserved tokens immediately!
            let mut refunds: Vec<(String, u64)> = Vec::new();
            for s in state.streams.values_mut() {
                if s.status == StreamStatus::Streaming {
                    s.status = StreamStatus::Cancelled;
                    let refund = s.tokens_reserved;
                    s.tokens_reserved = 0;
                    refunds.push((s.caller.clone(), refund));
                }
            }
            for (c, refund) in refunds {
                let q = state.quotas.entry(c).or_default();
                q.reserved_tokens = q.reserved_tokens.saturating_sub(refund);
                q.cancelled_streams = q.cancelled_streams.saturating_add(1);
            }
        }
        Self::push_audit(
            &mut state,
            now_ms,
            "set_ai_enabled",
            &admin,
            if enabled { "enabled" } else { "disabled" },
            None,
            0,
        );
        self.save_state_locked(&mut state)?;
        Ok(enabled)
    }

    pub fn set_caller_quota(
        &self,
        admin: &str,
        caller: &str,
        quota_limit_tokens: u64,
        now_ms: u64,
    ) -> Result<QuotaLedgerView, SearchAiError> {
        let admin = validate_id(admin, "admin")?;
        if admin != "desktop-host" {
            return Err(SearchAiError::PermissionDenied {
                caller: admin,
                source_id: "ai_quota".to_string(),
            });
        }
        let caller = validate_id(caller, "caller")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        if !state.quotas.contains_key(&caller) && state.quotas.len() >= MAX_PRINCIPALS {
            return Err(SearchAiError::ResourceLimitExceeded {
                resource: "principals".to_string(),
                limit: MAX_PRINCIPALS,
            });
        }
        let ai_enabled = state.ai_enabled;
        let q = state.quotas.entry(caller.clone()).or_default();
        let committed = q
            .used_tokens
            .checked_add(q.reserved_tokens)
            .ok_or_else(|| SearchAiError::InvalidRequest {
                detail: "quota accounting overflow".to_string(),
            })?;
        if quota_limit_tokens < committed {
            return Err(SearchAiError::InvalidRequest {
                detail: "quota_limit_tokens below currently used+reserved tokens".to_string(),
            });
        }
        q.quota_limit_tokens = quota_limit_tokens;
        let view = Self::quota_view(&caller, ai_enabled, q);
        Self::push_audit(&mut state, now_ms, "set_caller_quota", &admin, "ok", Some(&caller), 1);
        self.save_state_locked(&mut state)?;
        Ok(view)
    }

    fn quota_view(caller: &str, ai_enabled: bool, q: &CallerQuota) -> QuotaLedgerView {
        let remaining = q
            .quota_limit_tokens
            .saturating_sub(q.used_tokens.saturating_add(q.reserved_tokens));
        QuotaLedgerView {
            caller: caller.to_string(),
            ai_enabled,
            quota_limit_tokens: q.quota_limit_tokens,
            used_tokens: q.used_tokens,
            reserved_tokens: q.reserved_tokens,
            remaining_tokens: remaining,
            completed_streams: q.completed_streams,
            cancelled_streams: q.cancelled_streams,
        }
    }

    pub fn inspect_quota(&self, caller: &str) -> Result<QuotaLedgerView, SearchAiError> {
        let caller = validate_id(caller, "caller")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let state = self.load_state_locked()?;
        let q = state.quotas.get(&caller).cloned().unwrap_or_default();
        Ok(Self::quota_view(&caller, state.ai_enabled, &q))
    }

    /// Starts a cancellable local AI stream ONLY when `ai_enabled == true` and
    /// caller has sufficient remaining quota.
    pub fn start_ai_stream(
        &self,
        caller: &str,
        prompt: &str,
        max_chunks: usize,
        now_ms: u64,
    ) -> Result<AiStreamView, SearchAiError> {
        let caller = validate_id(caller, "caller")?;
        let _prompt = validate_printable(prompt, MAX_PROMPT_LEN, "prompt")?;
        if !(1..=16).contains(&max_chunks) {
            return Err(SearchAiError::InvalidRequest {
                detail: "max_chunks must be in 1..=16".to_string(),
            });
        }
        let reserve = (max_chunks as u64) * TOKENS_PER_CHUNK;

        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        if !state.ai_enabled {
            Self::push_audit(&mut state, now_ms, "start_ai_stream", &caller, "ai_not_enabled", None, 0);
            let _ = self.save_state_locked(&mut state);
            return Err(SearchAiError::AiNotEnabled);
        }
        let active_streams = state
            .streams
            .values()
            .filter(|s| s.status == StreamStatus::Streaming)
            .count();
        if active_streams >= MAX_STREAMS {
            Self::push_audit(&mut state, now_ms, "start_ai_stream", &caller, "resource_limit_exceeded", None, active_streams);
            let _ = self.save_state_locked(&mut state);
            return Err(SearchAiError::ResourceLimitExceeded {
                resource: "active_streams".to_string(),
                limit: MAX_STREAMS,
            });
        }
        if !state.quotas.contains_key(&caller) && state.quotas.len() >= MAX_PRINCIPALS {
            return Err(SearchAiError::ResourceLimitExceeded {
                resource: "principals".to_string(),
                limit: MAX_PRINCIPALS,
            });
        }
        let q = state.quotas.entry(caller.clone()).or_default();
        let committed = q
            .used_tokens
            .checked_add(q.reserved_tokens)
            .ok_or_else(|| SearchAiError::InvalidRequest {
                detail: "quota accounting overflow".to_string(),
            })?;
        let remaining = q.quota_limit_tokens.saturating_sub(committed);
        if reserve > remaining {
            Self::push_audit(&mut state, now_ms, "start_ai_stream", &caller, "quota_exceeded", None, 0);
            let _ = self.save_state_locked(&mut state);
            return Err(SearchAiError::QuotaExceeded {
                requested: reserve,
                remaining,
            });
        }
        q.reserved_tokens = q
            .reserved_tokens
            .checked_add(reserve)
            .ok_or_else(|| SearchAiError::InvalidRequest {
                detail: "quota reserved_tokens overflow".to_string(),
            })?;

        let stream_id = format!("ais-{}", random_hex_128());
        let chunks: Vec<String> = (1..=max_chunks)
            .map(|idx| format!("local-ai-summary-chunk-{idx}/{max_chunks}"))
            .collect();
        let stored = StoredStream {
            stream_id: stream_id.clone(),
            caller: caller.clone(),
            status: StreamStatus::Streaming,
            chunks,
            emitted_chunks: 0,
            tokens_consumed: 0,
            tokens_reserved: reserve,
            local_only: true,
            created_at_ms: now_ms,
        };
        let view = AiStreamView {
            stream_id: stored.stream_id.clone(),
            caller: stored.caller.clone(),
            status: stored.status,
            emitted_chunks: stored.emitted_chunks,
            total_chunks: stored.chunks.len(),
            tokens_consumed: stored.tokens_consumed,
            tokens_reserved: stored.tokens_reserved,
            local_only: stored.local_only,
        };
        state.streams.insert(stream_id.clone(), stored);
        Self::push_audit(&mut state, now_ms, "start_ai_stream", &caller, "started", Some(&stream_id), max_chunks);
        self.save_state_locked(&mut state)?;
        Ok(view)
    }

    pub fn poll_ai_chunk(
        &self,
        caller: &str,
        stream_id: &str,
        now_ms: u64,
    ) -> Result<AiChunkOutcome, SearchAiError> {
        let caller = validate_id(caller, "caller")?;
        let sid = validate_id(stream_id, "stream_id")?;

        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        if !state.ai_enabled {
            return Err(SearchAiError::AiNotEnabled);
        }
        let Some(stream) = state.streams.get_mut(&sid) else {
            return Err(SearchAiError::StreamNotFound { stream_id: sid });
        };
        if stream.caller != caller && caller != "desktop-host" {
            return Err(SearchAiError::PermissionDenied {
                caller,
                source_id: "ai_stream".to_string(),
            });
        }
        match stream.status {
            StreamStatus::Cancelled => return Err(SearchAiError::StreamCancelled { stream_id: sid }),
            StreamStatus::Completed => return Err(SearchAiError::StreamCompleted { stream_id: sid }),
            StreamStatus::Streaming => {}
        }
        let owner = stream.caller.clone();
        let idx = stream.emitted_chunks;
        let Some(text) = stream.chunks.get(idx).cloned() else {
            return Err(SearchAiError::CorruptStore {
                detail: "stream chunk index out of bounds".to_string(),
            });
        };
        stream.emitted_chunks += 1;
        stream.tokens_consumed = stream.tokens_consumed.saturating_add(TOKENS_PER_CHUNK);
        stream.tokens_reserved = stream.tokens_reserved.saturating_sub(TOKENS_PER_CHUNK);
        let completed_now = stream.emitted_chunks >= stream.chunks.len();
        if completed_now {
            stream.status = StreamStatus::Completed;
        }
        let status = stream.status;
        let total_consumed = stream.tokens_consumed;

        let q = state.quotas.entry(owner).or_default();
        q.reserved_tokens = q.reserved_tokens.saturating_sub(TOKENS_PER_CHUNK);
        q.used_tokens = q.used_tokens.saturating_add(TOKENS_PER_CHUNK);
        if completed_now {
            q.completed_streams = q.completed_streams.saturating_add(1);
        }

        Self::push_audit(&mut state, now_ms, "poll_ai_chunk", &caller, "chunk", Some(&sid), idx + 1);
        self.save_state_locked(&mut state)?;
        Ok(AiChunkOutcome {
            stream_id: sid,
            status,
            chunk_index: idx,
            chunk_text: text,
            chunk_tokens: TOKENS_PER_CHUNK,
            total_tokens_consumed: total_consumed,
        })
    }

    pub fn cancel_ai_stream(
        &self,
        caller: &str,
        stream_id: &str,
        now_ms: u64,
    ) -> Result<AiStreamView, SearchAiError> {
        let caller = validate_id(caller, "caller")?;
        let sid = validate_id(stream_id, "stream_id")?;

        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let mut state = self.load_state_locked()?;
        let Some(stream) = state.streams.get_mut(&sid) else {
            return Err(SearchAiError::StreamNotFound { stream_id: sid });
        };
        if stream.caller != caller && caller != "desktop-host" {
            return Err(SearchAiError::PermissionDenied {
                caller,
                source_id: "ai_stream".to_string(),
            });
        }
        let owner = stream.caller.clone();
        match stream.status {
            StreamStatus::Completed => return Err(SearchAiError::StreamCompleted { stream_id: sid }),
            StreamStatus::Cancelled => return Err(SearchAiError::StreamCancelled { stream_id: sid }),
            StreamStatus::Streaming => {}
        }
        stream.status = StreamStatus::Cancelled;
        let refund = stream.tokens_reserved;
        stream.tokens_reserved = 0;
        let view = AiStreamView {
            stream_id: stream.stream_id.clone(),
            caller: stream.caller.clone(),
            status: stream.status,
            emitted_chunks: stream.emitted_chunks,
            total_chunks: stream.chunks.len(),
            tokens_consumed: stream.tokens_consumed,
            tokens_reserved: stream.tokens_reserved,
            local_only: stream.local_only,
        };
        let q = state.quotas.entry(owner).or_default();
        q.reserved_tokens = q.reserved_tokens.saturating_sub(refund);
        q.cancelled_streams = q.cancelled_streams.saturating_add(1);
        Self::push_audit(&mut state, now_ms, "cancel_ai_stream", &caller, "cancelled", Some(&sid), 1);
        self.save_state_locked(&mut state)?;
        Ok(view)
    }

    pub fn inspect_audit(&self, caller: &str) -> Result<Vec<SearchAiAuditEntry>, SearchAiError> {
        let caller = validate_id(caller, "caller")?;
        let _lock = StateLockGuard::acquire(&self.state_dir, DEFAULT_LOCK_TIMEOUT)?;
        let state = self.load_state_locked()?;
        if caller == "desktop-host" {
            Ok(state.audit)
        } else {
            Ok(state
                .audit
                .into_iter()
                .filter(|a| a.caller == caller)
                .collect())
        }
    }
}

// ---------------------------------------------------------------------------
// 3. Strict CLI Harnesses (`--acs-search-ai-op` & `--acs-search-ai-verify`)
// ---------------------------------------------------------------------------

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

fn parse_bool_flag(flags: &BTreeMap<String, String>, key: &str, default: bool) -> Result<bool, String> {
    match flags.get(key).map(String::as_str) {
        Some("true") | Some("1") => Ok(true),
        Some("false") | Some("0") => Ok(false),
        Some(other) => Err(format!("{key} must be true|false (got '{other}')")),
        None => Ok(default),
    }
}

pub fn run_search_ai_op_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(
        args,
        "--acs-search-ai-op",
        &[
            "--state-dir",
            "--op",
            "--caller",
            "--admin",
            "--source",
            "--sources",
            "--item-id",
            "--owner",
            "--visibility",
            "--title",
            "--snippet",
            "--query",
            "--upload",
            "--enabled",
            "--quota",
            "--prompt",
            "--chunks",
            "--stream-id",
            "--now-ms",
        ],
    )?;

    let state_dir = PathBuf::from(require_flag(&flags, "--state-dir")?);
    let op = require_flag(&flags, "--op")?;
    let now_ms = parse_u64_flag(&flags, "--now-ms", 1_700_000_000_000)?;
    let svc = SearchAiService::new(state_dir).map_err(|e| e.to_string())?;
    let caller = flags.get("--caller").map(String::as_str).unwrap_or("auto-launcher");
    let admin = flags.get("--admin").map(String::as_str).unwrap_or("desktop-host");

    let out: serde_json::Value = match op {
        "index" => {
            let src = require_flag(&flags, "--source")?;
            let iid = require_flag(&flags, "--item-id")?;
            let owner = flags.get("--owner").map(String::as_str).unwrap_or(caller);
            let vis = match flags.get("--visibility").map(String::as_str).unwrap_or("source_shared") {
                "source_shared" => ItemVisibility::SourceShared,
                "principal_scoped" => ItemVisibility::PrincipalScoped,
                other => return Err(format!("invalid --visibility '{other}'")),
            };
            let title = require_flag(&flags, "--title")?;
            let snippet = require_flag(&flags, "--snippet")?;
            let item = svc
                .index_source_item(caller, src, iid, owner, vis, title, snippet, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(item).unwrap()
        }
        "grant" => {
            let src = require_flag(&flags, "--source")?;
            svc.grant_source_access(admin, caller, src, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::json!({ "ok": true, "caller": caller, "source": src })
        }
        "revoke" => {
            let src = require_flag(&flags, "--source")?;
            let purged = svc
                .revoke_source_access(admin, caller, src, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::json!({ "ok": true, "caller": caller, "source": src, "purged_cache_entries": purged })
        }
        "query" => {
            let q = require_flag(&flags, "--query")?;
            let upload = parse_bool_flag(&flags, "--upload", false)?;
            let sources: Vec<String> = match flags.get("--sources") {
                None => Vec::new(),
                Some(raw) => {
                    if raw.trim().is_empty() {
                        return Err("--sources must contain at least one source id".to_string());
                    }
                    let mut parsed = Vec::new();
                    for seg in raw.split(',') {
                        let s = seg.trim();
                        if s.is_empty() {
                            return Err("--sources must not contain empty comma segments".to_string());
                        }
                        parsed.push(s.to_string());
                    }
                    parsed
                }
            };
            let resp = svc
                .query_sources(caller, &sources, q, upload, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(resp).unwrap()
        }
        "cache_count" => {
            let src = flags.get("--source").map(String::as_str);
            let count = svc
                .cached_entry_count_for(caller, src)
                .map_err(|e| e.to_string())?;
            serde_json::json!({ "caller": caller, "source": src, "cached_entries": count })
        }
        "ai_enable" => {
            let en = parse_bool_flag(&flags, "--enabled", true)?;
            let actual = svc.set_ai_enabled(admin, en, now_ms).map_err(|e| e.to_string())?;
            serde_json::json!({ "ai_enabled": actual })
        }
        "set_quota" => {
            let limit = parse_u64_flag(&flags, "--quota", DEFAULT_QUOTA_TOKENS)?;
            let view = svc
                .set_caller_quota(admin, caller, limit, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(view).unwrap()
        }
        "quota" => {
            let view = svc.inspect_quota(caller).map_err(|e| e.to_string())?;
            serde_json::to_value(view).unwrap()
        }
        "ai_start" => {
            let prompt = require_flag(&flags, "--prompt")?;
            let chunks_u64 = parse_u64_flag(&flags, "--chunks", 4)?;
            let chunks = usize::try_from(chunks_u64).map_err(|_| "--chunks out of range".to_string())?;
            let view = svc
                .start_ai_stream(caller, prompt, chunks, now_ms)
                .map_err(|e| e.to_string())?;
            serde_json::to_value(view).unwrap()
        }
        "ai_poll" => {
            let sid = require_flag(&flags, "--stream-id")?;
            let chunk = svc.poll_ai_chunk(caller, sid, now_ms).map_err(|e| e.to_string())?;
            serde_json::to_value(chunk).unwrap()
        }
        "ai_cancel" => {
            let sid = require_flag(&flags, "--stream-id")?;
            let view = svc.cancel_ai_stream(caller, sid, now_ms).map_err(|e| e.to_string())?;
            serde_json::to_value(view).unwrap()
        }
        "audit" => {
            let entries = svc.inspect_audit(caller).map_err(|e| e.to_string())?;
            serde_json::json!({ "entries": entries })
        }
        other => return Err(format!("unsupported --op '{other}'")),
    };
    println!("{}", serde_json::to_string_pretty(&out).unwrap());
    Ok(())
}

pub fn run_search_ai_verify_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(args, "--acs-search-ai-verify", &["--state-dir"])?;
    let state_dir = PathBuf::from(require_flag(&flags, "--state-dir")?);
    let svc = SearchAiService::new(state_dir).map_err(|e| e.to_string())?;
    let now = 1_700_000_000_000u64;

    // 1. Index items in Notes & Jade (including PrincipalScoped secret item)
    svc.index_source_item(
        "015-notes",
        "notes",
        "note-1",
        "auto-launcher",
        ItemVisibility::SourceShared,
        "ACS Architecture Notes",
        "Local search architecture summary",
        now,
    )
    .map_err(|e| e.to_string())?;
    svc.index_source_item(
        "auto-jade",
        "jade",
        "jade-secret",
        "auto-jade",
        ItemVisibility::PrincipalScoped,
        "Private Jade Credential",
        "ACS Architecture Private Key",
        now + 1,
    )
    .map_err(|e| e.to_string())?;

    // Grant auto-launcher access to notes & jade; PrincipalScoped jade item STILL hidden!
    svc.grant_source_access("desktop-host", "auto-launcher", "notes", now + 2)
        .map_err(|e| e.to_string())?;
    svc.grant_source_access("desktop-host", "auto-launcher", "jade", now + 3)
        .map_err(|e| e.to_string())?;

    let r1 = svc
        .query_sources("auto-launcher", &[], "Architecture", false, now + 10)
        .map_err(|e| e.to_string())?;
    if !r1.local_only || r1.remote_upload_bytes != 0 || r1.hits.len() != 1 || r1.hits[0].item_id != "note-1" {
        return Err("authorized local search mismatch".to_string());
    }
    // Cached repeat hits cache; revoke immediately purges cache!
    let r2 = svc
        .query_sources("auto-launcher", &["notes".into()], "Architecture", false, now + 11)
        .map_err(|e| e.to_string())?;
    if !r2.from_cache {
        return Err("expected cached hit on repeat query".to_string());
    }
    let purged = svc
        .revoke_source_access("desktop-host", "auto-launcher", "notes", now + 12)
        .map_err(|e| e.to_string())?;
    if purged == 0 || svc.cached_entry_count_for("auto-launcher", Some("notes")).map_err(|e| e.to_string())? != 0 {
        return Err("revoke did not purge cached results".to_string());
    }

    // 2. AI disabled by default -> enable -> stream 1 chunk -> cancel -> verify quota conservation!
    match svc.start_ai_stream("auto-ai", "summarize", 4, now + 20) {
        Err(SearchAiError::AiNotEnabled) => {}
        Ok(_) => return Err("AI must be disabled by default (run verify against a fresh --state-dir)".to_string()),
        Err(e) => return Err(format!("unexpected error before AI enable: {e}")),
    }
    svc.set_ai_enabled("desktop-host", true, now + 21).map_err(|e| e.to_string())?;
    let st = svc.start_ai_stream("auto-ai", "summarize", 4, now + 22).map_err(|e| e.to_string())?;
    let _c1 = svc.poll_ai_chunk("auto-ai", &st.stream_id, now + 23).map_err(|e| e.to_string())?;
    let cancelled = svc.cancel_ai_stream("auto-ai", &st.stream_id, now + 24).map_err(|e| e.to_string())?;
    if cancelled.status != StreamStatus::Cancelled {
        return Err("stream did not cancel".to_string());
    }
    let q = svc.inspect_quota("auto-ai").map_err(|e| e.to_string())?;
    if q.used_tokens != TOKENS_PER_CHUNK || q.reserved_tokens != 0 || q.used_tokens + q.remaining_tokens != q.quota_limit_tokens {
        return Err("quota conservation violated".to_string());
    }

    println!(
        "{}",
        serde_json::to_string_pretty(&serde_json::json!({
            "contract": ACS_SEARCH_AI_CONTRACT,
            "ok": true,
            "local_only_zero_upload_ok": true,
            "revoke_purged_cache_entries": purged,
            "ai_explicit_enable_cancel_quota_ok": true,
        }))
        .unwrap()
    );
    Ok(())
}

// ---------------------------------------------------------------------------
// 4. Unit Tests
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;

    fn temp_dir(prefix: &str) -> PathBuf {
        let p = std::env::temp_dir().join(format!(
            "autoos-acs10-{prefix}-{}-{}",
            std::process::id(),
            &random_hex_128()[..8]
        ));
        std::fs::create_dir_all(&p).unwrap();
        p
    }

    #[test]
    fn acs10_per_source_acl_zero_upload_revoke_cache_purge_and_cancellable_ai_quota() {
        let root = temp_dir("full");
        let svc = SearchAiService::new(root.join("state")).unwrap();
        let now = 1_700_000_000_000u64;

        svc.index_source_item(
            "015-notes",
            "notes",
            "n1",
            "015-notes",
            ItemVisibility::SourceShared,
            "Roadmap Q4",
            "AutoOS local search design",
            now,
        )
        .unwrap();
        svc.index_source_item(
            "auto-jade",
            "jade",
            "j1",
            "auto-jade",
            ItemVisibility::PrincipalScoped,
            "Roadmap Q4 Private",
            "TOP-SECRET-JADE-TOKEN",
            now + 1,
        )
        .unwrap();

        // Unauthorized caller cannot query notes explicitly
        assert_eq!(
            svc.query_sources("auto-launcher", &["notes".into()], "Roadmap", false, now + 2)
                .unwrap_err()
                .error_code(),
            "permission_denied"
        );
        // Upload request refused fail-closed
        assert_eq!(
            svc.query_sources("auto-launcher", &[], "Roadmap", true, now + 3)
                .unwrap_err()
                .error_code(),
            "local_upload_forbidden"
        );

        // Grant notes + jade; PrincipalScoped jade item stays hidden from auto-launcher!
        svc.grant_source_access("desktop-host", "auto-launcher", "notes", now + 4).unwrap();
        svc.grant_source_access("desktop-host", "auto-launcher", "jade", now + 5).unwrap();
        let r1 = svc.query_sources("auto-launcher", &[], "Roadmap", false, now + 6).unwrap();
        assert!(r1.local_only && r1.remote_upload_bytes == 0);
        assert_eq!(r1.hits.len(), 1);
        assert_eq!(r1.hits[0].item_id, "n1");
        assert!(!r1.from_cache);

        // Second query hits cache; revoking notes purges cached results immediately!
        let r2 = svc.query_sources("auto-launcher", &["notes".into()], "Roadmap", false, now + 7).unwrap();
        assert!(r2.from_cache);
        let purged = svc.revoke_source_access("desktop-host", "auto-launcher", "notes", now + 8).unwrap();
        assert_eq!(purged, 1);
        assert_eq!(svc.cached_entry_count_for("auto-launcher", Some("notes")).unwrap(), 0);
        assert_eq!(
            svc.query_sources("auto-launcher", &["notes".into()], "Roadmap", false, now + 9)
                .unwrap_err()
                .error_code(),
            "permission_denied"
        );

        // AI disabled by default
        assert_eq!(
            svc.start_ai_stream("auto-ai", "summarize notes", 4, now + 10)
                .unwrap_err()
                .error_code(),
            "ai_not_enabled"
        );

        // Enable AI, set tight quota (100 tokens = 4 chunks), start 4-chunk stream, consume 1 chunk, cancel -> 75 refunded!
        svc.set_ai_enabled("desktop-host", true, now + 11).unwrap();
        svc.set_caller_quota("desktop-host", "auto-ai", 100, now + 12).unwrap();
        let st = svc.start_ai_stream("auto-ai", "SECRET-USER-PROMPT", 4, now + 13).unwrap();
        // Second stream exceeds remaining (0)
        assert_eq!(
            svc.start_ai_stream("auto-ai", "another", 1, now + 14)
                .unwrap_err()
                .error_code(),
            "quota_exceeded"
        );
        let c0 = svc.poll_ai_chunk("auto-ai", &st.stream_id, now + 15).unwrap();
        assert_eq!(c0.chunk_tokens, 25);
        let canc = svc.cancel_ai_stream("auto-ai", &st.stream_id, now + 16).unwrap();
        assert_eq!(canc.status, StreamStatus::Cancelled);
        assert_eq!(
            svc.poll_ai_chunk("auto-ai", &st.stream_id, now + 17)
                .unwrap_err()
                .error_code(),
            "stream_cancelled"
        );

        let q = svc.inspect_quota("auto-ai").unwrap();
        assert_eq!(q.used_tokens, 25);
        assert_eq!(q.reserved_tokens, 0);
        assert_eq!(q.remaining_tokens, 75);
        assert_eq!(q.cancelled_streams, 1);

        // Content-free audit: zero queries, secrets, prompts, or paths
        let audit_json = serde_json::to_string(&svc.inspect_audit("desktop-host").unwrap()).unwrap();
        assert!(!audit_json.contains("Roadmap"));
        assert!(!audit_json.contains("TOP-SECRET-JADE-TOKEN"));
        assert!(!audit_json.contains("SECRET-USER-PROMPT"));
        assert!(!audit_json.contains(&root.to_string_lossy().to_string()));

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn acs10_review_hardening_provider_acl_corrupt_invariants_stream_caps_and_cancel_states() {
        let root = temp_dir("hardening");
        let st_dir = root.join("state");
        let svc = SearchAiService::new(st_dir.clone()).unwrap();
        let now = 1_700_000_000_000u64;

        // P0-1: Unauthorized provider cannot index or overwrite another source's private item
        svc.index_source_item(
            "auto-jade",
            "jade",
            "j-sec",
            "auto-jade",
            ItemVisibility::PrincipalScoped,
            "Secret",
            "Private",
            now,
        )
        .unwrap();
        assert_eq!(
            svc.index_source_item(
                "evil-app",
                "jade",
                "j-sec",
                "evil-app",
                ItemVisibility::SourceShared,
                "HACKED",
                "POISONED",
                now + 1,
            )
            .unwrap_err()
            .error_code(),
            "permission_denied"
        );
        // Non-host authorized provider cannot spoof PrincipalScoped owner_principal
        assert_eq!(
            svc.index_source_item(
                "015-notes",
                "notes",
                "n-spoof",
                "auto-jade",
                ItemVisibility::PrincipalScoped,
                "Spoof",
                "Body",
                now + 2,
            )
            .unwrap_err()
            .error_code(),
            "permission_denied"
        );

        // P1-3: Cancel on Completed & double-cancel both fail closed
        svc.set_ai_enabled("desktop-host", true, now + 3).unwrap();
        let s1 = svc.start_ai_stream("auto-ai", "short", 1, now + 4).unwrap();
        let _ = svc.poll_ai_chunk("auto-ai", &s1.stream_id, now + 5).unwrap();
        assert_eq!(
            svc.cancel_ai_stream("auto-ai", &s1.stream_id, now + 6)
                .unwrap_err()
                .error_code(),
            "stream_completed"
        );
        let s2 = svc.start_ai_stream("auto-ai", "short2", 2, now + 7).unwrap();
        svc.cancel_ai_stream("auto-ai", &s2.stream_id, now + 8).unwrap();
        assert_eq!(
            svc.cancel_ai_stream("auto-ai", &s2.stream_id, now + 9)
                .unwrap_err()
                .error_code(),
            "stream_cancelled"
        );

        // P1-1: Tampered persisted states (empty chunks, u64 overflow, ungranted cache) fail with corrupt_store + .corrupt.bak!
        let state_file = st_dir.join("search-ai-state.json");
        let empty_chunks = serde_json::json!({
            "next_audit_seq": 0,
            "ai_enabled": true,
            "source_grants": {},
            "source_items": {},
            "query_cache": {},
            "quotas": {},
            "streams": {
                "ais-bad": {
                    "stream_id": "ais-bad",
                    "caller": "auto-ai",
                    "status": "streaming",
                    "chunks": [],
                    "emitted_chunks": 0,
                    "tokens_consumed": 0,
                    "tokens_reserved": 0,
                    "local_only": true,
                    "created_at_ms": now
                }
            },
            "audit": []
        });
        std::fs::write(&state_file, serde_json::to_vec(&empty_chunks).unwrap()).unwrap();
        assert_eq!(
            svc.poll_ai_chunk("auto-ai", "ais-bad", now + 10)
                .unwrap_err()
                .error_code(),
            "corrupt_store"
        );
        assert!(st_dir.join("search-ai-state.json.corrupt.bak").is_file());

        let overflow_quota = serde_json::json!({
            "next_audit_seq": 0,
            "ai_enabled": false,
            "source_grants": {},
            "source_items": {},
            "query_cache": {},
            "quotas": {
                "auto-ai": {
                    "quota_limit_tokens": u64::MAX,
                    "used_tokens": u64::MAX,
                    "reserved_tokens": 25,
                    "completed_streams": 0,
                    "cancelled_streams": 0
                }
            },
            "streams": {},
            "audit": []
        });
        std::fs::write(&state_file, serde_json::to_vec(&overflow_quota).unwrap()).unwrap();
        assert_eq!(svc.inspect_quota("auto-ai").unwrap_err().error_code(), "corrupt_store");

        let tampered_cache = serde_json::json!({
            "next_audit_seq": 0,
            "ai_enabled": false,
            "source_grants": {},
            "source_items": {},
            "query_cache": {
                "auto-launcher\0notes\0secret": {
                    "caller": "someone-else",
                    "source_id": "notes",
                    "query_norm": "secret",
                    "hits": [],
                    "cached_at_ms": now
                }
            },
            "quotas": {},
            "streams": {},
            "audit": []
        });
        std::fs::write(&state_file, serde_json::to_vec(&tampered_cache).unwrap()).unwrap();
        assert_eq!(
            svc.cached_entry_count_for("auto-launcher", Some("notes"))
                .unwrap_err()
                .error_code(),
            "corrupt_store"
        );

        let _ = std::fs::remove_dir_all(&root);
    }
}
