import { useCallback, useEffect, useState } from 'react'
import { api } from '../lib/api.js'

// GET helper: { data, error, loading, reload }. Pass null as path to skip.
export default function useApi(path, deps = []) {
  const [state, setState] = useState({ data: null, error: '', loading: Boolean(path) })
  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!path) { setState({ data: null, error: '', loading: false }); return }
    let live = true
    setState(s => ({ ...s, loading: true, error: '' }))
    api(path).then(data => live && setState({ data, error: '', loading: false }))
      .catch(e => live && setState({ data: null, error: e.message, loading: false }))
    return () => { live = false }
  }, [path, tick, ...deps])
  const reload = useCallback(() => setTick(t => t + 1), [])
  return { ...state, reload }
}
