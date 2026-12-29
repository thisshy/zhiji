<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowUpRight, Check, ChevronRight, Clock, Copy, Download, FolderOpen, GitMerge, Link2, NotebookPen, Pencil, Trash2 } from 'lucide-vue-next'
import { api, moment, type Ref as Evidence } from './model'
import Sources from './Sources.vue'
import { all, byId, desk, message, names, priorities, projects, projectFields, show, when, type Entry } from './research'
const props = defineProps<{ row: Entry; paused: boolean; mobile: boolean }>()
defineEmits<{ jump: [ref: Evidence]; action: [action: string]; add: [kind: 'task'|'idea'|'paper'] }>()
const extras = { why:'为什么值得读', method:'可以借鉴什么', overlap:'和已有工作的关系', advice:'读完再决定' }
const linked = computed(() => all.value.filter(r => r.project === props.row.id && r.status === 'active'))
const parent = computed(() => byId(props.row.project))
const copied = ref('')
async function copy(text: string, id: string) {
  try {
    // Android uses the computer's private HTTP origin, where Clipboard API can be absent.
    if (navigator.clipboard) await navigator.clipboard.writeText(text)
    else {
      const field = document.createElement('textarea')
      field.value = text
      field.style.cssText = 'position:fixed;left:-10000px;top:0'
      field.readOnly = true
      const focused = document.activeElement as HTMLElement | null
      const dialog = focused?.closest('dialog[open]') || Array.from(document.querySelectorAll('dialog[open]')).at(-1)
      ;(dialog || document.body).append(field)
      try {
        field.select()
        if (!document.execCommand('copy')) throw new Error()
      } finally {
        field.remove()
        focused?.focus({ preventScroll: true })
      }
    }
    copied.value = id
  } catch {desk.problem = '剪贴板不可用，请直接选中文字复制。'}
}
const paperUrl = computed(() => /^https:\/\/(?:arxiv\.org|inspirehep\.net|doi\.org)\//.test(props.row.url || '') ? props.row.url : '')
async function visit() {
  try { await api('research/visit', {id:props.row.id}) } catch(e){ desk.problem = message(e) }
}
</script>

<template>
  <article class="desk-detail">
    <div class="row wrap desk-kicker">
      <span v-if="row.kind==='weekly'">{{ row.start }} — {{ row.end }}</span>
      <span v-else-if="row.kind==='paper'">{{ [row.source,row.published,row.bucket].filter(Boolean).join(' · ') || '自行添加' }}</span>
      <span v-else>{{ row.origin === 'manual' ? '自己写的' : '知己整理' }} · {{ moment(row.ts, true) }}</span>
      <button v-if="parent" class="text-link" @click="show('detail',parent)"><Link2 :size="14" />{{ parent.title }}</button>
    </div>
    <h2>{{ row.title }}</h2>
    <p v-if="row.authors" class="desk-muted">{{ row.authors }}</p>
    <div v-if="row.kind==='paper' && row.url" class="row wrap desk-paper-actions">
      <a class="solid" v-if="mobile && paperUrl" :href="paperUrl" rel="noreferrer">看原文 <ArrowUpRight :size="16" /></a>
      <button class="solid" v-else-if="!mobile && !paused" @click="visit">看原文 <ArrowUpRight :size="16" /></button>
      <button class="text-link" @click="copy(row.url, 'link')"><Copy :size="15" />{{ copied==='link' ? '已复制' : '复制链接' }}</button>
    </div>
    <div v-if="row.kind==='weekly'" class="row wrap desk-paper-actions">
      <button class="text-link" @click="copy(row.title+'\n\n'+row.body, 'week')"><Copy :size="15" />{{ copied==='week' ? '已复制' : '复制周报' }}</button>
      <a class="text-link" :href="'/api/export/weekly/' + row.id.slice(5) + '?start=' + row.start"><Download :size="15" />导出 Markdown</a>
    </div>
    <div v-if="row.kind==='task'" class="desk-task-info">
      <span>{{ priorities[row.priority || 'normal'] }}{{ row.person ? ' · ' + row.person : '' }}</span>
      <span v-if="row.due">{{ row.due.replace('T',' ') }} 截止</span>
      <span v-if="row.remind"><Clock :size="14" />{{ when(row.remind) }} 提醒</span>
    </div>
    <p v-if="row.body && row.body !== row.title" class="desk-content">{{ row.body }}</p>
    <p v-if="row.citation" class="desk-muted">{{ row.citation }}</p>
    <template v-if="row.kind === 'paper'">
      <template v-for="(label,k) in extras" :key="k">
        <section v-if="row[k]"><h3>{{ label }}</h3><p>{{ row[k] }}</p></section>
      </template>
    </template>
    <template v-if="row.kind === 'project'">
      <template v-for="(label,k) in projectFields" :key="k">
        <section v-if="row[k]" :class="{ 'next-step': k==='next' }">
          <h3>{{ label }}</h3><p>{{ row[k] }}</p>
        </section>
      </template>
      <section>
        <div class="row spread wrap">
          <h3>项目相关</h3>
          <div class="row wrap" v-if="!paused">
            <button class="text-link" @click="$emit('add','task')">＋ 待办</button>
            <button class="text-link" @click="$emit('add','idea')">＋ 灵感</button>
            <button class="text-link" @click="$emit('add','paper')">＋ 论文</button>
          </div>
        </div>
        <button class="brief-line" v-for="i in linked" :key="i.id" @click="show('detail',i)">
          <small>{{ names[i.kind] }}</small><span>{{ i.title }}</span><ChevronRight :size="15" />
        </button>
        <p class="desk-muted" v-if="!linked.length">关联的待办、论文和笔记会出现在这里。</p>
      </section>
      <section v-if="!mobile && (!paused || row.files?.length)">
        <button v-if="!paused" class="text-link" @click="show('source',row,'detail')">
          <FolderOpen :size="17" />{{ desk.data?.sources[row.id]?.length ? '取材目录 · ' + desk.data.sources[row.id].length : '关联取材目录' }}
        </button>
        <p v-if="row.files?.length" class="desk-muted">参考文档　{{ row.files.join('、') }}</p>
      </section>
    </template>
    <section v-if="row.refs?.length">
      <details><summary>对照原话 · {{ row.refs.length }}</summary>
        <Sources :refs="row.refs" @open="$emit('jump',$event)" />
      </details>
    </section>
    <section class="row wrap desk-toolbar" v-if="!paused">
      <button class="text-link" @click="show('edit',row,'detail')"><Pencil :size="15"/>编辑</button>
      <button v-if="row.kind==='task' && row.status==='active'" class="text-link" @click="$emit('action','done')">
        <Check :size="16"/>{{ row.suggestDone ? '确认已完成' : '完成' }}
      </button>
      <button v-if="row.kind==='task' && row.status==='active'" class="text-link" @click="$emit('action','later')">延期</button>
      <button v-if="row.kind==='task' && row.suggestDone" class="text-link" @click="$emit('action','dismiss')">还没做完</button>
      <button v-if="row.kind==='project' && projects.some(x=>x.id!==row.id)" class="text-link" @click="show('merge',row,'detail')"><GitMerge :size="16" />合并</button>
      <button v-if="row.status==='active'" class="text-link" @click="$emit('action','pin')">{{ row.pinned ? '取消置顶' : '置顶' }}</button>
      <button class="text-link" @click="$emit('action',row.status==='active'?'archive':'resume')">
        <NotebookPen :size="15" />{{ row.status !== 'active' ? '恢复' : row.kind==='paper' ? '已读' : '归档' }}
      </button>
      <button class="text-link desk-danger push" @click="show('delete',row,'detail')"><Trash2 :size="16"/>删除</button>
    </section>
  </article>
</template>
