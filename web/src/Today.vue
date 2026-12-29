<script setup lang="ts">
import { useDeck } from './deck'
import { ref, computed, watch, nextTick } from 'vue'
import {
  ArrowRight,
  CalendarDays,
  Bookmark,
  BookOpen,
  ChevronDown,
  Mail,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Feather,
  Lightbulb,
  MessagesSquare,
  MessageCircleDashed,
  Moon,
  NotebookText,
  PencilLine,
  Sparkles,
  Sunrise,
  Sun,
  Sunset,
  BookMarked,
  History,
} from 'lucide-vue-next'
import { label, frequency, type View, type Item, type Question, type Insight, type Ref as Source } from './model'
import { answerText, discard, editAnswer, hasDraft } from './drafts'
import Landscape from './Landscape.vue'
import HomeStory from './HomeStory.vue'
import TimeLandscape from './TimeLandscape.vue'
import { homeCards, timeOfDay, titleParts, type HomeCard } from './home'
import { reading } from './research'
import { level } from './motion'
import Mailbox from './Mailbox.vue'

const props = defineProps<{ state: View; date: string; busy: boolean; analyzing: boolean; now: Date }>()
const emit = defineEmits<{
  jump: [ref: Source]
  replay: []
  date: [value: string]
  calendar: []
  all: []
  memory: []
  letter: [id: string]
  sources: []
  analyze: []
  question: [q: Question]
  open: [item: Item]
  star: [i: Insight, event: MouseEvent]
  temporary: []
  talk: [id: string]
  respond: [q: Question, skip: boolean, discuss?: boolean]
}>()
const dayIndex = computed(() => props.state.days.findIndex((d) => d.date === props.date))
const day = computed(() => props.state.days[dayIndex.value])
const articles = computed(() => props.state.insights.filter((i) => day.value?.keys.includes(i.id)))
const active = ref(0)
const current = computed(() => props.date === props.state.today)
const desktop = computed(() => current.value && !props.state.mobile)
const hour = computed(() => props.now.getHours())
const scene = computed(() => timeOfDay(hour.value))
const question = computed(() => props.state.questions.find((i) => day.value?.keys.includes(i.id)))
const cards = computed<HomeCard[]>(() => desktop.value
  ? homeCards(props.state, articles.value, question.value, reading.value, props.now.getTime() / 1000)
  : articles.value.map(item => ({ kind: 'insight', item })))
const story = computed(() => cards.value[active.value] || cards.value[0])
const hero = computed(() => story.value?.kind === 'insight' ? story.value.item : undefined)
const expanded = ref(false)
const daily = ref<HTMLElement>()
async function showQuestion() {
  expanded.value = true
  await nextTick()
  daily.value?.scrollIntoView({ behavior: level.value === 'full' ? 'smooth' : 'instant', block: 'nearest' })
  daily.value?.querySelector('textarea')?.focus({ preventScroll: true })
}
const phrases = computed(() => titleParts(hero.value?.title || ''))
const recentTalk = computed(
  () =>
    [...props.state.insights, ...props.state.questions]
      .filter((x) => x.talk.length && x.date <= props.date)
      .sort((a, b) => b.talk.at(-1)!.ts - a.talk.at(-1)!.ts)[0],
)
const unread = computed(() => props.state.letters.filter(v => !v.read).slice(0,1))
const quietSide = computed(() => !question.value && !recentTalk.value)
const pending = computed(() => props.state.memories.filter((i) => !i.feedback.vote))
const dateText = computed(() => label(props.date || props.state.today, true))
const weekday = computed(
  () => '星期' + '日一二三四五六'[new Date((props.date || props.state.today) + 'T12:00').getDay()],
)
const greeting = computed(() => {
  const h = hour.value
  return h < 5 ? '夜深了' : h < 11 ? '早上好' : h < 14 ? '中午好' : h < 18 ? '下午好' : '晚上好'
})
const sky = computed(() =>
  ({ dawn: Sunrise, day: Sun, dusk: Sunset, night: Moon })[scene.value],
)
const editing = ref(false),
  hint = ref(false)
