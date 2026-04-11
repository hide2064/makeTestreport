# Excel エクスポート機能 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 分析完了後の結果（統計・グラフ画像・LLM考察）を1枚のExcelシートにまとめてダウンロードできる機能を追加する。

**Architecture:** バックエンドで `openpyxl` + `Pillow` を使いExcelを生成し `StreamingResponse` で返す。フロントエンドはボタンクリックで `GET /api/jobs/{job_id}/export` を呼び出し、Blobとして受け取ってブラウザダウンロードを起動する。

**Tech Stack:** Python / openpyxl / Pillow / FastAPI StreamingResponse / Vue 3 Composition API

---

## ファイル構成

| ファイル | 変更種別 | 内容 |
|---|---|---|
| `requirements.txt` | 変更 | `Pillow` を追加（`openpyxl` はすでに存在） |
| `backend/excel_exporter.py` | **新規** | `build_excel(result: dict) -> BytesIO` の実装 |
| `backend/api.py` | 変更 | `GET /api/jobs/{job_id}/export` エンドポイント追加 |
| `tests/__init__.py` | **新規** | テストパッケージ初期化（空ファイル） |
| `tests/test_excel_exporter.py` | **新規** | `build_excel` のユニットテスト |
| `tests/test_api_export.py` | **新規** | エクスポートエンドポイントの統合テスト |
| `frontend/src/App.vue` | 変更 | `jobId` ref を追加し `AnalysisResult` へ props として渡す |
| `frontend/src/components/AnalysisResult.vue` | 変更 | `jobId` prop 追加・ダウンロードボタン追加・ダウンロード処理実装 |

---

## Task 1: `Pillow` を `requirements.txt` に追加

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1: `Pillow` を追加する**

`requirements.txt` の `openpyxl` 行の直後に追記する:

```
# Excel ファイル読み込み対応
openpyxl>=3.1.0
Pillow>=10.0.0
```

- [ ] **Step 2: インストール確認**

```bash
pip install -r requirements.txt
```

Expected: `Pillow` がインストールされ、エラーなし。

- [ ] **Step 3: コミット**

```bash
git add requirements.txt
git commit -m "chore: Pillow を requirements.txt に追加（Excelグラフ埋め込み用）"
```

---

## Task 2: `build_excel` のテストを書く（TDD: 失敗確認）

**Files:**
- Create: `tests/__init__.py`
- Create: `tests/test_excel_exporter.py`

- [ ] **Step 1: テストパッケージを作成する**

`tests/__init__.py` を空ファイルで作成する:

```python
```

- [ ] **Step 2: テストファイルを作成する**

`tests/test_excel_exporter.py` を作成する:

