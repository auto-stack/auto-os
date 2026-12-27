//! PLAN-146 (ACS-07): Tasks, Notifications & Reminders Host Capability Service
//! (`acs.notifications/1`), unblocking PLAN-121 T-03/T-04 without touching Shell UI files.
//!
//! Covers:
//! 1. Host-verified notification ingestion (strict anti-spoof for System, TaskProvider,
//!    ReminderProvider, and App callers), per-principal scoped `event_id` & FIFO
//!    `cleared_watermark_ids`, per-principal unread watermark (opening panel does not clear
//!    unread), `9+` badge, filtered clear + monotonic `batch_id` undo (never deleting newer
//!    arrivals), strict zero-disk `no_persist` sources, per-principal count/age retention
//!    caps, and restart zero-replay of cleared events.
//! 2. Per-principal protected states (lock screen, screen share, fullscreen, global/workspace
//!    DND): non-mandatory banners suppressed, zero focus steal (`steals_focus == false`),
//!    lock/share body redaction, and strictly content-free audit log.
//! 3. Task center summaries keyed by `(principal, provider, task_id)`: `auto-get` and
//!    `auto-man` colliding local IDs isolated, monotonic `update_seq` rejecting out-of-order
//!    progress, irreversible terminal states emitting at most one bounded terminal notification
//!    per principal, return-to-origin route, and provider-authorized cancel (clearing
//!    notifications NEVER invokes provider cancel).
//! 4. Provider-owned reminders (`012-clock`, `016-calendar`, `013-todo`; Shell local timers
//!    rejected): strict version/deletion guards on `schedule_reminder`, UTC cross-timezone
//!    normalization, sleep-wakeup exactly-once catch-up (caller-scoped for providers),
//!    authorized snooze, version-monotonic reschedule invalidating old trigger time, and
//!    delete zero-false-fire.

use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::fmt;
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

pub const ACS_NOTIFICATIONS_CONTRACT: &str = "acs.notifications/1";
pub const ACS_NOTIFICATIONS_SCHEMA: u32 = 1;
pub const DEFAULT_UNDO_WINDOW_MS: u64 = 5_000;
pub const DEFAULT_MAX_RETAINED_COUNT: usize = 200;
pub const DEFAULT_MAX_RETENTION_AGE_MS: u64 = 7 * 24 * 3600 * 1000;
pub const MAX_PRINCIPALS: usize = 128;
pub const MAX_DND_WORKSPACES: usize = 256;
pub const MAX_NOTIFICATIONS: usize = 512;
pub const MAX_CLEARED_WATERMARKS: usize = 4096;
pub const MAX_UNDO_BATCHES: usize = 32;
pub const MAX_TASKS: usize = 512;
pub const MAX_REMINDERS: usize = 512;
pub const MAX_FIRED_RECEIPTS: usize = 1024;
pub const MAX_AUDIT_EVENTS: usize = 1024;
pub const MAX_TEXT_BYTES: usize = 4096;
pub const MAX_STATE_FILE_BYTES: usize = 8 * 1024 * 1024;

static TEMP_SEQ: AtomicU64 = AtomicU64::new(1);

const ALLOWED_CALLERS: &[&str] = &[
    "desktop-host",
    "shell-notifications",
    "auto-music",
    "auto-get",
    "auto-man",
    "012-clock",
    "016-calendar",
    "013-todo",
    "015-notes",
    "017-chat",
    "auto-launcher",
];

const ALLOWED_SHELL_CONTROL_CALLERS: &[&str] = &["desktop-host", "shell-notifications"];
const ALLOWED_TASK_PROVIDERS: &[&str] = &["auto-get", "auto-man"];
const ALLOWED_REMINDER_PROVIDERS: &[&str] = &["012-clock", "016-calendar", "013-todo"];

const ALLOWED_AUDIT_ACTIONS: &[&str] = &[
    "publish_notification",
    "set_panel_open",
    "set_protection_mode",
    "clear_notifications",
    "undo_clear",
    "upsert_task_summary",
    "return_to_task",
    "cancel_task",
    "schedule_reminder",
    "evaluate_due_reminders",
    "snooze_reminder",
    "reschedule_reminder",
    "delete_reminder",
];

const ALLOWED_AUDIT_OUTCOMES: &[&str] = &[
    "ok",
    "ignored_stale",
    "identity_spoof_denied",
    "event_already_cleared",
    "cancel_unauthorized",
    "provider_not_allowed",
    "target_unavailable",
    "panel_opened",
    "panel_closed",
];

fn now_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

fn fnv1a_64(bytes: &[u8]) -> u64 {
    let mut h: u64 = 0xcbf29ce484222325;
    for &b in bytes {
        h ^= b as u64;
        h = h.wrapping_mul(0x100000001b3);
    }
    h
}

pub fn validate_id(id: &str, label: &str) -> Result<(), NotificationsError> {
    if id.is_empty() || id.len() > 64 {
        return Err(NotificationsError::InvalidInput {
            detail: format!("{label} must be 1..=64 characters"),
        });
    }
    if !id
        .bytes()
        .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.' | b':'))
    {
        return Err(NotificationsError::InvalidInput {
            detail: format!("{label} contains illegal characters"),
        });
    }
    Ok(())
}

fn check_caller(caller: &str) -> Result<(), NotificationsError> {
    validate_id(caller, "caller")?;
    if !ALLOWED_CALLERS.contains(&caller) {
        return Err(NotificationsError::CallerUnauthorized {
            caller: caller.to_string(),
        });
    }
    Ok(())
}

fn check_shell_control_caller(caller: &str) -> Result<(), NotificationsError> {
    check_caller(caller)?;
    if !ALLOWED_SHELL_CONTROL_CALLERS.contains(&caller) {
        return Err(NotificationsError::CallerUnauthorized {
            caller: caller.to_string(),
        });
    }
    Ok(())
}

fn notif_key(principal: &str, event_id: &str) -> String {
    format!("{principal}|{event_id}")
}

fn task_key(principal: &str, provider: &str, task_id: &str) -> String {
    format!("{principal}|{provider}|{task_id}")
}

fn reminder_key(principal: &str, provider: &str, object_id: &str) -> String {
    format!("{principal}|{provider}|{object_id}")
}

fn task_terminal_event_id(provider: &str, task_id: &str) -> String {
    let direct = format!("task-term-{provider}-{task_id}");
    if direct.len() <= 64 {
        direct
    } else {
        format!("task-term-{provider}-{:016x}", fnv1a_64(task_id.as_bytes()))
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum NotificationsError {
    InvalidInput { detail: String },
    CallerUnauthorized { caller: String },
    IdentitySpoofDenied { detail: String },
    CrossPrincipalDenied { detail: String },
    ProviderNotAllowed { provider: String },
    EventAlreadyCleared { event_id: String },
    DuplicateEvent { event_id: String },
    UndoBatchNotFound { batch_id: String },
    UndoWindowExpired { batch_id: String },
    TaskNotFound { provider: String, task_id: String },
    TargetUnavailable { detail: String },
    CancelUnauthorized { detail: String },
    TaskAlreadyTerminal { provider: String, task_id: String },
    ReminderNotFound { provider: String, object_id: String },
    VersionRegression { current: u64, provided: u64 },
    ReminderDeleted { object_id: String },
    CapacityExceeded { detail: String },
    PathRejected { detail: String },
    CorruptState {
        detail: String,
        quarantine_path: Option<String>,
    },
    IoFailed { detail: String },
}

impl fmt::Display for NotificationsError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidInput { detail } => write!(f, "invalid_input: {detail}"),
            Self::CallerUnauthorized { caller } => write!(f, "caller_unauthorized: {caller}"),
            Self::IdentitySpoofDenied { detail } => write!(f, "identity_spoof_denied: {detail}"),
            Self::CrossPrincipalDenied { detail } => write!(f, "cross_principal_denied: {detail}"),
            Self::ProviderNotAllowed { provider } => write!(f, "provider_not_allowed: {provider}"),
            Self::EventAlreadyCleared { event_id } => write!(f, "event_already_cleared: {event_id}"),
            Self::DuplicateEvent { event_id } => write!(f, "duplicate_event: {event_id}"),
            Self::UndoBatchNotFound { batch_id } => write!(f, "undo_batch_not_found: {batch_id}"),
            Self::UndoWindowExpired { batch_id } => write!(f, "undo_window_expired: {batch_id}"),
            Self::TaskNotFound { provider, task_id } => {
                write!(f, "task_not_found: {provider}/{task_id}")
            }
            Self::TargetUnavailable { detail } => write!(f, "target_unavailable: {detail}"),
            Self::CancelUnauthorized { detail } => write!(f, "cancel_unauthorized: {detail}"),
            Self::TaskAlreadyTerminal { provider, task_id } => {
                write!(f, "task_already_terminal: {provider}/{task_id}")
            }
            Self::ReminderNotFound {
                provider,
                object_id,
            } => write!(f, "reminder_not_found: {provider}/{object_id}"),
            Self::VersionRegression { current, provided } => {
                write!(f, "version_regression: current={current} provided={provided}")
            }
            Self::ReminderDeleted { object_id } => write!(f, "reminder_deleted: {object_id}"),
            Self::CapacityExceeded { detail } => write!(f, "capacity_exceeded: {detail}"),
            Self::PathRejected { detail } => write!(f, "path_rejected: {detail}"),
            Self::CorruptState { detail, .. } => write!(f, "corrupt_state: {detail}"),
            Self::IoFailed { detail } => write!(f, "io_failed: {detail}"),
        }
    }
}

