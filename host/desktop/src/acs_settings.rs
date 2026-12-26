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
//! - Optimistic concurrency tracks monotonic module `revision` + per-field
//!   `field_revisions`: conflicting writes return typed `RevisionConflict` with
//!   exact `base_value` / `current_value` / `proposed_value` prompts and zero
//!   disk mutation; `MergeDisjoint` merges non-overlapping edits inside the
//!   kernel advisory lock (`state-files.md` SD-02 parity).
//! - Maintaining allowed local settings NEVER requires the target product to
//!   be running/online; updates persist atomically (`File::try_lock` +
//!   `create_new` tmp + `sync_all` + `rename` + `.bak` backup + `.at`
//!   projection) and are immediately observed when the product starts.
//! - Change notifications support both cross-process cursor polling
//!   (`poll_changes`) and in-process observer callbacks wrapped in
//!   `catch_unwind` so a panicking subscriber never breaks writes or peers.

use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::{BTreeMap, BTreeSet};
use std::fmt;
use std::fs::{File, OpenOptions, TryLockError};
use std::io::{Read, Write};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Mutex;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const ACS_SETTINGS_CONTRACT: &str = "acs.settings/1";
const MAX_SETTINGS_FILE_BYTES: u64 = 256 * 1024;
const MAX_EVENT_LOG_ENTRIES: usize = 512;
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
        write!(f, "{}: {:?}", self.error_code(), self)
    }
}

impl std::error::Error for SettingsError {}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct PersistedModuleState {
    module_id: String,
    revision: u64,
    values: BTreeMap<String, Value>,
    field_revisions: BTreeMap<String, u64>,
    field_writers: BTreeMap<String, String>,
    /// Snapshot of values at the previous revision for conflict base reporting
    #[serde(default)]
    previous_values: BTreeMap<String, Value>,
    updated_by: String,
    updated_at_ms: u64,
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

type ObserverCallback = Box<dyn Fn(&SettingsChangeEvent) + Send + Sync>;

struct RegisteredObserver {
    principal: String,
    callback: ObserverCallback,
}

// ---------------------------------------------------------------------------
// Safe File I/O & Kernel Advisory Lock Helpers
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

fn validate_safe_dir(path: &Path, label: &str) -> Result<(), SettingsError> {
    if path.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(SettingsError::IoError {
            detail: format!("{label} must not contain '..'"),
        });
    }
    if let Ok(meta) = std::fs::symlink_metadata(path) {
        if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
            return Err(SettingsError::IoError {
                detail: format!("{label} must be a regular directory (not a symlink)"),
            });
        }
    }
    Ok(())
}

fn read_regular_file_bounded(path: &Path, max_bytes: u64) -> Result<Vec<u8>, String> {
    let meta = std::fs::symlink_metadata(path).map_err(|e| format!("stat failed: {e}"))?;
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
    Ok(out)
}

