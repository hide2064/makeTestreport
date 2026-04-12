# Native Windows Execution Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add three PowerShell scripts (`setup-native.ps1`, `start-native.ps1`, `stop-native.ps1`) that let the app run without Docker on Windows, making all 16 GB of RAM available to Ollama.

**Architecture:** Native Windows execution runs `ollama.exe` and `uvicorn` directly as processes — no Docker containers, no WSL2 VM. The existing Python code is unchanged; the `ollama` library auto-connects to `localhost:11434`. Docker configuration is preserved alongside the new scripts.

**Tech Stack:** PowerShell 5.x, Python venv, Ollama for Windows, Node.js/npm

---

## ⚠️ Critical: UTF-8 BOM Encoding

**Every PowerShell script containing Japanese text MUST be saved with UTF-8 BOM.** PowerShell 5.x on Japanese Windows defaults to Shift-JIS; without BOM the Japanese characters become mojibake and special characters like `&` in strings cause parse errors.

After writing each script file, run this PowerShell command to re-encode with BOM:

```powershell
$path = "scripts\<filename>.ps1"
$content = Get-Content $path -Raw -Encoding UTF8
[System.IO.File]::WriteAllText(
    (Resolve-Path $path),
    $content,
    (New-Object System.Text.UTF8Encoding $true)
)
```

---

## File Map

| File | Action | Responsibility |
|---|---|---|
| `.gitignore` | ✅ Already done | `.venv/` already present on line 7 |
| `scripts/setup-native.ps1` | **Create** | One-time: verify prerequisites, create venv, pip install, npm build |
| `scripts/start-native.ps1` | **Create** | Every run: check ports, start ollama + uvicorn, poll health, open browser |
| `scripts/stop-native.ps1` | **Create** | Explicit stop: terminate uvicorn and ollama processes |

---

## Task 1: Create `scripts/setup-native.ps1`

**Files:**
- Create: `scripts/setup-native.ps1`

- [ ] **Step 1: Write the script file**

Write `scripts/setup-native.ps1` with this exact content:

```powershell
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
$nodeMajor = [int]($nodeVersion -replace "^v(\d+)\..*", '$1')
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
& ".venv\Scripts\pip" install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Write-Fail "pip install に失敗しました" }
Write-OK "pip install 完了"

# 6. フロントエンド npm install & build
Write-Step "フロントエンドをビルド"
Set-Location frontend
npm install
if ($LASTEXITCODE -ne 0) { Write-Fail "npm install に失敗しました" }
npm run build
if ($LASTEXITCODE -ne 0) { Write-Fail "npm run build に失敗しました" }
Set-Location $ProjectRoot
Write-OK "フロントエンドビルド完了"

# 7. 完了
Write-Host ""
Write-Host ("=" * 56) -ForegroundColor Green
Write-Host "  セットアップ完了！" -ForegroundColor Green
Write-Host ("=" * 56) -ForegroundColor Green
Write-Host "  次回以降は以下で起動できます:" -ForegroundColor Green
Write-Host "    .\scripts\start-native.ps1" -ForegroundColor Yellow
Write-Host ""
```

- [ ] **Step 2: Re-encode with UTF-8 BOM**

```powershell
$path = "scripts\setup-native.ps1"
$content = Get-Content $path -Raw -Encoding UTF8
[System.IO.File]::WriteAllText(
    (Resolve-Path $path),
    $content,
    (New-Object System.Text.UTF8Encoding $true)
)
```

Expected: No output (silent success).

- [ ] **Step 3: Verify encoding**

```powershell
$bytes = [System.IO.File]::ReadAllBytes("scripts\setup-native.ps1")
Write-Host ("First 3 bytes: 0x{0:X2} 0x{1:X2} 0x{2:X2}" -f $bytes[0], $bytes[1], $bytes[2])
```

Expected output: `First 3 bytes: 0xEF 0xBB 0xBF` (UTF-8 BOM signature)

- [ ] **Step 4: Commit**

```bash
git add scripts/setup-native.ps1
git commit -m "feat: add setup-native.ps1 for Docker-free Windows setup"
```

---

## Task 2: Create `scripts/start-native.ps1`

**Files:**
- Create: `scripts/start-native.ps1`

- [ ] **Step 1: Write the script file**

Write `scripts/start-native.ps1` with this exact content:

