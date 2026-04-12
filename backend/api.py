# =============================================================================
# backend/api.py  ―  MT8821C 無線測定分析 FastAPI バックエンド
#
# 機能概要:
#   1. CSV/Excel ファイルのアップロードを受け付け、統計分析・グラフ生成・
#      LLM 考察を行う REST API を提供する。
#   2. 非同期ジョブ方式（POST /api/analyze → GET /api/jobs/{id} ポーリング）と
#      同期方式（POST /api/analyze/sync）の両方に対応。
#   3. Vue 3 フロントエンドのビルド成果物（frontend/dist）が存在する場合は
#      SPA として静的配信する。
#
# 起動方法:
#   開発: uvicorn backend.api:app --reload --port 8000
#   本番: uvicorn backend.api:app --port 8000
#
# API エンドポイント一覧:
#   GET  /api/health          ヘルスチェック
#   GET  /api/models          利用可能な Ollama モデル一覧
#   GET  /api/chart-types     選択可能なグラフ種別一覧
#   POST /api/analyze         非同期分析ジョブ開始 → job_id 返却
#   GET  /api/jobs/{job_id}   ジョブ状態・結果ポーリング
#   GET  /api/jobs/{job_id}/export  Excel エクスポートダウンロード
#   POST /api/analyze/sync    同期分析（外部ツール連携用）
# =============================================================================

import base64
import io
import os
import uuid
from datetime import datetime
from typing import Any, Literal, Optional

import pandas as pd
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# backend パッケージ内モジュールを相対インポート
# （uvicorn backend.api:app で起動するため、パッケージとして解決される）
from . import config
from .analyzer import (
    compute_passfall,
    compute_statistics,
    plot_outlier_highlight,
    plot_passfall_band,
    plot_passfall_combination,
    plot_scatter_channel_tx,
    plot_tx_power_boxplot,
    plot_tx_power_by_mode,
)
from .llm_client import build_analysis_prompt, query_llm


# =============================================================================
# FastAPI アプリケーション初期化
# =============================================================================

app = FastAPI(
    title="MT8821C 無線測定分析 API",
    version="1.0.0",
    description=(
        "Anritsu MT8821C 測定データの統計分析・グラフ生成・LLM考察を行う REST API。\n\n"
        "非同期ジョブ方式と同期方式の両方をサポートする。"
    ),
)

# CORS ミドルウェア
#   - 開発中はフロントエンド（port 5173）からのリクエストを許可するため allow_origins="*"
#   - 本番環境では特定オリジン（例: "https://your-domain.com"）に制限することを推奨
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# グラフ種別レジストリ
#
# CHART_REGISTRY  : フロントエンドに返すメタ情報（ID・ラベル・説明・デフォルト選択）
# CHART_PLOTTERS  : グラフ ID → 描画関数のマッピング
#                   _generate_charts() から chart_id で plotter を動的解決する
# =============================================================================

CHART_REGISTRY: list[dict[str, str]] = [
    {
        "id":          "passfall_combination",
        "label":       "Combination Pass/Fail 判定（Band 別）",
        "description": "LCDOff 基準との差分で APL 別 Pass/Fail を判定（デフォルト選択）",
        "default":     "true",
    },
    {
        "id":          "outlier_highlight",
        "label":       "外れ値ハイライト（Band 別）",
        "description": "IQR 法で検出した外れ値を赤でハイライト・値と APL を注記（デフォルト選択）",
        "default":     "true",
    },
    {
        "id":          "boxplot_tx_power",
        "label":       "TX Power 箱ひげ図（Band 別）",
        "description": "Band 別の送信電力分布（外れ値マーク付き）",
        "default":     "false",
    },
    {
        "id":          "boxplot_tx_mode",
        "label":       "TX Power Mode 別比較",
        "description": "送信電力モード（0/Max）別の TX Power 分布",
        "default":     "false",
    },
    {
        "id":          "scatter_channel_tx",
        "label":       "Channel vs TX Power 散布図",
        "description": "チャネル番号と送信電力の関係を Band 別カラーで可視化",
        "default":     "false",
    },
]

