import { useState } from 'react'
import { SideTag } from '@/components/SideTag'
import { money, roundTag } from '@/lib/format'
import { ReportHint } from './ReportHint'
import { ReplayButton } from './ReplayButton'
import { useTranslation } from 'react-i18next'

import { BuyTag } from '@/components/BuyTag'
import type { Decision, Report } from '@/lib/api'
import { useIsPhone } from '@/lib/useIsPhone'

import { Panel, PanelTitle } from './Panel'
import { outcome } from './results'
import { type ReportContext, useReport } from './ReportPage'
import { RoundLinks } from './RoundButton'

export function EconomyTab() {
  const context = useReport()
  const zh = useTranslation().i18n.language === 'zh'
  return (
    <>
      <ReportHint name="economy" text={zh ? '点局号或关键局行看经济，点播放键从当局开局回看。金额为人均值。' : 'Select a round for economy details or play it from the start. Values are per player.'}
        help={zh ? '依次精选强起或 eco 翻盘、失利后转 eco、买前人均 $2,500–$3,500 时的强起或半起。连 eco 只回看转 eco 前的失利局。' : 'Priorities are force or eco upsets, losses before an eco, then force or half buys with $2,500–$3,500 available. Consecutive ecos count once.'} />
      <Buys {...context} />
      <KeyRounds {...context} />
    </>
  )
}

const NOTE_CLASS = 'border-t border-border px-4 py-3 text-aux wrap-anywhere text-text-3'
const TABLE_BOX_CLASS = 'overflow-x-auto'
const HEAD_ROW_CLASS =
  'text-left font-mono text-label-sm wrap-anywhere text-text-3 *:border-b *:border-border *:px-3.5 *:py-2.5 *:font-normal en:tracking-label'
const ROW_CLASS = 'align-middle *:border-b *:border-border *:px-3.5 *:py-3 last:*:border-b-0'
const RESULT_CLASS = 'font-display text-num leading-[1.1] font-semibold whitespace-nowrap'

// ---------------------------------------------------------------------------
// 他们怎么起
// ---------------------------------------------------------------------------

function Buys(context: ReportContext) {
  const { t } = useTranslation()
  const isPhone = useIsPhone()
  return (
    <Panel>
      <PanelTitle>{t('economy.buysTitle')}</PanelTitle>
      {isPhone ? <BuyList {...context} /> : <BuyTable {...context} />}
      <p className={NOTE_CLASS}>
        {isPhone ? t('economy.phoneNote', { name: context.focusName }) : t('economy.fullNote')}
      </p>
    </Panel>
  )
}

type Buy = Report['buys'][number]

const winLoss = ({ wins, losses }: Buy) => `${wins} / ${losses}`

