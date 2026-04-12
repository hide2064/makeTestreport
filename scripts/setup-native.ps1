<#
.SYNOPSIS
    MT8821C 無線測定分析ツール — ネイティブ実行 初回セットアップ

.DESCRIPTION
    Python venv 作成・依存パッケージインストール・フロントエンドビルドを行う。
    初回のみ実行すること。

.EXAMPLE
    .\scripts\setup-native.ps1
#>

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

function Write-Fail($msg) {
    Write-Host ""
    Write-Host "   [NG] $msg" -ForegroundColor Red
    Write-Host ""
    exit 1
}

Write-Header "MT8821C 無線測定分析ツール — ネイティブ実行 初回セットアップ"

# 1. Python 3.11+ 確認
Write-Step "Python バージョンを確認"
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Fail "Python が見つかりません。https://www.python.org/downloads/ からインストールしてください。"
}
$pyVersion = python --version 2>&1
if ($pyVersion -notmatch "Python 3\.(1[1-9]|[2-9]\d)") {
    Write-Fail "Python 3.11 以上が必要です（現在: $pyVersion）。"
}
Write-OK $pyVersion

# 2. Node.js 18+ 確認
Write-Step "Node.js バージョンを確認"
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Fail "Node.js が見つかりません。https://nodejs.org/ からインストールしてください。"
}
$nodeVersion = node --version 2>&1
if ($nodeVersion -notmatch "^v(\d+)\.") {
    Write-Fail "Node.js のバージョン形式を解析できませんでした（現在: $nodeVersion）。"
}
$nodeMajor = [int]$Matches[1]
if ($nodeMajor -lt 18) {
    Write-Fail "Node.js 18 以上が必要です（現在: $nodeVersion）。"
}
Write-OK "Node.js $nodeVersion"

# 3. Ollama 確認
Write-Step "Ollama を確認"
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Fail "ollama が見つかりません。https://ollama.com/download からインストールしてください。"
}
$ollamaVersion = ollama --version 2>&1
Write-OK $ollamaVersion

# 4. venv 作成
Write-Step "Python 仮想環境 (.venv) を作成"
if (Test-Path ".venv") {
    Write-Host "   .venv が既に存在します。スキップします。" -ForegroundColor DarkGray
} else {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { Write-Fail ".venv の作成に失敗しました" }
    Write-OK ".venv 作成完了"
}

# 5. pip install
Write-Step "依存パッケージをインストール (requirements.txt)"
& (Join-Path $ProjectRoot ".venv\Scripts\pip.exe") install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Write-Fail "pip install に失敗しました" }
Write-OK "pip install 完了"

# 6. フロントエンド npm install & build
Write-Step "フロントエンドをビルド"
Push-Location (Join-Path $ProjectRoot "frontend")
try {
    npm install
    if ($LASTEXITCODE -ne 0) { Write-Fail "npm install に失敗しました" }
    npm run build
    if ($LASTEXITCODE -ne 0) { Write-Fail "npm run build に失敗しました" }
} finally {
    Pop-Location
}
Write-OK "フロントエンドビルド完了"

# 7. 完了
Write-Host ""
Write-Host ("=" * 56) -ForegroundColor Green
Write-Host "  セットアップ完了！" -ForegroundColor Green
Write-Host ("=" * 56) -ForegroundColor Green
Write-Host "  次回以降は以下で起動できます:" -ForegroundColor Green
Write-Host "    .\scripts\start-native.ps1" -ForegroundColor Yellow
Write-Host ""
