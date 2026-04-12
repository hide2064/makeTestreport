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
#       "tx_power":            {mean, std, min, max, median, outlier_count},
#       "tx_power_by_band":    {band_name: {mean, std, min, max}},
#       "tx_power_by_mode":    {"0": {mean, std, min, max}, "Max": {...}},
#       "combination_counts":  {apl_name: count},
#       "no_combination_count": int,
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
    row = _write_llm(ws, row, result.get("llm_analysis", ""))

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
    # ── TX Power 統計サマリー ────────────────────────────────────────────
    ws[f"A{row}"] = "【TX Power 統計サマリー】"
    ws[f"A{row}"].font = _HEADER_FONT
    row += 1

    headers = ["メトリクス", "単位", "平均", "標準偏差", "最小値", "最大値", "中央値", "異常値数"]
    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col_idx, value=h)
        cell.font  = _HEADER_FONT
        cell.fill  = _HEADER_FILL
    row += 1

    tx = stats.get("tx_power", {})
    ws.cell(row=row, column=1, value="TX Power")
    ws.cell(row=row, column=2, value="dBm")
    ws.cell(row=row, column=3, value=tx.get("mean"))
    ws.cell(row=row, column=4, value=tx.get("std"))
    ws.cell(row=row, column=5, value=tx.get("min"))
    ws.cell(row=row, column=6, value=tx.get("max"))
    ws.cell(row=row, column=7, value=tx.get("median"))
    ws.cell(row=row, column=8, value=tx.get("outlier_count"))
    row += 2  # +1 空白行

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

    # ── TX Power Mode別統計 ──────────────────────────────────────────────
    ws[f"A{row}"] = "【TX Power Mode別統計 (dBm)】"
    ws[f"A{row}"].font = _HEADER_FONT
    row += 1

    mode_headers = ["Mode", "平均", "標準偏差", "最小値", "最大値"]
    for col_idx, h in enumerate(mode_headers, 1):
        cell = ws.cell(row=row, column=col_idx, value=h)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
    row += 1

    for mode, s in stats.get("tx_power_by_mode", {}).items():
        ws.cell(row=row, column=1, value=mode)
        ws.cell(row=row, column=2, value=s.get("mean"))
        ws.cell(row=row, column=3, value=s.get("std"))
        ws.cell(row=row, column=4, value=s.get("min"))
        ws.cell(row=row, column=5, value=s.get("max"))
        row += 1

    row += 1  # 空白行

    # ── Combination（APL）別出現件数 ────────────────────────────────────
    ws[f"A{row}"] = "【Combination（APL）別出現件数】"
    ws[f"A{row}"].font = _HEADER_FONT
    row += 1

    combo_headers = ["APL", "件数"]
    for col_idx, h in enumerate(combo_headers, 1):
        cell = ws.cell(row=row, column=col_idx, value=h)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
    row += 1

    combo_counts = stats.get("combination_counts", {})
    for apl, cnt in sorted(combo_counts.items(), key=lambda x: -x[1]):
        ws.cell(row=row, column=1, value=apl)
        ws.cell(row=row, column=2, value=cnt)
        row += 1
    ws.cell(row=row, column=1, value="APLなし")
    ws.cell(row=row, column=2, value=stats.get("no_combination_count", 0))
    row += 2  # +1 空白行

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

        # 1行の高さ ≒ 15pt (Excel デフォルト)。画像の行数を確保する
        rows_needed = max(1, pil_img.height // 15)
        row += rows_needed + 1  # +1 は画像下の余白

    return row


def _write_llm(ws, row: int, llm_text: str) -> int:
    """LLM 考察を Markdown 記号除去のうえ書き込む。"""
    ws[f"A{row}"] = "【LLM考察】"
    ws[f"A{row}"].font = _HEADER_FONT
    row += 1

    # Markdown 記号を除去（インライン → ブロックレベルの順）
    plain = re.sub(r"\*{1,3}(.+?)\*{1,3}", r"\1", llm_text or "")  # **bold**/*italic*
    plain = re.sub(r"`(.+?)`", r"\1", plain)                          # `code`
    plain = re.sub(r"(?m)^[#`~>][ \t]*", "", plain)                  # 行頭の見出し・引用符
    plain = re.sub(r"(?m)^[ \t]*[-*+][ \t]", "", plain)              # 箇条書き記号
    plain = plain.strip()
    cell  = ws[f"A{row}"]
    cell.value     = plain
    cell.alignment = Alignment(wrap_text=True)
    return row


def _adjust_column_widths(ws) -> None:
    """各列の幅をコンテンツ長に合わせて調整する（最大 60 文字）。"""
    from openpyxl.cell.cell import MergedCell
    for col in ws.columns:
        max_len = 0
        col_letter = None
        for cell in col:
            if isinstance(cell, MergedCell):
                continue
            if col_letter is None:
                col_letter = cell.column_letter
            if cell.value:
                max_len = max(max_len, len(str(cell.value)))
        if col_letter:
            ws.column_dimensions[col_letter].width = min(max_len + 2, 60)
