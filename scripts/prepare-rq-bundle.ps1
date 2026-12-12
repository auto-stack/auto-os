# PLAN-075. Build once from a stamped Iced candidate and a frozen app set.
# Pass the output directory to ui-desktop --rq-bundle. Never build on launch.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$CandidateDir,
    [Parameter(Mandatory)][string]$OsRoot,
    [Parameter(Mandatory)][string]$Destination,
    [Parameter(Mandatory)][string[]]$AppId
)
$ErrorActionPreference = 'Stop'
$tool = (Get-Item -LiteralPath (Join-Path $CandidateDir 'auto-ui-tool.exe')).FullName
$candidate = Get-Content -Raw -LiteralPath (Join-Path $CandidateDir 'ace-candidate.json') | ConvertFrom-Json
if ((Get-FileHash -LiteralPath $tool -Algorithm SHA256).Hash -ne $candidate.sha256.'auto-ui-tool.exe') {
    throw 'Candidate identity mismatch for auto-ui-tool.exe'
}
$registry = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $OsRoot 'apps.manifest') | ConvertFrom-Json
if (Test-Path -LiteralPath $Destination) { throw "Use a fresh bundle directory ($Destination already exists)" }
$Destination = [System.IO.Path]::GetFullPath($Destination, $PWD.Path)
$staging = (New-Item -ItemType Directory -Path "$Destination.pending-$PID").FullName
$backends = (New-Item -ItemType Directory -Path (Join-Path $staging 'backends')).FullName
$oldRoot = $env:ACE_NODE_DESKTOP_ROOT
$oldRustc = $env:ACE_NODE_DESKTOP_PREPARED_RUSTC
try {
    $env:ACE_NODE_DESKTOP_ROOT = Join-Path $staging 'provider'
    $env:ACE_NODE_DESKTOP_PREPARED_RUSTC = $null
    & $tool --prepare-rq-provider
    if ($LASTEXITCODE -ne 0) { throw 'Could not prepare ui980' }
    foreach ($id in $AppId) {
        $entries = @($registry.apps | Where-Object { $_.id -ceq $id -and $_.launch -eq 'ace' })
        if ($entries.Count -ne 1 -or $id -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*$') {
            throw "Missing or ambiguous ACE application $id"
        }
        $project = Join-Path $OsRoot $entries[0].repo
        $entry = if ($entries[0].entry) { $entries[0].entry } else { 'src/front/app.at' }
        $source = (Get-Item -LiteralPath (Join-Path $project $entry)).FullName
        & $tool --prepare-rq-backend $source (Join-Path $backends $id)
        if ($LASTEXITCODE -ne 0) { throw "Could not prepare $id from $source" }
    }
    if ($staging -ne "$Destination.pending-$PID" -or (Test-Path -LiteralPath $Destination)) {
        throw 'Unexpected staging or output directory'
    }
    Move-Item -LiteralPath $staging -Destination $Destination
} finally {
    $env:ACE_NODE_DESKTOP_ROOT = $oldRoot
    $env:ACE_NODE_DESKTOP_PREPARED_RUSTC = $oldRustc
}
