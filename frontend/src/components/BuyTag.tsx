import { useTranslation } from 'react-i18next'

import { Badge } from '@/components/ui/badge'

export function BuyTag({ buy }: { buy: 'full' | 'force' | 'eco' }) {
  const { t } = useTranslation()
  return <Badge variant={buy}>{t(`buy.${buy}`)}</Badge>
}
