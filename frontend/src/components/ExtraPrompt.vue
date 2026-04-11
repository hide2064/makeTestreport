<template>
  <div class="extra-prompt">
    <label class="field-label" for="extra-prompt-input">
      追加分析プロンプト
      <span class="field-label__optional">（省略可）</span>
    </label>
    <textarea
      id="extra-prompt-input"
      class="textarea"
      :value="modelValue"
      @input="$emit('update:modelValue', $event.target.value)"
      :maxlength="MAX"
      rows="4"
      placeholder="例: 製造ロット別の傾向差に着目して分析してください。Band7 の TX Power が高めである理由を特に掘り下げてください。"
    />
    <p class="extra-prompt__count">{{ modelValue.length }} / {{ MAX }}</p>
  </div>
</template>

<script setup>
defineProps({
  modelValue: { type: String, default: '' },
})
defineEmits(['update:modelValue'])

const MAX = 1000
</script>

<style scoped>
.extra-prompt {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.field-label {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.field-label__optional {
  font-weight: 400;
  text-transform: none;
  font-size: 0.8rem;
}
.textarea {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  font-size: 0.9rem;
  font-family: inherit;
  color: var(--color-text);
  background: var(--color-surface);
  resize: vertical;
  transition: border-color 0.15s;
  box-sizing: border-box;
  line-height: 1.5;
}
.textarea:focus {
  outline: none;
  border-color: var(--color-primary);
}
.extra-prompt__count {
  font-size: 0.78rem;
  color: var(--color-text-muted);
  text-align: right;
  margin: 0;
}
</style>
