import { useState, useEffect, useRef } from 'react'
import Quiz from './Quiz.jsx'
import useSpeechInput from '../../hooks/useVoice.js'

// Where an item came from. "document" items need no badge; anything else is labelled so the student can tell.
const ORIGIN = { derived: "Worked out from the document's data", general: 'General explanation, not from the document', review: 'Edited by a human reviewer' }
const Badge = ({ o }) => ORIGIN[o] ? <span className="tag">{ORIGIN[o]}</span> : null
const Flag = ({ on }) => on ? <p className="notice">This description is flagged for human review (see the Review tab).</p> : null
const List = ({ items, ordered }) => { const L = ordered ? 'ol' : 'ul'
  return <L>{items.map((i, k) => <li key={k}>{i.text} <Badge o={i.origin} /></li>)}</L> }
const Sentences = ({ list }) => <ul>{list.map((s, i) => <li key={i}>{s}</li>)}</ul>
const EXAMPLES = ['Explain this topic.', 'Give me an example.', 'Summarize this document.', 'Start the practice questions.']

const norm = s => (s || '').toLowerCase().replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim()
// Strip common lead-ins so "I want to learn Ohm's Law" -> "ohm s law".
const stripLead = q => norm(q).replace(/^(i want to |i would like to |i'd like to |can you |could you |please |lets |let us |tell me about |tell me |explain to me |explain |teach me |teach |what is |what are |what's |describe |go to |show me |open |learn about |learn |about )+/g, '').trim()
const conceptSpeech = c => [c.name + '.', c.simple_meaning, c.why_it_matters && ('Why it matters: ' + c.why_it_matters), c.connection].filter(Boolean).join(' ')
const lessonSpeech = c => [c.name + '.', c.what_it_means, (c.how_it_works && c.how_it_works.length) && ('How it works: ' + c.how_it_works.join(' ')), c.why_used && ('Why it is used: ' + c.why_used), c.next].filter(Boolean).join(' ')
// A real question ("what is…", "why does…", "what happens if…") should be answered by the LLM,
// not matched to a canned lesson section. Imperative phrases ("explain X", "learn X") stay as navigation.
const QWORD = /\?|\b(what|why|how|when|where|which|who|whom|whose|does|do|did|is|are|was|were|can|could|would|will|should|if|whether|happen|happens|difference|between|compare|means|meaning|example|calculate|solve|derive)\b/
const isQuestion = t => QWORD.test(norm(t))

// Match a spoken request to a concept, a lesson section, or the whole topic. Returns the best candidate or null.
function findTarget(les, query) {
  const q = stripLead(query); if (!q) return null
  const cands = []
  ;(les.concepts || []).forEach(c => cands.push({ id: null, key: norm(c.name), label: c.name, speak: conceptSpeech(c) }))
  ;(les.concept_lessons || []).forEach(c => cands.push({ id: 'concept_lessons', key: norm(c.name), label: c.name, speak: lessonSpeech(c) }))
  ;(les.sections || []).forEach(s => cands.push({ id: s.id, key: norm(s.title), label: s.title, speak: s.speak }))
  if (les.topic) cands.push({ id: 'overview', key: norm(les.topic), label: les.topic, speak: les.summary_speak || les.overview })
  let best = null, top = 1
  for (const c of cands) { if (!c.key) continue
    let score = 0
    if (q === c.key) score = 100
    else if (q.includes(c.key) || c.key.includes(q)) score = 30 + Math.min(c.key.length, q.length)
    else { const set = new Set(c.key.split(' ')); score = q.split(' ').filter(w => w.length > 2 && set.has(w)).length }
    if (score > top) { top = score; best = c } }
  return best
}

