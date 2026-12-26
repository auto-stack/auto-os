//! PLAN-132 (ACS-03): Reusable scoped settings service (`acs.settings/1`).
//!
//! Design invariants:
//! - Shared settings modules (`desktop`, `reader`, `autoterm`, `notes`) are
//!   accessed identically by Settings Center (`os-config`) and each product's
//!   embedded settings page (`018-book-reader`, `auto-term`, `015-notes`).
//! - Field-level principal ACLs enforce read/write authorization fail-closed:
//!   unauthorized fields are never returned on read, never mutated on write,
//!   never emitted in change notifications to unauthorized callers, and never
//!   written to plaintext `.at` projections.
//! - Shared and restricted/private fields evolve on isolated revision lanes:
//!   private-only writes never bump shared revision/metadata, never touch
//!   `config.at`/`.at.bak`, never cause phantom `StrictCas` conflicts for
//!   shared callers, and never create sequence gaps in `events.jsonl`.
//! - Optimistic concurrency tracks bounded per-field revision history:
//!   conflicting writes return typed `RevisionConflict` with exact
//!   `base_value` / `current_value` / `proposed_value` (redacted for
//!   restricted fields) and zero disk mutation; `MergeDisjoint` merges
//!   non-overlapping edits inside the kernel advisory lock.
//! - Maintaining allowed local settings NEVER requires the target product to
//!   be running/online; writes persist atomically (`File::try_lock` +
//!   component-walked symlink checks + Unix `0o600` creation mode + `sync_all`
//!   + `rename` + `.bak` backup + rollback on partial failure).
//! - Both module lock and observer mutex are dropped BEFORE invoking observer
//!   callbacks (wrapped in `catch_unwind`), preventing self-deadlock and AB-BA
//!   lock inversions when observers call `read_module`/`subscribe`.

