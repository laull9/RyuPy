#Requires -Version 7.0
# 仅在专用临时树验证新根、权限继承、已有目录/文件与并发拒绝；不递归测试用户目录。
$ErrorActionPreference = 'Stop'
if (-not $IsWindows) { throw '测试需要 Windows NTFS。' }
$scriptPath = (Resolve-Path (Join-Path $PSScriptRoot '../../scripts/new_ntfs_aot_root.ps1')).ProviderPath
$root = [IO.Directory]::CreateTempSubdirectory('ryupy-ntfs-test-').FullName
function Check([bool]$ok, [string]$why) { if (-not $ok) { throw $why } }
function Dacl([string]$p) { (Get-Acl -LiteralPath $p).GetSecurityDescriptorSddlForm([Security.AccessControl.AccessControlSections]::Access) }
function Reject([string]$p) {
    $failed = $false
    try { $null = & $scriptPath $p } catch { $failed = $true }
    Check $failed "本应拒绝：$p"
}
try {
    # 增设仅供测试的可继承读规则，以便区分普通继承与重置 ACL。
    $acl = Get-Acl -LiteralPath $root
    $sid = [Security.Principal.SecurityIdentifier]::new('S-1-5-32-545')
    $rule = [Security.AccessControl.FileSystemAccessRule]::new($sid, 'ReadAndExecute', 'ContainerInherit, ObjectInherit', 'None', 'Allow')
    $acl.AddAccessRule($rule)
    Set-Acl -LiteralPath $root -AclObject $acl
    $before = Dacl $root
    $plain = [IO.Directory]::CreateDirectory((Join-Path $root 'plain')).FullName
    $plainAttr = [IO.File]::GetAttributes($plain)
    $plainAcl = Dacl $plain
    Reject $plain
    $sentinel = Join-Path $plain 'untouched.txt'
    [IO.File]::WriteAllText($sentinel,'must-not-change')
    $sentinelAcl = Dacl $sentinel
    Reject $plain
    Reject $sentinel
    Check ([IO.File]::GetAttributes($plain) -eq $plainAttr -and (Dacl $plain) -eq $plainAcl) '已有普通目录属性或 ACL 改变'
    Check ([IO.File]::ReadAllText($sentinel) -eq 'must-not-change' -and (Dacl $sentinel) -eq $sentinelAcl) '已有普通文件内容或 ACL 改变'
    # NTFS 不允许超长单一分量，不能发布，也不应遗留已标记的暂存目录。
    Reject (Join-Path $root ('z' * 260))
    Check ([IO.Directory]::GetDirectories($root, '.ryupy-ntfs-*').Length -eq 0) '发布失败遗留暂存目录'
    $target = Join-Path $root 'new space 中文'
    $actual = & $scriptPath $target
    Check ($actual -eq $target -and [IO.Directory]::Exists($target)) '目标路径错误'
    Check (([IO.File]::GetAttributes($target) -band [IO.FileAttributes]::Compressed) -ne 0) '压缩属性未设置'
    Check ((Dacl $root) -eq $before -and (Dacl $target) -eq (Dacl $plain)) 'ACL 继承或父 ACL 改变'
    Check ([IO.Directory]::GetFileSystemEntries($target).Length -eq 0) '目标目录不为空'
    Reject $target
    $file = Join-Path $target 'existing.txt'
    [IO.File]::WriteAllText($file,'sentinel')
    $old = [IO.File]::GetAttributes($file)
    Reject $target
    Reject $file
    Reject (Join-Path (Join-Path $root 'missing-parent') 'child')
    Check ([IO.File]::ReadAllText($file) -eq 'sentinel' -and [IO.File]::GetAttributes($file) -eq $old) '原文件被修改'
    # 实际启动两个进程；即使最初都看到不存在，也只能有一个成功。
    $race = Join-Path $root 'race'
    $workers = 1..2 | ForEach-Object {
        $si = [Diagnostics.ProcessStartInfo]::new((Get-Process -Id $PID).Path)
        $si.UseShellExecute = $false
        $si.RedirectStandardOutput = $true
        $si.RedirectStandardError = $true
        foreach ($item in @('-NoProfile','-NonInteractive','-File',$scriptPath,$race)) { $si.ArgumentList.Add($item) }
        [Diagnostics.Process]::Start($si)
    }
    $codes = foreach ($p in $workers) {
        $readOut = $p.StandardOutput.ReadToEndAsync(); $readErr = $p.StandardError.ReadToEndAsync()
        $p.WaitForExit()
        $null = $readOut.GetAwaiter().GetResult(); $null = $readErr.GetAwaiter().GetResult()
        $p.ExitCode; $p.Dispose()
    }
    Check (@($codes | Where-Object { $_ -eq 0 }).Count -eq 1) '并发创建未保持独占'
    Check ($codes.Count -eq 2 -and [IO.Directory]::Exists($race)) '并发结果错误'
    Check ([IO.Directory]::GetDirectories($root, '.ryupy-ntfs-*').Length -eq 0) '遗留本次暂存目录'
    Check ((Dacl $root) -eq $before) '测试期间父 ACL 改变'
    'NTFS_ROOT_GUARDS_OK'
} finally {
    [IO.Directory]::Delete($root, $true)
}
