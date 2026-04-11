# =============================================================================
# backend/generate_sample_data.py  ―  MT8821C 形式サンプルデータ生成
#
# 目的:
#   実機 CSV がない状態でツールを試すためのダミーデータを生成する。
#   LTE 5バンド + CDMA 2バンドの測定値を模擬し、意図的な外れ値と
#   エラースパイクを挿入することで異常値検出の動作確認ができる。
#
# 出力 CSV カラム:
#   datetime, type, band, loss, tx_power, obw, error_rate
# =============================================================================

import os
import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


# ─── 各バンドの設計値 ─────────────────────────────────────────────────────────
# キー: バンド名
# 値  : (TX Power平均[dBm], 標準偏差[dBm], OBW基準値[MHz])
#
# TX Power はバンドごとの実機典型値、OBW はチャネル帯域幅規格値を使用。
_BAND_PARAMS: dict[str, tuple[float, float, float]] = {
    # LTE バンド (3GPP TS 36.101 ベース)
    "Band1":  (20.5, 1.2, 10.0),   # 2.1 GHz帯 — 日本の標準的 LTE バンド
    "Band3":  (20.8, 1.0, 10.0),   # 1.8 GHz帯
    "Band7":  (19.8, 1.5, 20.0),   # 2.6 GHz帯 — 広帯域 20 MHz
    "Band21": (20.2, 0.9,  5.0),   # 1.5 GHz帯 — NTTドコモ系
    "Band28": (20.0, 1.3, 10.0),   # 700 MHz帯 — プラチナバンド
    # CDMA2000 バンド
    "BC0":    (21.0, 1.4,  1.25),  # 800 MHz帯 CDMA2000
    "BC6":    (20.6, 1.2,  1.25),  # 2.1 GHz帯 CDMA2000
}

# 周波数種別 → 所属バンドのマッピング
_BANDS_BY_TYPE: dict[str, list[str]] = {
    "LTE":  ["Band1", "Band3", "Band7", "Band21", "Band28"],
    "CDMA": ["BC0", "BC6"],
}

# MT8821C の減衰設定ステップ候補値 (dB)
_LOSS_CANDIDATES = [0, 3, 6, 10, 20, 30]


def generate_sample_data(
    n_samples: int = 200,
    output_path: str = "output/sample_data.csv",
    seed: int = 42,
) -> pd.DataFrame:
    """
    MT8821C 測定結果を模擬したサンプル CSV を生成する。

    ■ 外れ値の挿入ロジック:
      - インデックス 30, 75, 120, 165 番のレコードに ±8～10 dBm のオフセットを加算
      - これにより IQR 法の異常値検出が正しく動作するかを確認できる

    ■ Error Rate スパイクのロジック:
      - レコード 100～119 番と loss >= 20 dB の区間で指数分布の平均を大きくする
      - 時系列グラフのスパイク強調マーカーが表示されることを確認できる

    Parameters
    ----------
    n_samples   : 生成するレコード数
    output_path : 出力 CSV パス（ディレクトリが存在しない場合は自動作成）
    seed        : 乱数シード（再現性確保）

    Returns
    -------
    pd.DataFrame : datetime 列が datetime64 型に変換されたデータフレーム
    """
    # 乱数シードを固定して同じ入力で同じデータが生成されるようにする
    random.seed(seed)
    np.random.seed(seed)

    # 外れ値を挿入するインデックスとオフセット量のマッピング
    outlier_map = dict(zip([30, 75, 120, 165], [8, -10, 9, -8]))

    start_time = datetime(2024, 1, 15, 8, 0, 0)
    records = []

    for i in range(n_samples):
        # ─ 測定条件をランダムに決定 ─────────────────────────────────────
        freq_type = random.choice(list(_BANDS_BY_TYPE.keys()))
        band      = random.choice(_BANDS_BY_TYPE[freq_type])
        tx_mean, tx_std, obw_base = _BAND_PARAMS[band]

        # 測定日時は前レコードから約 3 分後（微小揺らぎ付き）
        ts   = start_time + timedelta(minutes=i * 3 + random.randint(0, 2))
        loss = random.choice(_LOSS_CANDIDATES)

        # ─ TX Power を生成 ──────────────────────────────────────────────
        # バンド設計値を中心とした正規分布でばらつきを再現
        tx_power = np.random.normal(tx_mean, tx_std)
        if i in outlier_map:
            tx_power += outlier_map[i]   # 意図的な外れ値を注入
        tx_power = round(tx_power, 2)

        # ─ OBW を生成 ─────────────────────────────────────────────────
        # OBW は規格値まわりに微小なばらつき（標準偏差 0.04 MHz）
        obw = round(obw_base + np.random.normal(0, 0.04), 3)

        # ─ Error Rate を生成 ─────────────────────────────────────────
        # 指数分布を使用: 通常は低め、スパイク区間・高減衰時は高め
        if 100 <= i < 120 or loss >= 20:
            error_rate = round(float(np.random.exponential(0.4)), 4)   # スパイク
        else:
            error_rate = round(float(np.random.exponential(0.03)), 4)  # 通常

        records.append({
            "datetime":   ts.strftime("%Y-%m-%d %H:%M:%S"),
            "type":       freq_type,
            "band":       band,
            "loss":       loss,
            "tx_power":   tx_power,
            "obw":        obw,
            "error_rate": error_rate,
        })

    df = pd.DataFrame(records)
    df["datetime"] = pd.to_datetime(df["datetime"])

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"[generate] {len(df)} レコードを生成しました → {output_path}")
    return df


if __name__ == "__main__":
    generate_sample_data()
