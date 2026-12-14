import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Navigate, Outlet, useOutletContext, useParams } from 'react-router'

import { LoadFailed, Loading, NotFound, Page } from '@/components/Page'
import { TopNav } from '@/components/TopNav'
import type { Report, Team } from '@/lib/api'
import { otherTeam } from '@/lib/format'
import * as routes from '@/lib/routes'
import { useApi } from '@/lib/useApi'
import { useTeamName } from '@/lib/useTeamName'
import { cn } from '@/lib/utils'

import { ReportHeader } from './ReportHeader'
import { RoundDialog } from './RoundDialog'
import { Timeline } from './Timeline'

// 两个标签页共用的内容。focus 是研究对象，opponent 是对方。
export type ReportContext = {
  report: Report
  focus: Team
  opponent: Team
  focusName: string
  opponentName: string
  // 打开回合详情。opener 是点的那个按钮，关闭后焦点回到它上面。
  openRound: (round: number, opener: HTMLElement) => void
}

export const useReport = () => useOutletContext<ReportContext>()

export function ReportPage() {
  const { id = '', team: teamInPath } = useParams()
  const team = routes.teamFromPath(teamInPath)
  const { data: report, error, retry } = useApi<Report>(`/api/matches/${id}/analyses/${team ?? '-'}/report`)

  if (team === null || error === 'not_found') return <NotFound />
  if (error === 'not_ready') return <Navigate to={routes.analysisProgress(id, team)} replace />
  if (report === null) return <Page>{error ? <LoadFailed onRetry={retry} /> : <Loading />}</Page>
  return <ReportView key={`${id}-${team}`} report={report} />
}

function ReportView({ report }: { report: Report }) {
  const teamName = useTeamName()
  const [opened, setOpened] = useState<{ round: number; opener: HTMLElement } | null>(null)
  const { focus } = report
  const opponent = otherTeam(focus)
  const context: ReportContext = {
    report,
    focus,
    opponent,
    focusName: teamName(report.teams, focus),
    opponentName: teamName(report.teams, opponent),
    openRound: (round, opener) => setOpened({ round, opener }),
  }

  return (
    <div className="min-h-screen">
      <TopNav />
      <ReportHeader {...context} />
      <main className="page-container flex flex-col gap-5 pt-5 pb-10 md:gap-6 md:pt-6 md:pb-16">
        <Timeline {...context} />
        <Tabs id={report.id} team={focus} />
        <Outlet context={context} />
      </main>
      {opened && <RoundDialog {...context} {...opened} onClose={() => setOpened(null)} />}
    </div>
  )
}

function Tabs({ id, team }: { id: string; team: Team }) {
  const { t } = useTranslation()
  const tabs = [
    { to: routes.report(id, team), label: 'report.overview' },
    { to: routes.economy(id, team), label: 'report.economy' },
  ]
  return (
    <nav
      aria-label={t('report.sections')}
      className="grid grid-cols-2 divide-x divide-border border border-border md:flex md:w-fit md:max-w-full"
    >
      {tabs.map(({ to, label }) => (
        <NavLink
          key={to}
          to={to}
          end
          preventScrollReset
          className={({ isActive }) =>
            cn(
              'flex min-h-11 items-center justify-center border-b-2 px-5 font-mono text-label en:tracking-label',
              isActive
                ? 'border-b-accent bg-raised text-text'
                : 'border-b-transparent text-text-2 hover:bg-raised hover:text-text',
            )
          }
        >
          {t(label)}
        </NavLink>
      ))}
    </nav>
  )
}
