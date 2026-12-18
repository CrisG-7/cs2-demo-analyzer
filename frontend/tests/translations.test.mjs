// 中文和英文翻译文件的条目必须一一对应，没有空值。运行：node --test
import assert from 'node:assert/strict'
import { globSync, readFileSync } from 'node:fs'
import test from 'node:test'

function load(locale) {
  const read = (name) => JSON.parse(readFileSync(new URL(`../src/i18n/${name}.json`, import.meta.url), 'utf8'))
  return flatten({ ...read(locale), map: read(`map.${locale}`) })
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

test('中英文插值参数一一对应', () => {
  const english = new Map(en)
  const placeholders = (value) => (value.match(/{{[^{}]+}}/g) ?? []).sort()
  for (const [key, text] of zh) {
    assert.deepEqual(placeholders(text), placeholders(english.get(key)), key)
  }
})

test('翻译没有空值', () => {
  const empty = [...zh, ...en].filter(([, value]) => typeof value !== 'string' || value.trim() === '')
  assert.deepEqual(empty, [])
})

test('页面里用到的条目都在翻译文件里', () => {
  const known = new Set(zh.map(([key]) => key))
  const root = new URL('../src/', import.meta.url).pathname
  const missing = globSync('**/*.tsx', { cwd: root }).flatMap((file) =>
    [...readFileSync(root + file, 'utf8').matchAll(/\bt\('([\w.]+)'/g)]
      .map(([, key]) => key)
      .filter((key) => !known.has(key) && !known.has(`${key}_other`))
      .map((key) => `${file}: ${key}`),
  )
  assert.deepEqual(missing, [])
})
