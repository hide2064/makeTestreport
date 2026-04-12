<#
.SYNOPSIS
    MT8821C 無線測定分析ツール — ネイティブ実行 起動スクリプト

.DESCRIPTION
    Ollama と uvicorn をネイティブプロセスとして起動する。
    事前に setup-native.ps1 の実行が必要。

.PARAMETER NoBrowser
    指定するとブラウザの自動起動をスキップ

.EXAMPLE
    .\scripts\start-native.ps1
    .\scripts\start-native.ps1 -NoBrowser
#>

param(
    [switch] $NoBrowser
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path $PSScriptRoot -Parent
Set-Location $ProjectRoot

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

function Write-Fail($msg) {
    Write-Host ""
    Write-Host "   [NG] $msg" -ForegroundColor Red
    Write-Host ""
    exit 1
}

function Test-PortInUse($port) {
    $conn = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    return ($null -ne $conn)
}

Write-Header "MT8821C 無線測定分析ツール — ネイティブ実行"

# 1. .venv 確認
Write-Step ".venv を確認"
if (-not (Test-Path ".venv\Scripts\uvicorn.exe")) {
    Write-Fail ".venv が見つかりません。先に .\scripts\setup-native.ps1 を実行してください。"
}
Write-OK ".venv 確認済み"

# 2. ollama コマンド確認
Write-Step "ollama コマンドを確認"
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Fail "ollama が見つかりません。https://ollama.com/download からインストールしてください。"
}
Write-OK "ollama 確認済み"

# 3. ポート 11434 (Ollama) の確認・起動
Write-Step "Ollama サービスを確認"
if (Test-PortInUse 11434) {
    Write-OK "ポート 11434 は使用中 — Ollama は起動済みとみなします"
} else {
    Write-Host "   Ollama を起動しています..." -ForegroundColor DarkGray
    Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Hidden
    $ollamaReady = $false
    for ($i = 1; $i -le 10; $i++) {
        Start-Sleep -Seconds 2
        if (Test-PortInUse 11434) { $ollamaReady = $true; break }
        Write-Host "   Ollama 待機中... ($i/10)" -ForegroundColor DarkGray
    }
    if ($ollamaReady) {
        Write-OK "Ollama 起動確認済み"
    } else {
        Write-Warn "Ollama の起動確認がタイムアウトしました（処理を続行します）"
    }
}

# 4. ポート 8000 (uvicorn) の確認
Write-Step "ポート 8000 を確認"
if (Test-PortInUse 8000) {
    Write-Fail "ポート 8000 が既に使用されています。stop-native.ps1 を実行してから再起動してください。"
}
Write-OK "ポート 8000 は空き"

# 5. uvicorn 起動
Write-Step "アプリサーバー (uvicorn) を起動"
$uvicornPath = Join-Path $ProjectRoot ".venv\Scripts\uvicorn.exe"
$proc = Start-Process -FilePath $uvicornPath `
    -ArgumentList "backend.api:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $ProjectRoot `
    -WindowStyle Hidden `
    -PassThru
Start-Sleep -Seconds 1
if ($proc.HasExited) {
    Write-Fail "uvicorn がすぐに終了しました (ExitCode: $($proc.ExitCode))。venv が正しくセットアップされているか確認してください。"
}
Write-OK "uvicorn 起動コマンド送信完了"

# 6. /api/health ポーリング（最大 15 回 × 2 秒）
Write-Step "アプリの起動を確認（最大 30 秒）"
$appReady = $false
for ($i = 1; $i -le 15; $i++) {
    Start-Sleep -Seconds 2
    try {
        $res = Invoke-WebRequest -Uri "http://localhost:8000/api/health" `
               -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        if ($res.StatusCode -eq 200) {
            $appReady = $true
            break
        }
    } catch {
        Write-Host "   待機中... ($i/15)" -ForegroundColor DarkGray
    }
}

if (-not $appReady) {
    Write-Warn "起動確認がタイムアウトしました。ブラウザでアクセスして確認してください。"
} else {
    Write-OK "アプリ起動確認済み"
}

# 7. ブラウザ起動
if (-not $NoBrowser -and $appReady) {
    Write-Step "ブラウザを起動"
    Start-Process "http://localhost:8000"
    Write-OK "ブラウザを開きました"
}

# 8. 完了メッセージ
Write-Host ""
Write-Host ("=" * 56) -ForegroundColor Green
Write-Host "  起動完了" -ForegroundColor Green
Write-Host ("=" * 56) -ForegroundColor Green
Write-Host "  Web UI  : http://localhost:8000" -ForegroundColor Green
Write-Host "  API Docs: http://localhost:8000/docs" -ForegroundColor Green
Write-Host "  Ollama  : http://localhost:11434" -ForegroundColor Green
Write-Host ("=" * 56) -ForegroundColor Green
Write-Host "  停止: .\scripts\stop-native.ps1" -ForegroundColor DarkGray
Write-Host ""
