import { createPortal } from 'react-dom'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useReport } from './ReportPage'

export function ReportHint({ name, text, help }: { name: string; text: string; help: string }) {
  const { i18n } = useTranslation()
  const { hintSeen, dismissHint, helpHost, active } = useReport()
  const [expanded, expand] = useState(false)
  const [, refresh] = useState(0)
  const zh = i18n.language === 'zh'
  function close() {
    dismissHint(name)
    expand(false)
    refresh((n) => n + 1)
  }
  return (
    <>
      {helpHost && active && createPortal(<button className="report-guide" type="button" aria-label={zh ? '使用帮助' : 'How to use'} aria-expanded={expanded}
        onClick={() => expanded ? close() : expand(true)}><span>?</span></button>, helpHost)}
      {(expanded || !hintSeen(name)) && (
        <div className="flex min-h-11 items-center gap-3 border-l-2 border-brand bg-panel pl-3 text-aux text-text-2">
          <p className="min-w-0 grow py-2 wrap-anywhere">{text} {expanded && help}</p>
          <button type="button" className="size-11 shrink-0 text-name hover:text-text"
            aria-label={zh ? '关闭提示' : 'Dismiss tip'} onClick={close}>×</button>
        </div>
      )}
    </>
  )
}
