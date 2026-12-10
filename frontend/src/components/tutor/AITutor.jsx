import { useEffect, useRef, useState } from 'react'
import useSpeechInput from '../../hooks/useVoice.js'

// Document-grounded tutor. Answers come from /api/tutor, which retrieves
// passages from the processed document and optionally calls an LLM. The UI
// never presents local retrieval as an LLM answer: provider and demo mode are
// always shown, and every retrieved passage is listed with its page.
const MODES = [
  { id: 'standard', label: 'Explain', hint: 'A clear explanation grounded in the document.' },
  { id: 'simple', label: 'Simpler', hint: 'Shorter sentences and everyday words.' },
  { id: 'detail', label: 'More detail', hint: 'A fuller explanation with the relevant details.' },
  { id: 'steps', label: 'Step by step', hint: 'A numbered worked solution.' },
  { id: 'hint', label: 'Give a hint', hint: 'A hint that does not reveal the final answer.' },
  { id: 'example', label: 'Give an example', hint: 'A concrete example, labelled when it is general knowledge.' },
  { id: 'practice', label: 'Practice question', hint: 'One question generated from the document, without revealing the answer.' },
  { id: 'check', label: 'Check my answer', hint: 'Checks an answer only against the document excerpts.' },
  { id: 'explain_equation', label: 'Explain this equation', hint: 'Explains the first equation, or the one you chose in the Explorer.' },
  { id: 'explain_graph', label: 'Explain this graph', hint: 'Explains the first graph, using only extracted data.' },
  { id: 'explain_diagram', label: 'Explain this diagram', hint: 'Explains the first diagram from its extracted description.' },
]

const QUICK = [
  ['Explain again', 'standard', 'Please explain that again.'],
  ['Make it simpler', 'simple', 'Make that simpler.'],
  ['Give an example', 'example', 'Give me an example.'],
  ['Show steps', 'steps', 'Show me the steps.'],
  ["I don't understand", 'simple', "I don't understand. Please explain it in simpler words."],
]

const SUGGESTIONS = [
  'Summarize this document.',
  'Explain the main idea in simpler language.',
  'What equations or data are in this document?',
  'Give me a hint for solving the main problem.',
]

const STATUS_LABEL = {
  PASS: 'Supported by sources',
  WARNING: 'Review recommended',
  FAILED: 'Check failed',
  NOT_EVALUATED: 'Not evaluated',
}

function SourceList({ sources, onSource }) {
  if (!sources?.length) return null
  return (
    <details className="sources" open>
      <summary>Document sources ({sources.length})</summary>
      <ol className="source-list">
        {sources.map(source => (
          <li key={source.id} className="source">
            <div className="source-head">
              <b>{source.label || 'Source ' + source.id}</b>
              <span className="muted">
                {source.type || 'content'}
                {source.page != null ? ` · page ${source.page}` : ''}
                {source.element_id ? ` · ${source.element_id}` : ''}
              </span>
            </div>
            {source.section && <p className="muted">Section: {source.section}</p>}
            <blockquote>{source.excerpt}</blockquote>
            {source.element_id && onSource && (
              <button className="ghost" onClick={() => onSource(source.element_id)}>
                Open {source.element_id} in Explorer
              </button>
            )}
          </li>
        ))}
      </ol>
    </details>
  )
}

