<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue'
import { Check, RefreshCw, Clock3, SlidersHorizontal, Monitor, Brain, Sparkles } from 'lucide-vue-next'
import { moment, type View, type Catalog, type AnalysisOptions, type Prefs } from './model'
import { description, mismatch } from './models'
import AccessSettings from './AccessSettings.vue'
import ModelPicker from './ModelPicker.vue'

const props = defineProps<{
  state: View
  busy: boolean
  catalog?: Catalog
  loading: boolean
  issue: string
  initial: string
}>()
const emit = defineEmits<{
  save: [settings: Prefs & { analysisOptions: AnalysisOptions; desktop?: View['desktop'] }]
  refresh: []
}>()
const general = ref({ ...props.state.prefs })
const pc = ref({ ...props.state.desktop })
const options = ref<AnalysisOptions>(JSON.parse(JSON.stringify(props.state.analysisOptions)))
const tab = ref(props.initial || '常规')
const panel = ref<HTMLElement>()
watch(tab, async () => {
  await nextTick()
  const body = panel.value?.closest('.dialog-body')
  if (body) body.scrollTop = 0
})
const headings = ['常规', '分析模型', '内容偏好', '记忆与权限']
const invalid = computed(
  () =>
    mismatch(options.value.daily, props.catalog) ||
    (!options.value.same && mismatch(options.value.report, props.catalog)),
)
function save() {
  if (invalid.value) {
    tab.value = '分析模型'
    return
  }
  if (!general.value.name.trim() || !general.value.time) {
    tab.value = '常规'
    return
  }
  emit('save', {
    ...general.value,
    analysisOptions: options.value,
    ...(props.state.mobile ? {} : { desktop: pc.value }),
  })
}
</script>
<template>
  <div class="preferences" ref="panel">
    <div class="tabs" v-liquid>
      <button
        v-for="h of headings"
        :key="h"
        :aria-pressed="tab === h"
        :class="{ active: h === tab }"
        @click="tab = h"
      >
        {{ h }}
      </button>
    </div>
    <template v-if="tab === '常规'">
      <label class="setting split"
        >怎么称呼你<input type="text" maxlength="16" v-model="general.name" required
      /></label>
      <template v-if="!state.mobile">
        <h3 class="row"><Monitor :size="16" />{{ state.deviceName }}</h3>
        <label class="setting split"
          ><span
            ><strong>开机自启</strong
            ><small>{{
              pc.startup
                ? pc.background
                  ? '登录 Windows 后在托盘静默启动'
                  : '登录 Windows 后打开知己窗口'
                : '需要时手动打开知己'
            }}</small></span
          ><input type="checkbox" class="switch" v-model="pc.startup"
        /></label>
        <label class="setting split"
          ><span
            ><strong>关闭窗口后继续在后台运行</strong
            ><small>{{
              pc.background
                ? '手机仍可访问，定时分析照常运行。'
                : '关闭窗口后，等待当前任务完成再退出。手机将无法访问这台电脑。'
            }}</small></span
          ><input type="checkbox" class="switch" v-model="pc.background"
        /></label>
      </template>
      <h3 class="row"><Clock3 :size="16" />定时分析</h3>
      <label class="setting split"
        >每天自动分析<input type="checkbox" class="switch" v-model="general.enabled"
      /></label>
      <template v-if="general.enabled">
        <label class="setting split">分析时间（北京时间）<input type="time" v-model="general.time" /></label>
        <label class="setting split"
          >分析完成后在电脑提醒<input type="checkbox" class="switch" v-model="general.notify"
        /></label>
        <label class="setting split"
          ><span
            ><strong>自动生成月度和年度回顾</strong
            ><small>新月份或新年开始后补做上一期，额外使用 Codex 额度。</small></span
          ><input type="checkbox" class="switch" v-model="options.autoReport"
        /></label>
      </template>
      <p class="caption">
        {{ general.enabled ? '错过时间会在当天启动后补做。' : '你仍可手动生成洞察和回顾。'
        }}{{ state.mobile ? '开机和后台选项请在电脑上修改。' : '' }}
      </p>
    </template>
    <template v-else-if="tab === '分析模型'">
      <div class="row spread">
        <h3 class="row"><Brain :size="17" />每日洞察</h3>
        <button class="text-link" :disabled="loading" @click="emit('refresh')">
          <RefreshCw :class="{ spin: loading }" :size="14" />{{ loading ? '正在读取' : '刷新模型' }}
        </button>
      </div>
      <ModelPicker v-model="options.daily" label="每日洞察" :catalog="catalog" :loading="loading" />
      <p class="caption" v-if="issue" role="alert">{{ issue }} 已保存的选择会保留。</p>
      <p v-else-if="catalog" class="caption">当前组合　{{ description(options.daily, catalog) }}</p>
      <label class="setting split"
        ><span><strong>月度和年度回顾</strong><small>使用与每日洞察相同的模型和强度</small></span>
        <input
          v-model="options.same"
          type="checkbox"
          class="switch"
          aria-label="回顾沿用每日洞察的模型和强度"
        />
      </label>
      <ModelPicker
        v-if="!options.same"
        v-model="options.report"
        label="月度和年度回顾"
        :catalog="catalog"
        :loading="loading"
      />
      <div class="privacy">
        <div v-if="state.lastModel.model">
          上次{{
            state.lastModel.period === 'talk' ? '讨论' : state.lastModel.period ? '回顾' : '分析'
          }}实际使用
          {{ description({ model: state.lastModel.model, effort: state.lastModel.effort || '' }, catalog) }} ·
          {{ moment(state.lastModel.at) }}
        </div>
        模型来自{{ state.deviceName }}上已登录的
        Codex。提高强度通常会增加等待时间和额度消耗。手动生成时可以临时更换。这里的选择不会改动 Codex 本身。
      </div>
    </template>
    <AccessSettings v-else-if="tab === '记忆与权限'" v-model="options.access" :state="state" />
    <template v-else>
      <h3 class="row"><Sparkles :size="17" />每日洞察</h3>
      <label class="setting split"
        ><span>每天最多几条<small>没有足够依据时会少给几条。</small></span>
        <select v-model.number="options.count" aria-label="每日洞察数量">
          <option v-for="n in 3" :key="n" :value="n">{{ n }} 条</option>
        </select>
      </label>
      <label class="setting split">
        <span>偶尔来信<small>有跨越两个月的变化才考虑写信。随每日分析一起完成，不单独调用模型。</small></span>
        <input v-model="options.letters" type="checkbox" class="switch" aria-label="偶尔来信" />
      </label>
      <h3 class="row"><SlidersHorizontal :size="16" />洞察和回顾</h3>
      <label class="setting split"
        ><span
          >参考 Codex 后来的回复<small
            >分析和聊天时，可把本人对话中的部分结果、建议和对照表一起交给当前模型。关闭后不再抽取这些回复。</small
          ></span
        ><input type="checkbox" class="switch" v-model="options.outcomes"
      /></label>
      <label class="setting split"
        ><span>重点关注<small>有材料时优先谈这个方向。</small></span>
        <select v-model="options.focus" aria-label="重点关注">
          <option v-for="f of ['均衡', '科研', '职业', '学习', '工作', '生活', '成长']" :key="f">
            {{ f }}
          </option>
        </select>
      </label>
      <div class="setting split">
        <span>建议语气</span>
        <div class="switcher" v-liquid>
          <button
            v-for="tone of ['自然', '直率', '温和']"
            :key="tone"
            :aria-pressed="options.tone === tone"
            @click="options.tone = tone"
          >
            {{ tone }}
          </button>
        </div>
      </div>
      <p class="caption">
        {{
          options.tone === '直率'
            ? '先点出可能判断错的地方，再给出验证办法。'
            : options.tone === '温和'
              ? '从具体进展说起，再商量哪里值得调整。'
              : '像熟悉你的朋友一样说真话，有依据时直接指出问题。'
        }}
      </p>
    </template>
    <div class="prefs-footer row spread">
      <small v-if="invalid" class="sub">请检查模型与强度组合</small>
      <small v-else-if="!general.name.trim() || !general.time" class="sub">请补全称呼和时间</small>
      <small v-else class="sub">{{
        tab === '常规' ? '启动、后台和自动回顾按电脑保存' : '只保存在' + state.deviceName + '，下次分析时生效'
      }}</small>
      <button class="solid" :disabled="busy" @click="save">保存设置 <Check :size="16" /></button>
    </div>
  </div>
