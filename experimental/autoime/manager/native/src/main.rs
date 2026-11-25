// AutoIME user-phrase manager — thin ACE AV launcher (PLAN-072 T-01).
//
// What this binary is (and is not)
// --------------------------------
// The manager's behaviour is plain Auto source under `manager/src/`; this
// native entry only:
//   1. discovers that source closure next to itself (`<exe_dir>\manager\src`)
//      or, for development, at `AUTOIME_MANAGER_DIR`;
//   2. assembles it with the frozen ACE system library (`std.file/path/env/
//      process/text/conv`) and compiles it through the shared ACE front door;
//   3. runs the compiled product on the new ACE AV (never the legacy AutoVM),
//      with the process command line as the program's argv and a per-run
//      capability grant;
//   4. re-emits the program's captured console streams byte-exactly and exits
//      with the program's own status.
//
// Named upstream defect (T-01 finding, auto-lang owner): HEAD's frozen 972
// assembled set cannot parse `stdlib/ace/asm/list.at` — the module uses the
// index expression `xs[i]`, which the packages-modules front door rejects
// ("`fn` is not part of this source profile"); the repo's own
// `sys_d01_d06_1064::v02_d01_d02_file_text_range_and_dir_names_av` fails for
// the same reason. The manager's import closure never names `std.list`, so
// this launcher removes exactly that one frozen module from the assembled
// input set and keeps the AV lane. When auto-lang lands the parse fix this
// filter becomes a no-op and must be re-verified, not silently kept.
//
// Requirements are recorded in docs/plans/072-autoime-ace-phrase-manager.md
// (§9, T-01) and manager/README.md.

use std::path::{Path, PathBuf};
use std::time::Instant;

use ace_av::modules::packages::PackageAvTarget;
use ace_av_core::contract::ExecOutcome;
use ace_av_core::host::{ConsoleHost, HostError, Stream};
use ace_av_core::platform_io::Win32PlatformIo;
use ace_av_core::{CancelFlag, ExecLimits};
use ace_core::source::cst::FrontBudget;
use ace_core::source::packages::{
    AssemblyBackend, PackageAssemblyContext, ProviderChoice, TargetOs,
};
use ace_source_query::modules::packages::{
    assemble_stdlib_sys_inputs, compile_assembled_aggregates_inputs,
};

/// Bounded console capture (the AV console lane's per-run cap is the same
/// 64 KiB budget the system library uses for piped output).
#[derive(Default)]
struct Passthrough {
    stdout: Vec<u8>,
    stderr: Vec<u8>,
}

impl ConsoleHost for Passthrough {
    fn retained_bytes(&self) -> usize {
        self.stdout.len() + self.stderr.len()
    }
    fn write(
        &mut self,
        stream: Stream,
        bytes: &[u8],
        _cancel: &CancelFlag,
    ) -> Result<(), HostError> {
        if bytes.len() > ace_av_core::host::MAX_CALL_BYTES
            || self.retained_bytes() + bytes.len() > ace_av_core::host::MAX_RUN_BYTES
        {
            return Err(HostError::Resource);
        }
        match stream {
            Stream::Stdout => self.stdout.extend_from_slice(bytes),
            Stream::Stderr => self.stderr.extend_from_slice(bytes),
        }
        Ok(())
    }
}

/// The exact capabilities the manager's Auto source declares. Nothing wider:
/// no network, no env writes, no spawn beyond the documented deploy child.
fn grants() -> Vec<String> {
    vec![
        "console.stdout".into(),
        "console.stderr".into(),
        "platform.io.stdout".into(),
        "platform.io.stderr".into(),
        "platform.io.stdin".into(),
        "platform.io.write".into(),
        "platform.mem".into(),
        "platform.file".into(),
        "platform.file.path".into(),
        "platform.env".into(),
        "platform.clock".into(),
        "platform.entropy".into(),
        "platform.process".into(),
    ]
}

fn manager_dir() -> PathBuf {
    if let Some(v) = std::env::var_os("AUTOIME_MANAGER_DIR") {
        return PathBuf::from(v);
    }
    let exe = std::env::current_exe().unwrap_or_default();
    exe.parent()
        .unwrap_or(Path::new("."))
        .join("manager")
}

fn store_dir() -> PathBuf {
    if let Some(v) = std::env::var_os("AUTOIME_MANAGER_STORE") {
        return PathBuf::from(v);
    }
    if let Some(local) = std::env::var_os("LOCALAPPDATA") {
        return PathBuf::from(local).join("AutoIME").join("manager-store");
    }
    std::env::temp_dir().join("autoime-manager-store")
}

