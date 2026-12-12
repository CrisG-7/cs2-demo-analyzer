import { useTranslation } from 'react-i18next'

import type { Team, Teams } from './api'

// 队名：demo 里没有正式队名时，显示“队伍 A / 队伍 B”，A 是第一回合打 CT 的一方。
export function useTeamName() {
  const { t } = useTranslation()
  return (teams: Partial<Teams>, team: Team) => teams[team]?.name ?? t(`team.${team}`)
}
