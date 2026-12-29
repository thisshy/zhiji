import { shallowRef } from 'vue'

type Link = { state: 'connecting' | 'login' | 'pending' | 'noPeer' | 'ready' | 'failed'; name: string }
export const link = shallowRef<Link>({ state: 'connecting', name: '' })

declare global {
  interface Window { ZhijiBody?: { prepare(text: string): string } }
}

// This URL is constructed by the Android activity, never by an incoming intent.
function phoneInfo() {
  const query = new URLSearchParams(location.search)
  const id = query.get('device') === 'laptop' ? 'laptop' : 'desktop'
  return {
    id, dual: query.get('dual') === '1',
    switched: query.has('switched'),
    independent: query.get('link') === 'app',
    supportsLink: query.has('link'),
    name: id === 'laptop' ? '笔记本' : '台式机',
    other: id === 'laptop' ? '台式机' : '笔记本',
  }
}
export const phone = import.meta.env.MODE === 'android' ? phoneInfo() : null

export async function prepareLink(signal: AbortSignal) {
  if (!phone?.independent) return ''
  const res = await fetch('/_android/status', { cache: 'no-store', signal })
  if (signal.aborted) return ''
  link.value = res.ok ? await res.json() : { state: 'failed', name: '' }
  return {
    connecting: '正在连接 Tailscale，Clash 可以保持开启。',
    login: '保持 Clash 开启。用电脑上的 Tailscale 账号登录，完成后返回知己。',
    pending: '请在 Tailscale 管理页批准这台新设备，完成后回到知己。',
    noPeer: '暂时找不到这台电脑，请确认电脑和知己登录了同一 Tailscale 账号。',
    failed: '独立连接暂时未就绪，请检查网络后重试。',
    ready: '',
  }[link.value.state]
}

export function handleBack() {
  const dialogs = document.querySelectorAll<HTMLDialogElement>('dialog[open]')
  const top = document.activeElement?.closest('dialog[open]') || dialogs[dialogs.length - 1]
  if (!top) return false
  const menu = top.querySelector<HTMLDetailsElement>('details.insight-menu[open]')
  const up = top.querySelector<HTMLButtonElement>('.modal-head button[aria-label="返回"]')
  if (menu) menu.open = false
  else if (up) up.click()
  else top.dispatchEvent(new Event('cancel', { cancelable: true }))
  return true
}
