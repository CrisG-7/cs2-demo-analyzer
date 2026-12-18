import { useTranslation } from 'react-i18next'
import { BuyTag } from '@/components/BuyTag'
import { money, roundTag } from '@/lib/format'
import type { Report, Team } from '@/lib/api'
import { pushGroups, routeGroups, routePath, sample } from './positions/model'
import { useLabel, useRouteName } from './positions/shared'
import { useReport } from './ReportPage'
import { ReportHint } from './ReportHint'
import { outcome } from './results'

function afterPistol(report: Report, opponent: Team) {
  const rounds = new Map(report.rounds.map((r) => [r.round, r]))
  return report.sections.flatMap(({ rounds: numbers }) => numbers.flatMap((n, i) => {
    const r = rounds.get(n)
    if (!r?.pistol || r.winner !== opponent) return []
    return [{ round: n, next: numbers[i + 1] === n + 1 ? rounds.get(n + 1) : undefined }]
  }))
}

function Stats({ categories }: { categories: [string, number][] }) {
  return <div className="mt-auto grid gap-2 pt-2">
    <div className="flex h-1.5 gap-0.5" aria-hidden="true">{categories.map(([key, count], i) => count ?
      <i key={key} style={{ flex: count, background: 'currentColor', opacity: [1, .6, .35, .2, .12][i] }} /> : null)}</div>
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-aux text-text-2">{categories.map(([key, count]) =>
      <span key={key}>{key} <b className="font-mono text-text">{count}</b></span>)}</div>
  </div>
}

