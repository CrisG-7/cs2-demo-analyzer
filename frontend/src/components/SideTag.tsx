import { Badge } from '@/components/ui/badge'

const TEXT = { ct: 'CT', t: 'T' } as const

export function SideTag({ side }: { side: keyof typeof TEXT }) {
  return <Badge variant={side}>{TEXT[side]}</Badge>
}
