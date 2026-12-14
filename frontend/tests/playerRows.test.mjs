import assert from 'node:assert/strict'
import test from 'node:test'

import i18next from 'i18next'
import en from '../src/i18n/en.json' with { type: 'json' }
import mapEn from '../src/i18n/map.en.json' with { type: 'json' }
import mapZh from '../src/i18n/map.zh.json' with { type: 'json' }
import zh from '../src/i18n/zh.json' with { type: 'json' }
import {
  emptyPosition, emptyUtility, sortedUtility, sortedZones, utilityDetails, utilityRows,
} from '../src/pages/report/playerRows.ts'

const i18n = i18next.createInstance()
await i18n.init({
  resources: { zh: { translation: { ...zh, map: mapZh } }, en: { translation: { ...en, map: mapEn } } },
  lng: 'zh',
  fallbackLng: false,
})

test('道具按使用过的回合数排序，平手按类别，保留没有用过的类别', () => {
  const utility = { he: [1], fire: [], flash: [2, 3], smoke: [1] }
  assert.deepEqual(sortedUtility(utility), ['flash', 'smoke', 'he', 'fire'])
})

test('并列守位按地图顺序分列，保留各区依据，不显示无人站过的区域', () => {
  const zones = { B: [2, 5], A: [1, 4], spawn: [], mid: [3, 6, 7] }
  assert.deepEqual(sortedZones(zones, ['A', 'mid', 'B', 'spawn']), [
    ['mid', [3, 6, 7]], ['A', [1, 4]], ['B', [2, 5]],
  ])
})

test('部分缺失只影响该类别分母和缺失数，标签保留已确认回合', () => {
  const habit = {
    utility: { smoke: [6, 12], flash: [12], fire: [], he: [6] },
    utility_missing: { smoke: [], flash: [6], fire: [], he: [] },
  }
  assert.deepEqual(utilityRows(habit, { smoke: 2, flash: 1, fire: 2, he: 2 }), [
    { type: 'smoke', total: 2, rounds: [6, 12], missing: 0 },
    { type: 'flash', total: 1, rounds: [12], missing: 1 },
    { type: 'he', total: 2, rounds: [6], missing: 0 },
    { type: 'fire', total: 2, rounds: [], missing: 0 },
  ])
})

test('没有已确认的使用时，卡片区分无适用回合、未使用、记录不完整', () => {
  const habit = { rounds: [6], utility_missing: { smoke: [], flash: [], fire: [], he: [] } }
  assert.equal(emptyUtility({ rounds: [] }), '—')
  assert.equal(emptyUtility(habit), 'player.unused')
  habit.utility_missing.flash.push(6)
  assert.equal(emptyUtility(habit), 'map.missing')
})

test('回合详情区分未记录、下限和确知次数，保留其他类别', () => {
  const t = i18n.getFixedT('zh')
  const english = i18n.getFixedT('en')
  const person = { utility: { smoke: null, flash: 1, fire: 0, he: 1 }, utility_at_least: ['flash'] }
  assert.equal(utilityDetails(person, t), '烟雾弹 未记录 · 闪光弹 至少 1 次 · 燃烧类道具 ×0 · 高爆手雷 ×1')
  assert.equal(utilityDetails(person, english), 'Smoke Not recorded · Flash At least 1 use · Fire ×0 · HE grenade ×1')
  person.utility.flash = 2
  assert.match(utilityDetails(person, english), /Flash At least 2 uses/)
  person.utility_at_least = []
  assert.match(utilityDetails(person, t), /闪光弹 ×2 .*同类只计 1 回合/)
  person.utility = null
  assert.equal(utilityDetails(person, t), '常用道具 · 未记录')
})

test('仅有提前结束或阵亡的 CT 回合没有适用样本，缺少帧时标未记录', () => {
  const habit = { ended: [1], dead: [], missing: [], unlocated: [] }
  assert.equal(emptyPosition(habit), '—')
  assert.equal(emptyPosition({ ...habit, dead: [3] }), '—')
  assert.equal(emptyPosition({ ...habit, missing: [2] }), 'map.missing')
})
