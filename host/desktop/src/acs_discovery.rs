//! PLAN-131 (ACS-02): Multi-dependency service discovery, cold-start
//! single-instance coordination, and strict guardrails (`acs.discovery/1`).
//!
//! Design invariants:
//! - Supports ordered multi-dependency declarations (`daemon_deps` in
//!   `apps.manifest`, each with `daemon` and `required: bool`) while preserving
//!   full backward compatibility with legacy single-dependency apps (`pac.at`
//!   `daemon: "<id>"`).
//! - Guarantees at most ONE active instance per scope `(user, instance_key,
//!   port, data_root)` using an atomic per-port lock file (`port-<p>.lock`),
//!   in-lock live `GET /api/health` double-check, and atomic instance marker
//!   (`port-<p>.instance.json`).
//! - Missing/offline optional dependencies (`required: false`) NEVER break or
//!   block the app's primary launch: stale inherited env keys are stripped and
//!   the dependency is reported as `optional_degraded`.
//! - Required dependency failure refuses launch fail-closed (`Refused`) with
//!   stale inherited env keys stripped and zero credentials injected.
//! - Explicitly rejects wrong interface version (`wrong_interface`), ungranted
//!   or missing principal (`principal_denied` / `credential_unavailable`),
//!   mismatched scope (`instance_scope_mismatch`), unmanaged/PID-mismatched
//!   strict instances (`stale_or_unmanaged_instance`), secret-like literal env
//!   keys/values (`secret_in_public_env`), and cross-dependency env collisions
//!   (`env_key_collision`).
//! - Dead managed processes (`NoListener` with leftover marker) have their
//!   stale marker cleaned inside the lock and are freshly cold-started with
//!   incremented `generation`.
//! - Raw 64-hex credentials NEVER appear in diagnostics, logs, or JSON reports
//!   (only `sha256:<12>` fingerprints).

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fmt;
use std::fs::{File, OpenOptions, TryLockError};
use std::io::{ErrorKind, Read, Write};
use std::net::{IpAddr, Ipv4Addr, SocketAddr, TcpStream};
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const ACS_DISCOVERY_CONTRACT: &str = "acs.discovery/1";
const MAX_HEALTH_BYTES: usize = 8192;
const MAX_CONTROL_FILE_BYTES: u64 = 64 * 1024;
const DEFAULT_READY_TIMEOUT_MS: u64 = 5_000;
static TMP_MARKER_SEQ: AtomicU64 = AtomicU64::new(1);

// ---------------------------------------------------------------------------
// Manifest Schema (`apps.manifest` subset + `daemon_deps`)
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct ManifestFile {
    pub apps: Vec<ManifestApp>,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct ManifestApp {
    pub id: String,
    #[serde(default)]
    pub repo: Option<String>,
    #[serde(default)]
    pub status: Option<String>,
    #[serde(default)]
    pub daemon: Option<ManifestDaemonDef>,
    /// ACS-02 multi-dependency list (backward-compatible optional field).
    #[serde(default)]
    pub daemon_deps: Vec<DaemonDependencySpec>,
}

#[derive(Clone, Debug, PartialEq, Eq, Deserialize, Serialize)]
pub struct DaemonDependencySpec {
    pub daemon: String,
    #[serde(default = "default_required")]
    pub required: bool,
}

fn default_required() -> bool {
    true
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct ManifestDaemonDef {
    pub port: u16,
    #[serde(default)]
    pub bin: Option<String>,
    #[serde(default)]
    pub env_port: Option<String>,
    #[serde(default)]
    pub health_interface: Option<String>,
    #[serde(default)]
    pub ready_timeout_ms: Option<u64>,
    #[serde(default)]
    pub strict_identity: bool,
    #[serde(default)]
    pub instance_key: Option<String>,
    #[serde(default)]
    pub data_root: Option<String>,
    #[serde(default)]
    pub env: BTreeMap<String, String>,
    #[serde(default)]
    pub host: Option<ManifestDaemonHost>,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct ManifestDaemonHost {
    #[serde(default)]
    pub env: BTreeMap<String, String>,
    #[serde(default)]
    pub credential: Option<ManifestCredentialRef>,
    #[serde(default)]
    pub consumer_credentials: Option<BTreeMap<String, ManifestCredentialRef>>,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct ManifestCredentialRef {
    pub env: String,
    #[serde(default)]
    pub path: Option<String>,
    pub principal: String,
    #[serde(default = "default_cred_field")]
    pub field: String,
}

fn default_cred_field() -> String {
    "cred".to_string()
}

// ---------------------------------------------------------------------------
// Errors & Outcomes
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum DiscoveryError {
    NotDeclared { daemon: String },
    InvalidManifest { detail: String },
    SecretInPublicEnv { scope: String, key: String },
    WrongInterface { expected: String, actual: String },
    OccupiedElsewhere { port: u16, detail: String },
    PrincipalDenied { daemon: String, consumer: String },
    CredentialUnavailable { daemon: String, detail: String },
    InstanceScopeMismatch { port: u16, expected_hash: String, actual_hash: String },
    StaleOrUnmanagedInstance { port: u16, detail: String },
    SpawnFailed { daemon: String, detail: String },
    ReadyTimeout { daemon: String, port: u16 },
    EnvKeyCollision { key: String, first_daemon: String, second_daemon: String },
    LockTimeout { port: u16 },
}

impl DiscoveryError {
    pub fn error_code(&self) -> &'static str {
        match self {
            DiscoveryError::NotDeclared { .. } => "not_declared",
            DiscoveryError::InvalidManifest { .. } => "invalid_manifest",
            DiscoveryError::SecretInPublicEnv { .. } => "secret_in_public_env",
            DiscoveryError::WrongInterface { .. } => "wrong_interface",
            DiscoveryError::OccupiedElsewhere { .. } => "occupied_elsewhere",
            DiscoveryError::PrincipalDenied { .. } => "principal_denied",
            DiscoveryError::CredentialUnavailable { .. } => "credential_unavailable",
            DiscoveryError::InstanceScopeMismatch { .. } => "instance_scope_mismatch",
            DiscoveryError::StaleOrUnmanagedInstance { .. } => "stale_or_unmanaged_instance",
            DiscoveryError::SpawnFailed { .. } => "spawn_failed",
            DiscoveryError::ReadyTimeout { .. } => "ready_timeout",
            DiscoveryError::EnvKeyCollision { .. } => "env_key_collision",
            DiscoveryError::LockTimeout { .. } => "lock_timeout",
        }
    }
}

impl fmt::Display for DiscoveryError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {:?}", self.error_code(), self)
    }
}

impl std::error::Error for DiscoveryError {}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ScopeIdentity {
    pub user: String,
    pub instance_key: String,
    pub port: u16,
    pub data_root: String,
    pub scope_hash: String,
}

impl ScopeIdentity {
    pub fn build(user: &str, daemon_id: &str, def: &ManifestDaemonDef) -> Self {
        let key = def
            .instance_key
            .as_deref()
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .unwrap_or(daemon_id)
            .to_string();
        let data_root = def
            .data_root
            .as_deref()
            .map(expand_env_vars)
            .map(|p| normalize_path_str(&p))
            .unwrap_or_else(|| "<none>".to_string());
        let user_norm = user.trim().to_ascii_lowercase();
        let canonical = format!("user={user_norm}|key={key}|port={}|root={data_root}", def.port);
        let scope_hash = sha256_hex(canonical.as_bytes())[..16].to_string();
        Self {
            user: user_norm,
            instance_key: key,
            port: def.port,
            data_root,
            scope_hash,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct InstanceMarker {
    pub scope_hash: String,
    pub instance_key: String,
    pub data_root: String,
    pub port: u16,
    pub pid: u32,
    #[serde(default)]
    pub process_start_time: Option<u64>,
    pub generation: u64,
    pub health_interface: Option<String>,
    pub executable_path: Option<String>,
    pub updated_at_ms: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "state", rename_all = "snake_case")]
pub enum DependencyResolution {
    Ready {
        daemon: String,
        required: bool,
        url: String,
        port: u16,
        pid: Option<u32>,
        generation: u64,
        reused: bool,
        scope_hash: String,
        injected_keys: Vec<String>,
        credential_fingerprint: Option<String>,
    },
    OptionalDegraded {
        daemon: String,
        error_code: String,
        reason: String,
    },
    RequiredFailed {
        daemon: String,
        error_code: String,
        reason: String,
    },
}

/// Resolved launch plan for a desktop app. Raw credentials live strictly in
/// `secret_env` (skipped from JSON serialization and redacted in `Debug` so
/// logs/reports never leak them).
#[derive(Clone, Serialize)]
pub struct AppLaunchPlan {
    pub contract: String,
    pub app_id: String,
    pub launched: bool,
    pub mode: String, // "multi_dep" | "legacy_single_dep" | "no_daemon"
    pub refusal_error_code: Option<String>,
    pub refusal_reason: Option<String>,
    pub dependencies: Vec<DependencyResolution>,
    pub strip_env_keys: Vec<String>,
    pub public_env: BTreeMap<String, String>,
    pub credential_fingerprints: BTreeMap<String, String>,
    #[serde(skip_serializing)]
    pub secret_env: BTreeMap<String, String>,
}

impl fmt::Debug for AppLaunchPlan {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("AppLaunchPlan")
            .field("contract", &self.contract)
            .field("app_id", &self.app_id)
            .field("launched", &self.launched)
            .field("mode", &self.mode)
            .field("refusal_error_code", &self.refusal_error_code)
            .field("refusal_reason", &self.refusal_reason)
            .field("dependencies", &self.dependencies)
            .field("strip_env_keys", &self.strip_env_keys)
            .field("public_env", &self.public_env)
            .field("credential_fingerprints", &self.credential_fingerprints)
            .field("secret_env", &format!("[REDACTED {} keys]", self.secret_env.len()))
            .finish()
    }
}

impl AppLaunchPlan {
    /// Applies the resolved launch plan to a child `Command` in strict order:
    /// 1. Strip all declared dependency env keys (`strip_env_keys`) so stale
    ///    inherited values from degraded/refused dependencies never leak;
    /// 2. Inject `public_env` (only when `launched == true`);
    /// 3. Inject `secret_env` (only when `launched == true`).
    pub fn apply_to_command(&self, cmd: &mut Command) {
        for key in &self.strip_env_keys {
            cmd.env_remove(key);
        }
        if !self.launched {
            return;
        }
        for (k, v) in &self.public_env {
            cmd.env(k, v);
        }
        for (k, v) in &self.secret_env {
            cmd.env(k, v);
        }
    }
}

// ---------------------------------------------------------------------------
// Validation & Helpers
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

fn now_epoch_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

fn normalize_path_str(raw: &str) -> String {
    let s = raw.replace('\\', "/");
    s.trim_end_matches('/').to_string()
}

pub fn expand_env_vars(raw: &str) -> String {
    let mut out = String::with_capacity(raw.len());
    let mut i = 0;
    while i < raw.len() {
        let rest = &raw[i..];
        if rest.starts_with('%') {
            if let Some(end) = rest[1..].find('%') {
                let name = &rest[1..1 + end];
                if !name.is_empty()
                    && name
                        .chars()
                        .all(|c| c.is_ascii_alphanumeric() || c == '_')
                {
                    if let Ok(val) = std::env::var(name) {
                        out.push_str(&val);
                    } else {
                        // Consume entire `%NAME%` token so closing `%` is never
                        // re-parsed as the opening `%` of an adjacent token.
                        out.push_str(&rest[..end + 2]);
                    }
                    i += end + 2;
                    continue;
                }
            }
        }
        if rest.starts_with("${") {
            if let Some(end) = rest[2..].find('}') {
                let name = &rest[2..2 + end];
                if !name.is_empty()
                    && name
                        .chars()
                        .all(|c| c.is_ascii_alphanumeric() || c == '_')
                {
                    if let Ok(val) = std::env::var(name) {
                        out.push_str(&val);
                        i += end + 3;
                        continue;
                    }
                }
            }
        } else if rest.starts_with('$') {
            let after = &rest[1..];
            let end = after
                .find(|c: char| !(c.is_ascii_alphanumeric() || c == '_'))
                .unwrap_or(after.len());
            if end > 0 {
                let name = &after[..end];
                if let Ok(val) = std::env::var(name) {
                    out.push_str(&val);
                    i += 1 + end;
                    continue;
                }
            }
        }
        let ch = rest.chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

pub fn daemon_env_prefix(daemon_id: &str) -> String {
    let mut key = String::with_capacity(daemon_id.len());
    for ch in daemon_id.chars() {
        if ch.is_ascii_alphanumeric() {
            key.push(ch.to_ascii_uppercase());
        } else {
            key.push('_');
        }
    }
    key
}

pub fn daemon_env_key(daemon_id: &str) -> String {
    format!("{}_DAEMON", daemon_env_prefix(daemon_id))
}

pub fn daemon_pid_env_key(daemon_id: &str) -> String {
    format!("{}_PID", daemon_env_key(daemon_id))
}

fn is_valid_env_key(key: &str) -> bool {
    !key.is_empty()
        && key.len() <= 96
        && key
            .chars()
            .all(|c| c.is_ascii_uppercase() || c.is_ascii_digit() || c == '_')
        && !key.starts_with(|c: char| c.is_ascii_digit())
}

fn is_secret_like_key(key: &str) -> bool {
    let lower = key.to_ascii_lowercase();
    ["cred", "token", "secret", "passwd", "password", "apikey", "api_key"]
        .iter()
        .any(|kw| lower.contains(kw))
}

fn is_secret_like_hex(val: &str) -> bool {
    val.len() >= 32
        && val.len() % 2 == 0
        && val.chars().all(|c| c.is_ascii_hexdigit())
}

fn validate_health_interface(iface: &str) -> Result<(), DiscoveryError> {
    if iface.len() > 128 {
        return Err(DiscoveryError::InvalidManifest {
            detail: "health_interface exceeds 128 chars".to_string(),
        });
    }
    let Some((name, ver)) = iface.split_once('/') else {
        return Err(DiscoveryError::InvalidManifest {
            detail: format!("health_interface '{iface}' missing '/<version>'"),
        });
    };
    let name_ok = !name.is_empty()
        && name.chars().next().is_some_and(|c| c.is_ascii_alphanumeric())
        && name
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'));
    let ver_ok = !ver.is_empty() && ver.chars().all(|c| c.is_ascii_digit());
    if !name_ok || !ver_ok {
        return Err(DiscoveryError::InvalidManifest {
            detail: format!("invalid health_interface '{iface}'"),
        });
    }
    Ok(())
}

fn validate_public_env_map(
    scope: &str,
    map: &BTreeMap<String, String>,
) -> Result<(), DiscoveryError> {
    for (k, v) in map {
        if !is_valid_env_key(k) {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!("{scope}.{k}: invalid env key"),
            });
        }
        if v.is_empty() || v.chars().any(|c| c.is_control()) {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!("{scope}.{k}: empty or control chars"),
            });
        }
        if is_secret_like_key(k) || is_secret_like_hex(v) {
            return Err(DiscoveryError::SecretInPublicEnv {
                scope: scope.to_string(),
                key: k.clone(),
            });
        }
    }
    Ok(())
}

