import { useTranslation } from 'react-i18next'

import type { Location, Snapshot } from '@/lib/advanced'
import type { Side } from '@/lib/api'
import { exactClock } from '@/lib/format'

import { EntryTime, useLabel, useLocationName, useRouteName } from './positions/shared'
import { useReport } from './ReportPage'
import { entryInRound } from './timing'

// 不论从哪种观察时刻打开，都读取所选回合双方第 20 秒的整组位置。
export function RoundEvidence({ round }: { round: number }) {
  const { t, i18n } = useTranslation()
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
      <h3 className="rd-setup">{i18n.language === 'zh' ? '第 20 秒站位' : 'Positions at 00:20'}</h3>
      <div className="rd-columns">
        <Roster frame={setup.CT} side="CT" end={end} />
        <Roster frame={setup.T} side="T" end={end} />
      </div>
      <dl className="rd-info">
        <dt data-side="CT">{t('evidence.push')}</dt>
        <dd>
          {push.events.map(({ seconds, kind, zone, people }, index) => (
            <p key={index}>
              {place(zone)} · {t(`evidence.${kind}`)} · {people.map((id) => names[id] ?? t('map.missing')).join(' + ')}
              {' · '}<span className="font-mono whitespace-nowrap">{exactClock(seconds)}</span>
            </p>
          ))}
          {push.reason === 'missing' && <p>{t('map.missing')}</p>}
          {push.reason === 'none' && t('map.noPush')}
        </dd>
        <dt data-side="T">{t('evidence.route')}</dt>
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
  const { report } = useReport()
  const locationName = useLocationName(frame)
  const order = new Map(report.roster.map((player, i) => [player.id, i]))
  // 以报告名单的原始顺序列出两队，存活和阵亡不改变行序。
  const people = [
    ...(frame.status !== 'ended' ? frame.alive.map(person => ({ person, death: undefined })) : []),
    ...frame.dead.map(person => ({ person, death: person.seconds })),
  ].sort((a, b) => (order.get(a.person.id) ?? Infinity) - (order.get(b.person.id) ?? Infinity))
  const missing = frame.status === 'missing' || frame.status === 'incomplete'
  const ended = frame.status === 'ended'
  return (
    <div className="min-w-0 text-aux">
      <span className="sr-only">{side}</span>
      {frame.sampled != null && frame.sampled !== frame.target && (
        <p className="text-text-2">{t('map.sampled')} <span className="whitespace-nowrap">{exactClock(frame.sampled)}</span></p>
      )}
      {ended && <p>{t('map.ended')} · <span className="whitespace-nowrap">{exactClock(end)}</span></p>}
      {missing && <p>{t('map.unplaced')}</p>}
      <ul className="rd-roster">
        {people.map(({ person, death }) => <Mate key={person.id} side={side} person={person}
          location={locationName(person)} death={death} />)}
      </ul>
    </div>
  )
}

function Mate({ side, person, location, death }: { side: Side; person: Location; location: string; death?: number }) {
  const { report } = useReport()
  const { t } = useTranslation()
  const { names } = report.advanced
  const dead = death != null
  return (
    <li className="rd-line">
      <strong data-side={side}>{names[person.id] ?? t('map.missing')}</strong>
      <span>
        <span className="sr-only">{t(dead ? 'map.eliminated' : 'map.alive')}</span>
        {dead && <span className="whitespace-nowrap">× {exactClock(death)} </span>}
        {location}
      </span>
    </li>
  )
}