# グラフ ID → 描画関数の対応表
CHART_PLOTTERS: dict[str, Any] = {
    "passfall_combination": plot_passfall_combination,
    "outlier_highlight":    plot_outlier_highlight,
    "boxplot_tx_power":     plot_tx_power_boxplot,
    "boxplot_tx_mode":      plot_tx_power_by_mode,
    "scatter_channel_tx":   plot_scatter_channel_tx,
}


# =============================================================================
# 推奨モデル定義
#
# Web UI の「② AI エンジン設定」に常に表示される候補リスト。
# installed フラグは GET /api/models 時に Ollama の実状態と突き合わせて付与する。
# =============================================================================

RECOMMENDED_MODELS: list[dict[str, str]] = [
    {"name": "gemma4:e4b",  "description": "デフォルト推奨・量子化版で軽量高速・多言語対応"},
    {"name": "gemma4",      "description": "フルサイズ・高精度（要スペック）"},
    {"name": "qwen3:8b",    "description": "日本語高品質・バランス重視（推奨 Qwen）"},
    {"name": "qwen3:14b",   "description": "日本語高精度・VRAM に余裕がある場合"},
    {"name": "qwen2.5:7b",  "description": "軽量日本語・速度優先"},
    {"name": "mistral",     "description": "軽量・高速"},
]


# =============================================================================
# ジョブ管理（インメモリ）
#
# 非同期分析ジョブはインメモリの辞書で管理する。
# サーバー再起動でジョブ履歴はリセットされる（設計上問題なし：短期ポーリング用途）。
# スケールアウトが必要になった場合は Redis 等の外部ストアへ移行すること。
# =============================================================================

class JobStatus(BaseModel):
    """ジョブの状態を表す Pydantic モデル。GET /api/jobs/{id} のレスポンス型。"""
    status:   Literal["queued", "processing", "done", "error"]
    progress: str = ""                   # UI に表示する進行状況メッセージ
    result:   Optional[dict[str, Any]] = None   # 完了時に格納される分析結果
    error:    Optional[str] = None       # エラー時のメッセージ

# job_id（UUID 文字列） → JobStatus のインメモリストア
_jobs: dict[str, JobStatus] = {}


class PullStatus(BaseModel):
    """モデル pull ジョブの状態。POST /api/models/pull のレスポンス・ポーリング用。"""
    status: Literal["pulling", "done", "error"]
    model:  str
    error:  Optional[str] = None

# pull_job_id → PullStatus のインメモリストア
_pull_jobs: dict[str, PullStatus] = {}


# =============================================================================
# エンドポイント定義
# =============================================================================

@app.get("/api/health", tags=["system"])
def health() -> dict:
    """
    サービス疎通確認エンドポイント。

    Docker healthcheck や外部監視ツールから `{"status": "ok"}` が返れば正常。
    """
    return {"status": "ok"}


@app.get("/api/models", tags=["config"])
def get_models() -> dict:
    """
    推奨モデル一覧をインストール状態付きで返す。

    RECOMMENDED_MODELS をベースに、Ollama のインストール済みモデルと突き合わせて
    installed フラグを付与する。インストール済みだが推奨リストにないモデルも末尾に追加する。
    Ollama が未起動の場合は warning を付加し、installed をすべて false として返す。

    レスポンス形式:
      {
        "models":  [{"name": str, "description": str, "installed": bool}, ...],
        "default": str,
        "warning": str | null
      }
    """
    warning = None
    installed_names: set[str] = set()

    try:
        import ollama as _ollama
        result = _ollama.list()
        installed_names = {m.model for m in result.models}
    except Exception as exc:
        warning = f"Ollama 未起動の可能性があります: {exc}"

    # 推奨モデルリストに installed フラグを付与
    models_out: list[dict] = []
    for m in RECOMMENDED_MODELS:
        models_out.append({
            "name":        m["name"],
            "description": m["description"],
            "installed":   m["name"] in installed_names,
        })

    # インストール済みだが推奨リストにないモデルを末尾に追加
    recommended_names = {m["name"] for m in RECOMMENDED_MODELS}
    for name in sorted(installed_names - recommended_names):
        models_out.append({"name": name, "description": "", "installed": True})

    return {"models": models_out, "default": config.LLM_MODEL, "warning": warning}


