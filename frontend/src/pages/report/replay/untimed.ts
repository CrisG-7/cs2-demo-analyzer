// 仅用于累计战绩。两端为受害者最后明确存活和最早明确阵亡的采样，均非击杀时刻。
export type UntimedStat = {
  player: string
  field: 0 | 1 | 2
  after: number | null
  by: number | null
  delta: number | null
}

export function untimedStats(base: (number | null)[], changes: UntimedStat[] | undefined, id: string, time: number) {
  if (!changes?.length) return base
  const result = [...base]
  for (const { player, field, after, by, delta } of changes) {
    if (id !== player || (after != null && time <= after)) continue
    const value = result[field]
    result[field] = by != null && time >= by && value != null && delta != null ? value + delta : null
  }
  return result
}
