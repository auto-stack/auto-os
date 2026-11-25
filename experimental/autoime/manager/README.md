# AutoIME manager — layout, preparation, and the AV runtime contract (PLAN-072)

User-level phrase manager for AutoIME. The product surface is a command-line
tool (`autoime-config`) that lists, adds, removes, imports and exports explicit
phrases in the existing `custom_phrase.txt`, then applies them through the
existing `autoime_deploy.exe` deployment path.

## Layout

```
manager/
  pac.at                  product manifest (name/version/entry; not a UI app)
  src/                    Auto business source (T-02: main.at + phrases.at)
  probe/                  T-01 acceptance probe (not shipped)
  native/                 thin ACE AV launcher (Rust)
    Cargo.toml.in         template; Cargo.toml is rendered by prepare.ps1
    src/main.rs           discover sources -> assemble sys stdlib -> compile ->
                          run on AV -> console passthrough -> exit status
  scripts/prepare.ps1     resolve ACE root, render manifest, build, copy to bin/
  scripts/run.ps1         run the prepared launcher against in-repo sources
  bin/                    built launcher (git-ignored)
```

The launcher is deliberately thin: it owns source discovery, the ACE
assembly/compile call, the per-run capability grant, and process exit
semantics. Phrase parsing, validation, merging and command interpretation are
Auto source, so later front ends (GUI) consume the same module.

## Preparation and run (development)

```powershell
pwsh -NoProfile -File experimental/autoime/manager/scripts/prepare.ps1
pwsh -NoProfile -File experimental/autoime/manager/scripts/run.ps1 -Program probe roundtrip in.txt out.txt
```

`prepare.ps1` resolves the ACE source root in the repository-mandated order:

1. `$AUTO_LANG_ROOT`
2. group sibling `auto-lang` (worktree layout: `<group>/auto-os` + `<group>/auto-lang`)
3. `D:/autostack/auto-lang`

A missing root, missing `rustc`/`cargo`, or a failed build is a named
preparation failure. There is no fallback runtime: the manager runs on the new
ACE AV only.

`run.ps1` sets `AUTOIME_MANAGER_DIR` to `manager/src` or `manager/probe` and
passes every remaining argument to the Auto program as its argv.

## Runtime contract (T-01 verified)

- **argv** is the real process command line (`std.process.args`); quoting,
  Chinese, spaces and emoji survive unchanged.
- **Data files** are read/written with `std.file` (UTF-8; missing or unreadable
  input is distinguished via `read_bytes`' Option; `read_text` returns `""`).
  Writes use a same-directory staging file plus `replace_atomic` so a failed
  write keeps the previous file.
- **Deploy** runs the existing native `autoime_deploy.exe` through
  `std.process.spawn5`; its exit status is the observed result.
- **stdout/stderr** go through the AV console lane and are re-emitted
  byte-exactly by the launcher.
- **Exit status** is the program's own `int` result (`return n`) or
  `std.process.exit(n)`.
- **Stack**: ACE's front end recurses over module sources; the launcher is
  linked with a 32 MiB stack (`/STACK:33554432`, same as the auto-os desktop
  host). A default-stack build overflows during binding.

## Named upstream defect (auto-lang owner)

At the pinned SDK, the frozen assembled 972 stdlib set cannot parse
`stdlib/ace/asm/list.at`: its `xs[i]` index expression is rejected by the
packages-modules front door (`source.unsupported` "`fn` is not part of this
source profile"). The repository's own
`sys_d01_d06_1064::v02_d01_d02_file_text_range_and_dir_names_av` fails for the
same reason. The manager never imports `std.list`, so the launcher drops that
one module from the assembled input set. The minimal reproducer and the handoff
are recorded in `docs/plans/072-autoime-ace-phrase-manager.md` (§9, T-01); the
filter must be re-verified when auto-lang lands the parse fix.

## Data location

Default user data: `%LOCALAPPDATA%\AutoIME\rime` (`custom_phrase.txt`), as
produced by PLAN-069..071. `AUTOIME_RIME_USER_DATA_DIR` overrides it; the
manager's `--user-data-dir` will point at isolated directories in tests.
