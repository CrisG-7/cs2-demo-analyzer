import { useSyncExternalStore } from 'react'

// 和 Tailwind 的 md 断点一致：768px 以下按手机布局。
const query = window.matchMedia('(max-width: 767.98px)')

function subscribe(onChange: () => void) {
  query.addEventListener('change', onChange)
  return () => query.removeEventListener('change', onChange)
}

export function useIsPhone(): boolean {
  return useSyncExternalStore(subscribe, () => query.matches)
}
