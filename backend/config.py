# =============================================================================
# backend/config.py  ―  全設定値の一元管理
#
# 目的:
#   CLI (main.py) と Web API (api.py) が共通参照する設定定数をここに集約する。
#   値を変えたい場合はこのファイルだけ編集すれば全体に反映される。
# =============================================================================


# ─── 異常値検出 ───────────────────────────────────────────────────────────────

# IQR（四分位範囲）法の倍率。
#   判定式: Q1 - FACTOR×IQR  ＜  正常値  ＜  Q3 + FACTOR×IQR
#   1.5 が統計学の一般的な標準値。
#   より厳しく検出したい場合は 1.0 へ下げる（許容帯が狭くなる）。
#   緩めたい場合は 2.0 ～ 3.0 に上げる。
ANOMALY_IQR_FACTOR: float = 1.5


# ─── LLM（Ollama）設定 ────────────────────────────────────────────────────────

# `ollama list` で確認できるモデル名を指定する。
# CLI では --model オプションで、Web UI ではドロップダウンで実行時に上書き可能。
#
# 用途別おすすめモデル:
#   gemma4:e4b      … デフォルト。量子化版で軽量・高速、多言語対応・構造化推論に優れる
#   gemma4          … gemma4 フルサイズ（より高精度だが要スペック）
#   qwen3:8b        … 日本語技術文書の生成精度が高い。バランス重視の推奨 qwen モデル
#   qwen3:14b       … qwen3 の高精度版。VRAM 余裕がある場合に推奨
#   qwen2.5:7b      … 軽量 qwen。速度優先かつ日本語品質を求める場合
#   mistral         … 軽量・高速。速度優先の場合に向く
#   llama3.3        … 汎用フォールバック。他が動かないときに試す
LLM_MODEL: str = "gemma4:e4b"

# 生成テキストの温度パラメータ（0.0 ～ 1.0）。
#   低い値（0.1 ～ 0.3）→ 出力が安定・再現性が高い  ← 技術レポートにはこちら推奨
#   高い値（0.7 ～ 1.0）→ 多様な表現になるが一貫性が下がる場合がある
LLM_TEMPERATURE: float = 0.3


# ─── 出力パス設定 ─────────────────────────────────────────────────────────────

# CLI 実行時の出力先ディレクトリ（プロジェクトルートからの相対パス）
OUTPUT_DIR: str = "output"

# OUTPUT_DIR 以下に生成されるファイル名
REPORT_FILENAME: str           = "report.md"                 # Markdown レポート
GRAPH_BOX_FILENAME: str        = "tx_power_boxplot.png"      # TX Power 箱ひげ図
GRAPH_TIMESERIES_FILENAME: str = "error_rate_timeseries.png" # Error Rate 時系列
SAMPLE_CSV_FILENAME: str       = "sample_data.csv"           # 自動生成サンプルデータ


# ─── 無線規格参考閾値 ─────────────────────────────────────────────────────────
# 3GPP TS 36.101 / CDMA2000 準拠の目安値。実機仕様書に合わせて変更すること。

TX_POWER_MAX_DBM: float  = 26.0   # TX Power 上限 (dBm)
TX_POWER_MIN_DBM: float  = -40.0  # TX Power 下限 (dBm)
ERROR_RATE_MAX_PCT: float = 1.0   # Error Rate (BER/BLER) 許容上限 (%)
