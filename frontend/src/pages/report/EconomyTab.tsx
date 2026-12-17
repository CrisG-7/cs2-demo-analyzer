import { useTranslation } from 'react-i18next'

import { BuyTag } from '@/components/BuyTag'
import type { KeyRound, Report, RoundSummary } from '@/lib/api'
import { useIsPhone } from '@/lib/useIsPhone'

import { Panel, PanelTitle } from './Panel'
import { outcome } from './results'
import { type ReportContext, useReport } from './ReportPage'
import { RoundButton, RoundLinks } from './RoundButton'

export function EconomyTab() {
  const context = useReport()
  return (
    <>
      <Buys {...context} />
      <KeyRounds {...context} />
    </>
  )
}

const NOTE_CLASS = 'border-t border-border px-4 py-3 text-aux wrap-anywhere text-text-3'
const TABLE_BOX_CLASS = 'overflow-x-auto'
const HEAD_ROW_CLASS =
  'text-left font-mono text-label-sm wrap-anywhere text-text-3 *:border-b *:border-border *:px-3.5 *:py-2.5 *:font-normal en:tracking-label'
const ROW_CLASS = 'align-middle *:border-b *:border-border *:px-3.5 *:py-3 last:*:border-b-0'
const RESULT_CLASS = 'font-display text-num leading-[1.1] font-semibold whitespace-nowrap'

// ---------------------------------------------------------------------------
// 他们怎么起
// ---------------------------------------------------------------------------

function Buys(context: ReportContext) {
  const { t } = useTranslation()
  const isPhone = useIsPhone()
  return (
    <Panel>
      <PanelTitle>{t('economy.buysTitle')}</PanelTitle>
      {isPhone ? <BuyList {...context} /> : <BuyTable {...context} />}
      <p className={NOTE_CLASS}>
        {isPhone ? t('economy.phoneNote', { name: context.focusName }) : t('economy.fullNote')}
      </p>
    </Panel>
  )
}

type Buy = Report['buys'][number]

const winLoss = ({ wins, losses }: Buy) => `${wins} / ${losses}`

