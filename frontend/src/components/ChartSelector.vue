<template>
  <div class="chart-selector">
    <label class="field-label">グラフ種別（複数選択可）</label>

    <div v-if="loading" class="chart-selector__loading">読み込み中...</div>

    <div v-else class="chart-selector__grid">
      <label
        v-for="chart in chartTypes"
        :key="chart.id"
        class="chart-item"
        :class="{ 'chart-item--selected': selected.includes(chart.id) }"
      >
        <input
          type="checkbox"
          :value="chart.id"
          :checked="selected.includes(chart.id)"
          @change="toggle(chart.id)"
        />
        <div class="chart-item__body">
          <span class="chart-item__label">{{ chart.label }}</span>
          <span class="chart-item__desc">{{ chart.description }}</span>
        </div>
      </label>
    </div>

    <p class="chart-selector__count">
      {{ selected.length }} 種選択中
    </p>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { fetchChartTypes } from '../api.js'

const props = defineProps({
  modelValue: { type: Array, default: () => [] },
})
const emit = defineEmits(['update:modelValue'])

const chartTypes = ref([])
const loading    = ref(true)
const selected   = ref([...props.modelValue])

onMounted(async () => {
  try {
    const data    = await fetchChartTypes()
    chartTypes.value = data
    // デフォルト選択（API が default:"true" を返すもの）
    if (selected.value.length === 0) {
      selected.value = data.filter(c => c.default === 'true').map(c => c.id)
      emit('update:modelValue', selected.value)
    }
  } catch (e) {
    console.error('グラフ種別の取得に失敗:', e)
  } finally {
    loading.value = false
  }
})

function toggle(id) {
  const idx = selected.value.indexOf(id)
  if (idx === -1) {
    selected.value = [...selected.value, id]
  } else {
    selected.value = selected.value.filter(v => v !== id)
  }
  emit('update:modelValue', selected.value)
}
</script>

<style scoped>
.chart-selector {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.field-label {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.chart-selector__loading {
  color: var(--color-text-muted);
  font-size: 0.9rem;
}
.chart-selector__grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 8px;
}
.chart-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
  background: var(--color-bg);
  user-select: none;
}
.chart-item:hover {
  border-color: var(--color-primary);
}
.chart-item--selected {
  border-color: var(--color-primary);
  background: var(--color-primary-light);
}
.chart-item input[type='checkbox'] {
  margin-top: 2px;
  width: 15px;
  height: 15px;
  accent-color: var(--color-primary);
  flex-shrink: 0;
}
.chart-item__body {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.chart-item__label {
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--color-text);
}
.chart-item__desc {
  font-size: 0.775rem;
  color: var(--color-text-muted);
  line-height: 1.3;
}
.chart-selector__count {
  font-size: 0.82rem;
  color: var(--color-text-muted);
  margin: 0;
}
</style>
