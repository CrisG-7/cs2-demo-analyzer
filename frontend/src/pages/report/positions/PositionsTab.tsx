import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useReport } from '../ReportPage'
import { AttackRoutes } from './AttackRoutes'
import { DefensePace } from './DefensePace'
import { type Filter, sample } from './model'
import { AttackSetup, DefenseSetup } from './Setups'
import './positions.css'

export function PositionsTab() {
  const { t } = useTranslation()
  const { report, filters, setFilters, opponent, opponentName } = useReport()
  const { side, pace, buy } = filters
  const { rows, hasSide } = sample(report, opponent, filters)
  const ct = side === 'CT'
  const View = ct ? (pace ? DefensePace : DefenseSetup) : (pace ? AttackRoutes : AttackSetup)
  const label = t('map.opponent', { name: opponentName })

  function change(next: Partial<Filter>) {
    setFilters({ ...filters, ...next })
  }

  return (
    <section className="positions flex min-w-0 flex-col gap-4" data-side={side}>
      <div className="map-row">
        <div className="flex max-w-full flex-wrap items-center gap-2 max-md:w-full md:gap-3">
          <div role="group" aria-label={t('map.side')} className="map-segment">
            {(['CT', 'T'] as const).map((s) => (
              <Button key={s} variant="segment" aria-pressed={s === side} onClick={() => change({ side: s })}
                className={cn('md:px-5', s === side && 'map-ink')}>{s}</Button>
            ))}
          </div>
          <div role="group" aria-label={t('map.view')} className="map-segment">
            <Button variant="segment" aria-pressed={!pace} onClick={() => change({ pace: false })}>
              {ct ? t('map.ctSetup') : t('map.tSetup')}
            </Button>
            <Button variant="segment" aria-pressed={pace} onClick={() => change({ pace: true })}>
              {ct ? t('map.ctPace') : t('map.tRoutes')}
            </Button>
          </div>
          <span aria-live="polite" className="font-mono text-label text-text-2 max-md:ml-auto">
            {t('map.rounds', { count: rows.length })}
          </span>
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 max-md:w-full">
          <span className="map-note">{label}</span>
          <div role="group" aria-label={label} className="map-segment max-md:w-full">
            {(['all', 'eco', 'force', 'full'] as const).map((value) => (
              <Button key={value} variant="segment" aria-pressed={buy === value}
                className="grow" onClick={() => change({ buy: value })}>{t(`map.${value}`)}</Button>
            ))}
          </div>
        </div>
      </div>
      {rows.length === 0 ? (
        <p className="border border-border bg-panel p-5 text-text-2" role="status">
          {hasSide ? t('map.noBuy') : t('map.noSide')}
        </p>
      ) : (
        <>
          {rows.length < 3 && <p className="text-aux text-text-2">{t('map.small', { count: rows.length })}</p>}
          <div className="grid min-w-0 items-start gap-5 lg:grid-cols-[minmax(0,1fr)_320px] xl:grid-cols-[minmax(0,1fr)_340px]">
            {/* 切视图或样本即丢弃局部选择和计时器，换语言、查详情则保留。 */}
            <View key={side + buy + pace} rows={rows} />
          </div>
        </>
      )}
    </section>
  )
}