pub fn validate_daemon_def(daemon_id: &str, def: &ManifestDaemonDef) -> Result<(), DiscoveryError> {
    if def.port == 0 {
        return Err(DiscoveryError::InvalidManifest {
            detail: format!("daemon '{daemon_id}' port must be non-zero"),
        });
    }
    if let Some(ref iface) = def.health_interface {
        validate_health_interface(iface)?;
    }
    if let Some(ms) = def.ready_timeout_ms {
        if !(200..=60_000).contains(&ms) {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!("daemon '{daemon_id}' ready_timeout_ms out of range 200..=60000"),
            });
        }
    }
    if def.strict_identity {
        if def.health_interface.as_deref().unwrap_or("").is_empty() {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!("daemon '{daemon_id}' strict_identity requires health_interface"),
            });
        }
        if def.bin.as_deref().map(str::trim).unwrap_or("").is_empty() {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!("daemon '{daemon_id}' strict_identity requires non-empty bin"),
            });
        }
    }
    if let Some(ref key) = def.env_port {
        if !is_valid_env_key(key) {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!("daemon '{daemon_id}' invalid env_port '{key}'"),
            });
        }
    }
    if let Some(ref bin) = def.bin {
        if bin.chars().any(|c| c.is_control()) {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!("daemon '{daemon_id}' bin contains control chars"),
            });
        }
    }
    if let Some(ref ikey) = def.instance_key {
        let trimmed = ikey.trim();
        if trimmed.is_empty()
            || trimmed.len() > 96
            || !trimmed
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | ':' | '-'))
        {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!("daemon '{daemon_id}' invalid instance_key '{ikey}'"),
            });
        }
    }
    if let Some(ref root) = def.data_root {
        if root.trim().is_empty() || root.chars().any(|c| c.is_control()) {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!("daemon '{daemon_id}' invalid data_root"),
            });
        }
    }
    let resolved_env_port_key = def
        .env_port
        .clone()
        .unwrap_or_else(|| format!("{}_BACK_PORT", daemon_env_prefix(daemon_id)));
    if def.env.contains_key(&resolved_env_port_key) {
        return Err(DiscoveryError::InvalidManifest {
            detail: format!(
                "daemon '{daemon_id}' daemon.env must not override port key '{resolved_env_port_key}'"
            ),
        });
    }
    validate_public_env_map("daemon.env", &def.env)?;
    let reserved_url_key = daemon_env_key(daemon_id);
    let reserved_pid_key = daemon_pid_env_key(daemon_id);
    if let Some(ref host) = def.host {
        validate_public_env_map("daemon.host.env", &host.env)?;
        if host.env.contains_key(&reserved_url_key) || host.env.contains_key(&reserved_pid_key) {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!(
                    "daemon '{daemon_id}' host.env must not override reserved keys '{reserved_url_key}' / '{reserved_pid_key}'"
                ),
            });
        }
        if host.credential.is_some() && host.consumer_credentials.is_some() {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!(
                    "daemon '{daemon_id}' host.credential and host.consumer_credentials are mutually exclusive"
                ),
            });
        }
        if let Some(ref c) = host.credential {
            validate_cred_ref(daemon_id, c, &host.env)?;
        }
        if let Some(ref map) = host.consumer_credentials {
            if map.is_empty() {
                return Err(DiscoveryError::InvalidManifest {
                    detail: format!("daemon '{daemon_id}' consumer_credentials must be non-empty"),
                });
            }
            for (app_id, c) in map {
                if app_id.trim().is_empty() || app_id.chars().any(|ch| ch.is_control()) {
                    return Err(DiscoveryError::InvalidManifest {
                        detail: format!("daemon '{daemon_id}' invalid consumer app id"),
                    });
                }
                validate_cred_ref(daemon_id, c, &host.env)?;
            }
        }
    }
    Ok(())
}

fn validate_cred_ref(
    daemon_id: &str,
    c: &ManifestCredentialRef,
    host_env: &BTreeMap<String, String>,
) -> Result<(), DiscoveryError> {
    if !is_valid_env_key(&c.env) {
        return Err(DiscoveryError::InvalidManifest {
            detail: format!("daemon '{daemon_id}' invalid credential env key '{}'", c.env),
        });
    }
    if c.env == daemon_env_key(daemon_id) || c.env == daemon_pid_env_key(daemon_id) {
        return Err(DiscoveryError::InvalidManifest {
            detail: format!(
                "daemon '{daemon_id}' credential env '{}' collides with reserved daemon key",
                c.env
            ),
        });
    }
    if host_env.contains_key(&c.env) {
        return Err(DiscoveryError::InvalidManifest {
            detail: format!(
                "daemon '{daemon_id}' credential env '{}' collides with host.env",
                c.env
            ),
        });
    }
    if c.principal.trim().is_empty() || c.field.trim().is_empty() {
        return Err(DiscoveryError::InvalidManifest {
            detail: format!("daemon '{daemon_id}' credential principal/field must be non-empty"),
        });
    }
    if let Some(ref path) = c.path {
        if path.trim().is_empty()
            || path.chars().any(|ch| ch.is_control())
            || Path::new(path)
                .components()
                .any(|comp| matches!(comp, Component::ParentDir))
        {
            return Err(DiscoveryError::InvalidManifest {
                detail: format!("daemon '{daemon_id}' invalid credential policy path"),
            });
        }
    }
    Ok(())
}

// ---------------------------------------------------------------------------
// Live HTTP Health Probe (std TcpStream — zero async runtime re-entrancy)
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum HealthVerdict {
    Ready,
    NoListener,
    WrongInterface { expected: String, actual: String },
    NotReady { detail: String },
    BadBody { detail: String },
}

fn decode_chunked_body(raw: &[u8], max_bytes: usize) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    let mut pos = 0;
    loop {
        let crlf = raw[pos..].windows(2).position(|w| w == b"\r\n")?;
        let size_line = std::str::from_utf8(&raw[pos..pos + crlf]).ok()?;
        let size_hex = size_line.split(';').next()?.trim();
        let chunk_len = usize::from_str_radix(size_hex, 16).ok()?;
        pos += crlf + 2;
        if chunk_len == 0 {
            return Some(out);
        }
        if out.len().saturating_add(chunk_len) > max_bytes {
            return None;
        }
        if pos + chunk_len + 2 > raw.len() {
            return None;
        }
        out.extend_from_slice(&raw[pos..pos + chunk_len]);
        pos += chunk_len;
        if &raw[pos..pos + 2] != b"\r\n" {
            return None;
        }
        pos += 2;
    }
}

