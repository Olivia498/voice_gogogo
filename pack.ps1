<#
.SYNOPSIS
    把项目打包成 zip，方便发给别人。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\pack.ps1
    # -> ..\dist\speaker-anon-code.zip   （约 50 KB，只含代码和文档）

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\pack.ps1 -WithModels
    # -> ..\dist\speaker-anon-full.zip   （约 230 MB，连模型一起，对方免下载）

.NOTES
    .venv / outputs / __pycache__ 永远不打包。
#>
[CmdletBinding()]
param(
    [switch]$WithModels,
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $OutDir) { $OutDir = Join-Path (Split-Path -Parent $Root) "dist" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$name = if ($WithModels) { "speaker-anon-full" } else { "speaker-anon-code" }
$zip = Join-Path $OutDir "$name.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }

$excludeDirs = @(".venv", "outputs", "__pycache__", "dist")
if (-not $WithModels) { $excludeDirs += "models" }

$stage = Join-Path $env:TEMP "$name-stage"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null

$copied = 0
Get-ChildItem $Root -Recurse -File | ForEach-Object {
    $rel = $_.FullName.Substring($Root.Length).TrimStart("\")
    $parts = $rel -split "\\"
    if ($parts[0] -in $excludeDirs) { return }
    if ($_.Extension -in ".pyc", ".pyo") { return }
    $target = Join-Path $stage $rel
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
    Copy-Item $_.FullName $target -Force
    $copied++
}

Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip -CompressionLevel Optimal
Remove-Item $stage -Recurse -Force

$mb = (Get-Item $zip).Length / 1MB
"打包完成：{0} 个文件，{1:N1} MB" -f $copied, $mb
"  -> $zip"
""
"对方解包后执行："
"  powershell -ExecutionPolicy Bypass -File .\setup.ps1" + $(if ($WithModels) { " -SkipModels" } else { "" })
