// 来自 shadcn/ui 的 Dialog（底层是 Radix），改成 L3 弹出层：直角、1px 边框、没有阴影和动画。
// 焦点留在弹窗里、Esc 和点遮罩关闭由 Radix 负责。
import * as DialogPrimitive from '@radix-ui/react-dialog'
import type { ComponentProps } from 'react'

import { cn } from '@/lib/utils'

export const Dialog = DialogPrimitive.Root
export const DialogTitle = DialogPrimitive.Title
export const DialogClose = DialogPrimitive.Close

// 弹窗比屏幕高时，整个遮罩层上下滚动。
export function DialogContent({ className, ...props }: ComponentProps<typeof DialogPrimitive.Content>) {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay className="fixed inset-0 z-30 overflow-y-auto bg-overlay px-4 py-4 md:py-14">
        <DialogPrimitive.Content
          data-slot="dialog"
          className={cn('mx-auto w-full max-w-160 border border-border-strong bg-panel', className)}
          onPointerDownOutside={(event) => {
            // 点遮罩层的滚动条是要滚动，不是要关闭
            const { offsetX, target } = event.detail.originalEvent
            if (offsetX > (target as HTMLElement).clientWidth) event.preventDefault()
          }}
          {...props}
        />
      </DialogPrimitive.Overlay>
    </DialogPrimitive.Portal>
  )
}
