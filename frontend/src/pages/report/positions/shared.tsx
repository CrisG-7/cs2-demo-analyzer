import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import type { Entry, Location } from '@/lib/advanced'
import { useReport } from '../ReportPage'
import { entryLabels } from '../timing'
import { locationKey, percent, routePath } from './model'

export function useLabel() {
  const { report } = useReport()
  const { i18n, t } = useTranslation()
  const language = i18n.language === 'zh' ? 'zh' : 'en'
  return (id: string) => report.advanced.labels[id]?.[language] || t('map.unknownLocation')
}

// 点位优先，未定位时只展示已核实的游戏大区。站位阵型分区不是个人地点。
export function useLocationName() {
  const { report } = useReport()
  const { t, i18n } = useTranslation()
  const label = useLabel()
  const layered = (report.advanced.radar?.floors.length ?? 0) > 1
  return (person: Location) => {
    const { floor, xyz } = person
    const id = locationKey(person, report.advanced.labels, i18n.language === 'zh' ? 'zh' : 'en')
    return [
      id ? label(id) : t(xyz ? 'map.unknownLocation' : 'map.missing'),
      layered && floor && label(floor),
      !xyz && t('map.noPoint'),
    ].filter(Boolean).join(' · ')
  }
}

export function useRouteName() {
  const label = useLabel()
  const { t } = useTranslation()
  return (entry: Entry, level: 'group' | 'variant' | 'full' = 'full') => {
    if (entry.reason === 'no_entry' || entry.reason === 'missing') return t(`map.${entry.reason}`)
    if (!entry.site) return t('map.unknownSite')
    const path = routePath(entry)
    const steps = path && (level === 'group' ? [path.group] : path.steps)
    const name = (steps ? steps.map(label).join(' → ') : t('map.unknownRoute')) + ' → ' + entry.site
    return level === 'variant' && path?.steps.length === 1 && path.steps[0] === path.group
      ? t('map.entryOnly') + ' · ' + name : name
  }
}

export function EntryTime({ entry, stacked = false }: { entry: Entry; stacked?: boolean }) {
  const { t } = useTranslation()
  const { time, marker } = entryLabels(entry, t)
  return (
    <span className={stacked ? 'inline-flex flex-col items-end' : 'inline-flex max-w-full flex-wrap items-baseline gap-x-1.5'}>
      <span className="font-mono whitespace-nowrap">{time}</span>
      {marker && <span className="font-sans text-label font-semibold"> {marker}</span>}
    </span>
  )
}

export function PanelHeading({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="map-row map-heading"><h2 className="map-title">{title}</h2>{children}</div>
}

export function Ratio({ count, total }: { count: number; total: number }) {
  return <span className="map-stat">{total ? `${count} / ${total} · ${percent(count, total)}` : '—'}</span>
}

export function Coverage({ known, total }: { known: number; total: number }) {
  const { t } = useTranslation()
  return known < total ? (
    <p className="map-note map-section" role="status">{t('map.known')} {known} / {total} · {t('map.missing')} {total - known}</p>
  ) : null
}
