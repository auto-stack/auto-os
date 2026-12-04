param(
    [string]$PolicyPath = (Join-Path $env:APPDATA 'auto-todo/data/fp-policy.json'),
    [string[]]$Scopes = @('note:n-1')
)

$ErrorActionPreference = 'Stop'
$PolicyPath = [IO.Path]::GetFullPath($PolicyPath)
$policyDirectory = Split-Path -Parent $PolicyPath
[IO.Directory]::CreateDirectory($policyDirectory) | Out-Null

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
            throw 'Invalid work-items policy entries.'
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

    $notesCred = Get-ManagedCredential 'auto-notes'
    $calCred = Get-ManagedCredential 'auto-calendar'
    $entries = @($existing | Where-Object { $_.principal -cne 'auto-notes' -and $_.principal -cne 'auto-calendar' })
    $entries += [ordered]@{
        cred = $notesCred
        principal = 'auto-notes'
        app_id = '015-notes'
        operations = @('query', 'create', 'link', 'set_done', 'get', 'receipt', 'unlink')
        scopes = @($Scopes)
    }
    $entries += [ordered]@{
        cred = $calCred
        principal = 'auto-calendar'
        app_id = '016-calendar'
        operations = @('query_schedule', 'schedule_create', 'reschedule', 'set_done', 'get', 'receipt', 'unlink')
        scopes = @('calendar:schedule')
    }

    $next = @{ entries = $entries } | ConvertTo-Json -Depth 6
    $temporary = Join-Path $policyDirectory ('.work-items-policy-' + [Guid]::NewGuid().ToString('N'))
    try {
        [IO.File]::WriteAllText($temporary, $next, [Text.UTF8Encoding]::new($false))
        [IO.File]::Move($temporary, $PolicyPath, $true)
    } finally {
        if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
    }
} finally {
    $lock.Dispose()
}
Write-Output 'Work Items policy is ready.'
