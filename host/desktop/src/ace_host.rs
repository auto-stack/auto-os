//! PLAN-064 B-HOST-I：桌面 ACE 派发的宿主侧——启动与授权边界。
//!
//! 分工：会话与窗口管理归 auto-ui（`launch:"ace"` → 派发臂 →
//! 桌面 RQ 逻辑窗口，显式原生模式按 PID 定位）；本模块决定**用哪个二进制、什么参数、什么环境**拉起 App，并
//! 在每次启动前核候选身份。ACE 引擎在子进程（`auto-ui-tool --internal-vm-exec-ace`
//! + `AUTO_UI_ENGINE=ace`）里运行 App 的真实源；宿主不经手 App 语义。
//!
//! 红线：
//! - **错二进制拒绝**：工具二进制的 blake3 必须与候选身份清单一致，清单
//!   缺失/失配即具名拒，不启动。
//! - **无旧 VM 回退**：引擎环境恒为 ACE 车道名之一；车道不可用/源出面由
//!   子进程具名拒（exit 1 + `VM_SESSION_FATAL:`），本模块不捕获后改道。
//! - 子进程以无控制台窗口方式拉起（工具是控制台程序；可见的控制台窗会
//!   被会话误认成 App 窗口）。
//!
//! CLI（挂在 `ui-desktop` 上）：
//! ```text
//! ui-desktop --ace-stamp-candidate [dir]      写候选身份清单（构建后调用）
//! ui-desktop --ace-launch <id[,id]> [探针选项] 真实桌面开机启动 ACE App
//!   --rq-bundle <dir>         预装 ui980 和发布版 Rust 后端，缺失或过期时拒绝启动
//!   --native-windows          原生窗（Linux 默认）
//!   --shared-windows          共用桌面输出（Windows 默认，Linux 显式开启）
//!   --ace-impl <rust|auto>     显式选择 ACE 实现轨（覆盖 AUTO_OS_ACE_IMPL；缺省 rust）
//!   --ace-engine <ace|a2r|ac>  显式选择 ACE 引擎车道（覆盖 AUTO_OS_ACE_ENGINE；缺省 ace）
//!   --aace-sdk-root <dir>      配合 --ace-stamp-candidate 登记并验签 m8.aace-sdk/1 目录
//!   --ace-probe-activate <id>  收编后再次请求启动该 App（稳定 ID 单实例聚焦取证）
//!   --ace-probe-close <id>     收编后关闭该 App（关闭回收取证）
//!   --ace-probe-reopen         关闭回收后再请求重开被关 App（关闭重开代际取证）
//!   --ace-evidence <path>      探针证据 JSON 输出路径
//!   --ace-probe-timeout-ms <n> 探针总预算（缺省 90000）
//! ```

use sha2::{Digest, Sha256};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::{mpsc, Arc};

/// 候选身份清单文件名（与三个产物同目录）。
pub const CANDIDATE_MANIFEST: &str = "ace-candidate.json";
const CANDIDATE_FORMAT: u64 = 1;
/// 候选组成：工具 + 宿主 + `auto` CLI（后者由既有 daemon/rqhost 链消费）。
#[cfg(windows)]
const TOOL_BIN_NAME: &str = "auto-ui-tool.exe";
#[cfg(not(windows))]
const TOOL_BIN_NAME: &str = "auto-ui-tool";
#[cfg(windows)]
const HOST_BIN_NAME: &str = "ui-desktop.exe";
#[cfg(not(windows))]
const HOST_BIN_NAME: &str = "ui-desktop";
#[cfg(windows)]
const CLI_BIN_NAME: &str = "auto.exe";
#[cfg(not(windows))]
const CLI_BIN_NAME: &str = "auto";
const CANDIDATE_ARTIFACTS: [&str; 3] = [TOOL_BIN_NAME, HOST_BIN_NAME, CLI_BIN_NAME];
/// ACE 引擎车道名（auto-ui `ace_desktop_selected` 的值域）。
const ACE_ENGINES: [&str; 3] = ["ace", "a2r", "ac"];
const DEFAULT_ENGINE: &str = "ace";
/// PLAN-157 (SD-157-01)：正交实现选择（与语言仓 `--ace-impl=rust|auto` 同口径）。
const ACE_IMPLS: [&str; 2] = ["rust", "auto"];
/// 允许清单覆盖的二进制名（防清单被用来指认任意路径）。
const TOOL_ENV: &str = "AUTO_UI_TOOL_BIN";
/// 宿主侧显式 ACE 引擎车道覆盖（CLI `--ace-engine` 优先于本 env）。
const ENGINE_ENV: &str = "AUTO_OS_ACE_ENGINE";
/// 宿主侧显式 ACE 实现覆盖（CLI `--ace-impl` 优先于本 env；缺省 `rust`）。
const IMPL_ENV: &str = "AUTO_OS_ACE_IMPL";
/// 离线 `m8.aace-sdk/1` 根目录环境变量。
pub const AACE_SDK_ROOT_ENV: &str = "AUTO_AACE_SDK_ROOT";

/// PLAN-157 (D-01)：正交实现轨选择。
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AceImpl {
    Rust,
    Auto,
}

impl AceImpl {
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::Rust => "rust",
            Self::Auto => "auto",
        }
    }
}

/// 解析并校验 ACE 实现轨（CLI `--ace-impl` > `AUTO_OS_ACE_IMPL` > 缺省 `rust`）。
/// 未知/空值一律 fail-closed 具名拒，绝不静默回落。
pub fn resolve_impl(cli_override: Option<&str>) -> Result<AceImpl, String> {
    let raw = match cli_override {
        Some(v) => v.to_string(),
        None => match std::env::var(IMPL_ENV) {
            Ok(v) => v,
            Err(_) => return Ok(AceImpl::Rust),
        },
    };
    match raw.trim().to_ascii_lowercase().as_str() {
        "rust" => Ok(AceImpl::Rust),
        "auto" => Ok(AceImpl::Auto),
        _ => Err(format!(
            "aace.cli/invalid-impl: 实现 `{raw}` 不受支持（仅支持 {}）；拒绝启动，不回退 RACE",
            ACE_IMPLS.join("|")
        )),
    }
}

/// 解析并校验 ACE 引擎车道（CLI `--ace-engine` > `AUTO_OS_ACE_ENGINE` > 缺省 `ace`）。
/// 非 ACE 名称（含 `vm`/`legacy`/空串）一律具名拒，绝不回退旧 VM。
pub fn resolve_engine(cli_override: Option<&str>) -> Result<String, String> {
    let raw = match cli_override {
        Some(v) => v.to_string(),
        None => match std::env::var(ENGINE_ENV) {
            Ok(v) => v,
            Err(_) => return Ok(DEFAULT_ENGINE.to_string()),
        },
    };
    let normalized = raw.trim().to_ascii_lowercase();
    if ACE_ENGINES.contains(&normalized.as_str()) {
        Ok(normalized)
    } else {
        Err(format!(
            "引擎 `{}` 非 ACE 车道（{}）；拒绝启动，不回退旧 VM",
            raw,
            ACE_ENGINES.join("|")
        ))
    }
}

fn verify_binary(path: &Path, expected: &str, manifest: &Path) -> Result<(), String> {
    let mut hasher = blake3::Hasher::new();
    std::fs::File::open(path)
        .and_then(|file| hasher.update_reader(file))
        .map_err(|e| format!("候选二进制不可读 {}: {e}", path.display()))?;
    let actual = hasher.finalize().to_hex();
    if actual.as_str() != expected {
        return Err(format!(
            "`{}` 身份失配：blake3 期望 {:.16} 实得 {:.16}（清单 {}；非同版候选，拒绝启动；不回退旧 VM）",
            path.display(),
            expected,
            actual.as_str(),
            manifest.display()
        ));
    }
    Ok(())
}

fn exe_dir() -> Result<PathBuf, String> {
    let exe = std::env::current_exe().map_err(|e| format!("current_exe: {e}"))?;
    exe.parent()
        .map(Path::to_path_buf)
        .ok_or_else(|| format!("current_exe 无父目录: {}", exe.display()))
}

fn tool_path() -> Result<PathBuf, String> {
    if let Some(p) = std::env::var_os(TOOL_ENV) {
        return Ok(PathBuf::from(p));
    }
    Ok(exe_dir()?.join(TOOL_BIN_NAME))
}

fn candidate_digests(path: &Path) -> std::io::Result<(String, String)> {
    let mut file = std::fs::File::open(path)?;
    let mut blake3 = blake3::Hasher::new();
    let mut sha256 = Sha256::new();
    let mut buffer = [0; 64 * 1024];
    loop {
        let count = file.read(&mut buffer)?;
        if count == 0 {
            break;
        }
        let bytes = &buffer[..count];
        blake3.update(bytes);
        sha256.update(bytes);
    }
    Ok((
        blake3.finalize().to_hex().to_string(),
        format!("{:x}", sha256.finalize()),
    ))
}

/// 写候选身份清单：登记启动器使用的 BLAKE3 和审计使用的 SHA-256。
pub fn stamp_candidate(dir: Option<&Path>) -> Result<PathBuf, String> {
    stamp_candidate_with_aace(dir, None)
}

