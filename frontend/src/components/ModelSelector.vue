<template>
  <div class="model-selector">
    <div v-if="loading" class="ms-loading">読み込み中...</div>

    <template v-else>
      <div class="ms-list" :class="{ 'ms-list--disabled': skipLlm }">
        <label
          v-for="m in models"
          :key="m.name"
          class="ms-row"
          :class="{ 'ms-row--selected': modelValue === m.name }"
        >
          <!-- ラジオボタン -->
          <input
            type="radio"
            class="ms-radio"
            :value="m.name"
            :checked="modelValue === m.name"
            :disabled="skipLlm"
            @change="$emit('update:modelValue', m.name)"
          />

          <!-- モデル情報 -->
          <div class="ms-info">
            <span class="ms-name">{{ m.name }}</span>
            <span v-if="m.description" class="ms-desc">{{ m.description }}</span>
          </div>

          <!-- 状態バッジ / ダウンロードボタン -->
          <div class="ms-action">
            <span v-if="m.installed" class="badge badge--ok">インストール済</span>
            <template v-else>
              <!-- ダウンロード中 -->
              <span v-if="pulling[m.name]" class="badge badge--pulling">
                ⏳ DL中...
              </span>
              <!-- ダウンロード完了（まだ installed に反映される前） -->
              <span v-else-if="pullDone[m.name]" class="badge badge--ok">
                完了
              </span>
              <!-- エラー -->
              <span v-else-if="pullErrors[m.name]" class="badge badge--error" :title="pullErrors[m.name]">
                失敗
              </span>
              <!-- 未インストール -->
              <button
                v-else
                class="btn-dl"
                :disabled="skipLlm || Object.keys(pulling).length > 0"
                @click.prevent="downloadModel(m.name)"
              >
                ダウンロード
              </button>
            </template>
          </div>
        </label>
      </div>

      <div v-if="warning" class="ms-warning">⚠ {{ warning }}</div>
      <div v-if="globalError" class="ms-error">⚠ {{ globalError }}</div>

      <label class="checkbox-label">
        <input
          type="checkbox"
          :checked="skipLlm"
          @change="$emit('update:skipLlm', $event.target.checked)"
        />
        <span>LLM 分析をスキップ（高速）</span>
      </label>
    </template>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, reactive, ref } from 'vue'
import { fetchModels, getPullStatus, pullModel } from '../api.js'

const props = defineProps({
  modelValue: { type: String, default: '' },
  skipLlm:    { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'update:skipLlm'])

const models      = ref([])
const loading     = ref(true)
const warning     = ref('')
const globalError = ref('')

// { modelName: true } — ダウンロード中のモデル
const pulling    = reactive({})
// { modelName: true } — ダウンロード完了（モデル一覧再取得前）
const pullDone   = reactive({})
// { modelName: string } — エラーメッセージ
const pullErrors = reactive({})

// ポーリングタイマーの管理 { modelName: intervalId }
const _timers = {}

async function loadModels() {
  try {
    const data    = await fetchModels()
    models.value  = data.models
    warning.value = data.warning || ''

    // 初期選択: まだ未設定なら default を選択
    if (!props.modelValue) {
      const defaultModel = data.default || (data.models[0]?.name ?? '')
      emit('update:modelValue', defaultModel)
    }
  } catch (e) {
    globalError.value = `モデル一覧の取得に失敗しました: ${e.message}`
    // フォールバック: デフォルトモデルのみ表示
    models.value = [{ name: 'gemma4:e4b', description: 'デフォルト推奨', installed: false }]
    emit('update:modelValue', 'gemma4:e4b')
  } finally {
    loading.value = false
  }
}

async function downloadModel(name) {
  pulling[name]    = true
  delete pullDone[name]
  delete pullErrors[name]

  try {
    const { pull_job_id } = await pullModel(name)
    // ポーリング開始
    _timers[name] = setInterval(async () => {
      try {
        const job = await getPullStatus(pull_job_id)
        if (job.status === 'done') {
          clearInterval(_timers[name])
          delete _timers[name]
          delete pulling[name]
          pullDone[name] = true
          // モデル一覧を再取得して installed フラグを更新
          await loadModels()
          delete pullDone[name]
        } else if (job.status === 'error') {
          clearInterval(_timers[name])
          delete _timers[name]
          delete pulling[name]
          pullErrors[name] = job.error || 'ダウンロードに失敗しました'
        }
      } catch (e) {
        clearInterval(_timers[name])
        delete _timers[name]
        delete pulling[name]
        pullErrors[name] = e.message
      }
    }, 3000)
  } catch (e) {
    delete pulling[name]
    pullErrors[name] = e.message
  }
}

onMounted(loadModels)
onUnmounted(() => {
  Object.values(_timers).forEach(clearInterval)
})
</script>

<style scoped>
/* ── モデルリスト ── */
.ms-loading {
  color: var(--color-text-muted);
  font-size: 0.9rem;
  padding: 8px 0;
}

.ms-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 12px;
}
.ms-list--disabled {
  opacity: 0.45;
  pointer-events: none;
}

.ms-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
  background: var(--color-surface);
}
.ms-row:hover {
  border-color: var(--color-primary);
  background: var(--color-primary-light);
}
.ms-row--selected {
  border-color: var(--color-primary);
  background: var(--color-primary-light);
}

.ms-radio {
  flex-shrink: 0;
  width: 16px;
  height: 16px;
  accent-color: var(--color-primary);
  cursor: pointer;
}

.ms-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.ms-name {
  font-size: 0.92rem;
  font-weight: 600;
  color: var(--color-text);
  font-family: ui-monospace, 'Cascadia Code', monospace;
}
.ms-desc {
  font-size: 0.78rem;
  color: var(--color-text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ms-action {
  flex-shrink: 0;
}

/* ── バッジ ── */
.badge {
  display: inline-block;
  font-size: 0.72rem;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 99px;
  white-space: nowrap;
}
.badge--ok {
  background: var(--color-success-light);
  color: var(--color-success);
}
.badge--pulling {
  background: #fef3c7;
  color: #92400e;
}
.badge--error {
  background: #fee2e2;
  color: #b91c1c;
  cursor: help;
}

/* ── ダウンロードボタン ── */
.btn-dl {
  font-size: 0.75rem;
  font-weight: 600;
  padding: 3px 10px;
  border: 1px solid var(--color-primary);
  border-radius: 6px;
  background: transparent;
  color: var(--color-primary);
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
  white-space: nowrap;
}
.btn-dl:hover:not(:disabled) {
  background: var(--color-primary);
  color: #fff;
}
.btn-dl:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

/* ── 警告・エラー ── */
.ms-warning {
  font-size: 0.8rem;
  color: #b45309;
  background: #fef3c7;
  padding: 6px 10px;
  border-radius: 6px;
  margin-bottom: 8px;
}
.ms-error {
  font-size: 0.8rem;
  color: #b91c1c;
  background: #fee2e2;
  padding: 6px 10px;
  border-radius: 6px;
  margin-bottom: 8px;
}

/* ── スキップチェックボックス ── */
.checkbox-label {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 0.9rem;
  color: var(--color-text-muted);
  cursor: pointer;
  user-select: none;
}
.checkbox-label input[type='checkbox'] {
  width: 16px;
  height: 16px;
  accent-color: var(--color-primary);
  cursor: pointer;
}
</style>
