<script setup lang="ts">
import { computed } from 'vue'
import type { Profile, Catalog } from './model'
import { strength, mismatch } from './models'
const profile = defineModel<Profile>({ required: true })
const props = defineProps<{ catalog?: Catalog; label: string; loading: boolean }>()
const models = computed(() => props.catalog?.models || [])
const selected = computed(() =>
  models.value.find((m) => m.id === (profile.value.model || props.catalog?.configured)),
)
const choices = computed(() => selected.value?.efforts || [])
const defaultValue = computed(() =>
  profile.value.model ? selected.value?.defaultEffort : props.catalog?.effort,
)
function selectModel(e: Event) {
  const model = (e.target as HTMLSelectElement).value
  const next = { ...profile.value, model }
  if (mismatch(next, props.catalog)) next.effort = ''
  profile.value = next
}
</script>
<template>
  <div class="picking">
    <label
      >分析模型
      <select :aria-label="label + '模型'" :value="profile.model" @change="selectModel">
        <option value="">
          跟随 Codex{{ catalog?.configured ? ' · ' + catalog.configured : loading ? ' · 读取中…' : '' }}
        </option>
        <option v-if="profile.model && !selected" :value="profile.model">
          {{ profile.model }}{{ catalog ? '（不可用）' : '' }}
        </option>
        <option v-for="m in models" :key="m.id" :value="m.id">{{ m.name }}</option>
      </select>
    </label>
    <label
      >推理强度
      <select :aria-label="label + '推理强度'" v-model="profile.effort">
        <option value="">
          {{ profile.model ? '模型默认' : '跟随 Codex' }}{{ defaultValue ? ' · ' + defaultValue : '' }}
        </option>
        <option v-if="profile.effort && !choices.includes(profile.effort)" :value="profile.effort">
          {{ strength(profile.effort) }}{{ selected ? '（不可用）' : '' }}
        </option>
        <option v-for="id in choices" :value="id" :key="id">{{ strength(id) }}</option>
      </select>
    </label>
  </div>
  <p v-if="mismatch(profile, catalog)" class="muted picker-warning" role="alert">
    当前组合在本机不可用，请重新选择模型或推理强度。
  </p>
</template>
<style scoped>
.picking {
  display: grid;
  grid-template-columns: minmax(0, 1.56fr) minmax(0, 1fr);
  gap: 12px;
  margin: 12px 0;
}
.picking label {
  min-width: 0;
  display: block;
  font-size: 13px;
  color: var(--muted);
}
.picking select {
  display: block;
  margin-top: 6px;
  padding: 10px 8px;
  color: var(--ink);
  font-size: 14px;
  border-radius: 10px;
  text-overflow: ellipsis;
}
.picker-warning {
  color: var(--gold);
}
@media (max-width: 550px) {
  .picking {
    grid-template-columns: minmax(0, 1fr);
    gap: 9px;
  }
  .picking select {
    padding: 9px;
    font-size: 15px;
  }
}
</style>