/// PLAN-157 (T-02 / SD-157-01)：写候选身份清单，并可选登记已验签的 `m8.aace-sdk/1` 段。
/// 未提供 `aace_sdk_root` 时输出与历史格式逐字段兼容（无 `aace` 段）。
pub fn stamp_candidate_with_aace(
    dir: Option<&Path>,
    aace_sdk_root: Option<&Path>,
) -> Result<PathBuf, String> {
    let dir = match dir {
        Some(dir) => dir.to_path_buf(),
        None => exe_dir()?,
    };
    let mut artifacts = serde_json::Map::new();
    let mut sha256 = serde_json::Map::new();
    for name in CANDIDATE_ARTIFACTS {
        let path = dir.join(name);
        if !path.is_file() {
            if name == CLI_BIN_NAME {
                continue;
            }
            return Err(format!(
                "ace-stamp-candidate: 候选产物缺失 {}",
                path.display()
            ));
        }
        let (blake3_digest, sha256_digest) =
            candidate_digests(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        artifacts.insert(name.to_string(), blake3_digest.into());
        sha256.insert(name.to_string(), sha256_digest.into());
    }
    let mut manifest_obj = serde_json::Map::new();
    manifest_obj.insert("format".into(), CANDIDATE_FORMAT.into());
    manifest_obj.insert("plan".into(), "PLAN-064/B-HOST-I".into());
    manifest_obj.insert("artifacts".into(), artifacts.into());
    manifest_obj.insert("sha256".into(), sha256.into());

    if let Some(sdk_root) = aace_sdk_root {
        let validated = auto_host_runtime::aace_cli::validate_sdk_manifest(sdk_root)
            .map_err(|e| format!("ace-stamp-candidate AACE SDK 校验失败: {e}"))?;
        let canonical_root = std::fs::canonicalize(&validated.sdk_root)
            .map_err(|e| format!("ace-stamp-candidate canonicalize sdk_root: {e}"))?;
        let mut tools_map = serde_json::Map::new();
        for (key, rel_path, full_path) in [
            ("aac", &validated.manifest.tools.aac.rel_path, &validated.aac_path),
            (
                "ace_aac_bridge",
                &validated.manifest.tools.ace_aac_bridge.rel_path,
                &validated.bridge_path,
            ),
            ("aav", &validated.manifest.tools.aav.rel_path, &validated.aav_path),
            ("aa2r", &validated.manifest.tools.aa2r.rel_path, &validated.aa2r_path),
            (
                "auto_parser_auto",
                &validated.manifest.tools.auto_parser_auto.rel_path,
                &validated.auto_parser_auto_path,
            ),
        ] {
            let (b3, s256) = candidate_digests(full_path)
                .map_err(|e| format!("AACE SDK 工具 {key} ({}): {e}", full_path.display()))?;
            tools_map.insert(
                key.to_string(),
                serde_json::json!({
                    "rel_path": rel_path,
                    "blake3": b3,
                    "sha256": s256,
                }),
            );
        }
        manifest_obj.insert(
            "aace".into(),
            serde_json::json!({
                "schema": validated.manifest.schema,
                "sdk_root": canonical_root.to_string_lossy(),
                "sdk_version": validated.manifest.sdk_version,
                "sdk_digest": validated.manifest.sdk_digest,
                "frontend_digest": validated.manifest.frontend_digest,
                "target_triple": validated.manifest.target_triple,
                "tools": tools_map,
            }),
        );
    }

    let manifest = serde_json::Value::Object(manifest_obj);
    let path = dir.join(CANDIDATE_MANIFEST);
    std::fs::write(
        &path,
        serde_json::to_vec_pretty(&manifest).map_err(|e| e.to_string())?,
    )
    .map_err(|e| format!("ace-stamp-candidate: {}: {e}", path.display()))?;
    eprintln!("[ace-host] candidate stamped -> {}", path.display());
    Ok(path)
}

/// PLAN-157：已通过 `m8.aace-sdk/1` 与 BLAKE3 双重校验的 AACE SDK 候选绑定。
#[derive(Clone, Debug)]
pub struct VerifiedAaceCandidate {
    pub sdk_root: PathBuf,
    pub sdk_digest: String,
    pub tools: Vec<(String, PathBuf, String)>,
}

impl VerifiedAaceCandidate {
    fn verify_from_manifest(value: &serde_json::Value, manifest: &Path) -> Result<Self, String> {
        let Some(aace) = value.get("aace").and_then(|v| v.as_object()) else {
            return Err(format!(
                "aace.sdk/missing-candidate-section: `--ace-impl=auto` 要求候选清单含 `aace` 段（{}）；请用 `ui-desktop --ace-stamp-candidate --aace-sdk-root <sdk>` 重签，拒绝回落 RACE",
                manifest.display()
            ));
        };
        let sdk_root_str = aace
            .get("sdk_root")
            .and_then(|v| v.as_str())
            .filter(|s| !s.trim().is_empty())
            .ok_or_else(|| {
                format!(
                    "aace.sdk/bad-candidate-section: 清单 `aace.sdk_root` 缺失（{}）",
                    manifest.display()
                )
            })?;
        let expected_digest = aace
            .get("sdk_digest")
            .and_then(|v| v.as_str())
            .filter(|s| !s.trim().is_empty())
            .ok_or_else(|| {
                format!(
                    "aace.sdk/bad-candidate-section: 清单 `aace.sdk_digest` 缺失（{}）",
                    manifest.display()
                )
            })?;
        let sdk_root = PathBuf::from(sdk_root_str);
        let validated = auto_host_runtime::aace_cli::validate_sdk_manifest(&sdk_root).map_err(
            |e| {
                format!(
                    "aace.sdk/validation-failed: AACE SDK `{}` 验签失败（{e}）；拒绝启动，不回落 RACE",
                    sdk_root.display()
                )
            },
        )?;
        if validated.manifest.sdk_digest != expected_digest {
            return Err(format!(
                "aace.sdk/digest-mismatch: 清单记录 sdk_digest `{:.16}` 与 SDK 实得 `{:.16}` 不符；拒绝启动，不回落 RACE",
                expected_digest, validated.manifest.sdk_digest
            ));
        }
        let Some(tools_obj) = aace.get("tools").and_then(|v| v.as_object()) else {
            return Err(format!(
                "aace.sdk/bad-candidate-section: 清单 `aace.tools` 缺失（{}）",
                manifest.display()
            ));
        };
        let mut tools = Vec::with_capacity(5);
        for (key, expected_rel) in [
            ("aac", validated.manifest.tools.aac.rel_path.as_str()),
            (
                "ace_aac_bridge",
                validated.manifest.tools.ace_aac_bridge.rel_path.as_str(),
            ),
            ("aav", validated.manifest.tools.aav.rel_path.as_str()),
            ("aa2r", validated.manifest.tools.aa2r.rel_path.as_str()),
            (
                "auto_parser_auto",
                validated.manifest.tools.auto_parser_auto.rel_path.as_str(),
            ),
        ] {
            let entry = tools_obj.get(key).and_then(|v| v.as_object()).ok_or_else(|| {
                format!(
                    "aace.sdk/bad-candidate-section: 清单 `aace.tools.{key}` 缺失（{}）",
                    manifest.display()
                )
            })?;
            let rel_path = entry
                .get("rel_path")
                .and_then(|v| v.as_str())
                .ok_or_else(|| format!("aace.sdk/bad-candidate-section: `aace.tools.{key}.rel_path` 缺失"))?;
            if rel_path != expected_rel {
                return Err(format!(
                    "aace.sdk/rel-path-mismatch: 清单 `aace.tools.{key}.rel_path` 为 `{rel_path}`，与已验证 SDK 预期 `{expected_rel}` 不符（{}）；拒绝启动，不回落 RACE",
                    manifest.display()
                ));
            }
            let expected_b3 = entry
                .get("blake3")
                .and_then(|v| v.as_str())
                .ok_or_else(|| format!("aace.sdk/bad-candidate-section: `aace.tools.{key}.blake3` 缺失"))?;
            let full = sdk_root.join(rel_path);
            verify_binary(&full, expected_b3, manifest)?;
            tools.push((key.to_string(), full, expected_b3.to_string()));
        }
        Ok(Self {
            sdk_root,
            sdk_digest: validated.manifest.sdk_digest,
            tools,
        })
    }

    fn verify_tools_intact(&self, manifest: &Path) -> Result<(), String> {
        for (_key, path, expected_b3) in &self.tools {
            verify_binary(path, expected_b3, manifest)?;
        }
        Ok(())
    }
}

/// 已核验的 ACE 候选（工具路径 + 身份清单对其的指纹 + 实现轨 + 选定 ACE 引擎车道）。
#[derive(Clone, Debug)]
pub struct AceHost {
    pub tool: PathBuf,
    pub tool_digest: String,
    pub manifest: PathBuf,
    pub ace_impl: AceImpl,
    pub engine: String,
    pub aace_sdk: Option<VerifiedAaceCandidate>,
}

impl AceHost {
    /// 装载候选（缺省实现轨 `rust` + 缺省引擎车道或 `AUTO_OS_ACE_ENGINE`）。
    #[allow(dead_code)]
    pub fn load() -> Result<Self, String> {
        Self::load_with_impl_and_engine(None, None)
    }

    /// 装载候选：校验引擎车道、定位工具二进制、读身份清单、取工具指纹。
    /// 每次 App 启动前仍比对实际工具，拒绝候选装载后被替换的文件。
    pub fn load_with_engine(cli_engine: Option<&str>) -> Result<Self, String> {
        Self::load_with_impl_and_engine(None, cli_engine)
    }

    /// PLAN-157：按正交 `--ace-impl` × `--ace-engine` 装载并校验候选。
    pub fn load_with_impl_and_engine(
        cli_impl: Option<&str>,
        cli_engine: Option<&str>,
    ) -> Result<Self, String> {
        Self::load_candidate(cli_impl, cli_engine, None)
    }

    fn load_candidate(
        cli_impl: Option<&str>,
        cli_engine: Option<&str>,
        shared_desktop: Option<&Path>,
    ) -> Result<Self, String> {
        let ace_impl = resolve_impl(cli_impl)?;
        let engine = resolve_engine(cli_engine)?;
        let tool = tool_path()?;
        let manifest = match std::env::var_os("AUTO_OS_ACE_CANDIDATE_MANIFEST") {
            Some(p) => PathBuf::from(p),
            None => exe_dir()?.join(CANDIDATE_MANIFEST),
        };
        let text = std::fs::read_to_string(&manifest).map_err(|_| {
            format!(
                "ACE 派发未接线：候选身份清单缺失（{}）——先构建候选并执行 `ui-desktop --ace-stamp-candidate`",
                manifest.display()
            )
        })?;
        let value: serde_json::Value =
            serde_json::from_str(&text).map_err(|e| format!("候选身份清单损坏: {e}"))?;
        if value["format"].as_u64() != Some(CANDIDATE_FORMAT) {
            return Err(format!(
                "候选身份清单格式不符（期望 format={CANDIDATE_FORMAT}）：{}",
                manifest.display()
            ));
        }
        let tool_digest = value["artifacts"][TOOL_BIN_NAME]
            .as_str()
            .or_else(|| value["artifacts"]["auto-ui-tool.exe"].as_str())
            .ok_or_else(|| {
                format!(
                    "候选身份清单未登记 {TOOL_BIN_NAME}：{}",
                    manifest.display()
                )
            })?
            .to_string();
        // PLAN-157 (D-04)：`rust` 轨完全忽略 `aace` 段（零额外 IO/探测）；`auto` 轨强制验签。
        let aace_sdk = match ace_impl {
            AceImpl::Rust => None,
            AceImpl::Auto => Some(VerifiedAaceCandidate::verify_from_manifest(&value, &manifest)?),
        };
        let mut host = Self {
            tool,
            tool_digest,
            manifest,
            ace_impl,
            engine,
            aace_sdk,
        };
        if let Some(desktop) = shared_desktop {
            // 编译 Shell 由 AutoUI 单独孵化。沿用这次读取的同一份清单，
            // 以实际宿主路径及 Shell 即将执行的工具为准，避免只验同名副本。
            let expected = value["artifacts"][HOST_BIN_NAME]
                .as_str()
                .ok_or_else(|| format!("候选身份清单未登记 {HOST_BIN_NAME}"))?;
            host.tool = std::path::absolute(&host.tool).map_err(|e| format!("{TOOL_ENV}: {e}"))?;
            if host.tool.to_str().is_none_or(|p| p.trim() != p) {
                return Err(format!("{TOOL_ENV} 不是有效的 Shell 工具路径"));
            }
            verify_binary(&host.tool, &host.tool_digest, &host.manifest)?;
            verify_binary(desktop, expected, &host.manifest)?;
        }
        Ok(host)
    }

    fn command(&self, launch: &Launch) -> Result<std::process::Command, String> {
        let Some(entry) = launch.entry.as_deref() else {
            return Err(format!("注册表未给出 `{}` 的入口源路径", launch.app));
        };
        if !launch
            .engine
            .iter()
            .any(|e| ACE_ENGINES.contains(&e.as_str()))
        {
            return Err(format!(
                "引擎 `{}` 非 ACE 车道（{}）",
                launch.engine.join(","),
                ACE_ENGINES.join("|")
            ));
        }
        verify_binary(&self.tool, &self.tool_digest, &self.manifest)?;
        if let Some(aace) = &self.aace_sdk {
            aace.verify_tools_intact(&self.manifest)?;
        }
        let mut cmd = std::process::Command::new(&self.tool);
        cmd.arg("--internal-vm-exec-ace").arg(entry);
        for engine in &launch.engine {
            cmd.env("AUTO_UI_ENGINE", engine);
        }
        cmd.env("AUTO_UI_IMPL", self.ace_impl.as_str());
        if let Some(aace) = &self.aace_sdk {
            cmd.env(AACE_SDK_ROOT_ENV, &aace.sdk_root);
            cmd.env("AUTO_AACE_SDK_DIGEST", &aace.sdk_digest);
        } else {
            cmd.env_remove(AACE_SDK_ROOT_ENV);
            cmd.env_remove("AUTO_AACE_SDK_DIGEST");
        }
        cmd.env("AUTO_UI_IN_DESKTOP", "1")
            .stdin(std::process::Stdio::null())
            .stdout(std::process::Stdio::null())
            .stderr(if std::env::var_os("AUTO_OUTPROC_STDERR").is_some() {
                std::process::Stdio::inherit()
            } else {
                std::process::Stdio::null()
            });
        // 工具是控制台程序：无控制台窗口拉起（可见控制台会被会话按 pid
        // 误认成 App 窗口）。
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }
        Ok(cmd)
    }
}

