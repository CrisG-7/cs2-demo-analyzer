import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

import i18next from 'i18next'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { I18nextProvider } from 'react-i18next'
import { runnerImport } from 'vite'

import en from '../src/i18n/en.json' with { type: 'json' }
import zh from '../src/i18n/zh.json' with { type: 'json' }

const src = fileURLToPath(new URL('../src', import.meta.url))
const { module: { KillFeed } } = await runnerImport(src + '/pages/report/KillFeed.tsx', {
  resolve: { alias: { '@': src } },
})

async function render(lng, kills, incomplete = false) {
  const i18n = i18next.createInstance()
  await i18n.init({ resources: { zh: { translation: zh }, en: { translation: en } }, lng })
  const detail = { kills, kills_recorded: true, kills_incomplete: incomplete }
  return renderToStaticMarkup(createElement(I18nextProvider, { i18n }, createElement(KillFeed, { detail })))
}

const kills = [10, 10, 12, 12].map((seconds, seq) => ({
  seq, seconds, cause: 'kill', weapon_key: 'ak47', weapon: 'AK-47', headshot: true,
  attacker: { side: 'CT', name: 'PLAYER' }, victim: { side: 'T', name: 'T' + seq },
}))

test('同刻顺序已确认时保留接口原序，不用显示时间或序号另行推断', async () => {
  const html = await render('zh', [kills[1], kills[0]])
  assert.ok(html.indexOf('>T1<') < html.indexOf('>T0<'))
  assert.doesNotMatch(html, /同刻事件顺序未确认|部分击杀记录不完整/)
})

test('每个同刻组只提示一次，保留原有行、时刻、双方、装备和状态，允许同时提示其他缺失', async () => {
  const events = kills.map((event, i) => i % 2 ? event : { ...event, order_unknown: true })
  const html = await render('zh', events)
  const rows = html.match(/<li\b.*?<\/li>/g)
  assert.equal(rows.length, 4)
  rows.forEach((row, i) => {
    assert.equal(row.includes('同刻事件顺序未确认'), i % 2 === 0)
    assert.ok(row.includes('00:' + events[i].seconds + '.00'))
    assert.ok(row.includes('>PLAYER<') && row.includes('>T' + i + '<'))
    assert.ok(row.includes('ak47.svg') && row.includes('icon_headshot.svg'))
  })
  assert.doesNotMatch(html, /部分击杀记录不完整/)
  const english = await render('en', events, true)
  assert.equal(english.match(/Order unknown for simultaneous events/g).length, 2)
  assert.match(english, /Some kill records are incomplete/)
})
