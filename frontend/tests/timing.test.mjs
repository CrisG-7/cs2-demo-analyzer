import assert from 'node:assert/strict'
import test from 'node:test'

import i18next from 'i18next'
import en from '../src/i18n/en.json' with { type: 'json' }
import mapEn from '../src/i18n/map.en.json' with { type: 'json' }
import mapZh from '../src/i18n/map.zh.json' with { type: 'json' }
import zh from '../src/i18n/zh.json' with { type: 'json' }
import { attackGroups, routeGroups, sample } from '../src/pages/report/positions/model.ts'
import { entryInRound, entryLabels, plantLabels } from '../src/pages/report/timing.ts'

const i18n = i18next.createInstance()
await i18n.init({
  resources: { zh: { translation: { ...zh, map: mapZh } }, en: { translation: { ...en, map: mapEn } } },
  lng: 'zh',
  fallbackLng: false,
})
const chinese = i18n.getFixedT('zh')
const english = i18n.getFixedT('en')
const entry = {
  reason: 'plant', site: 'A', route: 'Connector', pace: 'normal', seconds: 36, estimated: true,
  snapshot: { target: 36, sampled: 35.875 },
}
const end = 40.92
const detail = {
  planted: true, plant_recorded: true, bomb_site: 'A', plant_seconds: 36, plant_estimated: true,
  end_seconds: end,
}

test('仅有估算触发时进点与下包均标记，进点时间不替换成取样时刻', () => {
  const event = entryInRound({ entry, end })
  for (const [t, marker] of [[chinese, '估算'], [english, 'Estimated']]) {
    assert.deepEqual(entryLabels(event, t), { time: '00:36', marker })
    assert.deepEqual(plantLabels(detail, t), { site: 'A', time: '00:36.00', marker })
  }
  assert.equal(event.snapshot.sampled, 35.875)
})

test('有更早或同刻实测证据，进点和下包估算标记独立，兼容无标记的旧明细', () => {
  for (const reason of ['carrier', 'group', 'plant']) {
    const event = entryInRound({ entry: { ...entry, reason, estimated: false }, end })
    assert.deepEqual(entryLabels(event, chinese), { time: '00:36', marker: null })
  }
  const early = entryInRound({ entry: { ...entry, seconds: 30.125, reason: 'carrier', estimated: undefined }, end })
  assert.deepEqual(entryLabels(early, chinese), { time: '00:30.125', marker: null })
  assert.equal(early.pace, 'normal')
  assert.equal(plantLabels({ ...detail, planted: undefined }, chinese).marker, '估算')
  assert.equal(plantLabels({ ...detail, plant_estimated: false }, chinese).marker, null)
})

test('冻结结束和回合结束均有效，越界、无穷和缺失时间不用舍入或截断补齐', () => {
  for (const seconds of [0, end]) {
    assert.equal(entryInRound({ entry: { ...entry, seconds }, end }).seconds, seconds)
    assert.equal(plantLabels({ ...detail, plant_seconds: seconds }, english).marker, 'Estimated')
  }
  for (const seconds of [-0.0001, end + 0.0001, 45, null, NaN, Infinity]) {
    const event = entryInRound({ entry: { ...entry, seconds }, end })
    assert.equal(event.reason, 'missing')
    assert.equal(event.snapshot, null)
    assert.deepEqual(entryLabels(event, chinese), { time: '—', marker: null })
    assert.deepEqual(plantLabels({ ...detail, plant_seconds: seconds }, chinese),
      { site: 'A', time: '未记录', marker: null })
  }
  assert.equal(entryInRound({ entry, end: null }).reason, 'missing')
  assert.equal(plantLabels({ ...detail, end_seconds: null }, english).time, 'Not recorded')
})

test('越界进点排除出可判定样本，不保留路线、节奏或包点，不影响第 20 秒站位', () => {
  const row = { round: 3, end, entry: { ...entry, seconds: 45 }, setup: { T: { target: 20 } } }
  const report = {
    focus: 'B', rounds: [{ round: 3, teams: { B: { side: 'T' }, A: { buy: 'half' } } }],
    advanced: { evidence: { 3: row } },
  }
  const { rows } = sample(report, 'A', { side: 'T', buy: 'force' })
  assert.deepEqual(attackGroups(rows).map((g) => g.key), ['missing'])
  assert.deepEqual(routeGroups(rows).map((g) => g.key), ['missing'])
  assert.equal(rows[0].entry.pace, 'missing')
  assert.equal(rows[0].entry.route, null)
  assert.equal(rows[0].entry.site, null)
  assert.equal(rows[0].setup.T.target, 20)
  assert.equal(row.entry.seconds, 45)
})

test('区分确认未下包、未知和已知下包但无包点与时刻，兼容只有回合结果的明细', () => {
  const empty = { bomb_site: null, plant_seconds: null, plant_estimated: null, end_seconds: end }
  assert.deepEqual(plantLabels({ ...empty, planted: false, plant_recorded: true }, english),
    { site: 'No plant', time: null, marker: null })
  assert.deepEqual(plantLabels({ ...empty, plant_recorded: false }, english),
    { site: 'Not recorded', time: null, marker: null })
  for (const fact of [{ planted: true }, { win_reason: 'target_bombed' }, { win_reason: 'bomb_defused' }]) {
    assert.deepEqual(plantLabels({ ...empty, ...fact }, chinese),
      { site: '未记录', time: '未记录', marker: null })
  }
})
