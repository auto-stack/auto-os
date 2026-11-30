param(
    [Parameter(Mandatory)] [string]$ReleaseDir,
    [string]$OsRoot = (Split-Path $PSScriptRoot -Parent)
)

$ErrorActionPreference = 'Stop'
$OsRoot = (Resolve-Path -LiteralPath $OsRoot).Path
$ReleaseDir = (Resolve-Path -LiteralPath $ReleaseDir).Path
$app = Join-Path $OsRoot 'apps/auto-get'
$indexEntry = & git -C $OsRoot ls-files --stage -- apps/auto-get
if ($LASTEXITCODE -ne 0 -or $indexEntry -notmatch '^160000 ([0-9a-f]{40}) 0\s+apps/auto-get$') {
    throw 'AutoGet gitlink is missing from the AutoOS index.'
}
$pinned = $Matches[1]
$checkedOut = & git -C $app rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $checkedOut -cne $pinned) {
    throw 'The AutoGet checkout must match the AutoOS gitlink.'
}

$manifestPath = Join-Path $ReleaseDir 'release-manifest.json'
$receipt = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if ($receipt.product -cne 'auto-get' -or $receipt.source.commit -cne $pinned -or $receipt.source.dirty -ne $false -or
    $receipt.health_interface -cne 'downloads.fpack/1' -or
    $receipt.expected_relative_paths.daemon_bin -cne 'downloads-service.exe') {
    throw 'The AutoGet release identity does not match this desktop.'
}
& python (Join-Path $app 'scripts/release.py') verify $ReleaseDir
if ($LASTEXITCODE -ne 0) { throw 'AutoGet release verification failed.' }
$daemon = @($receipt.artifacts | Where-Object { $_.path -ceq 'downloads-service.exe' -and $_.role -ceq 'daemon' })
if ($daemon.Count -ne 1) { throw 'The release must identify exactly one download daemon.' }

$dist = Join-Path $app 'dist'
[IO.Directory]::CreateDirectory($dist) | Out-Null
$target = Join-Path $dist 'downloads-service.exe'
$temporary = Join-Path $dist ('.downloads-service-' + [Guid]::NewGuid().ToString('N') + '.exe')
try {
    [IO.File]::Copy((Join-Path $ReleaseDir 'downloads-service.exe'), $temporary)
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $temporary).Hash -ine $daemon[0].sha256) {
        throw 'The copied download daemon does not match its release receipt.'
    }
    [IO.File]::Move($temporary, $target, $true)
} finally {
    if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
}
Write-Output "Installed pinned AutoGet daemon $pinned."
