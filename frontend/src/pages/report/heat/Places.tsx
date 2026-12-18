import { type RefObject, useLayoutEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { eventClock, roundTag } from '@/lib/format'
import { Panel } from '../Panel'
import { useReport } from '../ReportPage'
import { type Group, type Mode, type Rankings, type Row, replayAt, totalLabel } from './model'
import { useHeatText } from './text'

function RecordRow({ row, mode, group }: { row: Row; mode: Mode; group: Group }) {
  const { report, playerId, openReplay } = useReport()
  const { t } = useTranslation()
  const l = useHeatText()
  const { event, seconds, round, side } = row
  const start = replayAt(row)
  let value: string = side
  if (event) {
    const opponent = event.cause === 'kill'
      ? (event.other && report.advanced.names[event.other]) || t('map.missing')
      : t(`round.${event.cause}`)
    value = (mode === 'kills' ? '→ ' : '← ') + opponent
  } else if (mode === 'time') {
    value = row.duration?.toFixed(1) + 's'
  }
  const content = (
    <>
      <b className={side === 'CT' ? 'text-side-ct' : 'text-side-t'}>{roundTag(round)}</b>
      <span className="flex min-w-fit flex-col">
        {row.partial && <span className="font-sans text-label text-text-2">{l.recorded}</span>}
        <span className="whitespace-nowrap">{seconds === null ? t('map.missing') : eventClock(seconds)}</span>
      </span>
      <span className="min-w-0 grow text-right font-sans text-aux text-text-2 wrap-anywhere">
        {value}
        {start === null && <span className="block">{event?.outside ? l.post : l.unavailable}</span>}
      </span>
    </>
  )
  if (start === null) return <div className="heat-row font-mono text-label">{content}</div>
  return (
    <button type="button" className="heat-row font-mono text-label" aria-haspopup="dialog"
      title={event ? l.earlier : l.replay}
      onClick={(e) => openReplay(round, e.currentTarget, {
        seconds: start, player: playerId,
        ...(event ? { eventFloor: group.floor ?? undefined } : { floor: group.floor ?? undefined }),
      })}>
      {content}
      <span aria-hidden="true">▶</span>
    </button>
  )
}

type Props = {
  result: Rankings
  mode: Mode
  selected?: Group
  select: (group?: Group) => void
  name: (group: Group) => string
  heading: RefObject<HTMLButtonElement | null>
}

export function Places({ result, mode, selected, select, name, heading }: Props) {
  const l = useHeatText()
  const { groups, combat, partial, count } = result
  const max = Math.max(...groups.map((g) => g.value), 0)
  const scroll = useRef<HTMLDivElement>(null)
  const listPosition = useRef(0)
  const rows = selected?.rows
  const detailHint = combat ? l.earlier : rows?.some((r) => r.partial) ? l.replay : l.visit
  const empty = !count ? l.empty : !combat ? l.noLocations : partial.length
    ? l.partialEvents : mode === 'kills' ? l.noKills : l.noDeaths

  useLayoutEffect(() => {
    if (scroll.current) scroll.current.scrollTop = 0
    listPosition.current = 0
  }, [result])

  function showAll() {
    const index = selected ? groups.indexOf(selected) : -1
    select()
    requestAnimationFrame(() => {
      if (scroll.current) scroll.current.scrollTop = listPosition.current
      const row = scroll.current?.children[index]
      if (row instanceof HTMLElement) row.focus({ preventScroll: true })
    })
  }

  function score(group: Group) {
    return (
      <span className="flex flex-col items-end">
        <span className="font-display text-num leading-none font-bold whitespace-nowrap">
          {totalLabel(group.value, mode)}
          {mode === 'visits' && (
            <small className="font-mono text-label font-normal text-text-2"> / {count - group.missing}</small>
          )}
        </span>
        {!!group.missing && mode === 'visits' && (
          <span className="mt-1 flex max-w-36 flex-wrap justify-end gap-x-1 text-label text-text-3">
            <span>{l.missingCount} {group.missing}</span>
            {group.missingRounds.map((rn) => <span key={rn} className="font-mono whitespace-nowrap">{roundTag(rn)}</span>)}
          </span>
        )}
      </span>
    )
  }

  return (
    <Panel className="heat-results">
      {selected ? (
        <>
          <div className="heat-header">
            <button type="button" ref={heading} className="min-h-11 cursor-pointer text-aux text-text-2 hover:text-text" onClick={showAll}>
              ← {l.allPlaces}
            </button>
            <h3 className="min-w-0 text-lead font-semibold wrap-anywhere" aria-live="polite">{name(selected)}</h3>
          </div>
          <div className="heat-caption bg-raised">
            <span>{l.units[mode]}</span>
            {score(selected)}
          </div>
        </>
      ) : (
        <div className="heat-header">
          <h3 className="text-lead font-semibold">{l.titles[mode]}</h3>
          <span className="text-label text-text-2">{l.units[mode]}</span>
        </div>
      )}
      {!groups.length ? (
        <div className="m-auto flex flex-col items-center gap-3 p-3 text-text-2" role="status">
          {empty}
        </div>
      ) : (
        <div className="relative min-h-0 flex-1">
          <div className="heat-scroll" ref={scroll} key={selected?.key ?? 'rank'}>
            {selected && rows ? rows.map((row) => (
              <RecordRow key={row.event?.seq ?? row.round} row={row} mode={mode} group={selected} />
            )) : groups.map((g, i) => (
              <button key={g.key} type="button" className="heat-row" data-top={i < 3 && g.key !== 'missing'}
                onClick={() => {
                  listPosition.current = scroll.current?.scrollTop ?? 0
                  select(g)
                }}>
                <span className="heat-place">{g.key === 'missing' ? '—' : String(i + 1).padStart(2, '0')}</span>
                <span className="min-w-0 grow text-body font-semibold wrap-anywhere">
                  {name(g)}
                  {g.key !== 'missing' && (
                    <span className="mt-2 block h-1 bg-border">
                      <span className="heat-bar" style={{ width: (max ? g.value / max * 100 : 0) + '%' }} />
                    </span>
                  )}
                </span>
                {score(g)}
                <span aria-hidden="true" className="text-text-3">›</span>
              </button>
            ))}
          </div>
        </div>
      )}
      {!!groups.length && (
        <div className="heat-caption border-t border-border">
          <span>{selected ? detailHint : (combat ? l.records : l.excluded)}</span>
          <span className="font-mono whitespace-nowrap">
            {selected ? (rows?.some((r) => replayAt(r) !== null) && '2D ▶')
              : combat ? groups.reduce((n, g) => n + g.value, 0) + l.fightCount : groups.length + l.spotCount}
          </span>
        </div>
      )}
    </Panel>
  )
}
