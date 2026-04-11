"""
api.py — MT8821C 無線測定分析 FastAPI バックエンド

■ 開発起動
    uvicorn api:app --reload --port 8000

■ 本番起動（Vue ビルド済みの場合）
    cd frontend && npm run build && cd ..
    uvicorn api:app --port 8000
    # → http://localhost:8000 でフロントエンドも配信

■ API エンドポイント一覧
    GET  /api/health          ヘルスチェック
    GET  /api/models          利用可能な Ollama モデル一覧
    GET  /api/chart-types     選択可能なグラフ種別一覧
    POST /api/analyze         非同期分析ジョブ開始 → job_id 返却
    GET  /api/jobs/{job_id}   ジョブ状態・結果ポーリング
    POST /api/analyze/sync    同期分析（外部ツール連携用）
"""

import base64
import io
import os
import uuid
from typing import Any, Literal, Optional

import pandas as pd
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import config
from analyzer import (
    compute_statistics,
    plot_bar_tx_band,
    plot_error_rate_timeseries,
    plot_heatmap_error,
    plot_histogram_tx_power,
    plot_scatter_loss_tx,
    plot_tx_power_boxplot,
)
from llm_client import build_analysis_prompt, query_llm

# --------------------------------------------------------------------------- #
# アプリ初期化
# --------------------------------------------------------------------------- #

app = FastAPI(
    title="MT8821C 無線測定分析 API",
    version="1.0.0",
    description="Anritsu MT8821C 測定データの統計分析・グラフ生成・LLM考察を行う REST API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # 本番環境では適切なオリジンに制限する
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------------------------------- #
# グラフ種別レジストリ
# --------------------------------------------------------------------------- #

CHART_REGISTRY: list[dict[str, str]] = [
    {
        "id":          "boxplot_tx_power",
        "label":       "TX Power 箱ひげ図",
        "description": "Band 別の送信電力分布を比較",
        "default":     "true",
    },
    {
        "id":          "timeseries_error_rate",
        "label":       "Error Rate 時系列",
        "description": "BER/BLER の時系列推移・スパイク強調",
        "default":     "true",
    },
    {
        "id":          "scatter_loss_tx",
        "label":       "Loss vs TX Power 散布図",
        "description": "減衰設定と送信電力の相関を可視化",
        "default":     "false",
    },
    {
        "id":          "histogram_tx_power",
        "label":       "TX Power ヒストグラム",
        "description": "送信電力の度数分布（Type 別）",
        "default":     "false",
    },
    {
        "id":          "heatmap_error",
        "label":       "Error Rate ヒートマップ",
        "description": "Band × Loss の平均エラーレートを色表現",
        "default":     "false",
    },
    {
        "id":          "bar_tx_band",
        "label":       "TX Power 棒グラフ（Band 別）",
        "description": "Band 別平均 TX Power（標準偏差エラーバー付き）",
        "default":     "false",
    },
]

CHART_PLOTTERS: dict[str, Any] = {
    "boxplot_tx_power":      plot_tx_power_boxplot,
    "timeseries_error_rate": plot_error_rate_timeseries,
    "scatter_loss_tx":       plot_scatter_loss_tx,
    "histogram_tx_power":    plot_histogram_tx_power,
    "heatmap_error":         plot_heatmap_error,
    "bar_tx_band":           plot_bar_tx_band,
}

# --------------------------------------------------------------------------- #
# ジョブ管理（インメモリ）
# --------------------------------------------------------------------------- #

class JobStatus(BaseModel):
    status:   Literal["queued", "processing", "done", "error"]
    progress: str = ""
    result:   Optional[dict[str, Any]] = None
    error:    Optional[str] = None

_jobs: dict[str, JobStatus] = {}

# --------------------------------------------------------------------------- #
# エンドポイント
# --------------------------------------------------------------------------- #

@app.get("/api/health", tags=["system"])
def health() -> dict:
    """サービス疎通確認。"""
    return {"status": "ok"}


@app.get("/api/models", tags=["config"])
def get_models() -> dict:
    """
    Ollama にインストール済みのモデル一覧を返す。
    Ollama が起動していない場合はデフォルトモデル名のみ返す。
    """
    try:
        import ollama
        models = ollama.list()
        names = sorted(m.model for m in models.models)
        return {"models": names, "default": config.LLM_MODEL}
    except Exception as exc:
        return {
            "models":  [config.LLM_MODEL],
            "default": config.LLM_MODEL,
            "warning": f"Ollama 未起動の可能性があります: {exc}",
        }


@app.get("/api/chart-types", tags=["config"])
def get_chart_types() -> list[dict]:
    """利用可能なグラフ種別の一覧を返す。"""
    return CHART_REGISTRY


@app.post("/api/analyze", tags=["analysis"])
async def analyze_async(
    background_tasks: BackgroundTasks,
    file:         UploadFile = File(...,  description="CSV または Excel ファイル"),
    model:        str        = Form(config.LLM_MODEL, description="Ollama モデル名"),
    charts:       str        = Form("boxplot_tx_power,timeseries_error_rate",
                                    description="生成するグラフ ID をカンマ区切りで指定"),
    extra_prompt: str        = Form("",    description="追加分析の視点（省略可）"),
    skip_llm:     bool       = Form(False, description="LLM 考察をスキップする場合は true"),
) -> dict:
    """
    分析ジョブを非同期で開始し job_id を返す。

    結果は `GET /api/jobs/{job_id}` をポーリングして取得する。
    """
    job_id    = str(uuid.uuid4())
    chart_ids = [c.strip() for c in charts.split(",") if c.strip()]
    content   = await file.read()
    filename  = file.filename or "upload.csv"

    _jobs[job_id] = JobStatus(status="queued", progress="ジョブを受け付けました")
    background_tasks.add_task(
        _run_analysis, job_id, content, filename, model, chart_ids, extra_prompt, skip_llm
    )
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}", tags=["analysis"])
def get_job(job_id: str) -> JobStatus:
    """ジョブの状態と結果を返す（status: queued / processing / done / error）。"""
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail="指定された job_id が見つかりません")
    return _jobs[job_id]


