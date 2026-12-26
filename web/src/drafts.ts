import { reactive } from 'vue'
import type { Question } from './model'

// Only unsent text lives in this tab. A changed answer invalidates the earlier draft.
const edits = reactive(new Map<string, string>())
const prefix = 'zhiji.draft.'
function key(q: Question) {
  return prefix + q.id + '.' + (q.answer?.ts ?? 0)
}
export function answerText(q: Question) {
  const id = key(q)
  if (edits.has(id)) return edits.get(id)!
  try {
    const entry = sessionStorage.getItem(id)
    if (entry !== null) return entry
  } catch {
    /* Editing is also available without session storage. */
  }
  return q.answer?.text || ''
}
export function hasDraft(q: Question) {
  return answerText(q) !== (q.answer?.text || '')
}
export function editAnswer(q: Question, value: string) {
  const id = key(q)
  if (value === (q.answer?.text || '')) {
    discard(q)
    return
  }
  edits.set(id, value)
  try {
    sessionStorage.setItem(id, value)
  } catch {
    /* Keep the in-memory copy. */
  }
}
export function discard(q: Question) {
  try {
    sessionStorage.removeItem(key(q))
  } catch {
    /* No stored copy. */
  }
  // After a reload the draft may exist only in sessionStorage. Notify readers in that case too.
  edits.set(key(q), q.answer?.text || '')
  edits.delete(key(q))
}
export function clearDrafts() {
  edits.clear()
  try {
    for (const id of Object.keys(sessionStorage)) if (id.startsWith(prefix)) sessionStorage.removeItem(id)
  } catch {
    /* No stored drafts. */
  }
}
