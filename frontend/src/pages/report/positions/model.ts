import type { Entry, Evidence, Snapshot } from '@/lib/advanced'
import type { Report, Side, Team } from '@/lib/api'

export type MapRound = Evidence & { winner: Team | null }
export type Filter = { side: Side; buy: 'all' | 'eco' | 'force' | 'full'; pace: boolean }

// 只筛选分析端给出的逐局结果，不从经济、阵型或回合顺序推断队伍、进点或前压。
export function sample(report: Report, opponent: Team, { side, buy }: Filter) {
  const onSide = report.rounds.filter((r) => r.teams[report.focus].side === side)
  const rows = onSide.filter((r) => {
    const other = r.teams[opponent].buy
    return buy === 'all' || other === buy || (buy === 'force' && other === 'half')
  }).map((r) => ({ ...report.advanced.evidence[r.round], winner: r.winner }))
  return { rows, hasSide: onSide.length > 0 }
}

export const percent = (n: number, total: number) => total ? Math.round(n * 100 / total) + '%' : '—'
export const numbers = (rows: MapRound[]) => rows.map((r) => r.round)
export const complete = (frame?: Snapshot | null) => frame?.status === 'ok' || frame?.status === 'all_dead'

export function formations(rows: MapRound[], zones: string[]) {
  type Formation = { count: number[]; rounds: MapRound[] }
  const groups = new Map<string, Formation>()
  const excluded: Formation[] = []
  for (const row of rows) {
    const frame = row.setup.CT
    if (!complete(frame)) {
      // 缺失或提前结束的局仍可单独选择，以核对实际阵亡点。
      excluded.push({ count: [], rounds: [row] })
      continue
    }
    const count = zones.map((zone) => frame.alive.filter((p) => p.zone === zone).length)
    const key = count.join('/')
    const group = groups.get(key) ?? { count, rounds: [] }
    group.rounds.push(row)
    groups.set(key, group)
  }
  return [...groups.values()].sort((a, b) =>
    b.rounds.length - a.rounds.length || a.rounds[0].round - b.rounds[0].round
  ).concat(excluded)
}

export function initialAttack(rows: MapRound[]) {
  const available = (frame?: Snapshot | null) => complete(frame) || frame?.status === 'unknown_zone'
  return rows.find((r) => available(r.setup.T) && available(r.entry.snapshot))
    ?? rows.find((r) => available(r.setup.T) || available(r.entry.snapshot))
    ?? rows[0]
}

export function destination(entry: Entry) {
  if (entry.reason === 'no_entry' || entry.reason === 'missing') return entry.reason
  return entry.site ? ('to' + entry.site) : 'unknownSite'
}

export function pushTime(row: MapRound) {
  return row.push.reason === 'push' ? row.push.events[0].seconds : null
}

export function playbackStops(rows: MapRound[]) {
  const times = rows.map(pushTime).filter((n) => n !== null)
  return times.length ? [...new Set([0, ...times, 20])].sort((a, b) => a - b) : []
}

export function pushesBy(rows: MapRound[], seconds: number) {
  const pushed: MapRound[] = [], rest: MapRound[] = [], missing: MapRound[] = []
  const counts = new Map<string, number>()
  for (const row of rows) {
    const first = pushTime(row)
    if (row.push.reason === 'missing') missing.push(row)
    else if (first !== null && first <= seconds) {
      pushed.push(row)
      // 同时多区触发时，只按分析端固定顺序的首区累计。
      const key = row.push.events[0].zone
      counts.set(key, (counts.get(key) ?? 0) + 1)
    } else rest.push(row)
  }
  return { pushed, rest, missing, counts, known: rows.length - missing.length }
}
