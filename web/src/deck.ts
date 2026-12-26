import { ref, watch, type Ref, type ComputedRef, onBeforeUnmount, nextTick } from 'vue'
import { level, play } from './motion'

export function useDeck(count: ComputedRef<number>, active: Ref<number>) {
  const card = ref<HTMLElement>()
  let gesture: { id: number; x: number; y: number; distance: number; width: number } | undefined
  let animation: Animation | undefined
  let suppressUntil = 0
  let direction = 1
  function start(e: PointerEvent) {
    if (
      !card.value ||
      !e.isPrimary ||
      e.button !== 0 ||
      count.value < 2 ||
      (e.target as Element).closest('button,a,textarea,input') ||
      (e.pointerType === 'mouse' && (e.target as Element).closest('p'))
    )
      return
    gesture = { id: e.pointerId, x: e.clientX, y: e.clientY, distance: 0, width: card.value.offsetWidth }
  }
  function drag(e: PointerEvent) {
    const g = gesture,
      el = card.value
    if (!el || !g || e.pointerId !== g.id) return
    const dx = e.clientX - g.x,
      dy = e.clientY - g.y
    if (!g.distance) {
      if (Math.abs(dy) > 10 && Math.abs(dy) > Math.abs(dx)) {
        gesture = undefined
        return
      }
      if (Math.abs(dx) < 8 || Math.abs(dx) < Math.abs(dy) * 1.35) return
      animation?.cancel()
      el.setPointerCapture(e.pointerId)
    }
    g.distance = dx
    if (level.value !== 'full') return
    const f = Math.max(-1, Math.min(1, dx / g.width))
    el.style.transform =
      'perspective(1200px) translate3d(' +
      f * 24 +
      '%, 0,0) rotateY(' +
      -f * 13 +
      'deg) rotateZ(' +
      f * 3 +
      'deg)'
    el.dataset.dragging = 'true'
  }
  function finish(e: PointerEvent) {
    if (!gesture || gesture.id !== e.pointerId) return
    const g = gesture,
      el = card.value
    gesture = undefined
    if (!el || !g.distance) return
    suppressUntil = performance.now() + 220
    const transform = el.style.transform
    el.style.removeProperty('transform')
    delete el.dataset.dragging
    if (e.type === 'pointerup' && Math.abs(g.distance) > Math.min(65, g.width * 0.13)) {
      rotate(g.distance < 0 ? 1 : -1)
    } else if (transform && level.value === 'full') {
      animation = play(el, [{ transform }, { transform: 'none' }], 310)
    }
  }
  function click(e: MouseEvent) {
    if (
      e.detail &&
      performance.now() < suppressUntil &&
      !(e.target as Element).closest('.hero-actions,.hero-index')
    )
      e.stopPropagation()
  }
  function rotate(delta: number) {
    const n = count.value
    if (n < 2) return
    direction = delta
    active.value = ((active.value || 0) + n + delta) % n
  }
  watch(active, async () => {
    const d = direction
    direction = 1
    const el = card.value
    if (!el || !count.value) return
    animation?.cancel()
    await nextTick()
    if (!el.isConnected || level.value === 'off') return
    const text = el.querySelector('.hero-content')
    if (text)
      play(
        text,
        [
          { opacity: 0.2, translate: (level.value === 'full' ? d * 24 : 0) + 'px 0' },
          { opacity: 1, translate: '0 0' },
        ],
        level.value === 'full' ? 360 : 140,
      )
    if (level.value !== 'full') return
    animation = play(
      el,
      [
        {
          transform:
            'perspective(1050px) translate3d(' +
            d * 21 +
            'px,8px,-38px) rotateY(' +
            -d * 6 +
            'deg) rotateX(-4deg)',
        },
        {
          transform:
            'perspective(1050px) translate3d(' +
            -d * 2 +
            'px,-1px,2px) rotateY(' +
            d * 0.5 +
            'deg) rotateX(.2deg)',
          offset: 0.7,
        },
        { transform: 'perspective(1050px) translate3d(0,0,0) rotateY(0) rotateX(0)' },
      ],
      465,
      'cubic-bezier(.24,.62,.25,1)',
    )
  })
  onBeforeUnmount(() => animation?.cancel())
  return {
    card,
    rotate,
    swipe: {
      pointerdown: start,
      pointermove: drag,
      pointerup: finish,
      pointercancel: finish,
      lostpointercapture: finish,
      click,
    },
  }
}
