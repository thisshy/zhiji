<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { Check, CircleAlert, LoaderCircle, MessagesSquare, Sparkles } from 'lucide-vue-next'
import { level, play } from './motion'
const props = defineProps<{ text?: string; task?: string; hasError?: boolean }>()
const collapsed = ref(false)
const activity = computed(() => !props.text && !!props.task)
const title = computed(() => props.text || props.task || '')
const icon = computed(() =>
  activity.value
    ? props.task?.includes('回')
      ? MessagesSquare
      : Sparkles
    : props.hasError
      ? CircleAlert
      : Check,
)
const island = ref<HTMLElement>()
let timer = 0,
  flip: Animation | undefined
function schedule() {
  clearTimeout(timer)
  if (activity.value && !collapsed.value) timer = window.setTimeout(() => (collapsed.value = true), 4400)
}
watch(
  title,
  () => {
    collapsed.value = false
    schedule()
  },
  { immediate: true },
)
function toggle() {
  collapsed.value = !collapsed.value
  schedule()
}
watch([title, collapsed], async () => {
  const before = island.value?.getBoundingClientRect().width
  flip?.cancel()
  await nextTick()
  const el = island.value
  if (!el || level.value !== 'full' || !title.value) return
  const width = el.offsetWidth
  const start = before || 38
  if (Math.abs(width - start) < 1) return
  flip = play(
    el,
    [
      { width: start + 'px', borderRadius: '24px', transform: 'scaleY(.92)' },
      { width: width + (width - start) * 0.035 + 'px', transform: 'scaleY(1.045)', offset: 0.65 },
      { width: width + 'px', transform: 'scaleY(1)' },
    ],
    400,
  )
})
onBeforeUnmount(() => {
  clearTimeout(timer)
  flip?.cancel()
})
</script>
<template>
  <div class="island-zone" role="status" aria-live="polite" aria-atomic="true">
    <Transition name="bubble">
      <div
        v-if="title"
        ref="island"
        class="island"
        :class="{ task: activity, folded: collapsed && activity, warning: hasError }"
      >
        <button
          v-if="activity"
          type="button"
          class="pulse"
          :title="title"
          :aria-label="(collapsed ? '展开' : '收起') + title"
          :aria-expanded="!collapsed"
          @click="toggle"
        >
          <LoaderCircle class="spin halo" :size="31" />
          <component :is="icon" :size="15" />
        </button>
        <component v-else :is="icon" class="stamp" :size="19" />
        <span v-show="!collapsed || !activity" :key="title">{{ title }}</span>
      </div>
    </Transition>
  </div>
</template>
<style>
.island-zone {
  position: fixed;
  inset: auto 12px max(26px, env(safe-area-inset-bottom));
  z-index: 35;
  display: flex;
  justify-content: center;
  pointer-events: none;
}
dialog .island-zone {
  position: absolute;
  bottom: calc(16px + env(safe-area-inset-bottom));
}
.island {
  max-width: min(100%, 510px);
  width: max-content;
  background: linear-gradient(120deg, #102a27f7, #142520fa);
  box-shadow:
    0 12px 32px #06150e30,
    inset 0 0 0 1px #c6f9e52b;
  color: #fff;
  display: flex;
  align-items: center;
  gap: 10px;
  border-radius: 24px;
  min-height: 46px;
  padding: 5px 20px 5px 15px;
  overflow: hidden;
  backdrop-filter: blur(18px);
  font-size: 14px;
}
.island.task {
  padding-left: 5px;
}
.island .stamp {
  color: #98e4c8;
}
.island.warning .stamp {
  color: #fad094;
}
.island span {
  width: max-content;
  flex-shrink: 0;
  max-width: min(calc(100vw - 116px), 420px);
  overflow-wrap: anywhere;
  animation: ink-in 0.26s var(--drift) both;
}
dialog .island span {
  max-width: min(330px, calc(100vw - 145px));
}
.island .pulse {
  position: relative;
  display: grid;
  place-items: center;
  flex: 0 0 36px;
  height: 36px;
  color: #b3f2db;
  pointer-events: auto;
  border-radius: 50%;
  outline-offset: -1px;
}
.island .halo {
  position: absolute;
  opacity: 0.55;
}
.island.folded {
  padding: 5px;
}
.bubble-enter-active,
.bubble-leave-active {
  transition:
    opacity 0.22s,
    translate 0.32s var(--bounce),
    scale 0.25s var(--drift);
}
.bubble-enter-from,
.bubble-leave-to {
  opacity: 0;
  translate: 0 12px;
  scale: 0.84 0.84;
}
@media (max-width: 760px) {
  .island-zone {
    bottom: calc(92px + env(safe-area-inset-bottom));
  }
}
</style>