/// 宿主启动器的输入（镜像 auto-ui `AceLaunch`；独立类型以免宿主依赖其字段布局）。
#[derive(Clone, Debug)]
pub struct Launch {
    pub app: String,
    pub entry: Option<PathBuf>,
    pub engine: Vec<String>,
}

impl Launch {
    fn from_auto_ui(launch: &auto_ui_runtime::ui::session::AceLaunch, engine: &str) -> Self {
        Self {
            app: launch.app.clone(),
            entry: launch.entry.clone(),
            engine: vec![engine.to_string()],
        }
    }
}

fn configure_bundle(
    command: &mut std::process::Command,
    root: &Path,
    id: &str,
) -> Result<(), String> {
    let app = Path::new(id);
    if !id.starts_with(|c: char| c.is_ascii_alphanumeric())
        || !id
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"._-".contains(&c))
    {
        return Err(format!("invalid bundled app ID: {}", id));
    }
    let provider = root.join("provider");
    let stamp = std::fs::read_to_string(provider.join("out/f0-build-stamp.txt"))
        .map_err(|e| format!("missing packaged ui980 provider: {e}"))?;
    let rustc = stamp
        .lines()
        .nth(2)
        .filter(|s| s.starts_with("rustc "))
        .ok_or("invalid packaged ui980 provider identity")?;
    command
        .env("ACE_NODE_DESKTOP_ROOT", provider)
        .env("ACE_NODE_DESKTOP_PREPARED_RUSTC", rustc)
        .env("AUTO_OS_PREPARED_BACKEND", root.join("backends").join(app));
    Ok(())
}

/// PLAN-113: Resolve the native `auto-scape` executable path for desktop launch.
/// Precedence:
/// 1. Explicit `AUTO_SCAPE_BIN` override (fails loudly if set to a missing file).
/// 2. Sibling binary beside `ui-desktop`.
/// 3. Repo root inferred from `entry` (`target/release`, then `target/debug`).
/// 4. Sibling repo `../../../auto-scape/target/{release,debug}`.
pub fn resolve_native_autoscape_bin(entry: Option<&Path>) -> Result<PathBuf, String> {
    #[cfg(windows)]
    let bin_name = "auto-scape.exe";
    #[cfg(not(windows))]
    let bin_name = "auto-scape";

    if let Some(override_raw) = std::env::var_os("AUTO_SCAPE_BIN") {
        let override_str = override_raw.to_string_lossy();
        if !override_str.trim().is_empty() {
            let path = PathBuf::from(&override_raw);
            if path.is_file() {
                return Ok(path);
            }
            return Err(format!(
                "AUTO_SCAPE_BIN 指向的文件不存在：{}",
                path.display()
            ));
        }
    }

    if let Ok(dir) = exe_dir() {
        let sibling = dir.join(bin_name);
        if sibling.is_file() {
            return Ok(sibling);
        }
    }

    if let Some(entry_path) = entry {
        if let Some(root) = entry_path
            .ancestors()
            .find(|p| p.join("Cargo.toml").is_file() || p.join("pac.at").is_file())
        {
            for profile in ["release", "debug"] {
                let candidate = root.join("target").join(profile).join(bin_name);
                if candidate.is_file() {
                    return Ok(candidate);
                }
            }
        }
    }

    let workspace_sibling = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("..")
        .join("..")
        .join("..")
        .join("auto-scape");
    for profile in ["release", "debug"] {
        let candidate = workspace_sibling.join("target").join(profile).join(bin_name);
        if candidate.is_file() {
            return Ok(candidate);
        }
    }

    Err("auto-scape 原生二进制缺失：请先构建 auto-scape 或设置 AUTO_SCAPE_BIN".to_string())
}

/// PLAN-113: Build a `Command` launching native `auto-scape` inside `ui-desktop`.
/// Does not pass `--render-mode=desktop` explicitly because `VirtualWindow::prepare`
/// injects `AUTO_OS_RQ_ENDPOINT`/`AUTO_OS_RQ_ROUTE`/`AUTO_OS_RQ_APP` for shared-window
/// mode while `--native-windows` strips `AUTO_OS_RQ_ENDPOINT` for independent fallback.
pub fn build_native_autoscape_command(
    launch: &auto_ui_runtime::ui::session::AceLaunch,
) -> Result<std::process::Command, String> {
    let bin = resolve_native_autoscape_bin(launch.entry.as_deref())?;
    let mut cmd = std::process::Command::new(&bin);
    cmd.env("AUTO_UI_IN_DESKTOP", "1")
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(if std::env::var_os("AUTO_OUTPROC_STDERR").is_some() {
            std::process::Stdio::inherit()
        } else {
            std::process::Stdio::null()
        });
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    Ok(cmd)
}

/// PLAN-115 (ACS-16B): Attach a validated `acs-route/1` navigation intent onto
/// an ACE child `Command` via environment variables only (never invokes a shell
/// or alters legacy `autoos.launch\t<id>`).
#[allow(dead_code)]
pub fn apply_acs_route(cmd: &mut std::process::Command, route: &crate::acs::ValidatedRoute) {
    crate::acs::apply_route_env(cmd, route);
}

/// 装入会话的启动器（显式引擎车道覆盖，None = 读 `AUTO_OS_ACE_ENGINE` 或缺省 `ace`）。
/// 候选/引擎不可用时装入的启动器对每次启动都返回具名拒绝——桌面照常启动，
/// `launch:"ace"` 的 App 逐个被拒，其余 App 不受影响。
#[allow(dead_code)]
pub fn launcher_with_engine(
    cli_engine: Option<&str>,
    bundle: Option<PathBuf>,
) -> auto_ui_runtime::ui::session::AceLauncher {
    launcher_with_impl_and_engine(None, cli_engine, bundle)
}

/// PLAN-157：正交 `--ace-impl` × `--ace-engine` 桌面启动器。
pub fn launcher_with_impl_and_engine(
    cli_impl: Option<&str>,
    cli_engine: Option<&str>,
    bundle: Option<PathBuf>,
) -> auto_ui_runtime::ui::session::AceLauncher {
    launcher(AceHost::load_with_impl_and_engine(cli_impl, cli_engine), bundle)
}

/// Shell 与 ACE 启动器绑定到同一份已核验的候选，避免二次解析清单。
#[allow(dead_code)]
pub fn shared_launcher_with_engine(
    cli_engine: Option<&str>,
    bundle: Option<PathBuf>,
) -> Result<auto_ui_runtime::ui::session::AceLauncher, String> {
    shared_launcher_with_impl_and_engine(None, cli_engine, bundle)
}

/// PLAN-157：共享桌面模式下的正交 `--ace-impl` × `--ace-engine` 启动器。
pub fn shared_launcher_with_impl_and_engine(
    cli_impl: Option<&str>,
    cli_engine: Option<&str>,
    bundle: Option<PathBuf>,
) -> Result<auto_ui_runtime::ui::session::AceLauncher, String> {
    let exe = std::env::current_exe().map_err(|e| format!("current_exe: {e}"))?;
    let host = AceHost::load_candidate(cli_impl, cli_engine, Some(&exe))?;
    std::env::set_var(TOOL_ENV, &host.tool);
    Ok(launcher(Ok(host), bundle))
}

fn launcher(
    host: Result<AceHost, String>,
    bundle: Option<PathBuf>,
) -> auto_ui_runtime::ui::session::AceLauncher {
    Arc::new(
        move |launch: &auto_ui_runtime::ui::session::AceLaunch| {
            if launch.app == "auto-scape" {
                return build_native_autoscape_command(launch);
            }
            match &host {
                Ok(host) => {
                    let mut command = host.command(&Launch::from_auto_ui(launch, &host.engine))?;
                    command.env_remove("AUTO_OS_PREPARED_BACKEND");
                    if let Some(root) = &bundle {
                        configure_bundle(&mut command, root, &launch.app)?;
                    }
                    Ok(command)
                }
                Err(reason) => Err(reason.clone()),
            }
        },
    )
}

/// 取旗标的值（支持 `--flag <value>` 与 `--flag=<value>`；缺席 = None）。
pub fn flag_value(args: &[String], flag: &str) -> Option<String> {
    let prefix = format!("{flag}=");
    for (idx, arg) in args.iter().enumerate() {
        if arg == flag {
            return args.get(idx + 1).cloned();
        }
        if let Some(rest) = arg.strip_prefix(&prefix) {
            return Some(rest.to_string());
        }
    }
    None
}

/// PLAN-157 (NC-01)：严格读取 `--ace-impl` 旗标——若用户显式传入 `--ace-impl`
/// 但未给出值（或紧跟下一个 `--` 旗标），必须 fail-closed 拒收，不得静默退回默认 `rust`。
pub fn resolve_impl_from_args(args: &[String]) -> Result<AceImpl, String> {
    let prefix = "--ace-impl=";
    for (idx, arg) in args.iter().enumerate() {
        if arg == "--ace-impl" {
            let Some(val) = args.get(idx + 1).filter(|v| !v.starts_with("--")) else {
                return Err(
                    "aace.cli/invalid-impl: `--ace-impl` 缺少取值（仅支持 rust|auto）；拒绝启动，不回退 RACE"
                        .to_string(),
                );
            };
            return resolve_impl(Some(val));
        }
        if let Some(rest) = arg.strip_prefix(prefix) {
            return resolve_impl(Some(rest));
        }
    }
    resolve_impl(None)
}

/// PLAN-157 Phase 1 review Note #3: strictly parse optional `--aace-sdk-root <dir>`
/// so a bare `--aace-sdk-root` or `--aace-sdk-root=` fails closed instead of silently
/// omitting the `aace` section from the stamped candidate manifest.
pub fn resolve_optional_path_flag(args: &[String], flag: &str) -> Result<Option<PathBuf>, String> {
    let prefix = format!("{flag}=");
    for (idx, arg) in args.iter().enumerate() {
        if arg == flag {
            let Some(val) = args
                .get(idx + 1)
                .filter(|v| !v.starts_with("--") && !v.trim().is_empty())
            else {
                return Err(format!(
                    "aace.cli/invalid-flag-value: `{flag}` 缺少取值；拒绝静默忽略"
                ));
            };
            return Ok(Some(PathBuf::from(val)));
        }
        if let Some(rest) = arg.strip_prefix(&prefix) {
            if rest.trim().is_empty() {
                return Err(format!(
                    "aace.cli/invalid-flag-value: `{flag}=` 取值为空；拒绝静默忽略"
                ));
            }
            return Ok(Some(PathBuf::from(rest)));
        }
    }
    Ok(None)
}

/// 取可选位置值旗标（忽略紧随其后的下一个 `--...` 开关）。
pub fn optional_flag_value(args: &[String], flag: &str) -> Option<String> {
    let prefix = format!("{flag}=");
    for (idx, arg) in args.iter().enumerate() {
        if arg == flag {
            return args
                .get(idx + 1)
                .filter(|next| !next.starts_with("--"))
                .cloned();
        }
        if let Some(rest) = arg.strip_prefix(&prefix) {
            return (!rest.is_empty()).then(|| rest.to_string());
        }
    }
    None
}

/// 会话返回后收探针证据：落盘到 `--ace-evidence <path>`；判据不成立 → Err
/// （宿主以码 1 退）。无探针 = no-op。
pub fn finish_probe(probe: Option<&Probe>, args: &[String]) -> Result<(), std::io::Error> {
    let Some(probe) = probe else {
        return Ok(());
    };
    let evidence = probe.evidence();
    let pass = evidence["pass"].as_bool().unwrap_or(false);
    if let Some(path) = flag_value(args, "--ace-evidence") {
        if let Some(dir) = Path::new(&path).parent() {
            let _ = std::fs::create_dir_all(dir);
        }
        std::fs::write(
            &path,
            serde_json::to_vec_pretty(&evidence).map_err(std::io::Error::other)?,
        )
        .map_err(|e| std::io::Error::other(format!("ace evidence {path}: {e}")))?;
        eprintln!("[ace-host] probe evidence -> {path} (pass={pass})");
    }
    if pass {
        Ok(())
    } else {
        Err(std::io::Error::other(format!(
            "ACE 桌面腿判据未成立：{}",
            serde_json::to_string(&evidence).unwrap_or_default()
        )))
    }
}

