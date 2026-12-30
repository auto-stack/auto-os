//! PLAN-138 (ACS-15): Brick Naming Migration Registry, Dual-Name Alias
//! Resolver & AutoOS Repository Compatibility/Residual Auditor (`acs.brick-migration/1`).
//!
//! Design invariants (Design 11 `#brick` & Roadmap ACS-15 §1-§4):
//! - Canonical 6-Brick catalog: `notes-brick`, `download-brick`, `todo-brick`,
//!   `install-brick`, `lookup-brick`, and pre-release unified `sticker-brick`.
//! - Both canonical Brick names and legacy `fp` package names (`notesfp`,
//!   `downloadsfp`, `workitemsfp`, `installfp`, `lookupfp`) resolve to the exact
//!   same canonical descriptor (`resolved_via_legacy_alias`).
//! - Existing wire protocols (`*.fpack/1`, `quick-lookup.fpack/1`, `/api/fp/`,
//!   `auto.install/1`, `acs.stickers/1`) remain 100% compatible — NEVER
//!   introduce `.brick/1` wire protocols!
//! - All 6 legacy `scripts/fp_provision_*.{ps1,py,sh}` scripts stay preserved
//!   alongside Brick-named forwarding entrypoints (`scripts/brick_provision_downloads_policy.py`).

use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::fmt;
use std::io::ErrorKind;
use std::path::{Component, Path, PathBuf};

pub const ACS_BRICK_MIGRATION_CONTRACT: &str = "acs.brick-migration/1";
const MAX_ID_LEN: usize = 64;
const MAX_SCAN_FILE_BYTES: u64 = 1024 * 1024; // 1 MiB per scanned text file

pub const LEGACY_PROVISION_SCRIPTS: &[&str] = &[
    "scripts/fp_provision_downloads_policy.py",
    "scripts/fp_provision_downloads_policy.ps1",
    "scripts/fp_provision_policy.sh",
    "scripts/fp_provision_policy.ps1",
    "scripts/fp_provision_work_items_policy.sh",
    "scripts/fp_provision_work_items_policy.ps1",
];

pub const BRICK_WRAPPER_SCRIPTS: &[&str] = &[
    "scripts/brick_provision_downloads_policy.py",
];

pub const COMPAT_COMM_SPECS: &[&str] = &[
    "docs/specs/communication/featurepack-v0.md",
    "docs/specs/communication/downloads-featurepack-hosting.md",
    "docs/specs/communication/quick-lookup-featurepack.md",
    "docs/specs/communication/work-items-featurepack-hosting.md",
];

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CrossRepoMigrationStatus {
    UnifiedPreRelease,
    ProductRepoMigrated,
    AutoOsBridgeReadyProductRepoPending,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct BrickDescriptor {
    pub brick_package: String,
    pub display_name: String,
    pub legacy_package: Option<String>,
    pub provider_repo: String,
    pub consumers: Vec<String>,
    pub wire_protocol: String,
    pub preserved_behavior: String,
    pub cross_repo_status: CrossRepoMigrationStatus,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct BrickResolution {
    pub contract: String,
    pub requested_name: String,
    pub resolved_via_legacy_alias: bool,
    pub brick: BrickDescriptor,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ForbiddenProtocolViolation {
    pub rel_path: String,
    pub line: usize,
    pub token: String,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct RepoBrickAuditReport {
    pub contract: String,
    pub ok: bool,
    pub catalog_bricks_count: usize,
    pub legacy_scripts_expected: usize,
    pub legacy_scripts_preserved: Vec<String>,
    pub legacy_scripts_missing: Vec<String>,
    pub brick_wrappers_present: Vec<String>,
    pub brick_wrappers_missing: Vec<String>,
    pub compat_comm_specs_present: Vec<String>,
    pub compat_comm_specs_missing: Vec<String>,
    pub wire_protocol_compat_refs: usize,
    pub forbidden_brick_v1_violations: Vec<ForbiddenProtocolViolation>,
    pub migrated_product_repos: Vec<String>,
    pub pending_external_product_repos: Vec<String>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "code", rename_all = "snake_case")]
pub enum BrickMigrationError {
    InvalidIdentifier { detail: String },
    UnknownBrick { name: String },
    ForbiddenProtocol { protocol: String },
    PathViolation { detail: String },
    AuditFailed { detail: String },
    IoError { detail: String },
}

impl BrickMigrationError {
    pub fn error_code(&self) -> &'static str {
        match self {
            BrickMigrationError::InvalidIdentifier { .. } => "invalid_identifier",
            BrickMigrationError::UnknownBrick { .. } => "unknown_brick",
            BrickMigrationError::ForbiddenProtocol { .. } => "forbidden_protocol",
            BrickMigrationError::PathViolation { .. } => "path_violation",
            BrickMigrationError::AuditFailed { .. } => "audit_failed",
            BrickMigrationError::IoError { .. } => "io_error",
        }
    }
}

impl fmt::Display for BrickMigrationError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.error_code())
    }
}