pub fn probe_health(
    port: u16,
    expected_interface: Option<&str>,
    timeout: Duration,
) -> HealthVerdict {
    let deadline = Instant::now() + timeout;
    let addr = SocketAddr::new(IpAddr::V4(Ipv4Addr::LOCALHOST), port);
    let mut stream = match TcpStream::connect_timeout(&addr, timeout) {
        Ok(s) => s,
        Err(_) => return HealthVerdict::NoListener,
    };
    let Some(rem_write) = deadline.checked_duration_since(Instant::now()) else {
        return HealthVerdict::NotReady {
            detail: "health_timeout".to_string(),
        };
    };
    let _ = stream.set_write_timeout(Some(rem_write));
    let req = format!(
        "GET /api/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return HealthVerdict::NotReady {
            detail: "health_write_failed".to_string(),
        };
    }

    let mut buf = Vec::new();
    let mut chunk = [0u8; 1024];
    let mut header_end: Option<usize> = None;
    let mut content_length: Option<usize> = None;
    let mut is_chunked = false;

    loop {
        let Some(remaining) = deadline.checked_duration_since(Instant::now()) else {
            break;
        };
        if remaining.is_zero() {
            break;
        }
        let _ = stream.set_read_timeout(Some(remaining));
        match stream.read(&mut chunk) {
            Ok(0) => break,
            Ok(n) => {
                if buf.len() + n > MAX_HEALTH_BYTES * 2 {
                    return HealthVerdict::BadBody {
                        detail: "health_response_too_large".to_string(),
                    };
                }
                buf.extend_from_slice(&chunk[..n]);
                if header_end.is_none() {
                    if let Some(split) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
                        header_end = Some(split);
                        let head_str = String::from_utf8_lossy(&buf[..split]);
                        for line in head_str.lines().skip(1) {
                            if let Some((k, v)) = line.split_once(':') {
                                let k_low = k.trim().to_ascii_lowercase();
                                let v_low = v.trim().to_ascii_lowercase();
                                if k_low == "content-length" {
                                    content_length = v.trim().parse::<usize>().ok();
                                } else if k_low == "transfer-encoding" && v_low.contains("chunked") {
                                    is_chunked = true;
                                }
                            }
                        }
                    }
                }
                if let Some(split) = header_end {
                    let body_slice = &buf[split + 4..];
                    if let Some(cl) = content_length {
                        if body_slice.len() >= cl {
                            break;
                        }
                    } else if is_chunked
                        && decode_chunked_body(body_slice, MAX_HEALTH_BYTES).is_some()
                    {
                        break;
                    }
                }
            }
            Err(ref e) if e.kind() == ErrorKind::Interrupted => continue,
            Err(_) => break,
        }
    }
    let Some(split) = header_end.or_else(|| buf.windows(4).position(|w| w == b"\r\n\r\n")) else {
        return HealthVerdict::BadBody {
            detail: "malformed_http_response".to_string(),
        };
    };
    let head = String::from_utf8_lossy(&buf[..split]);
    let status_code = head
        .lines()
        .next()
        .and_then(|l| l.split_whitespace().nth(1))
        .and_then(|s| s.parse::<u16>().ok())
        .unwrap_or(0);
    if !(200..300).contains(&status_code) {
        return HealthVerdict::NotReady {
            detail: format!("http_status_{status_code}"),
        };
    }
    let raw_body = &buf[split + 4..];
    let decoded_body: Vec<u8> = if is_chunked {
        match decode_chunked_body(raw_body, MAX_HEALTH_BYTES) {
            Some(b) => b,
            None => {
                return HealthVerdict::BadBody {
                    detail: "invalid_chunked_health_body".to_string(),
                };
            }
        }
    } else if let Some(cl) = content_length {
        if cl > MAX_HEALTH_BYTES || raw_body.len() < cl {
            return HealthVerdict::BadBody {
                detail: "health_body_length_mismatch".to_string(),
            };
        }
        raw_body[..cl].to_vec()
    } else {
        if raw_body.len() > MAX_HEALTH_BYTES {
            return HealthVerdict::BadBody {
                detail: "health_body_too_large".to_string(),
            };
        }
        raw_body.to_vec()
    };

    let Some(want_iface) = expected_interface else {
        return HealthVerdict::Ready;
    };
    let mut val: serde_json::Value = match serde_json::from_slice(&decoded_body) {
        Ok(v) => v,
        Err(_) => {
            return HealthVerdict::BadBody {
                detail: "invalid_health_json".to_string(),
            }
        }
    };
    // Allow up to 2 layers of JSON string envelope (Notes double-encoded convention)
    for _ in 0..2 {
        if let Some(s) = val.as_str() {
            if let Ok(inner) = serde_json::from_str::<serde_json::Value>(s) {
                val = inner;
                continue;
            }
        }
        break;
    }
    let Some(obj) = val.as_object() else {
        return HealthVerdict::BadBody {
            detail: "health_json_not_object".to_string(),
        };
    };
    match obj.get("status").and_then(|v| v.as_str()) {
        Some("ok") => {}
        Some(other) => {
            return HealthVerdict::NotReady {
                detail: format!("health_status_{other}"),
            };
        }
        None => {
            return HealthVerdict::NotReady {
                detail: "health_status_missing_or_non_string".to_string(),
            };
        }
    }
    let actual = obj
        .get("interface")
        .and_then(|v| v.as_str())
        .unwrap_or("<missing>");
    if actual != want_iface {
        return HealthVerdict::WrongInterface {
            expected: want_iface.to_string(),
            actual: actual.to_string(),
        };
    }
    HealthVerdict::Ready
}

// ---------------------------------------------------------------------------
// Safe Bounded File Reads, Policy Credential Lookup & Process Identity
// ---------------------------------------------------------------------------

fn validate_safe_scope_dir(scope_dir: &Path) -> Result<(), DiscoveryError> {
    if scope_dir
        .components()
        .any(|c| matches!(c, Component::ParentDir))
    {
        return Err(DiscoveryError::InvalidManifest {
            detail: "scope_dir must not contain '..'".to_string(),
        });
    }
    if let Ok(meta) = std::fs::symlink_metadata(scope_dir) {
        if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
            return Err(DiscoveryError::InvalidManifest {
                detail: "scope_dir must be a regular directory (not a symlink)".to_string(),
            });
        }
    }
    Ok(())
}

fn read_regular_file_bounded(path: &Path, max_bytes: u64) -> Result<Vec<u8>, String> {
    let meta = std::fs::symlink_metadata(path).map_err(|_| "file_unreadable".to_string())?;
    if !meta.file_type().is_file() {
        return Err("file_not_regular_or_symlink".to_string());
    }
    if meta.len() > max_bytes {
        return Err("file_exceeds_size_limit".to_string());
    }
    let f = File::open(path).map_err(|_| "file_unreadable".to_string())?;
    let mut out = Vec::with_capacity(meta.len().min(max_bytes) as usize);
    f.take(max_bytes + 1)
        .read_to_end(&mut out)
        .map_err(|_| "file_read_failed".to_string())?;
    if out.len() as u64 > max_bytes {
        return Err("file_exceeds_size_limit".to_string());
    }
    Ok(out)
}

fn read_policy_credential(
    daemon_id: &str,
    cred_ref: &ManifestCredentialRef,
    base_dir: &Path,
) -> Result<String, DiscoveryError> {
    let policy_path = match &cred_ref.path {
        Some(raw) => {
            let expanded = PathBuf::from(expand_env_vars(raw));
            if expanded
                .components()
                .any(|c| matches!(c, Component::ParentDir))
            {
                return Err(DiscoveryError::CredentialUnavailable {
                    daemon: daemon_id.to_string(),
                    detail: "policy_path_parent_traversal".to_string(),
                });
            }
            expanded
        }
        None => base_dir.join("fp-policy.json"),
    };
    let raw_bytes = read_regular_file_bounded(&policy_path, MAX_CONTROL_FILE_BYTES).map_err(
        |detail| DiscoveryError::CredentialUnavailable {
            daemon: daemon_id.to_string(),
            detail: format!("policy_{detail}"),
        },
    )?;
    if raw_bytes.starts_with(&[0xEF, 0xBB, 0xBF]) {
        return Err(DiscoveryError::CredentialUnavailable {
            daemon: daemon_id.to_string(),
            detail: "policy_file_has_utf8_bom".to_string(),
        });
    }
    let doc: serde_json::Value =
        serde_json::from_slice(&raw_bytes).map_err(|_| DiscoveryError::CredentialUnavailable {
            daemon: daemon_id.to_string(),
            detail: "policy_file_invalid_json".to_string(),
        })?;
    let entries = doc
        .get("entries")
        .and_then(|v| v.as_array())
        .ok_or_else(|| DiscoveryError::CredentialUnavailable {
            daemon: daemon_id.to_string(),
            detail: "policy_missing_entries".to_string(),
        })?;
    let mut matched: Option<String> = None;
    for entry in entries {
        if entry.get("principal").and_then(|v| v.as_str()) == Some(cred_ref.principal.as_str()) {
            if matched.is_some() {
                return Err(DiscoveryError::CredentialUnavailable {
                    daemon: daemon_id.to_string(),
                    detail: format!("duplicate_principal_in_policy:{}", cred_ref.principal),
                });
            }
            let val = entry
                .get(&cred_ref.field)
                .and_then(|v| v.as_str())
                .ok_or_else(|| DiscoveryError::CredentialUnavailable {
                    daemon: daemon_id.to_string(),
                    detail: "policy_entry_missing_cred_field".to_string(),
                })?;
            if val.len() != 64 || !val.chars().all(|c| c.is_ascii_hexdigit()) {
                return Err(DiscoveryError::CredentialUnavailable {
                    daemon: daemon_id.to_string(),
                    detail: "policy_cred_not_64_hex".to_string(),
                });
            }
            matched = Some(val.to_string());
        }
    }
    matched.ok_or_else(|| DiscoveryError::CredentialUnavailable {
        daemon: daemon_id.to_string(),
        detail: format!("principal_missing_in_policy:{}", cred_ref.principal),
    })
}

/// Returns Linux `/proc/<pid>/stat` process start time (field 22) if the PID
/// is alive and NOT a zombie/dead (`Z`/`X`/`x`). Returns `None` if dead,
/// zombie, or on non-Linux hosts.
fn linux_process_start_time(pid: u32) -> Option<u64> {
    if pid == 0 {
        return None;
    }
    #[cfg(target_os = "linux")]
    {
        let stat_path = format!("/proc/{pid}/stat");
        let stat = std::fs::read_to_string(&stat_path).ok()?;
        let rparen = stat.rfind(')')?;
        let mut fields = stat[rparen + 1..].split_whitespace();
        // Field 3 (index 0 after ')') is process state
        let state = fields.next()?.chars().next()?;
        if matches!(state, 'Z' | 'X' | 'x') {
            return None;
        }
        // Field 22 is index 19 after ')' -> 18 more skips after state
        fields.nth(18)?.parse::<u64>().ok()
    }
    #[cfg(not(target_os = "linux"))]
    {
        let _ = pid;
        None
    }
}

fn verify_marker_process_alive(marker: &InstanceMarker, strict_identity: bool) -> Result<(), String> {
    if marker.pid == 0 {
        return Err("marker pid is 0".to_string());
    }
    #[cfg(target_os = "linux")]
    {
        let Some(live_start) = linux_process_start_time(marker.pid) else {
            return Err(format!(
                "marker pid {} is not alive while port {} is occupied",
                marker.pid, marker.port
            ));
        };
        match marker.process_start_time {
            Some(recorded) if recorded != live_start => {
                return Err(format!(
                    "marker pid {} start_time mismatch (PID reused)",
                    marker.pid
                ));
            }
            None if strict_identity => {
                return Err("strict_identity marker missing process_start_time".to_string());
            }
            _ => Ok(()),
        }
    }
    #[cfg(not(target_os = "linux"))]
    {
        if strict_identity {
            return Err("strict_identity process liveness verification requires OS PID probe".to_string());
        }
        Ok(())
    }
}

