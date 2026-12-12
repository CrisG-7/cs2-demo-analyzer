import { useTranslation } from 'react-i18next'

import type { Team, Teams } from './api'

// 队名：demo 里没有正式队名时，显示“上半场 CT 方 / 上半场 T 方”。
export function useTeamName() {
  const { t } = useTranslation()
  return (teams: Partial<Teams>, team: Team) => teams[team]?.name ?? t(`team.${team}`)
}