@app.post("/api/models/pull", tags=["config"])
async def pull_model(background_tasks: BackgroundTasks, model: str = Form(...)) -> dict:
    """
    指定モデルのダウンロード（ollama pull）をバックグラウンドで開始する。

    レスポンスとして pull_job_id を返す。
    フロントエンドは GET /api/models/pull/{pull_job_id} をポーリングして完了を確認する。
    """
    job_id = str(uuid.uuid4())
    _pull_jobs[job_id] = PullStatus(status="pulling", model=model)
    background_tasks.add_task(_do_pull, job_id, model)
    return {"pull_job_id": job_id}


@app.get("/api/models/pull/{pull_job_id}", tags=["config"])
def get_pull_status(pull_job_id: str) -> PullStatus:
    """モデル pull ジョブの現在状態を返す。"""
    if pull_job_id not in _pull_jobs:
        raise HTTPException(status_code=404, detail="指定された pull_job_id が見つかりません")
    return _pull_jobs[pull_job_id]


def _do_pull(job_id: str, model: str) -> None:
    """バックグラウンドタスク: ollama.pull() を実行して _pull_jobs を更新する。"""
    job = _pull_jobs[job_id]
    try:
        import ollama as _ollama
        _ollama.pull(model)
        job.status = "done"
    except Exception as exc:
        job.status = "error"
        job.error  = str(exc)


@app.get("/api/chart-types", tags=["config"])
def get_chart_types() -> list[dict]:
    """
    利用可能なグラフ種別の一覧を返す。

    フロントエンドの ChartSelector コンポーネントがこの一覧をもとに
    チェックボックスを動的生成する。`default` フィールドが "true" の項目は
    初期状態でチェック済みとして表示する。
    """
    return CHART_REGISTRY


@app.post("/api/analyze", tags=["analysis"])
async def analyze_async(
    background_tasks: BackgroundTasks,
    file:         UploadFile = File(...,  description="MT8821C 出力 CSV または Excel"),
    model:        str        = Form(config.LLM_MODEL,
                                    description="Ollama モデル名"),
    charts:       str        = Form("passfall_combination,outlier_highlight",
                                    description="生成するグラフ ID をカンマ区切りで指定"),
    extra_prompt: str        = Form("",    description="追加分析の視点（省略可）"),
    skip_llm:     bool       = Form(False, description="LLM 考察をスキップする場合は true"),
) -> dict:
    """
    分析ジョブを非同期で開始し、job_id を即時返却する。

    処理フロー:
      1. ファイルをメモリに読み込む（BytesIO）
      2. UUID を生成して _jobs に "queued" ステータスで登録
      3. BackgroundTasks に _run_analysis() を登録してレスポンスを返す
      4. フロントエンドは GET /api/jobs/{job_id} を 2 秒間隔でポーリングし
         status が "done" または "error" になるまで待機する

    注意:
      - ファイルは非同期で読み取り（await file.read()）、bytes として保持する
      - BackgroundTasks はシングルプロセスで動作するため、同時実行数が多い場合は
        Celery 等の外部キューへの移行を検討する
    """
    job_id    = str(uuid.uuid4())
    chart_ids = [c.strip() for c in charts.split(",") if c.strip()]

    # ファイル内容をメモリ上に読み込む（BackgroundTask はリクエストコンテキスト外で動く）
    content   = await file.read()
    filename  = file.filename or "upload.csv"

    # ジョブを queued 状態で登録
    _jobs[job_id] = JobStatus(status="queued", progress="ジョブを受け付けました")

    # バックグラウンドで分析を実行（非ブロッキング）
    background_tasks.add_task(
        _run_analysis, job_id, content, filename, model, chart_ids, extra_prompt, skip_llm
    )
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}", tags=["analysis"])
def get_job(job_id: str) -> JobStatus:
    """
    ジョブの現在状態と結果を返す。

    フロントエンドは 2 秒間隔でこのエンドポイントをポーリングする。
    status の遷移:
      queued → processing → done
                          → error（例外発生時）

    result フィールドの構造（status="done" 時）:
      {
        "df_summary":   str,        # データ概要テキスト
        "statistics":   dict,       # compute_statistics() の戻り値
        "charts":       list[dict], # [{id, label, image_base64}, ...]
        "llm_analysis": str,        # LLM 考察テキスト（Markdown）
      }
    """
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail="指定された job_id が見つかりません")
    return _jobs[job_id]


