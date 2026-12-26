<script setup lang="ts">
import { computed } from 'vue'
const props = defineProps<{ text: string; term: string }>()
const parts = computed(() => {
  const q = props.term.trim()
  if (!q) return [props.text]
  // Literal matching only, including braces, LaTeX, regex punctuation and HTML.
  const literal = q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const parts: string[] = []
  let pos = 0
  for (const m of props.text.matchAll(new RegExp(literal, 'giu'))) {
    parts.push(props.text.slice(pos, m.index), m[0])
    pos = m.index + m[0].length
    if (parts.length >= 240) break
  }
  parts.push(props.text.slice(pos))
  return parts
})
</script>
<template>
  <template v-for="(part, i) in parts" :key="i"
    ><mark v-if="i % 2">{{ part }}</mark
    ><template v-else>{{ part }}</template></template
  >
</template>
