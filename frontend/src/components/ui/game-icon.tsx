import { useState } from 'react'

import { cn } from '@/lib/utils'

// 只显示清单内与原始事件同名的 Panorama 图形。缺图和加载失败都保留准确文字。
const available = {
  deathnotice: new Set(['icon_headshot', 'smoke_kill', 'inairkill', 'noscope', 'penetrate', 'blind_kill']),
  equipment: new Set([
    'ak47', 'aug', 'awp', 'bayonet', 'bizon', 'cz75a', 'deagle', 'decoy', 'elite', 'famas', 'fiveseven',
    'flashbang', 'g3sg1', 'galilar', 'glock', 'hegrenade', 'hkp2000', 'incgrenade', 'inferno', 'knife',
    'knife_bowie', 'knife_butterfly', 'knife_canis', 'knife_cord', 'knife_css', 'knife_falchion',
    'knife_flip', 'knife_gut', 'knife_gypsy_jackknife', 'knife_karambit', 'knife_kukri', 'knife_m9_bayonet',
    'knife_outdoor', 'knife_push', 'knife_skeleton', 'knife_stiletto', 'knife_survival_bowie', 'knife_t',
    'knife_tactical', 'knife_twinblade', 'knife_ursus', 'knife_widowmaker', 'knifegg', 'm249', 'm4a1',
    'm4a1_silencer', 'm4a1_silencer_off', 'mac10', 'mag7', 'molotov', 'mp5sd', 'mp7', 'mp9', 'negev', 'nova',
    'p2000', 'p250', 'p90', 'planted_c4', 'revolver', 'sawedoff', 'scar20', 'sg556', 'smokegrenade', 'ssg08',
    'taser', 'tec9', 'ump45', 'usp_silencer', 'usp_silencer_off', 'xm1014',
  ]),
}

type IconProps = {
  kind?: keyof typeof available
  asset: string
  label: string
  className?: string
}

export function GameIcon({ kind = 'equipment', asset, label, className }: IconProps) {
  const [failed, setFailed] = useState<string>()
  const src = `/icons/${kind}/${asset}.svg`
  if (!available[kind].has(asset) || failed === src) {
    return <span className="text-label wrap-anywhere text-text-2">{label}</span>
  }
  return (
    <img
      src={src}
      alt={label}
      title={label}
      onError={() => setFailed(src)}
      className={cn('block shrink-0 object-contain', className)}
    />
  )
}
