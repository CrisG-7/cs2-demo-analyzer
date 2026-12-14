import { useTranslation } from 'react-i18next'

import { Badge } from '@/components/ui/badge'
import type { Buy } from '@/lib/api'

// 购买类型标签。
export function BuyTag({ buy }: { buy: Buy }) {
  const { t } = useTranslation()
  return <Badge variant={buy}>{t(`buy.${buy}`)}</Badge>
}
