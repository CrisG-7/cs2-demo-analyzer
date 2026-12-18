import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import { heatData, replayData, throwData, throwsData } from '../src/lib/routes.ts'
import { frameAt, focusAt, highlights, locate } from '../src/pages/report/replay/model.ts'
import a from '../public/example/A.json' with { type: 'json' }
import b from '../public/example/B.json' with { type: 'json' }

function sample(url) {
  assert.ok(url.startsWith('/example/'))
  const body = readFileSync(new URL('../public' + url, import.meta.url), 'utf8')
  assert.doesNotMatch(body, /7656\d{13}|\.dem\b|\/Users\/|https?:|_blob\//)
  return JSON.parse(body)
}

const replay = (round) => sample(replayData('example', round))

test('G04–G06 同场双方的经济段只标出关键行，精选不改变顺序', () => {
  assert.deepEqual(b.buys.map(({ rounds, wins }) => [rounds.length, wins]), [[11, 4], [1, 1], [6, 2], [1, 0], [2, 1]])
  assert.deepEqual(b.segments.filter((s) => s.featured).flatMap((s) => s.rows.map((r) => r.round)), [3, 5, 9])
  const decisions = b.segments.flatMap((s) => s.rows)
  assert.deepEqual(decisions.filter((k) => k.eco_end), [{ round: 6, eco_end: 7 }])
  assert.equal(decisions.filter((k) => k.cash != null).length, 5)
  assert.ok(decisions.some((k) => k.round === 5 && k.upset === 'B' && k.cash === 2930 && k.left === 460))
  assert.ok(a.segments.flatMap((s) => s.rows).some((k) => k.round === 13 && k.eco_end === 14))
})

test('R05 累计助攻在对应击杀发生后才增加，回拖、重播均按原始事件时刻还原', () => {
  const data = replay(5)
  const getStats = (t) => frameAt(data, t).players.find((p) => p.id === 'p03').stats
  for (let i = 0; i < 2; i++) {
    assert.deepEqual(getStats(53.34375), [2, 4, 0])
    assert.deepEqual(getStats(53.359375), [2, 4, 1])
  }
  const r1 = replay(1)
  const hit = highlights(r1).find((e) => e.type === 'kill')
  assert.deepEqual(locate(r1, hit), { seconds: 8.484375, player: 'p08', floor: 'upper' })
})

test('R07–R10 冻结段护甲、再次受闪和下包倒计时只使用当时证据', () => {
  const data = replay(15)
  const players = frameAt(data, data.start).players
  const kit = (id) => players.find((p) => p.id === id).gear
  assert.ok(kit('p01').armor && kit('p01').helmet)
  assert.ok(kit('p03').armor && !kit('p03').helmet)
  assert.equal(kit('p09').armor, 0)
  const flashed = frameAt(data, 18.83).players.filter((p) => p.flash > 0)
  assert.deepEqual(flashed.map((p) => p.id), ['p03', 'p06', 'p08', 'p10'])
  for (const p of frameAt(data, 19.01).players) {
    const ends = data.events.filter((e) => e.event === 'blind' && e.target === p.id && e.seconds <= 19.01)
      .map((e) => e.seconds + e.duration)
    assert.equal(p.flash, p.alive ? Math.max(19.01, ...ends) - 19.01 : 0)
  }
  const r16 = replay(16)
  assert.equal(r16.c4Estimated, true)
  assert.equal(frameAt(r16, 71.265625).clock, 41)
  assert.equal(frameAt(r16, 112).bomb.event, 'finish_plant')
  assert.equal(frameAt(r16, 112.265625).bomb.event, 'explode')
})

test('R12 交火起点优先选本人所在层，缺少该帧再看目标事件，不跨层插值', () => {
  const sample = (t, layer) => [t, [1, 2, layer], 0, 100, false, null, true]
  const data = { period: 0.125, roster: [{ id: 'p01', samples: [sample(1, 'lower'), sample(1.125, 'upper')] }] }
  assert.equal(focusAt(data, 'p01', 1.1, 'upper'), 'lower')
  assert.equal(focusAt(data, 'p01', 1.125, 'lower'), 'upper')
  assert.equal(focusAt(data, 'p01', 2, 'lower'), 'lower')
})

test('H06 交火保留本人坐标与每次时刻，具体报点和同名大区分开', () => {
  for (const { id, team } of b.roster) {
    const heat = sample(heatData('example', id))
    assert.equal(heat.team, team)
    assert.equal(heat.rounds.length, 21)
  }
  const kills = sample(heatData('example', 'p01')).rounds[1].events.filter((e) => e.mode === 'kills')
  const death = sample(heatData('example', 'p09')).rounds[1].events.find((e) => e.mode === 'deaths')
  assert.deepEqual(kills.map((e) => e.seconds), [22.65625, 50.71875, 50.90625])
  assert.deepEqual(kills.map((e) => Boolean(e.place)), [true, false, false])
  assert.ok(kills.every((e) => e.area === 'TopofMid'))
  assert.equal(kills[0].seconds, death.seconds)
  assert.notDeepEqual(kills[0].point, death.point)
})

test('U01–U12 单颗详情、列表和 21 局回放的投掷标识、人员和轨迹完全一致', () => {
  const index = sample(throwsData('example')).throws
  const byId = new Map(index.map((item) => [item.id, item]))
  assert.equal(index.length, 320)
  assert.equal(byId.size, 320)
  for (let n = 1; n <= 21; n++) {
    const match = replay(n)
    assert.equal(match.round, n)
    assert.equal(match.roster.length, 10)
    for (const item of match.throws) {
      assert.equal(item.round, n)
      assert.equal(item.player, byId.get(item.id).player)
      assert.equal(item.seconds, byId.get(item.id).seconds)
      assert.deepEqual(sample(throwData('example', item.id)), item)
      byId.delete(item.id)
    }
  }
  assert.equal(byId.size, 0)
})
