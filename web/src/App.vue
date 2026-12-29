<script setup lang="ts">
import { computed, ref, watch, nextTick, onMounted, onUnmounted } from 'vue'
import {
  CalendarDays,
  Ellipsis,
  BookMarked,
  Waves,
  Sun,
  Compass,
  Telescope,
  Plus,
  Leaf,
  UserRound,
  RefreshCw,
  MonitorSmartphone,
  CirclePause,
  Play,
  ChevronRight,
  ArrowRight,
  Bookmark,
  Search,
  Check,
  ArrowUpRight,
  PencilLine,
  Clock3,
  NotebookPen,
  Laptop,
  Monitor,
  Smartphone,
  Copy,
  NotebookTabs,
  ThumbsUp,
  ThumbsDown,
  LoaderCircle,
  ShieldCheck,
  Download,
  SlidersHorizontal,
  Moon,
  MessagesSquare,
} from 'lucide-vue-next'
import { api, AccessDenied, VpnRequired, stamp, moment, frequency, label, num, progressNames, type Progress } from './model'
import type { View, Insight, Item, Question, Page, Thread, Ref, Feedback, Profile, Catalog } from './model'
import { theme, themes, setTheme, dark } from './appearance'
import { answerText, editAnswer, clearDrafts, discard, hasDraft } from './drafts'
import { insightIcon, accent } from './insights'
import { mismatch } from './models'
import ZhiMark from './ZhiMark.vue'
import { phone, handleBack, prepareLink, link as androidLink } from './phone'
import DevicePicker from './DevicePicker.vue'
import MobileClient from './MobileClient.vue'
import Arrival from './Arrival.vue'
import SkyOpening from './SkyOpening.vue'
import { timeOfDay } from './home'
import StatusIsland from './StatusIsland.vue'
import { levels, level, motion, setMotion, burst } from './motion'
import ModelPicker from './ModelPicker.vue'
import Preferences from './Preferences.vue'
import Landscape from './Landscape.vue'
import Dialog from './Dialog.vue'
import Sources from './Sources.vue'
import Today from './Today.vue'
import ResearchDesk from './ResearchDesk.vue'
import DailyBrief from './DailyBrief.vue'
import { clearDesk, dayKey, desk, show as showDesk } from './research'
import Talk from './Talk.vue'
import TemporaryTalk from './TemporaryTalk.vue'
import TalkHistory from './TalkHistory.vue'
import Reader from './Reader.vue'
import Calendar from './Calendar.vue'
import Later from './Later.vue'
import Mailbox from './Mailbox.vue'
import LetterPaper from './LetterPaper.vue'
import Rules from './Rules.vue'
import SearchPanel from './SearchPanel.vue'

type Panel =
  | ''
  | 'letter'
  | 'link'
  | 'codex'
  | 'insight'
  | 'memory'
  | 'history'
  | 'sources'
  | 'settings'
  | 'report'
  | 'newreport'
  | 'question'
  | 'confirm'
const nav = [
  { id: 'today', title: '今天', icon: Sun },
  { id: 'insights', title: '洞察', icon: Compass },
  { id: 'research', title: '科研', icon: Telescope },
  { id: 'growth', title: '成长', icon: Leaf },
  { id: 'me', title: '我的', icon: UserRound },
] as const
const panelNames: Record<Panel, string> = {
  '': '',
  link: '手机访问',
  letter: '知己来信',
  codex: '在 Codex 中继续',
  insight: '洞察详情',
  memory: '长期记忆',
  history: '对话与归属',
  sources: '这期引用的原话',
  settings: '偏好设置',
  report: '私人回顾',
  newreport: '生成回顾',
  question: '那次提问',
  confirm: '更新今日内容',
}
if (phone) {
  watch(dark, value => {
    fetch('/_android/' + (value ? 'dark' : 'light')).catch(() => {})
  }, { immediate: true })
}
const owners = { mine: '我的', unknown: '待确认', other: '其他人' }
const codexSessions = ref<{ id: string; title: string }[]>([])
const taskText = ref('')
const loadingSessions = ref(false)
async function loadSessions() {
  loadingSessions.value = true
  try {
    codexSessions.value = await api('codex-sessions')
  } catch (e) {
    fail(e)
  } finally {
    loadingSessions.value = false
  }
}
async function codexOpen(text = '', threadId = '') {
  if (busy.value || s.value?.mobile) return
  busy.value = true
  try {
    await api('codex-open', { text, threadId })
    notify(threadId ? '已请求打开 Codex 会话' : '已交给 Codex，确认内容后发送即可')
  } catch (e) {
    fail(e)
  } finally {
    busy.value = false
  }
}
const page = ref<Page>('today'),
  modal = ref<Panel>('')
const s = ref<View>(),
  selected = ref(''),
  actualDay = ref(''),
  now = ref(new Date())
const openingKey = 'zhiji.openedOn'
function firstOpen() {
  if ((!phone && !['localhost', '127.0.0.1'].includes(location.hostname)) ||
      location.hash === '#link' || level.value !== 'full' || document.hidden) return false
  try { return localStorage.getItem(openingKey) !== dayKey(now.value) }
  catch { return true }
}
// Wait for the selected computer before covering Android's connection / login screen.
const opening = ref(!phone && firstOpen())
function finishOpening() {
  opening.value = false
  try { localStorage.setItem(openingKey, dayKey(now.value)) } catch { /* Storage can be disabled. */ }
}
const hasResearch = computed(() => !s.value?.mobile || !!s.value.researchAvailable)
const primaryNav = computed(() => nav.filter(n => hasResearch.value || n.id !== 'research'))
const error = ref(''),
  toast = ref('')
const feedbackText = ref(''),
  editNote = ref(false),
  busy = ref(false),
  isAnalyzing = ref(false)
const tab = ref('全部'),
  find = ref(''),
  timeline = ref('后来呢'),
  calendarDate = ref(''),
  asOf = ref(''),
  dateMode = ref('月度')
const reassignment = ref<keyof typeof owners | ''>('')
const profiles = ref<Thread[]>([]),
  ownership = ref<keyof typeof owners>('mine'),
  picks = ref<string[]>([])
const query = ref('')
const finder = ref(false),
  initialSearch = ref(''),
  target = ref<Ref | Thread>(),
  highlight = ref('')
const temporaryTopic = ref<string | null>(null)
const removing = ref<string[]>([])
const eraseAnswers = ref(false)
const deleteError = ref('')
const discussionId = ref('')
const discussionTerm = ref('')
const subjects = computed(() => [...(s.value?.insights || []), ...(s.value?.questions || [])])
const discussed = computed(() =>
  subjects.value.filter((item) => item.talk.length).sort((a, b) => Number(!!b.pinned) - Number(!!a.pinned) || b.talk.at(-1)!.ts - a.talk.at(-1)!.ts),
)
const currentTopic = computed(() => subjects.value.find((t) => t.id === discussionId.value))
const selectedTopics = computed(() => {
  const wanted = new Set(removing.value)
  return discussed.value.filter(t => t.talk.some(pair => wanted.has(pair.id)))
})
const linkedAnswers = computed(() => selectedTopics.value.filter(t => {
  if (!('prompt' in t)) return false
  const answer = t.answer
  return answer && !answer.skip && t.talk.some(pair => removing.value.includes(pair.id)
    && pair.useAnswer && pair.text === answer.text && answer.ts <= pair.ts)
}))
function confirmRemoval(turns: string[]) {
  if (!turns.length) return
  removing.value = turns
  eraseAnswers.value = linkedAnswers.value.length > 0
  deleteError.value = ''
}
async function removeTurns() {
  if (busy.value || !removing.value.length) return
  const ids = new Set(removing.value)
  const removed = selectedTopics.value
  busy.value = true
  deleteError.value = ''
  try {
    await api('talk/delete', { turns: [...ids], answers: eraseAnswers.value && linkedAnswers.value.length > 0 })
    for (const t of removed) {
      const key = 'zhiji.draft.talk.' + t.id
      try {
        const value = sessionStorage.getItem(key)?.trim()
        if (value && t.talk.some(pair => ids.has(pair.id) && pair.text === value)) sessionStorage.removeItem(key)
      } catch {}
    }
    if (currentTopic.value?.talk.every(pair => ids.has(pair.id))) discussionId.value = ''
    removing.value = []
    await refresh()
    notify('已删除所选聊天')
  } catch (e) {
    if (e instanceof AccessDenied) denyAccess()
    else deleteError.value = e instanceof Error && e.message !== 'Failed to fetch' ? e.message : '删除失败，请检查连接'
  } finally {
    busy.value = false
  }
}
const pendingTurn = ref<{ id: string; text: string }>()
const starting = ref(false)
function discuss(id: string, term = '') {
  discussionTerm.value = term
  toast.value = ''
  discussionId.value = id
}
async function talk(text: string, useAnswer = false) {
  const item = currentTopic.value
  if (!item || starting.value || s.value?.running.talk || !text.trim()) return
  starting.value = true
  pendingTurn.value = { id: item.id, text }
  try {
    await api('talk', { id: item.id, text, useAnswer, last: item.talk.at(-1)?.id || '' })
    await refresh()
  } catch (e) {
    pendingTurn.value = undefined
    fail(e)
  } finally {
    starting.value = false
  }
}
const daySources = computed(() => {
  const v = s.value
  const day = v?.days.find((d) => d.date === actualDay.value)
  if (!v || !day) return []
  const refs = [...v.insights, ...v.questions, ...v.memories]
    .filter((i) => day.keys.includes(i.id))
    .flatMap((i) => i.refs)
  return [...new Map(refs.map((r) => [r.mid, r])).values()]
})
const phoneLink = ref<{ url: string; qr: string }>(),
  settingsTab = ref('常规')
