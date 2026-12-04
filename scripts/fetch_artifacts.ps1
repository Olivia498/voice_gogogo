<#
.SYNOPSIS
    下载并解包 Release 里的数据资产（原始语料 + MATLAB 匿名音频）。

.DESCRIPTION
    仓库里的音频放在 GitHub Release 上（2.2 GB，不进 git）。

    **仓库是私有的**，所以下载需要认证：
      - 默认从 git credential manager 取（git clone/push 时已经存下）；
      - 私有仓库的 Release 资产必须走 API 端点
        （/repos/{owner}/{repo}/releases/assets/{id} + Accept: application/octet-stream），
        直接拼 /releases/download/... 会返回 404。

.EXAMPLE
    # 从 Release 下载（自动用 git 里保存的凭证）
    powershell -ExecutionPolicy Bypass -File .\scripts\fetch_artifacts.ps1 `
        -BaseUrl https://github.com/Olivia498/voice_gogogo/releases/tag/v1.0-data

.EXAMPLE
    # 也可以从同学给的本地目录拷
    powershell -ExecutionPolicy Bypass -File .\scripts\fetch_artifacts.ps1 -BaseUrl D:\传输\speaker-anon-data
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BaseUrl,
    [string]$DataRoot = "D:\datasets",
    [string[]]$Only = @(),
    [string]$Token = ""
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $DataRoot | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DataRoot "_dl") | Out-Null

# ---------- 解析来源 ----------
$isGitHub = $BaseUrl -match 'github\.com/([^/]+)/([^/]+)/releases/(?:download|tag)/([^/]+)'
$mode = if ($isGitHub) { "github" } elseif (Test-Path $BaseUrl) { "local" } else { "http" }

if ($mode -eq "github") {
    $owner = $matches[1]; $repo = $matches[2]; $tagName = $matches[3]
    if (-not $Token) {
        try {
            $cred = ("protocol=https`nhost=github.com`n`n" | git credential fill 2>&1)
            $Token = ($cred | Where-Object { $_ -match '^password=' }) -replace '^password=', ''
        } catch { }
    }
    if (-not $Token) {
        throw "仓库是私有的，需要 GitHub 凭证。先 git clone/push 一次让 credential manager 记住，或用 -Token 传入。"
    }
    $apiHeaders = @{ Authorization = "token $Token"; "User-Agent" = "speaker-anon" }
    Write-Host "通过 API 下载 Release（$owner/$repo @ $tagName）" -ForegroundColor DarkGray
    $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/$owner/$repo/releases/tags/$tagName" -Headers $apiHeaders
    $assets = @{}
    foreach ($a in $rel.assets) { $assets[$a.name] = $a.id }
}

function Save-Asset([string]$name) {
    $local = Join-Path $DataRoot "_dl\$name"
    switch ($mode) {
        "local" {
            Copy-Item (Join-Path $BaseUrl $name) $local -Force
        }
        "http" {
            $url = "$($BaseUrl.TrimEnd('/'))/$name"
            & curl.exe -fsSL --retry 5 --retry-all-errors -o $local $url
            if ($LASTEXITCODE -ne 0) { throw "下载失败：$name" }
        }
        "github" {
            if (-not $assets.ContainsKey($name)) { throw "Release 里没有这个资产：$name" }
            $id = $assets[$name]
            # 关键：Accept: application/octet-stream 才会返回内容而不是 JSON
            & curl.exe -fsSL --retry 6 --retry-all-errors --retry-delay 3 --speed-limit 2048 --speed-time 30 --max-time 3600 -o $local `
                -H "Authorization: token $Token" `
                -H "Accept: application/octet-stream" `
                -H "User-Agent: speaker-anon" `
                "https://api.github.com/repos/$owner/$repo/releases/assets/$id"
            if ($LASTEXITCODE -ne 0) { throw "下载失败：$name" }
        }
    }
    $local
}

# ---------- 1) 校验和 ----------
$sumPath = Save-Asset "checksums.sha256"
$sums = @{}
Get-Content $sumPath | ForEach-Object {
    if ($_ -match '^([0-9a-f]{64})\s+(.+)$') { $sums[$matches[2].Trim()] = $matches[1] }
}
Write-Host "校验和清单：$($sums.Count) 项" -ForegroundColor Green

# ---------- 2) 逐包下载、校验、解包 ----------
$names = $sums.Keys | Where-Object {
    $key = $_
    $Only.Count -eq 0 -or [bool]($Only | Where-Object { $key -like $_ })
} | Sort-Object

if ($names.Count -eq 0) { throw "没有匹配的资产（-Only 过滤结果为空）" }

foreach ($n in $names) {
    $zip = Save-Asset $n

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
    Remove-Item $zip -Force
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