use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::{BTreeMap, BTreeSet};
use std::fmt;
use std::fs::{File, OpenOptions, TryLockError};
use std::io::{ErrorKind, Read, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const ACS_SETTINGS_CONTRACT: &str = "acs.settings/1";
const MAX_SETTINGS_FILE_BYTES: u64 = 256 * 1024;
const MAX_EVENT_LOG_ENTRIES: usize = 512;
const MAX_FIELD_HISTORY: usize = 32;
const MAX_OWNER_COORDS: usize = 64;
const DEFAULT_LOCK_TIMEOUT: Duration = Duration::from_secs(5);
static TMP_FILE_SEQ: AtomicU64 = AtomicU64::new(1);

// ---------------------------------------------------------------------------
// Schema & Field-Level ACL
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum FieldKind {
    String { max_len: usize },
    Enum { allowed: Vec<String> },
    Bool,
    Int { min: i64, max: i64 },
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct FieldRule {
    pub key: String,
    pub kind: FieldKind,
    pub default_value: Value,
    pub shared: bool,
    pub restricted: bool,
    pub read_principals: BTreeSet<String>,
    pub write_principals: BTreeSet<String>,
}

impl FieldRule {
    fn validate_value(&self, val: &Value) -> Result<(), String> {
        match &self.kind {
            FieldKind::String { max_len } => {
                let Some(s) = val.as_str() else {
                    return Err("expected string".to_string());
                };
                if s.len() > *max_len {
                    return Err(format!("string exceeds max_len {max_len}"));
                }
                if s.chars().any(|c| c.is_control()) {
                    return Err("string must not contain control characters".to_string());
                }
                Ok(())
            }
            FieldKind::Enum { allowed } => {
                let Some(s) = val.as_str() else {
                    return Err("expected enum string".to_string());
                };
                if !allowed.iter().any(|a| a == s) {
                    return Err(format!("value '{s}' not in allowed enum set"));
                }
                Ok(())
            }
            FieldKind::Bool => {
                if val.is_boolean() {
                    Ok(())
                } else {
                    Err("expected boolean".to_string())
                }
            }
            FieldKind::Int { min, max } => {
                let Some(n) = val.as_i64() else {
                    return Err("expected integer".to_string());
                };
                if n < *min || n > *max {
                    return Err(format!("integer {n} out of range {min}..={max}"));
                }
                Ok(())
            }
        }
    }

    pub fn can_read(&self, principal: &str) -> bool {
        self.read_principals.contains(principal)
    }

    pub fn can_write(&self, principal: &str) -> bool {
        self.write_principals.contains(principal)
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ModuleSchema {
    pub id: String,
    pub target_product: String,
    pub atom_file: String,
    pub atom_root: String,
    pub fields: BTreeMap<String, FieldRule>,
}

impl ModuleSchema {
    fn caller_can_read_restricted(&self, principal: &str) -> bool {
        self.fields
            .values()
            .any(|r| r.restricted && r.can_read(principal))
    }
}

fn principals(list: &[&str]) -> BTreeSet<String> {
    list.iter().map(|s| (*s).to_string()).collect()
}

fn rule(
    key: &str,
    kind: FieldKind,
    default_value: Value,
    shared: bool,
    restricted: bool,
    read: &[&str],
    write: &[&str],
) -> (String, FieldRule) {
    (
        key.to_string(),
        FieldRule {
            key: key.to_string(),
            kind,
            default_value,
            shared,
            restricted,
            read_principals: principals(read),
            write_principals: principals(write),
        },
    )
}

pub fn builtin_module_schemas() -> BTreeMap<String, ModuleSchema> {
    let mut modules = BTreeMap::new();

    // 1. Desktop shared preferences (`apps/desktop/config.at`)
    modules.insert(
        "desktop".to_string(),
        ModuleSchema {
            id: "desktop".to_string(),
            target_product: "desktop-host".to_string(),
            atom_file: "apps/desktop/config.at".to_string(),
            atom_root: "desktop".to_string(),
            fields: BTreeMap::from([
                rule(
                    "theme_family",
                    FieldKind::Enum {
                        allowed: vec!["Auto".into(), "Solarized".into()],
                    },
                    Value::String("Auto".into()),
                    true,
                    false,
                    &["os-config", "desktop-host", "018-book-reader", "015-notes", "auto-term"],
                    &["os-config", "desktop-host"],
                ),
                rule(
                    "theme_mode",
                    FieldKind::Enum {
                        allowed: vec!["light".into(), "dark".into(), "system".into()],
                    },
                    Value::String("system".into()),
                    true,
                    false,
                    &["os-config", "desktop-host", "018-book-reader", "015-notes", "auto-term"],
                    &["os-config", "desktop-host"],
                ),
                rule(
                    "dock_position",
                    FieldKind::Enum {
                        allowed: vec!["bottom".into(), "top".into()],
                    },
                    Value::String("bottom".into()),
                    true,
                    false,
                    &["os-config", "desktop-host"],
                    &["os-config", "desktop-host"],
                ),
                rule(
                    "transparency",
                    FieldKind::Enum {
                        allowed: vec!["off".into(), "low".into(), "high".into()],
                    },
                    Value::String("low".into()),
                    true,
                    false,
                    &["os-config", "desktop-host"],
                    &["os-config", "desktop-host"],
                ),
                rule(
                    "host_internal_salt",
                    FieldKind::String { max_len: 128 },
                    Value::String(String::new()),
                    false,
                    true,
                    &["desktop-host"],
                    &["desktop-host"],
                ),
            ]),
        },
    );

    // 2. Book Reader (`apps/reader/config.at`) — Settings Center + Embedded Page
    modules.insert(
        "reader".to_string(),
        ModuleSchema {
            id: "reader".to_string(),
            target_product: "018-book-reader".to_string(),
            atom_file: "apps/reader/config.at".to_string(),
            atom_root: "reader".to_string(),
            fields: BTreeMap::from([
                rule(
                    "font_size",
                    FieldKind::Int { min: 10, max: 48 },
                    Value::from(16),
                    true,
                    false,
                    &["os-config", "018-book-reader"],
                    &["os-config", "018-book-reader"],
                ),
                rule(
                    "line_height_x10",
                    FieldKind::Int { min: 10, max: 30 },
                    Value::from(16),
                    true,
                    false,
                    &["os-config", "018-book-reader"],
                    &["os-config", "018-book-reader"],
                ),
                rule(
                    "reading_theme",
                    FieldKind::Enum {
                        allowed: vec!["follow".into(), "paper".into(), "sepia".into(), "dark".into()],
                    },
                    Value::String("follow".into()),
                    true,
                    false,
                    &["os-config", "018-book-reader"],
                    &["os-config", "018-book-reader"],
                ),
                rule(
                    "auto_sync_notes",
                    FieldKind::Bool,
                    Value::Bool(true),
                    true,
                    false,
                    &["os-config", "018-book-reader"],
                    &["os-config", "018-book-reader"],
                ),
                rule(
                    "library_private_token",
                    FieldKind::String { max_len: 128 },
                    Value::String(String::new()),
                    false,
                    true,
                    &["018-book-reader"],
                    &["018-book-reader"],
                ),
            ]),
        },
    );

    // 3. AutoTerm (`apps/autoterm/config.at`) — Second product consumer
    modules.insert(
        "autoterm".to_string(),
        ModuleSchema {
            id: "autoterm".to_string(),
            target_product: "auto-term".to_string(),
            atom_file: "apps/autoterm/config.at".to_string(),
            atom_root: "autoterm".to_string(),
            fields: BTreeMap::from([
                rule(
                    "font_size",
                    FieldKind::Int { min: 8, max: 36 },
                    Value::from(14),
                    true,
                    false,
                    &["os-config", "auto-term"],
                    &["os-config", "auto-term"],
                ),
                rule(
                    "scrollback_lines",
                    FieldKind::Int { min: 200, max: 50_000 },
                    Value::from(5000),
                    true,
                    false,
                    &["os-config", "auto-term"],
                    &["os-config", "auto-term"],
                ),
                rule(
                    "color_scheme",
                    FieldKind::Enum {
                        allowed: vec![
                            "follow".into(),
                            "solarized-dark".into(),
                            "solarized-light".into(),
                            "classic".into(),
                        ],
                    },
                    Value::String("follow".into()),
                    true,
                    false,
                    &["os-config", "auto-term"],
                    &["os-config", "auto-term"],
                ),
                rule(
                    "bell_visual",
                    FieldKind::Bool,
                    Value::Bool(true),
                    true,
                    false,
                    &["os-config", "auto-term"],
                    &["os-config", "auto-term"],
                ),
                rule(
                    "shell_priv_env_key",
                    FieldKind::String { max_len: 128 },
                    Value::String(String::new()),
                    false,
                    true,
                    &["auto-term"],
                    &["auto-term"],
                ),
            ]),
        },
    );

    // 4. Notes (`apps/notes/config.at`)
    modules.insert(
        "notes".to_string(),
        ModuleSchema {
            id: "notes".to_string(),
            target_product: "015-notes".to_string(),
            atom_file: "apps/notes/config.at".to_string(),
            atom_root: "notes".to_string(),
            fields: BTreeMap::from([
                rule(
                    "editor_font_size",
                    FieldKind::Int { min: 10, max: 36 },
                    Value::from(15),
                    true,
                    false,
                    &["os-config", "015-notes"],
                    &["os-config", "015-notes"],
                ),
                rule(
                    "auto_save_ms",
                    FieldKind::Int { min: 250, max: 60_000 },
                    Value::from(1500),
                    true,
                    false,
                    &["os-config", "015-notes"],
                    &["os-config", "015-notes"],
                ),
                rule(
                    "default_folder",
                    FieldKind::String { max_len: 128 },
                    Value::String("Inbox".into()),
                    true,
                    false,
                    &["os-config", "015-notes"],
                    &["os-config", "015-notes"],
                ),
                rule(
                    "local_encryption_key",
                    FieldKind::String { max_len: 128 },
                    Value::String(String::new()),
                    false,
                    true,
                    &["015-notes"],
                    &["015-notes"],
                ),
            ]),
        },
    );

    modules
}

// ---------------------------------------------------------------------------
// Data Models & Typed Errors
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ConflictPolicy {
    StrictCas,
    MergeDisjoint,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct FieldConflict {
    pub field: String,
    pub base_value: Option<Value>,
    pub current_value: Value,
    pub proposed_value: Value,
    pub current_writer: String,
    pub current_field_revision: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum SettingsError {
    InvalidPrincipal {
        detail: String,
    },
    UnknownModule {
        module: String,
    },
    UnknownField {
        module: String,
        field: String,
    },
    UnauthorizedField {
        module: String,
        field: String,
        principal: String,
        operation: String,
    },
    ValidationFailed {
        module: String,
        field: String,
        detail: String,
    },
    RevisionConflict {
        module: String,
        base_revision: u64,
        current_revision: u64,
        conflicts: Vec<FieldConflict>,
    },
    CorruptStore {
        module: String,
        detail: String,
    },
    LockTimeout {
        module: String,
    },
    IoError {
        detail: String,
    },
}

impl SettingsError {
    pub fn error_code(&self) -> &'static str {
        match self {
            SettingsError::InvalidPrincipal { .. } => "invalid_principal",
            SettingsError::UnknownModule { .. } => "unknown_module",
            SettingsError::UnknownField { .. } => "unknown_field",
            SettingsError::UnauthorizedField { .. } => "unauthorized_field",
            SettingsError::ValidationFailed { .. } => "validation_failed",
            SettingsError::RevisionConflict { .. } => "revision_conflict",
            SettingsError::CorruptStore { .. } => "corrupt_store",
            SettingsError::LockTimeout { .. } => "lock_timeout",
            SettingsError::IoError { .. } => "io_error",
        }
    }
}

impl fmt::Display for SettingsError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            SettingsError::InvalidPrincipal { detail } => write!(f, "invalid_principal: {detail}"),
            SettingsError::UnknownModule { module } => write!(f, "unknown_module: {module}"),
            SettingsError::UnknownField { module, field } => {
                write!(f, "unknown_field: {module}.{field}")
            }
            SettingsError::UnauthorizedField {
                module,
                field,
                principal,
                operation,
            } => write!(
                f,
                "unauthorized_field: principal '{principal}' denied {operation} on {module}.{field}"
            ),
            SettingsError::ValidationFailed {
                module,
                field,
                detail,
            } => write!(f, "validation_failed: {module}.{field}: {detail}"),
            SettingsError::RevisionConflict {
                module,
                base_revision,
                current_revision,
                conflicts,
            } => {
                let fields: Vec<&str> = conflicts.iter().map(|c| c.field.as_str()).collect();
                write!(
                    f,
                    "revision_conflict: module={module} base={base_revision} current={current_revision} fields=[{}]",
                    fields.join(",")
                )
            }
            SettingsError::CorruptStore { module, detail } => {
                write!(f, "corrupt_store: {module}: {detail}")
            }
            SettingsError::LockTimeout { module } => write!(f, "lock_timeout: {module}"),
            SettingsError::IoError { detail } => write!(f, "io_error: {detail}"),
        }
    }
}

impl std::error::Error for SettingsError {}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct PersistedModuleState {
    module_id: String,
    /// Shared-lane revision (incremented ONLY when non-restricted fields change).
    shared_revision: u64,
    /// Restricted-lane revision (incremented ONLY when restricted fields change).
    private_revision: u64,
    /// Combined owner revision visible to principals authorized to read restricted fields.
    owner_revision: u64,
    /// Maps owner_revision -> (shared_revision, private_revision) for exact conflict lookup.
    owner_rev_coords: BTreeMap<u64, (u64, u64)>,
    values: BTreeMap<String, Value>,
    /// Per-field lane revision (`shared_revision` for shared fields, `private_revision` for restricted).
    field_revisions: BTreeMap<String, u64>,
    field_writers: BTreeMap<String, String>,
    /// Bounded per-field history `(lane_rev, value)` for accurate multi-revision `base_value` lookup.
    field_history: BTreeMap<String, Vec<(u64, Value)>>,
    shared_updated_by: String,
    shared_updated_at_ms: u64,
    owner_updated_by: String,
    owner_updated_at_ms: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ModuleSnapshot {
    pub contract: String,
    pub module_id: String,
    pub target_product: String,
    pub principal: String,
    pub revision: u64,
    pub offline_maintenance_supported: bool,
    pub values: BTreeMap<String, Value>,
    pub field_revisions: BTreeMap<String, u64>,
    pub writable_fields: Vec<String>,
    pub redacted_field_count: usize,
    pub updated_by: String,
    pub updated_at_ms: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct WriteReceipt {
    pub contract: String,
    pub module_id: String,
    pub principal: String,
    pub previous_revision: u64,
    pub revision: u64,
    pub merged_disjoint: bool,
    pub changed_fields: Vec<String>,
    pub event_seq: u64,
    pub atom_file: String,
    pub backup_written: bool,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SettingsChangeEvent {
    pub seq: u64,
    pub module_id: String,
    pub revision: u64,
    pub writer: String,
    pub changed_fields: Vec<String>,
    pub timestamp_ms: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct PollResponse {
    pub contract: String,
    pub principal: String,
    pub cursor_seq: u64,
    pub events: Vec<SettingsChangeEvent>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct EffectiveFieldView {
    pub value: Value,
    pub source: String, // "default" | "shared" | "local_override"
    pub field_revision: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct EffectiveModuleView {
    pub contract: String,
    pub module_id: String,
    pub principal: String,
    pub revision: u64,
    pub fields: BTreeMap<String, EffectiveFieldView>,
}

type ObserverCallback = Arc<dyn Fn(&SettingsChangeEvent) + Send + Sync>;

struct RegisteredObserver {
    principal: String,
    callback: ObserverCallback,
}

// ---------------------------------------------------------------------------
// Safe File I/O, Component-Walked Symlink Checks & Kernel Advisory Locks
// ---------------------------------------------------------------------------

fn now_epoch_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

fn validate_principal(principal: &str) -> Result<String, SettingsError> {
    let trimmed = principal.trim();
    if trimmed.is_empty()
        || trimmed.len() > 64
        || !trimmed
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
    {
        return Err(SettingsError::InvalidPrincipal {
            detail: "principal must be 1..=64 ASCII [A-Za-z0-9._-]".to_string(),
        });
    }
    Ok(trimmed.to_string())
}

fn validate_safe_root_dir(root: &Path, label: &str) -> Result<(), SettingsError> {
    if root.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(SettingsError::IoError {
            detail: format!("{label} must not contain '..'"),
        });
    }
    match std::fs::symlink_metadata(root) {
        Ok(meta) => {
            if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                return Err(SettingsError::IoError {
                    detail: format!("{label} must be a regular directory (not a symlink)"),
                });
            }
            Ok(())
        }
        Err(e) if e.kind() == ErrorKind::NotFound => Ok(()),
        Err(e) => Err(SettingsError::IoError {
            detail: format!("stat {label}: {e}"),
        }),
    }
}

/// Validates `root` AND every intermediate component from `root` down to
/// `target`, rejecting any `..` traversal or symlink at any depth.
fn validate_path_no_symlinks(root: &Path, target: &Path, expect_dir_leaf: bool) -> Result<(), String> {
    if root.components().any(|c| matches!(c, Component::ParentDir))
        || target.components().any(|c| matches!(c, Component::ParentDir))
    {
        return Err("path must not contain '..'".to_string());
    }
    match std::fs::symlink_metadata(root) {
        Ok(meta) => {
            if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                return Err("config_root is a symlink or non-directory".to_string());
            }
        }
        Err(e) if e.kind() == ErrorKind::NotFound => {}
        Err(e) => return Err(format!("stat root failed: {e}")),
    }

    let rel = target
        .strip_prefix(root)
        .map_err(|_| "target path escapes config_root".to_string())?;
    let comps: Vec<Component<'_>> = rel.components().collect();
    let mut cur = root.to_path_buf();
    for (idx, comp) in comps.iter().enumerate() {
        let is_last = idx + 1 == comps.len();
        match comp {
            Component::Normal(seg) => cur.push(seg),
            Component::CurDir => continue,
            _ => return Err("invalid path component".to_string()),
        }
        match std::fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() {
                    return Err(format!("symlink rejected at '{}'", cur.display()));
                }
                if !is_last || expect_dir_leaf {
                    if !meta.file_type().is_dir() {
                        return Err(format!("non-directory intermediate at '{}'", cur.display()));
                    }
                } else if !meta.file_type().is_file() {
                    return Err(format!("non-regular file at '{}'", cur.display()));
                }
            }
            Err(e) if e.kind() == ErrorKind::NotFound => {
                // Remaining deeper segments don't exist yet; still reject any invalid components above
            }
            Err(e) => return Err(format!("stat '{}' failed: {e}", cur.display())),
        }
    }
    Ok(())
}

fn create_dir_all_safe(root: &Path, dir: &Path, private_mode: bool) -> Result<(), String> {
    validate_path_no_symlinks(root, dir, true)?;
    let rel = dir
        .strip_prefix(root)
        .map_err(|_| "dir escapes config_root".to_string())?;
    let mut cur = root.to_path_buf();
    if std::fs::symlink_metadata(&cur).is_err() {
        std::fs::create_dir(&cur).map_err(|e| format!("create root dir: {e}"))?;
    }
    for comp in rel.components() {
        let Component::Normal(seg) = comp else {
            continue;
        };
        cur.push(seg);
        match std::fs::symlink_metadata(&cur) {
            Ok(meta) => {
                if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
                    return Err(format!("symlink or non-dir at '{}'", cur.display()));
                }
            }
            Err(e) if e.kind() == ErrorKind::NotFound => {
                #[cfg(unix)]
                {
                    use std::os::unix::fs::DirBuilderExt;
                    let mut builder = std::fs::DirBuilder::new();
                    if private_mode {
                        builder.mode(0o700);
                    }
                    builder
                        .create(&cur)
                        .or_else(|err| {
                            if err.kind() == ErrorKind::AlreadyExists {
                                Ok(())
                            } else {
                                Err(err)
                            }
                        })
                        .map_err(|err| format!("create dir '{}': {err}", cur.display()))?;
                }
                #[cfg(not(unix))]
                {
                    let _ = private_mode;
                    std::fs::create_dir(&cur).or_else(|err| {
                        if err.kind() == ErrorKind::AlreadyExists {
                            Ok(())
                        } else {
                            Err(format!("create dir '{}': {err}", cur.display()))
                        }
                    })?;
                }
            }
            Err(e) => return Err(format!("stat dir '{}': {e}", cur.display())),
        }
    }
    #[cfg(unix)]
    if private_mode {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(dir, std::fs::Permissions::from_mode(0o700))
            .map_err(|e| format!("chmod 0700 '{}': {e}", dir.display()))?;
    }
    Ok(())
}

fn read_regular_file_bounded(root: &Path, path: &Path, max_bytes: u64) -> Result<Option<Vec<u8>>, String> {
    validate_path_no_symlinks(root, path, false)?;
    let meta = match std::fs::symlink_metadata(path) {
        Ok(m) => m,
        Err(e) if e.kind() == ErrorKind::NotFound => return Ok(None),
        Err(e) => return Err(format!("stat failed: {e}")),
    };
    if !meta.file_type().is_file() {
        return Err("target is symlink or non-regular file".to_string());
    }
    if meta.len() > max_bytes {
        return Err("file exceeds maximum allowed size".to_string());
    }
    let f = File::open(path).map_err(|e| format!("open failed: {e}"))?;
    let mut out = Vec::with_capacity(meta.len().min(max_bytes) as usize);
    f.take(max_bytes + 1)
        .read_to_end(&mut out)
        .map_err(|e| format!("read failed: {e}"))?;
    if out.len() as u64 > max_bytes {
        return Err("file exceeded maximum size during read".to_string());
    }
    Ok(Some(out))
}

fn atomic_write_file(root: &Path, path: &Path, bytes: &[u8], private_mode: bool) -> Result<(), String> {
    validate_path_no_symlinks(root, path, false)?;
    let parent = path
        .parent()
        .ok_or_else(|| "target path missing parent dir".to_string())?;
    create_dir_all_safe(root, parent, private_mode)?;
    validate_path_no_symlinks(root, path, false)?;

    let name = path
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("settings");
    let seq = TMP_FILE_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(
        ".{name}.tmp-{}-{}-{}",
        std::process::id(),
        now_epoch_ms(),
        seq
    ));
    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    if private_mode {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    #[cfg(not(unix))]
    let _ = private_mode;

    let mut f = opts.open(&tmp).map_err(|e| format!("create tmp: {e}"))?;
    #[cfg(unix)]
    if private_mode {
        use std::os::unix::fs::PermissionsExt;
        if let Err(e) = f.set_permissions(std::fs::Permissions::from_mode(0o600)) {
            drop(f);
            let _ = std::fs::remove_file(&tmp);
            return Err(format!("chmod 0600 tmp: {e}"));
        }
    }
    if let Err(e) = f.write_all(bytes).and_then(|_| f.sync_all()) {
        drop(f);
        let _ = std::fs::remove_file(&tmp);
        return Err(format!("write/sync tmp: {e}"));
    }
    drop(f);
    if let Err(e) = std::fs::rename(&tmp, path) {
        let _ = std::fs::remove_file(&tmp);
        return Err(format!("rename tmp: {e}"));
    }
    Ok(())
}

struct FileLockGuard {
    _file: File,
}

impl FileLockGuard {
    fn acquire(
        root: &Path,
        lock_path: &Path,
        timeout: Duration,
        module_label: &str,
    ) -> Result<Self, SettingsError> {
        validate_path_no_symlinks(root, lock_path, false)
            .map_err(|detail| SettingsError::IoError { detail })?;
        if let Some(parent) = lock_path.parent() {
            create_dir_all_safe(root, parent, true)
                .map_err(|detail| SettingsError::IoError { detail })?;
        }
        validate_path_no_symlinks(root, lock_path, false)
            .map_err(|detail| SettingsError::IoError { detail })?;
        let mut opts = OpenOptions::new();
        opts.read(true).write(true).create(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opts.mode(0o600);
        }
        let file = opts.open(lock_path).map_err(|e| SettingsError::IoError {
            detail: format!("open lock file: {e}"),
        })?;
        validate_path_no_symlinks(root, lock_path, false)
            .map_err(|detail| SettingsError::IoError { detail })?;
        let deadline = Instant::now() + timeout;
        loop {
            match file.try_lock() {
                Ok(()) => return Ok(Self { _file: file }),
                Err(TryLockError::WouldBlock) => {
                    if Instant::now() >= deadline {
                        return Err(SettingsError::LockTimeout {
                            module: module_label.to_string(),
                        });
                    }
                    std::thread::sleep(Duration::from_millis(10));
                }
                Err(TryLockError::Error(e)) => {
                    return Err(SettingsError::IoError {
                        detail: format!("lock error: {e}"),
                    });
                }
            }
        }
    }
}

fn format_atom_value(v: &Value) -> String {
    match v {
        Value::String(s) => {
            let escaped = s.replace('\\', "\\\\").replace('"', "\\\"");
            format!("\"{escaped}\"")
        }
        Value::Bool(b) => if *b { "true" } else { "false" }.to_string(),
        Value::Number(n) => n.to_string(),
        other => format!("\"{}\"", other.to_string().replace('"', "\\\"")),
    }
}

fn render_atom_projection(schema: &ModuleSchema, state: &PersistedModuleState) -> String {
    let mut out = String::new();
    out.push_str(&format!(
        "// Managed by {ACS_SETTINGS_CONTRACT} (rev={}, updated_by={})\n",
        state.shared_revision, state.shared_updated_by
    ));
    out.push_str(&format!("{} {{\n", schema.atom_root));
    for (k, rule) in &schema.fields {
        // Never project restricted/private fields into plaintext `.at` files
        if rule.restricted {
            continue;
        }
        let val = state.values.get(k).unwrap_or(&rule.default_value);
        out.push_str(&format!("    {k} : {}\n", format_atom_value(val)));
    }
    out.push_str("}\n");
    out
}

fn lookup_history_value(history: &[(u64, Value)], base_lane_rev: u64) -> Option<Value> {
    if base_lane_rev == 0 {
        return None;
    }
    let first = history.first()?;
    if first.0 > base_lane_rev {
        // History was truncated past base_lane_rev — never fabricate a stale base_value
        return None;
    }
    history
        .iter()
        .rev()
        .find(|(rev, _)| *rev <= base_lane_rev)
        .map(|(_, v)| v.clone())
}

// ---------------------------------------------------------------------------
// ACS-03 Settings Coordinator (`acs.settings/1`)
// ---------------------------------------------------------------------------

pub struct SettingsService {
    config_root: PathBuf,
    schemas: BTreeMap<String, ModuleSchema>,
    observers: Mutex<Vec<RegisteredObserver>>,
}

impl SettingsService {
    pub fn new(config_root: PathBuf) -> Result<Self, SettingsError> {
        validate_safe_root_dir(&config_root, "config_root")?;
        std::fs::create_dir_all(&config_root).map_err(|e| SettingsError::IoError {
            detail: format!("create config_root: {e}"),
        })?;
        // Re-check after creation in case of symlink race
        validate_safe_root_dir(&config_root, "config_root")?;
        Ok(Self {
            config_root,
            schemas: builtin_module_schemas(),
            observers: Mutex::new(Vec::new()),
        })
    }

    pub fn list_modules(&self, principal: &str) -> Result<Vec<serde_json::Value>, SettingsError> {
        let caller = validate_principal(principal)?;
        let mut out = Vec::new();
        for schema in self.schemas.values() {
            let readable: Vec<&String> = schema
                .fields
                .iter()
                .filter(|(_, r)| r.can_read(&caller))
                .map(|(k, _)| k)
                .collect();
            let writable: Vec<&String> = schema
                .fields
                .iter()
                .filter(|(_, r)| r.can_write(&caller))
                .map(|(k, _)| k)
                .collect();
            if !readable.is_empty() || !writable.is_empty() {
                out.push(serde_json::json!({
                    "id": schema.id,
                    "target_product": schema.target_product,
                    "atom_file": schema.atom_file,
                    "readable_fields": readable,
                    "writable_fields": writable,
                    "offline_maintenance_supported": true,
                }));
            }
        }
        Ok(out)
    }

    pub fn subscribe(
        &self,
        principal: &str,
        callback: impl Fn(&SettingsChangeEvent) + Send + Sync + 'static,
    ) -> Result<(), SettingsError> {
        let caller = validate_principal(principal)?;
        let mut guard = self.observers.lock().unwrap_or_else(|e| e.into_inner());
        guard.push(RegisteredObserver {
            principal: caller,
            callback: Arc::new(callback),
        });
        Ok(())
    }

    fn schema(&self, module_id: &str) -> Result<&ModuleSchema, SettingsError> {
        self.schemas
            .get(module_id)
            .ok_or_else(|| SettingsError::UnknownModule {
                module: module_id.to_string(),
            })
    }

    fn meta_dir(&self) -> PathBuf {
        self.config_root.join(".acs-settings")
    }

    fn module_state_path(&self, module_id: &str) -> PathBuf {
        self.meta_dir().join("modules").join(format!("{module_id}.json"))
    }

    fn module_lock_path(&self, module_id: &str) -> PathBuf {
        self.meta_dir().join("locks").join(format!("{module_id}.lock"))
    }

    fn events_lock_path(&self) -> PathBuf {
        self.meta_dir().join("locks").join("events.lock")
    }

    fn events_log_path(&self) -> PathBuf {
        self.meta_dir().join("events.jsonl")
    }

    fn atom_projection_path(&self, schema: &ModuleSchema) -> Result<PathBuf, SettingsError> {
        let rel = Path::new(&schema.atom_file);
        if rel.is_absolute() || rel.components().any(|c| matches!(c, Component::ParentDir)) {
            return Err(SettingsError::IoError {
                detail: format!("unsafe atom_file path '{}'", schema.atom_file),
            });
        }
        Ok(self.config_root.join(rel))
    }

    fn default_state(schema: &ModuleSchema) -> PersistedModuleState {
        let mut values = BTreeMap::new();
        let mut field_revisions = BTreeMap::new();
        let mut field_writers = BTreeMap::new();
        let mut field_history = BTreeMap::new();
        for (k, r) in &schema.fields {
            values.insert(k.clone(), r.default_value.clone());
            field_revisions.insert(k.clone(), 1);
            field_writers.insert(k.clone(), "default".to_string());
            field_history.insert(k.clone(), vec![(1, r.default_value.clone())]);
        }
        PersistedModuleState {
            module_id: schema.id.clone(),
            shared_revision: 1,
            private_revision: 1,
            owner_revision: 1,
            owner_rev_coords: BTreeMap::from([(1, (1, 1))]),
            values,
            field_revisions,
            field_writers,
            field_history,
            shared_updated_by: "default".to_string(),
            shared_updated_at_ms: 0,
            owner_updated_by: "default".to_string(),
            owner_updated_at_ms: 0,
        }
    }

    fn backup_corrupt_and_err(&self, path: &Path, module: &str, bytes: &[u8], detail: String) -> SettingsError {
        let corrupt_bak = PathBuf::from(format!("{}.corrupt.bak", path.display()));
        let _ = atomic_write_file(&self.config_root, &corrupt_bak, bytes, true);
        SettingsError::CorruptStore {
            module: module.to_string(),
            detail,
        }
    }

    fn load_state_locked(&self, schema: &ModuleSchema) -> Result<PersistedModuleState, SettingsError> {
        let path = self.module_state_path(&schema.id);
        let Some(bytes) = read_regular_file_bounded(&self.config_root, &path, MAX_SETTINGS_FILE_BYTES)
            .map_err(|detail| SettingsError::CorruptStore {
                module: schema.id.clone(),
                detail,
            })?
        else {
            return Ok(Self::default_state(schema));
        };
        let mut state: PersistedModuleState = match serde_json::from_slice(&bytes) {
            Ok(s) => s,
            Err(e) => {
                return Err(self.backup_corrupt_and_err(
                    &path,
                    &schema.id,
                    &bytes,
                    format!("invalid module JSON (backed up to .corrupt.bak): {e}"),
                ));
            }
        };
        if state.module_id != schema.id
            || state.shared_revision == 0
            || state.private_revision == 0
            || state.owner_revision == 0
        {
            return Err(self.backup_corrupt_and_err(
                &path,
                &schema.id,
                &bytes,
                "module_id or revision invariant violated".to_string(),
            ));
        }

        // Validate every persisted field value and field revision against schema (P2-1)
        for (k, r) in &schema.fields {
            if let Some(v) = state.values.get(k) {
                if let Err(err) = r.validate_value(v) {
                    return Err(self.backup_corrupt_and_err(
                        &path,
                        &schema.id,
                        &bytes,
                        format!("persisted field '{k}' failed validation: {err}"),
                    ));
                }
            }
            if let Some(&f_rev) = state.field_revisions.get(k) {
                let max_rev = if r.restricted {
                    state.private_revision
                } else {
                    state.shared_revision
                };
                if f_rev == 0 || f_rev > max_rev {
                    return Err(self.backup_corrupt_and_err(
                        &path,
                        &schema.id,
                        &bytes,
                        format!("persisted field '{k}' revision {f_rev} out of range 1..={max_rev}"),
                    ));
                }
            }
        }

        // Fill any newly-added schema defaults cleanly without overwriting persisted keys
        for (k, r) in &schema.fields {
            let val = state
                .values
                .entry(k.clone())
                .or_insert_with(|| r.default_value.clone())
                .clone();
            state.field_revisions.entry(k.clone()).or_insert(1);
            state
                .field_writers
                .entry(k.clone())
                .or_insert_with(|| "default".to_string());
            state
                .field_history
                .entry(k.clone())
                .or_insert_with(|| vec![(1, val)]);
        }
        state
            .owner_rev_coords
            .entry(state.owner_revision)
            .or_insert((state.shared_revision, state.private_revision));
        Ok(state)
    }

    /// Reads all caller-authorized fields of `module_id` (works identically
    /// whether the target product is online or offline).
    pub fn read_module(
        &self,
        principal: &str,
        module_id: &str,
    ) -> Result<ModuleSnapshot, SettingsError> {
        let caller = validate_principal(principal)?;
        let schema = self.schema(module_id)?;

        let has_any_read = schema.fields.values().any(|r| r.can_read(&caller));
        if !has_any_read {
            return Err(SettingsError::UnauthorizedField {
                module: module_id.to_string(),
                field: "*".to_string(),
                principal: caller,
                operation: "read".to_string(),
            });
        }

        let _lock = FileLockGuard::acquire(
            &self.config_root,
            &self.module_lock_path(module_id),
            DEFAULT_LOCK_TIMEOUT,
            module_id,
        )?;
        let state = self.load_state_locked(schema)?;

        let sees_restricted = schema.caller_can_read_restricted(&caller);
        let (visible_rev, updated_by, updated_at_ms) = if sees_restricted {
            (
                state.owner_revision,
                state.owner_updated_by,
                state.owner_updated_at_ms,
            )
        } else {
            (
                state.shared_revision,
                state.shared_updated_by,
                state.shared_updated_at_ms,
            )
        };

        let mut visible_values = BTreeMap::new();
        let mut visible_revs = BTreeMap::new();
        let mut writable_fields = Vec::new();
        let mut redacted_count = 0usize;

        for (k, rule) in &schema.fields {
            if rule.can_read(&caller) {
                let val = state
                    .values
                    .get(k)
                    .cloned()
                    .unwrap_or_else(|| rule.default_value.clone());
                let rev = state.field_revisions.get(k).copied().unwrap_or(1);
                visible_values.insert(k.clone(), val);
                visible_revs.insert(k.clone(), rev);
            } else {
                redacted_count += 1;
            }
            if rule.can_write(&caller) {
                writable_fields.push(k.clone());
            }
        }

        Ok(ModuleSnapshot {
            contract: ACS_SETTINGS_CONTRACT.to_string(),
            module_id: schema.id.clone(),
            target_product: schema.target_product.clone(),
            principal: caller,
            revision: visible_rev,
            offline_maintenance_supported: true,
            values: visible_values,
            field_revisions: visible_revs,
            writable_fields,
            redacted_field_count: redacted_count,
            updated_by,
            updated_at_ms,
        })
    }

    /// Reads an explicit list of fields fail-closed: if ANY requested field is
    /// unknown or unauthorized for `principal`, refuses with zero values returned.
    pub fn read_fields(
        &self,
        principal: &str,
        module_id: &str,
        fields: &[String],
    ) -> Result<ModuleSnapshot, SettingsError> {
        let caller = validate_principal(principal)?;
        let schema = self.schema(module_id)?;
        if fields.is_empty() {
            return Err(SettingsError::ValidationFailed {
                module: module_id.to_string(),
                field: "*".to_string(),
                detail: "fields list must be non-empty".to_string(),
            });
        }
        for key in fields {
            let rule = schema
                .fields
                .get(key)
                .ok_or_else(|| SettingsError::UnknownField {
                    module: module_id.to_string(),
                    field: key.clone(),
                })?;
            if !rule.can_read(&caller) {
                return Err(SettingsError::UnauthorizedField {
                    module: module_id.to_string(),
                    field: key.clone(),
                    principal: caller,
                    operation: "read".to_string(),
                });
            }
        }
        let full = self.read_module(&caller, module_id)?;
        let req_set: BTreeSet<&String> = fields.iter().collect();
        let filtered_values = full
            .values
            .into_iter()
            .filter(|(k, _)| req_set.contains(k))
            .collect();
        let filtered_revs = full
            .field_revisions
            .into_iter()
            .filter(|(k, _)| req_set.contains(k))
            .collect();
        Ok(ModuleSnapshot {
            values: filtered_values,
            field_revisions: filtered_revs,
            ..full
        })
    }

    /// Atomically applies `patch` under exclusive per-module kernel lock with
    /// strict field-level ACL, validation, revision conflict prompting, `.bak`
    /// backup, `.at` projection (shared fields only), rollback on partial
    /// persistence failure, and lock-free observer notification.
    pub fn write_patch(
        &self,
        principal: &str,
        module_id: &str,
        base_revision: u64,
        policy: ConflictPolicy,
        patch: BTreeMap<String, Value>,
    ) -> Result<WriteReceipt, SettingsError> {
        let caller = validate_principal(principal)?;
        let schema = self.schema(module_id)?;

        if patch.is_empty() {
            return Err(SettingsError::ValidationFailed {
                module: module_id.to_string(),
                field: "*".to_string(),
                detail: "patch must contain at least one field".to_string(),
            });
        }

        // 1. Fail-closed authorization & schema validation BEFORE acquiring lock
        let mut touches_shared = false;
        let mut touches_restricted = false;
        for (k, v) in &patch {
            let rule = schema
                .fields
                .get(k)
                .ok_or_else(|| SettingsError::UnknownField {
                    module: module_id.to_string(),
                    field: k.clone(),
                })?;
            if !rule.can_write(&caller) {
                return Err(SettingsError::UnauthorizedField {
                    module: module_id.to_string(),
                    field: k.clone(),
                    principal: caller,
                    operation: "write".to_string(),
                });
            }
            if let Err(detail) = rule.validate_value(v) {
                return Err(SettingsError::ValidationFailed {
                    module: module_id.to_string(),
                    field: k.clone(),
                    detail,
                });
            }
            if rule.restricted {
                touches_restricted = true;
            } else {
                touches_shared = true;
            }
        }

        let sees_restricted = schema.caller_can_read_restricted(&caller);

        // 2. Exclusive per-module kernel lock for atomic Read-Merge-Write
        let lock = FileLockGuard::acquire(
            &self.config_root,
            &self.module_lock_path(module_id),
            DEFAULT_LOCK_TIMEOUT,
            module_id,
        )?;
        let mut state = self.load_state_locked(schema)?;
        let caller_current_rev = if sees_restricted {
            state.owner_revision
        } else {
            state.shared_revision
        };

        // 3. Optimistic concurrency & conflict detection in caller's revision lane
        let mut merged_disjoint = false;
        if base_revision != caller_current_rev {
            if base_revision > caller_current_rev {
                return Err(SettingsError::RevisionConflict {
                    module: module_id.to_string(),
                    base_revision,
                    current_revision: caller_current_rev,
                    conflicts: Vec::new(),
                });
            }
            // Map caller's base_revision to (base_shared_rev, base_private_rev)
            let (base_shared_rev, base_private_rev) = if sees_restricted {
                if base_revision == 0 {
                    (0, 0)
                } else {
                    match state.owner_rev_coords.get(&base_revision).copied() {
                        Some(coords) => coords,
                        None => (0, 0),
                    }
                }
            } else {
                (base_revision, 0)
            };

            let mut conflicts = Vec::new();
            for (k, proposed) in &patch {
                let rule = &schema.fields[k];
                let f_rev = state.field_revisions.get(k).copied().unwrap_or(1);
                let base_lane_rev = if rule.restricted {
                    base_private_rev
                } else {
                    base_shared_rev
                };
                if f_rev > base_lane_rev || policy == ConflictPolicy::StrictCas {
                    let cur_val = state
                        .values
                        .get(k)
                        .cloned()
                        .unwrap_or_else(|| rule.default_value.clone());
                    let base_val = state
                        .field_history
                        .get(k)
                        .and_then(|h| lookup_history_value(h, base_lane_rev));
                    let cur_writer = state
                        .field_writers
                        .get(k)
                        .cloned()
                        .unwrap_or_else(|| "unknown".to_string());
                    // Never expose plaintext restricted values in conflict diagnostics
                    let (out_base, out_cur, out_prop) = if rule.restricted {
                        (
                            base_val.map(|_| Value::String("<redacted>".into())),
                            Value::String("<redacted>".into()),
                            Value::String("<redacted>".into()),
                        )
                    } else {
                        (base_val, cur_val, proposed.clone())
                    };
                    conflicts.push(FieldConflict {
                        field: k.clone(),
                        base_value: out_base,
                        current_value: out_cur,
                        proposed_value: out_prop,
                        current_writer: cur_writer,
                        current_field_revision: f_rev,
                    });
                }
            }
            if !conflicts.is_empty() {
                return Err(SettingsError::RevisionConflict {
                    module: module_id.to_string(),
                    base_revision,
                    current_revision: caller_current_rev,
                    conflicts,
                });
            }
            merged_disjoint = true;
        }

        // 4. Pre-validate downstream target paths before mutating any file on disk
        let state_path = self.module_state_path(module_id);
        let atom_path = self.atom_projection_path(schema)?;
        validate_path_no_symlinks(&self.config_root, &state_path, false)
            .map_err(|detail| SettingsError::IoError { detail })?;
        if touches_shared {
            validate_path_no_symlinks(&self.config_root, &atom_path, false)
                .map_err(|detail| SettingsError::IoError { detail })?;
            validate_path_no_symlinks(&self.config_root, &self.events_log_path(), false)
                .map_err(|detail| SettingsError::IoError { detail })?;
        }

        // Snapshot prior disk bytes for rollback on partial failure
        let old_state_bytes =
            read_regular_file_bounded(&self.config_root, &state_path, MAX_SETTINGS_FILE_BYTES)
                .map_err(|detail| SettingsError::IoError { detail })?;
        let old_atom_bytes = if touches_shared {
            read_regular_file_bounded(&self.config_root, &atom_path, MAX_SETTINGS_FILE_BYTES)
                .map_err(|detail| SettingsError::IoError { detail })?
        } else {
            None
        };

        // 5. Commit mutation in memory on isolated shared/private lanes
        let next_shared_rev = if touches_shared {
            state.shared_revision + 1
        } else {
            state.shared_revision
        };
        let next_private_rev = if touches_restricted {
            state.private_revision + 1
        } else {
            state.private_revision
        };
        let next_owner_rev = state.owner_revision + 1;
        let now_ms = now_epoch_ms();

        let mut changed_fields = Vec::new();
        let mut changed_shared_fields = Vec::new();
        for (k, v) in patch {
            let is_restricted = schema.fields[&k].restricted;
            let lane_rev = if is_restricted {
                next_private_rev
            } else {
                next_shared_rev
            };
            state.values.insert(k.clone(), v.clone());
            state.field_revisions.insert(k.clone(), lane_rev);
            state.field_writers.insert(k.clone(), caller.clone());
            let hist = state.field_history.entry(k.clone()).or_default();
            hist.push((lane_rev, v));
            if hist.len() > MAX_FIELD_HISTORY {
                let drain_n = hist.len() - MAX_FIELD_HISTORY;
                hist.drain(0..drain_n);
            }
            if !is_restricted {
                changed_shared_fields.push(k.clone());
            }
            changed_fields.push(k);
        }
        changed_fields.sort();
        changed_shared_fields.sort();

        state.shared_revision = next_shared_rev;
        state.private_revision = next_private_rev;
        state.owner_revision = next_owner_rev;
        state
            .owner_rev_coords
            .insert(next_owner_rev, (next_shared_rev, next_private_rev));
        while state.owner_rev_coords.len() > MAX_OWNER_COORDS {
            if let Some(&oldest) = state.owner_rev_coords.keys().next() {
                state.owner_rev_coords.remove(&oldest);
            }
        }
        if touches_shared {
            state.shared_updated_by = caller.clone();
            state.shared_updated_at_ms = now_ms;
        }
        state.owner_updated_by = caller.clone();
        state.owner_updated_at_ms = now_ms;

        // 6. Persist `<module>.json` (+ `.bak`), shared `.at` (+ `.at.bak`), and `events.jsonl`
        //    with full rollback if any step fails!
        let mut backup_written = false;
        if let Some(ref prev) = old_state_bytes {
            let bak_path = PathBuf::from(format!("{}.bak", state_path.display()));
            atomic_write_file(&self.config_root, &bak_path, prev, true)
                .map_err(|detail| SettingsError::IoError { detail })?;
            backup_written = true;
        }
        let state_bytes = serde_json::to_vec_pretty(&state).map_err(|e| SettingsError::IoError {
            detail: format!("serialize state: {e}"),
        })?;
        atomic_write_file(&self.config_root, &state_path, &state_bytes, true)
            .map_err(|detail| SettingsError::IoError { detail })?;

        let rollback_state = || {
            if let Some(ref prev) = old_state_bytes {
                let _ = atomic_write_file(&self.config_root, &state_path, prev, true);
            } else {
                let _ = std::fs::remove_file(&state_path);
            }
        };

        let mut atom_written = false;
        if touches_shared {
            if let Some(ref prev_atom) = old_atom_bytes {
                let atom_bak = PathBuf::from(format!("{}.bak", atom_path.display()));
                if let Err(detail) = atomic_write_file(&self.config_root, &atom_bak, prev_atom, false) {
                    rollback_state();
                    return Err(SettingsError::IoError { detail });
                }
                backup_written = true;
            }
            let atom_text = render_atom_projection(schema, &state);
            if let Err(detail) =
                atomic_write_file(&self.config_root, &atom_path, atom_text.as_bytes(), false)
            {
                rollback_state();
                return Err(SettingsError::IoError { detail });
            }
            atom_written = true;
        }

        let rollback_all = || {
            rollback_state();
            if atom_written {
                if let Some(ref prev_atom) = old_atom_bytes {
                    let _ = atomic_write_file(&self.config_root, &atom_path, prev_atom, false);
                } else {
                    let _ = std::fs::remove_file(&atom_path);
                }
            }
        };

        // Append ONLY shared-field events to `events.jsonl` so private-only writes
        // never create sequence gaps or side-channel leakage for unauthorized callers!
        let (event_seq, observer_event) = if touches_shared {
            let ev = match self.append_change_event(
                module_id,
                next_shared_rev,
                &caller,
                changed_shared_fields.clone(),
                now_ms,
            ) {
                Ok(ev) => ev,
                Err(err) => {
                    rollback_all();
                    return Err(err);
                }
            };
            // In-process observer event carries all changed_fields (filtered per observer principal)
            let full_ev = SettingsChangeEvent {
                seq: ev.seq,
                module_id: module_id.to_string(),
                revision: next_shared_rev,
                writer: caller.clone(),
                changed_fields: changed_fields.clone(),
                timestamp_ms: now_ms,
            };
            (ev.seq, full_ev)
        } else {
            // Private-only write: zero events.jsonl write; in-process restricted observers still notified
            let priv_ev = SettingsChangeEvent {
                seq: 0,
                module_id: module_id.to_string(),
                revision: next_owner_rev,
                writer: caller.clone(),
                changed_fields: changed_fields.clone(),
                timestamp_ms: now_ms,
            };
            (0, priv_ev)
        };

        // 7. Release exclusive module lock BEFORE notifying in-process observers (P1-1: zero deadlock!)
        drop(lock);
        self.notify_observers(schema, &observer_event);

        let receipt_rev = if sees_restricted {
            next_owner_rev
        } else {
            next_shared_rev
        };
        Ok(WriteReceipt {
            contract: ACS_SETTINGS_CONTRACT.to_string(),
            module_id: module_id.to_string(),
            principal: caller,
            previous_revision: caller_current_rev,
            revision: receipt_rev,
            merged_disjoint,
            changed_fields,
            event_seq,
            atom_file: schema.atom_file.clone(),
            backup_written,
        })
    }

    fn parse_events_strict(&self, path: &Path, bytes: &[u8]) -> Result<Vec<SettingsChangeEvent>, SettingsError> {
        let text = match std::str::from_utf8(bytes) {
            Ok(t) => t,
            Err(e) => {
                return Err(self.backup_corrupt_and_err(
                    path,
                    "events",
                    bytes,
                    format!("events.jsonl invalid UTF-8 (backed up to .corrupt.bak): {e}"),
                ));
            }
        };
        let mut events = Vec::new();
        for (idx, line) in text.lines().enumerate() {
            if line.trim().is_empty() {
                continue;
            }
            match serde_json::from_str::<SettingsChangeEvent>(line) {
                Ok(ev) => events.push(ev),
                Err(e) => {
                    return Err(self.backup_corrupt_and_err(
                        path,
                        "events",
                        bytes,
                        format!(
                            "events.jsonl malformed line {} (backed up to .corrupt.bak): {e}",
                            idx + 1
                        ),
                    ));
                }
            }
        }
        Ok(events)
    }

    fn append_change_event(
        &self,
        module_id: &str,
        revision: u64,
        writer: &str,
        changed_fields: Vec<String>,
        timestamp_ms: u64,
    ) -> Result<SettingsChangeEvent, SettingsError> {
        let _ev_lock = FileLockGuard::acquire(
            &self.config_root,
            &self.events_lock_path(),
            DEFAULT_LOCK_TIMEOUT,
            "events",
        )?;
        let path = self.events_log_path();
        let mut events = match read_regular_file_bounded(&self.config_root, &path, MAX_SETTINGS_FILE_BYTES) {
            Ok(Some(bytes)) => self.parse_events_strict(&path, &bytes)?,
            Ok(None) => Vec::new(),
            Err(detail) => {
                return Err(SettingsError::CorruptStore {
                    module: "events".to_string(),
                    detail,
                });
            }
        };
        let next_seq = events
            .iter()
            .map(|e| e.seq)
            .max()
            .map(|s| s + 1)
            .unwrap_or(1);
        let ev = SettingsChangeEvent {
            seq: next_seq,
            module_id: module_id.to_string(),
            revision,
            writer: writer.to_string(),
            changed_fields,
            timestamp_ms,
        };
        events.push(ev.clone());
        if events.len() > MAX_EVENT_LOG_ENTRIES {
            let drain_n = events.len() - MAX_EVENT_LOG_ENTRIES;
            events.drain(0..drain_n);
        }
        let mut buf = String::new();
        for item in &events {
            let line = serde_json::to_string(item).map_err(|e| SettingsError::IoError {
                detail: format!("serialize event: {e}"),
            })?;
            buf.push_str(&line);
            buf.push('\n');
        }
        atomic_write_file(&self.config_root, &path, buf.as_bytes(), true)
            .map_err(|detail| SettingsError::IoError { detail })?;
        Ok(ev)
    }

    fn filter_event_for_principal(
        schema: &ModuleSchema,
        principal: &str,
        ev: &SettingsChangeEvent,
    ) -> Option<SettingsChangeEvent> {
        let visible_fields: Vec<String> = ev
            .changed_fields
            .iter()
            .filter(|f| {
                schema
                    .fields
                    .get(*f)
                    .is_some_and(|rule| rule.can_read(principal))
            })
            .cloned()
            .collect();
        if visible_fields.is_empty() {
            return None;
        }
        Some(SettingsChangeEvent {
            seq: ev.seq,
            module_id: ev.module_id.clone(),
            revision: ev.revision,
            writer: ev.writer.clone(),
            changed_fields: visible_fields,
            timestamp_ms: ev.timestamp_ms,
        })
    }

    fn notify_observers(&self, schema: &ModuleSchema, ev: &SettingsChangeEvent) {
        // Snapshot (principal, Arc<callback>) and drop Mutex BEFORE invoking callbacks (P1-1)
        let snapshot: Vec<(String, ObserverCallback)> = {
            let guard = self.observers.lock().unwrap_or_else(|e| e.into_inner());
            guard
                .iter()
                .map(|o| (o.principal.clone(), Arc::clone(&o.callback)))
                .collect()
        };
        for (principal, cb) in snapshot {
            if let Some(filtered) = Self::filter_event_for_principal(schema, &principal, ev) {
                let _ = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                    (cb)(&filtered);
                }));
            }
        }
    }

    /// Polls change events after `since_seq`, strictly filtered to modules and
    /// fields `principal` is authorized to read (zero side-channel leakage of
    /// private/restricted writes).
    pub fn poll_changes(
        &self,
        principal: &str,
        since_seq: u64,
    ) -> Result<PollResponse, SettingsError> {
        let caller = validate_principal(principal)?;
        let _ev_lock = FileLockGuard::acquire(
            &self.config_root,
            &self.events_lock_path(),
            DEFAULT_LOCK_TIMEOUT,
            "events",
        )?;
        let path = self.events_log_path();
        let Some(bytes) = read_regular_file_bounded(&self.config_root, &path, MAX_SETTINGS_FILE_BYTES)
            .map_err(|detail| SettingsError::CorruptStore {
                module: "events".to_string(),
                detail,
            })?
        else {
            return Ok(PollResponse {
                contract: ACS_SETTINGS_CONTRACT.to_string(),
                principal: caller,
                cursor_seq: since_seq,
                events: Vec::new(),
            });
        };
        let events = self.parse_events_strict(&path, &bytes)?;
        let mut visible = Vec::new();
        let mut cursor_seq = since_seq;

        for ev in events {
            if ev.seq <= since_seq {
                continue;
            }
            if let Some(schema) = self.schemas.get(&ev.module_id) {
                if let Some(filtered) = Self::filter_event_for_principal(schema, &caller, &ev) {
                    cursor_seq = cursor_seq.max(filtered.seq);
                    visible.push(filtered);
                }
            }
        }

        Ok(PollResponse {
            contract: ACS_SETTINGS_CONTRACT.to_string(),
            principal: caller,
            cursor_seq,
            events: visible,
        })
    }

    /// Computes effective settings for a host/app view:
    /// `module default` -> `persisted shared setting` -> `explicit local override`.
    /// Non-overridden fields immediately track shared updates while explicit
    /// local overrides remain preserved; unauthorized override keys are rejected.
    pub fn resolve_effective_view(
        &self,
        principal: &str,
        module_id: &str,
        local_overrides: BTreeMap<String, Value>,
    ) -> Result<EffectiveModuleView, SettingsError> {
        let caller = validate_principal(principal)?;
        let schema = self.schema(module_id)?;

        for (k, v) in &local_overrides {
            let rule = schema
                .fields
                .get(k)
                .ok_or_else(|| SettingsError::UnknownField {
                    module: module_id.to_string(),
                    field: k.clone(),
                })?;
            if !rule.can_read(&caller) {
                return Err(SettingsError::UnauthorizedField {
                    module: module_id.to_string(),
                    field: k.clone(),
                    principal: caller,
                    operation: "override".to_string(),
                });
            }
            if let Err(detail) = rule.validate_value(v) {
                return Err(SettingsError::ValidationFailed {
                    module: module_id.to_string(),
                    field: k.clone(),
                    detail,
                });
            }
        }

        let snap = self.read_module(&caller, module_id)?;
        let mut fields = BTreeMap::new();
        for (k, val) in snap.values {
            let f_rev = snap.field_revisions.get(&k).copied().unwrap_or(1);
            if let Some(ov) = local_overrides.get(&k) {
                fields.insert(
                    k,
                    EffectiveFieldView {
                        value: ov.clone(),
                        source: "local_override".to_string(),
                        field_revision: f_rev,
                    },
                );
            } else {
                let source = if f_rev > 1 { "shared" } else { "default" };
                fields.insert(
                    k,
                    EffectiveFieldView {
                        value: val,
                        source: source.to_string(),
                        field_revision: f_rev,
                    },
                );
            }
        }

        Ok(EffectiveModuleView {
            contract: ACS_SETTINGS_CONTRACT.to_string(),
            module_id: schema.id.clone(),
            principal: caller,
            revision: snap.revision,
            fields,
        })
    }
}

