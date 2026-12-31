//! PLAN-099 (M3 W2 B05): Linux installed A2R package verification and launch.
//!
//! Consumes the `auto.app/1` package manifest and independent `auto.release/1`
//! release identity produced by `auto-ui-tools::a2r_linux_pkg` (PLAN-251 B03).
//! All validation executes before any child process is spawned.

use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::io::Read;
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};

pub const PACKAGE_SCHEMA: &str = "auto.app/1";
pub const RELEASE_SCHEMA: &str = "auto.release/1";
pub const REQUIRED_ENGINE: &str = "a2r";
#[cfg(target_arch = "aarch64")]
pub const REQUIRED_ARCH: &str = "aarch64";
#[cfg(not(target_arch = "aarch64"))]
pub const REQUIRED_ARCH: &str = "x86_64";
#[cfg(target_arch = "aarch64")]
pub const REQUIRED_ABI: &str = "aarch64-unknown-linux-gnu";
#[cfg(not(target_arch = "aarch64"))]
pub const REQUIRED_ABI: &str = "x86_64-unknown-linux-gnu.2.42";
#[cfg(target_arch = "aarch64")]
pub const REQUIRED_ELF_MACHINE: u16 = 0x00b7;
#[cfg(not(target_arch = "aarch64"))]
pub const REQUIRED_ELF_MACHINE: u16 = 0x003e;
pub const SUPPORTED_RENDER_MODES: [&str; 2] = ["independent", "rq"];
pub const MANIFEST_FILE: &str = "package-manifest.json";
pub const ENV_PACKAGES_ROOT: &str = "AUTO_OS_PACKAGES_ROOT";
pub const ENV_RELEASE_MANIFEST: &str = "AUTO_OS_RELEASE_MANIFEST";

#[derive(Debug, Clone, PartialEq, Eq, serde::Deserialize)]
#[serde(deny_unknown_fields)]
pub struct LinuxPackageManifest {
    pub schema: String,
    pub app_id: String,
    pub engine: String,
    pub entry: String,
    pub arch: String,
    pub abi: String,
    pub render_modes: Vec<String>,
    pub services: Vec<String>,
    pub source_sha256: String,
    pub elf_sha256: String,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Deserialize)]
pub struct ReleaseIdentity {
    pub schema: String,
    pub app_id: String,
    pub manifest_sha256: String,
    pub source_sha256: String,
    pub elf_sha256: String,
    pub entry: String,
    pub arch: String,
    pub abi: String,
    pub render_modes: Vec<String>,
    pub services: Vec<String>,
    pub signature_status: String,
}

impl LinuxPackageManifest {
    pub fn from_json_bytes(bytes: &[u8]) -> Result<Self, String> {
        serde_json::from_slice(bytes).map_err(|e| format!("invalid package manifest: {e}"))
    }

    #[cfg(test)]
    pub fn to_json_pretty_bytes(&self) -> Vec<u8> {
        let val = serde_json::json!({
            "schema": self.schema,
            "app_id": self.app_id,
            "engine": self.engine,
            "entry": self.entry,
            "arch": self.arch,
            "abi": self.abi,
            "render_modes": self.render_modes,
            "services": self.services,
            "source_sha256": self.source_sha256,
            "elf_sha256": self.elf_sha256,
        });
        serde_json::to_vec_pretty(&val).expect("serialize LinuxPackageManifest")
    }
}

impl ReleaseIdentity {
    #[cfg(test)]
    pub fn to_json_pretty_bytes(&self) -> Vec<u8> {
        let val = serde_json::json!({
            "schema": self.schema,
            "app_id": self.app_id,
            "manifest_sha256": self.manifest_sha256,
            "source_sha256": self.source_sha256,
            "elf_sha256": self.elf_sha256,
            "entry": self.entry,
            "arch": self.arch,
            "abi": self.abi,
            "render_modes": self.render_modes,
            "services": self.services,
            "signature_status": self.signature_status,
        });
        serde_json::to_vec_pretty(&val).expect("serialize ReleaseIdentity")
    }
}

