import { useTranslation } from 'react-i18next'

import { Badge } from '@/components/ui/badge'
import type { Buy } from '@/lib/api'

// 购买类型标签。count 用在“全起 ×3”。
export function BuyTag({ buy, count }: { buy: Buy; count?: number }) {
  const { t } = useTranslation()
  return (
    <Badge variant={buy}>
      {t(`buy.${buy}`)}
      {count === undefined ? null : ` ×${count}`}
    </Badge>
  )
}
