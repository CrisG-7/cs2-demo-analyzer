import { useTranslation } from 'react-i18next'

import { Badge } from '@/components/ui/badge'

type BuyTagProps = { buy: 'full' | 'force' | 'eco'; variant?: 'standard' | 'intro' }

// standard：英文全大写加字距（design.md）。intro：只用于产品介绍页，大小写按文案原样。
export function BuyTag({ buy, variant = 'standard' }: BuyTagProps) {
  const { t } = useTranslation()
  return (
    <Badge variant={buy} className={variant === 'standard' ? 'en:tracking-label en:uppercase' : undefined}>
      {t(`buy.${buy}`)}
    </Badge>
  )
}