const choice = ref<Profile>({ model: '', effort: 'medium' }),
  catalog = ref<Catalog>(),
  modelsLoading = ref(false),
  modelIssue = ref('')
let modelRequest = 0
async function loadModels() {
  const n = ++modelRequest
  modelsLoading.value = true
  modelIssue.value = ''
  try {
    const result = await api<Catalog>('models')
    if (n === modelRequest) catalog.value = result
  } catch (e) {
    if (n !== modelRequest) return
    if (e instanceof AccessDenied) {
      denyAccess()
      return
    }
    modelIssue.value =
      e instanceof Error && e.message !== 'Failed to fetch' ? e.message : '模型列表暂时无法读取。'
  } finally {
    if (n === modelRequest) modelsLoading.value = false
  }
}
let refreshTimer = 0,
  toastTimer = 0,
  clock = 0,
  refreshSeq = 0
const currentItem = computed(
  () =>
    [...(s.value?.insights || []), ...(s.value?.memories || [])].find((v) => v.id === selected.value) as
      Insight | undefined,
)
const openedLetter = computed(() => s.value?.letters.find(v => v.id === selected.value))
const growthTabs = ['后来呢', '来信', '聊过', '回顾'] as const
const shelf = ref<'日历' | '记忆' | ''>('')
const menu = ref<HTMLDetailsElement>()
const pendingMemory = computed(() => s.value?.memories.filter(m => !m.feedback.vote).length || 0)
function startNote() {
  if (menu.value) menu.value.open = false
  editNote.value = true
  nextTick(() => noteInput.value?.focus())
}
const noteInput = ref<HTMLTextAreaElement>()
function closeOutside(e: Event) {
  if (menu.value?.open && !menu.value.contains(e.target as Node)) menu.value.open = false
}
function dismissMenu(e: KeyboardEvent) {
  if (e.key === 'Escape' && menu.value?.open) {
    e.stopPropagation()
    e.preventDefault()
    menu.value.open = false
    menu.value.querySelector('summary')?.focus()
  }
}

const earlierMemories = computed(() => s.value?.memories.filter(m => currentItem.value &&
  m.id !== currentItem.value.id && m.feedback.vote === 'agree' && m.ts <= currentItem.value.ts &&
  (!m.replacedBy || m.replacedBy === currentItem.value.id)) || [])
function letter(id: string) {
  open('letter', id)
  if (!s.value?.paused && !openedLetter.value?.read) {
    api('letter/read', { id, enabled: true }).then(() => refresh()).catch(fail)
  }
}
function changeProgress(item: Item, status: Progress) {
  if (menu.value) menu.value.open = false
  const next = item.feedback.status === status ? '' : status
  mark(item, { status: next }, next === 'later' ? '七天内不再提醒' : next ? progressNames[next] : '已恢复提醒')
}
const openedReport = computed(() => s.value?.reports.find((r) => r.id === selected.value))
const currentQuestion = computed(() => s.value?.questions.find((q) => q.id === selected.value))
function feedbackLabel(item: Item) {
  const f = item.feedback
  return f.vote === 'agree' ? '有帮助' : f.vote === 'disagree' ? '不同意' : f.note ? '有补充' : ''
}
const filtered = computed(
  () =>
    s.value?.insights.filter(
      (i) =>
        (tab.value === '全部' || (tab.value === '已收藏' && i.feedback.star) ||
          (tab.value === '我的反馈' && feedbackLabel(i)) || i.area === tab.value) &&
        (i.title + i.lead + i.reason + i.action + (i.feedback.note || ''))
          .toLowerCase()
          .includes(find.value.trim().toLowerCase()),
    ) ?? [],
)
const areas = computed(() => ['全部', '已收藏', '我的反馈', ...new Set(s.value?.insights.map((i) => i.area) ?? [])])
const listing = computed(() =>
  profiles.value.filter(
    (t) => t.owner === ownership.value && t.title.toLowerCase().includes(query.value.trim().toLowerCase()),
  ),
)
const name = computed(() => s.value?.prefs.name || '朋友')
const modalDraft = computed({
  get: () => (currentQuestion.value ? answerText(currentQuestion.value) : ''),
  set: (t) => {
    if (currentQuestion.value) editAnswer(currentQuestion.value, t)
  },
})
const analyzing = computed(() => !!s.value?.running.analysis || isAnalyzing.value)
const replyHistory = computed(() => s.value?.questions.filter((x) => x.answer?.text && !x.answer.skip).sort((a,b) => b.answer!.ts - a.answer!.ts) ?? [])
function openFinder(value = '') {
  if (!s.value || target.value) return
  close()
  initialSearch.value = value
  finder.value = true
}
function shortcuts(e: KeyboardEvent) {
  if (desk.panel) return
  if (e.isComposing || e.altKey || !s.value || modal.value || shelf.value || target.value || currentTopic.value || temporaryTopic.value !== null || removing.value.length) return
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    if (finder.value) finder.value = false
    else openFinder()
  }
}
function searchDestination(to: 'calendar' | 'saved' | 'history') {
  finder.value = false
  if (to === 'saved') openInsights('已收藏')
  if (to === 'calendar') openCalendar()
  if (to === 'history') openLibrary('mine')
}
function openCalendar(date = '') {
  calendarDate.value = date
  shelf.value = '日历'
}
function openInsights(value = '全部') {
  find.value = ''
  tab.value = value
  goto('insights')
}
function showDay(iso: string) {
  actualDay.value = iso
  goto('today')
}
function jump(t: Ref | Thread, term = '') {
  target.value = t
  highlight.value = term
}
function readerFail(e: unknown) {
  target.value = undefined
  fail(e)
}
function denyAccess() {
  ++refreshSeq
  error.value = phone?.independent
    ? '请在' + phone.name + '上打开「我的 → 手机访问」，点「刷新设备」并允许以下设备。'
    : '这台电脑暂未允许本手机访问。请检查 Tailscale 和电脑上「我的 → 手机访问」的开关。'
  s.value = undefined
  profiles.value = []
  picks.value = []
  finder.value = false
  target.value = undefined
  discussionId.value = ''
  pendingTurn.value = undefined
  reassignment.value = ''
  temporaryTopic.value = null
  removing.value = []
  ++modelRequest
  catalog.value = undefined
  modelsLoading.value = false
  query.value = find.value = initialSearch.value = feedbackText.value = ''
  clearDrafts()
  clearDesk()
  close()
  goto('today')
}
const warning = ref(false)
const activity = computed(() => {
  if (s.value?.running.talk) return '知己正在回复'
  if (analyzing.value) return s.value?.lastAnalysis.period ? '正在写回顾' : '正在整理今天的洞察'
  if (s.value?.running.refresh) return '正在读取本机对话'
  if (hasResearch.value && s.value?.running.research && page.value !== 'research') return '正在整理科研资料'
  return ''
})
function notify(v: string, problem = false) {
  warning.value = problem
  window.clearTimeout(toastTimer)
  toast.value = v
  toastTimer = window.setTimeout(() => (toast.value = ''), 3200)
}
function fail(e: unknown) {
  if (e instanceof AccessDenied) {
    denyAccess()
    return
  }
  notify(
    e instanceof Error && e.message !== 'Failed to fetch' ? e.message : '暂时连不上电脑，请检查网络',
    true,
  )
}
function openLibrary(scope: keyof typeof owners) {
  ownership.value = scope
  open('history')
}
function openMemories() {
  shelf.value = '记忆'
}
function periodMode(mode: string) {
  dateMode.value = mode
  asOf.value = s.value!.today.slice(0, mode === '月度' ? 7 : 4)
}
function goto(p: Page) {
  if (!isAnalyzing.value) toast.value = ''
  page.value = p
  shelf.value = ''
  finder.value = false
  close()
  window.scrollTo({ top: 0, behavior: 'instant' })
  document.title = '知己 · ' + nav.find((n) => n.id === p)?.title
}
function open(t: Panel | 'talk', id = '', term = '') {
  if (t === 'talk') {
    discuss(id, term)
    return
  }
  toast.value = ''
  selected.value = id
  modal.value = t
  editNote.value = false
  feedbackText.value = currentItem.value?.feedback?.note || ''
  if (t === 'history') {
    query.value = ''
    picks.value = []
    profiles.value = []
    loadThreads()
  }
  if (t === 'settings') settingsTab.value = id || '常规'
  if (s.value && (t === 'newreport' || t === 'confirm')) {
    const opts = s.value.analysisOptions
    choice.value = { ...(t === 'newreport' && !opts.same ? opts.report : opts.daily) }
    loadModels()
  }
  if (t === 'codex') loadSessions()
  if (t === 'link') {
    phoneLink.value = undefined
    getPhoneLink()
  }
  if (t === 'newreport') {
    dateMode.value = '月度'
    asOf.value = s.value!.today.slice(0, 7)
  }
}

