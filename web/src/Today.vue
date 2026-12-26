<script setup lang="ts">
import { useDeck } from './deck'
import { ref, computed, watch } from 'vue'
import {
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  Bookmark,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Feather,
  Lightbulb,
  MessageSquareQuote,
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
import { label, type View, type Item, type Question, type Insight } from './model'
import { answerText, discard, editAnswer, hasDraft } from './drafts'
import { insightIcon, accent } from './insights'
import Landscape from './Landscape.vue'
import Mailbox from './Mailbox.vue'

const props = defineProps<{ state: View; date: string; busy: boolean; analyzing: boolean; hour: number }>()
const emit = defineEmits<{
  date: [value: string]
  calendar: []
  all: []
  memory: []
  letter: [id: string]
  journeys: []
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
const hero = computed(() => articles.value[active.value] || articles.value[0])
const titleParts = computed(() => {
  const t = hero.value?.title || ''
  const cut = t.search(/[，。？！、：]/u) + 1
  return cut >= 4 && t.length - cut >= 4 ? [t.slice(0, cut), t.slice(cut)] : [t]
})
const others = computed(() => articles.value.filter((i) => i !== hero.value))
const question = computed(() => props.state.questions.find((i) => day.value?.keys.includes(i.id)))
const recentTalk = computed(
  () =>
    [...props.state.insights, ...props.state.questions]
      .filter((x) => x.talk.length && x.date <= props.date)
      .sort((a, b) => b.talk.at(-1)!.ts - a.talk.at(-1)!.ts)[0],
)
const unread = computed(() => props.state.letters.filter(v => !v.read).slice(0,1))
const quietSide = computed(() => !question.value && (!props.state.analysisOptions.access.ownMemory || !pending.value.length))
const pending = computed(() => props.state.memories.filter((i) => !i.feedback.vote))
const dateText = computed(() => label(props.date || props.state.today, true))
const weekday = computed(
  () => '星期' + '日一二三四五六'[new Date((props.date || props.state.today) + 'T12:00').getDay()],
)
const current = computed(() => props.date === props.state.today)
const greeting = computed(() => {
  const h = props.hour
  return h < 5 ? '夜深了' : h < 11 ? '早上好' : h < 14 ? '中午好' : h < 18 ? '下午好' : '晚上好'
})
const sky = computed(() =>
  props.hour < 5 || props.hour >= 19 ? Moon : props.hour < 10 ? Sunrise : props.hour >= 17 ? Sunset : Sun,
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
  },
)
const { card, rotate, swipe } = useDeck(
  computed(() => articles.value.length),
  active,
)
</script>
<template>
  <div class="page home">
    <div class="page-head">
      <div class="salute">
        <h1 class="greet">
          {{ current ? greeting + '，' + state.prefs.name : '回看那一天' }}
          <component :is="current ? sky : History" aria-hidden="true" :size="26" :stroke-width="1.65" />
        </h1>
        <p>{{ dateText }}<span class="sep">·</span>{{ weekday }}</p>
      </div>
      <div class="row date-controls">
        <button v-if="current" class="border-btn today-temporary" @click="emit('temporary')"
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
      v-if="!analyzing && ['error', 'waiting'].includes(state.lastAnalysis.status || '')"
      class="row notice"
      role="status"
    >
      <CircleHelp />{{ state.lastAnalysis.message }}
    </div>
    <Mailbox v-if="current && unread.length" home :letters="unread"
      :enabled="state.analysisOptions.letters" @read="emit('letter', $event)" />
    <div class="today-grid" :class="{ focused: quietSide && articles.length === 1 }">
      <div class="left-col">
        <div class="deck" :class="{ stacked: articles.length > 1, deep: articles.length > 2 }" v-fold="date">
          <article
            class="hero"
            ref="card"
            v-on="swipe"
            :class="{ 'glow-frame': analyzing }"
            :aria-busy="analyzing"
          >
            <Landscape />
            <div class="sky-light" aria-hidden="true"><i /><i /><i /></div>
            <div v-if="hero" class="hero-content" aria-live="polite">
              <div class="row kicker">
                <Sparkles :size="17" />{{ current ? '今天想聊的' : '那天聊到的' }}<span class="slim"></span
                >{{ hero.area }}
              </div>
              <h2>
                <button @click="emit('open', hero)">
                  <span v-for="(part, i) in titleParts" :key="i" :class="{ phrase: titleParts.length > 1 }">{{
                    part
                  }}</span>
                </button>
              </h2>
              <p>{{ hero.lead }}</p>
              <div class="hero-actions row">
                <button class="solid" @click="emit('open', hero)">读下去 <ArrowRight :size="17" /></button>
                <button class="hero-chat row" @click="emit('talk', hero.id)">
                  <MessagesSquare :size="17" />{{ hero.talk.length ? '接着聊' : '聊聊' }}
                </button>
                <button
                  class="bookmark"
                  :disabled="busy"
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
            <div v-else class="hero-content">
              <div class="row kicker">
                <Sparkles :size="17" /> {{ current ? '今天想聊的' : '那天聊到的' }}
              </div>
              <h2>{{ analyzing ? '正在整理你的思考' : day ? '给今天留一点空白' : '今天的思考还没开始' }}</h2>
              <p>
                {{
                  day
                    ? '这次没有发现需要单独提醒你的新变化。'
                    : !state.analysisOptions.access.history
                      ? '本人历史取材已关闭，开启后可继续生成洞察。'
                      : state.prefs.enabled
                        ? '每天 ' + state.prefs.time + ' 整理一次。也可以现在看看，最近有什么值得再想一想。'
                        : '自动分析已暂停，你可以随时手动生成。'
                }}
              </p>
              <div class="hero-actions row">
                <button class="solid" :disabled="analyzing" @click="emit('analyze')">
                  {{ analyzing ? '正在分析' : '生成今日洞察' }} <ArrowRight :size="16" />
                </button>
                <button v-if="state.days.length" class="text-link" @click="emit('all')">往期洞察</button>
              </div>
            </div>
            <div v-if="articles.length > 1" class="hero-index row">
              <button aria-label="上一条洞察" @click="rotate(-1)"><ChevronLeft :size="16" /></button>
              <span
                ><b :key="active">{{ active + 1 }}</b
                ><i>/</i>{{ articles.length }}</span
              >
              <button aria-label="下一条洞察" @click="rotate(1)"><ChevronRight :size="16" /></button>
            </div>
          </article>
        </div>
        <section class="more" v-if="others.length">
          <div class="section-title">
            <h2>更多洞察</h2>
            <button class="text-link" @click="emit('all')">查看全部 <ArrowRight :size="15" /></button>
          </div>
          <div class="cards">
            <button class="panel mini" v-for="i in others" :key="i.id" @click="emit('open', i)">
              <div class="row">
                <span class="sign" :class="accent(i)"><component :is="insightIcon(i)" :size="19" /></span>
                <span class="sub">{{ i.area }}<span class="sep">·</span>{{ i.kind }}</span>
                <Bookmark v-if="i.feedback.star" fill="currentColor" class="push" :size="16" />
                <ArrowUpRight v-else class="push" :size="17" />
              </div>
              <h3>{{ i.title }}</h3>
              <p class="clamp">{{ i.lead }}</p>
              <div class="card-evidence"><MessageSquareQuote :size="14" />{{ i.refs.length }} 处依据</div>
            </button>
          </div>
        </section>
        <button v-if="day" class="sources-note" @click="emit('sources')">
          <NotebookText :size="15" />本次取材于 {{ day.totalThreads }} 个对话中的
          {{ day.sampleCount }} 条片段<ChevronRight :size="14" />
        </button>
      </div>
      <aside v-if="!quietSide || articles.length !== 1 || recentTalk">
        <article
          class="panel daily"
          v-fold="question?.id"
          :class="{ 'glow-frame': state.running.talk && state.talkStatus.id === question?.id }"
        >
          <header class="row">
            <span class="q-icon"><Feather :size="20" /></span>
            <h2>{{ question ? (current ? '想听听你的看法' : '那天想问你') : recentTalk ? '接着上次聊' : '后来呢' }}</h2>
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
            <template v-if="!question.answer || editing || unsent">
              <button v-if="question.hint" class="text-link hint" :aria-expanded="hint" @click="hint = !hint">
                <Lightbulb :size="15" />{{ hint ? '收起' : '为什么想问这个' }}
              </button>
              <p v-if="hint" class="muted hint-content">{{ question.hint }}</p>
              <div class="writer ink-field">
                <textarea
                  placeholder="你想怎么说都行…"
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
            <p class="muted">{{ recentTalk.talk.at(-1)?.reply }}</p>
            <button class="text-link" @click="emit('talk', recentTalk.id)">
              接着聊 <ArrowRight :size="15" />
            </button>
          </template>
          <template v-else>
            <p class="muted">想看看以前提过的事情，后来怎么样了吗？</p>
            <button class="text-link" @click="emit('journeys')">看看后来 <ArrowRight :size="16" /></button>
          </template>
        </article>
        <section v-if="state.analysisOptions.access.ownMemory && (!quietSide || articles.length !== 1)" class="panel notes">
          <div class="row spread">
            <h2>记忆确认</h2>
            <button class="text-link" @click="emit('memory')">
              {{ pending.length ? pending.length + ' 条待确认' : '查看记忆' }} <ChevronRight :size="15" />
            </button>
          </div>
          <button class="memory-teaser" v-for="i in pending.slice(0, 2)" :key="i.id" @click="emit('open', i)">
            <span class="sign sage"><BookMarked :size="17" /></span><strong>{{ i.title }}</strong
            ><ChevronRight :size="16" />
          </button>
          <p v-if="!pending.length" class="muted">目前没有待确认的记忆。确认过的内容会用于后续分析。</p>
        </section>
      </aside>
    </div>
  </div>
</template>

<style scoped>
@media(min-width: 761px) {
  .today-grid.focused { grid-template-columns: 1fr; }
  .focused .hero { min-height: clamp(375px, 49vh, 510px); }
  .focused .hero-content { padding: clamp(30px, 4vw, 56px); width: min(72%, 730px); }
  .focused .hero h2 { font-size: clamp(26px, 3vw, 38px); }
  .focused .hero p { font-size: 17px; line-height: 2; }
}
.hero-chat {
  background: #fffaf0cc;
  color: #175343;
  font-size: 14px;
  height: 42px;
  border: 1px solid #ffffff94;
  padding: 0 16px;
  border-radius: 12px;
  font-weight: 550;
  gap: 7px;
  white-space: nowrap;
}
.hero-chat:hover {
  background: #fffefa;
}
[data-theme='dark'] .hero-chat {
  background: #193546d9;
  color: var(--teal);
  border-color: #74a3a84d;
}
[data-theme='dark'] .hero-chat:hover {
  background: #23485a;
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
