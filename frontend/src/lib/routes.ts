import type { Team } from './api'

// 页面地址。队伍在地址里用小写 a / b。
export const UPLOAD = '/upload'
export const chooseTeam = (id: string) => `/matches/${id}`
export const rosterProgress = (id: string) => `/matches/${id}/progress`
export const analysisProgress = (id: string, team: Team) => `/matches/${id}/${team.toLowerCase()}/progress`
export const report = (id: string, team: Team) => `/matches/${id}/${team.toLowerCase()}`
export const economy = (id: string, team: Team) => `${report(id, team)}/economy`

export const positions = (id: string, team: Team) => `${report(id, team)}/positions`
export const players = (id: string, team: Team) => `${report(id, team)}/players`

// 示例只读静态数据，不访问比赛、分析和历史接口。
export const throws = (id: string, team: Team) => report(id, team) + '/throws'
export const example = report('example', 'B')
export const reportData = (id: string, team: Team | null) =>
  id === 'example' ? `/example/${team}.json` : `/api/matches/${id}/analyses/${team ?? '-'}/report`
export const roundData = (id: string, round: number) =>
  id === 'example' ? `/example/rounds/${round}.json` : `/api/matches/${id}/rounds/${round}`

function evidence(id: string, part: string) {
  return id === 'example' ? '/example/' + part + '.json' : '/api/matches/' + id + '/' + part
}
export const replayData = (id: string, n: number) => evidence(id, 'replay/' + n)
export const heatData = (id: string, player: string) => evidence(id, 'heat/' + encodeURIComponent(player))
export const throwsData = (id: string) => evidence(id, 'throws')
export const throwData = (id: string, item: string) => evidence(id, 'throws/' + encodeURIComponent(item))

export const reportTabs = { overview: report, economy, positions, players, throws }
export type ReportTab = keyof typeof reportTabs

export function teamFromPath(value: string | undefined): Team | null {
  return value === 'a' ? 'A' : value === 'b' ? 'B' : null
}
