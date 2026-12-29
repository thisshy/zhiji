// Run with Node 22.18+ from web/ using node --test tests/home.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { homeCards, timeOfDay, titleParts } from '../src/home.ts'

const today = '2026-04-01'
const now = new Date(today + 'T12:00:00').getTime() / 1000
const view = { today, insights: [], questions: [], letters: [], analysisOptions: { letters: true } }
const talk = { id: 'i1', feedback: {}, talk: [{ ts: now - 20 }] }
const insight = { id: 'i2', feedback: {}, talk: [] }
const question = { id: 'q', prompt: '后来呢？', talk: [] }
const paper = { kind: 'paper', status: 'active', id: 'p', created: now - 86400 }
const letter = { id: 'l', ts: now - 1, read: false }

test('local daylight boundaries and natural title breaks', () => {
  assert.deepEqual([0, 4, 5, 9, 10, 16, 17, 18, 19, 23].map(timeOfDay),
    ['night','night','dawn','dawn','day','day','dusk','dusk','night','night'])
  assert.deepEqual(titleParts('回到湖边，后来看到星星了吗？'), ['回到湖边，', '后来看到星星了吗？'])
})

test('an active thread uses the same topic, once, followed by the other cards', () => {
  const cards = homeCards({ ...view, insights: [talk, insight] }, [insight, talk], question, [paper], now)
  assert.deepEqual(cards.map(c => c.kind), ['talk', 'insight', 'paper'])
  assert.equal(cards[0].item, talk)
  const newest = { ...question, talk: [{ ts: now }] }
  assert.equal(homeCards({ ...view, insights: [talk], questions: [newest] }, [], newest, [], now)[0].item, newest)
})

test('dismissed or skipped items stay hidden and snoozes expire', () => {
  for (const feedback of [{ status: 'done' }, { status: 'mute' }, { status: 'later', until: now + 1 }, { vote: 'disagree' }]) {
    const item = { ...talk, feedback }
    const skipped = { ...question, answer: { skip: true }, talk: [{ ts: now }] }
    assert.deepEqual(homeCards({ ...view, insights: [item], questions: [skipped] }, [item], skipped, [], now), [])
  }
  const item = { ...talk, feedback: { status: 'later', until: now - 1 } }
  assert.equal(homeCards({ ...view, insights: [item] }, [item], undefined, [], now)[0].kind, 'talk')
})

test('new mail yields to an existing thread after reading or disabling letters', () => {
  const data = { ...view, insights: [talk], letters: [letter] }
  assert.deepEqual(homeCards(data, [], undefined, [], now).map(c => c.kind), ['letter', 'talk'])
  assert.equal(homeCards({ ...data, letters: [{ ...letter, read: true }] }, [], undefined, [], now)[0].kind, 'talk')
  assert.equal(homeCards({ ...data, analysisOptions: { letters: false } }, [], undefined, [], now)[0].kind, 'talk')
})

test('old chats give way to new material and archived papers do not appear', () => {
  const old = { ...talk, talk: [{ ts: now - 5 * 86400 }] }
  const data = { ...view, insights: [old, insight] }
  assert.equal(homeCards(data, [insight], undefined, [], now)[0].kind, 'insight')
  assert.equal(homeCards(data, [], undefined, [paper], now)[0].kind, 'paper')
  assert.equal(homeCards(view, [], question, [{ ...paper, status: 'done' }], now)[0].kind, 'question')
  assert.deepEqual(homeCards(view, [], undefined, [], now), [])
})
