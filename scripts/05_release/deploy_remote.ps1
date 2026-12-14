# 华为云 ECS 首次部署：本机执行
# 用法：
#   .\deploy_remote.ps1 -Ip 123.45.67.89
#   .\deploy_remote.ps1 -Ip 123.45.67.89 -User ubuntu
# 会提示输入服务器密码（scp / ssh 各一次）。
param(
    [Parameter(Mandatory = $true)][string]$Ip,
    [string]$User = "root",
    [string]$RemoteDir = "/root/speaker-anon",
    [string]$ProjectDir = (Resolve-Path "$PSScriptRoot\..\..").Path,
    [string]$ImageName = "speaker-anon",
    [int]$Port = 7860
)

$ErrorActionPreference = 'Stop'
$Host_ = "$User@$Ip"

Write-Host "`n=== 1/4 打包（排除 .git/.venv/outputs）===" -ForegroundColor Cyan
$stage = Join-Path $env:TEMP "sa-deploy"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
robocopy $ProjectDir $stage /E /XD .git .venv outputs __pycache__ /NFL /NDL /NJH /NJS | Out-Null
$sum = (Get-ChildItem $stage -Recurse -File | Measure-Object Length -Sum)
Write-Host ("  {0} MB / {1} 个文件" -f [math]::Round($sum.Sum/1MB,1), $sum.Count)

Write-Host "`n=== 2/4 上传到服务器（会要求输入密码）===" -ForegroundColor Cyan
ssh "${Host_}" "mkdir -p $RemoteDir"
scp -r "$stage\*" "${Host_}:$RemoteDir/"
Write-Host "  上传完成"

Write-Host "`n=== 3/4 服务器上：装 Docker → 构建 → 启动 ===" -ForegroundColor Cyan
$remote = @"
set -e
command -v docker >/dev/null 2>&1 || (apt-get update -qq && apt-get install -y -qq docker.io)
systemctl enable --now docker
cd $RemoteDir
docker build -t $ImageName . 2>&1 | tail -20
docker rm -f sa >/dev/null 2>&1 || true
docker run -d --restart unless-stopped -p ${Port}:$Port --name sa $ImageName
"@
ssh "${Host_}" $remote

Write-Host "`n=== 4/4 健康检查 ===" -ForegroundColor Cyan
Start-Sleep -Seconds 20
$code = ssh "${Host_}" "curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$Port || echo 000"
Write-Host ("  容器内自检 HTTP: {0}" -f $code)
if ($code -ne "200") {
    Write-Host "  首次启动还在加载模型，再等 30 秒：" -ForegroundColor Yellow
    Start-Sleep -Seconds 30
    $code = ssh "${Host_}" "curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$Port || echo 000"
    Write-Host ("  重试 HTTP: {0}" -f $code)
}

Write-Host "`n================ 验收清单 ================" -ForegroundColor Green
Write-Host "  [ ] 浏览器打开 http://${Ip}:$Port 能看到页面"
Write-Host "  [ ] 上传一段 wav → 出匿名音频 + 试听对比"
Write-Host "  [ ] 三联对比图（波形/频谱/F0）正常显示"
Write-Host "  [ ] 换算法（PV-TSM / TD-PSOLA / WSOLA）与移调档位都能跑"
Write-Host "  [ ] 服务器重启后容器自动起来（--restart unless-stopped）"
Write-Host "  [ ] 截图三张：首页 / 处理中 / 结果页"
Write-Host "  [ ] 把线上地址写进 readme 的「部署」章节"
Write-Host "=========================================`n"
