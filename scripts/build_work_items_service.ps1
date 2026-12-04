#!/usr/bin/env pwsh
# PLAN-092 T-02：Work Items FeaturePack 服务可执行件发布入口
# 严格产物绑定：成员名取自本构建日志，exe 取自该成员在本缓存根的产物；只回收自有 PID。
[CmdletBinding()]
param(
    [string]$TodoRoot,
    [string]$Port = '17915',
    [int]$WaitSecs = 600,
    [string]$TargetRoot
)

$ErrorActionPreference = 'Stop'
function Fail([string]$Message, [int]$Code = 1) {
    Write-Error "build_work_items_service: $Message"
    exit $Code
}

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$osRoot = Resolve-Path (Join-Path $scriptDir '..')
$parent = Split-Path -Parent $osRoot

function Resolve-Root([string]$Explicit, [string]$EnvName, [string]$Repo, [string]$Probe, [string]$What) {
    $candidates = @(
        $Explicit,
        [Environment]::GetEnvironmentVariable($EnvName, 'Process'),
        (Join-Path $parent $Repo),
        "D:/autostack/$Repo"
    ) | Where-Object { $_ }
    foreach ($c in $candidates) {
        if (Test-Path -LiteralPath (Join-Path $c $Probe) -PathType Leaf) {
            return (Resolve-Path -LiteralPath $c).Path
        }
    }
    Fail "$What root not found ($EnvName -> sibling -> main checkout)" 2
}

$todo = if ($TodoRoot) {
    if (-not (Test-Path (Join-Path $todoRoot 'pac.at'))) { Fail "todo root invalid: $TodoRoot" }
    (Resolve-Path $TodoRoot).Path
} else { Resolve-Root $null 'AUTO_TODO_ROOT' 'auto-todo' 'pac.at' 'todo' }
$autoBin = Join-Path (Resolve-Root $null 'AUTO_MAN_ROOT' 'auto-man' 'target/debug/auto.exe' 'auto-man') 'target/debug/auto.exe'
$toolRepo = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $autoBin))
$toolParent = Split-Path -Parent $toolRepo
$langRoot = if (Test-Path -LiteralPath (Join-Path $toolParent 'auto-lang/crates/auto-lang/Cargo.toml') -PathType Leaf) {
    (Resolve-Path -LiteralPath (Join-Path $toolParent 'auto-lang')).Path
} else {
    Resolve-Root $null 'AUTO_LANG_ROOT' 'auto-lang' 'crates/auto-lang/Cargo.toml' 'auto-lang'
}

$artHome = if ($env:PLAN_ARTIFACTS_HOME) { $env:PLAN_ARTIFACTS_HOME } else { 'D:/autostack/plan-artifacts/plan-092' }
New-Item -ItemType Directory -Force -Path $artHome | Out-Null
$log = Join-Path $artHome ("build-work-items-service-{0:yyyyMMdd-HHmmss}.log" -f (Get-Date))

$explicitTargetRoot = [bool]$TargetRoot
if (-not $TargetRoot) { $TargetRoot = Join-Path $langRoot 'target/generated-consumers' }
New-Item -ItemType Directory -Force -Path $TargetRoot | Out-Null
$TargetRoot = (Resolve-Path $TargetRoot).Path.Replace('\', '/')

$todoSha = (& git -C $todo rev-parse HEAD).Trim()
$toolSha = (& git -C $toolRepo rev-parse HEAD 2>$null)
if ($LASTEXITCODE -ne 0) { $toolSha = 'unknown' }
$buildStart = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
Write-Output "[publish] todo=$todo"
Write-Output "[publish] todo HEAD=$todoSha"
Write-Output "[publish] auto=$autoBin"
Write-Output "[publish] tool HEAD=$toolSha"
Write-Output "[publish] target-root=$TargetRoot"
Write-Output "[publish] build port=$Port"

if ($explicitTargetRoot) { $env:AUTO_GENERATED_TARGET_ROOT = $TargetRoot }
else { Remove-Item Env:AUTO_GENERATED_TARGET_ROOT -ErrorAction SilentlyContinue }
$proc = Start-Process -FilePath $autoBin -ArgumentList @('service', '--server', 'rust', '-B', $Port) `
    -WorkingDirectory $todo -RedirectStandardOutput $log -RedirectStandardError "$log.err" `
    -PassThru -WindowStyle Hidden
$ready = $false
$deadline = (Get-Date).AddSeconds($WaitSecs)
while ((Get-Date) -lt $deadline) {
    if ((Test-Path $log) -and (Select-String -Path $log -Pattern 'AUTO_SERVICE_READY' -Quiet)) { $ready = $true; break }
    if ($proc.HasExited) { break }
    Start-Sleep -Seconds 2
}
if (-not $proc.HasExited) {
    & taskkill /T /F /PID $proc.Id 2>$null | Out-Null
}
Start-Sleep -Seconds 1
if (-not $ready) {
    Fail "auto service 未在 ${WaitSecs}s 内就绪（log: $log）" 3
}

$member = $null
foreach ($line in (Get-Content $log -Encoding UTF8)) {
    if ($line -match 'Generated Rust server: ([A-Za-z0-9._-]+)/') { $member = $Matches[1] }
}
if (-not $member) { Fail "构建日志缺 'Generated Rust server: <member>/' 行（log: $log）" 4 }

$searchPattern = if ($explicitTargetRoot) { '/release/[^/]+\.exe$' } else { '/[0-9a-f]+/release/[^/]+\.exe$' }
$cands = @(Get-ChildItem -Path $TargetRoot -Filter "$member.exe" -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName.Replace('\', '/') -match $searchPattern })
if ($cands.Count -ne 1) {
    Fail "本构建成员产物定位非唯一或缺席（member=$member, root=$TargetRoot, n=$($cands.Count)；log: $log）" 4
}
$exe = $cands[0].FullName
$exeMtime = [long](Get-Item $exe).LastWriteTimeUtc.Subtract([DateTime]'1970-01-01').TotalSeconds
$finishedInLog = $false
foreach ($lf in @($log, "$log.err")) {
    if ((Test-Path $lf) -and (Select-String -Path $lf -Pattern 'Finished' -Quiet)) { $finishedInLog = $true }
}
if ($exeMtime -lt $buildStart -and -not $finishedInLog) {
    Fail "产物 mtime 早于构建起点且日志无 cargo Finished——绑定证据不足，拒绝发布" 5
}

$pubDir = Join-Path $todo 'target/release'
New-Item -ItemType Directory -Force -Path $pubDir | Out-Null
$pub = Join-Path $pubDir 'work-items-service.exe'
Copy-Item -Force $exe $pub
$pubSha = (Get-FileHash -Algorithm SHA256 $pub).Hash.ToLower()
Write-Output "[publish] member=$member"
Write-Output "[publish] source exe=$exe"
Write-Output "[publish] published=$pub"
Write-Output "[publish] published sha256=$pubSha"
Write-Output "[publish] supported fp surface: GET /api/health (work-items.fpack/1); POST /api/fp/v1/{health,query,create,link,set-done,get,receipt}"
Write-Output "[publish] receipt: todo HEAD=$todoSha member=$member tool HEAD=$toolSha exe=$pub sha256=$pubSha"
