"""Private storage ACLs: process identity, SYSTEM and local Administrators only."""
import json
import os
from pathlib import Path
import subprocess


WINDOWS_ACL = r'''
$ErrorActionPreference='Stop'
$inputData=[Console]::In.ReadToEnd() | ConvertFrom-Json
$owner=[Security.Principal.WindowsIdentity]::GetCurrent().User
$allowed=@($owner.Value,'S-1-5-18','S-1-5-32-544') | Select-Object -Unique
foreach($name in $inputData.paths) {
 $item=Get-Item -Force -LiteralPath $name
 if($item.Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Linked storage is not permitted.'}
 $acl=$item.GetAccessControl()
 if(-not $inputData.verify){
  $acl.SetAccessRuleProtection($true,$false)
  $acl.SetOwner($owner)
  foreach($rule in @($acl.Access)){$acl.RemoveAccessRuleSpecific($rule)}
  $inherit=[Security.AccessControl.InheritanceFlags]::None
  if($item.PSIsContainer){$inherit=[Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit'}
  foreach($sid in $allowed){
   $id=New-Object Security.Principal.SecurityIdentifier($sid)
   $rule=New-Object Security.AccessControl.FileSystemAccessRule($id,'FullControl',$inherit,'None','Allow')
   $acl.AddAccessRule($rule)
  }
  $item.SetAccessControl($acl)
  $acl=$item.GetAccessControl()
 }
 $seen=@()
 if($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -notin $allowed){throw 'Unexpected storage owner.'}
 foreach($rule in $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])){
  if($rule.AccessControlType -ne 'Allow' -or $rule.IdentityReference.Value -notin $allowed){throw 'Storage ACL verification failed.'}
  if(($rule.FileSystemRights -band [Security.AccessControl.FileSystemRights]::FullControl) -ne [Security.AccessControl.FileSystemRights]::FullControl){throw 'Required storage access is missing.'}
  $seen+=$rule.IdentityReference.Value
 }
 if(@($allowed | Where-Object {$_ -notin $seen}).Count){throw 'Owner/Admins/SYSTEM access is missing.'}
}
Write-Output 'Storage ACL verification passed.'
'''


def protect_paths(paths, *, verify=False):
    paths = [Path(p).absolute() for p in paths]
    if not paths:
        return
    if any(p.is_symlink() or not p.exists() for p in paths):
        raise RuntimeError("Storage paths must exist and must not be links.")
    if os.name == "nt":
        result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', WINDOWS_ACL],
                                input=json.dumps({'paths': [str(p) for p in paths], 'verify': verify}),
                                capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            raise RuntimeError("Could not enforce private storage ACLs; original file contents were not changed.")
    else:
        for path in paths:
            if not verify:
                os.chmod(path, 0o700 if path.is_dir() else 0o600)
            if path.stat().st_mode & 0o077:
                raise RuntimeError("Storage permissions are too broad.")


def protect_directory(path: Path):
    protect_paths([path])


def secure_storage(database: Path, *, env_path: Path | None = None):
    database.parent.mkdir(parents=True, exist_ok=True)
    photos = database.with_name(database.name + '.face-images')
    photos.mkdir(exist_ok=True)
    paths = [database.parent, photos]
    paths += [p for p in (database, Path(str(database)+'-wal'), Path(str(database)+'-shm'),
                         Path(str(database)+'-journal'), env_path) if p is not None and p.exists()]
    protect_paths(paths)
