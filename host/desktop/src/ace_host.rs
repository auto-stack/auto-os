//! PLAN-064 B-HOST-I：桌面 ACE 派发的宿主侧——启动与授权边界。
//!
//! 分工：会话与窗口管理归 auto-ui（`launch:"ace"` → 派发臂 → 按 pid 收编为
//! 原生槽位）；本模块决定**用哪个二进制、什么参数、什么环境**拉起 App，并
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
//!   --ace-probe-close <id>     全部收编后关闭该 App（关闭回收取证）
//!   --ace-evidence <path>      探针证据 JSON 输出路径
//!   --ace-probe-timeout-ms <n> 探针总预算（缺省 90000）
//! ```

use std::path::{Path, PathBuf};
use std::sync::{mpsc, Arc};

/// 候选身份清单文件名（与三个产物同目录）。
pub const CANDIDATE_MANIFEST: &str = "ace-candidate.json";
const CANDIDATE_FORMAT: u64 = 1;
/// 候选组成：工具 + 宿主 + `auto` CLI（后者由既有 daemon/rqhost 链消费）。
const CANDIDATE_ARTIFACTS: [&str; 3] = ["auto-ui-tool.exe", "ui-desktop.exe", "auto.exe"];
/// ACE 引擎车道名（auto-ui `ace_desktop_selected` 的值域）。
const ACE_ENGINES: [&str; 3] = ["ace", "a2r", "ac"];
const DEFAULT_ENGINE: &str = "ace";
/// 允许清单覆盖的二进制名（防清单被用来指认任意路径）。
const TOOL_ENV: &str = "AUTO_UI_TOOL_BIN";

fn blake3_file(path: &Path) -> Result<String, String> {
    let bytes = std::fs::read(path).map_err(|e| format!("{}: {e}", path.display()))?;
    Ok(blake3::hash(&bytes).to_hex().to_string())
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
    Ok(exe_dir()?.join("auto-ui-tool.exe"))
}

/// 写候选身份清单：逐个登记在场的候选二进制的 blake3（工具与宿主必须在场）。
pub fn stamp_candidate(dir: Option<&Path>) -> Result<PathBuf, String> {
    let dir = match dir {
        Some(dir) => dir.to_path_buf(),
        None => exe_dir()?,
    };
    let mut artifacts = serde_json::Map::new();
    for name in CANDIDATE_ARTIFACTS {
        let path = dir.join(name);
        if !path.is_file() {
            if name == "auto.exe" {
                continue;
            }
            return Err(format!(
                "ace-stamp-candidate: 候选产物缺失 {}",
                path.display()
            ));
        }
        artifacts.insert(name.to_string(), blake3_file(&path)?.into());
    }
    let manifest = serde_json::json!({
        "format": CANDIDATE_FORMAT,
        "plan": "PLAN-064/B-HOST-I",
        "artifacts": artifacts,
    });
    let path = dir.join(CANDIDATE_MANIFEST);
    std::fs::write(
        &path,
        serde_json::to_vec_pretty(&manifest).map_err(|e| e.to_string())?,
    )
    .map_err(|e| format!("ace-stamp-candidate: {}: {e}", path.display()))?;
    eprintln!("[ace-host] candidate stamped -> {}", path.display());
    Ok(path)
}

/// 已核验的 ACE 候选（工具路径 + 身份清单对其的指纹）。
#[derive(Clone, Debug)]
pub struct AceHost {
    pub tool: PathBuf,
    pub tool_digest: String,
    pub manifest: PathBuf,
}

