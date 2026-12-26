<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import {
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  ArrowUpRight,
  Sparkles,
  BookOpen,
  LoaderCircle,
  MessagesSquare,
} from 'lucide-vue-next'
import { api, label, moment, two, num, preview, type Hit, type View } from './model'

type DayCount = { date: string; count: number; threads: number }
const props = defineProps<{ state: View; date: string }>()
const emit = defineEmits<{
  change: [iso: string]
  jump: [hit: Hit]
  day: [iso: string]
  report: [id: string]
  fail: [error: unknown]
}>()
const days = ref<DayCount[]>([])
const items = ref<Hit[]>([])
const loading = ref(true)
const loadingDay = ref(false)
const failed = ref(false)
const retry = ref(0)
const month = ref((props.date || props.state.today).slice(0, 7))
const calendar = computed(() => new Map(days.value.map((d) => [d.date, d])))
const reviews = computed(() => new Set(props.state.days.map((d) => d.date)))
const report = computed(() => props.state.reports.find((r) => r.period === month.value))
const months = computed(() =>
  [
    ...new Set(
      [props.state.today, ...days.value.map((d) => d.date), ...reviews.value].map((d) => d.slice(0, 7)),
    ),
  ].sort(),
)
const available = computed(() => [...new Set([...calendar.value.keys(), ...reviews.value])].sort())
const monthIndex = computed(() => months.value.indexOf(month.value))
const activeDays = computed(() => days.value.filter((d) => d.date.startsWith(month.value)))
const messages = computed(() => activeDays.value.reduce((acc, d) => acc + d.count, 0))
const first = computed(() => new Date(month.value + '-01T12:00:00'))
const offset = computed(() => (first.value.getDay() + 6) % 7)
const dates = computed(() => {
  const count = new Date(first.value.getFullYear(), first.value.getMonth() + 1, 0).getDate()
  return Array.from({ length: count }, (_, i) => month.value + '-' + two(i + 1))
})
const weekdays = '一二三四五六日'
const weekday = computed(() => weekdays[(new Date(props.date + 'T12:00').getDay() + 6) % 7])
function pickMonth(index: number) {
  const value = months.value[index]
  if (!value) return
  month.value = value
  emit('change', available.value.filter((d) => d.startsWith(value)).at(-1) || '')
}
function level(iso: string) {
  const n = calendar.value.get(iso)?.count || 0
  return n < 1 ? 0 : n < 10 ? 1 : n < 40 ? 2 : n < 100 ? 3 : 4
}
watch(
  [() => props.state.libraryRev, retry],
  async (_, __, onCleanup) => {
    const req = new AbortController()
    onCleanup(() => req.abort())
    failed.value = false
    loading.value = true
    items.value = []
    days.value = []
    try {
      const data = await api<{ days: DayCount[] }>('activity', undefined, req.signal)
      if (req.signal.aborted) return
      days.value = data.days
      const iso = (available.value.includes(props.date) ? props.date : available.value.at(-1)) || ''
      month.value = (iso || props.state.today).slice(0, 7)
      emit('change', iso)
    } catch (e) {
      if (!req.signal.aborted) {
        failed.value = true
        emit('fail', e)
      }
    } finally {
      if (!req.signal.aborted) loading.value = false
    }
  },
  { immediate: true },
)
watch(
  [() => props.date, calendar],
  async ([iso, byDate], _, onCleanup) => {
    const req = new AbortController()
    onCleanup(() => req.abort())
    loadingDay.value = false
    items.value = []
    if (!iso || !byDate.has(iso)) return
    failed.value = false
    loadingDay.value = true
    try {
      const data = await api<{ items: Hit[] }>('activity?date=' + iso, undefined, req.signal)
      if (!req.signal.aborted) items.value = data.items
    } catch (e) {
      if (!req.signal.aborted) {
        failed.value = true
        emit('fail', e)
      }
    } finally {
      if (!req.signal.aborted) loadingDay.value = false
    }
  },
  { immediate: true },
)
</script>
<template>
  <p v-if="failed" class="panel empty">
    暂时没能读取这段记录。<button class="text-link retry" @click="retry++">重新读取</button>
  </p>
  <p v-else-if="loading" class="row center panel empty">
    <LoaderCircle class="spin" :size="18" />正在整理对话日期
  </p>
  <p v-else-if="!available.length" class="panel empty">收录本人的第一段对话后，就可以按日期回看。</p>
  <div v-else class="calendar-layout">
    <div>
      <section class="panel calendar" aria-label="对话日历">
        <header class="row spread">
          <div class="month-switch">
            <h2>{{ label(month, true) }}</h2>
            <ChevronDown :size="16" />
            <select
              aria-label="选择月份"
              :value="month"
              @change="pickMonth(($event.target as HTMLSelectElement).selectedIndex)"
            >
              <option v-for="m in months" :key="m" :value="m">{{ label(m, true) }}</option>
            </select>
          </div>
          <div class="row paging">
            <button
              class="icon-btn"
              :disabled="monthIndex <= 0"
              aria-label="上个月"
              @click="pickMonth(monthIndex - 1)"
            >
              <ChevronLeft :size="18" />
            </button>
            <button class="text-link" @click="pickMonth(months.length - 1)">最近</button>
            <button
              class="icon-btn"
              :disabled="monthIndex === months.length - 1"
              aria-label="下个月"
              @click="pickMonth(monthIndex + 1)"
            >
              <ChevronRight :size="18" />
            </button>
          </div>
        </header>
        <p class="sub">{{ activeDays.length }} 天有对话，留下 {{ num(messages) }} 条消息</p>
        <div class="calendar-grid" v-fold="Number(month.replace('-', ''))">
          <span v-for="wd in weekdays" :key="wd">{{ wd }}</span>
          <span v-for="i in offset" :key="i"></span>
          <button
            v-for="(iso, i) in dates"
            :key="iso"
            :data-level="level(iso)"
            :class="{ selected: iso === date, reviewed: reviews.has(iso) }"
            :aria-label="
              label(iso, true) +
              '，' +
              (calendar.get(iso)?.threads || 0) +
              ' 个对话' +
              (reviews.has(iso) ? '，有洞察' : '')
            "
            :aria-pressed="iso === date"
            :title="(calendar.get(iso)?.count || 0) + ' 条消息' + (reviews.has(iso) ? ' · 有洞察' : '')"
            :disabled="!calendar.has(iso) && !reviews.has(iso)"
            @click="emit('change', iso)"
          >
            {{ i + 1 }}
          </button>
        </div>
        <div class="row spread legend">
          <span class="row"><i class="review-dot"></i>有洞察</span
          ><span class="row">消息少<i v-for="n in 4" :key="n" :data-level="n"></i>多</span>
        </div>
      </section>
      <button v-if="report" class="panel calendar-report row" @click="emit('report', report.id)">
        <BookOpen :size="20" /><span
          ><small>{{ label(month) }}回顾</small><strong>{{ report.title }}</strong></span
        ><ChevronRight class="push" :size="17" />
      </button>
    </div>
    <section v-if="date" class="panel journey" v-fold="Number(date.replaceAll('-', ''))">
      <header class="row spread">
        <div>
          <h2>
            {{ label(date) }}<small>星期{{ weekday }}</small>
          </h2>
          <p v-if="calendar.has(date)" class="sub">
            {{ calendar.get(date)?.threads }} 个对话 · {{ num(calendar.get(date)!.count) }} 条消息
          </p>
        </div>
        <button v-if="reviews.has(date)" class="chip" @click="emit('day', date)">
          <Sparkles :size="15" />当天洞察
        </button>
      </header>
      <p v-if="loadingDay" class="row center muted"><LoaderCircle class="spin" :size="17" /> 正在读取原话</p>
      <div v-else-if="items.length" class="journey-list">
        <button v-for="item in items" :key="item.mid" class="journey-link" @click="emit('jump', item)">
          <div class="row">
            <MessagesSquare :size="16" /><strong>{{ preview(item.title) }}</strong
            ><ArrowUpRight class="push" :size="16" />
          </div>
          <p class="clamp">{{ preview(item.text) }}</p>
          <small
            >{{ moment(item.ts).split(' ')[1] }} · {{ item.role === 'user' ? '我' : 'Codex' }} · 当天
            {{ item.count }} 条消息</small
          >
        </button>
      </div>
      <p v-else class="muted">这天没有收录新对话，可以直接查看当天洞察。</p>
    </section>
  </div>
