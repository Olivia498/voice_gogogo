<#
.SYNOPSIS
    把 MATLAB 产物打包成可上传到 GitHub Release 的 zip（不放进 git 历史）。

.DESCRIPTION
    音频总共约 2.4 GB，绝不能进 git 仓库（100 MB 单文件上限 + 每次 clone 都要下载 2.4 GB）。
    正确做法：打成若干 zip，作为 **Release 资产** 上传，组员用 fetch_artifacts.ps1 下载。

    实现说明：Windows 自带的 bsdtar 不支持 -s 路径重写，所以用**硬链接**在暂存目录里
    拼出 corpora/ 与 anonymized/ 的布局，再打包。硬链接不占额外空间，秒级完成。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\pack_artifacts.ps1
    powershell -ExecutionPolicy Bypass -File .\scripts\pack_artifacts.ps1 -SkipAnonymized
#>
[CmdletBinding()]
param(
    [string]$DataRoot = "D:\datasets",
    [string]$OutDir   = "",
    [string]$StageDir = "D:\wsl\stage",
    [switch]$SkipAnonymized,
    [switch]$SkipCorpora,
    [string[]]$Configs = @()
)

$ErrorActionPreference = "Stop"
# -File 传数组参数时会变成单个逗号分隔字符串，这里拆开
$Configs = @($Configs | ForEach-Object { $_ -split "," } | Where-Object { $_ })
$RepoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if (-not $OutDir) { $OutDir = Join-Path $RepoRoot "dist\speaker-anon-data-v1" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

if (-not (Get-Command tar.exe -ErrorAction SilentlyContinue)) {
    throw "需要 tar.exe（Windows 10 1803+ 自带）"
}

$items = @()
if (-not $SkipCorpora) {
    $items += @{ name = "corpora-librispeech"; src = "librispeech-wav"; prefix = "corpora/librispeech-wav" }
    $items += @{ name = "corpora-vctk";        src = "vctk-wav";        prefix = "corpora/vctk-wav" }
}
if (-not $SkipAnonymized) {
    $all = @("libri-matlab-pv", "libri-matlab-pvlock", "libri-matlab-wsola",
             "vctk-matlab-pv", "vctk-matlab-pvlock", "vctk-matlab-wsola",
             "libri-psola", "vctk-psola")
    if ($Configs.Count -gt 0) { $all = $Configs }
    foreach ($cfg in $all) {
        $items += @{ name = $cfg; src = $cfg; prefix = "anonymized/$cfg" }
    }
}

$manifest = @()
foreach ($it in $items) {
    $srcPath = Join-Path $DataRoot $it.src
    if (-not (Test-Path $srcPath)) { Write-Host "  [skip] 找不到 $srcPath" -ForegroundColor DarkGray; continue }

    Write-Host "打包 $($it.src) -> $($it.name).zip" -ForegroundColor Cyan

    # 暂存：用硬链接拼出目标布局（不复制数据）
    if (Test-Path $StageDir) { Remove-Item $StageDir -Recurse -Force }
    $leaf = Split-Path $it.prefix -Leaf
    $stageLeaf = Join-Path $StageDir $leaf
    New-Item -ItemType Directory -Force -Path $stageLeaf | Out-Null
    $n = 0
    Get-ChildItem $srcPath -File | ForEach-Object {
        New-Item -ItemType HardLink -Path (Join-Path $stageLeaf $_.Name) -Target $_.FullName | Out-Null
        $n++
    }

    $zip = Join-Path $OutDir "$($it.name).zip"
    if (Test-Path $zip) { Remove-Item $zip -Force }
    & tar.exe -a -c -f $zip -C $StageDir $leaf
    if ($LASTEXITCODE -ne 0) { throw "tar 失败：$($it.src)" }

    $sizeMB = [math]::Round((Get-Item $zip).Length / 1MB, 1)
    Write-Host ("  {0} 个文件 -> {1}  {2} MB" -f $n, (Split-Path $zip -Leaf), $sizeMB) -ForegroundColor Green
    $manifest += [pscustomobject]@{ file = (Split-Path $zip -Leaf); files = $n; size_mb = $sizeMB }
}

if (Test-Path $StageDir) { Remove-Item $StageDir -Recurse -Force -ErrorAction SilentlyContinue }

# 校验和
$sumFile = Join-Path $OutDir "checksums.sha256"
Get-ChildItem $OutDir -Filter *.zip | Sort-Object Name | ForEach-Object {
    "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name
} | Set-Content -Path $sumFile -Encoding ASCII
Write-Host "`n校验和 -> $sumFile" -ForegroundColor Cyan

$total = [math]::Round((Get-ChildItem $OutDir -Filter *.zip | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "`n共 $($manifest.Count) 个 zip，合计 $total MB" -ForegroundColor Green
Get-ChildItem $OutDir | Select-Object Name, @{n='MB';e={[math]::Round($_.Length/1MB,1)}} | Format-Table -AutoSize

Write-Host @"

下一步：在 GitHub 上建 Release（建议 tag v1.0-data），把这些 zip 和 checksums.sha256 传上去。
不要 git add 这些 zip —— 2.4 GB 会撑死仓库。
上传后把 Release 链接填进 docs/handoff_kaldi.md 第 4 步。
"@ -ForegroundColor Yellow
