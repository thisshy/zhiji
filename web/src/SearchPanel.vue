<script setup lang="ts">
import { ref, computed, watch, onMounted, nextTick } from 'vue'
import {
  Search,
  X,
  MessageSquareText,
  ChevronRight,
  Bookmark,
  CalendarDays,
  Library,
  ArrowUpRight,
  LoaderCircle,
  NotebookPen,
  History,
} from 'lucide-vue-next'
import Dialog from './Dialog.vue'
import Trail from './Trail.vue'
import Highlighted from './Highlighted.vue'
import { api, moment, label, preview, type Hit, type View, type Thread } from './model'
type RecordType = 'insight' | 'memory' | 'report' | 'question' | 'talk'
interface RecordMatch {
  id: string
  type: RecordType
  title: string
  caption: string
  text: string
}
const props = defineProps<{ state: View; initial: string }>()
const emit = defineEmits<{
  close: []
  fail: [error: unknown]
  jump: [target: Thread | Hit, term: string]
  detail: [type: RecordType, id: string, term: string]
  destination: [to: 'calendar' | 'saved' | 'history']
}>()
const options = { all: '全部', user: '我说的', assistant: 'Codex 回复', journal: '知己记录', trail: '时间线' }
const scope = ref<keyof typeof options>('all')
const typed = ref(props.initial)
const term = computed(() => typed.value.trim())
const exact = ref(false)
const loading = ref(false)
const offline = ref(false)
const results = ref<Hit[]>([])
const recent = ref<Thread[]>([])
const input = ref<HTMLInputElement>()
const list = ref<HTMLElement>()
const cursor = ref(-1)
const notes = computed(() => {
  const q = term.value.toLowerCase()
  if (!q || !['all', 'journal'].includes(scope.value)) return []
  const all: RecordMatch[] = []
  function collect(
    type: RecordType,
    id: string,
    title: string,
    caption: string,
    parts: (string | undefined)[],
  ) {
    const text = parts.find((t) => t?.toLowerCase().includes(q))
    if (!text && !title.toLowerCase().includes(q)) return
    const sample = text || parts[0] || ''
    const pos = Math.max(0, sample.toLowerCase().indexOf(q) - 32)
    all.push({ type, id, title, caption, text: (pos ? '…' : '') + sample.slice(pos, pos + 160) })
  }
  const s = props.state
  for (const i of [...s.insights, ...s.questions]) {
    const messages = i.talk.flatMap((t) => [t.text, t.reply])
    if (messages.some((text) => text.toLowerCase().includes(q)))
      collect(
        'talk',
        i.id,
        'title' in i ? i.title : i.prompt,
        '和知己聊过 · ' + moment(i.talk.at(-1)?.ts, true),
        messages,
      )
  }
  for (const i of s.insights)
    collect('insight', i.id, i.title, '洞察 · ' + label(i.date, true), [
      i.lead,
      i.action,
      i.reason,
      i.feedback.note,
    ])
  for (const i of s.memories)
    collect('memory', i.id, i.title, '记忆 · ' + label(i.date, true), [i.feedback.note || i.lead])
  for (const i of s.questions)
    collect('question', i.id, i.prompt, '提问与回答 · ' + label(i.date, true), [i.answer?.text, i.hint])
  for (const i of s.reports)
    collect('report', i.id, i.title, '回顾 · ' + label(i.period, true), [
      i.lead,
      ...i.sections.flatMap((s) => [s.title, s.lead]),
    ])
  return scope.value === 'all' ? all.slice(0, 3) : all
})
watch(
  [term, scope, () => props.state.paused || exact.value, () => props.state.libraryRev],
  ([q, kind, isExact], _, onCleanup) => {
    cursor.value = -1
    results.value = []
    offline.value = false
    if (list.value) list.value.scrollTop = 0
    const req = new AbortController()
    const delay = window.setTimeout(async () => {
      if (!q || kind === 'journal' || kind === 'trail') return
      try {
        const params = new URLSearchParams({ q, mode: isExact ? 'exact' : 'smart' })
        if (kind !== 'all') params.set('role', kind)
        const hits = await api<Hit[]>('search?' + params, undefined, req.signal)
        if (!req.signal.aborted) results.value = hits
      } catch (e) {
        if (!req.signal.aborted) {
          offline.value = true
          emit('fail', e)
        }
      } finally {
        if (!req.signal.aborted) loading.value = false
      }
    }, 210)
    loading.value = !!q && kind !== 'journal' && kind !== 'trail'
    onCleanup(() => {
      window.clearTimeout(delay)
      req.abort()
    })
  },
  { immediate: true },
)
watch(
  () => props.state.libraryRev,
  async (_, __, onCleanup) => {
    recent.value = []
    const req = new AbortController()
    onCleanup(() => req.abort())
    try {
      const threads = await api<Thread[]>('library', undefined, req.signal)
      if (!req.signal.aborted) recent.value = threads.filter((t) => t.owner === 'mine').slice(0, 6)
    } catch (e) {
      if (!req.signal.aborted) emit('fail', e)
    }
  },
  { immediate: true },
)
function navigate(e: KeyboardEvent) {
  if (e.isComposing || !list.value || !['ArrowUp', 'ArrowDown', 'Enter'].includes(e.key)) return
  const items = list.value.querySelectorAll<HTMLButtonElement>('[data-result]')
  if (!items.length) return
  e.preventDefault()
  if (e.key === 'Enter') {
    items[Math.max(0, cursor.value)]?.click()
    return
  }
  cursor.value =
    e.key === 'ArrowDown'
      ? (cursor.value + 1) % items.length
      : cursor.value <= 0
        ? items.length - 1
        : cursor.value - 1
  for (let i = 0; i < items.length; i++) items[i].classList.toggle('cursor', i === cursor.value)
  items[cursor.value].scrollIntoView({ block: 'nearest' })
}
function resetResults() {
  cursor.value = -1
  if (list.value) list.value.scrollTop = 0
}
function reset() {
  typed.value = ''
  input.value?.focus()
}
onMounted(async () => {
  await nextTick()
  input.value?.focus()
})
</script>
<template>
  <Dialog wide title="搜索" class="omnibox" @close="emit('close')">
    <template #tools
      ><button
        v-if="term && scope !== 'journal' && scope !== 'trail'"
        class="exact push"
        :title="state.paused ? '暂停期间仅精确匹配' : '切换精确匹配和智能匹配'"
        :disabled="state.paused"
        :aria-pressed="state.paused || exact"
        @click="exact = !exact"
      >
        {{ state.paused || exact ? '精确匹配' : '智能匹配' }}
      </button></template
    >
    <div class="finder">
      <label class="search main-search">
        <Search :size="21" />
        <input
          ref="input"
          v-model="typed"
          autofocus
          aria-label="搜索全部记录"
          autocomplete="off"
          maxlength="150"
          placeholder="搜一句原话、一个想法，或一份回顾"
          @keydown="navigate"
        />
        <button v-if="typed" class="icon-btn" aria-label="清空搜索" @click.prevent="reset">
          <X :size="16" />
        </button>
      </label>
      <div v-if="term" class="row spread find-options">
        <div class="tabs" v-liquid>
          <button
            v-for="(name, id) in options"
            :key="id"
            :aria-pressed="scope === id"
            :class="{ active: scope === id }"
            @click="scope = id"
          >
            {{ name }}
          </button>
        </div>
      </div>
    </div>
    <div ref="list" class="found">
      <template v-if="!term">
        <div class="jump-links">
          <button @click="emit('destination', 'calendar')"><CalendarDays />按日期找</button>
          <button @click="emit('destination', 'saved')"><Bookmark />已收藏</button>
          <button @click="emit('destination', 'history')"><Library />对话归属</button>
        </div>
        <div class="group row"><History :size="14" /> 最近的对话</div>
        <button
          v-for="item in recent"
          :key="item.id"
          data-result
          class="recent row"
          @click="emit('jump', item, '')"
        >
          <span>{{ preview(item.title) }}</span><small class="sub push">{{
            moment(item.updated).split(' ')[0]
          }}</small
          ><ChevronRight :size="15" />
        </button>
        <p class="muted" v-if="!recent.length">收录本人对话后，可以在这里查找原话。</p>
      </template>
      <Trail
        v-else-if="scope === 'trail'"
        :term="term"
        :revision="state.libraryRev"
        @fail="emit('fail', $event)"
        @jump="(item, keyword) => emit('jump', item, keyword)"
        @reset="resetResults"
      />
      <template v-else>
        <template v-if="notes.length">
          <div class="group row"><NotebookPen :size="15" />知己记录</div>
          <button
            v-for="m in notes"
            :key="m.type + m.id"
            data-result
            class="result"
            @click="emit('detail', m.type, m.id, term)"
          >
            <small>{{ m.caption }}</small>
            <div class="row">
              <strong><Highlighted :text="preview(m.title)" :term="term" /></strong
              ><ArrowUpRight class="push" :size="16" />
            </div>
            <p v-if="m.text" class="clamp"><Highlighted :text="preview(m.text)" :term="term" /></p>
          </button>
        </template>
        <div v-if="loading" class="group row" role="status">
          <LoaderCircle class="spin" :size="15" /> 正在搜索本机对话
        </div>
        <div v-else-if="results.length" class="group row">
          <MessageSquareText :size="15" /> 对话原文 · {{ results.length }} 个对话
        </div>
        <button
          v-for="m in results"
          :key="m.mid"
          class="result"
          data-result
          @click="emit('jump', m, m.match === 'text' ? term : '')"
        >
          <small
            >{{ m.role === 'user' ? '我' : 'Codex' }} · {{ moment(m.ts, true)
            }}<span v-if="m.match !== 'text'">
              · {{ m.match === 'title' ? '标题匹配' : '相关内容' }}</span
            ></small
          >
          <div class="row">
            <strong><Highlighted :text="preview(m.title)" :term="term" /></strong
            ><ArrowUpRight class="push" :size="16" />
          </div>
          <p class="clamp"><Highlighted :text="preview(m.text)" :term="term" /></p>
        </button>
        <p v-if="!loading && !offline && !results.length && !notes.length" class="empty">
          没有找到匹配的记录。试试换个关键词，或按日期查找。
        </p>
        <p v-if="offline" class="muted">暂时无法搜索对话，请确认电脑在线。</p>
      </template>
    </div>
    <footer class="row spread finder-footer">
      <span>{{
        scope === 'trail' && term ? '按时间查看包含关键词的本人原话' : '仅搜索你的对话和知己记录'
      }}</span><span class="shortcuts">↑ ↓ 选择　Enter 打开　Esc 关闭</span>
    </footer>
    <slot />
  </Dialog>
