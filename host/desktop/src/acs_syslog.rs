//! PLAN-129 (ACS-14): Unified structured system log service (`acs.syslog/1`) &
//! Design 11 §8.4 P0 joint acceptance harness (ACS-12 + ACS-13 + ACS-14).
//!
//! Design 11 §8.3 invariants:
//! - Hosted in-session by `os-desktop` (no new always-on daemon; preserves and
//!   mirrors allowlisted summaries into `auto_ui_runtime::ui::syslog::push`).
//! - Host-attested `source` (derived from validated canonical `CallerContext.app_id`,
//!   never spoofable; cross-app audit ingestion and correlation linking require
//!   dedicated `SyslogPermission::HostIngest`).
//! - Strict privacy allowlist on structured events: `seq`, `timestamp_ms`,
//!   `level`, `source`, `capability`, `op`, `result_code`, `duration_ms`,
//!   content-free `correlation_id`, optional `task_id`. Free-form body text,
//!   image data, full file paths, query-string URLs, and credentials are NEVER
//!   admitted into structured events or exports.
//! - Non-blocking writes: ring overflow, host-clock sliding-window rate-limit
//!   drops, viewer absence, or local rotation disk I/O errors NEVER block or
//!   fail the originating business operation.
//! - Principal isolation: regular apps query ONLY their own events or events
//!   explicitly linked by the host via `link_participant_correlation`; cross-app
//!   viewing, export, retention management, and host ingestion are separately
//!   authorized.
//! - Mandatory export preview (`preview_export` -> bound single-use token ->
//!   `commit_export`) with bounded pending previews and legacy free-text entries
//!   flagged `requires_review` and excluded from export by default.
//! - Opt-in user-scoped bounded local rotation (OFF by default) resuming numeric
//!   segment numbering across restarts, enforcing segment size, total byte cap,
//!   TTL expiration (via host clock), and explicit clear.

use crate::acs_clipboard::{
    CallerContext, ClipboardAuditEvent, ClipboardService, ClipboardWriteRequest,
    MemoryClipboardBackend,
};
use crate::acs_screenshot::{
    decode_flattened_rgba_png, CaptureDomain, CaptureRequest, CaptureTarget, CaptureTrigger,
    DisplayDescriptor, DisplaySurface, EditOp, LogicalRect, ScreenshotAuditEvent,
    ScreenshotService, SyntheticCaptureBackend, WindowTarget,
};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::fmt;
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;
use std::time::{SystemTime, UNIX_EPOCH};

pub const ACS_SYSLOG_CONTRACT: &str = "acs.syslog/1";
pub const DEFAULT_SYSLOG_RING_CAP: usize = 1000;
pub const DEFAULT_RATE_WINDOW_MS: u64 = 1_000;
pub const DEFAULT_RATE_MAX_PER_SOURCE: usize = 64;
pub const MAX_LINKED_CORRELATIONS_PER_APP: usize = 256;
pub const MAX_PENDING_EXPORTS: usize = 16;
pub const PENDING_EXPORT_TTL_MS: u64 = 300_000;

// ---------------------------------------------------------------------------
// Errors & Types
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum SyslogError {
    PermissionDenied {
        caller: String,
        operation: String,
        reason: String,
    },
    InvalidArgument {
        detail: String,
    },
    PreviewRequired {
        detail: String,
    },
    IoError {
        detail: String,
    },
}

impl SyslogError {
    pub fn result_code(&self) -> &'static str {
        match self {
            SyslogError::PermissionDenied { .. } => "permission_denied",
            SyslogError::InvalidArgument { .. } => "invalid_argument",
            SyslogError::PreviewRequired { .. } => "preview_required",
            SyslogError::IoError { .. } => "io_error",
        }
    }
}

impl fmt::Display for SyslogError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            SyslogError::PermissionDenied {
                caller,
                operation,
                reason,
            } => write!(
                f,
                "syslog permission denied for '{caller}' on '{operation}': {reason}"
            ),
            SyslogError::InvalidArgument { detail } => {
                write!(f, "invalid syslog argument: {detail}")
            }
            SyslogError::PreviewRequired { detail } => {
                write!(f, "export preview required: {detail}")
            }
            SyslogError::IoError { detail } => write!(f, "syslog I/O error: {detail}"),
        }
    }
}

impl std::error::Error for SyslogError {}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum LogLevel {
    Info,
    Warn,
    Error,
}

