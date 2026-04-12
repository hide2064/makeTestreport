"""
llm_client.py
Ollama を使ったローカル LLM への問い合わせと、
無線技術者視点の分析プロンプト構築を担う。
"""

from typing import Any

import ollama


# --------------------------------------------------------------------------- #
# システムプロンプト
# --------------------------------------------------------------------------- #

_SYSTEM_PROMPT = """\
あなたは無線通信システムのテスト・品質管理の専門エンジニアです。
Anritsu MT8821C を使用した無線機器の測定データを分析し、
RF技術者・品質保証エンジニアの視点で技術的な考察を行います。

回答は日本語で行い、以下を心がけてください。
- 統計数値を根拠にした具体的な言及
- 3GPP / CDMA 規格に基づいた規格適合性の評価
- 問題点がある場合は原因の仮説と推奨アクションの提示
"""


# --------------------------------------------------------------------------- #
# プロンプト構築
# --------------------------------------------------------------------------- #

def build_analysis_prompt(
    stats: dict[str, Any],
    df_summary: str,
    extra_prompt: str = "",
) -> str:
    """
    統計情報から LLM 向け分析プロンプトを構築する。

    数値データのみをテキストで渡すことで、Local LLM のメモリ負荷を抑える。

    Parameters
    ----------
    stats        : compute_statistics() の戻り値
    df_summary   : データ概要テキスト
    extra_prompt : ユーザーが追加した分析視点（空文字の場合は無視）
    """
    tx = stats["tx_power"]

    # Band 別 TX Power テーブル
    band_lines = [
        f"  - {band}: 平均={s['mean']:.2f} dBm, 標準偏差={s['std']:.2f},"
        f" 最小={s['min']:.2f}, 最大={s['max']:.2f}"
        for band, s in stats.get("tx_power_by_band", {}).items()
    ]
    band_block = "\n".join(band_lines) or "  （データなし）"

    # TX Power Mode 別テーブル
    mode_lines = [
        f"  - Mode {mode}: 平均={s['mean']:.2f} dBm, 標準偏差={s['std']:.2f},"
        f" 最小={s['min']:.2f}, 最大={s['max']:.2f}"
        for mode, s in stats.get("tx_power_by_mode", {}).items()
    ]
    mode_block = "\n".join(mode_lines) or "  （データなし）"

    # Combination（APL）別出現回数テーブル
    combo_counts = stats.get("combination_counts", {})
    no_combo     = stats.get("no_combination_count", 0)
    combo_lines  = [
        f"  - {apl}: {cnt} 件"
        for apl, cnt in sorted(combo_counts.items(), key=lambda x: -x[1])
    ]
    combo_lines.append(f"  - APLなし: {no_combo} 件")
    combo_block = "\n".join(combo_lines) or "  （データなし）"

    # TX Power 異常値の文字列化
    outlier_str = (
        f"  検出値 (dBm): {tx['outlier_values']}"
        if tx["outlier_values"]
        else "  異常値なし"
    )

    # Pass/Fail 判定テーブル
    pf_lines: list[str] = []
    for band, combos in stats.get("passfall_by_band", {}).items():
        pf_lines.append(f"  [{band}]  基準(LCDOff平均): {next(iter(combos.values()))['lcdoff_avg']:.2f} dBm")
        for combo, r in combos.items():
            thr_note = "Camera許容+5" if r["threshold"] == 5.0 else "通常許容+3"
            pf_lines.append(
                f"    - {combo}: 平均={r['avg']:.2f} dBm,"
                f" Δ={r['diff']:+.2f} dBm ({thr_note}) → {r['result']}  [n={r['n']}]"
            )
    pf_block = "\n".join(pf_lines) or "  （LCDOff データ不足のため判定不可）"

    prompt = f"""\
以下は Anritsu MT8821C による LTE 無線機器測定データの統計分析結果です。
無線技術者・品質保証エンジニアの視点で、測定値の傾向と特異点を考察してください。

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
【試験仕様】
  測定方式: TX Power を -75 dBm から徐々に低下させ、端末応答が消失した時点
           （-100 dBm 前後）までの値をアンテナ性能値として評価する。
  Pass/Fail 基準:
    基準値: 同一 Band における LCDOff の平均 TX Power
    差分  : 対象Combination平均 - LCDOff平均
    通常APL      : 差分 ≤ +3 dBm → Pass
    Camera系APL  : 差分 ≤ +5 dBm → Pass（端末内振動妨害を許容）
    外れ値       : IQR 法で検出し、重要情報として別枠で分析する

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
【測定データ概要】
{df_summary}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
【TX Power 統計】(dBm)
  全体平均  : {tx['mean']} dBm
  標準偏差  : {tx['std']} dBm
  最小値    : {tx['min']} dBm
  最大値    : {tx['max']} dBm
  中央値    : {tx['median']} dBm
  異常値数  : {tx['outlier_count']} 件 (IQR法)
{outlier_str}

【Band 別 TX Power】
{band_block}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
【TX Power Mode 別統計】
{mode_block}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
【Combination Pass/Fail 判定結果】
{pf_block}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
【Combination（同時起動 APL）別出現件数】
{combo_block}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
以下の観点で考察してください:

1. **Pass/Fail 判定の評価**
   各 Band の Combination 別 Pass/Fail 結果を評価し、NG 項目がある場合は
   その原因（APL の干渉電波・物理振動・消費電力増加など）と対策を述べる。
   Camera 系 APL は +5 dBm 許容であるが、それに迫る差分がある場合も言及する。

2. **異常値の分析**
   IQR 法で検出された外れ値の技術的原因を考察する。
   （PA 不良・校正ずれ・送信電力制御の誤動作・測定環境ノイズ等）
   どの Band・Combination で発生しているかを評価する。

3. **Band 間比較**
   Band 別の TX Power 平均・標準偏差を比較し、特定の Band に
   問題や傾向が見られないか指摘する。

4. **TX Power Mode（0 vs Max）評価**
   送信電力モードの違いが TX Power 分布に与える影響を考察する。

5. **推奨アクション**
   NG 判定項目・異常値・特異傾向に対し、品質改善や追加調査が必要な
   具体的なアクションを提示する。
"""

    # ユーザー追加プロンプトを末尾に付加
    if extra_prompt.strip():
        prompt += (
            "\n\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "## 追加分析指示（ユーザー指定）\n\n"
            f"{extra_prompt.strip()}\n"
        )

    return prompt


