import { useTranslation } from 'react-i18next'
import type { Mode } from './model'

const labels = {
  zh: {
    openings: { kills: '首杀', deaths: '首死' },
    usedTitle: '道具使用', utility: { smoke: '烟雾弹', flash: '闪光弹', fire: '燃烧类', he: '高爆手雷' },
    vs: '对方 ', rounds: ' 回合',
    data: '选手数据', heat: '个人热力图', throws: '查看道具轨迹',
    dataHint: '选一名选手，点个人热力图看他常去哪里。',
    dataHelp: '首杀与首死按本局第一笔有效对敌击杀统计。道具按本人实际投出的回合计，同类多投会标出次数。未记录的回合不进该类分母。',
    heatHint: '点热点或点位名称查回合，再点记录看回放。',
    heatHelp: '到访按局计，停留只累计已记录的存活时段，不计本方出生区。交火使用本人当时的位置。热度表示本图内的相对密度，准确数量见排行。',
    modes: { visits: '常去位置', time: '停留时间', kills: '击杀位置', deaths: '阵亡位置' },
    titles: { visits: '常去点位', time: '停留排行', kills: '击杀点位', deaths: '阵亡点位' },
    units: { visits: '到访局数 / 可判定局数', time: '存活停留时间', kills: '击杀数', deaths: '阵亡数' },
    legend: { visits: '同局同点只计一次', time: '累计存活停留时长', kills: '白点为本人击杀时的位置', deaths: '白点为本人阵亡位置' },
    low: '低', high: '高', player: '选手', round: '回合', buy: '对方经济', allRounds: '全部回合',
    more: '更多筛选', less: '收起筛选', clear: '取消', reset: '重置筛选',
    empty: '没有符合筛选的回合', noLocations: '没有可用位置', noKills: '该选手没有击杀', noDeaths: '该选手没有阵亡',
    allPlaces: '所有点位', excluded: '不计本方出生区', spotCount: ' 个点位', fightCount: ' 次',
    replay: '回放', earlier: '从事件前 5 秒回放', visit: '首次到达 · 点击回放', recorded: '首次记录',
    records: '点地图或点位查看回合', missing: '位置未记录', missingCount: '缺失', partial: '轨迹不完整',
    partialEvents: '交火记录不完整', ranges: '已记录时段', post: '超出回放范围', unavailable: '不可回放',
    reupload: '重新上传原 demo',
  },
  en: {
    openings: { kills: 'Opening kills', deaths: 'Opening deaths' },
    usedTitle: 'Utility', utility: { smoke: 'Smoke', flash: 'Flashbang', fire: 'Fire', he: 'HE' },
    vs: 'Vs. ', rounds: ' RDS',
    data: 'Player stats', heat: 'Heatmap', throws: 'View throws',
    dataHint: 'Select a player and open Heatmap to see where they play.',
    dataHelp: 'Opening kills and first deaths use the first confirmed enemy kill in each round. Utility is counted by round, with repeats marked. Missing rounds are excluded for that type.',
    heatHint: 'Select a hotspot or location, then a round to watch it.',
    heatHelp: 'Visits count once per round. Time spent counts recorded time alive. Both exclude your side’s spawn. Fight locations use the player’s own coordinates. Colors show relative density within this map. See the ranking for exact values.',
    modes: { visits: 'Visits', time: 'Time spent', kills: 'Kills', deaths: 'Deaths' },
    titles: { visits: 'Most visited', time: 'Time by location', kills: 'Kill locations', deaths: 'Death locations' },
    units: { visits: 'Visits / known rounds', time: 'Time alive', kills: 'Kills', deaths: 'Deaths' },
    legend: { visits: 'One visit per round', time: 'Total time alive', kills: 'White dots · shooter', deaths: 'White dots · deaths' },
    low: 'Low', high: 'High', player: 'Player', round: 'Round', buy: 'Opposing buy', allRounds: 'All rounds',
    more: 'More filters', less: 'Hide filters', clear: 'Clear ', reset: 'Reset filters',
    empty: 'No matching rounds', noLocations: 'No positions available', noKills: 'No kills', noDeaths: 'No deaths',
    allPlaces: 'All locations', excluded: 'Excludes own spawn', spotCount: ' spots', fightCount: ' total',
    replay: 'Replay', earlier: 'Replay · 5s before', visit: 'First visit · Replay', recorded: 'First recorded',
    records: 'Pick a location for rounds', missing: 'Position not recorded', missingCount: 'Missing', partial: 'Incomplete positions',
    partialEvents: 'Incomplete combat records', ranges: 'Recorded intervals', post: 'Outside replay', unavailable: 'Replay unavailable',
    reupload: 'Re-upload original demo',
  },
}

export function useHeatText() {
  const { i18n } = useTranslation()
  return labels[i18n.language === 'zh' ? 'zh' : 'en']
}

export const modes = Object.keys(labels.zh.modes) as Mode[]
