// 时间和列表刷新的规则。运行：node --test
import assert from 'node:assert/strict'
import test from 'node:test'

import { dateTime } from '../src/lib/format.ts'
import { pollRecent } from '../src/pages/upload/pollRecent.ts'

// 不带时区，按运行测试的电脑所在时区理解，结果和时区无关
const TIME = '2026-12-02T09:05:00'

test('上传时间的写法', () => {
  assert.equal(dateTime(TIME, 'zh'), '12-02 09:05')
  assert.equal(dateTime(TIME, 'en'), 'Dec 2, 09:05')
  assert.equal(dateTime(TIME, 'en', ' '), 'Dec 2 09:05')
  assert.equal(dateTime('2026-12-02T00:00:00', 'en'), 'Dec 2, 00:00')
})

const teams = { A: { name: null }, B: { name: null } }
const cases = [
  ['正在读取名单', { status: 'awaiting_team', teams: {} }, 2000],
  ['等待选择研究队伍', { status: 'awaiting_team', teams }, null],
  ['分析中', { status: 'analyzing', teams }, 2000],
  ['已完成', { status: 'ready', teams }, null],
  ['读名单失败', { status: 'failed', teams: {} }, null],
]

for (const [name, item, expected] of cases) {
  test(`最近的分析要不要继续刷新：${name}`, () => assert.equal(pollRecent({ items: [item] }), expected))
}

test('没有记录时不刷新', () => assert.equal(pollRecent({ items: [] }), null))