</template>
<style scoped>
.calendar-layout {
  display: grid;
  grid-template-columns: minmax(325px, 0.84fr) minmax(0, 1.36fr);
  gap: 22px;
  align-items: start;
}
.calendar-layout > *,
.calendar-report > span,
.journey-link > .row {
  min-width: 0;
}
.calendar,
.journey {
  padding: 24px 27px;
}
.calendar h2,
.journey h2 {
  font-size: 20px;
}
.paging {
  gap: 6px;
}
.paging button:disabled {
  opacity: 0.32;
}
.month-switch {
  display: flex;
  align-items: center;
  position: relative;
  gap: 8px;
}
.month-switch select {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
}
.month-switch:focus-within {
  outline: 2px solid var(--teal);
  outline-offset: 4px;
}
.calendar-grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 7px;
  text-align: center;
  margin: 18px 0 20px;
  font-variant-numeric: tabular-nums;
}
.calendar-grid span {
  font-size: 13px;
  color: var(--muted);
  padding: 1px 0 4px;
}
.calendar-grid button {
  position: relative;
  height: clamp(38px, 3.3vw, 46px);
  border-radius: 11px;
  font-size: 14px;
}
.calendar-grid button:disabled {
  color: var(--faint);
}
[data-level='1'] {
  background: var(--tint);
}
[data-level='2'] {
  background: color-mix(in srgb, var(--teal) 18%, var(--surface));
}
[data-level='3'] {
  background: color-mix(in srgb, var(--teal) 29%, var(--surface));
}
[data-level='4'] {
  background: color-mix(in srgb, var(--teal) 44%, var(--surface));
}
.calendar-grid .selected {
  background: var(--teal);
  color: var(--on-accent);
  font-weight: 650;
}
.calendar-grid button:enabled:hover {
  box-shadow: inset 0 0 0 1px var(--teal);
}
.legend,
.legend .row {
  gap: 6px;
  font-size: 12px;
  color: var(--muted);
}
.legend i {
  width: 13px;
  height: 13px;
  border-radius: 4px;
}
.legend .review-dot,
.reviewed:after {
  width: 6px;
  height: 6px;
  background: var(--sun);
  border-radius: 50%;
}
.reviewed:after {
  content: '';
  position: absolute;
  left: calc(50% - 2.5px);
  bottom: 4px;
  width: 5px;
  height: 5px;
}
.selected.reviewed:after {
  background: var(--on-accent);
}
.calendar-report {
  margin-top: 16px;
  width: 100%;
  text-align: left;
  padding: 17px 23px;
  gap: 14px;
  color: var(--teal);
}
.calendar-report strong {
  display: block;
  color: var(--ink);
  font-size: 15px;
  margin-top: 4px;
}
.journey h2 small {
  font-size: 14px;
  color: var(--muted);
  margin-left: 12px;
  font-weight: 400;
}
.journey header {
  padding-bottom: 16px;
}
.journey header .sub,
.calendar .sub {
  margin-top: 4px;
}
.journey-link {
  display: block;
  min-width: 0;
  text-align: left;
  width: 100%;
  padding: 19px 0;
  border-top: 1px solid var(--rule);
}
.journey-link:last-child {
  padding-bottom: 0;
}
.journey-link:hover strong,
.journey-link svg {
  color: var(--teal);
}
.journey-link strong {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 16px;
  font-weight: 580;
}
.journey-link p,
.journey-link small {
  color: var(--fade);
  font-size: 14px;
  margin: 8px 0;
}
.journey-link small {
  color: var(--muted);
  font-size: 12px;
}
.retry {
  display: inline-flex;
}
@media (max-width: 930px) {
  .calendar-layout {
    gap: 16px;
  }
  .calendar,
  .journey {
    padding: 19px;
  }
  .calendar-grid {
    gap: 5px;
  }
  .calendar h2,
  .journey h2 {
    font-size: 18px;
  }
}
@media (max-width: 760px) {
  .calendar-layout {
    grid-template-columns: minmax(0, 1fr);
  }
  .calendar-grid {
    margin: 13px 0;
  }
  .calendar-report {
    margin-top: 12px;
  }
  .calendar-grid button {
    height: 38px;
    border-radius: 9px;
  }
  .journey h2 small {
    font-size: 13px;
    margin-left: 7px;
  }
  .journey-link {
    padding: 15px 0;
  }
  .journey .chip {
    padding: 7px 9px;
  }
  .calendar,
  .journey {
    padding: 18px;
  }
  .paging {
    gap: 2px;
  }
}
</style>
