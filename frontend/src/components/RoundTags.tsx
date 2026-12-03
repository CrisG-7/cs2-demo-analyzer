import { Badge } from '@/components/ui/badge'

type RoundTagsProps = { shown: string[]; more?: number }

// 回合标签（只展示，不可点）。没有逐个列出的回合显示为 +3。
export function RoundTags({ shown, more }: RoundTagsProps) {
  return (
    <span className="mt-2 flex flex-wrap gap-1">
      {shown.map((round) => (
        <Badge key={round} variant="round">
          {round}
        </Badge>
      ))}
      {more ? <Badge variant="round">{`+${more}`}</Badge> : null}
    </span>
  )
}
