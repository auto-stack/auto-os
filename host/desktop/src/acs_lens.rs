//! PLAN-139 (ACS-21A): Offline, zero-UI, zero-index-write Lens Cap (`acs.lens/1`).
//!
//! Design 14 & ACS-21A invariants:
//! - Pure deterministic structured extraction compatible with AutoScape 044/048
//!   (`headings`, `links`, `code_blocks`, multilingual top-10 `keywords`,
//!   240-char `summary`, real SHA-256 `source_hash`, honest `live_ocr: false`).
//! - Offline-only (`offline_only: true`), zero UI (`zero_ui: true`), and zero
//!   index/memory writes (`zero_index_write: true`, `hybrid_memory_index: false`).
//! - Legacy region SVG output is explicitly tagged `artifact_kind: "derived_svg_card"`
//!   with `is_raw_pixel_screenshot: false` (never masquerading as `acs.screenshot/1`).
//! - Privacy guardrail (`in_private` and sensitive URL markers) is enforced BEFORE
//!   creating any directory or writing any file, closing the AutoScape `8020c14`
//!   write-before-privacy regression documented in `DEBTS.md#acs-lens-notes`.
//! - Least-privilege caller allowlist, strict CLI/path/symlink validation, kernel
//!   locked audit log with `.corrupt.bak` quarantine, and content-free audit events.

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::fmt;
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

pub const ACS_LENS_CONTRACT: &str = "acs.lens/1";
pub const ACS_LENS_PROVIDER_ID: &str = "os-desktop:acs-lens";
pub const ACS_SCREENSHOT_PROVIDER_CONTRACT: &str = "acs.screenshot/1";
pub const MAX_LENS_AUDIT_EVENTS: usize = 1024;
pub const MAX_AUDIT_STATE_BYTES: usize = 2 * 1024 * 1024;
pub const MAX_URL_BYTES: usize = 4096;
pub const MAX_TITLE_BYTES: usize = 1024;
pub const MAX_BODY_BYTES: usize = 256 * 1024;
pub const MAX_NOTE_BYTES: usize = 4096;
pub const MAX_REGION_COORD_ABS: f64 = 65536.0;
const REDACTED_INVALID_CALLER: &str = "<invalid_caller>";

pub const ALLOWED_LENS_CALLERS: &[&str] = &[
    "018-book-reader",
    "auto-lens",
    "auto-scape",
    "desktop-host",
];

/// Aligned with `auto-scape/src/page_memory.rs` `SENSITIVE_URL_MARKERS` plus
/// explicit secret/vault guards.
pub const SENSITIVE_URL_MARKERS: &[&str] = &[
    "login", "signin", "sign-in", "oauth", "checkout", "payment", "password", "passwd", "token",
    "bank", "billing", "2fa", "mfa", "vault", "secret",
];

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

/// Escapes XML entities and strips XML 1.0 disallowed control characters so
/// derived SVG output is always well-formed XML.
fn xml_escape(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for c in s.chars() {
        let disallowed_xml = (c < '\u{20}' && !matches!(c, '\t' | '\n' | '\r'))
            || matches!(c, '\u{7F}' | '\u{FFFE}' | '\u{FFFF}');
        if disallowed_xml {
            continue;
        }
        match c {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\'' => out.push_str("&apos;"),
            other => out.push(other),
        }
    }
    out
}

fn is_cjk(c: char) -> bool {
    matches!(
        c as u32,
        0x4E00..=0x9FFF | 0x3400..=0x4DBF | 0x3040..=0x30FF | 0xAC00..=0xD7AF
    )
}

/// Exact multilingual tokenizer compatible with `auto-scape/src/page_memory.rs`.
pub fn tokenize_multilingual(text: &str) -> Vec<String> {
    let mut tokens = Vec::new();
    let mut ascii_buf = String::new();
    let mut prev_cjk: Option<char> = None;

    for ch in text.chars() {
        if ch.is_ascii_alphanumeric() {
            ascii_buf.push(ch.to_ascii_lowercase());
            prev_cjk = None;
        } else {
            if !ascii_buf.is_empty() {
                if ascii_buf.len() >= 2 {
                    tokens.push(std::mem::take(&mut ascii_buf));
                } else {
                    ascii_buf.clear();
                }
            }
            if is_cjk(ch) {
                tokens.push(ch.to_string());
                if let Some(p) = prev_cjk {
                    let mut bi = String::with_capacity(8);
                    bi.push(p);
                    bi.push(ch);
                    tokens.push(bi);
                }
                prev_cjk = Some(ch);
            } else {
                prev_cjk = None;
            }
        }
    }
    if ascii_buf.len() >= 2 {
        tokens.push(ascii_buf);
    }
    tokens
}

pub fn matched_sensitive_url_marker(url: &str) -> Option<&'static str> {
    let lower = url.to_ascii_lowercase();
    SENSITIVE_URL_MARKERS
        .iter()
        .copied()
        .find(|m| lower.contains(m))
}

pub fn is_sensitive_url(url: &str) -> bool {
    matched_sensitive_url_marker(url).is_some()
}

pub fn validate_id(id: &str, label: &str) -> Result<(), LensError> {
    if id.is_empty() || id.len() > 64 {
        return Err(LensError::InvalidInput {
            detail: format!("{label} must be 1..=64 characters"),
        });
    }
    if id != id.trim() || id == "." || id == ".." || id.contains("..") {
        return Err(LensError::InvalidInput {
            detail: format!("{label} contains disallowed whitespace or path traversal tokens"),
        });
    }
    if !id
        .chars()
        .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
    {
        return Err(LensError::InvalidInput {
            detail: format!("{label} contains unsupported characters"),
        });
    }
    Ok(())
}

fn sanitize_audit_caller(caller: &str) -> String {
    if validate_id(caller, "caller").is_ok() {
        caller.to_string()
    } else {
        REDACTED_INVALID_CALLER.to_string()
    }
}

// ---------------------------------------------------------------------------
// Error & Domain Types
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum LensError {
    UnauthorizedCaller { caller: String },
    PrivacyRefused { reason: String },
    InvalidInput { detail: String },
    InvalidRegion { detail: String },
    PathRejected { detail: String },
    IoFailed { detail: String },
}

impl LensError {
    pub fn result_code(&self) -> &'static str {
        match self {
            LensError::UnauthorizedCaller { .. } => "unauthorized_caller",
            LensError::PrivacyRefused { .. } => "privacy_refused",
            LensError::InvalidInput { .. } => "invalid_input",
            LensError::InvalidRegion { .. } => "invalid_region",
            LensError::PathRejected { .. } => "path_rejected",
            LensError::IoFailed { .. } => "io_failed",
        }
    }
}

impl fmt::Display for LensError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            LensError::UnauthorizedCaller { caller } => {
                write!(f, "unauthorized acs.lens/1 caller: '{caller}'")
            }
            LensError::PrivacyRefused { reason } => {
                write!(f, "lens persistence/export refused by privacy guard: {reason}")
            }
            LensError::InvalidInput { detail } => write!(f, "invalid lens input: {detail}"),
            LensError::InvalidRegion { detail } => write!(f, "invalid lens region: {detail}"),
            LensError::PathRejected { detail } => write!(f, "unsafe path rejected: {detail}"),
            LensError::IoFailed { detail } => write!(f, "lens I/O failure: {detail}"),
        }
    }
}

impl std::error::Error for LensError {}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum LensSourceChannel {
    BrowserContextMenu,
    BrowserMcp,
    LensApp,
    ReaderApp,
    HostVerify,
}

