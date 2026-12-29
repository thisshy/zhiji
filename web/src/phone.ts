// This URL is constructed by the Android activity, never by an incoming intent.
function phoneInfo() {
  const query = new URLSearchParams(location.search)
  const id = query.get('device') === 'laptop' ? 'laptop' : 'desktop'
  return {
    id, dual: query.get('dual') === '1',
    name: id === 'laptop' ? '笔记本' : '台式机',
    other: id === 'laptop' ? '台式机' : '笔记本',
  }
}
export const phone = import.meta.env.MODE === 'android' ? phoneInfo() : null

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