export default function AITutor({ doc, api, speech, profile, onSource, seed }) {
  const [status, setStatus] = useState(null)
  const [mode, setMode] = useState('standard')
  const [messages, setMessages] = useState([])
  const [q, setQ] = useState('')
  const [elementId, setElementId] = useState(null)
  const [busy, setBusy] = useState(false)
  const [convId, setConvId] = useState(null)
  const [err, setErr] = useState('')
  const voice = useSpeechInput()
  const inputRef = useRef(null)
  const logRef = useRef(null)

  useEffect(() => {
    setMessages([])
    setQ('')
    setErr('')
    setElementId(null)
    setConvId(null)
    setMode('standard')
    setStatus(null)
    if (doc) api('/api/tutor/status').then(setStatus).catch(() => setStatus(null))
  }, [doc?.id])

  useEffect(() => {
    if (!seed || !seed.key) return
    setQ(seed.question || '')
    setElementId(seed.elementId || null)
    const timer = setTimeout(() => inputRef.current?.focus(), 60)
    return () => clearTimeout(timer)
  }, [seed?.key])

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight
  }, [messages.length, busy])

  const selectedElement = elementId
    ? (doc?.elements || []).find(element => element.id === elementId)
    : null

  async function ask(text, modeOverride = mode, eid = elementId) {
    const question = (text || '').trim()
    if (!question) return
    if (!doc) { setErr('Open a document before asking the tutor.'); return }
    setMessages(current => [...current, { role: 'user', text: question }])
    setBusy(true)
    setErr('')
    try {
      const result = await api('/api/tutor', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          doc_id: doc.id,
          question,
          mode: modeOverride,
          ...(convId ? { conversation_id: convId } : {}),
          ...(eid ? { element_id: eid } : {}),
        }),
      })
      setConvId(result.conversation_id)
      setMessages(current => [...current, {
        role: 'assistant', text: result.answer, result, question,
      }])
      if (profile.autoReadAnswers || profile.modes?.blind) {
        speech.say(result.answer, 'Tutor answer')
      }
    } catch (error) {
      const message = 'The tutor could not answer that (' + error.message + ').'
      setErr(message)
      setMessages(current => [...current, { role: 'assistant', text: message, error: true }])
    }
    setBusy(false)
  }

  const submit = event => {
    event.preventDefault()
    const question = q.trim()
    if (!question) return
    setQ('')
    ask(question)
  }

  const startVoice = () => {
    if (!voice.supported) {
      setErr('Voice input is not supported in this browser. Type your question instead.')
      return
    }
    setErr('')
    voice.start(
      transcript => { if (transcript) { setQ(transcript); ask(transcript) } },
      error => setErr(
        error === 'not-allowed' || error === 'service-not-allowed'
          ? 'Microphone permission is blocked. Allow it in the browser, or type your question.'
          : 'Voice input stopped (' + error + '). You can type your question.'
      )
    )
  }

  if (!doc) {
    return (
      <>
        <h2>AI Tutor</h2>
        <div className="empty">
          Open a document from Home or Analysis first. Every tutor answer will then cite
          the pages it came from.
        </div>
      </>
    )
  }

  return (
    <div className="tutor">
      <h2>AI Tutor</h2>
      <p>
        Ask about <b>{doc.name}</b>. Answers use retrieved passages from this document and
        list each source with its page. When no language model is configured, the tutor says
        so and reuses the document's own wording instead of inventing an answer.
      </p>

      <section className="card tutor-status" aria-labelledby="tutor-status-heading">
        <div className="learn-head">
          <h3 id="tutor-status-heading">Tutor mode</h3>
          <span className={'tag ' + (status?.configured ? 'tag-live' : 'tag-demo')}>
            {status ? (status.configured ? 'Language model configured' : 'Local retrieval demo') : 'Checking…'}
          </span>
        </div>
        {status ? (
          <>
            <p>
              {status.configured
                ? <>Provider: <b>{status.provider}</b> · model: <b>{status.model}</b>. If a request fails, the answer falls back to local document search and is labelled accordingly.</>
                : <>No language model key is configured. The tutor uses <b>local extractive retrieval</b> over the extracted document text. This is not an LLM-generated answer.</>}
            </p>
            <details>
              <summary>How grounding works</summary>
              <p className="muted">{status.retrieval}</p>
              <p className="muted">{status.grounding_policy}</p>
            </details>
          </>
        ) : <p className="muted">Tutor status is unavailable. Answers still fall back to the backend's local retrieval.</p>}
      </section>

      <fieldset className="card mode-picker">
        <legend>Response style</legend>
        <div className="mode-grid">
          {MODES.map(item => (
            <button
              key={item.id}
              type="button"
              className={'mode-btn' + (mode === item.id ? ' active' : '')}
              aria-pressed={mode === item.id}
              onClick={() => setMode(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <p className="muted">{MODES.find(item => item.id === mode)?.hint}</p>
      </fieldset>
      <div className="card quick-actions" role="group" aria-label="Quick actions">
        <b>Quick actions</b>
        <div className="element-actions">
          {QUICK.map(([label, m, text]) => <button key={label} className="ghost" disabled={busy || !doc} onClick={() => ask(text, m)}>{label}</button>)}
        </div>
      </div>

      {messages.length === 0 && (
        <div className="card">
          <h3>Try a question</h3>
          <div className="suggestions">
            {SUGGESTIONS.map(text => (
              <button key={text} type="button" className="term-btn" onClick={() => setQ(text)}>
                {text}
              </button>
            ))}
          </div>
        </div>
      )}

      <section
        className="chat-log"
        aria-label="Tutor conversation"
        role="log"
        aria-live="polite"
        aria-relevant="additions"
        ref={logRef}
      >
        {messages.map((message, index) => (
          <article key={index} className={'msg ' + message.role + (message.error ? ' msg-error' : '')}>
            <div className="msg-head">
              <b>{message.role === 'user' ? 'You' : 'InclusiveSTEM Tutor'}</b>
              {message.result && (
                <>
                  <span className={'status-pill ' + (message.result.support?.status || 'NOT_EVALUATED')}>
                    {STATUS_LABEL[message.result.support?.status] || message.result.support?.status}
                  </span>
                  <span className="badge">
                    {message.result.llm_used ? 'LLM answer' : 'Local retrieval'}
                  </span>
                </>
              )}
            </div>
            <p className="answer-text">{message.text}</p>

            {message.result?.warning && (
              <p className="notice" role="status">{message.result.warning}</p>
            )}
            {message.result?.notice && (
              <p className="notice" role="note">{message.result.notice}</p>
            )}
            {message.result?.support?.detail && (
              <p className="muted">{message.result.support.detail}</p>
            )}
            {message.result?.sources?.length === 0 && (
              <p className="notice" role="note">
                No document passage supported this answer. Treat any general explanation as
                unverified and check it with a teacher or textbook.
              </p>
            )}
            {message.result?.retrieval && <p className="muted">Retrieval: {message.result.retrieval.method} ({message.result.retrieval.provider}{message.result.retrieval.store ? ', ' + message.result.retrieval.store : ''})</p>}
            <SourceList sources={message.result?.sources} onSource={onSource} />
            {message.role === 'assistant' && !message.error && (
              <div className="msg-actions">
                <button className="ghost" onClick={() => speech.say(message.text, 'Tutor answer')}>
                  🔊 Read answer aloud
                </button>
                <button className="ghost" onClick={speech.stop}>Stop</button>
                <button
                  className="ghost"
                  onClick={() => ask('Explain that again in simpler language.', 'simple')}
                  disabled={busy}
                >
                  Explain more simply
                </button>
              </div>
            )}
          </article>
        ))}
        {busy && (
          <p className="status-line" role="status">
            <span className="spinner" /> Searching the document and preparing an answer…
          </p>
        )}
      </section>

      {err && <div className="error-box" role="alert"><p>{err}</p></div>}

      {selectedElement && (
        <p className="context-chip">
          Asking about <b>{selectedElement.type} {selectedElement.id}</b> on page {selectedElement.page}.
          <button className="link" onClick={() => setElementId(null)}>Clear selected element</button>
        </p>
      )}

      <form className="ask-form card" onSubmit={submit}>
        <label htmlFor="tutor-question">Your question</label>
        <div className="ask-row">
          <input
            id="tutor-question"
            ref={inputRef}
            value={q}
            onChange={event => setQ(event.target.value)}
            placeholder="Ask something about this document…"
            autoComplete="off"
          />
          <button className="cta" type="submit" disabled={busy || !q.trim()}>
            {busy ? 'Asking…' : 'Ask'}
          </button>
          <button
            type="button"
            className={'ghost' + (voice.listening ? ' listening' : '')}
            aria-pressed={voice.listening}
            onClick={() => voice.listening ? voice.stop() : startVoice()}
          >
            {voice.listening ? '🎙️ Listening… (stop)' : '🎤 Speak question'}
          </button>
        </div>
        <p className="muted" id="tutor-input-help">
          The microphone is only started when you choose “Speak question”. You can always type.
          {!voice.supported && ' Voice input is not available in this browser; typing works for every feature.'}
        </p>
      </form>

      {messages.length > 0 && (
        <div className="tutor-footer">
          <button className="ghost" onClick={() => { setMessages([]); setErr(''); speech.stop() }}>
            Clear conversation
          </button>
          <span className="muted">
            Conversation history is sent with follow-up questions only for this session.
          </span>
        </div>
      )}
    </div>
  )
}
