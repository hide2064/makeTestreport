/**
 * api.js — FastAPI バックエンドとの通信クライアント
 *
 * 開発時は Vite のプロキシ設定により /api/* が localhost:8000 へ転送される。
 * 本番時はフロントエンドと同一オリジンで配信されるため設定不要。
 */

const BASE = ''  // 同一オリジン or Vite proxy

async function _fetch(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, options)
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    throw new Error(`API エラー [${res.status}]: ${text}`)
  }
  return res.json()
}

/** 利用可能な Ollama モデル一覧を取得する */
export async function fetchModels() {
  return _fetch('/api/models')
}

/** 選択可能なグラフ種別一覧を取得する */
export async function fetchChartTypes() {
  return _fetch('/api/chart-types')
}

/**
 * 指定モデルのダウンロードをバックグラウンドで開始する。
 * @returns {Promise<{pull_job_id: string}>}
 */
export async function pullModel(model) {
  const form = new FormData()
  form.append('model', model)
  return _fetch('/api/models/pull', { method: 'POST', body: form })
}

/**
 * モデル pull ジョブの状態を取得する。
 * @returns {Promise<{status: string, model: string, error?: string}>}
 */
export async function getPullStatus(pullJobId) {
  return _fetch(`/api/models/pull/${pullJobId}`)
}

/**
 * 非同期分析ジョブを開始する。
 * @returns {Promise<{job_id: string}>}
 */
export async function startAnalysis({ file, model, charts, extraPrompt, skipLlm }) {
  const form = new FormData()
  form.append('file',         file)
  form.append('model',        model)
  form.append('charts',       charts.join(','))
  form.append('extra_prompt', extraPrompt)
  form.append('skip_llm',     String(skipLlm))

  return _fetch('/api/analyze', { method: 'POST', body: form })
}

/**
 * ジョブ完了まで定期的にポーリングする。
 * @param {string}   jobId      - 対象ジョブ ID
 * @param {Function} onProgress - 進捗メッセージを受け取るコールバック
 * @param {number}   intervalMs - ポーリング間隔 (ms)
 * @param {number}   timeoutMs  - タイムアウト (ms)
 * @returns {Promise<object>} 分析結果 (result フィールド)
 */
export function pollJob(jobId, onProgress, intervalMs = 2000, timeoutMs = 600_000) {
  return new Promise((resolve, reject) => {
    const start = Date.now()

    const timer = setInterval(async () => {
      try {
        const data = await _fetch(`/api/jobs/${jobId}`)

        if (typeof onProgress === 'function') {
          onProgress(data.progress || '')
        }

        if (data.status === 'done') {
          clearInterval(timer)
          resolve(data.result)
        } else if (data.status === 'error') {
          clearInterval(timer)
          reject(new Error(data.error || '分析中にエラーが発生しました'))
        } else if (Date.now() - start > timeoutMs) {
          clearInterval(timer)
          reject(new Error('タイムアウト: 分析が完了しませんでした'))
        }
      } catch (err) {
        clearInterval(timer)
        reject(err)
      }
    }, intervalMs)
  })
}
