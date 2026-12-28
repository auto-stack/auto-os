//! PLAN-148 (ACS-05): Quick Lookup dual-host coordination, offline provenance & fault isolation (`acs.lookup/1`).
//!
//! Aligns with OS-087 (`quick-lookup.fpack/1`) and AutoLookup (`quick-lookup.knowledge/1`):
//! - Strictly offline dictionary & knowledge sources with explicit provenance and license metadata.
//! - Live policy re-evaluation, real principal binding (ignores spoofed `claimed_principal`), and monotonic `grant_epoch`.
//! - Closed-set status codes (`ok`, `not_found`, `unauthorized`, `version_mismatch`, `invalid_input`,
//!   `source_unavailable`, `timeout`, `peer_unverified`, `stale_reference`, `cancelled`,
//!   `remote_lookup_forbidden`, `ime_composition_rejected`).
//! - Dual-host (`018-book-reader` / `auto-input`) session isolation, IME/raw-keystroke rejection on all lookup paths,
//!   non-focus-stealing panel lifecycle with focus restoration, and monotonic `selection_seq` stale-callback dropping.
//! - Single-source fault isolation, zero-disk-touch reads and unauthorized admin rejections, atomic `0o600` persistence
//!   with `.corrupt.bak` quarantine, per-principal bounded reveal refs, and strict zero-content audit logging.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

pub const ACS_LOOKUP_SCHEMA: &str = "acs.lookup/1";
pub const FPACK_CONTRACT_VERSION: &str = "quick-lookup.fpack/1";
pub const KNOWLEDGE_CONTRACT_VERSION: &str = "quick-lookup.knowledge/1";
pub const MAX_QUERY_BYTES: usize = 512;
pub const MAX_REQUEST_ID_BYTES: usize = 128;
pub const MAX_ITEMS_PER_QUERY: usize = 10;
pub const MAX_AUDIT_ENTRIES: usize = 1024;
pub const MAX_ISSUED_REFS: usize = 2048;
pub const MAX_REFS_PER_PRINCIPAL: usize = 128;
pub const MAX_SEED_BATCH: usize = 256;
pub const MAX_TOTAL_ENTRIES: usize = 4096;

