import type { Catalog, Profile } from './model'
const levels: Record<string, string> = {
  none: '关闭',
  minimal: '极低',
  low: '低',
  medium: '中等',
  high: '高',
  xhigh: '极高',
  max: '最大',
  ultra: '超高',
  persistent: '持续',
}
export function strength(id: string) {
  return levels[id] ? levels[id] + ' · ' + id : id || '默认'
}
export function description(p: Profile, data?: Catalog) {
  const id = p.model || data?.configured || ''
  const model = data?.models.find((m) => m.id === id)
  const effort = p.effort || (p.model ? model?.defaultEffort : data?.effort)
  return (model?.name || id || '跟随 Codex') + ' · ' + (levels[effort || ''] || effort || '默认')
}
export function mismatch(p: Profile, data?: Catalog) {
  if (!data) return false
  const model = data.models.find((m) => m.id === (p.model || data.configured))
  return !model ? !!p.model : !!(p.effort && model.efforts.length && !model.efforts.includes(p.effort))
}