const draft = computed({
  get: () => (question.value ? answerText(question.value) : ''),
  set: (v) => {
    if (question.value) editAnswer(question.value, v)
  },
})
const unsent = computed(() => question.value && hasDraft(question.value))
function cancelOrSkip() {
  const q = question.value
  if (!q) return
  if (unsent.value || q.answer) {
    discard(q)
    editing.value = false
    return
  }
  emit('respond', q, true)
}
watch(
  () => [props.date, day.value?.ts].join('/'),
  () => (active.value = 0),
)
watch(
  () => [question.value?.id, question.value?.answer?.ts].join('/'),
  () => {
    editing.value = false
    hint.value = false
    expanded.value = false
  },
)
watch(cards, (next, old) => {
  if (!active.value) return
  const id = old[active.value]?.item.id
  active.value = Math.max(0, next.findIndex(c => c.item.id === id))
})
const { card, rotate, swipe } = useDeck(
  computed(() => cards.value.length),
  active,
)
</script>
<template>
  <div class="page home" :class="{ 'desktop-today': desktop }" :data-scene="desktop ? scene : undefined">
    <div class="page-head">
      <div class="salute">
        <h1 class="greet">
          {{ current ? greeting + '，' + state.prefs.name : '回看那一天' }}
          <button v-if="desktop && level === 'full'" class="replay-sky" aria-label="重播开场" title="重播开场"
            @click="emit('replay')"><component :is="sky" aria-hidden="true" :size="26" :stroke-width="1.65" /></button>
          <component v-else :is="current ? sky : History" aria-hidden="true" :size="26" :stroke-width="1.65" />
        </h1>
        <p>{{ dateText }}<span class="sep">·</span>{{ weekday }}</p>
      </div>
      <div class="row date-controls">
        <slot v-if="current && !state.paused" name="capture" />
        <button v-if="current && !state.paused" class="border-btn today-temporary" @click="emit('temporary')"
          title="临时聊天，关闭即清空" aria-label="临时聊天">
          <MessageCircleDashed :size="17" /><span>临时聊天</span>
        </button>
        <button v-if="!current" class="text-link" @click="emit('date', state.today)">回到今天</button>
        <div class="row arrows">
          <button
            v-if="state.days.length > 1"
            class="icon-btn"
            title="上一期"
            aria-label="上一次洞察"
            :disabled="!state.days[dayIndex + 1]"
            @click="emit('date', state.days[dayIndex + 1].date)"
          >
            <ChevronLeft />
          </button>
          <button class="plain row" @click="emit('calendar')"><CalendarDays :size="16" />对话日历</button>
          <button
            v-if="state.days.length > 1"
            class="icon-btn"
            title="下一期"
            aria-label="下一次洞察"
            :disabled="dayIndex <= 0"
            @click="emit('date', state.days[dayIndex - 1].date)"
          >
            <ChevronRight />
          </button>
        </div>
      </div>
    </div>
    <div
      v-if="!state.paused && !analyzing && ['error', 'waiting'].includes(state.lastAnalysis.status || '')"
      class="row notice"
      role="status"
    >
      <CircleHelp />{{ state.lastAnalysis.message }}
    </div>
    <Mailbox v-if="current && !desktop && unread.length" home :letters="unread"
      :enabled="state.analysisOptions.letters" @read="emit('letter', $event)" />
    <div class="today-grid" :class="{ focused: desktop || quietSide }">
      <div class="left-col">
        <div class="deck" :class="{ stacked: cards.length > 1, deep: cards.length > 2 }" v-fold="date">
          <article
            class="hero"
            ref="card"
            v-on="swipe"
            :class="{ 'glow-frame': analyzing }"
            :aria-busy="analyzing"
          >
            <TimeLandscape v-if="desktop" :scene="scene" />
            <template v-else>
              <Landscape />
              <div class="sky-light" aria-hidden="true"><i /><i /><i /></div>
            </template>
            <div v-if="hero" class="hero-content" aria-live="polite">
              <div class="row kicker">
                <Sparkles :size="17" />{{ current ? '今天想聊的' : '那天聊到的' }}<span class="slim"></span
                >{{ hero.area }}
              </div>
              <h2>
                <button @click="emit('open', hero)">
                  <span v-for="(part, i) in phrases" :key="i" :class="{ phrase: phrases.length > 1 }">{{
                    part
                  }}</span>
                </button>
              </h2>
              <p>{{ hero.lead }}</p>
              <div class="hero-actions row">
                <button class="solid" @click="emit('open', hero)">读下去 <ArrowRight :size="17" /></button>
                <button v-if="!state.paused || hero.talk.length" class="hero-chat row" @click="emit('talk', hero.id)">
                  <MessagesSquare :size="17" />{{ state.paused ? '查看聊天' : hero.talk.length ? '接着聊' : '聊聊' }}
                </button>
                <button
                  class="bookmark"
                  :disabled="busy || state.paused"
                  :class="{ chosen: hero.feedback.star }"
                  :aria-label="hero.feedback.star ? '取消收藏' : '收藏这条洞察'"
                  :title="hero.feedback.star ? '取消收藏' : '收藏这条洞察'"
                  :aria-pressed="!!hero.feedback.star"
                  @click="emit('star', hero, $event)"
                >
                  <Bookmark :size="18" :fill="hero.feedback.star ? 'currentColor' : 'none'" />
                </button>
              </div>
            </div>
            <HomeStory v-else-if="story && story.kind !== 'insight'" :card="story" :paused="state.paused"
              @talk="emit('talk', $event)" @letter="emit('letter', $event)" @jump="emit('jump', $event)"
              @open="emit('open', $event)" @question="emit('question', $event)" @answer="showQuestion" />
            <div v-else class="hero-content">
              <div class="row kicker">
                <Sparkles :size="17" /> {{ current ? '今天想聊的' : '那天聊到的' }}
              </div>
              <h2>{{ state.paused ? '先歇一会儿' : analyzing ? '正在整理最近的对话' : day ? '这次没有新洞察' : state.prefs.enabled && state.analysisOptions.access.history && state.nextAnalysisDay > state.today ? '今天没有安排分析' : '今天还没分析' }}</h2>
              <p v-if="state.paused">不会收录新对话或生成回顾，已有内容可以照常翻看。</p>
              <p v-else>
                {{
                  day
                    ? '有新进展再聊。'
                    : !state.analysisOptions.access.history
                      ? '开启历史取材后就能生成洞察。'
                      : state.prefs.enabled
                        ? state.nextAnalysisDay > state.today
                          ? '下次分析在 ' + label(state.nextAnalysisDay) + ' ' + state.prefs.time + '。'
                          : frequency(state.analysisOptions.intervalDays) + ' ' + state.prefs.time + ' 自动分析。'
                        : '已暂停自动分析。'
                }}
              </p>
              <div class="hero-actions row">
                <button v-if="!state.paused" class="solid" :disabled="analyzing" @click="emit('analyze')">
                  {{ analyzing ? '正在分析' : state.analysisOptions.access.history ? '生成今日洞察' : '设置历史取材' }} <ArrowRight :size="16" />
                </button>
                <button v-if="state.days.length" class="text-link" @click="emit('all')">往期洞察</button>
              </div>
            </div>
            <div v-if="cards.length > 1" class="hero-index row">
              <button :aria-label="desktop ? '上一张' : '上一条洞察'" @click="rotate(-1)"><ChevronLeft :size="16" /></button>
              <span
                ><b :key="active">{{ active + 1 }}</b
                ><i>/</i>{{ cards.length }}</span
              >
              <button :aria-label="desktop ? '下一张' : '下一条洞察'" @click="rotate(1)"><ChevronRight :size="16" /></button>
            </div>
          </article>
        </div>
        <slot v-if="desktop" name="brief" />
        <div v-if="day || desktop" class="row wrap deck-links">
          <button v-if="desktop && question" class="sources-note daily-toggle" :aria-expanded="expanded"
            @click="expanded ? expanded = false : showQuestion()">
            <Feather :size="16" />{{ expanded ? '收起提问' : unsent ? '继续写回答' : question.answer?.skip ? '已跳过的提问' :
              question.answer ? '今天的回答' : '今日一问' }}<ChevronDown :size="14" />
          </button>
          <button v-if="desktop && unread.length && story?.kind !== 'letter' && state.analysisOptions.letters"
            class="sources-note" @click="emit('letter', unread[0].id)"><Mail :size="16" />新来信</button>
          <button v-if="desktop && !day && story && !state.paused" class="sources-note" :disabled="analyzing" @click="emit('analyze')">
            <Sparkles :size="15" />{{ analyzing ? '正在分析' : state.analysisOptions.access.history ? '生成今日洞察' : '设置历史取材' }}
          </button>
          <button v-if="day" class="sources-note" @click="emit('sources')">
            <NotebookText :size="15" />{{ day.sampleCount }} 条素材
          </button>
          <button v-if="current && state.analysisOptions.access.ownMemory && pending.length" class="sources-note"
            @click="emit('memory')"><BookMarked :size="15" />{{ pending.length }} 条记忆待确认</button>
          <button v-if="desktop ? state.insights.length : articles.length > 1" class="sources-note push" @click="emit('all')">
            全部洞察 <ArrowRight :size="14" />
          </button>
        </div>
      </div>
      <aside v-if="desktop ? expanded && question : !quietSide">
        <article
          ref="daily"
          class="panel daily"
          v-fold="question?.id"
          :class="{ 'glow-frame': state.running.talk && state.talkStatus.id === question?.id }"
        >
          <header class="row">
            <span class="q-icon"><Feather :size="20" /></span>
            <h2>{{ question ? (current ? '今天想问你' : '那天想问你') : '接着上次聊' }}</h2>
            <button
              v-if="question"
              class="icon-btn push"
              title="查看提问依据"
              aria-label="查看提问依据"
              @click="emit('question', question)"
            >
              <BookOpen :size="18" />
            </button>
          </header>
          <template v-if="question">
            <h3>{{ question.prompt }}</h3>
            <template v-if="state.paused">
              <p class="written">{{ question.answer?.text || question.hint }}</p>
              <button v-if="question.talk.length" class="text-link" @click="emit('talk', question.id)">查看聊天</button>
            </template>
            <template v-else-if="!question.answer || editing || unsent">
              <button v-if="question.hint" class="text-link hint" :aria-expanded="hint" @click="hint = !hint">
                <Lightbulb :size="15" />{{ hint ? '收起' : '为什么想问这个' }}
              </button>
              <p v-if="hint" class="muted hint-content">{{ question.hint }}</p>
              <div class="writer ink-field">
                <textarea
                  placeholder="写下你的想法…"
                  aria-label="今日一问的回答"
                  maxlength="4000"
                  v-model="draft"
                  :disabled="busy"
                  @keydown.ctrl.enter.prevent="!$event.isComposing && emit('respond', question, false)"
                  @keydown.meta.enter.prevent="!$event.isComposing && emit('respond', question, false)"
                ></textarea>
                <small v-if="unsent" class="draft-info">本页草稿 · {{ draft.length }} / 4000</small>
              </div>
              <footer class="row spread">
                <button class="plain quiet" :disabled="busy" @click="cancelOrSkip">
                  {{ question.answer ? '取消编辑' : unsent ? '清空草稿' : '暂时跳过' }}
                </button>
                <button
                  class="text-link"
                  title="只保存，不调用模型 · Ctrl + Enter"
                  :disabled="!draft.trim() || busy"
                  @click="emit('respond', question, false)"
                >
                  只保存
                </button>
                <button
                  class="solid"
                  title="保存回答并调用一次 Codex"
                  :disabled="busy || !!state.running.talk || !draft.trim()"
                  @click="emit('respond', question, false, true)"
                >
                  发给知己 <ArrowRight :size="15" />
                </button>
              </footer>
            </template>
            <template v-else>
              <p class="written">
                {{ question.answer.skip ? '先放一放，哪天想聊都行。' : question.answer.text }}
              </p>
              <footer class="row spread">
                <span v-if="question.answer.skip" class="sub">已跳过</span>
                <button v-else class="text-link" @click="emit('talk', question.id)">
                  <MessagesSquare :size="16" />{{ question.talk.length ? '接着聊' : '聊聊这个回答' }}
                </button>
                <button class="text-link" @click="editing = true">
                  <PencilLine :size="15" />{{ question.answer.skip ? '现在回答' : '编辑回答' }}
                </button>
              </footer>
              <button v-if="question.talk.length" class="last-word" @click="emit('talk', question.id)">
                <strong>知己</strong><span class="clamp">{{ question.talk.at(-1)?.reply }}</span>
              </button>
            </template>
          </template>
          <template v-else-if="recentTalk">
            <h3>{{ 'prompt' in recentTalk ? recentTalk.prompt : recentTalk.title }}</h3>
            <p class="muted clamp">{{ recentTalk.talk.at(-1)?.reply }}</p>
            <button class="text-link" @click="emit('talk', recentTalk.id)">
              {{ state.paused ? '查看聊天' : '接着聊' }} <ArrowRight :size="15" />
            </button>
          </template>
        </article>
      </aside>
    </div>
  </div>
