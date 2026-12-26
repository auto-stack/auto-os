//! PLAN-115 (ACS-16B): Local read-only ACS capability status evaluator and
//! validated navigation router (`acs-route/1` alongside legacy `launch/1`).
//!
//! Design invariants:
//! - Evaluating local capability status is strictly read-only: it never wakes
//!   a provider, triggers an authorization prompt, or probes user data.
//! - Five status axes stay independent and never substitute for one another:
//!   platform support, installation, current-app policy, instance health, and
//!   snapshot freshness. Missing data is reported as `pending_check` /
//!   `unknown`, never inferred from process liveness.
//! - Route parameters are strictly validated and never passed to a shell or
//!   command interpreter. Legacy `autoos.launch\t<id>` stays untouched; new
//!   navigation uses the explicit `acs-route/1` channel with `req_seq`
//!   deduplication and safe fallback when the key is unknown or the receiver
//!   is absent.

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};

pub const ACS_ROUTE_PROTOCOL: &str = "acs-route/1";
pub const LEGACY_LAUNCH_PROTOCOL: &str = "launch/1";
pub const DEFAULT_STUDIO_APP_ID: &str = "acs-studio";

const ALLOWED_VIEWS: &[&str] = &["gallery", "detail", "guides", "composer"];
const ALLOWED_SOURCES: &[&str] = &[
    "launcher",
    "settings",
    "managed-desktop",
    "legacy-launcher",
    "test",
];

// ---------------------------------------------------------------------------
// Public catalog snapshot structures (acs.catalog.public/1)
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, Deserialize)]
pub struct PublicCatalog {
    pub schema: String,
    pub release: CatalogRelease,
    pub capabilities: Vec<CatalogCapability>,
    pub records: Vec<CatalogRecord>,
    pub integrity: CatalogIntegrity,
}

#[derive(Clone, Debug, Deserialize)]
pub struct CatalogRelease {
    pub version: String,
    #[serde(default)]
    pub channel: String,
    #[serde(default)]
    pub data_class: String,
}

#[derive(Clone, Debug, Deserialize)]
pub struct CatalogIntegrity {
    pub content_sha256: String,
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq, Eq)]
pub struct LocalizedText {
    pub en: String,
    pub zh: String,
}

#[derive(Clone, Debug, Deserialize)]
pub struct CatalogCapability {
    pub capability_key: String,
    pub display_name: LocalizedText,
    pub summary: LocalizedText,
    pub category: String,
    pub delivery_model: String,
    pub provider: String,
    #[serde(default)]
    pub app_id: Option<String>,
    #[serde(default)]
    pub legacy_names: Vec<String>,
    #[serde(default)]
    pub studio_search_terms: Vec<String>,
}

#[derive(Clone, Debug, Deserialize)]
pub struct CatalogRecord {
    pub version: String,
    pub target_os: String,
    pub target_arch: String,
    pub host: String,
    pub capability_key: String,
    pub operation: String,
    pub contract_version: String,
    pub provider: String,
    pub access_mode: String,
    pub support_status: String,
    #[serde(default)]
    pub unsupported_reason: Option<String>,
    #[serde(default)]
    pub limitations: Vec<String>,
}

/// Canonicalize JSON matching Python `json.dumps(..., ensure_ascii=False, indent=2, sort_keys=True) + "\n"`.
fn canonical_json_bytes(value: &serde_json::Value) -> Vec<u8> {
    let mut out = String::new();
    write_pretty_sorted_json(value, 0, &mut out);
    out.push('\n');
    out.into_bytes()
}

fn write_pretty_sorted_json(value: &serde_json::Value, indent: usize, out: &mut String) {
    match value {
        serde_json::Value::Null => out.push_str("null"),
        serde_json::Value::Bool(b) => out.push_str(if *b { "true" } else { "false" }),
        serde_json::Value::Number(n) => out.push_str(&n.to_string()),
        serde_json::Value::String(s) => {
            out.push_str(&serde_json::to_string(s).unwrap_or_else(|_| "\"\"".into()));
        }
        serde_json::Value::Array(items) => {
            if items.is_empty() {
                out.push_str("[]");
                return;
            }
            out.push_str("[\n");
            let child_indent = indent + 2;
            for (i, item) in items.iter().enumerate() {
                if i > 0 {
                    out.push_str(",\n");
                }
                for _ in 0..child_indent {
                    out.push(' ');
                }
                write_pretty_sorted_json(item, child_indent, out);
            }
            out.push('\n');
            for _ in 0..indent {
                out.push(' ');
            }
            out.push(']');
        }
        serde_json::Value::Object(map) => {
            if map.is_empty() {
                out.push_str("{}");
                return;
            }
            out.push_str("{\n");
            let child_indent = indent + 2;
            let mut keys: Vec<&String> = map.keys().collect();
            keys.sort();
            for (i, k) in keys.iter().enumerate() {
                if i > 0 {
                    out.push_str(",\n");
                }
                for _ in 0..child_indent {
                    out.push(' ');
                }
                out.push_str(&serde_json::to_string(k).unwrap_or_else(|_| "\"\"".into()));
                out.push_str(": ");
                write_pretty_sorted_json(&map[*k], child_indent, out);
            }
            out.push('\n');
            for _ in 0..indent {
                out.push(' ');
            }
            out.push('}');
        }
    }
}

