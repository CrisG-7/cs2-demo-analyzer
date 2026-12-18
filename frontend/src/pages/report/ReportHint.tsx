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
        <div className="report-tip">
          <svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.4" aria-hidden="true">
            <circle cx="10" cy="10" r="8.5"/><path d="M10 9v5m0-8v1.5"/>
          </svg>
          <p className="min-w-0 grow py-2 wrap-anywhere">{text} {expanded && help}</p>
          <button type="button" className="size-11 shrink-0 text-name hover:text-text"
            aria-label={zh ? '关闭提示' : 'Dismiss tip'} onClick={close}>×</button>
        </div>
      )}
    </>
  )
}
