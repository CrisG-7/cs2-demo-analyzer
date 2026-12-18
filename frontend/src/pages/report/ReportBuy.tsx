import { useTranslation } from 'react-i18next'
import type { Buy } from '@/lib/api'

export function BuyName({ value, full }: { value: Buy | null; full?: boolean }) {
  const { t } = useTranslation()
  if (!value) return <>—</>
  return <>{full || value === 'pistol' ? t(`buy.${value}`) : t(`brief.compact.${value}`)}</>
}
