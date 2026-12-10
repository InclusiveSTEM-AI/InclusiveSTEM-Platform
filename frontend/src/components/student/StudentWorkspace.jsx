import { useEffect, useRef, useState } from 'react'
import Learn from '../documents/Learn.jsx'
import Compare from '../documents/Compare.jsx'
import AITutor from '../tutor/AITutor.jsx'
import Practice from '../practice/Practice.jsx'
import InteractiveLab from '../labs/InteractiveLab.jsx'
import AudioLibrary from '../documents/AudioLibrary.jsx'
import QualityReport from '../documents/QualityReport.jsx'
import AccessibilitySettings from '../accessibility/AccessibilitySettings.jsx'
import AccessibilityProfile from '../accessibility/AccessibilityProfile.jsx'
import { useA11y } from '../accessibility/A11yContext.jsx'
import Home from '../documents/Home.jsx'
import Analysis from '../documents/Analysis.jsx'
import Explorer from '../documents/Explorer.jsx'
import About from './About.jsx'
import StudentDashboard from '../dashboard/StudentDashboard.jsx'
import { api, post, upload as uploadForm } from '../../lib/api.js'

const TABS = [
  ['Home', 'Home'],
  ['Dashboard', 'My Progress'],
  ['Analysis', 'Analysis'],
  ['Learn', 'Learn'],
  ['Tutor', 'AI Tutor'],
  ['Practice', 'Practice'],
  ['Labs', 'Interactive Labs'],
  ['Comparison', 'Comparison'],
  ['Explorer', 'Explorer'],
  ['Audio', 'Audio Library'],
  ['Quality', 'Accessibility Report'],
  ['Accessibility', 'My Accessibility'],
  ['About', 'About'],
]

const speechChunks = text => {
  const chunks = []
  String(text || '').split(/(?<=[.!?])\s+/).forEach(sentence => {
    const last = chunks.length - 1
    if (last >= 0 && (chunks[last] + ' ' + sentence).length < 220) chunks[last] += ' ' + sentence
    else if (sentence.trim()) chunks.push(sentence.trim())
  })
  return chunks
}

const keyName = key => {
  if (!key) return 'no key'
  if (key === '?') return 'the question mark key'
  if (key === ' ') return 'the Spacebar'
  return key.toUpperCase()
}