impl std::error::Error for BrickMigrationError {}

fn validate_name(raw: &str) -> Result<String, BrickMigrationError> {
    if raw.is_empty()
        || raw.len() > MAX_ID_LEN
        || raw == "."
        || raw == ".."
        || raw.contains("..")
        || !raw
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
    {
        return Err(BrickMigrationError::InvalidIdentifier {
            detail: format!("name must be 1..={MAX_ID_LEN} ASCII [A-Za-z0-9._-] without '.'/'..'"),
        });
    }
    Ok(raw.to_string())
}

/// Authoritative 6-Brick catalog aligned with Design 11 `#brick` & Roadmap ACS-15.
pub fn canonical_brick_catalog() -> Vec<BrickDescriptor> {
    vec![
        BrickDescriptor {
            brick_package: "notes-brick".to_string(),
            display_name: "Notes Brick".to_string(),
            legacy_package: Some("notesfp".to_string()),
            provider_repo: "auto-notes".to_string(),
            consumers: vec!["018-book-reader".to_string()],
            wire_protocol: "notes.fpack/1".to_string(),
            preserved_behavior: "Edit, save, and read back by book without duplicate excerpts".to_string(),
            cross_repo_status: CrossRepoMigrationStatus::ProductRepoMigrated,
        },
        BrickDescriptor {
            brick_package: "download-brick".to_string(),
            display_name: "Download Brick".to_string(),
            legacy_package: Some("downloadsfp".to_string()),
            provider_repo: "auto-get".to_string(),
            consumers: vec![
                "027-file-manager".to_string(),
                "auto-scape".to_string(),
                "acs-studio".to_string(),
            ],
            wire_protocol: "downloads.fpack/1".to_string(),
            preserved_behavior: "Submit, track progress, reveal files; AutoScape native client shares same task".to_string(),
            cross_repo_status: CrossRepoMigrationStatus::ProductRepoMigrated,
        },
        BrickDescriptor {
            brick_package: "todo-brick".to_string(),
            display_name: "Todo Brick".to_string(),
            legacy_package: Some("workitemsfp".to_string()),
            provider_repo: "auto-todo".to_string(),
            consumers: vec!["015-notes".to_string(), "016-calendar".to_string()],
            wire_protocol: "work-items.fpack/1".to_string(),
            preserved_behavior: "Both action-item and schedule views available with unchanged permission scope".to_string(),
            cross_repo_status: CrossRepoMigrationStatus::ProductRepoMigrated,
        },
        BrickDescriptor {
            brick_package: "install-brick".to_string(),
            display_name: "Install Brick".to_string(),
            legacy_package: Some("installfp".to_string()),
            provider_repo: "auto-man".to_string(),
            consumers: vec!["embedded-host".to_string()],
            wire_protocol: "auto.install/1".to_string(),
            preserved_behavior: "Search, read-only permissions, and user install confirmation preserved".to_string(),
            cross_repo_status: CrossRepoMigrationStatus::AutoOsBridgeReadyProductRepoPending,
        },
        BrickDescriptor {
            brick_package: "lookup-brick".to_string(),
            display_name: "Lookup Brick".to_string(),
            legacy_package: Some("lookupfp".to_string()),
            provider_repo: "auto-lookup".to_string(),
            consumers: vec!["018-book-reader".to_string(), "auto-input".to_string()],
            wire_protocol: "quick-lookup.fpack/1".to_string(),
            preserved_behavior: "Selection, definition, source consistency, and focus restoration on close".to_string(),
            cross_repo_status: CrossRepoMigrationStatus::AutoOsBridgeReadyProductRepoPending,
        },
        BrickDescriptor {
            brick_package: "sticker-brick".to_string(),
            display_name: "Sticker Brick".to_string(),
            legacy_package: None,
            provider_repo: "auto-os".to_string(),
            consumers: vec!["auto-input".to_string(), "017-chat".to_string()],
            wire_protocol: "acs.stickers/1".to_string(),
            preserved_behavior: "Unified pre-release as Brick; offline GIF association & ACS-06 shared original handoff".to_string(),
            cross_repo_status: CrossRepoMigrationStatus::UnifiedPreRelease,
        },
    ]
}