```python
import base64
import io

import openpyxl
import pytest
from PIL import Image as PILImage


# ── テスト用フィクスチャ ──────────────────────────────────────────────────

def _make_png_base64(width: int = 100, height: int = 100) -> str:
    """テスト用の PNG 画像を base64 エンコードして返す。"""
    img = PILImage.new("RGB", (width, height), color=(0, 128, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


SAMPLE_RESULT = {
    "df_summary": (
        "- 総測定件数: 100 件\n"
        "- 測定期間: 2024-01-01 00:00 〜 2024-01-02 00:00\n"
        "- 周波数種別: LTE\n"
        "- Band: Band1, Band3"
    ),
    "statistics": {
        "tx_power": {
            "mean": 23.5, "std": 1.2, "min": 20.0,
            "max": 26.0, "median": 23.4, "outlier_count": 2,
        },
        "obw": {
            "mean": 10.0, "std": 0.5, "min": 9.0,
            "max": 11.0, "median": 10.0, "outlier_count": 0,
        },
        "error_rate": {
            "mean": 0.01, "std": 0.002, "min": 0.0,
            "max": 0.05, "median": 0.01, "outlier_count": 1,
        },
        "tx_power_by_band": {
            "Band1": {"mean": 24.0, "std": 1.0, "min": 21.0, "max": 26.0},
            "Band3": {"mean": 23.0, "std": 1.4, "min": 20.0, "max": 25.5},
        },
    },
    "charts": [],
    "llm_analysis": "# 考察\n\n**Band1** の TX Power は正常範囲内です。",
}


# ── テストケース ──────────────────────────────────────────────────────────

def test_build_excel_returns_valid_xlsx():
    """build_excel が openpyxl で開ける有効な .xlsx を返す。"""
    from backend.excel_exporter import build_excel

    buf = build_excel(SAMPLE_RESULT)
    assert isinstance(buf, io.BytesIO)

    wb = openpyxl.load_workbook(buf)
    assert len(wb.sheetnames) == 1


def test_build_excel_sheet_has_title():
    """1行目にレポートタイトルが含まれる。"""
    from backend.excel_exporter import build_excel

    buf = build_excel(SAMPLE_RESULT)
    wb = openpyxl.load_workbook(buf)
    ws = wb.active

    # A1 のセル値（結合セルの場合は先頭セルが値を持つ）
    assert "MT8821C" in str(ws["A1"].value)


def test_build_excel_contains_statistics():
    """統計サマリーのメトリクス名がシートに含まれる。"""
    from backend.excel_exporter import build_excel

    buf = build_excel(SAMPLE_RESULT)
    wb = openpyxl.load_workbook(buf)
    ws = wb.active

    all_values = [str(cell.value) for row in ws.iter_rows() for cell in row if cell.value]
    assert any("TX Power" in v for v in all_values)
    assert any("OBW" in v for v in all_values)
    assert any("Error Rate" in v for v in all_values)


def test_build_excel_contains_band_data():
    """Band別 TX Power のバンド名がシートに含まれる。"""
    from backend.excel_exporter import build_excel

    buf = build_excel(SAMPLE_RESULT)
    wb = openpyxl.load_workbook(buf)
    ws = wb.active

    all_values = [str(cell.value) for row in ws.iter_rows() for cell in row if cell.value]
    assert any("Band1" in v for v in all_values)
    assert any("Band3" in v for v in all_values)


def test_build_excel_contains_llm_analysis():
    """LLM 考察テキスト（Markdown除去済み）がシートに含まれる。"""
    from backend.excel_exporter import build_excel

    buf = build_excel(SAMPLE_RESULT)
    wb = openpyxl.load_workbook(buf)
    ws = wb.active

    all_values = [str(cell.value) for row in ws.iter_rows() for cell in row if cell.value]
    # Markdown の # や ** は除去されているが "考察" は残る
    assert any("考察" in v for v in all_values)


def test_build_excel_with_chart_embeds_image():
    """charts にデータがある場合、シートに画像が埋め込まれる。"""
    from backend.excel_exporter import build_excel

    result_with_chart = {
        **SAMPLE_RESULT,
        "charts": [
            {
                "id": "boxplot_tx_power",
                "label": "TX Power 箱ひげ図",
                "image_base64": _make_png_base64(400, 300),
            }
        ],
    }
    buf = build_excel(result_with_chart)
    wb = openpyxl.load_workbook(buf)
    ws = wb.active

    assert len(ws._images) == 1


def test_build_excel_empty_charts():
    """charts が空リストでも正常に動作する。"""
    from backend.excel_exporter import build_excel

    result_no_chart = {**SAMPLE_RESULT, "charts": []}
    buf = build_excel(result_no_chart)
    wb = openpyxl.load_workbook(buf)
    ws = wb.active

    assert len(ws._images) == 0
```

- [ ] **Step 3: テストが失敗することを確認する（モジュール未存在）**

```bash
cd c:/work/makeTestreport
python -m pytest tests/test_excel_exporter.py -v 2>&1 | head -30
```

Expected: `ModuleNotFoundError: No module named 'backend.excel_exporter'` のようなエラーで FAIL。

---

## Task 3: `backend/excel_exporter.py` を実装してテストを通す

**Files:**
- Create: `backend/excel_exporter.py`

- [ ] **Step 1: `backend/excel_exporter.py` を作成する**

