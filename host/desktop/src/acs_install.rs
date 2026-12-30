//! PLAN-147 (ACS-04): Unified Software Install Entry Coordination (`acs.install/1`
//! bridging `auto.install/1` across CLI, Manager Window / Auto Store, and Embedded Entry).
//!
//! Aligns with `auto-man/docs/specs/software/install-provider.md`, `install-ui.md`, and
//! `auto-os/docs/design/08-software-installation.md`:
//! - CLI (`auto-cli`/`auto-man`), Manager Window (`auto-store`/`install-ui`), and Embedded
//!   Entry (`auto-os-config`/`auto-launcher`/`installfp`) read and reconcile the EXACT same
//!   per-principal catalog, plans, tasks, idempotency index, and installed inventory.
//! - Interface version (`auto.install/1`) and caller permissions are enforced BEFORE touching
//!   the install backend (`backend_call_count == 0` on rejection).
//! - User confirmation is cryptographically bound via SHA-256 `confirmation_digest` to
//!   `(principal, plan_id, op, provider, package_id, target_version, scope, catalog_revision, state_token)`.
//! - Closing UI windows NEVER cancels submitted tasks; reopening any entry queries authoritative
//!   task & inventory state.
//! - Failed, cancelled, or interrupted tasks NEVER mark an app as installed; terminal states
//!   are irreversible; retry returns only a new Plan without auto-submitting or activating.
//! - System preinstalled (`Ownership::System`) and external (`Ownership::External`) entries
//!   are strictly read-only (`not_managed`); OS system installers (`ItemKind::SystemInstaller`
//!   or `autonix-installer`) are strictly separated (`system_installer_separated`).

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, VecDeque};
use std::fmt;
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

pub const ACS_INSTALL_CONTRACT: &str = "acs.install/1";
pub const AUTO_INSTALL_INTERFACE: &str = "auto.install/1";
pub const AUTO_INSTALL_CATALOG_SCHEMA: &str = "auto-install-catalog/1";
pub const ACS_INSTALL_SCHEMA: u32 = 1;
pub const PLAN_TTL_MS: u64 = 10 * 60 * 1000;
pub const MAX_PRINCIPALS: usize = 128;
pub const MAX_CATALOG_ITEMS: usize = 256;
pub const MAX_PLANS_PER_PRINCIPAL: usize = 256;
pub const MAX_TASKS_PER_PRINCIPAL: usize = 256;
pub const MAX_OPEN_WINDOWS: usize = 64;
pub const MAX_AUDIT_EVENTS: usize = 1024;
pub const MAX_TEXT_BYTES: usize = 2048;
pub const MAX_STATE_FILE_BYTES: usize = 8 * 1024 * 1024;

static TEMP_SEQ: AtomicU64 = AtomicU64::new(1);

const ALLOWED_CALLERS: &[&str] = &[
    "desktop-host",
    "auto-cli",
    "auto-man",
    "auto-store",
    "install-ui",
    "auto-os-config",
    "auto-launcher",
    "install-brick",
    "installfp",
    "readonly-viewer",
];

const WRITE_CAPABLE_CALLERS: &[&str] = &[
    "desktop-host",
    "auto-cli",
    "auto-man",
    "auto-store",
    "install-ui",
    "auto-os-config",
    "auto-launcher",
    "install-brick",
    "installfp",
];

const RUNNER_CALLERS: &[&str] = &["desktop-host", "auto-man"];

const ALLOWED_PROVIDERS: &[&str] = &["nix", "winget", "auto-pacs"];
const ALLOWED_SCOPES: &[&str] = &["user"];

const ALLOWED_AUDIT_ACTIONS: &[&str] = &[
    "set_catalog",
    "seed_inventory",
    "search_catalog",
    "inventory",
    "create_plan",
    "submit_plan",
    "drive_task",
    "retry_task",
    "open_window",
    "close_window",
    "get_task",
];

const ALLOWED_AUDIT_OUTCOMES: &[&str] = &[
    "ok",
    "existing",
    "succeeded",
    "failed",
    "cancelled",
    "interrupted",
    "invalid_schema",
    "permission_denied",
    "system_installer_separated",
    "confirmation_mismatch",
    "state_changed",
    "plan_expired",
    "idempotency_conflict",
];

fn now_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

fn sha256_hex(input: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(input);
    let digest = hasher.finalize();
    let mut out = String::with_capacity(64);
    for b in digest {
        out.push_str(&format!("{b:02x}"));
    }
    out
}

pub fn validate_id(id: &str, label: &str) -> Result<(), InstallCoordError> {
    if id.is_empty() || id.len() > 64 {
        return Err(InstallCoordError::InvalidArgument {
            detail: format!("{label} must be 1..=64 characters"),
        });
    }
    if !id
        .bytes()
        .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.' | b':'))
    {
        return Err(InstallCoordError::InvalidArgument {
            detail: format!("{label} contains illegal characters"),
        });
    }
    Ok(())
}

fn check_interface_version(interface_version: &str) -> Result<(), InstallCoordError> {
    if interface_version != AUTO_INSTALL_INTERFACE {
        return Err(InstallCoordError::InvalidSchema {
            detail: format!(
                "unsupported interface_version `{interface_version}`; expected `{AUTO_INSTALL_INTERFACE}`"
            ),
        });
    }
    Ok(())
}

fn check_caller_read(caller: &str) -> Result<EntryPoint, InstallCoordError> {
    if caller == "autonix-installer" {
        return Err(InstallCoordError::SystemInstallerSeparated {
            detail: "OS system installer (`autonix-installer`) is separated from user software install API".into(),
        });
    }
    validate_id(caller, "caller")?;
    if !ALLOWED_CALLERS.contains(&caller) {
        return Err(InstallCoordError::PermissionDenied {
            detail: format!("caller `{caller}` is not authorized for `acs.install/1`"),
        });
    }
    Ok(entry_point_for_caller(caller))
}

fn check_caller_write(caller: &str, op_name: &str) -> Result<EntryPoint, InstallCoordError> {
    let ep = check_caller_read(caller)?;
    if !WRITE_CAPABLE_CALLERS.contains(&caller) {
        return Err(InstallCoordError::PermissionDenied {
            detail: format!("caller `{caller}` is read-only and not authorized for `{op_name}`"),
        });
    }
    Ok(ep)
}

fn check_caller_runner(caller: &str) -> Result<EntryPoint, InstallCoordError> {
    let ep = check_caller_read(caller)?;
    if !RUNNER_CALLERS.contains(&caller) {
        return Err(InstallCoordError::PermissionDenied {
            detail: format!("caller `{caller}` is not an authoritative install runner (`auto-man`/`desktop-host`)"),
        });
    }
    Ok(ep)
}

fn entry_point_for_caller(caller: &str) -> EntryPoint {
    match caller {
        "auto-cli" | "auto-man" => EntryPoint::Cli,
        "auto-store" | "install-ui" => EntryPoint::ManagerWindow,
        "auto-os-config" | "auto-launcher" | "install-brick" | "installfp" | "readonly-viewer" => {
            EntryPoint::EmbeddedEntry
        }
        _ => EntryPoint::HostAdmin,
    }
}

fn compute_confirmation_digest(
    principal: &str,
    plan_id: &str,
    op: InstallOp,
    provider: &str,
    package_id: &str,
    target_version: &str,
    scope: &str,
    catalog_revision: &str,
    catalog_gen: u64,
    state_token: &str,
) -> String {
    let canonical = format!(
        "{principal}|{plan_id}|{}|{provider}|{package_id}|{target_version}|{scope}|{catalog_revision}|{catalog_gen}|{state_token}",
        op.as_str()
    );
    sha256_hex(canonical.as_bytes())
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum InstallCoordError {
    InvalidArgument { detail: String },
    InvalidSchema { detail: String },
    PermissionDenied { detail: String },
    SystemInstallerSeparated { detail: String },
    UnknownId { id: String },
    PlatformUnsupported { detail: String },
    UnsupportedScope { scope: String },
    UnsupportedAction { detail: String },
    NotManaged { detail: String },
    ConfirmationMismatch { detail: String },
    StateChanged { detail: String },
    PlanExpired { plan_id: String },
    PlanUnknown { plan_id: String },
    IdempotencyConflict { key: String },
    TaskUnknown { task_id: String },
    TaskAlreadyTerminal { task_id: String },
    CapacityExceeded { detail: String },
    PathRejected { detail: String },
    CorruptState {
        detail: String,
        quarantine_path: Option<String>,
    },
    IoFailed { detail: String },
}

impl fmt::Display for InstallCoordError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidArgument { detail } => write!(f, "invalid_argument: {detail}"),
            Self::InvalidSchema { detail } => write!(f, "invalid_schema: {detail}"),
            Self::PermissionDenied { detail } => write!(f, "permission_denied: {detail}"),
            Self::SystemInstallerSeparated { detail } => {
                write!(f, "system_installer_separated: {detail}")
            }
            Self::UnknownId { id } => write!(f, "unknown_id: {id}"),
            Self::PlatformUnsupported { detail } => write!(f, "platform_unsupported: {detail}"),
            Self::UnsupportedScope { scope } => write!(f, "unsupported_scope: {scope}"),
            Self::UnsupportedAction { detail } => write!(f, "unsupported_action: {detail}"),
            Self::NotManaged { detail } => write!(f, "not_managed: {detail}"),
            Self::ConfirmationMismatch { detail } => write!(f, "confirmation_mismatch: {detail}"),
            Self::StateChanged { detail } => write!(f, "state_changed: {detail}"),
            Self::PlanExpired { plan_id } => write!(f, "plan_expired: {plan_id}"),
            Self::PlanUnknown { plan_id } => write!(f, "plan_unknown: {plan_id}"),
            Self::IdempotencyConflict { key } => write!(f, "idempotency_conflict: {key}"),
            Self::TaskUnknown { task_id } => write!(f, "task_unknown: {task_id}"),
            Self::TaskAlreadyTerminal { task_id } => write!(f, "task_already_terminal: {task_id}"),
            Self::CapacityExceeded { detail } => write!(f, "capacity_exceeded: {detail}"),
            Self::PathRejected { detail } => write!(f, "path_rejected: {detail}"),
            Self::CorruptState { detail, .. } => write!(f, "corrupt_state: {detail}"),
            Self::IoFailed { detail } => write!(f, "io_failed: {detail}"),
        }
    }
}

