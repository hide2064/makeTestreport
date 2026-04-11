<template>
  <!-- 進捗表示 -->
  <section v-if="status === 'processing'" class="result-progress">
    <div class="spinner" />
    <p class="result-progress__msg">{{ progress || '分析中...' }}</p>
  </section>

  <!-- エラー表示 -->
  <section v-else-if="status === 'error'" class="result-error">
    <p class="result-error__title">⚠ 分析エラー</p>
    <p class="result-error__msg">{{ errorMessage }}</p>
  </section>

  <!-- 結果表示 -->
  <section v-else-if="result" class="result">

    <!-- データ概要 -->
    <div class="result-card result-card--with-action">
      <div class="result-card__header">
        <h2 class="result-card__title">データ概要</h2>
        <div class="result-card__actions">
          <button
            class="btn-excel"
            :disabled="downloading || !jobId"
            @click="downloadExcel"
          >
            <span v-if="downloading">⏳ 準備中...</span>
            <span v-else>📥 Excelダウンロード</span>
          </button>
          <p v-if="downloadError" class="download-error">{{ downloadError }}</p>
        </div>
      </div>
      <pre class="result-summary">{{ result.df_summary }}</pre>
    </div>

    <!-- 統計サマリー -->
    <div class="result-card">
      <h2 class="result-card__title">統計サマリー</h2>
      <div class="stats-grid">
        <div v-for="(metric, key) in coreMetrics" :key="key" class="stats-block">
          <h3 class="stats-block__name">{{ metric.label }}</h3>
          <table class="stats-table">
            <tbody>
              <tr v-for="(label, field) in statFields" :key="field">
                <td class="stats-table__key">{{ label }}</td>
                <td class="stats-table__val">{{ fmt(metric.data[field]) }} {{ metric.unit }}</td>
              </tr>
              <tr>
                <td class="stats-table__key">異常値数</td>
                <td class="stats-table__val" :class="{ 'text-warn': metric.data.outlier_count > 0 }">
                  {{ metric.data.outlier_count }} 件
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Band 別 TX Power -->
      <h3 class="stats-sub-title">Band 別 TX Power (dBm)</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>Band</th><th>平均</th><th>標準偏差</th><th>最小</th><th>最大</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(s, band) in result.statistics.tx_power_by_band" :key="band">
              <td>{{ band }}</td>
              <td>{{ fmt(s.mean) }}</td>
              <td>{{ fmt(s.std) }}</td>
              <td>{{ fmt(s.min) }}</td>
              <td>{{ fmt(s.max) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- グラフ -->
    <div v-if="result.charts.length" class="result-card">
      <h2 class="result-card__title">グラフ</h2>
      <div class="charts-grid">
        <div v-for="chart in result.charts" :key="chart.id" class="chart-item">
          <h3 class="chart-item__label">{{ chart.label }}</h3>
          <img
            :src="`data:image/png;base64,${chart.image_base64}`"
            :alt="chart.label"
            class="chart-item__img"
          />
        </div>
      </div>
    </div>

    <!-- LLM 考察 -->
    <div class="result-card">
      <h2 class="result-card__title">LLM 考察（無線技術者視点）</h2>
      <div class="llm-analysis" v-html="renderedLlm" />
    </div>

  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import { marked } from 'marked'

const props = defineProps({
  status:       { type: String,  default: '' },    // 'processing' | 'error' | 'done' | ''
  progress:     { type: String,  default: '' },
  errorMessage: { type: String,  default: '' },
  result:       { type: Object,  default: null },
  jobId:        { type: String,  default: '' },
})

const statFields = {
  mean:   '平均',
  std:    '標準偏差',
  min:    '最小値',
  max:    '最大値',
  median: '中央値',
}

const coreMetrics = computed(() => {
  if (!props.result) return {}
  const s = props.result.statistics
  return {
    tx_power:   { label: 'TX Power',   unit: 'dBm', data: s.tx_power   },
    obw:        { label: 'OBW',        unit: 'MHz', data: s.obw        },
    error_rate: { label: 'Error Rate', unit: '%',   data: s.error_rate },
  }
})

const renderedLlm = computed(() =>
  props.result ? marked.parse(props.result.llm_analysis || '') : ''
)

const downloading = ref(false)
const downloadError = ref('')

async function downloadExcel() {
  if (!props.jobId) return
  downloadError.value = ''
  downloading.value = true
  try {
    const res = await fetch(`/api/jobs/${props.jobId}/export`)
    if (!res.ok) throw new Error(`エクスポートに失敗しました (${res.status})`)
    const contentType = res.headers.get('content-type') || ''
    if (!contentType.includes('spreadsheet') && !contentType.includes('octet-stream')) {
      const text = await res.text()
      throw new Error(`予期しないレスポンス形式: ${text.slice(0, 200)}`)
    }
    const blob = await res.blob()
    const url  = URL.createObjectURL(blob)
    const a    = document.createElement('a')
    a.href     = url
    const now = new Date()
    const pad = (n) => String(n).padStart(2, '0')
    const ts = `${now.getFullYear()}${pad(now.getMonth()+1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`
    a.download = `analysis_report_${ts}.xlsx`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch (e) {
    downloadError.value = e.message
  } finally {
    downloading.value = false
  }
}

function fmt(v) {
  return v != null ? Number(v).toLocaleString(undefined, { maximumFractionDigits: 4 }) : '-'
}
</script>

<style scoped>
/* ── 進捗 ── */
.result-progress {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  padding: 48px;
}
.spinner {
  width: 40px;
  height: 40px;
  border: 4px solid var(--color-border);
  border-top-color: var(--color-primary);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }
.result-progress__msg {
  color: var(--color-text-muted);
  font-size: 0.95rem;
}

/* ── エラー ── */
.result-error {
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 10px;
  padding: 20px 24px;
}
.result-error__title {
  font-weight: 700;
  color: #b91c1c;
  margin: 0 0 6px;
}
.result-error__msg {
  color: #7f1d1d;
  font-size: 0.9rem;
  margin: 0;
  white-space: pre-wrap;
}

/* ── 結果カード ── */
.result {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.result-card {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: 12px;
  padding: 24px;
}
.result-card__title {
  font-size: 1.05rem;
  font-weight: 700;
  color: var(--color-text);
  margin: 0 0 16px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--color-border);
}

/* ── データ概要 ── */
.result-summary {
  font-size: 0.88rem;
  color: var(--color-text);
  white-space: pre-wrap;
  margin: 0;
  line-height: 1.7;
}

/* ── 統計テーブル ── */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 16px;
  margin-bottom: 20px;
}
.stats-block__name {
  font-size: 0.875rem;
  font-weight: 700;
  color: var(--color-text);
  margin: 0 0 8px;
}
.stats-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
}
.stats-table__key {
  color: var(--color-text-muted);
  padding: 3px 0;
  width: 60%;
}
.stats-table__val {
  font-variant-numeric: tabular-nums;
  font-weight: 500;
  text-align: right;
}
.text-warn { color: #b45309; font-weight: 700; }

.stats-sub-title {
  font-size: 0.875rem;
  font-weight: 700;
  color: var(--color-text);
  margin: 0 0 8px;
}
.table-scroll { overflow-x: auto; }
.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
}
.data-table th,
.data-table td {
  padding: 7px 12px;
  border-bottom: 1px solid var(--color-border);
  text-align: right;
}
.data-table th:first-child,
.data-table td:first-child {
  text-align: left;
  font-weight: 600;
}
.data-table th {
  background: var(--color-bg);
  font-weight: 600;
  color: var(--color-text-muted);
  font-size: 0.8rem;
}

/* ── グラフグリッド ── */
.charts-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(480px, 1fr));
  gap: 20px;
}
.chart-item {
  border: 1px solid var(--color-border);
  border-radius: 8px;
  overflow: hidden;
}
.chart-item__label {
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--color-text);
  padding: 10px 14px;
  background: var(--color-bg);
  margin: 0;
  border-bottom: 1px solid var(--color-border);
}
.chart-item__img {
  width: 100%;
  display: block;
}

