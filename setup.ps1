<#
.SYNOPSIS
    speaker-anon 一键安装脚本（Windows / PowerShell 5.1+）。

.DESCRIPTION
    在**任意路径**下都能跑：所有目录都相对脚本自身位置计算。
    步骤：找 Python 3.12 → 装 uv → 建 .venv → 按 requirements.lock 装依赖
    → 下载模型 → 跑自检。

.EXAMPLE
    # 正常安装（首次约 5~10 分钟，取决于网速）
    powershell -ExecutionPolicy Bypass -File .\setup.ps1

.EXAMPLE
    # 只看会执行哪些命令，不实际安装
    powershell -ExecutionPolicy Bypass -File .\setup.ps1 -DryRun

.EXAMPLE
    # 不下载模型（已有 models/ 目录，或暂时不需要评测）
    powershell -ExecutionPolicy Bypass -File .\setup.ps1 -SkipModels
#>
[CmdletBinding()]
param(
    [string]$Mirror = "https://pypi.tuna.tsinghua.edu.cn/simple",
    [string]$PythonVersion = "3.12",
    [switch]$SkipModels,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$env:PIP_DISABLE_PIP_VERSION_CHECK = "1"
$env:HF_ENDPOINT = "https://hf-mirror.com"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"

$Root    = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvDir = Join-Path $Root ".venv"
$VenvPy  = Join-Path $VenvDir "Scripts\python.exe"

function Write-Step([string]$msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-Info([string]$msg) { Write-Host "    $msg" -ForegroundColor DarkGray }

function Invoke-Cmd {
    param([string]$Exe, [string[]]$ArgList, [string]$What)
    Write-Info ("{0} {1}" -f $Exe, ($ArgList -join " "))
    if ($DryRun) { return }
    & $Exe @ArgList
    if ($LASTEXITCODE -ne 0) { throw "$What 失败（exit $LASTEXITCODE）" }
}

# ---------------------------------------------------------------- 1. Python
Write-Step "检查 Python $PythonVersion"
$pyExe  = $null
$pyArgs = @()

if (Get-Command py -ErrorAction SilentlyContinue) {
    & py "-$PythonVersion" -c "import sys" 2>$null
    if ($LASTEXITCODE -eq 0) { $pyExe = "py"; $pyArgs = @("-$PythonVersion") }
}
if (-not $pyExe -and (Get-Command python -ErrorAction SilentlyContinue)) {
    $v = & python -c "import sys;print('{}.{}'.format(sys.version_info[0], sys.version_info[1]))" 2>$null
    if ($v -eq $PythonVersion) { $pyExe = "python"; $pyArgs = @() }
}
if (-not $pyExe) {
    Write-Host "找不到 Python $PythonVersion。" -ForegroundColor Red
    Write-Host "装一个再回来跑：  winget install Python.Python.3.12" -ForegroundColor Yellow
    Write-Host "（不要用 3.13/3.14：librosa 依赖的 numba、torch 的 wheel 还没跟上）" -ForegroundColor Yellow
    exit 1
}
Write-Info ("使用：{0} {1}" -f $pyExe, ($pyArgs -join " "))

# ---------------------------------------------------------------- 2. uv
Write-Step "检查 uv"
& $pyExe @pyArgs -m uv --version 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Invoke-Cmd $pyExe ($pyArgs + @("-m", "pip", "install", "-i", $Mirror, "uv")) "安装 uv"
} else {
    Write-Info "uv 已就绪"
}

# ---------------------------------------------------------------- 3. venv
Write-Step "创建虚拟环境 .venv"
if (Test-Path $VenvPy) {
    Write-Info "已存在，跳过（想重建就先删掉 .venv 目录）"
} else {
    Invoke-Cmd $pyExe ($pyArgs + @("-m", "uv", "venv", $VenvDir, "--python", $PythonVersion)) "创建 venv"
}

# ---------------------------------------------------------------- 4. deps
Write-Step "安装依赖"
$lock = Join-Path $Root "requirements.lock"
$req  = if (Test-Path $lock) { $lock } else { Join-Path $Root "requirements.txt" }
Write-Info "清单：$req"
Invoke-Cmd $pyExe ($pyArgs + @("-m", "uv", "pip", "install", "--python", $VenvPy,
    "--index-url", $Mirror, "-r", $req)) "安装依赖"

# ---------------------------------------------------------------- 5. models
if ($SkipModels) {
    Write-Step "跳过模型下载（-SkipModels）"
} else {
    Write-Step "下载模型权重（约 230 MB，走 hf-mirror，慢的话放宽心）"
    Invoke-Cmd $VenvPy @((Join-Path $Root "scripts/01_data/fetch_models.py")) "下载模型"
}

# ---------------------------------------------------------------- 6. verify
Write-Step "环境自检"
if (-not $DryRun) {
    & $VenvPy (Join-Path $Root "scripts/06_env/check_env.py")
    if ($LASTEXITCODE -ne 0) { throw "自检未通过，见上面的输出" }
}

Write-Host "`n完成。启动方式：" -ForegroundColor Green
Write-Host '  & "' -NoNewline; Write-Host "$VenvPy" -NoNewline -ForegroundColor Green
Write-Host '" ' -NoNewline; Write-Host (Join-Path $Root "scripts/06_env/check_env.py") -ForegroundColor Green
