// 产品介绍页的示例数据：虚构的一场 24 回合比赛，研究对象 R01–R12 打 T，R13–R24 打 CT。
// 取值以 SPEC-001“示例数据”为准，各面板互相对得上，不要单独改其中一处。
// text、role 等字段是翻译条目的代号。

export type Side = 'ct' | 't'
export type Buy = 'full' | 'force' | 'eco'

// more 是没有逐个列出的回合数，显示为 +3。
export type Rounds = { shown: string[]; more?: number }

const B_HITS: Rounds = { shown: ['R05', 'R06', 'R08', 'R09'], more: 3 }
const ONE_ON_A: Rounds = { shown: ['R16', 'R17', 'R18', 'R19'], more: 5 }

export const summaryPoints: { no: string; text: string; rounds: Rounds }[] = [
  { no: '01', text: 'home.summary.point1', rounds: { shown: ['R02', 'R14'] } },
  { no: '02', text: 'home.summary.point2', rounds: B_HITS },
  { no: '03', text: 'home.summary.point3', rounds: ONE_ON_A },
]

export const positionFindings: { side: Side; text: string; rounds: Rounds }[] = [
  { side: 'ct', text: 'home.positions.ctFinding', rounds: ONE_ON_A },
  { side: 't', text: 'home.positions.tFinding', rounds: B_HITS },
]

export const economyRows: { text: string; buy: Buy; result: string; rounds: Rounds }[] = [
  { text: 'home.economy.afterLostPistol', buy: 'force', result: '0 / 2', rounds: { shown: ['R02', 'R14'] } },
  { text: 'home.economy.losingStreak', buy: 'eco', result: '0 / 3', rounds: { shown: ['R03', 'R10', 'R15'] } },
  { text: 'home.economy.againstEco', buy: 'full', result: '2 / 0', rounds: { shown: ['R06', 'R19'] } },
]

export const playerRows: { name: string; role: string; result: string; rounds: Rounds }[] = [
  { name: 'PLAYER_K1', role: 'home.players.k1', result: '6 / 2', rounds: { shown: ['R04', 'R07'], more: 4 } },
  { name: 'PLAYER_M4', role: 'home.players.m4', result: '5 / 6', rounds: { shown: ['R05', 'R06'], more: 3 } },
  { name: 'PLAYER_R7', role: 'home.players.r7', result: '1 / 1', rounds: { shown: ['R17'] } },
]