```python
# =============================================================================
# backend/excel_exporter.py  ―  分析結果を Excel (.xlsx) に変換する
#
# 公開 API:
#   build_excel(result: dict) -> io.BytesIO
#
# result dict の構造:
#   {
#     "df_summary":   str,
#     "statistics":   {
#       "tx_power":        {mean, std, min, max, median, outlier_count},
#       "obw":             {mean, std, min, max, median, outlier_count},
#       "error_rate":      {mean, std, min, max, median, outlier_count},
#       "tx_power_by_band": {band_name: {mean, std, min, max}},
#     },
#     "charts":       [{"id": str, "label": str, "image_base64": str}, ...],
#     "llm_analysis": str,  # Markdown テキスト
#   }
# =============================================================================

import base64
import io
import re
from datetime import datetime

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font, PatternFill
from PIL import Image as PILImage

_HEADER_FILL = PatternFill("solid", fgColor="D9D9D9")
_HEADER_FONT = Font(bold=True)
_TITLE_FONT  = Font(bold=True, size=14)


def build_excel(result: dict) -> io.BytesIO:
    """
    分析結果を受け取り、1シート構成の Excel ファイルを BytesIO で返す。

    シート構成（縦順）:
      1. タイトル行・出力日時
      2. データ概要 (df_summary)
      3. 統計サマリー（TX Power / OBW / Error Rate）
      4. Band別 TX Power 表
      5. グラフ画像（各ラベル + 埋め込み画像）
      6. LLM 考察（Markdown をプレーンテキスト化）

    Parameters
    ----------
    result : _execute_analysis() が返す dict

    Returns
    -------
    io.BytesIO : xlsx バイナリを格納したバッファ（seek 済み）
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "分析レポート"

    row = _write_header(ws, 1)
    row = _write_summary(ws, row, result.get("df_summary", ""))
    row = _write_statistics(ws, row, result.get("statistics", {}))
    row = _write_charts(ws, row, result.get("charts", []))
    _write_llm(ws, row, result.get("llm_analysis", ""))

    _adjust_column_widths(ws)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


# =============================================================================
# セクション書き込み関数（各関数は次の開始行番号を返す）
# =============================================================================

def _write_header(ws, row: int) -> int:
    """タイトル行と出力日時を書き込む。"""
    ws.merge_cells(f"A{row}:H{row}")
    ws[f"A{row}"] = "MT8821C 無線測定分析レポート"
    ws[f"A{row}"].font = _TITLE_FONT
    row += 1

    ws[f"A{row}"] = f"出力日時: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    row += 2  # +1 行空白

    return row


def _write_summary(ws, row: int, df_summary: str) -> int:
    """データ概要セクションを書き込む。"""
    ws[f"A{row}"] = "【データ概要】"
    ws[f"A{row}"].font = _HEADER_FONT
    row += 1

    for line in df_summary.splitlines():
        ws[f"A{row}"] = line
        row += 1

    row += 1  # 空白行
    return row


def _write_statistics(ws, row: int, stats: dict) -> int:
    """統計サマリーと Band別TX Power 表を書き込む。"""
    # ── 統計サマリー ─────────────────────────────────────────────────────
    ws[f"A{row}"] = "【統計サマリー】"
    ws[f"A{row}"].font = _HEADER_FONT
    row += 1

    headers = ["メトリクス", "単位", "平均", "標準偏差", "最小値", "最大値", "中央値", "異常値数"]
    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col_idx, value=h)
        cell.font  = _HEADER_FONT
        cell.fill  = _HEADER_FILL
    row += 1

    metrics = [
        ("TX Power",   "dBm", stats.get("tx_power",   {})),
        ("OBW",        "MHz", stats.get("obw",        {})),
        ("Error Rate", "%",   stats.get("error_rate", {})),
    ]
    for label, unit, data in metrics:
        ws.cell(row=row, column=1, value=label)
        ws.cell(row=row, column=2, value=unit)
        ws.cell(row=row, column=3, value=data.get("mean"))
        ws.cell(row=row, column=4, value=data.get("std"))
        ws.cell(row=row, column=5, value=data.get("min"))
        ws.cell(row=row, column=6, value=data.get("max"))
        ws.cell(row=row, column=7, value=data.get("median"))
        ws.cell(row=row, column=8, value=data.get("outlier_count"))
        row += 1

    row += 1  # 空白行

    # ── Band別 TX Power 表 ──────────────────────────────────────────────
    ws[f"A{row}"] = "【Band別 TX Power (dBm)】"
    ws[f"A{row}"].font = _HEADER_FONT
    row += 1

    band_headers = ["Band", "平均", "標準偏差", "最小値", "最大値"]
    for col_idx, h in enumerate(band_headers, 1):
        cell = ws.cell(row=row, column=col_idx, value=h)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
    row += 1

    for band, s in stats.get("tx_power_by_band", {}).items():
        ws.cell(row=row, column=1, value=band)
        ws.cell(row=row, column=2, value=s.get("mean"))
        ws.cell(row=row, column=3, value=s.get("std"))
        ws.cell(row=row, column=4, value=s.get("min"))
        ws.cell(row=row, column=5, value=s.get("max"))
        row += 1

    row += 1  # 空白行
    return row


def _write_charts(ws, row: int, charts: list) -> int:
    """グラフ画像を縦に並べて埋め込む。"""
    if not charts:
        return row

    ws[f"A{row}"] = "【グラフ】"
    ws[f"A{row}"].font = _HEADER_FONT
    row += 1

    for chart in charts:
        # ラベル行
        ws[f"A{row}"] = chart.get("label", "")
        ws[f"A{row}"].font = Font(bold=True)
        row += 1

        # 画像デコード・リサイズ（横幅 800px 上限）
        img_bytes = base64.b64decode(chart["image_base64"])
        pil_img   = PILImage.open(io.BytesIO(img_bytes))
        max_width = 800
        if pil_img.width > max_width:
            ratio   = max_width / pil_img.width
            new_h   = int(pil_img.height * ratio)
            pil_img = pil_img.resize((max_width, new_h), PILImage.LANCZOS)

        # PNG として BytesIO に書き出し
        img_buf = io.BytesIO()
        pil_img.save(img_buf, format="PNG")
        img_buf.seek(0)

        # openpyxl に埋め込む
        xl_img = XLImage(img_buf)
        ws.add_image(xl_img, f"A{row}")

        # 画像が占める行数を確保（1行の高さ ≒ 15px として計算）
        rows_needed = max(1, pil_img.height // 15)
        row += rows_needed + 1  # +1 は画像下の余白

    return row


def _write_llm(ws, row: int, llm_text: str) -> None:
    """LLM 考察を Markdown 記号除去のうえ書き込む。"""
    ws[f"A{row}"] = "【LLM考察】"
    ws[f"A{row}"].font = _HEADER_FONT
    row += 1

    # Markdown 記号（# * ` _ ~ > - の連続）を除去
    plain = re.sub(r"[#*`_~>]+", "", llm_text).strip()
    cell  = ws[f"A{row}"]
    cell.value     = plain
    cell.alignment = Alignment(wrap_text=True)


