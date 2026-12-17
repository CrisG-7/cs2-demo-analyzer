import type { TFunction } from 'i18next'

import type { Entry, Evidence } from '@/lib/advanced'
import type { RoundDetail } from '@/lib/api'
import { eventClock, exactClock } from '../../lib/format.ts'

// 先对照该回合原始时长，再格式化。越界时间不能被舍入或截成有效事件。
function inRound(seconds: number | null, end: number | null): seconds is number {
  return seconds != null && end != null && Number.isFinite(seconds) && Number.isFinite(end)
    && seconds >= 0 && seconds <= end
}

// 站位、路线、节奏和精简详情使用同一份有效记录。是否估算由首次触发的证据决定。
export function entryInRound(evidence?: Evidence): Entry {
  const entry = evidence?.entry
  if (entry && entry.reason !== 'missing' && entry.reason !== 'no_entry'
    && inRound(entry.seconds, evidence.end)) return entry
  const reason = entry?.reason === 'no_entry' ? 'no_entry' : 'missing'
  return { reason, seconds: null, site: null, route: null, pace: reason, people: [], snapshot: null }
}

export function entryLabels({ seconds, estimated }: Entry, t: TFunction) {
  if (seconds === null) return { time: '—', marker: null }
  return { time: exactClock(seconds), marker: estimated === true ? t('round.estimated') : null }
}

export function plantLabels(detail: RoundDetail, t: TFunction) {
  const { plant_recorded, plant_seconds, plant_estimated, bomb_site, win_reason } = detail
  // 旧报告没有 planted。仅有包点、下包记录或明确的拆包 / 爆炸结果也能确认已下包。
  const planted = detail.planted ?? (bomb_site != null || plant_seconds != null || plant_estimated === true
    || win_reason === 'bomb_defused' || win_reason === 'target_bombed')
  const site = bomb_site ?? t(plant_recorded && !planted ? 'round.noPlant' : 'map.missing')
  if (!planted) return { site, time: null, marker: null }
  if (!inRound(plant_seconds, detail.end_seconds)) return { site, time: t('map.missing'), marker: null }
  return { site, time: eventClock(plant_seconds), marker: plant_estimated === true ? t('round.estimated') : null }
}