/// Load and integrity-verify a bundled `acs.catalog.public/1` file without
/// touching network, spawning processes, or probing user data.
pub fn load_public_catalog(path: &Path) -> Result<PublicCatalog, String> {
    let text = std::fs::read_to_string(path)
        .map_err(|e| format!("failed to read catalog {}: {e}", path.display()))?;
    let mut raw: serde_json::Value = serde_json::from_str(&text)
        .map_err(|e| format!("invalid catalog JSON {}: {e}", path.display()))?;
    let obj = raw
        .as_object_mut()
        .ok_or_else(|| "catalog root must be a JSON object".to_string())?;
    let schema = obj
        .get("schema")
        .and_then(|v| v.as_str())
        .unwrap_or_default();
    if schema != "acs.catalog.public/1" {
        return Err(format!("unsupported catalog schema: {schema}"));
    }
    let expected_sha = obj
        .get("integrity")
        .and_then(|v| v.get("content_sha256"))
        .and_then(|v| v.as_str())
        .ok_or_else(|| "catalog missing integrity.content_sha256".to_string())?
        .to_string();

    let mut body_without_integrity = obj.clone();
    body_without_integrity.remove("integrity");
    let canonical = canonical_json_bytes(&serde_json::Value::Object(body_without_integrity));
    let actual_sha = format!("{:x}", Sha256::digest(&canonical));
    if actual_sha != expected_sha {
        return Err(format!(
            "catalog integrity mismatch: expected {expected_sha}, got {actual_sha}"
        ));
    }

    serde_json::from_value::<PublicCatalog>(raw)
        .map_err(|e| format!("catalog schema parse error: {e}"))
}

