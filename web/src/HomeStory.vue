<script setup lang="ts">
import { computed } from 'vue'
import { ArrowRight, BookOpenText, Feather, Mail, MessagesSquare, Quote } from 'lucide-vue-next'
import { moment, preview, type Item, type Question, type Ref as Source } from './model'
import { titleParts, type HomeCard } from './home'
import { show } from './research'

const props = defineProps<{
  card: Exclude<HomeCard, { kind: 'insight' }>
  paused: boolean
}>()
const emit = defineEmits<{
  talk: [id: string]
  letter: [id: string]
  jump: [source: Source]
  open: [topic: Item]
  question: [topic: Question]
  answer: []
}>()

const last = computed(() => props.card.kind === 'talk' ? props.card.item.talk.at(-1) : undefined)
const source = computed(() => last.value?.citations[0] || props.card.item.refs[0])
const heading = computed(() => {
  const item = props.card.item
  return 'prompt' in item ? item.prompt : item.title
})
const phrases = computed(() => titleParts(heading.value))
const excerpt = computed(() => {
  const { kind, item } = props.card
  if (kind === 'paper') return item.why || item.advice || item.body || item.authors
  if (kind === 'letter') return item.paragraphs[0]
  if (kind === 'question') return item.hint
  const words = preview(last.value?.text || '')
  return words.length > 6 && words !== heading.value ? '你上次说「' + words + '」' : preview(last.value?.reply || '')
})
function details() {
  const { kind, item } = props.card
  if (kind !== 'talk') return read()
  if ('prompt' in item) emit('question', item)
  else emit('open', item)
}
function read() {
  const { kind, item } = props.card
  if (kind === 'talk') emit('talk', item.id)
  else if (kind === 'letter') emit('letter', item.id)
  else if (kind === 'paper') show('detail', item)
  else emit('answer')
}
</script>

<template>
  <div class="hero-content" aria-live="polite">
    <div class="row kicker">
      <template v-if="last"><MessagesSquare :size="17" />接着上次聊<span class="slim" />{{ moment(last.ts) }}</template>
      <template v-else-if="card.kind === 'letter'"><Mail :size="17" />有一封信给你</template>
      <template v-else-if="card.kind === 'paper'"><BookOpenText :size="17" />值得读的论文</template>
      <template v-else><Feather :size="17" />今天想问你</template>
    </div>
    <h2 :class="{ 'paper-title': card.kind === 'paper' }">
      <button @click="details">
        <span v-for="(part,i) in phrases" :key="i" :class="{ phrase: phrases.length > 1 }">{{ part }}</span>
      </button>
    </h2>
    <p v-if="excerpt">{{ excerpt }}</p>
    <div class="hero-actions row">
      <button class="solid" @click="read">
        {{ last ? (paused ? '查看聊天' : '接着聊') : card.kind === 'letter' ? '拆开看看' :
          card.kind === 'paper' ? '看看这篇' : paused ? '查看提问' : '写下回答' }}
        <ArrowRight :size="17" />
      </button>
      <button v-if="source && last" class="hero-chat row" @click="emit('jump', source)">
        <Quote :size="15" />回看原话
      </button>
    </div>
  </div>
</template>
