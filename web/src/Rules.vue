<script setup lang="ts">
import { ref, watch, computed } from 'vue'
import { ChevronDown, SlidersHorizontal, ListChecks } from 'lucide-vue-next'
import { api, type Thread } from './model'
type Field = 'owner_names'|'exclude_names'|'owner_patterns'|'exclude_patterns'|'memory_exclusions'
type Hint = { id: string; owner: 'mine'|'other'; reason: string }
const props = defineProps<{ mobile: boolean; threads: Thread[]; pending: boolean }>()
const emit = defineEmits<{ pick: [ids: string[]]; fail: [error: unknown]; saved: [] }>()
const names: Record<Field,string> = {
  owner_names:'我的名字或关键词', exclude_names:'其他人的名字或排除词',
  memory_exclusions:'仅本人记忆的排除词', owner_patterns:'本人匹配模式', exclude_patterns:'排除模式',
}
const fields: Field[] = ['owner_names','exclude_names','memory_exclusions']
const patterns: Field[] = ['owner_patterns','exclude_patterns']
const edits = ref<Record<Field,string>>({ owner_names:'', exclude_names:'', memory_exclusions:'', owner_patterns:'', exclude_patterns:'' })
const editing = ref(false)
const busy = ref(false)
const message = ref('')
const hints = ref<Hint[]>([])
const known = computed(() => new Map(props.threads.filter(t => t.owner==='unknown' && !t.manual).map(t => [t.id, t.title])))
const show = ref(false)
const groups = computed(() => (['mine','other'] as const).map(owner => ({
  name: owner === 'mine' ? '可能是我的' : '可能是其他人的',
  hints: hints.value.filter(h => h.owner === owner && known.value.has(h.id)),
})).filter(group => group.hints.length))
async function edit() {
  busy.value = true
  try {
    const data = await api<Record<Field,string[]>>('rules')
    for (const k of [...fields,...patterns]) edits.value[k] = data[k].join('\n')
    message.value = ''
    editing.value = true
  } catch (e) { emit('fail',e) }
  finally { busy.value = false }
}
async function save() {
  busy.value = true
  try {
    const rules = Object.fromEntries([...fields,...patterns].map(k => [k,edits.value[k].split('\n')]))
    await api('rules', rules)
    editing.value = false
    message.value = ''
    emit('saved')
    if (props.pending) await suggest()
  } catch (e) { message.value = e instanceof Error ? e.message : '保存未成功' }
  finally { busy.value = false }
}
async function suggest() {
  busy.value = true
  try { hints.value = await api<Hint[]>('suggestions'); show.value = true }
  catch (e) { emit('fail',e) }
  finally { busy.value = false }
}
watch(() => props.pending, () => { show.value = false })
</script>
<template>
  <div class="manage-rules" v-if="!mobile || pending">
    <div class="row spread wrap">
      <button v-if="!mobile" class="text-link" :disabled="busy" @click="editing ? editing = false : edit()">
        <SlidersHorizontal :size="15" />{{ editing ? '收起规则' : '归属规则' }}
      </button>
      <button v-if="pending && !editing" class="text-link" :disabled="busy" @click="show ? show = false : suggest()">
        <ListChecks :size="16" />{{ show ? '收起建议' : '看看分类建议' }}
      </button>
    </div>
    <div v-if="editing" class="box">
      <p>只保存在这台电脑。每行填一个词，排除规则优先，手动指定的归属不会改变。</p>
      <label v-for="k in fields" :key="k">{{ names[k] }}
        <textarea v-model="edits[k]" rows="2" spellcheck="false"></textarea>
      </label>
      <details>
        <summary>高级匹配 · 正则表达式 <ChevronDown :size="14" /></summary>
        <label v-for="k in patterns" :key="k">{{ names[k] }}
          <textarea v-model="edits[k]" rows="4" spellcheck="false"></textarea>
        </label>
      </details>
      <p>新规则用于新对话和有更新的对话。已有待确认项可在「分类建议」中核对。</p>
      <p v-if="message" class="notice" role="alert">{{ message }}</p>
      <div class="actions"><button class="border-btn" @click="editing=false">取消</button>
        <button class="solid" :disabled="busy" @click="save">保存本机规则</button></div>
    </div>
    <div v-if="show && pending && !editing" class="box">
      <p v-if="!groups.length">暂时没有足够线索，下面仍可手动选择。</p>
      <template v-else>
        <p>只在本机比较标题和规则。点选一组后，可在下方取消勾选，再确认移至哪一类。</p>
        <details v-for="group in groups" :key="group.name" open>
          <summary>{{ group.name }} · {{ group.hints.length }}</summary>
          <div class="examples">
            <div v-for="hint in group.hints" :key="hint.id">
              <strong>{{ known.get(hint.id) }}</strong><small>{{ hint.reason }}</small>
            </div>
          </div>
          <button class="text-link" @click="emit('pick', group.hints.slice(0,500).map(v=>v.id));show=false">
            勾选这 {{ Math.min(group.hints.length,500) }} 项
          </button>
        </details>
      </template>
    </div>
  </div>
</template>
<style scoped>
.manage-rules { margin: 0 0 14px; }
.manage-rules button { min-height:34px; }
.box { padding:15px 18px; background:var(--soft); border-radius:14px; margin-top:10px; }
.box p,small { font-size:13px; line-height:1.75; color:var(--muted); }
label,summary { display:block; font-size:14px; color:var(--teal); margin-top:13px; }
textarea { display:block; margin:6px 0; min-height:54px; font-size:14px; }
summary { cursor:pointer; font-weight:600; display:list-item; }
details { margin-bottom:11px; }
.examples { max-height:180px; overflow:auto; margin:8px 0; }
.examples div { padding:7px 0; border-bottom:1px solid var(--rule); }
.examples strong,small { display:block; font-size:13px; }
</style>