/// Validates a wire protocol string is compatible and NOT a forbidden `.brick/*` protocol.
pub fn validate_wire_protocol_compat(protocol: &str) -> Result<(), BrickMigrationError> {
    if protocol.is_empty()
        || protocol != protocol.trim()
        || protocol.len() > 64
        || protocol.chars().any(|c| c.is_control() || c.is_whitespace())
    {
        return Err(BrickMigrationError::InvalidIdentifier {
            detail: "invalid wire protocol (no empty, whitespace, or control chars)".to_string(),
        });
    }
    if protocol.to_ascii_lowercase().contains(".brick/") {
        return Err(BrickMigrationError::ForbiddenProtocol {
            protocol: protocol.to_string(),
        });
    }
    Ok(())
}

/// Resolves either a canonical Brick package name (`notes-brick`) or a legacy
/// FeaturePack UI package name (`notesfp`) to the identical canonical descriptor.
pub fn resolve_brick_name(raw_name: &str) -> Result<BrickResolution, BrickMigrationError> {
    let name = validate_name(raw_name)?;
    for brick in canonical_brick_catalog() {
        if brick.brick_package == name {
            return Ok(BrickResolution {
                contract: ACS_BRICK_MIGRATION_CONTRACT.to_string(),
                requested_name: name,
                resolved_via_legacy_alias: false,
                brick,
            });
        }
        if brick.legacy_package.as_deref() == Some(name.as_str()) {
            return Ok(BrickResolution {
                contract: ACS_BRICK_MIGRATION_CONTRACT.to_string(),
                requested_name: name,
                resolved_via_legacy_alias: true,
                brick,
            });
        }
    }
    Err(BrickMigrationError::UnknownBrick { name })
}

fn validate_repo_root_safe(raw: &Path) -> Result<PathBuf, BrickMigrationError> {
    if raw.as_os_str().is_empty() {
        return Err(BrickMigrationError::PathViolation {
            detail: "--repo-root must not be empty".to_string(),
        });
    }
    if raw.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err(BrickMigrationError::PathViolation {
            detail: "--repo-root must not contain '..'".to_string(),
        });
    }
    let abs = if raw.is_absolute() {
        raw.to_path_buf()
    } else {
        std::env::current_dir()
            .map_err(|e| BrickMigrationError::IoError {
                detail: format!("resolve current_dir: {e}"),
            })?
            .join(raw)
    };
    let mut cur = PathBuf::new();
    for comp in abs.components() {
        cur.push(comp);
        if matches!(comp, Component::RootDir | Component::Prefix(_)) {
            continue;
        }
        let meta = std::fs::symlink_metadata(&cur).map_err(|e| BrickMigrationError::PathViolation {
            detail: format!("stat repo-root ancestor: {e}"),
        })?;
        if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
            return Err(BrickMigrationError::PathViolation {
                detail: "--repo-root contains symlink or non-directory component".to_string(),
            });
        }
    }
    Ok(abs)
}

fn is_regular_non_symlink(path: &Path) -> bool {
    match std::fs::symlink_metadata(path) {
        Ok(m) => !m.file_type().is_symlink() && m.file_type().is_file(),
        Err(_) => false,
    }
}