function close() {
  modal.value = ''
  selected.value = ''
  phoneLink.value = undefined
}
watch(ownership, () => {
  picks.value = []
  query.value = ''
})
async function refresh(poll = false) {
  const n = ++refreshSeq
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), 9000)
  try {
    if (phone?.independent) {
      const problem = await prepareLink(controller.signal)
      if (n !== refreshSeq) return
      if (problem) throw new VpnRequired(problem)
    }
    const old = s.value,
      v = await api<View & { unchanged?: boolean }>('state' + (poll && old?.rev ? '?since=' + old.rev : ''), undefined, controller.signal)
    if (n !== refreshSeq) return
    error.value = ''
    if (v.unchanged) return
    if (phone && (!v.mobile || v.device !== phone.id)) throw new AccessDenied()
    s.value = v
    if (phone && !old) opening.value = !phone.switched && firstOpen()
    if (!hasResearch.value) {
      clearDesk()
      if (page.value === 'research') goto('today')
    }
    if (v.paused && !old?.paused) {
      picks.value = []
      reassignment.value = ''
      removing.value = []
      if (['confirm', 'newreport', 'codex'].includes(modal.value)) close()
    }
    if (!v.running.talk) {
      if (old?.running.talk && v.talkStatus.status === 'error' && discussionId.value !== v.talkStatus.id)
        notify('这次没有收到回复，点开原来的话题可以重试。', true)
      if (old?.running.talk && v.talkStatus.status === 'done' && discussionId.value !== v.talkStatus.id)
        notify('知己回你了，在「成长 → 聊过」里。')
      pendingTurn.value = undefined
    }
    if (discussionId.value && !currentTopic.value) discussionId.value = ''
    if (old && old.libraryRev !== v.libraryRev) {
      if (modal.value === 'history') loadThreads()
      if (target.value) {
        const current = target.value
        const tid = 'tid' in current ? current.tid : current.id
        api<Thread[]>('library')
          .then((rows) => {
            if (target.value === current && !rows.some((t) => t.id === tid && t.owner === 'mine'))
              target.value = undefined
          })
          .catch(readerFail)
      }
    }
    if (
      ((modal.value === 'insight' || modal.value === 'memory') && !currentItem.value) ||
      (modal.value === 'report' && !openedReport.value) ||
      (modal.value === 'letter' && !openedLetter.value) ||
      (modal.value === 'question' && !currentQuestion.value)
    )
      close()
    if (!areas.value.includes(tab.value)) tab.value = '全部'
    if (
      !actualDay.value ||
      (!v.days.some((d) => d.date === actualDay.value) && actualDay.value !== v.today) ||
      old?.today !== v.today
    )
      actualDay.value = v.today
    if (
      !v.paused && v.lastAnalysis.at &&
      v.lastAnalysis.at !== old?.lastAnalysis.at &&
      old &&
      !v.running.analysis &&
      v.lastAnalysis.status !== 'working'
    ) {
      notify(v.lastAnalysis.message || '已更新', v.lastAnalysis.status === 'error')
      if (v.lastAnalysis.period && v.lastAnalysis.status === 'ok') {
        timeline.value = '回顾'
      }
    }
  } catch (e) {
    if (n !== refreshSeq) return
    opening.value = false
    if (e instanceof AccessDenied) {
      denyAccess()
    } else if (e instanceof VpnRequired) error.value = e.message
    else if (phone?.independent) error.value = '暂时连不上' + phone.name + '，请检查电脑上的知己和 Tailscale 是否在运行。'
    else error.value = !navigator.onLine ? '当前网络已断开，联网后会自动重试。'
      : s.value?.mobile || location.hostname.startsWith('100.') ? '暂时连不上电脑。请确认电脑在线、知己仍在后台，手机已连接 Tailscale。'
      : '本机服务暂时没有响应，正在重试。'
  } finally { window.clearTimeout(timer) }
}
async function submit(path: string, data: unknown, done?: () => void, message = '') {
  if (busy.value) return
  busy.value = true
  try {
    await api(path, data)
    await refresh()
    if (s.value && message) notify(message)
    done?.()
  } catch (e) {
    fail(e)
  } finally {
    busy.value = false
  }
}
async function getPhoneLink() {
  try {
    const link = await api('mobile-link')
    if (modal.value === 'link') phoneLink.value = link
  } catch (e) {
    fail(e)
  }
}
async function copyLink() {
  const address = phoneLink.value?.url
  if (!address) return
  try {
    await navigator.clipboard.writeText(address)
    notify('已复制手机访问地址')
  } catch {
    notify('请选中地址复制', true)
  }
}
function togglePhone() {
  const enabled = !s.value?.mobileEnabled
  submit('mobile-access', { enabled }, undefined, enabled ? '已允许这台手机直接访问' : '已暂停手机访问')
}
function respond(q: Question, skip: boolean, send = false) {
  const text = skip ? '' : answerText(q).trim()
  if ((!text && !skip) || (skip && hasDraft(q))) return
  submit(
    'answer',
    { question: q.id, text, skip },
    () => {
      discard(q)
      if (modal.value === 'question' && selected.value === q.id) close()
      if (send && !skip) {
        discuss(q.id)
        void talk(text, true)
      }
    },
    skip ? '已跳过，可随时再答' : send ? '' : '回答已保存到成长记录',
  )
}
function mark(item: Item, changes: Partial<Feedback>, message = '', after?: () => void) {
  const f = { ...item.feedback, ...changes }
  submit(
    'feedback',
    { id: item.id, vote: f.vote || '', star: !!f.star, note: f.note || '', status: changes.status, replaces: changes.replaces },
    () => {
      editNote.value = false
      after?.()
    },
    message,
  )
}
async function loadThreads() {
  try {
    const threads = await api<Thread[]>('library')
    if (modal.value === 'history' && s.value) profiles.value = threads
  } catch (e) {
    fail(e)
  }
}
async function assign(owner: keyof typeof owners) {
  if (!picks.value.length) return
  reassignment.value = ''
  await submit(
    'identity',
    { ids: picks.value, owner },
    () => {
      picks.value = []
      loadThreads()
    },
    '已调整对话归属',
  )
}
async function run(period = '') {
  isAnalyzing.value = true
  await submit('analyze', { period, profile: choice.value }, () => {
    close()
    if (period) {
      goto('growth')
      timeline.value = '回顾'
    } else {
      actualDay.value = s.value!.today
      goto('today')
    }
  })
  isAnalyzing.value = false
}
function pauseDevice(enabled: boolean) {
  submit('pause', { enabled }, close, enabled ? '已暂停，历史内容仍可查看' : '已恢复运行')
}
async function refreshLocal() {
  await submit('refresh', {})
}

