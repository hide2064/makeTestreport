"""
analyzer.py
データ読み込み・統計分析・グラフ生成を担う。

output 引数はファイルパス (str) または BytesIO どちらでも受け付ける。
CLI から呼ぶ場合はパス文字列、Web API から呼ぶ場合は BytesIO を渡す。
"""

import io
import os
from typing import Any, Union

import matplotlib
matplotlib.use("Agg")  # GUI 不要のバックエンド
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd
import seaborn as sns

# ファイルパスまたはバッファを受け付ける型エイリアス
OutputTarget = Union[str, io.IOBase]

# --------------------------------------------------------------------------- #
# データ読み込み
# --------------------------------------------------------------------------- #

def load_data(csv_path: str) -> pd.DataFrame:
    """
    CSV を読み込み、各列の型を整える。

    期待するカラム: datetime, type, band, loss, tx_power, obw, error_rate
    """
    df = pd.read_csv(csv_path)
    df["datetime"] = pd.to_datetime(df["datetime"])
    for col in ("tx_power", "obw", "error_rate", "loss"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


# --------------------------------------------------------------------------- #
# 異常値検出
# --------------------------------------------------------------------------- #

def detect_outliers_iqr(series: pd.Series, factor: float = 1.5) -> pd.Series:
    """
    IQR 法で外れ値フラグ（True/False）の Series を返す。

    lower = Q1 - factor * IQR
    upper = Q3 + factor * IQR
    """
    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1
    lower = q1 - factor * iqr
    upper = q3 + factor * iqr
    return (series < lower) | (series > upper)


# --------------------------------------------------------------------------- #
# 統計サマリー計算
# --------------------------------------------------------------------------- #

def compute_statistics(df: pd.DataFrame, iqr_factor: float = 1.5) -> dict[str, Any]:
    """
    全体・Band 別・Type 別の統計量と異常値情報を返す。

    Returns
    -------
    dict:
      tx_power           : 全体統計 (mean/std/min/max/median/outlier_count/outlier_values)
      obw                : 同上
      error_rate         : 同上
      tx_power_by_band   : Band 別 tx_power 統計 {band: {mean, std, min, max}}
      error_rate_by_type : Type 別 error_rate 統計 {type: {mean, std, max}}
    """
    stats: dict[str, Any] = {}

    for metric in ("tx_power", "obw", "error_rate"):
        s = df[metric].dropna()
        mask = detect_outliers_iqr(s, factor=iqr_factor)
        stats[metric] = {
            "mean":           round(float(s.mean()), 4),
            "std":            round(float(s.std()), 4),
            "min":            round(float(s.min()), 4),
            "max":            round(float(s.max()), 4),
            "median":         round(float(s.median()), 4),
            "outlier_count":  int(mask.sum()),
            "outlier_values": [round(v, 4) for v in s[mask].tolist()],
        }

    band_agg = (
        df.groupby("band")["tx_power"]
        .agg(["mean", "std", "min", "max"])
        .round(3)
    )
    stats["tx_power_by_band"] = band_agg.to_dict(orient="index")

    type_agg = (
        df.groupby("type")["error_rate"]
        .agg(["mean", "std", "max"])
        .round(4)
    )
    stats["error_rate_by_type"] = type_agg.to_dict(orient="index")

    return stats


# --------------------------------------------------------------------------- #
# 共通カラーパレット
# --------------------------------------------------------------------------- #

_TYPE_COLORS = {"LTE": "#4C72B0", "CDMA": "#DD8452"}
_FALLBACK_COLOR = "#59A14F"


# --------------------------------------------------------------------------- #
# グラフ 1: TX Power 箱ひげ図（Band 別）
# --------------------------------------------------------------------------- #

def plot_tx_power_boxplot(df: pd.DataFrame, output: OutputTarget) -> None:
    """Band ごとの TX Power 分布を箱ひげ図で出力する（LTE/CDMA で色分け）。"""
    band_order = sorted(df["band"].unique())
    band_type = {b: df.loc[df["band"] == b, "type"].iloc[0] for b in band_order}
    palette = [_TYPE_COLORS.get(band_type[b], _FALLBACK_COLOR) for b in band_order]

    fig, ax = plt.subplots(figsize=(max(10, len(band_order) * 1.4), 6))
    sns.boxplot(
        data=df, x="band", y="tx_power", order=band_order, palette=palette,
        linewidth=1.2, flierprops={"marker": "o", "markersize": 4, "alpha": 0.6}, ax=ax,
    )
    _add_type_legend(ax, df)
    ax.set_title("TX Power Distribution per Band", fontsize=14, fontweight="bold")
    ax.set_xlabel("Band", fontsize=12)
    ax.set_ylabel("TX Power (dBm)", fontsize=12)
    ax.tick_params(axis="x", rotation=30)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    _save(fig, output)


# --------------------------------------------------------------------------- #
# グラフ 2: Error Rate 時系列
# --------------------------------------------------------------------------- #

def plot_error_rate_timeseries(df: pd.DataFrame, output: OutputTarget) -> None:
    """時系列での Error Rate 推移を Type 別に描画し、上位 5% スパイクを強調する。"""
    fig, ax = plt.subplots(figsize=(14, 5))
    for freq_type, grp in df.groupby("type"):
        grp = grp.sort_values("datetime")
        color = _TYPE_COLORS.get(freq_type, _FALLBACK_COLOR)
        ax.plot(grp["datetime"], grp["error_rate"], label=freq_type,
                color=color, linewidth=1.0, alpha=0.75)
        threshold = grp["error_rate"].quantile(0.95)
        spikes = grp[grp["error_rate"] > threshold]
        if not spikes.empty:
            ax.scatter(spikes["datetime"], spikes["error_rate"],
                       color=color, s=25, zorder=5, alpha=0.9, label=f"{freq_type} spike")
    ax.set_title("Error Rate (BER/BLER) Time Series", fontsize=14, fontweight="bold")
    ax.set_xlabel("DateTime", fontsize=12)
    ax.set_ylabel("Error Rate (%)", fontsize=12)
    ax.legend(title="Type")
    ax.grid(linestyle="--", alpha=0.35)
    plt.xticks(rotation=30)
    plt.tight_layout()
    _save(fig, output)


# --------------------------------------------------------------------------- #
# グラフ 3: Loss vs TX Power 散布図
# --------------------------------------------------------------------------- #

def plot_scatter_loss_tx(df: pd.DataFrame, output: OutputTarget) -> None:
    """Loss (x) vs TX Power (y) の散布図。Band ごとに色分けして相関を可視化する。"""
    bands = sorted(df["band"].unique())
    palette = sns.color_palette("husl", len(bands))

    fig, ax = plt.subplots(figsize=(10, 6))
    for band, color in zip(bands, palette):
        sub = df[df["band"] == band]
        ax.scatter(sub["loss"], sub["tx_power"], label=band,
                   color=color, alpha=0.65, s=40, edgecolors="white", linewidths=0.4)
    ax.set_title("Loss vs TX Power (by Band)", fontsize=14, fontweight="bold")
    ax.set_xlabel("Loss (dB)", fontsize=12)
    ax.set_ylabel("TX Power (dBm)", fontsize=12)
    ax.legend(title="Band", bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=9)
    ax.grid(linestyle="--", alpha=0.4)
    plt.tight_layout()
    _save(fig, output)


# --------------------------------------------------------------------------- #
# グラフ 4: TX Power ヒストグラム
# --------------------------------------------------------------------------- #

def plot_histogram_tx_power(df: pd.DataFrame, output: OutputTarget) -> None:
    """TX Power の度数分布ヒストグラム（Type 別に重ね描画）。"""
    fig, ax = plt.subplots(figsize=(10, 5))
    for freq_type, grp in df.groupby("type"):
        color = _TYPE_COLORS.get(freq_type, _FALLBACK_COLOR)
        ax.hist(grp["tx_power"].dropna(), bins=30, label=freq_type,
                color=color, alpha=0.6, edgecolor="white", linewidth=0.5)
    ax.set_title("TX Power Distribution (Histogram)", fontsize=14, fontweight="bold")
    ax.set_xlabel("TX Power (dBm)", fontsize=12)
    ax.set_ylabel("Count", fontsize=12)
    ax.legend(title="Type")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    _save(fig, output)


# --------------------------------------------------------------------------- #
# グラフ 5: Error Rate ヒートマップ（Band × Loss）
# --------------------------------------------------------------------------- #

def plot_heatmap_error(df: pd.DataFrame, output: OutputTarget) -> None:
    """Band × Loss の平均 Error Rate をヒートマップで表示する。"""
    pivot = df.pivot_table(
        values="error_rate", index="band", columns="loss", aggfunc="mean"
    )
    nrows, ncols = pivot.shape
    fig, ax = plt.subplots(figsize=(max(7, ncols * 1.2), max(4, nrows * 0.8)))
    sns.heatmap(
        pivot, annot=True, fmt=".3f", cmap="YlOrRd",
        linewidths=0.5, ax=ax, cbar_kws={"label": "Mean Error Rate (%)"},
    )
    ax.set_title("Mean Error Rate Heatmap (Band × Loss)", fontsize=14, fontweight="bold")
    ax.set_xlabel("Loss (dB)", fontsize=12)
    ax.set_ylabel("Band", fontsize=12)
    plt.tight_layout()
    _save(fig, output)


# --------------------------------------------------------------------------- #
# グラフ 6: Band 別平均 TX Power 棒グラフ
# --------------------------------------------------------------------------- #

def plot_bar_tx_band(df: pd.DataFrame, output: OutputTarget) -> None:
    """Band 別の平均 TX Power を棒グラフで表示する（エラーバー = 標準偏差）。"""
    band_order = sorted(df["band"].unique())
    band_type = {b: df.loc[df["band"] == b, "type"].iloc[0] for b in band_order}
    means = [df.loc[df["band"] == b, "tx_power"].mean() for b in band_order]
    stds  = [df.loc[df["band"] == b, "tx_power"].std()  for b in band_order]
    colors = [_TYPE_COLORS.get(band_type[b], _FALLBACK_COLOR) for b in band_order]

    fig, ax = plt.subplots(figsize=(max(10, len(band_order) * 1.4), 6))
    ax.bar(band_order, means, yerr=stds, color=colors,
           edgecolor="white", linewidth=0.8, capsize=5, alpha=0.85)
    _add_type_legend(ax, df)
    ax.set_title("Mean TX Power per Band (± Std Dev)", fontsize=14, fontweight="bold")
    ax.set_xlabel("Band", fontsize=12)
    ax.set_ylabel("Mean TX Power (dBm)", fontsize=12)
    ax.tick_params(axis="x", rotation=30)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    _save(fig, output)


# --------------------------------------------------------------------------- #
# 内部ユーティリティ
# --------------------------------------------------------------------------- #

def _add_type_legend(ax: plt.Axes, df: pd.DataFrame) -> None:
    """Type（LTE/CDMA）のカラー凡例をAxesに追加する。"""
    handles = [
        mpatches.Patch(color=c, label=t)
        for t, c in _TYPE_COLORS.items()
        if t in df["type"].values
    ]
    ax.legend(handles=handles, title="Type", loc="upper right")


def _save(fig: plt.Figure, output: OutputTarget) -> None:
    """ファイルパスまたは BytesIO バッファにグラフを保存する。"""
    if hasattr(output, "write"):  # BytesIO などのバッファ
        fig.savefig(output, dpi=150, bbox_inches="tight", format="png")
    else:
        os.makedirs(os.path.dirname(str(output)) or ".", exist_ok=True)
        fig.savefig(str(output), dpi=150, bbox_inches="tight")
        print(f"[analyzer] グラフを保存しました → {output}")
    plt.close(fig)