# --------------------------------------------------------------------------- #
# LLM 問い合わせ
# --------------------------------------------------------------------------- #

def query_llm(
    prompt: str,
    model: str = "gemma4",
    temperature: float = 0.3,
) -> str:
    """
    Ollama のローカル LLM にプロンプトを送信し、考察テキストを返す。

    Ollama が起動していない場合や指定モデルが存在しない場合は
    エラーメッセージ文字列を返す（例外は送出しない）。

    事前準備:
        ollama serve          # Ollama デーモンを起動
        ollama pull llama3.2  # モデルをダウンロード
    """
    try:
        response = ollama.chat(
            model=model,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user",   "content": prompt},
            ],
            options={"temperature": temperature},
        )
        return response.message.content

    except ollama.ResponseError as e:
        err_str = str(e).lower()
        if "memory" in err_str:
            return (
                f"**[LLM エラー]** メモリ不足のためモデル `{model}` を起動できません。\n\n"
                f"より小さいモデル（例: `qwen2.5:7b` や `mistral`）を"
                f"**② AI エンジン設定** からダウンロードして選択してください。\n\n"
                f"（詳細: {e}）"
            )
        return (
            f"**[LLM エラー]** モデル `{model}` を実行できませんでした。\n\n"
            f"モデルがインストール済みか **② AI エンジン設定** で確認し、"
            f"未インストールの場合は「ダウンロード」ボタンを押してください。\n\n"
            f"（詳細: {e}）"
        )
    except Exception as e:
        return (
            f"**[LLM 接続エラー]** Ollama サービスに接続できませんでした。\n\n"
            f"Docker コンテナが起動しているか確認してください。"
            f"（エラー詳細: `{e}`）"
        )
