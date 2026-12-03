import type { ComponentProps } from 'react'

import { cn } from '@/lib/utils'

// 区块标签，例如 [ 经济 ]。首屏小标签用 className 换成主色。
export function SectionLabel({ className, ...props }: ComponentProps<'span'>) {
  return <span className={cn('font-mono text-label text-text-3', className)} {...props} />
}
