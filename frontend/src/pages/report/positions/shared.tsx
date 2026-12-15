import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import type { Entry } from '@/lib/advanced'
import { useReport } from '../ReportPage'
import { percent } from './model'

export function useLabel() {
  const { report } = useReport()
  const { i18n } = useTranslation()
  return (id: string) => report.advanced.labels[id]?.[i18n.language === 'zh' ? 'zh' : 'en'] ?? id
}

export function useRouteName() {
  const label = useLabel()
  const { t } = useTranslation()
  return (entry: Entry, short = false) => {
    if (entry.reason === 'no_entry' || entry.reason === 'missing') return t(`map.${entry.reason}`)
    if (!entry.site) return t('map.unknownSite')
    const route = entry.route ? label(entry.route) : t('map.unknownRoute')
    return short ? route : route + ' → ' + t(`map.site${entry.site}`)
  }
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