export default function StudentWorkspace({ route, go }) {
  const [tab, setTab] = useState(() => (TABS.some(t => t[0] === route?.tab) ? route.tab : 'Home'))
  useEffect(() => { if (route?.tab !== tab) go?.('student', tab) }, [tab])
  useEffect(() => { if (TABS.some(t => t[0] === route?.tab) && route.tab !== tab) setTab(route.tab) }, [route?.tab])
  const [doc, setDoc] = useState(null)
  const [docs, setDocs] = useState([])
  const [samples, setSamples] = useState([])
  const [filter, setFilter] = useState('all')
  const [msg, setMsg] = useState('')
  const [stage, setStage] = useState('')
  const [spoken, setSpoken] = useState({ chunks: [], i: -1 })
  const [practiceSeed, setPracticeSeed] = useState(null)
  const [proc, setProc] = useState('idle')
  const [procErr, setProcErr] = useState('')
  const [speech, setSpeech] = useState('idle')
  const [reading, setReading] = useState('')
  const [caption, setCaption] = useState('')
  const { profile, setProfile, account } = useA11y()
  const [voices, setVoices] = useState([])
  const [health, setHealth] = useState(null)
  const [focusEl, setFocusEl] = useState(null)
  const [tutorSeed, setTutorSeed] = useState(null)

  const fileRef = useRef(null)
  const mainRef = useRef(null)
  const speechToken = useRef(0)
  const previousTab = useRef(tab)
  const kb = useRef({})


  useEffect(() => {
    const load = () => setVoices(window.speechSynthesis?.getVoices() || [])
    load()
    if (window.speechSynthesis) window.speechSynthesis.onvoiceschanged = load
    return () => {
      if (window.speechSynthesis) window.speechSynthesis.onvoiceschanged = null
    }
  }, [])

  useEffect(() => {
    api('/api/documents').then(setDocs).catch(() => setMsg('Backend not reachable. Start it on port 8000.'))
  }, [doc])

  useEffect(() => {
    api('/api/samples').then(data => setSamples(data.samples || [])).catch(() => {})
  }, [])

  useEffect(() => {
    api('/api/capabilities').then(setHealth).catch(() => setHealth(null))
  }, [doc])


  // Move focus to the new page content after a navigation change, unless the
  // change came from a source jump (which focuses the cited element instead).
  useEffect(() => {
    if (previousTab.current === tab) return
    previousTab.current = tab
    if (tab === 'Explorer' && focusEl) return
    const timer = setTimeout(() => {
      mainRef.current?.focus({ preventScroll: true })
      window.scrollTo(0, 0)
    }, 30)
    return () => clearTimeout(timer)
  }, [tab, focusEl])

  // Focus a cited element in the Explorer after a source jump.
  useEffect(() => {
    if (tab !== 'Explorer' || !focusEl) return
    const timer = setTimeout(() => {
      const node = document.getElementById('el-' + focusEl)
      if (node) {
        node.focus({ preventScroll: true })
        node.scrollIntoView({ block: 'center', behavior: profile.reducedMotion ? 'auto' : 'smooth' })
      }
    }, 80)
    return () => clearTimeout(timer)
  }, [tab, focusEl, doc?.id, profile.reducedMotion])

  const say = (raw, label = '') => {
    const text = String(raw || '').trim()
    if (!text) return
    if (!window.speechSynthesis || typeof window.SpeechSynthesisUtterance === 'undefined') {
      setMsg('Speech synthesis is not supported in this browser. All content is still available as text.')
      return
    }
    speechToken.current += 1
    const token = speechToken.current
    try { window.speechSynthesis.cancel() } catch { /* ignore */ }
    const chunks = speechChunks(text)
    if (chunks.length === 0) return
    setCaption(text)
    setSpoken({ chunks, i: 0 })
    setReading(label)
    setSpeech('speaking')
    const voice = voices.find(item => item.name === profile.voice) || null
    chunks.forEach((chunk, index) => {
      const utterance = new SpeechSynthesisUtterance(chunk)
      utterance.lang = 'en-US'
      utterance.rate = Math.min(2, Math.max(0.5, Number(profile.rate) || 1))
      utterance.volume = Math.min(1, Math.max(0, Number(profile.volume) || 0))
      utterance.voice = voice
      utterance.onstart = () => { if (speechToken.current === token) setSpoken({ chunks, i: index }) }
      if (index === chunks.length - 1) {
        utterance.onend = () => {
          if (speechToken.current === token) { setSpeech('idle'); setReading(''); setSpoken(s => ({ ...s, i: -1 })) }
        }
        utterance.onerror = () => {
          if (speechToken.current === token) {
            setSpeech('idle'); setReading('')
            setMsg('The browser could not finish speaking. The text remains available above.')
          }
        }
      }
      window.speechSynthesis.speak(utterance)
    })
  }

  const pause = () => { window.speechSynthesis?.pause(); setSpeech('paused') }
  const resume = () => { window.speechSynthesis?.resume(); setSpeech('speaking') }
  const stop = () => {
    speechToken.current += 1
    try { window.speechSynthesis?.cancel() } catch { /* ignore */ }
    setSpeech('idle'); setReading(''); setSpoken(s => ({ ...s, i: -1 }))
  }
  const speechCtl = { say, pause, resume, stop, speech, reading }

  const announce = text => setMsg(text)

  const shortcutsEnabled = profile.shortcuts.enabled !== false
  const shortcutText = () => {
    const keys = profile.shortcuts
    if (!keys.enabled) return 'Keyboard shortcuts are turned off. You can turn them on in Accessibility settings.'
    const parts = []
    if (keys.upload) parts.push('Press ' + keyName(keys.upload) + ' to upload a PDF')
    if (keys.sample) parts.push('Press ' + keyName(keys.sample) + ' to load a sample document')
    if (keys.learn) parts.push('Press ' + keyName(keys.learn) + ' to open Learn Mode')
    if (keys.home) parts.push('Press ' + keyName(keys.home) + ' to go Home')
    if (keys.tutor) parts.push('Press ' + keyName(keys.tutor) + ' to open the AI Tutor')
    if (keys.help) parts.push('Press ' + keyName(keys.help) + ' to hear these shortcuts again')
    const learn = []
    if (keys.space) learn.push('Space to start or stop listening')
    if (keys.repeat) learn.push('R to repeat the last response')
    if (keys.escape) learn.push('Escape to stop speech')
    return 'Keyboard shortcuts. ' + parts.join('. ') + '. In Learn Mode: ' + (learn.length ? learn.join(', ') : 'the on-screen buttons work without shortcuts') + '. Shortcuts are ignored while you are typing.'
  }

  const changeTab = (next, seed = null) => {
    setPracticeSeed(seed)
    setTab(next)
    setFocusEl(null)
    setMsg('')
  }

  const openSource = elementId => {
    setFilter('all')
    setFocusEl(elementId)
    setTab('Explorer')
    setMsg('Showing the cited element in Content Explorer.')
  }

  const askAboutElement = element => {
    setTutorSeed({ key: Date.now(), question: 'Explain this ' + element.type + ' in simpler language.', elementId: element.id })
    setTab('Tutor')
    setMsg('')
  }

  const spokenText = element => element?.rep?.[profile.detail === 'short' ? 'short' : 'detailed'] || element?.rep?.short || ''

  const openDoc = result => {
    setDoc(result)
    setProc('done')
    setProcErr('')
    setTab('Analysis')
    setFocusEl(null)
    const guide = 'Your document is ready: ' + result.name + '. It has ' + result.pages + ' page(s) and '
      + result.elements.length + ' content block(s). Open Learn Mode, the AI Tutor, Adaptive Practice or the Audio Library from the navigation.'
    announce('Document ready: ' + result.name + '.')
    const first = result.elements?.[0]
    if (profile.auto && first) say(spokenText(first) + ' ' + guide, 'Document summary')
    else if (profile.autoAnnounce || profile.modes.blind) say(guide, 'Document ready')
  }

  const runProc = async fn => {
    setProc('processing')
    setProcErr('')
    setStage('uploading')
    setTab('Analysis')
    announce('Processing your document. The current stage is shown on this page.')
    if (profile.autoAnnounce || profile.modes.blind) say('Processing your document. This may take a little while for scanned pages.', 'Processing')
    try {
      const summary = await fn()
      let status = summary
      while (status.status !== 'processed' && status.status !== 'failed') {
        await new Promise(resolve => setTimeout(resolve, 900))
        status = await api('/api/documents/' + summary.id + '/status')
        setStage(status.stage)
      }
      if (status.status === 'failed') throw new Error(status.error || 'The document could not be processed.')
      openDoc(await api('/api/documents/' + summary.id))
    } catch (error) {
      setProc('error')
      setProcErr(error.message)
      announce('Sorry, this document could not be processed. ' + error.message)
      if (profile.autoAnnounce || profile.modes.blind) say('Sorry, this document could not be processed. ' + error.message, 'Processing error')
    }
  }

  const upload = event => {
    const file = event.target.files?.[0]
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    runProc(() => uploadForm('/api/documents', form))
    event.target.value = ''
  }

  const loadSample = id => runProc(() => post('/api/samples/' + id, {}))
  const pickFile = () => {
    setMsg('')
    announce('Opening the file browser. Choose a PDF document.')
    fileRef.current?.click()
  }
  const useSample = () => {
    if (samples[0]) loadSample(samples[0].id)
    else announce('No sample documents are available yet.')
  }
  const goLearn = () => {
    if (doc) {
      changeTab('Learn')
      announce('Learn Mode. Use the Talk button to say a topic or ask a question.')
    } else {
      changeTab('Home')
      announce('Please open a document first. Press ' + keyName(profile.shortcuts.upload) + ' to choose a PDF, or use a sample.')
    }
  }
  const goHome = () => { changeTab('Home'); announce('Home. Open a PDF or try a sample document.') }
  const goTutor = () => {
    changeTab('Tutor')
    announce(doc ? 'AI Tutor. Type a question or choose Speak question.' : 'AI Tutor. Open a document first, then ask a question.')
  }
  const help = () => { const text = shortcutText(); setMsg(text); say(text, 'Keyboard shortcuts') }
  const readPage = () => {
    const content = (mainRef.current?.innerText || '').replace(/\s+/g, ' ').trim()
    if (!content) return say('There is no page content to read yet.', 'Current page')
    say(content.length > 12000 ? content.slice(0, 12000) + ' The page continues. Read the rest with your screen reader or navigate to the section you need.' : content, 'Current page')
  }

  kb.current = { pickFile, useSample, goLearn, goHome, goTutor, help }

  useEffect(() => {
    const onKey = event => {
      const element = event.target
      const tag = element?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || element?.isContentEditable) return
      if (event.altKey || event.ctrlKey || event.metaKey || event.repeat) return
      const keys = profile.shortcuts
      if (!keys.enabled) return
      const key = (event.key || '').toLowerCase()
      const fire = (value, action) => {
        if (value && key === value.toLowerCase()) {
          event.preventDefault()
          action()
          return true
        }
        return false
      }
      if (fire(keys.upload, () => kb.current.pickFile())) return
      if (fire(keys.sample, () => kb.current.useSample())) return
      if (fire(keys.learn, () => kb.current.goLearn())) return
      if (fire(keys.home, () => kb.current.goHome())) return
      if (fire(keys.tutor, () => kb.current.goTutor())) return
      if (fire(keys.help, () => kb.current.help())) return
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [profile.shortcuts])

  const setSize = delta => setProfile(current => {
    const base = delta === 0 ? 17 : (Number(current.size) || 17) + delta
    return { ...current, size: Math.max(14, Math.min(28, base)) }
  })

    const liveShortcuts = profile.shortcuts

  return (
    <>
      <a className="skip-link" href="#main">Skip to main content</a>
      <input
        type="file"
        accept=".pdf,application/pdf"
        ref={fileRef}
        onChange={upload}
        style={{ position: 'absolute', width: 1, height: 1, opacity: 0, pointerEvents: 'none' }}
        aria-hidden="true"
        tabIndex={-1}
      />

      <header>
        <nav aria-label="Main navigation">
          <span className="brand">InclusiveSTEM AI</span>
          <div className="nav-tabs">
            {TABS.map(([id, label]) => (
              <button
                key={id}
                type="button"
                className={tab === id ? 'on' : ''}
                aria-current={tab === id ? 'page' : undefined}
                onClick={() => changeTab(id)}
              >
                {label}
              </button>
            ))}
          </div>
        </nav>

        <div className="kbd-hint" role="note">
          <span>
            ⌨ {shortcutsEnabled
              ? <>Shortcuts: <kbd>{liveShortcuts.upload || '—'}</kbd> upload · <kbd>{liveShortcuts.sample || '—'}</kbd> sample · <kbd>{liveShortcuts.learn || '—'}</kbd> learn · <kbd>{liveShortcuts.tutor || '—'}</kbd> tutor · <kbd>{liveShortcuts.help || '—'}</kbd> help. In Learn: Space talk · R repeat · Esc stop.</>
              : 'Keyboard shortcuts are turned off.'}
          </span>
          <span className="kbd-actions">
            <button className="ghost" onClick={help} aria-label="Read the keyboard shortcuts aloud">🔊 Shortcuts</button>
            <button className="ghost" onClick={() => changeTab('Accessibility')}>Change shortcuts</button>
          </span>
        </div>

        <div className="a11y-bar" aria-label="Quick accessibility controls">
          <strong>Accessibility</strong>
          <span className="a11y-group">Text size
            <button onClick={() => setSize(-1)} aria-label="Decrease text size">A−</button>
            <button onClick={() => setSize(0)} aria-label="Reset text size to 17 pixels">A</button>
            <button onClick={() => setSize(1)} aria-label="Increase text size">A+</button>
          </span>
          <button
            className={profile.contrast === 'high' ? 'active' : ''}
            aria-pressed={profile.contrast === 'high'}
            onClick={() => setProfile(current => ({ ...current, contrast: current.contrast === 'high' ? 'normal' : 'high' }))}
          >
            High contrast
          </button>
          <button
            className={profile.theme === 'dark' ? 'active' : ''}
            aria-pressed={profile.theme === 'dark'}
            onClick={() => setProfile(current => ({ ...current, theme: current.theme === 'dark' ? 'light' : 'dark' }))}
          >
            Dark theme
          </button>
          <button
            className={profile.reducedMotion ? 'active' : ''}
            aria-pressed={profile.reducedMotion}
            onClick={() => setProfile(current => ({ ...current, reducedMotion: !current.reducedMotion }))}
          >
            Reduce motion
          </button>
          <button
            className={profile.captions ? 'active' : ''}
            aria-pressed={profile.captions}
            onClick={() => setProfile(current => ({ ...current, captions: !current.captions }))}
          >
            Captions
          </button>
          <button className="ghost" onClick={readPage}>🔊 Read this page</button>
          <button className="ghost" onClick={stop}>Stop</button>
          <button className="ghost" onClick={() => changeTab('Accessibility')}>All settings</button>
        </div>
      </header>

      {speech !== 'idle' && !profile.captions && (
        <div className="status-line speech-status" role="status">
          🔊 {speech === 'paused' ? 'Paused' : 'Reading aloud'}{reading && <> — <b>{reading}</b></>}{' '}
          {speech === 'speaking'
            ? <button className="ghost" onClick={pause}>Pause</button>
            : <button className="ghost" onClick={resume}>Resume</button>}
          <button className="ghost" onClick={stop}>Stop</button>
        </div>
      )}

      {profile.sentenceHighlight && speech !== 'idle' && spoken.chunks.length > 0 && (
        <div className="highlight-panel" role="region" aria-label="Text being read aloud, current sentence highlighted">
          {spoken.chunks.map((chunk, k) => <span key={k} className={k === spoken.i ? 'hl' : ''} aria-current={k === spoken.i ? 'true' : undefined}>{chunk} </span>)}
        </div>
      )}

      {profile.captions && caption && (
        <div className="caption-bar" role="region" aria-label="Spoken text captions">
          <div className="caption-head">
            <b>💬 Spoken text caption</b>
            {reading && <span className="muted"> — {reading}</span>}
            <span className="caption-actions">
              {speech === 'speaking' && <button className="ghost" onClick={pause}>Pause</button>}
              {speech === 'paused' && <button className="ghost" onClick={resume}>Resume</button>}
              {speech !== 'idle' && <button className="ghost" onClick={stop}>Stop</button>}
              <button className="ghost" onClick={() => setCaption('')} aria-label="Hide the caption">×</button>
            </span>
          </div>
          <p>{caption}</p>
        </div>
      )}

      <main id="main" ref={mainRef} tabIndex={-1}>
        {msg && <div className="notice" role="status">{msg}</div>}

        {tab === 'Home' && <Home samples={samples} docs={docs} caps={health} shortcuts={liveShortcuts} pickFile={pickFile}
          loadSample={loadSample} onUseSample={useSample} goLearn={goLearn} goTutor={goTutor} onNavigate={changeTab} doc={doc}
          announce={announce} openDocById={id => api('/api/documents/' + id).then(openDoc).catch(error => announce('Could not open the document: ' + error.message))} />}

        {tab === 'Dashboard' && <StudentDashboard doc={doc} onNavigate={changeTab} />}

        {tab === 'Analysis' && <Analysis proc={proc} procErr={procErr} stage={stage} doc={doc} onNavigate={changeTab}
          onReset={() => { setProc('idle'); changeTab('Home') }} />}

        {tab === 'Learn' && <Learn
          doc={doc}
          api={api}
          speech={speechCtl}
          shortcuts={profile.shortcuts}
          onSource={openSource}
          onNavigate={changeTab}
          cfg={account?.config}
        />}

        {tab === 'Tutor' && <AITutor
          doc={doc}
          api={api}
          speech={speechCtl}
          profile={profile}
          onSource={openSource}
          seed={tutorSeed}
        />}

        {tab === 'Practice' && <Practice
          seed={practiceSeed}
          doc={doc}
          api={api}
          speech={speechCtl}
          profile={profile}
          onNavigate={changeTab}
        />}

        {tab === 'Labs' && <InteractiveLab profile={profile} speech={speechCtl} />}

        {tab === 'Comparison' && <Compare doc={doc} api={api} say={say} />}

        {tab === 'Explorer' && <Explorer doc={doc} filter={filter} setFilter={setFilter} focusEl={focusEl} spokenText={spokenText}
          say={say} stop={stop} onAsk={askAboutElement} profile={profile} />}

        {tab === 'Audio' && <AudioLibrary
          doc={doc}
          api={api}
          speech={speechCtl}
          profile={profile}
          setProfile={setProfile}
        />}

        {tab === 'Quality' && <QualityReport doc={doc} api={api} onSource={openSource} />}

        {tab === 'Accessibility' && <>
          <AccessibilityProfile />
          <h2>Display, voice and shortcuts</h2>
          <AccessibilitySettings profile={profile} setProfile={setProfile} voices={voices} speech={speechCtl} />
        </>}

        {tab === 'About' && <About caps={health} shortcutText={shortcutText} onNavigate={changeTab} />}
      </main>

      <footer className="site-footer">
        <p>InclusiveSTEM AI is a research platform under evaluation. It supports learning but does not replace teachers, accessible-format specialists or an accessibility audit.</p>
        <p>
          <button className="link" onClick={() => changeTab('Accessibility')}>Accessibility settings</button>
          {' · '}
          <button className="link" onClick={() => changeTab('About')}>Limitations</button>
          {' · '}
          <button className="link" onClick={() => changeTab('Quality')}>Accessibility report</button>
        </p>
      </footer>
    </>
  )
}
