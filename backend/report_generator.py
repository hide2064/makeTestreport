"""
report_generator.py
統計サマリー・グラフ・LLM考察をまとめた Markdown レポートを生成する（CLI 専用）。
"""

import os
from datetime import datetime
from typing import Any


def generate_markdown_report(
    stats: dict[str, Any],
    llm_analysis: str,
    boxplot_path: str,
    mode_path: str,
    output_path: str,
    df_summary: str,
    llm_model: str = "gemma4",
) -> str:
    """
    分析結果を Markdown ファイルに書き出す。

    Parameters
    ----------
    stats        : compute_statistics() の戻り値
    llm_analysis : query_llm() の戻り値
    boxplot_path : Band別 TX Power 箱ひげ図のパス
    mode_path    : Mode別 TX Power 箱ひげ図のパス
    output_path  : 出力する Markdown ファイルのパス
    df_summary   : データ概要テキスト（複数行）
    llm_model    : 使用した LLM モデル名
    """
    generated_at = datetime.now().strftime("%Y年%m月%d日 %H:%M")

    report_dir = os.path.dirname(os.path.abspath(output_path))

    def _rel(path: str) -> str:
        return os.path.relpath(os.path.abspath(path), report_dir)

    tx = stats["tx_power"]

    # TX Power 異常値リスト
    outlier_note = (
        ", ".join(f"{v} dBm" for v in tx["outlier_values"])
        if tx["outlier_values"]
        else "なし"
    )

    # Band 別 TX Power テーブル
    band_rows = "\n".join(
        f"| {band} | {s['mean']:.2f} | {s['std']:.2f} | {s['min']:.2f} | {s['max']:.2f} |"
        for band, s in stats.get("tx_power_by_band", {}).items()
    )

    # TX Power Mode 別テーブル
    mode_rows = "\n".join(
        f"| {mode} | {s['mean']:.2f} | {s['std']:.2f} | {s['min']:.2f} | {s['max']:.2f} |"
        for mode, s in stats.get("tx_power_by_mode", {}).items()
    )

    # Combination（APL）別出現件数テーブル
    combo_counts = stats.get("combination_counts", {})
    no_combo     = stats.get("no_combination_count", 0)
    combo_rows   = "\n".join(
        f"| {apl} | {cnt} |"
        for apl, cnt in sorted(combo_counts.items(), key=lambda x: -x[1])
    )
    combo_rows += f"\n| APLなし | {no_combo} |"

    md = f"""\
# MT8821C 無線測定 自動分析レポート

生成日時: {generated_at}

---

## 1. 測定データ概要

{df_summary}

---

## 2. データ可視化

### 2-1. Band 別 TX Power 分布（箱ひげ図）

![TX Power Boxplot]({_rel(boxplot_path)})

### 2-2. TX Power Mode 別比較（箱ひげ図）

![TX Power by Mode]({_rel(mode_path)})

---

## 3. 統計サマリー

### 3-1. TX Power (dBm)

| 指標 | 値 |
|---|---|
| 全体平均 | {tx['mean']} dBm |
| 標準偏差 | {tx['std']} dBm |
| 最小値 | {tx['min']} dBm |
| 最大値 | {tx['max']} dBm |
| 中央値 | {tx['median']} dBm |
| 異常値数（IQR法） | {tx['outlier_count']} 件 |
| 異常値リスト | {outlier_note} |

#### Band 別 TX Power

| Band | 平均 (dBm) | 標準偏差 | 最小 (dBm) | 最大 (dBm) |
|---|---|---|---|---|
{band_rows}

### 3-2. TX Power Mode 別統計 (dBm)

| Mode | 平均 | 標準偏差 | 最小 | 最大 |
|---|---|---|---|---|
{mode_rows}

### 3-3. Combination（APL）別出現件数

| APL | 件数 |
|---|---|
{combo_rows}

---

## 4. LLM 考察（無線技術者視点）

> **使用モデル**: `{llm_model}` (Ollama / Local LLM)

{llm_analysis}

---

*このレポートは makeTestreport により自動生成されました。*
"""

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"[report] レポートを保存しました → {output_path}")
    return md
