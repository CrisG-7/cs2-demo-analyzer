import type { TFunction } from 'i18next'

import type { Evidence, Habit, PlayerCard } from '@/lib/advanced'

const utilityOrder = ['smoke', 'flash', 'fire', 'he'] as const

// 按使用过该类道具的回合数排序；相同次数沿用文案约定的顺序。零次也保留。
export function sortedUtility(utility: Habit['utility']) {
  return [...utilityOrder].sort((a, b) => utility[b].length - utility[a].length)
}

// 同局一类道具无法确认，不影响其余类别的分母或使用标签。
export function utilityRows(habit: Habit, recorded: PlayerCard['recorded']) {
  return sortedUtility(habit.utility).map((type) => ({
    type,
    total: recorded[type],
    rounds: habit.utility[type],
    missing: habit.utility_missing[type].length,
  }))
}

// 仅在四类都可判定时，才能将零局解释成「未使用道具」。
export function emptyUtility(habit?: Habit) {
  if (!habit?.rounds.length) return '—'
  return utilityOrder.some((type) => habit.utility_missing[type].length) ? 'map.missing' : 'player.unused'
}

export function utilityDetails(person: Evidence['players'][string], t: TFunction) {
  const { utility, utility_at_least } = person
  if (!utility) return `${t('player.utility')} · ${t('map.missing')}`

  const values = utilityOrder.map((type) => {
    const count = utility[type]
    const value = count === null ? t('map.missing') :
      utility_at_least.includes(type) ? t('player.atLeast', { count }) : `×${count}`
    return `${t(`player.types.${type}`)} ${value}`
  })
  if (utilityOrder.some((type) => (utility[type] ?? 0) > 1)) values.push(t('player.once'))
  return values.join(' · ')
}

// 常守位置没有有效样本时，提前结束或已阵亡属于无法观察，只有实际记录缺失才提示未记录。
export function emptyPosition(habit?: Habit) {
  return habit?.missing.length || habit?.unlocated.length ? 'map.missing' : '—'
}

// 守位仅列出出现过的区域，次数相同时以地图固定顺序为准。
export function sortedZones(zones: Habit['zones'], order: string[]) {
  return Object.entries(zones)
    .filter(([, rounds]) => rounds.length)
    .sort(([a, x], [b, y]) => y.length - x.length || order.indexOf(a) - order.indexOf(b))
}
