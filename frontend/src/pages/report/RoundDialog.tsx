import { useTranslation } from 'react-i18next'

import { BuyTag } from '@/components/BuyTag'
import { LoadFailed, Loading } from '@/components/Page'
import { SideTag } from '@/components/SideTag'
import { buttonVariants } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent, DialogTitle } from '@/components/ui/dialog'
import type { RoundDetail } from '@/lib/api'
import { eventClock, money, roundTag } from '@/lib/format'
import { roundData } from '@/lib/routes'
import { useApi } from '@/lib/useApi'
import { cn } from '@/lib/utils'

import { KillFeed } from './KillFeed'
import type { EvidenceSource, ReportContext } from './ReportPage'
import { outcome } from './results'
import { RoundEvidence } from './RoundEvidence'

type RoundDialogProps = ReportContext & { source?: EvidenceSource; round: number; opener: HTMLElement; onClose: () => void }

export function RoundDialog({ round, opener, source, onClose, ...context }: RoundDialogProps) {
  const { t } = useTranslation()
  const { report, focus, focusName, opponent } = context
  // 经济入口不携带地图或选手来源。打开后不跟随背景标签变化。
  const economic = source === undefined
  const { data, error, retry } = useApi<RoundDetail>(roundData(report.id, round))
  const detail = data?.round === round ? data : null
  const summary = report.rounds.find((item) => item.round === round)!
  const result = outcome(detail ?? summary, focus)
  const side = summary.teams[focus].side
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        className="report-theme max-h-[calc(100dvh-32px)] overflow-y-auto overscroll-contain"
        aria-describedby={undefined}
        onCloseAutoFocus={(event) => {
          // Safari 点按钮时不会自动聚焦，显式回到原入口且不移动背景。
          event.preventDefault()
          opener.focus({ preventScroll: true })
        }}
      >
        <div className="sticky top-0 z-10 flex items-center justify-between gap-2.5 border-b border-border-strong bg-panel px-3 py-2 sm:gap-4 sm:px-5">
          <DialogTitle className="flex min-w-0 grow items-center gap-2.5 sm:gap-4">
            <span className="font-display text-score-sm leading-none font-semibold">{roundTag(round)}</span>
            <span className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
              <strong className={cn(
                'px-2 py-1 font-display text-point leading-tight font-semibold wrap-anywhere sm:text-name',
                result === 'won' ? (side === 'CT' ? 'bg-side-ct text-bg' : 'bg-side-t text-bg') : 'bg-raised text-text',
              )}>
                {focusName} · {t(`outcome.${result}`)}
              </strong>
              {detail && (
                <span className="font-mono text-label text-text-2 sm:text-aux">
                  {t('round.score')} {detail.score[focus]} : {detail.score[opponent]}
                </span>
              )}
            </span>
          </DialogTitle>
          <DialogClose
            aria-label={t('round.close')}
            className={cn(buttonVariants({ variant: 'secondary' }), 'size-11 shrink-0 p-0')}
          >
            <svg aria-hidden="true" viewBox="0 0 16 16" className="size-4 stroke-text" strokeWidth="1.75">
              <path d="M3 3l10 10M13 3 3 13" />
            </svg>
          </DialogClose>
        </div>
        {detail ? (
          <div className="flex flex-col gap-3 p-3 sm:gap-4 sm:px-5 sm:py-4">
            <Teams detail={detail} economic={economic} {...context} />
            {!economic && <RoundEvidence round={round} />}
            <KillFeed detail={detail} />
            {economic && <Plant detail={detail} />}
            <Result detail={detail} {...context} />
          </div>
        ) : (
          <div className="p-5">{error || data ? <LoadFailed onRetry={retry} /> : <Loading />}</div>
        )}
      </DialogContent>
    </Dialog>
  )
}

type DetailProps = ReportContext & { detail: RoundDetail }

function Teams({ detail, focus, focusName, opponent, opponentName, economic }: DetailProps & { economic: boolean }) {
  const { t } = useTranslation()
  const { teams } = detail
  const order = teams[focus].side === 'CT' ? [focus, opponent] : [opponent, focus]
  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-7">
      {order.map((id) => {
        const team = teams[id]
        return (
          <section key={id} className="flex min-w-0 flex-col gap-1 sm:gap-2">
            <div className="flex flex-col gap-1.5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
              <h3 className="flex min-w-0 items-center gap-1.5 text-aux wrap-anywhere">
                <SideTag side={team.side} />
                {id === focus ? focusName : opponentName}
              </h3>
              <span className="flex flex-wrap items-center justify-between gap-x-1.5 gap-y-1 font-mono text-label sm:text-aux">
                <BuyTag buy={team.buy} />
                <span><span className="sr-only">{t('round.teamValue')}</span>{money(team.equipment_total)}</span>
              </span>
            </div>
            {economic && (
              <dl className="flex flex-col gap-1 text-aux">
                <div className="flex flex-wrap justify-between gap-x-1">
                  <dt className="text-text-3">{t('round.averageValue')}</dt><dd className="font-mono">{money(team.equipment)}</dd>
                </div>
                <div className="flex flex-wrap justify-between gap-x-1">
                  <dt className="text-text-3">{t('round.moneyLeft')}</dt><dd className="font-mono">{money(team.money)}</dd>
                </div>
              </dl>
            )}
          </section>
        )
      })}
    </div>
  )
}

function Plant({ detail }: { detail: RoundDetail }) {
  const { t } = useTranslation()
  const { plant_recorded, plant_seconds, plant_estimated, bomb_site } = detail
  const planted = bomb_site || plant_seconds != null
  return (
    <div className="flex flex-wrap justify-between gap-1 text-aux">
      <span>
        {t('round.site')} · {bomb_site ?? t(plant_recorded && !planted ? 'round.noPlant' : 'map.missing')}
      </span>
      {planted && (
        <span>
          {t('round.plantTime')} · <span className="font-mono">{plant_seconds == null ? t('map.missing') : eventClock(plant_seconds)}</span>
          {plant_estimated && ` · ${t('round.estimated')}`}
        </span>
      )}
    </div>
  )
}

function Result({ detail, focus, focusName, opponentName }: DetailProps) {
  const { t } = useTranslation()
  const { winner, teams, win_reason, end_seconds } = detail
  const side = winner && teams[winner].side
  const team = winner === focus ? focusName : opponentName
  return (
    <section className={cn(
      'flex items-center gap-2 border-l-3 bg-raised px-3 py-2.5 text-aux sm:gap-4',
      !side ? 'border-border-strong' : side === 'CT' ? 'border-side-ct' : 'border-side-t',
    )}>
      <h3 className="shrink-0 font-semibold">{t('round.result')}</h3>
      <div className="flex min-w-0 grow flex-col gap-x-3 gap-y-1 wrap-anywhere sm:flex-row sm:flex-wrap sm:items-center">
        <strong className={cn('font-display text-lead leading-tight font-semibold', side && (side === 'CT' ? 'text-side-ct' : 'text-side-t'))}>
          {side ? t('round.winner', { team, side }) : win_reason === 'round_draw' ? '—' : t('outcome.unknown')}
        </strong>
        <span className="text-text-2">{t(`reason.${win_reason ?? 'unknown'}`)}</span>
      </div>
      <span className="shrink-0 font-mono text-label text-text-2">
        {end_seconds == null ? t('map.missing') : eventClock(end_seconds)}
      </span>
    </section>
  )
}
