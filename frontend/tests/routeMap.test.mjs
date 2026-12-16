import assert from 'node:assert/strict'
import test from 'node:test'

import { routeGroups, routePath } from '../src/pages/report/positions/model.ts'
import { branchLines, routePlan, selectRoute } from '../src/pages/report/positions/routeMap.ts'

const path = (group, ...steps) => ({ group, steps })
const round = (round, path, site = 'B') => ({
  round, entry: { path, reason: 'carrier', site, route: path.steps.at(-1) },
})
const numbers = ({ rows }) => rows.map(({ round }) => round)
const bridge = path('dark', 'bridge', 'doors', 'canal', 'dark')
const stairs = path('dark', 'stairs', 'canal', 'dark')
const canal = path('dark', 'canal', 'dark')
const entrance = path('dark', 'dark')
const decon = path('secret', 'outside', 'secret', 'decon')
const windowExit = path('secret', 'outside', 'secret', 'window')

test('主通道按包点和标识分组，来路按完整顺序拆分，排序取样本数和最早局号', () => {
  const rows = [round(5, stairs), round(4, entrance), round(3, canal), round(2, bridge), round(1, canal)]
  const groups = routeGroups([...rows, round(7, bridge, 'A'), round(6, decon)])
  assert.deepEqual(groups.map(numbers), [[1, 2, 3, 4, 5], [6], [7]])
  assert.deepEqual(groups[0].variants.map(numbers), [[1, 3], [2], [4], [5]])
  assert.deepEqual(groups[0].variants.flatMap(numbers).sort(), [1, 2, 3, 4, 5])
  assert.deepEqual(numbers({ rows }), [5, 4, 3, 2, 1])
  const sameNodes = routeGroups([round(1, bridge), round(2, path('dark', 'doors', 'bridge', 'canal', 'dark'))])
  assert.equal(sameNodes[0].variants.length, 2)
})

test('仅同名无细分直接列局；单局多段仍需选择走法；旧数据只保留已知入口', () => {
  const [same] = routeGroups([round(1, entrance), round(2, entrance)])
  assert.deepEqual(same.variants, [])
  assert.deepEqual(routeGroups([round(1, bridge)])[0].variants.map(numbers), [[1]])
  const legacy = { reason: 'plant', site: 'B', route: 'decon' }
  assert.deepEqual(routePath(legacy), path('decon', 'decon'))
  assert.equal(routePath({ ...legacy, path: null }), null)
  for (const reason of ['missing', 'no_entry']) assert.equal(routePath({ ...legacy, reason, path: decon }), null)
  assert.equal(routePath({ ...legacy, site: null, path: decon }), null)
})

test('跨层只计一个主通道，展开出口只显示当前样本和楼层，模拟双出口各自可选', () => {
  const lower = { line: [[3, 5], [4, 5]], floor: 'lower' }
  const radar = {
    routes: [{ id: 'secret', site: 'B', segments: [{ line: [[1, 2], [3, 5]], floor: 'upper' }, lower] }],
    branches: [
      { ...decon, segments: [{ line: [[4, 5], [6, 5]], floor: 'lower' }] },
      { ...windowExit, segments: [{ line: [[4, 5], [4, 6]], floor: 'lower' }] },
    ],
  }
  const [only] = routePlan([round(1, decon)], radar)
  assert.equal(only.variants.length, 1)
  assert.deepEqual(branchLines(only, 'upper'), [])
  assert.deepEqual(branchLines(only, 'lower').map((l) => numbers(l.variant)), [[1]])
  const [split] = routePlan([round(1, decon), round(2, windowExit)], radar)
  assert.deepEqual(numbers(split), [1, 2])
  assert.deepEqual(split.segments.map(({ floor }) => floor), ['upper', 'lower'])
  assert.deepEqual(branchLines(split, 'lower').map((l) => numbers(l.variant)), [[1], [2]])
})

test('共用段只选整组，标签与独有段可选对应走法，不依赖同一个坐标对象', () => {
  const shared = { floor: 'upper', line: [[2, 3], [3, 3]] }
  const radar = { routes: [], branches: [
    { ...bridge, segments: [{ floor: 'upper', line: [[1, 1], [2, 3]] }, shared] },
    { ...stairs, segments: [{ floor: 'upper', line: [[1, 4], [2, 3]] }, structuredClone(shared)] },
    { ...canal, segments: [structuredClone(shared)] },
  ] }
  const [dark] = routePlan([round(1, bridge), round(2, stairs), round(3, canal)], radar)
  const lines = branchLines(dark, 'upper')
  assert.deepEqual(lines.map((l) => l.variant && numbers(l.variant)), [[1], undefined, [2]])
  assert.deepEqual(lines[1].owners.map(numbers), [[1], [2], [3]])
})

test('点当前选择逐级返回，改选替换两级状态，全部路线直接清空，直达项只退一级', () => {
  const [dark, alt] = routePlan([round(1, bridge), round(2, stairs), round(3, path('ramp', 'ramp'))], null)
  const start = selectRoute(undefined, dark)
  const first = selectRoute(start, dark, dark.variants[0])
  const second = selectRoute(first, dark, dark.variants[1])
  assert.equal(second.variant, dark.variants[1].key)
  assert.deepEqual(selectRoute(first, dark, dark.variants[0]), start)
  assert.deepEqual(selectRoute(second, dark), start)
  assert.equal(selectRoute(start, dark), undefined)
  assert.equal(selectRoute(second), undefined)
  const direct = selectRoute(first, alt)
  assert.equal(direct.variant, undefined)
  assert.equal(selectRoute(direct, alt), undefined)
})