export default function Learn({ doc, api, speech, shortcuts, onSource, onNavigate, cfg }) {
  const { say, stop, reading } = speech
  const voice = useSpeechInput()
  const [les, setLes] = useState(null), [err, setErr] = useState('')
  const [q, setQ] = useState(''), [aBusy, setABusy] = useState(false), [aList, setAList] = useState([])
  const [mode, setMode] = useState('learn'), [status, setStatus] = useState(''), [log, setLog] = useState([])
  const [tutor, setTutor] = useState(null)
  const modeRef = useRef('learn'), lesRef = useRef(null), docRef = useRef(null), lastRef = useRef(''), quizRef = useRef(null), panelRef = useRef(null)
  const fns = useRef({})
  const [pageIdx, setPageIdx] = useState(0)
  const orderRef = useRef([]), pagedRef = useRef(false)
  useEffect(() => { lesRef.current = les }, [les])
  useEffect(() => { docRef.current = doc }, [doc])
  useEffect(() => { if (doc) api('/api/tutor/status').then(setTutor).catch(() => setTutor(null)) }, [doc?.id])
  useEffect(() => {
    setLes(null); setPageIdx(0); setErr(''); setAList([]); setQ(''); setLog([]); setMode('learn'); modeRef.current = 'learn'; setStatus('')
    if (doc) api('/api/learn/' + doc.id).then(l => { setLes(l); setStatus('Lesson ready. Use the Talk button to say a topic or ask a question.') })
      .catch(e => setErr('Could not build the lesson (' + e.message + ').'))
  }, [doc])

  const go = id => {
    const i = orderRef.current.indexOf(id)
    if (pagedRef.current && i >= 0) { setPageIdx(i); setTimeout(() => document.getElementById('h-' + id)?.focus(), 60); return }
    const h = document.getElementById('h-' + id); if (h) { h.focus(); h.scrollIntoView({ block: 'start' }) } }
  const setModeSafe = m => { modeRef.current = m; setMode(m) }
  const pushLog = (role, text) => setLog(l => [...l.slice(-8), { role, text }])
  const speakOut = (text, label = '') => { if (!text) return; lastRef.current = text; say(text, label) }
  const repeat = () => { if (lastRef.current) { setStatus('Repeating the last response.'); say(lastRef.current, 'repeat') } else setStatus('There is nothing to repeat yet.') }
  const stopSpeech = () => { stop(); voice.stop(); setStatus('Stopped.') }
  const stopListening = () => { voice.stop(); setStatus('Stopped listening.') }

  const enterQuiz = () => { const c = quizRef.current
    if (!c || !c.ready || !c.ready()) return speakOut('The practice questions are still loading. Please try again in a moment.')
    if (c.count() === 0) return speakOut('There are no practice questions for this document.')
    setModeSafe('quiz'); go('quiz'); const intro = c.enter(); pushLog('system', intro)
    setStatus('Practice mode. Say your answer, say next, or say back to learning.'); speakOut(intro, 'practice question') }

  const backToLearning = () => { setModeSafe('learn'); setStatus('Back to learning. ' + (spaceKey ? 'Press Space to ask about a topic.' : 'Use the Talk button to ask about a topic.'))
    speakOut('Back to learning. ' + (spaceKey ? 'Press the Spacebar' : 'Use the Talk button') + ' to ask about a topic.', 'learning') }

  const handleQuiz = t => { const c = quizRef.current; if (!c) return
    const res = c.voiceCommand(t); pushLog('system', res.say)
    if (res.exit) { setModeSafe('learn'); setStatus('Back to learning. ' + (spaceKey ? 'Press Space to ask about a topic.' : 'Use the Talk button to ask about a topic.')); speakOut(res.say + ' Back to learning.', 'learning'); return }
    setStatus('Practice mode. ' + (spaceKey ? 'Press Space to answer, or ' : 'Use the Talk button to answer, or ') + 'say next, or say back to learning.'); speakOut(res.say, 'practice question') }

  const askTutor = question => api('/api/tutor', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ doc_id: docRef.current.id, question }),
  })

  const handleLearn = t => {
    const n = norm(t), has = (...w) => w.some(x => n.includes(x))
    if (has('stop talking', 'be quiet', 'silence', 'stop reading')) return stopSpeech()
    if (has('repeat', 'say again', 'read again')) return repeat()
    if (has('quiz', 'practice', 'test me', 'question me', 'check my understanding', 'ask me question')) return enterQuiz()
    if (!isQuestion(t)) { const target = findTarget(lesRef.current, t)
      if (target) { if (target.id) go(target.id); setStatus('Explaining: ' + target.label + '. ' + (spaceKey ? 'Press Space to ask a question. ' : '') + (repeatKey ? 'R repeats. ' : '') + (escapeKey ? 'Escape stops the voice.' : '')); pushLog('system', target.speak); return speakOut(target.speak, target.label) } }
    setStatus('Thinking about your question…')
    askTutor(t)
      .then(r => { pushLog('system', r.answer); setAList(l => [...l, { q: t, a: r.answer, result: r }])
        setStatus('Answered. ' + (spaceKey ? 'Press Space to ask again. ' : '') + (repeatKey ? 'R repeats. ' : '') + (escapeKey ? 'Escape stops the voice.' : '')); speakOut(r.answer, 'answer') })
      .catch(e => { const m = 'Sorry, I could not answer that (' + e.message + ').'; pushLog('system', m); setStatus(''); speakOut(m) })
  }

  const onTranscript = t => { if (!t) { setStatus('I did not catch that. ' + (spaceKey ? 'Press the Spacebar to try again.' : 'Use the Talk button to try again.')); return }
    pushLog('you', t); setStatus('Working…'); modeRef.current === 'quiz' ? handleQuiz(t) : handleLearn(t) }
  const onVoiceError = e => setStatus(e === 'not-allowed' || e === 'service-not-allowed' ? 'Microphone permission is blocked. Please allow the microphone, or type your question below.'
    : e === 'no-speech' ? 'I did not hear anything. ' + (spaceKey ? 'Press the Spacebar to try again.' : 'Use the Talk button to try again.') : 'Voice input error. You can type your question below.')
  const startListening = () => {
    if (!voice.supported) return setStatus('Voice input is not supported in this browser. Please type your question below.')
    setStatus(modeRef.current === 'quiz' ? 'Listening for your answer…' : 'Listening… say a topic to learn, or ask a question.')
    voice.start(onTranscript, onVoiceError)
  }

  fns.current = { startListening, stopListening, repeat, stopSpeech, listening: voice.listening }
  const shortcutsEnabled = shortcuts?.enabled !== false
  const spaceKey = shortcutsEnabled && shortcuts?.space !== false
  const repeatKey = shortcutsEnabled && shortcuts?.repeat !== false
  const escapeKey = shortcutsEnabled && shortcuts?.escape !== false
  useEffect(() => {
    const onKey = e => { const el = e.target, tag = el && el.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (el && el.isContentEditable)) return
      if (e.altKey || e.ctrlKey || e.metaKey || !shortcutsEnabled) return
      const isSpace = e.code === 'Space' || e.key === ' ' || e.key === 'Spacebar'
      if (isSpace) { if (!spaceKey || tag === 'BUTTON' || tag === 'A') return
        e.preventDefault(); fns.current.listening ? fns.current.stopListening() : fns.current.startListening() }
      else if ((e.key === 'r' || e.key === 'R') && repeatKey) { e.preventDefault(); fns.current.repeat() }
      else if (e.key === 'Escape' && escapeKey) { e.preventDefault(); fns.current.stopSpeech() } }
    window.addEventListener('keydown', onKey); return () => window.removeEventListener('keydown', onKey)
  }, [shortcutsEnabled, spaceKey, repeatKey, escapeKey])
  useEffect(() => { if (les && panelRef.current) panelRef.current.focus() }, [les])

  const askTyped = async e => { e.preventDefault(); const question = q.trim(); if (!question) return; setQ(''); pushLog('you', question)
    if (modeRef.current === 'quiz') return handleQuiz(question)
    const n = norm(question)
    if (['quiz', 'practice', 'test me'].some(x => n.includes(x))) return enterQuiz()
    if (!isQuestion(question)) { const target = findTarget(lesRef.current, question)
      if (target) { if (target.id) go(target.id); pushLog('system', target.speak); return speakOut(target.speak, target.label) } }
    setABusy(true)
    try { const r = await askTutor(question)
      pushLog('system', r.answer); setAList(l => [...l, { q: question, a: r.answer, result: r }]); speakOut(r.answer, 'answer') }
    catch (er) { const m = 'Sorry, I could not answer that (' + er.message + ').'; pushLog('system', m); setAList(l => [...l, { q: question, a: m }]) }
    setABusy(false) }

  if (!doc) return <><h2>Learn Mode</h2><div className="empty">Open a document from Home or Analysis first.</div></>
  if (err) return <><h2>Learn Mode</h2><div className="error-box" role="alert"><p>{err}</p></div></>
  if (!les) return <><h2>Learn Mode</h2><p role="status"><span className="spinner" /> Building the lesson from the document…</p></>

  const speak = Object.fromEntries(les.sections.map(s => [s.id, s.speak]))
  const has = id => id in speak
  const Sec = ({ id, title, children }) => has(id) && (!paged || order[pageIdx] === id) && <section className={'card learn-sec' + (reading === title ? ' reading' : '')} aria-labelledby={'h-' + id}>
    <div className="learn-head"><h3 id={'h-' + id} tabIndex={-1}>{title}</h3>
      <button onClick={() => speakOut(speak[id], title)} aria-label={'Read aloud: ' + title}>🔊 Read aloud</button></div>{children}</section>
  const Plain = ({ words }) => words.length > 0 && <div><p className="muted"><b>In plain words</b> (general explanation, not from the document):</p>
    <ul>{words.map(w => <li key={w.term}><b>{w.term}:</b> {w.meaning}</li>)}</ul></div>
  const T = id => les.sections.find(s => s.id === id).title
  // Focus mode / one-concept-at-a-time (from the Accessibility Profile): show one section at a time.
  const order = les.sections.map(s => s.id).filter(has)
  const paged = Boolean(cfg && (cfg.learning.focus_mode || cfg.learning.one_concept_at_a_time)) && order.length > 1
  orderRef.current = order; pagedRef.current = paged
  const AnswerSources = ({ result }) => {
    if (!result) return null
    if (!result.sources?.length) return <p className="notice">No document passage supported this answer. Treat it as unverified, or open the AI Tutor for a labelled general explanation.</p>
    return <details className="answer-sources" open>
      <summary>Document sources ({result.sources.length})</summary>
      <ol className="source-list">
        {result.sources.map(source => <li key={source.id} className="source">
          <div className="source-head"><b>Source {source.id}</b> <span className="muted">{source.type}{source.page != null ? ` · page ${source.page}` : ''}{source.element_id ? ` · ${source.element_id}` : ''}</span></div>
          {source.section && <p className="muted">Section: {source.section}</p>}
          <blockquote>{source.excerpt}</blockquote>
          {source.element_id && onSource && <button className="ghost" onClick={() => onSource(source.element_id)}>Open {source.element_id} in Explorer</button>}
        </li>)}
      </ol>
    </details>
  }

  return (<div className="learn">
    <h2>Learn Mode</h2>

    <section className="card voice-panel" tabIndex={-1} ref={panelRef} aria-labelledby="h-voice">
      <div className="voice-head">
        <h3 id="h-voice">Voice learning</h3>
        <span className={'mode-pill' + (mode === 'quiz' ? ' quiz' : '')}>{mode === 'quiz' ? 'Practice questions' : 'Learning'}</span>
        <span className={'voice-dot' + (voice.listening ? ' on' : '')} aria-hidden="true" />
      </div>
      <p>To talk, {spaceKey ? <><kbd>Space</kbd></> : <>use the <b>Talk</b> button</>}; to repeat the last response, {repeatKey ? <><kbd>R</kbd></> : <>use the <b>Repeat</b> button</>}; to stop the voice, {escapeKey ? <><kbd>Esc</kbd></> : <>use the <b>Stop</b> button</>}.
        Say a topic such as “Explain {les.topic}”, ask a question about it, or say “practice questions”.</p>
      <div className="voice-actions">
        <button className="cta" aria-label={'Talk' + (spaceKey ? '. Keyboard shortcut: Spacebar' : '')} aria-pressed={voice.listening}
          aria-keyshortcuts={spaceKey ? 'Space' : undefined}
          onClick={() => voice.listening ? stopListening() : startListening()}>🎤 {voice.listening ? 'Listening… (stop)' : 'Talk' + (spaceKey ? ' (Space)' : '')}</button>
        <button className="ghost" aria-label={'Repeat the last response' + (repeatKey ? '. Keyboard shortcut: R' : '')} aria-keyshortcuts={repeatKey ? 'R' : undefined} onClick={repeat}>🔁 Repeat{repeatKey ? ' (R)' : ''}</button>
        <button className="ghost" aria-label={'Stop the voice' + (escapeKey ? '. Keyboard shortcut: Escape' : '')} aria-keyshortcuts={escapeKey ? 'Escape' : undefined} onClick={stopSpeech}>⏹ Stop{escapeKey ? ' (Esc)' : ''}</button>
        {mode === 'learn'
          ? <button className="ghost" onClick={enterQuiz}>📝 Practice questions</button>
          : <button className="ghost" onClick={backToLearning}>← Back to learning</button>}
        {onNavigate && <button className="ghost" onClick={() => onNavigate('Practice')}>📈 Adaptive practice</button>}
      </div>
      {!shortcutsEnabled && <p className="muted">Keyboard shortcuts are turned off. The buttons work normally; you can re-enable shortcuts in Accessibility settings.</p>}
      <p className="voice-status" role="status" aria-live="assertive">{voice.listening ? '🎙️ Listening…' : status}</p>
      {!voice.supported && <p className="notice">Voice input is not available in this browser (Chrome or Edge support it). You can still use every feature by typing below and using the Read aloud buttons.</p>}
    </section>

    {log.length > 0 && <section className="card voice-log" aria-label="Voice conversation" aria-live="polite">
      <h3>Conversation</h3>
      {log.map((m, i) => <p key={i} className={m.role === 'you' ? 'log-you' : 'log-sys'}>
        <b>{m.role === 'you' ? 'You' : 'InclusiveSTEM AI'}:</b> {m.text}</p>)}</section>}

    <p><b>Topic:</b> {les.topic}</p>
    <div>
      <button className="cta" onClick={() => go(les.sections[0].id)}>Start learning</button>
      <button className="cta" onClick={() => speakOut(les.summary_speak, 'Summary')}>🔊 Read summary aloud</button>
      <button className="ghost" onClick={stopSpeech}>Stop</button>
    </div>
    <p className="muted">{les.meta.method} Sentences from the document are reused as written; sections that need something the document does not contain say so instead of guessing.
      {les.meta.flagged_for_review > 0 && ` ${les.meta.flagged_for_review} element(s) are still flagged for human review.`}</p>
    <nav aria-label="Lesson sections"><b>Sections</b>
      <ol className="toc">{les.sections.map(s => <li key={s.id}><button className="link" onClick={() => go(s.id)}>{s.title}</button></li>)}
        <li><button className="link" onClick={() => go('quiz')}>Practice questions</button></li>
        <li><button className="link" onClick={() => go('ask')}>Ask about this topic</button></li></ol></nav>

    {paged && <div className="card pager" role="group" aria-label="Section navigation">
      <button disabled={pageIdx === 0} onClick={() => go(order[pageIdx - 1])}>← Previous section</button>
      <span role="status" aria-live="polite"> Section {pageIdx + 1} of {order.length}: <b>{T(order[pageIdx])}</b> </span>
      <button className="cta" disabled={pageIdx >= order.length - 1} onClick={() => go(order[pageIdx + 1])}>Next section →</button>
      <p className="muted">Your accessibility profile shows one section at a time. Use the section list above to jump.</p>
    </div>}

    <Sec id="overview" title={T('overview')}><p>{les.overview}</p></Sec>
    <Sec id="importance" title={has('importance') && T('importance')}><List items={les.importance} /></Sec>
    <Sec id="prerequisites" title={has('prerequisites') && T('prerequisites')}><List items={les.prerequisites} /></Sec>

    <Sec id="concepts" title={has('concepts') && T('concepts')}>{les.concepts.map((c, i) => <div className="learn-item" key={i}>
      <h4>{i + 1}. {c.name}</h4>
      <p><b>Simple meaning:</b> {c.simple_meaning}</p><Plain words={c.plain_words} />
      <p><b>Why it matters:</b> {c.why_it_matters}</p>
      <p><b>Connection to the topic:</b> {c.connection}</p></div>)}</Sec>

    <Sec id="concept_lessons" title={has('concept_lessons') && T('concept_lessons')}>{les.concept_lessons.map((c, i) => <div className="learn-item" key={i}>
      <h4>{c.position}: {c.name}</h4>
      <p><b>1. What it means.</b> {c.what_it_means}</p><Plain words={c.plain_words} />
      <p><b>2. How it works.</b> {c.how_it_works.join(' ')}</p>
      {c.then_shown.length > 0 && <p>After this, the document shows: {c.then_shown.map((s, k) => <span key={k}>{k > 0 && '; '}{s.text} (<button className="link" onClick={() => go(s.section)}>go to {s.section}</button>)</span>)}.</p>}
      <p><b>3. Why it is used.</b> {c.why_used}</p>
      <p><b>4. How it connects to what comes next.</b> {c.next}</p></div>)}</Sec>

    <Sec id="steps" title={has('steps') && T('steps')}><ol>{les.steps.map(s => <li key={s.step}>
      <b>Step {s.step}: {s.title}</b><p>{s.explanation}</p><p className="muted">Why: {s.why}</p></li>)}</ol></Sec>

    <Sec id="equations" title={has('equations') && T('equations')}>{les.equations.map((q, i) => <div className="learn-item" key={q.id}>
      <h4>Equation {i + 1} (page {q.page})</h4><Flag on={q.flagged} />
      <p><b>Equation:</b> <code>{q.source}</code></p>
      {q.latex && <p><b>LaTeX:</b> <code>{q.latex}</code></p>}
      <p><b>Spoken:</b> {q.spoken}</p>
      <p><b>Where:</b></p>
      <ul>{q.variables.map(v => <li key={v.symbol}><b>{v.symbol}</b> = {v.definition ? <>{v.definition} <Badge o={v.origin} /></> : v.note}
        {v.hint && <span className="muted"> ({v.hint})</span>}</li>)}</ul>
      <p><b>What it says:</b> {q.what_it_says}</p>
      <p><b>In the document:</b> {q.context}</p>
      {q.interpretation && <p><b>How to read it:</b> {q.interpretation} <Badge o={q.interpretation_origin} /></p>}
      {q.check && <p>{q.check} <Badge o={q.check_origin} /></p>}
      {q.chem_note && <p>{q.chem_note} <Badge o="general" /></p>}
      {q.worked_steps.length > 0 && <><p><b>Working shown in the document:</b></p><Sentences list={q.worked_steps} /></>}
      {q.human && <p>{q.human.text} <Badge o="review" /></p>}</div>)}</Sec>

    <Sec id="graphs" title={has('graphs') && T('graphs')}>{les.graphs.map((g, i) => <div className="learn-item" key={g.id}>
      <h4>Graph {i + 1} (page {g.page}): {g.title}</h4><Flag on={g.flagged} />
      {g.human && <p>{g.human.text} <Badge o="review" /></p>}<Sentences list={g.description} /></div>)}</Sec>

    <Sec id="tables" title={has('tables') && T('tables')}>{les.tables.map((t, i) => <div className="learn-item" key={t.id}>
      <h4>Table {i + 1} (page {t.page})</h4><Flag on={t.flagged} />
      {t.human && <p>{t.human.text} <Badge o="review" /></p>}<Sentences list={t.description} />
      <div className="table-wrap"><table><caption className="muted">Table {i + 1} as a grid, for sighted readers</caption>
        <thead><tr>{t.header.map((h, j) => <th scope="col" key={j}>{h}</th>)}</tr></thead>
        <tbody>{t.rows.map((r, j) => <tr key={j}>{r.map((c, k) => <td key={k}>{c}</td>)}</tr>)}</tbody></table></div></div>)}</Sec>

    <Sec id="diagrams" title={has('diagrams') && T('diagrams')}>{les.diagrams.map((d, i) => <div className="learn-item" key={d.id}>
      <h4>Diagram {i + 1} (page {d.page})</h4><Flag on={d.flagged} />
      {d.human && <p>{d.human.text} <Badge o="review" /></p>}<Sentences list={d.description} />
      {d.parts.some(p => p.text) && <><p><b>What the document's text says about these parts:</b></p>
        <ul>{d.parts.filter(p => p.text).map(p => <li key={p.label}><b>{p.label}:</b> {p.text}</li>)}</ul></>}</div>)}</Sec>

    <Sec id="examples" title={has('examples') && T('examples')}>{les.examples.map((x, i) => <div className="learn-item" key={i}>
      <h4>{x.title}</h4><Sentences list={x.steps} /></div>)}</Sec>

    <Sec id="common_confusions" title={has('common_confusions') && T('common_confusions')}><List items={les.common_confusions} /></Sec>
    <Sec id="important_points" title={has('important_points') && T('important_points')}><List items={les.important_points} /></Sec>

    <Sec id="quick_revision" title={has('quick_revision') && T('quick_revision')}>{les.quick_revision.map((r, i) =>
      <p key={i}><b>{r.label}:</b><br />→ {r.text}</p>)}</Sec>

    <Sec id="takeaways" title={has('takeaways') && T('takeaways')}><List items={les.takeaways} ordered /></Sec>

    <section className="card learn-sec" aria-labelledby="h-quiz">
      <div className="learn-head"><h3 id="h-quiz" tabIndex={-1}>Practice questions</h3>
        {mode === 'learn'
          ? <button onClick={enterQuiz} aria-label="Start voice practice questions">🎤 Answer by voice</button>
          : <button className="ghost" onClick={backToLearning}>Exit voice practice</button>}</div>
      <p className="muted">Say “practice questions”, or use the button, to answer out loud: {spaceKey ? <>press <kbd>Space</kbd> and speak</> : <>use the Talk button and speak</>},
        or say “next”, “repeat”, or “back to learning”. You can also click or type answers below.</p>
      <p><button className="ghost" onClick={() => onNavigate?.('Practice')}>📈 Open adaptive practice with saved progress</button></p>
      <Quiz ref={quizRef} doc={doc} api={api} say={say} /></section>

    <section className="card learn-sec" aria-labelledby="h-ask">
      <h3 id="h-ask" tabIndex={-1}>Ask about this topic</h3>
      <p className="muted">Voice is the main way to ask: {spaceKey ? <>press <kbd>Space</kbd> and speak</> : <>use the Talk button and speak</>}. Typing is a fallback.
        {tutor
          ? (tutor.configured
            ? <> Answers use the configured language model ({tutor.model}) with document sources; if it fails, local search is used and labelled.</>
            : <> No language model is configured, so answers use local, extractive document search and are labelled as demo mode.</>)
          : <> Answers use the document's extracted content; provider status is unavailable.</>}</p>
      <div>{EXAMPLES.map(x => <button key={x} className="term-btn" onClick={() => setQ(x)}>{x}</button>)}</div>
      <form onSubmit={askTyped} style={{ marginTop: 8 }}>
        <input aria-label="Type a question about this topic (fallback for voice)" value={q} onChange={e => setQ(e.target.value)}
          placeholder="Type a topic or question…" style={{ width: 'min(65%,420px)' }} />
        <button className="cta" disabled={aBusy}>{aBusy ? 'Asking…' : 'Ask'}</button>
        {onNavigate && <button type="button" className="ghost" onClick={() => onNavigate('Tutor')}>Open full AI Tutor</button>}</form>
      {aList.map((m, i) => <div className="learn-item" key={i}><p><b>You:</b> {m.q}</p>
        <p><b>InclusiveSTEM AI:</b> {m.a} <button className="link" onClick={() => speakOut(m.a, 'answer')}>🔊 Listen</button></p>
        {m.result && <p className="muted"><span className={'status-pill ' + (m.result.support?.status || 'NOT_EVALUATED')}>{m.result.llm_used ? 'LLM answer' : 'Local retrieval'}</span> {m.result.support?.detail}</p>}
        <AnswerSources result={m.result} /></div>)}</section>

    {les.omitted.length > 0 && <p className="muted">Not shown, because the document has nothing relevant: {les.omitted.map(o => o.title).join('; ')}.</p>}
    <details><summary>Limitations of this prototype</summary><ul>{les.meta.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul></details>
  </div>)
}
