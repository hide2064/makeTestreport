<#
.SYNOPSIS
    MT8821C 無線測定分析ツール — デバッグ起動スクリプト

.DESCRIPTION
    ソースコードをボリュームマウントしてホットリロード付きで起動する。
    ファイル変更時に Backend (uvicorn --reload) / Frontend (Vite HMR) が自動反映される。

    アクセス先:
      Web UI   : http://localhost:5173  (Vite dev server)
      API      : http://localhost:8000  (FastAPI --reload)
      API Docs : http://localhost:8000/docs
      Ollama   : http://localhost:11434

.PARAMETER Model
    Ollama でプルするモデル名（デフォルト: gemma4）

.PARAMETER Service
    起動するサービスを絞り込む（デフォルト: all）
    指定可能値: all | backend | frontend | ollama

.PARAMETER Down
    指定すると開発サービスをすべて停止

.PARAMETER Logs
    指定すると起動後にログを表示（Ctrl+C で終了）

.PARAMETER Rebuild
    指定するとキャッシュを無効にしてイメージを再ビルド

.EXAMPLE
    .\debug.ps1                          # 全サービスをデバッグ起動
    .\debug.ps1 -Service backend         # バックエンドのみ再起動
    .\debug.ps1 -Model qwen3             # モデルを変更して起動
    .\debug.ps1 -Logs                    # 起動後にログをフォロー
    .\debug.ps1 -Down                    # 全サービス停止

.NOTES
    初回実行時は ExecutionPolicy の変更が必要な場合があります:
    Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
#>

param(
    [string] $Model   = "gemma4",
    [ValidateSet("all", "backend", "frontend", "ollama")]
    [string] $Service = "all",
    [switch] $Down,
    [switch] $Logs,
    [switch] $Rebuild
)

$ErrorActionPreference = "Stop"

# スクリプトが scripts/ 内に配置されているため、プロジェクトルート（親ディレクトリ）へ移動する。
# docker compose コマンドは docker-compose.dev.yml のある場所（プロジェクトルート）で実行する必要がある。
$ProjectRoot = Split-Path $PSScriptRoot -Parent
Set-Location $ProjectRoot

$ComposeFile = "docker-compose.dev.yml"

# ── ヘルパー関数 ─────────────────────────────────────────────

function Write-Header($msg) {
    Write-Host ""
    Write-Host ("=" * 54) -ForegroundColor Yellow
    Write-Host "  $msg" -ForegroundColor Yellow
    Write-Host ("=" * 54) -ForegroundColor Yellow
}

function Write-Step($msg) {
    Write-Host ""
    Write-Host ">> $msg" -ForegroundColor Yellow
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

function Write-Info($msg) {
    Write-Host "   $msg" -ForegroundColor DarkGray
}

# ── 停止処理 ─────────────────────────────────────────────────

if ($Down) {
    Write-Header "MT8821C 分析ツール — 開発サービス停止"
    Write-Step "全サービスを停止中..."
    docker compose -f $ComposeFile down
    Write-OK "停止しました"
    exit 0
}

# ── デバッグ起動 ──────────────────────────────────────────────

Write-Header "MT8821C 無線測定分析ツール — デバッグモード"
Write-Info "Backend  : http://localhost:8000  (uvicorn --reload)"
Write-Info "Frontend : http://localhost:5173  (Vite HMR)"
Write-Info "API Docs : http://localhost:8000/docs"
Write-Info "Ollama   : http://localhost:11434"

# 1. Docker 確認
Write-Step "Docker 環境を確認"
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Fail "Docker が見つかりません。Docker Desktop をインストールしてください。"
}
$dockerInfo = docker info 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Fail "Docker が起動していません。Docker Desktop を起動後に再実行してください。"
}
Write-OK "Docker 確認済み"

