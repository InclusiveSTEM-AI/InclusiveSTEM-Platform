import { DEFAULT_SHORTCUTS, MODE_INFO, MODE_PRESETS, resetProfile } from '../../lib/profile.js'

const KEY_ACTIONS = [
  ['upload', 'Upload a PDF'],
  ['sample', 'Load a sample'],
  ['learn', 'Open Learn Mode'],
  ['home', 'Go to Home'],
  ['tutor', 'Open AI Tutor'],
  ['help', 'Read shortcuts aloud'],
]

function RangeNumber({ id, label, min, max, step, value, onChange, unit = '', help = '' }) {
  const numeric = Number(value)
  const safe = Number.isFinite(numeric) ? Math.min(max, Math.max(min, numeric)) : min
  const update = raw => {
    if (raw === '') return
    const parsed = Number(raw)
    if (!Number.isFinite(parsed)) return
    onChange(Math.min(max, Math.max(min, parsed)))
  }
  return (
    <div className="range-field">
      <label htmlFor={id}>{label}</label>
      <div className="range-row">
        <input
          id={id}
          type="range"
          min={min}
          max={max}
          step={step}
          value={safe}
          onChange={event => update(event.target.value)}
          aria-describedby={help ? id + '-help' : undefined}
        />
        <input
          type="number"
          min={min}
          max={max}
          step={step}
          value={safe}
          onChange={event => update(event.target.value)}
          aria-label={label + ' numeric value'}
        />
        {unit && <span className="range-unit">{unit}</span>}
      </div>
      {help && <p className="muted" id={id + '-help'}>{help}</p>}
    </div>
  )
}

