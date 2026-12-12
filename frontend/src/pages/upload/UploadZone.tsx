import { type DragEvent, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { Button } from '@/components/ui/button'
import { chooseTeam } from '@/lib/routes'
import { cn } from '@/lib/utils'

import { type FileError, checkFiles } from './checkFile'
import { type UploadResult, uploadDemo } from './uploadDemo'

type State =
  | { name: 'idle' }
  | { name: 'uploading'; file: File; sent: number }
  | { name: 'error'; code: FileError | Extract<UploadResult, { error: string }>['error'] }

const MB = 1024 * 1024

export function UploadZone() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const input = useRef<HTMLInputElement>(null)
  const cancel = useRef<(() => void) | null>(null)
  const [state, setState] = useState<State>({ name: 'idle' })
  const [dragging, setDragging] = useState(false)

  // 离开这个页面时停止上传。
  useEffect(() => () => cancel.current?.(), [])

  // 文件掉在上传区外面时，浏览器默认会离开页面去打开它。
  useEffect(() => {
    const ignore = (event: Event) => event.preventDefault()
    window.addEventListener('dragover', ignore)
    window.addEventListener('drop', ignore)
    return () => {
      window.removeEventListener('dragover', ignore)
      window.removeEventListener('drop', ignore)
    }
  }, [])

  async function accept(files: File[]) {
    if (files.length === 0 || cancel.current) return
    const problem = await checkFiles(files)
    if (problem) {
      setState({ name: 'error', code: problem })
      return
    }
    const [file] = files
    setState({ name: 'uploading', file, sent: 0 })
    const upload = uploadDemo(file, (sent) => setState({ name: 'uploading', file, sent }))
    cancel.current = upload.cancel
    const result = await upload.result
    cancel.current = null
    if ('id' in result) void navigate(chooseTeam(result.id))
    else setState({ name: 'error', code: result.error })
  }

  function stop() {
    cancel.current?.()
    cancel.current = null
    setState({ name: 'idle' })
  }

  function onDrop(event: DragEvent) {
    setDragging(false)
    void accept([...event.dataTransfer.files])
  }

  const chooseButton = (label: string) => (
    <Button variant="primary" className="max-md:min-h-11 max-md:w-full" onClick={() => input.current?.click()}>
      {t(label)}
    </Button>
  )

  return (
    <div
      onDragEnter={() => setDragging(true)}
      onDragOver={() => setDragging(true)}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
      className={cn(
        'flex flex-col items-center justify-center gap-3.5 border border-dashed border-border-strong bg-panel px-4 py-7 text-center md:min-h-65 md:gap-4.5 md:px-6 md:py-10',
        dragging && 'bg-raised',
      )}
    >
      {/* 不写 accept：iPhone 会把不认识的 .dem 置灰，选不了。选完再检查。 */}
      <input
        ref={input}
        type="file"
        hidden
        onChange={(event) => {
          const files = [...(event.target.files ?? [])]
          event.target.value = '' // 清空后，再选同一个文件也会触发
          void accept(files)
        }}
      />
      {state.name === 'idle' && (
        <>
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            className="size-8 fill-none stroke-text-3 md:size-10"
            strokeWidth="1.5"
          >
            <path d="M12 15V4M7.5 8.5 12 4l4.5 4.5M4 15v4h16v-4" />
          </svg>
          <p className="text-lead max-md:hidden">{t('upload.drop')}</p>
          {chooseButton('upload.choose')}
          <p className="text-aux text-text-3 md:hidden">{t('upload.wifi')}</p>
        </>
      )}
      {state.name === 'uploading' && <Uploading file={state.file} sent={state.sent} onCancel={stop} />}
      {state.name === 'error' && (
        <>
          <div role="alert" className="flex max-w-140 items-start gap-2.5 text-left text-danger">
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              className="mt-px size-5 shrink-0 fill-none stroke-current"
              strokeWidth="1.75"
            >
              <circle cx="12" cy="12" r="9" />
              <path d="M12 7.5v5.5M12 16.5v.5" />
            </svg>
            <span>{t(`error.${state.code}`)}</span>
          </div>
          {chooseButton('upload.chooseAnother')}
        </>
      )}
    </div>
  )
}

function Uploading({ file, sent, onCancel }: { file: File; sent: number; onCancel: () => void }) {
  const { t } = useTranslation()
  const percent = file.size === 0 ? 0 : Math.floor((sent / file.size) * 100)
  return (
    <div className="flex w-full max-w-140 flex-col gap-3 text-left">
      <div className="flex flex-wrap justify-between gap-x-3 gap-y-1 font-mono text-aux">
        <span className="min-w-0 wrap-anywhere">{file.name}</span>
        <span className="text-text-2">
          {`${percent}% · ${Math.round(sent / MB)} / ${Math.round(file.size / MB)} MB`}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={t('upload.progress')}
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-1 bg-border"
      >
        <div className="h-1 bg-accent" style={{ width: `${percent}%` }} />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="text-text-2">{t('upload.uploading')}</span>
        <Button variant="secondary" onClick={onCancel}>
          {t('upload.cancel')}
        </Button>
      </div>
    </div>
  )
}
