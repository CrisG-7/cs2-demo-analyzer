// 示意地图：自绘线稿，不对应任何真实地图。坐标来自定稿原型。
// 次数用同一种颜色的不同透明度表示；文字不加透明度，保证对比度。

// 次数写在方块下方时，用 dy 让文字随字号往下移，手机上字号变大也不会贴住方块。
const CT_POSITIONS = [
  { x: 183, y: 77, count: '×10', textX: 189, textY: 95, dy: '1em', anchor: 'middle' },
  { x: 183, y: 157, count: '×8', textX: 188, textY: 175, dy: '1em', anchor: 'middle' },
  { x: 390, y: 115, count: '×11', textX: 408, textY: 124, dy: 0, anchor: 'start' },
  { x: 410, y: 230, count: '×7', textX: 428, textY: 239, dy: 0, anchor: 'start' },
  { x: 540, y: 90, count: '×9', textX: 545, textY: 108, dy: '1em', anchor: 'middle' },
] as const

const T_ROUTES = [
  { line: 'M180 300V240H90V172', arrow: 'M90 160L83 174H97Z', opacity: 1, count: '×7', textX: 100, textY: 232 },
  { line: 'M225 300V180H318', arrow: 'M330 180L316 173V187Z', opacity: 0.5, count: '×2', textX: 262, textY: 172 },
  { line: 'M265 285H375V175H452V142', arrow: 'M452 130L445 144H459Z', opacity: 0.65, count: '×3', textX: 322, textY: 277 },
]

export function ExampleMap({ labelledBy }: { labelledBy: string }) {
  return (
    <svg role="img" aria-labelledby={labelledBy} viewBox="20 20 560 360" className="block h-auto w-full">
      <path
        d="M0 80H600M0 160H600M0 240H600M0 320H600M100 0V400M200 0V400M300 0V400M400 0V400M500 0V400"
        className="fill-none stroke-raised"
      />
      <path
        d="M40 60H210V130H280V70H440V40H560V190H500V250H560V350H390V300H300V360H120V270H40Z"
        className="fill-none stroke-accent"
        strokeOpacity="0.5"
        strokeWidth="1.5"
      />
      <path
        d="M130 210H210V130M120 270V210M280 130H350V210H440V70M350 210V300M440 210H500"
        className="fill-none stroke-accent"
        strokeOpacity="0.35"
        strokeDasharray="4 5"
      />
      <g className="fill-none stroke-text-dim">
        <rect x="64" y="84" width="104" height="70" />
        <rect x="464" y="66" width="66" height="84" />
      </g>
      <g className="fill-text-2 font-display text-map-site font-bold" textAnchor="middle">
        <text x="116" y="134">B</text>
        <text x="497" y="123">A</text>
      </g>
      {T_ROUTES.map(({ line, arrow, opacity }) => (
        <g key={line} opacity={opacity}>
          <path d={line} className="fill-none stroke-side-t" strokeWidth="3" />
          <path d={arrow} className="fill-side-t" />
        </g>
      ))}
      <g className="font-mono text-map">
        {T_ROUTES.map(({ line, count, textX, textY }) => (
          <text key={line} x={textX} y={textY} className="fill-side-t">
            {count}
          </text>
        ))}
        {CT_POSITIONS.map(({ x, y, count, textX, textY, dy, anchor }) => (
          <g key={count + x} className="fill-side-ct">
            <rect x={x} y={y} width="10" height="10" />
            <text x={textX} y={textY} dy={dy} textAnchor={anchor}>
              {count}
            </text>
          </g>
        ))}
        <g letterSpacing="2">
          <text x="145" y="335" className="fill-side-t">
            T SPAWN
          </text>
          <text x="430" y="315" className="fill-side-ct">
            CT SPAWN
          </text>
        </g>
      </g>
    </svg>
  )
}
