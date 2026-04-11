# MT8821C 無線測定分析ツール — 設計書

## 目次

1. [システム概要](#1-システム概要)
2. [技術スタック](#2-技術スタック)
3. [フォルダ構成](#3-フォルダ構成)
4. [アーキテクチャ概要](#4-アーキテクチャ概要)
5. [処理シーケンス](#5-処理シーケンス)
   - 5-1. CLI フロー
   - 5-2. Web 非同期分析フロー
   - 5-3. 外部 API 同期分析フロー
   - 5-4. フロントエンド状態遷移
6. [API 仕様](#6-api-仕様)
7. [データ仕様](#7-データ仕様)
8. [グラフ種別一覧](#8-グラフ種別一覧)
9. [設定値一覧](#9-設定値一覧)
10. [異常値検出アルゴリズム（IQR 法）](#10-異常値検出アルゴリズムiqr-法)
11. [Docker 構成](#11-docker-構成)
12. [モジュール依存関係](#12-モジュール依存関係)

---

## 1. システム概要

Anritsu MT8821C 無線機測定器が出力する CSV データを読み込み、統計分析・グラフ生成・
Local LLM（Ollama）による技術考察レポートを自動生成するツール。

| 実行形式 | 説明 |
|---|---|
| **CLI** | `python main.py` でローカル実行。グラフ PNG と Markdown レポートを `output/` に保存 |
| **Web アプリ** | Vue 3 フロントエンド + FastAPI バックエンド。ブラウザから CSV をアップロードして分析 |
| **外部 API** | `POST /api/analyze/sync` で curl 等の外部ツールから同期的に分析結果を取得 |

---

## 2. 技術スタック

| 領域 | 技術 |
|---|---|
| フロントエンド | Vue 3 (Composition API) / Vite / marked.js |
| バックエンド API | FastAPI / uvicorn |
| データ処理 | pandas / numpy |
| グラフ生成 | matplotlib / seaborn |
| LLM | Ollama（ローカル実行） |
| コンテナ | Docker / Docker Compose |
| Python | 3.11+ |
| Node.js | 20+ |

---

## 3. フォルダ構成

```
makeTestreport/
├── main.py                    # CLI 起動ラッパー（backend.main を呼び出す）
├── requirements.txt           # Python 依存パッケージ
├── Dockerfile                 # 本番マルチステージビルド
├── Dockerfile.dev             # 開発用（ホットリロード）
├── docker-compose.yml         # 本番 Docker Compose
├── docker-compose.dev.yml     # 開発 Docker Compose（ボリュームマウント）
│
├── backend/                   # Python バックエンド・CLI 共通パッケージ
│   ├── __init__.py            # パッケージ初期化（空）
│   ├── config.py              # 全設定値の集約（LLMモデル・IQR倍率・出力パス等）
│   ├── generate_sample_data.py# MT8821C 形式のサンプル CSV 生成（異常値挿入済み）
│   ├── analyzer.py            # CSV 読み込み・IQR 異常値検出・統計算出・グラフ生成 6 種
│   ├── llm_client.py          # Ollama への問い合わせ・プロンプト構築
│   ├── report_generator.py    # Markdown レポート生成（CLI 専用）
│   ├── api.py                 # FastAPI バックエンド（非同期ジョブ管理・REST API）
│   └── main.py                # CLI メインフロー（argparse 処理）
│
├── frontend/                  # Vue 3 フロントエンド
│   ├── package.json
│   ├── vite.config.js         # Vite 設定（/api プロキシ・ホスト設定）
│   └── src/
│       ├── App.vue            # メインレイアウト・状態管理・分析フロー制御
│       ├── api.js             # fetch ベース API クライアント（ポーリングロジック含む）
│       └── components/
│           ├── FileDropZone.vue   # ドラッグ＆ドロップ対応ファイル選択
│           ├── ModelSelector.vue  # Ollama モデル選択 + LLM スキップトグル
│           ├── ChartSelector.vue  # グラフ種別の複数チェックボックス選択
│           ├── ExtraPrompt.vue    # 追加分析視点テキストエリア
│           └── AnalysisResult.vue # 統計テーブル・グラフ・LLM 考察表示
│
├── scripts/                   # 起動スクリプト（PowerShell）
│   ├── start.ps1              # 本番起動（Docker Compose ビルド・Ollama プル・ブラウザ起動）
│   └── debug.ps1              # 開発起動（ホットリロード・ログフォロー）
│
├── docs/                      # ドキュメント
│   └── design.md              # 本設計書
│
└── output/                    # 分析結果出力先（CLI 使用時・gitignore 対象）
    ├── report.md
    ├── tx_power_boxplot.png
    ├── error_rate_timeseries.png
    └── sample_data.csv
```

---

## 4. アーキテクチャ概要

```
┌──────────────────────────────────────────────────────────┐
│                      クライアント層                        │
│  ┌─────────────────┐    ┌────────────────────────────┐   │
│  │  CLI (main.py)  │    │  Vue 3 ブラウザ / curl 等   │   │
│  └────────┬────────┘    └────────────┬───────────────┘   │
└───────────┼─────────────────────────┼───────────────────┘
            │ 直接呼び出し              │ HTTP (REST API)
┌───────────▼─────────────────────────▼───────────────────┐
│                     バックエンド層                         │
│  ┌────────────────────────────────────────────────────┐  │
│  │              backend/ パッケージ                    │  │
│  │                                                    │  │
│  │  api.py ─────────────────────────────────────────  │  │
│  │  (FastAPI)   │ 共通呼び出し                         │  │
│  │              ▼                                     │  │
│  │  analyzer.py ─── IQR 異常値検出・統計算出            │  │
│  │             └──  グラフ生成 6 種（PNG / BytesIO）   │  │
│  │  llm_client.py ─ プロンプト構築・Ollama 呼び出し    │  │
│  │  report_generator.py ─ Markdown レポート生成       │  │
│  │  config.py ─── 設定値（IQR倍率・LLMモデル等）       │  │
│  └────────────────────────────────────────────────────┘  │
└──────────────────────────────┬──────────────────────────┘
                               │ HTTP (ollama Python ライブラリ)
                               │ OLLAMA_HOST 環境変数で接続先切替
┌──────────────────────────────▼──────────────────────────┐
│                   Ollama (Local LLM)                     │
│   gemma4 / qwen3 / mistral / llama3.3 等                 │
│   ポート: 11434                                           │
└─────────────────────────────────────────────────────────┘
```

---

## 5. 処理シーケンス

### 5-1. CLI フロー

```mermaid
sequenceDiagram
    participant User as ユーザー
    participant Main as main.py (CLI)
    participant Gen  as generate_sample_data
    participant Ana  as analyzer.py
    participant LLM  as llm_client.py
    participant Rep  as report_generator.py
    participant FS   as ファイルシステム

    User->>Main: python main.py [--csv ...] [--model ...] [--no-llm]

    alt --csv 指定あり
        Main->>Ana: load_data(csv_path)
        Ana-->>Main: DataFrame
    else --csv 省略（サンプル生成）
        Main->>Gen: generate_sample_data(output_path)
        Gen->>FS: output/sample_data.csv 保存
        Gen-->>Main: DataFrame（200件・異常値挿入済み）
    end

    Main->>Ana: compute_statistics(df, iqr_factor=1.5)
    Note over Ana: TX Power / OBW / Error Rate の<br/>平均・標準偏差・IQR異常値を算出
    Ana-->>Main: stats dict

    Main->>Ana: plot_tx_power_boxplot(df, path)
    Ana->>FS: output/tx_power_boxplot.png 保存
    Main->>Ana: plot_error_rate_timeseries(df, path)
    Ana->>FS: output/error_rate_timeseries.png 保存

    alt --no-llm 指定なし
        Main->>LLM: build_analysis_prompt(stats, df_summary)
        LLM-->>Main: prompt 文字列
        Main->>LLM: query_llm(prompt, model, temperature)
        LLM->>LLM: ollama.chat() 呼び出し
        LLM-->>Main: LLM 考察テキスト（Markdown）
    else --no-llm 指定あり
        Main-->>Main: スキップメッセージを設定
    end

    Main->>Rep: generate_markdown_report(stats, llm_text, ...)
    Rep->>FS: output/report.md 保存
    Rep-->>Main: Markdown 文字列

    Main-->>User: 完了メッセージ表示（ファイルパス一覧）
```

---

### 5-2. Web 非同期分析フロー

フロントエンドはジョブを登録後、2 秒間隔でポーリングして結果を取得する。

```mermaid
sequenceDiagram
    participant FE  as Vue 3 フロントエンド
    participant API as FastAPI (backend/api.py)
    participant BG  as BackgroundTask
    participant Ana as analyzer.py
    participant LLM as llm_client.py

    FE->>API: POST /api/analyze<br/>(multipart: file, model, charts, extra_prompt, skip_llm)
    Note over API: uuid.uuid4() で job_id 生成<br/>_jobs[job_id] = {status: "queued"}
    API->>BG: background_tasks.add_task(_run_analysis, ...)
    API-->>FE: {job_id: "xxxxxxxx-..."}

    loop 2 秒間隔でポーリング
        FE->>API: GET /api/jobs/{job_id}
        API-->>FE: {status: "processing", progress: "統計分析中..."}
    end

    Note over BG: バックグラウンドで処理開始
    BG->>Ana: _load_file(content, filename)
    Ana-->>BG: DataFrame

    BG->>Ana: compute_statistics(df, iqr_factor)
    Ana-->>BG: stats dict

    BG->>Ana: plotter(df, BytesIO) × N種
    Note over Ana: BytesIO に描画 → base64 エンコード
    Ana-->>BG: image_base64 リスト

    alt skip_llm = false
        BG->>LLM: build_analysis_prompt(stats, df_summary, extra_prompt)
        BG->>LLM: query_llm(prompt, model, temperature)
        LLM-->>BG: LLM 考察テキスト
    end

    BG->>BG: _jobs[job_id].status = "done"
    BG->>BG: _jobs[job_id].result = {statistics, charts, llm_analysis}

    FE->>API: GET /api/jobs/{job_id}
    API-->>FE: {status: "done", result: {...}}
    FE->>FE: AnalysisResult コンポーネントに結果を表示
```

---

### 5-3. 外部 API 同期分析フロー

```mermaid
sequenceDiagram
    participant Client as curl / 外部ツール
    participant API    as POST /api/analyze/sync
    participant Exec   as _execute_analysis()
    participant Ana    as analyzer.py
    participant LLM    as llm_client.py

    Client->>API: POST /api/analyze/sync<br/>(multipart: file, model, charts, ...)
    Note over API: 同期実行のため<br/>レスポンスは処理完了まで待機

    API->>Exec: _execute_analysis(content, filename, ...)
    Exec->>Ana: _load_file → compute_statistics → _generate_charts
    Ana-->>Exec: stats + charts (base64)
    Exec->>LLM: query_llm(prompt, model)
    LLM-->>Exec: llm_analysis

    Exec-->>API: result dict
    API-->>Client: JSON レスポンス<br/>{df_summary, statistics, charts, llm_analysis}
```

---

### 5-4. フロントエンド状態遷移

```mermaid
stateDiagram-v2
    [*] --> Idle : アプリ起動

    Idle --> FileSelected    : ファイルドロップ / 選択
    FileSelected --> Idle    : ファイルクリア

    FileSelected --> Analyzing : 「分析開始」ボタンクリック
    note right of Analyzing
        POST /api/analyze
        job_id を受け取る
        2 秒間隔ポーリング開始
    end note

    Analyzing --> Analyzing  : progress 更新
    Analyzing --> Done       : status = "done"
    Analyzing --> Error      : status = "error"

    Done --> FileSelected    : 「再分析」ボタンクリック
    Error --> FileSelected   : 「再試行」ボタンクリック
```

---

## 6. API 仕様

### GET /api/health

サービス疎通確認。Docker healthcheck に使用。

**レスポンス:**
```json
{"status": "ok"}
```

---

### GET /api/models

Ollama にインストール済みのモデル一覧を返す。

**レスポンス（正常）:**
```json
{
  "models": ["gemma4", "qwen3", "mistral"],
  "default": "gemma4"
}
```

**レスポンス（Ollama 未起動）:**
```json
{
  "models": ["gemma4"],
  "default": "gemma4",
  "warning": "Ollama 未起動の可能性があります: ..."
}
```

---

### GET /api/chart-types

選択可能なグラフ種別の一覧を返す。

**レスポンス:**
```json
[
  {"id": "boxplot_tx_power", "label": "TX Power 箱ひげ図", "description": "...", "default": "true"},
  {"id": "timeseries_error_rate", "label": "Error Rate 時系列", "description": "...", "default": "true"},
  ...
]
```

---

### POST /api/analyze（非同期）

分析ジョブを開始し、`job_id` を返す。

**リクエスト（multipart/form-data）:**

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `file` | File | Yes | CSV または Excel |
| `model` | string | No | Ollama モデル名（デフォルト: `gemma4`） |
| `charts` | string | No | グラフ ID をカンマ区切り（デフォルト: `boxplot_tx_power,timeseries_error_rate`） |
| `extra_prompt` | string | No | 追加分析の視点（省略可） |
| `skip_llm` | bool | No | LLM スキップ（デフォルト: false） |

**レスポンス:**
```json
{"job_id": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"}
```

---

### GET /api/jobs/{job_id}

ジョブの状態と結果を返す。

**レスポンス（処理中）:**
```json
{"status": "processing", "progress": "LLM 考察中 (モデル: gemma4)...", "result": null, "error": null}
```

**レスポンス（完了）:**
```json
{
  "status": "done",
  "progress": "完了",
  "result": {
    "df_summary": "- 総測定件数: 200 件\n- ...",
    "statistics": {
      "tx_power": {"mean": 12.5, "std": 3.2, "min": -5.1, "max": 34.0, "median": 12.0,
                   "outlier_count": 4, "outlier_values": [-5.1, 34.0, ...]},
      "obw": {...},
      "error_rate": {...},
      "tx_power_by_band": {"Band1": {...}, "Band3": {...}},
      "error_rate_by_type": {"LTE": {...}, "CDMA": {...}}
    },
    "charts": [
      {"id": "boxplot_tx_power", "label": "TX Power 箱ひげ図", "image_base64": "iVBORw..."}
    ],
    "llm_analysis": "## 考察\n..."
  },
  "error": null
}
```

---

### POST /api/analyze/sync（同期）

分析を同期実行して結果を直接返す（外部ツール向け）。

レスポンス構造は `GET /api/jobs/{id}` の `result` フィールドと同一。

**curl 呼び出し例:**
```bash
curl -X POST http://localhost:8000/api/analyze/sync \
  -F "file=@measurement.csv" \
  -F "model=gemma4" \
  -F "charts=boxplot_tx_power,timeseries_error_rate,heatmap_error" \
  -F "extra_prompt=Band7 の特異傾向を重点的に分析してください" \
  -F "skip_llm=false"
```

---

## 7. データ仕様

### 入力 CSV カラム

| カラム | 型 | 説明 | 例 |
|---|---|---|---|
| `datetime` | str / datetime | 試験日時 | `2024-01-15 10:30:00` |
| `type` | str | 周波数種別 | `LTE` / `CDMA` |
| `band` | str | バンド名 | `Band1`, `Band3`, `BC0` |
| `loss` | float | 減衰設定 (dB) | `0.0` 〜 `30.0` |
| `tx_power` | float | 送信電力 (dBm) | `-40.0` 〜 `26.0` |
| `obw` | float | 占有帯域幅 (MHz) | `1.4` 〜 `20.0` |
| `error_rate` | float | BER/BLER (%) | `0.0000` 〜 `100.0` |

### 無線規格参考閾値（`config.py` で設定）

| 指標 | 下限 | 上限 | 準拠規格 |
|---|---|---|---|
| TX Power | -40.0 dBm | 26.0 dBm | 3GPP TS 36.101 / CDMA2000 |
| Error Rate | — | 1.0 % | 3GPP TS 36.101 / CDMA2000 |

---

## 8. グラフ種別一覧

| ID | 関数名（analyzer.py） | 説明 | デフォルト選択 |
|---|---|---|---|
| `boxplot_tx_power` | `plot_tx_power_boxplot` | Band 別 TX Power 箱ひげ図 | Yes |
| `timeseries_error_rate` | `plot_error_rate_timeseries` | Error Rate 時系列（スパイク強調） | Yes |
| `scatter_loss_tx` | `plot_scatter_loss_tx` | Loss vs TX Power 散布図（Band 別カラー） | No |
| `histogram_tx_power` | `plot_histogram_tx_power` | TX Power ヒストグラム（Type 別） | No |
| `heatmap_error` | `plot_heatmap_error` | Error Rate ヒートマップ（Band × Loss） | No |
| `bar_tx_band` | `plot_bar_tx_band` | Band 別平均 TX Power 棒グラフ（標準偏差付き） | No |

### グラフ出力のデュアルモード設計

すべての描画関数は `output: str | io.IOBase` を受け取る。

```
出力先が文字列（str）の場合  → ファイルパスとして PNG を保存（CLI 用途）
出力先が BytesIO の場合     → メモリ上に PNG を書き込み（Web API 用途）
                              → api.py で base64 エンコードしてレスポンスに含める
```

この設計により、CLI と Web API で同じ描画関数を共用できる。

---

## 9. 設定値一覧

`backend/config.py` にすべての設定値を集約している。値を変更する場合はこのファイルのみ編集する。

| 定数名 | デフォルト値 | 説明 |
|---|---|---|
| `ANOMALY_IQR_FACTOR` | `1.5` | IQR 法の倍率（低いほど厳しく検出） |
| `LLM_MODEL` | `"gemma4"` | デフォルト Ollama モデル名 |
| `LLM_TEMPERATURE` | `0.3` | LLM 生成温度（低いほど安定・再現性高） |
| `OUTPUT_DIR` | `"output"` | CLI 出力ディレクトリ |
| `REPORT_FILENAME` | `"report.md"` | レポートファイル名 |
| `GRAPH_BOX_FILENAME` | `"tx_power_boxplot.png"` | 箱ひげ図ファイル名 |
| `GRAPH_TIMESERIES_FILENAME` | `"error_rate_timeseries.png"` | 時系列グラフファイル名 |
| `SAMPLE_CSV_FILENAME` | `"sample_data.csv"` | 自動生成サンプルデータ名 |
| `TX_POWER_MAX_DBM` | `26.0` | TX Power 上限閾値 (dBm) |
| `TX_POWER_MIN_DBM` | `-40.0` | TX Power 下限閾値 (dBm) |
| `ERROR_RATE_MAX_PCT` | `1.0` | Error Rate 許容上限 (%) |

### 推奨 LLM モデル

| モデル | 特徴 |
|---|---|
| `gemma4` | デフォルト。多言語・構造化推論。本ツールとの相性良好 |
| `qwen3` / `qwen2.5` | 日本語技術文書の品質が特に高い |
| `mistral` | 軽量・高速。速度優先の場合 |
| `llama3.3` | 汎用フォールバック |

---

## 10. 異常値検出アルゴリズム（IQR 法）

### アルゴリズム概要

**四分位範囲（IQR）法**を使用する。正規分布を仮定せず、外れ値に頑健な手法。

```
Q1 = 第1四分位数（下位 25 パーセンタイル）
Q3 = 第3四分位数（上位 75 パーセンタイル）
IQR = Q3 - Q1

正常範囲: Q1 - FACTOR × IQR  ≤  x  ≤  Q3 + FACTOR × IQR
この範囲外の値を異常値と判定する
```

### FACTOR（倍率）の選び方

| FACTOR | 検出感度 | 推奨用途 |
|---|---|---|
| `1.0` | 厳しい（許容帯が狭い） | 精密測定・品質基準が厳格な場合 |
| `1.5` | **標準**（統計学的な一般値） | **デフォルト** |
| `2.0` - `3.0` | 緩い（許容帯が広い） | ノイズが多い環境 |

### 実装場所

`backend/analyzer.py` の `detect_outliers_iqr()` 関数。

```python
def detect_outliers_iqr(series, factor=1.5):
    q1, q3 = series.quantile([0.25, 0.75])
    iqr = q3 - q1
    lower = q1 - factor * iqr
    upper = q3 + factor * iqr
    return (series < lower) | (series > upper)   # True = 異常値
```

---

## 11. Docker 構成

### 本番環境（`docker-compose.yml`）

```
ホスト
  :8000 ─────────────────── mt8821c_app コンテナ
                               FastAPI + Vue 静的ファイル
                               ↓ http://ollama:11434
  :11434 ────────────────── mt8821c_ollama コンテナ
                               Ollama LLM サーバー
                               ボリューム: mt8821c_ollama_data
  ./output ──────────────── /app/output（分析結果の永続化）
```

**ビルド構成（Dockerfile マルチステージ）:**

```
Stage 1: node:20-alpine (frontend-builder)
  └─ npm run build → /build/dist/

Stage 2: python:3.11-slim (app)
  └─ pip install -r requirements.txt
  └─ COPY backend/ → /app/backend/
  └─ COPY --from=frontend-builder /build/dist → /app/frontend/dist/
  └─ CMD uvicorn backend.api:app --port 8000
```

### 開発環境（`docker-compose.dev.yml`）

```
ホスト
  :5173 ─────────────────── mt8821c_frontend_dev コンテナ（Vite HMR）
                               ./frontend がマウントされる
                               API_TARGET=http://backend:8000 でプロキシ
  :8000 ─────────────────── mt8821c_backend_dev コンテナ（uvicorn --reload）
                               プロジェクトルートがマウントされる
                               ファイル変更で自動リロード
  :11434 ────────────────── mt8821c_ollama_dev コンテナ
```

**ホットリロードの仕組み:**

| サービス | 仕組み |
|---|---|
| backend | `uvicorn --reload` がソースファイルの変更を検知して自動再起動 |
| frontend | Vite の HMR（Hot Module Replacement）がモジュール単位で更新 |

### 起動コマンド

```powershell
# 本番起動（scripts/ から実行）
.\scripts\start.ps1               # 通常起動（ビルド + Ollama モデルプル）
.\scripts\start.ps1 -Model qwen3  # モデルを変更して起動
.\scripts\start.ps1 -Down         # 停止

# 開発起動（scripts/ から実行）
.\scripts\debug.ps1               # 全サービスをホットリロードで起動
.\scripts\debug.ps1 -Logs         # 起動後にログをフォロー
.\scripts\debug.ps1 -Down         # 停止
```

---

## 12. モジュール依存関係

```
main.py (root wrapper)
  └─ backend.main
       ├─ backend.config
       ├─ backend.analyzer
       │    └─ backend.config（IQR FACTOR 参照）
       ├─ backend.generate_sample_data
       ├─ backend.llm_client
       │    └─ ollama（外部ライブラリ）
       └─ backend.report_generator

backend.api (FastAPI)
  ├─ backend.config
  ├─ backend.analyzer
  └─ backend.llm_client

backend.report_generator
  └─ （標準ライブラリのみ: os, datetime）

backend.generate_sample_data
  └─ （標準ライブラリ + pandas, numpy）
```

---

*このドキュメントは [makeTestreport](https://github.com/hide2064/makeTestreport) プロジェクトの設計書です。*
