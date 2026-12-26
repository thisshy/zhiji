<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { ChevronRight, MessagesSquare, MessageCircleDashed, Check, ListChecks, Trash2 } from 'lucide-vue-next'
import { moment, type Insight, type Question } from './model'
type Topic = Insight | Question
const props = defineProps<{ topics: Topic[] }>()
const emit = defineEmits<{ open: [id: string]; remove: [turns: string[]]; temporary: [] }>()
const selecting = ref(false)
const selected = ref<string[]>([])
const chosen = computed(() => props.topics.filter(t => selected.value.includes(t.id)))
const all = computed(() => !!chosen.value.length && chosen.value.length === props.topics.length)
function finish() {
  selected.value = []
  selecting.value = false
}
function select(id: string) {
  if (!selecting.value) return emit('open', id)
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
      <button v-if="topics.length" class="text-link" @click="selecting = true">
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
    <button v-for="t in topics" :key="t.id" class="panel entry-row"
      :aria-pressed="selecting ? selected.includes(t.id) : undefined" @click="select(t.id)">
      <div class="row">
        <MessagesSquare :size="16" /><span class="sub">{{ moment(t.talk.at(-1)?.ts, true) }} · {{ t.talk.length }} 轮</span>
        <span v-if="selecting" class="push tick"><Check v-if="selected.includes(t.id)" :size="14" /></span>
        <ChevronRight v-else class="push" />
      </div>
      <h3>{{ 'prompt' in t ? t.prompt : t.title }}</h3>
      <p class="clamp">{{ t.talk.at(-1)?.reply }}</p>
    </button>
    <p v-if="!topics.length" class="panel empty">
      从洞察或回答开始的讨论会留在这里。临时聊天只在当前窗口显示。
    </p>
  </div>
</template>
<style scoped>
.discussion-tools button { padding: 6px 1px; min-height: 36px; }
.entry-row[aria-pressed="true"] { border-color: var(--teal); background: var(--soft); }
.tick { width: 20px; height: 20px; border-radius: 6px; display: grid; place-items: center; border: 1px solid var(--faint); }
.entry-row[aria-pressed="true"] .tick { background: var(--teal); color: var(--on-accent); border-color: transparent; }
</style>
