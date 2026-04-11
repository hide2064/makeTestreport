import base64
import io

import openpyxl
import pytest
from fastapi.testclient import TestClient
from PIL import Image as PILImage

from backend.api import _jobs, app

client = TestClient(app)


def _make_png_base64(width: int = 100, height: int = 100) -> str:
    img = PILImage.new("RGB", (width, height), color=(200, 200, 200))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


SAMPLE_RESULT = {
    "df_summary": "- 総測定件数: 50 件\n- 測定期間: 2024-01-01 〜 2024-01-02\n- 周波数種別: LTE\n- Band: Band1",
    "statistics": {
        "tx_power":   {"mean": 23.0, "std": 1.0, "min": 20.0, "max": 25.0, "median": 23.0, "outlier_count": 0},
        "obw":        {"mean": 10.0, "std": 0.3, "min": 9.5,  "max": 10.5, "median": 10.0, "outlier_count": 0},
        "error_rate": {"mean": 0.01, "std": 0.001, "min": 0.0, "max": 0.02, "median": 0.01, "outlier_count": 0},
        "tx_power_by_band": {
            "Band1": {"mean": 23.0, "std": 1.0, "min": 20.0, "max": 25.0},
        },
    },
    "charts": [
        {"id": "boxplot_tx_power", "label": "TX Power 箱ひげ図", "image_base64": _make_png_base64()},
    ],
    "llm_analysis": "# 考察\n正常範囲内です。",
}


@pytest.fixture(autouse=True)
def _clear_jobs():
    """各テスト前後にジョブストアをクリアする。"""
    _jobs.clear()
    yield
    _jobs.clear()


def _register_done_job(job_id: str = "test-job-001") -> str:
    """テスト用の done ジョブを _jobs に直接登録する。"""
    from backend.api import JobStatus
    _jobs[job_id] = JobStatus(status="done", progress="完了", result=SAMPLE_RESULT)
    return job_id


def test_export_returns_xlsx():
    """done ジョブに対して 200 と xlsx を返す。"""
    job_id = _register_done_job()
    res = client.get(f"/api/jobs/{job_id}/export")

    assert res.status_code == 200
    assert "spreadsheetml" in res.headers["content-type"]

    buf = io.BytesIO(res.content)
    wb  = openpyxl.load_workbook(buf)
    assert "分析レポート" in wb.sheetnames


def test_export_filename_contains_timestamp():
    """Content-Disposition に analysis_report_ プレフィックスのファイル名が含まれる。"""
    job_id = _register_done_job()
    res = client.get(f"/api/jobs/{job_id}/export")

    disposition = res.headers.get("content-disposition", "")
    assert "analysis_report_" in disposition
    assert ".xlsx" in disposition


def test_export_404_for_unknown_job():
    """存在しない job_id で 404 が返る。"""
    res = client.get("/api/jobs/nonexistent-id/export")
    assert res.status_code == 404


@pytest.mark.parametrize("status", ["queued", "processing", "error"])
def test_export_400_when_not_done(status):
    """done 以外の status（queued/processing/error）に対して 400 が返る。"""
    from backend.api import JobStatus
    _jobs["test-job"] = JobStatus(status=status, progress="...")

    res = client.get("/api/jobs/test-job/export")
    assert res.status_code == 400
