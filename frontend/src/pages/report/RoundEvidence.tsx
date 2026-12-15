import { useTranslation } from 'react-i18next'

import { SectionLabel } from '@/components/SectionLabel'
import type { Location, Snapshot } from '@/lib/advanced'
import type { Side } from '@/lib/api'
import { exactClock } from '@/lib/format'
import { cn } from '@/lib/utils'

import { EntryTime, useLabel, useRouteName } from './positions/shared'
import { useReport } from './ReportPage'
import { entryInRound } from './timing'

// 不论从哪种观察时刻打开，都读取所选回合双方第 20 秒的整组位置。
export function RoundEvidence({ round }: { round: number }) {
  const { t } = useTranslation()
  const { report } = useReport()
  const { names, evidence } = report.advanced
  const place = useLabel()
  const route = useRouteName()
  const data = evidence[round]
  if (!data) return <p>{t('map.missing')}</p>
  const { setup, push, end } = data
  const entry = entryInRound(data)
  return (
    <section>
      <h3 className="border-b border-border-strong pb-1">
        <SectionLabel>{t('evidence.positions')}</SectionLabel>
      </h3>
      <div className="grid grid-cols-2 gap-3 sm:gap-7">
        <Roster frame={setup.CT} side="CT" end={end} />
        <Roster frame={setup.T} side="T" end={end} />
      </div>
      <dl className="mt-2.5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-2 gap-y-1.5 bg-raised p-3 text-label wrap-anywhere sm:text-aux">
        <dt className="font-mono font-semibold text-side-ct">{t('evidence.push')}</dt>
        <dd>
          {push.events.map(({ seconds, kind, zone, people }, index) => (
            <p key={index}>
              {place(zone)} · {t(`evidence.${kind}`)} · {people.map((id) => names[id] ?? t('map.missing')).join(' + ')}
              {' · '}<span className="font-mono">{exactClock(seconds)}</span>
            </p>
          ))}
          {push.reason === 'missing' && <p>{t('map.missing')}</p>}
          {push.reason === 'none' && t('map.noPush')}
        </dd>
        <dt className="font-mono font-semibold text-side-t">{t('evidence.route')}</dt>
        <dd>
          {route(entry)}
          {entry.seconds !== null && (
            <>
              {' · '}<EntryTime entry={entry} />
              {' · '}{t(`map.${entry.pace}`)}
            </>
          )}
        </dd>
      </dl>
    </section>
  )
}

function Roster({ frame, side, end }: { frame: Snapshot; side: Side; end: number }) {
  const { t } = useTranslation()
  const missing = frame.status === 'missing' || frame.status === 'incomplete'
  const ended = frame.status === 'ended'
  return (
    <div className="min-w-0 text-aux">
      <span className="sr-only">{side}</span>
      {frame.sampled != null && frame.sampled !== frame.target && (
        <p className="text-text-2">{t('map.sampled')} {exactClock(frame.sampled)}</p>
      )}
      {ended && <p>{t('map.ended')} · {exactClock(end)}</p>}
      {missing && <p>{t('map.unplaced')}</p>}
      <ul className="divide-y divide-border">
        {!ended && frame.alive.map((person) => <Mate key={person.id} side={side} person={person} />)}
        {frame.dead.map((person) => <Mate key={person.id} side={side} person={person} death={person.seconds} />)}
      </ul>
    </div>
  )
}

function Mate({ side, person, death }: { side: Side; person: Location; death?: number }) {
  const { report } = useReport()
  const label = useLabel()
  const { t } = useTranslation()
  const { names, radar } = report.advanced
  const { place, area, xyz, floor } = person
  const dead = death != null
  const location = [
    place ? label(place) : area,
    (radar?.floors.length ?? 0) > 1 && floor && label(floor),
    !xyz && t('map.noPoint'),
  ].filter(Boolean).join(' · ') || t('map.missing')
  return (
    <li className="flex min-h-8 flex-col gap-0.5 py-1 wrap-anywhere sm:flex-row sm:items-center sm:justify-between sm:gap-1.5">
      <span className="flex min-w-0 items-center gap-1.5">
        <span className={cn('w-2.5 shrink-0 text-center font-mono font-bold', side === 'CT' ? 'text-side-ct' : 'text-side-t')}>
          <span aria-hidden="true">{dead ? '×' : '■'}</span>
          <span className="sr-only">{t(dead ? 'map.eliminated' : 'map.alive')}</span>
        </span>
        <strong className="font-display text-point leading-tight font-semibold uppercase sm:text-lead">
          {names[person.id] ?? t('map.missing')}
        </strong>
      </span>
      <span className="flex min-w-0 flex-wrap items-center gap-x-1.5 text-label text-text-2 max-sm:pl-4 sm:justify-end sm:text-right sm:text-aux">
        {dead && <span className="font-mono text-label-sm text-text-3">{exactClock(death)}</span>}
        {location}
      </span>
    </li>
  )
}