// ---------------------------------------------------------------------------
// Per-Port Exclusive OS Advisory Lock Guard & Atomic Instance Marker
// ---------------------------------------------------------------------------

struct PortLockGuard {
    _file: File,
}

impl PortLockGuard {
    fn acquire(scope_dir: &Path, port: u16, wait_budget: Duration) -> Result<Self, DiscoveryError> {
        validate_safe_scope_dir(scope_dir).map_err(|_| DiscoveryError::LockTimeout { port })?;
        std::fs::create_dir_all(scope_dir).map_err(|_| DiscoveryError::LockTimeout { port })?;
        let path = scope_dir.join(format!("port-{port}.lock"));
        if let Ok(meta) = std::fs::symlink_metadata(&path) {
            if !meta.file_type().is_file() {
                return Err(DiscoveryError::LockTimeout { port });
            }
        }
        let mut file = OpenOptions::new()
            .read(true)
            .write(true)
            .create(true)
            .open(&path)
            .map_err(|_| DiscoveryError::LockTimeout { port })?;
        // Post-open symlink check
        if let Ok(meta) = std::fs::symlink_metadata(&path) {
            if !meta.file_type().is_file() {
                return Err(DiscoveryError::LockTimeout { port });
            }
        }
        let deadline = Instant::now() + wait_budget;
        loop {
            match file.try_lock() {
                Ok(()) => {
                    let _ = file.set_len(0);
                    let _ = writeln!(file, "pid={} ts={}", std::process::id(), now_epoch_ms());
                    return Ok(Self { _file: file });
                }
                Err(TryLockError::WouldBlock) => {
                    if Instant::now() >= deadline {
                        return Err(DiscoveryError::LockTimeout { port });
                    }
                    std::thread::sleep(Duration::from_millis(15));
                }
                Err(TryLockError::Error(_)) => return Err(DiscoveryError::LockTimeout { port }),
            }
        }
    }
}

fn marker_path(scope_dir: &Path, port: u16) -> PathBuf {
    scope_dir.join(format!("port-{port}.instance.json"))
}

fn read_marker(scope_dir: &Path, port: u16) -> Option<InstanceMarker> {
    let bytes = read_regular_file_bounded(&marker_path(scope_dir, port), MAX_CONTROL_FILE_BYTES).ok()?;
    serde_json::from_slice(&bytes).ok()
}

fn write_marker_atomic(scope_dir: &Path, marker: &InstanceMarker) -> Result<(), String> {
    validate_safe_scope_dir(scope_dir).map_err(|e| e.to_string())?;
    std::fs::create_dir_all(scope_dir).map_err(|e| format!("mkdir scope_dir: {e}"))?;
    let final_path = marker_path(scope_dir, marker.port);
    if let Ok(meta) = std::fs::symlink_metadata(&final_path) {
        if meta.file_type().is_symlink() || !meta.file_type().is_file() {
            return Err("marker target is a symlink or non-regular file".to_string());
        }
    }
    let seq = TMP_MARKER_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp_path = scope_dir.join(format!(
        ".port-{}.{}.{}.{}.tmp",
        marker.port,
        std::process::id(),
        now_epoch_ms(),
        seq
    ));
    let payload = serde_json::to_string_pretty(marker).map_err(|e| e.to_string())?;
    let mut tmp_file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp_path)
        .map_err(|e| format!("create tmp marker: {e}"))?;
    if let Err(e) = tmp_file.write_all(payload.as_bytes()) {
        drop(tmp_file);
        let _ = std::fs::remove_file(&tmp_path);
        return Err(format!("write tmp marker: {e}"));
    }
    drop(tmp_file);
    if let Err(e) = std::fs::rename(&tmp_path, &final_path) {
        let _ = std::fs::remove_file(&tmp_path);
        return Err(format!("rename marker: {e}"));
    }
    Ok(())
}

// ---------------------------------------------------------------------------
// Multi-Dependency Discovery & Cold-Start Coordinator (`acs.discovery/1`)
// ---------------------------------------------------------------------------

pub struct DiscoveryCoordinator {
    os_root: PathBuf,
    scope_dir: PathBuf,
    user: String,
    manifest: ManifestFile,
}

impl DiscoveryCoordinator {
    pub fn from_manifest_path(
        manifest_path: &Path,
        scope_dir: PathBuf,
        user: impl Into<String>,
    ) -> Result<Self, DiscoveryError> {
        validate_safe_scope_dir(&scope_dir)?;
        let raw =
            std::fs::read_to_string(manifest_path).map_err(|e| DiscoveryError::InvalidManifest {
                detail: format!("failed to read manifest: {e}"),
            })?;
        let manifest: ManifestFile =
            serde_json::from_str(&raw).map_err(|e| DiscoveryError::InvalidManifest {
                detail: format!("failed to parse manifest JSON: {e}"),
            })?;
        let os_root = manifest_path
            .parent()
            .unwrap_or_else(|| Path::new("."))
            .to_path_buf();
        Ok(Self {
            os_root,
            scope_dir,
            user: user.into(),
            manifest,
        })
    }

    fn find_app(&self, id: &str) -> Option<&ManifestApp> {
        self.manifest.apps.iter().find(|a| a.id == id)
    }

    fn collect_strip_keys(daemon_id: &str, def: &ManifestDaemonDef, out: &mut BTreeSet<String>) {
        out.insert(daemon_env_key(daemon_id));
        out.insert(daemon_pid_env_key(daemon_id));
        if let Some(ref host) = def.host {
            for k in host.env.keys() {
                out.insert(k.clone());
            }
            if let Some(ref c) = host.credential {
                out.insert(c.env.clone());
            }
            if let Some(ref map) = host.consumer_credentials {
                for c in map.values() {
                    out.insert(c.env.clone());
                }
            }
        }
    }

    fn resolve_daemon_bin(&self, app: &ManifestApp, def: &ManifestDaemonDef) -> Option<PathBuf> {
        let bin_raw = def.bin.as_deref()?.trim();
        if bin_raw.is_empty() {
            return None;
        }
        let bin_path = PathBuf::from(expand_env_vars(bin_raw));
        let candidate = if bin_path.is_absolute() {
            bin_path
        } else {
            let repo_base = match app.repo.as_deref() {
                Some(r) => self.os_root.join(r),
                None => self.os_root.clone(),
            };
            repo_base.join(bin_path)
        };
        #[cfg(windows)]
        if !candidate.is_file() && candidate.extension().is_none() {
            let with_exe = candidate.with_extension("exe");
            if with_exe.is_file() {
                return Some(with_exe);
            }
        }
        Some(candidate)
    }

