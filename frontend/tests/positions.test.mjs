import assert from 'node:assert/strict'
import test from 'node:test'

import report from '../public/example/B.json' with { type: 'json' }
import {
  attackGroups, comparePositions, formations, locationKey, percent, placeName, pushGroups, restoreFilters, routeGroups, sample,
} from '../src/pages/report/positions/model.ts'

const { radar, evidence } = report.advanced
const rounds = (rows) => rows.map((r) => r.round)
const groupRounds = (groups, key) => rounds(groups.find((g) => g.key === key).rows)
const ct = sample(report, 'A', { side: 'CT', buy: 'all' }).rows
const t = sample(report, 'A', { side: 'T', buy: 'all' }).rows

test('先按实际阵营筛选，再取对手经济，强起与半起并集，手枪局仅见于全部', () => {
  assert.equal(ct.length, 9)
  assert.equal(t.length, 12)
  assert.deepEqual(rounds(sample(report, 'A', { side: 'T', buy: 'force' }).rows), [3])
  const extra = { ...report, rounds: [
    { round: 26, pistol: false, teams: { B: { side: 'T', buy: 'full' }, A: { buy: 'force' } } },
    { round: 25, pistol: false, teams: { B: { side: 'T', buy: 'eco' }, A: { buy: 'half' } } },
    { round: 1, pistol: true, teams: { B: { side: 'T', buy: 'pistol' }, A: { buy: 'eco' } } },
  ] }
  const select = (side, buy) => sample(extra, 'A', { side, buy })
  assert.deepEqual(rounds(select('T', 'force').rows), [25, 26])
  assert.deepEqual(rounds(select('T', 'all').rows), [1, 25, 26])
  assert.deepEqual(select('T', 'eco'), { rows: [], hasSide: true })
  assert.deepEqual(select('CT', 'all'), { rows: [], hasSide: false })
  assert.equal(percent(0, 0), '—')
  assert.equal(percent(0, 1), '0%')
})

test('空态恢复保留视图，仅在整场无当前阵营时换边，双方均无局不提供恢复', () => {
  const filters = { side: 'CT', buy: 'force', pace: true }
  assert.deepEqual(restoreFilters(report, filters), { side: 'CT', buy: 'all', pace: true })
  const firstHalf = { ...report, rounds: report.rounds.slice(0, 12) }
  assert.deepEqual(restoreFilters(firstHalf, filters), { side: 'T', buy: 'all', pace: true })
  assert.equal(restoreFilters({ ...report, rounds: [] }, filters), null)
})

test('同阵型保留每局，按局数、首局排序，提前结束和分区不明的回合单列', () => {
  const { groups } = formations(ct, radar.zones)
  assert.deepEqual(groups[0].count, [2, 2, 1])
  assert.deepEqual(rounds(groups[0].rows), [14, 16])
  assert.equal(comparePositions(groups[0].rows), 'different')
  assert.deepEqual(groups.find((g) => g.rows.some((r) => r.round === 13)).count, [2, 1, 0])
  const rows = structuredClone(ct)
  rows[0].setup.CT.status = 'ended'
  rows[1].setup.CT.status = 'unknown_zone'
  const result = formations(rows, radar.zones)
  assert.equal(result.known, 7)
  assert.deepEqual(result.groups.slice(-2).map((g) => g.rows[0].round), [13, 14])
  assert.equal(formations(ct, []).known, 0)
})

