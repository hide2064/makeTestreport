# Excel エクスポート機能 設計書

**日付**: 2026-04-11  
**対象リポジトリ**: makeTestreport  
**ステータス**: 承認済み

---

## 概要

分析完了後の結果（統計サマリー・グラフ画像・LLM考察）を1枚の Excel シートにまとめてダウンロードできる機能を追加する。

---

## 要件

- **含めるコンテンツ**: データ概要 / 統計サマリー / Band別TX Power表 / グラフ画像（全選択分）/ LLM考察テキスト
- **シート構成**: 1シートに縦並び
- **トリガー**: フロントエンドのボタン（`GET /api/jobs/{job_id}/export` を呼び出す）

---

## アーキテクチャ

```
フロント (AnalysisResult.vue)
  └─ 「Excelダウンロード」ボタン
       │  GET /api/jobs/{job_id}/export
       ▼
バックエンド (api.py)
  └─ export_job() エンドポイント
       │  _jobs[job_id].result を参照（再計算なし）
       ▼
  backend/excel_exporter.py（新規モジュール）
  └─ build_excel(result: dict) → BytesIO
       │  openpyxl で 1シート構成
       ▼
  StreamingResponse(.xlsx) → ブラウザがダウンロード
```

### 設計上のポイント

- **再計算なし**: `_jobs` に保持済みの分析結果を使いまわす（追加のLLM呼び出し・分析処理なし）
- **関心の分離**: Excel生成ロジックは `backend/excel_exporter.py` に独立させ、`api.py` の肥大化を防ぐ
- **依存追加**: `openpyxl`（Excel生成）・`Pillow`（グラフ画像埋め込み）を `requirements.txt` に追加

---

## Excelシート構成

| 行 | 内容 |
|---|---|
| 1 | タイトル「MT8821C 無線測定分析レポート」（太字・結合セル） |
| 2 | 出力日時 |
| 3 | 空行 |
| 4〜 | **データ概要**（`df_summary` テキストを行分割して貼付） |
| +1 | 空行 |
| +1〜 | **統計サマリー** ヘッダー行 + 各メトリクス行（TX Power / OBW / Error Rate × 平均・標準偏差・最小・最大・中央値・異常値数） |
| +1 | 空行 |
| +1〜 | **Band別TX Power** 表（Band / 平均 / 標準偏差 / 最小 / 最大） |
| +1 | 空行 |
| +1〜 | **グラフ**（各グラフラベルを上に、画像を縦に並べて埋め込み） |
| +1〜 | **LLM考察**（Markdownをプレーンテキスト化してセルに貼付） |

### スタイル仕様

- ヘッダー行: 背景色薄グレー（`D9D9D9`）・太字
- 列幅: 内容に合わせて自動調整（最大60文字でキャップ）
- ファイル名: `analysis_report_YYYYMMDD_HHMMSS.xlsx`

---

## APIエンドポイント

### `GET /api/jobs/{job_id}/export`

| 条件 | レスポンス |
|---|---|
| `job_id` が存在しない | 404 Not Found |
| `status` が `"done"` 以外 | 400 Bad Request（分析完了前はエクスポート不可） |
| 正常 | `StreamingResponse`（`.xlsx` バイナリ） |

**レスポンスヘッダー**:
```
Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet
Content-Disposition: attachment; filename="analysis_report_YYYYMMDD_HHMMSS.xlsx"
```

---

## フロントエンド変更

### App.vue
- `job_id` を `AnalysisResult.vue` へ props として渡す（現状渡していないため追加）

### AnalysisResult.vue
- 結果セクションのタイトル行右側に「Excelダウンロード」ボタンを追加
- クリック時の処理:
  1. `fetch(`/api/jobs/${jobId}/export`)`
  2. レスポンスを `Blob` として受け取る
  3. 一時 `<a>` 要素を生成して `click()` → ブラウザのダウンロードダイアログを起動
  4. ダウンロード中はボタンを無効化・ローディング表示

---

## 変更ファイル一覧

| ファイル | 変更種別 | 内容 |
|---|---|---|
| `backend/excel_exporter.py` | **新規** | `build_excel(result)` 関数の実装 |
| `backend/api.py` | 変更 | `GET /api/jobs/{job_id}/export` エンドポイント追加・`openpyxl`/`Pillow` import追加 |
| `requirements.txt` | 変更 | `openpyxl`・`Pillow` を追加 |
| `frontend/src/App.vue` | 変更 | `job_id` を `AnalysisResult` へ props で渡す |
| `frontend/src/components/AnalysisResult.vue` | 変更 | ダウンロードボタン追加・ダウンロード処理実装 |

---

## エラーハンドリング

- エンドポイント側: `job_id` 未存在→404、未完了→400
- フロントエンド側: `fetch` 失敗時はアラートまたはコンソールエラーを表示
- Excel生成失敗（グラフ画像デコードエラー等）: 500 Internal Server Error を返す

---

## 非対応事項（スコープ外）

- 複数シート構成（今回は1シート固定）
- Markdownの書式をExcelセルの書式（太字・リスト）に変換（プレーンテキスト化のみ）
- CLIツール（`main.py`）へのExcelエクスポート対応
