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
  const { t } = useTranslation()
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
  const tCounts: [string, number][] = [
    [t('brief.attackSite', { site: 'A' }), totals('A')],
    [t('brief.attackSite', { site: 'B' }), totals('B')],
    [t('map.no_entry'), attacks.filter((r) => r.entry.reason === 'no_entry').length]]
  for (const key of ['unknownSite', 'missing']) {
    const n = attacks.filter(({ entry: e }) => key === 'missing' ? e.reason === 'missing'
      : !e.site && e.reason !== 'missing' && e.reason !== 'no_entry').length
    if (n) tCounts.push([key === 'missing' ? missing : t('map.unknownSite'), n])
  }
  const pushLabels = { team: t('map.team'), solo: t('map.onlySolo'), none: t('brief.none'), missing }
  const ctCounts: [string, number][] = (['team', 'solo', 'none', 'missing'] as const).map(key =>
    [pushLabels[key], defense.filter((r) => r.push.reason === key).length])
  if (!ctCounts[3][1]) ctCounts.pop()
  const empty = report.advanced.unavailable ? missing : t('map.noSide')
  const rounds = (n: number) => t('map.rounds', { count: n })
  function pushes(opener: HTMLElement, zone?: string) {
    openTab('positions', opener, { filters: { side: 'CT', pace: true, buy: 'all' }, pushZone: zone })
  }
  return <>
    <ReportHint name="overview" text={t('brief.overviewTip')} help={t('brief.overviewHelp')} />
    <section className="brief">
      <h2>{t('brief.title')} <small>{focusName}</small></h2>
      <div className="brief-grid">
        <article className="brief-card" data-side="T">
          <div className="brief-title"><b><em>T</em>{t('brief.attack')} · {rounds(attacks.length)}</b>
            <button onClick={e => openTab('positions', e.currentTarget, { filters: { side: 'T', pace: true, buy: 'all' } })}>
              {t('brief.viewRoutes')} ↗</button></div>
          {main.map(({ key, rows }) => {
            const site = rows[0].entry.site!
            const n = totals(site)
            return <strong key={key}>{name(rows[0].entry, 'group')}
              <small>{t('brief.routeShare', { site, total: n, rounds: rows.length })}</small>
            </strong>
          })}
          {!main.length && <strong>{!attacks.length ? empty : attacks.every(r => r.entry.reason === 'missing') ? missing :
            t('brief.noRoutes')}</strong>}
          {!!attacks.length && <Stats categories={tCounts} />}
        </article>
        <article className="brief-card" data-side="CT">
          <div className="brief-title"><b><em>CT</em>{t('brief.defense')} · {rounds(defense.length)}</b>
            <button onClick={e => pushes(e.currentTarget, zones.length > 1 ? 'team' : zones[0]?.key)}>
              {t('brief.viewPushes')} ↗</button></div>
          {!zones.length && <strong>{!defense.length ? empty : ctCounts[3]?.[1] ? missing :
            ctCounts[1][1] ? t('brief.soloOnly') : t('brief.noPushes')}</strong>}
          {zones.map(({ key, rows }) => {
            const info = <strong>{t('brief.teamPushes', { count: rows.length, zone: label(key) })}
              <small>{rows.map(r => roundTag(r.round)).join(' · ')}</small></strong>
            return zones.length === 1 ? <div key={key}>{info}</div> :
              <button key={key} className="brief-zone" onClick={e => pushes(e.currentTarget, key)}>{info}</button>
          })}
          {!!defense.length && <Stats categories={ctCounts} />}
        </article>
        <article className="brief-card">
          <div className="brief-title"><b><SymbolIcon wallet/>{t('brief.lostPistol')}</b>
            <button onClick={e => openTab('economy', e.currentTarget)}>{t('brief.viewEconomy')} ↗</button></div>
          {!lost.length && <strong>{!report.pistols.length || report.pistols.some(p => !p.winner) ? missing :
            t('brief.noPistolLosses')}</strong>}
          {lost.map(({ round, next }) => {
            if (!next) return <p key={round}>{roundTag(round)} · {t('brief.noNextRound')}</p>
            const result = outcome(next, focus)
            return <div key={round} className="brief-buy">
              <strong><BuyName value={next.teams[focus].buy} full/>
                <small>{result === 'won' || result === 'lost'
                  ? t('brief.nextRound', { result: t(`outcome.${result}`) })
                  : t(`outcome.${result}`)}</small>
              </strong>
              <div>
                <b>{roundTag(next.round)}</b>
                <span>{t('brief.avgGear')} <b>{money(next.teams[focus].equipment)}</b></span>
                <span>{t('brief.vs')} <BuyName value={next.teams[opponent].buy}/> <b>{money(next.teams[opponent].equipment)}</b></span>
              </div>
            </div>
          })}
        </article>
        <article className="brief-card">
          <div className="brief-title"><b><SymbolIcon/>{t('brief.openingKills')}</b>
            {!!complete && !!leaders.length && <span>{t('brief.pickPlayer')}</span>}</div>
          <strong>{!complete ? missing : leaders.length > 1
            ? t('brief.openingsEach', { total: first }) : t('brief.openingCount', { count: first })}
            {!!complete && leaders.length > 1 && <small>{t('brief.tied')}</small>}</strong>
          {!!complete && !!leaders.length && <div className="brief-leaders">{leaders.map(p => <button key={p.id}
            onClick={e => openPlayer(p.id, e.currentTarget)}>{p.name} ↗</button>)}</div>}
        </article>
      </div>
    </section>
  </>
}
