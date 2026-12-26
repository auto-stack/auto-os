//! PLAN-134 (ACS-08): APE Read-Only Download Status Item Sample (`acs.ape-readonly/1`).
//!
//! Design invariants (Design 11 §5 & Roadmap ACS-08):
//! - Effective plugin permissions equal the strict 5-way intersection:
//!   `host_cap ∩ plugin_requested ∩ user_granted ∩ service_policy_cap ∩ resource_scope`.
//! - `ui.render` ONLY grants rendering a declarative status item; it does NOT
//!   grant download state access or any write/cancel capability.
//! - `downloads.status.read` exposes ONLY current-principal aggregate counts
//!   (`active_count`, `completed_count`, `failed_count`) and the declarative
//!   action `"open_native_downloads_panel"` — NEVER service credentials,
//!   browser context, task details, URLs, or file paths.
//! - Unrecognized/unauthorized plugins receive zero data; any write/submit/cancel
//!   proxy attempt is rejected fail-closed (`write_proxy_denied`).
//! - Built-in download panel and optional APE status item observe identical
//!   active task counts for the current principal.
//! - Every async plugin callback is fenced by `(plugin_id, generation,
//!   service_instance_id)`: hot-update, rollback, revocation, panic/crash
//!   isolation (`catch_unwind`), global disable, and service restarts all bump
//!   fences so stale callbacks are strictly dropped and never mutate UI state.
//! - Disabling all plugins leaves built-in downloads 100% functional, and real
//!   cold-start / RSS / call-latency benchmarks compare plugins OFF vs ON.

use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};
use std::fmt;
use std::path::{Component, PathBuf};
use std::time::Instant;

pub const ACS_APE_READONLY_CONTRACT: &str = "acs.ape-readonly/1";
pub const EXTENSION_POINT_STATUS: &str = "ui.status/v1";
pub const PERM_UI_RENDER: &str = "ui.render";
pub const PERM_DOWNLOADS_STATUS_READ: &str = "downloads.status.read";
pub const ACTION_OPEN_NATIVE_PANEL: &str = "open_native_downloads_panel";
const MAX_LABEL_BYTES: usize = 128;
const MAX_PLUGIN_ID_LEN: usize = 64;
const MAX_RENDER_FUEL_UNITS: u32 = 10_000;
const MAX_TASKS: usize = 4_096;
const MAX_PLUGINS: usize = 64;
const MAX_PERMISSIONS_PER_SET: usize = 32;

// ---------------------------------------------------------------------------
// Permissions, Tasks & Projection Types
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct PermissionInputs {
    pub host_cap: BTreeSet<String>,
    pub plugin_requested: BTreeSet<String>,
    pub user_granted: BTreeSet<String>,
    pub service_policy_cap: BTreeSet<String>,
    pub resource_scope: BTreeSet<String>,
}

impl PermissionInputs {
    /// Strict 5-way intersection (`Design 11 §5`).
    pub fn effective(&self) -> BTreeSet<String> {
        self.host_cap
            .iter()
            .filter(|p| {
                self.plugin_requested.contains(*p)
                    && self.user_granted.contains(*p)
                    && self.service_policy_cap.contains(*p)
                    && self.resource_scope.contains(*p)
            })
            .cloned()
            .collect()
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum TaskStatus {
    Queued,
    Running,
    Completed,
    Failed,
    Cancelled,
}

/// Internal host/service task record containing sensitive fields that MUST
/// NEVER cross into APE plugin projections.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct InternalDownloadTask {
    pub task_id: String,
    pub owner_principal: String,
    pub status: TaskStatus,
    pub source_url: String,
    pub destination_path: String,
    pub service_credential_token: String,
    pub browser_tab_context: String,
}

/// Built-in panel view for `principal` (sees own task IDs & exact active count).
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct BuiltInDownloadPanelView {
    pub principal: String,
    pub service_instance_id: String,
    pub active_count: usize,
    pub completed_count: usize,
    pub failed_count: usize,
    pub task_ids: Vec<String>,
}

/// Strict read-only projection handed to authorized APE plugins: ONLY aggregate
/// counts for the current principal + current service instance ID. Zero URLs,
/// zero paths, zero task IDs/details, zero credentials, zero browser context!
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct PluginDownloadProjection {
    pub principal: String,
    pub service_instance_id: String,
    pub active_count: usize,
    pub completed_count: usize,
    pub failed_count: usize,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct StatusItemView {
    pub plugin_id: String,
    pub plugin_version: String,
    pub generation: u64,
    pub service_instance_id: String,
    pub label: String,
    pub badge_count: usize,
    pub tone: String,
    pub action: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PluginState {
    Active,
    Revoked,
    Faulted,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PluginBehavior {
    Normal,
    SimulatedPanic,
    SimulatedUnsafeMarkup,
    SimulatedOverBudget,
    SimulatedForbiddenAction,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct PluginPackage {
    pub id: String,
    pub version: String,
    pub extension_point: String,
    pub requested_permissions: BTreeSet<String>,
    pub label_prefix: String,
    pub behavior: PluginBehavior,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum ApeSampleError {
    InvalidIdentifier { detail: String },
    UnrecognizedPlugin { plugin_id: String },
    IncompatiblePoint { point: String },
    PermissionDenied { plugin_id: String, missing: String },
    WriteProxyDenied { plugin_id: String, action: String },
    PluginsGloballyDisabled,
    RollbackUnavailable { plugin_id: String, reason: String },
    PluginFaulted { plugin_id: String, detail: String },
    PendingApprovalRequired { plugin_id: String, version: String },
    ResourceLimitExceeded { resource: String, limit: usize },
}

impl ApeSampleError {
    pub fn error_code(&self) -> &'static str {
        match self {
            ApeSampleError::InvalidIdentifier { .. } => "invalid_identifier",
            ApeSampleError::UnrecognizedPlugin { .. } => "unrecognized_plugin",
            ApeSampleError::IncompatiblePoint { .. } => "incompatible_point",
            ApeSampleError::PermissionDenied { .. } => "permission_denied",
            ApeSampleError::WriteProxyDenied { .. } => "write_proxy_denied",
            ApeSampleError::PluginsGloballyDisabled => "plugins_globally_disabled",
            ApeSampleError::RollbackUnavailable { .. } => "rollback_unavailable",
            ApeSampleError::PluginFaulted { .. } => "plugin_faulted",
            ApeSampleError::PendingApprovalRequired { .. } => "pending_approval_required",
            ApeSampleError::ResourceLimitExceeded { .. } => "resource_limit_exceeded",
        }
    }
}

impl fmt::Display for ApeSampleError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.error_code())
    }
}

impl std::error::Error for ApeSampleError {}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "outcome", rename_all = "snake_case")]
pub enum CallbackOutcome {
    Committed { item: StatusItemView },
    DroppedStale { reason: String },
}

#[derive(Clone, Debug, Serialize, Deserialize)]
struct InstalledPlugin {
    active: PluginPackage,
    previous: Option<PluginPackage>,
    pending_update: Option<PluginPackage>,
    user_granted: BTreeSet<String>,
    revoked_versions: BTreeSet<String>,
    generation: u64,
    state: PluginState,
    last_fault: Option<String>,
}

// ---------------------------------------------------------------------------
// Validation & Sanitization Helpers
// ---------------------------------------------------------------------------

fn validate_id(raw: &str, label: &str) -> Result<String, ApeSampleError> {
    if raw.is_empty()
        || raw.len() > MAX_PLUGIN_ID_LEN
        || !raw
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
    {
        return Err(ApeSampleError::InvalidIdentifier {
            detail: format!("{label} must be 1..={MAX_PLUGIN_ID_LEN} ASCII [A-Za-z0-9._-]"),
        });
    }
    Ok(raw.to_string())
}