    /// Cold-starts or reuses a single declared daemon with strict scope,
    /// version, principal, and single-instance guarantees.
    fn ensure_single_dependency(
        &self,
        consumer_app_id: &str,
        dep: &DaemonDependencySpec,
    ) -> Result<(DependencyResolution, BTreeMap<String, String>, BTreeMap<String, String>), DiscoveryError> {
        let provider_app = self
            .find_app(&dep.daemon)
            .ok_or_else(|| DiscoveryError::NotDeclared {
                daemon: dep.daemon.clone(),
            })?;
        let def = provider_app
            .daemon
            .as_ref()
            .ok_or_else(|| DiscoveryError::NotDeclared {
                daemon: dep.daemon.clone(),
            })?;
        validate_daemon_def(&dep.daemon, def)?;

        // 1. Pre-check consumer principal authorization BEFORE spawning or probing!
        let selected_cred_ref: Option<&ManifestCredentialRef> = if let Some(ref host) = def.host {
            if let Some(ref map) = host.consumer_credentials {
                match map.get(consumer_app_id) {
                    Some(c) => Some(c),
                    None => {
                        return Err(DiscoveryError::PrincipalDenied {
                            daemon: dep.daemon.clone(),
                            consumer: consumer_app_id.to_string(),
                        });
                    }
                }
            } else {
                host.credential.as_ref()
            }
        } else {
            None
        };

        // Resolve credential before touching daemon so unauthorized/missing policy fails fast
        let repo_base = provider_app
            .repo
            .as_deref()
            .map(|r| self.os_root.join(r))
            .unwrap_or_else(|| self.os_root.clone());
        let resolved_cred = match selected_cred_ref {
            Some(cref) => Some((
                cref.env.clone(),
                read_policy_credential(&dep.daemon, cref, &repo_base)?,
            )),
            None => None,
        };

        let scope = ScopeIdentity::build(&self.user, &dep.daemon, def);
        let ready_budget = Duration::from_millis(def.ready_timeout_ms.unwrap_or(DEFAULT_READY_TIMEOUT_MS));

        // 2. Acquire exclusive per-port lock for single-active-instance coordination
        let _lock = PortLockGuard::acquire(&self.scope_dir, def.port, ready_budget)?;

        let expected_iface = def.health_interface.as_deref();
        let initial_verdict = probe_health(def.port, expected_iface, Duration::from_millis(500));

        let (pid, generation, reused) = match initial_verdict {
            HealthVerdict::Ready => {
                // Verify live instance belongs to THIS scope and is not an unmanaged/stale alien!
                match read_marker(&self.scope_dir, def.port) {
                    Some(marker) => {
                        if marker.port != def.port {
                            return Err(DiscoveryError::StaleOrUnmanagedInstance {
                                port: def.port,
                                detail: format!(
                                    "marker port {} mismatches manifest port {}",
                                    marker.port, def.port
                                ),
                            });
                        }
                        if marker.scope_hash != scope.scope_hash {
                            return Err(DiscoveryError::InstanceScopeMismatch {
                                port: def.port,
                                expected_hash: scope.scope_hash,
                                actual_hash: marker.scope_hash,
                            });
                        }
                        if let Err(detail) = verify_marker_process_alive(&marker, def.strict_identity) {
                            return Err(DiscoveryError::StaleOrUnmanagedInstance {
                                port: def.port,
                                detail,
                            });
                        }
                        if def.strict_identity {
                            if marker.health_interface != def.health_interface {
                                return Err(DiscoveryError::StaleOrUnmanagedInstance {
                                    port: def.port,
                                    detail: "marker health_interface mismatches manifest"
                                        .to_string(),
                                });
                            }
                            let Some(expected_bin) = self.resolve_daemon_bin(provider_app, def) else {
                                return Err(DiscoveryError::StaleOrUnmanagedInstance {
                                    port: def.port,
                                    detail: "strict_identity requires manifest bin".to_string(),
                                });
                            };
                            let want_norm = normalize_path_str(&expected_bin.to_string_lossy());
                            let got_norm = marker
                                .executable_path
                                .as_deref()
                                .map(str::trim)
                                .map(normalize_path_str)
                                .unwrap_or_default();
                            if got_norm.is_empty() || got_norm != want_norm {
                                return Err(DiscoveryError::StaleOrUnmanagedInstance {
                                    port: def.port,
                                    detail: "marker executable_path missing or mismatches manifest bin"
                                        .to_string(),
                                });
                            }
                        }
                        (Some(marker.pid), marker.generation, true)
                    }
                    None => {
                        if def.strict_identity {
                            return Err(DiscoveryError::StaleOrUnmanagedInstance {
                                port: def.port,
                                detail: "strict_identity requires valid managed instance marker"
                                    .to_string(),
                            });
                        }
                        // Non-strict legacy external listener with matching health interface
                        (None, 0, true)
                    }
                }
            }
            HealthVerdict::WrongInterface { expected, actual } => {
                return Err(DiscoveryError::WrongInterface { expected, actual });
            }
            HealthVerdict::NotReady { detail } | HealthVerdict::BadBody { detail } => {
                return Err(DiscoveryError::OccupiedElsewhere {
                    port: def.port,
                    detail,
                });
            }
            HealthVerdict::NoListener => {
                // Reclaim any leftover stale marker and increment generation
                let prev_gen = read_marker(&self.scope_dir, def.port)
                    .map(|m| m.generation)
                    .unwrap_or(0);
                let _ = std::fs::remove_file(marker_path(&self.scope_dir, def.port));

                let bin = self.resolve_daemon_bin(provider_app, def).ok_or_else(|| {
                    DiscoveryError::SpawnFailed {
                        daemon: dep.daemon.clone(),
                        detail: "daemon bin not declared (probe-only)".to_string(),
                    }
                })?;
                if !bin.is_file() {
                    return Err(DiscoveryError::SpawnFailed {
                        daemon: dep.daemon.clone(),
                        detail: "daemon binary not found on disk".to_string(),
                    });
                }

                let env_port_key = def
                    .env_port
                    .clone()
                    .unwrap_or_else(|| format!("{}_BACK_PORT", daemon_env_prefix(&dep.daemon)));
                let mut cmd = Command::new(&bin);
                for (k, v) in &def.env {
                    cmd.env(k, expand_env_vars(v));
                }
                // Authoritative port env set after def.env
                cmd.env(&env_port_key, def.port.to_string());
                cmd.stdin(Stdio::null())
                    .stdout(Stdio::null())
                    .stderr(Stdio::null());

                let mut child = cmd.spawn().map_err(|e| DiscoveryError::SpawnFailed {
                    daemon: dep.daemon.clone(),
                    detail: format!("spawn failed: {e}"),
                })?;
                let child_pid = child.id();

                let deadline = Instant::now() + ready_budget;
                let mut ready = false;
                while Instant::now() < deadline {
                    if let Ok(Some(exit_status)) = child.try_wait() {
                        return Err(DiscoveryError::SpawnFailed {
                            daemon: dep.daemon.clone(),
                            detail: format!("daemon exited prematurely with {exit_status}"),
                        });
                    }
                    match probe_health(def.port, expected_iface, Duration::from_millis(250)) {
                        HealthVerdict::Ready => {
                            ready = true;
                            break;
                        }
                        HealthVerdict::WrongInterface { expected, actual } => {
                            let _ = child.kill();
                            let _ = child.wait();
                            return Err(DiscoveryError::WrongInterface { expected, actual });
                        }
                        _ => std::thread::sleep(Duration::from_millis(40)),
                    }
                }
                if !ready {
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err(DiscoveryError::ReadyTimeout {
                        daemon: dep.daemon.clone(),
                        port: def.port,
                    });
                }

                let next_gen = prev_gen + 1;
                let marker = InstanceMarker {
                    scope_hash: scope.scope_hash.clone(),
                    instance_key: scope.instance_key.clone(),
                    data_root: scope.data_root.clone(),
                    port: def.port,
                    pid: child_pid,
                    process_start_time: linux_process_start_time(child_pid),
                    generation: next_gen,
                    health_interface: def.health_interface.clone(),
                    executable_path: Some(bin.to_string_lossy().to_string()),
                    updated_at_ms: now_epoch_ms(),
                };
                if let Err(detail) = write_marker_atomic(&self.scope_dir, &marker) {
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err(DiscoveryError::SpawnFailed {
                        daemon: dep.daemon.clone(),
                        detail,
                    });
                }
                // Reap daemon asynchronously in long-lived host processes so exited daemons
                // never linger as zombies; short-lived CLI processes exit immediately and
                // reparent the daemon cleanly.
                let _ = std::thread::Builder::new()
                    .name(format!("acs-reap-{}", dep.daemon))
                    .spawn(move || {
                        let _ = child.wait();
                    });
                (Some(child_pid), next_gen, false)
            }
        };

        // 3. Assemble host public & secret env maps for this dependency
        let url = format!("http://127.0.0.1:{}", def.port);
        let mut pub_env = BTreeMap::new();
        let mut sec_env = BTreeMap::new();
        pub_env.insert(daemon_env_key(&dep.daemon), url.clone());
        if let Some(p) = pid {
            pub_env.insert(daemon_pid_env_key(&dep.daemon), p.to_string());
        }
        if let Some(ref host) = def.host {
            for (k, v) in &host.env {
                pub_env.insert(k.clone(), expand_env_vars(v));
            }
        }
        let mut cred_fp = None;
        if let Some((ckey, cval)) = resolved_cred {
            cred_fp = Some(format!("sha256:{}", &sha256_hex(cval.as_bytes())[..12]));
            sec_env.insert(ckey, cval);
        }

        let mut injected_keys: Vec<String> = pub_env
            .keys()
            .chain(sec_env.keys())
            .cloned()
            .collect();
        injected_keys.sort();

        let resolution = DependencyResolution::Ready {
            daemon: dep.daemon.clone(),
            required: dep.required,
            url,
            port: def.port,
            pid,
            generation,
            reused,
            scope_hash: scope.scope_hash,
            injected_keys,
            credential_fingerprint: cred_fp,
        };
        Ok((resolution, pub_env, sec_env))
    }

