#!/usr/bin/env python3
"""
main.py — MT8821C 無線測定結果 自動分析・可視化ツール

使い方:
  # サンプルデータを自動生成して分析（Ollama LLM あり）
  python main.py

  # 既存 CSV を指定して分析
  python main.py --csv /path/to/measurement.csv

  # 使用する LLM モデルを変更（デフォルト: llama3.2）
  python main.py --model mistral

  # LLM 考察をスキップ（グラフとレポートのみ生成）
  python main.py --no-llm

  # 出力先ディレクトリを変更
  python main.py --output-dir /tmp/results
"""

import argparse
import os
import sys

import pandas as pd

import config
from analyzer import (
    compute_statistics,
    load_data,
    plot_error_rate_timeseries,
    plot_tx_power_boxplot,
)
from generate_sample_data import generate_sample_data
from llm_client import build_analysis_prompt, query_llm
from report_generator import generate_markdown_report


def _build_df_summary(df: pd.DataFrame) -> str:
    """DataFrame の概要を Markdown 向けテキストとして返す。"""
    return (
        f"- 総測定件数: {len(df):,} 件\n"
        f"- 測定期間: {df['datetime'].min().strftime('%Y-%m-%d %H:%M')}"
        f" 〜 {df['datetime'].max().strftime('%Y-%m-%d %H:%M')}\n"
        f"- 周波数種別: {', '.join(sorted(df['type'].unique()))}\n"
        f"- Band: {', '.join(sorted(df['band'].unique()))}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="MT8821C 無線測定結果 自動分析・可視化ツール",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--csv",        type=str,  default=None,             help="入力 CSV ファイルパス（省略時はサンプルデータを生成）")
    parser.add_argument("--model",      type=str,  default=config.LLM_MODEL, help=f"Ollama モデル名 (デフォルト: {config.LLM_MODEL})")
    parser.add_argument("--no-llm",     action="store_true",                 help="LLM 考察をスキップ")
    parser.add_argument("--output-dir", type=str,  default=config.OUTPUT_DIR, help=f"出力ディレクトリ (デフォルト: {config.OUTPUT_DIR})")
    args = parser.parse_args()

    out = args.output_dir
    os.makedirs(out, exist_ok=True)

    # ── Step 1: データ準備 ─────────────────────────────────────────────────
    print("=" * 55)
    print(" MT8821C 無線測定 自動分析ツール")
    print("=" * 55)

    if args.csv:
        print(f"\n[1/4] CSV を読み込み中: {args.csv}")
        if not os.path.exists(args.csv):
            print(f"      ERROR: ファイルが見つかりません → {args.csv}", file=sys.stderr)
            sys.exit(1)
        df = load_data(args.csv)
    else:
        print("\n[1/4] サンプルデータを生成中...")
        sample_csv = os.path.join(out, config.SAMPLE_CSV_FILENAME)
        df = generate_sample_data(output_path=sample_csv)

    print(f"      {len(df):,} レコード読み込み完了")
    print(f"      Types : {sorted(df['type'].unique())}")
    print(f"      Bands : {sorted(df['band'].unique())}")
    print(f"      期間  : {df['datetime'].min()} 〜 {df['datetime'].max()}")

    df_summary = _build_df_summary(df)

    # ── Step 2: 統計分析 ───────────────────────────────────────────────────
    print(f"\n[2/4] 統計分析中 (IQR factor={config.ANOMALY_IQR_FACTOR})...")
    stats = compute_statistics(df, iqr_factor=config.ANOMALY_IQR_FACTOR)
    print(f"      TX Power  異常値: {stats['tx_power']['outlier_count']} 件")
    print(f"      OBW       異常値: {stats['obw']['outlier_count']} 件")
    print(f"      Error Rate異常値: {stats['error_rate']['outlier_count']} 件")

    # ── Step 3: グラフ生成 ─────────────────────────────────────────────────
    print("\n[3/4] グラフ生成中...")
    boxplot_path     = os.path.join(out, config.GRAPH_BOX_FILENAME)
    timeseries_path  = os.path.join(out, config.GRAPH_TIMESERIES_FILENAME)
    plot_tx_power_boxplot(df, boxplot_path)
    plot_error_rate_timeseries(df, timeseries_path)

    # ── Step 4: LLM 考察 ───────────────────────────────────────────────────
    if args.no_llm:
        print("\n[4/4] LLM 分析をスキップ (--no-llm)")
        llm_text = "_LLM 分析はスキップされました（`--no-llm` オプション）_"
    else:
        print(f"\n[4/4] LLM 考察中 (モデル: {args.model}) ...")
        print("      ※ 初回実行時はモデルのロードに時間がかかる場合があります")
        prompt   = build_analysis_prompt(stats, df_summary)
        llm_text = query_llm(prompt, model=args.model, temperature=config.LLM_TEMPERATURE)

    # ── Step 5: レポート生成 ───────────────────────────────────────────────
    report_path = os.path.join(out, config.REPORT_FILENAME)
    generate_markdown_report(
        stats=stats,
        llm_analysis=llm_text,
        boxplot_path=boxplot_path,
        timeseries_path=timeseries_path,
        output_path=report_path,
        df_summary=df_summary,
        llm_model=args.model if not args.no_llm else "（スキップ）",
    )

    print("\n" + "=" * 55)
    print(" 完了")
    print("=" * 55)
    print(f"  レポート   : {report_path}")
    print(f"  グラフ(1)  : {boxplot_path}")
    print(f"  グラフ(2)  : {timeseries_path}")
    print()


if __name__ == "__main__":
    main()