function review(t: Thread) {
  if (t.owner === 'mine' && !picks.value.length) {
    jump(t)
    return
  }
  if (!s.value?.paused) select(t.id)
}
function select(id: string) {
  picks.value = picks.value.includes(id) ? picks.value.filter((i) => i !== id) : [...picks.value, id]
}
function star(i: Item, event: MouseEvent) {
  const target = event.currentTarget as HTMLElement
  const released = !!i.feedback.star
  mark(i, { star: !released }, released ? '已取消收藏' : '已收藏', () => burst(target, released))
}
function record(t: Item) {
  open(t.id.startsWith('memory:') ? 'memory' : 'insight', t.id)
}
function refreshLoop() {
  window.clearTimeout(refreshTimer)
  refreshTimer = window.setTimeout(
    async () => {
      if (!document.hidden) await refresh(true)
      refreshLoop()
    },
    phone?.independent && !s.value && androidLink.value.state === 'connecting' ? 1800
      : error.value ? 6500 : s.value && Object.keys(s.value.running).length ? 2300 : 26000,
  )
}
watch(() => Object.keys(s.value?.running || {}).length, refreshLoop)
function regain() {
  if (!document.hidden) {
    now.value = new Date()
    refresh(true)
  }
}
function offline() { error.value = '当前网络已断开，联网后会自动重试。' }
function openPhoneLink() {
  if (location.hash !== '#link' || !s.value || s.value.mobile) return
  opening.value = false
  history.replaceState(null, '', location.pathname)
  target.value = undefined
  finder.value = false
  open('link')
}
function phoneBack(event: Event) {
  if (opening.value) {
    finishOpening()
    event.preventDefault()
  } else if (handleBack()) event.preventDefault()
  else if (page.value !== 'today' || actualDay.value !== s.value?.today) {
    if (s.value) {
      showDay(s.value.today)
      event.preventDefault()
    }
  }
}
onMounted(async () => {
  if (phone) document.addEventListener('zhiji-back', phoneBack)
  const hash = location.hash
  if (hash && hash !== '#link') history.replaceState(null, '', location.pathname)
  await refresh()
  window.addEventListener('hashchange', openPhoneLink)
  openPhoneLink()
  refreshLoop()
  clock = window.setInterval(() => (now.value = new Date()), 30000)
  document.addEventListener('visibilitychange', regain)
  document.addEventListener('keydown', shortcuts)
  document.addEventListener('keydown', dismissMenu, true)
  document.addEventListener('pointerdown', closeOutside, true)
  document.addEventListener('focusin', closeOutside, true)
  window.addEventListener('online', regain)
  window.addEventListener('offline', offline)
})
onUnmounted(() => {
  if (phone) document.removeEventListener('zhiji-back', phoneBack)
  clearTimeout(refreshTimer)
  clearTimeout(toastTimer)
  clearInterval(clock)
  document.removeEventListener('keydown', shortcuts)
  document.removeEventListener('keydown', dismissMenu, true)
  document.removeEventListener('pointerdown', closeOutside, true)
  document.removeEventListener('focusin', closeOutside, true)
  window.removeEventListener('online', regain)
  window.removeEventListener('offline', offline)
  window.removeEventListener('hashchange', openPhoneLink)
  document.removeEventListener('visibilitychange', regain)
})
</script>