@app.get("/api/jobs/{job_id}/export", tags=["analysis"])
def export_job(job_id: str) -> StreamingResponse:
    """
    完了した分析ジョブの結果を Excel ファイルとしてダウンロードする。

    Errors:
      404: job_id が存在しない
      400: ジョブが done 状態でない（processing / error / queued）
    """
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail="指定された job_id が見つかりません")

    job = _jobs[job_id]
    if job.status != "done":
        raise HTTPException(
            status_code=400,
            detail=f"分析が完了していません (status: {job.status})",
        )

    from .excel_exporter import build_excel

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename  = f"analysis_report_{timestamp}.xlsx"
    try:
        buf = build_excel(job.result)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Excel生成に失敗しました: {exc}")

    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/analyze/sync", tags=["analysis"])
async def analyze_sync(
    file:         UploadFile = File(...),
    model:        str        = Form(config.LLM_MODEL),
    charts:       str        = Form("passfall_combination,outlier_highlight"),
    extra_prompt: str        = Form(""),
    skip_llm:     bool       = Form(False),
) -> dict:
    """
    分析を同期的に実行して結果を直接返す（外部ツール・curl 連携向け）。

    レスポンス構造は GET /api/jobs/{id} の result フィールドと同一。

    注意:
      LLM 処理は数十秒〜数分かかる場合があるため、呼び出し側のタイムアウト設定を
      十分に大きく取ること（推奨: 300 秒以上）。

    curl 呼び出し例:
      curl -X POST http://localhost:8000/api/analyze/sync \\
        -F "file=@measurement.csv" \\
        -F "model=gemma4" \\
        -F "charts=boxplot_tx_power,timeseries_error_rate,heatmap_error" \\
        -F "skip_llm=false"
    """
    chart_ids = [c.strip() for c in charts.split(",") if c.strip()]
    content   = await file.read()
    filename  = file.filename or "upload.csv"

    try:
        # _execute_analysis() は同期/非同期の共通分析ロジック
        return _execute_analysis(content, filename, model, chart_ids, extra_prompt, skip_llm)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# =============================================================================
# 分析ロジック（内部関数）
# =============================================================================

def _run_analysis(
    job_id:       str,
    content:      bytes,
    filename:     str,
    model:        str,
    chart_ids:    list[str],
    extra_prompt: str,
    skip_llm:     bool,
) -> None:
    """
    バックグラウンドタスクとして分析を実行し、_jobs ストアを更新する。

    例外が発生した場合はジョブを "error" 状態に移行し、エラーメッセージを記録する。
    progress_cb（コールバック関数）を渡すことで、_execute_analysis() の進行状況を
    リアルタイムに job.progress へ反映する。
    """
    job = _jobs[job_id]
    try:
        job.status   = "processing"
        job.progress = "ファイルを解析中..."
        result = _execute_analysis(
            content, filename, model, chart_ids, extra_prompt, skip_llm,
            # progress_cb: 進行メッセージを受け取って job.progress に書き込む
            progress_cb=lambda msg: setattr(job, "progress", msg),
        )
        job.status   = "done"
        job.progress = "完了"
        job.result   = result
    except Exception as exc:
        job.status   = "error"
        job.progress = "エラーが発生しました"
        job.error    = str(exc)


