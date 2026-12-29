<script setup lang="ts">
import { ref, onBeforeUnmount, onMounted } from 'vue'
import { Check, FolderOpen, Plus, X } from 'lucide-vue-next'
import { desk, host, type Source } from './research'
import type { View } from './model'
defineProps<{ state: View }>()
const emit = defineEmits<{ submit: [path: string, input: object] }>()
const settings = ref({ ...desk.data!.options })
const hosts = Object.keys(desk.data!.hosts)
const kind = ref<Source['kind']>('local')
const path = ref('')
const machine = ref(hosts[0] || '')
const distro = ref('')
function saveSource() {
  const source = { kind: kind.value, path: path.value, host: kind.value === 'local' ? '' : machine.value,
    distro: kind.value === 'wsl' ? distro.value : '' }
  emit('submit', 'source', { id: desk.id, source })
}
function choose(e: MouseEvent) {
  ;(e.currentTarget as HTMLButtonElement).focus()
  host?.postMessage('zhiji:folder')
}
function response(e: MessageEvent) {
  if (e.data?.zhiji === 'folder' && e.data.path) path.value = e.data.path
}
onMounted(() => host?.addEventListener('message', response))
onBeforeUnmount(() => host?.removeEventListener('message', response))
</script>

<template>
  <form v-if="desk.panel === 'settings'" class="desk-form desk-prefs" @submit.prevent="emit('submit','settings',settings)">
    <p class="desk-muted">这里的计划只对{{ state.deviceName }}生效。暂停本机后，所有整理和提醒都会暂停。</p>
    <fieldset :disabled="state.paused">
      <label class="setting"><span><strong>自动整理项目、待办与灵感</strong>
        <small>跟随本机分析频率。仅使用本人的对话和你指定的项目资料。</small></span>
        <input class="switch" type="checkbox" v-model="settings.autoOrganize" /></label>
      <label class="setting"><span><strong>自动推荐论文</strong><small>单独安排时间，与日常分析互不影响。</small></span>
        <input class="switch" type="checkbox" v-model="settings.autoPapers" /></label>
      <div v-if="settings.autoPapers" class="desk-pair">
        <label>每隔几天<input required type="number" min="1" max="365" step="1" v-model.number="settings.paperDays" /></label>
        <label>推荐时间<input required type="time" v-model="settings.paperTime" /></label>
      </div>
      <label>研究方向
        <textarea rows="3" maxlength="400" placeholder="填写中英文关键词，也可根据活跃项目匹配" v-model="settings.topics" />
      </label>
      <label class="setting"><span><strong>每次最多推荐</strong><small>长期以主方向七成、交叉两成、探索一成为目标。没有匹配时不凑数。</small></span>
        <select v-model.number="settings.paperCount" aria-label="推荐篇数"><option v-for="n in 5" :key="n" :value="n">{{ n }} 篇</option></select></label>
      <label class="setting"><span><strong>科研周报</strong><small>每周一 09:00 整理上周进展，错过会补做。仅保存在知己。</small></span>
        <input class="switch" type="checkbox" v-model="settings.autoWeekly" /></label>
      <label class="setting"><span><strong>待办提醒</strong><small>按每条待办的提醒时间，在{{ state.deviceName }}上弹出通知。</small></span>
        <input class="switch" type="checkbox" v-model="settings.reminders" /></label>
    </fieldset>
    <small>项目和论文助读使用每日分析模型，周报使用回顾模型。论文源只收到公开分类请求或你手动输入的论文编号。</small>
    <button v-if="!state.paused" class="solid push" :disabled="desk.pending" type="submit"><Check :size="16" />保存设置</button>
  </form>
  <form v-else class="desk-form" @submit.prevent="saveSource">
    <p class="desk-muted">目录只在{{ state.deviceName }}上生效。整理时会将所选目录内的近期说明、手稿或报告片段提供给 Codex。解除关联不会删除文件。</p>
    <div class="desk-location" v-for="s in desk.data?.sources[desk.id]" :key="s.kind+s.host+s.path+s.distro">
      <FolderOpen :size="18" /><span>{{ s.host ? s.host + ' · ' : '' }}{{ s.path }}</span>
      <button type="button" title="解除关联" class="icon-btn" :disabled="desk.pending" @click="emit('submit','source',{id:desk.id,source:s,remove:true})"><X :size="17" /></button>
    </div>
    <label>目录位置
      <select v-model="kind" @change="path=''">
        <option value="local">本机</option><option value="ssh">服务器 · SSH</option><option value="wsl">服务器 · WSL SSH</option>
      </select>
    </label>
    <template v-if="kind !== 'local'">
      <small v-if="!hosts.length">这台电脑还未配置允许的 SSH 主机和目录，请在本机 research.json 中配置。</small>
      <label v-else>服务器
        <select v-model="machine"><option v-for="m in hosts" :key="m" :value="m">{{ m }}</option></select>
        <small>可选范围　{{ desk.data?.hosts[machine]?.join('、') }}</small>
      </label>
      <label v-if="kind==='wsl'">WSL 发行版<input v-model="distro" placeholder="留空使用默认发行版" /></label>
    </template>
    <div class="row spread">
      <strong>项目文件夹</strong>
      <button type="button" v-if="host && kind==='local'" data-zhiji-folder class="text-link" @click="choose"><FolderOpen :size="16" />选择目录</button>
    </div>
    <input aria-label="项目文件夹" v-model="path" required maxlength="1024" placeholder="填写完整路径" />
    <small>只读所选目录及下两层，每次最多六份研究文档。不读取凭据、隐藏目录或大型数据。</small>
    <button class="solid push" :disabled="desk.pending || !path.trim() || (kind!=='local' && !machine)" type="submit"><Plus :size="16" />关联目录</button>
  </form>
</template>
