$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path -Parent $PSScriptRoot) 'Local.Common.ps1')
$localDirectory = Join-Path ([IO.Path]::GetTempPath()) ('campuscheck-process-test-' + [Guid]::NewGuid().ToString('N'))
$localStatePath = Join-Path $localDirectory 'state.json'
New-Item -ItemType Directory -Path $localDirectory | Out-Null
$child = $null
try {
    $current = Get-Process -Id $PID
    $wrong = [pscustomobject]@{ pid = $PID; startedUtcTicks = '0'; executable = $current.Path }
    if (Get-OwnedLocalProcess $wrong) { throw 'A reused PID was accepted.' }
    $wrong.startedUtcTicks = $current.StartTime.ToUniversalTime().Ticks.ToString()
    $wrong.executable = 'C:\unrelated.exe'
    if (Get-OwnedLocalProcess $wrong) { throw 'An unrelated executable was accepted.' }
    $state = [pscustomobject]@{ runId = 'test'; processes = @() }
    Save-LocalState $state
    $node = (Get-Command node.exe).Source
    $child = Start-RegisteredLocalProcess $state 'frontend' $node @('-e', '"setInterval(()=>{},1000)"') $projectRoot $localDirectory
    if (-not (Get-OwnedLocalProcess $state.processes[0])) { throw 'Owned process was not registered.' }
    Stop-OwnedLocalProcesses -RunId 'different-run'
    $child.Refresh()
    if ($child.HasExited) { throw 'A different run was stopped.' }
    Stop-OwnedLocalProcesses -RunId 'test'
    $child.Refresh()
    if (-not $child.HasExited -or (Test-Path -LiteralPath $localStatePath)) { throw 'Owned process was not cleaned up.' }
    $blocked = $false
    try { Start-RegisteredLocalProcess $state 'frontend' $node @('--version') $projectRoot $localDirectory } catch { $blocked = $true }
    if (-not $blocked) { throw 'Cancelled startup was resumed.' }
    $state = [pscustomobject]@{ runId = 'python-test'; processes = @() }
    Save-LocalState $state
    $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
    $child = Start-RegisteredLocalProcess $state 'frontend' $python @('-B', '-c', '"import time; time.sleep(0.1)"') $projectRoot $localDirectory
    if ([string]::IsNullOrWhiteSpace($state.processes[0].executable) -or $state.processes[0].executable -ne $python) { throw 'Python executable identity was not recorded.' }
    $null = $child.WaitForExit(5000)
    Stop-OwnedLocalProcesses -RunId 'python-test'
    $originalSave = (Get-Command Save-LocalState).ScriptBlock
    $state = [pscustomobject]@{ runId = 'cancel-during-registration'; processes = @() }
    Save-LocalState $state
    function Save-LocalState {
        param($State)
        & $originalSave $State
        if ($State.processes.Count) { [IO.File]::WriteAllText((Join-Path $localDirectory ($State.runId + '.stop')), 'stop') }
    }
    $cancelled = $false
    try { Start-RegisteredLocalProcess $state 'frontend' $node @('-e', '"setInterval(()=>{},1000)"') $projectRoot $localDirectory } catch { $cancelled = $true }
    if (-not $cancelled) { throw 'Cancellation during registration was ignored.' }
    $remaining = Get-OwnedLocalProcess $state.processes[0]
    if ($remaining -and -not $remaining.WaitForExit(5000)) { throw 'A cancelled child was orphaned.' }
    Stop-OwnedLocalProcesses -RunId $state.runId
    Write-Output 'PASS: PID identity, executable identity, run ownership, process cleanup and cancelled startup.'
} finally {
    if ($child -and -not $child.HasExited) { $child.Kill() }
    # The generated absolute directory is confined to the system temporary directory.
    $resolved = [IO.Path]::GetFullPath($localDirectory)
    if (-not $resolved.StartsWith([IO.Path]::GetFullPath([IO.Path]::GetTempPath()), [StringComparison]::OrdinalIgnoreCase)) { throw 'Unsafe temporary directory.' }
    Remove-Item -LiteralPath $resolved -Recurse -Force
}