def _execute_analysis(
    content:      bytes,
    filename:     str,
    model:        str,
    chart_ids:    list[str],
    extra_prompt: str,
    skip_llm:     bool,
    progress_cb=None,
) -> dict[str, Any]:
    """
    分析処理の実体。POST /api/analyze（非同期）と POST /api/analyze/sync（同期）の
    両方から呼び出される共通ロジック。

    処理ステップ:
      Step 1 : ファイル読み込み（CSV / Excel → DataFrame）
      Step 2 : 統計分析（IQR 異常値検出・集計）
      Step 3 : グラフ生成（BytesIO へ描画 → base64 エンコード）
      Step 4 : LLM 考察（skip_llm=True の場合はスキップ）

    Parameters
    ----------
    content      : アップロードされたファイルのバイト列
    filename     : 元のファイル名（拡張子でフォーマットを判定）
    model        : Ollama モデル名
    chart_ids    : 生成するグラフ種別 ID のリスト
    extra_prompt : LLM に渡す追加分析指示（省略可）
    skip_llm     : True の場合は LLM 呼び出しをスキップ
    progress_cb  : 進行状況コールバック（msg: str → None）。None の場合はノーオペレーション

    Returns
    -------
    dict : 分析結果（df_summary / statistics / charts / llm_analysis）
    """

    def _progress(msg: str) -> None:
        """progress_cb が設定されている場合のみ進行メッセージを通知する。"""
        if progress_cb:
            progress_cb(msg)

    # ── Step 1: ファイル読み込み ──────────────────────────────────────────
    _progress("ファイルを読み込み中...")
    df = _load_file(content, filename)

    # ── Step 2: 統計分析 ──────────────────────────────────────────────────
    _progress("統計分析中...")
    # config.py で設定した IQR 倍率を渡す（デフォルト: 1.5）
    stats      = compute_statistics(df, iqr_factor=config.ANOMALY_IQR_FACTOR)
    df_summary = _build_summary(df)

    # ── Step 3: グラフ生成 ────────────────────────────────────────────────
    _progress(f"グラフ生成中 ({len(chart_ids)} 種)...")
    charts_result = _generate_charts(df, chart_ids)

    # ── Step 4: LLM 考察 ──────────────────────────────────────────────────
    if skip_llm:
        llm_text = "_LLM 分析はスキップされました_"
    else:
        _progress(f"LLM 考察中 (モデル: {model})...")
        prompt   = build_analysis_prompt(stats, df_summary, extra_prompt=extra_prompt)
        llm_text = query_llm(prompt, model=model, temperature=config.LLM_TEMPERATURE)

    return {
        "df_summary":   df_summary,
        "statistics":   stats,
        "charts":       charts_result,
        "llm_analysis": llm_text,
    }


def _load_file(content: bytes, filename: str) -> pd.DataFrame:
    """
    アップロードされた CSV または Excel ファイルを DataFrame として読み込む。

    ファイルフォーマットは拡張子で判定する:
      .xlsx / .xls → pandas.read_excel()
      その他       → pandas.read_csv()（デフォルト: UTF-8 / カンマ区切り）

    読み込み後、型変換を行う:
      datetime カラム → datetime64
      数値カラム（tx_power, obw, error_rate, loss）→ float64（変換不能は NaN）
    """
    buf = io.BytesIO(content)
    ext = os.path.splitext(filename)[1].lower()

    if ext in (".xlsx", ".xls"):
        df = pd.read_excel(buf)
    else:
        df = pd.read_csv(buf)

    # 型変換（不正値は NaN に変換して後続処理で無視）
    df["datetime"] = pd.to_datetime(df["datetime"])
    df["tx_power"] = pd.to_numeric(df["tx_power"], errors="coerce")
    df["channel"]  = pd.to_numeric(df["channel"],  errors="coerce")
    df["combination"] = df["combination"].fillna("")
    return df


