import { useEffect, useRef, useState } from 'react'
import { api, post } from '../../lib/api.js'
import { useA11y } from '../accessibility/A11yContext.jsx'

const TYPE = { mcq: 'Multiple choice', truefalse: 'True or false', fill: 'Fill in the blank' }

export default function Practice({ doc, speech, profile, onNavigate, seed }) {
  const { account } = useA11y()
  const cfg = account?.config
  const [difficulty, setDifficulty] = useState(seed?.difficulty || 'auto')
  const [context, setContext] = useState(seed?.assignmentId ? 'assignment' : 'practice')
  const [set, setSet] = useState(null); const [i, setI] = useState(0); const [loading, setLoading] = useState(false)
  const [err, setErr] = useState(''); const [chosen, setChosen] = useState(null); const [text, setText] = useState('')
  const [hints, setHints] = useState(0); const [hintText, setHintText] = useState(''); const [result, setResult] = useState(null)
  const [done, setDone] = useState([]); const live = useRef(null)

  const load = async (over = {}) => {
    if (!doc) return
    setLoading(true); setErr(''); setI(0); setDone([]); resetQ()
    const q = new URLSearchParams({ difficulty: over.difficulty || difficulty, count: String(cfg?.learning.questions_per_page || 5) })
    const cid = over.conceptId ?? seed?.conceptId
    if (cid) q.set('concept_id', cid)
    try { setSet(await api('/api/practice/' + doc.id + '?' + q)) } catch (e) { setErr(e.message) } finally { setLoading(false) }
  }
  const resetQ = () => { setChosen(null); setText(''); setHints(0); setHintText(''); setResult(null) }
  useEffect(() => { load() }, [doc?.id, seed?.conceptId, seed?.assignmentId])
  useEffect(() => { if (result) live.current?.focus() }, [result])

  if (!doc) return <><h2>Adaptive practice</h2><div className="empty">Open a document first.</div></>
  const q = set?.questions?.[i]
  const submit = async skipped => {
    if (!q) return
    try {
      const body = { question_id: q.id, skipped, hints_used: hints, context, assignment_id: seed?.assignmentId || null }
      if (q.type === 'fill') body.text = text; else body.chosen = chosen
      const r = await post('/api/practice/attempt', body)
      setResult(r); setDone(d => [...d, { id: q.id, correct: r.correct, skipped }])
      if (profile.autoReadAnswers) speech.say((r.correct ? 'Correct. ' : skipped ? 'Skipped. ' : 'Not quite. ') + r.accessible_explanation, 'Feedback')
    } catch (e) { setErr(e.message) }
  }
  const getHint = async () => {
    try { const r = await post('/api/practice/hint/' + q.id, {}); setHintText(r.hint); setHints(h => h + 1) } catch (e) { setErr(e.message) }
  }
  const next = () => { resetQ(); setI(n => n + 1) }
  const finished = set && i >= set.questions.length
  const m = result?.mastery

  return <>
    <div className="practice-head"><h2>Adaptive practice</h2></div>
    <p className="muted">Questions are generated from your document and graded on the server. The next set is chosen from your measured mastery. Skipped questions never count as wrong.</p>
    <div className="card practice-controls control-grid">
      <label>Difficulty <select value={difficulty} onChange={e => { setDifficulty(e.target.value); load({ difficulty: e.target.value }) }}>
        <option value="auto">Automatic (from my mastery)</option><option value="beginner">Beginner</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option></select></label>
      <label>Session type <select value={context} onChange={e => setContext(e.target.value)} disabled={Boolean(seed?.assignmentId)}>
        <option value="practice">Practice</option><option value="pretest">Pre-test (before studying)</option><option value="posttest">Post-test (after studying)</option>
        {seed?.assignmentId && <option value="assignment">Assignment</option>}</select></label>
      <button className="ghost" onClick={() => load()}>New question set</button>
    </div>
    {context !== 'practice' && context !== 'assignment' && <div className="notice">Pre-tests and post-tests are recorded separately so that improvement can be measured.</div>}
    {err && <div className="error-box" role="alert">{err}</div>}
    {loading && <p role="status"><span className="spinner" /> Choosing questions…</p>}
    {set?.adaptive && <p className="muted">Concept: <b>{set.adaptive.concept || 'mixed'}</b> · {set.adaptive.reason} Difficulty: <b>{set.difficulty}</b>. <details><summary>How is this chosen?</summary>{set.adaptive.rule}</details></p>}
    {set && set.questions.length === 0 && <div className="empty">{set.note}</div>}

    {q && !finished && <div className="card question-card">
      <p className="muted">Question {i + 1} of {set.questions.length} · {TYPE[q.type] || q.type} · {q.difficulty}{q.concept ? ' · ' + q.concept : ''}</p>
      <h3 id="qtext">{q.prompt}</h3>
      <button className="ghost" onClick={() => speech.say(q.prompt + (q.options?.length && q.type !== 'fill' ? ' Options: ' + q.options.map((o, k) => (k + 1) + ', ' + o).join('. ') : ''), 'Question')}>🔊 Read question</button>
      {q.type === 'fill'
        ? <label>Your answer<input value={text} disabled={Boolean(result)} onChange={e => setText(e.target.value)} onKeyDown={e => e.key === 'Enter' && !result && text.trim() && submit(false)} /></label>
        : <fieldset className="option-list" disabled={Boolean(result)}><legend className="sr-only">Choose one answer</legend>
          {q.options.map((o, k) => <label key={k} className={'option' + (chosen === k ? ' active' : '')}>
            <input type="radio" name={'q' + q.id} checked={chosen === k} onChange={() => setChosen(k)} /> {o}</label>)}</fieldset>}
      {hintText && <p className="hint" role="note"><b>Hint:</b> {hintText}</p>}
      {!result && <div className="quiz-nav">
        <button className="cta" disabled={q.type === 'fill' ? !text.trim() : chosen == null} onClick={() => submit(false)}>Check answer</button>
        <button className="ghost" onClick={getHint}>Hint</button>
        <button className="ghost" onClick={() => submit(true)}>Skip</button>
      </div>}
      <div ref={live} tabIndex={-1} aria-live="polite" className="feedback-region">
        {result && <div className={'feedback ' + (result.correct ? 'ok' : '')}>
          <b>{result.recorded.skipped ? 'Skipped (not counted as wrong).' : result.correct ? 'Correct.' : 'Not quite.'}</b> The answer is: {result.correct_answer}
          <p>{result.explanation}</p>
          {(profile.modes.blind || cfg?.audio.describe_visuals) && <p className="muted">Accessible explanation: {result.accessible_explanation}</p>}
          <button className="ghost" onClick={() => speech.say(result.accessible_explanation, 'Explanation')}>🔊 Read explanation</button>
          {m && <p className="muted">{m.concept}: mastery {m.mastery_score}/100 ({m.state.replace('_', ' ')}), {m.correct} correct, {m.incorrect} incorrect, {m.skipped} skipped.</p>}
        </div>}
      </div>
      {result && <div className="quiz-nav"><button className="cta" onClick={next}>{i + 1 < set.questions.length ? 'Next question' : 'Finish set'}</button></div>}
    </div>}

    {finished && <div className="card">
      <h3>Set complete</h3>
      <p>{done.filter(d => d.correct).length} correct, {done.filter(d => d.correct === false).length} incorrect, {done.filter(d => d.skipped).length} skipped.</p>
      {result?.recommendations?.map((r, k) => <p key={k}><b>Next:</b> {r.message}</p>)}
      <div className="quiz-nav"><button className="cta" onClick={() => load()}>Next set</button><button className="ghost" onClick={() => onNavigate('Dashboard')}>See my progress</button></div>
    </div>}
  </>
}
