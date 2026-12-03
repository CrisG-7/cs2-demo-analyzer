// 来自 shadcn/ui 的 Card，改成 L1 面板：直角、1px 边框、没有阴影。
import type { ComponentProps } from 'react'

import { cn } from '@/lib/utils'

export function Card({ className, ...props }: ComponentProps<'article'>) {
  return (
    <article data-slot="card" className={cn('flex flex-col border border-border bg-panel p-5', className)} {...props} />
  )
}
