import assert from 'node:assert/strict'
import test from 'node:test'

import { sortedUtility, sortedZones } from '../src/pages/report/playerRows.ts'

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
