import '@testing-library/jest-dom/vitest'
import { afterEach, beforeEach, vi } from 'vitest'
import { cleanup } from '@testing-library/react'

beforeEach(() => { sessionStorage.clear(); localStorage.clear(); window.location.hash = '' })
afterEach(() => { cleanup(); vi.restoreAllMocks() })

// A tiny fetch router: routes = { 'METHOD /path': (body) => [status, json] }
export function mockFetch(routes) {
  const calls = []
  globalThis.fetch = vi.fn(async (url, opts = {}) => {
    const path = String(url).replace(/^https?:\/\/[^/]+/, '').split('?')[0]
    const key = (opts.method || 'GET') + ' ' + path
    calls.push({ key, body: opts.body ? JSON.parse(opts.body) : null, headers: opts.headers || {} })
    const handler = routes[key]
    if (!handler) return new Response(JSON.stringify({ detail: 'unmocked ' + key }), { status: 404 })
    const [status, body] = handler(opts.body ? JSON.parse(opts.body) : null)
    return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
  })
  return calls
}
window.scrollTo = () => {}