def _generate_charts(df: pd.DataFrame, chart_ids: list[str]) -> list[dict]:
    """
    指定されたグラフ種別を BytesIO に描画し、base64 エンコードして返す。

    CHART_PLOTTERS で chart_id → 描画関数を解決し、
    各グラフを BytesIO バッファに書き出してから base64 エンコードする。
    不明な chart_id は静かにスキップする。

    特例: passfall_combination は Band ごとに個別フルサイズグラフを生成する。
    各 Band が独立したチャートエントリとして返されるため、フロントエンドでは
    Band 数分のグラフカードが表示される。

    Returns
    -------
    list[dict] : [{"id": ..., "label": ..., "image_base64": ...}, ...]
    """
    results = []
    for chart_id in chart_ids:

        # passfall_combination: Band ごとにフルサイズグラフを個別生成
        if chart_id == "passfall_combination":
            meta = next((c for c in CHART_REGISTRY if c["id"] == chart_id), None)
            if not meta:
                continue
            pf = compute_passfall(df)
            if not pf:
                # LCDOff データ不足のフォールバック：既存関数でエラー表示グラフを生成
                buf = io.BytesIO()
                plot_passfall_combination(df, buf)
                buf.seek(0)
                results.append({
                    "id":           chart_id,
                    "label":        meta["label"],
                    "image_base64": base64.b64encode(buf.read()).decode(),
                })
            else:
                for band in sorted(pf.keys()):
                    buf = io.BytesIO()
                    plot_passfall_band(df, band, buf)
                    buf.seek(0)
                    results.append({
                        "id":           f"{chart_id}_{band}",
                        "label":        f"Pass/Fail: {band}",
                        "image_base64": base64.b64encode(buf.read()).decode(),
                    })
            continue

        plotter = CHART_PLOTTERS.get(chart_id)
        meta    = next((c for c in CHART_REGISTRY if c["id"] == chart_id), None)
        if not plotter or not meta:
            continue  # 未知の chart_id はスキップ

        # BytesIO バッファへ描画（ファイル保存なし）
        buf = io.BytesIO()
        plotter(df, buf)
        buf.seek(0)  # 読み取り位置を先頭に戻す

        # base64 エンコードして data URL として返す
        results.append({
            "id":           chart_id,
            "label":        meta["label"],
            "image_base64": base64.b64encode(buf.read()).decode(),
        })
    return results


def _build_summary(df: pd.DataFrame) -> str:
    """
    DataFrame の概要を箇条書きテキストとして返す。

    LLM プロンプトおよびレポートの「測定データ概要」セクションに使用する。
    """
    mode_dist = df["tx_power_mode"].value_counts().to_dict()
    mode_str  = ", ".join(f"{k}: {v}件" for k, v in sorted(mode_dist.items()))
    no_combo  = int((df["combination"].str.strip() == "").sum())
    has_combo = len(df) - no_combo
    return (
        f"- 総測定件数: {len(df):,} 件\n"
        f"- 測定期間: {df['datetime'].min().strftime('%Y-%m-%d %H:%M')}"
        f" 〜 {df['datetime'].max().strftime('%Y-%m-%d %H:%M')}\n"
        f"- 周波数種別: {', '.join(sorted(df['type'].unique()))}\n"
        f"- Band: {', '.join(sorted(df['band'].unique()))}\n"
        f"- TX Power Mode: {mode_str}\n"
        f"- Combination（APL起動あり）: {has_combo}件 / APLなし: {no_combo}件"
    )


# =============================================================================
# 静的ファイル配信（本番環境）
#
# frontend/ ディレクトリで `npm run build` を実行すると frontend/dist/ が生成される。
# このパスが存在する場合、FastAPI が Vue SPA を丸ごとホストする。
# → http://localhost:8000 でフロントエンドにアクセス可能になる。
#
# 注意: app.mount() は全エンドポイント定義の後に呼び出す必要がある。
#       先に呼び出すと "/" がキャッチオールになり API エンドポイントが隠れてしまう。
# =============================================================================

if os.path.exists("frontend/dist"):
    app.mount("/", StaticFiles(directory="frontend/dist", html=True), name="static")
