import { useCallback, useEffect, useState } from 'react'

import { ApiError, request } from './api'

type State<T> = { path: string; data: T | null; error: string | null }

// 读一个接口。pollMs 返回毫秒数时，过这么久再读一次；返回 null 就不再读。
// 定时重读时偶尔失败不影响已经显示的内容，下一次再试。pollMs 要写在组件外面。
export function useApi<T>(path: string, pollMs?: (data: T) => number | null) {
  const [state, setState] = useState<State<T>>({ path, data: null, error: null })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    let last: T | null = null

    async function load() {
      try {
        last = await request<T>(path, { signal: controller.signal })
        if (controller.signal.aborted) return
        setState({ path, data: last, error: null })
      } catch (error) {
        if (controller.signal.aborted) return
        if (last === null) {
          setState({ path, data: null, error: error instanceof ApiError ? error.code : 'request_failed' })
          return
        }
      }
      const wait = pollMs?.(last) ?? null
      if (wait !== null) timer = window.setTimeout(() => void load(), wait)
    }

    void load()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [path, pollMs, attempt])

  const retry = useCallback(() => {
    setState({ path, data: null, error: null })
    setAttempt((n) => n + 1)
  }, [path])

  // 刚换地址时，state 里还是上一个地址的内容，不能拿来显示。
  const current = state.path === path ? state : { data: null, error: null }
  return { data: current.data, error: current.error, retry }
}