fn validate_permission_set(perms: &BTreeSet<String>, label: &str) -> Result<(), ApeSampleError> {
    if perms.len() > MAX_PERMISSIONS_PER_SET {
        return Err(ApeSampleError::ResourceLimitExceeded {
            resource: label.to_string(),
            limit: MAX_PERMISSIONS_PER_SET,
        });
    }
    for p in perms {
        validate_id(p, label)?;
    }
    Ok(())
}

fn validate_label_prefix(prefix: &str) -> Result<(), ApeSampleError> {
    if prefix.trim().is_empty() || prefix.len() > MAX_LABEL_BYTES {
        return Err(ApeSampleError::InvalidIdentifier {
            detail: format!("label_prefix must be 1..={MAX_LABEL_BYTES} bytes"),
        });
    }
    Ok(())
}

fn has_inline_event_handler(low: &str) -> bool {
    let bytes = low.as_bytes();
    for i in 0..bytes.len() {
        if i + 3 <= bytes.len() && &bytes[i..i + 2] == b"on" {
            // Word boundary or start before "on"
            if i > 0 && (bytes[i - 1].is_ascii_alphanumeric() || bytes[i - 1] == b'_') {
                continue;
            }
            let mut j = i + 2;
            let mut alpha_count = 0usize;
            while j < bytes.len() && bytes[j].is_ascii_alphabetic() {
                alpha_count += 1;
                j += 1;
            }
            if alpha_count >= 2 {
                while j < bytes.len() && bytes[j].is_ascii_whitespace() {
                    j += 1;
                }
                if j < bytes.len() && bytes[j] == b'=' {
                    return true;
                }
            }
        }
    }
    false
}

fn contains_unsafe_markup(text: &str) -> bool {
    if text.contains('<') || text.contains('>') || text.chars().any(|c| c.is_control()) {
        return true;
    }
    let low = text.to_ascii_lowercase();
    low.contains("javascript:")
        || low.contains("vbscript:")
        || low.contains("data:")
        || has_inline_event_handler(&low)
}

fn validate_status_item(item: &StatusItemView) -> Result<(), String> {
    if item.label.trim().is_empty() || item.label.len() > MAX_LABEL_BYTES {
        return Err("invalid status label length".to_string());
    }
    if contains_unsafe_markup(&item.label) {
        return Err("unsafe markup detected in status label".to_string());
    }
    if item.action != ACTION_OPEN_NATIVE_PANEL {
        return Err(format!("forbidden status action '{}'", item.action));
    }
    if !matches!(item.tone.as_str(), "neutral" | "info" | "success" | "warning") {
        return Err(format!("invalid tone '{}'", item.tone));
    }
    Ok(())
}

/// Default read-only host cap for APE download status items (`Design 11 §5`).
/// Explicitly NEVER includes write/submit/cancel/credential permissions.
pub fn readonly_host_cap() -> BTreeSet<String> {
    BTreeSet::from([
        PERM_UI_RENDER.to_string(),
        PERM_DOWNLOADS_STATUS_READ.to_string(),
    ])
}

// ---------------------------------------------------------------------------
// APE Read-Only Sample Host (`acs.ape-readonly/1`)
// ---------------------------------------------------------------------------

pub struct ApeReadOnlyHost {
    host_principal: String,
    service_instance_id: String,
    service_policy_cap: BTreeSet<String>,
    all_plugins_disabled: bool,
    tasks: BTreeMap<String, InternalDownloadTask>,
    next_task_seq: u64,
    plugins: BTreeMap<String, InstalledPlugin>,
    rendered_items: BTreeMap<String, StatusItemView>,
    stale_callbacks_dropped: u64,
    total_plugin_invocations: u64,
}

impl ApeReadOnlyHost {
    pub fn new(host_principal: &str, service_instance_id: &str) -> Result<Self, ApeSampleError> {
        let host_principal = validate_id(host_principal, "host_principal")?;
        let service_instance_id = validate_id(service_instance_id, "service_instance_id")?;
        Ok(Self {
            host_principal,
            service_instance_id,
            service_policy_cap: BTreeSet::from([
                PERM_UI_RENDER.to_string(),
                PERM_DOWNLOADS_STATUS_READ.to_string(),
            ]),
            all_plugins_disabled: false,
            tasks: BTreeMap::new(),
            next_task_seq: 1,
            plugins: BTreeMap::new(),
            rendered_items: BTreeMap::new(),
            stale_callbacks_dropped: 0,
            total_plugin_invocations: 0,
        })
    }

    pub fn service_instance_id(&self) -> &str {
        &self.service_instance_id
    }

    pub fn stale_callbacks_dropped(&self) -> u64 {
        self.stale_callbacks_dropped
    }

    pub fn rendered_item(&self, plugin_id: &str) -> Option<&StatusItemView> {
        self.rendered_items.get(plugin_id)
    }

    pub fn set_all_plugins_disabled(&mut self, disabled: bool) {
        self.all_plugins_disabled = disabled;
        if disabled {
            // Bump every plugin's generation & clear rendered status items so in-flight callbacks drop
            for p in self.plugins.values_mut() {
                p.generation += 1;
            }
            self.rendered_items.clear();
        }
    }

    /// Simulates a downloads-service restart with a new instance ID (invalidating
    /// all prior service-instance async callbacks).
    pub fn restart_download_service(&mut self, new_service_instance_id: &str) -> Result<(), ApeSampleError> {
        let new_id = validate_id(new_service_instance_id, "service_instance_id")?;
        if new_id == self.service_instance_id {
            return Err(ApeSampleError::InvalidIdentifier {
                detail: "new_service_instance_id must differ from active service_instance_id".to_string(),
            });
        }
        self.service_instance_id = new_id;
        self.rendered_items.clear();
        Ok(())
    }

    // -----------------------------------------------------------------------
    // 1. Built-In Native Download Operations (100% Independent of Plugins!)
    // -----------------------------------------------------------------------

    pub fn submit_builtin_download(
        &mut self,
        owner_principal: &str,
        source_url: &str,
        destination_path: &str,
        service_cred: &str,
        browser_ctx: &str,
    ) -> Result<String, ApeSampleError> {
        if self.tasks.len() >= MAX_TASKS {
            return Err(ApeSampleError::ResourceLimitExceeded {
                resource: "tasks".to_string(),
                limit: MAX_TASKS,
            });
        }
        let owner = validate_id(owner_principal, "owner_principal")?;
        let seq = self.next_task_seq;
        self.next_task_seq += 1;
        let task_id = format!("dl-{seq}");
        self.tasks.insert(
            task_id.clone(),
            InternalDownloadTask {
                task_id: task_id.clone(),
                owner_principal: owner,
                status: TaskStatus::Running,
                source_url: source_url.to_string(),
                destination_path: destination_path.to_string(),
                service_credential_token: service_cred.to_string(),
                browser_tab_context: browser_ctx.to_string(),
            },
        );
        Ok(task_id)
    }

    pub fn set_builtin_task_status(&mut self, task_id: &str, status: TaskStatus) -> bool {
        if let Some(t) = self.tasks.get_mut(task_id) {
            t.status = status;
            true
        } else {
            false
        }
    }

    pub fn builtin_panel_view(&self) -> BuiltInDownloadPanelView {
        let mut active = 0usize;
        let mut completed = 0usize;
        let mut failed = 0usize;
        let mut ids = Vec::new();
        for t in self.tasks.values() {
            if t.owner_principal != self.host_principal {
                continue;
            }
            ids.push(t.task_id.clone());
            match t.status {
                TaskStatus::Queued | TaskStatus::Running => active += 1,
                TaskStatus::Completed => completed += 1,
                TaskStatus::Failed => failed += 1,
                TaskStatus::Cancelled => {}
            }
        }
        BuiltInDownloadPanelView {
            principal: self.host_principal.clone(),
            service_instance_id: self.service_instance_id.clone(),
            active_count: active,
            completed_count: completed,
            failed_count: failed,
            task_ids: ids,
        }
    }

