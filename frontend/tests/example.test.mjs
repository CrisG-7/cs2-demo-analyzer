import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import a from '../public/example/A.json' with { type: 'json' }
import b from '../public/example/B.json' with { type: 'json' }
import { example, reportData, roundData } from '../src/lib/routes.ts'
import roster from '../src/pages/home/roster.json' with { type: 'json' }

const details = b.rounds.map(({ round }) =>
  JSON.parse(readFileSync(new URL('../public' + roundData('example', round), import.meta.url), 'utf8')))

test('示例走只读静态地址，两个视角都只出现代号', () => {
  assert.equal(example, '/matches/example/b/positions')
  assert.equal(reportData('real', 'B'), '/api/matches/real/analyses/B/report')
  assert.equal(roundData('real', 8), '/api/matches/real/rounds/8')
  for (const report of [a, b]) {
    assert.equal(reportData(report.id, report.focus), '/example/' + report.focus + '.json')
    assert.equal(report.filename, '')
    assert.deepEqual(Object.values(report.teams).map((team) => team.name), [null, null])
    for (const [id, name] of Object.entries(report.advanced.names)) {
      assert.match(id, /^p(0[1-9]|10)$/)
      assert.equal(name, 'PLAYER ' + id.slice(1))
    }
  }
  assert.deepEqual(a.advanced.evidence, b.advanced.evidence)
  assert.deepEqual(a.rounds, b.rounds)
  assert.doesNotMatch(JSON.stringify([a, b, details, roster]), /7656\d{13}|\.dem\b|\/Users\/|https?:|_blob\//)
  for (const { kills } of details) for (const { attacker, victim } of kills) {
    for (const person of [attacker, victim]) if (person) assert.match(person.name, /^PLAYER (0[1-9]|10)$/)
  }
})

test('首页五个代号的指标、到访和首杀来自同场 B 队', () => {
  assert.equal(roster.length, 5)
  for (const [i, p] of b.players.entries()) {
    const r = roster[i]
    assert.deepEqual([r.name, r.k, r.d, r.fd, r.sniper, null], [p.name, p.k, p.d, p.deaths, p.sniper_kills, p.a])
    assert.deepEqual(r.first, b.advanced.habits[p.id].kills)
    for (const side of ['CT', 'T']) {
      assert.deepEqual(r[side], p.visits[side].map((v) => b.advanced.labels[v.place]))
    }
  }
  const first = b.players[0]
  assert.deepEqual([first.k, first.d, first.a], [16, 17, null])
  assert.deepEqual(b.advanced.habits[first.id].kills, [2, 5, 14])
  assert.deepEqual(b.advanced.habits[first.id].deaths, [13, 18, 20])
  assert.equal(first.visits.CT[0].rounds.length, 4)
  assert.equal(first.visits.T[0].rounds.length, 8)
  assert.equal(a.players[1].visits.CT.length, 4)
  assert.equal(a.players[2].sniper_kills, 4)
})

test('21 局示例的记分、时刻、事件及道具都可回查', () => {
  assert.equal(details.length, 21)
  assert.equal(details.flatMap((d) => d.kills).length, 145)
  assert.deepEqual(details[13].score, { A: 7, B: 7 })
  assert.deepEqual(details[13].kills.map((k) => k.seconds), [10.52, 13.19, 14.73, 19.31, 21.3])
  assert.equal(details[13].end_seconds, 21.3)
  assert.equal(details[13].kills.slice(0, 3).every((k) => k.headshot), true)
  assert.deepEqual(details[14].score, { A: 8, B: 7 })
  const times = details[14].kills.map((k) => k.seconds)
  assert.ok(times.indexOf(31.34) >= 0 && times.indexOf(31.34) < times.indexOf(31.38))
  for (const n of [11, 15]) assert.equal(b.advanced.evidence[n].players.p01.utility.flash, 2)
})

test('首页与示例共用双语报点，站位、阵亡、前压和路线都能按本图标识查名', () => {
  const { radar, evidence, labels } = b.advanced
  const ids = new Set([
    ...radar.floors.map((f) => f.id),
    ...radar.spawns.map((s) => s.side + 'Spawn'),
    ...radar.pushes.map((p) => p.id),
    ...radar.routes.map((r) => r.id),
  ])
  for (const { setup, entry, push } of Object.values(evidence)) {
    for (const frame of [setup.T, setup.CT, entry.snapshot]) {
      if (!frame) continue
      for (const { place, area, floor } of [...frame.alive, ...frame.dead]) {
        for (const key of [place, area, floor]) if (key) ids.add(key)
      }
    }
    for (const { zone } of push.events) ids.add(zone)
    if (entry.path) {
      ids.add(entry.path.group)
      for (const step of entry.path.steps) ids.add(step)
    }
  }
  for (const locale of ['zh', 'en']) {
    for (const id of ids) assert.ok(labels[id]?.[locale]?.trim(), id + ' · ' + locale)
    const { home } = JSON.parse(readFileSync(new URL(`../src/i18n/${locale}.json`, import.meta.url), 'utf8'))
    for (const [i, round] of [1, 3, 9].entries()) {
      const { path, site } = evidence[round].entry
      assert.equal(home.attacks[i], [...path.steps.map((key) => labels[key][locale]), site].join(' → '))
    }
  }
  assert.equal(labels.Jungle.zh, '丛林')
})