test('同组按人员、状态、楼层、报点和原始坐标判断，缺依据不确认相同', () => {
  const first = evidence[13]
  const second = structuredClone(first)
  const frame = second.setup.CT
  frame.alive.reverse()
  assert.equal(comparePositions([first]), null)
  assert.equal(comparePositions([first, second]), 'same')
  const player = frame.dead[0]
  player.xyz = null
  assert.equal(comparePositions([first, second]), null)
  for (const key of ['place', 'floor', 'id']) {
    const changed = structuredClone(second)
    changed.setup.CT.dead[0][key] = 'other'
    assert.equal(comparePositions([first, changed]), 'different')
  }
  const moved = structuredClone(first)
  moved.setup.CT.alive[0].xyz[0] += 0.001
  assert.equal(comparePositions([first, second, moved]), 'different')
  const swap = structuredClone(first)
  const { alive, dead } = swap.setup.CT
  ;[alive[0].id, dead[0].id] = [dead[0].id, alive[0].id]
  assert.equal(comparePositions([first, swap]), 'different')
})

test('Nuke 只合并斜坡和外场的阵型人数，地点仍单独比较', () => {
  const zones = ['BombsiteA', 'Ramp', 'Outside', 'BombsiteB']
  const rows = structuredClone([evidence[14], evidence[16]])
  for (const row of rows) {
    row.setup.CT.alive.forEach((p, i) => { p.zone = zones[Math.min(i, 3)] })
  }
  rows[1].setup.CT.alive[1].zone = 'Outside'
  const { groups } = formations(rows, zones)
  assert.equal(groups.length, 1)
  assert.deepEqual(groups[0].count, [1, 2, 2])
  assert.equal(comparePositions(rows), 'different')
})

test('前压分区与整局口径分别去重，混合局可通过两区和两种选择找到', () => {
  const ids = radar.pushes.map((z) => z.id)
  const { groups, known } = pushGroups(ct, ids, 'all')
  assert.deepEqual(['solo', 'team', 'none'].map((kind) => known.filter((r) => r.push.reason === kind).length), [4, 2, 3])
  assert.deepEqual(groupRounds(groups, 'Underpass'), [15, 17, 19])
  assert.deepEqual(groupRounds(groups, 'Middle'), [19, 20])
  assert.deepEqual(groupRounds(groups, 'none'), [13, 16, 18])
  assert.deepEqual(groupRounds(groups, 'Apartments'), [])
  assert.deepEqual(rounds(pushGroups(ct, ids, 'solo').hits), [14, 15, 17, 19, 21])
  assert.deepEqual(rounds(pushGroups(ct, ids, 'team').hits), [19, 20])
  const rows = structuredClone(ct)
  rows[1].push.events.push({ ...rows[1].push.events[0], people: ['other'] })
  rows[2].push.reason = 'missing'
  const partial = pushGroups(rows, ids, 'all')
  assert.equal(partial.known.length, 8)
  assert.deepEqual(groupRounds(partial.groups, 'TRamp'), [14])
  assert.deepEqual(rounds(partial.missing), [15])
  assert.equal(partial.missing[0].push.events[0].seconds, 8.375)
})

test('进攻按首次触发的入口及目标分组，缺资料、包点未知、未识别路线单列', () => {
  const groups = routeGroups(t)
  assert.deepEqual(groupRounds(groups, 'toA/via:TRamp'), [1, 10, 11])
  assert.deepEqual(groupRounds(groups, 'toA/via:Connector'), [3])
  assert.deepEqual(groupRounds(groups, 'toB/via:Apartments'), [9])
  assert.deepEqual(attackGroups(t).map((g) => g.rows.length), [4, 1, 7])
  assert.deepEqual(['fast', 'normal', 'slow', 'no_entry'].map((key) => t.filter((r) => r.entry.pace === key).length), [2, 3, 0, 7])
  const rows = structuredClone(t)
  rows[0].entry.site = 'B'
  rows[1].entry.reason = 'missing'
  rows[2].entry.site = null
  rows[8].entry.route = null
  rows[8].entry.path = null
  const partial = routeGroups(rows)
  assert.deepEqual(groupRounds(partial, 'toB/via:TRamp'), [1])
  assert.deepEqual(groupRounds(partial, 'toA/via:TRamp'), [10, 11])
  assert.deepEqual(groupRounds(partial, 'unknownSite'), [3])
  assert.deepEqual(groupRounds(partial, 'toB/'), [9])
  assert.deepEqual(groupRounds(partial, 'missing'), [2])
})

