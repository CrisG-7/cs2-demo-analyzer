import type { RoundSummary, Section, Team } from '@/lib/api'

// 平局不增加比分，缺失的胜方不能被当作研究队输掉一局。
export function outcome({ winner, win_reason }: Pick<RoundSummary, 'winner' | 'win_reason'>, focus: Team) {
  if (!winner) return win_reason === 'round_draw' ? 'draw' : 'unknown'
  return winner === focus ? 'won' : 'lost'
}

export function sectionRows(rounds: RoundSummary[], sections: Section[]) {
  const byNumber = new Map(rounds.map((r) => [r.round, r]))
  return sections.map((section) => {
    const items = section.rounds.map((n) => byNumber.get(n)!)
    const score = { A: 0, B: 0 }
    for (const { winner } of items) {
      if (winner) score[winner]++
    }
    return { ...section, items, score }
  })
}