// ---------------------------------------------------------------------------
// CLI Harnesses: `--acs-settings-op` & `--acs-settings-verify`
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

/// Multi-process settings CLI allowing independent OS processes (Settings Center
/// vs Embedded Settings Page) to operate on the same `--config-root`.
pub fn run_settings_op_cli(args: &[String]) -> Result<(), String> {
    let config_root = flag_val(args, "--config-root")
        .map(PathBuf::from)
        .ok_or_else(|| "--acs-settings-op requires --config-root <dir>".to_string())?;
    let principal = flag_val(args, "--principal")
        .ok_or_else(|| "--acs-settings-op requires --principal <id>".to_string())?;
    let op = flag_val(args, "--op")
        .ok_or_else(|| "--acs-settings-op requires --op <modules|read|read-fields|write|poll|effective>".to_string())?;

    let svc = match SettingsService::new(config_root) {
        Ok(s) => s,
        Err(e) => {
            println!(
                "{}",
                serde_json::to_string_pretty(&serde_json::json!({
                    "ok": false,
                    "error": e,
                }))
                .unwrap()
            );
            return Ok(());
        }
    };

    let output = match op.as_str() {
        "modules" => match svc.list_modules(&principal) {
            Ok(mods) => serde_json::json!({ "ok": true, "modules": mods }),
            Err(e) => serde_json::json!({ "ok": false, "error": e }),
        },
        "read" => {
            let module = flag_val(args, "--module")
                .ok_or_else(|| "--op read requires --module <id>".to_string())?;
            match svc.read_module(&principal, &module) {
                Ok(snap) => serde_json::json!({ "ok": true, "snapshot": snap }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "read-fields" => {
            let module = flag_val(args, "--module")
                .ok_or_else(|| "--op read-fields requires --module <id>".to_string())?;
            let fields_raw = flag_val(args, "--fields")
                .ok_or_else(|| "--op read-fields requires --fields f1,f2".to_string())?;
            let fields: Vec<String> = fields_raw
                .split(',')
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .collect();
            match svc.read_fields(&principal, &module, &fields) {
                Ok(snap) => serde_json::json!({ "ok": true, "snapshot": snap }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "write" => {
            let module = flag_val(args, "--module")
                .ok_or_else(|| "--op write requires --module <id>".to_string())?;
            let base_rev: u64 = flag_val(args, "--base-rev")
                .ok_or_else(|| "--op write requires --base-rev <u64>".to_string())?
                .parse()
                .map_err(|_| "--base-rev must be u64".to_string())?;
            let policy = match flag_val(args, "--policy").as_deref() {
                Some("merge_disjoint") => ConflictPolicy::MergeDisjoint,
                Some("strict_cas") | None => ConflictPolicy::StrictCas,
                Some(other) => return Err(format!("unknown --policy '{other}'")),
            };
            let patch_raw = flag_val(args, "--patch-json")
                .ok_or_else(|| "--op write requires --patch-json <json-object>".to_string())?;
            let patch: BTreeMap<String, Value> = serde_json::from_str(&patch_raw)
                .map_err(|e| format!("invalid --patch-json: {e}"))?;
            match svc.write_patch(&principal, &module, base_rev, policy, patch) {
                Ok(receipt) => serde_json::json!({ "ok": true, "receipt": receipt }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "poll" => {
            let since: u64 = flag_val(args, "--since")
                .unwrap_or_else(|| "0".to_string())
                .parse()
                .map_err(|_| "--since must be u64".to_string())?;
            match svc.poll_changes(&principal, since) {
                Ok(resp) => serde_json::json!({ "ok": true, "poll": resp }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        "effective" => {
            let module = flag_val(args, "--module")
                .ok_or_else(|| "--op effective requires --module <id>".to_string())?;
            let ov_raw = flag_val(args, "--overrides-json").unwrap_or_else(|| "{}".to_string());
            let overrides: BTreeMap<String, Value> = serde_json::from_str(&ov_raw)
                .map_err(|e| format!("invalid --overrides-json: {e}"))?;
            match svc.resolve_effective_view(&principal, &module, overrides) {
                Ok(view) => serde_json::json!({ "ok": true, "effective": view }),
                Err(e) => serde_json::json!({ "ok": false, "error": e }),
            }
        }
        other => return Err(format!("unknown --op '{other}'")),
    };
    println!("{}", serde_json::to_string_pretty(&output).unwrap());
    Ok(())
}

/// Self-contained in-process verification harness for lock-free observer
/// re-entrancy & fault isolation, private-event non-leakage, corrupt-store
/// `.corrupt.bak` preservation, and symlink/traversal guards (isolated inside
/// `--work-dir`).
pub fn run_settings_verify_cli(args: &[String]) -> Result<(), String> {
    let work_dir = flag_val(args, "--work-dir")
        .map(PathBuf::from)
        .ok_or_else(|| "--acs-settings-verify requires --work-dir <dir>".to_string())?;
    validate_safe_root_dir(&work_dir, "--work-dir").map_err(|e| e.to_string())?;
    std::fs::create_dir_all(&work_dir).map_err(|e| format!("mkdir work_dir: {e}"))?;

    let root = work_dir.join("cfg");
    let svc = Arc::new(SettingsService::new(root.clone()).map_err(|e| e.to_string())?);

    // 1. Register a panicking observer + healthy observers that re-enter `read_module` & `subscribe`
    let seen_center = Arc::new(Mutex::new(Vec::<SettingsChangeEvent>::new()));
    let seen_reader = Arc::new(Mutex::new(Vec::<SettingsChangeEvent>::new()));
    let refreshed_font = Arc::new(Mutex::new(0i64));
    let sc = seen_center.clone();
    let sr = seen_reader.clone();
    let rf = refreshed_font.clone();
    let svc_for_cb = Arc::clone(&svc);

    svc.subscribe("os-config", |_| {
        panic!("simulated misbehaving plugin observer");
    })
    .map_err(|e| e.to_string())?;
    svc.subscribe("os-config", move |ev| {
        sc.lock().unwrap().push(ev.clone());
    })
    .map_err(|e| e.to_string())?;
    svc.subscribe("018-book-reader", move |ev| {
        // Re-entrancy check (P1-1): calling read_module + subscribe directly inside observer!
        if let Ok(snap) = svc_for_cb.read_module("018-book-reader", &ev.module_id) {
            if let Some(fs) = snap.values.get("font_size").and_then(|v| v.as_i64()) {
                *rf.lock().unwrap() = fs;
            }
        }
        let _ = svc_for_cb.subscribe("018-book-reader", |_| {});
        sr.lock().unwrap().push(ev.clone());
    })
    .map_err(|e| e.to_string())?;

    // 2. Shared write by Settings Center -> panicking observer isolated, healthy observer re-enters cleanly
    let w1 = svc
        .write_patch(
            "os-config",
            "reader",
            1,
            ConflictPolicy::StrictCas,
            BTreeMap::from([("font_size".to_string(), Value::from(21))]),
        )
        .map_err(|e| e.to_string())?;
    if w1.revision != 2 {
        return Err(format!("expected rev 2, got {}", w1.revision));
    }
    if *refreshed_font.lock().unwrap() != 21 {
        return Err("re-entrant observer read_module did not see updated font_size=21".to_string());
    }

    // 3. Private-only write by 018-book-reader -> reader observer notified, os-config gets ZERO leak!
    let w2 = svc
        .write_patch(
            "018-book-reader",
            "reader",
            2,
            ConflictPolicy::StrictCas,
            BTreeMap::from([(
                "library_private_token".to_string(),
                Value::String("secret-token-value".into()),
            )]),
        )
        .map_err(|e| e.to_string())?;
    if w2.revision != 3 {
        return Err(format!("expected rev 3, got {}", w2.revision));
    }

    let center_events = seen_center.lock().unwrap().clone();
    let reader_events = seen_reader.lock().unwrap().clone();
    if center_events.len() != 1 || center_events[0].changed_fields != vec!["font_size"] {
        return Err(format!("center observer leaked or missed event: {center_events:?}"));
    }
    if reader_events.len() != 2 {
        return Err(format!("reader observer expected 2 events, got {}", reader_events.len()));
    }

    // 4. Corrupt store test -> preserves `.corrupt.bak` and returns typed CorruptStore
    let corrupt_root = work_dir.join("corrupt-cfg");
    let corrupt_svc = SettingsService::new(corrupt_root.clone()).map_err(|e| e.to_string())?;
    let mod_file = corrupt_root
        .join(".acs-settings")
        .join("modules")
        .join("reader.json");
    std::fs::create_dir_all(mod_file.parent().unwrap()).map_err(|e| e.to_string())?;
    std::fs::write(&mod_file, b"{not valid json!!!").map_err(|e| e.to_string())?;
    let corrupt_err = corrupt_svc.read_module("os-config", "reader").unwrap_err();
    if corrupt_err.error_code() != "corrupt_store" {
        return Err(format!("expected corrupt_store, got {corrupt_err:?}"));
    }
    let corrupt_bak = PathBuf::from(format!("{}.corrupt.bak", mod_file.display()));
    if !corrupt_bak.is_file() {
        return Err("missing .corrupt.bak after corrupt store detection".to_string());
    }

    // 5. Path traversal rejection
    let trav_ok = SettingsService::new(work_dir.join("..").join("escape")).is_err();
    if !trav_ok {
        return Err("expected parent-dir traversal rejection".to_string());
    }

    let summary = serde_json::json!({
        "contract": ACS_SETTINGS_CONTRACT,
        "ok": true,
        "observer_panic_isolated": true,
        "observer_reentrant_read_ok": true,
        "center_events": center_events.len(),
        "reader_events": reader_events.len(),
        "corrupt_store_backed_up": true,
        "traversal_rejected": true,
    });
    println!("{}", serde_json::to_string_pretty(&summary).unwrap());
    Ok(())
}

// ---------------------------------------------------------------------------
// Unit Tests
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;

    fn temp_root(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!(
            "autoos-acs03-{name}-{}-{}",
            std::process::id(),
            now_epoch_ms()
        ));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn acs03_shared_refresh_conflict_merge_and_offline_maintenance() {
        let root = temp_root("core");
        let svc = SettingsService::new(root.clone()).unwrap();

        // 1. Offline maintenance: Settings Center edits `reader` while 018-book-reader is offline
        let s0 = svc.read_module("os-config", "reader").unwrap();
        assert_eq!(s0.revision, 1);
        assert_eq!(s0.values["font_size"], Value::from(16));
        assert_eq!(s0.redacted_field_count, 1);
        assert!(!s0.values.contains_key("library_private_token"));

        let r1 = svc
            .write_patch(
                "os-config",
                "reader",
                1,
                ConflictPolicy::StrictCas,
                BTreeMap::from([("font_size".into(), Value::from(20))]),
            )
            .unwrap();
        assert_eq!(r1.revision, 2);
        assert!(root.join("apps/reader/config.at").is_file());

        // 2. Product comes online and reads updated module + sees its private field
        let reader_snap = svc.read_module("018-book-reader", "reader").unwrap();
        assert_eq!(reader_snap.revision, 2);
        assert_eq!(reader_snap.values["font_size"], Value::from(20));
        assert_eq!(reader_snap.redacted_field_count, 0);
        assert!(reader_snap.values.contains_key("library_private_token"));

        // 3. Same-field conflict with stale base_revision=1 -> RevisionConflict with prompt details
        let conflict = svc
            .write_patch(
                "018-book-reader",
                "reader",
                1,
                ConflictPolicy::MergeDisjoint,
                BTreeMap::from([("font_size".into(), Value::from(12))]),
            )
            .unwrap_err();
        match conflict {
            SettingsError::RevisionConflict {
                base_revision,
                current_revision,
                conflicts,
                ..
            } => {
                assert_eq!(base_revision, 1);
                assert_eq!(current_revision, 2);
                assert_eq!(conflicts.len(), 1);
                assert_eq!(conflicts[0].field, "font_size");
                assert_eq!(conflicts[0].base_value, Some(Value::from(16)));
                assert_eq!(conflicts[0].current_value, Value::from(20));
                assert_eq!(conflicts[0].proposed_value, Value::from(12));
                assert_eq!(conflicts[0].current_writer, "os-config");
            }
            other => panic!("expected RevisionConflict, got {other:?}"),
        }

        // 4. Disjoint-field merge from stale base_revision=1 -> succeeds cleanly preserving both!
        let merged = svc
            .write_patch(
                "018-book-reader",
                "reader",
                1,
                ConflictPolicy::MergeDisjoint,
                BTreeMap::from([("reading_theme".into(), Value::String("sepia".into()))]),
            )
            .unwrap();
        assert_eq!(merged.revision, 3);
        assert!(merged.merged_disjoint);
        assert!(merged.backup_written);

        // 5. Settings Center polls changes and refreshes both fields
        let polled = svc.poll_changes("os-config", r1.event_seq).unwrap();
        assert_eq!(polled.events.len(), 1);
        assert_eq!(polled.events[0].changed_fields, vec!["reading_theme"]);
        let s_after = svc.read_module("os-config", "reader").unwrap();
        assert_eq!(s_after.values["font_size"], Value::from(20));
        assert_eq!(s_after.values["reading_theme"], Value::String("sepia".into()));

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn acs03_acl_isolation_no_private_leak_and_effective_overrides() {
        let root = temp_root("acl");
        let svc = SettingsService::new(root.clone()).unwrap();

        // 1. Settings Center cannot read or write restricted field
        let err_r = svc
            .read_fields("os-config", "reader", &["library_private_token".into()])
            .unwrap_err();
        assert_eq!(err_r.error_code(), "unauthorized_field");
        let err_w = svc
            .write_patch(
                "os-config",
                "reader",
                1,
                ConflictPolicy::StrictCas,
                BTreeMap::from([("library_private_token".into(), Value::String("x".into()))]),
            )
            .unwrap_err();
        assert_eq!(err_w.error_code(), "unauthorized_field");

        // 2. Reader writes its private token -> does NOT touch `.at`, does NOT bump os-config revision/meta,
        //    does NOT cause phantom StrictCas conflict, and emits ZERO events to os-config!
        svc.write_patch(
            "018-book-reader",
            "reader",
            1,
            ConflictPolicy::StrictCas,
            BTreeMap::from([("library_private_token".into(), Value::String("priv-xyz-999".into()))]),
        )
        .unwrap();
        assert!(!root.join("apps/reader/config.at").exists());
        let center_snap = svc.read_module("os-config", "reader").unwrap();
        assert_eq!(center_snap.revision, 1);
        assert_eq!(center_snap.updated_by, "default");
        assert_eq!(center_snap.updated_at_ms, 0);
        let poll_center = svc.poll_changes("os-config", 0).unwrap();
        assert!(poll_center.events.is_empty());
        assert_eq!(poll_center.cursor_seq, 0);

        // No phantom StrictCas conflict for os-config at base_revision=1!
        let center_w = svc
            .write_patch(
                "os-config",
                "reader",
                1,
                ConflictPolicy::StrictCas,
                BTreeMap::from([("font_size".into(), Value::from(22))]),
            )
            .unwrap();
        assert_eq!(center_w.revision, 2);
        assert_eq!(center_w.event_seq, 1); // No seq gap!
        let atom_src = std::fs::read_to_string(root.join("apps/reader/config.at")).unwrap();
        assert!(!atom_src.contains("priv-xyz-999"));
        assert!(!atom_src.contains("library_private_token"));

        // 3. Cross-module write denied
        assert_eq!(
            svc.write_patch(
                "018-book-reader",
                "desktop",
                1,
                ConflictPolicy::StrictCas,
                BTreeMap::from([("theme_mode".into(), Value::String("dark".into()))]),
            )
            .unwrap_err()
            .error_code(),
            "unauthorized_field"
        );
        assert_eq!(
            svc.read_module("018-book-reader", "autoterm")
                .unwrap_err()
                .error_code(),
            "unauthorized_field"
        );

        // 4. Effective view: shared desktop theme updates propagate while explicit local override stays pinned
        svc.write_patch(
            "os-config",
            "desktop",
            1,
            ConflictPolicy::StrictCas,
            BTreeMap::from([
                ("theme_family".into(), Value::String("Solarized".into())),
                ("theme_mode".into(), Value::String("dark".into())),
            ]),
        )
        .unwrap();
        let eff = svc
            .resolve_effective_view(
                "018-book-reader",
                "desktop",
                BTreeMap::from([("theme_mode".into(), Value::String("light".into()))]),
            )
            .unwrap();
        assert_eq!(eff.fields["theme_family"].value, Value::String("Solarized".into()));
        assert_eq!(eff.fields["theme_family"].source, "shared");
        assert_eq!(eff.fields["theme_mode"].value, Value::String("light".into()));
        assert_eq!(eff.fields["theme_mode"].source, "local_override");

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn acs03_review_hardening_reentrancy_multirev_history_rollback_corrupt_and_symlinks() {
        let root = temp_root("hardening");
        let svc = Arc::new(SettingsService::new(root.clone()).unwrap());

        // P1-1: Re-entrant observer calling read_module + subscribe directly inside callback (zero deadlock!)
        let cb_seen_rev = Arc::new(Mutex::new(0u64));
        let cb_seen_rev_clone = cb_seen_rev.clone();
        let svc_cb = Arc::clone(&svc);
        svc.subscribe("018-book-reader", move |ev| {
            let snap = svc_cb.read_module("018-book-reader", &ev.module_id).unwrap();
            *cb_seen_rev_clone.lock().unwrap() = snap.revision;
            svc_cb.subscribe("018-book-reader", |_| {}).unwrap();
        })
        .unwrap();

        // P1-4: Multi-revision history (rev 1=16 -> rev 2=20 -> rev 3=24) -> stale rev-1 writer gets base_value=Some(16)!
        svc.write_patch(
            "os-config",
            "reader",
            1,
            ConflictPolicy::StrictCas,
            BTreeMap::from([("font_size".into(), Value::from(20))]),
        )
        .unwrap();
        assert_eq!(*cb_seen_rev.lock().unwrap(), 2);

        svc.write_patch(
            "os-config",
            "reader",
            2,
            ConflictPolicy::StrictCas,
            BTreeMap::from([("font_size".into(), Value::from(24))]),
        )
        .unwrap();

        match svc
            .write_patch(
                "018-book-reader",
                "reader",
                1,
                ConflictPolicy::MergeDisjoint,
                BTreeMap::from([("font_size".into(), Value::from(12))]),
            )
            .unwrap_err()
        {
            SettingsError::RevisionConflict { conflicts, .. } => {
                assert_eq!(conflicts[0].base_value, Some(Value::from(16)));
                assert_eq!(conflicts[0].current_value, Value::from(24));
                assert_eq!(conflicts[0].proposed_value, Value::from(12));
            }
            other => panic!("expected multi-rev RevisionConflict, got {other:?}"),
        }

        // base_revision == 0 -> base_value must be None!
        match svc
            .write_patch(
                "os-config",
                "reader",
                0,
                ConflictPolicy::MergeDisjoint,
                BTreeMap::from([("font_size".into(), Value::from(11))]),
            )
            .unwrap_err()
        {
            SettingsError::RevisionConflict { conflicts, .. } => {
                assert_eq!(conflicts[0].base_value, None);
            }
            other => panic!("expected base_revision=0 RevisionConflict, got {other:?}"),
        }

        // P1-3: Restricted field conflict redacts raw secrets in FieldConflict & Display
        svc.write_patch(
            "018-book-reader",
            "reader",
            3,
            ConflictPolicy::StrictCas,
            BTreeMap::from([(
                "library_private_token".into(),
                Value::String("super-secret-A".into()),
            )]),
        )
        .unwrap();
        let priv_conflict = svc
            .write_patch(
                "018-book-reader",
                "reader",
                3,
                ConflictPolicy::MergeDisjoint,
                BTreeMap::from([(
                    "library_private_token".into(),
                    Value::String("super-secret-B".into()),
                )]),
            )
            .unwrap_err();
        let disp = priv_conflict.to_string();
        assert!(!disp.contains("super-secret-A") && !disp.contains("super-secret-B"));
        match priv_conflict {
            SettingsError::RevisionConflict { conflicts, .. } => {
                assert_eq!(conflicts[0].current_value, Value::String("<redacted>".into()));
                assert_eq!(conflicts[0].proposed_value, Value::String("<redacted>".into()));
            }
            other => panic!("expected redacted RevisionConflict, got {other:?}"),
        }

        // P1-5: Corrupt events.jsonl fails closed with `.corrupt.bak` and rolls back module write!
        let ev_path = root.join(".acs-settings/events.jsonl");
        let before_rev = svc.read_module("os-config", "reader").unwrap().revision;
        std::fs::write(&ev_path, b"not-json-event-line\n").unwrap();
        assert_eq!(
            svc.poll_changes("os-config", 0).unwrap_err().error_code(),
            "corrupt_store"
        );
        assert!(PathBuf::from(format!("{}.corrupt.bak", ev_path.display())).is_file());
        // Attempting a write while events.jsonl is corrupt must fail AND roll back reader.json & config.at!
        let failed_w = svc
            .write_patch(
                "os-config",
                "reader",
                before_rev,
                ConflictPolicy::StrictCas,
                BTreeMap::from([("font_size".into(), Value::from(30))]),
            )
            .unwrap_err();
        assert_eq!(failed_w.error_code(), "corrupt_store");
        let after_rollback = svc.read_module("os-config", "reader").unwrap();
        assert_eq!(after_rollback.revision, before_rev);
        assert_eq!(after_rollback.values["font_size"], Value::from(24));
        let atom_after_rb = std::fs::read_to_string(root.join("apps/reader/config.at")).unwrap();
        assert!(atom_after_rb.contains("font_size : 24"));

        // P2-1: Tampered out-of-range value in persisted JSON rejected with `.corrupt.bak`
        let tamper_root = temp_root("tamper");
        let tamper_svc = SettingsService::new(tamper_root.clone()).unwrap();
        tamper_svc
            .write_patch(
                "os-config",
                "reader",
                1,
                ConflictPolicy::StrictCas,
                BTreeMap::from([("font_size".into(), Value::from(18))]),
            )
            .unwrap();
        let mod_json = tamper_root.join(".acs-settings/modules/reader.json");
        let mut raw_doc: serde_json::Value =
            serde_json::from_slice(&std::fs::read(&mod_json).unwrap()).unwrap();
        raw_doc["values"]["font_size"] = Value::from(9999);
        std::fs::write(&mod_json, serde_json::to_vec(&raw_doc).unwrap()).unwrap();
        assert_eq!(
            tamper_svc.read_module("os-config", "reader").unwrap_err().error_code(),
            "corrupt_store"
        );
        assert!(PathBuf::from(format!("{}.corrupt.bak", mod_json.display())).is_file());

        // P1-2 & P2-3: Unix 0o600/0o700 permissions + real intermediate & leaf symlink rejections
        #[cfg(unix)]
        {
            use std::os::unix::fs::{symlink, PermissionsExt};
            let perm_root = temp_root("perms-sym");
            let perm_svc = SettingsService::new(perm_root.clone()).unwrap();
            perm_svc
                .write_patch(
                    "os-config",
                    "reader",
                    1,
                    ConflictPolicy::StrictCas,
                    BTreeMap::from([("font_size".into(), Value::from(19))]),
                )
                .unwrap();
            let mod_mode = std::fs::symlink_metadata(perm_root.join(".acs-settings/modules/reader.json"))
                .unwrap()
                .permissions()
                .mode()
                & 0o777;
            assert_eq!(mod_mode, 0o600);
            let dir_mode = std::fs::symlink_metadata(perm_root.join(".acs-settings/modules"))
                .unwrap()
                .permissions()
                .mode()
                & 0o777;
            assert_eq!(dir_mode, 0o700);

            // Symlinked config_root rejected
            let outside = temp_root("outside");
            let sym_root = perm_root.join("sym-root");
            symlink(&outside, &sym_root).unwrap();
            assert!(SettingsService::new(sym_root).is_err());

            // Intermediate directory symlink (`apps` -> outside) rejected before mutating reader.json!
            let sym_mid_root = temp_root("sym-mid");
            std::fs::create_dir_all(&sym_mid_root).unwrap();
            symlink(&outside, sym_mid_root.join("apps")).unwrap();
            let sym_svc = SettingsService::new(sym_mid_root.clone()).unwrap();
            assert_eq!(
                sym_svc
                    .write_patch(
                        "os-config",
                        "reader",
                        1,
                        ConflictPolicy::StrictCas,
                        BTreeMap::from([("font_size".into(), Value::from(21))]),
                    )
                    .unwrap_err()
                    .error_code(),
                "io_error"
            );
            assert!(!outside.join("reader/config.at").exists());
            assert!(!sym_mid_root.join(".acs-settings/modules/reader.json").exists());

            let _ = std::fs::remove_dir_all(&outside);
            let _ = std::fs::remove_dir_all(&perm_root);
            let _ = std::fs::remove_dir_all(&sym_mid_root);
        }

        let _ = std::fs::remove_dir_all(&root);
        let _ = std::fs::remove_dir_all(&tamper_root);
    }
}
