import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import { eventClock } from '../src/lib/format.ts'
import { outcome, sectionRows } from '../src/pages/report/results.ts'

test('击杀与结束时间保留百分位并正确进位', () => {
  assert.equal(eventClock(10.515625), '00:10.52')
  assert.equal(eventClock(21.3), '00:21.30')
  assert.equal(eventClock(31.34), '00:31.34')
  assert.equal(eventClock(31.38), '00:31.38')
  assert.equal(eventClock(59.9999), '01:00.00')
})

test('换队反转输赢，平局和未知单列，均不给双方加分', () => {
  const rounds = [
    { round: 25, winner: 'B' },
    { round: 26, winner: null, win_reason: 'round_draw' },
    { round: 27, winner: null, win_reason: null },
    { round: 28, winner: 'A', win_reason: 't_surrender' },
  ]
  assert.deepEqual(rounds.map((item) => outcome(item, 'A')), ['lost', 'draw', 'unknown', 'won'])
  assert.deepEqual(rounds.map((item) => outcome(item, 'B')), ['won', 'draw', 'unknown', 'lost'])
  const sections = [
    { overtime: 1, half: 1, rounds: [25, 26, 27], sides: { A: 'T', B: 'CT' } },
    { overtime: 1, half: 2, rounds: [28], sides: { A: 'CT', B: 'T' } },
  ]
  const [first, second] = sectionRows(rounds.toReversed(), sections)
  assert.deepEqual(first.score, { A: 0, B: 1 })
  assert.deepEqual(second.score, { A: 1, B: 0 })
  assert.deepEqual(first.items.map((item) => item.round), [25, 26, 27])
  assert.equal(second.sides.A, 'CT')
})

test('本地图标都与来源清单中的原始 Git blob 一致', () => {
  const root = new URL('../public/icons/', import.meta.url)
  const sources = readFileSync(new URL('SOURCES.md', root), 'utf8')
  const files = [...sources.matchAll(/\x60((?:equipment|deathnotice)\/\w+\.svg)\x60 \| \x60([a-f0-9]{40})\x60/g)]
  assert.ok(files.length > 0)
  for (const [, path, hash] of files) {
    const data = readFileSync(new URL(path, root))
    const actual = createHash('sha1').update(`blob ${data.length}\0`).update(data).digest('hex')
    assert.equal(actual, hash, path)
  }
})
