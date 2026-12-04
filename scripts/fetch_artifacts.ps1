<#
.SYNOPSIS
    下载并解包 Release 里的数据资产（原始语料 + MATLAB 匿名音频）。

.DESCRIPTION
    仓库里只有代码和小体积的 manifest，音频在 GitHub Release 上。
    本脚本下载 → 校验 sha256 → 解包到 -DataRoot。

.EXAMPLE
    # 从 Release 下载（把 URL 换成实际 Release 页面）
    powershell -ExecutionPolicy Bypass -File .\scripts\fetch_artifacts.ps1 `
        -BaseUrl https://github.com/Olivia498/voice_gogogo/releases/download/v1.0-data

.EXAMPLE
    # 或者从同学给的本地目录拷
    powershell -ExecutionPolicy Bypass -File .\scripts\fetch_artifacts.ps1 -BaseUrl D:\传输\speaker-anon-data
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BaseUrl,
    [string]$DataRoot = "D:\datasets",
    [string[]]$Only = @()
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $DataRoot | Out-Null

function Get-Thing([string]$name) {
    $local = Join-Path $DataRoot "_dl\$name"
    New-Item -ItemType Directory -Force -Path (Split-Path $local -Parent) | Out-Null

    if (Test-Path $BaseUrl) {                     # 本地目录
        Copy-Item (Join-Path $BaseUrl $name) $local -Force
    } else {                                       # HTTP
        $url = "$($BaseUrl.TrimEnd('/'))/$name"
        Write-Host "下载 $url" -ForegroundColor Cyan
        Invoke-WebRequest -Uri $url -OutFile $local -UseBasicParsing
    }
    $local
}

# 1) 校验和
$sumPath = Get-Thing "checksums.sha256"
$sums = @{}
Get-Content $sumPath | ForEach-Object {
    if ($_ -match '^([0-9a-f]{64})\s+(.+)$') { $sums[$matches[2].Trim()] = $matches[1] }
}
Write-Host "校验和清单：$($sums.Count) 项" -ForegroundColor Green

# 2) 逐包下载并校验
$names = $sums.Keys | Where-Object {
    $key = $_
    $Only.Count -eq 0 -or [bool]($Only | Where-Object { $key -like "*$_*" })
} | Sort-Object
foreach ($n in $names) {
    $zip = Get-Thing $n
    $actual = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
    if ($actual -ne $sums[$n]) {
        throw "校验失败：$n`n  期望 $($sums[$n])`n  实际 $actual"
    }
    Write-Host "  校验通过 $n" -ForegroundColor Green

    # 包内顶层目录就是语料/配置名（vctk-wav、libri-matlab-pv …），
    # 按包名落到 corpora\ 或 anonymized\ 下，得到 manifests 里约定的相对路径
    $dest = if ($n -like "corpora-*") { Join-Path $DataRoot "corpora" } else { Join-Path $DataRoot "anonymized" }
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    Write-Host "  解包到 $dest" -ForegroundColor DarkGray
    & tar.exe -x -f $zip -C $dest
    if ($LASTEXITCODE -ne 0) { throw "解包失败：$n" }
}

Remove-Item (Join-Path $DataRoot "_dl") -Recurse -Force -ErrorAction SilentlyContinue

Write-Host @"

完成。目录结构应当是：
  $DataRoot\corpora\librispeech-wav\*.wav + index.csv
  $DataRoot\corpora\vctk-wav\*.wav + index.csv
  $DataRoot\anonymized\libri-matlab-pv\*.wav
  ...

配合仓库里的 manifests\*.csv（相对路径）即可直接使用。
"@ -ForegroundColor Green
