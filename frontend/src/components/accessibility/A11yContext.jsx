import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, post } from '../../lib/api.js'
import { useAuth } from '../auth/AuthContext.jsx'
import { bodyClasses, fromConfig, loadProfile, saveProfile } from '../../lib/profile.js'

const Ctx = createContext(null)
export const useA11y = () => useContext(Ctx)

const BODY_CLASSES = ['contrast-normal', 'contrast-high', 'theme-light', 'theme-dark', 'font-system', 'font-readable', 'simple',
  'reduce-motion', 'large-targets', 'blind-mode', 'low-vision-mode', 'dyslexia-mode', 'hearing-mode', 'motor-mode', 'hc',
  'focus-mode', 'reduce-clutter', 'no-drag']

// Holds (1) the local display/voice profile and (2) the account's Accessibility Profile resolved by the backend.
export function A11yProvider({ children }) {
  const [profile, setProfile] = useState(loadProfile)
  const [account, setAccount] = useState(null)       // { needs, preferences, share_with_teachers, config }
  const [catalog, setCatalog] = useState(null)
  const { user } = useAuth()

  useEffect(() => {
    saveProfile(profile)
    document.body.classList.remove(...BODY_CLASSES)
    document.body.classList.add(...bodyClasses(profile))
    document.documentElement.style.fontSize = (Number(profile.size) || 17) + 'px'
    document.body.style.setProperty('--lh', profile.lh)
    document.body.style.setProperty('--ls', (Number(profile.lsp) || 0) + 'em')
    document.documentElement.style.colorScheme = profile.theme === 'dark' ? 'dark' : 'light'
  }, [profile])

  const apply = useCallback(resolved => { setAccount(resolved); setProfile(p => fromConfig(p, resolved)) }, [])

  useEffect(() => {
    if (!user) { setAccount(null); return }
    api('/api/accessibility/profile').then(apply).catch(() => {})
    api('/api/accessibility/catalog').then(setCatalog).catch(() => {})
  }, [apply, user?.id])

  const saveAccount = useCallback(async body => { const r = await post('/api/accessibility/profile', body, 'PUT'); apply(r); return r }, [apply])

  const value = useMemo(() => ({ profile, setProfile, account, catalog, saveAccount }), [profile, account, catalog, saveAccount])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