def _adjust_column_widths(ws) -> None:
    """各列の幅をコンテンツ長に合わせて調整する（最大 60 文字）。"""
    for col in ws.columns:
        max_len    = 0
        col_letter = col[0].column_letter
        for cell in col:
            if cell.value:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = min(max_len + 2, 60)
```

- [ ] **Step 2: テストを実行してすべて PASS することを確認する**

```bash
cd c:/work/makeTestreport
python -m pytest tests/test_excel_exporter.py -v
```

Expected（全 6 件 PASS）:
```
PASSED tests/test_excel_exporter.py::test_build_excel_returns_valid_xlsx
PASSED tests/test_excel_exporter.py::test_build_excel_sheet_has_title
PASSED tests/test_excel_exporter.py::test_build_excel_contains_statistics
PASSED tests/test_excel_exporter.py::test_build_excel_contains_band_data
PASSED tests/test_excel_exporter.py::test_build_excel_contains_llm_analysis
PASSED tests/test_excel_exporter.py::test_build_excel_with_chart_embeds_image
PASSED tests/test_excel_exporter.py::test_build_excel_empty_charts
```

- [ ] **Step 3: コミット**

```bash
git add backend/excel_exporter.py tests/__init__.py tests/test_excel_exporter.py
git commit -m "feat: Excel エクスポートモジュール (excel_exporter.py) を追加"
```

---

## Task 4: FastAPI エンドポイントのテストを書く（TDD: 失敗確認）

**Files:**
- Create: `tests/test_api_export.py`

- [ ] **Step 1: `tests/test_api_export.py` を作成する**

```python
import base64
import io

