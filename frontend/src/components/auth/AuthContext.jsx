import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, clearToken, getToken, post, setToken, setUnauthorizedHandler } from '../../lib/api.js'

const Ctx = createContext(null)
export const useAuth = () => useContext(Ctx)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(Boolean(getToken()))
  const [notice, setNotice] = useState('')

  const signOutLocal = useCallback((why = '') => { clearToken(); setUser(null); if (why) setNotice(why) }, [])

  useEffect(() => {
    setUnauthorizedHandler(() => signOutLocal('Your session ended. Please sign in again.'))
    if (!getToken()) return
    api('/api/auth/me').then(setUser).catch(() => clearToken()).finally(() => setLoading(false))
  }, [signOutLocal])

  const value = useMemo(() => ({
    user, loading, notice, clearNotice: () => setNotice(''),
    async login(email, password, remember) {
      const r = await post('/api/auth/login', { email, password })
      setToken(r.token, remember); setNotice(''); setUser(r.user)
    },
    async signup(email, password, display_name, remember) {
      const r = await post('/api/auth/signup', { email, password, display_name })
      setToken(r.token, remember); setNotice(''); setUser(r.user)
    },
    async logout() { try { await post('/api/auth/logout', {}) } catch { /* token may already be invalid */ } signOutLocal() },
    setUser,
  }), [user, loading, notice, signOutLocal])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
