#!/usr/bin/env python3
# =============================================================================
# backend/main.py  ―  MT8821C 無線測定結果 自動分析・可視化 CLI ツール
#
# 機能概要:
#   1. MT8821C が出力した CSV を読み込み（または自動生成サンプルを使用）
#   2. IQR 法による異常値検出と統計サマリーを算出
#   3. 統計グラフ（箱ひげ図・時系列）を PNG ファイルとして保存
#   4. Ollama の Local LLM に統計テキストを送信し考察を取得
#   5. 結果を Markdown レポートとして output/ に保存
#
# 使い方:
#   # サンプルデータを自動生成して分析（output/ に結果を出力）
#   python main.py
#
#   # 既存 CSV を指定して分析
#   python main.py --csv /path/to/measurement.csv
#
#   # LLM モデルを変更（デフォルト: gemma4）
#   python main.py --model qwen3
#
#   # LLM 考察をスキップ（グラフとレポートのみ生成）
#   python main.py --no-llm
#
#   # 出力先ディレクトリを変更
#   python main.py --output-dir /tmp/results
#
# 注意:
#   このファイルは backend パッケージ内に配置されている。
#   プロジェクトルートの main.py（ラッパー）から呼び出すか、
#   python -m backend.main として実行すること。
# =============================================================================

import argparse
import os
import sys

import pandas as pd

# backend パッケージ内の各モジュールを相対インポート
from . import config
from .analyzer import (
    compute_statistics,
    load_data,
    plot_error_rate_timeseries,
    plot_tx_power_boxplot,
)
from .generate_sample_data import generate_sample_data
from .llm_client import build_analysis_prompt, query_llm
from .report_generator import generate_markdown_report


# =============================================================================
# ユーティリティ関数
# =============================================================================

def _build_df_summary(df: pd.DataFrame) -> str:
    """
    DataFrame の概要を Markdown 向け箇条書きテキストとして返す。

    LLM プロンプトおよびレポートの冒頭セクションに使用する。
    api.py の _build_summary() と同一ロジック（DRY 化のため共通化は将来課題）。
    """
    return (
        f"- 総測定件数: {len(df):,} 件\n"
        f"- 測定期間: {df['datetime'].min().strftime('%Y-%m-%d %H:%M')}"
        f" 〜 {df['datetime'].max().strftime('%Y-%m-%d %H:%M')}\n"
        f"- 周波数種別: {', '.join(sorted(df['type'].unique()))}\n"
        f"- Band: {', '.join(sorted(df['band'].unique()))}"
    )


# =============================================================================
# CLI エントリポイント
# =============================================================================

