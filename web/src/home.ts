import type { Insight, Letter, Question, View } from './model'
import type { Entry } from './research'

export function timeOfDay(hour: number) {
  if (hour < 5 || hour >= 19) return 'night'
  if (hour < 10) return 'dawn'
  return hour < 17 ? 'day' : 'dusk'
}
export type Scene = ReturnType<typeof timeOfDay>

export function titleParts(title: string) {
  const cut = title.search(/[，。？！、：]/u) + 1
  return cut >= 4 && title.length - cut >= 4 ? [title.slice(0, cut), title.slice(cut)] : [title]
}

export type HomeCard =
  | { kind: 'insight'; item: Insight }
  | { kind: 'talk'; item: Insight | Question }
  | { kind: 'paper'; item: Entry }
  | { kind: 'letter'; item: Letter }
  | { kind: 'question'; item: Question }

function available(item: Insight | Question, now: number) {
  if ('prompt' in item) return !item.answer?.skip
  const { status, vote, until } = item.feedback
  return !item.replacedBy && vote !== 'disagree' && status !== 'mute' && status !== 'done' &&
    (status !== 'later' || (!!until && until <= now))
}

// Only saved conversations belong here. The original topic id reopens the same chat.
// All dates are local calendar days, while backend timestamps are seconds.
export function homeCards(view: View, articles: Insight[], question: Question | undefined, papers: Entry[], now: number) {
  const cards: HomeCard[] = []
  const midnight = new Date(view.today + 'T00:00:00').getTime() / 1000
  const topics = [...view.insights, ...view.questions]
    .filter(i => i.talk.length && available(i, now) && i.talk.at(-1)!.ts >= midnight - 14 * 86400)
    .sort((a, b) => b.talk.at(-1)!.ts - a.talk.at(-1)!.ts)
  const recent = topics[0]
  const lastTurn = recent?.talk.at(-1)?.ts ?? 0
  const letter = view.analysisOptions.letters ? view.letters.find(l => !l.read) : undefined
  const active = articles.filter(i => available(i, now) && i.id !== recent?.id)
  const reading = papers.filter(p => p.kind === 'paper' && p.status === 'active')
  const day = Math.floor(Date.parse(view.today) / 86400000)
  const paper = reading.find(p => p.pinned) || reading.find(p => p.created >= midnight) ||
    (reading.length ? reading[day % reading.length] : undefined)

  // Keep a fresh conversation first. Older topics remain reachable without
  // displacing a new letter, today's insight or a paper every morning.
  const resume = recent && lastTurn >= midnight - 86400
  if (resume) cards.push({ kind: 'talk', item: recent })
  if (letter) cards.splice(letter.ts > lastTurn ? 0 : cards.length, 0, { kind: 'letter', item: letter })
  const leadPaper = paper && (!active.length || (day % 3 === 0 && paper.created >= midnight))
  if (leadPaper) cards.push({ kind: 'paper', item: paper })
  for (const item of active) cards.push({ kind: 'insight', item })
  if (recent && !resume) cards.push({ kind: 'talk', item: recent })
  if (paper && !leadPaper) cards.push({ kind: 'paper', item: paper })
  if (!cards.length && question && !question.answer) cards.push({ kind: 'question', item: question })
  return cards
}