impl AceHost {
    /// 装载候选：定位工具二进制，读身份清单，取工具指纹。**不在启动时
    /// 预先比对文件**——比对放在每次启动前（清单写就后二进制被替换即拒）。
    pub fn load() -> Result<Self, String> {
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
        let tool_digest = value["artifacts"]["auto-ui-tool.exe"]
            .as_str()
            .ok_or_else(|| {
                format!(
                    "候选身份清单未登记 auto-ui-tool.exe：{}",
                    manifest.display()
                )
            })?
            .to_string();
        Ok(Self {
            tool,
            tool_digest,
            manifest,
        })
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
        let actual = blake3_file(&self.tool).map_err(|e| format!("工具二进制不可读：{e}"))?;
        if actual != self.tool_digest {
            return Err(format!(
                "`{}` 身份失配：blake3 期望 {} 实得 {}（清单 {}；非同版候选，拒绝启动；不回退旧 VM）",
                self.tool.display(),
                &self.tool_digest[..16.min(self.tool_digest.len())],
                &actual[..16.min(actual.len())],
                self.manifest.display()
            ));
        }
        let mut cmd = std::process::Command::new(&self.tool);
        cmd.arg("--internal-vm-exec-ace").arg(entry);
        for engine in &launch.engine {
            cmd.env("AUTO_UI_ENGINE", engine);
        }
        cmd.env("AUTO_UI_IN_DESKTOP", "1")
            .stdin(std::process::Stdio::null())
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::null());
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
    fn from_auto_ui(launch: &auto_ui_runtime::ui::session::AceLaunch) -> Self {
        Self {
            app: launch.app.clone(),
            entry: launch.entry.clone(),
            engine: vec![DEFAULT_ENGINE.to_string()],
        }
    }
}

/// 装入会话的启动器。候选不可用时装入的启动器对每次启动都返回具名拒绝——
/// 桌面照常启动，`launch:"ace"` 的 App 逐个被拒，其余 App 不受影响。
pub fn launcher() -> auto_ui_runtime::ui::session::AceLauncher {
    let host = AceHost::load();
    Arc::new(
        move |launch: &auto_ui_runtime::ui::session::AceLaunch| match &host {
            Ok(host) => host.command(&Launch::from_auto_ui(launch)),
            Err(reason) => Err(reason.clone()),
        },
    )
}

/// 取旗标的值（`--flag <value>`；缺席 = None）。
pub fn flag_value(args: &[String], flag: &str) -> Option<String> {
    args.iter()
        .position(|a| a == flag)
        .and_then(|i| args.get(i + 1))
        .cloned()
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
    pub expect: Vec<String>,
    pub close: Option<String>,
    pub timeout_ms: u64,
}

fn records() -> Vec<auto_ui_runtime::ui::session::AceAppRecord> {
    auto_ui_runtime::ui::session::ace_dispatch_ledger()
}

fn docked(id: &str) -> Option<auto_ui_runtime::ui::session::AceAppRecord> {
    records()
        .into_iter()
        .find(|r| r.app == id && r.state == auto_ui_runtime::ui::session::AceAppState::Docked)
}

fn snapshot(ids: &[String]) -> serde_json::Value {
    let all = records();
    let rows: Vec<serde_json::Value> = ids
        .iter()
        .map(|id| {
            let r = all.iter().find(|r| r.app == *id);
            serde_json::json!({
                "app": id,
                "state": r.map(|r| format!("{:?}", r.state)),
                "pid": r.map(|r| r.pid),
                "slot": r.and_then(|r| r.slot),
                "hwnd": r.and_then(|r| r.hwnd),
            })
        })
        .collect();
    serde_json::Value::Array(rows)
}