</template>
<style scoped>
.preferences .tabs {
  position: sticky;
  top: calc(-1 * var(--dialog-top));
  background: var(--surface);
  z-index: 3;
  padding-block: 8px;
  margin-bottom: 8px;
  gap: 4px;
}
.preferences .tabs button {
  font-size: 14px;
}
.preferences h3 {
  font-size: 15px;
  color: var(--teal);
  margin: 18px 0 3px;
  gap: 8px;
}
.preferences .setting {
  min-height: 53px;
  padding: 12px 0;
  font-size: 15px;
}
.preferences .setting small {
  line-height: 1.6;
  margin-top: 3px;
  font-size: 12px;
}
.preferences .setting select {
  width: 120px;
  padding: 8px 10px;
  font-size: 14px;
}
.preferences .setting strong {
  font-weight: 450;
}
.caption {
  font-size: 13px;
  line-height: 1.75;
  color: var(--muted);
  margin: 10px 0;
}
.prefs-footer {
  position: sticky;
  z-index: 4;
  bottom: -30px;
  background: var(--surface);
  margin: 13px 0 -12px;
  padding: 13px 0 10px;
  border-top: 1px solid var(--rule);
}
.prefs-footer .sub {
  font-size: 12px;
}
.preferences .text-link {
  font-size: 13px;
  margin-top: 15px;
}
@media (max-width: 760px) {
  .prefs-footer {
    bottom: calc(-26px - env(safe-area-inset-bottom));
  }
  .preferences .tabs button {
    font-size: 13px;
    padding: 7px 8px;
  }
  .prefs-footer .solid {
    padding: 9px 14px;
  }
  .preferences .setting {
    gap: 9px;
  }
}
</style>
