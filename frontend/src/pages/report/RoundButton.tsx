import { roundTag } from '@/lib/format'
import { cn } from '@/lib/utils'

import type { ReportContext } from './ReportPage'

type RoundButtonProps = {
  round: number
  onOpen: ReportContext['openRound']
  className?: string
  // 不写时显示回合号
  children?: string
}

// 能点开回合详情的回合标签。
export function RoundButton({ round, onOpen, className, children }: RoundButtonProps) {
  return (
    <button
      type="button"
      onClick={(event) => onOpen(round, event.currentTarget)}
      className={cn(
        'inline-flex shrink-0 cursor-pointer items-center justify-center border border-border-strong bg-raised px-2 py-0.5 font-mono text-label whitespace-nowrap hover:border-text',
        className,
      )}
    >
      {children ?? roundTag(round)}
    </button>
  )
}
