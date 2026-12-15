import { roundTag } from '@/lib/format'
import { cn } from '@/lib/utils'

import { type EvidenceSource, type ReportContext, useReport } from './ReportPage'

type RoundButtonProps = {
  round: number
  onOpen: ReportContext['openRound']
  className?: string
  children?: string
}

// 只有能打开回合详情的入口才使用按钮样式。
export function RoundButton({ round, onOpen, className, children }: RoundButtonProps) {
  return (
    <button
      type="button"
      aria-haspopup="dialog"
      onClick={(event) => onOpen(round, event.currentTarget)}
      className={cn(
        'inline-flex min-h-7.5 min-w-11 cursor-pointer items-center justify-center border border-border-strong bg-raised px-2 py-1 font-mono text-label hover:border-brand hover:text-accent-text max-md:min-h-11',
        className,
      )}
    >
      {children ?? roundTag(round)}
    </button>
  )
}

type LinksProps = {
  rounds: number[]
  source?: EvidenceSource
  label?: (round: number) => string
}

export function RoundLinks({ rounds, source, label }: LinksProps) {
  const { openRound } = useReport()
  if (!rounds.length) return null
  return (
    <span className="flex flex-wrap gap-1.5">
      {rounds.map((round) => (
        <RoundButton key={round} round={round} onOpen={(n, button) => openRound(n, button, source)}>
          {label?.(round)}
        </RoundButton>
      ))}
    </span>
  )
}
