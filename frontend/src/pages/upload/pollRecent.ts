import type { RecentItem } from '@/lib/api'

// 名单还没读完的比赛，接口也报 awaiting_team，但还没有队伍。
const unfinished = ({ status, teams }: RecentItem) =>
  status === 'analyzing' || (status === 'awaiting_team' && teams.A === undefined)

// 还有没处理完的，每 2 秒更新一次「最近的分析」。
export const pollRecent = ({ items }: { items: RecentItem[] }) => (items.some(unfinished) ? 2000 : null)
