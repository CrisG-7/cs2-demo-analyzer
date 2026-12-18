import { useTranslation } from 'react-i18next'
import type { Buy } from '@/lib/api'

const compact = { full: 'Full', half: 'Half', eco: 'ECO', pistol: 'Pistol', force: 'Force' }

export function BuyName({ value, full }: { value: Buy | null; full?: boolean }) {
  const { t, i18n } = useTranslation()
  if (!value) return <>—</>
  return <>{full || i18n.language === 'zh' ? t(`buy.${value}`) : compact[value]}</>
}
