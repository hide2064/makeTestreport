<#
.SYNOPSIS
    MT8821C 無線測定分析ツール — ネイティブ実行 停止スクリプト

.DESCRIPTION
    uvicorn と ollama プロセスを終了する。

.EXAMPLE
    .\scripts\stop-native.ps1
#>

$ErrorActionPreference = "Stop"

function Write-Header($msg) {
    Write-Host ""
    Write-Host ("=" * 56) -ForegroundColor Cyan
    Write-Host "  $msg" -ForegroundColor Cyan
    Write-Host ("=" * 56) -ForegroundColor Cyan
}

function Write-Step($msg) {
    Write-Host ""
    Write-Host ">> $msg" -ForegroundColor Cyan
}

function Write-OK($msg) {
    Write-Host "   [OK] $msg" -ForegroundColor Green
}

function Write-Warn($msg) {
    Write-Host "   [!!] $msg" -ForegroundColor Yellow
}

Write-Header "MT8821C 無線測定分析ツール — ネイティブ実行 停止"

# 1. uvicorn 停止
Write-Step "uvicorn プロセスを停止"
$uvicorn = Get-Process -Name "uvicorn" -ErrorAction SilentlyContinue
if ($uvicorn) {
    $uvicorn | Stop-Process -Force
    $uvicorn | Wait-Process -Timeout 10 -ErrorAction SilentlyContinue
    Write-OK "uvicorn を停止しました"
} else {
    Write-Warn "uvicorn プロセスが見つかりません（既に停止済み）"
}

# 2. ollama 停止
Write-Step "ollama プロセスを停止"
$ollama = Get-Process -Name "ollama" -ErrorAction SilentlyContinue
if ($ollama) {
    $ollama | Stop-Process -Force
    $ollama | Wait-Process -Timeout 10 -ErrorAction SilentlyContinue
    Write-OK "ollama を停止しました"
} else {
    Write-Warn "ollama プロセスが見つかりません（既に停止済み）"
}

# 3. 完了
Write-Host ""
Write-Host ("=" * 56) -ForegroundColor Green
Write-Host "  停止完了" -ForegroundColor Green
Write-Host ("=" * 56) -ForegroundColor Green
Write-Host ""
