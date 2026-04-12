# =============================================================================
# backend/analyzer.py  ―  データ読み込み・統計分析・グラフ生成
#
# 目的:
#   CSV を DataFrame に読み込み、IQR 法で異常値を検出・統計を算出し、
#   5 種のグラフを生成する。
#
# 判定基準（Anritsu MT8821C 試験仕様）:
#   ・TX Power は -75 dBm から開始し徐々に低下させ、端末応答消失点（-100 前後）
#     までを測定値として使用する。
#   ・Pass/Fail 基準:
#     - 比較基準: 同一 Band における LCDOff の平均 TX Power
#     - 差分 = 対象Combination平均 - LCDOff平均
#     - 通常 APL    : 差分 <= +3 dBm → Pass
#     - Camera 系APL: 差分 <= +5 dBm → Pass（端末内振動妨害を許容）
#   ・外れ値は IQR 法で検出し、重要情報として別枠分析対象とする。
#
# output 引数の設計:
#   各 plot_* 関数の output 引数は str（ファイルパス）または io.IOBase（BytesIO）
#   の両方を受け付ける。
#     - CLI (main.py) からはファイルパス文字列を渡す → PNG ファイルに保存
#     - Web API (api.py) からは BytesIO を渡す → メモリ上で base64 エンコードする
# =============================================================================

import io
import os
from collections import Counter
from typing import Any, Union

import matplotlib
matplotlib.use("Agg")   # GUI 環境がないサーバ・Docker でも動作するバックエンドを指定
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd
import seaborn as sns

# ファイルパス(str) または バッファ(io.IOBase) を受け付ける型エイリアス
OutputTarget = Union[str, io.IOBase]


# =============================================================================
# Pass/Fail 判定基準定数
# =============================================================================

#: 通常 APL の Pass 許容閾値 (dBm) — LCDOff 平均との差分上限
NORMAL_THRESHOLD: float = 3.0

#: カメラ系 APL の Pass 許容閾値 (dBm) — 端末内振動妨害を考慮した拡張許容値
CAMERA_THRESHOLD: float = 5.0

#: カメラ系 APL セット（CAMERA_THRESHOLD で判定する APL 名）
CAMERA_APLS: frozenset = frozenset({"Main Camera-Rec", "Sub Camera-Rec"})


# =============================================================================
# データ読み込み
# =============================================================================

def load_data(csv_path: str) -> pd.DataFrame:
    """
    CSV ファイルを読み込み、各列の型を整えて返す。

    期待するカラム:
      datetime, type, band, channel, tx_power, tx_power_mode, combination

    Parameters
    ----------
    csv_path : 読み込む CSV ファイルのパス
    """
    df = pd.read_csv(csv_path)
    df["datetime"] = pd.to_datetime(df["datetime"])
    df["tx_power"] = pd.to_numeric(df["tx_power"], errors="coerce")
    df["channel"]  = pd.to_numeric(df["channel"],  errors="coerce")
    df["combination"] = df["combination"].fillna("")
    return df


# =============================================================================
# 異常値検出（IQR 法）
# =============================================================================

def detect_outliers_iqr(series: pd.Series, factor: float = 1.5) -> pd.Series:
    """
    IQR（四分位範囲）法で外れ値フラグ（True/False）の Series を返す。

    lower = Q1 - factor × IQR
    upper = Q3 + factor × IQR
    lower 未満または upper 超の値を外れ値（True）とする。

    Parameters
    ----------
    series : 外れ値を検出したい数値 Series
    factor : IQR の倍率
    """
    q1    = series.quantile(0.25)
    q3    = series.quantile(0.75)
    iqr   = q3 - q1
    lower = q1 - factor * iqr
    upper = q3 + factor * iqr
    return (series < lower) | (series > upper)


# =============================================================================
# Pass/Fail 判定
# =============================================================================

