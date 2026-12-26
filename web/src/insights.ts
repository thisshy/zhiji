import { BriefcaseBusiness, Lightbulb, Orbit, BookOpen, NotebookPen, Leaf } from 'lucide-vue-next'
import type { Insight } from './model'
export function accent(i: Insight) {
  return i.area === '职业' ? 'lilac' : i.area === '学习' || i.area === '工作' ? 'amber' : 'mint'
}
export const insightIcon = (i: Insight) =>
  i.area === '职业'
    ? BriefcaseBusiness
    : i.kind === '灵感复活'
      ? Lightbulb
      : i.area === '科研'
        ? Orbit
        : i.area === '学习'
          ? BookOpen
          : i.area === '工作'
            ? NotebookPen
            : Leaf