impl std::error::Error for InstallCoordError {}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EntryPoint {
    Cli,
    ManagerWindow,
    EmbeddedEntry,
    HostAdmin,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum InstallOp {
    Install,
    Update,
    Uninstall,
}

impl InstallOp {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Install => "install",
            Self::Update => "update",
            Self::Uninstall => "uninstall",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ItemKind {
    Application,
    Environment,
    SystemInstaller,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Availability {
    Supported,
    Unsupported,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Ownership {
    Managed,
    System,
    External,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum TaskState {
    Queued,
    Preparing,
    Running,
    Reconciling,
    Succeeded,
    Failed,
    Cancelled,
    Interrupted,
}

impl TaskState {
    pub fn is_terminal(self) -> bool {
        matches!(
            self,
            Self::Succeeded | Self::Failed | Self::Cancelled | Self::Interrupted
        )
    }

    pub fn is_active(self) -> bool {
        !self.is_terminal()
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CatalogItem {
    pub id: String,
    pub title: String,
    pub summary: String,
    pub item_kind: ItemKind,
    pub availability: Availability,
    pub provider: String,
    pub package_id: String,
    pub scope: String,
    pub version: String,
    pub support_install: bool,
    pub support_update: bool,
    pub support_uninstall: bool,
    pub estimated_download_bytes: Option<u64>,
}

impl CatalogItem {
    fn validate(&self) -> Result<(), String> {
        validate_id(&self.id, "item.id").map_err(|e| e.to_string())?;
        validate_id(&self.package_id, "item.package_id").map_err(|e| e.to_string())?;
        validate_id(&self.version, "item.version").map_err(|e| e.to_string())?;
        if !ALLOWED_PROVIDERS.contains(&self.provider.as_str()) {
            return Err(format!("unsupported provider `{}`", self.provider));
        }
        if !ALLOWED_SCOPES.contains(&self.scope.as_str()) {
            return Err(format!("unsupported scope `{}`", self.scope));
        }
        if self.title.is_empty()
            || self.title.len() > MAX_TEXT_BYTES
            || self.summary.len() > MAX_TEXT_BYTES
        {
            return Err("item title/summary length invalid".into());
        }
        Ok(())
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct InstalledRecord {
    pub id: String,
    pub provider: String,
    pub package_id: String,
    pub scope: String,
    pub version: String,
    pub ownership: Ownership,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PlanRecord {
    pub interface: String,
    pub schema_version: u32,
    pub plan_id: String,
    pub owner_principal: String,
    pub created_by_entry: EntryPoint,
    pub op: InstallOp,
    pub id: String,
    pub provider: String,
    pub package_id: String,
    pub scope: String,
    pub current_version: Option<String>,
    pub target_version: String,
    pub catalog_revision: String,
    pub catalog_gen: u64,
    pub state_token: String,
    pub confirmation_digest: String,
    pub requires_elevation: bool,
    pub estimated_download_bytes: Option<u64>,
    pub created_at_ms: u64,
    pub expires_at_ms: u64,
    pub consumed: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TaskRecord {
    pub interface: String,
    pub schema_version: u32,
    pub task_id: String,
    pub plan_id: String,
    pub owner_principal: String,
    pub submitted_by_entry: EntryPoint,
    pub idempotency_key: Option<String>,
    pub op: InstallOp,
    pub id: String,
    pub provider: String,
    pub package_id: String,
    pub scope: String,
    pub before_version: Option<String>,
    pub target_version: String,
    pub after_version: Option<String>,
    pub state: TaskState,
    pub retryable: bool,
    pub failure_reason: Option<String>,
    pub attempts: u32,
    pub updated_at_ms: u64,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct IdempotencyBinding {
    pub task_id: String,
    pub plan_id: String,
    pub op: InstallOp,
    pub id: String,
    pub target_version: String,
    pub scope: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PrincipalInstallState {
    pub state_rev: u64,
    pub state_token: String,
    pub open_windows: BTreeSet<String>,
    pub inventory: BTreeMap<String, InstalledRecord>,
    pub plans: BTreeMap<String, PlanRecord>,
    pub tasks: BTreeMap<String, TaskRecord>,
    pub idempotency_index: BTreeMap<String, IdempotencyBinding>,
}

impl Default for PrincipalInstallState {
    fn default() -> Self {
        Self {
            state_rev: 1,
            state_token: "st-1".to_string(),
            open_windows: BTreeSet::new(),
            inventory: BTreeMap::new(),
            plans: BTreeMap::new(),
            tasks: BTreeMap::new(),
            idempotency_index: BTreeMap::new(),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct InstallAuditEvent {
    pub ts_ms: u64,
    pub caller: String,
    pub principal: String,
    pub entry_point: EntryPoint,
    pub action: String,
    pub outcome: String,
    pub target_id: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
struct PersistedState {
    schema_version: u32,
    contract: String,
    catalog_schema: String,
    catalog_revision: String,
    catalog_gen: u64,
    next_plan_seq: u64,
    next_task_seq: u64,
    backend_call_count: u64,
    catalog: BTreeMap<String, CatalogItem>,
    principals: BTreeMap<String, PrincipalInstallState>,
    audit: VecDeque<InstallAuditEvent>,
}

impl Default for PersistedState {
    fn default() -> Self {
        Self {
            schema_version: ACS_INSTALL_SCHEMA,
            contract: ACS_INSTALL_CONTRACT.to_string(),
            catalog_schema: AUTO_INSTALL_CATALOG_SCHEMA.to_string(),
            catalog_revision: "rev-0".to_string(),
            catalog_gen: 0,
            next_plan_seq: 1,
            next_task_seq: 1,
            backend_call_count: 0,
            catalog: BTreeMap::new(),
            principals: BTreeMap::new(),
            audit: VecDeque::new(),
        }
    }
}

// ============================================================================
// Request & Response DTOs
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SetCatalogRequest {
    pub caller: String,
    pub interface_version: String,
    pub catalog_schema: String,
    pub catalog_revision: String,
    pub items: Vec<CatalogItem>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SeedInventoryRequest {
    pub caller: String,
    pub principal: String,
    pub interface_version: String,
    pub records: Vec<InstalledRecord>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CatalogEntryView {
    pub id: String,
    pub title: String,
    pub item_kind: ItemKind,
    pub availability: Availability,
    pub installed: bool,
    pub installed_version: Option<String>,
    pub ownership: Option<Ownership>,
    pub actions: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CatalogSearchView {
    pub interface: String,
    pub schema_version: u32,
    pub catalog_revision: String,
    pub query: String,
    pub query_rev: u64,
    pub entries: Vec<CatalogEntryView>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InventoryView {
    pub interface: String,
    pub schema_version: u32,
    pub state_token: String,
    pub entries: Vec<InstalledRecord>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SubmitReceipt {
    pub interface: String,
    pub schema_version: u32,
    pub task_id: String,
    pub plan_id: String,
    pub status: String,
    pub state: TaskState,
    pub submitted_by_entry: EntryPoint,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WindowLifecycleReceipt {
    pub window_id: String,
    pub open_windows: usize,
    pub active_tasks: usize,
    pub can_exit: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum DriveOutcome {
    Succeed,
    FailRetryable,
    FailFatal,
    Cancel,
    Interrupt,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InstallStatus {
    pub contract: String,
    pub upstream_interface: String,
    pub schema_version: u32,
    pub catalog_revision: String,
    pub catalog_count: usize,
    pub principal_count: usize,
    pub backend_call_count: u64,
    pub audit_count: usize,
}

// ============================================================================
// Filesystem security helpers
// ============================================================================

fn validate_path_no_symlinks_to_leaf(path: &Path, label: &str) -> Result<(), InstallCoordError> {
    if path.as_os_str().is_empty() {
        return Err(InstallCoordError::PathRejected {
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
                return Err(InstallCoordError::PathRejected {
                    detail: format!("{label} path cannot contain `..`"),
                });
            }
            Component::Normal(seg) => {
                acc.push(seg);
                match fs::symlink_metadata(&acc) {
                    Ok(meta) => {
                        if meta.file_type().is_symlink() {
                            return Err(InstallCoordError::PathRejected {
                                detail: format!("{label} traverses a symlink"),
                            });
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
                    Err(e) => {
                        return Err(InstallCoordError::IoFailed {
                            detail: format!("inspect {label}: {e}"),
                        });
                    }
                }
            }
        }
    }
    Ok(())
}

fn ensure_private_dir_step_by_step(dir: &Path, label: &str) -> Result<(), InstallCoordError> {
    validate_path_no_symlinks_to_leaf(dir, label)?;
    let mut acc = PathBuf::new();
    for comp in dir.components() {
        match comp {
            Component::Prefix(p) => acc.push(p.as_os_str()),
            Component::RootDir => acc.push(comp.as_os_str()),
            Component::CurDir => continue,
            Component::ParentDir => {
                return Err(InstallCoordError::PathRejected {
                    detail: format!("{label} cannot contain `..`"),
                });
            }
            Component::Normal(seg) => {
                acc.push(seg);
                match fs::symlink_metadata(&acc) {
                    Ok(meta) => {
                        if meta.file_type().is_symlink() || !meta.is_dir() {
                            return Err(InstallCoordError::PathRejected {
                                detail: format!("{label} component is not a real directory"),
                            });
                        }
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                        fs::create_dir(&acc).map_err(|err| InstallCoordError::IoFailed {
                            detail: format!("create {label}: {err}"),
                        })?;
                        #[cfg(unix)]
                        {
                            use std::os::unix::fs::PermissionsExt;
                            let _ = fs::set_permissions(&acc, fs::Permissions::from_mode(0o700));
                        }
                    }
                    Err(e) => {
                        return Err(InstallCoordError::IoFailed {
                            detail: format!("stat {label}: {e}"),
                        });
                    }
                }
            }
        }
    }
    Ok(())
}

fn state_file_exists_strict(state_dir: &Path, file_name: &str) -> Result<bool, InstallCoordError> {
    validate_path_no_symlinks_to_leaf(state_dir, "state_dir")?;
    match fs::symlink_metadata(state_dir) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(false),
        Err(e) => {
            return Err(InstallCoordError::IoFailed {
                detail: format!("stat state_dir: {e}"),
            });
        }
        Ok(meta) => {
            if meta.file_type().is_symlink() || !meta.is_dir() {
                return Err(InstallCoordError::PathRejected {
                    detail: "state_dir is not a real directory".into(),
                });
            }
        }
    }
    let state_path = state_dir.join(file_name);
    validate_path_no_symlinks_to_leaf(&state_path, "state_file")?;
    match fs::symlink_metadata(&state_path) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(InstallCoordError::IoFailed {
            detail: format!("stat state_file: {e}"),
        }),
        Ok(meta) => {
            if meta.file_type().is_symlink() || !meta.is_file() {
                return Err(InstallCoordError::PathRejected {
                    detail: "state_file is not a regular file".into(),
                });
            }
            Ok(true)
        }
    }
}

fn atomic_write_private(path: &Path, bytes: &[u8]) -> Result<(), InstallCoordError> {
    validate_path_no_symlinks_to_leaf(path, "atomic_write")?;
    let parent = path.parent().ok_or_else(|| InstallCoordError::PathRejected {
        detail: "target has no parent".into(),
    })?;
    ensure_private_dir_step_by_step(parent, "atomic_write_parent")?;
    let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp_path = parent.join(format!(
        ".tmp-acs-install-{}-{}-{seq}",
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
    let mut f = opts.open(&tmp_path).map_err(|e| InstallCoordError::IoFailed {
        detail: format!("create temp file: {e}"),
    })?;
    if let Err(e) = f.write_all(bytes).and_then(|_| f.sync_all()) {
        let _ = fs::remove_file(&tmp_path);
        return Err(InstallCoordError::IoFailed {
            detail: format!("write temp file: {e}"),
        });
    }
    drop(f);
    fs::rename(&tmp_path, path).map_err(|e| {
        let _ = fs::remove_file(&tmp_path);
        InstallCoordError::IoFailed {
            detail: format!("rename temp file: {e}"),
        }
    })
}

struct StateLockGuard {
    file: File,
}

impl StateLockGuard {
    fn acquire(state_dir: &Path) -> Result<Self, InstallCoordError> {
        ensure_private_dir_step_by_step(state_dir, "state_dir")?;
        let lock_path = state_dir.join("acs-install.lock");
        validate_path_no_symlinks_to_leaf(&lock_path, "state_lock")?;
        if let Ok(meta) = fs::symlink_metadata(&lock_path) {
            if meta.file_type().is_symlink() || !meta.is_file() {
                return Err(InstallCoordError::PathRejected {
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
        let file = opts.open(&lock_path).map_err(|e| InstallCoordError::IoFailed {
            detail: format!("open lock: {e}"),
        })?;
        file.lock().map_err(|e| InstallCoordError::IoFailed {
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

// ============================================================================
// Service Implementation
// ============================================================================

pub struct InstallCoordinatorService {
    state_dir: PathBuf,
}

impl InstallCoordinatorService {
    pub fn new(state_dir: PathBuf) -> Self {
        Self { state_dir }
    }

    fn state_path(&self) -> PathBuf {
        self.state_dir.join("acs-install-state.json")
    }

    fn quarantine_corrupt(&self, detail: String) -> InstallCoordError {
        let path = self.state_path();
        let mut bak_path = None;
        for _ in 0..16 {
            let candidate = self.state_dir.join(format!(
                "acs-install-state.json.corrupt.bak.{}-{}-{}",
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
        InstallCoordError::CorruptState {
            detail,
            quarantine_path: q,
        }
    }

    fn validate_state(st: &PersistedState) -> Result<(), String> {
        if st.schema_version != ACS_INSTALL_SCHEMA {
            return Err(format!("unsupported schema_version {}", st.schema_version));
        }
        if st.contract != ACS_INSTALL_CONTRACT {
            return Err(format!("unexpected contract `{}`", st.contract));
        }
        if st.catalog_schema != AUTO_INSTALL_CATALOG_SCHEMA {
            return Err(format!("unexpected catalog_schema `{}`", st.catalog_schema));
        }
        validate_id(&st.catalog_revision, "catalog_revision").map_err(|e| e.to_string())?;
        if st.next_plan_seq == 0 || st.next_task_seq == 0 {
            return Err("next_plan_seq and next_task_seq must be >= 1".into());
        }
        if st.catalog.len() > MAX_CATALOG_ITEMS {
            return Err("catalog exceeds MAX_CATALOG_ITEMS".into());
        }
        for (k, item) in &st.catalog {
            if k != &item.id {
                return Err(format!("catalog key `{k}` != `{}`", item.id));
            }
            item.validate()?;
        }
        if st.principals.len() > MAX_PRINCIPALS {
            return Err("principals exceeds MAX_PRINCIPALS".into());
        }
        let mut max_plan_num: u64 = 0;
        let mut max_task_num: u64 = 0;
        for (p, ps) in &st.principals {
            validate_id(p, "principal").map_err(|e| e.to_string())?;
            if ps.state_rev == 0 || ps.state_token != format!("st-{}", ps.state_rev) {
                return Err(format!("principal `{p}` state_token/state_rev mismatch"));
            }
            if ps.open_windows.len() > MAX_OPEN_WINDOWS {
                return Err("open_windows exceeds cap".into());
            }
            for w in &ps.open_windows {
                validate_id(w, "window_id").map_err(|e| e.to_string())?;
            }
            if ps.inventory.len() > MAX_CATALOG_ITEMS {
                return Err("inventory exceeds MAX_CATALOG_ITEMS".into());
            }
            for (ik, ir) in &ps.inventory {
                if ik != &ir.id {
                    return Err(format!("inventory key `{ik}` != `{}`", ir.id));
                }
                validate_id(&ir.id, "inventory.id").map_err(|e| e.to_string())?;
                validate_id(&ir.package_id, "inventory.package_id").map_err(|e| e.to_string())?;
                validate_id(&ir.version, "inventory.version").map_err(|e| e.to_string())?;
                if !ALLOWED_PROVIDERS.contains(&ir.provider.as_str()) {
                    return Err(format!("inventory invalid provider `{}`", ir.provider));
                }
                if !ALLOWED_SCOPES.contains(&ir.scope.as_str()) {
                    return Err(format!("inventory invalid scope `{}`", ir.scope));
                }
            }
            if ps.plans.len() > MAX_PLANS_PER_PRINCIPAL {
                return Err("plans exceeds per-principal cap".into());
            }
            for (pk, plan) in &ps.plans {
                if pk != &plan.plan_id || &plan.owner_principal != p {
                    return Err("plan key or owner mismatch".into());
                }
                if plan.interface != AUTO_INSTALL_INTERFACE
                    || plan.schema_version != ACS_INSTALL_SCHEMA
                {
                    return Err("plan interface/schema invalid".into());
                }
                validate_id(&plan.plan_id, "plan_id").map_err(|e| e.to_string())?;
                if let Some(n) = plan.plan_id.strip_prefix("plan-").and_then(|s| s.parse::<u64>().ok()) {
                    max_plan_num = max_plan_num.max(n);
                }
                validate_id(&plan.id, "plan.id").map_err(|e| e.to_string())?;
                validate_id(&plan.package_id, "plan.package_id").map_err(|e| e.to_string())?;
                validate_id(&plan.target_version, "plan.target_version")
                    .map_err(|e| e.to_string())?;
                if let Some(ref cv) = plan.current_version {
                    validate_id(cv, "plan.current_version").map_err(|e| e.to_string())?;
                }
                validate_id(&plan.catalog_revision, "plan.catalog_revision")
                    .map_err(|e| e.to_string())?;
                validate_id(&plan.state_token, "plan.state_token").map_err(|e| e.to_string())?;
                if !ALLOWED_PROVIDERS.contains(&plan.provider.as_str())
                    || !ALLOWED_SCOPES.contains(&plan.scope.as_str())
                {
                    return Err("plan provider/scope invalid".into());
                }
                if plan.expires_at_ms < plan.created_at_ms
                    || plan.expires_at_ms > plan.created_at_ms.saturating_add(PLAN_TTL_MS)
                {
                    return Err("plan expires_at_ms out of allowed TTL window".into());
                }
                let expected_digest = compute_confirmation_digest(
                    &plan.owner_principal,
                    &plan.plan_id,
                    plan.op,
                    &plan.provider,
                    &plan.package_id,
                    &plan.target_version,
                    &plan.scope,
                    &plan.catalog_revision,
                    plan.catalog_gen,
                    &plan.state_token,
                );
                if plan.confirmation_digest != expected_digest {
                    return Err("plan confirmation_digest integrity mismatch".into());
                }
            }
            if ps.tasks.len() > MAX_TASKS_PER_PRINCIPAL {
                return Err("tasks exceeds per-principal cap".into());
            }
            for (tk, task) in &ps.tasks {
                if tk != &task.task_id || &task.owner_principal != p {
                    return Err("task key or owner mismatch".into());
                }
                if task.interface != AUTO_INSTALL_INTERFACE
                    || task.schema_version != ACS_INSTALL_SCHEMA
                {
                    return Err("task interface/schema invalid".into());
                }
                validate_id(&task.task_id, "task_id").map_err(|e| e.to_string())?;
                if let Some(n) = task.task_id.strip_prefix("task-").and_then(|s| s.parse::<u64>().ok()) {
                    max_task_num = max_task_num.max(n);
                }
                validate_id(&task.plan_id, "task.plan_id").map_err(|e| e.to_string())?;
                validate_id(&task.id, "task.id").map_err(|e| e.to_string())?;
                validate_id(&task.package_id, "task.package_id").map_err(|e| e.to_string())?;
                validate_id(&task.target_version, "task.target_version")
                    .map_err(|e| e.to_string())?;
                if let Some(ref bv) = task.before_version {
                    validate_id(bv, "task.before_version").map_err(|e| e.to_string())?;
                }
                if let Some(ref av) = task.after_version {
                    validate_id(av, "task.after_version").map_err(|e| e.to_string())?;
                }
                if let Some(ref ik) = task.idempotency_key {
                    validate_id(ik, "task.idempotency_key").map_err(|e| e.to_string())?;
                }
                if let Some(ref fr) = task.failure_reason {
                    if fr.len() > MAX_TEXT_BYTES {
                        return Err("task.failure_reason exceeds MAX_TEXT_BYTES".into());
                    }
                }
                if !ALLOWED_PROVIDERS.contains(&task.provider.as_str())
                    || !ALLOWED_SCOPES.contains(&task.scope.as_str())
                {
                    return Err("task provider/scope invalid".into());
                }
                if task.attempts == 0 {
                    return Err("task attempts must be >= 1".into());
                }
                if task.retryable && !matches!(task.state, TaskState::Failed | TaskState::Interrupted)
                {
                    return Err("retryable may only be true for Failed or Interrupted tasks".into());
                }
                if task.state == TaskState::Succeeded && task.failure_reason.is_some() {
                    return Err("succeeded task cannot carry failure_reason".into());
                }
            }
            if ps.idempotency_index.len() > MAX_TASKS_PER_PRINCIPAL {
                return Err("idempotency_index exceeds cap".into());
            }
            for (ik, bind) in &ps.idempotency_index {
                validate_id(ik, "idempotency_key").map_err(|e| e.to_string())?;
                validate_id(&bind.plan_id, "bind.plan_id").map_err(|e| e.to_string())?;
                validate_id(&bind.id, "bind.id").map_err(|e| e.to_string())?;
                validate_id(&bind.target_version, "bind.target_version")
                    .map_err(|e| e.to_string())?;
                if !ALLOWED_SCOPES.contains(&bind.scope.as_str()) {
                    return Err("bind.scope invalid".into());
                }
                let Some(t) = ps.tasks.get(&bind.task_id) else {
                    return Err("idempotency_index references missing task".into());
                };
                if t.plan_id != bind.plan_id
                    || t.op != bind.op
                    || t.id != bind.id
                    || t.target_version != bind.target_version
                    || t.scope != bind.scope
                {
                    return Err("idempotency_index binding disagrees with referenced task".into());
                }
            }
        }
        if st.next_plan_seq <= max_plan_num {
            return Err("next_plan_seq must exceed max existing plan sequence".into());
        }
        if st.next_task_seq <= max_task_num {
            return Err("next_task_seq must exceed max existing task sequence".into());
        }
        if st.audit.len() > MAX_AUDIT_EVENTS {
            return Err("audit exceeds MAX_AUDIT_EVENTS".into());
        }
        for ev in &st.audit {
            check_caller_read(&ev.caller).map_err(|e| e.to_string())?;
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

    fn load_locked(&self) -> Result<PersistedState, InstallCoordError> {
        let path = self.state_path();
        validate_path_no_symlinks_to_leaf(&path, "state_file")?;
        let meta = match fs::symlink_metadata(&path) {
            Ok(m) => m,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                return Ok(PersistedState::default());
            }
            Err(e) => {
                return Err(InstallCoordError::IoFailed {
                    detail: format!("stat state: {e}"),
                });
            }
        };
        if meta.file_type().is_symlink() || !meta.is_file() {
            return Err(InstallCoordError::PathRejected {
                detail: "state file is not a regular file".into(),
            });
        }
        if meta.len() > MAX_STATE_FILE_BYTES as u64 {
            return Err(self.quarantine_corrupt("state file exceeds max size".into()));
        }
        let raw = fs::read(&path).map_err(|e| InstallCoordError::IoFailed {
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

    fn save_locked(&self, st: &PersistedState) -> Result<(), InstallCoordError> {
        if let Err(reason) = Self::validate_state(st) {
            return Err(InstallCoordError::CorruptState {
                detail: format!("refusing to persist invalid state: {reason}"),
                quarantine_path: None,
            });
        }
        let bytes = serde_json::to_vec_pretty(st).map_err(|e| InstallCoordError::IoFailed {
            detail: format!("encode state: {e}"),
        })?;
        atomic_write_private(&self.state_path(), &bytes)
    }

    fn push_audit(
        st: &mut PersistedState,
        caller: &str,
        principal: &str,
        ep: EntryPoint,
        action: &str,
        outcome: &str,
        target_id: Option<&str>,
    ) {
        if st.audit.len() >= MAX_AUDIT_EVENTS {
            st.audit.pop_front();
        }
        st.audit.push_back(InstallAuditEvent {
            ts_ms: now_ms(),
            caller: caller.to_string(),
            principal: principal.to_string(),
            entry_point: ep,
            action: action.to_string(),
            outcome: outcome.to_string(),
            target_id: target_id.map(str::to_string),
        });
    }

    fn ensure_principal_mut<'a>(
        st: &'a mut PersistedState,
        principal: &str,
    ) -> Result<&'a mut PrincipalInstallState, InstallCoordError> {
        if !st.principals.contains_key(principal) && st.principals.len() >= MAX_PRINCIPALS {
            return Err(InstallCoordError::CapacityExceeded {
                detail: "principals at capacity".into(),
            });
        }
        Ok(st.principals.entry(principal.to_string()).or_default())
    }

    fn bump_state_token(ps: &mut PrincipalInstallState) {
        ps.state_rev = ps.state_rev.saturating_add(1);
        ps.state_token = format!("st-{}", ps.state_rev);
    }

    fn derive_actions(item: &CatalogItem, installed: Option<&InstalledRecord>) -> Vec<String> {
        if item.item_kind == ItemKind::SystemInstaller || item.availability == Availability::Unsupported {
            return Vec::new();
        }
        if item.item_kind == ItemKind::Environment && !item.support_install {
            return Vec::new();
        }
        let mut actions = Vec::new();
        match installed {
            None => {
                if item.support_install {
                    actions.push("install".into());
                }
            }
            Some(rec) => {
                if rec.ownership == Ownership::Managed {
                    if item.support_update && rec.version != item.version {
                        actions.push("update".into());
                    }
                    if item.support_uninstall {
                        actions.push("uninstall".into());
                    }
                }
            }
        }
        actions
    }

    /// Host admin updates the trusted software catalog (`auto-install-catalog/1`).
    pub fn set_catalog(&self, req: SetCatalogRequest) -> Result<InstallStatus, InstallCoordError> {
        check_interface_version(&req.interface_version)?;
        let _ = check_caller_read(&req.caller)?;
        if req.caller != "desktop-host" {
            return Err(InstallCoordError::PermissionDenied {
                detail: "only `desktop-host` may update the trusted catalog".into(),
            });
        }
        if req.catalog_schema != AUTO_INSTALL_CATALOG_SCHEMA {
            return Err(InstallCoordError::InvalidSchema {
                detail: format!("invalid catalog_schema `{}`", req.catalog_schema),
            });
        }
        validate_id(&req.catalog_revision, "catalog_revision")?;
        if req.items.len() > MAX_CATALOG_ITEMS {
            return Err(InstallCoordError::CapacityExceeded {
                detail: "catalog items exceeds cap".into(),
            });
        }
        let mut map = BTreeMap::new();
        for item in req.items {
            item.validate()
                .map_err(|d| InstallCoordError::InvalidSchema { detail: d })?;
            if map.contains_key(&item.id) {
                return Err(InstallCoordError::InvalidSchema {
                    detail: format!("duplicate catalog id `{}`", item.id),
                });
            }
            map.insert(item.id.clone(), item);
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        st.catalog_schema = req.catalog_schema;
        st.catalog_revision = req.catalog_revision;
        st.catalog_gen = st.catalog_gen.saturating_add(1);
        st.catalog = map;
        st.backend_call_count = st.backend_call_count.saturating_add(1);
        Self::push_audit(
            &mut st,
            &req.caller,
            "host",
            EntryPoint::HostAdmin,
            "set_catalog",
            "ok",
            None,
        );
        self.save_locked(&st)?;
        Ok(Self::build_status(&st))
    }

    /// Host admin seeds initial inventory (e.g. `Ownership::System` preinstalled or `Ownership::External` items).
    pub fn seed_inventory(
        &self,
        req: SeedInventoryRequest,
    ) -> Result<InventoryView, InstallCoordError> {
        check_interface_version(&req.interface_version)?;
        let _ = check_caller_read(&req.caller)?;
        if req.caller != "desktop-host" {
            return Err(InstallCoordError::PermissionDenied {
                detail: "only `desktop-host` may seed observed inventory".into(),
            });
        }
        validate_id(&req.principal, "principal")?;
        if req.records.len() > MAX_CATALOG_ITEMS {
            return Err(InstallCoordError::CapacityExceeded {
                detail: "seed_inventory records exceeds MAX_CATALOG_ITEMS".into(),
            });
        }
        let mut seen = BTreeSet::new();
        for r in &req.records {
            validate_id(&r.id, "record.id")?;
            if !seen.insert(r.id.as_str()) {
                return Err(InstallCoordError::InvalidSchema {
                    detail: format!("duplicate inventory record id `{}`", r.id),
                });
            }
            validate_id(&r.package_id, "record.package_id")?;
            validate_id(&r.version, "record.version")?;
            if !ALLOWED_PROVIDERS.contains(&r.provider.as_str()) {
                return Err(InstallCoordError::InvalidArgument {
                    detail: format!("unsupported provider `{}`", r.provider),
                });
            }
            if !ALLOWED_SCOPES.contains(&r.scope.as_str()) {
                return Err(InstallCoordError::UnsupportedScope {
                    scope: r.scope.clone(),
                });
            }
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let ps = Self::ensure_principal_mut(&mut st, &req.principal)?;
        let new_count = req
            .records
            .iter()
            .filter(|r| !ps.inventory.contains_key(&r.id))
            .count();
        if ps.inventory.len().saturating_add(new_count) > MAX_CATALOG_ITEMS {
            return Err(InstallCoordError::CapacityExceeded {
                detail: "principal inventory exceeds MAX_CATALOG_ITEMS".into(),
            });
        }
        for r in req.records {
            ps.inventory.insert(r.id.clone(), r);
        }
        Self::bump_state_token(ps);
        let view = InventoryView {
            interface: AUTO_INSTALL_INTERFACE.to_string(),
            schema_version: ACS_INSTALL_SCHEMA,
            state_token: ps.state_token.clone(),
            entries: ps.inventory.values().cloned().collect(),
        };
        st.backend_call_count = st.backend_call_count.saturating_add(1);
        Self::push_audit(
            &mut st,
            &req.caller,
            &req.principal,
            EntryPoint::HostAdmin,
            "seed_inventory",
            "ok",
            None,
        );
        self.save_locked(&st)?;
        Ok(view)
    }

    /// Pure-text catalog search (read-only, zero disk/lock writes on missing/empty dir).
    pub fn search_catalog(
        &self,
        caller: &str,
        principal: &str,
        interface_version: &str,
        query: &str,
        query_rev: u64,
    ) -> Result<CatalogSearchView, InstallCoordError> {
        check_interface_version(interface_version)?;
        let _ep = check_caller_read(caller)?;
        validate_id(principal, "principal")?;
        if query.len() > MAX_TEXT_BYTES {
            return Err(InstallCoordError::InvalidArgument {
                detail: "query too long".into(),
            });
        }

        let st = if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
            PersistedState::default()
        } else {
            let _lock = StateLockGuard::acquire(&self.state_dir)?;
            self.load_locked()?
        };
        let ps = st.principals.get(principal);
        let q_lower = query.to_ascii_lowercase();
        let entries = st
            .catalog
            .values()
            .filter(|item| {
                q_lower.is_empty()
                    || item.id.to_ascii_lowercase().contains(&q_lower)
                    || item.title.to_ascii_lowercase().contains(&q_lower)
                    || item.summary.to_ascii_lowercase().contains(&q_lower)
            })
            .map(|item| {
                let rec = ps.and_then(|p| p.inventory.get(&item.id));
                CatalogEntryView {
                    id: item.id.clone(),
                    title: item.title.clone(),
                    item_kind: item.item_kind,
                    availability: item.availability,
                    installed: rec.is_some(),
                    installed_version: rec.map(|r| r.version.clone()),
                    ownership: rec.map(|r| r.ownership),
                    actions: Self::derive_actions(item, rec),
                }
            })
            .collect();

        Ok(CatalogSearchView {
            interface: AUTO_INSTALL_INTERFACE.to_string(),
            schema_version: ACS_INSTALL_SCHEMA,
            catalog_revision: st.catalog_revision,
            query: query.to_string(),
            query_rev,
            entries,
        })
    }

    /// Read-only authoritative inventory readback (zero disk/lock writes on missing/empty dir).
    pub fn inventory(
        &self,
        caller: &str,
        principal: &str,
        interface_version: &str,
    ) -> Result<InventoryView, InstallCoordError> {
        check_interface_version(interface_version)?;
        let _ep = check_caller_read(caller)?;
        validate_id(principal, "principal")?;
        let st = if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
            PersistedState::default()
        } else {
            let _lock = StateLockGuard::acquire(&self.state_dir)?;
            self.load_locked()?
        };
        let ps = st.principals.get(principal).cloned().unwrap_or_default();
        Ok(InventoryView {
            interface: AUTO_INSTALL_INTERFACE.to_string(),
            schema_version: ACS_INSTALL_SCHEMA,
            state_token: ps.state_token,
            entries: ps.inventory.into_values().collect(),
        })
    }

    fn build_plan_locked(
        st: &mut PersistedState,
        ep: EntryPoint,
        principal: &str,
        op: InstallOp,
        app_id: &str,
        scope: &str,
        now_ts: u64,
    ) -> Result<PlanRecord, InstallCoordError> {
        let item = st
            .catalog
            .get(app_id)
            .cloned()
            .ok_or_else(|| InstallCoordError::UnknownId {
                id: app_id.to_string(),
            })?;
        if item.item_kind == ItemKind::SystemInstaller {
            return Err(InstallCoordError::SystemInstallerSeparated {
                detail: format!("`{app_id}` is an OS system installer and separated from user software install"),
            });
        }
        if item.availability == Availability::Unsupported {
            return Err(InstallCoordError::PlatformUnsupported {
                detail: format!("`{app_id}` is not supported on this platform"),
            });
        }
        if item.item_kind == ItemKind::Environment && !item.support_install {
            return Err(InstallCoordError::UnsupportedAction {
                detail: format!("environment `{app_id}` is not ready for installation actions"),
            });
        }
        if scope != item.scope {
            return Err(InstallCoordError::UnsupportedScope {
                scope: scope.to_string(),
            });
        }

        let ps = Self::ensure_principal_mut(st, principal)?;
        let existing = ps.inventory.get(app_id).cloned();
        match op {
            InstallOp::Install => {
                if !item.support_install {
                    return Err(InstallCoordError::UnsupportedAction {
                        detail: format!("install unsupported for `{app_id}`"),
                    });
                }
                if let Some(ref rec) = existing {
                    if rec.ownership != Ownership::Managed {
                        return Err(InstallCoordError::NotManaged {
                            detail: format!("`{app_id}` is owned by `{:?}` (read-only)", rec.ownership),
                        });
                    }
                    return Err(InstallCoordError::UnsupportedAction {
                        detail: format!("`{app_id}` is already installed"),
                    });
                }
            }
            InstallOp::Update => {
                if !item.support_update {
                    return Err(InstallCoordError::UnsupportedAction {
                        detail: format!("update unsupported for `{app_id}`"),
                    });
                }
                let Some(ref rec) = existing else {
                    return Err(InstallCoordError::UnsupportedAction {
                        detail: format!("`{app_id}` is not installed"),
                    });
                };
                if rec.ownership != Ownership::Managed {
                    return Err(InstallCoordError::NotManaged {
                        detail: format!("`{app_id}` is owned by `{:?}` (read-only)", rec.ownership),
                    });
                }
                if rec.version == item.version {
                    return Err(InstallCoordError::UnsupportedAction {
                        detail: format!("`{app_id}` is already at version `{}`", item.version),
                    });
                }
            }
            InstallOp::Uninstall => {
                if !item.support_uninstall {
                    return Err(InstallCoordError::UnsupportedAction {
                        detail: format!("uninstall unsupported for `{app_id}`"),
                    });
                }
                let Some(ref rec) = existing else {
                    return Err(InstallCoordError::UnsupportedAction {
                        detail: format!("`{app_id}` is not installed"),
                    });
                };
                if rec.ownership != Ownership::Managed {
                    return Err(InstallCoordError::NotManaged {
                        detail: format!("`{app_id}` is owned by `{:?}` (read-only)", rec.ownership),
                    });
                }
            }
        }

        if ps.plans.len() >= MAX_PLANS_PER_PRINCIPAL {
            return Err(InstallCoordError::CapacityExceeded {
                detail: "plans at per-principal capacity".into(),
            });
        }
        let state_token = ps.state_token.clone();
        let catalog_revision = st.catalog_revision.clone();
        let catalog_gen = st.catalog_gen;
        let seq = st.next_plan_seq;
        st.next_plan_seq = st.next_plan_seq.saturating_add(1);
        let plan_id = format!("plan-{seq}");
        let digest = compute_confirmation_digest(
            principal,
            &plan_id,
            op,
            &item.provider,
            &item.package_id,
            &item.version,
            &item.scope,
            &catalog_revision,
            catalog_gen,
            &state_token,
        );
        let plan = PlanRecord {
            interface: AUTO_INSTALL_INTERFACE.to_string(),
            schema_version: ACS_INSTALL_SCHEMA,
            plan_id: plan_id.clone(),
            owner_principal: principal.to_string(),
            created_by_entry: ep,
            op,
            id: item.id,
            provider: item.provider,
            package_id: item.package_id,
            scope: item.scope,
            current_version: existing.map(|e| e.version),
            target_version: item.version,
            catalog_revision,
            catalog_gen,
            state_token,
            confirmation_digest: digest,
            requires_elevation: false,
            estimated_download_bytes: item.estimated_download_bytes,
            created_at_ms: now_ts,
            expires_at_ms: now_ts.saturating_add(PLAN_TTL_MS),
            consumed: false,
        };
        st.principals
            .get_mut(principal)
            .unwrap()
            .plans
            .insert(plan_id, plan.clone());
        Ok(plan)
    }

    /// Generate a one-shot target-bound preview `Plan` (does NOT modify inventory or create tasks).
    pub fn create_plan(
        &self,
        caller: &str,
        principal: &str,
        interface_version: &str,
        op: InstallOp,
        app_id: &str,
        scope: &str,
        now_ts: u64,
    ) -> Result<PlanRecord, InstallCoordError> {
        // Enforce interface & write permissions BEFORE touching state/backend!
        check_interface_version(interface_version)?;
        let ep = check_caller_write(caller, "plan")?;
        validate_id(principal, "principal")?;
        validate_id(app_id, "id")?;
        if !ALLOWED_SCOPES.contains(&scope) {
            return Err(InstallCoordError::UnsupportedScope {
                scope: scope.to_string(),
            });
        }
        if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
            return Err(InstallCoordError::UnknownId {
                id: app_id.to_string(),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        st.backend_call_count = st.backend_call_count.saturating_add(1);
        let plan = Self::build_plan_locked(&mut st, ep, principal, op, app_id, scope, now_ts)?;
        Self::push_audit(
            &mut st,
            caller,
            principal,
            ep,
            "create_plan",
            "ok",
            Some(&plan.plan_id),
        );
        self.save_locked(&st)?;
        Ok(plan)
    }

    /// Submit a user-confirmed `Plan` with SHA-256 target confirmation binding & idempotency key.
    pub fn submit_plan(
        &self,
        caller: &str,
        principal: &str,
        interface_version: &str,
        plan_id: &str,
        confirmed_digest: &str,
        idempotency_key: Option<&str>,
        now_ts: u64,
    ) -> Result<SubmitReceipt, InstallCoordError> {
        check_interface_version(interface_version)?;
        let ep = check_caller_write(caller, "submit")?;
        validate_id(principal, "principal")?;
        validate_id(plan_id, "plan_id")?;
        if let Some(k) = idempotency_key {
            validate_id(k, "idempotency_key")?;
        }
        if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
            return Err(InstallCoordError::PlanUnknown {
                plan_id: plan_id.to_string(),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;

        let catalog_revision = st.catalog_revision.clone();
        let catalog_gen = st.catalog_gen;
        let ps = st
            .principals
            .get(principal)
            .cloned()
            .ok_or_else(|| InstallCoordError::PlanUnknown {
                plan_id: plan_id.to_string(),
            })?;
        let plan = ps
            .plans
            .get(plan_id)
            .cloned()
            .ok_or_else(|| InstallCoordError::PlanUnknown {
                plan_id: plan_id.to_string(),
            })?;

        // Check confirmation target binding FIRST (zero backend_call_count increment on rejection!)
        if confirmed_digest != plan.confirmation_digest {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                ep,
                "submit_plan",
                "confirmation_mismatch",
                Some(plan_id),
            );
            self.save_locked(&st)?;
            return Err(InstallCoordError::ConfirmationMismatch {
                detail: "user confirmation digest does not match target plan binding".into(),
            });
        }

        // Check idempotency key (same key + same target returns existing task; different target -> conflict)
        if let Some(key) = idempotency_key {
            if let Some(bind) = ps.idempotency_index.get(key) {
                if bind.plan_id == plan.plan_id
                    && bind.op == plan.op
                    && bind.id == plan.id
                    && bind.target_version == plan.target_version
                    && bind.scope == plan.scope
                {
                    let existing_task = ps.tasks.get(&bind.task_id).unwrap();
                    st.backend_call_count = st.backend_call_count.saturating_add(1);
                    Self::push_audit(
                        &mut st,
                        caller,
                        principal,
                        ep,
                        "submit_plan",
                        "existing",
                        Some(&existing_task.task_id),
                    );
                    self.save_locked(&st)?;
                    return Ok(SubmitReceipt {
                        interface: AUTO_INSTALL_INTERFACE.to_string(),
                        schema_version: ACS_INSTALL_SCHEMA,
                        task_id: existing_task.task_id.clone(),
                        plan_id: plan.plan_id,
                        status: "existing".to_string(),
                        state: existing_task.state,
                        submitted_by_entry: existing_task.submitted_by_entry,
                    });
                } else {
                    Self::push_audit(
                        &mut st,
                        caller,
                        principal,
                        ep,
                        "submit_plan",
                        "idempotency_conflict",
                        Some(key),
                    );
                    self.save_locked(&st)?;
                    return Err(InstallCoordError::IdempotencyConflict {
                        key: key.to_string(),
                    });
                }
            }
        }

        if plan.consumed {
            return Err(InstallCoordError::PlanUnknown {
                plan_id: plan.plan_id,
            });
        }
        if now_ts < plan.created_at_ms || now_ts > plan.expires_at_ms {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                ep,
                "submit_plan",
                "plan_expired",
                Some(plan_id),
            );
            self.save_locked(&st)?;
            return Err(InstallCoordError::PlanExpired {
                plan_id: plan.plan_id,
            });
        }
        // Reject catalog revision/generation drift, state_token drift, or concurrent active task for same app
        let active_conflict = ps
            .tasks
            .values()
            .any(|t| t.id == plan.id && t.state.is_active());
        if catalog_revision != plan.catalog_revision
            || catalog_gen != plan.catalog_gen
            || ps.state_token != plan.state_token
            || active_conflict
        {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                ep,
                "submit_plan",
                "state_changed",
                Some(plan_id),
            );
            self.save_locked(&st)?;
            return Err(InstallCoordError::StateChanged {
                detail: if active_conflict {
                    format!("an active task already exists for `{}`; wait before submitting another plan", plan.id)
                } else {
                    "catalog or inventory state changed since preview; run plan again".into()
                },
            });
        }
        // Re-verify live catalog item matches planned target & policy
        let Some(live_item) = st.catalog.get(&plan.id) else {
            return Err(InstallCoordError::StateChanged {
                detail: format!("`{}` removed from catalog since preview", plan.id),
            });
        };
        if live_item.item_kind == ItemKind::SystemInstaller {
            return Err(InstallCoordError::SystemInstallerSeparated {
                detail: format!("`{}` is a system installer", plan.id),
            });
        }
        if live_item.availability == Availability::Unsupported {
            return Err(InstallCoordError::PlatformUnsupported {
                detail: format!("`{}` is no longer supported", plan.id),
            });
        }
        if live_item.item_kind == ItemKind::Environment && !live_item.support_install {
            return Err(InstallCoordError::UnsupportedAction {
                detail: format!("environment `{}` is not ready", plan.id),
            });
        }
        if live_item.provider != plan.provider
            || live_item.package_id != plan.package_id
            || live_item.scope != plan.scope
            || live_item.version != plan.target_version
        {
            return Err(InstallCoordError::StateChanged {
                detail: "catalog item target changed since preview".into(),
            });
        }
        if ps.tasks.len() >= MAX_TASKS_PER_PRINCIPAL {
            return Err(InstallCoordError::CapacityExceeded {
                detail: "tasks at per-principal capacity".into(),
            });
        }

        let seq = st.next_task_seq;
        st.next_task_seq = st.next_task_seq.saturating_add(1);
        let task_id = format!("task-{seq}");
        if ps.tasks.contains_key(&task_id) {
            return Err(InstallCoordError::CorruptState {
                detail: format!("task_id `{task_id}` sequence collision"),
                quarantine_path: None,
            });
        }
        st.backend_call_count = st.backend_call_count.saturating_add(1);
        let task = TaskRecord {
            interface: AUTO_INSTALL_INTERFACE.to_string(),
            schema_version: ACS_INSTALL_SCHEMA,
            task_id: task_id.clone(),
            plan_id: plan.plan_id.clone(),
            owner_principal: principal.to_string(),
            submitted_by_entry: ep,
            idempotency_key: idempotency_key.map(str::to_string),
            op: plan.op,
            id: plan.id.clone(),
            provider: plan.provider.clone(),
            package_id: plan.package_id.clone(),
            scope: plan.scope.clone(),
            before_version: plan.current_version.clone(),
            target_version: plan.target_version.clone(),
            after_version: None,
            state: TaskState::Queued,
            retryable: false,
            failure_reason: None,
            attempts: 1,
            updated_at_ms: now_ts,
        };

        let ps_mut = st.principals.get_mut(principal).unwrap();
        if let Some(p_mut) = ps_mut.plans.get_mut(&plan.plan_id) {
            p_mut.consumed = true;
        }
        ps_mut.tasks.insert(task_id.clone(), task);
        if let Some(key) = idempotency_key {
            ps_mut.idempotency_index.insert(
                key.to_string(),
                IdempotencyBinding {
                    task_id: task_id.clone(),
                    plan_id: plan.plan_id.clone(),
                    op: plan.op,
                    id: plan.id,
                    target_version: plan.target_version,
                    scope: plan.scope,
                },
            );
        }

        Self::push_audit(
            &mut st,
            caller,
            principal,
            ep,
            "submit_plan",
            "ok",
            Some(&task_id),
        );
        self.save_locked(&st)?;
        Ok(SubmitReceipt {
            interface: AUTO_INSTALL_INTERFACE.to_string(),
            schema_version: ACS_INSTALL_SCHEMA,
            task_id,
            plan_id: plan.plan_id,
            status: "created".to_string(),
            state: TaskState::Queued,
            submitted_by_entry: ep,
        })
    }

    /// Drive a queued/running task to terminal reconciliation (authoritative runners `auto-man`/`desktop-host` ONLY).
    /// Re-verifies live catalog policy and inventory ownership before applying `Succeed`!
    pub fn drive_task(
        &self,
        caller: &str,
        principal: &str,
        interface_version: &str,
        task_id: &str,
        outcome: DriveOutcome,
        failure_reason: Option<&str>,
        now_ts: u64,
    ) -> Result<TaskRecord, InstallCoordError> {
        check_interface_version(interface_version)?;
        let ep = check_caller_runner(caller)?;
        validate_id(principal, "principal")?;
        validate_id(task_id, "task_id")?;
        if let Some(fr) = failure_reason {
            if fr.len() > MAX_TEXT_BYTES {
                return Err(InstallCoordError::InvalidArgument {
                    detail: "failure_reason too long".into(),
                });
            }
        }
        if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
            return Err(InstallCoordError::TaskUnknown {
                task_id: task_id.to_string(),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;

        let task_snap = st
            .principals
            .get(principal)
            .and_then(|p| p.tasks.get(task_id))
            .cloned()
            .ok_or_else(|| InstallCoordError::TaskUnknown {
                task_id: task_id.to_string(),
            })?;
        if task_snap.state.is_terminal() {
            return Err(InstallCoordError::TaskAlreadyTerminal {
                task_id: task_id.to_string(),
            });
        }

        let op = task_snap.op;
        let app_id = task_snap.id.clone();
        let provider = task_snap.provider.clone();
        let package_id = task_snap.package_id.clone();
        let scope = task_snap.scope.clone();
        let target_version = task_snap.target_version.clone();

        // Before applying `Succeed`, re-verify live catalog item & live inventory ownership/preconditions!
        if outcome == DriveOutcome::Succeed {
            let Some(live_item) = st.catalog.get(&app_id) else {
                return Err(InstallCoordError::StateChanged {
                    detail: format!("`{app_id}` no longer exists in live catalog"),
                });
            };
            if live_item.item_kind == ItemKind::SystemInstaller {
                return Err(InstallCoordError::SystemInstallerSeparated {
                    detail: format!("`{app_id}` is classified as system_installer in live catalog"),
                });
            }
            if live_item.availability == Availability::Unsupported {
                return Err(InstallCoordError::PlatformUnsupported {
                    detail: format!("`{app_id}` is unsupported in live catalog"),
                });
            }
            if live_item.item_kind == ItemKind::Environment && !live_item.support_install {
                return Err(InstallCoordError::UnsupportedAction {
                    detail: format!("environment `{app_id}` is not ready in live catalog"),
                });
            }
            if live_item.provider != provider
                || live_item.package_id != package_id
                || live_item.scope != scope
                || (matches!(op, InstallOp::Install | InstallOp::Update)
                    && live_item.version != target_version)
            {
                return Err(InstallCoordError::StateChanged {
                    detail: "live catalog target drifted since plan creation".into(),
                });
            }
            let op_supported = match op {
                InstallOp::Install => live_item.support_install,
                InstallOp::Update => live_item.support_update,
                InstallOp::Uninstall => live_item.support_uninstall,
            };
            if !op_supported {
                return Err(InstallCoordError::UnsupportedAction {
                    detail: format!("op `{}` no longer supported for `{app_id}`", op.as_str()),
                });
            }

            let live_inv = st
                .principals
                .get(principal)
                .and_then(|p| p.inventory.get(&app_id));
            if let Some(rec) = live_inv {
                if rec.ownership != Ownership::Managed {
                    return Err(InstallCoordError::NotManaged {
                        detail: format!(
                            "live inventory for `{app_id}` is owned by `{:?}` (read-only)",
                            rec.ownership
                        ),
                    });
                }
            }
            match op {
                InstallOp::Install => {
                    if live_inv.is_some() {
                        return Err(InstallCoordError::StateChanged {
                            detail: format!("`{app_id}` is already installed in live inventory"),
                        });
                    }
                }
                InstallOp::Update | InstallOp::Uninstall => {
                    let Some(rec) = live_inv else {
                        return Err(InstallCoordError::StateChanged {
                            detail: format!("`{app_id}` is no longer installed in live inventory"),
                        });
                    };
                    if Some(rec.version.as_str()) != task_snap.before_version.as_deref() {
                        return Err(InstallCoordError::StateChanged {
                            detail: format!("installed version of `{app_id}` changed before execution"),
                        });
                    }
                }
            }
        }

        st.backend_call_count = st.backend_call_count.saturating_add(1);
        let ps = st.principals.get_mut(principal).unwrap();
        let live_after_ver = ps.inventory.get(&app_id).map(|r| r.version.clone());
        let task = ps.tasks.get_mut(task_id).unwrap();

        let outcome_str = match outcome {
            DriveOutcome::Succeed => {
                task.state = TaskState::Succeeded;
                task.retryable = false;
                task.failure_reason = None;
                task.updated_at_ms = now_ts;
                match op {
                    InstallOp::Install | InstallOp::Update => {
                        task.after_version = Some(target_version.clone());
                        ps.inventory.insert(
                            app_id.clone(),
                            InstalledRecord {
                                id: app_id,
                                provider,
                                package_id,
                                scope,
                                version: target_version,
                                ownership: Ownership::Managed,
                            },
                        );
                    }
                    InstallOp::Uninstall => {
                        task.after_version = None;
                        ps.inventory.remove(&app_id);
                    }
                }
                Self::bump_state_token(ps);
                "succeeded"
            }
            DriveOutcome::FailRetryable => {
                task.state = TaskState::Failed;
                task.retryable = true;
                task.after_version = live_after_ver;
                task.failure_reason = Some(
                    failure_reason
                        .unwrap_or("transient provider failure")
                        .to_string(),
                );
                task.updated_at_ms = now_ts;
                "failed"
            }
            DriveOutcome::FailFatal => {
                task.state = TaskState::Failed;
                task.retryable = false;
                task.after_version = live_after_ver;
                task.failure_reason = Some(
                    failure_reason
                        .unwrap_or("fatal provider verification failure")
                        .to_string(),
                );
                task.updated_at_ms = now_ts;
                "failed"
            }
            DriveOutcome::Cancel => {
                task.state = TaskState::Cancelled;
                task.retryable = false;
                task.after_version = live_after_ver;
                task.failure_reason = Some("cancelled before activation".to_string());
                task.updated_at_ms = now_ts;
                "cancelled"
            }
            DriveOutcome::Interrupt => {
                task.state = TaskState::Interrupted;
                task.retryable = true;
                task.after_version = live_after_ver;
                task.failure_reason =
                    Some("interrupted during execution; reconcile required".to_string());
                task.updated_at_ms = now_ts;
                "interrupted"
            }
        };

        let out = ps.tasks.get(task_id).unwrap().clone();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            ep,
            "drive_task",
            outcome_str,
            Some(task_id),
        );
        self.save_locked(&st)?;
        Ok(out)
    }

    /// Retry a retryable Failed/Interrupted task: returns a brand-new Plan ONLY (never auto-submits or activates).
    pub fn retry_task(
        &self,
        caller: &str,
        principal: &str,
        interface_version: &str,
        task_id: &str,
        now_ts: u64,
    ) -> Result<PlanRecord, InstallCoordError> {
        check_interface_version(interface_version)?;
        let ep = check_caller_write(caller, "retry")?;
        validate_id(principal, "principal")?;
        validate_id(task_id, "task_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
            return Err(InstallCoordError::TaskUnknown {
                task_id: task_id.to_string(),
            });
        }

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        st.backend_call_count = st.backend_call_count.saturating_add(1);

        let task = st
            .principals
            .get(principal)
            .and_then(|p| p.tasks.get(task_id))
            .cloned()
            .ok_or_else(|| InstallCoordError::TaskUnknown {
                task_id: task_id.to_string(),
            })?;
        if !matches!(task.state, TaskState::Failed | TaskState::Interrupted) || !task.retryable {
            return Err(InstallCoordError::UnsupportedAction {
                detail: format!(
                    "task `{task_id}` in state `{:?}` (retryable={}) cannot be retried",
                    task.state, task.retryable
                ),
            });
        }

        let new_plan = Self::build_plan_locked(
            &mut st,
            ep,
            principal,
            task.op,
            &task.id,
            &task.scope,
            now_ts,
        )?;
        Self::push_audit(
            &mut st,
            caller,
            principal,
            ep,
            "retry_task",
            "ok",
            Some(&new_plan.plan_id),
        );
        self.save_locked(&st)?;
        Ok(new_plan)
    }

    /// Track opening a UI window (write-capable UI/host callers only; readonly callers rejected).
    pub fn open_window(
        &self,
        caller: &str,
        principal: &str,
        interface_version: &str,
        window_id: &str,
    ) -> Result<WindowLifecycleReceipt, InstallCoordError> {
        check_interface_version(interface_version)?;
        let ep = check_caller_write(caller, "open_window")?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;

        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let ps = Self::ensure_principal_mut(&mut st, principal)?;
        if !ps.open_windows.contains(window_id) && ps.open_windows.len() >= MAX_OPEN_WINDOWS {
            return Err(InstallCoordError::CapacityExceeded {
                detail: "open_windows at capacity".into(),
            });
        }
        ps.open_windows.insert(window_id.to_string());
        let open_windows = ps.open_windows.len();
        let active_tasks = ps.tasks.values().filter(|t| t.state.is_active()).count();
        Self::push_audit(
            &mut st,
            caller,
            principal,
            ep,
            "open_window",
            "ok",
            Some(window_id),
        );
        self.save_locked(&st)?;
        Ok(WindowLifecycleReceipt {
            window_id: window_id.to_string(),
            open_windows,
            active_tasks,
            can_exit: open_windows == 0 && active_tasks == 0,
        })
    }

    /// Close a UI window (write-capable UI/host callers only): NEVER cancels submitted tasks;
    /// closing an unopened window or unknown principal does not create phantom principal entries.
    pub fn close_window(
        &self,
        caller: &str,
        principal: &str,
        interface_version: &str,
        window_id: &str,
    ) -> Result<WindowLifecycleReceipt, InstallCoordError> {
        check_interface_version(interface_version)?;
        let ep = check_caller_write(caller, "close_window")?;
        validate_id(principal, "principal")?;
        validate_id(window_id, "window_id")?;

        if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
            return Ok(WindowLifecycleReceipt {
                window_id: window_id.to_string(),
                open_windows: 0,
                active_tasks: 0,
                can_exit: true,
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let mut st = self.load_locked()?;
        let Some(ps) = st.principals.get_mut(principal) else {
            return Ok(WindowLifecycleReceipt {
                window_id: window_id.to_string(),
                open_windows: 0,
                active_tasks: 0,
                can_exit: true,
            });
        };
        let existed = ps.open_windows.remove(window_id);
        let open_windows = ps.open_windows.len();
        let active_tasks = ps.tasks.values().filter(|t| t.state.is_active()).count();
        if existed {
            Self::push_audit(
                &mut st,
                caller,
                principal,
                ep,
                "close_window",
                "ok",
                Some(window_id),
            );
            self.save_locked(&st)?;
        }
        Ok(WindowLifecycleReceipt {
            window_id: window_id.to_string(),
            open_windows,
            active_tasks,
            can_exit: open_windows == 0 && active_tasks == 0,
        })
    }

    /// Read-only plan readback across CLI / Manager Window / Embedded Entry.
    pub fn get_plan(
        &self,
        caller: &str,
        principal: &str,
        interface_version: &str,
        plan_id: &str,
    ) -> Result<PlanRecord, InstallCoordError> {
        check_interface_version(interface_version)?;
        let _ep = check_caller_read(caller)?;
        validate_id(principal, "principal")?;
        validate_id(plan_id, "plan_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
            return Err(InstallCoordError::PlanUnknown {
                plan_id: plan_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let st = self.load_locked()?;
        st.principals
            .get(principal)
            .and_then(|p| p.plans.get(plan_id))
            .cloned()
            .ok_or_else(|| InstallCoordError::PlanUnknown {
                plan_id: plan_id.to_string(),
            })
    }

    /// Read-only task readback across CLI / Manager Window / Embedded Entry (after window close/reopen).
    pub fn get_task(
        &self,
        caller: &str,
        principal: &str,
        interface_version: &str,
        task_id: &str,
    ) -> Result<TaskRecord, InstallCoordError> {
        check_interface_version(interface_version)?;
        let _ep = check_caller_read(caller)?;
        validate_id(principal, "principal")?;
        validate_id(task_id, "task_id")?;
        if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
            return Err(InstallCoordError::TaskUnknown {
                task_id: task_id.to_string(),
            });
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let st = self.load_locked()?;
        st.principals
            .get(principal)
            .and_then(|p| p.tasks.get(task_id))
            .cloned()
            .ok_or_else(|| InstallCoordError::TaskUnknown {
                task_id: task_id.to_string(),
            })
    }

    /// Read-only list all tasks for a principal across all entry points.
    pub fn list_tasks(
        &self,
        caller: &str,
        principal: &str,
        interface_version: &str,
    ) -> Result<Vec<TaskRecord>, InstallCoordError> {
        check_interface_version(interface_version)?;
        let _ep = check_caller_read(caller)?;
        validate_id(principal, "principal")?;
        if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
            return Ok(Vec::new());
        }
        let _lock = StateLockGuard::acquire(&self.state_dir)?;
        let st = self.load_locked()?;
        Ok(st
            .principals
            .get(principal)
            .map(|p| p.tasks.values().cloned().collect())
            .unwrap_or_default())
    }

    fn build_status(st: &PersistedState) -> InstallStatus {
        InstallStatus {
            contract: ACS_INSTALL_CONTRACT.to_string(),
            upstream_interface: AUTO_INSTALL_INTERFACE.to_string(),
            schema_version: ACS_INSTALL_SCHEMA,
            catalog_revision: st.catalog_revision.clone(),
            catalog_count: st.catalog.len(),
            principal_count: st.principals.len(),
            backend_call_count: st.backend_call_count,
            audit_count: st.audit.len(),
        }
    }

    /// Read-only status (zero disk/lock writes on missing/empty dir).
    pub fn status(&self) -> Result<InstallStatus, InstallCoordError> {
        let st = if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
            PersistedState::default()
        } else {
            let _lock = StateLockGuard::acquire(&self.state_dir)?;
            self.load_locked()?
        };
        Ok(Self::build_status(&st))
    }

    /// Read-only audit tail (zero disk/lock writes on missing/empty dir).
    pub fn audit_tail(&self, limit: usize) -> Result<Vec<InstallAuditEvent>, InstallCoordError> {
        let st = if !state_file_exists_strict(&self.state_dir, "acs-install-state.json")? {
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
// CLI Entry Points (`--acs-install-op`, `--acs-install-verify`)
// ============================================================================

fn arg_val<'a>(args: &'a [String], flag: &str) -> Option<&'a str> {
    args.windows(2).find(|w| w[0] == flag).map(|w| w[1].as_str())
}

fn require_arg<'a>(args: &'a [String], flag: &str) -> Result<&'a str, String> {
    arg_val(args, flag).ok_or_else(|| format!("missing required flag {flag}"))
}

fn parse_op(s: &str) -> Result<InstallOp, String> {
    match s {
        "install" => Ok(InstallOp::Install),
        "update" => Ok(InstallOp::Update),
        "uninstall" => Ok(InstallOp::Uninstall),
        other => Err(format!("invalid --op `{other}`")),
    }
}

fn parse_drive_outcome(s: &str) -> Result<DriveOutcome, String> {
    match s {
        "succeed" => Ok(DriveOutcome::Succeed),
        "fail_retryable" => Ok(DriveOutcome::FailRetryable),
        "fail_fatal" => Ok(DriveOutcome::FailFatal),
        "cancel" => Ok(DriveOutcome::Cancel),
        "interrupt" => Ok(DriveOutcome::Interrupt),
        other => Err(format!("invalid --outcome `{other}`")),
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

pub fn run_install_op_cli(args: &[String]) -> Result<(), String> {
    let op = require_arg(args, "--acs-install-op")?;
    let state_dir = PathBuf::from(require_arg(args, "--state-dir")?);
    let svc = InstallCoordinatorService::new(state_dir);

    let res: Result<serde_json::Value, InstallCoordError> = match op {
        "status" => svc.status().and_then(|v| {
            serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                detail: e.to_string(),
            })
        }),
        "audit-tail" => {
            let limit: usize = arg_val(args, "--limit")
                .unwrap_or("50")
                .parse()
                .map_err(|_| "invalid --limit".to_string())?;
            svc.audit_tail(limit).and_then(|v| {
                serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        "set-catalog" => {
            let raw = read_bounded_json_file(require_arg(args, "--request-json")?)?;
            let req: SetCatalogRequest =
                serde_json::from_slice(&raw).map_err(|e| format!("parse catalog json: {e}"))?;
            svc.set_catalog(req).and_then(|v| {
                serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        "seed-inventory" => {
            let raw = read_bounded_json_file(require_arg(args, "--request-json")?)?;
            let req: SeedInventoryRequest =
                serde_json::from_slice(&raw).map_err(|e| format!("parse seed json: {e}"))?;
            svc.seed_inventory(req).and_then(|v| {
                serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        "search" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let iface = arg_val(args, "--interface").unwrap_or(AUTO_INSTALL_INTERFACE);
            let q = arg_val(args, "--query").unwrap_or("");
            let rev: u64 = arg_val(args, "--query-rev")
                .unwrap_or("1")
                .parse()
                .map_err(|_| "invalid --query-rev".to_string())?;
            svc.search_catalog(caller, principal, iface, q, rev)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "inventory" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let iface = arg_val(args, "--interface").unwrap_or(AUTO_INSTALL_INTERFACE);
            svc.inventory(caller, principal, iface).and_then(|v| {
                serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        "plan" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let iface = arg_val(args, "--interface").unwrap_or(AUTO_INSTALL_INTERFACE);
            let iop = parse_op(require_arg(args, "--op")?)?;
            let app_id = require_arg(args, "--id")?;
            let scope = arg_val(args, "--scope").unwrap_or("user");
            let now_ts: u64 = require_arg(args, "--now-ms")?
                .parse()
                .map_err(|_| "invalid --now-ms".to_string())?;
            svc.create_plan(caller, principal, iface, iop, app_id, scope, now_ts)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "get-plan" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let iface = arg_val(args, "--interface").unwrap_or(AUTO_INSTALL_INTERFACE);
            let plan_id = require_arg(args, "--plan-id")?;
            svc.get_plan(caller, principal, iface, plan_id)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "submit" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let iface = arg_val(args, "--interface").unwrap_or(AUTO_INSTALL_INTERFACE);
            let plan_id = require_arg(args, "--plan-id")?;
            let digest = require_arg(args, "--confirm-digest")?;
            let key = arg_val(args, "--key");
            let now_ts: u64 = require_arg(args, "--now-ms")?
                .parse()
                .map_err(|_| "invalid --now-ms".to_string())?;
            svc.submit_plan(caller, principal, iface, plan_id, digest, key, now_ts)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "drive" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let iface = arg_val(args, "--interface").unwrap_or(AUTO_INSTALL_INTERFACE);
            let task_id = require_arg(args, "--task-id")?;
            let outcome = parse_drive_outcome(require_arg(args, "--outcome")?)?;
            let reason = arg_val(args, "--reason");
            let now_ts: u64 = require_arg(args, "--now-ms")?
                .parse()
                .map_err(|_| "invalid --now-ms".to_string())?;
            svc.drive_task(caller, principal, iface, task_id, outcome, reason, now_ts)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "retry" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let iface = arg_val(args, "--interface").unwrap_or(AUTO_INSTALL_INTERFACE);
            let task_id = require_arg(args, "--task-id")?;
            let now_ts: u64 = require_arg(args, "--now-ms")?
                .parse()
                .map_err(|_| "invalid --now-ms".to_string())?;
            svc.retry_task(caller, principal, iface, task_id, now_ts)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "open-window" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let iface = arg_val(args, "--interface").unwrap_or(AUTO_INSTALL_INTERFACE);
            let wid = require_arg(args, "--window-id")?;
            svc.open_window(caller, principal, iface, wid).and_then(|v| {
                serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        "close-window" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let iface = arg_val(args, "--interface").unwrap_or(AUTO_INSTALL_INTERFACE);
            let wid = require_arg(args, "--window-id")?;
            svc.close_window(caller, principal, iface, wid)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "get-task" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let iface = arg_val(args, "--interface").unwrap_or(AUTO_INSTALL_INTERFACE);
            let task_id = require_arg(args, "--task-id")?;
            svc.get_task(caller, principal, iface, task_id)
                .and_then(|v| {
                    serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                        detail: e.to_string(),
                    })
                })
        }
        "list-tasks" => {
            let caller = require_arg(args, "--caller")?;
            let principal = require_arg(args, "--principal")?;
            let iface = arg_val(args, "--interface").unwrap_or(AUTO_INSTALL_INTERFACE);
            svc.list_tasks(caller, principal, iface).and_then(|v| {
                serde_json::to_value(v).map_err(|e| InstallCoordError::IoFailed {
                    detail: e.to_string(),
                })
            })
        }
        _ => return Err(format!("unknown --acs-install-op `{op}`")),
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

pub fn run_install_verify_cli(args: &[String]) -> Result<(), String> {
    let work_dir = PathBuf::from(require_arg(args, "--work-dir")?);
    validate_path_no_symlinks_to_leaf(&work_dir, "work_dir").map_err(|e| e.to_string())?;
    ensure_private_dir_step_by_step(&work_dir, "work_dir").map_err(|e| e.to_string())?;
    let svc = InstallCoordinatorService::new(work_dir.join("state"));

    svc.set_catalog(SetCatalogRequest {
        caller: "desktop-host".into(),
        interface_version: AUTO_INSTALL_INTERFACE.into(),
        catalog_schema: AUTO_INSTALL_CATALOG_SCHEMA.into(),
        catalog_revision: "rev-1".into(),
        items: vec![
            CatalogItem {
                id: "auto-edit".into(),
                title: "AutoEdit".into(),
                summary: "Code editor".into(),
                item_kind: ItemKind::Application,
                availability: Availability::Supported,
                provider: "auto-pacs".into(),
                package_id: "auto-edit".into(),
                scope: "user".into(),
                version: "0.5.1".into(),
                support_install: true,
                support_update: true,
                support_uninstall: true,
                estimated_download_bytes: Some(12_345_678),
            },
            CatalogItem {
                id: "autonix-live-installer".into(),
                title: "Install AutoOS".into(),
                summary: "OS Installer".into(),
                item_kind: ItemKind::SystemInstaller,
                availability: Availability::Supported,
                provider: "nix".into(),
                package_id: "autonix-live-installer".into(),
                scope: "user".into(),
                version: "1.0.0".into(),
                support_install: true,
                support_update: false,
                support_uninstall: false,
                estimated_download_bytes: None,
            },
        ],
    })
    .map_err(|e| e.to_string())?;

    // Plan from CLI, read from Manager Window, submit from Embedded Entry!
    let plan = svc
        .create_plan(
            "auto-cli",
            "u1",
            AUTO_INSTALL_INTERFACE,
            InstallOp::Install,
            "auto-edit",
            "user",
            10_000,
        )
        .map_err(|e| e.to_string())?;
    let seen_by_store = svc
        .get_plan("auto-store", "u1", AUTO_INSTALL_INTERFACE, &plan.plan_id)
        .map_err(|e| e.to_string())?;
    if seen_by_store.confirmation_digest != plan.confirmation_digest {
        return Err("plan parity mismatch across entry points".into());
    }
    let sub = svc
        .submit_plan(
            "installfp",
            "u1",
            AUTO_INSTALL_INTERFACE,
            &plan.plan_id,
            &plan.confirmation_digest,
            Some("k-1"),
            10_100,
        )
        .map_err(|e| e.to_string())?;
    let _ = svc
        .open_window("auto-store", "u1", AUTO_INSTALL_INTERFACE, "win-store")
        .map_err(|e| e.to_string())?;
    let cls = svc
        .close_window("auto-store", "u1", AUTO_INSTALL_INTERFACE, "win-store")
        .map_err(|e| e.to_string())?;
    if cls.can_exit || cls.active_tasks != 1 {
        return Err("closing window must not cancel active task".into());
    }
    let done = svc
        .drive_task(
            "auto-man",
            "u1",
            AUTO_INSTALL_INTERFACE,
            &sub.task_id,
            DriveOutcome::Succeed,
            None,
            10_500,
        )
        .map_err(|e| e.to_string())?;
    if done.state != TaskState::Succeeded {
        return Err("expected succeeded".into());
    }
    let inv = svc
        .inventory("auto-cli", "u1", AUTO_INSTALL_INTERFACE)
        .map_err(|e| e.to_string())?;
    if inv.entries.len() != 1 || inv.entries[0].id != "auto-edit" {
        return Err("inventory readback mismatch".into());
    }

    println!(
        "{}",
        serde_json::json!({
            "contract": ACS_INSTALL_CONTRACT,
            "upstream_interface": AUTO_INSTALL_INTERFACE,
            "status": "ok"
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

    fn seed_std_catalog(svc: &InstallCoordinatorService) {
        svc.set_catalog(SetCatalogRequest {
            caller: "desktop-host".into(),
            interface_version: AUTO_INSTALL_INTERFACE.into(),
            catalog_schema: AUTO_INSTALL_CATALOG_SCHEMA.into(),
            catalog_revision: "rev-1".into(),
            items: vec![
                CatalogItem {
                    id: "auto-scape".into(),
                    title: "AutoScape".into(),
                    summary: "Browser".into(),
                    item_kind: ItemKind::Application,
                    availability: Availability::Supported,
                    provider: "auto-pacs".into(),
                    package_id: "auto-scape".into(),
                    scope: "user".into(),
                    version: "0.2.0".into(),
                    support_install: true,
                    support_update: true,
                    support_uninstall: true,
                    estimated_download_bytes: Some(50_000_000),
                },
                CatalogItem {
                    id: "firefox-sys".into(),
                    title: "Firefox".into(),
                    summary: "Preinstalled".into(),
                    item_kind: ItemKind::Application,
                    availability: Availability::Supported,
                    provider: "nix".into(),
                    package_id: "firefox".into(),
                    scope: "user".into(),
                    version: "128.0".into(),
                    support_install: false,
                    support_update: false,
                    support_uninstall: true,
                    estimated_download_bytes: None,
                },
                CatalogItem {
                    id: "autonix-live-installer".into(),
                    title: "Install AutoOS".into(),
                    summary: "OS Installer".into(),
                    item_kind: ItemKind::SystemInstaller,
                    availability: Availability::Supported,
                    provider: "nix".into(),
                    package_id: "autonix-live-installer".into(),
                    scope: "user".into(),
                    version: "1.0.0".into(),
                    support_install: true,
                    support_update: false,
                    support_uninstall: false,
                    estimated_download_bytes: None,
                },
            ],
        })
        .unwrap();
    }

    #[test]
    fn acs04_three_entries_confirmation_binding_close_requery_and_failed_not_installed() {
        let dir = std::env::temp_dir().join(format!(
            "acs-install-u1-{}-{}",
            std::process::id(),
            TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        let svc = InstallCoordinatorService::new(dir.clone());
        seed_std_catalog(&svc);

        // Wrong interface & readonly caller rejected with 0 extra backend calls
        let calls_before = svc.status().unwrap().backend_call_count;
        assert!(matches!(
            svc.create_plan("auto-cli", "alice", "auto.install/99", InstallOp::Install, "auto-scape", "user", 1000),
            Err(InstallCoordError::InvalidSchema { .. })
        ));
        assert!(matches!(
            svc.create_plan("readonly-viewer", "alice", AUTO_INSTALL_INTERFACE, InstallOp::Install, "auto-scape", "user", 1000),
            Err(InstallCoordError::PermissionDenied { .. })
        ));
        assert_eq!(svc.status().unwrap().backend_call_count, calls_before);

        // System installer strictly separated
        assert!(matches!(
            svc.create_plan("auto-store", "alice", AUTO_INSTALL_INTERFACE, InstallOp::Install, "autonix-live-installer", "user", 1000),
            Err(InstallCoordError::SystemInstallerSeparated { .. })
        ));

        // Plan from CLI -> wrong digest rejected -> right digest submitted from Store -> window close preserves task
        let plan = svc
            .create_plan("auto-cli", "alice", AUTO_INSTALL_INTERFACE, InstallOp::Install, "auto-scape", "user", 1000)
            .unwrap();
        assert!(matches!(
            svc.submit_plan("auto-store", "alice", AUTO_INSTALL_INTERFACE, &plan.plan_id, "wrong-digest", Some("k1"), 1100),
            Err(InstallCoordError::ConfirmationMismatch { .. })
        ));
        let sub = svc
            .submit_plan("auto-store", "alice", AUTO_INSTALL_INTERFACE, &plan.plan_id, &plan.confirmation_digest, Some("k1"), 1200)
            .unwrap();
        assert_eq!(sub.status, "created");
        // Idempotent replay from embedded entry returns same task
        let dup = svc
            .submit_plan("installfp", "alice", AUTO_INSTALL_INTERFACE, &plan.plan_id, &plan.confirmation_digest, Some("k1"), 1250)
            .unwrap();
        assert_eq!(dup.status, "existing");
        assert_eq!(dup.task_id, sub.task_id);

        // Window close does not cancel task
        svc.open_window("auto-store", "alice", AUTO_INSTALL_INTERFACE, "w1").unwrap();
        let closed = svc.close_window("auto-store", "alice", AUTO_INSTALL_INTERFACE, "w1").unwrap();
        assert!(!closed.can_exit && closed.active_tasks == 1);

        // Fail retryable -> NEVER shown as installed!
        let failed = svc
            .drive_task("auto-man", "alice", AUTO_INSTALL_INTERFACE, &sub.task_id, DriveOutcome::FailRetryable, Some("network reset"), 1500)
            .unwrap();
        assert_eq!(failed.state, TaskState::Failed);
        assert!(svc.inventory("auto-cli", "alice", AUTO_INSTALL_INTERFACE).unwrap().entries.is_empty());

        // Retry returns new plan WITHOUT submitting or installing
        let retry_plan = svc
            .retry_task("auto-store", "alice", AUTO_INSTALL_INTERFACE, &sub.task_id, 1600)
            .unwrap();
        assert_ne!(retry_plan.plan_id, plan.plan_id);
        assert_eq!(svc.list_tasks("auto-cli", "alice", AUTO_INSTALL_INTERFACE).unwrap().len(), 1);

        // Confirm retry plan and succeed -> now installed!
        let sub2 = svc
            .submit_plan("installfp", "alice", AUTO_INSTALL_INTERFACE, &retry_plan.plan_id, &retry_plan.confirmation_digest, Some("k2"), 1700)
            .unwrap();
        svc.drive_task("auto-man", "alice", AUTO_INSTALL_INTERFACE, &sub2.task_id, DriveOutcome::Succeed, None, 1800)
            .unwrap();
        let inv = svc.inventory("auto-cli", "alice", AUTO_INSTALL_INTERFACE).unwrap();
        assert_eq!(inv.entries.len(), 1);
        assert_eq!(inv.entries[0].version, "0.2.0");

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs04_ownership_readonly_drift_expiry_cancel_and_principal_isolation() {
        let dir = std::env::temp_dir().join(format!(
            "acs-install-u2-{}-{}",
            std::process::id(),
            TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        let svc = InstallCoordinatorService::new(dir.clone());
        seed_std_catalog(&svc);
        svc.seed_inventory(SeedInventoryRequest {
            caller: "desktop-host".into(),
            principal: "alice".into(),
            interface_version: AUTO_INSTALL_INTERFACE.into(),
            records: vec![InstalledRecord {
                id: "firefox-sys".into(),
                provider: "nix".into(),
                package_id: "firefox".into(),
                scope: "user".into(),
                version: "128.0".into(),
                ownership: Ownership::System,
            }],
        })
        .unwrap();

        // System-owned item cannot be uninstalled via user install API
        assert!(matches!(
            svc.create_plan("auto-store", "alice", AUTO_INSTALL_INTERFACE, InstallOp::Uninstall, "firefox-sys", "user", 1000),
            Err(InstallCoordError::NotManaged { .. })
        ));

        // Expired plan & catalog drift rejected cleanly
        let p = svc
            .create_plan("auto-cli", "alice", AUTO_INSTALL_INTERFACE, InstallOp::Install, "auto-scape", "user", 1000)
            .unwrap();
        assert!(matches!(
            svc.submit_plan("auto-cli", "alice", AUTO_INSTALL_INTERFACE, &p.plan_id, &p.confirmation_digest, None, 1000 + PLAN_TTL_MS + 1),
            Err(InstallCoordError::PlanExpired { .. })
        ));
        // Principal bob cannot submit alice's plan
        assert!(matches!(
            svc.submit_plan("auto-cli", "bob", AUTO_INSTALL_INTERFACE, &p.plan_id, &p.confirmation_digest, None, 1100),
            Err(InstallCoordError::PlanUnknown { .. })
        ));

        // Cancelled task NEVER marks installed and cannot be retried
        let sub = svc
            .submit_plan("auto-cli", "alice", AUTO_INSTALL_INTERFACE, &p.plan_id, &p.confirmation_digest, Some("kc"), 1200)
            .unwrap();
        svc.drive_task("auto-man", "alice", AUTO_INSTALL_INTERFACE, &sub.task_id, DriveOutcome::Cancel, None, 1300)
            .unwrap();
        assert!(svc
            .inventory("auto-cli", "alice", AUTO_INSTALL_INTERFACE)
            .unwrap()
            .entries
            .iter()
            .all(|e| e.id != "auto-scape"));
        assert!(matches!(
            svc.retry_task("auto-store", "alice", AUTO_INSTALL_INTERFACE, &sub.task_id, 1400),
            Err(InstallCoordError::UnsupportedAction { .. })
        ));

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs04_review_hardening_runner_authz_drift_recheck_concurrent_and_readonly_windows() {
        let dir = std::env::temp_dir().join(format!(
            "acs-install-u3-{}-{}",
            std::process::id(),
            TEMP_SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        let svc = InstallCoordinatorService::new(dir.clone());
        seed_std_catalog(&svc);

        // P0-1: UI/embedded caller CANNOT call drive_task
        let p = svc
            .create_plan("installfp", "alice", AUTO_INSTALL_INTERFACE, InstallOp::Install, "auto-scape", "user", 1000)
            .unwrap();
        let sub = svc
            .submit_plan("installfp", "alice", AUTO_INSTALL_INTERFACE, &p.plan_id, &p.confirmation_digest, Some("k1"), 1100)
            .unwrap();
        assert!(matches!(
            svc.drive_task("installfp", "alice", AUTO_INSTALL_INTERFACE, &sub.task_id, DriveOutcome::Succeed, None, 1200),
            Err(InstallCoordError::PermissionDenied { .. })
        ));

        // P0-2: Second concurrent plan for same app rejected while task-1 is active
        let p2 = svc
            .create_plan("auto-store", "alice", AUTO_INSTALL_INTERFACE, InstallOp::Install, "auto-scape", "user", 1250)
            .unwrap();
        assert!(matches!(
            svc.submit_plan("auto-store", "alice", AUTO_INSTALL_INTERFACE, &p2.plan_id, &p2.confirmation_digest, Some("k2"), 1300),
            Err(InstallCoordError::StateChanged { .. })
        ));

        // P0-2: If live inventory discovers Ownership::System while task queued, drive Succeed rejects NotManaged!
        svc.seed_inventory(SeedInventoryRequest {
            caller: "desktop-host".into(),
            principal: "alice".into(),
            interface_version: AUTO_INSTALL_INTERFACE.into(),
            records: vec![InstalledRecord {
                id: "auto-scape".into(),
                provider: "auto-pacs".into(),
                package_id: "auto-scape".into(),
                scope: "user".into(),
                version: "0.2.0".into(),
                ownership: Ownership::System,
            }],
        })
        .unwrap();
        assert!(matches!(
            svc.drive_task("auto-man", "alice", AUTO_INSTALL_INTERFACE, &sub.task_id, DriveOutcome::Succeed, None, 1400),
            Err(InstallCoordError::NotManaged { .. })
        ));

        // P1-3: readonly-viewer rejected on open_window / close_window
        assert!(matches!(
            svc.open_window("readonly-viewer", "alice", AUTO_INSTALL_INTERFACE, "w-ro"),
            Err(InstallCoordError::PermissionDenied { .. })
        ));
        assert!(matches!(
            svc.close_window("readonly-viewer", "alice", AUTO_INSTALL_INTERFACE, "w-ro"),
            Err(InstallCoordError::PermissionDenied { .. })
        ));

        // P2-8: autonix-installer gets SystemInstallerSeparated on set_catalog
        assert!(matches!(
            svc.set_catalog(SetCatalogRequest {
                caller: "autonix-installer".into(),
                interface_version: AUTO_INSTALL_INTERFACE.into(),
                catalog_schema: AUTO_INSTALL_CATALOG_SCHEMA.into(),
                catalog_revision: "rev-x".into(),
                items: vec![],
            }),
            Err(InstallCoordError::SystemInstallerSeparated { .. })
        ));

        let _ = fs::remove_dir_all(&dir);
    }
}
