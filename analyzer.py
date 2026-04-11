"""
analyzer.py
データ読み込み・統計分析・グラフ生成を担う。
"""

import os
from typing import Any

import matplotlib
matplotlib.use("Agg")  # GUI不要のバックエンド（サーバ・CI環境対応）
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd
import seaborn as sns


# --------------------------------------------------------------------------- #
# データ読み込み
# --------------------------------------------------------------------------- #

def load_data(csv_path: str) -> pd.DataFrame:
    """
    CSVを読み込み、各列の型を整える。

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
    IQR法で外れ値フラグ（True/False）のSeriesを返す。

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
    全体・Band別・Type別の統計量と異常値情報を返す。

    Returns
    -------
    dict 構造:
      tx_power          : 全体統計 (mean/std/min/max/median/outlier_count/outlier_values)
      obw               : 同上
      error_rate        : 同上
      tx_power_by_band  : Band別 tx_power 統計 {band: {mean, std, min, max}}
      error_rate_by_type: Type別 error_rate 統計 {type: {mean, std, max}}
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

    # Band 別 TX Power
    band_agg = (
        df.groupby("band")["tx_power"]
        .agg(["mean", "std", "min", "max"])
        .round(3)
    )
    stats["tx_power_by_band"] = band_agg.to_dict(orient="index")

    # Type 別 Error Rate
    type_agg = (
        df.groupby("type")["error_rate"]
        .agg(["mean", "std", "max"])
        .round(4)
    )
    stats["error_rate_by_type"] = type_agg.to_dict(orient="index")

    return stats


# --------------------------------------------------------------------------- #
# グラフ生成
# --------------------------------------------------------------------------- #

_TYPE_COLORS = {"LTE": "#4C72B0", "CDMA": "#DD8452"}
_FALLBACK_COLOR = "#59A14F"


def plot_tx_power_boxplot(df: pd.DataFrame, output_path: str) -> None:
    """
    Band ごとの TX Power 分布を箱ひげ図で出力する。
    箱の色は Type (LTE/CDMA) で区別する。
    """
    band_order = sorted(df["band"].unique())

    # Band → Type のマッピング（各Bandは1種別に属する前提）
    band_type = {
        band: df.loc[df["band"] == band, "type"].iloc[0]
        for band in band_order
    }
    palette = [_TYPE_COLORS.get(band_type[b], _FALLBACK_COLOR) for b in band_order]

    fig, ax = plt.subplots(figsize=(max(10, len(band_order) * 1.4), 6))

    sns.boxplot(
        data=df,
        x="band",
        y="tx_power",
        order=band_order,
        palette=palette,
        linewidth=1.2,
        flierprops={"marker": "o", "markersize": 4, "alpha": 0.6},
        ax=ax,
    )

    # 凡例（Typeカラー）
    legend_handles = [
        mpatches.Patch(color=c, label=t)
        for t, c in _TYPE_COLORS.items()
        if t in df["type"].values
    ]
    ax.legend(handles=legend_handles, title="Type", loc="upper right")

    ax.set_title("TX Power Distribution per Band", fontsize=14, fontweight="bold")
    ax.set_xlabel("Band", fontsize=12)
    ax.set_ylabel("TX Power (dBm)", fontsize=12)
    ax.tick_params(axis="x", rotation=30)
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    plt.tight_layout()
    _save(fig, output_path)


def plot_error_rate_timeseries(df: pd.DataFrame, output_path: str) -> None:
    """
    時系列での Error Rate (BER/BLER) 推移を Type 別折れ線グラフで出力する。
    上位 5% のスパイク点をマーカーで強調する。
    """
    fig, ax = plt.subplots(figsize=(14, 5))

    for freq_type, grp in df.groupby("type"):
        grp = grp.sort_values("datetime")
        color = _TYPE_COLORS.get(freq_type, _FALLBACK_COLOR)

        ax.plot(
            grp["datetime"],
            grp["error_rate"],
            label=freq_type,
            color=color,
            linewidth=1.0,
            alpha=0.75,
        )

        # スパイク強調（95パーセンタイル超え）
        threshold = grp["error_rate"].quantile(0.95)
        spikes = grp[grp["error_rate"] > threshold]
        if not spikes.empty:
            ax.scatter(
                spikes["datetime"],
                spikes["error_rate"],
                color=color,
                s=25,
                zorder=5,
                alpha=0.9,
                label=f"{freq_type} spike",
            )

    ax.set_title("Error Rate (BER/BLER) Time Series", fontsize=14, fontweight="bold")
    ax.set_xlabel("DateTime", fontsize=12)
    ax.set_ylabel("Error Rate (%)", fontsize=12)
    ax.legend(title="Type")
    ax.grid(linestyle="--", alpha=0.35)
    plt.xticks(rotation=30)

    plt.tight_layout()
    _save(fig, output_path)


# --------------------------------------------------------------------------- #
# 内部ユーティリティ
# --------------------------------------------------------------------------- #

def _save(fig: plt.Figure, path: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[analyzer] グラフを保存しました → {path}")