fn fail(code: i32, msg: String) -> ! {
    eprintln!("autoime-config: {msg}");
    std::process::exit(code);
}

fn main() {
    let started = Instant::now();
    let trace = std::env::var_os("AUTOIME_MANAGER_TRACE").is_some();

    let root = manager_dir();
    let src_dir = if root.join("src").is_dir() {
        root.join("src")
    } else {
        root.clone()
    };
    let mut app_files: Vec<(String, String)> = Vec::new();
    let entries = match std::fs::read_dir(&src_dir) {
        Ok(v) => v,
        Err(e) => fail(
            70,
            format!(
                "manager sources not found at {} ({e}); set AUTOIME_MANAGER_DIR for a dev run",
                src_dir.display()
            ),
        ),
    };
    for entry in entries.flatten() {
        let path = entry.path();
        if path.extension().and_then(|e| e.to_str()) != Some("at") {
            continue;
        }
        let name = path
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or_default()
            .to_string();
        let Ok(src) = std::fs::read_to_string(&path) else {
            fail(70, format!("cannot read {}", path.display()));
        };
        app_files.push((name, src));
    }
    app_files.sort_by(|a, b| a.0.cmp(&b.0));
    if !app_files.iter().any(|(n, _)| n == "main.at") {
        fail(70, format!("no main.at under {}", src_dir.display()));
    }

    let mut ctx = PackageAssemblyContext::new(
        AssemblyBackend::Av,
        ProviderChoice::Auto,
        TargetOs::Windows,
    );
    let mut inputs = match assemble_stdlib_sys_inputs(&app_files, "app::main", &mut ctx) {
        Ok(v) => v,
        Err(e) => fail(71, format!("assembly: {e}")),
    };
    // See the module comment: exactly one frozen module is unparseable at the
    // pinned SDK (auto-lang bug), and the manager never imports it.
    inputs.retain(|i| !(i.package == "std" && i.id == "list"));

    let product = match compile_assembled_aggregates_inputs(
        &inputs,
        "app::main",
        FrontBudget::WORK_OWNED_64MIB,
        &ctx,
    ) {
        Ok(p) => p,
        Err(diags) => fail(
            72,
            format!(
                "compile: {}",
                diags
                    .iter()
                    .map(|d| format!(
                        "[{}] {}@{:?} @{}..{}: {}",
                        d.module,
                        d.diagnostic.code,
                        d.diagnostic.stage,
                        d.diagnostic.span.start,
                        d.diagnostic.span.end,
                        d.diagnostic.message
                    ))
                    .collect::<Vec<_>>()
                    .join("; ")
            ),
        ),
    };

    let store = store_dir();
    if let Err(e) = std::fs::create_dir_all(&store) {
        fail(73, format!("store dir {}: {e}", store.display()));
    }
    let target = match PackageAvTarget::cold(&store, &product) {
        Ok(t) => t,
        Err(e) => fail(73, format!("link: {e}")),
    };

    let mut console = Passthrough::default();
    let mut backend = Win32PlatformIo::default();
    let limits = ExecLimits {
        max_steps: 50_000_000,
        ..Default::default()
    };
    let cancel = CancelFlag::default();
    let run_started = Instant::now();
    let result = target.run_platform_value_with(
        &limits,
        &cancel,
        Some(&mut console),
        &grants(),
        &mut backend,
    );
    let run_ms = run_started.elapsed().as_millis();

    use std::io::Write as _;
    let _ = std::io::stdout().write_all(&console.stdout);
    let _ = std::io::stderr().write_all(&console.stderr);
    let _ = std::io::stdout().flush();

    if trace {
        eprintln!(
            "autoime-config: compile_ms={} run_ms={} total_ms={}",
            started.elapsed().as_millis().saturating_sub(run_ms),
            run_ms,
            started.elapsed().as_millis()
        );
    }

    match result {
        Ok((ExecOutcome::Exit { code }, _)) => std::process::exit(code),
        Ok((ExecOutcome::Success { value, .. }, _)) => {
            let code = match value {
                ace_av_core::contract::Value::I32(v) => v,
                _ => 0,
            };
            std::process::exit(code);
        }
        Ok((other, summary)) => fail(
            74,
            format!("outcome={other:?} summary={summary:?}"),
        ),
        Err(e) => fail(75, format!("exec: {e}")),
    }
}