def compute_passfall(df: pd.DataFrame) -> dict[str, Any]:
    """
    Band × Combination の Pass/Fail 判定を算出する。

    判定ロジック:
      1. Band ごとに LCDOff の平均 TX Power を基準値とする
      2. 同一 Band の他 Combination の平均 TX Power との差分を計算
         差分 = 対象Combination平均 - LCDOff平均
      3. 差分が閾値以内 → Pass、超過 → NG
         通常 APL  : 閾値 = NORMAL_THRESHOLD (3.0 dBm)
         Camera 系 : 閾値 = CAMERA_THRESHOLD (5.0 dBm)

    戻り値の構造:
      {
        "Band1": {
          "LCDOn": {
            "avg": float,        # 対象Combinationの平均 TX Power
            "lcdoff_avg": float, # LCDOff の平均 TX Power (基準値)
            "diff": float,       # 差分 (dBm)
            "threshold": float,  # 適用した閾値
            "result": "Pass"|"NG",
            "n": int,            # 対象Combinationのデータ件数
          },
          ...
        },
        ...
      }

    LCDOff データが存在しない Band はスキップする。
    """
    result: dict[str, Any] = {}

    for band in sorted(df["band"].unique()):
        band_df   = df[df["band"] == band]
        lcdoff_df = band_df[band_df["combination"] == "LCDoff"]["tx_power"].dropna()
        if lcdoff_df.empty:
            continue
        lcdoff_avg = float(lcdoff_df.mean())

        band_result: dict[str, Any] = {}
        for combo in sorted(band_df["combination"].unique()):
            if not combo.strip() or combo == "LCDoff":
                continue
            s = band_df[band_df["combination"] == combo]["tx_power"].dropna()
            if s.empty:
                continue
            combo_avg  = float(s.mean())
            diff       = combo_avg - lcdoff_avg
            threshold  = CAMERA_THRESHOLD if combo in CAMERA_APLS else NORMAL_THRESHOLD
            band_result[combo] = {
                "avg":        round(combo_avg,  3),
                "lcdoff_avg": round(lcdoff_avg, 3),
                "diff":       round(diff,        3),
                "threshold":  threshold,
                "result":     "Pass" if diff <= threshold else "NG",
                "n":          int(len(s)),
            }

        if band_result:
            result[band] = band_result

    return result


# =============================================================================
# 統計サマリー算出
# =============================================================================

def compute_statistics(df: pd.DataFrame, iqr_factor: float = 1.5) -> dict[str, Any]:
    """
    全指標の統計量・Pass/Fail 判定を算出して辞書で返す。

    戻り値の構造:
      {
        "tx_power": { mean, std, min, max, median, outlier_count, outlier_values },
        "tx_power_by_band":   { Band: {mean, std, min, max}, ... },
        "tx_power_by_mode":   { mode: {mean, std, min, max}, ... },
        "combination_counts": { APL: int, ... },
        "no_combination_count": int,
        "passfall_by_band":   { Band: { Combo: {avg, lcdoff_avg, diff, threshold, result, n} } },
      }
    """
    stats: dict[str, Any] = {}

    # ─ TX Power 全体統計 ─────────────────────────────────────────────────────
    s    = df["tx_power"].dropna()
    mask = detect_outliers_iqr(s, factor=iqr_factor)
    stats["tx_power"] = {
        "mean":           round(float(s.mean()),    4),
        "std":            round(float(s.std()),     4),
        "min":            round(float(s.min()),     4),
        "max":            round(float(s.max()),     4),
        "median":         round(float(s.median()),  4),
        "outlier_count":  int(mask.sum()),
        "outlier_values": [round(v, 4) for v in s[mask].tolist()],
    }

    # ─ Band 別 TX Power 統計 ─────────────────────────────────────────────────
    band_agg = (
        df.groupby("band")["tx_power"]
        .agg(["mean", "std", "min", "max"])
        .round(3)
    )
    stats["tx_power_by_band"] = band_agg.to_dict(orient="index")

    # ─ TX Power Mode 別統計 ──────────────────────────────────────────────────
    mode_agg = (
        df.groupby("tx_power_mode")["tx_power"]
        .agg(["mean", "std", "min", "max"])
        .round(3)
    )
    stats["tx_power_by_mode"] = mode_agg.to_dict(orient="index")

    # ─ Combination（APL）別出現カウント ──────────────────────────────────────
    all_apls: list[str] = []
    for combo in df["combination"]:
        if combo.strip():
            all_apls.extend(a.strip() for a in combo.split(",") if a.strip())
    stats["combination_counts"]   = dict(Counter(all_apls))
    stats["no_combination_count"] = int((df["combination"].str.strip() == "").sum())

    # ─ Pass/Fail 判定 ────────────────────────────────────────────────────────
    stats["passfall_by_band"] = compute_passfall(df)

    return stats


# =============================================================================
# 共通描画設定
# =============================================================================

# TX Power Mode カラー
_MODE_COLORS = {
    "0":   "#4C72B0",   # 青
    "Max": "#C44E52",   # 赤
}
_FALLBACK_COLOR = "#59A14F"