</template>

<style src="./desktop-today.css"></style>
<style scoped>
.deck-links { padding: 12px 2px 0; gap: 4px 16px; }
.deck-links .sources-note { min-height: 32px; }
.deck-links .push { margin-left: auto; }
@media(max-width: 760px) {
  .deck-links { order: 1; padding-top: 0; gap: 2px 12px; margin-block: -5px; }
}
@media(min-width: 761px) {
  .today-grid.focused { grid-template-columns: 1fr; }
  .focused .hero { min-height: clamp(375px, 49vh, 510px); }
  .focused .hero-content { padding: clamp(30px, 4vw, 56px); width: min(72%, 730px); }
  .focused .hero h2 { font-size: clamp(26px, 3vw, 38px); }
  .focused .hero p { font-size: 17px; line-height: 2; }
}
.last-word {
  width: 100%;
  margin-top: 18px;
  padding: 16px 0 0;
  border-top: 1px solid var(--rule);
  text-align: left;
  font-size: 14px;
  line-height: 1.8;
  color: var(--fade);
}
.last-word strong {
  color: var(--teal);
}
.last-word span {
  margin-top: 4px;
  -webkit-line-clamp: 4;
  overflow-wrap: anywhere;
}
.daily footer {
  flex-wrap: wrap;
}
@media (max-width: 480px) {
  .hero-chat {
    padding: 0 12px;
    height: 39px;
    gap: 5px;
  }
  .hero-actions .solid {
    gap: 6px;
    padding: 9px 13px;
  }
  .daily footer {
    gap: 7px;
  }
  .daily footer button {
    font-size: 13px;
  }
  .daily footer .solid {
    padding-inline: 11px;
  }
}
@media (max-width: 355px) {
  .hero-chat svg,
  .hero-actions .solid svg,
  .daily footer .solid svg {
    display: none;
  }
}
</style>