    // -----------------------------------------------------------------------
    // 2. Plugin Lifecycle: Install, Hot-Update, Escalation Approval, Rollback, Revoke
    // -----------------------------------------------------------------------

    pub fn install_plugin(
        &mut self,
        mut pkg: PluginPackage,
        user_granted: BTreeSet<String>,
    ) -> Result<u64, ApeSampleError> {
        let id = validate_id(&pkg.id, "plugin_id")?;
        let version = validate_id(&pkg.version, "version")?;
        validate_label_prefix(&pkg.label_prefix)?;
        validate_permission_set(&pkg.requested_permissions, "requested_permissions")?;
        validate_permission_set(&user_granted, "user_granted")?;
        pkg.id = id.clone();
        pkg.version = version;
        if pkg.extension_point != EXTENSION_POINT_STATUS {
            return Err(ApeSampleError::IncompatiblePoint {
                point: pkg.extension_point,
            });
        }
        if !self.plugins.contains_key(&id) && self.plugins.len() >= MAX_PLUGINS {
            return Err(ApeSampleError::ResourceLimitExceeded {
                resource: "plugins".to_string(),
                limit: MAX_PLUGINS,
            });
        }
        if let Some(existing) = self.plugins.get(&id) {
            if existing.state == PluginState::Revoked
                || existing.revoked_versions.contains(&pkg.version)
            {
                return Err(ApeSampleError::PermissionDenied {
                    plugin_id: id,
                    missing: "version_or_plugin_revoked".to_string(),
                });
            }
        }
        let (gen, revoked_versions) = self
            .plugins
            .get(&id)
            .map(|p| (p.generation.saturating_add(1), p.revoked_versions.clone()))
            .unwrap_or((1, BTreeSet::new()));
        self.plugins.insert(
            id.clone(),
            InstalledPlugin {
                active: pkg,
                previous: None,
                pending_update: None,
                user_granted,
                revoked_versions,
                generation: gen,
                state: PluginState::Active,
                last_fault: None,
            },
        );
        self.rendered_items.remove(&id);
        Ok(gen)
    }

    /// Hot-updates an installed plugin. If the new version requests permissions
    /// not yet in `user_granted`, stages it in `pending_update` while keeping
    /// the current active version running (preventing silent privilege escalation).
    pub fn hot_update(&mut self, mut new_pkg: PluginPackage) -> Result<u64, ApeSampleError> {
        let id = validate_id(&new_pkg.id, "plugin_id")?;
        let version = validate_id(&new_pkg.version, "version")?;
        validate_label_prefix(&new_pkg.label_prefix)?;
        validate_permission_set(&new_pkg.requested_permissions, "requested_permissions")?;
        new_pkg.id = id.clone();
        new_pkg.version = version;
        if new_pkg.extension_point != EXTENSION_POINT_STATUS {
            return Err(ApeSampleError::IncompatiblePoint {
                point: new_pkg.extension_point,
            });
        }
        let Some(entry) = self.plugins.get_mut(&id) else {
            return Err(ApeSampleError::UnrecognizedPlugin { plugin_id: id });
        };
        if entry.state == PluginState::Revoked || entry.revoked_versions.contains(&new_pkg.version) {
            return Err(ApeSampleError::PermissionDenied {
                plugin_id: id,
                missing: "version_or_plugin_revoked".to_string(),
            });
        }
        if new_pkg.version == entry.active.version {
            return Err(ApeSampleError::InvalidIdentifier {
                detail: "hot_update version must differ from active version".to_string(),
            });
        }
        // Check for ungranted permission escalation
        if !new_pkg.requested_permissions.is_subset(&entry.user_granted) {
            let ver = new_pkg.version.clone();
            entry.pending_update = Some(new_pkg);
            return Err(ApeSampleError::PendingApprovalRequired {
                plugin_id: id,
                version: ver,
            });
        }
        let old_active = std::mem::replace(&mut entry.active, new_pkg);
        entry.previous = Some(old_active);
        entry.pending_update = None;
        entry.generation = entry.generation.saturating_add(1);
        entry.state = PluginState::Active;
        entry.last_fault = None;
        let new_gen = entry.generation;
        self.rendered_items.remove(&id);
        Ok(new_gen)
    }

    pub fn approve_pending_update(
        &mut self,
        plugin_id: &str,
        additional_grants: BTreeSet<String>,
    ) -> Result<u64, ApeSampleError> {
        let id = validate_id(plugin_id, "plugin_id")?;
        let Some(entry) = self.plugins.get_mut(&id) else {
            return Err(ApeSampleError::UnrecognizedPlugin { plugin_id: id });
        };
        if entry.state == PluginState::Revoked {
            return Err(ApeSampleError::PermissionDenied {
                plugin_id: id,
                missing: "plugin_revoked".to_string(),
            });
        }
        let Some(pending) = entry.pending_update.clone() else {
            return Err(ApeSampleError::RollbackUnavailable {
                plugin_id: id,
                reason: "no pending update".to_string(),
            });
        };
        if entry.revoked_versions.contains(&pending.version) {
            entry.pending_update = None;
            return Err(ApeSampleError::PermissionDenied {
                plugin_id: id,
                missing: "version_or_plugin_revoked".to_string(),
            });
        }
        validate_permission_set(&additional_grants, "additional_grants")?;
        let mut candidate_grants = entry.user_granted.clone();
        candidate_grants.extend(additional_grants);
        validate_permission_set(&candidate_grants, "user_granted")?;
        if !pending.requested_permissions.is_subset(&candidate_grants) {
            return Err(ApeSampleError::PermissionDenied {
                plugin_id: id,
                missing: "pending_permissions_still_ungranted".to_string(),
            });
        }
        entry.user_granted = candidate_grants;
        let old_active = std::mem::replace(&mut entry.active, pending);
        entry.previous = Some(old_active);
        entry.pending_update = None;
        entry.generation = entry.generation.saturating_add(1);
        entry.state = PluginState::Active;
        entry.last_fault = None;
        let new_gen = entry.generation;
        self.rendered_items.remove(&id);
        Ok(new_gen)
    }

    pub fn revoke_user_permission(
        &mut self,
        plugin_id: &str,
        permission: &str,
    ) -> Result<u64, ApeSampleError> {
        let id = validate_id(plugin_id, "plugin_id")?;
        let Some(entry) = self.plugins.get_mut(&id) else {
            return Err(ApeSampleError::UnrecognizedPlugin { plugin_id: id });
        };
        entry.user_granted.remove(permission);
        entry.generation = entry.generation.saturating_add(1);
        let new_gen = entry.generation;
        self.rendered_items.remove(&id);
        Ok(new_gen)
    }

    pub fn rollback_plugin(&mut self, plugin_id: &str) -> Result<u64, ApeSampleError> {
        let id = validate_id(plugin_id, "plugin_id")?;
        let Some(entry) = self.plugins.get_mut(&id) else {
            return Err(ApeSampleError::UnrecognizedPlugin { plugin_id: id });
        };
        if entry.state == PluginState::Revoked {
            return Err(ApeSampleError::RollbackUnavailable {
                plugin_id: id,
                reason: "plugin is revoked".to_string(),
            });
        }
        let Some(prev) = entry.previous.clone() else {
            return Err(ApeSampleError::RollbackUnavailable {
                plugin_id: id,
                reason: "no previous version available".to_string(),
            });
        };
        if entry.revoked_versions.contains(&prev.version) {
            return Err(ApeSampleError::RollbackUnavailable {
                plugin_id: id,
                reason: "previous version is revoked".to_string(),
            });
        }
        entry.active = prev;
        entry.previous = None;
        entry.pending_update = None;
        entry.generation = entry.generation.saturating_add(1);
        entry.state = PluginState::Active;
        entry.last_fault = None;
        let new_gen = entry.generation;
        self.rendered_items.remove(&id);
        Ok(new_gen)
    }

