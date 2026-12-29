<script setup lang="ts">
import { computed, ref, watch, nextTick, onMounted } from 'vue'
import { ArrowUp, MessagesSquare, ArrowUpRight, MessageCircleDashed, Trash2 } from 'lucide-vue-next'
import Dialog from './Dialog.vue'
import Highlighted from './Highlighted.vue'
import Sources from './Sources.vue'
import { moment, type Question, type Insight, type Ref as Source, type View } from './model'

const props = defineProps<{
  handoff: boolean
  paused: boolean
  history: boolean
  item: Insight | Question
  term: string
  status: View['talkStatus']
  busy: boolean
  pending: string
  back: boolean
}>()
const emit = defineEmits<{
  temporary: [topic: string]
  remove: [ids: string[]]
  handover: [text: string]
  close: []
  send: [text: string, answer: boolean]
  jump: [source: Source]
}>()
const entry = ref<HTMLTextAreaElement>()
const feed = ref<HTMLElement>()
const draft = ref('')
const key = 'zhiji.draft.talk.' + props.item.id
const turns = computed(() => props.item.talk)
const hit = ref(0)
const matches = computed(() => props.term ? turns.value.filter(t =>
  [t.text,t.reply].some(text => text.toLowerCase().includes(props.term.toLowerCase()))) : [])