def main() -> None:
    """
    CLI のメインフロー。
    argparse でオプションを解析し、5 ステップの分析パイプラインを実行する。
    """
    # ── コマンドライン引数の定義 ──────────────────────────────────────────
    parser = argparse.ArgumentParser(
        description="MT8821C 無線測定結果 自動分析・可視化ツール",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--csv",
        type=str,
        default=None,
        help="入力 CSV ファイルパス（省略時はサンプルデータを自動生成）",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=config.LLM_MODEL,
        help=f"Ollama モデル名（デフォルト: {config.LLM_MODEL}）",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="LLM 考察をスキップしてグラフとレポートのみ生成する",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=config.OUTPUT_DIR,
        help=f"出力先ディレクトリ（デフォルト: {config.OUTPUT_DIR}）",
    )
    args = parser.parse_args()

    # 出力ディレクトリを作成（存在しない場合）
    out = args.output_dir
    os.makedirs(out, exist_ok=True)

    # ── ヘッダー表示 ──────────────────────────────────────────────────────
    print("=" * 55)
    print(" MT8821C 無線測定 自動分析ツール")
    print("=" * 55)

    # =========================================================================
    # Step 1: データ準備
    #   --csv オプションが指定された場合は既存 CSV を読み込む。
    #   省略された場合は generate_sample_data() でサンプルを自動生成する。
    #   サンプルデータは output/ 以下に CSV ファイルとして保存される。
    # =========================================================================
    if args.csv:
        print(f"\n[1/4] CSV を読み込み中: {args.csv}")
        # ファイル存在チェック（エラー終了で明確なメッセージを出す）
        if not os.path.exists(args.csv):
            print(f"      ERROR: ファイルが見つかりません → {args.csv}", file=sys.stderr)
            sys.exit(1)
        df = load_data(args.csv)
    else:
        print("\n[1/4] サンプルデータを生成中...")
        # サンプル CSV の保存先（output/<SAMPLE_CSV_FILENAME>）
        sample_csv = os.path.join(out, config.SAMPLE_CSV_FILENAME)
        df = generate_sample_data(output_path=sample_csv)

    # 読み込み結果の確認
    print(f"      {len(df):,} レコード読み込み完了")
    print(f"      Types : {sorted(df['type'].unique())}")
    print(f"      Bands : {sorted(df['band'].unique())}")
    print(f"      期間  : {df['datetime'].min()} 〜 {df['datetime'].max()}")

    # LLM プロンプトおよびレポート冒頭用の概要テキストを生成
    df_summary = _build_df_summary(df)

    # =========================================================================
    # Step 2: 統計分析
    #   IQR 法による異常値検出と各指標の統計値（平均・標準偏差・最大最小）を算出。
    #   IQR 倍率は config.ANOMALY_IQR_FACTOR（デフォルト 1.5）で制御する。
    # =========================================================================
    print(f"\n[2/4] 統計分析中 (IQR factor={config.ANOMALY_IQR_FACTOR})...")
    stats = compute_statistics(df, iqr_factor=config.ANOMALY_IQR_FACTOR)
    print(f"      TX Power  異常値: {stats['tx_power']['outlier_count']} 件")
    print(f"      OBW       異常値: {stats['obw']['outlier_count']} 件")
    print(f"      Error Rate異常値: {stats['error_rate']['outlier_count']} 件")

    # =========================================================================
    # Step 3: グラフ生成
    #   CLI では BytesIO ではなくファイルパス（str）を渡してPNG として保存する。
    #   Web API では同じ関数を BytesIO と組み合わせて base64 返却に使う（dual-mode）。
    # =========================================================================
    print("\n[3/4] グラフ生成中...")
    boxplot_path    = os.path.join(out, config.GRAPH_BOX_FILENAME)
    timeseries_path = os.path.join(out, config.GRAPH_TIMESERIES_FILENAME)
    plot_tx_power_boxplot(df, boxplot_path)        # Band 別 TX Power 箱ひげ図
    plot_error_rate_timeseries(df, timeseries_path) # Error Rate 時系列

    # =========================================================================
    # Step 4: LLM 考察
    #   --no-llm が指定された場合はスキップし、代替テキストをレポートに埋め込む。
    #   LLM には画像ではなく統計テキストのみを渡すことでメモリ消費を抑える。
    #   extra_prompt は CLI では空文字（Web UI 専用機能）。
    # =========================================================================
    if args.no_llm:
        print("\n[4/4] LLM 分析をスキップ (--no-llm)")
        llm_text = "_LLM 分析はスキップされました（`--no-llm` オプション）_"
    else:
        print(f"\n[4/4] LLM 考察中 (モデル: {args.model}) ...")
        print("      ※ 初回実行時はモデルのロードに時間がかかる場合があります")
        prompt   = build_analysis_prompt(stats, df_summary)
        llm_text = query_llm(prompt, model=args.model, temperature=config.LLM_TEMPERATURE)

    # =========================================================================
    # Step 5: レポート生成
    #   統計サマリー・グラフ（相対パスで参照）・LLM 考察を Markdown に結合する。
    #   output/<REPORT_FILENAME> として保存する。
    # =========================================================================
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

    # ── 完了メッセージ ────────────────────────────────────────────────────
    print("\n" + "=" * 55)
    print(" 完了")
    print("=" * 55)
    print(f"  レポート   : {report_path}")
    print(f"  グラフ(1)  : {boxplot_path}")
    print(f"  グラフ(2)  : {timeseries_path}")
    print()


if __name__ == "__main__":
    main()
