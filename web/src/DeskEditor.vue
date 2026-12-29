<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { AudioLines, Sparkles, ArrowDownToLine, Check, Mic, ChevronDown, LoaderCircle } from 'lucide-vue-next'
import { api } from './model'
import { desk, record, priorities, projects, projectFields, host, message, type Entry, type Kind } from './research'

defineProps<{ mobile: boolean }>()
const emit = defineEmits<{ submit: [path: string, input: object] }>()
const quick = desk.panel === 'quick'
const original = record.value
const kinds = { task: '待办', idea: '灵感', note: '备忘' }
const form = reactive({
  kind: (original?.kind || (quick ? 'note' : desk.kind)) as Kind,
  title: original?.title || '', body: original?.body || '', project: original?.project || desk.forProject,
  priority: original?.priority || 'normal', due: original?.due || '', remind: original?.remind || '', person: original?.person || '',
  keywords: original?.keywords || '', progress: original?.progress || '', failures: original?.failures || '',
  decisions: original?.decisions || '', questions: original?.questions || '', next: original?.next || '',
  citation: original?.citation || '',
})
const manual = ref(!quick)
const editing = ref(false)
const advanced = ref(!!original)
const fetchPaper = ref(!original && form.kind === 'paper')
const identifier = ref('')
const textBox = ref<HTMLTextAreaElement>()
const field = ref<HTMLInputElement>()
const input = ref('')
const scanning = ref(false)
const hint = ref('')
let debounce = 0
let seq = 0
const touched = new Set<string>()
function mark(e: Event) {
  const key = (e.target as HTMLInputElement).name
  if (key) touched.add(key)
}
async function parse(assist = false) {
  const n = ++seq
  clearTimeout(debounce)
  if (!input.value.trim()) { scanning.value = false; return false }
  scanning.value = true
  try {
    const p = await api<Partial<Entry>>('research/capture', { text: input.value.trim(), assist })
    if (n !== seq) return false
    if (p.kind && !manual.value) form.kind = p.kind
    for (const k of ['title', 'due', 'remind', 'person', 'project', 'priority'] as const) {
      if (!touched.has(k)) Object.assign(form, { [k]: p[k] || (k === 'priority' ? 'normal' : '') })
    }
    form.body = input.value.trim()
    hint.value = assist ? '请核对分类和时间，确认后保存。' : ''
    return true
  } catch (e) {
    if (n === seq) hint.value = message(e)
    return false
  } finally {
    if (n === seq) scanning.value = false
  }
}
watch(input, () => {
  ++seq
  clearTimeout(debounce)
  scanning.value = false
  hint.value = ''
  if (input.value.trim()) debounce = window.setTimeout(() => parse(), 230)
})
function dictate() {
  textBox.value?.focus()
  hint.value = host ? '使用 Windows 语音输入，识别完成后请核对文字。' : '请按 Win + H 启用系统语音输入。'
  host?.postMessage('zhiji:dictate')
}
function onNative(e: MessageEvent) {
  if (e.data?.zhiji === 'dictate' && e.data.error) hint.value = e.data.error
}
async function submit() {
  if (desk.pending || scanning.value) return
  if (fetchPaper.value) {
    emit('submit', 'paper', { value: identifier.value.trim(), project: form.project })
    return
  }
  if (quick && (!form.title.trim() || input.value.trim() !== form.body)) {
    if (!await parse()) return
  }
  const values: Record<string,string> = {
    id: original?.id || '', version: original?.version || '', kind: form.kind,
    title: form.title.trim(), body: form.body.trim(),
  }
  if (form.kind !== 'project' && form.kind !== 'weekly') values.project = form.project
  if (form.kind === 'task') Object.assign(values, { due: form.due, remind: form.remind, person: form.person, priority: form.priority })
  if (form.kind === 'project') Object.assign(values, Object.fromEntries(Object.keys(projectFields).map(k => [k, form[k as keyof typeof projectFields]])))
  if (form.kind === 'paper') values.citation = form.citation
  emit('submit', 'save', values)
}
onMounted(() => {
  host?.addEventListener('message', onNative)
  nextTick(() => (quick ? textBox : field).value?.focus())
})
onBeforeUnmount(() => {
  ++seq
  clearTimeout(debounce)
  host?.removeEventListener('message', onNative)
})
</script>