/* ── LLM 考察 ── */
.llm-analysis {
  font-size: 0.92rem;
  line-height: 1.75;
  color: var(--color-text);
}
.llm-analysis :deep(h1),
.llm-analysis :deep(h2),
.llm-analysis :deep(h3) {
  font-size: 1rem;
  font-weight: 700;
  margin: 16px 0 6px;
  color: var(--color-text);
}
.llm-analysis :deep(p)   { margin: 0 0 10px; }
.llm-analysis :deep(ul),
.llm-analysis :deep(ol)  { margin: 0 0 10px; padding-left: 20px; }
.llm-analysis :deep(code) {
  background: var(--color-bg);
  padding: 2px 5px;
  border-radius: 4px;
  font-size: 0.85em;
}
.llm-analysis :deep(strong) { color: var(--color-text); }

/* ── Excelダウンロードボタン ── */
.result-card--with-action .result-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--color-border);
}
.result-card--with-action .result-card__title {
  margin: 0;
  padding: 0;
  border: none;
}
.btn-excel {
  padding: 8px 20px;
  background: #16a34a;
  color: #fff;
  border: none;
  border-radius: 8px;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s;
  white-space: nowrap;
}
.btn-excel:hover:not(:disabled) {
  background: #15803d;
}
.btn-excel:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.result-card__actions {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
}
.download-error {
  font-size: 0.78rem;
  color: #b91c1c;
  margin: 0;
}
</style>