const ADMIN_PRINCIPALS: &[&str] = &["desktop-host", "auto-lookup"];
const VALID_OPERATIONS: &[&str] = &["capabilities", "lookup", "reveal"];
const VALID_SOURCES: &[&str] = &["en-zh", "zh-reference", "autojade"];
const VALID_AUDIT_ACTIONS: &[&str] = &[
    "register_source",
    "set_source_health",
    "set_peer_verified",
    "set_policy",
    "seed_entries",
    "lookup",
    "begin_lookup",
    "complete_lookup",
    "dismiss_panel",
    "reveal",
    "unknown_op",
];
const VALID_STATUSES: &[&str] = &[
    "ok",
    "not_found",
    "unauthorized",
    "version_mismatch",
    "invalid_input",
    "source_unavailable",
    "timeout",
    "peer_unverified",
    "stale_reference",
    "cancelled",
    "remote_lookup_forbidden",
    "ime_composition_rejected",
];

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SourceKind {
    OfflineDictionary,
    LocalKnowledge,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SourceHealth {
    Healthy,
    Unavailable,
    Timeout,
    Corrupt,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LookupSourceMeta {
    pub source_id: String,
    pub kind: SourceKind,
    pub resource_id: String,
    pub resource_version: String,
    pub bundle_sha256: String,
    pub license_attribution: String,
    pub offline_only: bool,
    pub health: SourceHealth,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct DictionaryEntry {
    pub entry_id: String,
    pub source_id: String,
    pub category: String,
    pub headword: String,
    pub pos: String,
    pub gloss: String,
    pub reading: String,
    pub locator: String,
    #[serde(default)]
    pub allowed_principals: Vec<String>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct PolicyEntry {
    pub principal: String,
    pub operations: Vec<String>,
    pub sources: Vec<String>,
    pub grant_epoch: u64,
    pub active: bool,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct IssuedRevealRef {
    pub principal: String,
    pub source_id: String,
    pub grant_epoch: u64,
    pub item_id: String,
    pub resource_id: String,
    pub resource_version: String,
    pub locator: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct PendingQuery {
    pub request_id: String,
    pub selection_seq: u64,
    pub source_id: String,
    pub grant_epoch: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct HostPanelSession {
    pub host_principal: String,
    pub focus_window_id: String,
    pub restored_focus_window_id: Option<String>,
    pub panel_open: bool,
    pub steals_focus: bool,
    pub degraded: bool,
    pub host_intact: bool,
    pub selection_seq: u64,
    pub active_request_id: Option<String>,
    pub active_source_id: Option<String>,
    pub last_status: String,
    pub displayed_item_ids: Vec<String>,
    pub displayed_selection_seq: u64,
    pub pending: Option<PendingQuery>,
    pub superseded_count: u64,
    pub dropped_stale_count: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LookupAuditEntry {
    pub seq: u64,
    pub caller: String,
    pub action: String,
    pub source_id: String,
    pub status: String,
    pub items_count: usize,
    pub text_bytes_len: usize,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct LookupState {
    pub schema: String,
    pub policy_gen: u64,
    pub next_audit_seq: u64,
    pub peer_verified: bool,
    pub sources: BTreeMap<String, LookupSourceMeta>,
    pub entries: Vec<DictionaryEntry>,
    pub policies: BTreeMap<String, PolicyEntry>,
    pub sessions: BTreeMap<String, HostPanelSession>,
    pub issued_refs: Vec<IssuedRevealRef>,
    pub audit: Vec<LookupAuditEntry>,
}

impl Default for LookupState {
    fn default() -> Self {
        let mut sources = BTreeMap::new();
        sources.insert(
            "en-zh".to_owned(),
            LookupSourceMeta {
                source_id: "en-zh".to_owned(),
                kind: SourceKind::OfflineDictionary,
                resource_id: "ecdict-en-zh".to_owned(),
                resource_version: "2026.11.02-39cfb96".to_owned(),
                bundle_sha256: "d329db538a15c34da50bec3aee6031e0458ef1d935eb197b186bf13f03b01a59"
                    .to_owned(),
                license_attribution: "ECDICT-LICENSE.txt (MIT) · offline bundled".to_owned(),
                offline_only: true,
                health: SourceHealth::Healthy,
            },
        );
        sources.insert(
            "zh-reference".to_owned(),
            LookupSourceMeta {
                source_id: "zh-reference".to_owned(),
                kind: SourceKind::OfflineDictionary,
                resource_id: "unihan-zh-reference".to_owned(),
                resource_version: "18.0.0+2026.12.24+0.1.0+2026.12.24".to_owned(),
                bundle_sha256: "598b1347a09a036f0bd8d686f6d3ef942817413f73a1a677458ff6d12a58d214"
                    .to_owned(),
                license_attribution: "UNICODE-LICENSE-V3.txt · offline bundled".to_owned(),
                offline_only: true,
                health: SourceHealth::Healthy,
            },
        );
        sources.insert(
            "autojade".to_owned(),
            LookupSourceMeta {
                source_id: "autojade".to_owned(),
                kind: SourceKind::LocalKnowledge,
                resource_id: "autojade-vault-local".to_owned(),
                resource_version: "rev-0001".to_owned(),
                bundle_sha256: "local-workspace-only".to_owned(),
                license_attribution: "Local user vault (authorized scope only)".to_owned(),
                offline_only: true,
                health: SourceHealth::Healthy,
            },
        );

        let entries = vec![
            DictionaryEntry {
                entry_id: "en-zh:rust".to_owned(),
                source_id: "en-zh".to_owned(),
                category: "word".to_owned(),
                headword: "rust".to_owned(),
                pos: "n.".to_owned(),
                gloss: "铁锈；系统编程语言 Rust".to_owned(),
                reading: "/rʌst/".to_owned(),
                locator: "ecdict:en-zh:row-1001".to_owned(),
                allowed_principals: vec![],
            },
            DictionaryEntry {
                entry_id: "en-zh:kernel".to_owned(),
                source_id: "en-zh".to_owned(),
                category: "word".to_owned(),
                headword: "kernel".to_owned(),
                pos: "n.".to_owned(),
                gloss: "核心；操作系统内核".to_owned(),
                reading: "/ˈkɜːrnəl/".to_owned(),
                locator: "ecdict:en-zh:row-1002".to_owned(),
                allowed_principals: vec![],
            },
            DictionaryEntry {
                entry_id: "zh-ref:星".to_owned(),
                source_id: "zh-reference".to_owned(),
                category: "char".to_owned(),
                headword: "星".to_owned(),
                pos: "字".to_owned(),
                gloss: "天体；恒星、行星的统称".to_owned(),
                reading: "xīng".to_owned(),
                locator: "unihan:U+661F".to_owned(),
                allowed_principals: vec![],
            },
            DictionaryEntry {
                entry_id: "zh-ref:快查".to_owned(),
                source_id: "zh-reference".to_owned(),
                category: "term".to_owned(),
                headword: "快查".to_owned(),
                pos: "词".to_owned(),
                gloss: "离线快速查询词典与本地知识条目".to_owned(),
                reading: "kuài chá".to_owned(),
                locator: "zh-ref:term-0042".to_owned(),
                allowed_principals: vec![],
            },
            DictionaryEntry {
                entry_id: "jade:nav-01".to_owned(),
                source_id: "autojade".to_owned(),
                category: "knowledge".to_owned(),
                headword: "深度导航".to_owned(),
                pos: "doc".to_owned(),
                gloss: "深度导航用于按授权范围定位已保存文档片段".to_owned(),
                reading: "".to_owned(),
                locator: "opaque-jade-loc-001".to_owned(),
                allowed_principals: vec!["018-book-reader".to_owned(), "auto-reader".to_owned()],
            },
            DictionaryEntry {
                entry_id: "jade:secret-02".to_owned(),
                source_id: "autojade".to_owned(),
                category: "knowledge".to_owned(),
                headword: "私有草稿代号".to_owned(),
                pos: "doc".to_owned(),
                gloss: "仅受限主体可见的机密知识条目标本".to_owned(),
                reading: "".to_owned(),
                locator: "opaque-jade-loc-002".to_owned(),
                allowed_principals: vec!["jade-owner-only".to_owned()],
            },
        ];

        let mut policies = BTreeMap::new();
        for p in ["018-book-reader", "auto-reader", "auto-input"] {
            policies.insert(
                p.to_owned(),
                PolicyEntry {
                    principal: p.to_owned(),
                    operations: vec![
                        "capabilities".to_owned(),
                        "lookup".to_owned(),
                        "reveal".to_owned(),
                    ],
                    sources: vec![
                        "en-zh".to_owned(),
                        "zh-reference".to_owned(),
                        "autojade".to_owned(),
                    ],
                    grant_epoch: 1,
                    active: true,
                },
            );
        }
        policies.insert(
            "lookup-en-only".to_owned(),
            PolicyEntry {
                principal: "lookup-en-only".to_owned(),
                operations: vec!["capabilities".to_owned(), "lookup".to_owned()],
                sources: vec!["en-zh".to_owned()],
                grant_epoch: 1,
                active: true,
            },
        );
        policies.insert(
            "lookup-cap-only".to_owned(),
            PolicyEntry {
                principal: "lookup-cap-only".to_owned(),
                operations: vec!["capabilities".to_owned()],
                sources: vec!["en-zh".to_owned(), "zh-reference".to_owned()],
                grant_epoch: 1,
                active: true,
            },
        );

        Self {
            schema: ACS_LOOKUP_SCHEMA.to_owned(),
            policy_gen: 1,
            next_audit_seq: 1,
            peer_verified: true,
            sources,
            entries,
            policies,
            sessions: BTreeMap::new(),
            issued_refs: Vec::new(),
            audit: Vec::new(),
        }
    }
}

fn is_admin(caller: &str) -> bool {
    ADMIN_PRINCIPALS.contains(&caller)
}

fn canonical_source_kind(source_id: &str) -> Option<SourceKind> {
    match source_id {
        "en-zh" | "zh-reference" => Some(SourceKind::OfflineDictionary),
        "autojade" => Some(SourceKind::LocalKnowledge),
        _ => None,
    }
}

fn has_any_control(s: &str) -> bool {
    s.chars().any(|c| c.is_control())
}

fn is_safe_opaque_id(s: &str, max_len: usize) -> bool {
    !s.is_empty()
        && s.len() <= max_len
        && !s.contains('\0')
        && !s.contains("..")
        && !s.contains('/')
        && !s.contains('\\')
        && !has_any_control(s)
}

fn is_valid_principal(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 64
        && s.chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
}

fn is_remote_url_like(s: &str) -> bool {
    let lower = s.trim().to_ascii_lowercase();
    lower.contains("://") || lower.starts_with("//") || lower.starts_with("www.")
}

fn contains_han(s: &str) -> bool {
    s.chars().any(|c| {
        matches!(
            c as u32,
            0x3400..=0x4DBF | 0x4E00..=0x9FFF | 0xF900..=0xFAFF | 0x20000..=0x2A6DF
        )
    })
}

fn format_epoch(principal: &str, epoch: u64, ops: &[String]) -> String {
    let mut mask = 0u8;
    for op in ops {
        match op.as_str() {
            "capabilities" => mask |= 1,
            "lookup" => mask |= 2,
            "reveal" => mask |= 4,
            _ => {}
        }
    }
    format!("ep:{principal}:{epoch}:m{mask}")
}

fn contract_version_valid_for_source(version: &str, source_id: Option<&str>) -> bool {
    match (version, source_id) {
        (ACS_LOOKUP_SCHEMA, _) => true,
        (FPACK_CONTRACT_VERSION, None | Some("en-zh") | Some("zh-reference")) => true,
        (KNOWLEDGE_CONTRACT_VERSION, None | Some("autojade")) => true,
        _ => false,
    }
}

/// Strictly parse an optional `"source"` field:
/// - Missing or `null` -> `Ok(None)`
/// - String -> `Ok(Some(s))` (checked for remote URL / multi-source later)
/// - Any other JSON type (e.g. array `["en-zh","zh-reference"]`, int, object) -> `Err("invalid_input")`
fn parse_optional_source(payload: &Value) -> Result<Option<&str>, &'static str> {
    match payload.get("source") {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(s)) => {
            if is_remote_url_like(s) {
                Err("remote_lookup_forbidden")
            } else if s.contains(',') || s.contains('|') || s.contains(';') {
                Err("invalid_input")
            } else {
                Ok(Some(s.as_str()))
            }
        }
        Some(_) => Err("invalid_input"),
    }
}

fn parse_strict_string_array(payload: &Value, key: &str) -> Result<Vec<String>, &'static str> {
    let Some(arr) = payload.get(key).and_then(|v| v.as_array()) else {
        return Err("invalid_input");
    };
    let mut out = Vec::with_capacity(arr.len());
    for item in arr {
        let Some(s) = item.as_str() else {
            return Err("invalid_input");
        };
        out.push(s.to_owned());
    }
    Ok(out)
}

fn validate_entry(entry: &DictionaryEntry) -> Result<(), String> {
    if !VALID_SOURCES.contains(&entry.source_id.as_str()) {
        return Err(format!("invalid entry source_id {}", entry.source_id));
    }
    if !is_safe_opaque_id(&entry.entry_id, 128) || !is_safe_opaque_id(&entry.locator, 128) {
        return Err("invalid entry_id or locator".to_owned());
    }
    if entry.headword.is_empty()
        || entry.headword.len() > MAX_QUERY_BYTES
        || entry.gloss.len() > 2048
        || has_any_control(&entry.category)
        || has_any_control(&entry.headword)
        || has_any_control(&entry.pos)
        || has_any_control(&entry.gloss)
        || has_any_control(&entry.reading)
    {
        return Err("invalid entry text fields".to_owned());
    }
    for p in &entry.allowed_principals {
        if !is_valid_principal(p) {
            return Err(format!("invalid entry principal {p}"));
        }
    }
    Ok(())
}

pub struct LookupService {
    state_dir: PathBuf,
}

impl LookupService {
    pub fn new(state_dir: impl AsRef<Path>) -> Self {
        Self {
            state_dir: state_dir.as_ref().to_path_buf(),
        }
    }

    fn state_path(&self) -> PathBuf {
        self.state_dir.join("acs-lookup-state.json")
    }

    fn lock_path(&self) -> PathBuf {
        self.state_dir.join(".acs-lookup.lock")
    }

    fn acquire_lock(&self) -> Result<File, String> {
        fs::create_dir_all(&self.state_dir).map_err(|e| format!("create state dir: {e}"))?;
        let mut opts = OpenOptions::new();
        opts.create(true).read(true).write(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opts.mode(0o600);
        }
        let f = opts
            .open(self.lock_path())
            .map_err(|e| format!("open lock file: {e}"))?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            f.set_permissions(fs::Permissions::from_mode(0o600))
                .map_err(|e| format!("chmod lock file: {e}"))?;
        }
        f.lock().map_err(|e| format!("lock state file: {e}"))?;
        Ok(f)
    }

    fn validate_state(st: &LookupState) -> Result<(), String> {
        if st.schema != ACS_LOOKUP_SCHEMA {
            return Err("schema mismatch".to_owned());
        }
        if st.policy_gen == 0 || st.next_audit_seq == 0 {
            return Err("monotonic counter must be >= 1".to_owned());
        }
        if st.audit.len() > MAX_AUDIT_ENTRIES {
            return Err("audit exceeds bound".to_owned());
        }
        if st.issued_refs.len() > MAX_ISSUED_REFS {
            return Err("issued_refs exceeds bound".to_owned());
        }
        if st.entries.len() > MAX_TOTAL_ENTRIES {
            return Err("entries exceed bound".to_owned());
        }
        let mut prev_audit = 0u64;
        for a in &st.audit {
            if a.seq == 0 || a.seq <= prev_audit || a.seq >= st.next_audit_seq {
                return Err("audit seq non-monotonic".to_owned());
            }
            if !is_valid_principal(&a.caller)
                || !VALID_AUDIT_ACTIONS.contains(&a.action.as_str())
                || (!a.source_id.is_empty() && !VALID_SOURCES.contains(&a.source_id.as_str()))
                || !VALID_STATUSES.contains(&a.status.as_str())
                || has_any_control(&a.caller)
                || has_any_control(&a.action)
                || has_any_control(&a.source_id)
                || has_any_control(&a.status)
            {
                return Err("invalid audit entry".to_owned());
            }
            prev_audit = a.seq;
        }
        for (k, src) in &st.sources {
            if k != &src.source_id || !VALID_SOURCES.contains(&k.as_str()) {
                return Err(format!("invalid source_id: {k}"));
            }
            if canonical_source_kind(k) != Some(src.kind.clone()) {
                return Err(format!("source {k} has mismatched kind"));
            }
            if !src.offline_only {
                return Err(format!("source {k} must be offline_only"));
            }
            if !is_safe_opaque_id(&src.resource_id, 128)
                || !is_safe_opaque_id(&src.resource_version, 128)
                || !is_safe_opaque_id(&src.bundle_sha256, 128)
                || has_any_control(&src.license_attribution)
                || is_remote_url_like(&src.resource_id)
                || is_remote_url_like(&src.resource_version)
                || is_remote_url_like(&src.bundle_sha256)
                || is_remote_url_like(&src.license_attribution)
            {
                return Err(format!("source {k} has invalid metadata"));
            }
        }
        let mut seen_entry_ids = BTreeSet::new();
        for e in &st.entries {
            validate_entry(e)?;
            if !seen_entry_ids.insert(e.entry_id.as_str()) {
                return Err(format!("duplicate entry_id {}", e.entry_id));
            }
        }
        for (k, pol) in &st.policies {
            if k != &pol.principal || !is_valid_principal(k) || pol.grant_epoch == 0 {
                return Err(format!("invalid policy for {k}"));
            }
            for op in &pol.operations {
                if !VALID_OPERATIONS.contains(&op.as_str()) {
                    return Err(format!("invalid policy op {op}"));
                }
            }
            for src in &pol.sources {
                if !VALID_SOURCES.contains(&src.as_str()) {
                    return Err(format!("invalid policy source {src}"));
                }
            }
        }
        for (k, sess) in &st.sessions {
            if k != &sess.host_principal
                || !is_valid_principal(k)
                || !is_safe_opaque_id(&sess.focus_window_id, 64)
            {
                return Err(format!("invalid session host {k}"));
            }
            if let Some(ref rf) = sess.restored_focus_window_id {
                if !is_safe_opaque_id(rf, 64) {
                    return Err(format!("invalid restored_focus_window_id in {k}"));
                }
            }
            if let Some(ref asrc) = sess.active_source_id {
                if !VALID_SOURCES.contains(&asrc.as_str()) {
                    return Err(format!("invalid active_source_id in {k}"));
                }
            }
            if let Some(ref p) = sess.pending {
                if p.grant_epoch == 0
                    || !VALID_SOURCES.contains(&p.source_id.as_str())
                    || !is_safe_opaque_id(&p.request_id, MAX_REQUEST_ID_BYTES)
                    || p.selection_seq > sess.selection_seq
                {
                    return Err(format!("invalid pending query in {k}"));
                }
            }
            if sess.steals_focus || !sess.host_intact {
                return Err(format!("session {k} violated focus/intact invariant"));
            }
            if sess.displayed_selection_seq > sess.selection_seq {
                return Err(format!("session {k} displayed_selection_seq > selection_seq"));
            }
        }
        for r in &st.issued_refs {
            if !is_valid_principal(&r.principal)
                || !VALID_SOURCES.contains(&r.source_id.as_str())
                || r.grant_epoch == 0
                || !is_safe_opaque_id(&r.item_id, 128)
                || !is_safe_opaque_id(&r.resource_id, 128)
                || !is_safe_opaque_id(&r.resource_version, 128)
                || !is_safe_opaque_id(&r.locator, 128)
            {
                return Err("invalid issued_ref".to_owned());
            }
        }
        Ok(())
    }

    fn load_readonly(&self) -> (LookupState, bool) {
        let path = self.state_path();
        if !path.exists() {
            return (LookupState::default(), false);
        }
        match fs::read_to_string(&path) {
            Ok(raw) => match serde_json::from_str::<LookupState>(&raw) {
                Ok(st) if Self::validate_state(&st).is_ok() => (st, false),
                _ => (LookupState::default(), true),
            },
            Err(_) => (LookupState::default(), true),
        }
    }

    fn load_for_write(&self) -> Result<(LookupState, bool), String> {
        let path = self.state_path();
        if !path.exists() {
            return Ok((LookupState::default(), false));
        }
        let raw = fs::read_to_string(&path).map_err(|e| format!("read state: {e}"))?;
        match serde_json::from_str::<LookupState>(&raw) {
            Ok(st) if Self::validate_state(&st).is_ok() => Ok((st, false)),
            _ => {
                let bak = self.state_dir.join("acs-lookup-state.json.corrupt.bak");
                let _ = fs::rename(&path, &bak);
                Ok((LookupState::default(), true))
            }
        }
    }

    fn save_atomic(&self, st: &LookupState) -> Result<(), String> {
        Self::validate_state(st)?;
        fs::create_dir_all(&self.state_dir).map_err(|e| format!("create state dir: {e}"))?;
        let path = self.state_path();
        let tmp = self
            .state_dir
            .join(format!(".acs-lookup-state.{}.tmp", std::process::id()));
        let bytes = serde_json::to_vec_pretty(st).map_err(|e| format!("serialize: {e}"))?;
        {
            let mut opts = OpenOptions::new();
            opts.create(true).truncate(true).write(true);
            #[cfg(unix)]
            {
                use std::os::unix::fs::OpenOptionsExt;
                opts.mode(0o600);
            }
            let mut f = opts.open(&tmp).map_err(|e| format!("open tmp: {e}"))?;
            #[cfg(unix)]
            {
                use std::os::unix::fs::PermissionsExt;
                f.set_permissions(fs::Permissions::from_mode(0o600))
                    .map_err(|e| format!("chmod tmp: {e}"))?;
            }
            f.write_all(&bytes).map_err(|e| format!("write tmp: {e}"))?;
            f.sync_all().map_err(|e| format!("sync tmp: {e}"))?;
        }
        fs::rename(&tmp, &path).map_err(|e| format!("rename tmp: {e}"))?;
        Ok(())
    }

    fn push_audit(
        st: &mut LookupState,
        caller: &str,
        action: &str,
        source_id: &str,
        status: &str,
        items_count: usize,
        text_bytes_len: usize,
    ) {
        let safe_caller = if is_valid_principal(caller) {
            caller.to_owned()
        } else {
            "invalid_caller".to_owned()
        };
        let safe_action = if VALID_AUDIT_ACTIONS.contains(&action) {
            action.to_owned()
        } else {
            "unknown_op".to_owned()
        };
        let safe_status = if VALID_STATUSES.contains(&status) {
            status.to_owned()
        } else {
            "invalid_input".to_owned()
        };
        let entry = LookupAuditEntry {
            seq: st.next_audit_seq,
            caller: safe_caller,
            action: safe_action,
            source_id: if VALID_SOURCES.contains(&source_id) {
                source_id.to_owned()
            } else {
                "".to_owned()
            },
            status: safe_status,
            items_count,
            text_bytes_len,
        };
        st.next_audit_seq += 1;
        st.audit.push(entry);
        if st.audit.len() > MAX_AUDIT_ENTRIES {
            let drain = st.audit.len() - MAX_AUDIT_ENTRIES;
            st.audit.drain(0..drain);
        }
    }

    fn record_issued_ref(st: &mut LookupState, candidate: IssuedRevealRef) {
        if st.issued_refs.iter().any(|r| r == &candidate) {
            return;
        }
        let principal = candidate.principal.clone();
        st.issued_refs.push(candidate);
        // Enforce per-principal cap first so one principal cannot evict another's refs
        let count_for_p = st
            .issued_refs
            .iter()
            .filter(|r| r.principal == principal)
            .count();
        if count_for_p > MAX_REFS_PER_PRINCIPAL {
            let mut to_drop = count_for_p - MAX_REFS_PER_PRINCIPAL;
            st.issued_refs.retain(|r| {
                if to_drop > 0 && r.principal == principal {
                    to_drop -= 1;
                    false
                } else {
                    true
                }
            });
        }
        if st.issued_refs.len() > MAX_ISSUED_REFS {
            let drain = st.issued_refs.len() - MAX_ISSUED_REFS;
            st.issued_refs.drain(0..drain);
        }
    }

    fn execute_lookup_core(
        st: &mut LookupState,
        caller: &str,
        version: &str,
        request_id: &str,
        requested_source: Option<&str>,
        text: &str,
        allow_remote: bool,
    ) -> Value {
        if allow_remote {
            Self::push_audit(
                st,
                caller,
                "lookup",
                requested_source.unwrap_or(""),
                "remote_lookup_forbidden",
                0,
                text.len(),
            );
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "remote_lookup_forbidden",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        }

        if !st.peer_verified {
            Self::push_audit(
                st,
                caller,
                "lookup",
                requested_source.unwrap_or(""),
                "peer_unverified",
                0,
                text.len(),
            );
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "peer_unverified",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        }

        let Some(policy) = st.policies.get(caller).cloned().filter(|p| p.active) else {
            Self::push_audit(
                st,
                caller,
                "lookup",
                requested_source.unwrap_or(""),
                "unauthorized",
                0,
                text.len(),
            );
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "unauthorized",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        };

        if !policy.operations.iter().any(|o| o == "lookup") {
            Self::push_audit(
                st,
                caller,
                "lookup",
                requested_source.unwrap_or(""),
                "unauthorized",
                0,
                text.len(),
            );
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "unauthorized",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        }

        // Resolve source (auto-select only when omitted)
        let resolved_source = match requested_source {
            Some(s) if !s.trim().is_empty() => s.trim().to_owned(),
            _ => {
                if version == KNOWLEDGE_CONTRACT_VERSION {
                    "autojade".to_owned()
                } else if contains_han(text) {
                    "zh-reference".to_owned()
                } else {
                    "en-zh".to_owned()
                }
            }
        };

        if is_remote_url_like(&resolved_source) {
            Self::push_audit(st, caller, "lookup", "", "remote_lookup_forbidden", 0, text.len());
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "remote_lookup_forbidden",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        }

        if !VALID_SOURCES.contains(&resolved_source.as_str()) {
            Self::push_audit(st, caller, "lookup", "", "invalid_input", 0, text.len());
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "invalid_input",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        }

        if !contract_version_valid_for_source(version, Some(&resolved_source)) {
            Self::push_audit(
                st,
                caller,
                "lookup",
                &resolved_source,
                "version_mismatch",
                0,
                text.len(),
            );
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "version_mismatch",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        }

        if !policy.sources.iter().any(|s| s == &resolved_source) {
            Self::push_audit(
                st,
                caller,
                "lookup",
                &resolved_source,
                "unauthorized",
                0,
                text.len(),
            );
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "unauthorized",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        }

        // Input validation after identity/policy/version checks
        if request_id.is_empty()
            || request_id.len() > MAX_REQUEST_ID_BYTES
            || request_id.contains('\0')
            || has_any_control(request_id)
        {
            Self::push_audit(
                st,
                caller,
                "lookup",
                &resolved_source,
                "invalid_input",
                0,
                text.len(),
            );
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "invalid_input",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        }

        if text.contains('\0') || text.len() > MAX_QUERY_BYTES {
            Self::push_audit(
                st,
                caller,
                "lookup",
                &resolved_source,
                "invalid_input",
                0,
                text.len(),
            );
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "invalid_input",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        }
        let trimmed = text.trim();
        if trimmed.is_empty() {
            Self::push_audit(
                st,
                caller,
                "lookup",
                &resolved_source,
                "invalid_input",
                0,
                text.len(),
            );
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "invalid_input",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        }

        let Some(src_meta) = st.sources.get(&resolved_source).cloned() else {
            Self::push_audit(
                st,
                caller,
                "lookup",
                &resolved_source,
                "source_unavailable",
                0,
                trimmed.len(),
            );
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "source_unavailable",
                "principal": caller,
                "items": [],
                "truncated": false
            });
        };

        match src_meta.health {
            SourceHealth::Unavailable | SourceHealth::Corrupt => {
                Self::push_audit(
                    st,
                    caller,
                    "lookup",
                    &resolved_source,
                    "source_unavailable",
                    0,
                    trimmed.len(),
                );
                return json!({
                    "version": version,
                    "request_id": request_id,
                    "status": "source_unavailable",
                    "principal": caller,
                    "source": resolved_source,
                    "items": [],
                    "truncated": false
                });
            }
            SourceHealth::Timeout => {
                Self::push_audit(
                    st,
                    caller,
                    "lookup",
                    &resolved_source,
                    "timeout",
                    0,
                    trimmed.len(),
                );
                return json!({
                    "version": version,
                    "request_id": request_id,
                    "status": "timeout",
                    "principal": caller,
                    "source": resolved_source,
                    "items": [],
                    "truncated": false
                });
            }
            SourceHealth::Healthy => {}
        }

        let grant_epoch_str =
            format_epoch(&policy.principal, policy.grant_epoch, &policy.operations);
        let q_lower = trimmed.to_ascii_lowercase();
        let is_knowledge = src_meta.kind == SourceKind::LocalKnowledge;

        let mut matched: Vec<&DictionaryEntry> = st
            .entries
            .iter()
            .filter(|e| e.source_id == resolved_source)
            .filter(|e| {
                e.allowed_principals.is_empty()
                    || e.allowed_principals.iter().any(|p| p == caller)
            })
            .filter(|e| {
                if is_knowledge {
                    e.headword.contains(trimmed) || e.gloss.contains(trimmed)
                } else {
                    e.headword.to_ascii_lowercase() == q_lower
                        || e.headword.to_ascii_lowercase().starts_with(&q_lower)
                }
            })
            .collect();

        matched.sort_by(|a, b| a.entry_id.cmp(&b.entry_id));

        if matched.is_empty() {
            Self::push_audit(
                st,
                caller,
                "lookup",
                &resolved_source,
                "not_found",
                0,
                trimmed.len(),
            );
            return json!({
                "version": version,
                "request_id": request_id,
                "status": "not_found",
                "principal": caller,
                "source": resolved_source,
                "grant_epoch": grant_epoch_str,
                "items": [],
                "truncated": false
            });
        }

        let truncated = matched.len() > MAX_ITEMS_PER_QUERY;
        let selected: Vec<DictionaryEntry> = matched
            .into_iter()
            .take(MAX_ITEMS_PER_QUERY)
            .cloned()
            .collect();

        let mut items_json = Vec::with_capacity(selected.len());
        for e in &selected {
            if is_knowledge {
                Self::record_issued_ref(
                    st,
                    IssuedRevealRef {
                        principal: caller.to_owned(),
                        source_id: resolved_source.clone(),
                        grant_epoch: policy.grant_epoch,
                        item_id: e.entry_id.clone(),
                        resource_id: src_meta.resource_id.clone(),
                        resource_version: src_meta.resource_version.clone(),
                        locator: e.locator.clone(),
                    },
                );
            }
            items_json.push(json!({
                "entry_id": e.entry_id,
                "item_id": e.entry_id,
                "category": e.category,
                "headword": e.headword,
                "pos": e.pos,
                "gloss": e.gloss,
                "reading": e.reading,
                "source": {
                    "source_id": src_meta.source_id,
                    "resource_id": src_meta.resource_id,
                    "resource_version": src_meta.resource_version,
                    "bundle_sha256": src_meta.bundle_sha256,
                    "license_attribution": src_meta.license_attribution,
                    "offline_only": src_meta.offline_only,
                    "locator": e.locator,
                }
            }));
        }

        Self::push_audit(
            st,
            caller,
            "lookup",
            &resolved_source,
            "ok",
            items_json.len(),
            trimmed.len(),
        );
        json!({
            "version": version,
            "request_id": request_id,
            "status": "ok",
            "principal": caller,
            "source": resolved_source,
            "grant_epoch": grant_epoch_str,
            "items": items_json,
            "truncated": truncated
        })
    }

    pub fn dispatch(&self, op: &str, caller: &str, payload: &Value) -> Result<Value, String> {
        if !is_valid_principal(caller) {
            return Ok(json!({
                "ok": false,
                "status": "unauthorized",
                "error": "invalid_caller"
            }));
        }

        // Strict zero-disk-touch read-only paths & admin-only pre-check (zero mutation on unauthorized admin ops)
        match op {
            "status" => {
                if !is_admin(caller) {
                    return Ok(json!({
                        "ok": false,
                        "status": "unauthorized"
                    }));
                }
                let (st, corrupt_detected) = self.load_readonly();
                return Ok(json!({
                    "ok": true,
                    "schema": st.schema,
                    "policy_gen": st.policy_gen,
                    "peer_verified": st.peer_verified,
                    "corrupt_detected": corrupt_detected,
                    "sources": st.sources.values().collect::<Vec<_>>(),
                    "active_sessions": st.sessions.len(),
                    "audit_count": st.audit.len()
                }));
            }
            "capabilities" => {
                let (st, _) = self.load_readonly();
                let version = payload
                    .get("version")
                    .and_then(|v| v.as_str())
                    .unwrap_or(ACS_LOOKUP_SCHEMA);
                if !st.peer_verified {
                    return Ok(json!({
                        "version": version,
                        "ok": false,
                        "status": "peer_unverified",
                        "principal": caller,
                        "grant_epoch": "",
                        "source_ids": []
                    }));
                }
                if !contract_version_valid_for_source(version, None) {
                    return Ok(json!({
                        "version": version,
                        "ok": false,
                        "status": "version_mismatch",
                        "principal": caller,
                        "grant_epoch": "",
                        "source_ids": []
                    }));
                }
                let Some(pol) = st.policies.get(caller).filter(|p| p.active) else {
                    return Ok(json!({
                        "version": version,
                        "ok": false,
                        "status": "unauthorized",
                        "principal": caller,
                        "grant_epoch": "",
                        "source_ids": []
                    }));
                };
                if !pol.operations.iter().any(|o| o == "capabilities") {
                    return Ok(json!({
                        "version": version,
                        "ok": false,
                        "status": "unauthorized",
                        "principal": caller,
                        "grant_epoch": "",
                        "source_ids": []
                    }));
                }
                let source_ids: Vec<String> = pol
                    .sources
                    .iter()
                    .filter(|sid| {
                        contract_version_valid_for_source(version, Some(sid.as_str()))
                            && st
                                .sources
                                .get(sid.as_str())
                                .map(|s| s.health == SourceHealth::Healthy)
                                .unwrap_or(false)
                    })
                    .cloned()
                    .collect();
                return Ok(json!({
                    "version": version,
                    "ok": true,
                    "status": "ok",
                    "principal": caller,
                    "grant_epoch": format_epoch(&pol.principal, pol.grant_epoch, &pol.operations),
                    "source_ids": source_ids
                }));
            }
            "get_host_state" => {
                let (st, _) = self.load_readonly();
                let target_host = payload
                    .get("host_principal")
                    .and_then(|v| v.as_str())
                    .unwrap_or(caller);
                if target_host != caller && !is_admin(caller) {
                    return Ok(json!({
                        "ok": false,
                        "status": "unauthorized",
                        "error": "cross_host_read_forbidden"
                    }));
                }
                return Ok(json!({
                    "ok": true,
                    "status": "ok",
                    "session": st.sessions.get(target_host)
                }));
            }
            "get_audit" => {
                if !is_admin(caller) {
                    return Ok(json!({
                        "ok": false,
                        "status": "unauthorized"
                    }));
                }
                let (st, _) = self.load_readonly();
                return Ok(json!({
                    "ok": true,
                    "status": "ok",
                    "entries": st.audit
                }));
            }
            "register_source" | "set_source_health" | "set_peer_verified" | "set_policy"
            | "seed_entries" => {
                if !is_admin(caller) {
                    return Ok(json!({
                        "ok": false,
                        "status": "unauthorized"
                    }));
                }
            }
            _ => {}
        }

        let _lock = self.acquire_lock()?;
        let (mut st, quarantined) = self.load_for_write()?;

        let mut resp = match op {
            "register_source" => {
                let source_id = payload
                    .get("source_id")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let offline_only = payload
                    .get("offline_only")
                    .and_then(|v| v.as_bool())
                    .unwrap_or(true);
                let endpoint_url = payload
                    .get("endpoint_url")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                if !offline_only || !endpoint_url.trim().is_empty() || is_remote_url_like(source_id)
                {
                    Self::push_audit(&mut st, caller, op, source_id, "remote_lookup_forbidden", 0, 0);
                    json!({
                        "ok": false,
                        "status": "remote_lookup_forbidden",
                        "error": "online_sources_prohibited"
                    })
                } else if let Some(expected_kind) = canonical_source_kind(source_id) {
                    let kind_ok = match payload.get("kind") {
                        None | Some(Value::Null) => true,
                        Some(Value::String(k)) => match (k.as_str(), &expected_kind) {
                            ("offline_dictionary", SourceKind::OfflineDictionary)
                            | ("local_knowledge", SourceKind::LocalKnowledge) => true,
                            _ => false,
                        },
                        Some(_) => false,
                    };
                    let resource_id = payload
                        .get("resource_id")
                        .and_then(|v| v.as_str())
                        .unwrap_or(source_id);
                    let resource_version = payload
                        .get("resource_version")
                        .and_then(|v| v.as_str())
                        .unwrap_or("1.0.0");
                    let bundle_sha256 = payload
                        .get("bundle_sha256")
                        .and_then(|v| v.as_str())
                        .unwrap_or("offline-verified");
                    let license_attribution = payload
                        .get("license_attribution")
                        .and_then(|v| v.as_str())
                        .unwrap_or("THIRD-PARTY-NOTICES.txt");
                    if is_remote_url_like(resource_id)
                        || is_remote_url_like(resource_version)
                        || is_remote_url_like(bundle_sha256)
                        || is_remote_url_like(license_attribution)
                    {
                        Self::push_audit(
                            &mut st,
                            caller,
                            op,
                            source_id,
                            "remote_lookup_forbidden",
                            0,
                            0,
                        );
                        json!({"ok": false, "status": "remote_lookup_forbidden"})
                    } else if !kind_ok
                        || !is_safe_opaque_id(resource_id, 128)
                        || !is_safe_opaque_id(resource_version, 128)
                        || !is_safe_opaque_id(bundle_sha256, 128)
                        || has_any_control(license_attribution)
                        || license_attribution.trim().is_empty()
                    {
                        Self::push_audit(&mut st, caller, op, source_id, "invalid_input", 0, 0);
                        json!({"ok": false, "status": "invalid_input"})
                    } else {
                        let version_changed = st
                            .sources
                            .get(source_id)
                            .map(|old| {
                                old.resource_id != resource_id
                                    || old.resource_version != resource_version
                            })
                            .unwrap_or(false);
                        st.sources.insert(
                            source_id.to_owned(),
                            LookupSourceMeta {
                                source_id: source_id.to_owned(),
                                kind: expected_kind,
                                resource_id: resource_id.to_owned(),
                                resource_version: resource_version.to_owned(),
                                bundle_sha256: bundle_sha256.to_owned(),
                                license_attribution: license_attribution.to_owned(),
                                offline_only: true,
                                health: SourceHealth::Healthy,
                            },
                        );
                        if version_changed {
                            st.issued_refs.retain(|r| r.source_id != source_id);
                        }
                        Self::push_audit(&mut st, caller, op, source_id, "ok", 0, 0);
                        json!({"ok": true, "status": "ok", "source_id": source_id})
                    }
                } else {
                    Self::push_audit(&mut st, caller, op, "", "invalid_input", 0, 0);
                    json!({"ok": false, "status": "invalid_input"})
                }
            }
            "set_source_health" => {
                let source_id = payload
                    .get("source_id")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let health_str = payload
                    .get("health")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let health = match health_str {
                    "healthy" => Some(SourceHealth::Healthy),
                    "unavailable" => Some(SourceHealth::Unavailable),
                    "timeout" => Some(SourceHealth::Timeout),
                    "corrupt" => Some(SourceHealth::Corrupt),
                    _ => None,
                };
                match (health, st.sources.get_mut(source_id)) {
                    (Some(h), Some(src)) => {
                        src.health = h;
                        Self::push_audit(&mut st, caller, op, source_id, "ok", 0, 0);
                        json!({"ok": true, "status": "ok", "source_id": source_id, "health": health_str})
                    }
                    _ => {
                        Self::push_audit(&mut st, caller, op, source_id, "invalid_input", 0, 0);
                        json!({"ok": false, "status": "invalid_input"})
                    }
                }
            }
            "set_peer_verified" => {
                if let Some(v) = payload.get("peer_verified").and_then(|v| v.as_bool()) {
                    st.peer_verified = v;
                    Self::push_audit(&mut st, caller, op, "", "ok", 0, 0);
                    json!({"ok": true, "status": "ok", "peer_verified": v})
                } else {
                    Self::push_audit(&mut st, caller, op, "", "invalid_input", 0, 0);
                    json!({"ok": false, "status": "invalid_input"})
                }
            }
            "set_policy" => {
                let principal = payload
                    .get("principal")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let active = payload
                    .get("active")
                    .and_then(|v| v.as_bool())
                    .unwrap_or(true);
                let ops_res = parse_strict_string_array(payload, "operations");
                let srcs_res = parse_strict_string_array(payload, "sources");
                match (is_valid_principal(principal), ops_res, srcs_res) {
                    (true, Ok(ops), Ok(sources))
                        if ops.iter().all(|o| VALID_OPERATIONS.contains(&o.as_str()))
                            && sources.iter().all(|s| VALID_SOURCES.contains(&s.as_str())) =>
                    {
                        let dedup_ops: Vec<String> = ops
                            .into_iter()
                            .collect::<BTreeSet<_>>()
                            .into_iter()
                            .collect();
                        let dedup_sources: Vec<String> = sources
                            .into_iter()
                            .collect::<BTreeSet<_>>()
                            .into_iter()
                            .collect();
                        let next_epoch = st
                            .policies
                            .get(principal)
                            .map(|p| p.grant_epoch + 1)
                            .unwrap_or(1);
                        st.policy_gen += 1;
                        let entry = PolicyEntry {
                            principal: principal.to_owned(),
                            operations: dedup_ops,
                            sources: dedup_sources,
                            grant_epoch: next_epoch,
                            active,
                        };
                        let eff =
                            format_epoch(&entry.principal, entry.grant_epoch, &entry.operations);
                        st.policies.insert(principal.to_owned(), entry);
                        st.issued_refs
                            .retain(|r| r.principal != principal || r.grant_epoch == next_epoch);
                        Self::push_audit(&mut st, caller, op, "", "ok", 0, 0);
                        json!({
                            "ok": true,
                            "status": "ok",
                            "principal": principal,
                            "active": active,
                            "grant_epoch": eff,
                            "policy_gen": st.policy_gen
                        })
                    }
                    _ => {
                        Self::push_audit(&mut st, caller, op, "", "invalid_input", 0, 0);
                        json!({"ok": false, "status": "invalid_input"})
                    }
                }
            }
            "seed_entries" => {
                let parsed_batch: Result<Vec<DictionaryEntry>, &'static str> = (|| {
                    let Some(arr) = payload.get("entries").and_then(|v| v.as_array()) else {
                        return Err("invalid_input");
                    };
                    if arr.len() > MAX_SEED_BATCH
                        || st.entries.len() + arr.len() > MAX_TOTAL_ENTRIES
                    {
                        return Err("invalid_input");
                    }
                    let mut existing: BTreeSet<String> =
                        st.entries.iter().map(|e| e.entry_id.clone()).collect();
                    let mut staged = Vec::with_capacity(arr.len());
                    for item in arr {
                        let entry: DictionaryEntry =
                            serde_json::from_value(item.clone()).map_err(|_| "invalid_input")?;
                        validate_entry(&entry).map_err(|_| "invalid_input")?;
                        if !existing.insert(entry.entry_id.clone()) {
                            return Err("invalid_input");
                        }
                        staged.push(entry);
                    }
                    Ok(staged)
                })();
                match parsed_batch {
                    Ok(staged) => {
                        let added = staged.len();
                        st.entries.extend(staged);
                        Self::push_audit(&mut st, caller, op, "", "ok", added, 0);
                        json!({"ok": true, "status": "ok", "added": added})
                    }
                    Err(code) => {
                        Self::push_audit(&mut st, caller, op, "", code, 0, 0);
                        json!({"ok": false, "status": code})
                    }
                }
            }
            "lookup" => {
                let version = payload
                    .get("version")
                    .and_then(|v| v.as_str())
                    .unwrap_or(ACS_LOOKUP_SCHEMA);
                let request_id = payload
                    .get("request_id")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let text = payload.get("text").and_then(|v| v.as_str()).unwrap_or("");
                let allow_remote = payload
                    .get("allow_remote")
                    .and_then(|v| v.as_bool())
                    .unwrap_or(false);
                let is_ime_composing = payload
                    .get("is_ime_composing")
                    .and_then(|v| v.as_bool())
                    .unwrap_or(false);
                let raw_keystroke_stream = payload
                    .get("raw_keystroke_stream")
                    .and_then(|v| v.as_bool())
                    .unwrap_or(false);

                if is_ime_composing || raw_keystroke_stream {
                    Self::push_audit(&mut st, caller, op, "", "ime_composition_rejected", 0, 0);
                    json!({
                        "version": version,
                        "request_id": request_id,
                        "status": "ime_composition_rejected",
                        "principal": caller,
                        "items": [],
                        "truncated": false
                    })
                } else {
                    match parse_optional_source(payload) {
                        Err(code) => {
                            Self::push_audit(&mut st, caller, op, "", code, 0, text.len());
                            json!({
                                "version": version,
                                "request_id": request_id,
                                "status": code,
                                "principal": caller,
                                "items": [],
                                "truncated": false
                            })
                        }
                        Ok(source) => Self::execute_lookup_core(
                            &mut st,
                            caller,
                            version,
                            request_id,
                            source,
                            text,
                            allow_remote,
                        ),
                    }
                }
            }
            "begin_lookup" => {
                let target_host = payload
                    .get("host_principal")
                    .and_then(|v| v.as_str())
                    .unwrap_or(caller);
                let version = payload
                    .get("version")
                    .and_then(|v| v.as_str())
                    .unwrap_or(ACS_LOOKUP_SCHEMA);
                let allow_remote = payload
                    .get("allow_remote")
                    .and_then(|v| v.as_bool())
                    .unwrap_or(false);
                let is_ime_composing = payload
                    .get("is_ime_composing")
                    .and_then(|v| v.as_bool())
                    .unwrap_or(false);
                let raw_keystroke_stream = payload
                    .get("raw_keystroke_stream")
                    .and_then(|v| v.as_bool())
                    .unwrap_or(false);
                let focus_window_id = payload
                    .get("focus_window_id")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let request_id = payload
                    .get("request_id")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let text = payload.get("text").and_then(|v| v.as_str()).unwrap_or("");

                if target_host != caller {
                    Self::push_audit(&mut st, caller, op, "", "unauthorized", 0, 0);
                    json!({
                        "ok": false,
                        "status": "unauthorized",
                        "error": "cross_host_session_forbidden",
                        "items": []
                    })
                } else if allow_remote {
                    Self::push_audit(&mut st, caller, op, "", "remote_lookup_forbidden", 0, text.len());
                    json!({
                        "ok": false,
                        "status": "remote_lookup_forbidden",
                        "principal": caller,
                        "panel_open": false,
                        "steals_focus": false,
                        "host_intact": true,
                        "items": []
                    })
                } else if is_ime_composing || raw_keystroke_stream {
                    Self::push_audit(&mut st, caller, op, "", "ime_composition_rejected", 0, 0);
                    json!({
                        "ok": false,
                        "status": "ime_composition_rejected",
                        "principal": caller,
                        "steals_focus": false,
                        "host_intact": true,
                        "items": []
                    })
                } else if !st.peer_verified {
                    Self::push_audit(&mut st, caller, op, "", "peer_unverified", 0, 0);
                    json!({
                        "ok": false,
                        "status": "peer_unverified",
                        "principal": caller,
                        "panel_open": false,
                        "steals_focus": false,
                        "host_intact": true,
                        "items": []
                    })
                } else if let Some(policy) = st
                    .policies
                    .get(caller)
                    .cloned()
                    .filter(|p| p.active && p.operations.iter().any(|o| o == "lookup"))
                {
                    match parse_optional_source(payload) {
                        Err(code) => {
                            Self::push_audit(&mut st, caller, op, "", code, 0, text.len());
                            json!({"ok": false, "status": code, "items": []})
                        }
                        Ok(opt_src) => {
                            let source_id = opt_src
                                .filter(|s| !s.trim().is_empty())
                                .map(|s| s.trim().to_owned())
                                .unwrap_or_else(|| {
                                    if version == KNOWLEDGE_CONTRACT_VERSION {
                                        "autojade".to_owned()
                                    } else if contains_han(text) {
                                        "zh-reference".to_owned()
                                    } else {
                                        "en-zh".to_owned()
                                    }
                                });
                            if !VALID_SOURCES.contains(&source_id.as_str()) {
                                Self::push_audit(&mut st, caller, op, "", "invalid_input", 0, text.len());
                                json!({"ok": false, "status": "invalid_input", "items": []})
                            } else if !contract_version_valid_for_source(version, Some(&source_id)) {
                                Self::push_audit(&mut st, caller, op, &source_id, "version_mismatch", 0, text.len());
                                json!({"ok": false, "status": "version_mismatch", "items": []})
                            } else if !policy.sources.iter().any(|s| s == &source_id) {
                                Self::push_audit(&mut st, caller, op, &source_id, "unauthorized", 0, text.len());
                                json!({"ok": false, "status": "unauthorized", "items": []})
                            } else if !is_safe_opaque_id(focus_window_id, 64)
                                || !is_safe_opaque_id(request_id, MAX_REQUEST_ID_BYTES)
                                || text.contains('\0')
                                || text.len() > MAX_QUERY_BYTES
                                || text.trim().is_empty()
                            {
                                Self::push_audit(&mut st, caller, op, &source_id, "invalid_input", 0, text.len());
                                json!({"ok": false, "status": "invalid_input", "items": []})
                            } else {
                                let sess = st.sessions.entry(caller.to_owned()).or_insert_with(|| {
                                    HostPanelSession {
                                        host_principal: caller.to_owned(),
                                        focus_window_id: focus_window_id.to_owned(),
                                        restored_focus_window_id: None,
                                        panel_open: false,
                                        steals_focus: false,
                                        degraded: false,
                                        host_intact: true,
                                        selection_seq: 0,
                                        active_request_id: None,
                                        active_source_id: None,
                                        last_status: "idle".to_owned(),
                                        displayed_item_ids: vec![],
                                        displayed_selection_seq: 0,
                                        pending: None,
                                        superseded_count: 0,
                                        dropped_stale_count: 0,
                                    }
                                });
                                if sess.pending.is_some() {
                                    sess.superseded_count += 1;
                                }
                                sess.selection_seq += 1;
                                let seq = sess.selection_seq;
                                sess.focus_window_id = focus_window_id.to_owned();
                                sess.restored_focus_window_id = None;
                                sess.panel_open = true;
                                sess.steals_focus = false;
                                sess.host_intact = true;
                                sess.active_request_id = Some(request_id.to_owned());
                                sess.active_source_id = Some(source_id.clone());
                                sess.last_status = "pending".to_owned();
                                sess.pending = Some(PendingQuery {
                                    request_id: request_id.to_owned(),
                                    selection_seq: seq,
                                    source_id: source_id.clone(),
                                    grant_epoch: policy.grant_epoch,
                                });
                                let sup = sess.superseded_count;
                                Self::push_audit(&mut st, caller, op, &source_id, "ok", 0, text.len());
                                json!({
                                    "ok": true,
                                    "status": "pending",
                                    "principal": caller,
                                    "request_id": request_id,
                                    "source": source_id,
                                    "selection_seq": seq,
                                    "panel_open": true,
                                    "steals_focus": false,
                                    "host_intact": true,
                                    "superseded_count": sup
                                })
                            }
                        }
                    }
                } else {
                    Self::push_audit(&mut st, caller, op, "", "unauthorized", 0, 0);
                    json!({"ok": false, "status": "unauthorized", "items": []})
                }
            }
            "complete_lookup" => {
                let target_host = payload
                    .get("host_principal")
                    .and_then(|v| v.as_str())
                    .unwrap_or(caller);
                let request_id = payload
                    .get("request_id")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let selection_seq_opt = payload.get("selection_seq").and_then(|v| v.as_u64());
                let text = payload.get("text").and_then(|v| v.as_str()).unwrap_or("");
                let version = payload
                    .get("version")
                    .and_then(|v| v.as_str())
                    .unwrap_or(ACS_LOOKUP_SCHEMA);
                let allow_remote = payload
                    .get("allow_remote")
                    .and_then(|v| v.as_bool())
                    .unwrap_or(false);

                if target_host != caller {
                    Self::push_audit(&mut st, caller, op, "", "unauthorized", 0, 0);
                    json!({"ok": false, "status": "unauthorized", "items": []})
                } else if allow_remote {
                    Self::push_audit(&mut st, caller, op, "", "remote_lookup_forbidden", 0, text.len());
                    json!({
                        "ok": false,
                        "status": "remote_lookup_forbidden",
                        "principal": caller,
                        "dropped_stale_result": false,
                        "items": []
                    })
                } else if let Some(selection_seq) = selection_seq_opt {
                    let Some(sess_snapshot) = st.sessions.get(caller).cloned() else {
                        Self::push_audit(&mut st, caller, op, "", "cancelled", 0, text.len());
                        return self.finish_write(
                            &st,
                            quarantined,
                            json!({
                                "ok": false,
                                "status": "cancelled",
                                "dropped_stale_result": true,
                                "items": []
                            }),
                        );
                    };
                    // P0-1 fix: if `pending` is already None (duplicate completion after success), drop cleanly!
                    let is_stale = !sess_snapshot.panel_open
                        || sess_snapshot.pending.is_none()
                        || selection_seq != sess_snapshot.selection_seq
                        || sess_snapshot.active_request_id.as_deref() != Some(request_id);

                    if is_stale {
                        if let Some(sess) = st.sessions.get_mut(caller) {
                            sess.dropped_stale_count += 1;
                        }
                        Self::push_audit(&mut st, caller, op, "", "cancelled", 0, text.len());
                        json!({
                            "ok": true,
                            "status": "cancelled",
                            "principal": caller,
                            "dropped_stale_result": true,
                            "current_selection_seq": sess_snapshot.selection_seq,
                            "items": []
                        })
                    } else if !st.peer_verified {
                        // P1-5 fix: peer_verified=false in-flight closes panel, clears pending/items, does not advance displayed_selection_seq
                        if let Some(sess) = st.sessions.get_mut(caller) {
                            sess.pending = None;
                            sess.panel_open = false;
                            sess.degraded = true;
                            sess.host_intact = true;
                            sess.displayed_item_ids.clear();
                            sess.last_status = "peer_unverified".to_owned();
                        }
                        Self::push_audit(&mut st, caller, op, "", "peer_unverified", 0, text.len());
                        json!({
                            "ok": false,
                            "status": "peer_unverified",
                            "principal": caller,
                            "panel_open": false,
                            "dropped_stale_result": false,
                            "degraded": true,
                            "host_intact": true,
                            "items": []
                        })
                    } else {
                        let pending = sess_snapshot.pending.unwrap();
                        let policy_valid = st
                            .policies
                            .get(caller)
                            .map(|p| {
                                p.active
                                    && p.grant_epoch == pending.grant_epoch
                                    && p.operations.iter().any(|o| o == "lookup")
                                    && p.sources.iter().any(|s| s == &pending.source_id)
                            })
                            .unwrap_or(false);

                        if !policy_valid {
                            if let Some(sess) = st.sessions.get_mut(caller) {
                                sess.pending = None;
                                sess.displayed_item_ids.clear();
                                sess.last_status = "stale_reference".to_owned();
                                sess.dropped_stale_count += 1;
                            }
                            Self::push_audit(
                                &mut st,
                                caller,
                                op,
                                &pending.source_id,
                                "stale_reference",
                                0,
                                text.len(),
                            );
                            json!({
                                "ok": false,
                                "status": "stale_reference",
                                "principal": caller,
                                "dropped_stale_result": true,
                                "items": []
                            })
                        } else {
                            let res = Self::execute_lookup_core(
                                &mut st,
                                caller,
                                version,
                                request_id,
                                Some(&pending.source_id),
                                text,
                                allow_remote,
                            );
                            let status = res
                                .get("status")
                                .and_then(|v| v.as_str())
                                .unwrap_or("source_unavailable")
                                .to_owned();
                            let item_ids: Vec<String> = res
                                .get("items")
                                .and_then(|v| v.as_array())
                                .map(|arr| {
                                    arr.iter()
                                        .filter_map(|x| {
                                            x.get("entry_id")
                                                .and_then(|id| id.as_str())
                                                .map(str::to_owned)
                                        })
                                        .collect()
                                })
                                .unwrap_or_default();
                            let degraded = matches!(
                                status.as_str(),
                                "source_unavailable" | "timeout" | "peer_unverified"
                            );
                            if let Some(sess) = st.sessions.get_mut(caller) {
                                sess.pending = None;
                                sess.last_status = status.clone();
                                sess.degraded = degraded;
                                sess.host_intact = true;
                                sess.displayed_item_ids = item_ids;
                                if status == "ok" || status == "not_found" {
                                    sess.displayed_selection_seq = selection_seq;
                                }
                            }
                            json!({
                                "ok": status == "ok",
                                "status": status,
                                "principal": caller,
                                "dropped_stale_result": false,
                                "degraded": degraded,
                                "host_intact": true,
                                "selection_seq": selection_seq,
                                "items": res.get("items").cloned().unwrap_or_else(|| json!([])),
                                "lookup": res
                            })
                        }
                    }
                } else {
                    Self::push_audit(&mut st, caller, op, "", "invalid_input", 0, 0);
                    json!({"ok": false, "status": "invalid_input", "items": []})
                }
            }
            "dismiss_panel" => {
                let target_host = payload
                    .get("host_principal")
                    .and_then(|v| v.as_str())
                    .unwrap_or(caller);
                if target_host != caller {
                    Self::push_audit(&mut st, caller, op, "", "unauthorized", 0, 0);
                    json!({"ok": false, "status": "unauthorized"})
                } else {
                    let restored = if let Some(sess) = st.sessions.get_mut(caller) {
                        if sess.pending.is_some() {
                            sess.superseded_count += 1;
                        }
                        sess.panel_open = false;
                        sess.pending = None;
                        sess.active_request_id = None;
                        sess.displayed_item_ids.clear();
                        sess.last_status = "dismissed".to_owned();
                        sess.restored_focus_window_id = Some(sess.focus_window_id.clone());
                        sess.restored_focus_window_id.clone()
                    } else {
                        None
                    };
                    Self::push_audit(&mut st, caller, op, "", "ok", 0, 0);
                    json!({
                        "ok": true,
                        "status": "ok",
                        "principal": caller,
                        "panel_open": false,
                        "steals_focus": false,
                        "restored_focus_window_id": restored
                    })
                }
            }
            "reveal" => {
                let version = payload
                    .get("version")
                    .and_then(|v| v.as_str())
                    .unwrap_or(KNOWLEDGE_CONTRACT_VERSION);
                let request_id = payload
                    .get("request_id")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let grant_epoch = payload
                    .get("grant_epoch")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let item_id = payload.get("item_id").and_then(|v| v.as_str()).unwrap_or("");
                let resource_id = payload
                    .get("resource_id")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let resource_version = payload
                    .get("resource_version")
                    .and_then(|v| v.as_str())
                    .unwrap_or("");
                let locator = payload.get("locator").and_then(|v| v.as_str()).unwrap_or("");

                if !st.peer_verified {
                    Self::push_audit(&mut st, caller, op, "", "peer_unverified", 0, 0);
                    json!({"ok": false, "status": "peer_unverified", "principal": caller})
                } else {
                    match parse_optional_source(payload) {
                        Err(code) => {
                            Self::push_audit(&mut st, caller, op, "", code, 0, 0);
                            json!({"ok": false, "status": code, "principal": caller})
                        }
                        Ok(None) => {
                            Self::push_audit(&mut st, caller, op, "", "invalid_input", 0, 0);
                            json!({"ok": false, "status": "invalid_input", "principal": caller})
                        }
                        Ok(Some(source)) if !VALID_SOURCES.contains(&source) => {
                            Self::push_audit(&mut st, caller, op, "", "invalid_input", 0, 0);
                            json!({"ok": false, "status": "invalid_input", "principal": caller})
                        }
                        Ok(Some(source)) => {
                            let Some(policy) = st.policies.get(caller).cloned().filter(|p| p.active) else {
                                Self::push_audit(&mut st, caller, op, source, "unauthorized", 0, 0);
                                return self.finish_write(&st, quarantined, json!({"ok": false, "status": "unauthorized", "principal": caller}));
                            };
                            if !policy.operations.iter().any(|o| o == "reveal")
                                || !policy.sources.iter().any(|s| s == source)
                            {
                                Self::push_audit(&mut st, caller, op, source, "unauthorized", 0, 0);
                                json!({"ok": false, "status": "unauthorized", "principal": caller})
                            } else if !contract_version_valid_for_source(version, Some(source)) {
                                Self::push_audit(&mut st, caller, op, source, "version_mismatch", 0, 0);
                                json!({"ok": false, "status": "version_mismatch", "principal": caller})
                            } else if !is_safe_opaque_id(request_id, MAX_REQUEST_ID_BYTES)
                                || !is_safe_opaque_id(item_id, 128)
                                || !is_safe_opaque_id(resource_id, 128)
                                || !is_safe_opaque_id(resource_version, 128)
                                || !is_safe_opaque_id(locator, 128)
                                || grant_epoch.is_empty()
                            {
                                Self::push_audit(&mut st, caller, op, source, "invalid_input", 0, 0);
                                json!({"ok": false, "status": "invalid_input", "principal": caller})
                            } else if let Some(src_meta) = st.sources.get(source).cloned() {
                                match src_meta.health {
                                    SourceHealth::Unavailable | SourceHealth::Corrupt => {
                                        Self::push_audit(&mut st, caller, op, source, "source_unavailable", 0, 0);
                                        json!({"ok": false, "status": "source_unavailable", "principal": caller})
                                    }
                                    SourceHealth::Timeout => {
                                        Self::push_audit(&mut st, caller, op, source, "timeout", 0, 0);
                                        json!({"ok": false, "status": "timeout", "principal": caller})
                                    }
                                    SourceHealth::Healthy => {
                                        let expected_epoch = format_epoch(
                                            &policy.principal,
                                            policy.grant_epoch,
                                            &policy.operations,
                                        );
                                        let version_matches = src_meta.resource_id == resource_id
                                            && src_meta.resource_version == resource_version;
                                        let matched = version_matches
                                            && grant_epoch == expected_epoch
                                            && st.issued_refs.iter().any(|r| {
                                                r.principal == caller
                                                    && r.source_id == source
                                                    && r.grant_epoch == policy.grant_epoch
                                                    && r.item_id == item_id
                                                    && r.resource_id == resource_id
                                                    && r.resource_version == resource_version
                                                    && r.locator == locator
                                            });
                                        if !matched {
                                            Self::push_audit(&mut st, caller, op, source, "stale_reference", 0, 0);
                                            json!({"ok": false, "status": "stale_reference", "principal": caller})
                                        } else {
                                            Self::push_audit(&mut st, caller, op, source, "ok", 1, 0);
                                            json!({
                                                "ok": true,
                                                "status": "ok",
                                                "principal": caller,
                                                "request_id": request_id,
                                                "source": source,
                                                "item_id": item_id,
                                                "viewport_visible": true
                                            })
                                        }
                                    }
                                }
                            } else {
                                Self::push_audit(&mut st, caller, op, source, "source_unavailable", 0, 0);
                                json!({"ok": false, "status": "source_unavailable", "principal": caller})
                            }
                        }
                    }
                }
            }
            _ => {
                // P1-4 fix: NEVER write untrusted `op` string into audit!
                Self::push_audit(&mut st, caller, "unknown_op", "", "invalid_input", 0, 0);
                json!({"ok": false, "status": "invalid_input", "error": "unknown_op"})
            }
        };

        self.save_atomic(&st)?;
        if quarantined {
            if let Some(obj) = resp.as_object_mut() {
                obj.insert("quarantined_corrupt_state".to_owned(), Value::Bool(true));
            }
        }
        Ok(resp)
    }

    fn finish_write(
        &self,
        st: &LookupState,
        quarantined: bool,
        mut resp: Value,
    ) -> Result<Value, String> {
        self.save_atomic(st)?;
        if quarantined {
            if let Some(obj) = resp.as_object_mut() {
                obj.insert("quarantined_corrupt_state".to_owned(), Value::Bool(true));
            }
        }
        Ok(resp)
    }
}

fn arg_val(args: &[String], flag: &str) -> Option<String> {
    args.windows(2)
        .find(|w| w[0] == flag)
        .map(|w| w[1].clone())
}

pub fn run_lookup_op_cli(args: &[String]) -> Result<(), String> {
    let op = arg_val(args, "--acs-lookup-op").ok_or("missing --acs-lookup-op")?;
    let state_dir = arg_val(args, "--state-dir").ok_or("missing --state-dir")?;
    let caller = arg_val(args, "--caller").unwrap_or_else(|| "desktop-host".to_owned());
    let payload_str = arg_val(args, "--payload").unwrap_or_else(|| "{}".to_owned());
    let payload: Value =
        serde_json::from_str(&payload_str).map_err(|e| format!("invalid --payload JSON: {e}"))?;
    let svc = LookupService::new(state_dir);
    let out = svc.dispatch(&op, &caller, &payload)?;
    println!(
        "{}",
        serde_json::to_string(&out).map_err(|e| e.to_string())?
    );
    Ok(())
}

pub fn run_lookup_verify_cli(args: &[String]) -> Result<(), String> {
    let state_dir = arg_val(args, "--state-dir").ok_or("missing --state-dir")?;
    let svc = LookupService::new(state_dir);
    let r1 = svc.dispatch(
        "lookup",
        "018-book-reader",
        &json!({"version": FPACK_CONTRACT_VERSION, "request_id": "v-1", "text": "rust"}),
    )?;
    if r1["status"] != "ok" {
        return Err(format!("self-verify en-zh failed: {r1}"));
    }
    let r2 = svc.dispatch(
        "lookup",
        "auto-input",
        &json!({"version": FPACK_CONTRACT_VERSION, "request_id": "v-2", "text": "星"}),
    )?;
    if r2["status"] != "ok" || r2["source"] != "zh-reference" {
        return Err(format!("self-verify zh-reference failed: {r2}"));
    }
    println!(
        "{}",
        json!({"ok": true, "schema": ACS_LOOKUP_SCHEMA, "verified": ["en-zh", "zh-reference"]})
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    fn temp_dir(tag: &str) -> PathBuf {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let dir = std::env::temp_dir().join(format!("acs_lookup_test_{tag}_{nanos}"));
        let _ = fs::create_dir_all(&dir);
        dir
    }

    #[test]
    fn acs_lookup_offline_sources_and_fault_isolation() {
        let dir = temp_dir("fault");
        let svc = LookupService::new(&dir);
        let r = svc
            .dispatch(
                "lookup",
                "018-book-reader",
                &json!({"version": FPACK_CONTRACT_VERSION, "request_id": "r1", "text": "rust", "claimed_principal": "auto-input"}),
            )
            .unwrap();
        assert_eq!(r["status"], "ok");
        assert_eq!(r["principal"], "018-book-reader");
        assert_eq!(r["source"], "en-zh");

        // Break zh-reference; en-zh must keep working
        svc.dispatch(
            "set_source_health",
            "desktop-host",
            &json!({"source_id": "zh-reference", "health": "unavailable"}),
        )
        .unwrap();
        let r_zh = svc
            .dispatch(
                "lookup",
                "auto-input",
                &json!({"version": FPACK_CONTRACT_VERSION, "request_id": "r2", "text": "星"}),
            )
            .unwrap();
        assert_eq!(r_zh["status"], "source_unavailable");
        assert_eq!(r_zh["items"].as_array().unwrap().len(), 0);

        let r_en = svc
            .dispatch(
                "lookup",
                "auto-input",
                &json!({"version": FPACK_CONTRACT_VERSION, "request_id": "r3", "text": "kernel"}),
            )
            .unwrap();
        assert_eq!(r_en["status"], "ok");
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_lookup_dual_host_selection_switch_and_duplicate_complete_safe() {
        let dir = temp_dir("dual");
        let svc = LookupService::new(&dir);
        let b1 = svc
            .dispatch(
                "begin_lookup",
                "018-book-reader",
                &json!({"focus_window_id": "reader-win-1", "request_id": "req-1", "text": "rust"}),
            )
            .unwrap();
        assert_eq!(b1["selection_seq"], 1);
        assert_eq!(b1["steals_focus"], false);

        // Switch selection before req-1 finishes
        let b2 = svc
            .dispatch(
                "begin_lookup",
                "018-book-reader",
                &json!({"focus_window_id": "reader-win-1", "request_id": "req-2", "text": "kernel"}),
            )
            .unwrap();
        assert_eq!(b2["selection_seq"], 2);

        // Late req-1 completion must be dropped
        let late = svc
            .dispatch(
                "complete_lookup",
                "018-book-reader",
                &json!({"request_id": "req-1", "selection_seq": 1, "text": "rust"}),
            )
            .unwrap();
        assert_eq!(late["dropped_stale_result"], true);

        // Current req-2 succeeds
        let cur = svc
            .dispatch(
                "complete_lookup",
                "018-book-reader",
                &json!({"request_id": "req-2", "selection_seq": 2, "text": "kernel"}),
            )
            .unwrap();
        assert_eq!(cur["ok"], true);
        assert_eq!(cur["dropped_stale_result"], false);

        // P0-1: Duplicate req-2 completion must be dropped with ZERO wipe of live items
        let dup = svc
            .dispatch(
                "complete_lookup",
                "018-book-reader",
                &json!({"request_id": "req-2", "selection_seq": 2, "text": "kernel"}),
            )
            .unwrap();
        assert_eq!(dup["dropped_stale_result"], true);
        let hs = svc
            .dispatch("get_host_state", "018-book-reader", &json!({}))
            .unwrap();
        assert_eq!(hs["session"]["displayed_item_ids"], json!(["en-zh:kernel"]));

        // P0-2: AutoInput rejects IME composing on BOTH begin_lookup and direct lookup
        let ime1 = svc
            .dispatch(
                "begin_lookup",
                "auto-input",
                &json!({"focus_window_id": "ime-win-1", "request_id": "ime-1", "text": "x", "is_ime_composing": true}),
            )
            .unwrap();
        assert_eq!(ime1["status"], "ime_composition_rejected");
        let ime2 = svc
            .dispatch(
                "lookup",
                "auto-input",
                &json!({"version": ACS_LOOKUP_SCHEMA, "request_id": "ime-2", "text": "rust", "is_ime_composing": true}),
            )
            .unwrap();
        assert_eq!(ime2["status"], "ime_composition_rejected");

        // Dismiss clears displayed_item_ids and restores exact focus window
        let dis = svc
            .dispatch("dismiss_panel", "018-book-reader", &json!({}))
            .unwrap();
        assert_eq!(dis["restored_focus_window_id"], "reader-win-1");
        let hs2 = svc
            .dispatch("get_host_state", "018-book-reader", &json!({}))
            .unwrap();
        assert_eq!(hs2["session"]["displayed_item_ids"], json!([]));
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn acs_lookup_reveal_epoch_health_and_zero_content_audit() {
        let dir = temp_dir("reveal");
        let svc = LookupService::new(&dir);
        let lk = svc
            .dispatch(
                "lookup",
                "018-book-reader",
                &json!({"version": KNOWLEDGE_CONTRACT_VERSION, "request_id": "k-1", "source": "autojade", "text": "深度导航"}),
            )
            .unwrap();
        assert_eq!(lk["status"], "ok");
        let epoch = lk["grant_epoch"].as_str().unwrap().to_owned();
        let item = &lk["items"][0];

        // P1-1: Source unavailable must block reveal
        svc.dispatch(
            "set_source_health",
            "desktop-host",
            &json!({"source_id": "autojade", "health": "unavailable"}),
        )
        .unwrap();
        let rev_down = svc
            .dispatch(
                "reveal",
                "018-book-reader",
                &json!({
                    "version": KNOWLEDGE_CONTRACT_VERSION,
                    "request_id": "k-down",
                    "source": "autojade",
                    "grant_epoch": epoch,
                    "item_id": item["item_id"],
                    "resource_id": item["source"]["resource_id"],
                    "resource_version": item["source"]["resource_version"],
                    "locator": item["source"]["locator"],
                }),
            )
            .unwrap();
        assert_eq!(rev_down["status"], "source_unavailable");

        svc.dispatch(
            "set_source_health",
            "desktop-host",
            &json!({"source_id": "autojade", "health": "healthy"}),
        )
        .unwrap();
        let rev_ok = svc
            .dispatch(
                "reveal",
                "018-book-reader",
                &json!({
                    "version": KNOWLEDGE_CONTRACT_VERSION,
                    "request_id": "k-2",
                    "source": "autojade",
                    "grant_epoch": epoch,
                    "item_id": item["item_id"],
                    "resource_id": item["source"]["resource_id"],
                    "resource_version": item["source"]["resource_version"],
                    "locator": item["source"]["locator"],
                }),
            )
            .unwrap();
        assert_eq!(rev_ok["status"], "ok");

        // P1-4: Unknown op never leaks into audit
        let unk = svc
            .dispatch("/secret/path/leak", "018-book-reader", &json!({}))
            .unwrap();
        assert_eq!(unk["status"], "invalid_input");

        // P0-4: Non-admin cannot call status or get_audit
        assert_eq!(
            svc.dispatch("status", "attacker-app", &json!({})).unwrap()["status"],
            "unauthorized"
        );
        assert_eq!(
            svc.dispatch("get_audit", "018-book-reader", &json!({})).unwrap()["status"],
            "unauthorized"
        );

        let audit = svc
            .dispatch("get_audit", "desktop-host", &json!({}))
            .unwrap();
        let audit_str = serde_json::to_string(&audit).unwrap();
        assert!(!audit_str.contains("深度导航"));
        assert!(!audit_str.contains("铁锈"));
        assert!(!audit_str.contains("/secret/path/leak"));
        let _ = fs::remove_dir_all(&dir);
    }
}
