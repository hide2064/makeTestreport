<template>
  <div
    class="dropzone"
    :class="{ 'dropzone--active': isDragging, 'dropzone--selected': file }"
    @dragover.prevent="isDragging = true"
    @dragleave.prevent="isDragging = false"
    @drop.prevent="onDrop"
    @click="triggerInput"
  >
    <input
      ref="inputRef"
      type="file"
      accept=".csv,.xlsx,.xls"
      class="dropzone__input"
      @change="onFileChange"
    />

    <template v-if="!file">
      <div class="dropzone__icon">📂</div>
      <p class="dropzone__label">ファイルをドロップ、またはクリックして選択</p>
      <p class="dropzone__hint">対応形式: CSV / Excel (.xlsx, .xls)</p>
    </template>

    <template v-else>
      <div class="dropzone__icon">✅</div>
      <p class="dropzone__label">{{ file.name }}</p>
      <p class="dropzone__hint">{{ formatBytes(file.size) }} — クリックで変更</p>
    </template>
  </div>
</template>

<script setup>
import { ref } from 'vue'

const emit = defineEmits(['update:modelValue'])
const props = defineProps({
  modelValue: { type: File, default: null },
})

const isDragging = ref(false)
const inputRef   = ref(null)
const file       = ref(props.modelValue)

function triggerInput() {
  inputRef.value?.click()
}

function onDrop(e) {
  isDragging.value = false
  const dropped = e.dataTransfer?.files?.[0]
  if (dropped) setFile(dropped)
}

function onFileChange(e) {
  const selected = e.target.files?.[0]
  if (selected) setFile(selected)
}

function setFile(f) {
  file.value = f
  emit('update:modelValue', f)
}

function formatBytes(bytes) {
  if (bytes < 1024)       return `${bytes} B`
  if (bytes < 1024 ** 2)  return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 ** 2).toFixed(1)} MB`
}
</script>

<style scoped>
.dropzone {
  border: 2px dashed var(--color-border);
  border-radius: 12px;
  padding: 40px 24px;
  text-align: center;
  cursor: pointer;
  transition: border-color 0.2s, background 0.2s;
  background: var(--color-bg);
  user-select: none;
}
.dropzone:hover,
.dropzone--active {
  border-color: var(--color-primary);
  background: var(--color-primary-light);
}
.dropzone--selected {
  border-color: var(--color-success);
  background: var(--color-success-light);
}
.dropzone__input {
  display: none;
}
.dropzone__icon {
  font-size: 2.4rem;
  margin-bottom: 8px;
}
.dropzone__label {
  font-size: 1rem;
  font-weight: 600;
  color: var(--color-text);
  margin: 0 0 4px;
}
.dropzone__hint {
  font-size: 0.85rem;
  color: var(--color-text-muted);
  margin: 0;
}
</style>
