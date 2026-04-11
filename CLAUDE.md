# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 概要

Anritsu MT8821C から出力された無線測定結果（CSV）を読み込み、統計グラフの生成と Local LLM（Ollama）による考察レポートを自動作成するツール。  
CLI（`main.py`）と Web アプリ（FastAPI + Vue 3）の両方の実行形式を持つ。

---

## フォルダ構成

```
makeTestreport/
├── main.py                    # CLI 起動ラッパー（backend.main を呼び出す）
├── requirements.txt
├── Dockerfile                 # 本番マルチステージビルド
├── Dockerfile.dev             # 開発用（ホットリロード）
├── docker-compose.yml         # 本番 Docker Compose
├── docker-compose.dev.yml     # 開発 Docker Compose
├── backend/                   # Python バックエンド・CLI 共通パッケージ
│   ├── __init__.py
│   ├── config.py              # 全設定値（LLMモデル・IQR倍率・出力パス等）
│   ├── generate_sample_data.py
│   ├── analyzer.py            # CSV読み込み・異常値検出・統計・グラフ生成6種
│   ├── llm_client.py          # Ollama 問い合わせ・プロンプト構築
│   ├── report_generator.py    # Markdown レポート生成（CLI専用）
│   ├── api.py                 # FastAPI バックエンド
│   └── main.py                # CLI メインフロー
├── frontend/                  # Vue 3 フロントエンド
│   ├── vite.config.js
│   └── src/
│       ├── App.vue
│       ├── api.js
│       └── components/
├── scripts/                   # PowerShell 起動スクリプト
│   ├── start.ps1              # 本番起動
│   └── debug.ps1              # 開発起動（ホットリロード）
└── docs/
    └── design.md              # 設計書（処理シーケンス図含む）
```

---

## セットアップ

```bash
pip install -r requirements.txt

# Ollama デーモンを起動し、使用するモデルをダウンロード
ollama serve
ollama pull gemma4:e4b  # デフォルト（量子化版・軽量高速・多言語対応）
# ollama pull qwen3:8b   # 日本語技術文書に特に有効（バランス重視）
# ollama pull qwen3:14b  # qwen3 高精度版（VRAM 余裕がある場合）
# ollama pull qwen2.5:7b # 軽量 qwen（速度優先かつ日本語品質を求める場合）
# ollama pull mistral    # 軽量・高速な代替モデル
```

---

## 実行方法

### CLI ツール

```bash
# サンプルデータを自動生成して分析（output/ に結果を出力）
python main.py

# 既存 CSV を指定して分析
python main.py --csv /path/to/measurement.csv

# LLM モデルを変更
python main.py --model qwen3:8b

# LLM 考察をスキップ（グラフとレポートのみ）
python main.py --no-llm

# 出力先を変更
python main.py --output-dir /tmp/results
```

### Web アプリ

```bash
# バックエンド起動（開発: ホットリロード有効）
uvicorn backend.api:app --reload --port 8000

# フロントエンド起動（開発）
cd frontend
npm install
npm run dev   # http://localhost:5173 でアクセス

# 本番ビルド（フロントを FastAPI で一括配信）
cd frontend && npm run build && cd ..
uvicorn backend.api:app --port 8000   # http://localhost:8000 でアクセス
```

### Docker（推奨）

```powershell
# 本番起動（PowerShell）
.\scripts\start.ps1

# 開発起動（ホットリロード）
.\scripts\debug.ps1

# 停止
.\scripts\start.ps1 -Down
.\scripts\debug.ps1 -Down
```

---

## API エンドポイント

| Method | Path | 説明 |
|---|---|---|
| `GET`  | `/api/health`        | ヘルスチェック |
| `GET`  | `/api/models`        | 利用可能な Ollama モデル一覧 |
| `GET`  | `/api/chart-types`   | 選択可能なグラフ種別一覧 |
| `POST` | `/api/analyze`       | 非同期分析ジョブ開始 → `job_id` 返却 |
| `GET`  | `/api/jobs/{job_id}` | ジョブ状態・結果ポーリング |
| `POST` | `/api/analyze/sync`  | 同期分析（外部ツール連携用） |

### 外部ツールからの呼び出し例（curl）

```bash
curl -X POST http://localhost:8000/api/analyze/sync \
  -F "file=@measurement.csv" \
  -F "model=gemma4:e4b" \
  -F "charts=boxplot_tx_power,timeseries_error_rate,heatmap_error" \
  -F "extra_prompt=Band7 の特異傾向を重点的に分析してください" \
  -F "skip_llm=false"
```

