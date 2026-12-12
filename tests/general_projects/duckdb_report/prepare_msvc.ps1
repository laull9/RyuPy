# 仅验证 VS 2022 的 x64 发布版，不能把构建机系统目录或 PATH 当作分发来源。
param([Parameter(Mandatory)][string]$Inputs, [switch]$IncludeMsvcp140_1)
$ErrorActionPreference = 'Stop'
if (!$env:VCINSTALLDIR -or !$env:VCToolsRedistDir) {
    throw '需要 VS 2022 开发者环境及可再分发的 x64 CRT'
}
$root = [IO.Path]::GetFullPath((Join-Path $env:VCINSTALLDIR 'Redist/MSVC'))
$redist = [IO.Path]::GetFullPath($env:VCToolsRedistDir)
$version = [IO.Path]::GetRelativePath($root, $redist).TrimEnd('\', '/')
if ($version -notmatch '^(14\.\d+\.\d+(\.\d+)?|v143)$') {
    throw "拒绝非 VS 2022 发布目录：$redist"
}
$private = New-Item -ItemType Directory -Path (Join-Path $Inputs 'vc-runtime')
# 默认仍保持 DuckDB 与 Matplotlib 的单 CRT 合同，只从同一个已验来源追加明确的第二项。
$names = @('msvcp140.dll')
if ($IncludeMsvcp140_1) { $names += 'msvcp140_1.dll' }
foreach ($name in $names) {
    $receipt = if ($name -eq 'msvcp140.dll') { 'source.json' } else { 'source-1.json' }
    $relative = "x64/Microsoft.VC143.CRT/$name"
    $source = Join-Path $redist $relative
    $dll = Join-Path $private.FullName $name
    Copy-Item -LiteralPath $source -Destination $dll
    # 检查实际即将冻结的副本，拒绝同名未签名文件。架构与普通/延迟导入由产品的 PE 审计复验。
    $signature = Get-AuthenticodeSignature -LiteralPath $dll
    $info = [Diagnostics.FileVersionInfo]::GetVersionInfo($dll)
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch '(^|, )O=Microsoft Corporation(,|$)' -or
        $info.OriginalFilename -ne $name -or $info.FileMajorPart -ne 14 -or $info.IsDebug) {
        throw "VC 运行库签名或版本不符：$source"
    }
    # 此门只验证临时私有产品；记录上游许可依据，不授予发布权。
    @{
        source = "VC/Redist/MSVC/$version/$relative"
        file_version = $info.FileVersion
        signer = $signature.SignerCertificate.Subject
        license = 'https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution#visual-c-runtime-files'
    } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $private.FullName $receipt) -Encoding utf8NoBOM
}