impl LogLevel {
    pub fn as_str(self) -> &'static str {
        match self {
            LogLevel::Info => "info",
            LogLevel::Warn => "warn",
            LogLevel::Error => "error",
        }
    }

    pub fn parse_lossy(s: &str) -> Self {
        match s {
            "error" => LogLevel::Error,
            "warn" => LogLevel::Warn,
            _ => LogLevel::Info,
        }
    }

    fn to_ui_level(self) -> auto_ui_runtime::ui::syslog::SyslogLevel {
        match self {
            LogLevel::Info => auto_ui_runtime::ui::syslog::SyslogLevel::Info,
            LogLevel::Warn => auto_ui_runtime::ui::syslog::SyslogLevel::Warn,
            LogLevel::Error => auto_ui_runtime::ui::syslog::SyslogLevel::Error,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SyslogPermission {
    Write,
    ReadOwn,
    ReadCrossApp,
    Export,
    ManageRetention,
    HostIngest,
}

#[derive(Clone, Debug, Default)]
pub struct SyslogAuthPolicy {
    pub grants: BTreeMap<String, BTreeSet<SyslogPermission>>,
    pub default_app_grants: BTreeSet<SyslogPermission>,
}

impl SyslogAuthPolicy {
    pub fn desktop_default() -> Self {
        let mut default_app_grants = BTreeSet::new();
        default_app_grants.insert(SyslogPermission::Write);
        default_app_grants.insert(SyslogPermission::ReadOwn);

        let mut grants = BTreeMap::new();
        let mut viewer_perms = default_app_grants.clone();
        viewer_perms.insert(SyslogPermission::ReadCrossApp);
        grants.insert("auto-syslog".to_string(), viewer_perms.clone());

        let mut admin_perms = viewer_perms.clone();
        admin_perms.insert(SyslogPermission::Export);
        admin_perms.insert(SyslogPermission::ManageRetention);
        grants.insert("auto-syslog-export".to_string(), admin_perms.clone());
        grants.insert("auto-os-config".to_string(), admin_perms);

        let mut host_perms = default_app_grants.clone();
        host_perms.insert(SyslogPermission::ReadCrossApp);
        host_perms.insert(SyslogPermission::HostIngest);
        grants.insert("os-shell".to_string(), host_perms.clone());
        grants.insert("acs-host".to_string(), host_perms);

        Self {
            grants,
            default_app_grants,
        }
    }

    pub fn set_app_permissions(
        &mut self,
        app_id: &str,
        perms: impl IntoIterator<Item = SyslogPermission>,
    ) {
        self.grants
            .insert(app_id.to_string(), perms.into_iter().collect());
    }

    pub fn is_allowed(&self, app_id: &str, perm: SyslogPermission) -> bool {
        if let Some(specific) = self.grants.get(app_id) {
            specific.contains(&perm)
        } else {
            self.default_app_grants.contains(&perm)
        }
    }
}

/// Strict allowlist structured diagnostic event (Design 11 §8.3).
/// Structurally excludes clipboard bodies, images, file paths, query URLs, and credentials.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SyslogEvent {
    pub seq: u64,
    pub timestamp_ms: u64,
    pub level: LogLevel,
    /// Host-attested real caller source (derived from canonical `CallerContext.app_id`).
    pub source: String,
    pub capability: String,
    pub op: String,
    pub result_code: String,
    pub duration_ms: u64,
    /// Content-free correlation ID (NEVER derived from content hash).
    pub correlation_id: String,
    pub task_id: Option<String>,
}

/// Input payload for emitting a structured event (source is attested by host).
#[derive(Clone, Debug)]
pub struct StructuredEventInput {
    pub timestamp_ms: Option<u64>,
    pub level: LogLevel,
    pub capability: String,
    pub op: String,
    pub result_code: String,
    pub duration_ms: u64,
    pub correlation_id: String,
    pub task_id: Option<String>,
}

/// Legacy unstructured log entry — explicitly marked `requires_review: true`
/// and excluded from export by default (Design 11 §8.3).
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LegacyFreeTextEntry {
    pub seq: u64,
    pub timestamp_ms: u64,
    pub level: LogLevel,
    pub source: String,
    pub raw_redacted_preview: String,
    pub requires_review: bool,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct WriteOutcome {
    pub accepted: bool,
    pub seq: Option<u64>,
    pub dropped_rate_limit: bool,
    pub evicted_ring_full: bool,
    pub field_sanitized: bool,
    pub rotation_error: Option<String>,
}

#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct QueryFilter {
    pub source: Option<String>,
    pub capability: Option<String>,
    pub level: Option<LogLevel>,
    pub correlation_id: Option<String>,
    pub task_id: Option<String>,
    pub since_ms: Option<u64>,
    pub until_ms: Option<u64>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ExportPreview {
    pub preview_token: String,
    pub event_count: usize,
    pub legacy_excluded_count: usize,
    pub sources: Vec<String>,
    pub capabilities: Vec<String>,
    pub earliest_ms: Option<u64>,
    pub latest_ms: Option<u64>,
    pub contains_legacy_free_text: bool,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ExportReceipt {
    pub preview_token: String,
    pub dest_path: PathBuf,
    pub exported_event_count: usize,
    pub legacy_excluded_count: usize,
    pub sha256: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct RateLimitPolicy {
    pub window_ms: u64,
    pub max_events_per_source: usize,
}

impl Default for RateLimitPolicy {
    fn default() -> Self {
        Self {
            window_ms: DEFAULT_RATE_WINDOW_MS,
            max_events_per_source: DEFAULT_RATE_MAX_PER_SOURCE,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct RotationPolicy {
    /// Default OFF (session-only in-memory ring).
    pub enabled: bool,
    pub root_dir: Option<PathBuf>,
    pub max_segment_bytes: usize,
    pub max_total_bytes: usize,
    pub max_age_ms: u64,
}

impl Default for RotationPolicy {
    fn default() -> Self {
        Self {
            enabled: false,
            root_dir: None,
            max_segment_bytes: 64 * 1024,
            max_total_bytes: 512 * 1024,
            max_age_ms: 7 * 24 * 3600 * 1000,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SyslogStats {
    pub ring_len: usize,
    pub ring_capacity: usize,
    pub ring_evicted_count: u64,
    pub rate_dropped_total: u64,
    pub rate_dropped_by_source: BTreeMap<String, u64>,
    pub legacy_unreviewed_count: usize,
    pub rotation_enabled: bool,
    pub rotation_error_count: u64,
}

// ---------------------------------------------------------------------------
// Strict Privacy Allowlist Sanitizer
// ---------------------------------------------------------------------------

const DENIED_PRIVACY_KEYWORDS: &[&str] = &[
    "bearer",
    "token",
    "api_key",
    "apikey",
    "password",
    "passwd",
    "secret",
    "credential",
    "private_key",
    "cookie",
    "jwt",
    "http",
    "https",
];

/// Strict token allowlist for structured metadata fields (`source`, `capability`,
/// `op`, `result_code`, `correlation_id`, `task_id`).
/// Allows ONLY ASCII alphanumeric + `-`, `_`, `.` (no `:`, `/`, `\`, `?`, `=`,
/// whitespace, or credential keywords) so free-form text, file paths, query
/// URLs, and credentials can NEVER slip into structured logs.
fn validate_allowlist_token(raw: &str, max_len: usize) -> Option<String> {
    if raw.is_empty() || raw.len() > max_len {
        return None;
    }
    if !raw
        .chars()
        .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
    {
        return None;
    }
    let lower = raw.to_ascii_lowercase();
    if DENIED_PRIVACY_KEYWORDS.iter().any(|kw| lower.contains(kw)) {
        return None;
    }
    Some(raw.to_string())
}

fn sanitize_allowlist_field(raw: &str, max_len: usize, fallback: &str) -> (String, bool) {
    match validate_allowlist_token(raw, max_len) {
        Some(valid) => (valid, false),
        None => (fallback.to_string(), true),
    }
}

fn parse_segment_index(file_name: &str) -> Option<u64> {
    let rest = file_name.strip_prefix("syslog-seg-")?;
    let num = rest.strip_suffix(".ndjson")?;
    if num.is_empty() || !num.chars().all(|c| c.is_ascii_digit()) {
        return None;
    }
    num.parse::<u64>().ok()
}

fn now_epoch_ms() -> u64 {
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

// ---------------------------------------------------------------------------
// Pending Export Preview Binding
// ---------------------------------------------------------------------------

struct PendingExport {
    caller_app: String,
    created_at_ms: u64,
    snapshot_events: Vec<SyslogEvent>,
    legacy_excluded_count: usize,
}

// ---------------------------------------------------------------------------
// Session Syslog Service (`acs.syslog/1`)
// ---------------------------------------------------------------------------

pub struct SyslogService {
    owner_user_id: String,
    owner_session_id: String,
    capacity: usize,
    auth: SyslogAuthPolicy,
    rate_limit: RateLimitPolicy,
    rotation: RotationPolicy,
    mirror_to_autoui_ring: bool,
    host_clock_override_ms: Option<u64>,
    next_seq: AtomicU64,
    next_token: AtomicU64,
    ring: VecDeque<SyslogEvent>,
    legacy_entries: VecDeque<LegacyFreeTextEntry>,
    /// Bounded FIFO of host-linked cross-app correlations per participant app.
    /// Populated ONLY via `HostIngest`-authorized `link_participant_correlation`.
    linked_correlations: BTreeMap<String, VecDeque<String>>,
    /// Per-source sliding window host timestamps for rate limiting.
    source_windows: BTreeMap<String, VecDeque<u64>>,
    ring_evicted_count: u64,
    rate_dropped_total: u64,
    rate_dropped_by_source: BTreeMap<String, u64>,
    rotation_error_count: u64,
    active_segment_idx: u64,
    segment_timestamps: BTreeMap<u64, u64>,
    pending_exports: BTreeMap<String, PendingExport>,
    pending_export_order: VecDeque<String>,
}

impl SyslogService {
    pub fn new(
        owner_user_id: impl Into<String>,
        owner_session_id: impl Into<String>,
        capacity: usize,
    ) -> Self {
        Self {
            owner_user_id: owner_user_id.into(),
            owner_session_id: owner_session_id.into(),
            capacity: capacity.max(1),
            auth: SyslogAuthPolicy::desktop_default(),
            rate_limit: RateLimitPolicy::default(),
            rotation: RotationPolicy::default(),
            mirror_to_autoui_ring: true,
            host_clock_override_ms: None,
            next_seq: AtomicU64::new(1),
            next_token: AtomicU64::new(1),
            ring: VecDeque::new(),
            legacy_entries: VecDeque::new(),
            linked_correlations: BTreeMap::new(),
            source_windows: BTreeMap::new(),
            ring_evicted_count: 0,
            rate_dropped_total: 0,
            rate_dropped_by_source: BTreeMap::new(),
            rotation_error_count: 0,
            active_segment_idx: 1,
            segment_timestamps: BTreeMap::new(),
            pending_exports: BTreeMap::new(),
            pending_export_order: VecDeque::new(),
        }
    }

    pub fn auth_mut(&mut self) -> &mut SyslogAuthPolicy {
        &mut self.auth
    }

    pub fn set_rate_limit(&mut self, policy: RateLimitPolicy) {
        self.rate_limit = policy;
    }

    pub fn set_mirror_to_autoui_ring(&mut self, mirror: bool) {
        self.mirror_to_autoui_ring = mirror;
    }

    /// Host-controlled clock override (used for deterministic rate-limit and
    /// rotation TTL verification; untrusted callers cannot manipulate this).
    pub fn set_host_clock_ms(&mut self, ts_ms: Option<u64>) {
        self.host_clock_override_ms = ts_ms;
    }

    fn host_now_ms(&self) -> u64 {
        self.host_clock_override_ms.unwrap_or_else(now_epoch_ms)
    }

    pub fn stats(&self) -> SyslogStats {
        SyslogStats {
            ring_len: self.ring.len(),
            ring_capacity: self.capacity,
            ring_evicted_count: self.ring_evicted_count,
            rate_dropped_total: self.rate_dropped_total,
            rate_dropped_by_source: self.rate_dropped_by_source.clone(),
            legacy_unreviewed_count: self.legacy_entries.len(),
            rotation_enabled: self.rotation.enabled,
            rotation_error_count: self.rotation_error_count,
        }
    }

    fn authorize(
        &self,
        caller: &CallerContext,
        perm: SyslogPermission,
        op: &str,
    ) -> Result<(), SyslogError> {
        if caller.user_id != self.owner_user_id || caller.session_id != self.owner_session_id {
            return Err(SyslogError::PermissionDenied {
                caller: caller.app_id.clone(),
                operation: op.to_string(),
                reason: "cross_session_access_denied".to_string(),
            });
        }
        // P1-1: Require canonical allowlist app_id (no leading/trailing whitespace or spoofing)
        if validate_allowlist_token(&caller.app_id, 64).as_deref() != Some(caller.app_id.as_str())
        {
            return Err(SyslogError::PermissionDenied {
                caller: "invalid-caller".to_string(),
                operation: op.to_string(),
                reason: "invalid_caller_app_id".to_string(),
            });
        }
        if !self.auth.is_allowed(&caller.app_id, perm) {
            return Err(SyslogError::PermissionDenied {
                caller: caller.app_id.clone(),
                operation: op.to_string(),
                reason: format!("missing_permission:{perm:?}"),
            });
        }
        Ok(())
    }

    fn check_rate_limit(&mut self, source: &str, host_ts_ms: u64) -> bool {
        let win_ms = self.rate_limit.window_ms;
        let max_per = self.rate_limit.max_events_per_source;
        if max_per == 0 {
            self.rate_dropped_total += 1;
            *self
                .rate_dropped_by_source
                .entry(source.to_string())
                .or_insert(0) += 1;
            return false;
        }
        let window = self.source_windows.entry(source.to_string()).or_default();
        while let Some(&front) = window.front() {
            if host_ts_ms.saturating_sub(front) >= win_ms {
                window.pop_front();
            } else {
                break;
            }
        }
        if window.len() >= max_per {
            self.rate_dropped_total += 1;
            *self
                .rate_dropped_by_source
                .entry(source.to_string())
                .or_insert(0) += 1;
            return false;
        }
        window.push_back(host_ts_ms);
        true
    }

    fn is_correlation_linked(&self, app_id: &str, correlation_id: &str) -> bool {
        self.linked_correlations
            .get(app_id)
            .is_some_and(|q| q.iter().any(|c| c == correlation_id))
    }

    /// Host-authorized correlation linking (requires `HostIngest`).
    /// Grants `app_id` read visibility for the specific `correlation_id` (e.g.,
    /// direct Screenshot -> Notes failure diagnostics) with bounded FIFO storage.
    pub fn link_participant_correlation(
        &mut self,
        host_caller: &CallerContext,
        app_id: &str,
        correlation_id: &str,
    ) -> Result<(), SyslogError> {
        self.authorize(
            host_caller,
            SyslogPermission::HostIngest,
            "link_participant_correlation",
        )?;
        let Some(clean_app) = validate_allowlist_token(app_id, 64) else {
            return Err(SyslogError::InvalidArgument {
                detail: "invalid participant app_id".to_string(),
            });
        };
        let Some(clean_corr) = validate_allowlist_token(correlation_id, 64) else {
            return Err(SyslogError::InvalidArgument {
                detail: "invalid correlation_id".to_string(),
            });
        };
        if clean_corr == "corr-redacted" {
            return Err(SyslogError::InvalidArgument {
                detail: "redacted correlation cannot be linked".to_string(),
            });
        }
        let queue = self.linked_correlations.entry(clean_app).or_default();
        if !queue.iter().any(|c| c == &clean_corr) {
            if queue.len() >= MAX_LINKED_CORRELATIONS_PER_APP {
                queue.pop_front();
            }
            queue.push_back(clean_corr);
        }
        Ok(())
    }

    fn emit_attested(
        &mut self,
        attested_source: String,
        input: StructuredEventInput,
    ) -> WriteOutcome {
        let host_ts = self.host_now_ms();
        let (capability, s2) = sanitize_allowlist_field(&input.capability, 48, "unknown-cap");
        let (op, s3) = sanitize_allowlist_field(&input.op, 64, "unknown-op");
        let (result_code, s4) = sanitize_allowlist_field(&input.result_code, 48, "redacted");
        let (correlation_id, s5) =
            sanitize_allowlist_field(&input.correlation_id, 64, "corr-redacted");
        let (task_id, s6) = match input.task_id {
            Some(ref t) => {
                let (clean, mod_flag) = sanitize_allowlist_field(t, 64, "task-redacted");
                (Some(clean), mod_flag)
            }
            None => (None, false),
        };
        let field_sanitized = s2 || s3 || s4 || s5 || s6;

        // P1-2: Sliding-window rate limit ALWAYS uses host_now_ms()
        if !self.check_rate_limit(&attested_source, host_ts) {
            return WriteOutcome {
                accepted: false,
                seq: None,
                dropped_rate_limit: true,
                evicted_ring_full: false,
                field_sanitized,
                rotation_error: None,
            };
        }

        let seq = self.next_seq.fetch_add(1, Ordering::SeqCst);
        let event = SyslogEvent {
            seq,
            timestamp_ms: host_ts,
            level: input.level,
            source: attested_source,
            capability,
            op,
            result_code,
            duration_ms: input.duration_ms,
            correlation_id,
            task_id,
        };

        let mut evicted_ring_full = false;
        if self.ring.len() >= self.capacity {
            self.ring.pop_front();
            self.ring_evicted_count += 1;
            evicted_ring_full = true;
        }
        self.ring.push_back(event.clone());

        // Mirror concise allowlisted summary into legacy AutoUI 1000-entry ring
        if self.mirror_to_autoui_ring {
            let line = format!(
                "cap={} op={} res={} dur={}ms corr={}",
                event.capability,
                event.op,
                event.result_code,
                event.duration_ms,
                event.correlation_id
            );
            let _ =
                auto_ui_runtime::ui::syslog::push(event.level.to_ui_level(), &event.source, line);
        }

        // Optional user-enabled bounded local rotation (non-blocking on I/O failure!)
        let rotation_error = if self.rotation.enabled {
            match self.append_rotated_event(&event, host_ts) {
                Ok(()) => None,
                Err(e) => {
                    self.rotation_error_count += 1;
                    Some(e)
                }
            }
        } else {
            None
        };

        WriteOutcome {
            accepted: true,
            seq: Some(seq),
            dropped_rate_limit: false,
            evicted_ring_full,
            field_sanitized,
            rotation_error,
        }
    }

    /// Non-blocking structured event write. NEVER fails or blocks the caller;
    /// source is strictly attested from canonical `caller.app_id`, and rate
    /// limiting / timestamps use the host clock.
    pub fn write_event(
        &mut self,
        caller: &CallerContext,
        input: StructuredEventInput,
    ) -> WriteOutcome {
        if self.authorize(caller, SyslogPermission::Write, "write_event").is_err() {
            return WriteOutcome {
                accepted: false,
                seq: None,
                dropped_rate_limit: false,
                evicted_ring_full: false,
                field_sanitized: false,
                rotation_error: None,
            };
        }
        self.emit_attested(caller.app_id.clone(), input)
    }

    /// Host-only ingestion of an ACS-12 `ClipboardAuditEvent` (requires `HostIngest`).
    pub fn ingest_clipboard_audit(
        &mut self,
        host_caller: &CallerContext,
        ev: &ClipboardAuditEvent,
    ) -> WriteOutcome {
        if self
            .authorize(
                host_caller,
                SyslogPermission::HostIngest,
                "ingest_clipboard_audit",
            )
            .is_err()
        {
            return WriteOutcome {
                accepted: false,
                seq: None,
                dropped_rate_limit: false,
                evicted_ring_full: false,
                field_sanitized: false,
                rotation_error: None,
            };
        }
        let (source, src_sanitized) = sanitize_allowlist_field(&ev.source_app, 64, "unknown-app");
        let mut out = self.emit_attested(
            source,
            StructuredEventInput {
                timestamp_ms: Some(ev.timestamp_ms),
                level: LogLevel::parse_lossy(&ev.level),
                capability: ev.capability.clone(),
                op: ev.op.clone(),
                result_code: ev.result_code.clone(),
                duration_ms: ev.duration_ms,
                correlation_id: ev.correlation_id.clone(),
                task_id: None,
            },
        );
        out.field_sanitized |= src_sanitized;
        out
    }

    /// Host-only ingestion of an ACS-13 `ScreenshotAuditEvent` (requires `HostIngest`).
    pub fn ingest_screenshot_audit(
        &mut self,
        host_caller: &CallerContext,
        ev: &ScreenshotAuditEvent,
    ) -> WriteOutcome {
        if self
            .authorize(
                host_caller,
                SyslogPermission::HostIngest,
                "ingest_screenshot_audit",
            )
            .is_err()
        {
            return WriteOutcome {
                accepted: false,
                seq: None,
                dropped_rate_limit: false,
                evicted_ring_full: false,
                field_sanitized: false,
                rotation_error: None,
            };
        }
        let (source, src_sanitized) = sanitize_allowlist_field(&ev.source_app, 64, "unknown-app");
        let mut out = self.emit_attested(
            source,
            StructuredEventInput {
                timestamp_ms: Some(ev.timestamp_ms),
                level: LogLevel::parse_lossy(&ev.level),
                capability: ev.capability.clone(),
                op: ev.op.clone(),
                result_code: ev.result_code.clone(),
                duration_ms: ev.duration_ms,
                correlation_id: ev.correlation_id.clone(),
                task_id: None,
            },
        );
        out.field_sanitized |= src_sanitized;
        out
    }

    /// Records a legacy free-text line flagged `requires_review: true` (excluded
    /// from exports by default), subject to per-source rate limiting.
    pub fn record_legacy_free_text(
        &mut self,
        caller: &CallerContext,
        level: LogLevel,
        text: &str,
    ) -> bool {
        if self
            .authorize(caller, SyslogPermission::Write, "record_legacy")
            .is_err()
        {
            return false;
        }
        let host_ts = self.host_now_ms();
        if !self.check_rate_limit(&caller.app_id, host_ts) {
            return false;
        }
        let seq = self.next_seq.fetch_add(1, Ordering::SeqCst);
        let redacted = format!("[legacy-unreviewed len={}]", text.len());
        if self.legacy_entries.len() >= self.capacity {
            self.legacy_entries.pop_front();
        }
        self.legacy_entries.push_back(LegacyFreeTextEntry {
            seq,
            timestamp_ms: host_ts,
            level,
            source: caller.app_id.clone(),
            raw_redacted_preview: redacted,
            requires_review: true,
        });
        true
    }

    /// Principal-isolated query. Regular apps can read ONLY their own events,
    /// OR cross-app events for a specific `correlation_id` explicitly linked by
    /// the host via `link_participant_correlation`.
    pub fn query(
        &self,
        caller: &CallerContext,
        filter: &QueryFilter,
    ) -> Result<Vec<SyslogEvent>, SyslogError> {
        self.authorize(caller, SyslogPermission::ReadOwn, "query")?;
        let cross_app = self
            .auth
            .is_allowed(&caller.app_id, SyslogPermission::ReadCrossApp);

        let mut host_linked_corr_query = false;
        if !cross_app {
            if let Some(ref requested_src) = filter.source {
                if requested_src != &caller.app_id {
                    return Err(SyslogError::PermissionDenied {
                        caller: caller.app_id.clone(),
                        operation: "query".to_string(),
                        reason: "cross_principal_read_denied".to_string(),
                    });
                }
            }
            if let Some(ref corr) = filter.correlation_id {
                if self.is_correlation_linked(&caller.app_id, corr) {
                    host_linked_corr_query = true;
                } else {
                    let has_own_on_corr = self
                        .ring
                        .iter()
                        .any(|e| e.source == caller.app_id && &e.correlation_id == corr);
                    let foreign_exists_on_corr = self
                        .ring
                        .iter()
                        .any(|e| e.source != caller.app_id && &e.correlation_id == corr);
                    if !has_own_on_corr && foreign_exists_on_corr {
                        return Err(SyslogError::PermissionDenied {
                            caller: caller.app_id.clone(),
                            operation: "query".to_string(),
                            reason: "unowned_correlation_read_denied".to_string(),
                        });
                    }
                }
            }
        }

        let mut results = Vec::new();
        for ev in &self.ring {
            if !cross_app {
                let is_own_source = ev.source == caller.app_id;
                let is_host_linked = host_linked_corr_query
                    && filter.correlation_id.as_deref() == Some(ev.correlation_id.as_str());
                if !is_own_source && !is_host_linked {
                    continue;
                }
            }
            if let Some(ref s) = filter.source {
                if &ev.source != s {
                    continue;
                }
            }
            if let Some(ref c) = filter.capability {
                if &ev.capability != c {
                    continue;
                }
            }
            if let Some(lvl) = filter.level {
                if ev.level != lvl {
                    continue;
                }
            }
            if let Some(ref corr) = filter.correlation_id {
                if &ev.correlation_id != corr {
                    continue;
                }
            }
            if let Some(ref tid) = filter.task_id {
                if ev.task_id.as_deref() != Some(tid.as_str()) {
                    continue;
                }
            }
            if let Some(since) = filter.since_ms {
                if ev.timestamp_ms < since {
                    continue;
                }
            }
            if let Some(until) = filter.until_ms {
                if ev.timestamp_ms > until {
                    continue;
                }
            }
            results.push(ev.clone());
        }
        Ok(results)
    }

    fn prune_pending_exports(&mut self, now_ms: u64) {
        let mut expired = Vec::new();
        for (tok, pending) in &self.pending_exports {
            if now_ms.saturating_sub(pending.created_at_ms) > PENDING_EXPORT_TTL_MS {
                expired.push(tok.clone());
            }
        }
        for tok in expired {
            self.pending_exports.remove(&tok);
        }
        self.pending_export_order
            .retain(|t| self.pending_exports.contains_key(t));
        while self.pending_exports.len() >= MAX_PENDING_EXPORTS {
            if let Some(oldest) = self.pending_export_order.pop_front() {
                self.pending_exports.remove(&oldest);
            } else {
                break;
            }
        }
    }

    /// Step 1 of controlled export: inspect exact scope and obtain a bound
    /// `preview_token`. Legacy unreviewed free-text lines are excluded by default
    /// and counted scoped to the caller's visibility & filter.
    pub fn preview_export(
        &mut self,
        caller: &CallerContext,
        filter: &QueryFilter,
    ) -> Result<ExportPreview, SyslogError> {
        self.authorize(caller, SyslogPermission::Export, "preview_export")?;
        let now_ms = self.host_now_ms();
        self.prune_pending_exports(now_ms);

        let events = self.query(caller, filter)?;
        let cross_app = self
            .auth
            .is_allowed(&caller.app_id, SyslogPermission::ReadCrossApp);
        let legacy_excluded_count = self
            .legacy_entries
            .iter()
            .filter(|e| {
                if !cross_app && e.source != caller.app_id {
                    return false;
                }
                if let Some(ref s) = filter.source {
                    if &e.source != s {
                        return false;
                    }
                }
                if let Some(lvl) = filter.level {
                    if e.level != lvl {
                        return false;
                    }
                }
                if let Some(since) = filter.since_ms {
                    if e.timestamp_ms < since {
                        return false;
                    }
                }
                if let Some(until) = filter.until_ms {
                    if e.timestamp_ms > until {
                        return false;
                    }
                }
                true
            })
            .count();

        let sources: BTreeSet<String> = events.iter().map(|e| e.source.clone()).collect();
        let capabilities: BTreeSet<String> = events.iter().map(|e| e.capability.clone()).collect();
        let earliest_ms = events.iter().map(|e| e.timestamp_ms).min();
        let latest_ms = events.iter().map(|e| e.timestamp_ms).max();

        let tok_id = self.next_token.fetch_add(1, Ordering::SeqCst);
        let token = format!("exp-prev-{tok_id:06}");
        self.pending_exports.insert(
            token.clone(),
            PendingExport {
                caller_app: caller.app_id.clone(),
                created_at_ms: now_ms,
                snapshot_events: events.clone(),
                legacy_excluded_count,
            },
        );
        self.pending_export_order.push_back(token.clone());

        Ok(ExportPreview {
            preview_token: token,
            event_count: events.len(),
            legacy_excluded_count,
            sources: sources.into_iter().collect(),
            capabilities: capabilities.into_iter().collect(),
            earliest_ms,
            latest_ms,
            contains_legacy_free_text: false,
        })
    }

    /// Step 2 of controlled export: consumes a bound `preview_token` issued to
    /// the same caller and writes structured NDJSON to `dest_path`.
    /// Token is consumed ONLY after write succeeds (preventing replay while
    /// preserving retry on transient I/O errors).
    pub fn commit_export(
        &mut self,
        caller: &CallerContext,
        preview_token: &str,
        dest_path: &Path,
    ) -> Result<ExportReceipt, SyslogError> {
        self.authorize(caller, SyslogPermission::Export, "commit_export")?;
        if dest_path
            .components()
            .any(|c| matches!(c, Component::ParentDir))
            || dest_path.file_name().is_none()
        {
            return Err(SyslogError::InvalidArgument {
                detail: "export path contains parent traversal or missing filename".to_string(),
            });
        }
        let now_ms = self.host_now_ms();
        let (exported_event_count, legacy_excluded_count, payload) = {
            let Some(pending) = self.pending_exports.get(preview_token) else {
                return Err(SyslogError::PreviewRequired {
                    detail: "unknown or already consumed export preview token".to_string(),
                });
            };
            if now_ms.saturating_sub(pending.created_at_ms) > PENDING_EXPORT_TTL_MS {
                self.pending_exports.remove(preview_token);
                return Err(SyslogError::PreviewRequired {
                    detail: "export preview token expired".to_string(),
                });
            }
            if pending.caller_app != caller.app_id {
                return Err(SyslogError::PermissionDenied {
                    caller: caller.app_id.clone(),
                    operation: "commit_export".to_string(),
                    reason: "preview_token_caller_mismatch".to_string(),
                });
            }
            let mut buf = String::new();
            for ev in &pending.snapshot_events {
                let line = serde_json::to_string(ev).map_err(|e| SyslogError::IoError {
                    detail: format!("serialize event failed: {e}"),
                })?;
                buf.push_str(&line);
                buf.push('\n');
            }
            (
                pending.snapshot_events.len(),
                pending.legacy_excluded_count,
                buf,
            )
        };

        if let Some(parent) = dest_path.parent() {
            if !parent.as_os_str().is_empty() && !parent.is_dir() {
                return Err(SyslogError::IoError {
                    detail: "export destination parent directory does not exist".to_string(),
                });
            }
        }
        std::fs::write(dest_path, payload.as_bytes()).map_err(|e| SyslogError::IoError {
            detail: format!("failed to write export file: {e}"),
        })?;

        // Consume token only after write succeeded
        self.pending_exports.remove(preview_token);
        self.pending_export_order.retain(|t| t != preview_token);

        let sha256 = sha256_hex(payload.as_bytes());
        Ok(ExportReceipt {
            preview_token: preview_token.to_string(),
            dest_path: dest_path.to_path_buf(),
            exported_event_count,
            legacy_excluded_count,
            sha256,
        })
    }

    // -----------------------------------------------------------------------
    // User-Scoped Opt-in Bounded Local Rotation (Default OFF)
    // -----------------------------------------------------------------------

    pub fn configure_rotation(
        &mut self,
        caller: &CallerContext,
        policy: RotationPolicy,
    ) -> Result<(), SyslogError> {
        self.authorize(
            caller,
            SyslogPermission::ManageRetention,
            "configure_rotation",
        )?;
        if policy.enabled {
            let Some(ref dir) = policy.root_dir else {
                return Err(SyslogError::InvalidArgument {
                    detail: "rotation enabled requires root_dir".to_string(),
                });
            };
            if dir.components().any(|c| matches!(c, Component::ParentDir)) {
                return Err(SyslogError::InvalidArgument {
                    detail: "rotation root_dir contains parent traversal".to_string(),
                });
            }
            if policy.max_segment_bytes == 0 || policy.max_total_bytes < policy.max_segment_bytes {
                return Err(SyslogError::InvalidArgument {
                    detail: "invalid rotation byte bounds".to_string(),
                });
            }
            std::fs::create_dir_all(dir).map_err(|e| SyslogError::IoError {
                detail: format!("failed to prepare rotation dir: {e}"),
            })?;

            // P1-3: Scan pre-existing segments so restarts resume monotonic segment numbering
            let mut max_idx = 0u64;
            let now_ms = self.host_now_ms();
            if let Ok(entries) = std::fs::read_dir(dir) {
                for ent in entries.flatten() {
                    let p = ent.path();
                    let Some(idx) = p
                        .file_name()
                        .and_then(|n| n.to_str())
                        .and_then(parse_segment_index)
                    else {
                        continue;
                    };
                    if idx > max_idx {
                        max_idx = idx;
                    }
                    let mtime_ms = std::fs::metadata(&p)
                        .ok()
                        .and_then(|m| m.modified().ok())
                        .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                        .map(|d| d.as_millis() as u64)
                        .unwrap_or(now_ms);
                    self.segment_timestamps.entry(idx).or_insert(mtime_ms);
                }
            }
            self.active_segment_idx = max_idx.max(1);
        }
        self.rotation = policy;
        Ok(())
    }

    pub fn clear_persisted_logs(&mut self, caller: &CallerContext) -> Result<usize, SyslogError> {
        self.authorize(
            caller,
            SyslogPermission::ManageRetention,
            "clear_persisted_logs",
        )?;
        let Some(ref dir) = self.rotation.root_dir else {
            return Ok(0);
        };
        if !dir.is_dir() {
            return Ok(0);
        }
        let mut removed = 0usize;
        let entries = std::fs::read_dir(dir).map_err(|e| SyslogError::IoError {
            detail: format!("read rotation dir failed: {e}"),
        })?;
        for ent in entries.flatten() {
            let p = ent.path();
            if p.is_file()
                && p.file_name()
                    .and_then(|n| n.to_str())
                    .and_then(parse_segment_index)
                    .is_some()
                && std::fs::remove_file(&p).is_ok()
            {
                removed += 1;
            }
        }
        self.active_segment_idx = 1;
        self.segment_timestamps.clear();
        Ok(removed)
    }

    fn append_rotated_event(&mut self, ev: &SyslogEvent, host_ts_ms: u64) -> Result<(), String> {
        let dir = self
            .rotation
            .root_dir
            .clone()
            .ok_or_else(|| "missing rotation dir".to_string())?;
        if !dir.is_dir() {
            return Err("rotation dir unavailable".to_string());
        }
        let mut line = serde_json::to_string(ev).map_err(|e| format!("serialize: {e}"))?;
        line.push('\n');

        let mut seg_path = dir.join(format!("syslog-seg-{:06}.ndjson", self.active_segment_idx));
        let cur_len = std::fs::metadata(&seg_path)
            .map(|m| m.len() as usize)
            .unwrap_or(0);
        if cur_len > 0 && cur_len + line.len() > self.rotation.max_segment_bytes {
            self.active_segment_idx += 1;
            seg_path = dir.join(format!("syslog-seg-{:06}.ndjson", self.active_segment_idx));
        }

        use std::io::Write;
        let mut f = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(&seg_path)
            .map_err(|e| format!("open segment: {e}"))?;
        f.write_all(line.as_bytes())
            .map_err(|e| format!("write segment: {e}"))?;
        self.segment_timestamps
            .insert(self.active_segment_idx, host_ts_ms);

        self.prune_rotated_segments(&dir, host_ts_ms);
        Ok(())
    }

    fn prune_rotated_segments(&mut self, dir: &Path, host_now_ms: u64) {
        let Ok(entries) = std::fs::read_dir(dir) else {
            return;
        };
        let mut segs: Vec<(u64, PathBuf, usize, u64)> = Vec::new();
        for ent in entries.flatten() {
            let p = ent.path();
            let Some(idx) = p
                .file_name()
                .and_then(|n| n.to_str())
                .and_then(parse_segment_index)
            else {
                continue;
            };
            if let Ok(meta) = std::fs::metadata(&p) {
                let ts = self.segment_timestamps.get(&idx).copied().unwrap_or_else(|| {
                    meta.modified()
                        .ok()
                        .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                        .map(|d| d.as_millis() as u64)
                        .unwrap_or(host_now_ms)
                });
                segs.push((idx, p, meta.len() as usize, ts));
            }
        }
        // P1-3: Sort strictly by numeric segment index
        segs.sort_by_key(|s| s.0);

        // 1. TTL eviction using host clock (never deletes active_segment_idx)
        if self.rotation.max_age_ms > 0 {
            let mut kept = Vec::new();
            for item in segs {
                if item.0 != self.active_segment_idx
                    && host_now_ms.saturating_sub(item.3) > self.rotation.max_age_ms
                {
                    let _ = std::fs::remove_file(&item.1);
                    self.segment_timestamps.remove(&item.0);
                } else {
                    kept.push(item);
                }
            }
            segs = kept;
        }

        // 2. Total byte cap eviction (oldest first; preserves active_segment_idx)
        let mut total_bytes: usize = segs.iter().map(|s| s.2).sum();
        for item in &segs {
            if total_bytes <= self.rotation.max_total_bytes {
                break;
            }
            if item.0 == self.active_segment_idx {
                continue;
            }
            if std::fs::remove_file(&item.1).is_ok() {
                total_bytes = total_bytes.saturating_sub(item.2);
                self.segment_timestamps.remove(&item.0);
            }
        }
    }
}

// ---------------------------------------------------------------------------
// CLI Harnesses: `--acs-syslog-verify` & `--acs-p0-joint-verify` (§8.4)
// ---------------------------------------------------------------------------

fn parse_work_dir(args: &[String], flag: &str) -> Result<PathBuf, String> {
    let mut i = 0;
    while i < args.len() {
        if args[i] == "--work-dir" && i + 1 < args.len() {
            return Ok(PathBuf::from(&args[i + 1]));
        }
        i += 1;
    }
    Err(format!("{flag} requires --work-dir <path>"))
}

pub fn run_syslog_verify_cli(args: &[String]) -> Result<(), String> {
    let root = parse_work_dir(args, "--acs-syslog-verify")?;
    let rot_dir = root.join("rotation");
    let export_dir = root.join("exports");
    std::fs::create_dir_all(&export_dir).map_err(|e| format!("mkdir exports: {e}"))?;

    let mut svc = SyslogService::new("user-a", "sess-1", 10);
    svc.set_rate_limit(RateLimitPolicy {
        window_ms: 1_000,
        max_events_per_source: 5,
    });
    svc.set_host_clock_ms(Some(10_000));

    let notes = CallerContext::standard("user-a", "sess-1", "auto-notes");
    let paint = CallerContext::standard("user-a", "sess-1", "auto-paint");
    let viewer = CallerContext::standard("user-a", "sess-1", "auto-syslog");
    let exporter = CallerContext::standard("user-a", "sess-1", "auto-syslog-export");

    // V-01: Host-attested write + allowlist sanitization of path/credential/URL query
    let o_clean = svc.write_event(
        &notes,
        StructuredEventInput {
            timestamp_ms: None,
            level: LogLevel::Info,
            capability: "notes".into(),
            op: "save_attachment".into(),
            result_code: "ok".into(),
            duration_ms: 3,
            correlation_id: "shot-000010".into(),
            task_id: Some("task-01".into()),
        },
    );
    let o_dirty = svc.write_event(
        &paint,
        StructuredEventInput {
            timestamp_ms: None,
            level: LogLevel::Warn,
            capability: "paint".into(),
            op: "/home/zpm/secret/file.png?token=abc".into(),
            result_code: "token:SUPER_SECRET_CREDENTIAL".into(),
            duration_ms: 1,
            correlation_id: "corr-clean-1".into(),
            task_id: None,
        },
    );
    svc.record_legacy_free_text(&notes, LogLevel::Warn, "LEGACY_FREE_TEXT_SECRET_BODY_42");

    // V-02: High-frequency flood triggers rate limit + non-blocking drop accounting
    let mut flood_dropped = 0usize;
    for idx in 0..8u64 {
        svc.set_host_clock_ms(Some(10_010 + idx));
        let res = svc.write_event(
            &notes,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Info,
                capability: "notes".into(),
                op: "spam_ping".into(),
                result_code: "ok".into(),
                duration_ms: 0,
                correlation_id: format!("spam-{idx}"),
                task_id: None,
            },
        );
        if res.dropped_rate_limit {
            flood_dropped += 1;
        }
    }

    // V-03: Principal isolation
    let cross_read_err = svc
        .query(
            &notes,
            &QueryFilter {
                source: Some("auto-paint".into()),
                ..Default::default()
            },
        )
        .unwrap_err();
    let viewer_all = svc
        .query(&viewer, &QueryFilter::default())
        .map_err(|e| e.to_string())?;

    // V-04: Controlled export (unauthorized denied, unpreviewed denied, preview->commit succeeds)
    let export_path = export_dir.join("syslog-export.ndjson");
    let unauth_export_err = svc
        .preview_export(&notes, &QueryFilter::default())
        .unwrap_err();
    let no_preview_err = svc
        .commit_export(&exporter, "invalid-token", &export_path)
        .unwrap_err();
    let preview = svc
        .preview_export(&exporter, &QueryFilter::default())
        .map_err(|e| e.to_string())?;
    let receipt = svc
        .commit_export(&exporter, &preview.preview_token, &export_path)
        .map_err(|e| e.to_string())?;
    let exported_text = std::fs::read_to_string(&export_path).map_err(|e| e.to_string())?;
    let export_leaks = exported_text.contains("SUPER_SECRET_CREDENTIAL")
        || exported_text.contains("LEGACY_FREE_TEXT_SECRET_BODY_42")
        || exported_text.contains("/home/zpm/secret/file.png");

    // V-05: Opt-in user-scoped bounded rotation + clear
    let default_rot_enabled = svc.stats().rotation_enabled;
    svc.configure_rotation(
        &exporter,
        RotationPolicy {
            enabled: true,
            root_dir: Some(rot_dir.clone()),
            max_segment_bytes: 256,
            max_total_bytes: 600,
            max_age_ms: 60_000,
        },
    )
    .map_err(|e| e.to_string())?;
    for idx in 0..5u64 {
        svc.set_host_clock_ms(Some(20_000 + idx * 1_500));
        svc.write_event(
            &paint,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Info,
                capability: "paint".into(),
                op: "rotate_check".into(),
                result_code: "ok".into(),
                duration_ms: 2,
                correlation_id: format!("rot-{idx}"),
                task_id: None,
            },
        );
    }
    let seg_count_before_clear = std::fs::read_dir(&rot_dir)
        .map(|it| it.count())
        .unwrap_or(0);
    let cleared = svc
        .clear_persisted_logs(&exporter)
        .map_err(|e| e.to_string())?;
    let seg_count_after_clear = std::fs::read_dir(&rot_dir)
        .map(|it| it.count())
        .unwrap_or(99);

    let report = serde_json::json!({
        "contract": ACS_SYSLOG_CONTRACT,
        "v01_allowlist": {
            "clean_accepted": o_clean.accepted,
            "dirty_sanitized": o_dirty.field_sanitized,
            "autoui_ring_non_empty": auto_ui_runtime::ui::syslog::len() > 0,
        },
        "v02_rate_limit_and_non_blocking": {
            "flood_dropped": flood_dropped,
            "rate_dropped_total": svc.stats().rate_dropped_total,
        },
        "v03_principal_isolation": {
            "cross_read_error": cross_read_err.result_code(),
            "viewer_count": viewer_all.len(),
        },
        "v04_export_preview_and_privacy": {
            "unauth_export_error": unauth_export_err.result_code(),
            "no_preview_error": no_preview_err.result_code(),
            "legacy_excluded_count": preview.legacy_excluded_count,
            "exported_count": receipt.exported_event_count,
            "export_leaks": export_leaks,
        },
        "v05_rotation": {
            "default_rotation_enabled": default_rot_enabled,
            "seg_count_before_clear": seg_count_before_clear,
            "cleared_segments": cleared,
            "seg_count_after_clear": seg_count_after_clear,
        },
    });
    println!("{}", serde_json::to_string_pretty(&report).unwrap());
    Ok(())
}

/// Design 11 §8.4 Joint Acceptance Runner (`ui-desktop --acs-p0-joint-verify`).
/// Exercises ACS-12 (clipboard) + ACS-13 (screenshot) + ACS-14 (syslog) together
/// with APE plugins disabled (`ape_plugins_enabled = false`).
pub fn run_p0_joint_verify_cli(args: &[String]) -> Result<(), String> {
    let root = parse_work_dir(args, "--acs-p0-joint-verify")?;
    let shot_tmp = root.join("shot-tmp");
    let clip_tmp = root.join("clip-staging");
    let notes_att = root.join("notes-att");
    let paint_att = root.join("paint-att");
    let export_dir = root.join("exports");
    for d in [&notes_att, &paint_att, &export_dir] {
        std::fs::create_dir_all(d).map_err(|e| format!("mkdir: {e}"))?;
    }

    let ape_plugins_enabled = false;
    let clip_backend = Arc::new(MemoryClipboardBackend::new());
    let mut clipboard = ClipboardService::new("user-a", "sess-1", clip_tmp, clip_backend)
        .map_err(|e| e.to_string())?;
    let mut screenshot =
        ScreenshotService::new("user-a", "sess-1", shot_tmp.clone()).map_err(|e| e.to_string())?;
    let mut syslog = SyslogService::new("user-a", "sess-1", 24);
    syslog.set_rate_limit(RateLimitPolicy {
        window_ms: 1_000,
        max_events_per_source: 20,
    });
    syslog.set_host_clock_ms(Some(50_000));

    let shell = CallerContext::standard("user-a", "sess-1", "os-shell");
    let notes = CallerContext::standard("user-a", "sess-1", "auto-notes");
    let paint = CallerContext::standard("user-a", "sess-1", "auto-paint");
    let panel = CallerContext::standard("user-a", "sess-1", "acs-clipboard-panel");
    let exporter = CallerContext::standard("user-a", "sess-1", "auto-syslog-export");

    // Build dual-DPI high-contrast test displays with border + test marker
    let left_desc = DisplayDescriptor {
        id: "disp-left-100".into(),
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
            let c = if x == 0 || y == 0 || x == 19 || y == 19 {
                [230, 20, 20, 255]
            } else {
                [20, 110, 230, 255]
            };
            left_rgba[idx..idx + 4].copy_from_slice(&c);
        }
    }
    let right_desc = DisplayDescriptor {
        id: "disp-right-200".into(),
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
            let c = if (8..16).contains(&x) && (8..16).contains(&y) {
                [255, 0, 255, 255] // secret marker to redact
            } else {
                [240, 190, 30, 255]
            };
            right_rgba[idx..idx + 4].copy_from_slice(&c);
        }
    }
    let mut cap_backend = SyntheticCaptureBackend::new(vec![
        DisplaySurface::new(left_desc, left_rgba).map_err(|e| e.to_string())?,
        DisplaySurface::new(right_desc, right_rgba).map_err(|e| e.to_string())?,
    ]);
    cap_backend.add_window(WindowTarget {
        window_id: "win-drm".into(),
        logical_rect: LogicalRect {
            x: 0,
            y: 0,
            width: 10,
            height: 10,
        },
        capture_allowed: false,
        denied_reason: Some("drm_protected".into()),
    });

    // 1. Positive §8.4 flow: mixed-DPI region crop -> redact -> copy (ACS-12) -> Notes & Paint -> clear -> reopen Notes
    let rect = LogicalRect {
        x: -10,
        y: 0,
        width: 20,
        height: 10,
    };
    let prev = screenshot
        .capture_to_preview(
            &shell,
            &cap_backend,
            CaptureRequest {
                trigger: CaptureTrigger::Shortcut,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::Region(rect),
                expected_topology_epoch: 1,
                previous_focused_window: Some("win-notes".into()),
            },
        )
        .map_err(|e| e.to_string())?;
    let fill = [12u8, 12, 12, 255];
    screenshot
        .apply_preview_edit(
            &shell,
            &prev.preview_id,
            EditOp::Redact {
                x: 28,
                y: 8,
                width: 8,
                height: 8,
                fill_color: fill,
            },
        )
        .map_err(|e| e.to_string())?;
    let copy_rcpt = screenshot
        .deliver_copy_to_clipboard(&shell, &prev.preview_id, &mut clipboard)
        .map_err(|e| e.to_string())?;
    let notes_taken = clipboard
        .takeover_image_attachment(&notes, copy_rcpt.clipboard_revision, &notes_att)
        .map_err(|e| e.to_string())?;
    let paint_taken = clipboard
        .takeover_image_attachment(&paint, copy_rcpt.clipboard_revision, &paint_att)
        .map_err(|e| e.to_string())?;
    // Verify clipboard paste uses a fresh correlation_id distinct from screenshot correlation_id (Design 11 §8.3)
    let clip_paste_corr = clipboard
        .audit_events()
        .into_iter()
        .find(|e| e.op == "takeover_image_attachment" && e.source_app == "auto-notes")
        .map(|e| e.correlation_id)
        .unwrap_or_default();
    let clipboard_paste_starts_new_corr =
        !clip_paste_corr.is_empty() && clip_paste_corr != prev.correlation_id;

    clipboard.clear(&panel).map_err(|e| e.to_string())?;
    let reopened = std::fs::read(&notes_taken.attachment_path).map_err(|e| e.to_string())?;
    let decoded = decode_flattened_rgba_png(&reopened)?;
    let pixel_orientation_ok = decoded.width == 40
        && decoded.height == 20
        && decoded.rgba[0..4] == [230, 20, 20, 255]
        && decoded.chunk_types == vec!["IHDR", "IDAT", "IEND"];
    let mut redaction_ok = true;
    for py in 8..16usize {
        for px in 28..36usize {
            let idx = (py * 40 + px) * 4;
            if decoded.rgba[idx..idx + 4] != fill {
                redaction_ok = false;
            }
        }
    }

    // 2. Negative scenarios in §8.4:
    let seed = clipboard
        .write_entry(
            &notes,
            ClipboardWriteRequest {
                text: Some("CANARY_JOINT_CLIP_TEXT_777".into()),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    let p_cancel = screenshot
        .capture_to_preview(
            &shell,
            &cap_backend,
            CaptureRequest {
                trigger: CaptureTrigger::Shortcut,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::Region(rect),
                expected_topology_epoch: 1,
                previous_focused_window: Some("win-paint".into()),
            },
        )
        .map_err(|e| e.to_string())?;
    let _ = screenshot
        .cancel(&shell, &p_cancel.preview_id)
        .map_err(|e| e.to_string())?;
    let cancel_preserved_clip = clipboard.inspect_preview(&notes).unwrap().revision == seed.revision;

    let denied_err = screenshot
        .capture_to_preview(
            &shell,
            &cap_backend,
            CaptureRequest {
                trigger: CaptureTrigger::Shortcut,
                domain: CaptureDomain::SystemScreen,
                target: CaptureTarget::Window {
                    window_id: "win-drm".into(),
                },
                expected_topology_epoch: 1,
                previous_focused_window: None,
            },
        )
        .unwrap_err();

    let _switched = clipboard
        .write_entry(
            &paint,
            ClipboardWriteRequest {
                text: Some("CANARY_JOINT_SWITCHED_888".into()),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    let stale_err = clipboard
        .paste_as_plain_text(&notes, Some(seed.revision))
        .unwrap_err();

    let p_fail = screenshot
        .capture_to_preview(
            &shell,
            &cap_backend,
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
        .map_err(|e| e.to_string())?;
    let target_exit_err = screenshot
        .deliver_send_to_notes(
            &shell,
            &p_fail.preview_id,
            &notes_att,
            &root.join("notes-fail.json"),
            "CANARY_JOINT_NOTE_TITLE_999",
            false,
        )
        .unwrap_err();
    let disk_fail_err = screenshot
        .deliver_save_as(
            &shell,
            &p_fail.preview_id,
            &root.join("nonexistent-dir").join("out.png"),
        )
        .unwrap_err();
    let _ = screenshot.cancel(&shell, &p_fail.preview_id);

    // 3. Host-authorized ingestion of ACS-12 and ACS-13 audit events into ACS-14
    for ev in screenshot.audit_events() {
        syslog.ingest_screenshot_audit(&shell, &ev);
    }
    for ev in clipboard.audit_events() {
        syslog.ingest_clipboard_audit(&shell, &ev);
    }
    syslog
        .link_participant_correlation(&shell, "auto-notes", &p_fail.correlation_id)
        .map_err(|e| e.to_string())?;
    let fail_trace = syslog
        .query(
            &notes,
            &QueryFilter {
                correlation_id: Some(p_fail.correlation_id.clone()),
                ..Default::default()
            },
        )
        .map_err(|e| e.to_string())?;
    let fail_step_located = fail_trace
        .iter()
        .any(|e| e.op == "deliver_notes" && e.result_code == "delivery_failed")
        && fail_trace
            .iter()
            .any(|e| e.op == "deliver_save_as" && e.result_code == "delivery_failed");

    // (e) Fill syslog ring past capacity (eviction) AND trigger rate limit -> verify both business & syslog stay operational!
    let spammer = CallerContext::standard("user-a", "sess-1", "noisy-app");
    for idx in 0..35u64 {
        syslog.set_host_clock_ms(Some(51_000 + idx));
        syslog.write_event(
            &spammer,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Info,
                capability: "host".into(),
                op: "flood".into(),
                result_code: "ok".into(),
                duration_ms: 0,
                correlation_id: format!("flood-{idx}"),
                task_id: None,
            },
        );
    }
    // Advance host clock past window and confirm post-full syslog write + clipboard op both succeed
    syslog.set_host_clock_ms(Some(55_000));
    let post_full_syslog_ok = syslog
        .write_event(
            &notes,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Info,
                capability: "notes".into(),
                op: "post_full_health".into(),
                result_code: "ok".into(),
                duration_ms: 1,
                correlation_id: "post-full-01".into(),
                task_id: None,
            },
        )
        .accepted;
    let post_full_copy_ok = clipboard
        .write_entry(
            &notes,
            ClipboardWriteRequest {
                text: Some("STILL_WORKS_AFTER_LOG_FULL".into()),
                ..Default::default()
            },
        )
        .is_ok();

    // 4. Preview & commit export -> verify ZERO canaries, paths, or content hashes leaked!
    let export_path = export_dir.join("p0-joint-syslog.ndjson");
    let preview = syslog
        .preview_export(&exporter, &QueryFilter::default())
        .map_err(|e| e.to_string())?;
    let export_rcpt = syslog
        .commit_export(&exporter, &preview.preview_token, &export_path)
        .map_err(|e| e.to_string())?;
    let exported = std::fs::read_to_string(&export_path).map_err(|e| e.to_string())?;
    let any_canary_leaked = exported.contains("CANARY_JOINT_CLIP_TEXT_777")
        || exported.contains("CANARY_JOINT_SWITCHED_888")
        || exported.contains("CANARY_JOINT_NOTE_TITLE_999")
        || exported.contains("STILL_WORKS_AFTER_LOG_FULL")
        || exported.contains("notes-fail.json")
        || exported.contains(&copy_rcpt.sha256)
        || exported.contains(&root.display().to_string());

    let report = serde_json::json!({
        "contract": "acs.p0-joint/1",
        "ape_plugins_enabled": ape_plugins_enabled,
        "positive_flow": {
            "pixel_orientation_ok": pixel_orientation_ok,
            "redaction_ok": redaction_ok,
            "notes_paint_sha_match": notes_taken.sha256 == paint_taken.sha256 && notes_taken.sha256 == copy_rcpt.sha256,
            "reopened_notes_after_clear_ok": sha256_hex(&reopened) == copy_rcpt.sha256,
            "clipboard_paste_starts_new_corr": clipboard_paste_starts_new_corr,
        },
        "negative_flow": {
            "cancel_preserved_clip": cancel_preserved_clip,
            "capture_denied_code": denied_err.result_code(),
            "stale_revision_code": stale_err.result_code(),
            "target_exit_code": target_exit_err.result_code(),
            "disk_fail_code": disk_fail_err.result_code(),
            "fail_step_located": fail_step_located,
            "syslog_ring_evicted": syslog.stats().ring_evicted_count,
            "syslog_rate_dropped": syslog.stats().rate_dropped_total,
            "post_full_syslog_ok": post_full_syslog_ok,
            "post_full_copy_ok": post_full_copy_ok,
        },
        "privacy_export": {
            "exported_event_count": export_rcpt.exported_event_count,
            "any_canary_leaked": any_canary_leaked,
            "copy_sha256_for_check": copy_rcpt.sha256,
        },
    });
    println!("{}", serde_json::to_string_pretty(&report).unwrap());
    Ok(())
}

// ---------------------------------------------------------------------------
// Unit Tests (V-01 .. V-06)
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;

    fn temp_dir(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!(
            "autoos-acs14-{name}-{}-{}",
            std::process::id(),
            now_epoch_ms()
        ));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn v01_allowlist_host_attestation_and_privacy_redaction() {
        let mut svc = SyslogService::new("u1", "s1", 64);
        svc.set_host_clock_ms(Some(1_000));
        let notes = CallerContext::standard("u1", "s1", "auto-notes");
        let viewer = CallerContext::standard("u1", "s1", "auto-syslog");

        let ok = svc.write_event(
            &notes,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Info,
                capability: "clipboard".into(),
                op: "write_entry".into(),
                result_code: "ok".into(),
                duration_ms: 2,
                correlation_id: "clip-000001".into(),
                task_id: None,
            },
        );
        assert!(ok.accepted && !ok.field_sanitized);

        // Attempt to inject full path, query URL, colon token, and bearer credential -> sanitized!
        let dirty = svc.write_event(
            &notes,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Error,
                capability: "notes".into(),
                op: "/etc/passwd".into(),
                result_code: "api_key:sk-live-999".into(),
                duration_ms: 5,
                correlation_id: "token_xyz_secret".into(),
                task_id: Some("C:\\Users\\alice\\secret.txt".into()),
            },
        );
        assert!(dirty.accepted && dirty.field_sanitized);

        let all = svc.query(&viewer, &QueryFilter::default()).unwrap();
        assert_eq!(all.len(), 2);
        let dump = serde_json::to_string(&all).unwrap();
        assert!(!dump.contains("/etc/passwd"));
        assert!(!dump.contains("sk-live-999"));
        assert!(!dump.contains("token_xyz"));
        assert!(!dump.contains("alice"));
    }

    #[test]
    fn v02_rate_limit_ring_eviction_and_non_blocking_disk_failure() {
        let mut svc = SyslogService::new("u1", "s1", 3);
        svc.set_rate_limit(RateLimitPolicy {
            window_ms: 1_000,
            max_events_per_source: 4,
        });
        let app = CallerContext::standard("u1", "s1", "spam-app");

        // P1-2: Caller attempting to step input.timestamp_ms forward CANNOT bypass host-clock rate limit!
        let mut accepted = 0;
        let mut dropped = 0;
        let mut evicted = 0;
        for i in 0..7u64 {
            svc.set_host_clock_ms(Some(2_000 + i));
            let res = svc.write_event(
                &app,
                StructuredEventInput {
                    timestamp_ms: Some(100_000 * (i + 1)),
                    level: LogLevel::Info,
                    capability: "host".into(),
                    op: "tick".into(),
                    result_code: "ok".into(),
                    duration_ms: 0,
                    correlation_id: format!("c-{i}"),
                    task_id: None,
                },
            );
            if res.accepted {
                accepted += 1;
            }
            if res.dropped_rate_limit {
                dropped += 1;
            }
            if res.evicted_ring_full {
                evicted += 1;
            }
        }
        assert_eq!(accepted, 4);
        assert_eq!(dropped, 3);
        assert_eq!(evicted, 1);
        assert_eq!(svc.stats().ring_len, 3);
        assert_eq!(svc.stats().rate_dropped_total, 3);

        // Next host window allows writes again
        svc.set_host_clock_ms(Some(4_000));
        let next = svc.write_event(
            &app,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Warn,
                capability: "host".into(),
                op: "after_window".into(),
                result_code: "ok".into(),
                duration_ms: 1,
                correlation_id: "c-next".into(),
                task_id: None,
            },
        );
        assert!(next.accepted);
    }

    #[test]
    fn v03_v04_principal_isolation_export_preview_and_legacy_exclusion() {
        let root = temp_dir("v03v04");
        let mut svc = SyslogService::new("u1", "s1", 32);
        svc.set_host_clock_ms(Some(1_000));
        let notes = CallerContext::standard("u1", "s1", "auto-notes");
        let paint = CallerContext::standard("u1", "s1", "auto-paint");
        let other_sess = CallerContext::standard("u2", "s2", "auto-syslog");
        let exporter = CallerContext::standard("u1", "s1", "auto-syslog-export");

        svc.write_event(
            &notes,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Error,
                capability: "notes".into(),
                op: "receive_capture".into(),
                result_code: "delivery_failed".into(),
                duration_ms: 4,
                correlation_id: "shot-000099".into(),
                task_id: Some("t-1".into()),
            },
        );
        svc.write_event(
            &paint,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Info,
                capability: "paint".into(),
                op: "paste".into(),
                result_code: "ok".into(),
                duration_ms: 2,
                correlation_id: "clip-000011".into(),
                task_id: None,
            },
        );
        svc.record_legacy_free_text(&notes, LogLevel::Warn, "LEGACY_TEXT_NEVER_EXPORT");

        assert!(matches!(
            svc.query(
                &notes,
                &QueryFilter {
                    source: Some("auto-paint".into()),
                    ..Default::default()
                }
            ),
            Err(SyslogError::PermissionDenied { .. })
        ));
        assert!(matches!(
            svc.query(&other_sess, &QueryFilter::default()),
            Err(SyslogError::PermissionDenied { .. })
        ));

        let own = svc.query(&notes, &QueryFilter::default()).unwrap();
        assert_eq!(own.len(), 1);
        assert_eq!(own[0].source, "auto-notes");

        let dest = root.join("out.ndjson");
        assert!(matches!(
            svc.preview_export(&notes, &QueryFilter::default()),
            Err(SyslogError::PermissionDenied { .. })
        ));
        assert!(matches!(
            svc.commit_export(&exporter, "missing-token", &dest),
            Err(SyslogError::PreviewRequired { .. })
        ));
        let prev = svc
            .preview_export(&exporter, &QueryFilter::default())
            .unwrap();
        assert_eq!(prev.event_count, 2);
        assert_eq!(prev.legacy_excluded_count, 1);
        assert!(!prev.contains_legacy_free_text);
        assert!(matches!(
            svc.commit_export(
                &exporter,
                &prev.preview_token,
                &root.join("..").join("esc.ndjson")
            ),
            Err(SyslogError::InvalidArgument { .. })
        ));
        // P2-1: Transient I/O error does NOT burn token before write succeeds
        assert!(matches!(
            svc.commit_export(
                &exporter,
                &prev.preview_token,
                &root.join("no-such-dir").join("out.ndjson")
            ),
            Err(SyslogError::IoError { .. })
        ));
        let rcpt = svc
            .commit_export(&exporter, &prev.preview_token, &dest)
            .unwrap();
        assert_eq!(rcpt.exported_event_count, 2);
        let content = std::fs::read_to_string(&dest).unwrap();
        assert!(!content.contains("LEGACY_TEXT_NEVER_EXPORT"));

        // Reusing consumed token after successful export is rejected
        assert!(matches!(
            svc.commit_export(&exporter, &prev.preview_token, &dest),
            Err(SyslogError::PreviewRequired { .. })
        ));

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v05_opt_in_bounded_rotation_ttl_restart_and_clear() {
        let root = temp_dir("v05");
        let rot_dir = root.join("rot");
        let mut svc = SyslogService::new("u1", "s1", 64);
        svc.set_host_clock_ms(Some(10_000));
        let admin = CallerContext::standard("u1", "s1", "auto-os-config");
        let notes = CallerContext::standard("u1", "s1", "auto-notes");

        assert!(!svc.stats().rotation_enabled);
        assert!(matches!(
            svc.configure_rotation(
                &notes,
                RotationPolicy {
                    enabled: true,
                    root_dir: Some(rot_dir.clone()),
                    ..Default::default()
                }
            ),
            Err(SyslogError::PermissionDenied { .. })
        ));

        svc.configure_rotation(
            &admin,
            RotationPolicy {
                enabled: true,
                root_dir: Some(rot_dir.clone()),
                max_segment_bytes: 200,
                max_total_bytes: 1_000,
                max_age_ms: 5_000,
            },
        )
        .unwrap();
        // Write segment 1 at t=10_000 and segment 2 at t=11_000
        for i in 0..3u64 {
            svc.set_host_clock_ms(Some(10_000 + i * 500));
            svc.write_event(
                &notes,
                StructuredEventInput {
                    timestamp_ms: None,
                    level: LogLevel::Info,
                    capability: "notes".into(),
                    op: "persist".into(),
                    result_code: "ok".into(),
                    duration_ms: 1,
                    correlation_id: format!("r-{i}"),
                    task_id: None,
                },
            );
        }
        assert!(rot_dir.join("syslog-seg-000001.ndjson").is_file());

        // P1-2: Advance host clock past TTL (max_age_ms = 5_000) -> old segment 1 expires!
        svc.set_host_clock_ms(Some(25_000));
        svc.write_event(
            &notes,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Info,
                capability: "notes".into(),
                op: "trigger_ttl".into(),
                result_code: "ok".into(),
                duration_ms: 1,
                correlation_id: "r-ttl".into(),
                task_id: None,
            },
        );
        assert!(!rot_dir.join("syslog-seg-000001.ndjson").exists());

        // P1-3: Restarting SyslogService resumes numeric segment index without overwriting existing segments
        let mut restarted = SyslogService::new("u1", "s1", 64);
        restarted.set_host_clock_ms(Some(26_000));
        restarted
            .configure_rotation(
                &admin,
                RotationPolicy {
                    enabled: true,
                    root_dir: Some(rot_dir.clone()),
                    max_segment_bytes: 200,
                    max_total_bytes: 1_000,
                    max_age_ms: 60_000,
                },
            )
            .unwrap();
        assert!(restarted.active_segment_idx >= 2);

        // Removing rotation dir makes disk writes fail NON-BLOCKINGLY
        std::fs::remove_dir_all(&rot_dir).unwrap();
        let non_blocking = restarted.write_event(
            &notes,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Warn,
                capability: "notes".into(),
                op: "disk_gone".into(),
                result_code: "ok".into(),
                duration_ms: 1,
                correlation_id: "r-after-gone".into(),
                task_id: None,
            },
        );
        assert!(non_blocking.accepted);
        assert!(non_blocking.rotation_error.is_some());
        assert_eq!(restarted.stats().rotation_error_count, 1);

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn v06_review_hardening_host_ingest_correlation_spoof_and_legacy_rate_limit() {
        let mut svc = SyslogService::new("u1", "s1", 32);
        svc.set_host_clock_ms(Some(10_000));
        svc.set_rate_limit(RateLimitPolicy {
            window_ms: 1_000,
            max_events_per_source: 3,
        });

        let shell = CallerContext::standard("u1", "s1", "os-shell");
        let notes = CallerContext::standard("u1", "s1", "auto-notes");
        let paint = CallerContext::standard("u1", "s1", "auto-paint");
        let padded_spam = CallerContext::standard("u1", "s1", " auto-notes ");

        // P0-1: Regular app CANNOT call ingest_clipboard_audit or link_participant_correlation
        let fake_audit = ClipboardAuditEvent {
            timestamp_ms: 10_000,
            level: "info".into(),
            capability: "clipboard".into(),
            op: "write_entry".into(),
            result_code: "ok".into(),
            duration_ms: 1,
            correlation_id: "clip-spoof".into(),
            source_app: "auto-paint".into(),
            format_kinds: vec!["text".into()],
            revision: Some(1),
        };
        assert!(!svc.ingest_clipboard_audit(&notes, &fake_audit).accepted);
        assert!(matches!(
            svc.link_participant_correlation(&notes, "auto-notes", "shot-000001"),
            Err(SyslogError::PermissionDenied { .. })
        ));
        assert!(svc.ingest_clipboard_audit(&shell, &fake_audit).accepted);

        // P0-2: Self-writing another app's correlation_id or colliding on "corr-redacted"
        // NEVER grants cross-principal read visibility!
        svc.write_event(
            &paint,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Info,
                capability: "paint".into(),
                op: "private_op".into(),
                result_code: "ok".into(),
                duration_ms: 1,
                correlation_id: "shot-777".into(),
                task_id: None,
            },
        );
        svc.write_event(
            &paint,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Info,
                capability: "paint".into(),
                op: "bad_corr".into(),
                result_code: "ok".into(),
                duration_ms: 1,
                correlation_id: "has spaces / invalid".into(),
                task_id: None,
            },
        );
        // Notes tries to enroll itself onto "shot-777" and "corr-redacted"
        svc.write_event(
            &notes,
            StructuredEventInput {
                timestamp_ms: None,
                level: LogLevel::Info,
                capability: "notes".into(),
                op: "probe".into(),
                result_code: "ok".into(),
                duration_ms: 1,
                correlation_id: "shot-777".into(),
                task_id: None,
            },
        );
        let q_shot = svc
            .query(
                &notes,
                &QueryFilter {
                    correlation_id: Some("shot-777".into()),
                    ..Default::default()
                },
            )
            .unwrap();
        assert!(q_shot.iter().all(|e| e.source == "auto-notes"));
        assert!(matches!(
            svc.query(
                &notes,
                &QueryFilter {
                    correlation_id: Some("corr-redacted".into()),
                    ..Default::default()
                }
            ),
            Err(SyslogError::PermissionDenied { .. })
        ));
        assert!(matches!(
            svc.link_participant_correlation(&shell, "auto-notes", "corr-redacted"),
            Err(SyslogError::InvalidArgument { .. })
        ));

        // P1-1: Whitespace-padded app_id rejected (cannot bypass revocation)
        assert!(!svc
            .write_event(
                &padded_spam,
                StructuredEventInput {
                    timestamp_ms: None,
                    level: LogLevel::Info,
                    capability: "notes".into(),
                    op: "bypass".into(),
                    result_code: "ok".into(),
                    duration_ms: 0,
                    correlation_id: "c1".into(),
                    task_id: None,
                },
            )
            .accepted);

        // P2-3: Legacy free-text writes obey per-source rate limiting
        let noisy_legacy = CallerContext::standard("u1", "s1", "legacy-flood");
        assert!(svc.record_legacy_free_text(&noisy_legacy, LogLevel::Info, "1"));
        assert!(svc.record_legacy_free_text(&noisy_legacy, LogLevel::Info, "2"));
        assert!(svc.record_legacy_free_text(&noisy_legacy, LogLevel::Info, "3"));
        assert!(!svc.record_legacy_free_text(&noisy_legacy, LogLevel::Info, "4"));
        assert!(svc.stats().rate_dropped_total >= 1);
    }
}