impl LensSourceChannel {
    pub fn as_str(self) -> &'static str {
        match self {
            LensSourceChannel::BrowserContextMenu => "browser_context_menu",
            LensSourceChannel::BrowserMcp => "browser_mcp",
            LensSourceChannel::LensApp => "lens_app",
            LensSourceChannel::ReaderApp => "reader_app",
            LensSourceChannel::HostVerify => "host_verify",
        }
    }

    pub fn parse(s: &str) -> Result<Self, LensError> {
        match s {
            "browser_context_menu" => Ok(Self::BrowserContextMenu),
            "browser_mcp" => Ok(Self::BrowserMcp),
            "lens_app" => Ok(Self::LensApp),
            "reader_app" => Ok(Self::ReaderApp),
            "host_verify" => Ok(Self::HostVerify),
            _ => Err(LensError::InvalidInput {
                detail: format!("unknown source channel '{s}'"),
            }),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum LensArtifactKind {
    StructuredSnapshotOnly,
    DerivedSvgCard,
}

impl LensArtifactKind {
    pub fn as_str(self) -> &'static str {
        match self {
            LensArtifactKind::StructuredSnapshotOnly => "structured_snapshot_only",
            LensArtifactKind::DerivedSvgCard => "derived_svg_card",
        }
    }
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct LensRegion {
    pub x: f64,
    pub y: f64,
    pub width: f64,
    pub height: f64,
    pub coord_system: String,
    pub viewport_width: u32,
    pub viewport_height: u32,
    pub dpr: f64,
}

impl Default for LensRegion {
    fn default() -> Self {
        Self {
            x: 0.0,
            y: 0.0,
            width: 640.0,
            height: 360.0,
            coord_system: "css_px".into(),
            viewport_width: 1280,
            viewport_height: 800,
            dpr: 1.0,
        }
    }
}

impl LensRegion {
    pub fn validate(&self) -> Result<(), LensError> {
        if !self.x.is_finite()
            || !self.y.is_finite()
            || !self.width.is_finite()
            || !self.height.is_finite()
            || !self.dpr.is_finite()
        {
            return Err(LensError::InvalidRegion {
                detail: "region coordinates, dimensions, and dpr must be finite numbers".into(),
            });
        }
        if self.x.abs() > MAX_REGION_COORD_ABS || self.y.abs() > MAX_REGION_COORD_ABS {
            return Err(LensError::InvalidRegion {
                detail: format!("region x/y exceeds +/-{MAX_REGION_COORD_ABS} bound"),
            });
        }
        if self.width <= 0.0 || self.height <= 0.0 {
            return Err(LensError::InvalidRegion {
                detail: "lens region width and height must be positive".into(),
            });
        }
        if self.width > 16384.0 || self.height > 16384.0 {
            return Err(LensError::InvalidRegion {
                detail: "lens region width/height exceeds 16384 bound".into(),
            });
        }
        if self.viewport_width == 0
            || self.viewport_height == 0
            || self.viewport_width > 32768
            || self.viewport_height > 32768
        {
            return Err(LensError::InvalidRegion {
                detail: "viewport dimensions must be within 1..=32768".into(),
            });
        }
        if self.dpr <= 0.0 || self.dpr > 8.0 {
            return Err(LensError::InvalidRegion {
                detail: "dpr must be within (0.0, 8.0]".into(),
            });
        }
        if !matches!(self.coord_system.as_str(), "css_px" | "physical_px") {
            return Err(LensError::InvalidRegion {
                detail: format!(
                    "unsupported coord_system '{}' (expected css_px or physical_px)",
                    self.coord_system
                ),
            });
        }
        Ok(())
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LensCapabilityReport {
    pub contract: String,
    pub provider_id: String,
    pub offline_only: bool,
    pub zero_ui: bool,
    pub zero_index_write: bool,
    pub region_capture: bool,
    pub structured_dom_extract: bool,
    pub derived_svg_card_export: bool,
    pub notes_featurepack_sync: bool,
    pub hybrid_memory_index: bool,
    pub live_ocr: bool,
    pub ocr_note: String,
    pub pixel_screenshot_provider: String,
    pub allowed_callers: Vec<String>,
}

impl Default for LensCapabilityReport {
    fn default() -> Self {
        Self {
            contract: ACS_LENS_CONTRACT.into(),
            provider_id: ACS_LENS_PROVIDER_ID.into(),
            offline_only: true,
            zero_ui: true,
            zero_index_write: true,
            region_capture: true,
            structured_dom_extract: true,
            derived_svg_card_export: true,
            notes_featurepack_sync: false,
            hybrid_memory_index: false,
            live_ocr: false,
            ocr_note: "offline mode: live OCR/vision endpoint not configured; structured text extraction only".into(),
            pixel_screenshot_provider: ACS_SCREENSHOT_PROVIDER_CONTRACT.into(),
            allowed_callers: ALLOWED_LENS_CALLERS
                .iter()
                .map(|s| (*s).to_string())
                .collect(),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LensPrivacyAssessment {
    pub in_private: bool,
    pub sensitive_url: bool,
    pub persistence_allowed: bool,
    pub index_written: bool,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct LensContextSnapshot {
    pub contract: String,
    pub capture_id: String,
    pub caller: String,
    pub source_channel: LensSourceChannel,
    pub url: String,
    pub title: String,
    pub source_hash: String,
    pub captured_at_ms: u64,
    pub headings: Vec<(u8, String)>,
    pub links: Vec<(String, String)>,
    pub code_blocks: Vec<(String, String)>,
    pub keywords: Vec<String>,
    pub summary: String,
    pub artifact_kind: LensArtifactKind,
    pub is_raw_pixel_screenshot: bool,
    pub region: Option<LensRegion>,
    pub artifact_path: Option<PathBuf>,
    pub privacy: LensPrivacyAssessment,
    pub capabilities: LensCapabilityReport,
}

#[derive(Clone, Debug)]
pub struct LensExtractRequest {
    pub caller: String,
    pub source_channel: LensSourceChannel,
    pub url: String,
    pub title: String,
    pub body: String,
    pub in_private: bool,
    pub persist_requested: bool,
}

#[derive(Clone, Debug)]
pub struct DerivedSvgCardRequest {
    pub caller: String,
    pub source_channel: LensSourceChannel,
    pub url: String,
    pub title: String,
    pub body: String,
    pub in_private: bool,
    pub region: LensRegion,
    pub note: String,
    pub output_dir: PathBuf,
}

/// Content-free audit record: contains ZERO URLs, titles, body text, keywords,
/// summaries, notes, or host filesystem paths.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LensAuditEvent {
    pub seq: u64,
    pub timestamp_ms: u64,
    pub caller: String,
    pub source_channel: String,
    pub operation: String,
    pub outcome: String,
    pub artifact_kind: String,
    pub in_private: bool,
    pub sensitive_url: bool,
    pub index_written: bool,
    pub network_used: bool,
    pub headings_count: usize,
    pub links_count: usize,
    pub code_blocks_count: usize,
    pub keywords_count: usize,
    pub bytes_written: usize,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
struct PersistedLensAuditState {
    version: u32,
    next_seq: u64,
    events: VecDeque<LensAuditEvent>,
}

// ---------------------------------------------------------------------------
// Path / Lock / Bounded Read / Atomic Write Security Helpers
// ---------------------------------------------------------------------------

fn validate_path_no_symlinks_to_leaf(path: &Path, label: &str) -> Result<PathBuf, LensError> {
    if path.as_os_str().is_empty() {
        return Err(LensError::PathRejected {
            detail: format!("{label} cannot be empty"),
        });
    }
    let abs = if path.is_absolute() {
        path.to_path_buf()
    } else {
        std::env::current_dir()
            .map_err(|e| LensError::IoFailed {
                detail: format!("resolve cwd: {e}"),
            })?
            .join(path)
    };
    let mut cur = PathBuf::new();
    let mut has_normal = false;
    for comp in abs.components() {
        match comp {
            Component::ParentDir => {
                return Err(LensError::PathRejected {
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
                            return Err(LensError::PathRejected {
                                detail: format!("{label} traverses symlink component"),
                            });
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
                    Err(e) => {
                        return Err(LensError::PathRejected {
                            detail: format!("cannot stat {label} component: {e}"),
                        });
                    }
                }
            }
        }
    }
    if !has_normal {
        return Err(LensError::PathRejected {
            detail: format!("{label} cannot target filesystem root"),
        });
    }
    Ok(cur)
}

fn ensure_private_dir_step_by_step(dir: &Path, label: &str) -> Result<PathBuf, LensError> {
    let checked = validate_path_no_symlinks_to_leaf(dir, label)?;
    let mut cur = PathBuf::new();
    for comp in checked.components() {
        cur.push(comp.as_os_str());
        match fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() {
                    return Err(LensError::PathRejected {
                        detail: format!("{label} contains symlink directory"),
                    });
                }
                if !meta.is_dir() {
                    return Err(LensError::PathRejected {
                        detail: format!("{label} component is not a directory"),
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
                                |pe| LensError::IoFailed {
                                    detail: format!("chmod {label}: {pe}"),
                                },
                            )?;
                        }
                    }
                    Err(ce) if ce.kind() == std::io::ErrorKind::AlreadyExists => {
                        let meta = fs::symlink_metadata(&cur).map_err(|se| LensError::IoFailed {
                            detail: format!("re-stat {label}: {se}"),
                        })?;
                        if meta.file_type().is_symlink() || !meta.is_dir() {
                            return Err(LensError::PathRejected {
                                detail: format!("{label} raced with non-directory/symlink"),
                            });
                        }
                    }
                    Err(ce) => {
                        return Err(LensError::IoFailed {
                            detail: format!("create {label}: {ce}"),
                        });
                    }
                }
            }
            Err(e) => {
                return Err(LensError::IoFailed {
                    detail: format!("stat {label}: {e}"),
                });
            }
        }
    }
    Ok(checked)
}

/// Safely reads a regular non-symlink file with TOCTOU `(dev, ino)` check and
/// strict byte cap (prevents FIFO hangs and unbounded reads on growing/proc files).
fn read_regular_file_bounded(
    path: &Path,
    max_bytes: usize,
    label: &str,
) -> Result<Vec<u8>, LensError> {
    let safe = validate_path_no_symlinks_to_leaf(path, label)?;
    let path_meta = fs::symlink_metadata(&safe).map_err(|e| LensError::IoFailed {
        detail: format!("stat {label}: {e}"),
    })?;
    if path_meta.file_type().is_symlink() || !path_meta.file_type().is_file() {
        return Err(LensError::PathRejected {
            detail: format!("{label} must be a regular non-symlink file"),
        });
    }
    let file = File::open(&safe).map_err(|e| LensError::IoFailed {
        detail: format!("open {label}: {e}"),
    })?;
    let fd_meta = file.metadata().map_err(|e| LensError::IoFailed {
        detail: format!("fstat {label}: {e}"),
    })?;
    if !fd_meta.file_type().is_file() {
        return Err(LensError::PathRejected {
            detail: format!("{label} opened descriptor is not a regular file"),
        });
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        if fd_meta.dev() != path_meta.dev() || fd_meta.ino() != path_meta.ino() {
            return Err(LensError::PathRejected {
                detail: format!("{label} changed identity during open (TOCTOU)"),
            });
        }
    }
    let mut buf = Vec::new();
    let cap = (max_bytes as u64).saturating_add(1);
    file.take(cap)
        .read_to_end(&mut buf)
        .map_err(|e| LensError::IoFailed {
            detail: format!("read {label}: {e}"),
        })?;
    if buf.len() > max_bytes {
        return Err(LensError::InvalidInput {
            detail: format!("{label} exceeds {max_bytes} bytes"),
        });
    }
    Ok(buf)
}

fn atomic_write_private_file(path: &Path, bytes: &[u8], label: &str) -> Result<(), LensError> {
    let parent = path.parent().ok_or_else(|| LensError::PathRejected {
        detail: format!("{label} missing parent directory"),
    })?;
    ensure_private_dir_step_by_step(parent, label)?;
    if let Ok(meta) = fs::symlink_metadata(path) {
        if meta.file_type().is_symlink() || !meta.file_type().is_file() {
            return Err(LensError::PathRejected {
                detail: format!("{label} target is symlink or non-regular file"),
            });
        }
    }
    let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(".acs-lens-tmp-{}-{seq}", std::process::id()));
    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut f = opts.open(&tmp).map_err(|e| LensError::IoFailed {
        detail: format!("create temp for {label}: {e}"),
    })?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if let Err(e) = f.set_permissions(fs::Permissions::from_mode(0o600)) {
            drop(f);
            let _ = fs::remove_file(&tmp);
            return Err(LensError::IoFailed {
                detail: format!("chmod temp for {label}: {e}"),
            });
        }
    }
    if let Err(e) = f.write_all(bytes).and_then(|()| f.sync_all()) {
        drop(f);
        let _ = fs::remove_file(&tmp);
        return Err(LensError::IoFailed {
            detail: format!("write temp for {label}: {e}"),
        });
    }
    drop(f);
    fs::rename(&tmp, path).map_err(|e| {
        let _ = fs::remove_file(&tmp);
        LensError::IoFailed {
            detail: format!("rename temp for {label}: {e}"),
        }
    })
}

struct AuditLockGuard {
    _file: File,
}

impl AuditLockGuard {
    fn acquire(state_dir: &Path) -> Result<Self, LensError> {
        let safe_dir = validate_path_no_symlinks_to_leaf(state_dir, "state-dir")?;
        let lock_path = safe_dir.join("acs-lens-audit.lock");
        for _ in 0..200 {
            if let Ok(meta) = fs::symlink_metadata(&lock_path) {
                if meta.file_type().is_symlink() || !meta.file_type().is_file() {
                    return Err(LensError::PathRejected {
                        detail: "audit lock path is symlink or non-regular file".into(),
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
            let file = opts.open(&lock_path).map_err(|e| LensError::IoFailed {
                detail: format!("open audit lock: {e}"),
            })?;
            match file.try_lock() {
                Ok(()) => {
                    let fd_meta = file.metadata().map_err(|e| LensError::IoFailed {
                        detail: format!("fstat audit lock: {e}"),
                    })?;
                    let path_meta =
                        fs::symlink_metadata(&lock_path).map_err(|e| LensError::IoFailed {
                            detail: format!("lstat audit lock: {e}"),
                        })?;
                    if !fd_meta.file_type().is_file()
                        || path_meta.file_type().is_symlink()
                        || !path_meta.file_type().is_file()
                    {
                        return Err(LensError::PathRejected {
                            detail: "audit lock raced with non-regular file or symlink".into(),
                        });
                    }
                    #[cfg(unix)]
                    {
                        use std::os::unix::fs::{MetadataExt, PermissionsExt};
                        if fd_meta.dev() != path_meta.dev() || fd_meta.ino() != path_meta.ino() {
                            continue;
                        }
                        file.set_permissions(fs::Permissions::from_mode(0o600))
                            .map_err(|e| LensError::IoFailed {
                                detail: format!("chmod audit lock: {e}"),
                            })?;
                    }
                    return Ok(Self { _file: file });
                }
                Err(std::fs::TryLockError::WouldBlock) => {
                    std::thread::sleep(std::time::Duration::from_millis(5));
                }
                Err(e) => {
                    return Err(LensError::IoFailed {
                        detail: format!("lock audit file: {e}"),
                    });
                }
            }
        }
        Err(LensError::IoFailed {
            detail: "timed out acquiring lens audit lock".into(),
        })
    }
}

// ---------------------------------------------------------------------------
// Core Pure Structured Extraction (AutoScape 044/048 Compatible)
// ---------------------------------------------------------------------------

fn validate_text_inputs(url: &str, title: &str, body: &str) -> Result<(), LensError> {
    if url.is_empty() || url.len() > MAX_URL_BYTES {
        return Err(LensError::InvalidInput {
            detail: format!("url must be 1..={MAX_URL_BYTES} bytes"),
        });
    }
    if url.bytes().any(|b| b == 0 || b == b'\r' || b == b'\n') {
        return Err(LensError::InvalidInput {
            detail: "url must not contain NUL or newline characters".into(),
        });
    }
    if title.len() > MAX_TITLE_BYTES {
        return Err(LensError::InvalidInput {
            detail: format!("title exceeds {MAX_TITLE_BYTES} bytes"),
        });
    }
    if body.len() > MAX_BODY_BYTES {
        return Err(LensError::InvalidInput {
            detail: format!("body exceeds {MAX_BODY_BYTES} bytes"),
        });
    }
    Ok(())
}

/// AutoScape 044/048 direct pure helper signature matching `docs/specs/shell/acs-lens-cap.md` §3.
pub fn extract_lens_context(url: &str, title: &str, body: &str) -> LensContextSnapshot {
    extract_lens_context_pure("auto-lens", LensSourceChannel::LensApp, url, title, body, false)
}

/// Pure, deterministic, offline, zero-UI, zero-I/O structured extraction
/// matching `auto-scape/src/autolens.rs` (`PLAN-044`/`PLAN-048`).
pub fn extract_lens_context_pure(
    caller: &str,
    source_channel: LensSourceChannel,
    url: &str,
    title: &str,
    body: &str,
    in_private: bool,
) -> LensContextSnapshot {
    let mut headings = Vec::new();
    let mut links = Vec::new();
    let mut code_blocks = Vec::new();
    let mut in_fence = false;
    let mut fence_lang = String::new();
    let mut fence_buf = Vec::new();
    let mut plain_lines = Vec::new();

    for line in body.lines() {
        let trimmed = line.trim();
        if let Some(rest) = trimmed.strip_prefix("```") {
            if !in_fence {
                in_fence = true;
                fence_lang = rest.trim().to_string();
                fence_buf.clear();
            } else {
                in_fence = false;
                code_blocks.push((std::mem::take(&mut fence_lang), fence_buf.join("\n")));
                fence_buf.clear();
            }
            continue;
        }
        if in_fence {
            fence_buf.push(line.to_string());
            continue;
        }
        if trimmed.starts_with('#') {
            let level = trimmed.chars().take_while(|&c| c == '#').count().min(6) as u8;
            let text = trimmed[level as usize..].trim();
            if !text.is_empty() {
                headings.push((level, text.to_string()));
                plain_lines.push(text.to_string());
                continue;
            }
        }
        let mut cursor = trimmed;
        while let Some(open) = cursor.find('[') {
            let after_open = &cursor[open + 1..];
            let Some(mid) = after_open.find("](") else {
                break;
            };
            let label = &after_open[..mid];
            let after_mid = &after_open[mid + 2..];
            let Some(close) = after_mid.find(')') else {
                break;
            };
            let target = &after_mid[..close];
            if !label.is_empty() && !target.is_empty() {
                links.push((label.to_string(), target.to_string()));
            }
            cursor = &after_mid[close + 1..];
        }
        if !trimmed.is_empty() {
            plain_lines.push(trimmed.to_string());
        }
    }

    let mut freq: BTreeMap<String, usize> = BTreeMap::new();
    for tok in tokenize_multilingual(&format!("{title} {}", plain_lines.join(" "))) {
        if tok.chars().count() >= 2 {
            *freq.entry(tok).or_insert(0) += 1;
        }
    }
    let mut kw_pairs: Vec<(String, usize)> = freq.into_iter().collect();
    kw_pairs.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));
    let keywords: Vec<String> = kw_pairs.into_iter().take(10).map(|(k, _)| k).collect();

    let summary_raw = plain_lines.join(" ");
    let summary: String = summary_raw.chars().take(240).collect();
    let ts = now_ms();
    let source_hash = sha256_hex(body.as_bytes());
    let capture_id = format!("lens-{ts}-{}", &source_hash[..8]);
    let sensitive_url = is_sensitive_url(url);

    LensContextSnapshot {
        contract: ACS_LENS_CONTRACT.into(),
        capture_id,
        caller: caller.to_string(),
        source_channel,
        url: url.to_string(),
        title: if title.trim().is_empty() {
            url.to_string()
        } else {
            title.trim().to_string()
        },
        source_hash,
        captured_at_ms: ts,
        headings,
        links,
        code_blocks,
        keywords,
        summary,
        artifact_kind: LensArtifactKind::StructuredSnapshotOnly,
        is_raw_pixel_screenshot: false,
        region: None,
        artifact_path: None,
        privacy: LensPrivacyAssessment {
            in_private,
            sensitive_url,
            persistence_allowed: !in_private && !sensitive_url,
            index_written: false,
        },
        capabilities: LensCapabilityReport::default(),
    }
}

// ---------------------------------------------------------------------------
// Lens Cap Service (Authorization, Privacy Gate, SVG Card, Audit)
// ---------------------------------------------------------------------------

pub struct LensService {
    audit_state_dir: Option<PathBuf>,
    in_memory_audit: VecDeque<LensAuditEvent>,
    next_mem_seq: u64,
}

impl LensService {
    pub fn new(audit_state_dir: Option<PathBuf>) -> Result<Self, LensError> {
        let validated_dir = match audit_state_dir {
            Some(dir) => Some(ensure_private_dir_step_by_step(&dir, "state-dir")?),
            None => None,
        };
        Ok(Self {
            audit_state_dir: validated_dir,
            in_memory_audit: VecDeque::new(),
            next_mem_seq: 1,
        })
    }

    pub fn discover_capability(&self) -> LensCapabilityReport {
        LensCapabilityReport::default()
    }

    fn authorize_caller(caller: &str) -> Result<(), LensError> {
        validate_id(caller, "caller")?;
        if !ALLOWED_LENS_CALLERS.contains(&caller) {
            return Err(LensError::UnauthorizedCaller {
                caller: caller.to_string(),
            });
        }
        Ok(())
    }

    fn validate_audit_state(state: &PersistedLensAuditState) -> bool {
        if state.version != 1
            || state.events.len() > MAX_LENS_AUDIT_EVENTS
            || state.next_seq == 0
            || state.next_seq == u64::MAX
        {
            return false;
        }
        let mut prev_seq = 0u64;
        for ev in &state.events {
            if ev.seq == 0 || ev.seq <= prev_seq || ev.seq >= state.next_seq {
                return false;
            }
            if ev.index_written || ev.network_used {
                return false;
            }
            if ev.caller != REDACTED_INVALID_CALLER && validate_id(&ev.caller, "caller").is_err() {
                return false;
            }
            if LensSourceChannel::parse(&ev.source_channel).is_err() {
                return false;
            }
            if !matches!(ev.operation.as_str(), "extract" | "render_derived_svg_card") {
                return false;
            }
            if !matches!(
                ev.outcome.as_str(),
                "ok" | "unauthorized_caller"
                    | "privacy_refused"
                    | "invalid_input"
                    | "invalid_region"
                    | "path_rejected"
                    | "io_failed"
            ) {
                return false;
            }
            if !matches!(
                ev.artifact_kind.as_str(),
                "structured_snapshot_only" | "derived_svg_card"
            ) {
                return false;
            }
            prev_seq = ev.seq;
        }
        state.events.is_empty() || state.next_seq > prev_seq
    }

    fn load_audit_locked(state_dir: &Path) -> Result<(PersistedLensAuditState, bool), LensError> {
        let safe_dir = validate_path_no_symlinks_to_leaf(state_dir, "state-dir")?;
        let path = safe_dir.join("acs-lens-audit.json");
        match fs::symlink_metadata(&path) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.file_type().is_file() {
                    return Err(LensError::PathRejected {
                        detail: "audit state path is symlink or non-regular file".into(),
                    });
                }
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                return Ok((
                    PersistedLensAuditState {
                        version: 1,
                        next_seq: 1,
                        events: VecDeque::new(),
                    },
                    false,
                ));
            }
            Err(e) => {
                return Err(LensError::IoFailed {
                    detail: format!("stat audit state: {e}"),
                });
            }
        }
        let raw_res = read_regular_file_bounded(&path, MAX_AUDIT_STATE_BYTES, "audit-state");
        let parsed = match raw_res {
            Ok(raw) => serde_json::from_slice::<PersistedLensAuditState>(&raw).ok(),
            Err(LensError::InvalidInput { .. }) => None, // oversized corrupt file -> quarantine
            Err(e) => return Err(e),
        };
        match parsed {
            Some(st) if Self::validate_audit_state(&st) => Ok((st, false)),
            _ => {
                let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
                let bak = safe_dir.join(format!(
                    "acs-lens-audit.json.{}-{seq}.corrupt.bak",
                    now_ms()
                ));
                if let Ok(meta) = fs::symlink_metadata(&bak) {
                    if meta.file_type().is_symlink() || meta.is_dir() {
                        return Err(LensError::PathRejected {
                            detail: "corrupt backup target is symlink or directory".into(),
                        });
                    }
                }
                fs::rename(&path, &bak).map_err(|e| LensError::IoFailed {
                    detail: format!("quarantine corrupt audit state: {e}"),
                })?;
                Ok((
                    PersistedLensAuditState {
                        version: 1,
                        next_seq: 1,
                        events: VecDeque::new(),
                    },
                    true,
                ))
            }
        }
    }

    fn record_audit(&mut self, mut ev: LensAuditEvent) -> Result<(), LensError> {
        // Hard invariant: acs.lens/1 NEVER writes an index or uses network.
        ev.index_written = false;
        ev.network_used = false;
        ev.caller = sanitize_audit_caller(&ev.caller);
        if let Some(ref state_dir) = self.audit_state_dir {
            let _lock = AuditLockGuard::acquire(state_dir)?;
            let (mut st, _) = Self::load_audit_locked(state_dir)?;
            let next = st.next_seq.checked_add(1).ok_or_else(|| LensError::IoFailed {
                detail: "audit sequence counter overflow".into(),
            })?;
            ev.seq = st.next_seq;
            st.next_seq = next;
            if st.events.len() >= MAX_LENS_AUDIT_EVENTS {
                st.events.pop_front();
            }
            st.events.push_back(ev);
            let bytes = serde_json::to_vec_pretty(&st).map_err(|e| LensError::IoFailed {
                detail: format!("serialize audit state: {e}"),
            })?;
            atomic_write_private_file(&state_dir.join("acs-lens-audit.json"), &bytes, "audit-state")?;
            return Ok(());
        }
        let next = self
            .next_mem_seq
            .checked_add(1)
            .ok_or_else(|| LensError::IoFailed {
                detail: "in-memory audit sequence overflow".into(),
            })?;
        ev.seq = self.next_mem_seq;
        self.next_mem_seq = next;
        if self.in_memory_audit.len() >= MAX_LENS_AUDIT_EVENTS {
            self.in_memory_audit.pop_front();
        }
        self.in_memory_audit.push_back(ev);
        Ok(())
    }

    pub fn audit_tail(&self, limit: usize) -> Result<(Vec<LensAuditEvent>, bool), LensError> {
        let cap = limit.clamp(1, MAX_LENS_AUDIT_EVENTS);
        if let Some(ref state_dir) = self.audit_state_dir {
            let _lock = AuditLockGuard::acquire(state_dir)?;
            let (st, quarantined) = Self::load_audit_locked(state_dir)?;
            let skip = st.events.len().saturating_sub(cap);
            return Ok((st.events.into_iter().skip(skip).collect(), quarantined));
        }
        let skip = self.in_memory_audit.len().saturating_sub(cap);
        Ok((self.in_memory_audit.iter().skip(skip).cloned().collect(), false))
    }

    /// Pure offline extraction with authorization & privacy guardrails.
    /// Does NOT touch the filesystem unless `audit_state_dir` was explicitly configured.
    pub fn extract(&mut self, req: LensExtractRequest) -> Result<LensContextSnapshot, LensError> {
        let sensitive = is_sensitive_url(&req.url);
        if let Err(err) = Self::authorize_caller(&req.caller) {
            let _ = self.record_audit(LensAuditEvent {
                seq: 0,
                timestamp_ms: now_ms(),
                caller: sanitize_audit_caller(&req.caller),
                source_channel: req.source_channel.as_str().into(),
                operation: "extract".into(),
                outcome: err.result_code().into(),
                artifact_kind: LensArtifactKind::StructuredSnapshotOnly.as_str().into(),
                in_private: req.in_private,
                sensitive_url: sensitive,
                index_written: false,
                network_used: false,
                headings_count: 0,
                links_count: 0,
                code_blocks_count: 0,
                keywords_count: 0,
                bytes_written: 0,
            });
            return Err(err);
        }
        validate_text_inputs(&req.url, &req.title, &req.body)?;

        // Refuse persistence requests on InPrivate or sensitive URLs before doing anything else.
        if req.persist_requested && (req.in_private || sensitive) {
            let reason = if req.in_private {
                "in_private_session"
            } else {
                "sensitive_url"
            };
            let err = LensError::PrivacyRefused {
                reason: reason.into(),
            };
            let _ = self.record_audit(LensAuditEvent {
                seq: 0,
                timestamp_ms: now_ms(),
                caller: req.caller,
                source_channel: req.source_channel.as_str().into(),
                operation: "extract".into(),
                outcome: err.result_code().into(),
                artifact_kind: LensArtifactKind::StructuredSnapshotOnly.as_str().into(),
                in_private: req.in_private,
                sensitive_url: sensitive,
                index_written: false,
                network_used: false,
                headings_count: 0,
                links_count: 0,
                code_blocks_count: 0,
                keywords_count: 0,
                bytes_written: 0,
            });
            return Err(err);
        }

        let snap = extract_lens_context_pure(
            &req.caller,
            req.source_channel,
            &req.url,
            &req.title,
            &req.body,
            req.in_private,
        );
        self.record_audit(LensAuditEvent {
            seq: 0,
            timestamp_ms: now_ms(),
            caller: snap.caller.clone(),
            source_channel: snap.source_channel.as_str().into(),
            operation: "extract".into(),
            outcome: "ok".into(),
            artifact_kind: snap.artifact_kind.as_str().into(),
            in_private: snap.privacy.in_private,
            sensitive_url: snap.privacy.sensitive_url,
            index_written: false,
            network_used: false,
            headings_count: snap.headings.len(),
            links_count: snap.links.len(),
            code_blocks_count: snap.code_blocks.len(),
            keywords_count: snap.keywords.len(),
            bytes_written: 0,
        })?;
        Ok(snap)
    }

    /// Renders an explicitly labeled `derived_svg_card` (legacy 044/048 card format).
    /// Privacy guard executes strictly BEFORE creating any directory or writing any file.
    pub fn render_derived_svg_card(
        &mut self,
        req: DerivedSvgCardRequest,
    ) -> Result<LensContextSnapshot, LensError> {
        let sensitive = is_sensitive_url(&req.url);
        if let Err(err) = Self::authorize_caller(&req.caller) {
            let _ = self.record_audit(LensAuditEvent {
                seq: 0,
                timestamp_ms: now_ms(),
                caller: sanitize_audit_caller(&req.caller),
                source_channel: req.source_channel.as_str().into(),
                operation: "render_derived_svg_card".into(),
                outcome: err.result_code().into(),
                artifact_kind: LensArtifactKind::DerivedSvgCard.as_str().into(),
                in_private: req.in_private,
                sensitive_url: sensitive,
                index_written: false,
                network_used: false,
                headings_count: 0,
                links_count: 0,
                code_blocks_count: 0,
                keywords_count: 0,
                bytes_written: 0,
            });
            return Err(err);
        }
        validate_text_inputs(&req.url, &req.title, &req.body)?;
        if req.note.len() > MAX_NOTE_BYTES {
            return Err(LensError::InvalidInput {
                detail: format!("note exceeds {MAX_NOTE_BYTES} bytes"),
            });
        }
        req.region.validate()?;

        // CRITICAL (DEBTS#acs-lens-notes): Enforce privacy BEFORE touching output_dir!
        if req.in_private || sensitive {
            let reason = if req.in_private {
                "in_private_session"
            } else {
                "sensitive_url"
            };
            let err = LensError::PrivacyRefused {
                reason: reason.into(),
            };
            let _ = self.record_audit(LensAuditEvent {
                seq: 0,
                timestamp_ms: now_ms(),
                caller: req.caller,
                source_channel: req.source_channel.as_str().into(),
                operation: "render_derived_svg_card".into(),
                outcome: err.result_code().into(),
                artifact_kind: LensArtifactKind::DerivedSvgCard.as_str().into(),
                in_private: req.in_private,
                sensitive_url: sensitive,
                index_written: false,
                network_used: false,
                headings_count: 0,
                links_count: 0,
                code_blocks_count: 0,
                keywords_count: 0,
                bytes_written: 0,
            });
            return Err(err);
        }

        let safe_out = ensure_private_dir_step_by_step(&req.output_dir, "out-dir")?;
        let lens_dir = ensure_private_dir_step_by_step(&safe_out.join("lens"), "lens-out-dir")?;

        let mut snap = extract_lens_context_pure(
            &req.caller,
            req.source_channel,
            &req.url,
            &req.title,
            &req.body,
            req.in_private,
        );
        // Prevent same-millisecond overwrite collisions for identical body text.
        let base_id = snap.capture_id.clone();
        let mut svg_path = lens_dir.join(format!("{base_id}.svg"));
        if fs::symlink_metadata(&svg_path).is_ok() {
            loop {
                let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
                let candidate_id = format!("{base_id}-{seq}");
                let candidate_path = lens_dir.join(format!("{candidate_id}.svg"));
                if fs::symlink_metadata(&candidate_path).is_err() {
                    snap.capture_id = candidate_id;
                    svg_path = candidate_path;
                    break;
                }
            }
        }

        let w = req.region.width.round().max(120.0) as i32;
        let h = req.region.height.round().max(80.0) as i32;
        let esc_title = xml_escape(&snap.title);
        let esc_url = xml_escape(&snap.url);
        let esc_note = xml_escape(&req.note);
        let esc_sum = xml_escape(&snap.summary);
        let svg = format!(
            r##"<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" data-artifact-kind="derived_svg_card" data-raw-pixel-screenshot="false">
  <metadata>artifact_kind=derived_svg_card;is_raw_pixel_screenshot=false;pixel_provider=acs.screenshot/1</metadata>
  <rect x="0" y="0" width="{w}" height="{h}" rx="8" fill="#0f172a" stroke="#38bdf8" stroke-width="2"/>
  <rect x="12" y="12" width="{inner_w}" height="32" rx="4" fill="#1e293b"/>
  <text x="22" y="33" font-family="sans-serif" font-size="14" font-weight="bold" fill="#f8fafc">AutoLens Derived Card: {esc_title}</text>
  <text x="16" y="64" font-family="monospace" font-size="11" fill="#94a3b8">{esc_url} · region ({x:.0},{y:.0},{rw:.0}x{rh:.0} {cs})</text>
  <text x="16" y="92" font-family="sans-serif" font-size="12" fill="#e2e8f0">{esc_sum}</text>
  <text x="16" y="{note_y}" font-family="sans-serif" font-size="11" fill="#fbbf24">{esc_note}</text>
</svg>"##,
            inner_w = (w - 24).max(80),
            x = req.region.x,
            y = req.region.y,
            rw = req.region.width,
            rh = req.region.height,
            cs = xml_escape(&req.region.coord_system),
            note_y = (h - 18).max(110),
        );

        atomic_write_private_file(&svg_path, svg.as_bytes(), "derived-svg-card")?;
        snap.artifact_kind = LensArtifactKind::DerivedSvgCard;
        snap.is_raw_pixel_screenshot = false;
        snap.region = Some(req.region);
        snap.artifact_path = Some(svg_path);

        self.record_audit(LensAuditEvent {
            seq: 0,
            timestamp_ms: now_ms(),
            caller: snap.caller.clone(),
            source_channel: snap.source_channel.as_str().into(),
            operation: "render_derived_svg_card".into(),
            outcome: "ok".into(),
            artifact_kind: snap.artifact_kind.as_str().into(),
            in_private: snap.privacy.in_private,
            sensitive_url: snap.privacy.sensitive_url,
            index_written: false,
            network_used: false,
            headings_count: snap.headings.len(),
            links_count: snap.links.len(),
            code_blocks_count: snap.code_blocks.len(),
            keywords_count: snap.keywords.len(),
            bytes_written: svg.len(),
        })?;
        Ok(snap)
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
            if val.starts_with("--") && !matches!(arg.as_str(), "--body" | "--note" | "--title") {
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

fn parse_region_spec(raw: &str) -> Result<LensRegion, String> {
    let parts: Vec<&str> = raw.split(',').collect();
    if parts.len() != 8 {
        return Err(
            "--region must be 'x,y,width,height,viewport_w,viewport_h,dpr,coord_system'".into(),
        );
    }
    let parse_f64 = |s: &str, name: &str| -> Result<f64, String> {
        if s != s.trim() || s.is_empty() {
            return Err(format!("invalid {name} in --region"));
        }
        s.parse::<f64>()
            .map_err(|_| format!("invalid {name} in --region"))
    };
    let parse_u32 = |s: &str, name: &str| -> Result<u32, String> {
        if s != s.trim() || s.is_empty() {
            return Err(format!("invalid {name} in --region"));
        }
        s.parse::<u32>()
            .map_err(|_| format!("invalid {name} in --region"))
    };
    let cs = parts[7];
    if cs != cs.trim() || cs.is_empty() {
        return Err("invalid coord_system in --region".into());
    }
    let region = LensRegion {
        x: parse_f64(parts[0], "x")?,
        y: parse_f64(parts[1], "y")?,
        width: parse_f64(parts[2], "width")?,
        height: parse_f64(parts[3], "height")?,
        viewport_width: parse_u32(parts[4], "viewport_w")?,
        viewport_height: parse_u32(parts[5], "viewport_h")?,
        dpr: parse_f64(parts[6], "dpr")?,
        coord_system: cs.to_string(),
    };
    region.validate().map_err(|e| e.to_string())?;
    Ok(region)
}

fn read_body_arg(flags: &BTreeMap<String, String>) -> Result<String, String> {
    match (flags.get("--body"), flags.get("--body-file")) {
        (Some(_), Some(_)) => Err("specify only one of --body or --body-file".into()),
        (Some(body), None) => Ok(body.clone()),
        (None, Some(path)) => {
            let bytes = read_regular_file_bounded(Path::new(path), MAX_BODY_BYTES, "body-file")
                .map_err(|e| e.to_string())?;
            String::from_utf8(bytes).map_err(|e| format!("body-file is not valid UTF-8: {e}"))
        }
        (None, None) => Err("missing required --body or --body-file".into()),
    }
}

pub fn run_lens_op_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(
        args,
        &[
            "--acs-lens-op",
            "--state-dir",
            "--caller",
            "--channel",
            "--url",
            "--title",
            "--body",
            "--body-file",
            "--in-private",
            "--persist-requested",
            "--out-dir",
            "--region",
            "--note",
            "--limit",
        ],
        &[],
    )?;
    let op = flags
        .get("--acs-lens-op")
        .ok_or_else(|| "missing --acs-lens-op".to_string())?;

    // Dispatch & validate ALL flags before creating any state directory on disk!
    match op.as_str() {
        "discover" => {
            reject_extra_flags(&flags, &["--acs-lens-op"])?;
            let svc = LensService::new(None).map_err(|e| e.to_string())?;
            let cap = svc.discover_capability();
            println!(
                "{}",
                serde_json::to_string_pretty(&cap).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "extract" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-op",
                    "--state-dir",
                    "--caller",
                    "--channel",
                    "--url",
                    "--title",
                    "--body",
                    "--body-file",
                    "--in-private",
                    "--persist-requested",
                ],
            )?;
            let caller = flags
                .get("--caller")
                .ok_or_else(|| "missing --caller".to_string())?
                .clone();
            let channel = flags
                .get("--channel")
                .map(|s| LensSourceChannel::parse(s).map_err(|e| e.to_string()))
                .transpose()?
                .unwrap_or(LensSourceChannel::LensApp);
            let url = flags
                .get("--url")
                .ok_or_else(|| "missing --url".to_string())?
                .clone();
            let title = flags.get("--title").cloned().unwrap_or_default();
            let body = read_body_arg(&flags)?;
            let in_private = flags
                .get("--in-private")
                .map(|v| parse_bool_strict(v, "--in-private"))
                .transpose()?
                .unwrap_or(false);
            let persist_requested = flags
                .get("--persist-requested")
                .map(|v| parse_bool_strict(v, "--persist-requested"))
                .transpose()?
                .unwrap_or(false);
            let state_dir = flags.get("--state-dir").map(PathBuf::from);
            let mut svc = LensService::new(state_dir).map_err(|e| e.to_string())?;
            let snap = svc
                .extract(LensExtractRequest {
                    caller,
                    source_channel: channel,
                    url,
                    title,
                    body,
                    in_private,
                    persist_requested,
                })
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&snap).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "render-svg-card" => {
            reject_extra_flags(
                &flags,
                &[
                    "--acs-lens-op",
                    "--state-dir",
                    "--caller",
                    "--channel",
                    "--url",
                    "--title",
                    "--body",
                    "--body-file",
                    "--in-private",
                    "--out-dir",
                    "--region",
                    "--note",
                ],
            )?;
            let caller = flags
                .get("--caller")
                .ok_or_else(|| "missing --caller".to_string())?
                .clone();
            let channel = flags
                .get("--channel")
                .map(|s| LensSourceChannel::parse(s).map_err(|e| e.to_string()))
                .transpose()?
                .unwrap_or(LensSourceChannel::BrowserContextMenu);
            let url = flags
                .get("--url")
                .ok_or_else(|| "missing --url".to_string())?
                .clone();
            let title = flags.get("--title").cloned().unwrap_or_default();
            let body = read_body_arg(&flags)?;
            let in_private = flags
                .get("--in-private")
                .map(|v| parse_bool_strict(v, "--in-private"))
                .transpose()?
                .unwrap_or(false);
            let output_dir = PathBuf::from(
                flags
                    .get("--out-dir")
                    .ok_or_else(|| "missing --out-dir".to_string())?,
            );
            let region = flags
                .get("--region")
                .map(|r| parse_region_spec(r))
                .transpose()?
                .unwrap_or_default();
            let note = flags.get("--note").cloned().unwrap_or_default();
            let state_dir = flags.get("--state-dir").map(PathBuf::from);
            let mut svc = LensService::new(state_dir).map_err(|e| e.to_string())?;
            let snap = svc
                .render_derived_svg_card(DerivedSvgCardRequest {
                    caller,
                    source_channel: channel,
                    url,
                    title,
                    body,
                    in_private,
                    region,
                    note,
                    output_dir,
                })
                .map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&snap).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        "audit-tail" => {
            reject_extra_flags(&flags, &["--acs-lens-op", "--state-dir", "--limit"])?;
            let limit = match flags.get("--limit") {
                Some(raw) => {
                    if raw != raw.trim() || raw.is_empty() {
                        return Err("invalid --limit".into());
                    }
                    let v = raw
                        .parse::<usize>()
                        .map_err(|_| "invalid --limit".to_string())?;
                    if v == 0 || v > MAX_LENS_AUDIT_EVENTS {
                        return Err(format!("--limit must be 1..={MAX_LENS_AUDIT_EVENTS}"));
                    }
                    v
                }
                None => 50,
            };
            let state_dir = flags.get("--state-dir").map(PathBuf::from);
            let svc = LensService::new(state_dir).map_err(|e| e.to_string())?;
            let (events, quarantined) = svc.audit_tail(limit).map_err(|e| e.to_string())?;
            let out = serde_json::json!({
                "contract": ACS_LENS_CONTRACT,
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
        other => Err(format!("unknown --acs-lens-op '{other}'")),
    }
}

pub fn run_lens_verify_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(args, &["--work-dir"], &["--acs-lens-verify"])?;
    reject_extra_flags(&flags, &["--acs-lens-verify", "--work-dir"])?;
    let work_dir = PathBuf::from(
        flags
            .get("--work-dir")
            .ok_or_else(|| "missing --work-dir".to_string())?,
    );
    let safe_work =
        ensure_private_dir_step_by_step(&work_dir, "work-dir").map_err(|e| e.to_string())?;

    let state_dir = safe_work.join("state");
    let out_dir = safe_work.join("out");
    let private_out = safe_work.join("private_out");

    let mut svc = LensService::new(Some(state_dir.clone())).map_err(|e| e.to_string())?;
    let cap = svc.discover_capability();
    if cap.contract != ACS_LENS_CONTRACT
        || !cap.offline_only
        || !cap.zero_ui
        || !cap.zero_index_write
        || cap.live_ocr
        || cap.hybrid_memory_index
    {
        return Err("capability descriptor invariant mismatch".into());
    }

    let sample_body = "# AutoLens 架构\n## Structured Extract\n阅读 [设计文档](https://docs.autostack.local/design) 与 [规范](https://docs.autostack.local/spec)\n```rust\nfn lens() -> usize { 42 }\n```\n离线结构化提取保持零索引写入。";
    let s_menu = svc
        .extract(LensExtractRequest {
            caller: "auto-scape".into(),
            source_channel: LensSourceChannel::BrowserContextMenu,
            url: "https://docs.autostack.local/lens".into(),
            title: "AutoLens 指南".into(),
            body: sample_body.into(),
            in_private: false,
            persist_requested: false,
        })
        .map_err(|e| e.to_string())?;
    let s_mcp = svc
        .extract(LensExtractRequest {
            caller: "auto-scape".into(),
            source_channel: LensSourceChannel::BrowserMcp,
            url: "https://docs.autostack.local/lens".into(),
            title: "AutoLens 指南".into(),
            body: sample_body.into(),
            in_private: false,
            persist_requested: false,
        })
        .map_err(|e| e.to_string())?;
    if s_menu.source_hash != s_mcp.source_hash
        || s_menu.headings != s_mcp.headings
        || s_menu.links != s_mcp.links
        || s_menu.code_blocks != s_mcp.code_blocks
        || s_menu.keywords != s_mcp.keywords
        || s_menu.summary != s_mcp.summary
    {
        return Err("cross-channel extraction parity mismatch".into());
    }

    let svg_snap = svc
        .render_derived_svg_card(DerivedSvgCardRequest {
            caller: "auto-scape".into(),
            source_channel: LensSourceChannel::BrowserContextMenu,
            url: "https://docs.autostack.local/lens".into(),
            title: "Card <script>alert(1)</script>".into(),
            body: sample_body.into(),
            in_private: false,
            region: LensRegion::default(),
            note: "user's \"note\" & check".into(),
            output_dir: out_dir.clone(),
        })
        .map_err(|e| e.to_string())?;
    if svg_snap.artifact_kind != LensArtifactKind::DerivedSvgCard
        || svg_snap.is_raw_pixel_screenshot
    {
        return Err("derived SVG card misclassified".into());
    }

    let priv_err = svc.render_derived_svg_card(DerivedSvgCardRequest {
        caller: "auto-scape".into(),
        source_channel: LensSourceChannel::BrowserContextMenu,
        url: "https://bank.example.com/login".into(),
        title: "Login".into(),
        body: "secret".into(),
        in_private: true,
        region: LensRegion::default(),
        note: String::new(),
        output_dir: private_out.clone(),
    });
    if !matches!(priv_err, Err(LensError::PrivacyRefused { .. })) || private_out.exists() {
        return Err("privacy guard failed or created output dir".into());
    }

    let unauth_err = svc.extract(LensExtractRequest {
        caller: "rogue-app".into(),
        source_channel: LensSourceChannel::LensApp,
        url: "https://docs.autostack.local/lens".into(),
        title: "t".into(),
        body: "b".into(),
        in_private: false,
        persist_requested: false,
    });
    if !matches!(unauth_err, Err(LensError::UnauthorizedCaller { .. })) {
        return Err("unauthorized caller was not rejected".into());
    }

    let report = serde_json::json!({
        "contract": ACS_LENS_CONTRACT,
        "status": "pass",
        "source_hash": s_menu.source_hash,
        "headings_count": s_menu.headings.len(),
        "links_count": s_menu.links.len(),
        "code_blocks_count": s_menu.code_blocks.len(),
        "keywords_count": s_menu.keywords.len(),
        "svg_artifact_kind": svg_snap.artifact_kind.as_str(),
        "privacy_zero_files_verified": !private_out.exists(),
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
            "acs-lens-test-{tag}-{}-{seq}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&dir);
        dir
    }

    #[test]
    fn acs_lens_044_048_extraction_parity_and_bilingual_keywords() {
        let body = concat!(
            "# 标题一\n",
            "## Heading Two\n",
            "See [Docs](https://a.test/docs) and [Spec](https://a.test/spec) and [](https://empty-label) and [empty-target]()\n",
            "```rust\n",
            "# not a heading\n",
            "[not](https://ignored.test)\n",
            "fn main() {}\n",
            "```\n",
            "系统能力提取与结构化分析，系统能力保持离线。\n"
        );
        let snap = extract_lens_context("https://a.test/page", "AutoLens 测试", body);
        assert_eq!(snap.contract, ACS_LENS_CONTRACT);
        assert_eq!(
            snap.headings,
            vec![(1, "标题一".to_string()), (2, "Heading Two".to_string())]
        );
        assert_eq!(
            snap.links,
            vec![
                ("Docs".to_string(), "https://a.test/docs".to_string()),
                ("Spec".to_string(), "https://a.test/spec".to_string()),
            ]
        );
        assert_eq!(
            snap.code_blocks,
            vec![(
                "rust".to_string(),
                "# not a heading\n[not](https://ignored.test)\nfn main() {}".to_string()
            )]
        );
        assert_eq!(snap.source_hash, sha256_hex(body.as_bytes()));
        assert!(snap.keywords.contains(&"系统".to_string()));
        assert!(snap.keywords.contains(&"能力".to_string()));
        assert!(snap.keywords.len() <= 10);
        assert!(!snap.capabilities.live_ocr);
        assert!(snap.capabilities.offline_only);
        assert!(snap.capabilities.zero_ui);
        assert!(snap.capabilities.zero_index_write);
        assert!(!snap.capabilities.hybrid_memory_index);
        assert_eq!(snap.artifact_kind, LensArtifactKind::StructuredSnapshotOnly);
        assert!(!snap.is_raw_pixel_screenshot);
    }

    #[test]
    fn acs_lens_unclosed_fence_empty_title_and_cjk_240_summary() {
        let long_cjk = "中文内容测试".repeat(60); // 360 Unicode chars
        let body = format!("{long_cjk}\n```python\n# inside unclosed fence\nx = 1\n");
        let snap = extract_lens_context("https://a.test/fallback", "   ", &body);
        assert_eq!(snap.title, "https://a.test/fallback");
        assert!(snap.code_blocks.is_empty(), "unclosed fence must not emit partial block");
        assert!(snap.headings.is_empty(), "unclosed fence lines must not parse as headings");
        assert_eq!(snap.summary.chars().count(), 240);
    }

    #[test]
    fn acs_lens_privacy_refused_before_any_disk_write() {
        let out_priv = temp_dir("priv");
        let out_sens = temp_dir("sens");
        let mut svc = LensService::new(None).unwrap();

        let err1 = svc
            .render_derived_svg_card(DerivedSvgCardRequest {
                caller: "auto-scape".into(),
                source_channel: LensSourceChannel::BrowserContextMenu,
                url: "https://docs.autostack.local/ok".into(),
                title: "Private".into(),
                body: "hello".into(),
                in_private: true,
                region: LensRegion::default(),
                note: String::new(),
                output_dir: out_priv.clone(),
            })
            .unwrap_err();
        assert!(matches!(err1, LensError::PrivacyRefused { ref reason } if reason == "in_private_session"));
        assert!(!out_priv.exists(), "in_private must not create output_dir");

        let err2 = svc
            .render_derived_svg_card(DerivedSvgCardRequest {
                caller: "auto-scape".into(),
                source_channel: LensSourceChannel::BrowserMcp,
                url: "https://example.com/oauth/callback".into(),
                title: "OAuth".into(),
                body: "token=abc".into(),
                in_private: false,
                region: LensRegion::default(),
                note: String::new(),
                output_dir: out_sens.clone(),
            })
            .unwrap_err();
        assert!(matches!(err2, LensError::PrivacyRefused { ref reason } if reason == "sensitive_url"));
        assert!(!out_sens.exists(), "sensitive URL must not create output_dir");

        // In-memory extract with persist_requested=false succeeds but marks persistence_allowed=false.
        let snap = svc
            .extract(LensExtractRequest {
                caller: "auto-lens".into(),
                source_channel: LensSourceChannel::LensApp,
                url: "https://bank.example.com/account".into(),
                title: "Bank".into(),
                body: "balance".into(),
                in_private: false,
                persist_requested: false,
            })
            .unwrap();
        assert!(!snap.privacy.persistence_allowed);
        assert!(snap.privacy.sensitive_url);
        assert!(!snap.privacy.index_written);

        // With persist_requested=true, both sensitive URL and in_private are refused.
        let err3 = svc
            .extract(LensExtractRequest {
                caller: "auto-lens".into(),
                source_channel: LensSourceChannel::LensApp,
                url: "https://bank.example.com/account".into(),
                title: "Bank".into(),
                body: "balance".into(),
                in_private: false,
                persist_requested: true,
            })
            .unwrap_err();
        assert!(matches!(err3, LensError::PrivacyRefused { ref reason } if reason == "sensitive_url"));

        let err4 = svc
            .extract(LensExtractRequest {
                caller: "auto-lens".into(),
                source_channel: LensSourceChannel::LensApp,
                url: "https://docs.autostack.local/normal".into(),
                title: "Incognito".into(),
                body: "private".into(),
                in_private: true,
                persist_requested: true,
            })
            .unwrap_err();
        assert!(matches!(err4, LensError::PrivacyRefused { ref reason } if reason == "in_private_session"));
    }

    #[test]
    fn acs_lens_derived_svg_card_escapes_xml_strips_ctrl_and_avoids_same_ms_collision() {
        let out = temp_dir("svg");
        let mut svc = LensService::new(None).unwrap();
        let snap1 = svc
            .render_derived_svg_card(DerivedSvgCardRequest {
                caller: "auto-scape".into(),
                source_channel: LensSourceChannel::BrowserContextMenu,
                url: "https://docs.autostack.local/p?a=1&b=2".into(),
                title: "<b>Title\u{0007}</b> & 'quote'".into(),
                body: "Body\u{0001} <tag> \"text\"".into(),
                in_private: false,
                region: LensRegion::default(),
                note: "<script>evil()\u{0008}</script>".into(),
                output_dir: out.clone(),
            })
            .unwrap();
        let snap2 = svc
            .render_derived_svg_card(DerivedSvgCardRequest {
                caller: "auto-scape".into(),
                source_channel: LensSourceChannel::BrowserContextMenu,
                url: "https://docs.autostack.local/p?a=1&b=2".into(),
                title: "Second".into(),
                body: "Body\u{0001} <tag> \"text\"".into(),
                in_private: false,
                region: LensRegion::default(),
                note: "second note".into(),
                output_dir: out.clone(),
            })
            .unwrap();
        assert_eq!(snap1.artifact_kind, LensArtifactKind::DerivedSvgCard);
        assert!(!snap1.is_raw_pixel_screenshot);
        let p1 = snap1.artifact_path.unwrap();
        let p2 = snap2.artifact_path.unwrap();
        assert_ne!(p1, p2, "same-ms captures must not overwrite each other");
        assert!(p1.is_file() && p2.is_file());
        let content = fs::read_to_string(&p1).unwrap();
        assert!(content.contains("data-artifact-kind=\"derived_svg_card\""));
        assert!(content.contains("data-raw-pixel-screenshot=\"false\""));
        assert!(content.contains("<metadata>artifact_kind=derived_svg_card;is_raw_pixel_screenshot=false;pixel_provider=acs.screenshot/1</metadata>"));
        assert!(!content.contains("<script>"));
        assert!(!content.contains('\u{0007}'));
        assert!(!content.contains('\u{0001}'));
        assert!(!content.contains('\u{0008}'));
        assert!(content.contains("&lt;script&gt;evil()&lt;/script&gt;"));
        assert!(content.contains("&apos;quote&apos;"));
        let _ = fs::remove_dir_all(&out);
    }

    #[test]
    fn acs_lens_review_hardening_caller_redaction_tampered_audit_cli_and_bounds() {
        let state = temp_dir("hardening");
        let mut svc = LensService::new(Some(state.clone())).unwrap();

        // P1-1: Invalid caller containing URL/secret must NOT leak into audit log.
        let err = svc
            .extract(LensExtractRequest {
                caller: "https://secret-leak.internal/path/token123".into(),
                source_channel: LensSourceChannel::LensApp,
                url: "https://docs.autostack.local/ok".into(),
                title: "t".into(),
                body: "b".into(),
                in_private: false,
                persist_requested: false,
            })
            .unwrap_err();
        assert!(matches!(err, LensError::InvalidInput { .. }));
        let audit_raw = fs::read_to_string(state.join("acs-lens-audit.json")).unwrap();
        assert!(!audit_raw.contains("secret-leak.internal"));
        assert!(!audit_raw.contains("token123"));
        assert!(audit_raw.contains(REDACTED_INVALID_CALLER));

        // P1-2: Tampered-but-valid JSON with forged operation/artifact_kind/channel must be quarantined.
        let tampered = serde_json::json!({
            "version": 1,
            "next_seq": 2,
            "events": [{
                "seq": 1,
                "timestamp_ms": 1,
                "caller": "auto-lens",
                "source_channel": "bogus_channel",
                "operation": "evil_op",
                "outcome": "ok",
                "artifact_kind": "raw_pixel_screenshot",
                "in_private": false,
                "sensitive_url": false,
                "index_written": false,
                "network_used": false,
                "headings_count": 0,
                "links_count": 0,
                "code_blocks_count": 0,
                "keywords_count": 0,
                "bytes_written": 0
            }]
        });
        fs::write(
            state.join("acs-lens-audit.json"),
            serde_json::to_vec(&tampered).unwrap(),
        )
        .unwrap();
        let (events, quarantined) = svc.audit_tail(10).unwrap();
        assert!(quarantined, "tampered audit JSON must be quarantined");
        assert!(events.is_empty());

        // P2-3: Unbounded region x/y rejected.
        let huge_x = LensRegion {
            x: 1e300,
            ..LensRegion::default()
        };
        assert!(matches!(
            huge_x.validate(),
            Err(LensError::InvalidRegion { .. })
        ));
        let bad_region = LensRegion {
            width: 0.0,
            ..LensRegion::default()
        };
        assert!(matches!(
            bad_region.validate(),
            Err(LensError::InvalidRegion { .. })
        ));
        let nan_region = LensRegion {
            dpr: f64::NAN,
            ..LensRegion::default()
        };
        assert!(matches!(
            nan_region.validate(),
            Err(LensError::InvalidRegion { .. })
        ));
        assert!(parse_region_spec("0,0,100,100,1280,800,1.5,invalid_cs").is_err());

        // Strict CLI parser unit checks + P1-4 no state-dir creation on invalid op/discover.
        let parsed = parse_cli_flags(
            &[
                "ui-desktop".into(),
                "--acs-lens-op".into(),
                "discover".into(),
            ],
            &["--acs-lens-op"],
            &[],
        )
        .unwrap();
        assert_eq!(parsed.get("--acs-lens-op").map(String::as_str), Some("discover"));
        assert!(parse_cli_flags(
            &["ui-desktop".into(), "--acs-lens-op".into()],
            &["--acs-lens-op"],
            &[]
        )
        .is_err());
        assert!(parse_cli_flags(
            &[
                "ui-desktop".into(),
                "--acs-lens-op".into(),
                "discover".into(),
                "--acs-lens-op".into(),
                "extract".into()
            ],
            &["--acs-lens-op"],
            &[]
        )
        .is_err());
        assert!(reject_extra_flags(&parsed, &["--other"]).is_err());

        let never_created = temp_dir("never_created");
        assert!(run_lens_op_cli(&[
            "ui-desktop".into(),
            "--acs-lens-op".into(),
            "bogus".into(),
            "--state-dir".into(),
            never_created.to_string_lossy().into(),
        ])
        .is_err());
        assert!(!never_created.exists(), "invalid op must not create state_dir");
        assert!(run_lens_op_cli(&[
            "ui-desktop".into(),
            "--acs-lens-op".into(),
            "discover".into(),
            "--state-dir".into(),
            never_created.to_string_lossy().into(),
        ])
        .is_err());
        assert!(!never_created.exists(), "discover must not create state_dir");

        // Bare root path rejected.
        assert!(validate_path_no_symlinks_to_leaf(Path::new("/"), "out-dir").is_err());
        assert!(validate_id("..", "caller").is_err());
        assert!(validate_id(" auto-lens", "caller").is_err());
        let _ = fs::remove_dir_all(&state);
    }
}
