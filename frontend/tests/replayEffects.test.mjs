import assert from 'node:assert/strict'
import test from 'node:test'

import three from '../public/example/replay/3.json' with { type: 'json' }
import fifteen from '../public/example/replay/15.json' with { type: 'json' }
import { effectAt } from '../src/pages/report/replay/effects.ts'
import { frameAt } from '../src/pages/report/replay/model.ts'

const fire = three.throws.find(g => g.weapon === 'molotov')
const smoke = three.throws.find(g => g.kind === 'smoke')
const at = (time, item = fire, reduced = false) => effectAt(item, time, 'upper', reduced)

test('R19 烟与火各用本颗生效和结束时刻，分簇形态只取决于当前回放时间', () => {
  assert.equal(at(8.46), null)
  assert.equal(at(8.46875).scale, .37)
  assert.equal(at(8.71875).scale, .685)
  const frame = at(10.12)
  assert.equal(frame.scale, 1)
  assert.equal(frame.parts.length, 17)
  assert.equal(at(10.12, smoke).parts.length, 11)
  assert.notDeepEqual(frame.parts, at(11).parts)
  assert.equal(at(15.3828125).opacity, .5)
  assert.equal(at(15.49).opacity, .21)
  assert.equal(at(15.5), null)
  assert.equal(at(15.5, smoke).opacity, 1)
  assert.deepEqual(at(10.12), frame)
  assert.deepEqual(at(10, fire, true), at(12, fire, true))
  assert.deepEqual(at(10, smoke, true), at(12, smoke, true))
  assert.equal(at(15.5, fire, true), null)
})

test('R19 分层显示，缺少确认、坐标或失效时间不能借用其他投掷的记录', () => {
  assert.equal(effectAt(fire, 10, 'lower', false), null)
  for (const change of [{ end: null }, { confirmed: false }, { expires: null }]) {
    assert.equal(at(10, { ...fire, ...change }), null)
  }
})

test('R20 闪爆与高爆的扩散淡出均为 22/64 秒，不凭爆点添加受闪者', () => {
  for (const kind of ['he', 'flash']) {
    const item = three.throws.find(g => g.kind === kind)
    const t = item.end.seconds
    assert.deepEqual(at(t, item), { opacity: 1, scale: .55, parts: [] })
    assert.equal(at(t + 11 / 64, item).opacity, .5)
    assert.equal(at(t + 11 / 64, item).scale, .55 + 11 / 26)
    assert.equal(at(t + 22 / 64, item), null)
    assert.equal(at(t, { ...item, confirmed: false }), null)
  }
  const data = { ...fifteen, events: [] }
  assert.ok(frameAt(data, 18.55).players.every(p => !p.flash && !p.light))
})

test('R20 重复受闪按最近仍有效的一次衰减，剩余秒数取最大值，回拖可复原', () => {
  const target = 'p03'
  const blind = seconds => ({ event: 'blind', seconds, target, duration: 6 })
  const data = { ...fifteen, events: [blind(16), { ...blind(19), duration: .5 }] }
  const player = t => frameAt(data, t).players.find(p => p.id === target)
  assert.equal(player(18.5).light, 1.32 - 2.5 * .28)
  assert.equal(player(19).flash, 3)
  assert.equal(player(19).light, 1)
  assert.equal(player(19.5).light, .36)
  assert.equal(player(22).light, 0)
  assert.equal(player(19).light, 1)
})
