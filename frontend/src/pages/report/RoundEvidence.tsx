import { useTranslation } from 'react-i18next'

import { SectionLabel } from '@/components/SectionLabel'
import type { Entry, Evidence, Location, Push, Snapshot } from '@/lib/advanced'
import type { Side } from '@/lib/api'
import { exactClock } from '@/lib/format'
import { cn } from '@/lib/utils'

import { utilityOrder } from './playerRows'
import { useLabel, useRouteName } from './positions/shared'
import { type EvidenceSource, useReport } from './ReportPage'

// 局号来自本次点击。只读该回合的证据，不从地图的当前筛选或代表局取数据。
export function RoundEvidence({ round, source }: { round: number; source: EvidenceSource }) {
  const { t } = useTranslation()
  const { report, playerId, focus, focusName, opponentName } = useReport()
  const data = report.advanced.evidence[round]
  if (!data) return null
  const { setup, entry, push, opening } = data
  const focusSide = report.rounds.find((r) => r.round === round)!.teams[focus].side
  const ct = focusSide === 'CT'
  const team = { CT: ct ? focusName : opponentName, T: ct ? opponentName : focusName }
  const player = source === 'player' ? report.players.find((p) => p.id === playerId) : null
  const atEntry = source === 'entry' && entry.seconds !== null
  const frame = atEntry ? entry.snapshot : setup[focusSide]
  const name = (id: string) => report.advanced.names[id] ?? t('map.missing')
  const opener = (id: string) =>
    `${report.players.some((p) => p.id === id) ? focusName : opponentName} · ${name(id)}`
  const defense = <Defense push={push} team={team.CT} />
  const attack = <Attack entry={entry} team={team.T} />

  return (
    <section className="flex flex-col gap-3 border-b border-border p-4 text-aux wrap-anywhere md:p-5">
      <div className={cn('flex flex-col gap-1.5 border-l-3 bg-bg-hero p-3', ct ? 'border-side-ct' : 'border-side-t')}>
        {player && <Personal data={data} side={focusSide} id={player.id} name={player.name} />}
        {ct ? defense : attack}
      </div>
      <Position frame={frame} side={focusSide} atEntry={atEntry} end={data.end} />
      {ct ? attack : defense}
      <p className="text-text-2">
        {t('evidence.opening')} · {opening ?
          `${opener(opening.killer)} → ${opener(opening.victim)}` : t('evidence.noOpener')}
      </p>
    </section>
  )
}

type PersonalProps = { data: Evidence; id: string; name: string; side: Side }

function Personal({ data, id, name, side }: PersonalProps) {
  const { t } = useTranslation()
  const place = useLabel()
  const person = data.players[id]
  const frame = data.setup[side]
  const held = frame.alive.find((p) => p.id === id)
  const position = frame.dead.some((p) => p.id === id) ? t('map.eliminated') :
    held?.zone ? place(held.zone) : held?.area ? place(held.area) :
    frame.status === 'ended' ? t('map.ended') : t('map.unplaced')
  const utility = person?.utility
  const repeat = utility && utilityOrder.some((type) => utility[type] > 1)
  const opening = data.opening?.killer === id ? t('player.kills') :
    data.opening?.victim === id ? t('player.deaths') : null

  return (
    <div className="flex flex-col gap-1 border-b border-border pb-2">
      <SectionLabel>[ {name} · {side} ]</SectionLabel>
      {person ? (
        <>
          <strong className="font-display text-name leading-tight font-semibold">
            {t(`evidence.equipment.${person.equipment}`)} · {t('map.sec20')} · {position}
            {opening && ` · ${opening}`}
          </strong>
          <p className="text-text-2">
            {utility ? utilityOrder.map((type) => `${t(`player.types.${type}`)} ×${utility[type]}`).join(' · ') :
              `${t('player.utility')} · ${t('map.missing')}`}
            {repeat && ` · ${t('player.once')}`}
          </p>
        </>
      ) : <p>{t('evidence.absent')}</p>}
    </div>
  )
}

function Defense({ push, team }: { push: Push; team: string }) {
  const { t } = useTranslation()
  const place = useLabel()
  const { report } = useReport()
  const label = push.reason === 'push' ? t('map.push') : push.reason === 'missing' ? t('map.missing') :
    `${t('map.hold')} · ${t(`evidence.hold.${push.reason}`)}`
  return (
    <div className="flex flex-col gap-1">
      <span className="font-semibold"><span className="text-side-ct">{team} · CT</span> · {label}</span>
      {push.events.map(({ zone, seconds, people }, n) => (
        <p key={n} className="text-text-2">
          <span className="font-mono">{exactClock(seconds)}</span>
          {' · '}{place(zone)} · {people.map((id) => report.advanced.names[id]).join(' + ')}
        </p>
      ))}
    </div>
  )
}

