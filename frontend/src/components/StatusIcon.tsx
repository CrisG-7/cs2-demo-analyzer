// 状态前的小图标，12px 线性图标，颜色跟随文字。
const PATHS = {
  done: 'M2.5 6.5 5 9l4.5-6',
  running: 'M10 6a4 4 0 1 1-1.2-2.8M9.5 1v2.5H7',
  waiting: 'M5 6h2',
  attention: 'M6 2v5M6 9.2v.6',
  failed: 'M3 3l6 6M9 3 3 9',
}

export function StatusIcon({ name }: { name: keyof typeof PATHS }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 12 12" className="size-3 shrink-0 fill-none stroke-current" strokeWidth="1.5">
      <path d={PATHS[name]} />
    </svg>
  )
}
