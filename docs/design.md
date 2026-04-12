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
8. [Pass/Fail 判定仕様](#8-passfail-判定仕様)
9. [グラフ種別一覧](#9-グラフ種別一覧)
10. [設定値一覧](#10-設定値一覧)
11. [異常値検出アルゴリズム（IQR 法）](#11-異常値検出アルゴリズムiqr-法)
12. [Docker 構成](#12-docker-構成)
13. [モジュール依存関係](#13-モジュール依存関係)

---

## 1. システム概要

Anritsu MT8821C 無線機測定器が出力する CSV データを読み込み、統計分析・グラフ生成・
Local LLM（Ollama）による技術考察レポートを自動生成するツール。

LTE 5 バンド（Band1 / Band3 / Band7 / Band21 / Band28）の TX Power 測定に特化し、
Combination（同時起動 APL）ごとの Pass/Fail 判定を自動算出する。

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
│   ├── generate_sample_data.py# MT8821C 形式のサンプル CSV 生成（LTE のみ・異常値挿入済み）
│   ├── analyzer.py            # CSV 読み込み・IQR 異常値検出・Pass/Fail 判定・グラフ生成 5 種
│   ├── llm_client.py          # Ollama への問い合わせ・プロンプト構築
│   ├── report_generator.py    # Markdown レポート生成（CLI 専用）
│   ├── excel_exporter.py      # Excel レポート生成（Web API の Export 機能）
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
    ├── tx_power_by_mode.png
    └── sample_data_01.csv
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
│  │  analyzer.py ─── IQR 異常値検出・Pass/Fail 判定     │  │
│  │             └──  グラフ生成 5 種（PNG / BytesIO）   │  │
│  │  llm_client.py ─ プロンプト構築・Ollama 呼び出し    │  │
│  │  report_generator.py ─ Markdown レポート生成       │  │
│  │  excel_exporter.py ── Excel レポート生成            │  │
│  │  config.py ─── 設定値（IQR倍率・LLMモデル等）       │  │
│  └────────────────────────────────────────────────────┘  │
└──────────────────────────────┬──────────────────────────┘
                               │ HTTP (ollama Python ライブラリ)
                               │ OLLAMA_HOST 環境変数で接続先切替
┌──────────────────────────────▼──────────────────────────┐
│                   Ollama (Local LLM)                     │
│   gemma4:e4b / qwen3:8b / mistral 等                     │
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
        Gen->>FS: output/sample_data_01.csv 保存
        Gen-->>Main: DataFrame（200件・LTE のみ・異常値挿入済み）
    end

    Main->>Ana: compute_statistics(df, iqr_factor=1.5)
    Note over Ana: TX Power 全体・Band 別・Mode 別の<br/>平均・標準偏差・IQR 異常値を算出<br/>+ compute_passfall() で Pass/Fail 判定
    Ana-->>Main: stats dict

    Main->>Ana: plot_tx_power_boxplot(df, path)
    Ana->>FS: output/tx_power_boxplot.png 保存
    Main->>Ana: plot_tx_power_by_mode(df, path)
    Ana->>FS: output/tx_power_by_mode.png 保存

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
    Note over Ana: TX Power 統計 + compute_passfall()<br/>Band × Combination の Pass/Fail 判定
    Ana-->>BG: stats dict

    BG->>Ana: _generate_charts(df, chart_ids)
    Note over Ana: passfall_combination は Band 数分<br/>個別フルサイズグラフを生成する
    Ana-->>BG: image_base64 リスト（Band 数に応じて可変）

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

Ollama にインストール済みのモデル一覧を返す。推奨モデルリストにインストール状態を付加する。

**レスポンス:**
```json
{
  "models": [
    {"name": "gemma4:e4b", "description": "デフォルト推奨...", "installed": true},
    {"name": "qwen3:8b",   "description": "日本語高品質...",   "installed": false}
  ],
  "default": "gemma4:e4b",
  "warning": null
}
```

---

### POST /api/models/pull

指定モデルのダウンロード（ollama pull）をバックグラウンドで開始する。

**リクエスト (form):** `model=gemma4:e4b`

**レスポンス:** `{"pull_job_id": "xxxxxxxx-..."}`

ポーリング: `GET /api/models/pull/{pull_job_id}` → `{"status": "pulling"|"done"|"error", "model": "..."}`

---

### GET /api/chart-types

選択可能なグラフ種別の一覧を返す。

**レスポンス:**
```json
[
  {"id": "passfall_combination", "label": "Combination Pass/Fail 判定（Band 別）", "description": "...", "default": "true"},
  {"id": "outlier_highlight",    "label": "外れ値ハイライト（Band 別）",           "description": "...", "default": "true"},
  {"id": "boxplot_tx_power",     "label": "TX Power 箱ひげ図（Band 別）",          "description": "...", "default": "false"},
  {"id": "boxplot_tx_mode",      "label": "TX Power Mode 別比較",                  "description": "...", "default": "false"},
  {"id": "scatter_channel_tx",   "label": "Channel vs TX Power 散布図",            "description": "...", "default": "false"}
]
```

---

### POST /api/analyze（非同期）

分析ジョブを開始し、`job_id` を返す。

**リクエスト（multipart/form-data）:**

| フィールド | 型 | 必須 | デフォルト | 説明 |
|---|---|---|---|---|
| `file` | File | Yes | — | CSV または Excel |
| `model` | string | No | `gemma4:e4b` | Ollama モデル名 |
| `charts` | string | No | `passfall_combination,outlier_highlight` | グラフ ID をカンマ区切り |
| `extra_prompt` | string | No | `""` | 追加分析の視点 |
| `skip_llm` | bool | No | `false` | LLM 考察をスキップ |

**レスポンス:**
```json
{"job_id": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"}
```

---

### GET /api/jobs/{job_id}

ジョブの状態と結果を返す。

**レスポンス（処理中）:**
```json
{"status": "processing", "progress": "LLM 考察中 (モデル: gemma4:e4b)...", "result": null, "error": null}
```

**レスポンス（完了）:**
```json
{
  "status": "done",
  "progress": "完了",
  "result": {
    "df_summary": "- 総測定件数: 200 件\n- ...",
    "statistics": {
      "tx_power": {
        "mean": -98.5, "std": 1.2, "min": -100.0, "max": -94.5, "median": -98.7,
        "outlier_count": 4, "outlier_values": [-94.5, -94.8]
      },
      "tx_power_by_band": {
        "Band1":  {"mean": -98.4, "std": 1.1, "min": -100.0, "max": -95.0},
        "Band3":  {"mean": -98.6, "std": 1.3, "min": -100.0, "max": -94.5}
      },
      "tx_power_by_mode": {
        "0":   {"mean": -98.5, "std": 1.2, "min": -100.0, "max": -94.8},
        "Max": {"mean": -98.4, "std": 1.1, "min": -100.0, "max": -94.5}
      },
      "combination_counts": {"LCDOn": 45, "Flash": 30},
      "no_combination_count": 60,
      "passfall_by_band": {
        "Band1": {
          "LCDOn": {
            "avg": -98.2, "lcdoff_avg": -98.8, "diff": 0.6,
            "threshold": 3.0, "result": "Pass", "n": 12
          }
        }
      }
    },
    "charts": [
      {"id": "passfall_combination_Band1", "label": "Pass/Fail: Band1", "image_base64": "iVBOR..."},
      {"id": "passfall_combination_Band3", "label": "Pass/Fail: Band3", "image_base64": "iVBOR..."}
    ],
    "llm_analysis": "## 考察\n..."
  },
  "error": null
}
```

---

### GET /api/jobs/{job_id}/export

完了した分析ジョブの結果を Excel ファイルとしてダウンロードする。

**レスポンス:** `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`

---

### POST /api/analyze/sync（同期）

分析を同期実行して結果を直接返す（外部ツール向け）。

レスポンス構造は `GET /api/jobs/{id}` の `result` フィールドと同一。

**curl 呼び出し例:**
```bash
curl -X POST http://localhost:8000/api/analyze/sync \
  -F "file=@measurement.csv" \
  -F "model=gemma4:e4b" \
  -F "charts=passfall_combination,outlier_highlight" \
  -F "extra_prompt=Band7 の特異傾向を重点的に分析してください" \
  -F "skip_llm=false"
```

---

## 7. データ仕様

### 入力 CSV カラム

| カラム | 型 | 説明 | 例 |
|---|---|---|---|
| `datetime` | str / datetime | 試験日時 | `2024-01-15 10:30:00` |
| `type` | str | 周波数種別（LTE のみ） | `LTE` |
| `band` | str | バンド名 | `Band1`, `Band3`, `Band7`, `Band21`, `Band28` |
| `channel` | int | EARFCN チャネル番号（3GPP TS 36.101 準拠） | `100`, `1500` |
| `tx_power` | float | 送信電力 (dBm)。-75 dBm から開始し -100 dBm 付近まで低下 | `-98.5` |
| `tx_power_mode` | str | 送信電力モード | `0` / `Max` |
| `combination` | str | 同時起動 APL 名（1 件のみ or 空文字） | `LCDoff`, `Flash`, `""` |

### Combination（同時起動 APL）一覧

| APL 名 | 種別 | Pass/Fail 閾値 |
|---|---|---|
| `LCDoff` | 基準値（ベースライン） | — |
| `LCDOn` | 通常 | +3 dBm |
| `Flash` | 通常 | +3 dBm |
| `Vibrate` | 通常 | +3 dBm |
| `Music` | 通常 | +3 dBm |
| `Main Camera-Rec` | Camera 系 | +5 dBm |
| `Sub Camera-Rec` | Camera 系 | +5 dBm |

### Band と EARFCN チャネル番号（LTE）

| Band | 周波数帯 | EARFCN 範囲（例） |
|---|---|---|
| Band1 | 2.1 GHz | 18, 100, 200, 300, 400, 500, 599 |
| Band3 | 1.8 GHz | 1200, 1350, 1500, 1650, 1800, 1949 |
| Band7 | 2.6 GHz | 2750, 2900, 3050, 3200, 3350, 3449 |
| Band21 | 1.5 GHz | 1475, 1500, 1525, 1550, 1575 |
| Band28 | 700 MHz | 9210, 9300, 9435, 9550, 9659 |

---

## 8. Pass/Fail 判定仕様

### 試験方法

Anritsu MT8821C を使用し、TX Power を -75 dBm から徐々に低下させ、
端末応答が消失した時点（-100 dBm 前後）までの値をアンテナ性能値として評価する。

### 判定ロジック（`compute_passfall` in `analyzer.py`）

```
1. Band ごとに LCDOff の平均 TX Power を基準値 (baseline) とする
2. 同一 Band の他 Combination の平均 TX Power との差分を計算
   差分 = 対象Combination 平均 - LCDOff 平均
3. 差分が閾値以内 → Pass、超過 → NG
```

| Combination 種別 | 閾値 | 理由 |
|---|---|---|
| 通常 APL | 差分 ≤ +3 dBm → Pass | 標準アンテナ性能許容値 |
| Camera 系 APL | 差分 ≤ +5 dBm → Pass | 端末内振動・消費電力増加を許容 |

### 判定結果の構造（`passfall_by_band`）

```python
{
  "Band1": {
    "LCDOn": {
      "avg":        float,   # 対象Combination の平均 TX Power (dBm)
      "lcdoff_avg": float,   # LCDOff の平均 TX Power・基準値 (dBm)
      "diff":       float,   # 差分 = avg - lcdoff_avg (dBm)
      "threshold":  float,   # 適用した閾値（3.0 or 5.0）
      "result":     str,     # "Pass" または "NG"
      "n":          int,     # 対象 Combination のデータ件数
    },
    ...
  },
  ...
}
```

LCDOff データが存在しない Band はスキップする。

---

## 9. グラフ種別一覧

### チャート選択肢

| ID | 関数名（analyzer.py） | 説明 | デフォルト選択 |
|---|---|---|---|
| `passfall_combination` | `plot_passfall_band` × Band 数 | Combination Pass/Fail 棒グラフ（Band ごとに個別フルサイズ） | Yes |
| `outlier_highlight` | `plot_outlier_highlight` | IQR 外れ値を赤ダイヤモンドでハイライト（Band 別散布図） | Yes |
| `boxplot_tx_power` | `plot_tx_power_boxplot` | Band 別 TX Power 箱ひげ図 | No |
| `boxplot_tx_mode` | `plot_tx_power_by_mode` | TX Power Mode 別比較（0 vs Max） | No |
| `scatter_channel_tx` | `plot_scatter_channel_tx` | Channel vs TX Power 散布図（Band 別カラー） | No |

### `passfall_combination` の特例動作

`passfall_combination` を選択した場合、`_generate_charts()` は Band 数分の個別チャートを生成する。
チャートの `id` は `passfall_combination_{Band名}` 形式になる。

```
入力: chart_id = "passfall_combination"
出力: [
  {"id": "passfall_combination_Band1",  "label": "Pass/Fail: Band1",  ...},
  {"id": "passfall_combination_Band3",  "label": "Pass/Fail: Band3",  ...},
  {"id": "passfall_combination_Band7",  "label": "Pass/Fail: Band7",  ...},
  {"id": "passfall_combination_Band21", "label": "Pass/Fail: Band21", ...},
  {"id": "passfall_combination_Band28", "label": "Pass/Fail: Band28", ...},
]
```

### グラフ出力のデュアルモード設計

すべての描画関数は `output: str | io.IOBase` を受け取る。

```
出力先が文字列（str）の場合  → ファイルパスとして PNG を保存（CLI 用途）
出力先が BytesIO の場合     → メモリ上に PNG を書き込み（Web API 用途）
                              → api.py で base64 エンコードしてレスポンスに含める
```

この設計により、CLI と Web API で同じ描画関数を共用できる。

---

## 10. 設定値一覧

`backend/config.py` にすべての設定値を集約している。値を変更する場合はこのファイルのみ編集する。

| 定数名 | デフォルト値 | 説明 |
|---|---|---|
| `ANOMALY_IQR_FACTOR` | `1.5` | IQR 法の倍率（低いほど厳しく検出） |
| `LLM_MODEL` | `"gemma4:e4b"` | デフォルト Ollama モデル名 |
| `LLM_TEMPERATURE` | `0.3` | LLM 生成温度（低いほど安定・再現性高） |
| `OUTPUT_DIR` | `"output"` | CLI 出力ディレクトリ |
| `REPORT_FILENAME` | `"report.md"` | レポートファイル名 |
| `GRAPH_BOX_FILENAME` | `"tx_power_boxplot.png"` | Band 別箱ひげ図ファイル名 |
| `GRAPH_MODE_FILENAME` | `"tx_power_by_mode.png"` | Mode 別箱ひげ図ファイル名 |
| `SAMPLE_CSV_FILENAME` | `"sample_data.csv"` | 自動生成サンプルデータ名 |

### 推奨 LLM モデル

| モデル | 特徴 |
|---|---|
| `gemma4:e4b` | **デフォルト**。量子化版で軽量高速・多言語対応。本ツールとの相性良好 |
| `gemma4` | gemma4 フルサイズ。より高精度だが要スペック |
| `qwen3:8b` | 日本語技術文書の品質が高い。**推奨 Qwen**（バランス重視） |
| `qwen3:14b` | qwen3 高精度版。VRAM に余裕がある場合に推奨 |
| `qwen2.5:7b` | 軽量 Qwen。速度優先かつ日本語品質を求める場合 |
| `mistral` | 軽量・高速。速度優先の場合 |

---

## 11. 異常値検出アルゴリズム（IQR 法）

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

## 12. Docker 構成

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

## 13. モジュール依存関係

```
main.py (root wrapper)
  └─ backend.main
       ├─ backend.config
       ├─ backend.analyzer
       ├─ backend.generate_sample_data
       ├─ backend.llm_client
       │    └─ ollama（外部ライブラリ）
       └─ backend.report_generator

backend.api (FastAPI)
  ├─ backend.config
  ├─ backend.analyzer
  │    ├─ compute_statistics
  │    ├─ compute_passfall
  │    ├─ plot_passfall_band        ← passfall_combination 用（Band ごと個別グラフ）
  │    ├─ plot_passfall_combination ← CLI / フォールバック用（全 Band 一括）
  │    ├─ plot_outlier_highlight
  │    ├─ plot_tx_power_boxplot
  │    ├─ plot_tx_power_by_mode
  │    └─ plot_scatter_channel_tx
  ├─ backend.llm_client
  └─ backend.excel_exporter         ← Excel エクスポート（Export ボタン）

backend.report_generator
  └─ （標準ライブラリのみ: os, datetime）

backend.generate_sample_data
  └─ （標準ライブラリ + pandas, numpy）
```

---

*このドキュメントは makeTestreport プロジェクトの設計書です。*