import openpyxl
import pytest
from fastapi.testclient import TestClient
from PIL import Image as PILImage

from backend.api import _jobs, app

client = TestClient(app)


def _make_png_base64(width: int = 100, height: int = 100) -> str:
    img = PILImage.new("RGB", (width, height), color=(200, 200, 200))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


SAMPLE_RESULT = {
    "df_summary": "- 総測定件数: 50 件\n- 測定期間: 2024-01-01 〜 2024-01-02\n- 周波数種別: LTE\n- Band: Band1",
    "statistics": {
        "tx_power":   {"mean": 23.0, "std": 1.0, "min": 20.0, "max": 25.0, "median": 23.0, "outlier_count": 0},
        "obw":        {"mean": 10.0, "std": 0.3, "min": 9.5,  "max": 10.5, "median": 10.0, "outlier_count": 0},
        "error_rate": {"mean": 0.01, "std": 0.001, "min": 0.0, "max": 0.02, "median": 0.01, "outlier_count": 0},
        "tx_power_by_band": {
            "Band1": {"mean": 23.0, "std": 1.0, "min": 20.0, "max": 25.0},
        },
    },
    "charts": [
        {"id": "boxplot_tx_power", "label": "TX Power 箱ひげ図", "image_base64": _make_png_base64()},
    ],
    "llm_analysis": "# 考察\n正常範囲内です。",
}


@pytest.fixture(autouse=True)
def _clear_jobs():
    """各テスト前後にジョブストアをクリアする。"""
    _jobs.clear()
    yield
    _jobs.clear()


def _register_done_job(job_id: str = "test-job-001") -> str:
    """テスト用の done ジョブを _jobs に直接登録する。"""
    from backend.api import JobStatus
    _jobs[job_id] = JobStatus(status="done", progress="完了", result=SAMPLE_RESULT)
    return job_id


def test_export_returns_xlsx():
    """done ジョブに対して 200 と xlsx を返す。"""
    job_id = _register_done_job()
    res = client.get(f"/api/jobs/{job_id}/export")

    assert res.status_code == 200
    assert "spreadsheetml" in res.headers["content-type"]

    buf = io.BytesIO(res.content)
    wb  = openpyxl.load_workbook(buf)
    assert len(wb.sheetnames) == 1


def test_export_filename_contains_timestamp():
    """Content-Disposition に analysis_report_ プレフィックスのファイル名が含まれる。"""
    job_id = _register_done_job()
    res = client.get(f"/api/jobs/{job_id}/export")

    disposition = res.headers.get("content-disposition", "")
    assert "analysis_report_" in disposition
    assert ".xlsx" in disposition


def test_export_404_for_unknown_job():
    """存在しない job_id で 404 が返る。"""
    res = client.get("/api/jobs/nonexistent-id/export")
    assert res.status_code == 404


def test_export_400_when_not_done():
    """status が processing のジョブに対して 400 が返る。"""
    from backend.api import JobStatus
    _jobs["proc-job"] = JobStatus(status="processing", progress="分析中")

    res = client.get("/api/jobs/proc-job/export")
    assert res.status_code == 400
```

- [ ] **Step 2: テストが失敗することを確認する（エンドポイント未実装）**

```bash
cd c:/work/makeTestreport
python -m pytest tests/test_api_export.py -v 2>&1 | head -30
```

Expected: `test_export_returns_xlsx` などが 404 / 405 で FAIL。

---

## Task 5: `GET /api/jobs/{job_id}/export` エンドポイントを実装する

**Files:**
- Modify: `backend/api.py`

- [ ] **Step 1: `api.py` に import と エンドポイントを追加する**

`api.py` の `get_job` エンドポイントの直後（`analyze_sync` の前）に追記する。

まず import セクションの先頭付近（既存 import の末尾）に追加:

```python
from datetime import datetime

