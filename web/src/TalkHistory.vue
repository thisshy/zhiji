<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { ChevronRight, MessagesSquare, MessageCircleDashed, Check, ListChecks, Trash2, Pin, PinOff, Search } from 'lucide-vue-next'
import { moment, type Insight, type Question } from './model'
type Topic = Insight | Question
const props = defineProps<{ topics: Topic[]; answers: Question[]; paused: boolean }>()
const emit = defineEmits<{ answer: [id: string]; open: [id: string, term: string]; pin: [id: string, enabled: boolean]; remove: [turns: string[]]; temporary: [] }>()
const query = ref('')
const selecting = ref(false)
const answersOnly = ref(false)
const term = computed(() => query.value.trim().toLowerCase())
const hasHistory = computed(() => !!(props.topics.length || props.answers.length))
function answer(t: Topic) {
  if (selecting.value || !('prompt' in t) || !t.answer?.text || t.answer.skip) return
  if (answersOnly.value || !t.talk.length) return t.answer
  const q = term.value
  if (q && t.answer.text.toLowerCase().includes(q) && !matchesChat(t, q)) return t.answer
}
function matchesChat(t: Topic, q: string) {
  return t.talk.some(v => v.text.toLowerCase().includes(q) || v.reply.toLowerCase().includes(q))
}
function stamp(t: Topic) {
  return answer(t)?.ts ?? t.talk.at(-1)?.ts ?? 0
}
const shown = computed(() => {
  if (selecting.value) return props.topics
  const rows = answersOnly.value ? props.answers :
    [...props.topics, ...props.answers.filter(t => !t.talk.length)]
      .sort((a,b) => Number(!!b.pinned) - Number(!!a.pinned) || stamp(b) - stamp(a))
  const q = term.value
  return !q ? rows : rows.filter(t =>
    ('prompt' in t ? t.prompt : t.title).toLowerCase().includes(q) ||
    answer(t)?.text.toLowerCase().includes(q) ||
    (!answersOnly.value && matchesChat(t, q)))
})
function excerpt(t: Topic) {
  const q = term.value
  const saved = answer(t)?.text
  const fallback = saved || t.talk.at(-1)?.reply
  if (!q) return fallback
  const match = saved || t.talk.flatMap(v => [v.text,v.reply]).find(text => text.toLowerCase().includes(q))
  if (!match) return fallback
  const offset = Math.max(0, match.toLowerCase().indexOf(q) - 25)
  return (offset ? '…' : '') + match.slice(offset,offset+120)
}
const selected = ref<string[]>([])
const chosen = computed(() => props.topics.filter(t => selected.value.includes(t.id)))
const all = computed(() => !!chosen.value.length && chosen.value.length === props.topics.length)
function finish() {
  selected.value = []
  selecting.value = false
}
function select(t: Topic) {
  const id = t.id
  if (answer(t)) return emit('answer', id)
  if (!selecting.value) return emit('open', id, query.value.trim())
  selected.value = selected.value.includes(id) ? selected.value.filter(i => i !== id) : [...selected.value, id]
}
watch(() => props.paused, paused => { if (paused) finish() })
watch(() => props.answers.length, count => { if (!count) answersOnly.value = false })
watch(chosen, (items) => {
  if (!props.topics.length || (selected.value.length && !items.length)) finish()
})
</script>
<template>
  <div class="entries">
    <div class="row spread wrap discussion-tools" v-if="!selecting">
      <button v-if="answers.length" class="chip" :class="{picked: answersOnly}" :aria-pressed="answersOnly"
        @click="answersOnly = !answersOnly">我的回答</button>
      <button v-if="!paused" class="text-link" @click="emit('temporary')"><MessageCircleDashed :size="17" />临时聊天</button>
      <button v-if="!paused && topics.length && !answersOnly" class="text-link" @click="query = ''; selecting = true">
        <ListChecks :size="17" />管理
      </button>
    </div>
    <div class="row wrap discussion-tools" v-else>
      <button class="text-link" @click="selected = all ? [] : topics.map(t => t.id)">{{ all ? '取消全选' : '全选' }}</button>
      <button class="text-link push" @click="finish">取消</button>
      <button
        v-if="!chosen.length || all"
        class="text-link destructive"
        @click="emit('remove', topics.flatMap(t => t.talk.map(pair => pair.id)))"
      ><Trash2 :size="16" />清空聊天</button>
      <button v-else class="text-link destructive"
        @click="emit('remove', chosen.flatMap(t => t.talk.map(pair => pair.id)))"
      ><Trash2 :size="16" />删除所选 ({{ chosen.length }})</button>
    </div>
    <label v-if="hasHistory && !selecting" class="search">
      <Search /><input type="search" v-model="query" placeholder="搜索话题、回答和聊天" aria-label="搜索聊过的内容" />
    </label>
    <div v-for="t in shown" :key="t.id" class="topic-row">
    <button class="panel entry-row"
      :aria-pressed="selecting ? selected.includes(t.id) : undefined" @click="select(t)">
      <div class="row">
        <Pin v-if="t.pinned && !answer(t)" :size="15" fill="currentColor" /><MessagesSquare v-else :size="16" /><span class="sub">{{ moment(stamp(t), true) }} · {{ answer(t) ? '我的回答' : t.talk.length + ' 轮' }}</span>
        <span v-if="selecting" class="push tick"><Check v-if="selected.includes(t.id)" :size="14" /></span>
        <ChevronRight v-else class="push" />
      </div>
      <h3>{{ 'prompt' in t ? t.prompt : t.title }}</h3>
      <p class="clamp">{{ excerpt(t) }}</p>
    </button>
    <button v-if="!paused && !selecting && !answer(t)" class="icon-btn pin-topic" :aria-label="t.pinned ? '取消置顶' : '置顶聊天'"
      :title="t.pinned ? '取消置顶' : '置顶聊天'" @click="emit('pin',t.id,!t.pinned)">
      <component :is="t.pinned ? PinOff : Pin" :size="16" />
    </button></div>
    <p v-if="hasHistory && !shown.length" class="panel empty">没找到相关内容。</p>
    <p v-if="!hasHistory" class="panel empty">
      回答和聊天会留在这里，临时聊天除外。
    </p>
  </div>
</template>
<style scoped>
.topic-row { position: relative; }
.topic-row .entry-row { width: 100%; }
.topic-row .row { padding-right: 36px; }
.pin-topic { position: absolute; right: 13px; top: 12px; }
@media(max-width:760px){.pin-topic {right:10px;top:10px}}

.discussion-tools .text-link { padding: 6px 1px; min-height: 36px; }
.entry-row[aria-pressed="true"] { border-color: var(--teal); background: var(--soft); }
.tick { width: 20px; height: 20px; border-radius: 6px; display: grid; place-items: center; border: 1px solid var(--faint); }
.entry-row[aria-pressed="true"] .tick { background: var(--teal); color: var(--on-accent); border-color: transparent; }
</style>
