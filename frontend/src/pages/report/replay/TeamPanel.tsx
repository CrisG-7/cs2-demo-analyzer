import { useTranslation } from 'react-i18next'

import { GameIcon } from '@/components/ui/game-icon'
import { eventClock, roundTag } from '@/lib/format'
import { useTeamName } from '@/lib/useTeamName'
import { useReport } from '../ReportPage'

import full from './full.svg'
import { countdown, type Frame, type Gear, type Player, type ReplayData } from './model'
import vest from './vest.svg'

export function useWords() {
  const { i18n } = useTranslation()
  return (zh: string, en: string) => i18n.language === 'zh' ? zh : en
}

function Armor({ gear }: { gear: Gear | null }) {
  const tx = useWords()
  const icon = gear?.armor && gear.helmet != null ? gear.helmet ? full : vest : null
  const armor = gear?.armor === 0 ? tx('无甲', 'No armor') : !icon ? tx('护甲未记录', 'Armor unavailable')
    : gear?.helmet ? tx('全甲 · 防弹衣和头盔', 'Vest and helmet') : tx('半甲 · 仅防弹衣', 'Vest only')
  const info = [armor, gear?.armor, gear?.defuser == null ? null : gear.defuser ? tx('有拆弹器', 'Defuse kit') : tx('无拆弹器', 'No kit')]
    .filter(s => s != null).join(' · ')
  return <span className="ar-armor" aria-label={info} role="img" title={info}>
    {icon ? <img src={icon} alt="" /> : gear?.armor !== 0 ? '—' : null}
  </span>
}

export function Equipment({ name, className }: { name: string; className?: string }) {
  const { t } = useTranslation()
  const tx = useWords()
  if (name === 'fire') return <span>{tx('燃烧类', 'Fire')}</span>
  if (name === 'c4') return <span className="ar-carried">C4</span>
  const label = /^[a-z0-9_]+$/.test(name) ? t(`gear.${name}`, { defaultValue: name.replaceAll('_', ' ') }) : '—'
  return <GameIcon asset={name} label={label} className={className}/>
}

export type Numbering = Record<string, { no: string; side: 'CT' | 'T'; name: string }>

type Props = {
  frame: Frame
  numbers: Numbering
  selected?: string
  onSelect: (id: string) => void
}

function Member({ player: p, numbers, selected, onSelect }: Omit<Props, 'frame'> & { player: Player }) {
  const tx = useWords()
  const { name, no } = numbers[p.id]
  const stats = p.stats.map(s => s ?? '—').join('/')
  const seconds = Math.max(.1, Math.round(p.flash * 10) / 10).toFixed(1) + 's'
  const blind = tx('被闪白', 'Blinded') + ' · ' + seconds
  return <button type="button" className="ar-member" onClick={() => onSelect(p.id)}
    aria-pressed={selected === p.id} data-side={p.side} data-dead={p.dead || undefined}>
    {p.flash > 0 && <span className="ar-glare" style={{ width: Math.round(38 + p.light * 62) + '%', opacity: p.light }}/>}
    <span className="ar-id">{no}</span>
    <span className="ar-person">
      <span className="ar-line">
        <strong className="ar-name" title={name}>{name}</strong>
        {p.dead ? <span className="ar-time">{p.died == null ? '—' : eventClock(p.died)}</span> :
          p.gear?.gun && (p.gear.gun !== 'c4' || p.c4) ? <Equipment name={p.gear.gun} className="ar-gun" /> : <span>—</span>}
      </span>
      <span className="ar-line">
        <span className="ar-stats" title="K/D/A">{stats}</span>
        {p.flash > 0 && <span className="ar-blind" title={blind}>
          <GameIcon asset="blind_kill" kind="deathnotice" label={tx('被闪白', 'Blinded')}/>{seconds}
        </span>}
        {!p.dead && <span className="ar-belt">
          {p.c4 && p.gear?.gun !== 'c4' && <span className="ar-carried">C4</span>}
          {p.gear?.items ? p.gear.items.map((item, i) => <Equipment key={i} name={item} />) : '—'}
        </span>}
      </span>
      {!p.dead && p.hp != null && <span className="ar-hpbar"><i style={{ width: Math.min(p.hp, 100) + '%' }}/></span>}
    </span>
    <span className="ar-health" data-low={p.hp != null && p.hp < 30 || undefined}>
      <strong>{p.dead ? '×' : p.hp ?? '—'}</strong>
      {!p.dead && <Armor gear={p.gear}/>}
    </span>
  </button>
}

export function TeamPanel({ data, time, frame, ...props }: Props & { data: ReplayData; time: number }) {
  const { report } = useReport()
  const tx = useWords()
  const teamName = useTeamName()
  const index = report.rounds.findIndex(r => r.round === data.round)
  const current = report.rounds[index]
  const done = time >= data.end
  const phase = done ? tx('回合结束', 'Round over') : time < 0 ? tx('冻结期', 'Freeze time') :
    frame.planted ? 'C4 ' + (frame.bomb?.site ?? '') : tx('对局中', 'Live')
  const squads = (['CT', 'T'] as const).map(side => {
    const team = current.teams.A.side === side ? 'A' : 'B'
    const players = frame.players.filter(p => p.side === side)
    const alive = players.filter(p => p.alive).length
    const unknown = players.filter(p => !p.alive && !p.dead).length
    const score = report.rounds.slice(0, index + Number(done)).filter(r => r.winner === team).length
    const title = teamName(report.teams, team)
    const status = unknown ? tx('部分存活状态未记录', 'Some statuses unavailable') : tx('存活 ', 'Alive ') + alive
    return { players, panel: <div className="ar-team" key={team} data-side={side}>
      <b>{side}</b>
      <span title={title}>{title}</span>
      <strong>{score}</strong>
      <div className="ar-alive" role="img" title={status} aria-label={status}>
        {players.map((p, i) => <i key={p.id} className={i < alive ? 'living' : i < alive + unknown ? 'uncertain' : ''} />)}
      </div>
    </div> }
  })
  const basis = tx('根据本场下包完成到实际爆炸的记录推算', 'Estimated from completed plants to actual explosions in this match')
  return <>
    <div className="ar-score">
      {squads[0].panel}
      <div className="ar-dial">
        <span>{roundTag(data.round)}</span><b>{countdown(frame.clock)}</b>
        <small>{phase}</small>
        {frame.planted && data.c4Estimated && <small title={basis} aria-label={basis}>{tx('推算', 'Estimated')}</small>}
      </div>
      {squads[1].panel}
    </div>
    <div className="ar-people">
      {squads.map(({ players }, i) => <div className="ar-squad" key={i}>
        {players.map(p => <Member key={p.id} {...props} player={p}/>)}
      </div>)}
    </div>
  </>
}
