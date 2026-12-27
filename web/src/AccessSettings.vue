<script setup lang="ts">
import { computed } from 'vue'
import { BookOpenText, MessagesSquare, ShieldCheck, Sparkles } from 'lucide-vue-next'
import { moment, type Access, type View } from './model'

const props = defineProps<{ state: View }>()
const access = defineModel<Access>({ required: true })
const original: Access = {
  agents: false,
  codexMemory: false,
  memoryScope: 'mine',
  ownMemory: true,
  history: true,
  feedback: true,
  keepThreads: false,
  writeMemory: false,
  actions: false,
}
const presets = [
  {
    title: '沿用 Codex',
    values: {
      ...original,
      agents: true,
      codexMemory: true,
      memoryScope: 'native',
      ownMemory: false,
      keepThreads: true,
      writeMemory: true,
      actions: true,
    },
  },
  { title: '只读参考', values: { ...original, codexMemory: true } },
  { title: '原有方式', values: original },
] satisfies { title: string; values: Access }[]
function apply(settings: Access) {
  access.value = {
    ...settings,
    actions: props.state.mobile ? props.state.analysisOptions.access.actions : settings.actions,
  }
}
function matches(p: Access) {
  return (Object.keys(p) as (keyof Access)[]).every(
    (k) => (props.state.mobile && k === 'actions') || access.value[k] === p[k],
  )
}
const profile = computed(() => presets.find((p) => matches(p.values))?.title || '自定义')
const groups = [
  {
    title: '分析时可参考',
    icon: BookOpenText,
    items: [
      {
        key: 'agents',
        label: '读取全局 AGENTS.md',
        hint: '沿用本机 Codex 的全局偏好。忽略项目指令，分析仍然只读。',
      },
      { key: 'codexMemory', label: '读取 Codex 长期记忆', hint: '按本机的记忆摘要补充背景。' },
      {
        key: 'ownMemory',
        label: '使用知己自己的长期记忆',
        hint: '关闭后保留原记录，不再提议新记忆，也不再把旧记忆交给模型。',
      },
      {
        key: 'history',
        label: '检索本人历史聊天',
        hint: '关闭后暂停自动取材、每日分析和回顾。仍可手动查原文、围绕当前条目聊天。',
      },
      { key: 'feedback', label: '参考往期分析和我的纠正', hint: '让它记得之前的回答、讨论、赞同和反驳。' },
    ],
  },
  {
    title: '在 Codex 里留下什么',
    icon: MessagesSquare,
    items: [
      {
        key: 'keepThreads',
        label: '在 Codex 保留知己会话',
        hint: '同一段聊天在本机沿用一个 Codex 线程。分析和回顾单独保存，包含所用材料。',
      },
      {
        key: 'writeMemory',
        label: '允许 Codex 生成新记忆',
        hint: '允许 Codex 日后从这些会话提炼记忆，是否采纳由 Codex 决定。',
      },
    ],
  },
  {
    title: '手动执行任务',
    icon: ShieldCheck,
    items: [
      {
        key: 'actions',
        label: '交给 Codex 操作文件和服务器',
        hint: '在电脑上把你写的任务送到 Codex 输入框，发送后按它当前的权限执行。自动分析和手机端不能执行。',
      },
    ],
  },
] as const
type Key = Exclude<keyof Access, 'memoryScope'>
function toggle(key: Key) {
  const a = access.value
  a[key] = !a[key]
  if (key === 'writeMemory' && a.writeMemory) a.keepThreads = true
  if (key === 'agents' && !a.agents) a.keepThreads = false
  if (!a.keepThreads) a.writeMemory = false
  if (a.keepThreads) a.agents = true
}
const last = computed(() => props.state.lastModel)
</script>
<template>
  <section class="access-settings">
    <div class="summary">
      <div class="row spread">
        <h3 class="row"><Sparkles :size="16" />记忆与权限</h3>
        <span>{{ profile }}</span>
      </div>
      <div class="profiles">
        <button
          type="button"
          v-for="p in presets"
          :key="p.title"
          :aria-pressed="matches(p.values)"
          @click="apply(p.values)"
        >
          {{ p.title }}
        </button>
      </div>
      <p v-if="profile === '沿用 Codex'">由 Codex 统一管理长期记忆，知己保留自己的洞察、讨论和手动反馈。</p>
      <p v-else-if="profile === '只读参考'">只参考能对应到你本人对话的 Codex 记忆，分析使用临时会话。</p>
      <p v-else>可单独调整下面的开关。已有的聊天和记忆会保留。</p>
      <p v-if="access.codexMemory && access.memoryScope === 'native'" class="caution">
        原生记忆可能包含共用账号中其他人的内容。希望分开时选「仅本人」。
      </p>
    </div>
    <section v-for="g in groups" :key="g.title" class="access-block">
      <h3 class="row"><component :is="g.icon" :size="16" />{{ g.title }}</h3>
      <template v-for="item in g.items" :key="item.key">
        <label class="setting split">
          <span
            ><strong>{{ item.label }}</strong
            ><small>{{ item.hint }}</small></span
          >
          <input
            type="checkbox"
            class="switch"
            :aria-label="item.label"
            :checked="access[item.key]"
            :disabled="item.key === 'actions' && state.mobile"
            @change="toggle(item.key)"
          />
        </label>
        <div v-if="item.key === 'codexMemory' && access.codexMemory" class="scope">
          <div class="row spread">
            <strong>记忆范围</strong>
            <div class="switcher" v-liquid>
              <button :aria-pressed="access.memoryScope === 'mine'" @click="access.memoryScope = 'mine'">
                仅本人
              </button>
              <button :aria-pressed="access.memoryScope === 'native'" @click="access.memoryScope = 'native'">
                Codex 原生
              </button>
            </div>
          </div>
          <small>{{
            access.memoryScope === 'mine'
              ? '只用能对应到本人对话的摘要，来源不明的跳过。'
              : '读取该机 Codex 的本地记忆，不按对话归属筛选。'
          }}</small>
        </div>
        <p v-if="item.key === 'writeMemory'" class="dependency">
          当前 Codex 保留会话会加载全局 AGENTS.md，生成记忆需要保留会话。相关开关会一起调整。
        </p>
        <small v-if="item.key === 'actions' && state.mobile">请在电脑上调整此项。</small>
      </template>
    </section>
    <div class="audit" v-if="last.at">
      <strong>上次实际使用 · {{ moment(last.at) }}</strong>
      <p v-if="last.memoryMode">
        {{ last.globalLoaded ? '已加载全局指令' : '未加载全局指令' }} ·
        {{
          last.memoryMode === 'mine'
            ? '本人记忆 ' + last.memoryCount + ' 条'
            : last.memoryMode === 'native'
              ? last.summaryAvailable
                ? '已读取原生记忆'
                : '暂无原生记忆'
              : '未读取 Codex 记忆'
        }}
        · {{ last.localContinuation ? '原会话占用，本轮保存在知己' : last.threadId ? '已保留会话' : '临时会话' }}{{ last.eligible ? ' · 可生成记忆' : '' }}
      </p>
      <p v-else>下次运行后会显示本次使用的设置。</p>
    </div>
  </section>