export function QuickView() {
  const { t, i18n } = useTranslation()
  const zh = i18n.language === 'zh'
  const { report, focus, opponent, focusName, openTab, openPlayer } = useReport()
  const name = useRouteName()
  const label = useLabel()
  const missing = t('map.missing')
  const tactics = (side: 'CT' | 'T') => report.advanced.unavailable ? [] :
    sample(report, opponent, { side, buy: 'all', pace: true }).rows
  const attacks = tactics('T')
  const defense = tactics('CT')
  const totals = (site: Team) => attacks.filter((r) => r.entry.site === site).length
  const routes = routeGroups(attacks).filter(({ rows }) => routePath(rows[0].entry))
  const main = routes.filter((g) => g.rows.length === routes[0]?.rows.length)
  const pressure = pushGroups(defense, [], 'team').groups
  const zones = pressure.filter((g) => g.rows.length === pressure[0]?.rows.length)
  const lost = afterPistol(report, opponent)
  const first = Math.max(0, ...report.players.map((p) => p.kills ?? 0))
  const complete = report.players.length && report.players.every((p) => p.kills !== null)
  const leaders = report.players.filter((p) => first && p.kills === first)
  const tCounts: [string, number][] = [[zh ? '进攻 A' : 'A hits', totals('A')], [zh ? '进攻 B' : 'B hits', totals('B')],
    [t('map.no_entry'), attacks.filter((r) => r.entry.reason === 'no_entry').length]]
  for (const key of ['unknownSite', 'missing']) {
    const n = attacks.filter(({ entry: e }) => key === 'missing' ? e.reason === 'missing'
      : !e.site && e.reason !== 'missing' && e.reason !== 'no_entry').length
    if (n) tCounts.push([key === 'missing' ? missing : t('map.unknownSite'), n])
  }
  const ctCounts: [string, number][] = (['team', 'solo', 'none', 'missing'] as const).map((key, i) =>
    [[t('map.hasTeam'), t('map.onlySolo'), t('map.noPush'), missing][i], defense.filter((r) => r.push.reason === key).length])
  if (!ctCounts[3][1]) ctCounts.pop()
  const empty = report.advanced.unavailable ? missing : t('map.noSide')
  const rounds = (n: number) => t('map.rounds', { count: n })
  return <>
    <ReportHint name="overview" text={zh ? '点速览卡片查依据，点时间线看回放，点逐局表的局号看数据。' : 'Explore a card, play a round on the timeline, or open stats from the round table.'}
      help={zh ? '攻方按首次进点统计。防守同一局只计一次，团队前压优先。首杀按整场统计。' : 'Attacks use first entries. Each CT round counts once, with team pushes first. Opening kills cover the whole match.'} />
    <section className="grid min-w-0 gap-2">
      <h2 className="font-display text-section font-semibold">{zh ? '本场速览' : 'At a glance'} <small className="ml-2 text-aux font-normal text-text-3">{focusName}</small></h2>
      <div className="brief-grid">
        <article className="brief-card text-side-t">
          <div className="brief-title"><b>T　{zh ? '进攻' : 'Attack'} · {rounds(attacks.length)}</b>
            <button type="button" onClick={(e) => openTab('positions', e.currentTarget, { filters: { side: 'T', pace: true, buy: 'all' } })}>
              {zh ? '看进攻路线' : 'View routes'} ↗</button></div>
          {main.map(({ key, rows }) => <strong key={key}>{name(rows[0].entry, 'group')}
            <small>{rows.length} / {totals(rows[0].entry.site!)}</small></strong>)}
          {!main.length && <strong>{attacks.length ? (zh ? '暂无可识别路线' : 'No identified routes') : empty}</strong>}
          {!!attacks.length && <Stats categories={tCounts} />}
        </article>
        <article className="brief-card text-side-ct">
          <div className="brief-title"><b>CT　{zh ? '防守' : 'Defense'} · {rounds(defense.length)}</b></div>
          {(zones.length ? zones : [{key: '', rows: []}]).map(({ key, rows }) =>
            <button type="button" key={key} className="brief-zone" onClick={(e) => openTab('positions', e.currentTarget,
              { filters: { side: 'CT', pace: true, buy: 'all' }, pushZone: key || undefined })}>
              <strong>{key ? label(key) : !defense.length ? empty : ctCounts[3]?.[1] ? missing : (zh ? '无团队前压' : 'No team pushes')}
                <small>{rows.map((r) => roundTag(r.round)).join(' · ')}</small></strong>
              <span>{zh ? '看前压分布' : 'View pushes'} ↗</span>
            </button>)}
          {!!defense.length && <Stats categories={ctCounts} />}
        </article>
        <article className="brief-card">
          <div className="brief-title"><b>{zh ? '输掉手枪局后' : 'After losing the pistol'}</b>
            <button type="button" onClick={(e) => openTab('economy', e.currentTarget)}>{zh ? '看经济决策' : 'View economy'} ↗</button></div>
          {!lost.length && <strong>{!report.pistols.length || report.pistols.some((p) => !p.winner) ? missing :
            zh ? '未输掉手枪局' : 'No pistol losses'}</strong>}
          {lost.map(({ round, next }) => next ? <div key={round}>
            <strong>{roundTag(next.round)}　<BuyTag buy={next.teams[focus].buy} />
              <small>{t(`outcome.${outcome(next, focus)}`)}</small></strong>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-aux text-text-2">
              {zh ? '人均装备' : 'Avg. gear'} <b className="font-mono">{money(next.teams[focus].equipment)}</b>
              <span>vs</span><BuyTag buy={next.teams[opponent].buy} /><b className="font-mono">{money(next.teams[opponent].equipment)}</b>
            </div>
          </div> : <p key={round}>{roundTag(round)} · {zh ? '本段无后续局' : 'No following round in this half'}</p>)}
        </article>
        <article className="brief-card">
          <div className="brief-title"><b>{zh ? '队内首杀榜' : 'Opening kills'}</b><span>{zh ? '选人看详情' : 'Pick a player'}</span></div>
          <strong>{!complete ? missing : first + (zh ? ' 次首杀' : ' opening kills')}
            {complete && leaders.length > 1 && <small>{zh ? '并列第一' : 'Tied for first'}</small>}</strong>
          {!!complete && <div className="flex flex-wrap gap-2">{leaders.map((p) => <button type="button" key={p.id}
            className="min-h-11 border border-border-strong px-3 text-left font-display font-semibold wrap-anywhere hover:border-brand"
            onClick={(e) => openPlayer(p.id, e.currentTarget)}>{p.name} ↗</button>)}</div>}
        </article>
      </div>
    </section>
  </>
}
