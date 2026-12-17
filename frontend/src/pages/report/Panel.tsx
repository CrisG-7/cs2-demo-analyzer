import type { ReactNode } from 'react'

import { Card } from '@/components/ui/card'
import { cn } from '@/lib/utils'

export function Panel({ children, className }: { children: ReactNode; className?: string }) {
  return <Card className={cn('min-w-0 p-0', className)}>{children}</Card>
}

export function PanelTitle({ children, note }: { children: ReactNode; note?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-border px-4 py-3">
      <h2 className="min-w-0 font-display text-section leading-tight font-semibold wrap-anywhere">{children}</h2>
      {note && <span className="font-mono text-label text-text-3">{note}</span>}
    </header>
  )
}