<template>
  <SkyOpening v-if="opening && !error" :scene="timeOfDay(now.getHours())" :ready="!!s" @finish="finishOpening" />
  <template v-if="!s">
    <Arrival v-if="!opening || error" :busy="busy" :error="error" @retry="refresh()" />
  </template>
  <template v-else>
    <header class="top">
      <div class="frame bar">
        <div v-if="phone" class="row phone-brand">
          <button class="brand" @click="showDay(s.today)"><ZhiMark /><b>知己</b></button>
          <DevicePicker :offline="!!error" />
        </div>
        <button v-else class="brand" @click="showDay(s.today)"><ZhiMark /><b>知己</b></button>
        <nav v-liquid aria-label="主导航" :class="{ expanded: hasResearch }">
          <button
            v-for="n in primaryNav"
            :key="n.id"
            :class="{ on: page === n.id }"
            :aria-current="page === n.id ? 'page' : undefined"
            @click="n.id === 'today' ? showDay(s.today) : goto(n.id)"
          >
            <component :is="n.icon" :size="18" />{{ n.title }}
          </button>
        </nav>
        <div class="row top-end">
          <button
            class="open-search row"
            aria-label="搜索全部记录"
            title="搜索全部记录  Ctrl K"
            aria-keyshortcuts="Control+k Meta+k"
            @click="openFinder()"
          >
            <Search :size="17" /><span>搜索</span><kbd>Ctrl K</kbd>
          </button>
          <button
            class="icon-btn theme-switch"
            :aria-label="dark ? '切换到日间' : '切换到夜间'"
            :title="dark ? '切换到日间' : '切换到夜间'"
            @click="setTheme(dark ? 'light' : 'dark')"
          >
            <component :is="dark ? Sun : Moon" :size="19" />
          </button>
          <button class="avatar" aria-label="个人设置" @click="goto('me')">{{ name.slice(0, 1) }}</button>
        </div>
      </div>
    </header>
    <main class="frame" v-fold="nav.findIndex((n) => n.id === page)">
      <div v-if="s.paused" class="pause-banner row" role="status">
        <CirclePause :size="19" />
        <span>{{ s.deviceName }}已暂停 · 仅查看</span>
        <button class="text-link push" :disabled="busy" @click="pauseDevice(false)">
          <Play :size="14" />恢复运行
        </button>
      </div>
      <button class="notice" v-if="error" @click="refresh()">{{ error }} 点击重试</button>
      <Today
        v-if="page === 'today'"
        :state="s"
        :date="actualDay"
        :now="now"
        @replay="opening = true"
        :analyzing="analyzing"
        :busy="busy"
        @date="actualDay = $event"
        @calendar="openCalendar(actualDay)"
        @all="openInsights()"
        @memory="openMemories"
        @letter="letter"
        @analyze="s.analysisOptions.access.history ? open('confirm') : open('settings', '记忆与权限')"
        @question="open('question', $event.id)"
        @jump="jump"
        @open="record"
        @star="star"
        @talk="discuss"
        @temporary="temporaryTopic = ''"
        @respond="respond"
        @sources="open('sources')"
      >
        <template v-if="hasResearch" #capture>
          <button class="solid desk-quick" :disabled="!desk.data" @click="showDesk('quick')"><Plus :size="17" />随手记</button>
        </template>
        <template v-if="hasResearch" #brief>
          <DailyBrief :state="s" @go="desk.tab = $event; goto('research')" />
        </template>
      </Today>
      <ResearchDesk v-if="hasResearch" :state="s" :active="page === 'research'" @jump="jump"
        @notify="notify" @refresh="refresh()" @go="goto('research')" />

      <div v-if="page === 'insights'" class="page insights">
        <div class="page-head">
          <div>
            <h1>洞察</h1>
            <p>
              {{ s.insights.length }} 条洞察<span class="sep">·</span
              >{{ s.insights.filter((i) => i.feedback.star).length }} 条已收藏
            </p>
          </div>
          <label class="search"
            ><Search /><input v-model="find" placeholder="搜索洞察" aria-label="搜索洞察"
          /></label>
        </div>
        <div class="tabs" v-liquid>
          <button
            v-for="t in areas"
            :key="t"
            :aria-pressed="t === tab"
            :class="{ active: t === tab }"
            @click="tab = t"
          >
            <Bookmark v-if="t === '已收藏'" :size="15" />{{ t }}
          </button>
        </div>
        <div class="insight-grid" v-fold="areas.indexOf(tab)">
          <article v-for="i in filtered" :key="i.id" class="panel list-card">
            <div class="row">
              <span class="sign" :class="accent(i)"><component :is="insightIcon(i)" :size="20" /></span
              ><span class="sub">{{ i.area }} · {{ i.kind }}{{ i.feedback.status ? " · " + progressNames[i.feedback.status] : "" }}</span>
              <button
                :aria-label="i.feedback.star ? '取消收藏' : '收藏'"
                :class="{ saved: i.feedback.star }"
                :disabled="s.paused || busy"
                class="push icon-btn"
                @click="star(i, $event)"
                :aria-pressed="!!i.feedback.star"
              >
                <Bookmark :fill="i.feedback.star ? 'currentColor' : 'none'" :size="18" />
              </button>
            </div>
            <button class="left-text" @click="record(i)">
              <h3>{{ i.title }}</h3>
              <p>{{ tab === '我的反馈' ? i.feedback.note || i.action || i.lead : i.lead }}</p>
            </button>
            <button class="row spread item-foot" @click="record(i)">
              <span>{{ label(i.date, true) }} · {{ tab === '我的反馈' ? feedbackLabel(i) : i.refs.length + ' 处依据' }}</span><ArrowRight :size="18" />
            </button>
          </article>
        </div>
        <p v-if="!filtered.length" class="panel empty">
          {{ find.trim() ? '没有找到相关洞察。' : tab === '已收藏' ? '还没有收藏。' : tab === '我的反馈' ? '还没有给洞察留过反馈。' : '没有找到相关洞察。' }}
        </p>
      </div>

      <div v-if="page === 'growth'" class="page growth">
        <div class="page-head">
          <div>
            <h1>成长</h1>
            <p>
              {{ num(s.stats.threads) }} 个对话<span class="sep">·</span>{{ s.reports.length }} 份回顾<span
                class="sep"
                >·</span
              >{{ replyHistory.length }} 次回答
            </p>
          </div>
          <div class="row growth-tools">
            <button class="border-btn" @click="openCalendar()"><CalendarDays :size="16" />日历</button>
            <button
              v-if="!s.paused && timeline === '回顾'" class="solid"
              @click="s.analysisOptions.access.history ? open('newreport') : open('settings', '记忆与权限')"
              :disabled="analyzing"
            >
              <NotebookPen :size="17" />{{ analyzing ? '整理中' : '生成回顾' }}
            </button>
          </div>
        </div>
        <div class="tabs" v-liquid>
          <button
            v-for="t in growthTabs"
            :key="t"
            :aria-pressed="timeline === t"
            :class="{ active: timeline === t }"
            @click="timeline = t"
          >
            {{ t }}<span v-if="t === '来信' && s.letters.some(x => !x.read)" class="mail-dot" aria-label="未读"></span>
          </button>
        </div>
        <Later v-if="timeline === '后来呢'" :view="s"
          @jump="jump" @inspect="open('insight', $event)" @fail="fail" />
        <Mailbox v-if="timeline === '来信'" :letters="s.letters"
          :enabled="s.analysisOptions.letters && s.analysisOptions.access.history" @read="letter" />
        <div v-if="timeline === '回顾'" class="report-grid">
          <button v-for="r in s.reports" :key="r.id" class="panel report" @click="open('report', r.id)">
            <div class="cover">
              <Landscape />
              <div>
                <strong>{{ r.period.slice(0, 4) }}</strong><span>{{
                  r.period.length === 4 ? '年度回忆录' : Number(r.period.slice(5)) + ' 月回顾'
                }}</span>
              </div>
            </div>
            <div>
              <div class="row spread">
                <span class="kicker">{{
                  r.period.length === 4 ? '年度回忆录' : '月度回顾'
                }}</span><ArrowUpRight :size="18" />
              </div>
              <h2>{{ r.title }}</h2>
              <p>{{ r.lead }}</p>
            </div>
          </button>
          <p v-if="!s.reports.length" class="panel empty">
            {{ s.paused ? '暂无回顾。' : '选择一个月或一年，从那段时间的对话中生成第一份回顾。' }}
          </p>
        </div>
        <TalkHistory v-if="timeline === '聊过'" :paused="s.paused" :topics="discussed" :answers="replyHistory" @answer="open('question', $event)"
          @open="discuss" @temporary="temporaryTopic = ''" @remove="confirmRemoval"
          @pin="(id, enabled) => submit('talk/pin', { id, enabled })" />
      </div>

      <div v-if="page === 'me'" class="page personal">
        <div class="page-head">
          <div>
            <h1>我的</h1>
            <p>知己 {{ s.version }}</p>
          </div>
          <button class="border-btn" @click="open('settings')">
            <SlidersHorizontal :size="16" />偏好设置
          </button>
        </div>
        <div class="me-grid">
          <div class="panel tools">
            <div class="row">
              <span class="avatar big">{{ name.slice(0, 1) }}</span>
              <div>
                <h2>{{ name }}</h2>
                <div class="sub">
                  {{ s.stats.since ? '始于 ' + moment(s.stats.since, true).split(' ')[0] : '还没有收录对话' }}
                </div>
              </div>
              <div class="status push">
                <component :is="s.device === 'laptop' ? Laptop : Monitor" :size="16" />{{ s.deviceName }}
              </div>
            </div>
            <div class="stats">
              <button @click="openLibrary('mine')">
                <strong>{{ num(s.stats.threads) }}</strong>我的对话
              </button>
              <button @click="openLibrary('mine')">
                <strong>{{ num(s.stats.archived) }}</strong>其中已归档
              </button>
              <button @click="openLibrary('unknown')">
                <strong>{{ s.stats.unknown }}</strong>待确认归属
              </button>
            </div>
            <div class="setting appearance">
              <component :is="dark ? Moon : Sun" :size="19" /><span><strong>外观</strong></span>
              <div class="switcher" v-liquid>
                <button
                  v-for="(title, id) in themes"
                  :key="id"
                  :aria-pressed="theme === id"
                  @click="setTheme(id)"
                >
                  {{ title }}
                </button>
              </div>
            </div>
            <div class="setting appearance motion-choice">
              <Waves :size="19" /><span
                ><strong>界面动效</strong
                ><small v-if="level === 'off' && motion !== 'off'">已跟随系统减少动态效果</small></span
              >
              <div class="switcher" v-liquid role="group" aria-label="界面动效">
                <button
                  v-for="(title, id) in levels"
                  :key="id"
                  :aria-pressed="motion === id"
                  @click="setMotion(id)"
                >
                  {{ title }}
                </button>
              </div>
            </div>
            <button class="setting" @click="openMemories">
              <BookMarked /><span><strong>长期记忆</strong>
              <small>{{ s.memories.length }} 条{{ pendingMemory ? ' · ' + pendingMemory + ' 条待确认' : '' }}</small></span>
              <ChevronRight />
            </button>
            <button class="setting" @click="openLibrary('mine')">
              <Search /><span><strong>对话与归属</strong><small>{{ s.paused ? '按标题查找' : '按标题查找，批量调整' }}</small></span
              ><ChevronRight />
            </button>
            <button v-if="!s.paused" class="setting" :disabled="busy || !!s.running.refresh" @click="refreshLocal">
              <RefreshCw :class="{ spin: !!s.running.refresh }" />
              <span
                ><strong>{{ s.running.refresh ? '正在读取…' : '刷新本机对话' }}</strong>
                <small>最近读取 · {{ moment(s.lastScan) }}</small>
              </span>
            </button>
            <button v-if="!s.mobile" class="setting" @click="open('link')">
              <Smartphone /><span
                ><strong>手机访问</strong
                ><small>{{
                  s.mobileEnabled ? '已允许指定手机访问' : '已关闭'
                }}</small></span
              ><ChevronRight />
            </button>
            <a v-else-if="phone ? phone.dual : s.peerUrl" class="setting" :href="phone ? 'zhiji://switch' : s.peerUrl"
              ><MonitorSmartphone /><span
                ><strong>切换到{{ s.device === 'laptop' ? '台式机' : '笔记本' }}</strong
                ><small>{{ phone ? '仅切换连接，不会同步数据' : '打开另一台电脑上的知己' }}</small></span
              ><ArrowUpRight
            /></a>
          </div>
          <div class="panel tools">
            <h2>分析与数据</h2>
            <button v-if="hasResearch" class="setting" :disabled="!desk.data" @click="showDesk('settings')">
              <Telescope /><span><strong>科研与待办</strong><small>自动整理、论文推荐、周报和提醒</small></span><ChevronRight />
            </button>
            <button v-if="!s.mobile && !s.paused" class="setting" @click="open('codex')">
              <MessagesSquare /><span
                ><strong>在 Codex 中继续</strong
                ><small>{{
                  s.analysisOptions.access.actions
                    ? '查看会话或交接任务'
                    : '查看已保留的知己会话'
                }}</small></span
              ><ArrowUpRight />
            </button>
            <button v-if="!s.paused" class="setting" @click="open('settings','高级设置')">
              <SlidersHorizontal /><span><strong>高级设置</strong>
                <small>分析模型、记忆与权限{{ s.mobile ? '' : '、归属规则' }}</small>
              </span><ChevronRight />
            </button>
            <div v-if="!s.paused" class="row spread setting">
              <Clock3 /><button class="schedule-link" title="设置分析频率和时间" @click="open('settings')">
                <strong>{{
                  !s.analysisOptions.access.history
                    ? '已暂停历史取材'
                    : s.prefs.enabled
                      ? frequency(s.analysisOptions.intervalDays) + ' ' + s.prefs.time + ' 分析'
                      : '已暂停自动分析'
                }}</strong>
                <small>最近一次 · {{ moment(s.days[0]?.ts) }}</small>
                <small v-if="s.prefs.enabled && s.analysisOptions.access.history && s.nextAnalysisDay > s.today">
                  下次分析 · {{ label(s.nextAnalysisDay) }} {{ s.prefs.time }}
                </small>
              </button>
              <button
                class="text-link"
                :disabled="analyzing"
                @click="s.analysisOptions.access.history ? open('confirm') : open('settings', '记忆与权限')"
              >
                {{ !s.analysisOptions.access.history ? '调整设置' : analyzing ? '分析中' : '手动分析' }}
              </button>
            </div>
            <div class="row setting">
              <NotebookTabs /><span
                ><strong>本地对话索引</strong
                ><small
                  >{{ num(s.stats.total) }} 条消息 · {{ s.search.ready ? '中文语义检索' : '关键词检索'
                  }}<br />已索引 {{ num(s.search.count) }} 条本人发言</small
                ></span
              >
            </div>
            <div class="privacy">
              <div class="row"><ShieldCheck :size="16" />关于隐私</div>
              仅检索本人对话。Codex 原生记忆可能包含共用账号的其他内容。
            </div>
          </div>
        </div>
      </div>
    </main>

    <Dialog v-if="shelf" :title="shelf === '日历' ? '对话日历' : '长期记忆'"
      :wide="shelf === '日历'" :class="{ 'date-shelf': shelf === '日历' }" @close="shelf = ''">
        <Calendar v-if="shelf === '日历'"
          :state="s"
          :date="calendarDate"
          @change="calendarDate = $event"
          @jump="jump"
          @fail="fail"
          @day="showDay"
          @report="open('report', $event)"
        />
        <div v-else class="entries">
          <p v-if="!s.analysisOptions.access.ownMemory" class="muted">已暂停使用知己记忆</p>
          <button class="panel entry-row" v-for="i in s.memories" :key="i.id" @click="record(i)">
            <div class="row">
              <span class="tag">{{
                i.replacedBy ? '已被取代' : i.feedback.vote === 'agree' ? '已确认' : i.feedback.vote === 'disagree' ? '已否认' : '待确认'
              }}</span><span class="sub">{{ label(i.date, true) }}</span
              ><ChevronRight class="push" />
            </div>
            <h3>{{ i.title }}</h3>
            <p>{{ i.feedback.note || i.lead }}</p>
          </button>
          <p v-if="!s.memories.length" class="panel empty">还没有长期记忆。</p>
        </div>
      <StatusIsland v-if="!modal && !target" :text="toast" :has-error="warning" />
    </Dialog>
    <SearchPanel
      v-if="finder"
      :state="s"
      :initial="initialSearch"
      @close="finder = false"
      @jump="jump"
      @detail="open"
      @destination="searchDestination"
      @fail="fail"
    >
      <StatusIsland v-if="!modal && !target && !currentTopic" :text="toast" :has-error="warning" />
    </SearchPanel>
    <Dialog
      v-if="modal"
      :key="modal"
      :title="panelNames[modal]"
      :back="finder || !!shelf"
      :wide="['history', 'sources', 'report'].includes(modal)"
      @close="close"
      @return="close"
    >
      <LetterPaper v-if="modal === 'letter' && openedLetter" :letter="openedLetter" :name="name" @jump="jump" />
      <template v-if="(modal === 'insight' || modal === 'memory') && currentItem">
        <div class="row detail-meta">
          <span class="tag">{{ currentItem.area }}</span><span class="sub"
            >{{ currentItem.kind || '记忆提议' }} · {{ label(currentItem.date, true) }}</span
          >
          <button
            v-if="modal === 'insight' && !s.paused"
            class="push icon-btn"
            @click="star(currentItem, $event)"
            :aria-pressed="!!currentItem.feedback.star"
            :disabled="busy"
            :aria-label="currentItem.feedback.star ? '取消收藏' : '收藏洞察'"
          >
            <Bookmark :fill="currentItem.feedback.star ? 'currentColor' : 'none'" />
          </button>
          <details v-if="modal === 'insight' && !s.paused" class="insight-menu" ref="menu">
            <summary class="icon-btn" aria-label="更多操作" title="更多操作"><Ellipsis :size="20" /></summary>
            <div class="menu-list">
              <button v-for="(text,k) in progressNames" :key="k" :disabled="busy"
                :aria-pressed="currentItem.feedback.status === k" @click="changeProgress(currentItem,k)">
                {{ currentItem.feedback.status === k ? '恢复提醒' : k === 'later' ? '七天后再聊' : text }}
                <Check v-if="currentItem.feedback.status === k" :size="15" />
              </button>
              <button @click="startNote"><PencilLine :size="15" />{{ currentItem.feedback.note ? '修改补充' : '补充想法' }}</button>
            </div>
          </details>
        </div>
        <h2 class="detail-title">{{ currentItem.title }}</h2>
        <small v-if="currentItem.feedback.status && currentItem.feedback.status !== 'later'" class="sub">{{ progressNames[currentItem.feedback.status] }}</small>
        <p class="detail">{{ currentItem.lead }}</p>
        <template v-if="modal === 'insight'">
          <p v-if="currentItem.reason" class="detail follow-paragraph">{{ currentItem.reason }}</p>
          <p v-if="currentItem.action" class="detail follow-paragraph">{{ currentItem.action }}</p>
          <p v-if="currentItem.feedback.status === 'later'" class="muted small">暂缓至 {{ moment(currentItem.feedback.until) }}</p>
          <button v-if="!s.paused || currentItem.talk.length" class="solid join-talk" @click="discuss(currentItem.id)">
            <MessagesSquare :size="16" />{{ s.paused ? '查看聊天' : currentItem.talk.length ? '接着聊' : '和知己聊聊' }}
          </button>
        </template>
        <div v-else class="memory-path">
          <small class="muted">最初形成于 {{ moment(currentItem.ts, true) }}</small>
          <p v-for="(change, i) in currentItem.feedback.changes" :key="i">
            <small class="muted">{{ moment(change.ts, true) }} · {{ change.vote === 'agree' ? '已确认' : change.vote === 'disagree' ? '已否认' : '已撤回确认' }}</small>
            {{ change.text }}
          </p>
          <button v-if="currentItem.replacedBy" class="text-link" @click="open('memory',currentItem.replacedBy)">
            这条记忆已停用，查看新记忆 <ArrowUpRight :size="15" />
          </button>
          <template v-else-if="currentItem.feedback.vote === 'agree' && earlierMemories.length">
            <label>替代哪条旧记忆
              <select :disabled="s.paused || busy" :value="currentItem.feedback.replaces || ''"
                @change="mark(currentItem, {replaces: ($event.target as HTMLSelectElement).value}, '已更新记忆关系')">
                <option value="">不替代</option>
                <option v-for="old in earlierMemories" :key="old.id" :value="old.id">{{ old.title }}</option>
              </select>
            </label>
            <button class="text-link" v-if="currentItem.feedback.replaces" @click="open('memory',currentItem.feedback.replaces)">查看被替代的记忆 <ArrowUpRight :size="15" /></button>
          </template>
          <small v-if="!s.analysisOptions.access.ownMemory" class="muted">当前已暂停使用知己的长期记忆。</small>
        </div>
        <h3 class="section-label">原话</h3>
        <Sources :refs="currentItem.refs" @open="jump" />
        <div class="response" v-if="!currentItem.replacedBy">
          <div v-if="!s.paused" class="row wrap">
            <button
              class="chip"
              :class="{ picked: currentItem.feedback.vote === 'agree' }"
              @click="
                mark(
                  currentItem,
                  { vote: currentItem.feedback.vote === 'agree' ? '' : 'agree' },
                  '判断已更新',
                )
              "
            >
              <ThumbsUp :size="15" />{{ modal === 'insight' ? '有帮助' : '确认记住' }}
            </button>
            <button
              class="chip"
              :class="{ picked: currentItem.feedback.vote === 'disagree' }"
              @click="
                mark(
                  currentItem,
                  { vote: currentItem.feedback.vote === 'disagree' ? '' : 'disagree' },
                  '判断已更新',
                )
              "
            >
              <ThumbsDown :size="15" />{{ modal === 'insight' ? '不同意' : '不准确' }}
            </button>
            <button v-if="modal === 'memory'" class="chip" @click="editNote = !editNote">
              <PencilLine :size="15" />{{
                currentItem.feedback.note ? '修改补充' : '更正'
              }}
            </button>
          </div>
          <p v-if="currentItem.feedback.note && !editNote" class="written">{{ currentItem.feedback.note }}</p>
          <template v-if="editNote && !s.paused">
            <textarea
              ref="noteInput"
              v-model="feedbackText"
              rows="3"
              maxlength="1200"
              :placeholder="modal === 'memory' ? '希望知己记住的准确表述…' : '哪里说得不对，或你想补充什么？'"
            ></textarea>
            <div class="actions">
            <button class="plain" @click="editNote = false; feedbackText = currentItem.feedback.note || ''">取消</button>
            <button
              class="solid"
              :disabled="busy || (modal === 'memory' && !feedbackText.trim())"
              @click="
                mark(
                  currentItem,
                  { note: feedbackText.trim(), ...(modal === 'memory' ? { vote: 'agree' } : {}) },
                  '已保存',
                )
              "
            >
              {{ modal === 'memory' ? '更正并记住' : '保存补充' }}
            </button>
            </div>
          </template>
        </div>
      </template>
      <template v-if="modal === 'question' && currentQuestion">
        <span class="sub">{{ label(currentQuestion.date, true) }}</span>
        <h2 class="detail-title">{{ currentQuestion.prompt }}</h2>
        <p class="muted">{{ currentQuestion.hint }}</p>
        <p v-if="s.paused" class="written">{{ currentQuestion.answer?.text || '还没有回答。' }}</p>
        <textarea v-else
          rows="5"
          v-model="modalDraft"
          aria-label="我的回答"
          placeholder="我的回答…"
          maxlength="4000"
          :disabled="busy"
          @keydown.ctrl.enter.prevent="!$event.isComposing && respond(currentQuestion, false)"
        ></textarea>
        <div v-if="!s.paused" class="row spread">
          <span class="sub"
            >{{ hasDraft(currentQuestion) ? '本页草稿 · ' : '' }}{{ modalDraft.length }} / 4000</span
          ><button
            class="solid"
            :disabled="!modalDraft.trim() || busy"
            @click="respond(currentQuestion, false)"
          >
            保存回答 <Check :size="16" />
          </button>
        </div>
        <button
          class="text-link join-talk"
          v-if="(!s.paused && currentQuestion.answer?.text) || currentQuestion.talk.length"
          @click="discuss(currentQuestion.id)"
        >
          <MessagesSquare :size="16" />{{ s.paused ? '查看聊天' : currentQuestion.talk.length ? '接着聊' : '聊聊我保存的回答' }}
        </button>
        <h3 class="section-label">提问依据</h3>
        <Sources :refs="currentQuestion.refs" @open="jump" />
      </template>
      <template v-if="modal === 'report' && openedReport">
        <div class="row spread">
          <span class="kicker">{{ openedReport.start }} — {{ openedReport.end }}</span
          ><a :href="'/api/export/' + openedReport.period" class="text-link"
            ><Download :size="16" />导出 HTML</a
          >
        </div>
        <div class="letter-cover">
          <Landscape /><span>{{ openedReport.period.length === 4 ? '年度回忆录' : '月度回顾' }}</span>
          <h2 class="detail-title">{{ openedReport.title }}</h2>
        </div>
        <p class="detail">{{ openedReport.lead }}</p>
        <section v-for="block in openedReport.sections" :key="block.title" class="report-block">
          <h3>{{ block.title }}</h3>
          <p class="detail">{{ block.lead }}</p>
          <details>
            <summary>查看 {{ block.refs.length }} 处依据</summary>
            <Sources :refs="block.refs" @open="jump" />
          </details>
        </section>
      </template>
      <template v-if="modal === 'newreport'">
        <div class="tabs" v-liquid>
          <button
            v-for="x in ['月度', '年度']"
            :key="x"
            :class="{ active: dateMode === x }"
            @click="periodMode(x)"
          >
            {{ x }}回顾
          </button>
        </div>
        <input
          v-if="dateMode === '月度'"
          aria-label="月份"
          type="month"
          v-model="asOf"
          :max="s.today.slice(0, 7)"
        />
        <select v-else v-model="asOf" aria-label="年份">
          <option
            v-for="i in s.stats.since
              ? Math.max(1, now.getFullYear() - stamp(s.stats.since).getFullYear() + 1)
              : 1"
            :key="i"
          >
            {{ now.getFullYear() + 1 - i }}
          </option>
        </select>
        <p class="muted">
          用 Codex 分析这段时间的对话片段，生成可离线保存的私人回顾。若已有同期报告，会用新版替换。
        </p>
        <div class="override">
          <div class="row spread">
            <strong>本次使用</strong><small class="sub">仅这一次，不更改默认设置</small>
          </div>
          <ModelPicker v-model="choice" label="本次分析" :catalog="catalog" :loading="modelsLoading" />
          <button v-if="modelIssue" class="text-link" @click="loadModels">未能读取可用模型，点此重试</button>
        </div>
        <button class="solid" :disabled="analyzing || !asOf || mismatch(choice, catalog)" @click="run(asOf)">
          开始生成 <ArrowRight :size="16" />
        </button>
      </template>
      <template v-if="modal === 'confirm'">
        <p class="detail">
          将通过当前 Codex
          登录重新分析本人对话，使用一次模型调用。新内容会展示在「今天」，你保存的回答和反馈仍可回看。
        </p>
        <div class="override">
          <div class="row spread">
            <strong>本次使用</strong><small class="sub">仅这一次，不更改默认设置</small>
          </div>
          <ModelPicker v-model="choice" label="本次分析" :catalog="catalog" :loading="modelsLoading" />
          <button v-if="modelIssue" class="text-link" @click="loadModels">未能读取可用模型，点此重试</button>
        </div>
        <button class="solid" @click="run()" :disabled="analyzing || mismatch(choice, catalog)">
          开始分析 <ArrowRight :size="16" />
        </button>
      </template>
      <template v-if="modal === 'link'">
        <label class="setting split phone-switch">
          <span
            ><strong>允许指定手机访问</strong>
            <small>关闭后立即停止手机访问，并解除安卓独立连接的授权。</small></span
          >
          <input
            type="checkbox"
            class="switch"
            :checked="s.mobileEnabled"
            :disabled="busy || !s.remoteUrl"
            @click.prevent="togglePhone"
          />
        </label>
        <MobileClient v-if="s.mobileEnabled && s.mobileReady && !s.mobile" />
        <div class="phone-card" v-if="phoneLink">
          <img :src="phoneLink.qr" alt="本机固定访问地址二维码" width="172" height="172" />
          <div>
            <p class="sub">{{ s.deviceName }} · 手机网页</p>
            <p class="phone-address">{{ phoneLink.url }}</p>
            <button class="text-link" @click="copyLink"><Copy :size="15" />复制链接</button>
          </div>
        </div>
        <p class="muted" v-if="!s.remoteUrl">还没有配置本机的 Tailscale 地址。</p>
        <p class="muted" v-else-if="!s.mobileEnabled">开启后，手机可用上面的固定链接直接访问。</p>
        <p class="muted" v-else-if="!s.mobileReady">正在等待电脑连接 Tailscale。</p>
        <p class="muted" v-else>
          使用网页时，在手机上连接 Tailscale，再扫码或打开链接。独立连接无需开启手机系统 VPN。
        </p>
        <div class="privacy">两台电脑分别授权。使用时请让对应电脑上的知己保持运行。</div>
      </template>
      <template v-if="modal === 'codex' && !s.mobile">
        <template v-if="s.analysisOptions.access.actions">
          <h2>交给 Codex 执行</h2>
          <p class="muted">只传你在这里写下的任务。到 Codex 确认工作目录并发送，按它的权限执行。</p>
          <textarea
            rows="3"
            v-model="taskText"
            aria-label="交给 Codex 的任务"
            placeholder="想让 Codex 做什么？"
            maxlength="4000"
          />
          <button class="solid" :disabled="!taskText.trim() || busy" @click="codexOpen(taskText.trim())">
            在 Codex 打开草稿<ArrowUpRight :size="16" />
          </button>
        </template>
        <h3 class="section-label">最近保留的会话</h3>
        <p v-if="loadingSessions" class="muted">正在读取…</p>
        <p v-else-if="!codexSessions.length" class="muted">
          {{
            s.analysisOptions.access.keepThreads
              ? '下一次分析、回顾或聊天完成后，会话会出现在这里。'
              : '开启保留会话后，可在这里打开后续的分析和讨论。'
          }}
        </p>
        <button
          v-for="row in codexSessions"
          :key="row.id"
          class="setting"
          @click="codexOpen('', row.id)"
          :disabled="busy"
        >
          <MessagesSquare /><span
            ><strong>{{ row.title }}</strong></span
          ><ArrowUpRight />
        </button>
        <button class="text-link join-talk" @click="open('settings', '记忆与权限')">
          <SlidersHorizontal :size="16" />调整记忆与权限
        </button>
      </template>
      <Preferences
        v-if="modal === 'settings'"
        :initial="settingsTab"
        :state="s"
        :busy="busy"
        :catalog="catalog"
        :loading="modelsLoading"
        :issue="modelIssue"
        @refresh="loadModels"
        @fail="fail"
        @rules-saved="notify('归属规则已保存')"
        @pause="pauseDevice"
        @save="submit('prefs', $event, close, '设置已保存')"
      />
      <template v-if="modal === 'history'">
        <div class="tabs" v-liquid>
          <button
            v-for="(desc, t) in owners"
            :key="t"
            :class="{ active: ownership === t }"
            @click="ownership = t"
          >
            {{ desc }} {{ profiles.filter((x) => x.owner === t).length }}
          </button>
        </div>
        <Rules v-if="ownership === 'unknown'" :threads="profiles" pending
          @fail="fail"
          @pick="ids => { query = ''; picks = ids }" />
        <label class="search"
          ><Search :size="17" /><input
            v-model="query"
            placeholder="搜索对话标题"
            aria-label="搜索对话标题" /><button
            v-if="ownership === 'mine'"
            class="text-link"
            @click.prevent="openFinder(query)"
          >
            搜全文 <ArrowUpRight :size="14" /></button
        ></label>
        <p class="muted small">
          {{
            s.paused ? '暂停期间只能查看，恢复后可调整对话归属。' : ownership === 'mine'
              ? '只从本人对话中检索。勾选可批量移出，原有洞察会随依据一起撤下。'
              : '本机仅显示标题，待确认和其他人的对话不进入分析。确认是本人的，再移到「我的」。'
          }}
        </p>
        <div v-if="picks.length" class="actions row wrap">
          <button class="plain" @click="picks = []">取消 {{ picks.length }} 项</button>
          <template v-for="(desc, t) in owners" :key="t"
            ><button v-if="t !== ownership" class="chip" :disabled="busy" @click="reassignment = t">
              移至{{ desc }}
            </button></template
          >
        </div>
        <div class="library">
          <div v-for="t in listing" :key="t.id" class="library-row">
            <input
              type="checkbox"
              :disabled="s.paused"
              :aria-label="'勾选' + t.title"
              :checked="picks.includes(t.id)"
              @change="select(t.id)"
            />
            <button class="row" @click="review(t)">
              <span
                ><strong>{{ t.title }}</strong
                ><small
                  >{{ moment(t.updated) }} · {{ t.reason }}{{ t.archived ? ' · 已归档' : '' }}</small
                ></span
              >
              <ChevronRight v-if="t.owner === 'mine' && !picks.length" class="push" :size="16" />
            </button>
          </div>
          <p v-if="!listing.length" class="muted">这里暂无匹配的对话。</p>
        </div>
      </template>
      <template v-if="modal === 'sources'">
        <p class="sub">
          这里列出本期洞察、问题和记忆直接引用的 {{ daySources.length }} 条原话。点击可读前后文。
        </p>
        <Sources :refs="daySources" @open="jump" />
      </template>
      <StatusIsland v-if="!target && !currentTopic" :text="toast" :has-error="warning" />
    </Dialog>
    <Talk
      v-if="currentTopic"
      :key="currentTopic.id"
      :item="currentTopic"
      :paused="s.paused"
      :term="discussionTerm"
      :history="s.analysisOptions.access.history"
      :handoff="!s.mobile && s.analysisOptions.access.actions"
      @handover="codexOpen($event)"
      :back="!!modal || finder"
      :status="s.talkStatus"
      :busy="starting || !!s.running.talk"
      :pending="pendingTurn?.id === currentTopic.id ? pendingTurn.text : ''"
      @send="talk"
      @temporary="temporaryTopic = $event.slice(0, 300)"
      @remove="confirmRemoval"
      @jump="jump"
      @close="discussionId = ''"
    >
      <StatusIsland v-if="!target" :text="toast" :has-error="warning" />
    </Talk>
    <TemporaryTalk v-if="temporaryTopic !== null && !s.paused" :topic="temporaryTopic"
      @close="temporaryTopic = null" @denied="denyAccess" />
    <Dialog v-if="removing.length" title="删除聊天" class="remove-chat"
      @close="!busy && (removing = [])">
      <h3>删除所选的 {{ selectedTopics.length }} 段聊天，共 {{ removing.length }} 轮？</h3>
      <p class="muted">知己会删除这些问答。手动同步后，另一台电脑也会收到删除记录。Codex 会话不受影响。</p>
      <label v-if="linkedAnswers.length" class="row">
        <input type="checkbox" v-model="eraseAnswers" :disabled="busy" />
        同时删除关联的 {{ linkedAnswers.length }} 条回答
      </label>
      <p v-if="deleteError" class="notice" role="alert">{{ deleteError }}</p>
      <div class="actions">
        <button class="border-btn" :disabled="busy" @click="removing = []">取消</button>
        <button class="solid remove-yes" :disabled="busy" @click="removeTurns">{{ busy ? '删除中…' : '确认删除' }}</button>
      </div>
    </Dialog>
    <Dialog v-if="reassignment" title="确认归属" @close="reassignment = ''">
      <h3>将选中的 {{ picks.length }} 个对话移至「{{ owners[reassignment] }}」？</h3>
      <p class="muted">{{ reassignment === 'mine' ? '确认后，本机可用的本人对话会参与检索和分析。' :
        ownership === 'mine' ? '将撤下关联的洞察、回答、讨论、记忆、进展和来信。移回后不能自动恢复这些记录。' : '不会将所选对话用于分析。' }}</p>
      <div class="actions"><button class="border-btn" @click="reassignment = ''">取消</button>
        <button class="solid" :disabled="busy" @click="assign(reassignment)">确认移动</button></div>
    </Dialog>
    <Reader
      v-if="target"
      :target="target"
      :term="highlight"
      :back="!!modal || finder || !!shelf || !!currentTopic"
      @close="target = undefined"
      @fail="readerFail"
      @notify="notify"
    >
      <StatusIsland :text="toast" :has-error="warning" />
    </Reader>
    <StatusIsland
      v-if="!modal && !target && !shelf && !finder && !currentTopic"
      :text="toast"
      :task="activity"
      :has-error="!!toast && warning"
    />
  </template>
