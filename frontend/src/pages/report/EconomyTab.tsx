import { useTranslation } from 'react-i18next'

import { BuyTag } from '@/components/BuyTag'
import { SectionLabel } from '@/components/SectionLabel'
import type { Situation } from '@/lib/api'
import { useIsPhone } from '@/lib/useIsPhone'

import { type ReportContext, useReport } from './ReportPage'
import { RoundButton } from './RoundButton'

export function EconomyTab() {
  const { t, i18n } = useTranslation()
  const context = useReport()
  const isPhone = useIsPhone()
  const hasSmallSample = context.report.situations.some(({ rounds }) => rounds.length === 1)
  // 手机上没有「胜 / 负」表头，所以多一句说明
  const notes = [
    isPhone && t('economy.resultNote', { name: context.focusName }),
    hasSmallSample && t('economy.small'),
  ].filter(Boolean)
  return (
    <div className="flex flex-wrap items-start gap-6">
      <section aria-labelledby="situations-title" className="flex min-w-0 flex-[999_1_560px] flex-col gap-2.5">
        <h2 id="situations-title" className="font-cjk text-num leading-[1.25] font-semibold md:text-section md:leading-[1.2]">
          {t('economy.title')}
        </h2>
        {isPhone ? <SituationCards {...context} /> : <SituationTable {...context} />}
        {notes.length > 0 && (
          <p className="text-aux wrap-anywhere text-text-3">{notes.join(i18n.language === 'zh' ? '' : ' ')}</p>
        )}
      </section>
      <WinRates {...context} />
    </div>
  )
}

const RESULT_CLASS = 'shrink-0 font-display text-num leading-[1.1] font-semibold whitespace-nowrap'

function SituationName({ situation: { key, rounds } }: { situation: Situation }) {
  const { t } = useTranslation()
  return (
    <>
      <span className="block">{t(`economy.key.${key}`)}</span>
      <span className="text-aux text-text-3">{t('common.rounds', { count: rounds.length })}</span>
    </>
  )
}

function Bought({ situation }: { situation: Situation }) {
  return (
    <span className="flex flex-wrap gap-1.5">
      {situation.buys.map(({ buy, count }) => (
        <BuyTag key={buy} buy={buy} count={count} />
      ))}
    </span>
  )
}

function Rounds({ situation, onOpen }: { situation: Situation; onOpen: ReportContext['openRound'] }) {
  return (
    <span className="flex flex-wrap gap-1.5">
      {situation.rounds.map((round) => (
        <RoundButton key={round} round={round} onOpen={onOpen} className="max-md:min-w-11 max-md:py-1" />
      ))}
    </span>
  )
}

function SituationTable({ report, focusName, openRound }: ReportContext) {
  const { t } = useTranslation()
  return (
    <div className="overflow-x-auto border border-border bg-panel">
      <table className="w-full min-w-160 border-collapse">
        <thead>
          <tr className="text-left font-mono text-label-sm text-text-3 *:border-b *:border-border *:px-3.5 *:py-2.5 *:font-normal en:tracking-label">
            <th scope="col">{t('economy.situation')}</th>
            <th scope="col">{t('economy.bought', { name: focusName })}</th>
            <th scope="col" className="text-right">
              {t('economy.result')}
            </th>
            <th scope="col">{t('economy.rounds')}</th>
          </tr>
        </thead>
        <tbody>
          {report.situations.map((situation) => (
            <tr
              key={situation.key}
              className="align-top *:border-b *:border-border *:p-3.5 last:*:border-b-0"
            >
              <td>
                <SituationName situation={situation} />
              </td>
              {situation.rounds.length === 0 ? (
                <td colSpan={3} className="text-text-3">
                  {t('economy.none')}
                </td>
              ) : (
                <>
                  <td>
                    <Bought situation={situation} />
                  </td>
                  <td className="text-right">
                    <span className={RESULT_CLASS}>{`${situation.wins} / ${situation.losses}`}</span>
                  </td>
                  <td>
                    <Rounds situation={situation} onOpen={openRound} />
                  </td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function SituationCards({ report, openRound }: ReportContext) {
  const { t } = useTranslation()
  return (
    <ul className="flex flex-col gap-2">
      {report.situations.map((situation) => (
        <li key={situation.key} className="flex flex-col gap-2.5 border border-border bg-panel p-3.5">
          <div className="flex items-baseline justify-between gap-2.5">
            <span>
              <SituationName situation={situation} />
            </span>
            {situation.rounds.length > 0 && (
              <span className={RESULT_CLASS}>{`${situation.wins} / ${situation.losses}`}</span>
            )}
          </div>
          {situation.rounds.length === 0 ? (
            <span className="text-aux text-text-3">{t('economy.none')}</span>
          ) : (
            <>
              <Bought situation={situation} />
              <Rounds situation={situation} onOpen={openRound} />
            </>
          )}
        </li>
      ))}
    </ul>
  )
}

function WinRates({ report, focusName }: ReportContext) {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="win-rate-title" className="flex min-w-0 flex-[1_1_320px] flex-col gap-2.5">
      <h2 id="win-rate-title" className="leading-none">
        <SectionLabel>{t('economy.winRate')}</SectionLabel>
      </h2>
      <div className="border border-border bg-panel">
        <table className="w-full border-collapse">
          <thead>
            <tr className="text-left font-mono text-label-sm text-text-3 *:border-b *:border-border *:px-3.5 *:py-2.5 *:font-normal en:tracking-label">
              <th scope="col" className="wrap-anywhere">
                {focusName}
              </th>
              <th scope="col" className="text-right">
                {t('economy.times')}
              </th>
              <th scope="col" className="text-right whitespace-nowrap">
                {t('economy.result')}
              </th>
            </tr>
          </thead>
          <tbody>
            {report.buys.map(({ buy, rounds, wins, losses }) => (
              <tr key={buy} className="*:border-b *:border-border *:px-3.5 *:py-2.5 last:*:border-b-0">
                <td>
                  <BuyTag buy={buy} />
                </td>
                <td className="text-right font-mono text-aux">{rounds}</td>
                <td className="text-right font-display text-card font-semibold whitespace-nowrap">{`${wins} / ${losses}`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-aux text-text-3">{t('economy.fullNote')}</p>
    </section>
  )
}
