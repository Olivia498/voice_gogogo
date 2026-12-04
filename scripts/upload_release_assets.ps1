<#
.SYNOPSIS
    用 GitHub API 把 dist 里的 zip 传到 Release（比网页上传稳定，支持重试/跳过已传）。

.DESCRIPTION
    网页上传 480 MB 的包经常失败（"Something went really wrong"），但 API 上传稳定，
    而且可以只补传缺失的文件。

    凭证从 git 的 credential manager 里取（就是 push 时用的那个），不需要手动填 token。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\upload_release_assets.ps1 -Tag v1.0-data
    powershell -ExecutionPolicy Bypass -File .\scripts\upload_release_assets.ps1 -Tag v1.0-data -DryRun
#>
[CmdletBinding()]
param(
    [string]$Tag     = "v1.0-data",
    [string]$Owner   = "Olivia498",
    [string]$Repo    = "voice_gogogo",
    [string]$DistDir = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$RepoRoot = if ($PSScriptRoot) { Split-Path -Parent $PSScriptRoot } else { (Get-Location).Path }
if (-not $DistDir) { $DistDir = Join-Path $RepoRoot "dist\speaker-anon-data-v1" }
if (-not (Test-Path $DistDir)) { throw "找不到 $DistDir" }

# ---- token（从 git credential manager 取，和 push 用的是同一份）----
$credInput = "protocol=https`nhost=github.com`n`n"
$cred = $credInput | git credential fill 2>&1
$token = ($cred | Where-Object { $_ -match '^password=' }) -replace '^password=', ''
if (-not $token) { throw "取不到 GitHub 凭证，先 git push 一次让它记下来" }

$h = @{ Authorization = "token $token"; "User-Agent" = "speaker-anon"; Accept = "application/vnd.github+json" }

# ---- 找/建 release ----
$rels = Invoke-RestMethod -Uri "https://api.github.com/repos/$Owner/$Repo/releases" -Headers $h
$rel = $rels | Where-Object { $_.tag_name -eq $Tag } | Select-Object -First 1
if (-not $rel) {
    Write-Host "创建 draft release $Tag" -ForegroundColor Cyan
    $body = @{ tag_name = $Tag; name = "MATLAB 匿名音频 + 原始语料"; draft = $true;
               body = "MATLAB TSM Toolbox 生成的匿名语音（PV / PV+相位锁定 / WSOLA）与原始语料。" } | ConvertTo-Json
    $rel = Invoke-RestMethod -Method Post -Uri "https://api.github.com/repos/$Owner/$Repo/releases" `
        -Headers $h -Body $body -ContentType "application/json"
}
$relId = $rel.id
Write-Host "Release id=$relId  draft=$($rel.draft)  已有资产 $($rel.assets.Count) 个" -ForegroundColor Cyan

# ---- 逐个上传 ----
$files = Get-ChildItem $DistDir -File | Where-Object { $_.Extension -in ".zip", ".sha256" } | Sort-Object Length
$existing = @{}
foreach ($a in $rel.assets) { $existing[$a.name] = $a.size }

foreach ($f in $files) {
    if ($existing.ContainsKey($f.Name) -and $existing[$f.Name] -eq $f.Length) {
        Write-Host "  [skip] 已存在 $($f.Name)" -ForegroundColor DarkGray
        continue
    }
    $mb = [math]::Round($f.Length / 1MB, 1)
    Write-Host ("上传 {0}  ({1} MB) ..." -f $f.Name, $mb) -ForegroundColor Cyan
    if ($DryRun) { continue }

    $ok = $false
    for ($i = 1; $i -le 3 -and -not $ok; $i++) {
        $t0 = Get-Date
        $resp = & curl.exe -sS -X POST `
            -H "Authorization: token $token" `
            -H "Content-Type: application/octet-stream" `
            --data-binary "@$($f.FullName)" --max-time 3600 `
            "https://uploads.github.com/repos/$Owner/$Repo/releases/$relId/assets?name=$($f.Name)"
        $code = $resp | ConvertFrom-Json -ErrorAction SilentlyContinue
        $el = ((Get-Date) - $t0).TotalSeconds
        $speed = ($f.Length / 1MB) / [math]::Max($el, 0.1)

        # 以“资产大小是否等于本地文件”为准，比 HTTP 码更可靠
        Start-Sleep -Seconds 2
        $chk = (Invoke-RestMethod -Uri "https://api.github.com/repos/$Owner/$Repo/releases/$relId/assets" -Headers $h) |
               Where-Object { $_.name -eq $f.Name } | Select-Object -First 1
        if ($chk -and $chk.size -eq $f.Length) {
            Write-Host ("  OK  {0} 秒，{1:N2} MB/s" -f [math]::Round($el, 1), $speed) -ForegroundColor Green
            $ok = $true
        } else {
            Write-Host "  第 $i 次失败，重试..." -ForegroundColor Yellow
            # 失败时清掉半截资产，避免占名字
            $bad = (Invoke-RestMethod -Uri "https://api.github.com/repos/$Owner/$Repo/releases/$relId/assets" -Headers $h) |
                   Where-Object { $_.name -eq $f.Name } | Select-Object -First 1
            if ($bad) {
                Invoke-RestMethod -Method Delete `
                    -Uri "https://api.github.com/repos/$Owner/$Repo/releases/assets/$($bad.id)" -Headers $h | Out-Null
            }
        }
    }
    if (-not $ok) { throw "上传失败：$($f.Name)" }
}

$done = (Invoke-RestMethod -Uri "https://api.github.com/repos/$Owner/$Repo/releases/$relId/assets" -Headers $h)
Write-Host "`n完成：Release 现有 $($done.Count) 个资产，合计 $([math]::Round((($done | Measure-Object size -Sum).Sum)/1MB,1)) MB" -ForegroundColor Green
Write-Host "去网页点 Publish release 即可（现在还是 draft）。" -ForegroundColor Yellow
