import { useRef, type RefObject } from 'react'
import { switchLocale } from '@/i18n'
import type { Target } from './RoundViewer'
import { useTranslation } from 'react-i18next'

import { LoadFailed, Loading } from '@/components/Page'
import { Dialog, DialogClose, DialogContent, DialogTitle } from '@/components/ui/dialog'
import type { RoundDetail } from '@/lib/api'
import { eventClock, money, roundTag } from '@/lib/format'
import { roundData } from '@/lib/routes'
import { useApi } from '@/lib/useApi'

import { KillFeed } from './KillFeed'
import { BuyName } from './ReportBuy'
import type { EvidenceSource, ReportContext } from './ReportPage'
import { outcome } from './results'
import { RoundEvidence } from './RoundEvidence'
import { plantLabels } from './timing'
import './round-dialog.css'

export type PanelState = { y: number; index: number; detail?: RoundDetail }

type RoundDialogProps = ReportContext & {
  source?: EvidenceSource
  round: number
  opener: HTMLElement
  onClose: () => void
  watch: (target?: Target) => void
  position: RefObject<PanelState>
}

export function RoundDialog({ round, opener, source, onClose, watch, position, ...context }: RoundDialogProps) {
  const { t, i18n } = useTranslation()
  const zh = i18n.language === 'zh'
  const panel = useRef<HTMLDivElement>(null)
  const { report, focus, focusName } = context
  // 经济入口不携带地图或选手来源。打开后不跟随背景标签变化。
  const economic = source === undefined
  const { data, error, retry } = useApi<RoundDetail>(roundData(report.id, round))
  // 返回时先恢复原有内容，避免网络响应晚于焦点还原而把滚动位置截成 0。
  const saved = position.current.detail
  const detail = data?.round === round ? data : !error && saved?.round === round ? saved : null
  function play(target: Target | undefined, button: HTMLButtonElement) {
    const node = panel.current
    if (node) position.current = {
      y: node.scrollTop,
      index: Array.from(node.querySelectorAll('button')).indexOf(button),
      detail: detail ?? undefined,
    }
    watch(target)
  }
  const summary = report.rounds.find((item) => item.round === round)!
  const result = outcome(detail ?? summary, focus)
  const side = summary.teams[focus].side
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        className="report-theme rd-modal"
        ref={panel}
        aria-describedby={undefined}
        onOpenAutoFocus={(event) => {
          event.preventDefault()
          requestAnimationFrame(() => {
            const node = panel.current
            if (!node) return
            node.scrollTop = position.current.y
            node.querySelectorAll('button')[Math.max(0, position.current.index)]?.focus({ preventScroll: true })
          })
        }}
        onCloseAutoFocus={(event) => {
          // Safari 点按钮时不会自动聚焦，显式回到原入口且不移动背景。
          event.preventDefault()
          if (!document.querySelector('dialog[open]')) opener.focus({ preventScroll: true })
        }}
      >
        <div className="rd-top">
          <div className="rd-header">
            <DialogTitle>
              <strong>{roundTag(round)}</strong>
              <b data-side={side}>{focusName} · {t(`outcome.${result}`)}</b>
              {detail && <span className="rd-score">
                <span className="sr-only">{t('round.score')}</span>
                A {detail.score.A} : {detail.score.B} B
              </span>}
            </DialogTitle>
            <button onClick={() => switchLocale(zh ? 'en' : 'zh')}>{zh ? 'EN' : '中文'}</button>
            <DialogClose aria-label={t('round.close')} className="rd-close">×</DialogClose>
          </div>
          <div className="rd-tabs">
            <b aria-current="page">{zh ? '回合数据' : 'Round data'}</b>
            <button type="button" onClick={(event) => play(undefined, event.currentTarget)}>
              <span aria-hidden="true">▶　</span>{zh ? '2D 回放' : '2D replay'}
            </button>
            <span>{economic ? (zh ? '双方经济' : 'Economy') : (zh ? '双方站位与路线' : 'Positions & routes')}</span>
          </div>
        </div>
        {detail ? (
          <>
            <div className="rd-teams">
              <Teams detail={detail} economic={economic} {...context} />
              {economic ? <Plant detail={detail} /> : <RoundEvidence round={round} />}
            </div>
            <KillFeed detail={detail} watch={play} />
            <Result detail={detail} {...context} />
          </>
        ) : (
          <div className="p-5">{error || data ? <LoadFailed onRetry={retry} /> : <Loading />}</div>
        )}
      </DialogContent>
    </Dialog>
  )
}

type DetailProps = ReportContext & { detail: RoundDetail }

function Teams({ detail, focus, focusName, opponent, opponentName, economic }: DetailProps & { economic: boolean }) {
  const { t, i18n } = useTranslation()
  const { teams } = detail
  const order = teams[focus].side === 'CT' ? [focus, opponent] : [opponent, focus]
  const zh = i18n.language === 'zh'
  return <div className="rd-columns">
    {order.map(id => {
      const team = teams[id]
      return <section key={id}>
        <div className="rd-summary">
          <h3 data-side={team.side}><span>{team.side}</span>{id === focus ? focusName : opponentName}</h3>
          <span><BuyName value={team.buy}/></span>
          <span className="rd-money"><span className="sr-only">{t('round.teamValue')}</span>{money(team.equipment_total)}</span>
        </div>
        {economic && <dl>
          <div className="rd-line"><dt>{zh ? '人均装备' : 'Avg. gear'}</dt><dd>{money(team.equipment)}</dd></div>
          <div className="rd-line"><dt>{zh ? '人均剩余' : 'Avg. cash'}</dt><dd>{money(team.money)}</dd></div>
        </dl>}
      </section>
    })}
  </div>
}

function Plant({ detail }: { detail: RoundDetail }) {
  const { t, i18n } = useTranslation()
  const { site, time, marker } = plantLabels(detail, t)
  return <dl className="rd-info">
    <dt data-side="T">{i18n.language === 'zh' ? '下包' : 'Plant'}</dt>
    <dd>
      <span className="sr-only">{t('round.site')}</span>{site}
      {time !== null && <> · <span className="sr-only">{t('round.plantTime')}</span>
        <span className="whitespace-nowrap">{time}</span>{marker && ` · ${marker}`}</>}
    </dd>
  </dl>
}

function Result({ detail, focus, focusName, opponentName }: DetailProps) {
  const { t } = useTranslation()
  const { winner, teams, win_reason, end_seconds } = detail
  const side = winner && teams[winner].side
  const team = winner === focus ? focusName : opponentName
  return <section className="rd-end">
    <h3 className="sr-only">{t('round.result')}</h3>
    <b data-side={side}>{side ? t('round.winner', { team, side }) : win_reason === 'round_draw' ? '—' : t('outcome.unknown')}</b>
    <span>{t(`reason.${win_reason ?? 'unknown'}`)}</span>
    <span className="rd-money">{end_seconds == null ? t('map.missing') : eventClock(end_seconds)}</span>
  </section>
}
