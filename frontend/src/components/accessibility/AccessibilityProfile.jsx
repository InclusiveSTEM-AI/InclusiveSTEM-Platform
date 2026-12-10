import { useEffect, useState } from 'react'
import { useA11y } from './A11yContext.jsx'

const summarise = c => {
  if (!c) return []
  const out = []
  out.push(`Text size ${Math.round(c.display.font_scale * 100)}%, line spacing ${c.display.line_height}, ${c.display.contrast} contrast`)
  if (c.text.simplified) out.push('Simplified language is shown first')
  if (c.text.chunking !== 'full') out.push(`Content is shown ${c.text.chunking === 'single' ? 'one concept at a time' : 'in short sections'}`)
  if (c.audio.read_aloud) out.push('Read aloud is on' + (c.audio.sentence_highlight ? ' with sentence highlighting' : ''))
  if (c.audio.describe_visuals) out.push('Graphs, diagrams and tables are described in words')
  if (c.captions.show) out.push('Captions are shown for everything spoken')
  if (c.graphs.mode.includes('sonification')) out.push('Graphs can be played as sound')
  if (c.diagrams.mode.includes('tactile')) out.push('Tactile-ready diagram files are offered')
  if (c.interaction.keyboard_first) out.push('Keyboard-first navigation')
  if (c.interaction.large_targets) out.push('Larger controls')
  if (c.interaction.no_drag) out.push('No interaction requires dragging')
  if (c.interaction.quick_actions) out.push('Quick action buttons in the tutor')
  if (c.learning.focus_mode) out.push('Focus mode hides extra panels')
  if (c.learning.step_by_step) out.push('Explanations are step by step')
  if (c.learning.show_hints) out.push('Hints are shown by default')
  return out
}

export default function AccessibilityProfile() {
  const { account, catalog, saveAccount } = useA11y()
  const [needs, setNeeds] = useState([])
  const [share, setShare] = useState(false)
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { if (account) { setNeeds(account.needs || []); setShare(Boolean(account.share_with_teachers)) } }, [account])
  const toggle = id => setNeeds(n => n.includes(id) ? n.filter(x => x !== id) : [...n, id])

  const save = async () => {
    setBusy(true); setStatus('')
    try { await saveAccount({ needs, preferences: account?.preferences || {}, share_with_teachers: share }); setStatus('Saved. The interface has been adapted to your profile.') }
    catch (e) { setStatus('Could not save: ' + e.message) } finally { setBusy(false) }
  }

  if (!catalog) return <p className="muted">Loading accessibility options…</p>
  return (
    <section className="card" aria-labelledby="ap-title">
      <h2 id="ap-title">My Accessibility Profile</h2>
      <p className="muted">{catalog.note} Your profile follows your account on any device. You can choose several options at once, for example Low vision + Dyslexia + Motor.</p>
      {catalog.categories.map(cat => (
        <fieldset key={cat.id} className="need-group">
          <legend>{cat.label}</legend>
          <div className="need-grid">
            {cat.needs.map(n => (
              <label key={n.id} className="check">
                <input type="checkbox" checked={needs.includes(n.id)} onChange={() => toggle(n.id)} /> {n.label}
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      <label className="check"><input type="checkbox" checked={share} onChange={e => setShare(e.target.checked)} /> Let my teachers see which supports I use (optional; off by default)</label>
      <div className="element-actions">
        <button className="cta" onClick={save} disabled={busy}>{busy ? 'Saving…' : 'Save profile'}</button>
        <button className="ghost" onClick={() => setNeeds([])}>Clear all choices</button>
      </div>
      <div role="status" aria-live="polite">{status}</div>
      {account?.config && <>
        <h3>What your profile changes</h3>
        {summarise(account.config).length ? <ul>{summarise(account.config).map(x => <li key={x}>{x}</li>)}</ul> : <p className="muted">Default settings. Select options above to adapt the interface.</p>}
      </>}
    </section>
  )
}