// ---------------------------------------------------------------------------
// 探针（真实验收取证）：等全部开机启动项收编 → 可选关闭其一 → 观察回收 →
// 请求宿主退出。结果经通道交回主线程落盘。
// ---------------------------------------------------------------------------

#[derive(Clone, Debug)]
pub struct ProbeOptions {
    pub native_windows: bool,
    pub expect: Vec<String>,
    pub activate: Option<String>,
    pub close: Option<String>,
    pub reopen: bool,
    pub engine: String,
    pub timeout_ms: u64,
}

fn records() -> Vec<auto_ui_runtime::ui::session::AceAppRecord> {
    auto_ui_runtime::ui::session::ace_dispatch_ledger()
}

fn docked(id: &str) -> Option<auto_ui_runtime::ui::session::AceAppRecord> {
    records()
        .into_iter()
        .rev()
        .find(|r| r.app == id && r.state == auto_ui_runtime::ui::session::AceAppState::Docked)
}

fn snapshot(ids: &[String]) -> serde_json::Value {
    let all = records();
    let rows: Vec<serde_json::Value> = ids
        .iter()
        .map(|id| {
            let r = all.iter().rev().find(|r| r.app == *id);
            serde_json::json!({
                "app": id,
                "state": r.map(|r| format!("{:?}", r.state)),
                "pid": r.map(|r| r.pid),
                "slot": r.and_then(|r| r.slot),
                "hwnd": r.and_then(|r| r.hwnd),
                "rq_surface": r.and_then(|r| r.rq_surface),
                "generation": r.map(|r| r.generation),
                "activations": r.map(|r| r.activations),
                "daemon_url": r.and_then(|r| r.daemon_url.clone()),
            })
        })
        .collect();
    serde_json::Value::Array(rows)
}

/// 运行探针，返回证据 JSON（`pass` = 全部判据成立）。
pub fn run_probe(opts: &ProbeOptions) -> serde_json::Value {
    // Optional repeated lifecycle measurement on the *same* desktop. Keep
    // normal verification single-shot and its evidence schema unchanged.
    let rounds = if opts.reopen && !opts.native_windows
        && std::env::var_os("AUTO_OS_RQ_METRICS").is_some()
    {
        std::env::var("AUTO_OS_RQ_PROBE_CYCLES").ok()
            .and_then(|s| s.parse::<usize>().ok())
            .unwrap_or(1).clamp(1, 32)
    } else {
        1
    };
    let mut evidence = probe_once(opts, rounds > 1);
    if rounds > 1 {
        let mut cycles = vec![evidence.clone()];
        while cycles.len() < rounds && cycles.last().is_some_and(|v| v["pass"] == true) {
            cycles.push(probe_once(opts, true));
        }
        evidence["pass"] = serde_json::json!(
            cycles.len() == rounds && cycles.iter().all(|v| v["pass"] == true)
        );
        evidence["cycles"] = serde_json::Value::Array(cycles);
    }
    auto_ui_runtime::ui::iced::renderer::request_host_exit();
    evidence
}

fn probe_once(opts: &ProbeOptions, sample: bool) -> serde_json::Value {
    use auto_ui_runtime::ui::session::AceAppState;
    let started = std::time::Instant::now();
    let budget = std::time::Duration::from_millis(opts.timeout_ms);
    let wait_for = |pred: &dyn Fn() -> bool| -> bool {
        let deadline = std::time::Instant::now() + budget;
        while std::time::Instant::now() < deadline {
            if pred() {
                return true;
            }
            std::thread::sleep(std::time::Duration::from_millis(50));
        }
        false
    };
    let ids = opts.expect.clone();
    let all_docked = wait_for(&|| ids.iter().all(|id| docked(id).is_some()));
    let docked_at = started.elapsed().as_millis();
    let phase_docked = snapshot(&ids);
    let live: Vec<_> = ids.iter().filter_map(|id| docked(id)).collect();
    let distinct = |f: &dyn Fn(&auto_ui_runtime::ui::session::AceAppRecord) -> u64| {
        let values: Vec<u64> = live.iter().map(f).collect();
        !values.is_empty()
            && (values.len() >= 2 || !opts.native_windows)
            && values
                .iter()
                .enumerate()
                .all(|(i, v)| !values[..i].contains(v))
    };
    let desktop_pid = std::process::id();
    let visible = auto_ui_runtime::ui::native_dock::win32::list_top_level_windows();
    let desktop_windows = visible
        .iter()
        .filter(|(_, pid, _)| *pid == desktop_pid)
        .count();
    let app_windows = live
        .iter()
        .filter(|app| {
            auto_ui_runtime::ui::native_dock::win32::find_top_level_by_pid(app.pid).is_some()
        })
        .count();
    let isolated = all_docked
        && distinct(&|r| r.pid as u64)
        && distinct(&|r| r.slot.unwrap_or(0))
        && if opts.native_windows {
            live.iter().all(|r| r.hwnd.is_some()) && distinct(&|r| r.hwnd.unwrap_or(0) as u64)
        } else {
            desktop_windows == 1
                && app_windows == 0
                && live
                    .iter()
                    .all(|r| r.hwnd.is_none() && r.rq_surface.is_some())
                && distinct(&|r| r.rq_surface.unwrap_or_default())
        };

    // 可选阶段 1：稳定 ID 单实例激活——同 id 再次 LaunchApp 不重孵第二进程，
    // 保持原 pid/slot/hwnd 且 activations 递增。
    let mut activate = serde_json::Value::Null;
    let mut activate_ok = false;
    if let Some(act_id) = opts.activate.as_deref() {
        if let Some(before) = docked(act_id) {
            auto_ui_runtime::ui::session::request_ace_launch(act_id);
            let bumped =
                wait_for(&|| docked(act_id).is_some_and(|r| r.activations > before.activations));
            let after = docked(act_id);
            let docked_count = records()
                .iter()
                .filter(|r| r.app == act_id && r.state == AceAppState::Docked)
                .count();
            let same_instance = after.as_ref().is_some_and(|a| {
                a.pid == before.pid
                    && a.slot == before.slot
                    && a.hwnd == before.hwnd
                    && a.rq_surface == before.rq_surface
            });
            activate_ok = bumped && same_instance && docked_count == 1;
            activate = serde_json::json!({
                "app": act_id,
                "pid": before.pid,
                "slot": before.slot,
                "hwnd": before.hwnd,
                "activations_before": before.activations,
                "activations_after": after.as_ref().map(|a| a.activations),
                "docked_count": docked_count,
                "same_instance": same_instance,
                "ok": activate_ok,
            });
        }
    }

    // 可选阶段 2：关闭回收（WM_CLOSE → 精确匹配被关 pid 转 Exited，其余仍 Docked）。
    let mut close = serde_json::Value::Null;
    let mut close_ok = false;
    let mut closed_target: Option<auto_ui_runtime::ui::session::AceAppRecord> = None;
    let mut other_baselines: Vec<(String, u32, Option<u64>, Option<isize>)> = Vec::new();
    if let Some(close_id) = opts.close.as_deref() {
        if let Some(target) = docked(close_id) {
            let others: Vec<String> = ids
                .iter()
                .filter(|id| id.as_str() != close_id)
                .cloned()
                .collect();
            other_baselines = others
                .iter()
                .filter_map(|id| docked(id).map(|r| (id.clone(), r.pid, r.slot, r.hwnd)))
                .collect();
            let others_unchanged = || {
                other_baselines.len() == others.len()
                    && other_baselines.iter().all(|(id, pid, slot, hwnd)| {
                        docked(id)
                            .is_some_and(|r| r.pid == *pid && r.slot == *slot && r.hwnd == *hwnd)
                    })
            };
            if sample {
                std::thread::sleep(std::time::Duration::from_millis(1000));
            }
            let others_before = others_unchanged();
            #[cfg(windows)]
            let sent = target.hwnd.is_some()
                && auto_ui_runtime::ui::native_dock::win32::request_close(
                    auto_ui_runtime::ui::native_dock::NativeHwnd(target.hwnd.unwrap_or(0)),
                )
                .is_ok();
            #[cfg(not(windows))]
            let sent = false;
            let sent = if let (None, Some(slot)) = (target.hwnd, target.slot) {
                auto_ui_runtime::ui::session::request_ace_close(slot);
                true
            } else {
                sent
            };
            let closed_pid = target.pid;
            let reclaimed = wait_for(&|| {
                records().iter().any(|r| {
                    r.app == close_id && r.pid == closed_pid && r.state == AceAppState::Exited
                })
            });
            std::thread::sleep(std::time::Duration::from_millis(if sample { 2000 } else { 200 }));
            let others_after = others_unchanged();
            close_ok = sent && reclaimed && others_before && others_after;
            close = serde_json::json!({
                "app": close_id,
                "closed_pid": closed_pid,
                "wm_close_sent": sent && target.hwnd.is_some(),
                "rq_close_sent": sent && target.hwnd.is_none(),
                "reclaimed": reclaimed,
                "others_still_docked_before": others_before,
                "others_still_docked_after": others_after,
                "after": snapshot(&ids),
            });
            closed_target = Some(target);
        }
    }

    // 可选阶段 3：关闭重开——再次按稳定 ID 启动已关 App，验证新代际/新进程/新窗、
    // daemon 重连与其余 App 原实例不受影响。
    let mut reopen = serde_json::Value::Null;
    let mut reopen_ok = false;
    if opts.reopen {
        if let (Some(close_id), Some(prev)) = (opts.close.as_deref(), closed_target.as_ref()) {
            if close_ok {
                auto_ui_runtime::ui::session::request_ace_launch(close_id);
                let redocked = wait_for(&|| {
                    docked(close_id)
                        .is_some_and(|r| r.generation > prev.generation && r.pid != prev.pid)
                });
                let after = docked(close_id);
                let others_unchanged = other_baselines.iter().all(|(id, pid, slot, hwnd)| {
                    docked(id).is_some_and(|r| r.pid == *pid && r.slot == *slot && r.hwnd == *hwnd)
                });
                let distinct_from_old = after.as_ref().is_some_and(|a| {
                    a.pid != prev.pid
                        && a.slot != prev.slot
                        && (if opts.native_windows {
                            a.hwnd != prev.hwnd
                        } else {
                            a.hwnd.is_none()
                                && a.rq_surface.is_some()
                                && a.rq_surface != prev.rq_surface
                                && auto_ui_runtime::ui::native_dock::win32::find_top_level_by_pid(
                                    a.pid,
                                )
                                .is_none()
                        })
                        && a.generation > prev.generation
                        && a.app == close_id
                });
                reopen_ok = redocked && distinct_from_old && others_unchanged;
                reopen = serde_json::json!({
                    "app": close_id,
                    "old_pid": prev.pid,
                    "old_generation": prev.generation,
                    "old_daemon_url": prev.daemon_url,
                    "new_pid": after.as_ref().map(|a| a.pid),
                    "new_slot": after.as_ref().and_then(|a| a.slot),
                    "new_hwnd": after.as_ref().and_then(|a| a.hwnd),
                    "new_rq_surface": after.as_ref().and_then(|a| a.rq_surface),
                    "new_generation": after.as_ref().map(|a| a.generation),
                    "new_daemon_url": after.as_ref().and_then(|a| a.daemon_url.clone()),
                    "others_still_docked_after": others_unchanged,
                    "ok": reopen_ok,
                    "after": snapshot(&ids),
                });
            }
        }
    }

    // 主题/pin/配置保持快照（真实桌面退出前采集）。
    let cfg = auto_ui_runtime::ui::desktop_config::load();
    let theme_policy_dark =
        auto_ui_runtime::ui::theme_policy::current().and_then(|p| p.resolved_dark());

    let expected_activate = opts.activate.is_some();
    let expected_close = opts.close.is_some();
    let expected_reopen = opts.reopen;
    serde_json::json!({
        "plan": if opts.native_windows { "PLAN-064/B-HOST-I" } else { "PLAN-075" },
        "engine": opts.engine,
        "boot_launch": ids,
        "all_docked": all_docked,
        "docked": phase_docked,
        "isolated_processes_windows_slots": opts.native_windows && isolated,
        "shared_desktop_rq": !opts.native_windows && isolated,
        "desktop_pid": desktop_pid,
        "desktop_titled_windows": desktop_windows,
        "apps_with_visible_windows": app_windows,
        "activate": activate,
        "activate_ok": activate_ok,
        "close": close,
        "close_reclaim_ok": close_ok,
        "reopen": reopen,
        "reopen_ok": reopen_ok,
        "config_dark_theme": cfg.dark_theme,
        "config_dock_pinned": cfg.dock_pinned,
        "theme_policy_dark": theme_policy_dark,
        "docked_after_ms": docked_at,
        "elapsed_ms": started.elapsed().as_millis(),
        "pass": all_docked
            && isolated
            && (!expected_activate || activate_ok)
            && (!expected_close || close_ok)
            && (!expected_reopen || reopen_ok),
    })
}

