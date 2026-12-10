import { describe, expect, it } from 'vitest'
import { api, clearToken, getToken, post, setToken, setUnauthorizedHandler, ApiError } from './api.js'
import { mockFetch } from '../test/setup.js'

describe('api client', () => {
  it('sends the bearer token and parses JSON', async () => {
    setToken('abc', false)
    const calls = mockFetch({ 'GET /api/x': () => [200, { ok: 1 }] })
    expect(await api('/api/x')).toEqual({ ok: 1 })
    expect(calls[0].headers.Authorization).toBe('Bearer abc')
  })
  it('stores the token in sessionStorage unless the user asks to be remembered', () => {
    setToken('t1', false); expect(sessionStorage.getItem('inclusivestem.token')).toBe('t1'); expect(localStorage.getItem('inclusivestem.token')).toBeNull()
    setToken('t2', true); expect(localStorage.getItem('inclusivestem.token')).toBe('t2'); expect(sessionStorage.getItem('inclusivestem.token')).toBeNull()
    clearToken(); expect(getToken()).toBe('')
  })
  it('turns FastAPI errors into one readable sentence', async () => {
    mockFetch({ 'POST /a': () => [422, { detail: 'Password must be at least 8 characters long.' }], 'POST /b': () => [503, { detail: { message: 'Speech is unavailable.' } }], 'POST /c': () => [500, {}] })
    await expect(post('/a', {})).rejects.toThrow('Password must be at least 8 characters long.')
    await expect(post('/b', {})).rejects.toThrow('Speech is unavailable.')
    await expect(post('/c', {})).rejects.toThrow(/HTTP 500/)
  })
  it('reports an unreachable server clearly', async () => {
    globalThis.fetch = async () => { throw new TypeError('network') }
    await expect(api('/api/x')).rejects.toBeInstanceOf(ApiError)
    await expect(api('/api/x')).rejects.toThrow(/could not be reached/)
  })
  it('calls the unauthorized handler on 401 for signed-in requests only', async () => {
    let n = 0; setUnauthorizedHandler(() => { n++ })
    mockFetch({ 'GET /api/me': () => [401, { detail: 'expired' }], 'POST /api/auth/login': () => [401, { detail: 'bad' }] })
    setToken('tok'); await expect(api('/api/me')).rejects.toThrow(); expect(n).toBe(1)
    await expect(post('/api/auth/login', {})).rejects.toThrow(); expect(n).toBe(1)
  })
})