test('未收录点位退到当前语言的已知大区，完全未知与原本缺失仍可区分', () => {
  const labels = { spot: { zh: '屋檐' }, BombsiteA: { zh: 'A点', en: 'A site' } }
  const person = { place: 'spot', area: 'BombsiteA' }
  assert.equal(locationKey(person, labels, 'zh'), 'spot')
  assert.equal(locationKey(person, labels, 'en'), 'BombsiteA')
  assert.equal(locationKey({ ...person, place: 'other' }, labels, 'zh'), 'BombsiteA')
  assert.equal(locationKey({ place: null, area: 'BombsiteA' }, labels, 'en'), 'BombsiteA')
  assert.equal(locationKey({ place: 'other', area: null }, labels, 'en'), 'other')
  assert.equal(locationKey({ place: null, area: null }, labels, 'en'), null)
})

const names = {
  upper: { zh: '上层', en: 'Upper' }, lower: { zh: '下层', en: 'Lower' },
  stair: { zh: 'K1', en: 'Secret' }, tunnel: { zh: 'K1', en: 'Tunnels' },
  vent1: { zh: '管道', en: 'Vent' }, vent2: { zh: '管道', en: 'Vent' },
  door1: { zh: 'A门', en: 'Long Doors' }, door2: { zh: 'A门', en: 'Long Doors' },
  areaA: { zh: 'A点', en: 'A site' }, areaB: { zh: 'B点', en: 'B site' },
  otherA: { zh: 'A点', en: 'A site' },
}
const display = (group, language, layered = false) =>
  group.map((p) => placeName(p, group, names, language, '—', layered))

test('同侧并列地点只为当前语言的重名项加层，不改变四个点位及对应回合', () => {
  const visits = [
    { place: 'stair', floor: 'upper', area: 'areaA', rounds: [2] },
    { place: 'tunnel', floor: 'lower', area: 'areaB', rounds: [2] },
    { place: 'vent2', floor: 'lower', rounds: [2] },
    { place: 'vent1', floor: 'upper', rounds: [2] },
  ]
  const before = structuredClone(visits)
  assert.deepEqual(display(visits, 'zh'), ['K1 · 上层', 'K1 · 下层', '管道 · 下层', '管道 · 上层'])
  assert.deepEqual(display(visits, 'en'), ['Secret', 'Tunnels', 'Vent · Lower', 'Vent · Upper'])
  assert.deepEqual(display(visits.slice(0, 1), 'zh'), ['K1'])
  assert.deepEqual(display(visits.slice(1, 2), 'zh'), ['K1'])
  assert.deepEqual(display(visits, 'en', true), ['Secret · Upper', 'Tunnels · Lower', 'Vent · Lower', 'Vent · Upper'])
  assert.deepEqual(visits, before)
})

test('同名同层有可核实且不同的大区才加区名，无可靠依据不加编号、不合并', () => {
  const first = { place: 'door1', area: 'areaA', floor: 'upper' }
  const second = { place: 'door2', area: 'areaB', floor: 'upper' }
  assert.deepEqual(display([first, second], 'zh'), ['A门 · A点', 'A门 · B点'])
  assert.deepEqual(display([first, second], 'en', true), ['Long Doors · Upper · A site', 'Long Doors · Upper · B site'])
  for (const area of ['areaA', 'otherA', 'unknown', null]) {
    assert.deepEqual(display([first, { ...second, area }], 'zh'), ['A门', 'A门'])
  }
  const repeated = { ...first, area: 'areaB' }
  assert.deepEqual(display([first, repeated], 'zh'), ['A门', 'A门'])
  assert.deepEqual(display([first, repeated, second], 'zh'), ['A门', 'A门', 'A门'])
  assert.deepEqual(display([{ place: 'door1' }, { place: 'door2' }], 'zh'), ['A门', 'A门'])
})
