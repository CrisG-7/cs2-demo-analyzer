import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { switchLocale } from '@/i18n'
import { mapTitle } from '@/lib/format'
import { UPLOAD, type ReportTab } from '@/lib/routes'
import type { ReportContext } from './ReportPage'

type HeaderProps = {
  context: ReportContext
  back?: () => void
  source?: ReportTab | 'replay'
}

export function ReportHeader({ context, back, source }: HeaderProps) {
  const { report, focus, opponent, focusName, opponentName, switchTeam } = context
  const { t, i18n } = useTranslation()
  const zh = i18n.language === 'zh'
  const example = report.id === 'example'
  const origins = {
    replay: zh ? '返回回放' : 'Back to replay',
    overview: zh ? '返回概览' : 'Back to overview',
    positions: zh ? '返回站位' : 'Back to setup',
    players: zh ? '返回选手' : 'Back to player',
    economy: zh ? '返回经济' : 'Back to economy',
    throws: zh ? '返回道具' : 'Back to utility',
  }
  return (
    <header className="match-heading">
      <div className="match-brand">
        {back && source && <button type="button" className="match-back" onClick={back}>← {origins[source]}</button>}
        <Link to={example ? '/' : UPLOAD} title={t('app.name')}>
          <span aria-hidden="true"><i/><i/><i/></span>
          <h1>{mapTitle(report.map)}</h1>
          <span className="sr-only">{t('app.name')}</span>
        </Link>
        {example && <span className="match-example">{zh ? '整场示例' : 'EXAMPLE'}</span>}
      </div>
      <div className="match-score">
        <small>{zh ? '研究' : 'Focus'}</small>
        <strong>{focusName}</strong>
        <b>{report.teams[focus].score} : {report.teams[opponent].score}</b>
        <span>{opponentName}</span>
      </div>
      <div className="match-actions">
        <button type="button" className="match-switch" aria-label={t('report.switch', { name: opponentName })} onClick={switchTeam}>
          <svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16" stroke="currentColor" fill="none">
            <path d="M1 5h13l-3.5-3.5M15 11H2l3.5 3.5" />
          </svg>
          {zh ? '换队' : 'Switch'}
        </button>
        <button type="button" className="match-language" aria-label={t(zh ? 'language.enName' : 'language.zhName')}
          onClick={() => switchLocale(zh ? 'en' : 'zh')}>{zh ? 'EN' : '中文'}</button>
      </div>
    </header>
  )
}