fn atomic_write_file(path: &Path, bytes: &[u8], private_mode: bool) -> Result<(), String> {
    let parent = path
        .parent()
        .ok_or_else(|| "target path missing parent dir".to_string())?;
    std::fs::create_dir_all(parent).map_err(|e| format!("mkdir parent: {e}"))?;
    if let Ok(meta) = std::fs::symlink_metadata(path) {
        if meta.file_type().is_symlink() || !meta.file_type().is_file() {
            return Err("target path is a symlink or non-regular file".to_string());
        }
    }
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
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp)
        .map_err(|e| format!("create tmp: {e}"))?;
    #[cfg(unix)]
    if private_mode {
        use std::os::unix::fs::PermissionsExt;
        let _ = f.set_permissions(std::fs::Permissions::from_mode(0o600));
    }
    #[cfg(not(unix))]
    let _ = private_mode;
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
    fn acquire(lock_path: &Path, timeout: Duration, module_label: &str) -> Result<Self, SettingsError> {
        if let Some(parent) = lock_path.parent() {
            validate_safe_dir(parent, "lock_dir")?;
            std::fs::create_dir_all(parent).map_err(|e| SettingsError::IoError {
                detail: format!("create lock dir: {e}"),
            })?;
        }
        if let Ok(meta) = std::fs::symlink_metadata(lock_path) {
            if !meta.file_type().is_file() {
                return Err(SettingsError::IoError {
                    detail: "lock path is symlink or non-regular file".to_string(),
                });
            }
        }
        let file = OpenOptions::new()
            .read(true)
            .write(true)
            .create(true)
            .open(lock_path)
            .map_err(|e| SettingsError::IoError {
                detail: format!("open lock file: {e}"),
            })?;
        if let Ok(meta) = std::fs::symlink_metadata(lock_path) {
            if !meta.file_type().is_file() {
                return Err(SettingsError::IoError {
                    detail: "lock path became symlink".to_string(),
                });
            }
        }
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
        state.revision, state.updated_by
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
        validate_safe_dir(&config_root, "config_root")?;
        std::fs::create_dir_all(&config_root).map_err(|e| SettingsError::IoError {
            detail: format!("create config_root: {e}"),
        })?;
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
            callback: Box::new(callback),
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
        for (k, r) in &schema.fields {
            values.insert(k.clone(), r.default_value.clone());
            field_revisions.insert(k.clone(), 1);
            field_writers.insert(k.clone(), "default".to_string());
        }
        PersistedModuleState {
            module_id: schema.id.clone(),
            revision: 1,
            values,
            field_revisions,
            field_writers,
            previous_values: BTreeMap::new(),
            updated_by: "default".to_string(),
            updated_at_ms: 0,
        }
    }

    fn load_state_locked(&self, schema: &ModuleSchema) -> Result<PersistedModuleState, SettingsError> {
        let path = self.module_state_path(&schema.id);
        if !path.exists() && std::fs::symlink_metadata(&path).is_err() {
            return Ok(Self::default_state(schema));
        }
        let bytes = read_regular_file_bounded(&path, MAX_SETTINGS_FILE_BYTES).map_err(|detail| {
            SettingsError::CorruptStore {
                module: schema.id.clone(),
                detail,
            }
        })?;
        let mut state: PersistedModuleState = match serde_json::from_slice(&bytes) {
            Ok(s) => s,
            Err(e) => {
                // Preserve corrupt evidence atomically as `.corrupt.bak` before failing closed
                let corrupt_bak = PathBuf::from(format!("{}.corrupt.bak", path.display()));
                let _ = atomic_write_file(&corrupt_bak, &bytes, true);
                return Err(SettingsError::CorruptStore {
                    module: schema.id.clone(),
                    detail: format!("invalid module JSON (backed up to .corrupt.bak): {e}"),
                });
            }
        };
        if state.module_id != schema.id || state.revision == 0 {
            let corrupt_bak = PathBuf::from(format!("{}.corrupt.bak", path.display()));
            let _ = atomic_write_file(&corrupt_bak, &bytes, true);
            return Err(SettingsError::CorruptStore {
                module: schema.id.clone(),
                detail: "module_id or revision invariant violated".to_string(),
            });
        }
        // Fill any newly-added schema defaults cleanly without overwriting persisted keys
        for (k, r) in &schema.fields {
            state
                .values
                .entry(k.clone())
                .or_insert_with(|| r.default_value.clone());
            state.field_revisions.entry(k.clone()).or_insert(1);
            state
                .field_writers
                .entry(k.clone())
                .or_insert_with(|| "default".to_string());
        }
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

        // Check caller has at least one readable field in this module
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
            &self.module_lock_path(module_id),
            DEFAULT_LOCK_TIMEOUT,
            module_id,
        )?;
        let state = self.load_state_locked(schema)?;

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
            revision: state.revision,
            offline_maintenance_supported: true,
            values: visible_values,
            field_revisions: visible_revs,
            writable_fields,
            redacted_field_count: redacted_count,
            updated_by: state.updated_by,
            updated_at_ms: state.updated_at_ms,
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
    /// backup, `.at` projection, and change event publication.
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

        // 1. Fail-closed authorization & schema validation BEFORE acquiring lock or reading state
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
        }

        // 2. Exclusive per-module kernel lock for atomic Read-Merge-Write
        let _lock = FileLockGuard::acquire(
            &self.module_lock_path(module_id),
            DEFAULT_LOCK_TIMEOUT,
            module_id,
        )?;
        let mut state = self.load_state_locked(schema)?;
        let current_rev = state.revision;

        // 3. Optimistic concurrency & conflict detection
        let mut merged_disjoint = false;
        if base_revision != current_rev {
            if base_revision > current_rev {
                return Err(SettingsError::RevisionConflict {
                    module: module_id.to_string(),
                    base_revision,
                    current_revision: current_rev,
                    conflicts: Vec::new(),
                });
            }
            let mut conflicts = Vec::new();
            for (k, proposed) in &patch {
                let f_rev = state.field_revisions.get(k).copied().unwrap_or(1);
                if f_rev > base_revision || policy == ConflictPolicy::StrictCas {
                    let cur_val = state
                        .values
                        .get(k)
                        .cloned()
                        .unwrap_or_else(|| schema.fields[k].default_value.clone());
                    let base_val = if f_rev > base_revision {
                        state.previous_values.get(k).cloned()
                    } else {
                        Some(cur_val.clone())
                    };
                    let cur_writer = state
                        .field_writers
                        .get(k)
                        .cloned()
                        .unwrap_or_else(|| "unknown".to_string());
                    conflicts.push(FieldConflict {
                        field: k.clone(),
                        base_value: base_val,
                        current_value: cur_val,
                        proposed_value: proposed.clone(),
                        current_writer: cur_writer,
                        current_field_revision: f_rev,
                    });
                }
            }
            if !conflicts.is_empty() {
                return Err(SettingsError::RevisionConflict {
                    module: module_id.to_string(),
                    base_revision,
                    current_revision: current_rev,
                    conflicts,
                });
            }
            merged_disjoint = true;
        }

        // 4. Commit mutation in memory and persist atomically (+ `.bak` backup & `.at` projection)
        let next_rev = current_rev + 1;
        let now_ms = now_epoch_ms();
        let mut changed_fields = Vec::new();
        for (k, v) in patch {
            let prev = state.values.insert(k.clone(), v);
            if let Some(prev_val) = prev {
                state.previous_values.insert(k.clone(), prev_val);
            }
            state.field_revisions.insert(k.clone(), next_rev);
            state.field_writers.insert(k.clone(), caller.clone());
            changed_fields.push(k);
        }
        changed_fields.sort();
        state.revision = next_rev;
        state.updated_by = caller.clone();
        state.updated_at_ms = now_ms;

        let state_path = self.module_state_path(module_id);
        let mut backup_written = false;
        if let Ok(old_bytes) = read_regular_file_bounded(&state_path, MAX_SETTINGS_FILE_BYTES) {
            let bak_path = PathBuf::from(format!("{}.bak", state_path.display()));
            atomic_write_file(&bak_path, &old_bytes, true)
                .map_err(|detail| SettingsError::IoError { detail })?;
            backup_written = true;
        }
        let state_bytes = serde_json::to_vec_pretty(&state).map_err(|e| SettingsError::IoError {
            detail: format!("serialize state: {e}"),
        })?;
        atomic_write_file(&state_path, &state_bytes, true)
            .map_err(|detail| SettingsError::IoError { detail })?;

        // Synchronize non-restricted `.at` projection (+ `.at.bak`) for auto-os-config compatibility
        let atom_path = self.atom_projection_path(schema)?;
        if let Ok(old_atom) = read_regular_file_bounded(&atom_path, MAX_SETTINGS_FILE_BYTES) {
            let atom_bak = PathBuf::from(format!("{}.bak", atom_path.display()));
            atomic_write_file(&atom_bak, &old_atom, false)
                .map_err(|detail| SettingsError::IoError { detail })?;
            backup_written = true;
        }
        let atom_text = render_atom_projection(schema, &state);
        atomic_write_file(&atom_path, atom_text.as_bytes(), false)
            .map_err(|detail| SettingsError::IoError { detail })?;

        // 5. Append monotonic change event under events lock & notify in-process observers
        let event = self.append_change_event(module_id, next_rev, &caller, changed_fields.clone(), now_ms)?;
        self.notify_observers(schema, &event);

        Ok(WriteReceipt {
            contract: ACS_SETTINGS_CONTRACT.to_string(),
            module_id: module_id.to_string(),
            principal: caller,
            previous_revision: current_rev,
            revision: next_rev,
            merged_disjoint,
            changed_fields,
            event_seq: event.seq,
            atom_file: schema.atom_file.clone(),
            backup_written,
        })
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
            &self.events_lock_path(),
            DEFAULT_LOCK_TIMEOUT,
            "events",
        )?;
        let path = self.events_log_path();
        let mut events: Vec<SettingsChangeEvent> = if path.exists() {
            let bytes = read_regular_file_bounded(&path, MAX_SETTINGS_FILE_BYTES)
                .map_err(|detail| SettingsError::IoError { detail })?;
            let text = String::from_utf8_lossy(&bytes);
            text.lines()
                .filter(|l| !l.trim().is_empty())
                .filter_map(|l| serde_json::from_str::<SettingsChangeEvent>(l).ok())
                .collect()
        } else {
            Vec::new()
        };
        let next_seq = events.last().map(|e| e.seq + 1).unwrap_or(1);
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
        atomic_write_file(&path, buf.as_bytes(), true)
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
        let guard = self.observers.lock().unwrap_or_else(|e| e.into_inner());
        for obs in guard.iter() {
            if let Some(filtered) = Self::filter_event_for_principal(schema, &obs.principal, ev) {
                // Fault isolation: one panicking subscriber never disrupts writes or peers
                let _ = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                    (obs.callback)(&filtered);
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
            &self.events_lock_path(),
            DEFAULT_LOCK_TIMEOUT,
            "events",
        )?;
        let path = self.events_log_path();
        if !path.exists() && std::fs::symlink_metadata(&path).is_err() {
            return Ok(PollResponse {
                contract: ACS_SETTINGS_CONTRACT.to_string(),
                principal: caller,
                cursor_seq: since_seq,
                events: Vec::new(),
            });
        }
        let bytes = read_regular_file_bounded(&path, MAX_SETTINGS_FILE_BYTES)
            .map_err(|detail| SettingsError::IoError { detail })?;
        let text = String::from_utf8_lossy(&bytes);
        let mut visible = Vec::new();
        let mut cursor_seq = since_seq;

        for line in text.lines() {
            if line.trim().is_empty() {
                continue;
            }
            let Ok(ev) = serde_json::from_str::<SettingsChangeEvent>(line) else {
                continue;
            };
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

        // Validate override authorization & values first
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

/// Self-contained in-process verification harness for observer fault isolation,
/// private-event non-leakage, corrupt-store `.corrupt.bak` preservation, and
/// symlink/traversal guards (isolated strictly inside `--work-dir`).
pub fn run_settings_verify_cli(args: &[String]) -> Result<(), String> {
    let work_dir = flag_val(args, "--work-dir")
        .map(PathBuf::from)
        .ok_or_else(|| "--acs-settings-verify requires --work-dir <dir>".to_string())?;
    validate_safe_dir(&work_dir, "--work-dir").map_err(|e| e.to_string())?;
    std::fs::create_dir_all(&work_dir).map_err(|e| format!("mkdir work_dir: {e}"))?;

    let root = work_dir.join("cfg");
    let svc = SettingsService::new(root.clone()).map_err(|e| e.to_string())?;

    // 1. Register a panicking observer + two healthy observers (os-config & 018-book-reader)
    let seen_center = std::sync::Arc::new(Mutex::new(Vec::<SettingsChangeEvent>::new()));
    let seen_reader = std::sync::Arc::new(Mutex::new(Vec::<SettingsChangeEvent>::new()));
    let sc = seen_center.clone();
    let sr = seen_reader.clone();

    svc.subscribe("os-config", |_| {
        panic!("simulated misbehaving plugin observer");
    })
    .map_err(|e| e.to_string())?;
    svc.subscribe("os-config", move |ev| {
        sc.lock().unwrap().push(ev.clone());
    })
    .map_err(|e| e.to_string())?;
    svc.subscribe("018-book-reader", move |ev| {
        sr.lock().unwrap().push(ev.clone());
    })
    .map_err(|e| e.to_string())?;

    // 2. Shared write by Settings Center -> panicking observer isolated, both healthy observers refreshed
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

    // 3. Private-only write by 018-book-reader -> reader observer notified, os-config observer gets ZERO leak!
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
        assert_eq!(s0.redacted_field_count, 1); // library_private_token hidden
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

        // 2. Reader writes its private token -> NOT projected to `.at` and NOT visible in os-config poll!
        svc.write_patch(
            "018-book-reader",
            "reader",
            1,
            ConflictPolicy::StrictCas,
            BTreeMap::from([("library_private_token".into(), Value::String("priv-xyz-999".into()))]),
        )
        .unwrap();
        let atom_src = std::fs::read_to_string(root.join("apps/reader/config.at")).unwrap();
        assert!(!atom_src.contains("priv-xyz-999"));
        assert!(!atom_src.contains("library_private_token"));
        let poll_center = svc.poll_changes("os-config", 0).unwrap();
        assert!(poll_center.events.is_empty());
        assert_eq!(poll_center.cursor_seq, 0);

        // 3. Cross-module write denied (reader cannot write desktop.theme_mode or autoterm)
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

        // 5. Validation error leaves state completely untouched
        assert_eq!(
            svc.write_patch(
                "os-config",
                "reader",
                2,
                ConflictPolicy::StrictCas,
                BTreeMap::from([("font_size".into(), Value::from(999))]),
            )
            .unwrap_err()
            .error_code(),
            "validation_failed"
        );

        let _ = std::fs::remove_dir_all(&root);
    }
}
