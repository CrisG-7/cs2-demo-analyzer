import assert from 'node:assert/strict'
import test from 'node:test'

import { untimedStats } from '../src/pages/report/replay/untimed.ts'

const changes = ['p08', 'p04', 'p03'].map((player, field) => ({ player, field, after: 13.375, by: 13.5, delta: 1 }))

test('无时刻击杀的 K/D/A 随已知存活、暂时不明和已阵亡分别显示，前后拖动不重计', () => {
  const base = [2, 4, 0]
  for (const [time, value] of [[0, 2], [13.375, 2], [13.48, null], [13.5, 3], [50, 3], [13.45, null], [13, 2], [14, 3]]) {
    assert.deepEqual(untimedStats(base, changes, 'p08', time), [value, 4, 0])
    assert.deepEqual(untimedStats(base, changes, 'p04', time), [2, value === null ? null : value + 2, 0])
    assert.deepEqual(untimedStats(base, changes, 'p03', time), [2, 4, value === null ? null : value - 2])
    assert.deepEqual(untimedStats(base, changes, 'p01', time), [2, 4, 0])
  }
  assert.deepEqual(base, [2, 4, 0])
})

test('时间证据缺一端、助攻不完整和历史缺项都不隐式补零', () => {
  const unknown = [{ ...changes[2], delta: null }]
  assert.deepEqual(untimedStats([1, 1, 2], unknown, 'p03', 13), [1, 1, 2])
  assert.deepEqual(untimedStats([1, 1, 2], unknown, 'p03', 20), [1, 1, null])
  assert.deepEqual(untimedStats([1, 1, null], changes, 'p03', 20), [1, 1, null])
  assert.deepEqual(untimedStats([1, 1, 2], [{ ...changes[0], by: null }], 'p08', 20), [null, 1, 2])
  assert.deepEqual(untimedStats([1, 1, 2], [{ ...changes[0], after: null }], 'p08', 1), [null, 1, 2])
  assert.deepEqual(untimedStats([1, 1, 2], undefined, 'p08', 20), [1, 1, 2])
})
