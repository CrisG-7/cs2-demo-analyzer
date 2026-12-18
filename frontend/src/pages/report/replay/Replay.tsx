import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { switchLocale } from '@/i18n'
import { eventClock, mapTitle, roundTag } from '@/lib/format'
import { replayData } from '@/lib/routes'
import { useApi } from '@/lib/useApi'

import { useReport } from '../ReportPage'
import { useLabel } from '../positions/shared'
import { Arena, DeathLine } from './Arena'
import { Equipment, type Numbering, TeamPanel, useWords } from './TeamPanel'
import { focusAt, frameAt, highlights, locate, type Highlight, type ReplayData, type Target } from './model'
import { Scrubber } from './Scrubber'
import './replay.css'

type Props = {
  round: number; initial: Target; active: boolean
  onRound: (round: number) => void; onData: (opener: HTMLElement) => void; onBack: () => void
}
type Popup = 'events' | 'help' | null
const speeds = [.5, 1, 2, 4]
const clock = (seconds: number) => (seconds < 0 ? '−' : '') + eventClock(Math.abs(seconds))

function ControlsHelp() {
  const tx = useWords()
  return [
    [tx('播放 / 暂停', 'Play / pause'), tx('空格', 'Space')],
    [tx('后退 / 前进 5 秒', 'Back / forward 5s'), 'A / D'],
    [tx('加速 / 减速', 'Faster / slower'), 'W / S'],
    [tx('上一局 / 下一局', 'Previous / next round'), 'Q / E'],
    [tx('关闭 / 返回', 'Close / back'), 'Esc'],
  ].map(([text, key]) => <div className="ar-key" key={key}>{text}<kbd>{key}</kbd></div>)
}

function LogEntry({ event, numbers, current, jump }: {
  event: Highlight; numbers: Numbering; current: boolean; jump: () => void
}) {
  const tx = useWords()
  const { t } = useTranslation()
  const { openThrows } = useReport()
  const item = event.type === 'throw' ? event.item : null
  const who = event.type === 'blind' ? event.source : item?.player
  const player = who ? numbers[who] : null
  const pathLabel = tx('查看道具轨迹', 'View utility trajectory')
  return <div className="ar-log-row">
    <button type="button" onClick={jump} aria-current={current ? 'time' : undefined}>
      <span className="ar-time">{clock(event.seconds)}</span>
      {player && <b data-side={player.side} title={player.name}>{player.no}</b>}
      {event.type === 'kill' && <>
        {event.death.orderUnknown && <span>{t('round.orderUnknown')}</span>}
        <DeathLine event={event.death} numbers={numbers} />
      </>}
      {event.type === 'blind' && <>
        <Equipment name="flashbang" className="size-4.5"/>
        <span>{tx('闪白 ' + event.people.size + ' 人', event.people.size + ' blinded')}</span>
      </>}
      {item && <><Equipment name={item.weapon ?? 'fire'} className="size-5" />
        {item.weapon ? t(`gear.${item.weapon}`) : null}</>}
    </button>
    {item && <button type="button" className="ar-link" title={pathLabel}
      aria-label={[pathLabel, player?.name, clock(event.seconds)].join(' · ')}
      onClick={e => openThrows(item.player, e.currentTarget, item.id)}>{tx('轨迹', 'Path')} ↗</button>}
  </div>
}

