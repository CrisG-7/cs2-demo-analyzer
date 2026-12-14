// 来自 shadcn/ui 的 Badge，改成直角和我们的配色，只保留用到的变体。
import { type VariantProps, cva } from 'class-variance-authority'
import type { ComponentProps } from 'react'

import { cn } from '@/lib/utils'

const badgeVariants = cva(
  'inline-flex w-fit shrink-0 items-center border px-1.5 py-px font-mono text-label leading-[1.5] whitespace-nowrap',
  {
    variants: {
      variant: {
        round: 'border-border-strong bg-raised text-text',
        ct: 'border-side-ct text-side-ct',
        t: 'border-side-t text-side-t',
        pistol: 'border-accent-text text-accent-text',
        full: 'border-buy-full text-buy-full',
        half: 'border-buy-half text-buy-half',
        force: 'border-buy-force text-buy-force',
        eco: 'border-buy-eco text-buy-eco',
      },
    },
  },
)

type BadgeProps = ComponentProps<'span'> & Required<VariantProps<typeof badgeVariants>>

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span data-slot="badge" className={cn(badgeVariants({ variant }), className)} {...props} />
}
