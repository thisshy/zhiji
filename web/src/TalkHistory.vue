<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { ChevronRight, MessagesSquare, MessageCircleDashed, Check, ListChecks, Trash2, Pin, PinOff, Search } from 'lucide-vue-next'
import { moment, type Insight, type Question } from './model'
type Topic = Insight | Question
const props = defineProps<{ topics: Topic[] }>()
const emit = defineEmits<{ open: [id: string, term: string]; pin: [id: string, enabled: boolean]; remove: [turns: string[]]; temporary: [] }>()
const query = ref('')
const shown = computed(() => {
  const q = query.value.trim().toLowerCase()
  return !q ? props.topics : props.topics.filter(t =>
    ('prompt' in t ? t.prompt : t.title).toLowerCase().includes(q) ||
    t.talk.some(v => v.text.toLowerCase().includes(q) || v.reply.toLowerCase().includes(q)))
})
function excerpt(t: Topic) {
  const q = query.value.trim().toLowerCase()
  if (!q) return t.talk.at(-1)?.reply
  const match = t.talk.flatMap(v => [v.text,v.reply]).find(text => text.toLowerCase().includes(q))
  if (!match) return t.talk.at(-1)?.reply
  const offset = Math.max(0, match.toLowerCase().indexOf(q) - 25)
  return (offset ? '…' : '') + match.slice(offset,offset+120)
}
const selecting = ref(false)
const selected = ref<string[]>([])
const chosen = computed(() => props.topics.filter(t => selected.value.includes(t.id)))
const all = computed(() => !!chosen.value.length && chosen.value.length === props.topics.length)
function finish() {
  selected.value = []
  selecting.value = false
}
function select(id: string) {
  if (!selecting.value) return emit('open', id, query.value.trim())
  selected.value = selected.value.includes(id) ? selected.value.filter(i => i !== id) : [...selected.value, id]
}
watch(chosen, (items) => {
  if (!props.topics.length || (selected.value.length && !items.length)) finish()
})
</script>
<template>
  <div class="entries">
    <div class="row spread wrap discussion-tools" v-if="!selecting">
      <button class="text-link" @click="emit('temporary')"><MessageCircleDashed :size="17" />临时聊天</button>
      <button v-if="topics.length" class="text-link" @click="query = ''; selecting = true">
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
    <label v-if="topics.length && !selecting" class="search">
      <Search /><input type="search" v-model="query" placeholder="搜索话题和每一轮对话" aria-label="搜索聊过的内容" />
    </label>
    <div v-for="t in shown" :key="t.id" class="topic-row">
    <button class="panel entry-row"
      :aria-pressed="selecting ? selected.includes(t.id) : undefined" @click="select(t.id)">
      <div class="row">
        <Pin v-if="t.pinned" :size="15" fill="currentColor" /><MessagesSquare v-else :size="16" /><span class="sub">{{ moment(t.talk.at(-1)?.ts, true) }} · {{ t.talk.length }} 轮</span>
        <span v-if="selecting" class="push tick"><Check v-if="selected.includes(t.id)" :size="14" /></span>
        <ChevronRight v-else class="push" />
      </div>
      <h3>{{ 'prompt' in t ? t.prompt : t.title }}</h3>
      <p class="clamp">{{ excerpt(t) }}</p>
    </button>
    <button v-if="!selecting" class="icon-btn pin-topic" :aria-label="t.pinned ? '取消置顶' : '置顶聊天'"
      :title="t.pinned ? '取消置顶' : '置顶聊天'" @click="emit('pin',t.id,!t.pinned)">
      <component :is="t.pinned ? PinOff : Pin" :size="16" />
    </button></div>
    <p v-if="topics.length && !shown.length" class="panel empty">没有找到包含这些字的聊天。</p>
    <p v-if="!topics.length" class="panel empty">
      从洞察或回答开始的讨论会留在这里。临时聊天只在当前窗口显示。
    </p>
  </div>
</template>
<style scoped>
.topic-row { position: relative; }
.topic-row .entry-row { width: 100%; }
.topic-row .row { padding-right: 36px; }
.pin-topic { position: absolute; right: 13px; top: 12px; }
@media(max-width:760px){.pin-topic {right:10px;top:10px}}

.discussion-tools button { padding: 6px 1px; min-height: 36px; }
.entry-row[aria-pressed="true"] { border-color: var(--teal); background: var(--soft); }
.tick { width: 20px; height: 20px; border-radius: 6px; display: grid; place-items: center; border: 1px solid var(--faint); }
.entry-row[aria-pressed="true"] .tick { background: var(--teal); color: var(--on-accent); border-color: transparent; }
</style>
