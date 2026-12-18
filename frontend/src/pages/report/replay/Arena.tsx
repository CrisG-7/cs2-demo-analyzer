import { useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import { useTranslation } from 'react-i18next'

import { GameIcon } from '@/components/ui/game-icon'
import { eventClock, mapTitle } from '@/lib/format'
import { useTeamName } from '@/lib/useTeamName'

import { useReport } from '../ReportPage'
import type { ThrowDetail } from '../throws/types'
import { labelPositions } from './labels'
import { effectAt } from './effects'
import type { Death, Frame, Highlight, ReplayData } from './model'
import { Equipment, type Numbering, useWords } from './TeamPanel'

const flagIcons: Record<string, string> = {
  headshot: 'icon_headshot', thrusmoke: 'smoke_kill', airborne: 'inairkill',
  noscope: 'noscope', penetrated: 'penetrate', attackerblind: 'blind_kill',
}
export function DeathLine({ event, numbers }: { event: Death; numbers: Numbering }) {
  const { t } = useTranslation()
  const victim = event.victim && numbers[event.victim]
  const killer = event.killer && numbers[event.killer]
  return <>
    {killer ? <b data-side={killer.side} title={killer.name}>{killer.no}</b> :
      <span>{t(event.cause === 'kill' ? 'map.missing' : `round.${event.cause}`)}</span>}
    {event.weapon && <Equipment name={event.weapon} className="ar-kill-icon"/>}
    {event.flags.map(f => <GameIcon key={f} asset={flagIcons[f]} kind="deathnotice" label={t(`round.${f}`)} className="size-4" />)}
    {victim ? <b data-side={victim.side} title={victim.name}>{victim.no}</b> : '—'}
  </>
}

const at = (x: number, y: number) => ({ left: x / 10.24 + '%', top: y / 10.24 + '%' })

const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
function watchMotion(notify: () => void) {
  motion.addEventListener('change', notify)
  return () => motion.removeEventListener('change', notify)
}
const reduceMotion = () => motion.matches

type FlightProps = { item: ThrowDetail; time: number; floor: string }

function Flight({ item, time, floor, reduced }: FlightProps & { reduced: boolean }) {
  const end = item.end
  if (end && time >= end.seconds) {
    const fx = effectAt(item, time, floor, reduced)
    if (!fx) return null
    return <span className={'ar-fx ar-' + item.kind} aria-hidden="true" style={{
      ...at(end.x, end.y), opacity: fx.opacity, transform: 'translate(-50%,-50%) scale(' + fx.scale + ')',
    }}>
      {fx.parts.map((style, i) => <i key={i} style={style}/>)}
    </span>
  }
  const segment = item.segments.find(s => s[0]?.floor === floor && s[0].seconds <= time && s[s.length - 1].seconds >= time)
  if (!segment) return null
  const index = segment.findLastIndex(p => p.seconds <= time)
  const p = segment[index], q = segment[index + 1]
  const fraction = q && q.seconds > p.seconds ? (time - p.seconds) / (q.seconds - p.seconds) : 0
  const x = q ? p.x + fraction * (q.x - p.x) : p.x
  const y = q ? p.y + fraction * (q.y - p.y) : p.y
  const tail = segment.slice(Math.max(0, index - 11), index + 1).map(s => s.x + ',' + s.y)
  return <>
    <svg className="ar-tail" viewBox="0 0 1024 1024" aria-hidden="true">
      <polyline fill="none" points={tail.join(' ') + ' ' + x + ',' + y} stroke="#f6f6f6" strokeWidth="3" opacity=".84" strokeLinecap="round" />
    </svg>
    <span className="ar-flight" data-weapon={item.weapon} style={at(x, y)}>
      <Equipment name={item.weapon ?? 'fire'} />
    </span>
  </>
}


// 读取一次真实像素宽度再批量写入偏移。字体加载和窗口变化也会触发重新排布。
function placeNames(map: HTMLElement) {
  const box = map.getBoundingClientRect()
  const labels = [...map.querySelectorAll<HTMLElement>('.ar-pin')].map(pin => {
    const node = pin.querySelector<HTMLElement>('.ar-alias')
    const rect = pin.getBoundingClientRect()
    return { x: rect.x - box.x, y: rect.y - box.y, node, width: node?.offsetWidth ?? 0 }
  })
  const obstacles = [...map.querySelectorAll('.ar-c4')].map(c4 => {
    const rect = c4.getBoundingClientRect()
    return { left: rect.left - box.x, top: rect.top - box.y, right: rect.right - box.x, bottom: rect.bottom - box.y }
  })
  const positions = labelPositions(labels, box.width, obstacles)
  labels.forEach(({ node }, index) => {
    if (!node) return
    const pos = positions[index]
    node.style.visibility = pos ? 'visible' : 'hidden'
    if (pos) {
      node.style.left = pos.dx + 'px'
      node.style.top = pos.dy + 'px'
    }
  })
}

type Props = {
  data: ReplayData; time: number; frame: Frame; floor: string; numbers: Numbering; selected?: string
  names: boolean; playing: boolean; toggle: () => void; seek: (event: Highlight) => void
}

export function Arena({ data, time, frame, floor, numbers, names, selected, playing, toggle, seek }: Props) {
  const { report } = useReport()
  const { t } = useTranslation()
  const tx = useWords()
  const teamName = useTeamName()
  const reduced = useSyncExternalStore(watchMotion, reduceMotion)
  const radar = report.advanced.radar
  const image = radar?.floors.find(f => f.id === floor)?.image
  const [loaded, setLoaded] = useState<string>()
  const [failed, setFailed] = useState<string>()
  const [retry, setRetry] = useState(0)
  const done = time >= data.end
  const action = done ? t('viewer.replay') : playing ? t('viewer.pause') : t('viewer.play')
  const win = report.rounds.find(r => r.round === data.round)!
  const bomb = frame.bomb
  const map = useRef<HTMLButtonElement>(null)
  const showNames = names || !!selected
  useLayoutEffect(() => {
    if (showNames && map.current) placeNames(map.current)
  })
  useLayoutEffect(() => {
    const node = map.current
    if (!node || !showNames) return
    const resize = () => placeNames(node)
    const observer = new ResizeObserver(resize)
    observer.observe(node)
    document.fonts.addEventListener('loadingdone', resize)
    return () => {
      observer.disconnect()
      document.fonts.removeEventListener('loadingdone', resize)
    }
  }, [showNames, image, failed])
  const layer = (p: Frame['players'][number]) => p.id === selected ? 19 : p.dead ? 5 : p.c4 ? 10 : 6
  const visible = frame.players.filter(p => p.point?.[2] === floor)
    .sort((a, b) => layer(b) - layer(a))
  return <div className="ar-field">
    {!image || failed === image ? <div className="ar-failure">
      {t('map.unavailable')}{image && <button onClick={() => { setFailed(undefined); setRetry(retry + 1) }}>{t('common.retry')}</button>}
    </div> : <button ref={map} type="button" className="ar-map" title={action} aria-label={action} onClick={toggle}>
      <img key={image} src={image + (retry ? '?retry=' + retry : '')} alt={mapTitle(report.map)} className="ar-radar"
        onLoad={() => setLoaded(image)} onError={() => setFailed(image)} />
      <span className="ar-col" aria-hidden="true">{Array.from('ABCDEFGHIJKLMNOP', c => <span key={c}>{c}</span>)}</span>
      <span className="ar-row" aria-hidden="true">{Array.from({ length: 16 }, (_,i) => <span key={i}>{i + 1}</span>)}</span>
      {loaded === image && <>
        {radar?.sites.filter(s => s.floor === floor).map(s =>
          <b key={s.site} className="ar-site" style={at(...s.point)}>{s.site}</b>)}
        {data.throws.map(g => <Flight key={g.id} item={g} time={time} floor={floor} reduced={reduced}/>)}
        {visible.map(p => p.yaw != null && <i key={p.id} className="ar-cone" data-side={p.side} style={{
          ...at(p.point![0], p.point![1]), transform: 'rotate(' + -p.yaw + 'deg)',
          opacity: selected && p.id !== selected ? .42 : 1,
        }}/>)}
        {visible.map(p => p.light > 0 && <i key={p.id} className="ar-halo" aria-hidden="true"
          style={{ ...at(p.point![0], p.point![1]), opacity: p.light * (selected && p.id !== selected ? .32 : 1) }}/>)}
        {frame.shots.map((s,i) => s.point?.[2] === floor && s.yaw != null && <i className="ar-shot" key={i}
          style={{ ...at(s.point[0], s.point[1]), transform: 'rotate(' + -s.yaw + 'deg)', opacity: 1 - (time - s.seconds) * 64 / 9 }}/>)}
        {visible.map(p => {
          const [x, y] = p.point!
          const pick = p.id === selected
          return <span key={p.id} className="ar-pin" data-side={p.side} data-selected={pick || undefined}
            style={{ ...at(x, y), opacity: !selected || pick ? 1 : .42, zIndex: layer(p) }}>
            {p.dead ? <span className="ar-x">×</span> : <span className="ar-pawn" style={{
              background: 'color-mix(in srgb, var(--side-color), white ' + 100 * Math.min(1, p.light * 1.3) + '%)',
              boxShadow: p.flash > 0 ? '0 0 0 1.5px var(--side-color),0 0 5px 1px rgba(255,255,255,' + p.light + ')' : undefined,
            }}>{numbers[p.id].no}</span>}
            {p.c4 && <b className="ar-c4">C4</b>}
            {(pick || (names && p.alive)) && <span className="ar-alias" title={numbers[p.id].name}>
              {numbers[p.id].name}
            </span>}
          </span>
        })}
        {bomb?.point?.[2] === floor && (bomb.event === 'drop' || frame.planted) &&
          <b className="ar-c4 ar-drop" style={at(bomb.point[0], bomb.point[1])}>C4</b>}
      </>}
    </button>}
    {done && <span className="ar-result" data-side={win.winner && win.teams[win.winner].side}>
      {win.winner ? t('round.winner', { team: teamName(report.teams, win.winner), side: win.teams[win.winner].side })
        : win.win_reason === 'round_draw' ? tx('平局', 'Draw') : tx('回合结束', 'Round over')}
    </span>}
    <div className="ar-recent">
      {frame.recent.map((event,i) => <button key={i} title={eventClock(event.seconds)}
        onClick={() => seek({ type: 'kill', seconds: event.seconds, death: event })}>
        <DeathLine event={event} numbers={numbers} />
      </button>)}
    </div>
  </div>
}
