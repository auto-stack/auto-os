# AutoIME manager — explicit preparation (PLAN-072 T-01).
#
# Resolves the ACE source root in the repository-mandated order
# ($AUTO_LANG_ROOT -> group sibling auto-lang -> main checkout), renders the
# launcher manifest from Cargo.toml.in, builds the thin AV launcher and copies
# it to manager/bin/. Missing prerequisites are named failures: this script
# never falls back to a different runtime.
#
# Usage:
#   pwsh -NoProfile -File manager/scripts/prepare.ps1 [-Configuration release|debug]
param(
  [ValidateSet('release', 'debug')][string]$Configuration = 'release'
)

$ErrorActionPreference = 'Stop'

$manager = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$native = Join-Path $manager 'native'

function Resolve-AutoLangRoot {
  if ($env:AUTO_LANG_ROOT -and (Test-Path (Join-Path $env:AUTO_LANG_ROOT 'experimental/ace/crates/core/Cargo.toml'))) {
    return (Resolve-Path $env:AUTO_LANG_ROOT).Path
  }
  # Group sibling (worktree layout: <group>/auto-os + <group>/auto-lang).
  $repoRoot = Split-Path -Parent (Split-Path -Parent $manager)
  $sibling = Join-Path (Split-Path -Parent $repoRoot) 'auto-lang'
  if (Test-Path (Join-Path $sibling 'experimental/ace/crates/core/Cargo.toml')) {
    return (Resolve-Path $sibling).Path
  }
  $main = 'D:/autostack/auto-lang'
  if (Test-Path (Join-Path $main 'experimental/ace/crates/core/Cargo.toml')) {
    return $main
  }
  throw ('[prepare] ACE source root not found. Tried $AUTO_LANG_ROOT, group sibling ' +
         "'$sibling', and '$main'. The manager runs on the new ACE AV only; there is no fallback.")
}

$langRoot = Resolve-AutoLangRoot
Write-Host "[prepare] ACE source root: $langRoot"

$template = Join-Path $native 'Cargo.toml.in'
$manifest = Join-Path $native 'Cargo.toml'
$text = Get-Content $template -Raw -Encoding UTF8
$text = $text.Replace('@AUTO_LANG_ROOT@', ($langRoot -replace '\\', '/'))
Set-Content -Path $manifest -Value $text -Encoding UTF8 -NoNewline
Write-Host "[prepare] rendered $manifest"

$rustc = (Get-Command rustc -ErrorAction SilentlyContinue)
if (-not $rustc) { throw '[prepare] rustc not found on PATH (explicit prerequisite)' }
$cargo = (Get-Command cargo -ErrorAction SilentlyContinue)
if (-not $cargo) { throw '[prepare] cargo not found on PATH (explicit prerequisite)' }

Push-Location $native
try {
  $cargoArgs = @('build', '--bin', 'autoime-config')
  if ($Configuration -eq 'release') { $cargoArgs += '--release' }
  & cargo @cargoArgs
  if ($LASTEXITCODE -ne 0) { throw "[prepare] cargo build failed ($LASTEXITCODE)" }
} finally {
  Pop-Location
}

$outDir = if ($Configuration -eq 'release') { 'release' } else { 'debug' }
# Cargo's target dir may be redirected (daily builds reuse a prepared ACE
# cache); locate the artifact where cargo actually wrote it.
$targetDir = if ($env:CARGO_TARGET_DIR) { $env:CARGO_TARGET_DIR } else { Join-Path $native 'target' }
$exe = Join-Path $targetDir "$outDir/autoime-config.exe"
if (-not (Test-Path $exe)) { throw "[prepare] build product missing: $exe" }
$bin = Join-Path $manager 'bin'
New-Item -ItemType Directory -Force $bin | Out-Null
Copy-Item $exe (Join-Path $bin 'autoime-config.exe') -Force

$hash = (Get-FileHash (Join-Path $bin 'autoime-config.exe') -Algorithm SHA256).Hash
$rustcVersion = (& rustc --version).Trim()
$langRev = (& git -C $langRoot rev-parse HEAD).Trim()
Write-Host "[prepare] launcher: $(Join-Path $bin 'autoime-config.exe')"
Write-Host "[prepare] identity: rustc=$rustcVersion ace_rev=$langRev sha256=$hash"
