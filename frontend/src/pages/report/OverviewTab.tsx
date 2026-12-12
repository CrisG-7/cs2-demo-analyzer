import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { BuyTag } from '@/components/BuyTag'
import { SectionLabel } from '@/components/SectionLabel'
import { SideTag } from '@/components/SideTag'
import type { Buy } from '@/lib/api'
import { money, roundTag } from '@/lib/format'
import * as routes from '@/lib/routes'
import { useIsPhone } from '@/lib/useIsPhone'
import { cn } from '@/lib/utils'

import { type ReportContext, useReport } from './ReportPage'
import { RoundButton } from './RoundButton'

export function OverviewTab() {
  const { t } = useTranslation()
  const context = useReport()
  const isPhone = useIsPhone()
  return (
    <div className="flex flex-wrap items-start gap-6">
      <section aria-labelledby="rounds-title" className="flex min-w-0 flex-[999_1_560px] flex-col gap-2.5">
        <h2 id="rounds-title" className="leading-none">
          <SectionLabel>{t('overview.title')}</SectionLabel>
        </h2>
        {isPhone ? <RoundList {...context} /> : <RoundTable {...context} />}
        {!isPhone && <p className="text-aux text-text-3">{t('overview.note')}</p>}
      </section>
      <Summary {...context} />
    </div>
  )
}

function RoundTable({ report, focus, opponent, focusName, opponentName, openRound }: ReportContext) {
  const { t } = useTranslation()
  const names = { [focus]: focusName, [opponent]: opponentName }
  return (
    <div className="overflow-x-auto border border-border bg-panel">
      <table className="w-full min-w-160 border-collapse">
        <thead>
          <tr className="text-left font-mono text-label-sm text-text-3 *:border-b *:border-border *:px-3 *:py-2.5 *:font-normal en:tracking-label">
            <th scope="col">{t('overview.round')}</th>
            <th scope="col">{t('overview.winner')}</th>
            <th scope="col">{focusName}</th>
            <th scope="col">{opponentName}</th>
            <th scope="col">{t('overview.end')}</th>
          </tr>
        </thead>
        <tbody>
          {report.rounds.map(({ round, winner, win_reason, teams }) => (
            <tr key={round} className="*:border-b *:border-border *:px-3 *:py-2 last:*:border-b-0">
              <td>
                <RoundButton round={round} onOpen={openRound} />
              </td>
              <td className={cn('font-display text-lead font-semibold wrap-anywhere', winner !== focus && 'text-text-2')}>
                {winner ? names[winner] : '—'}
              </td>
              <td>
                <span className="flex flex-wrap items-center gap-2">
                  <SideTag side={teams[focus].side} />
                  <BuyTag buy={teams[focus].buy} />
                  <span className="font-mono text-label text-text-2">{money(teams[focus].equipment)}</span>
                </span>
              </td>
              <td>
                <span className="flex flex-wrap items-center gap-2">
                  <BuyTag buy={teams[opponent].buy} />
                  <span className="font-mono text-label text-text-2">{money(teams[opponent].equipment)}</span>
                </span>
              </td>
              <td className="text-aux text-text-2">{t(`reason.${win_reason}`)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// 手机上每回合一行，不用横向滑动。
function RoundList({ report, focus, opponent, focusName, openRound }: ReportContext) {
  const { t } = useTranslation()
  return (
    <ul className="border border-border bg-panel">
      {report.rounds.map(({ round, winner, win_reason, teams }) => (
        <li
          key={round}
          className="grid grid-cols-[52px_minmax(0,1fr)] gap-x-2.5 gap-y-1 border-b border-border px-3 py-2.5 last:border-b-0"
        >
          <RoundButton round={round} onOpen={openRound} className="row-span-2 self-start px-1.5" />
          <span className="text-aux wrap-anywhere text-text-3">
            {winner && (
              <>
                <span className={winner === focus ? 'text-text' : 'text-text-2'}>
                  {t(winner === focus ? 'report.won' : 'report.lost', { name: focusName })}
                </span>
                {' · '}
              </>
            )}
            {t(`reason.${win_reason}`)}
          </span>
          <span className="flex flex-wrap items-center gap-1.5 text-label">
            <SideTag side={teams[focus].side} />
            <BuyTag buy={teams[focus].buy} />
            <span className="text-text-3">{t('overview.opponent')}</span>
            <BuyTag buy={teams[opponent].buy} />
          </span>
        </li>
      ))}
    </ul>
  )
}

const BAR: Record<Buy, string> = {
  full: 'bg-buy-full',
  half: 'bg-buy-half',
  force: 'bg-buy-force',
  eco: 'bg-buy-eco',
  pistol: 'bg-accent',
}

function Summary({ report, focus, focusName, opponentName, openRound }: ReportContext) {
  const { t } = useTranslation()
  const total = report.rounds.length
  return (
    <section aria-labelledby="summary-title" className="flex min-w-0 flex-[1_1_320px] flex-col gap-2.5">
      <h2 id="summary-title" className="leading-none">
        <SectionLabel>{t('summary.title')}</SectionLabel>
      </h2>
      <div className="flex flex-col gap-4.5 border border-border bg-panel p-4.5">
        <div className="flex flex-col gap-2">
          <span className="text-aux wrap-anywhere text-text-2">
            {t('summary.halves', { a: focusName, b: opponentName })}
          </span>
          <div className="grid grid-cols-2 gap-2">
            {report.halves.map(({ half, side, wins, losses }) => (
              <div key={half ?? 'overtime'} className="border border-border px-3 py-2.5">
                <span
                  className={cn(
                    'block font-mono text-label-sm en:tracking-label',
                    side === 'CT' ? 'text-side-ct' : side === 'T' ? 'text-side-t' : 'text-text-3',
                  )}
                >
                  {half ? t(`summary.half${half}`, { side }) : t('summary.overtime')}
                </span>
                <span className="font-display text-num font-semibold">{`${wins} : ${losses}`}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="flex flex-col gap-2">
          <span className="text-aux text-text-2">{t('summary.pistols')}</span>
          <div className="flex flex-wrap gap-2">
            {report.pistols.map(({ round, winner }) => (
              <RoundButton key={round} round={round} onOpen={openRound}>
                {winner
                  ? t(winner === focus ? 'summary.won' : 'summary.lost', { round: roundTag(round) })
                  : roundTag(round)}
              </RoundButton>
            ))}
          </div>
        </div>
        <div className="flex flex-col gap-2">
          <span className="text-aux wrap-anywhere text-text-2">
            {t('summary.buys', { name: focusName, count: total })}
          </span>
          {report.buys.map(({ buy, rounds, wins }) => (
            <div key={buy} className="grid grid-cols-[76px_minmax(0,1fr)_96px] items-center gap-2.5">
              <BuyTag buy={buy} />
              <span className="h-1.5 bg-raised">
                <span
                  className={cn('block h-1.5 opacity-70', BAR[buy])}
                  style={{ width: `${Math.round((rounds.length / total) * 100)}%` }}
                />
              </span>
              <span className="text-right font-mono text-label text-text-2">
                {t('summary.count', { rounds: rounds.length, wins })}
              </span>
            </div>
          ))}
        </div>
        <Link
          to={routes.economy(report.id, focus)}
          preventScrollReset
          className="w-fit text-aux text-accent underline hover:text-accent-hover"
        >
          {t('summary.link')}
        </Link>
      </div>
    </section>
  )
}
