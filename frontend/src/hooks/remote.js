import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'

export function useQuery(path) {
  const [revision, setRevision] = useState(0)
  const [state, setState] = useState({})
  const refresh = useCallback(() => setRevision((value) => value + 1), [])

  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    setState((previous) => ({
      path, loading: true,
      data: previous.path === path ? previous.data : undefined,
    }))
    api(path, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) setState({ path, data })
      })
      .catch((error) => {
        if (!controller.signal.aborted) setState({ path, error })
      })
    return () => controller.abort()
  }, [path, revision])

  const current = state.path === path
  return { ...(current ? state : { loading: !!path }), refresh }
}

export function useDebouncedValue(value, delay = 240) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return debounced
}

export function useAction() {
  const lock = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  async function run(task, onSuccess) {
    if (lock.current) return
    lock.current = true
    setBusy(true)
    setError(null)
    try {
      const result = await task()
      onSuccess(result)
    } catch (failure) {
      setError(failure)
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  return { busy, error, run, clearError: () => setError(null) }
}
