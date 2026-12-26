<script setup lang="ts">
import { ref, watch } from 'vue'
import { ArrowUpRight } from 'lucide-vue-next'
import { api, moment, preview, type Ref } from './model'
const props = defineProps<{ refs: Ref[] }>()
defineEmits<{ open: [item: Ref] }>()
type Snippets = Record<string, { role: string; text: string; quotes?: [string,string][] }>
const excerpts = ref<Snippets>({})
watch(
  () => props.refs.map((r) => r.mid).join(','),
  async (_, __, onCleanup) => {
    const req = new AbortController()
    onCleanup(() => req.abort())
    excerpts.value = {}
    if (!props.refs.length) return
    try {
      const data = await api<Snippets>(
        'excerpts',
        { ids: props.refs.slice(0, 24).map((r) => r.mid) },
        req.signal,
      )
      if (!req.signal.aborted) excerpts.value = data
    } catch {
      /* The full-text link also works without a preview. */
    }
  },
  { immediate: true },
)
</script>
<template>
  <div class="source-list">
    <button class="source" v-for="(r, i) in refs" :key="r.mid" @click="$emit('open', r)">
      <span class="source-index">{{ String(i + 1).padStart(2, '0') }}</span>
      <span>
        <strong>{{ r.title }}</strong>
        <small
          >{{ excerpts[r.mid] ? (excerpts[r.mid].role === 'user' ? '我' : 'Codex') + ' · ' : ''
          }}{{ moment(r.ts, true) }}</small
        >
        <small v-for="(pair, n) in excerpts[r.mid]?.quotes" :key="n">当时选中 · {{ pair[0] }}　批注 · {{ pair[1] }}</small>
        <span v-if="excerpts[r.mid]" class="excerpt clamp">{{ preview(excerpts[r.mid].text) }}</span>
      </span>
      <ArrowUpRight :size="16" />
    </button>
  </div>
</template>
