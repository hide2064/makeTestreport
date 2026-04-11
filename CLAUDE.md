# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 概要

Anritsu MT8821C から出力された無線測定結果（CSV）を読み込み、統計グラフの生成と Local LLM（Ollama）による考察レポートを自動作成するツール。

## セットアップ

```bash
pip install -r requirements.txt

# Ollama デーモンを起動し、使用するモデルをダウンロード
ollama serve
ollama pull gemma4     # デフォルト（多言語・構造化推論向け）
# ollama pull qwen3    # 日本語技術文書に特に有効な代替モデル
# ollama pull mistral  # 軽量・高速な代替モデル
```

## 実行

```bash
# サンプルデータを自動生成して分析（output/ に結果を出力）
python main.py

# 既存 CSV を指定して分析
python main.py --csv /path/to/measurement.csv

# LLM モデルを変更
python main.py --model mistral

# LLM 考察をスキップ（グラフとレポートのみ）
python main.py --no-llm

# 出力先を変更
python main.py --output-dir /tmp/results
```

## ファイル構成とアーキテクチャ

| ファイル | 役割 |
|---|---|
| `config.py` | 全設定値の集約（LLMモデル名・IQR倍率・規格閾値・出力パス） |
| `generate_sample_data.py` | MT8821C形式のサンプルCSVを生成。異常値を意図的に挿入 |
| `analyzer.py` | CSV読み込み・IQR法異常値検出・統計算出・グラフ生成（Matplotlib/Seaborn） |
| `llm_client.py` | 統計テキストを Ollama に送信し考察を取得。プロンプトも本ファイルで管理 |
| `report_generator.py` | 統計サマリー・グラフ・LLM考察を Markdown レポートに結合 |
| `main.py` | 上記モジュールを順に呼び出すメインフロー（CLI引数処理含む） |

## データ仕様

入力 CSV のカラム:

| カラム | 型 | 説明 |
|---|---|---|
| `datetime` | str / datetime | 試験日時 |
| `type` | str | 周波数種別（`LTE` / `CDMA`） |
| `band` | str | バンド名（例: `Band1`, `BC0`） |
| `loss` | float | 減衰設定 (dB) |
| `tx_power` | float | 送信電力 (dBm) |
| `obw` | float | 占有帯域幅 (MHz) |
| `error_rate` | float | BER/BLER (%) |

## 異常値定義

`config.py` の `ANOMALY_IQR_FACTOR`（デフォルト 1.5）で制御する IQR 法を使用。  
`Q1 - 1.5×IQR < x < Q3 + 1.5×IQR` の範囲外を異常値と判定。値を `1.0` にするとより厳しく検出する。

## LLM メモリ対策

画像をそのまま LLM に渡さず、統計テキスト（平均・標準偏差・異常値リストなど）のみを入力する。  
プロンプトの構造は `llm_client.py:build_analysis_prompt()` で管理する。