<template>
  <form class="desk-form" @input="mark" @submit.prevent="submit">
    <template v-if="quick">
      <div class="desk-input">
        <textarea ref="textBox" data-zhiji-dictate rows="4" maxlength="4000" required v-model="input"
          placeholder="明天下午三点和导师讨论论文，提前半小时提醒我"
          aria-label="随手记内容" @keydown.ctrl.enter.prevent="submit()" />
        <div class="row spread">
          <small v-if="mobile">可用输入法语音录入</small>
          <button v-else type="button" class="text-link" title="Windows 语音输入 · Win + H，可能使用微软在线语音识别"
            @click="dictate"><Mic :size="17" />语音</button>
          <button type="button" class="text-link" :disabled="!input.trim() || scanning" @click="parse(true)"
            title="仅在点击时将这段文字交给 Codex 整理"><component :is="scanning ? AudioLines : Sparkles" :size="16" />
            {{ scanning ? '整理中…' : '用 Codex 整理' }}</button>
        </div>
      </div>
      <small v-if="hint" role="status">{{ hint }}</small>
      <div class="row spread wrap">
        <div class="row desk-kinds">
          <button type="button" :class="{picked:form.kind === k}" v-for="(label,k) in kinds" :key="k"
            @click="form.kind=k;manual=true" class="chip">{{ label }}</button>
        </div>
        <button type="button" class="text-link" @click="editing = !editing">{{ editing ? '收起标题' : '改标题' }}</button>
      </div>
    </template>
    <div v-if="form.kind === 'paper' && !original" class="row">
      <button type="button" class="chip" :class="{picked: fetchPaper}" @click="fetchPaper = true">按编号导入</button>
      <button type="button" class="chip" :class="{picked: !fetchPaper}" @click="fetchPaper = false">手动填写</button>
    </div>
    <label v-if="fetchPaper">论文编号或链接
      <input ref="field" v-model="identifier" required maxlength="512" placeholder="arXiv、INSPIRE 或 DOI" />
      <small>只查找你提供的论文编号，不会上传项目内容。</small>
    </label>
    <template v-else>
      <label v-if="!quick || editing">{{ form.kind === 'project' ? '项目名称' : '标题' }}
        <input ref="field" name="title" required maxlength="400" v-model="form.title" :placeholder="form.kind === 'task' ? '要完成的事' : '写一个容易认出的标题'" />
      </label>
      <label v-if="!quick">{{ form.kind === 'project' ? '科学问题与目标' : form.kind === 'weekly' ? '周报正文' : form.kind === 'paper' ? '摘要与笔记' : '补充说明' }}
        <textarea v-model="form.body" :rows="form.kind === 'weekly' ? 13 : 3" maxlength="16000" placeholder="可以留空" />
      </label>
      <label v-if="form.kind === 'paper'">备注或参考链接<input maxlength="512" v-model="form.citation" /></label>
      <template v-if="form.kind === 'project'">
        <label>关键词<input v-model="form.keywords" maxlength="400" placeholder="用于匹配论文，用逗号分开" /></label>
        <button type="button" class="text-link" @click="advanced=!advanced">{{ advanced ? '收起' : '补充' }}研究进展<ChevronDown :size="15" /></button>
        <template v-if="advanced">
          <template v-for="(label,key) in projectFields" :key="key">
            <label v-if="key !== 'keywords'">{{ label }}<textarea v-model="form[key]" rows="2" maxlength="3000" /></label>
          </template>
        </template>
        <small>你写过或改过的字段会优先保留。{{ mobile ? '可在电脑上关联取材目录。' : '保存项目后可以在详情中关联取材目录。' }}</small>
      </template>
      <div v-if="form.kind === 'task'" class="desk-pair">
        <label>截止时间<input type="datetime-local" v-model="form.due" name="due" /></label>
        <label>提醒时间<input type="datetime-local" v-model="form.remind" name="remind" /></label>
        <label>优先级<select name="priority" v-model="form.priority"><option v-for="(label,key) in priorities" :key="key" :value="key">{{ label }}</option></select></label>
        <label>相关人<input name="person" v-model="form.person" maxlength="80" placeholder="选填，不发送通知给对方" /></label>
      </div>
      <small v-if="form.kind==='task' && form.remind">{{ desk.data?.options.reminders ? '提醒会在电脑上弹出。' : '待办提醒已关闭，请在「科研与待办」中开启。' }}</small>
    </template>
    <label v-if="form.kind !== 'project' && form.kind !== 'weekly' && (projects.length || form.project)">关联项目
      <select v-model="form.project" name="project">
        <option value="">不关联</option>
        <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.title }}</option>
        <option v-if="form.project && !projects.some(p=>p.id===form.project)" :value="form.project">原项目已归档</option>
      </select>
    </label>
    <div class="row spread">
      <small>{{ quick ? (mobile ? '自动分类，可直接修改' : '自动分类，可直接修改 · Ctrl + Enter 保存') : '' }}</small>
      <button class="solid" :disabled="desk.pending || scanning || (quick && !input.trim())" type="submit">
        <LoaderCircle v-if="desk.pending" :size="16" class="spin" /><ArrowDownToLine v-else-if="fetchPaper" :size="16" /><Check v-else :size="16" />
        {{ fetchPaper ? '导入论文' : original ? '保存修改' : '保存' }}
      </button>
    </div>
  </form>
</template>
