"""
report_generator.py
統計サマリー・グラフ・LLM考察をまとめた Markdown レポートを生成する。
"""

import os
from datetime import datetime
from typing import Any


def generate_markdown_report(
    stats: dict[str, Any],
    llm_analysis: str,
    boxplot_path: str,
    timeseries_path: str,
    output_path: str,
    df_summary: str,
    llm_model: str = "llama3.2",
) -> str:
    """
    分析結果を Markdown ファイルに書き出す。

    グラフ画像へのパスはレポートファイルからの相対パスに変換する。

    Parameters
    ----------
    stats           : compute_statistics() の戻り値
    llm_analysis    : query_llm() の戻り値
    boxplot_path    : 箱ひげ図の絶対/相対パス
    timeseries_path : 時系列グラフの絶対/相対パス
    output_path     : 出力する Markdown ファイルのパス
    df_summary      : データ概要テキスト（複数行）
    llm_model       : 使用した LLM モデル名（レポートへの記載用）

    Returns
    -------
    str : 生成した Markdown 文字列
    """
    generated_at = datetime.now().strftime("%Y年%m月%d日 %H:%M")

    # グラフパスをレポートファイルからの相対パスに統一
    report_dir = os.path.dirname(os.path.abspath(output_path))

    def _rel(path: str) -> str:
        return os.path.relpath(os.path.abspath(path), report_dir)

    tx  = stats["tx_power"]
    obw = stats["obw"]
    err = stats["error_rate"]

    # --- Band 別 TX Power テーブル ---
    band_rows = "\n".join(
        f"| {band} | {s['mean']:.2f} | {s['std']:.2f} | {s['min']:.2f} | {s['max']:.2f} |"
        for band, s in stats.get("tx_power_by_band", {}).items()
    )

    # --- Type 別 Error Rate テーブル ---
    type_rows = "\n".join(
        f"| {t} | {s['mean']:.4f} | {s['std']:.4f} | {s['max']:.4f} |"
        for t, s in stats.get("error_rate_by_type", {}).items()
    )

    # --- TX Power 異常値リスト ---
    outlier_note = (
        ", ".join(f"{v} dBm" for v in tx["outlier_values"])
        if tx["outlier_values"]
        else "なし"
    )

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

### 2-2. Error Rate 時系列推移

![Error Rate Timeseries]({_rel(timeseries_path)})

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

### 3-2. 占有帯域幅 OBW (MHz)

| 指標 | 値 |
|---|---|
| 全体平均 | {obw['mean']} MHz |
| 標準偏差 | {obw['std']} MHz |
| 最小値 | {obw['min']} MHz |
| 最大値 | {obw['max']} MHz |
| 異常値数（IQR法） | {obw['outlier_count']} 件 |

### 3-3. Error Rate — BER/BLER (%)

| 指標 | 値 |
|---|---|
| 全体平均 | {err['mean']} % |
| 標準偏差 | {err['std']} % |
| 最大値 | {err['max']} % |
| 異常値数（IQR法） | {err['outlier_count']} 件 |

#### 周波数種別別 Error Rate

| Type | 平均 (%) | 標準偏差 | 最大 (%) |
|---|---|---|---|
{type_rows}

---

## 4. LLM 考察（無線技術者視点）

> **使用モデル**: `{llm_model}` (Ollama / Local LLM)

{llm_analysis}

---

*このレポートは [makeTestreport](https://github.com/hide2064/makeTestreport) により自動生成されました。*
"""

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"[report] レポートを保存しました → {output_path}")
    return md
