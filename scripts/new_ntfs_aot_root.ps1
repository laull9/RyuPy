#Requires -Version 7.0
# 仅创建新的本地 NTFS 压缩输出根。绝不递归压缩、接管或删除已有目录。
[CmdletBinding()]
param([Parameter(Mandatory, Position=0)][string]$Path)
$ErrorActionPreference = 'Stop'
if (-not $IsWindows) { throw '仅支持 Windows 本地 NTFS。' }
if ($Path -notmatch '^[a-zA-Z]:[\\/]') { throw '请指定完整的本地驱动器路径，如 D:\build\new-out。' }

$dest = [IO.DirectoryInfo]::new([IO.Path]::GetFullPath($Path))
$parent = $dest.Parent
if (-not $parent -or -not $parent.Exists) { throw '父目录必须已存在，目标不能为卷根。' }
for ($dir = $parent; $null -ne $dir; $dir = $dir.Parent) {
    if ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw '父路径不能经过重解析点。' }
}
$drive = [IO.DriveInfo]::new($dest.Root.FullName)
if ($drive.DriveType -ne [IO.DriveType]::Fixed -or $drive.DriveFormat -ne 'NTFS') { throw '需要本地固定 NTFS 卷。' }
if ([IO.File]::Exists($dest.FullName) -or [IO.Directory]::Exists($dest.FullName)) { throw '目标已存在；不会修改。' }

# CreateDirectoryW 的独占创建语义不同于可复用旧目录的 Directory.CreateDirectory。
# 保留内核返回的失败原因；不调用 shell 搜索路径，也不替换目标。
if (-not ('RyuPyNtfsRoot.Directory' -as [type])) {
    Add-Type -TypeDefinition @'
using System.Runtime.InteropServices;
namespace RyuPyNtfsRoot {
    public static class Directory {
        [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true, ExactSpelling=true)]
        public static extern bool CreateDirectoryW(string path, System.IntPtr securityAttributes);
    }
}
'@
}
$stage = [IO.Path]::Combine($parent.FullName, '.ryupy-ntfs-' + [Guid]::NewGuid().ToString('N'))
if (-not [RyuPyNtfsRoot.Directory]::CreateDirectoryW($stage, [IntPtr]::Zero)) {
    throw [ComponentModel.Win32Exception]::new([Runtime.InteropServices.Marshal]::GetLastWin32Error())
}
$published = $false
try {
    $tool = [IO.Path]::Combine([Environment]::SystemDirectory, 'compact.exe')
    $null = & $tool /C /Q $stage
    if ($LASTEXITCODE -ne 0) { throw "compact.exe 失败（$LASTEXITCODE）。" }
    $attrs = [IO.File]::GetAttributes($stage)
    if (-not ($attrs -band [IO.FileAttributes]::Compressed) -or ($attrs -band [IO.FileAttributes]::ReparsePoint)) {
        throw '未得到普通压缩目录。'
    }
    if ([IO.Directory]::GetFileSystemEntries($stage).Length -ne 0) { throw '新目录不再为空，拒绝发布。' }
    # 同一父目录内重命名。即使另一个进程抢先创建目标，也不覆盖或进入对方的目录。
    [IO.Directory]::Move($stage, $dest.FullName)
    $published = $true
    $dest.FullName
} finally {
    if (-not $published) {
        try { [IO.Directory]::Delete($stage, $false) }
        catch { Write-Warning "未能移除本次空暂存目录，已保留：$stage" }
    }
}
