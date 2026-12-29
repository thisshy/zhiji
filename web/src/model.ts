import { phone } from './phone'

export type Page = 'today' | 'insights' | 'research' | 'growth' | 'me'
export interface Ref {
  tid: string
  mid: string
  title: string
  ts: number
}
export interface Hit extends Ref {
  match?: 'text' | 'title' | 'semantic'
  count?: number
  text: string
  role: string
}
export interface Letter {
  id: string
  title: string
  date: string
  ts: number
  paragraphs: string[]
  refs: Ref[]
  read: boolean
}
export interface Journey {
  id: string
  title: string
  ts: number
  date: string
  local?: boolean
  steps: { stage: string; text: string; ref: Ref }[]
  opinion?: string
  earlier?: string
  earlierDate?: string
  revision?: string
}
export type Progress = '' | 'later' | 'done' | 'mute'
export const progressNames = { done: '已解决', mute: '不再提醒', later: '以后再聊' }
export interface Feedback {
  status?: Progress
  until?: number
  replaces?: string
  changes?: { text: string; vote: string; ts: number }[]
  star?: boolean
  vote?: string
  note?: string
  ts?: number
}
export interface Exchange {
  id: string
  text: string
  reply: string
  citations: Ref[]
  ts: number
  useAnswer: boolean
}
export interface Item {
  id: string
  title: string
  date: string
  ts: number
  order: number
  area: string
  lead: string
  refs: Ref[]
  feedback: Feedback
  replacedBy?: string
}
export interface Insight extends Item {
  talk: Exchange[]
  pinned?: boolean
  kind: string
  reason: string
  action: string
}
export interface Question {
  talk: Exchange[]
  pinned?: boolean
  id: string
  prompt: string
  date: string
  ts: number
  hint: string
  refs: Ref[]
  answer?: { skip: boolean; text: string; ts: number }
}
export interface Report {
  id: string
  period: string
  title: string
  start: string
  end: string
  lead: string
  ts: number
  sections: { title: string; lead: string; refs: Ref[] }[]
}
export interface Day {
  date: string
  ts: number
  keys: string[]
  origin: string
  sampleCount: number
  totalThreads: number
}
export interface Prefs {
  name: string
  enabled: boolean
  notify: boolean
  time: string
}
export interface Profile {
  model: string
  effort: string
}
export interface ModelInfo {
  id: string
  name: string
  efforts: string[]
  defaultEffort: string
}
export interface Catalog {
  configured: string
  effort: string
  models: ModelInfo[]
}
export interface Access {
  agents: boolean
  codexMemory: boolean
  memoryScope: 'mine' | 'native'
  ownMemory: boolean
  history: boolean
  feedback: boolean
  writeMemory: boolean
  keepThreads: boolean
  actions: boolean
}
export interface AnalysisOptions {
  access: Access
  daily: Profile
  same: boolean
  report: Profile
  tone: string
  count: number
  focus: string
  letters: boolean
  intervalDays: number
  autoReport: boolean
  outcomes: boolean
}
export interface Thread {
  manual?: boolean
  id: string
  title: string
  owner: 'mine' | 'unknown' | 'other'
  reason: string
  updated: number
  archived: boolean
}
export interface Message {
  quotes?: [string,string][]
  id: string
  tid: string
  role: string
  text: string
  ts: number
}
export interface Conversation {
  total: number
  thread: Thread
  messages: Message[]
  begin: number
  end: number
}
export interface View {
  rev: string
  libraryRev: string
  device: string
  deviceName: string
  today: string
  nextAnalysisDay: string
  version: string
  prefs: Prefs
  analysisOptions: AnalysisOptions
  paused: boolean
  desktop: { background: boolean; startup: boolean }
  lastModel: {
    globalLoaded?: boolean
    memoryMode?: 'mine' | 'native' | 'off'
    memoryCount?: number
    summaryAvailable?: boolean
    eligible?: boolean
    threadId?: string
    localContinuation?: boolean
    model?: string
    effort?: string
    period?: string
    at?: number
  }
  days: Day[]
  insights: Insight[]
  questions: Question[]
  reports: Report[]
  letters: Letter[]
  memories: Item[]
  mobile: boolean
  researchAvailable?: boolean
  remoteUrl: string
  peerUrl: string
  mobileEnabled: boolean
  mobileReady: boolean
  lastScan: number
  lastAnalysis: { status?: string; message?: string; at?: number; period?: string }
  talkStatus: { id?: string; status?: string; message?: string }
  running: Record<string, number>
  stats: { threads: number; total: number; unknown: number; other: number; archived: number; since: number }
  search: { backend: string; count: number; vectors: number; ready: boolean }
}
export class AccessDenied extends Error {}
export class VpnRequired extends Error {}
export async function api<T = any>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let data = body === undefined ? undefined : JSON.stringify(body)
  const headers: Record<string, string> = { 'X-Zhiji': '1', 'Content-Type': 'application/json' }
  if (phone?.independent && data !== undefined) {
    const id = window.ZhijiBody?.prepare(data)
    if (!id) throw new Error('消息未发出，请稍后重试。')
    headers['X-Zhiji-Request'] = id
    data = undefined
  }
  const r = await fetch('/api/' + path, {
    signal,
    method: body === undefined ? 'GET' : 'POST',
    headers,
    cache: 'no-store',
    body: data,
  })
  if (import.meta.env.MODE === 'android' && r.status === 503 && r.statusText === 'VPN unavailable')
    throw new VpnRequired('Clash 保持开启，知己用独立连接。')
  if (phone?.independent && r.status === 403) throw new AccessDenied()
  if (phone?.independent && r.status === 502) throw new Error('暂时连不上电脑，请稍后重试。')
  if (r.status === 401) throw new AccessDenied('此手机暂未获准访问')
  if (!r.ok) {
    const e = await r.json().catch(() => null)
    throw new Error(typeof e?.detail === 'string' ? e.detail : '操作暂时未完成，请重试')
  }
  return await r.json()
}
// Keep imported records untouched. Hide clipboard spacing artifacts in previews only.
export const preview = (s: string) =>
  s
    .replace(/&(?:#x20|#32|nbsp);/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim()
export const num = (n: number) => n.toLocaleString('zh-CN')
export const two = (n: number) => String(n).padStart(2, '0')
export const stamp = (ts: number) => new Date(ts * 1000)
export const moment = (ts: number | undefined, full = false) => {
  if (!ts) return '暂无'
  const d = stamp(ts)
  return (
    (full ? d.getFullYear() + '年' : '') +
    (d.getMonth() + 1) +
    '月' +
    d.getDate() +
    '日 ' +
    two(d.getHours()) +
    ':' +
    two(d.getMinutes())
  )
}
export function frequency(days: number) {
  return days === 1 ? '每天' : '每 ' + days + ' 天'
}
export function label(iso: string, year = false) {
  const [y, m, d] = iso.split('-')
  return (year ? y + '年' : '') + (m ? Number(m) + '月' : '') + (d ? Number(d) + '日' : '')
}