/// Finds EVERY concrete `<ident>.brick/<ver>` protocol identifier on a line
/// (skipping bare prose mentions like `不引入 .brick/1` where no identifier precedes `.brick/`).
fn find_forbidden_brick_tokens(line: &str) -> Vec<String> {
    let low = line.to_ascii_lowercase();
    let mut found = Vec::new();
    for (idx, _) in low.match_indices(".brick/") {
        let before = &low[..idx];
        let ident_len = before
            .bytes()
            .rev()
            .take_while(|b| b.is_ascii_alphanumeric() || *b == b'-' || *b == b'_')
            .count();
        if ident_len == 0 {
            continue;
        }
        let after_start = idx + ".brick/".len();
        let ver_len = low[after_start..]
            .bytes()
            .take_while(|b| b.is_ascii_alphanumeric() || *b == b'.' || *b == b'-' || *b == b'_')
            .count();
        if ver_len == 0 {
            continue;
        }
        found.push(low[idx - ident_len..after_start + ver_len].to_string());
    }
    found
}

fn scan_single_file_for_protocols(
    root: &Path,
    path: &Path,
    wire_refs: &mut usize,
    violations: &mut Vec<ForbiddenProtocolViolation>,
) {
    let Ok(m) = std::fs::symlink_metadata(path) else {
        return;
    };
    if m.file_type().is_symlink() || !m.file_type().is_file() || m.len() > MAX_SCAN_FILE_BYTES {
        return;
    }
    let rel_str = path
        .strip_prefix(root)
        .unwrap_or(path)
        .to_string_lossy()
        .replace('\\', "/");
    if rel_str == "host/desktop/src/acs_brick_migration.rs"
        || rel_str == "scripts/tests/verify_acs_brick_migration.py"
    {
        return;
    }
    let Ok(text) = std::fs::read_to_string(path) else {
        return;
    };
    for (i, line) in text.lines().enumerate() {
        if line.contains(".fpack/1") || line.contains("/api/fp/") {
            *wire_refs = wire_refs.saturating_add(1);
        }
        for tok in find_forbidden_brick_tokens(line) {
            violations.push(ForbiddenProtocolViolation {
                rel_path: rel_str.clone(),
                line: i + 1,
                token: tok,
            });
        }
    }
}

fn scan_dir_for_protocols(
    root: &Path,
    rel_dir: &str,
    wire_refs: &mut usize,
    violations: &mut Vec<ForbiddenProtocolViolation>,
) -> Result<(), BrickMigrationError> {
    let start = root.join(rel_dir);
    let Ok(meta) = std::fs::symlink_metadata(&start) else {
        return Ok(());
    };
    if meta.file_type().is_symlink() || !meta.file_type().is_dir() {
        return Ok(());
    }
    let mut stack = vec![start];
    while let Some(dir) = stack.pop() {
        let rd = match std::fs::read_dir(&dir) {
            Ok(r) => r,
            Err(e) if e.kind() == ErrorKind::NotFound => continue,
            Err(e) => {
                return Err(BrickMigrationError::IoError {
                    detail: format!("read_dir: {e}"),
                });
            }
        };
        for entry_res in rd {
            let entry = entry_res.map_err(|e| BrickMigrationError::IoError {
                detail: format!("dir entry: {e}"),
            })?;
            let path = entry.path();
            let Ok(m) = std::fs::symlink_metadata(&path) else {
                continue;
            };
            if m.file_type().is_symlink() {
                continue;
            }
            if m.file_type().is_dir() {
                let name = entry.file_name();
                if matches!(
                    name.to_str(),
                    Some("target" | ".git" | "archive" | "history" | "node_modules")
                ) {
                    continue;
                }
                stack.push(path);
                continue;
            }
            if !m.file_type().is_file() || m.len() > MAX_SCAN_FILE_BYTES {
                continue;
            }
            let ext = path.extension().and_then(|s| s.to_str()).unwrap_or("");
            if !matches!(ext, "rs" | "py" | "sh" | "ps1" | "json" | "toml" | "at" | "manifest") {
                continue;
            }
            scan_single_file_for_protocols(root, &path, wire_refs, violations);
        }
    }
    Ok(())
}

