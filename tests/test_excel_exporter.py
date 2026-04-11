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

    # ws._images は openpyxl の内部属性。公開 API ではないが複数バージョンで安定している
    assert len(ws._images) == 1


def test_build_excel_empty_charts():
    """charts が空リストでも正常に動作する。"""
    from backend.excel_exporter import build_excel

    result_no_chart = {**SAMPLE_RESULT, "charts": []}
    buf = build_excel(result_no_chart)
    wb = openpyxl.load_workbook(buf)
    ws = wb.active

    # ws._images は openpyxl の内部属性。公開 API ではないが複数バージョンで安定している
    assert len(ws._images) == 0
