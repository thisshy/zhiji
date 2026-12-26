<script setup lang="ts">
import { computed, nextTick, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { ChevronUp, ChevronDown, Copy, LocateFixed, Search, LoaderCircle, X } from 'lucide-vue-next'
import { api, moment, num, type Conversation, type Ref as Source, type Thread } from './model'
import Dialog from './Dialog.vue'
import Highlighted from './Highlighted.vue'

const props = defineProps<{ target: Thread | Source; term: string; back: boolean }>()
const emit = defineEmits<{ close: []; fail: [err: unknown]; notify: [value: string] }>()
const data = ref<Conversation>()
const root = ref<HTMLElement>()
const searchInput = ref<HTMLInputElement>()
const loading = ref(false)
const finding = ref(false)
const searching = ref(false)
const query = ref(props.term)
const matches = ref<string[]>([])
const position = ref(-1)
const initial = 'mid' in props.target ? props.target.mid : ''
const focus = ref(initial)
const tid = 'tid' in props.target ? props.target.tid : props.target.id
const highlight = computed(() => (finding.value ? query.value.trim() : props.term))
let request: AbortController | undefined

function locate() {
  const node = root.value?.querySelector<HTMLElement>('.message.focus')
  const chosen = node?.querySelector('mark')
  const long = (node?.clientHeight ?? 0) > (root.value?.closest('.dialog-body')?.clientHeight ?? 500) * 0.62
  const target = long && chosen ? chosen : node
  const scroller = root.value?.closest('.dialog-body')
  const head = root.value?.querySelector('.reader-heading')
  if (!target || !scroller || !head) return
  const box = target.getBoundingClientRect()
  const top = head.getBoundingClientRect().bottom
  const room = scroller.getBoundingClientRect().bottom - top
  const gap = long && !chosen ? 14 : Math.max(14, (room - box.height) * 0.45)
  scroller.scrollTop += box.top - top - gap
}
function nearest() {
  const id = matches.value.indexOf(focus.value)
  if (id !== -1) position.value = id
}
async function read(mid: string, side?: 'before' | 'after') {
  const old = data.value
  if (side && (!old || loading.value)) return
  if (!side && mid && old?.messages.some((m) => m.id === mid) && !loading.value) {
    focus.value = mid
    nearest()
    await nextTick()
    locate()
    return
  }
  request?.abort()
  const req = (request = new AbortController())
  loading.value = true
  const params = new URLSearchParams({ tid, mid })
  if (side && old) params.set(side, String(side === 'before' ? old.begin : old.end))
  try {
    const page = await api<Conversation>('messages?' + params, undefined, req.signal)
    if (req.signal.aborted) return
    if (side && old) {
      const body = root.value?.closest('.dialog-body')
      const anchor = root.value?.querySelector('.message')
      const prev = anchor?.getBoundingClientRect().top || 0
      if (side === 'before') {
        old.begin = page.begin
        old.messages.unshift(...page.messages)
      } else {
        old.end = page.end
        old.messages.push(...page.messages)
      }
      await nextTick()
      if (side === 'before' && body && anchor) body.scrollTop += anchor.getBoundingClientRect().top - prev
    } else {
      data.value = page
      focus.value = page.messages.some((m) => m.id === mid) ? mid : ''
      nearest()
      await nextTick()
      if (focus.value) locate()
      else root.value?.querySelector<HTMLElement>('.message:last-of-type')?.scrollIntoView({ block: 'end' })
    }
  } catch (e) {
    if (!req.signal.aborted) emit('fail', e)
  } finally {
    if (!req.signal.aborted) loading.value = false
  }
}
function step(delta: number) {
  const n = matches.value.length
  if (!n) return
  position.value = (position.value + n + delta) % n
  read(matches.value[position.value])
}
async function toggleFind() {
  finding.value = !finding.value
  await nextTick()
  if (finding.value) {
    searchInput.value?.focus()
    searchInput.value?.select()
  }
}
function keyboard(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'f') {
    e.preventDefault()
    if (finding.value) searchInput.value?.select()
    else toggleFind()
  } else if (e.key === 'Escape' && finding.value && !e.isComposing) {
    e.preventDefault()
    toggleFind()
  }
}
watch([finding, query], ([visible, v], _, onCleanup) => {
  matches.value = []
  position.value = -1
  const q = v.trim()
  searching.value = visible && !!q
  if (!searching.value) return
  const req = new AbortController()
  const timer = window.setTimeout(async () => {
    try {
      const ids = await api<string[]>(
        'messages/find?' + new URLSearchParams({ tid, q }),
        undefined,
        req.signal,
      )
      if (req.signal.aborted) return
      matches.value = ids
      if (ids.length) {
        nearest()
        if (position.value === -1) step(1)
        else locate()
      }
    } catch (e) {
      if (!req.signal.aborted) emit('fail', e)
    } finally {
      if (!req.signal.aborted) searching.value = false
    }
  }, 200)
  onCleanup(() => {
    window.clearTimeout(timer)
    req.abort()
  })
})
async function copy(text: string, el: HTMLElement) {
  try {
    if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(text)
    else {
      const range = document.createRange()
      range.selectNodeContents(el.closest('.message')!.querySelector('p')!)
      const selection = window.getSelection()
      selection?.removeAllRanges()
      selection?.addRange(range)
      if (!document.execCommand('copy')) throw new Error()
      selection?.removeAllRanges()
    }
    emit('notify', '已复制这条原文')
  } catch {
    emit('notify', '请选中文字后复制')
  }
}
onMounted(() => {
  read(initial)
  document.addEventListener('keydown', keyboard)
})
onBeforeUnmount(() => {
  request?.abort()
  document.removeEventListener('keydown', keyboard)
})
</script>
<template>
  <Dialog wide title="对话原文" class="reader" :back="back" @return="emit('close')" @close="emit('close')">
    <template #tools>
      <div class="row reader-tools">
        <button
          v-if="initial"
          class="icon-btn"
          aria-label="回到打开的位置"
          title="回到打开的位置"
          @click="read(initial)"
        >
          <LocateFixed :size="18" />
        </button>
        <button class="icon-btn" aria-label="在对话中查找" title="在对话中查找  Ctrl F" @click="toggleFind">
          <Search :size="18" />
        </button>
      </div>
    </template>
    <div ref="root">
      <div class="reader-heading">
        <div class="row spread">
          <h3>{{ target.title }}</h3>
          <span class="sub" v-if="data">共 {{ num(data.total) }} 条</span>
        </div>
        <div v-if="finding" class="row local-find">
          <label class="search"
            ><Search :size="16" /><input
              ref="searchInput"
              v-model="query"
              aria-label="查找对话原文"
              maxlength="150"
              placeholder="在这段对话中查找"
              @keydown.enter.prevent="!$event.isComposing && step($event.shiftKey ? -1 : 1)"
            />
            <span class="sub" v-if="query.trim()" aria-live="polite">{{
              searching ? '…' : matches.length ? position + 1 + ' / ' + matches.length : '无匹配'
            }}</span>
          </label>
          <button class="icon-btn" :disabled="!matches.length" aria-label="上一条匹配" @click="step(-1)">
            <ChevronUp :size="18" />
          </button>
          <button class="icon-btn" :disabled="!matches.length" aria-label="下一条匹配" @click="step(1)">
            <ChevronDown :size="18" />
          </button>
          <button class="icon-btn" aria-label="收起查找" @click="toggleFind"><X :size="17" /></button>
        </div>
      </div>
      <p v-if="!data" class="row center muted"><LoaderCircle class="spin" :size="17" /> 正在定位</p>
      <template v-else>
        <button
          v-if="data.begin > 0"
          @click="read('', 'before')"
          class="text-link page-more"
          :disabled="loading"
        >
          <ChevronUp :size="15" /> 查看更早的消息
        </button>
        <article
          v-for="m in data.messages"
          :key="m.id"
          class="message"
          :class="{ focus: m.id === focus, author: m.role === 'user' }"
        >
          <div class="row">
            <b>{{ m.role === 'user' ? '我' : 'Codex' }}</b><span class="sub">{{ moment(m.ts, true) }}</span>
            <span v-if="m.id === focus" class="tag">{{
              (finding && matches.includes(m.id)) || (!finding && term) ? '匹配' : '定位'
            }}</span>
            <button
              class="icon-btn push"
              aria-label="复制这条消息"
              title="复制原文"
              @click="copy(m.text, $event.currentTarget as HTMLElement)"
            >
              <Copy :size="15" />
            </button>
          </div>
          <p>
            <span v-for="(pair, n) in m.quotes" :key="n" class="source-quote">当时选中 · {{ pair[0] }}<br />我的回应 · {{ pair[1] }}</span>
            <Highlighted v-if="highlight" :text="m.text" :term="highlight" /><template v-else>{{
              m.text
            }}</template>
          </p>
        </article>
        <button
          v-if="data.end < data.total"
          @click="read('', 'after')"
          class="text-link page-more"
          :disabled="loading"
        >
          查看后续消息 <ChevronDown :size="15" />
        </button>
      </template>
      <slot />
    </div>
  </Dialog>
