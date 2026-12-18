import { useTranslation } from 'react-i18next'
import { roundTag } from '@/lib/format'
import { useReport } from './ReportPage'

export function ReplayButton({ round, economic }: { round: number; economic?: boolean }) {
  const { i18n } = useTranslation()
  const { openReplay } = useReport()
  const label = roundTag(round) + (i18n.language === 'zh' ? ' · 2D 回放' : ' · 2D replay')
  return <button className="report-play border-t border-border" type="button" aria-label={label} title={label}
    onClick={(e) => openReplay(round, e.currentTarget, {}, economic)}>
    <svg aria-hidden="true" viewBox="0 0 16 16" className="size-4 fill-current"><path d="M3 1 15 8 3 15Z" /></svg>
  </button>
}