async function locate(delta = 0) {
  await nextTick()
  if (!matches.value.length) return
  hit.value = (hit.value + delta + matches.value.length) % matches.value.length
  const boxes = feed.value?.querySelectorAll<HTMLElement>('.pair')
  const index = turns.value.indexOf(matches.value[hit.value])
  const el = boxes?.[index]
  if (el) (el.querySelector('mark') || el).scrollIntoView({ block: 'center' })
}
const last = computed(() => turns.value.at(-1))
const question = computed(() => ('prompt' in props.item ? props.item : undefined))
const saved = computed(() => {
  const a = question.value?.answer
  return a?.text && !a.skip && !turns.value.some((t) => t.text === a.text) ? a.text : ''
})
const working = computed(
  () => !!props.pending || (props.status.id === props.item.id && props.status.status === 'working'),
)
// Keep the draft for retries, but only show the outgoing text in its bubble.
const editor = computed({
  get: () => working.value ? '' : draft.value,
  set: (text: string) => { draft.value = text },
})
const error = computed(() =>
  props.status.id === props.item.id && props.status.status === 'error' ? props.status.message : '',
)
function send() {
  const text = draft.value.trim()
  if (!text || props.busy || working.value) return
  emit('send', text, false)
}
function onEnter(event: KeyboardEvent) {
  // Some IMEs signal candidate confirmation only with keyCode 229.
  if (event.isComposing || event.keyCode === 229 || event.shiftKey || event.altKey) return
  event.preventDefault()
  if (!event.repeat) send()
}
async function bottom() {
  await nextTick()
  const body = feed.value?.closest('.dialog-body')
  if (body) body.scrollTop = body.scrollHeight
}
onMounted(() => {
  try {
    const prior = sessionStorage.getItem(key)
    if (prior && prior.trim() !== last.value?.text) draft.value = prior
    else if (prior) sessionStorage.removeItem(key)
  } catch {}
  if (matches.value.length) locate()
  else if (turns.value.length || working.value) bottom()
})
watch(draft, (value) => {
  try {
    if (value) sessionStorage.setItem(key, value)
    else sessionStorage.removeItem(key)
  } catch {}
})
watch(
  () => last.value?.id,
  () => {
    if (last.value?.text === draft.value.trim()) draft.value = ''
    bottom()
  },
)
watch(working, bottom)
</script>
<template>
  <Dialog title="和知己聊聊" class="talk-dialog" :back="back" @return="emit('close')" @close="emit('close')">
    <template v-if="!paused" #tools>
      <button class="text-link open-brief" title="只带上当前话题，单独开一个临时窗口"
        @click="emit('temporary', 'prompt' in item ? item.prompt : item.title)">
        <MessageCircleDashed :size="16" />临时聊天
      </button>
      <button v-if="turns.length" class="icon-btn destructive" aria-label="删除整段聊天" title="删除整段聊天"
        :disabled="busy || working" @click="emit('remove', turns.map(turn => turn.id))">
        <Trash2 :size="16" />
      </button>
    </template>
    <div ref="feed" class="talk-feed">
      <div class="opening">
        <div class="row">
          <MessagesSquare :size="16" />{{ question ? '那次提问' : '当时的看法' }} · {{ item.date }}
        </div>
        <h2>{{ 'prompt' in item ? item.prompt : item.title }}</h2>
        <details v-if="'lead' in item" :open="!turns.length">
          <summary>知己当时怎么说</summary>
          <p v-for="line in [item.lead, item.reason, item.action].filter(Boolean)" :key="line">{{ line }}</p>
        </details>
        <details v-if="item.refs.length">
          <summary>查看原话</summary>
          <Sources :refs="item.refs" @open="emit('jump', $event)" />
        </details>
      </div>
      <div v-if="matches.length" class="row match-controls">
        <span>匹配 {{ hit+1 }} / {{ matches.length }}</span>
        <button v-if="matches.length > 1" class="text-link push" @click="locate(-1)">上一处</button>
        <button v-if="matches.length > 1" class="text-link" @click="locate(1)">下一处</button>
      </div>
      <div v-for="turn in turns" :key="turn.id" class="pair">
        <div class="spoken">
          <small>{{ turn.useAnswer ? '我当时的回答' : '我' }} · {{ moment(turn.ts) }}</small>
          <p><Highlighted :text="turn.text" :term="term" /></p>
        </div>
        <div class="friend">
          <div class="row spread">
            <b>知己</b>
            <button v-if="!paused" class="text-link remove-turn" :disabled="busy || working"
              title="删除这一轮问答" @click="emit('remove', [turn.id])">删除本轮</button>
          </div>
          <p><Highlighted :text="turn.reply" :term="term" /></p>
          <details v-if="turn.citations.length">
            <summary>对照原话 · {{ turn.citations.length }}</summary>
            <Sources :refs="turn.citations" @open="emit('jump', $event)" />
          </details>
        </div>
      </div>
      <div v-if="saved" class="spoken">
        <small>我保存的回答</small>
        <p>{{ saved }}</p>
      </div>
      <button
        v-if="!paused && saved && !working && !draft.trim()"
        class="text-link ask"
        :disabled="busy"
        @click="emit('send', saved, true)"
      >
        听听知己怎么想 <MessagesSquare :size="15" />
      </button>
      <div v-if="working" aria-live="polite">
        <div class="spoken" v-if="pending && pending !== saved">
          <small>我</small>
          <p>{{ pending }}</p>
        </div>
        <p class="row muted" role="status">
          <span class="ripples" aria-hidden="true"><i /><i /><i /></span>知己在想，回复会留在这里。
        </p>
      </div>
      <p v-else-if="error" class="notice" role="alert">{{ error }}</p>
    </div>
    <div v-if="!paused" class="talk-editor">
      <div class="writer-line ink-field" :class="{ 'glow-frame': working }">
        <textarea
          ref="entry"
          rows="2"
          v-model="editor"
          :disabled="working"
          aria-label="跟知己说"
          maxlength="4000"
          enterkeyhint="send"
          @zhiji-send="send()"
          @keydown.enter="onEnter"
          :placeholder="working ? '' : turns.length ? '接着说…' : '你怎么想？'"
        ></textarea>
        <button
          class="send solid"
          :disabled="busy || working || !draft.trim()"
          aria-label="发送给知己"
          title="回车发送，Shift + 回车换行"
          @click="send"
        >
          <ArrowUp :size="20" />
        </button>
      </div>
      <div class="editor-foot row spread">
        <small>发送后可在「成长 → 聊过」查看。{{ history ? '' : '不调取历史原文。' }}</small>
        <button
          v-if="handoff"
          :disabled="!draft.trim() || working"
          class="text-link"
          @click="emit('handover', draft.trim())"
          title="仅把输入框里的文字交给 Codex，确认后发送"
        >
          交给 Codex <ArrowUpRight :size="15" />
        </button>
      </div>
    </div>
    <slot />
  </Dialog>
