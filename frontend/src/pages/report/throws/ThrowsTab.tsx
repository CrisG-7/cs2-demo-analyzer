import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { LoadFailed, Loading } from '@/components/Page'
import { Button } from '@/components/ui/button'
import { GameIcon } from '@/components/ui/game-icon'
import { throwsData } from '@/lib/routes'
import { useApi } from '@/lib/useApi'
import { useTeamName } from '@/lib/useTeamName'
import { MapPanel, useMap } from '../positions/MapPanel'
import { usePlaceName } from '../positions/shared'
import { useReport } from '../ReportPage'
import { FilterIcon } from '../FilterIcon'
import { ReportHint } from '../ReportHint'
import { defaults, grid, inCircle, matches, phase, roundLabel, time, useLabels, type Filters, type Mode } from './model'
import { Distribution } from './ThrowMap'
import { Selected } from './ThrowDetail'
import type { Origin, Throw, ThrowIndex } from './types'
import './throws.css'

const kinds = ['', 'smoke', 'flash', 'fire', 'he'] as const
const icons = { smoke: 'smokegrenade', flash: 'flashbang', fire: 'molotov', he: 'hegrenade' }
const modes = ['end', 'start'] as const
type Carry = Pick<Filters, 'side' | 'phase' | 'kind'> & { mode: Mode }

export function ThrowsTab() {
  const { report } = useReport()
  const { data, error, retry } = useApi<ThrowIndex>(throwsData(report.id))
  if (!data) return error ? <LoadFailed onRetry={retry}/> : <Loading/>
  return <Explorer data={data}/>
}