/// Runs a full machine-verifiable ACS-15 Brick migration & compatibility audit
/// against an AutoOS repository checkout.
pub fn audit_autoos_repo(repo_root: &Path) -> Result<RepoBrickAuditReport, BrickMigrationError> {
    let abs = validate_repo_root_safe(repo_root)?;
    let catalog = canonical_brick_catalog();
    for b in &catalog {
        validate_wire_protocol_compat(&b.wire_protocol)?;
    }

    let mut legacy_preserved = Vec::new();
    let mut legacy_missing = Vec::new();
    for rel in LEGACY_PROVISION_SCRIPTS {
        if is_regular_non_symlink(&abs.join(rel)) {
            legacy_preserved.push((*rel).to_string());
        } else {
            legacy_missing.push((*rel).to_string());
        }
    }

    let mut wrappers_present = Vec::new();
    let mut wrappers_missing = Vec::new();
    for rel in BRICK_WRAPPER_SCRIPTS {
        if is_regular_non_symlink(&abs.join(rel)) {
            wrappers_present.push((*rel).to_string());
        } else {
            wrappers_missing.push((*rel).to_string());
        }
    }

    let mut specs_present = Vec::new();
    let mut specs_missing = Vec::new();
    for rel in COMPAT_COMM_SPECS {
        if is_regular_non_symlink(&abs.join(rel)) {
            specs_present.push((*rel).to_string());
        } else {
            specs_missing.push((*rel).to_string());
        }
    }

    let mut wire_refs = 0usize;
    let mut violations = Vec::new();
    // Explicitly scan root `apps.manifest` plus active code/script/shell/app trees
    scan_single_file_for_protocols(&abs, &abs.join("apps.manifest"), &mut wire_refs, &mut violations);
    for sub in ["scripts", "host", "shell", "apps"] {
        scan_dir_for_protocols(&abs, sub, &mut wire_refs, &mut violations)?;
    }

    let migrated_repos: Vec<String> = catalog
        .iter()
        .filter(|b| b.cross_repo_status == CrossRepoMigrationStatus::ProductRepoMigrated)
        .map(|b| b.provider_repo.clone())
        .collect();

    let pending_external: Vec<String> = catalog
        .iter()
        .filter(|b| b.cross_repo_status == CrossRepoMigrationStatus::AutoOsBridgeReadyProductRepoPending)
        .map(|b| b.provider_repo.clone())
        .collect();

    let ok = legacy_missing.is_empty()
        && wrappers_missing.is_empty()
        && specs_missing.is_empty()
        && violations.is_empty();

    Ok(RepoBrickAuditReport {
        contract: ACS_BRICK_MIGRATION_CONTRACT.to_string(),
        ok,
        catalog_bricks_count: catalog.len(),
        legacy_scripts_expected: LEGACY_PROVISION_SCRIPTS.len(),
        legacy_scripts_preserved: legacy_preserved,
        legacy_scripts_missing: legacy_missing,
        brick_wrappers_present: wrappers_present,
        brick_wrappers_missing: wrappers_missing,
        compat_comm_specs_present: specs_present,
        compat_comm_specs_missing: specs_missing,
        wire_protocol_compat_refs: wire_refs,
        forbidden_brick_v1_violations: violations,
        migrated_product_repos: migrated_repos,
        pending_external_product_repos: pending_external,
    })
}

// ---------------------------------------------------------------------------
// Strict CLI (`--acs-brick-audit`)
// ---------------------------------------------------------------------------

fn parse_cli_flags(
    args: &[String],
    trigger_flag: &str,
    allowed_value_flags: &[&str],
) -> Result<BTreeMap<String, String>, String> {
    let mut parsed = BTreeMap::new();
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

fn require_flag<'a>(flags: &'a BTreeMap<String, String>, key: &str) -> Result<&'a str, String> {
    flags
        .get(key)
        .map(String::as_str)
        .ok_or_else(|| format!("missing required flag '{key}'"))
}

fn reject_extra_flags(flags: &BTreeMap<String, String>, allowed: &[&str]) -> Result<(), String> {
    for k in flags.keys() {
        if !allowed.contains(&k.as_str()) {
            return Err(format!("unexpected flag '{k}' for this --op"));
        }
    }
    Ok(())
}

