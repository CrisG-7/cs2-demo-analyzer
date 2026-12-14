import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { roundTag } from '@/lib/format'
import { cn } from '@/lib/utils'

import { type EvidenceSource, type ReportContext, useReport } from './ReportPage'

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

const TAG = 'min-h-7.5 min-w-11 py-1 hover:border-brand hover:text-accent-text'

// 同一行的回合引用独立展开。筛选或换选手后若回合有变化，回到收起状态。
export function RoundLinks({ rounds, source }: { rounds: number[]; source: EvidenceSource }) {
  if (!rounds.length) return null
  return <Tags key={rounds.join(',')} rounds={rounds} source={source} />
}

function Tags({ rounds, source }: { rounds: number[]; source: EvidenceSource }) {
  const { t } = useTranslation()
  const { openRound } = useReport()
  const [expanded, setExpanded] = useState(false)
  const group = useRef<HTMLSpanElement>(null)
  const visible = !expanded && rounds.length > 5 ? rounds.slice(0, 4) : rounds

  function showAll() {
    setExpanded(true)
    requestAnimationFrame(() => group.current?.querySelectorAll('button')[4]?.focus({ preventScroll: true }))
  }

  return (
    <span ref={group} className="flex flex-wrap gap-1">
      {visible.map((round) => (
        <RoundButton
          key={round}
          round={round}
          onOpen={(n, button) => openRound(n, button, source)}
          className={TAG}
        />
      ))}
      {visible !== rounds && (
        <button
          type="button"
          className={cn('cursor-pointer border border-border-strong bg-raised px-2 font-mono text-label', TAG)}
          aria-label={t('player.more', { count: rounds.length - 4 })}
          onClick={showAll}
        >
          +{rounds.length - 4}
        </button>
      )}
    </span>
  )
}
