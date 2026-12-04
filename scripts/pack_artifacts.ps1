<#
.SYNOPSIS
    把 MATLAB 产物打包成可上传到 GitHub Release 的 zip（不放进 git 历史）。

.DESCRIPTION
    音频总共约 2.4 GB，绝不能进 git 仓库（100 MB 单文件上限 + 每次 clone 都要下载）。
    正确做法：打成若干 zip，作为 **Release 资产** 上传，组员用 fetch_artifacts.ps1 下载。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\pack_artifacts.ps1
    powershell -ExecutionPolicy Bypass -File .\scripts\pack_artifacts.ps1 -SkipAnonymized
#>
[CmdletBinding()]
param(
    [string]$DataRoot = "D:\datasets",
    [string]$OutDir   = "",
    [switch]$SkipAnonymized,
    [switch]$SkipCorpora
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if (-not $OutDir) { $OutDir = Join-Path $RepoRoot "dist\speaker-anon-data-v1" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$tar = Get-Command tar.exe -ErrorAction SilentlyContinue
if (-not $tar) { throw "需要 tar.exe（Windows 10 1803+ 自带）" }

# 每项：zip 名、源目录、包内前缀
$items = @()
if (-not $SkipCorpora) {
    $items += @{ name = "corpora-librispeech"; src = "librispeech-wav"; prefix = "corpora/librispeech-wav" }
    $items += @{ name = "corpora-vctk";        src = "vctk-wav";        prefix = "corpora/vctk-wav" }
}
if (-not $SkipAnonymized) {
    foreach ($cfg in @("libri-matlab-pv", "libri-matlab-pvlock", "libri-matlab-wsola",
                       "vctk-matlab-pv", "vctk-matlab-pvlock", "vctk-matlab-wsola")) {
        $items += @{ name = $cfg; src = $cfg; prefix = "anonymized/$cfg" }
    }
}

$manifest = @()
foreach ($it in $items) {
    $srcPath = Join-Path $DataRoot $it.src
    if (-not (Test-Path $srcPath)) { Write-Host "  [skip] 找不到 $srcPath" -ForegroundColor DarkGray; continue }

    $zip = Join-Path $OutDir "$($it.name).zip"
    if (Test-Path $zip) { Remove-Item $zip -Force }
    Write-Host "打包 $($it.src) -> $($it.name).zip" -ForegroundColor Cyan

    # bsdtar 的 -s 用来改写包内路径前缀，保持 corpora/ 与 anonymized/ 的布局
    & $tar -a -c -f $zip -s "|^$($it.src)|$($it.prefix)|" -C $DataRoot $it.src
    if ($LASTEXITCODE -ne 0) { throw "tar 失败：$($it.src)" }

    $sizeMB = [math]::Round((Get-Item $zip).Length / 1MB, 1)
    Write-Host ("  {0}  {1} MB" -f (Split-Path $zip -Leaf), $sizeMB) -ForegroundColor Green
    $manifest += [pscustomobject]@{ file = (Split-Path $zip -Leaf); size_mb = $sizeMB }
}

# 校验和
$sumFile = Join-Path $OutDir "checksums.sha256"
$lines = Get-ChildItem $OutDir -Filter *.zip | Sort-Object Name | ForEach-Object {
    $h = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower()
    "$h  $($_.Name)"
}
$lines | Set-Content -Path $sumFile -Encoding ASCII
Write-Host "`n校验和 -> $sumFile" -ForegroundColor Cyan

# 清单（组员能据此核对）
$totalMB = [math]::Round((Get-ChildItem $OutDir -Filter *.zip | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "`n共 $($manifest.Count) 个 zip，合计 $totalMB MB" -ForegroundColor Green
Get-ChildItem $OutDir | Select-Object Name, @{n='MB';e={[math]::Round($_.Length/1MB,1)}} | Format-Table -AutoSize

Write-Host @"

下一步：在 GitHub 上建一个 Release（tag 建议 v1.0-data），把这些 zip 和 checksums.sha256 传上去。
不要 git add 这些 zip —— 2.4 GB 会撑死仓库。上传后把 Release 链接填进 docs/handoff_kaldi.md。
"@ -ForegroundColor Yellow