/// 运行探针，返回证据 JSON（`pass` = 全部判据成立）。
pub fn run_probe(opts: &ProbeOptions) -> serde_json::Value {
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
        values.len() >= 2
            && values
                .iter()
                .enumerate()
                .all(|(i, v)| !values[..i].contains(v))
    };
    let isolated = all_docked
        && distinct(&|r| r.pid as u64)
        && distinct(&|r| r.slot.unwrap_or(0))
        && distinct(&|r| r.hwnd.unwrap_or(0) as u64);
    let mut close = serde_json::Value::Null;
    let mut close_ok = false;
    if let Some(close_id) = opts.close.as_deref() {
        if let Some(target) = docked(close_id) {
            #[cfg(windows)]
            let sent = auto_ui_runtime::ui::native_dock::win32::request_close(
                auto_ui_runtime::ui::native_dock::NativeHwnd(target.hwnd.unwrap_or(0)),
            )
            .is_ok();
            #[cfg(not(windows))]
            let sent = false;
            let others: Vec<String> = ids
                .iter()
                .filter(|id| id.as_str() != close_id)
                .cloned()
                .collect();
            let others_docked = |others: &[String]| others.iter().all(|id| docked(id).is_some());
            let others_before = others_docked(&others);
            let reclaimed = wait_for(&|| {
                records()
                    .iter()
                    .any(|r| r.app == close_id && r.state == AceAppState::Exited)
            });
            std::thread::sleep(std::time::Duration::from_millis(400));
            let others_after = others_docked(&others);
            close_ok = sent && reclaimed && others_before && others_after;
            close = serde_json::json!({
                "app": close_id,
                "wm_close_sent": sent,
                "reclaimed": reclaimed,
                "others_still_docked_before": others_before,
                "others_still_docked_after": others_after,
                "after": snapshot(&ids),
            });
        }
    }
    auto_ui_runtime::ui::iced::renderer::request_host_exit();
    let expected_close = opts.close.is_some();
    serde_json::json!({
        "plan": "PLAN-064/B-HOST-I",
        "boot_launch": ids,
        "all_docked": all_docked,
        "docked": phase_docked,
        "isolated_processes_windows_slots": isolated,
        "close": close,
        "close_reclaim_ok": close_ok,
        "docked_after_ms": docked_at,
        "elapsed_ms": started.elapsed().as_millis(),
        "pass": all_docked && isolated && (!expected_close || close_ok),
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

    /// 候选定位的两个 env 键是进程级状态：Drop 守卫在 panic 时也还原。
    struct EnvGuard(Option<std::ffi::OsString>, Option<std::ffi::OsString>);

    impl EnvGuard {
        fn install(tool: &Path, manifest: &Path) -> Self {
            let guard = Self(
                std::env::var_os(TOOL_ENV),
                std::env::var_os("AUTO_OS_ACE_CANDIDATE_MANIFEST"),
            );
            std::env::set_var(TOOL_ENV, tool);
            std::env::set_var("AUTO_OS_ACE_CANDIDATE_MANIFEST", manifest);
            guard
        }
    }

    impl Drop for EnvGuard {
        fn drop(&mut self) {
            let restore = |key: &str, value: &Option<std::ffi::OsString>| match value {
                Some(value) => std::env::set_var(key, value),
                None => std::env::remove_var(key),
            };
            restore(TOOL_ENV, &self.0);
            restore("AUTO_OS_ACE_CANDIDATE_MANIFEST", &self.1);
        }
    }

    #[test]
    fn p064_stamp_then_tampered_tool_is_refused() {
        let dir = scratch("stamp");
        std::fs::write(dir.join("auto-ui-tool.exe"), b"tool-v1").unwrap();
        std::fs::write(dir.join("ui-desktop.exe"), b"host-v1").unwrap();
        stamp_candidate(Some(&dir)).unwrap();
        let _guard =
            EnvGuard::install(&dir.join("auto-ui-tool.exe"), &dir.join(CANDIDATE_MANIFEST));
        let host = AceHost::load().unwrap();
        let launch = Launch {
            app: "x".into(),
            entry: Some(PathBuf::from("x/src/front/app.at")),
            engine: vec!["ace".into()],
        };
        assert!(host.command(&launch).is_ok(), "同版候选放行");
        // 工具被替换成另一版二进制 → 具名拒。
        std::fs::write(dir.join("auto-ui-tool.exe"), b"tool-v2").unwrap();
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
    fn p064_stamp_requires_tool_and_host() {
        let dir = scratch("stamp-missing");
        std::fs::write(dir.join("auto-ui-tool.exe"), b"tool").unwrap();
        let err = stamp_candidate(Some(&dir)).unwrap_err();
        assert!(err.contains("候选产物缺失"), "{err}");
        let _ = std::fs::remove_dir_all(&dir);
    }
}