/// 后台探针线程句柄：主线程在会话返回后取证据。
pub struct Probe {
    rx: mpsc::Receiver<serde_json::Value>,
}

impl Probe {
    pub fn start(opts: ProbeOptions) -> Self {
        let (tx, rx) = mpsc::channel();
        std::thread::Builder::new()
            .name("ace-host-probe".into())
            .spawn(move || {
                let evidence = run_probe(&opts);
                let _ = tx.send(evidence);
            })
            .expect("spawn ace-host-probe");
        Self { rx }
    }

    pub fn evidence(&self) -> serde_json::Value {
        self.rx
            .recv_timeout(std::time::Duration::from_secs(30))
            .unwrap_or_else(
                |_| serde_json::json!({"pass": false, "error": "probe produced no evidence"}),
            )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn scratch(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("p064-ace-host-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    /// 候选定位与引擎车道的三个 env 键是进程级状态：加互斥锁并用 Drop 守卫在
    /// panic 时也还原，避免同二进制并行用例串扰。
    static ENV_TEST_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

    struct EnvGuard {
        _lock: std::sync::MutexGuard<'static, ()>,
        saved: Vec<(&'static str, Option<std::ffi::OsString>)>,
    }

    impl EnvGuard {
        fn acquire(pairs: &[(&'static str, Option<&std::ffi::OsStr>)]) -> Self {
            let lock = ENV_TEST_LOCK
                .lock()
                .unwrap_or_else(|poisoned| poisoned.into_inner());
            let mut saved = Vec::with_capacity(pairs.len());
            for (key, value) in pairs {
                saved.push((*key, std::env::var_os(key)));
                match value {
                    Some(v) => std::env::set_var(key, v),
                    None => std::env::remove_var(key),
                }
            }
            Self { _lock: lock, saved }
        }

        fn install(tool: &Path, manifest: &Path) -> Self {
            Self::acquire(&[
                (TOOL_ENV, Some(tool.as_os_str())),
                ("AUTO_OS_ACE_CANDIDATE_MANIFEST", Some(manifest.as_os_str())),
                (ENGINE_ENV, None),
            ])
        }
    }

    impl Drop for EnvGuard {
        fn drop(&mut self) {
            for (key, old) in &self.saved {
                match old {
                    Some(value) => std::env::set_var(key, value),
                    None => std::env::remove_var(key),
                }
            }
        }
    }

    #[test]
    fn p117_shared_candidate_checks_running_host_and_shell_tool_before_launch() {
        let dir = scratch("shared-candidate");
        let tool = dir.join(TOOL_BIN_NAME);
        let desktop = dir.join(HOST_BIN_NAME);
        std::fs::write(&tool, b"tool-v1").unwrap();
        std::fs::write(&desktop, b"host-v1").unwrap();
        let manifest = stamp_candidate(Some(&dir)).unwrap();
        let _guard = EnvGuard::install(&tool, &manifest);
        let load = || AceHost::load_candidate(None, None, Some(&desktop));
        assert_eq!(load().unwrap().tool, tool);
        std::fs::write(&desktop, b"host-v2").unwrap();
        let err = load().unwrap_err();
        assert!(
            err.contains(HOST_BIN_NAME) && err.contains("身份失配"),
            "{err}"
        );
        std::fs::write(&desktop, b"host-v1").unwrap();
        std::fs::write(&tool, b"tool-v2").unwrap();
        let err = shared_launcher_with_engine(None, None)
            .err()
            .expect("must reject a mismatched shell tool before creating a launcher");
        assert!(
            err.contains(TOOL_BIN_NAME) && err.contains("身份失配"),
            "{err}"
        );
        std::fs::write(&tool, b"tool-v1").unwrap();
        assert!(load().is_ok());
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn p064_stamp_then_tampered_tool_is_refused() {
        let dir = scratch("stamp");
        std::fs::write(dir.join(TOOL_BIN_NAME), b"tool-v1").unwrap();
        std::fs::write(dir.join(HOST_BIN_NAME), b"host-v1").unwrap();
        stamp_candidate(Some(&dir)).unwrap();
        let _guard = EnvGuard::install(&dir.join(TOOL_BIN_NAME), &dir.join(CANDIDATE_MANIFEST));
        let host = AceHost::load().unwrap();
        assert_eq!(host.engine, "ace");
        let launch = Launch {
            app: "x".into(),
            entry: Some(PathBuf::from("x/src/front/app.at")),
            engine: vec!["ace".into()],
        };
        assert!(host.command(&launch).is_ok(), "同版候选放行");
        // 工具被替换成另一版二进制 → 具名拒。
        std::fs::write(dir.join(TOOL_BIN_NAME), b"tool-v2").unwrap();
        let err = host.command(&launch).unwrap_err();
        assert!(err.contains("身份失配"), "{err}");
        assert!(err.contains("不回退旧 VM"), "{err}");
        // 非 ACE 引擎名 → 拒（旧 VM 名不得经本启动器）。
        let bad = Launch {
            entry: Some(PathBuf::from("e.at")),
            engine: vec!["vm".into()],
            ..launch.clone()
        };
        assert!(host.command(&bad).unwrap_err().contains("非 ACE 车道"));
        // 清单缺失 → 接线失败具名拒。
        std::fs::remove_file(dir.join(CANDIDATE_MANIFEST)).unwrap();
        let err = AceHost::load().unwrap_err();
        assert!(err.contains("候选身份清单缺失"), "{err}");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn p064_engine_selection_accepts_ace_a2r_ac_and_refuses_legacy() {
        let dir = scratch("engine");
        std::fs::write(dir.join(TOOL_BIN_NAME), b"tool-v1").unwrap();
        std::fs::write(dir.join(HOST_BIN_NAME), b"host-v1").unwrap();
        stamp_candidate(Some(&dir)).unwrap();
        let _guard = EnvGuard::acquire(&[
            (TOOL_ENV, Some(dir.join(TOOL_BIN_NAME).as_os_str())),
            (
                "AUTO_OS_ACE_CANDIDATE_MANIFEST",
                Some(dir.join(CANDIDATE_MANIFEST).as_os_str()),
            ),
            (ENGINE_ENV, Some(std::ffi::OsStr::new("a2r"))),
        ]);
        // env 选定 a2r。
        assert_eq!(resolve_engine(None).unwrap(), "a2r");
        let host_a2r = AceHost::load_with_engine(None).unwrap();
        assert_eq!(host_a2r.engine, "a2r");
        // CLI 显式覆盖 env（ac / ACE 大小写归一化）。
        assert_eq!(resolve_engine(Some("ac")).unwrap(), "ac");
        assert_eq!(resolve_engine(Some(" ACE ")).unwrap(), "ace");
        let host_ac = AceHost::load_with_engine(Some("ac")).unwrap();
        assert_eq!(host_ac.engine, "ac");
        // 旧 VM / 未知 / 空值一律具名拒，绝不静默回退。
        for bad in ["vm", "legacy", "", "old-vm"] {
            let err = resolve_engine(Some(bad)).unwrap_err();
            assert!(err.contains("非 ACE 车道"), "{bad}: {err}");
            assert!(err.contains("不回退旧 VM"), "{bad}: {err}");
            assert!(AceHost::load_with_engine(Some(bad)).is_err());
        }
        let _ = std::fs::remove_dir_all(&dir);
    }
    #[test]
    fn p075_bundle_rejects_unknown_provider_and_invalid_app_paths() {
        let dir = scratch("rq-bundle");
        let mut cmd = std::process::Command::new("unused");
        assert!(configure_bundle(&mut cmd, &dir, "013-todo").is_err());
        let out = dir.join("provider/out");
        std::fs::create_dir_all(&out).unwrap();
        let stamp = out.join("f0-build-stamp.txt");
        std::fs::write(&stamp, "first\nsecond\ninvalid\n").unwrap();
        assert!(configure_bundle(&mut cmd, &dir, "013-todo").is_err());
        std::fs::write(stamp, "first\nsecond\nrustc 1.98\n").unwrap();
        for bad in ["", "..", "../app", "app/sub", "foo:bar"] {
            assert!(configure_bundle(&mut cmd, &dir, bad).is_err());
        }
        configure_bundle(&mut cmd, &dir, "013-todo").unwrap();
        assert!(cmd
            .get_envs()
            .any(|(key, value)| key == "AUTO_OS_PREPARED_BACKEND"
                && value == Some(dir.join("backends").join("013-todo").as_os_str())));
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn p064_stamp_requires_tool_and_host() {
        let dir = scratch("stamp-missing");
        std::fs::write(dir.join(TOOL_BIN_NAME), b"tool").unwrap();
        let err = stamp_candidate(Some(&dir)).unwrap_err();
        assert!(err.contains("候选产物缺失"), "{err}");
        let _ = std::fs::remove_dir_all(&dir);
    }

    fn make_elf64_x86_64_stub(extra: &[u8]) -> Vec<u8> {
        let mut bytes = vec![0u8; 64 + extra.len()];
        bytes[0..4].copy_from_slice(&[0x7f, b'E', b'L', b'F']);
        bytes[4] = 2; // ELFCLASS64
        bytes[5] = 1; // ELFDATA2LSB
        bytes[6] = 1; // EV_CURRENT
        bytes[16..18].copy_from_slice(&3u16.to_le_bytes()); // ET_DYN (PIE)
        bytes[18..20].copy_from_slice(&crate::linux_pkg::REQUIRED_ELF_MACHINE.to_le_bytes());
        bytes[64..].copy_from_slice(extra);
        bytes
    }

    fn write_synthetic_pkg(
        pkg_dir: &Path,
        release_path: &Path,
        app_id: &str,
        services: &[&str],
    ) -> crate::linux_pkg::ReleaseIdentity {
        let bin_dir = pkg_dir.join("bin");
        let desk_dir = pkg_dir.join("share").join("applications");
        std::fs::create_dir_all(&bin_dir).unwrap();
        std::fs::create_dir_all(&desk_dir).unwrap();

        let bin_name = crate::linux_pkg::bin_name_for_app(app_id);
        let entry_rel = format!("bin/{bin_name}");
        let elf_path = bin_dir.join(&bin_name);
        let elf_bytes = make_elf64_x86_64_stub(app_id.as_bytes());
        std::fs::write(&elf_path, &elf_bytes).unwrap();
        let elf_sha256 = crate::linux_pkg::sha256_hex(&elf_bytes);
        let source_sha256 = crate::linux_pkg::sha256_hex(format!("src-{app_id}").as_bytes());

        std::fs::write(
            desk_dir.join(format!("{bin_name}.desktop")),
            format!(
                "[Desktop Entry]\nType=Application\nVersion=1.0\nName={app_id}\nExec={bin_name}\nTerminal=false\nX-AutoOS-AppId={app_id}\nX-AutoOS-Engine=a2r\n"
            ),
        )
        .unwrap();

        let svc_vec: Vec<String> = services.iter().map(|s| (*s).to_string()).collect();
        let render_modes = vec!["independent".to_string(), "rq".to_string()];
        let manifest = crate::linux_pkg::LinuxPackageManifest {
            schema: crate::linux_pkg::PACKAGE_SCHEMA.to_string(),
            app_id: app_id.to_string(),
            engine: crate::linux_pkg::REQUIRED_ENGINE.to_string(),
            entry: entry_rel.clone(),
            arch: crate::linux_pkg::REQUIRED_ARCH.to_string(),
            abi: crate::linux_pkg::REQUIRED_ABI.to_string(),
            render_modes: render_modes.clone(),
            services: svc_vec.clone(),
            source_sha256: source_sha256.clone(),
            elf_sha256: elf_sha256.clone(),
        };
        let manifest_bytes = manifest.to_json_pretty_bytes();
        let manifest_sha256 = crate::linux_pkg::sha256_hex(&manifest_bytes);
        std::fs::write(pkg_dir.join(crate::linux_pkg::MANIFEST_FILE), &manifest_bytes).unwrap();

        let release = crate::linux_pkg::ReleaseIdentity {
            schema: crate::linux_pkg::RELEASE_SCHEMA.to_string(),
            app_id: app_id.to_string(),
            manifest_sha256,
            source_sha256,
            elf_sha256,
            entry: entry_rel,
            arch: crate::linux_pkg::REQUIRED_ARCH.to_string(),
            abi: crate::linux_pkg::REQUIRED_ABI.to_string(),
            render_modes,
            services: svc_vec,
            signature_status: "digest-only-unsigned-m3-w2".to_string(),
        };
        std::fs::write(release_path, release.to_json_pretty_bytes()).unwrap();
        release
    }

    fn zero_exit_status() -> std::process::ExitStatus {
        #[cfg(windows)]
        {
            std::process::Command::new("cmd")
                .args(["/C", "exit", "0"])
                .status()
                .expect("cmd exit 0")
        }
        #[cfg(not(windows))]
        {
            std::process::Command::new("true")
                .status()
                .expect("true exit 0")
        }
    }

    #[test]
    fn p099_desktop_and_release_mutations_fail_before_spawn() {
        let dir = scratch("p099-desktop-identity");
        let cfg_home = dir.join("xdg-cfg");
        let data_home = dir.join("xdg-data");
        let _guard = EnvGuard::acquire(&[
            ("XDG_CONFIG_HOME", Some(cfg_home.as_os_str())),
            ("XDG_DATA_HOME", Some(data_home.as_os_str())),
        ]);
        let pkg = dir.join("counter");
        let release = dir.join("counter.release.json");
        let original = write_synthetic_pkg(&pkg, &release, "counter", &[]);
        let cfg = crate::linux_pkg::LaunchConfig {
            app_id: "counter".into(),
            render_mode: "independent".into(),
            package_roots: vec![pkg.clone()],
            release_manifest: Some(release.clone()),
            available_services: std::collections::BTreeMap::new(),
            current_exe: None,
            verify_only: false,
            extra_args: Vec::new(),
        };
        let reject = |reason: &str| {
            let err = crate::linux_pkg::verify_and_launch_with(&cfg, |_, _| {
                panic!("invalid package reached spawn")
            }).unwrap_err();
            assert!(err.contains(reason), "{err}");
        };
        // The raw bytes matter. A JSON map would silently keep the last field.
        let valid_json = String::from_utf8(original.to_json_pretty_bytes()).unwrap();
        let duplicate = valid_json.replacen(
            "\"signature_status\":",
            "\"signature_status\":\"signed\", \"signature_status\":",
            1,
        );
        assert_ne!(valid_json, duplicate);
        for raw in [
            duplicate.clone(),
            format!("[{duplicate}]"),
            format!("{{\"apps\":[{duplicate}]}}"),
            format!("{{\"apps\":[],\"apps\":[{valid_json}]}}"),
        ] {
            std::fs::write(&release, raw).unwrap();
            reject("linux_pkg.release");
        }
        for raw in [format!("[{valid_json}]"), format!("{{\"apps\":[{valid_json}]}}")] {
            std::fs::write(&release, raw).unwrap();
            assert_eq!(crate::linux_pkg::load_release_identity(&release, "counter").unwrap(), original);
        }
        for status in ["spark-arm64-dev-unsigned", "signed", ""] {
            let mut wrong = original.clone();
            wrong.signature_status = status.into();
            std::fs::write(&release, wrong.to_json_pretty_bytes()).unwrap();
            reject("signature_status");
        }
        std::fs::write(&release, original.to_json_pretty_bytes()).unwrap();
        let path = pkg.join("share/applications/autonix-counter.desktop");
        let valid = std::fs::read_to_string(&path).unwrap();
        for broken in [
            valid.replace("X-AutoOS-Engine=a2r", ""),
            valid.replace("Engine=a2r", "Engine=av"),
            valid.replace("Exec=autonix-counter", "Exec=autonix-counter-old"),
            format!("{valid}Exec=autonix-counter\n"),
        ] {
            std::fs::write(&path, broken).unwrap();
            reject("linux_pkg.desktop");
        }
        std::fs::write(&path, valid).unwrap();
        crate::linux_pkg::verify_and_launch_with(&cfg, |_, _| Ok(zero_exit_status())).unwrap();
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn p099_linux_pkg_valid_launch_menu_and_xdg_notes_mapping() {
        let dir = scratch("p099-valid");
        let root = dir.join("pkgs");
        let cfg_home = dir.join("xdg-cfg");
        let data_home = dir.join("xdg-data");
        let _guard = EnvGuard::acquire(&[
            ("XDG_CONFIG_HOME", Some(cfg_home.as_os_str())),
            ("XDG_DATA_HOME", Some(data_home.as_os_str())),
            (crate::linux_pkg::ENV_PACKAGES_ROOT, None),
            (crate::linux_pkg::ENV_RELEASE_MANIFEST, None),
        ]);

        let pkg_dir = root.join("counter");
        let release_path = dir.join("counter.release.json");
        write_synthetic_pkg(&pkg_dir, &release_path, "counter", &[]);

        for mode in ["independent", "rq"] {
            let mut spawns = 0usize;
            let cfg = crate::linux_pkg::LaunchConfig {
                app_id: "counter".to_string(),
                render_mode: mode.to_string(),
                package_roots: vec![root.clone()],
                release_manifest: Some(release_path.clone()),
                available_services: std::collections::BTreeMap::new(),
                current_exe: None,
                verify_only: false,
                extra_args: Vec::new(),
            };
            let status = crate::linux_pkg::verify_and_launch_with(&cfg, |plan, cmd| {
                spawns += 1;
                assert_eq!(plan.app_id, "counter");
                assert_eq!(plan.render_mode, mode);
                assert_eq!(plan.entry_path, pkg_dir.join("bin/autonix-counter"));
                assert_eq!(plan.config_dir, cfg_home.join("autoos").join("counter"));
                assert_eq!(plan.data_dir, data_home.join("autoos").join("counter"));
                assert_eq!(cmd.get_program(), pkg_dir.join("bin/autonix-counter").as_os_str());
                let argv: Vec<String> = cmd
                    .get_args()
                    .map(|a| a.to_string_lossy().into_owned())
                    .collect();
                assert_eq!(argv, vec!["--render-mode", mode]);
                Ok(zero_exit_status())
            })
            .unwrap();
            assert!(status.success());
            assert_eq!(spawns, 1);
        }

        // `015-notes` keeps legacy `notes` XDG leaf per PLAN-099 §5.1.
        let (notes_cfg, notes_data) = crate::linux_pkg::resolve_xdg_app_dirs("015-notes").unwrap();
        assert_eq!(notes_cfg, cfg_home.join("autoos").join("notes"));
        assert_eq!(notes_data, data_home.join("autoos").join("notes"));

        // Menu desktop entry routes through ui-desktop --launch-installed.
        let desktop_txt = crate::linux_pkg::render_launcher_desktop_entry(
            Path::new("/usr/bin/ui-desktop"),
            "counter",
            "rq",
            Some(Path::new("/usr/share/autoos/packages")),
            Some(Path::new("/etc/autoos/releases/counter.release.json")),
        )
        .unwrap();
        assert!(desktop_txt.contains(
            "Exec=/usr/bin/ui-desktop --launch-installed counter --render-mode rq --packages-root /usr/share/autoos/packages --release-manifest /etc/autoos/releases/counter.release.json"
        ));
        assert!(desktop_txt.contains("X-AutoOS-AppId=counter"));

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn p099_linux_pkg_rejects_duplicates_services_modes_and_self_recursion_before_spawn() {
        let dir = scratch("p099-negatives");
        let root_a = dir.join("root-a");
        let root_b = dir.join("root-b");
        let cfg_home = dir.join("xdg-cfg");
        let data_home = dir.join("xdg-data");
        let _guard = EnvGuard::acquire(&[
            ("XDG_CONFIG_HOME", Some(cfg_home.as_os_str())),
            ("XDG_DATA_HOME", Some(data_home.as_os_str())),
        ]);

        let pkg_a = root_a.join("counter");
        let pkg_b = root_b.join("counter");
        let release_path = dir.join("counter.release.json");
        write_synthetic_pkg(&pkg_a, &release_path, "counter", &[]);
        write_synthetic_pkg(&pkg_b, &release_path, "counter", &[]);

        // Duplicate app_id across roots -> refused before spawn.
        let mut spawns = 0usize;
        let dup_cfg = crate::linux_pkg::LaunchConfig {
            app_id: "counter".to_string(),
            render_mode: "independent".to_string(),
            package_roots: vec![root_a.clone(), root_b.clone()],
            release_manifest: Some(release_path.clone()),
            available_services: std::collections::BTreeMap::new(),
            current_exe: None,
            verify_only: false,
            extra_args: Vec::new(),
        };
        let err = crate::linux_pkg::verify_and_launch_with(&dup_cfg, |_, _| {
            spawns += 1;
            Ok(zero_exit_status())
        })
        .unwrap_err();
        assert_eq!(spawns, 0);
        assert!(err.contains("duplicate packages"), "{err}");

        // Unknown render mode -> refused before spawn.
        let bad_mode_cfg = crate::linux_pkg::LaunchConfig {
            render_mode: "wayland-hack".to_string(),
            package_roots: vec![root_a.clone()],
            ..dup_cfg.clone()
        };
        let err = crate::linux_pkg::verify_and_launch_with(&bad_mode_cfg, |_, _| {
            spawns += 1;
            Ok(zero_exit_status())
        })
        .unwrap_err();
        assert_eq!(spawns, 0);
        assert!(err.contains("unsupported render_mode"), "{err}");

        // Required service missing provider -> refused before spawn.
        let svc_root = dir.join("svc-root");
        let svc_pkg = svc_root.join("service-counter");
        let svc_release = dir.join("service-counter.release.json");
        write_synthetic_pkg(&svc_pkg, &svc_release, "service-counter", &["counter-api"]);
        let svc_cfg = crate::linux_pkg::LaunchConfig {
            app_id: "service-counter".to_string(),
            render_mode: "independent".to_string(),
            package_roots: vec![svc_root],
            release_manifest: Some(svc_release),
            available_services: std::collections::BTreeMap::new(),
            current_exe: None,
            verify_only: false,
            extra_args: Vec::new(),
        };
        let err = crate::linux_pkg::verify_and_launch_with(&svc_cfg, |_, _| {
            spawns += 1;
            Ok(zero_exit_status())
        })
        .unwrap_err();
        assert_eq!(spawns, 0);
        assert!(err.contains("has no bound provider"), "{err}");

        // Binding the required service unblocks verification.
        let mut avail = std::collections::BTreeMap::new();
        avail.insert(
            "counter-api".to_string(),
            "http://127.0.0.1:18080".to_string(),
        );
        let svc_ok_cfg = crate::linux_pkg::LaunchConfig {
            available_services: avail,
            ..svc_cfg
        };
        crate::linux_pkg::resolve_and_verify(&svc_ok_cfg).unwrap();

        // Self-recursion guard: entry matching current_exe is refused.
        let entry_path = pkg_a.join("bin/autonix-counter");
        let self_cfg = crate::linux_pkg::LaunchConfig {
            package_roots: vec![root_a],
            current_exe: Some(entry_path),
            ..dup_cfg
        };
        let err = crate::linux_pkg::verify_and_launch_with(&self_cfg, |_, _| {
            spawns += 1;
            Ok(zero_exit_status())
        })
        .unwrap_err();
        assert_eq!(spawns, 0);
        assert!(err.contains("self-recursion"), "{err}");

        // CLI argument validation before spawn.
        assert!(crate::linux_pkg::parse_launch_cli(&[
            "ui-desktop".to_string(),
            "--launch-installed".to_string(),
            "../evil".to_string(),
        ])
        .is_err());

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn p100_linux_pkg_notes_uses_xdg_unless_overridden() {
        let dir = scratch("p100-notes");
        let data = dir.join("data");
        let config = dir.join("config");
        let custom = dir.join("override");
        for (app, supplied, expected) in [
            ("notes", None, Some(data.join("autoos/notes"))),
            (
                "015-notes",
                Some("".as_ref()),
                Some(data.join("autoos/notes")),
            ),
            ("notes", Some(custom.as_os_str()), None),
            ("counter", None, None),
        ] {
            let _guard = EnvGuard::acquire(&[
                ("XDG_DATA_HOME", Some(data.as_os_str())),
                ("XDG_CONFIG_HOME", Some(config.as_os_str())),
                ("NOTES_DATA_DIR", supplied),
            ]);
            let pkg = dir.join(app);
            let release = dir.join(format!("{app}.release.json"));
            write_synthetic_pkg(&pkg, &release, app, &[]);
            let cfg = crate::linux_pkg::parse_launch_cli(&[
                "ui-desktop".into(),
                format!("--launch-installed={app}"),
                format!("--packages-root={}", pkg.display()),
                format!("--release-manifest={}", release.display()),
            ])
            .unwrap();
            let plan = crate::linux_pkg::resolve_and_verify(&cfg).unwrap();
            let cmd = crate::linux_pkg::prepare_launch_command(&plan, &[]).unwrap();
            // A non-empty caller override must be inherited without replacement.
            let setting = cmd.get_envs().find(|(key, _)| *key == "NOTES_DATA_DIR");
            assert_eq!(
                setting.map(|(_, val)| PathBuf::from(val.unwrap())),
                expected
            );
        }
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn p099_linux_pkg_matches_real_b03_counter_and_all_10_mutations() {
        let b03_root = std::env::var_os("AUTO_OS_PLAN099_B03_ROOT")
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from("D:/autostack/plan-artifacts/plan-251/auto-ui"));
        if !b03_root.join("out/counter").is_dir() {
            if std::env::var_os("AUTO_OS_PLAN099_REQUIRE_B03").is_some() {
                panic!("missing B03 real artifacts under {}", b03_root.display());
            }
            return;
        }
        let dir = scratch("p099-b03");
        let cfg_home = dir.join("xdg-cfg");
        let data_home = dir.join("xdg-data");
        let _guard = EnvGuard::acquire(&[
            ("XDG_CONFIG_HOME", Some(cfg_home.as_os_str())),
            ("XDG_DATA_HOME", Some(data_home.as_os_str())),
        ]);

        let counter_pkg = b03_root.join("out/counter");
        let counter_release = b03_root.join("out/counter.release.json");
        for mode in ["independent", "rq"] {
            let mut spawns = 0usize;
            let cfg = crate::linux_pkg::LaunchConfig {
                app_id: "counter".to_string(),
                render_mode: mode.to_string(),
                package_roots: vec![counter_pkg.clone()],
                release_manifest: Some(counter_release.clone()),
                available_services: std::collections::BTreeMap::new(),
                current_exe: None,
                verify_only: true,
                extra_args: Vec::new(),
            };
            let status = crate::linux_pkg::verify_and_launch_with(&cfg, |plan, _cmd| {
                spawns += 1;
                assert_eq!(plan.app_id, "counter");
                assert_eq!(plan.render_mode, mode);
                assert!(plan.entry_path.is_file());
                Ok(zero_exit_status())
            })
            .unwrap();
            assert!(status.success());
            assert_eq!(spawns, 1);
        }

        let mutations_dir = b03_root.join("mutations/counter");
        let mut_release = mutations_dir.join("counter.release.json");
        let expected_mutations = [
            ("bad-elf-sha256", "elf_sha256 mismatch"),
            ("bad-source-sha256", "source_sha256 mismatch"),
            ("corrupt-elf-bytes", "linux_pkg.elf:"),
            ("cross-app-swap", "cross-app mismatch"),
            ("duplicate-service", "duplicate service id"),
            ("missing-binary", "missing entry"),
            ("traversal-entry", "must not contain traversal"),
            ("unknown-schema", "unsupported schema"),
            ("wrong-abi", "unsupported abi"),
            ("wrong-arch", "unsupported arch"),
        ];
        for (name, expected_needle) in expected_mutations {
            let mut_pkg = mutations_dir.join(name);
            assert!(mut_pkg.is_dir(), "missing B03 mutation {}", mut_pkg.display());
            let mut spawns = 0usize;
            let cfg = crate::linux_pkg::LaunchConfig {
                app_id: "counter".to_string(),
                render_mode: "independent".to_string(),
                package_roots: vec![mut_pkg.clone()],
                release_manifest: Some(mut_release.clone()),
                available_services: std::collections::BTreeMap::new(),
                current_exe: None,
                verify_only: false,
                extra_args: Vec::new(),
            };
            let err = crate::linux_pkg::verify_and_launch_with(&cfg, |_, _| {
                spawns += 1;
                Ok(zero_exit_status())
            })
            .expect_err(&format!("mutation `{name}` unexpectedly passed"));
            assert_eq!(spawns, 0, "mutation `{name}` must fail before spawn");
            assert!(
                err.contains(expected_needle),
                "mutation `{name}` error `{err}` did not contain `{expected_needle}`"
            );
        }

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn p113_native_autoscape_launcher_uses_env_override_without_ace_manifest() {
        let dir = scratch("p113-ok");
        let fake_bin = dir.join("fake-auto-scape.exe");
        std::fs::write(&fake_bin, b"stub").unwrap();
        let missing_manifest = dir.join("missing-ace-candidate.json");
        let _guard = EnvGuard::acquire(&[
            ("AUTO_SCAPE_BIN", Some(fake_bin.as_os_str())),
            (
                "AUTO_OS_ACE_CANDIDATE_MANIFEST",
                Some(missing_manifest.as_os_str()),
            ),
        ]);

        let launcher = launcher_with_engine(None, None);
        let cmd = launcher(&auto_ui_runtime::ui::session::AceLaunch {
            app: "auto-scape".into(),
            child_name: "auto-scape".into(),
            title: "AutoScape".into(),
            entry: None,
        })
        .expect("native auto-scape launch must succeed without ace-candidate.json");
        assert_eq!(Path::new(cmd.get_program()), fake_bin.as_path());
        let in_desktop = cmd
            .get_envs()
            .find(|(k, _)| *k == "AUTO_UI_IN_DESKTOP")
            .and_then(|(_, v)| v.and_then(|s| s.to_str()));
        assert_eq!(in_desktop, Some("1"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn p113_native_autoscape_launcher_rejects_missing_explicit_override() {
        let dir = scratch("p113-missing");
        let missing_bin = dir.join("does-not-exist-auto-scape.exe");
        let _guard = EnvGuard::acquire(&[("AUTO_SCAPE_BIN", Some(missing_bin.as_os_str()))]);

        let launcher = launcher_with_engine(None, None);
        let err = launcher(&auto_ui_runtime::ui::session::AceLaunch {
            app: "auto-scape".into(),
            child_name: "auto-scape".into(),
            title: "AutoScape".into(),
            entry: None,
        })
        .expect_err("explicit missing AUTO_SCAPE_BIN must fail loudly");
        assert!(err.contains("AUTO_SCAPE_BIN"), "unexpected err: {err}");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn p157_resolve_impl_precedence_and_refuses_invalid() {
        {
            let _guard = EnvGuard::acquire(&[(IMPL_ENV, None)]);
            assert_eq!(resolve_impl(None).unwrap(), AceImpl::Rust);
            assert_eq!(resolve_impl(Some("auto")).unwrap(), AceImpl::Auto);
            assert_eq!(resolve_impl(Some(" RUST ")).unwrap(), AceImpl::Rust);
        }
        let _env_auto = EnvGuard::acquire(&[(IMPL_ENV, Some(std::ffi::OsStr::new("auto")))]);
        assert_eq!(resolve_impl(None).unwrap(), AceImpl::Auto);
        assert_eq!(resolve_impl(Some("rust")).unwrap(), AceImpl::Rust);

        for bad in ["", "foo", "legacy", "vm", "aav"] {
            let err = resolve_impl(Some(bad)).unwrap_err();
            assert!(
                err.contains("aace.cli/invalid-impl"),
                "expected invalid-impl for `{bad}`, got: {err}"
            );
        }
    }

    #[test]
    fn p157_flag_value_supports_equals_and_optional_path() {
        let args: Vec<String> = vec![
            "ui-desktop",
            "--ace-stamp-candidate",
            "--aace-sdk-root=/tmp/sdk",
            "--ace-impl=auto",
            "--ace-engine",
            "a2r",
        ]
        .into_iter()
        .map(String::from)
        .collect();
        assert_eq!(optional_flag_value(&args, "--ace-stamp-candidate"), None);
        assert_eq!(
            flag_value(&args, "--aace-sdk-root").as_deref(),
            Some("/tmp/sdk")
        );
        assert_eq!(flag_value(&args, "--ace-impl").as_deref(), Some("auto"));
        assert_eq!(flag_value(&args, "--ace-engine").as_deref(), Some("a2r"));
        assert_eq!(resolve_impl_from_args(&args).unwrap(), AceImpl::Auto);

        // Bare `--ace-impl` without value or followed by another flag must fail closed.
        let bare: Vec<String> = vec!["ui-desktop", "--ace-impl"]
            .into_iter()
            .map(String::from)
            .collect();
        assert!(resolve_impl_from_args(&bare)
            .unwrap_err()
            .contains("aace.cli/invalid-impl"));
        let next_flag: Vec<String> = vec!["ui-desktop", "--ace-impl", "--shared-windows"]
            .into_iter()
            .map(String::from)
            .collect();
        assert!(resolve_impl_from_args(&next_flag)
            .unwrap_err()
            .contains("aace.cli/invalid-impl"));
    }

    #[test]
    fn p157_auto_impl_requires_aace_section_while_rust_ignores_it() {
        let dir = scratch("p157-no-aace-section");
        std::fs::write(dir.join(TOOL_BIN_NAME), b"tool-v1").unwrap();
        std::fs::write(dir.join(HOST_BIN_NAME), b"host-v1").unwrap();
        stamp_candidate(Some(&dir)).unwrap();
        let _guard = EnvGuard::acquire(&[
            (TOOL_ENV, Some(dir.join(TOOL_BIN_NAME).as_os_str())),
            (
                "AUTO_OS_ACE_CANDIDATE_MANIFEST",
                Some(dir.join(CANDIDATE_MANIFEST).as_os_str()),
            ),
            (IMPL_ENV, None),
        ]);

        // Default rust track succeeds without `aace` section.
        let host_rust = AceHost::load_with_impl_and_engine(None, Some("ace")).unwrap();
        assert_eq!(host_rust.ace_impl, AceImpl::Rust);
        assert!(host_rust.aace_sdk.is_none());
        let cmd = host_rust
            .command(&Launch {
                app: "counter".into(),
                entry: Some(PathBuf::from("app.at")),
                engine: vec!["ace".into()],
            })
            .unwrap();
        assert!(cmd
            .get_envs()
            .any(|(k, v)| k == "AUTO_UI_IMPL" && v == Some(std::ffi::OsStr::new("rust"))));

        // Explicit auto track fails closed with NC-02.
        let err = AceHost::load_with_impl_and_engine(Some("auto"), Some("ace")).unwrap_err();
        assert!(
            err.contains("aace.sdk/missing-candidate-section"),
            "unexpected err: {err}"
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[cfg(all(target_os = "linux", target_arch = "aarch64"))]
    #[test]
    fn p157_stamp_with_aace_sdk_verifies_and_rejects_1b_tamper() {
        use auto_host_runtime::aace_cli::{
            aggregate_entries_sha256, compute_sdk_digest, sha256_file_hex, AaceSdkCachePolicy,
            AaceSdkFileEntry, AaceSdkManifest, AaceSdkTools, AACE_DEFAULT_PRODUCT_IMPL,
            AACE_FRONTEND_MODE_GENERATED, AACE_SDK_MANIFEST_FILENAME, AACE_SDK_MANIFEST_SCHEMA,
            AACE_TARGET_TRIPLE_SPARK_ARM64,
        };

        let dir = scratch("p157-aace-sdk");
        std::fs::write(dir.join(TOOL_BIN_NAME), b"tool-v1").unwrap();
        std::fs::write(dir.join(HOST_BIN_NAME), b"host-v1").unwrap();

        // Build a minimal valid static AArch64 m8.aace-sdk/1 fixture in tempdir.
        let sdk = dir.join("sdk-v1");
        std::fs::create_dir_all(sdk.join("bin")).unwrap();
        std::fs::create_dir_all(sdk.join("frontend/aac")).unwrap();
        std::fs::create_dir_all(sdk.join("stdlib/std")).unwrap();
        std::fs::create_dir_all(sdk.join("lib/runtime-dev")).unwrap();
        std::fs::create_dir_all(sdk.join("grammars")).unwrap();

        let make_arm64_static_elf = |tag: &[u8]| -> Vec<u8> {
            let mut b = vec![0u8; 120 + tag.len()];
            b[0..4].copy_from_slice(&[0x7f, b'E', b'L', b'F']);
            b[4] = 2; // ELFCLASS64
            b[5] = 1; // ELFDATA2LSB
            b[6] = 1; // EV_CURRENT
            b[16..18].copy_from_slice(&2u16.to_le_bytes()); // ET_EXEC (static)
            b[18..20].copy_from_slice(&183u16.to_le_bytes()); // EM_AARCH64
            b[32..40].copy_from_slice(&64u64.to_le_bytes()); // e_phoff
            b[54..56].copy_from_slice(&56u16.to_le_bytes()); // e_phentsize
            b[56..58].copy_from_slice(&1u16.to_le_bytes()); // e_phnum
            b[64..68].copy_from_slice(&1u32.to_le_bytes()); // PT_LOAD
            b[120..].copy_from_slice(tag);
            b
        };
        let make_ar_arm64 = || -> Vec<u8> {
            // Minimal GNU `!<arch>\n` with 1 member containing an AArch64 ELF header.
            let elf = make_arm64_static_elf(b"rt");
            let mut ar = b"!<arch>\n".to_vec();
            let hdr = format!("{:<16}{:<12}{:<6}{:<6}{:<8}{:<10}`\n", "obj.o/", 0, 0, 0, 100644, elf.len());
            ar.extend_from_slice(hdr.as_bytes());
            ar.extend_from_slice(&elf);
            if elf.len() % 2 == 1 {
                ar.push(b'\n');
            }
            ar
        };

        let write_entry = |rel: &str, bytes: &[u8], exec: bool, elf_mach: Option<&str>, static_elf: Option<bool>| -> AaceSdkFileEntry {
            let full = sdk.join(rel);
            std::fs::write(&full, bytes).unwrap();
            let (sha256, size_bytes) = sha256_file_hex(&full).unwrap();
            AaceSdkFileEntry {
                rel_path: rel.to_string(),
                sha256,
                size_bytes,
                executable: exec,
                elf_machine: elf_mach.map(str::to_string),
                static_elf,
            }
        };

        let tools = AaceSdkTools {
            aac: write_entry("bin/aac1053-compile.exe", &make_arm64_static_elf(b"aac"), true, Some("EM_AARCH64"), Some(true)),
            ace_aac_bridge: write_entry("bin/ace-aac-bridge.exe", &make_arm64_static_elf(b"bridge"), true, Some("EM_AARCH64"), Some(true)),
            aav: write_entry("bin/aav", &make_arm64_static_elf(b"aav"), true, Some("EM_AARCH64"), Some(true)),
            aa2r: write_entry("bin/aa2r", &make_arm64_static_elf(b"aa2r"), true, Some("EM_AARCH64"), Some(true)),
            auto_parser_auto: write_entry("bin/auto-parser-auto.elf", &make_arm64_static_elf(b"parser"), true, Some("EM_AARCH64"), Some(true)),
        };
        let frontend_files = vec![write_entry("frontend/aac/aace_frontend_rt.at", b"// rt\n", false, None, None)];
        let stdlib_files = vec![write_entry("stdlib/std/text.at", b"// text\n", false, None, None)];
        let runtime_archives = vec![write_entry("lib/runtime-dev/libace_collections_runtime.a", &make_ar_arm64(), false, None, None)];
        let grammar_files = vec![write_entry("grammars/auto-source.at", b"// grammar\n", false, None, None)];

        let frontend_digest = aggregate_entries_sha256(&frontend_files);
        let stdlib_digest = aggregate_entries_sha256(&stdlib_files);
        let mut manifest = AaceSdkManifest {
            schema: AACE_SDK_MANIFEST_SCHEMA.to_string(),
            sdk_version: "0.6.0-m8.1-test".to_string(),
            sdk_digest: String::new(),
            target_triple: AACE_TARGET_TRIPLE_SPARK_ARM64.to_string(),
            frontend_mode: AACE_FRONTEND_MODE_GENERATED.to_string(),
            frontend_profile: "aac".to_string(),
            frontend_digest,
            stdlib_digest,
            handwritten_syntax_files: 0,
            race_crates_count: 0,
            default_product_impl: AACE_DEFAULT_PRODUCT_IMPL.to_string(),
            tools,
            frontend_files,
            stdlib_files,
            runtime_archives,
            grammar_files,
            cache_isolation: AaceSdkCachePolicy {
                ace_impl: "auto".to_string(),
                aace_cache_namespace_prefix: format!("cache/aace/{AACE_TARGET_TRIPLE_SPARK_ARM64}"),
                race_cache_namespace: format!("cache/race/{AACE_TARGET_TRIPLE_SPARK_ARM64}"),
                shared_with_race: false,
            },
        };
        manifest.sdk_digest = compute_sdk_digest(&manifest);
        std::fs::write(
            sdk.join(AACE_SDK_MANIFEST_FILENAME),
            serde_json::to_vec_pretty(&manifest).unwrap(),
        )
        .unwrap();

        stamp_candidate_with_aace(Some(&dir), Some(&sdk)).unwrap();
        let _guard = EnvGuard::acquire(&[
            (TOOL_ENV, Some(dir.join(TOOL_BIN_NAME).as_os_str())),
            (
                "AUTO_OS_ACE_CANDIDATE_MANIFEST",
                Some(dir.join(CANDIDATE_MANIFEST).as_os_str()),
            ),
            (IMPL_ENV, None),
        ]);

        // Positive: auto impl loads & attaches verified SDK env vars.
        let host = AceHost::load_with_impl_and_engine(Some("auto"), Some("ace")).unwrap();
        assert_eq!(host.ace_impl, AceImpl::Auto);
        let aace = host.aace_sdk.as_ref().expect("verified aace sdk");
        assert_eq!(aace.sdk_digest, manifest.sdk_digest);
        let launch = Launch {
            app: "counter".into(),
            entry: Some(PathBuf::from("002-counter/src/front/app.at")),
            engine: vec!["ace".into()],
        };
        let cmd = host.command(&launch).unwrap();
        assert!(cmd
            .get_envs()
            .any(|(k, v)| k == "AUTO_UI_IMPL" && v == Some(std::ffi::OsStr::new("auto"))));
        assert!(cmd
            .get_envs()
            .any(|(k, v)| k == AACE_SDK_ROOT_ENV && v.is_some()));

        // Negative control NC-03: 1-byte tamper in `bin/aav` fails both post-load command and reload.
        let aav_path = sdk.join("bin/aav");
        let mut raw = std::fs::read(&aav_path).unwrap();
        *raw.last_mut().unwrap() ^= 0x01;
        std::fs::write(&aav_path, &raw).unwrap();

        let cmd_err = host.command(&launch).unwrap_err();
        assert!(cmd_err.contains("身份失配"), "expected tamper reject: {cmd_err}");
        let reload_err = AceHost::load_with_impl_and_engine(Some("auto"), Some("ace")).unwrap_err();
        assert!(
            reload_err.contains("aace.sdk/validation-failed")
                && reload_err.contains("digest-mismatch"),
            "expected reload tamper reject: {reload_err}"
        );

        // Zero regression: default rust track still succeeds with zero SDK probing!
        let host_rust = AceHost::load_with_impl_and_engine(Some("rust"), Some("ace")).unwrap();
        assert_eq!(host_rust.ace_impl, AceImpl::Rust);
        assert!(host_rust.aace_sdk.is_none());

        // Phase 1 review Note #2: tampered rel_path in candidate manifest fails closed.
        let mut raw_manifest: serde_json::Value = serde_json::from_str(
            &std::fs::read_to_string(dir.join(CANDIDATE_MANIFEST)).unwrap(),
        )
        .unwrap();
        // Restore bin/aav bytes so SDK manifest validation passes, then tamper candidate rel_path.
        *raw.last_mut().unwrap() ^= 0x01;
        std::fs::write(&aav_path, &raw).unwrap();
        raw_manifest["aace"]["tools"]["aav"]["rel_path"] =
            serde_json::json!("../outside/evil-aav");
        std::fs::write(
            dir.join(CANDIDATE_MANIFEST),
            serde_json::to_vec_pretty(&raw_manifest).unwrap(),
        )
        .unwrap();
        let rel_err = AceHost::load_with_impl_and_engine(Some("auto"), Some("ace")).unwrap_err();
        assert!(
            rel_err.contains("aace.sdk/rel-path-mismatch"),
            "expected rel_path mismatch reject: {rel_err}"
        );

        // Phase 1 review Note #3: bare `--aace-sdk-root` fails closed instead of returning None.
        assert!(resolve_optional_path_flag(&["bin".into()], "--aace-sdk-root")
            .unwrap()
            .is_none());
        assert!(resolve_optional_path_flag(
            &["bin".into(), "--aace-sdk-root".into()],
            "--aace-sdk-root"
        )
        .unwrap_err()
        .contains("aace.cli/invalid-flag-value"));
        assert!(resolve_optional_path_flag(
            &["bin".into(), "--aace-sdk-root=".into()],
            "--aace-sdk-root"
        )
        .unwrap_err()
        .contains("aace.cli/invalid-flag-value"));
        assert_eq!(
            resolve_optional_path_flag(
                &["bin".into(), "--aace-sdk-root=/tmp/sdk".into()],
                "--aace-sdk-root"
            )
            .unwrap(),
            Some(PathBuf::from("/tmp/sdk"))
        );

        let _ = std::fs::remove_dir_all(&dir);
    }
}