# Band カラーパレット（LTE 5バンド固定）
_BAND_PALETTE = "husl"


# =============================================================================
# グラフ 1: TX Power 箱ひげ図（Band 別）
# =============================================================================

def plot_tx_power_boxplot(df: pd.DataFrame, output: OutputTarget) -> None:
    """
    Band ごとの TX Power 分布を箱ひげ図で可視化する。

    LTE のみのため単色パレットを使用し、外れ値を明示する。

    Parameters
    ----------
    df     : 型変換済みデータフレーム
    output : 保存先（ファイルパス or BytesIO）
    """
    band_order = sorted(df["band"].unique())
    palette    = sns.color_palette(_BAND_PALETTE, len(band_order))

    fig, ax = plt.subplots(figsize=(max(10, len(band_order) * 1.4), 6))

    sns.boxplot(
        data=df,
        x="band",
        y="tx_power",
        order=band_order,
        palette=palette,
        linewidth=1.2,
        flierprops={"marker": "D", "markersize": 5, "alpha": 0.7,
                    "markerfacecolor": "#e74c3c", "markeredgecolor": "#c0392b"},
        ax=ax,
    )

    ax.set_title("TX Power Distribution per Band (LTE)", fontsize=14, fontweight="bold")
    ax.set_xlabel("Band", fontsize=12)
    ax.set_ylabel("TX Power (dBm)", fontsize=12)
    ax.tick_params(axis="x", rotation=30)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# グラフ 2: TX Power Mode 別比較（箱ひげ図）
# =============================================================================

def plot_tx_power_by_mode(df: pd.DataFrame, output: OutputTarget) -> None:
    """
    TX Power Mode（0 / Max）別の TX Power 分布を箱ひげ図で比較する。

    Parameters
    ----------
    df     : 型変換済みデータフレーム
    output : 保存先（ファイルパス or BytesIO）
    """
    mode_order = sorted(df["tx_power_mode"].unique())
    palette    = [_MODE_COLORS.get(m, _FALLBACK_COLOR) for m in mode_order]

    fig, ax = plt.subplots(figsize=(8, 6))

    sns.boxplot(
        data=df,
        x="tx_power_mode",
        y="tx_power",
        order=mode_order,
        palette=palette,
        linewidth=1.2,
        flierprops={"marker": "D", "markersize": 5, "alpha": 0.7,
                    "markerfacecolor": "#e74c3c", "markeredgecolor": "#c0392b"},
        ax=ax,
    )

    handles = [
        mpatches.Patch(color=_MODE_COLORS.get(m, _FALLBACK_COLOR), label=f"Mode: {m}")
        for m in mode_order
    ]
    ax.legend(handles=handles, title="Mode", loc="upper right")
    ax.set_title("TX Power by Power Mode (0 vs Max)", fontsize=14, fontweight="bold")
    ax.set_xlabel("TX Power Mode", fontsize=12)
    ax.set_ylabel("TX Power (dBm)", fontsize=12)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# グラフ 3: Channel vs TX Power 散布図
# =============================================================================

def plot_scatter_channel_tx(df: pd.DataFrame, output: OutputTarget) -> None:
    """
    Channel（X軸）vs TX Power（Y軸）の散布図を Band 別カラーで描画する。

    チャネル番号と送信電力の関係（-75 → -100 の測定進行）を
    Band 別に可視化する。

    Parameters
    ----------
    df     : 型変換済みデータフレーム
    output : 保存先（ファイルパス or BytesIO）
    """
    bands   = sorted(df["band"].unique())
    palette = sns.color_palette("husl", len(bands))

    fig, ax = plt.subplots(figsize=(13, 7))

    for band, color in zip(bands, palette):
        sub = df[df["band"] == band]
        ax.scatter(
            sub["channel"], sub["tx_power"],
            label=band, color=color,
            alpha=0.70, s=55, edgecolors="white", linewidths=0.5,
        )

    ax.set_title("Channel vs TX Power (by Band)", fontsize=15, fontweight="bold")
    ax.set_xlabel("Channel (EARFCN)", fontsize=13)
    ax.set_ylabel("TX Power (dBm)", fontsize=13)
    ax.legend(
        title="Band", title_fontsize=11, fontsize=11,
        bbox_to_anchor=(1.01, 1), loc="upper left", borderaxespad=0,
    )
    ax.tick_params(labelsize=11)
    ax.grid(linestyle="--", alpha=0.4)
    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# グラフ 4: Combination Pass/Fail 判定（Band 別サブプロット）
