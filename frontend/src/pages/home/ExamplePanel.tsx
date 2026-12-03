import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { SectionLabel } from '@/components/SectionLabel'
import { Card } from '@/components/ui/card'
import { cn } from '@/lib/utils'

type ExamplePanelProps = {
  label: string
  title: string
  titleId?: string
  titleClassName?: string
  heading?: 'h2' | 'h3'
  className?: string
  children: ReactNode
}

// 产品介绍页的面板：左上标签，右上“示例”，下面是标题和内容。
export function ExamplePanel({
  label,
  title,
  titleId,
  titleClassName,
  heading: Heading = 'h3',
  className,
  children,
}: ExamplePanelProps) {
  const { t } = useTranslation()
  return (
    <Card className={className}>
      <div className="mb-3 flex justify-between gap-3">
        <SectionLabel variant="intro">{t(label)}</SectionLabel>
        <SectionLabel variant="intro">{t('common.example')}</SectionLabel>
      </div>
      <Heading id={titleId} className={cn('mb-3 font-display text-section leading-[1.2] font-semibold', titleClassName)}>
        {t(title)}
      </Heading>
      {children}
    </Card>
  )
}
