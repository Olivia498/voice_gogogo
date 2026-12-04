<#
.SYNOPSIS
    启用 WSL2 并导入 Ubuntu 22.04（不需要应用商店）。

.DESCRIPTION
    两个阶段：
      enable  —— 需要管理员。启用「适用于 Linux 的 Windows 子系统」和「虚拟机平台」，
                 设置 WSL 默认版本为 2。执行完必须重启。
      install —— 重启后执行（不需要管理员）。把已下载的 Ubuntu AppxBundle 解出 rootfs，
                 用 wsl --import 导入到 D:\wsl\Ubuntu-22.04。
      status  —— 查看当前状态。

.EXAMPLE
    # 管理员 PowerShell 里：
    powershell -ExecutionPolicy Bypass -File .\scripts\wsl_setup.ps1 -Phase enable
    # 重启后：
    powershell -ExecutionPolicy Bypass -File .\scripts\wsl_setup.ps1 -Phase install
#>
[CmdletBinding()]
param(
    [ValidateSet("enable", "install", "status")]
    [string]$Phase = "status",
    [string]$Bundle = "D:\wsl\ubuntu-22.04-rootfs.tar.gz",
    [string]$DistroDir = "D:\wsl\Ubuntu-22.04",
    [string]$DistroName = "Ubuntu-22.04"
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$LogDir = Join-Path $Root "outputs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir "wsl_setup.log"

Start-Transcript -Path $Log -Append -Force | Out-Null

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

try {
    Write-Host "== WSL 安装助手 · 阶段 $Phase ===" -ForegroundColor Cyan
    Write-Host "管理员权限: $(Test-Admin)"

    switch ($Phase) {

        "status" {
            wsl --status 2>&1
            wsl --list --verbose 2>&1
            Write-Host "`nAppxBundle: $(Test-Path $Bundle)"
            Write-Host "已导入发行版: $(Test-Path $DistroDir)"
        }

        "enable" {
            if (-not (Test-Admin)) {
                throw "此阶段需要管理员权限：请右键 PowerShell → 以管理员身份运行，再执行本脚本 -Phase enable"
            }

            Write-Host "`n== 1/3 启用 适用于 Linux 的 Windows 子系统 ==" -ForegroundColor Yellow
            dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart

            Write-Host "`n== 2/3 启用 虚拟机平台 ==" -ForegroundColor Yellow
            dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart

            Write-Host "`n== 3/3 设置 WSL 默认版本为 2 ==" -ForegroundColor Yellow
            wsl --set-default-version 2 2>&1

            Write-Host "`n[完成] 功能已启用，**必须重启**才能生效。" -ForegroundColor Green
            Write-Host "重启后执行：" -ForegroundColor Green
            Write-Host "    powershell -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Phase install"
        }

        "install" {
            # 用官方 rootfs 直接导入（不走应用商店、不需要 appx）
            $rootfs = $Bundle
            if (-not (Test-Path $rootfs)) {
                throw "找不到 rootfs：$rootfs`n请先下载：`n  curl.exe -L -o D:\wsl\ubuntu-22.04-rootfs.tar.gz https://mirrors.tuna.tsinghua.edu.cn/ubuntu-cloud-images/wsl/jammy/current/ubuntu-jammy-wsl-amd64-ubuntu22.04lts.rootfs.tar.gz"
            }

            Write-Host ("`n== 1/3 检查 rootfs == {0:N0} MB" -f ((Get-Item $rootfs).Length / 1MB)) -ForegroundColor Yellow

            Write-Host "`n== 2/3 导入发行版到 $DistroDir ==" -ForegroundColor Yellow
            New-Item -ItemType Directory -Force -Path $DistroDir | Out-Null
            wsl --import $DistroName $DistroDir $rootfs --version 2 2>&1
            if ($LASTEXITCODE -ne 0) {
                throw "wsl --import 失败（exit $LASTEXITCODE）。如果提示功能未启用，说明还没重启。"
            }

            Write-Host "`n== 3/3 验证 ==" -ForegroundColor Yellow
            wsl --list --verbose 2>&1
            wsl -d $DistroName -- bash -lc "cat /etc/os-release | head -2; nproc; free -h | head -2" 2>&1

            Write-Host "`n[完成] Ubuntu 已可用：wsl -d $DistroName" -ForegroundColor Green
        }
    }
}
catch {
    Write-Host "`n[失败] $($_.Exception.Message)" -ForegroundColor Red
}
finally {
    Stop-Transcript | Out-Null
}
