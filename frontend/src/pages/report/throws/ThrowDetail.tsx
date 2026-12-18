import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Loading, LoadFailed } from '@/components/Page'
import { Button } from '@/components/ui/button'
import { GameIcon } from '@/components/ui/game-icon'
import { throwData } from '@/lib/routes'
import { useApi } from '@/lib/useApi'
import { useReport } from '../ReportPage'
import { MapPanel, type useMap } from '../positions/MapPanel'
import { useLabel } from '../positions/shared'
import { grid, type Labels, roundLabel, time } from './model'
import { Flight } from './ThrowMap'
import type { Origin, Throw, ThrowDetail } from './types'

type Props = {
  map: ReturnType<typeof useMap>
  labels: Labels
  index: number
  items: Throw[]
  modeLabel: string
  source: (item: Throw) => string
  name: string
  onChange: (item: Throw) => void
  onReturn: () => void
}

export function Selected(props: Props) {
  const { report } = useReport()
  const { index, items, labels: { tx }, onChange, onReturn } = props
  const item = items[index]
  const { data, error, retry } = useApi<ThrowDetail>(throwData(report.id, item.id))
  const header = <div className="throws-bar">
    <button className="throws-back" onClick={onReturn}>← {tx('投掷记录', 'Throws')}</button>
    <div className="throws-sequence">
      <Button variant="secondary" disabled={index === 0} onClick={() => onChange(items[index - 1])}
        aria-label={tx('上一颗', 'Previous throw')}>‹</Button>
      <span className="font-mono">{index + 1} / {items.length}</span>
      <Button variant="secondary" disabled={index === items.length - 1} onClick={() => onChange(items[index + 1])}
        aria-label={tx('下一颗', 'Next throw')}>›</Button>
    </div>
  </div>
  if (!data || data.id !== item.id) return <div className="border border-border bg-panel">
    {header}
    <div className="p-4">{error || data ? <LoadFailed onRetry={retry}/> : <Loading/>}</div>
  </div>
  return <Detail {...props} item={data} header={header}/>
}

