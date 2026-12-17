import assert from 'node:assert/strict'
import test from 'node:test'

import i18next from 'i18next'
import en from '../src/i18n/en.json' with { type: 'json' }
import mapEn from '../src/i18n/map.en.json' with { type: 'json' }
import mapZh from '../src/i18n/map.zh.json' with { type: 'json' }
import zh from '../src/i18n/zh.json' with { type: 'json' }
import { emptyVisits, sortedUtility, utilityCountLabel, utilityRows } from '../src/pages/report/playerRows.ts'

const i18n = i18next.createInstance()
await i18n.init({
  resources: { zh: { translation: { ...zh, map: mapZh } }, en: { translation: { ...en, map: mapEn } } },
  lng: 'zh',
  fallbackLng: false,
})

test('道具按使用过的回合数排序，平手按类别，保留没有用过的类别', () => {
  const utility = { he: [1], fire: [], flash: [2, 3], smoke: [1] }
  assert.deepEqual(sortedUtility(utility), ['flash', 'smoke', 'he', 'fire'])
  assert.deepEqual(sortedUtility({ he: [], fire: [], flash: [], smoke: [] }), ['smoke', 'flash', 'fire', 'he'])
})

test('缺失只影响该类别的分母，按局号分别列出已使用和未记录的回合', () => {
  const habit = {
    utility: { smoke: [12, 6], flash: [12], fire: [], he: [6] },
    utility_missing: { smoke: [], flash: [6], fire: [12, 6], he: [] },
  }
  assert.deepEqual(utilityRows(habit, { smoke: 2, flash: 1, fire: 0, he: 2 }), [
    { type: 'smoke', total: 2, rounds: [6, 12], missing: [] },
    { type: 'flash', total: 1, rounds: [12], missing: [6] },
    { type: 'he', total: 2, rounds: [6], missing: [] },
    { type: 'fire', total: 0, rounds: [], missing: [6, 12] },
  ])
  assert.deepEqual(habit.utility.smoke, [12, 6])
})

test('未确认任何使用仍保留该类别的有效分母和静态缺失局号', () => {
  const habit = {
    utility: { smoke: [], flash: [], fire: [], he: [] },
    utility_missing: { smoke: [], flash: [7], fire: [], he: [] },
  }
  const rows = utilityRows(habit, { smoke: 3, flash: 2, fire: 3, he: 3 })
  assert.deepEqual(rows[1], { type: 'flash', total: 2, rounds: [], missing: [7] })
})

test('道具标签仅确知多投时显示 ×N，旧明细显示下限或缺失', () => {
  const t = i18n.getFixedT('zh')
  const english = i18n.getFixedT('en')
  const person = { utility: { smoke: null, flash: 1, fire: 0, he: 1 }, utility_at_least: ['flash'] }
  assert.equal(utilityCountLabel(person, 'smoke', t), '未记录')
  assert.equal(utilityCountLabel(person, 'flash', t), '至少 1 次')
  assert.equal(utilityCountLabel(person, 'he', t), '')
  person.utility.flash = 2
  assert.equal(utilityCountLabel(person, 'flash', english), 'At least 2 uses')
  person.utility_at_least = []
  assert.equal(utilityCountLabel(person, 'flash', t), '×2')
  person.utility = null
  assert.equal(utilityCountLabel(person, 'flash', t), '未记录')
})

test('常去位置区分未参加某阵营与参加后无可靠报点', () => {
  const habit = { rounds: [2, 3], ct: [] }
  assert.equal(emptyVisits(habit, 'CT'), '—')
  assert.equal(emptyVisits(habit, 'T'), 'map.missing')
  habit.ct.push(2, 3)
  assert.equal(emptyVisits(habit, 'CT'), 'map.missing')
  assert.equal(emptyVisits(habit, 'T'), '—')
})