from fastapi.responses import StreamingResponse
```

次に `get_job` 関数の直後に追記:

```python
@app.get("/api/jobs/{job_id}/export", tags=["analysis"])
def export_job(job_id: str) -> StreamingResponse:
    """
    完了した分析ジョブの結果を Excel ファイルとしてダウンロードする。

    Errors:
      404: job_id が存在しない
      400: ジョブが done 状態でない（processing / error / queued）
    """
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail="指定された job_id が見つかりません")

    job = _jobs[job_id]
    if job.status != "done":
        raise HTTPException(
            status_code=400,
            detail=f"分析が完了していません (status: {job.status})",
        )

    from .excel_exporter import build_excel

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename  = f"analysis_report_{timestamp}.xlsx"
    buf       = build_excel(job.result)

    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
```

- [ ] **Step 2: テストを実行してすべて PASS することを確認する**

```bash
cd c:/work/makeTestreport
python -m pytest tests/test_api_export.py -v
```

Expected（全 4 件 PASS）:
```
PASSED tests/test_api_export.py::test_export_returns_xlsx
PASSED tests/test_api_export.py::test_export_filename_contains_timestamp
PASSED tests/test_api_export.py::test_export_404_for_unknown_job
PASSED tests/test_api_export.py::test_export_400_when_not_done
```

- [ ] **Step 3: 全テストが壊れていないか確認する**

```bash
cd c:/work/makeTestreport
python -m pytest tests/ -v
```

Expected: 全テスト PASS（11 件）。

- [ ] **Step 4: コミット**

```bash
git add backend/api.py tests/test_api_export.py
git commit -m "feat: GET /api/jobs/{job_id}/export エンドポイントを追加"
```

---

## Task 6: `App.vue` に `jobId` を追加して `AnalysisResult` へ渡す

**Files:**
- Modify: `frontend/src/App.vue`

- [ ] **Step 1: `jobId` ref を追加し、分析完了時にセットする**

`App.vue` の `// ── 状態 ───` セクション（`const result = ref(null)` の直後）に追加:

```javascript
const jobId = ref('')
```

`runAnalysis` 関数内の以下の行:

```javascript
    const { job_id } = await startAnalysis({
```

の直後で `jobId.value` をセットする。`result.value = await pollJob(...)` の前に追記:

```javascript
    jobId.value = job_id
```

結果エリアの `<AnalysisResult>` コンポーネントに `:job-id` prop を追加する:

```html
      <AnalysisResult
        v-if="showResult"
        :status="resultStatus"
        :progress="progressMsg"
        :error-message="errorMsg"
        :result="result"
        :job-id="jobId"
      />
```

また、`runAnalysis` 冒頭の初期化部分に `jobId.value = ''` を追加して再実行時にリセットする（`result.value = null` の直後）:

```javascript
  jobId.value       = ''
```

- [ ] **Step 2: フロントエンドが起動することを確認する**

```bash
cd c:/work/makeTestreport/frontend
npm run dev
```

Expected: ブラウザで `http://localhost:5173` が開き、コンソールエラーなし。

- [ ] **Step 3: コミット**

```bash
cd c:/work/makeTestreport
git add frontend/src/App.vue
git commit -m "feat: App.vue に jobId を追加して AnalysisResult へ渡す"
```

---

## Task 7: `AnalysisResult.vue` にダウンロードボタンを追加する

**Files:**
- Modify: `frontend/src/components/AnalysisResult.vue`

- [ ] **Step 1: `jobId` prop とダウンロード関数を追加する**

`<script setup>` の `props` 定義に `jobId` を追加する。既存の props:

```javascript
const props = defineProps({
  status:       { type: String,  default: '' },
  progress:     { type: String,  default: '' },
  errorMessage: { type: String,  default: '' },
  result:       { type: Object,  default: null },
})
```

