# ============================================================
# Dockerfile — 本番用マルチステージビルド
#
# Stage 1 : Node.js で Vue 3 フロントエンドをビルド
# Stage 2 : Python で FastAPI を起動し、Stage 1 の成果物を静的配信
# ============================================================

# ── Stage 1: フロントエンドビルド ────────────────────────────
FROM node:20-alpine AS frontend-builder

WORKDIR /build

COPY frontend/package.json ./
# lock ファイルがあれば利用、なければ npm install にフォールバック
RUN if [ -f package-lock.json ]; then npm ci --silent; else npm install --silent; fi

COPY frontend/ ./
RUN npm run build
# 成果物: /build/dist/


# ── Stage 2: Python バックエンド ─────────────────────────────
FROM python:3.11-slim AS app

WORKDIR /app

# システム依存ライブラリ（matplotlib のフォント描画に必要）
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Python 依存パッケージをインストール
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# アプリケーションコード（backend/ パッケージ全体をコピー）
COPY backend/ ./backend/
# プロジェクトルートの CLI ラッパー
COPY main.py ./

# Stage 1 でビルドした Vue の成果物をコピー
# → FastAPI が /app/frontend/dist を静的ファイルとして配信する
COPY --from=frontend-builder /build/dist ./frontend/dist

# 分析結果の出力先を作成
RUN mkdir -p output

EXPOSE 8000

# backend パッケージとして uvicorn に渡す（相対インポートが正常に解決される）
CMD ["uvicorn", "backend.api:app", "--host", "0.0.0.0", "--port", "8000"]
