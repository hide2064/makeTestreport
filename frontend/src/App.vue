<template>
  <div class="app">
    <header class="app-header">
      <h1 class="app-header__title">📡 MT8821C 無線測定分析ツール</h1>
      <span class="app-header__badge">Powered by Local LLM (Ollama)</span>
    </header>

    <main class="app-main">

      <!-- ─── 設定パネル ─── -->
      <section class="panel">
        <h2 class="panel__title">① ファイル選択</h2>
        <FileDropZone v-model="file" />
      </section>

      <div class="panel-row">
        <!-- AI エンジン -->
        <section class="panel panel--half">
          <h2 class="panel__title">② AI エンジン設定</h2>
          <ModelSelector v-model="model" v-model:skipLlm="skipLlm" />
        </section>

        <!-- グラフ種別 -->
        <section class="panel panel--half">
          <h2 class="panel__title">③ グラフ種別</h2>
          <ChartSelector v-model="selectedCharts" />
        </section>
      </div>

      <!-- 追加プロンプト -->
      <section class="panel">
        <h2 class="panel__title">④ 追加分析プロンプト</h2>
        <ExtraPrompt v-model="extraPrompt" />
      </section>

      <!-- 実行ボタン -->
      <div class="action-bar">
        <button
          class="btn-analyze"
          :disabled="!file || analyzing"
          @click="runAnalysis"
        >
          <span v-if="analyzing">⏳ 分析中...</span>
          <span v-else>▶ 分析開始</span>
        </button>
        <p v-if="!file" class="action-bar__hint">ファイルを選択してください</p>
      </div>

      <!-- 分割線 -->
      <hr v-if="showResult" class="divider" />

      <!-- ─── 結果エリア ─── -->
      <AnalysisResult
        v-if="showResult"
        :status="resultStatus"
        :progress="progressMsg"
        :error-message="errorMsg"
        :result="result"
        :job-id="jobId"
      />

    </main>

    <footer class="app-footer">
      MT8821C Analyzer — Local LLM × FastAPI × Vue 3
    </footer>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { pollJob, startAnalysis } from './api.js'
import AnalysisResult from './components/AnalysisResult.vue'
import ChartSelector  from './components/ChartSelector.vue'
import ExtraPrompt    from './components/ExtraPrompt.vue'
import FileDropZone   from './components/FileDropZone.vue'
import ModelSelector  from './components/ModelSelector.vue'

// ── 入力値 ──────────────────────────────────────────────────────────────────
const file           = ref(null)
const model          = ref('')
const skipLlm        = ref(false)
const selectedCharts = ref([])
const extraPrompt    = ref('')

// ── 状態 ────────────────────────────────────────────────────────────────────
const analyzing    = ref(false)
const resultStatus = ref('')   // '' | 'processing' | 'done' | 'error'
const progressMsg  = ref('')
const errorMsg     = ref('')
const result       = ref(null)
const jobId        = ref('')

const showResult = computed(() =>
  resultStatus.value === 'processing' ||
  resultStatus.value === 'done'       ||
  resultStatus.value === 'error'
)

// ── 分析実行 ─────────────────────────────────────────────────────────────────
async function runAnalysis() {
  if (!file.value) return

  analyzing.value    = true
  resultStatus.value = 'processing'
  progressMsg.value  = 'ジョブを送信中...'
  errorMsg.value     = ''
  result.value       = null
  jobId.value        = ''

  // 結果エリアへスクロール（少し遅延）
  setTimeout(() => {
    document.querySelector('.divider')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, 200)

  try {
    const { job_id } = await startAnalysis({
      file:        file.value,
      model:       model.value,
      charts:      selectedCharts.value,
      extraPrompt: extraPrompt.value,
      skipLlm:     skipLlm.value,
    })

    jobId.value = job_id

    result.value = await pollJob(job_id, (msg) => {
      progressMsg.value = msg
    })

    resultStatus.value = 'done'
  } catch (e) {
    resultStatus.value = 'error'
    errorMsg.value     = e.message
  } finally {
    analyzing.value = false
  }
}
</script>

<style>
/* ── グローバル CSS 変数 ── */
:root {
  --color-primary:       #2563eb;
  --color-primary-hover: #1d4ed8;
  --color-primary-light: #eff6ff;
  --color-success:       #16a34a;
  --color-success-light: #f0fdf4;
  --color-bg:            #f1f5f9;
  --color-surface:       #ffffff;
  --color-border:        #e2e8f0;
  --color-text:          #0f172a;
  --color-text-muted:    #64748b;
}

*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  background: var(--color-bg);
  color: var(--color-text);
  line-height: 1.6;
  min-height: 100vh;
}
</style>

<style scoped>
/* ── レイアウト ── */
.app {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}
.app-main {
  max-width: 1100px;
  width: 100%;
  margin: 0 auto;
  padding: 24px 16px 48px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* ── ヘッダー ── */
.app-header {
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border);
  padding: 16px 24px;
  display: flex;
  align-items: center;
  gap: 16px;
}
.app-header__title {
  font-size: 1.25rem;
  font-weight: 700;
  color: var(--color-text);
}
.app-header__badge {
  font-size: 0.78rem;
  background: var(--color-primary-light);
  color: var(--color-primary);
  padding: 3px 10px;
  border-radius: 99px;
  font-weight: 600;
}

/* ── パネル ── */
.panel {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: 12px;
  padding: 20px 24px;
}
.panel__title {
  font-size: 0.9rem;
  font-weight: 700;
  color: var(--color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: 16px;
}
.panel-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
@media (max-width: 720px) {
  .panel-row { grid-template-columns: 1fr; }
}

/* ── アクションバー ── */
.action-bar {
  display: flex;
  align-items: center;
  gap: 16px;
}
.btn-analyze {
  padding: 12px 36px;
  background: var(--color-primary);
  color: #fff;
  border: none;
  border-radius: 8px;
  font-size: 1rem;
  font-weight: 700;
  cursor: pointer;
  transition: background 0.15s, transform 0.1s;
  min-width: 160px;
}
.btn-analyze:hover:not(:disabled) {
  background: var(--color-primary-hover);
}
.btn-analyze:active:not(:disabled) {
  transform: scale(0.98);
}
.btn-analyze:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.action-bar__hint {
  font-size: 0.85rem;
  color: var(--color-text-muted);
}

/* ── 分割線 ── */
.divider {
  border: none;
  border-top: 2px dashed var(--color-border);
  margin: 8px 0;
}

/* ── フッター ── */
.app-footer {
  text-align: center;
  font-size: 0.78rem;
  color: var(--color-text-muted);
  padding: 16px;
  border-top: 1px solid var(--color-border);
  background: var(--color-surface);
  margin-top: auto;
}
</style>
