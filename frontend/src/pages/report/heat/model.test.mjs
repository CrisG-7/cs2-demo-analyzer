import assert from 'node:assert/strict'
import { test } from 'node:test'
import { defaults, resetFilters, filterRounds, groupLabel, rank, replayAt, totalLabel } from './model.ts'

const visit = (place, dt, seconds = 3) => ({
  place, area: 'Middle', floor: 'upper', seconds, samples: [[20, 20, dt / 2], [25, 30, dt / 2]],
})
const sample = [
  { round: 1, side: 'CT', complete: false, replay: true, visits: [visit('a', 5)], events: [] },
  { round: 2, side: 'T', complete: true, replay: true, visits: [visit('b', 4)], events: [] },
  { round: 3, side: 'T', complete: false, replay: false, visits: [], events: [] },
]
test('H02 筛选使用本人出场局、实际阵营和对方购买交集', () => {
  const rounds = ['pistol', 'full', 'force', 'half'].map((buy, i) => ({
    round: i + 1, teams: { A: { buy }, B: { buy: 'eco' } },
  }))
  const pick = (f) => filterRounds({ rounds: sample, team: 'B' }, rounds, { ...defaults, ...f }).map((r) => r.round)
  assert.deepEqual(pick({ side: 'T', round: 2, buy: 'full' }), [2])
  assert.deepEqual(pick({ side: 'T', round: 2, buy: 'limited' }), [])
  assert.deepEqual(pick({ buy: 'limited' }), [3])
  assert.deepEqual(pick({ buy: 'pistol' }), [1])
  assert.deepEqual(pick({ buy: 'eco' }), [])
})

test('H05 H10 到访按局计数，逐点分母，按未舍入停留时长打破并列', () => {
  const { groups: [a, b], count } = rank(sample, 'visits')
  assert.deepEqual([a.place, a.value, count - a.missing], ['a', 1, 2])
  assert.deepEqual([b.place, b.value, count - b.missing], ['b', 1, 1])
  assert.equal(rank(sample, 'time').groups[0].value, 5)
  assert.equal(replayAt(a.rows[0]), 3)
  assert.equal(totalLabel(.001, 'time'), '<1s')
  assert.equal(totalLabel(59.996, 'time'), '01:00')
})

test('H07 H11 本人无坐标只列事件，单局同点多次保留，按本人事件定位', () => {
  const hit = { mode: 'kills', place: 'b', floor: 'lower', point: [30, 30], seconds: 2 }
  const events = [hit, { ...hit, point: null, unlocated: true }, { ...hit, seconds: 22.65625 },
    { ...hit, floor: 'upper', outside: true }]
  const { groups, dots } = rank([{ ...sample[0], events, unknown: [] }], 'kills')
  assert.equal(dots.length, 3)
  assert.deepEqual(groups.map((x) => x.rows.length), [2, 1, 1])
  assert.deepEqual(groups[0].rows.map(replayAt), [0, 17.65625])
  assert.equal(replayAt(groups[1].rows[0]), null)
  assert.equal(groups[2].key, 'missing')
  assert.equal(replayAt(groups[2].rows[0]), 0)
})

test('H06 同名大区与精确点位按证据归组，切换语言不变更原始记录', () => {
  const names = { point: { zh: '中远匪口', en: 'Top Mid' }, TopofMid: { zh: '中远匪口', en: 'Top Mid' } }
  for (const mode of ['kills', 'deaths']) {
    const base = { mode, area: 'TopofMid', floor: 'upper' }
    const events = [{ ...base, place: 'point', point: [743, 500], seconds: 1450 / 64 },
      { ...base, place: null, point: [656, 445], seconds: 3246 / 64 },
      { ...base, place: null, point: [656, 445], seconds: 3258 / 64 }]
    const { groups, dots } = rank([{ ...sample[0], events, unknown: [] }], mode)
    assert.equal(dots.length, 3)
    const labels = (lang) => groups.map((g) => groupLabel(g, groups, names, lang, '', ''))
    assert.deepEqual(labels('zh'), ['中远匪口 · 大区', '中远匪口'])
    assert.deepEqual(labels('en'), ['Top Mid · Area', 'Top Mid'])
    assert.deepEqual(groups.map((g) => g.rows.map(replayAt)), [[45.71875, 45.90625], [17.65625]])
  }
})

test('H10 缺地名时仅扣除可能且没有其他到访证据的点位，注明局号', () => {
  const partial = { ...sample[0], possible: ['a', 'b'] }
  const reference = { ...sample[1], visits: [visit('b', 4), visit('c', 3)] }
  const { groups, count } = rank([partial, reference], 'visits')
  assert.equal(count, 2)
  assert.deepEqual(groups.map((g) => [g.place, g.value, count - g.missing, g.missingRounds]), [
    ['a', 1, 2, []], ['b', 1, 1, [1]], ['c', 1, 2, []],
  ])
})

test('H13 空结果重置同时清除三个条件，保留当前模式和展开状态', () => {
  const filters = { mode: 'kills', side: 'T', round: 2, buy: 'limited', more: true }
  const restored = { ...filters, ...resetFilters }
  assert.deepEqual(restored, { mode: 'kills', side: 'all', round: 0, buy: 'all', more: true })
  assert.equal(filterRounds({ rounds: sample, team: 'B' }, [], restored).length, sample.length)
})