を以下に変更する:

```javascript
const props = defineProps({
  status:       { type: String,  default: '' },
  progress:     { type: String,  default: '' },
  errorMessage: { type: String,  default: '' },
  result:       { type: Object,  default: null },
  jobId:        { type: String,  default: '' },
})
```

`import { computed } from 'vue'` を以下に変更する:

```javascript
import { computed, ref } from 'vue'
```

`fmt` 関数の前にダウンロード関数と状態を追加する:

```javascript
const downloading = ref(false)

async function downloadExcel() {
  if (!props.jobId) return
  downloading.value = true
  try {
    const res = await fetch(`/api/jobs/${props.jobId}/export`)
    if (!res.ok) throw new Error(`エクスポートに失敗しました (${res.status})`)
    const blob = await res.blob()
    const url  = URL.createObjectURL(blob)
    const a    = document.createElement('a')
    a.href     = url
    a.download = `analysis_report_${new Date().toISOString().slice(0, 10)}.xlsx`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch (e) {
    alert(e.message)
  } finally {
    downloading.value = false
  }
}
```

- [ ] **Step 2: テンプレートにダウンロードボタンを追加する**

結果表示セクション（`<section v-else-if="result" class="result">`）の先頭にある最初の `<div class="result-card">` の `<h2>` タグ行を以下に変更する。

既存:
```html
    <div class="result-card">
      <h2 class="result-card__title">データ概要</h2>
```

変更後:
```html
    <div class="result-card result-card--with-action">
      <div class="result-card__header">
        <h2 class="result-card__title">データ概要</h2>
        <button
          class="btn-excel"
          :disabled="downloading || !jobId"
          @click="downloadExcel"
        >
          <span v-if="downloading">⏳ 準備中...</span>
          <span v-else>📥 Excelダウンロード</span>
        </button>
      </div>
```

- [ ] **Step 3: スタイルを追加する**

`<style scoped>` 内の末尾（`.llm-analysis :deep(strong)` の後）に追加する:

```css
/* ── Excelダウンロードボタン ── */
.result-card--with-action .result-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--color-border);
}
.result-card--with-action .result-card__title {
  margin: 0;
  padding: 0;
  border: none;
}
.btn-excel {
  padding: 8px 20px;
  background: #16a34a;
  color: #fff;
  border: none;
  border-radius: 8px;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s;
  white-space: nowrap;
}
.btn-excel:hover:not(:disabled) {
  background: #15803d;
}
.btn-excel:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
```

- [ ] **Step 4: 動作確認**

1. フロントエンドを起動: `cd frontend && npm run dev`
2. バックエンドを起動: `uvicorn backend.api:app --reload --port 8000`
3. サンプルCSVをアップロードして分析を実行する
4. 分析完了後、「Excelダウンロード」ボタンが表示されることを確認する
5. ボタンをクリックして `.xlsx` ファイルがダウンロードされることを確認する
6. ダウンロードしたファイルを Excel で開き、統計・グラフ・LLM考察が含まれていることを確認する

- [ ] **Step 5: コミット**

```bash
cd c:/work/makeTestreport
git add frontend/src/components/AnalysisResult.vue
git commit -m "feat: 分析結果画面に Excel ダウンロードボタンを追加"
```

---

## Task 8: フロントエンドのビルド確認

**Files:**
- `frontend/` (ビルドのみ、ファイル変更なし)

- [ ] **Step 1: 本番ビルドを実行してエラーがないことを確認する**

```bash
cd c:/work/makeTestreport/frontend
npm run build
```

Expected: エラーなしでビルド完了。`frontend/dist/` が生成される。

- [ ] **Step 2: 全テストが通ることを最終確認する**

```bash
cd c:/work/makeTestreport
python -m pytest tests/ -v
```

Expected: 全テスト PASS（11 件）。

- [ ] **Step 3: 最終コミット**

```bash
cd c:/work/makeTestreport
git add frontend/dist/
git commit -m "build: Excel エクスポート機能の本番ビルドを更新"
```
