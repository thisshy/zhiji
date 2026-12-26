import { computed, ref, watchEffect, type App, type ObjectDirective } from 'vue'

export const levels = { full: '完整', soft: '轻柔', off: '关闭' } as const
type Level = keyof typeof levels
const reduce = matchMedia('(prefers-reduced-motion: reduce)')
const reduced = ref(reduce.matches)
reduce.addEventListener('change', (e) => (reduced.value = e.matches))
function getLevel(): Level {
  try {
    const saved = localStorage.getItem('zhiji.motion')
    if (saved === 'soft' || saved === 'off') return saved
  } catch {}
  return 'full'
}
export const motion = ref<Level>(getLevel())
export const level = computed(() => (reduced.value ? 'off' : motion.value))
export function setMotion(next: Level) {
  motion.value = next
  try {
    localStorage.setItem('zhiji.motion', next)
  } catch {}
}
const moving = new Set<Animation>()
watchEffect(() => {
  document.documentElement.dataset.motion = level.value
  if (level.value !== 'full') for (const a of moving) a.cancel()
})
export const ease = 'cubic-bezier(.19,.78,.25,1)'
export function play(el: Element, frames: Keyframe[], ms = 360, easing = ease) {
  if (level.value === 'off' || document.hidden || !el.animate) return
  const a = el.animate(frames, { duration: ms, easing })
  moving.add(a)
  const clear = () => moving.delete(a)
  a.finished.then(clear, clear)
  return a
}
function rebound(e: MouseEvent) {
  if (level.value !== 'full' || !(e.target instanceof Element) || e.button !== 0) return
  const b = e.target.closest('button:not(:disabled)')
  if (
    !b ||
    !b.matches(
      '.solid,.border-btn,.icon-btn,.chip,.avatar,.bookmark,.hero-chat,.hero-index button,.open-search,.q-icon,nav button,.tabs button,.switcher button,.calendar-grid button',
    )
  )
    return
  const target = b.matches('nav button,.tabs button,.switcher button') ? b.querySelector('svg') : b
  if (!target) return
  play(
    target,
    [
      { scale: '.91 .87' },
      { scale: '1.037 1.054', offset: 0.38 },
      { scale: '.989 .987', offset: 0.68 },
      { scale: '1' },
    ],
    375,
    'cubic-bezier(.28,.58,.4,1)',
  )
}

// Two close, differently timed highlights flow from the previous item into the next.
type Rail = HTMLElement & { watchSize?: ResizeObserver; updateRail?: () => void }
const liquid: ObjectDirective<Rail> = {
  mounted(el) {
    let last: HTMLElement | null = null
    function update(force = false) {
      const current = el.querySelector<HTMLElement>(':scope > button:is(.on,.active,[aria-pressed="true"])')
      if (!force && last === current) return
      if (!current) {
        el.removeAttribute('data-liquid')
        last = null
        return
      }
      const x = current.offsetLeft,
        y = current.offsetTop
      const w = current.offsetWidth,
        h = current.offsetHeight
      if (!w || !h) return
      const changed = last && last !== current
      if (force || current !== last) {
        last = current
        if (
          el.scrollWidth > el.clientWidth + 1 &&
          (x < el.scrollLeft || x + w > el.scrollLeft + el.clientWidth)
        ) {
          el.scrollTo({
            left: x + (w - el.clientWidth) / 2,
            behavior: changed && level.value === 'full' ? 'smooth' : 'instant',
          })
        }
      }
      for (const [k, value] of Object.entries({ x, y, w, h })) {
        const name = '--rail-' + k,
          px = value + 'px'
        if (el.style.getPropertyValue(name) !== px) el.style.setProperty(name, px)
      }
      if (!el.hasAttribute('data-liquid')) el.setAttribute('data-liquid', '')
    }
    el.updateRail = update
    if (window.ResizeObserver) {
      el.watchSize = new ResizeObserver(() => update(true))
      el.watchSize.observe(el)
      for (const item of el.children) el.watchSize.observe(item)
    }
    update()
  },
  updated(el) {
    el.updateRail?.()
  },
  beforeUnmount(el) {
    el.watchSize?.disconnect()
    delete el.updateRail
  },
}

type Sheet = HTMLElement & { fold?: Animation }
const fold: ObjectDirective<Sheet> = {
  updated(el, { value, oldValue }) {
    if (value === oldValue || level.value === 'off') return
    el.fold?.cancel()
    const dir = typeof value === 'number' && value < oldValue ? -1 : 1
    if (level.value === 'soft') {
      el.fold = play(el, [{ opacity: 0.65 }, { opacity: 1 }], 135)
      return
    }
    el.fold = play(
      el,
      [
        {
          opacity: 0.32,
          transformOrigin: dir > 0 ? '0% 24%' : '100% 24%',
          transform:
            'perspective(1250px) translate3d(' + dir * 16 + 'px,3px,-28px) rotateY(' + -dir * 5 + 'deg)',
        },
        { opacity: 1, offset: 0.56 },
        {
          opacity: 1,
          transformOrigin: dir > 0 ? '0% 24%' : '100% 24%',
          transform: 'perspective(1250px) translate3d(0,0,0) rotateY(0deg)',
        },
      ],
      395,
    )
  },
  beforeUnmount(el) {
    el.fold?.cancel()
  },
}

// Run only on successful saves. Keep the particles inside the native dialog's top layer.
export function burst(source: HTMLElement, released = false) {
  if (level.value !== 'full' || !source.isConnected || document.hidden) return
  const layer = source.closest('dialog') || document.body
  const bounds = source.getBoundingClientRect()
  const parent = layer === document.body ? null : layer.getBoundingClientRect()
  const cloud = document.createElement('span')
  cloud.className = 'dust'
  cloud.setAttribute('aria-hidden', 'true')
  cloud.style.left = bounds.left + bounds.width / 2 - (parent?.left || 0) + 'px'
  cloud.style.top = bounds.top + bounds.height / 2 - (parent?.top || 0) + 'px'
  for (let i = 0; i < 18; i++) {
    const dot = document.createElement('i')
    cloud.append(dot)
    const angle = (Math.PI * 2 * i) / 18 + Math.random() * 0.16
    const d = 21 + Math.random() * 31
    const x = Math.cos(angle) * d,
      y = Math.sin(angle) * d * 0.82 - 10
    const initial = released
      ? 'translate(' + ((i % 3) - 1) * 5 + 'px,' + (Math.floor(i / 3) * 3 - 9) + 'px)'
      : 'scale(.25)'
    play(
      dot,
      [
        { opacity: 0.98, transform: initial },
        {
          opacity: 0.93,
          offset: 0.23,
          transform: 'translate(' + x * 0.55 + 'px,' + y * 0.69 + 'px) scale(1.14)',
        },
        { opacity: 0, transform: 'translate(' + x + 'px,' + (released ? y - 32 : y + 11) + 'px) scale(.14)' },
      ],
      480 + Math.random() * 290,
      'cubic-bezier(.17,.57,.36,1)',
    )
  }
  layer.append(cloud)
  window.setTimeout(() => cloud.remove(), 820)
}
export function installMotion(app: App) {
  app.directive('liquid', liquid)
  app.directive('fold', fold)
  document.addEventListener('click', rebound, true)
}
