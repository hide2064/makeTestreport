# =============================================================================
# backend/generate_sample_data.py  ―  MT8821C 形式サンプルデータ生成
#
# 目的:
#   実機 CSV がない状態でツールを試すためのダミーデータを生成する。
#   LTE 5バンド + CDMA 2バンドの測定値を模擬し、意図的な外れ値を
#   挿入することで異常値検出の動作確認ができる。
#
# 出力 CSV カラム:
#   datetime, type, band, channel, tx_power, tx_power_mode, combination
# =============================================================================

import os
import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


# ─── 周波数種別 → 所属バンドのマッピング（LTE のみ）────────────────────────
_BANDS_BY_TYPE: dict[str, list[str]] = {
    "LTE": ["Band1", "Band3", "Band7", "Band21", "Band28"],
}

# ─── バンド別チャネル番号候補（LTE EARFCN: 3GPP TS 36.101 Table 5.7.3-1 より）──
_BAND_CHANNELS: dict[str, list[int]] = {
    "Band1":  [18, 100, 200, 300, 400, 500, 599],   # 2.1 GHz帯
    "Band3":  [1200, 1350, 1500, 1650, 1800, 1949],  # 1.8 GHz帯
    "Band7":  [2750, 2900, 3050, 3200, 3350, 3449],  # 2.6 GHz帯
    "Band21": [1475, 1500, 1525, 1550, 1575],        # 1.5 GHz帯
    "Band28": [9210, 9300, 9435, 9550, 9659],        # 700 MHz帯
}

# ─── 送信電力モード ──────────────────────────────────────────────────────────
_TX_POWER_MODES = ["0", "Max"]

# ─── 測定中に起動しているスマートフォンAPL ──────────────────────────────────
_APL_LIST = [
    "LCDoff", "LCDOn", "Flash",
    "Main Camera-Rec", "Sub Camera-Rec",
    "Vibrate", "Music",
]


def generate_sample_data(
    n_samples: int = 200,
    output_path: str = "output/sample_data.csv",
    seed: int = 42,
) -> pd.DataFrame:
    """
    MT8821C 測定結果を模擬したサンプル CSV を生成する。

    ■ TX Power 分布ロジック:
      - -100 dBm を基準として +6 dBm の範囲（-100 〜 -94 dBm）
      - Beta(1, 8) 分布でスケールするため -100 付近に集中し、
        +6 側（-94 dBm）に近いほどレコード数が少ない（Error 値域）
      - インデックス 30, 75, 120, 165 番に意図的な外れ値（+4〜+5 dBm 追加）を挿入

    ■ Combination ロジック:
      - 0〜3 個の APL をランダムに組み合わせる
      - 確率: 0個(30%) / 1個(40%) / 2個(20%) / 3個(10%)

    Parameters
    ----------
    n_samples   : 生成するレコード数
    output_path : 出力 CSV パス（ディレクトリが存在しない場合は自動作成）
    seed        : 乱数シード（再現性確保）

    Returns
    -------
    pd.DataFrame : datetime 列が datetime64 型に変換されたデータフレーム
    """
    random.seed(seed)
    np.random.seed(seed)

    # 外れ値インデックス → 追加オフセット (dBm)
    outlier_map = {30: 4.5, 75: 5.2, 120: 4.8, 165: 5.5}

    # combination 個数の重み (0個, 1個) ― 各レコードは APL 1項目のみ
    combo_counts = [0, 1]
    combo_weights = [0.30, 0.70]

    start_time = datetime(2024, 1, 15, 8, 0, 0)
    records = []

    for i in range(n_samples):
        # ─ 測定条件をランダムに決定 ─────────────────────────────────────
        freq_type = random.choice(list(_BANDS_BY_TYPE.keys()))
        band      = random.choice(_BANDS_BY_TYPE[freq_type])
        channel   = random.choice(_BAND_CHANNELS[band])

        # 測定日時は前レコードから約 3 分後（微小揺らぎ付き）
        ts = start_time + timedelta(minutes=i * 3 + random.randint(0, 2))

        # ─ TX Power を生成 ──────────────────────────────────────────────
        # Beta(1, 8) × 6 → -100 dBm に集中し +6（-94 dBm）側が希少
        tx_base = -100.0 + float(np.random.beta(1, 8)) * 6.0
        if i in outlier_map:
            tx_base += outlier_map[i]   # 意図的な外れ値を注入
        tx_power = round(tx_base, 2)

        # ─ 送信電力モードを決定 ──────────────────────────────────────
        tx_power_mode = random.choice(_TX_POWER_MODES)

        # ─ Combination（同時起動 APL）を決定 ─────────────────────────
        # 1レコードにつき APL は最大1項目（空文字 = APLなし）
        n_apls = random.choices(combo_counts, weights=combo_weights, k=1)[0]
        combination = random.choice(_APL_LIST) if n_apls == 1 else ""

        records.append({
            "datetime":      ts.strftime("%Y-%m-%d %H:%M:%S"),
            "type":          freq_type,
            "band":          band,
            "channel":       channel,
            "tx_power":      tx_power,
            "tx_power_mode": tx_power_mode,
            "combination":   combination,
        })

    df = pd.DataFrame(records)
    df["datetime"] = pd.to_datetime(df["datetime"])

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"[generate] {len(df)} レコードを生成しました → {output_path}")
    return df


if __name__ == "__main__":
    generate_sample_data()
