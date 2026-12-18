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
  const { t, i18n } = useTranslation()
  const zh = i18n.language === 'zh'
  const { report, focus, opponent, focusName, opponentName, openRound } = useReport()
  return <>
    <QuickView/>
    <div className="overview-grid">
      <section className="match-panel">
        <header><h3>{zh ? '逐局概览' : 'Round overview'}</h3>
          <span>{zh ? '点局号看回合数据' : 'Round number for stats'}</span></header>
        <div className="round-overview">
          <div className="overview-line">
            <span>{zh ? '回合' : 'Round'}</span>
            <span>{zh ? '胜方' : 'Win'}</span>
            <span>{focusName}</span><span>{opponentName}</span>
            <span>{zh ? '结束方式' : 'Result'}</span>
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
  const { t, i18n } = useTranslation()
  const zh = i18n.language === 'zh'
  const { report, focus, focusName, opponent, openRound, openTab } = useReport()
  const pistols = report.rounds.filter(r => r.pistol)
  return <aside className="overview-summary">
    <section className="match-panel">
      <header><h3>{zh ? '分段比分' : 'Halves'}</h3><span>{focusName}</span></header>
      <div>
        {sectionRows(report.rounds, report.sections).map(({ items, score, overtime, half, sides }) => {
          const side = sides[focus]
          return <div key={items[0]?.round} className="summary-line">
            <span><b data-side={side}>{side}</b> {overtime ? (zh ? '加时 ' : 'OT ') + overtime + ' · ' : ''}
              {half === 1 ? (zh ? '上半场' : 'First half') : (zh ? '下半场' : 'Second half')}</span>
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
      <header><h3>{zh ? '他们怎么起' : 'Purchases'}</h3><span>{zh ? '局数 / 赢局' : 'Played / Won'}</span></header>
      <div>
        {report.buys.map(({ buy, rounds, wins }) => <div className="summary-line" key={buy}>
          <b><BuyName value={buy}/></b>
          <span className="font-mono">{rounds.length} / {wins}</span>
        </div>)}
        <button onClick={e => openTab('economy', e.currentTarget, { keyRounds: true })} className="summary-economy">
          {zh ? '看关键经济局' : 'Key rounds'}　→
        </button>
      </div>
    </section>
  </aside>
}
