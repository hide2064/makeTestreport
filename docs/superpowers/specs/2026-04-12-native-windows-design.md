# Docker なし Windows ネイティブ実行 設計書

**日付**: 2026-04-12
**対象リポジトリ**: makeTestreport
**ステータス**: 承認済み

---

## 背景・動機

Docker Desktop は WSL2 VM のメモリ上限（デフォルト約 7.4 GiB）を設けるため、
`gemma4:e4b`（9.8 GiB 必要）が起動できない問題が発生した。

システム総 RAM は 16 GB あり、Windows ネイティブ実行では OS・他プロセス込みで
約 12 GB の空きが確保でき、`gemma4:e4b` が動作可能になる。

### Docker オーバーヘッド削減量

| 項目 | 現状（Docker） | ネイティブ |
|---|---|---|
| WSL2 VM + Docker デーモン | 約 700 MB〜1.5 GB | 0 |
| `mt8821c_app` コンテナ | 約 205 MB | — |
| `mt8821c_ollama` コンテナ | 約 85 MB | — |
| **Ollama が見えるメモリ上限** | **7.4 GiB（WSL2 制限）** | **〜12 GB（全 RAM）** |

---

## アーキテクチャ

```
Windows ネイティブ構成

┌─────────────────────────────────────┐
│  start-native.ps1（起動スクリプト） │
│    ① Ollama プロセス確認・起動      │
│    ② uvicorn 起動（バックグラウンド）│
│    ③ ブラウザを開く                 │
└─────────────────────────────────────┘
         │                   │
         ▼                   ▼
 ollama.exe serve      uvicorn backend.api:app
 localhost:11434        localhost:8000
                           │
                    frontend/dist/ を静的配信
                    （npm run build 済みの成果物）
```

- **既存コードへの変更ゼロ**: `OLLAMA_HOST` 未設定時、Python `ollama` ライブラリは
  自動的に `localhost:11434` へ接続する。
- **Docker 構成は残す**: `docker-compose.yml` / `Dockerfile` は削除しない。
  Docker 版と Native 版を共存させる。

---

## 追加ファイル

| ファイル | 役割 |
|---|---|
| `scripts/setup-native.ps1` | 初回のみ：venv 作成・依存インストール・フロント build |
| `scripts/start-native.ps1` | 毎回の起動：Ollama 確認→uvicorn→ブラウザ |
| `scripts/stop-native.ps1` | 停止：uvicorn・Ollama プロセスを終了 |
| `.gitignore` | `.venv/` を追加 |

---

## 前提条件（ユーザーが事前インストール）

| ソフトウェア | 最低バージョン | 入手先 | 確認コマンド |
|---|---|---|---|
| Python | 3.11+ | python.org | `python --version` |
| Node.js | 18+ | nodejs.org | `node --version` |
| Ollama for Windows | 最新 | ollama.com/download | `ollama --version` |

`setup-native.ps1` がこれらの存在を確認し、未インストールの場合はメッセージで
案内する（自動インストールは行わない）。

---

## 各スクリプトの仕様

### `setup-native.ps1`（初回のみ実行）

```
1. python --version で Python 3.11+ を確認
2. node --version で Node.js 18+ を確認
3. ollama --version で Ollama を確認
4. プロジェクトルートに .venv/ を作成（python -m venv .venv）
5. .venv\Scripts\pip install -r requirements.txt
6. frontend/ で npm install && npm run build
7. 完了メッセージ表示
```

### `start-native.ps1`（毎回の起動）

```
1. .venv/ が存在するか確認（なければ setup-native.ps1 を実行するよう案内して終了）
2. ollama コマンドが PATH にあるか確認
3. ポート 11434 の状態を確認
   ├─ 未使用 → Start-Process で 'ollama serve' をバックグラウンド起動
   └─ 使用中 → 起動済みとみなしてスキップ
4. ポート 8000 の状態を確認（使用中ならエラーメッセージを表示して終了）
5. Start-Process で uvicorn をバックグラウンド起動
   （.venv\Scripts\uvicorn backend.api:app --host 127.0.0.1 --port 8000）
6. /api/health を最大 15 回（2 秒間隔）ポーリングして起動確認
7. -NoBrowser 未指定の場合、Start-Process で http://localhost:8000 を開く
8. 完了メッセージ表示
```

**パラメータ:**
- `-NoBrowser`: ブラウザ自動起動をスキップ
- `-Down` は `stop-native.ps1` に分離

### `stop-native.ps1`（明示的に停止）

```
1. uvicorn プロセスを Get-Process / Stop-Process で終了
2. ollama.exe プロセスを Get-Process / Stop-Process で終了
3. 停止完了メッセージ表示
```

---

## 起動・停止の使い方

```powershell
# 初回セットアップ（1 回だけ）
.\scripts\setup-native.ps1

# 起動（毎回）
.\scripts\start-native.ps1

# 停止
.\scripts\stop-native.ps1

# ブラウザ自動起動なし
.\scripts\start-native.ps1 -NoBrowser
```

---

## スコープ外

- `docker-compose.yml` / `Dockerfile` の削除（共存させる）
- Python / Node.js / Ollama の自動インストール
- Windows サービス・タスクスケジューラへの登録
- `scripts/start.ps1`（Docker 版）への変更
