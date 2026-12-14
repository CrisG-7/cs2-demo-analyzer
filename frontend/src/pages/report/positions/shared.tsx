import { useTranslation } from 'react-i18next'

import { Card } from '@/components/ui/card'
import type { Entry } from '@/lib/advanced'
import { useReport } from '../ReportPage'
import { RoundLinks } from '../RoundButton'
import { type MapRound, numbers, percent } from './model'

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
    const route = entry.route ? label(entry.route) : t('map.unknownRoute')
    return short ? route : route + ' → ' + (entry.site ? t(`map.site${entry.site}`) : t('map.unknownSite'))
  }
}

export function Coverage({ known, total }: { known: number; total: number }) {
  const { t } = useTranslation()
  return known < total ? <span className="map-note">{t('map.known')} {known} / {total}</span> : null
}

type Group = { title: string; rows: MapRound[] }
type PaceProps = {
  title: string
  groups: Group[]
  missing: MapRound[]
  total: number
  ct?: boolean
}

export function PacePanel({ title, groups, missing, total, ct }: PaceProps) {
  const { t } = useTranslation()
  const known = total - missing.length
  return (
    <Card className="map-card">
      <div className="map-row">
        <h2 className="map-title">{title}</h2>
        {!ct && <span className="map-note">{t('map.rounds', { count: total })}</span>}
      </div>
      <Coverage known={known} total={total} />
      {known > 0 && groups.map(({ title, rows }, index) => (
        <div key={index} className="flex flex-col gap-1">
          <div className="flex items-center gap-2">
            <span>{title}</span>
            <span className="h-1 flex-1 bg-border">
              <span className="map-bar" style={{
                width: rows.length * 100 / total + '%', opacity: 1 - index * 0.15,
              }} />
            </span>
            <span className="w-10 text-right font-mono text-label text-text-2">{percent(rows.length, total)}</span>
            <strong className="map-count">×{rows.length}</strong>
          </div>
          {!!rows.length && <RoundLinks rounds={numbers(rows)} source={ct ? 'ct' : 'entry'} />}
        </div>
      ))}
      {!!missing.length && (
        <div className="flex flex-col gap-1">
          <span>{t('map.missing')} · {percent(missing.length, total)} ×{missing.length}</span>
          <RoundLinks rounds={numbers(missing)} source={ct ? 'ct' : 'entry'} />
        </div>
      )}
      <p className="border-t border-border pt-3 text-label text-text-3">{ct ? t('map.pushRule') : t('map.paceRule')}</p>
    </Card>
  )
}