function Explorer({ data }: { data: ThrowIndex }) {
  const { initialThrow, initialThrowPlayer, transfer, report, active, roster, reupload } = useReport()
  const { i18n } = useTranslation()
  const teamName = useTeamName()
  const format = usePlaceName()
  const labels = useLabels(i18n.language === 'en')
  const { tx } = labels
  const carried = initialThrow || initialThrowPlayer ? undefined : transfer.current.throws as Carry | undefined
  const [filters, setFilters] = useState<Filters>(() => ({
    ...defaults, side: carried?.side ?? '', phase: carried?.phase ?? 0,
    kind: carried?.kind ?? '', player: initialThrowPlayer ?? '',
  }))
  const [mode, setMode] = useState<Mode>(carried?.mode ?? 'end')
  const [more, setMore] = useState(false)
  const [pin, setPin] = useState<Origin | null>(null)
  const [hover, setHover] = useState<Throw>()
  const [selected, select] = useState<string | undefined>(initialThrow)
  const map = useMap()
  const list = useRef<HTMLDivElement>(null)
  const area = useRef<HTMLDivElement>(null)
  const fromList = useRef<{ id: string; top: number; floor?: string; page: number } | null>(null)
  const { player, side, round, kind } = filters
  const candidates = data.throws.filter(row => matches(filters, row))
  const byTime = candidates.filter(row => !filters.phase || filters.phase === phase(row.seconds))
  const all = byTime.filter(row => !kind || kind === row.kind)
  const rows = inCircle(all, mode, pin)
  const index = rows.findIndex(item => item.id === selected)
  const current = rows[index]
  const totalRounds = new Set(rows.map(item => item.round)).size
  const uncertain = data.missing.filter(row => matches(filters, row))
  const missingTime = candidates.filter(row => (!kind || row.kind === kind) && row.seconds == null)
  const late = rows.filter(item => item.late).length
  const lastOnly = rows.filter(item => !item.confirmed && item.end).length
  const missingPosition = rows.filter(item => !item[mode]).length
  const missing = uncertain.some(row => !kind || row.kind === kind)
  const partial = missing || missingTime.length > 0 || missingPosition > 0 || all.some(item => item.minimum)
  const names = new Map(roster.map(p => [p.id, p.name]))
  function minimum(item: Throw) {
    const n = candidates.filter(r => r.player === item.player && r.round === item.round && r.kind === item.kind).length
    return tx('至少 ' + n + ' 次', 'At least ' + n)
  }
  const places = all.map(item => ({ area: item.area, place: item.place, floor: item.start?.floor }))
  const source = (item: Throw) => report.advanced.labels[item.place || ''] || report.advanced.labels[item.area || ''] ?
    format({ area: item.area, place: item.place, floor: item.start?.floor }, places) : grid(item.start)
  const reset = tx('重置筛选', 'Reset filters')
  const range = tx('投掷时刻', 'Throw time')
  const canReset = !!(side || kind || round || filters.phase || player || pin)
  const total = (n: number) => tx(n + ' 颗', n + (n === 1 ? ' throw' : ' throws'))

  useEffect(() => {
    if (active) transfer.current.throws = { side, kind, phase: filters.phase, mode } satisfies Carry
  }, [active, transfer, side, kind, filters.phase, mode])

  const resetList = () => {
    if (list.current) list.current.scrollTop = 0
    setHover(undefined)
    map.setHidden(false)
  }
  const change = (fields: Partial<Filters>) => {
    setFilters({ ...filters, ...fields })
    fromList.current = null
    select(undefined)
    setPin(null)
    resetList()
  }
  const circle = (next: Origin | null) => {
    setPin(next)
    resetList()
  }
  const open = (item: Throw) => {
    if (!current) fromList.current = { id: item.id, top: list.current?.scrollTop ?? 0, floor: map.floor, page: window.scrollY }
    setHover(undefined)
    select(item.id)
  }
  const close = () => {
    if (fromList.current?.floor) map.setFloor(fromList.current.floor)
    select(undefined)
  }
  useLayoutEffect(() => {
    if (current) {
      map.setHidden(false)
      const point = current.start || current.end
      if (point) map.setFloor(point.floor)
      area.current?.focus({ preventScroll: true })
      if (window.matchMedia('(max-width: 735px)').matches) area.current?.scrollIntoView({ block: 'start' })
    } else if (fromList.current && list.current) {
      const saved = fromList.current
      list.current.scrollTop = saved.top
      const button = Array.from(list.current.querySelectorAll('button')).find(b => b.value === saved.id)
      button?.focus({ preventScroll: true })
      window.scrollTo(0, saved.page)
      fromList.current = null
    }
  }, [current, map.setFloor, map.setHidden])

  return <section className="throws positions">
    <ReportHint name="throws" text={tx('点地图筛附近记录，再点记录查看轨迹。', 'Pick a map area to filter throws. Select a throw to see its path.')}
      help={tx('落点分布显示生效位置或末帧。投掷点分布显示出手位置或首帧。2D 回放从实际出手时刻开始。',
        'Landings show effect positions or last observations. Origins show releases or first observations. 2D replay begins at release.')}/>
    <div className="throws-filters">
      <select value={player} aria-label={tx('选手', 'Player')} onChange={e => change({ player: e.target.value })}>
        <option value="">{tx('全部选手', 'All players')}</option>
        {(['A', 'B'] as const).map(team =>
          <optgroup key={team} label={teamName(report.teams, team)}>
            {roster.filter(p => p.team === team).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </optgroup>
        )}
      </select>
      <div className="map-segment" role="group" aria-label={tx('阵营', 'Side')}>
        {(['', 'CT', 'T'] as const).map(value => <Button key={value} variant="segment" aria-pressed={value === side}
          onClick={() => change({ side: value })}>{value || labels.kinds['']}</Button>)}
      </div>
      <Button variant="secondary" className="throws-refine" aria-expanded={more} onClick={() => setMore(!more)}>
        <FilterIcon/>
        {more ? tx('收起筛选', 'Hide filters') : tx('更多筛选', 'More filters')}
      </Button>
      {canReset && <button className="throws-back" onClick={() => change(defaults)}>↺ {reset}</button>}
    </div>
    {more ? <div className="throws-options">
      <label>{tx('回合', 'Round')}
        <select value={round} onChange={e => change({ round: Number(e.target.value) })}>
          <option value={0}>{tx('全部回合', 'All rounds')}</option>
          {report.rounds.map(r => <option value={r.round} key={r.round}>{roundLabel(r.round)}</option>)}
        </select>
      </label>
      <label>{range}
        <select value={filters.phase} onChange={e => change({ phase: Number(e.target.value) })}>
          {labels.phases.map((name, i) => <option key={i} value={i}>{name}</option>)}
        </select>
      </label>
    </div> : !!(round || filters.phase) && <div className="throws-chips">
      {!!round && <Button variant="secondary" onClick={() => change({ round: 0 })}>{roundLabel(round)} ×</Button>}
      {!!filters.phase && <Button variant="secondary" onClick={() => change({ phase: 0 })}>{labels.phases[filters.phase]} ×</Button>}
    </div>}
    <div className="throws-kinds">
      {kinds.map(k => {
        const set = byTime.filter(item => !k || item.kind === k)
        const lower = uncertain.some(item => !k || item.kind === k) || set.some(item => item.minimum)
        return <button key={k} data-kind={k} aria-pressed={k === kind} onClick={() => change({ kind: k })}>
          {k && <><i/><GameIcon asset={icons[k]} label=""/></>}
          <span>{labels.kinds[k]}</span>
          <strong>{lower ? set.length ? '≥' + set.length : '—' : set.length}</strong>
        </button>
      })}
    </div>
    {partial && <div className="throws-caveat" role="status">
      {missing && <span>{tx('部分主动投掷未记录。', 'Some releases are unrecorded.')}</span>}
      {all.some(item => item.minimum) && <span>{tx('仅列可确认的投掷，数量为下限。', 'Only confirmed throws are listed. Counts are minimums.')}</span>}
      {!!missingTime.length && <span>{total(missingTime.length)} {tx('缺出手时刻，仅列在全部时段。', 'without release time. Listed under Any time only.')}</span>}
      {!!missingPosition && <span>{total(missingPosition)} {tx('无可用位置。', 'without mappable positions.')}</span>}
      {report.id !== 'example' && <button onClick={reupload} className="underline">{tx('重新上传原 demo', 'Re-upload original demo')}</button>}
    </div>}
    <div tabIndex={-1} ref={area} className="scroll-mt-3">
      {current ? <Selected key={current.id} map={map} labels={labels} index={index} items={rows}
        modeLabel={labels.modes[mode]} name={names.get(current.player) ?? '—'} source={source}
        onChange={open} onReturn={close}/> : (
        <div className="throws-grid">
          <MapPanel map={{ ...map, setFloor: next => { map.setFloor(next); circle(null) } }}
            heading={<>
              <div className="throws-modes">
                {modes.map(key => <button key={key} aria-pressed={mode === key}
                  onClick={() => { setMode(key); circle(null) }}>{labels.modes[key]}</button>)}
              </div>
              <span className="font-mono">{all.length}{tx(' 次投掷', ' THROWS')}</span>
            </>}
            legend={<span className="throws-legend">
              <span>{mode === 'end' ? tx('点选落点，查看附近记录', 'Select a landing to filter') :
                tx('点选投掷位置，查看附近记录', 'Select an origin to filter')}</span>
              <span>{mode === 'end' && all.some(item => item.end && !item.confirmed) ?
                tx('空心点为末帧', 'Hollow · last frame') : tx('网格 A–P / 1–16', 'Grid A–P / 1–16')}</span>
            </span>}>
            <Distribution labels={labels} floor={map.floor ?? ''} items={all} pin={pin}
              mode={mode} onPin={circle} onOpen={open} hover={hover}/>
          </MapPanel>
          <section className="throws-side">
            <div className="throws-bar">
              {pin && <button className="throws-back" onClick={() => circle(null)}>← {tx('全图', 'Full map')}</button>}
              <strong>{pin ? grid(pin) + tx(' 附近', ' area') : tx('投掷记录', 'Throws')}</strong>
              <span className="font-mono">{rows.length}{tx(' 条', rows.length === 1 ? ' throw' : ' throws')}</span>
            </div>
            <div className="throws-scroll">
              <div className="throws-list" ref={list}>
                {!rows.length && <div className="flex h-full flex-col items-center justify-center gap-4 p-4 text-text-2">
                  {partial ? tx('无可核实的投掷记录', 'No verifiable throws') :
                    tx('当前条件下没有投掷记录', 'No throws for these filters')}
                  {canReset && <Button variant="secondary" onClick={() => change(defaults)}>{reset}</Button>}
                </div>}
                {rows.map(item => <button className="throws-row" data-kind={item.kind} key={item.id} value={item.id}
                  onMouseEnter={() => setHover(item)} onMouseLeave={() => setHover(undefined)}
                  onFocus={() => setHover(item)} onBlur={() => setHover(undefined)} onClick={() => open(item)}>
                  <span className="throws-icon">
                    {item.weapon && <GameIcon asset={item.weapon} label={labels.weapon(item)}/>}
                  </span>
                  <span className="min-w-0 flex-1">
                    <strong>{source(item)} → {grid(item.end)}</strong>
                    {item.end && !item.confirmed && ' · ' + tx('末帧', 'Last frame')}
                    {item.late && ' · ' + tx('局后', 'Post-round')}
                    <small>{labels.weapon(item)} · <b className={item.side === 'CT' ? 'text-side-ct' : 'text-side-t'}>{item.side}</b>
                      {' · '}{names.get(item.player) ?? '—'}{item.first && ' · ' + tx('首帧', 'First frame')}
                      {item.minimum && ' · ' + minimum(item)}</small>
                  </span>
                  <span className="text-right font-mono whitespace-nowrap">
                    <strong>{roundLabel(item.round)}</strong><small>{item.seconds == null ? tx('未记录', 'Unknown') : time(item.seconds)}</small>
                  </span>
                  <span aria-hidden="true">›</span>
                </button>)}
              </div>
            </div>
            <div className="throws-foot">
              <span>{[
                lastOnly && lastOnly + tx(' 颗仅有末帧', ' last frame only'),
                late && late + tx(' 颗局后生效', ' after round end'),
              ].filter(Boolean).join(' · ') || tx('按投掷时间排序', 'In match order')}</span>
              <span>{totalRounds} {tx('局', totalRounds === 1 ? 'round' : 'rounds')}</span>
            </div>
          </section>
        </div>
      )}
    </div>
  </section>
}
