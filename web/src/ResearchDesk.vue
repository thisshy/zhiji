<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Check, ChevronRight, ArrowRight, Plus, BookOpenText, Telescope, Circle, CircleCheck, Search, Pin, RefreshCw, Trash2, CalendarClock, NotebookPen, ListChecks, Lightbulb, SlidersHorizontal, FileText, Sparkles, Bookmark, PenLine, ArrowUpRight } from 'lucide-vue-next'
import { api, moment, type Ref as Evidence, type View } from './model'
import { all, byId, compare, currentWeek, dayKey, desk, loadDesk, make, message, names, projects, record, sections, show, tabFor, when, type Entry, type Job, type Panel, type Tab } from './research'
import DailyBrief from './DailyBrief.vue'
import DeskEditor from './DeskEditor.vue'
import DeskDetail from './DeskDetail.vue'
import DeskOptions from './DeskOptions.vue'
import Dialog from './Dialog.vue'
import './research.css'

const props = defineProps<{ state: View; active: boolean }>()
const emit = defineEmits<{ notify: [message: string, problem?: boolean]; refresh: []; go: []; jump:[ref:Evidence] }>()
const query = ref('')
const filter = ref('active')
const link = ref('')
const mergeTarget = ref('')
const previous = ref(false)
const icons = { project: Telescope, task: ListChecks, paper: BookOpenText, note: NotebookPen, weekly: FileText, idea: Lightbulb }
const empty = {
  project:'在项目里保留每次重要的决定、试过的弯路和下一步。可以从本人的对话整理，也可以自己建一个。',
  paper:'根据项目和关键词筛选近期论文。也可以输入 arXiv、INSPIRE 编号或 DOI 加入待读。',
  task:'试试在随手记里写下时间和要做的事。知己也会从本人的对话中整理明确的计划。',
  note:'随手记下一个问题、一句灵感或一条备忘。关联项目后，在项目里也能找到。',
  weekly:'把一周里完成的工作、卡住的问题和下周想法整理成一份可以修改、复制的周报。',
}
const captions = { project: '在研', paper: '待读', task: '待完成', note: '全部笔记', weekly: '近期' }
const primary = { project:'新建项目', paper:'添加论文', task:'添加待办', note:'随手记', weekly:'生成周报' }
const compact = { project:'项目', paper:'论文', task:'待办', note:'笔记', weekly:'周报' }
const title = computed(() => {
  const current = record.value?.kind || desk.kind
  return { '': '', detail: names[current] + '详情', edit: (record.value?'编辑':'添加') + names[current],
    settings:'科研与待办', delete:'删除' + names[current], quick:'随手记', source:'取材目录', merge:'合并项目',
    week:'生成科研周报', brief:'今日简报' }[desk.panel]
})
const selectedJob = computed<Job>(() => desk.tab === 'paper' ? 'papers' : desk.tab === 'weekly' ? 'weekly' : 'organize')
const info = computed(() => desk.data?.jobs[selectedJob.value])
const activeJob = computed(() => !!props.state.running.research || !!desk.job)
const summary = computed(() => {
  if (props.state.paused) return props.state.deviceName + '已暂停，可查看已有内容。'
  if (activeJob.value) return desk.job === 'weekly' ? '正在整理周报…' : desk.job === 'papers' ? '正在筛选近期论文…' : '知己正在整理，请稍候…'
  if (info.value?.message) return moment(info.value.at) + ' · ' + info.value.message
  if (desk.tab === 'paper') return 'arXiv 与 INSPIRE · 按研究方向和项目匹配'
  if (desk.tab === 'weekly') return desk.data?.options.autoWeekly ? '每周一整理上周进展' : '按需生成'
  return desk.data?.options.autoOrganize && props.state.prefs.enabled && props.state.analysisOptions.access.history
    ? '跟随日常分析整理本人对话' : '自动整理已暂停'
})
const available = computed(() => all.value.filter(row => tabFor(row.kind) === desk.tab))
const statuses = computed(() => [
  ['active', captions[desk.tab]],
  ...(desk.tab === 'task' ? [['done','已完成']] : []),
  ['archived',desk.tab === 'paper' ? '已读' : '已归档'],
])
const rows = computed(() => {
  const words = query.value.trim().toLowerCase().split(/\s+/)
  return available.value.filter(r => {
    if (r.status !== filter.value || link.value && r.project !== link.value) return false
    const searchable = [r.title,r.body,r.keywords,r.next,r.progress,r.failures,r.questions,r.decisions,r.person,r.authors,
      r.citation,r.paperKey,r.method,r.bucket,r.advice,byId(r.project)?.title].join(' ').toLowerCase()
    return words.every(word => searchable.includes(word))
  }).sort(compare)
})
function reset() { query.value=''; filter.value='active'; link.value='' }
function go(tab:Tab) {
  show('')
  desk.tab=tab
  reset()
  if (!props.active) emit('go')
}
function add() {
  if (desk.tab==='weekly') show('week')
  else if (desk.tab==='note') show('quick')
  else make(desk.tab,link.value)
}
function dismiss() {
  if (!desk.pending) show('')
}
function back() {
  if (!desk.pending) show(desk.back, desk.back==='detail' ? record.value : undefined)
}
async function submit(path:string, input:object) {
  if (desk.pending || props.state.paused) return
  desk.pending=true
  desk.problem=''
  const panel=desk.panel
  try {
    const result = await api<Entry>('research/'+path,input)
    const quick = panel==='quick'
    if (path==='source') {
      await loadDesk()
      show('detail',record.value)
      return
    }
    if (path==='run') {
      desk.job=(input as {name:Job}).name
      if (desk.job==='weekly') reset()
      show('')
      emit('refresh')
      return
    }
    const action=(input as {action?:string}).action
    const stay = panel==='detail' && ['pin','dismiss','later'].includes(action || '')
    if (!stay) show('')
    await loadDesk()
    if (path==='change') {
      const notices: Record<string,string> = { done:'已完成', archive:'已收起', resume:'已恢复', delete:'已删除', merge:'项目已合并', later:'已延期至 ' + when(result.due) }
      if (action && notices[action]) emit('notify',notices[action])
      return
    }
    if (path==='settings') {emit('notify',props.state.deviceName+'设置已保存');return}
    if (!quick && props.active) {
      desk.tab=tabFor(result.kind)
      reset()
      filter.value=result.status
    }
    if (panel==='edit' && (result.kind==='project' || result.kind==='weekly')) show('detail',result)
    emit('notify',quick ? '已记入' + names[result.kind] + (result.remind?' · '+when(result.remind)+' 提醒':'') : '已保存')
  } catch(e) {
    if (desk.panel) desk.problem=message(e)
    else emit('notify',message(e),true)
  } finally { desk.pending=false }
}
function act(r: Entry, action:string) {
  submit('change',{id:r.id,version:r.version,action,target:action==='merge'?mergeTarget.value:''})
}
watch(() => desk.tab,reset)
watch(() => desk.panel, () => {
  mergeTarget.value=''
  previous.value=false
})
watch(() => props.state.paused, paused => {
  if (paused && !['detail','brief'].includes(desk.panel)) show('')
})
watch(() => props.state, async () => {
  const job=desk.job
  await loadDesk()
  if (job && !props.state.running.research && desk.job === job) {
    desk.job=''
    const state=desk.data?.jobs[job]
    if (state) emit('notify',state.message, state.status==='error')
  }
}, {immediate:true})
const weekText=computed(() => {
  const week = new Date(props.state.today+'T12:00')
  week.setDate(week.getDate()-(week.getDay()+6)%7-(previous.value?7:0))
  const start=dayKey(week)
  week.setDate(week.getDate()+6)
  const end=previous.value?dayKey(week):props.state.today
  return { start, end, exists: all.value.some(r=>r.start===start && r.kind==='weekly') }
})
</script>
<template>
  <div class="page research-page" v-if="active">
    <header class="page-head">
      <div>
        <h1>科研</h1>
        <p>{{ projects.length }} 个在研项目<span class="sep">·</span>{{ all.filter(r => r.kind === 'task' && r.status==='active').length }} 项待办</p>
      </div>
      <div class="row wrap desk-create">
        <button class="icon-btn" aria-label="科研与待办设置" title="科研与待办设置" @click="show('settings')"><SlidersHorizontal :size="19" /></button>
        <button v-if="!state.paused && desk.tab!=='note'" class="border-btn" @click="show('quick')"><PenLine :size="16" />随手记</button>
        <button v-if="!state.paused" class="solid" @click="add" :disabled="desk.tab==='weekly' && activeJob">
          <Plus :size="17" />{{ primary[desk.tab] }}
        </button>
      </div>
    </header>
    <div class="desk-head">
      <div class="tabs" v-liquid>
        <button v-for="(label,key) in sections" :key="key" :class="{active:desk.tab===key}" :aria-pressed="desk.tab===key"
          :aria-label="label" @click="go(key)"><component :is="icons[key]" :size="16" /><span>{{ label }}</span><span class="short-name">{{ compact[key] }}</span></button>
      </div>
      <label class="search"><Search/><input v-model="query" type="search" placeholder="搜索当前列表" aria-label="搜索当前列表" /></label>
    </div>
    <button v-if="desk.loadError" class="notice" @click="loadDesk()">{{ desk.loadError }} 点击重试</button>
    <section v-else-if="desk.data" class="desk-list" v-fold="Object.keys(sections).indexOf(desk.tab)">
      <div class="row spread wrap desk-filter">
        <div class="row wrap">
          <button class="desk-filter-link" v-for="[key,label] in statuses" :key="key"
            :aria-pressed="key===filter" @click="filter=key">{{ label }} <small>{{ available.filter(r=>r.status===key).length }}</small></button>
          <select v-if="!['project','weekly'].includes(desk.tab) && projects.length" aria-label="按项目筛选" v-model="link">
            <option value="">全部项目</option>
            <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.title }}</option>
          </select>
        </div>
        <button v-if="!state.paused && desk.tab!=='weekly'" class="text-link" :disabled="activeJob || desk.pending || (selectedJob==='organize' && !state.analysisOptions.access.history)"
          @click="submit('run',{name:selectedJob})">
          <RefreshCw :size="15" :class="{spin:activeJob}" />{{ selectedJob==='papers'?'找新论文':'整理项目和待办' }}
        </button>
      </div>
      <p v-if="filter==='active'" class="desk-summary" :class="{'desk-danger':!activeJob && info?.status==='error'}" role="status">
        <Sparkles :size="14" />{{ summary }}
      </p>
      <div class="desk-grid" v-if="rows.length" :class="{stack:desk.tab!=='project' && desk.tab!=='note'}">
        <article v-for="(row,index) in rows" :key="row.id" class="panel desk-card" :class="['desk-'+row.kind, { featured:row.kind==='project' && index===0 && row.status==='active'}]">
          <div class="row desk-meta">
            <button class="desk-check" v-if="row.kind==='task' && !state.paused" :disabled="desk.pending"
              :aria-label="(row.status==='active'?'完成':'恢复')+row.title" @click="act(row,row.status==='active'?'done':'resume')">
              <CircleCheck v-if="row.status==='done'" :size="21" /><Circle v-else :size="21" />
            </button>
            <component v-else :is="icons[row.kind]" :size="17" />
            <span v-if="row.kind==='weekly'">{{ row.start }} — {{ row.end }}</span>
            <span v-else-if="row.kind==='paper'">{{ [row.source,row.published,row.bucket].filter(Boolean).join(' · ') || '手动添加' }}</span>
            <span v-else-if="row.kind==='task'" class="row wrap">
              <b v-if="row.suggestDone">是否已完成？</b>
              <b v-if="row.priority==='high'">重要</b>
              <span :class="{'desk-danger':row.status==='active' && row.due && row.due.slice(0,10)<state.today}">{{ when(row.due, state.today) || '未设截止时间' }}</span>
              <span v-if="row.remind" :title="row.remind.replace('T',' ')+' 提醒'"><CalendarClock :size="15" /></span>
              <span v-if="row.person">{{ row.person }}</span>
            </span>
            <span v-else>{{ row.kind==='project' ? (row.origin==='auto'?'知己整理':'自己建立') : names[row.kind] }} · {{ moment(row.ts) }}</span>
            <span class="desk-project-tag" v-if="byId(row.project)">{{ byId(row.project)?.title }}</span>
            <Pin v-if="row.pinned" :size="14" />
            <span class="push"></span>
            <button v-if="row.kind==='paper' && !state.paused" class="icon-btn" :title="row.pinned?'取消置顶':'置顶'" @click="act(row,'pin')">
              <Bookmark :size="16" :fill="row.pinned?'currentColor':'none'" /></button>
            <button v-if="!state.paused" class="icon-btn desk-trash" :aria-label="'删除'+row.title" title="删除" @click="show('delete',row)">
              <Trash2 :size="16" />
            </button>
          </div>
          <button class="desk-open" @click="show('detail',row)">
            <span class="desk-name" :class="{crossed:row.status==='done'}">{{ row.title }}</span>
            <span v-if="row.kind==='paper' && row.authors" class="desk-byline">{{ row.authors }}</span>
            <span class="desk-excerpt clamp" v-if="row.kind!=='task' && (row.why || row.progress || row.body) && row.body!==row.title">
              {{ row.why || row.progress || row.body }}
            </span>
            <span v-if="row.kind==='project'" class="desk-next">
              <span v-if="row.next || row.questions" class="clamp"><b>{{ row.next ? '下一步' : '待解决' }}</b>　{{ row.next || row.questions }}</span>
              <span v-else>查看项目</span>
              <ArrowRight :size="17"/>
            </span>
            <ChevronRight v-else class="desk-go" :size="16"/>
          </button>
        </article>
      </div>
      <div v-else class="panel desk-empty">
        <span class="desk-symbol"><component :is="icons[desk.tab]" :size="26" /></span>
        <h2>{{ query || link ? '没有匹配的内容' : filter!=='active'? '这里还没有记录' : '还没有' + sections[desk.tab] }}</h2>
        <button v-if="query || link" class="text-link" @click="reset">清除筛选</button>
        <template v-else-if="filter==='active'">
          <p>{{ empty[desk.tab] }}</p>
          <div class="row wrap" v-if="!state.paused">
            <button class="text-link" v-if="desk.tab==='note'" @click="make('idea',link)">新建灵感 <ArrowUpRight :size="15"/></button>
            <button class="text-link" @click="add">{{ primary[desk.tab] }} <ArrowRight :size="15" /></button>
          </div>
        </template>
      </div>
    </section>
  </div>

  <Dialog v-if="desk.panel && desk.data" :key="desk.panel+desk.id" :locked="desk.pending"
    :title="title" :wide="desk.panel==='detail' || (desk.panel==='edit' && record?.kind==='weekly')" :back="!!desk.back"
    @return="back" @close="dismiss">
    <div class="desk-dialog">
      <DailyBrief v-if="desk.panel==='brief'" :state="state" full @go="go" />
      <DeskEditor v-else-if="desk.panel==='edit' || desk.panel==='quick'" :mobile="state.mobile" @submit="submit" />
      <DeskOptions v-else-if="(!state.mobile && desk.panel==='source') || desk.panel==='settings'" :state="state" @submit="submit" />
      <form v-else-if="desk.panel==='week'" class="desk-form" @submit.prevent="submit('run',{name:'weekly',previous})">
        <label>时间范围<select v-model="previous"><option :value="false">本周至今</option><option :value="true">上周</option></select></label>
        <p>{{ weekText.start }} — {{ weekText.end }}</p>
        <p v-if="weekText.exists" class="desk-danger">该周已有周报，重新生成将替换现有正文，包括手工修改。</p>
        <p v-else class="desk-muted">整理本周成果、遇到的问题和下周计划。只供你查看，不会自动发给他人。</p>
        <button class="solid push" :disabled="activeJob || desk.pending">{{ weekText.exists?'确认替换并生成':'生成周报' }}</button>
      </form>
      <template v-else-if="record">
        <DeskDetail v-if="desk.panel==='detail'" :row="record" :mobile="state.mobile" :paused="state.paused" @jump="emit('jump',$event)"
          @action="act(record!,$event)" @add="make($event,record?.id)" />
        <form v-else-if="desk.panel==='merge'" class="desk-form" @submit.prevent="act(record,'merge')">
          <label>把「{{ record.title }}」并入
            <select required v-model="mergeTarget"><option value="">选择一个项目</option>
              <option v-for="p in projects.filter(p=>p.id!==record?.id)" :key="p.id" :value="p.id">{{ p.title }}</option>
            </select>
          </label>
          <p class="desk-muted">保留两边的进展和关联记录，之后按同一个项目整理。合并后无法自动拆分。</p>
          <button class="solid push" :disabled="desk.pending || !mergeTarget">确认合并</button>
        </form>
        <div v-else-if="desk.panel==='delete'" class="desk-form">
          <h3>删除「{{ record.title }}」？</h3>
          <p v-if="record.kind==='project'" class="desk-muted">移除项目卡片并解除关联，保留待办、笔记、论文、原始对话和文件。以后不会从原话重复建档。手动添加同名项目可以重新跟踪。</p>
          <p v-else-if="record.kind==='paper'" class="desk-muted">不会再自动推荐这篇论文。以后仍可手动导入。</p>
          <p v-else-if="record.kind==='weekly'" class="desk-muted">本期周报将被删除，原始记录保留。以后可手动生成。</p>
          <p v-else class="desk-muted">删除后不再从同一批原话中添加这条记录，原始聊天和关联项目保留。</p>
          <div class="row push">
            <button class="border-btn" @click="back">取消</button>
            <button class="solid desk-confirm" :disabled="desk.pending" @click="act(record,'delete')">确认删除</button>
          </div>
        </div>
      </template>
      <p v-if="desk.problem" class="desk-problem" role="alert">{{ desk.problem }}</p>
    </div>
  </Dialog>
</template>
