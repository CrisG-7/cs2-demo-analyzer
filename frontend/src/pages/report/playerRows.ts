import type { TFunction } from 'i18next'

import type { Evidence, Habit, PlayerCard, Utility } from '@/lib/advanced'
import type { Side } from '@/lib/api'

const utilityOrder = ['smoke', 'flash', 'fire', 'he'] as const

export function sortedUtility(utility: Habit['utility']) {
  return [...utilityOrder].sort((a, b) => utility[b].length - utility[a].length)
}

// 各类别单独统计有效分母，缺失回合不混入使用标签。
export function utilityRows(habit: Habit, recorded: PlayerCard['recorded']) {
  return sortedUtility(habit.utility).map((type) => ({
    type,
    total: recorded[type],
    rounds: habit.utility[type].toSorted((a, b) => a - b),
    missing: habit.utility_missing[type].toSorted((a, b) => a - b),
  }))
}

export function utilityCountLabel(person: Evidence['players'][string] | undefined, type: Utility, t: TFunction) {
  const count = person?.utility?.[type]
  if (count == null) return t('map.missing')
  if (person?.utility_at_least.includes(type)) return t('player.atLeast', { count })
  return count > 1 ? `×${count}` : ''
}

export function emptyVisits(habit: Habit | undefined, side: Side) {
  if (!habit) return 'map.missing'
  const rounds = side === 'CT' ? habit.ct.length : habit.rounds.length - habit.ct.length
  return rounds ? 'map.missing' : '—'
}