</template>

<style scoped>
.schedule-link { flex: 1; text-align: left; }
.schedule-link:hover strong { color: var(--teal); }
.schedule-link small { display: block; }
.pause-banner {
  margin-top: 20px;
  padding: 9px 16px;
  border: 1px solid var(--tint-deep);
  border-radius: 15px;
  color: var(--teal);
  background: var(--tint);
  font-size: 14px;
  gap: 8px;
}
.pause-banner button { flex-shrink: 0; }
.mail-dot { width: 6px; height: 6px; background:var(--sun); border-radius:50%; }
.detail-meta .sub { min-width:0; }
.insight-menu { position:relative; }
.insight-menu summary { list-style:none; cursor:pointer; }
.insight-menu summary::-webkit-details-marker { display:none; }
.insight-menu[open] summary { color:var(--teal); background:var(--tint); }
.menu-list {
  position:absolute; z-index:5; right:0; top:calc(100% + 5px); width:164px; padding:6px;
  background:var(--surface); border:1px solid var(--rule); border-radius:15px; box-shadow:0 8px 28px #0c292427;
}
.menu-list button { display:flex; align-items:center; gap:8px; width:100%; border-radius:10px; padding:10px 12px; font-size:14px; }
.menu-list button:hover, .menu-list button:focus-visible { background:var(--soft); }
.menu-list button[aria-pressed=true] { color:var(--teal); }
.menu-list button:last-child { margin-top:3px; border-top:1px solid var(--rule); color:var(--teal); }
.growth-tools { gap:6px; }
.growth-tools button { padding:9px 13px; }
@media(min-width:761px){ dialog.date-shelf { width:min(940px,94vw); } }
@media(max-width:760px){
  .growth-tools button { font-size:13px; min-height:36px; padding:7px 10px; gap:5px; }
  .growth .page-head { grid-template-columns:minmax(0,1fr) auto; }
  .growth > .tabs { justify-content:space-between; width:100%; margin-left:0; }
  .growth > .tabs button { flex:1; justify-content:center; }
}
.memory-path { display:grid; gap:12px; margin-top:14px; }
.memory-path p { border-left:2px solid var(--tint-deep); padding:4px 14px; }
.memory-path small { display:block; }
.memory-path select { width:100%; margin-top:7px; }
.follow-paragraph {
  margin-top: 13px;
}
.join-talk {
  margin-top: 18px;
}
@media (max-width: 410px) {
  .growth > .tabs {
    gap: 0;
  }
  .growth > .tabs button {
    font-size: 13px;
    padding: 7px 9px;
  }
}
.override {
  margin: 18px 0 20px;
  border-top: 1px solid var(--rule);
  padding-top: 16px;
}
.override strong {
  white-space: nowrap;
  font-size: 15px;
}
.override small {
  font-size: 12px;
}
</style>