export default function AccessibilitySettings({ profile, setProfile, voices, speech }) {
  const shortcuts = profile.shortcuts
  const set = patch => setProfile(current => ({ ...current, ...patch }))
  const setMode = id => {
    setProfile(current => {
      const on = !current.modes[id]
      const next = { ...current, modes: { ...current.modes, [id]: on } }
      if (on && MODE_PRESETS[id]) Object.assign(next, MODE_PRESETS[id])
      return next
    })
  }
  const setShortcut = (name, value) => setProfile(current => ({
    ...current,
    shortcuts: { ...current.shortcuts, [name]: value.slice(0, 1).toLowerCase() },
  }))
  const setShortcutToggle = (name, value) => setProfile(current => ({
    ...current,
    shortcuts: { ...current.shortcuts, [name]: value },
  }))

  const keyValues = KEY_ACTIONS.map(([name]) => shortcuts[name]).filter(Boolean)
  const duplicateKeys = keyValues.filter((key, index) => keyValues.indexOf(key) !== index)

  const resetAll = () => {
    if (!window.confirm('Reset all accessibility, voice and shortcut settings to their defaults?')) return
    setProfile(resetProfile())
  }

  return (
    <div className="settings">
      <h2>Accessibility & Voice Settings</h2>
      <p>
        These are preferences, not diagnoses. Combine any modes and settings freely, and reset
        everything at any time. Changes are saved only in this browser.
      </p>

      <section className="card" aria-labelledby="modes-heading">
        <h3 id="modes-heading">Accessibility modes</h3>
        <p className="muted">
          A mode applies a starting set of settings. You can still adjust every value below.
          Turning a mode off leaves your current settings unchanged.
        </p>
        <div className="mode-list">
          {MODE_INFO.map(mode => (
            <label key={mode.id} className={'mode-option' + (profile.modes[mode.id] ? ' on' : '')}>
              <input
                type="checkbox"
                checked={!!profile.modes[mode.id]}
                onChange={() => setMode(mode.id)}
              />
              <span className="mode-copy">
                <b>{mode.title}</b>
                <span>{mode.description}</span>
              </span>
            </label>
          ))}
        </div>
      </section>

      <section className="card" aria-labelledby="reading-heading">
        <h3 id="reading-heading">Reading and low vision</h3>
        <div className="setting-grid">
          <label>
            Colour theme
            <select value={profile.theme} onChange={event => set({ theme: event.target.value })}>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </label>
          <label>
            Contrast
            <select value={profile.contrast} onChange={event => set({ contrast: event.target.value })}>
              <option value="normal">Normal</option>
              <option value="high">High contrast</option>
            </select>
          </label>
          <label>
            Typeface
            <select value={profile.font} onChange={event => set({ font: event.target.value })}>
              <option value="system">System default</option>
              <option value="readable">Readable sans-serif</option>
            </select>
          </label>
        </div>

        <RangeNumber
          id="text-size"
          label="Text size"
          min={14}
          max={28}
          step={1}
          value={profile.size}
          onChange={value => set({ size: value })}
          unit="px"
          help="The whole interface scales with this value. Browser zoom also works."
        />
        <RangeNumber
          id="line-height"
          label="Line spacing"
          min={1.3}
          max={2.4}
          step={0.05}
          value={profile.lh}
          onChange={value => set({ lh: value })}
          unit="×"
        />
        <RangeNumber
          id="letter-spacing"
          label="Letter spacing"
          min={0}
          max={0.16}
          step={0.01}
          value={profile.lsp}
          onChange={value => set({ lsp: value })}
          unit="em"
        />

        <div className="toggle-list">
          <label><input type="checkbox" checked={profile.simple} onChange={event => set({ simple: event.target.checked })} /> Simple reading layout (shorter lines, less decoration)</label>
          <label><input type="checkbox" checked={profile.reducedMotion} onChange={event => set({ reducedMotion: event.target.checked })} /> Reduce motion (the operating-system setting is also respected)</label>
          <label><input type="checkbox" checked={profile.largeTargets} onChange={event => set({ largeTargets: event.target.checked })} /> Larger buttons and form controls</label>
        </div>
      </section>

      <section className="card" aria-labelledby="speech-heading">
        <h3 id="speech-heading">Spoken content, captions and voice</h3>
        <p className="muted">
          The microphone is never started automatically. Speech input starts only when you press
          a “Speak” or “Talk” button (or the configured Spacebar shortcut inside Learn Mode).
        </p>
        <div className="toggle-list">
          <label><input type="checkbox" checked={profile.captions} onChange={event => set({ captions: event.target.checked })} /> Show a text caption of spoken content</label>
          <label><input type="checkbox" checked={profile.autoAnnounce} onChange={event => set({ autoAnnounce: event.target.checked })} /> Read status messages aloud (for example, when a document is ready)</label>
          <label><input type="checkbox" checked={profile.autoReadAnswers} onChange={event => set({ autoReadAnswers: event.target.checked })} /> Read tutor and practice feedback aloud automatically</label>
          <label><input type="checkbox" checked={profile.auto} onChange={event => set({ auto: event.target.checked })} /> Read the first description when a document opens</label>
        </div>

        <div className="setting-grid">
          <label>
            Voice
            <select value={profile.voice} onChange={event => set({ voice: event.target.value })}>
              <option value="">Browser default</option>
              {voices.map(voice => <option key={voice.name} value={voice.name}>{voice.name}</option>)}
            </select>
          </label>
        </div>
        <RangeNumber
          id="speech-rate"
          label="Speaking rate"
          min={0.5}
          max={2}
          step={0.05}
          value={profile.rate}
          onChange={value => set({ rate: value })}
          unit="×"
          help="This changes the browser's text-to-speech voice. It does not change screen-reader speed."
        />
        <RangeNumber
          id="speech-volume"
          label="Speaking volume"
          min={0}
          max={1}
          step={0.05}
          value={profile.volume}
          onChange={value => set({ volume: value })}
        />
        <button
          className="ghost"
          type="button"
          onClick={() => speech.say('This is how the InclusiveSTEM reading voice sounds at the current speed and volume.', 'Voice test')}
        >
          🔊 Test the voice
        </button>
        <button className="ghost" type="button" onClick={speech.stop}>Stop speaking</button>
        <p className="muted">Available voices depend on your browser and operating system.</p>
      </section>

      <section className="card" aria-labelledby="shortcuts-heading">
        <h3 id="shortcuts-heading">Keyboard shortcuts</h3>
        <p className="muted">
          Shortcuts are ignored while you are typing in a text field and when Ctrl, Alt or the
          Windows/Command key is held. Space, R and Escape only apply inside Learn Mode.
        </p>
        <div className="toggle-list">
          <label><input type="checkbox" checked={shortcuts.enabled} onChange={event => setShortcutToggle('enabled', event.target.checked)} /> Enable keyboard shortcuts</label>
        </div>
        <fieldset className="shortcut-fields" disabled={!shortcuts.enabled}>
          <legend>Single-key shortcuts</legend>
          <div className="shortcut-grid">
            {KEY_ACTIONS.map(([name, label]) => (
              <label key={name}>
                {label}
                <input
                  type="text"
                  maxLength={1}
                  value={shortcuts[name] || ''}
                  aria-label={label + ' shortcut key'}
                  onChange={event => setShortcut(name, event.target.value)}
                />
              </label>
            ))}
          </div>
        </fieldset>
        {duplicateKeys.length > 0 && (
          <p className="notice" role="status">
            Two actions use the same key ({[...new Set(duplicateKeys)].join(', ')}). The first match
            will run. Choose different keys to avoid confusion.
          </p>
        )}
        <div className="toggle-list">
          <label><input type="checkbox" checked={shortcuts.space} onChange={event => setShortcutToggle('space', event.target.checked)} /> Spacebar starts and stops listening in Learn Mode</label>
          <label><input type="checkbox" checked={shortcuts.repeat} onChange={event => setShortcutToggle('repeat', event.target.checked)} /> R repeats the last response in Learn Mode</label>
          <label><input type="checkbox" checked={shortcuts.escape} onChange={event => setShortcutToggle('escape', event.target.checked)} /> Escape stops speech in Learn Mode</label>
        </div>
        <button className="ghost" type="button" onClick={() => set({ shortcuts: { ...DEFAULT_SHORTCUTS } })}>Reset shortcuts only</button>
      </section>

      <section className="card" aria-labelledby="privacy-heading">
        <h3 id="privacy-heading">Storage and privacy</h3>
        <p>
          This profile is stored in this browser's local storage under
          {' '}<code>inclusivestem.profile.v3</code>. It is not sent to the practice server.
          Practice history is separate: it is stored locally by the backend under an anonymous
          ID and contains only question attempts and document topic labels.
        </p>
        <button className="ghost" onClick={resetAll}>Reset every accessibility setting</button>
      </section>
    </div>
  )
}
