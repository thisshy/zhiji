<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ArrowUp, MessageCircleDashed, ShieldCheck } from 'lucide-vue-next'
import { phone } from './phone'
import Dialog from './Dialog.vue'
import { AccessDenied, api } from './model'

const props = defineProps<{ topic: string }>()
const emit = defineEmits<{ close: []; denied: [] }>()
const input = ref<HTMLTextAreaElement>()
const draft = ref('')
const pairs = ref<{ text: string; reply: string }[]>([])
const waiting = ref('')
const error = ref('')
let request: AbortController | undefined

function reset() {
  request?.abort()
  request = undefined
  pairs.value = []
  draft.value = waiting.value = error.value = ''
  if (input.value) input.value.value = ''
}
function leave() {
  reset()
  emit('close')
}
onMounted(() => {
  window.addEventListener('pagehide', leave)
  if (matchMedia('(pointer:fine)').matches) input.value?.focus()
})
onBeforeUnmount(() => {
  window.removeEventListener('pagehide', leave)
  reset()
})
async function bottom() {
  await nextTick()
  const body = input.value?.closest('.dialog-body')
  if (body) body.scrollTop = body.scrollHeight
}
async function send() {
  const text = draft.value.trim()
  if (!text || request) return
  const ctrl = new AbortController()
  request = ctrl
  const history = pairs.value.slice(-10).map((p) => ({
    text: Array.from(p.text).slice(0, 800).join(''),
    reply: Array.from(p.reply).slice(0, 600).join(''),
  }))
  waiting.value = text
  draft.value = error.value = ''
  bottom()
  try {
    const result = await api<{ reply: string }>('talk/temporary', { topic: props.topic, text, history }, ctrl.signal)
    if (request === ctrl) pairs.value.push({ text, reply: result.reply })
  } catch (e) {
    if (request !== ctrl) return
    if (e instanceof AccessDenied) {
      reset()
      emit('denied')
      return
    }
    draft.value = text
    error.value = e instanceof Error && e.message !== 'Failed to fetch'
      ? e.message : '连接中断了，可以再发一次。'
  } finally {
    if (request === ctrl) {
      request = undefined
      waiting.value = ''
      await bottom()
      if (matchMedia('(pointer:fine)').matches) input.value?.focus({ preventScroll: true })
    }
  }
}
</script>

<template>
  <Dialog title="临时聊天" class="talk-dialog brief-chat" @close="leave">
    <template #tools>
      <span class="brief-tag"><ShieldCheck :size="14" /> 关闭即清空</span>
    </template>
    <div class="talk-feed" aria-live="polite">
      <div v-if="!pairs.length && !waiting" class="brief-intro">
        <span class="brief-mark"><MessageCircleDashed :size="29" :stroke-width="1.65" /></span>
        <h2>{{ topic || '想聊点什么？' }}</h2>
        <p>只聊这一次。知己不保存草稿和对话，也不把它们用于以后的分析。</p>
      </div>
      <div v-else-if="topic" class="opening"><strong>{{ topic }}</strong></div>
      <div v-for="(pair, i) in pairs" :key="i" class="pair">
        <div class="spoken"><p>{{ pair.text }}</p></div>
        <div class="friend"><b>知己</b><p>{{ pair.reply }}</p></div>
      </div>
      <template v-if="waiting">
        <div class="spoken"><p>{{ waiting }}</p></div>
        <p class="row muted" role="status">
          <span class="ripples" aria-hidden="true"><i /><i /><i /></span>知己在想…
        </p>
      </template>
      <p v-if="error" class="notice" role="alert">{{ error }}</p>
    </div>
    <div class="talk-editor">
      <div class="writer-line ink-field" :class="{ 'glow-frame': !!waiting }">
        <textarea
          ref="input"
          rows="2"
          v-model="draft"
          :disabled="!!waiting"
          autocomplete="off"
          autocorrect="off"
          spellcheck="false"
          aria-label="临时消息"
          :enterkeyhint="phone ? 'send' : undefined"
          @zhiji-send="send()"
          maxlength="4000"
          @keydown.ctrl.enter.prevent="!$event.isComposing && send()"
          @keydown.meta.enter.prevent="!$event.isComposing && send()"
          :placeholder="pairs.length ? '接着说…' : '从这里开始…'"
        ></textarea>
        <button class="send solid" :disabled="!!waiting || !draft.trim()" aria-label="发送临时消息" @click="send">
          <ArrowUp :size="20" />
        </button>
      </div>
      <div class="editor-foot"><small>使用 Codex 临时会话。只参考本窗口最近十轮，不写入记忆。</small></div>
    </div>
  </Dialog>
</template>
<style scoped>
.brief-tag, .brief-mark {
  color: var(--teal);
  background: var(--tint);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 99px;
}
.brief-tag { gap: 4px; padding: 4px 10px; font-size: 12px; margin-left: 5px; }
.brief-mark {
  width: 62px;
  height: 62px;
  box-shadow: 0 0 0 9px color-mix(in srgb, var(--tint) 45%, transparent);
}
.brief-intro { text-align: center; padding: min(12dvh, 112px) 12px 30px; margin: auto; max-width: 370px; }
.brief-intro h2 { margin: 27px 0 12px; font: 600 23px/1.5 var(--title); }
.brief-intro p { color: var(--muted); font-size: 14px; }
.talk-feed { overflow-wrap: anywhere; }
</style>