function Attack({ entry, team }: { entry: Entry; team: string }) {
  const { t } = useTranslation()
  const routeName = useRouteName()
  const place = useLabel()
  const { report } = useReport()
  return (
    <div className="flex flex-col gap-1">
      <span className="font-semibold"><span className="text-side-t">{team} · T</span> · {routeName(entry)}</span>
      {entry.seconds !== null && (
        <p className="text-text-2">
          {t('map.entry')} <span className="font-mono">{exactClock(entry.seconds)}</span>
          {' · '}{t(`map.${entry.pace}`)} · {t(`evidence.trigger.${entry.reason}`)}
          {(!entry.approaches || entry.people.length === 1) && entry.people.length > 0 &&
            ' · ' + entry.people.map((id) => report.advanced.names[id]).join(' + ')}
        </p>
      )}
      {entry.approaches && entry.people.length > 1 && (
        <ul className="text-text-2">
          {entry.people.map((id) => {
            const approach = entry.approaches?.find((a) => a.id === id)
            return (
              <li key={id}>
                {report.advanced.names[id]} · {approach ?
                  `${place(approach.route)} · ${exactClock(approach.seconds)}` : t('map.unknownRoute')}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

type FrameProps = { frame: Snapshot | null; side: Side; atEntry: boolean; end: number }

function Position({ frame, side, atEntry, end }: FrameProps) {
  const { t } = useTranslation()
  const place = useLabel()
  const { report } = useReport()
  const { names, radar } = report.advanced
  const unavailable = !frame || ['missing', 'incomplete'].includes(frame.status)
  const grouped = new Map<string | null, Location[]>()
  for (const person of frame?.alive ?? []) {
    const zone = person.zone ?? person.area
    if (!grouped.has(zone)) grouped.set(zone, [])
    grouped.get(zone)!.push(person)
  }
  const multi = (radar?.floors.length ?? 0) > 1
  function location(p: Location) {
    const area = p.area && p.zone && place(p.area) !== place(p.zone) ? place(p.area) : null
    return [area, multi && p.floor && place(p.floor), p.xyz?.map(Math.round).join(', ')].filter(Boolean).join(' · ')
  }

  return (
    <div className="flex flex-col gap-2">
      <SectionLabel>
        [ {side} · {t(atEntry ? 'map.entry' : 'map.sec20')}
        {frame?.sampled != null && frame.sampled !== frame.target &&
          ` · ${t('map.sampled')} ${exactClock(frame.sampled)}`} ]
      </SectionLabel>
      {frame?.status === 'ended' && <p>{t('map.ended')} · {exactClock(end)}</p>}
      {unavailable && <p>{t('map.unplaced')}</p>}
      {frame && !unavailable && frame.status !== 'ended' && (
        <p>{t('map.alive')} · {frame.alive.length} / {frame.total}</p>
      )}
      {grouped.size > 0 && (
        <div className="grid grid-cols-[repeat(auto-fit,minmax(min(156px,100%),1fr))] gap-2">
          {[...grouped].map(([zone, people]) => (
            <div key={zone} className="border border-border p-2.5">
              <strong className={cn('text-body', side === 'CT' ? 'text-side-ct' : 'text-side-t')}>
                {t('map.setupLine', { zone: zone ? place(zone) : t('map.unknownZone'), count: people.length })}
              </strong>
              {people.map((p) => (
                <p key={p.id} className="mt-1">
                  <span className="font-display text-lead font-semibold uppercase">{names[p.id]}</span>
                  <span className="block font-mono text-label-sm text-text-3">{location(p)}</span>
                </p>
              ))}
            </div>
          ))}
        </div>
      )}
      {!!frame?.dead.length && (
        <div className="text-text-2">
          <span>{t('map.eliminated')}</span>
          {frame.dead.map((p) => (
            <p key={p.id}>
              × {names[p.id]} · <span className="font-mono">{exactClock(p.seconds)}</span>
              {p.area && ` · ${place(p.area)}`}{multi && p.floor && ` · ${place(p.floor)}`}
            </p>
          ))}
        </div>
      )}
    </div>
  )
}