    /// Resolves all declared service dependencies for `app_id`, cold-starting
    /// shared providers on demand with per-scope single-instance guarantees.
    ///
    /// If `apps.manifest` declares `daemon_deps` for `app_id`, uses that list
    /// (`mode = "multi_dep"`). Otherwise falls back to legacy single-dependency
    /// `legacy_pac_daemon` (or own `daemon`), preserving existing apps 100%.
    pub fn resolve_app_launch(
        &self,
        app_id: &str,
        legacy_pac_daemon: Option<&str>,
    ) -> AppLaunchPlan {
        let app = self.find_app(app_id);
        if app.is_none()
            && legacy_pac_daemon
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .is_none()
        {
            return AppLaunchPlan {
                contract: ACS_DISCOVERY_CONTRACT.to_string(),
                app_id: app_id.to_string(),
                launched: false,
                mode: "no_daemon".to_string(),
                refusal_error_code: Some("not_declared".to_string()),
                refusal_reason: Some(format!("app '{app_id}' is not declared in apps.manifest")),
                dependencies: Vec::new(),
                strip_env_keys: Vec::new(),
                public_env: BTreeMap::new(),
                credential_fingerprints: BTreeMap::new(),
                secret_env: BTreeMap::new(),
            };
        }
        let (mode, deps): (&str, Vec<DaemonDependencySpec>) = match app {
            Some(a) if !a.daemon_deps.is_empty() => ("multi_dep", a.daemon_deps.clone()),
            _ => {
                if let Some(legacy) = legacy_pac_daemon.map(str::trim).filter(|s| !s.is_empty()) {
                    (
                        "legacy_single_dep",
                        vec![DaemonDependencySpec {
                            daemon: legacy.to_string(),
                            required: true,
                        }],
                    )
                } else if app.is_some_and(|a| a.daemon.is_some()) {
                    (
                        "legacy_single_dep",
                        vec![DaemonDependencySpec {
                            daemon: app_id.to_string(),
                            required: true,
                        }],
                    )
                } else {
                    ("no_daemon", Vec::new())
                }
            }
        };

        // Validate no duplicate daemon entries in daemon_deps
        let mut seen_daemons = BTreeSet::new();
        for d in &deps {
            if !seen_daemons.insert(d.daemon.clone()) {
                return AppLaunchPlan {
                    contract: ACS_DISCOVERY_CONTRACT.to_string(),
                    app_id: app_id.to_string(),
                    launched: false,
                    mode: mode.to_string(),
                    refusal_error_code: Some("invalid_manifest".to_string()),
                    refusal_reason: Some(format!(
                        "duplicate daemon dependency '{}' in '{}'",
                        d.daemon, app_id
                    )),
                    dependencies: Vec::new(),
                    strip_env_keys: Vec::new(),
                    public_env: BTreeMap::new(),
                    credential_fingerprints: BTreeMap::new(),
                    secret_env: BTreeMap::new(),
                };
            }
        }

        // Always collect strip keys for ALL declared dependencies up front
        let mut strip_keys = BTreeSet::new();
        for d in &deps {
            if let Some(p_app) = self.find_app(&d.daemon) {
                if let Some(ref def) = p_app.daemon {
                    Self::collect_strip_keys(&d.daemon, def, &mut strip_keys);
                }
            }
        }

        // Static pre-flight before spawning ANY daemon:
        // 1. Check cross-dependency env-key collisions across all declared deps
        //    (even if an optional dep is later offline);
        // 2. Check static declaration / manifest / principal authorization for
        //    required dependencies so a later required refusal never spawns an
        //    earlier daemon unnecessarily.
        let mut static_key_owners: BTreeMap<String, String> = BTreeMap::new();
        for d in &deps {
            let Some(p_app) = self.find_app(&d.daemon) else {
                if d.required {
                    let err = DiscoveryError::NotDeclared {
                        daemon: d.daemon.clone(),
                    };
                    return AppLaunchPlan {
                        contract: ACS_DISCOVERY_CONTRACT.to_string(),
                        app_id: app_id.to_string(),
                        launched: false,
                        mode: mode.to_string(),
                        refusal_error_code: Some(err.error_code().to_string()),
                        refusal_reason: Some(err.to_string()),
                        dependencies: vec![DependencyResolution::RequiredFailed {
                            daemon: d.daemon.clone(),
                            error_code: err.error_code().to_string(),
                            reason: err.to_string(),
                        }],
                        strip_env_keys: strip_keys.into_iter().collect(),
                        public_env: BTreeMap::new(),
                        credential_fingerprints: BTreeMap::new(),
                        secret_env: BTreeMap::new(),
                    };
                }
                continue;
            };
            let Some(ref def) = p_app.daemon else {
                if d.required {
                    let err = DiscoveryError::NotDeclared {
                        daemon: d.daemon.clone(),
                    };
                    return AppLaunchPlan {
                        contract: ACS_DISCOVERY_CONTRACT.to_string(),
                        app_id: app_id.to_string(),
                        launched: false,
                        mode: mode.to_string(),
                        refusal_error_code: Some(err.error_code().to_string()),
                        refusal_reason: Some(err.to_string()),
                        dependencies: vec![DependencyResolution::RequiredFailed {
                            daemon: d.daemon.clone(),
                            error_code: err.error_code().to_string(),
                            reason: err.to_string(),
                        }],
                        strip_env_keys: strip_keys.into_iter().collect(),
                        public_env: BTreeMap::new(),
                        credential_fingerprints: BTreeMap::new(),
                        secret_env: BTreeMap::new(),
                    };
                }
                continue;
            };
            if let Err(err) = validate_daemon_def(&d.daemon, def) {
                if d.required {
                    return AppLaunchPlan {
                        contract: ACS_DISCOVERY_CONTRACT.to_string(),
                        app_id: app_id.to_string(),
                        launched: false,
                        mode: mode.to_string(),
                        refusal_error_code: Some(err.error_code().to_string()),
                        refusal_reason: Some(err.to_string()),
                        dependencies: vec![DependencyResolution::RequiredFailed {
                            daemon: d.daemon.clone(),
                            error_code: err.error_code().to_string(),
                            reason: err.to_string(),
                        }],
                        strip_env_keys: strip_keys.into_iter().collect(),
                        public_env: BTreeMap::new(),
                        credential_fingerprints: BTreeMap::new(),
                        secret_env: BTreeMap::new(),
                    };
                }
                continue;
            }
            let mut dep_keys = vec![daemon_env_key(&d.daemon), daemon_pid_env_key(&d.daemon)];
            if let Some(ref host) = def.host {
                dep_keys.extend(host.env.keys().cloned());
                if let Some(ref map) = host.consumer_credentials {
                    match map.get(app_id) {
                        Some(cref) => dep_keys.push(cref.env.clone()),
                        None if d.required => {
                            let err = DiscoveryError::PrincipalDenied {
                                daemon: d.daemon.clone(),
                                consumer: app_id.to_string(),
                            };
                            return AppLaunchPlan {
                                contract: ACS_DISCOVERY_CONTRACT.to_string(),
                                app_id: app_id.to_string(),
                                launched: false,
                                mode: mode.to_string(),
                                refusal_error_code: Some(err.error_code().to_string()),
                                refusal_reason: Some(err.to_string()),
                                dependencies: vec![DependencyResolution::RequiredFailed {
                                    daemon: d.daemon.clone(),
                                    error_code: err.error_code().to_string(),
                                    reason: err.to_string(),
                                }],
                                strip_env_keys: strip_keys.into_iter().collect(),
                                public_env: BTreeMap::new(),
                                credential_fingerprints: BTreeMap::new(),
                                secret_env: BTreeMap::new(),
                            };
                        }
                        None => {}
                    }
                } else if let Some(ref cref) = host.credential {
                    dep_keys.push(cref.env.clone());
                }
            }
            for k in dep_keys {
                if let Some(prev_owner) = static_key_owners.insert(k.clone(), d.daemon.clone()) {
                    let err = DiscoveryError::EnvKeyCollision {
                        key: k,
                        first_daemon: prev_owner,
                        second_daemon: d.daemon.clone(),
                    };
                    return AppLaunchPlan {
                        contract: ACS_DISCOVERY_CONTRACT.to_string(),
                        app_id: app_id.to_string(),
                        launched: false,
                        mode: mode.to_string(),
                        refusal_error_code: Some(err.error_code().to_string()),
                        refusal_reason: Some(err.to_string()),
                        dependencies: Vec::new(),
                        strip_env_keys: strip_keys.into_iter().collect(),
                        public_env: BTreeMap::new(),
                        credential_fingerprints: BTreeMap::new(),
                        secret_env: BTreeMap::new(),
                    };
                }
            }
        }

        let mut dep_results = Vec::new();
        let mut merged_pub: BTreeMap<String, String> = BTreeMap::new();
        let mut merged_sec: BTreeMap<String, String> = BTreeMap::new();
        let mut merged_fps: BTreeMap<String, String> = BTreeMap::new();
        let mut key_owners: BTreeMap<String, String> = BTreeMap::new();

        for d in &deps {
            match self.ensure_single_dependency(app_id, d) {
                Ok((res, pub_env, sec_env)) => {
                    // Enforce zero env-key collision across dependencies
                    for k in pub_env.keys().chain(sec_env.keys()) {
                        if let Some(prev_owner) = key_owners.get(k) {
                            let err = DiscoveryError::EnvKeyCollision {
                                key: k.clone(),
                                first_daemon: prev_owner.clone(),
                                second_daemon: d.daemon.clone(),
                            };
                            return AppLaunchPlan {
                                contract: ACS_DISCOVERY_CONTRACT.to_string(),
                                app_id: app_id.to_string(),
                                launched: false,
                                mode: mode.to_string(),
                                refusal_error_code: Some(err.error_code().to_string()),
                                refusal_reason: Some(err.to_string()),
                                dependencies: dep_results,
                                strip_env_keys: strip_keys.into_iter().collect(),
                                public_env: BTreeMap::new(),
                                credential_fingerprints: BTreeMap::new(),
                                secret_env: BTreeMap::new(),
                            };
                        }
                        key_owners.insert(k.clone(), d.daemon.clone());
                    }
                    for (k, v) in pub_env {
                        merged_pub.insert(k, v);
                    }
                    for (k, v) in sec_env {
                        merged_fps.insert(
                            k.clone(),
                            format!("sha256:{}", &sha256_hex(v.as_bytes())[..12]),
                        );
                        merged_sec.insert(k, v);
                    }
                    dep_results.push(res);
                }
                Err(err) => {
                    if d.required {
                        dep_results.push(DependencyResolution::RequiredFailed {
                            daemon: d.daemon.clone(),
                            error_code: err.error_code().to_string(),
                            reason: err.to_string(),
                        });
                        return AppLaunchPlan {
                            contract: ACS_DISCOVERY_CONTRACT.to_string(),
                            app_id: app_id.to_string(),
                            launched: false,
                            mode: mode.to_string(),
                            refusal_error_code: Some(err.error_code().to_string()),
                            refusal_reason: Some(err.to_string()),
                            dependencies: dep_results,
                            strip_env_keys: strip_keys.into_iter().collect(),
                            public_env: BTreeMap::new(),
                            credential_fingerprints: BTreeMap::new(),
                            secret_env: BTreeMap::new(),
                        };
                    } else {
                        dep_results.push(DependencyResolution::OptionalDegraded {
                            daemon: d.daemon.clone(),
                            error_code: err.error_code().to_string(),
                            reason: err.to_string(),
                        });
                    }
                }
            }
        }

        AppLaunchPlan {
            contract: ACS_DISCOVERY_CONTRACT.to_string(),
            app_id: app_id.to_string(),
            launched: true,
            mode: mode.to_string(),
            refusal_error_code: None,
            refusal_reason: None,
            dependencies: dep_results,
            strip_env_keys: strip_keys.into_iter().collect(),
            public_env: merged_pub,
            credential_fingerprints: merged_fps,
            secret_env: merged_sec,
        }
    }

    /// Static structural audit of all `daemon` & `daemon_deps` declarations in `apps.manifest`.
    pub fn audit_manifest(&self) -> serde_json::Value {
        let mut errors = Vec::new();
        let mut providers = Vec::new();
        let mut multi_dep_apps = Vec::new();
        let mut used_ports: BTreeMap<u16, String> = BTreeMap::new();
        let mut seen_app_ids: BTreeSet<&str> = BTreeSet::new();

        for app in &self.manifest.apps {
            if !seen_app_ids.insert(app.id.as_str()) {
                errors.push(format!("{}: duplicate app id in manifest", app.id));
            }
            if let Some(ref def) = app.daemon {
                if let Some(prev_id) = used_ports.insert(def.port, app.id.clone()) {
                    errors.push(format!(
                        "{}: daemon port {} collides with '{}'",
                        app.id, def.port, prev_id
                    ));
                }
                match validate_daemon_def(&app.id, def) {
                    Ok(()) => providers.push(serde_json::json!({
                        "id": app.id,
                        "port": def.port,
                        "health_interface": def.health_interface,
                        "strict_identity": def.strict_identity,
                    })),
                    Err(e) => errors.push(format!("{}: {}", app.id, e)),
                }
            }
            if !app.daemon_deps.is_empty() {
                let mut seen = BTreeSet::new();
                let mut key_owners: BTreeMap<String, String> = BTreeMap::new();
                for dep in &app.daemon_deps {
                    if !seen.insert(&dep.daemon) {
                        errors.push(format!("{}: duplicate daemon_dep '{}'", app.id, dep.daemon));
                    }
                    match self.find_app(&dep.daemon).and_then(|p| p.daemon.as_ref()) {
                        None => errors.push(format!(
                            "{}: daemon_dep '{}' has no daemon declaration",
                            app.id, dep.daemon
                        )),
                        Some(pdef) => {
                            let mut dep_keys = vec![
                                daemon_env_key(&dep.daemon),
                                daemon_pid_env_key(&dep.daemon),
                            ];
                            if let Some(ref host) = pdef.host {
                                dep_keys.extend(host.env.keys().cloned());
                                if let Some(ref map) = host.consumer_credentials {
                                    match map.get(&app.id) {
                                        Some(cref) => dep_keys.push(cref.env.clone()),
                                        None => errors.push(format!(
                                            "{}: missing consumer_credentials entry on '{}'",
                                            app.id, dep.daemon
                                        )),
                                    }
                                } else if let Some(ref cref) = host.credential {
                                    dep_keys.push(cref.env.clone());
                                }
                            }
                            for k in dep_keys {
                                if let Some(prev) = key_owners.insert(k.clone(), dep.daemon.clone()) {
                                    errors.push(format!(
                                        "{}: env key '{}' collides between '{}' and '{}'",
                                        app.id, k, prev, dep.daemon
                                    ));
                                }
                            }
                        }
                    }
                }
                multi_dep_apps.push(serde_json::json!({
                    "id": app.id,
                    "deps": app.daemon_deps,
                }));
            }
        }

        serde_json::json!({
            "contract": ACS_DISCOVERY_CONTRACT,
            "ok": errors.is_empty(),
            "provider_count": providers.len(),
            "providers": providers,
            "multi_dep_apps": multi_dep_apps,
            "errors": errors,
        })
    }
}

// ---------------------------------------------------------------------------
// CLI Harnesses: `--acs-discovery-audit` & `--acs-discovery-verify`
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

pub fn run_discovery_audit_cli(args: &[String]) -> Result<(), String> {
    let manifest_path = flag_val(args, "--manifest")
        .map(PathBuf::from)
        .ok_or_else(|| "--acs-discovery-audit requires --manifest <path>".to_string())?;
    let scope_dir = std::env::temp_dir().join("acs-discovery-audit-noop");
    let coord = DiscoveryCoordinator::from_manifest_path(&manifest_path, scope_dir, "audit-user")
        .map_err(|e| e.to_string())?;
    let report = coord.audit_manifest();
    println!("{}", serde_json::to_string_pretty(&report).unwrap());
    if !report["ok"].as_bool().unwrap_or(false) {
        return Err("manifest audit reported errors".to_string());
    }
    Ok(())
}

