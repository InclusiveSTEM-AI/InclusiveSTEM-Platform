import { useEffect, useRef } from 'react'

// Shared frame for teacher / reviewer / admin: heading, tab navigation, focus management.
export default function StaffShell({ role, title, tabs, route, go, children }) {
  const tab = tabs.some(t => t[0] === route.tab) ? route.tab : tabs[0][0]
  const main = useRef(null)
  useEffect(() => { document.title = tabs.find(t => t[0] === tab)[1] + ' · ' + title + ' · InclusiveSTEM AI'; main.current?.focus() }, [tab])
  return <>
    <header className="top"><h1 className="brand">{title}</h1>
      <nav aria-label={title + ' sections'} className="tabs">
        {tabs.map(([id, label]) => <button key={id} className={'tab' + (id === tab ? ' active' : '')} aria-current={id === tab ? 'page' : undefined}
          onClick={() => go(role, id)}>{label}</button>)}
      </nav></header>
    <main id="main" tabIndex={-1} ref={main} className="staff-main">{children(tab)}</main>
  </>
}

export function Loading({ state }) {
  if (state.loading) return <p role="status"><span className="spinner" /> Loading…</p>
  if (state.error) return <div className="error-box" role="alert">{state.error}</div>
  return null
}

export const NA = 'Evaluation data not available'
