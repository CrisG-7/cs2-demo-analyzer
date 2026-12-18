import assert from 'node:assert/strict'
import test from 'node:test'

import { frameAt } from '../src/pages/report/replay/model.ts'

const point = [100, 200, 'upper']
const sample = (time, c4, pos = point, live = true) => [time, pos, 0, 100, c4, null, live]
const drop = (seconds, where = point) => ({ event: 'drop', seconds, player: 'a', point: where })
const pickup = (seconds, player) => ({ event: 'pickup', seconds, player, point })

function replay(a, b, events = [], kills = []) {
  const roster = [a, b, [sample(0, true)]].map((samples, i) => ({
    id: ['a', 'b', 'ct'][i], team: i === 2 ? 'B' : 'A', side: i === 2 ? 'CT' : 'T',
    samples, stats: [0, 0, 0],
  }))
  return { roster, events, kills, throws: [], start: 0, end: 1, period: .125, rate: 64, roundTime: 115, c4Time: 41 }
}

function check(data, seconds, holder, event) {
  const frame = frameAt(data, seconds)
  assert.deepEqual(frame.players.filter(p => p.c4).map(p => p.id), holder ? [holder] : [])
  assert.equal(frame.bomb?.event, event)
  return frame
}

test('新实帧即时替代旧地面或旧持有人，不倒填、不生成拾取事件，回拖一致', () => {
  const data = replay(
    [sample(0, false), sample(.125, true), sample(.25, false)],
    [sample(0, false), sample(.125, null), sample(.25, true, null)],
    [drop(0)],
  )
  for (const time of [0, .124, .125, .25, .249, .124, .25]) {
    if (time < .125) check(data, time, null, 'drop')
    else if (time < .25) check(data, time, 'a')
    else assert.equal(check(data, time, 'b').players[1].point, null)
  }
  assert.deepEqual(data.events, [drop(0)])
})

test('从应有帧起中断旧持包或地面依据，缺口中只按明确事件恢复', () => {
  const data = replay(
    [sample(0, true), sample(.25, false), sample(.375, false), sample(.5, null), sample(.625, false)],
    [sample(0, false), sample(.25, false), sample(.375, false), sample(.5, null), sample(.625, false)],
    [pickup(.15625, 'b'), drop(.21875), drop(.6875, null)],
  )
  check(data, .124, 'a')
  check(data, .125)
  check(data, .15625, 'b')
  assert.deepEqual(check(data, .375, null, 'drop').bomb.point, point)
  check(data, .5)
  check(data, .625)
  assert.equal(check(data, .6875, null, 'drop').bomb.point, null)
  check(data, .75)
})

test('同刻真实矛盾不选人，空值不否定独立事件，事件先后需有可信序号', () => {
  const data = replay(
    [sample(0, null), sample(.125, true), sample(.25, true), sample(.375, true), sample(.5, false)],
    [sample(0, null), sample(.125, true), sample(.25, false), sample(.375, false), sample(.5, false)],
    [pickup(0, 'b'), drop(.25), pickup(.375, 'b'), pickup(.5, 'a')],
  )
  check(data, 0, 'b')
  for (const time of [.125, .25, .375, .5]) check(data, time)
  const earlier = { ...drop(0), seq: 0 }
  const later = { ...pickup(0, 'b'), seq: 1 }
  check(replay([], [], [later, earlier]), 0, 'b')
  check(replay([], [], [later, { ...earlier, seq: 2 }]), 0, null, 'drop')
  check(replay([], [], [later, drop(0)]), 0)
  check(replay([], [], [later, { ...earlier, seq: 1 }]), 0)
  check(replay([], [], [pickup(0, 'ct')]), 0)
})

test('阵亡或明确失去 C4 不生成掉落坐标，后续空值不恢复旧地面', () => {
  const deaths = [{ victim: 'a', seconds: .0625, stats: {} }]
  const data = replay([sample(0, true), sample(.125, true)], [], [], deaths)
  check(data, 0, 'a')
  check(data, .0625)
  check(data, .125)
  check(replay([sample(0, true), sample(.125, false)], []), .125)
  check(replay([sample(0, true), sample(.125, true, null, false)], []), .125)
  check(replay([sample(0, false), sample(.125, false)], [sample(0, false)], [drop(0)]), .125)
})

test('下包完成起不可再携带，拆除或爆炸即停表，反向重播恢复正确阶段', () => {
  for (const terminal of ['defuse', 'explode']) {
    const data = replay(
      [sample(0, true), sample(.125, true), sample(.25, true), sample(.5, true)], [],
      [{ event: 'start_plant', seconds: .078125, player: null },
        { event: 'finish_plant', seconds: .125, point }, drop(.25), pickup(.3125, 'a'),
        { event: terminal, seconds: .375 }, pickup(.5, 'a')],
    )
    check(data, 0, 'a')
    check(data, .09375, 'a')
    assert.equal(check(data, .125, null, 'finish_plant').clock, 41)
    assert.equal(check(data, .3125, null, 'finish_plant').planted, true)
    assert.equal(check(data, .375, null, terminal).clock, null)
    assert.equal(check(data, .5, null, terminal).planted, false)
    assert.equal(check(data, .25, null, 'finish_plant').clock, 40.875)
    check(data, .0625, 'a')
  }
})
