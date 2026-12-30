param(
    [ValidateSet('Prepare', 'CopyVariables', 'CopyPassword', 'ClearClipboard')]
    [string]$Mode = 'Prepare'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# Dedicated new deployment only. Never reads/writes backend/.env or SQLite.
$projectRoot = Split-Path -Parent $PSScriptRoot
$privateDir = Join-Path $projectRoot '.local-backups\railway-new-98cdb3fa'
$privateFile = Join-Path $privateDir 'credentials.dpapi'
$entropy = [Text.Encoding]::UTF8.GetBytes('Attendix/Railway/98cdb3fa-091f-419e-98fb-6e0e180f8207/v1')
Add-Type -AssemblyName System.Security

function Read-PrivateRecord {
    if (-not [IO.File]::Exists($privateFile)) { throw 'Run Prepare first.' }
    $protected = [IO.File]::ReadAllBytes($privateFile)
    $plain = [Security.Cryptography.ProtectedData]::Unprotect(
        $protected, $entropy, [Security.Cryptography.DataProtectionScope]::CurrentUser)
    try {
        $record = [Text.Encoding]::UTF8.GetString($plain) | ConvertFrom-Json
        if ($record.project_id -ne '98cdb3fa-091f-419e-98fb-6e0e180f8207' -or
            $record.FACE_DATA_KEY -cnotmatch '^[0-9a-f]{64}$' -or
            $record.ADMIN_PASSWORD_HASH -cnotmatch '^scrypt:[0-9a-f]{32}:[0-9a-f]{64}$') {
            throw 'Invalid protected deployment record.'
        }
        return $record
    } finally { [Array]::Clear($plain, 0, $plain.Length) }
}

try {
    switch ($Mode) {
        'Prepare' {
            if ([IO.File]::Exists($privateFile)) {
                $null = Read-PrivateRecord
                Write-Host 'Existing new-deployment credentials preserved; no regeneration.'
                break
            }
            $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
            if (-not [IO.File]::Exists($python)) { throw 'Project Python environment missing.' }
            $generator = @'
import json, secrets
from hashlib import scrypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
password = secrets.token_urlsafe(24)
key = secrets.token_hex(32)
salt = secrets.token_hex(16)
digest = scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**17, r=8, p=1, maxmem=160*1024*1024, dklen=32)
assert scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**17, r=8, p=1, maxmem=160*1024*1024, dklen=32) == digest
cipher = AESGCM(bytes.fromhex(key)); nonce = secrets.token_bytes(12)
test = b'new-deployment-synthetic-check'; aad = b'Attendix/setup'
assert cipher.decrypt(nonce, cipher.encrypt(nonce, test, aad), aad) == test
print(json.dumps({'project_id': '98cdb3fa-091f-419e-98fb-6e0e180f8207', 'ADMIN_USERNAME': 'admin', 'ADMIN_PASSWORD': password, 'ADMIN_PASSWORD_HASH': f'scrypt:{salt}:{digest.hex()}', 'FACE_DATA_KEY': key}))
'@
            # stdout is captured in memory, never sent to console/log or process arguments.
            $privateJson = & $python -B -c $generator
            if ($LASTEXITCODE -ne 0 -or -not $privateJson) { throw 'Credential generation failed.' }
            $plain = [Text.Encoding]::UTF8.GetBytes($privateJson)
            try {
                $protected = [Security.Cryptography.ProtectedData]::Protect(
                    $plain, $entropy, [Security.Cryptography.DataProtectionScope]::CurrentUser)
            } finally { [Array]::Clear($plain, 0, $plain.Length); $privateJson = $null }
            $null = New-Item -ItemType Directory -Path $privateDir -Force
            $acl = Get-Acl -LiteralPath $privateDir
            $acl.SetAccessRuleProtection($true, $false)
            $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
            $rule = [Security.AccessControl.FileSystemAccessRule]::new(
                $sid, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
            $acl.SetAccessRule($rule)
            Set-Acl -LiteralPath $privateDir -AclObject $acl
            $stream = [IO.File]::Open($privateFile, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
            try { $stream.Write($protected, 0, $protected.Length) } finally { $stream.Dispose() }
            $null = Read-PrivateRecord
            Write-Host 'PASS: new credentials generated, AES-GCM checked, DPAPI round-trip verified.'
            Write-Host 'Stored encrypted for this Windows user; no local application data changed.'
        }
        'CopyVariables' {
            $record = Read-PrivateRecord
            # Complete bundle preserves the eight public settings in the prepared service.
            $bundle = @"
DATABASE_PATH=/data/attendance.sqlite3
ADMIN_COOKIE_SECURE=1
AI_CPU_THREADS=1
OMP_NUM_THREADS=1
OPENBLAS_NUM_THREADS=1
ATTENDANCE_UTC_OFFSET_MINUTES=420
REMOTE_VISION_ENABLED=true
RAILWAY_DOCKERFILE_PATH=Dockerfile
ADMIN_USERNAME=$($record.ADMIN_USERNAME)
ADMIN_PASSWORD_HASH=$($record.ADMIN_PASSWORD_HASH)
FACE_DATA_KEY=$($record.FACE_DATA_KEY)
"@
            Set-Clipboard -Value $bundle
            $bundle = $null
            Write-Host 'Complete variable bundle copied privately. Paste only into this new Railway service.'
        }
        'CopyPassword' {
            $record = Read-PrivateRecord
            Set-Clipboard -Value $record.ADMIN_PASSWORD
            Write-Host 'Admin password copied privately. Username: admin. Paste only into Attendix login.'
        }
        'ClearClipboard' {
            Set-Clipboard -Value ''
            Write-Host 'Clipboard cleared.'
        }
    }
} catch {
    # Never include exception contents, decrypted records, or subprocess output.
    Write-Error 'Private setup failed. Existing keys and application data were preserved.'
    exit 1
}
