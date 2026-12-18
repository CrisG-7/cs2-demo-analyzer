import type { ThrowDetail } from '../throws/types'

// Arena 原型以每秒 64 帧标注动效。触发和失效时刻仍使用本局的秒数。
const expansion = 32 / 64
const fade = 15 / 64
const burst = 22 / 64

function cluster(fire: boolean, x: number, age: number) {
  return Array.from({ length: fire ? 17 : 11 }, (_, i) => {
    const angle = i * 2.4
    const radius = 9 + Math.sqrt(i) * 6
    const phase = i * 19 + x
    const size = fire ? 22 + 10 * Math.cos(phase + age * 10) : 58 + 7 * Math.sin(phase + age)
    const height = fire ? size * (1.24 + .45 * Math.cos(i * 5 + age * 6)) : size
    const tilt = fire ? 20 * Math.sin(phase - age * 4) : 0
    return {
      left: 50 + radius * Math.sin(angle) + '%',
      top: 50 + radius * Math.cos(angle) + '%',
      width: size + '%',
      height: height + '%',
      transform: 'translate(-50%,-50%) rotate(' + tilt + 'deg)',
    }
  })
}

export function effectAt(item: ThrowDetail, time: number, floor: string, reduced: boolean) {
  const { end, confirmed, kind, expires } = item
  if (!confirmed || !end || end.floor !== floor || time < end.seconds) return null
  const age = time - end.seconds
  if (kind === 'flash' || kind === 'he') {
    if (age >= burst) return null
    return { opacity: 1 - age / burst, scale: .55 + age / (26 / 64), parts: [] }
  }
  if (expires == null || time >= expires) return null
  return {
    opacity: Math.max(.21, Math.min(1, (expires - time) / fade)),
    scale: .37 + .63 * Math.min(1, age / expansion),
    // 原型用整格雷达横坐标作相位，实际落点仍保留小数。
    parts: cluster(kind === 'fire', Math.round(end.x), reduced ? 0 : age),
  }
}
