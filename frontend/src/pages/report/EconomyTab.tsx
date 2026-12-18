import { useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { Decision } from '@/lib/api'
import { money, roundTag } from '@/lib/format'
import { BuyName } from './ReportBuy'
import { ReportHint } from './ReportHint'
import { ReplayButton } from './ReplayButton'
import { RoundLinks } from './RoundButton'
import { useReport } from './ReportPage'
import { outcome } from './results'
import './economy.css'

export function EconomyTab() {
  const { i18n, t } = useTranslation()
  const { report, focusName } = useReport()
  const zh = i18n.language === 'zh'
  return <>
    <ReportHint name="economy" text={zh ? '点局号看人均装备和余款，点 ▶ 回看当局。' :
      'Select a round for gear and cash per player. Use ▶ to watch the round.'}
      help={zh ? '依次精选强起或 eco 翻盘、失利后转 eco、买前人均 $2,500–$3,500 时的强起或半起。连 eco 只回看转 eco 前的失利局。' :
        'Priorities are force or eco upsets, losses before an eco, then force or half buys with $2,500–$3,500 available. Consecutive ecos count once.'}/>
    <div className="economy-grid">
      <section className="match-panel">
        <header><h3>{zh ? '他们怎么起' : 'Purchases'}</h3><span>{focusName}</span></header>
        {report.buys.map(({ buy, rounds, wins, losses }) => <div className="economy-buy" key={buy}>
          <div><b><BuyName value={buy}/></b>
            <span>{t('map.rounds', { count: rounds.length })} · {wins} {zh ? '赢' : 'Win'} / {losses} {zh ? '输' : 'Loss'}</span>
          </div>
          <RoundLinks rounds={rounds}/>
        </div>)}
      </section>
      <KeyRounds/>
    </div>
  </>
}

function KeyRounds() {
  const { report, focus, opponent, openRound, focusName, opponentName, reupload, locateKeyRounds } = useReport()
  const { t, i18n } = useTranslation()
  const zh = i18n.language === 'zh'
  const [all, showAll] = useState(false)
  const panel = useRef<HTMLElement>(null)
  const segments = report.segments
  const visible = all ? segments : segments.filter(s => s.featured)
  const tooMany = segments.length > 3
  useLayoutEffect(() => {
    if (!locateKeyRounds || !window.matchMedia('(max-width: 735px)').matches) return
    const id = requestAnimationFrame(() => {
      panel.current?.focus({ preventScroll: true })
      panel.current?.scrollIntoView({ block: 'start' })
    })
    return () => cancelAnimationFrame(id)
  }, [locateKeyRounds])

  function reasons(k: Decision) {
    const info: string[] = []
    if (k.upset) {
      const winner = k.upset === focus ? focusName : opponentName
      const difference = k.gap == null ? '' : (zh ? '，人均装备差 ' : ' · gear gap ') + money(k.gap)
      info.push(winner + (zh ? ' 翻盘' : ' upset') + difference)
    }
    if (k.eco_end) {
      const first = roundTag(k.round + 1)
      const n = k.eco_end - k.round
      const gear = report.rounds.find((r) => r.round === k.round + 1)?.teams[focus].equipment
      const label = n === 1 ? first + (zh ? ' 转 eco' : ' eco next') :
        first + '–' + roundTag(k.eco_end).slice(1) + (zh ? ' 连续 ' + n + ' 局 eco' : ' · ' + n + ' straight ecos')
      info.push(n === 1 && gear != null ? label + (zh ? ' · 人均装备 ' : ' · gear ') + money(gear) : label)
    }
    if (k.cash != null) {
      info.push((zh ? '买前人均 ' : 'Before buy ') + money(k.cash) + (zh ? ' · 买后人均余款 ' : ' · left ') + money(k.left ?? null))
    }
    return info
  }

  return <section className="match-panel key-rounds" ref={panel} tabIndex={-1}>
    <header>
      <h3>{zh ? '关键经济局' : 'Key rounds'}</h3>
      <span>{tooMany && !all ? (zh ? '精选 3 段' : 'Top 3') : zh ? '共 ' + segments.length + ' 段' :
        segments.length + (segments.length === 1 ? ' sequence' : ' sequences')}</span>
      {tooMany && <button type="button" aria-expanded={all} onClick={() => showAll(!all)}>
        {all ? (zh ? '收起' : 'Show less') : zh ? '查看全部 ' + segments.length + ' 段' : 'See all ' + segments.length}
        <svg aria-hidden="true" width="13" height="13" viewBox="0 0 16 16">
          <path d="M3 6l5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.6"/>
        </svg>
      </button>}
    </header>
    {!segments.length ? <p>{zh ? '没有符合条件的关键经济局' : 'No qualifying economy rounds'}</p> :
      <div className="key-labels">
        <span>{zh ? '回合' : 'Round'}</span>
        {[focusName, opponentName].map((name, i) => <span key={i}>{name}<small> · {zh ? '人均装备' : 'Avg. gear'}</small></span>)}
        <span>{zh ? '结果' : 'Result'}</span>
        <span>{zh ? '回放' : 'Replay'}</span>
      </div>}
    {visible.map(({ rows }) => {
      const first = rows[0].round
      const last = rows[rows.length - 1].round
      const side = report.rounds.find(r => r.round === first)!.teams[focus].side
      return <article key={first} className="economic-sequence">
        <h4>
          <b className={side === 'CT' ? 'text-side-ct' : 'text-side-t'}>{side}</b>
          <span>{rows.map(k => <span key={k.round}>
            {rows.length > 1 && roundTag(k.round) + ' · '}{reasons(k).join(' · ')}
          </span>)}</span>
          <small>{roundTag(first)}{last !== first && '–' + roundTag(last)}</small>
        </h4>
        {rows.map(key => {
          const r = report.rounds.find(r => r.round === key.round)!
          const result = outcome(r, focus)
          return <div className="decision-row" key={key.round}>
            <button type="button" className="decision" aria-haspopup="dialog" onClick={e => openRound(key.round, e.currentTarget)}>
              <span className="key-ticket">{roundTag(key.round)}</span>
              {[focus, opponent].map(id => <span key={id} className="key-buy">
                <b><BuyName value={r.teams[id].buy}/></b><span>{money(r.teams[id].equipment)}</span>
              </span>)}
              <span className="key-result" data-result={result}>
                {result === 'won' ? (zh ? '赢' : 'Win') : result === 'lost' ? (zh ? '输' : 'Loss') : t(`outcome.${result}`)}
              </span>
            </button>
            <ReplayButton round={key.round} economic/>
          </div>
        })}
      </article>
    })}
    {!!report.cash_missing.length && <p>
      {zh ? '买前现金未记录，以下回合无法判定购买决策' : 'Pre-buy cash unavailable for these decisions'} · {report.cash_missing.map(roundTag).join(' · ')}
      {report.id !== 'example' && <button type="button" onClick={reupload} className="report-link ml-2">
        {zh ? '重新上传原 demo' : 'Re-upload original demo'}
      </button>}
    </p>}
  </section>
}
