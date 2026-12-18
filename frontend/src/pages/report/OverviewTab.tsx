import { useTranslation } from 'react-i18next'
import type { RoundSummary } from '@/lib/api'
import { money, roundTag } from '@/lib/format'
import { QuickView } from './QuickView'
import { BuyName } from './ReportBuy'
import { useReport } from './ReportPage'
import { outcome, sectionRows } from './results'
import './overview.css'

function TeamBuy({ team }: { team: RoundSummary['teams']['A'] }) {
  return <span className="round-buy">
    <span><b data-side={team.side}>{team.side}</b> <BuyName value={team.buy}/></span>
    <span className="font-mono">{money(team.equipment)}</span>
  </span>
}

export function OverviewTab() {
  const { t } = useTranslation()
  const { report, focus, opponent, focusName, opponentName, openRound } = useReport()
  return <>
    <QuickView/>
    <div className="overview-grid">
      <section className="match-panel">
        <header><h3>{t('brief.roundOverview')}</h3>
          <span>{t('brief.roundHint')}</span></header>
        <div className="round-overview">
          <div className="overview-line">
            <span>{t('brief.round')}</span>
            <span>{t('brief.winner')}</span>
            <span>{focusName}</span><span>{opponentName}</span>
            <span>{t('brief.endReason')}</span>
          </div>
          <ol>
            {report.rounds.map(item => {
              const side = item.winner && item.teams[item.winner].side
              return <li className="overview-line" key={item.round}>
                <button className="overview-round" data-side={item.teams[focus].side} aria-haspopup="dialog"
                  onClick={e => openRound(item.round, e.currentTarget)}>
                  {roundTag(item.round)}<span aria-hidden="true"> ↗</span>
                </button>
                {side ? <b data-side={side}>{side}</b> : <span>{item.win_reason === 'round_draw' ? '—' : t('outcome.unknown')}</span>}
                <TeamBuy team={item.teams[focus]}/>
                <TeamBuy team={item.teams[opponent]}/>
                <span>{t(`reason.${item.win_reason ?? 'unknown'}`)}</span>
              </li>
            })}
          </ol>
        </div>
      </section>
      <Summary/>
    </div>
  </>
}

function Summary() {
  const { t } = useTranslation()
  const { report, focus, focusName, opponent, openRound, openTab } = useReport()
  const pistols = report.rounds.filter(r => r.pistol)
  return <aside className="overview-summary">
    <section className="match-panel">
      <header><h3>{t('brief.halves')}</h3><span>{focusName}</span></header>
      <div>
        {sectionRows(report.rounds, report.sections).map(({ items, score, overtime, half, sides }) => {
          const side = sides[focus]
          return <div key={items[0]?.round} className="summary-line">
            <span><b data-side={side}>{side}</b> {overtime ? t('brief.overtime', { overtime }) + ' · ' : ''}
              {half === 1 ? t('brief.firstHalf') : t('brief.secondHalf')}</span>
            <strong>{score[focus]} : {score[opponent]}</strong>
          </div>
        })}
      </div>
    </section>
    <section className="match-panel">
      <header><h3>{t('buy.pistol')}</h3></header>
      <div>
        {!pistols.length && <p>—</p>}
        {pistols.map(item => <div className="summary-line" key={item.round}>
          <button className="overview-round" aria-haspopup="dialog" data-side={item.teams[focus].side}
            onClick={e => openRound(item.round, e.currentTarget)}>{roundTag(item.round)} <span aria-hidden="true">↗</span></button>
          <span>{t(`reason.${item.win_reason ?? 'unknown'}`)}</span>
          <b>{t(`outcome.${outcome(item, focus)}`)}</b>
        </div>)}
      </div>
    </section>
    <section className="match-panel">
      <header><h3>{t('brief.purchases')}</h3><span>{t('brief.playedWon')}</span></header>
      <div>
        {report.buys.map(({ buy, rounds, wins }) => <div className="summary-line" key={buy}>
          <b><BuyName value={buy}/></b>
          <span className="font-mono">{rounds.length} / {wins}</span>
        </div>)}
        <button onClick={e => openTab('economy', e.currentTarget, { keyRounds: true })} className="summary-economy">
          {t('brief.viewKeyRounds')}　→
        </button>
      </div>
    </section>
  </aside>
}
