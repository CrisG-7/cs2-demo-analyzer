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
  const { t } = useTranslation()
  const { report, focusName } = useReport()
  return <>
    <ReportHint name="economy" text={t('brief.economyTip')} help={t('brief.economyHelp')} />
    <div className="economy-grid">
      <section className="match-panel">
        <header><h3>{t('brief.purchases')}</h3><span>{focusName}</span></header>
        {report.buys.map(({ buy, rounds, wins, losses }) => <div className="economy-buy" key={buy}>
          <div><b><BuyName value={buy}/></b>
            <span>{t('map.rounds', { count: rounds.length })} · {wins} {t('brief.win')} / {losses} {t('brief.loss')}</span>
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
  const { t } = useTranslation()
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
      info.push(k.gap == null ? t('brief.upset', { winner }) :
        t('brief.upsetWithGap', { winner, gap: money(k.gap) }))
    }
    if (k.eco_end) {
      const first = roundTag(k.round + 1)
      const n = k.eco_end - k.round
      const gear = report.rounds.find((r) => r.round === k.round + 1)?.teams[focus].equipment
      if (n > 1) {
        const range = first + '–' + roundTag(k.eco_end).slice(1)
        info.push(t('brief.consecutiveEcos', { range, rounds: n }))
      } else {
        info.push(gear == null ? t('brief.nextEco', { first }) :
          t('brief.nextEcoWithGear', { first, gear: money(gear) }))
      }
    }
    if (k.cash != null) {
      info.push(t('brief.beforeAndAfter', { cash: money(k.cash), left: money(k.left ?? null) }))
    }
    return info
  }

  return <section className="match-panel key-rounds" ref={panel} tabIndex={-1}>
    <header>
      <h3>{t('brief.keyRounds')}</h3>
      <span>{tooMany && !all ? t('brief.topThree') : t('brief.sequences', { count: segments.length })}</span>
      {tooMany && <button type="button" aria-expanded={all} onClick={() => showAll(!all)}>
        {all ? t('brief.showLess') : t('brief.seeAll', { total: segments.length })}
        <svg aria-hidden="true" width="13" height="13" viewBox="0 0 16 16">
          <path d="M3 6l5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.6"/>
        </svg>
      </button>}
    </header>
    {!segments.length ? <p>{t('brief.noKeyRounds')}</p> :
      <div className="key-labels">
        <span>{t('brief.round')}</span>
        {[focusName, opponentName].map((name, i) => <span key={i}>{name}<small> · {t('brief.avgGear')}</small></span>)}
        <span>{t('brief.result')}</span>
        <span>{t('brief.replay')}</span>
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
                {result === 'won' ? t('brief.win') : result === 'lost' ? t('brief.loss') : t(`outcome.${result}`)}
              </span>
            </button>
            <ReplayButton round={key.round} economic/>
          </div>
        })}
      </article>
    })}
    {!!report.cash_missing.length && <p>
      {t('brief.cashMissing')} · {report.cash_missing.map(roundTag).join(' · ')}
      {report.id !== 'example' && <button type="button" onClick={reupload} className="report-link ml-2">
        {t('brief.reupload')}
      </button>}
    </p>}
  </section>
}
