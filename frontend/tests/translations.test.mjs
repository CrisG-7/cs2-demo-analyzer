// 中文和英文翻译文件的条目必须一一对应，没有空值。运行：node --test
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

function load(locale) {
  const file = new URL(`../src/i18n/${locale}.json`, import.meta.url)
  return flatten(JSON.parse(readFileSync(file, 'utf8')))
}

function flatten(node, prefix = '') {
  return Object.entries(node).flatMap(([key, value]) =>
    value !== null && typeof value === 'object'
      ? flatten(value, `${prefix}${key}.`)
      : [[`${prefix}${key}`, value]],
  )
}

const zh = load('zh')
const en = load('en')

test('中英文条目一一对应', () => {
  const keys = (entries) => entries.map(([key]) => key).sort()
  assert.deepEqual(keys(zh), keys(en))
})

test('翻译没有空值', () => {
  const empty = [...zh, ...en].filter(([, value]) => typeof value !== 'string' || value.trim() === '')
  assert.deepEqual(empty, [])
})
