import type { ComponentProps } from 'react'

import { cn } from '@/lib/utils'

// standard：design.md 的标准样式，11px，英文全大写加字距，报告页等都用它。
// intro：只用于产品介绍页，按定稿原型，12px，不改大小写，不加字距。
const VARIANTS = {
  standard: 'text-label-sm en:tracking-label en:uppercase',
  intro: 'text-label',
}

type SectionLabelProps = ComponentProps<'span'> & { variant?: keyof typeof VARIANTS }

// 区块标签，例如 [ 经济 ]。介绍页的首屏小标签用 className 换成主色。
export function SectionLabel({ className, variant = 'standard', ...props }: SectionLabelProps) {
  return <span className={cn('font-mono text-text-3', VARIANTS[variant], className)} {...props} />
}
