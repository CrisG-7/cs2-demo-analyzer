import assert from 'node:assert/strict'
import test from 'node:test'
import { labelPositions } from '../src/pages/report/replay/labels.ts'

test('R22 选中者优先，姓名避让印在同一坐标的其他人、边缘与 C4', () => {
  const p = { x: 100, y: 100, width: 65 }
  const obstacle = { left: 115, right: 145, top: 80, bottom: 110 }
  const [first, second] = labelPositions([p, p], 300, [obstacle])
  assert.deepEqual(first, { dx: -79, dy: -9 })
  assert.notDeepEqual(second, first)
  assert.ok(labelPositions([{ ...p, x: 290 }], 300)[0].dx < 0)
  assert.equal(labelPositions([{ ...p, width: 0 }], 300)[0], null)
  assert.equal(labelPositions([{ ...p, width: 322 }], 300)[0], null)
})

test('R22 不显示昵称的编号也参与避让', () => {
  const [name] = labelPositions([{ x: 200, y: 180, width: 65 }, { x: 240, y: 180, width: 0 }], 400)
  assert.ok(name.dx < 0)
})