---

## ファイル構成とアーキテクチャ

### Python（バックエンド・CLI 共通）

| ファイル | 役割 |
|---|---|
| `backend/config.py` | 全設定値の集約（LLMモデル名・IQR倍率・規格閾値・出力パス） |
| `backend/generate_sample_data.py` | MT8821C形式のサンプルCSVを生成。異常値を意図的に挿入 |
| `backend/analyzer.py` | CSV読み込み・IQR法異常値検出・統計算出・グラフ生成6種（出力先はファイルパスまたは BytesIO） |
| `backend/llm_client.py` | 統計テキストを Ollama に送信し考察を取得。`extra_prompt` で追加視点を付加可能 |
| `backend/report_generator.py` | 統計サマリー・グラフ・LLM考察を Markdown レポートに結合（CLI 専用） |
| `backend/main.py` | CLI メインフロー（CLI引数処理含む） |
| `backend/api.py` | FastAPI バックエンド。非同期ジョブ管理・グラフのBase64返却・外部API対応 |

### Vue 3 フロントエンド（`frontend/src/`）

| ファイル | 役割 |
|---|---|
| `App.vue` | メインレイアウト・状態管理・分析フロー制御 |
| `api.js` | `fetch` ベースの API クライアント（ポーリングロジック含む） |
| `components/FileDropZone.vue` | ドラッグ＆ドロップ対応ファイル選択 |
| `components/ModelSelector.vue` | Ollama モデル選択 + LLM スキップトグル |
| `components/ChartSelector.vue` | グラフ種別の複数チェックボックス選択 |
| `components/ExtraPrompt.vue` | 追加分析視点テキストエリア |
| `components/AnalysisResult.vue` | 統計テーブル・グラフ・LLM考察（Markdown レンダリング）表示 |

---

## データ仕様

入力 CSV のカラム:

| カラム | 型 | 説明 |
|---|---|---|
| `datetime` | str / datetime | 試験日時 |
| `type` | str | 周波数種別（`LTE` / `CDMA`） |
| `band` | str | バンド名（例: `Band1`, `BC0`） |
| `loss` | float | 減衰設定 (dB) |
| `tx_power` | float | 送信電力 (dBm) |
| `obw` | float | 占有帯域幅 (MHz) |
| `error_rate` | float | BER/BLER (%) |

---

## 利用可能なグラフ種別

| ID | 説明 |
|---|---|
| `boxplot_tx_power`      | Band 別 TX Power 箱ひげ図 |
| `timeseries_error_rate` | Error Rate 時系列（スパイク強調） |
| `scatter_loss_tx`       | Loss vs TX Power 散布図（Band 別カラー） |
| `histogram_tx_power`    | TX Power ヒストグラム（Type 別） |
| `heatmap_error`         | Error Rate ヒートマップ（Band × Loss） |
| `bar_tx_band`           | Band 別平均 TX Power 棒グラフ（標準偏差付き） |

---

## 異常値定義

`backend/config.py` の `ANOMALY_IQR_FACTOR`（デフォルト 1.5）で制御する IQR 法を使用。  
`Q1 - 1.5×IQR < x < Q3 + 1.5×IQR` の範囲外を異常値と判定。値を `1.0` にするとより厳しく検出する。

## LLM メモリ対策

画像をそのまま LLM に渡さず、統計テキスト（平均・標準偏差・異常値リストなど）のみを入力する。  
プロンプトの構造は `backend/llm_client.py:build_analysis_prompt()` で管理する。

## LLM モデル選択ガイド

| モデル | 向いている用途 |
|---|---|
| `gemma4:e4b` | **デフォルト**。量子化版で軽量・高速、多言語対応・構造化推論に優れる |
| `gemma4` | gemma4 フルサイズ。より高精度だが要スペック |
| `qwen3:8b` | 日本語技術文書の生成精度が高い。**推奨 qwen モデル**（バランス重視） |
| `qwen3:14b` | qwen3 高精度版。VRAM に余裕がある場合に推奨 |
| `qwen2.5:7b` | 軽量 qwen。速度優先かつ日本語品質を求める場合 |
| `mistral` | 軽量・高速。速度優先の場合 |
| `llama3.3` | 汎用フォールバック |

## 詳細設計書

処理シーケンス図・アーキテクチャ図・API 仕様の詳細は [`docs/design.md`](docs/design.md) を参照。