# =============================================================================

def plot_passfall_combination(df: pd.DataFrame, output: OutputTarget) -> None:
    """
    Combination（APL）ごとの Pass/Fail 判定を Band 別サブプロットで可視化する。

    ■ 判定基準（同一 Band 内）:
      - 基準値    : LCDOff の平均 TX Power
      - 差分      : 対象Combination平均 - LCDOff平均 (dBm)
      - 通常 APL  : 差分 <= +3 dBm → Pass（緑）/ 超過 → NG（赤）
      - Camera 系 : 差分 <= +5 dBm → Pass（緑）/ 超過 → NG（赤）

    ■ グラフ構成:
      - Band ごとにサブプロット（最大 3 列）
      - 棒グラフ: LCDOff からの差分 (dBm)
      - 水平ライン: +3 dBm（通常閾値）・+5 dBm（Camera 閾値）

    Parameters
    ----------
    df     : 型変換済みデータフレーム
    output : 保存先（ファイルパス or BytesIO）
    """
    pf = compute_passfall(df)

    if not pf:
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.text(0.5, 0.5, "LCDOff データが不足しています", ha="center", va="center",
                fontsize=13, transform=ax.transAxes)
        _save(fig, output)
        return

    bands  = sorted(pf.keys())
    n_cols = min(len(bands), 3)
    n_rows = (len(bands) + n_cols - 1) // n_cols

    fig, axes = plt.subplots(
        n_rows, n_cols,
        figsize=(7 * n_cols, 5.5 * n_rows),
        squeeze=False,
    )
    fig.suptitle(
        "Combination Pass/Fail Judgment by Band\n"
        "(Δ TX Power from LCDOff baseline  |  ▲+3 dBm normal limit  |  ▲+5 dBm camera limit)",
        fontsize=13, fontweight="bold",
    )

    for idx, band in enumerate(bands):
        row, col = divmod(idx, n_cols)
        ax       = axes[row][col]
        band_pf  = pf[band]

        combos     = sorted(band_pf.keys())
        diffs      = [band_pf[c]["diff"]      for c in combos]
        results    = [band_pf[c]["result"]     for c in combos]
        thresholds = [band_pf[c]["threshold"]  for c in combos]
        ns         = [band_pf[c]["n"]          for c in combos]

        bar_colors = ["#2ecc71" if r == "Pass" else "#e74c3c" for r in results]

        bars = ax.bar(
            combos, diffs,
            color=bar_colors,
            edgecolor="white",
            linewidth=0.8,
            alpha=0.85,
        )

        # 閾値ライン
        ax.axhline(y=NORMAL_THRESHOLD, color="#e67e22", linestyle="--",
                   linewidth=1.8, label=f"+{NORMAL_THRESHOLD:.0f} dBm (Normal APL limit)", alpha=0.9)
        ax.axhline(y=CAMERA_THRESHOLD, color="#c0392b", linestyle=":",
                   linewidth=1.8, label=f"+{CAMERA_THRESHOLD:.0f} dBm (Camera APL limit)", alpha=0.9)
        ax.axhline(y=0, color="black", linestyle="-", linewidth=0.8, alpha=0.4)

        # 棒に差分・件数・判定を注記
        for bar, diff, res, n in zip(bars, diffs, results, ns):
            sign  = "+" if diff >= 0 else ""
            color = "#1a7a42" if res == "Pass" else "#922b21"
            y_pos = diff + 0.05 if diff >= 0 else diff - 0.05
            va    = "bottom" if diff >= 0 else "top"
            ax.text(
                bar.get_x() + bar.get_width() / 2, y_pos,
                f"{sign}{diff:.2f} dBm\n[{res}]  n={n}",
                ha="center", va=va,
                fontsize=8.5, fontweight="bold", color=color,
            )

        ax.set_title(f"Band: {band}", fontsize=12, fontweight="bold")
        ax.set_xlabel("Combination (APL)", fontsize=10)
        ax.set_ylabel("Δ TX Power from LCDOff (dBm)", fontsize=10)
        ax.tick_params(axis="x", rotation=30, labelsize=9)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.legend(fontsize=8, loc="upper left")

        # Y 軸余白（ラベルが入る高さを確保）
        y_vals = diffs + [NORMAL_THRESHOLD, CAMERA_THRESHOLD, 0]
        y_margin = max(abs(max(y_vals) - min(y_vals)) * 0.4, 0.5)
        ax.set_ylim(min(y_vals) - y_margin, max(y_vals) + y_margin * 1.5)

    # 未使用サブプロットを非表示
    for idx in range(len(bands), n_rows * n_cols):
        row, col = divmod(idx, n_cols)
        axes[row][col].set_visible(False)

    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# グラフ 4b: Combination Pass/Fail 判定（シングルバンド・フルサイズ）