</template>
<style>
.match-controls { position:sticky; top:0; padding:9px 5px; background:var(--surface); font-size:13px; z-index:2; border-bottom:1px solid var(--rule); }
.talk-feed mark { background:var(--honey); color:var(--gold); }
.talk-dialog .open-brief { margin-left: auto; font-size: 13px; min-height: 36px; }
.talk-dialog .open-brief ~ button:last-child { margin-left: 0; }
.talk-dialog .remove-turn { color: var(--muted); font-size: 12px; padding: 6px 0 6px 10px; }
.talk-dialog .remove-turn:hover { color: var(--ink); }
@media(max-width: 400px) {
  .talk-dialog .modal-head { padding-inline: 10px; gap: 3px; }
  .talk-dialog .open-brief svg { display: none; }
}
.editor-foot {
  flex-wrap: wrap;
  gap: 5px;
}
.editor-foot button {
  font-size: 13px;
  padding: 4px 0;
}
.editor-foot button:disabled {
  opacity: 0.55;
}
.talk-dialog {
  width: min(630px, 94vw);
}
.talk-dialog .inside {
  height: min(770px, 88dvh);
}
.talk-dialog .dialog-body {
  padding-bottom: 0;
  display: flex;
  flex-direction: column;
  flex: 1;
}
.talk-feed {
  flex: 1;
}
.talk-feed .opening {
  background: var(--soft);
  padding: 16px 19px;
  border-radius: 15px;
  margin: 0 0 20px;
}
.opening > .row {
  font-size: 13px;
  color: var(--teal);
}
.opening h2 {
  font-size: 19px;
  font-family: var(--title);
  margin: 9px 0;
}
.talk-feed details {
  margin-top: 8px;
}
.talk-feed summary {
  font-size: 13px;
  line-height: 2;
}
.talk-feed small,
.talk-editor small {
  color: var(--muted);
  font-size: 12px;
}
.talk-feed p {
  white-space: pre-wrap;
  line-height: 1.85;
}
.talk-feed details p {
  font-size: 14px;
  color: var(--fade);
  margin-top: 6px;
}
.spoken {
  background: var(--tint);
  color: var(--ink);
  width: fit-content;
  max-width: 90%;
  margin: 18px 0 10px auto;
  border-radius: 15px 15px 3px 15px;
  padding: 12px 16px;
}
.spoken small,
.friend b {
  display: block;
  color: var(--teal);
  margin-bottom: 4px;
}
.friend {
  margin: 18px 0 26px;
  padding: 0 4px;
}
.friend b {
  font-size: 14px;
}
.ask {
  margin-left: auto;
  min-height: 36px;
}
.talk-editor {
  position: sticky;
  bottom: 0;
  flex-shrink: 0;
  background: var(--surface);
  padding: 13px 0 17px;
  z-index: 1;
}
.talk-editor .writer-line {
  position: relative;
}
.talk-editor textarea {
  margin: 0 0 6px;
  min-height: 74px;
  padding: 12px 52px 12px 14px;
  max-height: 29dvh;
}
.talk-editor .send {
  position: absolute;
  right: 12px;
  bottom: 13px;
  width: 34px;
  height: 34px;
  min-height: 0;
  padding: 0;
  border-radius: 50%;
}
@media (max-width: 760px) {
  dialog.talk-dialog {
    width: 100vw;
  }
  .talk-dialog .inside {
    height: 93dvh;
  }
  .talk-editor {
    padding-bottom: calc(10px + env(safe-area-inset-bottom));
  }
  .talk-feed .opening {
    padding: 13px 15px;
  }
  .talk-editor small {
    font-size: 11px;
  }
}
</style>
