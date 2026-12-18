import { useTranslation } from 'react-i18next'
import { BuyName } from './ReportBuy'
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
  return <span className="brief-stats">
    <span className="brief-strip" aria-hidden="true">
      {categories.flatMap(([key, count], i) => Array.from({ length: count }, (_, n) =>
        <i data-level={i} key={key + n}/>))}
    </span>
    <span className="brief-legend">{categories.map(([key, count], i) =>
      <span key={key}><i data-level={i}/>{key} <b>{count}</b></span>)}</span>
  </span>
}

function SymbolIcon({ wallet = false }: { wallet?: boolean }) {
  return <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={wallet ? 'M4 6h14v3M4 6a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h17V9H5a1.5 1.5 0 0 1 0-3l11-3v3M21 12h-5v5h5' :
      'M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0M2 12h5m10 0h5M12 2v5m0 10v5M12 12h.1'}/>
  </svg>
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
  const tCounts: [string, number][] = [[zh ? '进攻 A' : 'Attack A', totals('A')], [zh ? '进攻 B' : 'Attack B', totals('B')],
    [t('map.no_entry'), attacks.filter((r) => r.entry.reason === 'no_entry').length]]
  for (const key of ['unknownSite', 'missing']) {
    const n = attacks.filter(({ entry: e }) => key === 'missing' ? e.reason === 'missing'
      : !e.site && e.reason !== 'missing' && e.reason !== 'no_entry').length
    if (n) tCounts.push([key === 'missing' ? missing : t('map.unknownSite'), n])
  }
  const ctCounts: [string, number][] = (['team', 'solo', 'none', 'missing'] as const).map((key, i) =>
    [[zh ? '团队' : 'Team', zh ? '仅单人' : 'Solo only', zh ? '无前压' : 'None', missing][i], defense.filter((r) => r.push.reason === key).length])
  if (!ctCounts[3][1]) ctCounts.pop()
  const empty = report.advanced.unavailable ? missing : t('map.noSide')
  const rounds = (n: number) => t('map.rounds', { count: n })
  function pushes(opener: HTMLElement, zone?: string) {
    openTab('positions', opener, { filters: { side: 'CT', pace: true, buy: 'all' }, pushZone: zone })
  }
  return <>
    <ReportHint name="overview" text={zh ? '点时间线回看当局，点逐局表的局号看数据。' :
      'Select a round on the timeline for a replay or a round number in the table for its stats.'}
      help={zh ? '攻方按首次进点统计。防守同一局只计一次，团队前压优先。首杀按整场统计。' :
        'Attacks use first entries. Each CT round counts once, with team pushes first. Opening kills cover the whole match.'} />
    <section className="brief">
      <h2>{zh ? '本场速览' : 'At a glance'} <small>{focusName}</small></h2>
      <div className="brief-grid">
        <article className="brief-card" data-side="T">
          <div className="brief-title"><b><em>T</em>{zh ? '进攻' : 'Attack'} · {rounds(attacks.length)}</b>
            <button onClick={e => openTab('positions', e.currentTarget, { filters: { side: 'T', pace: true, buy: 'all' } })}>
              {zh ? '看进攻路线' : 'View routes'} ↗</button></div>
          {main.map(({ key, rows }) => {
            const site = rows[0].entry.site!
            const n = totals(site)
            return <strong key={key}>{name(rows[0].entry, 'group')}
              <small>{zh ? `进攻 ${site} 的 ${n} 局中占 ${rows.length} 局` : `${rows.length} of ${n} attacks on ${site}`}</small>
            </strong>
          })}
          {!main.length && <strong>{!attacks.length ? empty : attacks.every(r => r.entry.reason === 'missing') ? missing :
            zh ? '暂无可识别路线' : 'No identified routes'}</strong>}
          {!!attacks.length && <Stats categories={tCounts} />}
        </article>
        <article className="brief-card" data-side="CT">
          <div className="brief-title"><b><em>CT</em>{zh ? '防守' : 'Defense'} · {rounds(defense.length)}</b>
            <button onClick={e => pushes(e.currentTarget, zones.length > 1 ? 'team' : zones[0]?.key)}>
              {zh ? '看前压分布' : 'View pushes'} ↗</button></div>
          {!zones.length && <strong>{!defense.length ? empty : ctCounts[3]?.[1] ? missing :
            ctCounts[1][1] ? (zh ? '仅有单人前压' : 'Solo pushes only') : (zh ? '无前压' : 'No pushes')}</strong>}
          {zones.map(({ key, rows }) => {
            const info = <strong>{zh ? label(key) + '团队前压 ' + rows.length + ' 局' :
              rows.length + (rows.length === 1 ? ' team push in ' : ' team pushes in ') + label(key)}
              <small>{rows.map(r => roundTag(r.round)).join(' · ')}</small></strong>
            return zones.length === 1 ? <div key={key}>{info}</div> :
              <button key={key} className="brief-zone" onClick={e => pushes(e.currentTarget, key)}>{info}</button>
          })}
          {!!defense.length && <Stats categories={ctCounts} />}
        </article>
        <article className="brief-card">
          <div className="brief-title"><b><SymbolIcon wallet/>{zh ? '输掉手枪局后' : 'After losing the pistol'}</b>
            <button onClick={e => openTab('economy', e.currentTarget)}>{zh ? '看经济决策' : 'View economy'} ↗</button></div>
          {!lost.length && <strong>{!report.pistols.length || report.pistols.some(p => !p.winner) ? missing :
            zh ? '未输掉手枪局' : 'No pistol losses'}</strong>}
          {lost.map(({ round, next }) => {
            if (!next) return <p key={round}>{roundTag(round)} · {zh ? '本段无后续局' : 'No following round in this half'}</p>
            const result = outcome(next, focus)
            return <div key={round} className="brief-buy">
              <strong><BuyName value={next.teams[focus].buy} full/>
                <small>{result === 'won' || result === 'lost'
                  ? zh ? '下局' + t(`outcome.${result}`) : t(`outcome.${result}`) + ' the next round'
                  : t(`outcome.${result}`)}</small>
              </strong>
              <div>
                <b>{roundTag(next.round)}</b>
                <span>{zh ? '人均装备' : 'Avg. gear'} <b>{money(next.teams[focus].equipment)}</b></span>
                <span>{zh ? '对方' : 'Vs.'} <BuyName value={next.teams[opponent].buy}/> <b>{money(next.teams[opponent].equipment)}</b></span>
              </div>
            </div>
          })}
        </article>
        <article className="brief-card">
          <div className="brief-title"><b><SymbolIcon/>{zh ? '队内首杀榜' : 'Opening kills'}</b>
            {!!complete && !!leaders.length && <span>{zh ? '选人看详情' : 'Pick a player'}</span>}</div>
          <strong>{!complete ? missing : first + (zh ? ' 次首杀' : leaders.length > 1 ? ' opening kills each' :
            first === 1 ? ' opening kill' : ' opening kills')}
            {!!complete && leaders.length > 1 && <small>{zh ? '并列第一' : 'Tied for first'}</small>}</strong>
          {!!complete && !!leaders.length && <div className="brief-leaders">{leaders.map(p => <button key={p.id}
            onClick={e => openPlayer(p.id, e.currentTarget)}>{p.name} ↗</button>)}</div>}
        </article>
      </div>
    </section>
  </>
}
