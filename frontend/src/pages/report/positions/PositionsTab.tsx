import { useState } from 'react'
import { FilterIcon } from '../FilterIcon'
import { ReportHint } from '../ReportHint'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { useReport } from '../ReportPage'
import { AttackRoutes } from './AttackRoutes'
import { Pushes } from './Pushes'
import { type Filter, restoreFilters, sample } from './model'
import { Setups } from './Setups'
import './positions.css'

export function PositionsTab() {
  const { t } = useTranslation()
  const [more, setMore] = useState(false)
  const { report, filters, setFilters, opponent, opponentName } = useReport()
  const { side, pace, buy } = filters
  const { rows, hasSide } = sample(report, opponent, filters)
  const restore = !rows.length && restoreFilters(report, filters)
  const ct = side === 'CT'
  const View = pace ? (ct ? Pushes : AttackRoutes) : Setups
  const label = t('map.opponent', { name: opponentName })

  function change(next: Partial<Filter>) {
    setFilters({ ...filters, ...next })
  }

  return (
    <section className="positions map-analysis" data-side={side}>
      <ReportHint name="positions" text={t('reportUi.positions.hint')}
        help={t('reportUi.positions.help')} />
      <div className="map-controls">
        <div className="map-controls">
          <div role="group" aria-label={t('map.side')} className="map-segment map-side">
            {(['CT', 'T'] as const).map((s) => (
              <Button key={s} variant="segment" aria-pressed={s === side} onClick={() => change({ side: s })}
                className="md:px-5">{s}</Button>
            ))}
          </div>
          <div role="group" aria-label={t('map.view')} className="map-segment">
            <Button variant="segment" aria-pressed={!pace} onClick={() => change({ pace: false })}>
              {ct ? t('map.ctSetup') : t('map.tSetup')}
            </Button>
            <Button variant="segment" aria-pressed={pace} onClick={() => change({ pace: true })}>
              {ct ? t('map.pushes') : t('map.tRoutes')}
            </Button>
          </div>
          <span aria-live="polite" className="map-note">
            {t('map.rounds', { count: rows.length })}
          </span>
        </div>
        <div className="map-filters">
          {buy !== 'all' && <Button variant="segment" className="min-h-11" aria-label={label + ' · ' + t(`map.${buy}`) + ' ×'} onClick={() => change({ buy: 'all' })}>
            {t(`map.${buy}`)} ×
          </Button>}
          <Button variant="secondary" className="min-h-11" aria-expanded={more} onClick={() => setMore(!more)}>
            <FilterIcon />{more ? t('reportUi.filters.less') : t('reportUi.filters.more')}
          </Button>
        </div>
      </div>
      {/* 让 WebKit 将标签边缘的触摸交给选择框，避免误点上方按钮。键盘仍直接到选择框。 */}
      {more && <label className="map-filter-options" tabIndex={-1}>
        <span className="map-note">{label}</span>
        <select value={buy} onChange={(e) => change({ buy: e.target.value as Filter['buy'] })}>
          {(['all', 'eco', 'force', 'full'] as const).map(value =>
            <option key={value} value={value}>{t(`map.${value}`)}</option>
          )}
        </select>
      </label>}
      {rows.length === 0 ? (
        <div className="flex flex-col items-center gap-4 border border-border bg-panel px-4 py-20">
          <h2 className="map-title" role="status">{hasSide ? t('map.noBuy') : t('map.noSide')}</h2>
          {restore && (
            <Button variant="secondary" className="min-h-11" onClick={() => setFilters(restore)}>
              {t('map.showAll')}
            </Button>
          )}
        </div>
      ) : report.advanced.unavailable ? (
        <p className="border border-border bg-panel p-5 text-text-2" role="status">{t('map.missing')}</p>
      ) : (
        <>
          {rows.length < 3 && <p className="text-aux text-text-2">{t('map.small', { count: rows.length })}</p>}
          <div className="map-layout">
            {/* 切视图或样本即丢弃局部选择，换语言、查详情则保留。 */}
            <View key={report.focus + side + buy + pace} rows={rows} />
          </div>
        </>
      )}
    </section>
  )
}
