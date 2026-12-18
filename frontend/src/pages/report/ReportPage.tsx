import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, useLocation, useNavigate, useParams } from 'react-router'

import { LoadFailed, Loading, NotFound, Page } from '@/components/Page'
import i18n from '@/i18n'
import mapEn from '@/i18n/map.en.json'
import mapZh from '@/i18n/map.zh.json'
import { request, startAnalysis, type Progress, type Report, type Team } from '@/lib/api'
import { otherTeam } from '@/lib/format'
import * as routes from '@/lib/routes'
import { useApi } from '@/lib/useApi'
import { useTeamName } from '@/lib/useTeamName'

import { EconomyTab } from './EconomyTab'
import { OverviewTab } from './OverviewTab'
import { PlayersTab } from './PlayersTab'
import type { Filter } from './positions/model'
import { PositionsTab } from './positions/PositionsTab'
import { ReportHeader } from './ReportHeader'
import { RoundViewer, type Opened, type Target } from './RoundViewer'
import { ThrowsTab } from './throws/ThrowsTab'
import { Timeline } from './Timeline'
import './report.css'

i18n.addResourceBundle('zh', 'translation', { map: mapZh })
i18n.addResourceBundle('en', 'translation', { map: mapEn })

export type EvidenceSource = 'ct' | 't20' | 'entry' | 'player'
type Tab = routes.ReportTab
type Options = {
  filters?: Filter
  pushZone?: string
  player?: string
  heat?: boolean
  fromReplay?: boolean
  keyRounds?: boolean
  throwId?: string
  throwPlayer?: string
  transfer?: Record<string, unknown>
}
type Layer = Options & { team: Team; tab: Tab }
type Props = { id: string; layer: Layer; parents: Layer[]; visible: boolean; seen: Set<string> }

export type ReportContext = {
  report: Report
  focus: Team
  opponent: Team
  focusName: string
  opponentName: string
  openRound: (round: number, opener: HTMLElement, source?: EvidenceSource) => void
  openReplay: (round: number, opener: HTMLElement, target?: Target, economic?: boolean) => void
  openHeat: (id: string, team: Team, opener: HTMLElement) => void
  openThrows: (player: string, opener: HTMLElement, throwId?: string) => void
  openTab: (tab: Tab, opener: HTMLElement, options?: Options) => void
  locateKeyRounds: boolean
  dialogOpen: boolean
  active: boolean
  tab: Tab
  mapActive: boolean
  filters: Filter
  setFilters: (next: Filter) => void
  pushZone?: string
  playerId: string
  selectPlayer: (id: string) => void
  openPlayer: (id: string, opener?: HTMLElement) => void
  selectHeatPlayer: (id: string, team: Team) => void
  heat: boolean
  setHeat: (value: boolean) => void
  initialThrow?: string
  initialThrowPlayer?: string
  transfer: RefObject<Record<string, unknown>>
  roster: Report['roster']
  helpHost: HTMLElement | null
  hintSeen: (key: string) => boolean
  dismissHint: (key: string) => void
  reupload: () => void
  switchTeam: () => void
}

const CurrentReport = createContext<ReportContext | null>(null)
export const useReport = () => useContext(CurrentReport)!
const views = { overview: OverviewTab, economy: EconomyTab, positions: PositionsTab, players: PlayersTab, throws: ThrowsTab }
const tabs = Object.keys(views) as Tab[]

export function ReportPage() {
  const { id = '', team: teamInPath } = useParams()
  const { pathname, state } = useLocation()
  const [seen] = useState(() => new Set<string>())
  const team = routes.teamFromPath(teamInPath)
  if (!team) return <NotFound />
  const tab = tabs.find((key) => routes.reportTabs[key](id, team) === pathname.replace(/\/$/, '')) ?? 'overview'
  const parents: Layer[] = state?.parents ?? []
  const layer: Layer = { ...state?.options, filters: state?.options?.filters ?? state?.filters, team, tab }
  // 路由只存进入每层的参数。尚未返回的层保持挂载，保留局部控件、面板滚动和播放位置。
  return [...parents, layer].map((item, index) => (
    <div key={id + '/' + index + '/' + item.team} hidden={index < parents.length}>
      <Loaded id={id} layer={item} parents={parents.slice(0, index)} visible={index === parents.length} seen={seen} />
    </div>
  ))
}