function Detail({ map, labels, modeLabel, name, item, source, onReturn, header }:
  Props & { item: ThrowDetail; header: React.ReactNode }) {
  const { t } = useTranslation()
  const { tx } = labels
  const { active, openReplay, reupload, report } = useReport()
  const label = useLabel()
  const { start, end, endSeconds, seconds } = item
  const from = seconds ?? start?.seconds ?? 0
  const until = endSeconds ?? item.segments.at(-1)?.at(-1)?.seconds ?? from
  const [at, setAt] = useState(until)
  const [running, setRunning] = useState(false)
  const playable = !!item.segments.length && until > from && seconds != null
  const multi = (map.radar?.floors.length ?? 0) > 1
  const firstObserved = item.segments[0]?.[0]

  useEffect(() => {
    if (!active) setRunning(false)
  }, [active])

  useEffect(() => {
    if (!active || !running) return
    let frame: number
    let before = performance.now()
    const step = (now: number) => {
      const elapsed = (now - before) / 1000
      before = now
      setAt(t => Math.min(until, t + elapsed))
      frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [active, running, until])
  useEffect(() => {
    if (at >= until) setRunning(false)
  }, [at, until])

  const node = (position: Origin | null, caption: string, style: string, note: string, stamp: number | null) => (
    <button className="throws-node" key={caption} data-node={style} aria-current={at === stamp ? 'step' : undefined}
      disabled={stamp == null && !position} onClick={() => {
        setRunning(false)
        if (stamp != null) setAt(stamp)
        if (position) map.setFloor(position.floor)
      }}>
      <i aria-hidden="true"/>
      <span>
        <strong>{caption}</strong>
        <small>{note}{multi && position && ' · ' + label(position.floor)}</small>
        {style === 'start' && !item.first && firstObserved && firstObserved.seconds !== seconds && (
          <small className="throws-first">{t('throwView.firstFrame')} · {time(firstObserved.seconds)}</small>
        )}
      </span>
      <span className="font-mono whitespace-nowrap">{time(stamp)}</span>
    </button>
  )

  const origin = item.first ? t('throwView.firstFrame') : t('throwView.origin')
  const target = item.confirmed ? t('throwView.endpoint') : end ? t('throwView.lastFrame') : t('throwView.unavailable')
  const bounce = t('throwView.bounce')
  const weapon = labels.weapon(item)
  return <div className="throws-grid" data-kind={item.kind}>
    <MapPanel map={map} heading={<>
      <button className="throws-back" onClick={onReturn}>← {modeLabel}</button>
      <span className="font-mono">{t('throwView.flight')}</span>
    </>} legend={<span className="throws-legend">
      <span><i data-node="start"/>{origin}</span>
      {!!item.bounces.length && <span><i data-node="bounce"/>{bounce}</span>}
      <span><i data-node={item.confirmed ? 'effect' : 'last'}/>{target}</span>
    </span>}>
      <Flight item={item} floor={map.floor ?? ''} at={at} labels={labels}/>
    </MapPanel>
    <section className="throws-side">
      {header}
      <div className="throws-scroll">
        <div className="throws-content">
          <div className="throws-title">
            {item.weapon && <GameIcon asset={item.weapon} label={weapon}/>}
            <div className="min-w-0 flex-1">
              <strong>{weapon}</strong>
              <div className="font-mono">
                <span className={item.side === 'CT' ? 'text-side-ct' : 'text-side-t'}>{item.side} · {name}</span>
                <span className="whitespace-nowrap"> · {time(seconds)}</span>
              </div>
            </div>
            <b>{roundLabel(item.round)}</b>
          </div>
          {playable && <>
            <div className="throws-control">
              <Button variant="secondary" onClick={() => {
                if (at === until) setAt(from)
                setRunning(!running)
              }}>{running ? tx('暂停', 'Pause') : at === until ? tx('重播轨迹', 'Replay flight') : tx('播放轨迹', 'Play flight')}</Button>
              <span className="font-mono">{(at - from).toFixed(2)} / {(until - from).toFixed(2)}s</span>
            </div>
            <input type="range" min={0} max={until - from} step="any" value={at - from} className="h-11 w-full cursor-pointer"
              aria-label={tx('飞行进度', 'Flight time')} onChange={e => {
                setRunning(false)
                setAt(from + Number(e.currentTarget.value))
              }}/>
          </>}
          {seconds != null && <Button variant="primary" className="throws-replay"
            onClick={e => {
              setRunning(false)
              openReplay(item.round, e.currentTarget, { seconds, player: item.player, floor: item.first ? undefined : start?.floor })
            }}><span>▶　{t('viewer.replayTab')}</span><span className="font-mono">{time(seconds)} ↗</span></Button>}
          <div className="throws-diagram">
            {node(start, source(item), 'start', origin + ' · ' + grid(start), start?.seconds ?? seconds)}
            {item.bounces.map((p, i) => node(p, bounce + ' ' + (i + 1), 'bounce', grid(p), p.seconds))}
            {node(end, end ? target + ' · ' + grid(end) : target, item.confirmed ? 'effect' : 'last',
              item.late ? tx('回合结束后', 'After round end') : item.confirmed ? tx('生效位置', 'Effect position') :
                tx('未记录生效位置', 'Effect position unavailable'), end?.seconds ?? endSeconds)}
          </div>
          <div className="throws-notes">
            {item.late && <p>{tx('这颗道具在回合结束后生效，回放停在局末。', 'This effect starts after the round. Replay ends at round end.')}</p>}
            {item.bounces.length > 0 && <p>{tx('反弹依据连续采样的三维方向和速度突变推算。', 'Bounces are inferred from abrupt changes in 3D direction and speed between consecutive samples.')}</p>}
            {seconds == null && <p>{tx('出手时刻未记录，无法定位回放。', 'Release time unavailable. Replay cannot be positioned.')}</p>}
            {item.first && <p>{tx('出手位置未记录，图上标出首次观测位置。', 'The first observed position is shown. Release position unavailable.')}</p>}
            {!start && <p>{tx('投掷位置未记录', 'Release position unavailable')}</p>}
            {item.gaps && <p>{tx('部分轨迹缺失，仅绘制连续片段。', 'Incomplete flight. Only continuous sections are shown.')}</p>}
            {!item.segments.length && <p>{tx('无连续飞行记录，无法播放轨迹。', 'No continuous flight samples for playback.')}</p>}
            {report.id !== 'example' && (!playable || item.gaps || !start || item.first) && (
              <button onClick={reupload} className="underline">{tx('重新上传原 demo', 'Re-upload original demo')}</button>
            )}
          </div>
        </div>
      </div>
    </section>
  </div>
}
