<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { level, play } from './motion'
import { X, ArrowLeft } from 'lucide-vue-next'
const props = defineProps<{ title: string; back?: boolean; wide?: boolean; locked?: boolean }>()
const emit = defineEmits<{ close: []; return: [] }>()
const dialog = ref<HTMLDialogElement>()
let leaving = false
const sheet = matchMedia('(max-width:760px)')
function pose(exit: boolean) {
  if (level.value !== 'full') return 'none'
  if (sheet.matches) return 'translate3d(0,' + (exit ? '8%' : '13%') + ',0) scale(.99)'
  return (
    'perspective(960px) translate3d(0,' + (exit ? 12 : 20) + 'px,-32px) rotateX(' + (exit ? -3 : 7) + 'deg)'
  )
}
const viewport = window.visualViewport
function fitKeyboard() {
  const el = dialog.value
  if (!el || !viewport) return
  const keyboard = sheet.matches && viewport.scale === 1 && innerHeight - viewport.height > 95
  el.classList.toggle('keyboard-open', keyboard)
  if (!keyboard) return
  el.style.setProperty('--usable', viewport.height + 'px')
  el.style.setProperty('--keyboard', Math.max(0, innerHeight - viewport.height - viewport.offsetTop) + 'px')
}
onMounted(() => {
  fitKeyboard()
  viewport?.addEventListener('resize', fitKeyboard)
  viewport?.addEventListener('scroll', fitKeyboard)
  const el = dialog.value
  if (!el) return
  el.showModal()
  play(
    el,
    [
      { opacity: 0, transform: pose(false) },
      { opacity: 1, offset: 0.62 },
      { opacity: 1, transform: 'none' },
    ],
    level.value === 'full' ? 345 : 135,
  )
})
async function request(kind: 'return' | 'close') {
  const el = dialog.value
  if (!el || leaving || props.locked) return
  leaving = true
  el.dataset.closing = 'true'
  const exit = play(
    el,
    [
      { opacity: 1, transform: 'none' },
      { opacity: 0, transform: pose(true) },
    ],
    level.value === 'full' ? 145 : 80,
    'ease-in',
  )
  if (exit) await exit.finished.catch(() => {})
  if (dialog.value === el) {
    if (kind === 'return') emit('return')
    else emit('close')
  }
}
onBeforeUnmount(() => {
  viewport?.removeEventListener('resize', fitKeyboard)
  viewport?.removeEventListener('scroll', fitKeyboard)
  dialog.value?.close()
})
</script>
<template>
  <dialog
    ref="dialog"
    :aria-label="title"
    :class="{ wide }"
    @click.self="request('close')"
    @cancel.prevent="request('close')"
  >
    <div class="inside">
      <header class="modal-head">
        <button v-if="back" :disabled="locked" @click="request('return')" class="icon-btn" aria-label="返回">
          <ArrowLeft :size="19" />
        </button>
        <strong>{{ title }}</strong>
        <slot name="tools" />
        <button :disabled="locked" @click="request('close')" class="icon-btn" aria-label="关闭">
          <X :size="21" />
        </button>
      </header>
      <div class="dialog-body"><slot /></div>
    </div>
  </dialog>
</template>

<style>
@media(max-width:760px){
 dialog.keyboard-open[open] { bottom:var(--keyboard); margin-top:auto; }
 dialog.keyboard-open .inside { max-height: calc(var(--usable) - 6px); }
 dialog.keyboard-open .talk-editor { padding-bottom:6px; }
 dialog.keyboard-open .editor-foot { display:none; }
 dialog.keyboard-open textarea { font-size:16px; }
 .actions:has(button) { flex-wrap:wrap; }
 .growth .entry-row,.growth .path-head { touch-action:manipulation; }
}
</style>