function Loaded(props: Props) {
  const { id, layer } = props
  const { data: report, error, retry } = useApi<Report>(routes.reportData(id, layer.team))
  if (error === 'not_found') return <NotFound />
  if (error === 'not_ready') return <Navigate to={routes.analysisProgress(id, layer.team)} replace />
  if (!report) return <Page>{error ? <LoadFailed onRetry={retry} /> : <Loading />}</Page>
  return <ReportView {...props} report={report} />
}

function ReportView({ report, id, layer, parents, visible, seen }: Props & { report: Report }) {
  const { t, i18n } = useTranslation()
  const zh = i18n.language === 'zh'
  const teamName = useTeamName()
  const navigate = useNavigate()
  const { focus } = report
  const { tab } = layer
  const opponent = otherTeam(focus)
  const [opened, setOpened] = useState<Opened | null>(null)
  const [playerId, selectPlayer] = useState(layer.player ?? report.players[0]?.id ?? '')
  const [heat, setHeat] = useState(!!layer.heat)
  const [pushZone, setPushZone] = useState(layer.pushZone)
  const [filters, updateFilters] = useState<Filter>(layer.filters ?? { side: 'CT', buy: 'all', pace: false })
  const [helpHost, setHelpHost] = useState<HTMLDivElement | null>(null)
  const transfer = useRef(layer.transfer ?? {})
  const [visited, setVisited] = useState<Set<Tab>>(() => new Set([tab]))
  const restore = useRef<{ opener: HTMLElement; y: number } | null>(null)
  const pending = useRef<AbortController | null>(null)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<null | (() => void)>(null)
  useEffect(() => {
    setVisited((old) => old.has(tab) ? old : new Set([...old, tab]))
    setBusy(false)
    setFailure(null)
    return () => pending.current?.abort()
  }, [visible, tab])

  useLayoutEffect(() => {
    if (!visible || !restore.current) return
    const { opener, y } = restore.current
    restore.current = null
    const token = requestAnimationFrame(() => {
      window.scrollTo(0, y)
      opener.focus({ preventScroll: true })
    })
    return () => cancelAnimationFrame(token)
  }, [visible])

  function go(to: Tab, opener: HTMLElement, options: Options = {}, team = focus) {
    restore.current = { opener, y: window.scrollY }
    void navigate(routes.reportTabs[to](id, team), {
      state: { parents: [...parents, layer], options: { ...options, fromReplay: !!opened?.replay }, fromMap: tab === 'positions' && to === 'players' },
    })
  }

  // 只在显式选另一队时创建分析。等待期间不卸载来源，后到的旧请求也不能跳转。
  async function withTeam(team: Team, show: () => void) {
    pending.current?.abort()
    const controller = new AbortController()
    pending.current = controller
    const { signal } = controller
    setFailure(null)
    setBusy(true)
    try {
      if (id !== 'example' && team !== focus && !(await startAnalysis(id, team, signal))) {
        while (!signal.aborted) {
          const result = await request<Progress>('/api/matches/' + id + '/analyses/' + team, { signal })
          if (result.status === 'ready') break
          if (result.status === 'failed') throw new Error('analysis')
          await new Promise((resolve) => window.setTimeout(resolve, 500))
        }
      }
      if (!signal.aborted) show()
    } catch {
      if (!signal.aborted) setFailure(() => () => void withTeam(team, show))
    } finally {
      if (!signal.aborted) setBusy(false)
    }
  }

  function switchTo(team: Team, player?: string) {
    if (team === focus) {
      pending.current?.abort()
      setBusy(false)
      setFailure(null)
      if (player) selectPlayer(player)
      return
    }
    const options = { heat, filters, player, transfer: { ...transfer.current, heatPlayer: player } }
    void withTeam(team, () => void navigate(routes.reportTabs[tab](id, team), {
      replace: true, state: { parents, options }, preventScrollReset: true,
    }))
  }

  const context: ReportContext = {
    setFilters(next) {
      if (filters.side !== next.side || filters.pace !== next.pace || filters.buy !== next.buy) setPushZone(undefined)
      updateFilters(next)
    },
    report, focus, opponent, tab, filters, playerId, selectPlayer, heat, setHeat, transfer,
    focusName: teamName(report.teams, focus), opponentName: teamName(report.teams, opponent),
    roster: report.roster, pushZone,
    openRound: (round, opener, source) => setOpened({
      round, opener, source: source ?? (tab === 'economy' ? undefined : 'player'),
    }),
    openReplay: (round, opener, target = {}, economic = false) => setOpened({
      round, opener, source: economic ? undefined : 'player', replay: target,
    }),
    openPlayer: (player, opener) => go('players', opener ?? document.activeElement as HTMLElement, { player }),
    openTab: go,
    openHeat: (player, team, opener) => void withTeam(team, () => go('players', opener, { heat: true, player }, team)),
    openThrows: (player, opener, throwId) => go('throws', opener, { throwId, throwPlayer: throwId ? undefined : player }),
    selectHeatPlayer: (player, team) => switchTo(team, player),
    initialThrow: layer.throwId, initialThrowPlayer: layer.throwPlayer,
    switchTeam: () => switchTo(opponent),
    helpHost,
    hintSeen: (key) => seen.has(key),
    dismissHint: (key) => { seen.add(key) },
    reupload: () => void navigate(routes.UPLOAD),
    active: visible && !opened,
    locateKeyRounds: !!layer.keyRounds && layer.tab === 'economy',
    dialogOpen: !!opened,
    mapActive: visible && tab === 'positions',
  }

  const notice = busy ? <Loading /> : failure ? <LoadFailed onRetry={failure} /> : null
  const navigation = useRef<HTMLElement>(null)
  useLayoutEffect(() => {
    if (!visible) return
    const bar = navigation.current
    const link = bar?.querySelector<HTMLElement>('[aria-current=page]')
    if (!bar || !link) return
    // 帮助按钮挂载、字体加载和屏幕转向都会改变可见宽度。仅水平移动标签栏。
    function reveal(container: HTMLElement, selected: HTMLElement) {
      const bounds = container.getBoundingClientRect()
      const item = selected.getBoundingClientRect()
      if (item.right > bounds.right) container.scrollLeft += Math.ceil(item.right - bounds.right)
      if (item.left < bounds.left) container.scrollLeft -= Math.ceil(bounds.left - item.left)
    }
    reveal(bar, link)
    const observer = new ResizeObserver(() => reveal(bar, link))
    observer.observe(bar)
    observer.observe(link)
    return () => observer.disconnect()
  }, [tab, zh, visible])
  const back = () => void navigate(-1)
  useEffect(() => {
    if (!visible || opened || !parents.length) return
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape' && !event.defaultPrevented && !(event.target instanceof HTMLSelectElement)) back()
    }
    window.addEventListener('keydown', escape)
    return () => window.removeEventListener('keydown', escape)
  })

  return (
    <CurrentReport value={context}>
      <div className="report-theme min-h-screen bg-bg">
        <main className="match-report">
          <ReportHeader context={context} back={parents.length ? back : undefined}
            source={layer.fromReplay ? 'replay' : parents.at(-1)?.tab} />
          {!opened && notice}
          <Timeline {...context} />
          <div className="report-nav">
            <nav ref={navigation} className="analysis-tabs grow" aria-label={t('report.sections')}>
              {tabs.map((key) => <Link key={key} to={routes.reportTabs[key](id, focus)} preventScrollReset
                replace={parents.length > 0} state={{ parents, options: layer }} aria-current={tab === key ? 'page' : undefined}>
                {key === 'throws' ? (zh ? '道具' : 'Utility') :
                  key === 'positions' && !zh ? 'Positions & routes' : t(`report.${key}`)}
              </Link>)}
            </nav>
            <div ref={setHelpHost} />
          </div>
          {tabs.map((key) => {
            if (tab !== key && !visited.has(key)) return null
            const View = views[key]
            return <div key={key} className={tab === key ? 'contents' : 'hidden'}>
              <CurrentReport value={{ ...context, active: context.active && key === tab }}>
                <View />
              </CurrentReport>
            </div>
          })}
        </main>
        {opened && <RoundViewer {...context} opened={opened} visible={visible} notice={notice}
          close={() => { pending.current?.abort(); setBusy(false); setFailure(null); setOpened(null) }} />}
      </div>
    </CurrentReport>
  )
}