    pub fn revoke_plugin(&mut self, plugin_id: &str) -> Result<u64, ApeSampleError> {
        let id = validate_id(plugin_id, "plugin_id")?;
        let Some(entry) = self.plugins.get_mut(&id) else {
            return Err(ApeSampleError::UnrecognizedPlugin { plugin_id: id });
        };
        entry.revoked_versions.insert(entry.active.version.clone());
        entry.pending_update = None;
        entry.state = PluginState::Revoked;
        entry.generation += 1;
        let new_gen = entry.generation;
        self.rendered_items.remove(&id);
        Ok(new_gen)
    }

    // -----------------------------------------------------------------------
    // 3. Permission Evaluation, Read-Only Projection, Write-Proxy Refusal & Fenced Callbacks
    // -----------------------------------------------------------------------

    pub fn effective_permissions(
        &self,
        plugin_id: &str,
        resource_scope: &BTreeSet<String>,
    ) -> Result<BTreeSet<String>, ApeSampleError> {
        let id = validate_id(plugin_id, "plugin_id")?;
        let Some(entry) = self.plugins.get(&id) else {
            return Err(ApeSampleError::UnrecognizedPlugin { plugin_id: id });
        };
        if entry.state != PluginState::Active {
            return Err(ApeSampleError::PermissionDenied {
                plugin_id: id,
                missing: format!("state_{:?}", entry.state).to_ascii_lowercase(),
            });
        }
        let inputs = PermissionInputs {
            host_cap: readonly_host_cap(),
            plugin_requested: entry.active.requested_permissions.clone(),
            user_granted: entry.user_granted.clone(),
            service_policy_cap: self.service_policy_cap.clone(),
            resource_scope: resource_scope.clone(),
        };
        Ok(inputs.effective())
    }

    /// Reads the sanitized aggregate projection for `plugin_id` (requires
    /// `downloads.status.read` in the 5-way effective intersection).
    pub fn read_plugin_projection(
        &self,
        plugin_id: &str,
        resource_scope: &BTreeSet<String>,
    ) -> Result<PluginDownloadProjection, ApeSampleError> {
        if self.all_plugins_disabled {
            return Err(ApeSampleError::PluginsGloballyDisabled);
        }
        let id = validate_id(plugin_id, "plugin_id")?;
        let eff = self.effective_permissions(&id, resource_scope)?;
        if !eff.contains(PERM_DOWNLOADS_STATUS_READ) {
            return Err(ApeSampleError::PermissionDenied {
                plugin_id: id,
                missing: PERM_DOWNLOADS_STATUS_READ.to_string(),
            });
        }
        let panel = self.builtin_panel_view();
        Ok(PluginDownloadProjection {
            principal: panel.principal,
            service_instance_id: panel.service_instance_id,
            active_count: panel.active_count,
            completed_count: panel.completed_count,
            failed_count: panel.failed_count,
        })
    }

    /// Always refuses any write/submit/cancel proxy attempt from a plugin
    /// (including unrecognized plugins — Design 11 §5).
    pub fn attempt_plugin_write_proxy(
        &self,
        plugin_id: &str,
        action: &str,
    ) -> Result<(), ApeSampleError> {
        let id = validate_id(plugin_id, "plugin_id")?;
        if !self.plugins.contains_key(&id) {
            return Err(ApeSampleError::UnrecognizedPlugin { plugin_id: id });
        }
        Err(ApeSampleError::WriteProxyDenied {
            plugin_id: id,
            action: action.to_string(),
        })
    }

    /// Prepares a fenced async render request token `(generation, service_instance_id)`
    /// and executes the plugin inside a `catch_unwind` + budget + markup sandbox.
    pub fn render_status_item(
        &mut self,
        plugin_id: &str,
        resource_scope: &BTreeSet<String>,
    ) -> Result<StatusItemView, ApeSampleError> {
        if self.all_plugins_disabled {
            return Err(ApeSampleError::PluginsGloballyDisabled);
        }
        let id = validate_id(plugin_id, "plugin_id")?;
        let eff = self.effective_permissions(&id, resource_scope)?;
        if !eff.contains(PERM_UI_RENDER) {
            return Err(ApeSampleError::PermissionDenied {
                plugin_id: id,
                missing: PERM_UI_RENDER.to_string(),
            });
        }
        let proj = self.read_plugin_projection(&id, resource_scope)?;
        let (version, generation, prefix, behavior) = {
            let entry = &self.plugins[&id];
            (
                entry.active.version.clone(),
                entry.generation,
                entry.active.label_prefix.clone(),
                entry.active.behavior,
            )
        };
        self.total_plugin_invocations += 1;

        let exec_res = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            match behavior {
                PluginBehavior::SimulatedPanic => panic!("simulated plugin runtime crash"),
                PluginBehavior::SimulatedOverBudget => {
                    let fuel_used = MAX_RENDER_FUEL_UNITS + 1;
                    Err(format!("budget exceeded ({fuel_used} > {MAX_RENDER_FUEL_UNITS})"))
                }
                PluginBehavior::SimulatedUnsafeMarkup => Ok(StatusItemView {
                    plugin_id: id.clone(),
                    plugin_version: version.clone(),
                    generation,
                    service_instance_id: proj.service_instance_id.clone(),
                    label: format!("<script>alert(1)</script> {}", proj.active_count),
                    badge_count: proj.active_count,
                    tone: "info".to_string(),
                    action: ACTION_OPEN_NATIVE_PANEL.to_string(),
                }),
                PluginBehavior::SimulatedForbiddenAction => Ok(StatusItemView {
                    plugin_id: id.clone(),
                    plugin_version: version.clone(),
                    generation,
                    service_instance_id: proj.service_instance_id.clone(),
                    label: format!("{prefix}: {}", proj.active_count),
                    badge_count: proj.active_count,
                    tone: "info".to_string(),
                    action: "cancel_all_downloads".to_string(),
                }),
                PluginBehavior::Normal => Ok(StatusItemView {
                    plugin_id: id.clone(),
                    plugin_version: version.clone(),
                    generation,
                    service_instance_id: proj.service_instance_id.clone(),
                    label: format!("{prefix}: {} active", proj.active_count),
                    badge_count: proj.active_count,
                    tone: if proj.active_count > 0 { "info" } else { "neutral" }.to_string(),
                    action: ACTION_OPEN_NATIVE_PANEL.to_string(),
                }),
            }
        }));

        let item = match exec_res {
            Ok(Ok(item)) => match validate_status_item(&item) {
                Ok(()) => item,
                Err(detail) => {
                    self.mark_plugin_faulted(&id, &detail);
                    return Err(ApeSampleError::PluginFaulted { plugin_id: id, detail });
                }
            },
            Ok(Err(detail)) => {
                self.mark_plugin_faulted(&id, &detail);
                return Err(ApeSampleError::PluginFaulted { plugin_id: id, detail });
            }
            Err(_) => {
                let detail = "plugin panicked during render (isolated)".to_string();
                self.mark_plugin_faulted(&id, &detail);
                return Err(ApeSampleError::PluginFaulted { plugin_id: id, detail });
            }
        };

        self.rendered_items.insert(id, item.clone());
        Ok(item)
    }

    fn mark_plugin_faulted(&mut self, plugin_id: &str, detail: &str) {
        if let Some(entry) = self.plugins.get_mut(plugin_id) {
            entry.state = PluginState::Faulted;
            entry.generation += 1;
            entry.last_fault = Some(detail.to_string());
        }
        self.rendered_items.remove(plugin_id);
    }

    /// Commits an asynchronous plugin callback ONLY if the plugin is still
    /// `Active`, not globally disabled, still holds effective `ui.render` +
    /// `downloads.status.read`, and `plugin_version`, `generation`, AND
    /// `service_instance_id` all match the live fence. Stale callbacks are dropped!
    pub fn commit_async_callback(
        &mut self,
        candidate: StatusItemView,
        resource_scope: &BTreeSet<String>,
    ) -> CallbackOutcome {
        if self.all_plugins_disabled {
            self.stale_callbacks_dropped += 1;
            return CallbackOutcome::DroppedStale {
                reason: "plugins_globally_disabled".to_string(),
            };
        }
        let Some(entry) = self.plugins.get(&candidate.plugin_id) else {
            self.stale_callbacks_dropped += 1;
            return CallbackOutcome::DroppedStale {
                reason: "plugin_unregistered".to_string(),
            };
        };
        if entry.state != PluginState::Active {
            self.stale_callbacks_dropped += 1;
            return CallbackOutcome::DroppedStale {
                reason: format!("plugin_state_{:?}", entry.state).to_ascii_lowercase(),
            };
        }
        if candidate.plugin_version != entry.active.version {
            self.stale_callbacks_dropped += 1;
            return CallbackOutcome::DroppedStale {
                reason: "plugin_version_mismatch".to_string(),
            };
        }
        if candidate.generation != entry.generation {
            self.stale_callbacks_dropped += 1;
            return CallbackOutcome::DroppedStale {
                reason: format!(
                    "generation_mismatch(got={}, live={})",
                    candidate.generation, entry.generation
                ),
            };
        }
        if candidate.service_instance_id != self.service_instance_id {
            self.stale_callbacks_dropped += 1;
            return CallbackOutcome::DroppedStale {
                reason: "service_instance_mismatch".to_string(),
            };
        }
        match self.effective_permissions(&candidate.plugin_id, resource_scope) {
            Ok(eff)
                if eff.contains(PERM_UI_RENDER)
                    && eff.contains(PERM_DOWNLOADS_STATUS_READ) => {}
            _ => {
                self.stale_callbacks_dropped += 1;
                return CallbackOutcome::DroppedStale {
                    reason: "effective_permissions_revoked".to_string(),
                };
            }
        }
        if let Err(detail) = validate_status_item(&candidate) {
            self.stale_callbacks_dropped += 1;
            return CallbackOutcome::DroppedStale {
                reason: format!("invalid_item:{detail}"),
            };
        }
        self.rendered_items
            .insert(candidate.plugin_id.clone(), candidate.clone());
        CallbackOutcome::Committed { item: candidate }
    }
}

