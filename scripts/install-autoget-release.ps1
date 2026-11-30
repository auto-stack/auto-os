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

$servicePath = 'downloads-service.exe'
$clientPath = 'app/gen/front/vue/src/lib/api.ts'
$manifestPath = Join-Path $ReleaseDir 'release-manifest.json'
$receipt = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if ($receipt.product -cne 'auto-get' -or $receipt.source.commit -cne $pinned -or $receipt.source.dirty -ne $false -or
    $receipt.health_interface -cne 'downloads.fpack/1' -or
    $receipt.expected_relative_paths.daemon_bin -cne $servicePath -or
    $receipt.expected_relative_paths.api_client_glue -cne $clientPath) {
    throw 'The AutoGet release identity does not match this desktop.'
}
& python (Join-Path $app 'scripts/release.py') verify $ReleaseDir
if ($LASTEXITCODE -ne 0) { throw 'AutoGet release verification failed.' }

$install = @(
    @{ Path = $clientPath; Role = 'desktop-api-client-glue'; Target = 'gen/front/vue/src/lib/api.ts' },
    @{ Path = $servicePath; Role = 'daemon'; Target = 'dist/downloads-service.exe' }
)
$staged = [Collections.Generic.List[object]]::new()
try {
    foreach ($item in $install) {
        $artifact = @($receipt.artifacts | Where-Object { $_.path -ceq $item.Path -and $_.role -ceq $item.Role })
        if ($artifact.Count -ne 1) {
            throw "The release must identify exactly one artifact for $($item.Role)."
        }
        $target = Join-Path $app $item.Target
        if ((Test-Path -LiteralPath $target -PathType Leaf) -and
            (Get-FileHash -Algorithm SHA256 -LiteralPath $target).Hash -ieq $artifact[0].sha256) {
            continue
        }
        $directory = Split-Path -Parent $target
        [IO.Directory]::CreateDirectory($directory) | Out-Null
        $temporary = Join-Path $directory ('.auto-get-install-' + [Guid]::NewGuid().ToString('N'))
        $staged.Add(@{ Temporary = $temporary; Target = $target })
        [IO.File]::Copy((Join-Path $ReleaseDir $item.Path), $temporary)
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $temporary).Hash -ine $artifact[0].sha256) {
            throw "Copied artifact for $($item.Role) does not match its release receipt."
        }
    }
    foreach ($item in $staged) {
        [IO.File]::Move($item.Temporary, $item.Target, $true)
    }
} finally {
    foreach ($item in $staged) {
        if ([IO.File]::Exists($item.Temporary)) { [IO.File]::Delete($item.Temporary) }
    }
}
Write-Output "Installed pinned AutoGet daemon and desktop API client $pinned."
