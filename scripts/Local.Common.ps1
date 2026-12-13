$projectRoot = Split-Path -Parent $PSScriptRoot
$localDirectory = Join-Path $projectRoot '.campuscheck-local'
$localStatePath = Join-Path $localDirectory 'state.json'

function Assert-LocalPortFree {
    param([int]$Port)
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $Port)
    try { $listener.Start() }
    catch { throw "Port $Port is already in use. Stop the existing CampusCheck process and retry." }
    finally { $listener.Stop() }
}

function Read-CampusLog {
    param([string]$Path)
    try {
        $file = [IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
        $reader = [IO.StreamReader]::new($file)
        try { return $reader.ReadToEnd() }
        finally { $reader.Dispose() }
    } catch [IO.IOException] { return '' }
}

function Start-CampusProcess {
    param([string]$Executable, [string[]]$Arguments, [string]$Directory, [string]$Name, [string]$LogDirectory)
    Start-Process -FilePath $Executable -ArgumentList $Arguments -WorkingDirectory $Directory `
        -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $LogDirectory "$Name.stdout.log") `
        -RedirectStandardError (Join-Path $LogDirectory "$Name.stderr.log")
}

function Wait-CampusEndpoint {
    param([string]$Url, [Diagnostics.Process]$Process, [int]$TimeoutSeconds)
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    do {
        $Process.Refresh()
        if ($Process.HasExited) { throw 'A CampusCheck process exited during startup. Check its local log.' }
        try {
            $response = Invoke-RestMethod -Uri $Url -TimeoutSec 2
            if ($response.status -eq 'ok' -and $response.database -eq 'ok') { return }
        } catch {
            # Retry while the local process is starting.
        }
        Start-Sleep -Milliseconds 300
    } while ([DateTime]::UtcNow -lt $deadline)
    throw 'Timed out waiting for CampusCheck. All processes started by this script will be stopped.'
}


function Get-OwnedLocalProcess {
    param($Record)
    $owned = Get-Process -Id ([int]$Record.pid) -ErrorAction SilentlyContinue
    if (-not $owned) { return $null }
    try {
        # Both identity checks are required, because Windows can reuse a PID.
        if ($owned.StartTime.ToUniversalTime().Ticks.ToString() -ne [string]$Record.startedUtcTicks) { return $null }
        if (-not [string]::Equals($owned.Path, [string]$Record.executable, [StringComparison]::OrdinalIgnoreCase)) { return $null }
        return $owned
    } catch { return $null }
}

function Save-LocalState {
    param($State)
    $temporary = Join-Path $localDirectory ([Guid]::NewGuid().ToString('N') + '.state.tmp')
    [IO.File]::WriteAllText($temporary, ($State | ConvertTo-Json -Depth 5), [Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $temporary -Destination $localStatePath -Force
}

function Read-LocalState {
    if (-not (Test-Path -LiteralPath $localStatePath)) { return $null }
    try { return (Get-Content -LiteralPath $localStatePath -Raw | ConvertFrom-Json) }
    catch { throw 'The local process registry is invalid. Check running processes manually before retrying.' }
}

function Stop-OwnedLocalProcesses {
    param([string]$RunId = '')
    if (-not (Test-Path -LiteralPath $localDirectory)) { return }
    try { $stopLock = [IO.File]::Open((Join-Path $localDirectory 'stop.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None) }
    catch [IO.IOException] { return } # Another stop invocation is already draining this run.
    try {
        $state = Read-LocalState
        if (-not $state -or ($RunId -and $state.runId -ne $RunId)) { return }
        [IO.File]::WriteAllText((Join-Path $localDirectory ($state.runId + '.stop')), 'stop')
        # Include processes registered just before cancellation; late registrations
        # check the same marker after saving and terminate themselves.
        $latest = Read-LocalState
        if ($latest -and $latest.runId -eq $state.runId) { $state = $latest }
        # Stop the disposable Vite server and let the API drain requests before exiting.
        foreach ($role in @('frontend', 'backend')) {
            foreach ($record in @($state.processes | Where-Object { $_.role -eq $role })) {
                $owned = Get-OwnedLocalProcess $record
                if (-not $owned) { continue }
                # The API observes the marker and drains requests; Vite stores no application data.
                if ($role -eq 'backend' -and $owned.WaitForExit(65000)) { $owned.Dispose(); continue }
                # Open the handle before killing, so a reused PID cannot target another process.
                $null = $owned.Handle
                if ($role -eq 'backend') { Write-Warning 'A managed server did not exit gracefully; terminating only that verified process.' }
                $owned.Kill()
                if (-not $owned.WaitForExit(5000)) { throw 'An owned process did not stop. Retry the stop script.' }
                $owned.Dispose()
            }
        }
        $remaining = Read-LocalState
        if ($remaining -and $remaining.runId -eq $state.runId) { Remove-Item -LiteralPath $localStatePath -Force }
    } finally { $stopLock.Dispose() }
}

function Start-RegisteredLocalProcess {
    param($State, [string]$Role, [string]$Executable, [string[]]$Arguments, [string]$Directory, [string]$LogDirectory)
    $current = Read-LocalState
    if (-not $current -or $current.runId -ne $State.runId -or (Test-Path -LiteralPath (Join-Path $localDirectory ($State.runId + '.stop')))) {
        throw 'Startup was cancelled by the stop script.'
    }
    $child = Start-CampusProcess $Executable $Arguments $Directory $Role $LogDirectory
    try {
        if (Test-Path -LiteralPath (Join-Path $localDirectory ($State.runId + '.stop'))) { throw 'Startup was cancelled by the stop script.' }
        $record = [pscustomobject]@{ role = $Role; pid = $child.Id;
            startedUtcTicks = $child.StartTime.ToUniversalTime().Ticks.ToString(); executable = [IO.Path]::GetFullPath($Executable) }
        $State.processes = @($State.processes) + @($record)
        Save-LocalState $State
        if (Test-Path -LiteralPath (Join-Path $localDirectory ($State.runId + '.stop'))) { throw 'Startup was cancelled by the stop script.' }
        return $child
    } catch {
        if (-not $child.HasExited) { $child.Kill() }
        throw
    }
}

