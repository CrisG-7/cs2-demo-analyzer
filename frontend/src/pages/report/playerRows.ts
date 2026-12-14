import type { Habit } from '@/lib/advanced'

export const utilityOrder = ['smoke', 'flash', 'fire', 'he'] as const

// 按使用过该类道具的回合数排序；相同次数沿用文案约定的顺序。零次也保留。
export function sortedUtility(utility: Habit['utility']) {
  return [...utilityOrder].sort((a, b) => utility[b].length - utility[a].length)
}

// 守位仅列出出现过的区域，次数相同时以地图固定顺序为准。
export function sortedZones(zones: Habit['zones'], order: string[]) {
  return Object.entries(zones)
    .filter(([, rounds]) => rounds.length)
    .sort(([a, x], [b, y]) => y.length - x.length || order.indexOf(a) - order.indexOf(b))
}