</template>
<style scoped>
.access-settings {
  padding-top: 4px;
}
.summary {
  background: linear-gradient(135deg, var(--tint), var(--soft));
  padding: 15px;
  border-radius: 17px;
  border: 1px solid var(--rule);
}
.summary .spread > span {
  font-size: 12px;
  color: var(--teal);
}
.access-settings h3 {
  font-size: 15px;
  color: var(--teal);
  letter-spacing: 0.01em;
  gap: 8px;
  margin: 0;
}
.access-block {
  margin-top: 21px;
}
.profiles {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 7px;
  margin: 14px 0 9px;
}
.profiles button {
  font-size: 13px;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: 12px;
  min-height: 39px;
  padding: 6px 1px;
  line-height: 1.3;
}
.profiles button[aria-pressed='true'] {
  background: var(--teal);
  color: var(--on-accent);
  border-color: transparent;
}
.access-settings :is(p, small) {
  font-size: 12px;
  line-height: 1.65;
  color: var(--muted);
}
.access-settings .setting {
  padding: 12px 0;
  min-height: 52px;
}
.access-settings .setting strong {
  font-weight: 500;
}
.access-settings .setting small {
  margin-top: 3px;
}
.access-settings .caution {
  color: var(--gold);
  background: var(--honey);
  padding: 8px 12px;
  border-radius: 10px;
  margin-top: 9px;
}
.access-settings .scope,
.audit {
  border-radius: 12px;
  background: var(--soft);
  padding: 10px 12px;
}
.scope .switcher {
  background: var(--tint);
}
.scope strong,
.audit strong {
  font-weight: 500;
  font-size: 13px;
}
.scope small,
.dependency,
.audit p {
  display: block;
  margin-top: 7px;
}
.access-settings .audit {
  margin-top: 14px;
}
@media (max-width: 400px) {
  .profiles button {
    font-size: 12px;
  }
  .summary {
    padding: 12px;
  }
  .scope .switcher button {
    font-size: 12px;
    padding: 6px 8px;
  }
}
</style>
