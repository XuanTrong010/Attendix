[CmdletBinding()]
param(
    [ValidateRange(1024, 65535)][int]$BackendPort = 8000,
    [ValidateRange(1024, 65535)][int]$FrontendPort = 5173,
    [ValidateRange(10, 180)][int]$StartupTimeoutSeconds = 60,
    [switch]$CheckOnly
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts\Local.Common.ps1')

function Start-CampusCheckLocal {
    param([int]$BackendPort = 8000, [int]$FrontendPort = 5173, [int]$TimeoutSeconds = 60, [switch]$CheckOnly)
    if ($BackendPort -eq $FrontendPort) { throw 'Backend va frontend phai dung hai cong khac nhau.' }
    $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
    $frontend = Join-Path $projectRoot 'frontend'
    if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath (Join-Path $frontend 'node_modules\vite\bin\vite.js'))) {
        throw 'Cai dependencies theo README.md truoc khi chay.'
    }
    $node = (Get-Command node.exe -ErrorAction Stop).Source
    New-Item -ItemType Directory -Path $localDirectory -Force | Out-Null
    try { $launchLock = [IO.File]::Open((Join-Path $localDirectory 'launch.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None) }
    catch { throw 'CampusCheck local dang chay/khoi dong. Dung stop-campuscheck-local.ps1 truoc.' }
    $runId = [Guid]::NewGuid().ToString('N')
    $state = [pscustomobject]@{ version = 1; runId = $runId; processes = @() }
    $previous = @{}
    try {
        $existing = Read-LocalState
        if ($existing) {
            foreach ($record in $existing.processes) {
                $owned = Get-OwnedLocalProcess $record
                if ($owned) { $owned.Dispose(); throw 'Mot luot local cu van dang chay. Dung stop-campuscheck-local.ps1 truoc.' }
            }
        }
        Assert-LocalPortFree $BackendPort
        Assert-LocalPortFree $FrontendPort
        if (-not $CheckOnly) { Save-LocalState $state }
        $overrides = @{
            CORS_ORIGINS = "http://localhost:$FrontendPort,http://127.0.0.1:$FrontendPort"
            ADMIN_COOKIE_SECURE = '0'
            API_PROXY_TARGET = "http://127.0.0.1:$BackendPort"
            CAMPUSCHECK_LOCAL_HTTP = '1'
            __VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS = ''
            CAMPUSCHECK_BACKEND_PORT = "$BackendPort"
            CAMPUSCHECK_LOCAL_STOP_FILE = (Join-Path $localDirectory ($runId + '.stop'))
        }
        foreach ($name in $overrides.Keys) {
            $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
            [Environment]::SetEnvironmentVariable($name, $overrides[$name], 'Process')
        }
        Push-Location $projectRoot
        try {
            & $python -B -m scripts.check_local
            if ($LASTEXITCODE -ne 0) { throw 'Kiem tra du lieu/khoa/AI local that bai. Du lieu duoc giu nguyen; xem README.md.' }
        } finally { Pop-Location }
        if ($CheckOnly) { Write-Host 'PASS: dependencies, admin, SQLite, khoa anh va AI. Chua khoi dong server.'; return }
        if (Test-Path -LiteralPath $env:CAMPUSCHECK_LOCAL_STOP_FILE) { throw 'Da huy khoi dong.' }
        $logs = Join-Path $localDirectory $runId
        New-Item -ItemType Directory -Path $logs -Force | Out-Null
        $backend = Start-RegisteredLocalProcess $state 'backend' $python @('-B', '-m', 'scripts.local_backend') $projectRoot $logs
        Wait-CampusEndpoint "http://127.0.0.1:$BackendPort/api/health" $backend $TimeoutSeconds
        $ui = Start-RegisteredLocalProcess $state 'frontend' $node @('node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', "$FrontendPort", '--strictPort') $frontend $logs
        Wait-CampusEndpoint "http://127.0.0.1:$FrontendPort/api/health" $ui $TimeoutSeconds
        Write-Host "CampusCheck local: http://localhost:$FrontendPort"
        Write-Host 'Ctrl+C hoac chay stop-campuscheck-local.ps1 trong cua so khac de dung.'
        while (Test-Path -LiteralPath $localStatePath) {
            if (Test-Path -LiteralPath $env:CAMPUSCHECK_LOCAL_STOP_FILE) { break }
            foreach ($record in $state.processes) {
                $owned = Get-OwnedLocalProcess $record
                if ($owned) { $owned.Dispose(); continue }
                if (-not (Test-Path -LiteralPath $env:CAMPUSCHECK_LOCAL_STOP_FILE)) { throw "Tien trinh $($record.role) da dung; kiem tra log local." }
            }
            Start-Sleep -Milliseconds 500
        }
    } finally {
        try { Stop-OwnedLocalProcesses -RunId $runId }
        finally {
            foreach ($name in $previous.Keys) { [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process') }
            $launchLock.Dispose()
        }
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    try { Start-CampusCheckLocal -BackendPort $BackendPort -FrontendPort $FrontendPort -TimeoutSeconds $StartupTimeoutSeconds -CheckOnly:$CheckOnly }
    catch { [Console]::Error.WriteLine('CampusCheck: ' + $_.Exception.Message); exit 1 }
}