# 2. Ollama を先行起動（モデルのプルに時間がかかるため）
Write-Step "Ollama を先行起動"
docker compose -f $ComposeFile up -d ollama
if ($LASTEXITCODE -ne 0) { Write-Fail "Ollama の起動に失敗しました" }

# Ollama の起動を待機
Write-Host "   Ollama の起動を待機中..." -ForegroundColor DarkGray
for ($i = 1; $i -le 15; $i++) {
    Start-Sleep -Seconds 2
    try {
        $null = Invoke-WebRequest -Uri "http://localhost:11434/" -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
        Write-OK "Ollama 起動確認済み"
        break
    } catch {
        Write-Host "   待機中... ($i/15)" -ForegroundColor DarkGray
        if ($i -eq 15) { Write-Warn "Ollama の起動確認がタイムアウトしました（継続）" }
    }
}

# 3. Ollama モデルプル
Write-Step "Ollama モデルをプル: $Model"
Write-Host "   ※ 初回はダウンロードが発生します..." -ForegroundColor Yellow
docker compose -f $ComposeFile exec ollama ollama pull $Model
if ($LASTEXITCODE -ne 0) {
    Write-Warn "モデルのプルに失敗しました"
    Write-Warn "手動でプル: docker compose -f $ComposeFile exec ollama ollama pull $Model"
} else {
    Write-OK "モデル '$Model' の準備完了"
}

# 4. 開発サービス起動
Write-Step "開発サービスを起動（ホットリロード有効）"

$buildFlag   = if ($Rebuild) { "--no-cache" } else { "" }
$rebuildFlag = "--build"

switch ($Service) {
    "backend" {
        Write-Info "Backend のみ再起動..."
        docker compose -f $ComposeFile up -d $rebuildFlag backend
    }
    "frontend" {
        Write-Info "Frontend のみ再起動..."
        docker compose -f $ComposeFile up -d $rebuildFlag frontend
    }
    "ollama" {
        Write-Info "Ollama は起動済みです"
    }
    default {
        # backend + frontend を起動（ollama はすでに起動中）
        docker compose -f $ComposeFile up -d $rebuildFlag backend frontend
    }
}

if ($LASTEXITCODE -ne 0) { Write-Fail "サービスの起動に失敗しました" }

# 5. Backend ヘルスチェック
Write-Step "Backend API の起動を確認"
$backendReady = $false
for ($i = 1; $i -le 20; $i++) {
    Start-Sleep -Seconds 2
    try {
        $res = Invoke-WebRequest -Uri "http://localhost:8000/api/health" `
               -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        if ($res.StatusCode -eq 200) {
            $backendReady = $true
            break
        }
    } catch {
        Write-Host "   待機中... ($i/20)" -ForegroundColor DarkGray
    }
}
if ($backendReady) {
    Write-OK "Backend API 起動確認済み"
} else {
    Write-Warn "Backend の起動確認がタイムアウトしました"
    Write-Warn "ログ確認: docker compose -f $ComposeFile logs backend"
}

# 6. 完了メッセージ
Write-Host ""
Write-Host ("=" * 54) -ForegroundColor Green
Write-Host "  デバッグモード起動完了" -ForegroundColor Green
Write-Host ("=" * 54) -ForegroundColor Green
Write-Host "  Frontend : http://localhost:5173" -ForegroundColor Green
Write-Host "  Backend  : http://localhost:8000" -ForegroundColor Green
Write-Host "  API Docs : http://localhost:8000/docs" -ForegroundColor Green
Write-Host ("=" * 54) -ForegroundColor Green
Write-Host "  停止: scripts\debug.ps1 -Down" -ForegroundColor DarkGray

# 7. ログフォロー（-Logs 指定時）
if ($Logs) {
    Write-Host ""
    Write-Host "-- ログを表示中（Ctrl+C で終了）--" -ForegroundColor DarkGray
    Write-Host ""
    docker compose -f $ComposeFile logs -f --tail=50
}

Write-Host ""
