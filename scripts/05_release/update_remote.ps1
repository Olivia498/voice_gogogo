# 华为云 ECS 增量更新：本机执行（改完代码后同步 + 重启容器，约 10 秒）
# 用法：
#   .\update_remote.ps1 -Ip 123.45.67.89
#   .\update_remote.ps1 -Ip 123.45.67.89 -Rebuild     # 改了 requirements.txt 时用
param(
    [Parameter(Mandatory = $true)][string]$Ip,
    [string]$User = "root",
    [string]$RemoteDir = "/root/speaker-anon",
    [string]$ProjectDir = (Resolve-Path "$PSScriptRoot\..\..").Path,
    [string]$ImageName = "speaker-anon",
    [int]$Port = 7860,
    [switch]$Rebuild
)

$ErrorActionPreference = 'Stop'
$Host_ = "$User@$Ip"

Write-Host "`n=== 同步代码（不含 models，避免每次传 236 MB）===" -ForegroundColor Cyan
foreach ($item in @("app.py", "src", "scripts")) {
    $src = Join-Path $ProjectDir $item
    if (Test-Path $src) {
        scp -r $src "${Host_}:$RemoteDir/"
        Write-Host "  ↑ $item"
    }
}

if ($Rebuild) {
    Write-Host "`n=== 重建镜像（改过依赖才需要，3-10 分钟）===" -ForegroundColor Cyan
    ssh "${Host_}" "cd $RemoteDir && docker build -t $ImageName . 2>&1 | tail -10 && docker rm -f sa >/dev/null 2>&1; docker run -d --restart unless-stopped -p ${Port}:$Port --name sa $ImageName"
} else {
    Write-Host "`n=== 重启容器（3 秒生效）===" -ForegroundColor Cyan
    ssh "${Host_}" "docker restart sa"
}

Write-Host "`n=== 健康检查 ===" -ForegroundColor Cyan
Start-Sleep -Seconds 15
$code = ssh "${Host_}" "curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$Port || echo 000"
Write-Host ("  HTTP {0} （200 = 正常）" -f $code)
if ($code -ne "200") { Write-Host "  仍未就绪，模型加载约需 20-40 秒，稍后刷新页面" -ForegroundColor Yellow }
Write-Host ("`n线上地址：http://{0}:{1}`n" -f $Ip, $Port) -ForegroundColor Green
