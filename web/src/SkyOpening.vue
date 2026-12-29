<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import TimeLandscape from './TimeLandscape.vue'
import type { Scene } from './home'
import { level } from './motion'

const props = defineProps<{ scene: Scene; ready: boolean }>()
const emit = defineEmits<{ finish: [] }>()
const screen = ref<HTMLElement>()
const events = new AbortController()
let reveal: Animation | undefined
let folding = false
let started = 0
let timer = 0

function finish() {
  if (events.signal.aborted) return
  events.abort()
  emit('finish')
}

// Match the two crops of the 9:4 painting, including the offset portrait crop.
async function fold() {
  if (!props.ready || !screen.value || folding) return
  folding = true
  await nextTick()
  if (!screen.value) return
  const target = document.querySelector<HTMLElement>('.home .hero .time-landscape')
  const from = screen.value.querySelector<HTMLElement>('.panorama')
  const to = target?.querySelector<HTMLElement>('.panorama')
  if (!target || !from || !to || document.hidden || level.value !== 'full') return finish()
  const wait = Math.max(0, started + 720 - performance.now())
  timer = window.setTimeout(() => {
    if (!screen.value || !target.isConnected || !from.offsetWidth) return finish()
    const box = screen.value.getBoundingClientRect()
    const end = target.getBoundingClientRect()
    const source = from.getBoundingClientRect()
    const dest = to.getBoundingClientRect()
    const dx = dest.right - source.right
    const dy = dest.top + dest.height / 2 - (source.top + source.height / 2)
    const scale = dest.width / source.width
    const crop = [end.top - box.top, box.right - end.right, box.bottom - end.bottom, end.left - box.left]
    const timing = { duration: 530, fill: 'forwards' } as const
    // Finish both movements together before revealing the identical image underneath.
    const easing = 'cubic-bezier(.29,.74,.24,1)'
    const offset = .68
    const transform = `translate(${dx}px,${dy}px) scale(${scale})`
    const clipPath = `inset(${crop.join('px ')}px round var(--r))`
    from.animate([{ transform: 'none', easing }, { transform, offset }, { transform }], timing)
    reveal = screen.value.animate([
      { clipPath: 'inset(0px round 0px)', opacity: 1, easing },
      { clipPath, opacity: 1, offset },
      { clipPath, opacity: 0 },
    ], timing)
    reveal.onfinish = finish
  }, wait)
}
onMounted(() => {
  started = performance.now()
  const root = screen.value!
  const canvas = root.querySelector<HTMLElement>('.panorama')!
  const [x, y] = { dawn: [.758,.264], day: [.704,.24], dusk: [.75,.402], night: [.712,.208] }[props.scene]
  const bounds = canvas.getBoundingClientRect()
  root.style.setProperty('--travel-x', (bounds.left + x * bounds.width - root.clientWidth / 2) + 'px')
  root.style.setProperty('--travel-y', ((y - .5) * canvas.offsetHeight) + 'px')
  root.style.setProperty('--sun-scale', String(props.scene === 'dawn' ? Math.min(6, canvas.offsetWidth * .026 / 12) : .42))
  for (const name of ['pointerdown', 'keydown', 'wheel', 'resize', 'scroll', 'pagehide']) {
    window.addEventListener(name, finish, { capture: true, passive: true, signal: events.signal })
  }
  document.addEventListener('visibilitychange', finish, { signal: events.signal })
  void fold()
})
watch(() => props.ready, fold)
watch(level, finish)
onBeforeUnmount(() => {
  clearTimeout(timer)
  events.abort()
  reveal?.cancel()
})
</script>

<template>
  <div ref="screen" class="opening" :data-period="scene">
    <TimeLandscape :scene="scene" />
    <div class="emblem" aria-hidden="true">
      <svg viewBox="0 0 100 100">
        <rect width="100" height="100" rx="28" fill="#126453" />
        <path d="M11 69C25 69 29 40 44 40C57 40 63 61 89 61M17 79C47 81 55 41 84 41"
          fill="none" stroke="#fffcf1" stroke-width="7" stroke-linecap="round" />
      </svg>
      <i />
    </div>
    <p v-if="!ready" role="status">正在打开知己…</p>
  </div>
</template>

<style scoped>
.opening {
  position: fixed; inset: 0; z-index: 1000; overflow: hidden;
  background: var(--page); pointer-events: none; contain: strict;
}
.opening .time-landscape { animation: take-shape .68s ease both; }
@media (max-aspect-ratio: 4/5) {
  .opening :deep(.panorama) { right: calc(50% - 47cqh); }
}
/* Let the rising point reach the painted sun before that part of the sky appears. */
.opening:is([data-period="dawn"], [data-period="dusk"]) .time-landscape {
  animation: take-shape .34s ease .37s both;
}
.opening:is([data-period="dawn"], [data-period="dusk"]) .emblem i { animation-name: sun; }
.emblem { width: 68px; height: 68px; position: absolute; left: calc(50% - 34px); top: calc(50% - 34px); }
.emblem svg { width: 100%; overflow: visible; }
.emblem rect { animation: leave-ink .32s ease-in .06s both; }
.emblem path { transform-origin: center; animation: ridge .6s cubic-bezier(.5,.1,.2,1) both; }
.emblem i {
  position: absolute; left: 28px; top: 28px; border-radius: 50%; width: 12px; height: 12px;
  background: #ffda91; box-shadow: 0 0 12px 2px #ffdf9661;
  animation: ascend .7s cubic-bezier(.46,.04,.22,1) both;
}
.opening p {
  position: absolute; bottom: 9%; left: 50%; transform: translateX(-50%);
  background: #0c232bd9; color: #fff; font-size: 14px; border-radius: 24px; padding: 9px 20px;
  animation: take-shape .24s ease .95s both;
}
@keyframes take-shape { from { opacity: 0; } to { opacity: 1; } }
@keyframes leave-ink { to { opacity: 0; } }
@keyframes ridge {
  0%, 16% { transform: none; opacity: 1; }
  65% { opacity: .38; }
  to { transform: translateY(20px) scale(13,3); stroke-width: 1; opacity: 0; }
}
@keyframes sun {
  0%, 8% { transform: translate(9.5px,-17.7px); }
  55%, 100% { transform: translate(var(--travel-x),var(--travel-y)) scale(var(--sun-scale)); }
  64% { opacity: 1; }
  100% { opacity: 0; }
}
@keyframes ascend {
  0%, 14% { transform: translate(9.5px,-17.7px); }
  74% { opacity: 1; }
  83%, 100% { transform: translate(var(--travel-x),var(--travel-y)) scale(var(--sun-scale)); }
  100% { opacity: 0; }
}
</style>
