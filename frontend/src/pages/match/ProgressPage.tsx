import { useTranslation } from 'react-i18next'
import { Link, Navigate, useLocation, useParams } from 'react-router'

import { LoadFailed, Loading, NotFound, Page, PageTitle } from '@/components/Page'
import { SectionLabel } from '@/components/SectionLabel'
import { StatusIcon } from '@/components/StatusIcon'
import { buttonVariants } from '@/components/ui/button'
import type { FailureCode, MatchDetail, Progress, Step } from '@/lib/api'
import { mapTitle } from '@/lib/format'
import * as routes from '@/lib/routes'
import { useApi } from '@/lib/useApi'
import { useTeamName } from '@/lib/useTeamName'
import { cn } from '@/lib/utils'

const STATE = {
  done: { icon: 'done', color: 'text-success' },
  running: { icon: 'running', color: 'text-accent' },
  waiting: { icon: 'waiting', color: 'text-text-3' },
  failed: { icon: 'failed', color: 'text-danger' },
} as const

const pollWhileRunning = (match: Progress | MatchDetail) =>
  match.status === 'running' || match.status === 'reading' ? 2000 : null

// 分析进度。还没选队伍名单就没读出来的比赛也用这一页，地址里没有队伍。
export function ProgressPage() {
  const { id = '', team: teamInPath } = useParams()
  const team = routes.teamFromPath(teamInPath)
  const path = team ? `/api/matches/${id}/analyses/${team}` : `/api/matches/${id}`
  const { data: match, error, retry } = useApi<Progress | MatchDetail>(path, pollWhileRunning)

  if (error === 'not_found' || (teamInPath !== undefined && team === null)) return <NotFound />
  // 名单已经读出来，还没选队伍
  if (match && !('focus' in match) && match.status === 'ready') return <Navigate to={routes.chooseTeam(id)} replace />
  return (
    <Page className="max-w-180 md:pt-12">
      {error ? <LoadFailed onRetry={retry} /> : match === null ? <Loading /> : <ProgressView match={match} />}
    </Page>
  )
}

function ProgressView({ match }: { match: Progress | MatchDetail }) {
  const { t } = useTranslation()
  const teamName = useTeamName()
  const { state } = useLocation()
  const tab: routes.ReportTab = Object.hasOwn(routes.reportTabs, state?.tab) ? state.tab : 'overview'
  const focus = 'focus' in match ? match.focus : null
  const status = match.status === 'reading' ? 'running' : match.status
  const teams = match.teams.A && t('common.vs', { a: teamName(match.teams, 'A'), b: teamName(match.teams, 'B') })

  return (
    <>
      <div className="flex flex-col gap-1.5">
        <SectionLabel className="wrap-anywhere normal-case!">
          {`[ ${match.map && teams ? `${mapTitle(match.map)} · ${teams}` : match.filename} ]`}
        </SectionLabel>
        <div role="status">
          <PageTitle>{t(`progress.${status}`)}</PageTitle>
        </div>
        {focus && <p className="text-text-2">{t('common.scouting', { name: teamName(match.teams, focus) })}</p>}
      </div>
      <ol aria-label={t('progress.steps')} className="border border-border bg-panel">
        {match.steps.map((step, index) => (
          <StepRow key={step.key} step={step} number={index + 1} failure={match.failure} />
        ))}
      </ol>
      {status === 'running' && <p className="text-text-2">{t('progress.leave')}</p>}
      {status === 'ready' && focus && (
        <div>
          <Link to={routes.reportTabs[tab](match.id, focus)} state={state} className={buttonVariants({ variant: 'primary' })}>
            {t('progress.view')}
          </Link>
        </div>
      )}
      {status === 'failed' && (
        <div>
          <Link to={routes.UPLOAD} className={buttonVariants({ variant: 'primary' })}>
            {t('progress.again')}
          </Link>
        </div>
      )}
    </>
  )
}

function StepRow({ step, number, failure }: { step: Step; number: number; failure: FailureCode | null }) {
  const { t } = useTranslation()
  const { icon, color } = STATE[step.status]
  return (
    <li className="flex items-start gap-3.5 border-b border-border px-4 py-4 last:border-b-0 md:px-5">
      <span className="shrink-0 pt-px font-mono text-label text-text-3">{`[ 0${number} ]`}</span>
      <span className="flex min-w-0 flex-auto flex-col gap-0.5">
        <span className={step.status === 'waiting' ? 'text-text-2' : undefined}>{t(`progress.step.${step.key}`)}</span>
        {step.elapsed_seconds !== null && (
          <span className="text-aux text-text-2">{t('progress.elapsed', { count: step.elapsed_seconds })}</span>
        )}
        {step.status === 'failed' && failure && (
          <span role="alert" className="text-aux text-danger">
            {t(`error.${failure}`)}
          </span>
        )}
      </span>
      <span className={cn('inline-flex shrink-0 items-center gap-1.5 font-mono text-label en:tracking-label', color)}>
        <StatusIcon name={icon} />
        {t(`progress.state.${step.status}`)}
      </span>
    </li>
  )
}
