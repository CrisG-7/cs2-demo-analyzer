import { createContext, useContext, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Navigate, Outlet, useLocation, useNavigate, useParams } from 'react-router'

import { LoadFailed, Loading, NotFound, Page } from '@/components/Page'
import { TopNav } from '@/components/TopNav'
import i18n from '@/i18n'
import mapEn from '@/i18n/map.en.json'
import mapZh from '@/i18n/map.zh.json'
import type { Report, Team } from '@/lib/api'
import { otherTeam } from '@/lib/format'
import * as routes from '@/lib/routes'
import { useApi } from '@/lib/useApi'
import { useTeamName } from '@/lib/useTeamName'
import { cn } from '@/lib/utils'

import type { Filter } from './positions/model'
import { PositionsTab } from './positions/PositionsTab'
import { ReportHeader } from './ReportHeader'
import { RoundDialog } from './RoundDialog'
import { Timeline } from './Timeline'

// 随报告加载地图双语文案，避免首页和上传页提前下载。
i18n.addResourceBundle('zh', 'translation', { map: mapZh })
i18n.addResourceBundle('en', 'translation', { map: mapEn })

export type EvidenceSource = 'ct' | 't20' | 'entry' | 'player'
type Opened = { round: number; opener: HTMLElement; source?: EvidenceSource }

// 换队仅携带筛选。选手、地图中的具体选择与弹窗都属于当前比赛的当前队伍。
export type ReportContext = {
  report: Report
  focus: Team
  opponent: Team
  focusName: string
  opponentName: string
  // 打开回合详情。opener 是点的那个按钮，关闭后焦点回到它上面。
  openRound: (round: number, opener: HTMLElement, source?: EvidenceSource) => void
  dialogOpen: boolean
  tab: routes.ReportTab
  mapActive: boolean
  filters: Filter
  setFilters: (next: Filter) => void
  playerId: string
  selectPlayer: (id: string) => void
  openPlayer: (id: string) => void
}

const CurrentReport = createContext<ReportContext | null>(null)
export const useReport = () => useContext(CurrentReport)!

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
  const { pathname, state } = useLocation()
  const navigate = useNavigate()
  const [opened, setOpened] = useState<Opened | null>(null)
  const [playerId, selectPlayer] = useState(report.players[0]?.id ?? '')
  const [filters, setFilters] = useState<Filter>(state?.filters ?? { side: 'CT', buy: 'all', pace: false })
  const tab = (Object.keys(routes.reportTabs) as routes.ReportTab[]).find(
    (key) => routes.reportTabs[key](report.id, report.focus) === pathname.replace(/\/$/, ''),
  ) ?? 'overview'
  const { focus } = report
  const opponent = otherTeam(focus)
  const context: ReportContext = {
    report,
    focus,
    opponent,
    focusName: teamName(report.teams, focus),
    opponentName: teamName(report.teams, opponent),
    openRound: (round, opener, source) => {
      if (!source && (tab === 'players' || tab === 'positions')) source = 'player'
      setOpened({ round, opener, source })
    },
    dialogOpen: opened !== null,
    tab,
    mapActive: tab === 'positions',
    filters,
    setFilters,
    playerId,
    selectPlayer,
    openPlayer: (id) => {
      selectPlayer(id)
      void navigate(routes.players(report.id, focus), { state: { fromMap: true }, preventScrollReset: true })
    },
  }

  return (
    <CurrentReport value={context}>
      <div className="report-theme min-h-screen bg-bg">
        <TopNav />
        <ReportHeader {...context} />
        <main className="page-container flex flex-col gap-5 pt-5 pb-10 md:gap-6 md:pt-6 md:pb-16">
          <Timeline {...context} />
          <Tabs id={report.id} team={focus} />
          <ReportContent />
        </main>
        {opened && <RoundDialog {...context} {...opened} onClose={() => setOpened(null)} />}
      </div>
    </CurrentReport>
  )
}

// 地图首次打开后保留具体选择，切走时由 mapActive 通知演示停止。
function ReportContent() {
  const context = useReport()
  const [visited, setVisited] = useState(context.mapActive)
  useEffect(() => {
    if (context.mapActive) setVisited(true)
  }, [context.mapActive])
  return (
    <>
      {(visited || context.mapActive) && (
        <div className={context.mapActive ? 'contents' : 'hidden'}>
          <PositionsTab />
        </div>
      )}
      <Outlet />
    </>
  )
}

function Tabs({ id, team }: { id: string; team: Team }) {
  const { t } = useTranslation()
  const tabs = [
    { to: routes.report(id, team), label: 'report.overview' },
    { to: routes.economy(id, team), label: 'report.economy' },
    { to: routes.positions(id, team), label: 'report.positions' },
    { to: routes.players(id, team), label: 'report.players' },
  ]
  return (
    <nav
      aria-label={t('report.sections')}
      className="grid grid-cols-[1fr_1fr_auto_1fr] divide-x divide-border border border-border md:flex md:w-fit md:max-w-full"
    >
      {tabs.map(({ to, label }) => (
        <NavLink
          key={to}
          to={to}
          end
          preventScrollReset
          className={({ isActive }) =>
            cn(
              'flex min-h-11 items-center justify-center border-b-2 px-1 font-mono text-label md:px-5 en:uppercase md:en:tracking-label',
              isActive
                ? 'border-b-brand bg-raised text-text'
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
