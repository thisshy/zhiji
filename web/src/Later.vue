<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowUpRight, ChevronDown, CornerDownRight, Footprints, Search, Sprout } from 'lucide-vue-next'
import { api, label, moment, type Journey, type Ref as Source, type View } from './model'

const props = defineProps<{ view: View }>()
const changes = ref(false)
const emit = defineEmits<{ jump: [item: Source]; fail: [e: unknown]; inspect: [id: string] }>()
const rows = ref<Journey[]>([])
const opened = ref('')
const query = ref('')
const loading = ref(true)
const more = ref(10)
const failed = ref(false)
const tries = ref(0)
watch([() => props.view.libraryRev, () => props.view.analysisOptions.access.history, () => props.view.days[0]?.ts,
  () => props.view.lastAnalysis.at, () => props.view.lastAnalysis.status, tries], async (_, __, cleanup) => {
  const request = new AbortController()
  cleanup(() => request.abort())
  loading.value = true
  failed.value = false
  rows.value = []
  try {
    const result = await api<Journey[]>('journeys', undefined, request.signal)
    if (!request.signal.aborted) rows.value = result
  } catch (e) {
    if (!request.signal.aborted) { failed.value = true; emit('fail', e) }
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}, { immediate: true })
const filtered = computed(() => {
  const term = query.value.trim().toLowerCase()
  return rows.value.filter(row =>
    (!changes.value || row.steps.some(s => s.stage === '转折') || row.revision)
    && (!term || [row.title, row.revision, row.earlier, ...row.steps.map(s => s.text)]
      .some(x => x?.toLowerCase().includes(term))))
})
watch([query, changes], () => { more.value = 10; opened.value = '' })
function day(ts: number) { return moment(ts, true).split(' ')[0] }
</script>

<template>
  <div class="paths">
    <div class="row spread wrap heading">
      <button class="chip" :class="{ picked: changes }" :aria-pressed="changes" @click="changes = !changes">
        <Sprout :size="15" />我的变化
      </button>
      <label class="search"><Search /><input type="search" v-model="query" placeholder="找一件事" aria-label="搜索后来的进展" /></label>
    </div>
    <p class="panel empty" v-if="loading" aria-live="polite">正在整理进展…</p>
    <div v-else-if="failed" class="panel empty"><button class="text-link" @click="tries++">重新读取</button></div>
    <div v-else-if="!filtered.length" class="panel empty">
      <Sprout :size="25" />
      <p>{{ query ? '没找到相关的事，换个词试试。' : changes ? '还没找到前后想法有变化的事。' :
        view.analysisOptions.access.history ? '同一件事有了新进展，就会出现在这里。' : '已关闭历史取材。' }}</p>
    </div>
    <div class="entries">
      <article class="panel path-card" v-for="(row,i) in filtered.slice(0,more)" :key="row.id">
        <button class="path-head" @click="opened = opened === row.id ? '-' : row.id"
          :aria-expanded="opened ? opened === row.id : i === 0">
          <div class="row"><span class="tag"><Footprints :size="14" />{{ row.local ? '原话摘录' : '知己整理' }}</span>
            <span class="sub">{{ day(row.steps[0].ref.ts) }} — {{ day(row.steps.at(-1)!.ref.ts) }}</span>
            <ChevronDown class="push" :size="17" />
          </div>
          <h2>{{ row.title }}</h2>
          <p class="clamp" v-if="opened ? opened !== row.id : i > 0">{{ row.steps.at(-1)!.text }}</p>
        </button>
        <div v-if="opened ? opened === row.id : i === 0" class="path-body" v-fold="i">
          <div v-if="changes" class="comparison">
            <button v-for="(step,k) in [row.steps[0],row.steps.at(-1)!]" :key="step.ref.mid" @click="emit('jump',step.ref)">
              <span class="row">{{ k ? '后来' : '起初' }} · {{ day(step.ref.ts) }} <ArrowUpRight :size="14" /></span>
              {{ step.text }}
            </button>
          </div>
          <ol v-else>
            <li v-for="step in row.steps" :key="step.ref.mid">
              <button @click="emit('jump', step.ref)">
                <span class="row"><b>{{ step.stage }}</b>{{ moment(step.ref.ts, true) }}<ArrowUpRight :size="14" /></span>
                {{ step.text }}
              </button>
            </li>
          </ol>
          <div v-if="row.earlier && row.revision" class="revision">
            <button class="text-link" @click="emit('inspect',row.opinion!)">{{ label(row.earlierDate!,true) }} · 知己当时说 <ArrowUpRight :size="15" /></button>
            <p class="muted">{{ row.earlier }}</p>
            <strong class="row"><CornerDownRight :size="16" />现在再看</strong>
            <p>{{ row.revision }}</p>
          </div>
          <small>{{ row.local ? '同一段对话的原话，阶段由本机推测。' : '知己根据你说过的话整理。' }}点任一步查看原文。</small>
        </div>
      </article>
    </div>
    <button v-if="more < filtered.length" class="border-btn next" @click="more+=10">再看十件</button>
  </div>
</template>

<style scoped>
.paths { max-width: 940px; margin-inline: auto; }
.heading { margin: 0 0 18px; }
.heading .search { width: min(100%, 237px); }
.heading .chip { white-space: nowrap; }
.path-card { overflow: hidden; }
.path-head { display: block; padding: 22px 26px; width: 100%; text-align: left; }
.path-head h2 { margin-top: 13px; font: 600 22px/1.5 var(--title); }
.path-head .tag { padding: 4px 9px; display: flex; align-items: center; font-size: 12px; }
.path-head .push { color: var(--muted); flex-shrink: 0; }
.path-head[aria-expanded=true] .push { transform: rotate(180deg); }
.path-head p { color: var(--fade); margin-top: 8px; }
.path-body { padding: 0 26px 24px; }
ol { padding: 0; list-style: none; margin: 0 0 15px 5px; }
li { position: relative; padding-left: 23px; }
li:not(:last-child)::before { content: ''; position: absolute; top: 14px; bottom: -14px; left: 0; width: 1px; background: var(--tint-deep); }
li::after { content: ''; position: absolute; top: 9px; left: -4px; width: 7px; height: 7px; background: var(--surface); border: 1px solid var(--teal); border-radius: 50%; }
li:last-child::after { background: var(--teal); box-shadow: 0 0 0 5px var(--tint); }
.path-body button:not(.text-link) { display: block; width: 100%; text-align: left; line-height: 1.85; overflow-wrap: anywhere; }
li:not(:last-child) button { padding-bottom: 21px; }
.path-body button span { font-size: 13px; margin-bottom: 4px; color: var(--muted); }
.path-body b,.revision strong,.path-body button:hover,.path-head:hover h2 { color: var(--teal); }
.path-body small { color: var(--muted); display: block; font-size: 12px; margin-top: 16px; }
.comparison { display: grid; grid-template-columns: repeat(2,1fr); gap: 12px; }
.comparison button,.revision { padding: 16px 18px; border-radius: 15px; background: var(--soft); }
.comparison button:last-child { background: var(--tint); }
.revision { margin-top: 17px; }
.revision strong { margin-top: 14px; font-size: 14px; }
.revision p { margin-top: 6px; line-height: 1.8; }
.next { margin: 18px auto; }
@media(max-width:680px){
 .heading .search { min-width: 0; flex: 1; }
 .path-head { padding: 17px; }
 .path-head .sub { font-size: 11px; }
 .path-head h2 { font-size: 19px; }
 .path-body { padding: 0 17px 19px; }
 .comparison { grid-template-columns: 1fr; }
}
</style>
