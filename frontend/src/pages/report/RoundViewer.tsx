import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Replay } from './replay/Replay'
import type { EvidenceSource, ReportContext } from './ReportPage'
import { RoundDialog, type PanelState } from './RoundDialog'

export type Target = { seconds?: number; player?: string; floor?: string; eventFloor?: string }
export type Opened = { round: number; opener: HTMLElement; source?: EvidenceSource; replay?: Target }

type Props = ReportContext & { opened: Opened; visible: boolean; close: () => void; notice: ReactNode }

export function RoundViewer({ opened, visible, close, notice, ...context }: Props) {
  const { i18n } = useTranslation()
  const [round, setRound] = useState(opened.round)
  const [initial, setInitial] = useState(opened.replay)
  const [playingView, setPlayingView] = useState(!!initial)
  const [revision, revise] = useState(0)
  const modal = useRef<HTMLDialogElement>(null)
  const original = useRef<PanelState>({ y: 0, index: 0 })
  const resume = useRef<PanelState>({ y: 0, index: 0 })
  const [showOrigin, setShowOrigin] = useState(!initial)
  const active = visible && playingView

  useLayoutEffect(() => {
    const el = modal.current
    if (!el || !active) return
    el.showModal()
    return () => el.close()
  }, [active])

  function exit() {
    close()
    requestAnimationFrame(() => opened.opener.focus({ preventScroll: true }))
  }

  function back() {
    if (opened.replay) return exit()
    setShowOrigin(true)
    setPlayingView(false)
  }

  const dataRound = showOrigin ? opened.round : round
  function watch(target?: Target) {
    // 只有明确定位到另一事件或另一回合才重置。切换回合数据和回放时沿用暂停帧。
    if (!initial || target || dataRound !== round) {
      setInitial(target ?? {})
      setRound(dataRound)
      revise((i) => i + 1)
    }
    setPlayingView(true)
  }

  return <>
    {!playingView && visible && (
      <RoundDialog {...context} round={dataRound} source={opened.source} opener={opened.opener}
        onClose={exit} watch={watch} position={showOrigin ? original : resume} />
    )}
    {initial && (
      <dialog className="watch-modal report-theme" ref={modal} aria-label={i18n.language === 'zh' ? '2D 回放' : '2D replay'}
        onCancel={(e) => e.preventDefault()}>
        {notice && <div className="sticky top-0 z-50 bg-panel">{notice}</div>}
        <Replay key={revision} round={round} initial={initial} active={active}
          onRound={(next) => { setRound(next); resume.current = { y: 0, index: 0 } }}
          onData={() => { setShowOrigin(false); setPlayingView(false) }} onBack={back} />
      </dialog>
    )}
  </>
}
