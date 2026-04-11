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
    obw = stats["obw"]
    err = stats["error_rate"]

    # Band 別 TX Power テーブル
    band_lines = [
        f"  - {band}: 平均={s['mean']:.2f} dBm, 標準偏差={s['std']:.2f},"
        f" 最小={s['min']:.2f}, 最大={s['max']:.2f}"
        for band, s in stats.get("tx_power_by_band", {}).items()
    ]
    band_block = "\n".join(band_lines) or "  （データなし）"

    # Type 別 Error Rate テーブル
    type_lines = [
        f"  - {t}: 平均={s['mean']:.4f}%, 標準偏差={s['std']:.4f}%, 最大={s['max']:.4f}%"
        for t, s in stats.get("error_rate_by_type", {}).items()
    ]
    type_block = "\n".join(type_lines) or "  （データなし）"

    # TX Power 異常値の文字列化
    outlier_str = (
        f"  検出値 (dBm): {tx['outlier_values']}"
        if tx["outlier_values"]
        else "  異常値なし"
    )

    prompt = f"""\
以下は Anritsu MT8821C による無線機器測定データの統計分析結果です。
無線技術者・品質保証エンジニアの視点で、測定値が規格内かどうか、
および特異な傾向がないかを考察してください。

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
【占有帯域幅 (OBW) 統計】(MHz)
  全体平均  : {obw['mean']} MHz
  標準偏差  : {obw['std']} MHz
  最小値    : {obw['min']} MHz
  最大値    : {obw['max']} MHz
  異常値数  : {obw['outlier_count']} 件 (IQR法)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
【Error Rate 統計】(BER/BLER, %)
  全体平均  : {err['mean']} %
  標準偏差  : {err['std']} %
  最大値    : {err['max']} %
  異常値数  : {err['outlier_count']} 件 (IQR法)

【周波数種別別 Error Rate】
{type_block}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
以下の観点で考察してください:

1. **規格適合性**
   LTE (3GPP TS 36.101) および CDMA2000 の一般的な許容範囲と照らし合わせ、
   TX Power・OBW・Error Rate のそれぞれが規格内か評価する。

2. **異常値・特異傾向の原因仮説**
   TX Power の異常値として考えられる技術的な原因（PA不良、校正ずれ、
   フィーダ損失変動など）を挙げる。

3. **Band 間比較**
   Band 別の TX Power 平均・標準偏差を比較し、特定の Band に
   問題や傾向が見られないか指摘する。

4. **Error Rate 評価**
   BER/BLER の傾向から無線品質に懸念がないか評価する。
   スパイクが発生している場合は想定される原因を述べる。

5. **推奨アクション**
   品質改善や追加調査が必要な項目を具体的に提示する。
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
