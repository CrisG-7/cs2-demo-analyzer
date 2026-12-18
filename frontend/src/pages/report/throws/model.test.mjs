import assert from 'node:assert/strict'
import test from 'node:test'
import { closest, defaults, grid, inCircle, matches, phase, time } from './model.ts'

test('release windows are half-open and independent of display rounding', () => {
  const t = [null, -1, 0, 19.999, 20, 59.999, 60]
  assert.deepEqual(t.map(phase), [0, 0, 1, 1, 2, 2, 3])
  assert.equal(time(19.999), time(20))
  assert.equal(time(59.999), time(60))
  assert.equal(time(null), '—')
})

test('filters intersect actual player, side and full round number', () => {
  const throws = [
    { player: 'a', side: 'T', round: 31 }, { player: 'b', side: 'T', round: 31 },
    { player: 'a', side: 'CT', round: 3 }, { player: 'a', side: 'T', round: 32 },
  ]
  assert.equal(throws.filter(t => matches(defaults, t)).length, 4)
  assert.deepEqual(throws.filter(t => matches({ player: 'a', side: 'T', round: 31 }, t)), [throws[0]])
})

test('hit is strictly under 35, area includes 36 and excludes different floors', () => {
  const center = { x: 653, y: 441, floor: 'upper' }
  const points = [center, { ...center, x: 617 }, { ...center, x: 616.99 }, { ...center, floor: 'lower' }, null]
  const items = points.map(end => ({ end, start: null }))
  assert.equal(grid(center), 'K7')
  assert.equal(grid(points[1]), 'J7')
  assert.equal(grid({ x: 1023, y: 1023 }), 'P16')
  assert.equal(closest(items, 'end', { ...center, x: 688 }), undefined)
  assert.equal(closest(items, 'end', { ...center, x: 687.9 }), items[0])
  assert.deepEqual(inCircle(items, 'end', center), items.slice(0, 2))
  assert.deepEqual(inCircle(items, 'start', center), [])
})
