import { Badge } from '@/components/ui/badge'
import type { Side } from '@/lib/api'

const VARIANT = { CT: 'ct', T: 't' } as const

// 阵营标签。children 用在“上半场 CT”这类带说明的写法。
export function SideTag({ side, children }: { side: Side; children?: string }) {
  return <Badge variant={VARIANT[side]}>{children ?? side}</Badge>
}