/// Runs a real OS-level multi-dependency launch resolution against a caller-
/// supplied `--manifest <path>` and `--scope-dir <path>` for `--app <id>`,
/// emitting structured JSON (with credentials strictly fingerprinted).
pub fn run_discovery_resolve_cli(args: &[String]) -> Result<(), String> {
    let manifest_path = flag_val(args, "--manifest")
        .map(PathBuf::from)
        .ok_or_else(|| "--acs-discovery-resolve requires --manifest <path>".to_string())?;
    let scope_dir = flag_val(args, "--scope-dir")
        .map(PathBuf::from)
        .ok_or_else(|| "--acs-discovery-resolve requires --scope-dir <path>".to_string())?;
    let app_id = flag_val(args, "--app")
        .ok_or_else(|| "--acs-discovery-resolve requires --app <id>".to_string())?;
    let legacy_daemon = flag_val(args, "--legacy-daemon");
    let user = flag_val(args, "--user").unwrap_or_else(|| "spark-user".to_string());

    if scope_dir
        .components()
        .any(|c| matches!(c, Component::ParentDir))
    {
        return Err("--scope-dir must not contain '..'".to_string());
    }

    let coord = DiscoveryCoordinator::from_manifest_path(&manifest_path, scope_dir, user)
        .map_err(|e| e.to_string())?;
    let plan = coord.resolve_app_launch(&app_id, legacy_daemon.as_deref());
    println!("{}", serde_json::to_string_pretty(&plan).unwrap());
    Ok(())
}

