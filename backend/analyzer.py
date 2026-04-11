# =============================================================================
# backend/analyzer.py  ―  データ読み込み・統計分析・グラフ生成
#
# 目的:
#   CSV/Excel を DataFrame に読み込み、IQR 法で異常値を検出・統計を算出し、
#   6 種のグラフを生成する。
#
# output 引数の設計:
#   各 plot_* 関数の output 引数は str（ファイルパス）または io.IOBase（BytesIO）
#   の両方を受け付ける。
#     - CLI (main.py) からはファイルパス文字列を渡す → PNG ファイルに保存
#     - Web API (api.py) からは BytesIO を渡す → メモリ上で base64 エンコードする
#   この設計により同一関数を CLI・Web API の両方から再利用できる。
# =============================================================================

import io
import os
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
# データ読み込み
# =============================================================================

def load_data(csv_path: str) -> pd.DataFrame:
    """
    CSV ファイルを読み込み、各列の型を整えて返す。

    期待するカラム:
      datetime, type, band, loss, tx_power, obw, error_rate

    処理内容:
      - pd.read_csv でファイルを読み込む
      - datetime 列を文字列から datetime64 型に変換
      - 数値列を pd.to_numeric で変換（変換不能な値は NaN に置換）
        ※ NaN は後続の統計処理で dropna() により除外される

    Parameters
    ----------
    csv_path : 読み込む CSV ファイルのパス

    Returns
    -------
    pd.DataFrame : 型変換済みデータフレーム
    """
    df = pd.read_csv(csv_path)
    df["datetime"] = pd.to_datetime(df["datetime"])
    for col in ("tx_power", "obw", "error_rate", "loss"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


# =============================================================================
# 異常値検出（IQR 法）
# =============================================================================

def detect_outliers_iqr(series: pd.Series, factor: float = 1.5) -> pd.Series:
    """
    IQR（四分位範囲）法で外れ値フラグ（True/False）の Series を返す。

    ■ アルゴリズム:
      Q1 = 第1四分位数（25パーセンタイル）
      Q3 = 第3四分位数（75パーセンタイル）
      IQR = Q3 - Q1
      lower = Q1 - factor × IQR
      upper = Q3 + factor × IQR

      lower 未満または upper 超の値を外れ値（True）とする。

    ■ factor の選び方:
      1.5 … 統計学の標準値（箱ひげ図のヒゲの長さと同じ定義）
      1.0 … より厳しい検出（無線品質の厳格管理に向く）
      2.0 … より緩い検出（測定誤差が大きい環境向き）

    Parameters
    ----------
    series : 外れ値を検出したい数値 Series（NaN を含む場合は事前に dropna 推奨）
    factor : IQR の倍率（config.ANOMALY_IQR_FACTOR を使用）

    Returns
    -------
    pd.Series[bool] : 外れ値なら True、正常値なら False
    """
    q1    = series.quantile(0.25)
    q3    = series.quantile(0.75)
    iqr   = q3 - q1
    lower = q1 - factor * iqr
    upper = q3 + factor * iqr
    return (series < lower) | (series > upper)


# =============================================================================
# 統計サマリー算出
# =============================================================================

def compute_statistics(df: pd.DataFrame, iqr_factor: float = 1.5) -> dict[str, Any]:
    """
    全指標の統計量と異常値情報を算出して辞書で返す。

    ■ 算出内容:
      各指標（tx_power / obw / error_rate）について:
        - 全体統計: 平均・標準偏差・最小・最大・中央値
        - IQR 法による異常値件数と異常値リスト

      集計軸別統計:
        - Band 別の tx_power 統計（平均・標準偏差・最小・最大）
        - Type（LTE/CDMA）別の error_rate 統計（平均・標準偏差・最大）

    ■ 戻り値の構造:
      {
        "tx_power": {
          "mean": float, "std": float, "min": float, "max": float,
          "median": float, "outlier_count": int, "outlier_values": list[float]
        },
        "obw":        { 同上 },
        "error_rate": { 同上 },
        "tx_power_by_band":   { "Band1": {"mean":..., "std":..., "min":..., "max":...}, ... },
        "error_rate_by_type": { "LTE":   {"mean":..., "std":..., "max":...}, ... }
      }

    Parameters
    ----------
    df         : 型変換済みデータフレーム
    iqr_factor : IQR 倍率（config.ANOMALY_IQR_FACTOR の値を渡す）

    Returns
    -------
    dict : 上記構造の統計情報辞書
    """
    stats: dict[str, Any] = {}

    # ─ 各指標の全体統計を算出 ───────────────────────────────────────────
    for metric in ("tx_power", "obw", "error_rate"):
        s    = df[metric].dropna()               # NaN を除外して統計を計算
        mask = detect_outliers_iqr(s, factor=iqr_factor)
        stats[metric] = {
            "mean":           round(float(s.mean()),   4),
            "std":            round(float(s.std()),    4),
            "min":            round(float(s.min()),    4),
            "max":            round(float(s.max()),    4),
            "median":         round(float(s.median()), 4),
            "outlier_count":  int(mask.sum()),
            # 異常値の実際の値リストを保持（LLM プロンプトでの言及・UI 表示に使用）
            "outlier_values": [round(v, 4) for v in s[mask].tolist()],
        }

    # ─ Band 別 TX Power 統計 ─────────────────────────────────────────────
    # グラフの箱ひげ図と対応する形で Band ごとに分類して集計
    band_agg = (
        df.groupby("band")["tx_power"]
        .agg(["mean", "std", "min", "max"])
        .round(3)
    )
    stats["tx_power_by_band"] = band_agg.to_dict(orient="index")

    # ─ Type 別 Error Rate 統計 ───────────────────────────────────────────
    # LTE と CDMA で品質特性が異なるため分離して集計
    type_agg = (
        df.groupby("type")["error_rate"]
        .agg(["mean", "std", "max"])
        .round(4)
    )
    stats["error_rate_by_type"] = type_agg.to_dict(orient="index")

    return stats


# =============================================================================
# 共通描画設定
# =============================================================================

# LTE/CDMA の識別カラー（Tableau カラーパレットに準拠）
_TYPE_COLORS = {
    "LTE":  "#4C72B0",   # 青系
    "CDMA": "#DD8452",   # オレンジ系
}
_FALLBACK_COLOR = "#59A14F"   # 上記以外の種別が出現した場合の予備色


# =============================================================================
# グラフ 1: TX Power 箱ひげ図（Band 別）
# =============================================================================

def plot_tx_power_boxplot(df: pd.DataFrame, output: OutputTarget) -> None:
    """
    Band ごとの TX Power 分布を箱ひげ図で可視化する。

    ■ 可視化の目的:
      - 各バンドの送信電力が規格範囲内に収まっているかを一覧確認
      - バンド間のばらつきの大小を視覚的に比較
      - 外れ値（異常な TX Power）を箱の外の点として表示

    ■ 描画仕様:
      - X軸: Band（アルファベット順にソート）
      - Y軸: TX Power (dBm)
      - 箱の色: Type（LTE/CDMA）を色分け
      - 外れ値: 丸マーカーで表示（透明度 60%）

    Parameters
    ----------
    df     : 型変換済みデータフレーム
    output : 保存先（ファイルパス or BytesIO）
    """
    band_order = sorted(df["band"].unique())

    # 各 Band が属する Type を特定し、対応カラーを決定
    band_type = {b: df.loc[df["band"] == b, "type"].iloc[0] for b in band_order}
    palette   = [_TYPE_COLORS.get(band_type[b], _FALLBACK_COLOR) for b in band_order]

    # バンド数に応じてフィギュアサイズを動的に調整
    fig, ax = plt.subplots(figsize=(max(10, len(band_order) * 1.4), 6))

    sns.boxplot(
        data=df,
        x="band",
        y="tx_power",
        order=band_order,
        palette=palette,
        linewidth=1.2,
        flierprops={"marker": "o", "markersize": 4, "alpha": 0.6},  # 外れ値スタイル
        ax=ax,
    )

    _add_type_legend(ax, df)   # LTE/CDMA の色凡例を追加
    ax.set_title("TX Power Distribution per Band", fontsize=14, fontweight="bold")
    ax.set_xlabel("Band", fontsize=12)
    ax.set_ylabel("TX Power (dBm)", fontsize=12)
    ax.tick_params(axis="x", rotation=30)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# グラフ 2: Error Rate 時系列
# =============================================================================

def plot_error_rate_timeseries(df: pd.DataFrame, output: OutputTarget) -> None:
    """
    時系列での Error Rate（BER/BLER）推移を描画し、スパイクを強調する。

    ■ 可視化の目的:
      - 測定期間中のエラーレート変動を時系列で確認
      - 特定期間に集中する品質劣化（スパイク）を視覚的に発見

    ■ スパイク強調ロジック:
      - 各 Type ごとに上位 5%（95パーセンタイル超）の点を
        大きなマーカーで重ね描画して目立たせる
      - これにより高減衰区間や異常発生時刻を素早く特定できる

    Parameters
    ----------
    df     : 型変換済みデータフレーム（datetime 列でソート済みを想定）
    output : 保存先（ファイルパス or BytesIO）
    """
    fig, ax = plt.subplots(figsize=(14, 5))

    for freq_type, grp in df.groupby("type"):
        grp   = grp.sort_values("datetime")   # 時系列順に並べ替え
        color = _TYPE_COLORS.get(freq_type, _FALLBACK_COLOR)

        # 折れ線グラフで推移を表示
        ax.plot(
            grp["datetime"], grp["error_rate"],
            label=freq_type, color=color, linewidth=1.0, alpha=0.75,
        )

        # 上位 5% を超えるスパイク点をマーカーで強調表示
        threshold = grp["error_rate"].quantile(0.95)
        spikes    = grp[grp["error_rate"] > threshold]
        if not spikes.empty:
            ax.scatter(
                spikes["datetime"], spikes["error_rate"],
                color=color, s=25, zorder=5, alpha=0.9, label=f"{freq_type} spike",
            )

    ax.set_title("Error Rate (BER/BLER) Time Series", fontsize=14, fontweight="bold")
    ax.set_xlabel("DateTime", fontsize=12)
    ax.set_ylabel("Error Rate (%)", fontsize=12)
    ax.legend(title="Type")
    ax.grid(linestyle="--", alpha=0.35)
    plt.xticks(rotation=30)
    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# グラフ 3: Loss vs TX Power 散布図
# =============================================================================

def plot_scatter_loss_tx(df: pd.DataFrame, output: OutputTarget) -> None:
    """
    Loss（X軸）vs TX Power（Y軸）の散布図を Band 別カラーで描画する。

    ■ 可視化の目的:
      - 減衰量と送信電力の相関関係を可視化
      - Band ごとに傾向が異なる場合（特定バンドで補正特性が違うなど）を発見
      - 同一 Loss 設定での Band 間 TX Power ばらつきを確認

    Parameters
    ----------
    df     : 型変換済みデータフレーム
    output : 保存先（ファイルパス or BytesIO）
    """
    bands   = sorted(df["band"].unique())
    # Band 数に応じた HUSL カラーパレット（視覚的に区別しやすい均等色相分布）
    palette = sns.color_palette("husl", len(bands))

    fig, ax = plt.subplots(figsize=(10, 6))

    for band, color in zip(bands, palette):
        sub = df[df["band"] == band]
        ax.scatter(
            sub["loss"], sub["tx_power"],
            label=band, color=color,
            alpha=0.65, s=40, edgecolors="white", linewidths=0.4,
        )

    ax.set_title("Loss vs TX Power (by Band)", fontsize=14, fontweight="bold")
    ax.set_xlabel("Loss (dB)", fontsize=12)
    ax.set_ylabel("TX Power (dBm)", fontsize=12)
    ax.legend(title="Band", bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=9)
    ax.grid(linestyle="--", alpha=0.4)
    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# グラフ 4: TX Power ヒストグラム
# =============================================================================

def plot_histogram_tx_power(df: pd.DataFrame, output: OutputTarget) -> None:
    """
    TX Power の度数分布ヒストグラムを Type 別に重ね描画する。

    ■ 可視化の目的:
      - TX Power の分布形状（正規分布からのずれ、多峰性など）を確認
      - LTE と CDMA の送信電力分布の差異を比較
      - 極端に離れた値（外れ値）の存在感を視覚的に確認

    Parameters
    ----------
    df     : 型変換済みデータフレーム
    output : 保存先（ファイルパス or BytesIO）
    """
    fig, ax = plt.subplots(figsize=(10, 5))

    for freq_type, grp in df.groupby("type"):
        color = _TYPE_COLORS.get(freq_type, _FALLBACK_COLOR)
        # alpha=0.6 で重ね描画しても両方の分布が見えるようにする
        ax.hist(
            grp["tx_power"].dropna(), bins=30,
            label=freq_type, color=color, alpha=0.6, edgecolor="white", linewidth=0.5,
        )

    ax.set_title("TX Power Distribution (Histogram)", fontsize=14, fontweight="bold")
    ax.set_xlabel("TX Power (dBm)", fontsize=12)
    ax.set_ylabel("Count", fontsize=12)
    ax.legend(title="Type")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# グラフ 5: Error Rate ヒートマップ（Band × Loss）
# =============================================================================

def plot_heatmap_error(df: pd.DataFrame, output: OutputTarget) -> None:
    """
    Band（行）× Loss（列）の平均 Error Rate をヒートマップで可視化する。

    ■ 可視化の目的:
      - どの Band × Loss の組み合わせでエラーレートが高くなるかを一覧確認
      - 特定 Band の高減衰時における品質劣化の顕著さを比較
      - テスト条件の網羅性確認（未テストのセルが空白で現れる）

    ■ 実装ノート:
      - pivot_table で Band-Loss の二次元集計を行い、平均値で色分け
      - 色マップ "YlOrRd"（黄→橙→赤）で値が大きいほど危険色になる
      - annot=True で各セルに数値を表示（3桁小数）

    Parameters
    ----------
    df     : 型変換済みデータフレーム
    output : 保存先（ファイルパス or BytesIO）
    """
    # Band × Loss の平均 Error Rate を算出（ピボット集計）
    pivot = df.pivot_table(
        values="error_rate", index="band", columns="loss", aggfunc="mean"
    )
    nrows, ncols = pivot.shape

    # 行・列数に応じてフィギュアサイズを動的調整
    fig, ax = plt.subplots(figsize=(max(7, ncols * 1.2), max(4, nrows * 0.8)))

    sns.heatmap(
        pivot,
        annot=True,                              # セルに数値を表示
        fmt=".3f",                               # 小数 3 桁
        cmap="YlOrRd",                           # 値大 = 赤（危険）
        linewidths=0.5,                          # セル境界線
        ax=ax,
        cbar_kws={"label": "Mean Error Rate (%)"},
    )

    ax.set_title("Mean Error Rate Heatmap (Band × Loss)", fontsize=14, fontweight="bold")
    ax.set_xlabel("Loss (dB)", fontsize=12)
    ax.set_ylabel("Band", fontsize=12)
    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# グラフ 6: Band 別平均 TX Power 棒グラフ
# =============================================================================

def plot_bar_tx_band(df: pd.DataFrame, output: OutputTarget) -> None:
    """
    Band 別の平均 TX Power を棒グラフで表示する（エラーバー = 標準偏差）。

    ■ 可視化の目的:
      - 各 Band の平均送信電力を一覧比較
      - エラーバー（標準偏差）でばらつきの大きさを確認
      - 規格上限（TX_POWER_MAX_DBM）と視覚的に比較しやすい形式

    Parameters
    ----------
    df     : 型変換済みデータフレーム
    output : 保存先（ファイルパス or BytesIO）
    """
    band_order = sorted(df["band"].unique())

    # Band ごとに所属 Type, 平均, 標準偏差, カラーを算出
    band_type = {b: df.loc[df["band"] == b, "type"].iloc[0] for b in band_order}
    means  = [df.loc[df["band"] == b, "tx_power"].mean() for b in band_order]
    stds   = [df.loc[df["band"] == b, "tx_power"].std()  for b in band_order]
    colors = [_TYPE_COLORS.get(band_type[b], _FALLBACK_COLOR) for b in band_order]

    fig, ax = plt.subplots(figsize=(max(10, len(band_order) * 1.4), 6))

    ax.bar(
        band_order, means,
        yerr=stds,           # エラーバーに標準偏差を使用
        color=colors,
        edgecolor="white",
        linewidth=0.8,
        capsize=5,           # エラーバーのキャップ幅
        alpha=0.85,
    )

    _add_type_legend(ax, df)
    ax.set_title("Mean TX Power per Band (± Std Dev)", fontsize=14, fontweight="bold")
    ax.set_xlabel("Band", fontsize=12)
    ax.set_ylabel("Mean TX Power (dBm)", fontsize=12)
    ax.tick_params(axis="x", rotation=30)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    _save(fig, output)


# =============================================================================
# 内部ユーティリティ
# =============================================================================

def _add_type_legend(ax: plt.Axes, df: pd.DataFrame) -> None:
    """
    グラフに Type（LTE/CDMA）のカラー凡例を追加する。

    データに含まれる Type のみ凡例に表示するため、
    df["type"] に存在する種別のみを対象とする。
    """
    handles = [
        mpatches.Patch(color=c, label=t)
        for t, c in _TYPE_COLORS.items()
        if t in df["type"].values
    ]
    ax.legend(handles=handles, title="Type", loc="upper right")


def _save(fig: plt.Figure, output: OutputTarget) -> None:
    """
    グラフをファイルパスまたは BytesIO バッファに保存する。

    ■ 分岐ロジック:
      - output が write メソッドを持つ（BytesIO など）場合:
        → format="png" を明示してメモリ上の PNG データとして書き込む
        → Web API がこのバッファを base64 エンコードして返す
      - output が文字列の場合:
        → ファイルシステムに PNG として保存する
        → 出力ディレクトリが存在しない場合は自動作成する

    dpi=150 は品質とファイルサイズのバランスを考慮した値。
    bbox_inches="tight" で軸ラベルや凡例が切れないようにする。
    """
    if hasattr(output, "write"):
        # BytesIO などのバッファへ書き込む（Web API 向け）
        fig.savefig(output, dpi=150, bbox_inches="tight", format="png")
    else:
        # ファイルパスへ保存（CLI 向け）
        os.makedirs(os.path.dirname(str(output)) or ".", exist_ok=True)
        fig.savefig(str(output), dpi=150, bbox_inches="tight")
        print(f"[analyzer] グラフを保存しました → {output}")
    plt.close(fig)   # メモリリーク防止のため Figure オブジェクトを明示的に解放