export function Replay({ round, initial, active, onRound, onData, onBack }: Props) {
  const { report, hintSeen, dismissHint, openHeat, reupload } = useReport()
  const { i18n, t } = useTranslation()
  const tx = useWords()
  const label = useLabel()
  const result = useApi<ReplayData | { unavailable: string }>(replayData(report.id, round))
  const data = result.data && 'roster' in result.data && result.data.round === round ? result.data : null
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [names, setNames] = useState(false)
  const [time, setTime] = useState(initial.seconds ?? 0)
  const [selected, select] = useState(initial.player)
  const [floor, setFloor] = useState(initial.floor ?? 'upper')
  const [popup, setPopup] = useState<Popup>(null)
  const [hint, setHint] = useState(!hintSeen('replay'))
  const first = useRef(true)
  const root = useRef<HTMLDivElement>(null)
  const pop = useRef<HTMLDivElement>(null)
  const opener = useRef<HTMLElement>(null)
  const index = report.rounds.findIndex(r => r.round === round)
  const previous = report.rounds[index - 1]?.round
  const next = report.rounds[index + 1]?.round
  const focus = data?.roster.find(p => p.id === selected)
  const done = data && time >= data.end
  const events = useMemo(() => data ? highlights(data) : [], [data])
  const numbers = useMemo<Numbering>(() => Object.fromEntries((data?.roster ?? []).map(p => {
    const index = report.roster.findIndex(r => r.id === p.id)
    return [p.id, { no: String(index + 1).padStart(2, '0'), side: p.side, name: report.roster[index]?.name ?? '—' }]
  })), [data, report.roster])
  const frame = data && frameAt(data, time)

  function acknowledge() {
    dismissHint('replay')
    setHint(false)
  }
  function closePopup() {
    setPopup(null)
    opener.current?.focus({ preventScroll: true })
  }
  function openPopup(which: Popup, source: HTMLElement) {
    if (which === popup) return closePopup()
    opener.current = source
    setPlaying(false)
    setPopup(which)
    if (which === 'events') acknowledge()
  }
  function jump(target: Target) {
    if (!data) return
    const value = Math.max(data.start, Math.min(data.end, target.seconds ?? 0))
    setPlaying(false)
    setPopup(null)
    setTime(value)
    select(target.player)
    setFloor(target.floor ?? focusAt(data, target.player, value))
    root.current?.focus({ preventScroll: true })
  }
  function toggle() {
    if (!data) return
    if (popup) return closePopup()
    acknowledge()
    if (done) setTime(0)
    setPlaying(!!done || !playing)
    root.current?.focus({ preventScroll: true })
  }
  function step(offset: number) {
    if (!data) return
    const value = Math.max(data.start, Math.min(time + offset, data.end))
    setTime(value)
    if (value === data.end) setPlaying(false)
  }
  function change(n?: number) {
    if (n === undefined || n === round) return
    first.current = false
    select(undefined)
    setFloor('upper')
    setPopup(null)
    onRound(n)
  }

  useEffect(() => {
    // 原生弹窗默认聚焦第一个按钮。打开后将空格留给回放，显式 Tab 到控件后则沿用控件语义。
    if (root.current?.contains(document.activeElement)) root.current.focus({ preventScroll: true })
  }, [])
  useLayoutEffect(() => {
    if (!data) return
    if (first.current) {
      const value = Math.max(data.start, Math.min(data.end, initial.seconds ?? 0))
      setTime(value)
      setFloor(initial.floor ?? focusAt(data, initial.player, value, initial.eventFloor))
    } else {
      setTime(data.start)
    }
  }, [data])
  useLayoutEffect(() => {
    if (popup) pop.current?.querySelector('button')?.focus({ preventScroll: true })
  }, [popup])
  useEffect(() => {
    if (!active || result.error || (result.data && !data)) setPlaying(false)
  }, [active, result.error, result.data, data])

  // 连续播放只改变时钟。换局网络等待时间不计入比赛，后台暂停不跳帧。
  useEffect(() => {
    if (!data || !playing || !active) return
    if (done) {
      if (!next) { setPlaying(false); return }
      const timer = window.setTimeout(() => change(next), 1400)
      return () => window.clearTimeout(timer)
    }
    let id: number
    let last = performance.now()
    function tick(now: number) {
      const elapsed = Math.max(0, now - last) / 1000
      last = now
      setTime(v => Math.min(v + speed * elapsed, data!.end))
      id = requestAnimationFrame(tick)
    }
    id = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(id)
  }, [active, data, done, next, playing, speed])

  useEffect(() => {
    if (!active) return
    function keys(e: KeyboardEvent) {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || e.isComposing) return
      const key = e.key.toLowerCase()
      if (key === 'escape') {
        e.preventDefault()
        e.stopPropagation()
        if (popup) closePopup()
        else onBack()
        return
      }
      const element = e.target instanceof Element ? e.target : null
      if (popup || !data || element?.closest('select,input,textarea,[contenteditable=true]') ||
          (key === ' ' && element?.closest('button,a'))) return
      if (key === ' ') toggle()
      else if (key === 'q' || key === 'e') change(key === 'q' ? previous : next)
      else if (key === 'a' || key === 'd') step(key === 'a' ? -5 : 5)
      else if (key === 'w' || key === 's') setSpeed(speeds[speeds.indexOf(speed) + (key === 'w' ? 1 : -1)] ?? speed)
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', keys, true)
    return () => window.removeEventListener('keydown', keys, true)
  })

  const reasons: Record<string, string> = {
    map: tx('地图或标定不可用', 'Radar or calibration unavailable'),
    round: tx('回合资料未记录', 'Round unavailable'),
    clock: tx('回合计时依据未记录', 'Round timing unavailable'),
    position: tx('选手位置未记录', 'Player positions unavailable'),
    blind: tx('受闪记录不完整', 'Incomplete flash effects'),
    throws: tx('道具轨迹或出手时间不完整', 'Some trajectories or throw times are unavailable'),
    status: tx('部分选手状态未记录', 'Some player states unavailable'),
    events: tx('开火、受闪和 C4 事件未记录', 'Shots, flash effects and C4 events unavailable'),
    kills: t('round.partial'), freeze: tx('冻结期未记录', 'Freeze time unavailable'),
  }
  const playTitle = done ? tx('重播', 'Replay') : playing ? tx('暂停', 'Pause') : tx('播放', 'Play')
  const eventTitle = tx('关键事件', 'Events')
  const helpTitle = tx('快捷键帮助', 'Keyboard shortcuts')
  const language = i18n.language === 'zh'
  const reimport = report.id !== 'example' && <button type="button" className="ar-link" onClick={reupload}>
    {tx('重新上传原 demo', 'Re-upload original demo')}
  </button>
  return <div className="ar-root" tabIndex={-1} ref={root}>
    <header className="ar-head">
      <button type="button" className="ar-back" aria-label={tx('返回', 'Back')} onClick={onBack}>←</button>
      <b className="ar-brand"><i aria-hidden="true"/>{mapTitle(report.map)}</b>
      <button type="button" onClick={e => onData(e.currentTarget)}>{tx('回合数据', 'Details')}</button>
      <strong aria-current="page">{tx('2D 回放', '2D REPLAY')}</strong>
      <select aria-label={tx('选择回合', 'Select round')} value={round} onChange={e => change(Number(e.target.value))}>
        {report.rounds.map(r => <option key={r.round} value={r.round}>{roundTag(r.round)}</option>)}
      </select>
      {focus && <button type="button" className="ar-heat" aria-label={numbers[focus.id].name + ' · ' + tx('查看个人热力图', 'View player heatmap')} onClick={e => {
        setPlaying(false)
        openHeat(focus.id, focus.team, e.currentTarget)
      }}>P{numbers[focus.id].no} {tx('热力图', 'Heatmap')} ↗</button>}
      <button type="button" className="ar-events" disabled={!data} onClick={e => openPopup('events', e.currentTarget)}
        aria-expanded={popup === 'events'}>
        <svg aria-hidden="true" width="18" height="16" viewBox="0 0 18 16" stroke="currentColor" strokeWidth="1.4">
          <path d="M1 3h2m3 0h11M1 8h2m3 0h11M1 13h2m3 0h11"/>
        </svg>
        {eventTitle}
      </button>
      <button type="button" onClick={() => switchLocale(language ? 'en' : 'zh')}>{language ? 'EN' : '中文'}</button>
    </header>
    {hint && !playing && !popup && data && <div className="ar-notice">
      <span>{tx('点地图或按空格播放和暂停。点选手跟踪位置，点「关键事件」跳到交火或投掷。',
        'Click the map or press Space to play or pause. Select a player to track them, or open Events for fights and throws.')}</span>
      <button onClick={acknowledge} aria-label={t('round.close')}>×</button>
    </div>}
    {data && frame ? <>
      <div className="ar-stage">
        <div className="ar-screen">
          <Arena data={data} frame={frame} numbers={numbers} time={time} names={names} floor={floor}
            selected={selected} playing={playing} toggle={toggle} seek={e => jump(locate(data, e))} />
          {(report.advanced.radar?.floors.length ?? 0) > 1 &&
            <div className="ar-floors" role="group" aria-label={t('map.floor')}>
              {report.advanced.radar?.floors.map(f => <button key={f.id} aria-pressed={floor === f.id}
                onClick={() => setFloor(f.id)}>{label(f.id)}</button>)}
            </div>}
          <div className="ar-controls">
            <div className="ar-timebar">
              <span className="ar-time">{clock(time)}</span>
              <Scrubber key={round} data={data} time={time} events={events} sides={numbers}
                label={tx('回放进度', 'Replay position')} valueText={clock(time)}
                pause={() => setPlaying(false)} seek={t => { setPlaying(false); setTime(t) }}
                jump={jump} showEvents={source => openPopup('events', source)} />
              <span className="ar-time">{clock(data.end)}</span>
            </div>
            <div className="ar-transport">
              <button type="button" className="ar-start" onClick={toggle} title={playTitle} aria-label={playTitle}>
                <svg aria-hidden="true" width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
                  <path d={playing && !done ? 'M4 3h4v14H4ZM12 3h4v14h-4Z' : 'M5 2l13 8-13 8Z'}/>
                </svg>
              </button>
              <button disabled={!previous} onClick={() => change(previous)} aria-label={tx('上一局', 'Previous round')}>
                <svg aria-hidden="true" width="14" height="16" viewBox="0 0 16 16" fill="currentColor"><path d="M2 2h2v12H2zM5 8l9-6v12z"/></svg>
                <span>{tx('上一局', 'Prev')}</span>
              </button>
              <button onClick={() => step(-5)} aria-label={tx('后退 5 秒', 'Back 5s')}>−5s</button>
              <button onClick={() => step(5)} aria-label={tx('前进 5 秒', 'Forward 5s')}>+5s</button>
              <button disabled={!next} onClick={() => change(next)} aria-label={tx('下一局', 'Next round')}>
                <span>{tx('下一局', 'Next')}</span>
                <svg aria-hidden="true" width="14" height="16" viewBox="0 0 16 16" fill="currentColor"><path d="M12 2h2v12h-2zM11 8L2 2v12z"/></svg>
              </button>
              <select aria-label={tx('倍速', 'Playback speed')} value={speed} onChange={e => setSpeed(Number(e.target.value))}>
                {speeds.map(s => <option value={s} key={s}>{s}×</option>)}
              </select>
              <button aria-pressed={names} onClick={() => setNames(!names)}>{tx('昵称', 'Names')}</button>
              <button aria-label={helpTitle} title={helpTitle} aria-expanded={popup === 'help'}
                onClick={e => openPopup('help', e.currentTarget)}>
                <svg aria-hidden="true" width="19" height="19" viewBox="0 0 20 20" stroke="currentColor" strokeWidth="1.5" fill="none">
                  <circle cx="10" cy="10" r="8.2"/><path d="M7.4 7a2.6 2.6 0 1 1 3.9 2.2q-1.3.6-1.3 2.4M10 13.2v1.7"/>
                </svg>
              </button>
            </div>
          </div>
          {popup && <section className={'ar-pop ar-popup-' + popup} key={popup} ref={pop}>
            <div className="ar-pophead"><b>{popup === 'events' ? roundTag(round) + ' · ' + eventTitle : helpTitle}</b>
              <button onClick={closePopup} aria-label={t('round.close')}>×</button>
            </div>
            {popup === 'events' ? <>
              <button className="ar-key" aria-current={time === 0 ? 'time' : undefined} onClick={() => jump({ seconds: 0 })}><span className="ar-time">00:00.00</span>{tx('冻结结束', 'Freeze ends')}</button>
              {events.map((h, i) => <LogEntry key={i} numbers={numbers} event={h}
                current={Math.abs(h.seconds - time) < 1 / data.rate} jump={() => jump(locate(data, h))} />)}
            </> : <ControlsHelp />}
          </section>}
        </div>
        <TeamPanel data={data} frame={frame} numbers={numbers} time={time} selected={selected}
          onSelect={id => select(id === selected ? undefined : id)} />
      </div>
      {frame.planted && data.c4Estimated && <div className="ar-notice">
        {tx('C4 时长按本场下包完成至实际爆炸的一致间隔推算。', 'C4 timer estimated from consistent plant-to-explosion intervals in this match.')}
      </div>}
      {data.gaps.length > 0 && <div className="ar-notice">
        <span>{data.gaps.map(g => g === 'position' ? tx('部分位置未记录', 'Some positions unavailable') : reasons[g]).join(' · ')}</span>{reimport}
      </div>}
    </> : <div role="status" className="ar-notice">
      <span>{roundTag(round)} · {result.error ? tx('回放读取失败', 'Failed to load replay') :
        result.data && 'unavailable' in result.data ? reasons[result.data.unavailable] : tx('正在加载回放…', 'Loading replay…')}</span>
      {result.error ? <button type="button" onClick={result.retry}>{t('common.retry')}</button> : result.data && reimport}
    </div>}
  </div>
}
