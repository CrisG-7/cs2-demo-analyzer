import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { LoadFailed, Loading } from '@/components/Page'
import { SectionLabel } from '@/components/SectionLabel'
import { StatusIcon } from '@/components/StatusIcon'
import type { RecentItem } from '@/lib/api'
import { dateTime, mapTitle } from '@/lib/format'
import * as routes from '@/lib/routes'
import { useApi } from '@/lib/useApi'
import { useIsPhone } from '@/lib/useIsPhone'
import { useTeamName } from '@/lib/useTeamName'
import { cn } from '@/lib/utils'

const STATUS = {
  awaiting_team: { icon: 'attention', color: 'text-warning' },
  analyzing: { icon: 'running', color: 'text-text-2' },
  ready: { icon: 'done', color: 'text-success' },
  failed: { icon: 'failed', color: 'text-danger' },
} as const

type Items = { items: RecentItem[] }

// 还有没处理完的，每 2 秒更新一次状态。
const pollWhileAnalyzing = ({ items }: Items) => (items.some((item) => item.status === 'analyzing') ? 2000 : null)

export function RecentAnalyses() {
  const { t } = useTranslation()
  const isPhone = useIsPhone()
  const { data, error, retry } = useApi<Items>('/api/matches', pollWhileAnalyzing)

  return (
    <section aria-labelledby="recent-title" className="flex flex-col gap-2.5 md:gap-3">
      <h2 id="recent-title" className="leading-none">
        <SectionLabel>{t('recent.title')}</SectionLabel>
      </h2>
      {error ? (
        <LoadFailed onRetry={retry} />
      ) : data === null ? (
        <Loading />
      ) : data.items.length === 0 ? (
        <Empty />
      ) : isPhone ? (
        <Cards items={data.items} />
      ) : (
        <Table items={data.items} />
      )}
    </section>
  )
}

function Empty() {
  const { t } = useTranslation()
  return (
    <div className="flex flex-wrap items-center gap-5 border border-border bg-panel px-6 py-8">
      <svg aria-hidden="true" viewBox="0 0 96 56" className="h-14 w-24 fill-none stroke-border-strong" strokeWidth="1">
        <path d="M4 8h36v20H4zM40 18h24v30H40zM64 8h28v24H64z" />
        <g className="fill-border-strong font-display" stroke="none" fontSize="10">
          <text x="16" y="22">
            A
          </text>
          <text x="74" y="24">
            B
          </text>
        </g>
      </svg>
      <p className="min-w-0 flex-[1_1_200px] text-text-2">{t('recent.empty')}</p>
    </div>
  )
}

// 一条记录要显示的文字和去向。
function useItemText() {
  const { t, i18n } = useTranslation()
  const teamName = useTeamName()
  return (item: RecentItem) => {
    const hasTeams = item.teams.A !== undefined
    const { id, focus, status, failure } = item
    return {
      // 还没读出地图时用文件名，免得几条失败的记录分不清
      title: item.map ? mapTitle(item.map) : item.filename,
      teams: hasTeams ? t('common.vs', { a: teamName(item.teams, 'A'), b: teamName(item.teams, 'B') }) : '—',
      focus: focus ? teamName(item.teams, focus) : status === 'failed' ? '—' : t('recent.notChosen'),
      status: failure ? t('recent.failed', { reason: t(`recent.reason.${failure}`) }) : t(`recent.${status}`),
      time: dateTime(item.uploaded_at, i18n.language),
      href: focus
        ? status === 'ready'
          ? routes.report(id, focus)
          : routes.analysisProgress(id, focus)
        : status === 'failed'
          ? routes.rosterProgress(id)
          : routes.chooseTeam(id),
    }
  }
}

function Status({ item, text, className }: { item: RecentItem; text: string; className?: string }) {
  const { icon, color } = STATUS[item.status]
  return (
    <span className={cn('inline-flex items-center gap-1.5', color, className)}>
      <StatusIcon name={icon} />
      {text}
    </span>
  )
}

const rowKey = (item: RecentItem) => `${item.id}-${item.focus}`
const titleClass = (item: RecentItem) =>
  item.map ? 'font-display text-name font-semibold tracking-[0.04em]' : 'font-mono text-label wrap-anywhere'

function Table({ items }: { items: RecentItem[] }) {
  const { t } = useTranslation()
  const itemText = useItemText()
  return (
    <div className="overflow-x-auto border border-border bg-panel">
      <table className="w-full min-w-180 border-collapse">
        <thead>
          <tr className="text-left font-mono text-label-sm text-text-3 *:border-b *:border-border *:px-4 *:py-3 *:font-normal en:tracking-label">
            <th scope="col">{t('recent.map')}</th>
            <th scope="col">{t('recent.match')}</th>
            <th scope="col">{t('recent.focus')}</th>
            <th scope="col">{t('recent.status')}</th>
            <th scope="col" className="text-right">
              {t('recent.uploaded')}
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const text = itemText(item)
            return (
              <tr key={rowKey(item)} className="*:border-b *:border-border *:px-4 *:py-3 last:*:border-b-0">
                <td className="max-w-50">
                  <Link to={text.href} className={cn('hover:text-accent', titleClass(item))}>
                    {text.title}
                  </Link>
                </td>
                <td className="wrap-anywhere">{text.teams}</td>
                <td className="wrap-anywhere text-text-2">{text.focus}</td>
                <td>
                  <Status item={item} text={text.status} />
                </td>
                <td className="text-right font-mono text-label whitespace-nowrap text-text-2">{text.time}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function Cards({ items }: { items: RecentItem[] }) {
  const { t } = useTranslation()
  const itemText = useItemText()
  return (
    <ul className="flex flex-col gap-2">
      {items.map((item) => {
        const text = itemText(item)
        return (
          <li key={rowKey(item)}>
            <Link to={text.href} className="flex flex-col gap-1 border border-border bg-panel px-3.5 py-3 hover:bg-raised">
              <span className="flex items-baseline justify-between gap-2">
                <span className={cn('min-w-0', titleClass(item))}>{text.title}</span>
                <span className="shrink-0 font-mono text-label text-text-3">{text.time}</span>
              </span>
              <span className="text-aux wrap-anywhere text-text-2">
                {text.teams}
                {item.focus && ` · ${t('common.scouting', { name: text.focus })}`}
              </span>
              <Status item={item} text={text.status} className="text-aux" />
            </Link>
          </li>
        )
      })}
    </ul>
  )
}
