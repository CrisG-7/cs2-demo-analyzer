import { useTranslation } from 'react-i18next'
import { QuickView } from './QuickView'
import { RoundButton } from './RoundButton'

import { BuyTag } from '@/components/BuyTag'
import { SideTag } from '@/components/SideTag'
import type { RoundSummary } from '@/lib/api'
import { money, roundTag } from '@/lib/format'

import { useIsPhone } from '@/lib/useIsPhone'

import { Panel, PanelTitle } from './Panel'
import { type ReportContext, useReport } from './ReportPage'
import { outcome, sectionRows } from './results'

export function OverviewTab() {
  const { t } = useTranslation()
  const context = useReport()
  const isPhone = useIsPhone()
  return (
    <>
    <QuickView />
    <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_256px] xl:grid-cols-[minmax(0,1fr)_320px]">
      <Panel>
        <PanelTitle note={t('overview.note')}>{t('overview.title')}</PanelTitle>
        {isPhone ? <RoundList {...context} /> : <RoundTable {...context} />}
      </Panel>
      <Summary {...context} />
    </div>
    </>
  )
}

function Winner({ item }: { item: RoundSummary }) {
  const { t } = useTranslation()
  if (!item.winner) return item.win_reason === 'round_draw' ? '—' : t('outcome.unknown')
  const side = item.teams[item.winner].side
  return <strong className={side === 'CT' ? 'text-side-ct' : 'text-side-t'}>{side}</strong>
}

function TeamBuy({ team }: { team: RoundSummary['teams']['A'] }) {
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      <SideTag side={team.side} />
      <BuyTag buy={team.buy} />
      <span className="font-mono text-label text-text-2">{money(team.equipment)}</span>
    </span>
  )
}

function RoundTable({ report, focus, opponent, focusName, opponentName, openRound }: ReportContext) {
  const { t } = useTranslation()
  return (
    <table className="w-full border-collapse">
      <thead>
        <tr className="text-left font-mono text-label-sm wrap-anywhere text-text-3 *:px-2.5 *:py-2.5 *:font-normal xl:*:px-4 en:tracking-label">
          <th scope="col" className="w-px whitespace-nowrap">{t('overview.round')}</th>
          <th scope="col" className="w-px whitespace-nowrap">{t('overview.winner')}</th>
          <th scope="col">{focusName}</th>
          <th scope="col">{opponentName}</th>
          <th scope="col">{t('overview.end')}</th>
        </tr>
      </thead>
      <tbody>
        {report.rounds.map((item) => (
          <tr key={item.round} className="border-t border-border *:px-2.5 *:py-2.5 xl:*:px-4">
            <th scope="row" className="text-left font-mono text-label font-normal"><RoundButton round={item.round} className="min-h-11" onOpen={openRound} /></th>
            <td><Winner item={item} /></td>
            <td><TeamBuy team={item.teams[focus]} /></td>
            <td><TeamBuy team={item.teams[opponent]} /></td>
            <td className="text-aux text-text-2">{t(`reason.${item.win_reason ?? 'unknown'}`)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

// 手机每局一行，两队金额和当局阵营都保留。
function RoundList({ report, focus, opponent, focusName, opponentName, openRound }: ReportContext) {
  const { t } = useTranslation()
  return (
    <ol className="divide-y divide-border">
      {report.rounds.map((item) => (
        <li key={item.round} className="grid gap-1.5 px-4 py-3 text-aux">
          <span className="flex flex-wrap items-center gap-x-2">
            <RoundButton round={item.round} onOpen={openRound} />
            <span>{t('overview.winner')} <Winner item={item} /></span>
            <span className="ml-auto text-text-2">{t(`reason.${item.win_reason ?? 'unknown'}`)}</span>
          </span>
          {[focus, opponent].map((team) => (
            <span key={team} className="grid grid-cols-[1fr_auto] items-center gap-2">
              <span className="wrap-anywhere text-text-2">{team === focus ? focusName : opponentName}</span>
              <TeamBuy team={item.teams[team]} />
            </span>
          ))}
        </li>
      ))}
    </ol>
  )
}

function Summary({ report, focus, opponent, openTab }: ReportContext) {
  const { t } = useTranslation()
  return (
    <Panel>
      <PanelTitle>{t('summary.title')}</PanelTitle>
      {sectionRows(report.rounds, report.sections).map(({ items, score, overtime, half, sides }) => {
        const side = sides[focus]
        return (
          <div key={items[0]?.round} className="border-b border-border px-4 py-3">
            <div className="flex items-center justify-between gap-2">
              <strong>{overtime ? t('timeline.overtime', { n: overtime, side }) : t(`summary.half${half}`, { side })}</strong>
              <span className="font-display text-num leading-tight font-semibold">{score[focus]} : {score[opponent]}</span>
            </div>
            {items.filter((item) => item.pistol).map((item) => (
              <p key={item.round} className="mt-2 flex justify-between gap-2 text-aux text-text-2">
                <span>{t('buy.pistol')} · <span className="font-mono text-label">{roundTag(item.round)}</span></span>
                <span>{t(`outcome.${outcome(item, focus)}`)}</span>
              </p>
            ))}
          </div>
        )
      })}
      <PanelTitle note={t('summary.stats')}>{t('economy.buysTitle')}</PanelTitle>
      <dl>
        {report.buys.map(({ buy, rounds, wins }) => (
          <div key={buy} className="flex items-center justify-between gap-3 border-b border-border px-4 py-2.5">
            <dt><BuyTag buy={buy} /></dt>
            <dd className="font-mono text-aux">{rounds.length} / {wins}</dd>
          </div>
        ))}
      </dl>
      <button type="button" onClick={(e) => openTab('economy', e.currentTarget)}
        className="inline-flex min-h-11 items-center px-4 text-aux text-accent-text hover:text-text"
      >
        {t('summary.link')}
      </button>
    </Panel>
  )
}
