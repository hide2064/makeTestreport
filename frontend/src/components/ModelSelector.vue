<template>
  <div class="model-selector">
    <label class="field-label">AI エンジン（Ollama モデル）</label>

    <div v-if="loading" class="model-selector__loading">読み込み中...</div>

    <template v-else>
      <select
        class="select"
        :value="modelValue"
        @change="$emit('update:modelValue', $event.target.value)"
        :disabled="skipLlm"
      >
        <option v-for="m in models" :key="m" :value="m">{{ m }}</option>
      </select>

      <div v-if="warning" class="model-selector__warning">
        ⚠ {{ warning }}
      </div>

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
import { onMounted, ref } from 'vue'
import { fetchModels } from '../api.js'

const props = defineProps({
  modelValue: { type: String, default: '' },
  skipLlm:    { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'update:skipLlm'])

const models  = ref([])
const loading = ref(true)
const warning = ref('')

onMounted(async () => {
  try {
    const data = await fetchModels()
    models.value  = data.models
    warning.value = data.warning || ''
    // 親に初期値を通知（未設定の場合）
    if (!props.modelValue && models.value.length > 0) {
      emit('update:modelValue', data.default || models.value[0])
    }
  } catch (e) {
    warning.value = `モデル一覧の取得に失敗しました: ${e.message}`
    models.value  = ['gemma4:e4b']
    emit('update:modelValue', 'gemma4:e4b')
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.model-selector {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.field-label {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.select {
  width: 100%;
  padding: 9px 12px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  font-size: 0.95rem;
  background: var(--color-surface);
  color: var(--color-text);
  cursor: pointer;
  transition: border-color 0.15s;
}
.select:focus {
  outline: none;
  border-color: var(--color-primary);
}
.select:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.model-selector__loading {
  color: var(--color-text-muted);
  font-size: 0.9rem;
  padding: 8px 0;
}
.model-selector__warning {
  font-size: 0.8rem;
  color: #b45309;
  background: #fef3c7;
  padding: 6px 10px;
  border-radius: 6px;
}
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