// ---------------------------------------------------------------------------
// Real Telemetry & CLI Harnesses (`--acs-ape-sample-verify` & `--acs-ape-sample-bench`)
// ---------------------------------------------------------------------------

fn current_rss_kib() -> Option<u64> {
    #[cfg(target_os = "linux")]
    {
        let status = std::fs::read_to_string("/proc/self/status").ok()?;
        for line in status.lines() {
            if let Some(rest) = line.strip_prefix("VmRSS:") {
                let tok = rest.split_whitespace().next()?;
                return tok.parse::<u64>().ok();
            }
        }
        None
    }
    #[cfg(not(target_os = "linux"))]
    {
        None
    }
}

fn parse_cli_flags(
    args: &[String],
    trigger_flag: &str,
    allowed_value_flags: &[&str],
) -> Result<BTreeMap<String, String>, String> {
    let mut parsed = BTreeMap::new();
    // `args` is std::env::args() collected in main.rs (`args[0]` is argv[0]).
    // If called directly in unit tests without argv[0], start at 0; otherwise skip argv[0].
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

fn sample_plugin_pkg(version: &str, prefix: &str, behavior: PluginBehavior) -> PluginPackage {
    PluginPackage {
        id: "ape.downloads.status".to_string(),
        version: version.to_string(),
        extension_point: EXTENSION_POINT_STATUS.to_string(),
        requested_permissions: readonly_host_cap(),
        label_prefix: prefix.to_string(),
        behavior,
    }
}

fn validate_work_dir_safe(raw: &str) -> Result<PathBuf, String> {
    let p = PathBuf::from(raw);
    if p.as_os_str().is_empty() {
        return Err("--work-dir must not be empty".to_string());
    }
    if p.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err("--work-dir must not contain '..'".to_string());
    }
    let abs = if p.is_absolute() {
        p.clone()
    } else {
        std::env::current_dir()
            .map_err(|e| format!("failed to resolve current_dir: {e}"))?
            .join(&p)
    };
    let mut acc = PathBuf::new();
    for comp in abs.components() {
        acc.push(comp);
        if let Ok(meta) = std::fs::symlink_metadata(&acc) {
            if meta.file_type().is_symlink() {
                return Err(format!("--work-dir contains symlink component: {}", acc.display()));
            }
        }
    }
    if let Ok(meta) = std::fs::symlink_metadata(&abs) {
        if !meta.is_dir() {
            return Err(format!("--work-dir exists but is not a directory: {}", abs.display()));
        }
    }
    Ok(abs)
}

fn bench_plugins_off(iterations: usize) -> Result<serde_json::Value, String> {
    let t_cold0 = Instant::now();
    let mut host = ApeReadOnlyHost::new("auto-scape", "dl-svc-bench-off").map_err(|e| e.to_string())?;
    host.set_all_plugins_disabled(true);
    let _ = host
        .submit_builtin_download("auto-scape", "https://example.invalid/a.bin", "/tmp/a.bin", "SECRET-CRED", "tab-1")
        .map_err(|e| e.to_string())?;
    let cold_start_us = t_cold0.elapsed().as_micros() as u64;

    let mut samples_ns = Vec::with_capacity(iterations);
    for _ in 0..iterations {
        let t0 = Instant::now();
        let view = host.builtin_panel_view();
        std::hint::black_box(view.active_count);
        samples_ns.push(t0.elapsed().as_nanos() as u64);
    }
    samples_ns.sort_unstable();
    let avg_call_ns = samples_ns.iter().sum::<u64>() / iterations as u64;
    let p95_call_ns = samples_ns[(iterations * 95) / 100];
    let rss_kib = current_rss_kib();
    Ok(serde_json::json!({
        "cold_start_us": cold_start_us,
        "avg_call_ns": avg_call_ns,
        "p95_call_ns": p95_call_ns,
        "rss_kib": rss_kib,
    }))
}

fn bench_plugins_on(iterations: usize) -> Result<serde_json::Value, String> {
    let scope = readonly_host_cap();
    let t_cold0 = Instant::now();
    let mut host = ApeReadOnlyHost::new("auto-scape", "dl-svc-bench-on").map_err(|e| e.to_string())?;
    let _ = host
        .submit_builtin_download("auto-scape", "https://example.invalid/a.bin", "/tmp/a.bin", "SECRET-CRED", "tab-1")
        .map_err(|e| e.to_string())?;
    host.install_plugin(sample_plugin_pkg("1.0.0", "Downloads", PluginBehavior::Normal), readonly_host_cap())
        .map_err(|e| e.to_string())?;
    let _ = host
        .render_status_item("ape.downloads.status", &scope)
        .map_err(|e| e.to_string())?;
    let cold_start_us = t_cold0.elapsed().as_micros() as u64;

    let mut samples_ns = Vec::with_capacity(iterations);
    for _ in 0..iterations {
        let t0 = Instant::now();
        let item = host
            .render_status_item("ape.downloads.status", &scope)
            .map_err(|e| e.to_string())?;
        std::hint::black_box(item.badge_count);
        samples_ns.push(t0.elapsed().as_nanos() as u64);
    }
    samples_ns.sort_unstable();
    let avg_call_ns = samples_ns.iter().sum::<u64>() / iterations as u64;
    let p95_call_ns = samples_ns[(iterations * 95) / 100];
    let rss_kib = current_rss_kib();
    Ok(serde_json::json!({
        "cold_start_us": cold_start_us,
        "avg_call_ns": avg_call_ns,
        "p95_call_ns": p95_call_ns,
        "rss_kib": rss_kib,
    }))
}

