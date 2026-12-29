<script setup lang="ts">
import { computed } from 'vue'
import { ArrowUpRight, ChevronRight, Newspaper, ListChecks, BookOpenText, Telescope, NotebookPen } from 'lucide-vue-next'
import type { View } from './model'
import { desk, show, tasks, reading, projects, currentWeek, when, type Tab } from './research'
const props = defineProps<{ state: View; full?: boolean }>()
defineEmits<{ go: [tab: Tab] }>()
const today = computed(() => props.state.today)
const urgent = computed(() => tasks.value.filter(t => t.due && t.due.slice(0, 10) <= today.value))
const highlights = computed(() => projects.value.filter(p => p.next || p.questions || p.progress).slice(0, 2))
const focus = computed(() => {
  const first = tasks.value[0]
  if (first) return (first.due ? when(first.due, today.value) + '　' : '') + first.title
  if (highlights.value.length) return highlights.value[0].title + ' · ' + (highlights.value[0].next || highlights.value[0].questions || highlights.value[0].progress)
  if (reading.value.length) return reading.value[0].title
  return '今天想做什么？先记下来'
})
</script>

<template>
  <div v-if="full" class="desk-brief-full">
    <section>
      <div class="row spread">
        <h3>今天先做什么</h3>
        <button class="text-link" @click="$emit('go','task')">全部待办 <ChevronRight :size="15" /></button>
      </div>
      <button v-for="(r,i) in tasks.slice(0,3)" :key="r.id" class="brief-line" @click="show('detail',r,'brief')">
        <span class="brief-num">{{ i + 1 }}</span>
        <span><strong>{{ r.title }}</strong><small>{{ [when(r.due, today), r.person, r.suggestDone ? '待核对是否完成' : ''].filter(Boolean).join(' · ') }}</small></span>
        <ArrowUpRight :size="16" />
      </button>
      <p v-if="!tasks.length" class="desk-muted">没有未完成的待办。</p>
    </section>
    <section v-if="highlights.length">
      <div class="row spread"><h3>项目下一步</h3><button class="text-link" @click="$emit('go','project')">查看项目 <ChevronRight :size="15" /></button></div>
      <button v-for="r in highlights" :key="r.id" class="brief-line" @click="show('detail',r,'brief')">
        <Telescope :size="18" /><span><strong>{{ r.title }}</strong><small class="clamp">{{ r.next || r.questions || r.progress }}</small></span>
      </button>
    </section>
    <section>
      <div class="row spread"><h3>最近值得读的</h3><button class="text-link" @click="$emit('go','paper')">论文 <ChevronRight :size="15" /></button></div>
      <button v-for="r in reading.slice(0,3)" :key="r.id" class="brief-line" @click="show('detail',r,'brief')">
        <BookOpenText :size="18" /><span><strong>{{ r.title }}</strong><small class="clamp">{{ r.why || r.body }}</small></span>
      </button>
      <p v-if="!reading.length" class="desk-muted">{{ desk.data?.jobs.papers?.message || '有和你研究相关的新论文时，会放在这里。' }}</p>
    </section>
    <button v-if="currentWeek" class="brief-line" @click="show('detail',currentWeek,'brief')">
      <NotebookPen :size="17"/><span>{{ currentWeek.title }}</span><ChevronRight :size="16" />
    </button>
  </div>
  <div v-else-if="desk.data" class="brief-bar panel">
    <button class="brief-title" @click="show('brief')">
      <Newspaper :size="18" />今日简报<ChevronRight :size="14" />
    </button>
    <button class="brief-focus" @click="!state.paused && !tasks.length && !reading.length && !highlights.length ? show('quick') : show('brief')">
      {{ focus }}
    </button>
    <div class="row">
      <button class="brief-chip" @click="$emit('go','task')"><ListChecks :size="17" />{{ urgent.length ? urgent.length + ' 项到期' : tasks.length + ' 项待办' }}</button>
      <button class="brief-chip" @click="$emit('go','paper')"><BookOpenText :size="16"/>{{ reading.length ? reading.length + ' 篇待读' : '论文' }}</button>
    </div>
  </div>
</template>
