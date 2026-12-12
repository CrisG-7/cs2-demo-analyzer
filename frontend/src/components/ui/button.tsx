// 来自 shadcn/ui 的 Button，改成直角和我们的配色，只保留用到的变体。
// 外观是按钮、实际是跳转的，用 <Link className={buttonVariants({ variant })}>。
import { type VariantProps, cva } from 'class-variance-authority'
import type { ComponentProps } from 'react'

import { cn } from '@/lib/utils'

export const buttonVariants = cva('inline-flex shrink-0 cursor-pointer items-center justify-center font-mono text-label', {
  variants: {
    variant: {
      segment: 'h-11 min-w-11 text-text-2 hover:text-text aria-pressed:bg-raised aria-pressed:text-text',
      primary: 'min-h-10 bg-accent px-4.5 py-2 text-center text-on-accent hover:bg-accent-hover en:tracking-button',
      secondary:
        'min-h-10 min-w-0 shrink border border-border-strong px-4 py-2 text-center text-text wrap-anywhere hover:bg-raised',
    },
  },
})

type ButtonProps = ComponentProps<'button'> & Required<VariantProps<typeof buttonVariants>>

export function Button({ className, variant, type = 'button', ...props }: ButtonProps) {
  return <button data-slot="button" type={type} className={cn(buttonVariants({ variant }), className)} {...props} />
}