function BuyTable({ report }: ReportContext) {
  const { t } = useTranslation()
  return (
    <div className={TABLE_BOX_CLASS}>
      <table className="w-full min-w-160 border-collapse">
        <thead>
          <tr className={HEAD_ROW_CLASS}>
            <th scope="col">{t('economy.buyType')}</th>
            <th scope="col" className="text-right">
              {t('economy.times')}
            </th>
            <th scope="col" className="text-right whitespace-nowrap">
              {t('economy.winLoss')}
            </th>
            <th scope="col">{t('economy.round')}</th>
          </tr>
        </thead>
        <tbody>
          {report.buys.map((item) => (
            <tr key={item.buy} className={ROW_CLASS}>
              <td>
                <BuyTag buy={item.buy} />
              </td>
              <td className="text-right font-mono text-aux">{item.rounds.length}</td>
              <td className="text-right">
                <span className={RESULT_CLASS}>{winLoss(item)}</span>
              </td>
              <td>
                <RoundLinks rounds={item.rounds} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function BuyList({ report }: ReportContext) {
  const { t } = useTranslation()
  return (
    <ul>
      {report.buys.map((item) => (
        <li key={item.buy} className="flex flex-col gap-2 border-b border-border px-3.5 py-3 last:border-b-0">
          <span className="flex items-center justify-between gap-2.5">
            <BuyTag buy={item.buy} />
            <span className="inline-flex items-baseline gap-2.5">
              <span className="text-label text-text-3">{t('economy.count', { count: item.rounds.length })}</span>
              <span className={RESULT_CLASS}>{winLoss(item)}</span>
            </span>
          </span>
          <RoundLinks rounds={item.rounds} />
        </li>
      ))}
    </ul>
  )
}

// ---------------------------------------------------------------------------
// 关键经济局
// ---------------------------------------------------------------------------

function KeyRounds(context: ReportContext) {
  const { t } = useTranslation()
  const isPhone = useIsPhone()
  const { report } = context
  const byNumber = new Map(report.rounds.map((round) => [round.round, round]))
  const items = report.key_rounds.map(({ round, reasons }) => ({ ...byNumber.get(round)!, reasons }))
  return (
    <Panel>
      <PanelTitle>{t('economy.keyTitle')}</PanelTitle>
      {items.length === 0 ? (
        <p className="p-4 text-text-2">{t('economy.none')}</p>
      ) : (
        <>
          {isPhone ? <KeyRoundCards items={items} {...context} /> : <KeyRoundTable items={items} {...context} />}
          <p className={NOTE_CLASS}>{t('economy.keyNote')}</p>
        </>
      )}
    </Panel>
  )
}

type Item = RoundSummary & Pick<KeyRound, 'reasons'>
type KeyRoundsProps = ReportContext & { items: Item[] }

function KeyRoundTable({ items, focus, opponent, focusName, opponentName, openRound }: KeyRoundsProps) {
  const { t } = useTranslation()
  return (
    <div className={TABLE_BOX_CLASS}>
      <table className="w-full min-w-160 border-collapse">
        <thead>
          <tr className={HEAD_ROW_CLASS}>
            <th scope="col">{t('economy.round')}</th>
            <th scope="col">{focusName}</th>
            <th scope="col">{opponentName}</th>
            <th scope="col">{t('economy.result')}</th>
            <th scope="col" className="w-2/5">
              {t('economy.why')}
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.round} className={ROW_CLASS}>
              <td>
                <RoundButton round={item.round} onOpen={openRound} />
              </td>
              <td>
                <BuyTag buy={item.teams[focus].buy} />
              </td>
              <td>
                <BuyTag buy={item.teams[opponent].buy} />
              </td>
              <td className="whitespace-nowrap">
                <Result item={item} focus={focus} />
              </td>
              <td>
                <Reasons reasons={item.reasons} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function KeyRoundCards({ items, focus, opponent, openRound }: KeyRoundsProps) {
  const { t } = useTranslation()
  return (
    <ul className="divide-y divide-border">
      {items.map((item) => (
        <li key={item.round} className="flex flex-col gap-2 px-3.5 py-3">
          <span className="flex flex-wrap items-center gap-2">
            <RoundButton round={item.round} onOpen={openRound} />
            <BuyTag buy={item.teams[focus].buy} />
            <span className="text-label text-text-3">{t('overview.opponent')}</span>
            <BuyTag buy={item.teams[opponent].buy} />
            <span className="ml-auto">
              <Result item={item} focus={focus} />
            </span>
          </span>
          <Reasons reasons={item.reasons} />
        </li>
      ))}
    </ul>
  )
}

function Result({ item, focus }: { item: RoundSummary; focus: ReportContext['focus'] }) {
  const { t } = useTranslation()
  const result = outcome(item, focus)
  return result === 'draw' ? '—' : t(`outcome.${result}`)
}

// 原因是从前几回合推算的，所以用虚线边框。
function Reasons({ reasons }: Pick<KeyRound, 'reasons'>) {
  const { t } = useTranslation()
  if (reasons.length === 0) return <span className="text-text-2">—</span>
  return (
    <span className="flex flex-wrap gap-1.5">
      {reasons.map((reason) => (
        <span
          key={reason.key}
          className="border border-dashed border-border-strong px-2 py-px text-label wrap-anywhere text-text-2"
        >
          {reason.key === 'upset_by'
            ? t(`economy.reason.upset_by.${reason.buy}`)
            : reason.key === 'losing_streak'
              ? t('economy.reason.losing_streak', { rounds: reason.count })
              : t(`economy.reason.${reason.key}`)}
        </span>
      ))}
    </span>
  )
}