</template>
<style>
.omnibox .dialog-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  overflow: hidden;
  padding: 0;
  min-height: 0;
}
.omnibox .inside {
  height: min(695px, 86dvh);
}
.omnibox .modal-head {
  border: 0;
  height: 55px;
}
.omnibox .modal-head strong {
  font-size: 16px;
}
.finder,
.finder-footer {
  flex-shrink: 0;
  padding: 0 var(--dialog-x);
}
.main-search {
  padding: 2px 13px;
  background: var(--field);
}
.main-search.search input {
  font-size: 16px;
  min-width: 0;
}
.main-search .icon-btn {
  width: 28px;
  height: 28px;
}
.find-options {
  padding-top: 12px;
  gap: 6px;
}
.find-options .tabs {
  margin: 0;
  gap: 4px;
}
.find-options .tabs button,
.exact {
  font-size: 13px;
  padding: 6px 13px;
}
.exact {
  white-space: nowrap;
  color: var(--teal);
  padding: 5px 3px;
  border-bottom: 1px dashed var(--tint-deep);
}
.omnibox .modal-head .exact + button:last-child {
  margin-left: 6px;
}
.exact[aria-pressed='true'] {
  font-weight: 600;
  border-bottom-style: solid;
}
.found {
  padding: 8px var(--dialog-x) 20px;
  overflow: auto;
  flex: 1;
  overscroll-behavior: contain;
  scrollbar-width: thin;
}
.group {
  margin: 14px 0 7px;
  font-size: 13px;
  color: var(--muted);
  gap: 7px;
  font-weight: 500;
}
.jump-links {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin: 12px 0 20px;
}
.jump-links button {
  background: var(--soft);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: var(--teal);
  padding: 14px 0;
  font-size: 14px;
  border-radius: 12px;
}
.jump-links svg {
  width: 17px;
  height: 17px;
}
.recent,
.result {
  display: block;
  text-align: left;
  width: calc(100% + 20px);
  margin: 0 -10px;
  border-radius: 10px;
  padding: 12px 10px;
}
.recent.row {
  display: flex;
  padding: 14px 10px;
}
.recent span,
.result strong {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.recent small {
  white-space: nowrap;
}
.recent svg,
.result svg,
.result small {
  color: var(--muted);
}
.result strong {
  font-size: 16px;
  font-weight: 550;
}
.result p {
  font-size: 14px;
  margin-top: 5px;
  line-height: 1.65;
  color: var(--fade);
  white-space: normal;
}
.result small {
  font-size: 12px;
  display: block;
  margin-bottom: 5px;
}
.recent:hover,
.result:hover,
.jump-links button:hover,
.found .cursor {
  background: var(--tint);
}
.finder-footer {
  border-top: 1px solid var(--rule);
  padding-block: 12px;
  font-size: 12px;
  color: var(--muted);
}
@media (max-width: 760px) {
  .omnibox .inside {
    height: min(740px, 94dvh);
  }
  .omnibox .modal-head {
    height: 50px;
  }
  .find-options .tabs {
    gap: 0;
    padding-inline: 0;
    margin-left: 0;
  }
  .find-options {
    flex-wrap: wrap;
    gap: 5px;
  }
  .find-options .tabs button,
  .exact {
    font-size: 12px;
    padding: 6px 7px;
  }
  .exact {
    padding: 3px 0;
  }
  .jump-links {
    gap: 6px;
  }
  .jump-links button {
    font-size: 13px;
    gap: 4px;
  }
  .finder-footer {
    padding-bottom: calc(14px + env(safe-area-inset-bottom));
  }
  .finder-footer .shortcuts {
    display: none;
  }
  .main-search.search input {
    font-size: 15px;
  }
}
@media (max-width: 370px) {
  .find-options {
    flex-wrap: wrap;
  }
  .jump-links svg {
    display: none;
  }
}
</style>
