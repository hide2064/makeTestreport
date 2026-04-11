#!/usr/bin/env python3
# =============================================================================
# main.py  ―  プロジェクトルート CLI 起動ラッパー
#
# 役割:
#   backend/ パッケージを相対インポートで使うため、実際の CLI ロジックは
#   backend/main.py に集約している。このファイルはプロジェクトルートから
#   `python main.py` で実行できるようにするための薄いラッパー。
#
# 使い方:
#   python main.py                          # サンプルデータで分析
#   python main.py --csv data.csv           # CSV 指定
#   python main.py --model qwen3 --no-llm  # モデル変更・LLM スキップ
# =============================================================================

from backend.main import main

if __name__ == "__main__":
    main()
