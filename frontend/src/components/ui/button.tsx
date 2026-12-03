// 来自 shadcn/ui 的 Button，改成直角和我们的配色，只保留用到的变体（分段按钮）。
import type { ComponentProps } from 'react'

import { cn } from '@/lib/utils'

export function Button({ className, type = 'button', ...props }: ComponentProps<'button'>) {
  return (
    <button
      data-slot="button"
      type={type}
      className={cn(
        'inline-flex h-11 min-w-11 shrink-0 cursor-pointer items-center justify-center font-mono text-label text-text-2 hover:text-text aria-pressed:bg-raised aria-pressed:text-text',
        className,
      )}
      {...props}
    />
  )
}