// ---------------------------------------------------------------------------
// Local read-only status evaluation (AC-01 / V-01)
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct EvalContext {
    pub target_version: String,
    pub target_os: String,
    pub target_arch: String,
    pub host: String,
    pub principal_account: String,
    pub principal_app: String,
    pub now_epoch_s: u64,
    #[serde(default)]
    pub receiver_available: bool,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct LocalOverlay {
    #[serde(default)]
    pub snapshot_epoch_s: Option<u64>,
    #[serde(default = "default_max_age_s")]
    pub max_age_s: u64,
    #[serde(default)]
    pub providers: BTreeMap<String, LocalProviderState>,
    #[serde(default)]
    pub policies: Vec<PolicyEntry>,
    #[serde(default)]
    pub approved_logs: BTreeMap<String, Vec<String>>,
}

fn default_max_age_s() -> u64 {
    3600
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct LocalProviderState {
    /// None means installation state is unknown / missing metadata.
    #[serde(default)]
    pub installed: Option<bool>,
    #[serde(default)]
    pub installed_version: Option<String>,
    /// "ready" | "standby_on_demand" | "fault" | "unknown" | "not_applicable"
    #[serde(default)]
    pub instance_state: Option<String>,
    #[serde(default)]
    pub fault_reason: Option<String>,
    /// Even if a provider process is alive, it MUST NOT be used to infer permission.
    #[serde(default)]
    pub process_alive: bool,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct PolicyEntry {
    pub account_id: String,
    pub app_id: String,
    pub capability_key: String,
    /// "allowed" | "denied_for_app" | "pending_check" | "unknown"
    pub decision: String,
    #[serde(default)]
    pub reason: Option<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct StudioRouteHint {
    pub protocol: String,
    pub target_app: String,
    pub capability_key: String,
    pub view_tab: String,
    pub receiver_available: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct LocalCapabilityRow {
    pub capability_key: String,
    pub display_name: LocalizedText,
    pub summary: LocalizedText,
    pub category: String,
    pub delivery_model: String,
    pub provider: String,
    pub app_id: Option<String>,
    pub platform_support: String,
    pub install_state: String,
    pub policy_state: String,
    pub instance_state: String,
    pub freshness: String,
    pub settings_bucket: String,
    pub limitations: Vec<String>,
    pub recommended_action: String,
    pub approved_logs: Vec<String>,
    pub studio_route: StudioRouteHint,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct SideEffectAudit {
    pub read_only: bool,
    pub provider_wakeups: u32,
    pub auth_prompts: u32,
    pub user_data_probes: u32,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct LocalCapabilityReport {
    pub schema: String,
    pub catalog_version: String,
    pub target_os: String,
    pub target_arch: String,
    pub host: String,
    pub principal_account: String,
    pub principal_app: String,
    pub freshness: String,
    pub total: usize,
    pub available_count: usize,
    pub needs_attention_count: usize,
    pub side_effects: SideEffectAudit,
    pub items: Vec<LocalCapabilityRow>,
}

fn aggregate_platform_support(records: &[&CatalogRecord]) -> (String, Vec<String>) {
    if records.is_empty() {
        return (
            "pending_verification".to_string(),
            vec!["No verification record for this version/platform/host; awaiting check".to_string()],
        );
    }
    let mut limitations: Vec<String> = Vec::new();
    let mut has_supported = false;
    let mut has_preview = false;
    let mut has_host_only = false;
    let mut has_pending = false;
    let mut has_unsupported = false;

    for r in records {
        match r.support_status.as_str() {
            "supported" => has_supported = true,
            "preview" => has_preview = true,
            "host_only" => has_host_only = true,
            "pending_verification" => has_pending = true,
            "unsupported" => {
                has_unsupported = true;
                if let Some(reason) = &r.unsupported_reason {
                    if !reason.is_empty() && !limitations.contains(reason) {
                        limitations.push(reason.clone());
                    }
                }
            }
            _ => has_pending = true,
        }
        for lim in &r.limitations {
            if !lim.is_empty() && !limitations.contains(lim) {
                limitations.push(lim.clone());
            }
        }
    }

    let status = if has_supported {
        "supported"
    } else if has_preview {
        "preview"
    } else if has_host_only {
        "host_only"
    } else if has_pending {
        "pending_verification"
    } else if has_unsupported {
        "unsupported"
    } else {
        "pending_verification"
    };
    (status.to_string(), limitations)
}

/// Evaluate local read-only capability status for a given catalog, principal
/// `(account, app)`, target platform/host, and local overlay.
///
/// Strictly pure/read-only: zero I/O, zero spawns, zero prompts.
pub fn evaluate_local_capabilities(
    catalog: &PublicCatalog,
    ctx: &EvalContext,
    overlay: &LocalOverlay,
) -> Result<LocalCapabilityReport, String> {
    if catalog.release.version != ctx.target_version {
        return Err(format!(
            "catalog version mismatch: requested {}, loaded {}",
            ctx.target_version, catalog.release.version
        ));
    }

    let freshness = match overlay.snapshot_epoch_s {
        None => "unknown".to_string(),
        Some(ts) => {
            if ctx.now_epoch_s >= ts && ctx.now_epoch_s - ts > overlay.max_age_s {
                "stale".to_string()
            } else {
                "fresh".to_string()
            }
        }
    };

    let mut items = Vec::with_capacity(catalog.capabilities.len());
    for cap in &catalog.capabilities {
        let matching_records: Vec<&CatalogRecord> = catalog
            .records
            .iter()
            .filter(|r| {
                r.version == ctx.target_version
                    && r.target_os == ctx.target_os
                    && r.target_arch == ctx.target_arch
                    && r.host == ctx.host
                    && r.capability_key == cap.capability_key
            })
            .collect();

        let (platform_support, mut limitations) = aggregate_platform_support(&matching_records);
        let provider_state = overlay.providers.get(&cap.provider);

        // 1. Install state (independent of instance health and policy)
        let install_state = match cap.delivery_model.as_str() {
            "platform_delegated" => "platform_delegated".to_string(),
            "builtin" => "builtin".to_string(),
            _ => match provider_state.and_then(|p| p.installed) {
                Some(true) => "installed".to_string(),
                Some(false) => "not_installed".to_string(),
                None => "unknown".to_string(),
            },
        };

        // 2. Policy state (strictly isolated by principal_account + principal_app + capability_key;
        //    NEVER inferred from provider_state.process_alive!)
        let policy_match = overlay.policies.iter().find(|p| {
            p.account_id == ctx.principal_account
                && p.app_id == ctx.principal_app
                && p.capability_key == cap.capability_key
        });
        let (policy_state, policy_reason) = match policy_match {
            Some(entry) => match entry.decision.as_str() {
                "allowed" => ("allowed".to_string(), entry.reason.clone()),
                "denied_for_app" => ("denied_for_app".to_string(), entry.reason.clone()),
                "pending_check" => ("pending_check".to_string(), entry.reason.clone()),
                _ => ("unknown".to_string(), entry.reason.clone()),
            },
            None => (
                "pending_check".to_string(),
                Some("No local policy grant recorded for this account and app; pending check".to_string()),
            ),
        };
        if let Some(reason) = policy_reason {
            if !reason.is_empty() && !limitations.contains(&reason) {
                limitations.push(reason);
            }
        }

        // 3. Instance health state (independent of install_state & policy_state;
        //    on-demand standby is NEVER confused with fault or not_installed)
        let instance_state = if install_state == "not_installed" {
            "not_applicable".to_string()
        } else if let Some(ps) = provider_state {
            if let Some(reason) = &ps.fault_reason {
                if !reason.is_empty() && !limitations.contains(reason) {
                    limitations.push(reason.clone());
                }
            }
            match ps.instance_state.as_deref() {
                Some("ready") => "ready".to_string(),
                Some("standby_on_demand") => "standby_on_demand".to_string(),
                Some("fault") => "fault".to_string(),
                Some("not_applicable") => "not_applicable".to_string(),
                _ => "unknown".to_string(),
            }
        } else if cap.delivery_model == "platform_delegated" {
            "not_applicable".to_string()
        } else {
            "unknown".to_string()
        };

        if freshness == "stale" {
            limitations.push("Local status snapshot is stale; refresh needed".to_string());
        } else if freshness == "unknown" {
            limitations.push("Local status snapshot timestamp missing; pending check".to_string());
        }

        // 4. Settings bucket ("available" vs "needs_attention") & recommended action
        let is_available = matches!(platform_support.as_str(), "supported" | "preview" | "host_only")
            && matches!(
                install_state.as_str(),
                "installed" | "builtin" | "platform_delegated"
            )
            && policy_state == "allowed"
            && matches!(
                instance_state.as_str(),
                "ready" | "standby_on_demand" | "not_applicable"
            )
            && freshness == "fresh";

        let settings_bucket = if is_available {
            "available".to_string()
        } else {
            "needs_attention".to_string()
        };

        let recommended_action = if platform_support == "unsupported" {
            "Not supported on this platform/host; see documentation for alternatives".to_string()
        } else if install_state == "not_installed" {
            format!("Install provider `{}` to enable this capability", cap.provider)
        } else if instance_state == "fault" {
            format!(
                "Inspect approved logs and restart provider `{}`",
                cap.provider
            )
        } else if policy_state == "denied_for_app" {
            format!(
                "Grant `{}` permission for app `{}` under account `{}` in Settings",
                cap.capability_key, ctx.principal_app, ctx.principal_account
            )
        } else if freshness == "stale" {
            "Refresh local capability status snapshot".to_string()
        } else if platform_support == "pending_verification"
            || install_state == "unknown"
            || policy_state == "pending_check"
            || policy_state == "unknown"
            || instance_state == "unknown"
            || freshness == "unknown"
        {
            "Pending check: missing verification or local policy metadata".to_string()
        } else if instance_state == "standby_on_demand" {
            "Ready on demand; provider starts automatically when invoked".to_string()
        } else {
            "Available for use; open ACS Studio for guides and samples".to_string()
        };

        let approved_logs = overlay
            .approved_logs
            .get(&cap.capability_key)
            .cloned()
            .unwrap_or_default();

        items.push(LocalCapabilityRow {
            capability_key: cap.capability_key.clone(),
            display_name: LocalizedText {
                en: cap.display_name.en.clone(),
                zh: cap.display_name.zh.clone(),
            },
            summary: LocalizedText {
                en: cap.summary.en.clone(),
                zh: cap.summary.zh.clone(),
            },
            category: cap.category.clone(),
            delivery_model: cap.delivery_model.clone(),
            provider: cap.provider.clone(),
            app_id: cap.app_id.clone(),
            platform_support,
            install_state,
            policy_state,
            instance_state,
            freshness: freshness.clone(),
            settings_bucket,
            limitations,
            recommended_action,
            approved_logs,
            studio_route: StudioRouteHint {
                protocol: ACS_ROUTE_PROTOCOL.to_string(),
                target_app: DEFAULT_STUDIO_APP_ID.to_string(),
                capability_key: cap.capability_key.clone(),
                view_tab: "detail".to_string(),
                receiver_available: ctx.receiver_available,
            },
        });
    }

    items.sort_by(|a, b| a.capability_key.cmp(&b.capability_key));
    let available_count = items
        .iter()
        .filter(|i| i.settings_bucket == "available")
        .count();
    let needs_attention_count = items.len() - available_count;

    Ok(LocalCapabilityReport {
        schema: "acs.local-status/1".to_string(),
        catalog_version: catalog.release.version.clone(),
        target_os: ctx.target_os.clone(),
        target_arch: ctx.target_arch.clone(),
        host: ctx.host.clone(),
        principal_account: ctx.principal_account.clone(),
        principal_app: ctx.principal_app.clone(),
        freshness,
        total: items.len(),
        available_count,
        needs_attention_count,
        side_effects: SideEffectAudit {
            read_only: true,
            provider_wakeups: 0,
            auth_prompts: 0,
            user_data_probes: 0,
        },
        items,
    })
}

// ---------------------------------------------------------------------------
// Navigation protocol validation, negotiation & deduplication (AC-02 / V-02)
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct RouteRequest {
    /// "acs-route/1" or "launch/1"
    pub protocol: String,
    #[serde(default)]
    pub req_seq: u64,
    pub target_app: String,
    #[serde(default)]
    pub capability_key: String,
    #[serde(default)]
    pub view_tab: String,
    #[serde(default)]
    pub source: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ValidatedRoute {
    pub protocol: String,
    pub req_seq: u64,
    pub target_app: String,
    pub capability_key: String,
    pub view_tab: String,
    pub source: String,
    pub fallback_to_catalog: bool,
}

impl ValidatedRoute {
    /// Canonical pipe-delimited packet matching ACS Studio `ApplyNavPacket`:
    /// `<seq>|<capability_key>|<view_tab>|<source>`
    pub fn to_studio_packet(&self) -> String {
        format!(
            "{}|{}|{}|{}",
            self.req_seq, self.capability_key, self.view_tab, self.source
        )
    }

    /// Canonical wire line for `acs-route/1` desktop pipe channel (never appended to `autoos.launch`).
    pub fn to_wire_line(&self) -> String {
        format!(
            "acs.route/1\t{}\t{}\t{}\t{}\t{}",
            self.req_seq, self.target_app, self.capability_key, self.view_tab, self.source
        )
    }
}

pub fn is_valid_app_id(id: &str) -> bool {
    !id.is_empty()
        && id.len() <= 64
        && id.starts_with(|c: char| c.is_ascii_alphanumeric())
        && id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.'))
}

pub fn is_valid_capability_key(key: &str) -> bool {
    !key.is_empty()
        && key.len() <= 64
        && key.starts_with(|c: char| c.is_ascii_lowercase() || c.is_ascii_digit())
        && key
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
}

/// Parse an incoming desktop surface command line, cleanly separating legacy
/// `autoos.launch\t<app_id>` from `acs.route/1\t<seq>\t<app>\t<key>\t<view>\t<source>`.
/// Rejects blind tab-appending to `autoos.launch`.
pub fn parse_surface_command_line(line: &str) -> Result<RouteRequest, String> {
    if let Some(rest) = line.strip_prefix("autoos.launch\t") {
        if rest.contains('\t') || rest.contains(char::is_control) || !is_valid_app_id(rest) {
            return Err("legacy autoos.launch accepts only a single valid app_id without extra fields".to_string());
        }
        return Ok(RouteRequest {
            protocol: LEGACY_LAUNCH_PROTOCOL.to_string(),
            req_seq: 0,
            target_app: rest.to_string(),
            capability_key: String::new(),
            view_tab: String::new(),
            source: "legacy-launcher".to_string(),
        });
    }
    if let Some(rest) = line.strip_prefix("acs.route/1\t") {
        let parts: Vec<&str> = rest.split('\t').collect();
        if parts.len() != 5 {
            return Err(format!(
                "acs.route/1 expects 5 tab-separated fields, got {}",
                parts.len()
            ));
        }
        let req_seq = parts[0]
            .parse::<u64>()
            .map_err(|_| format!("invalid req_seq: {}", parts[0]))?;
        return Ok(RouteRequest {
            protocol: ACS_ROUTE_PROTOCOL.to_string(),
            req_seq,
            target_app: parts[1].to_string(),
            capability_key: parts[2].to_string(),
            view_tab: parts[3].to_string(),
            source: parts[4].to_string(),
        });
    }
    Err("unrecognized desktop command prefix".to_string())
}

/// Attach a validated ACS route packet to a child `Command` via environment
/// variables only (never invokes a shell or command interpreter).
pub fn apply_route_env(cmd: &mut std::process::Command, route: &ValidatedRoute) {
    cmd.env("AUTO_OS_ACS_ROUTE_PROTOCOL", &route.protocol)
        .env("AUTO_OS_ACS_ROUTE_PACKET", route.to_studio_packet())
        .env("AUTO_OS_ACS_ROUTE_KEY", &route.capability_key)
        .env("AUTO_OS_ACS_ROUTE_VIEW", &route.view_tab);
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct RouteDecision {
    pub outcome: String,
    pub protocol_used: String,
    pub target_app: String,
    pub req_seq: u64,
    pub effective_key: String,
    pub effective_view: String,
    pub spawned_window: bool,
    pub focused_window: bool,
    pub focus_count_total: u32,
    pub spawn_count_total: u32,
    pub business_actions: u32,
    pub message: String,
    pub packet: Option<String>,
}

/// Stateful host-side router for single-instance focus, `req_seq` deduplication,
/// protocol negotiation, unknown-key catalog fallback, and missing-receiver
/// settings fallback.
pub struct AcsRouter {
    known_keys: BTreeSet<String>,
    registered_receivers: BTreeSet<String>,
    registered_legacy_apps: BTreeSet<String>,
    running_instances: BTreeMap<String, ReceiverSession>,
}

#[derive(Clone, Debug, Default)]
struct ReceiverSession {
    spawn_count: u32,
    focus_count: u32,
    last_seq: u64,
    last_key: String,
    last_view: String,
}

impl AcsRouter {
    pub fn new(
        known_keys: impl IntoIterator<Item = String>,
        registered_receivers: impl IntoIterator<Item = String>,
        registered_legacy_apps: impl IntoIterator<Item = String>,
    ) -> Self {
        Self {
            known_keys: known_keys.into_iter().collect(),
            registered_receivers: registered_receivers.into_iter().collect(),
            registered_legacy_apps: registered_legacy_apps.into_iter().collect(),
            running_instances: BTreeMap::new(),
        }
    }

    pub fn from_catalog(
        catalog: &PublicCatalog,
        registered_receivers: impl IntoIterator<Item = String>,
        registered_legacy_apps: impl IntoIterator<Item = String>,
    ) -> Self {
        let keys = catalog
            .capabilities
            .iter()
            .map(|c| c.capability_key.clone());
        Self::new(keys, registered_receivers, registered_legacy_apps)
    }

    pub fn dispatch(&mut self, req: &RouteRequest) -> RouteDecision {
        // Legacy `launch/1` coexistence path: never requires route params and never
        // alters legacy app launch semantics.
        if req.protocol == LEGACY_LAUNCH_PROTOCOL {
            if !is_valid_app_id(&req.target_app) {
                return RouteDecision {
                    outcome: "rejected_invalid_params".to_string(),
                    protocol_used: LEGACY_LAUNCH_PROTOCOL.to_string(),
                    target_app: req.target_app.clone(),
                    req_seq: 0,
                    effective_key: String::new(),
                    effective_view: String::new(),
                    spawned_window: false,
                    focused_window: false,
                    focus_count_total: 0,
                    spawn_count_total: 0,
                    business_actions: 0,
                    message: "invalid legacy app_id".to_string(),
                    packet: None,
                };
            }
            if !req.capability_key.is_empty() || !req.view_tab.is_empty() {
                return RouteDecision {
                    outcome: "rejected_legacy_extra_fields".to_string(),
                    protocol_used: LEGACY_LAUNCH_PROTOCOL.to_string(),
                    target_app: req.target_app.clone(),
                    req_seq: 0,
                    effective_key: String::new(),
                    effective_view: String::new(),
                    spawned_window: false,
                    focused_window: false,
                    focus_count_total: 0,
                    spawn_count_total: 0,
                    business_actions: 0,
                    message: "legacy launch/1 does not accept route fields; negotiate acs-route/1".to_string(),
                    packet: None,
                };
            }
            if !self.registered_legacy_apps.contains(&req.target_app)
                && !self.registered_receivers.contains(&req.target_app)
            {
                return RouteDecision {
                    outcome: "receiver_missing_settings_fallback".to_string(),
                    protocol_used: LEGACY_LAUNCH_PROTOCOL.to_string(),
                    target_app: req.target_app.clone(),
                    req_seq: 0,
                    effective_key: String::new(),
                    effective_view: String::new(),
                    spawned_window: false,
                    focused_window: false,
                    focus_count_total: 0,
                    spawn_count_total: 0,
                    business_actions: 0,
                    message: format!("app `{}` not registered", req.target_app),
                    packet: None,
                };
            }
            let entry = self
                .running_instances
                .entry(req.target_app.clone())
                .or_default();
            let spawned = entry.spawn_count == 0;
            if spawned {
                entry.spawn_count = 1;
            }
            entry.focus_count += 1;
            return RouteDecision {
                outcome: "legacy_launch".to_string(),
                protocol_used: LEGACY_LAUNCH_PROTOCOL.to_string(),
                target_app: req.target_app.clone(),
                req_seq: 0,
                effective_key: String::new(),
                effective_view: "gallery".to_string(),
                spawned_window: spawned,
                focused_window: true,
                focus_count_total: entry.focus_count,
                spawn_count_total: entry.spawn_count,
                business_actions: 0,
                message: "dispatched via legacy launch/1".to_string(),
                packet: None,
            };
        }

        if req.protocol != ACS_ROUTE_PROTOCOL {
            return RouteDecision {
                outcome: "rejected_unsupported_protocol".to_string(),
                protocol_used: req.protocol.clone(),
                target_app: req.target_app.clone(),
                req_seq: req.req_seq,
                effective_key: String::new(),
                effective_view: String::new(),
                spawned_window: false,
                focused_window: false,
                focus_count_total: 0,
                spawn_count_total: 0,
                business_actions: 0,
                message: format!("unsupported protocol: {}", req.protocol),
                packet: None,
            };
        }

        // Strict parameter validation (zero shell/control/path injection tolerance)
        if req.req_seq == 0
            || !is_valid_app_id(&req.target_app)
            || !is_valid_capability_key(&req.capability_key)
            || !ALLOWED_VIEWS.contains(&req.view_tab.as_str())
            || !ALLOWED_SOURCES.contains(&req.source.as_str())
        {
            return RouteDecision {
                outcome: "rejected_invalid_params".to_string(),
                protocol_used: ACS_ROUTE_PROTOCOL.to_string(),
                target_app: req.target_app.clone(),
                req_seq: req.req_seq,
                effective_key: String::new(),
                effective_view: String::new(),
                spawned_window: false,
                focused_window: false,
                focus_count_total: self
                    .running_instances
                    .get(&req.target_app)
                    .map(|s| s.focus_count)
                    .unwrap_or(0),
                spawn_count_total: self
                    .running_instances
                    .get(&req.target_app)
                    .map(|s| s.spawn_count)
                    .unwrap_or(0),
                business_actions: 0,
                message: "invalid acs-route/1 parameters rejected without side effects".to_string(),
                packet: None,
            };
        }

        // Receiver registration check: if receiver is missing, keep Settings explanation
        if !self.registered_receivers.contains(&req.target_app) {
            return RouteDecision {
                outcome: "receiver_missing_settings_fallback".to_string(),
                protocol_used: ACS_ROUTE_PROTOCOL.to_string(),
                target_app: req.target_app.clone(),
                req_seq: req.req_seq,
                effective_key: req.capability_key.clone(),
                effective_view: "settings_explanation".to_string(),
                spawned_window: false,
                focused_window: false,
                focus_count_total: 0,
                spawn_count_total: 0,
                business_actions: 0,
                message: format!(
                    "receiver `{}` absent; retain Settings explanation for `{}`",
                    req.target_app, req.capability_key
                ),
                packet: None,
            };
        }

        let session = self
            .running_instances
            .entry(req.target_app.clone())
            .or_default();

        // Duplicate / stale req_seq deduplication: do NOT refocus or re-execute
        if req.req_seq <= session.last_seq {
            return RouteDecision {
                outcome: "dedup_ignored".to_string(),
                protocol_used: ACS_ROUTE_PROTOCOL.to_string(),
                target_app: req.target_app.clone(),
                req_seq: req.req_seq,
                effective_key: session.last_key.clone(),
                effective_view: session.last_view.clone(),
                spawned_window: false,
                focused_window: false,
                focus_count_total: session.focus_count,
                spawn_count_total: session.spawn_count,
                business_actions: 0,
                message: format!(
                    "duplicate or stale req_seq {} (last applied {}) ignored",
                    req.req_seq, session.last_seq
                ),
                packet: None,
            };
        }

        let unknown_key = !self.known_keys.contains(&req.capability_key);
        let effective_view = if unknown_key {
            "gallery".to_string()
        } else {
            req.view_tab.clone()
        };

        let validated = ValidatedRoute {
            protocol: ACS_ROUTE_PROTOCOL.to_string(),
            req_seq: req.req_seq,
            target_app: req.target_app.clone(),
            capability_key: req.capability_key.clone(),
            view_tab: effective_view.clone(),
            source: req.source.clone(),
            fallback_to_catalog: unknown_key,
        };

        let spawned = session.spawn_count == 0;
        if spawned {
            session.spawn_count = 1;
        }
        session.focus_count += 1;
        session.last_seq = req.req_seq;
        session.last_key = if unknown_key {
            String::new()
        } else {
            req.capability_key.clone()
        };
        session.last_view = effective_view.clone();

        let outcome = if unknown_key {
            "fallback_catalog"
        } else if spawned {
            "launched_and_routed"
        } else {
            "focused_and_routed"
        };

        RouteDecision {
            outcome: outcome.to_string(),
            protocol_used: ACS_ROUTE_PROTOCOL.to_string(),
            target_app: req.target_app.clone(),
            req_seq: req.req_seq,
            effective_key: if unknown_key {
                String::new()
            } else {
                req.capability_key.clone()
            },
            effective_view,
            spawned_window: spawned,
            focused_window: true,
            focus_count_total: session.focus_count,
            spawn_count_total: session.spawn_count,
            business_actions: 0,
            message: if unknown_key {
                format!(
                    "unknown capability key `{}`; fell back to searchable catalog",
                    req.capability_key
                )
            } else {
                format!(
                    "routed `{}` to view `{}` (seq={})",
                    req.capability_key, req.view_tab, req.req_seq
                )
            },
            packet: Some(validated.to_studio_packet()),
        }
    }
}

// ---------------------------------------------------------------------------
// CLI entrypoints on `ui-desktop` (early dispatch, zero GUI / zero side effects)
// ---------------------------------------------------------------------------

#[derive(Deserialize)]
struct RouteReplayInput {
    registered_receivers: Vec<String>,
    #[serde(default)]
    registered_legacy_apps: Vec<String>,
    requests: Vec<RouteRequest>,
}

pub fn run_eval_status_cli(args: &[String]) -> Result<(), String> {
    let catalog_path = crate::ace_host::flag_value(args, "--catalog")
        .ok_or_else(|| "--acs-eval-status requires --catalog <path>".to_string())?;
    let state_path = crate::ace_host::flag_value(args, "--state")
        .ok_or_else(|| "--acs-eval-status requires --state <path>".to_string())?;
    let ctx_path = crate::ace_host::flag_value(args, "--context")
        .ok_or_else(|| "--acs-eval-status requires --context <path>".to_string())?;

    let catalog = load_public_catalog(Path::new(&catalog_path))?;
    let overlay: LocalOverlay = serde_json::from_str(
        &std::fs::read_to_string(&state_path)
            .map_err(|e| format!("failed to read state {state_path}: {e}"))?,
    )
    .map_err(|e| format!("invalid state JSON {state_path}: {e}"))?;
    let ctx: EvalContext = serde_json::from_str(
        &std::fs::read_to_string(&ctx_path)
            .map_err(|e| format!("failed to read context {ctx_path}: {e}"))?,
    )
    .map_err(|e| format!("invalid context JSON {ctx_path}: {e}"))?;

    let report = evaluate_local_capabilities(&catalog, &ctx, &overlay)?;
    let out = serde_json::to_string_pretty(&report).map_err(|e| e.to_string())?;
    println!("{out}");
    Ok(())
}

pub fn run_route_replay_cli(args: &[String]) -> Result<(), String> {
    let catalog_path = crate::ace_host::flag_value(args, "--catalog")
        .ok_or_else(|| "--acs-route-replay requires --catalog <path>".to_string())?;
    let requests_path = crate::ace_host::flag_value(args, "--requests")
        .ok_or_else(|| "--acs-route-replay requires --requests <path>".to_string())?;
    let receiver_bin = crate::ace_host::flag_value(args, "--receiver-bin").map(PathBuf::from);
    let receiver_script = crate::ace_host::flag_value(args, "--receiver-script").map(PathBuf::from);
    let receiver_log = crate::ace_host::flag_value(args, "--receiver-log").map(PathBuf::from);

    let catalog = load_public_catalog(Path::new(&catalog_path))?;
    let input: RouteReplayInput = serde_json::from_str(
        &std::fs::read_to_string(&requests_path)
            .map_err(|e| format!("failed to read requests {requests_path}: {e}"))?,
    )
    .map_err(|e| format!("invalid requests JSON {requests_path}: {e}"))?;

    let mut router = AcsRouter::from_catalog(
        &catalog,
        input.registered_receivers.clone(),
        input.registered_legacy_apps.clone(),
    );

    let mut decisions = Vec::with_capacity(input.requests.len());
    for req in &input.requests {
        let decision = router.dispatch(req);
        // If a real test receiver executable is configured, deliver ONLY validated
        // non-dedup packets via direct Command args + env (NEVER a shell).
        if let (Some(bin), Some(log_path)) = (&receiver_bin, &receiver_log) {
            if matches!(
                decision.outcome.as_str(),
                "launched_and_routed" | "focused_and_routed" | "fallback_catalog" | "legacy_launch"
            ) {
                let mut cmd = std::process::Command::new(bin);
                if let Some(script) = &receiver_script {
                    cmd.arg(script);
                }
                cmd.arg("--log").arg(log_path);
                cmd.env("AUTO_OS_ACS_RECEIVER_OUTCOME", &decision.outcome)
                    .env("AUTO_OS_ACS_RECEIVER_PROTOCOL", &decision.protocol_used)
                    .env("AUTO_OS_ACS_RECEIVER_APP", &decision.target_app)
                    .env(
                        "AUTO_OS_ACS_RECEIVER_FOCUS_COUNT",
                        decision.focus_count_total.to_string(),
                    )
                    .env(
                        "AUTO_OS_ACS_RECEIVER_SPAWN_COUNT",
                        decision.spawn_count_total.to_string(),
                    );
                if let Some(packet) = &decision.packet {
                    let route = ValidatedRoute {
                        protocol: decision.protocol_used.clone(),
                        req_seq: decision.req_seq,
                        target_app: decision.target_app.clone(),
                        capability_key: if decision.effective_key.is_empty() {
                            req.capability_key.clone()
                        } else {
                            decision.effective_key.clone()
                        },
                        view_tab: decision.effective_view.clone(),
                        source: req.source.clone(),
                        fallback_to_catalog: decision.outcome == "fallback_catalog",
                    };
                    apply_route_env(&mut cmd, &route);
                    debug_assert_eq!(route.to_studio_packet(), *packet);
                }
                let status = cmd
                    .status()
                    .map_err(|e| format!("failed to invoke test receiver {}: {e}", bin.display()))?;
                if !status.success() {
                    return Err(format!("test receiver exited with status {status}"));
                }
            }
        }
        decisions.push(decision);
    }

    let out = serde_json::to_string_pretty(&serde_json::json!({
        "schema": "acs.route-replay/1",
        "catalog_version": catalog.release.version,
        "decisions": decisions,
    }))
    .map_err(|e| e.to_string())?;
    println!("{out}");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture_catalog(version: &str) -> PublicCatalog {
        let path = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("..")
            .join("..")
            .join("scripts/tests/fixtures/acs/snapshots")
            .join(version)
            .join("acs-catalog.public.json");
        load_public_catalog(&path).expect("fixture catalog should load and verify")
    }

    #[test]
    fn acs_status_separates_axes_and_isolates_principals() {
        let cat = fixture_catalog("v0.6.0-rc1");
        let mut providers = BTreeMap::new();
        providers.insert(
            "auto-get".to_string(),
            LocalProviderState {
                installed: Some(true),
                installed_version: Some("0.6.0".to_string()),
                instance_state: Some("standby_on_demand".to_string()),
                fault_reason: None,
                process_alive: true,
            },
        );
        providers.insert(
            "auto-man".to_string(),
            LocalProviderState {
                installed: Some(false),
                installed_version: None,
                instance_state: None,
                fault_reason: None,
                process_alive: false,
            },
        );
        providers.insert(
            "auto-notes".to_string(),
            LocalProviderState {
                installed: Some(true),
                installed_version: Some("0.6.0".to_string()),
                instance_state: Some("fault".to_string()),
                fault_reason: Some("daemon socket refused".to_string()),
                process_alive: false,
            },
        );
        let overlay = LocalOverlay {
            snapshot_epoch_s: Some(1_700_000_000),
            max_age_s: 3600,
            providers,
            policies: vec![
                PolicyEntry {
                    account_id: "acct-alpha".into(),
                    app_id: "app-reader".into(),
                    capability_key: "downloads".into(),
                    decision: "allowed".into(),
                    reason: None,
                },
                PolicyEntry {
                    account_id: "acct-alpha".into(),
                    app_id: "app-untrusted".into(),
                    capability_key: "downloads".into(),
                    decision: "denied_for_app".into(),
                    reason: Some("downloads policy denied for app-untrusted".into()),
                },
                PolicyEntry {
                    account_id: "acct-alpha".into(),
                    app_id: "app-reader".into(),
                    capability_key: "notes".into(),
                    decision: "allowed".into(),
                    reason: None,
                },
            ],
            approved_logs: BTreeMap::from([(
                "notes".to_string(),
                vec!["[approved] notes-provider health check returned ECONNREFUSED".to_string()],
            )]),
        };

        let ctx_allowed = EvalContext {
            target_version: "0.6.0-rc1".into(),
            target_os: "linux".into(),
            target_arch: "arm64".into(),
            host: "ace-desktop".into(),
            principal_account: "acct-alpha".into(),
            principal_app: "app-reader".into(),
            now_epoch_s: 1_700_000_120,
            receiver_available: true,
        };
        let r1 = evaluate_local_capabilities(&cat, &ctx_allowed, &overlay).unwrap();
        assert!(r1.side_effects.read_only);
        assert_eq!(r1.side_effects.provider_wakeups, 0);
        assert_eq!(r1.side_effects.auth_prompts, 0);
        assert_eq!(r1.side_effects.user_data_probes, 0);

        let dl = r1.items.iter().find(|i| i.capability_key == "downloads").unwrap();
        assert_eq!(dl.install_state, "installed");
        assert_eq!(dl.policy_state, "allowed");
        assert_eq!(dl.instance_state, "standby_on_demand");
        assert_eq!(dl.settings_bucket, "available");

        let inst = r1.items.iter().find(|i| i.capability_key == "install").unwrap();
        assert_eq!(inst.install_state, "not_installed");
        assert_eq!(inst.instance_state, "not_applicable");
        assert_eq!(inst.settings_bucket, "needs_attention");

        let notes = r1.items.iter().find(|i| i.capability_key == "notes").unwrap();
        assert_eq!(notes.install_state, "installed");
        assert_eq!(notes.policy_state, "allowed");
        assert_eq!(notes.instance_state, "fault");
        assert_eq!(notes.settings_bucket, "needs_attention");
        assert_eq!(notes.approved_logs.len(), 1);

        // Same account, different app (denied) — must NOT infer allowed from process_alive=true
        let mut ctx_denied = ctx_allowed.clone();
        ctx_denied.principal_app = "app-untrusted".into();
        let r2 = evaluate_local_capabilities(&cat, &ctx_denied, &overlay).unwrap();
        let dl2 = r2.items.iter().find(|i| i.capability_key == "downloads").unwrap();
        assert_eq!(dl2.policy_state, "denied_for_app");
        assert_eq!(dl2.settings_bucket, "needs_attention");

        // Different account with no grant -> pending_check (never leaks acct-alpha grant)
        let mut ctx_beta = ctx_allowed.clone();
        ctx_beta.principal_account = "acct-beta".into();
        let r3 = evaluate_local_capabilities(&cat, &ctx_beta, &overlay).unwrap();
        let dl3 = r3.items.iter().find(|i| i.capability_key == "downloads").unwrap();
        assert_eq!(dl3.policy_state, "pending_check");

        // Stale overlay -> freshness=stale, moves available item to needs_attention
        let mut ctx_stale = ctx_allowed.clone();
        ctx_stale.now_epoch_s = 1_700_010_000;
        let r4 = evaluate_local_capabilities(&cat, &ctx_stale, &overlay).unwrap();
        assert_eq!(r4.freshness, "stale");
        let dl4 = r4.items.iter().find(|i| i.capability_key == "downloads").unwrap();
        assert_eq!(dl4.freshness, "stale");
        assert_eq!(dl4.settings_bucket, "needs_attention");
    }

    #[test]
    fn acs_router_dedup_fallback_and_legacy_coexistence() {
        let cat = fixture_catalog("v0.6.0-rc1");
        let mut router = AcsRouter::from_catalog(
            &cat,
            vec!["acs-studio".to_string()],
            vec!["011-calculator".to_string(), "acs-studio".to_string()],
        );

        // 1. First launch
        let d1 = router.dispatch(&RouteRequest {
            protocol: ACS_ROUTE_PROTOCOL.into(),
            req_seq: 1,
            target_app: "acs-studio".into(),
            capability_key: "downloads".into(),
            view_tab: "detail".into(),
            source: "launcher".into(),
        });
        assert_eq!(d1.outcome, "launched_and_routed");
        assert!(d1.spawned_window);
        assert_eq!(d1.focus_count_total, 1);
        assert_eq!(d1.spawn_count_total, 1);
        assert_eq!(d1.packet.as_deref(), Some("1|downloads|detail|launcher"));

        // 2. Duplicate req_seq ignored
        let d_dup = router.dispatch(&RouteRequest {
            protocol: ACS_ROUTE_PROTOCOL.into(),
            req_seq: 1,
            target_app: "acs-studio".into(),
            capability_key: "syslog".into(),
            view_tab: "detail".into(),
            source: "settings".into(),
        });
        assert_eq!(d_dup.outcome, "dedup_ignored");
        assert!(!d_dup.focused_window);
        assert_eq!(d_dup.focus_count_total, 1);
        assert_eq!(d_dup.spawn_count_total, 1);

        // 3. Same-window capability switch
        let d2 = router.dispatch(&RouteRequest {
            protocol: ACS_ROUTE_PROTOCOL.into(),
            req_seq: 2,
            target_app: "acs-studio".into(),
            capability_key: "notes".into(),
            view_tab: "guides".into(),
            source: "settings".into(),
        });
        assert_eq!(d2.outcome, "focused_and_routed");
        assert!(!d2.spawned_window);
        assert_eq!(d2.focus_count_total, 2);
        assert_eq!(d2.spawn_count_total, 1);
        assert_eq!(d2.packet.as_deref(), Some("2|notes|guides|settings"));

        // 4. Unknown key falls back to searchable catalog
        let d3 = router.dispatch(&RouteRequest {
            protocol: ACS_ROUTE_PROTOCOL.into(),
            req_seq: 3,
            target_app: "acs-studio".into(),
            capability_key: "nonexistent-capability-v99".into(),
            view_tab: "detail".into(),
            source: "settings".into(),
        });
        assert_eq!(d3.outcome, "fallback_catalog");
        assert_eq!(d3.effective_view, "gallery");
        assert_eq!(d3.effective_key, "");
        assert_eq!(d3.business_actions, 0);

        // 5. Shell injection attempt rejected cleanly
        let d_bad = router.dispatch(&RouteRequest {
            protocol: ACS_ROUTE_PROTOCOL.into(),
            req_seq: 4,
            target_app: "acs-studio".into(),
            capability_key: "downloads;rm -rf /".into(),
            view_tab: "detail".into(),
            source: "launcher".into(),
        });
        assert_eq!(d_bad.outcome, "rejected_invalid_params");
        assert_eq!(d_bad.business_actions, 0);

        // 6. Missing receiver retains Settings explanation
        let d_missing = router.dispatch(&RouteRequest {
            protocol: ACS_ROUTE_PROTOCOL.into(),
            req_seq: 5,
            target_app: "uninstalled-studio".into(),
            capability_key: "downloads".into(),
            view_tab: "detail".into(),
            source: "settings".into(),
        });
        assert_eq!(d_missing.outcome, "receiver_missing_settings_fallback");
        assert_eq!(d_missing.effective_view, "settings_explanation");

        // 7. Legacy launch/1 works untouched & refuses blind appended fields
        let leg_req = parse_surface_command_line("autoos.launch\t011-calculator").unwrap();
        let d_leg = router.dispatch(&leg_req);
        assert_eq!(d_leg.outcome, "legacy_launch");
        assert_eq!(d_leg.target_app, "011-calculator");
        assert!(parse_surface_command_line("autoos.launch\tacs-studio\tdownloads").is_err());

        // 8. Wire line round-trip for acs.route/1
        let wire_req =
            parse_surface_command_line("acs.route/1\t6\tacs-studio\tsyslog\tdetail\tlauncher")
                .unwrap();
        let d_wire = router.dispatch(&wire_req);
        assert_eq!(d_wire.outcome, "focused_and_routed");
        assert_eq!(d_wire.effective_key, "syslog");
    }
}