```powershell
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
    Start-Sleep -Seconds 3
    Write-OK "Ollama 起動コマンド送信完了"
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
Start-Process -FilePath $uvicornPath `
    -ArgumentList "backend.api:app --host 127.0.0.1 --port 8000" `
    -WorkingDirectory $ProjectRoot `
    -WindowStyle Hidden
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
```

- [ ] **Step 2: Re-encode with UTF-8 BOM**

```powershell
$path = "scripts\start-native.ps1"
$content = Get-Content $path -Raw -Encoding UTF8
[System.IO.File]::WriteAllText(
    (Resolve-Path $path),
    $content,
    (New-Object System.Text.UTF8Encoding $true)
)
```

Expected: No output (silent success).

- [ ] **Step 3: Verify encoding**

```powershell
$bytes = [System.IO.File]::ReadAllBytes("scripts\start-native.ps1")
Write-Host ("First 3 bytes: 0x{0:X2} 0x{1:X2} 0x{2:X2}" -f $bytes[0], $bytes[1], $bytes[2])
```

Expected output: `First 3 bytes: 0xEF 0xBB 0xBF`

- [ ] **Step 4: Commit**

```bash
git add scripts/start-native.ps1
git commit -m "feat: add start-native.ps1 for Docker-free Windows startup"
```

---

## Task 3: Create `scripts/stop-native.ps1`

**Files:**
- Create: `scripts/stop-native.ps1`

- [ ] **Step 1: Write the script file**

Write `scripts/stop-native.ps1` with this exact content:

```powershell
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
    Write-OK "uvicorn を停止しました"
} else {
    Write-Warn "uvicorn プロセスが見つかりません（既に停止済み）"
}

# 2. ollama 停止
Write-Step "ollama プロセスを停止"
$ollama = Get-Process -Name "ollama" -ErrorAction SilentlyContinue
if ($ollama) {
    $ollama | Stop-Process -Force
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
```

- [ ] **Step 2: Re-encode with UTF-8 BOM**

```powershell
$path = "scripts\stop-native.ps1"
$content = Get-Content $path -Raw -Encoding UTF8
[System.IO.File]::WriteAllText(
    (Resolve-Path $path),
    $content,
    (New-Object System.Text.UTF8Encoding $true)
)
```

Expected: No output (silent success).

- [ ] **Step 3: Verify encoding**

```powershell
$bytes = [System.IO.File]::ReadAllBytes("scripts\stop-native.ps1")
Write-Host ("First 3 bytes: 0x{0:X2} 0x{1:X2} 0x{2:X2}" -f $bytes[0], $bytes[1], $bytes[2])
```

Expected output: `First 3 bytes: 0xEF 0xBB 0xBF`

- [ ] **Step 4: Commit**

```bash
git add scripts/stop-native.ps1
git commit -m "feat: add stop-native.ps1 for Docker-free Windows shutdown"
```

---

## Task 4: Smoke Test (Manual Verification)

This is a manual test — no automated test suite for PowerShell scripts.

- [ ] **Step 1: Verify all 3 scripts exist and have correct encoding**

```powershell
foreach ($f in @("scripts\setup-native.ps1", "scripts\start-native.ps1", "scripts\stop-native.ps1")) {
    $bytes = [System.IO.File]::ReadAllBytes($f)
    $bom = "0x{0:X2} 0x{1:X2} 0x{2:X2}" -f $bytes[0], $bytes[1], $bytes[2]
    $ok = if ($bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) { "BOM OK" } else { "BOM MISSING!" }
    Write-Host "$f — $bom — $ok"
}
```

Expected: All 3 lines end with `BOM OK`.

- [ ] **Step 2: Verify setup-native.ps1 runs without error (dry-run check)**

Only run this if Python 3.11+, Node.js 18+, and Ollama are installed:

```powershell
.\scripts\setup-native.ps1
```

Expected: Completes without `[NG]` messages. Final line shows `次回以降は以下で起動できます:`.

- [ ] **Step 3: Verify start-native.ps1 starts the app**

```powershell
.\scripts\start-native.ps1
```

Expected:
- Ollama starts (or already running message)
- uvicorn starts
- Health check passes: `[OK] アプリ起動確認済み`
- Browser opens to `http://localhost:8000`

- [ ] **Step 4: Verify stop-native.ps1 stops the app**

```powershell
.\scripts\stop-native.ps1
```

Expected: Both uvicorn and ollama show `[OK] ... を停止しました`.

- [ ] **Step 5: Final commit**

```bash
git add .
git commit -m "docs: native Windows execution plan complete"
```

---

## Spec Coverage Check

| Spec requirement | Task |
|---|---|
| `setup-native.ps1`: Python 3.11+ check | Task 1 Step 1 |
| `setup-native.ps1`: Node.js 18+ check | Task 1 Step 1 |
| `setup-native.ps1`: Ollama check | Task 1 Step 1 |
| `setup-native.ps1`: venv creation | Task 1 Step 1 |
| `setup-native.ps1`: pip install | Task 1 Step 1 |
| `setup-native.ps1`: npm install + build | Task 1 Step 1 |
| `start-native.ps1`: .venv existence check | Task 2 Step 1 |
| `start-native.ps1`: port 11434 check + ollama serve | Task 2 Step 1 |
| `start-native.ps1`: port 8000 check (error if in use) | Task 2 Step 1 |
| `start-native.ps1`: uvicorn background start | Task 2 Step 1 |
| `start-native.ps1`: /api/health poll (15×2s) | Task 2 Step 1 |
| `start-native.ps1`: -NoBrowser parameter | Task 2 Step 1 |
| `stop-native.ps1`: uvicorn Stop-Process | Task 3 Step 1 |
| `stop-native.ps1`: ollama Stop-Process | Task 3 Step 1 |
| `.gitignore`: .venv/ entry | ✅ Already present |
| UTF-8 BOM encoding for all scripts | Every task Step 2 |