pub fn run_brick_audit_cli(args: &[String]) -> Result<(), String> {
    let flags = parse_cli_flags(
        args,
        "--acs-brick-audit",
        &["--op", "--name", "--protocol", "--repo-root"],
    )?;
    let op = require_flag(&flags, "--op")?;
    match op {
        "catalog" => {
            reject_extra_flags(&flags, &["--op"])?;
            let catalog = canonical_brick_catalog();
            println!(
                "{}",
                serde_json::to_string_pretty(&serde_json::json!({
                    "contract": ACS_BRICK_MIGRATION_CONTRACT,
                    "ok": true,
                    "bricks": catalog,
                }))
                .unwrap()
            );
            Ok(())
        }
        "resolve" => {
            reject_extra_flags(&flags, &["--op", "--name"])?;
            let name = require_flag(&flags, "--name")?;
            let res = resolve_brick_name(name).map_err(|e| e.to_string())?;
            println!("{}", serde_json::to_string_pretty(&res).unwrap());
            Ok(())
        }
        "check_protocol" => {
            reject_extra_flags(&flags, &["--op", "--protocol"])?;
            let proto = require_flag(&flags, "--protocol")?;
            validate_wire_protocol_compat(proto).map_err(|e| e.to_string())?;
            println!(
                "{}",
                serde_json::to_string_pretty(&serde_json::json!({
                    "contract": ACS_BRICK_MIGRATION_CONTRACT,
                    "ok": true,
                    "protocol": proto,
                }))
                .unwrap()
            );
            Ok(())
        }
        "audit" | "verify" => {
            reject_extra_flags(&flags, &["--op", "--repo-root"])?;
            let repo_root = PathBuf::from(require_flag(&flags, "--repo-root")?);
            let report = audit_autoos_repo(&repo_root).map_err(|e| e.to_string())?;
            println!("{}", serde_json::to_string_pretty(&report).unwrap());
            if !report.ok {
                return Err(BrickMigrationError::AuditFailed {
                    detail: "brick migration compatibility audit failed".to_string(),
                }
                .to_string());
            }
            Ok(())
        }
        other => Err(format!("unsupported --op '{other}' (expected catalog|resolve|check_protocol|audit|verify)")),
    }
}