# =============================================================================

def plot_passfall_band(df: pd.DataFrame, band: str, output: OutputTarget) -> None:
    """
    特定 Band の Combination Pass/Fail 判定を他グラフと同じフルサイズで可視化する。

    plot_passfall_combination のシングルバンド版。
    Web API から Band ごとに個別チャートとして呼び出す用途。

    ■ 判定基準（同一 Band 内）:
      - 基準値    : LCDOff の平均 TX Power
      - 差分      : 対象Combination平均 - LCDOff平均 (dBm)
      - 通常 APL  : 差分 <= +3 dBm → Pass（緑）/ 超過 → NG（赤）
      - Camera 系 : 差分 <= +5 dBm → Pass（緑）/ 超過 → NG（赤）

    Parameters
    ----------
    df     : 型変換済みデータフレーム
    band   : 対象 Band 名（例: "Band1"）
    output : 保存先（ファイルパス or BytesIO）
    """
    pf      = compute_passfall(df)
    band_pf = pf.get(band, {})

    if not band_pf:
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.text(0.5, 0.5, f"No LCDOff data for {band}",
                ha="center", va="center", fontsize=13, transform=ax.transAxes)
        _save(fig, output)
        return

    combos     = sorted(band_pf.keys())
    diffs      = [band_pf[c]["diff"]      for c in combos]
    results    = [band_pf[c]["result"]    for c in combos]
    ns         = [band_pf[c]["n"]         for c in combos]
    lcdoff_avg = band_pf[combos[0]]["lcdoff_avg"]

    bar_colors = ["#2ecc71" if r == "Pass" else "#e74c3c" for r in results]

    fig, ax = plt.subplots(figsize=(max(9, len(combos) * 1.8 + 2), 6))

    bars = ax.bar(
        combos, diffs,
        color=bar_colors, edgecolor="white", linewidth=0.8, alpha=0.85,
    )

    # 閾値ライン
    ax.axhline(y=NORMAL_THRESHOLD, color="#e67e22", linestyle="--",
               linewidth=1.8, label=f"+{NORMAL_THRESHOLD:.0f} dBm (Normal APL limit)", alpha=0.9)
    ax.axhline(y=CAMERA_THRESHOLD, color="#c0392b", linestyle=":",
               linewidth=1.8, label=f"+{CAMERA_THRESHOLD:.0f} dBm (Camera APL limit)", alpha=0.9)
    ax.axhline(y=0, color="black", linestyle="-", linewidth=0.8, alpha=0.4)

    # 棒に差分・件数・判定を注記
    for bar, diff, res, n in zip(bars, diffs, results, ns):
        sign  = "+" if diff >= 0 else ""
        color = "#1a7a42" if res == "Pass" else "#922b21"
        y_pos = diff + 0.05 if diff >= 0 else diff - 0.05
        va    = "bottom" if diff >= 0 else "top"
        ax.text(
            bar.get_x() + bar.get_width() / 2, y_pos,
            f"{sign}{diff:.2f} dBm\n[{res}]  n={n}",
            ha="center", va=va, fontsize=10, fontweight="bold", color=color,
        )

    ax.set_title(
        f"Combination Pass/Fail — {band}\n"
        f"(Baseline: LCDOff avg = {lcdoff_avg:.2f} dBm"
        f"  |  ▲+{NORMAL_THRESHOLD:.0f} dBm normal limit"
        f"  |  ▲+{CAMERA_THRESHOLD:.0f} dBm camera limit)",
        fontsize=13, fontweight="bold",
    )
    ax.set_xlabel("Combination (APL)", fontsize=12)
    ax.set_ylabel("Δ TX Power from LCDOff (dBm)", fontsize=12)
    ax.tick_params(axis="x", rotation=30, labelsize=10)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.legend(fontsize=10, loc="upper left")

    # Y 軸余白
    y_vals   = diffs + [NORMAL_THRESHOLD, CAMERA_THRESHOLD, 0]
    y_margin = max(abs(max(y_vals) - min(y_vals)) * 0.4, 0.5)
    ax.set_ylim(min(y_vals) - y_margin, max(y_vals) + y_margin * 1.5)

    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# グラフ 5: 外れ値ハイライト散布図