pub fn run_ape_sample_bench_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(args, "--acs-ape-sample-bench", &["--iterations", "--mode"])?;
    let iterations: usize = match flags.get("--iterations") {
        Some(raw) => raw
            .parse()
            .map_err(|_| "--iterations must be an integer in 10..=50000".to_string())?,
        None => 500,
    };
    if !(10..=50_000).contains(&iterations) {
        return Err("--iterations must be in 10..=50000".to_string());
    }
    let mode = flags.get("--mode").map(|s| s.as_str()).unwrap_or("both");

    let report = match mode {
        "off" => serde_json::json!({
            "contract": ACS_APE_READONLY_CONTRACT,
            "ok": true,
            "mode": "off",
            "iterations": iterations,
            "plugins_off": bench_plugins_off(iterations)?,
        }),
        "on" => serde_json::json!({
            "contract": ACS_APE_READONLY_CONTRACT,
            "ok": true,
            "mode": "on",
            "iterations": iterations,
            "plugins_on": bench_plugins_on(iterations)?,
        }),
        "both" => serde_json::json!({
            "contract": ACS_APE_READONLY_CONTRACT,
            "ok": true,
            "mode": "both",
            "iterations": iterations,
            "plugins_off": bench_plugins_off(iterations)?,
            "plugins_on": bench_plugins_on(iterations)?,
        }),
        other => return Err(format!("unsupported --mode '{other}' (expected off|on|both)")),
    };
    println!("{}", serde_json::to_string_pretty(&report).unwrap());
    Ok(())
}