// ---------------------------------------------------------------------------
// Unit Tests
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn acs15_catalog_alias_resolution_and_forbidden_protocol_guard() {
        let cat = canonical_brick_catalog();
        assert_eq!(cat.len(), 6);
        for b in &cat {
            assert!(validate_wire_protocol_compat(&b.wire_protocol).is_ok());
        }

        // Canonical & legacy names resolve to identical Brick descriptors
        for (brick_name, legacy_name, proto) in [
            ("notes-brick", "notesfp", "notes.fpack/1"),
            ("download-brick", "downloadsfp", "downloads.fpack/1"),
            ("todo-brick", "workitemsfp", "work-items.fpack/1"),
            ("install-brick", "installfp", "auto.install/1"),
            ("lookup-brick", "lookupfp", "quick-lookup.fpack/1"),
        ] {
            let r_new = resolve_brick_name(brick_name).unwrap();
            let r_old = resolve_brick_name(legacy_name).unwrap();
            assert!(!r_new.resolved_via_legacy_alias);
            assert!(r_old.resolved_via_legacy_alias);
            assert_eq!(r_new.brick, r_old.brick);
            assert_eq!(r_new.brick.wire_protocol, proto);
        }

        // Notes Brick, Download Brick & Todo Brick migrated (Pilot Groups 1, 2 & 3)
        let r_notes = resolve_brick_name("notes-brick").unwrap();
        assert_eq!(r_notes.brick.cross_repo_status, CrossRepoMigrationStatus::ProductRepoMigrated);
        let r_dl = resolve_brick_name("download-brick").unwrap();
        assert_eq!(r_dl.brick.cross_repo_status, CrossRepoMigrationStatus::ProductRepoMigrated);
        let r_todo = resolve_brick_name("todo-brick").unwrap();
        assert_eq!(r_todo.brick.cross_repo_status, CrossRepoMigrationStatus::ProductRepoMigrated);

        // Sticker Brick unified pre-release (no legacy alias)
        let r_stk = resolve_brick_name("sticker-brick").unwrap();
        assert!(r_stk.brick.legacy_package.is_none());
        assert_eq!(r_stk.brick.cross_repo_status, CrossRepoMigrationStatus::UnifiedPreRelease);

        // Unknown / invalid names & forbidden `.brick/*` wire protocols rejected
        assert_eq!(resolve_brick_name("bogus-brick").unwrap_err().error_code(), "unknown_brick");
        assert_eq!(resolve_brick_name("..").unwrap_err().error_code(), "invalid_identifier");
        assert_eq!(
            validate_wire_protocol_compat("downloads.brick/1").unwrap_err().error_code(),
            "forbidden_protocol"
        );
        assert_eq!(
            validate_wire_protocol_compat("downloads.brick/2").unwrap_err().error_code(),
            "forbidden_protocol"
        );
        assert_eq!(
            validate_wire_protocol_compat("  notes.fpack/1  ").unwrap_err().error_code(),
            "invalid_identifier"
        );
        assert_eq!(
            find_forbidden_brick_tokens("const P = \"notes.brick/1\";"),
            vec!["notes.brick/1".to_string()]
        );
        assert_eq!(
            find_forbidden_brick_tokens("# forbid .brick/1; PROTO = \"downloads.brick/1\" and \"todo.brick/2\""),
            vec!["downloads.brick/1".to_string(), "todo.brick/2".to_string()]
        );
        assert!(find_forbidden_brick_tokens("// 现行协议继续兼容，不引入 .brick/1").is_empty());
    }

    #[test]
    fn acs15_repo_audit_detects_missing_legacy_script_and_forbidden_brick_v1() {
        let tmp = std::env::temp_dir().join(format!("autoos-acs15-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        for rel in LEGACY_PROVISION_SCRIPTS
            .iter()
            .chain(BRICK_WRAPPER_SCRIPTS.iter())
            .chain(COMPAT_COMM_SPECS.iter())
        {
            let p = tmp.join(rel);
            std::fs::create_dir_all(p.parent().unwrap()).unwrap();
            std::fs::write(&p, "# ok downloads.fpack/1\n").unwrap();
        }
        let ok_rep = audit_autoos_repo(&tmp).unwrap();
        assert!(ok_rep.ok);
        assert_eq!(ok_rep.legacy_scripts_preserved.len(), 6);
        assert_eq!(ok_rep.forbidden_brick_v1_violations.len(), 0);
        assert_eq!(
            ok_rep.migrated_product_repos,
            vec![
                "auto-notes".to_string(),
                "auto-get".to_string(),
                "auto-todo".to_string(),
            ]
        );
        assert_eq!(ok_rep.pending_external_product_repos.len(), 2);

        // Inject forbidden `.brick/1` & `.brick/2` in scripts AND root apps.manifest -> audit fails closed!
        let bad_file = tmp.join("scripts/bad_proto.py");
        std::fs::write(&bad_file, "# forbid .brick/1; PROTO = 'downloads.brick/2'\n").unwrap();
        let bad_manifest = tmp.join("apps.manifest");
        std::fs::write(&bad_manifest, "{\"health_interface\": \"notes.brick/1\"}\n").unwrap();
        let bad_rep = audit_autoos_repo(&tmp).unwrap();
        assert!(!bad_rep.ok);
        assert_eq!(bad_rep.forbidden_brick_v1_violations.len(), 2);
        let _ = std::fs::remove_file(&bad_file);
        let _ = std::fs::remove_file(&bad_manifest);

        // Delete a legacy script -> audit fails closed
        std::fs::remove_file(tmp.join(LEGACY_PROVISION_SCRIPTS[0])).unwrap();
        let miss_rep = audit_autoos_repo(&tmp).unwrap();
        assert!(!miss_rep.ok);
        assert_eq!(miss_rep.legacy_scripts_missing.len(), 1);

        let _ = std::fs::remove_dir_all(&tmp);
    }
}
