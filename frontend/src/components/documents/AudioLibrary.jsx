import { useEffect, useMemo, useState } from 'react'

// An audio library built from the same lesson data used by Learn Mode. Text is
// always visible, so nothing depends on hearing alone. No audio file is stored;
// playback uses the browser's speech synthesis and can be stopped at any time.
const CATEGORY_ORDER = ['Overview', 'Sections', 'Concepts', 'Equations', 'Key points']

function conceptSpeech(concept) {
  return [
    concept.name + '.',
    concept.simple_meaning,
    concept.why_it_matters && 'Why it matters: ' + concept.why_it_matters,
    concept.connection,
  ].filter(Boolean).join(' ')
}

export default function AudioLibrary({ doc, api, speech, profile, setProfile }) {
  const [lesson, setLesson] = useState(null)
  const [err, setErr] = useState('')
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('All')
  const [downloaded, setDownloaded] = useState('')

  useEffect(() => {
    setLesson(null); setErr(''); setSearch(''); setCategory('All'); setDownloaded('')
    if (doc) {
      api('/api/learn/' + doc.id)
        .then(setLesson)
        .catch(error => setErr('Could not load the lesson for audio (' + error.message + ').'))
    }
  }, [doc?.id])

  const items = useMemo(() => {
    if (!lesson) return []
    const out = []
    const add = (id, categoryName, title, text) => {
      const clean = (text || '').replace(/\s+/g, ' ').trim()
      if (clean) out.push({ id, category: categoryName, title, text: clean })
    }
    add('summary', 'Overview', 'Document summary', lesson.summary_speak || lesson.overview)
    ;(lesson.sections || []).forEach(section => add('section-' + section.id, 'Sections', section.title, section.speak))
    ;(lesson.concepts || []).forEach((concept, index) => add('concept-' + index, 'Concepts', concept.name, conceptSpeech(concept)))
    ;(lesson.equations || []).forEach((equation, index) => {
      const text = [equation.spoken, equation.what_it_says].filter(Boolean).join(' ')
      add('equation-' + index, 'Equations', 'Equation ' + (index + 1) + ' on page ' + equation.page, text)
    })
    add('takeaways', 'Key points', 'Key takeaways', (lesson.takeaways || []).map(item => item.text || item).join(' '))
    return out
  }, [lesson])

  const categories = ['All', ...CATEGORY_ORDER.filter(name => items.some(item => item.category === name))]
  const filtered = items.filter(item => {
    const matchesCategory = category === 'All' || item.category === category
    const term = search.trim().toLowerCase()
    const matchesSearch = !term || (item.title + ' ' + item.text).toLowerCase().includes(term)
    return matchesCategory && matchesSearch
  })

  const downloadTranscript = () => {
    if (!doc || items.length === 0) return
    const text = [
      'InclusiveSTEM AI — audio transcript',
      'Document: ' + doc.name,
      'Generated from the processed document. Text is the authoritative transcript.',
      '',
      ...items.map(item => '[' + item.category + '] ' + item.title + '\n' + item.text + '\n'),
    ].join('\n')
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = 'inclusivestem-transcript-' + doc.id + '.txt'
    document.body.appendChild(anchor)
    anchor.click()
    anchor.remove()
    URL.revokeObjectURL(url)
    setDownloaded('Transcript downloaded as a plain text file.')
  }

  if (!doc) {
    return (
      <>
        <h2>Audio Library</h2>
        <div className="empty">Open a document from Home or Analysis to build its audio library.</div>
      </>
    )
  }
  if (err) return <><h2>Audio Library</h2><div className="error-box" role="alert"><p>{err}</p></div></>
  if (!lesson) return <><h2>Audio Library</h2><p className="status-line" role="status"><span className="spinner" /> Building the audio library…</p></>

  return (
    <div className="audio-library">
      <h2>Audio Library</h2>
      <p>
        Listen to the document's summary, sections, concepts, equations and key points. Every
        track has a visible transcript; nothing is audio-only. Playback uses your browser's
        speech synthesis and does not download an audio recording.
      </p>

      <section className="card audio-controls" aria-labelledby="audio-controls-heading">
        <h3 id="audio-controls-heading">Playback and transcript</h3>
        <div className="control-grid">
          <label>
            Search the transcript
            <input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search words or topics" />
          </label>
          <label>
            Reading speed
            <select value={profile.rate} onChange={event => setProfile(current => ({ ...current, rate: Number(event.target.value) }))}>
              {[0.75, 1, 1.25, 1.5, 1.75, 2].map(value => <option key={value} value={value}>{value}×</option>)}
            </select>
          </label>
        </div>
        <div className="lab-actions">
          <button className="ghost" onClick={speech.stop}>⏹ Stop playback</button>
          <button className="ghost" onClick={downloadTranscript}>⬇ Download transcript (.txt)</button>
          {downloaded && <span className="muted" role="status">{downloaded}</span>}
        </div>
        {speech.speech !== 'idle' ? (
          <p className="status-line" role="status">
            🔊 {speech.speech === 'paused' ? 'Paused' : 'Reading aloud'}
            {speech.reading && <> — <b>{speech.reading}</b></>}
          </p>
        ) : (
          <p className="muted">Nothing is playing. Choose any item below; the microphone is never activated here.</p>
        )}
        {!window.speechSynthesis && (
          <p className="notice">This browser does not support speech synthesis. All transcripts remain available.</p>
        )}
      </section>

      <div className="compare-controls" role="group" aria-label="Filter audio library by category">
        {categories.map(name => (
          <button
            key={name}
            type="button"
            className={category === name ? 'on' : ''}
            aria-pressed={category === name}
            onClick={() => setCategory(name)}
          >
            {name}
          </button>
        ))}
      </div>

      {filtered.length === 0 && <div className="empty">No transcript items match that search.</div>}

      <ol className="audio-list">
        {filtered.map(item => (
          <li key={item.id} className="card audio-item">
            <div className="audio-head">
              <div>
                <span className="tag">{item.category}</span>
                <h3>{item.title}</h3>
              </div>
              <button className="cta" onClick={() => speech.say(item.text, item.title)}>🔊 Play</button>
            </div>
            <p className="audio-transcript">{item.text}</p>
          </li>
        ))}
      </ol>

      <p className="muted">
        Audio is generated by the browser, so pronunciation varies by voice. The transcript above
        is the reliable text version. Content comes from the processed document and its existing
        explanations; no new facts are added here.
      </p>
    </div>
  )
}
