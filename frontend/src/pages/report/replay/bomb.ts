import type { ReplayData } from './model'

type Action = ReplayData['events'][number]
type State = { holder?: string; bomb?: Action }
type Change = State & { seconds: number }
type Tick = {
  due: boolean
  present: Map<string, boolean | null>
  deaths: Set<string>
  events: Action[]
}

// 只有同一原始时刻的全部转移都有互异的可靠序号时，才能用顺序消解冲突。
function transfer(events: Action[]) {
  if (events.length === 1) return events[0]
  if (events.every(e => Number.isInteger(e.seq)) && new Set(events.map(e => e.seq)).size === events.length) {
    return events.reduce((last, e) => last.seq! > e.seq! ? last : e)
  }
  const first = events[0]
  if (events.every(e => e.event === first.event && e.player === first.player &&
    JSON.stringify(e.point) === JSON.stringify(first.point))) return first
}

function beforePlant(tick: Tick, alive: Set<string>, prior: State): State {
  const carriers = [...tick.present].filter(([id, has]) => has && alive.has(id))
  if (carriers.length > 1) return {}
  const holder = carriers[0]?.[0]
  if (tick.events.length) {
    const e = transfer(tick.events)
    if (!e) return {}
    if (e.event === 'drop') return holder ? {} : { bomb: e }
    if (e.player && (!alive.has(e.player) || tick.present.get(e.player) === false || holder && holder !== e.player)) return {}
    return { holder: e.player ?? holder }
  }
  // 持包帧是状态证据，不生成拾取事件。空值或中断不能让之前的掉落点重新出现。
  if (holder) return { holder }
  if (tick.due) {
    if (prior.bomb?.event === 'drop' && [...alive].every(id => tick.present.get(id) === false)) return prior
    return {}
  }
  return prior.holder && !alive.has(prior.holder) ? {} : prior
}

// 只在载入新一局时合并一次。先处理下包、拆除和爆炸，再处理当刻的转移与采样。
function timeline(data: ReplayData) {
  const ticks = new Map<number, Tick>()
  function at(seconds: number) {
    let tick = ticks.get(seconds)
    if (!tick) {
      tick = { due: false, present: new Map(), deaths: new Set(), events: [] }
      ticks.set(seconds, tick)
    }
    return tick
  }
  const alive = new Set<string>()
  // 采样相对冻结结束对齐。整帧丢失也必须打断旧状态。
  const step = Math.round(data.period * data.rate)
  if (step > 0) {
    const first = Math.ceil(data.start * data.rate / step)
    for (let i = first; i * step <= data.end * data.rate; i++) at(i * step / data.rate).due = true
  }
  for (const p of data.roster) {
    if (p.side !== 'T') continue
    alive.add(p.id)
    for (const [seconds, , , , c4, , live] of p.samples) {
      const tick = at(seconds)
      tick.due = true
      if (live === false) tick.deaths.add(p.id)
      if (live) tick.present.set(p.id, c4)
    }
  }
  for (const k of data.kills) if (k.victim) at(k.seconds).deaths.add(k.victim)
  for (const e of data.events) {
    if (e.event === 'drop' || e.event === 'pickup' || e.event === 'finish_plant' ||
        e.event === 'defuse' || e.event === 'explode') at(e.seconds).events.push(e)
  }
  let state: State = {}
  const changes: Change[] = []
  for (const [seconds, tick] of [...ticks].sort(([a], [b]) => a - b)) {
    for (const id of tick.deaths) alive.delete(id)
    const terminal = tick.events.find(e => e.event === 'explode' || e.event === 'defuse')
    const plant = tick.events.find(e => e.event === 'finish_plant')
    if (terminal) {
      changes.push({ seconds, bomb: terminal })
      break
    }
    if (state.bomb?.event === 'finish_plant') continue
    const next = plant ? { bomb: plant } : beforePlant(tick, alive, state)
    if (next.holder !== state.holder || next.bomb !== state.bomb) {
      changes.push({ seconds, ...next })
      state = next
    }
  }
  return changes
}

// 响应对象按局不可变。无播放方向相关的可变状态，重开或重试拿到新响应即重新计算。
const history = new WeakMap<ReplayData, Change[]>()

export function bombAt(data: ReplayData, time: number): State {
  let changes = history.get(data)
  if (!changes) {
    changes = timeline(data)
    history.set(data, changes)
  }
  return changes.findLast(e => e.seconds <= time) ?? {}
}