impl std::error::Error for NotificationsError {}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum NotificationSourceKind {
    App,
    TaskProvider,
    ReminderProvider,
    System,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ReturnRoute {
    pub workspace_id: String,
    pub window_id: String,
    pub object_id: Option<String>,
    pub source_available: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct NotificationRecord {
    pub event_id: String,
    pub event_seq: u64,
    pub owner_principal: String,
    pub workspace_id: String,
    pub app_id: String,
    pub source_kind: NotificationSourceKind,
    pub title: String,
    pub body: String,
    pub unread: bool,
    pub mandatory: bool,
    pub created_at_ms: u64,
    pub return_route: Option<ReturnRoute>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize, Default)]
pub struct ProtectionMode {
    pub lock_screen: bool,
    pub screen_share: bool,
    pub fullscreen: bool,
    pub dnd_global: bool,
    pub dnd_workspaces: BTreeSet<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PrincipalState {
    pub panel_open: bool,
    pub max_retained_count: usize,
    pub max_retention_age_ms: u64,
    pub provider_cancel_calls: u64,
    pub protection_mode: ProtectionMode,
}

impl Default for PrincipalState {
    fn default() -> Self {
        Self {
            panel_open: false,
            max_retained_count: DEFAULT_MAX_RETAINED_COUNT,
            max_retention_age_ms: DEFAULT_MAX_RETENTION_AGE_MS,
            provider_cancel_calls: 0,
            protection_mode: ProtectionMode::default(),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct UndoBatch {
    pub batch_id: String,
    pub owner_principal: String,
    pub created_at_ms: u64,
    pub expires_at_ms: u64,
    pub max_seq: u64,
    pub items: Vec<NotificationRecord>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum TaskLifecycleState {
    Queued,
    Running,
    Succeeded,
    Failed,
    Cancelled,
}

impl TaskLifecycleState {
    pub fn is_terminal(self) -> bool {
        matches!(self, Self::Succeeded | Self::Failed | Self::Cancelled)
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TaskSummaryRecord {
    pub owner_principal: String,
    pub provider: String,
    pub task_id: String,
    pub workspace_id: String,
    pub title: String,
    pub state: TaskLifecycleState,
    pub progress_pct: u8,
    pub update_seq: u64,
    pub terminal_notified: bool,
    pub provider_available: bool,
    pub cancel_supported: bool,
    pub updated_at_ms: u64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ReminderState {
    Scheduled,
    Snoozed,
    Fired,
    Deleted,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ReminderRecord {
    pub owner_principal: String,
    pub provider: String,
    pub object_id: String,
    pub workspace_id: String,
    pub label: String,
    pub object_version: u64,
    pub trigger_seq: u64,
    pub fire_at_utc_ms: u64,
    pub tz_offset_minutes: i32,
    pub state: ReminderState,
    pub fire_count: u64,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FiredReminderReceipt {
    pub owner_principal: String,
    pub provider: String,
    pub object_id: String,
    pub object_version: u64,
    pub trigger_seq: u64,
    pub fired_at_utc_ms: u64,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct NotificationsAuditEvent {
    pub ts_ms: u64,
    pub caller: String,
    pub principal: String,
    pub action: String,
    pub outcome: String,
    pub target_id: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
struct PersistedState {
    schema_version: u32,
    contract: String,
    next_event_seq: u64,
    next_undo_seq: u64,
    principals: BTreeMap<String, PrincipalState>,
    notifications: Vec<NotificationRecord>,
    /// FIFO-bounded per-principal cleared watermarks (`principal|event_id`).
    cleared_watermark_ids: VecDeque<String>,
    undo_batches: BTreeMap<String, UndoBatch>,
    tasks: BTreeMap<String, TaskSummaryRecord>,
    reminders: BTreeMap<String, ReminderRecord>,
    fired_receipts: VecDeque<FiredReminderReceipt>,
    audit: VecDeque<NotificationsAuditEvent>,
}

impl Default for PersistedState {
    fn default() -> Self {
        Self {
            schema_version: ACS_NOTIFICATIONS_SCHEMA,
            contract: ACS_NOTIFICATIONS_CONTRACT.to_string(),
            next_event_seq: 1,
            next_undo_seq: 1,
            principals: BTreeMap::new(),
            notifications: Vec::new(),
            cleared_watermark_ids: VecDeque::new(),
            undo_batches: BTreeMap::new(),
            tasks: BTreeMap::new(),
            reminders: BTreeMap::new(),
            fired_receipts: VecDeque::new(),
            audit: VecDeque::new(),
        }
    }
}

// ============================================================================
// Request & Receipt DTOs
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PublishNotificationRequest {
    pub caller: String,
    pub principal: String,
    pub event_id: String,
    pub workspace_id: String,
    pub app_id: String,
    pub source_kind: NotificationSourceKind,
    pub title: String,
    pub body: String,
    #[serde(default)]
    pub mandatory: bool,
    #[serde(default)]
    pub no_persist: bool,
    pub created_at_ms: u64,
    pub return_route: Option<ReturnRoute>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PublishReceipt {
    pub event_id: String,
    pub event_seq: u64,
    pub persisted: bool,
    pub banner_suppressed: bool,
    pub steals_focus: bool,
    pub redacted_display_body: String,
    pub unread_count: usize,
    pub badge_label: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NotificationViewItem {
    pub event_id: String,
    pub event_seq: u64,
    pub workspace_id: String,
    pub app_id: String,
    pub source_kind: NotificationSourceKind,
    pub display_title: String,
    pub display_body: String,
    pub unread: bool,
    pub mandatory: bool,
    pub banner_suppressed: bool,
    pub steals_focus: bool,
    pub return_route: Option<ReturnRoute>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NotificationListView {
    pub contract: String,
    pub panel_open: bool,
    pub unread_count: usize,
    pub badge_label: String,
    pub items: Vec<NotificationViewItem>,
    pub provider_cancel_calls: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "scope", rename_all = "snake_case")]
pub enum ClearFilter {
    All,
    Unread,
    Workspace { workspace_id: String },
    EventId { event_id: String },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ClearReceipt {
    pub batch_id: Option<String>,
    pub cleared_count: usize,
    pub remaining_count: usize,
    pub unread_count: usize,
    pub provider_cancel_calls: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UndoClearReceipt {
    pub batch_id: String,
    pub restored_count: usize,
    pub total_count: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UpsertTaskRequest {
    pub caller: String,
    pub principal: String,
    pub provider: String,
    pub task_id: String,
    pub workspace_id: String,
    pub title: String,
    pub state: TaskLifecycleState,
    pub progress_pct: u8,
    pub update_seq: u64,
    #[serde(default = "default_true")]
    pub provider_available: bool,
    #[serde(default = "default_true")]
    pub cancel_supported: bool,
    pub updated_at_ms: u64,
}

fn default_true() -> bool {
    true
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UpsertTaskReceipt {
    pub provider: String,
    pub task_id: String,
    pub state: TaskLifecycleState,
    pub progress_pct: u8,
    pub update_seq: u64,
    pub ignored_stale: bool,
    pub terminal_notification_emitted: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TaskReturnRouteReceipt {
    pub provider: String,
    pub task_id: String,
    pub workspace_id: String,
    pub target_app_id: String,
    pub state: TaskLifecycleState,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CancelTaskReceipt {
    pub provider: String,
    pub task_id: String,
    pub state: TaskLifecycleState,
    pub provider_cancel_calls: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ScheduleReminderRequest {
    pub caller: String,
    pub principal: String,
    pub provider: String,
    pub object_id: String,
    pub workspace_id: String,
    pub label: String,
    pub object_version: u64,
    pub fire_at_utc_ms: u64,
    pub tz_offset_minutes: i32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EvaluateDueReceipt {
    pub now_utc_ms: u64,
    pub tz_offset_minutes: Option<i32>,
    pub fired: Vec<FiredReminderReceipt>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NotificationsStatus {
    pub contract: String,
    pub schema_version: u32,
    pub principal_count: usize,
    pub notification_count: usize,
    pub cleared_watermark_count: usize,
    pub task_count: usize,
    pub reminder_count: usize,
    pub fired_receipt_count: usize,
    pub provider_cancel_calls: u64,
    pub audit_count: usize,
}

// ============================================================================
// Filesystem security helpers
// ============================================================================

fn validate_path_no_symlinks_to_leaf(path: &Path, label: &str) -> Result<(), NotificationsError> {
    if path.as_os_str().is_empty() {
        return Err(NotificationsError::PathRejected {
            detail: format!("{label} path is empty"),
        });
    }
    let mut acc = PathBuf::new();
    for comp in path.components() {
        match comp {
            Component::Prefix(p) => acc.push(p.as_os_str()),
            Component::RootDir => acc.push(comp.as_os_str()),
            Component::CurDir => continue,
            Component::ParentDir => {
                return Err(NotificationsError::PathRejected {
                    detail: format!("{label} path cannot contain `..`"),
                });
            }
            Component::Normal(seg) => {
                acc.push(seg);
                match fs::symlink_metadata(&acc) {
                    Ok(meta) => {
                        if meta.file_type().is_symlink() {
                            return Err(NotificationsError::PathRejected {
                                detail: format!("{label} traverses a symlink"),
                            });
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
                    Err(e) => {
                        return Err(NotificationsError::IoFailed {
                            detail: format!("inspect {label}: {e}"),
                        });
                    }
                }
            }
        }
    }
    Ok(())
}

fn ensure_private_dir_step_by_step(dir: &Path, label: &str) -> Result<(), NotificationsError> {
    validate_path_no_symlinks_to_leaf(dir, label)?;
    let mut acc = PathBuf::new();
    for comp in dir.components() {
        match comp {
            Component::Prefix(p) => acc.push(p.as_os_str()),
            Component::RootDir => acc.push(comp.as_os_str()),
            Component::CurDir => continue,
            Component::ParentDir => {
                return Err(NotificationsError::PathRejected {
                    detail: format!("{label} cannot contain `..`"),
                });
            }
            Component::Normal(seg) => {
                acc.push(seg);
                match fs::symlink_metadata(&acc) {
                    Ok(meta) => {
                        if meta.file_type().is_symlink() || !meta.is_dir() {
                            return Err(NotificationsError::PathRejected {
                                detail: format!("{label} component is not a real directory"),
                            });
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                        fs::create_dir(&acc).map_err(|err| NotificationsError::IoFailed {
                            detail: format!("create {label}: {err}"),
                        })?;
                        #[cfg(unix)]
                        {
                            use std::os::unix::fs::PermissionsExt;
                            let _ = fs::set_permissions(&acc, fs::Permissions::from_mode(0o700));
                        }
                    }
                    Err(e) => {
                        return Err(NotificationsError::IoFailed {
                            detail: format!("stat {label}: {e}"),
                        });
                    }
                }
            }
        }
    }
    Ok(())
}

fn state_file_exists_strict(state_dir: &Path, file_name: &str) -> Result<bool, NotificationsError> {
    validate_path_no_symlinks_to_leaf(state_dir, "state_dir")?;
    match fs::symlink_metadata(state_dir) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(false),
        Err(e) => {
            return Err(NotificationsError::IoFailed {
                detail: format!("stat state_dir: {e}"),
            });
        }
        Ok(meta) => {
            if meta.file_type().is_symlink() || !meta.is_dir() {
                return Err(NotificationsError::PathRejected {
                    detail: "state_dir is not a real directory".into(),
                });
            }
        }
    }
    let state_path = state_dir.join(file_name);
    validate_path_no_symlinks_to_leaf(&state_path, "state_file")?;
    match fs::symlink_metadata(&state_path) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(NotificationsError::IoFailed {
            detail: format!("stat state_file: {e}"),
        }),
        Ok(meta) => {
            if meta.file_type().is_symlink() || !meta.is_file() {
                return Err(NotificationsError::PathRejected {
                    detail: "state_file is not a regular file".into(),
                });
            }
            Ok(true)
        }
    }
}

fn atomic_write_private(path: &Path, bytes: &[u8]) -> Result<(), NotificationsError> {
    validate_path_no_symlinks_to_leaf(path, "atomic_write")?;
    let parent = path.parent().ok_or_else(|| NotificationsError::PathRejected {
        detail: "target has no parent".into(),
    })?;
    ensure_private_dir_step_by_step(parent, "atomic_write_parent")?;
    let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp_path = parent.join(format!(
        ".tmp-acs-notif-{}-{}-{seq}",
        std::process::id(),
        now_ms()
    ));
    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut f = opts.open(&tmp_path).map_err(|e| NotificationsError::IoFailed {
        detail: format!("create temp file: {e}"),
    })?;
    if let Err(e) = f.write_all(bytes).and_then(|_| f.sync_all()) {
        let _ = fs::remove_file(&tmp_path);
        return Err(NotificationsError::IoFailed {
            detail: format!("write temp file: {e}"),
        });
    }
    drop(f);
    fs::rename(&tmp_path, path).map_err(|e| {
        let _ = fs::remove_file(&tmp_path);
        NotificationsError::IoFailed {
            detail: format!("rename temp file: {e}"),
        }
    })
}

struct StateLockGuard {
    file: File,
}

impl StateLockGuard {
    fn acquire(state_dir: &Path) -> Result<Self, NotificationsError> {
        ensure_private_dir_step_by_step(state_dir, "state_dir")?;
        let lock_path = state_dir.join("acs-notifications.lock");
        validate_path_no_symlinks_to_leaf(&lock_path, "state_lock")?;
        if let Ok(meta) = fs::symlink_metadata(&lock_path) {
            if meta.file_type().is_symlink() || !meta.is_file() {
                return Err(NotificationsError::PathRejected {
                    detail: "lock file is not a regular file".into(),
                });
            }
        }
        let mut opts = OpenOptions::new();
        opts.read(true).write(true).create(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opts.mode(0o600);
        }
        let file = opts.open(&lock_path).map_err(|e| NotificationsError::IoFailed {
            detail: format!("open lock: {e}"),
        })?;
        file.lock().map_err(|e| NotificationsError::IoFailed {
            detail: format!("lock state: {e}"),
        })?;
        Ok(Self { file })
    }
}

impl Drop for StateLockGuard {
    fn drop(&mut self) {
        let _ = self.file.unlock();
    }
}

fn badge_label_for(unread: usize) -> String {
    if unread > 9 {
        "9+".to_string()
    } else {
        unread.to_string()
    }
}

fn check_tz_offset(tz_offset_minutes: i32) -> Result<(), NotificationsError> {
    if !(-720..=840).contains(&tz_offset_minutes) {
        return Err(NotificationsError::InvalidInput {
            detail: format!("tz_offset_minutes {tz_offset_minutes} out of range -720..=840"),
        });
    }
    Ok(())
}

// ============================================================================
// Service Implementation
// ============================================================================

pub struct NotificationsService {
    state_dir: PathBuf,
}

impl NotificationsService {
    pub fn new(state_dir: PathBuf) -> Self {
        Self { state_dir }
    }

    fn state_path(&self) -> PathBuf {
        self.state_dir.join("acs-notifications-state.json")
    }

    fn quarantine_corrupt(&self, detail: String) -> NotificationsError {
        let path = self.state_path();
        let mut bak_path = None;
        for _ in 0..16 {
            let candidate = self.state_dir.join(format!(
                "acs-notifications-state.json.corrupt.bak.{}-{}-{}",
                now_ms(),
                std::process::id(),
                TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
            ));
            if fs::symlink_metadata(&candidate).is_err() {
                bak_path = Some(candidate);
                break;
            }
        }
        let q = if let Some(ref bp) = bak_path {
            if fs::symlink_metadata(&path)
                .map(|m| m.is_file() && !m.file_type().is_symlink())
                .unwrap_or(false)
                && fs::rename(&path, bp).is_ok()
            {
                Some(bp.display().to_string())
            } else {
                None
            }
        } else {
            None
        };
        NotificationsError::CorruptState {
            detail,
            quarantine_path: q,
        }
    }

    fn validate_notification_rec(n: &NotificationRecord) -> Result<(), String> {
        validate_id(&n.event_id, "event_id").map_err(|e| e.to_string())?;
        validate_id(&n.owner_principal, "owner_principal").map_err(|e| e.to_string())?;
        validate_id(&n.workspace_id, "workspace_id").map_err(|e| e.to_string())?;
        validate_id(&n.app_id, "app_id").map_err(|e| e.to_string())?;
        if n.event_seq == 0 {
            return Err("notification event_seq must be > 0".into());
        }
        if n.title.is_empty() || n.title.len() > MAX_TEXT_BYTES || n.body.len() > MAX_TEXT_BYTES {
            return Err("notification title/body invalid length".into());
        }
        if let Some(ref rr) = n.return_route {
            validate_id(&rr.workspace_id, "return_route.workspace_id")
                .map_err(|e| e.to_string())?;
            validate_id(&rr.window_id, "return_route.window_id").map_err(|e| e.to_string())?;
            if let Some(ref oid) = rr.object_id {
                validate_id(oid, "return_route.object_id").map_err(|e| e.to_string())?;
            }
        }
        Ok(())
    }

    fn validate_scoped_watermark(entry: &str) -> Result<(), String> {
        let mut parts = entry.split('|');
        let Some(p) = parts.next() else {
            return Err("empty watermark".into());
        };
        let Some(eid) = parts.next() else {
            return Err(format!("watermark missing `|` scope: `{entry}`"));
        };
        if parts.next().is_some() {
            return Err(format!("watermark has extra `|`: `{entry}`"));
        }
        validate_id(p, "watermark.principal").map_err(|e| e.to_string())?;
        validate_id(eid, "watermark.event_id").map_err(|e| e.to_string())?;
        Ok(())
    }

    fn validate_state(st: &PersistedState) -> Result<(), String> {
        if st.schema_version != ACS_NOTIFICATIONS_SCHEMA {
            return Err(format!("unsupported schema_version {}", st.schema_version));
        }
        if st.contract != ACS_NOTIFICATIONS_CONTRACT {
            return Err(format!("unexpected contract `{}`", st.contract));
        }
        if st.next_event_seq == 0 || st.next_undo_seq == 0 {
            return Err("next_event_seq and next_undo_seq must be >= 1".into());
        }
        if st.principals.len() > MAX_PRINCIPALS {
            return Err("principals exceeds MAX_PRINCIPALS".into());
        }
        for (p, ps) in &st.principals {
            validate_id(p, "principal").map_err(|e| e.to_string())?;
            if ps.max_retained_count == 0 || ps.max_retained_count > MAX_NOTIFICATIONS {
                return Err("principal max_retained_count out of bounds".into());
            }
            if ps.protection_mode.dnd_workspaces.len() > MAX_DND_WORKSPACES {
                return Err("dnd_workspaces exceeds MAX_DND_WORKSPACES".into());
            }
            for wid in &ps.protection_mode.dnd_workspaces {
                validate_id(wid, "dnd_workspace").map_err(|e| e.to_string())?;
            }
        }
        if st.notifications.len() > MAX_NOTIFICATIONS {
            return Err("notifications exceeds MAX_NOTIFICATIONS".into());
        }
        if st.cleared_watermark_ids.len() > MAX_CLEARED_WATERMARKS {
            return Err("cleared_watermark_ids exceeds cap".into());
        }
        let mut wm_set = BTreeSet::new();
        for wm in &st.cleared_watermark_ids {
            Self::validate_scoped_watermark(wm)?;
            if !wm_set.insert(wm.as_str()) {
                return Err(format!("duplicate watermark `{wm}`"));
            }
        }

        let mut seen_events = BTreeSet::new();
        let mut seen_seqs = BTreeSet::new();
        for n in &st.notifications {
            Self::validate_notification_rec(n)?;
            if n.event_seq >= st.next_event_seq {
                return Err("notification event_seq >= next_event_seq".into());
            }
            if !seen_seqs.insert(n.event_seq) {
                return Err(format!("duplicate notification event_seq {}", n.event_seq));
            }
            let nk = notif_key(&n.owner_principal, &n.event_id);
            if !seen_events.insert(nk.clone()) {
                return Err(format!("duplicate active notification `{nk}`"));
            }
            if wm_set.contains(nk.as_str()) {
                return Err(format!(
                    "notification `{nk}` present in both active notifications and cleared watermarks"
                ));
            }
        }
        if st.undo_batches.len() > MAX_UNDO_BATCHES {
            return Err("undo_batches exceeds cap".into());
        }
        for (bid, batch) in &st.undo_batches {
            if bid != &batch.batch_id {
                return Err("undo batch key mismatch".into());
            }
            validate_id(&batch.batch_id, "batch_id").map_err(|e| e.to_string())?;
            validate_id(&batch.owner_principal, "owner_principal").map_err(|e| e.to_string())?;
            if batch.expires_at_ms < batch.created_at_ms {
                return Err("undo batch expires_at_ms < created_at_ms".into());
            }
            if batch.items.is_empty() || batch.items.len() > MAX_NOTIFICATIONS {
                return Err("undo batch items length out of bounds".into());
            }
            let mut batch_seen = BTreeSet::new();
            let mut computed_max_seq = 0u64;
            for item in &batch.items {
                Self::validate_notification_rec(item)?;
                if item.owner_principal != batch.owner_principal {
                    return Err("undo batch item owner mismatch".into());
                }
                if item.mandatory {
                    return Err("undo batch cannot contain mandatory notifications".into());
                }
                if item.event_seq >= st.next_event_seq {
                    return Err("undo batch item event_seq >= next_event_seq".into());
                }
                if !batch_seen.insert(item.event_id.as_str()) {
                    return Err("undo batch contains duplicate event_id".into());
                }
                let nk = notif_key(&item.owner_principal, &item.event_id);
                if seen_events.contains(&nk) {
                    return Err("undo batch item already active in notifications".into());
                }
                computed_max_seq = computed_max_seq.max(item.event_seq);
            }
            if batch.max_seq != computed_max_seq {
                return Err("undo batch max_seq mismatch".into());
            }
        }
        if st.tasks.len() > MAX_TASKS {
            return Err("tasks exceeds MAX_TASKS".into());
        }
        for (k, t) in &st.tasks {
            let expected = task_key(&t.owner_principal, &t.provider, &t.task_id);
            if k != &expected {
                return Err(format!("task map key `{k}` != `{expected}`"));
            }
            validate_id(&t.owner_principal, "owner_principal").map_err(|e| e.to_string())?;
            if !ALLOWED_TASK_PROVIDERS.contains(&t.provider.as_str()) {
                return Err(format!("invalid task provider `{}`", t.provider));
            }
            validate_id(&t.task_id, "task_id").map_err(|e| e.to_string())?;
            validate_id(&t.workspace_id, "workspace_id").map_err(|e| e.to_string())?;
            if t.progress_pct > 100 || t.update_seq == 0 {
                return Err("task progress_pct > 100 or update_seq == 0".into());
            }
            if t.title.is_empty() || t.title.len() > MAX_TEXT_BYTES {
                return Err("task title invalid".into());
            }
        }
        if st.reminders.len() > MAX_REMINDERS {
            return Err("reminders exceeds MAX_REMINDERS".into());
        }
        for (k, r) in &st.reminders {
            let expected = reminder_key(&r.owner_principal, &r.provider, &r.object_id);
            if k != &expected {
                return Err(format!("reminder map key `{k}` != `{expected}`"));
            }
            validate_id(&r.owner_principal, "owner_principal").map_err(|e| e.to_string())?;
            if !ALLOWED_REMINDER_PROVIDERS.contains(&r.provider.as_str()) {
                return Err(format!("invalid reminder provider `{}`", r.provider));
            }
            validate_id(&r.object_id, "object_id").map_err(|e| e.to_string())?;
            validate_id(&r.workspace_id, "workspace_id").map_err(|e| e.to_string())?;
            check_tz_offset(r.tz_offset_minutes).map_err(|e| e.to_string())?;
            if r.object_version == 0 || r.trigger_seq == 0 {
                return Err("reminder object_version/trigger_seq must be > 0".into());
            }
            if r.label.is_empty() || r.label.len() > MAX_TEXT_BYTES {
                return Err("reminder label invalid".into());
            }
        }
        if st.fired_receipts.len() > MAX_FIRED_RECEIPTS {
            return Err("fired_receipts exceeds cap".into());
        }
        for fr in &st.fired_receipts {
            validate_id(&fr.owner_principal, "fired.owner_principal")
                .map_err(|e| e.to_string())?;
            if !ALLOWED_REMINDER_PROVIDERS.contains(&fr.provider.as_str()) {
                return Err(format!("fired receipt invalid provider `{}`", fr.provider));
            }
            validate_id(&fr.object_id, "fired.object_id").map_err(|e| e.to_string())?;
            if fr.object_version == 0 || fr.trigger_seq == 0 {
                return Err("fired receipt object_version/trigger_seq must be > 0".into());
            }
        }
        if st.audit.len() > MAX_AUDIT_EVENTS {
            return Err("audit exceeds MAX_AUDIT_EVENTS".into());
        }
        for ev in &st.audit {
            check_caller(&ev.caller).map_err(|e| e.to_string())?;
            validate_id(&ev.principal, "principal").map_err(|e| e.to_string())?;
            if let Some(ref tid) = ev.target_id {
                validate_id(tid, "target_id").map_err(|e| e.to_string())?;
            }
            if !ALLOWED_AUDIT_ACTIONS.contains(&ev.action.as_str()) {
                return Err(format!("unknown audit action `{}`", ev.action));
            }
            if !ALLOWED_AUDIT_OUTCOMES.contains(&ev.outcome.as_str()) {
                return Err(format!("unknown audit outcome `{}`", ev.outcome));
            }
        }
        Ok(())
    }

    fn load_locked(&self) -> Result<PersistedState, NotificationsError> {
        let path = self.state_path();
        validate_path_no_symlinks_to_leaf(&path, "state_file")?;
        let meta = match fs::symlink_metadata(&path) {
            Ok(m) => m,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                return Ok(PersistedState::default());
            }
            Err(e) => {
                return Err(NotificationsError::IoFailed {
                    detail: format!("stat state: {e}"),
                });
            }
        };
        if meta.file_type().is_symlink() || !meta.is_file() {
            return Err(NotificationsError::PathRejected {
                detail: "state file is not a regular file".into(),
            });
        }
        if meta.len() > MAX_STATE_FILE_BYTES as u64 {
            return Err(self.quarantine_corrupt("state file exceeds max size".into()));
        }
        let raw = fs::read(&path).map_err(|e| NotificationsError::IoFailed {
            detail: format!("read state: {e}"),
        })?;
        let st: PersistedState = match serde_json::from_slice(&raw) {
            Ok(s) => s,
            Err(e) => return Err(self.quarantine_corrupt(format!("json decode: {e}"))),
        };
        if let Err(reason) = Self::validate_state(&st) {
            return Err(self.quarantine_corrupt(reason));
        }
        Ok(st)
    }

    fn save_locked(&self, st: &PersistedState) -> Result<(), NotificationsError> {
        if let Err(reason) = Self::validate_state(st) {
            return Err(NotificationsError::CorruptState {
                detail: format!("refusing to persist invalid state: {reason}"),
                quarantine_path: None,
            });
        }
        let bytes = serde_json::to_vec_pretty(st).map_err(|e| NotificationsError::IoFailed {
            detail: format!("encode state: {e}"),
        })?;
        atomic_write_private(&self.state_path(), &bytes)
    }

    fn push_audit(
        st: &mut PersistedState,
        caller: &str,
        principal: &str,
        action: &str,
        outcome: &str,
        target_id: Option<&str>,
    ) {
        if st.audit.len() >= MAX_AUDIT_EVENTS {
            st.audit.pop_front();
        }
        st.audit.push_back(NotificationsAuditEvent {
            ts_ms: now_ms(),
            caller: caller.to_string(),
            principal: principal.to_string(),
            action: action.to_string(),
            outcome: outcome.to_string(),
            target_id: target_id.map(str::to_string),
        });
    }

    fn principal_state_ref<'a>(st: &'a PersistedState, principal: &str) -> PrincipalState {
        st.principals.get(principal).cloned().unwrap_or_default()
    }

    fn ensure_principal_mut<'a>(
        st: &'a mut PersistedState,
        principal: &str,
    ) -> Result<&'a mut PrincipalState, NotificationsError> {
        if !st.principals.contains_key(principal) && st.principals.len() >= MAX_PRINCIPALS {
            return Err(NotificationsError::CapacityExceeded {
                detail: "principals at capacity".into(),
            });
        }
        Ok(st.principals.entry(principal.to_string()).or_default())
    }

    fn has_watermark(st: &PersistedState, principal: &str, event_id: &str) -> bool {
        let key = notif_key(principal, event_id);
        st.cleared_watermark_ids.iter().any(|w| w == &key)
    }

    fn push_watermark(st: &mut PersistedState, principal: &str, event_id: &str) {
        let key = notif_key(principal, event_id);
        if st.cleared_watermark_ids.iter().any(|w| w == &key) {
            return;
        }
        while st.cleared_watermark_ids.len() >= MAX_CLEARED_WATERMARKS {
            st.cleared_watermark_ids.pop_front();
        }
        st.cleared_watermark_ids.push_back(key);
    }

    fn remove_watermark(st: &mut PersistedState, principal: &str, event_id: &str) {
        let key = notif_key(principal, event_id);
        st.cleared_watermark_ids.retain(|w| w != &key);
    }

    fn is_suppressed(pm: &ProtectionMode, workspace_id: &str, mandatory: bool) -> bool {
        if mandatory {
            return false;
        }
        pm.lock_screen
            || pm.screen_share
            || pm.fullscreen
            || pm.dnd_global
            || pm.dnd_workspaces.contains(workspace_id)
    }

    fn is_redacted(pm: &ProtectionMode) -> bool {
        pm.lock_screen || pm.screen_share
    }

    /// Per-principal retention pruning (NEVER touches other principals' notifications!).
    fn prune_retention_for_principal(
        st: &mut PersistedState,
        principal: &str,
        current_ts_ms: u64,
    ) {
        let ps = Self::principal_state_ref(st, principal);
        let max_age = ps.max_retention_age_ms;
        let max_count = ps.max_retained_count;

        let mut kept = Vec::with_capacity(st.notifications.len());
        let mut evicted_ids = Vec::new();
        for n in st.notifications.drain(..) {
            if n.owner_principal == principal
                && !n.mandatory
                && current_ts_ms.saturating_sub(n.created_at_ms) > max_age
            {
                evicted_ids.push(n.event_id);
            } else {
                kept.push(n);
            }
        }
        st.notifications = kept;
        for eid in evicted_ids {
            Self::push_watermark(st, principal, &eid);
        }

        loop {
            let p_count = st
                .notifications
                .iter()
                .filter(|n| n.owner_principal == principal)
                .count();
            if p_count <= max_count {
                break;
            }
            if let Some(pos) = st
                .notifications
                .iter()
                .position(|n| n.owner_principal == principal && !n.mandatory)
            {
                let removed = st.notifications.remove(pos);
                Self::push_watermark(st, principal, &removed.event_id);
            } else {
                break;
            }
        }
    }

    fn unread_count_for(st: &PersistedState, principal: &str) -> usize {
        st.notifications
            .iter()
            .filter(|n| n.owner_principal == principal && n.unread)
            .count()
    }

    /// Publish a notification with strict anti-spoof, strict zero-disk `no_persist`, DND/redaction, and per-principal retention.
    pub fn publish_notification(
        &self,
        req: PublishNotificationRequest,
    ) -> Result<PublishReceipt, NotificationsError> {
        check_caller(&req.caller)?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.event_id, "event_id")?;
        validate_id(&req.workspace_id, "workspace_id")?;
        validate_id(&req.app_id, "app_id")?;
        if req.title.is_empty() || req.title.len() > MAX_TEXT_BYTES || req.body.len() > MAX_TEXT_BYTES
        {
            return Err(NotificationsError::InvalidInput {
                detail: "title/body length invalid".into(),
            });
        }
        if let Some(ref rr) = req.return_route {
            validate_id(&rr.workspace_id, "return_route.workspace_id")?;
            validate_id(&rr.window_id, "return_route.window_id")?;
            if let Some(ref oid) = rr.object_id {
                validate_id(oid, "return_route.object_id")?;
            }
        }

        // Strict anti-spoof for ALL source_kind variants & app_id
        let spoof_reason = match req.source_kind {
            NotificationSourceKind::System if req.caller != "desktop-host" => Some(format!(
                "caller `{}` cannot spoof system notification identity",
                req.caller
            )),
            NotificationSourceKind::TaskProvider
                if req.caller != "desktop-host"
                    && !ALLOWED_TASK_PROVIDERS.contains(&req.caller.as_str()) =>
            {
                Some(format!(
                    "caller `{}` cannot spoof task_provider notification",
                    req.caller
                ))
            }
            NotificationSourceKind::ReminderProvider
                if req.caller != "desktop-host"
                    && !ALLOWED_REMINDER_PROVIDERS.contains(&req.caller.as_str()) =>
            {
                Some(format!(
                    "caller `{}` cannot spoof reminder_provider notification",
                    req.caller
                ))
            }
            _ if req.caller != "desktop-host" && req.app_id != req.caller => Some(format!(
                "caller `{}` cannot spoof app_id `{}`",
                req.caller, req.app_id
            )),
            _ => None,
        };

        if let Some(reason) = spoof_reason {
            if state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
                let _lock = StateLockGuard::acquire(&self.state_dir)?;
                let mut st = self.load_locked()?;
                Self::push_audit(
                    &mut st,
                    &req.caller,
                    &req.principal,
                    "publish_notification",
                    "identity_spoof_denied",
                    Some(&req.event_id),
                );
                self.save_locked(&st)?;
            }
            return Err(NotificationsError::IdentitySpoofDenied { detail: reason });
        }

        // Strict zero-disk path for `no_persist == true` (NEVER creates dir, lock, state, or audit!)
        if req.no_persist {
            let st = if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
                PersistedState::default()
            } else {
                let _lock = StateLockGuard::acquire(&self.state_dir)?;
                self.load_locked()?
            };
            if Self::has_watermark(&st, &req.principal, &req.event_id) {
                return Err(NotificationsError::EventAlreadyCleared {
                    event_id: req.event_id,
                });
            }
            if st
                .notifications
                .iter()
                .any(|n| n.owner_principal == req.principal && n.event_id == req.event_id)
            {
                return Err(NotificationsError::DuplicateEvent {
                    event_id: req.event_id,
                });
            }
            let ps = Self::principal_state_ref(&st, &req.principal);
            let suppressed = Self::is_suppressed(&ps.protection_mode, &req.workspace_id, req.mandatory);
            let redacted_body = if Self::is_redacted(&ps.protection_mode) {
                "[Redacted]".to_string()
            } else {
                req.body
            };
            let unread = Self::unread_count_for(&st, &req.principal);
            return Ok(PublishReceipt {
                event_id: req.event_id,
                event_seq: st.next_event_seq,
                persisted: false,
                banner_suppressed: suppressed,
                steals_focus: false,
                redacted_display_body: redacted_body,
                unread_count: unread,
                badge_label: badge_label_for(unread),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;

        if Self::has_watermark(&st, &req.principal, &req.event_id) {
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "publish_notification",
                "event_already_cleared",
                Some(&req.event_id),
            );
            self.save_locked(&st)?;
            return Err(NotificationsError::EventAlreadyCleared {
                event_id: req.event_id,
            });
        }
        if st
            .notifications
            .iter()
            .any(|n| n.owner_principal == req.principal && n.event_id == req.event_id)
        {
            return Err(NotificationsError::DuplicateEvent {
                event_id: req.event_id,
            });
        }

        let _ = Self::ensure_principal_mut(&mut st, &req.principal)?;
        let ps = Self::principal_state_ref(&st, &req.principal);
        let suppressed = Self::is_suppressed(&ps.protection_mode, &req.workspace_id, req.mandatory);
        let redacted_body = if Self::is_redacted(&ps.protection_mode) {
            "[Redacted]".to_string()
        } else {
            req.body.clone()
        };

        if st.notifications.len() >= MAX_NOTIFICATIONS {
            Self::prune_retention_for_principal(&mut st, &req.principal, req.created_at_ms);
            if st.notifications.len() >= MAX_NOTIFICATIONS {
                return Err(NotificationsError::CapacityExceeded {
                    detail: "notifications at global capacity".into(),
                });
            }
        }

        let seq = st.next_event_seq;
        st.next_event_seq = st.next_event_seq.saturating_add(1);
        st.notifications.push(NotificationRecord {
            event_id: req.event_id.clone(),
            event_seq: seq,
            owner_principal: req.principal.clone(),
            workspace_id: req.workspace_id,
            app_id: req.app_id,
            source_kind: req.source_kind,
            title: req.title,
            body: req.body,
            unread: true,
            mandatory: req.mandatory,
            created_at_ms: req.created_at_ms,
            return_route: req.return_route,
        });
        Self::prune_retention_for_principal(&mut st, &req.principal, req.created_at_ms);
        let persisted = st
            .notifications
            .iter()
            .any(|n| n.owner_principal == req.principal && n.event_id == req.event_id);

        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "publish_notification",
            "ok",
            Some(&req.event_id),
        );
        self.save_locked(&st)?;
        let unread = Self::unread_count_for(&st, &req.principal);
        Ok(PublishReceipt {
            event_id: req.event_id,
            event_seq: seq,
            persisted,
            banner_suppressed: suppressed,
            steals_focus: false,
            redacted_display_body: redacted_body,
            unread_count: unread,
            badge_label: badge_label_for(unread),
        })
    }

    /// Idempotently open or close the notification panel (shell/host callers only). Opening NEVER clears unread!
    pub fn set_panel_open(
        &self,
        caller: &str,
        principal: &str,
        open: bool,
    ) -> Result<NotificationListView, NotificationsError> {
        check_shell_control_caller(caller)?;
        validate_id(principal, "principal")?;
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        Self::ensure_principal_mut(&mut st, principal)?.panel_open = open;
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "set_panel_open",
            if open { "panel_opened" } else { "panel_closed" },
            None,
        );
        self.save_locked(&st)?;
        Ok(Self::build_list_view(&st, principal, None, false))
    }

    /// Configure per-principal protection mode and optional retention caps (shell/host callers only).
    pub fn set_protection_mode(
        &self,
        caller: &str,
        principal: &str,
        mode: ProtectionMode,
        max_retained_count: Option<usize>,
        max_retention_age_ms: Option<u64>,
    ) -> Result<ProtectionMode, NotificationsError> {
        check_shell_control_caller(caller)?;
        validate_id(principal, "principal")?;
        if mode.dnd_workspaces.len() > MAX_DND_WORKSPACES {
            return Err(NotificationsError::InvalidInput {
                detail: format!("dnd_workspaces exceeds {MAX_DND_WORKSPACES}"),
            });
        }
        for wid in &mode.dnd_workspaces {
            validate_id(wid, "dnd_workspace")?;
        }
        if let Some(c) = max_retained_count {
            if c == 0 || c > MAX_NOTIFICATIONS {
                return Err(NotificationsError::InvalidInput {
                    detail: format!("max_retained_count must be 1..={MAX_NOTIFICATIONS}"),
                });
            }
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let ps = Self::ensure_principal_mut(&mut st, principal)?;
        ps.protection_mode = mode.clone();
        if let Some(c) = max_retained_count {
            ps.max_retained_count = c;
        }
        if let Some(a) = max_retention_age_ms {
            ps.max_retention_age_ms = a;
        }
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "set_protection_mode",
            "ok",
            None,
        );
        self.save_locked(&st)?;
        Ok(mode)
    }

    fn build_list_view(
        st: &PersistedState,
        principal: &str,
        workspace_filter: Option<&str>,
        unread_only: bool,
    ) -> NotificationListView {
        let ps = Self::principal_state_ref(st, principal);
        let unread_count = Self::unread_count_for(st, principal);
        let redacted = Self::is_redacted(&ps.protection_mode);
        let items = st
            .notifications
            .iter()
            .filter(|n| n.owner_principal == principal)
            .filter(|n| workspace_filter.map(|w| n.workspace_id == w).unwrap_or(true))
            .filter(|n| !unread_only || n.unread)
            .map(|n| NotificationViewItem {
                event_id: n.event_id.clone(),
                event_seq: n.event_seq,
                workspace_id: n.workspace_id.clone(),
                app_id: n.app_id.clone(),
                source_kind: n.source_kind,
                display_title: if redacted {
                    "[Redacted]".to_string()
                } else {
                    n.title.clone()
                },
                display_body: if redacted {
                    "[Redacted]".to_string()
                } else {
                    n.body.clone()
                },
                unread: n.unread,
                mandatory: n.mandatory,
                banner_suppressed: Self::is_suppressed(
                    &ps.protection_mode,
                    &n.workspace_id,
                    n.mandatory,
                ),
                steals_focus: false,
                return_route: n.return_route.clone(),
            })
            .collect();
        NotificationListView {
            contract: ACS_NOTIFICATIONS_CONTRACT.to_string(),
            panel_open: ps.panel_open,
            unread_count,
            badge_label: badge_label_for(unread_count),
            items,
            provider_cancel_calls: ps.provider_cancel_calls,
        }
    }

    /// Read-only list view (zero disk/lock writes on missing/empty dir).
    pub fn list_view(
        &self,
        principal: &str,
        workspace_filter: Option<&str>,
        unread_only: bool,
    ) -> Result<NotificationListView, NotificationsError> {
        validate_id(principal, "principal")?;
        if let Some(w) = workspace_filter {
            validate_id(w, "workspace_filter")?;
        }
        let st = if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
            PersistedState::default()
        } else {
            let _lock = StateLockGuard::acquire(&self.state_dir)?;
            self.load_locked()?
        };
        Ok(Self::build_list_view(&st, principal, workspace_filter, unread_only))
    }

    /// Clear filtered notifications (shell/host callers only). NEVER invokes provider cancel!
    pub fn clear_notifications(
        &self,
        caller: &str,
        principal: &str,
        filter: ClearFilter,
        current_ts_ms: u64,
    ) -> Result<ClearReceipt, NotificationsError> {
        check_shell_control_caller(caller)?;
        validate_id(principal, "principal")?;
        match &filter {
            ClearFilter::Workspace { workspace_id } => validate_id(workspace_id, "workspace_id")?,
            ClearFilter::EventId { event_id } => validate_id(event_id, "event_id")?,
            ClearFilter::All | ClearFilter::Unread => {}
        }
        if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
            return Ok(ClearReceipt {
                batch_id: None,
                cleared_count: 0,
                remaining_count: 0,
                unread_count: 0,
                provider_cancel_calls: 0,
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;

        let mut cleared = Vec::new();
        let mut kept = Vec::with_capacity(st.notifications.len());
        for n in st.notifications.drain(..) {
            let matches = n.owner_principal == principal
                && !n.mandatory
                && match &filter {
                    ClearFilter::All => true,
                    ClearFilter::Unread => n.unread,
                    ClearFilter::Workspace { workspace_id } => &n.workspace_id == workspace_id,
                    ClearFilter::EventId { event_id } => &n.event_id == event_id,
                };
            if matches {
                cleared.push(n);
            } else {
                kept.push(n);
            }
        }
        st.notifications = kept;

        let mut batch_id_out = None;
        if !cleared.is_empty() {
            let max_seq = cleared.iter().map(|n| n.event_seq).max().unwrap_or(0);
            for n in &cleared {
                Self::push_watermark(&mut st, principal, &n.event_id);
            }
            let seq = st.next_undo_seq;
            st.next_undo_seq = st.next_undo_seq.saturating_add(1);
            let bid = format!("undo-{current_ts_ms}-{seq}");
            while st.undo_batches.len() >= MAX_UNDO_BATCHES {
                if let Some(oldest_key) = st
                    .undo_batches
                    .iter()
                    .min_by_key(|(k, b)| (b.created_at_ms, (*k).clone()))
                    .map(|(k, _)| k.clone())
                {
                    st.undo_batches.remove(&oldest_key);
                } else {
                    break;
                }
            }
            st.undo_batches.insert(
                bid.clone(),
                UndoBatch {
                    batch_id: bid.clone(),
                    owner_principal: principal.to_string(),
                    created_at_ms: current_ts_ms,
                    expires_at_ms: current_ts_ms.saturating_add(DEFAULT_UNDO_WINDOW_MS),
                    max_seq,
                    items: cleared.clone(),
                },
            );
            batch_id_out = Some(bid);
        }

        let cleared_count = cleared.len();
        let remaining_count = st
            .notifications
            .iter()
            .filter(|n| n.owner_principal == principal)
            .count();
        let unread_count = Self::unread_count_for(&st, principal);
        let provider_cancel_calls = Self::principal_state_ref(&st, principal).provider_cancel_calls;

        Self::push_audit(
            &mut st,
            caller,
            principal,
            "clear_notifications",
            "ok",
            batch_id_out.as_deref(),
        );
        self.save_locked(&st)?;

        Ok(ClearReceipt {
            batch_id: batch_id_out,
            cleared_count,
            remaining_count,
            unread_count,
            provider_cancel_calls,
        })
    }

    /// Undo a prior clear batch within its window (shell/host callers only) without deleting newly arrived notifications!
    pub fn undo_clear(
        &self,
        caller: &str,
        principal: &str,
        batch_id: &str,
        current_ts_ms: u64,
    ) -> Result<UndoClearReceipt, NotificationsError> {
        check_shell_control_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(batch_id, "batch_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
            return Err(NotificationsError::UndoBatchNotFound {
                batch_id: batch_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;

        let batch = st
            .undo_batches
            .get(batch_id)
            .cloned()
            .ok_or_else(|| NotificationsError::UndoBatchNotFound {
                batch_id: batch_id.to_string(),
            })?;
        if batch.owner_principal != principal {
            return Err(NotificationsError::CrossPrincipalDenied {
                detail: "cannot undo another principal's batch".into(),
            });
        }
        if current_ts_ms < batch.created_at_ms || current_ts_ms > batch.expires_at_ms {
            st.undo_batches.remove(batch_id);
            self.save_locked(&st)?;
            return Err(NotificationsError::UndoWindowExpired {
                batch_id: batch_id.to_string(),
            });
        }

        st.undo_batches.remove(batch_id);
        let mut restored = 0usize;
        for item in batch.items {
            let already_active = st
                .notifications
                .iter()
                .any(|n| n.owner_principal == principal && n.event_id == item.event_id);
            if !already_active && st.notifications.len() < MAX_NOTIFICATIONS {
                Self::remove_watermark(&mut st, principal, &item.event_id);
                st.notifications.push(item);
                restored += 1;
            }
        }
        st.notifications.sort_by_key(|n| n.event_seq);
        let total_count = st
            .notifications
            .iter()
            .filter(|n| n.owner_principal == principal)
            .count();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "undo_clear",
            "ok",
            Some(batch_id),
        );
        self.save_locked(&st)?;
        Ok(UndoClearReceipt {
            batch_id: batch_id.to_string(),
            restored_count: restored,
            total_count,
        })
    }

    fn emit_terminal_task_notification(
        st: &mut PersistedState,
        req: &UpsertTaskRequest,
    ) -> bool {
        let ev_id = task_terminal_event_id(&req.provider, &req.task_id);
        if Self::has_watermark(st, &req.principal, &ev_id)
            || st
                .notifications
                .iter()
                .any(|n| n.owner_principal == req.principal && n.event_id == ev_id)
        {
            return false;
        }
        if st.notifications.len() >= MAX_NOTIFICATIONS {
            Self::prune_retention_for_principal(st, &req.principal, req.updated_at_ms);
            if st.notifications.len() >= MAX_NOTIFICATIONS {
                return false;
            }
        }
        let seq = st.next_event_seq;
        st.next_event_seq = st.next_event_seq.saturating_add(1);
        st.notifications.push(NotificationRecord {
            event_id: ev_id.clone(),
            event_seq: seq,
            owner_principal: req.principal.clone(),
            workspace_id: req.workspace_id.clone(),
            app_id: req.provider.clone(),
            source_kind: NotificationSourceKind::TaskProvider,
            title: req.title.clone(),
            body: format!("Task {:?} ({}%)", req.state, req.progress_pct),
            unread: true,
            mandatory: false,
            created_at_ms: req.updated_at_ms,
            return_route: Some(ReturnRoute {
                workspace_id: req.workspace_id.clone(),
                window_id: format!("win-{}", req.provider),
                object_id: Some(req.task_id.clone()),
                source_available: req.provider_available,
            }),
        });
        Self::prune_retention_for_principal(st, &req.principal, req.updated_at_ms);
        st.notifications
            .iter()
            .any(|n| n.owner_principal == req.principal && n.event_id == ev_id)
    }

    /// Upsert a task summary from AutoGet or AutoMan (composite key `principal|provider|task_id`).
    pub fn upsert_task_summary(
        &self,
        req: UpsertTaskRequest,
    ) -> Result<UpsertTaskReceipt, NotificationsError> {
        check_caller(&req.caller)?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.provider, "provider")?;
        validate_id(&req.task_id, "task_id")?;
        validate_id(&req.workspace_id, "workspace_id")?;
        if !ALLOWED_TASK_PROVIDERS.contains(&req.provider.as_str()) {
            return Err(NotificationsError::ProviderNotAllowed {
                provider: req.provider,
            });
        }
        if req.caller != "desktop-host" && req.caller != req.provider {
            return Err(NotificationsError::IdentitySpoofDenied {
                detail: format!(
                    "caller `{}` cannot report tasks for `{}`",
                    req.caller, req.provider
                ),
            });
        }
        if req.progress_pct > 100 || req.update_seq == 0 {
            return Err(NotificationsError::InvalidInput {
                detail: "progress_pct must be 0..=100 and update_seq > 0".into(),
            });
        }
        if req.title.is_empty() || req.title.len() > MAX_TEXT_BYTES {
            return Err(NotificationsError::InvalidInput {
                detail: "task title invalid".into(),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let _ = Self::ensure_principal_mut(&mut st, &req.principal)?;
        let key = task_key(&req.principal, &req.provider, &req.task_id);

        if let Some(existing) = st.tasks.get(&key).cloned() {
            // Reject stale sequence OR any state transition out of an irreversible terminal state
            if req.update_seq <= existing.update_seq
                || (existing.state.is_terminal() && req.state != existing.state)
            {
                Self::push_audit(
                    &mut st,
                    &req.caller,
                    &req.principal,
                    "upsert_task_summary",
                    "ignored_stale",
                    Some(&req.task_id),
                );
                self.save_locked(&st)?;
                return Ok(UpsertTaskReceipt {
                    provider: existing.provider,
                    task_id: existing.task_id,
                    state: existing.state,
                    progress_pct: existing.progress_pct,
                    update_seq: existing.update_seq,
                    ignored_stale: true,
                    terminal_notification_emitted: false,
                });
            }
            let emitted = if req.state.is_terminal() && !existing.terminal_notified {
                Self::emit_terminal_task_notification(&mut st, &req)
            } else {
                false
            };
            let terminal_notified = existing.terminal_notified || emitted;
            st.tasks.insert(
                key,
                TaskSummaryRecord {
                    owner_principal: req.principal.clone(),
                    provider: req.provider.clone(),
                    task_id: req.task_id.clone(),
                    workspace_id: req.workspace_id.clone(),
                    title: req.title.clone(),
                    state: req.state,
                    progress_pct: req.progress_pct,
                    update_seq: req.update_seq,
                    terminal_notified,
                    provider_available: req.provider_available,
                    cancel_supported: req.cancel_supported,
                    updated_at_ms: req.updated_at_ms,
                },
            );
            Self::push_audit(
                &mut st,
                &req.caller,
                &req.principal,
                "upsert_task_summary",
                "ok",
                Some(&req.task_id),
            );
            self.save_locked(&st)?;
            return Ok(UpsertTaskReceipt {
                provider: req.provider,
                task_id: req.task_id,
                state: req.state,
                progress_pct: req.progress_pct,
                update_seq: req.update_seq,
                ignored_stale: false,
                terminal_notification_emitted: emitted,
            });
        }

        if st.tasks.len() >= MAX_TASKS {
            return Err(NotificationsError::CapacityExceeded {
                detail: "tasks at capacity".into(),
            });
        }
        let emitted = if req.state.is_terminal() {
            Self::emit_terminal_task_notification(&mut st, &req)
        } else {
            false
        };
        st.tasks.insert(
            key,
            TaskSummaryRecord {
                owner_principal: req.principal.clone(),
                provider: req.provider.clone(),
                task_id: req.task_id.clone(),
                workspace_id: req.workspace_id.clone(),
                title: req.title.clone(),
                state: req.state,
                progress_pct: req.progress_pct,
                update_seq: req.update_seq,
                terminal_notified: emitted,
                provider_available: req.provider_available,
                cancel_supported: req.cancel_supported,
                updated_at_ms: req.updated_at_ms,
            },
        );
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "upsert_task_summary",
            "ok",
            Some(&req.task_id),
        );
        self.save_locked(&st)?;
        Ok(UpsertTaskReceipt {
            provider: req.provider,
            task_id: req.task_id,
            state: req.state,
            progress_pct: req.progress_pct,
            update_seq: req.update_seq,
            ignored_stale: false,
            terminal_notification_emitted: emitted,
        })
    }

    /// Resolve return-to-origin route for a `(provider, task_id)` task (read-only).
    pub fn return_to_task(
        &self,
        caller: &str,
        principal: &str,
        provider: &str,
        task_id: &str,
    ) -> Result<TaskReturnRouteReceipt, NotificationsError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(provider, "provider")?;
        validate_id(task_id, "task_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
            return Err(NotificationsError::TaskNotFound {
                provider: provider.to_string(),
                task_id: task_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let st = self.load_locked()?;
        let key = task_key(principal, provider, task_id);
        let t = st.tasks.get(&key).ok_or_else(|| NotificationsError::TaskNotFound {
            provider: provider.to_string(),
            task_id: task_id.to_string(),
        })?;
        if !t.provider_available {
            return Err(NotificationsError::TargetUnavailable {
                detail: format!("provider `{provider}` is currently unavailable or uninstalled"),
            });
        }
        Ok(TaskReturnRouteReceipt {
            provider: t.provider.clone(),
            task_id: t.task_id.clone(),
            workspace_id: t.workspace_id.clone(),
            target_app_id: t.provider.clone(),
            state: t.state,
        })
    }

    /// Cancel a task ONLY with explicit provider authorization (`provider_cancel_grant == true`).
    pub fn cancel_task(
        &self,
        caller: &str,
        principal: &str,
        provider: &str,
        task_id: &str,
        provider_cancel_grant: bool,
    ) -> Result<CancelTaskReceipt, NotificationsError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(provider, "provider")?;
        validate_id(task_id, "task_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
            return Err(NotificationsError::TaskNotFound {
                provider: provider.to_string(),
                task_id: task_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let key = task_key(principal, provider, task_id);
        let (cancel_supported, is_terminal) = match st.tasks.get(&key) {
            Some(t) => (t.cancel_supported, t.state.is_terminal()),
            None => {
                return Err(NotificationsError::TaskNotFound {
                    provider: provider.to_string(),
                    task_id: task_id.to_string(),
                });
            }
        };

        let caller_ok = caller == "desktop-host" || caller == "shell-notifications" || caller == provider;
        if !provider_cancel_grant || !caller_ok || !cancel_supported {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                "cancel_task",
                "cancel_unauthorized",
                Some(task_id),
            );
            self.save_locked(&st)?;
            return Err(NotificationsError::CancelUnauthorized {
                detail: format!("cancel requires explicit provider grant for `{provider}/{task_id}`"),
            });
        }
        if is_terminal {
            return Err(NotificationsError::TaskAlreadyTerminal {
                provider: provider.to_string(),
                task_id: task_id.to_string(),
            });
        }
        if let Some(t) = st.tasks.get_mut(&key) {
            t.state = TaskLifecycleState::Cancelled;
            t.update_seq = t.update_seq.saturating_add(1);
            t.terminal_notified = true;
        }
        let ps = Self::ensure_principal_mut(&mut st, principal)?;
        ps.provider_cancel_calls = ps.provider_cancel_calls.saturating_add(1);
        let calls = ps.provider_cancel_calls;
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "cancel_task",
            "ok",
            Some(task_id),
        );
        self.save_locked(&st)?;
        Ok(CancelTaskReceipt {
            provider: provider.to_string(),
            task_id: task_id.to_string(),
            state: TaskLifecycleState::Cancelled,
            provider_cancel_calls: calls,
        })
    }

    /// Register a provider-owned reminder (`012-clock`, `016-calendar`, `013-todo` ONLY; Shell timers rejected!).
    /// Rejects resurrecting deleted reminders or regressing `object_version`.
    pub fn schedule_reminder(
        &self,
        req: ScheduleReminderRequest,
    ) -> Result<ReminderRecord, NotificationsError> {
        check_caller(&req.caller)?;
        validate_id(&req.principal, "principal")?;
        validate_id(&req.provider, "provider")?;
        validate_id(&req.object_id, "object_id")?;
        validate_id(&req.workspace_id, "workspace_id")?;
        check_tz_offset(req.tz_offset_minutes)?;
        if req.object_version == 0 {
            return Err(NotificationsError::InvalidInput {
                detail: "object_version must be > 0".into(),
            });
        }
        if req.label.is_empty() || req.label.len() > MAX_TEXT_BYTES {
            return Err(NotificationsError::InvalidInput {
                detail: "reminder label invalid".into(),
            });
        }
        if !ALLOWED_REMINDER_PROVIDERS.contains(&req.provider.as_str()) {
            return Err(NotificationsError::ProviderNotAllowed {
                provider: req.provider,
            });
        }
        if req.caller != "desktop-host" && req.caller != req.provider {
            return Err(NotificationsError::ProviderNotAllowed {
                provider: req.caller,
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let key = reminder_key(&req.principal, &req.provider, &req.object_id);
        let (trigger_seq, fire_count) = if let Some(existing) = st.reminders.get(&key) {
            if existing.state == ReminderState::Deleted {
                return Err(NotificationsError::ReminderDeleted {
                    object_id: req.object_id,
                });
            }
            if req.object_version <= existing.object_version {
                return Err(NotificationsError::VersionRegression {
                    current: existing.object_version,
                    provided: req.object_version,
                });
            }
            (
                existing.trigger_seq.saturating_add(1),
                existing.fire_count,
            )
        } else {
            if st.reminders.len() >= MAX_REMINDERS {
                return Err(NotificationsError::CapacityExceeded {
                    detail: "reminders at capacity".into(),
                });
            }
            (1, 0)
        };

        let rec = ReminderRecord {
            owner_principal: req.principal.clone(),
            provider: req.provider.clone(),
            object_id: req.object_id.clone(),
            workspace_id: req.workspace_id,
            label: req.label,
            object_version: req.object_version,
            trigger_seq,
            fire_at_utc_ms: req.fire_at_utc_ms,
            tz_offset_minutes: req.tz_offset_minutes,
            state: ReminderState::Scheduled,
            fire_count,
        };
        st.reminders.insert(key, rec.clone());
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            "schedule_reminder",
            "ok",
            Some(&req.object_id),
        );
        self.save_locked(&st)?;
        Ok(rec)
    }

    /// Evaluate due reminders in UTC (host or reminder providers only; providers only evaluate their own reminders).
    pub fn evaluate_due_reminders(
        &self,
        caller: &str,
        principal: &str,
        now_utc_ms: u64,
        new_tz_offset_minutes: Option<i32>,
    ) -> Result<EvaluateDueReceipt, NotificationsError> {
        check_caller(caller)?;
        if caller != "desktop-host" && !ALLOWED_REMINDER_PROVIDERS.contains(&caller) {
            return Err(NotificationsError::CallerUnauthorized {
                caller: caller.to_string(),
            });
        }
        validate_id(principal, "principal")?;
        if let Some(tz) = new_tz_offset_minutes {
            check_tz_offset(tz)?;
        }
        if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
            return Ok(EvaluateDueReceipt {
                now_utc_ms,
                tz_offset_minutes: new_tz_offset_minutes,
                fired: Vec::new(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let mut fired = Vec::new();
        for rem in st.reminders.values_mut() {
            if rem.owner_principal != principal {
                continue;
            }
            if caller != "desktop-host" && rem.provider != caller {
                continue;
            }
            if let Some(tz) = new_tz_offset_minutes {
                rem.tz_offset_minutes = tz;
            }
            if matches!(rem.state, ReminderState::Scheduled | ReminderState::Snoozed)
                && rem.fire_at_utc_ms <= now_utc_ms
            {
                rem.state = ReminderState::Fired;
                rem.fire_count = rem.fire_count.saturating_add(1);
                let receipt = FiredReminderReceipt {
                    owner_principal: rem.owner_principal.clone(),
                    provider: rem.provider.clone(),
                    object_id: rem.object_id.clone(),
                    object_version: rem.object_version,
                    trigger_seq: rem.trigger_seq,
                    fired_at_utc_ms: now_utc_ms,
                };
                if st.fired_receipts.len() >= MAX_FIRED_RECEIPTS {
                    st.fired_receipts.pop_front();
                }
                st.fired_receipts.push_back(receipt.clone());
                fired.push(receipt);
            }
        }
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "evaluate_due_reminders",
            "ok",
            None,
        );
        self.save_locked(&st)?;
        Ok(EvaluateDueReceipt {
            now_utc_ms,
            tz_offset_minutes: new_tz_offset_minutes,
            fired,
        })
    }

    /// Snooze an existing non-deleted reminder (shell, host, or owning provider only).
    pub fn snooze_reminder(
        &self,
        caller: &str,
        principal: &str,
        provider: &str,
        object_id: &str,
        now_utc_ms: u64,
        snooze_until_utc_ms: u64,
    ) -> Result<ReminderRecord, NotificationsError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(provider, "provider")?;
        validate_id(object_id, "object_id")?;
        if !ALLOWED_REMINDER_PROVIDERS.contains(&provider) {
            return Err(NotificationsError::ProviderNotAllowed {
                provider: provider.to_string(),
            });
        }
        if caller != "desktop-host" && caller != "shell-notifications" && caller != provider {
            return Err(NotificationsError::CallerUnauthorized {
                caller: caller.to_string(),
            });
        }
        if snooze_until_utc_ms <= now_utc_ms {
            return Err(NotificationsError::InvalidInput {
                detail: "snooze_until_utc_ms must be strictly greater than now_utc_ms".into(),
            });
        }
        if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
            return Err(NotificationsError::ReminderNotFound {
                provider: provider.to_string(),
                object_id: object_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let key = reminder_key(principal, provider, object_id);
        let rem = st
            .reminders
            .get_mut(&key)
            .ok_or_else(|| NotificationsError::ReminderNotFound {
                provider: provider.to_string(),
                object_id: object_id.to_string(),
            })?;
        if rem.state == ReminderState::Deleted {
            return Err(NotificationsError::ReminderDeleted {
                object_id: object_id.to_string(),
            });
        }
        rem.fire_at_utc_ms = snooze_until_utc_ms;
        rem.trigger_seq = rem.trigger_seq.saturating_add(1);
        rem.state = ReminderState::Snoozed;
        let out = rem.clone();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "snooze_reminder",
            "ok",
            Some(object_id),
        );
        self.save_locked(&st)?;
        Ok(out)
    }

    /// Reschedule a reminder with a strictly higher `object_version`, invalidating the old trigger point.
    pub fn reschedule_reminder(
        &self,
        caller: &str,
        principal: &str,
        provider: &str,
        object_id: &str,
        new_object_version: u64,
        new_fire_at_utc_ms: u64,
    ) -> Result<ReminderRecord, NotificationsError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(provider, "provider")?;
        validate_id(object_id, "object_id")?;
        if !ALLOWED_REMINDER_PROVIDERS.contains(&provider)
            || (caller != "desktop-host" && caller != provider)
        {
            return Err(NotificationsError::ProviderNotAllowed {
                provider: caller.to_string(),
            });
        }
        if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
            return Err(NotificationsError::ReminderNotFound {
                provider: provider.to_string(),
                object_id: object_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let key = reminder_key(principal, provider, object_id);
        let rem = st
            .reminders
            .get_mut(&key)
            .ok_or_else(|| NotificationsError::ReminderNotFound {
                provider: provider.to_string(),
                object_id: object_id.to_string(),
            })?;
        if rem.state == ReminderState::Deleted {
            return Err(NotificationsError::ReminderDeleted {
                object_id: object_id.to_string(),
            });
        }
        if new_object_version <= rem.object_version {
            return Err(NotificationsError::VersionRegression {
                current: rem.object_version,
                provided: new_object_version,
            });
        }
        rem.object_version = new_object_version;
        rem.fire_at_utc_ms = new_fire_at_utc_ms;
        rem.trigger_seq = rem.trigger_seq.saturating_add(1);
        rem.state = ReminderState::Scheduled;
        let out = rem.clone();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "reschedule_reminder",
            "ok",
            Some(object_id),
        );
        self.save_locked(&st)?;
        Ok(out)
    }

    /// Delete a reminder so it can NEVER falsely fire later.
    pub fn delete_reminder(
        &self,
        caller: &str,
        principal: &str,
        provider: &str,
        object_id: &str,
        new_object_version: u64,
    ) -> Result<ReminderRecord, NotificationsError> {
        check_caller(caller)?;
        validate_id(principal, "principal")?;
        validate_id(provider, "provider")?;
        validate_id(object_id, "object_id")?;
        if !ALLOWED_REMINDER_PROVIDERS.contains(&provider)
            || (caller != "desktop-host" && caller != provider)
        {
            return Err(NotificationsError::ProviderNotAllowed {
                provider: caller.to_string(),
            });
        }
        if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
            return Err(NotificationsError::ReminderNotFound {
                provider: provider.to_string(),
                object_id: object_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let key = reminder_key(principal, provider, object_id);
        let rem = st
            .reminders
            .get_mut(&key)
            .ok_or_else(|| NotificationsError::ReminderNotFound {
                provider: provider.to_string(),
                object_id: object_id.to_string(),
            })?;
        if new_object_version < rem.object_version {
            return Err(NotificationsError::VersionRegression {
                current: rem.object_version,
                provided: new_object_version,
            });
        }
        rem.object_version = new_object_version;
        rem.state = ReminderState::Deleted;
        let out = rem.clone();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            "delete_reminder",
            "ok",
            Some(object_id),
        );
        self.save_locked(&st)?;
        Ok(out)
    }

    /// Read-only status (zero disk/lock writes on missing/empty dir).
    pub fn status(&self) -> Result<NotificationsStatus, NotificationsError> {
        let st = if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
            PersistedState::default()
        } else {
            let _lock = StateLockGuard::acquire(&self.state_dir)?;
            self.load_locked()?
        };
        let total_cancel_calls = st
            .principals
            .values()
            .fold(0u64, |acc, p| acc.saturating_add(p.provider_cancel_calls));
        Ok(NotificationsStatus {
            contract: ACS_NOTIFICATIONS_CONTRACT.to_string(),
            schema_version: ACS_NOTIFICATIONS_SCHEMA,
            principal_count: st.principals.len(),
            notification_count: st.notifications.len(),
            cleared_watermark_count: st.cleared_watermark_ids.len(),
            task_count: st.tasks.len(),
            reminder_count: st.reminders.len(),
            fired_receipt_count: st.fired_receipts.len(),
            provider_cancel_calls: total_cancel_calls,
            audit_count: st.audit.len(),
        })
    }

    /// Read-only audit tail (zero disk/lock writes on missing/empty dir).
    pub fn audit_tail(
        &self,
        limit: usize,
    ) -> Result<Vec<NotificationsAuditEvent>, NotificationsError> {
        let st = if !state_file_exists_strict(&self.state_dir, "acs-notifications-state.json")? {
            PersistedState::default()
        } else {
            let _lock = StateLockGuard::acquire(&self.state_dir)?;
            self.load_locked()?
        };
        let keep = limit.min(st.audit.len());
        Ok(st
            .audit
            .iter()
            .rev()
            .take(keep)
            .cloned()
            .collect::<Vec<_>>()
            .into_iter()
            .rev()
            .collect())
    }
}

// ============================================================================
// CLI Entry Points (`--acs-notifications-op`, `--acs-notifications-verify`)
// ============================================================================

fn arg_val<'a>(args: &'a [String], flag: &str) -> Option<&'a str> {
    args.windows(2).find(|w| w[0] == flag).map(|w| w[1].as_str())
}

fn require_arg<'a>(args: &'a [String], flag: &str) -> Result<&'a str, String> {
    arg_val(args, flag).ok_or_else(|| format!("missing required flag {flag}"))
}

fn parse_bool_strict(val: &str, flag: &str) -> Result<bool, String> {
    match val {
        "true" => Ok(true),
        "false" => Ok(false),
        other => Err(format!("invalid {flag} `{other}`; expected true|false")),
    }
}

fn read_bounded_json_file(path_str: &str) -> Result<Vec<u8>, String> {
    let p = PathBuf::from(path_str);
    validate_path_no_symlinks_to_leaf(&p, "request_json").map_err(|e| e.to_string())?;
    let meta = fs::symlink_metadata(&p).map_err(|e| e.to_string())?;
    if !meta.is_file() || meta.file_type().is_symlink() {
        return Err("request_json must be a regular file".into());
    }
    if meta.len() > MAX_STATE_FILE_BYTES as u64 {
        return Err("request_json exceeds MAX_STATE_FILE_BYTES".into());
    }
    fs::read(&p).map_err(|e| e.to_string())
}

pub fn run_notifications_op_cli(args: &[String]) -> Result<(), String> {
    let op = require_arg(args, "--acs-notifications-op")?;
    let state_dir = PathBuf::from(require_arg(args, "--state-dir")?);
    let svc = NotificationsService::new(state_dir);

    let res: Result<serde_json::Value, NotificationsError> = match op {
        "status" => svc.status().and_then(|v| {
            serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                detail: e.to_string(),
            })
        }),
        "audit-tail" => {
            let limit: usize = arg_val(args, "--limit")
                .unwrap_or("50")
                .parse()
                .map_err(|_| "invalid --limit".to_string())?;
            svc.audit_tail(limit).and_then(|v| {
                serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        "publish" => {
            let raw = read_bounded_json_file(require_arg(args, "--request-json")?)?;
            let req: PublishNotificationRequest =
                serde_json::from_slice(&raw).map_err(|e| format!("parse publish json: {e}"))?;
            svc.publish_notification(req).and_then(|v| {
                serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        "set-panel" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let open = parse_bool_strict(require_arg(args, "--open")?, "--open")?;
            svc.set_panel_open(caller, principal, open).and_then(|v| {
                serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        "set-protection" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let lock_screen = parse_bool_strict(
                arg_val(args, "--lock-screen").unwrap_or("false"),
                "--lock-screen",
            )?;
            let screen_share = parse_bool_strict(
                arg_val(args, "--screen-share").unwrap_or("false"),
                "--screen-share",
            )?;
            let fullscreen = parse_bool_strict(
                arg_val(args, "--fullscreen").unwrap_or("false"),
                "--fullscreen",
            )?;
            let dnd_global = parse_bool_strict(
                arg_val(args, "--dnd-global").unwrap_or("false"),
                "--dnd-global",
            )?;
            let mut dnd_workspaces = BTreeSet::new();
            if let Some(ws) = arg_val(args, "--dnd-workspaces") {
                if !ws.is_empty() {
                    for seg in ws.split(',') {
                        dnd_workspaces.insert(seg.to_string());
                    }
                }
            }
            let max_retained_count = match arg_val(args, "--max-retained") {
                Some(s) => Some(s.parse().map_err(|_| "invalid --max-retained".to_string())?),
                None => None,
            };
            let max_retention_age_ms = match arg_val(args, "--max-age-ms") {
                Some(s) => Some(s.parse().map_err(|_| "invalid --max-age-ms".to_string())?),
                None => None,
            };
            svc.set_protection_mode(
                caller,
                principal,
                ProtectionMode {
                    lock_screen,
                    screen_share,
                    fullscreen,
                    dnd_global,
                    dnd_workspaces,
                },
                max_retained_count,
                max_retention_age_ms,
            )
            .and_then(|v| {
                serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        "list-view" => {
            let principal = require_arg(args, "--principal")?;
            let workspace = arg_val(args, "--workspace");
            let unread_only = parse_bool_strict(
                arg_val(args, "--unread-only").unwrap_or("false"),
                "--unread-only",
            )?;
            svc.list_view(principal, workspace, unread_only)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "clear" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let scope = require_arg(args, "--scope")?;
            let now_ts: u64 = require_arg(args, "--now-ms")?
                .parse()
                .map_err(|_| "invalid --now-ms".to_string())?;
            let filter = match scope {
                "all" => ClearFilter::All,
                "unread" => ClearFilter::Unread,
                "workspace" => ClearFilter::Workspace {
                    workspace_id: require_arg(args, "--workspace")?.to_string(),
                },
                "event" => ClearFilter::EventId {
                    event_id: require_arg(args, "--event-id")?.to_string(),
                },
                other => return Err(format!("invalid --scope `{other}`")),
            };
            svc.clear_notifications(caller, principal, filter, now_ts)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "undo-clear" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let batch_id = require_arg(args, "--batch-id")?;
            let now_ts: u64 = require_arg(args, "--now-ms")?
                .parse()
                .map_err(|_| "invalid --now-ms".to_string())?;
            svc.undo_clear(caller, principal, batch_id, now_ts)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "upsert-task" => {
            let raw = read_bounded_json_file(require_arg(args, "--request-json")?)?;
            let req: UpsertTaskRequest =
                serde_json::from_slice(&raw).map_err(|e| format!("parse task json: {e}"))?;
            svc.upsert_task_summary(req).and_then(|v| {
                serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        "return-to-task" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let provider = require_arg(args, "--provider")?;
            let task_id = require_arg(args, "--task-id")?;
            svc.return_to_task(caller, principal, provider, task_id)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "cancel-task" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let provider = require_arg(args, "--provider")?;
            let task_id = require_arg(args, "--task-id")?;
            let grant = parse_bool_strict(require_arg(args, "--grant")?, "--grant")?;
            svc.cancel_task(caller, principal, provider, task_id, grant)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "schedule-reminder" => {
            let raw = read_bounded_json_file(require_arg(args, "--request-json")?)?;
            let req: ScheduleReminderRequest =
                serde_json::from_slice(&raw).map_err(|e| format!("parse reminder json: {e}"))?;
            svc.schedule_reminder(req).and_then(|v| {
                serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        "evaluate-due" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let now_utc: u64 = require_arg(args, "--now-utc-ms")?
                .parse()
                .map_err(|_| "invalid --now-utc-ms".to_string())?;
            let tz = match arg_val(args, "--tz-offset") {
                Some(s) => Some(s.parse().map_err(|_| "invalid --tz-offset".to_string())?),
                None => None,
            };
            svc.evaluate_due_reminders(caller, principal, now_utc, tz)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "snooze-reminder" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let provider = require_arg(args, "--provider")?;
            let object_id = require_arg(args, "--object-id")?;
            let now_utc: u64 = require_arg(args, "--now-utc-ms")?
                .parse()
                .map_err(|_| "invalid --now-utc-ms".to_string())?;
            let until_utc: u64 = require_arg(args, "--until-utc-ms")?
                .parse()
                .map_err(|_| "invalid --until-utc-ms".to_string())?;
            svc.snooze_reminder(caller, principal, provider, object_id, now_utc, until_utc)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "reschedule-reminder" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let provider = require_arg(args, "--provider")?;
            let object_id = require_arg(args, "--object-id")?;
            let ver: u64 = require_arg(args, "--version")?
                .parse()
                .map_err(|_| "invalid --version".to_string())?;
            let fire_at: u64 = require_arg(args, "--fire-at-utc-ms")?
                .parse()
                .map_err(|_| "invalid --fire-at-utc-ms".to_string())?;
            svc.reschedule_reminder(caller, principal, provider, object_id, ver, fire_at)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "delete-reminder" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let provider = require_arg(args, "--provider")?;
            let object_id = require_arg(args, "--object-id")?;
            let ver: u64 = require_arg(args, "--version")?
                .parse()
                .map_err(|_| "invalid --version".to_string())?;
            svc.delete_reminder(caller, principal, provider, object_id, ver)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| NotificationsError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        _ => return Err(format!("unknown --acs-notifications-op `{op}`")),
    };

    match res {
        Ok(v) => {
            println!(
                "{}",
                serde_json::to_string_pretty(&v).map_err(|e| e.to_string())?
            );
            Ok(())
        }
        Err(e) => {
            eprintln!(
                "{}",
                serde_json::to_string(&e).unwrap_or_else(|_| e.to_string())
            );
            Err(e.to_string())
        }
    }
}

pub fn run_notifications_verify_cli(args: &[String]) -> Result<(), String> {
    let work_dir = PathBuf::from(require_arg(args, "--work-dir")?);
    validate_path_no_symlinks_to_leaf(&work_dir, "work_dir").map_err(|e| e.to_string())?;
    ensure_private_dir_step_by_step(&work_dir, "work_dir").map_err(|e| e.to_string())?;
    let svc = NotificationsService::new(work_dir.join("state"));

    let p = svc
        .publish_notification(PublishNotificationRequest {
            caller: "auto-music".into(),
            principal: "u1".into(),
            event_id: "ev-1".into(),
            workspace_id: "ws-1".into(),
            app_id: "auto-music".into(),
            source_kind: NotificationSourceKind::App,
            title: "Empty Library".into(),
            body: "No tracks found".into(),
            mandatory: false,
            no_persist: false,
            created_at_ms: 10_000,
            return_route: None,
        })
        .map_err(|e| e.to_string())?;
    if p.unread_count != 1 {
        return Err("expected unread_count == 1".into());
    }
    let view = svc
        .set_panel_open("shell-notifications", "u1", true)
        .map_err(|e| e.to_string())?;
    if !view.panel_open || view.unread_count != 1 {
        return Err("opening panel must not clear unread".into());
    }

    svc.upsert_task_summary(UpsertTaskRequest {
        caller: "auto-get".into(),
        principal: "u1".into(),
        provider: "auto-get".into(),
        task_id: "t-42".into(),
        workspace_id: "ws-1".into(),
        title: "Download ISO".into(),
        state: TaskLifecycleState::Running,
        progress_pct: 50,
        update_seq: 1,
        provider_available: true,
        cancel_supported: true,
        updated_at_ms: 10_100,
    })
    .map_err(|e| e.to_string())?;
    svc.upsert_task_summary(UpsertTaskRequest {
        caller: "auto-man".into(),
        principal: "u1".into(),
        provider: "auto-man".into(),
        task_id: "t-42".into(),
        workspace_id: "ws-1".into(),
        title: "Install AutoEdit".into(),
        state: TaskLifecycleState::Running,
        progress_pct: 30,
        update_seq: 1,
        provider_available: true,
        cancel_supported: true,
        updated_at_ms: 10_200,
    })
    .map_err(|e| e.to_string())?;

    svc.schedule_reminder(ScheduleReminderRequest {
        caller: "012-clock".into(),
        principal: "u1".into(),
        provider: "012-clock".into(),
        object_id: "alarm-1".into(),
        workspace_id: "ws-1".into(),
        label: "Wake up".into(),
        object_version: 1,
        fire_at_utc_ms: 20_000,
        tz_offset_minutes: 480,
    })
    .map_err(|e| e.to_string())?;
    let due1 = svc
        .evaluate_due_reminders("012-clock", "u1", 25_000, Some(-300))
        .map_err(|e| e.to_string())?;
    let due2 = svc
        .evaluate_due_reminders("012-clock", "u1", 26_000, Some(-300))
        .map_err(|e| e.to_string())?;
    if due1.fired.len() != 1 || !due2.fired.is_empty() {
        return Err("reminder must fire exactly once".into());
    }

    println!(
        "{}",
        serde_json::json!({
            "contract": ACS_NOTIFICATIONS_CONTRACT,
            "status": "ok",
            "tasks": svc.status().map_err(|e| e.to_string())?.task_count
        })
    );
    Ok(())
}

// ============================================================================
// Unit Tests
// ============================================================================

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn acs07_notifications_watermark_undo_anti_spoof_and_dnd_redaction() {
        let dir = std::env::temp_dir().join(format!(
            "acs-notif-u1-{}-{}",
            std::process::id(),
            TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        let svc = NotificationsService::new(dir.clone());

        let spoof = svc.publish_notification(PublishNotificationRequest {
            caller: "auto-music".into(),
            principal: "alice".into(),
            event_id: "spoof-1".into(),
            workspace_id: "ws-1".into(),
            app_id: "auto-music".into(),
            source_kind: NotificationSourceKind::System,
            title: "Fake System".into(),
            body: "SECRET_SPOOF".into(),
            mandatory: false,
            no_persist: false,
            created_at_ms: 1000,
            return_route: None,
        });
        assert!(matches!(
            spoof,
            Err(NotificationsError::IdentitySpoofDenied { .. })
        ));
        assert!(!dir.exists());

        for i in 1..=2 {
            svc.publish_notification(PublishNotificationRequest {
                caller: "auto-music".into(),
                principal: "alice".into(),
                event_id: format!("ev-{i}"),
                workspace_id: "ws-1".into(),
                app_id: "auto-music".into(),
                source_kind: NotificationSourceKind::App,
                title: format!("Title {i}"),
                body: format!("SENSITIVE_BODY_{i}"),
                mandatory: false,
                no_persist: false,
                created_at_ms: 1000 + i * 10,
                return_route: None,
            })
            .unwrap();
        }
        let open_v = svc.set_panel_open("shell-notifications", "alice", true).unwrap();
        assert_eq!(open_v.unread_count, 2);

        let clr = svc
            .clear_notifications("shell-notifications", "alice", ClearFilter::All, 2000)
            .unwrap();
        assert_eq!(clr.cleared_count, 2);
        assert_eq!(clr.provider_cancel_calls, 0);
        assert!(matches!(
            svc.publish_notification(PublishNotificationRequest {
                caller: "auto-music".into(),
                principal: "alice".into(),
                event_id: "ev-1".into(),
                workspace_id: "ws-1".into(),
                app_id: "auto-music".into(),
                source_kind: NotificationSourceKind::App,
                title: "Replay".into(),
                body: "Nope".into(),
                mandatory: false,
                no_persist: false,
                created_at_ms: 2100,
                return_route: None,
            }),
            Err(NotificationsError::EventAlreadyCleared { .. })
        ));
        svc.publish_notification(PublishNotificationRequest {
            caller: "auto-music".into(),
            principal: "alice".into(),
            event_id: "ev-3".into(),
            workspace_id: "ws-1".into(),
            app_id: "auto-music".into(),
            source_kind: NotificationSourceKind::App,
            title: "New Arrival".into(),
            body: "Keep me".into(),
            mandatory: false,
            no_persist: false,
            created_at_ms: 2200,
            return_route: None,
        })
        .unwrap();
        let undo = svc
            .undo_clear(
                "shell-notifications",
                "alice",
                clr.batch_id.as_deref().unwrap(),
                2500,
            )
            .unwrap();
        assert_eq!(undo.restored_count, 2);
        assert_eq!(undo.total_count, 3);

        svc.set_protection_mode(
            "desktop-host",
            "alice",
            ProtectionMode {
                lock_screen: true,
                ..Default::default()
            },
            None,
            None,
        )
        .unwrap();
        let lv = svc.list_view("alice", None, false).unwrap();
        assert!(lv
            .items
            .iter()
            .all(|i| i.display_body == "[Redacted]" && i.banner_suppressed && !i.steals_focus));

        let audit_raw = serde_json::to_string(&svc.audit_tail(50).unwrap()).unwrap();
        assert!(!audit_raw.contains("SENSITIVE_BODY"));

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs07_tasks_collision_auth_cancel_and_reminders_tz_sleep_reschedule() {
        let dir = std::env::temp_dir().join(format!(
            "acs-notif-u2-{}-{}",
            std::process::id(),
            TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        let svc = NotificationsService::new(dir.clone());

        svc.upsert_task_summary(UpsertTaskRequest {
            caller: "auto-get".into(),
            principal: "alice".into(),
            provider: "auto-get".into(),
            task_id: "same-1".into(),
            workspace_id: "ws-1".into(),
            title: "Download".into(),
            state: TaskLifecycleState::Running,
            progress_pct: 60,
            update_seq: 2,
            provider_available: true,
            cancel_supported: true,
            updated_at_ms: 1000,
        })
        .unwrap();
        let stale = svc
            .upsert_task_summary(UpsertTaskRequest {
                caller: "auto-get".into(),
                principal: "alice".into(),
                provider: "auto-get".into(),
                task_id: "same-1".into(),
                workspace_id: "ws-1".into(),
                title: "Download".into(),
                state: TaskLifecycleState::Running,
                progress_pct: 10,
                update_seq: 1,
                provider_available: true,
                cancel_supported: true,
                updated_at_ms: 900,
            })
            .unwrap();
        assert!(stale.ignored_stale && stale.progress_pct == 60);

        assert!(matches!(
            svc.cancel_task("shell-notifications", "alice", "auto-get", "same-1", false),
            Err(NotificationsError::CancelUnauthorized { .. })
        ));
        assert_eq!(svc.status().unwrap().provider_cancel_calls, 0);

        let c = svc
            .cancel_task("shell-notifications", "alice", "auto-get", "same-1", true)
            .unwrap();
        assert_eq!(c.provider_cancel_calls, 1);

        assert!(matches!(
            svc.schedule_reminder(ScheduleReminderRequest {
                caller: "shell-notifications".into(),
                principal: "alice".into(),
                provider: "012-clock".into(),
                object_id: "fake".into(),
                workspace_id: "ws-1".into(),
                label: "Fake".into(),
                object_version: 1,
                fire_at_utc_ms: 5000,
                tz_offset_minutes: 0,
            }),
            Err(NotificationsError::ProviderNotAllowed { .. })
        ));

        svc.schedule_reminder(ScheduleReminderRequest {
            caller: "016-calendar".into(),
            principal: "alice".into(),
            provider: "016-calendar".into(),
            object_id: "mtg-1".into(),
            workspace_id: "ws-1".into(),
            label: "Standup".into(),
            object_version: 1,
            fire_at_utc_ms: 10_000,
            tz_offset_minutes: 480,
        })
        .unwrap();
        svc.reschedule_reminder("016-calendar", "alice", "016-calendar", "mtg-1", 2, 20_000)
            .unwrap();
        let d_old = svc
            .evaluate_due_reminders("016-calendar", "alice", 15_000, Some(-480))
            .unwrap();
        assert!(d_old.fired.is_empty());
        let d_new = svc
            .evaluate_due_reminders("016-calendar", "alice", 25_000, Some(-480))
            .unwrap();
        assert_eq!(d_new.fired.len(), 1);
        assert_eq!(d_new.fired[0].object_version, 2);

        svc.schedule_reminder(ScheduleReminderRequest {
            caller: "013-todo".into(),
            principal: "alice".into(),
            provider: "013-todo".into(),
            object_id: "todo-1".into(),
            workspace_id: "ws-1".into(),
            label: "Pay bill".into(),
            object_version: 1,
            fire_at_utc_ms: 30_000,
            tz_offset_minutes: 0,
        })
        .unwrap();
        svc.delete_reminder("013-todo", "alice", "013-todo", "todo-1", 2)
            .unwrap();
        let d_del = svc
            .evaluate_due_reminders("013-todo", "alice", 40_000, None)
            .unwrap();
        assert!(d_del.fired.is_empty());

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs07_review_hardening_principal_isolation_long_task_authz_and_zero_disk_ephemeral() {
        let dir = std::env::temp_dir().join(format!(
            "acs-notif-u3-{}-{}",
            std::process::id(),
            TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        let svc = NotificationsService::new(dir.clone());

        // P1-7: no_persist on non-existent dir writes ZERO files/dirs!
        let eph = svc
            .publish_notification(PublishNotificationRequest {
                caller: "017-chat".into(),
                principal: "alice".into(),
                event_id: "otp-1".into(),
                workspace_id: "ws-1".into(),
                app_id: "017-chat".into(),
                source_kind: NotificationSourceKind::App,
                title: "OTP".into(),
                body: "123456".into(),
                mandatory: false,
                no_persist: true,
                created_at_ms: 1000,
                return_route: None,
            })
            .unwrap();
        assert!(!eph.persisted);
        assert!(!dir.exists());

        // P0-1: alice & bob share same event_id independently; bob future timestamp does NOT wipe alice!
        svc.publish_notification(PublishNotificationRequest {
            caller: "auto-music".into(),
            principal: "alice".into(),
            event_id: "shared-1".into(),
            workspace_id: "ws-1".into(),
            app_id: "auto-music".into(),
            source_kind: NotificationSourceKind::App,
            title: "Alice".into(),
            body: "A".into(),
            mandatory: false,
            no_persist: false,
            created_at_ms: 10_000,
            return_route: None,
        })
        .unwrap();
        svc.publish_notification(PublishNotificationRequest {
            caller: "auto-music".into(),
            principal: "bob".into(),
            event_id: "shared-1".into(),
            workspace_id: "ws-1".into(),
            app_id: "auto-music".into(),
            source_kind: NotificationSourceKind::App,
            title: "Bob".into(),
            body: "B".into(),
            mandatory: false,
            no_persist: false,
            created_at_ms: 1_000_000_000_000,
            return_route: None,
        })
        .unwrap();
        assert_eq!(svc.list_view("alice", None, false).unwrap().items.len(), 1);

        // P0-2 & P2-8: 55-char task_id terminal succeeds & is irreversible; both principals notified!
        let long_id = "t".repeat(55);
        let t_a = svc
            .upsert_task_summary(UpsertTaskRequest {
                caller: "auto-get".into(),
                principal: "alice".into(),
                provider: "auto-get".into(),
                task_id: long_id.clone(),
                workspace_id: "ws-1".into(),
                title: "Done A".into(),
                state: TaskLifecycleState::Succeeded,
                progress_pct: 100,
                update_seq: 1,
                provider_available: true,
                cancel_supported: true,
                updated_at_ms: 11_000,
            })
            .unwrap();
        assert!(t_a.terminal_notification_emitted);
        let t_b = svc
            .upsert_task_summary(UpsertTaskRequest {
                caller: "auto-get".into(),
                principal: "bob".into(),
                provider: "auto-get".into(),
                task_id: long_id.clone(),
                workspace_id: "ws-1".into(),
                title: "Done B".into(),
                state: TaskLifecycleState::Succeeded,
                progress_pct: 100,
                update_seq: 1,
                provider_available: true,
                cancel_supported: true,
                updated_at_ms: 11_000,
            })
            .unwrap();
        assert!(t_b.terminal_notification_emitted);
        // Terminal -> Running rejected as stale
        let rev = svc
            .upsert_task_summary(UpsertTaskRequest {
                caller: "auto-get".into(),
                principal: "alice".into(),
                provider: "auto-get".into(),
                task_id: long_id,
                workspace_id: "ws-1".into(),
                title: "Revert".into(),
                state: TaskLifecycleState::Running,
                progress_pct: 50,
                update_seq: 2,
                provider_available: true,
                cancel_supported: true,
                updated_at_ms: 12_000,
            })
            .unwrap();
        assert!(rev.ignored_stale && rev.state == TaskLifecycleState::Succeeded);

        // P0-3: app caller rejected from clear, snooze, evaluate-due, and spoofing task_provider
        assert!(matches!(
            svc.clear_notifications("auto-music", "alice", ClearFilter::All, 15_000),
            Err(NotificationsError::CallerUnauthorized { .. })
        ));
        assert!(matches!(
            svc.evaluate_due_reminders("auto-music", "alice", 99_999, None),
            Err(NotificationsError::CallerUnauthorized { .. })
        ));
        assert!(matches!(
            svc.publish_notification(PublishNotificationRequest {
                caller: "auto-music".into(),
                principal: "alice".into(),
                event_id: "sp-tp".into(),
                workspace_id: "ws-1".into(),
                app_id: "auto-music".into(),
                source_kind: NotificationSourceKind::TaskProvider,
                title: "Spoof".into(),
                body: "Spoof".into(),
                mandatory: false,
                no_persist: false,
                created_at_ms: 15_000,
                return_route: None,
            }),
            Err(NotificationsError::IdentitySpoofDenied { .. })
        ));

        // P1-4: schedule_reminder cannot resurrect deleted reminder
        svc.schedule_reminder(ScheduleReminderRequest {
            caller: "013-todo".into(),
            principal: "alice".into(),
            provider: "013-todo".into(),
            object_id: "del-1".into(),
            workspace_id: "ws-1".into(),
            label: "Del".into(),
            object_version: 1,
            fire_at_utc_ms: 50_000,
            tz_offset_minutes: 0,
        })
        .unwrap();
        svc.delete_reminder("013-todo", "alice", "013-todo", "del-1", 2)
            .unwrap();
        assert!(matches!(
            svc.schedule_reminder(ScheduleReminderRequest {
                caller: "013-todo".into(),
                principal: "alice".into(),
                provider: "013-todo".into(),
                object_id: "del-1".into(),
                workspace_id: "ws-1".into(),
                label: "Resurrect".into(),
                object_version: 1,
                fire_at_utc_ms: 50_000,
                tz_offset_minutes: 0,
            }),
            Err(NotificationsError::ReminderDeleted { .. })
        ));

        // P1-5: Same-timestamp clears generate distinct monotonic batch_ids across principals
        let c1 = svc
            .clear_notifications("shell-notifications", "alice", ClearFilter::All, 20_000)
            .unwrap();
        let c2 = svc
            .clear_notifications("shell-notifications", "bob", ClearFilter::All, 20_000)
            .unwrap();
        assert_ne!(c1.batch_id, c2.batch_id);

        // P2-9: Per-principal protection mode isolation
        svc.set_protection_mode(
            "desktop-host",
            "alice",
            ProtectionMode {
                lock_screen: true,
                ..Default::default()
            },
            None,
            None,
        )
        .unwrap();
        svc.set_protection_mode(
            "desktop-host",
            "bob",
            ProtectionMode::default(),
            None,
            None,
        )
        .unwrap();
        svc.undo_clear(
            "shell-notifications",
            "alice",
            c1.batch_id.as_deref().unwrap(),
            20_500,
        )
        .unwrap();
        assert!(svc
            .list_view("alice", None, false)
            .unwrap()
            .items
            .iter()
            .all(|i| i.display_body == "[Redacted]"));

        let _ = fs::remove_dir_all(&dir);
    }
}
