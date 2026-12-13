Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts\Local.Common.ps1')
try { Stop-OwnedLocalProcesses; Write-Host 'Da dung cac tien trinh local do script tao. Du lieu va cau hinh duoc giu nguyen.' }
catch { [Console]::Error.WriteLine('CampusCheck: ' + $_.Exception.Message); exit 1 }