# =============================================================================

def plot_outlier_highlight(df: pd.DataFrame, output: OutputTarget,
                           iqr_factor: float = 1.5) -> None:
    """
    全測定値を Band 別にプロットし、IQR 法で検出した外れ値を赤ダイヤモンドで
    ハイライトする。外れ値には値・Band・Combination を注記する。

    ■ 目的:
      - 外れ値（アンテナ異常・測定エラー等）を一覧視覚化
      - 正常値（薄灰）と外れ値（赤）を明確に区別
      - Combination（APL）との関連性を確認

    Parameters
    ----------
    df         : 型変換済みデータフレーム
    output     : 保存先（ファイルパス or BytesIO）
    iqr_factor : IQR 倍率（デフォルト 1.5）
    """
    s           = df["tx_power"].dropna()
    outlier_mask = detect_outliers_iqr(s, factor=iqr_factor)
    outlier_idx  = outlier_mask[outlier_mask].index

    df = df.copy()
    df["is_outlier"] = False
    df.loc[df.index.intersection(outlier_idx), "is_outlier"] = True

    band_order  = sorted(df["band"].unique())
    band_to_x   = {b: i for i, b in enumerate(band_order)}
    n_outliers  = int(df["is_outlier"].sum())

    fig, ax = plt.subplots(figsize=(max(10, len(band_order) * 1.5), 7))

    # 正常値（散布）
    normal = df[~df["is_outlier"]]
    ax.scatter(
        normal["band"].map(band_to_x),
        normal["tx_power"],
        color="#95a5a6", alpha=0.25, s=20, label="Normal",
        zorder=2,
    )

    # 外れ値（強調）
    outliers = df[df["is_outlier"]]
    if not outliers.empty:
        ax.scatter(
            outliers["band"].map(band_to_x),
            outliers["tx_power"],
            color="#e74c3c", alpha=0.90, s=90,
            marker="D", edgecolors="#922b21", linewidths=0.8,
            label=f"Outlier ({n_outliers} pts)",
            zorder=4,
        )
        # 注記（外れ値が多い場合は上位 20 件のみ）
        annotated = outliers.nlargest(20, "tx_power")
        for _, r in annotated.iterrows():
            x     = band_to_x[r["band"]]
            combo = r["combination"] if r["combination"].strip() else "No APL"
            ax.annotate(
                f"{r['tx_power']:.2f} dBm\n{combo}",
                xy=(x, r["tx_power"]),
                xytext=(8, 4), textcoords="offset points",
                fontsize=7.5, color="#922b21",
                bbox=dict(boxstyle="round,pad=0.2", fc="white",
                          ec="#e74c3c", alpha=0.75),
                arrowprops=dict(arrowstyle="-", color="#e74c3c", lw=0.8),
            )

    # IQR 境界ライン
    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1
    upper_fence = q3 + iqr_factor * iqr
    lower_fence = q1 - iqr_factor * iqr
    ax.axhline(upper_fence, color="#e67e22", linestyle="--", linewidth=1.5,
               alpha=0.7, label=f"IQR Upper ({upper_fence:.2f} dBm)")
    ax.axhline(lower_fence, color="#3498db", linestyle="--", linewidth=1.5,
               alpha=0.7, label=f"IQR Lower ({lower_fence:.2f} dBm)")

    ax.set_xticks(range(len(band_order)))
    ax.set_xticklabels(band_order, fontsize=11, rotation=30)
    ax.set_title(
        f"TX Power Outlier Analysis — IQR Method (factor={iqr_factor})\n"
        f"Outliers: {n_outliers} / Total: {len(s)}",
        fontsize=13, fontweight="bold",
    )
    ax.set_xlabel("Band", fontsize=12)
    ax.set_ylabel("TX Power (dBm)", fontsize=12)
    ax.legend(fontsize=10, loc="upper right")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# 内部ユーティリティ
# =============================================================================

def _save(fig: plt.Figure, output: OutputTarget) -> None:
    """グラフをファイルパスまたは BytesIO バッファに保存する。"""
    if hasattr(output, "write"):
        fig.savefig(output, dpi=150, bbox_inches="tight", format="png")
    else:
        os.makedirs(os.path.dirname(str(output)) or ".", exist_ok=True)
        fig.savefig(str(output), dpi=150, bbox_inches="tight")
        print(f"[analyzer] グラフを保存しました → {output}")
    plt.close(fig)
