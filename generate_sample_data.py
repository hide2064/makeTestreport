"""
generate_sample_data.py
MT8821C形式のサンプル測定データを生成する。

生成されるCSVのカラム:
  datetime   : 試験日時 (YYYY-MM-DD HH:MM:SS)
  type       : 周波数種別 (LTE / CDMA)
  band       : バンド名
  loss       : 減衰設定 (dB)
  tx_power   : 送信電力 (dBm)
  obw        : 占有帯域幅 (MHz)
  error_rate : BER/BLER (%)
"""

import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


# Band ごとの設計値 (tx_power平均[dBm], 標準偏差, OBW[MHz])
_BAND_PARAMS: dict[str, tuple[float, float, float]] = {
    # LTE
    "Band1":  (20.5, 1.2, 10.0),
    "Band3":  (20.8, 1.0, 10.0),
    "Band7":  (19.8, 1.5, 20.0),
    "Band21": (20.2, 0.9,  5.0),
    "Band28": (20.0, 1.3, 10.0),
    # CDMA
    "BC0":    (21.0, 1.4,  1.25),
    "BC6":    (20.6, 1.2,  1.25),
}

_BANDS_BY_TYPE: dict[str, list[str]] = {
    "LTE":  ["Band1", "Band3", "Band7", "Band21", "Band28"],
    "CDMA": ["BC0", "BC6"],
}

# 減衰設定の候補値 (dB)
_LOSS_CANDIDATES = [0, 3, 6, 10, 20, 30]


def generate_sample_data(
    n_samples: int = 200,
    output_path: str = "output/sample_data.csv",
    seed: int = 42,
) -> pd.DataFrame:
    """
    MT8821C の測定結果を模擬したサンプルCSVを生成する。

    意図的に挿入する異常:
      - 数点の TX Power 外れ値（±8〜10 dBm）
      - サンプル 100〜119 番付近での error_rate スパイク（減衰大時の品質劣化を模擬）

    Parameters
    ----------
    n_samples   : 生成するレコード数
    output_path : 出力CSVパス
    seed        : 乱数シード

    Returns
    -------
    pd.DataFrame : 生成したデータ（datetime 列は datetime64 型）
    """
    random.seed(seed)
    np.random.seed(seed)

    # 異常値を挿入するインデックス
    outlier_indices = {30, 75, 120, 165}
    outlier_offsets = [8, -10, 9, -8]

    start_time = datetime(2024, 1, 15, 8, 0, 0)
    records = []

    for i in range(n_samples):
        freq_type = random.choice(list(_BANDS_BY_TYPE.keys()))
        band = random.choice(_BANDS_BY_TYPE[freq_type])
        tx_mean, tx_std, obw_base = _BAND_PARAMS[band]

        ts = start_time + timedelta(minutes=i * 3 + random.randint(0, 2))
        loss = random.choice(_LOSS_CANDIDATES)

        # TX Power — 異常値インデックスには大きなオフセットを付加
        tx_power = np.random.normal(tx_mean, tx_std)
        if i in outlier_indices:
            idx = list(outlier_indices).index(i)
            tx_power += outlier_offsets[idx]
        tx_power = round(tx_power, 2)

        # OBW — 基準値まわりに微小なばらつき
        obw = round(obw_base + np.random.normal(0, 0.04), 3)

        # Error Rate — 高減衰帯（loss >= 20）や特定区間でスパイク
        if 100 <= i < 120 or loss >= 20:
            error_rate = round(float(np.random.exponential(0.4)), 4)
        else:
            error_rate = round(float(np.random.exponential(0.03)), 4)

        records.append(
            {
                "datetime": ts.strftime("%Y-%m-%d %H:%M:%S"),
                "type": freq_type,
                "band": band,
                "loss": loss,
                "tx_power": tx_power,
                "obw": obw,
                "error_rate": error_rate,
            }
        )

    df = pd.DataFrame(records)
    df["datetime"] = pd.to_datetime(df["datetime"])

    import os
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"[generate] {len(df)} レコードを生成しました → {output_path}")
    return df


if __name__ == "__main__":
    generate_sample_data()