</template>
<style scoped>
.reader-tools {
  margin-left: auto;
  gap: 2px;
}
.reader-tools + .icon-btn {
  margin-left: 0;
}
.reader-heading {
  position: sticky;
  top: calc(-1 * var(--dialog-top));
  padding: 14px 0;
  background: var(--surface);
  z-index: 1;
  border-bottom: 1px solid var(--rule);
  margin: calc(-1 * var(--dialog-top)) 0 13px;
}
.reader-heading h3 {
  font-size: 17px;
  line-height: 1.5;
  overflow-wrap: anywhere;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.reader-heading .sub {
  flex-shrink: 0;
}
.local-find {
  gap: 3px;
  margin-top: 10px;
}
.local-find .search {
  min-width: 0;
  flex: 1;
  padding: 0 9px;
}
.local-find .icon-btn {
  width: 32px;
}
.local-find input {
  min-width: 0;
}
.page-more {
  margin: 10px auto;
  min-height: 35px;
}
.message {
  scroll-margin: 138px 0 16px;
  overflow-anchor: none;
}
.message .row {
  gap: 8px;
}
.message .icon-btn {
  width: 27px;
  height: 27px;
}
.message p {
  overflow-wrap: anywhere;
  user-select: text;
}
.message .sub,
.message .tag {
  font-size: 12px;
}
.message .tag {
  padding: 2px 9px;
}
.message.author b {
  color: var(--teal);
}
@media (max-width: 480px) {
  .reader-heading h3 {
    font-size: 15px;
  }
  .message .row {
    gap: 5px;
  }
  .message .sub {
    font-size: 11px;
  }
  .message .tag {
    padding: 2px 6px;
  }
  .local-find .search svg {
    display: none;
  }
}
</style>

<style scoped>
.source-quote { display:block; padding:8px 12px; border-left:2px solid var(--teal); font-size:13px; color:var(--muted); margin-bottom:9px; }
</style>
