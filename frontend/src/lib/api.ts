// 接口的类型和请求。队伍都用 A / B；没有正式队名时 name 是 null。
// 出错时接口只返回代码，文字在翻译文件里。

import type { Advanced, PlayerCard } from './advanced'

export type Team = 'A' | 'B'
export type Side = 'CT' | 'T'
export type Buy = 'pistol' | 'full' | 'half' | 'force' | 'eco'

type TeamInfo = { name: string | null }
export type Teams<T = TeamInfo> = Record<Team, T>

type MatchSummary<T = TeamInfo> = {
  id: string
  map: string | null
  filename: string
  uploaded_at: string
  // 名单还没读出来时是空的
  teams: Partial<Teams<T>>
}

export type FailureCode = 'demo_damaged' | 'roster_failed' | 'analysis_failed'

export type RecentItem = MatchSummary & {
  focus: Team | null
  status: 'awaiting_team' | 'analyzing' | 'ready' | 'failed'
  failure: FailureCode | null
}

export type Step = {
  key: 'upload' | 'roster' | 'parse' | 'economy' | 'report'
  status: 'done' | 'running' | 'waiting' | 'failed'
  elapsed_seconds: number | null
}

export type MatchDetail = MatchSummary<TeamInfo & { players: string[] }> & {
  status: 'reading' | 'ready' | 'failed'
  failure: FailureCode | null
  steps: Step[]
}

export type Progress = MatchSummary & {
  focus: Team
  status: 'running' | 'ready' | 'failed'
  failure: FailureCode | null
  steps: Step[]
}

export type WinReason =
  | 'target_bombed'
  | 'bomb_defused'
  | 'terrorists_win'
  | 'ct_win'
  | 'target_saved'
  | 't_surrender'
  | 'ct_surrender'
  | 'round_draw'
  | 'unknown'
  | null

export type RoundSummary = {
  round: number
  pistol: boolean
  // 平局时没有胜方
  winner: Team | null
  win_reason: WinReason
  teams: Teams<{ side: Side; buy: Buy; equipment: number | null }>
}

// overtime 是第几个加时，常规时间为 0；half 是前半段或后半段。
export type Section = { overtime: number; half: 1 | 2; sides: Teams<Side>; rounds: number[] }

type WinLoss = { wins: number; losses: number }

// 关键经济局的原因，文字在翻译文件的 economy.reason 里
export type Reason =
  | {
      key:
        | 'upset_win'
        | 'lost_pistol'
        | 'full_upset_before'
        | 'full_lost_before'
        | 'last_round_of_half'
        | 'opponent_on_11'
        | 'opponent_match_point'
    }
  | { key: 'upset_by'; buy: 'eco' | 'half' | 'force' }
  | { key: 'losing_streak'; count: number }

export type KeyRound = { round: number; reasons: Reason[] }

export type Decision = {
  round: number
  upset?: Team
  gap?: number | null
  eco_end?: number
  cash?: number
  left?: number | null
}

export type Report = Omit<MatchSummary, 'teams'> & {
  roster: { id: string; team: Team; name: string }[]
  segments: { rows: Decision[]; end: number; priority: number; gap: number; featured: boolean }[]
  cash_missing: number[]
  map: string
  teams: Teams<TeamInfo & { score: number }>
  focus: Team
  sections: Section[]
  rounds: RoundSummary[]
  // 全部加时合成一格，half 和 side 是 null
  halves: (WinLoss & { half: 1 | 2 | null; side: Side | null })[]
  pistols: { round: number; winner: Team | null }[]
  // rounds 是回合号
  buys: (WinLoss & { buy: Buy; rounds: number[] })[]
  key_rounds: KeyRound[]
  players: PlayerCard[]
  advanced: Advanced
}

type Player = { name: string; side: Side }

export type RoundDetail = {
  round: number
  winner: Team | null
  win_reason: WinReason
  score: Teams<number>
  kill_targets?: ({ seconds: number; player: string | null; eventFloor?: string } | null)[]
  untimed_kills?: RoundDetail['kills']
  kills_recorded: boolean
  kills_incomplete?: boolean
  planted?: boolean
  plant_recorded: boolean
  plant_estimated: boolean | null
  end_seconds: number | null
  bomb_site: 'A' | 'B' | null
  plant_seconds: number | null
  teams: Teams<{ side: Side; buy: Buy; equipment_total: number | null; equipment: number | null; money: number | null }>
  // attacker 和 weapon 只有 cause 是 kill 时才有
  kills: {
    seq: number
    order_unknown?: boolean // 同刻先后无法确认时，仅该组首行标记
    seconds: number | null
    cause: 'kill' | 'suicide' | 'c4'
    attacker: Player | null
    victim: Player | null
    weapon: string | null
    weapon_key: string | null
    headshot: boolean | null
    thrusmoke: boolean | null
    airborne: boolean | null
    noscope: boolean | null
    penetrated: boolean | null
    attackerblind: boolean | null
  }[]
}

export class ApiError extends Error {
  code: string

  constructor(code: string) {
    super(code)
    this.code = code
  }
}

export function errorCode(body: unknown): string {
  const code = (body as { error?: { code?: unknown } } | null)?.error?.code
  return typeof code === 'string' ? code : 'request_failed'
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init)
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(errorCode(body))
  // 静态资源缺失时，网站可能返回带 200 状态的 HTML 回退页。
  if (body === null) throw new ApiError('request_failed')
  return body as T
}

// 选好研究哪一方，或换成另一方。已经分析过的直接返回 ready，不会重新分析。
export async function startAnalysis(matchId: string, team: Team, signal?: AbortSignal): Promise<boolean> {
  const { status } = await request<{ status: string }>(`/api/matches/${matchId}/analyses`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ team }),
    signal,
  })
  return status === 'ready'
}
