# config.py — makeTestreport 設定ファイル

# --- 異常値検出 ---
# IQR法の倍率。1.5 が一般的、より厳しくする場合は 1.0 に下げる
ANOMALY_IQR_FACTOR: float = 1.5

# --- LLM 設定 ---
# `ollama list` で確認できるモデル名を指定。
# 変更する場合は --model オプションを使うか、この値を書き換える。
#
# 用途別おすすめモデル:
#   gemma4          … デフォルト。多言語・構造化推論に優れ、本ツールと相性が良い
#   qwen3 / qwen2.5 … 日本語技術文書の生成精度が高い。日本語レポートに特に有効
#   mistral         … 軽量で応答が速い。速度を優先したい場合に向く
#   llama3.3        … 汎用性が高く安定。モデルが見つからない場合のフォールバックに
LLM_MODEL: str = "gemma4"
# 低い値ほど出力が安定、高いほど多様な表現になる (0.0 〜 1.0)
LLM_TEMPERATURE: float = 0.3

# --- 出力先 ---
OUTPUT_DIR: str = "output"
REPORT_FILENAME: str = "report.md"
GRAPH_BOX_FILENAME: str = "tx_power_boxplot.png"
GRAPH_TIMESERIES_FILENAME: str = "error_rate_timeseries.png"
SAMPLE_CSV_FILENAME: str = "sample_data.csv"

# --- 無線規格参考閾値（3GPP / CDMA 準拠の目安値。実機に合わせて変更） ---
# TX Power 規格範囲 (dBm)
TX_POWER_MAX_DBM: float = 26.0
TX_POWER_MIN_DBM: float = -40.0
# Error Rate 上限 (%)
ERROR_RATE_MAX_PCT: float = 1.0
