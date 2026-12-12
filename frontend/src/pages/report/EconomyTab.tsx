import { useTranslation } from 'react-i18next'

import { BuyTag } from '@/components/BuyTag'
import type { KeyRound, Report, RoundSummary } from '@/lib/api'
import { useIsPhone } from '@/lib/useIsPhone'

import { type ReportContext, useReport } from './ReportPage'
import { RoundButton } from './RoundButton'

export function EconomyTab() {
  const context = useReport()
  return (
    <>
      <Buys {...context} />
      <KeyRounds {...context} />
    </>
  )
}

const SECTION_CLASS = 'flex flex-col gap-2.5'
const TITLE_CLASS = 'font-cjk text-num leading-[1.25] font-semibold md:text-section md:leading-[1.2]'
const NOTE_CLASS = 'text-aux wrap-anywhere text-text-3'
const TABLE_BOX_CLASS = 'overflow-x-auto border border-border bg-panel'
const HEAD_ROW_CLASS =
  'text-left font-mono text-label-sm text-text-3 *:border-b *:border-border *:px-3.5 *:py-2.5 *:font-normal en:tracking-label'
const ROW_CLASS = 'align-top *:border-b *:border-border *:px-3.5 *:py-3 last:*:border-b-0'
const RESULT_CLASS = 'font-display text-num leading-[1.1] font-semibold whitespace-nowrap'
// 手机上回合号要够大，方便点
const PHONE_ROUND_CLASS = 'min-w-11 py-1'

// ---------------------------------------------------------------------------
// 他们怎么起
// ---------------------------------------------------------------------------

function Buys(context: ReportContext) {
  const { t } = useTranslation()
  const isPhone = useIsPhone()
  return (
    <section aria-labelledby="buys-title" className={SECTION_CLASS}>
      <h2 id="buys-title" className={TITLE_CLASS}>
        {t('economy.buysTitle')}
      </h2>
      {isPhone ? <BuyList {...context} /> : <BuyTable {...context} />}
      <p className={NOTE_CLASS}>
        {isPhone ? t('economy.phoneNote', { name: context.focusName }) : t('economy.fullNote')}
      </p>
    </section>
  )
}

type Buy = Report['buys'][number]

const winLoss = ({ wins, losses }: Buy) => `${wins} / ${losses}`

function Rounds({ rounds, onOpen, className }: { rounds: number[]; onOpen: ReportContext['openRound']; className?: string }) {
  return (
    <span className="flex flex-wrap gap-1.5">
      {rounds.map((round) => (
        <RoundButton key={round} round={round} onOpen={onOpen} className={className} />
      ))}
    </span>
  )
}

function BuyTable({ report, focusName, openRound }: ReportContext) {
  const { t } = useTranslation()
  return (
    <div className={TABLE_BOX_CLASS}>
      <table className="w-full min-w-160 border-collapse">
        <thead>
          <tr className={HEAD_ROW_CLASS}>
            <th scope="col">{focusName}</th>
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
                <Rounds rounds={item.rounds} onOpen={openRound} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function BuyList({ report, openRound }: ReportContext) {
  const { t } = useTranslation()
  return (
    <ul className="border border-border bg-panel">
      {report.buys.map((item) => (
        <li key={item.buy} className="flex flex-col gap-2 border-b border-border px-3.5 py-3 last:border-b-0">
          <span className="flex items-center justify-between gap-2.5">
            <BuyTag buy={item.buy} />
            <span className="inline-flex items-baseline gap-2.5">
              <span className="text-label text-text-3">{t('economy.count', { count: item.rounds.length })}</span>
              <span className={RESULT_CLASS}>{winLoss(item)}</span>
            </span>
          </span>
          {item.rounds.length > 0 && (
            <Rounds rounds={item.rounds} onOpen={openRound} className={PHONE_ROUND_CLASS} />
          )}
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
    <section aria-labelledby="key-rounds-title" className={SECTION_CLASS}>
      <h2 id="key-rounds-title" className={TITLE_CLASS}>
        {t('economy.keyTitle')}
      </h2>
      {items.length === 0 ? (
        <p className="text-text-2">{t('economy.none')}</p>
      ) : (
        <>
          {isPhone ? <KeyRoundCards items={items} {...context} /> : <KeyRoundTable items={items} {...context} />}
          <p className={NOTE_CLASS}>{t('economy.keyNote')}</p>
        </>
      )}
    </section>
  )
}

type Item = RoundSummary & Pick<KeyRound, 'reasons'>
type KeyRoundsProps = ReportContext & { items: Item[] }

function KeyRoundTable({ items, focus, opponent, focusName, opponentName, openRound }: KeyRoundsProps) {
  const { t } = useTranslation()
  return (
    <div className={TABLE_BOX_CLASS}>
      <table className="w-full min-w-180 border-collapse">
        <thead>
          <tr className={HEAD_ROW_CLASS}>
            <th scope="col">{t('economy.round')}</th>
            <th scope="col">{focusName}</th>
            <th scope="col">{opponentName}</th>
            <th scope="col">{t('economy.result')}</th>
            <th scope="col" className="w-1/2">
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
                <Result winner={item.winner} focus={focus} />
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
    <ul className="flex flex-col gap-2">
      {items.map((item) => (
        <li key={item.round} className="flex flex-col gap-2 border border-border bg-panel px-3.5 py-3">
          <span className="flex flex-wrap items-center gap-2">
            <RoundButton round={item.round} onOpen={openRound} className={PHONE_ROUND_CLASS} />
            <BuyTag buy={item.teams[focus].buy} />
            <span className="text-label text-text-3">{t('overview.opponent')}</span>
            <BuyTag buy={item.teams[opponent].buy} />
            <span className="ml-auto">
              <Result winner={item.winner} focus={focus} />
            </span>
          </span>
          <Reasons reasons={item.reasons} />
        </li>
      ))}
    </ul>
  )
}

function Result({ winner, focus }: Pick<RoundSummary, 'winner'> & Pick<ReportContext, 'focus'>) {
  const { t } = useTranslation()
  // 平局没有胜方
  if (winner === null) return <span className="text-text-2">—</span>
  return winner === focus ? t('economy.won') : <span className="text-text-2">{t('economy.lost')}</span>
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
          className="border border-dashed border-border-strong px-2 py-px text-label whitespace-nowrap text-text-2"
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
