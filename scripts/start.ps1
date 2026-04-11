<#
.SYNOPSIS
    MT8821C 無線測定分析ツール — 本番起動スクリプト

.DESCRIPTION
    Docker Compose で全サービスをビルド・起動し、
    Ollama モデルをプルしてブラウザを開く。

.PARAMETER Model
    Ollama でプルするモデル名（デフォルト: gemma4:e4b）

.PARAMETER NoBuild
    指定するとイメージの再ビルドをスキップ（高速再起動）

.PARAMETER NoBrowser
    指定するとブラウザの自動起動をスキップ

.PARAMETER Down
    指定すると全サービスを停止して終了

.EXAMPLE
    .\start.ps1                        # 通常起動（gemma4:e4b）
    .\start.ps1 -Model qwen3:8b        # qwen3 8B で起動（日本語高品質）
    .\start.ps1 -Model qwen3:14b       # qwen3 14B で起動（高精度）
    .\start.ps1 -Model qwen2.5:7b      # qwen2.5 7B で起動（軽量日本語）
    .\start.ps1 -NoBuild               # ビルドスキップで高速再起動
    .\start.ps1 -Down                  # サービス停止

.NOTES
    初回実行時は ExecutionPolicy の変更が必要な場合があります:
    Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
#>

param(
    [string] $Model      = "gemma4:e4b",
    [switch] $NoBuild,
    [switch] $NoBrowser,
    [switch] $Down
)

$ErrorActionPreference = "Stop"

# スクリプトが scripts/ 内に配置されているため、プロジェクトルート（親ディレクトリ）へ移動する。
# docker compose コマンドは docker-compose.yml のある場所（プロジェクトルート）で実行する必要がある。
$ProjectRoot = Split-Path $PSScriptRoot -Parent
Set-Location $ProjectRoot

# ── ヘルパー関数 ─────────────────────────────────────────────

function Write-Header($msg) {
    Write-Host ""
    Write-Host ("=" * 52) -ForegroundColor Cyan
    Write-Host "  $msg" -ForegroundColor Cyan
    Write-Host ("=" * 52) -ForegroundColor Cyan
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

# ── 停止処理 ─────────────────────────────────────────────────

if ($Down) {
    Write-Header "MT8821C 分析ツール — 停止"
    Write-Step "全サービスを停止中..."
    docker compose down
    Write-OK "停止しました"
    exit 0
}

# ── 起動処理 ─────────────────────────────────────────────────

Write-Header "MT8821C 無線測定分析ツール — 起動"

# 1. Docker 確認
Write-Step "Docker 環境を確認"

# PATH にない場合でも Docker Desktop の既定インストール先を探す
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    $candidates = @(
        "$env:ProgramFiles\Docker\Docker\resources\bin\docker.exe",
        "$env:ProgramFiles\Docker\Docker\resources\docker.exe",
        "$env:LocalAppData\Docker\wsl\distro\usr\bin\docker",
        "$env:LocalAppData\Programs\Docker\Docker\resources\bin\docker.exe"
    )
    $found = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($found) {
        $dockerDir = Split-Path $found
        Write-Warn "PATH に docker が見つかりません。既定パスを使用: $dockerDir"
        $env:PATH = "$dockerDir;$env:PATH"
    } else {
        Write-Fail "Docker が見つかりません。Docker Desktop をインストールしてください。"
    }
}

$dockerInfo = docker info 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "   [NG] Docker が起動していません。" -ForegroundColor Red
    Write-Host "        Docker Desktop を起動してから再実行してください。" -ForegroundColor Red
    Write-Host ""
    Write-Host "        Docker Desktop を自動起動しますか？ (Y/N)" -ForegroundColor Yellow -NoNewline
    $ans = Read-Host " "
    if ($ans -match "^[Yy]") {
        $ddPath = "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
        if (Test-Path $ddPath) {
            Start-Process $ddPath
            Write-Host "   Docker Desktop を起動しました。30秒待機します..." -ForegroundColor DarkGray
            Start-Sleep -Seconds 30
            $dockerInfo = docker info 2>&1
            if ($LASTEXITCODE -ne 0) {
                Write-Fail "Docker の起動確認に失敗しました。Docker Desktop が完全に起動してから再実行してください。"
            }
        } else {
            Write-Fail "Docker Desktop の実行ファイルが見つかりません。手動で起動してください。"
        }
    } else {
        exit 1
    }
}
$composeVersion = docker compose version 2>&1
Write-OK "Docker 確認済み"
Write-Host "   $composeVersion" -ForegroundColor DarkGray

# 2. イメージビルド & サービス起動
Write-Step "コンテナをビルド & 起動"
if ($NoBuild) {
    Write-Warn "ビルドをスキップします (-NoBuild)"
    docker compose up -d
} else {
    Write-Host "   ビルド中... (初回は数分かかります)" -ForegroundColor DarkGray
    docker compose up -d --build
}
if ($LASTEXITCODE -ne 0) { Write-Fail "docker compose up に失敗しました" }
Write-OK "コンテナ起動コマンド完了"

# 3. Ollama ヘルスチェック（サービス起動待ち）
Write-Step "Ollama サービスの起動を待機"
$ollamaReady = $false
for ($i = 1; $i -le 30; $i++) {
    Start-Sleep -Seconds 5
    $status = docker compose ps --format json ollama 2>$null | ConvertFrom-Json 2>$null
    if ($status.Health -eq "healthy" -or $status.Status -match "healthy") {
        $ollamaReady = $true
        break
    }
    Write-Host "   待機中... ($i/30)" -ForegroundColor DarkGray
}
if (-not $ollamaReady) {
    Write-Warn "Ollama のヘルスチェックがタイムアウトしました（起動継続）"
} else {
    Write-OK "Ollama 起動確認済み"
}

# 4. Ollama モデルプル
Write-Step "Ollama モデルをプル: $Model"
Write-Host "   ※ 初回は数 GB のダウンロードが発生します..." -ForegroundColor Yellow
docker compose exec ollama ollama pull $Model
if ($LASTEXITCODE -ne 0) {
    Write-Warn "モデルのプルに失敗しました（Ollama に接続できない可能性）"
    Write-Warn "手動でプルする場合: docker compose exec ollama ollama pull $Model"
} else {
    Write-OK "モデル '$Model' の準備完了"
}

# 5. アプリ API ヘルスチェック
Write-Step "アプリの起動を確認"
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
    Write-Warn "アプリの起動確認がタイムアウトしました"
    Write-Warn "ログを確認: docker compose logs app"
} else {
    Write-OK "アプリ起動確認済み"
}

# 6. ブラウザ起動
if (-not $NoBrowser -and $appReady) {
    Write-Step "ブラウザを起動"
    Start-Process "http://localhost:8000"
    Write-OK "ブラウザを開きました"
}

# 7. 完了メッセージ
Write-Host ""
Write-Host ("=" * 52) -ForegroundColor Green
Write-Host "  起動完了" -ForegroundColor Green
Write-Host ("=" * 52) -ForegroundColor Green
Write-Host "  Web UI  : http://localhost:8000" -ForegroundColor Green
Write-Host "  API Docs: http://localhost:8000/docs" -ForegroundColor Green
Write-Host "  Ollama  : http://localhost:11434" -ForegroundColor Green
Write-Host ("=" * 52) -ForegroundColor Green
Write-Host "  停止: scripts\start.ps1 -Down" -ForegroundColor DarkGray
Write-Host "  ログ: docker compose logs -f" -ForegroundColor DarkGray
Write-Host ""
