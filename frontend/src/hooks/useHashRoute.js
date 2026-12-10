import { useCallback, useEffect, useState } from 'react'

// Tiny hash router: #/<role>/<tab>. Keeps the browser Back button working without a router dependency.
const parse = () => { const [, role = '', tab = ''] = (window.location.hash || '').split('/'); return { role, tab: decodeURIComponent(tab) } }

export default function useHashRoute() {
  const [route, setRoute] = useState(parse)
  useEffect(() => { const on = () => setRoute(parse()); window.addEventListener('hashchange', on); return () => window.removeEventListener('hashchange', on) }, [])
  const go = useCallback((role, tab = '', replace = false) => {
    const h = '#/' + role + (tab ? '/' + encodeURIComponent(tab) : '')
    if (replace) window.history.replaceState(null, '', h); else window.location.hash = h
    setRoute({ role, tab })
  }, [])
  return [route, go]
}