function BuyTable({ report }: ReportContext) {
  const { t } = useTranslation()
  return (
    <div className={TABLE_BOX_CLASS}>
      <table className="w-full min-w-160 border-collapse">
        <thead>
          <tr className={HEAD_ROW_CLASS}>
            <th scope="col">{t('economy.buyType')}</th>
            <th scope="col" className="text-right">
              {t('economy.times')}
            </th>
            <th scope="col" className="text-right whitespace-nowrap">
              {t('economy.winLoss')}
            </th>
            <th scope="col">{t('economy.round')}</th>
          </tr>
        </thead>
        <tbody>
          {report.buys.map((item) => (
            <tr key={item.buy} className={ROW_CLASS}>
              <td>
                <BuyTag buy={item.buy} />
              </td>
              <td className="text-right font-mono text-aux">{item.rounds.length}</td>
              <td className="text-right">
                <span className={RESULT_CLASS}>{winLoss(item)}</span>
              </td>
              <td>
                <RoundLinks rounds={item.rounds} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function BuyList({ report }: ReportContext) {
  const { t } = useTranslation()
  return (
    <ul>
      {report.buys.map((item) => (
        <li key={item.buy} className="flex flex-col gap-2 border-b border-border px-3.5 py-3 last:border-b-0">
          <span className="flex items-center justify-between gap-2.5">
            <BuyTag buy={item.buy} />
            <span className="inline-flex items-baseline gap-2.5">
              <span className="text-label text-text-3">{t('economy.count', { count: item.rounds.length })}</span>
              <span className={RESULT_CLASS}>{winLoss(item)}</span>
            </span>
          </span>
          <RoundLinks rounds={item.rounds} />
        </li>
      ))}
    </ul>
  )
}

// ---------------------------------------------------------------------------
// 关键经济局
// ---------------------------------------------------------------------------

function KeyRounds({ report, focus, opponent, openRound, focusName, opponentName, reupload }: ReportContext) {
  const { t, i18n } = useTranslation()
  const zh = i18n.language === 'zh'
  const [all, showAll] = useState(false)
  const segments = report.segments
  const visible = all ? segments : segments.filter((s) => s.featured)
  const tooMany = segments.length > 3

  function reasons(k: Decision) {
    const info: string[] = []
    if (k.upset) {
      const winner = k.upset === focus ? focusName : opponentName
      const difference = k.gap == null ? '' : (zh ? '，人均装备差 ' : ' · gear gap ') + money(k.gap)
      info.push(winner + (zh ? ' 翻盘' : ' upset') + difference)
    }
    if (k.eco_end) {
      const first = roundTag(k.round + 1)
      const n = k.eco_end - k.round
      const gear = report.rounds.find((r) => r.round === k.round + 1)?.teams[focus].equipment
      const label = n === 1 ? first + (zh ? ' 转 eco' : ' eco next') :
        first + '–' + roundTag(k.eco_end).slice(1) + (zh ? ' 连续 ' + n + ' 局 eco' : ' · ' + n + ' straight ecos')
      info.push(n === 1 && gear != null ? label + (zh ? ' · 人均装备 ' : ' · gear ') + money(gear) : label)
    }
    if (k.cash != null) {
      info.push((zh ? '买前人均 ' : 'Before buy ') + money(k.cash) + (zh ? ' · 买后人均余款 ' : ' · left ') + money(k.left ?? null))
    }
    return info
  }

  return <Panel>
    <PanelTitle note={<span className="inline-flex flex-wrap items-center gap-3">
      {tooMany && !all ? (zh ? '精选 3 段' : 'Top 3') : zh ? '共 ' + segments.length + ' 段' : segments.length + ' sequences'}
      {tooMany && <button type="button" className="report-link" aria-expanded={all} onClick={() => showAll(!all)}>
        {all ? (zh ? '收起' : 'Show less') : zh ? '查看全部 ' + segments.length + ' 段' : 'View all ' + segments.length + ' sequences'}
      </button>}
    </span>}>{t('economy.keyTitle')}</PanelTitle>
    {!segments.length && <p className="p-4 text-text-2">{zh ? '没有符合条件的关键经济局' : 'No qualifying economy rounds'}</p>}
    <div className="grid gap-3 px-3 py-3 sm:px-4">
      {visible.map((segment) => <article key={segment.rows[0].round} className="economic-sequence">
        {segment.rows.map((key) => {
          const r = report.rounds.find((r) => r.round === key.round)!
          const team = r.teams[focus]
          const result = outcome(r, focus)
          return <div className="flex" key={key.round}>
            <button type="button" className="decision" aria-haspopup="dialog" onClick={(e) => openRound(key.round, e.currentTarget)}>
              <span className="flex flex-wrap items-center gap-2">
                <b className="font-mono whitespace-nowrap">{roundTag(key.round)}</b>
                <SideTag side={team.side} />
                <b className={result === 'won' ? 'text-success' : result === 'lost' ? 'text-danger' : ''}>{t(`outcome.${result}`)}</b>
              </span>
              <span className="flex flex-wrap gap-x-4 gap-y-1">
                {[focus, opponent].map((id) => <span key={id} className="inline-flex min-w-0 flex-wrap items-center gap-1.5">
                  <span className="text-label text-text-3 wrap-anywhere">{id === focus ? focusName : opponentName}</span>
                  <BuyTag buy={r.teams[id].buy}/><b className="font-mono whitespace-nowrap">{money(r.teams[id].equipment)}</b>
                </span>)}
              </span>
              <span className="grid min-w-0 gap-1">{reasons(key).map((line) =>
                <span className="text-text-2" key={line}>{line}</span>)}</span>
            </button>
            <ReplayButton round={key.round} economic />
          </div>
        })}
      </article>)}
    </div>
    {!!report.cash_missing.length && <div className={NOTE_CLASS}>
      {zh ? '买前现金未记录，以下回合无法判定购买决策' : 'Pre-buy cash unavailable for these decisions'} · {report.cash_missing.map(roundTag).join(' · ')}
      {report.id !== 'example' && <button type="button" onClick={reupload} className="report-link ml-2">
        {zh ? '重新上传原 demo' : 'Re-upload original demo'}
      </button>}
    </div>}
  </Panel>
}
