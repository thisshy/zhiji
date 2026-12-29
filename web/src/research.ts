import { reactive, computed } from 'vue'
import { AccessDenied, api, type Ref } from './model'

export const names = { project: '项目', paper: '论文', task: '待办', idea: '灵感', note: '备忘', weekly: '周报' }
export type Kind = keyof typeof names
export type Job = 'organize' | 'papers' | 'weekly'
export type Panel = '' | 'detail' | 'quick' | 'edit' | 'settings' | 'source' | 'merge' | 'delete' | 'week' | 'brief'
export const sections = { project: '科研项目', paper: '论文', task: '待办', note: '灵感与备忘', weekly: '周报' }
export type Tab = keyof typeof sections
export const projectFields = { keywords: '检索关键词', progress: '已完成与当前结果', failures: '试过的弯路', decisions: '关键决定与理由', questions: '仍需解决', next: '下一步' }
export const priorities = { high: '重要', normal: '普通', low: '有空再做' }
export interface Entry {
  id: string; kind: Kind; title: string; body: string; status: 'active' | 'archived' | 'done'
  ts: number; created: number; version: string; origin: 'manual' | 'auto'; pinned?: boolean; project?: string
  refs: Ref[]; files?: string[]; locked?: string[]
  keywords?: string; progress?: string; failures?: string; decisions?: string; questions?: string; next?: string
  due?: string; remind?: string; priority?: keyof typeof priorities; person?: string; suggestDone?: boolean
  paperKey?: string; authors?: string; citation?: string; published?: string; url?: string; source?: string
  why?: string; method?: string; overlap?: string; advice?: string; bucket?: string; start?: string; end?: string
}
export interface Source { kind: 'local' | 'ssh' | 'wsl'; path: string; host: string; distro: string }
export interface Options {
  autoOrganize: boolean; autoPapers: boolean; autoWeekly: boolean; paperTime: string
  paperDays: number; paperCount: number; topics: string; reminders: boolean
}
export interface Board {
  options: Options; entries: Entry[]; sources: Record<string, Source[]>; hosts: Record<string, string[]>
  jobs: Partial<Record<Job, {date?: string; status: string; at: number; message: string}>>
}
export const desk = reactive({
  data: undefined as Board | undefined,
  panel: '' as Panel, id: '', kind: 'task' as Kind, tab: 'project' as Tab, forProject: '',
  pending: false, problem: '', loadError: '', back: '' as Panel, job: '' as Job | '',
})
export const all = computed(() => desk.data?.entries || [])
export const projects = computed(() => all.value.filter(r => r.kind === 'project' && r.status === 'active'))
export const record = computed(() => byId(desk.id))
export const byId = (id?: string) => id ? all.value.find(r => r.id === id) : undefined
export const tabFor = (kind: Kind) => kind === 'idea' ? 'note' : kind
export function show(panel: Panel, row?: Entry, back: Panel = '') {
  desk.problem = ''
  desk.id = row?.id || ''
  desk.panel = panel
  desk.back = back
}
export function make(kind: Kind, project = '') {
  desk.kind = kind
  desk.forProject = project
  show('edit')
}
export function message(e: unknown) {
  return e instanceof Error && e.message !== 'Failed to fetch' ? e.message : '暂时连不上本机知己，请重试。'
}
let sequence = 0
export function clearDesk() {
  ++sequence
  show('')
  desk.data = undefined
  desk.job = desk.forProject = desk.loadError = ''
  desk.tab = 'project'
}
export async function loadDesk() {
  const n = ++sequence
  try {
    const data = await api<Board>('research')
    if (n !== sequence) return
    desk.data = data
    desk.loadError = ''
    if (desk.id && !record.value) show('')
  } catch (e) {
    if (n !== sequence) return
    if (e instanceof AccessDenied) clearDesk()
    desk.loadError = message(e)
  }
}
export function dayKey(d: Date) {
  return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-')
}
export function when(text?: string, today = dayKey(new Date())) {
  if (!text) return ''
  const [d, time] = text.split('T')
  const delta = Math.round((Date.parse(d) - Date.parse(today)) / 86400000)
  const label = delta === 0 ? '今天' : delta === 1 ? '明天' : delta === -1 ? '昨天' : d.slice(5).replace('-', '月') + '日'
  return label + (time && time !== '23:59' ? ' ' + time : '')
}
export function compare(a: Entry, b: Entry) {
  const pinned = Number(!!b.pinned) - Number(!!a.pinned)
  if (a.kind !== 'task' || b.kind !== 'task' || a.status !== 'active' || b.status !== 'active')
    return pinned || b.ts - a.ts
  const priority = { high: 0, normal: 1, low: 2 }
  const urgent = (r: Entry) => r.due && r.due.slice(0,10) <= dayKey(new Date()) ? 0 : 1
  return urgent(a) - urgent(b) || pinned || priority[a.priority || 'normal'] - priority[b.priority || 'normal']
    || (a.due || 'z').localeCompare(b.due || 'z') || b.ts - a.ts
}
export const tasks = computed(() => all.value.filter(r => r.kind === 'task' && r.status === 'active').sort(compare))
export const reading = computed(() => all.value.filter(r => r.kind === 'paper' && r.status === 'active'))
export const currentWeek = computed(() => all.value.find(r => r.kind === 'weekly' && r.status === 'active'))

type Bridge = { postMessage: (type: string) => void
  addEventListener: (name: 'message', callback: (e: MessageEvent) => void) => void
  removeEventListener: (name: 'message', callback: (e: MessageEvent) => void) => void }
export const host = (window as Window & { chrome?: { webview?: Bridge } }).chrome?.webview