@app.post("/api/analyze/sync", tags=["analysis"])
async def analyze_sync(
    file:         UploadFile = File(...),
    model:        str        = Form(config.LLM_MODEL),
    charts:       str        = Form("boxplot_tx_power,timeseries_error_rate"),
    extra_prompt: str        = Form(""),
    skip_llm:     bool       = Form(False),
) -> dict:
    """
    分析を同期的に実行して結果を直接返す（外部ツール連携向け）。

    LLM 処理が長い場合はクライアント側でタイムアウト設定を十分に取ること。
    返り値の構造は `GET /api/jobs/{id}` の result フィールドと同じ。
    """
    chart_ids = [c.strip() for c in charts.split(",") if c.strip()]
    content   = await file.read()
    filename  = file.filename or "upload.csv"

    try:
        return _execute_analysis(content, filename, model, chart_ids, extra_prompt, skip_llm)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# --------------------------------------------------------------------------- #
# 分析ロジック
# --------------------------------------------------------------------------- #

def _run_analysis(
    job_id:       str,
    content:      bytes,
    filename:     str,
    model:        str,
    chart_ids:    list[str],
    extra_prompt: str,
    skip_llm:     bool,
) -> None:
    """バックグラウンドタスクとして分析を実行し、_jobs を更新する。"""
    job = _jobs[job_id]
    try:
        job.status   = "processing"
        job.progress = "ファイルを解析中..."
        result       = _execute_analysis(content, filename, model, chart_ids, extra_prompt, skip_llm,
                                         progress_cb=lambda msg: setattr(job, "progress", msg))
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
    """分析の実体。同期/非同期の両方から呼び出す。"""

    def _progress(msg: str) -> None:
        if progress_cb:
            progress_cb(msg)

    # 1. ファイル読み込み
    _progress("ファイルを読み込み中...")
    df = _load_file(content, filename)

    # 2. 統計分析
    _progress("統計分析中...")
    stats      = compute_statistics(df, iqr_factor=config.ANOMALY_IQR_FACTOR)
    df_summary = _build_summary(df)

    # 3. グラフ生成
    _progress(f"グラフ生成中 ({len(chart_ids)} 種)...")
    charts = _generate_charts(df, chart_ids)

    # 4. LLM 考察
    if skip_llm:
        llm_text = "_LLM 分析はスキップされました_"
    else:
        _progress(f"LLM 考察中 (モデル: {model})...")
        prompt   = build_analysis_prompt(stats, df_summary, extra_prompt=extra_prompt)
        llm_text = query_llm(prompt, model=model, temperature=config.LLM_TEMPERATURE)

    return {
        "df_summary":   df_summary,
        "statistics":   stats,
        "charts":       charts,
        "llm_analysis": llm_text,
    }


def _load_file(content: bytes, filename: str) -> pd.DataFrame:
    """アップロードされた CSV / Excel を DataFrame として読み込む。"""
    buf = io.BytesIO(content)
    ext = os.path.splitext(filename)[1].lower()

    if ext in (".xlsx", ".xls"):
        df = pd.read_excel(buf)
    else:
        df = pd.read_csv(buf)

    df["datetime"] = pd.to_datetime(df["datetime"])
    for col in ("tx_power", "obw", "error_rate", "loss"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _generate_charts(df: pd.DataFrame, chart_ids: list[str]) -> list[dict]:
    """指定グラフを BytesIO に描画し、base64 エンコードして返す。"""
    results = []
    for chart_id in chart_ids:
        plotter = CHART_PLOTTERS.get(chart_id)
        meta    = next((c for c in CHART_REGISTRY if c["id"] == chart_id), None)
        if not plotter or not meta:
            continue
        buf = io.BytesIO()
        plotter(df, buf)
        buf.seek(0)
        results.append({
            "id":           chart_id,
            "label":        meta["label"],
            "image_base64": base64.b64encode(buf.read()).decode(),
        })
    return results


def _build_summary(df: pd.DataFrame) -> str:
    return (
        f"- 総測定件数: {len(df):,} 件\n"
        f"- 測定期間: {df['datetime'].min().strftime('%Y-%m-%d %H:%M')}"
        f" 〜 {df['datetime'].max().strftime('%Y-%m-%d %H:%M')}\n"
        f"- 周波数種別: {', '.join(sorted(df['type'].unique()))}\n"
        f"- Band: {', '.join(sorted(df['band'].unique()))}"
    )


# --------------------------------------------------------------------------- #
# 本番環境: Vue ビルド成果物を静的配信
# --------------------------------------------------------------------------- #

if os.path.exists("frontend/dist"):
    app.mount("/", StaticFiles(directory="frontend/dist", html=True), name="static")