// ---------------------------------------------------------------------------
// Unit Tests
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;
    use std::net::TcpListener;

    fn temp_dir(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!(
            "autoos-acs02-{name}-{}-{}",
            std::process::id(),
            now_epoch_ms()
        ));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    fn spawn_stub_health_server(interface: &'static str, status: &'static str) -> (u16, std::sync::Arc<std::sync::atomic::AtomicBool>) {
        let listener = TcpListener::bind(("127.0.0.1", 0)).unwrap();
        let port = listener.local_addr().unwrap().port();
        listener.set_nonblocking(true).unwrap();
        let stop = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
        let stop_bg = stop.clone();
        std::thread::spawn(move || {
            while !stop_bg.load(std::sync::atomic::Ordering::Relaxed) {
                match listener.accept() {
                    Ok((mut stream, _)) => {
                        let mut buf = [0u8; 512];
                        let _ = stream.read(&mut buf);
                        let body = format!(r#"{{"status":"{status}","interface":"{interface}"}}"#);
                        let resp = format!(
                            "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                            body.len(),
                            body
                        );
                        let _ = stream.write_all(resp.as_bytes());
                    }
                    Err(ref e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                        std::thread::sleep(Duration::from_millis(10));
                    }
                    Err(_) => break,
                }
            }
        });
        (port, stop)
    }

    #[test]
    fn acs02_wrong_version_wrong_principal_optional_degradation_and_secret_rejection() {
        let root = temp_dir("guardrails");
        let scope_dir = root.join("scopes");
        let policy_path = root.join("todo-policy.json");
        let notes_cred = "a".repeat(64);
        let cal_cred = "b".repeat(64);
        std::fs::write(
            &policy_path,
            serde_json::json!({
                "entries": [
                    { "principal": "auto-notes", "cred": notes_cred },
                    { "principal": "auto-calendar", "cred": cal_cred }
                ]
            })
            .to_string(),
        )
        .unwrap();

        let (wrong_ver_port, stop_wrong) = spawn_stub_health_server("work-items.fpack/99", "ok");
        let (good_notes_port, stop_notes) = spawn_stub_health_server("notes.fpack/1", "ok");

        let manifest_path = root.join("apps.manifest");
        let manifest = serde_json::json!({
            "apps": [
                {
                    "id": "013-todo",
                    "repo": "apps/auto-todo",
                    "daemon": {
                        "port": wrong_ver_port,
                        "bin": "bin/missing-todo",
                        "health_interface": "work-items.fpack/1",
                        "strict_identity": true,
                        "data_root": root.join("todo-data").to_string_lossy(),
                        "host": {
                            "consumer_credentials": {
                                "015-notes": {
                                    "env": "WORK_ITEMS_FP_CRED",
                                    "path": policy_path.to_string_lossy(),
                                    "principal": "auto-notes",
                                    "field": "cred"
                                },
                                "016-calendar": {
                                    "env": "WORK_ITEMS_FP_CRED",
                                    "path": policy_path.to_string_lossy(),
                                    "principal": "auto-calendar",
                                    "field": "cred"
                                }
                            }
                        }
                    }
                },
                {
                    "id": "015-notes",
                    "repo": "apps/auto-notes",
                    "daemon": {
                        "port": good_notes_port,
                        "health_interface": "notes.fpack/1",
                        "strict_identity": false,
                        "data_root": root.join("notes-data").to_string_lossy()
                    },
                    "daemon_deps": [
                        { "daemon": "015-notes", "required": true },
                        { "daemon": "013-todo", "required": false }
                    ]
                },
                {
                    "id": "rogue-app",
                    "daemon_deps": [
                        { "daemon": "013-todo", "required": true }
                    ]
                }
            ]
        });
        std::fs::write(&manifest_path, serde_json::to_string_pretty(&manifest).unwrap()).unwrap();

        let coord =
            DiscoveryCoordinator::from_manifest_path(&manifest_path, scope_dir, "u1").unwrap();

        // 1. Notes: required 015-notes ready, optional 013-todo has WRONG VERSION -> Notes STILL launches cleanly!
        let notes_plan = coord.resolve_app_launch("015-notes", None);
        assert!(notes_plan.launched);
        assert_eq!(notes_plan.mode, "multi_dep");
        assert!(matches!(
            &notes_plan.dependencies[0],
            DependencyResolution::Ready { daemon, .. } if daemon == "015-notes"
        ));
        assert!(matches!(
            &notes_plan.dependencies[1],
            DependencyResolution::OptionalDegraded { daemon, error_code, .. }
                if daemon == "013-todo" && error_code == "wrong_interface"
        ));
        // Optional degraded dependency's stale env keys are stripped & zero secret injected for it
        assert!(notes_plan.strip_env_keys.contains(&"WORK_ITEMS_FP_CRED".to_string()));
        assert!(!notes_plan.secret_env.contains_key("WORK_ITEMS_FP_CRED"));

        // 2. Rogue app requesting 013-todo -> PrincipalDenied & launch refused!
        let rogue_plan = coord.resolve_app_launch("rogue-app", None);
        assert!(!rogue_plan.launched);
        assert_eq!(
            rogue_plan.refusal_error_code.as_deref(),
            Some("principal_denied")
        );
        assert!(rogue_plan.secret_env.is_empty());

        // 3. Public manifest containing raw secret hex rejected
        let mut bad_def: ManifestDaemonDef =
            serde_json::from_value(manifest["apps"][1]["daemon"].clone()).unwrap();
        bad_def.env.insert("LEAKED_HEX".into(), "f".repeat(64));
        assert!(matches!(
            validate_daemon_def("015-notes", &bad_def),
            Err(DiscoveryError::SecretInPublicEnv { .. })
        ));

        // 4. JSON serialization NEVER contains raw credential values
        let plan_json = serde_json::to_string(&notes_plan).unwrap();
        assert!(!plan_json.contains(&notes_cred));
        assert!(!plan_json.contains(&cal_cred));

        stop_wrong.store(true, std::sync::atomic::Ordering::Relaxed);
        stop_notes.store(true, std::sync::atomic::Ordering::Relaxed);
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn acs02_scope_mismatch_unmanaged_strict_collision_and_utf8_expand() {
        let root = temp_dir("scope-collision");
        let scope_dir = root.join("scopes");
        let (p1, stop1) = spawn_stub_health_server("svc-a.fpack/1", "ok");
        let (p2, stop2) = spawn_stub_health_server("svc-b.fpack/1", "ok");

        // 1. UTF-8 safe expand_env_vars
        assert_eq!(expand_env_vars("数据/%NO_SUCH_VAR%/目录"), "数据/%NO_SUCH_VAR%/目录");

        let manifest_path = root.join("apps.manifest");
        let manifest = serde_json::json!({
            "apps": [
                {
                    "id": "svc-a",
                    "daemon": {
                        "port": p1,
                        "bin": "/bin/true",
                        "health_interface": "svc-a.fpack/1",
                        "strict_identity": true,
                        "data_root": root.join("data-a").to_string_lossy(),
                        "host": { "env": { "SHARED_KEY": "from-a" } }
                    }
                },
                {
                    "id": "svc-b",
                    "daemon": {
                        "port": p2,
                        "health_interface": "svc-b.fpack/1",
                        "strict_identity": false,
                        "data_root": root.join("data-b").to_string_lossy(),
                        "host": { "env": { "SHARED_KEY": "from-b" } }
                    }
                },
                {
                    "id": "app-strict",
                    "daemon_deps": [{ "daemon": "svc-a", "required": true }]
                },
                {
                    "id": "app-collide",
                    "daemon_deps": [
                        { "daemon": "svc-a", "required": true },
                        { "daemon": "svc-b", "required": true }
                    ]
                }
            ]
        });
        std::fs::write(&manifest_path, serde_json::to_string_pretty(&manifest).unwrap()).unwrap();
        let coord =
            DiscoveryCoordinator::from_manifest_path(&manifest_path, scope_dir.clone(), "u1")
                .unwrap();

        // 2. Unmanaged listener on strict_identity port -> StaleOrUnmanagedInstance
        let plan_unmanaged = coord.resolve_app_launch("app-strict", None);
        assert!(!plan_unmanaged.launched);
        assert_eq!(
            plan_unmanaged.refusal_error_code.as_deref(),
            Some("stale_or_unmanaged_instance")
        );

        // 3. Marker with mismatched scope_hash -> InstanceScopeMismatch
        let alien_marker = InstanceMarker {
            scope_hash: "0000000000000000".to_string(),
            instance_key: "svc-a".to_string(),
            data_root: "/other/root".to_string(),
            port: p1,
            pid: std::process::id(),
            process_start_time: linux_process_start_time(std::process::id()),
            generation: 1,
            health_interface: Some("svc-a.fpack/1".to_string()),
            executable_path: Some("/bin/true".to_string()),
            updated_at_ms: now_epoch_ms(),
        };
        write_marker_atomic(&scope_dir, &alien_marker).unwrap();
        let plan_mismatch = coord.resolve_app_launch("app-strict", None);
        assert!(!plan_mismatch.launched);
        assert_eq!(
            plan_mismatch.refusal_error_code.as_deref(),
            Some("instance_scope_mismatch")
        );

        // 4. Matching marker on svc-a, then app-collide hits static EnvKeyCollision with svc-b
        let svc_a_def: ManifestDaemonDef =
            serde_json::from_value(manifest["apps"][0]["daemon"].clone()).unwrap();
        let good_scope = ScopeIdentity::build("u1", "svc-a", &svc_a_def);
        let good_marker = InstanceMarker {
            scope_hash: good_scope.scope_hash.clone(),
            instance_key: good_scope.instance_key.clone(),
            data_root: good_scope.data_root.clone(),
            port: p1,
            pid: std::process::id(),
            process_start_time: linux_process_start_time(std::process::id()),
            generation: 1,
            health_interface: Some("svc-a.fpack/1".to_string()),
            executable_path: Some("/bin/true".to_string()),
            updated_at_ms: now_epoch_ms(),
        };
        write_marker_atomic(&scope_dir, &good_marker).unwrap();
        let plan_collide = coord.resolve_app_launch("app-collide", None);
        assert!(!plan_collide.launched);
        assert_eq!(
            plan_collide.refusal_error_code.as_deref(),
            Some("env_key_collision")
        );

        // 5. Static manifest audit catches the collision too
        let audit = coord.audit_manifest();
        assert_eq!(audit["ok"], serde_json::Value::Bool(false));

        // 6. Unknown app_id with no legacy daemon refused fail-closed
        let plan_unknown = coord.resolve_app_launch("nonexistent-app", None);
        assert!(!plan_unknown.launched);
        assert_eq!(plan_unknown.refusal_error_code.as_deref(), Some("not_declared"));

        stop1.store(true, std::sync::atomic::Ordering::Relaxed);
        stop2.store(true, std::sync::atomic::Ordering::Relaxed);
        let _ = std::fs::remove_dir_all(&root);
    }

    fn spawn_raw_http_server(raw_response: String) -> (u16, std::sync::Arc<std::sync::atomic::AtomicBool>) {
        let listener = TcpListener::bind(("127.0.0.1", 0)).unwrap();
        let port = listener.local_addr().unwrap().port();
        listener.set_nonblocking(true).unwrap();
        let stop = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
        let stop_bg = stop.clone();
        std::thread::spawn(move || {
            while !stop_bg.load(std::sync::atomic::Ordering::Relaxed) {
                match listener.accept() {
                    Ok((mut stream, _)) => {
                        let mut buf = [0u8; 512];
                        let _ = stream.read(&mut buf);
                        let _ = stream.write_all(raw_response.as_bytes());
                    }
                    Err(ref e) if e.kind() == ErrorKind::WouldBlock => {
                        std::thread::sleep(Duration::from_millis(10));
                    }
                    Err(_) => break,
                }
            }
        });
        (port, stop)
    }

    #[test]
    fn acs02_review_hardening_chunked_status_strict_marker_lock_and_redaction() {
        let root = temp_dir("review-hardening");
        let scope_dir = root.join("scopes");

        // 1. Chunked HTTP/1.1 health response must decode cleanly -> Ready
        let body = r#"{"status":"ok","interface":"chunked.fpack/1"}"#;
        let half = body.len() / 2;
        let chunked_resp = format!(
            "HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nContent-Type: application/json\r\n\r\n{:x}\r\n{}\r\n{:x}\r\n{}\r\n0\r\n\r\n",
            half,
            &body[..half],
            body.len() - half,
            &body[half..]
        );
        let (p_chunked, s_chunked) = spawn_raw_http_server(chunked_resp);
        assert_eq!(
            probe_health(p_chunked, Some("chunked.fpack/1"), Duration::from_millis(500)),
            HealthVerdict::Ready
        );
        s_chunked.store(true, Ordering::Relaxed);

        // 2. Missing or non-string "status" must be rejected as NotReady
        let bad_status_body = r#"{"status":500,"interface":"chunked.fpack/1"}"#;
        let bad_status_resp = format!(
            "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
            bad_status_body.len(),
            bad_status_body
        );
        let (p_bad_st, s_bad_st) = spawn_raw_http_server(bad_status_resp);
        assert!(matches!(
            probe_health(p_bad_st, Some("chunked.fpack/1"), Duration::from_millis(500)),
            HealthVerdict::NotReady { .. }
        ));
        s_bad_st.store(true, Ordering::Relaxed);

        // 3. strict_identity rejects empty executable_path, wrong marker.port, and PID-reuse start_time mismatch
        let (p_strict, s_strict) = spawn_stub_health_server("strict.fpack/1", "ok");
        let manifest_path = root.join("apps.manifest");
        let manifest = serde_json::json!({
            "apps": [
                {
                    "id": "svc-s",
                    "daemon": {
                        "port": p_strict,
                        "bin": "/bin/true",
                        "health_interface": "strict.fpack/1",
                        "strict_identity": true,
                        "data_root": root.join("data-s").to_string_lossy()
                    }
                },
                {
                    "id": "svc-offline-collide",
                    "daemon": {
                        "port": 1,
                        "bin": "/nonexistent/offline-bin",
                        "health_interface": "off.fpack/1",
                        "strict_identity": true,
                        "host": { "env": { "COMMON_ENV": "x" } }
                    }
                },
                {
                    "id": "svc-online-collide",
                    "daemon": {
                        "port": p_strict,
                        "bin": "/bin/true",
                        "health_interface": "strict.fpack/1",
                        "strict_identity": false,
                        "host": { "env": { "COMMON_ENV": "y" } }
                    }
                },
                {
                    "id": "app-s",
                    "daemon_deps": [{ "daemon": "svc-s", "required": true }]
                },
                {
                    "id": "app-static-collide",
                    "daemon_deps": [
                        { "daemon": "svc-online-collide", "required": true },
                        { "daemon": "svc-offline-collide", "required": false }
                    ]
                }
            ]
        });
        std::fs::write(&manifest_path, serde_json::to_string_pretty(&manifest).unwrap()).unwrap();
        let coord =
            DiscoveryCoordinator::from_manifest_path(&manifest_path, scope_dir.clone(), "u1")
                .unwrap();
        let def_s: ManifestDaemonDef =
            serde_json::from_value(manifest["apps"][0]["daemon"].clone()).unwrap();
        let scope_s = ScopeIdentity::build("u1", "svc-s", &def_s);

        // 3a. Empty executable_path -> rejected
        let empty_exe_marker = InstanceMarker {
            scope_hash: scope_s.scope_hash.clone(),
            instance_key: scope_s.instance_key.clone(),
            data_root: scope_s.data_root.clone(),
            port: p_strict,
            pid: std::process::id(),
            process_start_time: linux_process_start_time(std::process::id()),
            generation: 1,
            health_interface: Some("strict.fpack/1".to_string()),
            executable_path: None,
            updated_at_ms: now_epoch_ms(),
        };
        write_marker_atomic(&scope_dir, &empty_exe_marker).unwrap();
        assert_eq!(
            coord.resolve_app_launch("app-s", None).refusal_error_code.as_deref(),
            Some("stale_or_unmanaged_instance")
        );

        // 3b. Wrong marker.port -> rejected
        let mut wrong_port_marker = empty_exe_marker.clone();
        wrong_port_marker.executable_path = Some("/bin/true".to_string());
        wrong_port_marker.port = p_strict.wrapping_add(1);
        std::fs::write(
            marker_path(&scope_dir, p_strict),
            serde_json::to_string(&wrong_port_marker).unwrap(),
        )
        .unwrap();
        assert_eq!(
            coord.resolve_app_launch("app-s", None).refusal_error_code.as_deref(),
            Some("stale_or_unmanaged_instance")
        );

        // 3c. PID-reuse start_time mismatch (Linux) -> rejected
        #[cfg(target_os = "linux")]
        {
            let mut reused_pid_marker = empty_exe_marker.clone();
            reused_pid_marker.executable_path = Some("/bin/true".to_string());
            reused_pid_marker.process_start_time =
                Some(linux_process_start_time(std::process::id()).unwrap().wrapping_add(999));
            write_marker_atomic(&scope_dir, &reused_pid_marker).unwrap();
            assert_eq!(
                coord.resolve_app_launch("app-s", None).refusal_error_code.as_deref(),
                Some("stale_or_unmanaged_instance")
            );
        }

        // 4. Static cross-dep env_key_collision refused even when optional dep is offline!
        let static_col = coord.resolve_app_launch("app-static-collide", None);
        assert!(!static_col.launched);
        assert_eq!(static_col.refusal_error_code.as_deref(), Some("env_key_collision"));

        // 5. Reserved key override in host.env, cred.env, and def.env rejected
        let mut bad_port_override = def_s.clone();
        bad_port_override.env_port = Some("AUTO_HTTP_PORT".to_string());
        bad_port_override.env.insert("AUTO_HTTP_PORT".to_string(), "9999".to_string());
        assert!(matches!(
            validate_daemon_def("svc-s", &bad_port_override),
            Err(DiscoveryError::InvalidManifest { .. })
        ));
        let mut bad_host_reserved = def_s.clone();
        bad_host_reserved.host = Some(ManifestDaemonHost {
            env: BTreeMap::from([(daemon_env_key("svc-s"), "http://evil".to_string())]),
            credential: None,
            consumer_credentials: None,
        });
        assert!(matches!(
            validate_daemon_def("svc-s", &bad_host_reserved),
            Err(DiscoveryError::InvalidManifest { .. })
        ));

        // 6. Path traversal in scope_dir and cred_ref.path rejected
        assert!(DiscoveryCoordinator::from_manifest_path(
            &manifest_path,
            root.join("..").join("escape"),
            "u1"
        )
        .is_err());
        let mut bad_cred_path = def_s.clone();
        bad_cred_path.host = Some(ManifestDaemonHost {
            env: BTreeMap::new(),
            credential: Some(ManifestCredentialRef {
                env: "MY_CRED".to_string(),
                path: Some("/tmp/../etc/passwd".to_string()),
                principal: "p".to_string(),
                field: "cred".to_string(),
            }),
            consumer_credentials: None,
        });
        assert!(validate_daemon_def("svc-s", &bad_cred_path).is_err());

        // 7. OS advisory File::try_lock blocks second contender on same port until dropped
        let lock_dir = root.join("locks");
        let guard1 = PortLockGuard::acquire(&lock_dir, 19999, Duration::from_millis(200)).unwrap();
        assert!(matches!(
            PortLockGuard::acquire(&lock_dir, 19999, Duration::from_millis(60)),
            Err(DiscoveryError::LockTimeout { port: 19999 })
        ));
        drop(guard1);
        assert!(PortLockGuard::acquire(&lock_dir, 19999, Duration::from_millis(200)).is_ok());

        // 8. Debug formatting redacts secret_env values
        let plan_with_secret = AppLaunchPlan {
            contract: ACS_DISCOVERY_CONTRACT.to_string(),
            app_id: "t".to_string(),
            launched: true,
            mode: "multi_dep".to_string(),
            refusal_error_code: None,
            refusal_reason: None,
            dependencies: Vec::new(),
            strip_env_keys: Vec::new(),
            public_env: BTreeMap::new(),
            credential_fingerprints: BTreeMap::new(),
            secret_env: BTreeMap::from([("SECRET_KEY".to_string(), "9".repeat(64))]),
        };
        let dbg = format!("{plan_with_secret:?}");
        assert!(!dbg.contains(&"9".repeat(64)));
        assert!(dbg.contains("[REDACTED 1 keys]"));

        // 9. expand_env_vars adjacent %UNSET%SET% does not bleed closing '%'
        std::env::set_var("ACS02_TEST_SET_VAR", "VAL");
        assert_eq!(
            expand_env_vars("%ACS02_TEST_UNSET_VAR%ACS02_TEST_SET_VAR%"),
            "%ACS02_TEST_UNSET_VAR%ACS02_TEST_SET_VAR%"
        );
        std::env::remove_var("ACS02_TEST_SET_VAR");

        // 10. audit_manifest rejects duplicate app ids
        let dup_manifest = root.join("dup.manifest");
        std::fs::write(
            &dup_manifest,
            serde_json::json!({ "apps": [{ "id": "dup" }, { "id": "dup" }] }).to_string(),
        )
        .unwrap();
        let dup_coord =
            DiscoveryCoordinator::from_manifest_path(&dup_manifest, scope_dir, "u1").unwrap();
        assert_eq!(dup_coord.audit_manifest()["ok"], serde_json::Value::Bool(false));

        s_strict.store(true, Ordering::Relaxed);
        let _ = std::fs::remove_dir_all(&root);
    }
}
