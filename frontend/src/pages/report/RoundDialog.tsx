import { useTranslation } from 'react-i18next'

import { BuyTag } from '@/components/BuyTag'
import { LoadFailed, Loading } from '@/components/Page'
import { SectionLabel } from '@/components/SectionLabel'
import { SideTag } from '@/components/SideTag'
import { buttonVariants } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent, DialogTitle } from '@/components/ui/dialog'
import type { RoundDetail } from '@/lib/api'
import { clock, money, roundTag } from '@/lib/format'
import { useApi } from '@/lib/useApi'
import { cn } from '@/lib/utils'

import type { EvidenceSource, ReportContext } from './ReportPage'
import { RoundEvidence } from './RoundEvidence'

type RoundDialogProps = ReportContext & { source?: EvidenceSource; round: number; opener: HTMLElement; onClose: () => void }

export function RoundDialog({ round, opener, source, onClose, ...context }: RoundDialogProps) {
  const { t } = useTranslation()
  const { report, focus, focusName, opponentName } = context
  const { data: detail, error, retry } = useApi<RoundDetail>(`/api/matches/${report.id}/rounds/${round}`)
  const { winner, win_reason } = report.rounds.find((item) => item.round === round)!
  const result = winner && t('report.won', { name: winner === focus ? focusName : opponentName })

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        className="report-theme max-h-[calc(100dvh-32px)] overflow-auto md:max-h-[calc(100dvh-112px)]"
        aria-describedby={undefined}
        onCloseAutoFocus={(event) => {
          // Safari 里点按钮不会让它获得焦点，所以自己记着从哪里打开的
          event.preventDefault()
          opener.focus({ preventScroll: true })
        }}
      >
        <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-border bg-panel px-5 py-4">
          <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1">
            <DialogTitle className="font-display text-summary leading-none font-semibold">{roundTag(round)}</DialogTitle>
            <span className="wrap-anywhere text-text-2">
              {[result, t(`reason.${win_reason}`)].filter(Boolean).join(' · ')}
            </span>
          </div>
          <DialogClose
            aria-label={t('round.close')}
            className={cn(buttonVariants({ variant: 'secondary' }), 'size-11 shrink-0 p-0')}
          >
            <svg aria-hidden="true" viewBox="0 0 16 16" className="size-4 stroke-text" strokeWidth="1.75">
              <path d="M3 3l10 10M13 3 3 13" />
            </svg>
          </DialogClose>
        </div>
        {source && <RoundEvidence round={round} source={source} />}
        {detail ? (
          <Detail detail={detail} {...context} />
        ) : (
          <div className="p-5">{error ? <LoadFailed onRetry={retry} /> : <Loading />}</div>
        )}
      </DialogContent>
    </Dialog>
  )
}

const SECTION_CLASS = 'flex flex-col gap-2.5 border-b border-border px-5 py-4 last:border-b-0'

function Detail({ detail, focus, opponent, focusName, opponentName }: ReportContext & { detail: RoundDetail }) {
  const { t } = useTranslation()
  return (
    <>
      <section className={SECTION_CLASS}>
        <h3 className="leading-none">
          <SectionLabel>{t('round.buys')}</SectionLabel>
        </h3>
        <div className="grid gap-2.5 sm:grid-cols-2">
          <TeamBuy name={focusName} team={detail.teams[focus]} />
          <TeamBuy name={opponentName} team={detail.teams[opponent]} />
        </div>
      </section>
      <section className={SECTION_CLASS}>
        <h3 className="leading-none">
          <SectionLabel>{t('round.kills')}</SectionLabel>
        </h3>
        <ol>
          {detail.kills.map((kill, index) => (
            <Kill key={index} kill={kill} />
          ))}
        </ol>
      </section>
      <section className={SECTION_CLASS}>
        <h3 className="leading-none">
          <SectionLabel>{t('round.ending')}</SectionLabel>
        </h3>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-aux">
          <dt className="text-text-3">{t('round.site')}</dt>
          <dd>{detail.bomb_site ?? t('round.noPlant')}</dd>
          {detail.plant_seconds !== null && (
            <>
              <dt className="text-text-3">{t('round.plantTime')}</dt>
              <dd className="font-mono">{clock(detail.plant_seconds)}</dd>
            </>
          )}
          <dt className="text-text-3">{t('round.end')}</dt>
          <dd>
            {`${t(`reason.${detail.win_reason}`)} · `}
            <span className="font-mono">{clock(detail.end_seconds)}</span>
          </dd>
        </dl>
      </section>
    </>
  )
}

function TeamBuy({ name, team }: { name: string; team: RoundDetail['teams']['A'] }) {
  const { t } = useTranslation()
  const rows = [
    ['round.teamValue', team.equipment_total],
    ['round.averageValue', team.equipment],
    ['round.moneyLeft', team.money],
  ] as const
  return (
    <div className="flex min-w-0 flex-col gap-2 border border-border px-3.5 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="min-w-0 font-display text-name leading-[1.4] font-semibold wrap-anywhere">{name}</span>
        <SideTag side={team.side} />
        <BuyTag buy={team.buy} />
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-aux">
        {rows.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-text-3">{t(label)}</dt>
            <dd className="text-right font-mono">{money(value)}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

const PLAYER_CLASS = 'min-w-0 wrap-anywhere font-display text-point font-semibold uppercase'
const SIDE_TEXT = { CT: 'text-side-ct', T: 'text-side-t' }

// 手机上放不下一行，武器换到第二行。
function Kill({ kill: { seconds, cause, attacker, victim, weapon, headshot } }: { kill: RoundDetail['kills'][number] }) {
  const { t } = useTranslation()
  const weaponText = [weapon, headshot && t('round.headshot')].filter(Boolean).join(' · ')
  return (
    <li className="grid grid-cols-[40px_minmax(0,1fr)_16px_minmax(0,1fr)] items-center gap-x-2 border-b border-raised py-1.5 text-aux last:border-b-0 md:grid-cols-[48px_minmax(0,1fr)_20px_minmax(0,1fr)_152px]">
      <span className="font-mono text-text-3">{clock(seconds)}</span>
      {attacker ? (
        <span title={attacker.name} className={cn(PLAYER_CLASS, SIDE_TEXT[attacker.side])}>
          {attacker.name}
        </span>
      ) : (
        <span className="truncate text-text-2">{t(cause === 'c4' ? 'round.c4' : 'round.suicide')}</span>
      )}
      <span role="img" aria-label={t('round.killed')} className="text-center text-text-3">
        ›
      </span>
      <span title={victim.name} className={cn(PLAYER_CLASS, SIDE_TEXT[victim.side])}>
        {victim.name}
      </span>
      <span className="text-text-2 empty:hidden max-md:col-span-3 max-md:col-start-2 md:text-right">{weaponText}</span>
    </li>
  )
}
