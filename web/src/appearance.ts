import { computed, ref, watchEffect, nextTick } from 'vue'
import { level } from './motion'
import night from './art/night.webp'
import dawn from './art/dawn.webp'

export const themes = { system: '跟随系统', light: '日间', dark: '夜间' } as const
type Theme = keyof typeof themes
const os = window.matchMedia('(prefers-color-scheme: dark)')
const systemDark = ref(os.matches)
os.addEventListener('change', (e) => (systemDark.value = e.matches))
function saved(): Theme {
  try {
    const value = localStorage.getItem('zhiji.appearance')
    if (value === 'dark' || value === 'light') return value
  } catch {
    /* Private windows can disable storage. */
  }
  return 'system'
}
export const theme = ref<Theme>(saved())
export const dark = computed(() => theme.value === 'dark' || (theme.value === 'system' && systemDark.value))
function apply(value: Theme) {
  theme.value = value
  try {
    localStorage.setItem('zhiji.appearance', value)
  } catch {
    /* Session only. */
  }
}
watchEffect(() => {
  document.documentElement.dataset.theme = dark.value ? 'dark' : 'light'
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute('content', dark.value ? '#101c22' : '#f8f8f4')
})

let lastChange = 0
let active: { skipTransition: () => void } | undefined
// The handset may use a plain HTTP connection without the View Transitions API.
// Use the same reflected landscape there, without copying the user's page.
export async function setTheme(value: Theme) {
  const token = ++lastChange
  active?.skipTransition()
  const next = value === 'dark' || (value === 'system' && systemDark.value)
  document.querySelector('.mirror-veil')?.remove()
  if (next === dark.value || level.value !== 'full' || document.hidden) return apply(value)
  const image = new Image()
  image.src = next ? night : dawn
  await Promise.race([image.decode().catch(() => {}), new Promise((resolve) => setTimeout(resolve, 110))])
  if (token !== lastChange) return
  const snapshot = typeof document.startViewTransition === 'function'
  const reveal = async () => {
    if (token !== lastChange) return
    apply(value)
    await nextTick()
    if (token !== lastChange) return
    const veil = document.createElement('div')
    veil.className = 'mirror-veil'
    veil.setAttribute('aria-hidden', 'true')
    veil.append(document.createElement('i'), document.createElement('i'))
    if (snapshot) veil.dataset.snapshot = 'true'
    veil.style.setProperty('--view', 'url("' + image.src + '")')
    document.body.append(veil)
    if (!veil.dataset.snapshot) setTimeout(() => veil.remove(), 700)
  }
  if (!snapshot) return reveal()
  try {
    const transition = document.startViewTransition(reveal)
    active = transition
    await transition.finished
  } catch {
    if (token === lastChange) apply(value)
  } finally {
    if (token === lastChange) {
      active = undefined
      document.querySelector('.mirror-veil')?.remove()
    }
  }
}
