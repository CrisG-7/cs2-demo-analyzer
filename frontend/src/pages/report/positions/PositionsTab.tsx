import { useState } from 'react'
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
  const { t, i18n } = useTranslation()
  const zh = i18n.language === 'zh'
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
    <section className="positions flex min-w-0 flex-col gap-4" data-side={side}>
      <ReportHint name="positions" text={zh ? '切到 T 看进攻路线，切到 CT 看前压。选地图标记或列表可查对应回合。' : 'Choose T for routes or CT for pushes. Select a marker or list row to find rounds.'}
        help={zh ? '按对方经济筛选。站位选局只更新地图，具体路线中的播放键直达回放。' : 'Filter by enemy purchases. Setup rows switch maps. Play a specific route round to watch it.'} />
      <div className="map-row">
        <div className="flex max-w-full flex-wrap items-center gap-2 max-md:w-full md:gap-3">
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
          <span aria-live="polite" className="font-mono text-label text-text-2 max-md:ml-auto">
            {t('map.rounds', { count: rows.length })}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {!more && buy !== 'all' && <Button variant="segment" className="min-h-11" onClick={() => change({buy:'all'})}>
            {label} · {t(`map.${buy}`)} ×
          </Button>}
          <Button variant="secondary" className="min-h-11" aria-expanded={more} onClick={() => setMore(!more)}>
            {more ? (zh ? '收起筛选' : 'Hide filters') : (zh ? '更多筛选' : 'More filters')}
          </Button>
        </div>
      </div>
      {more && <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 max-md:w-full">
          <span className="map-note">{label}</span>
          <div role="group" aria-label={label} className="map-segment max-md:w-full">
            {(['all', 'eco', 'force', 'full'] as const).map((value) => (
              <Button key={value} variant="segment" aria-pressed={buy === value}
                className="grow" onClick={() => change({ buy: value })}>{t(`map.${value}`)}</Button>
            ))}
          </div>
        </div>}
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
          <div className="grid min-w-0 items-start gap-4 lg:grid-cols-[minmax(0,1.52fr)_minmax(360px,1fr)]">
            {/* 切视图或样本即丢弃局部选择，换语言、查详情则保留。 */}
            <View key={report.focus + side + buy + pace} rows={rows} />
          </div>
        </>
      )}
    </section>
  )
}