#[derive(Debug, Clone)]
pub struct LaunchConfig {
    pub app_id: String,
    pub render_mode: String,
    pub package_roots: Vec<PathBuf>,
    pub release_manifest: Option<PathBuf>,
    pub available_services: BTreeMap<String, String>,
    pub current_exe: Option<PathBuf>,
    pub verify_only: bool,
    pub extra_args: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct VerifiedLaunchPlan {
    pub app_id: String,
    pub render_mode: String,
    pub package_dir: PathBuf,
    pub entry_path: PathBuf,
    pub desktop_entry_path: PathBuf,
    pub config_dir: PathBuf,
    pub data_dir: PathBuf,
    pub manifest_sha256: String,
    pub manifest: LinuxPackageManifest,
    pub release: ReleaseIdentity,
}

pub fn sha256_hex(bytes: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(bytes);
    hasher
        .finalize()
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}

pub fn sha256_file(path: &Path) -> Result<String, String> {
    let mut file = fs::File::open(path).map_err(|e| format!("read {}: {e}", path.display()))?;
    let mut hasher = Sha256::new();
    let mut buf = [0u8; 64 * 1024];
    loop {
        let n = file
            .read(&mut buf)
            .map_err(|e| format!("read {}: {e}", path.display()))?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
    }
    Ok(hasher
        .finalize()
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect())
}

pub fn is_lower_hex64(value: &str) -> bool {
    value.len() == 64
        && value
            .bytes()
            .all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}

pub fn validate_app_id(app_id: &str) -> Result<(), String> {
    if app_id.is_empty()
        || !app_id
            .bytes()
            .all(|b| matches!(b, b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_'))
    {
        return Err(format!(
            "linux_pkg.manifest: invalid app_id `{app_id}` (expected [a-z0-9_-]+)"
        ));
    }
    Ok(())
}

pub fn bin_name_for_app(app_id: &str) -> String {
    format!("autonix-{app_id}")
}

pub fn validate_render_mode(render_mode: &str) -> Result<(), String> {
    if !SUPPORTED_RENDER_MODES.contains(&render_mode) {
        return Err(format!(
            "linux_pkg.launch: unsupported render_mode `{render_mode}` (expected `independent` or `rq`)"
        ));
    }
    Ok(())
}

/// Resolve per-app XDG config/data directories per C01 layout.
/// `015-notes` keeps legacy user data directory leaf `notes`.
pub fn resolve_xdg_app_dirs(app_id: &str) -> Result<(PathBuf, PathBuf), String> {
    validate_app_id(app_id)?;
    let leaf = if app_id == "015-notes" {
        "notes"
    } else {
        app_id
    };
    let home = std::env::var_os("HOME")
        .or_else(|| std::env::var_os("USERPROFILE"))
        .map(PathBuf::from);
    let config_base = std::env::var_os("XDG_CONFIG_HOME")
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .or_else(|| home.as_ref().map(|h| h.join(".config")))
        .ok_or_else(|| "linux_pkg.xdg: cannot resolve XDG_CONFIG_HOME or HOME".to_string())?;
    let data_base = std::env::var_os("XDG_DATA_HOME")
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .or_else(|| home.as_ref().map(|h| h.join(".local").join("share")))
        .ok_or_else(|| "linux_pkg.xdg: cannot resolve XDG_DATA_HOME or HOME".to_string())?;
    Ok((
        config_base.join("autoos").join(leaf),
        data_base.join("autoos").join(leaf),
    ))
}

fn validate_entry_syntax(entry: &str, app_id: &str) -> Result<PathBuf, String> {
    if entry.is_empty()
        || entry.starts_with('/')
        || entry.starts_with('\\')
        || entry.contains('\\')
        || entry.contains(':')
    {
        return Err(format!(
            "linux_pkg.manifest: invalid relative entry `{entry}`"
        ));
    }
    let rel = Path::new(entry);
    let mut segments = Vec::new();
    for comp in rel.components() {
        match comp {
            Component::Normal(s) => segments.push(s.to_string_lossy().into_owned()),
            _ => {
                return Err(format!(
                    "linux_pkg.manifest: entry `{entry}` must not contain traversal or root segments"
                ));
            }
        }
    }
    let expected = format!("bin/{}", bin_name_for_app(app_id));
    if entry != expected || segments.len() != 2 {
        return Err(format!(
            "linux_pkg.manifest: entry `{entry}` must equal `{expected}`"
        ));
    }
    Ok(rel.to_path_buf())
}

fn validate_safe_entry_path(
    pkg_dir: &Path,
    entry: &str,
    app_id: &str,
    current_exe: Option<&Path>,
) -> Result<PathBuf, String> {
    let rel = validate_entry_syntax(entry, app_id)?;
    let target = pkg_dir.join(rel);
    let meta = fs::symlink_metadata(&target).map_err(|e| {
        format!(
            "linux_pkg.manifest: missing entry `{}` ({e})",
            target.display()
        )
    })?;
    if meta.file_type().is_symlink() || !meta.is_file() {
        return Err(format!(
            "linux_pkg.manifest: entry `{}` must be a regular non-symlink file",
            target.display()
        ));
    }
    let canon_root = fs::canonicalize(pkg_dir)
        .map_err(|e| format!("linux_pkg.io: canonicalize {}: {e}", pkg_dir.display()))?;
    let canon_target = fs::canonicalize(&target)
        .map_err(|e| format!("linux_pkg.io: canonicalize {}: {e}", target.display()))?;
    if !canon_target.starts_with(&canon_root) {
        return Err(format!(
            "linux_pkg.manifest: entry `{}` escapes package root `{}`",
            target.display(),
            pkg_dir.display()
        ));
    }
    let file_name = canon_target
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("");
    if file_name == "ui-desktop" || file_name == "ui-desktop.exe" {
        return Err(format!(
            "linux_pkg.launch: entry `{}` refuses self-recursion into desktop host",
            canon_target.display()
        ));
    }
    if let Some(exe) = current_exe {
        if let Ok(canon_exe) = fs::canonicalize(exe) {
            if canon_exe == canon_target {
                return Err(format!(
                    "linux_pkg.launch: entry `{}` matches launcher binary (self-recursion refused)",
                    canon_target.display()
                ));
            }
        }
    }
    Ok(target)
}

fn verify_elf_for_host(path: &Path) -> Result<(), String> {
    let mut file = fs::File::open(path).map_err(|e| format!("open {}: {e}", path.display()))?;
    let mut header = [0u8; 20];
    file.read_exact(&mut header).map_err(|e| {
        format!(
            "linux_pkg.elf: header truncated or unreadable in {}: {e}",
            path.display()
        )
    })?;
    let meta = file
        .metadata()
        .map_err(|e| format!("stat {}: {e}", path.display()))?;
    let kind = u16::from_le_bytes([header[16], header[17]]);
    let machine = u16::from_le_bytes([header[18], header[19]]);
    let ok = header[0..4] == [0x7f, b'E', b'L', b'F']
        && header[4] == 2
        && header[5] == 1
        && header[6] == 1
        && matches!(kind, 2 | 3)
        && machine == REQUIRED_ELF_MACHINE
        && meta.len() >= 64;
    if !ok {
        return Err(format!(
            "linux_pkg.elf: {} is not a valid little-endian ELF64 {} executable (magic={:02x?}, class={}, data={}, ver={}, kind={}, machine=0x{:04x}, len={})",
            path.display(),
            REQUIRED_ARCH,
            &header[0..4],
            header[4],
            header[5],
            header[6],
            kind,
            machine,
            meta.len()
        ));
    }
    Ok(())
}

fn verify_desktop_entry(pkg_dir: &Path, manifest: &LinuxPackageManifest) -> Result<PathBuf, String> {
    let apps_dir = pkg_dir.join("share").join("applications");
    if !apps_dir.is_dir() {
        return Err(format!(
            "linux_pkg.desktop: missing desktop directory {}",
            apps_dir.display()
        ));
    }
    let expected_name = format!("{}.desktop", bin_name_for_app(&manifest.app_id));
    let expected_file = apps_dir.join(&expected_name);
    if !expected_file.is_file() {
        return Err(format!(
            "linux_pkg.desktop: missing desktop entry {}",
            expected_file.display()
        ));
    }
    for item in fs::read_dir(&apps_dir)
        .map_err(|e| format!("read {}: {e}", apps_dir.display()))?
        .flatten()
    {
        if item.file_name().to_string_lossy() != expected_name {
            return Err(format!(
                "linux_pkg.desktop: unexpected desktop file `{}` for app_id `{}`",
                item.path().display(),
                manifest.app_id
            ));
        }
    }
    let content = fs::read_to_string(&expected_file)
        .map_err(|e| format!("read {}: {e}", expected_file.display()))?;
    auto_ui_runtime::linux_package::verify_desktop_entry(
        &content,
        &manifest.app_id,
        &bin_name_for_app(&manifest.app_id),
    )
    .map_err(|e| format!("linux_pkg.desktop: {e}"))?;
    Ok(expected_file)
}

pub fn load_release_identity(path: &Path, app_id: &str) -> Result<ReleaseIdentity, String> {
    validate_app_id(app_id)?;
    let raw = fs::read_to_string(path).map_err(|e| {
        format!(
            "linux_pkg.release: failed to read release manifest {}: {e}",
            path.display()
        )
    })?;
    #[derive(serde::Deserialize)]
    struct Catalog {
        apps: Vec<ReleaseIdentity>,
    }
    // Use Value only to select the legacy container shape. Decode the
    // original bytes into typed records so duplicate fields cannot collapse.
    let invalid = |e| format!("linux_pkg.release: invalid entry in {}: {e}", path.display());
    let candidates: Vec<ReleaseIdentity> = match serde_json::from_str(&raw).map_err(invalid)? {
        serde_json::Value::Object(map) if map.contains_key("apps") => {
            serde_json::from_str::<Catalog>(&raw).map_err(invalid)?.apps
        }
        serde_json::Value::Array(_) => serde_json::from_str(&raw).map_err(invalid)?,
        _ => vec![serde_json::from_str(&raw).map_err(invalid)?],
    };
    let mut matches = Vec::new();
    for rel in candidates {
        if rel.schema != RELEASE_SCHEMA {
            return Err(format!(
                "linux_pkg.release: unsupported schema `{}` (expected `{RELEASE_SCHEMA}`)",
                rel.schema
            ));
        }
        if rel.app_id == app_id {
            matches.push(rel);
        }
    }
    match matches.len() {
        0 => Err(format!(
            "linux_pkg.release: no release identity for `{app_id}` in {}",
            path.display()
        )),
        1 => Ok(matches.into_iter().next().unwrap()),
        n => Err(format!(
            "linux_pkg.release: duplicate release identity ({n} entries) for `{app_id}` in {}",
            path.display()
        )),
    }
}

fn candidate_manifest_app_id(pkg_dir: &Path) -> Option<String> {
    let raw = fs::read(pkg_dir.join(MANIFEST_FILE)).ok()?;
    let val: serde_json::Value = serde_json::from_slice(&raw).ok()?;
    val.get("app_id")
        .and_then(|v| v.as_str())
        .map(ToString::to_string)
}

/// Resolve a single unique package directory for `app_id` across package roots.
/// If any root is itself a package directory (contains `package-manifest.json`),
/// it is inspected directly; otherwise immediate subdirectories of each root
/// matching `manifest.app_id == app_id` or `dirname == app_id` are collected.
pub fn resolve_unique_package_dir(roots: &[PathBuf], app_id: &str) -> Result<PathBuf, String> {
    validate_app_id(app_id)?;
    if roots.is_empty() {
        return Err("linux_pkg.roots: no package root configured or discovered".to_string());
    }
    let mut found = BTreeSet::new();
    for root in roots {
        if root.join(MANIFEST_FILE).is_file() {
            found.insert(root.clone());
            continue;
        }
        if !root.is_dir() {
            continue;
        }
        let entries =
            fs::read_dir(root).map_err(|e| format!("read {}: {e}", root.display()))?;
        for entry in entries.flatten() {
            let sub = entry.path();
            if !sub.is_dir() {
                continue;
            }
            let dir_matches = sub.file_name().and_then(|n| n.to_str()) == Some(app_id);
            let manifest_matches =
                candidate_manifest_app_id(&sub).as_deref() == Some(app_id);
            if dir_matches || manifest_matches {
                found.insert(sub);
            }
        }
    }
    match found.len() {
        0 => Err(format!(
            "linux_pkg.resolve: package `{app_id}` not found under {}",
            roots
                .iter()
                .map(|r| r.display().to_string())
                .collect::<Vec<_>>()
                .join(", ")
        )),
        1 => Ok(found.into_iter().next().unwrap()),
        _ => Err(format!(
            "linux_pkg.resolve: duplicate packages for `{app_id}`: {}",
            found
                .iter()
                .map(|p| p.display().to_string())
                .collect::<Vec<_>>()
                .join(", ")
        )),
    }
}

fn check_required_services(
    manifest: &LinuxPackageManifest,
    available_services: &BTreeMap<String, String>,
) -> Result<(), String> {
    if manifest.services.is_empty() {
        return Ok(());
    }
    for svc in &manifest.services {
        let bound = available_services
            .get(svc)
            .is_some_and(|url| !url.trim().is_empty());
        if !bound {
            return Err(format!(
                "linux_pkg.services: required service `{svc}` for app `{}` has no bound provider",
                manifest.app_id
            ));
        }
    }
    Ok(())
}

/// Full pre-spawn verification for a concrete package directory and an
/// independent `ReleaseIdentity`.
pub fn verify_package_for_launch(
    pkg_dir: &Path,
    release: &ReleaseIdentity,
    requested_app_id: &str,
    render_mode: &str,
    available_services: &BTreeMap<String, String>,
    current_exe: Option<&Path>,
) -> Result<VerifiedLaunchPlan, String> {
    validate_app_id(requested_app_id)?;
    validate_render_mode(render_mode)?;

    if release.schema != RELEASE_SCHEMA {
        return Err(format!(
            "linux_pkg.release: unsupported schema `{}` (expected `{RELEASE_SCHEMA}`)",
            release.schema
        ));
    }
    if release.signature_status != auto_ui_runtime::linux_package::AUNIX_RELEASE_STATUS {
        return Err("linux_pkg.release: signature_status mismatch for Aunix".into());
    }
    if release.app_id != requested_app_id {
        return Err(format!(
            "linux_pkg.release: app_id `{}` does not match requested `{requested_app_id}`",
            release.app_id
        ));
    }

    let manifest_path = pkg_dir.join(MANIFEST_FILE);
    let manifest_bytes = fs::read(&manifest_path).map_err(|e| {
        format!(
            "linux_pkg.manifest: missing or unreadable {}: {e}",
            manifest_path.display()
        )
    })?;
    let actual_manifest_sha = sha256_hex(&manifest_bytes);
    let manifest = LinuxPackageManifest::from_json_bytes(&manifest_bytes).map_err(|e| {
        format!(
            "linux_pkg.manifest: {}: {e}",
            manifest_path.display()
        )
    })?;

    if manifest.schema != PACKAGE_SCHEMA {
        return Err(format!(
            "linux_pkg.manifest: unsupported schema `{}` (expected `{PACKAGE_SCHEMA}`)",
            manifest.schema
        ));
    }
    validate_app_id(&manifest.app_id)?;
    if manifest.app_id != requested_app_id {
        return Err(format!(
            "linux_pkg.manifest: cross-app mismatch (expected `{requested_app_id}`, actual `{}`)",
            manifest.app_id
        ));
    }
    if manifest.engine != REQUIRED_ENGINE {
        return Err(format!(
            "linux_pkg.manifest: unsupported engine `{}` (expected `{REQUIRED_ENGINE}`)",
            manifest.engine
        ));
    }
    if manifest.arch != REQUIRED_ARCH {
        return Err(format!(
            "linux_pkg.manifest: unsupported arch `{}` (expected `{REQUIRED_ARCH}`)",
            manifest.arch
        ));
    }
    if manifest.abi != REQUIRED_ABI {
        return Err(format!(
            "linux_pkg.manifest: unsupported abi `{}` (expected `{REQUIRED_ABI}`)",
            manifest.abi
        ));
    }
    if manifest.render_modes.is_empty() {
        return Err("linux_pkg.manifest: render_modes must not be empty".to_string());
    }
    let mut seen_modes = BTreeSet::new();
    for mode in &manifest.render_modes {
        if !SUPPORTED_RENDER_MODES.contains(&mode.as_str()) {
            return Err(format!("linux_pkg.manifest: unknown render_mode `{mode}`"));
        }
        if !seen_modes.insert(mode.as_str()) {
            return Err(format!(
                "linux_pkg.manifest: duplicate render_mode `{mode}`"
            ));
        }
    }
    if !manifest.render_modes.iter().any(|m| m == render_mode) {
        return Err(format!(
            "linux_pkg.launch: requested render_mode `{render_mode}` is not enabled by package {:?}",
            manifest.render_modes
        ));
    }

    let mut seen_services = BTreeSet::new();
    for svc in &manifest.services {
        validate_app_id(svc).map_err(|_| format!("linux_pkg.manifest: invalid service id `{svc}`"))?;
        if !seen_services.insert(svc.as_str()) {
            return Err(format!(
                "linux_pkg.manifest: duplicate service id `{svc}`"
            ));
        }
    }
    if !is_lower_hex64(&manifest.source_sha256) {
        return Err(format!(
            "linux_pkg.manifest: invalid source_sha256 `{}`",
            manifest.source_sha256
        ));
    }
    if !is_lower_hex64(&manifest.elf_sha256) {
        return Err(format!(
            "linux_pkg.manifest: invalid elf_sha256 `{}`",
            manifest.elf_sha256
        ));
    }
    validate_entry_syntax(&manifest.entry, &manifest.app_id)?;

    // Cross-check semantic fields against the independent release expectation
    // before checking the whole-manifest hash so specific field mismatches
    // report exact diagnostics.
    if manifest.entry != release.entry {
        return Err(format!(
            "linux_pkg.release: entry mismatch (expected `{}`, actual `{}`)",
            release.entry, manifest.entry
        ));
    }
    if manifest.arch != release.arch || manifest.abi != release.abi {
        return Err(format!(
            "linux_pkg.release: arch/abi mismatch (expected `{}`/`{}`, actual `{}`/`{}`)",
            release.arch, release.abi, manifest.arch, manifest.abi
        ));
    }
    if manifest.source_sha256 != release.source_sha256 {
        return Err(format!(
            "linux_pkg.release: source_sha256 mismatch (expected {}, actual {})",
            release.source_sha256, manifest.source_sha256
        ));
    }
    if manifest.elf_sha256 != release.elf_sha256 {
        return Err(format!(
            "linux_pkg.release: elf_sha256 mismatch vs release identity (expected {}, actual {})",
            release.elf_sha256, manifest.elf_sha256
        ));
    }
    if manifest.render_modes != release.render_modes {
        return Err("linux_pkg.release: render_modes mismatch vs release identity".to_string());
    }
    if manifest.services != release.services {
        return Err("linux_pkg.release: services mismatch vs release identity".to_string());
    }
    if actual_manifest_sha != release.manifest_sha256 {
        return Err(format!(
            "linux_pkg.release: manifest_sha256 mismatch (expected {}, actual {actual_manifest_sha})",
            release.manifest_sha256
        ));
    }

    let entry_path =
        validate_safe_entry_path(pkg_dir, &manifest.entry, &manifest.app_id, current_exe)?;
    verify_elf_for_host(&entry_path)?;
    let actual_elf_sha = sha256_file(&entry_path)?;
    if actual_elf_sha != manifest.elf_sha256 || actual_elf_sha != release.elf_sha256 {
        return Err(format!(
            "linux_pkg.elf: elf_sha256 mismatch (expected {}, actual {actual_elf_sha})",
            release.elf_sha256
        ));
    }

    let desktop_entry_path = verify_desktop_entry(pkg_dir, &manifest)?;
    check_required_services(&manifest, available_services)?;
    let (config_dir, data_dir) = resolve_xdg_app_dirs(&manifest.app_id)?;

    Ok(VerifiedLaunchPlan {
        app_id: manifest.app_id.clone(),
        render_mode: render_mode.to_string(),
        package_dir: pkg_dir.to_path_buf(),
        entry_path,
        desktop_entry_path,
        config_dir,
        data_dir,
        manifest_sha256: actual_manifest_sha,
        manifest,
        release: release.clone(),
    })
}

pub fn resolve_and_verify(cfg: &LaunchConfig) -> Result<VerifiedLaunchPlan, String> {
    validate_app_id(&cfg.app_id)?;
    validate_render_mode(&cfg.render_mode)?;
    let release_path = resolve_release_manifest_path(cfg)?;
    let release = load_release_identity(&release_path, &cfg.app_id)?;
    let roots = if cfg.package_roots.is_empty() {
        default_package_roots()
    } else {
        cfg.package_roots.clone()
    };
    let pkg_dir = resolve_unique_package_dir(&roots, &cfg.app_id)?;
    verify_package_for_launch(
        &pkg_dir,
        &release,
        &cfg.app_id,
        &cfg.render_mode,
        &cfg.available_services,
        cfg.current_exe.as_deref(),
    )
}

pub fn default_package_roots() -> Vec<PathBuf> {
    if let Some(raw) = std::env::var_os(ENV_PACKAGES_ROOT) {
        let roots: Vec<PathBuf> = std::env::split_paths(&raw)
            .filter(|p| !p.as_os_str().is_empty())
            .collect();
        if !roots.is_empty() {
            return roots;
        }
    }
    let mut out = Vec::new();
    for fixed in [
        "/run/current-system/sw/share/autoos/packages",
        "/usr/share/autoos/packages",
        "/etc/autoos/packages",
    ] {
        let p = PathBuf::from(fixed);
        if p.is_dir() {
            out.push(p);
        }
    }
    out
}

fn resolve_release_manifest_path(cfg: &LaunchConfig) -> Result<PathBuf, String> {
    if let Some(path) = &cfg.release_manifest {
        return Ok(path.clone());
    }
    if let Some(raw) = std::env::var_os(ENV_RELEASE_MANIFEST) {
        if !raw.is_empty() {
            return Ok(PathBuf::from(raw));
        }
    }
    for fixed in [
        format!("/etc/autoos/releases/{}.release.json", cfg.app_id),
        format!(
            "/run/current-system/sw/share/autoos/releases/{}.release.json",
            cfg.app_id
        ),
        "/etc/autoos/release-manifest.json".to_string(),
        "/run/current-system/sw/share/autoos/release-manifest.json".to_string(),
    ] {
        let p = PathBuf::from(fixed);
        if p.is_file() {
            return Ok(p);
        }
    }
    Err(format!(
        "linux_pkg.release: missing independent release manifest for `{}` (pass --release-manifest or set {ENV_RELEASE_MANIFEST})",
        cfg.app_id
    ))
}

fn collect_env_services() -> BTreeMap<String, String> {
    let mut services = BTreeMap::new();
    if let Ok(url) = std::env::var("AUTO_SERVICE_URL") {
        let trimmed = url.trim();
        if !trimmed.is_empty() {
            if let Ok(name) = std::env::var("AUTO_SERVICE_ID") {
                if !name.trim().is_empty() {
                    services.insert(name.trim().to_string(), trimmed.to_string());
                }
            }
            services.insert("default".to_string(), trimmed.to_string());
        }
    }
    services
}

/// Build the launcher `.desktop` entry whose `Exec=` routes through the exact
/// same `ui-desktop --launch-installed` verifier as the CLI entry.
pub fn render_launcher_desktop_entry(
    launcher_bin: &Path,
    app_id: &str,
    render_mode: &str,
    packages_root: Option<&Path>,
    release_manifest: Option<&Path>,
) -> Result<String, String> {
    validate_app_id(app_id)?;
    validate_render_mode(render_mode)?;
    let mut parts = vec![
        shell_escape_desktop(launcher_bin),
        "--launch-installed".to_string(),
        app_id.to_string(),
        "--render-mode".to_string(),
        render_mode.to_string(),
    ];
    if let Some(root) = packages_root {
        parts.push("--packages-root".to_string());
        parts.push(shell_escape_desktop(root));
    }
    if let Some(rel) = release_manifest {
        parts.push("--release-manifest".to_string());
        parts.push(shell_escape_desktop(rel));
    }
    Ok(format!(
        "[Desktop Entry]\nType=Application\nVersion=1.0\nName={app_id}\nExec={}\nTerminal=false\nX-AutoOS-AppId={app_id}\nX-AutoOS-Engine={REQUIRED_ENGINE}\nX-AutoOS-RenderMode={render_mode}\n",
        parts.join(" ")
    ))
}

fn shell_escape_desktop(path: &Path) -> String {
    let s = path.display().to_string();
    if s.contains(' ') {
        format!("\"{}\"", s.replace('"', "\\\""))
    } else {
        s
    }
}

/// Build the verified child command and prepare XDG user directories without
/// modifying the read-only package directory.
pub fn prepare_launch_command(
    plan: &VerifiedLaunchPlan,
    extra_args: &[String],
) -> Result<Command, String> {
    fs::create_dir_all(&plan.config_dir).map_err(|e| {
        format!(
            "linux_pkg.xdg: failed to create {}: {e}",
            plan.config_dir.display()
        )
    })?;
    fs::create_dir_all(&plan.data_dir).map_err(|e| {
        format!(
            "linux_pkg.xdg: failed to create {}: {e}",
            plan.data_dir.display()
        )
    })?;

    let mut cmd = Command::new(&plan.entry_path);
    cmd.arg("--render-mode").arg(&plan.render_mode);
    cmd.args(extra_args);
    cmd.env("AUTO_OS_APP_ID", &plan.app_id);
    cmd.env("AUTO_OS_PACKAGE_DIR", &plan.package_dir);
    cmd.env("AUTO_OS_RENDER_MODE", &plan.render_mode);
    cmd.env("AUTO_OS_ELF_SHA256", &plan.manifest.elf_sha256);
    cmd.env("AUTO_OS_APP_CONFIG_DIR", &plan.config_dir);
    cmd.env("AUTO_OS_APP_DATA_DIR", &plan.data_dir);
    // The merged Notes backend reads NOTES_DATA_DIR before APPDATA/XDG.
    // Both the registry id and the X4 package id use the same C01 leaf.
    if matches!(plan.app_id.as_str(), "notes" | "015-notes")
        && std::env::var_os("NOTES_DATA_DIR").is_none_or(|dir| dir.is_empty())
    {
        cmd.env("NOTES_DATA_DIR", &plan.data_dir);
    }
    cmd.stdin(Stdio::inherit());
    cmd.stdout(Stdio::inherit());
    cmd.stderr(Stdio::inherit());
    Ok(cmd)
}

/// Verify and launch using a caller-provided spawner so tests can assert
/// `spawns == 0` on every rejected package.
#[cfg(test)]
pub fn verify_and_launch_with<F>(
    cfg: &LaunchConfig,
    spawner: F,
) -> Result<std::process::ExitStatus, String>
where
    F: FnOnce(&VerifiedLaunchPlan, Command) -> Result<std::process::ExitStatus, String>,
{
    let plan = resolve_and_verify(cfg)?;
    let cmd = prepare_launch_command(&plan, &cfg.extra_args)?;
    spawner(&plan, cmd)
}

pub fn parse_launch_cli(args: &[String]) -> Result<LaunchConfig, String> {
    let mut app_id: Option<String> = None;
    let mut render_mode = "independent".to_string();
    let mut package_roots = Vec::new();
    let mut release_manifest: Option<PathBuf> = None;
    let mut verify_only = false;
    let mut extra_args = Vec::new();

    let mut i = 1;
    while i < args.len() {
        let arg = &args[i];
        if arg == "--" {
            extra_args.extend(args[i + 1..].iter().cloned());
            break;
        }
        if let Some(val) = arg.strip_prefix("--launch-installed=") {
            app_id = Some(val.to_string());
            i += 1;
            continue;
        }
        if let Some(val) = arg.strip_prefix("--render-mode=") {
            render_mode = val.to_string();
            i += 1;
            continue;
        }
        if let Some(val) = arg.strip_prefix("--packages-root=") {
            package_roots.push(PathBuf::from(val));
            i += 1;
            continue;
        }
        if let Some(val) = arg.strip_prefix("--release-manifest=") {
            release_manifest = Some(PathBuf::from(val));
            i += 1;
            continue;
        }
        match arg.as_str() {
            "--launch-installed" => {
                let val = args
                    .get(i + 1)
                    .ok_or_else(|| "linux_pkg.cli: missing value for --launch-installed".to_string())?;
                app_id = Some(val.clone());
                i += 2;
            }
            "--render-mode" => {
                let val = args
                    .get(i + 1)
                    .ok_or_else(|| "linux_pkg.cli: missing value for --render-mode".to_string())?;
                render_mode = val.clone();
                i += 2;
            }
            "--packages-root" => {
                let val = args
                    .get(i + 1)
                    .ok_or_else(|| "linux_pkg.cli: missing value for --packages-root".to_string())?;
                package_roots.push(PathBuf::from(val));
                i += 2;
            }
            "--release-manifest" => {
                let val = args
                    .get(i + 1)
                    .ok_or_else(|| "linux_pkg.cli: missing value for --release-manifest".to_string())?;
                release_manifest = Some(PathBuf::from(val));
                i += 2;
            }
            "--verify-only" => {
                verify_only = true;
                i += 1;
            }
            other => {
                return Err(format!(
                    "linux_pkg.cli: unexpected flag `{other}` with --launch-installed"
                ));
            }
        }
    }

    let app_id = app_id.ok_or_else(|| "linux_pkg.cli: missing --launch-installed".to_string())?;
    validate_app_id(&app_id)?;
    validate_render_mode(&render_mode)?;

    Ok(LaunchConfig {
        app_id,
        render_mode,
        package_roots,
        release_manifest,
        available_services: collect_env_services(),
        current_exe: std::env::current_exe().ok(),
        verify_only,
        extra_args,
    })
}

/// Environment override naming the `auto-ui-tool` executable used to bring the
/// default session RQHost back (tests and non-standard layouts).
pub const ENV_RQHOST_LAUNCHER: &str = "AUTO_OS_RQHOST_LAUNCHER";
const RQHOST_READY_BUDGET_MS: u64 = 5_000;

/// Core of the on-demand host bring-up, with the probe and the spawner injected.
///
/// A listening host means nothing to do (`spawns == 0`). Otherwise the host is
/// spawned exactly once and probed with doubling backoff until it listens or
/// the budget runs out (`Err` names the launcher and the pid it started).
pub fn ensure_rqhost_with(
    probe: &impl Fn() -> bool,
    spawn: impl FnOnce() -> Result<u32, String>,
    budget_ms: u64,
) -> Result<Option<(u32, u64)>, String> {
    if probe() {
        return Ok(None);
    }
    let pid = spawn()?;
    let started = std::time::Instant::now();
    let mut wait_ms = 50u64;
    loop {
        std::thread::sleep(std::time::Duration::from_millis(wait_ms));
        if probe() {
            return Ok(Some((pid, started.elapsed().as_millis() as u64)));
        }
        if started.elapsed() >= std::time::Duration::from_millis(budget_ms) {
            return Err(format!(
                "linux_pkg.rqhost: spawned auto-ui-tool rqhost pid={pid} but it did not listen within {budget_ms}ms"
            ));
        }
        wait_ms = (wait_ms * 2).min(400);
    }
}

/// PLAN-107 first-fail 4: the session RQHost exits after its last window (the
/// runtime contract) and the XDG autostart runs once per login, so the next rq
/// menu launch found no listener. Clients never self-spawn on Linux, so the
/// launcher — the single entry for menu and CLI — brings the *default* host
/// back before spawning the child. A dedicated well-known name
/// (`AUTO_RQHOST_WELLKNOWN`) stays the caller's responsibility.
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
pub fn ensure_session_rqhost(render_mode: &str) -> Result<(), String> {
    use auto_ui_runtime::ui::desktop_protocol::{rqhost, transport};
    if render_mode != "rq" {
        return Ok(());
    }
    let wellknown = rqhost::wellknown_pipe();
    if wellknown != rqhost::RQHOST_PIPE {
        return Ok(());
    }
    // No launcher in this layout: nothing to bring up. The client's own adopt
    // keeps reporting the unreachable host by name (unchanged failure surface).
    let Ok(tool) = resolve_rqhost_launcher() else {
        return Ok(());
    };
    let outcome = ensure_rqhost_with(
        &|| transport::connect(&wellknown, 300).is_ok(),
        || {
            let mut cmd = Command::new(&tool);
            cmd.arg("rqhost")
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null());
            // The host outlives this launcher: its own process group, no test-runner context.
            #[cfg(unix)]
            {
                use std::os::unix::process::CommandExt;
                cmd.process_group(0);
            }
            for (key, _) in std::env::vars_os() {
                if key.to_string_lossy().starts_with("NEXTEST_") {
                    cmd.env_remove(key);
                }
            }
            cmd.spawn()
                .map(|child| child.id())
                .map_err(|e| format!("linux_pkg.rqhost: failed to spawn {}: {e}", tool.display()))
        },
        RQHOST_READY_BUDGET_MS,
    );
    match outcome {
        Ok(None) => {}
        Ok(Some((pid, ready_ms))) => eprintln!(
            "[auto-os-launch] rqhost session host absent; spawned {} pid={pid} listening after {ready_ms}ms",
            tool.display()
        ),
        Err(e) => {
            // Same let-through rule as the desktop daemon spawn: the client's adopt
            // reports the unreachable host by name; never fall back to a window.
            eprintln!("[auto-os-launch] {e} (proceeding: the client reports the unreachable host)");
        }
    }
    Ok(())
}

/// `auto-ui-tool` lookup for the host bring-up: explicit override → the wrapper
/// shipped next to this launcher (`<out>/bin/auto-ui-tool`) → the runtime's own
/// `auto` CLI resolution.
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
fn resolve_rqhost_launcher() -> Result<PathBuf, String> {
    if let Some(p) = std::env::var_os(ENV_RQHOST_LAUNCHER) {
        let p = PathBuf::from(p);
        if p.is_file() {
            return Ok(p);
        }
    }
    if let Some(dir) = std::env::current_exe()
        .ok()
        .and_then(|exe| exe.parent().map(Path::to_path_buf))
    {
        let sibling = dir.join("auto-ui-tool");
        if sibling.is_file() {
            return Ok(sibling);
        }
    }
    auto_ui_runtime::ui::desktop_protocol::rqhost::resolve_auto_cli().ok_or_else(|| {
        format!(
            "linux_pkg.rqhost: no auto-ui-tool found (lookup: {ENV_RQHOST_LAUNCHER} → launcher sibling → auto CLI)"
        )
    })
}

pub fn dispatch_cli(args: &[String]) -> Result<i32, String> {
    let mut render_desktop_entry = false;
    let mut filtered = Vec::with_capacity(args.len());
    let mut saw_dash_dash = false;
    for arg in args {
        if arg == "--" {
            saw_dash_dash = true;
        }
        if !saw_dash_dash && arg == "--render-desktop-entry" {
            render_desktop_entry = true;
            continue;
        }
        filtered.push(arg.clone());
    }
    let cfg = parse_launch_cli(&filtered)?;
    if render_desktop_entry {
        let launcher = cfg
            .current_exe
            .clone()
            .unwrap_or_else(|| PathBuf::from("ui-desktop"));
        let entry = render_launcher_desktop_entry(
            &launcher,
            &cfg.app_id,
            &cfg.render_mode,
            cfg.package_roots.first().map(PathBuf::as_path),
            cfg.release_manifest.as_deref(),
        )?;
        print!("{entry}");
        return Ok(0);
    }
    let launcher_pid = std::process::id();
    let plan = resolve_and_verify(&cfg)?;
    if cfg.verify_only {
        eprintln!(
            "[auto-os-launch] verified launcher_pid={launcher_pid} app_id={} render_mode={} target={} elf_sha256={} config_dir={} data_dir={}",
            plan.app_id,
            plan.render_mode,
            plan.entry_path.display(),
            plan.manifest.elf_sha256,
            plan.config_dir.display(),
            plan.data_dir.display()
        );
        return Ok(0);
    }
    // Unix only: the probe is the well-known UDS; on other hosts there is
    // nothing to bring up and the rq entry keeps its named failure.
    #[cfg(target_os = "linux")]
    ensure_session_rqhost(&plan.render_mode)?;
    let mut cmd = prepare_launch_command(&plan, &cfg.extra_args)?;
    let mut child = cmd
        .spawn()
        .map_err(|e| format!("linux_pkg.spawn: failed to spawn {}: {e}", plan.entry_path.display()))?;
    eprintln!(
        "[auto-os-launch] spawned launcher_pid={launcher_pid} child_pid={} app_id={} render_mode={} target={} elf_sha256={} config_dir={} data_dir={}",
        child.id(),
        plan.app_id,
        plan.render_mode,
        plan.entry_path.display(),
        plan.manifest.elf_sha256,
        plan.config_dir.display(),
        plan.data_dir.display()
    );
    let status = child
        .wait()
        .map_err(|e| format!("linux_pkg.wait: failed waiting for child: {e}"))?;
    Ok(status.code().unwrap_or(1))
}

#[cfg(test)]
mod rqhost_ensure_tests {
    use super::ensure_rqhost_with;
    use std::cell::Cell;

    #[test]
    fn listening_host_is_not_respawned() {
        let spawns = Cell::new(0);
        let out = ensure_rqhost_with(
            &|| true,
            || {
                spawns.set(spawns.get() + 1);
                Ok(1)
            },
            1_000,
        )
        .unwrap();
        assert_eq!(out, None);
        assert_eq!(spawns.get(), 0);
    }

    #[test]
    fn absent_host_is_spawned_exactly_once_until_it_listens() {
        let probes = Cell::new(0);
        let spawns = Cell::new(0);
        let out = ensure_rqhost_with(
            &|| {
                probes.set(probes.get() + 1);
                probes.get() >= 3
            },
            || {
                spawns.set(spawns.get() + 1);
                Ok(4242)
            },
            5_000,
        )
        .unwrap();
        let (pid, _) = out.expect("spawned");
        assert_eq!(pid, 4242);
        assert_eq!(spawns.get(), 1);
    }

    #[test]
    fn host_that_never_listens_is_a_named_failure_after_one_spawn() {
        let spawns = Cell::new(0);
        let err = ensure_rqhost_with(
            &|| false,
            || {
                spawns.set(spawns.get() + 1);
                Ok(7)
            },
            200,
        )
        .unwrap_err();
        assert_eq!(spawns.get(), 1);
        assert!(
            err.contains("pid=7") && err.contains("did not listen"),
            "{err}"
        );
    }

    #[test]
    fn spawn_failure_is_reported_without_retry() {
        let spawns = Cell::new(0);
        let err = ensure_rqhost_with(
            &|| false,
            || {
                spawns.set(spawns.get() + 1);
                Err("no exec".to_string())
            },
            200,
        )
        .unwrap_err();
        assert_eq!(spawns.get(), 1);
        assert_eq!(err, "no exec");
    }
}
