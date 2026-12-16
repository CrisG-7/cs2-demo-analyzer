import { useTranslation } from 'react-i18next'

import { SectionLabel } from '@/components/SectionLabel'
import { GameIcon } from '@/components/ui/game-icon'
import type { RoundDetail } from '@/lib/api'
import { eventClock } from '@/lib/format'
import { cn } from '@/lib/utils'

type Event = RoundDetail['kills'][number]

const flags = [
  ['headshot', 'icon_headshot'],
  ['thrusmoke', 'smoke_kill'],
  ['airborne', 'inairkill'],
  ['noscope', 'noscope'],
  ['penetrated', 'penetrate'],
  ['attackerblind', 'blind_kill'],
] as const

const playerClass = 'min-w-0 font-display text-point leading-tight font-semibold uppercase sm:text-lead'
const sideClass = { CT: 'text-side-ct', T: 'text-side-t' }

export function KillFeed({ detail }: { detail: RoundDetail }) {
  const { t } = useTranslation()
  return (
    <section>
      <h3 className="border-b border-border-strong pb-1"><SectionLabel>{t('round.kills')}</SectionLabel></h3>
      {detail.kills.length > 0 && (
        <ol className="divide-y divide-border">
          {/* 同刻组和可核实的先后由接口确定，不按四舍五入后的时间重新分组或排序。 */}
          {detail.kills.map((event) => <Kill key={event.seq} event={event} />)}
        </ol>
      )}
      {(detail.kills_incomplete || detail.kills.length === 0) && (
        <p className="py-2 text-aux text-text-2">
          {t(detail.kills_incomplete ? 'round.partial' : detail.kills_recorded ? 'round.empty' : 'round.missing')}
        </p>
      )}
    </section>
  )
}

function Kill({ event }: { event: Event }) {
  const { t } = useTranslation()
  const { attacker, victim, cause, weapon_key, weapon } = event
  // 常规装备名为双语共用的游戏名称，道具名和状态随语言切换。
  const key = weapon_key ?? ''
  const gear = key && /^[a-z0-9_]+$/.test(key) ? t(`gear.${key}`, { defaultValue: weapon ?? key }) : weapon
  const special = cause === 'c4' ? 'round.c4' : cause === 'suicide' ? 'round.suicide' : 'map.missing'
  return (
    <li className="grid min-h-8 grid-cols-[58px_minmax(0,1fr)_60px_minmax(0,1fr)] items-center gap-1 py-1.5 wrap-anywhere sm:grid-cols-[74px_minmax(0,1fr)_92px_minmax(0,1fr)_74px]">
      {event.order_unknown && (
        <p role="note" className="col-span-full text-label text-text-2 sm:text-aux">{t('round.orderUnknown')}</p>
      )}
      <span className="font-mono text-label-sm whitespace-nowrap text-text-3 sm:text-label">{eventClock(event.seconds)}</span>
      {attacker ? (
        <span className={cn(playerClass, sideClass[attacker.side], 'text-right')} title={attacker.name}>
          {attacker.name}
        </span>
      ) : <span className="text-right text-label text-text-2">{t(special)}</span>}
      <span className="flex flex-wrap items-center justify-center gap-0.5 text-center sm:gap-1">
        {cause === 'kill' && (
          <>
            {gear && <GameIcon asset={key} label={gear} className="h-4 w-10 sm:h-5 sm:w-14" />}
            {flags.map(([flag, asset]) => event[flag] === true && (
              <GameIcon key={flag} kind="deathnotice" asset={asset} label={t(`round.${flag}`)} className="size-4 sm:size-5" />
            ))}
          </>
        )}
      </span>
      <span className={cn(playerClass, victim && sideClass[victim.side])} title={victim?.name}>
        {victim?.name ?? t('map.missing')}
      </span>
    </li>
  )
}