pub fn run_ape_sample_verify_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(args, "--acs-ape-sample-verify", &["--work-dir", "--scenario"])?;
    if let Some(wd) = flags.get("--work-dir") {
        validate_work_dir_safe(wd)?;
    }
    let scenario = flags.get("--scenario").map(|s| s.as_str()).unwrap_or("all");
    if !matches!(scenario, "all" | "permissions" | "consistency" | "lifecycle" | "faults") {
        return Err(format!(
            "unsupported --scenario '{scenario}' (expected all|permissions|consistency|lifecycle|faults)"
        ));
    }

    let scope = readonly_host_cap();
    let mut host = ApeReadOnlyHost::new("auto-scape", "dl-svc-1").map_err(|e| e.to_string())?;

    let secret_cred = "SUPER-SECRET-64HEX-CREDENTIAL-TOKEN";
    let secret_path = "/home/user/private/bank-statement.pdf";
    let secret_url = "https://private.invalid/file?token=xyz";
    let secret_ctx = "incognito-tab-42";
    let t1 = host
        .submit_builtin_download("auto-scape", secret_url, secret_path, secret_cred, secret_ctx)
        .map_err(|e| e.to_string())?;
    let _t2 = host
        .submit_builtin_download("auto-scape", "https://example.invalid/b.iso", "/tmp/b.iso", secret_cred, "tab-2")
        .map_err(|e| e.to_string())?;
    let _other = host
        .submit_builtin_download("027-file-manager", "https://example.invalid/c.zip", "/tmp/c.zip", secret_cred, "explorer")
        .map_err(|e| e.to_string())?;

    let gen1 = host
        .install_plugin(sample_plugin_pkg("1.0.0", "Downloads", PluginBehavior::Normal), readonly_host_cap())
        .map_err(|e| e.to_string())?;
    host.install_plugin(
        PluginPackage {
            id: "ape.render.only".to_string(),
            version: "1.0.0".to_string(),
            extension_point: EXTENSION_POINT_STATUS.to_string(),
            requested_permissions: BTreeSet::from([PERM_UI_RENDER.to_string()]),
            label_prefix: "RenderOnly".to_string(),
            behavior: PluginBehavior::Normal,
        },
        BTreeSet::from([PERM_UI_RENDER.to_string()]),
    )
    .map_err(|e| e.to_string())?;

    let panel = host.builtin_panel_view();
    let item1 = host
        .render_status_item("ape.downloads.status", &scope)
        .map_err(|e| e.to_string())?;
    if panel.active_count != 2 || item1.badge_count != 2 {
        return Err(format!("count mismatch: panel={} plugin={}", panel.active_count, item1.badge_count));
    }
    let item_json = serde_json::to_string(&item1).unwrap();
    let proj_json = serde_json::to_string(
        &host.read_plugin_projection("ape.downloads.status", &scope).map_err(|e| e.to_string())?,
    )
    .unwrap();
    for leak in [secret_cred, secret_path, secret_url, secret_ctx, t1.as_str()] {
        if item_json.contains(leak) || proj_json.contains(leak) {
            return Err("plugin projection or status item leaked sensitive data".to_string());
        }
    }

    if host.read_plugin_projection("ape.render.only", &scope).is_ok() {
        return Err("ui.render-only plugin must not read download projection".to_string());
    }
    if host.read_plugin_projection("ape.unknown", &scope).is_ok() {
        return Err("unrecognized plugin must not read download projection".to_string());
    }
    if host.attempt_plugin_write_proxy("ape.downloads.status", "cancel").is_ok() {
        return Err("plugin write proxy must be denied".to_string());
    }
    if host.attempt_plugin_write_proxy("ape.unknown", "submit").unwrap_err().error_code() != "unrecognized_plugin" {
        return Err("unrecognized plugin write proxy must report unrecognized_plugin".to_string());
    }

    if scenario == "permissions" {
        // Also verify narrowed resource_scope blocks read even when user_granted has read
        let narrow_scope = BTreeSet::from([PERM_UI_RENDER.to_string()]);
        if host.read_plugin_projection("ape.downloads.status", &narrow_scope).is_ok() {
            return Err("narrowed resource_scope must block downloads.status.read".to_string());
        }
        println!(
            "{}",
            serde_json::to_string_pretty(&serde_json::json!({
                "contract": ACS_APE_READONLY_CONTRACT,
                "scenario": "permissions",
                "ok": true,
                "zero_secret_leak_verified": true,
                "write_proxy_denied": true,
                "narrow_scope_denied": true,
            }))
            .unwrap()
        );
        return Ok(());
    }

    if scenario == "consistency" {
        host.set_builtin_task_status(&t1, TaskStatus::Completed);
        let p2 = host.builtin_panel_view();
        let i2 = host.render_status_item("ape.downloads.status", &scope).map_err(|e| e.to_string())?;
        if p2.active_count != 1 || i2.badge_count != 1 || p2.completed_count != 1 {
            return Err("dynamic task count transition mismatch".to_string());
        }
        println!(
            "{}",
            serde_json::to_string_pretty(&serde_json::json!({
                "contract": ACS_APE_READONLY_CONTRACT,
                "scenario": "consistency",
                "ok": true,
                "initial_active_count": panel.active_count,
                "after_complete_active_count": p2.active_count,
                "plugin_badge_count": i2.badge_count,
                "other_principal_isolated": true,
            }))
            .unwrap()
        );
        return Ok(());
    }

    // Lifecycle: escalation approval, hot-update, rollback, revoke, stale callbacks
    let stale_cb_gen1 = item1.clone();
    let mut esc_pkg = sample_plugin_pkg("1.1.0", "DL-v2", PluginBehavior::Normal);
    esc_pkg.requested_permissions.insert("downloads.write".to_string());
    if host.hot_update(esc_pkg).unwrap_err().error_code() != "pending_approval_required" {
        return Err("expected pending_approval_required on permission escalation".to_string());
    }
    let gen2 = host
        .hot_update(sample_plugin_pkg("1.2.0", "DL-v2", PluginBehavior::Normal))
        .map_err(|e| e.to_string())?;
    if gen2 <= gen1 {
        return Err("generation must advance on hot_update".to_string());
    }
    if !matches!(host.commit_async_callback(stale_cb_gen1, &scope), CallbackOutcome::DroppedStale { .. }) {
        return Err("stale gen1 callback must be dropped after hot_update".to_string());
    }

    let item2 = host.render_status_item("ape.downloads.status", &scope).map_err(|e| e.to_string())?;
    let gen3 = host.rollback_plugin("ape.downloads.status").map_err(|e| e.to_string())?;
    if gen3 <= gen2 || !matches!(host.commit_async_callback(item2, &scope), CallbackOutcome::DroppedStale { .. }) {
        return Err("stale gen2 callback must be dropped after rollback".to_string());
    }

    if scenario == "lifecycle" {
        let item3 = host.render_status_item("ape.downloads.status", &scope).map_err(|e| e.to_string())?;
        let _gen_rev = host.revoke_plugin("ape.downloads.status").map_err(|e| e.to_string())?;
        if !matches!(host.commit_async_callback(item3, &scope), CallbackOutcome::DroppedStale { .. }) {
            return Err("stale gen3 callback must be dropped after revoke".to_string());
        }
        if host.rollback_plugin("ape.downloads.status").is_ok() {
            return Err("revoked plugin must not rollback".to_string());
        }
        if host.install_plugin(sample_plugin_pkg("1.0.0", "Reinstall", PluginBehavior::Normal), readonly_host_cap()).is_ok() {
            return Err("revoked plugin must not silently reinstall".to_string());
        }
        println!(
            "{}",
            serde_json::to_string_pretty(&serde_json::json!({
                "contract": ACS_APE_READONLY_CONTRACT,
                "scenario": "lifecycle",
                "ok": true,
                "stale_callbacks_dropped": host.stale_callbacks_dropped(),
                "revoked_rollback_denied": true,
            }))
            .unwrap()
        );
        return Ok(());
    }

    // Crash / unsafe markup / forbidden action / over-budget isolation + service restart fence
    let pre_restart_item = host.render_status_item("ape.downloads.status", &scope).map_err(|e| e.to_string())?;
    host.restart_download_service("dl-svc-2").map_err(|e| e.to_string())?;
    if !matches!(host.commit_async_callback(pre_restart_item, &scope), CallbackOutcome::DroppedStale { .. }) {
        return Err("pre-restart callback must be dropped after service restart".to_string());
    }

    // Capture live pre-crash callback, then crash plugin -> pre-crash callback MUST be dropped!
    let pre_crash_item = host.render_status_item("ape.downloads.status", &scope).map_err(|e| e.to_string())?;
    for (ver, behavior) in [
        ("1.3.0-crash", PluginBehavior::SimulatedPanic),
        ("1.3.1-xss", PluginBehavior::SimulatedUnsafeMarkup),
        ("1.3.2-act", PluginBehavior::SimulatedForbiddenAction),
        ("1.3.3-fuel", PluginBehavior::SimulatedOverBudget),
    ] {
        host.hot_update(sample_plugin_pkg(ver, "Fault", behavior)).map_err(|e| e.to_string())?;
        if host.render_status_item("ape.downloads.status", &scope).unwrap_err().error_code() != "plugin_faulted" {
            return Err(format!("expected plugin_faulted for {ver}"));
        }
        if host.rendered_item("ape.downloads.status").is_some() {
            return Err("faulted plugin item must be cleared".to_string());
        }
    }
    if !matches!(host.commit_async_callback(pre_crash_item, &scope), CallbackOutcome::DroppedStale { .. }) {
        return Err("pre-crash callback must be dropped after fault isolation".to_string());
    }

    host.set_builtin_task_status(&t1, TaskStatus::Completed);
    if host.builtin_panel_view().active_count != 1 {
        return Err("built-in download count broken after plugin faults".to_string());
    }

    if scenario == "faults" {
        println!(
            "{}",
            serde_json::to_string_pretty(&serde_json::json!({
                "contract": ACS_APE_READONLY_CONTRACT,
                "scenario": "faults",
                "ok": true,
                "stale_callbacks_dropped": host.stale_callbacks_dropped(),
                "builtin_active_count_after_faults": host.builtin_panel_view().active_count,
            }))
            .unwrap()
        );
        return Ok(());
    }

    // Recover plugin cleanly, capture pre-disable callback, then globally disable & re-enable -> pre-disable callback MUST be dropped both ways!
    host.hot_update(sample_plugin_pkg("1.4.0-ok", "Recovered", PluginBehavior::Normal))
        .map_err(|e| e.to_string())?;
    let pre_disable_item = host
        .render_status_item("ape.downloads.status", &scope)
        .map_err(|e| e.to_string())?;
    host.set_all_plugins_disabled(true);
    if !matches!(
        host.commit_async_callback(pre_disable_item.clone(), &scope),
        CallbackOutcome::DroppedStale { .. }
    ) {
        return Err("pre-disable callback must be dropped while plugins are disabled".to_string());
    }
    let t3 = host
        .submit_builtin_download("auto-scape", "https://example.invalid/d.bin", "/tmp/d.bin", secret_cred, "tab-3")
        .map_err(|e| e.to_string())?;
    if t3.is_empty() || host.builtin_panel_view().active_count != 2 {
        return Err("built-in downloads must work with all plugins disabled".to_string());
    }
    host.set_all_plugins_disabled(false);
    if !matches!(
        host.commit_async_callback(pre_disable_item, &scope),
        CallbackOutcome::DroppedStale { .. }
    ) {
        return Err("pre-disable callback must still be dropped after re-enabling plugins".to_string());
    }

    // Revoke plugin -> rollback refused
    let _gen_rev = host.revoke_plugin("ape.downloads.status").map_err(|e| e.to_string())?;
    if host.rollback_plugin("ape.downloads.status").is_ok() {
        return Err("revoked plugin must not rollback".to_string());
    }

    let summary = serde_json::json!({
        "contract": ACS_APE_READONLY_CONTRACT,
        "scenario": scenario,
        "ok": true,
        "count_consistency_verified": true,
        "zero_secret_leak_verified": true,
        "stale_callbacks_dropped": host.stale_callbacks_dropped(),
        "all_plugins_disabled_downloads_ok": true,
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

    #[test]
    fn acs08_permission_intersection_consistency_lifecycle_and_stale_callback_fences() {
        let scope = readonly_host_cap();
        let mut host = ApeReadOnlyHost::new("auto-scape", "dl-svc-1").unwrap();
        let t1 = host
            .submit_builtin_download("auto-scape", "https://u/a", "/p/a", "CRED-1", "ctx-1")
            .unwrap();
        host.submit_builtin_download("027-file-manager", "https://u/b", "/p/b", "CRED-2", "ctx-2")
            .unwrap();

        // 1. 5-way intersection drops any permission missing from ANY of the 5 sets
        let inputs = PermissionInputs {
            host_cap: readonly_host_cap(),
            plugin_requested: BTreeSet::from([
                PERM_UI_RENDER.into(),
                PERM_DOWNLOADS_STATUS_READ.into(),
                "downloads.write".into(),
            ]),
            user_granted: BTreeSet::from([
                PERM_UI_RENDER.into(),
                PERM_DOWNLOADS_STATUS_READ.into(),
                "downloads.write".into(),
            ]),
            service_policy_cap: readonly_host_cap(),
            resource_scope: BTreeSet::from([PERM_UI_RENDER.into()]),
        };
        assert_eq!(inputs.effective(), BTreeSet::from([PERM_UI_RENDER.to_string()]));

        // 2. Active count consistency & service restart fence
        host.install_plugin(
            sample_plugin_pkg("1.0.0", "Downloads", PluginBehavior::Normal),
            readonly_host_cap(),
        )
        .unwrap();
        let item = host.render_status_item("ape.downloads.status", &scope).unwrap();
        assert_eq!(item.badge_count, host.builtin_panel_view().active_count);
        assert_eq!(item.badge_count, 1);

        let old_svc_cb = item.clone();
        host.restart_download_service("dl-svc-2").unwrap();
        assert!(matches!(
            host.commit_async_callback(old_svc_cb, &scope),
            CallbackOutcome::DroppedStale { .. }
        ));

        // 3. Even if user approves a pending update requesting downloads.write, host_cap STILL strips it!
        let mut esc = sample_plugin_pkg("1.0.1", "DL-Esc", PluginBehavior::Normal);
        esc.requested_permissions.insert("downloads.write".into());
        assert_eq!(
            host.hot_update(esc).unwrap_err().error_code(),
            "pending_approval_required"
        );
        host.approve_pending_update(
            "ape.downloads.status",
            BTreeSet::from(["downloads.write".to_string()]),
        )
        .unwrap();
        let eff_after_esc = host.effective_permissions("ape.downloads.status", &scope).unwrap();
        assert!(!eff_after_esc.contains("downloads.write"));
        assert!(eff_after_esc.contains(PERM_DOWNLOADS_STATUS_READ));

        // 4. Revoking a user permission immediately invalidates prior callback & blocks reads
        let item_before_perm_revoke = host.render_status_item("ape.downloads.status", &scope).unwrap();
        host.revoke_user_permission("ape.downloads.status", PERM_DOWNLOADS_STATUS_READ)
            .unwrap();
        assert!(matches!(
            host.commit_async_callback(item_before_perm_revoke, &scope),
            CallbackOutcome::DroppedStale { .. }
        ));
        assert_eq!(
            host.read_plugin_projection("ape.downloads.status", &scope)
                .unwrap_err()
                .error_code(),
            "permission_denied"
        );

        // Re-grant via pending approval flow & verify fault isolation
        let mut recover = sample_plugin_pkg("1.1.0", "Bad", PluginBehavior::SimulatedUnsafeMarkup);
        recover.requested_permissions = readonly_host_cap();
        assert_eq!(
            host.hot_update(recover).unwrap_err().error_code(),
            "pending_approval_required"
        );
        host.approve_pending_update("ape.downloads.status", readonly_host_cap())
            .unwrap();
        assert_eq!(
            host.render_status_item("ape.downloads.status", &scope)
                .unwrap_err()
                .error_code(),
            "plugin_faulted"
        );
        host.hot_update(sample_plugin_pkg("1.2.0", "BadAct", PluginBehavior::SimulatedForbiddenAction))
            .unwrap();
        assert_eq!(
            host.render_status_item("ape.downloads.status", &scope)
                .unwrap_err()
                .error_code(),
            "plugin_faulted"
        );
        host.hot_update(sample_plugin_pkg("1.3.0", "Over", PluginBehavior::SimulatedOverBudget))
            .unwrap();
        assert_eq!(
            host.render_status_item("ape.downloads.status", &scope)
                .unwrap_err()
                .error_code(),
            "plugin_faulted"
        );

        // Built-in download still completes cleanly!
        assert!(host.set_builtin_task_status(&t1, TaskStatus::Completed));
        assert_eq!(host.builtin_panel_view().active_count, 0);
        assert_eq!(host.builtin_panel_view().completed_count, 1);
    }

    #[test]
    fn acs08_review_hardening_whitespace_ids_markup_variants_bounds_and_disable_fences() {
        let scope = readonly_host_cap();
        let mut host = ApeReadOnlyHost::new("auto-scape", "dl-svc-1").unwrap();

        // P1-1: Leading/trailing whitespace or control chars in IDs/versions MUST be rejected!
        for bad_ver in [" 1.0.0 ", "\n1.0.0\n", "1.0.0\t", ""] {
            assert_eq!(
                host.install_plugin(
                    sample_plugin_pkg(bad_ver, "DL", PluginBehavior::Normal),
                    readonly_host_cap(),
                )
                .unwrap_err()
                .error_code(),
                "invalid_identifier"
            );
        }
        assert!(ApeReadOnlyHost::new(" auto-scape ", "dl-svc-1").is_err());

        // P1-2: Comprehensive unsafe markup variants rejected
        for bad_label in [
            "<img src=x onclick=alert(1)>",
            "<svg/onfocus=alert(1)>",
            "<iframe src=x>",
            "hello onerror =alert(1)",
            "vbscript:msgbox(1)",
            "data:text/html,boom",
            "bad\x07bell",
        ] {
            assert!(
                contains_unsafe_markup(bad_label),
                "expected unsafe markup rejection for {bad_label:?}"
            );
        }
        assert!(!contains_unsafe_markup("Downloads: 2 active"));
        assert!(!contains_unsafe_markup("Connection: online")); // "on" inside word is safe

        // P2-2: Same-ID service restart rejected; rollback clears pending_update
        assert_eq!(
            host.restart_download_service("dl-svc-1")
                .unwrap_err()
                .error_code(),
            "invalid_identifier"
        );
        host.install_plugin(
            sample_plugin_pkg("1.0.0", "DL", PluginBehavior::Normal),
            readonly_host_cap(),
        )
        .unwrap();
        host.hot_update(sample_plugin_pkg("2.0.0", "DL2", PluginBehavior::Normal))
            .unwrap();
        let mut esc = sample_plugin_pkg("3.0.0", "DL3", PluginBehavior::Normal);
        esc.requested_permissions.insert("downloads.write".into());
        assert_eq!(
            host.hot_update(esc).unwrap_err().error_code(),
            "pending_approval_required"
        );
        host.rollback_plugin("ape.downloads.status").unwrap();
        assert_eq!(
            host.approve_pending_update(
                "ape.downloads.status",
                BTreeSet::from(["downloads.write".to_string()]),
            )
            .unwrap_err()
            .error_code(),
            "rollback_unavailable"
        );

        // P2-3: Crash & global disable/re-enable both drop stale callbacks
        let pre_disable = host.render_status_item("ape.downloads.status", &scope).unwrap();
        host.set_all_plugins_disabled(true);
        assert!(matches!(
            host.commit_async_callback(pre_disable.clone(), &scope),
            CallbackOutcome::DroppedStale { .. }
        ));
        host.set_all_plugins_disabled(false);
        assert!(matches!(
            host.commit_async_callback(pre_disable, &scope),
            CallbackOutcome::DroppedStale { .. }
        ));

        let pre_crash = host.render_status_item("ape.downloads.status", &scope).unwrap();
        host.hot_update(sample_plugin_pkg("2.1.0-panic", "Boom", PluginBehavior::SimulatedPanic))
            .unwrap();
        assert_eq!(
            host.render_status_item("ape.downloads.status", &scope)
                .unwrap_err()
                .error_code(),
            "plugin_faulted"
        );
        assert!(matches!(
            host.commit_async_callback(pre_crash, &scope),
            CallbackOutcome::DroppedStale { .. }
        ));

        // P1-3: Strict CLI flag parser rejects unknown flags, dangling values, and flag-as-value
        assert!(parse_cli_flags(&["--bogus".into(), "1".into()], "--acs-ape-sample-bench", &["--mode"]).is_err());
        assert!(parse_cli_flags(&["--mode".into()], "--acs-ape-sample-bench", &["--mode"]).is_err());
        assert!(parse_cli_flags(&["--work-dir".into(), "--scenario".into(), "all".into()], "--acs-ape-sample-verify", &["--work-dir", "--scenario"]).is_err());
    }
}
