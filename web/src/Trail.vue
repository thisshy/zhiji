<script setup lang="ts">
import { ref, watch } from 'vue'
import { ArrowDown, ArrowUp, ArrowUpRight, LoaderCircle } from 'lucide-vue-next'
import { api, label, moment, num, preview, type Hit } from './model'
import Highlighted from './Highlighted.vue'
const props = defineProps<{ term: string; revision: string }>()
const emit = defineEmits<{ jump: [item: Hit, term: string]; fail: [err: unknown]; reset: [] }>()
interface Trail {
  items: Hit[]
  total: number
  threads: number
  months: Record<string, number>
}
const month = ref(''),
  newest = ref(false),
  response = ref<Trail>()
const busy = ref(false),
  failed = ref(false)
const more = ref(0)
watch([() => props.term, () => props.revision], () => (month.value = ''))
watch([() => props.term, () => props.revision, month, newest], () => {
  response.value = undefined
  more.value = 0
  emit('reset')
})
watch(
  [() => props.term, () => props.revision, month, newest, more],
  ([q, _, m, desc, offset], __, onCleanup) => {
    const req = new AbortController()
    failed.value = false
    busy.value = true
    const timer = window.setTimeout(
      async () => {
        try {
          const data = await api<Trail>(
            'trail?' + new URLSearchParams({ q, month: m, newest: String(desc), offset: String(offset) }),
            undefined,
            req.signal,
          )
          if (req.signal.aborted) return
          if (offset && response.value) data.items = [...response.value.items, ...data.items]
          response.value = data
        } catch (e) {
          if (!req.signal.aborted) {
            failed.value = true
            emit('fail', e)
          }
        } finally {
          if (!req.signal.aborted) busy.value = false
        }
      },
      offset ? 0 : 175,
    )
    onCleanup(() => {
      window.clearTimeout(timer)
      req.abort()
    })
  },
  { immediate: true },
)
</script>
<template>
  <template v-if="response?.total">
    <header class="row spread timeline-tools">
      <span>我在 {{ num(response.threads) }} 个对话中提到过，共 {{ num(response.total) }} 条</span>
      <button class="text-link" @click="newest = !newest">
        <component :is="newest ? ArrowDown : ArrowUp" :size="14" />{{ newest ? '最新在前' : '最早在前' }}
      </button>
    </header>
    <div class="row wrap timeline-months" v-if="Object.keys(response.months).length > 1">
      <button class="chip" :class="{ picked: !month }" @click="month = ''">全部月份</button>
      <button
        class="chip"
        v-for="(n, id) in response.months"
        :class="{ picked: month === id }"
        :key="id"
        @click="month = id"
      >
        {{ label(id, true) }}<span>{{ n }}</span>
      </button>
    </div>
    <div class="history-track">
      <button
        class="result"
        data-result
        v-for="m in response.items"
        :key="m.mid"
        @click="emit('jump', m, term)"
      >
        <div class="row">
          <time>{{ moment(m.ts, true) }}</time><ArrowUpRight :size="15" class="push" />
        </div>
        <p><Highlighted :text="preview(m.text)" :term="term" /></p>
        <small>{{ preview(m.title) }}</small>
      </button>
    </div>
    <button
      v-if="response.items.length < response.total && !busy && !failed"
      class="text-link trail-more"
      @click="more = response.items.length"
    >
      继续读，还有 {{ num(response.total - response.items.length) }} 条
    </button>
  </template>
  <p v-else-if="!busy && !failed" class="empty">
    你的原话里没出现过这段文字。时间线只按原文匹配，试试更短的词。
  </p>
  <p v-if="busy" role="status" class="row center muted">
    <LoaderCircle class="spin" :size="15" />正在整理原话
  </p>
  <p v-if="failed" class="muted">暂时无法读取原话，请稍后再试。</p>
</template>
<style scoped>
.timeline-tools {
  font-size: 13px;
  color: var(--muted);
  margin: 9px 0 12px;
  line-height: 1.7;
}
.timeline-tools .text-link {
  font-size: 13px;
}
.timeline-months {
  gap: 6px;
  margin-bottom: 10px;
}
.timeline-months .chip {
  padding: 5px 10px;
  font-size: 12px;
}
.timeline-months .chip span {
  color: var(--muted);
  font-size: 11px;
}
.history-track {
  margin: 8px 0 0 5px;
  padding-left: 20px;
  border-left: 1px solid var(--tint-deep);
}
.history-track .result {
  position: relative;
  padding-block: 13px;
}
.history-track .result:before {
  content: '';
  position: absolute;
  left: -15.5px;
  top: 18px;
  width: 8px;
  height: 8px;
  background: var(--surface);
  border: 2px solid var(--teal);
  border-radius: 50%;
  box-shadow: 0 0 0 3px var(--surface);
  box-sizing: border-box;
}
.history-track .result:hover:before {
  background: var(--teal);
}
.history-track time {
  font-size: 13px;
  color: var(--teal);
  font-weight: 550;
}
.history-track p {
  font-size: 15px;
  line-height: 1.75;
  color: var(--ink);
  margin: 6px 0;
}
.history-track small {
  display: block;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin: 0;
}
.trail-more {
  margin: 15px auto;
}
</style>
