# AutoIME installer — stage the AV phrase manager (PLAN-072 T-04).
#
# Explicit preparation: manager/scripts/prepare.ps1 must have produced
# manager/bin/autoime-config.exe + identity.txt. This script stages the
# launcher, the Auto business sources and the build identity into the Inno
# staging tree, and refuses to continue when the launcher hash does not match
# the recorded identity (named failure, no package).
#
# Usage (called by build.cmd):
#   pwsh -NoProfile -File stage-manager.ps1 -Autoime <autoime root> -Stage <stage dir>
param(
  [Parameter(Mandatory = $true)][string]$Autoime,
  [Parameter(Mandatory = $true)][string]$Stage
)

$ErrorActionPreference = 'Stop'

$exe = Join-Path $Autoime 'manager\bin\autoime-config.exe'
$identity = Join-Path $Autoime 'manager\bin\identity.txt'
$srcDir = Join-Path $Autoime 'manager\src'
foreach ($path in @($exe, $identity, $srcDir)) {
  if (-not (Test-Path $path)) {
    throw "[stage-manager] preparation missing: $path (run manager\scripts\prepare.ps1 first)"
  }
}
$sources = @(Get-ChildItem $srcDir -Filter *.at)
if ($sources.Count -eq 0) {
  throw "[stage-manager] preparation missing: no Auto sources under $srcDir"
}

$stageManager = Join-Path $Stage 'manager'
$stageSrc = Join-Path $stageManager 'src'
New-Item -ItemType Directory -Force $stageSrc | Out-Null
Copy-Item $exe (Join-Path $Stage 'autoime-config.exe') -Force
foreach ($source in $sources) {
  Copy-Item $source.FullName (Join-Path $stageSrc $source.Name) -Force
}
Copy-Item $identity (Join-Path $stageManager 'identity.txt') -Force

$text = Get-Content $identity -Raw
if ($text -notmatch 'launcher_sha256=([0-9A-Fa-f]{64})') {
  throw '[stage-manager] identity.txt has no launcher_sha256'
}
$want = $Matches[1].ToUpperInvariant()
$got = (Get-FileHash (Join-Path $Stage 'autoime-config.exe') -Algorithm SHA256).Hash
if ($want -ne $got) {
  throw "[stage-manager] staged launcher hash mismatch: $got != $want"
}
if ($text -notmatch 'crt_static=1') {
  Write-Warning '[stage-manager] launcher was built with a dynamic CRT; the offline package would need the VC++ redistributable'
}
Write-Host ("[stage-manager] staged launcher sha256={0} + {1} Auto sources + identity" -f $want, $sources.Count)
