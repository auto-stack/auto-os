param(
    [string]$PolicyPath = (Join-Path $env:APPDATA 'auto-get/data/fp-policy.json'),
    [string]$ExplorerRoot = (Join-Path $env:USERPROFILE 'Downloads'),
    [string]$CenterRoot = (Join-Path $env:USERPROFILE 'Downloads/AutoGet'),
    [string]$ScapeRoot = (Join-Path $env:USERPROFILE 'Downloads/AutoScape')
)

$ErrorActionPreference = 'Stop'
$PolicyPath = [IO.Path]::GetFullPath($PolicyPath)
$ExplorerRoot = [IO.Path]::GetFullPath($ExplorerRoot)
$CenterRoot = [IO.Path]::GetFullPath($CenterRoot)
$ScapeRoot = [IO.Path]::GetFullPath($ScapeRoot)
$policyDirectory = Split-Path -Parent $PolicyPath
foreach ($directory in @($policyDirectory, $ExplorerRoot, $CenterRoot, $ScapeRoot)) {
    [IO.Directory]::CreateDirectory($directory) | Out-Null
}

# A lock covers read, credential generation, and atomic replacement across provisioners.
$lock = $null
for ($attempt = 0; $attempt -lt 50 -and !$lock; $attempt++) {
    try {
        $lock = [IO.File]::Open("$PolicyPath.lock", 'OpenOrCreate', 'ReadWrite', 'None')
    } catch [IO.IOException] {
        if ($attempt -eq 49) { throw }
        Start-Sleep -Milliseconds 100
    }
}
try {
    $existing = @()
    if (Test-Path -LiteralPath $PolicyPath) {
        $policy = Get-Content -LiteralPath $PolicyPath -Raw | ConvertFrom-Json
        if ($null -eq $policy.PSObject.Properties['entries'] -or $policy.entries -isnot [array]) {
            throw 'Invalid downloads policy entries.'
        }
        $existing = $policy.entries
    }

    function Get-ManagedCredential([string]$Principal) {
        $entry = @($existing | Where-Object { $_.principal -ceq $Principal })
        if ($entry.Count -gt 1 -or ($entry.Count -eq 1 -and $entry[0].cred -cnotmatch '^[0-9a-f]{64}$')) {
            throw "Invalid stored credential for $Principal."
        }
        if ($entry.Count -eq 1) { return [string]$entry[0].cred }
        $bytes = [byte[]]::new(32)
        [Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
        return [Convert]::ToHexString($bytes).ToLowerInvariant()
    }

    $centerCredential = Get-ManagedCredential 'auto-get-center'
    $explorerCredential = Get-ManagedCredential 'auto-explorer'
    $scapeCredential = Get-ManagedCredential 'auto-scape'
    if ($centerCredential -ceq $explorerCredential -or $centerCredential -ceq $scapeCredential -or
        $explorerCredential -ceq $scapeCredential) { throw 'Download credentials must be distinct.' }

    $ownerOps = @('submit', 'get', 'list', 'pause', 'resume', 'cancel', 'retry')
    $entries = @($existing | Where-Object { $_.principal -cnotin @('auto-get-center', 'auto-explorer', 'auto-scape') })
    $entries += [ordered]@{
        cred = $centerCredential
        principal = 'auto-get-center'
        source_app_id = 'auto-get'
        operations = $ownerOps + @('sources', 'receipt')
        global_operations = @('get', 'list', 'sources', 'pause', 'resume', 'cancel', 'retry', 'receipt')
        dir_scopes = @($CenterRoot)
    }
    $entries += [ordered]@{
        cred = $explorerCredential
        principal = 'auto-explorer'
        source_app_id = 'explorer'
        operations = $ownerOps
        dir_scopes = @($ExplorerRoot)
    }
    # The browser hands downloads over as intents; it never submits or transfers itself.
    $entries += [ordered]@{
        cred = $scapeCredential
        principal = 'auto-scape'
        source_app_id = 'autoscape'
        operations = @('handoff_prepare', 'handoff_confirm', 'handoff_get', 'handoff_abandon', 'get', 'list', 'receipt')
        dir_scopes = @($ScapeRoot)
    }

    $next = @{ entries = $entries } | ConvertTo-Json -Depth 6
    $temporary = Join-Path $policyDirectory ('.downloads-policy-' + [Guid]::NewGuid().ToString('N'))
    try {
        [IO.File]::WriteAllText($temporary, $next, [Text.UTF8Encoding]::new($false))
        [IO.File]::Move($temporary, $PolicyPath, $true)
    } finally {
        if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
    }
} finally {
    $lock.Dispose()
}
Write-Output 'AutoGet policy is ready.'
