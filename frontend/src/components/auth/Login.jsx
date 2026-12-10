import { useEffect, useRef, useState } from 'react'
import { useAuth } from './AuthContext.jsx'

export default function Login() {
  const { login, signup, notice } = useAuth()
  const [mode, setMode] = useState('login')
  const [form, setForm] = useState({ email: '', password: '', name: '', remember: false })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const errRef = useRef(null)
  const set = patch => setForm(f => ({ ...f, ...patch }))

  useEffect(() => { if (error) errRef.current?.focus() }, [error])

  const submit = async event => {
    event.preventDefault()
    setError(''); setBusy(true)
    try {
      if (mode === 'login') await login(form.email, form.password, form.remember)
      else await signup(form.email, form.password, form.name, form.remember)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  return (
    <main id="main" className="auth-page">
      <section className="auth-card" aria-labelledby="auth-title">
        <p className="brand-mark">InclusiveSTEM AI</p>
        <h1 id="auth-title">{mode === 'login' ? 'Sign in' : 'Create a student account'}</h1>
        <p className="muted">Learn STEM your way.</p>
        {notice && <div className="notice" role="status">{notice}</div>}
        {error && <div className="error-box" role="alert" tabIndex={-1} ref={errRef}>{error}</div>}
        <form onSubmit={submit} noValidate>
          {mode === 'signup' && <label>Your name
            <input autoComplete="name" required value={form.name} onChange={e => set({ name: e.target.value })} />
          </label>}
          <label>Email
            <input type="email" autoComplete="email" required value={form.email} onChange={e => set({ email: e.target.value })} />
          </label>
          <label>Password
            <input type="password" required autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              aria-describedby={mode === 'signup' ? 'pw-help' : undefined}
              value={form.password} onChange={e => set({ password: e.target.value })} />
          </label>
          {mode === 'signup' && <p id="pw-help" className="muted">At least 8 characters, with upper and lower case letters and a digit.</p>}
          <label className="check"><input type="checkbox" checked={form.remember} onChange={e => set({ remember: e.target.checked })} /> Keep me signed in on this device</label>
          <button className="cta" type="submit" disabled={busy}>{busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}</button>
        </form>
        <p>
          {mode === 'login'
            ? <>New here? <button className="link" onClick={() => { setMode('signup'); setError('') }}>Create a student account</button></>
            : <>Already registered? <button className="link" onClick={() => { setMode('login'); setError('') }}>Sign in</button></>}
        </p>
        <p className="muted">Teacher, reviewer and administrator accounts are created by an administrator.</p>
      </section>
    </main>
  )
}
