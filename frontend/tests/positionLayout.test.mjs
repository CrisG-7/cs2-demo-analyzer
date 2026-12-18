import assert from 'node:assert/strict'
import test from 'node:test'

import { place } from '../src/pages/report/positions/layout.ts'

const box = (x, y, w, h) => ({ x, y, w, h })

test('G16 单独的站位编号居中，图像缩放后仍对应原始雷达位置', () => {
  for (const size of [338, 391, 666]) {
    const [pin] = place([{ point: [640, 832] }], { size, landmarks: [], labels: [{ w: 25, h: 25 }] })
    assert.equal(pin.x + pin.w / 2, size * 640 / 1024)
    assert.equal(pin.y + pin.h / 2, size * 832 / 1024)
  }
})

test('G16 同点五人、包点文字和边缘点不抢点击区，移动后的引线指向实点', () => {
  for (const point of [[512, 512], [0, 1024], [1024, 1024]]) {
    const taken = [box(152, 157, 26, 24)]
    const size = 338
    const pins = Array.from({ length: 5 }, () => ({ point }))
    const layout = place(pins, { size, landmarks: taken, labels: pins.map(() => ({ w: 44, h: 44 })) })
    assert.equal(layout.length, 5)
    for (const p of layout) {
      assert.equal(p.anchorX, size * point[0] / 1024)
      assert.equal(p.anchorY, size * point[1] / 1024)
      assert.ok(p.x >= 0 && p.x + p.w <= size && p.y >= 0 && p.y + p.h <= size)
      for (const q of taken) {
        assert.ok(p.x >= q.x + q.w || q.x >= p.x + p.w || p.y >= q.y + q.h || q.y >= p.y + p.h)
      }
      taken.push(p)
    }
  }
})
